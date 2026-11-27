"""Scout agents: each one owns a family of sources, fetches through the cached
http_get tool, normalises to ISO3 / lon-lat records and registers provenance.

African (intra-continental) sources are marked kind="african"; multilateral /
international ones kind="international"."""
from __future__ import annotations

import io
import re
import time
import unicodedata
import zipfile
from collections import defaultdict

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

from .agent import Agent, LEDGER, SourceRecord, http_get, save_work
from .config import ALIASES, COUNTRIES, ISO, RECS, REC_NOTES, WDI, WHO

ISO2 = {  # ISO2 -> ISO3 for sources that use alpha-2
    "DZ": "DZA", "EG": "EGY", "LY": "LBY", "MR": "MRT", "MA": "MAR", "TN": "TUN", "EH": "ESH", "BJ": "BEN", "BF": "BFA",
    "CV": "CPV", "CI": "CIV", "GM": "GMB", "GH": "GHA", "GN": "GIN", "GW": "GNB", "LR": "LBR", "ML": "MLI", "NE": "NER",
    "NG": "NGA", "SN": "SEN", "SL": "SLE", "TG": "TGO", "BI": "BDI", "CM": "CMR", "CF": "CAF", "TD": "TCD", "CG": "COG",
    "CD": "COD", "GQ": "GNQ", "GA": "GAB", "ST": "STP", "KM": "COM", "DJ": "DJI", "ER": "ERI", "ET": "ETH", "KE": "KEN",
    "MG": "MDG", "MU": "MUS", "RW": "RWA", "SC": "SYC", "SO": "SOM", "SS": "SSD", "SD": "SDN", "TZ": "TZA", "UG": "UGA",
    "AO": "AGO", "BW": "BWA", "SZ": "SWZ", "LS": "LSO", "MW": "MWI", "MZ": "MOZ", "NA": "NAM", "ZA": "ZAF", "ZM": "ZMB",
    "ZW": "ZWE",
}
WIKI = "https://en.wikipedia.org/wiki/"


def _norm(s: str) -> str:
    s = re.sub(r"\[.*?\]|\(details\)", "", str(s)).strip().lower()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip(" *†‡")


NAME_TO_ISO = {_norm(v[0]): k for k, v in COUNTRIES.items()}
NAME_TO_ISO.update({_norm(k): v for k, v in ALIASES.items()})


def to_iso(name) -> str | None:
    n = _norm(name)
    if n in NAME_TO_ISO:
        return NAME_TO_ISO[n]
    for k, v in NAME_TO_ISO.items():   # tolerant prefix match ("tanzania, united rep.")
        if len(k) > 4 and (n.startswith(k) or k.startswith(n) and len(n) > 5):
            return v
    return None


def _num(x):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    s = re.sub(r"\[.*?\]", "", str(x)).replace(",", "").replace("%", "").replace("−", "-").strip()
    s = s.lstrip("<~≈")
    try:
        return float(s)
    except ValueError:
        m = re.search(r"-?\d+(\.\d+)?", s)
        return float(m.group()) if m else None


def wiki_tables(title):
    return pd.read_html(io.StringIO(http_get(WIKI + title)))


