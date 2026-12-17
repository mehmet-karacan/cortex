"""ODI export sürümüne göre nesneler ve açık native ilişkiler."""
import io
import logging
import re
import xml.etree.ElementTree as XML
from collections import Counter

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from sqlglot import exp
from sqlglot.errors import SqlglotError

from packages.compiler.ingest import SIGNATURE
from packages.compiler.model import Analysis, Entity, Proof, Reference
from packages.compiler.odi_lineage import add_lineage, file_resource_name, parse_expression


SPECS = {
    "SnpTable": (("ITable",), "odi_datastore", "TableName"),
    "SnpModel": (("IMod",), "odi_model", "ModName"),
    "SnpCol": (("ICol",), "odi_column", "ColName"),
    "SnpPop": (("IPop",), "odi_mapping", "PopName"),
    "SnpPackage": (("IPackage",), "odi_package", "PackName"),
    "SnpStep": (("IPackage", "IStep"), "odi_step", "StepName"),
    "SnpScen": (("ScenNo",), "odi_scenario", "ScenName"),
    "SnpScenStep": (("ScenNo", "Nno"), "odi_step", "StepName"),
    "SnpScenTask": (("ScenNo", "Nno", "ScenTaskNo"), "odi_task", "TaskName1"),
    "SnpVar": (("IVar",), "odi_variable", "VarName"),
    "SnpDataSet": (("IDataSet",), None, None),
    "SnpSourceTab": (("ISourceTab",), None, None),
    "SnpPopCol": (("IPopCol",), None, None),
    "SnpPopMapping": (("IPopCol", "IDataSet"), None, None),
    "SnpPopClause": (("IPopClause",), "odi_clause", None),
    "SnpTxtHeader": (("ITxt",), None, None),
    "SnpJoin": (("IJoin",), None, None),
    "SnpJoinCol": (("IJoin", "Pos"), None, None),
    "SnpTrt": (("ITrt",), "odi_procedure", "TrtName"),
    "SnpLineTrt": (("ITrt", "OrdTrt"), "odi_procedure_step", "SqlName"),
    "SnpContext": (("IContext",), "odi_context", "ContextName"),
    "SnpLschema": (("ILschema",), "odi_logical_schema", "LschemaName"),
    "SnpPschema": (("IPschema",), "odi_physical_schema", "SchemaName"),
    "SnpPschemaCont": (("IContext", "ILschema"), "odi_schema_binding", None),
    "SnpConnect": (("IConnect",), "odi_connection", "ConName"),
    "SnpAgent": (("IAgent",), "odi_agent", "AgentName"),
    "SnpLagent": (("ILagent",), "odi_logical_agent", "LagentName"),
    "SnpAllocAgent": (("IContext", "ILagent"), "odi_agent_binding", None),
}
SPECS_12 = SPECS | {
    "SnpMapping": (("IMapping",), "odi_mapping", "Name"),
    "SnpMapComp": (("IMapComp",), "odi_mapping_component", "Name"),
    "SnpMapCp": (("IMapCp",), "odi_connector_port", "Name"),
    "SnpMapConn": (("IMapConn",), "odi_connector", "Name"),
    "SnpMapAttr": (("IMapAttr",), "odi_mapping_attribute", "Name"),
    "SnpMapExpr": (("IMapExpr",), "odi_expression", None),
    "SnpMapRef": (("IMapRef",), None, None),
    "SnpMapExprRef": (("IMapExprRef",), None, None),
    "SnpDeploySpec": (("IDeploySpec",), "odi_deployment_spec", "Name"),
    "SnpExecUnit": (("IExecUnit",), "odi_execution_unit", "Name"),
    "SnpPhyNode": (("IPhyNode",), "odi_physical_node", "Name"),
    "SnpPhyExpr": (("IPhyExpr",), None, None),
}
LEGACY_ONLY = {"SnpPop", "SnpSourceTab", "SnpDataSet", "SnpPopCol", "SnpPopMapping"}
NUMBERS = {"ITable", "IDataSet", "IPop", "IPackage", "ScenNo", "OkNextStep", "KoNextStep",
           "ICol", "IPopCol", "ISourceTab", "ITxtMap", "ITableFk", "ITablePk", "IColFk", "IColPk",
           "IConnect", "IContext", "ILschema", "IndWorkTarg", "IPschema", "IAgent", "ILagent", "ITrt", "DefITxt", "ColITxt",
           "IOwnerMapping", "IOwnerMapComp", "IOwnerMapCp", "IStartMapCp", "IEndMapCp", "IOwnerMapAttr",
           "IMod", "ISrcSet", "ITable1", "ITable2", "ITxtSql", "IMapRef", "IRefId", "IOwnerMapExpr", "IRefMapAttr",
           "IScopingMapCp", "IExecUnit", "IOwnerDs", "ILschemaRef", "IMapComp", "IMapCp", "IMapExpr", "IOwnerPhyNode"}
