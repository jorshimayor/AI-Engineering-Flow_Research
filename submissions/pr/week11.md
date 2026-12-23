**Title:** Week 11: joshua - agent evaluated on 15 cases with a failure-mode report, as it stood and with four fixes, predictions fixed before the run

## Task

Week 11, Agent evaluation and failure analysis (anchor: *Holistic Agent Leaderboard*, Kapoor et al., 2025).
Lab: evaluate the Week 9 to 10 agent on a 10 to 15 case task set and write a failure-mode report.

## What I did

- **Agent:** Week 9's four-tool loop with Week 10's running summary, Qwen2.5-7B-Instruct (4-bit) on a Colab T4.
- **Cases:** 15 (5 typical, 5 known failures, 5 edge): 10 single tasks and 5 sessions of 4 orders plus a question. Two should be declined.
- **Two scaffolds:** the agent as it stood, and with four fixes from earlier failure reports: a wider calculator, a repeat breaker, a way to decline, and a log of its own answers.
- **Plan, hypothesis, decision rule and predictions** committed before the run. 5 runs per case, 150 conversations.
- **Every failed run read by hand** (60), beside automatic failure signals.

**Results:**

| | Baseline | Hardened |
|---|---|---|
| Runs passed (predicted) | 39 of 75 (37) | 51 of 75 (53) |
| Tokens per pass | 18,819 | 13,159 |

H1 is supported: +16.0 points (95% CI +4.0 to +30.7, p = 0.017), one point over the 15-point bar. A fairer decline rule, added after the run, gives +14.7 and misses the bar; without the two decline cases it is +9.2 and not significant.

**Findings:**
- Letting the agent decline earned about half the net gain (6 of 12 runs), and it never declined a request that had an answer.
- The commonest failure was a made-up price (16 of 60 failures). No fix targeted it.
- A rounding function didn't help the budget task (0 of 5 either way): the plan was wrong before rounding mattered.
- The answer log added nothing over 4 orders, and it repeats an earlier wrong answer as faithfully as a right one.
- My own evaluation had faults: one ambiguous case, a decline rule that was too strict, and detectors that mislabelled some causes.

## Files (`Week11/joshua/`)

| File | Contents |
|---|---|
| `src/agent_eval.py` | Cases, two scaffolds, the loop, scoring, failure detectors, resumable runner, analysis (`--summary`) |
| `src/memory_agent.py`, `src/planning_agent.py`, `src/agent_tasks.py`, `src/tools.py` and others | The agent under test, its tools, model wrapper, statistics, figures |
| `tests/test_week11.py` | Model-free checks, including every case under both scaffolds with a scripted agent (uses helpers from `test_week10.py`) |
| `week11_eval_colab.ipynb` | Step-by-step walkthrough, executed on the run |
| `results/` | 150 conversations with every message, tool call and signal; the hand-read cause of each failure |
| `README.md` | Reading summary, cases, plan, results, failure-mode report, predictions against the run, caveats |
| `figures/` | Passes per case with predictions; causes of failure |

## Limitations

- One model, 15 cases, 5 runs each; runs of one case are often near copies.
- The four fixes were tested together, so credit for each comes from reading traces.
- I labelled the failures alone, knowing which scaffold each came from.
- There is no Week 11 brief in this repo yet, so the files follow the curriculum's lab description.

## Submission rules

- [ ] Branch `week11_joshua`, created from the latest `research`
- [ ] Files added only inside `Week11/joshua/`
- [ ] No shared files or other fellows' folders edited
- [x] Cases, scaffolds, decision rule and predictions committed before the run: https://github.com/jorshimayor/AI-Engineering-Flow_Research/commit/e38f651bd2989fd33624b2f0b8ad6d7459b7a6ac

Full notes, reading list and article plans: https://github.com/jorshimayor/AI-Engineering-Flow_Research/tree/main/notes/week_11
