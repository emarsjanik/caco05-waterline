#!/usr/bin/env python3
"""
One-Time Fetch Of An Aerial Photo Of The Beach (MassGIS, else USDA NAIP)
==========================================================================
Fetches a clip of a published orthophoto over the station's DEM area, in
the DEM's own frame (CACO-05: NAD83(2011) / UTM 19N, EPSG:6348; another
station: GEOTIFF_EPSG), north up, and keeps it in basemap/ beside the
scripts (not tracked by git). dem_aerial.py draws the DEM and the waterlines
over it for the daily email. Run once on the NUC:

    cd /mnt/I2Rgus_Data/waterline && python3 fetch_aerial.py

It never fetches again while a photo is there (--refresh does). Nothing else
depends on it: without a photo the DEM page, the map, the GeoTIFF and the
Google Earth file (<stem>_dem.kmz) are made as before, and only the aerial
page is skipped (a WARNING in the cron log names this command).

WHERE THE PHOTO COMES FROM (tried in this order; the first that answers and
covers the area wins):
  1. MassGIS statewide orthophotos, 15 cm, leaf-off, the most recent first
     (2023, then 2021, then the 2019 USGS colour orthos), from MassGIS's
     ArcGIS Online tile services (Web Mercator tiles, owner id
     hGdibHYSPO59RG1h). The tiles are mosaicked and resampled (bilinear)
     onto the DEM's UTM grid. MassGIS data are free to use; MassGIS asks for
     credit (below). Massachusetts only. Tile level 19 for 0.2 m pixels;
     more than MAX_TILES tiles: a coarser level and larger pixels. A tile
     that times out or meets a server error is asked for 3 times; a year is
     given up only when less than 70% of the area arrives.
  2. USDA NAIP (the National Agriculture Imagery Program, ~0.6 m, summer),
     from the USGS National Map image service, exportImage in the DEM's
     frame. Public domain (a U.S. Government work). Every US state.
The service names and the year are written into the photo's .json, with the
service's own copyright text as it was served. Google Earth's imagery is not
used: Google offers no export service and its terms do not allow it. To see
the DEM over Google's imagery, open <stem>_dem.kmz in Google Earth
(dem_aerial.py writes it).

WHAT IS SENT. Only the area's coordinates (a bounding box, or the tile
numbers that cover it) and a generic User-Agent; nothing about the station
or its people.

WHAT IS WRITTEN (basemap/, ~1-5 MB):
  aerial_<source>.jpg        the photo, RGB, north up, the DEM's frame
  aerial_<source>.jgw        its world file (pixel size, upper-left pixel centre)
  aerial_<source>.jpg.aux.xml  its frame for GDAL/QGIS (EPSG code)
  aerial_<source>.json       source, year, service URL, licence and credit,
                             bounding box, frame, pixel size, fetched_utc
<source> is e.g. massgis_2023 or naip. A photo of another source already
there (an earlier fetch) is moved to basemap/old/, so the new one is used.

THE AREA. The cells with data of the DEMs beside the scripts
(dem_intertidal, dem_intertidal_7day) and the cameras (the live EO files,
named explicitly), plus --margin (default 80 m); or --bbox. A photo already
there that does not cover a later, larger DEM is kept: the page draws what it
covers (--refresh fetches the larger area).

Exit status: 0 a photo is there (fetched now or before); 2 none could be
fetched (no network, or no service covers the area: the reasons are
printed); 1 a bad argument or file.

Usage:
    python3 fetch_aerial.py                         # once
    python3 fetch_aerial.py --dry-run               # the area and the services, nothing fetched
    python3 fetch_aerial.py --refresh               # fetch again
    python3 fetch_aerial.py --bbox 419900,4638100,420400,4638700 --pixel 0.2
    python3 fetch_aerial.py --source naip           # one source only
"""

import argparse
import http.client
import io
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import geo_utm
import station_env

HERE = Path(__file__).resolve().parent
BASEMAP_DIR = HERE / "basemap"
DEFAULT_STEMS = ("dem_intertidal", "dem_intertidal_7day")
EO_FILE = "CACO05_{cam}_20251113_EO-CV.yaml"          # the cron's live EO files (CAL_EO_C1 / CAL_EO_C2)
USER_AGENT = "coastal-camera-basemap/1.0 (python urllib)"
TIMEOUT_S = 30
MAX_TILES = 600
TILE_TRIES = 3                       # a tile that times out or meets a server error is asked for again ...
RETRY_WAIT_S = (2.0, 6.0)            # ... after these pauses (s); still failing: a missing tile
TRANSIENT_HTTP = (408, 429, 500, 502, 503, 504)
LEVEL_SLACK = 1.5                    # a tile level up to 1.5 x coarser than the output pixel is fine enough
MAX_PIXELS = 16e6
JPEG_QUALITY = 85
MAX_BYTES = 5.0e6

