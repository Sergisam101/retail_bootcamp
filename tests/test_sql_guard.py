import pytest

from agent.sql_guard import UnsafeSQL, guard_sql

P, D = "retail-project-455206", "retail_marts"
ALLOWED = ["mart_daily_sales", "fct_sales", "dim_store", "dim_product", "mart_forecast_latest", "mart_forecast_vs_actual"]


def g(sql, **kw):
    return guard_sql(sql, P, D, ALLOWED, **kw)


def test_accepts_select_and_qualifies_tables():
    r = g("SELECT city, SUM(net_revenue) FROM mart_daily_sales GROUP BY city")
    assert f"`{P}`.{D}.mart_daily_sales" in r.sql
    assert "LIMIT 200" in r.sql


def test_strips_markdown_fences_and_semicolon():
    r = g("```sql\nSELECT 1 AS x FROM `retail-project-455206.retail_marts.dim_store`;\n```")
    assert r.tables == ["dim_store"]


def test_caps_large_limit_and_keeps_small():
    assert "LIMIT 200" in g("SELECT * FROM dim_store LIMIT 100000").sql
    assert "LIMIT 5" in g("SELECT * FROM dim_store LIMIT 5").sql


def test_allows_ctes_and_joins():
    sql = """WITH d AS (SELECT sale_date, SUM(units_sold) u FROM mart_daily_sales GROUP BY 1)
             SELECT AVG(u) FROM d"""
    assert g(sql).tables == ["mart_daily_sales"]
    sql = "SELECT s.city, COUNT(DISTINCT f.sale_id) FROM fct_sales f JOIN dim_store s USING (store_id) GROUP BY 1"
    assert g(sql).tables == ["dim_store", "fct_sales"]


@pytest.mark.parametrize("sql", [
    "DELETE FROM mart_daily_sales WHERE TRUE",
    "UPDATE dim_store SET city = 'x' WHERE TRUE",
    "DROP TABLE dim_store",
    "INSERT INTO dim_store (store_id) VALUES ('x')",
    "CREATE TABLE x AS SELECT * FROM dim_store",
    "SELECT 1; DROP TABLE dim_store",
])
def test_rejects_writes_and_multiple_statements(sql):
    with pytest.raises(UnsafeSQL):
        g(sql)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM `retail-project-455206.retail_sales.historical_sales`",  # raw dataset
    "SELECT * FROM `other-project.retail_marts.dim_store`",                  # other project
    "SELECT * FROM `bigquery-public-data.samples.shakespeare`",
    "SELECT * FROM retail_marts.INFORMATION_SCHEMA.TABLES",
    "SELECT 1",                                                               # no table
])
def test_rejects_tables_outside_marts(sql):
    with pytest.raises(UnsafeSQL):
        g(sql)


def test_rejects_garbage():
    with pytest.raises(UnsafeSQL):
        g("lo siento, no puedo")
