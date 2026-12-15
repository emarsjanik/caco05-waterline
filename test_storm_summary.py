#!/usr/bin/env python3
"""
Tests For The Storm Summary Page (storm_summary.py)
=====================================================
Plain python3 (no pytest needed on the station; no network):

    python3 test_storm_summary.py [--keep DIR] [--render DIR]

--render DIR also draws the six look-at-it pages (erosion, accretion, no photo, a caution banner, no waves, the
post3 first look) into DIR, for a person to read before a change is committed.

WHAT.
  a. the numbers: the volumes, areas, cell counts and share equal storm_watch.change_numbers' on the same grids
     (a real dem_change.compare of synthetic DEMs); "up to" is the 5th percentile of the erosion cells, not the
     raw minimum; the rounding (2 significant figures, 0.05 m, whole percent); the nice colour limit; the four
     verdicts.
  b. the beach's direction: seaward found for beaches facing E, W, N and S (principal axes, the pre DEM falling
     seaward), for a round patch (a plane), and STORM_FACING used instead when set (turned to grid north); the
     profile falls toward the ocean in each case, through the whole input path.
  c. the caution banner: each trigger alone gives its own line (dem_change's uniform-change WARNING and its "only N
     cells" NOTE, from real compares; the setup flag; a camera that turned in the post window only; a rebuilt pre DEM
     that drifted more than the LoD) and none without them.
  d. an event folder (storm_watch.py's call, --event-dir): the page (~1600 px wide, under 3 MB), the KMZ and the
     .json written in change_<part>/ only (the tree before and after); the post3 tag (none on post7); the title in
     local dates; over the aerial photo (fetch_aerial's files, as test_dem_aerial.py makes them) and without one;
     the waves panel's peak in local time, and no waves.
  e. the KMZ: a zip with doc.kml first (valid XML: a GroundOverlay with gx:LatLonQuad, a ScreenOverlay legend) and
     PNGs; its corners at the grid's latitude/longitude (geo_utm), see-through where nothing was compared.
  f. standalone --pre/--post: writes only under --out (the tree before and after); the default --out under
     archive/storm_summary/; "not rebuilt like for like" on the page; refused (exit 2, one line, nothing opened):
     a stem named for 2024-10-23, a stem whose window holds it, an event named for it, --out in archive/dems or
     next to the DEMs.
  g. --event redraws an event's pages from its folder; --list lists it.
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


def beach_pair(kind="erosion", facing=75.8, shift=0.0, small=False, seed=1):
    """(pre, post) elevation grids (NaN outside the measured band): pre 1.2 - 0.05 s m over s = 0..40 m; post = pre
    + the change of `kind` (erosion: -0.35 m patch; accretion: +0.30 m; mixed: both; none) + shift + noise."""
    E, N, a, s = beach(facing)
    inside = (a > -90) & (a < 130) & (s > 0) & (s < 40)
    if small:
        inside &= (a > 0) & (a < 12) & (s > 10) & (s < 20)
    pre = np.where(inside, 1.2 - 0.05 * s, np.nan)
    ch = np.zeros_like(pre)
    if kind == "erosion":
        ch += -0.35 * taper(a, s, -70, 90, 6, 32)
    if kind == "accretion":
        ch += 0.30 * taper(a, s, -70, 90, 6, 32)
    if kind == "mixed":
        ch += -0.30 * taper(a, s, -88, 18, 6, 32) + 0.30 * taper(a, s, 26, 128, 4, 30)
    rng = np.random.default_rng(seed) if hasattr(np.random, "default_rng") else np.random.RandomState(seed)
    noise = rng.normal(0, 0.012, pre.shape)
    return pre, np.where(inside, pre + ch + shift + noise, np.nan)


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
               small=False, setup_flag=False, turned=None, drift=None):
    """A storm-watch event folder as storm_watch.do_change leaves it: event.json, pre/, post3/, post7/ and
    change_<part>/ (the rebuilt pre DEM, dem_change.compare's grids and printed text, change_summary.json with
    storm_watch.change_numbers' numbers and the fields do_change adds)."""
    ed = Path(base) / "archive/storm_watch/events" / eid
    pre, post = beach_pair(kind, facing, shift, small)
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
             for v in (99.0, 4.0, 12345.0)]
    check([x.split("(")[1] for x in loads] == ["about 10 dump-truck loads of 10 m3)",
                                               "less than one dump-truck load of 10 m3)",
                                               "about 1,200 dump-truck loads of 10 m3)"],
          f"dump-truck loads in whole loads ({loads})")
    check(ss.fmt_h(0.12) == "0.10" and ss.fmt_h(0.13) == "0.15" and ss.fmt_h(-0.38) == "0.40"
          and ss.fmt_h(0.01) == "less than 0.05" and ss.fmt_pct(0.344) == "34" and ss.fmt_pct(0.004) == "less than 1",
          "heights to 0.05 m, shares to whole percent")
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
    got = [verdict_for(k) for k in ("erosion", "accretion", "mixed", "none")]
    check(got == ["Mostly erosion", "Mostly accretion", "Mixed: erosion and accretion", "Little measurable change"],
          f"the verdicts from the numbers ({got})")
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


# ---------------------------------------------------------------------
# c. the caution banner
# ---------------------------------------------------------------------

def test_cautions(tmp):
    print("c. the caution banner")
    base = new_base(tmp, "caution")
    lines = {}
    for name, kw in (("none", {}), ("uniform", {"shift": -0.2, "kind": "none"}), ("few", {"small": True}),
                     ("setup", {"setup_flag": True}), ("turned", {"turned": ["c2"]}), ("drift", {"drift": 0.25}),
                     ("drift_small", {"drift": 0.02})):
        ed = make_event(base, f"2026-11-10_{name}", parts=("post7",), **kw)
        lines[name] = ss.event_numbers(ed, "post7")["cautions"]
    check(lines["none"] == [] and lines["drift_small"] == [], "no caution line without a trigger (a drift under the LoD "
                                                              "is none)", lines["none"] + lines["drift_small"])
    want = {"uniform": "moved the same way, down by about 0.20 m: this looks more like a water-level or camera error "
                       "than sand moving; check before sharing",
            "few": "cells could be compared (fewer than 50)",
            "setup": "wave setup alone could shift the heights by about 0.20 m",
            "turned": "Camera c2 changed its aim after the storm",
            "drift": "rebuilt today, differs from the one first built by 0.25 m"}
    for k, w in want.items():
        check(len(lines[k]) == 1 and w in lines[k][0], f"caution: {k} gives its own line", lines[k])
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
    check(inp3["tag"] == "FIRST LOOK: 3 usable days after the storm; the 7-day map follows in about 4 days"
          and inp7["tag"] is None,
          f"the post3 page carries the FIRST LOOK tag, post7's none ({inp3['tag']})")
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
    """The six look-at-it pages: erosion (photo, post7), accretion (photo), no photo, a caution banner, no waves,
    the post3 first look."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    cases = [("1_erosion", dict(photo=True), dict(parts=("post7",)), "post7"),
             ("2_accretion", dict(photo=True), dict(parts=("post7",), kind="accretion"), "post7"),
             ("3_no_photo", dict(), dict(parts=("post7",), kind="mixed"), "post7"),
             ("4_caution", dict(photo=True), dict(parts=("post7",), kind="erosion", shift=-0.15, setup_flag=True,
                                                  turned=["c2"], drift=0.2), "post7"),
             ("5_no_waves", dict(photo=True, waves=False), dict(parts=("post7",)), "post7"),
             ("6_post3", dict(photo=True), dict(parts=("post3",)), "post3")]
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
