"""Health & epidemic scouts.

DHSScout       - The DHS Program API: subnational survey indicators (HIV, malaria RDT
                 positivity, bed nets, stunting, under-5 mortality, vaccination, water,
                 electricity, women's education, mobile phones, wealth, fertility).
                 Values are attached to hexes by point-in-polygon against the survey's
                 own region boundaries (DHS /geometry endpoint) - no name matching.
EpidemicScout  - Malaria Atlas Project Pf parasite-rate surface (hex level),
                 cholera (WHO via OWID), mpox (WHO via OWID), Ebola outbreaks
                 (compiled outbreak list, geocoded to admin-1/city), HIV & TB (WDI).
"""
from __future__ import annotations

import io
import re
import time
from collections import defaultdict

import numpy as np
import pandas as pd
import shapely
from shapely import wkt

from .agent import Agent, LEDGER, SourceRecord, http_get, save_work
from .config import COUNTRIES, ISO
from .scouts import WIKI, _num, to_iso

DHS = "https://api.dhsprogram.com/rest/dhs/"

# key -> (DHS indicator id(s), label, unit, higher_is_bad)
DHS_IND = {
    "hiv_w": ("HA_HIVP_W_HIV", "HIV prevalence, women 15-49", "%", True),
    "hiv_m": ("HA_HIVP_M_HIV", "HIV prevalence, men 15-49", "%", True),
    "malaria_rdt": ("ML_PMAL_C_RDT", "Malaria positivity, children (RDT)", "%", True),
    "itn": ("ML_NETP_H_ITN", "Households with a treated bed net", "%", False),
    "stunting": ("CN_NUTS_C_HA2", "Children stunted", "%", True),
    "u5m": ("CM_ECMR_C_U5M", "Under-5 mortality (per 1,000)", "‰", True),
    "vacc": ("CH_VACC_C_BAS", "Children fully vaccinated", "%", False),
    "water": ("WS_SRCE_P_IMP", "Improved drinking water", "%", False),
    "elec": ("HC_ELEC_P_ELC", "Population with electricity", "%", False),
    "women_sec": ("ED_EDUC_W_SEH", "Women with secondary+ education", "%", False),
    "mobile_w": ("CO_MOBB_W_MOB", "Women owning a mobile phone", "%", False),
    "poorest": ("HC_WIXQ_P_LOW", "In national poorest wealth fifth", "%", True),
    "tfr": ("FE_FRTR_W_TFR", "Total fertility rate", "children", True),
}
MIN_YEAR = 2010


