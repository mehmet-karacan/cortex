"""Oracle için onaylı hedef ve taşıma yöntemiyle sabit metadata okuma."""
import ipaddress
import re
import socket
import ssl
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from apps.management.settings import REPO_ROOT, settings_values, verify_private
from packages.compiler.ingest import Limits, SIGNATURE, SourceFile, digest, inspect, relative_path
from packages.compiler.model import canonical, identity
from packages.compiler.oracle import KINDS, MAX_STRUCTURAL_DDL, PLSQL_EXPORT_KINDS
from packages.contracts import parse_json


TYPES = {
    "TABLE": "TABLE", "VIEW": "VIEW", "SEQUENCE": "SEQUENCE", "INDEX": "INDEX",
    "SYNONYM": "SYNONYM", "PROCEDURE": "PROCEDURE", "FUNCTION": "FUNCTION",
    "TRIGGER": "TRIGGER", "PACKAGE": "PACKAGE_SPEC", "PACKAGE BODY": "PACKAGE_BODY",
}
SELECTABLE = tuple(TYPES)
ADAPTER = "oracle-metadata-v1"
SYSTEM_IDENTITIES = {"SYS", "SYSTEM", "PUBLIC", "SYSBACKUP", "SYSDG", "SYSKM", "OUTLN"}
PAGE_SIZE = 256
GROUP_SIZE = 12
MAX_OBJECTS = 50_000
MAX_ANNOTATIONS = 50_000
MAX_DDL = MAX_STRUCTURAL_DDL
MAX_SNAPSHOT_BYTES = 192 * 1024**2
LOB_CHUNK = 128 * 1024
INTERNAL_PREFIXES = ("BIN$", "ISEQ$$_", "MLOG$_", "RUPD$_", "SYS_IOT_OVER_", "SYS_IL", "SYS_FBA_", "SYS_TEMP_FBT")
RETRYABLE = {"ORACLE_CONNECTION_FAILED", "ORACLE_TIMEOUT"}
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_$#]{0,127}")
TARGET_KEY = re.compile(r"[a-z][a-z0-9_-]{0,62}")
SECRET_REF = re.compile(r"env:CORTEX_ORACLE_[A-Z0-9_]{1,72}_PASSWORD")
HOST = re.compile(r"[a-zA-Z0-9.-]{1,253}")
SERVICE = re.compile(r"[A-Za-z0-9_.-]{1,128}")
INVENTORY = f"""
    SELECT object_type, object_name, object_id, status,
           TO_CHAR(last_ddl_time, 'YYYY-MM-DD"T"HH24:MI:SS')
      FROM all_objects
     WHERE owner = :owner AND subobject_name IS NULL AND object_id > :after_id
       AND (:object_name IS NULL OR object_name = :object_name)
     ORDER BY object_id
     FETCH FIRST {PAGE_SIZE} ROWS ONLY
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
    ORDER BY 1 NULLS FIRST
"""
DEPENDENCIES = """
    SELECT DISTINCT referenced_owner, referenced_name, referenced_type,
           CASE WHEN referenced_link_name IS NOT NULL THEN 1 ELSE 0 END AS remote_ref
      FROM all_dependencies
     WHERE owner=:owner AND name=:object_name AND type=:kind
     ORDER BY 1, 2, 3, 4
"""
_PROTECTED_DDL = (
    r"\bwrapped\b|\bIDENTIFIED\s+(?:BY|EXTERNALLY|GLOBALLY)\b|"
    r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:PUBLIC\s+SYNONYM|(?:PUBLIC\s+)?DATABASE\s+LINK)\b"
)
_REMOTE_REFERENCE = r'@(?:"[^"]+"|[A-Z][\w.$#]*)'
UNSUPPORTED_SQL = re.compile(f"{_PROTECTED_DDL}|{_REMOTE_REFERENCE}", re.IGNORECASE | re.DOTALL)
PROTECTED_SQL = re.compile(_PROTECTED_DDL, re.IGNORECASE | re.DOTALL)
REMOTE_REFERENCE = re.compile(_REMOTE_REFERENCE, re.IGNORECASE | re.DOTALL)
_ORACLE_LEXICAL_OPEN = re.compile(r"""--|/\*|\*/|(?P<alternative>(?<![\w$#])n?q')|['"]""", re.IGNORECASE)
_ORACLE_QUOTE_PAIRS = {"[": "]", "{": "}", "(": ")", "<": ">"}
_ORACLE_NEWLINE = re.compile(r"[\r\n]")
_SQL_TEXT_HEAD = re.compile(r"(?:SELECT|UPDATE|INSERT|DELETE|MERGE|WITH)\b", re.IGNORECASE)
_SQL_TEXT_PADDING = re.compile(r"\s*")
_GENERATED_QUERY_BLOCK = re.compile(r'@"(?:SEL|UPD|DEL|INS|MRG)\$[A-Z0-9_$#]{1,120}"', re.IGNORECASE)
_ROUTING_HINT = re.compile(r"\b(?:DRIVING_SITE|REMOTE_MAPPED)\b", re.IGNORECASE)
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
    approved_scope_exclusions: tuple[str, ...] = ()

    @property
    def fingerprint(self):
        fields = (self.key, self.project, self.host, self.port, self.service,
                  self.username, self.schemas, self.addresses, self.cert_dn, self.secret_ref, self.environment)
        if self.protocol != "tcps":
            fields += (self.protocol,)
        if self.approved_scope_exclusions:
            fields += (self.approved_scope_exclusions,)
        return identity(*fields)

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
            if not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - {"secret_ref", "protocol", "cert_dn", "approved_scope_exclusions"}:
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
            exclusions = row.get("approved_scope_exclusions", [])
            if (not isinstance(exclusions, list) or len(exclusions) > 64
                    or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) for value in exclusions)
                    or len(exclusions) != len(set(exclusions))):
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
                                 tuple(sorted(str(addr) for addr in addresses)), cert_dn, ref, row["environment"], protocol,
                                 tuple(sorted(exclusions)))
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
def session(target, password, stopped=None, *, timeout_ms=8000):
    import oracledb

    try:
        if stopped is not None and stopped.is_set():
            raise ValueError("ORACLE_CANCELLED")
        try:
            connection = _connect(target, password)
        except OSError:
            raise ValueError("ORACLE_CONNECTION_FAILED") from None
        with connection:
            connection.call_timeout = timeout_ms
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


