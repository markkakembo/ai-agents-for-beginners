"""Nine advisor agents. Each one reads only the reconciled country table (the
retrieval store) and writes a short briefing in which every sentence carries
the id of the source it came from. Deterministic templates: no number in a
briefing can come from anywhere but the data. (advisors_llm.py shows how to
put a conversational LLM on top using the same retrieval tool.)"""
from __future__ import annotations

from .agent import Agent
from .config import COUNTRIES, ISO

ADVISORS = [
    ("economic", "Economic Advisor", "Gold"),
    ("science", "Science Advisor", "Science"),
    ("military", "Security Advisor", "Military"),
    ("culture", "Culture Advisor", "Culture"),
    ("faith", "Faith Advisor", "Faith"),
    ("food", "Agriculture Advisor", "Food"),
    ("industry", "Energy & Industry Advisor", "Production"),
    ("health", "Health Advisor", "Health"),
    ("diplomacy", "Diplomatic Advisor", "Diplomacy"),
]


def fmt(v, unit=""):
    if v is None:
        return "n/a"
    if unit == "$":
        if v >= 1e12:
            return f"${v/1e12:.2f} trillion"
        if v >= 1e9:
            return f"${v/1e9:.1f} billion"
        return f"${v/1e6:.0f} million"
    if unit == "%":
        return f"{v:.1f}%"
    if isinstance(v, float) and abs(v) < 100:
        return f"{v:.1f}"
    return f"{v:,.0f}"


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


