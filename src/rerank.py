"""Week 13: hybrid search and reranking on top of Week 12's search (ColBERT, Khattab and Zaharia, 2020).

First stage, over the whole collection:
  bm25     word matching
  dense    bge-small: Week 12's system, the "before"
  hybrid   reciprocal rank fusion of the two top 100s (k = 60, as in Week 7, not tuned)

Second stage, which reorders the first stage's best `depth` documents:
  ce       cross-encoder: query and document go through the network together
  colbert  late interaction: each is encoded alone, one vector per token; the score adds up, over
           the query's tokens, the best match among the document's tokens (MaxSim)

Every document in any first-stage top 50 is scored once by both rerankers and saved, so each
combination and depth is worked out afterwards from the same scores.

    python src/rerank.py --run                         # GPU
    python src/rerank.py --summary results/week13
"""
from __future__ import annotations

import argparse
import string
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import search_data as sd  # noqa: E402
import vector_search as vs  # noqa: E402
from stats import bootstrap_mean_ci  # noqa: E402

RERANK_VERSION = "1.0"
FIRST, RERANKERS = ["bm25", "dense", "hybrid"], ["ce", "colbert"]
DEPTH, DEPTHS = 50, [10, 20, 50]
RRF_K = 60
CE_MODEL, COLBERT_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2", "colbert-ir/colbertv2.0"
SYSTEMS = FIRST + [f"{f}+{r}" for f in FIRST for r in RERANKERS]
COMPARISONS = [("hybrid", "dense", +1), ("hybrid+ce", "dense", +1)]       # H1, H2
DEV_FLOOR = 0.40


def rrf(rankings: list[list[str]], k: int = RRF_K, depth: int = sd.TOP) -> list[str]:
    """Reciprocal rank fusion: a document earns 1 / (k + rank) from every list it appears in."""
    points: dict[str, float] = {}
    for ranking in rankings:
        for r, d in enumerate(ranking, 1):
            points[d] = points.get(d, 0.0) + 1 / (k + r)
    return sorted(points, key=lambda d: -points[d])[:depth]


# ------------------------------------------------------------------ rerankers
class CrossEncoder:
    name = "ce"

    def __init__(self, device: str | None = None):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(CE_MODEL)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            CE_MODEL, torch_dtype=torch.float16 if self.device == "cuda" else torch.float32).to(self.device).eval()

    def prepare(self, docs: list[dict]) -> dict:
        self.text = {d["id"]: sd.full_text(d) for d in docs}
        return dict(prepare_s=0.0, stored_mb=0.0)

    def score(self, query: str, ids: list[str], batch_size: int = 64) -> np.ndarray:
        out = []
        for i in range(0, len(ids), batch_size):
            texts = [self.text[d] for d in ids[i:i + batch_size]]
            enc = self.tok([query] * len(texts), texts, padding=True, truncation="only_second", max_length=512,
                           return_tensors="pt").to(self.device)
            with self.torch.no_grad():
                out.append(self.model(**enc).logits[:, 0].float().cpu().numpy())
        return np.concatenate(out)


