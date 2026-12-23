"""Weeks 12 and 13: two BEIR test collections and the ranking metrics.

    scifact   5,183 scientific abstracts; 300 test claims to check against them
    fiqa      about 57,600 finance forum posts; 648 test questions

Both come with human relevance judgements (BEIR, Thakur et al., 2021). They are downloaded on
first use at a pinned revision and are not stored in this repository.
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

import numpy as np

CACHE = Path.home() / ".cache" / "beir"
DATASETS = ["scifact", "fiqa"]
REVISION = {"scifact": ("b3b5335604bf5ee3c4447671af975ea25143d4f5", "2938d17dc3b09882fdb8c12bbbe2e2dc0e75a029"),
            "fiqa": ("979c07a7cb5ccc6ca009792241fa1250b98055dd", "252958f2d646e22cab6d0c72dd3f0d5de6d0655a")}
HUB = "https://huggingface.co/datasets/BeIR/{repo}/resolve/{rev}/{path}"
TOP = 100          # depth of every saved ranking


def _get(repo: str, rev: str, path: str) -> Path:
    out = CACHE / repo / rev[:8] / path.replace("/", "_")
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(".part")          # a broken download never looks finished
        urllib.request.urlretrieve(HUB.format(repo=repo, rev=rev, path=path), part)
        part.rename(out)
    return out


def load(name: str, split: str = "test", n_queries: int | None = None) -> dict:
    """{"name", "docs": [{id, title, text}], "queries": [{qid, text}], "qrels": {qid: set of doc ids}}"""
    import pandas as pd
    rev, qrev = REVISION[name]
    parts = {p: pd.read_parquet(_get(name, rev, f"{p}/{p}-00000-of-00001.parquet")) for p in ("corpus", "queries")}
    judged = pd.read_csv(_get(f"{name}-qrels", qrev, f"{split}.tsv"), sep="\t", dtype=str)
    qrels: dict[str, set] = {}
    for q, d, s in zip(judged["query-id"], judged["corpus-id"], judged["score"]):
        if int(s) > 0:
            qrels.setdefault(q, set()).add(d)
    c, q = parts["corpus"], parts["queries"]
    docs = [dict(id=str(i), title=t or "", text=x or "") for i, t, x in zip(c["_id"], c["title"], c["text"])]
    queries = [dict(qid=str(i), text=x) for i, x in zip(q["_id"], q["text"]) if str(i) in qrels]
    return dict(name=name, docs=docs, queries=queries[:n_queries], qrels=qrels)


def full_text(d: dict) -> str:
    return f"{d['title']} {d['text']}".strip()


# ------------------------------------------------------------------ metrics (binary relevance)
def ndcg(ranked: list[str], rel: set, k: int = 10) -> float:
    gain = sum(1 / np.log2(r + 2) for r, d in enumerate(ranked[:k]) if d in rel)
    return float(gain / sum(1 / np.log2(r + 2) for r in range(min(k, len(rel)))))


def recall(ranked: list[str], rel: set, k: int) -> float:
    return len(rel & set(ranked[:k])) / len(rel)


def mrr(ranked: list[str], rel: set, k: int = 10) -> float:
    return next((1 / (r + 1) for r, d in enumerate(ranked[:k]) if d in rel), 0.0)


def score(ranked: list[str], rel: set) -> dict:
    return dict(ndcg10=ndcg(ranked, rel), recall10=recall(ranked, rel, 10), recall100=recall(ranked, rel, 100),
                mrr10=mrr(ranked, rel), top10=ranked[:10],
                rel_ranks=[r + 1 for r, d in enumerate(ranked) if d in rel], n_rel=len(rel))


def top_k(scores: np.ndarray, k: int = TOP) -> np.ndarray:
    """Indices of the k best scores, best first, ties by index."""
    k = min(k, len(scores))
    best = np.argpartition(-scores, k - 1)[:k]
    return best[np.lexsort((best, -scores[best]))]
