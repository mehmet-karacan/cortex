"""Oracle için onaylı hedef ve taşıma yöntemiyle sabit metadata okuma."""
import ipaddress
import re
import socket
import ssl
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from apps.management.settings import REPO_ROOT, settings_values, verify_private
from packages.compiler.ingest import Limits, SIGNATURE, SourceFile, digest, inspect, relative_path
from packages.compiler.model import canonical, identity
from packages.compiler.oracle import KINDS, PLSQL_EXPORT_KINDS
from packages.contracts import parse_json


TYPES = {
    "TABLE": "TABLE", "VIEW": "VIEW", "SEQUENCE": "SEQUENCE", "INDEX": "INDEX",
    "SYNONYM": "SYNONYM", "PROCEDURE": "PROCEDURE", "FUNCTION": "FUNCTION",
    "TRIGGER": "TRIGGER", "PACKAGE": "PACKAGE_SPEC", "PACKAGE BODY": "PACKAGE_BODY",
}
SELECTABLE = tuple(TYPES)
ADAPTER = "oracle-metadata-v1"
SYSTEM_IDENTITIES = {"SYS", "SYSTEM", "PUBLIC", "SYSBACKUP", "SYSDG", "SYSKM", "OUTLN"}
MAX_OBJECTS = 512
MAX_DDL = 2_000_000
MAX_SNAPSHOT_BYTES = 48 * 1024**2
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_$#]{0,127}")
TARGET_KEY = re.compile(r"[a-z][a-z0-9_-]{0,62}")
SECRET_REF = re.compile(r"env:CORTEX_ORACLE_[A-Z0-9_]{1,72}_PASSWORD")
HOST = re.compile(r"[a-zA-Z0-9.-]{1,253}")
SERVICE = re.compile(r"[A-Za-z0-9_.-]{1,128}")
INVENTORY = """
    SELECT object_type, object_name, object_id, status,
           TO_CHAR(last_ddl_time, 'YYYY-MM-DD"T"HH24:MI:SS')
      FROM all_objects
     WHERE owner = :owner AND subobject_name IS NULL
       AND (:object_name IS NULL OR object_name = :object_name)
       AND object_type IN (""" + ", ".join(f":kind{i}" for i in range(len(TYPES))) + """)
     ORDER BY object_type, object_name, object_id
     FETCH FIRST 513 ROWS ONLY
"""
SCHEMA_VISIBLE = """
    SELECT DISTINCT object_type FROM all_objects
     WHERE owner=:owner AND subobject_name IS NULL
     ORDER BY object_type
     FETCH FIRST 129 ROWS ONLY
"""
SESSION_USER = "SELECT SYS_CONTEXT('USERENV', 'SESSION_USER') FROM dual"
GET_DDL = "SELECT DBMS_METADATA.GET_DDL(:kind, :object_name, :owner) FROM dual"
COMMENTS = """
    SELECT NULL, comments FROM all_tab_comments WHERE owner=:owner AND table_name=:object_name AND comments IS NOT NULL
    UNION ALL
    SELECT column_name, comments FROM all_col_comments WHERE owner=:owner AND table_name=:object_name AND comments IS NOT NULL
    ORDER BY 1 NULLS FIRST FETCH FIRST 513 ROWS ONLY
"""
DEPENDENCIES = """
    SELECT DISTINCT referenced_owner, referenced_name, referenced_type,
           CASE WHEN referenced_link_name IS NOT NULL THEN 1 ELSE 0 END AS remote_ref
      FROM all_dependencies
     WHERE owner=:owner AND name=:object_name AND type=:kind
     ORDER BY 1, 2, 3, 4
     FETCH FIRST 513 ROWS ONLY
"""
UNSUPPORTED_SQL = re.compile(
    r"(?is)\bwrapped\b|\bIDENTIFIED\s+(?:BY|EXTERNALLY|GLOBALLY)\b|"
    r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:PUBLIC\s+SYNONYM|(?:PUBLIC\s+)?DATABASE\s+LINK)\b|"
    r'@(?:"[^"]+"|[A-Z][\w.$#]*)'
)
ORACLE_FAILURES = {
    "ORA-00942": "ORACLE_METADATA_DENIED", "ORA-01031": "ORACLE_METADATA_DENIED",
    "ORA-31603": "ORACLE_DDL_UNAVAILABLE", "ORA-31608": "ORACLE_DDL_UNAVAILABLE",
    "ORA-01017": "ORACLE_AUTH_REJECTED", "ORA-28000": "ORACLE_AUTH_REJECTED",
    "DPY-3001": "ORACLE_NETWORK_ENCRYPTION_REQUIRED",
    "DPY-4011": "ORACLE_CONNECTION_FAILED", "DPY-6005": "ORACLE_CONNECTION_FAILED",
    "DPY-4024": "ORACLE_TIMEOUT", "ORA-01013": "ORACLE_CANCELLED",
}


