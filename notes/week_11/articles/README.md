# Week 11 Articles

| # | Article | Covers | Outline |
|---|---|---|---|
| 1 | Let Your Agent Say No | Four fixes to one agent, tested on 15 cases with predictions on record: +16 points, about half of it from letting the agent decline, and why that result is less firm than it looks | [01-let-your-agent-say-no.md](01-let-your-agent-say-no.md) |
| 2 | I Read All 60 Failures | What the traces showed that the pass rate and the automatic detectors didn't: made-up prices, a tool that couldn't fix a bad plan, and faults in my own evaluation | [02-reading-60-failures.md](02-reading-60-failures.md) |

**Order:** 1 then 2.
**Figures:** [`results/figures/week11_cases.png`](../../../results/figures/week11_cases.png), [`results/figures/week11_failures.png`](../../../results/figures/week11_failures.png).
**Hook:** the agent said "Order 6 was not mentioned in the previous conversation". My loop told it to try again. Then my scoring marked it wrong.
**Report honestly:** H1 passed by one point and misses under a fairer decline rule; four fixes were tested together; one model, 15 cases; one ambiguous case.

Each outline has self-check questions and one stretch experiment.
