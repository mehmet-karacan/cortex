"""Açık analiz birimlerinin doğrudan kaynak sözdizimiyle kapsanabilen kısmı."""
from collections import defaultdict
from pathlib import PurePosixPath
import re

from sqlglot import exp, parse_one
from sqlglot.errors import SqlglotError

from apps.management.analysis_plan import CODE_TOKENS, SQL_TOKENS, SQL_SUFFIXES, _mask_token, _safe_context
from packages.compiler.build import _proof, _scope
from packages.compiler.ingest import SIGNATURE, digest
from packages.compiler.model import Proof, canonical, identity
from packages.contracts import parse_json


TARGET_UNCERTAINTY = {"UNRESOLVED_TARGET", "AMBIGUOUS_TARGET", "CONFLICTING_EVIDENCE"}
ODI_EXPRESSIONS = {"ITxtMap", "ITxtSql", "Txt", "DefITxt", "ColITxt"}
SQL_CONTEXTS = {"oracle_sql_comparison": "business_rule", "oracle_sql_aggregate": "transformation"}
ODI_NATIVE_MAPPING = re.compile(r"(?:Snp[A-Za-z]+|physical_[a-z_]+)(?:\.[0-9]+)+\s+→\s+"
                                r"(?:Snp[A-Za-z]+|physical_[a-z_]+)(?:\.[0-9]+)+")


def _safe_text(value, tokens):
    if not value or SIGNATURE.search(value):
        return None
    result = _safe_context(tokens.sub(_mask_token, value)).strip()
    if not result or len(result) > 16000 or SIGNATURE.search(result):
        return None
    return result


class SourceSlices:
    def __init__(self, sources):
        self.files = {(source.key, item.path): item for source in sources for item in source.files
                      if item.status == "ACCEPTED" and item.text is not None}
        self.checked = {}
        self.java_methods = {}

    def text(self, proof):
        key = proof["source"], proof["path"]
        item = self.files.get(key)
        if not item or item.sha256 != proof["source_hash"]:
            return None
        if key not in self.checked:
            raw = item.text.encode("utf-8")
            self.checked[key] = item.sha256 in {digest(raw), digest(b"\xef\xbb\xbf" + raw)}
        return item.text if self.checked[key] else None

    def sql(self, proof):
        locator = proof["locator"]
        source = self.text(proof)
        first, last = locator.get("sql_start"), locator.get("sql_end")
        if (source is None or PurePosixPath(proof["path"]).suffix.lower() not in SQL_SUFFIXES
                or type(first) is not int or type(last) is not int or not 0 <= first < last <= len(source)):
            return None
        if (1 + source.count("\n", 0, first) != locator.get("line_start")
                or 1 + source.count("\n", 0, last - 1) != locator.get("line_end")):
            return None
        snippet = source[first:last]
        if re.search(r"(?i)\bN?Q'", snippet):
            return None
        return _safe_text(snippet, SQL_TOKENS)

    def java_condition(self, proof):
        source = self.text(proof)
        if source is None:
            return None
        raw = source.encode("utf-8")
        locator = proof["locator"]

        def slice_at(first, last, start_line, end_line):
            if (type(first) is not int or type(last) is not int or not 0 <= first < last <= len(raw)
                    or 1 + raw.count(b"\n", 0, first) != start_line
                    or 1 + raw.count(b"\n", 0, last - 1) != end_line):
                return None
            try:
                return _safe_text(raw[first:last].decode("utf-8"), CODE_TOKENS)
            except UnicodeDecodeError:
                return None

        condition = slice_at(locator.get("start_byte"), locator.get("end_byte"), locator.get("line_start"), locator.get("line_end"))
        if not condition:
            return None
        if "consequence_start_byte" in locator:
            outcome = slice_at(locator["consequence_start_byte"], locator.get("consequence_end_byte"),
                               locator.get("consequence_line_start"), locator.get("consequence_line_end"))
            if not outcome:
                return None
            return f"Koşul: {condition}\nDoğru dalın kaynak ifadesi: {outcome}"
        return f"Koşul: {condition}"

    def java_method(self, proof):
        from packages.compiler.source_code import java_parameter_type, parse_code, text

        source = self.text(proof)
        if source is None or PurePosixPath(proof["path"]).suffix != ".java":
            return None
        key = proof["source"], proof["path"]
        if key not in self.java_methods:
            if len(self.java_methods) >= 16:
                self.java_methods.pop(next(iter(self.java_methods)))
            root = parse_code(source.encode("utf-8"), "java")
            methods = {}
            if not root.has_error:
                namespace = next((text(node.named_children[0]) for node in root.named_children
                                  if node.type == "package_declaration"), "")
                for cls in (node for node in root.named_children if node.type == "class_declaration"):
                    name = ".".join(filter(None, (namespace, text(cls.child_by_field_name("name")))))
                    body = cls.child_by_field_name("body")
                    if body is None:
                        continue
                    for method in (node for node in body.named_children if node.type == "method_declaration"):
                        params = method.child_by_field_name("parameters")
                        types = [java_parameter_type(parameter) for parameter in params.named_children if not parameter.is_extra]
                        signature = f"{name}.{text(method.child_by_field_name('name'))}({','.join(types)})"
                        if all(types) and method.child_by_field_name("body") is not None:
                            methods[signature] = (method.start_point.row + 1, method.end_point.row + 1, text(method))
            self.java_methods[key] = methods
        found = self.java_methods[key].get(proof["excerpt"])
        if not found or found[:2] != (proof["locator"].get("line_start"), proof["locator"].get("line_end")):
            return None
        return _safe_text(found[2], CODE_TOKENS)


