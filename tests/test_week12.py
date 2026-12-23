"""Week 12 checks that need no model: metrics, BM25, the inverted file index, and a full run on
invented data with a stand-in embedder. The vector database checks need chromadb:

    uv run --with chromadb==1.5.9 python tests/test_week12.py
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import search_data as sd  # noqa: E402
import vector_search as vs  # noqa: E402
from rag import BM25, HashEmbedder  # noqa: E402

HAS_CHROMA = importlib.util.find_spec("chromadb") is not None


def fake_data(name="scifact", split="test", n_queries=None, n_docs=400, seed=0):
    """Each document has a few words of its own; each query asks for some of one document's words."""
    rng = np.random.default_rng(seed)
    common = [f"common{i}" for i in range(40)]
    docs = [dict(id=f"d{i}", title=f"title{i}", text=" ".join([f"w{i}a", f"w{i}b", f"w{i}c", *rng.choice(common, 12)]))
            for i in range(n_docs)]
    queries = [dict(qid=f"q{j}", text=f"w{j}a w{j}b {rng.choice(common)}") for j in range(30)][:n_queries]
    return dict(name=name, docs=docs, queries=queries, qrels={f"q{j}": {f"d{j}"} for j in range(30)})


class FakeEncoder:
    def __init__(self, name="bge-small"):
        self.h = HashEmbedder(256)

    def docs(self, docs):
        return self.h.encode([sd.full_text(d) for d in docs]).astype(np.float32)

    def queries(self, texts):
        return self.h.encode(texts).astype(np.float32)


def test_metrics():
    assert sd.ndcg(["a", "b"], {"a"}) == 1 and sd.ndcg(["b", "a"], {"a"}) == 1 / math.log2(3)
    assert abs(sd.ndcg(["a", "x", "b"], {"a", "b"}) - (1 + 0.5) / (1 + 1 / math.log2(3))) < 1e-12
    assert sd.ndcg(["x"] * 10 + ["a"], {"a"}) == 0                       # nothing counts past rank 10
    assert sd.ndcg([f"r{i}" for i in range(10)], {f"r{i}" for i in range(15)}) == 1
    assert sd.recall(["a", "x", "b"], {"a", "b"}, 2) == 0.5 and sd.mrr(["x", "a"], {"a"}) == 0.5
    assert sd.top_k(np.array([1.0, 3.0, 3.0, 2.0]), 3).tolist() == [1, 2, 3]
    s = sd.score(["x", "a"], {"a", "z"})
    assert s["rel_ranks"] == [2] and s["n_rel"] == 2
    print("metrics ok")


def test_bm25_matches_week7():
    texts = [sd.full_text(d) for d in fake_data()["docs"]]
    old, new = BM25(texts), vs.FastBM25(texts)
    for q in ("w3a w3b common1", "common5 common5 title9", "nothing-here"):
        assert np.allclose(old.scores(q), new.scores(q))
    print("bm25 ok: same scores as Week 7's")


def clusters(n=6000, dim=64, seed=0):
    r = np.random.default_rng(seed)
    c = r.normal(size=(60, dim))
    x = c[r.integers(0, 60, n)] + 0.8 * r.normal(size=(n, dim))
    return (x / np.linalg.norm(x, axis=1, keepdims=True)).astype(np.float32)


def test_ivf():
    x = clusters()
    ivf = vs.IVF(x)
    assert sorted(np.concatenate(ivf.ids).tolist()) == list(range(len(x)))   # every vector in exactly one cell
    exact = [set(sd.top_k(x @ q, 10)) for q in x[:100]]
    got = {p: np.mean([len(e & set(ivf.search(q, 10, p)[0])) / 10 for e, q in zip(exact, x)]) for p in (1, 8, ivf.n_cells)}
    assert got[1] < got[8] <= got[ivf.n_cells] == 1.0
    assert ivf.search(x[0], 10, 1)[1] < ivf.search(x[0], 10, 8)[1] < len(x)
    print(f"ivf ok: overlap {got[1]:.2f} at 1 cell, {got[8]:.2f} at 8, 1.00 at all {ivf.n_cells}")


def test_chroma():
    x = np.random.default_rng(1).normal(size=(6000, 64)).astype(np.float32)   # no clusters: hard for a graph index
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    ids = [f"d{i}" for i in range(len(x))]
    exact = [{ids[i] for i in sd.top_k(x @ q, 10)} for q in x[:150]]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        store = vs.ChromaStore(tmp)
        store.build(ids, x, [dict(id=i, title="t " + i, text="") for i in ids], m=8, ef_construction=40, ef_search=10)
        assert store.col.count() == len(x)
        got = {}
        for ef in (10, 200):
            store.set_ef(ef)
            got[ef] = np.mean([len(e & set(store.search(q))) / 10 for e, q in zip(exact, x)])
        assert got[200] > got[10] + 0.1, f"ef_search has no effect: {got}"     # the trap: modify() alone changes nothing
        again = vs.ChromaStore(tmp)                                             # it is a database: still there when reopened
        assert again.search(x[7])[0] == "d7" and again.col.get(ids=["d7"])["metadatas"][0]["title"] == "t d7"
    print(f"chroma ok: overlap {got[10]:.2f} at ef_search 10, {got[200]:.2f} at 200; survives reopening")


def test_run():
    make = lambda s: FakeEncoder(s)  # noqa: E731
    vs.dev_gate(make, fake_data, 20)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d)
        vs.run(out, make=make, load=fake_data, ann_on="fiqa" if HAS_CHROMA else "none")
        size = (out / "fiqa.jsonl").stat().st_size
        vs.run(out, make=make, load=None, ann_on="fiqa" if HAS_CHROMA else "none")                # resumable: loads nothing
        assert (out / "fiqa.jsonl").stat().st_size == size
        s = vs.summary(out, verbose=False)
        assert len(s["rows"]) == 10 and all(r["queries"] == 30 for r in s["rows"]) and len(s["tests"]) == 4
        assert next(r for r in s["rows"] if r["system"] == "bm25")["ndcg10"] > 0.95
        if HAS_CHROMA:
            assert {r["index"] for r in s["ann"]} == {"exact", "ivf", "hnsw M=4", "hnsw M=16"}
            assert s["ann"][0]["overlap"] == 1.0
        json.dumps(s["ann"])
    print("run ok")


def test_verdicts():
    r = np.random.default_rng(0)
    q = [f"q{i}" for i in range(300)]
    base = dict(zip(q, r.random(300) * 0.5))
    up = {k: v + 0.1 + 0.05 * r.normal() for k, v in base.items()}
    tiny = {k: v + 0.01 + 0.001 * r.normal() for k, v in base.items()}
    t = vs.compare({"x": dict(bm25=base, up=up, tiny=tiny)}, [("up", "bm25", 1), ("up", "bm25", -1), ("tiny", "bm25", 1)])
    assert [x["verdict"] for x in t] == ["supported", "reversed", "not established"]    # tiny: significant but under 0.03
    print("verdicts ok")


if __name__ == "__main__":
    test_metrics()
    test_bm25_matches_week7()
    test_ivf()
    test_verdicts()
    test_chroma() if HAS_CHROMA else print("chroma SKIPPED: chromadb is not installed")
    test_run()
    print("all Week 12 checks passed" + ("" if HAS_CHROMA else " (except the vector database)"))
