# Week 13 Resources: Hybrid Search and Reranking

Links checked 23 December 2026. ⭐ = start here.

| Resource | Why |
|---|---|
| ⭐ [ColBERT](https://arxiv.org/abs/2004.12832), Khattab and Zaharia 2020 · [code](https://github.com/stanford-futuredata/ColBERT) | The anchor reading: late interaction and MaxSim |
| ⭐ [Retrieve and re-rank](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html), Sentence Transformers | The two-stage pipeline explained, with a cross-encoder as the second stage |
| [ColBERTv2](https://arxiv.org/abs/2112.01488), Santhanam et al. 2021 · [weights](https://huggingface.co/colbert-ir/colbertv2.0) | The version used here. It cuts ColBERT's storage 6 to 10 times by compressing the vectors (this lab doesn't compress them) |
| [Reciprocal rank fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf), Cormack et al. 2009 | Where the hybrid formula comes from |
| [ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) | The cross-encoder's model card |
| [BEIR](https://arxiv.org/abs/2104.08663), Thakur et al. 2021 | Finds rerankers and late interaction best on average out of domain, at a high computing cost. Week 14's reading |
