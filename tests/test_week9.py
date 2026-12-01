"""Week 9 checks that need no model: the task generator's gold answers, the four tools, the
process checks, plan coverage, the vote parser, and full runs of all three architectures
driven by a fake model.

    uv run python tests/test_week9.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import planning_agent as pa  # noqa: E402
from agent_tasks import (CATALOGUE, CATEGORIES, SCHEMAS, TEMPLATES, ShopTools, check_stock, lookup_price,  # noqa: E402
                         make_tasks, search_catalogue)
from tools import ToolError, parse_reply  # noqa: E402


def _p(i):
    return CATALOGUE[i]["price"]


def _s(i):
    return CATALOGUE[i]["stock"]


def test_catalogue_and_tools():
    assert len(CATALOGUE) == 32 and sum(map(len, CATEGORIES.values())) == 32
    assert search_catalogue("drinks")["results"] == [{"item": i, "category": "drinks"} for i in CATEGORIES["drinks"]]
    assert {r["item"] for r in search_catalogue("tea")["results"]} == {"green tea"}
    assert lookup_price("bottle of maple syrup")["item"] == "maple syrup"          # Week 6's commonest unknown item
    assert lookup_price("  Olive Oil ")["item"] == "olive oil"
    for bad in ("caviar", "greek yogurt"):
        try:
            lookup_price(bad)
            raise AssertionError(bad)
        except ToolError as e:
            assert ("Did you mean 'greek yoghurt'" in str(e)) == (bad == "greek yogurt"), e
    assert check_stock("olive oil")["in_stock"] == _s("olive oil")
    content, err = ShopTools().call("calculate", {"expression": "2 * lookup_price('x')"})
    assert err and "error" in json.loads(content)
    assert [s["function"]["name"] for s in SCHEMAS] == ["search_catalogue", "lookup_price", "check_stock", "calculate"]
    print("catalogue and tools ok")


def test_tasks():
    ts = make_tasks("test", 72)
    assert Counter(t["template"] for t in ts) == {t: 12 for t in TEMPLATES}
    assert make_tasks("test", 72) == ts and make_tasks("dev", 12) != ts[:12]
    for t in ts:
        assert round(t["gold"], 2) == t["gold"] and t["min_calls"] >= 3, t
        if t["template"] == "stock_cap":
            a, b = t["needs_stock"]
            qa, qb = (int(x) for x in __import__("re").findall(r"\((\d+)\)", t["question"]))
            assert qa > _s(a) and qb <= _s(b), t          # stock binds for the first item only
            assert abs(float(_s(a) * _p(a) + qb * _p(b)) - t["gold"]) < 0.006, t
        if t["template"] == "cheapest":
            prices = sorted(_p(i) for i in CATEGORIES[t["search"]])
            assert prices[0] < prices[1], t               # the cheapest item is unique
        if t["template"] == "category_total":
            assert abs(float(sum(_p(i) for i in CATEGORIES[t["search"]])) - t["gold"]) < 0.006
        if t["template"] == "budget":
            assert 0 <= t["gold"] < float(min(_p(i) for i in t["priced"])) + 1e-9, t
    subs = [t for t in ts if t["template"] == "substitute"]
    assert 0 < sum(int(__import__("re").search(r"\((\d+)\)", t["question"]).group(1)) > _s(t["needs_stock"][0])
                   for t in subs) < len(subs)             # stock runs short in some substitute tasks, not all
    print(f"tasks ok: {len(ts)} test tasks, {sum(t['min_calls'] for t in ts) / len(ts):.1f} calls minimum on average")


def test_plan_helpers():
    t = dict(priced=["olive oil", "lemons"], needs_stock=["olive oil"], search=None)
    good = "1. check_stock olive oil\n2. lookup_price olive oil\n3. lookup_price lemons\n4. calculate the total"
    assert pa.plan_coverage(good, t) == 1.0 and pa.plan_coverage("1. calculate", t) == 0.25
    assert pa.clean_plan('1. look up\n<tool_call>{"name": "calculate"}</tool_call>') == "1. look up"
    assert pa.clean_plan("<tool_call>{}") == "(empty plan)"
    assert pa.parse_vote("Plan 2", 3) == 1 and pa.parse_vote("4", 3) is None and pa.parse_vote("best", 3) is None
    print("plan helpers ok")


def _call(name, args):
    return f'<tool_call>\n{json.dumps({"name": name, "arguments": args})}\n</tool_call>'


class FakeLLM:
    """Plays an agent from the conversation alone. style:
      good   one fact per turn (search, then stock, then prices), then calculate the gold answer, then answer
      blind  Week 6's bug: calculate in the same reply as the first lookups, then answer the gold anyway
      broken prose replies only, so repairs run out"""
    device, name = "fake", "fake"

    def __init__(self, tasks, style="good"):
        self.by_q = {t["question"]: t for t in tasks}
        self.style, self.calls = style, Counter()

    def generate(self, conversations, max_new_tokens, tools=None, **sampling):
        out = []
        for msgs in conversations:
            last = msgs[-1]["content"]
            if last.startswith("Here are"):
                self.calls["vote"] += 1
                out.append(("Plan 2", 300, 2)); continue
            assert tools, "tool schemas must reach the chat template"
            q = next(m["content"] for m in msgs if m["role"] == "user").split("\n\n")[0]
            t = self.by_q[q]
            if pa.PLAN_ASK in last:
                self.calls["plan" + ("_sampled" if sampling else "")] += 1
                steps = ([f"search_catalogue {t['search']}"] if t["search"] else []) + \
                        [f"check_stock {i}" for i in t["needs_stock"]] + [f"lookup_price {i}" for i in t["priced"]] + ["calculate"]
                if sampling:   # three different candidates: only some cover every item
                    steps = steps[self.calls["plan_sampled"] % 2:]
                out.append(("\n".join(f"{j + 1}. {s}" for j, s in enumerate(steps)) + _call("calculate", {"expression": "1"}),
                            200, 40)); continue
            out.append((self._act(msgs, t), 250, 30))
        return out

    def _act(self, msgs, t):
        if self.style == "broken":
            return "I think it is about ten pounds."
        done = [m for m in msgs if m["role"] == "tool"]
        if self.style == "blind":
            if not done:
                return _call("lookup_price", {"item": t["priced"][0]}) + _call("calculate", {"expression": "2 * price"})
            return json.dumps({"answer": t["gold"]})
        todo = ([("search_catalogue", {"query": t["search"]})] if t["search"] else []) + \
               [("check_stock", {"item": i}) for i in t["needs_stock"]] + [("lookup_price", {"item": i}) for i in t["priced"]] + \
               [("calculate", {"expression": f"{t['gold']} + 0"})]
        if len(done) < len(todo):
            return _call(*todo[len(done)])
        return json.dumps({"answer": t["gold"]})


def test_runs():
    tasks = make_tasks("dev", 12)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "fake.jsonl"
        llm = FakeLLM(tasks)
        pa.run("fake/good", out, split="dev", n=12, llm=llm, batch_size=5)
        recs = [json.loads(l) for l in out.open()]
        assert len(recs) == 36 and all(r["correct"] and r["status"] == "final" for r in recs)
        assert all(all(r["checks"].values()) for r in recs), [r["checks"] for r in recs if not all(r["checks"].values())]
        assert all(r["turns"] == r["min_calls"] + 1 for r in recs)
        plan = [r for r in recs if r["arch"] == "plan"]
        assert all(r["plan_coverage"] == 1.0 and "<tool_call>" not in r["plan"] for r in plan)
        tot = [r for r in recs if r["arch"] == "tot"]
        assert all(r["vote"] == 1 and len(r["candidates"]) == pa.TOT_K and r["plan"] == r["candidates"][1] for r in tot)
        assert llm.calls["plan_sampled"] == 12 * pa.TOT_K and llm.calls["vote"] == 12 and llm.calls["plan"] == 12
        assert all(r["tokens_in"] > [x for x in recs if x["arch"] == "react" and x["tid"] == r["tid"]][0]["tokens_in"]
                   for r in tot)                           # planning and voting are charged to the task
        pa.run("fake/good", out, split="dev", n=12, llm=llm)   # resumable: nothing left to do
        assert sum(1 for _ in out.open()) == 36

        blind = Path(d) / "blind.jsonl"
        pa.run("fake/blind", blind, archs=["react"], split="dev", n=12, llm=FakeLLM(tasks, "blind"))
        rb = [json.loads(l) for l in blind.open()]
        assert all(r["correct"] and not r["checks"]["no_blind_calc"] and not r["checks"]["no_calc_errors"] for r in rb)

        broken = Path(d) / "broken.jsonl"
        pa.run("fake/broken", broken, archs=["react"], split="dev", n=12, llm=FakeLLM(tasks, "broken"))
        rr = [json.loads(l) for l in broken.open()]
        assert all(r["status"] == "repairs_exhausted" and r["repairs"] == pa.MAX_REPAIRS and not r["correct"] for r in rr)

        s = pa.summary([out], verbose=False)
        assert {r["arch"]: r["success"] for r in s["rows"]} == {"react": 1.0, "plan": 1.0, "tot": 1.0}
        assert [t["verdict"] for t in s["tests"]] == ["not established"] * 2
        assert s["vote"]["n"] == 12 and s["vote"]["unparsed"] == 0
    print("runs ok: all three architectures, a blind calculator and a broken model")


def test_verdict():
    assert pa.verdict(dict(p_holm=0.01, lo=0.05, hi=0.3, diff=0.15)) == "supported"
    assert pa.verdict(dict(p_holm=0.01, lo=0.01, hi=0.1, diff=0.06)) == "not established"   # below the 10-point bar
    assert pa.verdict(dict(p_holm=0.01, lo=-0.3, hi=-0.05, diff=-0.15)) == "reversed"
    assert pa.verdict(dict(p_holm=0.2, lo=-0.05, hi=0.3, diff=0.12)) == "not established"
    print("verdict rule ok")


def test_parser_on_four_tools():
    assert parse_reply(_call("check_stock", {"item": "lemons"}), SCHEMAS)["kind"] == "calls"
    assert parse_reply(_call("check_stock", {"name": "lemons"}), SCHEMAS)["type"] == "schema_error"
    assert parse_reply(_call("buy", {"item": "lemons"}), SCHEMAS)["type"] == "unknown_tool"
    print("parser ok on the four tools")


if __name__ == "__main__":
    test_catalogue_and_tools()
    test_tasks()
    test_plan_helpers()
    test_parser_on_four_tools()
    test_verdict()
    test_runs()
    print("all Week 9 checks passed")