class AdvisorCouncil(Agent):
    name = "advisors"
    role = "Nine advisors write cited briefings per civ from the reconciled store."
    needs = ("countries", "cities", "wonders", "dhs", "epidemics", "almanac")
    makes = ("briefings",)

    def run(self):
        C = self.bb["countries"]
        self.C = C
        out = {}
        for iso in ISO:
            out[iso] = {k: getattr(self, k)(iso, C[iso]) for k, *_ in ADVISORS}
        self.bb["briefings"] = out
        self.report.coverage = {"countries": len(out), "advisors": len(ADVISORS)}
        return self.report

    # helpers ---------------------------------------------------------------
    def rank(self, iso, key, desc=True):
        vals = [(c, self.C[c].get(key)) for c in ISO if isinstance(self.C[c].get(key), (int, float))]
        if not any(c == iso for c, _ in vals):
            return None
        vals.sort(key=lambda t: -t[1] if desc else t[1])
        return [c for c, _ in vals].index(iso) + 1, len(vals)

    def r(self, iso, key, desc=True):
        rk = self.rank(iso, key, desc)
        return f" ({ordinal(rk[0])} of {rk[1]})" if rk else ""

    def yr(self, iso, key):
        y = self.bb["stat_years"].get(iso, {}).get(key)
        return f", {y}" if y else ""

    # advisors --------------------------------------------------------------
    def economic(self, iso, c):
        L = []
        if c.get("gdp_usd"):
            L.append((f"Our treasury: GDP of {fmt(c['gdp_usd'], '$')}{self.yr(iso, 'gdp_usd')}{self.r(iso, 'gdp_usd')}.", "wdi"))
        if c.get("gdp_pc_ppp"):
            L.append((f"Each citizen produces {fmt(c['gdp_pc_ppp'])} international dollars a year (PPP){self.r(iso, 'gdp_pc_ppp')}.", "wdi"))
        if c.get("growth") is not None:
            L.append((f"Real growth was {fmt(c['growth'], '%')}{self.yr(iso, 'growth')}{self.r(iso, 'growth')}.", "wdi"))
        if c.get("inflation") is not None:
            L.append((f"Prices rose {fmt(c['inflation'], '%')}{self.yr(iso, 'inflation')}.", "wdi"))
        if c.get("resource_rents") is not None and c["resource_rents"] > 10:
            L.append((f"Beware the resource curse: natural-resource rents are {fmt(c['resource_rents'], '%')} of GDP.", "wdi"))
        if c.get("remit_gdp") and c["remit_gdp"] > 5:
            L.append((f"Our diaspora sends home {fmt(c['remit_gdp'], '%')} of GDP in remittances.", "wdi"))
        if c.get("poverty") is not None:
            L.append((f"{fmt(c['poverty'], '%')} of people live on under $2.15 a day{self.yr(iso, 'poverty')}.", "wdi"))
        return L

    def science(self, iso, c):
        L = []
        if c.get("works_2025"):
            L.append((f"Our scholars published {c['works_2025']:,} research works in 2025{self.r(iso, 'works_2025')}.", "openalex"))
        inst = sorted([i for i in self.bb["science"]["institutions"] if i["iso"] == iso], key=lambda i: -i["cites"])
        if inst:
            L.append((f"Our leading institution is {inst[0]['name']} ({inst[0]['cites']:,} citations).", "openalex"))
        if c.get("tertiary_enrol") is not None:
            L.append((f"Tertiary enrolment is {fmt(c['tertiary_enrol'], '%')}{self.yr(iso, 'tertiary_enrol')}{self.r(iso, 'tertiary_enrol')}.", "wdi"))
        if c.get("rnd_gdp") is not None:
            L.append((f"We invest {c['rnd_gdp']:.2f}% of GDP in R&D{self.yr(iso, 'rnd_gdp')}.", "wdi"))
        if c.get("internet") is not None:
            L.append((f"{fmt(c['internet'], '%')} of citizens use the internet{self.r(iso, 'internet')}.", "wdi"))
        return L

    def military(self, iso, c):
        L = []
        if c.get("armed_forces"):
            L.append((f"We field {c['armed_forces']:,.0f} armed-forces personnel{self.yr(iso, 'armed_forces')}.", "wdi"))
        if c.get("mil_gdp") is not None:
            L.append((f"Defence absorbs {fmt(c['mil_gdp'], '%')} of GDP{self.r(iso, 'mil_gdp')}.", "wdi"))
        if c.get("conflict_events") is not None:
            L.append((f"ACLED recorded {c['conflict_events']:,} political-violence events and {c['conflict_fatal']:,} "
                      f"fatalities in the 12 months to {c['conflict_through']}{self.r(iso, 'conflict_fatal')}.", "acled"))
        if c.get("inform") and c["inform"].get("risk") is not None:
            L.append((f"INFORM rates our crisis risk {c['inform']['risk']}/10 (hazard {c['inform']['hazard']}, "
                      f"coping gap {c['inform']['coping']}).", "inform"))
        if c.get("quakes"):
            L.append((f"{c['quakes']:,} earthquakes of M4.5+ have struck our land since 1975.", "usgs_eq"))
        return L

    def culture(self, iso, c):
        L = []
        w = [x for x in self.bb["wonders"] if x["iso"] == iso and x["kind"] in ("Natural Wonder", "Cultural Wonder")]
        if w:
            names = ", ".join(x["name"] for x in w[:4])
            L.append((f"We hold {len(w)} UNESCO World Heritage wonders: {names}{'…' if len(w) > 4 else ''}.", "whc"))
        else:
            L.append(("No World Heritage site of ours is mapped yet.", "whc"))
        if c.get("tourists"):
            L.append((f"{c['tourists']:,.0f} international visitors arrived{self.yr(iso, 'tourists')}{self.r(iso, 'tourists')}.", "wdi"))
        cities = [x for x in self.bb["cities"] if x["iso"] == iso]
        if cities:
            L.append((f"Our largest city is {cities[0]['name']} ({cities[0]['pop']:,}).", "ne"))
        return L

    def faith(self, iso, c):
        f = c.get("faith")
        if not f:
            return [("No religious-composition estimate is published for us.", "pew")]
        top = sorted(f.items(), key=lambda kv: -kv[1])
        L = [(f"Our people are {top[0][1]:.0f}% {top[0][0]}" + (f" and {top[1][1]:.0f}% {top[1][0]}" if top[1][1] >= 3 else "") + " (2020).", "pew")]
        if top[0][1] < 60:
            L.append(("No single faith holds a two-thirds majority — a plural realm.", "pew"))
        return L

    def food(self, iso, c):
        L = []
        if c.get("agri_gdp") is not None:
            L.append((f"Farming makes up {fmt(c['agri_gdp'], '%')} of GDP{self.r(iso, 'agri_gdp')}.", "wdi"))
        if c.get("emp_agri") is not None:
            L.append((f"{fmt(c['emp_agri'], '%')} of workers are in agriculture (ILO model).", "wdi"))
        if c.get("crop_pct") is not None:
            L.append((f"Satellites see cropland on {fmt(c['crop_pct'], '%')} of our land, forest on {fmt(c['forest_cover_pct'], '%')}, "
                      f"bare desert on {fmt(c['desert_pct'], '%')}.", "worldcover"))
        if c.get("arable_pct") is not None:
            L.append((f"Arable land is {fmt(c['arable_pct'], '%')} of territory{self.yr(iso, 'arable_pct')}.", "wdi"))
        return L

    def industry(self, iso, c):
        L = []
        if c.get("elec_access") is not None:
            L.append((f"{fmt(c['elec_access'], '%')} of citizens have electricity{self.yr(iso, 'elec_access')}{self.r(iso, 'elec_access')}.", "wdi"))
        if c.get("elec_twh"):
            mix = sorted(((k[4:], v) for k, v in c.items() if k.startswith("mix_") and v), key=lambda kv: -kv[1])[:3]
            L.append((f"We generate {c['elec_twh']:.1f} TWh a year; mix: " + ", ".join(f"{k.replace('_', ' ')} {v:.0f}%" for k, v in mix) + ".", "owid_energy"))
        if c.get("power_mw_gppd"):
            L.append((f"{c['power_mw_gppd']:,} MW of mapped power plants stand on our hexes.", "gppd"))
        if c.get("manuf_gdp") is not None:
            L.append((f"Manufacturing is {fmt(c['manuf_gdp'], '%')} of GDP{self.r(iso, 'manuf_gdp')}.", "wdi"))
        if c.get("mines"):
            L.append((f"USGS lists {c['mines']} major mineral deposits in our territory.", "usgs_deposits"))
        return L

    def health(self, iso, c):
        L = []
        if c.get("life_exp") is not None:
            L.append((f"Life expectancy is {c['life_exp']:.1f} years{self.yr(iso, 'life_exp')}{self.r(iso, 'life_exp')}.", "wdi"))
        if c.get("u5_mort") is not None:
            L.append((f"{c['u5_mort']:.0f} of every 1,000 children die before age five.", "who"))
        if c.get("uhc_index") is not None:
            L.append((f"Universal health coverage index: {c['uhc_index']:.0f}/100{self.r(iso, 'uhc_index')}.", "who"))
        if c.get("doctors_10k") is not None:
            L.append((f"{c['doctors_10k']:.1f} doctors per 10,000 people.", "who"))
        if c.get("malaria_inc"):
            L.append((f"Malaria incidence: {c['malaria_inc']:.0f} per 1,000 at risk.", "who"))
        if c.get("health_fac"):
            L.append((f"{c['health_fac']:,} public health facilities are geolocated.", "health_fac"))
        if c.get("hiv_prev") is not None:
            L.append((f"HIV prevalence among adults is {c['hiv_prev']:.1f}%{self.yr(iso, 'hiv_prev')}{self.r(iso, 'hiv_prev')}.", "wdi"))
        if c.get("tb_inc") is not None:
            L.append((f"Tuberculosis strikes {c['tb_inc']:.0f} per 100,000 a year.", "wdi"))
        E = self.bb["epidemics"]
        ch = E["cholera"].get(iso)
        if ch and ch["cases_2020_24"]:
            L.append((f"Cholera: {ch['cases_2020_24']:,} reported cases 2020–2024 (peak {ch['peak_cases']:,} in {ch['peak_year']}).", "cholera"))
        mp = E["mpox"].get(iso)
        if mp and mp["cases"]:
            L.append((f"Mpox: {mp['cases']:,} confirmed cases and {mp['deaths']:,} deaths since 2022.", "mpox"))
        eb = [o for o in E["ebola"] if o["iso"] == iso]
        if eb:
            L.append((f"Ebola has struck {len(eb)} time{'s' if len(eb) > 1 else ''} since 1976 "
                      f"({sum(o['cases'] or 0 for o in eb):,.0f} cases, {sum(o['deaths'] or 0 for o in eb):,.0f} deaths).", "ebola"))
        sv = self.bb["dhs"]["surveys"].get(iso, {})
        if sv:
            yrs = sorted({v[:4] for v in sv.values()})
            L.append((f"Household surveys map our provinces ({', '.join(yrs)}): open the DHS lenses to see them.", "dhs"))
        return L

    def diplomacy(self, iso, c):
        L = [(f"We sit in the AU's {c['au_region']} region; blocs: {', '.join(c['recs']) or 'none'}.", "au")]
        ind = self.bb.get("almanac", {}).get(iso, {}).get("independence")
        if ind:
            L.append((f"We won independence on {ind['date']} from {ind.get('from_power') or ind['power']}.", "decolonisation"))
        dsp = self.bb.get("almanac", {}).get(iso, {}).get("diaspora")
        if dsp:
            L.append((f"{dsp['emigrants_2024']:,} of our people live abroad, {dsp['in_africa_pct']}% of them elsewhere in Africa.", "undesa_ims"))
        if c.get("afcfta"):
            L.append((f"AfCFTA status: {c['afcfta']}" + (f" (instrument deposited {c['afcfta_date']})" if c.get("afcfta_date") else "") + ".", "afcfta"))
        if c.get("iiag") is not None:
            ch = c.get("iiag_change")
            L.append((f"Ibrahim governance score {c['iiag']}/100, ranked {ordinal(int(c['iiag_rank']))} of 54"
                      + (f"; {'+' if ch >= 0 else ''}{ch} since 2012" if ch is not None else "") + ".", "iiag"))
        if c.get("census_pop"):
            L.append((f"Our statisticians count {c['census_pop']:,} people ({c['census_date']}).", "nso"))
        return L
