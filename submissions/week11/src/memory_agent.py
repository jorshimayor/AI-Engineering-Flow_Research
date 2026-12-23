"""Week 10: context and memory management for a longer task (MemGPT, Packer et al., 2023).

A session is one customer placing 8 orders in a row with the Week 9 agent (react loop, four
tools), then asking 3 questions about earlier orders:
  order_total     what did order 1 (or 2) cost?
  most_expensive  which order cost the most? (an order number)
  all_total       what did all 8 orders cost together?

A whole session runs to about 3,000 tokens of history. Four ways to manage it, with the
history (everything after the system prompt) held to BUDGET tokens unless stated:
  full     no limit: every message stays (the reference, and the cost ceiling)
  window   keep the most recent messages that fit; older ones are dropped
  summary  window, plus a running summary: before messages are dropped the model folds them
           into a short summary that stays in the system prompt (MemGPT's recursive summary)
  memory   window, plus two memory tools: save_note(text) and search_notes(query), stored
           outside the context (MemGPT's archival memory). The prompt asks the agent to save
           each order's total before answering it

The message that asked the current question is always kept. Tool results stay with the call
that produced them. The system prompt and tool schemas are outside the budget.

Recall is scored two ways: against the true answer, and against the agent's own earlier
answers ("consistent"). Consistency separates memory from arithmetic: an agent that got
order 1 wrong but remembers what it said is still remembering.

    python src/memory_agent.py --model Qwen/Qwen2.5-3B-Instruct
    python src/memory_agent.py --summary results/week10/*.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from agent_tasks import CATALOGUE, ShopTools, is_correct  # noqa: E402
from stats import discordant, holm, mcnemar_exact, wilson_ci  # noqa: E402
from tools import ToolError, parse_reply, repair_message  # noqa: E402

MEMORY_VERSION = "1.0"
STRATEGIES = ["full", "window", "summary", "memory"]
BUDGET = 768                    # history tokens kept by window, summary and memory
N_SESSIONS, N_ORDERS = 20, 8
MAX_TURNS, MAX_REPAIRS, MAX_NEW, SUMMARY_NEW = 8, 3, 256, 160
RECALLS = ["order_total", "most_expensive", "all_total"]
REPAIR_PREFIX = "Your last reply could not be used"   # tools.repair_message

SYSTEM = ("You are a shopping assistant serving one customer who places several orders in a row. You do not know any "
          "prices: use the tools. Use calculate for every arithmetic step, and call a tool only when you already have "
          "every value it needs. Use item names exactly as the catalogue gives them. Money is in pounds, rounded to 2 "
          'decimal places. When you have the answer to the current request, reply with only the JSON object '
          '{"answer": <number>} and nothing else.')
MEMORY_NOTE = ("\n\nYour context is limited: older messages are removed as the conversation grows. You have two memory "
               "tools whose contents are never removed. Before you give the answer to each order, save its number and "
               'total with save_note, for example "order 3 total 12.40". To answer a question about earlier orders, '
               "use search_notes first.")
SUMMARY_HEAD = "\n\nSummary of the earlier conversation (older messages have been removed):\n"
SUMMARISE = ("You keep a short running summary of a shopping conversation whose older messages are being removed.\n\n"
             "Summary so far:\n{summary}\n\nMessages being removed:\n{messages}\n\nWrite the updated summary in at most "
             "80 words. Keep every order number and the total the assistant gave for it. Reply with only the summary.")
NOTE_SCHEMAS = [
    {"type": "function", "function": {"name": "save_note", "description": "Save a note to long-term memory. Notes are never removed.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["text"],
                    "properties": {"text": {"type": "string", "description": 'e.g. "order 3 total 12.40"'}}}}},
    {"type": "function", "function": {"name": "search_notes", "description": "Search long-term memory. Returns the notes that match.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["query"],
                    "properties": {"query": {"type": "string", "description": 'Words or numbers to look for, e.g. "order 3", or "all"'}}}}},
]


# ------------------------------------------------------------------ sessions
def _money(x: Decimal) -> float:
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def make_session(rng: random.Random, sid: int, n_orders: int = N_ORDERS) -> dict:
    while True:
        orders = []
        for k in range(1, n_orders + 1):
            a, b = rng.sample(list(CATALOGUE), 2)
            qa, qb = rng.randint(2, 6), rng.randint(2, 6)
            orders.append(dict(k=k, items=[a, b], question=f"Order {k}: buy {a} ({qa}) and {b} ({qb}). "
                               "What does this order cost in pounds?",
                               gold=_money(qa * CATALOGUE[a]["price"] + qb * CATALOGUE[b]["price"])))
        golds = [o["gold"] for o in orders]
        if golds.count(max(golds)) == 1:
            break
    k = rng.choice([1, 2])
    recalls = [
        dict(kind="order_total", k=k, question=f"What did order {k} cost, in pounds?", gold=golds[k - 1]),
        dict(kind="most_expensive", question="Which order cost the most? Answer with the order number.",
             gold=float(golds.index(max(golds)) + 1)),
        dict(kind="all_total", question=f"What did all {n_orders} orders cost together, in pounds?",
             gold=_money(sum(Decimal(str(g)) for g in golds))),
    ]
    return dict(sid=sid, orders=orders, recalls=recalls)


def make_sessions(split: str = "test", n: int = N_SESSIONS, n_orders: int = N_ORDERS) -> list[dict]:
    rng = random.Random(1000 if split == "dev" else 10)
    return [dict(make_session(rng, i, n_orders), split=split) for i in range(n)]


def consistent_target(recall: dict, answers: list[float | None]) -> float | None:
    """What the agent should say if it remembers its own answers (None if it gave no answer to a needed order)."""
    if recall["kind"] == "order_total":
        return answers[recall["k"] - 1]
    if any(a is None for a in answers):
        return None
    if recall["kind"] == "most_expensive":
        return float(answers.index(max(answers)) + 1) if answers.count(max(answers)) == 1 else None
    return _money(sum(Decimal(str(a)) for a in answers))


# ------------------------------------------------------------------ memory tools
def note_functions(notes: list[str]) -> dict:
    def save_note(text: str) -> dict:
        if not text.strip():
            raise ToolError("The note is empty.")
        notes.append(text.strip())
        return {"saved": text.strip(), "notes": len(notes)}

    def tokens(text: str) -> set[str]:   # whole words and numbers, so "12" never matches "12.40"
        return set(re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower()))

    def search_notes(query: str) -> dict:
        words = tokens(query) - {"all", "the", "order", "orders", "total", "note", "notes"}
        hits = [n for n in notes if words & tokens(n)]
        return {"notes": (hits or notes)[-20:], "matched": bool(hits)}
    return {"save_note": save_note, "search_notes": search_notes}


# ------------------------------------------------------------------ context
def units(history: list[dict]) -> list[list[int]]:
    """Group message indices so a tool result never loses the call that produced it."""
    out: list[list[int]] = []
    for i, m in enumerate(history):
        if m["role"] == "tool" and out:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def msg_text(m: dict) -> str:
    calls = " ".join(f"{c['function']['name']}({json.dumps(c['function']['arguments'])})" for c in m.get("tool_calls", []))
    return f"{m['role']}{' ' + m['name'] if m.get('name') else ''}: {m['content']} {calls}".strip()


def make_counter(llm):
    tok = getattr(llm, "tok", None)
    if tok is None:
        return lambda m: int(len(msg_text(m).split()) * 1.3) + 4
    return lambda m: len(tok.encode(msg_text(m), add_special_tokens=False)) + 4


def split_history(s: dict, count) -> tuple[list[list[int]], list[list[int]]]:
    """(dropped units, kept units) under the budget. The current request onward is always kept.
    Week 11 sets s["keep_request"], so a repair message never counts as the current request."""
    us = units(s["history"])

    def request(m):
        return m["role"] == "user" and not (s.get("keep_request") and m["content"].startswith(REPAIR_PREFIX))
    last_user = max(j for j, u in enumerate(us) if request(s["history"][u[0]]))
    keep_from, used = last_user, sum(count(s["history"][i]) for u in us[last_user:] for i in u)
    for j in range(last_user - 1, -1, -1):
        cost = sum(count(s["history"][i]) for i in us[j])
        if used + cost > BUDGET:
            break
        used, keep_from = used + cost, j
    while keep_from < last_user and s["history"][us[keep_from][0]]["role"] != "user":
        keep_from += 1           # start the kept part at a request, never halfway through an exchange
    return us[:keep_from], us[keep_from:]


def build_context(s: dict, count) -> list[dict]:
    system = SYSTEM + (MEMORY_NOTE if s["strategy"] == "memory" else "")
    if s["strategy"] == "summary" and s["summary"]:
        system += SUMMARY_HEAD + s["summary"]
    if s["strategy"] == "full":
        return [{"role": "system", "content": system}] + s["history"]
    dropped, kept = split_history(s, count)
    s["dropped"] = max(s["dropped"], len(dropped))
    return [{"role": "system", "content": system}] + [s["history"][i] for u in kept for i in u]


def update_summaries(llm, states: list[dict], count) -> None:
    """Before a summary-strategy session drops messages it hasn't summarised yet, fold them into the summary."""
    need = []
    for s in states:
        if s["strategy"] != "summary":
            continue
        dropped, _ = split_history(s, count)
        if len(dropped) > s["summarised"]:
            need.append((s, dropped[s["summarised"]:], len(dropped)))
    if not need:
        return
    prompts = [[{"role": "user", "content": SUMMARISE.format(
        summary=s["summary"] or "(none yet)", messages="\n".join(msg_text(s["history"][i]) for u in new for i in u))}]
        for s, new, _ in need]
    t0 = time.time()
    gens = llm.generate(prompts, SUMMARY_NEW)
    for (s, _, n_dropped), (text, n_in, n_out) in zip(need, gens):
        s["summary"], s["summarised"] = text.strip(), n_dropped
        s["summaries"].append(s["summary"])
        s["tokens_in"] += n_in; s["tokens_out"] += n_out; s["seconds"] += (time.time() - t0) / len(need)


