"""Kaynaklar arası açık statik kimlikleri kaynak kanıtıyla bağlar."""
from collections import Counter, defaultdict
import json
import re

from sqlglot import exp, parse_one
from sqlglot.errors import SqlglotError

from packages.compiler.ingest import SIGNATURE, digest
from packages.compiler.model import Proof, identity
from packages.knowledge.catalog import oracle_key


def _records(database, kinds):
    return database.execute(
        "SELECT e.id,e.kind,e.lookup_key,e.display_name,e.properties_json,e.visibility_scope,"
        "e.verification_status,f.id,f.relative_path,s.source_key "
        "FROM entity e JOIN source_file f ON f.id=e.source_file_id "
        "JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id "
        "WHERE e.kind IN (SELECT value FROM json_each(?)) ORDER BY e.id", (json.dumps(kinds),)
    ).fetchall()


def _definition(database, identifier):
    rows = database.execute(
        "SELECT e.id,e.visibility_scope,e.excerpt,e.excerpt_sha256 FROM entity_evidence l "
        "JOIN evidence e ON e.id=l.evidence_id WHERE l.entity_id=? AND l.claim_kind='definition' "
        "AND e.derivation_method IN ('PARSER','REFERENCE')", (identifier,)
    ).fetchall()
    return [(row[0], row[1]) for row in rows if digest(row[2].encode()) == row[3] and not SIGNATURE.search(row[2])]


def _oracle_objects(database):
    objects = defaultdict(list)
    for row in _records(database, ["table", "view", "column", "routine", "package"]):
        if row[6] != "VERIFIED":
            continue
        key = oracle_key(row[2])
        if key and "." in key:
            objects[key].append(row)
    return objects


def _edge(database, origin, target, kind, status, explanation, extra=()):
    from packages.compiler.build import _scope

    if origin[9] == target[9] or origin[0] == target[0]:
        return False
    first, second = _definition(database, origin[0]), _definition(database, target[0])
    if not first or not second:
        return False
    proofs = first + second + list(extra)
    scopes = {origin[5], target[5], *(scope for _, scope in proofs)}
    required = {value for scope in scopes for (encoded,) in database.execute(
        "SELECT required_scopes_json FROM visibility_policy WHERE id=?", (scope,)) for value in json.loads(encoded)}
    visibility = _scope(database, required)
    identifier = identity(origin[0], target[0], kind, "REFERENCE")
    current = database.execute("SELECT visibility_scope FROM relation WHERE id=?", (identifier,)).fetchone()
    if current and current[0] != visibility:
        return False
    inserted = database.execute(
        "INSERT OR IGNORE INTO relation VALUES (?,?,?,?,?,?,?,?)",
        (identifier, origin[0], target[0], visibility, kind, status, "REFERENCE", explanation),
    ).rowcount
    database.executemany("INSERT OR IGNORE INTO relation_evidence VALUES (?,?)",
                         [(identifier, key) for key, _ in proofs])
    return bool(inserted)


def _unique(objects, key, kinds):
    choices = [row for row in objects.get(key, ()) if row[1] in kinds]
    return choices[0] if len(choices) == 1 else None


def _odi(database, objects, counts):
    for row in _records(database, ["odi_physical_datastore", "odi_physical_column"]):
        if row[6] != "VERIFIED" or json.loads(row[4]).get("technology") == "FILE":
            continue
        key = oracle_key(row[3])
        kinds = {"table", "view"} if row[1] == "odi_physical_datastore" else {"column"}
        target = _unique(objects, key, kinds) if key else None
        if target and _edge(database, row, target, "maps_to", "VERIFIED",
                            "ODI fiziksel şema ve nesne adı DDL tanımıyla bire bir eşleşir."):
            counts["odi_ddl"] += 1


