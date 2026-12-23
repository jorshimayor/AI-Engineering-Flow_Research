# Fellowship Submissions

Copies of what I submit to [Flow-Research/applied-ai-engineering-labs-26](https://github.com/Flow-Research/applied-ai-engineering-labs-26), one folder per week, kept here as a reference and for self-review. Each folder matches the `Week<N>/joshua/` folder on its `week<N>_joshua` branch. The full work behind each week lives in [`notes/`](../notes/README.md).

Rebuild a folder from the main repo after changing the source files, then copy it into the fellowship branch. Don't edit these copies directly.

## Status

PR descriptions for the fellowship repo, ready to paste: [`pr/`](pr/).

| Week | Task | Files | PR |
|---|---|---|---|
| [1](week1/) | Probe tokeniser edge cases and next-token distributions | Notebook, README, figure | [Flow-Research/applied-ai-engineering-labs-26#8](https://github.com/Flow-Research/applied-ai-engineering-labs-26/pull/8) |
| [2](week2/) | Vary few-shot count, order and format on a fixed task | Notebook, `src/icl.py`, README, figure | [Flow-Research/applied-ai-engineering-labs-26#9](https://github.com/Flow-Research/applied-ai-engineering-labs-26/pull/9) |
| [3](week3/) | Hand-build a single-tool ReAct loop | 2 notebooks, `src/react_agent.py`, `week3_results.json`, README, figures | Not opened |
| [4](week4/) | Eval protocol on paper ([brief](https://github.com/Flow-Research/applied-ai-engineering-labs-26/blob/research/Week4/Week4_Brief_Eval_Protocol.md)) | `protocol.md`, `lesson_memo.md`, `results_original.json` | Not opened |
| [5](week5/) | Prompt library, 3+ strategies with documented deltas | Notebook, `src/` (library, data, runner, stats), 2 result files, README, figures | Not opened |
| [6](week6/) | Two-tool pipeline with validation and repair; same tools behind MCP | Notebook, `src/` (tools, loop, MCP server, runner), tests, 2 result files, README, figures | Not opened |
| [7](week7/) | Minimal RAG pipeline over a small document set | Notebook (executed), `src/` (corpus, pipeline, runner), tests, 2 result files, retrieval sweep, README, figures | Not opened |
| [8](week8/) | Eval set of 10 to 15 cases per system for the Week 5 to 7 systems, scored | Notebook (executed), `src/` (cases, runner and checks, the systems under test), tests, results, scorecard, README, figures | Not opened |
| [9](week9/) | Multi-step, multi-tool agent on a harder task; three architectures compared | Notebook (executed), `src/` (task and tools, three architectures, runner and checks), tests, results, README, figures | Not opened |
| [10](week10/) | Memory and context management on a longer task; four strategies compared | Notebook (executed), `src/` (sessions, context strategies, memory tools, runner), tests, results, README, figures | Not opened |
| [11](week11/) | Agent evaluation on 15 cases with a failure-mode report; the agent as it stood against four fixes | Notebook (executed), `src/` (cases, scaffolds, detectors, runner, the agent), tests, results, hand-read causes, README, figures | Not opened |

## Self-review

### Week 1

| Check | Met? | Evidence or gap |
|---|---|---|
| Tokeniser edge cases probed | Yes | Spaces, numbers, emoji, special tokens, cross-language token cost |
| Next-token distributions compared across prompts | Yes | Trailing-space effect, constrained vs free ranking, entropy by prompt |
| Observations written up | Yes | README results and findings tables |
| Gap | | One model (GPT-2); the lead's example compared two. Single prompts, no statistics |

### Week 2

| Check | Met? | Evidence or gap |
|---|---|---|
| Count, order and format varied on a fixed task | Yes | 140 configurations, same 150 test reviews |
| What moves quality documented | Yes | Format moved accuracy by up to 41 points; order and examples by 6 to 9 |
| Sampling and context limits | Yes | Temperature vs P(correct); GPT-2 fails at token 1,025 |
| Gap | | One main model (Qwen2.5-0.5B base); an easy task. Week 4 re-audit: 3 of its claims not established |

### Week 3

| Check | Met? | Evidence or gap |
|---|---|---|
| Hand-written ReAct loop, single tool, no framework | Yes | `react_agent.py`, about 100 lines, safe calculator |
| Compared against baselines | Yes | Direct, CoT, Act-only, ReAct at 0.5B, 1.5B and 3B |
| Traces read, failures explained | Yes | Wrong plans vs near-miss arithmetic; 2 templates caused the 1.5B gap |
| Gap | | 30 problems: 10% power for a 10-point gap. Own code, not the shared Week 3 code |

### Week 4 (judged against the brief)

| Criterion | Met? | Evidence or gap |
|---|---|---|
| Falsifiable hypothesis with effect size | Yes | ReAct ≥ +10 points over Act-only at ≤ 1.5× tokens |
| Confounds identified; a control isolating one | Yes | Act-only isolates the reasoning text; held-out templates remove exemplar overlap; leave-one-template-out for clustering |
| Sample size justified, honest uncertainty | Yes | N = 480 per model: 81% power after Holm at 48% dev discordance |
| Success, failure, inconclusive fixed in advance | Yes | Five outcomes, frozen at v1.3 (hash `4fd25c86…`) |
| Cost as a first-class metric | Yes | 1.5× token bound; "too costly" is its own outcome |
| Limitations stated honestly | Yes | Threats to validity table |
| Gap: length | No | About 7 pages against 2 to 3 asked |
| Gap: shared code | No | Pilot used my own Week 3 agent; say so in the PR |
| Gap: peer review (step 4) | To do | Comment on a peer's protocol PR |
| Gap: talk (5 minutes) | To do | Claim and pilot, biggest flaw, protocol, what would change my mind |

### Week 5

| Check | Met? | Evidence or gap |
|---|---|---|
| Prompt library for a fixed task | Yes | `prompts.py`: 5 strategies, each a template plus a parser |
| Three or more strategies compared | Yes | 5 strategies × 2 models × the same 400 GSM8K problems |
| Documented deltas | Yes | Paired differences vs baseline with bootstrap CIs, McNemar, Holm |
| Hypotheses fixed before the run | Yes | H1 supported at both sizes; H2 fails at 0.5B, inconclusive at 1.5B |
| Gap | | One model family; H2 at 1.5B needs about 1,010 problems; no Week 5 brief yet, so file names may need renaming |

### Week 6

| Check | Met? | Evidence or gap |
|---|---|---|
| Two-tool calling pipeline | Yes | `lookup_price` and `calculate`, Qwen's native `<tool_call>` format |
| Schema validation | Yes | Every reply parsed into calls, a schema-checked final answer, or one of four malformed types |
| Malformed-output handling | Yes | Never executed; up to 3 repairs. +9 points at 3B (H1 supported there) |
| Same tools behind MCP, integration effort compared | Yes | 26 vs 71 lines; schema, error and latency differences measured; H2 inconclusive at 3B |
| Gap | | 1.5B at a floor (1.5%), so H1 fails there and H2 is uninformative; the dev check had no success gate. Most failures are calls made before prices are known, which validation can't catch |

### Week 7

| Check | Met? | Evidence or gap |
|---|---|---|
| Minimal RAG pipeline | Yes | Chunking, BM25, dense and hybrid retrieval, prompt, scoring; all written from scratch except the embedding model |
| Small document set | Yes | 60 fictional product pages, so closed-book is a true zero |
| Measured against baselines | Yes | Closed-book and oracle; H1 supported at both sizes; H2 equivalent at 3B, inconclusive at 1.5B (on the boundary) |
| Gap | | Oracle at 100%, so the task is at a ceiling; templated pages; one embedding model |

### Week 8

| Check | Met? | Evidence or gap |
|---|---|---|
| 10 to 15 cases per system | Yes | 15 each for prompts, tool agent and RAG: typical, known failures, edge cases |
| Scored | Yes | Checks per behaviour, 6 runs per case, both models; scorecard saved as a regression baseline |
| Beyond Level 1 | Yes | 3B model as judge, compared with the checks (κ 0.77 to 0.91); predictions on record before the run |
| Gap | | The injection case never retrieved its notice and the comparison failed at retrieval, so both tested less than intended; one judge with a one-line rubric |

### Week 9

| Check | Met? | Evidence or gap |
|---|---|---|
| Week 3 loop extended to multiple steps and tools | Yes | Four tools, five or more dependent calls per task, Week 6's parser and repair loop |
| Harder task | Yes | 72 tasks over six templates; the 3B model dropped from 31.5% (Week 6) to 1% |
| Architectures compared | Yes | `react`, `plan` and a Tree of Thoughts vote over 3 sampled plans; hypotheses, power and predictions on record before the run |
| Gap | | The plan step had tool schemas in view, so most plans were tool calls rather than prose; 72 tasks detect only large differences |

### Week 10

| Check | Met? | Evidence or gap |
|---|---|---|
| Memory and context management added | Yes | A token-budgeted context builder, a running summary and archival memory tools (MemGPT's recursive summary and archival storage) |
| Longer task | Yes | 8 orders then 3 recalls per session, about 3,000 tokens against a 768-token budget |
| Measured | Yes | Recall consistency vs a plain window; both hypotheses supported at 7B, not established at 3B; predictions on record before the run |
| Gap | | Memory tools depend on the agent choosing to save; 20 sessions per strategy; no editable working context or interrupts |

### Week 11

| Check | Met? | Evidence or gap |
|---|---|---|
| 10 to 15 case task set | Yes | 15 cases (typical, known failures, edge), exact golds, 5 runs each under two scaffolds |
| Failure-mode report | Yes | All 60 failed runs read by hand, with cause, example and fix; automatic signals on every trace |
| Beyond accuracy | Yes | Stability per case, tokens per run and per pass; hypothesis and predictions on record before the run |
| Gap | | H1 clears its bar by one point and misses under a fairer decline rule; four fixes tested together; `stock_cap` is ambiguous; one labeller, not blind to the scaffold |
