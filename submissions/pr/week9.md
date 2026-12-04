**Title:** Week 9: joshua - three agent architectures (act, plan first, Tree of Thoughts vote) on a four-tool task, with predictions fixed before the run

## Task

Week 9, Agent architecture patterns (anchor: *Tree of Thoughts*, Yao et al., 2023).
Lab: extend the Week 3 loop into a multi-step, multi-tool agent on a harder task.

## What I did

- **Task:** 72 shopping tasks needing four tools (catalogue search, price, stock, calculator) and five or more dependent calls: stock limits, substitutions, the cheapest item in a category, budgets, whole categories, comparing baskets. Exact gold answers.
- **Three architectures,** same model, tools, prompt, parser and repair loop: `react` (Week 6's loop), `plan` (write a plan, then execute it), `tot` (sample 3 plans, the model votes for one, then execute: one level of Tree of Thoughts).
- **Process checks** on every run: every price and stock level fetched, no calculation before the prices are back, no calculator errors, no unknown items.
- **Plan, hypotheses and predictions** committed before the run, with a power analysis (72 tasks: 79% power for a 20-point difference, 48% for 15) and a dev gate.
- **Models:** Qwen2.5-3B-Instruct (fp16) and Qwen2.5-7B-Instruct (4-bit NF4) on a Colab T4.

**Results** (tasks solved out of 72, prediction in brackets):

| Model | `react` | `plan` | `tot` |
|---|---|---|---|
| 3B | 1 (18) | 5 (24) | 6 (26) |
| 7B (4-bit) | 42 (36) | 37 (42) | 41 (43) |

H1 (planning first beats acting by 10+ points) and H2 (choosing among sampled plans beats one plan by 10+ points): not established at either size, as predicted. At 7B planning first came out 7 points lower (95% CI −21 to +7).

**Findings:**
- The 3B model collapsed on the harder task (31.5% on Week 6's, 1% here), sending calculations with names in place of numbers in 45 of 72 runs.
- The 7B waited for prices in 93% of runs without any plan; its failures are in reasoning, such as rounding down to whole units (0 of 12 on `budget` under `react`).
- The plan step rarely produced a plan: with tool schemas in view, 46 of 72 3B plans were only tool calls (removed, leaving nothing) and 59 of 72 7B plans were JSON calls typed as text.
- Planned 7B runs got stuck more often (9 out of turns vs 2), repeating a failed call, often a `min(...)` the calculator rejects.
- The vote picked the highest-coverage plan 87% of the time when plans differed (chance 45%), but higher coverage did not predict success.

## Files (`Week9/joshua/`)

| File | Contents |
|---|---|
| `src/agent_tasks.py` | Catalogue with categories and stock, four tools and schemas, six templates with exact gold answers |
| `src/planning_agent.py` | The three architectures, process checks, resumable runner, analysis (`--summary`) |
| `src/tools.py`, `src/tool_tasks.py`, `src/react_agent.py`, `src/run_prompt_bench.py`, `src/stats.py` and others | Parser and repair loop (Week 6), model wrapper, statistics, figures |
| `tests/test_week9.py` | Model-free checks, including full runs of every architecture with a fake model |
| `week9_agents_colab.ipynb` | Step-by-step walkthrough, executed on the run |
| `results/` | 432 runs with every message, tool call, plan, candidate and vote; `dev/` (the gate) |
| `README.md` | Reading summary, task, architectures, plan, results, trace findings, predictions against the run, caveats |
| `figures/` | Success with CIs and predictions; how each run ended; success per template |

## Limitations

- 72 tasks per architecture: only differences of about 20 points were likely to show.
- The plan step had the tool schemas in context, so this tested planning as the model writes it with tools in view.
- One model family, one task family, 7B in 4-bit; plan coverage is a keyword proxy.
- There is no Week 9 brief in this repo yet, so the files follow the curriculum's lab description.

## Submission rules

- [ ] Branch `week9_joshua`, created from the latest `research`
- [ ] Files added only inside `Week9/joshua/`
- [ ] No shared files or other fellows' folders edited
- [x] Task, architectures, decision rules and predictions committed before the run: https://github.com/jorshimayor/AI-Engineering-Flow_Research/commit/56d6be7

Full notes, reading list and article plans: https://github.com/jorshimayor/AI-Engineering-Flow_Research/tree/main/notes/week_9
