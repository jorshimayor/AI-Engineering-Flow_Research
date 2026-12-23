"""Week 12: semantic search over a vector database (Dense Passage Retrieval, Karpukhin et al., 2020).

Part 1, which embedding model? Exact search, so only the vectors differ:
  bm25       word matching, no model: the baseline DPR set out to beat
  dpr        DPR's own encoders, trained on Natural Questions (768 dimensions)
  minilm     all-MiniLM-L6-v2 (384)
  bge-small  bge-small-en-v1.5 (384), Week 7's embedder: the system carried into Week 13
  bge-base   bge-base-en-v1.5 (768)

Part 2, what does approximate search cost? bge-small's vectors on the larger collection:
  exact      compare the query with every vector
  ivf        k-means cells, search only the nearest few (written out here, about 30 lines)
  hnsw       the graph index inside Chroma, the vector database

    python src/vector_search.py --run                  # GPU
    python src/vector_search.py --summary results/week12
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import search_data as sd  # noqa: E402
from rag import BGE_QUERY_PREFIX, tokenize  # noqa: E402
from stats import bootstrap_mean_ci, holm, paired_bootstrap_ci, sign_flip_test  # noqa: E402

SEARCH_VERSION = "1.0"
SYSTEMS = ["bm25", "dpr", "minilm", "bge-small", "bge-base"]
MODELS = {   # name: (document encoder, query encoder, pooling, max tokens, query prefix)
    "dpr": ("facebook/dpr-ctx_encoder-single-nq-base", "facebook/dpr-question_encoder-single-nq-base", "dpr", 256, ""),
    "minilm": ("sentence-transformers/all-MiniLM-L6-v2",) * 2 + ("mean", 256, ""),
    "bge-small": ("BAAI/bge-small-en-v1.5",) * 2 + ("cls", 512, BGE_QUERY_PREFIX),
    "bge-base": ("BAAI/bge-base-en-v1.5",) * 2 + ("cls", 512, BGE_QUERY_PREFIX),
}
MAIN = "bge-small"
DEV_FLOOR = {"bm25": 0.40, "dpr": 0.05, "minilm": 0.40, "bge-small": 0.40, "bge-base": 0.40}   # SciFact train, nDCG@10


# ------------------------------------------------------------------ BM25 with an inverted index
class FastBM25:
    """The same scores as Week 7's rag.BM25, from an inverted index, so 57,000 documents are quick."""

    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        docs = [Counter(tokenize(t)) for t in texts]
        lens = np.array([sum(d.values()) for d in docs], float)
        norm = k1 * (1 - b + b * lens / lens.mean())
        posting: dict[str, tuple[list, list]] = {}
        for i, d in enumerate(docs):
            for w, tf in d.items():
                ids, tfs = posting.setdefault(w, ([], []))
                ids.append(i); tfs.append(tf)
        self.n, self.index = len(docs), {}
        for w, (ids, tfs) in posting.items():
            ids, tf = np.array(ids), np.array(tfs, float)
            idf = math.log(1 + (self.n - len(ids) + 0.5) / (len(ids) + 0.5))
            self.index[w] = (ids, idf * tf * (k1 + 1) / (tf + norm[ids]))

    def scores(self, query: str) -> np.ndarray:
        out = np.zeros(self.n)
        for w in set(tokenize(query)):
            if w in self.index:
                ids, weight = self.index[w]
                out[ids] += weight
        return out


