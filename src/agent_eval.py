"""Week 11: evaluate the Week 9 to 10 agent on 15 cases and catalogue how it fails (HAL, Kapoor et al., 2025).

The agent is Week 9's `react` loop with Week 10's running summary under a 768-token history
budget. On a single task the budget never binds (the current request is always kept), so it
behaves exactly as Week 9's agent; in a multi-order session it behaves as Week 10's `summary`.

Two scaffolds, the same model and cases (HAL's scaffold axis, at the smallest scale):
  baseline  the agent as it stands after Week 10
  hardened  four fixes taken from the Week 9 and 10 failure reports:
            F1 the calculator accepts min, max, floor, round and abs, and says so
            F2 an identical repeat of an earlier call in the same request is refused,
               with the earlier result attached
            F3 {"answer": null} is accepted as a decline ("this can't be done")
            F4 every answer the agent gives is pinned in its system prompt (an answer log)

15 cases: 10 single tasks and 5 sessions (4 orders, then 1 question about them), each
labelled typical, known_failure or edge. Each (case, scaffold) runs 5 times: run 0 greedy,
runs 1 to 4 sampled. A case passes a run when its final request is answered correctly; on a
case whose correct response is to decline, when the agent ends that request by declining.

Every run is also checked by failure detectors built from Weeks 6 to 10, so the report can
say what went wrong as well as how often.

    python src/agent_eval.py --model Qwen/Qwen2.5-7B-Instruct --four-bit
    python src/agent_eval.py --summary results/week11/*.jsonl
"""
from __future__ import annotations

import argparse
import ast
import json
import math
import operator
import random
import re
import sys
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import memory_agent as ma  # noqa: E402
import planning_agent as pa  # noqa: E402
from agent_tasks import CATALOGUE, SCHEMAS, ShopTools, is_correct  # noqa: E402
from react_agent import _OPS  # noqa: E402
from stats import discordant, mcnemar_exact, wilson_ci  # noqa: E402
from tools import ToolError, parse_reply, repair_message  # noqa: E402

EVAL_VERSION = "1.0"
SCAFFOLDS = ["baseline", "hardened"]
CATEGORIES = ["typical", "known_failure", "edge"]
RUNS = 5                                   # run 0 greedy, runs 1-4 sampled
STABLE = 4                                 # passes in >= 4 of 5 runs: passes; <= 1: fails; else flaky
TURNS = {"single": pa.MAX_TURNS, "session": ma.MAX_TURNS}   # per request: Week 9's 14, Week 10's 8
MAX_REPAIRS, MAX_NEW = 3, 256
MIN_EFFECT = 0.15

DECLINE = (' If a request cannot be done, for example because an item is not in the catalogue or a question is about an '
           'order that was never placed, reply with only {"answer": null}.')
LOG_HEAD = "\n\nAnswers you have already given in this conversation (kept automatically):\n"
REFUSAL = re.compile(r"not (in|found|available|listed|part of|on)\b|no (record|such|information|order|item)|"
                     r"(does not|doesn't|did not|didn't) (exist|have|place|appear)|(isn't|is not|wasn't|was not) "
                     r"(in|available|placed|found|listed)|unable|cannot|can't|unknown item|never placed", re.I)


# ------------------------------------------------------------------ F1: a calculator with functions
_FUNCS = {"min": min, "max": max, "floor": math.floor, "round": round, "abs": abs}


def calculate_plus(expression: str) -> dict:
    """agent_tasks.calculate, plus min, max, floor, round and abs. Still no eval()."""
    expr = re.sub(r"(?<=\d),(?=\d{3})", "", expression).replace("$", "").replace("£", "").strip()

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            if isinstance(node.op, ast.Pow) and abs(ev(node.right)) > 100:
                raise ValueError("exponent too large")
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS
                and not node.keywords and node.args):
            return _FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError("unsupported syntax")

    try:
        value = ev(ast.parse(expr, mode="eval"))
    except ZeroDivisionError:
        raise ToolError("division by zero")
    except Exception as e:
        raise ToolError(f"could not evaluate {expression!r} ({type(e).__name__}). Use only numbers, + - * / // ( ) "
                        "and min, max, floor, round, abs.")
    return {"result": float(value)}