MASSGIS_CREDIT = ("MassGIS (Bureau of Geographic Information), Commonwealth of Massachusetts, "
                  "Executive Office of Technology Services and Security")
MASSGIS_LICENCE = ("MassGIS data are public and free to use, with no restrictions on use; MassGIS asks that "
                   "it be credited as the source: " + MASSGIS_CREDIT + ".")
NAIP_CREDIT = "USDA Farm Production and Conservation Business Center, National Agriculture Imagery Program (NAIP)"
NAIP_LICENCE = ("Public domain: a work of the U.S. Government (USDA), served by the USGS National Map; "
                "no restrictions on use. Credit: " + NAIP_CREDIT + ".")
MASSGIS_TILES = "https://tiles.arcgis.com/tiles/hGdibHYSPO59RG1h/arcgis/rest/services/{name}/MapServer"

# The services, in the order they are tried. MassGIS's ortho tile services: the newest first.
SOURCES = [
    {"id": "massgis_2023", "kind": "tiles", "year": 2023, "pixel": 0.2,
     "name": "MassGIS 2023 orthophoto (15 cm, leaf-off)", "short": "MassGIS 2023 orthophoto",
     "url": MASSGIS_TILES.format(name="orthos2023"), "credit": MASSGIS_CREDIT, "licence": MASSGIS_LICENCE},
    {"id": "massgis_2021", "kind": "tiles", "year": 2021, "pixel": 0.2,
     "name": "MassGIS 2021 orthophoto (15 cm, leaf-off)", "short": "MassGIS 2021 orthophoto",
     "url": MASSGIS_TILES.format(name="orthos2021"), "credit": MASSGIS_CREDIT, "licence": MASSGIS_LICENCE},
    {"id": "massgis_2019", "kind": "tiles", "year": 2019, "pixel": 0.2,
     "name": "USGS colour orthophoto 2019, MassGIS (15 cm, leaf-off)", "short": "MassGIS/USGS 2019 orthophoto",
     "url": MASSGIS_TILES.format(name="USGS_Orthos_2019"), "credit": MASSGIS_CREDIT, "licence": MASSGIS_LICENCE},
    {"id": "naip", "kind": "image", "year": None, "pixel": 0.6,
     "name": "USDA NAIP orthophoto (about 0.6 m, summer)", "short": "USDA NAIP orthophoto",
     "url": "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer",
     "credit": NAIP_CREDIT, "licence": NAIP_LICENCE},
]
MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December")


class FetchError(Exception):
    pass


# ---------------------------------------------------------------------
# HTTP (one function, so a test can stand in for the network)
# ---------------------------------------------------------------------

def http_get(url, timeout=TIMEOUT_S):
    """The body of a GET (bytes). Only a generic User-Agent is sent. Raises FetchError (with the HTTP code
    when there is one) on any failure."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        err = FetchError(f"HTTP {exc.code} from {urllib.parse.urlsplit(url).netloc}")
        err.code = exc.code
        err.transient = exc.code in TRANSIENT_HTTP
        raise err
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
        reason = getattr(exc, "reason", exc)
        err = FetchError(f"{urllib.parse.urlsplit(url).netloc}: {reason}")
        err.transient = not isinstance(exc, ValueError)        # timeout, reset, refused, cut short
        raise err


def is_transient(exc):
    """A failure worth asking again for: a timeout, a dropped connection, HTTP 408/429/5xx."""
    code = getattr(exc, "code", None)
    if code is not None:
        return code in TRANSIENT_HTTP
    return bool(getattr(exc, "transient", False))


def get_tile_bytes(url, tries=None):
    """http_get with up to TILE_TRIES attempts, pausing RETRY_WAIT_S between them, for transient failures only."""
    tries = tries or TILE_TRIES
    for k in range(tries):
        try:
            return http_get(url)
        except FetchError as exc:
            if not is_transient(exc) or k == tries - 1:
                raise
            time.sleep(RETRY_WAIT_S[min(k, len(RETRY_WAIT_S) - 1)])


def get_json(url):
    try:
        d = json.loads(http_get(url).decode("utf-8", "replace"))
    except ValueError:
        raise FetchError(f"{urllib.parse.urlsplit(url).netloc}: the answer is not JSON")
    if isinstance(d, dict) and "error" in d:
        e = d["error"] or {}
        raise FetchError(f"{urllib.parse.urlsplit(url).netloc}: service error "
                         f"{e.get('code', '')} {e.get('message', '')}".strip())
    return d


def decode_image(data):
    """JPEG/PNG bytes -> uint8 RGB array (PIL, which matplotlib brings)."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        return np.asarray(im.convert("RGB"))
    except Exception as exc:
        raise FetchError(f"not an image ({exc.__class__.__name__})")


