# Lesson 11 — Africa Civ: a multi-agent data pipeline that turns a continent into a strategy map

> Inspired by Andrej Karpathy's *USA Civ* (real US data poured into a Civilization-style hex map). This is the African
> version, built as a capstone for this course: **twelve cooperating agents** fetch, reconcile, translate and verify data
> from **17 African and international sources**, then publish a playable map.

**Open the map:** serve `web/` with any static server (`python -m http.server -d web 8000`) and visit http://localhost:8000.

![Terrain lens with Lagos City View](images/africa-civ-terrain.png)

## What you get

| | |
|---|---|
| **Grid** | 55,279 equal-area hexes of 25 km (Lambert azimuthal, centred on Africa): same scale as the US original |
| **Civs** | 55: the 54 AU/UN member states plus Western Sahara (SADR). Somaliland is folded into Somalia, matching the AU position |
| **Regions** | 859 admin-1 units (states, provinces, wilayas, counties). This is Africa's equivalent of US counties |
| **Cities** | City View for the 500 largest metros, with districts derived from real infrastructure |
| **Lenses** | 44 lenses: political, AU regions, trade blocs, AfCFTA, governance, terrain, elevation, cropland, forest, density, youth, census-vs-UN, faith, gold (GDP), wealth, growth, poverty, electricity, production, internet, degrees, science, life expectancy, clinics, conflict, seismic, crisis risk, plus **8 epidemic lenses** (HIV, malaria parasite rate, malaria RDT positivity, bed nets, cholera, mpox, Ebola, TB) and **9 subnational household-survey (DHS) lenses** (stunting, under-5 mortality, vaccination, water, electricity, women's schooling, women's phone ownership, poorest wealth fifth, fertility) |
| **Landscape** | Overlays for rivers, lakes (the seven African Great Lakes highlighted), the Great Rift Valley's two branches plus the Nubia–Somalia plate boundary, named forest blocks, and glowing outlines around dense-population clusters. The **Landscape** panel lists them all with fly-to |
| **Advisors** | Nine (Economic, Science, Security, Culture, Faith, Agriculture, Energy & Industry, Health, Diplomatic), and every sentence cites its source |
| **Almanac** | Side drawer with a country dropdown: independence date and colonial power, every head of state and government (Wikidata), politically relevant ethnic groups and their access to power (ETH Zürich EPR), language counts (Glottolog), listed genocides with death estimates, World Bank projections to 2050, GDP growth forecasts, and the diaspora (UN DESA migrant stock, top destinations, remittances) |
| **Faith & ethnicity by region** | 8 lenses from Afrobarometer Round 10 (2024–25; Round 9 where absent): religious majority, Muslim, Christian, Catholic and traditional-religion shares, ethnic diversity, largest group's share, plus GeoEPR ethnic homelands coloured by access to power. Each tile shows its survey region's faith bars, top ethnic groups and sample size |
| **Flags** | Each country's flag (flag-icons, MIT) drawn at its label point on the map and shown in the Almanac, Civ panel and advisors |
| **Explorer** | Any indicator × any indicator for 55 civs or 859 regions: scatter plot (auto log axes, Pearson r) + sortable table, linked to the map |
| **Wonders** | 185, chosen by published rules (UNESCO sites, Great Libraries, Great Dams, Great Peaks, Great Lakes, Great Mines) |

## How the data becomes Civilization language

| Civ concept | Real-world data |
|---|---|
| **Gold** | GDP (World Bank). Below country level it is *modelled*: national GDP split by population share, labelled as such |
| **Food** | Cropland share of the hex (ESA WorldCover 10 m, 2021), +1 on rivers |
| **Production** | Installed generation (WRI Global Power Plant DB) + USGS major mineral deposits |
| **Science** | OpenAlex citations of the research institutions located in the hex |
| **Culture** | UNESCO World Heritage sites |
| **Faith** | Pew Research Center 2020 composition (national only: no consistent subnational data exists) |
| **Terrain** | WorldCover mix + relief from AWS Terrain Tiles: desert crossed by a major river becomes **Floodplains** (hello, Nile) |
| **Districts** | Government Plaza (capital), Campus (≥50k citations within 30 km), Harbor (port ≤25 km), Aerodrome, Industrial Zone (≥500 MW ≤60 km), Mine (USGS deposit ≤75 km), Theater Square, Preserve, Commercial Hub |
| **Citizens** | National employment mix by sector (ILO model via WDI). City-level occupation data isn't published consistently, and the app says so |