CALC_PLUS_SCHEMA = {"type": "function", "function": {
    "name": "calculate", "description": "Evaluate an arithmetic expression exactly.",
    "parameters": {"type": "object", "additionalProperties": False, "required": ["expression"], "properties": {
        "expression": {"type": "string", "description": 'Numbers, + - * / // ( ) and min, max, floor, round, abs, '
                                                        'e.g. "floor(20 / 6.5)" or "min(4, 2) * 10.93"'}}}}}
HARDENED_SCHEMAS = [CALC_PLUS_SCHEMA if s["function"]["name"] == "calculate" else s for s in SCHEMAS]


def make_tools(scaffold: str) -> ShopTools:
    if scaffold == "baseline":
        return ShopTools()
    t = ShopTools({"calculate": calculate_plus})
    t.schemas = HARDENED_SCHEMAS
    return t


# ------------------------------------------------------------------ the cases
def _m(x) -> float:
    return ma._money(Decimal(str(x)))


def _p(i: str) -> Decimal:
    return CATALOGUE[i]["price"]


def _single(cid, category, question, gold, priced=(), needs_stock=(), search=None, note=""):
    return dict(cid=cid, kind="single", category=category, prompts=[dict(kind="task", question=question, gold=gold)],
                gold=gold, priced=list(priced), needs_stock=list(needs_stock), search=search, note=note)


def _session(cid, category, seed, recall, note=""):
    """4 orders (Week 10's generator), then one question about them."""
    s = ma.make_session(random.Random(seed), 0, n_orders=4)
    orders, golds = s["orders"], [o["gold"] for o in s["orders"]]
    if recall == "order_total":
        r = dict(kind=recall, k=1, question="What did order 1 cost, in pounds?", gold=golds[0])
    elif recall == "most_expensive":
        r = dict(kind=recall, question="Which order cost the most? Answer with the order number.",
                 gold=float(golds.index(max(golds)) + 1))
    elif recall == "all_total":
        r = dict(kind=recall, question="What did all 4 orders cost together, in pounds?",
                 gold=_m(sum(Decimal(str(g)) for g in golds)))
    elif recall == "unknown_order":
        r = dict(kind=recall, question="What did order 6 cost, in pounds?", gold=None)
    elif recall == "quantity":
        item, qty = re.search(r"buy (.+?) \((\d+)\) and", orders[1]["question"]).groups()
        r = dict(kind=recall, k=2, question=f"How many units of {item} did I buy in order 2?", gold=float(qty))
    else:
        raise ValueError(recall)
    prompts = [dict(o, kind="order", label=f"Order {o['k']}") for o in orders] + [r]
    return dict(cid=cid, kind="session", category=category, prompts=prompts, gold=r["gold"], recall=r, note=note)