def _check_stop(stopped):
    if stopped is not None and stopped.is_set():
        raise ValueError("ORACLE_CANCELLED")


APPROVED_SCOPE_EXCLUSION = "ORACLE_APPROVED_SCOPE_EXCLUSION"


def package_body_scope_key(row):
    return identity("oracle-package-body-scope-v1", row)


def _inventory(target, password, schemas, kinds, object_name, stopped=None):
    objects, excluded, observed = [], [], set()
    approved = set(target.approved_scope_exclusions)
    for owner in schemas:
        after_id = 0
        while True:
            with session(target, password, stopped) as (cursor, guard, _version):
                rows = _rows(cursor, guard, INVENTORY, {
                    "owner": owner, "object_name": object_name, "after_id": after_id,
                }, PAGE_SIZE)
            for kind, name, object_id, status, changed_at in rows:
                if type(object_id) is not int or object_id <= after_id:
                    raise ValueError("ORACLE_METADATA_CHANGED")
                after_id = object_id
                observed.add(owner)
                row = (owner, kind, name, object_id, status, changed_at)
                if name.startswith(INTERNAL_PREFIXES):
                    excluded.append((*row, "GENERATED_EXCLUDED"))
                elif kind not in SELECTABLE:
                    excluded.append((*row, "ORACLE_TYPE_UNSUPPORTED"))
                elif kind not in kinds:
                    excluded.append((*row, "ORACLE_TYPE_OUT_OF_SCOPE"))
                elif approved and kind == "PACKAGE BODY" and package_body_scope_key(row) in approved:
                    excluded.append((*row, APPROVED_SCOPE_EXCLUSION))
                else:
                    try:
                        identifier(name)
                    except ValueError:
                        excluded.append((*row, "ORACLE_IDENTIFIER_UNSUPPORTED"))
                    else:
                        objects.append(row)
            if len(objects) + len(excluded) > MAX_OBJECTS:
                raise ValueError("ORACLE_METADATA_LIMIT")
            if len(rows) < PAGE_SIZE:
                break
    if len({row[:3] for row in objects}) != len(objects):
        raise ValueError("ORACLE_METADATA_CHANGED")
    return tuple(objects), tuple(excluded), tuple(sorted(observed))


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
    inventory = _inventory(target, password, *scope)
    if set(scope[0]) != set(inventory[2]):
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
        guard()
        size, offset, parts, byte_count = lob.size(), 1, [], 0
        if size > MAX_DDL:
            raise ValueError("ORACLE_DDL_LIMIT")
        while offset <= size:
            guard()
            amount = min(LOB_CHUNK, size - offset + 1)
            try:
                part = lob.read(offset, amount)
            except UnicodeDecodeError:
                if amount == 1:
                    raise ValueError("ORACLE_DDL_UNAVAILABLE") from None
                part = lob.read(offset, amount - 1)
            if not isinstance(part, str) or not part:
                raise ValueError("ORACLE_DDL_UNAVAILABLE")
            try:
                units = len(part.encode("utf-16-le")) // 2
                byte_count += len(part.encode())
            except UnicodeEncodeError:
                raise ValueError("ORACLE_DDL_UNAVAILABLE") from None
            if offset + units > size + 1:
                raise ValueError("ORACLE_DDL_UNAVAILABLE")
            if byte_count > MAX_DDL:
                raise ValueError("ORACLE_DDL_LIMIT")
            offset += units
            parts.append(part)
        value = "".join(parts)
        guard()
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > MAX_DDL:
        raise ValueError("ORACLE_DDL_LIMIT")
    return value.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") + "\n"


