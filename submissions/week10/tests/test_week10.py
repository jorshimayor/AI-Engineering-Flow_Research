"""Week 10 checks that need no model: sessions and their gold answers, the memory tools, the
context builder under the budget, and full sessions under all four strategies, driven by a
fake agent that can only recall what is in its context, its summary or its notes.

    uv run python tests/test_week10.py
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import memory_agent as ma  # noqa: E402


def test_sessions():
    ss = ma.make_sessions("test", ma.N_SESSIONS)
    assert len(ss) == 20 and ma.make_sessions("test", 20) == ss and ma.make_sessions("dev", 3) != ss[:3]
    for s in ss:
        golds = [o["gold"] for o in s["orders"]]
        assert len(golds) == ma.N_ORDERS and golds.count(max(golds)) == 1
        r = {x["kind"]: x for x in s["recalls"]}
        assert r["order_total"]["k"] in (1, 2) and r["order_total"]["gold"] == golds[r["order_total"]["k"] - 1]
        assert r["most_expensive"]["gold"] == golds.index(max(golds)) + 1
        assert abs(r["all_total"]["gold"] - sum(golds)) < 0.006
    print("sessions ok")


def test_consistent_target():
    rec = {x["kind"]: x for x in ma.make_sessions("dev", 1)[0]["recalls"]}
    answers = [10.0, 30.0, 20.0, 5.0, 1.0, 2.0, 3.0, 4.0]
    assert ma.consistent_target(rec["order_total"], answers) == answers[rec["order_total"]["k"] - 1]
    assert ma.consistent_target(rec["most_expensive"], answers) == 2.0
    assert ma.consistent_target(rec["all_total"], answers) == 75.0
    assert ma.consistent_target(rec["all_total"], answers[:-1] + [None]) is None
    assert ma.consistent_target(rec["most_expensive"], [30.0, 30.0] + answers[2:]) is None   # a tie has no single answer
    print("consistency targets ok")


def test_note_tools():
    notes = []
    f = ma.note_functions(notes)
    f["save_note"]("order 1 total 12.40"); f["save_note"]("order 2 total 7.00")
    assert f["search_notes"]("order 2")["notes"] == ["order 2 total 7.00"]
    assert f["search_notes"]("all")["notes"] == notes and not f["search_notes"]("all")["matched"]
    assert f["search_notes"]("order 12")["notes"] == notes             # no match: every note, flagged as unmatched
    print("note tools ok")


def test_context_budget():
    s = ma._new_state(ma.make_sessions("dev", 1)[0], "window")
    for k in range(1, 9):
        s["history"] += [{"role": "user", "content": f"Order {k}: buy things"},
                         {"role": "assistant", "content": "", "tool_calls": [{"type": "function", "function": {
                             "name": "lookup_price", "arguments": {"item": "lemons"}}}]},
                         {"role": "tool", "name": "lookup_price", "content": '{"item": "lemons", "price": 1.5} ' * 20},
                         {"role": "assistant", "content": '{"answer": 3.0}'}]
    count = ma.make_counter(None)
    ctx = ma.build_context(s, count)
    hist = ctx[1:]
    assert sum(map(count, hist)) <= ma.BUDGET and hist[0]["role"] == "user" and hist[-1] == s["history"][-1]
    assert all(not (m["role"] == "tool" and (j == 0 or hist[j - 1]["role"] not in ("assistant", "tool")))
               for j, m in enumerate(hist))                                       # no orphaned tool result
    assert len(ma.build_context(dict(s, strategy="full"), count)) == len(s["history"]) + 1
    print(f"context ok: window keeps {len(hist)} of {len(s['history'])} messages")


def _call(name, args):
    return f'<tool_call>\n{json.dumps({"name": name, "arguments": args})}\n</tool_call>'


TOTAL = re.compile(r"order (\d+) total ([\d.]+)")


class FakeAgent:
    """Solves orders correctly, saves notes when it has the tools, and answers recall questions
    only from what it can see: its context, its summary, or what search_notes returns."""
    device, name = "fake", "fake"

    def generate(self, conversations, max_new_tokens, tools=None, **kw):
        return [(self._reply(m, tools), len(json.dumps(m)) // 4, 20) for m in conversations]

    def _reply(self, msgs, tools):
        if msgs[0]["role"] == "user" and msgs[0]["content"].startswith("You keep a short running summary"):
            prompt = msgs[0]["content"]
            old = prompt.split("Summary so far:\n")[1].split("\n\nMessages being removed")[0]
            kept = TOTAL.findall(old)
            cur = None
            for line in prompt.split("Messages being removed:\n")[1].splitlines():
                m = re.match(r"user: Order (\d+):", line)
                cur = m.group(1) if m else cur
                a = re.match(r'assistant: \{"answer": ([\d.]+)\}', line)
                if a and cur:
                    kept.append((cur, a.group(1))); cur = None
            return ("; ".join(f"order {k} total {v}" for k, v in kept)) or "nothing yet"
        names = {t["function"]["name"] for t in tools}
        req = max(j for j, m in enumerate(msgs) if m["role"] == "user" and not m["content"].startswith("Your last reply"))
        q, since = msgs[req]["content"], msgs[req + 1:]
        tools_used = [m for m in since if m["role"] == "tool"]
        m = re.match(r"Order (\d+): buy (.+?) \((\d+)\) and (.+?) \((\d+)\)", q)
        if m:
            k, a, qa, b, qb = m.groups()
            steps = [("lookup_price", {"item": a}), ("lookup_price", {"item": b})]
            if len(tools_used) < 2:
                return _call(*steps[len(tools_used)])
            pa, pb = (json.loads(t["content"])["price"] for t in tools_used[:2])
            total = round(int(qa) * pa + int(qb) * pb, 2)
            if len(tools_used) == 2:
                return _call("calculate", {"expression": f"{qa} * {pa} + {qb} * {pb}"})
            if "save_note" in names and len(tools_used) == 3:
                return _call("save_note", {"text": f"order {k} total {total}"})
            return json.dumps({"answer": total})
        known = self._known(msgs)
        if "search_notes" in names and not tools_used and len(known) < ma.N_ORDERS:
            return _call("search_notes", {"query": "all"})
        if q.startswith("What did order"):
            k = int(re.search(r"order (\d+)", q).group(1))
            return json.dumps({"answer": known.get(k, 0.0)})
        if q.startswith("Which order"):
            return json.dumps({"answer": max(known, key=known.get) if known else 0})
        return json.dumps({"answer": round(sum(known.values()), 2)})

    @staticmethod
    def _known(msgs):
        known = {int(k): float(v) for k, v in TOTAL.findall(msgs[0]["content"])}   # the summary, if any
        cur = None
        for m in msgs[1:]:
            if m["role"] == "user":
                mm = re.match(r"Order (\d+):", m["content"])
                cur = int(mm.group(1)) if mm else None
            elif m["role"] == "assistant" and m["content"].startswith('{"answer"') and cur:
                known[cur] = json.loads(m["content"])["answer"]; cur = None
            elif m["role"] == "tool" and m["name"] == "search_notes":
                known |= {int(k): float(v) for n in json.loads(m["content"])["notes"] for k, v in TOTAL.findall(n)}
        return known


def test_sessions_run():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "fake.jsonl"
        ma.run("fake/agent", out, split="dev", n=4, llm=FakeAgent())
        recs = {json.loads(l)["strategy"]: [] for l in out.open()}
        for l in out.open():
            r = json.loads(l); recs[r["strategy"]].append(r)
        assert set(recs) == set(ma.STRATEGIES) and all(len(v) == 4 for v in recs.values())
        for st, rs in recs.items():
            assert all(o["correct"] for r in rs for o in r["orders"]), st
        cons = {st: [x["consistent"] for r in rs for x in r["recalls"]] for st, rs in recs.items()}
        assert all(cons["full"]) and all(cons["summary"]) and all(cons["memory"]), cons
        assert not any(x["consistent"] for r in recs["window"] for x in r["recalls"] if x["kind"] == "order_total")
        assert all(r["saves"] == ma.N_ORDERS and r["searches"] >= 1 for r in recs["memory"])
        assert all(r["summaries"] for r in recs["summary"]) and all(r["dropped_units"] > 0 for r in recs["window"])
        assert all(r["peak_in"] > max(x["peak_in"] for x in recs["window"]) for r in recs["full"])   # full grows, window doesn't
        ma.run("fake/agent", out, split="dev", n=4, llm=FakeAgent())   # resumable
        assert sum(1 for _ in out.open()) == 16
        s = ma.summary([out], verbose=False)
        by = {r["strategy"]: r for r in s["rows"]}
        assert by["full"]["recall_consistent"] == 1.0 and by["window"]["recall_consistent"] < 1.0
        assert {t["comparison"] for t in s["tests"]} == {"memory - window", "summary - window"}
        assert all(t["diff"] > 0 for t in s["tests"])
    print("sessions run ok: window forgets early orders; full, summary and memory recall them")


def test_verdict():
    assert ma.verdict(dict(p_holm=0.01, lo=0.1, hi=0.5, diff=0.3)) == "supported"
    assert ma.verdict(dict(p_holm=0.01, lo=0.02, hi=0.3, diff=0.15)) == "not established"
    assert ma.verdict(dict(p_holm=0.01, lo=-0.5, hi=-0.1, diff=-0.3)) == "reversed"
    print("verdict rule ok")


if __name__ == "__main__":
    test_sessions()
    test_consistent_target()
    test_note_tools()
    test_context_budget()
    test_verdict()
    test_sessions_run()
    print("all Week 10 checks passed")