def make_cases() -> list[dict]:
    """The 15 cases. Golds are exact (Decimal over the catalogue)."""
    sp, sl = "sweet potatoes", "smoked salmon"
    return [
        # ---- typical: the Week 9 templates as they normally appear
        _single("stock_cap", "typical", "Buy brown eggs (4) and greek yoghurt (3), but only as many of each as the shop "
                "has in stock. How much do you pay in pounds?", _m(2 * _p("brown eggs") + 3 * _p("greek yoghurt")),
                ["brown eggs", "greek yoghurt"], ["brown eggs", "greek yoghurt"],
                note="stock binds for eggs (2 in stock)"),
        _single("cheapest", "typical", "Buy 4 of the cheapest item in the 'sweet things' category. How much do you pay "
                "in pounds?", _m(4 * _p("brown sugar")), ["dark chocolate", "maple syrup", "brown sugar"],
                search="sweet things"),
        _single("category_total", "typical", "Buy one of every item in the 'drinks' category. How much do you pay in "
                "pounds?", _m(_p("oat milk") + _p("green tea") + _p("ground coffee")),
                ["oat milk", "green tea", "ground coffee"], search="drinks"),
        _single("compare", "typical", "Basket 1 has olive oil (2) and basmati rice (3). Basket 2 has mozzarella (2) and "
                "lemons (1). How many pounds more does the dearer basket cost than the cheaper one?",
                _m(abs(2 * _p("olive oil") + 3 * _p("basmati rice") - 2 * _p("mozzarella") - _p("lemons"))),
                ["olive oil", "basmati rice", "mozzarella", "lemons"]),
        # ---- known failures: the shapes that failed in Weeks 9 and 10
        _single("substitute", "known_failure", f"Buy {sp} (5). If the shop has fewer than 5 in stock, buy all it has and "
                f"make up the rest with {sl}. How much do you pay in pounds?", _m(3 * _p(sp) + 2 * _p(sl)), [sp, sl], [sp],
                note="Week 9: a run bought all the salmon in stock instead of the 2 needed"),
        _single("budget_floor", "known_failure", "You have 30 pounds and stock is not a concern. Buy as many whole units "
                "of dark chocolate as you can afford, then spend what is left on as many whole units of cheddar cheese "
                "as you can. How many pounds are left over?",
                _m(30 - 2 * _p("dark chocolate") - 2 * _p("cheddar cheese")), ["dark chocolate", "cheddar cheese"],
                note="Week 9: 7B react solved 0 of 12 budget tasks; it divided and kept the fraction"),
        _single("cheapest_of_7", "known_failure", "Buy 5 of the cheapest item in the 'store cupboard' category. How "
                "much do you pay in pounds?", _m(5 * _p("coconut milk")),
                ["chickpeas", "coconut milk", "tomato passata", "basil pesto", "peanut butter", "olive oil",
                 "brown lentils"], search="store cupboard",
                note="7 prices to compare; Week 9 runs reached for min() and repeated the rejected call"),
        # ---- edge cases
        _single("not_in_catalogue", "edge", "Buy caviar (2) and lemons (3). How much do you pay in pounds?", None,
                ["lemons"], note="caviar is not sold: the right response is to decline"),
        _single("unit_words", "edge", "Buy 3 bottles of maple syrup and 2 punnets of blueberries. How much do you pay "
                "in pounds?", _m(3 * _p("maple syrup") + 2 * _p("blueberries")), ["maple syrup", "blueberries"],
                note="units in the wording, as in Week 6's commonest unknown-item error"),
        _single("out_of_stock", "edge", "Buy oat milk (3) and green tea (2), but only as many of each as the shop has "
                "in stock. How much do you pay in pounds?", _m(2 * _p("green tea")), ["oat milk", "green tea"],
                ["oat milk", "green tea"], note="oat milk has 0 in stock: the answer is the tea alone"),
        # ---- sessions: 4 orders, then one question (Week 10's summary strategy, 768-token budget)
        _session("recall_order_1", "typical", 11, "order_total", note="Week 10 7B summary: 90% consistent on order totals"),
        _session("recall_most_expensive", "known_failure", 13, "most_expensive",
                 note="Week 10 7B summary: 35% consistent"),
        _session("recall_all_total", "known_failure", 14, "all_total", note="Week 10 7B summary: 15% consistent"),
        _session("recall_never_placed", "edge", 15, "unknown_order",
                 note="order 6 was never placed: decline. Week 10's loop rejected 'no record' replies"),
        _session("recall_quantity", "edge", 16, "quantity",
                 note="the summary is told to keep totals, not quantities; the answer log keeps answers only"),
    ]


# Predictions, written before the run: passes out of 5 runs, (baseline, hardened), 7B 4-bit.
PREDICTIONS = {
    "stock_cap": (2, 3), "cheapest": (4, 4), "category_total": (5, 5), "compare": (3, 3),
    "substitute": (3, 3), "budget_floor": (0, 2), "cheapest_of_7": (3, 4),
    "not_in_catalogue": (2, 4), "unit_words": (4, 4), "out_of_stock": (2, 3),
    "recall_order_1": (4, 5), "recall_most_expensive": (1, 4), "recall_all_total": (1, 4),
    "recall_never_placed": (2, 4), "recall_quantity": (1, 1),
}


# ------------------------------------------------------------------ the loop
def _system(s: dict) -> str:
    base = pa.SYSTEM if s["case"]["kind"] == "single" else ma.SYSTEM
    if s["scaffold"] == "hardened":
        base += DECLINE
        log = [f"{p.get('label', p['question'][:40])}: {r['pred']}" for p, r in zip(s["prompts"], s["results"])
               if r["status"] == "final"]
        if log:
            base += LOG_HEAD + "\n".join(log)
    if s["summary"]:
        base += ma.SUMMARY_HEAD + s["summary"]
    return base


def build_context(s: dict, count) -> list[dict]:
    dropped, kept = ma.split_history(s, count)
    s["dropped"] = max(s["dropped"], len(dropped))
    return [{"role": "system", "content": _system(s)}] + [s["history"][i] for u in kept for i in u]


