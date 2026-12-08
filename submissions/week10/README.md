# Week 10: Context and Memory Management

**Fellow:** Joshua Obafemi · **Full repo:** [AI-Engineering-Flow_Research](https://github.com/jorshimayor/AI-Engineering-Flow_Research) (notes, code, results and article plans for every week)

**Reading:** [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560) (Packer et al., 2023)
**Lab:** add memory and context management so the agent holds up on a longer task.
**Code:** [`src/memory_agent.py`](src/memory_agent.py) (sessions, four context strategies, memory tools, runner, analysis) · [`tests/test_week10.py`](tests/test_week10.py)
**Notebook:** [`week10_memory_colab.ipynb`](week10_memory_colab.ipynb) · [open in Colab](https://colab.research.google.com/github/jorshimayor/AI-Engineering-Flow_Research/blob/main/jupyter/week10_memory_colab.ipynb) (several Colab sessions on a free T4, far longer than the 2 hours I estimated: the 7B's summary and memory runs took 2.3 and 2.7 hours alone; resumable)

**Status:** run on a Colab T4, 5 to 7 December 2026; results below, against the plan and predictions committed before the run.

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

## Results

![Recall consistency by strategy](figures/week10_recall.png)

Both models, 20 test sessions, 4 strategies: 160 sessions (1,280 orders, 480 recall questions) on a Colab T4, 5 to 7 December 2026. Raw sessions (every message, summary and note) are in [`results/week10/`](results/).

| Model | Strategy | Recall consistent (95% CI) | Predicted | Recall correct | Order accuracy | Tokens per session | Peak prompt |
|---|---|---|---|---|---|---|---|
| 3B | `full` | 45% (32% to 60%) | 70% | 15% | 33% | 83,621 | 3,450 |
| 3B | `window` | 8% (3% to 18%) | 25% | 0% | 26% | 43,254 | 1,426 |
| 3B | `summary` | 22% (13% to 35%) | 45% | 8% | 18% | 44,011 | 1,510 |
| 3B | `memory` | 31% (19% to 48%) | 35% | 7% | 13% | 62,893 | 1,654 |
| 7B (4-bit) | `full` | **70% (58% to 80%)** | 85% | 65% | 94% | 46,579 | 2,568 |
| 7B (4-bit) | `window` | 3% (1% to 11%) | 30% | 3% | 94% | 46,883 | 1,501 |
| 7B (4-bit) | `summary` | **47% (35% to 59%)** | 60% | 47% | 94% | 50,995 | 1,623 |
| 7B (4-bit) | `memory` | 35% (24% to 48%) | 65% | 28% | 94% | 66,038 | 1,700 |

Consistency counts only recalls whose orders the agent had answered: 35 to 60 per row at 3B, 60 at 7B.

**Confirmatory tests** (exact McNemar on paired recalls, CI from a bootstrap over whole sessions, Holm across the 4 tests):

| | Model | Difference (95% CI) | Discordant recalls | Holm p | Verdict |
|---|---|---|---|---|---|
| **H1** `memory` − `window` | 3B | +20.7 points (0.0 to +44.1), 29 pairs | 7 vs 1 | 0.078 | Not established |
| | 7B | **+31.7 (+10.0 to +53.4)** | 21 vs 2 | 0.0002 | **Supported** |
| **H2** `summary` − `window` | 3B | +13.5 (+2.1 to +25.0) | 8 vs 1 | 0.078 | Not established |
| | 7B | **+43.3 (+31.7 to +55.0)** | 28 vs 2 | < 0.0001 | **Supported** |

At 7B both memory mechanisms clear the 20-point bar by a wide margin, and both still trail full history. At 3B both point the same way, but with few usable pairs (29 for `memory`, because the 3B left many orders unanswered) neither survives Holm.

![Orders saved to memory, per session](figures/week10_saves.png)

### What the run found

1. **Memory tools work all or nothing, and the first order decides.** In 7 of 20 7B sessions the agent saved every order total ("order 1 total 113.94"), and its recalls in those sessions were consistent 21 of 21 times. In the other 13 it saved none, or a run of early orders and then stopped; their recalls were consistent 0 of 39 times. Every 7B session's saved orders are a prefix (1, 1 to 2, 1 to 3, or 1 to 8): once the agent skipped one order, it never saved again. A likely reason: the window holds only the last 2 or 3 orders, so the agent sees its own recent habit and copies it. The average (3.5 notes per session) hides this split.
2. **With nothing in memory, the 7B said so, and the loop rejected it.** Asked for the total of all 8 orders with no notes, it searched, got nothing, and replied that it had no record and needed the order details. That is the right answer, but the loop accepts only a tool call or `{"answer": N}`, so the repair loop asked again until repairs ran out. 27 of 60 7B `window` recalls and 26 of 60 `memory` recalls ended this way. Week 8 found the same gap: the agent has no way to say "I don't know".
3. **The summary keeps the facts; the agent can't add them up.** The 7B's final summary still held its own totals for 5 or 6 of the first 6 orders in 19 of 20 sessions, and `summary` recalled single orders as well as `full` (90% vs 100% consistent). But the total of all 8 orders was consistent in 15% of sessions, against 75% under `full`, and 14 of 20 answers were too low: the agent summed what was in view and missed an order or two.
4. **"Which order cost the most?" fails even with full history.** The 7B got it 35% under every strategy with any memory. It named order 7 or 8 in 11 of 20 `full` sessions, where the right answer was 7 or 8 in 5: a pull towards the most recent orders, with no tool to compare eight numbers.
5. **No lost-in-the-middle at 7B; a slow decline at 3B.** Under `full` the 7B answered orders 1 to 8 at 90% to 95%, flat. The 3B fell from 40% on the first two orders to 25% on the last two, as the history grew towards 3,500 tokens.
6. **At 3B, memory machinery costs more than it saves.** The 3B's order accuracy fell from 26% (`window`) to 18% with a summary in the system prompt and 13% with memory tools, which also brought 248 malformed replies (59 under `window`). The extra instructions and tools crowded out the task it could already half do.
7. **Memory is the expensive option.** `memory` used about 40% more tokens than `window` at both sizes (extra save and search turns); `summary` 2% (3B) and 9% (7B) more. `full` doubled the 3B's tokens but cost the 7B no more than `window`, because the 7B's sessions were short and `window`'s failed recalls burned turns in the repair loop.

### Predictions against the run

| Prediction | Result |
|---|---|
| 3B consistency: `full` 70%, `window` 25%, `summary` 45%, `memory` 35% | 45%, 8%, 22%, 31%. Too high across the board |
| 7B consistency: `full` 85%, `window` 30%, `summary` 60%, `memory` 65% | 70%, 3%, 47%, 35%. I overrated memory tools and the window |
| 3B: H1 not established, H2 supported | H1 right; H2 not established (+13.5 points, Holm p 0.078) |
| 7B: H1 and H2 supported | Both supported |
| Order accuracy similar across strategies, about 30% (3B) and 55% (7B) | 7B: 94% under every strategy (two items, no stock, far easier than Week 9). 3B: not similar, 13% to 33% (finding 6) |
| The 3B saves notes for fewer than half its orders; the 7B for most | 3B right (2.2 of 8 on average); 7B wrong, 3.5 of 8, split into all or nothing (finding 1) |
| `full` about twice `window`'s tokens; `summary` +15%, `memory` +25% | 3B: ×1.9, +2%, +45%. 7B: ×1.0, +9%, +41% |
| Under `full`, 3B order accuracy drops about 10 points from the first two orders to the last two | 15 points (40% to 25%) |

### What this means for the agent

- A plain window is not an option for anything that spans more than a few turns: both models recalled almost nothing (3% and 8%).
- Of the two memory mechanisms, the summary is the dependable one at 7B: it runs every time, costs 9% more tokens, and kept single orders as well as full history. Memory tools did better when the agent used them and nothing when it didn't, and whether it used them was settled by the first order.
- Fixes this run points to: make saving part of the loop rather than a request in the prompt (save each final answer automatically, or remind the agent after each answer), let the agent decline (`{"answer": null}`), and give it a tool for "largest of" and sums over its notes.

### Caveats

- 20 sessions per strategy: recalls within a session are correlated, and the session bootstrap CIs are wide (the 7B H1 CI runs from +10 to +53).
- The 768-token budget was fixed before the run; a larger one would narrow every gap.
- Consistency counts a refusal ("I have no record") as not remembering, which is true but scores honest behaviour the same as a wrong number.
- The memory prompt told the agent what to save, so this tested following a memory policy, not inventing one.
- 7B in 4-bit; one model family; three recall types of unequal difficulty.

## Files

| File | What |
|---|---|
| [`src/memory_agent.py`](src/memory_agent.py) | Sessions, the four context strategies, the memory tools, the runner and the analysis (`--summary`) |
| [`tests/test_week10.py`](tests/test_week10.py) | Model-free checks, including full sessions under every strategy with a fake agent that can only recall what it can see |
| [`jupyter/week10_memory_colab.ipynb`](week10_memory_colab.ipynb) | The Colab walkthrough, executed on a T4 |
| [`results/week10/`](results/) | One file per model: 20 sessions × 4 strategies with every message, order, recall, summary and note |
| [`articles/`](https://github.com/jorshimayor/AI-Engineering-Flow_Research/tree/main/notes/week_10/articles) | Article plans from this week |
| [`resources.md`](https://github.com/jorshimayor/AI-Engineering-Flow_Research/blob/main/notes/week_10/resources.md) | Reading list |
