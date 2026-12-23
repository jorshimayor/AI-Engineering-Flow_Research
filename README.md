# AI Engineering: Learning in Public

Notebooks, code, raw results and notes from a 48-week applied AI engineering fellowship. Everything runs on a laptop or a free cloud GPU.

**Status:** Weeks 1 to 11 done. Weeks 12 and 13: code, plans and predictions committed; Colab runs pending. Week 4's pre-registered test run is pending.

![Week 3 accuracy by model size](results/figures/week3_accuracy_by_size.png)

## Weeks

| Week | Topic | Headline result | Notes |
|---|---|---|---|
| 1 | Transformer mechanics | One trailing space drops "Paris" from GPT-2's 5th choice to its 1,472nd | [notes](notes/week_1/README.md) |
| 2 | In-context learning | Prompt format moves few-shot accuracy by up to 41 points; example order by 9 | [notes](notes/week_2/README.md) |
| 3 | ReAct agents | A calculator lifts accuracy to 97% to 100% at 1.5B and 3B; reasoning steps cost 30 points at 1.5B | [notes](notes/week_3/README.md) |
| 4 | Research methodology | 8 of 15 earlier claims survive proper statistics; ReAct vs Act test frozen at 480 problems per model | [notes](notes/week_4/README.md) |
| 5 | Prompt engineering | Few-shot chain-of-thought adds 28 points at 0.5B and 48 at 1.5B; asking for JSON costs 19 points at 0.5B | [notes](notes/week_5/README.md) |
| 6 | Tool calling and MCP | Repairing malformed replies adds 9 points at 3B; MCP is level before repair and 6 points behind after (inconclusive); most failures are calls made before the prices are known | [notes](notes/week_6/README.md) |
| 7 | Retrieval-augmented generation | Retrieval lifts invented-fact questions from 0 to 3% to 98%; within 2.5 points of a perfect retriever; with documents the models say "unknown" instead of guessing; swapping the index updates the answers | [notes](notes/week_7/README.md) |
| 8 | Evaluation mindset | 45 cases (15 per system for Weeks 5 to 7), 6 runs each: prompts and RAG pass 12 to 14 of 15, the tool agent 0 to 1, failing on process even when its total is right. A 3B judge agrees with the checks (κ 0.77 to 0.91) but fails correct refusals | [notes](notes/week_8/README.md) |
| 9 | Agent architectures | On a four-tool task, planning first did not help: at 7B, acting straight away solved 42 of 72, planning first 37, three sampled plans and a vote (Tree of Thoughts) 41; the 3B model sat at the floor (1 to 6). The traces show empty plans, a calculator without `min`, and planned runs repeating a failed call | [notes](notes/week_9/README.md) |
| 10 | Context and memory | Under a 768-token history, a plain window recalls almost nothing (3 to 8%). At 7B a running summary (47%) and memory tools (35%) both beat it, short of full history (70%); memory tools work all or nothing, decided by whether the agent saves its first order | [notes](notes/week_10/README.md) |
| 11 | Agent evaluation | Four fixes took the 7B agent from 52% to 68% of runs passed, on 15 cases run 5 times each, with 30% fewer tokens per pass. Letting it decline earned about half of the gain. The result clears its bar by one point and misses it under a fairer scoring rule. The commonest failure, making up a price instead of looking it up, was one no fix targeted | [notes](notes/week_11/README.md) |
| 12 | Embeddings and vector search | Run pending: BM25 against four embedding models on two public test collections (SciFact and FiQA), then what approximate search costs, with a hand-written index and the Chroma vector database | [notes](notes/week_12/README.md) |
| 13 | Hybrid search and reranking | Run pending: Week 12's search before and after adding word matching and a second stage that rereads the top 50 (a cross-encoder, or ColBERT) | [notes](notes/week_13/README.md) |

## Layout

| Folder | Contents |
|---|---|
| [`notes/`](notes/README.md) | Weekly write-ups, reading lists, article plans |
| [`jupyter/`](jupyter/README.md) | Notebooks (local and Colab) |
| [`src/`](src/README.md) | Code the notebooks import, plus CLIs |
| [`tests/`](tests/) | Checks that need no model (`uv run python tests/test_week6.py`, `tests/test_week7.py` to `tests/test_week13.py`) |
| [`results/`](results/README.md) | Raw results and figures, one folder per week |
| [`submissions/`](submissions/README.md) | What I submit to the fellowship each week, with a self-review |

## Quick start

```bash
git clone https://github.com/jorshimayor/AI-Engineering-Flow_Research.git
cd AI-Engineering-Flow_Research
uv sync
uv run jupyter lab
```

Python 3.12 and PyTorch 2.2.2 are pinned for Intel Macs. GPU notebooks run on Colab or Kaggle: see [`jupyter/`](jupyter/README.md).

## Licence

Code: [MIT](LICENSE). Notes, results and figures: [CC BY 4.0](LICENSE-CC-BY-4.0). Credit Joshua Obafemi and link back.

[Website](https://jorshimayor.is-a.dev) · [Articles](https://jorshimayor.hashnode.dev) · [Newsletter](https://jorshimayor.substack.com) · [YouTube](https://www.youtube.com/@jorshimayor) · [X](https://x.com/jorshimayor) · [LinkedIn](https://linkedin.com/in/jorshimayor)
