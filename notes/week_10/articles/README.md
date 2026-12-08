# Week 10 Articles

| # | Article | Covers | Outline |
|---|---|---|---|
| 1 | My Agent Remembered Everything or Nothing | Four ways to manage an agent's context under a 768-token budget (full history, a window, a running summary, MemGPT-style memory tools), with predictions on record, and why memory tools split sessions into all or nothing | [01-everything-or-nothing.md](01-everything-or-nothing.md) |
| 2 | Remembering Is Not the Same as Using | What the traces showed: a summary that holds the totals while the agent can't add them, a "which was largest" question that fails with full history, and an honest "I have no record" that the loop rejected | [02-remembering-vs-using.md](02-remembering-vs-using.md) |

**Order:** 1 then 2.
**Figures:** [`results/figures/week10_recall.png`](../../../results/figures/week10_recall.png), [`results/figures/week10_saves.png`](../../../results/figures/week10_saves.png).
**Hook:** in 7 of 20 sessions the 7B agent saved every order and recalled perfectly; in the other 13 it skipped an early save, never saved again, and recalled nothing.
**Report honestly:** 20 sessions per strategy; the memory prompt told the agent what to save; the 768-token budget is a design choice; consistency scores an honest "I don't know" as a miss.

Each outline has self-check questions and one stretch experiment.
