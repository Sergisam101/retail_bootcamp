"""LangGraph agent: retrieve -> plan -> validate -> execute -> answer, with self-correction.

    plan ──sql──► validate ──ok──► execute ──ok──► answer ──► END
     ▲  └chat/refuse──► END         │fail           │fail
     └──────────────────────────────┴───────────────┘  (up to MAX_SQL_ATTEMPTS)
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

import pandas as pd
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from agent import config, prompts
from agent.semantic import SemanticLayer, get_semantic_layer
from agent.sql_guard import UnsafeSQL, guard_sql
from agent.warehouse import QueryError, Warehouse

Action = Literal["sql", "chat", "refuse", "error"]


class State(TypedDict, total=False):
    question: str
    history: list[tuple[str, str]]
    metrics: list[str]
    unsupported: list[str]
    action: Action
    message: str
    sql: str
    error: str
    attempts: int
    errors: list[str]
    df: Any
    bytes_processed: int
    answer: str
    usage: dict


@dataclass
class AgentResult:
    question: str
    answer: str
    action: Action
    sql: str | None = None
    df: pd.DataFrame | None = None
    attempts: int = 0
    errors: list[str] = field(default_factory=list)
    retrieved_metrics: list[str] = field(default_factory=list)
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    bytes_processed: int = 0
    latency_s: float = 0.0
    provider: str = ""
    model: str = ""


def parse_plan(text: str) -> dict:
    """Tolerant JSON extraction: models sometimes wrap JSON in fences or add prose."""
    match = re.search(r"\{.*\}", text, re.S)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    if re.search(r"\bselect\b", text, re.I):  # bare SQL answer
        return {"action": "sql", "sql": text}
    return {"action": "error", "message": text}


class AskTheData:
    def __init__(self, llm, warehouse: Warehouse, semantic: SemanticLayer | None = None,
                 use_semantic: bool = True, max_attempts: int | None = None):
        """use_semantic / max_attempts exist for the evaluation ablations."""
        self.llm = llm
        self.use_semantic = use_semantic
        self.max_attempts = max_attempts or config.MAX_SQL_ATTEMPTS
        self.wh = warehouse
        self.sem = semantic or get_semantic_layer()
        self.first_day, self.last_day = warehouse.data_range()
        self.values = warehouse.catalog_values()
        self.graph = self._build()

    # ---------- helpers ----------
    def _call(self, state: State, messages) -> tuple[str, dict]:
        """Returns the model text and the updated usage counters (nodes must return them)."""
        resp = self.llm.invoke(messages)
        meta = getattr(resp, "usage_metadata", None) or {}
        u = dict(state.get("usage") or {"calls": 0, "in": 0, "out": 0, "total": 0})
        u["calls"] += 1
        u["in"] += meta.get("input_tokens", 0)
        u["out"] += meta.get("output_tokens", 0)
        # total includes hidden reasoning ("thinking") tokens, which are billed as output
        u["total"] = u.get("total", 0) + meta.get("total_tokens", 0)
        text = resp.content if isinstance(resp.content, str) else str(resp.content)
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        return text, u

    def _plan_messages(self, state: State) -> list:
        metrics = [m for m in self.sem.metrics if m.name in state["metrics"]] if self.use_semantic else []
        unsupported = ""
        if state.get("unsupported") and self.use_semantic:
            unsupported = "ATENCIÓN, esta pregunta menciona conceptos sin datos: " + "; ".join(state["unsupported"])
        system = prompts.PLAN_SYSTEM.format(
            first_day=self.first_day, last_day=self.last_day,
            tables=self.sem.tables_context(self.wh.project, self.wh.dataset),
            cities=", ".join(self.values["cities"]), stores=", ".join(self.values["stores"]),
            categories=", ".join(self.values["categories"]), products=", ".join(self.values["products"]),
            metrics=self.sem.metrics_context(metrics) if metrics else "(no disponible)", unsupported=unsupported,
        )
        msgs = [SystemMessage(system)]
        for role, content in state.get("history", [])[-6:]:
            msgs.append(HumanMessage(content) if role == "user" else AIMessage(content))
        msgs.append(HumanMessage(state["question"]))
        if state.get("error") and state.get("sql"):
            msgs.append(AIMessage(json.dumps({"action": "sql", "sql": state["sql"]}, ensure_ascii=False)))
            msgs.append(HumanMessage(prompts.PLAN_RETRY.format(sql=state["sql"], error=state["error"])))
        return msgs

    # ---------- nodes ----------
    def retrieve(self, state: State) -> State:
        q = state["question"]
        # include the previous user turn so follow-ups ("¿y en Cochabamba?") keep the metric
        prev = " ".join(c for r, c in state.get("history", [])[-2:] if r == "user")
        return {
            "metrics": [m.name for m in self.sem.retrieve(f"{prev} {q}")],
            "unsupported": [f"{', '.join(u.concepts)} → {u.reason}" for u in self.sem.unsupported_hits(q)],
            "attempts": 0, "errors": [], "error": "",
        }

    def plan(self, state: State) -> State:
        text, usage = self._call(state, self._plan_messages(state))
        plan = parse_plan(text)
        action = plan.get("action", "error")
        if action == "sql" and plan.get("sql"):
            return {"action": "sql", "sql": plan["sql"], "attempts": state.get("attempts", 0) + 1,
                    "error": "", "usage": usage}
        if action in ("chat", "refuse"):
            return {"action": action, "answer": plan.get("message") or "¿En qué puedo ayudarte?", "usage": usage}
        return {
            "action": "error", "attempts": state.get("attempts", 0) + 1, "usage": usage,
            "error": "Respuesta del modelo no válida: se esperaba JSON con action y sql.",
            "sql": plan.get("sql") or "",
        }

    def validate(self, state: State) -> State:
        try:
            guarded = guard_sql(state["sql"], self.wh.project, self.wh.dataset,
                                self.sem.allowed_tables(), max_rows=config.MAX_ROWS)
            self.wh.dry_run(guarded.sql)
            return {"sql": guarded.sql, "error": ""}
        except (UnsafeSQL, QueryError) as e:
            return {"error": str(e), "errors": state.get("errors", []) + [str(e)]}

    def execute(self, state: State) -> State:
        try:
            res = self.wh.run(state["sql"])
            return {"df": res.df, "bytes_processed": res.bytes_processed, "error": ""}
        except QueryError as e:
            return {"error": str(e), "errors": state.get("errors", []) + [str(e)]}

    def answer(self, state: State) -> State:
        df: pd.DataFrame = state["df"]
        shown = df.head(50)
        msgs = [
            SystemMessage(prompts.ANSWER_SYSTEM),
            HumanMessage(prompts.ANSWER_USER.format(
                question=state["question"], n_rows=len(df),
                truncated=", se muestran 50" if len(df) > 50 else "",
                table=shown.to_csv(index=False) if len(df) else "(sin filas)",
            )),
        ]
        text, usage = self._call(state, msgs)
        return {"answer": text, "usage": usage}

    def give_up(self, state: State) -> State:
        return {
            "action": "error",
            "answer": "No pude construir una consulta válida para esta pregunta. ¿Puedes reformularla "
                      "indicando la métrica, el periodo y la ciudad, tienda o producto?",
        }

    # ---------- routing ----------
    def _after_plan(self, state: State) -> str:
        if state["action"] == "sql":
            return "validate"
        if state["action"] == "error":
            return "plan" if state["attempts"] < self.max_attempts else "give_up"
        return END

    def _after_check(self, state: State, ok: str) -> str:
        if not state.get("error"):
            return ok
        return "plan" if state["attempts"] < self.max_attempts else "give_up"

    def _build(self):
        g = StateGraph(State)
        for name in ("retrieve", "plan", "validate", "execute", "answer", "give_up"):
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "retrieve")
        g.add_edge("retrieve", "plan")
        g.add_conditional_edges("plan", self._after_plan, ["validate", "plan", "give_up", END])
        g.add_conditional_edges("validate", lambda s: self._after_check(s, "execute"), ["execute", "plan", "give_up"])
        g.add_conditional_edges("execute", lambda s: self._after_check(s, "answer"), ["answer", "plan", "give_up"])
        g.add_edge("answer", END)
        g.add_edge("give_up", END)
        return g.compile()

    # ---------- public API ----------
    def ask(self, question: str, history: list[tuple[str, str]] | None = None) -> AgentResult:
        t0 = time.perf_counter()
        try:
            s: State = self.graph.invoke({"question": question, "history": history or [],
                                          "usage": {"calls": 0, "in": 0, "out": 0, "total": 0}})
        except Exception as e:  # provider down, rate limit, timeout: never crash the app
            msg = "límite de uso del modelo alcanzado" if "429" in str(e) else "el modelo no respondió"
            return AgentResult(
                question=question, action="error", errors=[f"{type(e).__name__}: {str(e)[:300]}"],
                answer=f"No pude responder ahora ({msg}). Intenta de nuevo en un momento o cambia de modelo.",
                latency_s=round(time.perf_counter() - t0, 2),
                provider=(getattr(self.llm, "metadata", None) or {}).get("provider", ""),
                model=getattr(self.llm, "model_name", "") or "",
            )
        u = s.get("usage", {})
        return AgentResult(
            question=question, answer=s.get("answer", ""), action=s.get("action", "error"),
            sql=s.get("sql") if s.get("action") in ("sql", "error") else None,
            df=s.get("df"), attempts=s.get("attempts", 0), errors=s.get("errors", []),
            retrieved_metrics=s.get("metrics", []), llm_calls=u.get("calls", 0),
            input_tokens=u.get("in", 0), output_tokens=u.get("out", 0), total_tokens=u.get("total", 0),
            bytes_processed=s.get("bytes_processed", 0), latency_s=round(time.perf_counter() - t0, 2),
            provider=(getattr(self.llm, "metadata", None) or {}).get("provider", ""),
            model=getattr(self.llm, "model_name", "") or "",
        )
