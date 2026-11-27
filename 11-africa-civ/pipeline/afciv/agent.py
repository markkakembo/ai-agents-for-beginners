"""Minimal agent runtime for the Africa Civ pipeline.

This file maps the course's agentic patterns onto a data pipeline:

* Lesson 04 (tool use)        -> every agent acts only through registered Tools
                                  (http_get, raster_read, ...), each call logged.
* Lesson 05 (agentic RAG)      -> advisors answer from the retrieved, cited data
                                  store, never from model memory.
* Lesson 06 (trustworthy)      -> a Ledger records provenance for every number;
                                  the Verifier agent can veto a build.
* Lesson 07 (planning)         -> the Orchestrator plans a DAG of tasks from
                                  declared inputs/outputs and runs it in order.
* Lesson 08 (multi-agent)      -> Scouts, Cartographer, Reconciler, Translator,
                                  Advisors and Verifier each own one concern.
* Lesson 09 (metacognition)    -> each agent returns a self-report (coverage,
                                  warnings), and the run writes a reflection.

The agents are deterministic by default so the build is reproducible and free;
an LLM can be bolted on (see advisors_llm.py) for narrative output only.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import requests

ROOT = Path(__file__).resolve().parents[2]          # 11-africa-civ/
CACHE = ROOT / ".cache"
RAW = CACHE / "raw"
WORK = CACHE / "work"
WEB_DATA = ROOT / "web" / "data"
for p in (RAW, WORK, WEB_DATA):
    p.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "africa-civ-open-data-pipeline/1.0 (educational; ai-agents-for-beginners)"}


# --------------------------------------------------------------------------- ledger
@dataclass
class SourceRecord:
    id: str
    name: str
    publisher: str
    kind: str              # "african" (intra-continental) | "international" | "open-geo"
    url: str
    used_for: str
    license: str = ""
    retrieved: str = ""
    n_records: int = 0
    notes: str = ""


class Ledger:
    """Provenance ledger: every source an agent touches is registered here and
    published to web/data/sources.json (the '?' panel in the app)."""

    def __init__(self):
        self.sources: dict[str, SourceRecord] = {}
        self.events: list[dict] = []

    def register(self, rec: SourceRecord):
        rec.retrieved = rec.retrieved or time.strftime("%Y-%m-%d")
        self.sources[rec.id] = rec
        return rec

    def count(self, sid: str, n: int, notes: str | None = None):
        if sid in self.sources:
            self.sources[sid].n_records = n
            if notes:
                self.sources[sid].notes = notes

    def log(self, agent: str, msg: str, level: str = "info"):
        e = {"t": round(time.time(), 1), "agent": agent, "level": level, "msg": msg}
        self.events.append(e)
        print(f"[{agent:>12}] {'!! ' if level != 'info' else ''}{msg}", flush=True)

    def dump(self):
        out = [s.__dict__ for s in sorted(self.sources.values(), key=lambda s: (s.kind, s.publisher))]
        (WEB_DATA / "sources.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
        (WORK / "run_log.json").write_text(json.dumps(self.events, indent=1))


LEDGER = Ledger()


# --------------------------------------------------------------------------- tools
@dataclass
class Tool:
    name: str
    fn: Callable[..., Any]
    description: str

    def __call__(self, *a, **kw):
        return self.fn(*a, **kw)


def _cache_path(url: str, suffix: str = "") -> Path:
    h = hashlib.sha1(url.encode()).hexdigest()[:16]
    tail = Path(urllib.parse.urlparse(url).path).name[:40] or "index"
    return RAW / f"{h}_{tail}{suffix}"


def http_get(url: str, *, params: dict | None = None, as_json: bool = False,
             retries: int = 4, timeout: int = 120, binary: bool = False, headers: dict | None = None):
    """Cached HTTP GET with retry/backoff. Raw responses land in .cache/raw."""
    full = url + ("?" + urllib.parse.urlencode(params) if params else "")
    path = _cache_path(full)
    if path.exists() and path.stat().st_size > 0:
        data = path.read_bytes()
    else:
        last = None
        for i in range(retries):
            try:
                r = requests.get(full, headers={**UA, **(headers or {})}, timeout=timeout)
                if r.status_code == 200:
                    data = r.content
                    path.write_bytes(data)
                    break
                last = f"HTTP {r.status_code}"
                if r.status_code in (400, 401, 403, 404):
                    break
                if r.status_code == 429:   # honour rate limits
                    time.sleep(float(r.headers.get("Retry-After", 5)) + 2 * i)
            except requests.RequestException as e:  # network hiccup -> back off
                last = str(e)
            time.sleep(1.5 * 2 ** i)
        else:
            raise RuntimeError(f"GET failed {full}: {last}")
        if not path.exists():
            raise RuntimeError(f"GET failed {full}: {last}")
    if binary:
        return data
    return json.loads(data) if as_json else data.decode("utf-8", "replace")


HTTP = Tool("http_get", http_get, "Fetch a URL (cached, retried) and return text/JSON/bytes")


# --------------------------------------------------------------------------- agents
@dataclass
class Report:
    agent: str
    ok: bool = True
    coverage: dict = field(default_factory=dict)   # e.g. {"countries": 55, "missing": [...]}
    warnings: list = field(default_factory=list)
    outputs: list = field(default_factory=list)


class Agent:
    """An agent owns one concern, declares its inputs/outputs (used by the
    planner) and acts through tools. `run` returns a self-assessment Report."""

    name = "agent"
    role = ""
    needs: tuple[str, ...] = ()
    makes: tuple[str, ...] = ()

    def __init__(self, blackboard: dict):
        self.bb = blackboard              # shared memory between agents
        self.report = Report(self.name)

    def log(self, msg: str, level: str = "info"):
        LEDGER.log(self.name, msg, level)
        if level != "info":
            self.report.warnings.append(msg)

    def run(self) -> Report:  # pragma: no cover - interface
        raise NotImplementedError


def save_work(name: str, obj):
    (WORK / name).write_text(json.dumps(obj, ensure_ascii=False))


def load_work(name: str):
    p = WORK / name
    return json.loads(p.read_text()) if p.exists() else None
