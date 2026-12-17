"""ODI bağlam, veri deposu ve kolon akışının yerel kanıtları."""

from collections import defaultdict
import re

from sqlglot import exp, parse_one
from sqlglot.errors import SqlglotError

from packages.compiler.model import Entity, Proof, Reference
from packages.compiler.oracle import identifier
from packages.knowledge.catalog import oracle_key


def present(value):
    return value not in {None, "", "0", "-1"}


def simple_name(value):
    if value and "." not in value:
        return oracle_key(value)
    return None


def file_resource_name(value):
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", value):
        return value
    return None


def xml_proof(key, excerpt, field, *support):
    locator = {"xml_class": key[0], "native_key": list(key[1:]), "field": field}
    if support:
        locator["via"] = [list(item) for item in support]
    return Proof(locator, excerpt)


class Lineage:
    def __init__(self, records, entities, result, counters):
        self.rows, self.entities, self.result, self.counts = records, entities, result, counters
        self.contexts = defaultdict(list)
        self.logical = defaultdict(list)
        self.columns = defaultdict(list)
        self.models = {}
        self.physical = {}
        for key, fields in records.items():
            if key[0] == "SnpContext" and fields.get("ContextCode"):
                self.contexts[fields["ContextCode"]].append(key[1])
            elif key[0] == "SnpLschema" and fields.get("LschemaName"):
                self.logical[fields["LschemaName"]].append(key[1])
            elif key[0] == "SnpCol" and (name := simple_name(fields.get("ColName"))):
                self.columns[fields.get("ITable"), name].append(key[1])
        for key, fields in records.items():
            if key[0] == "SnpModel" and len(self.logical[fields.get("LschemaName")]) == 1:
                logical = self.logical[fields["LschemaName"]][0]
                self.models[key[1]] = logical
                self.edge(key, ("SnpLschema", logical), "uses_schema", key, "LschemaName")
            elif key[0] == "SnpTable" and ("SnpModel", fields.get("IMod")) in entities:
                self.edge(("SnpModel", fields["IMod"]), key, "contains", key, "IMod")

    def row(self, kind, key):
        return self.rows.get((kind, key), {})

    def edge(self, origin, target, kind, record, field, *support, excerpt=None):
        if origin not in self.entities or target not in self.entities:
            return False
        first, second = self.entities[origin], self.entities[target]
        wording = excerpt or f"{first.name} → {second.name}"
        self.result.relations.append(Reference(first.key, second.key, kind, xml_proof(record, wording, field, *support)))
        return True

    def bind_schema(self, context, logical):
        binding = ("SnpPschemaCont", context, logical)
        schema_id = self.rows.get(binding, {}).get("IPschema")
        schema = self.row("SnpPschema", schema_id)
        if ("SnpContext", context) in self.entities and ("SnpConnect", schema.get("IConnect")) in self.entities:
            return binding, ("SnpPschema", schema_id)
        return None

    def physical_table(self, table, context, logical_hint=None):
        cache_key = (table, context, logical_hint)
        if cache_key in self.physical:
            return self.physical[cache_key]
        row = self.row("SnpTable", table)
        model_id = row.get("IMod")
        model = self.row("SnpModel", model_id)
        logical = self.models.get(model_id)
        technology = model.get("TechIntName")
        if (technology not in {"ORACLE", "FILE"} or not row.get("ResName") or not logical
            or logical_hint and logical_hint != logical or not (resolved := self.bind_schema(context, logical))):
            return None
        binding, schema = resolved
        properties = {"context_id": context, "physical_schema_id": schema[1], "datastore_id": table}
        if technology == "ORACLE":
            name = simple_name(row["ResName"])
            schema_name = simple_name(self.rows[schema].get("SchemaName"))
            if not name or not schema_name:
                return None
            label = f"{schema_name}.{name}"
        else:
            resource_name = file_resource_name(row["ResName"])
            label = resource_name or "Dosya veri deposu"
            properties.update(technology="FILE", resource_name_resolved=resource_name is not None)
        key = ("physical_table", context, schema[1], table)
        if key not in self.entities:
            native = ("SnpTable", table)
            entity = Entity("odi_physical_datastore", ".".join(key), label,
                            xml_proof(native, label, "ResName", ("SnpModel", model_id), binding, schema),
                            properties)
            if technology == "FILE" and not properties["resource_name_resolved"]:
                self.counts["file_resource_unresolved"] += 1
            self.entities[key] = entity
            self.result.entities.append(entity)
            self.edge(schema, key, "contains", native, "ResName", binding)
            self.edge(native, key, "resolves_to", native, "IMod", ("SnpModel", model_id), binding, schema)
        self.physical[cache_key] = key
        return key

    def physical_column(self, column, physical_table):
        native = ("SnpCol", column)
        if physical_table is None or self.row("SnpCol", column).get("ITable") != physical_table[-1]:
            return None
        label = simple_name(self.rows[native].get("ColName"))
        if not label:
            return None
        key = ("physical_column", *physical_table[1:], column)
        if key not in self.entities:
            entity = Entity("odi_physical_column", ".".join(key), f"{self.entities[physical_table].display}.{label}",
                            xml_proof(native, label, "ITable", ("SnpTable", physical_table[-1]),
                                      ("SnpContext", physical_table[1]), ("SnpPschema", physical_table[2])))
            self.entities[key] = entity
            self.result.entities.append(entity)
            self.edge(physical_table, key, "contains", native, "ITable")
            self.edge(native, key, "resolves_to", native, "ITable", physical_table)
        return key


