"""Execution accuracy: does the agent's result contain the same answer as the reference query?

Column names never matter (the model picks its own aliases). Each reference column must be
matched by some predicted column with the same values (numeric tolerance 0.5%). Rates may come
back as fractions or as percentages, so x100 is accepted too.
"""
from __future__ import annotations

import math
import unicodedata

import pandas as pd

REL_TOL = 0.005  # 0.5%
WEEKDAYS = {"monday": "lunes", "tuesday": "martes", "wednesday": "miercoles", "thursday": "jueves",
            "friday": "viernes", "saturday": "sabado", "sunday": "domingo"}


def _norm_str(v) -> str:
    s = unicodedata.normalize("NFD", str(v).strip().lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = WEEKDAYS.get(s, s)
    return s[:10] if len(s) >= 10 and s[4] == "-" and s[7] == "-" else s  # dates/timestamps -> YYYY-MM-DD


PERIOD_RE = __import__("re").compile(r"^\d{4}-(?:q)?(\d{1,2})$", __import__("re").I)  # "2024-12", "2024-Q1"


def _to_num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str) and (m := PERIOD_RE.match(v.strip())):
        return float(m.group(1))  # period labels compare with month / quarter numbers
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def _num_close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=1e-6) or (abs(a) < 0.5 and abs(b) < 0.5 and abs(a - b) < 5e-4)


def values_match(gold_vals: list, pred_vals: list, ordered: bool) -> bool:
    if len(gold_vals) != len(pred_vals):
        return False
    g_num = [_to_num(v) for v in gold_vals]
    p_num = [_to_num(v) for v in pred_vals]
    if all(x is not None for x in g_num) and all(x is not None for x in p_num):
        for scale in (1, 100, 0.01):
            g = g_num if ordered else sorted(g_num)
            p = [x / scale for x in p_num]
            p = p if ordered else sorted(p)
            if all(_num_close(a, b) for a, b in zip(g, p)):
                return True
        return False
    g = [_norm_str(v) for v in gold_vals]
    p = [_norm_str(v) for v in pred_vals]
    # booleans / numbers stored as strings: compare loosely
    g = [x.replace(".0", "") if x.endswith(".0") else x for x in g]
    p = [x.replace(".0", "") if x.endswith(".0") else x for x in p]
    return g == p if ordered else sorted(g) == sorted(p)


def _columns_match(gold: pd.DataFrame, pred: pd.DataFrame, ordered: bool, numeric_only: bool = False) -> bool:
    used = set()
    for gc in gold.columns:
        if numeric_only and not all(_to_num(v) is not None for v in gold[gc].tolist()):
            continue  # labels the model is free to choose ("verano", "fin de semana")
        gv = gold[gc].tolist()
        for i, pc in enumerate(pred.columns):
            if i in used:
                continue
            if values_match(gv, pred[pc].tolist(), ordered):
                used.add(i)
                break
        else:
            return False
    return True


def result_matches(gold: pd.DataFrame, pred: pd.DataFrame | None, mode: str, numeric_only: bool = False,
                   answer: str = "") -> bool:
    if pred is None or pred.empty:
        return False
    if mode == "scalar":
        target = _to_num(gold.iat[0, 0])
        if len(pred) == 1:
            return any(values_match([target], [v], True) for v in pred.iloc[0].tolist() if _to_num(v) is not None)
        # a breakdown is accepted only if it adds up to the answer AND the answer states the total
        from eval.faithfulness import parse_candidates
        quoted = [x for c in parse_candidates(answer) for x in c]
        for c in pred.columns:
            nums = [_to_num(v) for v in pred[c].tolist()]
            if all(x is not None for x in nums) and _num_close(sum(nums), target):
                return any(_num_close(x, target) or abs(x - target) <= 0.51 for x in quoted)
        return False
    if mode == "top1":
        # first predicted row must contain the first reference row's key and value
        return _columns_match(gold.head(1), pred.head(1), ordered=True, numeric_only=numeric_only)
    if mode == "ordered":  # extra trailing rows are tolerated ("top 3" answered with LIMIT 5)
        pred = pred.head(len(gold))
        return len(pred) == len(gold) and _columns_match(gold, pred, ordered=True, numeric_only=numeric_only)
    if mode == "set":
        return len(pred) == len(gold) and _columns_match(gold, pred, ordered=False, numeric_only=numeric_only)
    raise ValueError(mode)