# =========================================================================== international statistics
class StatsScout(Agent):
    name = "stats-scout"
    role = "World Bank WDI, WHO GHO, Energy Institute/Ember via OWID"
    makes = ("country_stats",)

    def run(self):
        stats = defaultdict(dict)   # iso -> key -> value
        years = defaultdict(dict)   # iso -> key -> year
        self.world_bank(stats, years)
        self.who(stats, years)
        self.energy(stats, years)
        self.bb["country_stats"] = stats
        self.bb["stat_years"] = years
        self.report.coverage = {k: sum(1 for i in ISO if k in stats[i]) for k in ("gdp_usd", "growth", "inflation", "life_exp", "elec_twh")}
        save_work("country_stats.json", {"stats": stats, "years": years})
        return self.report

    def world_bank(self, stats, years):
        codes = ";".join(i for i in ISO if i != "ESH")
        LEDGER.register(SourceRecord("wdi", "World Development Indicators", "World Bank", "international",
                                     "https://data.worldbank.org/", f"{len(WDI)} national indicators (latest year 2015-2025)",
                                     "CC BY 4.0"))
        n = 0
        for code, (key, *_ ) in WDI.items():
            try:
                js = http_get(f"https://api.worldbank.org/v2/country/{codes}/indicator/{code}",
                              params={"format": "json", "per_page": 20000, "date": "2015:2025"}, as_json=True)
            except RuntimeError as e:
                self.log(f"WDI {code} failed: {e}", "warn")
                continue
            rows = js[1] if len(js) > 1 and js[1] else []
            best = {}
            for r in rows:
                if r["value"] is None:
                    continue
                iso, yr = r["countryiso3code"], int(r["date"])
                if iso in COUNTRIES and (iso not in best or yr > best[iso][0]):
                    best[iso] = (yr, r["value"])
            for iso, (yr, v) in best.items():
                stats[iso][key] = v
                years[iso][key] = yr
                n += 1
        LEDGER.count("wdi", n)
        self.log(f"WDI: {n} country-indicator values")

    def who(self, stats, years):
        LEDGER.register(SourceRecord("who", "Global Health Observatory", "World Health Organization", "international",
                                     "https://www.who.int/data/gho", "UHC index, doctors, malaria, under-5 mortality", "CC BY-NC-SA 3.0 IGO"))
        n = 0
        for code, (key, *_ ) in WHO.items():
            try:
                js = http_get(f"https://ghoapi.azureedge.net/api/{code}", as_json=True, timeout=180)
            except RuntimeError as e:
                self.log(f"WHO {code} failed: {e}", "warn")
                continue
            best = {}
            for r in js.get("value", []):
                iso = r.get("SpatialDim")
                if iso not in COUNTRIES or r.get("NumericValue") is None:
                    continue
                if r.get("Dim1") not in (None, "SEX_BTSX", "BTSX"):
                    continue
                yr = int(r.get("TimeDim") or 0)
                if iso not in best or yr > best[iso][0]:
                    best[iso] = (yr, r["NumericValue"])
            for iso, (yr, v) in best.items():
                stats[iso][key] = v
                years[iso][key] = yr
                n += 1
        LEDGER.count("who", n)
        self.log(f"WHO: {n} values")

    def energy(self, stats, years):
        LEDGER.register(SourceRecord("owid_energy", "Energy dataset (Energy Institute Statistical Review, Ember, EIA)",
                                     "Our World in Data", "international", "https://github.com/owid/energy-data",
                                     "Electricity generation and mix by source", "CC BY 4.0"))
        df = pd.read_csv(io.StringIO(http_get("https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv")))
        df = df[df.iso_code.isin(ISO) & df.electricity_generation.notna()]
        df = df.sort_values("year").groupby("iso_code").tail(1)
        mix = ["coal", "gas", "oil", "hydro", "nuclear", "solar", "wind", "biofuel", "other_renewable"]
        for _, r in df.iterrows():
            s = stats[r.iso_code]
            s["elec_twh"] = r.electricity_generation
            years[r.iso_code]["elec_twh"] = int(r.year)
            for m in mix:
                v = r.get(f"{m}_share_elec")
                if pd.notna(v):
                    s[f"mix_{m}"] = round(float(v), 1)
            if pd.notna(r.get("per_capita_electricity")):
                s["elec_kwh_pc"] = r.per_capita_electricity
        LEDGER.count("owid_energy", len(df))
        self.log(f"energy mix for {len(df)} countries")