Lagos gets Campus + Harbor + Aerodrome + Industrial Zone + Commercial Hub; Lubumbashi is a *Copper metropolis*;
Johannesburg is a *Knowledge capital* with a gold Mine district. The full rulebook is in the app's **?** panel.

## Sources

**African institutions (intra-continental)**

| Publisher | Dataset | Used for |
|---|---|---|
| National statistics offices (NPC Nigeria, ESS Ethiopia, CAPMAS, Stats SA, KNBS, NBS Tanzania, UBOS, …) | Latest census / official population figure | Census lens, Diplomatic advisor, verification of UN totals |
| African Union Commission | Member states, 5 AU regions, 8 recognised RECs (+AES) | Political, AU region and trade-bloc lenses |
| AfCFTA Secretariat | Signatures, ratifications, deposits | AfCFTA lens |
| Mo Ibrahim Foundation | Ibrahim Index of African Governance (2022 ed.) | Governance lens |
| KEMRI-Wellcome / WHO (Maina et al. 2019) | 98,745 geolocated public health facilities in SSA | Clinics lens, City View |
| National statistics offices with the DHS Program (ICF/USAID) | Demographic & Health, Malaria Indicator and AIDS Indicator Surveys, by survey region | 13 subnational health and household lenses, mapped through each survey's own region polygons |

**Epidemics**: Malaria Atlas Project (*P. falciparum* parasite rate surface, latest year) · WHO cholera reports and
mpox confirmed cases (via Our World in Data) · WHO/CDC Ebola outbreak records since 1976 (compiled list, geocoded to the
named town or province) · World Bank/WHO HIV prevalence and TB incidence.

**Almanac**: decolonisation records (independence, colonial power) · Wikidata office holders · ETH Zürich Ethnic Power
Relations 2021 · Glottolog 5 · List of genocides (plus events Wikidata classifies as genocide, labelled separately) ·
World Bank population projections and Global Economic Prospects · UN DESA International Migrant Stock 2024.

**Faith & ethnicity**: Afrobarometer Round 10/9 merged data (weighted, per survey region, located with Natural Earth and
geoBoundaries ADM1/ADM2 polygons) · ETH Zürich GeoEPR 2021 ethnic settlement areas. The DHS public API publishes no religion
or ethnicity by region (only in registered microdata), so DHS is not used for these.

**Landforms**: Natural Earth rivers, lakes and Great Rift Valley regions · PB2002 plate boundaries (Bird 2003) for the
Nubia–Somalia rift line.

**International organisations**: World Bank WDI (37 indicators) · WHO Global Health Observatory · ACLED (via HDX) ·
INFORM Risk 2025 (EC JRC / OCHA) · UNESCO World Heritage List · Pew Research Center · USGS (earthquake catalogue, major
mineral deposits) · WRI Global Power Plant Database · Energy Institute / Ember (via OWID) · OpenAlex · OurAirports.

**Open geodata**: Natural Earth (borders, admin-1, cities, ports, rivers, lakes) · ESA WorldCover 2021 · Meta/CIESIN
High Resolution Settlement Layer · AWS Terrain Tiles.

## The agent architecture (how this lesson uses the course)

```mermaid
flowchart LR
  subgraph Scouts["Scouts (L04 tool use)"]
    A[africa-scout<br/>AU · AfCFTA · IIAG · NSOs]
    S[stats-scout<br/>WDI · WHO · energy]
    I[infra-scout<br/>power · airports · ports · mines · clinics]
    Z[hazard-scout<br/>USGS · INFORM · ACLED]
    K[knowledge-scout<br/>OpenAlex]
    F[faith-scout]
    H[heritage-scout<br/>UNESCO]
  end
  C[cartographer<br/>hex grid + 3 rasters] --> R
  Scouts --> R[reconciler<br/>one grid, one vintage]
  R --> T[translator<br/>Civ language, published rules]
  T --> V9[advisors ×9<br/>L05 RAG]
  V9 --> V[verifier<br/>L06 veto · L09 reflection]
  V --> W[(web/data/*.json)]
```

