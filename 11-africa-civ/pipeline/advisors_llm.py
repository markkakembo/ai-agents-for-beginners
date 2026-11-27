"""Talk to the council: an LLM advisor grounded in the built map (lessons 04 + 05).

The model gets three retrieval tools over web/data/*.json and must answer from
them, citing source ids. It never sees the open web, so it cannot invent a
statistic that is not in the ledger.

Uses the same GitHub Models endpoint as the course samples:

    export GITHUB_TOKEN=...            # a GitHub PAT with models access
    python advisors_llm.py "Which West African civs could anchor an AfCFTA manufacturing corridor?"
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from openai import OpenAI

DATA = Path(__file__).resolve().parents[1] / "web" / "data"
CIVS = {c["iso"]: c for c in json.loads((DATA / "countries.json").read_text())}
CITIES = json.loads((DATA / "cities.json").read_text())
SOURCES = {s["id"]: f"{s['name']} — {s['publisher']}" for s in json.loads((DATA / "sources.json").read_text())}
NAMES = {c["name"].lower(): iso for iso, c in CIVS.items()}

SKIP = {"briefings", "years", "growth_path"}


def get_civ(country: str) -> str:
    """All indicators and the nine advisor briefings for one country (name or ISO3)."""
    iso = country.upper() if country.upper() in CIVS else NAMES.get(country.lower())
    if not iso:
        return json.dumps({"error": f"unknown civ {country}"})
    c = {k: v for k, v in CIVS[iso].items() if k not in SKIP}
    c["briefings"] = CIVS[iso]["briefings"]
    return json.dumps(c, default=str)


def rank(indicator: str, top: int = 10, ascending: bool = False) -> str:
    """Rank all 55 civs on one numeric indicator key (e.g. gdp_usd, life_exp, iiag, elec_access)."""
    rows = [(c["name"], c.get(indicator)) for c in CIVS.values() if isinstance(c.get(indicator), (int, float))]
    rows.sort(key=lambda r: r[1], reverse=not ascending)
    return json.dumps({"indicator": indicator, "n": len(rows), "rows": rows[:top]})


def city(name: str) -> str:
    """City View for a city: districts, nickname, institutions, deposits, hazards."""
    hits = [c for c in CITIES if c["name"].lower() == name.lower()]
    return json.dumps(hits[0] if hits else {"error": f"no city {name} in the top 500"}, default=str)


TOOLS = {f.__name__: f for f in (get_civ, rank, city)}
SCHEMAS = [
    {"type": "function", "function": {"name": "get_civ", "description": get_civ.__doc__,
     "parameters": {"type": "object", "properties": {"country": {"type": "string"}}, "required": ["country"]}}},
    {"type": "function", "function": {"name": "rank", "description": rank.__doc__,
     "parameters": {"type": "object", "properties": {"indicator": {"type": "string"}, "top": {"type": "integer"},
                                                     "ascending": {"type": "boolean"}}, "required": ["indicator"]}}},
    {"type": "function", "function": {"name": "city", "description": city.__doc__,
     "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
]
SYSTEM = ("You are the Grand Vizier of Africa Civ, a strategy advisor. Answer ONLY from tool results. "
          "After every number, cite its source id in brackets, e.g. [wdi]. If the data cannot answer, say what is missing. "
          "Separate measured facts from your inference. Known source ids: " + json.dumps(SOURCES))


def ask(question: str, model: str = os.environ.get("AFCIV_MODEL", "gpt-4o-mini")) -> str:
    client = OpenAI(api_key=os.environ["GITHUB_TOKEN"], base_url="https://models.inference.ai.azure.com/")
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for _ in range(8):   # bounded tool loop
        r = client.chat.completions.create(model=model, messages=msgs, tools=SCHEMAS)
        m = r.choices[0].message
        if not m.tool_calls:
            return m.content
        msgs.append(m)
        for tc in m.tool_calls:
            out = TOOLS[tc.function.name](**json.loads(tc.function.arguments))
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": out[:12000]})
    return "Stopped after 8 tool rounds."


if __name__ == "__main__":
    print(ask(" ".join(sys.argv[1:]) or "Which three civs have the strongest science base relative to population?"))
