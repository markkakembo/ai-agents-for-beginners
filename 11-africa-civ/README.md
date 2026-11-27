# Lesson 11 — Ubuntu Atlas (Africa Civ)

A Civilization-style strategy map of Africa built from real data by **17 cooperating agents** and **38 sources**:
8 African institutions, 25 international organisations and 5 open geodata sets. Inspired by Andrej Karpathy's
*USA Civ*; built as the capstone of this course.

**Run the map:** `python -m http.server -d web 8000` → http://localhost:8000

![Terrain lens with flags, cities and dense areas](images/africa-civ-terrain.png)

## What is on the map

| | |
|---|---|
| **Grid** | 55,279 equal-area hexes of 25 km (Lambert azimuthal, centred on Africa) |
| **Civs** | 55: the AU's 54 UN-member states plus Western Sahara (SADR), each with its flag. Somaliland is part of Somalia (AU position) |
| **Regions** | 859 admin-1 units, plus 570 Afrobarometer survey regions and the DHS survey regions of 35 countries |
| **Lenses** | 52 lenses across Political · Land · People · Economy · Production · Science · Health · Epidemics · Household surveys (DHS) · Faith & ethnicity · Hazards |
| **Overlays** | Rivers, the 7 African Great Lakes, both Rift Valley branches and the Nubia–Somalia plate boundary, 9 forest blocks, 73 dense-population clusters, 220 ethnic homelands, Ebola outbreak sites, infrastructure |
| **City View** | 500 metros. Districts follow from real infrastructure within set distances: Lagos gets Campus, Harbor, Aerodrome, Industrial Zone and Commercial Hub; Lubumbashi is a *Copper metropolis* |
| **Almanac** | Per country: independence and colonial power, every head of state and government, ethnic groups and power status, languages, listed genocides, projections to 2050, diaspora and remittances |
| **Advisors** | Nine advisors (economy, science, security, culture, faith, agriculture, energy, health, diplomacy). Every sentence cites its source |
| **Explorer** | Any indicator against any other for 55 civs or 859 regions: scatter plot (auto log axes, Pearson r) and a sortable table linked to the map |
| **11 languages** | English, Français, العربية (right-to-left), Kiswahili, Português, Hausa, አማርኛ, Yorùbá, isiZulu, Soomaali, 中文. The whole interface (567 strings) is translated; place names, data from sources and advisor sentences stay in English. Translations are AI-made: strong for French, Arabic, Portuguese, Mandarin and Swahili, and in need of native-speaker review for Hausa, Amharic, Yorùbá, isiZulu and Somali. Source files: `web/i18n/src/*.txt`, built and checked by `pipeline/build_i18n.py` |
| **Plain language** | Every map has a simple name and a one-line explanation; every short form (AU, GDP, DHS, PfPR…) is defined on tap or hover, with a full glossary under **About**; a welcome card explains how to use the map |
| **Surroundings** | Oceans, seas, gulfs and straits are named, and tapping one gives a short description; Europe and the Middle East are drawn as background land |
| **Wonders** | 185, chosen by published rules (UNESCO sites, top research institutions, ≥1 GW dams, highest peaks, great lakes, mineral belts) |

## Sources (38)

**African institutions (8).** African Union Commission (members, regions, 8 RECs) · AfCFTA Secretariat (ratifications) ·
Mo Ibrahim Foundation (Ibrahim Index of African Governance) · national statistics offices (latest official population figures) ·
decolonisation records (independence, colonial power) · Afrobarometer Round 10/9 (religion and ethnicity by region) ·
DHS Program surveys run by national statistics offices (13 regional indicators) · KEMRI-Wellcome / WHO (98,745 health facilities).

**International organisations (25).** World Bank (WDI, population projections, Global Economic Prospects) · WHO (Global
Health Observatory; cholera and mpox via OWID) · UN DESA (International Migrant Stock 2024) · ESA WorldCover · Meta/CIESIN
HRSL population · Malaria Atlas Project · ACLED · INFORM (EC JRC / OCHA) · USGS (earthquakes, major mineral deposits) ·
WRI Global Power Plant Database · Energy Institute/Ember via OWID · OpenAlex · Pew Research Center · UNESCO World Heritage ·
ETH Zürich (EPR, GeoEPR) · Glottolog · Wikidata (office holders) · OurAirports · Ebola outbreak records · List of genocides.

**Open geodata (5).** Natural Earth · AWS Terrain Tiles · geoBoundaries · PB2002 plate boundaries · flag-icons.