def _http(database, counts):
    endpoints, clients = defaultdict(list), []
    for row in _records(database, ["endpoint", "frontend_component"]):
        properties = json.loads(row[4])
        route, verb = properties.get("route"), properties.get("http_method")
        if not route or not verb or not re.fullmatch(r"/[A-Za-z0-9_.\-/]+", route):
            continue
        if row[1] == "endpoint" and row[6] == "VERIFIED":
            endpoints[verb].append((route, row))
        elif row[1] == "frontend_component":
            clients.append((route, verb, row))
    matches, prefixes = [], Counter()
    for route, verb, client in clients:
        choices = [(path, row) for path, row in endpoints[verb] if client[9] != row[9] and route.endswith(path)
                   and len(path.strip("/").split("/")) >= 2]
        if not choices:
            continue
        longest = max(len(path) for path, _ in choices)
        choices = [(path, row) for path, row in choices if len(path) == longest]
        if len(choices) != 1:
            continue
        path, target = choices[0]
        prefix = route[:-len(path)]
        prefixes[client[9], target[9], prefix] += 1
        matches.append((client, target, prefix))
    for client, target, prefix in matches:
        # Ortak önek bir dağıtım yapılandırması değildir. Aday bağın iki uç
        # kanıtı, tam HTTP yöntemi ve benzersiz yol sonu ile sınırlıdır.
        if prefix and prefixes[client[9], target[9], prefix] < 2:
            continue
        explanation = ("HTTP yöntemi ve açık göreli yol eşleşir. Ortak uygulama önekinin dağıtım eşlemesi açık."
                       if prefix else "HTTP yöntemi ve tam göreli yol eşleşir.")
        if _edge(database, client, target, "consumes_api", "CANDIDATE", explanation):
            counts["http"] += 1


def _sql_tables(sql):
    if SIGNATURE.search(sql) or not re.match(r"\s*(?:SELECT|WITH)\b", sql, re.I):
        return set()
    try:
        tree = parse_one(sql, read="oracle")
    except (SqlglotError, ValueError, RecursionError):
        return set()
    if not isinstance(tree, exp.Query):
        return set()
    return {oracle_key(f"{table.db}.{table.name}") for table in tree.find_all(exp.Table)
            if table.db and not table.catalog and isinstance(table.this, exp.Identifier)
            and not table.this.args.get("quoted") and not table.args["db"].args.get("quoted")}


def _reports(database, objects, counts):
    for row in _records(database, ["report_query"]):
        for (excerpt,) in database.execute(
            "SELECT e.excerpt FROM entity_evidence l JOIN evidence e ON e.id=l.evidence_id "
            "WHERE l.entity_id=? AND l.claim_kind='definition'", (row[0],)):
            for key in _sql_tables(excerpt):
                target = _unique(objects, key, {"table", "view"})
                if target and _edge(database, row, target, "reads", "VERIFIED",
                                    "Rapor sorgusunda şema nitelikli DDL nesnesi açıkça okunur."):
                    counts["report_ddl"] += 1


def _annotations(node):
    modifiers = next((child for child in node.named_children if child.type == "modifiers"), None)
    if modifiers:
        yield from (child for child in modifiers.named_children if child.type == "annotation")


def _annotation_values(node):
    from packages.compiler.source_code import text

    arguments = node.child_by_field_name("arguments")
    result = {}
    for child in arguments.named_children if arguments else ():
        if child.type == "element_value_pair":
            result[text(child.child_by_field_name("key"))] = child.child_by_field_name("value")
        elif child.type == "string_literal":
            result["value"] = child
    return result


def _literal(node):
    if node is None or node.type != "string_literal":
        return None
    try:
        value = json.loads(node.text.decode())
    except (UnicodeError, ValueError):
        return None
    return value if isinstance(value, str) and not SIGNATURE.search(value) else None