class DHSScout(Agent):
    name = "dhs-scout"
    role = "Subnational survey indicators from the DHS Program, mapped through survey region polygons"
    needs = ("grid",)
    makes = ("dhs",)

    def run(self):
        LEDGER.register(SourceRecord("dhs", "Demographic and Health Surveys (subnational, STATcompiler API)",
                                     "The DHS Program (ICF / USAID) with national statistics offices", "african",
                                     "https://api.dhsprogram.com/", "13 subnational lenses: HIV, malaria, nutrition, child mortality, "
                                     "vaccination, water, electricity, education, phones, wealth, fertility",
                                     "Free with attribution (DHS Program terms)",
                                     notes="Surveys are fielded by each country's statistics office (e.g. NPC Nigeria, KNBS, NISR, GSS)."))
        g, idx = self.bb["grid"], self.bb["hexindex"]
        n = len(g["q"])
        countries = http_get(DHS + "countries", params={"f": "json", "perpage": 500}, as_json=True)["Data"]
        code2iso = {c["DHS_CountryCode"]: c["ISO3_CountryCode"] for c in countries if c["ISO3_CountryCode"] in COUNTRIES}
        ids = ",".join(v[0] for v in DHS_IND.values())
        rows = []
        for cc in code2iso:
            js = http_get(DHS + "data", params={"f": "json", "indicatorIds": ids, "countryIds": cc, "breakdown": "subnational",
                                                "perpage": 20000,
                                                "returnFields": "IndicatorId,Value,SurveyId,SurveyYear,SurveyType,RegionId,"
                                                                "CharacteristicLabel,LevelRank,IsPreferred,DHS_CountryCode"},
                          as_json=True, timeout=180)
            rows += js.get("Data", [])
            time.sleep(0.2)
        df = pd.DataFrame(rows)
        df["SurveyYear"] = pd.to_numeric(df.SurveyYear, errors="coerce")
        df["LevelRank"] = pd.to_numeric(df.LevelRank, errors="coerce").fillna(1).astype(int)
        df["Value"] = pd.to_numeric(df.Value, errors="coerce")
        df = df[(df.SurveyYear >= MIN_YEAR) & df.Value.notna()]
        df["iso"] = df.DHS_CountryCode.map(code2iso)
        inv = {v[0]: k for k, v in DHS_IND.items()}
        df["key"] = df.IndicatorId.map(inv)
        # per (country, indicator): latest survey; within it, the finest region level with >= 4 regions
        pick = []
        for (iso, key), d in df.groupby(["iso", "key"]):
            last = d.SurveyYear.max()
            d = d[d.SurveyYear == last]
            d = d[d.SurveyId == sorted(d.SurveyId.unique())[-1]]
            ranks = [r for r in sorted(d.LevelRank.unique(), reverse=True) if (d.LevelRank == r).sum() >= 4]
            if ranks:
                pick.append(d[d.LevelRank == ranks[0]])
        df = pd.concat(pick)
        self.log(f"DHS: {df.iso.nunique()} countries, {df.SurveyId.nunique()} surveys, {len(df):,} region values")

        # geometries per survey -> hex lookup per RegionId
        lon, lat = g["lon"].astype(float), g["lat"].astype(float)
        region_hexes, region_meta = {}, {}
        for sid in sorted(df.SurveyId.unique()):
            try:
                geo = http_get(DHS + "geometry", params={"f": "json", "surveyIds": sid, "perpage": 500}, as_json=True, timeout=300)["Data"]
            except RuntimeError as e:
                self.log(f"geometry {sid}: {e}", "warn")
                continue
            iso = df[df.SurveyId == sid].iso.iloc[0]
            cm = g["iso"] == iso
            for r in geo:
                try:
                    poly = wkt.loads(r["Coordinates"])
                except Exception:   # noqa: BLE001 - malformed WKT from upstream
                    continue
                b = poly.bounds
                m = cm & (lon >= b[0]) & (lon <= b[2]) & (lat >= b[1]) & (lat <= b[3])
                if m.any():
                    sel = np.where(m)[0][shapely.contains_xy(poly, lon[m], lat[m])]
                    region_hexes[r["RegionID"]] = sel
            time.sleep(0.2)
        out, coverage, surveys = {}, {}, defaultdict(dict)
        for key in DHS_IND:
            arr = np.full(n, np.nan, np.float32)
            d = df[df.key == key]
            for _, r in d.iterrows():
                h = region_hexes.get(r.RegionId)
                if h is not None and len(h):
                    arr[h] = r.Value
                    surveys[r.iso][key] = f"{r.SurveyId[2:6]} {r.SurveyType}"
            out[key] = arr
            coverage[key] = int(d.iso.nunique())
        # hexes inside a country that has data but fell in no polygon (slivers): fill from nearest filled hex of same country
        for key, arr in out.items():
            for iso in {i for i, s in surveys.items() if key in s}:
                m = g["iso"] == iso
                miss = np.where(m & np.isnan(arr))[0]
                have = np.where(m & ~np.isnan(arr))[0]
                if len(miss) and len(have):
                    hx, hy = g["q"] + g["r"] / 2, g["r"] * 0.866
                    for i in miss:
                        j = have[np.argmin((hx[have] - hx[i]) ** 2 + (hy[have] - hy[i]) ** 2)]
                        arr[i] = arr[j]
        self.bb["dhs"] = {"values": out, "surveys": dict(surveys), "coverage": coverage}
        LEDGER.count("dhs", int(len(df)))
        self.report.coverage = coverage
        save_work("dhs_surveys.json", dict(surveys))
        return self.report


