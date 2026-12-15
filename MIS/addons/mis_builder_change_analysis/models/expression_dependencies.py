import ast


def _result(
    kind,
    reason,
    query=None,
    field=None,
    source_model=None,
    dependencies=None,
    aggregate=None,
):
    return {
        "kind": kind,
        "query": query,
        "field": field,
        "source_model": source_model,
        "dependencies": list(dependencies or ()),
        "reason": reason,
        "aggregate": aggregate,
    }


def resolve_kpi_attribution(report, kpi_name):
    """Resolve a KPI expression to query fields without evaluating it."""
    report.ensure_one()
    report = report.sudo()
    queries = {query.name: query for query in report.query_ids.sudo()}
    kpis = {kpi.name: kpi for kpi in report.kpi_ids.sudo()}

    def unsupported(reason, dependencies=()):
        return _result(
            "unsupported",
            reason,
            dependencies=_unique_dependencies(dependencies),
        )

    def _unique_dependencies(dependencies):
        return list(dict.fromkeys(dependencies))

    def attribution(kind, query_name, dependencies, reason):
        query = queries[query_name]
        dependencies = _unique_dependencies(dependencies)
        if query.model_id.model == "stock.quant":
            return _result(
                "unsupported",
                "current-state value, not a historical snapshot",
                query=query_name,
                field=dependencies[0][1]
                if len(dependencies) == 1 and dependencies[0][1] != "count"
                else None,
                source_model=query.model_id.model,
                dependencies=dependencies,
                aggregate=query.aggregate or None,
            )
        if kind == "amount" and query.aggregate != "sum":
            return _result(
                "unsupported",
                "non-additive aggregate: contributions only work for sum",
                query=query_name,
                field=dependencies[0][1] if len(dependencies) == 1 else None,
                source_model=query.model_id.model,
                dependencies=dependencies,
                aggregate=query.aggregate or None,
            )
        return _result(
            kind,
            reason,
            query=query_name,
            field=dependencies[0][1]
            if kind == "amount" and len(dependencies) == 1
            else None,
            source_model=query.model_id.model,
            dependencies=dependencies,
            aggregate=query.aggregate or None,
        )

    def analyze_expression(expression, stack):
        expression = expression.strip()
        if not expression:
            return unsupported("KPI has an empty expression.")
        try:
            tree = ast.parse(expression, mode="eval")
        except (SyntaxError, TypeError, ValueError):
            return unsupported(
                "Accounting-variable syntax or invalid Python expression is unsupported."
            )
        return analyze_node(tree.body, stack)

    def analyze_node(node, stack):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(
                node.value, bool
            ):
                return _result("constant", "Numeric constant.")
            return unsupported("Only numeric constants are supported.")

        if isinstance(node, ast.Attribute):
            if not isinstance(node.value, ast.Name):
                return unsupported("Nested attribute access is unsupported.")
            query = queries.get(node.value.id)
            if not query:
                return unsupported(
                    "Expression references unknown query %r." % node.value.id
                )
            if node.attr == "count":
                return attribution(
                    "count",
                    query.name,
                    [(query.name, "count")],
                    "Query count attribution.",
                )
            field_names = set(query.field_ids.mapped("name"))
            if node.attr not in field_names:
                return unsupported(
                    "Field %r is not selected by query %r."
                    % (node.attr, query.name)
                )
            return attribution(
                "amount",
                query.name,
                [(query.name, node.attr)],
                "Query field attribution.",
            )

        if isinstance(node, ast.Name):
            if node.id in queries:
                return unsupported(
                    "Query %r must be referenced through a field or count."
                    % node.id
                )
            if node.id not in kpis:
                return unsupported("Unknown expression name %r." % node.id)
            return resolve_kpi(node.id, stack)

        if isinstance(node, ast.BinOp):
            if not isinstance(
                node.op,
                (
                    ast.Add,
                    ast.Sub,
                    ast.Mult,
                    ast.Div,
                    ast.FloorDiv,
                    ast.Mod,
                    ast.Pow,
                ),
            ):
                return unsupported("This arithmetic operator is unsupported.")
            left = analyze_node(node.left, stack)
            right = analyze_node(node.right, stack)
            dependencies = _unique_dependencies(
                left["dependencies"] + right["dependencies"]
            )
            if left["kind"] == "unsupported":
                return unsupported(left["reason"], dependencies)
            if right["kind"] == "unsupported":
                return unsupported(right["reason"], dependencies)
            query_names = {dependency[0] for dependency in dependencies}
            if len(query_names) > 1:
                return unsupported(
                    "Expression combines different queries.", dependencies
                )
            if not dependencies:
                return unsupported("Expression has no query attribution.")
            query_name = next(iter(query_names))
            return attribution(
                "ratio",
                query_name,
                dependencies,
                "Arithmetic expression over query attributions.",
            )

        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return analyze_node(node.operand, stack)

        if isinstance(node, ast.Subscript):
            return unsupported("Accounting variables are unsupported.")
        return unsupported(
            "Expression syntax %s is unsupported." % type(node).__name__
        )

    def resolve_kpi(name, stack):
        if name in stack:
            cycle = " -> ".join(stack + (name,))
            return unsupported("KPI dependency cycle detected: %s." % cycle)
        kpi = kpis[name]
        expressions = kpi.expression_ids.sudo()
        if not expressions:
            return unsupported("KPI has no expression.")

        resolutions = []
        for expression_record in expressions:
            if not expression_record.name or not expression_record.name.strip():
                return unsupported("KPI has an empty expression.")
            resolutions.append(
                analyze_expression(expression_record.name.strip(), stack + (name,))
            )

        dependencies = _unique_dependencies(
            dependency
            for resolution in resolutions
            for dependency in resolution["dependencies"]
        )
        for resolution in resolutions:
            if resolution["kind"] == "unsupported":
                if len(resolutions) == 1:
                    return resolution
                return unsupported(resolution["reason"], dependencies)

        query_names = {dependency[0] for dependency in dependencies}
        if len(query_names) > 1:
            return unsupported(
                "KPI expressions combine different queries.", dependencies
            )
        if not dependencies:
            return unsupported("KPI expression has no query attribution.")
        query_name = next(iter(query_names))
        if any(resolution["kind"] == "ratio" for resolution in resolutions):
            return attribution(
                "ratio",
                query_name,
                dependencies,
                "KPI expressions derive from query attributions.",
            )
        if len(dependencies) > 1:
            return attribution(
                "ratio",
                query_name,
                dependencies,
                "KPI sub-expressions use multiple query attributions.",
            )
        return attribution(
            resolutions[0]["kind"],
            query_name,
            dependencies,
            resolutions[0]["reason"],
        )

    if kpi_name not in kpis:
        return unsupported("KPI %r is not defined in this report." % kpi_name)
    return resolve_kpi(kpi_name, ())