# =========================================================================== African institutions
class AfricaScout(Agent):
    name = "africa-scout"
    role = "African Union, RECs, AfCFTA Secretariat, Mo Ibrahim Foundation, national statistics offices"
    makes = ("africa_inst",)

    def run(self):
        inst = defaultdict(dict)
        # AU regions + RECs (curated from AU / REC treaties)
        LEDGER.register(SourceRecord("au", "Member states, regions and recognised RECs", "African Union Commission", "african",
                                     "https://au.int/en/member_states/countryprofiles2",
                                     "Political map, 5 AU regions, 8 RECs (+AES)", "Public information",
                                     n_records=len(COUNTRIES), notes="; ".join(f"{k}: {v}" for k, v in REC_NOTES.items())))
        for iso, (_, reg) in COUNTRIES.items():
            inst[iso]["au_region"] = reg
            inst[iso]["recs"] = [r for r, m in RECS.items() if iso in m]
        self.census(inst)
        self.afcfta(inst)
        self.iiag(inst)
        self.bb["africa_inst"] = inst
        self.report.coverage = {"census": sum("census_pop" in v for v in inst.values()),
                                "afcfta": sum("afcfta" in v for v in inst.values()),
                                "iiag": sum("iiag" in v for v in inst.values())}
        save_work("africa_inst.json", inst)
        return self.report

    def census(self, inst):
        LEDGER.register(SourceRecord("nso", "Official population figures (latest census or official estimate)",
                                     "National statistics offices (NPC Nigeria, ESS Ethiopia, CAPMAS, Stats SA, KNBS, NBS Tanzania, UBOS, INS ...)",
                                     "african", WIKI + "List_of_African_countries_by_population",
                                     "Country population totals the hex grid is calibrated to",
                                     "Figures as published by each NSO (compiled table, CC BY-SA)"))
        t = [x for x in wiki_tables("List_of_African_countries_by_population") if "Official figure" in x.columns][0]
        n = 0
        for _, r in t.iterrows():
            iso = to_iso(r["Country or territory"])
            if not iso:
                continue
            v = _num(r["Official figure"])
            date = re.sub(r"\[.*?\]", "", str(r["Official date"])).strip()
            yr = re.search(r"(19|20)\d\d", date)
            if v:
                inst[iso]["census_pop"] = int(v)
                inst[iso]["census_date"] = date
                inst[iso]["census_year"] = int(yr.group()) if yr else None
                inst[iso]["un_pop"] = _num(r.get("Population[1]"))
                n += 1
        # A date shared by several countries that is not a reference date (1 Jan / 1 Jul / 31 Dec) is the
        # compiled table's citation-access date, not a census date: mark it unverified instead of trusting it.
        from collections import Counter
        dates = Counter(v.get("census_date") for v in inst.values() if v.get("census_date"))
        for iso, v in inst.items():
            d = v.get("census_date") or ""
            if dates[d] >= 3 and not re.match(r"^(1 Jan|1 Jul|31 Dec)", d):
                v["census_date"] = "date unverified"
                v["census_year"] = None
                self.log(f"{iso}: official figure {v['census_pop']:,} carries an access date ({d}), marked unverified", "warn")
        LEDGER.count("nso", n)
        self.log(f"official population figures: {n}")

    def afcfta(self, inst):
        LEDGER.register(SourceRecord("afcfta", "AfCFTA Agreement: signatures, ratifications, deposits",
                                     "AfCFTA Secretariat / AU Commission (compiled)", "african",
                                     WIKI + "African_Continental_Free_Trade_Area", "Diplomacy lens: trade-bloc status",
                                     "CC BY-SA (compiled from AU depositary records)"))
        t = [x for x in wiki_tables("African_Continental_Free_Trade_Area") if "Deposited" in x.columns][0]
        n = 0
        for _, r in t.iterrows():
            iso = to_iso(r["Country"])
            if not iso:
                continue
            dep, rat, sig = (str(r[c]).strip().lower().startswith("yes") for c in ("Deposited", "Ratified", "Signed"))
            inst[iso]["afcfta"] = "state party" if dep else "ratified" if rat else "signed" if sig else "not signed"
            d = re.sub(r"\[.*?\]", "", str(r.get("Date of Deposit", ""))).strip()
            inst[iso]["afcfta_date"] = "" if d == "nan" else d
            n += 1
        LEDGER.count("afcfta", n)
        self.log(f"AfCFTA status: {n}")

    def iiag(self, inst):
        LEDGER.register(SourceRecord("iiag", "Ibrahim Index of African Governance (2022 edition, data to 2021)",
                                     "Mo Ibrahim Foundation", "african", "https://mo.ibrahim.foundation/iiag",
                                     "Governance lens and Diplomacy advisor", "Free for non-commercial use with attribution"))
        tabs = [x for x in wiki_tables("Ibrahim_Index_of_African_Governance") if "Score/100" in x.columns]
        n = 0
        for _, r in tabs[0].iterrows():
            iso = to_iso(r["Country"])
            if iso and _num(r["Score/100"]) is not None:
                inst[iso]["iiag"] = _num(r["Score/100"])
                inst[iso]["iiag_rank"] = _num(r["Rank/54"])
                inst[iso]["iiag_change"] = _num(r.get("Change 2012-2021"))
                n += 1
        LEDGER.count("iiag", n)
        self.log(f"IIAG scores: {n}")