class EpidemicScout(Agent):
    name = "epidemic-scout"
    role = "Malaria Atlas Project surface, cholera, mpox, Ebola outbreaks"
    needs = ("grid",)
    makes = ("epidemics",)

    def run(self):
        ep = {"malaria_pfpr": self.malaria(), "cholera": self.cholera(), "mpox": self.mpox(), "ebola": self.ebola()}
        self.bb["epidemics"] = ep
        self.report.coverage = {"pfpr_hexes": int(np.isfinite(ep["malaria_pfpr"]).sum()), "cholera": len(ep["cholera"]),
                                "mpox": len(ep["mpox"]), "ebola_outbreaks": len(ep["ebola"])}
        return self.report

    def malaria(self):
        from rasterio.io import MemoryFile
        LEDGER.register(SourceRecord("map", "Plasmodium falciparum parasite rate (2-10 yr olds), 2026 release",
                                     "Malaria Atlas Project (Telethon Kids Institute / Curtin University)", "international",
                                     "https://data.malariaatlas.org/", "Hex-level malaria lens (latest modelled year)", "CC BY 3.0"))
        cov = "Malaria__202608_Global_Pf_Parasite_Rate"
        raw = self._wcs(cov)
        g, idx = self.bb["grid"], self.bb["hexindex"]
        n = len(g["q"])
        with MemoryFile(raw) as mf, mf.open() as d:
            band = d.count                      # bands are years; the last is the most recent modelled year
            a = d.read(band).astype(np.float64)
            if d.nodata is not None:
                a[a == d.nodata] = np.nan
            a[a < 0] = np.nan
            T = d.transform
            H, W = a.shape
            cols, rows = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
            lon = T.c + cols * T.a
            lat = T.f + rows * T.e
            self.log(f"MAP PfPR: {band} yearly bands, using the latest; grid {W}x{H}")
        h = idx.lookup_lonlat(lon.ravel(), lat.ravel())
        v = a.ravel()
        ok = (h >= 0) & np.isfinite(v)
        s = np.bincount(h[ok], v[ok], n)
        c = np.bincount(h[ok], None, n)
        out = np.where(c > 0, 100 * s / np.maximum(c, 1), np.nan).astype(np.float32)
        LEDGER.count("map", int(np.isfinite(out).sum()), "records = hexes covered")
        return out

    def _wcs(self, cov):
        # i/j are the grid axes of this coverage; ~5 km cells over the Africa bounding box
        url = ("https://data.malariaatlas.org/geoserver/ows?service=WCS&version=2.0.1&request=GetCoverage"
               f"&coverageId={cov}&subset=Long(-26,64)&subset=Lat(-36,38)&format=image/tiff&scaleSize=i(1800),j(1480)")
        return http_get(url, binary=True, timeout=600)

    def cholera(self):
        LEDGER.register(SourceRecord("cholera", "Reported cholera cases (WHO Weekly Epidemiological Record)",
                                     "World Health Organization (via Our World in Data)", "international",
                                     "https://ourworldindata.org/cholera", "Cholera lens: cases reported 2020-2024",
                                     "CC BY 4.0"))
        d = pd.read_csv(io.StringIO(http_get("https://ourworldindata.org/grapher/number-reported-cases-of-cholera.csv")))
        d = d[d.Code.isin(ISO)]
        col = [c for c in d.columns if "cholera" in c.lower()][0]
        out = {}
        for iso, x in d.groupby("Code"):
            rec = x[x.Year >= 2020]
            out[iso] = {"cases_2020_24": int(rec[col].sum()), "last_year": int(x.Year.max()),
                        "last_cases": int(x.loc[x.Year.idxmax(), col]),
                        "peak_year": int(x.loc[x[col].idxmax(), "Year"]), "peak_cases": int(x[col].max())}
        LEDGER.count("cholera", len(out))
        self.log(f"cholera: {len(out)} countries with reports")
        return out

    def mpox(self):
        LEDGER.register(SourceRecord("mpox", "Mpox confirmed cases and deaths", "WHO (via Our World in Data)", "international",
                                     "https://github.com/owid/monkeypox", "Mpox lens (cumulative since 2022)", "CC BY 4.0"))
        d = pd.read_csv(io.StringIO(http_get("https://raw.githubusercontent.com/owid/monkeypox/main/owid-monkeypox-data.csv")))
        d = d[d.iso_code.isin(ISO)].sort_values("date")
        out = {}
        for iso, x in d.groupby("iso_code"):
            last = x.iloc[-1]
            out[iso] = {"cases": int(last.total_cases or 0), "deaths": int(last.total_deaths or 0), "through": str(last.date)}
        LEDGER.count("mpox", len(out))
        self.log(f"mpox: {len(out)} countries")
        return out

    def ebola(self):
        LEDGER.register(SourceRecord("ebola", "Ebola virus disease outbreaks since 1976", "WHO / CDC outbreak records (compiled list)",
                                     "international", WIKI + "List_of_Ebola_outbreaks",
                                     "Outbreak markers (geocoded to the named town or province, else the country)", "CC BY-SA"))
        import json as _json
        from .agent import RAW
        html = http_get(WIKI + "List_of_Ebola_outbreaks")
        t = [x for x in pd.read_html(io.StringIO(html)) if "Human cases" in x.columns][0]
        t.columns = [re.sub(r"\[.*?\]", "", str(c)) for c in t.columns]
        places = [f["properties"] for f in _json.load(open(RAW / "ne_10m_populated_places.geojson"))["features"]]
        adm = [f["properties"] for f in _json.load(open(RAW / "ne_10m_admin_1_states_provinces.geojson"))["features"]]
        g = self.bb["grid"]
        out = []
        for _, r in t.iterrows():
            iso = to_iso(r.get("Country"))
            if not iso:
                continue
            desc = str(r.get("Description", ""))
            loc = None
            cands = [(p["NAME"], p["LONGITUDE"], p["LATITUDE"]) for p in places if p["ADM0_A3"] in (iso, {"SSD": "SDS"}.get(iso))]
            cands += [(a["name"], a["longitude"], a["latitude"]) for a in adm if a.get("adm0_a3") in (iso, {"SSD": "SDS"}.get(iso)) and a.get("name")]
            for name, lo, la in sorted(cands, key=lambda c: -len(c[0] or "")):
                if name and len(name) > 3 and re.search(r"\b" + re.escape(name) + r"\b", desc):
                    loc = (name, lo, la)
                    break
            if loc is None:   # fall back to the most populous hex of the country
                m = np.where(g["iso"] == iso)[0]
                if not len(m):
                    continue
                k = m[np.argmax(self.bb.get("hex", {}).get("pop", g["pop_raw"])[m])]
                loc = ("country", float(g["lon"][k]), float(g["lat"][k]))
            yr = re.search(r"(19|20)\d\d", str(r.get("Date")))
            out.append(dict(iso=iso, date=str(r.get("Date")), year=int(yr.group()) if yr else None, virus=str(r.get("Virus")),
                            cases=_num(r.get("Human cases")), deaths=_num(r.get("Human deaths")),
                            place=loc[0], lon=loc[1], lat=loc[2], exact=loc[0] != "country"))
        LEDGER.count("ebola", len(out))
        self.log(f"Ebola outbreaks: {len(out)} ({sum(o['exact'] for o in out)} geocoded to a named place)")
        return out
