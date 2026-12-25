"""LLM-as-judge for qualitative faithfulness ("Santa Cruz has the lowest ticket" when it does not).

Uses a different model family than the one being evaluated to limit self-preference bias.
"""
from __future__ import annotations

import json
import re

import pandas as pd
from langchain_core.messages import HumanMessage, SystemMessage

JUDGE_SYSTEM = """Eres un auditor de calidad de un asistente de BI. Recibes una pregunta, el resultado exacto \
de la consulta SQL y la respuesta que el asistente dio al usuario.

Decide si la respuesta es FIEL al resultado:
- Toda cifra, ranking, comparación ("el más alto", "creció", "casi igual") debe estar respaldada por el resultado.
- Redondear está permitido. Omitir filas está permitido. Explicar en lenguaje simple está permitido.
- NO es fiel si afirma algo que contradice el resultado o que el resultado no permite saber.
- Juzga solo la fidelidad, no si el SQL era el adecuado.

Responde SOLO con JSON: {"faithful": true|false, "issue": "<si no es fiel: qué afirmación es incorrecta, en una frase>"}"""


def judge_answer(llm, question: str, df: pd.DataFrame | None, answer: str) -> tuple[bool | None, str]:
    table = df.head(50).to_csv(index=False) if df is not None and not df.empty else "(sin filas)"
    msgs = [SystemMessage(JUDGE_SYSTEM),
            HumanMessage(f"Pregunta: {question}\n\nResultado:\n{table}\n\nRespuesta del asistente:\n{answer}")]
    try:
        text = llm.invoke(msgs).content
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        data = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        return bool(data.get("faithful")), str(data.get("issue") or "")
    except Exception as e:  # judge failure must not break the eval
        return None, f"judge error: {type(e).__name__}: {str(e)[:120]}"
