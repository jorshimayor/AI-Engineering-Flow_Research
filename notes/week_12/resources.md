# Week 12 Resources: Embeddings and Vector Search

Links checked 23 December 2026. ⭐ = start here.

| Resource | Why |
|---|---|
| ⭐ [Dense Passage Retrieval](https://arxiv.org/abs/2004.04906), Karpukhin et al. 2020 · [code](https://github.com/facebookresearch/DPR) | The anchor reading: two encoders and a nearest-neighbour lookup |
| ⭐ [Chroma documentation](https://docs.trychroma.com/) · [index settings](https://docs.trychroma.com/docs/collections/configure) | The vector database used here, and the HNSW settings swept in Part 2 |
| [HNSW](https://arxiv.org/abs/1603.09320), Malkov and Yashunin | The graph index inside Chroma. Also the Week 19 reading on Path B |
| [Faiss index guide](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes) | Flat, IVF and HNSW indexes side by side |
| [BEIR](https://arxiv.org/abs/2104.08663), Thakur et al. 2021 · [code](https://github.com/beir-cellar/beir) | Where the test collections come from, and the evidence that BM25 is hard to beat out of domain. Week 14's reading |
| [MTEB leaderboard](https://huggingface.co/spaces/mteb/leaderboard) | Published scores for embedding models, useful for choosing one and for checking a reproduction |
| [SciFact](https://huggingface.co/datasets/BeIR/scifact) and [FiQA](https://huggingface.co/datasets/BeIR/fiqa) in BEIR format | The data |
