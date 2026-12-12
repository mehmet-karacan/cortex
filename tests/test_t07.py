import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from packages.compiler.build import Source, analyze, build_package
from packages.compiler.ingest import Limits, file_status, inspect
from packages.compiler.source_code import analyze_source
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog


class CodeTests(unittest.TestCase):
    def test_java_explicit_import_context_does_not_infer_relationship(self):
        result = analyze_source("""package demo;
import static example.Functions.calc;
import unrelated.*;
import expected.space.Item;
class Demo { Item item; }
""", "Demo.java")
        self.assertEqual(len(result.entities), 1)
        (context,) = result.entities[0].context_proofs
        self.assertEqual(context.locator, {"line_start": 4, "line_end": 4, "context_kind": "java_explicit_imports"})
        self.assertFalse(result.relations)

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
