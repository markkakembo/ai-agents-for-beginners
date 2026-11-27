"""Cartographer agent: builds the 25 km equal-area hex grid and reduces three
global rasters onto it.

  * AWS Terrain Tiles (terrarium; SRTM/GMTED/ETOPO blend)   -> elevation, relief
  * ESA WorldCover 2021 v200 (10 m, read at ~1 km overview) -> land-cover mix
  * Meta/CIESIN High Resolution Settlement Layer (HRSL)      -> population pattern
"""
from __future__ import annotations

import io
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from pyproj import Transformer
import shapely
from shapely.geometry import shape

from .agent import Agent, LEDGER, SourceRecord, RAW, WORK, http_get
from .config import BBOX, COUNTRIES, GRID_SPACING_KM, NE_TO_ISO, PROJ, WORLDCOVER

os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif,.vrt")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "4")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "2")

FWD = Transformer.from_crs("EPSG:4326", PROJ, always_xy=True)
INV = Transformer.from_crs(PROJ, "EPSG:4326", always_xy=True)
D = GRID_SPACING_KM * 1000.0
SQ3 = math.sqrt(3.0)


# ----------------------------------------------------------------- hex maths
def axial_round(qf, rf):
    """Cube rounding for pointy-top axial coordinates (vectorised)."""
    xf, zf = qf, rf
    yf = -xf - zf
    rx, ry, rz = np.round(xf), np.round(yf), np.round(zf)
    dx, dy, dz = np.abs(rx - xf), np.abs(ry - yf), np.abs(rz - zf)
    fix_x = (dx > dy) & (dx > dz)
    fix_z = ~fix_x & ~(dy > dz)
    rx = np.where(fix_x, -ry - rz, rx)
    rz = np.where(fix_z, -rx - ry, rz)
    return rx.astype(np.int32), rz.astype(np.int32)


def xy_to_qr(x, y):
    r = y / (D * SQ3 / 2)
    q = x / D - r / 2
    return axial_round(q, r)


def qr_to_xy(q, r):
    return D * (q + r / 2.0), D * (SQ3 / 2) * r


class HexIndex:
    """Dense (q, r) -> hex id lookup so millions of raster pixels can be
    binned with pure numpy."""

    def __init__(self, q, r):
        self.q0, self.r0 = int(q.min()) - 2, int(r.min()) - 2
        self.W, self.H = int(q.max()) - self.q0 + 3, int(r.max()) - self.r0 + 3
        self.lut = np.full((self.W, self.H), -1, np.int32)
        self.lut[q - self.q0, r - self.r0] = np.arange(len(q), dtype=np.int32)

    def lookup_qr(self, q, r):
        qi, ri = q - self.q0, r - self.r0
        ok = (qi >= 0) & (qi < self.W) & (ri >= 0) & (ri < self.H)
        out = np.full(q.shape, -1, np.int32)
        out[ok] = self.lut[qi[ok], ri[ok]]
        return out

    def lookup_lonlat(self, lon, lat):
        x, y = FWD.transform(lon, lat)
        q, r = xy_to_qr(np.asarray(x), np.asarray(y))
        return self.lookup_qr(q, r)


def load_geojson(name):
    return json.load(open(RAW / f"{name}.geojson"))