# ---------------------------------------------------------------------
# The area
# ---------------------------------------------------------------------

def read_eo(path):
    """{x, y, z, azimuth, ...} (m, deg) from a camera's EO file, or None when the file is missing or has no x and
    y. georectify.py's reading rule (read_simple_yaml): 'key: value', a '# comment' after it or on its own
    line, values that are not numbers ignored."""
    try:
        vals = {}
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, _, rest = line.partition(":")
            try:
                vals[key.strip().lower()] = float(rest.split("#")[0].strip())
            except ValueError:
                continue
        return vals if "x" in vals and "y" in vals else None
    except (OSError, UnicodeDecodeError):
        return None


def read_eo_xy(path):
    """(x, y) of a camera from its EO file, or None."""
    v = read_eo(path)
    return (v["x"], v["y"]) if v else None


def dem_extent(stem):
    """(x0, y0, x1, y1) of the cells with data (a value or a frame count) of <stem>_dem.asc, or None."""
    p = Path(str(stem) + "_dem.asc")
    if not p.exists():
        return None
    head = {}
    with open(p) as f:
        for _ in range(6):
            k, v = f.readline().split()[:2]
            head[k.lower()] = float(v)
        g = np.loadtxt(f, ndmin=2)
    ok = g != head.get("nodata_value", -9999.0)
    cp = Path(str(stem) + "_count.asc")
    if cp.exists():
        try:
            c = np.loadtxt(cp, skiprows=6, ndmin=2)
            if c.shape == g.shape:
                ok |= c > 0
        except ValueError:
            pass
    if not ok.any():
        return None
    cell, nr = head["cellsize"], g.shape[0]
    rows, cols = np.flatnonzero(ok.any(axis=1)), np.flatnonzero(ok.any(axis=0))
    x0 = head["xllcorner"] + cols[0] * cell
    x1 = head["xllcorner"] + (cols[-1] + 1) * cell
    ytop = head["yllcorner"] + nr * cell
    return x0, ytop - (rows[-1] + 1) * cell, x1, ytop - rows[0] * cell


def area(stems, eo_files, margin):
    """The bounding box to fetch: the DEMs' cells with data and the cameras, plus `margin` m. None when there
    is neither. -> (bbox or None, what it was made from)."""
    boxes, used = [], []
    for s in stems:
        e = dem_extent(s)
        if e:
            boxes.append(e)
            used.append(Path(str(s) + "_dem.asc").name)
    cams = [xy for xy in (read_eo_xy(p) for p in eo_files) if xy]
    if boxes:
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        for cx, cy in cams:
            if math.hypot(cx - (x0 + x1) / 2, cy - (y0 + y1) / 2) < 1000:      # this site's cameras only
                x0, y0, x1, y1 = min(x0, cx), min(y0, cy), max(x1, cx), max(y1, cy)
        used += [Path(p).name for p in eo_files if read_eo_xy(p)]
        return (x0 - margin, y0 - margin, x1 + margin, y1 + margin), used
    if cams:
        # no DEM yet: 300 m around the cameras (the beach they see lies within it)
        cx, cy = np.mean(cams, axis=0)
        return (cx - 300.0, cy - 300.0, cx + 300.0, cy + 300.0), [Path(p).name for p in eo_files if read_eo_xy(p)]
    return None, used


def snap(bbox, px):
    """The box on whole pixels of size px, and its size in pixels."""
    x0, y0 = math.floor(bbox[0] / px) * px, math.floor(bbox[1] / px) * px
    x1, y1 = math.ceil(bbox[2] / px) * px, math.ceil(bbox[3] / px) * px
    return (x0, y0, x1, y1), int(round((x1 - x0) / px)), int(round((y1 - y0) / px))


# ---------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------

def flown_text(*texts):
    """'April 2023' or 'spring 2023' when a service's description says when it was flown, else None."""
    for t in texts:
        t = re.sub(r"<[^>]+>", " ", t or "")
        m = re.search(r"\b(%s)\s+(?:\d{1,2},?\s+)?(19|20)\d\d\b" % MONTHS, t) \
            or re.search(r"\b(spring|summer|fall|autumn|winter)\s+(?:of\s+)?(19|20)\d\d\b", t, re.I)
        if m:
            return re.sub(r"\s+", " ", m.group(0))
    return None


