"""Çalıştırılmadan incelenen yapısal kaynak biçimleri."""

import ast
import re
import tomllib
from pathlib import Path

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from packages.compiler.model import Analysis, Entity, Proof, Reference
from packages.contracts import parse_json


HTTP = {"get", "post", "put", "delete", "patch", "head", "options", "trace"}


def python_source(text, path):
    result = Analysis("python-ast-v1")
    if len(text) > 2_000_000:
        result.gaps.append("CODE_RESOURCE_LIMIT")
        return result
    try:
        module = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        result.gaps.append("CODE_SYNTAX_UNRESOLVED")
        return result
    constructors = {alias.asname or alias.name for node in module.body if isinstance(node, ast.ImportFrom)
                    and node.module == "fastapi" for alias in node.names if alias.name in {"FastAPI", "APIRouter"}}
    routers = {node.targets[0].id for node in module.body if isinstance(node, ast.Assign) and len(node.targets) == 1
               and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Call)
               and isinstance(node.value.func, ast.Name) and node.value.func.id in constructors
               and not node.value.keywords and not node.value.args}
    for node in module.body:
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        kind = "backend_class" if isinstance(node, ast.ClassDef) else "backend_method"
        name = f"{path}#{node.name}:{node.lineno}"
        proof = Proof({"line_start": node.lineno}, node.name)
        declaration = Entity(kind, name, node.name, proof)
        result.entities.append(declaration)
        for marker in node.decorator_list:
            if not (isinstance(marker, ast.Call) and isinstance(marker.func, ast.Attribute)
                    and isinstance(marker.func.value, ast.Name) and marker.func.value.id in routers
                    and marker.func.attr in HTTP):
                continue
            route = marker.args[0] if marker.args else None
            if not isinstance(route, ast.Constant) or not isinstance(route.value, str) or not route.value.startswith("/"):
                result.gaps.append("PYTHON_ROUTE_UNRESOLVED")
                continue
            verb = marker.func.attr.upper()
            address = f"{verb} {route.value}"
            endpoint = Entity("endpoint", f"{name} {address}", address, Proof({"line_start": marker.lineno}, address),
                              {"http_method": verb, "route": route.value, "framework": "FastAPI"})
            result.entities.append(endpoint)
            result.relations.append(Reference(endpoint.key, declaration.key, "routes_to", endpoint.proof))
    return result


def text_sections(text, path, markdown):
    result = Analysis("markdown-v1" if markdown else "plain-text-v1")
    title, start, lines = path.rsplit("/", 1)[-1], 1, []
    for number, line in enumerate(text.splitlines(), 1):
        heading = re.fullmatch(r"#{1,6}\s+(.{1,180})", line) if markdown else None
        if lines and (heading or len(lines) == 12):
            excerpt = "\n".join(lines)[:1800].strip()
            if excerpt:
                result.entities.append(Entity("document_section", f"{path}#{start}", title,
                                              Proof({"line_start": start, "line_end": number - 1}, excerpt)))
            start, lines = number, []
        if heading:
            title, start = heading[1], number
        if len(result.entities) >= 4000:
            result.gaps.append("DOCUMENT_RESOURCE_LIMIT")
            return result
        lines.append(line[:800])
    if excerpt := "\n".join(lines)[:1800].strip():
        result.entities.append(Entity("document_section", f"{path}#{start}", title,
                                      Proof({"line_start": start, "line_end": start + len(lines) - 1}, excerpt)))
    return result


