#!/usr/bin/env python3
"""
Tests For The Storm Summary Page (storm_summary.py)
=====================================================
Plain python3 (no pytest needed on the station; no network):

    python3 test_storm_summary.py [--keep DIR] [--render DIR]

--render DIR also draws the look-at-it pages (erosion, accretion, no photo, a caution banner, no waves, the post3
first look, a deep cut into a few % of the beach, a narrow view) into DIR, for a person to read before a change is
committed.

WHAT.
  a. the numbers: the volumes, areas, cell counts and share equal storm_watch.change_numbers' on the same grids
     (a real dem_change.compare of synthetic DEMs); "up to" is the 5th percentile of the erosion cells, not the
     raw minimum; the rounding (2 significant figures, 0.05 m, whole percent from the cell counts: never "0 %"
     beside sand lost, never "100 %" short of all; dump-truck loads halves up: never "about 0"); the nice colour
     limit; the verdicts, and "in places" (a deep cut into ~4 % of the beach is not "little"; noise is).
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
     the profile's "the same" label pointing to the map when the changes are in places.
  e. the KMZ: a zip with doc.kml first (valid XML: a GroundOverlay with gx:LatLonQuad, a ScreenOverlay legend) and
     PNGs; its corners at the grid's latitude/longitude (geo_utm), see-through where nothing was compared.
  f. standalone --pre/--post: writes only under --out (the tree before and after); the default --out under
     archive/storm_summary/; "not rebuilt like for like" on the page; refused (exit 2, one line, nothing opened):
     a stem named for 2024-10-23, a stem whose window holds it, an event named for it, --out in archive/dems or
     next to the DEMs, a --pre newer than its --post; windows that share dates a caution.
  g. --event redraws an event's pages from its folder; --list lists it; --settings FILE is used.
  h. Python 3.8 syntax of the new files; no "ERROR" or "WARNING" in any output.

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
    """Cell centres, alongshore a and seaward s (m) of a beach facing `facing` (deg) 70 m off the cameras."""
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


def write_stem(stem, dem, window):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    inside = np.isfinite(dem)
    for suf, g in (("_dem", dem), ("_spread", np.where(inside, 0.1, np.nan)),
                   ("_count", np.where(inside, 9.0, np.nan))):
        dem_change.write_grid(f"{stem}{suf}.asc", g, GRID0[0], GRID0[1], CELL)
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


def synthetic_photo(facing, x0, ytop, px, w, h):
    """An aerial-looking picture (dunes, dry sand, wet sand, sea) of the beach facing `facing`."""
    E = x0 + (np.arange(w) + 0.5) * px
    N = ytop - (np.arange(h) + 0.5) * px
    EE, NN = np.meshgrid(E, N)
    o = np.array(CAM) + 70.0 * unit(facing)
    s = (EE - o[0]) * unit(facing)[0] + (NN - o[1]) * unit(facing)[1]
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (104, 124, 78)
    img[s > -28] = (218, 204, 168)
    img[s > 18] = (176, 162, 128)
    img[s > 44] = (52, 84, 108)
    yy, xx = np.mgrid[0:h, 0:w]
    img[(s > -28) & (s <= 18) & (((xx // 9) + (yy // 13)) % 7 == 0)] = (206, 192, 156)   # a little texture
    return img


def write_photo(base, facing=75.8):
    """basemap/ as fetch_aerial.py writes it (JPEG, world file, .json: MassGIS 2023, flown April 2023)."""
    px, x0, ytop = 0.5, GRID0[0] - 150.0, GRID0[1] + NR * CELL + 150.0
    w, h = int((NC * CELL + 300) / px), int((NR * CELL + 300) / px)
    img = synthetic_photo(facing, x0, ytop, px, w, h)
    jp, rec = fetch_aerial.write_photo(Path(base) / "basemap", dict(fetch_aerial.SOURCES[0]), img, x0, ytop, px, EPSG,
                                       {"request": "test", "flown": "April 2023"}, ["test"])
    return jp


def compare_quiet(a, b, out):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        stem = dem_change.compare(str(a), str(b), 0.05, str(out), plot=False, min_count=5, min_uniform_cells=50)
    return stem, buf.getvalue()


def make_event(base, eid="2026-11-10_fc", parts=("post3", "post7"), kind="erosion", facing=75.8, shift=0.0,
               small=False, setup_flag=False, turned=None, drift=None, narrow=False, post_trim=None):
    """A storm-watch event folder as storm_watch.do_change leaves it: event.json, pre/, post3/, post7/ and
    change_<part>/ (the rebuilt pre DEM, dem_change.compare's grids and printed text, change_summary.json with
    storm_watch.change_numbers' numbers and the fields do_change adds)."""
    ed = Path(base) / "archive/storm_watch/events" / eid
    pre, post = beach_pair(kind, facing, shift, small, narrow=narrow, post_trim=post_trim)
    E = {"id": eid, "kind": "fc", "status": "closed", "storm_dates": ["2026-11-10", "2026-11-11"],
         "first_post": "2026-11-12",
         "observed": {"onset": "2026-11-10T09:00:00Z", "peak_hs": 3.6, "peak_time": "2026-11-10T20:00:00Z",
                      "end": "2026-11-12T03:00:00Z"},
         "pre": {"status": "final", "window": list(PRE_W), "stem": f"pre/pre_{PRE_W[0]}_{PRE_W[1]}"}, "change": {}}
    write_stem(ed / E["pre"]["stem"], pre, PRE_W)
    for part in parts:
        w = POST3_W if part == "post3" else POST7_W
        E[part] = {"status": "built", "window": list(w), "stem": f"{part}/{part}_{w[0]}_{w[1]}",
                   "usable": sw.drange(*w)[:3] if part == "post3" else sw.drange(*w)}
        write_stem(ed / E[part]["stem"], post, w)
        cdir = ed / f"change_{part}"
        ref = write_stem(cdir / f"pre_{PRE_W[0]}_{PRE_W[1]}", pre, PRE_W)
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


def new_base(tmp, name, waves=True, photo=False, facing=75.8):
    base = Path(tmp) / name
    (base / "archive").mkdir(parents=True)
    if waves:
        write_waves(base)
    if photo:
        write_photo(base, facing)
    return base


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
          "the colour limit: the first nice value at or above the 98th percentile (one outlier does not set it)")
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


