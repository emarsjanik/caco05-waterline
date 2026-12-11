#!/usr/bin/env python3
"""
Tests For The Aerial Page, The Google Earth File And The Photo Fetch
======================================================================
Plain python3 (no pytest needed on the station; no network):

    python3 test_dem_aerial.py [--keep DIR]

WHAT.
  a. geo_utm.py: UTM <-> latitude/longitude round trip (mm), against the
     repository's independent forward series (gnssir_reflection_audit.py),
     and pyproj when it is installed (SKIP otherwise); the grid convergence.
  b. the page (dem_aerial.py) from synthetic DEM grids, a synthetic ground
     file and a synthetic aerial GeoTIFF: drawn, about 1600 px wide; a red
     square planted in the photo at a known UTM point lands on the PNG within
     1 px of where the axes put that point, on both maps; the same with the
     photo as fetch_aerial.py writes it (JPEG + world file + .json).
  c. the KMZ: a valid zip, doc.kml first, valid XML with a GroundOverlay
     (gx:LatLonQuad, dem.png RGBA, see-through where the DEM has no value),
     contour and waterline LineStrings clamped to the ground, a legend
     ScreenOverlay, the dates; each corner back to UTM within 0.5 m (in fact
     mm); under a few MB.
  d. no photo: exit 5, no page, a NOTE naming fetch_aerial.py, the KMZ still
     written; a photo in another frame is no photo.
  e. the fetch, with the network stood in for (fetch_aerial.http_get): the
     MassGIS tile path (a planted mark at a known UTM point on synthetic Web
     Mercator tiles lands on the right pixel of the UTM clip within 1 px), its
     .json (source, year, URL, licence, bbox, frame, pixel size), no second
     download while it is there, --refresh; MassGIS answering nothing ->
     NAIP's exportImage; nothing answering -> exit 2 with the reasons; only
     coordinates and a generic User-Agent are sent.
  f. the cron (dry): the dem_aerial function, taken from the cron's text, run
     by bash with a stand-in dem_aerial.py: called once, on the 7-day DEM,
     after its GeoTIFF, inside the block run when its grids were written;
     both files moved into place, no scratch folder left; no photo -> the old
     page removed, a WARNING naming fetch_aerial.py, the KMZ kept; a failure
     -> both removed, a WARNING; then once with the real dem_aerial.py.
  g. Python 3.8 syntax of the new files.

STATION FILES. None are read: the EO files are written in the temporary
folder under their names.
"""

import argparse
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import geo_utm          # noqa: E402
import fetch_aerial     # noqa: E402
import dem_aerial       # noqa: E402
import dem_from_contours  # noqa: E402

CRON = (HERE / "waterline_timex_cron.sh").read_text()
EPSG = 6348
CAM = (420085.0, 4638322.0)
NORMAL = np.radians(75.8)                          # seaward
ALONG = np.radians(345.8)
FEATURE = (420085.0, 4638530.0)                    # the planted red square (landward of the beach)
T0 = 1795953600                                    # 2026-11-29 12:00 UTC: the synthetic frames, every 4 h
failures = []