# ----------------------------------------------------------------- agent
class Cartographer(Agent):
    name = "cartographer"
    role = "Build the hex grid; reduce elevation, land cover and population rasters onto it."
    needs = ()
    makes = ("grid",)

    def run(self):
        grid = self.build_grid()
        self.bb["grid"] = grid
        idx = HexIndex(grid["q"], grid["r"])
        self.bb["hexindex"] = idx
        n = len(grid["q"])
        for step, fn in (("elev", self.elevation), ("lc", self.landcover), ("pop", self.population)):
            path = WORK / f"raster_{step}.npz"
            if path.exists():
                self.log(f"{step}: cached")
                data = dict(np.load(path))
            else:
                data = fn(idx, n)
                np.savez_compressed(path, **data)
            grid.update(data)
        self.rivers_lakes(grid, idx)
        self.register_sources(grid)
        self.report.coverage = {"hexes": n, "countries": len(set(grid["iso"]))}
        return self.report

    def register_sources(self, g):
        """Register raster/vector provenance every run (also when the grid comes from cache).
        Record counts are the number of hexes each source covers."""
        hexes = "records = hexes covered"
        for rec, n in (
            (SourceRecord("ne", "Natural Earth 1:10m vectors (admin-0/1, places, ports, rivers, lakes, regions, railways)",
                          "Natural Earth", "open-geo", "https://www.naturalearthdata.com/",
                          "Borders, admin-1 regions, cities, ports, rivers, lakes, deserts, peaks", "Public domain"),
             len(g["adm_names"])),
            (SourceRecord("terrain", "Terrain Tiles (terrarium, zoom 6)", "Mapzen / AWS Open Data (SRTM, GMTED2010, ETOPO1)",
                          "open-geo", "https://registry.opendata.aws/terrain-tiles/", "Elevation and relief -> hills, mountains",
                          "Mixed open licences", notes=hexes), int(np.isfinite(g["elev"]).sum())),
            (SourceRecord("worldcover", "ESA WorldCover 10 m 2021 v200", "European Space Agency", "international",
                          "https://esa-worldcover.org/", "Land cover -> terrain, cropland, forest", "CC BY 4.0", notes=hexes),
             int((g["lc"].sum(1) > 0).sum())),
            (SourceRecord("hrsl", "High Resolution Settlement Layer (population)", "Meta Data for Good / CIESIN Columbia University",
                          "international", "https://dataforgood.facebook.com/dfg/tools/high-resolution-population-density-maps",
                          "Where people live inside each country (totals calibrated to UN WPP 2024)", "CC BY 4.0", notes=hexes),
             int((g["pop_raw"] > 0).sum())),
        ):
            LEDGER.register(rec)
            LEDGER.count(rec.id, n)

    # ---------------------------------------------------------- grid
    def build_grid(self):
        cache = WORK / "grid.npz"
        countries = load_geojson("ne_10m_admin_0_countries")
        geoms, isos = [], []
        for f in countries["features"]:
            a3 = f["properties"]["ADM0_A3"]
            iso = NE_TO_ISO.get(a3, a3)
            if iso in COUNTRIES:
                geoms.append(shape(f["geometry"]))
                isos.append(iso)
        if cache.exists():
            g = dict(np.load(cache, allow_pickle=True))
            self.log(f"grid cached: {len(g['q'])} hexes")
            return g

        lon0, lat0, lon1, lat1 = BBOX
        xs, ys = FWD.transform([lon0, lon1, lon0, lon1, 20, 20], [lat0, lat0, lat1, lat1, lat0, lat1])
        xmin, xmax, ymin, ymax = min(xs) - 1e5, max(xs) + 1e5, min(ys) - 1e5, max(ys) + 1e5
        rmin, rmax = int(ymin / (D * SQ3 / 2)) - 1, int(ymax / (D * SQ3 / 2)) + 1
        Q, R = [], []
        for r in range(rmin, rmax + 1):
            qmin = int(xmin / D - r / 2) - 1
            qmax = int(xmax / D - r / 2) + 1
            q = np.arange(qmin, qmax + 1)
            Q.append(q)
            R.append(np.full_like(q, r))
        q, r = np.concatenate(Q), np.concatenate(R)
        x, y = qr_to_xy(q, r)
        lon, lat = INV.transform(x, y)
        lon, lat = np.asarray(lon), np.asarray(lat)
        self.log(f"candidate hex centres: {len(q):,}")

        iso_arr = np.full(len(q), "", dtype=object)
        for g, iso in zip(geoms, isos):
            b = g.bounds
            m = (lon >= b[0]) & (lon <= b[2]) & (lat >= b[1]) & (lat <= b[3]) & (iso_arr == "")
            if m.any():
                inside = shapely.contains_xy(g, lon[m], lat[m])
                sel = np.where(m)[0][inside]
                iso_arr[sel] = iso
        keep = iso_arr != ""
        # force-include islands and slivers: representative point of every polygon part
        extra = {}
        for g, iso in zip(geoms, isos):
            parts = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
            for p in parts:
                pt = p.representative_point()
                px, py = FWD.transform(pt.x, pt.y)
                qq, rr = xy_to_qr(np.array([px]), np.array([py]))
                extra[(int(qq[0]), int(rr[0]))] = extra.get((int(qq[0]), int(rr[0])), iso)
        have = set(zip(q[keep].tolist(), r[keep].tolist()))
        add = [(k, v) for k, v in extra.items() if k not in have]
        q = np.concatenate([q[keep], np.array([k[0] for k, _ in add], int)])
        r = np.concatenate([r[keep], np.array([k[1] for k, _ in add], int)])
        iso_arr = np.concatenate([iso_arr[keep], np.array([v for _, v in add], object)])
        x, y = qr_to_xy(q, r)
        lon, lat = INV.transform(x, y)
        self.log(f"land hexes: {len(q):,} (+{len(add)} island/sliver hexes)")

        # admin-1
        adm = load_geojson("ne_10m_admin_1_states_provinces")
        a_names, a_iso, a_geoms, a_code = [], [], [], []
        for f in adm["features"]:
            p = f["properties"]
            iso = NE_TO_ISO.get(p["adm0_a3"], p["adm0_a3"])
            if iso in COUNTRIES:
                a_names.append(p["name"] or p["name_en"] or p["adm1_code"])
                a_iso.append(iso)
                a_code.append(p["adm1_code"])
                a_geoms.append(shape(f["geometry"]))
        lon, lat = np.asarray(lon), np.asarray(lat)
        adm_idx = np.full(len(q), -1, np.int32)
        for i, g in enumerate(a_geoms):
            b = g.bounds
            m = (lon >= b[0]) & (lon <= b[2]) & (lat >= b[1]) & (lat <= b[3]) & (adm_idx < 0)
            if m.any():
                ins = shapely.contains_xy(g, lon[m], lat[m])
                adm_idx[np.where(m)[0][ins]] = i
        # unmatched (coastal/forced) -> nearest admin-1 of the same country
        cents = np.array([[g.centroid.x, g.centroid.y] for g in a_geoms])
        a_iso_np = np.array(a_iso)
        for i in np.where(adm_idx < 0)[0]:
            cand = np.where(a_iso_np == iso_arr[i])[0]
            if len(cand):
                dd = (cents[cand, 0] - lon[i]) ** 2 + (cents[cand, 1] - lat[i]) ** 2
                adm_idx[i] = cand[np.argmin(dd)]
        # an admin-1 hex whose country disagrees with the admin0 assignment: trust admin0
        g = dict(q=q.astype(np.int32), r=r.astype(np.int32), lon=lon.astype(np.float32), lat=lat.astype(np.float32),
                 iso=iso_arr.astype(str), adm=adm_idx,
                 adm_names=np.array(a_names, dtype=str), adm_iso=np.array(a_iso, dtype=str),
                 adm_code=np.array(a_code, dtype=str))
        np.savez_compressed(cache, **g)
        LEDGER.register(SourceRecord("ne", "Natural Earth 1:10m vectors (admin-0/1, places, ports, rivers, lakes, regions)",
                                     "Natural Earth", "open-geo",
                                     "https://github.com/nvkelso/natural-earth-vector", "Borders, admin-1 regions, cities, ports, rivers, lakes, deserts, peaks",
                                     "Public domain", n_records=len(a_names)))
        return g

    # ---------------------------------------------------------- elevation
    def elevation(self, idx: HexIndex, n: int):
        from PIL import Image
        z = 6
        lon0, lat0, lon1, lat1 = BBOX

        def tx(lon):
            return int((lon + 180) / 360 * 2 ** z)

        def ty(lat):
            la = math.radians(lat)
            return int((1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * 2 ** z)

        tiles = [(x, y) for x in range(tx(lon0), tx(lon1) + 1) for y in range(ty(lat1), ty(lat0) + 1)]
        s = np.zeros(n); c = np.zeros(n); mx = np.full(n, -1e4); mn = np.full(n, 1e5)

        def fetch(t):
            x, y = t
            return t, http_get(f"https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png", binary=True)

        with ThreadPoolExecutor(16) as ex:
            for (x, y), png in ex.map(fetch, tiles):
                a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(np.float64)
                elev = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
                px = (np.arange(256) + 0.5) / 256
                lons = (x + px) / 2 ** z * 360 - 180
                ys = (y + px) / 2 ** z
                lats = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * ys))))
                LON, LAT = np.meshgrid(lons, lats)
                h = idx.lookup_lonlat(LON.ravel(), LAT.ravel())
                ok = h >= 0
                h, e = h[ok], elev.ravel()[ok]
                s += np.bincount(h, e, n); c += np.bincount(h, None, n)
                np.maximum.at(mx, h, e); np.minimum.at(mn, h, e)
        elev = np.where(c > 0, s / np.maximum(c, 1), np.nan)
        relief = np.where(c > 0, mx - mn, 0)
        LEDGER.register(SourceRecord("terrain", "Terrain Tiles (terrarium, zoom 6)", "Mapzen / AWS Open Data (SRTM, GMTED2010, ETOPO1)",
                                     "open-geo", "https://registry.opendata.aws/terrain-tiles/",
                                     "Hex elevation and relief -> hills, mountains", "Mixed open licences (see registry)",
                                     n_records=len(tiles)))
        self.log(f"elevation from {len(tiles)} tiles; {int((c>0).sum()):,}/{n:,} hexes sampled")
        return {"elev": elev.astype(np.float32), "relief": relief.astype(np.float32)}

    # ---------------------------------------------------------- land cover
    def landcover(self, idx: HexIndex, n: int):
        import rasterio
        classes = sorted(WORLDCOVER)
        cmap = np.zeros(256, np.int16) - 1
        for i, k in enumerate(classes):
            cmap[k] = i
        K = len(classes)
        counts = np.zeros(n * K, np.float64)
        lon0, lat0, lon1, lat1 = BBOX
        tiles = []
        for la in range(int(math.floor(lat0 / 3) * 3), int(lat1) + 1, 3):
            for lo in range(int(math.floor(lon0 / 3) * 3), int(lon1) + 1, 3):
                # only tiles touching at least one hex
                LON, LAT = np.meshgrid(np.linspace(lo, lo + 3, 13), np.linspace(la, la + 3, 13))
                if (idx.lookup_lonlat(LON.ravel(), LAT.ravel()) >= 0).any():
                    tiles.append((la, lo))
        self.log(f"WorldCover tiles to read: {len(tiles)}")
        S = 300  # ~1.1 km pixels

        def read(t):
            la, lo = t
            name = f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"
            url = f"/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{name}_Map.tif"
            try:
                with rasterio.open(url) as d:
                    return t, d.read(1, out_shape=(S, S))
            except Exception:
                return t, None

        got = 0
        with ThreadPoolExecutor(16) as ex:
            for (la, lo), a in ex.map(read, tiles):
                if a is None:
                    continue
                got += 1
                px = (np.arange(S) + 0.5) / S * 3
                LON, LAT = np.meshgrid(lo + px, la + 3 - px)
                h = idx.lookup_lonlat(LON.ravel(), LAT.ravel())
                cls = cmap[a.ravel()]
                ok = (h >= 0) & (cls >= 0)
                counts += np.bincount(h[ok] * K + cls[ok], None, n * K)
        counts = counts.reshape(n, K)
        tot = counts.sum(1, keepdims=True)
        frac = np.where(tot > 0, counts / np.maximum(tot, 1), 0)
        LEDGER.register(SourceRecord("worldcover", "ESA WorldCover 10 m 2021 v200", "European Space Agency",
                                     "international", "https://esa-worldcover.org/",
                                     "Land-cover mix per hex -> forest, jungle, plains, farmland, desert, marsh, mangrove",
                                     "CC BY 4.0", n_records=got))
        self.log(f"WorldCover: read {got} tiles; {int((tot[:,0]>0).sum()):,} hexes classified")
        return {"lc": (frac * 255).round().astype(np.uint8), "lc_classes": np.array(classes)}

    # ---------------------------------------------------------- population
    def population(self, idx: HexIndex, n: int):
        import rasterio
        from rasterio.windows import from_bounds
        url = "/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/hrsl-cogs/hrsl_general/hrsl_general-latest.vrt"
        lon0, lat0, lon1, lat1 = BBOX
        STEP, S = 2.0, 200  # 2-degree windows at 0.01 deg
        wins = []
        for la in np.arange(lat0, lat1, STEP):
            for lo in np.arange(lon0, lon1, STEP):
                LON, LAT = np.meshgrid(np.linspace(lo, lo + STEP, 9), np.linspace(la, la + STEP, 9))
                if (idx.lookup_lonlat(LON.ravel(), LAT.ravel()) >= 0).any():
                    wins.append((float(la), float(lo)))
        self.log(f"HRSL windows to read: {len(wins)}")
        pop = np.zeros(n)

        def read(w):
            la, lo = w
            for attempt in range(3):
                try:
                    with rasterio.open(url) as d:
                        win = from_bounds(lo, la, lo + STEP, la + STEP, d.transform)
                        a = d.read(1, window=win, out_shape=(S, S), boundless=True, fill_value=np.nan)
                        return w, a
                except Exception as e:  # transient HTTP errors
                    err = e
            return w, None

        done = 0
        with ThreadPoolExecutor(12) as ex:
            for (la, lo), a in ex.map(read, wins):
                done += 1
                if a is None:
                    self.log(f"HRSL window {la},{lo} failed", "warn")
                    continue
                a = np.where(np.isfinite(a) & (a > 0), a, 0)
                if not a.any():
                    continue
                px = (np.arange(S) + 0.5) / S * STEP
                LON, LAT = np.meshgrid(lo + px, la + STEP - px)
                h = idx.lookup_lonlat(LON.ravel(), LAT.ravel())
                ok = h >= 0
                pop += np.bincount(h[ok], a.ravel()[ok], n)
                if done % 100 == 0:
                    self.log(f"HRSL {done}/{len(wins)}")
        LEDGER.register(SourceRecord("hrsl", "High Resolution Settlement Layer (population)", "Meta Data for Good / CIESIN Columbia",
                                     "international", "https://dataforgood.facebook.com/dfg/tools/high-resolution-population-density-maps",
                                     "Spatial pattern of population inside each country (totals then calibrated to official figures)",
                                     "CC BY 4.0", n_records=len(wins)))
        return {"pop_raw": pop.astype(np.float32)}

    # ---------------------------------------------------------- rivers / lakes
    def rivers_lakes(self, grid, idx: HexIndex):
        n = len(grid["q"])
        river = np.zeros(n, np.uint8)   # 0 none, else 1..3 importance
        rnames = {}
        for f in load_geojson("ne_10m_rivers_lake_centerlines")["features"]:
            p = f["properties"]
            if p.get("featurecla", "").lower().startswith("lake"):
                continue
            g = shape(f["geometry"])
            b = g.bounds
            if b[2] < BBOX[0] or b[0] > BBOX[2] or b[3] < BBOX[1] or b[1] > BBOX[3]:
                continue
            lines = list(g.geoms) if g.geom_type == "MultiLineString" else [g]
            rank = p.get("scalerank", 10) or 10
            imp = 3 if rank <= 2 else 2 if rank <= 5 else 1
            for ln in lines:
                L = ln.length
                ts = np.linspace(0, 1, max(2, int(L / 0.05)))
                pts = [ln.interpolate(t, normalized=True) for t in ts]
                h = idx.lookup_lonlat(np.array([pt.x for pt in pts]), np.array([pt.y for pt in pts]))
                h = h[h >= 0]
                river[h] = np.maximum(river[h], imp)
                if p.get("name") and imp >= 2:
                    for hh in set(h.tolist()):
                        rnames.setdefault(hh, p["name"])
        lake = np.zeros(n, bool)
        lake_names = {}
        lon, lat = grid["lon"].astype(float), grid["lat"].astype(float)
        for f in load_geojson("ne_10m_lakes")["features"]:
            g = shape(f["geometry"])
            b = g.bounds
            m = (lon >= b[0]) & (lon <= b[2]) & (lat >= b[1]) & (lat <= b[3])
            if m.any():
                ins = shapely.contains_xy(g, lon[m], lat[m])
                sel = np.where(m)[0][ins]
                lake[sel] = True
                for s_ in sel:
                    lake_names[int(s_)] = f["properties"].get("name") or ""
        grid["river"], grid["lake"] = river, lake
        self.bb["river_names"], self.bb["lake_names"] = rnames, lake_names
        self.log(f"river hexes: {(river>0).sum():,}; lake hexes: {lake.sum():,}")
