# Week 9: Agent Architecture Patterns

**Fellow:** Joshua Obafemi · **Full repo:** [AI-Engineering-Flow_Research](https://github.com/jorshimayor/AI-Engineering-Flow_Research) (notes, code, results and article plans for every week)

**Reading:** [Tree of Thoughts](https://arxiv.org/abs/2305.10601) (Yao et al., 2023)
**Lab:** extend Week 3's loop into a multi-step, multi-tool agent on a harder task.
**Code:** [`src/agent_tasks.py`](src/agent_tasks.py) (the task, four tools, gold answers) · [`src/planning_agent.py`](src/planning_agent.py) (three architectures, checks, runner, analysis) · [`tests/test_week9.py`](tests/test_week9.py)
**Notebook:** [`week9_agents_colab.ipynb`](week9_agents_colab.ipynb) · [open in Colab](https://colab.research.google.com/github/jorshimayor/AI-Engineering-Flow_Research/blob/main/jupyter/week9_agents_colab.ipynb) (two Colab sessions on a free T4, longer than the 1.5 hours I estimated; resumable)

**Status:** run on a Colab T4, 3 to 4 December 2026; results below, against the plan and predictions committed before the run.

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

## Results

![Success by architecture](figures/week9_success.png)

Both models, 72 test tasks, 3 architectures: 432 runs on a Colab T4, 3 to 4 December 2026, after the dev gate. Raw runs (every message, tool call, plan, candidate and vote) are in [`results/week9/`](results/).

**Dev gate:** 3B solved 0, 1 and 1 of 12 (`react`, `plan`, `tot`); 7B solved 8, 9 and 7. Both passed, the 3B by a single task.

| Model | Architecture | Solved (95% CI) | Predicted | Tokens per task | Turns | Ended without an answer |
|---|---|---|---|---|---|---|
| 3B | `react` | 1 of 72, 1% (0% to 7%) | 18 | 5,018 | 4.7 | 19 |
| 3B | `plan` | 5, 7% (3% to 15%) | 24 | 3,976 | 3.3 | 8 |
| 3B | `tot` | 6, 8% (4% to 17%) | 26 | 6,073 | 3.7 | 12 |
| 7B (4-bit) | `react` | **42, 58% (47% to 69%)** | 36 | 6,672 | 6.8 | 2 |
| 7B (4-bit) | `plan` | 37, 51% (40% to 63%) | 42 | 11,414 | 8.8 | 13 |
| 7B (4-bit) | `tot` | 41, 57% (45% to 68%) | 43 | 13,474 | 8.7 | 11 |

**Confirmatory tests** (exact McNemar, Holm across the 4 tests):

| | Model | Difference (95% CI) | Discordant tasks | Holm p | Verdict |
|---|---|---|---|---|---|
| **H1** `plan` − `react` | 3B | +5.6 points (+1.4 to +11.1) | 4 vs 0 | 0.50 | Not established |
| | 7B | −6.9 (−20.8 to +6.9) | 11 vs 16 | 1.0 | Not established |
| **H2** `tot` − `plan` | 3B | +1.4 (−2.8 to +5.6) | 2 vs 1 | 1.0 | Not established |
| | 7B | +5.6 (−5.6 to +16.7) | 11 vs 7 | 1.0 | Not established |

All four "not established", as predicted, though not for the reason I expected. At 3B every architecture sits at the floor. At 7B, planning first came out 7 points *below* acting straight away, with a CI that cannot rule out a 21-point loss or a 7-point gain.

![How each run ended](figures/week9_outcomes.png)

### What the run found

1. **The 3B model collapsed on the harder task.** It solved 31.5% of Week 6's two-tool questions and 1% of these. Week 6's planning bug got worse, even with the new "wait for values" rule in the system prompt: `no_blind_calc` held in 1% of 3B `react` runs (Week 6, measured slightly differently: about 29%), and 45 of 72 runs sent `calculate` with names in place of numbers, such as `2 * (price_of_brown_eggs / quantity_in_stock_of_brown_eggs)`. The one-line rule had no visible effect at 3B.
2. **The 7B model mostly fixed the planning bug, without being asked to plan.** `no_blind_calc` held in 93% of 7B `react` runs, and in 66 of 72 the agent fetched every price and stock level it needed and gave an answer. The 7B fails later, at reasoning: 24 of those 66 answers were wrong.
3. **The plan step rarely produced a plan.** I gave the planning step the tool schemas, so the model knew the tools, and the chat template took that as an invitation to call them. 46 of 72 3B plan steps were nothing but tool calls; removed (by design, so they never run), they left `(empty plan)`. The 7B wrote 59 of its 72 plans as lists of JSON tool calls, typed out as text: a sequence of calls, with no reasoning about conditions. So H1 at 3B mostly compared `react` with "react after an empty planning turn", and the small 3B gain (4 tasks vs 0) can't be credited to planning.
4. **Planning made the 7B more stubborn.** 7B runs that hit the turn limit rose from 2 (`react`) to 9 (`plan`) and 8 (`tot`). Most of these repeat one call until turns run out: `plan` had 9 runs with the same call 3 times in a row and all 9 failed; `react` had 8 and recovered in 5. A typical case: the calculator rejects `min(30.12, 76.5, 74.76)`, and the planned run retries it, then evaluates each number on its own, until turn 14.
5. **The calculator is the commonest tool error at 7B.** The 7B reached for `min`, `max` and `round` in 28 of 72 `react` runs; the calculator allows only `+ - * / ( )`. `react` rewrote the expression and still got 20 of those 28 right; `plan` 11 of 21.
6. **`budget` tests something I didn't intend: rounding down.** "As many whole units as you can afford" needs floor division. The calculator accepts `//`, but its error message lists only `+ - * / ( )`, and the 7B `react` agent divided, kept the fraction and solved 0 of 12 (for example, 30 pounds of cherry tomatoes at 9.06 became 30.79 tins of coconut milk). Under `plan` and `tot`, 4 of 12 were right each, 3 of them by writing `//`.
7. **Where planning lost at 7B: `substitute` and `cheapest`.** Of the 16 tasks `react` solved and `plan` missed, 6 are `substitute` and 5 `cheapest`. With a blank plan, one 7B run checked salmon stock and bought all 8 packs instead of the 4 needed; others ran out of turns as in finding 4.
8. **The vote prefers the plan that covers the task; that plan is no more likely to succeed.** When the candidates' coverage differed (47 of 144 tasks), the vote picked a highest-coverage plan 41 times (87%; chance 45%). But at 7B, `tot` runs whose chosen plan covered at least three-quarters of what the task needs solved 23 of 46 (50%), and the rest 18 of 26 (69%). Keyword coverage of a list of JSON calls is a poor proxy for plan quality. The 3B vote picked plan 3 in 53 of 72 tasks; in 37 of them all three candidates were the same empty plan.

![Tasks solved per template](figures/week9_templates.png)

### Predictions against the run

| Prediction | Result |
|---|---|
| 3B: `react` 18, `plan` 24, `tot` 26 of 72 | 1, 5, 6. My worst miss so far: I scaled Week 6's 31.5% down for a harder task and expected planning to recover some of it. The task was past the 3B model's floor |
| 7B: `react` 36, `plan` 42, `tot` 43 | 42, 37, 41. `react` beat my guess; planning cost rather than paid |
| H1 and H2 not established at both sizes | Correct, all four |
| `no_blind_calc` about 40% (3B `react`), 60% with a plan | 1% and 10%. At 7B, 93% and 94% |
| `plan` about 25% more tokens than `react`, `tot` about 80% more | 7B: +71% and +102%. 3B: −21% and +21% (its runs gave up sooner) |
| The vote picks the highest-coverage plan about 60% of the time when the candidates differ | 87%, but coverage didn't predict success (finding 8) |
| Hardest templates `cheapest` and `category_total` | Wrong: `category_total` was the easiest (12 of 12 at 7B under every architecture). The hardest were `budget` (finding 6) and, with a plan, `substitute` |

**A correction to the analysis code.** The plan defined the vote measure over tasks "when the candidates differ". The summary first averaged it over all 144 tasks, ties included (96%), where three empty candidates tie at 0 coverage. `summary()` now also reports `chose_best_when_differ` (87%), the chance rate (45%), the counts per model, and the share of empty plans. The confirmatory tests are unchanged.

### What this means for the agent

- The architecture is not the bottleneck at either size. At 3B the model can't keep values and calls apart; at 7B the plan adds tokens and turns without adding reasoning.
- The fixes this run points to are in the tools and the loop, not the plan: a calculator that accepts `min`, `max` and `floor` (or an error message that names `//`), a loop breaker that stops a run repeating an identical failed call, and a planning step that sees the tool descriptions as text rather than as callable schemas.
- Week 11 evaluates this agent on 10 to 15 cases. The 7B `react` agent is the one to carry forward, with the known failures above as seed cases.

### Caveats

- 72 tasks per architecture: the power analysis gave 79% power for a 20-point difference and 48% for 15. The 7B H1 CI (−21 to +7) is consistent with a large loss, no effect or a small gain.
- The plan step had the tool schemas in context (finding 3), so this run tested "plan as this model writes it with tools in view", not planning in prose.
- Plan coverage is a keyword match, now shown to be a weak proxy (finding 8).
- 7B in 4-bit NF4; one model family; one task family.
- Seconds per task are not comparable across architectures: they include batch effects and a resumed session (3B `tot` shows 7 seconds per task, `react` 39). Tokens are the cost measure.
- The 3B passed the dev gate by one task. A gate of "at least 1 of 12" kept Week 6's 1.5B failure out but let a near-floor model through; for Week 10 the gate stays as written, and I'd set it at 2 of 12 next time.

## Files

| File | What |
|---|---|
| [`src/agent_tasks.py`](src/agent_tasks.py) | Catalogue with categories and stock, the four tools and their schemas, six task templates with exact gold answers |
| [`src/planning_agent.py`](src/planning_agent.py) | The three architectures, the process checks, the runner and the analysis (`--summary`) |
| [`tests/test_week9.py`](tests/test_week9.py) | Model-free checks, including full runs of every architecture with a fake model |
| [`jupyter/week9_agents_colab.ipynb`](week9_agents_colab.ipynb) | The Colab walkthrough, executed on a T4 |
| [`results/week9/`](results/) | One file per model: 72 tasks × 3 architectures with every message, tool call, plan, candidate and vote; `dev/` (the 12-task gate) |
| [`articles/`](https://github.com/jorshimayor/AI-Engineering-Flow_Research/tree/main/notes/week_9/articles) | Article plans from this week |
| [`resources.md`](https://github.com/jorshimayor/AI-Engineering-Flow_Research/blob/main/notes/week_9/resources.md) | Reading list |