NUMERIC = re.compile(r"[0-9]{1,18}")
TEXT_FIELDS = {"SnpTxtHeader": "Txt", "SnpMapExpr": "Txt"}
LINEAGE_FIELDS = {
    "SnpTable": {"ResName"}, "SnpModel": {"LschemaName", "TechIntName"}, "SnpContext": {"ContextCode"},
    "SnpPop": {"OptCtxCode", "LschemaName"}, "SnpSourceTab": {"SrcTabAlias", "LschemaName"},
    "SnpPopClause": {"ClauseType"}, "SnpMapRef": {"AdapterName", "AdapterIntfType"}, "SnpMapComp": {"TypeName"},
    "SnpMapCp": {"Direction"},
}
logging.getLogger("sqlglot").disabled = True


class UnsupportedOdiVersion(ValueError):
    def __init__(self):
        super().__init__("ODI_VERSION_UNSUPPORTED")


def _profile(node):
    version, repository = node.get("OdiVersion"), node.get("RepositoryVersion")
    if (version is None or version.startswith("11.")) and (repository is None or repository.startswith("04.")):
        return "11g", SPECS
    if version and repository and re.fullmatch(r"12\.2\.1(?:\.[0-9]+)*", version) and repository.startswith("05.02."):
        return "12c", SPECS_12
    raise UnsupportedOdiVersion()


_EXPRESSION_QUOTES = re.compile(r""" "(?:""|[^"])*" | (?<![A-Za-z0-9_$#])(?:n)?'(?:''|[^'])*' """, re.IGNORECASE | re.VERBOSE)
_EXPRESSION_CHARACTERS = re.compile(r"""[A-Za-z0-9_.$#\s,+*/%<>=!?()'"|:-]+""")
_ODI_VARIABLE = re.compile(r"(?<![A-Z0-9_.$#])#[A-Z][A-Z0-9_]*(?:\.[A-Z][A-Z0-9_]*)?(?![A-Z0-9_.$#])", re.IGNORECASE)


def _mask_odi_variables(text):
    if "#" not in text or re.search(r"(?<![A-Z0-9_$#])n?q'", text, re.IGNORECASE):
        return text
    parts, start = [], 0
    for quoted in _EXPRESSION_QUOTES.finditer(text):
        parts.append(_ODI_VARIABLE.sub("?", text[start:quoted.start()]))
        parts.append(quoted[0])
        start = quoted.end()
    parts.append(_ODI_VARIABLE.sub("?", text[start:]))
    return "".join(parts)


def _safe_expression(text):
    if not 1 <= len(text) <= 2000 or SIGNATURE.search(text) or any(
        token in text for token in ("--", "/*", "://", "@", "<%")
    ):
        return None
    checked = _EXPRESSION_QUOTES.sub(lambda match: match[0] if match[0].startswith('"') else "?", text)
    if not _EXPRESSION_CHARACTERS.fullmatch(checked):
        return None
    try:
        parsed = parse_expression(_mask_odi_variables(text))
        if parsed is None or isinstance(parsed, (exp.Command, exp.DDL, exp.Transaction)):
            return None
        safe = parsed.transform(lambda node: exp.Placeholder() if isinstance(node, exp.Literal) else node)
        normalized = safe.sql(dialect="oracle")
        return normalized if len(normalized) <= 2000 and not SIGNATURE.search(normalized) else None
    except (SqlglotError, RecursionError, TypeError, ValueError, AttributeError):
        return None