def _parse_sql(text):
    try:
        return parse_one(text, read="oracle") if text else None
    except (SqlglotError, ValueError, RecursionError):
        return None


def _sql_facts(code):
    from packages.compiler.oracle import _without_oracle_view_modifiers

    if not code:
        return None
    normalized = _without_oracle_view_modifiers(code)
    tree = _parse_sql(normalized)
    if isinstance(tree, exp.Create) and tree.args.get("kind") == "VIEW" and isinstance(tree.expression, exp.Query):
        tree = tree.expression
    if not isinstance(tree, (exp.Query, exp.Insert, exp.Update, exp.Delete, exp.Merge)):
        return None
    facts = [("process", "Statik SQL ifadesi", code)]
    for node in tree.walk():
        if isinstance(node, (exp.Where, exp.Having, exp.Qualify)):
            facts.append(("business_rule", "SQL koşulu", node.this.sql(dialect="oracle")))
        elif isinstance(node, exp.Join) and node.args.get("on") is not None:
            facts.append(("business_rule", "SQL birleştirme koşulu", node.args["on"].sql(dialect="oracle")))
        elif isinstance(node, (exp.Select, exp.Update, exp.Values)):
            for item in node.expressions:
                if not isinstance(item, (exp.Column, exp.Star, exp.Identifier)):
                    facts.append(("transformation", "SQL hesap veya atama ifadesi", item.sql(dialect="oracle")))
    if any(not text or len(text) > 16000 or SIGNATURE.search(text) for _, _, text in facts):
        return None
    return tuple(dict.fromkeys(facts))


def _odi_fact(proof):
    field = proof["locator"].get("field")
    text = proof["excerpt"].strip()
    if field not in ODI_EXPRESSIONS:
        return None
    tree = _parse_sql(text)
    if isinstance(tree, (exp.Query, exp.Insert, exp.Update, exp.Delete, exp.Merge)):
        return _sql_facts(text)
    if not isinstance(tree, exp.Expression) or isinstance(tree, (exp.Command, exp.DDL, exp.DML, exp.Table, exp.Identifier)):
        return None
    if field == "ITxtSql" and not isinstance(tree, (exp.Predicate, exp.And, exp.Or, exp.Not, exp.Paren)):
        return None
    return (("business_rule", "ODI koşulu", text),) if field == "ITxtSql" else (("transformation", "ODI kaynak ifadesi", text),)


