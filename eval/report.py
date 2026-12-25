"""Aggregate eval/results/*.jsonl into eval/results/REPORT.md + charts.

    python -m eval.report
"""
from __future__ import annotations

import json

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from eval.common import RESULTS_DIR, load_gold, records_to_df  # noqa: E402
from eval.faithfulness import numeric_faithfulness  # noqa: E402
from eval.run_eval import CONFIGS  # noqa: E402
from eval.scoring import score_record  # noqa: E402

ORDER = ["v1", "v2_gemini", "v2_qwen", "v2_gptoss", "v2_gemini_no_semantic", "v2_gemini_no_retry"]
LABELS = {
    "v1": "v1 (Gemini)", "v2_gemini": "v2 · Gemini 3.5 Flash-Lite", "v2_qwen": "v2 · Qwen3.8 27B",
    "v2_gptoss": "v2 · gpt-oss-120b", "v2_gemini_no_semantic": "v2 · sin capa semántica",
    "v2_gemini_no_retry": "v2 · sin autocorrección",
}
CATS = ["easy", "medium", "hard", "relative", "followup", "refuse", "chat"]
CAT_ES = {"easy": "Fácil", "medium": "Media", "hard": "Difícil", "relative": "Fechas relativas",
          "followup": "Seguimiento", "refuse": "Debe negarse", "chat": "Conversación"}
# Reference categorical palette (validated): slots 1-4, fixed order, never cycled
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def load() -> pd.DataFrame:
    gold, rows = load_gold(), []
    for cfg in ORDER:
        path = RESULTS_DIR / f"{cfg}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            rec.update(score_record(rec, gold.get(rec["id"])))  # re-score with the current rules
            df = records_to_df(rec.get("result"))
            rec["faith_numeric"], rec["unsupported_numbers"] = (
                numeric_faithfulness(rec["answer"], df) if rec["executed"] else (None, []))
            rows.append(rec)
    return pd.DataFrame(rows)


def summarize(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    for cfg, g in d.groupby("config", sort=False):
        sqlq = g[g.expected == "sql"]
        answered = g[g.executed & g.answer.notna() & (g.expected == "sql")]
        judged = answered.judge_faithful.dropna()
        fn = answered.faith_numeric.dropna()
        out.append({
            "config": cfg, "n": len(g),
            "accuracy": g.correct.mean(),
            "exec_accuracy": sqlq.correct.mean(),
            "refusal_accuracy": g[g.category == "refuse"].correct.mean(),
            "valid_sql_rate": (sqlq.executed & (sqlq.action != "error")).mean(),
            "faith_numeric": fn.mean() if len(fn) else None,
            "answers_with_invented_numbers": (fn < 1).mean() if len(fn) else None,
            "judge_faithful": judged.astype(float).mean() if len(judged) else None,
            "self_corrected": (sqlq.attempts > 1).mean(),
            "errors": (g.action == "error").sum(),
            "latency_p50": g.latency_s.median(), "latency_p95": g.latency_s.quantile(0.95),
            "llm_calls": g.llm_calls.mean(), "tokens": g.total_tokens.mean(),
            "mb_scanned": g.bytes_processed.mean() / 1e6,
        })
    return pd.DataFrame(out).set_index("config").reindex([c for c in ORDER if c in d.config.unique()])


def by_category(d: pd.DataFrame) -> pd.DataFrame:
    t = d.pivot_table(index="config", columns="category", values="correct", aggfunc="mean")
    return t.reindex(index=[c for c in ORDER if c in t.index], columns=[c for c in CATS if c in t.columns])


def _style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT2, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)


