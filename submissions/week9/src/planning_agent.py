"""Week 9: three agent architectures on the four-tool shopping task (agent_tasks.py).

  react  Week 6's loop: each turn the model calls tools or answers. Week 6's fix is in the
         shared prompt (wait for every value a tool needs), so the loop itself is the baseline.
  plan   plan-then-execute: the model first writes a numbered plan (no tools run), then
         carries it out in the same loop with the plan in its context.
  tot    Tree of Thoughts at the planning step (Yao et al., 2023): sample k candidate plans,
         let the model vote for the most promising one (ToT's "vote" evaluator), then execute
         it as in `plan`. One level of breadth-first search over plans, no backtracking.

Every reply goes through Week 6's parser and repair loop (tools.parse_reply). Conversations
run in step-synchronous batches, so a GPU stays busy.

    python src/planning_agent.py --model Qwen/Qwen2.5-3B-Instruct              # test split, all architectures
    python src/planning_agent.py --model Qwen/Qwen2.5-3B-Instruct --split dev --n 12
    python src/planning_agent.py --summary results/week9/*.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from agent_tasks import TASKS_VERSION, ShopTools, is_correct, make_tasks  # noqa: E402
from stats import discordant, holm, mcnemar_exact, paired_bootstrap_ci, wilson_ci  # noqa: E402
from tools import parse_reply, repair_message  # noqa: E402

AGENT_VERSION = "1.0"
ARCHS = ["react", "plan", "tot"]
TOT_K = 3                                              # candidate plans per task
SAMPLING = dict(do_sample=True, temperature=0.7, top_p=0.8)
MAX_TURNS, MAX_REPAIRS, MAX_NEW = 14, 3, 256

SYSTEM = ("You are a shopping assistant with four tools. You do not know any prices, stock levels or which items "
          "are in a category: use the tools to find them. Use calculate for every arithmetic step. Call a tool only "
          "when you already have every value it needs: wait for prices and stock levels to come back before "
          "calculating. Use item names exactly as the catalogue gives them. Money is in pounds, rounded to 2 decimal "
          'places. When you have the result, reply with only the JSON object {"answer": <number>} and nothing else.')
PLAN_ASK = ("Before using any tool, write a short numbered plan: one line per step, saying which tool you will call, "
            "with what, and why. Steps that need an earlier result must come after it. Do not call any tool yet.")
EXECUTE = ("Now carry out your plan one step at a time. Call the tools, wait for each result, and when you have the "
           'answer reply with only {"answer": <number>}.')
VOTE = ("Here are {k} plans for the question below. Which plan is most likely to reach the correct answer? A good plan "
        "finds every item it needs, looks up every price and stock level before calculating, and handles every "
        "condition in the question.\n\nQuestion: {question}\n\n{plans}\n\nReply with only the number of the best plan.")
_CALL = re.compile(r"<tool_call>.*?(</tool_call>|$)", re.DOTALL)


class Sampled:
    """Sample instead of greedy, with a fixed seed per call (same pattern as Week 8)."""

    def __init__(self, llm, seed: int):
        self.llm, self.seed = llm, seed

    def generate(self, conversations, max_new_tokens, tools=None):
        torch = getattr(self.llm, "torch", None)
        if torch is not None:
            torch.manual_seed(self.seed)
        return self.llm.generate(conversations, max_new_tokens, tools=tools, **SAMPLING)


def _assistant_turn(text: str, calls: list[dict]) -> dict:
    return {"role": "assistant", "content": text.split("<tool_call>")[0].strip(),
            "tool_calls": [{"type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls]}


def clean_plan(text: str) -> str:
    """A plan is prose: drop any tool calls the model wrote anyway, so none of them run."""
    return _CALL.sub("", text).strip() or "(empty plan)"


def plan_coverage(plan: str, task: dict) -> float:
    """Share of the things the task needs that the plan mentions: each priced item (or the category,
    when the items are found by search), each stock check, and a calculation."""
    p = plan.lower()
    need = [f"price:{i}" for i in task["priced"]] if not task["search"] else [f"search:{task['search']}", "price:"]
    need += [f"stock:{i}" for i in task["needs_stock"]] + ["calc"]
    hit = 0
    for n in need:
        kind, _, what = n.partition(":")
        if kind == "price":
            hit += (what in p if what else "price" in p)
        elif kind == "stock":
            hit += what in p and "stock" in p
        elif kind == "search":
            hit += what in p or "search" in p
        else:
            hit += "calculat" in p
    return hit / len(need)


def parse_vote(text: str, k: int) -> int | None:
    m = re.search(r"\d+", text)
    return int(m.group()) - 1 if m and 1 <= int(m.group()) <= k else None


def _new_state(task: dict) -> dict:
    return dict(t=task, messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": task["question"]}],
                events=[], turns=0, repairs=0, tool_calls=[], tool_errors=0, tokens_in=0, tokens_out=0, seconds=0.0,
                pred=None, status=None, plan=None, candidates=[], vote=None, vote_raw=None)


def _charge(states, gens, t0):
    dt = (time.time() - t0) / max(1, len(states))
    for s, (_, n_in, n_out) in zip(states, gens):
        s["tokens_in"] += n_in; s["tokens_out"] += n_out; s["seconds"] += dt


def make_plans(llm, states: list[dict], arch: str, seed: int = 0) -> None:
    """Fill s["plan"] (and for tot, s["candidates"] and s["vote"]), then switch each conversation to execution."""
    ask = [s["messages"][:-1] + [{"role": "user", "content": s["t"]["question"] + "\n\n" + PLAN_ASK}] for s in states]
    if arch == "plan":
        t0 = time.time()
        gens = llm.generate(ask, MAX_NEW, tools=ShopTools().schemas)
        _charge(states, gens, t0)
        for s, (text, _, _) in zip(states, gens):
            s["plan"] = clean_plan(text)
    else:   # tot: k sampled plans per task, then one greedy vote
        t0 = time.time()
        gens = Sampled(llm, seed).generate([a for a in ask for _ in range(TOT_K)], MAX_NEW, tools=ShopTools().schemas)
        dt = (time.time() - t0) / len(states)
        for i, s in enumerate(states):
            mine = gens[i * TOT_K:(i + 1) * TOT_K]
            s["tokens_in"] += sum(g[1] for g in mine); s["tokens_out"] += sum(g[2] for g in mine); s["seconds"] += dt
            s["candidates"] = [clean_plan(text) for text, _, _ in mine]
        votes = [[{"role": "user", "content": VOTE.format(k=TOT_K, question=s["t"]["question"], plans="\n\n".join(
            f"Plan {j + 1}:\n{c}" for j, c in enumerate(s["candidates"])))}] for s in states]
        t0 = time.time()
        vgens = llm.generate(votes, 8)
        _charge(states, vgens, t0)
        for s, (text, _, _) in zip(states, vgens):
            s["vote_raw"], s["vote"] = text, parse_vote(text, TOT_K)
            s["plan"] = s["candidates"][s["vote"] if s["vote"] is not None else 0]
    for s, a in zip(states, ask):
        s["messages"] = a + [{"role": "assistant", "content": s["plan"]}, {"role": "user", "content": EXECUTE}]


def execute(llm, active: list[dict], backend) -> None:
    """Week 6's loop: tool calls, final answer, or a malformed reply that gets a repair message."""
    while active:
        t0 = time.time()
        gens = llm.generate([s["messages"] for s in active], MAX_NEW, tools=backend.schemas)
        _charge(active, gens, t0)
        for s, (text, _, _) in zip(active, gens):
            s["turns"] += 1
            r = parse_reply(text, backend.schemas)
            if r["kind"] == "malformed":
                s["events"].append(dict(turn=s["turns"], type=r["type"], detail=r["detail"], output=text))
                if s["repairs"] >= MAX_REPAIRS:
                    s["status"] = "repairs_exhausted"; continue
                s["repairs"] += 1
                s["messages"] += [{"role": "assistant", "content": text},
                                  {"role": "user", "content": repair_message(r["detail"])}]
            elif r["kind"] == "final":
                s["pred"], s["status"] = r["answer"], "final"
                s["messages"].append({"role": "assistant", "content": text})
                continue
            else:
                s["messages"].append(_assistant_turn(text, r["calls"]))
                for c in r["calls"]:
                    content, is_error = backend.call(c["name"], c["arguments"])
                    s["tool_calls"].append(dict(turn=s["turns"], name=c["name"], arguments=c["arguments"],
                                                error=is_error, result=content))
                    s["tool_errors"] += is_error
                    s["messages"].append({"role": "tool", "name": c["name"], "content": content})
            if s["turns"] >= MAX_TURNS:
                s["status"] = "max_turns"
        active = [s for s in active if s["status"] is None]