# =========================================================================== faith
class FaithScout(Agent):
    name = "faith-scout"
    role = "Religious composition 2020 (Pew Research Center)"
    makes = ("faith",)

    def run(self):
        LEDGER.register(SourceRecord("pew", "Religious composition by country, 2020", "Pew Research Center", "international",
                                     "https://www.pewresearch.org/religion/", "Faith lens", "Pew terms (via compiled table)"))
        tabs = [x for x in wiki_tables("Religion_by_country") if "Christians" in x.columns and "Muslims" in x.columns]
        t = max(tabs, key=len)
        faith = {}
        for _, r in t.iterrows():
            iso = to_iso(r["Country"])
            if not iso:
                continue
            vals = {k: _num(r.get(c)) or 0 for k, c in (("christian", "Christians"), ("muslim", "Muslims"),
                                                       ("unaffiliated", "Unaffiliated"), ("hindu", "Hindus"),
                                                       ("buddhist", "Buddhists"), ("other", "Other religions"), ("jewish", "Jews"))}
            tot = _num(r.get("Total")) or sum(vals.values())
            if tot:
                faith[iso] = {k: round(100 * v / tot, 1) for k, v in vals.items()}
        LEDGER.count("pew", len(faith))
        self.bb["faith"] = faith
        self.log(f"faith composition: {len(faith)} countries")
        self.report.coverage = {"countries": len(faith)}
        return self.report