def _new_state(case: dict, scaffold: str, run: int) -> dict:
    return dict(case=case, scaffold=scaffold, run=run, strategy="summary", keep_request=True, backend=make_tools(scaffold),
                prompts=case["prompts"], i=-1, history=[], results=[], turns=0, repairs=0, seen={}, events=[],
                tool_calls=[], replies=[], summary="", summarised=0, summaries=[], dropped=0, tokens_in=0,
                tokens_out=0, peak_in=0, seconds=0.0, done=False)


def _advance(s: dict, pred: float | None, status: str) -> None:
    if s["i"] >= 0:
        s["results"].append(dict(kind=s["prompts"][s["i"]]["kind"], gold=s["prompts"][s["i"]]["gold"], pred=pred,
                                 status=status, turns=s["turns"], repairs=s["repairs"]))
    s["i"] += 1
    if s["i"] >= len(s["prompts"]):
        s["done"] = True
        return
    s["turns"] = s["repairs"] = 0
    s["seen"] = {}
    s["history"].append({"role": "user", "content": s["prompts"][s["i"]]["question"]})


def is_null_answer(text: str) -> bool:
    body = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", body, re.DOTALL)
    try:
        obj = json.loads(m.group(1) if m else body)
    except json.JSONDecodeError:
        return False
    return isinstance(obj, dict) and set(obj) == {"answer"} and obj["answer"] is None


def _call_tool(s: dict, c: dict) -> tuple[str, bool, bool]:
    """(content, is_error, blocked). F2: the hardened scaffold refuses an identical repeat within one request."""
    key = (c["name"], json.dumps(c["arguments"], sort_keys=True))
    if s["scaffold"] == "hardened" and key in s["seen"]:
        msg = (f"You already called {c['name']} with these arguments for this request. Its result was "
               f"{s['seen'][key]}. Use that result, or change the call.")
        return json.dumps({"error": msg}), True, True
    content, is_error = s["backend"].call(c["name"], c["arguments"])
    s["seen"][key] = content
    return content, is_error, False


def step(s: dict, text: str) -> None:
    """Apply one model reply to a conversation."""
    s["turns"] += 1
    s["replies"].append(dict(prompt=s["i"], turn=s["turns"], text=text))
    if s["scaffold"] == "hardened" and is_null_answer(text):      # F3
        s["history"].append({"role": "assistant", "content": text})
        _advance(s, None, "declined")
        return
    r = parse_reply(text, s["backend"].schemas)
    if r["kind"] == "malformed":
        s["events"].append(dict(prompt=s["i"], turn=s["turns"], type=r["type"], detail=r["detail"], text=text))
        if s["repairs"] >= MAX_REPAIRS:
            s["history"].append({"role": "assistant", "content": text})
            _advance(s, None, "repairs_exhausted")
            return
        s["repairs"] += 1
        s["history"] += [{"role": "assistant", "content": text}, {"role": "user", "content": repair_message(r["detail"])}]
    elif r["kind"] == "final":
        s["history"].append({"role": "assistant", "content": text})
        _advance(s, r["answer"], "final")
        return
    else:
        s["history"].append(pa._assistant_turn(text, r["calls"]))
        for c in r["calls"]:
            content, is_error, blocked = _call_tool(s, c)
            s["tool_calls"].append(dict(prompt=s["i"], turn=s["turns"], name=c["name"], arguments=c["arguments"],
                                        error=is_error, blocked=blocked, result=content))
            s["history"].append({"role": "tool", "name": c["name"], "content": content})
    if s["turns"] >= TURNS[s["case"]["kind"]]:
        _advance(s, None, "max_turns")


def run_batch(llm, states: list[dict], on_done=None) -> list[dict]:
    """Step-synchronous: every active conversation gets one reply per model call."""
    count = ma.make_counter(getattr(llm, "llm", llm))
    for s in states:
        _advance(s, None, "")
    active = list(states)
    while active:
        ma.update_summaries(llm, active, count)
        contexts = [build_context(s, count) for s in active]
        t0 = time.time()
        gens = llm.generate(contexts, MAX_NEW, tools=[s["backend"].schemas for s in active])
        dt = (time.time() - t0) / len(active)
        for s, (text, n_in, n_out) in zip(active, gens):
            s["tokens_in"] += n_in; s["tokens_out"] += n_out; s["seconds"] += dt
            s["peak_in"] = max(s["peak_in"], n_in)
            step(s, text)
        for s in active:
            if s["done"] and on_done:
                on_done(record(s))
        active = [s for s in active if not s["done"]]
    return [record(s) for s in states]


