"""Orchestrator (lesson 07 planning + lesson 08 multi-agent).

The planner topologically sorts agents by their declared needs/makes, runs
them against a shared blackboard, collects their self-reports, lets the
Verifier veto the build, then exports compact JSON for the web app.

    python run.py            # full build (cached downloads in ../.cache)
    python run.py --plan     # just print the plan
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

sys.path.insert(0, __import__("os").path.dirname(__file__))

from afciv.agent import LEDGER, WEB_DATA, WORK                     # noqa: E402
from afciv.advisors import ADVISORS, AdvisorCouncil                 # noqa: E402
from afciv.cartographer import D, Cartographer                      # noqa: E402
from afciv.config import COUNTRIES, ISO, RECS, REC_NOTES, PROJ, GRID_SPACING_KM  # noqa: E402
from afciv.reconciler import Reconciler, xy_km                       # noqa: E402
from afciv.scouts import (AfricaScout, FaithScout, HazardScout, HeritageScout,  # noqa: E402
                          InfraScout, KnowledgeScout, StatsScout)
from afciv.translator import (DISTRICT_RULES, TERRAIN, TERRAIN_RULES,  # noqa: E402
                              WONDER_RULES, YIELD_RULES, Translator)
from afciv.verifier import Verifier                                  # noqa: E402
from afciv.epidemics import DHS_IND, DHSScout, EpidemicScout          # noqa: E402
from afciv.landmarks import Geographer                               # noqa: E402
from afciv.almanac import Historian                                  # noqa: E402
from afciv.peoples import RELIGIONS, Ethnographer                    # noqa: E402

AGENTS = [Verifier, AdvisorCouncil, Translator, Reconciler, Cartographer, StatsScout, AfricaScout,
          FaithScout, InfraScout, HazardScout, KnowledgeScout, HeritageScout, DHSScout, EpidemicScout, Geographer, Historian, Ethnographer]


def plan(agents):
    """Topological sort on needs -> makes (Kahn)."""
    made_by = {m: a for a in agents for m in a.makes}
    order, done, pending = [], set(), list(agents)
    while pending:
        ready = [a for a in pending if all(made_by.get(n) in done or n not in made_by for n in a.needs)]
        if not ready:
            raise RuntimeError(f"cycle or missing producer among {[a.name for a in pending]}")
        ready.sort(key=lambda a: a.name)
        for a in ready:
            order.append(a)
            done.add(a)
            pending.remove(a)
    return order


def r1(a, d=1):
    return [None if (v is None or (isinstance(v, float) and np.isnan(v))) else round(float(v), d) for v in a]


def export(bb):
    g, H, civ = bb["grid"], bb["hex"], bb["civ"]
    iso_list = ISO
    ci = {c: i for i, c in enumerate(iso_list)}
    n = len(g["q"])
    feat = (np.minimum(g["river"], 3).astype(int)            # bits 0-1 river class
            | (civ["hills"].astype(int) << 2)
            | (H["rail"].astype(int) << 3)
            | ((H["ports"] > 0).astype(int) << 4)
            | ((H["airports"] > 0).astype(int) << 5)
            | ((H["mines"] > 0).astype(int) << 6))
    hexes = dict(
        n=n, q=g["q"].tolist(), r=g["r"].tolist(),
        c=[ci[c] for c in g["iso"]], a=g["adm"].tolist(),
        t=civ["terrain"].tolist(), f=feat.tolist(),
        e=np.nan_to_num(g["elev"]).round().astype(int).tolist(),
        p=np.round(H["pop"]).astype(int).tolist(),
        gold=np.round(H["gdp"] / 1e6, 1).tolist(),            # US$ million
        food=civ["food"].astype(int).tolist(), prod=civ["prod"].astype(int).tolist(),
        sci=civ["sci"].tolist(), cul=civ["culture"].astype(int).tolist(),
        pw=np.round(H["power_mw"]).astype(int).tolist(),
        qe=np.round(np.log10(1 + H["quake_energy"]), 2).tolist(),
        crop=(H["LC"]["crop"] * 100).round().astype(int).tolist(),
        tree=(H["LC"]["tree"] * 100).round().astype(int).tolist(),
    )
    def q10(a):
        a = np.asarray(a, float)
        return np.where(np.isfinite(a), np.round(a * 10), -1).astype(int).tolist()
    hexes["dhs"] = {k: q10(v) for k, v in bb["dhs"]["values"].items()}
    hexes["pf"] = q10(bb["epidemics"]["malaria_pfpr"])
    PE = bb["peoples"]
    hexes["abr"] = PE["hex_reg"].tolist()
    hexes["egr"] = PE["hex_group"].tolist()
    (WEB_DATA / "peoples.json").write_text(json.dumps(dict(
        regions=[{k: v for k, v in r.items() if k not in ("adm",)} for r in PE["regions"]],
        homelands=PE["homelands"]), ensure_ascii=False, separators=(",", ":")))
    (WEB_DATA / "hexes.json").write_text(json.dumps(hexes, separators=(",", ":")))

    # countries
    C = bb["countries"]
    countries = []
    for c in iso_list:
        row = {k: v for k, v in C[c].items() if not isinstance(v, float) or not np.isnan(v)}
        E = bb["epidemics"]
        row["cholera"] = E["cholera"].get(c)
        row["cholera_2020_24"] = (E["cholera"].get(c) or {}).get("cases_2020_24")
        row["mpox"] = E["mpox"].get(c)
        row["mpox_cases"] = (E["mpox"].get(c) or {}).get("cases")
        row["ebola_outbreaks"] = sum(1 for o in E["ebola"] if o["iso"] == c)
        row["ebola_cases"] = sum(o["cases"] or 0 for o in E["ebola"] if o["iso"] == c)
        row["dhs_surveys"] = bb["dhs"]["surveys"].get(c, {})
        row["almanac"] = bb["almanac"].get(c, {})
        alm = row["almanac"]
        row["indep_year"] = int(alm["independence"]["date"][-4:]) if alm.get("independence") and alm["independence"]["date"][-4:].isdigit() else None
        row["leaders_hos"] = (alm.get("heads_of_state") or {}).get("count")
        row["epr_groups"] = (alm.get("groups") or {}).get("count")
        row["languages"] = (alm.get("languages") or {}).get("count")
        row["pop_2050"] = (alm.get("projection") or {}).get("pop_2050")
        row["pop_change_2050"] = (alm.get("projection") or {}).get("pop_change_pct")
        row["growth_fcst"] = (alm.get("projection") or {}).get("growth_avg_26_28")
        row["diaspora"] = (alm.get("diaspora") or {}).get("emigrants_2024")
        row["diaspora_pct"] = (alm.get("diaspora") or {}).get("pct_of_pop")
        row.update(iso=c, name=COUNTRIES[c][0], briefings=bb["briefings"][c], years=bb["stat_years"].get(c, {}),
                   calibration=bb["calibration"].get(c))
        countries.append(row)
    (WEB_DATA / "countries.json").write_text(json.dumps(countries, ensure_ascii=False, default=float))

    # admin-1 regions
    regs = bb["regions"]
    adm, popw = g["adm"], H["pop"]
    A = len(g["adm_names"])
    layers = dict(bb["dhs"]["values"], pfpr=bb["epidemics"]["malaria_pfpr"])
    PE = bb["peoples"]
    R = PE["regions"]
    hr = PE["hex_reg"]
    def ab(f):
        return np.array([f(R[k]) if k >= 0 else np.nan for k in hr], float)
    layers["ab_muslim"] = ab(lambda r: r["rel"].get("muslim", np.nan) if r["rel"] else np.nan)
    layers["ab_christian"] = ab(lambda r: sum(r["rel"].get(x, 0) for x in ("catholic", "protestant", "christian_other")) if r["rel"] else np.nan)
    layers["ab_traditional"] = ab(lambda r: r["rel"].get("traditional", np.nan) if r["rel"] else np.nan)
    layers["ab_eth_frac"] = ab(lambda r: r["eth_frac"] if r["eth_frac"] is not None else np.nan)
    for k, v in layers.items():
        v = np.asarray(v, float)
        ok = (adm >= 0) & np.isfinite(v)
        num = np.bincount(adm[ok], v[ok] * popw[ok], A)
        den = np.bincount(adm[ok], popw[ok], A)
        for r in regs:
            r[("dhs_" + k) if k in DHS_IND else k] = round(float(num[r["id"]] / den[r["id"]]), 1) if den[r["id"]] > 0 else None
    (WEB_DATA / "regions.json").write_text(json.dumps(regs, ensure_ascii=False))

    # points
    def pts(items, keys, minf=None):
        out = []
        for p in items:
            if p.get("h", -1) < 0 or (minf and not minf(p)):
                continue
            x, y = xy_km([p["lon"]], [p["lat"]])
            d = {k: p.get(k) for k in keys}
            d.update(x=round(float(x[0]), 1), y=round(float(y[0]), 1), h=p["h"])
            out.append(d)
        return out

    P = bb["points"]
    points = dict(
        power=pts(P["power"], ["name", "iso", "mw", "fuel", "year"], lambda p: p["mw"] >= 20),
        airports=pts(P["airports"], ["name", "iso", "type", "iata"]),
        ports=pts(P["ports"], ["name", "iso"]),
        mines=pts(P["mines"], ["name", "iso", "commodity", "type"]),
        quakes=pts(bb["hazards"]["quakes"], ["mag", "time", "place"], lambda q: q["mag"] >= 6.0),
        institutions=pts(sorted(bb["science"]["institutions"], key=lambda r: -r["cites"])[:150],
                         ["name", "iso", "cites", "works", "h", "city"]),
    )
    for ins in points["institutions"]:
        ins.pop("h", None)
    wonders = []
    for w in bb["wonders"]:
        x, y = xy_km([w["lon"]], [w["lat"]])
        wonders.append(dict(w, x=round(float(x[0]), 1), y=round(float(y[0]), 1)))
    points["wonders"] = wonders
    eb = []
    for o in bb["epidemics"]["ebola"]:
        x, y = xy_km([o["lon"]], [o["lat"]])
        eb.append(dict(o, x=round(float(x[0]), 1), y=round(float(y[0]), 1)))
    points["ebola"] = eb
    (WEB_DATA / "landmarks.json").write_text(json.dumps(bb["landmarks"], ensure_ascii=False, separators=(",", ":")))
    (WEB_DATA / "points.json").write_text(json.dumps(points, ensure_ascii=False, default=float))
    (WEB_DATA / "cities.json").write_text(json.dumps(bb["cities"], ensure_ascii=False, default=float))

    # region labels (deserts, ranges) from Natural Earth
    from afciv.agent import RAW
    labels = []
    for f in json.load(open(RAW / "ne_10m_geography_regions_polys.geojson"))["features"]:
        p = f["properties"]
        if p.get("REGION") != "Africa" and p.get("region") != "Africa":
            continue
        if (p.get("SCALERANK") or p.get("scalerank") or 9) > 4:
            continue
        lon, lat = p.get("LABEL_X") or p.get("label_x"), p.get("LABEL_Y") or p.get("label_y")
        if lon is None:
            continue
        x, y = xy_km([lon], [lat])
        labels.append(dict(name=p.get("NAME") or p.get("name"), kind=p.get("FEATURECLA") or p.get("featurecla"),
                           x=round(float(x[0])), y=round(float(y[0])), rank=p.get("SCALERANK") or p.get("scalerank")))

    # flag anchor: Natural Earth label point of each country
    label_pts = {}
    from afciv.config import NE_TO_ISO
    for f in json.load(open(RAW / "ne_10m_admin_0_countries.geojson"))["features"]:
        pp = f["properties"]
        c = NE_TO_ISO.get(pp["ADM0_A3"], pp["ADM0_A3"])
        if c in COUNTRIES and pp["ADM0_A3"] != "SOL" and pp.get("LABEL_X") is not None:
            x, y = xy_km([pp["LABEL_X"]], [pp["LABEL_Y"]])
            label_pts[c] = dict(lx=round(float(x[0])), ly=round(float(y[0])), area=int(bb["countries"][c]["area_km2"]))

    meta = dict(
        built=time.strftime("%Y-%m-%d"), spacing_km=GRID_SPACING_KM, projection=PROJ,
        countries=[dict(iso=c, name=COUNTRIES[c][0], region=COUNTRIES[c][1], **label_pts.get(c, {})) for c in iso_list],
        adm=[dict(name=str(nm), iso=str(i)) for nm, i in zip(g["adm_names"], g["adm_iso"])],
        terrain=TERRAIN, recs=RECS, rec_notes=REC_NOTES,
        rules=dict(terrain=TERRAIN_RULES, yields=YIELD_RULES, districts=DISTRICT_RULES, wonders=WONDER_RULES,
                   population="Population pattern from Meta HRSL (ESA WorldCover where HRSL is missing), scaled so each country sums "
                              "to the World Bank/UN WPP 2024 estimate; the national statistics office figure is shown alongside."),
        advisors=[dict(key=k, title=t, yield_=y) for k, t, y in ADVISORS],
        dhs=[dict(key=k, id=v[0], label=v[1], unit=v[2], bad=v[3], countries=bb["dhs"]["coverage"].get(k, 0)) for k, v in DHS_IND.items()],
        verdict=bb["verdict"], labels=labels,
        reports={k: v for k, v in bb["reports"].items()},
        agents=[dict(name=a.name, role=a.role, needs=list(a.needs), makes=list(a.makes)) for a in plan(AGENTS)],
    )
    (WEB_DATA / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, default=str))
    LEDGER.dump()
    sizes = {p.name: f"{p.stat().st_size/1e6:.2f} MB" for p in WEB_DATA.glob("*.json")}
    print("exported", sizes)


def main():
    order = plan(AGENTS)
    print("PLAN:", " -> ".join(a.name for a in order))
    if "--plan" in sys.argv:
        return
    bb = {"reports": {}}
    for A in order:
        t = time.time()
        agent = A(bb)
        rep = agent.run()
        bb["reports"][A.name] = dict(ok=rep.ok, coverage=rep.coverage, warnings=rep.warnings[:20],
                                     seconds=round(time.time() - t, 1))
        LEDGER.log(A.name, f"done in {time.time()-t:.1f}s · coverage {rep.coverage}")
        if not rep.ok:
            LEDGER.dump()
            raise SystemExit(f"{A.name} vetoed the build: {rep.warnings}")
    export(bb)


if __name__ == "__main__":
    main()