def _publish(database, anchor, fact, source_proof, proof_id, anchor_row, scopes, file_id, locator):
    kind, title, body = fact
    required = set(scopes) | set(parse_json(anchor_row[3]))
    visibility = _scope(database, required)
    # Kaynak konumu ve ifade metni birlikte deterministik kimliği belirler.
    identifier = identity("source-syntax-fact-v1", anchor, kind, source_proof["source_hash"], locator, body, visibility)
    name = f"{anchor_row[1][:100]} · {title} · {identifier[:16]}"
    evidence = _proof(database, file_id, source_proof["path"], Proof(locator, body), source_proof["scopes"], "PARSER")
    inserted = database.execute("INSERT OR IGNORE INTO entity VALUES (?,?,?,?,?,?,?,?,?)",
        (identifier, file_id, visibility, kind, name, name, title,
         canonical({"source_syntax": {"anchor_id": anchor, "evidence_id": proof_id, "method": "PARSER"}}), "VERIFIED")).rowcount
    if inserted:
        database.execute("INSERT INTO entity_evidence VALUES (?,?,'definition')", (identifier, evidence))
        chunk = database.execute("INSERT INTO chunk(entity_id,visibility_scope,chunk_key,title,body,content_hash,verification_status) "
            "VALUES (?,?,?,?,?,?,'VERIFIED')", (identifier, visibility, identity(identifier, "definition"), title, body, digest(body.encode()))).lastrowid
        database.execute("INSERT INTO chunk_evidence VALUES (?,?)", (chunk, evidence))
    database.execute("INSERT OR IGNORE INTO entity_evidence VALUES (?,?,'context')", (identifier, proof_id))
    relation = identity(anchor, identifier, "declares", "REFERENCE")
    state = "VERIFIED" if anchor_row[2] == "VERIFIED" else "CANDIDATE"
    database.execute("INSERT OR IGNORE INTO relation VALUES (?,?,?,?,? ,?,'REFERENCE',?)",
        (relation, anchor, identifier, visibility, "declares", state, "Doğrudan kaynak ifadesi."))
    database.executemany("INSERT OR IGNORE INTO relation_evidence VALUES (?,?)", [(relation, evidence), (relation, proof_id)])
    return inserted


def _metadata_only(component, unit, proofs, definitions, verified, anchors):
    """Yürütülebilir içerik bulunmayan, tamamı ayrıştırıcı bildirimi olan pencere."""
    for key in unit["evidence_ids"]:
        if key not in verified or key not in proofs:
            return False
        locator = proofs[key]["locator"]
        context, field = locator.get("context_kind"), locator.get("field")
        if "sql_start" in locator or context not in {None, "java_explicit_imports"}:
            return False
        owners = [anchors[item] for item in definitions[key] & set(unit["entities"]) if item in anchors]
        if component == "db":
            if field is not None or not owners or any(row[0] not in {"routine", "package", "oracle_type"}
                    or row[0] != "oracle_type" and parse_json(row[4]).get("declaration_part") != "spec" for row in owners):
                return False
        elif component == "backend":
            if field is not None or context is None and (not owners or any(row[0] not in {"backend_class", "endpoint"} for row in owners)):
                return False
        elif component == "odi":
            if unit["kind"] not in {"odi_procedure", "odi_package", "odi_scenario"} or field not in {None, "ITrt", "Parent", "IProc"}:
                return False
        else:
            return False
    return bool(unit["evidence_ids"])