def jrxml(text, path):
    result = Analysis("jasper-jrxml-v1")
    if len(text) > 2_000_000:
        return Analysis(result.parser, gaps=["REPORT_RESOURCE_LIMIT"])
    try:
        root = ElementTree.fromstring(text, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (ElementTree.ParseError, DefusedXmlException, ValueError):
        return Analysis(result.parser, gaps=["REPORT_XML_REJECTED"])
    if root.tag.rsplit("}", 1)[-1] != "jasperReport":
        return Analysis(result.parser, gaps=["REPORT_FORMAT_UNSUPPORTED"])
    name = root.get("name") or path
    report = Entity("report", path, name, Proof({"xml_path": "/jasperReport"}, name))
    result.entities.append(report)
    for index, node in enumerate(root, 1):
        tag = node.tag.rsplit("}", 1)[-1]
        kind = {"subDataset": "report_dataset", "parameter": "report_parameter", "queryString": "report_query"}.get(tag)
        if not kind:
            continue
        label = node.get("name") or tag
        excerpt = (node.text or "").strip()[:1800] if tag == "queryString" else label
        child = Entity(kind, f"{path}#{index}", label, Proof({"xml_path": f"/jasperReport/*[{index}]"}, excerpt or label))
        result.entities.append(child)
        result.relations.append(Reference(report.key, child.key, "declares", child.proof))
    return result


def openapi(text):
    result = Analysis("openapi-json-v1")
    try:
        data = parse_json(text)
        if not isinstance(data.get("openapi"), str) or not isinstance(data.get("paths"), dict):
            raise ValueError
    except (TypeError, ValueError, AttributeError, RecursionError):
        return Analysis(result.parser, gaps=["API_DOCUMENT_UNSUPPORTED"])
    for path, entry in data["paths"].items():
        if not isinstance(entry, dict) or not path.startswith("/") or len(path) > 500:
            result.gaps.append("API_ROUTE_UNRESOLVED")
            continue
        if "$ref" in entry:
            result.gaps.append("API_REFERENCE_UNRESOLVED")
        for verb, operation in entry.items():
            if verb not in HTTP or not isinstance(operation, dict):
                continue
            address = f"{verb.upper()} {path}"
            pointer = path.replace("~", "~0").replace("/", "~1")
            result.entities.append(Entity("endpoint", address, address,
                                          Proof({"json_pointer": f"/paths/{pointer}/{verb}"}, address),
                                          {"http_method": verb.upper(), "route": path}))
    return result


def document_extract(text, path, *, pdf=False):
    result = Analysis("pdf-text-v1" if pdf else "docx-text-v1")
    for index, value in parse_json(text):
        for start in range(0, len(value), 1800):
            excerpt = value[start:start+1800]
            locator = {"pdf_page": index} if pdf else {"xml_path": f"/document/body//p[{index}]"}
            proof = Proof(locator | {"offset": start}, excerpt)
            result.entities.append(Entity("document_section", f"{path}#{index}:{start}", excerpt[:80], proof))
    return result


def technology_manifest(text, path):
    name = Path(path).name.casefold()
    result = Analysis("technology-manifest-v1")
    technologies = []
    try:
        if name == "pyproject.toml":
            data = tomllib.loads(text)
            if "project" in data or "build-system" in data or "tool" in data:
                technologies.append("Python")
            for requirement in data.get("project", {}).get("dependencies", []):
                if re.match(r"(?i)^fastapi(?:\b|\[)", requirement):
                    technologies.append("FastAPI")
        elif name == "package.json":
            data = parse_json(text)
            for dependency, label in {"react": "React", "next": "Next.js", "express": "Express", "vue": "Vue",
                                      "@angular/core": "Angular", "typescript": "TypeScript"}.items():
                if any(dependency in data.get(group, {}) for group in ("dependencies", "devDependencies")):
                    technologies.append(label)
            if "name" in data or "dependencies" in data or "devDependencies" in data:
                technologies.append("npm")
        elif name == "go.mod" and re.search(r"(?m)^module\s+\S+", text):
            technologies.append("Go")
        elif name in {"build.gradle", "build.gradle.kts"}:
            technologies.append("Gradle")
        elif name == "pom.xml" or name.endswith(".csproj"):
            root = ElementTree.fromstring(text, forbid_dtd=True, forbid_entities=True, forbid_external=True)
            if root.tag.rsplit("}", 1)[-1].lower() == "project":
                technologies.append("Maven" if name == "pom.xml" else ".NET")
    except (ValueError, TypeError, AttributeError, ElementTree.ParseError, DefusedXmlException):
        return Analysis(result.parser, gaps=["TECHNOLOGY_MANIFEST_INVALID"])
    for technology in sorted(set(technologies)):
        item = Entity("technology_manifest", f"{path}#{technology}", technology,
                      Proof({"line_start": 1, "line_end": text.count("\n")+1}, f"{name} · {technology}"),
                      {"technology": technology}, "CANDIDATE")
        result.entities.append(item)
    if not result.entities:
        result.gaps.append("TECHNOLOGY_MANIFEST_UNRESOLVED")
    return result
