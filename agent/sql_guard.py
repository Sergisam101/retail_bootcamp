"""Deterministic SQL guardrails (no LLM involved).

A query is accepted only if it is a single read-only SELECT over the allowed mart tables.
A LIMIT is added (or capped) so a bad query can never return millions of rows.
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

FORBIDDEN = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop,
    exp.Alter, exp.Command, exp.TruncateTable, exp.Grant,
)


class UnsafeSQL(ValueError):
    pass


@dataclass
class GuardResult:
    sql: str
    tables: list[str]


def strip_fences(text: str) -> str:
    text = text.strip()
    if "```" in text:
        parts = text.split("```")
        text = max(parts[1::2] or [text], key=len)
        if text.lower().startswith("sql"):
            text = text[3:]
    return text.strip().rstrip(";").strip()


def guard_sql(sql: str, project: str, dataset: str, allowed: list[str], max_rows: int = 200) -> GuardResult:
    sql = strip_fences(sql)
    try:
        statements = sqlglot.parse(sql, read="bigquery")
    except sqlglot.errors.ParseError as e:
        raise UnsafeSQL(f"SQL inválido: {str(e).splitlines()[0]}") from e
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise UnsafeSQL("Debe ser exactamente una sentencia SQL.")
    tree = statements[0]

    if not isinstance(tree, exp.Query):
        raise UnsafeSQL("Solo se permiten consultas SELECT.")
    if any(tree.find_all(*FORBIDDEN)):
        raise UnsafeSQL("La consulta contiene operaciones de escritura o DDL.")

    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    allowed_l = {t.lower() for t in allowed}
    used = []
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if not table.db and name in cte_names:
            continue
        if name not in allowed_l:
            raise UnsafeSQL(f"Tabla no permitida: {table.sql(dialect='bigquery')}. Usa solo: {', '.join(sorted(allowed))}.")
        if table.db and table.db.lower() != dataset.lower():
            raise UnsafeSQL(f"Dataset no permitido: {table.db}. Usa `{project}.{dataset}.<tabla>`.")
        if table.catalog and table.catalog.lower() != project.lower():
            raise UnsafeSQL(f"Proyecto no permitido: {table.catalog}.")
        # Fully qualify every table so the query never depends on a default dataset
        table.set("catalog", exp.to_identifier(project))
        table.set("db", exp.to_identifier(dataset))
        used.append(name)
    if not used:
        raise UnsafeSQL("La consulta no lee ninguna tabla permitida.")

    limit = tree.args.get("limit")
    current = None
    if limit is not None:
        try:
            current = int(limit.expression.this)
        except (AttributeError, TypeError, ValueError):
            current = None
    if current is None or current > max_rows:
        tree = tree.limit(max_rows, copy=False)

    return GuardResult(sql=tree.sql(dialect="bigquery", pretty=True), tables=sorted(set(used)))