# ------------------------------------------------------------------ the session loop
def _new_state(session: dict, strategy: str) -> dict:
    notes: list[str] = []
    backend = ShopTools(note_functions(notes), NOTE_SCHEMAS) if strategy == "memory" else ShopTools()
    prompts = [dict(o, kind="order") for o in session["orders"]] + session["recalls"]
    return dict(session=session, strategy=strategy, backend=backend, notes=notes, prompts=prompts, i=-1,
                history=[], results=[], turns=0, repairs=0, events=[], tool_calls=[], summary="", summarised=0,
                summaries=[], dropped=0, tokens_in=0, tokens_out=0, peak_in=0, seconds=0.0, done=False)


def _advance(s: dict, pred: float | None, status: str) -> None:
    if s["i"] >= 0:
        p = s["prompts"][s["i"]]
        s["results"].append(dict(kind=p["kind"], k=p.get("k"), gold=p["gold"], pred=pred, status=status,
                                 turns=s["turns"], repairs=s["repairs"]))
    s["i"] += 1
    if s["i"] >= len(s["prompts"]):
        s["done"] = True
        return
    s["turns"] = s["repairs"] = 0
    s["history"].append({"role": "user", "content": s["prompts"][s["i"]]["question"]})


def run_sessions(llm, sessions: list[dict], strategy: str, on_done=None) -> list[dict]:
    count = make_counter(llm)
    states = [_new_state(x, strategy) for x in sessions]
    for s in states:
        _advance(s, None, "")
    active = list(states)
    while active:
        update_summaries(llm, active, count)
        contexts = [build_context(s, count) for s in active]
        t0 = time.time()
        gens = llm.generate(contexts, MAX_NEW, tools=active[0]["backend"].schemas)
        dt = (time.time() - t0) / len(active)
        for s, (text, n_in, n_out) in zip(active, gens):
            s["turns"] += 1; s["tokens_in"] += n_in; s["tokens_out"] += n_out; s["seconds"] += dt
            s["peak_in"] = max(s["peak_in"], n_in)
            r = parse_reply(text, s["backend"].schemas)
            if r["kind"] == "malformed":
                s["events"].append(dict(prompt=s["i"], turn=s["turns"], type=r["type"]))
                if s["repairs"] >= MAX_REPAIRS:
                    s["history"].append({"role": "assistant", "content": text})
                    _advance(s, None, "repairs_exhausted"); continue
                s["repairs"] += 1
                s["history"] += [{"role": "assistant", "content": text}, {"role": "user", "content": repair_message(r["detail"])}]
            elif r["kind"] == "final":
                s["history"].append({"role": "assistant", "content": text})
                _advance(s, r["answer"], "final"); continue
            else:
                s["history"].append({"role": "assistant", "content": text.split("<tool_call>")[0].strip(),
                                     "tool_calls": [{"type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
                                                    for c in r["calls"]]})
                for c in r["calls"]:
                    content, is_error = s["backend"].call(c["name"], c["arguments"])
                    s["tool_calls"].append(dict(prompt=s["i"], name=c["name"], arguments=c["arguments"], error=is_error))
                    s["history"].append({"role": "tool", "name": c["name"], "content": content})
            if s["turns"] >= MAX_TURNS:
                _advance(s, None, "max_turns")
        for s in active:
            if s["done"] and on_done:
                on_done(record(s))
        active = [s for s in active if not s["done"]]
    return [record(s) for s in states]


def record(s: dict) -> dict:
    sess = s["session"]
    orders = [r for r in s["results"] if r["kind"] == "order"]
    answers = [r["pred"] for r in orders]
    for r in orders:
        r["correct"] = r["status"] == "final" and is_correct(r["pred"], r["gold"])
    recalls = []
    for r, spec in zip([r for r in s["results"] if r["kind"] != "order"], sess["recalls"]):
        target = consistent_target(spec, answers)
        tol = 0.5 if r["kind"] == "most_expensive" else 0.005
        recalls.append(dict(r, correct=r["status"] == "final" and r["pred"] is not None and abs(r["pred"] - r["gold"]) < tol,
                            target=target, consistent=None if target is None else
                            (r["status"] == "final" and r["pred"] is not None and abs(r["pred"] - target) < tol)))
    names = Counter(c["name"] for c in s["tool_calls"])
    return dict(id=f"{s['strategy']}|{sess['sid']}", strategy=s["strategy"], sid=sess["sid"], split=sess["split"],
                orders=orders, recalls=recalls, tokens_in=s["tokens_in"], tokens_out=s["tokens_out"], peak_in=s["peak_in"],
                seconds=s["seconds"], dropped_units=s["dropped"], summaries=s["summaries"], notes=s["notes"],
                saves=names["save_note"], searches=names["search_notes"], malformed=s["events"],
                tool_errors=sum(c["error"] for c in s["tool_calls"]), history=s["history"])


# ------------------------------------------------------------------ runner
def run(model: str, out: Path, strategies: list[str] = STRATEGIES, split: str = "test", n: int = N_SESSIONS,
        llm=None) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["id"] for l in out.open()} if out.exists() else set()
    sessions = make_sessions(split, n)
    for strategy in strategies:
        todo = [x for x in sessions if f"{strategy}|{x['sid']}" not in done]
        if not todo:
            print(f"{strategy}: nothing to do"); continue
        if llm is None:
            from run_prompt_bench import BatchLLM
            llm = BatchLLM(model)
        print(f"{model}, {strategy}: {len(todo)} sessions -> {out}", flush=True)
        t_start = time.time()

        def save(rec):
            rec.update(model=model, memory_version=MEMORY_VERSION, budget=BUDGET)
            with out.open("a") as f:
                f.write(json.dumps(rec) + "\n")
        run_sessions(llm, todo, strategy, on_done=save)
        print(f"  {strategy} done ({time.time() - t_start:.0f}s)", flush=True)
    return out


