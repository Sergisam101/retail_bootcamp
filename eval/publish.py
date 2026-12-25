"""Load an eval run into BigQuery so quality can be tracked over time (used by the weekly DAG).

    python -m eval.publish --file eval/results/weekly/2026-01-05.jsonl --run-id 2026-01-05

Writes one row per question to `<project>.retail_eval.eval_results` with the pipeline's
service account (GOOGLE_APPLICATION_CREDENTIALS), never with the assistant's read-only one.
"""
from __future__ import annotations

import argparse
import json
import os

from google.cloud import bigquery

from agent import config
from eval.common import load_gold
from eval.scoring import score_record

DATASET = os.getenv("BQ_EVAL_DATASET", "retail_eval")
SCHEMA = [
    bigquery.SchemaField("run_id", "STRING"), bigquery.SchemaField("config", "STRING"),
    bigquery.SchemaField("model", "STRING"), bigquery.SchemaField("question_id", "STRING"),
    bigquery.SchemaField("category", "STRING"), bigquery.SchemaField("question", "STRING"),
    bigquery.SchemaField("correct", "BOOL"), bigquery.SchemaField("executed", "BOOL"),
    bigquery.SchemaField("declined", "BOOL"), bigquery.SchemaField("action", "STRING"),
    bigquery.SchemaField("faith_numeric", "FLOAT"), bigquery.SchemaField("judge_faithful", "BOOL"),
    bigquery.SchemaField("attempts", "INT64"), bigquery.SchemaField("total_tokens", "INT64"),
    bigquery.SchemaField("latency_s", "FLOAT"), bigquery.SchemaField("bytes_processed", "INT64"),
    bigquery.SchemaField("sql", "STRING"), bigquery.SchemaField("answer", "STRING"),
    bigquery.SchemaField("error", "STRING"), bigquery.SchemaField("ts", "TIMESTAMP"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--min-accuracy", type=float, default=0.0, help="exit 1 if accuracy is below this")
    args = ap.parse_args()

    gold, rows = load_gold(), []
    for line in open(args.file, encoding="utf-8"):
        r = json.loads(line)
        r.update(score_record(r, gold.get(r["id"])))
        rows.append({
            "run_id": args.run_id, "config": r["config"], "model": r["model"], "question_id": r["id"],
            "category": r["category"], "question": r["question"], "correct": r["correct"],
            "executed": r["executed"], "declined": r["declined"], "action": r["action"],
            "faith_numeric": r["faith_numeric"], "judge_faithful": r["judge_faithful"],
            "attempts": r["attempts"], "total_tokens": r["total_tokens"], "latency_s": r["latency_s"],
            "bytes_processed": r["bytes_processed"], "sql": r["sql"], "answer": r["answer"],
            "error": (r["errors"] or [None])[-1], "ts": r["ts"],
        })
    if not rows:
        raise SystemExit("empty run")

    client = bigquery.Client(project=config.GCP_PROJECT_ID, location=config.BQ_LOCATION)
    dataset = bigquery.Dataset(f"{config.GCP_PROJECT_ID}.{DATASET}")
    dataset.location = config.BQ_LOCATION  # same region as the marts
    client.create_dataset(dataset, exists_ok=True)
    table = f"{config.GCP_PROJECT_ID}.{DATASET}.eval_results"
    if _exists(client, table):  # idempotent: re-running a run_id replaces its rows
        client.query(f"DELETE FROM `{table}` WHERE run_id = @r", job_config=bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("r", "STRING", args.run_id)])).result()
    client.load_table_from_json(rows, table, job_config=bigquery.LoadJobConfig(
        schema=SCHEMA, write_disposition="WRITE_APPEND",
        time_partitioning=bigquery.TimePartitioning(field="ts"))).result()

    acc = sum(r["correct"] for r in rows) / len(rows)
    print(f"{len(rows)} rows -> {table}  accuracy={acc:.1%}")
    if acc < args.min_accuracy:
        raise SystemExit(f"accuracy {acc:.1%} below threshold {args.min_accuracy:.0%}")


def _exists(client, table) -> bool:
    try:
        client.get_table(table)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    main()
