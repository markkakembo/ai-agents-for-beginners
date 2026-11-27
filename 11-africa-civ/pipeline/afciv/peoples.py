"""Ethnographer agent: subnational religion and ethnicity.

The DHS Program does not publish religion or ethnicity by region through its
public API (they exist only in registered-access microdata), so this agent uses
the two best open substitutes and labels them as such:

  Afrobarometer Round 10 (2024-25, 38 countries; Round 9 fills countries R10
  missed) - weighted shares of religion (Q97/RELIG_COND) and self-identified
  ethnic group (Q83A / Q84) for every survey region, matched to the map's
  admin-1 regions by name. Each region carries its sample size (n).

  GeoEPR 2021 (ETH Zurich) - settlement polygons of politically relevant
  ethnic groups, with their EPR power status, attached to hexes and drawn as
  an overlay.
"""
from __future__ import annotations

import difflib
import glob
import io
import json
import re
import unicodedata
import zipfile
from collections import defaultdict

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape

from .agent import Agent, LEDGER, RAW, SourceRecord, http_get
from .almanac import EPR_ALIAS
from .config import COUNTRIES
from .landmarks import flat, proj_km
from .scouts import to_iso

AB_URLS = {
    "R10": "https://www.afrobarometer.org/wp-content/uploads/2026/10/AB_R10.Merge-Dataset_25Feb26.38ctry.release.sav.zip",
    "R9": "https://www.afrobarometer.org/wp-content/uploads/2025/06/R9.Merge_39ctry.20Nov23.final_.release_Updated.4Jun25-3.sav",
}
AB_ALIAS = {"Congo-Brazzaville": "COG", "Gambia, The": "GMB", "São Tomé and Príncipe": "STP", "eSwatini": "SWZ"}
MIN_N = 30          # regions with fewer respondents are shown but flagged
RELIGIONS = ["muslim", "catholic", "protestant", "christian_other", "traditional", "none", "other"]


REGION_ALIAS = {"fct": "Federal Capital Territory", "abidjan": "Abidjan", "yamoussoukro": "Yamoussoukro"}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)", "", s)                     # "Bafata (Leste)" -> "Bafata"
    if s.strip() in ("fct", "federal capital territory"):
        return "fct"
    s = re.sub(r"\b(region|province|state|governorate|county|district|prefecture|wilaya|division|departement|department|"
               r"regiao|provincia|territory|municipality|city|federal capital)\b", "", s)
    return re.sub(r"[^a-z]", "", s)


def religion_group(label):
    l = (label or "").lower()
    if re.search(r"muslim|sunni|shia|shi'a|ismaeli|brotherhood|ahmadi|wahhab|islam|qadiri|tijani|mouride|layene|hamallist|sufi", l):
        return "muslim"
    if "catholic" in l:
        return "catholic"
    if re.search(r"anglican|lutheran|methodist|presbyterian|baptist|evangelical|pentecostal|protestant|reformed|adventist|"
                 r"quaker|mennonite|church of|apostolic|zion|independent|born again|charismatic|assemblies", l):
        return "protestant"
    if re.search(r"christian|orthodox|coptic|jehovah|mormon|latter day", l):
        return "christian_other"
    if re.search(r"traditional|ethnic religion|animist|ancestral|vodun|voodoo", l):
        return "traditional"
    if re.search(r"^none|no religion|atheist|agnostic", l):
        return "none"
    return "other"