# ------------------------------------------------------------------ embedding models
class Encoder:
    """One embedding model, loaded with plain transformers. Vectors are normalised, except DPR's
    (it was trained with a raw dot product)."""

    def __init__(self, name: str, device: str | None = None):
        import torch
        from transformers import AutoModel, AutoTokenizer, DPRContextEncoder, DPRQuestionEncoder
        self.torch, self.name = torch, name
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        doc, query, self.pool, self.max_len, self.prefix = MODELS[name]
        dtype = torch.float16 if self.device == "cuda" else torch.float32

        def get(cls, path):
            return cls.from_pretrained(path, torch_dtype=dtype).to(self.device).eval()
        self.tok = AutoTokenizer.from_pretrained(doc)
        self.doc_model = get(DPRContextEncoder if self.pool == "dpr" else AutoModel, doc)
        self.query_model = get(DPRQuestionEncoder, query) if self.pool == "dpr" else self.doc_model

    def _encode(self, model, first: list[str], second: list[str] | None, batch_size: int) -> np.ndarray:
        order = np.argsort([-len(t) - (len(second[i]) if second else 0) for i, t in enumerate(first)])   # little padding
        out = None
        for i in range(0, len(order), batch_size):
            ix = order[i:i + batch_size]
            enc = self.tok([first[j] for j in ix], [second[j] for j in ix] if second else None, padding=True,
                           truncation=True, max_length=self.max_len, return_tensors="pt").to(self.device)
            with self.torch.no_grad():
                h = model(**enc)
                if self.pool == "dpr":
                    v = h.pooler_output
                elif self.pool == "cls":
                    v = h.last_hidden_state[:, 0]
                else:
                    m = enc["attention_mask"].unsqueeze(-1)
                    v = (h.last_hidden_state.float() * m).sum(1) / m.sum(1)
                v = v.float()
                if self.pool != "dpr":
                    v = self.torch.nn.functional.normalize(v, dim=-1)
            if out is None:
                out = np.zeros((len(first), v.shape[1]), np.float32)
            out[ix] = v.cpu().numpy()
        return out

    def docs(self, docs: list[dict], batch_size: int = 128) -> np.ndarray:
        if self.pool == "dpr":           # DPR reads the title and the passage as a pair
            return self._encode(self.doc_model, [d["title"] for d in docs], [d["text"] for d in docs], batch_size)
        return self._encode(self.doc_model, [sd.full_text(d) for d in docs], None, batch_size)

    def queries(self, texts: list[str], batch_size: int = 128) -> np.ndarray:
        return self._encode(self.query_model, [self.prefix + t for t in texts], None, batch_size)


def rank(data: dict, system: str, encoder=None, depth: int = sd.TOP) -> tuple[list[list[str]], dict, tuple]:
    """Exact ranking of every query. Returns (doc ids per query, timings, (doc vectors, query vectors))."""
    ids = np.array([d["id"] for d in data["docs"]])
    qs = [q["text"] for q in data["queries"]]
    t0 = time.time()
    if system == "bm25":
        index, dv, qv = FastBM25([sd.full_text(d) for d in data["docs"]]), None, None
        t1 = time.time()
        order = [sd.top_k(index.scores(q), depth) for q in qs]
        dim = 0
    else:
        dv = encoder.docs(data["docs"])
        t1 = time.time()
        qv = encoder.queries(qs)
        order = [sd.top_k(dv @ q, depth) for q in qv]
        dim = dv.shape[1]
    meta = dict(index_s=t1 - t0, search_s=time.time() - t1, dim=dim, n_docs=len(ids), n_queries=len(qs),
                vector_mb=len(ids) * dim * 4 / 1e6)
    return [ids[o].tolist() for o in order], meta, (dv, qv)


# ------------------------------------------------------------------ approximate search
class IVF:
    """Inverted file index: k-means splits the vectors into cells; a query looks only in the
    `nprobe` cells whose centres are nearest."""

    def __init__(self, x: np.ndarray, n_cells: int | None = None, iters: int = 15, seed: int = 0):
        rng = np.random.default_rng(seed)
        n_cells = n_cells or int(np.sqrt(len(x)))
        c = x[rng.choice(len(x), n_cells, replace=False)].copy()
        for _ in range(iters):
            cell = np.argmax(x @ c.T, axis=1)
            for j in range(n_cells):
                mine = x[cell == j]
                c[j] = mine.sum(0) if len(mine) else x[rng.integers(len(x))]     # restart an empty cell
            c /= np.linalg.norm(c, axis=1, keepdims=True)
        cell = np.argmax(x @ c.T, axis=1)
        self.c, self.n_cells = c, n_cells
        self.ids = [np.flatnonzero(cell == j) for j in range(n_cells)]
        self.vecs = [x[i] for i in self.ids]

    def search(self, q: np.ndarray, k: int, nprobe: int) -> tuple[np.ndarray, int]:
        """(ids, vectors compared)"""
        cells = sd.top_k(self.c @ q, nprobe)
        ids = np.concatenate([self.ids[j] for j in cells])
        s = np.concatenate([self.vecs[j] @ q for j in cells])
        return ids[sd.top_k(s, k)], len(ids)