# ------------------------------------------------------------------ analysis
COMPARISONS = [("memory", "window"), ("summary", "window")]   # H1, H2
MIN_EFFECT = 0.20


def load(paths: list[Path]) -> dict:
    by: dict = {}
    for p in paths:
        for line in Path(p).open():
            r = json.loads(line)
            by.setdefault(r["model"].split("/")[-1], {}).setdefault(r["strategy"], {})[r["sid"]] = r
    return by


def verdict(t: dict) -> str:
    """Decision rule fixed before the run (notes/week_10/README.md)."""
    if t["p_holm"] < 0.05 and t["lo"] > 0 and t["diff"] >= MIN_EFFECT:
        return "supported"
    if t["p_holm"] < 0.05 and t["hi"] < 0:
        return "reversed"
    return "not established"


def paired_recalls(a: dict, b: dict) -> list[list[tuple[bool, bool]]]:
    """Per session, the (a, b) consistency of each recall question both strategies can be scored on.
    A recall is left out when either strategy never answered an order it depends on."""
    out = []
    for sid in sorted(set(a) & set(b)):
        out.append([(x["consistent"], y["consistent"]) for x, y in zip(a[sid]["recalls"], b[sid]["recalls"])
                    if x["consistent"] is not None and y["consistent"] is not None])
    return out