def grey(img, x, y):
    return float(np.mean(img[int(y), int(x), :3]))


def legend_greys(tmp):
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
    Ec, Nc = ss.cell_centres(h, inp["diff"].shape)
    ok, sok = np.isfinite(inp["diff"]), np.isfinite(inp["sig"])
    pre = inp["pre"]

    def interior(m):                 # cells whose 3 x 3 neighbourhood is all in m: away from the outline
        k = m.copy()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                k &= np.roll(np.roll(m, dr, 0), dc, 1)
        return k

    def at(m):
        xs = x0 + (Ec[m] - e0) / (e1 - e0) * (x1 - x0)
        ys = top + (n1 - Nc[m]) / (n1 - n0) * (bot - top)
        return float(np.median([grey(img, x, y) for x, y in zip(xs, ys)])) if xs.size else float("nan")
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
          f"no photo: measured-no-change {measured:.0f} and the unmeasured pre-storm shading {unmeasured:.0f} (grey "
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
    check(lay["photo"] and png_size(Path(tmp) / "p7.png")[1] == 1000, "the post7 page: no tag, 1000 px tall")

    run_main(["--event-dir", ed, "--part", "post7", "--base", base])
    kml = {}
    for part in ("post3", "post7"):
        with zipfile.ZipFile(str(ed / f"change_{part}/storm_summary_{part}.kmz")) as z:
            kml[part] = z.read("doc.kml").decode()
    kns = "{http://www.opengis.net/kml/2.2}"
    n3, n7 = (ET.fromstring(kml[part]).find(f"{kns}Document/{kns}name").text for part in ("post3", "post7"))
    d3 = kml["post3"]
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
    check(not lay["photo"], "... and it says it drew no photo")
    legend_greys(tmp)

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
          "the overlay is RGBA: coloured cells opaque, nothing where nothing was compared")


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


# ---------------------------------------------------------------------
# the pages to look at (--render DIR)
# ---------------------------------------------------------------------

def render_cases(tmp, outdir):
    """The look-at-it pages: erosion (photo, post7), accretion (photo), no photo (the post DEM narrower than the
    pre: unmeasured shading), a caution banner, no waves, the post3 first look; a deep cut into a few % of the beach
    ("Erosion in places"), a narrow view (the long axis across the beach)."""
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
             ("8_narrow_view", dict(photo=True), dict(parts=("post7",), narrow=True), "post7")]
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
    ap.add_argument("--render", default=None, help="also draw the six look-at-it pages into this folder")
    args = ap.parse_args()
    tmp = args.keep or tempfile.mkdtemp(prefix="test_storm_summary_")
    Path(tmp).mkdir(parents=True, exist_ok=True)
    try:
        if args.render:
            render_cases(tmp, args.render)
        test_numbers(tmp)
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
