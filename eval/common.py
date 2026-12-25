"""Shared helpers for the evaluation: question loading and gold results."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import yaml

from agent import config

EVAL_DIR = Path(__file__).resolve().parent
QUESTIONS_FILE = EVAL_DIR / "questions.yaml"
GOLD_FILE = EVAL_DIR / "gold_results.json"
RESULTS_DIR = EVAL_DIR / "results"
TABLE_PREFIX = f"`{config.GCP_PROJECT_ID}.{config.MARTS_DATASET}`"


def load_questions() -> list[dict]:
    qs = yaml.safe_load(QUESTIONS_FILE.read_text(encoding="utf-8"))
    for q in qs:
        q.setdefault("expected", "sql")
        q.setdefault("history", [])
        if q.get("gold"):
            q["gold"] = q["gold"].replace("{T}", TABLE_PREFIX)
    return qs


def df_to_records(df: pd.DataFrame) -> dict:
    return {"columns": [str(c) for c in df.columns],
            "rows": json.loads(df.to_json(orient="values", date_format="iso", double_precision=10))}


def records_to_df(rec: dict | None) -> pd.DataFrame | None:
    if rec is None:
        return None
    return pd.DataFrame(rec["rows"], columns=rec["columns"])


def load_gold() -> dict[str, pd.DataFrame]:
    raw = json.loads(GOLD_FILE.read_text(encoding="utf-8"))
    return {k: records_to_df(v) for k, v in raw.items()}
