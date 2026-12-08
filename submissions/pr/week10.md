**Title:** Week 10: joshua - four context strategies (full history, window, running summary, MemGPT-style memory tools) on a long agent session, with predictions fixed before the run

## Task

Week 10, Memory and context management (anchor: *MemGPT: Towards LLMs as Operating Systems*, Packer et al., 2023).
Lab: add memory and context management so the agent holds up on a longer task.

## What I did

- **Task:** a session of 8 shopping orders in one conversation, handled by Week 9's `react` agent, then 3 recall questions (one early order's total, the most expensive order, the total of all 8). The history is held to 768 tokens, about 2 to 3 orders.
- **Four strategies,** same agent and tools: `full` (no budget), `window` (most recent messages that fit), `summary` (window plus a running summary of evicted messages, MemGPT's recursive summary), `memory` (window plus `save_note` and `search_notes`, MemGPT's archival storage).
- **Memory score:** recall *consistency*, matching the agent's own earlier answers, so memory is scored apart from arithmetic.
- **Plan, hypotheses and predictions** committed before the run: exact McNemar on paired recalls, a bootstrap over whole sessions, Holm across 4 tests, a 20-point bar.
- **Models:** Qwen2.5-3B-Instruct (fp16) and Qwen2.5-7B-Instruct (4-bit NF4) on a Colab T4; 20 sessions per strategy.

**Results** (recall consistency, prediction in brackets):

| Model | `full` | `window` | `summary` | `memory` |
|---|---|---|---|---|
| 3B | 45% (70%) | 8% (25%) | 22% (45%) | 31% (35%) |
| 7B (4-bit) | 70% (85%) | 3% (30%) | 47% (60%) | 35% (65%) |

At 7B both hypotheses are supported: memory tools beat the window by 32 points (95% CI +10 to +53) and the summary by 43 (+32 to +55). At 3B both point the same way but are not established.

**Findings:**
- Memory tools work all or nothing: 7 of 20 7B sessions saved every order and recalled 21 of 21 consistently; the other 13 saved none or stopped early and recalled 0 of 39. Saved orders are always a prefix: once the agent skipped one, it never saved again.
- With nothing in memory, the 7B said it had no record; the loop accepts only a tool call or a number, so it repaired until it gave up (27 of 60 window recalls).
- The summary kept the order totals (5 or 6 of the first 6 in 19 of 20 sessions), but the agent summed only some of them: the all-orders total was consistent in 15% vs 75% with full history.
- "Which order cost the most?" was right 35% of the time even with full history, with a pull towards the latest orders.
- At 3B, a summary or memory tools lowered order accuracy (26% to 18% and 13%).

## Files (`Week10/joshua/`)

| File | Contents |
|---|---|
| `src/memory_agent.py` | Sessions, the context builder and four strategies, memory tools, resumable runner, analysis (`--summary`) |
| `src/agent_tasks.py`, `src/tools.py`, `src/tool_tasks.py`, `src/react_agent.py`, `src/run_prompt_bench.py`, `src/stats.py` and others | Week 9's tools and parser, model wrapper, statistics, figures |
| `tests/test_week10.py` | Model-free checks, including full sessions under every strategy with a fake agent that can only recall what it can see |
| `week10_memory_colab.ipynb` | Step-by-step walkthrough, executed on the run |
| `results/` | 160 sessions with every message, order, recall, summary and note |
| `README.md` | Reading summary, task, strategies, plan, results, trace findings, predictions against the run, caveats |
| `figures/` | Recall consistency with CIs and predictions; orders saved to memory per session |

## Limitations

- 20 sessions per strategy; recalls within a session are correlated, so the CIs are wide.
- The 768-token budget is a design choice; the memory prompt told the agent what to save.
- Consistency scores an honest "I have no record" as a miss.
- There is no Week 10 brief in this repo yet, so the files follow the curriculum's lab description.

## Submission rules

- [ ] Branch `week10_joshua`, created from the latest `research`
- [ ] Files added only inside `Week10/joshua/`
- [ ] No shared files or other fellows' folders edited
- [x] Task, strategies, decision rules and predictions committed before the run: https://github.com/jorshimayor/AI-Engineering-Flow_Research/commit/56d6be7

Full notes, reading list and article plans: https://github.com/jorshimayor/AI-Engineering-Flow_Research/tree/main/notes/week_10
