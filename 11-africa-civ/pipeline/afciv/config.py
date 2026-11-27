"""Static configuration: the 55 'civs' (54 AU/UN member states + Western Sahara),
African Union regions, Regional Economic Communities, grid parameters and the
indicator catalogue. Institutional groupings are curated from AU documents
(au.int) and REC treaties; everything numeric is fetched by the Scouts."""

# ISO3 -> (display name, AU region)
COUNTRIES = {
    # North
    "DZA": ("Algeria", "North"), "EGY": ("Egypt", "North"), "LBY": ("Libya", "North"),
    "MRT": ("Mauritania", "North"), "MAR": ("Morocco", "North"), "TUN": ("Tunisia", "North"),
    "ESH": ("Western Sahara (SADR)", "North"),
    # West
    "BEN": ("Benin", "West"), "BFA": ("Burkina Faso", "West"), "CPV": ("Cabo Verde", "West"),
    "CIV": ("Côte d'Ivoire", "West"), "GMB": ("Gambia", "West"), "GHA": ("Ghana", "West"),
    "GIN": ("Guinea", "West"), "GNB": ("Guinea-Bissau", "West"), "LBR": ("Liberia", "West"),
    "MLI": ("Mali", "West"), "NER": ("Niger", "West"), "NGA": ("Nigeria", "West"),
    "SEN": ("Senegal", "West"), "SLE": ("Sierra Leone", "West"), "TGO": ("Togo", "West"),
    # Central
    "BDI": ("Burundi", "Central"), "CMR": ("Cameroon", "Central"), "CAF": ("Central African Rep.", "Central"),
    "TCD": ("Chad", "Central"), "COG": ("Congo", "Central"), "COD": ("DR Congo", "Central"),
    "GNQ": ("Equatorial Guinea", "Central"), "GAB": ("Gabon", "Central"), "STP": ("São Tomé & Príncipe", "Central"),
    # East
    "COM": ("Comoros", "East"), "DJI": ("Djibouti", "East"), "ERI": ("Eritrea", "East"),
    "ETH": ("Ethiopia", "East"), "KEN": ("Kenya", "East"), "MDG": ("Madagascar", "East"),
    "MUS": ("Mauritius", "East"), "RWA": ("Rwanda", "East"), "SYC": ("Seychelles", "East"),
    "SOM": ("Somalia", "East"), "SSD": ("South Sudan", "East"), "SDN": ("Sudan", "East"),
    "TZA": ("Tanzania", "East"), "UGA": ("Uganda", "East"),
    # Southern
    "AGO": ("Angola", "Southern"), "BWA": ("Botswana", "Southern"), "SWZ": ("Eswatini", "Southern"),
    "LSO": ("Lesotho", "Southern"), "MWI": ("Malawi", "Southern"), "MOZ": ("Mozambique", "Southern"),
    "NAM": ("Namibia", "Southern"), "ZAF": ("South Africa", "Southern"), "ZMB": ("Zambia", "Southern"),
    "ZWE": ("Zimbabwe", "Southern"),
}
ISO = sorted(COUNTRIES)

# Natural Earth ADM0_A3 -> ISO3 (NE uses a few non-ISO codes)
NE_TO_ISO = {"SDS": "SSD", "SAH": "ESH", "SOL": "SOM"}   # Somaliland folded into Somalia (AU position)

