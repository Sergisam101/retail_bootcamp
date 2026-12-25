"""Run the evaluation set against one assistant configuration.

    python -m eval.run_eval --config v2_gemini [--limit 10] [--judge] [--sleep 2]

Results are appended to eval/results/<config>.jsonl (resumable: done ids are skipped).
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from agent.graph import AskTheData
from agent.llm import get_llm
from agent.warehouse import get_warehouse
from eval.baseline_v1 import V1Assistant
from eval.common import RESULTS_DIR, df_to_records, load_gold, load_questions
from eval.scoring import score_record
from eval.faithfulness import numeric_faithfulness
from eval.judge import judge_answer

CONFIGS = {
    # name: (description, factory)
    "v1": ("v1 architecture (keyword router, no validation) + Gemini 3.5 Flash-Lite",
           lambda: V1Assistant(get_llm("gemini"))),
    "v2_gemini": ("v2 agent + Gemini 3.5 Flash-Lite",
                  lambda: AskTheData(get_llm("gemini"), get_warehouse())),
    "v2_qwen": ("v2 agent + Qwen3.8 27B (open-source, Groq)",
                lambda: AskTheData(get_llm("groq", "qwen/qwen3.8-27b"), get_warehouse())),
    "v2_gptoss": ("v2 agent + gpt-oss-120b (open-source, Groq)",
                  lambda: AskTheData(get_llm("groq", "openai/gpt-oss-120b"), get_warehouse())),
    "v2_gemini_no_semantic": ("v2 without semantic layer (no metric definitions / refusal hints)",
                              lambda: AskTheData(get_llm("gemini"), get_warehouse(), use_semantic=False)),
    "v2_gemini_no_retry": ("v2 without self-correction (1 SQL attempt)",
                           lambda: AskTheData(get_llm("gemini"), get_warehouse(), max_attempts=1)),
}
JUDGE = ("groq", "openai/gpt-oss-20b")
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, choices=CONFIGS)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ids", help="comma-separated question ids")
    ap.add_argument("--judge", action="store_true", help="LLM-as-judge faithfulness on answered questions")
    ap.add_argument("--sleep", type=float, default=1.0, help="pause between questions (rate limits)")
    ap.add_argument("--out", help="output JSONL (default eval/results/<config>.jsonl)")
    ap.add_argument("--run-id", default="", help="tag stored with every record (e.g. the Airflow run date)")
    args = ap.parse_args()

    desc, factory = CONFIGS[args.config]
    assistant, gold = factory(), load_gold()
    judge = get_llm(*JUDGE) if args.judge else None
    out = Path(args.out) if args.out else RESULTS_DIR / f"{args.config}.jsonl"
    out.parent.mkdir(exist_ok=True)
    done = {json.loads(line)["id"] for line in out.read_text(encoding="utf-8").splitlines()} if out.exists() else set()

    qs = [q for q in load_questions() if q["id"] not in done]
    if args.ids:
        qs = [q for q in qs if q["id"] in args.ids.split(",")]
    qs = qs[: args.limit] if args.limit else qs
    print(f"{args.config}: {desc}\n{len(done)} done, running {len(qs)}")

    throttled = 0
    for i, q in enumerate(qs, 1):
        r = assistant.ask(q["question"], [tuple(h) for h in q["history"]])
        if r.errors and "RateLimit" in r.errors[-1]:
            # provider quota, not a model failure: don't record it, retry on the next (resumed) run
            throttled += 1
            print(f"[{i}/{len(qs)}] {q['id']} rate-limited, skipped ({r.errors[-1][150:260]})", flush=True)
            if throttled >= 3:
                raise SystemExit("Provider quota exhausted; re-run later to resume.")
            time.sleep(30)
            continue
        throttled = 0
        executed = r.df is not None
        rec = {
            "id": q["id"], "category": q["category"], "expected": q["expected"], "compare": q.get("compare"),
            "question": q["question"], "config": args.config, "run_id": args.run_id,
            "action": r.action, "sql": r.sql, "answer": r.answer,
            "result": df_to_records(r.df.head(50)) if executed else None,
        }
        s = score_record(rec, gold.get(q["id"]))
        faith, unsupported = (numeric_faithfulness(r.answer, r.df) if executed else (None, []))
        jf, issue = (judge_answer(judge, q["question"], r.df, r.answer)
                     if judge and executed and r.answer else (None, ""))
        rec.update({
            **s,
            "faith_numeric": faith, "unsupported_numbers": unsupported,
            "judge_faithful": jf, "judge_issue": issue,
            "attempts": r.attempts, "errors": r.errors, "retrieved_metrics": r.retrieved_metrics,
            "llm_calls": r.llm_calls, "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
            "total_tokens": r.total_tokens, "bytes_processed": r.bytes_processed, "latency_s": r.latency_s,
            "provider": r.provider, "model": r.model, "ts": datetime.now(timezone.utc).isoformat(),
        })
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        mark = "✓" if s["correct"] else "✗"
        print(f"[{i}/{len(qs)}] {mark} {q['id']} {r.action:<6} {r.latency_s:>5.1f}s "
              f"faith={faith if faith is None else round(faith, 2)} judge={jf} {('ERR ' + r.errors[-1][:60]) if r.errors else ''}")
        time.sleep(args.sleep)


if __name__ == "__main__":
    main()
