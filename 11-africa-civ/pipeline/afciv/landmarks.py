"""Geographer agent: physical landmarks and highlight overlays, projected to the
map's km plane and simplified for the browser.

  rivers    - Natural Earth river centrelines (scalerank <= 7) with names
  lakes     - Natural Earth lakes; the seven African Great Lakes flagged
  rifts     - Natural Earth 'Great Rift Valley' regions (both branches) +
              the Nubia-Somalia plate boundary (Bird 2003, PB2002)
  forests   - connected blocks of forest hexes (tree cover >= 50 %), >= 120 hexes
  hotspots  - connected clusters of hexes >= 300 people/km2, ranked by population
"""
from __future__ import annotations

import json
from collections import Counter, deque

import numpy as np
from shapely.geometry import shape
from shapely.ops import transform as sh_transform

from .agent import Agent, LEDGER, RAW, SourceRecord, http_get
from .cartographer import D, FWD
from .config import BBOX, COUNTRIES

WATER_ABOUT = {
    "Atlantic Ocean": "The world's second-largest ocean. It washes Africa's whole west coast, from Morocco to the Cape of Good Hope.",
    "Indian Ocean": "The world's third-largest ocean. It washes East Africa from Somalia to South Africa; monsoon winds carried trade between Swahili ports, Arabia and India for centuries.",
    "Southern Ocean": "The ocean that circles Antarctica, south of 60°S.",
    "South Atlantic Ocean": "The southern half of the Atlantic, between Africa and South America.",
    "North Atlantic Ocean": "The northern half of the Atlantic, between Africa and Europe on one side and the Americas on the other.",
    "Mediterranean Sea": "The sea between Africa and Europe. It meets the Atlantic at the Strait of Gibraltar and the Red Sea through Egypt's Suez Canal.",
    "Red Sea": "A narrow sea between Africa and Arabia, opened by the same rifting that formed the Great Rift Valley. Ships between Europe and Asia pass through it.",
    "Gulf of Aden": "The arm of the sea between Somalia and Yemen that joins the Red Sea to the Arabian Sea; one of the world's busiest shipping lanes.",
    "Gulf of Guinea": "The great bend of West Africa's coast, from Liberia to Gabon. It holds large offshore oil and gas fields.",
    "Mozambique Channel": "The stretch of the Indian Ocean between Mozambique and Madagascar.",
    "Arabian Sea": "The north-western part of the Indian Ocean, between Arabia and India.",
    "Persian Gulf": "A shallow sea between Iran and the Arabian Peninsula, rich in oil.",
    "Gulf of Oman": "The channel that links the Arabian Sea to the Persian Gulf.",
    "Black Sea": "An inland sea between south-eastern Europe and Turkey.",
    "Caspian Sea": "The world's largest lake by area, between Europe and Asia.",
    "Strait of Gibraltar": "A narrow channel, about 14 km at its tightest, between Morocco and Spain. It is the only natural link between the Mediterranean and the Atlantic.",
    "Bab-el-Mandeb": "The strait, about 30 km wide, between Djibouti/Eritrea and Yemen that joins the Red Sea to the Gulf of Aden.",
    "Gulf of Suez": "The northern finger of the Red Sea that leads to the Suez Canal.",
    "Gulf of Aqaba": "The north-eastern finger of the Red Sea, between Egypt's Sinai and Saudi Arabia.",
    "Gulf of Sidra": "A wide bay on Libya's Mediterranean coast.",
    "Gulf of Gabès": "A shallow bay on Tunisia's Mediterranean coast.",
    "Bight of Benin": "The part of the Gulf of Guinea off Togo, Benin and western Nigeria.",
    "Bight of Biafra": "The part of the Gulf of Guinea off eastern Nigeria, Cameroon and Equatorial Guinea; also called the Bight of Bonny.",
    "Alboran Sea": "The westernmost part of the Mediterranean, between Morocco and Spain.",
    "Ionian Sea": "The part of the Mediterranean between Italy, Greece and Libya.",
    "Tyrrhenian Sea": "The part of the Mediterranean west of Italy.",
    "Adriatic Sea": "The arm of the Mediterranean between Italy and the Balkans.",
    "Aegean Sea": "The arm of the Mediterranean between Greece and Turkey.",
    "Balearic Sea": "The part of the Mediterranean around Spain's Balearic Islands.",
    "Laccadive Sea": "The part of the Indian Ocean off south-west India and the Maldives.",
}
WATER_ANCHOR = {"Atlantic Ocean": (-16.0, 2.0), "South Atlantic Ocean": (-8.0, -22.0), "North Atlantic Ocean": (-24.0, 26.0),
                "Indian Ocean": (62.0, -12.0), "Mediterranean Sea": (18.0, 34.3)}