def run_tasks(llm, tasks: list[dict], arch: str, batch_size: int = 24, on_done=None, seed: int = 0) -> list[dict]:
    states = [_new_state(t) for t in tasks]
    for i in range(0, len(states), batch_size):
        batch = states[i:i + batch_size]
        if arch in ("plan", "tot"):
            make_plans(llm, batch, arch, seed=seed + i)
        execute(llm, batch, ShopTools())
        for s in batch:
            if on_done:
                on_done(record(s, arch))
    return [record(s, arch) for s in states]


# ------------------------------------------------------------------ checks on one run
def checks(s_calls: list[dict], task: dict) -> dict:
    """Process checks on the tool calls, in the spirit of Week 8's Level 1 checks."""
    ok = [c for c in s_calls if not c["error"]]
    priced = {json.loads(c["result"])["item"] for c in ok if c["name"] == "lookup_price"}
    stocked = {json.loads(c["result"])["item"] for c in ok if c["name"] == "check_stock"}
    facts = ("lookup_price", "check_stock", "search_catalogue")
    fact_turns = {c["turn"] for c in s_calls if c["name"] in facts}
    first_price = min((c["turn"] for c in ok if c["name"] == "lookup_price"), default=None)
    calc_turns = [c["turn"] for c in s_calls if c["name"] == "calculate"]
    return dict(
        all_prices=set(task["priced"]) <= priced,
        all_stock=set(task["needs_stock"]) <= stocked,
        searched=task["search"] is None or any(c["name"] == "search_catalogue" for c in ok),
        no_calc_errors=not any(c["error"] for c in s_calls if c["name"] == "calculate"),
        no_unknown_items=not any(c["error"] for c in s_calls if c["name"] in ("lookup_price", "check_stock")),
        # Week 6's planning bug: calculate sent in the same reply as a lookup, or before any price was back
        no_blind_calc=bool(calc_turns) and first_price is not None and
        all(t > first_price and t not in fact_turns for t in calc_turns),
    )


