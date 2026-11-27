"""Verifier agent (lesson 06, trustworthy agents): checks the build against
hard invariants before anything is published, and writes a reflection
(lesson 09, metacognition) listing what the map does NOT know."""
from __future__ import annotations

import numpy as np

from .agent import Agent
from .config import COUNTRIES, ISO


class Verifier(Agent):
    name = "verifier"
    role = "Check invariants, coverage and plausibility; veto the build on hard failures."
    needs = ("countries", "regions", "civ", "briefings")
    makes = ("verdict",)

    def run(self):
        C, g, H = self.bb["countries"], self.bb["grid"], self.bb["hex"]
        hard, soft = [], []
        missing = [c for c in ISO if C[c]["hexes"] == 0]
        if missing:
            hard.append(f"countries without hexes: {missing}")
        for c in ISO:
            tgt = self.bb["calibration"].get(c, {}).get("target")
            if tgt and abs(C[c]["pop"] - tgt) / tgt > 0.01:
                hard.append(f"{c}: hex population {C[c]['pop']:,} != calibration target {tgt:,}")
        tot = sum(C[c]["pop"] for c in ISO)
        if not (1.2e9 < tot < 1.8e9):
            hard.append(f"continental population {tot:,.0f} outside plausible 1.2-1.8 bn")
        gdp = sum(C[c].get("gdp_usd") or 0 for c in ISO)
        if not (1.5e12 < gdp < 5e12):
            soft.append(f"continental GDP {gdp/1e12:.2f} tn outside expected 1.5-5 tn")
        if int(np.isnan(g["elev"]).sum()) > 50:
            soft.append(f"{int(np.isnan(g['elev']).sum())} hexes without elevation")
        # coverage per field
        fields = ["gdp_usd", "life_exp", "elec_access", "growth", "faith", "iiag", "afcfta", "conflict_events",
                  "inform", "works_2025", "tertiary_enrol", "uhc_index"]
        cov = {f: sum(1 for c in ISO if C[c].get(f) is not None) for f in fields}
        for f, k in cov.items():
            if k < 0.7 * len(ISO):
                soft.append(f"low coverage: {f} known for {k}/{len(ISO)} civs")
        ratios = {c: v["ratio"] for c, v in self.bb["calibration"].items() if v.get("ratio")}
        far = {c: r for c, r in ratios.items() if not 0.5 <= r <= 2.0}
        if far:
            soft.append("HRSL raw vs official population differs >2x for " + ", ".join(f"{c} ({r})" for c, r in far.items()))
        gaps = {c: C[c]["census_gap_pct"] for c in ISO if C[c].get("census_gap_pct") is not None and abs(C[c]["census_gap_pct"]) > 30}
        if gaps:
            soft.append("NSO figure differs from UN WPP 2024 by >30% (likely an old census, not a current count): "
                        + ", ".join(f"{c} ({v:+.0f}%)" for c, v in gaps.items()))
        whs = {w["iso"] for w in self.bb["heritage"]}
        verdict = dict(ok=not hard, hard=hard, soft=soft, coverage=cov,
                       population_total=tot, gdp_total=gdp,
                       hrsl_ratio=ratios,
                       blind_spots=[
                           "Gold (GDP) below country level is MODELLED: national GDP split by population share. "
                           "No harmonised subnational GDP exists for most African states.",
                           "Faith is national only (Pew 2020); no consistent subnational religion data is public.",
                           "Census recency varies from 2024 (Uganda, Morocco, Tunisia) to 1984 (DR Congo) and never (Eritrea); "
                           "the grid uses one common vintage (UN WPP 2024) and shows each NSO figure and its gap beside it.",
                           f"World Heritage sites geocoded for {len(whs)} of {len(ISO)} civs (per-country list pages differ in format).",
                           "Power plants are WRI GPPD v1.3 (to ~2021): GERD and other recent megaprojects may be missing.",
                           "City populations are Natural Earth (UN World Urbanization Prospects vintage), not 2026 figures.",
                           "DHS subnational values come from the latest survey since 2010 in each country (vintages differ, "
                           "e.g. 2014 vs 2023) and cover only countries that ran a DHS/MIS/AIS; North Africa is largely absent.",
                           "Ebola outbreaks are placed at the named town/province where the outbreak record names one, else at the "
                           "country's most populous area.",
                           "Cholera counts are cases reported to WHO; under-reporting is large and varies by country.",
                           "Religion and ethnicity by region come from Afrobarometer surveys (about 1,200-2,400 people per country), "
                           "not DHS: the DHS public API has no religion or ethnicity by region. Small regions have wide margins (n shown).",
                           "Ethnic homelands are GeoEPR settlement areas of politically relevant groups, not every ethnic group.",
                           "IMF WEO projections were not used: the IMF API refused automated requests from this sandbox.",
                       ])
        self.bb["verdict"] = verdict
        for m in hard:
            self.log(m, "error")
        for m in soft:
            self.log(m, "warn")
        self.report.ok = not hard
        self.report.coverage = cov
        return self.report