def _quoted_end(text, start, quote):
    position = start
    while (end := text.find(quote, position)) != -1:
        if not text.startswith(quote, end + 1):
            return end + 1
        position = end + 2
    return None


def _starts_with_sql_statement(text):
    position = 0
    while position < len(text):
        position = _SQL_TEXT_PADDING.match(text, position).end()
        if text.startswith("--", position):
            newline = _ORACLE_NEWLINE.search(text, position + 2)
            position = newline.end() if newline else len(text)
        elif text.startswith("/*", position):
            end = text.find("*/", position + 2)
            if end == -1:
                return False
            position = end + 2
        else:
            return bool(_SQL_TEXT_HEAD.match(text, position))
    return False


def _removable_query_block_hint(hint):
    return (not _ROUTING_HINT.search(hint)
            and sum(1 for _ in _GENERATED_QUERY_BLOCK.finditer(hint)) == hint.count("@"))


def _redact_remote_comment_text(text, *, sql_literals=False, query_block_hints=False):
    position, edits = 0, []
    literal_redacted = False
    while opening := _ORACLE_LEXICAL_OPEN.search(text, position):
        position = opening.end()
        token = opening[0]
        if opening["alternative"]:
            if position >= len(text) or text[position].isspace() or text[position] == "'":
                return None
            delimiter = _ORACLE_QUOTE_PAIRS.get(text[position], text[position])
            close = text.find(delimiter + "'", position + 1)
            if close == -1:
                return None
            if sql_literals and REMOTE_REFERENCE.search(text, position + 1, close):
                fragment = text[position + 1:close]
                if _starts_with_sql_statement(fragment):
                    masked = _redact_remote_comment_text(fragment, query_block_hints=True)
                    if masked is not None and "@" not in masked[0]:
                        edits.append((position + 1, close, masked[0]))
                        literal_redacted = True
            position = close + 2
        elif token == "*/":
            return None
        elif token in {"'", '"'}:
            position = _quoted_end(text, position, token)
            if position is None:
                return None
        else:
            if token == "--":
                newline = _ORACLE_NEWLINE.search(text, position)
                content_end = newline.start() if newline else len(text)
                finish = content_end
            else:
                content_end = text.find("*/", position)
                if content_end == -1:
                    return None
                finish = content_end + 2
            if REMOTE_REFERENCE.search(text, position, content_end):
                content = text[position:content_end]
                hint = content.startswith("+")
                if not hint or (query_block_hints and _removable_query_block_hint(content)):
                    masked = re.sub(r"[^\r\n]", " ", content)
                    edits.append((position, content_end, masked))
            position = finish
    parts, copied = [], 0
    for first, last, masked in edits:
        parts.extend((text[copied:first], masked))
        copied = last
    parts.append(text[copied:])
    return "".join(parts), literal_redacted


