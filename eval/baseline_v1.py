"""The v1 assistant (genai_assistant/), reproduced for the evaluation.

Same logic as v1 — keyword router, prompt_base over the legacy tables, no SQL validation,
no history on data questions, a second LLM call to explain — but with the same LLM as v2,
so the comparison measures the architecture, not the model.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
from google.cloud import bigquery
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agent.graph import AgentResult
from agent.warehouse import get_warehouse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "genai_assistant"))
from prompt import prompt_base  # noqa: E402  (v1 prompt, already fixed in week 1)

V1_CHAT_SYSTEM = """Eres MIA, el asistente virtual oficial de Mayora, una cadena boliviana de tiendas mayoristas \
con presencia en La Paz, Cochabamba y Santa Cruz. Ayudas con información del catálogo, inteligencia de negocios \
en retail e información operativa de tiendas. Actúa de forma amigable, profesional y enfocada en datos del negocio."""

V1_ANSWER = """Eres un asistente de BI para retail. El usuario preguntó: {pregunta}

El resultado de BigQuery fue:
{resultado}

Tu tarea es responder estrictamente con base en ese resultado.
- Si el resultado está vacío o no tiene suficientes datos, responde que no se encontraron datos relevantes.
- Nunca inventes ni adivines valores.
- Sé breve, profesional y enfocado en negocio."""


def detectar_si_requiere_datos(pregunta: str) -> str:  # copied from genai_assistant/chat_engine.py
    pregunta = pregunta.lower()
    forecast_keywords = ["pronóstico", "predicción", "próximo mes", "próxima semana", "demanda futura", "forecast", "esperamos", "nos ira"]
    if any(p in pregunta for p in forecast_keywords):
        return "forecast"
    ventas_keywords = ["cuánto", "cuáles", "ventas", "vendido", "vendieron", "ingresos", "unidades"]
    if any(p in pregunta for p in ventas_keywords):
        return "ventas"
    return "general"


class V1Assistant:
    def __init__(self, llm):
        self.llm = llm
        self.client = get_warehouse().client

    def _invoke(self, msgs, usage):
        r = self.llm.invoke(msgs)
        m = getattr(r, "usage_metadata", None) or {}
        usage["calls"] += 1
        usage["in"] += m.get("input_tokens", 0)
        usage["out"] += m.get("output_tokens", 0)
        usage["total"] += m.get("total_tokens", 0)
        return r.content if isinstance(r.content, str) else str(r.content)

    def ask(self, question: str, history: list | None = None) -> AgentResult:
        t0, usage = time.perf_counter(), {"calls": 0, "in": 0, "out": 0, "total": 0}
        res = AgentResult(question=question, answer="", action="chat",
                          provider=(self.llm.metadata or {}).get("provider", ""), model=self.llm.model_name)
        try:
            if detectar_si_requiere_datos(question) == "general":
                msgs = [SystemMessage(V1_CHAT_SYSTEM)]
                for role, content in (history or []):  # v1 kept memory only in the general chain
                    msgs.append(HumanMessage(content) if role == "user" else AIMessage(content))
                res.answer = self._invoke(msgs + [HumanMessage(question)], usage)
            else:
                res.action = "sql"
                raw = self._invoke([HumanMessage(prompt_base + f"""
Basado en esta pregunta de negocio: {question}
Genera una consulta SQL para BigQuery.
Usa solo las tablas que conoces.
Devuelve solo la consulta dentro de un bloque de ```sql.
""")], usage).strip()
                sql = raw.split("```sql")[1].split("```")[0].strip() if "```sql" in raw else raw
                sql = sql.replace("retail-project-455206:retail_sales", "retail-project-455206.retail_sales")
                res.sql, res.attempts = sql, 1
                job = self.client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=2_000_000_000))
                df = job.result(timeout=60).to_dataframe()
                res.df, res.bytes_processed = df, job.total_bytes_processed or 0
                lines = ["- " + ", ".join(f"{k}: {v}" for k, v in row.items()) for row in df.to_dict("records")]
                resultado = "\n".join(lines) or "No se encontraron resultados."
                if len(resultado) > 5000:
                    resultado = resultado[:5000] + "\n...[truncado]..."
                res.answer = self._invoke([HumanMessage(V1_ANSWER.format(pregunta=question, resultado=resultado))], usage)
        except Exception as e:  # in v1 this crashed the Streamlit app
            res.action, res.errors = "error", [f"{type(e).__name__}: {str(e)[:300]}"]
            res.answer = res.answer or "Error"
        res.llm_calls, res.input_tokens, res.output_tokens, res.total_tokens = (
            usage["calls"], usage["in"], usage["out"], usage["total"])
        res.latency_s = round(time.perf_counter() - t0, 2)
        return res