def maxsim(q: np.ndarray, d: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """ColBERT's score. q: (query tokens, dim); d: (docs, doc tokens, dim); mask: real document tokens.
    Written with operators numpy and torch share, so the tests check the function the GPU runs."""
    sim = d @ q.T                                        # (docs, doc tokens, query tokens)
    sim = sim + (~mask)[:, :, None] * -1e4               # padding never wins
    best = sim.max(1)
    return getattr(best, "values", best).sum(1)


class ColBERT:
    """ColBERTv2's encoder: BERT, then a 768 to 128 projection, one normalised vector per token.
    Queries are padded to 32 tokens with [MASK] (the paper's query augmentation); punctuation is
    dropped from documents. Documents are encoded once, before any query arrives."""
    name = "colbert"
    Q_LEN, D_LEN, Q_MARK, D_MARK = 32, 300, "[unused0]", "[unused1]"

    def __init__(self, device: str | None = None):
        import torch
        from huggingface_hub import hf_hub_download
        from safetensors.torch import load_file
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.tok = AutoTokenizer.from_pretrained(COLBERT_MODEL)
        self.bert = AutoModel.from_pretrained(COLBERT_MODEL, add_pooling_layer=False, torch_dtype=self.dtype).to(self.device).eval()
        weights = load_file(hf_hub_download(COLBERT_MODEL, "model.safetensors"))
        self.linear = weights["linear.weight"].to(self.device, self.dtype)
        self.skip = torch.tensor([self.tok.convert_tokens_to_ids(c) for c in string.punctuation], device=self.device)

    def _encode(self, texts: list[str], marker: str, max_len: int, query: bool):
        # ". " holds the place of the marker token, which goes straight after [CLS]
        enc = self.tok([". " + t for t in texts], padding="max_length" if query else True, truncation=True,
                       max_length=max_len, return_tensors="pt").to(self.device)
        ids, att = enc["input_ids"], enc["attention_mask"]
        ids[:, 1] = self.tok.convert_tokens_to_ids(marker)
        if query:
            ids[ids == self.tok.pad_token_id] = self.tok.mask_token_id
        with self.torch.no_grad():
            h = self.bert(input_ids=ids, attention_mask=att).last_hidden_state @ self.linear.T
        keep = att.bool() & ~self.torch.isin(ids, self.skip)
        return self.torch.nn.functional.normalize(h.float(), dim=-1).to(self.dtype), keep

    def prepare(self, docs: list[dict], batch_size: int = 64) -> dict:
        t0, self.vecs = time.time(), {}
        docs = sorted(docs, key=lambda d: len(sd.full_text(d)))
        for i in range(0, len(docs), batch_size):
            batch = docs[i:i + batch_size]
            v, keep = self._encode([sd.full_text(d) for d in batch], self.D_MARK, self.D_LEN, query=False)
            for d, x, k in zip(batch, v, keep):
                self.vecs[d["id"]] = x[k].cpu()
        n = sum(len(v) for v in self.vecs.values())
        return dict(prepare_s=time.time() - t0, stored_mb=n * 128 * 2 / 1e6, tokens_per_doc=n / max(1, len(self.vecs)))

    def score(self, query: str, ids: list[str]) -> np.ndarray:
        q, _ = self._encode([query], self.Q_MARK, self.Q_LEN, query=True)
        pad = self.torch.nn.utils.rnn.pad_sequence
        d = pad([self.vecs[i] for i in ids], batch_first=True).to(self.device)
        mask = pad([self.torch.ones(len(self.vecs[i]), dtype=self.torch.bool) for i in ids], batch_first=True).to(self.device)
        return maxsim(q[0].float(), d.float(), mask).cpu().numpy()


# ------------------------------------------------------------------ runner
def first_stage(data: dict, encoder) -> dict[str, list[list[str]]]:
    bm25, _, _ = vs.rank(data, "bm25")
    dense, _, _ = vs.rank(data, vs.MAIN, encoder)
    return dict(bm25=bm25, dense=dense, hybrid=[rrf([b, d]) for b, d in zip(bm25, dense)])


def score_pool(data: dict, make_encoder, make_rerankers, n_latency: int = 20) -> tuple[list[dict], list[dict]]:
    """One record per query (first-stage top 50s and both rerankers' scores), and one timing row per reranker."""
    first = first_stage(data, make_encoder(vs.MAIN))
    recs = []
    for i, q in enumerate(data["queries"]):
        tops = {f: first[f][i][:DEPTH] for f in FIRST}
        recs.append(dict(dataset=data["name"], qid=q["qid"], query=q["text"], rel=sorted(data["qrels"][q["qid"]]), first=tops))
    pools = [sorted(set().union(*r["first"].values())) for r in recs]
    needed = set().union(*pools)
    docs = [d for d in data["docs"] if d["id"] in needed]
    meta = []
    for make in make_rerankers:
        rr = make()
        info = rr.prepare(docs)
        for r in recs[:3]:
            rr.score(r["query"], r["first"]["hybrid"])                         # warm up
        t0 = time.time()
        for r in recs[:n_latency]:
            rr.score(r["query"], r["first"]["hybrid"])
        ms = (time.time() - t0) * 1000 / min(n_latency, len(recs))
        t0 = time.time()
        for r, pool in zip(recs, pools):
            r[rr.name] = {d: round(float(s), 4) for d, s in zip(pool, rr.score(r["query"], pool))}
        meta.append(dict(dataset=data["name"], reranker=rr.name, docs=len(docs), pool_per_query=float(np.mean([len(p) for p in pools])),
                         ms_per_query_50=ms, scoring_s=time.time() - t0, version=RERANK_VERSION, **info))
        print(f"{data['name']}, {rr.name}: {len(docs)} documents prepared in {info['prepare_s']:.0f}s, "
              f"{ms:.0f} ms to rerank 50", flush=True)
        del rr
    return recs, meta


def ranking(rec: dict, system: str, depth: int = DEPTH) -> list[str]:
    """What `system` returns for this query. Documents below `depth` keep their first-stage order."""
    f, _, r = system.partition("+")
    base = rec["first"][f]
    if not r:
        return base
    head = base[:depth]
    if r == "perfect":                                   # the best any reranker could do with this first stage
        return sorted(head, key=lambda d: d not in rec["rel"]) + base[depth:]
    return sorted(head, key=lambda d: -rec[r][d]) + base[depth:]


def dev_gate(make_encoder=vs.Encoder, make_rerankers=(CrossEncoder, ColBERT), load=sd.load, n: int = 50) -> dict:
    """50 SciFact training queries: catches a reranker that is wired wrongly before the test run."""
    recs, _ = score_pool(load("scifact", "train", n), make_encoder, make_rerankers, n_latency=3)
    out = {s: float(np.mean([sd.ndcg(ranking(r, s), set(r["rel"])) for r in recs])) for s in SYSTEMS}
    print("dev nDCG@10:", {k: round(v, 3) for k, v in out.items()}, flush=True)
    bad = [s for s, v in out.items() if v < DEV_FLOOR]
    if bad:
        raise RuntimeError(f"Below the dev floor of {DEV_FLOOR}: {bad}. The test run has not started.")
    return out


def run(out: Path, datasets=tuple(sd.DATASETS), make_encoder=vs.Encoder, make_rerankers=(CrossEncoder, ColBERT),
        load=sd.load) -> None:
    """Resumable by dataset: a dataset is saved only once it is complete."""
    out = Path(out)
    for name in datasets:
        if any(r["dataset"] == name for r in vs.read(out / "meta.jsonl")):
            print(f"{name}: done already"); continue
        recs, meta = score_pool(load(name), make_encoder, make_rerankers)
        path = out / f"{name}.jsonl"
        path.unlink(missing_ok=True)                     # left by a run that stopped before its meta row
        vs.append(path, recs)
        vs.append(out / "meta.jsonl", meta)


# ------------------------------------------------------------------ analysis
def scores(recs: list[dict], system: str, depth: int = DEPTH, metric=sd.ndcg) -> dict[str, float]:
    return {r["qid"]: metric(ranking(r, system, depth), set(r["rel"])) for r in recs}


def summary(folder: Path, verbose: bool = True) -> dict:
    by = {d: vs.read(Path(folder) / f"{d}.jsonl") for d in sd.DATASETS}
    by = {d: recs for d, recs in by.items() if recs}
    rows, depths, moved = [], [], []
    for ds, recs in by.items():
        for s in SYSTEMS + ["hybrid+perfect"]:
            v = np.array(list(scores(recs, s).values()))
            _, lo, hi = bootstrap_mean_ci(v)
            rows.append(dict(dataset=ds, system=s, queries=len(v), ndcg10=v.mean(), lo=lo, hi=hi,
                             recall10=np.mean(list(scores(recs, s, metric=lambda r, g: sd.recall(r, g, 10)).values())),
                             recall50=np.mean(list(scores(recs, s, metric=lambda r, g: sd.recall(r, g, 50)).values())),
                             mrr10=np.mean(list(scores(recs, s, metric=sd.mrr).values()))))
            if "+" in s:
                depths += [dict(dataset=ds, system=s, depth=k, ndcg10=np.mean(list(scores(recs, s, k).values()))) for k in DEPTHS]
        for r in recs:       # for reading: how far the main system moved each query
            a, b = (sd.ndcg(ranking(r, s), set(r["rel"])) for s in ("dense", "hybrid+ce"))
            moved.append(dict(dataset=ds, qid=r["qid"], query=r["query"], dense=a, hybrid_ce=b, change=b - a))
    tests = vs.compare({ds: {s: scores(recs, s) for s in SYSTEMS} for ds, recs in by.items()}, COMPARISONS)
    out = dict(rows=rows, tests=tests, depths=depths, meta=vs.read(Path(folder) / "meta.jsonl"))
    if verbose:
        vs.show_tables(out)
    return out | dict(moved=moved)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--out", default="results/week13")
    ap.add_argument("--summary")
    a = ap.parse_args()
    if a.run:
        dev_gate()
        run(Path(a.out))
    elif a.summary:
        summary(Path(a.summary))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
