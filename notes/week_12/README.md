# Week 12: Embeddings and Vector Search

**Reading:** [Dense Passage Retrieval for Open-Domain Question Answering](https://arxiv.org/abs/2004.04906) (Karpukhin et al., 2020)
**Lab:** set up a vector database and build basic semantic search over a small corpus.
**Code:** [`src/vector_search.py`](../../src/vector_search.py) (BM25, embedding models, IVF, Chroma, runner, analysis) · [`src/search_data.py`](../../src/search_data.py) (data and metrics, shared with Week 13) · [`tests/test_week12.py`](../../tests/test_week12.py)
**Notebook:** [`week12_vector_search_colab.ipynb`](../../jupyter/week12_vector_search_colab.ipynb) · [open in Colab](https://colab.research.google.com/github/jorshimayor/AI-Engineering-Flow_Research/blob/main/jupyter/week12_vector_search_colab.ipynb) (T4; run time not yet measured, resumable)

**Status:** plan and predictions committed before the run. Results pending.

## The reading in brief

| | DPR (Karpukhin et al., 2020) |
|---|---|
| Problem | Question answering over a large collection starts by finding a few useful passages. Word matching (TF-IDF, BM25) was the standard way, and it misses passages that say the same thing in other words |
| Idea | Two BERT encoders, one for questions and one for passages, trained so that a question's vector lands near the vector of the passage that answers it. Search is then a nearest-neighbour lookup among vectors computed in advance |
| Result | 9 to 19 points better than a strong BM25 system in top-20 retrieval accuracy, across several question answering datasets |
| The later catch | BEIR (Thakur et al., 2021, Week 14's reading) tested retrievers on data they were not trained for. BM25 held up well there, and dense retrievers often fell behind it |
| For this lab | Does DPR's win over BM25 carry over to other kinds of text, and does a newer general-purpose embedder change the answer? |

## The data

Week 7's collection had 60 invented pages, and BM25, dense and hybrid search all came within 2 points of each other. This week uses two public test collections with human relevance judgements:

| | Documents | Test queries | What a query looks like |
|---|---|---|---|
| **SciFact** | 5,183 scientific abstracts | 300 | a claim to check, in technical wording close to the abstracts' own |
| **FiQA** | about 57,600 finance forum posts | 648 | a question in everyday words, answered in different ones |

Both are downloaded at a pinned revision when the notebook runs. No text from them is stored here.

## Part 1: which embedding model?

Search is exact here, so only the vectors differ.

| System | Vector size | Notes |
|---|---|---|
| `bm25` | none | Week 7's BM25 (same scores, faster code). No stemming, so expect it slightly below published figures |
| `dpr` | 768 | DPR's released encoders, trained on Natural Questions |
| `minilm` | 384 | all-MiniLM-L6-v2 |
| `bge-small` | 384 | Week 7's embedder, and **the system Week 13 builds on** |
| `bge-base` | 768 | the same family, about three times the parameters |

The main measure is nDCG@10: how many relevant documents reach the top 10, with more credit nearer the top. Recall@10, recall@100 and MRR@10 are reported beside it.

## Part 2: what does approximate search cost?

A vector database avoids comparing the query with every vector. On FiQA, with `bge-small`:

| Index | How it saves work | Setting swept |
|---|---|---|
| `exact` | it doesn't | none |
| `ivf` | groups vectors into cells by k-means and searches the nearest few; written out in about 30 lines | cells searched: 1 to 64 |
| `hnsw` | walks a graph linking each vector to its neighbours; this is the index inside [Chroma](https://docs.trychroma.com/), the vector database | `ef_search` 10 to 200, with 4 or 16 links per vector |

Each setting is measured on overlap with the exact top 10, nDCG@10, and time per query (one at a time, CPU, leaving out the time to embed the query).

**A trap found while testing.** In Chroma 1.5.9, changing `ef_search` on an existing collection updates the reported setting, but searches keep using the old value until the database is reopened. On random vectors, overlap stayed at 0.655 after moving from 10 to 200, then rose to 0.942 on reopening. The sweep reopens the database at every step, and a test checks that the setting takes effect.

## Plan (fixed before the run)

**Dev gate:** 50 SciFact *training* queries first. Any system below its floor (nDCG@10 of 0.40; 0.05 for `dpr`) stops the notebook, since that points to a model loaded or pooled wrongly.

**Hypotheses** (each on both datasets; Holm across the 4 tests):

| | Claim | Test | Supported if |
|---|---|---|---|
| **H1** | A modern general embedder beats word matching: `bge-small` − `bm25` | Paired sign-flip test on nDCG@10 per query; 95% bootstrap CI over queries | Holm p < 0.05 and at least +0.03 |
| **H2** | DPR's win doesn't transfer: `dpr` − `bm25` is negative | Same | Holm p < 0.05 and at most −0.03 |

A significant difference in the other direction is *reversed*; anything else is *not established*.

**Power:** if per-query differences have a standard deviation of 0.3 (my assumption), 80% power needs a gap of about 0.05 on SciFact and 0.03 on FiQA.

**Exploratory:** model size against quality (`bge-base` − `bge-small`), indexing time and storage per model, and the overlap and speed curves in Part 2.

**Predictions** (nDCG@10). These aren't blind: before writing them I had seen published scores for BM25 (0.665 and 0.236), `minilm` (0.645 and 0.369), `bge-small` (0.713 and 0.403) and `bge-base` (0.740 and 0.406), so for those four they mostly predict whether my code reproduces them. For `dpr` I had a figure from memory, not checked against the source: about 0.32 and 0.11, for a version trained on several datasets. The one used here was trained on one, so I predict lower.

| | `bm25` | `dpr` | `minilm` | `bge-small` | `bge-base` | H1 | H2 |
|---|---|---|---|---|---|---|---|
| SciFact | 0.64 | 0.25 | 0.64 | 0.71 | 0.74 | supported | supported |
| FiQA | 0.21 | 0.10 | 0.36 | 0.40 | 0.40 | supported | supported |

- `hnsw` with 16 links reaches 95% overlap with exact search by `ef_search` 50; with 4 links it needs 200.
- `ivf` needs 16 of its roughly 240 cells to reach 90% overlap.
- nDCG@10 falls much less than overlap does: at 90% overlap it is within 0.01 of exact search.
- At 57,600 vectors exact search takes under 20 ms, so the approximate index isn't needed for speed yet.

**Threats:**
- `bge` and `minilm` were trained on large public mixtures. I can't rule out overlap with these datasets, which would flatter them against BM25 and DPR.
- BEIR's judgements are incomplete. A good document nobody judged counts as a miss, and that may hit some systems harder than others.
- Timings come from one Colab CPU, and Chroma's include its database layer, so `hnsw` against `ivf` compares two systems as built, not two algorithms.
- 256 tokens for `dpr` and `minilm`, 512 for `bge`: longer documents are cut.

## Files

| File | What |
|---|---|
| [`src/vector_search.py`](../../src/vector_search.py) | Part 1 and Part 2, the dev gate, runner and analysis (`--summary`) |
| [`src/search_data.py`](../../src/search_data.py) | Pinned downloads, nDCG, recall and MRR |
| [`tests/test_week12.py`](../../tests/test_week12.py) | Checks with no model: metrics by hand, BM25 against Week 7's, IVF, Chroma, a full run on invented data |
| [`resources.md`](resources.md) | Reading list |
