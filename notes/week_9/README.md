# Week 9: Agent Architecture Patterns

**Reading:** [Tree of Thoughts](https://arxiv.org/abs/2305.10601) (Yao et al., 2023)
**Lab:** extend Week 3's loop into a multi-step, multi-tool agent on a harder task.
**Code:** [`src/agent_tasks.py`](../../src/agent_tasks.py) (the task, four tools, gold answers) · [`src/planning_agent.py`](../../src/planning_agent.py) (three architectures, checks, runner, analysis) · [`tests/test_week9.py`](../../tests/test_week9.py)
**Notebook:** [`week9_agents_colab.ipynb`](../../jupyter/week9_agents_colab.ipynb) · [open in Colab](https://colab.research.google.com/github/jorshimayor/AI-Engineering-Flow_Research/blob/main/jupyter/week9_agents_colab.ipynb) (about 1.5 hours on a free T4, resumable)

**Status:** plan and predictions committed before the run; run pending.

## The reading in brief

| | Tree of Thoughts (Yao et al., 2023) |
|---|---|
| Problem | A language model decides token by token, left to right. It never compares alternatives or goes back on a bad early step |
| Idea | Treat problem solving as search over "thoughts" (coherent intermediate steps). Three parts: a **generator** that proposes candidate thoughts, an **evaluator** that scores them (rating each, or voting across them), and a **search** strategy (breadth-first or depth-first, with backtracking) |
| Result | Game of 24 with GPT-4: chain of thought solves 4%, Tree of Thoughts with a breadth of 5 solves 74%. Gains also on creative writing and mini crosswords |
| Cost | Many more model calls per problem. The paper says ToT suits tasks that GPT-4 finds hard, and may not be needed where the model already does well |
| For this lab | Week 6's agent failed mostly on planning: 71% of 3B runs sent `calculate` in the same reply as the price lookups, before any price was known. ToT's question, applied here: does deliberating over a plan before acting fix that, and does choosing among several plans beat writing one? |

## The task

Week 6's shopping questions needed two tools and about three calls. These need four tools and five calls or more, with decisions that depend on earlier results. 72 test tasks, 12 per template; every item is named exactly as the catalogue names it, in the form `olive oil (6)`, which removes Week 6's wording flaw ("2 loaves of sourdough loaf").

| Template | Example (test split) | Fewest calls |
|---|---|---|
| `stock_cap` | Buy chicken thighs (2) and baby spinach (9), but only as many of each as the shop has in stock. How much do you pay in pounds? | 5 |
| `cheapest` | Buy 2 of the cheapest item in the 'dairy and eggs' category. How much do you pay in pounds? | 5 to 9 |
| `substitute` | Buy chicken thighs (5). If the shop has fewer than 5 in stock, buy all it has and make up the rest with smoked salmon. How much do you pay in pounds? | 4 |
| `budget` | You have 30 pounds and stock is not a concern. Buy as many whole units of cherry tomatoes as you can afford, then spend what is left on as many whole units of coconut milk as you can. How many pounds are left over? | 3 |
| `category_total` | Buy one of every item in the 'vegetables' category. How much do you pay in pounds? | 5 to 7 |
| `compare` | Basket 1 has brown eggs (6) and lemons (2). Basket 2 has brown lentils (5) and mozzarella (4). How many pounds more does the dearer basket cost than the cheaper one? | 5 |

**Tools:** `search_catalogue(query)`, `lookup_price(item)`, `check_stock(item)`, `calculate(expression)`. Prices are Week 6's (random, so the model can't know them); stock levels and categories are new. `lookup_price` and `check_stock` now strip a leading unit ("bottle of maple syrup" → "maple syrup"), Week 6's commonest unknown item.

## The architectures

All three share one system prompt, which includes Week 6's proposed fix ("call a tool only when you already have every value it needs"), the same tools, Week 6's parser and repair loop (3 repairs, 14 turns), and greedy decoding for every step that acts.

| | What happens | Extra model calls per task |
|---|---|---|
| `react` | Week 6's loop: each turn the model calls tools or answers | none |
| `plan` | The model first writes a numbered plan (any tool calls in it are removed, never run), then carries it out in the same loop with the plan in its context | 1 |
| `tot` | ToT at the planning step: 3 plans sampled (temperature 0.7, top-p 0.8), the model votes for the most promising (ToT's vote evaluator), then executes it as in `plan` | 4 (3 plans in one batch, 1 vote) |

`tot` is a narrow version of Tree of Thoughts: one level of breadth-first search over whole plans, no search during execution and no backtracking. It tests the paper's core move (generate alternatives, evaluate, choose) at the point where Week 6 failed.

**Checks on every run** (Week 8's habit of checking the process as well as the answer):

| Check | Passes when |
|---|---|
| `correct` | The final `{"answer": N}` matches gold to the penny |
| `all_prices`, `all_stock`, `searched` | Every price, stock level and search the task needs came back successfully |
| `no_blind_calc` | No `calculate` sent in the same reply as a lookup, or before any price was back (Week 6's planning bug) |
| `no_calc_errors`, `no_unknown_items` | No calculation failed; no lookup asked for an item that doesn't exist |
| `plan_coverage` | Share of needed items, stock checks, search and calculation that the plan mentions (`plan`, `tot`) |

## Plan (fixed before the run)

**Models:** Qwen2.5-3B-Instruct (fp16) and Qwen2.5-7B-Instruct (4-bit NF4, so it fits on a T4). 1.5B is dropped: it solved 1.5% of Week 6's easier tasks.

**Dev gate** (Week 6's lesson: its dev check confirmed the setup ran but had no minimum): first run 12 dev tasks per architecture per model. A model that solves 0 of 12 under every architecture is not run on test, and the floor is reported.

**Hypotheses** (confirmatory, 2 per model, Holm across all 4):

| | Claim | Test | Supported if |
|---|---|---|---|
| **H1** | Planning first beats acting straight away: `plan` − `react` ≥ 10 points | Exact McNemar on the 72 paired tasks; paired bootstrap 95% CI | Holm p < 0.05, CI above 0, effect ≥ 10 points |
| **H2** | Choosing among sampled plans beats one greedy plan: `tot` − `plan` ≥ 10 points | Same | Same |

A difference with Holm p < 0.05 and a CI below 0 is reported as **reversed**; anything else is **not established**.

**Power:** with 72 paired tasks and about 30% of tasks where two architectures disagree, a true 20-point difference is detected 79% of the time and a 15-point difference 48% of the time (simulated exact McNemar at α = 0.025). Differences smaller than about 20 points will most likely come out "not established"; 140 tasks would be needed for 80% power at 15 points.

**Exploratory** (no significance claims): every check above, success per template, tokens per task and per success, the vote (how often it picks the plan with the highest coverage, how often the 3 candidates differ at all).

**Predictions** (gut feel, written down before the run):

| Model | `react` | `plan` | `tot` | H1 | H2 |
|---|---|---|---|---|---|
| 3B | 18 of 72 (25%) | 24 (33%) | 26 (36%) | not established | not established |
| 7B (4-bit) | 36 (50%) | 42 (58%) | 43 (60%) | not established | not established |

- `no_blind_calc`: about 40% of `react` runs at 3B, rising to 60% with a plan. Week 6's prompt had no "wait for values" rule; this one does, so `react` should already do better than Week 6's 29%.
- `plan` costs about 25% more tokens than `react`, `tot` about 80% more.
- The vote picks the highest-coverage plan about 60% of the time when the candidates differ.
- Hardest templates: `cheapest` and `category_total` (search, then up to 7 lookups, then a comparison).

**Threats:**
- One task family, one model family, and a 4-bit 7B whose quantisation may cost accuracy relative to fp16.
- The vote uses the model that wrote the plans, greedily, once; the paper samples several votes.
- Plan coverage is a keyword match on the plan text, a rough proxy for plan quality.
- `tot` samples its plans; `react` and `plan` are fully greedy. A `tot` gain could partly be the effect of a sampled plan, not of choosing among several. The vote analysis (does it pick better-covering plans?) is the check on this.
- Batched fp16 generation adds small numeric noise once conversations diverge.

## Files

| File | What |
|---|---|
| [`src/agent_tasks.py`](../../src/agent_tasks.py) | Catalogue with categories and stock, the four tools and their schemas, six task templates with exact gold answers |
| [`src/planning_agent.py`](../../src/planning_agent.py) | The three architectures, the process checks, the runner and the analysis (`--summary`) |
| [`tests/test_week9.py`](../../tests/test_week9.py) | Model-free checks, including full runs of every architecture with a fake model |
| [`jupyter/week9_agents_colab.ipynb`](../../jupyter/week9_agents_colab.ipynb) | The Colab walkthrough |
| [`resources.md`](resources.md) | Reading list |