class ChromaStore:
    """A Chroma collection on disk with its HNSW settings exposed."""

    def __init__(self, path: str | Path, name: str = "docs"):
        self.path, self.name = str(path), name
        self._open()

    def _open(self):
        import chromadb
        from chromadb.api.shared_system_client import SharedSystemClient
        SharedSystemClient.clear_system_cache()           # otherwise an index already in memory is reused
        self.client = chromadb.PersistentClient(self.path)
        names = [c.name for c in self.client.list_collections()]
        self.col = self.client.get_collection(self.name, embedding_function=None) if self.name in names else None

    def build(self, ids: list[str], vecs: np.ndarray, docs: list[dict] | None = None, m: int = 16,
              ef_construction: int = 100, ef_search: int = 100) -> float:
        t0 = time.time()
        self.col = self.client.create_collection(self.name, embedding_function=None, configuration={"hnsw": {
            "space": "ip", "max_neighbors": m, "ef_construction": ef_construction, "ef_search": ef_search}})
        step = self.client.get_max_batch_size()
        for i in range(0, len(ids), step):
            extra = {} if docs is None else dict(documents=[d["text"] or " " for d in docs[i:i + step]],
                                                 metadatas=[{"title": d["title"]} for d in docs[i:i + step]])
            self.col.add(ids=list(ids[i:i + step]), embeddings=vecs[i:i + step], **extra)
        return time.time() - t0

    def set_ef(self, ef: int) -> None:
        """Chroma 1.5.9 records a new ef_search at once but searches with the old one until the database is reopened."""
        self.col.modify(configuration={"hnsw": {"ef_search": ef}})
        self._open()

    def search(self, q: np.ndarray, k: int = 10) -> list[str]:
        return self.col.query(query_embeddings=[q], n_results=k, include=[])["ids"][0]


NPROBE = [1, 2, 4, 8, 16, 32, 64]
EF = [10, 20, 50, 100, 200]
HNSW_M = [4, 16]


def ann_sweep(data: dict, dv: np.ndarray, qv: np.ndarray, k: int = 10, n_latency: int = 200) -> list[dict]:
    """Every index setting: overlap with the exact top 10, nDCG@10, and one-query-at-a-time latency."""
    ids = np.array([d["id"] for d in data["docs"]])
    rel = [data["qrels"][q["qid"]] for q in data["queries"]]
    exact = [ids[sd.top_k(dv @ q, k)].tolist() for q in qv]
    rows = []

    def measure(index, setting, fn, **extra):
        for q in qv[:5]:
            fn(q)                                         # warm up
        t0 = time.time()
        got = [fn(q) for q in qv[:n_latency]]
        ms = (time.time() - t0) * 1000 / len(got)
        got += [fn(q) for q in qv[n_latency:]]
        rows.append(dict(dataset=data["name"], index=index, setting=setting,
                         overlap=float(np.mean([len(set(e) & set(g)) / len(e) for e, g in zip(exact, got)])),
                         ndcg10=float(np.mean([sd.ndcg(g, r) for g, r in zip(got, rel)])), ms_per_query=ms, **extra))
    measure("exact", 0, lambda q: ids[sd.top_k(dv @ q, k)].tolist(), compared=len(ids), build_s=0.0)
    t0 = time.time()
    ivf = IVF(dv)
    built = time.time() - t0
    for p in [p for p in NPROBE if p <= ivf.n_cells]:
        measure("ivf", p, lambda q: ids[ivf.search(q, k, p)[0]].tolist(), build_s=built, n_cells=ivf.n_cells,
                compared=float(np.mean([ivf.search(q, k, p)[1] for q in qv])))
    for m in HNSW_M:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = ChromaStore(tmp)
            built = store.build(ids.tolist(), dv, m=m)
            for ef in EF:
                store.set_ef(ef)
                measure(f"hnsw M={m}", ef, lambda q: store.search(q, k), build_s=built)
    return rows


# ------------------------------------------------------------------ runner
def read(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.open()] if path.exists() else []


def append(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))


def dev_gate(make=Encoder, load=sd.load, n: int = 50) -> dict[str, float]:
    """50 SciFact training queries: is every model loaded and pooled correctly? Raises if one is far off."""
    data = load("scifact", "train", n)
    out = {}
    for s in SYSTEMS:
        runs, _, _ = rank(data, s, None if s == "bm25" else make(s))
        out[s] = float(np.mean([sd.ndcg(r, data["qrels"][q["qid"]]) for r, q in zip(runs, data["queries"])]))
        print(f"dev {s:10} nDCG@10 {out[s]:.3f} (floor {DEV_FLOOR[s]})", flush=True)
    bad = [s for s in SYSTEMS if out[s] < DEV_FLOOR[s]]
    if bad:
        raise RuntimeError(f"Below the dev floor, so something is wired wrongly: {bad}. The test run has not started.")
    return out