| Course lesson | Where it shows up |
|---|---|
| 04 Tool use | Agents act only through tools (`http_get` with cache/retry/back-off, raster readers); each call is logged |
| 05 Agentic RAG | Advisors read only the reconciled store; `advisors_llm.py` gives an LLM three retrieval tools and forbids uncited numbers |
| 06 Trustworthy agents | A provenance **Ledger** registers every source (publisher, licence, record count); the **Verifier** can veto a build |
| 07 Planning | `run.py` topologically sorts agents by declared `needs`/`makes` and executes the plan |
| 08 Multi-agent | Twelve single-concern agents coordinating through a shared blackboard |
| 09 Metacognition | Each agent returns a self-report (coverage, warnings); the Verifier publishes the map's **blind spots** in the app |

## Run it

```bash
cd 11-africa-civ/pipeline
pip install -r requirements.txt
python run.py --plan     # show the agent plan
python run.py            # full build (~5 min cold; downloads cached in ../.cache)

# optional: talk to the council (GitHub Models, as in the other lessons)
export GITHUB_TOKEN=...
python advisors_llm.py "Which West African civs could anchor an AfCFTA manufacturing corridor?"
```

Network hosts the pipeline needs: `api.worldbank.org`, `ghoapi.azureedge.net`, `earthquake.usgs.gov`, `mrdata.usgs.gov`,
`data.humdata.org`, `api.openalex.org`, `en.wikipedia.org`, `raw.githubusercontent.com`, and the AWS S3 buckets
`esa-worldcover`, `dataforgood-fb-data`, `elevation-tiles-prod`, `wri-dataportal-prod`.

## What the data says (first findings)

- **Census vs UN.** Ethiopia's statistics office counts 21% fewer people than UN WPP 2024, Chad 25% fewer, DR Congo 16% fewer
  and Nigeria 9% fewer. Where an "official" figure is really an old census (Mali 2009, Congo 2007), the Verifier flags it
  rather than silently mixing vintages.
- **Science per capita.** Tunisia, Libya, Seychelles, South Africa and Morocco lead on 2025 papers per million people.
- **Conflict concentrates.** The deadliest admin-1 regions in the last 12 months of ACLED data: Borno (NGA), Amhara (ETH),
  Zamfara (NGA), North Darfur (SDN), Sud-Kivu (COD).
- **Densest regions (>2,000 km²):** Luanda, Lagos, Dar es Salaam, then the Nile Delta governorates.

## What this map does not know (published in-app)

1. Gold below country level is modelled from population share: no harmonised subnational GDP exists for most of Africa.
2. Faith is national only.
3. Census recency runs from 2024 to 1984 (DR Congo) and never (Eritrea), so the grid uses one vintage (UN WPP 2024) and shows the gap.
4. HRSL population has no coverage of Sudan or Morocco and only partial coverage of Somalia and Western Sahara. There the
   spatial pattern comes from ESA WorldCover settlement classes (flagged per country).
5. The power plant database runs to about 2021, so GERD and other recent megaprojects may be missing.
6. DHS values come from each country's latest survey since 2010, so vintages differ across borders (2014 next to 2023).
   Countries without a recent DHS, MIS or AIS (most of North Africa, Somalia, Eritrea, Libya) show no subnational value.
7. Cholera counts are cases reported to WHO, which are heavily under-reported. Ebola outbreaks without a named place are
   pinned to the country's most populous area.
8. "Tribes and clans" have no uniform count. The Almanac shows EPR's politically relevant groups (clan families in Somalia)
   and Glottolog language counts instead. Diaspora means first-generation emigrants (UN DESA), not descendants.
9. Leader lists are whatever Wikidata records for each office, including acting holders. Pre-republic monarchs and
   governors-general appear only where Wikidata ties them to that office.
10. Regional religion and ethnicity are survey estimates (about 1,200–2,400 respondents per country). Each region shows
    its sample size and an approximate margin; regions under 30 respondents are flagged as indicative.
11. IMF WEO projections were not used because the IMF API refused automated clients. Growth and inflation come from the World Bank.

## Extending it

The highest-value additions, in order: DHS subnational indicators (education, wealth, faith by region), VIIRS night lights
(to replace modelled subnational GDP), AfDB African Economic Outlook projections, Afrobarometer, and a turn-based layer
(AfCFTA tariff schedules as diplomacy, Africa50/PIDA projects as buildable infrastructure).
