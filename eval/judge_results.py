"""Post-hoc LLM-as-judge pass over stored results (keeps judge calls off the agent's rate limits).

    python -m eval.judge_results --config v2_gemini [--sleep 4]

Fills judge_faithful / judge_issue for every answered SQL question that has no verdict yet.
"""
from __future__ import annotations

import argparse
import json
import time

from agent.llm import get_llm
from eval.common import RESULTS_DIR, records_to_df
from eval.judge import judge_answer

# Judge with a different model family than the one that wrote the answer (limits self-preference bias)
JUDGES = {"gemini": ("groq", "openai/gpt-oss-20b"), "groq": ("gemini", None)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--sleep", type=float, default=4.0)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    path = RESULTS_DIR / f"{args.config}.jsonl"
    recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    provider = recs[0]["provider"] if recs else "gemini"
    jp, jm = JUDGES.get(provider, JUDGES["gemini"])
    judge, n = get_llm(jp, jm), 0
    print(f"{args.config}: answers by {provider}, judged by {judge.model_name}")
    for r in recs:
        if args.limit and n >= args.limit:
            break
        if r.get("judge_faithful") is not None or not r.get("result") or not r.get("answer") or r["expected"] != "sql":
            continue
        verdict, issue = judge_answer(judge, r["question"], records_to_df(r["result"]), r["answer"])
        if verdict is None:
            print(f"{r['id']}: {issue}; stopping (re-run later to resume)")
            break
        r["judge_faithful"], r["judge_issue"], r["judge_model"] = verdict, issue, judge.model_name
        n += 1
        print(f"{r['id']} judge={r['judge_faithful']} {r['judge_issue'][:80]}", flush=True)
        path.write_text("".join(json.dumps(x, ensure_ascii=False, default=str) + "\n" for x in recs), encoding="utf-8")
        time.sleep(args.sleep)
    print(f"{args.config}: judged {n}")


if __name__ == "__main__":
    main()
