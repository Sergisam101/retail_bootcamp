"""Semantic layer: loads semantic/metrics.yaml and retrieves the entries relevant to a question.

Retrieval is lexical (accent-insensitive token + phrase overlap against names and Spanish
synonyms). The catalog is small, so this is deterministic, free and fast; the eval in
week 3 measures whether it is good enough before reaching for embeddings.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

SEMANTIC_FILE = Path(__file__).resolve().parent.parent / "semantic" / "metrics.yaml"
STOPWORDS = set("""
de del la las el los y o en por para con que qué cual cuál cuales cuáles cuanto cuánto cuanta cuánta
cuantos cuántos como cómo fue fueron es son un una unos unas al a se lo le mas más menos entre
mi mis su sus este esta estos estas ese esa hay tiene tuvo me dime muestra dame
""".split())


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9%]+", " ", text).strip()


def tokens(text: str) -> set[str]:
    out = set()
    for t in normalize(text).split():
        if t in STOPWORDS or len(t) < 3:
            continue
        out.add(t[:6])  # crude stemming: vendió/vendido/ventas -> "vendi"/"ventas"
    return out


@dataclass
class Metric:
    name: str
    label: str
    table: str
    sql: str
    synonyms: list[str]
    notes: str = ""
    _phrases: list[str] = field(default_factory=list, repr=False)
    _tokens: set[str] = field(default_factory=set, repr=False)

    def __post_init__(self):
        self._phrases = [normalize(s) for s in self.synonyms + [self.label, self.name.replace("_", " ")]]
        self._tokens = set().union(*(tokens(p) for p in self._phrases))

    def score(self, question_norm: str, question_tokens: set[str]) -> float:
        phrase_hits = sum(1 for p in self._phrases if len(p) > 3 and re.search(rf"\b{re.escape(p)}\b", question_norm))
        return 2.0 * phrase_hits + len(self._tokens & question_tokens)


@dataclass
class Unsupported:
    concepts: list[str]
    reason: str

    def matches(self, question_norm: str) -> bool:
        return any(re.search(rf"\b{re.escape(normalize(c))}\b", question_norm) for c in self.concepts)


class SemanticLayer:
    def __init__(self, path: Path = SEMANTIC_FILE):
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.currency = spec.get("currency", "")
        self.tables: dict = spec["tables"]
        self.metrics = [Metric(**m) for m in spec["metrics"]]
        self.unsupported = [
            Unsupported([c.strip() for c in u["concept"].split(",")], u["reason"]) for u in spec["unsupported"]
        ]

    def retrieve(self, question: str, k: int = 4) -> list[Metric]:
        qn, qt = normalize(question), tokens(question)
        scored = sorted(((m.score(qn, qt), i, m) for i, m in enumerate(self.metrics)), key=lambda x: (-x[0], x[1]))
        hits = [m for s, _, m in scored if s > 0][:k]
        # Revenue is the default business metric ("¿cómo nos fue en marzo?")
        return hits or [m for m in self.metrics if m.name in ("net_revenue", "units_sold")]

    def unsupported_hits(self, question: str) -> list[Unsupported]:
        qn = normalize(question)
        return [u for u in self.unsupported if u.matches(qn)]

    def tables_context(self, project: str, dataset: str) -> str:
        lines = []
        for name, t in self.tables.items():
            lines.append(f"- `{project}.{dataset}.{name}`: {t['description']}")
            if t.get("grain"):
                lines.append(f"  grano: {', '.join(t['grain'])}")
            lines.append("  columnas: " + "; ".join(f"{c} {d}" for c, d in t["columns"].items()))
        return "\n".join(lines)

    @staticmethod
    def metrics_context(metrics: list[Metric]) -> str:
        out = []
        for m in metrics:
            out.append(f"- {m.name} — {m.label}. Tabla: {m.table}. SQL oficial: {m.sql.strip()}")
            if m.notes:
                out.append(f"  nota: {m.notes}")
        return "\n".join(out)

    def allowed_tables(self) -> list[str]:
        return list(self.tables)


@lru_cache(maxsize=1)
def get_semantic_layer() -> SemanticLayer:
    return SemanticLayer()