def _definition(path, value):
    if re.search(r"(?i)\bwrapped\b", value[:1500]):
        return SourceFile(path, identity(path, "wrapped"), None, "ORACLE_DDL_WRAPPED")
    redaction_status = None
    if UNSUPPORTED_SQL.search(value):
        masked = None if PROTECTED_SQL.search(value) or SIGNATURE.search(value) else _redact_remote_comment_text(value, sql_literals=True)
        if masked is None or UNSUPPORTED_SQL.search(masked[0]):
            return SourceFile(path, identity(path, "excluded"), None, "ORACLE_DDL_SENSITIVE_OR_REMOTE")
        value, literal_redacted = masked
        redaction_status = "ORACLE_DDL_SQL_LITERAL_COMMENT_REDACTED" if literal_redacted else "ORACLE_DDL_COMMENT_REDACTED"
    file = inspect(path, value.encode(), Limits(), kind="ddl_export")
    if file.text is None:
        return SourceFile(path, identity(path, file.status), None, file.status)
    if redaction_status:
        return SourceFile(file.path, file.sha256, file.text, redaction_status)
    return file


def _optional_rows(cursor, guard, query, binds):
    import oracledb

    try:
        guard()
        cursor.execute(query, binds)
        result = []
        while True:
            rows = cursor.fetchmany(PAGE_SIZE)
            guard()
            result.extend(rows)
            if len(result) > MAX_ANNOTATIONS:
                raise ValueError("ORACLE_METADATA_LIMIT")
            if len(rows) < PAGE_SIZE:
                return result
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


def _gap(path, reason):
    return SourceFile(path, identity(path, reason), None, reason)


def _object_folder(row):
    owner, kind, name = row[:3]
    return f"oracle-live/{_segment(owner)}/{kind.replace(' ', '_').lower()}/{_segment(name)}"


def _acquire_object(cursor, guard, row, schemas, missing_body):
    import oracledb

    owner, kind, name, _obj_id, status, _changed_at = row
    folder = _object_folder(row)
    path = relative_path(f"{folder}/ddl.sql")
    try:
        file = _definition(path, _ddl(cursor, guard, owner, kind, name))
    except ValueError as error:
        if str(error) not in {"ORACLE_DDL_LIMIT", "ORACLE_DDL_UNAVAILABLE"}:
            raise
        file = _gap(path, str(error))
    except oracledb.Error as error:
        code = getattr(error.args[0], "full_code", "") if error.args else ""
        if code not in {"ORA-00942", "ORA-01031", "ORA-31603", "ORA-31608"}:
            raise
        file = _gap(path, ORACLE_FAILURES[code])
    if status != "VALID" and file.text is not None:
        file = SourceFile(file.path, file.sha256, file.text, "ORACLE_OBJECT_INVALID")
    files = [file]
    if missing_body:
        files.append(_gap(f"{folder}/govde-durumu.sql", "ORACLE_PACKAGE_BODY_NOT_VISIBLE"))
    if file.text is None:
        return files
    dependency, gaps = _annotations(cursor, guard, owner, kind, name, schemas)
    if dependency["depends_on"]:
        files.append(inspect(f"{folder}/dependencies.json", canonical(dependency).encode(), Limits()))
    for index, reason in enumerate(sorted(set(gaps))):
        files.append(_gap(f"{folder}/iliski-{index}.sql", reason))
    if kind not in {"TABLE", "VIEW"}:
        return files
    comments = _optional_rows(cursor, guard, COMMENTS, {"owner": owner, "object_name": name})
    if comments is None:
        files.append(_gap(f"{folder}/yorum-durumu.sql", "ORACLE_COMMENTS_DENIED"))
        return files
    safe_comments = []
    for column, remark in comments:
        if not safe_text(remark, 4000) or SIGNATURE.search(remark) or (column is not None and not safe_text(column, 128)):
            continue
        caption = owner + "." + name + ("." + column if column else "")
        safe_comments.append(f"{caption}: {remark}")
    if len(safe_comments) != len(comments):
        files.append(_gap(f"{folder}/yorum-durumu.sql", "ORACLE_COMMENT_EXCLUDED"))
    if safe_comments:
        files.append(inspect(f"{folder}/yorumlar.txt", "\n".join(safe_comments).encode(), Limits()))
    return files