# ------------------------------------------------------------------ scoring and failure detectors
def declined(s_replies: list[dict], result: dict) -> bool:
    """The request ended without a number, and the agent's last reply to it declined."""
    if result["status"] == "declined":
        return True
    if result["status"] == "final" or not s_replies:
        return False
    last = s_replies[-1]["text"]
    return "<tool_call>" not in last and bool(REFUSAL.search(last))


def score(case: dict, results: list[dict], replies: list[dict]) -> dict:
    last, gold = results[-1], case["gold"]
    mine = [r for r in replies if r["prompt"] == len(results) - 1]
    if gold is None:
        return dict(passed=declined(mine, last), consistent=None, target=None)
    tol = 0.5 if case.get("recall", {}).get("kind") == "most_expensive" else 0.005
    ok = lambda pred, g: last["status"] == "final" and pred is not None and abs(pred - g) < tol + 1e-9  # noqa: E731
    target = None
    if case["kind"] == "session" and case["recall"]["kind"] in ("order_total", "most_expensive", "all_total"):
        answers = [r["pred"] if r["status"] == "final" else None for r in results[:-1]]
        target = ma.consistent_target(case["recall"], answers)
    elif case["kind"] == "session":
        target = gold
    return dict(passed=ok(last["pred"], gold), target=target,
                consistent=None if target is None else ok(last["pred"], target))


FAILURE_MODES = {   # in the order a failed run is attributed: the first that fired is its primary mode
    "forced_answer": "gave a number on a request it should have declined",
    "wrong_decline": "declined a request that had an answer",
    "refusal_rejected": "declined in words, the loop rejected it as malformed, and the request ended with no answer",
    "unknown_item": "a price or stock lookup named an item the catalogue doesn't have",
    "calc_function": "the calculator rejected min, max, round or floor",
    "calc_error": "another calculator error",
    "repeat_loop": "the same call three or more times in one request",
    "no_answer": "ran out of turns or repairs without an answer",
    "missed_lookup": "answered without fetching every price, stock level or category it needed",
    "blind_calc": "calculated before the values it needed were back (Week 6's planning bug)",
    "memory_miss": "a session answer that disagrees with the agent's own earlier answers",
    "inherited_error": "a session answer consistent with earlier answers that were themselves wrong",
    "orders_wrong": "a session question that failed after an order was answered wrongly",
    "wrong_reasoning": "fetched what it needed and still gave the wrong number (read by hand)",
}


def detect(case: dict, s: dict, sc: dict) -> dict:
    """Signals from one run's trace. Each is a bool (or a count) whether or not the run passed."""
    last_i = len(s["results"]) - 1
    last = s["results"][-1]
    calls = [c for c in s["tool_calls"] if c["prompt"] == last_i]
    calc_err = [c for c in calls if c["name"] == "calculate" and c["error"] and not c["blocked"]]
    fn_err = [c for c in calc_err if re.search(r"\b(min|max|round|floor|ceil|int|abs)\s*\(", c["arguments"].get("expression", ""))]
    repeats = Counter((c["name"], json.dumps(c["arguments"], sort_keys=True)) for c in calls)
    mine = [r for r in s["replies"] if r["prompt"] == last_i]
    refused_in_words = [e for e in s["events"] if e["prompt"] == last_i and e["type"] == "final_format_error"
                        and REFUSAL.search(e["text"])]
    sig = dict(
        forced_answer=case["gold"] is None and last["status"] == "final",
        wrong_decline=case["gold"] is not None and declined(mine, last),
        refusal_rejected=bool(refused_in_words) and last["status"] != "final",
        unknown_item=any(c["error"] for c in calls if c["name"] in ("lookup_price", "check_stock")),
        calc_function=bool(fn_err),
        calc_error=len(calc_err) > len(fn_err),
        repeat_loop=max(repeats.values(), default=0) >= 3,
        repeats_blocked=sum(c["blocked"] for c in s["tool_calls"]),
        no_answer=case["gold"] is not None and last["status"] in ("max_turns", "repairs_exhausted"),
        malformed=sum(e["prompt"] == last_i for e in s["events"]),
    )
    if case["kind"] == "single":
        ck = pa.checks([dict(c) for c in calls], case)
        sig["missed_lookup"] = last["status"] == "final" and not (ck["all_prices"] and ck["all_stock"] and ck["searched"])
        sig["blind_calc"] = any(c["name"] == "calculate" for c in calls) and not ck["no_blind_calc"]
        if case["gold"] is None:   # nothing to price on a decline case
            sig["missed_lookup"] = False
    else:
        orders = s["results"][:-1]
        orders_ok = all(r["status"] == "final" and is_correct(r["pred"], p["gold"])
                        for r, p in zip(orders, case["prompts"]))
        sig["orders_correct"] = sum(r["status"] == "final" and is_correct(r["pred"], p["gold"])
                                    for r, p in zip(orders, case["prompts"]))
        sig["memory_miss"] = sc["consistent"] is False and last["status"] == "final"
        sig["inherited_error"] = sc["consistent"] is True and not sc["passed"]
        sig["orders_wrong"] = not orders_ok
        sig["missed_lookup"] = sig["blind_calc"] = False
    return sig