def plain(text, n=400):
    """A service's text without markup, shortened (it is kept in the .json as served)."""
    t = re.sub(r"<[^>]+>", " ", text or "")
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n]


def bilinear(img, valid, gx, gy):
    """Samples img (H, W, 3) at fractional pixel positions (pixel i covers [i, i+1)). -> (rgb, ok)."""
    H, W = img.shape[:2]
    x, y = gx - 0.5, gy - 0.5
    i0, j0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - i0)[..., None], (y - j0)[..., None]
    i0c, i1c = np.clip(i0, 0, W - 1), np.clip(i0 + 1, 0, W - 1)
    j0c, j1c = np.clip(j0, 0, H - 1), np.clip(j0 + 1, 0, H - 1)

    def at(j, i):                                     # gathers this chunk only (not the whole mosaic as float)
        return img[j, i].astype(np.float32)
    out = (at(j0c, i0c) * (1 - fx) * (1 - fy) + at(j0c, i1c) * fx * (1 - fy)
           + at(j1c, i0c) * (1 - fx) * fy + at(j1c, i1c) * fx * fy)
    inside = (gx >= 0) & (gx <= W) & (gy >= 0) & (gy <= H)
    ok = inside & valid[j0c, i0c] & valid[j1c, i1c] & valid[j0c, i1c] & valid[j1c, i0c]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8), ok