def _acquire_group(target, password, pending, scope, keys, stopped, save):
    timeouts_ms = (8000, 16000, 24000)
    position, attempt = 0, 0
    while position < len(pending):
        reading_object = False
        try:
            with session(target, password, stopped, timeout_ms=timeouts_ms[attempt]) as (cursor, guard, _version):
                while position < len(pending):
                    guard()
                    row = pending[position]
                    owner, kind, name = row[:3]
                    missing_body = kind == "PACKAGE" and "PACKAGE BODY" in scope[1] and (owner, "PACKAGE BODY", name) not in keys
                    reading_object = True
                    files = _acquire_object(cursor, guard, row, scope[0], missing_body)
                    reading_object = False
                    save(row, files)
                    position += 1
                    attempt = 0
        except ValueError as error:
            reason = str(error)
            if reason not in RETRYABLE:
                raise
            attempt += 1
            if attempt < len(timeouts_ms):
                continue
            if reason != "ORACLE_TIMEOUT" or not reading_object:
                raise
            row = pending[position]
            save(row, [_gap(f"{_object_folder(row)}/ddl.sql", "ORACLE_OBJECT_TIMEOUT")])
            position += 1
            attempt = 0


def acquire(target, password, schemas, kinds, name, stopped=None, *, checkpoint=None):
    scope = scope_values(target, schemas, kinds, name)
    before = _inventory(target, password, *scope, stopped)
    objects, excluded, observed = before
    if not objects:
        raise ValueError("ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE")
    signal = _signal(target, scope, before)
    keys = {row[:3] for row in objects}
    keys.update(row[:3] for row in excluded if row[-1] == APPROVED_SCOPE_EXCLUSION)
    approved_count = sum(row[-1] == APPROVED_SCOPE_EXCLUSION for row in excluded)
    files, size = [], 0
    outcomes = Counter()
    counts = Counter((row[0], row[1], row[-1]) for row in excluded)
    for owner in set(scope[0]) - set(observed):
        counts[owner, "", "ORACLE_SCHEMA_EMPTY_OR_INACCESSIBLE"] += 1
    blocking_exclusions = {"ORACLE_IDENTIFIER_UNSUPPORTED", "ORACLE_SCHEMA_EMPTY_OR_INACCESSIBLE"}
    for index, reason in enumerate(sorted({row[-1] for row in counts} & blocking_exclusions)):
        files.append(_gap(f"oracle-live/kapsam/{index}.sql", reason))
    if checkpoint:
        checkpoint.start(signal, before)
    for start in range(0, len(objects), GROUP_SIZE):
        _check_stop(stopped)
        group = objects[start:start + GROUP_SIZE]
        records = {row: saved for row in group if checkpoint and (saved := checkpoint.load(row)) is not None}

        def save(row, results):
            _check_stop(stopped)
            records[row] = results
            if checkpoint and results[0].text is not None:
                checkpoint.save(row, results)

        pending = [row for row in group if row not in records]
        if pending:
            _acquire_group(target, password, pending, scope, keys, stopped, save)
        for row in group:
            result = records[row]
            definition = result[0]
            counts[row[0], row[1], definition.status] += 1
            outcomes["acquired" if definition.text is not None else "unavailable"] += 1
            files.extend(result)
            size += sum(len(file.text.encode()) for file in result if file.text is not None)
            if size > MAX_SNAPSHOT_BYTES:
                raise ValueError("ORACLE_SNAPSHOT_LIMIT")
        if checkpoint:
            checkpoint.progress(len(objects), start + len(group), outcomes)
    if before != _inventory(target, password, *scope, stopped):
        raise ValueError("ORACLE_METADATA_CHANGED")
    if not outcomes["acquired"]:
        raise ValueError("ORACLE_DDL_UNAVAILABLE")
    if checkpoint:
        checkpoint.finish({
            "discovered": len(objects) + len(excluded), "selected": len(objects),
            "acquired": outcomes["acquired"], "unavailable": outcomes["unavailable"],
            "excluded": len(excluded),
            **({"approved_exclusions": approved_count} if approved_count else {}),
            "by_schema_type": [[owner, kind, status, count] for (owner, kind, status), count in sorted(counts.items())],
        })
    return signal, tuple(sorted(files, key=lambda file: file.path))
