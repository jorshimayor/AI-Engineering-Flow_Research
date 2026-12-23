"""Week 9: a harder shopping task that needs four tools and five to nine dependent calls.

Week 6's tasks needed two tools and about three calls. These add stock levels, catalogue
search and decisions that depend on earlier results (substitute when stock runs out, find
the cheapest item in a category, split a budget across two items).

Tools:
  search_catalogue(query)   items whose name or category matches the query
  lookup_price(item)        price of one unit, in pounds (Week 6, same prices)
  check_stock(item)         units in stock
  calculate(expression)     exact arithmetic (Week 3's safe parser)

Every question names items exactly as the catalogue does, in the form "olive oil (6)", to
avoid Week 6's wording flaw ("2 loaves of sourdough loaf" invited unknown-item lookups).
Gold answers are computed exactly with Decimal.

Splits (no prompt work looks at test): dev seed 1000, test seed 6.
"""
from __future__ import annotations

import difflib
import json
import random
import re
import sys
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from react_agent import calculate as _safe_calc  # noqa: E402
from tool_tasks import CATALOGUE as _W6  # noqa: E402
from tools import ToolError  # noqa: E402

TASKS_VERSION = "1.0"

CATEGORIES = {
    "store cupboard": ["chickpeas", "coconut milk", "tomato passata", "basil pesto", "peanut butter", "olive oil",
                       "brown lentils"],
    "bread and grains": ["basmati rice", "plain flour", "rolled oats", "wholemeal pasta", "sourdough loaf"],
    "dairy and eggs": ["brown eggs", "cheddar cheese", "greek yoghurt", "salted butter", "mozzarella"],
    "drinks": ["oat milk", "green tea", "ground coffee"],
    "vegetables": ["cherry tomatoes", "red onions", "baby spinach", "sweet potatoes", "frozen peas"],
    "fruit": ["blueberries", "lemons"],
    "sweet things": ["dark chocolate", "maple syrup", "brown sugar"],
    "meat and fish": ["chicken thighs", "smoked salmon"],
}
_rng = random.Random(77)
CATALOGUE = {item: {"price": _W6[item]["price"], "unit": _W6[item]["unit"], "category": cat, "stock": _rng.randint(0, 12)}
             for cat, items in CATEGORIES.items() for item in items}
assert set(CATALOGUE) == set(_W6)
TEMPLATES = ["stock_cap", "cheapest", "substitute", "budget", "category_total", "compare"]
SMALL_CATEGORIES = [c for c, items in CATEGORIES.items() if 3 <= len(items) <= 5]   # "one of every item"
PRICED_CATEGORIES = [c for c, items in CATEGORIES.items() if len(items) >= 3]        # "the cheapest item"
_UNITS = {"kg", "litre", "dozen", "block", "carton", "box", "bar", "punnet", "loaf", "tub", "bag", "pack", "jar",
          "tin", "bottle", "ball"}


# ------------------------------------------------------------------ tools
def _key(item: str) -> str:
    """Lower-case, and drop a leading unit ("bottle of maple syrup" -> "maple syrup"): Week 6's commonest unknown item."""
    key = re.sub(r"\s+", " ", item.strip().lower())
    m = re.match(r"^(?:\d+\s*)?(\w+)s? of (.+)$", key)
    return m.group(2) if m and m.group(1) in _UNITS else key


def _known(item: str) -> str:
    key = _key(item)
    if key not in CATALOGUE:
        close = difflib.get_close_matches(key, CATALOGUE, n=1, cutoff=0.75)
        raise ToolError(f"Unknown item {item!r}." + (f" Did you mean {close[0]!r}?" if close else
                                                     " Use search_catalogue to find item names."))
    return key


def search_catalogue(query: str) -> dict:
    q = query.strip().lower()
    words = [w for w in re.findall(r"[a-z]+", q) if len(w) >= 3 and w not in ("and", "the", "item", "items", "category")]
    if q in CATEGORIES:
        hits = CATEGORIES[q]
    else:
        hits = [i for i, v in CATALOGUE.items() if q in i or q in v["category"] or
                any(w in i.split() or w in v["category"].split() for w in words)]
    if not hits:
        raise ToolError(f"No items match {query!r}. Categories are: {', '.join(CATEGORIES)}.")
    return {"results": [{"item": i, "category": CATALOGUE[i]["category"]} for i in hits[:10]]}


def lookup_price(item: str) -> dict:
    key = _known(item)
    return {"item": key, "price": float(CATALOGUE[key]["price"]), "unit": CATALOGUE[key]["unit"], "currency": "GBP"}


def check_stock(item: str) -> dict:
    key = _known(item)
    return {"item": key, "in_stock": CATALOGUE[key]["stock"]}


def calculate(expression: str) -> dict:
    out = _safe_calc(expression)
    if out.startswith("Error"):
        raise ToolError(out.removeprefix("Error: "))
    return {"result": float(out)}


FUNCTIONS = {"search_catalogue": search_catalogue, "lookup_price": lookup_price, "check_stock": check_stock,
             "calculate": calculate}


def _schema(name: str, description: str, arg: str, arg_description: str) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "additionalProperties": False, "required": [arg],
        "properties": {arg: {"type": "string", "description": arg_description}}}}}