WATER_EXTRA = {
    "Bab-el-Mandeb": (43.35, 12.6, "The strait, about 30 km wide, between Djibouti and Eritrea on the African side and Yemen on the Arabian side; it joins the Red Sea to the Gulf of Aden."),
    "Suez Canal": (32.35, 30.6, "A 193 km man-made waterway through Egypt, opened in 1869, joining the Mediterranean to the Red Sea."),
}
CONTINENT_LABELS = {"EUROPE": (14.0, 44.5), "ARABIAN PENINSULA": (45.5, 22.0), "MIDDLE EAST": (42.0, 33.5)}
GREAT_LAKES = {"Lake Victoria", "Lake Tanganyika", "Lake Malawi", "Lake Turkana", "Lake Albert", "Lake Edward", "Lake Kivu"}
HEX_KM2 = (3 ** 0.5 / 2) * (D / 1000) ** 2


def proj_km(geom, tol=2.0):
    g = sh_transform(lambda x, y, z=None: tuple(np.asarray(v) / 1000 for v in FWD.transform(x, y)), geom)
    return g.simplify(tol, preserve_topology=False)


def flat(coords):
    return [round(v, 1) for xy in coords for v in xy]


def in_africa(geom):
    b = geom.bounds
    return not (b[2] < BBOX[0] or b[0] > BBOX[2] or b[3] < BBOX[1] or b[1] > BBOX[3] or (b[1] > 34 and b[0] > 30))