def fetch_tiles(src, bbox, px, epsg, say=print, pause=0.05):
    """A Web Mercator tile service (ArcGIS MapServer tiles) resampled onto the UTM grid. -> (rgb, meta); meta
    holds the clip's x0, ytop and pixel_m (px, or larger when the area needs a coarser tile level).
    The level: the coarsest whose ground resolution is at most LEVEL_SLACK x px (0.2 m pixels at 42 N: level
    19, 0.22 m); while that needs more than MAX_TILES tiles, the next coarser one, the pixel growing with it.
    A tile that times out or meets a server error is asked for TILE_TRIES times, then counted as missing."""
    info = get_json(src["url"] + "?f=json")
    ti = info.get("tileInfo") or {}
    sr = (ti.get("spatialReference") or {})
    if (sr.get("latestWkid") or sr.get("wkid")) not in (3857, 102100, 102113):
        raise FetchError("not a Web Mercator tile service")
    lods = sorted(ti.get("lods") or [], key=lambda d: -d["resolution"])
    if not lods:
        raise FetchError("the service lists no tile levels")
    tw, th = int(ti.get("cols", 256)), int(ti.get("rows", 256))
    ox, oy = float(ti["origin"]["x"]), float(ti["origin"]["y"])
    (x0, y0, x1, y1), _, _ = snap(bbox, px)
    lon_c, lat_c = geo_utm.utm_to_lonlat((x0 + x1) / 2, (y0 + y1) / 2, epsg)
    coslat = math.cos(math.radians(float(lat_c)))
    sx, sy = np.meshgrid(np.linspace(bbox[0], bbox[2], 21), np.linspace(bbox[1], bbox[3], 21))
    slon, slat = geo_utm.utm_to_lonlat(sx, sy, epsg)
    smx, smy = geo_utm.lonlat_to_mercator(slon, slat)

    def tiles_at(d):
        r_ = float(d["resolution"])
        gx_, gy_ = (smx - ox) / r_, (oy - smy) / r_
        cc = (int(np.floor(gx_.min() / tw)), int(np.floor(gx_.max() / tw)))
        rr = (int(np.floor(gy_.min() / th)), int(np.floor(gy_.max() / th)))
        return cc, rr, (cc[1] - cc[0] + 1) * (rr[1] - rr[0] + 1)

    # ground resolution = resolution x cos(lat); the coarsest level fine enough for the pixel, else the finest
    fine = [i for i, d in enumerate(lods) if d["resolution"] * coslat <= px * LEVEL_SLACK * 1.001]
    k = fine[0] if fine else len(lods) - 1
    (c0, c1), (r0, r1), n = tiles_at(lods[k])
    first = (lods[k]["level"], n)
    while n > MAX_TILES and k > 0:
        k -= 1
        (c0, c1), (r0, r1), n = tiles_at(lods[k])
    if n > MAX_TILES:
        raise FetchError(f"{n} tiles needed even at the coarsest level (more than {MAX_TILES}): a smaller area")
    lod = lods[k]
    res = float(lod["resolution"])
    if lod["level"] != first[0]:
        px = max(px, round(res * coslat / LEVEL_SLACK, 3))
        say(f"  level {first[0]} would need {first[1]} tiles (more than {MAX_TILES}): level {lod['level']}, "
            f"{px:.2f} m pixels")
    (x0, y0, x1, y1), W, H = snap(bbox, px)

    def tile_xy(E, N):
        lon, lat = geo_utm.utm_to_lonlat(E, N, epsg)
        mx, my = geo_utm.lonlat_to_mercator(lon, lat)
        return (mx - ox) / res, (oy - my) / res            # global tile-pixel coordinates

    sx, sy = np.meshgrid(np.linspace(x0, x1, 21), np.linspace(y0, y1, 21))
    gx, gy = tile_xy(sx, sy)
    c0, c1 = int(np.floor(gx.min() / tw)), int(np.floor(gx.max() / tw))
    r0, r1 = int(np.floor(gy.min() / th)), int(np.floor(gy.max() / th))
    n = (c1 - c0 + 1) * (r1 - r0 + 1)
    say(f"  level {lod['level']} ({res * coslat:.3f} m on the ground), {n} tiles")
    mosaic = np.zeros(((r1 - r0 + 1) * th, (c1 - c0 + 1) * tw, 3), np.uint8)
    valid = np.zeros(mosaic.shape[:2], bool)
    missing, done, failed, last_fail = 0, 0, 0, None
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            url = f"{src['url']}/tile/{lod['level']}/{r}/{c}"
            try:
                img = decode_image(get_tile_bytes(url))
            except FetchError as exc:
                if getattr(exc, "code", None) in (404, 400) or "not an image" in str(exc):
                    missing += 1
                    continue
                if not is_transient(exc):
                    raise
                failed += 1                                # timed out / server error, TILE_TRIES times
                last_fail = exc
                if done == 0 and failed >= 5:              # the service is down, not one tile: stop asking
                    raise FetchError(f"the first {failed} tiles failed to download ({exc}); try again later")
                continue
            if img.shape[0] != th or img.shape[1] != tw:
                missing += 1
                continue
            mosaic[(r - r0) * th:(r - r0 + 1) * th, (c - c0) * tw:(c - c0 + 1) * tw] = img
            valid[(r - r0) * th:(r - r0 + 1) * th, (c - c0) * tw:(c - c0 + 1) * tw] = True
            done += 1
            if pause:
                time.sleep(pause)
    if failed:
        say(f"  NOTE: {failed} tile(s) failed to download after {TILE_TRIES} tries ({last_fail})")
    if done == 0:
        raise FetchError(f"no tile of the area is served ({missing} missing): the service does not cover it")
    out = np.zeros((H, W, 3), np.uint8)
    ok = np.zeros((H, W), bool)
    xs = x0 + (np.arange(W) + 0.5) * px
    step = max(1, int(2e6 // max(W, 1)))
    for j in range(0, H, step):
        ys = y1 - (np.arange(j, min(H, j + step)) + 0.5) * px
        E, N = np.meshgrid(xs, ys)
        gx, gy = tile_xy(E, N)
        rgb, k = bilinear(mosaic, valid, gx - c0 * tw, gy - r0 * th)
        out[j:j + len(ys)], ok[j:j + len(ys)] = rgb, k
    share = ok.mean()
    if share < 0.7:
        if failed:
            raise FetchError(f"only {100 * share:.0f}% of the area downloaded: {failed} tile(s) failed (timeouts or "
                             f"server errors, not missing from the service); try again later")
        raise FetchError(f"the service covers only {100 * share:.0f}% of the area")
    out[~ok] = 230
    meta = {"request": f"{src['url']}/tile/{{level}}/{{row}}/{{col}}", "tile_level": int(lod["level"]),
            "tile_resolution_m": round(res * coslat, 4), "tiles": n, "tiles_missing": missing,
            "tiles_failed": failed, "x0": x0, "ytop": y1, "pixel_m": px,
            "covered_share": round(float(share), 4), "resampling": "bilinear, Web Mercator tiles -> UTM grid",
            "copyright_text": plain(info.get("copyrightText")),
            "service_description": plain(info.get("serviceDescription") or info.get("description")),
            "flown": flown_text(info.get("serviceDescription"), info.get("description"),
                                (info.get("documentInfo") or {}).get("Comments"))}
    return out, meta


def naip_year(src, bbox, epsg):
    """The year of the NAIP image at the area's centre from the service's catalogue, or None (best effort)."""
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    q = urllib.parse.urlencode({"geometry": f"{cx:.1f},{cy:.1f}", "geometryType": "esriGeometryPoint",
                                "inSR": epsg, "spatialRel": "esriSpatialRelIntersects", "outFields": "*",
                                "returnGeometry": "false", "f": "json"})
    try:
        d = get_json(f"{src['url']}/query?{q}")
    except FetchError:
        return None, None
    years, dates = [], []
    for feat in d.get("features") or []:
        for k, v in (feat.get("attributes") or {}).items():
            kl = k.lower()
            if "year" in kl and isinstance(v, (int, float)) and 1990 < v < 2100:
                years.append(int(v))
            elif "date" in kl and isinstance(v, (int, float)) and v > 1e11:   # esri dates: ms since 1970
                t = datetime.fromtimestamp(v / 1000, tz=timezone.utc)
                years.append(t.year)
                dates.append(t)
    if not years:
        return None, None
    y = max(years)
    d = max((t for t in dates if t.year == y), default=None)
    return y, (f"{d:%B %Y}" if d else None)


def fetch_image(src, bbox, px, epsg, say=print):
    """An ArcGIS ImageServer's exportImage, straight in the UTM frame. -> (rgb, meta)."""
    info = get_json(src["url"] + "?f=json")
    (x0, y0, x1, y1), W, H = snap(bbox, px)
    zone, north = geo_utm.utm_zone(epsg)[:2]
    tried, last = [], None
    for sr in dict.fromkeys([int(epsg), (26900 if north else 32700) + zone]):
        p = {"bbox": f"{x0},{y0},{x1},{y1}", "bboxSR": sr, "imageSR": sr, "size": f"{W},{H}",
             "format": "jpg", "pixelType": "U8", "interpolation": "RSP_BilinearInterpolation", "f": "json"}
        if int(info.get("bandCount") or 3) >= 4:
            p["bandIds"] = "0,1,2"                         # natural colour (NAIP's 4th band is near infrared)
        url = f"{src['url']}/exportImage?{urllib.parse.urlencode(p)}"
        tried.append(sr)
        try:
            d = get_json(url)
        except FetchError as exc:
            last = exc
            continue
        ext = d.get("extent") or {}
        esr = (ext.get("spatialReference") or {})
        if (esr.get("latestWkid") or esr.get("wkid")) not in (sr, None):
            last = FetchError(f"the image came back in EPSG:{esr.get('latestWkid') or esr.get('wkid')}")
            continue
        img = decode_image(http_get(d["href"]))
        h, w = img.shape[:2]
        gx0, gy1 = float(ext.get("xmin", x0)), float(ext.get("ymax", y1))
        pxx = (float(ext.get("xmax", x1)) - gx0) / w
        pxy = (gy1 - float(ext.get("ymin", y0))) / h
        if abs(pxx - pxy) > 1e-3 * pxx:
            last = FetchError("the image's pixels are not square")
            continue
        year, flown = naip_year(src, (x0, y0, x1, y1), sr)
        meta = {"request": f"{src['url']}/exportImage (bbox, bboxSR/imageSR {sr}, size {w},{h}, jpg"
                           + (", bandIds 0,1,2" if "bandIds" in p else "") + ")",
                "served_epsg": sr, "x0": gx0, "ytop": gy1, "pixel_m": pxx,
                "copyright_text": plain(info.get("copyrightText")),
                "service_description": plain(info.get("serviceDescription") or info.get("description")),
                "year": year, "flown": flown}
        if sr != int(epsg):
            say(f"  served in EPSG:{sr} (the service refused EPSG:{epsg}); NAD83 and NAD83(2011) are "
                f"within a few decimetres here")
        return img, meta
    raise last or FetchError(f"no image (frames tried: {tried})")


# ---------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------

def photo_records(folder):
    """[(json path, record)] of the photos in `folder` whose image is there, the preferred first: MassGIS before
    NAIP, the newest year first, then the newest fetch."""
    out = []
    for p in sorted(Path(folder).glob("aerial_*.json")):
        try:
            rec = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(rec, dict) or not (p.parent / str(rec.get("image", ""))).is_file():
            continue
        out.append((p, rec))
    out.sort(key=lambda pr: str(pr[1].get("fetched_utc", "")), reverse=True)        # newest fetch first ...
    out.sort(key=lambda pr: (not str(pr[1].get("source", "")).startswith("massgis"),  # ... within MassGIS first,
                             -(pr[1].get("year") or 0)))                              # the newest year first
    return out


def covers(rec, bbox):
    b = rec.get("bbox") or [0, 0, 0, 0]
    return b[0] <= bbox[0] + 1 and b[1] <= bbox[1] + 1 and b[2] >= bbox[2] - 1 and b[3] >= bbox[3] - 1


def write_photo(folder, src, img, x0, ytop, px, epsg, meta, used):
    """Writes the photo, its world file, its GDAL frame file and its .json (each to a temporary name, then moved
    into place). -> json path."""
    from PIL import Image
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    year = meta.get("year") or src.get("year")
    stem = "aerial_" + src["id"]
    jpg = folder / (stem + ".jpg")
    buf = io.BytesIO()
    q = JPEG_QUALITY
    while True:
        buf.seek(0)
        buf.truncate()
        Image.fromarray(img).save(buf, "JPEG", quality=q, optimize=True)
        if buf.tell() <= MAX_BYTES or q <= 60:
            break
        q -= 10
    h, w = img.shape[:2]
    files = {jpg: buf.getvalue(),
             folder / (stem + ".jgw"): (f"{px:.6f}\n0.0\n0.0\n{-px:.6f}\n{x0 + px / 2:.4f}\n{ytop - px / 2:.4f}\n"
                                        ).encode(),
             folder / (stem + ".jpg.aux.xml"): (f"<PAMDataset>\n  <SRS>EPSG:{epsg}</SRS>\n</PAMDataset>\n").encode()}
    rec = {"source": src["id"], "name": src["name"], "short": src["short"], "year": year,
           "flown": meta.get("flown"), "service_url": src["url"], "kind": src["kind"],
           "request": meta.get("request"), "licence": src["licence"], "credit": src["credit"],
           "copyright_text_as_served": meta.get("copyright_text") or None,
           "service_description_as_served": meta.get("service_description") or None,
           "image": jpg.name, "world_file": stem + ".jgw", "epsg": int(epsg),
           "frame": station_env.frame_label(epsg),
           "bbox": [round(x0, 3), round(ytop - h * px, 3), round(x0 + w * px, 3), round(ytop, 3)],
           "pixel_m": round(px, 6), "width": w, "height": h, "jpeg_quality": q,
           "bytes": len(buf.getvalue()), "fetched_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "area_from": used, "user_agent": USER_AGENT,
           "datum_note": "placed as the service publishes it; web tiles are resampled through latitude/longitude "
                         "taken in the grid's datum (" + geo_utm.DATUM_NOTE + ")" if src["kind"] == "tiles"
                         else "placed as the service publishes it, in the grid's frame",
           **{k: meta[k] for k in ("tile_level", "tile_resolution_m", "tiles", "tiles_missing", "covered_share",
                                   "tiles_failed", "resampling", "served_epsg") if k in meta}}
    files[folder / (stem + ".json")] = (json.dumps(rec, indent=1) + "\n").encode()
    for path, data in files.items():
        tmp = path.with_name(path.name + ".part")
        tmp.write_bytes(data)
        os.replace(str(tmp), str(path))
    return folder / (stem + ".json"), rec


def retire_others(folder, keep_source, say=print):
    """Moves the photos of other sources (an earlier fetch) into <folder>/old/, so the one just fetched is the
    one used: photo_records prefers MassGIS to NAIP, and a --refresh that fell back to NAIP must not leave an
    older MassGIS photo in front of it. Nothing is deleted. -> the names moved."""
    folder = Path(folder)
    moved = []
    for jp, rec in photo_records(folder):
        if rec.get("source") == keep_source:
            continue
        old = folder / "old"
        old.mkdir(exist_ok=True)
        stem = jp.stem
        # the .json first: a half-moved set is then ignored (photo_records needs the .json and its image)
        for f in [jp] + sorted(p for p in folder.glob(stem + ".*") if p != jp):
            os.replace(str(f), str(old / f.name))
        moved.append(rec.get("image") or stem)
    if moved:
        say(f"moved the earlier photo(s) {', '.join(moved)} to {folder / 'old'} (the new one is used)")
    return moved


# ---------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--dir", default=str(BASEMAP_DIR), help="where the photo is kept (default: basemap/ here)")
    ap.add_argument("--stem", action="append", default=None,
                    help="DEM stem(s) whose cells set the area (repeatable; default dem_intertidal and "
                         "dem_intertidal_7day here)")
    ap.add_argument("--eo", action="append", default=None,
                    help="EO file(s) of the cameras, put in the area (repeatable; default the cron's live "
                         "calibration/CACO05_c1_20251113_EO-CV.yaml and _c2_)")
    ap.add_argument("--bbox", default=None, help="xmin,ymin,xmax,ymax in the DEM's frame (m): instead of the DEMs")
    ap.add_argument("--margin", type=float, default=80.0, help="m added around the DEMs and cameras (default 80)")
    ap.add_argument("--pixel", type=float, default=None,
                    help="pixel size, m (default: 0.2 for MassGIS, 0.6 for NAIP; larger when the area is big)")
    ap.add_argument("--source", default=None,
                    help="only this source: " + ", ".join(s["id"] for s in SOURCES) + " (default: in that order)")
    ap.add_argument("--epsg", type=int, default=None, help="the DEM's frame (default GEOTIFF_EPSG, else 6348)")
    ap.add_argument("--refresh", action="store_true", help="fetch again even when a photo is there")
    ap.add_argument("--dry-run", action="store_true", help="print the area and the services; fetch nothing")
    args = ap.parse_args(argv)

    epsg = args.epsg or station_env.geotiff_epsg()
    try:
        geo_utm.utm_zone(epsg)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    if args.bbox:
        try:
            bbox = tuple(float(v) for v in args.bbox.split(","))
            assert len(bbox) == 4 and bbox[0] < bbox[2] and bbox[1] < bbox[3]
        except (ValueError, AssertionError):
            print(f"ERROR: --bbox {args.bbox!r} is not xmin,ymin,xmax,ymax")
            return 1
        used = ["--bbox"]
    else:
        stems = args.stem or [str(HERE / s) for s in DEFAULT_STEMS]
        eos = args.eo or [str(HERE / "calibration" / EO_FILE.format(cam=c)) for c in ("c1", "c2")]
        bbox, used = area(stems, eos, args.margin)
        if bbox is None:
            print("ERROR: no DEM grids and no camera EO files found to set the area: give --stem, --eo or --bbox")
            return 1
    sources = [s for s in SOURCES if args.source in (None, s["id"])]
    if not sources:
        print(f"ERROR: unknown --source {args.source!r} (one of: {', '.join(s['id'] for s in SOURCES)})")
        return 1
    print(f"Area   : {bbox[0]:.0f},{bbox[1]:.0f} - {bbox[2]:.0f},{bbox[3]:.0f} in EPSG:{epsg} "
          f"({(bbox[2] - bbox[0]):.0f} x {(bbox[3] - bbox[1]):.0f} m), from {', '.join(used) or '-'}")
    have = photo_records(args.dir)
    if have and not args.refresh:
        p, rec = have[0]
        print(f"Present: {p.parent / rec['image']} ({rec.get('short') or rec.get('name')}, "
              f"{rec.get('pixel_m')} m pixels, fetched {rec.get('fetched_utc')}): not fetched again "
              f"(--refresh fetches it again)")
        if rec.get("epsg") != epsg:
            print(f"NOTE: it is in EPSG:{rec.get('epsg')}, the DEMs in EPSG:{epsg}: the aerial page will not use "
                  f"it; fetch again with --refresh")
        elif not covers(rec, bbox):
            print("NOTE: it does not cover the whole area above (the DEM has grown?): the page draws what it "
                  "covers; --refresh fetches the larger area")
        return 0
    if args.dry_run:
        for s in sources:
            print(f"would try: {s['id']:13s} {s['kind']:5s} {s['url']}")
        print("dry run: nothing fetched")
        return 0
    reasons = []
    for s in sources:
        px = args.pixel or s["pixel"]
        side = max(bbox[2] - bbox[0], bbox[3] - bbox[1])
        while (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) / (px * px) > MAX_PIXELS:
            px *= 1.25
        print(f"Trying : {s['name']}  {s['url']}  ({px:.2f} m pixels, {side:.0f} m)")
        try:
            if s["kind"] == "tiles":
                img, meta = fetch_tiles(s, bbox, px, epsg)
            else:
                img, meta = fetch_image(s, bbox, px, epsg)
            x0, ytop, px = meta["x0"], meta["ytop"], meta["pixel_m"]
        except FetchError as exc:
            print(f"  not used: {exc}")
            reasons.append(f"{s['id']}: {exc}")
            continue
        except Exception as exc:                          # a malformed answer: the next source
            print(f"  not used: {exc.__class__.__name__}: {exc}")
            reasons.append(f"{s['id']}: {exc.__class__.__name__}")
            continue
        jp, rec = write_photo(args.dir, s, img, x0, ytop, px, epsg, meta, used)
        retire_others(args.dir, s["id"])
        print(f"wrote {Path(args.dir) / rec['image']}  ({rec['width']} x {rec['height']} px at {px:.2f} m, "
              f"{rec['bytes'] / 1e6:.1f} MB; year {rec['year'] or 'unknown'}"
              + (f", flown {rec['flown']}" if rec.get("flown") else "") + ")")
        print(f"wrote {jp}")
        print(f"Licence: {rec['licence']}")
        return 0
    print("ERROR: no aerial photo fetched:")
    for r in reasons:
        print(f"  {r}")
    print("Nothing else depends on it: the DEM page, map, GeoTIFF and Google Earth file are made without it; the "
          "aerial page is skipped (WARNING in the cron log) until this succeeds. Check the network and run again.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
