# Week 13: Hybrid Search and Reranking

**Reading:** [ColBERT: Efficient and Effective Passage Search via Contextualized Late Interaction over BERT](https://arxiv.org/abs/2004.12832) (Khattab and Zaharia, 2020)
**Lab:** add reranking or hybrid search to Week 12's system and compare before and after.
**Code:** [`src/rerank.py`](../../src/rerank.py) (fusion, cross-encoder, ColBERT, runner, analysis) · [`src/search_data.py`](../../src/search_data.py) · [`tests/test_week13.py`](../../tests/test_week13.py)
**Notebook:** [`week13_rerank_colab.ipynb`](../../jupyter/week13_rerank_colab.ipynb) · [open in Colab](https://colab.research.google.com/github/jorshimayor/AI-Engineering-Flow_Research/blob/main/jupyter/week13_rerank_colab.ipynb) (T4; run time not yet measured, resumable by dataset; doesn't need Week 12's files)

**Status:** plan and predictions committed before the run. Results pending.

## The reading in brief

| | ColBERT (Khattab and Zaharia, 2020) |
|---|---|
| Problem | The most accurate BERT rankers read the query and the document together, so every pair needs its own pass through the network while the user waits. Single-vector search is quick, but squeezes a whole document into one vector |
| Idea | **Late interaction.** Encode query and document separately, keeping one vector per token. For each query token, take its best match among the document's tokens, then add those up (MaxSim). Document vectors are computed in advance, so only the query is encoded at search time |
| Result | Quality competitive with BERT rankers that read the pair together, two orders of magnitude faster and with four orders of magnitude less computation per query |
| The cost | Storage: a vector for every token of every document |
| For this lab | Where late interaction sits between Week 12's single vectors and a full cross-encoder, on quality, speed and storage |

## Before and after

**Before:** Week 12's system, exact search over `bge-small` vectors (`dense`). Same two collections: SciFact (300 queries) and FiQA (648).

| Stage | System | What it does |
|---|---|---|
| First | `bm25` | word matching |
| First | `dense` | Week 12's system |
| First | `hybrid` | reciprocal rank fusion of the two: a document earns 1 / (60 + rank) from each list. 60 is the usual constant and Week 7's; it isn't tuned |
| Second | `+ce` | a cross-encoder (ms-marco-MiniLM-L6-v2) rereads the top 50, each with the query |
| Second | `+colbert` | ColBERTv2 rescores the top 50 by MaxSim. The scoring is written out from the paper; the weights are the published ones |

Every document in any first-stage top 50 is scored once by both rerankers. All nine combinations and every depth (10, 20, 50) are then computed from those saved scores. `hybrid+perfect` puts the relevant documents first by cheating: the ceiling for any reranker on that first stage.

A reranker only reorders. If the first stage missed a document, it stays missed.

## Plan (fixed before the run)

**Dev gate:** 50 SciFact *training* queries through every combination. Any nDCG@10 below 0.40 stops the notebook. This matters most for ColBERT, whose encoder I assemble by hand.

**Hypotheses** (each on both datasets; Holm across the 4 tests; same test and rule as Week 12):

| | Claim | Supported if |
|---|---|---|
| **H1** | Adding word matching helps: `hybrid` − `dense` | Holm p < 0.05 and at least +0.03 nDCG@10 |
| **H2** | The full pipeline helps: `hybrid+ce` − `dense` | Same |

**Exploratory:** ColBERT against the cross-encoder on quality, time per query and storage; rerank depth; which first stage gains most from reranking; how much of the ceiling each reranker reaches; the queries that moved most, read by hand.

**Predictions** (nDCG@10). As in Week 12, I had seen published scores for BM25 and `bge-small`, and for ColBERTv2 as a full retriever (0.693 and 0.356). I also had figures from memory, not checked against the source, for a cross-encoder over BM25 (about 0.69 and 0.35), which inform the `bm25` prediction below. I had none for the hybrid pipelines or for reranking `bge-small`.

| | `bm25` | `dense` | `hybrid` | `hybrid+ce` | `hybrid+colbert` | H1 | H2 |
|---|---|---|---|---|---|---|---|
| SciFact | 0.64 | 0.71 | 0.72 | 0.69 | 0.69 | not established | not established |
| FiQA | 0.21 | 0.40 | 0.35 | 0.37 | 0.37 | **reversed** | not established |

I expect the additions mostly not to help. Both rerankers were trained on web search queries (MS MARCO), and `bge-small` is newer and trained on a broader mix. Fusion gives both lists an equal say, so on FiQA, where BM25 is weak, it should drag the better list down.

- Reranking helps `bm25` most: at least +0.03 on SciFact and +0.10 on FiQA.
- Deeper reranking doesn't rescue it: `dense+ce` at depth 50 is no better than at depth 10.
- ColBERT reranks 50 documents faster than the cross-encoder, and stores over 20 times as much as `bge-small`'s vectors for the same documents.

**Threats:**
- One small, older cross-encoder. A larger or newer one could change H2, so the claim is about this pipeline, not reranking in general.
- Fusion is untuned by choice. Weighting the dense list more would probably help FiQA, and would need a dev set to choose fairly.
- ColBERT appears only as a reranker. The paper also uses it to search the whole collection, which can find documents the first stage missed.
- Documents are cut at 300 tokens for ColBERT and about 512 (query included) for the cross-encoder.
- As in Week 12: incomplete judgements, and possible overlap between these datasets and `bge-small`'s training data.

## Files

| File | What |
|---|---|
| [`src/rerank.py`](../../src/rerank.py) | Fusion, both rerankers, the dev gate, runner and analysis (`--summary`) |
| [`tests/test_week13.py`](../../tests/test_week13.py) | Checks with no model: fusion, MaxSim against a by-hand loop, depth, and a gate test with a deliberately broken reranker |
| [`resources.md`](resources.md) | Reading list |