def record(s: dict, arch: str) -> dict:
    t = s["t"]
    correct = s["status"] == "final" and is_correct(s["pred"], t["gold"])
    return dict(id=f"{arch}|{t['tid']}", arch=arch, tid=t["tid"], split=t["split"], template=t["template"],
                question=t["question"], gold=t["gold"], pred=s["pred"], status=s["status"], correct=correct,
                checks=checks(s["tool_calls"], t), min_calls=t["min_calls"], turns=s["turns"], repairs=s["repairs"],
                malformed=[{k: e[k] for k in ("turn", "type", "detail")} for e in s["events"]],
                n_tool_calls=len(s["tool_calls"]), tool_errors=s["tool_errors"], tool_calls=s["tool_calls"],
                plan=s["plan"], plan_coverage=plan_coverage(s["plan"], t) if s["plan"] else None,
                candidates=s["candidates"], candidate_coverage=[plan_coverage(c, t) for c in s["candidates"]],
                vote=s["vote"], vote_raw=s["vote_raw"], tokens_in=s["tokens_in"], tokens_out=s["tokens_out"],
                seconds=s["seconds"], messages=s["messages"])


# ------------------------------------------------------------------ runner
def run(model: str, out: Path, archs: list[str] = ARCHS, split: str = "test", n: int = 72, llm=None,
        batch_size: int = 24) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["id"] for l in out.open()} if out.exists() else set()
    tasks = make_tasks(split, n)
    for arch in archs:
        todo = [t for t in tasks if f"{arch}|{t['tid']}" not in done]
        if not todo:
            print(f"{arch}: nothing to do"); continue
        if llm is None:
            from run_prompt_bench import BatchLLM
            llm = BatchLLM(model)
        print(f"{model}, {arch}: {len(todo)} tasks -> {out}", flush=True)
        n_done, t_start = [0], time.time()

        def save(rec):
            rec.update(model=model, tasks_version=TASKS_VERSION, agent_version=AGENT_VERSION)
            with out.open("a") as f:
                f.write(json.dumps(rec) + "\n")
            n_done[0] += 1
            if n_done[0] % batch_size == 0 or n_done[0] == len(todo):
                print(f"  [{n_done[0]}/{len(todo)}] {arch} ({time.time() - t_start:.0f}s)", flush=True)
        run_tasks(llm, todo, arch, batch_size=batch_size, on_done=save)
    return out