# The 8 Regional Economic Communities recognised by the AU, plus the AES confederation.
RECS = {
    "ECOWAS": ["BEN", "CPV", "CIV", "GMB", "GHA", "GIN", "GNB", "LBR", "NGA", "SEN", "SLE", "TGO"],
    "SADC": ["AGO", "BWA", "COM", "COD", "SWZ", "LSO", "MDG", "MWI", "MUS", "MOZ", "NAM", "SYC", "ZAF", "TZA", "ZMB", "ZWE"],
    "EAC": ["BDI", "COD", "KEN", "RWA", "SOM", "SSD", "TZA", "UGA"],
    "COMESA": ["BDI", "COM", "COD", "DJI", "EGY", "ERI", "SWZ", "ETH", "KEN", "LBY", "MDG", "MWI", "MUS", "RWA", "SYC", "SOM", "SDN", "TUN", "UGA", "ZMB", "ZWE"],
    "ECCAS": ["AGO", "BDI", "CMR", "CAF", "TCD", "COG", "COD", "GNQ", "GAB", "RWA", "STP"],
    "IGAD": ["DJI", "ERI", "ETH", "KEN", "SOM", "SSD", "SDN", "UGA"],
    "AMU": ["DZA", "LBY", "MRT", "MAR", "TUN"],
    "CEN-SAD": ["BEN", "BFA", "CAF", "TCD", "COM", "CIV", "DJI", "EGY", "ERI", "GMB", "GHA", "GIN", "GNB", "KEN",
                "LBR", "LBY", "MLI", "MRT", "MAR", "NER", "NGA", "STP", "SEN", "SLE", "SOM", "SDN", "TGO", "TUN"],
    "AES": ["BFA", "MLI", "NER"],   # Alliance of Sahel States; left ECOWAS Jan 2025 (not an AU-recognised REC)
}
REC_NOTES = {
    "ECOWAS": "Burkina Faso, Mali and Niger withdrew in January 2025 (formed the AES).",
    "CEN-SAD": "Membership lists differ between sources; treat as approximate.",
    "AES": "Confederation of Sahel States (2024); not one of the 8 AU-recognised RECs.",
}

# Name aliases used to match country names in external tables -> ISO3
ALIASES = {
    "ivory coast": "CIV", "cote d'ivoire": "CIV", "côte d'ivoire": "CIV", "cote divoire": "CIV",
    "democratic republic of the congo": "COD", "dr congo": "COD", "congo, dem. rep.": "COD", "dem. rep. congo": "COD",
    "congo (kinshasa)": "COD", "drc": "COD", "democratic republic of congo": "COD", "congo, democratic republic of the": "COD",
    "republic of the congo": "COG", "congo": "COG", "congo, rep.": "COG", "congo (brazzaville)": "COG", "republic of congo": "COG",
    "congo-brazzaville": "COG",
    "cape verde": "CPV", "cabo verde": "CPV", "egypt, arab rep.": "EGY", "gambia, the": "GMB", "the gambia": "GMB",
    "swaziland": "SWZ", "eswatini": "SWZ", "sao tome and principe": "STP", "são tomé and príncipe": "STP",
    "sao tome & principe": "STP", "são tomé & príncipe": "STP",
    "tanzania": "TZA", "united republic of tanzania": "TZA", "central african republic": "CAF", "car": "CAF",
    "western sahara": "ESH", "sahrawi arab democratic republic": "ESH", "sahrawi republic": "ESH",
    "south sudan": "SSD", "libya": "LBY", "guinea-bissau": "GNB", "guinea bissau": "GNB",
    "equatorial guinea": "GNQ", "somalia": "SOM", "mauritius": "MUS",
}

# ---------------------------------------------------------------- hex grid
GRID_SPACING_KM = 25.0          # centre-to-centre distance, same scale as the US original
PROJ = "+proj=laea +lat_0=5 +lon_0=20 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"   # equal-area for Africa
BBOX = (-26.0, -35.5, 64.0, 38.0)   # lon/lat incl. Cabo Verde, Seychelles, Mauritius

# ESA WorldCover 2021 classes
WORLDCOVER = {10: "tree", 20: "shrub", 30: "grass", 40: "crop", 50: "built", 60: "bare",
              70: "snow", 80: "water", 90: "wetland", 95: "mangrove", 100: "moss"}