class Geographer(Agent):
    name = "geographer"
    role = "Rivers, Great Lakes, rift valleys, forest blocks and density hotspots as map overlays."
    needs = ("hex", "civ", "cities")
    makes = ("landmarks",)

    def run(self):
        L = dict(rivers=self.rivers(), lakes=self.lakes(), rifts=self.rifts(), forests=self.forests(), hotspots=self.hotspots(),
                 water=self.water(), neighbours=self.neighbours())
        self.bb["landmarks"] = L
        self.report.coverage = {k: len(v) for k, v in L.items()}
        return self.report

    # --------------------------------------------------------------- water
    def rivers(self):
        out = []
        for f in json.load(open(RAW / "ne_10m_rivers_lake_centerlines.geojson"))["features"]:
            p = f["properties"]
            g = shape(f["geometry"])
            if (p.get("scalerank") or 10) > 7 or not in_africa(g):
                continue
            g = proj_km(g, 3)
            parts = list(g.geoms) if g.geom_type == "MultiLineString" else [g]
            for ln in parts:
                if ln.is_empty or ln.length < 15:
                    continue
                out.append(dict(name=p.get("name") or "", rank=p.get("scalerank"), lake=p.get("featurecla", "").startswith("Lake"),
                                c=flat(ln.coords)))
        self.log(f"river polylines: {len(out)}")
        return out

    def lakes(self):
        out = []
        for f in json.load(open(RAW / "ne_10m_lakes.geojson"))["features"]:
            p = f["properties"]
            g = shape(f["geometry"])
            if not in_africa(g):
                continue
            gp = proj_km(g, 1.5)
            if gp.area < 150:
                continue
            name = p.get("name") or ""
            polys = list(gp.geoms) if gp.geom_type == "MultiPolygon" else [gp]
            c = gp.representative_point()
            out.append(dict(name=name, great=name in GREAT_LAKES, area_km2=round(gp.area), x=round(c.x), y=round(c.y),
                            rings=[flat(pl.exterior.coords) for pl in polys if pl.area > 20]))
        self.log(f"lakes: {len(out)} (Great Lakes: {sum(l['great'] for l in out)})")
        return out

    # --------------------------------------------------------------- seas & oceans
    def water(self):
        """Ocean and sea names (Natural Earth marine areas) with a one-line plain description."""
        out = []
        seen = set()
        for f in json.load(open(RAW / "ne_10m_geography_marine_polys.geojson"))["features"]:
            p = f["properties"]
            rank = p.get("scalerank")
            rank = 9 if rank is None else rank
            cls = (p.get("featurecla") or "").lower()
            name = p.get("name") or ""
            name = name.title() if name.isupper() else name
            if not name or name in seen or rank > (6 if cls in ("strait", "channel") else 4):
                continue
            g = shape(f["geometry"])
            clip = g.intersection(shape({"type": "Polygon", "coordinates": [[[-35, -45], [75, -45], [75, 46], [-35, 46], [-35, -45]]]}))
            if clip.is_empty:
                continue
            pt = clip.representative_point() if name not in WATER_ANCHOR else None
            lon, lat = WATER_ANCHOR.get(name, (pt.x if pt else 0, pt.y if pt else 0))
            x, y = (v / 1000 for v in FWD.transform(lon, lat))
            seen.add(name)
            out.append(dict(name=name, kind=cls, rank=rank, x=round(float(x)), y=round(float(y)),
                            about=WATER_ABOUT.get(name, f"A {cls or 'sea'} near Africa's coast.")))
        for name, (lon, lat, about) in WATER_EXTRA.items():
            x, y = (v / 1000 for v in FWD.transform(lon, lat))
            out.append(dict(name=name, kind="canal" if "Canal" in name else "strait", rank=3, x=round(float(x)), y=round(float(y)), about=about))
        self.log(f"water labels: {len(out)}")
        return out

    def neighbours(self):
        """Land of the surrounding continents, drawn as quiet background."""
        out = []
        box = shape({"type": "Polygon", "coordinates": [[[-40, -48], [80, -48], [80, 52], [-40, 52], [-40, -48]]]})
        for f in json.load(open(RAW / "ne_50m_admin_0_countries.geojson"))["features"]:
            p = f["properties"]
            if p.get("CONTINENT") == "Africa" or p.get("REGION_UN") == "Africa" or p.get("ADM0_A3") in ("ATF", "HMD", "IOA", "SHN"):
                continue
            g = shape(f["geometry"]).intersection(box)
            if g.is_empty:
                continue
            gp = proj_km(g, 6)
            polys = [pl for pl in (gp.geoms if hasattr(gp, "geoms") else [gp]) if pl.geom_type == "Polygon" and pl.area > 400]
            if not polys:
                continue
            lx, ly = p.get("LABEL_X"), p.get("LABEL_Y")
            x, y = (v / 1000 for v in FWD.transform(lx, ly)) if lx is not None else (polys[0].centroid.x, polys[0].centroid.y)
            out.append(dict(name=p.get("NAME"), continent=p.get("CONTINENT"), x=round(float(x)), y=round(float(y)),
                            area=round(sum(pl.area for pl in polys)), rings=[flat(pl.exterior.coords) for pl in polys]))
        cont = []
        for name, (lon, lat) in CONTINENT_LABELS.items():
            x, y = (v / 1000 for v in FWD.transform(lon, lat))
            cont.append(dict(name=name, x=round(float(x)), y=round(float(y))))
        self.log(f"neighbouring countries drawn: {len(out)}")
        return dict(countries=out, continents=cont)

    # --------------------------------------------------------------- rifts
    def rifts(self):
        LEDGER.register(SourceRecord("pb2002", "PB2002 plate boundary model (Bird 2003)", "Peter Bird, UCLA (via fraxen/tectonicplates)",
                                     "open-geo", "https://github.com/fraxen/tectonicplates",
                                     "East African Rift: the Nubia-Somalia plate boundary", "ODC-By"))
        out = []
        for f in json.load(open(RAW / "ne_10m_geography_regions_polys.geojson"))["features"]:
            p = f["properties"]
            if p.get("REGION") == "Africa" and "RIFT" in (p.get("NAME") or "").upper():
                g = shape(f["geometry"])
                lon = g.centroid.x
                branch = "Western (Albertine) Rift" if lon < 32 else "Eastern (Gregory) Rift & Ethiopian Rift"
                gp = proj_km(g, 3)
                polys = list(gp.geoms) if gp.geom_type == "MultiPolygon" else [gp]
                c = gp.representative_point()
                out.append(dict(kind="valley", name=branch, x=round(c.x), y=round(c.y),
                                rings=[flat(pl.exterior.coords) for pl in polys]))
        pb = json.loads(http_get("https://raw.githubusercontent.com/fraxen/tectonicplates/master/GeoJSON/PB2002_boundaries.json"))
        for f in pb["features"]:
            nm = f["properties"].get("Name", "")
            if nm in ("AF-SO", "SO-AF"):
                g = shape(f["geometry"])
                if not in_africa(g):
                    continue
                gp = proj_km(g, 2)
                parts = list(gp.geoms) if gp.geom_type == "MultiLineString" else [gp]
                for ln in parts:
                    out.append(dict(kind="boundary", name="Nubia–Somalia plate boundary", c=flat(ln.coords)))
        LEDGER.count("pb2002", sum(1 for o in out if o["kind"] == "boundary"))
        self.log(f"rift features: {len(out)}")
        return out

    # --------------------------------------------------------------- components
    def _components(self, mask):
        g = self.bb["grid"]
        key = {(int(q), int(r)): i for i, (q, r) in enumerate(zip(g["q"], g["r"]))}
        seen = np.zeros(len(mask), bool)
        comps = []
        for s in np.where(mask)[0]:
            if seen[s]:
                continue
            comp, dq = [], deque([s])
            seen[s] = True
            while dq:
                i = dq.popleft()
                comp.append(i)
                q, r = int(g["q"][i]), int(g["r"][i])
                for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1)):
                    j = key.get((q + a, r + b))
                    if j is not None and mask[j] and not seen[j]:
                        seen[j] = True
                        dq.append(j)
            comps.append(np.array(comp))
        return comps

    def _anchor(self, comp):
        g = self.bb["grid"]
        x = (g["q"][comp] + g["r"][comp] / 2) * D / 1000
        y = g["r"][comp] * (3 ** 0.5 / 2) * D / 1000
        k = comp[np.argmin((x - x.mean()) ** 2 + (y - y.mean()) ** 2)]
        return int(k), float((g["q"][k] + g["r"][k] / 2) * D / 1000), float(g["r"][k] * (3 ** 0.5 / 2) * D / 1000)

    def forests(self):
        g, H = self.bb["grid"], self.bb["hex"]
        tree = H["LC"]["tree"]
        comps = [c for c in self._components(tree >= 0.5) if len(c) >= 120]
        congo = [shape(f["geometry"]) for f in json.load(open(RAW / "ne_10m_geography_regions_polys.geojson"))["features"]
                 if f["properties"].get("NAME") == "CONGO BASIN"]
        out = []
        import shapely as _sh
        for comp in sorted(comps, key=len, reverse=True):
            k, x, y = self._anchor(comp)
            isos = Counter(g["iso"][comp]).most_common(3)
            in_congo = congo and _sh.contains_xy(congo[0], g["lon"][comp].astype(float), g["lat"][comp].astype(float)).mean() > 0.3
            tropical = np.abs(g["lat"][comp]).mean() < 12
            if in_congo:
                name = "Congo Basin rainforest"
            else:
                where = "–".join(COUNTRIES[i][0] for i, n in isos if n >= 0.15 * len(comp))
                name = f"{where} {'rainforest' if tropical and tree[comp].mean() > 0.7 else 'forest'}"
            out.append(dict(name=name, hexes=int(len(comp)), area_km2=int(len(comp) * HEX_KM2),
                            tree_pct=round(float(tree[comp].mean() * 100)), countries=[i for i, _ in isos],
                            x=round(x), y=round(y), h=k, ids=comp.tolist()))
        self.log(f"forest blocks: {len(out)}; largest {out[0]['name']} {out[0]['area_km2']:,} km²" if out else "no forest blocks")
        return out

    def hotspots(self):
        g, H = self.bb["grid"], self.bb["hex"]
        dens = H["pop"] / HEX_KM2
        comps = self._components(dens >= 300)
        cities = self.bb["cities"]
        by_hex = {}
        for c in cities:
            by_hex.setdefault(c["h"], c)
        out = []
        for comp in comps:
            pop = float(H["pop"][comp].sum())
            if pop < 1.5e6:
                continue
            cs = sorted([by_hex[i] for i in comp if i in by_hex], key=lambda c: -c["pop"])
            k, x, y = self._anchor(comp)
            if cs:
                name = cs[0]["name"] + (f"–{cs[1]['name']}" if len(cs) > 1 and cs[1]["pop"] > 0.25 * cs[0]["pop"] else "")
            else:
                name = f"{g['adm_names'][g['adm'][k]]} cluster"
            out.append(dict(name=name, pop=round(pop), hexes=int(len(comp)), area_km2=int(len(comp) * HEX_KM2),
                            density=round(pop / (len(comp) * HEX_KM2)), iso=str(Counter(g["iso"][comp]).most_common(1)[0][0]),
                            x=round(x), y=round(y), h=k, ids=comp.tolist()))
        out.sort(key=lambda o: -o["pop"])
        self.log(f"density hotspots (>=300/km², >=1.5 m people): {len(out)}; top: "
                 + ", ".join(f"{o['name']} {o['pop']/1e6:.0f}m" for o in out[:5]))
        return out
