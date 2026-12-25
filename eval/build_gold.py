"""Run every reference SQL once and store its result (the expected answer).

    python -m eval.build_gold
"""
import json

from agent.warehouse import get_warehouse
from eval.common import GOLD_FILE, df_to_records, load_questions


def main():
    wh = get_warehouse()
    gold, total_bytes = {}, 0
    for q in load_questions():
        if not q.get("gold"):
            continue
        res = wh.run(q["gold"])
        total_bytes += res.bytes_processed
        if res.df.empty:
            raise RuntimeError(f"{q['id']}: reference query returned no rows")
        gold[q["id"]] = df_to_records(res.df)
        print(f"{q['id']}: {len(res.df)} rows  first={res.df.iloc[0].tolist()}")
    GOLD_FILE.write_text(json.dumps(gold, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(gold)} gold results -> {GOLD_FILE.name}  ({total_bytes / 1e6:.0f} MB scanned)")


if __name__ == "__main__":
    main()