# ---------------------------------------------------------------- indicators
# World Bank WDI: code -> (key, label, unit)
WDI = {
    "SP.POP.TOTL": ("pop_wb", "Population (WB)", "people"),
    "NY.GDP.MKTP.CD": ("gdp_usd", "GDP (current US$)", "US$"),
    "NY.GDP.PCAP.PP.CD": ("gdp_pc_ppp", "GDP per capita, PPP", "int$"),
    "NY.GDP.PCAP.CD": ("gdp_pc", "GDP per capita", "US$"),
    "SP.URB.TOTL.IN.ZS": ("urban_pct", "Urban population", "%"),
    "EG.ELC.ACCS.ZS": ("elec_access", "Access to electricity", "%"),
    "IT.NET.USER.ZS": ("internet", "Internet users", "%"),
    "IT.CEL.SETS.P2": ("mobile_subs", "Mobile subscriptions /100", "per 100"),
    "SE.TER.ENRR": ("tertiary_enrol", "Tertiary enrolment (gross)", "%"),
    "SE.ADT.LITR.ZS": ("literacy", "Adult literacy", "%"),
    "SP.DYN.LE00.IN": ("life_exp", "Life expectancy", "years"),
    "SP.DYN.TFRT.IN": ("fertility", "Fertility rate", "births/woman"),
    "SP.POP.0014.TO.ZS": ("pop_0_14", "Population aged 0-14", "%"),
    "NV.AGR.TOTL.ZS": ("agri_gdp", "Agriculture, % GDP", "%"),
    "NV.IND.MANF.ZS": ("manuf_gdp", "Manufacturing, % GDP", "%"),
    "NV.IND.TOTL.ZS": ("industry_gdp", "Industry, % GDP", "%"),
    "SL.AGR.EMPL.ZS": ("emp_agri", "Employment in agriculture", "%"),
    "SL.IND.EMPL.ZS": ("emp_ind", "Employment in industry", "%"),
    "SL.SRV.EMPL.ZS": ("emp_srv", "Employment in services", "%"),
    "NY.GDP.TOTL.RT.ZS": ("resource_rents", "Natural resource rents, % GDP", "%"),
    "BX.TRF.PWKR.DT.GD.ZS": ("remit_gdp", "Remittances, % GDP", "%"),
    "BX.KLT.DINV.WD.GD.ZS": ("fdi_gdp", "FDI net inflows, % GDP", "%"),
    "MS.MIL.XPND.GD.ZS": ("mil_gdp", "Military expenditure, % GDP", "%"),
    "MS.MIL.TOTL.P1": ("armed_forces", "Armed forces personnel", "people"),
    "GB.XPD.RSDV.GD.ZS": ("rnd_gdp", "R&D expenditure, % GDP", "%"),
    "SI.POV.DDAY": ("poverty", "Poverty headcount ($2.15/day)", "%"),
    "SI.POV.GINI": ("gini", "Gini index", "index"),
    "AG.LND.FRST.ZS": ("forest_pct", "Forest area", "% land"),
    "AG.LND.ARBL.ZS": ("arable_pct", "Arable land", "% land"),
    "EG.FEC.RNEW.ZS": ("renew_share", "Renewable energy share", "% final energy"),
    "SH.H2O.BASW.ZS": ("water_basic", "Basic drinking water", "%"),
    "ST.INT.ARVL": ("tourists", "International tourist arrivals", "arrivals"),
    "SE.PRM.CMPT.ZS": ("primary_completion", "Primary completion rate", "%"),
    "SL.UEM.TOTL.ZS": ("unemployment", "Unemployment (ILO modelled)", "%"),
    "NY.GDP.MKTP.KD.ZG": ("growth", "Real GDP growth", "%"),
    "FP.CPI.TOTL.ZG": ("inflation", "Inflation (CPI)", "%"),
    "GC.DOD.TOTL.GD.ZS": ("debt_gdp", "Central government debt, % GDP", "%"),
    "SH.DYN.AIDS.ZS": ("hiv_prev", "HIV prevalence, adults 15-49", "%"),
    "SH.TBS.INCD": ("tb_inc", "Tuberculosis incidence /100k", "per 100k"),
    "BX.TRF.PWKR.CD.DT": ("remit_usd", "Personal remittances received", "US$"),
}

# IMF World Economic Outlook (DataMapper): code -> (key, label, unit)
IMF = {
    "NGDP_RPCH": ("growth", "Real GDP growth", "%"),
    "PCPIPCH": ("inflation", "Inflation", "%"),
    "GGXWDG_NGDP": ("debt_gdp", "Government debt, % GDP", "%"),
    "NGDPDPC": ("gdp_pc_imf", "GDP per capita (IMF)", "US$"),
}

# WHO Global Health Observatory: code -> (key, label, unit)
WHO = {
    "UHC_INDEX_REPORTED": ("uhc_index", "UHC service coverage index", "index"),
    "HWF_0001": ("doctors_10k", "Medical doctors per 10,000", "per 10k"),
    "MALARIA_EST_INCIDENCE": ("malaria_inc", "Malaria incidence /1000 at risk", "per 1000"),
    "MDG_0000000001": ("u5_mort", "Under-five mortality /1000", "per 1000"),
}
