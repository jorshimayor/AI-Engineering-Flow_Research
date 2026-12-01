# Week 9 Resources: Agent Architecture Patterns

Links checked 1 December 2026. ⭐ = start here.

## Reading

| Resource | Why |
|---|---|
| ⭐ [Tree of Thoughts](https://arxiv.org/abs/2305.10601), Yao et al. 2023 | The anchor reading: problem solving as search over intermediate "thoughts", with a generator, an evaluator (value or vote) and a search strategy |
| ⭐ [Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents), Anthropic | Workflows versus agents, and why the simplest pattern that works should win; the curriculum places it again at Week 17 |
| [ReAct](https://arxiv.org/abs/2210.03629), Yao et al. 2022 | Week 3: the loop this week extends |

## Papers

| Paper | Why |
|---|---|
| [Plan-and-Solve Prompting](https://arxiv.org/abs/2305.04091), Wang et al. 2023 | "Devise a plan, then carry it out" as a prompt; the closest relative of this week's `plan` architecture |
| [ReWOO](https://arxiv.org/abs/2305.18323), Xu et al. 2023 | Plans every tool call up front with placeholders, then runs them; saves tokens by not re-reading observations |
| [LLMCompiler](https://arxiv.org/abs/2312.04511), Kim et al. 2023 | Plans tool calls as a dependency graph and runs independent ones in parallel: the right version of what Week 6's agent did wrongly |
| [Reflexion](https://arxiv.org/abs/2303.11366), Shinn et al. 2023 | Learning from a failed attempt in words; a natural next step once failures are catalogued (Week 11) |
| [Language Agent Tree Search](https://arxiv.org/abs/2310.04406), Zhou et al. 2023 | Tree search over whole agent trajectories with environment feedback, where this week searches over plans only |