def parse_expression(text):
    distinct = re.match(r"(?i)^DISTINCT(?=\s|\()\s*", text)
    if distinct:
        selected = parse_one(text[distinct.end():], read="oracle")
        if isinstance(selected, exp.Paren):
            selected = selected.this
        if isinstance(selected, exp.Column) and isinstance(selected.this, exp.Identifier) and not selected.catalog:
            return exp.Distinct(expressions=[selected])
        return None
    return parse_one(text, read="oracle")


def _columns(expression):
    if not expression:
        return None
    try:
        tree = parse_expression(expression)
        if tree is None or any(
            isinstance(node, (exp.Query, exp.DML, exp.DDL, exp.Dot))
            or isinstance(node, exp.Star) and (
                not isinstance(node.parent, exp.Count) or node.parent.this is not node or any(node.args.values())
            )
            for node in tree.walk()
        ):
            return None
        parts = []
        for column in tree.find_all(exp.Column):
            if column.catalog:
                return None
            schema = identifier(column.args["db"]) if column.db else None
            alias = identifier(column.args["table"]) if column.args.get("table") else None
            parts.append((schema, alias, identifier(column.this)))
        return list(dict.fromkeys(parts)) if len(parts) <= 32 else None
    except (SqlglotError, ValueError, RecursionError):
        return None


def _legacy_input(lineage, dataset_sources, scope, schema, alias, column, direct, context):
    sources = []
    for key, row in dataset_sources:
        if present(scope) and present(row.get("ISrcSet")) and row["ISrcSet"] != scope:
            continue
        table = row.get("ITable")
        support = ()
        if schema is not None:
            datastore = lineage.row("SnpTable", table)
            model_id = datastore.get("IMod")
            model = lineage.row("SnpModel", model_id)
            logical = lineage.models.get(model_id)
            binding = lineage.bind_schema(context, logical) if logical and context else None
            if (not binding or model.get("TechIntName") != "ORACLE"
                or (present(row.get("LschemaName")) and row["LschemaName"] != model.get("LschemaName"))
                or simple_name(datastore.get("ResName")) != alias
                or simple_name(lineage.rows[binding[1]].get("SchemaName")) != schema):
                continue
            support = (("SnpTable", table), ("SnpModel", model_id), *binding)
        elif alias is not None and simple_name(row.get("SrcTabAlias")) != alias:
            continue
        if alias is None and present(direct) and key[1] != direct:
            continue
        sources.append((key, table, support))
    if alias is not None and len(sources) != 1:
        return None
    pool = [(key, item, support) for key, table, support in sources for item in lineage.columns[table, column]]
    return pool[0] if len(pool) == 1 else None


