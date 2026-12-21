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
  b2. the panel titles: on a long, narrow north-south strip like CACO-05's
     (panels narrower than the one-line titles: the left title ran into the
     right one) each goes onto two lines, still at 11 pt, inside the page,
     above its own panel and within its width, below the subtitle, clear of
     the other title and panel; on a strip in between (a panel a little
     narrower than the left title, though the gap would hold it) the left
     title goes onto two lines too, not over the gap; a panel too narrow even
     for two lines gets the largest half-point size that fits, never below
     8 pt; on a wide strip both keep their one-line 11 pt form and the band
     above the panels is as before.
  c. the KMZ: a valid zip, doc.kml first, valid XML with a GroundOverlay
     (gx:LatLonQuad, dem.png RGBA, see-through where the DEM has no value),
     contour and waterline LineStrings clamped to the ground, a legend
     ScreenOverlay, the dates; each corner back to UTM within 0.5 m (in fact
     mm); under a few MB.
  d. no photo: exit 5, no page, a NOTE naming fetch_aerial.py, the KMZ still
     written; a photo in another frame, in latitude/longitude, that does not
     say its frame (unless --photo-epsg), or that does not overlap the DEM is
     no photo; a world file's frame from its .aux.xml; a PixelIsPoint GeoTIFF
     placed half a pixel over; the page failing is a WARNING (never ERROR) and
     the KMZ is still written.
  e. the fetch, with the network stood in for (fetch_aerial.http_get): the
     MassGIS tile path (a planted mark at a known UTM point on synthetic Web
     Mercator tiles lands on the right pixel of the UTM clip within 1 px), its
     .json (source, year, URL, licence, bbox, frame, pixel size), no second
     download while it is there, --refresh; MassGIS answering nothing ->
     NAIP's exportImage; nothing answering -> exit 2 with the reasons; only
     coordinates and a generic User-Agent are sent. The area: a camera far
     away on the same easting is not pulled in; EO lines with a '# comment'.
     The tile level for 0.2 m pixels (19 at 42 N) and a 720 m area within
     MAX_TILES; too many tiles -> a coarser level, not a failure; a tile that
     times out is asked for again; a service that keeps timing out -> "try
     again later" and the next source; a --refresh that falls back to NAIP
     moves the earlier MassGIS photo to basemap/old/ so the new one is used.
  f. the cron (dry): the dem_aerial function, taken from the cron's text, run
     by bash with a stand-in dem_aerial.py: called once, on the 7-day DEM,
     after its GeoTIFF, inside the block run when its grids were written;
     both files moved into place, no scratch folder left; no photo -> the old
     page removed, a WARNING naming fetch_aerial.py, the KMZ kept; a failure
     -> both removed, a WARNING; the page failing -> the KMZ still moved in;
     then once with the real dem_aerial.py (an empty basemap, whatever the
     repository's own basemap/ holds). dem_aerial_drop: called wherever the
     7-day DEM is not rebuilt; removes the old page and KMZ with a WARNING.
  g. Python 3.8 syntax of the new files.

STATION FILES. None are read: the EO files are written in the temporary
folder under their names, and every run is given them (--eo) and a basemap
folder of its own.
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


def write_geotiff_rgb(path, img, x0, ytop, px, epsg=EPSG, keys=None):
    """A north-up GeoTIFF; `keys` (GeoKey id -> value) replaces the default projected-EPSG directory."""
    from PIL import Image, TiffImagePlugin
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[33550] = (float(px), float(px), 0.0)
    ifd.tagtype[33550] = 12
    ifd[33922] = (0.0, 0.0, 0.0, float(x0), float(ytop), 0.0)
    ifd.tagtype[33922] = 12
    keys = keys if keys is not None else {1024: 1, 1025: 1, 3072: int(epsg)}
    gk = [1, 1, 0, len(keys)]
    for k in sorted(keys):
        gk += [k, 0, 1, int(keys[k])]
    ifd[34735] = tuple(gk)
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
    rc, out = run_main(dem_aerial.main, [str(stem), "--basemap", str(bm3), "--eo", eos[0]])
    check("a photo in another frame is no photo (exit 5, the reason printed)",
          rc == dem_aerial.EXIT_NO_PHOTO and "EPSG:32619" in out and not pg.exists(), out[-300:])
    rc, out = run_main(dem_aerial.main, [str(d / "missing")])
    check("no grids: exit 1, an ERROR", rc == 1 and "ERROR" in out, out)
    test_photo_frames(d, stem, img, x0, ytop, px, eos)
    test_page_failure(d, stem, bm2, eos)


def build_strip(d, ew_m, ns_m, n_lines=24):
    """A straight beach ew_m east-west by ns_m north-south (2 m cells, every cell with a value), falling to the sea
    across its short side (east for a north-south beach like CACO-05's, south for an east-west one): its grids and
    _info.json in folder d, and waterlines along it in memory, as load_waterlines gives them (no ground file, no EO
    file, no photo). -> (the DEM as load_dem gives it, lines)."""
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    cell, x0, y0 = 2.0, 420040.0, 4638200.0
    E, N = np.meshgrid(x0 + (np.arange(int(ew_m / cell)) + 0.5) * cell,
                       y0 + (np.arange(int(ns_m / cell)) + 0.5) * cell)
    north_south = ns_m > ew_m
    width, length = (ew_m, ns_m) if north_south else (ns_m, ew_m)
    s = (E - x0) if north_south else (y0 + ns_m - N)           # seaward, m
    a = (N - y0) if north_south else (E - x0)                  # alongshore, m
    dem = 2.2 - 3.4 * s / width + 0.15 * np.sin(a / 60.0)
    stem = d / "dem_intertidal_7day"
    write_asc(str(stem) + "_dem.asc", dem, x0, y0, cell)
    write_asc(str(stem) + "_spread.asc", np.full_like(dem, 0.2), x0, y0, cell)
    write_asc(str(stem) + "_count.asc", np.full_like(dem, 6.0), x0, y0, cell, nodata=0)
    Path(str(stem) + "_info.json").write_text(json.dumps(
        {"first_date": "2026-12-15", "last_date": "2026-12-21", "days": 7, "last_days": 7, "cell": cell}))
    lines = []
    for k in range(n_lines):
        z = 1.8 - 3.0 * ((k * 0.37) % 1.0)
        sl = (2.2 - z) / 3.4 * width
        av = np.linspace(0.05 * length, 0.95 * length, 80)
        xy = (np.column_stack([np.full_like(av, x0 + sl), y0 + av]) if north_south
              else np.column_stack([x0 + av, np.full_like(av, y0 + ns_m - sl)]))
        ep = T0 + k * 4 * 3600
        lines.append({"cam": "c1" if k % 2 == 0 else "c2", "frame": f"{ep}.CACO05.c{k % 2 + 1}.timex.jpg",
                      "epoch": ep, "z": float(z), "segs": [xy]})
    return dem_aerial.load_dem(stem), lines


def title_problems(lay):
    """What is wrong with the two panel titles as drawn (pixel boxes (x0, y0, x1, y1) from the top-left): [] when
    each is inside the page, starts at its own panel's left edge, sits above the panels and below the subtitle, and
    stays within its own panel's width (so the left one also stops before the right panel and title start)."""
    (ta, tb), (pa, pb) = [t["bbox_px"] for t in lay["titles"]], [p["bbox_px"] for p in lay["panels"]]
    W, H = lay["size_px"]
    sub = lay["subtitle_px"]
    bad = []
    for name, t, p in (("left", ta, pa), ("right", tb, pb)):
        if t[0] < 0 or t[1] < 0 or t[2] > W or t[3] > H:
            bad.append(f"{name} title outside the page {t}")
        if abs(t[0] - p[0]) > 1.0:
            bad.append(f"{name} title not at its panel's left edge {t} {p}")
        if t[3] > min(pa[1], pb[1]):
            bad.append(f"{name} title over the panels {t}")
        if t[1] <= sub[3]:
            bad.append(f"{name} title over the subtitle {t} {sub}")
        if t[2] > p[2] + 0.5:
            bad.append(f"the {name} title runs past its panel {t} {p}")
    if ta[2] >= pb[0] or ta[2] >= tb[0]:
        bad.append(f"the left title runs into the right panel or title {ta} {tb} {pb}")
    return bad


def test_panel_titles(tmp):
    print("b2. the panel titles fit their panels")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import dem_figure
    with plt.rc_context(dem_figure.PAGE_RC):
        f, measure = dem_aerial.text_measure(plt)
        one = [measure(t, dem_aerial.PANEL_TITLE_PT)[0] * dem_aerial.DPI for t in dem_aerial.PANEL_TITLES]
        # 1.5 in: the two lines fit at 9.5 pt but not at 10, so the size is a half point, the largest that fits
        t1, pt1, _ = dem_aerial.fit_panel_title(dem_aerial.PANEL_TITLES[0], 1.5, measure)
        w1 = measure(t1, pt1)[0]
        w1_up = measure(t1, pt1 + 0.5)[0]           # the next half point up, which must not fit
        t2, pt2, _ = dem_aerial.fit_panel_title(dem_aerial.PANEL_TITLES[0], 0.4, measure)
        plt.close(f)

    # CACO-05's 7-day DEM: a strip ~60 m wide and 500 m long, north-south (the 3:1 limit of the maps' shape)
    d_, lines = build_strip(Path(tmp) / "narrow", 60, 500)
    page = Path(tmp) / "narrow" / "dem_intertidal_7day_dem_aerial.png"
    lay = dem_aerial.draw_page(d_, None, lines, "", [], page, "CACO05 Marconi Beach", EPSG)
    (pa, pb), (ta, tb) = [p["bbox_px"] for p in lay["panels"]], lay["titles"]
    check("a CACO-05-like north-south strip: panels narrower than the one-line titles (the case that overlapped)",
          page.exists() and pb[2] - pb[0] < one[1] and pb[0] - pa[0] < one[0], (pa, pb, one))
    # two lines are enough on this strip, so the size stays 11 pt: a smaller size only when two lines still do not fit
    check("... each title on two lines, broken between words, still at 11 pt (two lines fit, so no smaller)",
          all(t["text"].count("\n") == 1 and t["text"].replace("\n", " ") == want
              and t["fontsize"] == dem_aerial.PANEL_TITLE_PT for t, want in zip((ta, tb), dem_aerial.PANEL_TITLES)),
          [(t["text"], t["fontsize"]) for t in (ta, tb)])
    bad = title_problems(lay)
    check("... inside the page, above its own panel, below the subtitle, clear of the other title and panel",
          not bad, bad)

    # a strip between the two (maps about 2.66:1, panels ~485 px wide): the panels are a little narrower than the
    # one-line left title (500 px on matplotlib 3.11, 504 px on 3.3), but the panel plus the gap less 0.1 in would
    # hold it, which is where it used to be allowed to run; it must still fit its own panel, not end a few pixels
    # before the right title (the two headings then read as one line)
    d_, lines = build_strip(Path(tmp) / "between", 94, 300)
    lay = dem_aerial.draw_page(d_, None, lines, "", [], Path(tmp) / "between" / "page.png", "CACO05 Marconi Beach",
                               EPSG)
    (pa, pb), (ta, tb) = [p["bbox_px"] for p in lay["panels"]], lay["titles"]
    gap_px = pb[0] - pa[2]
    check("a strip between narrow and wide (94 x 300 m): the left one-line title wider than its panel, narrower than"
          " the panel and the gap less 0.1 in; the right one fits",
          pa[2] - pa[0] < one[0] <= pa[2] - pa[0] + gap_px - 0.1 * dem_aerial.DPI and one[1] <= pb[2] - pb[0],
          (pa, pb, one))
    check("... the left title on two lines at 11 pt, the right one on one line at 11 pt",
          [(t["text"].count("\n"), t["text"].replace("\n", " "), t["fontsize"]) for t in (ta, tb)]
          == [(1, dem_aerial.PANEL_TITLES[0], dem_aerial.PANEL_TITLE_PT),
              (0, dem_aerial.PANEL_TITLES[1], dem_aerial.PANEL_TITLE_PT)],
          [(t["text"], t["fontsize"]) for t in (ta, tb)])
    bad = title_problems(lay)
    check("... each within its own panel, clear of the other title, the panels and the subtitle", not bad, bad)

    check("a panel too narrow even for two lines: those two lines smaller (half points) until they fit, the largest"
          " half point that does (11 pt and the next one up do not)",
          t1.count("\n") == 1 and 8 <= pt1 < 11 and w1 <= 1.5 < w1_up, (t1, pt1, w1, w1_up))
    check("... and never below 8 pt", t2.count("\n") == 1 and pt2 == dem_aerial.PANEL_TITLE_MIN_PT, (t2, pt2))

    # a wide beach (east-west): the titles fit, the page as it always was
    d_, lines = build_strip(Path(tmp) / "wide", 500, 60)
    lay = dem_aerial.draw_page(d_, None, lines, "", [], Path(tmp) / "wide" / "page.png", "CACO05 Marconi Beach",
                               EPSG)
    check("a wide strip: both titles keep their one-line 11 pt form",
          [(t["text"], t["fontsize"]) for t in lay["titles"]]
          == [(t, dem_aerial.PANEL_TITLE_PT) for t in dem_aerial.PANEL_TITLES],
          [(t["text"], t["fontsize"]) for t in lay["titles"]])
    # the boxes count from the top of the PNG, whose whole-pixel canvas is up to a pixel shorter than the figure
    # (draw_page), so the panel's top is 0.95 + 0.34 in down less that cut; a second title line would add ~25 px
    top = lay["panels"][0]["bbox_px"][1]
    check("... the band above the panels as before (0.34 in), the titles clear of everything",
          -1.0 < top - (0.95 + 0.34) * dem_aerial.DPI <= 0.01 and not title_problems(lay), (top, title_problems(lay)))


def no_photo_run(d, stem, eos, *extra):
    rc, out = run_main(dem_aerial.main, [str(stem), "--basemap", str(d / "none"), "--eo", eos[0], "--no-kmz"]
                       + list(extra))
    return rc, out


def test_photo_frames(d, stem, img, x0, ytop, px, eos):
    """The photo's frame must be known and the DEM's; it must overlap the DEM."""
    pg = Path(str(stem) + "_dem_aerial.png")
    fr = d / "frames"
    fr.mkdir()
    # a GeoTIFF in latitude/longitude (ModelTypeGeographic, GeographicTypeGeoKey 4326)
    write_geotiff_rgb(fr / "geo.tif", img, -69.97, 41.90, 1e-5, keys={1024: 2, 1025: 1, 2048: 4326})
    rc, out = no_photo_run(d, stem, eos, "--photo", str(fr / "geo.tif"))
    check("a GeoTIFF in latitude/longitude is no photo (exit 5, says so)",
          rc == dem_aerial.EXIT_NO_PHOTO and "latitude/longitude" in out and not pg.exists(), out[-300:])
    # a GeoTIFF with no projection key: its frame unknown -> no photo, unless --photo-epsg
    write_geotiff_rgb(fr / "nokey.tif", img, x0, ytop, px, keys={1025: 1})
    rc, out = no_photo_run(d, stem, eos, "--photo", str(fr / "nokey.tif"))
    check("a GeoTIFF that does not say its frame is no photo; the NOTE names --photo-epsg",
          rc == dem_aerial.EXIT_NO_PHOTO and "--photo-epsg" in out and not pg.exists(), out[-300:])
    rc, out = no_photo_run(d, stem, eos, "--photo", str(fr / "nokey.tif"), "--photo-epsg", str(EPSG))
    check("... and is used with --photo-epsg 6348", rc == 0 and pg.exists(), out[-300:])
    pg.unlink() if pg.exists() else None
    # a JPEG with a world file, no .json: the frame from its .aux.xml (MassGIS's own downloads: State Plane)
    from PIL import Image
    Image.fromarray(img).save(str(fr / "sp.jpg"), quality=90)
    (fr / "sp.jgw").write_text(f"{px}\n0\n0\n{-px}\n{x0 + px / 2}\n{ytop - px / 2}\n")
    (fr / "sp.jpg.aux.xml").write_text("<PAMDataset><SRS>EPSG:26986</SRS></PAMDataset>\n")
    rc, out = no_photo_run(d, stem, eos, "--photo", str(fr / "sp.jpg"))
    check("a world-file image whose .aux.xml says EPSG:26986 is no photo", rc == dem_aerial.EXIT_NO_PHOTO
          and "EPSG:26986" in out and not pg.exists(), out[-300:])
    wkt = ('PROJCS["NAD83(2011) / UTM zone 19N",GEOGCS["NAD83(2011)",AUTHORITY["EPSG","6318"]],'
           'UNIT["metre",1],AUTHORITY["EPSG","6348"]]')
    (fr / "sp.jpg.aux.xml").write_text("<PAMDataset><SRS>" + wkt.replace('"', "&quot;") + "</SRS></PAMDataset>\n")
    rc, out = no_photo_run(d, stem, eos, "--photo", str(fr / "sp.jpg"))
    check("... one whose .aux.xml WKT ends AUTHORITY[EPSG, 6348] is used", rc == 0 and pg.exists(), out[-300:])
    pg.unlink() if pg.exists() else None
    (fr / "sp.jpg.aux.xml").unlink()
    rc, out = no_photo_run(d, stem, eos, "--photo", str(fr / "sp.jpg"))
    check("... and one with no frame at all is no photo", rc == dem_aerial.EXIT_NO_PHOTO and not pg.exists(),
          out[-300:])
    # a photo in the right frame, 5 km away from the DEM
    write_geotiff_rgb(fr / "far.tif", img, x0 + 5000, ytop, px)
    rc, out = no_photo_run(d, stem, eos, "--photo", str(fr / "far.tif"))
    check("a photo that does not overlap the DEM is no photo (not a plain grey page naming it)",
          rc == dem_aerial.EXIT_NO_PHOTO and "does not overlap" in out and not pg.exists(), out[-300:])
    # PixelIsPoint: the tie point is the upper-left pixel's centre
    write_geotiff_rgb(fr / "point.tif", img, x0 + px / 2, ytop - px / 2, px, keys={1024: 1, 1025: 2, 3072: EPSG})
    ph = dem_aerial.load_photo(fr / "point.tif")
    check("a PixelIsPoint GeoTIFF is placed by its corner (tie - half a pixel)",
          abs(ph["x0"] - x0) < 1e-6 and abs(ph["ytop"] - ytop) < 1e-6 and ph["epsg"] == EPSG,
          (ph["x0"] - x0, ph["ytop"] - ytop))
    d_ = dem_aerial.load_dem(stem)
    ph2 = dem_aerial.load_photo(fr / "nokey.tif", EPSG)
    _, _, caps = dem_aerial.page_text(d_, ph2, [], "", [], "X", EPSG, None, 0.64, True)
    check("the page's caption says the lines may sit a metre or so off the photo", "a metre or so" in caps[0],
          caps[0])


def test_page_failure(d, stem, bm2, eos):
    """The page failing: a WARNING (station_status reads ERROR as ALERT), exit 1, the KMZ still written."""
    pg, kz = Path(str(stem) + "_dem_aerial.png"), Path(str(stem) + "_dem.kmz")
    for p in (pg, kz):
        if p.exists():
            p.unlink()
    real = dem_aerial.draw_page

    def boom(*a, **k):
        raise RuntimeError("test: the page fails")
    dem_aerial.draw_page = boom
    try:
        rc, out = run_main(dem_aerial.main, [str(stem), "--basemap", str(bm2), "--eo", eos[0], "--eo", eos[1]])
    finally:
        dem_aerial.draw_page = real
    check("the page failing: exit 1, a WARNING and no ERROR line, the KMZ still written",
          rc == 1 and "WARNING: aerial page NOT drawn" in out and "ERROR" not in out and kz.exists()
          and not pg.exists(), out[-400:])


# ---------------------------------------------------------------------
# e. the fetch, network stood in for
# ---------------------------------------------------------------------

class FakeNet:
    """Stands in for fetch_aerial.http_get: Web Mercator tiles of a synthetic photo, or an exportImage."""

    def __init__(self, tiles=True, image=True, level=19, flaky=None, dead=False, tile_404=False):
        self.tiles, self.image, self.level = tiles, image, level
        self.flaky = dict(flaky or {})     # tile (row, col) -> times it times out before it answers; -1 always
        self.dead, self.tile_404 = dead, tile_404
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
            lvl, row, col = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if self.tile_404:
                e = fetch_aerial.FetchError("HTTP 404")
                e.code = 404
                raise e
            if self.dead or self.flaky.get((row, col), 0) != 0:
                if self.flaky.get((row, col), 0) > 0:
                    self.flaky[(row, col)] -= 1
                e = fetch_aerial.FetchError("tiles.arcgis.com: timed out (test)")
                e.transient = True
                raise e
            return self.tile(lvl, row, col)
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

        def offline(url, timeout=None):                # as urllib fails with no network: transient, no code
            e = fetch_aerial.FetchError(f"{url.split('/')[2]}: network unreachable (test)")
            e.transient = True
            raise e
        fetch_aerial.http_get = offline
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm3"), "--bbox", bb])
        check("nothing answering (no network): exit 2, the reason for each source, what still works",
              rc == 2 and out.count("network unreachable") >= 4 and "Nothing else depends on it" in out
              and (not (d / "bm3").exists() or not list((d / "bm3").glob("*.json"))), out[-500:])
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm4"), "--bbox", bb, "--dry-run"])
        check("--dry-run lists the services and fetches nothing", rc == 0 and "dry run" in out
              and "orthos2023" in out and "USGSNAIPImagery" in out, out)
        test_fetch_more(d, stem, eos, bb)
    finally:
        fetch_aerial.http_get = real


def red_error_px(folder):
    ph, _ = dem_aerial.find_photo(folder, EPSG)
    a = ph["rgb"].astype(int)
    m = (a[..., 0] > 170) & (a[..., 1] < 90) & (a[..., 2] < 90)
    ys, xs = np.nonzero(m)
    if not len(xs):
        return 99.0, ph
    cE = ph["x0"] + (xs.mean() + 0.5) * ph["px"]
    cN = ph["ytop"] - (ys.mean() + 0.5) * ph["px"]
    return float(np.hypot(cE - FEATURE[0], cN - FEATURE[1]) / ph["px"]), ph


def test_fetch_more(d, stem, eos, bb):
    # the area: only this site's cameras (both offsets small, not either)
    far = d / "far_EO.yaml"
    far.write_text(f"x: {CAM[0]}\ny: {CAM[1] + 40000}\nz: 10\n")
    near = d / "near_EO.yaml"
    near.write_text(f"x: {CAM[0] - 30}   # easting, m\ny: {CAM[1] - 40}  # northing\n# a comment line\nz: 10\n")
    box, used = fetch_aerial.area([str(stem)], [str(far), str(near)], 80.0)
    de = fetch_aerial.dem_extent(stem)
    check("the area: a camera 40 km away on the same easting is not pulled in; one 50 m off is",
          box[3] - box[1] < 1000 and abs(box[0] - (min(de[0], CAM[0] - 30) - 80)) < 1e-6
          and abs(box[1] - (min(de[1], CAM[1] - 40) - 80)) < 1e-6, box)
    v = fetch_aerial.read_eo(near)
    check("EO lines with a trailing '# comment' are read (georectify.py's rule)",
          v and v["x"] == CAM[0] - 30 and v["y"] == CAM[1] - 40, v)

    waits = fetch_aerial.RETRY_WAIT_S
    fetch_aerial.RETRY_WAIT_S = (0.0, 0.0)
    try:
        # the tile level for 0.2 m pixels, and a 720 m area within MAX_TILES (tiles all 404: nothing resampled)
        net = FakeNet(tile_404=True)
        fetch_aerial.http_get = net
        cx, cy = CAM
        big = f"{cx - 360},{cy - 360},{cx + 360},{cy + 360}"
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm5"), "--bbox", big, "--source", "massgis_2023"])
        m = re.search(r"level (\d+) \(([\d.]+) m on the ground\), (\d+) tiles", out)
        check("0.2 m pixels at 42 N: tile level 19 (0.22 m), a 720 x 720 m area within MAX_TILES",
              m and int(m.group(1)) == 19 and int(m.group(3)) <= fetch_aerial.MAX_TILES
              and "more than" not in out, out[-400:])
        # too many tiles: a coarser level and larger pixels, not a failure
        mt = fetch_aerial.MAX_TILES
        fetch_aerial.MAX_TILES = 4
        try:
            fetch_aerial.http_get = FakeNet()
            rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm6"), "--bbox", bb, "--pixel", "0.25"])
        finally:
            fetch_aerial.MAX_TILES = mt
        j6 = d / "bm6" / "aerial_massgis_2023.json"
        rec = json.loads(j6.read_text()) if j6.exists() else {}
        err, ph = red_error_px(d / "bm6") if rec else (99.0, None)
        check("more tiles than MAX_TILES: a coarser level, larger pixels, MassGIS still used, the mark within 1 px",
              rc == 0 and rec.get("tile_level", 99) < 19 and rec.get("pixel_m", 0) > 0.25 and rec.get("tiles", 99) <= 4
              and err <= 1.0, (out[-400:], rec.get("tile_level"), rec.get("pixel_m"), err))
        # a tile that times out twice is asked for again and arrives
        probe = FakeNet()
        fetch_aerial.http_get = probe
        run_main(fetch_aerial.main, ["--dir", str(d / "bm_probe"), "--bbox", bb, "--pixel", "0.25"])
        tl = [tuple(int(x) for x in re.search(r"/tile/\d+/(\d+)/(\d+)$", u).groups())
              for u in probe.calls if "/tile/" in u]
        mid = tl[len(tl) // 2]
        net = FakeNet(flaky={mid: 2})
        fetch_aerial.http_get = net
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm7"), "--bbox", bb, "--pixel", "0.25"])
        j = d / "bm7" / "aerial_massgis_2023.json"
        rec = json.loads(j.read_text()) if j.exists() else {}
        n_mid = sum(1 for u in net.calls if u.endswith(f"/{mid[0]}/{mid[1]}"))
        check("a tile that times out twice is asked for again (3 tries) and the MassGIS photo is whole",
              rc == 0 and rec.get("source") == "massgis_2023" and n_mid == 3 and rec.get("tiles_failed") == 0
              and rec.get("covered_share") == 1.0, (out[-300:], n_mid, rec.get("tiles_failed")))
        # a tile that never answers: counted as failed (a NOTE), the photo kept when it still covers the area
        net = FakeNet(flaky={tl[0]: -1})
        fetch_aerial.http_get = net
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm8"), "--bbox", bb, "--pixel", "0.25"])
        j = d / "bm8" / "aerial_massgis_2023.json"
        rec = json.loads(j.read_text()) if j.exists() else {}
        check("a tile that never answers: a NOTE, counted (tiles_failed 1), not a reason to drop MassGIS",
              "NOTE: 1 tile(s) failed to download" in out and (rc == 0 and rec.get("tiles_failed") == 1
                                                               or "try again later" in out), out[-400:])
        # the service timing out on every tile: stops asking, says try later, the next source is used
        net = FakeNet(dead=True)
        fetch_aerial.http_get = net
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm9"), "--bbox", bb, "--pixel", "0.25"])
        n_tiles = sum(1 for u in net.calls if "/tile/" in u)
        check("every tile timing out: stops after 5 tiles (x 3 tries), says try again later, NAIP used",
              rc == 0 and "try again later" in out and n_tiles == 5 * fetch_aerial.TILE_TRIES
              and (d / "bm9" / "aerial_naip.json").exists(), (out[-400:], n_tiles))
        # --refresh that falls back to NAIP: the earlier MassGIS photo moved to old/, the new one used
        fetch_aerial.http_get = FakeNet(tiles=False)
        rc, out = run_main(fetch_aerial.main, ["--dir", str(d / "bm"), "--bbox", bb, "--refresh"])
        ph, _ = dem_aerial.find_photo(d / "bm", EPSG)
        check("--refresh falling back to NAIP: the earlier MassGIS photo moved to old/, the NAIP one used",
              rc == 0 and ph is not None and ph["rec"].get("source") == "naip"
              and (d / "bm" / "old" / "aerial_massgis_2023.json").exists()
              and (d / "bm" / "old" / "aerial_massgis_2023.jpg").exists()
              and not list((d / "bm").glob("aerial_massgis_2023.*")), (out[-300:], ph and ph["rec"].get("source")))
    finally:
        fetch_aerial.RETRY_WAIT_S = waits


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
if mode == "pagefail":
    print("WARNING: aerial page NOT drawn (test)")
    sys.exit(1)
if mode == "nophoto":
    print("NOTE: aerial page NOT drawn: no aerial photo in basemap (run once: python3 fetch_aerial.py)")
    sys.exit(5)
open(os.path.join(out, stem + "_dem_aerial.png"), "w").write("png " + mode)
'''


def run_fn(base, stem, mode, real_base=None, call=None, extra=""):
    """Runs the cron's dem_aerial (or `call`, with the cron's dem_aerial_drop) in bash. With real_base (the
    repository), the real dem_aerial.py runs, given an empty basemap folder of the test's own instead of
    $BASE/basemap: on the NUC the repository's basemap/ holds the fetched photo."""
    fn = function_text("dem_aerial") + function_text("dem_aerial_drop")
    if real_base:
        empty = Path(base) / "empty_basemap"
        empty.mkdir(exist_ok=True)
        assert fn.count('--basemap "$BASE/basemap"') == 1
        fn = fn.replace('--basemap "$BASE/basemap"', f'--basemap "{empty}"')
    script = (f'BASE="{real_base or base}"\nLOG="{base}/cron.log"\nGROUND="{base}/contour_points_ground.csv"\n'
              f'CAL="{base}/calibration"\nCAL_EO_C1="CACO05_c1_20251113_EO-CV.yaml"\n'
              f'CAL_EO_C2="CACO05_c2_20251113_EO-CV.yaml"\n' + extra +
              'log() { echo "LOG $*" >> "$LOG"; }\n' + fn + (call or f'dem_aerial "{stem}"') + "\n")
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
    check("no photo: the old page removed, a WARNING naming fetch_aerial.py (and --refresh), the KMZ replaced",
          rc == 0 and not png.exists() and kmz.read_text() == "kmz nophoto"
          and re.search(r"LOG WARNING: aerial page NOT drawn: no usable aerial photo .*see the NOTE above.*"
                        r"python3 fetch_aerial\.py, with --refresh", log)
          and not list(base.glob(".aerial.*")), (rc, log))
    run_fn(base, stem, "ok")
    rc, out, log = run_fn(base, stem, "fail")
    check("a failure: both old files removed (a half-written page never moved), WARNINGs, no scratch folder",
          rc == 0 and not png.exists() and not kmz.exists() and "LOG WARNING: aerial page NOT drawn" in log
          and "LOG WARNING: Google Earth file NOT written" in log and not list(base.glob(".aerial.*")), (rc, log))
    run_fn(base, stem, "ok")
    rc, out, log = run_fn(base, stem, "pagefail")
    check("the page failing (exit 1, the KMZ written): the old page removed, the new KMZ moved in",
          rc == 0 and not png.exists() and kmz.exists() and kmz.read_text() == "kmz pagefail"
          and "LOG WARNING: aerial page NOT drawn"
          in log and "LOG Google Earth file written" in log and not list(base.glob(".aerial.*")), (rc, log))

    # the 7-day DEM not rebuilt: dem_aerial_drop, wherever that happens
    drop = function_text("dem_aerial_drop")
    check("the cron defines dem_aerial_drop", bool(drop))
    i6 = CRON.find('if [ "$DEM_ENABLE" != "1" ]; then')
    spots = [
        ("DEM stage disabled", 'log "DEM stage disabled (DEM_ENABLE=$DEM_ENABLE)"'),
        ("no calibration", 'log "ERROR: calibration not found in $CAL -- skipping georectification and DEM."'),
        ("georectification failed", 'log "ERROR: georectification failed -- DEM not rebuilt."'),
        ("no waterline points", 'log "WARNING: window DEM not built: no waterline points left'),
        ("its build failed", 'log "WARNING: window DEM build failed (see above)"'),
    ]
    missing = []
    for why, anchor in spots:
        k = CRON.find(anchor, i6)
        nxt = CRON[k:CRON.find("\n", CRON.find("\n", k) + 1)]
        if k < 0 or f'dem_aerial_drop "{why}"' not in nxt:
            missing.append(why)
    check("dem_aerial_drop runs wherever the 7-day DEM is not rebuilt (disabled, no calibration, georectification "
          "failed, no points, build failed)", not missing and len(re.findall(r"^\s*dem_aerial_drop ", CRON, re.M)) == 5,
          missing)
    run_fn(base, stem, "ok")
    ext = f'DEM_STEM="{base}/dem_intertidal"\nDEM_WINDOW_DAYS=7\n'
    rc, out, log = run_fn(base, stem, "ok", call='dem_aerial_drop "no waterline points"', extra=ext)
    check("dem_aerial_drop: the old page and KMZ removed, a WARNING naming both",
          rc == 0 and not png.exists() and not kmz.exists() and "LOG WARNING: the 7-day DEM was not rebuilt (no "
          "waterline points): removed the older dem_intertidal_7day_dem_aerial.png dem_intertidal_7day_dem.kmz" in log,
          (rc, out, log))
    rc, out, log = run_fn(base, stem, "ok", call='dem_aerial_drop "x"', extra=ext)
    check("... nothing there: nothing logged (no WARNING on every run)", rc == 0 and log == "", (rc, out, log))
    rc, out, log = run_fn(base, stem, "ok", call='set -u; dem_aerial_drop "x"',
                          extra=f'DEM_STEM="{base}/dem_intertidal"\nDEM_WINDOW_DAYS=""\n')
    check("... no window DEM configured: nothing done", rc == 0 and log == "", (rc, out, log))

    # once for real: the repository's dem_aerial.py on synthetic grids, no photo
    real = Path(tmp) / "cron_real"
    real.mkdir()
    stem = build(real, n_frames=6)
    rc, out, log = run_fn(real, stem, "x", real_base=HERE)
    check("the real dem_aerial.py from the cron's function: no photo -> the KMZ, a WARNING, no page",
          rc == 0 and Path(str(stem) + "_dem.kmz").exists() and not Path(str(stem) + "_dem_aerial.png").exists()
          and "LOG WARNING: aerial page NOT drawn: no usable aerial photo" in log, (rc, out, log))
    check("... and no ERROR line from it (station_status.py reads ERROR as ALERT)", "ERROR" not in log, log)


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
        test_panel_titles(tmp)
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
