# Results

**Summary figures:** [`figures/`](figures/), rebuilt by `uv run python src/figures.py`.

| Folder | Contents |
|---|---|
| [`week1/`](week1/) | Week 1 charts |
| [`week2/`](week2/) | `icl_runs.jsonl` (140 few-shot configurations), `passkey.json`, charts |
| [`week3/`](week3/) | One file per model (0.5B, 1.5B, 3B): 4 modes × 30 problems each, with trajectories |
| [`week4/`](week4/) | `claim_audit.json`, `power_table.json`, charts; `calibration_v1/` and `calibration_v2/` (difficulty calibration); `test/` (pre-registered test, once run) |
| [`week5/`](week5/) | One file per model: 5 strategies × 400 GSM8K problems, with every output |
| [`week6/`](week6/) | One file per model: 200 shopping problems × 2 routes (direct, MCP), with full transcripts; `dev/` (12-problem setup check) |
| [`week7/`](week7/) | One file per model: 200 questions × 9 retrieval conditions, with outputs and retrieved chunk ids; `retrieval.json` (retrieval-only sweep); `dev/` (24-question gate) |
| [`week8/`](week8/) | One file per model: 45 cases × 6 runs with every output and check; `judge.jsonl`; `scorecard.json` (regression baseline) |
| [`week9/`](week9/) | One file per model: 72 tasks × 3 architectures (react, plan, tot) with every message, tool call, plan, candidate plan and vote; `dev/` (12-task gate) |
| [`week10/`](week10/) | One file per model: 20 sessions × 4 context strategies with every message, order, recall, summary and note |
| [`week11/`](week11/) | One file: 15 cases × 2 scaffolds × 5 runs with every message, tool call and failure signal; `hand_read.json`, the cause of each failed run |

## Agent run format (JSONL, one episode per line)

`id` (`mode|problem`), `model`, `mode` (direct, cot, act, react), `pid`, `template`, `split`, `level`, `gold`, `answer`, `correct`, `status`, `steps`, `tool_calls`, `tokens_in`, `tokens_out`, `seconds`, `trajectory`, `observations`.

## Few-shot run format (`week2/icl_runs.jsonl`)

`id`, `exp`, `fmt`, `k`, `seed`, `acc`, `acc_cal`, `pos_rate`, `label_mass`, `prefix_tokens`, and per-review `logp` and `cf_logp` for recomputing any metric.

## Prompt run format (`week5/*.jsonl`)

`id` (`strategy|problem`), `model`, `strategy`, `library_version`, `pid`, `gold`, `output`, `pred_strict`, `pred_lenient`, `format_ok`, `correct`, `correct_lenient`, `tokens_in`, `tokens_out`, `seconds`.

## Agent architecture run format (`week9/*.jsonl`)

`id` (`arch|task`), `model`, `arch`, `tid`, `split`, `template`, `question`, `gold`, `pred`, `correct`, `status`, `checks` (process checks), `min_calls`, `turns`, `repairs`, `malformed`, `n_tool_calls`, `tool_errors`, `tool_calls` (turn, name, arguments, error, result), `plan`, `plan_coverage`, `candidates`, `candidate_coverage`, `vote`, `vote_raw`, `tokens_in`, `tokens_out`, `seconds`, `messages`, `tasks_version`, `agent_version`.

## Memory session format (`week10/*.jsonl`)

`id` (`strategy|session`), `model`, `strategy`, `sid`, `split`, `orders` (k, gold, pred, status, turns, repairs, correct), `recalls` (kind, k, gold, pred, status, correct, target, consistent), `tokens_in`, `tokens_out`, `peak_in`, `seconds`, `dropped_units`, `summaries`, `notes`, `saves`, `searches`, `malformed`, `tool_errors`, `history`, `memory_version`, `budget`.

## Agent evaluation format (`week11/*.jsonl`)

`id` (`scaffold|case|run`), `model`, `scaffold`, `case`, `category`, `kind`, `run` (0 is greedy), `gold` (null when the right response is to decline), `pred`, `status`, `passed`, `consistent`, `target`, `mode` (first detector that fired), `signals`, `results` (one per request), `turns`, `tool_calls`, `malformed`, `summaries`, `tokens_in`, `tokens_out`, `peak_in`, `seconds`, `history`, `eval_version`, `budget`.