Every source is registered in a provenance ledger (`web/data/sources.json`, the app's **?** panel) with its publisher,
licence, URL, purpose and record count.

## Agent structure

```mermaid
flowchart LR
  subgraph S["Scouts: fetch through tools (L04)"]
    A1[africa-scout] & A2[stats-scout] & A3[infra-scout] & A4[hazard-scout] & A5[knowledge-scout]
    A6[heritage-scout] & A7[faith-scout] & A8[dhs-scout] & A9[epidemic-scout]
    A10[ethnographer] & A11[historian]
  end
  C[cartographer] --> R[reconciler]
  S --> R
  R --> T[translator] --> AD[advisors] --> G[geographer] --> V{verifier}
  V -->|pass| W[(web/data)]
  V -->|hard failure| X[build vetoed]
```

| Agent | Job | Output |
|---|---|---|
| **cartographer** | Equal-area hex grid; reduces elevation, WorldCover and HRSL rasters onto it | grid |
| **africa-scout** | AU regions and RECs, AfCFTA, Ibrahim Index, official census figures (flags access dates posing as census dates) | institutions |
| **stats-scout** | World Bank WDI (40 indicators), WHO GHO, electricity mix | country stats |
| **infra-scout** | Power plants, airports, ports, railways, mineral deposits, health facilities | points |
| **hazard-scout** | Earthquakes, INFORM risk, ACLED conflict by admin-1 | hazards |
| **knowledge-scout** | Research institutions and national output (OpenAlex) | science |
| **heritage-scout** | World Heritage sites, geocoded through the Wikipedia coordinates API | wonders input |
| **faith-scout** | National religious composition (Pew 2020) | faith |
| **dhs-scout** | DHS indicators assigned to tiles by point-in-polygon on each survey's own region boundaries | dhs |
| **epidemic-scout** | Malaria parasite-rate raster, cholera, mpox, Ebola outbreaks | epidemics |
| **ethnographer** | Afrobarometer religion and ethnicity per region (placed via Natural Earth and geoBoundaries); GeoEPR homelands | peoples |
| **historian** | Flags, independence, Wikidata leaders (two-stage query), EPR, Glottolog, genocides, projections, diaspora | almanac |
| **reconciler** | Puts everything on one grid and one population vintage; admin-1 and country tables | hex, regions, countries |
| **translator** | Civilization language from published rules: terrain, yields, districts, wonders, city nicknames | civ |
| **advisors** | Nine cited briefings per civ from the reconciled store | briefings |
| **geographer** | Rivers, lakes, rifts, forest blocks, density hotspots | landmarks |
| **verifier** | Hard invariants (veto) and soft warnings; publishes the map's blind spots in the app | verdict |

The orchestrator (`run.py`) builds the plan by topologically sorting agents on their declared `needs`/`makes`, runs them
against a shared blackboard, records each agent's self-report, and exports only if the verifier passes.

| Course lesson | Where it appears |
|---|---|
| 04 Tool use | Agents act only through tools (cached, retrying `http_get`; raster readers) |
| 05 Agentic RAG | Advisors read only the reconciled store; `advisors_llm.py` gives an LLM three retrieval tools and forbids uncited numbers |
| 06 Trustworthy agents | Provenance ledger; verifier veto |
| 07 Planning | Plan derived from declared dependencies |
| 08 Multi-agent | 17 single-purpose agents on a shared blackboard |
| 09 Metacognition | Self-reports with coverage and warnings; published blind spots |

## What makes it different

1. **Africa on African terms.** The 55 AU members are the units, AU regions and RECs are the political layer, and African
   institutions (AU, AfCFTA, Mo Ibrahim, Afrobarometer, national statistics offices) are primary sources beside the multilaterals.
2. **One grid, one vintage, with disagreements exposed.** Every source lands on the same equal-area hexes. Population is
   calibrated to one year (UN WPP 2024), and each national census sits beside it as its own lens. The gaps are findings:
   Ethiopia's statistics office counts 21% fewer people than the UN, Chad 25% fewer.
3. **Subnational wherever data exists.** DHS by survey polygon, Afrobarometer by survey region, malaria at ~5 km,
   conflict by admin-1, so national averages don't hide Kano next to Ondo.
4. **Every number is traceable.** A ledger records every source, advisors cite a source per sentence, the build is
   deterministic (no model-generated figures), and the verifier refuses builds that break invariants.
5. **The limits are part of the product.** The app lists what it does not know (below), shows sample sizes on survey
   estimates, and labels contested classifications rather than hiding them.
6. **Built as a lesson.** Each part of the course's agent design maps to a concrete, runnable component.

## What the map does not know

- **Gold below country level is modelled:** national GDP split by population share. No harmonised subnational GDP exists.
- **Censuses run on different clocks:** from 2024 censuses to DR Congo's in 1984, and none in Eritrea. Old figures posing as current are flagged (Congo, Mali, Somalia).
- **Religion and ethnicity by region are survey estimates:** about 1,200–2,400 respondents per country, so regions show their n and a margin. They come from Afrobarometer because the DHS public API has no religion or ethnicity by region.
- **"Tribes and clans" have no uniform count:** the Almanac shows EPR's politically relevant groups (clan families in Somalia) and language counts instead.
- **DHS vintages differ by country:** 2010–2024. Most of North Africa has no recent DHS.
- **Some counts reflect reporting, not reality:** cholera counts are reported cases. Diaspora means first-generation emigrants.
- **Leader lists follow Wikidata's office records:** pre-republic monarchs appear only where Wikidata links them.
- **Genocides come in two labelled tiers:** the main list, and events only Wikidata classifies as genocide. Recognition varies.
- **Some datasets are dated or missing:** power plants run to about 2021, city populations are UN WUP vintage, and IMF projections are absent because the API refused automated clients.

## Run the pipeline

```bash
cd 11-africa-civ/pipeline
pip install -r requirements.txt pyreadstat
python run.py --plan     # print the agent plan
python run.py            # full build; downloads are cached in ../.cache
GITHUB_TOKEN=... python advisors_llm.py "Which West African civs could anchor an AfCFTA manufacturing corridor?"
```

Network hosts needed: World Bank, WHO GHO, USGS, HDX, OpenAlex, Wikipedia and Wikidata, DHS API, Malaria Atlas
Project, UN DESA, ETH Zürich, Afrobarometer, GitHub raw and media, and the AWS S3 buckets for WorldCover, HRSL,
Terrain Tiles and WRI.

## Next

DHS microdata (with approved access) for religion and ethnicity by DHS region · VIIRS night lights to replace modelled
subnational GDP · AfDB African Economic Outlook projections · a turn-based layer using AfCFTA tariff schedules and planned
infrastructure projects.