def session_bootstrap(groups: list[list[tuple[bool, bool]]], n_boot: int = 10_000,
                      seed: int = 0) -> tuple[float, float, float]:
    """Difference in recall rate (a - b), with a CI that resamples sessions (recalls in a session aren't independent)."""
    rng = np.random.default_rng(seed)

    def diff(idx):
        pairs = [p for i in idx for p in groups[i]]
        return np.mean([x - y for x, y in pairs]) if pairs else 0.0
    boots = [diff(rng.integers(0, len(groups), len(groups))) for _ in range(n_boot)]
    lo, hi = np.quantile(boots, [0.025, 0.975])
    return float(diff(range(len(groups)))), float(lo), float(hi)


def summary(paths: list[Path], verbose: bool = True) -> dict:
    by = load(paths)
    rows, tests, positions, kinds = [], [], [], []
    for model, strat in by.items():
        for st in STRATEGIES:
            recs = list(strat.get(st, {}).values())
            if not recs:
                continue
            orders = [o for r in recs for o in r["orders"]]
            rec = [x for r in recs for x in r["recalls"]]
            cons = [x["consistent"] for x in rec if x["consistent"] is not None]
            k = sum(x["correct"] for x in rec)
            lo, hi = wilson_ci(sum(cons), len(cons)) if cons else (np.nan, np.nan)
            rows.append(dict(model=model, strategy=st, sessions=len(recs),
                             order_accuracy=np.mean([o["correct"] for o in orders]),
                             orders_answered=np.mean([o["status"] == "final" for o in orders]),
                             recall_correct=k / len(rec), recall_consistent=np.mean(cons) if cons else np.nan,
                             consistent_lo=lo, consistent_hi=hi, consistent_n=len(cons),
                             tokens_per_session=np.mean([r["tokens_in"] + r["tokens_out"] for r in recs]),
                             peak_prompt=np.mean([r["peak_in"] for r in recs]), seconds=np.mean([r["seconds"] for r in recs]),
                             saves=np.mean([r["saves"] for r in recs]), searches=np.mean([r["searches"] for r in recs])))
            for pos in range(1, N_ORDERS + 1):
                positions.append(dict(model=model, strategy=st, order=pos,
                                      accuracy=np.mean([o["correct"] for o in orders if o["k"] == pos] or [np.nan])))
            for kind in RECALLS:
                xs = [x for x in rec if x["kind"] == kind]
                cs = [x["consistent"] for x in xs if x["consistent"] is not None]
                kinds.append(dict(model=model, strategy=st, kind=kind, correct=np.mean([x["correct"] for x in xs]),
                                  consistent=np.mean(cs) if cs else np.nan, n_consistent=len(cs)))
        for a, b in COMPARISONS:
            if a not in strat or b not in strat:
                continue
            groups = paired_recalls(strat[a], strat[b])
            pairs = [p for g in groups for p in g]
            xa, xb = np.array([p[0] for p in pairs], float), np.array([p[1] for p in pairs], float)
            a_only, b_only = discordant(xa, xb)
            diff, lo, hi = session_bootstrap(groups)
            tests.append(dict(model=model, comparison=f"{a} - {b}", n=len(pairs), diff=diff, lo=lo, hi=hi,
                              a_only=a_only, b_only=b_only, p=mcnemar_exact(a_only, b_only)))
    for t, adj in zip(tests, holm([t["p"] for t in tests])):
        t["p_holm"] = adj
        t["verdict"] = verdict(t)
    out = dict(rows=rows, tests=tests, positions=positions, kinds=kinds)
    if verbose:
        import pandas as pd
        with pd.option_context("display.width", 220, "display.max_columns", 30, "display.precision", 3):
            for key in ("rows", "tests", "kinds"):
                if out[key]:
                    print(pd.DataFrame(out[key]).to_string(index=False), "\n")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model")
    ap.add_argument("--strategies", nargs="+", default=STRATEGIES)
    ap.add_argument("--split", default="test")
    ap.add_argument("--n", type=int, default=N_SESSIONS)
    ap.add_argument("--out")
    ap.add_argument("--summary", nargs="+")
    a = ap.parse_args()
    if a.summary:
        summary([Path(p) for p in a.summary]); return
    out = Path(a.out or f"results/week10/{'dev/' if a.split == 'dev' else ''}{a.model.split('/')[-1]}.jsonl")
    run(a.model, out, a.strategies, a.split, a.n)


if __name__ == "__main__":
    main()