# ------------------------------------------------------------------ analysis
def load(paths: list[Path]) -> dict[str, dict[str, dict[int, dict]]]:
    """{model: {arch: {tid: record}}}"""
    by: dict = {}
    for p in paths:
        for line in Path(p).open():
            r = json.loads(line)
            by.setdefault(r["model"].split("/")[-1], {}).setdefault(r["arch"], {})[r["tid"]] = r
    return by


COMPARISONS = [("plan", "react"), ("tot", "plan")]   # H1, H2


def plan_is_empty(plan: str | None) -> bool:
    """A plan with fewer than 3 words left once its tool calls are removed (e.g. "1. 2. 3.")."""
    return plan is not None and len(re.findall(r"[A-Za-z]{2,}", plan)) < 3


def vote_summary(tot: list[dict]) -> dict:
    """How the vote chose. chose_best_coverage counts ties (all-empty candidates tie at 0), so the
    figure the plan asked for is chose_best_when_differ: only tasks whose candidates' coverage differs."""
    pick = [r["vote"] if r["vote"] is not None else 0 for r in tot]
    best = [r["candidate_coverage"][i] >= max(r["candidate_coverage"]) for r, i in zip(tot, pick)]
    differ = [len(set(r["candidate_coverage"])) > 1 for r in tot]
    return dict(n=len(tot), unparsed=sum(r["vote"] is None for r in tot), chose_best_coverage=np.mean(best),
                n_coverage_differs=sum(differ),
                chose_best_when_differ=np.mean([b for b, d in zip(best, differ) if d]) if any(differ) else None,
                chance_when_differ=np.mean([r["candidate_coverage"].count(max(r["candidate_coverage"])) / len(r["candidate_coverage"])
                                            for r, d in zip(tot, differ) if d]) if any(differ) else None,
                candidates_differ=np.mean([len(set(r["candidates"])) > 1 for r in tot]),
                empty_candidates=np.mean([plan_is_empty(c) for r in tot for c in r["candidates"]]),
                vote_counts=dict(Counter(r["vote"] for r in tot)))