def resolve_source_facts(database, index, sources):
    from apps.management.analysis_repair import _proofs

    units = [(batch, unit) for batch in index["batches"] for unit in batch["units"] if unit["state"] == "OPEN"
             and unit.get("reason") not in TARGET_UNCERTAINTY]
    needed = {key for _, unit in units for key in unit["evidence_ids"]}
    proofs = _proofs(database, needed)
    bindings, verified, existing, definitions, native_mappings = defaultdict(set), set(), set(), defaultdict(set), set()
    for evidence, origin, target, status, kind in database.execute(
        "SELECT l.evidence_id,r.from_entity_id,r.to_entity_id,r.verification_status,r.kind FROM relation_evidence l JOIN relation r ON r.id=l.relation_id"):
        if evidence in needed:
            bindings[evidence].update((origin, target))
            if status == "VERIFIED":
                verified.add(evidence)
                if kind == "maps_to":
                    native_mappings.add(evidence)
    for evidence, identifier, status, kind, link in database.execute(
        "SELECT l.evidence_id,e.id,e.verification_status,e.kind,l.claim_kind FROM entity_evidence l JOIN entity e ON e.id=l.entity_id"):
        if evidence in needed:
            bindings[evidence].add(identifier)
            if link == "definition":
                definitions[evidence].add(identifier)
            if status == "VERIFIED":
                verified.add(evidence)
                if kind in {"business_rule", "transformation", "process"} and link == "definition":
                    existing.add(evidence)
    anchors = {row[0]: row[1:] for row in database.execute(
        "SELECT e.id,e.kind,e.qualified_name,e.verification_status,p.required_scopes_json,e.properties_json FROM entity e "
        "JOIN visibility_policy p ON p.id=e.visibility_scope")}
    file_ids = {(source, path): identifier for identifier, source, path in database.execute(
        "SELECT f.id,s.source_key,f.relative_path FROM source_file f JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id")}
    slices = SourceSlices(sources)
    complete, metadata, planned, sql_cache = set(), set(), {}, {}
    for batch, unit in units:
        collected = []
        semantic_covered = False
        for key in unit["evidence_ids"]:
            proof = proofs.get(key)
            candidates = set(unit["entities"]) & bindings[key]
            if not proof or not candidates:
                break
            locator = proof["locator"]
            context, field = locator.get("context_kind"), locator.get("field")
            anchor = min(candidates, key=lambda item: (anchors[item][2] != "VERIFIED", item not in definitions[key],
                                                        anchors[item][0] != unit["kind"], item))
            facts = None
            source_locator = locator
            if key in existing:
                semantic_covered = True
                continue
            if context == "oracle_dynamic_sql":
                break
            if context in SQL_CONTEXTS:
                facts = ((SQL_CONTEXTS[context], "Oracle ayrıştırıcı kaynak olgusu", proof["excerpt"]),)
            elif "sql_start" in locator:
                token = proof["source_hash"], proof["path"], locator["sql_start"], locator["sql_end"]
                if token not in sql_cache:
                    sql_cache[token] = _sql_facts(slices.sql(proof))
                facts = sql_cache[token]
                source_locator = {key: locator[key] for key in ("path", "line_start", "line_end", "sql_start", "sql_end")}
            elif context == "java_condition":
                text = slices.java_condition(proof)
                facts = (("business_rule", "Java kaynak koşulu", text),) if text else None
            elif context == "java_integer_comparison":
                facts = (("business_rule", "Java sayısal koşulu", proof["excerpt"]),)
            elif anchor in definitions[key] and anchors[anchor][0] == "backend_method":
                text = slices.java_method(proof)
                if text:
                    facts = (("process", "Java yöntem kaynak gövdesi", text),)
            elif field == "ITxtMap" and key in native_mappings and ODI_NATIVE_MAPPING.fullmatch(proof["excerpt"].strip()):
                semantic_covered = True
                continue
            elif field in ODI_EXPRESSIONS:
                facts = _odi_fact(proof)
            elif unit["kind"] == "document_section" and key in verified:
                # Belge bölümü metni doğrudan kaynak olgusudur.
                semantic_covered = True
                continue
            elif batch["component"] == "frontend" and anchors[anchor][0] == "frontend_component":
                props = parse_json(anchors[anchor][4])
                if props.get("http_method") and props.get("route"):
                    text = f"{props['http_method']} {props['route']}"
                    if text == proof["excerpt"] and not SIGNATURE.search(text):
                        facts = (("process", "HTTP kaynak çağrısı", text),)
                elif key in verified:
                    continue
            elif key in verified:
                # Bildirim ve doğrulanmış yapısal bağ mevcut katalogda zaten kaynak olgusudur.
                continue
            if not facts:
                break
            semantic_covered = True
            file_id = file_ids[proof["source"], proof["path"]]
            for fact in facts:
                collected.append((anchor, fact, proof, key, file_id, source_locator))
        else:
            # Yürütülebilir dil biriminde sırf bildirim kaydı davranış analizi sayılmaz.
            if not semantic_covered:
                if unit["kind"] not in {"odi_package", "odi_scenario", "odi_variable"} and not _metadata_only(
                        batch["component"], unit, proofs, definitions, verified, anchors):
                    continue
                metadata.add(unit["id"])
            complete.add(unit["id"])
            for anchor, fact, proof, key, file_id, locator in collected:
                token = identity(anchor, fact, proof["source_hash"], locator)
                planned.setdefault(token, (anchor, fact, proof, key, file_id, locator))
    count = 0
    for anchor, fact, proof, key, file_id, locator in planned.values():
        count += _publish(database, anchor, fact, proof, key, anchors[anchor], proof["scopes"], file_id, locator)
    return complete, count, len(metadata)