def _collect(source, *, only_11g=False, max_nodes=3_000_000):
    rows, duplicate, stack = {}, set(), []
    count = 0
    profile, specs = "11g", SPECS
    for event, node in ElementTree.iterparse(
        source, events=("start", "end"), forbid_dtd=True, forbid_entities=True, forbid_external=True,
    ):
        if event == "start":
            count += 1
            if count > max_nodes or len(stack) > 48:
                raise ValueError("ODI_RESOURCE_LIMIT")
            if node.tag == "Admin" and len(stack) == 1:
                declared, cfg = _profile(node)
                if (only_11g and declared != "11g") or (rows and declared != profile):
                    raise UnsupportedOdiVersion()
                profile, specs = declared, cfg
            stack.append(node)
            continue
        stack.pop()
        if node.tag != "Object":
            if len(stack) == 1:
                stack[-1].remove(node)
                node.clear()
            continue
        kind = node.get("class", "").rsplit(".", 1)[-1]
        if only_11g and kind in SPECS_12 and kind not in SPECS:
            raise UnsupportedOdiVersion()
        if profile == "12c" and kind in LEGACY_ONLY:
            raise UnsupportedOdiVersion()
        if kind in specs:
            keys, _role, label_field = specs[kind]
            fields = {}
            labels = LINEAGE_FIELDS.get(kind, set()) | ({label_field} if label_field else set())
            selected = set(keys) | NUMBERS | labels
            text_field = TEXT_FIELDS.get(kind)
            seen = {}
            for field in node.findall("Field"):
                name = field.get("name")
                if name not in selected and name != text_field:
                    continue
                text = (field.text or "").strip()
                if name in seen and seen[name] != text:
                    raise ValueError("ODI_CONFLICTING_FIELD")
                seen[name] = text
                if name == text_field and (safe := _safe_expression(text)):
                    fields[name] = safe
                if name in selected:
                    if NUMERIC.fullmatch(text):
                        fields[name] = str(int(text))
                    elif name in labels and len(text) <= 256 and text.isprintable() and not SIGNATURE.search(text):
                        fields[name] = text
            identity = tuple(fields.get(key, "") for key in keys)
            if all(identity):
                key = (kind, *identity)
                if key in rows:
                    duplicate.add(key)
                rows[key] = fields
        if stack:
            stack[-1].remove(node)
        node.clear()
    for key in duplicate:
        rows.pop(key)
    for key, fields in rows.items():
        if key[0] != "SnpTable":
            continue
        model = rows.get(("SnpModel", fields.get("IMod")), {})
        if model.get("TechIntName") == "FILE" and fields.get("ResName") and not file_resource_name(fields["ResName"]):
            fields["ResName"] = "#UNRESOLVED_FILE_RESOURCE"
    return profile, rows, len(duplicate)