def summary(paths: list[Path], verbose: bool = True) -> dict:
    by = load(paths)
    rows, tests, process, templates = [], [], [], []
    for model, archs in by.items():
        for arch in ARCHS:
            recs = list(archs.get(arch, {}).values())
            if not recs:
                continue
            k, n = sum(r["correct"] for r in recs), len(recs)
            lo, hi = wilson_ci(k, n)
            tok = np.mean([r["tokens_in"] + r["tokens_out"] for r in recs])
            rows.append(dict(model=model, arch=arch, n=n, success=k / n, lo=lo, hi=hi, tokens=tok,
                             tokens_per_success=tok * n / k if k else float("inf"),
                             seconds=np.mean([r["seconds"] for r in recs]), turns=np.mean([r["turns"] for r in recs]),
                             tool_calls=np.mean([r["n_tool_calls"] for r in recs]),
                             status=dict(Counter(r["status"] for r in recs))))
            ck = [r["checks"] for r in recs]
            process.append(dict(model=model, arch=arch, **{c: np.mean([x[c] for x in ck]) for c in ck[0]},
                                malformed_runs=np.mean([bool(r["malformed"]) for r in recs]),
                                plan_coverage=np.mean([r["plan_coverage"] for r in recs]) if recs[0]["plan"] else None,
                                empty_plans=np.mean([plan_is_empty(r["plan"]) for r in recs]) if recs[0]["plan"] else None))
            for tpl, grp in sorted(Counter(r["template"] for r in recs).items()):
                templates.append(dict(model=model, arch=arch, template=tpl,
                                      success=np.mean([r["correct"] for r in recs if r["template"] == tpl])))
        for a, b in COMPARISONS:
            if a not in archs or b not in archs:
                continue
            tids = sorted(set(archs[a]) & set(archs[b]))
            xa = np.array([archs[a][t]["correct"] for t in tids], float)
            xb = np.array([archs[b][t]["correct"] for t in tids], float)
            a_only, b_only = discordant(xa, xb)
            diff, lo, hi = paired_bootstrap_ci(xa, xb)
            tests.append(dict(model=model, comparison=f"{a} - {b}", n=len(tids), diff=diff,
                              lo=lo, hi=hi, a_only=a_only, b_only=b_only, p=mcnemar_exact(a_only, b_only)))
    for t, adj in zip(tests, holm([t["p"] for t in tests])):
        t["p_holm"] = adj
        t["verdict"] = verdict(t)
    tot = [r for m in by.values() for r in m.get("tot", {}).values()]
    vote = None
    if tot:
        vote = vote_summary(tot)
        vote["by_model"] = {model: vote_summary(list(archs["tot"].values())) for model, archs in by.items() if "tot" in archs}
    out = dict(rows=rows, tests=tests, process=process, templates=templates, vote=vote)
    if verbose:
        import pandas as pd
        with pd.option_context("display.width", 200, "display.max_columns", 30, "display.precision", 3):
            for key in ("rows", "tests", "process"):
                if out[key]:
                    print(pd.DataFrame(out[key]).to_string(index=False), "\n")
            if vote:
                print("tot vote:", vote)
    return out


MIN_EFFECT = 0.10


def verdict(t: dict) -> str:
    """Decision rule fixed before the run (notes/week_9/README.md)."""
    if t["p_holm"] < 0.05 and t["lo"] > 0 and t["diff"] >= MIN_EFFECT:
        return "supported"
    if t["p_holm"] < 0.05 and t["hi"] < 0:
        return "reversed"
    return "not established"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model")
    ap.add_argument("--archs", nargs="+", default=ARCHS)
    ap.add_argument("--split", default="test")
    ap.add_argument("--n", type=int, default=72)
    ap.add_argument("--out")
    ap.add_argument("--summary", nargs="+")
    a = ap.parse_args()
    if a.summary:
        summary([Path(p) for p in a.summary]); return
    out = Path(a.out or f"results/week9/{'dev/' if a.split == 'dev' else ''}{a.model.split('/')[-1]}.jsonl")
    run(a.model, out, a.archs, a.split, a.n)


if __name__ == "__main__":
    main()