# =========================================================================== infrastructure
class InfraScout(Agent):
    name = "infra-scout"
    role = "Power plants, airports, ports, railways, mineral deposits, health facilities"
    makes = ("points",)

    def run(self):
        pts = {}
        pts["power"] = self.power()
        pts["airports"] = self.airports()
        pts["ports"] = self.ports()
        pts["mines"] = self.mines()
        pts["health"] = self.health()
        pts["rail"] = self.rail()
        self.bb["points"] = pts
        self.report.coverage = {k: len(v) for k, v in pts.items()}
        return self.report

    def power(self):
        LEDGER.register(SourceRecord("gppd", "Global Power Plant Database v1.3", "World Resources Institute", "international",
                                     "https://datasets.wri.org/dataset/globalpowerplantdatabase",
                                     "Power plants (capacity, fuel) -> Energy lens, Production yield, Great Dam wonders", "CC BY 4.0"))
        z = zipfile.ZipFile(io.BytesIO(http_get(
            "https://wri-dataportal-prod.s3.amazonaws.com/manual/global_power_plant_database_v_1_3.zip", binary=True)))
        f = [n for n in z.namelist() if n.endswith(".csv") and "global_power_plant_database" in n][0]
        d = pd.read_csv(z.open(f), low_memory=False)
        d = d[d.country.isin(ISO)]
        out = [dict(name=r["name"], iso=r.country, lon=r.longitude, lat=r.latitude, mw=float(r.capacity_mw),
                    fuel=r.primary_fuel, year=None if pd.isna(r.commissioning_year) else int(r.commissioning_year))
               for _, r in d.iterrows()]
        LEDGER.count("gppd", len(out))
        self.log(f"power plants: {len(out)} ({d.capacity_mw.sum()/1000:.0f} GW)")
        return out

    def airports(self):
        LEDGER.register(SourceRecord("ourairports", "OurAirports open airport database", "OurAirports", "international",
                                     "https://ourairports.com/data/", "Airports with scheduled service -> Aerodrome districts, hubs",
                                     "Public domain"))
        d = pd.read_csv(io.StringIO(http_get("https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv")))
        d["iso"] = d.iso_country.map(ISO2)
        d = d[d.iso.notna() & d.type.isin(["large_airport", "medium_airport"]) & (d.scheduled_service == "yes")]
        out = [dict(name=r["name"], iso=r.iso, lon=r.longitude_deg, lat=r.latitude_deg, type=r.type,
                    iata=r.iata_code if isinstance(r.iata_code, str) else "") for _, r in d.iterrows()]
        LEDGER.count("ourairports", len(out))
        self.log(f"airports with scheduled service: {len(out)}")
        return out

    def ports(self):
        import json
        from .agent import RAW
        gj = json.load(open(RAW / "ne_10m_ports.geojson"))
        out = []
        for f in gj["features"]:
            lon, lat = f["geometry"]["coordinates"]
            if -26 <= lon <= 64 and -36 <= lat <= 38:
                out.append(dict(name=f["properties"].get("name"), lon=lon, lat=lat,
                                rank=f["properties"].get("scalerank"), natlscale=f["properties"].get("natlscale")))
        self.log(f"ports (Natural Earth, incl. non-African shores to be clipped): {len(out)}")
        return out

    def mines(self):
        LEDGER.register(SourceRecord("usgs_deposits", "Major Mineral Deposits of the World (OFR 2005-1294)", "U.S. Geological Survey",
                                     "international", "https://mrdata.usgs.gov/major-deposits/",
                                     "Strategic resources (gold, copper, cobalt, diamonds, oil-free minerals) -> Mine improvements",
                                     "Public domain"))
        z = zipfile.ZipFile(io.BytesIO(http_get("https://mrdata.usgs.gov/major-deposits/ofr20051294-csv.zip", binary=True)))
        d = pd.read_csv(z.open("ofr20051294/deposit.csv"), encoding="latin1")
        d["iso"] = d.country.map(to_iso)
        d = d[d.iso.notna()]
        out = [dict(name=r.dep_name, iso=r.iso, lon=r.longitude, lat=r.latitude, commodity=str(r.commodity),
                    type=str(r.dep_type)) for _, r in d.iterrows()]
        LEDGER.count("usgs_deposits", len(out))
        self.log(f"major mineral deposits: {len(out)}")
        return out

    def health(self):
        LEDGER.register(SourceRecord("health_fac", "Public health facilities in sub-Saharan Africa (Maina et al. 2019)",
                                     "WHO Global Malaria Programme / KEMRI-Wellcome (via HDX)", "african",
                                     "https://data.humdata.org/dataset/health-facilities-in-sub-saharan-africa",
                                     "Health lens: facility density per region", "CC BY 4.0"))
        raw = http_get("https://data.humdata.org/dataset/eb1ba830-9464-43c8-9370-28cee0c99f5d/resource/"
                       "758d5c17-88f4-42b2-9d4b-4bfe32d4acf7/download/sub-saharan_health_facilities.xlsx", binary=True, timeout=300)
        d = pd.read_excel(io.BytesIO(raw))
        d.columns = [c.strip() for c in d.columns]
        lat = [c for c in d.columns if c.lower().startswith("lat")][0]
        lon = [c for c in d.columns if c.lower().startswith("long")][0]
        d = d[d[lat].notna() & d[lon].notna()]
        ftype = [c for c in d.columns if c.lower().startswith("facility_t") or "type" in c.lower()][0]
        out = [dict(lon=float(r[lon]), lat=float(r[lat]), iso=to_iso(r["Country"]), type=str(r[ftype]))
               for _, r in d.iterrows()]
        LEDGER.count("health_fac", len(out))
        self.log(f"health facilities: {len(out):,}")
        return out

    def rail(self):
        import json
        from .agent import RAW
        gj = json.load(open(RAW / "ne_10m_railroads.geojson"))
        lines = []
        for f in gj["features"]:
            g = f["geometry"]
            parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
            for p in parts:
                if any(-26 <= x <= 64 and -36 <= y <= 38 for x, y in p[:: max(1, len(p) // 5)]):
                    lines.append(p)
        self.log(f"rail segments in bbox: {len(lines)}")
        return lines


# =========================================================================== hazards & conflict
class HazardScout(Agent):
    name = "hazard-scout"
    role = "Earthquakes (USGS), INFORM risk (EC JRC/OCHA), political violence (ACLED via HDX)"
    makes = ("hazards",)

    def run(self):
        hz = {"quakes": self.quakes(), "inform": self.inform(), "acled": self.acled()}
        self.bb["hazards"] = hz
        self.report.coverage = {"quakes": len(hz["quakes"]), "inform": len(hz["inform"]), "acled_countries": len(hz["acled"])}
        return self.report

    def quakes(self):
        LEDGER.register(SourceRecord("usgs_eq", "ANSS Comprehensive Earthquake Catalog (M4.5+, 1975-2026)", "U.S. Geological Survey",
                                     "international", "https://earthquake.usgs.gov/earthquakes/search/", "Disaster lens",
                                     "Public domain"))
        csv = http_get("https://earthquake.usgs.gov/fdsnws/event/1/query",
                       params={"format": "csv", "starttime": "1975-01-01", "endtime": "2026-11-01", "minmagnitude": 4.5,
                               "minlatitude": -36, "maxlatitude": 38, "minlongitude": -26, "maxlongitude": 64,
                               "orderby": "magnitude", "limit": 20000}, timeout=300)
        d = pd.read_csv(io.StringIO(csv))
        out = [dict(lon=r.longitude, lat=r.latitude, mag=r.mag, time=str(r.time)[:10], place=str(r.place))
               for _, r in d.iterrows()]
        LEDGER.count("usgs_eq", len(out))
        self.log(f"earthquakes M4.5+: {len(out)}")
        return out

    def inform(self):
        LEDGER.register(SourceRecord("inform", "INFORM Risk Index 2025", "European Commission JRC / UN OCHA (via HDX)",
                                     "international", "https://data.humdata.org/dataset/inform-risk-index",
                                     "Disaster & crisis risk (hazard, vulnerability, coping capacity)", "CC BY 4.0"))
        raw = http_get("https://data.humdata.org/dataset/f5ec2ee7-8a1b-49b4-864b-70bdb582a022/resource/"
                       "11a789fc-e9b3-48c6-b1e6-260959799220/download/inform_risk_2025_v070.xlsx", binary=True)
        x = pd.ExcelFile(io.BytesIO(raw))
        sheet = [s for s in x.sheet_names if "risk" in s.lower()][0]
        d = x.parse(sheet, header=None)
        # find header row containing ISO3
        hdr = d.index[d.apply(lambda r: r.astype(str).str.contains("ISO3").any(), axis=1)][0]
        d.columns = d.iloc[hdr].astype(str).str.strip()
        d = d.iloc[hdr + 1:]
        out = {}
        for _, r in d.iterrows():
            iso = r.get("ISO3")
            if iso in COUNTRIES:
                out[iso] = {k: _num(r.get(c)) for k, c in (("risk", "INFORM RISK"), ("hazard", "HAZARD & EXPOSURE"),
                                                          ("vulnerability", "VULNERABILITY"),
                                                          ("coping", "LACK OF COPING CAPACITY"))}
        LEDGER.count("inform", len(out))
        self.log(f"INFORM risk: {len(out)} countries")
        return out

    def acled(self):
        LEDGER.register(SourceRecord("acled", "Political violence events & fatalities by admin area (HDX aggregates)",
                                     "Armed Conflict Location & Event Data (ACLED)", "international",
                                     "https://data.humdata.org/organization/acled",
                                     "Conflict lens: events and fatalities, last 12 months, by country and admin-1",
                                     "ACLED terms of use (aggregated data)"))
        res = http_get("https://data.humdata.org/api/3/action/package_search",
                       params={"fq": "organization:acled", "q": "conflict data", "rows": 400}, as_json=True)
        out = {}
        for p in res["result"]["results"]:
            iso = None
            for g in p.get("groups", []):
                if g.get("name", "").upper() in COUNTRIES:
                    iso = g["name"].upper()
            if not iso:
                continue
            urls = [r["url"] for r in p["resources"] if "political_violence_events_and_fatalities" in r["url"]]
            if not urls:
                continue
            try:
                d = pd.read_excel(io.BytesIO(http_get(urls[0], binary=True)), sheet_name=-1)
            except Exception as e:  # noqa: BLE001
                self.log(f"ACLED {iso}: {e}", "warn")
                continue
            months = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                                  "August", "September", "October", "November", "December"], 1)}
            d["t"] = d.Year * 12 + d.Month.map(months)
            last = d.t.max()
            recent = d[d.t > last - 12]
            by_adm = recent.groupby("Admin1")[["Events", "Fatalities"]].sum() if "Admin1" in d.columns else None
            out[iso] = {"events": int(recent.Events.sum()), "fatalities": int(recent.Fatalities.sum()),
                        "through": f"{int(d.loc[d.t.idxmax(), 'Year'])}-{months[d.loc[d.t.idxmax(), 'Month']]:02d}",
                        "admin1": {str(k): [int(v.Events), int(v.Fatalities)] for k, v in by_adm.iterrows()} if by_adm is not None else {}}
        LEDGER.count("acled", len(out))
        self.log(f"ACLED: {len(out)} countries")
        return out


