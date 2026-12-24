"""Ask the Data — Streamlit chat for the Mayora BI agent (v2).

    streamlit run app/streamlit_app.py
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import config  # noqa: E402
from agent.graph import AskTheData  # noqa: E402
from agent.llm import get_llm  # noqa: E402
from agent.warehouse import get_warehouse  # noqa: E402

st.set_page_config(page_title="Ask the Data · Mayora", page_icon="🛒", layout="wide")

EXAMPLES = [
    "¿Qué tienda vendió más en septiembre de 2025?",
    "¿Cuál fue el ticket promedio por ciudad este año?",
    "¿Cuántas unidades de té helado esperamos vender la próxima semana?",
    "¿Cómo afectan los feriados a las unidades vendidas?",
    "¿Cuál es el margen de las galletas de avena?",
]


@st.cache_resource(show_spinner="Conectando con BigQuery…")
def load_agent(provider: str, model: str) -> AskTheData:
    return AskTheData(get_llm(provider, model or None), get_warehouse())


def auto_chart(df: pd.DataFrame):
    """Bar/line chart when the result is one dimension + numeric columns."""
    if df is None or df.empty or len(df) < 2 or len(df.columns) < 2:
        return
    num = df.select_dtypes("number").columns.tolist()
    dims = [c for c in df.columns if c not in num]
    if len(dims) != 1 or not num:
        return
    data = df.set_index(dims[0])[num[:2]]
    if pd.api.types.is_datetime64_any_dtype(df[dims[0]]) or "date" in dims[0] or "fecha" in dims[0]:
        st.line_chart(data)
    else:
        st.bar_chart(data)


with st.sidebar:
    st.header("⚙️ Modelo")
    provider = st.selectbox("Proveedor", list(config.PROVIDERS), index=list(config.PROVIDERS).index(config.DEFAULT_PROVIDER))
    model = st.text_input("Modelo", value=config.PROVIDERS[provider]["default_model"])
    if st.button("Nueva conversación"):
        st.session_state.messages = []
    st.divider()
    st.caption("Ejemplos")
    for ex in EXAMPLES:
        if st.button(ex, use_container_width=True):
            st.session_state.pending = ex

st.title("🛒 Ask the Data · Mayora")
st.caption("Pregunta en español sobre ventas, tickets, promociones y pronósticos. "
           "Las respuestas salen de BigQuery con métricas oficiales; si no hay datos, el asistente lo dice.")

try:
    agent = load_agent(provider, model)
except Exception as e:  # missing key, no BigQuery access...
    st.error(f"No se pudo iniciar el agente: {e}")
    st.stop()

st.session_state.setdefault("messages", [])
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("df") is not None:
            st.dataframe(msg["df"], hide_index=True)

question = st.chat_input("Ej.: ¿Qué categoría creció más este año?") or st.session_state.pop("pending", None)
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    history = [(m["role"], m["content"]) for m in st.session_state.messages[:-1]]
    with st.chat_message("assistant"):
        with st.spinner("Consultando…"):
            r = agent.ask(question, history)
        st.markdown(r.answer)
        if r.df is not None and not r.df.empty:
            auto_chart(r.df)
            st.dataframe(r.df, hide_index=True)
        with st.expander("Cómo lo calculé"):
            if r.sql:
                st.code(r.sql, language="sql")
            st.caption(
                f"Acción: {r.action} · métricas: {', '.join(r.retrieved_metrics)} · intentos SQL: {r.attempts} · "
                f"llamadas LLM: {r.llm_calls} · tokens: {r.input_tokens:,} in / {r.output_tokens:,} out · "
                f"BigQuery: {r.bytes_processed / 1e6:.1f} MB · {r.latency_s:.1f} s · {r.provider}/{r.model}"
            )
            for err in r.errors:
                st.caption(f"↻ corregido: {err}")
    st.session_state.messages.append({"role": "assistant", "content": r.answer, "df": r.df})