def chart_overall(s: pd.DataFrame, path):
    s = s.sort_values("accuracy")
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(s) + 1.2), dpi=200)
    y = range(len(s))
    ax.barh(y, s.accuracy * 100, height=0.55, color=SERIES[0])
    for i, v in enumerate(s.accuracy * 100):
        ax.text(v + 1, i, f"{v:.0f}%", va="center", color=TEXT, fontsize=10)
    ax.set_yticks(list(y), [LABELS[c] for c in s.index], color=TEXT, fontsize=10)
    ax.set_xlim(0, 105)
    ax.set_xlabel("Respuestas correctas (100 preguntas)", color=TEXT2)
    _style(ax)
    ax.set_title("Precisión total por configuración", color=TEXT, loc="left", fontsize=12, pad=12)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def chart_by_category(t: pd.DataFrame, path):
    configs = [c for c in ["v1", "v2_gemini", "v2_qwen", "v2_gptoss"] if c in t.index]
    cats = [c for c in CATS if c != "chat" and c in t.columns]
    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=200)
    w = 0.8 / len(configs)
    for i, cfg in enumerate(configs):  # color follows the configuration, fixed order
        xs = [j + (i - (len(configs) - 1) / 2) * w for j in range(len(cats))]
        ax.bar(xs, t.loc[cfg, cats] * 100, width=w * 0.9, color=SERIES[i], label=LABELS[cfg],
               edgecolor="white", linewidth=1)
    ax.set_xticks(range(len(cats)), [CAT_ES[c] for c in cats], color=TEXT)
    ax.set_ylim(0, 105)
    ax.set_ylabel("% correctas", color=TEXT2)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT2, length=0)
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, ncol=len(configs), loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=9)
    ax.set_title("Precisión por tipo de pregunta", color=TEXT, loc="left", fontsize=12, pad=12)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def pct(x):
    return "—" if x is None or pd.isna(x) else f"{x * 100:.0f}%"


def examples(d: pd.DataFrame, cfg: str, k: int = 4) -> list[str]:
    g = d[(d.config == cfg) & ~d.correct].head(k)
    lines = []
    for r in g.itertuples():
        why = (r.errors[-1][:120] if r.errors else
               "inventó cifras sin consultar datos" if r.expected == "sql" and not r.executed and r.action != "error" else
               "no se negó" if r.expected.startswith("refuse") else "resultado distinto al esperado")
        lines.append(f"- `{r.id}` *{r.question}* — {why}")
    return lines


def main():
    d = load()
    if d.empty:
        raise SystemExit("No results yet: run python -m eval.run_eval --config <name>")
    s, t = summarize(d), by_category(d)
    chart_overall(s, RESULTS_DIR / "accuracy_overall.png")
    chart_by_category(t, RESULTS_DIR / "accuracy_by_category.png")

    md = ["# Ask the Data — evaluation report", "",
          f"{d.id.nunique()} questions × {d.config.nunique()} configurations. "
          "Execution accuracy compares the agent's result with a reference query (column names ignored, 0.5% tolerance). "
          "Faithfulness checks the final answer against the result: *numeric* = every quoted number appears in the result; "
          "*judge* = an LLM auditor (gpt-oss-20b) checks rankings and comparisons.", "",
          "![Overall accuracy](accuracy_overall.png)", "",
          "| Configuration | Total | SQL questions | Refusals | Valid SQL | Numeric faithfulness | Answers w/ invented numbers | Judge faithful | Self-corrected | p50 latency | p95 latency | Tokens / q |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for cfg, r in s.iterrows():
        md.append(f"| {LABELS[cfg]} | **{pct(r.accuracy)}** | {pct(r.exec_accuracy)} | {pct(r.refusal_accuracy)} | "
                  f"{pct(r.valid_sql_rate)} | {pct(r.faith_numeric)} | {pct(r.answers_with_invented_numbers)} | "
                  f"{pct(r.judge_faithful)} | {pct(r.self_corrected)} | {r.latency_p50:.1f} s | {r.latency_p95:.1f} s | {r.tokens:,.0f} |")
    md += ["", "![Accuracy by category](accuracy_by_category.png)", "",
           "| Configuration | " + " | ".join(CAT_ES[c] for c in t.columns) + " |",
           "|---|" + "---|" * len(t.columns)]
    for cfg, r in t.iterrows():
        md.append(f"| {LABELS[cfg]} | " + " | ".join(pct(v) for v in r) + " |")
    md += ["", "## Configurations", ""] + [f"- **{LABELS[c]}** (`{c}`): {CONFIGS[c][0]}" for c in s.index]
    for cfg in s.index:
        ex = examples(d, cfg)
        if ex:
            md += ["", f"### Failures — {LABELS[cfg]} (first {len(ex)})"] + ex
    (RESULTS_DIR / "REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    s.to_csv(RESULTS_DIR / "summary.csv")
    print(s[["accuracy", "exec_accuracy", "refusal_accuracy", "judge_faithful", "latency_p50", "tokens"]].round(3).to_string())


if __name__ == "__main__":
    main()
