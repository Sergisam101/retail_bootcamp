"""Answer faithfulness: are the numbers quoted in the answer present in the query result?

Deterministic and free. Spanish number formats are parsed ("Bs 1.854.084,59", "15,3%").
Years, day numbers and small counts ("top 3") are ignored. A number is supported if it
matches any result value (or value x100 for rates), allowing for rounding in the text.
"""
from __future__ import annotations

import re

import pandas as pd

NUM_RE = re.compile(
    r"(?<![\w.,])(-?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|-?\d+(?:[.,]\d+)?)(\s*%)?(\s*(?:millones|mill\.?|mil)\b)?", re.I)


def _interpretations(raw: str) -> list[float]:
    """Spanish (1.854.084,59) and English (1,854,084.59) formats; ambiguous ones yield both."""
    out = []
    for thousands, decimal in ((".", ","), (",", ".")):
        body = raw.lstrip("-")
        int_part, _, frac = body.rpartition(decimal) if decimal in body else (body, "", "")
        if not int_part:
            int_part, frac = frac, ""
        groups = int_part.split(thousands)
        if len(groups) > 1 and not all(len(g) == 3 for g in groups[1:]):
            continue
        if decimal in body and thousands in frac:
            continue
        try:
            v = float("".join(groups) + ("." + frac if frac else ""))
        except ValueError:
            continue
        out.append(-v if raw.startswith("-") else v)
    return list(dict.fromkeys(out)) or [float(raw.replace(",", "."))]


def parse_candidates(text: str) -> list[list[float]]:
    out = []
    for m in NUM_RE.finditer(text):
        raw, pct, mult = m.group(1), m.group(2), (m.group(3) or "").strip().lower()
        factor = 1_000_000 if mult.startswith("mill") else 1_000 if mult == "mil" else 1
        cands = [v * factor for v in _interpretations(raw)]
        v0 = cands[0]
        if not pct and factor == 1 and float(v0).is_integer() and (1900 <= v0 <= 2100 or 0 <= v0 <= 31):
            continue  # years, days, months, "top 5"
        out.append(cands)
    return out


def parse_numbers(text: str) -> list[float]:
    return [c[0] for c in parse_candidates(text)]


def _supported(x: float, values: list[float]) -> bool:
    for v in values:
        for cand in (v, v * 100):
            if cand == 0:
                if abs(x) < 1e-9:
                    return True
                continue
            # allow rounding to the precision shown in the text (e.g. "Bs 59,1 millones", "12,9%")
            if abs(x - cand) / abs(cand) <= 0.006 or abs(x - cand) <= 0.051:
                return True
    return False


def numeric_faithfulness(answer: str, df: pd.DataFrame | None) -> tuple[float | None, list[float]]:
    """Returns (share of quoted numbers supported by the result, unsupported numbers)."""
    nums = parse_candidates(answer or "")
    if not nums:
        return None, []
    values = []
    if df is not None and not df.empty:
        for v in df.to_numpy().ravel():
            try:
                f = float(v)
                if f == f:
                    values.append(f)
            except (TypeError, ValueError):
                continue
        # derived values the answer may legitimately quote
        num = df.select_dtypes("number")
        if not num.empty:
            values += num.sum().tolist()
            if len(num) >= 2:  # gaps between top rows ("El Alto quedó a Bs 965")
                for c in num.columns:
                    col = num[c].dropna().tolist()
                    values += [abs(a - b) for a, b in zip(col, col[1:])]
                    if col and col[0]:
                        values += [abs(col[1] / col[0] - 1)] if len(col) > 1 else []
    unsupported = [c[0] for c in nums if not any(_supported(x, values) for x in c)]
    return 1 - len(unsupported) / len(nums), unsupported
