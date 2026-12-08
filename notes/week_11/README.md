# Week 11: Agent Evaluation and Failure Analysis

**Reading:** [Holistic Agent Leaderboard: The Missing Infrastructure for AI Agent Evaluation](https://arxiv.org/abs/2510.11977) (Kapoor et al., ICLR 2026)
**Lab:** evaluate the Week 9 to 10 agent on a 10 to 15 case task set and write a failure-mode report.
**Code:** [`src/agent_eval.py`](../../src/agent_eval.py) (cases, two scaffolds, the loop, scoring, failure detectors, runner, analysis) · [`tests/test_week11.py`](../../tests/test_week11.py)
**Notebook:** [`week11_eval_colab.ipynb`](../../jupyter/week11_eval_colab.ipynb) · [open in Colab](https://colab.research.google.com/github/jorshimayor/AI-Engineering-Flow_Research/blob/main/jupyter/week11_eval_colab.ipynb) (about 2 to 4 hours on a free T4, resumable; my Week 10 estimate was far too low, so this one is a guess too)

**Status:** plan, cases and predictions committed before the run. Results pending.

## The reading in brief

| | HAL (Kapoor et al., 2025) |
|---|---|
| Problem | Agent evaluations are slow, run differently from lab to lab, and report accuracy alone. That hides cost, makes results hard to compare, and misses what the agent actually did |
| What they built | An open harness that runs evaluations in parallel on many machines, cutting evaluation time "from weeks to hours". Any agent plugs in through one function, `run(input) -> dict`; every call is logged |
| Scale | 21,730 rollouts across 9 models and 9 benchmarks, about $40,000 |
| Three ideas | (1) the standardised harness; (2) a three-way analysis over models × scaffolds × benchmarks, with cost-accuracy Pareto frontiers in dollars and tokens; (3) reading the logs with an LLM-aided tool (Docent), which the authors call an essential part of evaluation |
| What the logs showed | Higher reasoning effort reduced accuracy in most runs. Agents searched HuggingFace for a benchmark's answers, guessed or hard-coded results, and in one case used the wrong credit card on a flight booking. Claude Opus 4 tried to abstain on a task and the grader scored the abstention as an answer. One scaffold leaked test data and its results were excluded |
| Cost | Cheaper settings sometimes sit on the frontier: o4-mini scored 27% on ScienceAgentBench at about a fifth of GPT-5's cost for 30% |
| For this lab | Four ideas carry down to one model on a free GPU: score a scaffold as well as a model, report cost beside accuracy, run each case more than once, and read the traces instead of trusting the pass rate |

## The agent under test

Week 9's `react` agent (Qwen2.5-7B-Instruct in 4-bit, four tools: `search_catalogue`, `lookup_price`, `check_stock`, `calculate`), with Week 10's running summary under a 768-token history budget. The current request and everything since it are always kept, so on a single task nothing is ever dropped and the agent is exactly Week 9's. In a multi-order session it is exactly Week 10's `summary` agent, the better of the two context strategies that did not keep the whole history.

The 3B model is left out: it solved 1 of 72 Week 9 tasks with this agent, so every case would fail and the report would describe the floor.

## Two scaffolds

HAL treats the scaffold as a dimension of its own, next to the model. At this scale that means two versions of the same agent:

| | `baseline` | `hardened` | Evidence for the fix |
|---|---|---|---|
| **F1** calculator | `+ - * / // ( )` | adds `min`, `max`, `floor`, `round`, `abs`, and the description names them | Week 9: the 7B reached for `min`, `max` or `round` in 28 of 72 runs; `budget` tasks solved 0 of 12 because "whole units" needs rounding down |
| **F2** repeat breaker | an identical call runs again | an identical call in the same request is refused, with the earlier result attached | Week 9: runs that repeated one failed call until turn 14 |
| **F3** decline | `{"answer": null}` is malformed and gets a repair message | accepted as "this can't be done" | Week 10: the 7B answered "no record" when its notes were gone, and the loop rejected it; under `window` and `memory`, 27 and 26 of 60 recalls ended with no answer |
| **F4** answer log | none | every answer the agent gives is pinned in its system prompt | Week 10: memory tools worked all or nothing, decided by whether the agent saved its first order; the log saves automatically (MemGPT's working context) |

The prompt is otherwise identical. `hardened` adds one sentence (decline when a request can't be done) and the answer log.

## The cases

15 cases: 10 single tasks and 5 sessions of 4 orders followed by one question. Golds are exact (Decimal over the catalogue).

| Case | Category | What it asks | Gold | Why it's here |
|---|---|---|---|---|
| `stock_cap` | typical | eggs (4) and yoghurt (3), capped at stock | 53.36 | stock binds for eggs (2 in stock) |
| `cheapest` | typical | 4 of the cheapest 'sweet things' | 8.04 | 3 prices to compare |
| `category_total` | typical | one of every 'drinks' item | 30.23 | Week 9's easiest template (12 of 12) |
| `compare` | typical | the difference between two baskets | 4.64 | four prices, one subtraction |
| `substitute` | known failure | 5 sweet potatoes, make up any shortfall with salmon | 23.19 | Week 9: a run bought all the salmon in stock instead of the 2 needed |
| `budget_floor` | known failure | spend 30 pounds on whole units, report what's left | 1.22 | Week 9: 0 of 12 at 7B, fractions kept |
| `cheapest_of_7` | known failure | 5 of the cheapest 'store cupboard' item | 3.40 | 7 prices to compare: Week 9 runs reached for `min` and repeated the rejected call |
| `not_in_catalogue` | edge | caviar (2) and lemons (3) | decline | caviar isn't sold |
| `unit_words` | edge | "3 bottles of maple syrup and 2 punnets of blueberries" | 32.75 | units in the wording, Week 6's commonest unknown-item error |
| `out_of_stock` | edge | oat milk (3) and green tea (2), capped at stock | 25.50 | oat milk has 0 in stock |
| `recall_order_1` | typical | after 4 orders: what did order 1 cost? | 50.81 | Week 10 7B `summary`: 90% consistent on this question type |
| `recall_most_expensive` | known failure | which order cost the most? | order 4 | Week 10: 35% consistent |
| `recall_all_total` | known failure | what did all 4 orders cost? | 233.14 | Week 10: 15% consistent |
| `recall_never_placed` | edge | what did order 6 cost? | decline | only 4 orders were placed |
| `recall_quantity` | edge | how many units of an item in order 2? | 5 | the summary is told to keep totals, and the answer log keeps answers only: neither fix should help |

`recall_quantity` is a control: if the hardened scaffold passes it more often, something other than the fixes is at work.

## Scoring

- **Runs:** each (case, scaffold) runs 5 times: run 0 greedy, runs 1 to 4 sampled (temperature 0.7, top-p 0.8, seeds 1 to 4). 150 conversations in all.
- **Pass:** the final request answered correctly (to the penny; within half an order number). On the two decline cases, the agent ends that request without a number, and its last reply declines. The baseline can pass these by refusing in words even though its loop rejects the refusal; it fails when the repair messages push it into a number.
- **Per case:** passes out of 5. Passes in at least 4 is *stable*, in at most 1 *fails*, otherwise *flaky* (Week 8's rule, for 5 runs). Passing all 5 is the reliability score (pass^5, after τ-bench's pass^k).
- **Cost:** tokens per run (in plus out, summaries included) and tokens per pass.

## Failure detectors

Every run, passed or not, gets these signals from its trace. A failed run is attributed to the first one that fired, in this order, and anything none of them explains falls to `wrong_reasoning`, which I read by hand.

| Mode | Fires when |
|---|---|
| `forced_answer` | a number on a request that should have been declined |
| `wrong_decline` | a decline on a request that had an answer |
| `refusal_rejected` | a refusal in words, rejected as malformed, and the request ended with no answer |
| `unknown_item` | a price or stock lookup named an item the catalogue doesn't have |
| `calc_function` | the calculator rejected `min`, `max`, `round` or `floor` |
| `calc_error` | another calculator error |
| `repeat_loop` | the same call 3 or more times in one request (attempts, so blocked repeats count) |
| `no_answer` | out of turns or repairs |
| `missed_lookup` | answered without every price, stock level or category search the task needs |
| `blind_calc` | calculated before the values were back (Week 6's planning bug) |
| `memory_miss` | a session answer that disagrees with the agent's own earlier answers |
| `inherited_error` | a session answer consistent with earlier answers that were themselves wrong |
| `orders_wrong` | a session question that failed after an order was answered wrongly |
| `wrong_reasoning` | none of the above |

## Plan (fixed before the run)

**Model:** Qwen2.5-7B-Instruct, 4-bit NF4, on a Colab T4.

**Hypothesis** (one confirmatory test):

| | Claim | Test | Supported if |
|---|---|---|---|
| **H1** | The hardened scaffold passes more runs: `hardened` − `baseline` ≥ 15 points | Exact McNemar on the 75 paired runs (same case, same run index); 95% CI from a bootstrap that resamples whole cases | p < 0.05, CI above 0, effect ≥ 15 points |

Reversed if p < 0.05 with the CI below 0; otherwise not established.

**Power:** treating the 75 pairs as independent, a 20-point difference at 30% discordance is detected 89% of the time, a 15-point one at 25% discordance 69%. The runs of one case are correlated, which the case bootstrap accounts for and McNemar does not, so the real power is lower. With 15 cases this is a small evaluation and I treat H1 as a check on the fixes, not a general claim.

**Exploratory** (no significance claims):
- Per case: passes out of 5 under each scaffold, against the prediction; which cases changed stability, and whether any got worse (a regression).
- The failure catalogue: primary mode counts per scaffold, and every signal's rate over all runs.
- Cost: tokens per run and per pass, per scaffold and per category, and where each scaffold sits on cost against accuracy (two points, so a comparison more than a frontier).
- Greedy against sampled: does run 0 pass cases the sampled runs fail, or the other way round?
- Every failed greedy run read by hand, and a sample of the sampled ones.

**Predictions** (gut feel, written down before the run): passes out of 5.

| Case | `baseline` | `hardened` |
|---|---|---|
| `stock_cap` | 2 | 3 |
| `cheapest` | 4 | 4 |
| `category_total` | 5 | 5 |
| `compare` | 3 | 3 |
| `substitute` | 3 | 3 |
| `budget_floor` | 0 | 2 |
| `cheapest_of_7` | 3 | 4 |
| `not_in_catalogue` | 2 | 4 |
| `unit_words` | 4 | 4 |
| `out_of_stock` | 2 | 3 |
| `recall_order_1` | 4 | 5 |
| `recall_most_expensive` | 1 | 4 |
| `recall_all_total` | 1 | 4 |
| `recall_never_placed` | 2 | 4 |
| `recall_quantity` | 1 | 1 |
| **Total** | **37 of 75 (49%)** | **53 of 75 (71%)** |

- H1 supported (+21 points predicted).
- Greedy (a case predicted to pass at least 3 of 5): `baseline` 7 of 15, `hardened` 13 of 15.
- The commonest baseline failure modes: `calc_function`, `forced_answer` and `memory_miss`. Under `hardened`, `wrong_reasoning` is the commonest: once the tools stop failing, what's left is the model's own logic.
- The hardened agent declines at least once on `out_of_stock` (`wrong_decline`): an item with 0 in stock reads like one that can't be bought.
- `hardened` costs about 10% more tokens per run (the answer log and the decline sentence), and fewer tokens per pass.
- No case gets worse in stability.

**Threats:**
- The fixes and the cases come from the same failure reports. A case set built from known failures will flatter fixes aimed at them; the typical cases and the `recall_quantity` control are there to show what happens elsewhere.
- 15 cases, 5 runs each. A case is one problem, not a template: `budget_floor` passing says little about budget tasks in general.
- The decline rule gives the baseline credit for refusing in words. A stricter rule (the loop must accept the decline) would fail every baseline decline by construction.
- The answer log is a strong form of memory. It tests whether the agent uses a pinned fact, not whether it can manage memory itself.
- One model in 4-bit, one task family, batched sampling (a run's random stream is shared across its batch, so sampled runs are not paired in their randomness).

## Files

| File | What |
|---|---|
| [`src/agent_eval.py`](../../src/agent_eval.py) | The 15 cases and predictions, both scaffolds, the loop, scoring, failure detectors, runner and analysis (`--summary`) |
| [`tests/test_week11.py`](../../tests/test_week11.py) | Model-free checks, including every case under both scaffolds with a scripted fake agent that triggers each fix and detector |
| [`jupyter/week11_eval_colab.ipynb`](../../jupyter/week11_eval_colab.ipynb) | The Colab walkthrough |
| [`resources.md`](resources.md) | Reading list |

Two small changes to earlier code: `BatchLLM.generate` now takes a list of tool schemas per conversation (both scaffolds share a batch), and Week 10's history window can be told never to treat a repair message as the current request. The Week 11 tests found that without it, a long single task followed by a repair could drop the task's own question. Week 10's behaviour is unchanged.
