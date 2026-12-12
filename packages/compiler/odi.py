"""ODI 11g nesneleri ve export'ta açıkça belirtilen ilişkiler."""
import io
import re
import xml.etree.ElementTree as XML
from collections import Counter

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from packages.compiler.ingest import SIGNATURE
from packages.compiler.model import Analysis, Entity, Proof, Reference


SPECS = {
    "SnpTable": (("ITable",), "odi_datastore", "TableName"),
    "SnpCol": (("ICol",), "odi_column", "ColName"),
    "SnpPop": (("IPop",), "odi_mapping", "PopName"),
    "SnpPackage": (("IPackage",), "odi_package", "PackName"),
    "SnpStep": (("IPackage", "IStep"), "odi_step", "StepName"),
    "SnpScen": (("ScenNo",), "odi_scenario", "ScenName"),
    "SnpScenStep": (("ScenNo", "Nno"), "odi_step", "StepName"),
    "SnpScenTask": (("ScenNo", "Nno", "ScenTaskNo"), None, None),
    "SnpVar": (("IVar",), "odi_variable", "VarName"),
    "SnpDataSet": (("IDataSet",), None, None),
    "SnpSourceTab": (("ISourceTab",), None, None),
    "SnpPopCol": (("IPopCol",), None, None),
    "SnpPopMapping": (("IPopCol", "IDataSet"), None, None),
    "SnpTxtHeader": (("ITxt",), None, None),
    "SnpJoin": (("IJoin",), None, None),
    "SnpJoinCol": (("IJoin", "Pos"), None, None),
}
NUMBERS = {"ITable", "IDataSet", "IPop", "IPackage", "ScenNo", "OkNextStep", "KoNextStep",
           "ICol", "IPopCol", "ISourceTab", "ITxtMap", "ITableFk", "ITablePk", "IColFk", "IColPk"}
NUMERIC = re.compile(r"[0-9]{1,18}")


class UnsupportedOdiVersion(ValueError):
    def __init__(self):
        super().__init__("ODI_VERSION_UNSUPPORTED")


def _collect(source):
    rows, duplicate, stack = {}, set(), []
    count = 0
    for event, node in ElementTree.iterparse(
        source, events=("start", "end"), forbid_dtd=True, forbid_entities=True, forbid_external=True,
    ):
        if event == "start":
            count += 1
            if count > 3_000_000 or len(stack) > 48:
                raise ValueError("ODI_RESOURCE_LIMIT")
            if node.tag == "Admin" and len(stack) == 1:
                odi_version = node.get("OdiVersion")
                repository_version = node.get("RepositoryVersion")
                if (odi_version is not None and not odi_version.startswith("11.")) or (
                    repository_version is not None and not repository_version.startswith("04.")
                ):
                    raise UnsupportedOdiVersion()
            stack.append(node)
            continue
        stack.pop()
        if node.tag != "Object":
            continue
        kind = node.get("class", "").rsplit(".", 1)[-1]
        if kind in SPECS:
            keys, role, label_field = SPECS[kind]
            fields = {}
            selected = set(keys) | NUMBERS | ({label_field} if label_field else set())
            for field in node.findall("Field"):
                name = field.get("name")
                if name in selected:
                    text = (field.text or "").strip()
                    if NUMERIC.fullmatch(text):
                        fields[name] = str(int(text))
                    elif name == label_field and len(text) <= 256 and text.isprintable() and not SIGNATURE.search(text):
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
    return rows, len(duplicate)


def analyze_stream(source):
    result = Analysis("odi-11g-v1")
    counters = Counter()
    try:
        records, duplicates = _collect(source)
    except UnsupportedOdiVersion as exc:
        result.gaps.append(str(exc))
        return result, counters
    except (ElementTree.ParseError, DefusedXmlException, LookupError, ValueError):
        result.gaps.append("ODI_PARSE_REJECTED")
        return result, counters
    if duplicates:
        result.gaps.append("ODI_DUPLICATE_IDENTITIES")
    entities = {}

    def proof(key, excerpt, field=None):
        locator = {"xml_class": key[0], "native_key": list(key[1:])}
        if field is not None:
            locator["field"] = field
        return Proof(locator, excerpt)

    for key, fields in records.items():
        kind, label_field = SPECS[key[0]][1:]
        if not kind:
            continue
        name = ".".join(key)
        display = fields.get(label_field) or name
        entity = Entity(kind, name, display, proof(key, f"{name} {display}"))
        entities[key] = entity
        result.entities.append(entity)

    def link(reference, origin, target, relation, field):
        if origin not in entities or target not in entities:
            counters["unresolved"] += 1
            return
        first, second = entities[origin], entities[target]
        result.relations.append(Reference(
            first.key, second.key, relation, proof(reference, f"{first.name} → {second.name}", field)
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
                link(key, ("SnpPop", target.get("IPop")), ("SnpCol", target.get("ICol")), "maps_to", "ITxtMap")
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
    if any(key[0] == "SnpPopMapping" for key in records):
        result.gaps.append("ODI_EXPRESSION_LINEAGE_UNRESOLVED")
    return result, counters


def analyze_odi(text):
    return analyze_stream(io.BytesIO(text.encode()))[0]


def sanitize_odi(data):
    """Ham export'tan yalnız kayıtlı yapısal alanları saklar."""
    try:
        rows, duplicates = _collect(io.BytesIO(data))
        if not rows or duplicates:
            raise ValueError
    except UnsupportedOdiVersion:
        raise
    except (ElementTree.ParseError, DefusedXmlException, LookupError, ValueError):
        raise ValueError("ODI_PARSE_REJECTED") from None
    document = XML.Element("SunopsisExport")
    for record, fields in sorted(rows.items()):
        element = XML.SubElement(document, "Object", {"class": record[0]})
        for name, value in sorted(fields.items()):
            XML.SubElement(element, "Field", {"name": name}).text = value
    return XML.tostring(document, encoding="unicode")
