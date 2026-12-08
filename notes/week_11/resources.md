# Week 11 Resources: Agent Evaluation and Failure Analysis

Links checked 8 December 2026. ⭐ = start here.

## Reading

| Resource | Why |
|---|---|
| ⭐ [Holistic Agent Leaderboard](https://arxiv.org/abs/2510.11977), Kapoor et al. (ICLR 2026) · [poster](https://iclr.cc/virtual/2026/poster/10006806) | The anchor reading: a shared harness, models × scaffolds × benchmarks, cost beside accuracy, and what reading 21,730 rollouts turned up |
| ⭐ [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents), Anthropic | A practical guide to agent evaluations: tasks, graders, reading transcripts, repeated trials and pass^k |
| [AI Agents That Matter](https://arxiv.org/abs/2407.01502), Kapoor et al. (TMLR 2025) | The same group's earlier paper (the Week 4 reading): cost-aware evaluation and holdouts |

## Tools and data

| Resource | Why |
|---|---|
| [HAL leaderboard](https://hal.cs.princeton.edu/) | The results, with cost and accuracy per agent and benchmark |
| [HAL harness](https://github.com/princeton-pli/hal-harness) | The harness itself: one `run(input) -> dict` interface for any agent |
| [Docent](https://docs.transluce.org/) · [code](https://github.com/TransluceAI/docent) | The log-analysis tool HAL used to read agent transcripts at scale |

## Papers

| Paper | Why |
|---|---|
| [τ-bench](https://arxiv.org/abs/2406.12045), Yao et al. 2024 | Tool-using agents in customer-service tasks; introduced pass^k, the chance that all k runs of a task succeed, which this week reports as pass^5 |
| [Establishing Best Practices for Building Rigorous Agentic Benchmarks](https://arxiv.org/abs/2507.02825), Zhu et al. 2025 | A checklist for agent benchmarks' task setup and grading, after finding problems such as τ-bench counting empty responses as successes. Useful when writing pass checks |

## Practice

| Resource | Why |
|---|---|
| [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/), Hamel Husain | Looking at traces, writing assertions from the failures you find, and iterating on both |
