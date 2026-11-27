"""Historian agent: the per-civ Almanac.

  independence  - date, colonial name and power, first head of state, path to
                  independence (Decolonisation of Africa table, compiled from
                  national and colonial records)
  leaders       - every holder of the office Wikidata lists as the country's
                  head of state / head of government, with start and end dates
  peoples       - politically relevant ethnic groups and their power status
                  (ETH Zürich Ethnic Power Relations 2021) and living languages
                  (Glottolog 5). No dataset counts "tribes" or clans uniformly;
                  EPR's groups are clan families where clans are the political unit
                  (e.g. Somalia).
  genocides     - events located in the country in Wikipedia's List of genocides,
                  with period and the range of estimated deaths
  projections   - World Bank population projections 2030/2040/2050 and the World
                  Bank Global Economic Prospects GDP growth forecasts
  diaspora      - UN DESA International Migrant Stock 2024: emigrants abroad,
                  share of population, top destinations, change since 1990
"""
from __future__ import annotations

import io
import json
import re
from collections import defaultdict

import pandas as pd

from .agent import Agent, LEDGER, SourceRecord, http_get, save_work
from .config import COUNTRIES, ISO
from .scouts import ISO2, WIKI, _num, to_iso, wiki_tables

POWERS = ["United Kingdom", "France", "Belgium", "Portugal", "Spanish State", "Spain", "Kingdom of Italy", "Italy",
          "German Empire", "Ottoman Empire", "South Africa", "Egypt", "Ethiopia", "Sudan", "United States", "Netherlands"]
UA_WD = {"User-Agent": "africa-civ-open-data-pipeline/1.0 (educational; ai-agents-for-beginners course)",
         "Accept": "application/sparql-results+json"}
EPR_ALIAS = {"Congo, DRC": "COD", "Congo": "COG", "Cote D'Ivoire": "CIV", "Ivory Coast": "CIV", "Zaire": "COD",
             "Tanzania": "TZA", "Gambia": "GMB", "Swaziland": "SWZ", "Guinea-Bissau": "GNB", "Cape Verde": "CPV",
             "Central African Republic": "CAF", "Equatorial Guinea": "GNQ", "South Sudan": "SSD"}


