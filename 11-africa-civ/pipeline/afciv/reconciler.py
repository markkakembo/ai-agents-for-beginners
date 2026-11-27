"""Reconciler agent: puts every source on the same hex grid and the same
country / admin-1 keys, and calibrates the population surface to official
totals.

Calibration rule (published in the app):
  * Scale the HRSL pattern so each country sums to ONE common vintage: the
    World Bank / UN WPP 2024 estimate. National statistics offices publish on
    very different clocks (2024 censuses vs. a 1984 one in DR Congo), so mixing
    them would make cross-country comparison meaningless.
  * The NSO figure is kept beside it, and the gap between the two is exposed
    as its own lens ("Census vs UN") - disagreements are information.
"""
from __future__ import annotations

import json
import re
import unicodedata

import numpy as np

from .agent import Agent, LEDGER, RAW
from .cartographer import FWD, D, HexIndex, xy_to_qr
from .config import COUNTRIES, ISO, WORLDCOVER

HEX_KM2 = (3 ** 0.5 / 2) * (D / 1000) ** 2


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(region|province|state|governorate|county|district|prefecture|wilaya|division)\b", "", s)
    return re.sub(r"[^a-z]", "", s)


def xy_km(lon, lat):
    x, y = FWD.transform(np.asarray(lon, float), np.asarray(lat, float))
    return np.asarray(x) / 1000, np.asarray(y) / 1000