def _java(database, objects, sources, counts):
    from packages.compiler.build import _proof
    from packages.compiler.source_code import java_parameter_type, parse_code, text

    by_file = defaultdict(dict)
    for row in _records(database, ["backend_class", "backend_method"]):
        by_file[row[9], row[8]][row[2]] = row
    unqualified = defaultdict(list)
    for key, rows in objects.items():
        for row in rows:
            if row[1] in {"table", "view"}:
                unqualified[key.rsplit(".", 1)[-1]].append(row)

    def connect(origin, annotation, target, kind, status, explanation, source):
        if target is None or origin is None or origin[9] == target[9]:
            return
        excerpt = text(annotation)
        if len(excerpt.encode()) > 1600 or SIGNATURE.search(excerpt):
            return
        evidence = _proof(database, origin[7], origin[8], Proof(
            {"line_start": annotation.start_point.row + 1, "line_end": annotation.end_point.row + 1}, excerpt),
            source.scopes, "REFERENCE")
        scope = database.execute("SELECT visibility_scope FROM evidence WHERE id=?", (evidence,)).fetchone()[0]
        if _edge(database, origin, target, kind, status, explanation, [(evidence, scope)]):
            counts["java_ddl"] += 1

    for source in sources:
        for item in source.files:
            entities = by_file.get((source.key, item.path))
            if not entities or not item.path.endswith(".java") or not item.text or not re.search(r"@(Table|Query)\b", item.text):
                continue
            checksum = database.execute("SELECT content_sha256 FROM source_file WHERE id=?", (next(iter(entities.values()))[7],)).fetchone()
            if not checksum or checksum[0] != item.sha256:
                continue
            root = parse_code(item.text.encode(), "java")
            if root.has_error:
                continue
            imports = {text(child).removeprefix("import ").removesuffix(";").strip()
                       for child in root.named_children if child.type == "import_declaration"}
            package = next((text(child.named_children[0]) for child in root.named_children
                            if child.type == "package_declaration"), "")
            jpa_table = bool(imports & {"jakarta.persistence.Table", "javax.persistence.Table", "jakarta.persistence.*", "javax.persistence.*"})
            spring_query = "org.springframework.data.jpa.repository.Query" in imports
            for cls in (child for child in root.named_children if child.type == "class_declaration"):
                name = ".".join(filter(None, (package, text(cls.child_by_field_name("name")))))
                if jpa_table:
                    for annotation in _annotations(cls):
                        if text(annotation.child_by_field_name("name")) != "Table":
                            continue
                        values = _annotation_values(annotation)
                        label, schema = _literal(values.get("name")), _literal(values.get("schema"))
                        key = oracle_key(label) if label else None
                        if not key:
                            continue
                        if schema and oracle_key(schema) and "." not in schema and "." not in key:
                            target = _unique(objects, f"{oracle_key(schema)}.{key}", {"table", "view"})
                            status, reason = "VERIFIED", "JPA Table bildirimi şema ve tablo adını açıkça bağlar."
                        elif "." in key:
                            target = _unique(objects, key, {"table", "view"})
                            status, reason = "VERIFIED", "JPA Table bildirimi şema nitelikli nesne adını taşır."
                        else:
                            choices = unqualified.get(key, ())
                            target = choices[0] if len(choices) == 1 else None
                            status, reason = "CANDIDATE", "JPA tablo adı tek DDL adıyla eşleşir. Etkin şema belirsiz."
                        connect(entities.get(name), annotation, target, "binds", status, reason, source)
                body = cls.child_by_field_name("body")
                if not spring_query or body is None:
                    continue
                for method in (node for node in body.named_children if node.type == "method_declaration"):
                    parameters = method.child_by_field_name("parameters")
                    types = [java_parameter_type(parameter) for parameter in parameters.named_children if not parameter.is_extra]
                    signature = f"{name}.{text(method.child_by_field_name('name'))}({','.join(types)})"
                    if signature not in entities:
                        continue
                    for annotation in _annotations(method):
                        if text(annotation.child_by_field_name("name")) != "Query":
                            continue
                        values = _annotation_values(annotation)
                        if text(values.get("nativeQuery")) != "true":
                            continue
                        sql = _literal(values.get("value"))
                        for key in _sql_tables(sql) if sql else ():
                            target = _unique(objects, key, {"table", "view"})
                            connect(entities[signature], annotation, target, "reads", "VERIFIED",
                                    "Java native sorgusu şema nitelikli DDL nesnesini okur.", source)


def resolve_cross_source(database, sources=()):
    counts = Counter()
    objects = _oracle_objects(database)
    _odi(database, objects, counts)
    _http(database, counts)
    _reports(database, objects, counts)
    _java(database, objects, sources, counts)
    return dict(counts)