def _legacy(lineage):
    datasets = defaultdict(list)
    owners = defaultdict(list)
    for key, fields in lineage.rows.items():
        if key[0] == "SnpSourceTab":
            datasets[fields.get("IDataSet")].append((key, fields))
        elif key[0] == "SnpDataSet":
            owners[fields.get("IPop")].append(key[1])

    def context(mapping):
        matches = lineage.contexts[mapping.get("OptCtxCode")]
        return matches[0] if len(matches) == 1 else None

    def physical_store(row, ctx):
        labels = lineage.logical[row.get("LschemaName")]
        if ctx and len(labels) == 1:
            return lineage.physical_table(row.get("ITable"), ctx, labels[0])
        return None

    def target_store(row, ctx):
        if row.get("IndWorkTarg") == "0":
            labels = lineage.logical[row.get("LschemaName")]
            staging = lineage.bind_schema(ctx, labels[0]) if ctx and len(labels) == 1 else None
            if staging:
                return lineage.physical_table(row.get("ITable"), ctx), staging
        return physical_store(row, ctx), None

    for key, row in lineage.rows.items():
        if key[0] == "SnpPop":
            store, staging = target_store(row, context(row))
            if staging:
                binding, schema = staging
                lineage.edge(key, schema, "stages_in", key, "LschemaName/IndWorkTarg/OptCtxCode", binding)
            if not lineage.edge(key, store, "writes_physical", key, "ITable/OptCtxCode"):
                lineage.counts["physical_unresolved"] += 1
        elif key[0] == "SnpSourceTab":
            operator = lineage.row("SnpDataSet", row.get("IDataSet")).get("IPop")
            mapping = lineage.row("SnpPop", operator)
            store = physical_store(row, context(mapping))
            if not lineage.edge(("SnpPop", operator), store, "reads_physical", key, "IDataSet/ITable", ("SnpPop", operator)):
                lineage.counts["physical_unresolved"] += 1
        elif key[0] == "SnpPopClause":
            dataset = row.get("IDataSet")
            operator = lineage.row("SnpDataSet", dataset).get("IPop")
            lineage.edge(("SnpPop", operator), key, "uses_condition", key, "IDataSet", ("SnpDataSet", dataset))
            text_key = ("SnpTxtHeader", row.get("ITxtSql"))
            expression = lineage.rows.get(text_key, {}).get("Txt")
            inputs = _columns(expression)
            if inputs is None:
                lineage.counts["expression_unresolved"] += 1
                continue
            ctx = context(lineage.row("SnpPop", operator))
            for schema, alias, column in inputs:
                found = _legacy_input(lineage, datasets[dataset], row.get("ISrcSet"), schema, alias, column, None, ctx)
                if found:
                    src, native_column, support = found
                    lineage.edge(("SnpCol", native_column), key, "used_in_condition", key, "ITxtSql", text_key, src, *support,
                                 excerpt=expression)
                else:
                    lineage.counts["expression_unresolved"] += 1
        elif key[0] in {"SnpPopCol", "SnpPopMapping"} and present(row.get("ITxtMap")):
            target_meta = row if key[0] == "SnpPopCol" else lineage.row("SnpPopCol", row.get("IPopCol"))
            operator = target_meta.get("IPop")
            mapping = lineage.row("SnpPop", operator)
            dataset = row.get("IDataSet")
            if key[0] == "SnpPopCol" and len(owners[operator]) == 1:
                dataset = owners[operator][0]
            target_column = target_meta.get("ICol")
            text_key = ("SnpTxtHeader", row["ITxtMap"])
            expression = lineage.rows.get(text_key, {}).get("Txt")
            inputs = _columns(expression)
            if (not dataset or lineage.row("SnpDataSet", dataset).get("IPop") != operator or not mapping
                or not present(mapping.get("ITable")) or lineage.row("SnpCol", target_column).get("ITable") != mapping.get("ITable")
                or inputs is None):
                lineage.counts["expression_unresolved"] += 1
                continue
            ctx = context(mapping)
            links = [_legacy_input(lineage, datasets[dataset], row.get("ISrcSet"), schema, alias, column,
                                   row.get("ISourceTab"), ctx) for schema, alias, column in inputs]
            if any(not item for item in links):
                lineage.counts["expression_unresolved"] += 1
                continue
            destination = lineage.physical_column(target_column, target_store(mapping, ctx)[0]) if links else None
            for src, column, support in links:
                lineage.edge(("SnpCol", column), ("SnpCol", target_column), "transforms_to", key, "ITxtMap",
                             text_key, src, ("SnpDataSet", dataset), *support, excerpt=expression)
                origin = lineage.physical_column(column, physical_store(lineage.rows[src], ctx))
                if not lineage.edge(origin, destination, "transforms_to", key, "ITxtMap", text_key, src, *support, excerpt=expression):
                    lineage.counts["physical_unresolved"] += 1


