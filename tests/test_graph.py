"""Graph routing tests with a scripted LLM and an in-memory warehouse (no API calls)."""
import json

import pandas as pd
import pytest
from langchain_core.messages import AIMessage

from agent.graph import AskTheData, parse_plan
from agent.warehouse import QueryError, QueryResult


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []
        self.model_name, self.metadata = "fake", {"provider": "fake"}

    def invoke(self, messages):
        self.prompts.append(messages)
        return AIMessage(self.replies.pop(0), usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})


class FakeWarehouse:
    project, dataset = "retail-project-455206", "retail_marts"

    def __init__(self, fail_dry_runs=0):
        self.fail_dry_runs = fail_dry_runs
        self.ran = []

    def data_range(self):
        return "2020-01-01", "2025-10-15"

    def catalog_values(self):
        return {"cities": ["la paz"], "stores": ["achumani (la paz)"], "categories": ["bebida"], "products": ["te helado"]}

    def dry_run(self, sql):
        if self.fail_dry_runs:
            self.fail_dry_runs -= 1
            raise QueryError("Unrecognized name: revenue at [1:12]")
        return 1000

    def run(self, sql):
        self.ran.append(sql)
        return QueryResult(df=pd.DataFrame({"city": ["la paz"], "ventas_netas_bob": [1234.5]}), bytes_processed=1000)


def plan(sql=None, action="sql", message=None):
    return json.dumps({"action": action, "sql": sql, "message": message})


GOOD_SQL = "SELECT city, SUM(net_revenue) AS ventas_netas_bob FROM mart_daily_sales GROUP BY 1"


def test_happy_path_two_llm_calls():
    llm = FakeLLM([plan(GOOD_SQL), "En La Paz se vendieron Bs 1.234."])
    r = AskTheData(llm, FakeWarehouse()).ask("¿Cuánto vendió La Paz?")
    assert r.action == "sql" and r.attempts == 1 and r.llm_calls == 2
    assert r.answer.startswith("En La Paz") and r.df.shape == (1, 2)
    assert "LIMIT 200" in r.sql and r.input_tokens == 200


def test_self_corrects_after_bigquery_error():
    llm = FakeLLM([plan("SELECT revenue FROM mart_daily_sales"), plan(GOOD_SQL), "ok"])
    wh = FakeWarehouse(fail_dry_runs=1)
    r = AskTheData(llm, wh).ask("ventas")
    assert r.attempts == 2 and r.errors == ["Unrecognized name: revenue at [1:12]"]
    retry_prompt = llm.prompts[1][-1].content
    assert "Unrecognized name" in retry_prompt and "SELECT revenue" in retry_prompt


def test_unsafe_sql_is_never_executed():
    llm = FakeLLM([plan("DELETE FROM mart_daily_sales WHERE TRUE")] * 3)
    wh = FakeWarehouse()
    r = AskTheData(llm, wh).ask("borra todo")
    assert r.action == "error" and r.attempts == 3 and wh.ran == []
    assert "No pude construir" in r.answer


def test_refusal_skips_sql():
    llm = FakeLLM([plan(action="refuse", message="No tengo datos de costos.")])
    wh = FakeWarehouse()
    r = AskTheData(llm, wh).ask("¿Cuál es el margen de las galletas?")
    assert r.action == "refuse" and r.sql is None and wh.ran == [] and r.llm_calls == 1
    system_prompt = llm.prompts[0][0].content
    assert "No hay datos de costos" in system_prompt  # unsupported hint was injected


def test_chat_needs_no_data():
    r = AskTheData(FakeLLM([plan(action="chat", message="¡Hola!")]), FakeWarehouse()).ask("hola")
    assert r.action == "chat" and r.answer == "¡Hola!"


def test_follow_up_keeps_history_and_metric():
    llm = FakeLLM([plan(GOOD_SQL), "ok"])
    history = [("user", "¿Cuál fue el ticket promedio en La Paz?"), ("assistant", "Bs 85")]
    r = AskTheData(llm, FakeWarehouse()).ask("¿y en Cochabamba?", history)
    assert "avg_ticket" in r.retrieved_metrics
    assert any("Bs 85" in m.content for m in llm.prompts[0])


def test_relative_dates_anchor_to_last_data_day():
    llm = FakeLLM([plan(GOOD_SQL), "ok"])
    AskTheData(llm, FakeWarehouse()).ask("ventas del mes pasado")
    assert '"Hoy" es 2025-10-15' in llm.prompts[0][0].content


@pytest.mark.parametrize("text,action", [
    ('```json\n{"action": "sql", "sql": "SELECT 1"}\n```', "sql"),
    ("Claro: SELECT city FROM mart_daily_sales", "sql"),
    ("no sé", "error"),
])
def test_parse_plan_is_tolerant(text, action):
    assert parse_plan(text)["action"] == action
