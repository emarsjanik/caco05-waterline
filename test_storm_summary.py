#!/usr/bin/env python3
"""
Tests For The Storm Summary Page (storm_summary.py)
=====================================================
Plain python3 (no pytest needed on the station; no network):

    python3 test_storm_summary.py [--keep DIR] [--render DIR]

--render DIR also draws the look-at-it pages (erosion, accretion, no photo, a caution banner, no waves, the post3
first look, a deep cut into a few % of the beach, a narrow view, the real-like 450 m strip with and without a photo,
and with a narrow sea) into DIR, for a person to read before a change is committed.

WHAT.
  a. the numbers: the volumes, areas, cell counts and share equal storm_watch.change_numbers' on the same grids
     (a real dem_change.compare of synthetic DEMs); "up to" is the 5th percentile of the erosion cells, not the
     raw minimum; the rounding (2 significant figures, 0.05 m, whole percent from the cell counts: never "0 %"
     beside sand lost, never "100 %" short of all; dump-truck loads halves up: never "about 0"); the nice color
     limit; the verdicts, and "in places" (a deep cut into ~4 % of the beach is not "little"; noise is).
  a2. per meter of beach (m3/m): L, the measured length of beach, for 450 x 12 m strips running N-S, E-W and
     diagonally, without the alongshore gaps that hold no compared cell, and along STORM_FACING when set; m3/m x L
     equals the m3 sums; the most in one 5 m stretch (the same at either end as in the middle, and for a uniform
     loss its mean) and "near the north end" / "in the middle"; 2 significant figures and "none measurable"; the
     page's tiles, the net, the unit in words once; IN SHORT in m3/m first, the totals in parentheses; storm_watch's
     CHANGE lines with the m3/m beside each m3; an older record (and an older .json, colour_limit_m) still worded
     and read.
  b. the beach's direction: seaward found for beaches facing E, W, N and S (principal axes, the pre DEM falling
     seaward), for a round patch (a plane), for a patch longer across the beach than along it (a narrow view: the
     long axis, pointed downhill), and STORM_FACING used instead when set (turned to grid north); the profile falls
     toward the ocean in each case, through the whole input path.
  c. the caution banner: each trigger alone gives its own line (dem_change's uniform-change WARNING and its "only N
     cells" NOTE, from real compares; the setup flag, in cm as the headline's noise limit; a camera that turned in
     the post window only; a rebuilt pre DEM that drifted more than the LoD) and none without them.
  d. an event folder (storm_watch.py's call, --event-dir): the page (~1600 px wide, under 3 MB), the KMZ and the
     .json written in change_<part>/ only (the tree before and after); the post3 tag (none on post7); the title in
     local dates; the FIRST LOOK tag never promises a 7-day map storm_watch.try_post7 will not make; over the aerial
     photo (fetch_aerial's files, as test_dem_aerial.py makes them) and without one (the veil and the unmeasured
     shading told apart, each legend sample matching the map, measured in the PNG's pixels); the waves panel's
     peak in local time, and no waves; the waves read under owg.sh's lock; the KMZ named for its map (first look);
     the profile's "the same" label pointing to the map when the changes are in places; a record without the
     volumes per meter still drawn (page and KMZ); the map's extent inside the photo, and for the real-like strip
     (450 m by 12 m north-south, the photo narrower than the old landscape extent) a portrait map inside the photo
     with no blank margin and OCEAN over the photo's sea (and over the background without a photo); OCEAN never
     past the photo's edge (turned along the shore when the photo's sea is narrow, left off when it does not fit);
     the page draws the m3/m headline (caption, tiles, net, the most in one place, the footer's width);
     STORM_FACING through an event's numbers and storm_watch's own step (its IN SHORT).
  e. the KMZ: a zip with doc.kml first (valid XML: a GroundOverlay with gx:LatLonQuad, a ScreenOverlay legend) and
     PNGs; its corners at the grid's latitude/longitude (geo_utm), see-through where nothing was compared; its
     description in m3/m; the .json's new fields beside the old.
  f. standalone --pre/--post: writes only under --out (the tree before and after); the default --out under
     archive/storm_summary/; "not rebuilt like for like" on the page; refused (exit 2, one line, nothing opened):
     a stem named for 2024-10-23, a stem whose window holds it, an event named for it, --out in archive/dems or
     next to the DEMs, a --pre newer than its --post; windows that share dates a caution.
  g. --event redraws an event's pages from its folder; --list lists it; --settings FILE is used.
  h. Python 3.8 syntax of the new files; no "ERROR" or "WARNING" in any output; U.S. spelling (no colour, grey,
     metre, centre) in every text drawn on the pages, the KMZ files, the IN SHORT lines and the output.

STATION FILES. None are read: every DEM, wave record, photo and event folder is synthetic, in a temporary folder.
"""

import argparse
import ast
import builtins
import contextlib
import csv
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("MPLCONFIGDIR", tempfile.mkdtemp(prefix="mpl_storm_summary_"))
import dem_change       # noqa: E402
import fetch_aerial     # noqa: E402
import geo_utm          # noqa: E402
import storm_summary as ss  # noqa: E402
import storm_watch as sw    # noqa: E402

UTC = timezone.utc
EPSG = 6348
CELL = 2.0
CAM = (420085.0, 4638322.0)
GRID0 = (419900.0, 4638060.0)        # the grids' lower-left corner
NC, NR = 200, 220
PRE_W, POST3_W, POST7_W = ("2026-11-03", "2026-11-09"), ("2026-11-12", "2026-11-14"), ("2026-11-12", "2026-11-18")
FAILED = []
OUTPUT = []                          # every captured output, checked for ERROR / WARNING at the end
LAYS, KML, IN_SHORT = [], [], []     # every page drawn (its texts), Google Earth file and IN SHORT: checked for spelling


def check(cond, msg, detail=""):
    print(("  ok   " if cond else "  FAIL ") + msg + (f"  ({detail})" if detail != "" and not cond else ""))
    if not cond:
        FAILED.append(msg)