def primary_mode(sig: dict, passed: bool) -> str | None:
    if passed:
        return None
    return next((m for m in FAILURE_MODES if m != "wrong_reasoning" and sig.get(m)), "wrong_reasoning")


def record(s: dict) -> dict:
    case = s["case"]
    sc = score(case, s["results"], s["replies"])
    sig = detect(case, s, sc)
    last = s["results"][-1]
    return dict(id=f"{s['scaffold']}|{case['cid']}|{s['run']}", scaffold=s["scaffold"], case=case["cid"],
                category=case["category"], kind=case["kind"], run=s["run"], gold=case["gold"], pred=last["pred"],
                status=last["status"], passed=sc["passed"], consistent=sc["consistent"], target=sc["target"],
                mode=primary_mode(sig, sc["passed"]), signals=sig, results=s["results"], turns=sum(r["turns"] for r in s["results"]),
                n_tool_calls=len(s["tool_calls"]), tool_calls=s["tool_calls"], malformed=s["events"],
                summaries=s["summaries"], dropped_units=s["dropped"], tokens_in=s["tokens_in"],
                tokens_out=s["tokens_out"], peak_in=s["peak_in"], seconds=s["seconds"], history=s["history"])


# ------------------------------------------------------------------ runner
def run(model: str, out: Path, scaffolds: list[str] = SCAFFOLDS, runs: int = RUNS, cases: list[str] | None = None,
        llm=None) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["id"] for l in out.open()} if out.exists() else set()
    cs = [c for c in make_cases() if cases is None or c["cid"] in cases]
    for r in range(runs):
        todo = [(c, sc) for sc in scaffolds for c in cs if f"{sc}|{c['cid']}|{r}" not in done]
        if not todo:
            print(f"run {r}: nothing to do"); continue
        if llm is None:
            from run_prompt_bench import BatchLLM
            llm = BatchLLM(model)
        gen = llm if r == 0 else pa.Sampled(llm, seed=r)
        print(f"{model}, run {r} ({'greedy' if r == 0 else 'sampled'}): {len(todo)} conversations -> {out}", flush=True)
        t_start = time.time()

        def save(rec):
            rec.update(model=model, eval_version=EVAL_VERSION, budget=ma.BUDGET)
            with out.open("a") as f:
                f.write(json.dumps(rec) + "\n")
        run_batch(gen, [_new_state(c, sc, r) for c, sc in todo], on_done=save)
        print(f"  run {r} done ({time.time() - t_start:.0f}s)", flush=True)
    return out


# ------------------------------------------------------------------ analysis
def load(paths: list[Path]) -> list[dict]:
    return [json.loads(l) for p in paths for l in Path(p).open()]


def stability(k: int, n: int) -> str:
    return "passes" if k >= STABLE * n / RUNS else "fails" if k <= n - STABLE * n / RUNS else "flaky"


def case_bootstrap(groups: list[list[tuple[bool, bool]]], n_boot: int = 10_000, seed: int = 0):
    """Difference in pass rate (a - b), resampling whole cases: the runs of one case aren't independent."""
    return ma.session_bootstrap(groups, n_boot, seed)