def analyze_stream(source, *, only_11g=False):
    result = Analysis("odi-11g-v1")
    counters = Counter()
    try:
        profile, records, duplicates = _collect(source, only_11g=only_11g)
    except UnsupportedOdiVersion as exc:
        if only_11g:
            raise
        result.gaps.append(str(exc))
        return result, counters
    except (ElementTree.ParseError, DefusedXmlException, LookupError, ValueError):
        result.gaps.append("ODI_PARSE_REJECTED")
        return result, counters
    if duplicates:
        result.gaps.append("ODI_DUPLICATE_IDENTITIES")
    entities = {}
    specs = SPECS_12 if profile == "12c" else SPECS
    result.parser = f"odi-{profile}-v4"

    def proof(key, excerpt, field=None):
        locator = {"xml_class": key[0], "native_key": list(key[1:])}
        if field is not None:
            locator["field"] = field
        return Proof(locator, excerpt)

    for key, fields in records.items():
        kind, label_field = specs[key[0]][1:]
        if not kind:
            continue
        name = ".".join(key)
        display = fields.get(label_field) or name
        snippet = fields.get("Txt") if key[0] == "SnpMapExpr" else None
        entity = Entity(kind, name, display, proof(key, snippet or f"{name} {display}", "Txt" if snippet else None))
        entities[key] = entity
        result.entities.append(entity)

    def link(reference, origin, target, relation, field, source_excerpt=None):
        if origin not in entities or target not in entities:
            counters["unresolved"] += 1
            return
        first, second = entities[origin], entities[target]
        result.relations.append(Reference(
            first.key, second.key, relation, proof(reference, source_excerpt or f"{first.name} → {second.name}", field)
        ))
        counters[field] += 1

    for key, fields in records.items():
        kind = key[0]
        if kind == "SnpCol":
            link(key, ("SnpTable", fields.get("ITable")), key, "contains", "ITable")
        elif kind == "SnpPop" and fields.get("ITable") not in {None, "0"}:
            link(key, key, ("SnpTable", fields["ITable"]), "writes", "TargetTable")
        elif kind == "SnpSourceTab":
            dataset = records.get(("SnpDataSet", fields.get("IDataSet")), {})
            link(key, ("SnpPop", dataset.get("IPop")), ("SnpTable", fields.get("ITable")), "reads", "IDataSet")
        elif kind in {"SnpStep", "SnpScenStep"}:
            parent = ("SnpPackage" if kind == "SnpStep" else "SnpScen", key[1])
            link(key, parent, key, "contains", "Parent")
            for field in ("OkNextStep", "KoNextStep"):
                target = fields.get(field)
                if target not in {None, "0"}:
                    link(key, key, (kind, key[1], target), "routes_to", f"{kind}.{field}")
        elif kind == "SnpScenTask":
            link(key, ("SnpScenStep", *key[1:3]), key, "contains", "Parent")
        elif kind == "SnpLineTrt":
            link(key, ("SnpTrt", key[1]), key, "contains", "ITrt")
            for text_field in ("DefITxt", "ColITxt"):
                text_key = ("SnpTxtHeader", fields.get(text_field))
                if expression := records.get(text_key, {}).get("Txt"):
                    step = entities[key]
                    identifier = ("odi_expression", f"{step.name}.{text_field}")
                    detail = Entity(*identifier, text_field, proof(text_key, expression, "Txt"))
                    result.entities.append(detail)
                    result.relations.append(Reference(step.key, detail.key, "contains", proof(key, expression, text_field)))
        elif kind in {"SnpPschemaCont", "SnpAllocAgent"}:
            schema = kind == "SnpPschemaCont"
            logical, physical = ("SnpLschema", "SnpPschema") if schema else ("SnpLagent", "SnpAgent")
            link(key, ("SnpContext", key[1]), key, "contains", "IContext")
            link(key, (logical, key[2]), key, "maps_to", "Logical")
            link(key, key, (physical, fields.get("IPschema" if schema else "IAgent")), "maps_to", "Physical")
        elif kind == "SnpPschema":
            link(key, key, ("SnpConnect", fields.get("IConnect")), "depends_on", "IConnect")
        elif profile == "12c" and kind == "SnpMapComp":
            link(key, ("SnpMapping", fields.get("IOwnerMapping")), key, "contains", "IOwnerMapping")
        elif profile == "12c" and kind == "SnpMapCp":
            link(key, ("SnpMapComp", fields.get("IOwnerMapComp")), key, "contains", "IOwnerMapComp")
        elif profile == "12c" and kind == "SnpMapAttr":
            link(key, ("SnpMapCp", fields.get("IOwnerMapCp")), key, "contains", "IOwnerMapCp")
        elif profile == "12c" and kind == "SnpMapExpr" and fields.get("IOwnerMapAttr") not in {None, "0"}:
            link(key, key, ("SnpMapAttr", fields["IOwnerMapAttr"]), "maps_to", "IOwnerMapAttr")
        elif profile == "12c" and kind == "SnpMapConn":
            owner = fields.get("IOwnerMapping")
            start, end = (("SnpMapCp", fields.get(field)) for field in ("IStartMapCp", "IEndMapCp"))
            parents = [records.get(("SnpMapComp", records.get(port, {}).get("IOwnerMapComp")), {}) for port in (start, end)]
            if (owner and all(parent.get("IOwnerMapping") == owner for parent in parents)
                and records.get(start, {}).get("Direction") in {None, "O"}
                and records.get(end, {}).get("Direction") in {None, "I"}):
                link(key, start, end, "maps_to", "IStartMapCp/IEndMapCp")
                link(key, ("SnpMapping", owner), key, "contains", "IOwnerMapping")
            else:
                counters["unresolved"] += 1
        elif kind == "SnpPopMapping":
            target = records.get(("SnpPopCol", fields.get("IPopCol")), {})
            dataset = records.get(("SnpDataSet", fields.get("IDataSet")), {})
            interface = records.get(("SnpPop", target.get("IPop")), {})
            column = records.get(("SnpCol", target.get("ICol")), {})
            if (
                dataset.get("IPop") == target.get("IPop") and column.get("ITable")
                and interface.get("ITable") == column.get("ITable")
                and ("SnpTxtHeader", fields.get("ITxtMap")) in records
            ):
                expression = records[("SnpTxtHeader", fields["ITxtMap"])].get("Txt")
                link(key, ("SnpPop", target.get("IPop")), ("SnpCol", target.get("ICol")), "maps_to", "ITxtMap", expression)
            elif fields.get("ITxtMap") not in {None, "0"}:
                counters["unresolved"] += 1
        elif kind == "SnpJoin":
            link(key, ("SnpTable", fields.get("ITableFk")), ("SnpTable", fields.get("ITablePk")), "joins", "ITablePk")
        elif kind == "SnpJoinCol":
            join = records.get(("SnpJoin", fields.get("IJoin")), {})
            foreign = records.get(("SnpCol", fields.get("IColFk")), {})
            parent = records.get(("SnpCol", fields.get("IColPk")), {})
            if (foreign.get("ITable"), parent.get("ITable")) == (join.get("ITableFk"), join.get("ITablePk")):
                link(key, ("SnpCol", fields.get("IColFk")), ("SnpCol", fields.get("IColPk")), "joins", "IColPk")
            else:
                counters["unresolved"] += 1
    if not result.entities:
        result.gaps.append("ODI_LAYOUT_UNSUPPORTED")
    if counters["unresolved"]:
        result.gaps.append("ODI_REFERENCES_UNRESOLVED")
    add_lineage(profile, records, entities, result, counters)
    return result, counters


def analyze_odi(text, *, only_11g=False):
    return analyze_stream(io.BytesIO(text.encode()), only_11g=only_11g)[0]


def sanitize_odi(data, *, only_11g=False):
    """Ham export'tan yalnız kayıtlı yapısal alanları saklar."""
    return sanitize_stream(io.BytesIO(data), only_11g=only_11g)


def sanitize_stream(source, *, only_11g=False, max_nodes=12_000_000):
    try:
        profile, rows, duplicates = _collect(source, only_11g=only_11g, max_nodes=max_nodes)
        if not rows or duplicates:
            raise ValueError
    except UnsupportedOdiVersion:
        raise
    except (ElementTree.ParseError, DefusedXmlException, LookupError, ValueError):
        raise ValueError("ODI_PARSE_REJECTED") from None
    document = XML.Element("SunopsisExport")
    if profile == "12c":
        XML.SubElement(document, "Admin", {"OdiVersion": "12.2.1", "RepositoryVersion": "05.02.02.09"})
    for record, fields in sorted(rows.items()):
        element = XML.SubElement(document, "Object", {"class": record[0]})
        for name, value in sorted(fields.items()):
            XML.SubElement(element, "Field", {"name": name}).text = value
    return XML.tostring(document, encoding="unicode")