class Historian(Agent):
    name = "historian"
    role = "Per-civ almanac: independence, leaders, peoples, genocides, projections, diaspora."
    needs = ("country_stats",)
    makes = ("almanac",)

    def run(self):
        A = {iso: {} for iso in ISO}
        for step in (self.flags, self.independence, self.leaders, self.peoples, self.languages, self.genocides,
                     self.projections, self.diaspora):
            try:
                step(A)
            except Exception as e:   # one failed source must not sink the almanac
                self.log(f"{step.__name__} failed: {e}", "warn")
        self.bb["almanac"] = A
        cov = {k: sum(1 for v in A.values() if v.get(k)) for k in
               ("independence", "heads_of_state", "groups", "languages", "genocides", "projection", "diaspora")}
        self.report.coverage = cov
        save_work("almanac.json", A)
        return self.report

    # ------------------------------------------------------------- flags
    def flags(self, A):
        from .agent import WEB_DATA
        LEDGER.register(SourceRecord("flags", "National flags (SVG, 4:3)", "flag-icons by Panayiotis Lipiridis (lipis/flag-icons)",
                                     "open-geo", "https://github.com/lipis/flag-icons", "Flag overlays on the map, Almanac and Civ panel",
                                     "MIT"))
        out = WEB_DATA.parent / "flags"
        out.mkdir(exist_ok=True)
        inv = {v: k for k, v in ISO2.items()}
        n = 0
        for iso in ISO:
            cc = inv[iso].lower()
            svg = http_get(f"https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/{cc}.svg")
            if "<svg" not in svg:
                self.log(f"flag {iso}: not an SVG", "warn")
                continue
            (out / f"{iso}.svg").write_text(svg)
            A[iso]["flag"] = f"flags/{iso}.svg"
            n += 1
        LEDGER.count("flags", n)
        self.log(f"flags: {n}")

    # ------------------------------------------------------------- independence
    def independence(self, A):
        LEDGER.register(SourceRecord("decolonisation", "Independence dates and colonial powers",
                                     "National records / colonial archives (compiled, Decolonisation of Africa)", "african",
                                     WIKI + "Decolonisation_of_Africa", "Almanac: independence, colonial power, first head of state",
                                     "CC BY-SA"))
        ts = [x for x in wiki_tables("Decolonisation_of_Africa") if any("Colonial power" in str(c) for c in x.columns)]
        for x in ts:
            x.columns = [re.sub(r"\[.*?\]", "", str(c)).strip() for c in x.columns]
        t = pd.concat(ts, ignore_index=True)
        clean = lambda v: re.sub(r"\[.*?\]", "", str(v)).strip() if pd.notna(v) else ""
        historic = {"Union of South Africa": "ZAF", "Kingdom of Egypt": "EGY", "Emirate of Cyrenaica": "LBY", "Kingdom of Libya": "LBY",
                    "Republic of Sudan": "SDN", "Kingdom of Tunisia": "TUN", "Dominion of Ghana": "GHA", "Mali Federation": "MLI",
                    "Malagasy Republic": "MDG", "State of Somaliland": "SOM", "Somali Republic": "SOM", "First Congolese Republic": "COD",
                    "Republic of Dahomey": "BEN", "Upper Volta": "BFA", "Federation of Nigeria": "NGA", "Tanganyika": "TZA",
                    "Kingdom of Burundi": "BDI", "Sultanate of Zanzibar": "TZA", "Rhodesia Zimbabwe": "ZWE",
                    "People's Republic of Mozambique": "MOZ", "State of the Comoros": "COM", "People's Republic of Angola": "AGO"}
        primary = {"LBY": "Kingdom of Libya", "SOM": "Somali Republic", "TZA": "Tanganyika"}
        date_re = re.compile(r"\d{1,2} [A-Z][a-z]+ \d{4}")
        n = 0
        for _, r in t.iterrows():
            nm = clean(r["Country"])
            iso = historic[nm] if nm in historic else to_iso(nm)
            if not iso:
                continue
            raw = clean(r["Independence date"])
            dates = date_re.findall(raw)
            # headline = first post-1945 date not marked de jure; else the first date
            cand = [d for d in dates if int(d[-4:]) >= 1945 and not re.search(re.escape(d) + r"\s*\(de jure\)", raw)]
            head = (cand or dates or [raw])[0]
            chain = clean(r["Colonial power"])
            powers = [pw for pw in POWERS if pw in chain]
            powers = [pw for pw in powers if not any(pw != o and pw in o for o in powers)]       # "Spain" inside "Spanish State"
            powers.sort(key=chain.find)
            # the power left at the headline date: drop pre-1919 empires when a later power follows
            from_ = [pw for pw in powers if not (int(head[-4:]) >= 1945 and pw in ("German Empire", "Ottoman Empire") and len(powers) > 1)] if head[-4:].isdigit() else powers
            rec = dict(name_then=nm, date=head, date_text=raw, from_power=" & ".join(from_) or chain, colonial_name=clean(r["Colonial name"]),
                       power=clean(r["Colonial power"]), first_leader=clean(r.get("First head of state")),
                       via=clean(r.get("Independence won through")))
            prev = A[iso].get("independence")
            if prev and primary.get(iso) and nm != primary[iso]:
                prev.setdefault("also", []).append(f"{nm}: {rec['date']} from {rec['power']}")
                continue
            if prev:
                rec.setdefault("also", []).append(f"{prev['name_then']}: {prev['date']} from {prev['power']}")
            A[iso]["independence"] = rec
            n += 1
            if nm == "Mali Federation" and not A["SEN"].get("independence"):
                A["SEN"]["independence"] = dict(rec, also=["Left the Mali Federation on 20 August 1960"])
        LEDGER.count("decolonisation", n)
        self.log(f"independence records: {n}")

    # ------------------------------------------------------------- leaders
    def leaders(self, A):
        LEDGER.register(SourceRecord("wikidata", "Office holders: heads of state and government", "Wikidata (structured, CC0)",
                                     "international", "https://query.wikidata.org/",
                                     "Almanac: every president / monarch / prime minister with dates", "CC0"))
        import time as _t
        rows = defaultdict(lambda: defaultdict(dict))
        offices = defaultdict(dict)
        # stage 1: the office items each country names as head of state (P1906) / government (P1313)
        vals = " ".join(f'"{i}"' for i in ISO)
        q1 = f"""SELECT ?iso ?hos ?hosLabel ?hog ?hogLabel WHERE {{ VALUES ?iso {{ {vals} }} ?c wdt:P298 ?iso .
  OPTIONAL {{ ?c wdt:P1906 ?hos }} OPTIONAL {{ ?c wdt:P1313 ?hog }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""
        js = http_get("https://query.wikidata.org/sparql", params={"query": q1, "format": "json"}, as_json=True,
                      timeout=90, headers=UA_WD)
        office_of = defaultdict(dict)
        for b_ in js["results"]["bindings"]:
            iso = b_["iso"]["value"]
            for role, k in (("head of state", "hos"), ("head of government", "hog")):
                if k in b_:
                    office_of[iso][role] = (b_[k]["value"].rsplit("/", 1)[-1], b_[k + "Label"]["value"])
        # stage 2: holders of each office (a constant subject keeps the query fast)
        for iso, roles in office_of.items():
            if roles.get("head of government") and roles.get("head of state") and roles["head of government"][0] == roles["head of state"][0]:
                roles.pop("head of government")      # presidential systems: one office does both jobs
            for role, (qid, label) in roles.items():
                q = f"""SELECT ?personLabel ?start ?end WHERE {{ ?person p:P39 ?st . ?st ps:P39 wd:{qid} .
  OPTIONAL {{ ?st pq:P580 ?start }} OPTIONAL {{ ?st pq:P582 ?end }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""
                try:
                    js = http_get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"}, as_json=True,
                                  timeout=60, headers=UA_WD)
                except RuntimeError as e:
                    self.log(f"leaders {iso} {role}: {e}", "warn")
                    continue
                _t.sleep(0.3)
                offices[iso][role] = label
                for b_ in js["results"]["bindings"]:
                    name = b_["personLabel"]["value"]
                    if re.fullmatch(r"Q\d+", name):
                        continue
                    start = b_.get("start", {}).get("value", "")[:10]
                    end = b_.get("end", {}).get("value", "")[:10]
                    rows[iso][role][(name, start)] = dict(name=name, start=start, end=end)
        for iso in ISO:
            for role, field in (("head of state", "heads_of_state"), ("head of government", "heads_of_government")):
                terms = sorted(rows[iso][role].values(), key=lambda t: t["start"] or "9999")
                if not terms:
                    continue
                # merge repeated terms of the same person into one line
                people = {}
                for t in terms:
                    p = people.setdefault(t["name"], dict(name=t["name"], terms=[]))
                    p["terms"].append(f"{t['start'][:4] or '?'}–{t['end'][:4]}")
                ordered = sorted(people.values(), key=lambda p: p["terms"][0])
                A[iso][field] = dict(office=offices[iso][role], count=len(ordered), people=ordered)
        n = sum(1 for v in A.values() if v.get("heads_of_state"))
        LEDGER.count("wikidata", sum(len(v.get("heads_of_state", {}).get("people", [])) for v in A.values()))
        self.log(f"leaders: head-of-state lists for {n} civs, head-of-government lists for "
                 f"{sum(1 for v in A.values() if v.get('heads_of_government'))}")

    # ------------------------------------------------------------- peoples
    def peoples(self, A):
        LEDGER.register(SourceRecord("epr", "Ethnic Power Relations core dataset 2021", "ETH Zürich, International Conflict Research",
                                     "international", "https://icr.ethz.ch/data/epr/core/",
                                     "Almanac: politically relevant ethnic groups, population share and access to power",
                                     "Free for academic use with citation (Vogt et al. 2015)"))
        e = pd.read_csv(io.StringIO(http_get("https://icr.ethz.ch/data/epr/core/EPR-2021.csv")))
        e = e[e["to"] == e["to"].max()]
        n = 0
        for state, d in e.groupby("statename"):
            iso = EPR_ALIAS.get(state) or to_iso(state)
            if iso not in COUNTRIES:
                continue
            groups = [dict(name=r.group, share=round(float(r["size"]) * 100, 1) if pd.notna(r["size"]) else None,
                           status=str(r.status).title()) for _, r in d.sort_values("size", ascending=False).iterrows()]
            A[iso]["groups"] = dict(count=len(groups), period=f"{int(d['from'].min())}–{int(d['to'].max())}", list=groups)
            n += 1
        LEDGER.count("epr", n)
        self.log(f"EPR ethnic groups: {n} civs")

    def languages(self, A):
        LEDGER.register(SourceRecord("glottolog", "Glottolog 5 languoid catalogue", "Max Planck Institute for Evolutionary Anthropology",
                                     "international", "https://glottolog.org/",
                                     "Almanac: number of languages spoken in each country (proxy for ethnolinguistic diversity)",
                                     "CC BY 4.0"))
        allg = pd.read_csv(io.StringIO(http_get("https://raw.githubusercontent.com/glottolog/glottolog-cldf/master/cldf/languages.csv")))
        names = dict(zip(allg.ID, allg.Name))
        g = allg[(allg.Level == "language") & allg.Countries.notna()]
        count, fams = defaultdict(int), defaultdict(lambda: defaultdict(int))
        for _, r in g.iterrows():
            for cc in str(r.Countries).split(";"):
                iso = ISO2.get(cc.strip())
                if iso:
                    count[iso] += 1
                    if pd.notna(r.Family_ID):
                        fams[iso][names.get(r.Family_ID, r.Family_ID)] += 1
        for iso, k in count.items():
            A[iso]["languages"] = dict(count=k, families=len(fams[iso]),
                                       top_families=sorted(fams[iso].items(), key=lambda kv: -kv[1])[:4])
        LEDGER.count("glottolog", sum(count.values()))
        self.log(f"languages: {len(count)} civs")

    # ------------------------------------------------------------- genocides
    def genocides(self, A):
        LEDGER.register(SourceRecord("genocides", "List of genocides (events, periods, estimated deaths)",
                                     "Compiled from scholarly and legal sources (Wikipedia list)", "international",
                                     WIKI + "List_of_genocides", "Almanac: genocides and genocidal massacres located in each civ",
                                     "CC BY-SA"))
        t = [x for x in wiki_tables("List_of_genocides") if x.shape[0] > 20][0]
        t = t.iloc[:, :6]
        t.columns = ["event", "location", "from", "to", "low", "high"]
        clean = lambda v: re.sub(r"\[.*?\]", "", str(v)).strip() if pd.notna(v) else ""
        names = {iso: [COUNTRIES[iso][0]] for iso in ISO}
        extra = {"COD": ["Congo Free State", "Democratic Republic of the Congo", "DR Congo", "Zaire"], "NAM": ["German South West Africa"],
                 "CIV": ["Ivory Coast"], "TZA": ["German East Africa", "Tanganyika"], "COG": ["Republic of the Congo"],
                 "SDN": ["Darfur"], "SOM": ["Somaliland"], "ZWE": ["Rhodesia", "Matabeleland"], "LBY": ["Italian Libya", "Cyrenaica"],
                 "CAF": ["Central African Republic"], "SSD": ["South Sudan"], "ETH": ["Tigray"], "BDI": ["Burundi"]}
        for k, v in extra.items():
            names[k] += v
        n = 0
        for _, r in t.iterrows():
            loc, ev = clean(r["location"]), clean(r["event"])
            if not loc or loc == "nan" or not re.match(r"^\d{3,4}", clean(r["from"])):
                continue   # the table interleaves full-width description rows
            drc = re.compile(r"Democratic Republic of the Congo|Congo Free State|DR Congo|Zaire")
            loc_wo_drc = drc.sub("", loc)
            hits = []
            for iso, ns in names.items():
                text = loc_wo_drc if iso == "COG" else loc
                if any(re.search(r"\b" + re.escape(x) + r"\b", text) for x in ns):
                    hits.append(iso)
            for iso in hits:
                A[iso].setdefault("genocides", []).append(dict(event=ev[:160], location=loc[:120], start=clean(r["from"]),
                                                               end=clean(r["to"]), low=clean(r["low"])[:40], high=clean(r["high"])[:40], tier="list"))
                n += 1
        # second tier: events Wikidata classifies as genocide (instance of Q41397), located in a civ
        vals = " ".join(f'"{i}"' for i in ISO)
        q = f"""SELECT DISTINCT ?e ?eLabel ?iso ?start ?pt WHERE {{
  VALUES ?iso {{ {vals} }} ?c wdt:P298 ?iso .
  ?e wdt:P31 wd:Q41397 ; wdt:P17 ?c .
  OPTIONAL {{ ?e wdt:P580 ?start }} OPTIONAL {{ ?e wdt:P585 ?pt }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""
        try:
            js = http_get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"}, as_json=True,
                          timeout=120, headers=UA_WD)
            for b_ in js["results"]["bindings"]:
                iso, ev = b_["iso"]["value"], b_["eLabel"]["value"]
                if re.fullmatch(r"Q\d+", ev):
                    continue
                have = " ".join(g["event"].lower() for g in A[iso].get("genocides", []))
                yr = (b_.get("start") or b_.get("pt") or {}).get("value", "")[:4]
                if ev.lower()[:12] in have or any(g.get("tier") == "list" and g["start"][:4] == yr for g in A[iso].get("genocides", [])):
                    continue   # same event already in the main list
                A[iso].setdefault("genocides", []).append(dict(event=ev, location="", start=yr, end="", low="", high="",
                                                               tier="wikidata"))
                n += 1
        except RuntimeError as e:
            self.log(f"wikidata genocide query: {e}", "warn")
        LEDGER.count("genocides", n)
        self.log(f"genocide entries attached: {n} across {sum(1 for v in A.values() if v.get('genocides'))} civs")

    # ------------------------------------------------------------- projections
    def projections(self, A):
        LEDGER.register(SourceRecord("wb_proj", "Population estimates and projections; Global Economic Prospects forecasts",
                                     "World Bank (HNP projections; GEP)", "international",
                                     "https://datacatalog.worldbank.org/", "Almanac: population to 2050, GDP growth forecasts",
                                     "CC BY 4.0"))
        codes = ";".join(i for i in ISO if i != "ESH")
        P = defaultdict(dict)
        for ind, key in (("SP.POP.TOTL", "pop"), ("SP.POP.0014.TO.ZS", "young"), ("SP.URB.TOTL.IN.ZS", "urban")):
            js = http_get(f"https://api.worldbank.org/v2/country/{codes}/indicator/{ind}",
                          params={"source": 40, "format": "json", "date": "2025:2050", "per_page": 20000}, as_json=True)
            for r in js[1] or []:
                if r["value"] is not None and r["date"] in ("2025", "2030", "2040", "2050"):
                    P[r["countryiso3code"]][f"{key}_{r['date']}"] = r["value"]
        js = http_get(f"https://api.worldbank.org/v2/country/{codes}/indicator/NYGDPMKTPKDZ",
                      params={"source": 27, "format": "json", "date": "2024:2028", "per_page": 5000}, as_json=True)
        for r in js[1] or []:
            if r["value"] is not None:
                P[r["countryiso3code"]][f"growth_{r['date']}"] = r["value"]
        for iso, p in P.items():
            if iso in A and p:
                if p.get("pop_2025") and p.get("pop_2050"):
                    p["pop_change_pct"] = round(100 * (p["pop_2050"] / p["pop_2025"] - 1), 1)
                gs = [p.get(f"growth_{y}") for y in ("2026", "2027", "2028") if p.get(f"growth_{y}") is not None]
                if gs:
                    p["growth_avg_26_28"] = round(sum(gs) / len(gs), 1)
                A[iso]["projection"] = p
        LEDGER.count("wb_proj", len(P))
        self.log(f"projections: {len(P)} civs")

    # ------------------------------------------------------------- diaspora
    def diaspora(self, A):
        LEDGER.register(SourceRecord("undesa_ims", "International Migrant Stock 2024 (by destination and origin)",
                                     "UN DESA Population Division", "international",
                                     "https://www.un.org/development/desa/pd/content/international-migrant-stock",
                                     "Almanac: diaspora size, top destination countries, growth since 1990", "UN terms of use"))
        raw = http_get("https://www.un.org/development/desa/pd/sites/www.un.org.development.desa.pd/files/"
                       "undesa_pd_2024_ims_stock_by_sex_destination_and_origin.xlsx", binary=True, timeout=600)
        d = pd.read_excel(io.BytesIO(raw), sheet_name="Table 1", header=10)
        d.columns = ["idx", "dest", "notes", "dtype", "dest_code", "origin", "origin_code"] + [str(c) for c in d.columns[7:]]
        y24 = d.columns[7:][[str(c).startswith("2024") for c in d.columns[7:]].index(True)]
        y90 = d.columns[7]
        d["origin_iso"] = d.origin.map(lambda s: to_iso(s) if isinstance(s, str) else None)
        stats = self.bb["country_stats"]
        n = 0
        for iso, x in d[d.origin_iso.notna()].groupby("origin_iso"):
            world = x[x.dest_code == 900]
            if world.empty:
                continue
            total, t90 = float(world[y24].iloc[0]), float(world[y90].iloc[0] or 0)
            dests = x[(x.dest_code < 900) & x.dest.map(lambda s: isinstance(s, str))]
            dests = dests[dests.dest.map(lambda s: not re.search(r"Africa|Asia|Europe|America|Oceania|World|income|countries|Caribbean|Melanesia|Micronesia|Polynesia|region", s, re.I))]
            top = dests.sort_values(y24, ascending=False).head(6)
            in_africa = dests[dests.dest.map(lambda s: to_iso(s) is not None)][y24].sum()
            pop = stats.get(iso, {}).get("pop_wb")
            A[iso]["diaspora"] = dict(
                emigrants_2024=round(total), emigrants_1990=round(t90),
                pct_of_pop=round(100 * total / pop, 1) if pop else None,
                in_africa_pct=round(float(100 * in_africa / total), 1) if total else None,
                top=[dict(country=re.sub(r"\*", "", r.dest).strip(), n=round(float(r[y24]))) for _, r in top.iterrows()],
                remittances_usd=stats.get(iso, {}).get("remit_usd"), remit_gdp=stats.get(iso, {}).get("remit_gdp"))
            n += 1
        LEDGER.count("undesa_ims", n)
        self.log(f"diaspora: {n} civs")