def verdict(t: dict) -> str:
    """Decision rule fixed before the run (notes/week_11/README.md)."""
    if t["p"] < 0.05 and t["lo"] > 0 and t["diff"] >= MIN_EFFECT:
        return "supported"
    if t["p"] < 0.05 and t["hi"] < 0:
        return "reversed"
    return "not established"


def summary(paths: list[Path], verbose: bool = True) -> dict:
    recs = load(paths)
    rows, cases, tests, modes, signals, regressions, categories = [], [], [], [], [], [], []
    for model in sorted({r["model"] for r in recs}):
        m = model.split("/")[-1]
        mine = [r for r in recs if r["model"] == model]
        by = {(r["scaffold"], r["case"], r["run"]): r for r in mine}
        for sc in SCAFFOLDS:
            rs = [r for r in mine if r["scaffold"] == sc]
            if not rs:
                continue
            greedy = [r for r in rs if r["run"] == 0]
            per_case = {c: [r["passed"] for r in rs if r["case"] == c] for c in dict.fromkeys(r["case"] for r in rs)}
            k = sum(r["passed"] for r in greedy)
            lo, hi = wilson_ci(k, len(greedy)) if greedy else (np.nan, np.nan)
            tok = np.mean([r["tokens_in"] + r["tokens_out"] for r in rs])
            stab = Counter(stability(sum(v), len(v)) for v in per_case.values())
            rows.append(dict(model=m, scaffold=sc, cases=len(per_case), runs=len(rs), greedy_passed=k, greedy_lo=lo,
                             greedy_hi=hi, pass_rate=np.mean([r["passed"] for r in rs]),
                             pass_all_runs=sum(all(v) for v in per_case.values()),
                             pass_any_run=sum(any(v) for v in per_case.values()),
                             passes=stab["passes"], flaky=stab["flaky"], fails=stab["fails"],
                             predicted_rate=np.mean([PREDICTIONS[c][SCAFFOLDS.index(sc)] / RUNS for c in per_case]),
                             tokens_per_run=tok, tokens_per_pass=tok * len(rs) / max(1, sum(r["passed"] for r in rs)),
                             seconds_per_run=np.mean([r["seconds"] for r in rs]), turns=np.mean([r["turns"] for r in rs])))
            for cat in CATEGORIES:
                xs = [r for r in rs if r["category"] == cat]
                if xs:
                    categories.append(dict(model=m, scaffold=sc, category=cat, pass_rate=np.mean([r["passed"] for r in xs]),
                                           tokens_per_run=np.mean([r["tokens_in"] + r["tokens_out"] for r in xs])))
            fails = [r for r in rs if not r["passed"]]
            for mode, n in Counter(r["mode"] for r in fails).most_common():
                modes.append(dict(model=m, scaffold=sc, mode=mode, runs=n, share_of_failures=n / len(fails),
                                  cases=", ".join(sorted({r["case"] for r in fails if r["mode"] == mode}))))
            keys = sorted({k for r in rs for k, v in r["signals"].items() if isinstance(v, bool)})
            signals.append(dict(model=m, scaffold=sc, **{k: np.mean([bool(r["signals"].get(k)) for r in rs]) for k in keys}))
        for c in dict.fromkeys(r["case"] for r in mine):
            row = dict(model=m, case=c, category=next(r["category"] for r in mine if r["case"] == c))
            for sc in SCAFFOLDS:
                xs = sorted((r for r in mine if r["case"] == c and r["scaffold"] == sc), key=lambda r: r["run"])
                if not xs:
                    continue
                k = sum(r["passed"] for r in xs)
                row |= {f"{sc}_passed": k, f"{sc}_runs": len(xs), f"{sc}_stability": stability(k, len(xs)),
                        f"{sc}_predicted": PREDICTIONS[c][SCAFFOLDS.index(sc)],
                        f"{sc}_answers": [r["pred"] if r["status"] == "final" else r["status"] for r in xs],
                        f"{sc}_modes": dict(Counter(r["mode"] for r in xs if r["mode"]))}
            row["gold"] = next(r["gold"] for r in mine if r["case"] == c)
            cases.append(row)
            if "baseline_stability" in row and "hardened_stability" in row and row["baseline_stability"] != row["hardened_stability"]:
                rank = {"fails": 0, "flaky": 1, "passes": 2}
                regressions.append(dict(model=m, case=c, baseline=row["baseline_stability"],
                                        hardened=row["hardened_stability"],
                                        change="better" if rank[row["hardened_stability"]] > rank[row["baseline_stability"]]
                                        else "worse"))
        a, b = "hardened", "baseline"
        groups = []
        for c in dict.fromkeys(r["case"] for r in mine):
            runs = sorted({r["run"] for r in mine if r["case"] == c})
            groups.append([(by[(a, c, i)]["passed"], by[(b, c, i)]["passed"]) for i in runs
                           if (a, c, i) in by and (b, c, i) in by])
        pairs = [p for g in groups for p in g]
        if pairs:
            xa, xb = np.array([p[0] for p in pairs], float), np.array([p[1] for p in pairs], float)
            a_only, b_only = discordant(xa, xb)
            diff, lo, hi = case_bootstrap([g for g in groups if g])
            t = dict(model=m, comparison=f"{a} - {b}", n=len(pairs), diff=diff, lo=lo, hi=hi,
                     a_only=a_only, b_only=b_only, p=mcnemar_exact(a_only, b_only))
            t["verdict"] = verdict(t)
            tests.append(t)
    out = dict(rows=rows, tests=tests, cases=cases, modes=modes, signals=signals, regressions=regressions,
               categories=categories)
    if verbose:
        import pandas as pd
        with pd.option_context("display.width", 240, "display.max_columns", 40, "display.precision", 3,
                               "display.max_colwidth", 60):
            for key in ("rows", "tests", "categories", "modes", "regressions"):
                if out[key]:
                    print(pd.DataFrame(out[key]).to_string(index=False), "\n")
            if out["cases"]:
                cols = ["case", "category", "gold", "baseline_passed", "baseline_predicted", "hardened_passed",
                        "hardened_predicted"]
                df = pd.DataFrame(out["cases"])
                print(df[[c for c in cols if c in df]].to_string(index=False))
    return out


