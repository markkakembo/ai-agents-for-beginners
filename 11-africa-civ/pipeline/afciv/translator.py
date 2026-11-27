"""Translator agent: converts reconciled data into Civilization language using
PUBLISHED rules (every rule string below is shown in the app).

Terrain  <- ESA WorldCover mix + relief + rivers.
Yields   <- Food: cropland share; Production: power MW + mineral deposits;
            Gold: GDP (WDI) split by population; Science: OpenAlex citations;
            Culture: World Heritage sites.
Districts<- real infrastructure / institutions near each city.
Wonders  <- ranked by explicit thresholds.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict

import numpy as np

from .agent import Agent, LEDGER, RAW
from .cartographer import D, FWD, xy_to_qr
from .config import COUNTRIES, ISO, NE_TO_ISO

TERRAIN = ["Grassland", "Plains", "Desert", "Floodplains", "Forest", "Rainforest", "Marsh", "Mangrove",
           "Lake", "Mountains", "Snow", "Urban sprawl"]
T = {name: i for i, name in enumerate(TERRAIN)}

TERRAIN_RULES = [
    "Lake: hex centre inside a Natural Earth lake polygon",
    "Mountains: elevation ≥ 3,000 m or relief (max-min within hex) ≥ 1,500 m",
    "Snow: WorldCover snow/ice ≥ 30%",
    "Urban sprawl: WorldCover built-up ≥ 25%",
    "Mangrove: WorldCover mangrove ≥ 15%",
    "Marsh: WorldCover herbaceous wetland ≥ 25%",
    "Desert: bare/sparse ≥ 50% — becomes Floodplains if a major river crosses it or cropland ≥ 15%",
    "Rainforest: tree cover ≥ 60% within 12° of the equator; Forest: tree cover ≥ 40% elsewhere",
    "Grassland vs Plains: grass+crop ≥ shrub → Grassland, otherwise Plains",
    "Hills (modifier): relief ≥ 450 m, or elevation ≥ 1,200 m with relief ≥ 250 m",
]
YIELD_RULES = {
    "Food": "Cropland share of the hex (ESA WorldCover) ×10, +1 if a river crosses it",
    "Production": "log2(1 + installed power MW, WRI GPPD) + 2 per USGS major mineral deposit",
    "Gold": "GDP (World Bank, current US$) split across hexes by calibrated population share",
    "Science": "log10 of OpenAlex citations of research institutions located in the hex",
    "Culture": "+3 per UNESCO World Heritage site in the hex",
    "Faith": "National religious composition (Pew 2020) — no subnational data published",
}
DISTRICT_RULES = {
    "Government Plaza": "National capital (Natural Earth)",
    "Campus": "Research institutions within 30 km with ≥ 50,000 OpenAlex citations combined",
    "Harbor": "Natural Earth port within 25 km",
    "Aerodrome": "Large airport, or ≥ 2 scheduled-service airports, within 40 km (OurAirports)",
    "Industrial Zone": "≥ 500 MW installed generation within 60 km (WRI GPPD)",
    "Mine": "USGS major mineral deposit within 75 km",
    "Theater Square": "Cultural or mixed World Heritage site within 30 km",
    "Commercial Hub": "Metro population ≥ 1 million (Natural Earth / UN WUP)",
    "Preserve": "Natural World Heritage site within 60 km",
}
WONDER_RULES = {
    "Natural Wonder": "Every natural or mixed UNESCO World Heritage site",
    "Cultural Wonder": "Every cultural UNESCO World Heritage site",
    "Great Library": "Top 12 African research institutions by OpenAlex citations",
    "Great Dam": "Hydro plants ≥ 1,000 MW (WRI GPPD)",
    "Great Peak": "Ten highest summits in Natural Earth's elevation points",
    "Great Lake": "Lakes covering ≥ 25 hexes (≈ 13,500 km²)",
    "Great Mine": "Top 10 countries' largest clusters of USGS major deposits (1 per commodity group)",
}


def km(lon, lat):
    x, y = FWD.transform(np.asarray(lon, float), np.asarray(lat, float))
    return np.asarray(x) / 1000, np.asarray(y) / 1000


class Translator(Agent):
    name = "translator"
    role = "Turn reconciled data into terrain, yields, districts, wonders using published rules."
    needs = ("hex", "regions", "countries")
    makes = ("civ", "wonders", "cities")

    def run(self):
        g, H = self.bb["grid"], self.bb["hex"]
        n = len(g["q"])
        LC = H["LC"]
        elev = np.nan_to_num(g["elev"]); rel = g["relief"]
        ter = np.full(n, T["Plains"], np.uint8)
        grassy = (LC["grass"] + LC["crop"]) >= LC["shrub"]
        ter[grassy] = T["Grassland"]
        ter[(LC["tree"] >= 0.4)] = T["Forest"]
        ter[(LC["tree"] >= 0.6) & (np.abs(g["lat"]) <= 12)] = T["Rainforest"]
        desert = LC["bare"] >= 0.5
        ter[desert] = T["Desert"]
        ter[desert & ((g["river"] >= 2) | (LC["crop"] >= 0.15))] = T["Floodplains"]
        ter[LC["wetland"] >= 0.25] = T["Marsh"]
        ter[LC["mangrove"] >= 0.15] = T["Mangrove"]
        ter[LC["built"] >= 0.25] = T["Urban sprawl"]
        ter[LC["snow"] >= 0.3] = T["Snow"]
        ter[(elev >= 3000) | (rel >= 1500)] = T["Mountains"]
        ter[g["lake"]] = T["Lake"]
        hills = ((rel >= 450) | ((elev >= 1200) & (rel >= 250))) & (ter != T["Mountains"]) & (ter != T["Lake"])

        food = np.clip(np.round(LC["crop"] * 10) + (g["river"] > 0), 0, 12)
        prod = np.clip(np.round(np.log2(1 + H["power_mw"]) + 2 * H["mines"]), 0, 30)
        sci = np.where(H["sci"] > 0, np.round(np.log10(1 + H["sci"]), 1), 0)
        culture = np.zeros(n)
        for s in self.bb["heritage"]:
            if s.get("h", -1) >= 0:
                culture[s["h"]] += 3

        civ = dict(terrain=ter, hills=hills, food=food, prod=prod, sci=sci, culture=culture)
        self.bb["civ"] = civ
        self.bb["wonders"] = self.wonders()
        self.bb["cities"] = self.cities()
        cnt = Counter(TERRAIN[t] for t in ter)
        self.report.coverage = {"terrain": dict(cnt.most_common()), "wonders": len(self.bb["wonders"]),
                                "cities": len(self.bb["cities"])}
        self.log(f"terrain mix: {dict(cnt.most_common(6))}")
        return self.report

    # --------------------------------------------------------------- wonders
    def wonders(self):
        g = self.bb["grid"]
        out = []
        for s in self.bb["heritage"]:
            if s.get("h", -1) < 0:
                continue
            out.append(dict(kind="Natural Wonder" if s["kind"] in ("natural", "mixed") else "Cultural Wonder",
                            name=s["name"], iso=s["iso"], lon=s["lon"], lat=s["lat"], h=s["h"],
                            detail=f"UNESCO World Heritage ({s['kind']}{', ' + str(s['year']) if s.get('year') else ''})"
                                   + (" — on the List in Danger" if s.get("danger") else ""), source="whc"))
        inst = sorted(self.bb["science"]["institutions"], key=lambda r: -r["cites"])
        for r in [r for r in inst if r.get("h", -1) >= 0][:12]:
            out.append(dict(kind="Great Library", name=r["name"], iso=r["iso"], lon=r["lon"], lat=r["lat"], h=r["h"],
                            detail=f"{r['cites']:,} citations · {r['works']:,} works · h-index {r.get('h') or '—'}",
                            source="openalex"))
        for p in self.bb["points"]["power"]:
            if p["fuel"] == "Hydro" and p["mw"] >= 1000 and p.get("h", -1) >= 0:
                out.append(dict(kind="Great Dam", name=p["name"], iso=p["iso"], lon=p["lon"], lat=p["lat"], h=p["h"],
                                detail=f"{p['mw']:,.0f} MW hydro" + (f", commissioned {p['year']}" if p.get("year") else ""),
                                source="gppd"))
        peaks = []
        for f in json.load(open(RAW / "ne_10m_geography_regions_elevation_points.geojson"))["features"]:
            lon, lat = f["geometry"]["coordinates"]
            hh = self.bb["hexindex"].lookup_lonlat(np.array([lon]), np.array([lat]))[0]
            if hh >= 0 and f["properties"].get("elevation"):
                peaks.append((f["properties"]["elevation"], f["properties"]["name"], lon, lat, int(hh)))
        for e, name, lon, lat, hh in sorted(peaks, reverse=True)[:10]:
            out.append(dict(kind="Great Peak", name=name, iso=str(g["iso"][hh]), lon=lon, lat=lat, h=hh,
                            detail=f"{e:,} m", source="ne"))
        lakes = Counter(self.bb["lake_names"].values())
        for name, c in lakes.items():
            if name and c >= 25:
                hs = [h for h, nm in self.bb["lake_names"].items() if nm == name]
                hc = hs[len(hs) // 2]
                out.append(dict(kind="Great Lake", name=name, iso=str(g["iso"][hc]), lon=float(g["lon"][hc]),
                                lat=float(g["lat"][hc]), h=int(hc), detail=f"≈{c * 541:,} km² on the grid", source="ne"))
        # Great Mine: per commodity group, the country with the most major deposits; place at its median deposit
        groups = defaultdict(list)
        for m in self.bb["points"]["mines"]:
            if m.get("h", -1) < 0:
                continue
            c0 = m["commodity"].split(",")[0].strip().title().replace("Pge", "Platinum-group").replace("Ree", "Rare-earth")
            groups[(c0, m["iso"])].append(m)
        best = {}
        for (c0, iso), ms in groups.items():
            if c0 not in best or len(ms) > len(best[c0][1]):
                best[c0] = (iso, ms)
        for c0, (iso, ms) in sorted(best.items(), key=lambda kv: -len(kv[1][1]))[:10]:
            m = ms[len(ms) // 2]
            out.append(dict(kind="Great Mine", name=f"{COUNTRIES[iso][0]} {c0} Belt", iso=iso, lon=m["lon"], lat=m["lat"],
                            h=m["h"], detail=f"{len(ms)} major {c0.lower()} deposits (e.g. {m['name']})", source="usgs_deposits"))
        return out

    # --------------------------------------------------------------- cities
    def cities(self, N=500):
        g, H = self.bb["grid"], self.bb["hex"]
        idx = self.bb["hexindex"]
        pp = json.load(open(RAW / "ne_10m_populated_places.geojson"))["features"]
        rows = []
        for f in pp:
            p = f["properties"]
            iso = NE_TO_ISO.get(p["ADM0_A3"], p["ADM0_A3"])
            if iso not in COUNTRIES:
                continue
            rows.append(dict(name=p["NAME"], iso=iso, lon=p["LONGITUDE"], lat=p["LATITUDE"], pop=int(p["POP_MAX"] or 0),
                             capital=p["ADM0CAP"] == 1 or p["FEATURECLA"] == "Admin-0 capital",
                             adm1cap=p["FEATURECLA"] == "Admin-1 capital", adm1=p.get("ADM1NAME")))
        rows.sort(key=lambda r: -r["pop"])
        rows = [r for r in rows if r["pop"] > 0][:N]
        cx, cy = km([r["lon"] for r in rows], [r["lat"] for r in rows])

        def near(items, radius):
            if not items:
                return [[] for _ in rows]
            px, py = km([p["lon"] for p in items], [p["lat"] for p in items])
            res = []
            for x, y in zip(cx, cy):
                d = np.hypot(px - x, py - y)
                res.append([(items[j], float(d[j])) for j in np.where(d <= radius)[0]])
            return res

        P = self.bb["points"]
        inst = self.bb["science"]["institutions"]
        air, port = near(P["airports"], 40), near(P["ports"], 25)
        pw, mines = near(P["power"], 60), near(P["mines"], 75)
        sci, whs = near(inst, 30), near(self.bb["heritage"], 60)
        qk = near(self.bb["hazards"]["quakes"], 100)
        hlth = near(P["health"], 20)
        countries = self.bb["countries"]
        out = []
        for i, r in enumerate(rows):
            hh = int(idx.lookup_lonlat(np.array([r["lon"]]), np.array([r["lat"]]))[0])
            if hh < 0:   # coastal city centre in the sea at 25 km resolution -> nearest land hex
                hx = (g["q"] + g["r"] / 2) * D / 1000; hy = g["r"] * (3 ** .5 / 2) * D / 1000
                hh = int(np.argmin((hx - cx[i]) ** 2 + (hy - cy[i]) ** 2))
            d = {}
            cites = sum(p["cites"] for p, _ in sci[i])
            if r["capital"]:
                d["Government Plaza"] = "National capital"
            if cites >= 50000:
                top = max(sci[i], key=lambda t: t[0]["cites"])[0]
                d["Campus"] = f"{len(sci[i])} institutions, {cites:,} citations (top: {top['name']})"
            if port[i]:
                d["Harbor"] = min(port[i], key=lambda t: t[1])[0]["name"] or "Port"
            large = [a for a, _ in air[i] if a["type"] == "large_airport"]
            if large or len(air[i]) >= 2:
                a0 = (large or [a for a, _ in air[i]])[0]
                d["Aerodrome"] = f"{a0['name']}{' (' + a0['iata'] + ')' if a0.get('iata') else ''}"
            mw = sum(p["mw"] for p, _ in pw[i])
            if mw >= 500:
                fuels = Counter()
                for p, _ in pw[i]:
                    fuels[p["fuel"]] += p["mw"]
                d["Industrial Zone"] = f"{mw:,.0f} MW within 60 km (mostly {fuels.most_common(1)[0][0].lower()})"
            if mines[i]:
                comm = Counter(m["commodity"].split(",")[0].strip().title() for m, _ in mines[i])
                d["Mine"] = ", ".join(f"{c} ×{k}" if k > 1 else c for c, k in comm.most_common(3))
            cult = [s for s, dd in whs[i] if s["kind"] in ("cultural", "mixed") and dd <= 30]
            if cult:
                d["Theater Square"] = cult[0]["name"]
            nat = [s for s, _ in whs[i] if s["kind"] in ("natural", "mixed")]
            if nat:
                d["Preserve"] = nat[0]["name"]
            if r["pop"] >= 1_000_000:
                d["Commercial Hub"] = f"metro population {r['pop']:,}"
            # nickname from the strongest specialisation
            nick = None
            if "Mine" in d:
                c0 = d["Mine"].split(",")[0].split(" ×")[0]
                nick = f"{c0} town" if r["pop"] < 1e6 else f"{c0} metropolis"
            if mw >= 1500:
                f0 = Counter({p["fuel"]: 0 for p, _ in pw[i]})
                for p, _ in pw[i]:
                    f0[p["fuel"]] += p["mw"]
                nick = {"Hydro": "Hydro city", "Coal": "Coal-fired powerhouse", "Gas": "Gas-power hub", "Oil": "Oil-power hub",
                        "Nuclear": "Nuclear city", "Solar": "Solar city", "Wind": "Wind city"}.get(f0.most_common(1)[0][0], nick)
            if cites >= 1_000_000:
                nick = "Knowledge capital"
            elif cites >= 200_000 and not nick:
                nick = "University city"
            if "Harbor" in d and r["pop"] >= 2e6 and not nick:
                nick = "Port metropolis"
            if r["capital"] and not nick:
                nick = "Seat of government"
            c = countries[r["iso"]]
            qs = [q for q, _ in qk[i]]
            out.append(dict(
                name=r["name"], iso=r["iso"], lon=r["lon"], lat=r["lat"], x=round(float(cx[i]), 1), y=round(float(cy[i]), 1),
                h=hh, pop=r["pop"], capital=r["capital"], adm1=r["adm1"], districts=d, nickname=nick,
                elev=int(np.nan_to_num(g["elev"][hh])), terrain=TERRAIN[int(self.bb["civ"]["terrain"][hh])],
                river=self.bb["river_names"].get(hh), power_mw=round(mw), n_airports=len(air[i]),
                institutions=[dict(name=p["name"], cites=p["cites"], works=p["works"]) for p, _ in
                              sorted(sci[i], key=lambda t: -t[0]["cites"])[:5]],
                deposits=[dict(name=m["name"], commodity=m["commodity"], km=round(dd)) for m, dd in sorted(mines[i], key=lambda t: t[1])[:6]],
                heritage=[dict(name=s["name"], kind=s["kind"], km=round(dd)) for s, dd in sorted(whs[i], key=lambda t: t[1])[:4]],
                quakes_100km=len(qs), max_quake=max((q["mag"] for q in qs), default=None),
                health_20km=len(hlth[i]) if r["iso"] not in ("DZA", "EGY", "LBY", "MAR", "TUN", "ESH") else None,
                workforce={k: c.get(k) for k in ("emp_agri", "emp_ind", "emp_srv")},
            ))
        self.log(f"city view built for {len(out)} cities; {sum(1 for c in out if c['districts'])} have ≥1 district")
        return out