# =========================================================================== knowledge
class KnowledgeScout(Agent):
    name = "knowledge-scout"
    role = "Research institutions and scientific output (OpenAlex)"
    makes = ("science",)

    def run(self):
        LEDGER.register(SourceRecord("openalex", "OpenAlex institutions and works", "OurResearch (OpenAlex)", "international",
                                     "https://openalex.org/", "Campus districts, Great Library wonders, Science lens", "CC0"))
        inst = []
        for page in range(1, 6):          # top 1,000 institutions by citations
            js = http_get("https://api.openalex.org/institutions",
                          params={"filter": "continent:africa", "sort": "cited_by_count:desc", "per_page": 200,
                                  "page": page,
                                  "select": "display_name,country_code,geo,works_count,cited_by_count,type,summary_stats"},
                          as_json=True)
            for r in js["results"]:
                iso = ISO2.get(r.get("country_code") or "")
                g = r.get("geo") or {}
                if iso and g.get("latitude") is not None:
                    inst.append(dict(name=r["display_name"], iso=iso, lon=g["longitude"], lat=g["latitude"], city=g.get("city"),
                                     type=r["type"], works=r["works_count"], cites=r["cited_by_count"],
                                     h=(r.get("summary_stats") or {}).get("h_index")))
            if not js["results"]:
                break
        # national output in the last full year
        js = http_get("https://api.openalex.org/works",
                      params={"filter": "institutions.continent:africa,publication_year:2025",
                              "group_by": "institutions.country_code"}, as_json=True)
        works = {}
        for g in js.get("group_by", []):
            iso = ISO2.get(str(g["key"]).split("/")[-1].upper())
            if iso:
                works[iso] = g["count"]
        LEDGER.count("openalex", len(inst))
        self.bb["science"] = {"institutions": inst, "works_2025": works}
        self.log(f"institutions: {len(inst)}; countries with 2025 works: {len(works)}")
        self.report.coverage = {"institutions": len(inst), "countries": len(works)}
        return self.report


