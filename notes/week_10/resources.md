# Week 10 Resources: Context and Memory Management

Links checked 1 December 2026. ⭐ = start here.

## Reading

| Resource | Why |
|---|---|
| ⭐ [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), Packer et al. 2023 | The anchor reading: a fixed context treated like main memory, with the model paging facts in and out of external storage through function calls |
| ⭐ [Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), Anthropic | Compaction, structured note-taking and sub-agents as the practical toolkit for long tasks |
| [Letta documentation](https://docs.letta.com/) | MemGPT's open-source successor: how core, recall and archival memory look in a working framework |

## Papers

| Paper | Why |
|---|---|
| [Lost in the Middle](https://arxiv.org/abs/2307.03172), Liu et al. 2023 | Facts in the middle of a long context are used less; Week 2's passkey test didn't reproduce it, this week's full-history condition is a second look |
| [Recursively Summarizing Enables Long-Term Dialogue Memory](https://arxiv.org/abs/2308.15022), Wang et al. 2023 | The running-summary strategy this week tests |
| [Generative Agents](https://arxiv.org/abs/2304.03442), Park et al. 2023 | A memory stream with retrieval by recency, importance and relevance |
| [RULER](https://arxiv.org/abs/2404.06654), Hsieh et al. 2024 | Models' effective context is often much shorter than their advertised window |