def check(name, cond, detail=""):
    print(f"  {'ok ' if cond else 'FAIL'} {name}" + (f"  ({detail})" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------

def beach_xy(a, s):
    """UTM of alongshore a (m, along 345.8 deg) and seaward s (m, along 75.8 deg) from a point 70 m seaward of
    the cameras."""
    o = np.array(CAM) + 70.0 * np.array([np.sin(NORMAL), np.cos(NORMAL)])
    return (o[0] + a * np.sin(ALONG) + s * np.sin(NORMAL), o[1] + a * np.cos(ALONG) + s * np.cos(NORMAL))


def elevation(s, a):
    return 2.2 - 0.09 * s + 0.15 * np.sin(a / 60.0)


def write_asc(path, grid_south_first, x0, y0, cell, nodata=-9999.0):
    g = np.flipud(grid_south_first)
    rows = [f"ncols {g.shape[1]}", f"nrows {g.shape[0]}", f"xllcorner {x0}", f"yllcorner {y0}",
            f"cellsize {cell}", f"NODATA_value {nodata:g}"]
    rows += [" ".join(f"{nodata:g}" if not np.isfinite(v) else f"{v:.3f}" for v in r) for r in g]
    Path(path).write_text("\n".join(rows) + "\n")


def build(d, n_frames=40):
    """Synthetic DEM grids, _info.json, ground file and EO files in folder d. -> stem."""
    d = Path(d)
    cell, x0, y0 = 2.0, 419980.0, 4638220.0
    nc, nr = 150, 250
    E, N = np.meshgrid(x0 + (np.arange(nc) + 0.5) * cell, y0 + (np.arange(nr) + 0.5) * cell)
    o = np.array(beach_xy(0, 0))
    rel = np.stack([E - o[0], N - o[1]], -1)
    a = rel @ np.array([np.sin(ALONG), np.cos(ALONG)])
    s = rel @ np.array([np.sin(NORMAL), np.cos(NORMAL)])
    inside = (a > -80) & (a < 320) & (s > 2) & (s < 42)
    dem = np.where(inside, elevation(s, a), np.nan)
    count = np.where(inside, 6.0, 0.0)
    spread = np.where(inside, 0.2, np.nan)
    stem = d / "dem_intertidal_7day"
    write_asc(str(stem) + "_dem.asc", dem, x0, y0, cell)
    write_asc(str(stem) + "_spread.asc", spread, x0, y0, cell)
    write_asc(str(stem) + "_count.asc", count, x0, y0, cell, nodata=0)
    info = {"first_date": "2026-11-29", "last_date": "2026-12-05", "days": 7, "last_days": 7,
            "window_start": "2026-11-29", "window_end": "2026-12-05", "camera": "both",
            "frames": {"c1": n_frames // 2, "c2": n_frames - n_frames // 2}, "cell": cell, "min_points": 3,
            "max_spread": 0.5, "interpolated": False,
            "filters": {"max_hs": 1.5, "camera_days_rejected": ["c1 2026-12-01"]}}
    (Path(str(stem) + "_info.json")).write_text(json.dumps(info))
    rows = ["source_file,camera,capture_time_utc,pixel_column,tide_elevation_navd88,beach_elevation_navd88,"
            "setup_correction_m,offshore_hs_m,easting_utm19,northing_utm19"]
    t0 = T0
    for k in range(n_frames):
        cam = "c1" if k % 2 == 0 else "c2"
        ep = t0 + k * 4 * 3600
        when = __import__("datetime").datetime.utcfromtimestamp(ep).strftime("%Y-%m-%d %H:%M:%S")
        z = 1.8 - 3.2 * ((k * 0.37) % 1.0)
        sline = (2.2 - z) / 0.09
        name = f"{ep}.Thu.Dec.03_14_00_00.GMT.2026.CACO05.{cam}.timex.jpg"
        hs = 2.5 if k == 5 else 1.0
        aa = np.linspace(-60, 120, 60) if cam == "c1" else np.linspace(100, 300, 70)
        for j, av in enumerate(aa):
            ex, ny = beach_xy(av, sline)
            rows.append(f"{name},{cam},{when},{j * 10},{z:.3f},{z:.3f},0.1,{hs},{ex:.3f},{ny:.3f}")
    (d / "contour_points_ground.csv").write_text("\n".join(rows) + "\n")
    cal = d / "calibration"
    cal.mkdir(exist_ok=True)
    for cam, az in (("c1", 54.49), ("c2", 17.50)):
        (cal / f"CACO05_{cam}_20251113_EO-CV.yaml").write_text(
            f"x: {CAM[0] + (0 if cam == 'c1' else 1.5)}\ny: {CAM[1]}\nz: 20.0\nazimuth: {az}\ntilt: 70\nroll: 0\n")
    return stem


def synthetic_photo(x0, ytop, px, w, h):
    """An aerial-looking RGB picture over the area (dunes, sand, sea) with a red 4 m square at FEATURE."""
    E = x0 + (np.arange(w) + 0.5) * px
    N = ytop - (np.arange(h) + 0.5) * px
    EE, NN = np.meshgrid(E, N)
    o = np.array(beach_xy(0, 0))
    s = (EE - o[0]) * np.sin(NORMAL) + (NN - o[1]) * np.cos(NORMAL)
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (96, 120, 70)                               # dunes
    img[s > -25] = (214, 198, 160)                        # dry sand
    img[s > 20] = (170, 155, 120)                         # wet sand
    img[s > 45] = (40, 70, 95)                            # sea
    red = (np.abs(EE - FEATURE[0]) <= 2.0) & (np.abs(NN - FEATURE[1]) <= 2.0)
    img[red] = (255, 0, 0)
    return img


def write_geotiff_rgb(path, img, x0, ytop, px, epsg=EPSG):
    from PIL import Image, TiffImagePlugin
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[33550] = (float(px), float(px), 0.0)
    ifd.tagtype[33550] = 12
    ifd[33922] = (0.0, 0.0, 0.0, float(x0), float(ytop), 0.0)
    ifd.tagtype[33922] = 12
    ifd[34735] = (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, int(epsg))
    ifd.tagtype[34735] = 3
    Image.fromarray(img).save(str(path), tiffinfo=ifd)


def red_centroids(png):
    """Centroids (x, y px from the top-left) of the strongly red blobs, left to right."""
    from PIL import Image
    a = np.asarray(Image.open(png).convert("RGB")).astype(int)
    m = (a[..., 0] > 170) & (a[..., 1] < 90) & (a[..., 2] < 90)
    ys, xs = np.nonzero(m)
    if not len(xs):
        return []
    order = np.argsort(xs)
    xs, ys = xs[order], ys[order]
    cut = np.flatnonzero(np.diff(xs) > 20) + 1
    out = []
    for gx, gy in zip(np.split(xs, cut), np.split(ys, cut)):
        out.append((gx.mean(), gy.mean()))
    return out


def expected_px(panel, E, N):
    x0, y0, x1, y1 = panel["bbox_px"]
    (a, b), (c, d) = panel["xlim"], panel["ylim"]
    # pixel centres: a point at fraction f across the axes lands at x0 + f * (x1 - x0) in figure pixels,
    # which is pixel column (that - 0.5) in the PNG
    return x0 + (E - a) / (b - a) * (x1 - x0) - 0.5, y0 + (d - N) / (d - c) * (y1 - y0) - 0.5


def run_main(fn, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = fn(argv)
    return rc, buf.getvalue()


# ---------------------------------------------------------------------
# a. geo_utm
# ---------------------------------------------------------------------

def test_geo():
    print("a. UTM <-> latitude/longitude (geo_utm.py)")
    import gnssir_reflection_audit as gra
    E = np.array([420100.0, 419980.0, 420400.0, 166021.44, 833978.56])
    N = np.array([4638400.0, 4638220.0, 4638720.0, 4000000.0, 5000000.0])
    lon, lat = geo_utm.utm_to_lonlat(E, N, EPSG, use_pyproj=False)
    E2, N2 = geo_utm.lonlat_to_utm(lon, lat, EPSG, use_pyproj=False)
    err = np.hypot(E2 - E, N2 - N).max()
    check("round trip UTM -> lat/lon -> UTM within 1 mm, across the zone", err < 1e-3, err)
    sn = np.array([gra.latlon_to_utm19(la, lo) for la, lo in zip(lat[:3], lon[:3])])
    err = np.hypot(sn[:, 0] - E[:3], sn[:, 1] - N[:3]).max()
    check("the inverse agrees with the repository's own forward series (gnssir_reflection_audit) within 5 mm",
          err < 5e-3, err)
    check("CACO-05 sits near 41.89 N, 69.96 W", abs(lat[0] - 41.8935) < 0.001 and abs(lon[0] + 69.9632) < 0.001,
          (lat[0], lon[0]))
    g = geo_utm.grid_convergence_deg(420100.0, 4638400.0, EPSG)
    check("grid convergence at CACO-05: true north ~0.64 deg right of grid north", abs(g - 0.643) < 0.01, g)
    try:
        import pyproj  # noqa: F401
        lp, tp = geo_utm.utm_to_lonlat(E, N, EPSG, use_pyproj=True)
        check("pyproj and the series agree within 1e-8 deg", max(np.abs(lp - lon).max(), np.abs(tp - lat).max()) < 1e-8)
    except ImportError:
        print("  SKIP pyproj comparison (pyproj not installed; the series is what runs)")
    try:
        geo_utm.utm_zone(2249)
        check("a frame that is not UTM is refused", False)
    except ValueError:
        check("a frame that is not UTM is refused", True)


# ---------------------------------------------------------------------
# b-d. page, KMZ, no photo
# ---------------------------------------------------------------------

def test_page_kmz(tmp):
    print("b. the page over the aerial photo")
    d = Path(tmp) / "page"
    d.mkdir()
    stem = build(d)
    px, x0, ytop, w, h = 0.25, 419900.0, 4638800.0, 2400, 2800
    img = synthetic_photo(x0, ytop, px, w, h)
    bm = d / "basemap"
    bm.mkdir()
    write_geotiff_rgb(bm / "aerial_test.tif", img, x0, ytop, px)
    ph = dem_aerial.load_photo(bm / "aerial_test.tif")
    col, row = (FEATURE[0] - ph["x0"]) / ph["px"], (ph["ytop"] - FEATURE[1]) / ph["px"]
    r = np.argwhere((ph["rgb"][..., 0] == 255) & (ph["rgb"][..., 1] == 0))
    check("GeoTIFF read back: corner, pixel size, EPSG; the red square where it was planted",
          ph["x0"] == x0 and ph["ytop"] == ytop and ph["px"] == px and ph["epsg"] == EPSG
          and abs(r[:, 1].mean() + 0.5 - col) < 0.6 and abs(r[:, 0].mean() + 0.5 - row) < 0.6,
          (ph["x0"], ph["ytop"], ph["px"], ph["epsg"], r[:, 1].mean() + 0.5, col))

    d_ = dem_aerial.load_dem(stem)
    lines, note = dem_aerial.load_waterlines(d / "contour_points_ground.csv", d_["info"])
    frames = {ln["frame"] for ln in lines}
    check("waterlines of the window: the frame above the wave limit and the day-test's camera-day left out",
          len(lines) > 20 and not any(f.startswith(str(T0 + 5 * 4 * 3600)) for f in frames)
          and not any(ln["cam"] == "c1" and dem_from_contours.local_day(ln["epoch"])
                      == "2026-12-01" for ln in lines), (len(lines), note))
    eos = [str(d / "calibration" / f"CACO05_{c}_20251113_EO-CV.yaml") for c in ("c1", "c2")]
    page = d / "out" / "dem_intertidal_7day_dem_aerial.png"
    (d / "out").mkdir()
    cams = dem_aerial.load_cameras(eos)
    lay = dem_aerial.draw_page(d_, ph, lines, note, cams, page, "CACO05 Marconi Beach", EPSG)
    from PIL import Image
    size = Image.open(page).size if page.exists() else (0, 0)
    check("the page is drawn, ~1600 px wide (email size)", page.exists() and 1590 <= size[0] <= 1610, size)
    got = red_centroids(page)
    want = [expected_px(p, *FEATURE) for p in lay["panels"]]
    ok = len(got) == 2 and all(abs(g[0] - w_[0]) <= 1.0 and abs(g[1] - w_[1]) <= 1.0 for g, w_ in zip(got, want))
    check("the planted square at a known UTM point lands within 1 px of where the axes put it, on both maps",
          ok, (got, want))

    # the photo as fetch_aerial writes it: JPEG + world file + .json
    bm2 = d / "basemap2"
    src = dict(fetch_aerial.SOURCES[0])
    jp, rec = fetch_aerial.write_photo(bm2, src, img, x0, ytop, px, EPSG,
                                       {"request": "test", "flown": "April 2023"}, ["test"])
    ph2, why = dem_aerial.find_photo(bm2, EPSG)
    wf = (bm2 / rec["world_file"]).read_text().split()
    check("fetch_aerial's files: JPEG, world file (upper-left pixel centre), .json; placed the same",
          ph2 is not None and abs(ph2["x0"] - x0) < 1e-6 and abs(ph2["ytop"] - ytop) < 1e-6
          and abs(float(wf[4]) - (x0 + px / 2)) < 1e-6 and abs(float(wf[5]) - (ytop - px / 2)) < 1e-6
          and rec["epsg"] == EPSG and rec["year"] == 2023, (why, wf[4:], rec.get("epsg")))
    page2 = d / "out" / "jpeg.png"
    lay2 = dem_aerial.draw_page(d_, ph2, lines, note, cams, page2, "CACO05 Marconi Beach", EPSG)
    got2 = red_centroids(page2)
    want2 = [expected_px(p, *FEATURE) for p in lay2["panels"]]
    check("... and the square lands within 1 px from the JPEG too",
          len(got2) == 2 and all(abs(g[0] - w_[0]) <= 1.0 and abs(g[1] - w_[1]) <= 1.0
                                 for g, w_ in zip(got2, want2)), (got2, want2))

    rc, out = run_main(dem_aerial.main, [str(stem), "--basemap", str(bm2), "--eo", eos[0], "--eo", eos[1]])
    pg, kz = Path(str(stem) + "_dem_aerial.png"), Path(str(stem) + "_dem.kmz")
    check("dem_aerial.py <stem>: exit 0, page and KMZ beside the stem, no .part left",
          rc == 0 and pg.exists() and kz.exists() and not list(d.glob("*.part")), out[-400:])
    txt = out
    check("its caption names the photo and its year (the .json's)", "MassGIS 2023 orthophoto" in txt, txt[-300:])

    print("c. the Google Earth file (KMZ)")
    z = zipfile.ZipFile(str(kz))
    names = z.namelist()
    check("a valid zip, doc.kml first, the DEM picture and the legend in it",
          z.testzip() is None and names[0] == "doc.kml" and {"dem.png", "legend.png"} <= set(names), names)
    root = ET.fromstring(z.read("doc.kml"))
    ns = {"k": "http://www.opengis.net/kml/2.2", "gx": "http://www.google.com/kml/ext/2.2"}
    quad = root.find(".//k:GroundOverlay/gx:LatLonQuad/k:coordinates", ns)
    check("valid KML with a GroundOverlay placed by gx:LatLonQuad, clamped to the ground",
          quad is not None and root.find(".//k:GroundOverlay/k:altitudeMode", ns).text == "clampToGround")
    ll = np.array([[float(v) for v in p.split(",")] for p in quad.text.split()])
    E, N = geo_utm.lonlat_to_utm(ll[:, 0], ll[:, 1], EPSG)
    ext = dem_aerial.data_extent(d_)
    fin = np.isfinite(d_["dem"])
    want = np.array([[ext[0], ext[2]], [ext[1], ext[2]], [ext[1], ext[3]], [ext[0], ext[3]]])
    # the overlay spans the cells with a value (data_extent also takes cells with a count: the same here)
    err = np.hypot(E - want[:, 0], N - want[:, 1]).max()
    check("each corner (LL, LR, UR, UL) back in UTM within 0.5 m of the DEM's corners", err < 0.5, err)
    from PIL import Image
    im = Image.open(io.BytesIO(z.read("dem.png")))
    a = np.asarray(im)
    check("dem.png is RGBA, see-through where the DEM has no value, opaque-ish where it has one",
          im.mode == "RGBA" and (a[..., 3] == 0).any() and (a[..., 3] > 150).any()
          and abs((a[..., 3] > 0).mean() - fin[fin.any(axis=1)][:, fin.any(axis=0)].mean()) < 0.01,
          (im.mode, (a[..., 3] > 0).mean()))
    ls = root.findall(".//k:LineString", ns)
    check("contours and waterlines as LineStrings clamped to the ground",
          len(ls) > 20 and all(x.find("k:altitudeMode", ns).text == "clampToGround" for x in ls), len(ls))
    folders = [f.find("k:name", ns).text for f in root.findall(".//k:Folder", ns)]
    check("folders: contours, waterlines (off at first), cameras; a legend ScreenOverlay",
          any(f.startswith("Contours") for f in folders) and any(f.startswith("Waterlines") for f in folders)
          and root.find(".//k:ScreenOverlay/k:Icon/k:href", ns).text == "legend.png", folders)
    ids = {st.get("id") for st in root.findall(".//k:Style", ns)}
    urls = {u.text.lstrip("#") for u in root.findall(".//k:styleUrl", ns)}
    check("every styleUrl names a Style; the ids are XML names (no '+', no leading digit)",
          urls and urls <= ids and all(re.match(r"^[A-Za-z_][\w.-]*$", i) for i in ids), (urls - ids, ids))
    desc = root.find("k:Document/k:description", ns).text
    check("the description gives the dates and the datum note", "29 Nov" in desc and "5 Dec 2026" in desc
          and "WGS 84" in desc, desc[:200])
    check("under a few MB", kz.stat().st_size < 3e6, kz.stat().st_size)

    print("d. no photo")
    pg.write_bytes(b"old")
    for p in (pg, kz):
        p.unlink()
    rc, out = run_main(dem_aerial.main, [str(stem), "--basemap", str(d / "none"), "--eo", eos[0]])
    check("exit 5, no page, a NOTE naming fetch_aerial.py, the KMZ still written",
          rc == dem_aerial.EXIT_NO_PHOTO and not pg.exists() and kz.exists() and "fetch_aerial.py" in out
          and "NOTE: aerial page NOT drawn" in out, out[-300:])
    bm3 = d / "basemap3"
    fetch_aerial.write_photo(bm3, src, img, x0, ytop, px, 32619, {"request": "test"}, ["test"])
    kz.unlink()
    rc, out = run_main(dem_aerial.main, [str(stem), "--basemap", str(bm3)])
    check("a photo in another frame is no photo (exit 5, the reason printed)",
          rc == dem_aerial.EXIT_NO_PHOTO and "EPSG:32619" in out and not pg.exists(), out[-300:])
    rc, out = run_main(dem_aerial.main, [str(d / "missing")])
    check("no grids: exit 1, an ERROR", rc == 1 and "ERROR" in out, out)


# ---------------------------------------------------------------------
# e. the fetch, network stood in for
# ---------------------------------------------------------------------

class FakeNet:
    """Stands in for fetch_aerial.http_get: Web Mercator tiles of a synthetic photo, or an exportImage."""

    def __init__(self, tiles=True, image=True, level=19):
        self.tiles, self.image, self.level = tiles, image, level
        self.calls = []
        self.origin = (-20037508.342787, 20037508.342787)
        self.res0 = 156543.03392800014

    def res(self, lvl):
        return self.res0 / 2 ** lvl

    def tile(self, lvl, row, col):
        from PIL import Image
        r = self.res(lvl)
        xs = self.origin[0] + (col * 256 + np.arange(256) + 0.5) * r
        ys = self.origin[1] - (row * 256 + np.arange(256) + 0.5) * r
        MX, MY = np.meshgrid(xs, ys)
        lon = np.degrees(MX / 6378137.0)
        lat = np.degrees(2 * np.arctan(np.exp(MY / 6378137.0)) - np.pi / 2)
        E, N = geo_utm.lonlat_to_utm(lon, lat, EPSG)
        img = np.full((256, 256, 3), 200, np.uint8)
        img[(np.abs(E - FEATURE[0]) <= 1.5) & (np.abs(N - FEATURE[1]) <= 1.5)] = (255, 0, 0)
        buf = io.BytesIO()
        Image.fromarray(img).save(buf, "PNG")
        return buf.getvalue()

    def __call__(self, url, timeout=None):
        self.calls.append(url)
        if url.startswith(fetch_aerial.MASSGIS_TILES.split("{")[0]):
            if not self.tiles or "orthos2023" not in url:
                e = fetch_aerial.FetchError("HTTP 404")
                e.code = 404
                raise e
            if url.endswith("?f=json"):
                lods = [{"level": l, "resolution": self.res(l), "scale": 0} for l in range(0, 21)]
                return json.dumps({"tileInfo": {"rows": 256, "cols": 256,
                                                "origin": {"x": self.origin[0], "y": self.origin[1]},
                                                "spatialReference": {"wkid": 102100, "latestWkid": 3857},
                                                "lods": lods, "format": "PNG"},
                                   "copyrightText": "MassGIS",
                                   "serviceDescription": "Imagery flown in April 2023, 15 cm."}).encode()
            m = re.search(r"/tile/(\d+)/(\d+)/(\d+)$", url)
            return self.tile(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if "nationalmap.gov" in url and self.image:
            if url.endswith("?f=json"):
                return json.dumps({"bandCount": 4, "copyrightText": "USDA"}).encode()
            if "/exportImage?" in url:
                q = dict(x.split("=", 1) for x in url.split("?", 1)[1].split("&"))
                from urllib.parse import unquote
                b = [float(v) for v in unquote(q["bbox"]).split(",")]
                w, h = [int(v) for v in unquote(q["size"]).split(",")]
                self.size = (w, h)
                return json.dumps({"href": "https://imagery.nationalmap.gov/x/img.jpg", "width": w, "height": h,
                                   "extent": {"xmin": b[0], "ymin": b[1], "xmax": b[2], "ymax": b[3],
                                              "spatialReference": {"wkid": int(q["imageSR"])}}}).encode()
            if "/query?" in url:
                return json.dumps({"features": [{"attributes": {"Year": 2023, "AcquisitionDate": 1690000000000}}]}).encode()
            if url.endswith("img.jpg"):
                from PIL import Image
                buf = io.BytesIO()
                Image.fromarray(np.full((self.size[1], self.size[0], 3), 120, np.uint8)).save(buf, "JPEG")
                return buf.getvalue()
        raise fetch_aerial.FetchError("network unreachable (test)")


def test_fetch(tmp):
    print("e. the photo fetch (fetch_aerial.py), network stood in for")
    d = Path(tmp) / "fetch"
    d.mkdir()
    stem = build(d, n_frames=6)
    eos = [str(d / "calibration" / f"CACO05_{c}_20251113_EO-CV.yaml") for c in ("c1", "c2")]
    real = fetch_aerial.http_get
    try:
        net = FakeNet()
        fetch_aerial.http_get = net
        bb = "420000,4638420,420100,4638540"
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm"), "--bbox", bb, "--pixel", "0.25"])
        rec = json.loads((d / "bm" / "aerial_massgis_2023.json").read_text()) if rc == 0 else {}
        check("MassGIS 2023 tiles: exit 0, the photo, its world file, its .json", rc == 0
              and (d / "bm" / "aerial_massgis_2023.jpg").exists() and (d / "bm" / "aerial_massgis_2023.jgw").exists(),
              out[-400:])
        check("the .json: source, year, flown, service URL, licence, bbox, frame, pixel size, fetched_utc",
              rec.get("source") == "massgis_2023" and rec.get("year") == 2023 and rec.get("flown") == "April 2023"
              and rec.get("service_url", "").endswith("/orthos2023/MapServer") and "MassGIS" in rec.get("licence", "")
              and rec.get("bbox") == [420000.0, 4638420.0, 420100.0, 4638540.0] and rec.get("epsg") == EPSG
              and rec.get("pixel_m") == 0.25 and rec.get("fetched_utc"), rec)
        ph, _ = dem_aerial.find_photo(d / "bm", EPSG)
        a = ph["rgb"].astype(int)
        m = (a[..., 0] > 170) & (a[..., 1] < 90) & (a[..., 2] < 90)
        ys, xs = np.nonzero(m)
        cE = ph["x0"] + (xs.mean() + 0.5) * ph["px"]
        cN = ph["ytop"] - (ys.mean() + 0.5) * ph["px"]
        err = np.hypot(cE - FEATURE[0], cN - FEATURE[1]) / ph["px"]
        check("a mark at a known UTM point on the Web Mercator tiles lands on the UTM clip within 1 px",
              m.any() and err <= 1.0, (cE, cN, err))
        sent = [u for u in net.calls]
        check("only the service URLs with tile numbers or a bounding box are requested",
              all(re.match(r"^https://tiles\.arcgis\.com/tiles/hGdibHYSPO59RG1h/arcgis/rest/services/\w+/MapServer"
                           r"(\?f=json|/tile/\d+/\d+/\d+)$", u) for u in sent), sent[:3])
        check("the User-Agent is generic", fetch_aerial.USER_AGENT.startswith("coastal-camera-basemap/")
              and "@" not in fetch_aerial.USER_AGENT)
        n = len(net.calls)
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm"), "--bbox", bb])
        check("a photo there: not fetched again (exit 0, no request, says --refresh)",
              rc == 0 and len(net.calls) == n and "not fetched again" in out, out[-300:])
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm"), "--bbox", "419000,4638000,420500,4639000"])
        check("... even when it does not cover a larger area (a NOTE says so)",
              rc == 0 and len(net.calls) == n and "does not cover" in out, out[-300:])
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm"), "--bbox", bb, "--refresh"])
        check("--refresh fetches again", rc == 0 and len(net.calls) > n, out[-200:])

        net = FakeNet(tiles=False)
        fetch_aerial.http_get = net
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm2"), "--stem", str(stem), "--eo", eos[0],
                                               "--eo", eos[1]])
        rec = json.loads((d / "bm2" / "aerial_naip.json").read_text()) if rc == 0 else {}
        ex = [u for u in net.calls if "/exportImage?" in u]
        check("MassGIS answering nothing: NAIP's exportImage in the DEM's frame (EPSG 6348), year from its "
              "catalogue, natural colour bands", rc == 0 and rec.get("source") == "naip" and rec.get("year") == 2023
              and ex and "imageSR=6348" in ex[0] and "bandIds=0%2C1%2C2" in ex[0], (out[-300:], ex[:1]))
        de = fetch_aerial.dem_extent(stem)
        b = rec.get("bbox", [0, 0, 0, 0])
        check("the area: the DEM's cells and the cameras plus 80 m",
              b[0] <= min(de[0], CAM[0]) - 79 and b[2] >= de[2] + 79 and b[1] <= min(de[1], CAM[1]) - 79
              and b[3] >= de[3] + 79, (b, de))

        fetch_aerial.http_get = FakeNet(tiles=False, image=False)
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm3"), "--bbox", bb])
        check("nothing answering (no network): exit 2, the reason for each source, what still works",
              rc == 2 and out.count("network unreachable") >= 4 and "Nothing else depends on it" in out
              and not (d / "bm3").exists() or not list((d / "bm3").glob("*.json")), out[-500:])
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm4"), "--bbox", bb, "--dry-run"])
        check("--dry-run lists the services and fetches nothing", rc == 0 and "dry run" in out
              and "orthos2023" in out and "USGSNAIPImagery" in out, out)
    finally:
        fetch_aerial.http_get = real


# ---------------------------------------------------------------------
# f. the cron
# ---------------------------------------------------------------------

def function_text(name):
    m = re.search(r"^%s\(\) \{\n.*?^\}\n" % re.escape(name), CRON, re.S | re.M)
    return m.group(0) if m else ""


STUB = r'''import os, sys
args = sys.argv[1:]
out = args[args.index("--out-dir") + 1]
stem = os.path.basename(args[0])
mode = os.environ.get("AERIAL_MODE", "ok")
print("stub dem_aerial " + " ".join(a.replace(os.environ["T"], "/T") for a in args))
if mode == "fail":
    open(os.path.join(out, stem + "_dem_aerial.png"), "w").write("half")
    sys.exit(1)
open(os.path.join(out, stem + "_dem.kmz"), "w").write("kmz " + mode)
if mode == "nophoto":
    print("NOTE: aerial page NOT drawn: no aerial photo in basemap (run once: python3 fetch_aerial.py)")
    sys.exit(5)
open(os.path.join(out, stem + "_dem_aerial.png"), "w").write("png " + mode)
'''


def run_fn(base, stem, mode, real_base=None):
    script = (f'BASE="{real_base or base}"\nLOG="{base}/cron.log"\nGROUND="{base}/contour_points_ground.csv"\n'
              f'CAL="{base}/calibration"\nCAL_EO_C1="CACO05_c1_20251113_EO-CV.yaml"\n'
              f'CAL_EO_C2="CACO05_c2_20251113_EO-CV.yaml"\n'
              'log() { echo "LOG $*" >> "$LOG"; }\n' + function_text("dem_aerial") + f'dem_aerial "{stem}"\n')
    bindir = Path(base) / "bin"
    bindir.mkdir(exist_ok=True)
    if not (bindir / "python3").exists():
        (bindir / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        (bindir / "python3").chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}:{os.environ.get('PATH', '')}", AERIAL_MODE=mode, T=str(base))
    r = subprocess.run(["bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, env=env)
    log = (Path(base) / "cron.log").read_text() if (Path(base) / "cron.log").exists() else ""
    if (Path(base) / "cron.log").exists():
        (Path(base) / "cron.log").unlink()
    return r.returncode, r.stdout, log


def test_cron(tmp):
    print("f. the cron (dry): dem_aerial")
    fn = function_text("dem_aerial")
    check("the cron defines dem_aerial", bool(fn))
    calls = [m.start() for m in re.finditer(r"^\s*dem_aerial ", CRON, re.M)]
    win = CRON.find('if [ $win_rc -eq 0 ] || [ $win_rc -eq 3 ]; then')
    end = CRON.find("\n                    else", win)
    geo = CRON.find('dem_geotiff "${DEM_STEM}_${DEM_WINDOW_DAYS}day_dem.asc"')
    check("called once, on the 7-day DEM, after its GeoTIFF, inside the block run when its grids were written",
          len(calls) == 1 and win >= 0 and geo < calls[0] < end
          and 'dem_aerial "${DEM_STEM}_${DEM_WINDOW_DAYS}day"' in CRON[calls[0]:calls[0] + 120], (calls, win, end))
    check("it passes the ground file, basemap/, the live EO files by name, and a scratch --out-dir",
          '--contours "$GROUND"' in fn and '--basemap "$BASE/basemap"' in fn and '--eo "$CAL/$CAL_EO_C1"' in fn
          and '${CAL_EO_C2:+--eo "$CAL/$CAL_EO_C2"}' in fn and '--out-dir "$tmp"' in fn)
    base = Path(tmp) / "cron"
    base.mkdir()
    (base / "dem_aerial.py").write_text(STUB)
    stem = base / "dem_intertidal_7day"
    png, kmz = Path(str(stem) + "_dem_aerial.png"), Path(str(stem) + "_dem.kmz")
    rc, out, log = run_fn(base, stem, "ok")
    check("both files moved into place, logged, no scratch folder left",
          rc == 0 and png.read_text() == "png ok" and kmz.read_text() == "kmz ok"
          and "LOG aerial page written: dem_intertidal_7day_dem_aerial.png" in log
          and "LOG Google Earth file written: dem_intertidal_7day_dem.kmz" in log
          and not list(base.glob(".aerial.*")), (rc, out, log))
    rc, out, log = run_fn(base, stem, "nophoto")
    check("no photo: the old page removed, a WARNING naming fetch_aerial.py, the KMZ replaced",
          rc == 0 and not png.exists() and kmz.read_text() == "kmz nophoto"
          and re.search(r"LOG WARNING: aerial page NOT drawn: no aerial photo .*python3 fetch_aerial\.py", log)
          and not list(base.glob(".aerial.*")), (rc, log))
    run_fn(base, stem, "ok")
    rc, out, log = run_fn(base, stem, "fail")
    check("a failure: both old files removed (a half-written page never moved), WARNINGs, no scratch folder",
          rc == 0 and not png.exists() and not kmz.exists() and "LOG WARNING: aerial page NOT drawn" in log
          and "LOG WARNING: Google Earth file NOT written" in log and not list(base.glob(".aerial.*")), (rc, log))

    # once for real: the repository's dem_aerial.py on synthetic grids, no photo
    real = Path(tmp) / "cron_real"
    real.mkdir()
    stem = build(real, n_frames=6)
    rc, out, log = run_fn(real, stem, "x", real_base=HERE)
    check("the real dem_aerial.py from the cron's function: no photo -> the KMZ, a WARNING, no page",
          rc == 0 and Path(str(stem) + "_dem.kmz").exists() and not Path(str(stem) + "_dem_aerial.png").exists()
          and "LOG WARNING: aerial page NOT drawn: no aerial photo" in log, (rc, out, log))


def test_py38():
    print("g. Python 3.8 syntax")
    for f in ("geo_utm.py", "fetch_aerial.py", "dem_aerial.py", "test_dem_aerial.py"):
        try:
            ast.parse((HERE / f).read_text(), feature_version=(3, 8))
            check(f"{f} parses as Python 3.8", True)
        except SyntaxError as exc:
            check(f"{f} parses as Python 3.8", False, exc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", default=None, help="keep the temporary files in this folder")
    args = ap.parse_args()
    tmp = args.keep or tempfile.mkdtemp(prefix="test_dem_aerial_")
    Path(tmp).mkdir(parents=True, exist_ok=True)
    try:
        test_geo()
        test_page_kmz(tmp)
        test_fetch(tmp)
        test_cron(tmp)
        test_py38()
    finally:
        if not args.keep:
            shutil.rmtree(tmp, ignore_errors=True)
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        raise SystemExit(1)
    print("all aerial page tests passed")


if __name__ == "__main__":
    main()
