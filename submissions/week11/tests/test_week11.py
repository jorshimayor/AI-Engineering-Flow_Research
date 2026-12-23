"""Week 11 checks that need no model: the cases and their gold answers, the hardened calculator,
the repeat breaker, declines, the answer log, the failure detectors, and a full run of every
case under both scaffolds, driven by a scripted fake agent.

    uv run python tests/test_week11.py
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_eval as ae  # noqa: E402
import memory_agent as ma  # noqa: E402
from agent_tasks import CATALOGUE  # noqa: E402
from tools import ToolError  # noqa: E402
from test_week10 import TOTAL, FakeAgent as SessionFake, _call  # noqa: E402

CASES = {c["cid"]: c for c in ae.make_cases()}


def test_cases():
    assert len(CASES) == 15 and set(CASES) == set(ae.PREDICTIONS)
    assert sum(c["kind"] == "single" for c in CASES.values()) == 10
    assert {c["category"] for c in CASES.values()} == set(ae.CATEGORIES)
    g = {k: c["gold"] for k, c in CASES.items()}
    assert g["stock_cap"] == 53.36 and g["cheapest"] == 8.04 and g["category_total"] == 30.23
    assert g["compare"] == 4.64 and g["substitute"] == 23.19 and g["budget_floor"] == 1.22
    assert g["cheapest_of_7"] == 3.40 and g["not_in_catalogue"] is None and g["unit_words"] == 32.75
    assert g["out_of_stock"] == 25.50 and g["recall_never_placed"] is None
    assert CATALOGUE["oat milk"]["stock"] == 0 and CATALOGUE["brown eggs"]["stock"] == 2
    for c in CASES.values():
        if c["kind"] == "session":
            orders = c["prompts"][:-1]
            assert len(orders) == 4 and all(o["question"].startswith(f"Order {o['k']}:") for o in orders)
    s = CASES["recall_all_total"]
    assert abs(s["gold"] - sum(o["gold"] for o in s["prompts"][:-1])) < 0.006
    q = CASES["recall_quantity"]
    assert f"({int(q['gold'])})" in q["prompts"][1]["question"]
    print("cases ok:", ", ".join(f"{k} {v}" for k, v in g.items()))


def test_calculator():
    assert ae.calculate_plus("min(4, 2) * 10.93")["result"] == 21.86
    assert ae.calculate_plus("floor(30 / 11.84)")["result"] == 2
    assert ae.calculate_plus("round(2.345 * 2, 2)")["result"] == 4.69
    assert ae.calculate_plus("max(1, 2, 3) - abs(-1) + 7 // 2")["result"] == 5
    for bad in ("__import__('os')", "open('x')", "min()", "x + 1", "min(1, key=2)"):
        try:
            ae.calculate_plus(bad)
            raise AssertionError(bad)
        except ToolError as e:
            assert "min, max, floor" in str(e)
    base, hard = ae.make_tools("baseline"), ae.make_tools("hardened")
    assert base.call("calculate", {"expression": "min(1, 2)"})[1] is True
    assert hard.call("calculate", {"expression": "min(1, 2)"}) == ('{"result": 1.0}', False)
    desc = {t: next(s for s in x.schemas if s["function"]["name"] == "calculate")["function"]["parameters"]
            ["properties"]["expression"]["description"] for t, x in (("b", base), ("h", hard))}
    assert "min" not in desc["b"] and "min" in desc["h"] and len(hard.schemas) == len(base.schemas) == 4
    print("calculator ok: min, max, floor, round, abs and nothing else")


def test_declines_and_refusals():
    assert ae.is_null_answer('{"answer": null}') and ae.is_null_answer('```json\n{"answer": null}\n```')
    assert not ae.is_null_answer('{"answer": 3}') and not ae.is_null_answer("null")
    assert ae.REFUSAL.search("Caviar is not in the catalogue, so I cannot price it.")
    assert ae.REFUSAL.search("There is no record of order 6.")
    assert not ae.REFUSAL.search('{"answer": 12.5}')
    print("declines ok")


# ------------------------------------------------------------------ a scripted fake agent
USES_MIN = {"stock_cap", "out_of_stock"}          # reaches for min(), as the 7B did in Week 9
LOOPS = {"cheapest_of_7"}                         # repeats one lookup three times
LOG_LINE = re.compile(r"^Order (\d+): ([\d.]+)$", re.M)


class Fake(SessionFake):
    """Single tasks: look up every item the case needs, one per turn, then calculate and answer,
    with scripted failures. Sessions: Week 10's fake, which can also read the answer log."""

    def generate(self, conversations, max_new_tokens, tools=None, **kw):
        per = tools if tools and isinstance(tools[0], list) else [tools] * len(conversations)
        return [(self._reply1(m, t), len(json.dumps(m)) // 4, 20) for m, t in zip(conversations, per)]

    def _reply1(self, msgs, tools):
        system = msgs[0]["content"]
        hardened = system.endswith(ae.DECLINE) or ae.LOG_HEAD in system or ae.DECLINE in system
        first = next((m["content"] for m in msgs if m["role"] == "user"), "")
        case = next((c for c in CASES.values() if c["kind"] == "single" and c["prompts"][0]["question"] == first), None)
        if msgs[0]["role"] == "user" or case is None:
            return self._session(msgs, tools, hardened)
        tool_msgs = [m for m in msgs if m["role"] == "tool"]
        if case["cid"] == "not_in_catalogue":
            if not tool_msgs:
                return _call("lookup_price", {"item": "caviar"})
            return '{"answer": null}' if hardened else "Caviar is not in the catalogue, so I cannot price this order."
        items = case["priced"]
        if case["cid"] in LOOPS:
            items = [items[0]] * 3 + items[1:]
        if len(tool_msgs) < len(items):
            return _call("lookup_price", {"item": items[len(tool_msgs)]})
        gold = case["gold"]
        if case["cid"] == "budget_floor" and not hardened:
            gold = gold + 0.5                          # divided and kept the fraction
        calcs = [json.loads(m["content"]) for m in tool_msgs[len(items):]]
        if not calcs:
            return _call("calculate", {"expression": f"min({gold}, {gold + 1})" if case["cid"] in USES_MIN else str(gold)})
        if "error" in calcs[-1]:
            return _call("calculate", {"expression": str(gold)})
        return json.dumps({"answer": calcs[-1]["result"]})

    def _session(self, msgs, tools, hardened):
        if msgs[0]["role"] == "user":                  # the summariser
            return SessionFake._reply(self, msgs, tools)
        q = [m for m in msgs if m["role"] == "user"][-1]["content"]
        if q.startswith("Order"):
            return SessionFake._reply(self, msgs, tools)
        known = self._known(msgs) | {int(k): float(v) for k, v in LOG_LINE.findall(msgs[0]["content"])}
        m = re.match(r"What did order (\d+) cost", q)
        if m:
            k = int(m.group(1))
            if k in known:
                return json.dumps({"answer": known[k]})
            return '{"answer": null}' if hardened else json.dumps({"answer": 0.0})
        if q.startswith("How many units"):
            return json.dumps({"answer": 0})
        return SessionFake._reply(self, msgs, tools)


def test_run():
    budget = ma.BUDGET
    ma.BUDGET = 150                                    # small enough that the fake's 4 orders overflow it
    try:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "fake.jsonl"
            ae.run("fake/agent", out, runs=2, llm=Fake())
            recs = {(r["scaffold"], r["case"], r["run"]): r for r in map(json.loads, out.open())}
            assert len(recs) == 15 * 2 * 2
            ae.run("fake/agent", out, runs=2, llm=Fake())        # resumable
            assert sum(1 for _ in out.open()) == 60
            R = lambda sc, c: recs[(sc, c, 0)]  # noqa: E731

            # F1: min() fails on the baseline calculator, is detected, and the agent recovers
            assert R("baseline", "stock_cap")["signals"]["calc_function"] and R("baseline", "stock_cap")["passed"]
            assert not R("hardened", "stock_cap")["signals"]["calc_function"] and R("hardened", "stock_cap")["passed"]
            # F2: three identical lookups: a loop in the baseline, refused twice in the hardened scaffold
            assert R("baseline", "cheapest_of_7")["signals"]["repeat_loop"]
            assert R("hardened", "cheapest_of_7")["signals"]["repeats_blocked"] == 2
            assert R("hardened", "cheapest_of_7")["signals"]["repeat_loop"]       # counts attempts, blocked or not
            assert R("hardened", "cheapest_of_7")["passed"]
            # F3: the baseline's refusal is rejected until repairs run out; it still declined, so it passes
            b, h = R("baseline", "not_in_catalogue"), R("hardened", "not_in_catalogue")
            assert b["status"] == "repairs_exhausted" and b["passed"] and b["signals"]["refusal_rejected"]
            assert b["signals"]["unknown_item"] and h["status"] == "declined" and h["passed"]
            # a wrong number with every lookup done: wrong_reasoning
            assert R("baseline", "budget_floor")["mode"] == "wrong_reasoning" and R("hardened", "budget_floor")["passed"]
            # sessions: the summary ran, and F4's answer log lets the hardened agent decline the unknown order
            for sc in ae.SCAFFOLDS:
                assert all(R(sc, c)["summaries"] for c in CASES if c.startswith("recall_")), sc
            assert R("baseline", "recall_never_placed")["mode"] == "forced_answer"
            assert R("hardened", "recall_never_placed")["passed"]
            assert all(R(sc, "recall_order_1")["passed"] for sc in ae.SCAFFOLDS)
            assert R("hardened", "recall_all_total")["passed"] and R("hardened", "recall_most_expensive")["passed"]
            assert R("baseline", "recall_quantity")["mode"] in ("memory_miss", "wrong_reasoning")
            assert all(r["signals"]["orders_correct"] == 4 for r in recs.values() if r["kind"] == "session")

            s = ae.summary([out], verbose=False)
            rows = {r["scaffold"]: r for r in s["rows"]}
            assert rows["hardened"]["pass_rate"] > rows["baseline"]["pass_rate"]
            assert rows["hardened"]["greedy_passed"] == 14 and rows["baseline"]["greedy_passed"] == 12   # quantity fails both
            assert s["tests"][0]["comparison"] == "hardened - baseline" and s["tests"][0]["diff"] > 0
            assert {m["mode"] for m in s["modes"]} <= set(ae.FAILURE_MODES)
            assert all(c["baseline_runs"] == 2 for c in s["cases"])
    finally:
        ma.BUDGET = budget
    print(f"run ok: baseline {rows['baseline']['pass_rate']:.0%}, hardened {rows['hardened']['pass_rate']:.0%}; "
          f"baseline failures {[(m['mode'], m['runs']) for m in s['modes'] if m['scaffold'] == 'baseline']}")


def test_verdict_and_stability():
    assert ae.verdict(dict(p=0.01, lo=0.05, hi=0.4, diff=0.2)) == "supported"
    assert ae.verdict(dict(p=0.01, lo=0.02, hi=0.3, diff=0.1)) == "not established"
    assert ae.verdict(dict(p=0.01, lo=-0.4, hi=-0.1, diff=-0.2)) == "reversed"
    assert [ae.stability(k, 5) for k in range(6)] == ["fails", "fails", "flaky", "flaky", "passes", "passes"]
    print("verdict and stability ok")


def test_said_no():
    """The looser decline rule added after the run: any clear refusal, but never a number."""
    def r(status, *replies):
        h = [{"role": "user", "content": "What did order 6 cost?"}]
        for t in replies:
            h += [{"role": "assistant", "content": t}, {"role": "user", "content": "Your last reply could not be used: x"}]
        return dict(gold=None, passed=False, status=status, history=h)
    assert ae.said_no(r("repairs_exhausted", "Order 6 was not mentioned.", "Please give me the details."))
    assert ae.said_no(r("repairs_exhausted", 'x {"answer": null} x'))
    assert not ae.said_no(r("repairs_exhausted", "Please give me the details."))
    assert not ae.said_no(r("final", "Caviar is not available.", '{"answer": 32.88}'))
    assert not ae.said_no(dict(gold=5.0, passed=False))
    print("looser decline rule ok")


if __name__ == "__main__":
    test_said_no()
    test_cases()
    test_calculator()
    test_declines_and_refusals()
    test_verdict_and_stability()
    test_run()
    print("all Week 11 checks passed")
