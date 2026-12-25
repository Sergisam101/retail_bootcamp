"""Quality page: how well the assistant does on the 100-question evaluation set."""
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = ROOT / "eval" / "results"

st.set_page_config(page_title="Calidad · Ask the Data", layout="wide")
st.title("Calidad del asistente")
st.caption("100 preguntas en español con respuesta de referencia validada en BigQuery. "
           "Se compara el resultado del agente con el de referencia y se audita que la respuesta no invente cifras.")

if not (RESULTS / "summary.csv").exists():
    st.info("Aún no hay resultados. Ejecuta `python -m eval.run_eval --config v2_gemini` y luego `python -m eval.report`.")
    st.stop()

import pandas as pd  # noqa: E402

from eval.report import LABELS  # noqa: E402

s = pd.read_csv(RESULTS / "summary.csv", index_col=0)
best = s.accuracy.idxmax()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Precisión total (mejor config.)", f"{s.loc[best, 'accuracy']:.0%}", help=LABELS.get(best, best))
if "v1" in s.index:
    c2.metric("v1 (antes)", f"{s.loc['v1', 'accuracy']:.0%}")
c3.metric("Rechazos correctos", f"{s.loc[best, 'refusal_accuracy']:.0%}")
c4.metric("Latencia mediana", f"{s.loc[best, 'latency_p50']:.1f} s")

st.image(str(RESULTS / "accuracy_overall.png"))
st.image(str(RESULTS / "accuracy_by_category.png"))

show = s.rename(index=LABELS)[["accuracy", "exec_accuracy", "refusal_accuracy", "faith_numeric",
                               "judge_faithful", "latency_p50", "tokens"]]
show.columns = ["Total", "SQL", "Rechazos", "Fidelidad numérica", "Fidelidad (juez)", "Latencia p50 (s)", "Tokens/preg."]
st.dataframe(show.style.format({c: "{:.0%}" for c in show.columns[:5]} | {"Latencia p50 (s)": "{:.1f}", "Tokens/preg.": "{:,.0f}"}),
             use_container_width=True)

with st.expander("Informe completo"):
    report = (RESULTS / "REPORT.md").read_text(encoding="utf-8")
    st.markdown("\n".join(l for l in report.splitlines() if not l.startswith("![")))