SCHEMAS = [
    _schema("search_catalogue", "Find catalogue items by name or category. Returns item names and their categories.",
            "query", 'Words from an item name, or a category name, e.g. "drinks"'),
    _schema("lookup_price", "Look up the price of one unit of a shop item, in pounds (GBP).",
            "item", 'Catalogue item name, e.g. "olive oil"'),
    _schema("check_stock", "Check how many units of a shop item are in stock.",
            "item", 'Catalogue item name, e.g. "olive oil"'),
    _schema("calculate", "Evaluate an arithmetic expression exactly.",
            "expression", 'Numbers and + - * / // ( ) only, e.g. "3 * 2.5 + 4"'),
]


class ShopTools:
    """The four tools as plain Python functions. Returns (content for the model, is_error)."""
    route = "direct"

    def __init__(self, extra: dict | None = None, extra_schemas: list[dict] | None = None):
        self.functions = FUNCTIONS | (extra or {})
        self.schemas = SCHEMAS + (extra_schemas or [])

    def call(self, name: str, arguments: dict) -> tuple[str, bool]:
        try:
            return json.dumps(self.functions[name](**arguments)), False
        except ToolError as e:
            return json.dumps({"error": str(e)}), True

    def close(self):
        pass


# ------------------------------------------------------------------ tasks
def _money(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _p(item: str) -> Decimal:
    return CATALOGUE[item]["price"]


def _s(item: str) -> int:
    return CATALOGUE[item]["stock"]


def make_task(template: str, rng: random.Random, tid: int) -> dict:
    items = list(CATALOGUE)
    needs_stock, search = [], None
    if template == "stock_cap":
        a = rng.choice([i for i in items if _s(i) <= 8])                     # stock binds for a
        b = rng.choice([i for i in items if _s(i) >= 6 and i != a])          # and not for b
        qa, qb = _s(a) + rng.randint(1, 3), rng.randint(2, min(_s(b), 9))
        q = (f"Buy {a} ({qa}) and {b} ({qb}), but only as many of each as the shop has in stock. "
             f"How much do you pay in pounds?")
        gold, priced, needs_stock = min(qa, _s(a)) * _p(a) + min(qb, _s(b)) * _p(b), [a, b], [a, b]
    elif template == "cheapest":
        cat = rng.choice(PRICED_CATEGORIES)
        n = rng.randint(2, 6)
        cheapest = min(CATEGORIES[cat], key=_p)
        q = f"Buy {n} of the cheapest item in the '{cat}' category. How much do you pay in pounds?"
        gold, priced, search = n * _p(cheapest), list(CATEGORIES[cat]), cat
    elif template == "substitute":
        short = rng.random() < 0.5
        a = rng.choice([i for i in items if (_s(i) <= 7) == short and _s(i) <= 10])
        n = rng.randint(_s(a) + 1, _s(a) + 4) if short else rng.randint(2, _s(a))
        b = rng.choice([i for i in items if i != a and CATALOGUE[i]["category"] == CATALOGUE[a]["category"]
                        and _s(i) >= n - min(n, _s(a))] or [i for i in items if i != a and _s(i) >= n])
        q = (f"Buy {a} ({n}). If the shop has fewer than {n} in stock, buy all it has and make up the rest "
             f"with {b}. How much do you pay in pounds?")
        gold, priced, needs_stock = min(n, _s(a)) * _p(a) + max(0, n - _s(a)) * _p(b), [a, b], [a]
    elif template == "budget":
        a, b = rng.sample(items, 2)
        budget = rng.choice([20, 25, 30, 40, 50])
        q = (f"You have {budget} pounds and stock is not a concern. Buy as many whole units of {a} as you can afford, "
             f"then spend what is left on as many whole units of {b} as you can. How many pounds are left over?")
        na = (Decimal(budget) / _p(a)).to_integral_value(rounding=ROUND_FLOOR)
        rest = Decimal(budget) - na * _p(a)
        nb = (rest / _p(b)).to_integral_value(rounding=ROUND_FLOOR)
        gold, priced = rest - nb * _p(b), [a, b]
    elif template == "category_total":
        cat = rng.choice(SMALL_CATEGORIES)
        q = f"Buy one of every item in the '{cat}' category. How much do you pay in pounds?"
        gold, priced, search = sum(_p(i) for i in CATEGORIES[cat]), list(CATEGORIES[cat]), cat
    elif template == "compare":
        a, b, c, d = rng.sample(items, 4)
        qa, qb, qc, qd = (rng.randint(2, 6) for _ in range(4))
        q = (f"Basket 1 has {a} ({qa}) and {b} ({qb}). Basket 2 has {c} ({qc}) and {d} ({qd}). "
             f"How many pounds more does the dearer basket cost than the cheaper one?")
        gold, priced = abs(qa * _p(a) + qb * _p(b) - qc * _p(c) - qd * _p(d)), [a, b, c, d]
    else:
        raise ValueError(template)
    min_calls = len(priced) + len(needs_stock) + (search is not None) + 1
    return dict(tid=tid, template=template, question=q, gold=float(_money(gold)), priced=priced,
                needs_stock=needs_stock, search=search, min_calls=min_calls)


def make_tasks(split: str = "test", n: int = 72) -> list[dict]:
    """n tasks, templates in rotation, fixed seed per split."""
    rng = random.Random(1000 if split == "dev" else 6)
    return [dict(make_task(TEMPLATES[i % len(TEMPLATES)], rng, i), split=split) for i in range(n)]


def is_correct(pred: float | None, gold: float) -> bool:
    return pred is not None and abs(pred - gold) < 0.005 + 1e-9


if __name__ == "__main__":
    for t in make_tasks("dev", 6):
        print(t["template"], "|", t["question"], "->", t["gold"], f"(at least {t['min_calls']} calls)")
