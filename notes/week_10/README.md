# Week 10: Context and Memory Management

**Reading:** [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560) (Packer et al., 2023)
**Lab:** add memory and context management so the agent holds up on a longer task.
**Code:** [`src/memory_agent.py`](../../src/memory_agent.py) (sessions, four context strategies, memory tools, runner, analysis) · [`tests/test_week10.py`](../../tests/test_week10.py)
**Notebook:** [`week10_memory_colab.ipynb`](../../jupyter/week10_memory_colab.ipynb) · [open in Colab](https://colab.research.google.com/github/jorshimayor/AI-Engineering-Flow_Research/blob/main/jupyter/week10_memory_colab.ipynb) (about 2 hours on a free T4, resumable)

**Status:** plan and predictions committed before the run; run pending.

## The reading in brief

| | MemGPT (Packer et al., 2023) |
|---|---|
| Problem | A model's context window is fixed. Long conversations and large documents don't fit, and simply making the window longer is costly and models use long contexts unevenly |
| Idea | Borrow virtual memory from operating systems. The context is main memory: a system prompt, a small editable "working context", and a queue of recent messages. Everything else lives outside it, in **recall storage** (the full message history) and **archival storage** (any text), which the model reads and writes through function calls. When the queue nears its limit, older messages are evicted and folded into a **recursive summary** |
| Result | On multi-session chat, MemGPT answers questions about earlier sessions far more accurately than a fixed-context baseline. On document question answering, its accuracy holds as the number of retrieved documents grows, where a truncating baseline's falls |
| For this lab | Week 9's tasks fit in one short exchange. Real agents work through a backlog: here, 8 orders in one conversation, then questions about the earlier ones. Without management the history outgrows a budget; the question is which way of managing it keeps what matters |

## The task

A **session** is one customer placing 8 orders in a row, each "Order k: buy *a* (q) and *b* (q). What does this order cost in pounds?", handled by Week 9's `react` agent with the same four tools. Then 3 recall questions:

| Recall | Example | Needs |
|---|---|---|
| `order_total` | What did order 1 cost, in pounds? | One early order (order 1 or 2) |
| `most_expensive` | Which order cost the most? Answer with the order number. | All 8 orders |
| `all_total` | What did all 8 orders cost together, in pounds? | All 8 orders |

20 test sessions, so 160 orders and 60 recall questions per strategy per model. A full session runs to roughly 3,000 tokens of history.

**Two scores for each recall:**
- **correct:** matches the true answer.
- **consistent:** matches what the agent itself answered earlier (for example, the sum of its own 8 order totals). This is the memory score: an agent that got order 1 wrong but remembers what it said is still remembering. A recall is left out of the consistency score when the agent never answered an order it depends on.

## The four strategies

The history (every message after the system prompt) is held to **768 tokens**, about 2 to 3 orders, by all but `full`. The current request and everything since it are always kept, a tool result always stays with the call that produced it, and the system prompt and tool schemas sit outside the budget.

| Strategy | What it keeps | MemGPT's name for it |
|---|---|---|
| `full` | Everything; no budget. The reference, and the cost ceiling | none (the baseline MemGPT improves on) |
| `window` | The most recent messages that fit; older ones are dropped | the FIFO message queue alone |
| `summary` | `window`, plus a running summary: before messages are dropped, the model folds them into a summary of at most 80 words that stays in the system prompt | recursive summary |
| `memory` | `window`, plus `save_note(text)` and `search_notes(query)`, stored outside the context and never dropped. The prompt asks the agent to save each order's total before answering it, and to search before answering about earlier orders | archival storage |

This is a reduced MemGPT: no editable working context, no recall-storage search over the raw history, and no interrupts or memory-pressure warnings. It keeps the two mechanisms that matter for this task: summarising what is evicted, and storing facts outside the context under the model's control.

## Plan (fixed before the run)

**Models:** Qwen2.5-3B-Instruct and Qwen2.5-7B-Instruct (4-bit), as in Week 9. The agent architecture is held fixed at `react`, so the only thing that changes between conditions is context management.

**Hypotheses** (confirmatory, 2 per model, Holm across all 4). The outcome is recall **consistency**.

| | Claim | Test | Supported if |
|---|---|---|---|
| **H1** | Memory tools beat a plain window: `memory` − `window` ≥ 20 points | Exact McNemar on paired recall questions; 95% CI from a bootstrap that resamples whole sessions | Holm p < 0.05, CI above 0, effect ≥ 20 points |
| **H2** | A running summary beats a plain window: `summary` − `window` ≥ 20 points | Same | Same |

Reversed and not-established verdicts as in Week 9. The bar is 20 points because `window` can only answer from the last 2 to 3 orders, so any useful memory should move recall a long way.

**Power:** 20 sessions give up to 60 paired recalls. Recalls in a session are correlated, which the session bootstrap accounts for and McNemar does not; treating them as independent, a 30-point difference at 40% discordance is detected 95% of the time, a 20-point one 69%.

**Exploratory** (no significance claims):
- Order accuracy by position (1 to 8), per strategy. Under `full`, does accuracy fall as the history grows? Week 2's passkey test found no "lost in the middle" effect; this is a second look at a real task.
- Recall correctness and consistency per recall type.
- Tokens per session and peak prompt length (the cost side of each strategy).
- `memory`: notes saved per session (8 expected), searches made, and whether recall fails because a note was never saved or because it was never searched for.
- `summary`: whether the summary still holds every order total by the end.

**Predictions** (gut feel, written down before the run): recall consistency.

| Model | `full` | `window` | `summary` | `memory` | H1 | H2 |
|---|---|---|---|---|---|---|
| 3B | 70% | 25% | 45% | 35% | not established | supported |
| 7B (4-bit) | 85% | 30% | 60% | 65% | supported | supported |

- Order accuracy is similar across strategies (each order fits in the window), about 30% at 3B and 55% at 7B.
- At 3B the agent saves a note for fewer than half its orders; at 7B, most of them.
- `full` uses about twice the tokens of `window` per session; `summary` about 15% more than `window`, `memory` about 25% more (extra tool turns).
- Under `full`, 3B order accuracy drops about 10 points from the first two orders to the last two.

**Threats:**
- The token budget is a design choice. A larger budget narrows every gap; a smaller one widens them. 768 was chosen so that a session cannot fit, before any run.
- The memory prompt tells the agent exactly what to save. This tests whether the model follows a memory policy, not whether it invents one.
- Recall questions are few and simple (60 per strategy per model), and the three types are not equally hard.
- Same model family and batching caveats as Week 9.

## Files

| File | What |
|---|---|
| [`src/memory_agent.py`](../../src/memory_agent.py) | Sessions, the four context strategies, the memory tools, the runner and the analysis (`--summary`) |
| [`tests/test_week10.py`](../../tests/test_week10.py) | Model-free checks, including full sessions under every strategy with a fake agent that can only recall what it can see |
| [`jupyter/week10_memory_colab.ipynb`](../../jupyter/week10_memory_colab.ipynb) | The Colab walkthrough |
| [`resources.md`](resources.md) | Reading list |
