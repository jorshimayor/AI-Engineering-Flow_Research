# Week 9 Articles

| # | Article | Covers | Outline |
|---|---|---|---|
| 1 | I Asked My Agent to Plan First. It Got Worse | Three agent architectures (act straight away, plan first, sample three plans and vote) on a four-tool task, with predictions on record, and why planning cost the 7B model 7 points | [01-plan-first.md](01-plan-first.md) |
| 2 | The Plan Was a List of Tool Calls | Reading 432 traces: empty plans, a calculator without `min`, an agent that repeats a failed call until it runs out of turns, and a vote that picks plans by a proxy that doesn't predict success | [02-reading-the-traces.md](02-reading-the-traces.md) |

**Order:** 1 then 2.
**Figures:** [`results/figures/week9_success.png`](../../../results/figures/week9_success.png), [`results/figures/week9_outcomes.png`](../../../results/figures/week9_outcomes.png), [`results/figures/week9_templates.png`](../../../results/figures/week9_templates.png).
**Hook:** Tree of Thoughts lifts GPT-4 from 4% to 74% on Game of 24. On a shopping task with four tools, the same idea at 7B parameters solved 41 of 72 tasks, against 42 for an agent that never planned at all.
**Report honestly:** 72 tasks per architecture, so only differences of about 20 points were likely to show; the plan step had the tool schemas in context, so it tested planning as this model writes it with tools in view; the 3B model was at the floor, and my predictions for it were badly wrong.

Each outline has self-check questions and one stretch experiment.
