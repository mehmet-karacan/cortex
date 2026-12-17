import json
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from apps.management.cache import ParserCache
from apps.management.registry import new_project, transaction
from packages.compiler.build import Source, analyze, build_package
from packages.compiler.ingest import Limits, digest, file_status, inspect
from packages.compiler.source_code import JAVA_CONDITION_LIMIT, analyze_source
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog


class CodeTests(unittest.TestCase):
    def test_web_query_builder_uses_its_immutable_current_file_path(self):
        body = """export const base = '/api/history';
function makeQuery(query) { return `${base}?${query}`; }
fetch(makeQuery(criteria));"""
        result = analyze_source(body, "History.ts")
        self.assertFalse(result.gaps)
        self.assertEqual(result.relations[0].target, ("http_endpoint", "GET /api/history"))
        self.assertEqual([p.locator["line_start"] for p in result.entities[0].context_proofs], [1, 2])
        for changed in (
            body.replace("const base", "let base"),
            body.replace("function makeQuery", "async function makeQuery"),
            body.replace("return ", "if (query) return someOtherPath(); return "),
            body.replace("fetch(makeQuery(criteria));", "function read(base) { fetch(makeQuery(criteria)); }"),
            body.replace("}?${query}", "}/${query}"),
        ):
            with self.subTest(changed=changed):
                result = analyze_source(changed, "History.ts")
                self.assertEqual(result.gaps, ["WEB_DYNAMIC_HTTP_UNRESOLVED"])
                self.assertFalse(result.relations)

    def test_jsx_text_ampersand_preserves_component_and_rejects_other_syntax_errors(self):
        valid = "export function Login() { return <p>Sign in & help</p>; }"
        accepted = analyze_source(valid, "Login.tsx")
        self.assertEqual(accepted.gaps, [])
        self.assertEqual([entity.display for entity in accepted.entities], ["Login"])
        rejected = analyze_source(valid.replace("return", "const invalid = ; return"), "Login.tsx")
        self.assertEqual(rejected.gaps, ["CODE_SYNTAX_UNRESOLVED"])
        self.assertFalse(rejected.entities)

    def test_next_app_route_links_to_its_own_source(self):
        def source(key, paths):
            files = tuple(inspect(path, body.encode(), Limits(), kind="git") for path, body in paths.items())
            return Source(key, "git", key, "ref", files, ("catalog:read",))

        route = "src/app/api/report/route.ts"
        handler = "export async function GET() { return Response.json({}); }"
        call = "fetch('/api/report'); fetch('/api/hidden');"
        hidden = "async function GET() { return Response.json({}); }"
        frontend = source("frontend", {"home.tsx": call, route: handler, "src/app/api/hidden/route.ts": hidden})
        partner = source("partner-ui", {route: handler})
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "package"
            build_package(path, "gpu", "routes", (frontend, partner))
            _, db = open_package(path, "gpu")
            with closing(db):
                rows = db.execute("""SELECT s.source_key,r.verification_status FROM relation r
                    JOIN entity e ON e.id=r.to_entity_id JOIN source_file f ON f.id=e.source_file_id
                    JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id
                    WHERE r.kind='consumes_api'""").fetchall()
                self.assertEqual(rows, [("frontend", "CANDIDATE")])

    def test_next_app_matches_one_encoded_segment_by_method_and_source(self):
        route = "src/app/api/report/[id]/route.ts"
        handler = "export async function GET() { return Response.json({}); }"
        bodies = {
            route: handler,
            "ok.ts": "fetch(`/api/report/${encodeURIComponent(job.id)}`);",
            "wrong-method.ts": "fetch(`/api/report/${encodeURIComponent(id)}`, {method: 'POST'});",
            "shadowed.ts": "function encodeURIComponent(id) {return id;} fetch(`/api/report/${encodeURIComponent(id)}`);",
            "literal.ts": "fetch('/api/report/{segment}');",
        }
        files = tuple(inspect(path, body.encode(), Limits(), kind="git") for path, body in bodies.items())
        other = inspect("other.ts", bodies["ok.ts"].encode(), Limits(), kind="git")
        with TemporaryDirectory() as temporary:
            package = Path(temporary) / "package"
            manifest = build_package(package, "gpu", "paths", (
                Source("frontend", "git", "frontend", "ref", files, ("catalog:read",)),
                Source("partner-ui", "git", "partner-ui", "ref", (other,), ("catalog:read",)),
            ))
            _, db = open_package(package, "gpu")
            with closing(db):
                rows = db.execute("""SELECT fa.relative_path,fb.relative_path,r.verification_status FROM relation r
                    JOIN entity a ON a.id=r.from_entity_id JOIN source_file fa ON fa.id=a.source_file_id
                    JOIN entity b ON b.id=r.to_entity_id JOIN source_file fb ON fb.id=b.source_file_id
                    WHERE r.kind='consumes_api'""").fetchall()
                self.assertEqual(rows, [("ok.ts", route, "CANDIDATE")])
            self.assertEqual(manifest["coverage"]["unresolved_count"], 4)

    def test_java_numeric_branch_proofs_keep_safe_operand_and_outcome(self):
        body = """package demo;
class Rule {
  boolean accept(int count) {
    if (count > 0) return true;
    if (count == 0) throw new IllegalStateException("korunan ileti");
    if (count < 10 || count > 20) return false;
    return false;
  }
}"""
        output = analyze_source(body, "Rule.java")
        method = next(entity for entity in output.entities if entity.kind == "backend_method")
        comparisons = [proof for proof in method.context_proofs
                       if proof.locator["context_kind"] == "java_integer_comparison"]
        self.assertEqual([proof.excerpt for proof in comparisons], [
            "Java karşılaştırması: count > 0. Koşul doğruysa true döndürülür.",
            "Java karşılaştırması: count == 0. Koşul doğruysa istisna fırlatılır.",
        ])
        self.assertEqual([(proof.locator["line_start"], proof.locator["line_end"]) for proof in comparisons],
                         [(4, 4), (5, 5)])

    def test_java_if_conditions_have_distinct_source_bound_locations(self):
        body = """package demo;
class Policy {
  int choose(int value, boolean ready) {
    String label = "çığ";
    if (value == 1) return 10; if (value == 2) { return 20; } else if (!ready) return 30;
    if (
      value == 3
    ) { if (ready) return 40; }
    Runnable action = () -> { if (value == 9) throw new IllegalStateException(); };
    class Local { void run() { if (ready) throw new IllegalArgumentException(); } }
    return 0;
  }
  int other(int value) { if (value == 8) return 80; return value; }
}
"""
        raw = body.encode("utf-8")
        result = analyze_source(body, "Policy.java")
        self.assertEqual(result.gaps, [])
        owners = {entity.display: entity for entity in result.entities if entity.kind == "backend_method"}
        locations = [item.locator for item in owners["choose"].context_proofs]
        self.assertEqual([raw[entry["start_byte"]:entry["end_byte"]].decode() for entry in locations],
                         ["(value == 1)", "(value == 2)", "(!ready)", "(\n      value == 3\n    )", "(ready)"])
        consequences = [raw[entry["consequence_start_byte"]:entry["consequence_end_byte"]].decode()
                        if "consequence_start_byte" in entry else None for entry in locations]
        self.assertEqual(consequences, ["return 10;", "{ return 20; }", "return 30;", None, "return 40;"])
        self.assertEqual([(entry["line_start"], entry["line_end"]) for entry in locations],
                         [(5, 5), (5, 5), (5, 5), (6, 8), (8, 8)])
        (other,) = owners["other"].context_proofs
        self.assertEqual(raw[other.locator["start_byte"]:other.locator["end_byte"]].decode(), "(value == 8)")
        self.assertEqual([edge.kind for edge in result.relations], ["declares", "declares"])

        file = inspect("Policy.java", raw, Limits())
        source = Source("fixture", "document", "fixture", "revision", (file,), ("catalog:read",))
        with TemporaryDirectory() as temporary:
            package = Path(temporary) / "package"
            build_package(package, "gpu", "java-branches", (source,))
            _, database = open_package(package, "gpu")
            with closing(database):
                contexts = database.execute(
                    "SELECT p.locator_json,p.excerpt,p.excerpt_sha256,f.content_sha256 FROM entity_evidence x "
                    "JOIN evidence p ON p.id=x.evidence_id JOIN source_file f ON f.id=p.source_file_id "
                    "WHERE x.claim_kind='context' ORDER BY json_extract(p.locator_json,'$.start_byte')"
                ).fetchall()
        self.assertEqual(len(contexts), 6)
        for row, location in zip(contexts, [*locations, other.locator]):
            locator, excerpt, excerpt_hash, source_hash = row
            self.assertEqual(json.loads(locator), location | {"path": "Policy.java"})
            self.assertEqual(excerpt, "Java koşul kanıtı")
            self.assertEqual(excerpt_hash, digest(excerpt.encode()))
            self.assertEqual(source_hash, digest(raw))

    def test_java_branch_proofs_and_consequences_are_bounded(self):
        branches = "\n".join(f"if (value == {index}) return {index};" for index in range(JAVA_CONDITION_LIMIT + 3))
        large = "x" * 800
        result = analyze_source(f'class Demo {{ int a(int value) {{ if (value < 0) note("{large}");\n{branches}\nreturn 0; }} }}',
                                "Demo.java")
        method = next(entity for entity in result.entities if entity.kind == "backend_method")
        self.assertEqual(len(method.context_proofs), JAVA_CONDITION_LIMIT)
        self.assertNotIn("consequence_start_byte", method.context_proofs[0].locator)
        self.assertEqual(len({entry.locator["start_byte"] for entry in method.context_proofs}), JAVA_CONDITION_LIMIT)

    def test_java_branch_cache_replays_parser_without_invalidating_other_adapters(self):
        java = inspect("Demo.java", b"class Demo { int a(int x) { if (x < 0) return 1; return 0; } }", Limits())
        document = inspect("reference.md", b"# Fixture\n\nDescription.", Limits())
        source = Source("fixture", "document", "fixture", "revision", (java, document), ("catalog:read",))

        def previous(file, kind):
            return analyze(file, kind, java_condition_evidence=False, java_import_evidence=False)

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            dbpath = root / "management.sqlite"
            create_database(dbpath, "management")
            with transaction(dbpath) as database:
                project = new_project(database, "gpu", "GPU", "fixture", {"gpu"})
            stale = ParserCache(dbpath, root / "cache", project, "fixture",
                                java_condition_evidence=False, java_import_evidence=False)
            for file in (java, document):
                stale.analyze(source, file, previous)
            current = ParserCache(dbpath, root / "cache", project, "fixture")
            method = next(item for item in current.analyze(source, java, analyze).entities if item.kind == "backend_method")
            self.assertEqual(current.hits, 0)
            self.assertEqual(method.context_proofs[0].locator["context_kind"], "java_condition")
            current.analyze(source, document, analyze)
            self.assertEqual(current.hits, 1)

    def test_java_import_feature_can_keep_legacy_context_without_relationship(self):
        result = analyze_source("""package demo;
import static example.Functions.calc;
import unrelated.*;
import expected.space.Item;
class Demo { Item item; }
""", "Demo.java", java_import_evidence=False)
        self.assertEqual(len(result.entities), 1)
        (context,) = result.entities[0].context_proofs
        self.assertEqual(context.locator, {"line_start": 4, "line_end": 4, "context_kind": "java_explicit_imports"})
        self.assertFalse(result.relations)

    def test_java_type_use_binds_exact_namespace_and_preserves_proof_and_acl(self):
        body = """// çığ
package consumer;
import expected . space.Item;
import library.Missing;
class Demo {
  Item make(Missing input) { return new Item(); }
}
"""
        raw = body.encode()
        origin = Source("app", "document", "app", "app-revision",
                        (inspect("Demo.java", raw, Limits()),), ("catalog:read",))
        expected = Source("service", "document", "service", "service-revision",
                          (inspect("Item.java", b"package expected.space; public class Item {}", Limits()),),
                          ("catalog:service",))
        other = Source("other", "document", "other", "other-revision",
                       (inspect("Item.java", b"package other.space; public class Item {}", Limits()),),
                       ("catalog:other",))
        with TemporaryDirectory() as temporary:
            package = Path(temporary) / "package"
            manifest = build_package(package, "gpu", "java-used-import", (origin, expected, other))
            _, db = open_package(package, "gpu")
            with closing(db):
                row, = db.execute(
                    "SELECT o.qualified_name,t.qualified_name,r.kind,r.verification_status,r.derivation_method,"
                    "p.required_scopes_json,e.locator_json,f.content_sha256,h.claim_kind "
                    "FROM relation r JOIN entity o ON o.id=r.from_entity_id JOIN entity t ON t.id=r.to_entity_id "
                    "JOIN visibility_policy p ON p.id=r.visibility_scope JOIN relation_evidence j ON j.relation_id=r.id "
                    "JOIN evidence e ON e.id=j.evidence_id JOIN source_file f ON f.id=e.source_file_id "
                    "JOIN entity_evidence h ON h.entity_id=o.id AND h.evidence_id=e.id WHERE r.kind<>'declares'"
                ).fetchall()
                public = Catalog(manifest, db, {"catalog:read"})
                self.assertNotIn("imports_type", {link["kind"] for link in public.inventory()["links"]})
        self.assertEqual(row[:5], ("consumer.Demo", "expected.space.Item", "imports_type", "VERIFIED", "PARSER"))
        scopes, locator, fingerprint, evidence_kind = row[5:]
        self.assertEqual(json.loads(scopes), ["catalog:read", "catalog:service"])
        self.assertEqual(fingerprint, digest(raw))
        self.assertEqual(evidence_kind, "context")
        self.assertEqual(manifest["coverage"]["known_limitations"], [])
        loc = json.loads(locator)
        self.assertEqual(loc["context_kind"], "java_explicit_imports")
        self.assertEqual(loc["use_kind"], "method_declaration")
        self.assertEqual((loc["line_start"], loc["line_end"], loc["use_line_start"], loc["use_line_end"]), (3, 3, 6, 6))
        self.assertEqual(raw[loc["start_byte"]:loc["end_byte"]], b"import expected . space.Item;")
        self.assertEqual(raw[loc["use_start_byte"]:loc["use_end_byte"]], b"Item")

    def test_java_type_import_leaves_unbound_or_shadowed_uses_without_edges(self):
        cases = {
            "Wildcard": "import expected.space.*; class Wildcard { Item value; }",
            "Unused": "import expected.space.Item; class Unused { int Item; }",
            "Generic": "import expected.space.Item; class Generic { <Item> Item make() { return null; } }",
            "Nested": "import expected.space.Item; class Nested { class Item {} Item value; }",
            "Inherited": "import expected.space.Item; class Inherited extends Parent { Item value; }",
            "Static": "import static other.Outer.Item; class Static { Item value; }",
            "Conflict": "import expected.space.Item; import other.space.Item; class Conflict { Item value; }",
            "Qualified": "import expected.space.Item; class Qualified { other.space.Item value; }",
            "Duplicate": "import expected.space.Item; class Duplicate { Item value; }",
            "External": "import library.Missing; class External { Missing value; }",
        }
        for name, body in cases.items():
            if name in {"Duplicate", "External"}:
                continue
            with self.subTest(name=name):
                parsed = analyze_source(body, f"{name}.java")
                self.assertEqual(parsed.gaps, [])
                self.assertNotIn("imports_type", {link.kind for link in parsed.relations})
        files = tuple(inspect(f"{name}.java", body.encode(), Limits()) for name, body in cases.items())
        app = Source("app", "document", "app", "app-revision", files, ("catalog:read",))
        java_class = b"package expected.space; public class Item {}"
        duplicates = tuple(Source(key, "document", key, key, (inspect("Item.java", java_class, Limits()),),
                                  ("catalog:read",)) for key in ("lib", "fork"))
        with TemporaryDirectory() as temporary:
            package = Path(temporary) / "package"
            manifest = build_package(package, "gpu", "java-unused-import", (app, *duplicates))
            _, db = open_package(package, "gpu")
            with closing(db):
                self.assertEqual(db.execute("SELECT count(*) FROM relation WHERE kind='imports_type'").fetchone(), (0,))
                self.assertEqual(db.execute("SELECT DISTINCT parse_status FROM source_file").fetchall(), [("PARSED",)])
        self.assertEqual(manifest["coverage"]["known_limitations"], [])

    def test_spring_mapping_and_overloaded_method(self):
        result = analyze_source(
            'package demo; import org.springframework.web.bind.annotation.*;'
            '@RestController @RequestMapping("/api") class Demo {'
            '@GetMapping("/items") String items(int count) { return "a"; }'
            'String items(String filter) { return "b"; }}',
            "Demo.java",
        )
        self.assertEqual(result.gaps, [])
        endpoint = next(record for record in result.entities if record.kind == "endpoint")
        self.assertEqual(endpoint.properties, {"http_method": "GET", "route": "/api/items"})
        self.assertIn("items(int)", endpoint.name)
        self.assertEqual([link.kind for link in result.relations].count("routes_to"), 1)

    def test_web_template_keeps_static_path_when_only_query_is_dynamic(self):
        code = "axios.get(`/report/download?key=${reportId}&format=${format}`);"
        result = analyze_source(code, "src/report.ts")
        self.assertEqual(result.gaps, [])
        self.assertEqual([e.target for e in result.relations], [("http_endpoint", "GET /report/download")])
        self.assertEqual(result.entities[0].state, "CANDIDATE")
        for code in ("fetch(`/report/${reportId}?download=1`);",
                     "fetch(`//example.invalid/report?id=${reportId}`);",
                     "fetch(`/report#anchor?key=${reportId}`);"):
            with self.subTest(code=code):
                result = analyze_source(code, "src/report.ts")
                self.assertEqual(result.gaps, ["WEB_DYNAMIC_HTTP_UNRESOLVED"])
                self.assertFalse(result.relations)

    def test_web_cross_route_remains_candidate_and_dynamic_unresolved(self):
        output = analyze_source(
            'export function Dashboard(){ return <h1>Title</h1> } fetch("/api/items"); axios.get(path);',
            "pages/index.tsx",
        )
        self.assertEqual(len(output.entities), 2)
        self.assertEqual(output.entities[1].state, "CANDIDATE")
        self.assertEqual(output.gaps, ["WEB_DYNAMIC_HTTP_UNRESOLVED"])
        self.assertEqual([(link.kind, link.target) for link in output.relations],
                         [("consumes_api", ("http_endpoint", "GET /api/items"))])
        self.assertEqual(file_status("_next/static/main.js"), "GENERATED_EXCLUDED")

    def test_spring_explicit_request_method_and_varargs_keep_source_proof(self):
        result = analyze_source(
            'import org.springframework.web.bind.annotation.*;'
            '@RequestMapping("api") class Demo {'
            '@RequestMapping(value="items", method=RequestMethod.POST, produces="application/json")'
            'void save(final String... items) {}'
            '@GetMapping void list() {}'
            '@RequestMapping(value="/ambiguous", method={RequestMethod.GET, RequestMethod.POST}) void any() {}'
            '@RequestMapping(value="/unbound", method=OtherMethod.POST) void unbound() {} }',
            "Demo.java",
        )
        self.assertEqual(result.gaps, ["SPRING_ROUTE_UNRESOLVED", "SPRING_ROUTE_UNRESOLVED"])
        endpoints = {record.display: record for record in result.entities if record.kind == "endpoint"}
        self.assertEqual(set(endpoints), {"POST /api/items", "GET /api"})
        self.assertIn("save(String...)", endpoints["POST /api/items"].name)
        self.assertEqual(endpoints["POST /api/items"].context_proofs[0].excerpt, "Spring sınıf yolu /api")

    def test_web_relative_import_retains_both_source_proofs(self):
        web = (
            inspect("web/base.js", b'export const BASE = "/api";', Limits()),
            inspect("web/client.js", b'import {BASE as prefix} from "./base"; axios.post(prefix + "/items", data);', Limits()),
        )
        java = inspect("Demo.java", b'import org.springframework.web.bind.annotation.*;'
                       b'@RequestMapping("/api") class Demo { @PostMapping("/items") void save() {} }', Limits())
        scopes = ("catalog:read",)
        sources = (Source("web", "document", "frontend", "1", web, scopes),
                   Source("server", "document", "backend", "1", (java,), scopes))
        with TemporaryDirectory() as temporary:
            package = Path(temporary) / "package"
            manifest = build_package(package, "gpu", "web-path", sources)
            _, database = open_package(package, "gpu")
            with closing(database):
                status = database.execute("SELECT verification_status FROM relation WHERE kind='consumes_api'").fetchall()
                paths = database.execute("""
                    SELECT f.relative_path FROM relation r JOIN relation_evidence l ON l.relation_id=r.id
                    JOIN evidence e ON e.id=l.evidence_id JOIN source_file f ON f.id=e.source_file_id
                    WHERE r.kind='consumes_api' ORDER BY f.relative_path
                """).fetchall()
        self.assertEqual(manifest["coverage"]["blocking_issue_count"], 0)
        self.assertEqual(status, [("CANDIDATE",)])
        self.assertEqual(paths, [("web/base.js",), ("web/client.js",)])

    def test_web_dynamic_bases_and_request_options_stay_unresolved(self):
        files = (inspect("base.js", b'export const BASE = "/api";', Limits()),
                 inspect("base.ts", b'export const unrelated = 1;', Limits()))
        cases = (
            'import {BASE} from "./base"; axios.get(BASE + "/items");',
            'import {BASE} from "./base.js"; function go({BASE}) { return axios.get(BASE + "/items"); }',
            'fetch("/items", {...options});',
            'fetch("/items", {__proto__: options});',
            'axios.get("/items", {baseURL: other});',
        )
        from packages.compiler.source_code import web_path_exports

        exports = web_path_exports(files)
        for body in cases:
            with self.subTest(body=body):
                output = analyze_source(body, "client.js", web_exports=exports)
                self.assertEqual(output.gaps, ["WEB_DYNAMIC_HTTP_UNRESOLVED"])
                self.assertFalse(output.relations)

    def test_tree_sitter_errors_cannot_produce_entities(self):
        result = analyze_source("class A { void a( }", "A.java")
        self.assertEqual(result.entities, [])
        self.assertEqual(result.gaps, ["CODE_SYNTAX_UNRESOLVED"])

    def test_same_named_jsx_declarations_keep_separate_locations(self):
        output = analyze_source(
            'function Panel(){ function Item(){ return <b>Nested</b> } return <Item/> } '
            'function Item(){ return <b>Top level</b> }',
            "pages/index.jsx",
        )
        self.assertEqual(output.gaps, [])
        self.assertEqual(output.entities[0].name, "pages/index.jsx#Panel")
        items = [entry for entry in output.entities if entry.display == "Item"]
        self.assertEqual(len(items), 2)
        self.assertEqual(len({entry.key for entry in items}), 2)
        self.assertEqual({entry.proof.locator["line_start"] for entry in items}, {1})
        self.assertLess(items[0].proof.locator["column_start"], items[1].proof.locator["column_start"])

    def test_project_route_binding_preserves_acl_and_ambiguity(self):
        def source(key, filename, body, scope):
            file = inspect(filename, body.encode(), Limits())
            return Source(key, "document", key, file.sha256, (file,), (scope,))

        front = source("ui", "view.js", 'fetch("/api/items");', "catalog:read")
        backend = 'import org.springframework.web.bind.annotation.*; class A {@GetMapping("/api/items") String get(){return "x";}}'
        service = source("service", "A.java", backend, "catalog:private")
        second = source("other", "B.java", backend.replace("class A", "class B"), "catalog:private")
        with TemporaryDirectory() as temporary:
            for index, sources in enumerate(((front, service), (front, service, second))):
                package = Path(temporary) / str(index)
                result = build_package(package, "gpu", "route-test", sources)
                manifest, database = open_package(package, "gpu")
                with closing(database):
                    catalog = Catalog(manifest, database, {"catalog:read", "catalog:private"})
                    links = [link for link in catalog.inventory()["links"] if link["kind"] == "consumes_api"]
                    self.assertEqual([link["verification_status"] for link in links], ["CANDIDATE"] if index == 0 else [])
                    self.assertEqual("REFERENCE_AMBIGUOUS" in result["coverage"]["known_limitations"], index == 1)
                    public = Catalog(manifest, database, {"catalog:read"}).inventory()
                    self.assertEqual(public["links"], [])

    def test_inventory_uses_generic_types_across_adapters(self):
        inputs = {
            "service.py": 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/items")\ndef items(): return []',
            "client.js": 'fetch("/items");',
            "guide.md": '# Kullanım\nÖğe listesi.',
            "report.jrxml": '<jasperReport name="R"><parameter name="P"/><queryString>SELECT 1</queryString></jasperReport>',
            "legacy.go": 'package main',
        }
        files = tuple(inspect(name, body.encode(), Limits()) for name, body in inputs.items())
        source = Source("mixed", "document", "mixed", "fixture", files, ("catalog:read",))
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "package"
            manifest = build_package(path, "gpu", "mixed-snapshot", (source,))
            _, database = open_package(path, "gpu")
            with closing(database):
                inventory = Catalog(manifest, database, {"catalog:read"}).inventory()
        self.assertEqual({item["kind"] for item in inventory["kinds"]},
                         {"backend_method", "endpoint", "frontend_component", "document_section", "report",
                          "report_parameter", "report_query"})
        self.assertIn(("go", "none"), {(item["language"], item["parser"]) for item in inventory["technologies"]})
        self.assertEqual(inventory["sources"][0]["status"], "PARTIAL")
        self.assertIn("consumes_api", {item["kind"] for item in inventory["links"]})

    def test_docx_extracts_body_and_table_without_opening_external_relationships(self):
        document = BytesIO()
        with ZipFile(document, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                             '<w:body><w:p><w:r><w:t>Başlangıç</w:t></w:r></w:p>'
                             '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Tablo kanıtı</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
                             '</w:body></w:document>')
            archive.writestr("word/_rels/document.xml.rels", '<Relationship TargetMode="External" Target="https://never.example.test"/>')
        inspected = inspect("documentation.docx", document.getvalue(), Limits())
        analysis = analyze(inspected, "document")
        self.assertEqual([row.proof.excerpt for row in analysis.entities], ["Başlangıç", "Tablo kanıtı"])
        self.assertEqual(analysis.entities[1].proof.locator["xml_path"], "/document/body//p[2]")
        self.assertNotIn("never.example.test", inspected.text)

    def test_pdf_import_seals_page_locator(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        writer = PdfWriter()
        page = writer.add_blank_page(width=300, height=200)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 14 Tf 40 80 Td (Read-only PDF evidence) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(content)
        stream = BytesIO()
        writer.write(stream)
        inspected = inspect("report.pdf", stream.getvalue(), Limits())
        output = analyze(inspected, "document")
        self.assertEqual([(row.proof.locator["pdf_page"], row.proof.excerpt) for row in output.entities],
                         [(1, "Read-only PDF evidence")])
        blank = PdfWriter()
        blank.add_blank_page(width=300, height=200)
        empty = BytesIO()
        blank.write(empty)
        self.assertEqual(inspect("scan.pdf", empty.getvalue(), Limits()).status, "PDF_TEXT_UNAVAILABLE")
