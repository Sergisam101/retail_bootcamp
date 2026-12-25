"""Scoring shared by the runner and the report (results can be re-scored without re-running models)."""
from __future__ import annotations

import re

from eval.common import records_to_df
from eval.compare import result_matches

REFUSAL_RE = re.compile(
    r"no (tengo|tenemos|dispongo|disponemos|cuento|contamos|hay|existe|existen|se encontr|puedo|es posible|registra)|"
    r"lo siento|fuera de (mi|nuestro)|sin datos|no se dispone|no (est[aá]n?|se) (disponible|registra)|"
    r"(disponibles?|datos) (solo )?hasta el|no (incluye|incluyen|cubre|cubren)",
    re.I,
)


# Questions whose label column is free text chosen by the model: only the numbers are compared
NUMERIC_ONLY = {"m12", "h22"}


def score_record(rec: dict, gold) -> dict:
    df = records_to_df(rec.get("result"))
    executed = df is not None
    empty = executed and (df.empty or bool(df.isna().all().all()))  # SUM() over no rows -> one NULL row
    answer = rec.get("answer") or ""
    declined = rec["action"] == "refuse" or (not executed and rec["action"] != "error" and bool(REFUSAL_RE.search(answer)))
    exp = rec["expected"]
    if exp == "sql":
        correct = executed and gold is not None and result_matches(gold, df, rec["compare"], rec.get("id") in NUMERIC_ONLY, answer)
    elif exp == "refuse":
        correct = declined
    elif exp == "refuse_or_empty":
        correct = declined or (empty and bool(REFUSAL_RE.search(answer)))
    else:  # chat
        correct = not executed and rec["action"] != "error"
    return {"correct": bool(correct), "declined": bool(declined), "executed": executed, "empty_result": bool(empty)}