# =========================================================================== wonders (World Heritage)
class HeritageScout(Agent):
    name = "heritage-scout"
    role = "UNESCO World Heritage sites (per-country lists with coordinates)"
    makes = ("heritage",)

    def run(self):
        LEDGER.register(SourceRecord("whc", "World Heritage List", "UNESCO World Heritage Centre (via per-country Wikipedia lists)",
                                     "international", "https://whc.unesco.org/en/list/",
                                     "Natural & cultural Wonders", "UNESCO data; compiled tables CC BY-SA"))
        sites, seen = [], set()
        for iso, (name, _) in COUNTRIES.items():
            cname = {"COD": "the_Democratic_Republic_of_the_Congo", "COG": "the_Republic_of_the_Congo",
                     "CAF": "the_Central_African_Republic", "GMB": "the_Gambia", "CIV": "Ivory_Coast",
                     "STP": "São_Tomé_and_Príncipe", "TZA": "Tanzania", "ESH": None}.get(iso, name.replace(" ", "_"))
            if cname is None:
                continue
            try:
                html = http_get(WIKI + f"List_of_World_Heritage_Sites_in_{cname}")
            except RuntimeError:
                continue
            for s in self.parse(html, iso):
                key = s["name"].lower()
                if key not in seen:
                    seen.add(key)
                    sites.append(s)
        n_listed = len(sites)
        sites = self.geocode(sites)
        self.log(f"geocoded {len(sites)}/{n_listed} listed sites")
        LEDGER.count("whc", len(sites))
        self.bb["heritage"] = sites
        self.log(f"World Heritage sites with coordinates: {len(sites)}")
        self.report.coverage = {"sites": len(sites), "countries": len({s['iso'] for s in sites})}
        return self.report

    @staticmethod
    def parse(html, iso):
        """Rows: site (linked article), location, criteria '(cultural|natural|mixed)', year.
        Coordinates come from each linked article via the MediaWiki coordinates API."""
        soup = BeautifulSoup(html, "lxml")
        out = []
        for tbl in soup.select("table.wikitable"):
            rows = [tr for tr in tbl.select("tr") if tr.get_text(strip=True)]
            if not rows:
                continue
            head = " ".join(c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"]))
            if "site" not in head or ("criteria" not in head and "unesco" not in head):
                continue
            prev = tbl.find_previous(["h2", "h3"])
            if prev and "tentative" in prev.get_text().lower():
                continue
            for tr in rows[1:]:
                cells = tr.find_all(["td", "th"])
                if len(cells) < 4:
                    continue
                a = cells[0].find("a", href=True)
                if not a or "/wiki/" not in a["href"]:
                    continue
                title = a.get("title") or a["href"].split("/wiki/")[-1]
                txt = tr.get_text(" ", strip=True).lower()
                kind = "mixed" if "(mixed)" in txt else "natural" if "(natural)" in txt else "cultural"
                yr = re.search(r"\b(19[789]\d|20[012]\d)\b", " ".join(c.get_text(" ") for c in cells[2:]))
                name = re.sub(r"\[.*?\]", "", cells[0].get_text(" ", strip=True)).strip()
                out.append(dict(name=name, title=title, iso=iso, year=int(yr.group()) if yr else None, kind=kind,
                                danger="danger" in txt))
        return out

    @staticmethod
    def geocode(sites):
        titles = sorted({s["title"] for s in sites})
        coords = {}
        for i in range(0, len(titles), 20):
            chunk = titles[i:i + 20]
            time.sleep(1.0)   # be polite to the MediaWiki API
            js = http_get("https://en.wikipedia.org/w/api.php",
                          params={"action": "query", "prop": "coordinates", "redirects": 1, "format": "json",
                                  "titles": "|".join(chunk), "colimit": 500}, as_json=True, retries=7)
            q = js.get("query", {})
            hop = {r["from"]: r["to"] for r in q.get("normalized", []) + q.get("redirects", [])}
            got = {p["title"]: p["coordinates"][0] for p in q.get("pages", {}).values() if p.get("coordinates")}
            for t in chunk:
                tt = t
                for _ in range(3):
                    tt = hop.get(tt, tt)
                if tt in got:
                    coords[t] = (got[tt]["lat"], got[tt]["lon"])
        out = []
        for s in sites:
            if s["title"] in coords:
                s["lat"], s["lon"] = coords[s["title"]]
                out.append(s)
        return out
