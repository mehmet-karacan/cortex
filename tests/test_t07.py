import unittest

from packages.compiler.ingest import file_status
from packages.compiler.source_code import analyze_source


class CodeTests(unittest.TestCase):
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
        self.assertEqual(set(output.gaps), {"WEB_DYNAMIC_HTTP_UNRESOLVED", "WEB_ROUTE_BINDING_UNRESOLVED"})
        self.assertEqual(file_status("_next/static/main.js"), "GENERATED_EXCLUDED")

    def test_tree_sitter_errors_cannot_produce_entities(self):
        result = analyze_source("class A { void a( }", "A.java")
        self.assertEqual(result.entities, [])
        self.assertEqual(result.gaps, ["CODE_SYNTAX_UNRESOLVED"])