def _modern(lineage):
    incoming, outgoing, physical = defaultdict(set), defaultdict(set), defaultdict(list)

    def ref(identifier_, owner, type_):
        record = lineage.row("SnpMapRef", identifier_)
        if (record.get("IOwnerMapping") == owner and record.get("AdapterName") == "ODI"
            and record.get("AdapterIntfType") == type_):
            return record.get("IRefId")
        return None

    def comp(port):
        return lineage.row("SnpMapCp", port).get("IOwnerMapComp")

    def attr_component(attr):
        return comp(lineage.row("SnpMapAttr", attr).get("IOwnerMapCp"))

    def owner(component):
        return lineage.row("SnpMapComp", component).get("IOwnerMapping")

    def table(component):
        record = lineage.row("SnpMapComp", component)
        if record.get("TypeName") in {"DATASTORE", "FILE"}:
            return ref(record.get("IMapRef"), owner(component), "IDataStore")
        return None

    def native_column(attr):
        component = attr_component(attr)
        column = ref(lineage.row("SnpMapAttr", attr).get("IMapRef"), owner(component), "IColumn")
        native = lineage.row("SnpCol", column)
        return column if native and native.get("ITable") == table(component) else None

    def reachable(origin, target):
        todo, seen = [origin], {origin}
        while todo and len(seen) <= 512:
            for step in outgoing[todo.pop()] - seen:
                if step == target:
                    return True
                seen.add(step)
                todo.append(step)
        return False

    for key, row in lineage.rows.items():
        if key[0] == "SnpMapConn":
            start_port, end_port = row.get("IStartMapCp"), row.get("IEndMapCp")
            start, end = comp(start_port), comp(end_port)
            if (not start or not end or owner(start) != row.get("IOwnerMapping") or owner(end) != row.get("IOwnerMapping")
                or lineage.row("SnpMapCp", start_port).get("Direction") not in {None, "O"}
                or lineage.row("SnpMapCp", end_port).get("Direction") not in {None, "I"}):
                continue
            outgoing[start].add(end)
            incoming[end].add(start)
    for key, row in lineage.rows.items():
        if key[0] == "SnpDeploySpec":
            mapping = row.get("IOwnerMapping")
            lineage.edge(("SnpMapping", mapping), key, "contains", key, "IOwnerMapping")
            ctx = ref(row.get("IMapRef"), mapping, "IContext")
            lineage.edge(("SnpContext", ctx), key, "contains", key, "IMapRef", ("SnpMapRef", row.get("IMapRef")))
        elif key[0] == "SnpExecUnit":
            deploy = ("SnpDeploySpec", row.get("IOwnerDs"))
            lineage.edge(deploy, key, "contains", key, "IOwnerDs")
            spec = lineage.rows.get(deploy, {})
            mapping = spec.get("IOwnerMapping")
            ctx = ref(spec.get("IMapRef"), mapping, "IContext")
            logical = ref(row.get("ILschemaRef"), mapping, "ILogicalSchema")
            if resolved := lineage.bind_schema(ctx, logical):
                binding, schema = resolved
                lineage.edge(key, schema, "uses_schema", key, "ILschemaRef", deploy, binding)
            else:
                lineage.counts["physical_unresolved"] += 1
        elif key[0] == "SnpPhyNode":
            component, deploy = row.get("IMapComp"), row.get("IOwnerDs")
            unit = lineage.row("SnpExecUnit", row.get("IExecUnit"))
            spec = lineage.row("SnpDeploySpec", deploy)
            if (not spec or not unit or unit.get("IOwnerDs") != deploy or owner(component) != spec.get("IOwnerMapping")
                or comp(row.get("IMapCp")) != component):
                lineage.counts["physical_unresolved"] += 1
                continue
            lineage.edge(("SnpExecUnit", row.get("IExecUnit")), key, "contains", key, "IExecUnit")
            lineage.edge(("SnpMapComp", component), key, "resolves_to", key, "IMapComp")
            if (native := table(component)) is None:
                continue
            ctx = ref(spec.get("IMapRef"), owner(component), "IContext")
            if not ctx or not (store := lineage.physical_table(native, ctx)):
                lineage.counts["physical_unresolved"] += 1
                continue
            physical[component, deploy].append(store)
            lineage.edge(key, store, "uses_datastore", key, "IOwnerDs/IMapComp", ("SnpDeploySpec", deploy))
            if bool(incoming[component]) != bool(outgoing[component]):
                operation = "writes_physical" if incoming[component] else "reads_physical"
                lineage.edge(("SnpMapping", owner(component)), store, operation, key, "IMapComp/IMapCp", ("SnpDeploySpec", deploy))
        elif key[0] == "SnpPhyExpr":
            node = lineage.row("SnpPhyNode", row.get("IOwnerPhyNode"))
            expr = lineage.row("SnpMapExpr", row.get("IMapExpr"))
            component = attr_component(expr.get("IOwnerMapAttr"))
            if not node or not expr or (component and component != node.get("IMapComp")):
                lineage.counts["physical_unresolved"] += 1
                continue
            lineage.edge(("SnpPhyNode", row.get("IOwnerPhyNode")), ("SnpMapExpr", row.get("IMapExpr")),
                         "uses_expression", key, "IMapExpr/IOwnerPhyNode")
    for key, row in lineage.rows.items():
        if key[0] != "SnpMapExprRef":
            continue
        expression = ("SnpMapExpr", row.get("IOwnerMapExpr"))
        expr = lineage.rows.get(expression, {})
        first, last = row.get("IRefMapAttr"), expr.get("IOwnerMapAttr")
        source, target = attr_component(first), attr_component(last) or comp(expr.get("IMapCp"))
        if (not source or not target or owner(source) != owner(target) or first == last
            or source != target and not reachable(source, target)):
            lineage.counts["expression_unresolved"] += 1
            continue
        lineage.edge(("SnpMapAttr", first), expression, "feeds_expression", key, "IRefMapAttr/IOwnerMapExpr")
        left, right = native_column(first), native_column(last)
        if not left or not right or left == right:
            continue
        lineage.edge(("SnpCol", left), ("SnpCol", right), "transforms_to", key, "IRefMapAttr/IOwnerMapExpr", expression)
        for deploy in {d for component, d in physical if component == source}:
            a, b = set(physical[source, deploy]), set(physical.get((target, deploy), ()))
            if len(a) == len(b) == 1:
                origin = lineage.physical_column(left, next(iter(a)))
                destination = lineage.physical_column(right, next(iter(b)))
                if not lineage.edge(origin, destination, "transforms_to", key, "IRefMapAttr/IOwnerMapExpr", expression, ("SnpDeploySpec", deploy)):
                    lineage.counts["physical_unresolved"] += 1


def add_lineage(profile, records, entities, result, counters):
    lineage = Lineage(records, entities, result, counters)
    (_modern if profile == "12c" else _legacy)(lineage)
    if counters["expression_unresolved"]:
        result.gaps.append("ODI_EXPRESSION_LINEAGE_UNRESOLVED")
    if counters["physical_unresolved"]:
        result.gaps.append("ODI_PHYSICAL_LINEAGE_UNRESOLVED")
    if counters["file_resource_unresolved"]:
        result.gaps.append("ODI_FILE_RESOURCE_UNRESOLVED")
