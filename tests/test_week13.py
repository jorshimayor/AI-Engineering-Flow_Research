"""Week 13 checks that need no model: rank fusion, MaxSim, reranking depth, and a full run on
invented data with stand-in rerankers.

    uv run python tests/test_week13.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rerank as rr  # noqa: E402
import search_data as sd  # noqa: E402
from test_week12 import FakeEncoder, fake_data  # noqa: E402


def test_rrf():
    assert rr.rrf([["a", "b", "c"], ["b", "c", "d"]]) == ["b", "c", "a", "d"]     # in both lists beats first in one
    assert rr.rrf([["a", "b"], ["a", "b"]]) == ["a", "b"] and len(rr.rrf([["a", "b"], ["c"]], depth=2)) == 2
    print("fusion ok")


def test_maxsim():
    import torch
    r = np.random.default_rng(0)
    q, d = r.normal(size=(4, 8)), r.normal(size=(3, 6, 8))
    mask = np.array([[1] * 6, [1] * 4 + [0] * 2, [1] * 2 + [0] * 4], bool)
    by_hand = [sum(max(float(d[i, t] @ v) for t in range(6) if mask[i, t]) for v in q) for i in range(3)]
    assert np.allclose(rr.maxsim(q, d, mask), by_hand)
    assert np.allclose(rr.maxsim(*map(torch.from_numpy, (q, d, mask))).numpy(), by_hand)
    print("maxsim ok: numpy, torch and by hand agree")


def test_ranking():
    rec = dict(rel=["c"], first=dict(hybrid=["a", "b", "c", "d"]), ce=dict(a=0.1, b=0.5, c=0.9, d=2.0))
    assert rr.ranking(rec, "hybrid") == ["a", "b", "c", "d"]
    assert rr.ranking(rec, "hybrid+ce") == ["d", "c", "b", "a"]
    assert rr.ranking(rec, "hybrid+ce", 3) == ["c", "b", "a", "d"]               # d is below the depth, so it stays last
    assert rr.ranking(rec, "hybrid+perfect") == ["c", "a", "b", "d"]
    print("ranking ok")


class Overlap:
    """Stand-in cross-encoder: counts the query's words in the document."""
    name, sign = "ce", 1

    def prepare(self, docs):
        self.words = {d["id"]: set(sd.full_text(d).split()) for d in docs}
        return dict(prepare_s=0.0, stored_mb=0.0)

    def score(self, query, ids):
        return np.array([self.sign * len(set(query.split()) & self.words[i]) for i in ids], float)


class Backwards(Overlap):
    """A reranker wired the wrong way round: the dev gate must stop it."""
    name, sign = "colbert", -1


class Second(Overlap):
    name = "colbert"


def test_run():
    try:
        rr.dev_gate(FakeEncoder, (Overlap, Backwards), fake_data, 20)
        raise AssertionError("the gate let a broken reranker through")
    except RuntimeError as e:
        assert "colbert" in str(e)
    rr.dev_gate(FakeEncoder, (Overlap, Second), fake_data, 20)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d)
        rr.run(out, make_encoder=FakeEncoder, make_rerankers=(Overlap, Second), load=fake_data)
        rr.run(out, make_encoder=None, make_rerankers=None, load=None)             # resumable: loads nothing
        s = rr.summary(out, verbose=False)
        assert len(s["rows"]) == 2 * 10 and len(s["tests"]) == 4 and len(s["meta"]) == 4 and len(s["moved"]) == 60
        by = {(r["dataset"], r["system"]): r for r in s["rows"]}
        assert by["fiqa", "hybrid+perfect"]["ndcg10"] >= max(by["fiqa", f"hybrid{x}"]["ndcg10"] for x in ("", "+ce", "+colbert"))
        assert all(by["fiqa", "hybrid"]["recall50"] == by["fiqa", f"hybrid+{r}"]["recall50"] for r in rr.RERANKERS)
    print("run ok: the gate stops a broken reranker; reranking reorders, never adds")


if __name__ == "__main__":
    test_rrf()
    test_maxsim()
    test_ranking()
    test_run()
    print("all Week 13 checks passed")