@dataclass(frozen=True)
class Target:
    key: str
    project: str
    label: str
    host: str
    port: int
    service: str
    username: str
    schemas: tuple
    addresses: tuple
    cert_dn: str | None
    secret_ref: str | None
    environment: str = "test"
    protocol: str = "tcps"

    @property
    def fingerprint(self):
        fields = (self.key, self.project, self.host, self.port, self.service,
                  self.username, self.schemas, self.addresses, self.cert_dn, self.secret_ref, self.environment)
        return identity(*fields) if self.protocol == "tcps" else identity(*fields, self.protocol)

    def public(self):
        return {"key": self.key, "label": self.label, "host": self.host,
                "port": self.port, "service": self.service, "username": self.username,
                "protocol": self.protocol, "environment": self.environment, "has_secret_reference": self.secret_ref is not None}


def safe_text(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and not any(ord(char) < 32 or ord(char) == 127 for char in value)


def identifier(value):
    if not safe_text(value, 128) or len(value.encode()) > 128 or SIGNATURE.search(value):
        raise ValueError("ORACLE_SCOPE_INVALID")
    return value


def target_registry():
    file = settings_values(["PI_ORACLE_TARGETS_FILE"])["PI_ORACLE_TARGETS_FILE"]
    if not file:
        return {}
    path = Path(file)
    if not path.is_absolute() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("ORACLE_TARGET_REGISTRY_INVALID")
    resolved = path.resolve()
    if resolved.is_relative_to(REPO_ROOT) or any(
        (parent / ".git").is_file() or (parent / ".git" / "HEAD").is_file() for parent in resolved.parents
    ):
        raise ValueError("ORACLE_TARGET_REGISTRY_INVALID")
    verify_private(path)
    try:
        records = parse_json(path.read_bytes())
        if not isinstance(records, list) or len(records) > 64:
            raise ValueError
        result = {}
        for row in records:
            required = {"key","project","label","host","port","service","username","schemas","addresses","environment"}
            if not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - {"secret_ref", "protocol", "cert_dn"}:
                raise ValueError
            key, project, host, port, service = (row[field] for field in ("key","project","host","port","service"))
            protocol = row.get("protocol", "tcps")
            cert_dn = row.get("cert_dn")
            if protocol not in {"tcp", "tcps"} or (
                not safe_text(cert_dn, 512) if protocol == "tcps" else cert_dn is not None
            ):
                raise ValueError
            if (not TARGET_KEY.fullmatch(key) or not TARGET_KEY.fullmatch(project) or not HOST.fullmatch(host)
                or not SERVICE.fullmatch(service) or type(port) is not int or not 1 <= port <= 65535
                or row["environment"] not in {"dev", "test", "uat", "sandbox"} or key in result
                or not safe_text(row["label"], 80)
                or not NAME.fullmatch(row["username"]) or row["username"].upper() in SYSTEM_IDENTITIES
                or not isinstance(row["schemas"], list)
                or not 1 <= len(row["schemas"]) <= 16 or not isinstance(row["addresses"], list)
                or not 1 <= len(row["addresses"]) <= 8):
                raise ValueError
            ref = row.get("secret_ref")
            if ref is not None and not SECRET_REF.fullmatch(ref):
                raise ValueError
            addresses = {ipaddress.ip_address(value) for value in row["addresses"]}
            if any(addr.is_loopback or addr.is_multicast or addr.is_unspecified or addr.is_link_local
                   or addr.is_reserved or getattr(addr, "ipv4_mapped", None) is not None for addr in addresses):
                raise ValueError
            schemas = tuple(sorted({identifier(name) for name in row["schemas"]}))
            if any(name.upper() in SYSTEM_IDENTITIES for name in schemas):
                raise ValueError
            result[key] = Target(key, project, row["label"], host.lower(), port, service, row["username"],
                                 schemas,
                                 tuple(sorted(str(addr) for addr in addresses)), cert_dn, ref, row["environment"], protocol)
        return result
    except (KeyError, TypeError, ValueError, UnicodeError) as error:
        raise ValueError("ORACLE_TARGET_REGISTRY_INVALID") from None


def get_target(key, project):
    target = target_registry().get(key)
    if target is None or target.project != project:
        raise ValueError("ORACLE_TARGET_REJECTED")
    return target


def _approved_address(target):
    try:
        resolved = {str(ipaddress.ip_address(row[4][0])) for row in socket.getaddrinfo(
            target.host, target.port, type=socket.SOCK_STREAM)}
    except (OSError, ValueError):
        raise ValueError("ORACLE_TARGET_UNRESOLVED") from None
    if not resolved or not resolved <= set(target.addresses):
        raise ValueError("ORACLE_TARGET_REJECTED")
    return min(resolved)


def _connect(target, password):
    import oracledb

    if not oracledb.is_thin_mode():
        raise ValueError("ORACLE_DRIVER_MODE_REJECTED")
    if target.protocol not in {"tcp", "tcps"}:
        raise ValueError("ORACLE_TARGET_REJECTED")
    transport = {}
    if target.protocol == "tcps":
        if not safe_text(target.cert_dn, 512):
            raise ValueError("ORACLE_TARGET_REJECTED")
        ca = settings_values(["PI_ORACLE_CA_BUNDLE"])["PI_ORACLE_CA_BUNDLE"]
        transport = {"ssl_server_dn_match": True, "ssl_server_cert_dn": target.cert_dn,
                     "ssl_context": ssl.create_default_context(cafile=ca or None)}
    elif target.cert_dn is not None:
        raise ValueError("ORACLE_TARGET_REJECTED")
    return oracledb.connect(user=target.username, password=password, host=_approved_address(target),
                            port=target.port, service_name=target.service, protocol=target.protocol,
                            tcp_connect_timeout=8, retry_count=0, **transport)


@contextmanager
def session(target, password, stopped=None):
    import oracledb

    try:
        if stopped is not None and stopped.is_set():
            raise ValueError("ORACLE_CANCELLED")
        with _connect(target, password) as connection:
            connection.call_timeout = 8000
            until = monotonic() + 75

            def guard():
                if stopped is not None and stopped.is_set():
                    raise ValueError("ORACLE_CANCELLED")
                if monotonic() >= until:
                    raise ValueError("ORACLE_TIMEOUT")

            with connection.cursor() as cursor:
                cursor.arraysize = 24
                yield cursor, guard, connection.version
    except oracledb.Error as exc:
        code = getattr(exc.args[0], "full_code", "") if exc.args else ""
        raise ValueError(ORACLE_FAILURES.get(code, "ORACLE_METADATA_UNAVAILABLE")) from None
    except OSError:
        raise ValueError("ORACLE_CONNECTION_FAILED") from None


def _rows(cursor, guard, query, binds, limit=MAX_OBJECTS):
    guard()
    cursor.execute(query, binds)
    rows = cursor.fetchmany(limit + 1)
    guard()
    if len(rows) > limit:
        raise ValueError("ORACLE_METADATA_LIMIT")
    return rows


def scope_values(target, schemas, kinds, object_name):
    if (not schemas or len(schemas) > 16 or len(set(schemas)) != len(schemas) or not set(schemas) <= set(target.schemas)
        or not kinds or len(set(kinds)) != len(kinds) or not set(kinds) <= set(SELECTABLE)):
        raise ValueError("ORACLE_SCOPE_INVALID")
    return tuple(sorted(schemas)), tuple(sorted(kinds)), identifier(object_name) if object_name else None


def _inventory(cursor, guard, schemas, kinds, object_name):
    chosen = set(kinds)
    bind_kinds = {f"kind{i}": kind if kind in chosen else None for i, kind in enumerate(TYPES)}
    result = []
    statuses = []
    for owner in schemas:
        rows = _rows(cursor, guard, INVENTORY, bind_kinds | {"owner": owner, "object_name": object_name})
        for kind, name, obj_id, status, changed_at in rows:
            if kind not in chosen or not isinstance(obj_id, int):
                raise ValueError("ORACLE_METADATA_UNAVAILABLE")
            if name.startswith(("BIN$", "ISEQ$$_", "MLOG$_", "RUPD$_", "SYS_IOT_OVER_", "SYS_IL", "SYS_FBA_", "SYS_TEMP_FBT")):
                continue
            try:
                identifier(name)
            except ValueError:
                statuses.append("ORACLE_IDENTIFIER_UNSUPPORTED")
                continue
            result.append((owner, kind, name, obj_id, status, changed_at))
        if len(result) > MAX_OBJECTS:
            raise ValueError("ORACLE_METADATA_LIMIT")
    return tuple(sorted(result)), tuple(statuses)


def inspect_target(target, password):
    with session(target, password) as (cursor, guard, version):
        owners = _rows(cursor, guard, SESSION_USER, {}, 1)
        if not owners:
            raise ValueError("ORACLE_METADATA_UNAVAILABLE")
        user = owners[0][0]
        schemas, visible_types = [], {}
        for owner in target.schemas:
            rows = _rows(cursor, guard, SCHEMA_VISIBLE, {"owner": owner}, 128)
            if rows or owner == user:
                schemas.append(owner)
                visible_types[owner] = sorted({kind for kind, in rows} & set(SELECTABLE))
        version = version if isinstance(version, str) and re.fullmatch(r"[0-9.]{1,32}", version) else None
        return {"version": version, "schemas": schemas, "object_types": list(SELECTABLE), "visible_types": visible_types,
                "default_schema": user if user in schemas else None}


def _signal(target, scope, inventory):
    return identity(ADAPTER, target.fingerprint, scope, inventory)


def observation(target, password, schemas, kinds, name):
    scope = scope_values(target, schemas, kinds, name)
    with session(target, password) as (cursor, guard, _version):
        inventory = _inventory(cursor, guard, *scope)
        if set(scope[0]) != {row[0] for row in inventory[0]}:
            raise ValueError("ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE")
        return _signal(target, scope, inventory)


def _segment(value):
    label = re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_")[:48] or "nesne"
    return label + "-" + identity(value)[:12]


def _ddl(cursor, guard, owner, kind, name):
    rows = _rows(cursor, guard, GET_DDL, {"kind": TYPES[kind], "object_name": name, "owner": owner}, 1)
    if not rows or rows[0][0] is None:
        raise ValueError("ORACLE_DDL_UNAVAILABLE")
    lob = rows[0][0]
    if isinstance(lob, str):
        value = lob
    else:
        if lob.size() > MAX_DDL:
            raise ValueError("ORACLE_DDL_LIMIT")
        value = lob.read(1, MAX_DDL + 1)
        guard()
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > MAX_DDL:
        raise ValueError("ORACLE_DDL_LIMIT")
    return value.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") + "\n"


def _definition(path, value):
    if re.search(r"(?i)\bwrapped\b", value[:1500]):
        return SourceFile(path, identity(path, "wrapped"), None, "ORACLE_DDL_WRAPPED")
    if UNSUPPORTED_SQL.search(value):
        return SourceFile(path, identity(path, "excluded"), None, "ORACLE_DDL_SENSITIVE_OR_REMOTE")
    file = inspect(path, value.encode(), Limits(), kind="ddl_export")
    if file.text is None:
        return SourceFile(path, identity(path, file.status), None, file.status)
    return file


def _optional_rows(cursor, guard, query, binds):
    import oracledb

    try:
        return _rows(cursor, guard, query, binds)
    except oracledb.Error as error:
        code = getattr(error.args[0], "full_code", "") if error.args else ""
        if code not in {"ORA-00942", "ORA-01031"}:
            raise
        return None


def _annotations(cursor, guard, owner, kind, name, schemas):
    result = {"schema": owner, "object": {"name": name, "type": kind}, "depends_on": []}
    gaps = []
    if kind in KINDS or kind in PLSQL_EXPORT_KINDS:
        rows = _optional_rows(cursor, guard, DEPENDENCIES, {"owner": owner, "object_name": name, "kind": kind})
        if rows is None:
            return result, ["ORACLE_DEPENDENCIES_DENIED"]
        for target_schema, target_name, target_kind, remote in rows:
            if remote or target_schema not in schemas or target_kind not in (KINDS.keys() | PLSQL_EXPORT_KINDS):
                gaps.append("ORACLE_DEPENDENCY_OUT_OF_SCOPE")
                continue
            try:
                identifier(target_name)
            except ValueError:
                gaps.append("ORACLE_DEPENDENCY_UNRESOLVED")
                continue
            result["depends_on"].append({"owner": target_schema, "name": target_name, "type": target_kind})
    return result, gaps


def acquire(target, password, schemas, kinds, name, stopped=None):
    import oracledb

    scope = scope_values(target, schemas, kinds, name)
    files, size = [], 0
    with session(target, password, stopped) as (cursor, guard, _version):
        before = _inventory(cursor, guard, *scope)
        objects, omitted = before
        if not objects:
            raise ValueError("ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE")
        if set(scope[0]) != {row[0] for row in objects}:
            omitted = (*omitted, "ORACLE_SCHEMA_EMPTY_OR_INACCESSIBLE")
        for index, reason in enumerate(sorted(set(omitted))):
            files.append(SourceFile(f"oracle-live/kapsam/{index}.sql", identity(reason), None, reason))
        keys = {(row[0], row[1], row[2]) for row in objects}
        for owner, kind, name, _obj_id, status, _changed_at in objects:
            folder = f"oracle-live/{_segment(owner)}/{kind.replace(' ', '_').lower()}/{_segment(name)}"
            path = relative_path(f"{folder}/ddl.sql")
            if kind == "PACKAGE" and "PACKAGE BODY" in scope[1] and (owner, "PACKAGE BODY", name) not in keys:
                files.append(SourceFile(f"{folder}/govde-durumu.sql", identity(path, "body_not_visible"), None,
                                        "ORACLE_PACKAGE_BODY_NOT_VISIBLE"))
            guard()
            try:
                definition = _ddl(cursor, guard, owner, kind, name)
                file = _definition(path, definition)
            except ValueError as error:
                if str(error) not in {"ORACLE_DDL_LIMIT", "ORACLE_DDL_UNAVAILABLE"}:
                    raise
                file = SourceFile(path, identity(path, str(error)), None, str(error))
            except oracledb.Error as error:
                code = getattr(error.args[0], "full_code", "") if error.args else ""
                if code not in {"ORA-00942", "ORA-01031", "ORA-31603", "ORA-31608"}:
                    raise
                file = SourceFile(path, identity(path, "unavailable"), None, ORACLE_FAILURES[code])
            if status != "VALID" and file.text is not None:
                file = SourceFile(file.path, file.sha256, file.text, "ORACLE_OBJECT_INVALID")
            files.append(file)
            size += len(file.text.encode()) if file.text else 0
            if size > MAX_SNAPSHOT_BYTES:
                raise ValueError("ORACLE_SNAPSHOT_LIMIT")
            if file.text is not None:
                dependency, gaps = _annotations(cursor, guard, owner, kind, name, scope[0])
                if dependency["depends_on"]:
                    content = canonical(dependency).encode()
                    size += len(content)
                    files.append(inspect(f"{folder}/dependencies.json", content, Limits()))
                for index, reason in enumerate(sorted(set(gaps))):
                    files.append(SourceFile(f"{folder}/iliski-{index}.sql", identity(path, reason), None, reason))
                if kind in {"TABLE","VIEW"}:
                    comments = _optional_rows(cursor, guard, COMMENTS, {"owner": owner, "object_name": name})
                    if comments is None:
                        files.append(SourceFile(f"{folder}/yorum-durumu.sql", identity(path, "comments_denied"), None,
                                                "ORACLE_COMMENTS_DENIED"))
                        continue
                    safe_comments = []
                    for column, remark in comments:
                        if not safe_text(remark, 4000) or SIGNATURE.search(remark) or (column is not None and not safe_text(column, 128)):
                            files.append(SourceFile(f"{folder}/yorum-durumu.sql", identity(path, "comment_excluded"), None,
                                                    "ORACLE_COMMENT_EXCLUDED"))
                            break
                        caption = owner + "." + name + ("." + column if column else "")
                        safe_comments.append(f"{caption}: {remark}")
                    if safe_comments:
                        note = "\n".join(safe_comments).encode()
                        size += len(note)
                        files.append(inspect(f"{folder}/yorumlar.txt", note, Limits()))
                if size > MAX_SNAPSHOT_BYTES:
                    raise ValueError("ORACLE_SNAPSHOT_LIMIT")
        if before != _inventory(cursor, guard, *scope):
            raise ValueError("ORACLE_METADATA_CHANGED")
        if not any(file.text is not None and file.path.endswith("/ddl.sql") for file in files):
            raise ValueError("ORACLE_DDL_UNAVAILABLE")
    return _signal(target, scope, before), tuple(sorted(files, key=lambda file: file.path))