def run_main(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ss.main([str(a) for a in argv])
    OUTPUT.append(buf.getvalue())
    return rc, buf.getvalue()


def tree(root):
    out = {}
    for p in Path(root).rglob("*"):
        if p.is_file():
            st = p.stat()
            out[str(p.relative_to(root))] = (st.st_size, st.st_mtime_ns)
    return out


def unit(az):
    return np.array([np.sin(np.radians(az)), np.cos(np.radians(az))])


# ---------------------------------------------------------------------
# fixtures: a planar beach sloping seaward, with an eroded patch (and variants)
# ---------------------------------------------------------------------

def beach(facing=75.8):
    """Cell centers, alongshore a and seaward s (m) of a beach facing `facing` (deg) 70 m off the cameras."""
    E, N = np.meshgrid(GRID0[0] + (np.arange(NC) + 0.5) * CELL, GRID0[1] + (np.arange(NR) + 0.5) * CELL)
    o = np.array(CAM) + 70.0 * unit(facing)
    rx, ry = E - o[0], N - o[1]
    us, ua = unit(facing), unit(facing - 90)
    return E, N, rx * ua[0] + ry * ua[1], rx * us[0] + ry * us[1]


def taper(a, s, a0, a1, s0, s1, edge=6.0):
    """1 inside the box, falling to 0 over `edge` m at its sides."""
    fa = np.clip(np.minimum(a - a0, a1 - a) / edge, 0, 1)
    fs = np.clip(np.minimum(s - s0, s1 - s) / edge, 0, 1)
    return fa * fs


def write_stem(stem, dem, window, origin=GRID0, spread=0.1):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    inside = np.isfinite(dem)
    for suf, g in (("_dem", dem), ("_spread", np.where(inside, spread, np.nan)),
                   ("_count", np.where(inside, 9.0, np.nan))):
        dem_change.write_grid(f"{stem}{suf}.asc", g, origin[0], origin[1], CELL)
    Path(f"{stem}_info.json").write_text(json.dumps({"window_start": window[0], "window_end": window[1],
                                                     "first_date": window[0], "last_date": window[1], "days": 3,
                                                     "frames": {"c1": 30, "c2": 30}}))
    return stem


def beach_pair(kind="erosion", facing=75.8, shift=0.0, small=False, seed=1, narrow=False, post_trim=None):
    """(pre, post) elevation grids (NaN outside the measured band): pre 1.2 - 0.05 s m over s = 0..40 m; post = pre
    + the change of `kind` (erosion: -0.35 m patch; accretion: +0.30 m; mixed: both; scarp / scarp_gain: -0.8 /
    +0.8 m over about 24 x 14 m, ~4 % of the beach; none) + shift + noise. narrow: a view 22 m along the beach (and
    40 m across it); post_trim: the post DEM only landward of s = post_trim (the pre DEM measured further out)."""
    E, N, a, s = beach(facing)
    inside = (a > -90) & (a < 130) & (s > 0) & (s < 40)
    if small:
        inside &= (a > 0) & (a < 12) & (s > 10) & (s < 20)
    if narrow:
        inside &= (a > 0) & (a < 22)
    pre = np.where(inside, 1.2 - 0.05 * s, np.nan)
    ch = np.zeros_like(pre)
    if kind == "erosion":
        ch += -0.35 * taper(a, s, -70, 90, 6, 32)
    if kind == "accretion":
        ch += 0.30 * taper(a, s, -70, 90, 6, 32)
    if kind == "mixed":
        ch += -0.30 * taper(a, s, -88, 18, 6, 32) + 0.30 * taper(a, s, 26, 128, 4, 30)
    if kind in ("scarp", "scarp_gain"):
        ch += (0.8 if kind == "scarp_gain" else -0.8) * taper(a, s, 0, 24, 8, 22, edge=1.0)
    rng = np.random.default_rng(seed) if hasattr(np.random, "default_rng") else np.random.RandomState(seed)
    noise = rng.normal(0, 0.012, pre.shape)
    post = np.where(inside, pre + ch + shift + noise, np.nan)
    if post_trim is not None:
        post = np.where(s < post_trim, post, np.nan)
    return pre, post


def write_waves(base, storm=True, peak=3.6):
    """archive/waves_marconi.csv: hourly hs_best (blend) 1-20 Nov 2026, calm 0.8 m with a storm on 10-11 Nov."""
    p = Path(base) / "archive/waves_marconi.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    t0 = int(datetime(2026, 11, 1, tzinfo=UTC).timestamp())
    peak_h = int(datetime(2026, 11, 10, 20, tzinfo=UTC).timestamp()) // 3600
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "epoch", "hs_buoy", "hs_buoy_marconi", "hs_camera", "n_frames", "hs_best", "hs_sigma",
                    "best_from", "n_models", "tp_s", "tp_camera_s", "dir_deg", "qc_flag", "qc_note"])
        for k in range(20 * 24):
            e = t0 + 3600 * k
            hs = 0.8 + 0.1 * np.sin(k / 7.0)
            if storm:
                hs += (peak - 0.8) * np.exp(-((e // 3600 - peak_h) / 14.0) ** 2)
            w.writerow([datetime.fromtimestamp(e, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), e, "", "", "", 0,
                        f"{hs:.3f}", "", "blend", 0, 9.0, "", 70, 1, ""])
    return p


def synthetic_photo(facing, x0, ytop, px, w, h, off=70.0):
    """An aerial-looking picture (dunes, dry sand, wet sand, sea) of the beach facing `facing` (its line `off` m
    seaward of the cameras: the wet sand from 18 m past it, the sea from 44 m)."""
    E = x0 + (np.arange(w) + 0.5) * px
    N = ytop - (np.arange(h) + 0.5) * px
    EE, NN = np.meshgrid(E, N)
    o = np.array(CAM) + off * unit(facing)
    s = (EE - o[0]) * unit(facing)[0] + (NN - o[1]) * unit(facing)[1]
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (104, 124, 78)
    img[s > -28] = (218, 204, 168)
    img[s > 18] = (176, 162, 128)
    img[s > 44] = (52, 84, 108)
    yy, xx = np.mgrid[0:h, 0:w]
    img[(s > -28) & (s <= 18) & (((xx // 9) + (yy // 13)) % 7 == 0)] = (206, 192, 156)   # a little texture
    return img


def write_photo(base, facing=75.8, bbox=None, off=70.0):
    """basemap/ as fetch_aerial.py writes it (JPEG, world file, .json: MassGIS 2023, flown April 2023). bbox (x0,
    x1, y0, y1): its cover (default: the grids and 150 m around them)."""
    x0, x1, y0, y1 = bbox or (GRID0[0] - 150.0, GRID0[0] + NC * CELL + 150.0, GRID0[1] - 150.0,
                              GRID0[1] + NR * CELL + 150.0)
    px, ytop = 0.5, y1
    w, h = int(round((x1 - x0) / px)), int(round((y1 - y0) / px))
    img = synthetic_photo(facing, x0, ytop, px, w, h, off)
    jp, rec = fetch_aerial.write_photo(Path(base) / "basemap", dict(fetch_aerial.SOURCES[0]), img, x0, ytop, px, EPSG,
                                       {"request": "test", "flown": "April 2023"}, ["test"])
    return jp


def compare_quiet(a, b, out):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        stem = dem_change.compare(str(a), str(b), 0.05, str(out), plot=False, min_count=5, min_uniform_cells=50)
    return stem, buf.getvalue()


def make_event(base, eid="2026-11-10_fc", parts=("post3", "post7"), kind="erosion", facing=75.8, shift=0.0,
               small=False, setup_flag=False, turned=None, drift=None, narrow=False, post_trim=None, grids=None,
               origin=GRID0, spread=0.1):
    """A storm-watch event folder as storm_watch.do_change leaves it: event.json, pre/, post3/, post7/ and
    change_<part>/ (the rebuilt pre DEM, dem_change.compare's grids and printed text, change_summary.json with
    storm_watch.change_numbers' numbers and the fields do_change adds). grids: (pre, post) of its own (on a grid
    at `origin`, with crossing spread `spread`), else beach_pair's."""
    ed = Path(base) / "archive/storm_watch/events" / eid
    pre, post = grids if grids is not None else beach_pair(kind, facing, shift, small, narrow=narrow,
                                                           post_trim=post_trim)
    E = {"id": eid, "kind": "fc", "status": "closed", "storm_dates": ["2026-11-10", "2026-11-11"],
         "first_post": "2026-11-12",
         "observed": {"onset": "2026-11-10T09:00:00Z", "peak_hs": 3.6, "peak_time": "2026-11-10T20:00:00Z",
                      "end": "2026-11-12T03:00:00Z"},
         "pre": {"status": "final", "window": list(PRE_W), "stem": f"pre/pre_{PRE_W[0]}_{PRE_W[1]}"}, "change": {}}
    write_stem(ed / E["pre"]["stem"], pre, PRE_W, origin, spread)
    for part in parts:
        w = POST3_W if part == "post3" else POST7_W
        E[part] = {"status": "built", "window": list(w), "stem": f"{part}/{part}_{w[0]}_{w[1]}",
                   "usable": sw.drange(*w)[:3] if part == "post3" else sw.drange(*w)}
        write_stem(ed / E[part]["stem"], post, w, origin, spread)
        cdir = ed / f"change_{part}"
        ref = write_stem(cdir / f"pre_{PRE_W[0]}_{PRE_W[1]}", pre, PRE_W, origin, spread)
        stem, text = compare_quiet(ref, ed / E[part]["stem"], cdir)
        (cdir / "dem_change.txt").write_text(text)
        nums = sw.change_numbers(stem, text)
        pre_dates, post_dates = sw.drange(*PRE_W), sw.drange(*w)
        flags = {cam: {d: "ok" for d in pre_dates + post_dates} for cam in ("c1", "c2")}
        for cam in turned or []:
            flags[cam][post_dates[1]] = "moved 0.9"
        cs = dict(nums, utc="2026-11-17T12:50:00Z", part=part, status="map", storm_dates=E["storm_dates"],
                  stem=os.path.relpath(str(stem), str(ed)), png=None,
                  pre={"window": list(PRE_W), "cells": 900}, post={"window": list(w), "usable": E[part]["usable"]},
                  rebuilt=True, drift_rebuilt_minus_original_pre_m=drift, drift_cells=800 if drift is not None else 0,
                  setup={"pre": {"setup_m": 0.1}, "post": {"setup_m": 0.9 if setup_flag else 0.12},
                         "post_minus_pre_m": 0.8 if setup_flag else 0.02,
                         "c_error_25pct_m": 0.2 if setup_flag else 0.005, "flag": bool(setup_flag)},
                  pointing=flags)
        (cdir / "change_summary.json").write_text(json.dumps(cs, indent=1))
        E["change"][part] = {"status": "map", "stem": cs["stem"]}
    (ed / "event.json").write_text(json.dumps(E, indent=1))
    return ed


def new_base(tmp, name, waves=True, photo=False, facing=75.8, photo_bbox=None, photo_off=70.0):
    base = Path(tmp) / name
    (base / "archive").mkdir(parents=True)
    if waves:
        write_waves(base)
    if photo:
        write_photo(base, facing, photo_bbox, photo_off)
    return base


# the real-like strip: CACO-05's page of 8 -> 22 Nov 2026 measured a strip about 450 m along a beach facing east
# and 12 m across it; the photo fetch_aerial.py fetched (the DEM's cells and the cameras, 80 m around them) was
# much narrower than the old map's landscape extent
STRIP0 = (CAM[0] + 20.0, CAM[1] - 250.0)          # its grids' lower-left corner: 40 x 250 cells (80 m x 500 m)
STRIP_PHOTO = (CAM[0] - 80.0, CAM[0] + 72.0 + 80.0, CAM[1] - 225.0 - 80.0, CAM[1] + 225.0 + 80.0)
STRIP_OFF = 40.0                                   # the photo's beach line: the strip on its wet sand, the sea 12 m out


def strip_pair(seed=3, facing=90.0, rows=250, cols=40, length=450.0, gaps=(), origin=STRIP0):
    """(pre, post) of a long, narrow measured strip like CACO-05's of November 2026: `length` m alongshore (north-
    south for facing 90) by 12 m across (the post DEM; the pre DEM 20 m), 60-72 m seaward of the cameras, the pre
    falling 0.08 m/m seaward; post = pre + 0.08 m everywhere (dem_change's uniform-change warning) + 0.22 m over
    about 100 cells 160-194 m north of the cameras, -0.38 m over 4 cells, + noise (with a spread of 0.24 m the level
    of detection is about 14 cm). gaps: alongshore stretches (m from the cameras, (a0, a1)) with no post DEM; origin:
    the grids' lower-left corner (rows x cols cells)."""
    E, N = np.meshgrid(origin[0] + (np.arange(cols) + 0.5) * CELL, origin[1] + (np.arange(rows) + 0.5) * CELL)
    us, ua = unit(facing), unit(facing - 90)
    rx, ry = E - CAM[0], N - CAM[1]
    x = rx * us[0] + ry * us[1] - 60.0           # across the beach, seaward, from the strip's landward edge
    y = rx * ua[0] + ry * ua[1]                   # alongshore (north for a beach facing east)
    half = length / 2
    pre = np.where((x > -4) & (x < 16) & (np.abs(y) < half), 1.0 - 0.08 * x, np.nan)
    rng = np.random.default_rng(seed) if hasattr(np.random, "default_rng") else np.random.RandomState(seed)
    ch = 0.08 + rng.normal(0, 0.03, pre.shape)
    ch = np.where((y > 160) & (y < 194) & (x > 0) & (x < 12), ch + 0.22, ch)
    ch = np.where((y > -60) & (y < -56) & (x > 4) & (x < 8), -0.30, ch)
    post_in = (x > 0) & (x < 12) & (np.abs(y) < half)
    for a0, a1 in gaps:
        post_in &= ~((y > a0) & (y < a1))
    return pre, np.where(post_in, pre + ch, np.nan)


# ---------------------------------------------------------------------
# a. the numbers
# ---------------------------------------------------------------------

def test_numbers(tmp):
    print("a. the numbers")
    with np.errstate(invalid="ignore"):            # NaN cells compared (numpy 1.17 warns)
        numbers(tmp)


def numbers(tmp):
    d = Path(tmp) / "numbers"
    pre, post = beach_pair("erosion")
    a = write_stem(d / "dem_pre", pre, PRE_W)
    b = write_stem(d / "dem_post", post, POST7_W)
    stem, text = compare_quiet(a, b, d / "out")
    diff, h = dem_change.read_grid(f"{stem}_diff.asc")
    sig, _ = dem_change.read_grid(f"{stem}_sig.asc")
    nums = sw.change_numbers(stem, text)
    hl = ss.headline_numbers(diff, sig, h["cellsize"], nums["lod_median_m"])
    keys = ("cells_compared", "area_m2", "erosion", "accretion", "net_m3", "significant_share", "lod_median_m")
    check(all(hl[k] == nums[k] for k in keys), "the headline's sums equal storm_watch.change_numbers' on the same grids",
          {k: (hl[k], nums[k]) for k in keys if hl[k] != nums[k]})
    planted = float(np.nansum(np.where(np.isfinite(diff), post - pre, 0)[np.isfinite(sig) & (sig < 0)])) * 4
    check(nums["erosion"]["cells"] > 300 and abs(nums["erosion"]["volume_m3"] - planted) < 0.02 * abs(planted),
          f"the planted erosion is found ({nums['erosion']['volume_m3']:+.0f} m3)")
    sig2 = sig.copy()
    e = np.flatnonzero(np.isfinite(sig2.ravel()) & (sig2.ravel() < 0))
    sig2.ravel()[e[0]] = -2.5
    h2 = ss.headline_numbers(diff, sig2, 2.0, 0.06)
    drops = -sig2[np.isfinite(sig2) & (sig2 < 0)]
    check(abs(h2["drop_max_m"] - np.percentile(drops, 95)) < 1e-3 and h2["drop_max_m"] < 0.5
          and abs(h2["drop_typical_m"] - np.median(drops)) < 1e-3,
          f"'up to' is the 5th percentile of the erosion cells, not the raw minimum (one cell at -2.5 m: "
          f"{h2['drop_max_m']:.2f} m); typical = the median")
    check(ss.fmt_num(1234) == "1,200" and ss.fmt_num(-87.4) == "87" and ss.fmt_num(4.26) == "4.3"
          and ss.fmt_num(0.374) == "0.37" and ss.fmt_num(4.01) == "4" and ss.fmt_num(15449) == "15,000",
          "volumes and areas to 2 significant figures")
    loads = [ss.headline_texts({"erosion": {"cells": 9, "area_m2": 36.0, "volume_m3": -v}, "accretion":
                                {"cells": 0, "area_m2": 0.0, "volume_m3": 0.0}, "drop_typical_m": 0.2,
                                "drop_max_m": 0.3, "significant_share": 0.5}, "Mostly erosion", plain=True)["lost"]
             for v in (99.0, 4.0, 12345.0, 5.0, 25.0)]
    check([x.split("(")[1] for x in loads] == ["about 10 dump-truck loads of 10 m3)",
                                               "less than one dump-truck load of 10 m3)",
                                               "about 1,200 dump-truck loads of 10 m3)",
                                               "about 1 dump-truck load of 10 m3)",
                                               "about 3 dump-truck loads of 10 m3)"],
          f"dump-truck loads in whole loads, halves up: 5 m3 is about 1, never 'about 0' ({loads})")
    check(ss.fmt_h(0.12) == "0.10" and ss.fmt_h(0.13) == "0.15" and ss.fmt_h(-0.38) == "0.40"
          and ss.fmt_h(0.01) == "less than 0.05" and ss.fmt_pct(0.344) == "34" and ss.fmt_pct(0.004) == "less than 1"
          and ss.fmt_pct(0.996) == "more than 99" and ss.fmt_pct(1.0) == "100" and ss.fmt_pct(0) == "0",
          "heights to 0.05 m, shares to whole percent ('more than 99' short of all, 'less than 1' above none)")
    one = {"cells_compared": 2500, "erosion": {"cells": 1, "area_m2": 4.0, "volume_m3": -1.2},
           "accretion": {"cells": 0, "area_m2": 0.0, "volume_m3": 0.0}, "drop_typical_m": 0.3, "drop_max_m": 0.3,
           "significant_share": round(1 / 2500, 3), "lod_median_m": 0.06}
    sh = ss.headline_texts(one, ss.verdict_of(one)[0], plain=True)["share"]
    allb = dict(one, cells_compared=1000, erosion={"cells": 996, "area_m2": 3984.0, "volume_m3": -1200.0},
                significant_share=round(996 / 1000, 3))
    sh2 = ss.headline_texts(allb, ss.verdict_of(allb)[0], plain=True)["share"]
    check(one["significant_share"] == 0.0 and sh.startswith("less than 1 % of the measured beach changed")
          and sh2.startswith("more than 99 % of"),
          f"the share from the cell counts: 1 cell of 2500 (sand lost beside it) is 'less than 1 %', never '0 %'; 996 "
          f"of 1000 is not '100 %' ({sh[:30]} / {sh2[:30]})")
    check([ss.nice_limit(np.full(50, v)) for v in (0.1, 0.25, 0.3, 0.6, 0.9, 1.2, 1.7, 3.0)]
          == [0.25, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 2.0]
          and ss.nice_limit(np.r_[np.full(99, 0.2), 5.0]) == 0.25,
          "the color limit: the first nice value at or above the 98th percentile (one outlier does not set it)")
    t = {k: v.replace(ss.NBSP, " ") for k, v in ss.headline_texts(hl, ss.verdict_of(hl)[0]).items()}
    trucks = f"{int(round(ss.sig2(abs(hl['erosion']['volume_m3']) / 10))):,}"
    check(t["lost"] == f"Sand lost: about {ss.fmt_num(hl['erosion']['volume_m3'])} m³ over "
          f"{ss.fmt_num(hl['erosion']['area_m2'])} m² (≈ {trucks} dump-truck loads of 10 m³)"
          and t["change"].startswith("Where it changed, the beach dropped by 0.")
          and t["share"].endswith(f"changes smaller than about {int(round(100 * nums['lod_median_m']))} cm cannot be "
                                  "told from noise."),
          f"the headline's sentences ({t['lost']} / {t['change']} / {t['share']})")

    def verdict_for(kind, shift=0.0):
        p, q = beach_pair(kind, shift=shift)
        dd = d / f"v_{kind}"
        st, tx = compare_quiet(write_stem(dd / "dem_a", p, PRE_W), write_stem(dd / "dem_b", q, POST7_W), dd)
        g, hh = dem_change.read_grid(f"{st}_diff.asc")
        s_, _ = dem_change.read_grid(f"{st}_sig.asc")
        return ss.verdict_of(ss.headline_numbers(g, s_, hh["cellsize"]))[0]
    got = [verdict_for(k) for k in ("erosion", "accretion", "mixed", "none", "scarp", "scarp_gain")]
    check(got == ["Mostly erosion", "Mostly accretion", "Mixed: erosion and accretion", "Little measurable change",
                  "Erosion in places", "Accretion in places"],
          f"the verdicts from the numbers; a deep cut (or gain) into ~4 % of the beach is not 'little' ({got})")
    p, q = beach_pair("scarp")
    dd = d / "v_scarp"
    st = dd / "change_a_to_b"
    g, hh = dem_change.read_grid(f"{st}_diff.asc")
    s_, _ = dem_change.read_grid(f"{st}_sig.asc")
    hs = ss.headline_numbers(g, s_, hh["cellsize"], 0.06)
    check(hs["significant_share"] < ss.LITTLE_SHARE and abs(hs["erosion"]["volume_m3"]) > 150
          and hs["drop_typical_m"] > 0.6,
          f"... the cut: {100 * hs['significant_share']:.0f} % of the cells, {hs['erosion']['volume_m3']:+.0f} m3, "
          f"typically {hs['drop_typical_m']:.2f} m")

    def hv(e_cells, e_vol, e_typ, a_cells=0, a_vol=0.0, a_typ=None, n=2500, lod=0.06):
        return ss.verdict_of({"cells_compared": n, "lod_median_m": lod,
                              "erosion": {"cells": e_cells, "area_m2": 4.0 * e_cells, "volume_m3": -e_vol},
                              "accretion": {"cells": a_cells, "area_m2": 4.0 * a_cells, "volume_m3": a_vol},
                              "significant_share": round((e_cells + a_cells) / n, 3), "drop_typical_m": e_typ,
                              "rise_typical_m": a_typ})[0]
    got = [hv(60, 17.0, 0.07, 60, 17.0, 0.07),     # noise: ~2.5 % a side, about 1 LoD: little
           hv(100, 40.0, 0.10),                    # 4 % one side, 1.7 LoD: little
           hv(150, 50.0, 0.08),                    # 6 % on one side alone: erosion in places
           hv(4, 9.0, 0.6),                        # 0.9 dump-truck load: little
           hv(80, 120.0, 0.4, 70, 100.0, 0.35),    # a cut and a gain, both clear: both in places
           hv(80, 120.0, 0.4, 60, 17.0, 0.07)]     # a clear cut beside noise: erosion in places
    check(got == ["Little measurable change", "Little measurable change", "Erosion in places",
                  "Little measurable change", "Erosion and accretion in places", "Erosion in places"],
          f"under 10 % of the cells changed: 'little' only when neither side stands out from the noise (a dump-truck "
          f"load and 2 LoDs typically, or 5 % of the cells alone) ({got})")
    t = ss.headline_texts(hs, "Erosion in places")
    check(t["change"].startswith("Where it changed, the beach dropped by 0.") and "see the map" in
          ss.IN_PLACES["e"][1], f"... its sentences ({t['change']})")
    rec = ss.summary_record(hl, text)
    check(rec["in_short"][0].startswith("Mostly erosion. ") and 4 <= len(rec["in_short"]) <= 5
          and all(ln.isascii() for ln in rec["in_short"]) and "m3" in rec["in_short"][1]
          and not rec["cautions"], f"the email's IN SHORT lines: 4, plain ASCII ({rec['in_short']})")


# ---------------------------------------------------------------------
# a2. the volumes per meter of beach (m3/m)
# ---------------------------------------------------------------------

SYN0 = (419000.0, 4637600.0)        # a synthetic grid's lower-left corner (UTM 19N): 400 x 400 cells of 2 m


def strip_grids(along_deg, length=450.0, width=12.0, gaps=(), plant=()):
    """(diff, sig, pre, header) of a strip `length` m along azimuth `along_deg` by `width` m across, centered on the
    grid, seaward 90 deg clockwise of along_deg (the pre falling 0.08 m/m that way). gaps: alongshore stretches (p0,
    p1), m from the center toward along_deg, with no compared cell; plant: (p0, p1, change) over the whole width,
    significant; elsewhere +0.02 m, not significant."""
    n = 400
    E, N = np.meshgrid(SYN0[0] + (np.arange(n) + 0.5) * CELL, SYN0[1] + (np.arange(n) + 0.5) * CELL)
    cx, cy = SYN0[0] + n * CELL / 2, SYN0[1] + n * CELL / 2
    ua, us = unit(along_deg), unit(along_deg + 90)
    p = (E - cx) * ua[0] + (N - cy) * ua[1]
    q = (E - cx) * us[0] + (N - cy) * us[1]
    ok = (np.abs(p) < length / 2) & (np.abs(q) < width / 2)
    for a0, a1 in gaps:
        ok &= ~((p > a0) & (p < a1))
    diff = np.where(ok, 0.02, np.nan)
    for a0, a1, v in plant:
        diff = np.where(ok & (p > a0) & (p < a1), v, diff)
    with np.errstate(invalid="ignore"):
        sig = np.where(ok & (np.abs(diff) > 0.05), diff, np.nan)
    pre = np.where(ok, 1.0 - 0.08 * q, np.nan)
    return diff, sig, pre, {"xllcorner": SYN0[0], "yllcorner": SYN0[1], "cellsize": CELL, "nrows": n, "ncols": n}


def per_m_of(along_deg, cfg=None, **kw):
    """The headline (with its volumes per meter) of a strip_grids strip, its seaward direction from beach_axis."""
    diff, sig, pre, hdr = strip_grids(along_deg, **kw)
    _, az, how = ss.beach_axis(diff, hdr, pre, hdr, cfg or {}, EPSG)
    return ss.headline_numbers(diff, sig, CELL, 0.06, az, hdr), az, how


def test_per_meter(tmp):
    print("a2. the volumes per meter of beach (m3/m)")
    with np.errstate(invalid="ignore"):
        per_meter(tmp)


def per_meter(tmp):
    got = {}
    for name, along, kw in (("N-S", 0.0, {}), ("E-W", 90.0, {}), ("diagonal", 45.0, {}),
                            ("N-S, a 100 m gap", 0.0, {"gaps": ((-50.0, 50.0),)}),
                            ("E-W, two gaps", 90.0, {"gaps": ((-150.0, -110.0), (60.0, 120.0))})):
        hl, az, how = per_m_of(along, **kw)
        got[name] = (hl["length_m"], round(az, 1), hl["width_m"], hl["along_from"])
    want = {"N-S": 450.0, "E-W": 450.0, "diagonal": 450.0, "N-S, a 100 m gap": 350.0, "E-W, two gaps": 350.0}
    check(all(abs(got[k][0] - want[k]) <= (0.0 if k.startswith(("N-S", "E-W")) and "gap" not in k else 10.0)
              for k in want)
          and abs(got["N-S"][1] - 90) < 1 and abs(got["E-W"][1] - 180) < 1 and abs(got["diagonal"][1] - 135) < 1
          and all(abs(g[2] - 12.0) < 0.8 for k, g in got.items() if "gap" not in k)
          and got["N-S"][3] == "south end" and got["E-W"][3] == "west end",
          f"L, the measured length of beach: 450 m for a 450 x 12 m strip running N-S, E-W or diagonally; an "
          f"alongshore gap with no compared cell is not counted (350 m); the width 12 m ({got})")
    cfg_right, cfg_wrong = {"STORM_FACING": 90.0}, {"STORM_FACING": 0.0}
    hr, azr, howr = per_m_of(0.0, cfg_right)
    hw, azw, howw = per_m_of(0.0, cfg_wrong)
    check(howr == howw == "STORM_FACING" and abs(azr - 90.5) < 0.6 and hr["length_m"] == 450.0
          and hw["length_m"] <= 20.0,
          f"STORM_FACING sets the alongshore axis (at right angles to it): 450 m when it says east, a strip read across "
          f"its width when it says north ({hr['length_m']:g} / {hw['length_m']:g} m)")
    plant = ((140.0, 200.0, -0.5), (-200.0, -100.0, 0.3), (-20.0, 20.0, -0.2))
    res = {}
    for along in (0.0, 90.0, 45.0):
        hl, az, _ = per_m_of(along, plant=plant)
        L = hl["length_m"]
        res[along] = hl
        check(abs(hl["erosion_m3_per_m"] * L - abs(hl["erosion"]["volume_m3"])) <= 0.051
              and abs(hl["accretion_m3_per_m"] * L - hl["accretion"]["volume_m3"]) <= 0.051
              and abs(hl["net_m3_per_m"] * L - hl["net_m3"]) <= 0.051
              and abs(hl["net_m3_per_m"] - (hl["accretion_m3_per_m"] - hl["erosion_m3_per_m"])) < 1e-5
              and hl["erosion"]["volume_m3"] < -400 and hl["accretion"]["volume_m3"] > 300,
              f"along {along:g} deg: m3/m x L equals the m3 sums (erosion {hl['erosion_m3_per_m']:.4f} x {L:g} = "
              f"{hl['erosion_m3_per_m'] * L:.2f} m3 / {hl['erosion']['volume_m3']:+.1f}; accretion, net)")
    ns, ew = res[0.0], res[90.0]
    check(abs(ns["max_loss_m3_per_m"] - 6.0) < 0.05 and abs(ns["max_gain_m3_per_m"] - 3.6) < 0.05
          and ns["max_loss_where"] == "north end" and ns["max_gain_where"] == "south end"
          and ew["max_loss_where"] == "east end" and ew["max_gain_where"] == "west end"
          and res[45.0]["max_loss_where"] == "north end" and 360 < ns["max_loss_along_m"] < 425,
          f"the largest loss and gain in one 5 m stretch (0.5 m x 12 m = 6 m3/m, 0.3 x 12 = 3.6; 2 m cells shared "
          f"between the stretches, not 2 or 3 rows a stretch) and where: north / south end, east / west end "
          f"({ns['max_loss_m3_per_m']:.3f} {ns['max_loss_where']}, {ns['max_gain_m3_per_m']:.3f} "
          f"{ns['max_gain_where']}; E-W {ew['max_loss_where']}, {ew['max_gain_where']})")
    # the end stretches: a cut running to either end reads as much as the same cut in the middle, and a uniform loss
    # as much as its mean (the end cells' outer halves, past the first and last stretch, are not folded into them:
    # 6 m of data over 5 m would read 7.2 m3/m, "near the south end", for a loss that is the same all along); and a
    # long, even change is placed at its middle (the whole strip: "in the middle"; its south half: "near the south
    # end"), not at whichever 5 m stretch the cells' rounding made the largest
    ends, words = {}, {0.0: ("south end", "north end"), 90.0: ("west end", "east end"), 45.0: ("south end", "north end")}
    for along in (0.0, 90.0, 45.0, 30.0):
        ends[along] = {nm: per_m_of(along, plant=((a0, a1, -0.5),))[0]
                       for nm, a0, a1 in (("start", -300.0, -150.0), ("middle", -20.0, 20.0), ("far", 150.0, 300.0),
                                          ("all", -300.0, 300.0), ("half", -300.0, 0.0))}
    tilt = ends.pop(30.0)
    check(all(abs(r_[k]["max_loss_m3_per_m"] / r_["middle"]["max_loss_m3_per_m"] - 1) < 0.01
              for r_ in ends.values() for k in ("start", "far", "all"))
          and all(abs(r_["all"]["max_loss_m3_per_m"] / r_["all"]["erosion_m3_per_m"] - 1) < 0.01 for r_ in ends.values())
          and all(abs(ends[a]["start"]["max_loss_m3_per_m"] - 6.0) < 0.05 for a in (0.0, 90.0))
          and all((r_["start"]["max_loss_where"], r_["far"]["max_loss_where"]) == words[a] for a, r_ in ends.items())
          and ends[0.0]["start"]["max_loss_along_m"] < 75 < 375 < ends[0.0]["far"]["max_loss_along_m"]
          and all(r_["all"]["max_loss_where"] == "middle" and r_["half"]["max_loss_where"] == words[a][0]
                  for a, r_ in list(ends.items()) + [(0.0, tilt)])
          and 150 < ends[0.0]["all"]["max_loss_along_m"] < 300 and ends[0.0]["half"]["max_loss_along_m"] < 150,
          "a cut running to the south (west) end reads as much as one in the middle or at the north (east) end, "
          "and a uniform loss as much as its mean, placed 'in the middle' (its south half 'near the south end'; "
          "also at 30 deg, where the cells' rounding varies the stretches by 5 %) (N-S, E-W, 45 deg: " + "; ".join(
              f"{a:g} deg {r_['start']['max_loss_m3_per_m']:.2f} / {r_['middle']['max_loss_m3_per_m']:.2f} / "
              f"{r_['far']['max_loss_m3_per_m']:.2f}, uniform {r_['all']['max_loss_m3_per_m']:.2f} over a mean of "
              f"{r_['all']['erosion_m3_per_m']:.2f}" for a, r_ in ends.items()) + ")")
    two, _, _ = per_m_of(0.0, plant=((-300.0, -175.0, -0.5), (175.0, 300.0, -0.5)))
    check(two["max_loss_where"] in ("south end", "north end") and abs(two["max_loss_m3_per_m"] - 6.0) < 0.05
          and not 75 < two["max_loss_along_m"] < 375,
          f"two equal cuts apart, at either end: the most in one place at one of them, never between them "
          f"({two['max_loss_m3_per_m']:.2f} m3/m {two['max_loss_where']}, at {two['max_loss_along_m']:g} m)")
    mid, _, _ = per_m_of(0.0, plant=((-20.0, 20.0, -0.5),))
    t = ss.headline_texts(mid, ss.verdict_of(mid)[0], plain=True)
    tm = ss.headline_texts(ns, ss.verdict_of(ns)[0], plain=True)
    check(mid["max_loss_where"] == "middle" and t["change"].endswith("; the most in one place: 6 m3/m lost in the "
                                                                     "middle.")
          and tm["change"].endswith("; the most in one place: 6 m3/m lost near the north end, 3.6 m3/m gained near the "
                                    "south end."),
          f"... in words: 'near the north end', 'in the middle' (the middle third) ({t['change'][-55:]} / "
          f"{tm['change'][-80:]})")
    check([ss.fmt_pm(x) for x in (0.0107, 0.24, 1.26, 12.4, 0.0, 1234.0, 0.000444, -0.24, 0.0999)]
          == ["0.011", "0.24", "1.3", "12", "0", "1,200", "0.00044", "0.24", "0.1"],
          "m3/m to 2 significant figures (0.011, 0.24, 1.3, 12), never in powers of ten")
    none = dict(ns, erosion={"cells": 0, "area_m2": 0.0, "volume_m3": 0.0}, erosion_m3_per_m=0.0,
                max_loss_m3_per_m=None, net_m3_per_m=ns["accretion_m3_per_m"])
    tn = ss.headline_texts(none, ss.verdict_of(none)[0])
    check(tn["lost_value"] == "none measurable" and tn["lost"] == "Sand lost: none measurable" and not tn["lost_sub"]
          and tn["gained"].startswith("Sand gained: about 0.8" + ss.NBSP + "m³/m (cubic meters per meter of beach; ")
          and tn["net"] == "Net: +0.8" + ss.NBSP + "m³/m (sand gained)",
          f"none measurable when zero; the unit in words at the first value; the net signed ({tn['gained'][:70]} / "
          f"{tn['net']})")
    tp = ss.headline_texts(ns, ss.verdict_of(ns)[0])
    check(tp["lost_value"] == "about 1" + ss.NBSP + "m³/m"
          and tp["lost_sub"].startswith("per meter of beach, along 450" + ss.NBSP + "m of measured beach; ")
          and " m³ in all over " in tp["lost_sub"].replace(ss.NBSP, " ") and "dump-truck" in tp["lost_sub"]
          and tp["gained_sub"].startswith("per meter of beach, along 450")
          and tp["per_m_caption"] == "How much sand, in m³/m (cubic meters per meter of beach):"
          and tp["net"].startswith("Net: −") and tp["net"].endswith("(sand lost)"),
          f"the page's tiles: m3/m, then 'per meter of beach, along 450 m of measured beach; ... m3 in all over ... m2'; "
          f"the unit once in words; the net ({tp['lost_value']} / {tp['lost_sub'][:60]} / {tp['net']})")
    rec = ss.summary_record(ns, "")
    IN_SHORT.extend(rec["in_short"])
    l1 = rec["in_short"][1]
    check(l1.startswith("Sand lost: about 1 m3/m (cubic meters per meter of beach; 460 m3 in all over 1,200 m2, about "
                        "46 dump-truck loads of 10 m3); sand gained: about 0.8 m3/m (360 m3 in all over 1,200 m2).")
          and l1.index("m3/m") < l1.index(" m3 in all")
          and l1.endswith(" Net: -0.21 m3/m (sand lost), along 450 m of measured beach.")
          and "the most in one place: 6 m3/m lost near the north end" in rec["in_short"][2]
          and all(x.isascii() for x in rec["in_short"]),
          f"the email's IN SHORT: m3/m first, the totals in parentheses, the net; ASCII ({l1})")
    # an older record (written before the volumes per meter): still words, still drawn
    old = {k: v for k, v in ns.items() if k not in ss.PER_M_KEYS}
    to = ss.headline_texts(old, ss.verdict_of(old)[0], plain=True)
    ro = ss.summary_record(old, "")
    check(to["lost"].startswith("Sand lost: about ") and " m3 over " in to["lost"] and "m3/m" not in "".join(
        ro["in_short"]) and not to["net"] and "the most" not in to["change"]
          and "per meter" not in ss.method_text(old) and "not a sediment budget" in ss.method_text(old),
          f"a record without them: the m3 sentences as before ({to['lost'][:50]})")
    c = {"status": "map", "cells_compared": 100, "area_m2": 400.0, "median_m": -0.1, "p10_m": -0.2, "p90_m": 0.0,
         "lod_median_m": 0.06, "erosion": ns["erosion"], "accretion": ns["accretion"], "net_m3": ns["net_m3"]}
    new_l = sw.change_lines(dict(c, summary={"headline": ns}), "post7")
    old_l = sw.change_lines(dict(c, summary={"headline": old}), "post7")
    none_l = sw.change_lines(c, "post7")
    e_line = [x for x in new_l if x.startswith("  significant erosion")][0]
    check(e_line.endswith(f"{ns['erosion']['volume_m3']:+.1f} m3, -{ns['erosion_m3_per_m']:.2f} m3/m")
          and any(x.startswith("  net over the significant cells: ") and x.endswith(" m3/m") for x in new_l)
          and any(x.startswith("  m3/m: per meter of beach, over the 450 m of beach measured (its 5 m stretches")
                  and "the most in one 5 m stretch: -6.00 m3/m near the north end, +3.60 m3/m near the south end"
                  in x for x in new_l)
          and old_l == none_l and not any("m3/m" in x for x in old_l)
          and old_l == [re.sub(r", [+-][\d.]+ m3/m$", "", x) for x in new_l if not x.startswith("  m3/m: ")],
          f"storm_watch's CHANGE lines: the m3/m beside each m3 (the m3 kept); an older record: as before ({e_line})")
    js = Path(tmp) / "old_summary.json"
    js.write_text(json.dumps({"verdict": "Mostly erosion", "colour_limit_m": 0.5, "headline": old}))
    r = ss.read_summary_json(js)
    js2 = Path(tmp) / "new_summary.json"
    js2.write_text(json.dumps({"verdict": "Mostly erosion", "color_limit_m": 0.75, "headline": ns}))
    r2 = ss.read_summary_json(js2)
    check(r["color_limit_m"] == 0.5 and r["headline"]["length_m"] is None and r2["color_limit_m"] == 0.75
          and r2["headline"]["length_m"] == 450.0,
          "a summary .json written before (colour_limit_m, no volumes per meter) still reads (color_limit_m)")


# ---------------------------------------------------------------------
# b. the beach's direction and the profile
# ---------------------------------------------------------------------

def test_direction(tmp):
    print("b. which way is the ocean")
    res = {}
    for f in (90.0, 270.0, 0.0, 180.0, 75.8):
        E, N, a, s = beach(f)
        m = (a > -90) & (a < 130) & (s > 0) & (s < 40)
        az, how = ss.seaward_azimuth(E[m], N[m], 1.2 - 0.05 * s[m])
        res[f] = (az, how)
    check(all(how == "principal axes" and abs((az - f + 180) % 360 - 180) < 3 for f, (az, how) in res.items()),
          f"seaward found for beaches facing E, W, N, S and Marconi's 75.8 deg ({res})")
    E, N, a, s = beach(130.0)
    m = (np.abs(a) < 20) & (s > 0) & (s < 40)
    az, how = ss.seaward_azimuth(E[m], N[m], 1.2 - 0.05 * s[m])
    check(how == "plane fit" and abs((az - 130 + 180) % 360 - 180) < 3,
          f"a patch about as long as wide: the downhill direction of a plane ({az:.1f}, {how})")
    res = {}
    for f, al, sl in ((75.8, 24, 40), (75.8, 20, 40), (90.0, 16, 40), (0.0, 20, 40), (200.0, 18, 40)):
        E, N, a, s = beach(f)
        m = (a > 0) & (a < al) & (s > 0) & (s < sl)
        az, how = ss.seaward_azimuth(E[m], N[m], 1.2 - 0.05 * s[m])
        res[(f, al, sl)] = (round(az, 1), how.split(" (")[0], "slope" in how)
    check(all(abs((v[0] - k[0] + 180) % 360 - 180) < 3 and v[2] for k, v in res.items()),
          f"a patch longer across the beach than along it (a narrow view): the long axis, pointed downhill, not 90 deg "
          f"off ({res})")
    for f in (0, 30, 45, 135, 160, 225, 315, 350):
        E, N, a, s = beach(float(f))
        m = (a > -90) & (a < 130) & (s > 0) & (s < 40)
        res[f] = ss.seaward_azimuth(E[m], N[m], 1.2 - 0.05 * s[m])
    check(all(abs((res[f][0] - f + 180) % 360 - 180) < 3 and res[f][1] == "principal axes"
              for f in (0, 30, 45, 135, 160, 225, 315, 350)),
          "... and a long band at 0, 30, 45, 135, 160, 225, 315, 350 deg keeps its minor axis")
    E, N, a, s = beach(90.0)
    m = (a > -90) & (a < 130) & (s > 0) & (s < 40)
    g = geo_utm.grid_convergence_deg(float(E[m].mean()), float(N[m].mean()), EPSG)
    az, how = ss.seaward_azimuth(E[m], N[m], 1.2 - 0.05 * s[m], facing=200.0, epsg=EPSG)
    check(how == "STORM_FACING" and abs(az - (200.0 + g)) < 1e-6 and 0.3 < g < 1.0,
          f"STORM_FACING (deg true) is used instead, turned to grid north ({az:.2f} = 200 + {g:.2f})")
    # through the whole input path: the profile falls toward the ocean
    cfg = ss.load_cfg(Path(tmp))
    ok = []
    for f in (90.0, 270.0, 0.0, 180.0):
        pre, post = beach_pair("erosion", facing=f)
        dd = Path(tmp) / f"dir_{int(f)}"
        st, tx = compare_quiet(write_stem(dd / "dem_a", pre, PRE_W), write_stem(dd / "dem_b", post, POST7_W), dd)
        diff, h = dem_change.read_grid(f"{st}_diff.asc")
        sig, _ = dem_change.read_grid(f"{st}_sig.asc")
        pf, hp = dem_change.read_grid(str(dd / "dem_a_dem.asc"))
        inp = ss.common_inputs(diff, sig, h, pf, hp, cfg, Path(tmp), Path(tmp) / "none", ss.summary_record(
            ss.headline_numbers(diff, sig, 2.0), tx), EPSG)
        pr = inp["profile"]
        falls = len(pr["x"]) > 10 and np.polyfit(pr["x"], pr["pre"], 1)[0] < -0.04 and pr["x"][-1] > 30
        lower = np.mean(np.array(pr["post"]) - np.array(pr["pre"])) < -0.05
        ok.append((f, round(inp["az"], 1), bool(falls and lower)))
    check(all(x[2] and abs((x[1] - x[0] + 180) % 360 - 180) < 3 for x in ok),
          f"the profile (cells binned one cell wide toward the ocean) falls seaward and shows the cut, facing E, W, "
          f"N, S ({ok})")
    cfg2 = dict(cfg, STORM_FACING=270.0)
    pre, post = beach_pair("erosion", facing=90.0)
    dd = Path(tmp) / "dir_90"
    st = dd / "change_a_to_b"
    diff, h = dem_change.read_grid(f"{st}_diff.asc")
    sig, _ = dem_change.read_grid(f"{st}_sig.asc")
    pf, hp = dem_change.read_grid(str(dd / "dem_a_dem.asc"))
    inp = ss.common_inputs(diff, sig, h, pf, hp, cfg2, Path(tmp), Path(tmp) / "none",
                           ss.summary_record(ss.headline_numbers(diff, sig, 2.0), ""), EPSG)
    check(inp["az_how"] == "STORM_FACING" and abs(inp["az"] - 270.5) < 0.6
          and np.polyfit(inp["profile"]["x"], inp["profile"]["pre"], 1)[0] > 0.04,
          f"... a (wrong) STORM_FACING overrides the grids: the profile then rises toward its 'ocean' "
          f"({inp['az']:.1f})")
    pre, post = beach_pair("erosion", narrow=True)
    dd = Path(tmp) / "dir_narrow"
    st, tx = compare_quiet(write_stem(dd / "dem_a", pre, PRE_W), write_stem(dd / "dem_b", post, POST7_W), dd)
    diff, h = dem_change.read_grid(f"{st}_diff.asc")
    sig, _ = dem_change.read_grid(f"{st}_sig.asc")
    pf, hp = dem_change.read_grid(str(dd / "dem_a_dem.asc"))
    inp = ss.common_inputs(diff, sig, h, pf, hp, cfg, Path(tmp), Path(tmp) / "none",
                           ss.summary_record(ss.headline_numbers(diff, sig, 2.0), tx), EPSG)
    pr = inp["profile"]
    check(abs((inp["az"] - 75.8 + 180) % 360 - 180) < 3 and len(pr["x"]) > 10 and pr["x"][-1] > 30
          and np.polyfit(pr["x"], pr["pre"], 1)[0] < -0.04,
          f"... through the input path (a 22 m wide view of a beach facing 75.8 deg): seaward {inp['az']:.1f} deg, the "
          f"profile runs across the beach and falls toward the ocean")


# ---------------------------------------------------------------------
# c. the caution banner
# ---------------------------------------------------------------------

def test_cautions(tmp):
    print("c. the caution banner")
    base = new_base(tmp, "caution")
    lines, lods = {}, {}
    for name, kw in (("none", {}), ("uniform", {"shift": -0.2, "kind": "none"}), ("few", {"small": True}),
                     ("setup", {"setup_flag": True}), ("turned", {"turned": ["c2"]}), ("drift", {"drift": 0.25}),
                     ("drift_small", {"drift": 0.02})):
        ed = make_event(base, f"2026-11-10_{name}", parts=("post7",), **kw)
        r = ss.event_numbers(ed, "post7")
        lines[name], lods[name] = r["cautions"], r["headline"]["lod_median_m"]
    check(lines["none"] == [] and lines["drift_small"] == [], "no caution line without a trigger (a drift under the LoD "
                                                              "is none)", lines["none"] + lines["drift_small"])
    want = {"uniform": "moved the same way, down by about 0.20 m: this looks more like a water-level or camera error "
                       "than sand moving; check before sharing",
            "few": "cells could be compared (fewer than 50)",
            "setup": f"wave setup alone could shift the heights by about 20 cm, more than the "
                     f"{ss.cm_of(lods['setup'])} cm the method can tell apart",
            "turned": "Camera c2 changed its aim after the storm",
            "drift": "rebuilt today, differs from the one first built by 0.25 m"}
    for k, w in want.items():
        check(len(lines[k]) == 1 and w in lines[k][0], f"caution: {k} gives its own line", lines[k])
    a = ss.caution_lines("", {"flag": True, "c_error_25pct_m": 0.07}, lod=0.058)
    b = ss.caution_lines("", {"flag": True, "c_error_25pct_m": 0.061}, lod=0.058)
    h = {k: v.replace(ss.NBSP, " ") for k, v in ss.headline_texts(
        {"cells_compared": 100, "erosion": {"cells": 0, "area_m2": 0.0, "volume_m3": 0.0}, "accretion": {
            "cells": 0, "area_m2": 0.0, "volume_m3": 0.0}, "lod_median_m": 0.058}, "Little measurable change").items()}
    check("about 7 cm, more than the 6 cm the method can tell apart" in a[0]
          and "about 6.1 cm, more than the 5.8 cm the method can tell apart" in b[0]
          and "smaller than about 6 cm cannot be told" in h["share"],
          f"the setup caution in cm, as the headline's noise limit: never '0.05 m, more than the noise' beside "
          f"'about 6 cm' ({a[0][80:150]} / {b[0][80:155]})")
    pre_dates, post_dates = sw.drange(*PRE_W), sw.drange(*POST7_W)
    flags = {"c1": {pre_dates[2]: "moved 0.8", post_dates[2]: "moved 0.8"}, "c2": {}}
    check(ss.turned_cameras(flags, pre_dates, post_dates) == [],
          "a camera marked moved in both windows is not a caution (do_change's rule)")
    ed = make_event(base, "2026-11-10_many", parts=("post7",), shift=-0.2, kind="none", setup_flag=True,
                    turned=["c1"], drift=0.3)
    c = ss.event_numbers(ed, "post7")
    IN_SHORT.extend(c["in_short"])
    check(len(c["cautions"]) == 4 and sum(ln.startswith("CAUTION: ") for ln in c["in_short"]) == 4,
          "four triggers: four lines, and four CAUTION lines in the email's IN SHORT", c["cautions"])


# ---------------------------------------------------------------------
# d. an event folder; e. the KMZ
# ---------------------------------------------------------------------

def png_size(p):
    from PIL import Image
    with Image.open(p) as im:
        return im.size


def first_look_tags(cfg):
    """The post3 tag promises only what storm_watch.try_post7 will make."""
    fp = "2026-11-12"
    E0 = {"first_post": fp, "observed": {}}

    def tag(E, pb):
        return ss.first_look_tag(E, cfg, fp, pb, 3).split("; ", 1)[1]
    cut = {"cut_state": "cut", "cut_date": "2026-11-14"}
    got = {"ahead": tag(E0, "2026-11-14"), "day": tag(E0, "2026-11-17"), "whole": tag(E0, "2026-11-18"),
           "cut_at": tag({"first_post": fp, "observed": cut}, "2026-11-14"),
           "pending_at": tag({"first_post": fp, "observed": dict(cut, cut_state="pending")}, "2026-11-14"),
           "cut_later": tag({"first_post": fp, "observed": dict(cut, cut_date="2026-11-16")}, "2026-11-14"),
           "same": tag(dict(E0, post7={"status": "same as post3", "window": [fp, "2026-11-18"]},
                            change={"post7": {"status": "no map", "why": "same"}}), "2026-11-18"),
           "longer": tag(dict(E0, post7={"status": "built", "window": [fp, "2026-11-20"]},
                              change={"post7": {"status": "map"}}), "2026-11-14")}
    want = {"ahead": "the 7-day map follows in about 4 days", "day": "the 7-day map follows in a day or two",
            "whole": "they took the whole 7-day window: this is the only post-storm map",
            "cut_at": "the next storm came right after: this is the only post-storm map",
            "pending_at": "the next storm came right after: this may be the only post-storm map",
            "cut_later": "a longer map (to 16 Nov, before the next storm) should follow in about 2 days",
            "same": "no longer post-storm map was made: this is the only one",
            "longer": "a longer map (12–20 Nov 2026) has followed"}
    bad = {k: got[k] for k in want if got[k] != want[k]}
    check(not bad, "the FIRST LOOK tag never promises a 7-day map that will not come: the whole window used, the next "
                   "storm's cut at or after the first look, post7 decided", bad)

    class Ctx:
        pass
    ctx = Ctx()
    ctx.cfg = cfg
    gi = {"latest": "2026-11-25", "counts": {d: {"c1": 99} for d in ("2026-11-12", "2026-11-15", "2026-11-18")}}
    E = {"first_post": fp, "observed": {}, "post3": {"status": "built", "window": [fp, "2026-11-18"]}}
    Ec = {"first_post": fp, "observed": dict(cut), "post3": {"status": "built", "window": [fp, "2026-11-14"]}}
    gc = {"latest": "2026-11-25", "counts": {d: {"c1": 99} for d in ("2026-11-12", "2026-11-13", "2026-11-14")}}
    d1, d2 = sw.try_post7(ctx, {}, E, gi, None), sw.try_post7(ctx, {}, Ec, gc, None)
    check(d1 and d2 and E["post7"]["status"] == Ec["post7"]["status"] == "same as post3",
          "... as storm_watch.try_post7 decides: those two cases are 'same as post3' (no 7-day map)",
          (E.get("post7"), Ec.get("post7")))


def waves_lock(tmp, cfg):
    """The waves read under owg.sh's lock (logs/owg.lock, when it exists); read without it after the wait."""
    base = new_base(tmp, "lock")
    (base / "logs").mkdir()
    lock = base / "logs/owg.lock"
    lock.write_text("")
    h0, h1 = sw.date_hour0("2026-11-03"), sw.date_hour0("2026-11-14") + 23
    bands = [("Before", h0, sw.date_hour0("2026-11-10")), ("After", sw.date_hour0("2026-11-12"), h1)]
    calls, real = [], sw.take_lock

    def spy(path, wait_s=0.0, **kw):
        calls.append((str(path), wait_s))
        return real(path, wait_s, **kw)
    notes = []
    sw.take_lock = spy
    try:
        w = ss.wave_series(base, cfg, h0, h1, bands, notes)
    finally:
        sw.take_lock = real
    f = sw.take_lock(lock, 0)
    check(calls == [(str(lock), ss.OWG_LOCK_WAIT_S)] and w is not None and not notes and f is not None,
          f"the waves are read under owg.sh's lock (waited for up to {ss.OWG_LOCK_WAIT_S:g} s), released after ({calls})")
    keep, notes2 = ss.OWG_LOCK_WAIT_S, []
    try:
        ss.OWG_LOCK_WAIT_S = 0.3
        t0 = datetime.now()
        w2 = ss.wave_series(base, cfg, h0, h1, bands, notes2)
        took = (datetime.now() - t0).total_seconds()
    finally:
        ss.OWG_LOCK_WAIT_S = keep
        sw.release_lock(f)
    check(w2 is not None and len(notes2) == 1 and "owg.sh held logs/owg.lock" in notes2[0] and took < 5,
          f"owg.sh holding it past the wait: read without it, and a note ({notes2})")
    base2 = new_base(tmp, "nolock")
    w3 = ss.wave_series(base2, cfg, h0, h1, bands, [])
    check(w3 is not None and not (base2 / "logs").exists(), "no logs/owg.lock: read as before, nothing created")


def gray(img, x, y):
    return float(np.mean(img[int(y), int(x), :3]))


def legend_grays(tmp):
    """No photo: the map's 'measured, no clear change' veil and the unmeasured pre-storm shading are told apart, and
    each legend sample looks like its own part of the map (the 'not measured' one is not a white the map lacks)."""
    from PIL import Image
    base = new_base(tmp, "partial", waves=False)
    ed = make_event(base, parts=("post7",), post_trim=30.0)
    inp = ss.event_inputs(ed, "post7", base, ss.load_cfg(base), base / "basemap", EPSG)
    out = Path(tmp) / "partial.png"
    lay = ss.draw_page(inp, out)
    img = np.asarray(Image.open(str(out)).convert("RGB")).astype(float)
    x0, top, x1, bot = lay["map_bbox_px"]
    e0, e1, n0, n1 = lay["map_extent"]
    h = inp["h"]
    Ec, Nc = ss.cell_centers(h, inp["diff"].shape)
    ok, sok = np.isfinite(inp["diff"]), np.isfinite(inp["sig"])
    pre = inp["pre"]

    def interior(m):                 # cells whose 3 x 3 neighborhood is all in m: away from the outline
        k = m.copy()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                k &= np.roll(np.roll(m, dr, 0), dc, 1)
        return k

    def at(m):
        xs = x0 + (Ec[m] - e0) / (e1 - e0) * (x1 - x0)
        ys = top + (n1 - Nc[m]) / (n1 - n0) * (bot - top)
        return float(np.median([gray(img, x, y) for x, y in zip(xs, ys)])) if xs.size else float("nan")
    measured = at(interior(ok & ~sok))
    unmeasured = at(interior(np.isfinite(pre) & ~ok))

    def sample(k, half=None):
        a, t, b, u = lay["legend_px"][k]
        if half == "right":
            a = (a + b) / 2
        return float(np.median(img[int(t) + 3:int(u) - 3, int(a) + 3:int(b) - 3, :3]))
    ns, none_r = sample("ns"), sample("none", "right")
    check(unmeasured - measured >= 30 and abs(ns - measured) < abs(ns - unmeasured)
          and abs(none_r - unmeasured) < abs(none_r - measured) and abs(none_r - unmeasured) <= 15
          and sample("none") < 250,
          f"no photo: measured-no-change {measured:.0f} and the unmeasured pre-storm shading {unmeasured:.0f} (gray "
          f"levels) are told apart; the legend's samples ({ns:.0f}, not measured {none_r:.0f}) each match their own")


def test_event(tmp):
    print("d. an event folder (storm_watch.py's call)")
    base = new_base(tmp, "event", photo=True)
    ed = make_event(base)
    before = tree(base)
    rc, out = run_main(["--event-dir", ed, "--part", "post3", "--base", base])
    after = tree(base)
    new = sorted(p for p in after if p not in before)
    changed = sorted(p for p in before if p in after and before[p] != after[p])
    rel = f"archive/storm_watch/events/{ed.name}/change_post3/"
    check(rc == 0 and new == [rel + f"storm_summary_post3.{x}" for x in ("json", "kmz", "png")] and not changed,
          f"--event-dir --part post3: the page, the KMZ and the .json in change_post3/, nothing else written ({new})",
          out[-600:])
    png = ed / "change_post3/storm_summary_post3.png"
    size = png_size(png) if png.exists() else (0, 0)
    check(size[0] == 1600 and 1000 <= size[1] <= 1100 and png.stat().st_size < 3e6,
          f"the page: 1600 px wide, about 1000 px tall, under 3 MB ({size}, {png.stat().st_size / 1e6:.2f} MB)")
    js = json.loads((ed / "change_post3/storm_summary_post3.json").read_text())
    cs = json.loads((ed / "change_post3/change_summary.json").read_text())
    check(js["headline"]["erosion"] == cs["erosion"] and js["headline"]["accretion"] == cs["accretion"]
          and js["headline"]["net_m3"] == cs["net_m3"] and js["verdict"] == "Mostly erosion"
          and js["png"] == png.name and js["kmz"] == "storm_summary_post3.kmz",
          "its .json: the same sums as change_summary.json, the verdict, the files")
    cfg = ss.load_cfg(base)
    inp3 = ss.event_inputs(ed, "post3", base, cfg, base / "basemap", EPSG)
    inp7 = ss.event_inputs(ed, "post7", base, cfg, base / "basemap", EPSG)
    check(inp3["tag"] == "FIRST LOOK: 3 usable days after the storm; the 7-day map (12–18 Nov 2026) has followed"
          and inp7["tag"] is None,
          f"the post3 page carries the FIRST LOOK tag (redrawn once the 7-day map exists: it says so), post7's none "
          f"({inp3['tag']})")
    first_look_tags(cfg)
    check(inp3["title"] == "Marconi Beach after the storm of 10–11 Nov 2026"
          and inp3["subtitle"] == "Camera survey of the intertidal beach: before (3–9 Nov 2026) and after "
                                  "(12–14 Nov 2026)",
          f"the title in the station's local dates, the windows in the subtitle ({inp3['title']})")
    check(inp3["photo"] is not None and inp3["photo_text"].startswith("Photo: MassGIS 2023 orthophoto (flown April "
                                                                       "2023); the beach has changed since"),
          f"over the aerial photo (dem_aerial.find_photo, fetch_aerial's files): {inp3['photo_text'][:70]}")
    wv = inp3["waves"]
    hs_max = float(np.nanmax(wv["hs"])) if wv else 0
    check(wv is not None and abs(wv["peak"]["hs"] - hs_max) < 1e-9 and 3.6 <= hs_max < 3.8
          and wv["peak"]["text"] == f"Peak {hs_max:.1f} m, 10 Nov 15:00"
          and [b[0] for b in wv["bands"]] == ["Before", "Storm", "After"] and wv["tz"] == "EST"
          and len(wv["hs"]) == 12 * 24,
          f"the waves: 3 Nov to 14 Nov hourly, the Before / Storm / After bands, the peak in local time "
          f"({wv and wv['peak']})")
    check("Photo credit: MassGIS" in inp3["footer"][2]
          and "−0.8 to +1.0 m NAVD88 at CACO-05" in inp3["footer"][0] and "GPS or drone survey" in inp3["footer"][0]
          and "change_summary.json" in inp3["footer"][2],
          "the footer: intertidal only (a GPS or drone survey for the rest), the station, the technical files")
    lay = ss.draw_page(inp7, Path(tmp) / "p7.png")
    LAYS.append(lay)
    e, pe = lay["map_extent"], lay["photo_extent"]
    check(lay["photo"] and 1000 <= png_size(Path(tmp) / "p7.png")[1] <= 1100 and lay["layout"] == "landscape"
          and pe[0] <= e[0] and e[1] <= pe[1] and pe[2] <= e[2] and e[3] <= pe[3] and lay["ocean"] is not None,
          f"the post7 page: no tag, about 1000 px tall, a landscape map inside the photo ({lay['size_px']})")
    tx7 = inp7["rec"]["texts"]
    drawn = " ".join(lay["texts"]).replace(ss.NBSP, " ")
    meth = ss.method_text(inp7["rec"]["headline"])
    i = meth.find("Volumes per meter of beach")
    vol_sentence = meth[i:].replace(ss.NBSP, " ") if i >= 0 else ""
    check(all(tx7[k] and tx7[k] in lay["texts"] for k in ("lost_value", "gained_value", "net", "per_m_caption"))
          and tx7["lost_value"].endswith("m³/m") and tx7["net"].startswith("Net: ")
          and tx7["per_m_caption"] == "How much sand, in m³/m (cubic meters per meter of beach):"
          and " ".join(tx7["lost_sub"].replace(ss.NBSP, " ").split()) in drawn
          and tx7["change"].replace(ss.NBSP, " ") in drawn
          and "the most in one place: " in tx7["change"]
          and re.match(r"Volumes per meter of beach cover only the measured intertidal width \(about [\d.]+ m across "
                       r"here\), not the whole beach profile: not a sediment budget\.$", vol_sentence)
          and vol_sentence in drawn,
          f"the page draws the headline in m3/m: the caption with the unit in words, the tiles ({tx7['lost_value']} / "
          f"{tx7['gained_value']}) and their small lines, the net ({tx7['net']}), the most in one place, and the "
          f"footer's width ({vol_sentence[:90]})")
    old = {k: v for k, v in inp7["rec"]["headline"].items() if k not in ss.PER_M_KEYS}
    rec_old = ss.summary_record(old, "")
    inp_old = dict(inp7, rec=rec_old, footer=[inp7["footer"][0], ss.method_text(old), inp7["footer"][2]])
    lay_o = ss.draw_page(inp_old, Path(tmp) / "p7_old.png")
    k_o = ss.write_kmz(inp_old, Path(tmp) / "p7_old.kmz")
    with zipfile.ZipFile(str(Path(tmp) / "p7_old.kmz")) as z:
        kml_o = z.read("doc.kml").decode()
    LAYS.append(lay_o)
    KML.extend(k_o["legend_texts"] + [kml_o])
    IN_SHORT.extend(inp3["rec"]["in_short"] + inp7["rec"]["in_short"])
    check(png_size(Path(tmp) / "p7_old.png")[0] == 1600 and k_o["bytes"] > 0
          and any("m³" in t for t in lay_o["texts"]) and not any("m³/m" in t for t in lay_o["texts"])
          and "m³/m" not in kml_o and not any("m3/m" in x for x in rec_old["in_short"]),
          "a record written before the volumes per meter (no m3/m in its headline) still draws its page and KMZ, in m3")

    run_main(["--event-dir", ed, "--part", "post7", "--base", base])
    kml = {}
    for part in ("post3", "post7"):
        with zipfile.ZipFile(str(ed / f"change_{part}/storm_summary_{part}.kmz")) as z:
            kml[part] = z.read("doc.kml").decode()
    kns = "{http://www.opengis.net/kml/2.2}"
    n3, n7 = (ET.fromstring(kml[part]).find(f"{kns}Document/{kns}name").text for part in ("post3", "post7"))
    d3 = kml["post3"]
    KML.extend(kml.values())
    check(n3 == "Marconi Beach after the storm of 10–11 Nov 2026 (first look: 12–14 Nov 2026)"
          and n7 == "Marconi Beach after the storm of 10–11 Nov 2026 (after: 12–18 Nov 2026)"
          and "FIRST LOOK: 3 usable days" in d3 and "before (3–9 Nov 2026) and after (12–14 Nov 2026)" in d3,
          f"Google Earth's layers say which map they are: post3's a first look, with its dates ({n3} / {n7})")

    print("   the waves under owg.sh's lock")
    waves_lock(tmp, cfg)

    print("   no photo, no waves")
    base2 = new_base(tmp, "plain", waves=False)
    ed2 = make_event(base2, parts=("post7",))
    rc, out = run_main(["--event-dir", ed2, "--base", base2])
    inp = ss.event_inputs(ed2, "post7", base2, ss.load_cfg(base2), base2 / "basemap", EPSG)
    check(rc == 0 and (ed2 / "change_post7/storm_summary_post7.png").exists() and inp["photo"] is None
          and inp["photo_text"].startswith("No aerial photo on this station") and inp["waves"] is None,
          "no photo and no wave record: the page is still drawn (light background and the pre DEM's shading; "
          "the waves panel says so)", out[-400:])
    lay = ss.draw_page(inp, Path(tmp) / "plain.png")
    LAYS.append(lay)
    check(not lay["photo"], "... and it says it drew no photo")
    legend_grays(tmp)

    print("   a deep cut into a few % of the beach")
    base5 = new_base(tmp, "scarp")
    ed5 = make_event(base5, parts=("post7",), kind="scarp")
    inp = ss.event_inputs(ed5, "post7", base5, ss.load_cfg(base5), base5 / "basemap", EPSG)
    lab = ss.profile_same_text(inp["profile"], True)
    check(inp["rec"]["verdict"] == "Erosion in places" and lab and "the changes are in places: see the map" in lab
          and ss.profile_same_text(inp["profile"], False) == "Before and after: the same within a few cm",
          f"the page's verdict is 'Erosion in places', and the typical profile (the same) says the changes in places "
          f"are on the map ({inp['rec']['verdict']}; {lab!r})")

    print("e. the KMZ")
    kmz = ed / "change_post3/storm_summary_post3.kmz"
    with zipfile.ZipFile(str(kmz)) as z:
        names = z.namelist()
        kml = z.read("doc.kml").decode()
        img = z.read("change.png")
    root = ET.fromstring(kml)
    ns = {"k": "http://www.opengis.net/kml/2.2", "gx": "http://www.google.com/kml/ext/2.2"}
    quad = root.find(".//k:GroundOverlay/gx:LatLonQuad/k:coordinates", ns)
    check(names[0] == "doc.kml" and "change.png" in names and "legend.png" in names
          and root.find(".//k:ScreenOverlay", ns) is not None and quad is not None and kmz.stat().st_size < 1e6,
          f"a zip, doc.kml first, a GroundOverlay (gx:LatLonQuad) and a legend ScreenOverlay; small "
          f"({kmz.stat().st_size / 1e3:.0f} kB, {names})")
    pts = [tuple(map(float, c.split(","))) for c in quad.text.split()]
    diff, h = dem_change.read_grid(str(ed / (cs["stem"] + "_diff.asc")))
    ok = np.isfinite(diff)
    rows, cols = np.flatnonzero(ok.any(axis=1)), np.flatnonzero(ok.any(axis=0))
    x0, x1 = h["xllcorner"] + cols[0] * 2.0, h["xllcorner"] + (cols[-1] + 1) * 2.0
    y0, y1 = h["yllcorner"] + rows[0] * 2.0, h["yllcorner"] + (rows[-1] + 1) * 2.0
    lon, lat = geo_utm.utm_to_lonlat(np.array([x0, x1, x1, x0]), np.array([y0, y0, y1, y1]), EPSG)
    back = [geo_utm.lonlat_to_utm(p[0], p[1], EPSG) for p in pts]
    err = max(np.hypot(float(e) - X, float(n) - Y) for (e, n), X, Y in zip(back, [x0, x1, x1, x0], [y0, y0, y1, y1]))
    check(len(pts) == 4 and np.allclose([p[0] for p in pts], lon, atol=1e-7)
          and np.allclose([p[1] for p in pts], lat, atol=1e-7) and err < 0.05
          and 41.8 < min(p[1] for p in pts) < 42.0 and -70.0 < min(p[0] for p in pts) < -69.9,
          f"its corners: the compared cells' bounds in latitude/longitude (geo_utm), back to UTM within {err:.3f} m")
    from PIL import Image
    a = np.asarray(Image.open(io.BytesIO(img)))
    check(a.shape[2] == 4 and a[..., 3].min() == 0 and a[..., 3].max() >= 230,
          "the overlay is RGBA: colored cells opaque, nothing where nothing was compared")
    t3 = {k: v.replace(ss.NBSP, " ") for k, v in inp3["rec"]["texts"].items()}
    hl3 = js["headline"]
    check("m³/m (cubic meters per meter of beach; " in d3.replace(ss.NBSP, " ") and t3["lost"] in d3.replace(
        ss.NBSP, " ") and t3["net_sentence"] in d3.replace(ss.NBSP, " ") and "the most in one place: " in d3
          and "Volumes per meter of beach cover only the measured intertidal width" in d3 and "light gray" in d3,
          f"the KMZ's description in m3/m too: the sand lost and gained, the net, the most in one place ({t3['lost']})")
    check(all(k in hl3 for k in ss.PER_M_KEYS) and hl3["length_m"] > 200 and hl3["erosion_m3_per_m"] > 0
          and abs(hl3["erosion_m3_per_m"] * hl3["length_m"] - abs(hl3["erosion"]["volume_m3"])) <= 0.051
          and js["color_limit_m"] == 0.5 and "colour_limit_m" not in js and js["headline"]["erosion"] == cs["erosion"],
          f"storm_summary_post3.json: the volumes per meter beside the totals (kept), color_limit_m "
          f"({hl3['erosion_m3_per_m']} m3/m x {hl3['length_m']} m)")
    strip_map(tmp)


def strip_map(tmp):
    """The real-like strip (450 m by 12 m, north-south, a beach facing east; the photo as fetch_aerial.py fetches it:
    the DEM's cells and the cameras, 80 m around them): the map stays inside the photo (a portrait map, every compared
    cell in view), OCEAN over the photo's sea; and the same without a photo."""
    from PIL import Image
    print("   the real-like strip: the map inside the photo")
    out = {}
    for name, photo in (("strip", True), ("strip_plain", False)):
        base = new_base(tmp, name, photo=photo, facing=90.0, photo_bbox=STRIP_PHOTO, photo_off=STRIP_OFF)
        ed = make_event(base, parts=("post7",), grids=strip_pair(), origin=STRIP0, spread=0.24)
        inp = ss.event_inputs(ed, "post7", base, ss.load_cfg(base), base / "basemap", EPSG)
        png = Path(tmp) / f"{name}.png"
        lay = ss.draw_page(inp, png)
        LAYS.append(lay)
        out[name] = (inp, lay, np.asarray(Image.open(str(png)).convert("RGB")).astype(int))
    inp, lay, img = out["strip"]
    e, pe = lay["map_extent"], lay["photo_extent"]
    h, ok = inp["h"], np.isfinite(inp["diff"])
    Ec, Nc = ss.cell_centers(h, ok.shape)
    c = h["cellsize"]
    data = (Ec[ok].min() - c / 2, Ec[ok].max() + c / 2, Nc[ok].min() - c / 2, Nc[ok].max() + c / 2)
    old_w = (data[3] - data[2] + 2 * ss.MAP_MARGIN_M) / (5.6 / 8.05)          # the old landscape extent's width
    hl = inp["rec"]["headline"]
    check(abs(hl["length_m"] - 450) <= 5 and abs(hl["width_m"] - 12) < 0.5 and old_w > 2.5 * (pe[1] - pe[0])
          and abs(inp["az"] - 90) < 3,
          f"the strip: {hl['length_m']:g} m of measured beach, {hl['width_m']:g} m across; the old landscape map would "
          f"have been {old_w:.0f} m wide over a {pe[1] - pe[0]:.0f} m photo")
    inside = pe[0] - 1e-6 <= e[0] and e[1] <= pe[1] + 1e-6 and pe[2] - 1e-6 <= e[2] and e[3] <= pe[3] + 1e-6
    in_view = (e[0] + 5 <= data[0] and data[1] <= e[1] - 5 and e[2] + 5 <= data[2] and data[3] <= e[3] - 5)
    x0, top, x1, bot = (int(round(v)) for v in lay["map_bbox_px"])
    face = np.array([int(ss.PLAIN_FACE[i:i + 2], 16) for i in (1, 3, 5)])
    blank = float(np.mean(np.all(np.abs(img[top + 2:bot - 2, x0 + 2:x1 - 2] - face) <= 3, axis=2)))
    check(lay["layout"] == "portrait" and inside and in_view and blank < 0.002 and (x1 - x0) < (bot - top),
          f"the map stays inside the photo (extent {e[0]:.0f}-{e[1]:.0f} E in the photo's {pe[0]:.0f}-{pe[1]:.0f}), "
          f"north up in a portrait panel, every compared cell in view with a margin; no blank margin "
          f"({100 * blank:.2f} % of the map's pixels the plain background)")
    oc = lay["ocean"]
    sea_x = CAM[0] + STRIP_OFF + 44.0                                          # the synthetic photo's sea starts here
    check(oc is not None and oc[0] - oc[2] / 2 > max(data[1], sea_x) and oc[0] + oc[2] / 2 <= min(e[1], pe[1])
          and e[2] < oc[1] - oc[3] / 2 and oc[1] + oc[3] / 2 < e[3],
          f"OCEAN over the photo's sea: seaward of every compared cell, inside the map and the photo "
          f"({oc and round(oc[0] - oc[2] / 2)}-{oc and round(oc[0] + oc[2] / 2)} E; the data end at "
          f"{data[1]:.0f}, the sea starts at {sea_x:.0f})")
    inp2, lay2, _ = out["strip_plain"]
    oc2, e2 = lay2["ocean"], lay2["map_extent"]
    check(not lay2["photo"] and lay2["layout"] == "portrait" and oc2 is not None and oc2[0] - oc2[2] / 2 > data[1]
          and e2[0] <= oc2[0] - oc2[2] / 2 and oc2[0] + oc2[2] / 2 <= e2[1],
          "... without a photo: the same portrait map, OCEAN over the background seaward of the data")
    ocean_in_photo(tmp, data)
    strip_facing(tmp)


def ocean_in_photo(tmp, data):
    """OCEAN never past the photo's edge, though the map goes past it (the compared cells and their margin do), and
    turned along the shore when the sea in the photo is too narrow for it level (fetch_aerial.py run with a small
    --margin)."""
    print("   OCEAN inside the photo, turned on its side when the sea is narrow")
    # ocean_spot itself: the map runs 60 m seaward of the strip, the photo only 25 m: the label stays in the photo
    diff, sig, pre, hdr = strip_grids(0.0)
    ok = np.isfinite(diff)
    Ec, Nc = ss.cell_centers(hdr, ok.shape)
    x1, y0, y1 = Ec[ok].max() + 1, Nc[ok].min() - 1, Nc[ok].max() + 1
    ext, photo = (x1 - 200, x1 + 60, y0 - 20, y1 + 20), (x1 - 300, x1 + 25, y0 - 50, y1 + 50)
    free = ss.ocean_spot(ext, ok, hdr, 90.0, (10.0, 4.0))
    held = ss.ocean_spot(ext, ok, hdr, 90.0, (10.0, 4.0), inside=photo)
    check(free is not None and held is not None and free[0] + 5 > photo[1] and x1 < held[0] - 5
          and held[0] + 5 <= photo[1],
          f"ocean_spot: a map running past the photo's seaward edge puts the label inside the photo, seaward of the "
          f"data (at {held and round(held[0] - x1)} m from the data's edge; the photo ends at 25 m; "
          f"{free and round(free[0] - x1)} m without the photo)")
    got = {}
    for name, sea in (("strip_sea10", 10.0), ("strip_sea30", 30.0)):
        bb = (CAM[0] - 80.0, CAM[0] + 72.0 + sea, CAM[1] - 225.0 - 80.0, CAM[1] + 225.0 + 80.0)
        base = new_base(tmp, name, photo=True, facing=90.0, photo_bbox=bb, photo_off=STRIP_OFF)
        ed = make_event(base, parts=("post7",), grids=strip_pair(), origin=STRIP0, spread=0.24)
        inp = ss.event_inputs(ed, "post7", base, ss.load_cfg(base), base / "basemap", EPSG)
        lay = ss.draw_page(inp, Path(tmp) / f"{name}.png")
        LAYS.append(lay)
        got[name] = lay
    ins = []
    for name, lay in got.items():
        oc, pe, e = lay["ocean"], lay["photo_extent"], lay["map_extent"]
        ins.append(oc is None or (pe[0] <= oc[0] - oc[2] / 2 and oc[0] + oc[2] / 2 <= pe[1]
                                  and pe[2] <= oc[1] - oc[3] / 2 and oc[1] + oc[3] / 2 <= pe[3]))
    l10, l30 = got["strip_sea10"], got["strip_sea30"]
    oc = l30["ocean"]
    check(all(ins) and l10["map_extent"][1] > l10["photo_extent"][1]
          and oc is not None and l30["ocean_rotation"] == 90 and oc[3] > 2 * oc[2]
          and oc[0] - oc[2] / 2 > data[1] and oc[0] + oc[2] / 2 <= min(l30["photo_extent"][1], l30["map_extent"][1]),
          f"the photo ending 30 m seaward of the strip: OCEAN turned along the shore, over the photo's sea "
          f"({oc and round(oc[0] - oc[2] / 2 - data[1])}-{oc and round(oc[0] + oc[2] / 2 - data[1])} m from the data's "
          f"edge); 10 m (the map going past the photo): never one on the blank margin ({l10['ocean']})")


def strip_facing(tmp):
    """STORM_FACING through an event's numbers (event_numbers, storm_watch's call) and storm_watch's own step: the
    m3/m along the beach it sets, the same as the page's profile."""
    from types import SimpleNamespace
    print("   STORM_FACING through the event's numbers and storm_watch's step")
    base = new_base(tmp, "strip_facing", waves=False)
    ed = make_event(base, parts=("post7",), grids=strip_pair(), origin=STRIP0, spread=0.24)
    L = {k: ss.event_numbers(ed, "post7", cfg, EPSG)["headline"]["length_m"]
         for k, cfg in (("auto", {}), ("east", {"STORM_FACING": 90.0}), ("north", {"STORM_FACING": 0.0}))}
    notes = []
    ctx = SimpleNamespace(alerts=False, writes=True, events_dir=ed.parent, base=base, settings_path=None,
                          cfg={"STORM_FACING": 0.0}, now=datetime(2026, 11, 19, tzinfo=UTC), note=notes.append,
                          run=lambda argv, log_path=None, timeout=None: (0, ""))
    E = json.loads((ed / "event.json").read_text())
    sw.storm_summary_step(ctx, E, "post7")
    sm = E["change"]["post7"].get("summary") or {}
    hl = sm.get("headline") or {}
    ctx.cfg = {}
    E2 = json.loads((ed / "event.json").read_text())
    sw.storm_summary_step(ctx, E2, "post7")
    hl2 = (E2["change"]["post7"].get("summary") or {}).get("headline") or {}
    check(abs(L["auto"] - 450) <= 5 and L["east"] == L["auto"] and L["north"] <= 20
          and hl.get("length_m") == L["north"] and hl2.get("length_m") == L["auto"]
          and f"along {L['north']:g} m of measured beach" in " ".join(sm.get("in_short") or []),
          f"STORM_FACING sets the axis of the event's m3/m (event_numbers: {L}), and storm_watch's step passes its "
          f"settings on: its IN SHORT along {hl.get('length_m')} m with a (wrong) north, {hl2.get('length_m')} m "
          f"without")


# ---------------------------------------------------------------------
# f. standalone; g. --event and --list
# ---------------------------------------------------------------------

class Opened:
    """Records every path opened while it is in force (builtins.open / io.open)."""

    def __enter__(self):
        self.paths, self._open = [], builtins.open

        def rec(file, *a, **k):
            self.paths.append(str(file))
            return self._open(file, *a, **k)
        builtins.open = io.open = rec
        return self

    def __exit__(self, *exc):
        builtins.open = io.open = self._open


def test_standalone(tmp):
    print("f. standalone: any two DEMs")
    root = Path(tmp) / "alone"
    base = new_base(root, "base")
    dems = base / "archive/dems"
    pre, post = beach_pair("erosion")
    a = write_stem(dems / "dem_2026-11-09_7d", pre, PRE_W)
    b = write_stem(dems / "dem_2026-11-18_7d", post, POST7_W)
    out = root / "mine"
    before = tree(root)
    rc, text = run_main(["--pre", a, "--post", b, "--out", out, "--base", base])
    after = tree(root)
    new = sorted(p for p in after if p not in before)
    changed = sorted(p for p in before if p in after and before[p] != after[p])
    check(rc == 0 and new and all(p.startswith("mine/") for p in new) and not changed
          and {"storm_summary.png", "storm_summary.kmz", "storm_summary.json", "dem_change.txt",
               "change_2026-11-09_7d_to_2026-11-18_7d.png"} <= {Path(p).name for p in new},
          f"--pre/--post --out: the change map, its grids, dem_change.txt, the page, KMZ and .json, all under --out "
          f"and nothing else ({len(new)} new, {changed})", text[-500:])
    inp = ss.standalone_inputs(a, b, root / "again", base, ss.load_cfg(base), base / "basemap", EPSG)
    check("Not rebuilt like for like" in inp["footer"][2] and inp["title"].startswith("Marconi Beach: how the beach "
                                                                                      "changed, 3–9 Nov 2026 to")
          and [x[0] for x in inp["waves"]["bands"]] == ["Before", "Between", "After"],
          "the page says it is not rebuilt like for like; the waves' bands Before / Between / After")
    rc, text = run_main(["--pre", a, "--post", b, "--base", base, "--title", "Test title"])
    dflt = base / "archive/storm_summary/dem_2026-11-09_7d_to_dem_2026-11-18_7d"
    check(rc == 0 and (dflt / "storm_summary.png").exists() and not any(p.name.startswith(("change_", "storm_"))
                                                                         for p in dems.iterdir()),
          "the default --out: archive/storm_summary/<pre>_to_<post>/, never in archive/dems/", text[-300:])
    js = json.loads((dflt / "storm_summary.json").read_text())
    check(js["title"] == "Test title", "--title is the page's title")
    for o in (dems / "x", dems):
        rc, text = run_main(["--pre", a, "--post", b, "--out", o, "--base", base])
        check(rc == 2 and text.count("\n") == 1 and "never inside" in text and (o == dems or not o.exists()),
              f"--out {o.relative_to(root)}: refused (exit 2, one line, nothing written)", text)
    side = root / "side"
    sa = write_stem(side / "dem_a", pre, PRE_W)
    rc, text = run_main(["--pre", sa, "--post", b, "--out", side, "--base", base])
    check(rc == 2 and "never next to the DEMs" in text, "--out next to the DEMs: refused", text)
    rc, text = run_main(["--pre", b, "--post", a, "--out", root / "swapped", "--base", base])
    check(rc == 2 and text.count("\n") == 1 and "is newer than --post" in text and "swap them" in text
          and not (root / "swapped").exists(),
          f"--pre newer than --post (swapped: erosion would read as accretion): refused, exit 2, one line, nothing "
          f"written ({text.strip()[-70:]})")
    c = write_stem(dems / "dem_2026-11-13_7d", post, ("2026-11-07", "2026-11-13"))
    inp = ss.standalone_inputs(a, c, root / "overlap", base, ss.load_cfg(base), base / "basemap", EPSG)
    check(any("share dates (3–9 Nov 2026 and 7–13 Nov 2026)" in x and "understate" in x for x in inp["rec"]["cautions"])
          and any("CAUTION: The before and after maps share dates" in x for x in inp["rec"]["in_short"]),
          "windows that share dates: a caution (the change shows only in part)", inp["rec"]["cautions"])
    check(not any("share dates" in x for x in ss.standalone_inputs(a, b, root / "again2", base, ss.load_cfg(base),
                                                                   base / "basemap", EPSG)["rec"]["cautions"]),
          "... and none for windows apart")

    print("   the blind check's date")
    blind = dems / "dem_2024-10-23_7d"
    with Opened() as op:
        rc, text = run_main(["--pre", blind, "--post", b, "--base", base])
    check(rc == 2 and text.count("\n") == 1 and text.startswith("refused") and not any("2024-10-23" in p or "20241023"
                                                                                      in p for p in op.paths),
          f"a stem named for 2024-10-23: refused, exit 2, one line, nothing named for it opened ({text.strip()})")
    with Opened() as op:
        rc, text = run_main(["--pre", a, "--post", dems / "dem_20241023_x", "--base", base])
    check(rc == 2 and not any("20241023" in p for p in op.paths), "... and one named 20241023", text)
    c = write_stem(dems / "dem_innocent", pre, ("2024-10-20", "2024-10-26"))
    rc, text = run_main(["--pre", c, "--post", b, "--out", root / "x2", "--base", base])
    check(rc == 2 and "2024-10-23" in text and not (root / "x2").exists(),
          "a stem whose _info.json window holds 2024-10-23: refused before anything is written", text)
    bed = base / "archive/storm_watch/events/2024-10-23_obs"
    bed.mkdir(parents=True)
    with Opened() as op:
        rc, text = run_main(["--event", "2024-10-23_obs", "--base", base])
        rc2, text2 = run_main(["--event-dir", bed, "--base", base])
    check(rc == 2 and rc2 == 2 and not any("2024-10-23" in p for p in op.paths),
          "an event named for 2024-10-23: refused (--event and --event-dir), nothing in it opened", text + text2)

    print("g. --event and --list")
    make_event(base, "2026-11-10_fc")
    rc, text = run_main(["--list", "--base", base])
    check(rc == 0 and "2026-11-10_fc: post3 (no page yet), post7 (no page yet)" in text and "2024-10-23" not in text,
          f"--list: the event and its change maps ({text.strip()})")
    before = tree(base)
    rc, text = run_main(["--event", "2026-11-10_fc", "--base", base])
    after = tree(base)
    new = sorted(p for p in after if p not in before)
    check(rc == 0 and len(new) == 6 and all(p.startswith("archive/storm_watch/events/2026-11-10_fc/change_post")
                                            and "/storm_summary_post" in p for p in new),
          f"--event redraws both parts' pages from the event folder (and builds nothing: {len(new)} files)", text[-300:])
    rc, text = run_main(["--list", "--base", base])
    check("post3 (page drawn), post7 (page drawn)" in text, "--list then says the pages are drawn")
    sfile = root / "my_settings.conf"
    sfile.write_text('STORM_SITE="Test Beach"\n')
    rc, text = run_main(["--event", "2026-11-10_fc", "--part", "post7", "--base", base, "--settings", sfile])
    js = json.loads((base / "archive/storm_watch/events/2026-11-10_fc/change_post7/storm_summary_post7.json")
                    .read_text())
    rc2, text2 = run_main(["--event", "2026-11-10_fc", "--base", base, "--settings", root / "none.conf"])
    check(rc == 0 and js["title"].startswith("Test Beach after the storm") and rc2 == 2 and "no such file" in text2,
          f"--settings FILE (storm_watch's own, passed on): its settings draw the page ({js['title']})")
    empty = base / "archive/storm_watch/events/2026-11-20_obs"
    empty.mkdir()
    rc, text = run_main(["--event", "2026-11-20_obs", "--base", base])
    check(rc == 1 and text.startswith("nothing drawn"), "an event with no change map: exit 1, nothing drawn", text)


def test_py38_and_output():
    print("h. Python 3.8 syntax; no ERROR or WARNING in the output")
    for f in ("storm_summary.py", "test_storm_summary.py"):
        try:
            ast.parse((HERE / f).read_text(), feature_version=(3, 8))
            check(True, f"{f} parses as Python 3.8")
        except SyntaxError as exc:
            check(False, f"{f} parses as Python 3.8", exc)
    bad = [o for o in OUTPUT if "ERROR" in o or "WARNING" in o]
    check(not bad, f"no ERROR or WARNING in any of the {len(OUTPUT)} outputs", bad[:1])
    brit = re.compile(r"colour|grey|metre|centre", re.I)
    words = [t for lay in LAYS for t in lay["texts"]] + KML + IN_SHORT + OUTPUT
    found = sorted({m.group(0) for w in words for m in brit.finditer(w)})
    drawn = [t for lay in LAYS for t in lay["texts"]]
    check(LAYS and KML and IN_SHORT and not found and "Colored only where the change is larger than the method's noise"
          in drawn and "Measured, no clear change" in drawn and any("gray" in k for k in KML),
          f"U.S. spelling: no colour, grey, metre or centre in any text of the {len(LAYS)} pages drawn, the Google "
          f"Earth files, the IN SHORT lines or the command's output", found)


# ---------------------------------------------------------------------
# the pages to look at (--render DIR)
# ---------------------------------------------------------------------

def render_cases(tmp, outdir):
    """The look-at-it pages: erosion (photo, post7), accretion (photo), no photo (the post DEM narrower than the
    pre: unmeasured shading), a caution banner, no waves, the post3 first look; a deep cut into a few % of the beach
    ("Erosion in places"), a narrow view (the long axis across the beach); the real-like strip (450 m by 12 m,
    north-south, the photo narrower than a landscape map's extent: a portrait map inside the photo), the same
    without a photo, and with the photo ending 30 m seaward of it (OCEAN turned along the shore)."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    cases = [("1_erosion", dict(photo=True), dict(parts=("post7",)), "post7"),
             ("2_accretion", dict(photo=True), dict(parts=("post7",), kind="accretion"), "post7"),
             ("3_no_photo", dict(), dict(parts=("post7",), kind="mixed", post_trim=30.0), "post7"),
             ("4_caution", dict(photo=True), dict(parts=("post7",), kind="erosion", shift=-0.15, setup_flag=True,
                                                  turned=["c2"], drift=0.2), "post7"),
             ("5_no_waves", dict(photo=True, waves=False), dict(parts=("post7",)), "post7"),
             ("6_post3", dict(photo=True), dict(parts=("post3",)), "post3"),
             ("7_scarp_in_places", dict(photo=True), dict(parts=("post7",), kind="scarp"), "post7"),
             ("8_narrow_view", dict(photo=True), dict(parts=("post7",), narrow=True), "post7"),
             ("9_real_strip", dict(photo=True, facing=90.0, photo_bbox=STRIP_PHOTO, photo_off=STRIP_OFF),
              dict(parts=("post7",), grids=strip_pair(), origin=STRIP0, spread=0.24), "post7"),
             ("10_real_strip_no_photo", dict(), dict(parts=("post7",), grids=strip_pair(), origin=STRIP0,
                                                     spread=0.24), "post7"),
             ("11_real_strip_narrow_sea", dict(photo=True, facing=90.0, photo_off=STRIP_OFF,
                                               photo_bbox=STRIP_PHOTO[:1] + (CAM[0] + 72.0 + 30.0,) + STRIP_PHOTO[2:]),
              dict(parts=("post7",), grids=strip_pair(), origin=STRIP0, spread=0.24), "post7")]
    for name, bkw, ekw, part in cases:
        base = new_base(Path(tmp) / "render", name, **bkw)
        ed = make_event(base, **ekw)
        rc, out = run_main(["--event-dir", ed, "--part", part, "--base", base])
        for suf in ("png", "kmz"):
            src = ed / f"change_{part}/storm_summary_{part}.{suf}"
            if src.exists():
                shutil.copy(str(src), str(outdir / f"{name}.{suf}"))
        print(f"  {name}: exit {rc}; " + " | ".join(out.strip().splitlines()[-3:]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", default=None, help="keep the temporary files in this folder")
    ap.add_argument("--render", default=None, help="also draw the look-at-it pages into this folder")
    args = ap.parse_args()
    tmp = args.keep or tempfile.mkdtemp(prefix="test_storm_summary_")
    Path(tmp).mkdir(parents=True, exist_ok=True)
    try:
        if args.render:
            render_cases(tmp, args.render)
        test_numbers(tmp)
        test_per_meter(tmp)
        test_direction(tmp)
        test_cautions(tmp)
        test_event(tmp)
        test_standalone(tmp)
        test_py38_and_output()
    finally:
        if not args.keep:
            shutil.rmtree(tmp, ignore_errors=True)
    if FAILED:
        print(f"{len(FAILED)} storm summary check(s) FAILED:")
        for f in FAILED:
            print("  " + f)
        raise SystemExit(1)
    print("all storm summary tests passed")


if __name__ == "__main__":
    main()