def run(out: Path, datasets=tuple(sd.DATASETS), systems=tuple(SYSTEMS), make=Encoder, load=sd.load,
        ann_on: str = "fiqa") -> None:
    """Resumable: a (dataset, system) pair is saved only once it is complete."""
    out = Path(out)
    for name in datasets:
        data = None
        done = {r["system"] for r in read(out / "meta.jsonl") if r["dataset"] == name}
        need_ann = name == ann_on and MAIN in systems and not (out / "ann.jsonl").exists()
        for s in systems:
            if s in done and not (s == MAIN and need_ann):
                print(f"{name}, {s}: done already"); continue
            data = data or load(name)
            runs, meta, (dv, qv) = rank(data, s, None if s == "bm25" else make(s))
            if s not in done:
                append(out / f"{name}.jsonl", [dict(dataset=name, system=s, qid=q["qid"], **sd.score(r, data["qrels"][q["qid"]]))
                                               for q, r in zip(data["queries"], runs)])
                append(out / "meta.jsonl", [dict(dataset=name, system=s, version=SEARCH_VERSION, **meta)])
            print(f"{name}, {s}: indexed in {meta['index_s']:.0f}s, searched in {meta['search_s']:.0f}s", flush=True)
            if s == MAIN and need_ann:
                append(out / "ann.jsonl", ann_sweep(data, dv, qv))
                print(f"{name}: approximate search sweep done", flush=True)


# ------------------------------------------------------------------ analysis
MIN_EFFECT = 0.03
COMPARISONS = [("bge-small", "bm25", +1), ("dpr", "bm25", -1)]     # H1, H2, with the direction claimed


def by_query(paths, metric: str = "ndcg10") -> dict:
    """{dataset: {system: {qid: value}}}; a system saved twice (an interrupted run) keeps its last rows."""
    out: dict = {}
    for p in paths:
        for r in read(Path(p)):
            out.setdefault(r["dataset"], {}).setdefault(r["system"], {})[r["qid"]] = r[metric]
    return out


def compare(scores: dict, comparisons, min_effect: float = MIN_EFFECT) -> list[dict]:
    """Paired tests on nDCG@10 per query, Holm across all of them (rule fixed in the notes)."""
    tests = []
    for ds, sys_ in scores.items():
        for a, b, sign in comparisons:
            if a in sys_ and b in sys_:
                qids = sorted(set(sys_[a]) & set(sys_[b]))
                x, y = (np.array([sys_[s][q] for q in qids]) for s in (a, b))
                diff, lo, hi = paired_bootstrap_ci(x, y)
                tests.append(dict(dataset=ds, comparison=f"{a} - {b}", claimed="higher" if sign > 0 else "lower", n=len(qids),
                                  diff=diff, lo=lo, hi=hi, wins=int((x > y).sum()), losses=int((x < y).sum()),
                                  p=sign_flip_test(x, y), sign=sign))
    for t, p in zip(tests, holm([t["p"] for t in tests])):
        s = t.pop("sign")
        t["p_holm"] = p
        t["verdict"] = ("supported" if p < 0.05 and s * t["diff"] >= min_effect else
                        "reversed" if p < 0.05 and s * t["diff"] < 0 else "not established")
    return tests


def table(paths, systems) -> list[dict]:
    metrics = {m: by_query(paths, m) for m in ("ndcg10", "recall10", "recall100", "mrr10")}
    rows = []
    for ds in metrics["ndcg10"]:
        for s in systems:
            if s in metrics["ndcg10"][ds]:
                v = {m: np.array(list(metrics[m][ds][s].values())) for m in metrics}
                _, lo, hi = bootstrap_mean_ci(v["ndcg10"])
                rows.append(dict(dataset=ds, system=s, queries=len(v["ndcg10"]), ndcg10=v["ndcg10"].mean(), lo=lo, hi=hi,
                                 recall10=v["recall10"].mean(), recall100=v["recall100"].mean(), mrr10=v["mrr10"].mean()))
    return rows


def summary(folder: Path, verbose: bool = True) -> dict:
    folder = Path(folder)
    paths = [folder / f"{d}.jsonl" for d in sd.DATASETS if (folder / f"{d}.jsonl").exists()]
    out = dict(rows=table(paths, SYSTEMS), tests=compare(by_query(paths), COMPARISONS),
               meta=read(folder / "meta.jsonl"), ann=read(folder / "ann.jsonl"))
    if verbose:
        show_tables(out)
    return out


def show_tables(out: dict) -> None:
    import pandas as pd
    with pd.option_context("display.width", 200, "display.max_columns", 30, "display.precision", 3):
        for rows in out.values():
            if rows:
                print(pd.DataFrame(rows).to_string(index=False), "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--out", default="results/week12")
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