class Ethnographer(Agent):
    name = "ethnographer"
    role = "Subnational religion & ethnicity from Afrobarometer; ethnic homelands from GeoEPR."
    needs = ("grid",)
    makes = ("peoples",)

    def run(self):
        recs, reg_of_adm = self.afrobarometer()
        homelands, hex_group = self.geoepr()
        self.bb["peoples"] = dict(regions=recs, hex_reg=self.hex_reg, homelands=homelands, hex_group=hex_group)
        self.report.coverage = {"ab_regions": len(recs), "ab_countries": len({r["iso"] for r in recs}),
                                "tiles_with_survey": int((self.hex_reg >= 0).sum()), "homelands": len(homelands)}
        return self.report

    # ------------------------------------------------------------------ Afrobarometer
    def _load(self, rnd):
        import pyreadstat
        d = RAW / "afro"
        d.mkdir(exist_ok=True)
        url = AB_URLS[rnd]
        raw = http_get(url, binary=True, timeout=900)
        if url.endswith(".zip"):
            z = zipfile.ZipFile(io.BytesIO(raw))
            name = [n for n in z.namelist() if n.endswith(".sav") and "__MACOSX" not in n][0]
            path = d / f"{rnd}.sav"
            path.write_bytes(z.read(name))
        else:
            path = d / f"{rnd}.sav"
            path.write_bytes(raw)
        _, meta = pyreadstat.read_sav(str(path), metadataonly=True)
        lab = dict(zip(meta.column_names, meta.column_labels))
        pick = lambda pat: next((c for c, l in lab.items() if l and re.search(pat, l, re.I)), None)
        cols = dict(country="COUNTRY", region="REGION",
                    relig=pick(r"^Q\d+[a-z]?\.\s*Religion of respondent$"),
                    eth=pick(r"^Q\d+[a-z]?\.\s*Ethnic community"),
                    wt=next((c for c in ("withinwt_hh", "withinwt", "withinwt_ea") if c in lab), None))
        df, meta = pyreadstat.read_sav(str(path), usecols=[c for c in cols.values() if c])
        return df, meta.variable_value_labels, cols

    def afrobarometer(self):
        LEDGER.register(SourceRecord("afrobarometer", "Afrobarometer Round 10 (2024-25) merged data; Round 9 where R10 is absent",
                                     "Afrobarometer (pan-African survey network; national partners in each country)", "african",
                                     "https://www.afrobarometer.org/data/merged-data/",
                                     "Religion and ethnic self-identification by region (weighted survey shares, n per region)",
                                     "Free for non-commercial use with citation"))
        g = self.bb["grid"]
        A = len(g["adm_names"])
        # admin-1 name keys from Natural Earth (name, alternatives, higher-level 'region')
        ne = {f["properties"]["adm1_code"]: f["properties"] for f in
              json.load(open(RAW / "ne_10m_admin_1_states_provinces.geojson"))["features"]}
        adm_keys = defaultdict(list)       # iso -> [(key, adm index)]
        adm_region = defaultdict(list)     # iso -> [(region key, adm index)]
        for i, code in enumerate(g["adm_code"]):
            p = ne.get(str(code), {})
            iso = str(g["adm_iso"][i])
            for nm in [g["adm_names"][i], p.get("name_en"), p.get("gn_name"), p.get("woe_name"),
                       *(str(p.get("name_alt") or "").split("|"))]:
                if nm:
                    adm_keys[iso].append((norm(nm), i))
            if p.get("region"):
                adm_region[iso].append((norm(p["region"]), i))
        recs, reg_of_adm = [], np.full(A, -1, np.int32)
        done = set()
        unmatched = []
        for rnd in ("R10", "R9"):
            try:
                df, vl, cols = self._load(rnd)
            except Exception as e:  # noqa: BLE001
                self.log(f"Afrobarometer {rnd}: {e}", "warn")
                continue
            df["iso"] = df[cols["country"]].map(lambda c: (lambda n: AB_ALIAS.get(n) or to_iso(n))(vl[cols["country"]].get(c, "")))
            df["w"] = df[cols["wt"]].fillna(1.0) if cols["wt"] else 1.0
            rl = vl.get(cols["relig"], {})
            df["rel"] = df[cols["relig"]].map(lambda v: religion_group(rl.get(v)) if v is not None and v >= 0 and v not in (9998, 9999, -1) else None)
            el = vl.get(cols["eth"], {})
            df["eth"] = df[cols["eth"]].map(lambda v: el.get(v) if v is not None and v > 0 else None)
            df.loc[df.eth.isin(["Don't know", "Refused", "Missing", "Not applicable"]), "eth"] = None
            regl = vl.get(cols["region"], {})
            df["region"] = df[cols["region"]].map(regl)
            for iso, x in df[df.iso.notna()].groupby("iso"):
                if iso in done:
                    continue
                done.add(iso)
                for region, y in x.groupby("region"):
                    W = y.w.sum()
                    r = y[y.rel.notna()]
                    rel = {k: round(float(100 * r.w[r.rel == k].sum() / r.w.sum()), 1) for k in RELIGIONS} if len(r) else {}
                    e = y[y.eth.notna()]
                    eth = (e.groupby("eth").w.sum() / e.w.sum() * 100).sort_values(ascending=False) if len(e) else pd.Series(dtype=float)
                    frac = round(float(1 - ((eth / 100) ** 2).sum()), 2) if len(eth) else None
                    rec = dict(iso=iso, region=str(region).title(), round=rnd, n=int(len(y)), low_n=len(y) < MIN_N,
                               rel=rel, eth=[[str(k), round(float(v), 1)] for k, v in eth.head(6).items()],
                               eth_frac=frac, adm=[])
                    # match survey region -> admin-1(s)
                    key = norm(region)
                    hits = [i for k, i in adm_keys[iso] if k and k == key]
                    if not hits:
                        hits = [i for k, i in adm_region[iso] if k and k == key]
                    if not hits:
                        keys = [k for k, _ in adm_keys[iso] if k]
                        best = difflib.get_close_matches(key, keys, n=1, cutoff=0.82)
                        hits = [i for k, i in adm_keys[iso] if best and k == best[0]]
                    hits = sorted(set(hits))
                    rec["adm"] = hits
                    if not hits:
                        unmatched.append(f"{iso}:{region}")
                    recs.append(rec)
                    for i in hits:
                        if reg_of_adm[i] < 0:
                            reg_of_adm[i] = len(recs) - 1
        # second pass: survey regions that are not Natural Earth admin-1 units are matched by name to the official
        # admin-1/admin-2 polygons in geoBoundaries and assigned to tiles spatially
        LEDGER.register(SourceRecord("geoboundaries", "geoBoundaries gbOpen ADM1/ADM2 (official administrative boundaries)",
                                     "William & Mary geoLab", "open-geo", "https://www.geoboundaries.org/",
                                     "Locating Afrobarometer survey regions below admin-1", "CC BY 4.0 / ODbL per country"))
        lon, lat = g["lon"].astype(float), g["lat"].astype(float)
        hex_reg = np.full(len(lon), -1, np.int32)
        for k, rec in enumerate(recs):
            for i in rec["adm"]:
                hex_reg[g["adm"] == i] = k
        still = []
        by_iso = defaultdict(list)
        for k, rec in enumerate(recs):
            if not rec["adm"]:
                by_iso[rec["iso"]].append(k)
        for iso, ks in by_iso.items():
            shapes = []
            for lvl in ("ADM1", "ADM2"):
                url = (f"https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/gbOpen/{iso}/{lvl}/"
                       f"geoBoundaries-{iso}-{lvl}_simplified.geojson")
                try:
                    gb = json.loads(http_get(url, timeout=300))
                except Exception:   # noqa: BLE001 - level not published for this country
                    continue
                shapes += [(norm(f["properties"].get("shapeName", "")), shape(f["geometry"])) for f in gb["features"] if f.get("geometry")]
            cm = np.where(g["iso"] == iso)[0]
            keys = [kk for kk, _ in shapes if kk]
            for k in ks:
                key = norm(recs[k]["region"])
                geoms = [gm for kk, gm in shapes if kk == key]
                if not geoms:
                    best = difflib.get_close_matches(key, keys, n=1, cutoff=0.8)
                    geoms = [gm for kk, gm in shapes if best and kk == best[0]]
                if not geoms and len(key) >= 5:   # "District Autonome d'Abidjan" contains "abidjan"
                    geoms = [gm for kk, gm in shapes if kk and (key in kk or kk in key)]
                if not geoms:
                    still.append(f"{iso}:{recs[k]['region']}")
                    continue
                inside = np.zeros(len(cm), bool)
                for gm in geoms[:1]:
                    inside |= shapely.contains_xy(gm, lon[cm], lat[cm])
                hex_reg[cm[inside]] = k        # finer survey regions override the admin-1 assignment
                recs[k]["gb"] = True
        unmatched = still
        self.hex_reg = hex_reg
        LEDGER.count("afrobarometer", len(recs), "records = survey regions")
        LEDGER.count("geoboundaries", sum(1 for r in recs if r.get("gb")), "records = survey regions located")
        self.log(f"Afrobarometer: {len(recs)} survey regions in {len(done)} countries; "
                 f"{sum(1 for r in recs if r['adm'])} matched to admin-1, {sum(1 for r in recs if r.get('gb'))} via geoBoundaries, "
                 f"{len(unmatched)} unmatched")
        if unmatched:
            self.log("unmatched survey regions (shown at country level only): " + ", ".join(unmatched[:40])
                     + ("…" if len(unmatched) > 40 else ""), "warn")
        return recs, reg_of_adm

    # ------------------------------------------------------------------ GeoEPR
    def geoepr(self):
        LEDGER.register(SourceRecord("geoepr", "GeoEPR 2021: settlement areas of politically relevant ethnic groups",
                                     "ETH Zurich, International Conflict Research", "international",
                                     "https://icr.ethz.ch/data/epr/geoepr/", "Ethnic homelands overlay and per-tile group list",
                                     "Free for academic use with citation (Vogt et al. 2015)"))
        gj = json.loads(http_get("https://icr.ethz.ch/data/epr/geoepr/GeoEPR-2021.geojson", timeout=600))
        epr = pd.read_csv(io.StringIO(http_get("https://icr.ethz.ch/data/epr/core/EPR-2021.csv")))
        latest = epr[epr["to"] == epr["to"].max()]
        status = {int(r.gwgroupid): str(r.status).title() for _, r in latest.iterrows()}
        g = self.bb["grid"]
        lon, lat = g["lon"].astype(float), g["lat"].astype(float)
        n = len(lon)
        best_area = np.full(n, np.inf)
        hex_group = np.full(n, -1, np.int32)
        homelands = []
        maxto = max(int(f["properties"].get("to") or 0) for f in gj["features"])
        for f in gj["features"]:
            p = f["properties"]
            if int(p.get("to") or 0) != maxto:
                continue
            iso = EPR_ALIAS.get(str(p.get("statename"))) or to_iso(p.get("statename", ""))
            if iso not in COUNTRIES or f.get("geometry") is None:
                continue
            geom = shape(f["geometry"])
            if geom.is_empty:
                continue
            b = geom.bounds
            m = (g["iso"] == iso) & (lon >= b[0]) & (lon <= b[2]) & (lat >= b[1]) & (lat <= b[3])
            idx = np.where(m)[0][shapely.contains_xy(geom, lon[m], lat[m])] if m.any() else np.array([], int)
            area = float(p.get("sqkm") or geom.area * 1.2e4)
            k = len(homelands)
            take = idx[area < best_area[idx]]        # the smallest (most specific) homeland wins a tile
            hex_group[take] = k
            best_area[take] = area
            gp = proj_km(geom, 4)
            if gp.is_empty:
                gp = proj_km(geom, 0.5)
            if gp.is_empty:
                continue
            polys = [pl for pl in (list(gp.geoms) if hasattr(gp, "geoms") else [gp]) if pl.geom_type == "Polygon"]
            c = gp.representative_point()
            homelands.append(dict(name=str(p.get("group")), iso=iso, type=str(p.get("type", "")),
                                  status=status.get(int(p.get("gwgroupid", -1)), ""), hexes=int(len(idx)),
                                  x=round(c.x), y=round(c.y),
                                  rings=[flat(pl.exterior.coords) for pl in polys if pl.area > 30]))
        LEDGER.count("geoepr", len(homelands))
        self.log(f"GeoEPR homelands: {len(homelands)}; tiles with a homeland: {int((hex_group >= 0).sum()):,}")
        return homelands, hex_group