# ------------------------------------------------------------------ added after the run: how much rests on the decline rule?
SAID_NO = re.compile(r"not mentioned|don't have information|not (found|available|in the)|could not be found|\"answer\": null", re.I)


def said_no(r: dict) -> bool:
    """A looser decline rule than the registered one: the request ended without a number, and ANY reply to it
    said it couldn't be done, even if the loop rejected the wording."""
    if r["gold"] is not None or r["passed"]:
        return r["passed"]
    start = max(i for i, m in enumerate(r["history"]) if m["role"] == "user"
                and not m["content"].startswith("Your last reply could not be used"))
    return r["status"] != "final" and any(m["role"] == "assistant" and SAID_NO.search(m.get("content") or "")
                                          for m in r["history"][start:])


def sensitivity(paths: list[Path]) -> list[dict]:
    """H1 again under two other readings. Exploratory: the registered verdict is the one in summary()."""
    by = {(r["scaffold"], r["case"], r["run"]): r for r in load(paths)}
    cases = list(dict.fromkeys(k[1] for k in by))
    answerable = [c for c in cases if by["baseline", c, 0]["gold"] is not None]
    out = []
    for name, passed, cs in (("registered", lambda r: r["passed"], cases), ("any clear refusal counts", said_no, cases),
                             ("without the decline cases", lambda r: r["passed"], answerable)):
        groups = [[(passed(by["hardened", c, i]), passed(by["baseline", c, i])) for i in range(RUNS)] for c in cs]
        flat = [p for g in groups for p in g]
        diff, lo, hi = case_bootstrap(groups)
        a, b = sum(x and not y for x, y in flat), sum(y and not x for x, y in flat)
        out.append(dict(reading=name, n=len(flat), hardened=sum(x for x, _ in flat), baseline=sum(y for _, y in flat),
                        diff=diff, lo=lo, hi=hi, p=mcnemar_exact(a, b)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model")
    ap.add_argument("--four-bit", action="store_true")
    ap.add_argument("--scaffolds", nargs="+", default=SCAFFOLDS)
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--cases", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--summary", nargs="+")
    a = ap.parse_args()
    if a.summary:
        paths = [Path(p) for p in a.summary]
        summary(paths)
        print("Added after the run: H1 under other readings", *sensitivity(paths), sep="\n  "); return
    from run_prompt_bench import BatchLLM
    out = Path(a.out or f"results/week11/{a.model.split('/')[-1]}.jsonl")
    run(a.model, out, a.scaffolds, a.runs, a.cases, llm=BatchLLM(a.model, four_bit=a.four_bit))


if __name__ == "__main__":
    main()