class Reconciler(Agent):
    name = "reconciler"
    role = "Align all sources to hexes, admin-1 and countries; calibrate population to one vintage (UN WPP 2024)."
    needs = ("grid", "country_stats", "africa_inst", "points", "hazards", "science", "heritage")
    makes = ("hex", "regions", "countries")

    def run(self):
        g, idx = self.bb["grid"], self.bb["hexindex"]
        n = len(g["q"])
        iso = g["iso"]
        stats, inst = self.bb["country_stats"], self.bb["africa_inst"]
        classes = list(g["lc_classes"])
        lcf = g["lc"].astype(np.float32) / 255.0
        LC = {WORLDCOVER[c]: lcf[:, i] for i, c in enumerate(classes)}

        # ---------------- population calibration
        pop = g["pop_raw"].astype(np.float64).copy()
        pop[g["lake"]] = 0
        calib = {}
        for c in ISO:
            m = iso == c
            if not m.any():
                continue
            ci = inst.get(c, {})
            nso = f"NSO official figure {ci['census_pop']:,} ({ci['census_date']})" if ci.get("census_pop") else "no NSO figure"
            if stats.get(c, {}).get("pop_wb"):
                target = stats[c]["pop_wb"]
                src = f"World Bank/UN WPP {self.bb['stat_years'][c].get('pop_wb')} estimate · {nso}"
            elif ci.get("un_pop"):
                target, src = ci["un_pop"], f"UN WPP estimate · {nso}"
            elif ci.get("census_pop"):
                target, src = ci["census_pop"], nso
            else:
                target, src = pop[m].sum(), "HRSL only"
            raw = pop[m].sum()
            if raw <= 0.3 * target:   # HRSL missing/partial (<30% of official) -> weight by settled land cover
                w = LC["built"][m] * 50 + LC["crop"][m] * 5 + LC["grass"][m] + LC["shrub"][m] * 0.5 + LC["tree"][m] * 0.5 + 1e-3
                pop[m] = w / w.sum() * target
                src += " · spatial pattern from ESA WorldCover (HRSL coverage gap)"
                self.log(f"{c}: HRSL covers only {raw/target:.0%} of official total; land-cover fallback", "warn")
            else:
                pop[m] *= target / raw
            calib[c] = {"target": int(target), "hrsl_raw": int(raw), "ratio": round(raw / target, 3) if target else None, "source": src}
        self.bb["calibration"] = calib

        # ---------------- points -> hexes
        def hexes_of(items):
            if not items:
                return np.zeros(0, int)
            lon = np.array([p["lon"] for p in items], float)
            lat = np.array([p["lat"] for p in items], float)
            return idx.lookup_lonlat(lon, lat)

        P = self.bb["points"]
        def nearest_land(items, max_km=30):
            """Snap coastal/offshore points (ports, offshore oil) to the nearest land hex."""
            h = hexes_of(items)
            miss = np.where(h < 0)[0]
            if len(miss):
                hx, hy = (g["q"] + g["r"] / 2) * D / 1000, g["r"] * (3 ** 0.5 / 2) * D / 1000
                px, py = xy_km([items[i]["lon"] for i in miss], [items[i]["lat"] for i in miss])
                for j, i in enumerate(miss):
                    d2 = (hx - px[j]) ** 2 + (hy - py[j]) ** 2
                    k = int(np.argmin(d2))
                    if d2[k] <= max_km ** 2:
                        h[i] = k
            return h

        for key in ("power", "airports", "mines", "health"):
            h = nearest_land(P[key], 15)
            for p, hh in zip(P[key], h):
                p["h"] = int(hh)
                if hh >= 0 and not p.get("iso"):
                    p["iso"] = iso[hh]
        h = nearest_land(P["ports"], 30)
        P["ports"] = [dict(p, h=int(hh), iso=iso[hh]) for p, hh in zip(P["ports"], h) if hh >= 0]
        for key in ("institutions",):
            items = self.bb["science"]["institutions"]
            for p, hh in zip(items, nearest_land(items, 15)):
                p["h"] = int(hh)
        for s, hh in zip(self.bb["heritage"], nearest_land(self.bb["heritage"], 40)):
            s["h"] = int(hh)
        Q = self.bb["hazards"]["quakes"]
        for q_, hh in zip(Q, nearest_land(Q, 60)):
            q_["h"] = int(hh)

        # rail: hexes crossed
        rail = np.zeros(n, bool)
        for line in P["rail"]:
            a = np.array(line, float)
            if len(a) < 2:
                continue
            seg = []
            for (x0, y0), (x1, y1) in zip(a[:-1], a[1:]):
                k = max(2, int(np.hypot(x1 - x0, y1 - y0) / 0.05))
                t = np.linspace(0, 1, k)
                seg.append(np.c_[x0 + (x1 - x0) * t, y0 + (y1 - y0) * t])
            s = np.vstack(seg)
            hh = idx.lookup_lonlat(s[:, 0], s[:, 1])
            rail[hh[hh >= 0]] = True

        # ---------------- per-hex aggregates
        def acc(items, w=None):
            out = np.zeros(n)
            for i, p in enumerate(items):
                if p.get("h", -1) >= 0:
                    out[p["h"]] += 1 if w is None else w(p)
            return out

        power_mw = acc(P["power"], lambda p: p["mw"])
        n_mines = acc(P["mines"])
        n_health = acc(P["health"])
        n_air = acc(P["airports"])
        n_port = acc(P["ports"])
        sci = acc(self.bb["science"]["institutions"], lambda p: p["cites"])
        quake_energy = acc(Q, lambda p: 10 ** (1.5 * (p["mag"] - 4.5)))   # relative seismic energy
        n_quake = acc(Q)

        # modelled GDP: national GDP split by population share (documented limitation)
        gdp = np.zeros(n)
        for c in ISO:
            m = iso == c
            tot = pop[m].sum()
            if tot > 0 and stats.get(c, {}).get("gdp_usd"):
                gdp[m] = pop[m] / tot * stats[c]["gdp_usd"]
        hex_ = dict(pop=pop, gdp=gdp, power_mw=power_mw, mines=n_mines, health=n_health, airports=n_air,
                    ports=n_port, sci=sci, quake_energy=quake_energy, quakes=n_quake, rail=rail, LC=LC)
        self.bb["hex"] = hex_

        # ---------------- admin-1 regions
        adm = g["adm"]
        A = len(g["adm_names"])
        def by_adm(v):
            return np.bincount(adm[adm >= 0], v[adm >= 0], A)
        cnt = by_adm(np.ones(n))
        regions = []
        acled = self.bb["hazards"]["acled"]
        matched = {c: 0 for c in acled}
        adm_norm = [norm(x) for x in g["adm_names"]]
        conflict_ev = np.zeros(A); conflict_fat = np.zeros(A)
        for c, d in acled.items():
            cand = [i for i in range(A) if g["adm_iso"][i] == c]
            for name, (ev, fat) in d["admin1"].items():
                nn = norm(name)
                hit = [i for i in cand if adm_norm[i] == nn] or [i for i in cand if nn and (nn in adm_norm[i] or adm_norm[i] in nn) and len(adm_norm[i]) > 3]
                if hit:
                    conflict_ev[hit[0]] += ev; conflict_fat[hit[0]] += fat
                    matched[c] += 1
        self.report.coverage["acled_admin1_matched"] = sum(matched.values())
        sums = {k: by_adm(v) for k, v in dict(pop=pop, gdp=gdp, power=power_mw, mines=n_mines, health=n_health,
                                                 airports=n_air, ports=n_port, sci=sci, quakes=n_quake,
                                                 crop=LC["crop"], tree=LC["tree"], bare=LC["bare"], built=LC["built"],
                                                 elev=np.nan_to_num(g["elev"]), rail=rail.astype(float)).items()}
        for i in range(A):
            if cnt[i] == 0:
                continue
            area = cnt[i] * HEX_KM2
            p = sums["pop"][i]
            regions.append(dict(
                id=i, name=str(g["adm_names"][i]), iso=str(g["adm_iso"][i]), hexes=int(cnt[i]),
                area_km2=round(area), pop=round(p), density=round(p / area, 1), gdp_musd=round(sums["gdp"][i] / 1e6, 1),
                elev_m=round(sums["elev"][i] / cnt[i]), crop_pct=round(100 * sums["crop"][i] / cnt[i], 1),
                forest_pct=round(100 * sums["tree"][i] / cnt[i], 1), desert_pct=round(100 * sums["bare"][i] / cnt[i], 1),
                built_pct=round(100 * sums["built"][i] / cnt[i], 2), power_mw=round(sums["power"][i]),
                mines=int(sums["mines"][i]), airports=int(sums["airports"][i]), ports=int(sums["ports"][i]),
                health_fac=int(sums["health"][i]),
                health_per_100k=round(1e5 * sums["health"][i] / p, 1) if p > 0 and sums["health"][i] > 0 else None,
                rail_hexes=int(sums["rail"][i]), quakes=int(sums["quakes"][i]),
                conflict_events=int(conflict_ev[i]) if g["adm_iso"][i] in acled else None,
                conflict_fatal=int(conflict_fat[i]) if g["adm_iso"][i] in acled else None,
                sci_cites=int(sums["sci"][i]),
            ))
        self.bb["regions"] = regions

        # ---------------- countries table (one row per civ)
        countries = {}
        for c in ISO:
            m = iso == c
            s = dict(stats.get(c, {}))
            s.update({k: v for k, v in inst.get(c, {}).items()})
            s["faith"] = self.bb["faith"].get(c)
            s["hexes"] = int(m.sum())
            s["area_km2"] = round(m.sum() * HEX_KM2)
            s["pop"] = round(pop[m].sum())
            s["pop_source"] = calib.get(c, {}).get("source")
            if s.get("census_pop") and s["pop"]:
                s["census_gap_pct"] = round(100 * (s["census_pop"] / s["pop"] - 1), 1)
            s["power_mw_gppd"] = round(power_mw[m].sum())
            s["mines"] = int(n_mines[m].sum())
            s["airports"] = int(n_air[m].sum())
            s["ports"] = int(n_port[m].sum())
            s["health_fac"] = int(n_health[m].sum())
            s["quakes"] = int(n_quake[m].sum())
            s["crop_pct"] = round(100 * LC["crop"][m].mean(), 1) if m.any() else None
            s["forest_cover_pct"] = round(100 * LC["tree"][m].mean(), 1) if m.any() else None
            s["desert_pct"] = round(100 * LC["bare"][m].mean(), 1) if m.any() else None
            s["works_2025"] = self.bb["science"]["works_2025"].get(c)
            s["inform"] = self.bb["hazards"]["inform"].get(c)
            a = acled.get(c)
            s["conflict_events"] = a["events"] if a else None
            s["conflict_fatal"] = a["fatalities"] if a else None
            s["conflict_through"] = a["through"] if a else None
            s["whs"] = sum(1 for w in self.bb["heritage"] if w["iso"] == c)
            countries[c] = s
        self.bb["countries"] = countries
        bad = {c: v["ratio"] for c, v in calib.items() if v["ratio"] and not (0.4 < v["ratio"] < 2.5)}
        if bad:
            self.log(f"HRSL vs official ratio outside 0.4-2.5 for {bad}", "warn")
        self.report.coverage.update(hexes=n, regions=len(regions), countries=len(countries))
        return self.report
