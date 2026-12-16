#!/usr/bin/env python3
"""
What The Storm Did To The Beach: A One-Page Summary Anyone Can Read
=====================================================================
The storm watch (storm_watch.py) maps the change of the intertidal beach,
pre-storm DEM against post-storm DEM, with dem_change.py: a two-panel map in
UTM meters and a list of numbers, made for scientists. This script draws ONE
plain-language page from the same grids, for a beach manager, the public or a
colleague on a phone, and a Google Earth file of the same map:

  * a MAP of only where the beach measurably changed, over the aerial photo
    fetch_aerial.py keeps in basemap/ (read with dem_aerial.py's own
    find_photo / load_photo / photo_crop), else over a light background with
    the pre-storm DEM as faint gray shading: red = sand lost (beach lower),
    blue = sand gained (beach higher), darker = more, on a symmetric scale
    whose limit is the first of 0.25, 0.5, 0.75, 1, 1.5, 2 m at or above the
    98th percentile of the colored cells' change; the cells compared but
    within their level of detection under a light gray veil ("measured, no
    clear change"); cells not compared not drawn. A scale bar, a north arrow,
    "OCEAN" seaward of every compared cell (over the photo, never on a blank
    margin nor on the data; turned along the shore of a north-south beach when
    the photo's sea is too narrow for it level, left off when even that does
    not fit), no UTM numbers, a legend in words. North up; the
    extent never reaches past the photo's edge (unless the data do): when the
    data's shape cannot fill the landscape panel inside the photo, the panel
    shrinks to it, and a measured area 3 times taller than wide (a long
    north-south strip) gets a tall, portrait map with its key beside it;
  * the HEADLINE: the sand lost and gained per meter of beach (m3/m, cubic
    meters per meter of beach), the totals (m3 over m2, and dump-truck loads
    of 10 m3) under them, the net per meter, the most in one stretch of beach
    and where (north / south / east / west end, or middle), how much the beach
    dropped where it changed (the median of the
    erosion cells, and their 5th percentile as "up to": not the raw minimum),
    the share of the measured beach that changed measurably, the level of
    detection, and a verdict ("Mostly erosion", "Mostly accretion", "Mixed:
    erosion and accretion"; under 10 % of the cells changed: "Erosion in
    places" (or accretion, or both) when a side stands out from the noise by
    its size, else "Little measurable change");
  * the BEACH PROFILE: the typical cross-shore profile before and after (the
    medians of the compared cells in bins one cell wide across the beach);
    the cross-shore axis is the minor principal axis of the compared cells
    (a patch not twice as long as wide: the downhill direction of a plane
    through the pre DEM; a patch longer across the beach than along it: the
    long axis, as that plane says), seaward where the pre DEM falls;
    STORM_FACING (deg true) overrides them;
  * the WAVES: the hourly beach-equivalent wave height the storm watch reads
    (storm_watch.read_observed, under owg.sh's lock as the storm watch reads
    them) from the pre window's start to the post window's end, with the
    Before / Storm / After bands and the peak;
  * a CAUTION banner whenever the numbers may not mean sand moved: dem_change's
    uniform-change WARNING, its "only N cells compared" NOTE, the wave-setup
    flag of change_summary.json, a camera that turned in the post window but
    not in the pre, a rebuilt pre DEM that drifted from the original by more
    than the level of detection;
  * on the first look (post3), a FIRST LOOK tag saying what follows, by
    storm_watch.try_post7's own rules: the 7-day map, a shorter one when the
    next storm cut the window, or none (this is the only post-storm map);
  * a footer: only the intertidal beach is measured (the dune, the bluff and
    the upper beach need a GPS or drone survey), the station, the time, and
    the technical files.

THE NUMBERS are the change map's own: the volumes and areas are the sums over
the significant cells of the _sig grid, recomputed from the grids exactly as
storm_watch.change_numbers does (so they equal change_summary.json's), over
the compared intertidal cells only: not a sediment budget. PER METER OF BEACH
(per_meter_numbers): the alongshore axis is at right angles to the profile's
seaward direction; the centers of the compared cells are binned along it in
stretches of B = max(5 m, 2 cells); L, the measured length of beach, is the
number of stretches holding a compared cell times B (gaps alongshore are not
counted); m3/m = the same m3 sums / L, so m3/m x L = m3; the most in one
stretch is its sum / B (a cell across two stretches shared between them; the
end cells' outer halves not folded into the end stretches), placed at the
middle of the stretches within 10 % of it (a long, even change at its middle,
a peak at the peak; of peaks apart, one of them, never the gap between):
"north end" (or south, east, west) in the outer thirds of the span from the
first compared cell to the last, else "middle". They cover only the measured
intertidal width (the compared area / L): not the whole profile.
Rounded for reading: m3/m, m3 and m2 to 2 significant figures, heights to
0.05 m, shares to whole percent.

FILES. Storm mode (storm_watch.py runs it after each change map, in a
subprocess with a timeout; a failure is a NOTE and never stops the event):
change_<part>/storm_summary_<part>.png, .kmz and .json in the event folder,
nothing anywhere else. Standalone (any two dem_from_contours.py stems): the
change map (dem_change.compare, not rebuilt like for like), its grids and
dem_change.txt, the page and the KMZ, all in --out (default
archive/storm_summary/<pre>_to_<post>/, never next to the DEMs, never in
archive/dems/). A --pre newer than its --post is refused (the page would
call erosion accretion); windows that share dates are a caution.

The 23 Oct 2024 blind check: a stem, event or window naming 2024-10-23 is
refused (exit 2) before anything named for it is opened.

Usage:
    python3 storm_summary.py --pre archive/dems/dem_2026-11-05_7d --post archive/dems/dem_2026-11-19_7d \\
        [--out DIR] [--title TEXT] [--base BASE]
    python3 storm_summary.py --event 2026-11-09_fc [--base BASE]     redraw an event's page(s) from its folder
    python3 storm_summary.py --list [--base BASE]                     the events with change maps
    python3 storm_summary.py --event-dir DIR --part post3 [--base BASE] [--settings FILE]   (storm_watch.py's call)
Exit status: 0 drawn; 1 nothing to draw or a drawing failed; 2 refused (bad arguments, the blind date).
"""

import argparse
import contextlib
import html
import io
import json
import math
import os
import re
import sys
import textwrap
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import dem_change       # noqa: E402
import geo_utm          # noqa: E402
import station_env      # noqa: E402
import storm_watch as sw  # noqa: E402

PAGE_W_IN, PAGE_H_IN, DPI = 16.0, 10.0, 100         # 1600 x 1000 px (taller only by the tag and a caution banner)
NICE_LIMITS = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0)      # the color scale's limit, m
CLASS_STEP = {0.25: 0.05, 0.5: 0.1, 0.75: 0.25, 1.0: 0.2, 1.5: 0.5, 2.0: 0.5}   # its classes, m (round edges)
NBSP = "\u00a0"                                      # between a number and its unit on the page (never split)
TRUCK_M3 = 10.0                                      # one dump-truck load
MIN_BIN_CELLS = 5                                    # a profile bin needs this many compared cells
MIN_UNIFORM_CELLS = 50                               # dem_change.py's --min-uniform-cells
MIN_LOD_M = 0.05                                     # dem_change.py's --min-lod (standalone mode)
LITTLE_SHARE = 0.10                                  # under this share of significant cells: little change, unless
LOCAL_LOD_FACTOR = 2.0                               # ... one side's typical change is this many LoDs (noise: ~1)
NOISE_SIDE_SHARE = 0.05                              # ... or one side alone holds this share (noise: ~2.5 % a side)
DOMINANT = 2.0                                       # one side's volume this many times the other's: "mostly"
ROUND_RATIO = 2.0                                    # principal variances closer than this: no long axis
FLAT_SLOPE = 0.005                                   # a plane through the pre DEM flatter than this: no downhill
OWG_LOCK_WAIT_S = 60.0                               # wait this long for owg.sh's lock before reading the waves
MAP_MARGIN_M = 20.0                                  # the map: the compared cells with this margin, at least
MIN_MAP_M = 60.0                                     # ... this across
TALL_RATIO = 3.0                                     # that box this many times taller than wide: a portrait map
ALONG_BIN_MIN_M = 5.0                                # the alongshore bins of the volumes per meter: max(this, 2 cells)
NEAR_MAX = 0.9            # the most in one place: placed at the middle of the stretches within 10 % of the largest
KMZ_UPSAMPLE = 4
TIMEOUT_S = 300                                      # storm_watch.py's limit on this script's run
BLIND = sw.BLIND_DATE                                # 2024-10-23: never read, never replayed
BLIND_NAMES = (BLIND, BLIND.replace("-", ""))

# ink and surfaces (dem_figure's); color is only data
INK, INK2, MUTED, AXIS, GRID = "#1f1e1c", "#52514e", "#898781", "#c3c2b7", "#e6e5df"
LOST = ["#f7b0aa", "#ee827b", "#e05452", "#b8302f", "#7d1a1b"]      # red arm, light -> dark (sand lost)
GAINED = ["#9dc8f7", "#6aabf1", "#338ced", "#1b64be", "#0e3d7e"]    # blue arm, light -> dark (sand gained)
NOT_SIG = {"photo": ("#ecebe8", 0.72), "plain": ("#8f8e88", 0.6)}   # measured, no clear change (face, alpha)
PLAIN_FACE = "#f7f6f2"                                               # no photo: the background
PRE_SHADE = ("#e2e1db", "#f2f1ec")                                   # no photo: the pre DEM, low -> high (paler
                                                                     # than the veil over it: not read as measured)
MEASURED_EDGE = "#52514e"                                            # the outline of the measured area
CAUTION = "#dc3c3d"
BAND = {"Before": "#ecebe7", "Storm": "#f5e3d3", "Between": "#f5e3d3", "After": "#ecebe7"}
WAVE_LINE = "#3c4650"
BEFORE_LINE = "#8f8e89"


class Refused(Exception):
    """A request this script will not do (the blind date, a forbidden output folder): exit 2."""


class NothingToDraw(Exception):
    """No change map to draw from: exit 1."""


# ---------------------------------------------------------------------
# rounding and words
# ---------------------------------------------------------------------

def sig2(x):
    """x to 2 significant figures."""
    x = float(x)
    if x == 0 or not np.isfinite(x):
        return 0.0
    return round(x, 1 - int(math.floor(math.log10(abs(x)))))


def fmt_num(x):
    """|x| to 2 significant figures, with thousands separators: 1234 -> '1,200', 4.26 -> '4.3', 0.37 -> '0.37'."""
    v = abs(sig2(x))
    if v >= 100:
        return f"{v:,.0f}"
    if v >= 10:
        return f"{v:.0f}"
    if v >= 1:
        s = f"{v:.1f}"
        return s[:-2] if s.endswith(".0") else s
    return f"{v:.2g}"


def r05(x):
    """x to the nearest 0.05."""
    return round(round(float(x) / 0.05) * 0.05, 2)


def fmt_h(x):
    """A height (m) to 0.05 m: '0.30', or 'less than 0.05'."""
    v = r05(abs(x))
    return "less than 0.05" if v < 0.05 else f"{v:.2f}"


def fmt_pct(share):
    """A share as whole percent: 'less than 1' above 0 and under 0.5 %, 'more than 99' from 99.5 % up to (not at)
    100 %: never '0' for some, nor '100' for not all."""
    p = 100.0 * float(share or 0)
    if 0 < p < 0.5:
        return "less than 1"
    if 99.5 <= p < 100:
        return "more than 99"
    return f"{p:.0f}"


def half_up(x):
    """x rounded to a whole number, halves up (Python's round() takes 0.5 to 0)."""
    return int(math.floor(float(x) + 0.5))


def cm_of(x, digits=0):
    """|x| (m) in centimeters: '6', or with `digits` decimals ('5.8'); at least 1 cm."""
    v = 100.0 * abs(float(x))
    if digits:
        return f"{max(v, 0.1):.{digits}f}"
    return str(max(1, half_up(v)))


def nice_limit(values):
    """The color scale's limit: the first of NICE_LIMITS at or above the 98th percentile of |values|."""
    v = np.abs(np.asarray(values, float))
    v = v[np.isfinite(v)]
    p98 = float(np.percentile(v, 98)) if v.size else 0.0
    for L in NICE_LIMITS:
        if L >= p98 - 1e-9:
            return L
    return NICE_LIMITS[-1]


def is_blind(text):
    return any(b in str(text) for b in BLIND_NAMES)


def window_has_blind(a, b):
    try:
        return bool(a and b and str(a)[:10] <= BLIND <= str(b)[:10])
    except TypeError:
        return False


# ---------------------------------------------------------------------
# the numbers (no plotting: storm_watch.py computes them in its own process)
# ---------------------------------------------------------------------

def headline_numbers(diff, sig, cell, lod=None, az=None, hdr=None):
    """The headline from the _diff/_sig grids, the sums exactly as storm_watch.change_numbers makes them (so they
    equal change_summary.json's), and the typical / largest drop and rise of the significant cells (median; 95th
    percentile of the drops = the 5th percentile of the erosion cells' change). With the seaward azimuth `az` and
    the grids' header `hdr`: also the volumes per meter of beach (per_meter_numbers; None without them)."""
    area = float(cell) ** 2
    ok = np.isfinite(diff)
    n = int(ok.sum())
    s_ok = np.isfinite(sig)
    with np.errstate(invalid="ignore"):
        ero, acc = s_ok & (sig < 0), s_ok & (sig > 0)
    h = {"cells_compared": n, "area_m2": round(n * area, 1), "cell_m": float(cell), "lod_median_m": lod}
    for key, m in (("erosion", ero), ("accretion", acc)):
        h[key] = {"cells": int(m.sum()), "area_m2": round(float(m.sum() * area), 1),
                  "volume_m3": round(float(np.sum(sig[m]) * area), 1)}
    h["net_m3"] = round(float(np.sum(sig[s_ok]) * area), 1)
    h["significant_share"] = round(float(s_ok.sum()) / n, 3) if n else None
    drops, rises = -sig[ero], sig[acc]
    h["drop_typical_m"] = round(float(np.median(drops)), 3) if drops.size else None
    h["drop_max_m"] = round(float(np.percentile(drops, 95)), 3) if drops.size else None
    h["rise_typical_m"] = round(float(np.median(rises)), 3) if rises.size else None
    h["rise_max_m"] = round(float(np.percentile(rises, 95)), 3) if rises.size else None
    h.update(per_meter_numbers(diff, sig, hdr, az) if hdr is not None else dict.fromkeys(PER_M_KEYS))
    return h


# the volumes per meter of beach (headline keys; None where they cannot be had: no seaward direction, no grid header,
# or a record written before them)
PER_M_KEYS = ("along_deg", "along_from", "bin_m", "length_m", "width_m", "erosion_m3_per_m", "accretion_m3_per_m",
              "net_m3_per_m", "max_loss_m3_per_m", "max_loss_along_m", "max_loss_where", "max_gain_m3_per_m",
              "max_gain_along_m", "max_gain_where")


def along_axis(az):
    """The alongshore unit vector (east, north) for the seaward azimuth `az` (deg): at right angles to it, pointing
    to the beach's northern end (its eastern end when it runs exactly east-west)."""
    a = math.radians(float(az) + 90.0)
    vx, vy = math.sin(a), math.cos(a)
    if vy < -1e-9 or (abs(vy) <= 1e-9 and vx < 0):
        vx, vy = -vx, -vy
    return vx, vy


def end_name(vx, vy):
    """The compass word of direction (vx, vy): 'north', 'south', 'east' or 'west' (its larger component; north or
    south on a tie)."""
    if abs(vy) >= abs(vx) - 1e-9:
        return "north" if vy > 0 else "south"
    return "east" if vx > 0 else "west"


def where_along(j, nb, v):
    """Bin j of nb (j may fall between two) along the alongshore axis v: 'north end' (the end v points to, or the
    other one) in the outer thirds of the nb bins (the span from the first compared cell to the last, gaps
    included), else 'middle'."""
    f = (j + 0.5) / nb
    if f < 1.0 / 3.0:
        return end_name(-v[0], -v[1]) + " end"
    if f > 2.0 / 3.0:
        return end_name(v[0], v[1]) + " end"
    return "middle"


def per_meter_numbers(diff, sig, hdr, az):
    """The volumes per meter of beach (m3/m) of the significant-change grid. The alongshore axis is at right angles
    to the seaward direction `az` (the profile's, seaward_azimuth); the centers of the compared cells (finite in
    _diff: both DEMs, >= min-count crossings) are projected onto it and binned in stretches of B = max(5 m, 2 cells).
    L, the measured length of beach, = (the bins holding at least one compared cell) x B: a gap alongshore with no
    compared cell is not counted. erosion / accretion = |the significant losses| / the gains x cell area / L (the
    same sums as the m3 of headline_numbers, so m3/m x L = m3), net their difference (signed); the largest loss and
    gain in any one bin (its sum / B; a cell straddling two bins shared between them by its alongshore width, the end
    cells' outer halves in part-bins of their own) and where (the middle of the bins within NEAR_MAX of the largest
    when they run on together, else the one of them nearest it: m from the along_from end; north / south / east /
    west end in the outer thirds of the span from the first compared cell to the last, else middle); the width: the
    compared area / L."""
    out = dict.fromkeys(PER_M_KEYS)
    ok = np.isfinite(diff)
    if az is None or hdr is None or not ok.any():
        return out
    c = float(hdr["cellsize"])
    area = c * c
    B = max(ALONG_BIN_MIN_M, 2.0 * c)
    Ec, Nc = cell_centers(hdr, diff.shape)
    v = along_axis(az)
    s = Ec[ok] * v[0] + Nc[ok] * v[1]
    k = np.floor((s - s.min()) / B + 1e-9).astype(int)
    nb = int(k.max()) + 1
    L = float((np.bincount(k, minlength=nb) > 0).sum()) * B
    s_ok = np.isfinite(sig)
    with np.errstate(invalid="ignore"):
        ero, acc = s_ok & (sig < 0), s_ok & (sig > 0)
    e_sum, a_sum = float(np.sum(sig[ero])) * area, float(np.sum(sig[acc])) * area     # headline_numbers' sums
    sk = sig[ok]
    with np.errstate(invalid="ignore"):
        loss = np.where(np.isfinite(sk) & (sk < 0), -sk, 0.0)
        gain = np.where(np.isfinite(sk) & (sk > 0), sk, 0.0)
    out.update(along_deg=round(math.degrees(math.atan2(v[0], v[1])) % 360, 2),
               along_from=end_name(-v[0], -v[1]) + " end", bin_m=B, length_m=L,
               width_m=round(int(ok.sum()) * area / L, 2),
               erosion_m3_per_m=round(abs(e_sum) / L, 6), accretion_m3_per_m=round(a_sum / L, 6),
               net_m3_per_m=round((a_sum + e_sum) / L, 6))
    # a bin's sum for the largest loss and gain: each cell shared between the bins its alongshore width covers (on a
    # beach along the grid's rows, 2 m cells would otherwise put 2 rows in one 5 m bin and 3 in the next: +20 %).
    # The bins start at the first cell's center, so the end cells' outer halves hang past the first and last bins:
    # they go to bins of their own (-1 and nb, a part of a stretch, never the largest unless the change is all
    # there), not into the end bins (which would then hold 6 m of data over 5 m: +20 % at the start end)
    p = s - s.min()
    half = c * (abs(v[0]) + abs(v[1])) / 2
    j0 = np.floor((p - half) / B).astype(int)
    f0 = np.clip((np.minimum(p + half, (j0 + 1) * B) - (p - half)) / (2 * half), 0.0, 1.0)
    j0, j1 = j0 + 1, j0 + 2                          # bins -1 .. nb, shifted by one for bincount
    for key, w in (("loss", loss), ("gain", gain)):
        per_bin = (np.bincount(j0, weights=w * f0, minlength=nb + 2)
                   + np.bincount(j1, weights=w * (1 - f0), minlength=nb + 2)) * area / B
        if per_bin.max() > 0:
            # where: the middle of the stretches within 10 % of the largest when they run on together (a long stretch
            # of about the same change is placed at its middle, not at whichever 5 m the cells' rounding made the
            # largest), else the one of them nearest that middle (peaks apart: one of the peaks, never between them)
            near = np.flatnonzero(per_bin >= NEAR_MAX * per_bin.max()) - 1.0          # bins -1 .. nb
            jm = float(np.median(near))
            jn = float(near[np.argmin(np.abs(near - jm))])
            j = min(max(jm if abs(jn - jm) <= 0.5 else jn, 0.0), nb - 1.0)   # an end's overhang: at that end's bin
            out[f"max_{key}_m3_per_m"] = round(float(per_bin.max()), 6)
            out[f"max_{key}_along_m"] = round((j + 0.5) * B, 1)
            out[f"max_{key}_where"] = where_along(j, nb, v)
    return out


LITTLE = ("Little measurable change",
          "Most of the measured beach is as high as before, within what the cameras can tell apart.")
IN_PLACES = {"e": ("Erosion in places", "Most of the measured beach is as high as before, but in places it is clearly "
                                        "lower: sand was lost there (see the map)."),
             "a": ("Accretion in places", "Most of the measured beach is as high as before, but in places it is "
                                          "clearly higher: sand was gained there (see the map)."),
             "m": ("Erosion and accretion in places", "Most of the measured beach is as high as before, but in places "
                                                      "it is clearly lower, and in others higher (see the map).")}


def verdict_of(h):
    """-> (verdict, one plain sentence) from the headline numbers. Under LITTLE_SHARE of the cells significant, the
    change is little only when neither side stands out from the noise (a 95 % level of detection passes ~2.5 % of
    the cells a side by chance, by about 1 LoD): a side stands out with at least one dump-truck load AND a typical
    change of LOCAL_LOD_FACTOR LoDs or more, or NOISE_SIDE_SHARE of the cells on its own ("Erosion in places": a
    scarp cut into a few % of the beach is not "little")."""
    n = h.get("cells_compared") or 0
    ve, va = abs(h["erosion"]["volume_m3"]), abs(h["accretion"]["volume_m3"])
    if not n:
        return "No measured change", "No part of the beach was measured both before and after."
    if ve + va == 0:
        return LITTLE
    if (h.get("significant_share") or 0) < LITTLE_SHARE:
        lod = h.get("lod_median_m") or MIN_LOD_M

        def stands_out(typical, side, vol):
            return vol >= TRUCK_M3 and ((typical or 0) >= LOCAL_LOD_FACTOR * lod
                                        or side["cells"] >= NOISE_SIDE_SHARE * n)
        ce = stands_out(h.get("drop_typical_m"), h["erosion"], ve)
        ca = stands_out(h.get("rise_typical_m"), h["accretion"], va)
        if not (ce or ca):
            return LITTLE
        if ce and (not ca or ve >= DOMINANT * va):
            return IN_PLACES["e"]
        if ca and (not ce or va >= DOMINANT * ve):
            return IN_PLACES["a"]
        return IN_PLACES["m"]
    if ve >= DOMINANT * va:
        return "Mostly erosion", "Sand was lost: where the beach changed, it is mostly lower than before."
    if va >= DOMINANT * ve:
        return "Mostly accretion", "Sand was gained: where the beach changed, it is mostly higher than before."
    return "Mixed: erosion and accretion", "Sand moved both ways: some parts of the beach are lower, others higher."


def fmt_pm(x):
    """|x| (a volume per meter of beach, m3/m) to 2 significant figures, never in powers of ten: 0.011, 0.24,
    1.3, 12, 1,200; '0' for none."""
    v = abs(sig2(x))
    if v == 0:
        return "0"
    if v >= 1:
        return fmt_num(v)
    s = f"{v:.{1 - int(math.floor(math.log10(v)))}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def has_per_m(h):
    """Whether a headline holds the volumes per meter of beach (not a record written before them, nor one with no
    seaward direction)."""
    return bool(h.get("length_m")) and h.get("erosion_m3_per_m") is not None


UNIT_WORDS = "cubic meters per meter of beach"


def headline_texts(h, verdict, plain=False):
    """The headline's sentences: {'lost', 'gained', 'net', 'change', 'share'}, the tiles' values and small lines
    ('lost_value', 'lost_sub', ...), the caption over the tiles ('per_m_caption') and 'net_sentence'. In m3/m
    (cubic meters per meter of beach) first, the totals (m3 over m2) beside them; a headline without the volumes per
    meter (written before them, or no seaward direction) in m3 as before. plain: ASCII (the email)."""
    sp = " " if plain else NBSP
    m3, m2, approx = (" m3", " m2", "about") if plain else (sp + "m³", sp + "m²", "≈")
    m3m = " m3/m" if plain else sp + "m³/m"
    minus = "-" if plain else "−"
    e, a = h["erosion"], h["accretion"]
    trucks = abs(e["volume_m3"]) / TRUCK_M3
    k = max(1, half_up(sig2(trucks)))             # whole loads, 2 significant figures: 9.9 -> 10, 123 -> 120, 0.5 -> 1
    t = (f"less than one dump-truck load of 10{m3}" if trucks < 0.5 else
         f"{approx}{sp}{k:,} dump-truck load{'' if k == 1 else 's'} of 10{m3}")
    out = {"net": "", "net_sentence": "", "per_m_caption": ""}
    if has_per_m(h):
        along = f"along {fmt_num(h['length_m'])}{sp}m of measured beach"
        words = [f"{UNIT_WORDS}; "]               # the unit in words, once: at the first value

        def first_words():
            return words.pop() if words else ""
        tot_e = f"{fmt_num(e['volume_m3'])}{m3} in all over {fmt_num(e['area_m2'])}{m2}"
        tot_a = f"{fmt_num(a['volume_m3'])}{m3} in all over {fmt_num(a['area_m2'])}{m2}"
        out.update(lost=(f"Sand lost: about {fmt_pm(h['erosion_m3_per_m'])}{m3m} ({first_words()}{tot_e}, "
                         f"{t})" if e["cells"] else "Sand lost: none measurable"),
                   gained=(f"Sand gained: about {fmt_pm(h['accretion_m3_per_m'])}{m3m} ({first_words()}{tot_a})"
                           if a["cells"] else "Sand gained: none measurable"),
                   lost_value=f"about {fmt_pm(h['erosion_m3_per_m'])}{m3m}" if e["cells"] else "none measurable",
                   lost_sub=f"per meter of beach, {along}; {tot_e}\n({t})" if e["cells"] else "",
                   gained_value=f"about {fmt_pm(h['accretion_m3_per_m'])}{m3m}" if a["cells"] else "none measurable",
                   gained_sub=f"per meter of beach, {along}; {tot_a}" if a["cells"] else "",
                   per_m_caption=f"How much sand, in m³/m ({UNIT_WORDS}):")
        if e["cells"] or a["cells"]:
            net = h.get("net_m3_per_m") or 0.0
            out["net"] = ("Net: " + ("+" if net > 0 else minus if net < 0 else "") + fmt_pm(net) + m3m
                          + (" (sand gained)" if net > 0 else " (sand lost)" if net < 0 else
                             " (as much sand gained as lost)"))
            out["net_sentence"] = f"{out['net']}, {along}."
    else:
        out.update(lost=(f"Sand lost: about {fmt_num(e['volume_m3'])}{m3} over {fmt_num(e['area_m2'])}{m2} ({t})"
                         if e["cells"] else "Sand lost: none measurable"),
                   gained=(f"Sand gained: about {fmt_num(a['volume_m3'])}{m3} over {fmt_num(a['area_m2'])}{m2}"
                           if a["cells"] else "Sand gained: none measurable"),
                   lost_value=f"about {fmt_num(e['volume_m3'])}{m3}" if e["cells"] else "none measurable",
                   lost_sub=f"over {fmt_num(e['area_m2'])}{m2}\n({t})" if e["cells"] else "",
                   gained_value=f"about {fmt_num(a['volume_m3'])}{m3}" if a["cells"] else "none measurable",
                   gained_sub=f"over {fmt_num(a['area_m2'])}{m2}" if a["cells"] else "")

    def m(x):
        v = fmt_h(x)
        return v.replace("less than ", "less than" + sp) + sp + "m"

    def most(key, word):
        """'1.2 m3/m lost near the north end' (the largest bin), or None."""
        v = h.get(f"max_{key}_m3_per_m")
        if not v or not has_per_m(h):
            return None
        w = h.get(f"max_{key}_where") or ""
        return f"{fmt_pm(v)}{m3m} {word} " + (f"near the {w}" if w.endswith(" end") else "in the middle")
    drop = f"dropped by {m(h['drop_typical_m'])} typically, up to {m(h['drop_max_m'])}" if e["cells"] else None
    rise = f"rose by {m(h['rise_typical_m'])} typically, up to {m(h['rise_max_m'])}" if a["cells"] else None
    ml, mg = most("loss", "lost"), most("gain", "gained")
    if verdict in ("Mixed: erosion and accretion", IN_PLACES["m"][0]) and drop and rise:
        out["change"] = (f"Where the beach is lower: by {m(h['drop_typical_m'])} typically, up to "
                         f"{m(h['drop_max_m'])}; where it is higher: by {m(h['rise_typical_m'])} typically, up to "
                         f"{m(h['rise_max_m'])}" + (f"; the most in one place: {ml}, {mg}" if ml and mg else "")
                         + ".")
    elif verdict in ("Mostly accretion", IN_PLACES["a"][0]) and rise:
        out["change"] = f"Where it changed, the beach {rise}" + (f"; the most in one place: {mg}" if mg else "") + "."
    elif drop and (not rise or abs(e["volume_m3"]) >= abs(a["volume_m3"])):
        out["change"] = f"Where it changed, the beach {drop}" + (f"; the most in one place: {ml}" if ml else "") + "."
    elif rise:
        out["change"] = f"Where it changed, the beach {rise}" + (f"; the most in one place: {mg}" if mg else "") + "."
    else:
        out["change"] = "No part of the measured beach changed by more than the method can tell apart."
    lod = h.get("lod_median_m")
    # the share from the cell counts, not change_numbers' 3-decimal significant_share (1 cell of 2500 is not "0 %")
    n = h.get("cells_compared") or 0
    share = (e["cells"] + a["cells"]) / n if n else 0.0
    out["share"] = (f"{fmt_pct(share)}{sp}% of the measured beach changed measurably"
                    + (f"; changes smaller than about {cm_of(lod)}{sp}cm cannot be told from noise." if lod else "."))
    return out


UNIFORM_RE = re.compile(r"WARNING: (\d+)% of the (\d+) compared cells moved the same way, by a median ([+-]?[\d.]+) m")
FEW_RE = re.compile(r"NOTE: only (\d+) cell\(s\) compared")
LOD_RE = re.compile(r"^level of detection\s*:\s*median ([\d.]+) m", re.M)


def caution_lines(text, setup=None, turned=(), drift=None, lod=None, extra=()):
    """The caution banner's lines, in plain words (empty: no caution). text: dem_change.py's printed output (its
    uniform-change WARNING and its 'only N cells compared' NOTE); setup: change_summary.json's setup record;
    turned: cameras that turned in the post window but not in the pre; drift: the rebuilt pre DEM minus the
    original (m); lod: the median level of detection (m); extra: lines of the caller's own (standalone: the two
    DEMs' windows overlap)."""
    out = []
    m = UNIFORM_RE.search(text or "")
    if m:
        med = float(m.group(3))
        out.append(f"Most of the beach ({m.group(1)} % of it) moved the same way, {'down' if med < 0 else 'up'} by "
                   f"about {fmt_h(med)} m: this looks more like a water-level or camera error than sand moving; "
                   "check before sharing.")
    m = FEW_RE.search(text or "")
    if m:
        out.append(f"Only {m.group(1)} cells could be compared (fewer than {MIN_UNIFORM_CELLS}): too few to say where "
                   "or how much the beach changed; the numbers are a rough hint only.")
    s = setup or {}
    if s.get("flag"):
        # in cm, as the headline's noise limit is: '0.05 m, more than the method's noise' beside 'about 6 cm' read
        # as a contradiction; one decimal when both round to the same whole cm
        err = s.get("c_error_25pct_m") or 0
        a, b = cm_of(err), (cm_of(lod) if lod else None)
        if b is not None and a == b:
            a, b = cm_of(err, 1), cm_of(lod, 1)
        out.append("The waves differed between the before and after days enough that wave setup alone could shift the "
                   f"heights by about {a} cm, more than "
                   + (f"the {b} cm the method can tell apart" if b is not None else "the method's noise")
                   + ": read the change with care.")
    for cam in turned:
        out.append(f"Camera {cam} changed its aim after the storm (the daily pointing check), not before: part of "
                   "the change may be the camera's move, not the sand's.")
    if drift is not None and lod and abs(drift) > lod:
        out.append(f"The before-storm map, rebuilt today, differs from the one first built by {abs(drift):.2f} m "
                   f"(more than the {lod:.2f} m level of detection): processing changed in between; read the change "
                   "with care.")
    out += list(extra)
    return out


def in_short_lines(h, verdict, sentence, cautions):
    """The email's IN SHORT lines (plain ASCII): the verdict, the sand lost and gained (in m3/m first, the totals in
    parentheses) and the net, the typical / largest lowering (and the most in one place), the share that changed,
    then each caution."""
    t = headline_texts(h, verdict, plain=True)
    lines = [f"{verdict}. {sentence}",
             t["lost"] + "; " + t["gained"][0].lower() + t["gained"][1:] + "."
             + (" " + t["net_sentence"] if t.get("net_sentence") else ""),
             t["change"], t["share"] + (" Intertidal beach only." if t["share"].endswith(".") else "")]
    lines += [f"CAUTION: {c}" for c in cautions]
    return lines


def turned_cameras(flags, pre_dates, post_dates):
    """Cameras marked moved in the post window but not in the pre (storm_watch.do_change's rule)."""
    return [c for c in ("c1", "c2") if sw.moved(flags or {}, c, post_dates) and not sw.moved(flags or {}, c, pre_dates)]


def summary_record(h, text, setup=None, turned=(), drift=None, extra=()):
    """{headline, verdict, verdict_sentence, cautions, in_short} from the numbers and the change map's notes."""
    v, sentence = verdict_of(h)
    cautions = caution_lines(text, setup, turned, drift, h.get("lod_median_m"), extra)
    return {"headline": h, "verdict": v, "verdict_sentence": sentence, "cautions": cautions,
            "in_short": in_short_lines(h, v, sentence, cautions), "texts": headline_texts(h, v)}


# ---------------------------------------------------------------------
# storm mode: an event folder
# ---------------------------------------------------------------------

def read_json(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def check_event_dir(ed):
    if is_blind(Path(ed).name):
        raise Refused(f"event {Path(ed).name}: the blind check's date ({BLIND}) is never read")


def change_record(ed, part):
    """change_<part>/change_summary.json of an event folder, checked: a map, no window on the blind date."""
    check_event_dir(ed)
    cs = read_json(Path(ed) / f"change_{part}" / "change_summary.json")
    if not isinstance(cs, dict):
        raise NothingToDraw(f"{Path(ed).name}: no change_{part}/change_summary.json")
    if cs.get("status") != "map" or not cs.get("stem"):
        raise NothingToDraw(f"{Path(ed).name}: no change map for {part} ({cs.get('why') or cs.get('status')})")
    wins = [(cs.get("pre") or {}).get("window"), (cs.get("post") or {}).get("window"), cs.get("storm_dates")]
    if any(w and window_has_blind(w[0], w[1]) for w in wins) or is_blind(cs.get("stem")):
        raise Refused(f"{Path(ed).name} {part}: a window holds the blind check's date ({BLIND})")
    return cs


def change_text(cdir, cs):
    p = Path(cdir) / "dem_change.txt"
    try:
        return p.read_text()
    except OSError:
        return "\n".join(cs.get("dem_change_notes") or [])


def default_epsg():
    try:
        return station_env.geotiff_epsg()
    except Exception:
        return None


def event_pre(ed, part, cs, E):
    """The pre DEM an event's change map was made against: change_<part>/pre_<a>_<b> (rebuilt like for like), else
    the event's pre stem. -> (grid, header), or (None, None)."""
    ed = Path(ed)
    a, b = (cs.get("pre") or {}).get("window") or [None, None]
    pre_stem = ed / f"change_{part}" / f"pre_{a}_{b}"
    if not Path(f"{pre_stem}_dem.asc").exists() and (E.get("pre") or {}).get("stem"):
        pre_stem = ed / E["pre"]["stem"]
    if Path(f"{pre_stem}_dem.asc").exists():
        return dem_change.read_grid(f"{pre_stem}_dem.asc")
    return None, None


def event_numbers(ed, part, cfg=None, epsg=None):
    """storm_watch.py's call (in its own process: numbers only): the summary record of an event's change map. cfg:
    the storm watch's settings (STORM_FACING); epsg: the grids' frame (default GEOTIFF_EPSG)."""
    ed = Path(ed)
    cs = change_record(ed, part)
    cdir = ed / f"change_{part}"
    stem = ed / cs["stem"]
    diff, h = dem_change.read_grid(f"{stem}_diff.asc")
    sig, _ = dem_change.read_grid(f"{stem}_sig.asc")
    text = change_text(cdir, cs)
    lod = cs.get("lod_median_m")
    if lod is None:
        m = LOD_RE.search(text)
        lod = float(m.group(1)) if m else None
    pre_w = (cs.get("pre") or {}).get("window") or []
    post_w = (cs.get("post") or {}).get("window") or []
    turned = turned_cameras(cs.get("pointing"), sw.drange(*pre_w) if len(pre_w) == 2 else [],
                            sw.drange(*post_w) if len(post_w) == 2 else [])
    pre_full, h_pre = event_pre(ed, part, cs, read_json(ed / "event.json") or {})
    _, az, _ = beach_axis(diff, h, pre_full, h_pre, cfg, default_epsg() if epsg is None else epsg)
    rec = summary_record(headline_numbers(diff, sig, h["cellsize"], lod, az, h), text, cs.get("setup"), turned,
                         cs.get("drift_rebuilt_minus_original_pre_m"))
    return rec


# ---------------------------------------------------------------------
# grids, the profile, the beach's direction
# ---------------------------------------------------------------------

def on_grid(src, hs, hd):
    """Grid `src` (header hs) on grid hd's cells (same cell size), NaN where it has none."""
    out = np.full((int(hd["nrows"]), int(hd["ncols"])), np.nan)
    cell = hd["cellsize"]
    if abs(hs["cellsize"] - cell) > 1e-9:
        return out
    c0 = int(round((hd["xllcorner"] - hs["xllcorner"]) / cell))
    r0 = int(round((hd["yllcorner"] - hs["yllcorner"]) / cell))
    nr, nc = out.shape
    rs0, rs1 = max(0, r0), min(src.shape[0], r0 + nr)
    cs0, cs1 = max(0, c0), min(src.shape[1], c0 + nc)
    if rs1 > rs0 and cs1 > cs0:
        out[rs0 - r0:rs1 - r0, cs0 - c0:cs1 - c0] = src[rs0:rs1, cs0:cs1]
    return out


def cell_centers(h, shape):
    nr, nc = shape
    c = h["cellsize"]
    return np.meshgrid(h["xllcorner"] + (np.arange(nc) + 0.5) * c, h["yllcorner"] + (np.arange(nr) + 0.5) * c)


def seaward_azimuth(E, N, z, facing=None, epsg=None):
    """The seaward direction (deg from grid north) of the compared cells: STORM_FACING (deg true, turned to grid
    north) when set; else the minor principal axis of the cells' positions (the intertidal band is long
    alongshore), pointing where the pre DEM falls (least-squares slope); a patch not ROUND_RATIO times longer than
    wide: the downhill direction of a plane through it. The minor axis is checked against that plane: more than 45
    deg off its downhill direction (a narrow view, or a small patch, longer across the beach than along it), the
    long axis is the cross-shore one, pointed downhill. -> (azimuth or None, how)."""
    E, N, z = (np.asarray(a, float).ravel() for a in (E, N, z))
    if facing is not None:
        g = 0.0
        if epsg is not None and E.size:
            try:
                g = geo_utm.grid_convergence_deg(float(np.mean(E)), float(np.mean(N)), epsg)
            except Exception:
                g = 0.0
        return (float(facing) + g) % 360, "STORM_FACING"
    ok = np.isfinite(E) & np.isfinite(N) & np.isfinite(z)
    E, N, z = E[ok], N[ok], z[ok]
    if E.size < 3:
        return None, "too few cells"
    x, y = E - E.mean(), N - N.mean()
    w, v = np.linalg.eigh(np.cov(np.vstack([x, y])))
    coef = np.linalg.lstsq(np.column_stack([np.ones_like(x), x, y]), z, rcond=None)[0]
    g = float(np.hypot(coef[1], coef[2]))
    down = -coef[1:] / g if g >= FLAT_SLOPE else None          # the plane's downhill direction (None: flat)
    if w[1] >= ROUND_RATIO * max(w[0], 1e-12):
        minor, major = v[:, 0], v[:, 1]
        if down is not None and abs(float(minor @ down)) < math.cos(math.radians(45)):
            u = major if float(major @ down) > 0 else -major
            how = "principal axes (the long one runs across the beach: the slope says so)"
        else:
            s = x * minor[0] + y * minor[1]
            slope = np.linalg.lstsq(np.column_stack([np.ones_like(s), s]), z, rcond=None)[0][1]
            u = -minor if slope > 0 else minor
            how = "principal axes"
    else:
        if g < 1e-9:
            return None, "a flat, round patch"
        u = -coef[1:] / g
        how = "plane fit"
    return float(math.degrees(math.atan2(u[0], u[1])) % 360), how


def profile_bins(Ec, Nc, pre, post, az, cell):
    """The typical cross-shore profile: cells compared in both, binned one cell wide along the seaward direction
    `az` (deg); the median pre and post height of each bin with >= MIN_BIN_CELLS cells. x from the landward end."""
    ok = np.isfinite(pre) & np.isfinite(post)
    if az is None or ok.sum() < MIN_BIN_CELLS:
        return {"x": [], "pre": [], "post": [], "n": []}
    u = (math.sin(math.radians(az)), math.cos(math.radians(az)))
    s = Ec[ok] * u[0] + Nc[ok] * u[1]
    s = s - s.min()
    k = np.floor(s / cell + 0.5).astype(int)      # centered on the cell rows: a grid-aligned beach puts each row in one bin
    xs, a, b, n = [], [], [], []
    for j in range(int(k.max()) + 1):
        m = k == j
        if m.sum() >= MIN_BIN_CELLS:
            xs.append(j * cell)
            a.append(float(np.median(pre[ok][m])))
            b.append(float(np.median(post[ok][m])))
            n.append(int(m.sum()))
    return {"x": xs, "pre": a, "post": b, "n": n}


def profile_same_text(pr, any_significant):
    """The profile's label when before and after are the same within 3 cm everywhere across the beach, else None.
    With colored cells on the map it says that the typical profile hides them (a scarp in one stretch of the beach
    is not 'the same')."""
    a, b = np.asarray(pr["pre"], float), np.asarray(pr["post"], float)
    if not a.size or float(np.max(np.abs(b - a))) >= 0.03:
        return None
    return "Before and after: the same within a few cm" + (
        "\n(the changes are in places: see the map)" if any_significant else "")


# ---------------------------------------------------------------------
# time and the waves
# ---------------------------------------------------------------------

def local_naive(dt, tz):
    """A UTC datetime in the station's zone, as a naive datetime (matplotlib's axis); UTC when no zone reads."""
    t = sw.to_zone(dt, tz) if tz else None
    if t is None:
        return sw.utc(dt).replace(tzinfo=None)
    if hasattr(t, "to_pydatetime"):
        t = t.to_pydatetime()
    return t.replace(tzinfo=None)


def local_stamp(dt, tz):
    """'Tue 17 Nov 2026 08:50 EST'."""
    t = sw.to_zone(dt, tz) if tz else None
    if t is None:
        return sw.utc(dt).strftime("%a %d %b %Y %H:%M UTC")
    return t.strftime("%a %d %b %Y %H:%M ") + (t.tzname() or tz)


def read_waves(base, cfg, h1, notes=None):
    """storm_watch.read_observed under owg.sh's lock, as its observe() reads them (marconi_waves.py rewrites
    archive/waves_marconi.csv in place): waited for up to OWG_LOCK_WAIT_S, read without it when owg.sh still holds
    it (a note). The lock is taken only when logs/owg.lock exists (nothing is created). -> Obs, or None."""
    lock, lockf = Path(base) / "logs/owg.lock", None
    if lock.exists():
        try:
            lockf = sw.take_lock(lock, OWG_LOCK_WAIT_S, poll=5.0)
        except Exception:                   # no flock(2) here: read as before
            lockf = None
        else:
            if lockf is None and notes is not None:
                notes.append(f"owg.sh held logs/owg.lock for {OWG_LOCK_WAIT_S:g} s: the waves were read without it")
    try:
        return sw.read_observed(base, sw.hour_dt(h1), cfg, h_end=h1)
    except Exception:
        return None
    finally:
        sw.release_lock(lockf)


def wave_series(base, cfg, h0, h1, bands, notes=None):
    """The hourly beach-equivalent wave height (storm_watch.read_observed's 'val') on [h0, h1] in local time, the
    bands [(label, h_start, h_end)] and the peak (in the storm band, else anywhere). None when there is no value."""
    o = read_waves(base, cfg, h1, notes)
    if o is None:
        return None
    hs = np.full(h1 - h0 + 1, np.nan)
    k0 = h0 - o.h0
    val = o.val
    for k in range(hs.size):
        j = k0 + k
        if 0 <= j < o.n:
            hs[k] = val[j]
    if not np.isfinite(hs).any():
        return None
    tz = cfg.get("STORM_TZ")
    t = [local_naive(sw.hour_dt(h0 + k), tz) for k in range(hs.size)]
    peak_band = [b for b in bands if b[0] in ("Storm", "Between")]
    pk = None
    for lab, a, b in peak_band + [("all", h0, h1)]:
        m = np.zeros(hs.size, bool)
        m[max(0, a - h0):max(0, min(hs.size, b - h0 + 1))] = True
        m &= np.isfinite(hs)
        if m.any():
            k = int(np.flatnonzero(m)[np.argmax(hs[m])])
            pk = {"hs": float(hs[k]), "t": t[k], "h": h0 + k, "text": f"Peak {hs[k]:.1f} m, {t[k]:%d %b %H:%M}"}
            break
    return {"t": t, "hs": hs, "bands": [(lab, local_naive(sw.hour_dt(a), tz), local_naive(sw.hour_dt(b), tz))
                                        for lab, a, b in bands],
            "peak": pk, "tz": (to_tzname(sw.hour_dt(h1), tz))}


def to_tzname(dt, tz):
    t = sw.to_zone(dt, tz) if tz else None
    return (t.tzname() if t is not None else "UTC") or tz


def date_text(a, b):
    """'3–9 Nov 2026' for two ISO dates."""
    import dem_figure
    return dem_figure.date_range_text(str(a)[:10], str(b)[:10])


# ---------------------------------------------------------------------
# the inputs of a page: an event's change map, or two stems
# ---------------------------------------------------------------------

def load_cfg(base, settings=None):
    """The storm watch's settings as storm_watch.py reads them (storm_watch_station.conf, then
    storm_watch_settings.conf or its --settings FILE; the cron's for the defaults)."""
    base = Path(base)
    cron, _ = sw.cron_settings(base)
    cfg, _ = sw.load_settings([base / sw.STATION_FILE, Path(settings) if settings else base / sw.SETTINGS_FILE], cron)
    return cfg


def photo_for(basemap, epsg, over):
    """dem_aerial's photo in the grids' frame over `over`, and the page's words for it."""
    try:
        import dem_aerial
        ph, why = dem_aerial.find_photo(basemap, epsg, over=over)
    except Exception as exc:
        ph, why = None, f"{type(exc).__name__}: {exc}"
    if ph is None:
        return None, ("No aerial photo on this station (python3 fetch_aerial.py fetches one); the pale gray "
                      "shading is the beach before the storm."), why
    rec = ph.get("rec") or {}
    name = rec.get("short") or rec.get("name") or Path(ph["path"]).name
    when = rec.get("flown") or rec.get("year")
    text = (f"Photo: {name}" + (f" (flown {when})" if when and str(when) not in name else "")
            + "; the beach has changed since it was taken.")
    ph["credit_text"] = f"Photo credit: {rec['credit']}." if rec.get("credit") else ""
    return ph, text, ""


def beach_axis(diff, h, pre_full, h_pre, cfg, epsg):
    """The pre DEM on the change grid, and the seaward direction of the compared cells (seaward_azimuth: STORM_FACING
    of cfg when set, else the cells' shape and the pre DEM's slope). -> (pre, azimuth or None, how)."""
    pre = on_grid(pre_full, h_pre, h) if pre_full is not None else np.full(diff.shape, np.nan)
    Ec, Nc = cell_centers(h, diff.shape)
    both = np.isfinite(diff) & np.isfinite(pre)
    az, how = seaward_azimuth(Ec[both], Nc[both], pre[both], (cfg or {}).get("STORM_FACING"), epsg)
    return pre, az, how


def common_inputs(diff, sig, h, pre_full, h_pre, cfg, base, basemap, rec, epsg):
    """What both modes share: the grids on one frame, the profile, the photo."""
    pre, az, how = beach_axis(diff, h, pre_full, h_pre, cfg, epsg)
    ok = np.isfinite(diff)
    Ec, Nc = cell_centers(h, diff.shape)
    both = ok & np.isfinite(pre)
    post = np.where(both, pre + diff, np.nan)
    prof = profile_bins(Ec, Nc, np.where(both, pre, np.nan), post, az, h["cellsize"])
    c = h["cellsize"]
    over = (float(Ec[ok].min() - c / 2), float(Ec[ok].max() + c / 2), float(Nc[ok].min() - c / 2),
            float(Nc[ok].max() + c / 2)) if ok.any() else None
    ph, photo_text, photo_why = photo_for(basemap, epsg, over)
    s_ok = np.isfinite(sig)
    lim = nice_limit(sig[s_ok] if s_ok.any() else diff[ok])
    return {"diff": diff, "sig": sig, "h": h, "pre": pre, "pre_full": pre_full, "h_pre": h_pre, "az": az,
            "az_how": how, "profile": prof, "photo": ph, "photo_text": photo_text, "photo_why": photo_why,
            "lim": lim, "rec": rec, "epsg": epsg, "site": sw.site_of(cfg), "station": sw.station_of(cfg),
            "cfg": cfg, "base": Path(base), "notes": []}


def intertidal_text(cfg, pre, ok):
    if sw.is_caco05(cfg):
        rng = "about −0.8 to +1.0 m NAVD88 at CACO-05"
    else:
        z = pre[ok & np.isfinite(pre)]
        rng = (f"about {np.percentile(z, 5):+.1f} to {np.percentile(z, 95):+.1f} m NAVD88 here".replace("-", "−")
               if z.size else "a band of about 2 m")
    return ("The cameras measure only the intertidal beach, between the low and high water lines "
            f"({rng}). The dune, the bluff and the upper beach are not measured here: a GPS or drone survey is "
            "needed for those.")


def method_text(h):
    lod = h.get("lod_median_m")
    head = ("How to read it: a cell is colored only where the change is larger than the method's noise there "
            "(95 % level of detection" + (f", about {cm_of(lod)} cm here" if lod else "") + "); ")
    if not has_per_m(h):
        return head + "the volumes add up those cells only, over the measured beach: not a sediment budget."
    return (head + f"the volumes add up those cells only, and per meter of beach they are divided by the "
            f"{fmt_num(h['length_m'])} m of beach measured (its {h['bin_m']:g} m stretches alongshore that hold "
            "compared cells). Volumes per meter of beach cover only the measured intertidal width (about "
            f"{fmt_num(h['width_m'])} m across here), not the whole beach profile: not a sediment budget.")


def short_date(d):
    """'16 Nov' for an ISO date."""
    x = datetime.strptime(str(d)[:10], "%Y-%m-%d")
    return f"{x.day} {x:%b}"


def in_days(days):
    return "in a day or two" if days <= 1 else f"in about {days} days"


def first_look_tag(E, cfg, pa, pb, p1):
    """The post3 page's tag: a first look, and what follows it, by storm_watch.try_post7's own rules: the
    STORM_POST_DAYS map (in about as many days as its window runs past this one's); a shorter one when the next
    storm cut the post window after this one's; none when the cut came within it, or when these usable days took
    the whole window (post7 is then 'same as post3'). Once the event has decided post7 (a redraw), what it did."""
    pd = int(cfg.get("STORM_POST_DAYS") or 7)
    head = f"FIRST LOOK: {sw.plural(p1, 'usable day')} after the storm; "
    fp = E.get("first_post") or pa
    if not (fp and pb):
        return head + f"a {pd}-day map should follow"
    cap = sw.dadd(fp, pd - 1)
    ob = E.get("observed") or {}
    cut = ob.get("cut_date") if (ob.get("cut_state") in ("pending", "cut") and ob.get("cut_date")
                                 and ob["cut_date"] <= cap) else None
    p7 = E.get("post7") or {}
    c7 = (E.get("change") or {}).get("post7") or {}
    if c7.get("status") == "map" and p7.get("window"):
        w = p7["window"]
        return head + (f"the {pd}-day map" if w[1] == cap else "a longer map") + f" ({date_text(*w)}) has followed"
    if p7 or c7:
        return head + "no longer post-storm map was made: this is the only one"
    if cut and cut <= pb:
        return head + "the next storm came right after: this " + ("is" if ob.get("cut_state") == "cut" else
                                                                   "may be") + " the only post-storm map"
    if cut:
        return (head + f"a longer map (to {short_date(cut)}, before the next storm) should follow "
                + in_days(sw.ddiff(cut, pb)))
    days = sw.ddiff(cap, pb)
    if days <= 0:
        mu = int(cfg.get("STORM_MIN_USABLE_DAYS") or 3)
        return head + f"they took the whole {pd}-day window: " + ("this is the only post-storm map" if p1 >= mu else
                                                                   "a longer map may follow")
    return head + f"the {pd}-day map follows {in_days(days)}"


def event_inputs(ed, part, base, cfg, basemap, epsg):
    """A page's inputs from an event folder: change_<part>/ (change_summary.json, the grids, dem_change.txt, the
    rebuilt pre DEM), event.json for the storm's own times, the waves from BASE."""
    ed = Path(ed)
    cs = change_record(ed, part)
    cdir = ed / f"change_{part}"
    E = read_json(ed / "event.json") or {}
    stem = ed / cs["stem"]
    diff, h = dem_change.read_grid(f"{stem}_diff.asc")
    sig, _ = dem_change.read_grid(f"{stem}_sig.asc")
    rec = event_numbers(ed, part, cfg, epsg)
    a, b = (cs.get("pre") or {}).get("window") or [None, None]
    pa, pb = (cs.get("post") or {}).get("window") or [None, None]
    pre_full, h_pre = event_pre(ed, part, cs, E)
    inp = common_inputs(diff, sig, h, pre_full, h_pre, cfg, base, basemap, rec, epsg)
    tz = cfg.get("STORM_TZ")
    ob = E.get("observed") or {}
    on, end = sw.parse_iso(ob.get("onset")), sw.parse_iso(ob.get("end"))
    sd = cs.get("storm_dates") or E.get("storm_dates")
    if on is not None and end is not None:
        d1, d2 = local_naive(on, tz).date().isoformat(), local_naive(end - timedelta(hours=1), tz).date().isoformat()
    elif sd:
        d1, d2 = sd
    else:
        d1 = d2 = None
    site = sw.site_of(cfg)
    inp["title"] = (f"{site} after the storm of {date_text(d1, d2)}" if d1 else f"{site} after the storm")
    inp["subtitle"] = (f"Camera survey of the intertidal beach: before ({date_text(a, b)}) and after "
                       f"({date_text(pa, pb)})")
    if part == "post3":
        p1 = len((cs.get("post") or {}).get("usable") or []) or cfg.get("STORM_POST1_USABLE", 3)
        inp["tag"] = first_look_tag(E, cfg, pa, pb, p1)
    else:
        inp["tag"] = None
    # Google Earth's layer name: which map this is (post3's and post7's are otherwise the same title)
    inp["kmz_name"] = (inp["title"] + (f" (first look: {date_text(pa, pb)})" if part == "post3" else
                                       f" (after: {date_text(pa, pb)})") if pa and pb else inp["title"])
    # the waves: the pre window's start to the post window's end; the storm from its observed onset to its end
    inp["waves"] = None
    if a and b and pa and pb:
        h0, h1 = sw.date_hour0(a), sw.date_hour0(pb) + 23
        bands = [("Before", sw.date_hour0(a), sw.date_hour0(b) + 24)]
        if on is not None and end is not None:
            bands.append(("Storm", sw.hour_of(on), sw.hour_of(end)))
        elif sd:
            bands.append(("Storm", sw.date_hour0(sd[0]), sw.date_hour0(sd[1]) + 24))
        bands.append(("After", sw.date_hour0(pa), sw.date_hour0(pb) + 24))
        inp["waves"] = wave_series(base, cfg, h0, h1, bands, inp["notes"])
    made = sw.parse_iso(cs.get("utc"))
    tech = Path(cs["png"]).name if cs.get("png") else Path(cs["stem"]).name + ".png"
    inp["footer"] = [intertidal_text(cfg, inp["pre"], np.isfinite(diff)), method_text(rec["headline"]),
                     f"{sw.station_of(cfg)} storm watch, event {ed.name}, "
                     f"{'first post-storm map' if part == 'post3' else 'post-storm map'} ({part}); change map made "
                     + (local_stamp(made, tz) if made else "?") + f"; this page drawn {local_stamp(datetime.now(timezone.utc), tz)}. "
                     f"Details: {tech}, change_summary.json (in change_{part}/). "
                     + ((inp["photo"] or {}).get("credit_text") or "")]
    inp["names"] = {"png": cdir / f"storm_summary_{part}.png", "kmz": cdir / f"storm_summary_{part}.kmz",
                    "json": cdir / f"storm_summary_{part}.json"}
    inp["part"] = part
    return inp


def stem_window(stem):
    """(first, last) dates of a stem's _info.json: its requested window, else its first and last dates."""
    info = read_json(f"{stem}_info.json") or {}
    a, b = info.get("window_start"), info.get("window_end")
    if not (a and b):
        a, b = info.get("first_date"), info.get("last_date")
    return (str(a)[:10], str(b)[:10]) if a and b else (None, None), info


def standalone_inputs(pre, post, out, base, cfg, basemap, epsg, title=None):
    """Two dem_from_contours.py stems: the change map (dem_change.compare, as they were built: not rebuilt like for
    like) written into `out`, then the page's inputs."""
    pre, post, out = Path(pre), Path(post), Path(out)
    for s in (pre, post):
        if is_blind(s.name) or is_blind(s.parent.name):
            raise Refused(f"{s}: the blind check's date ({BLIND}) is never read")
    wins = {}
    for s in (pre, post):
        if not Path(f"{s}_dem.asc").exists():
            raise NothingToDraw(f"not found: {s}_dem.asc")
        (a, b), info = stem_window(s)
        if window_has_blind(a, b) or window_has_blind(info.get("first_date"), info.get("last_date")):
            raise Refused(f"{s.name}: its window {a}..{b} holds the blind check's date ({BLIND})")
        wins[s] = (a, b)
    (a, b), (pa, pb) = wins[pre], wins[post]
    extra = []
    if a and pa:
        if a > pa and b > pb:
            # swapped, the page would tell the opposite of what happened (erosion as accretion): refused
            raise Refused(f"--pre {pre.name} ({a}..{b}) is newer than --post {post.name} ({pa}..{pb}): swap them")
        if a <= pb and pa <= b:
            extra.append(f"The before and after maps share dates ({date_text(a, b)} and {date_text(pa, pb)}): a "
                         "change during the shared days shows only in part, so the numbers understate it.")
    out.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            res = dem_change.compare(str(pre), str(post), MIN_LOD_M, str(out), plot=True, min_count=5,
                                     min_uniform_cells=MIN_UNIFORM_CELLS)
    except SystemExit as exc:
        res = None
        buf.write(f"\n{exc}\n")
    text = buf.getvalue()
    (out / "dem_change.txt").write_text(text)
    if res is None:
        tail = [ln for ln in text.strip().splitlines() if ln.strip()][-1:] or ["?"]
        raise NothingToDraw(f"no change map: {tail[0].strip()}")
    stem = Path(str(res))
    diff, h = dem_change.read_grid(f"{stem}_diff.asc")
    sig, _ = dem_change.read_grid(f"{stem}_sig.asc")
    m = LOD_RE.search(text)
    lod = float(m.group(1)) if m else None
    turned = []
    if a and pb:
        flags = sw.pointing_flags(base, sw.drange(a, b) + sw.drange(pa, pb))
        turned = turned_cameras(flags, sw.drange(a, b), sw.drange(pa, pb))
    pre_full, h_pre = dem_change.read_grid(f"{pre}_dem.asc")
    _, az, _ = beach_axis(diff, h, pre_full, h_pre, cfg, epsg)
    rec = summary_record(headline_numbers(diff, sig, h["cellsize"], lod, az, h), text, None, turned, None, extra)
    inp = common_inputs(diff, sig, h, pre_full, h_pre, cfg, base, basemap, rec, epsg)
    site = sw.site_of(cfg)
    inp["title"] = title or (f"{site}: how the beach changed, {date_text(a, b)} to {date_text(pa, pb)}"
                             if a and pa else f"{site}: how the beach changed")
    inp["subtitle"] = ("Camera survey of the intertidal beach: before (" + (date_text(a, b) if a else pre.name)
                       + ") and after (" + (date_text(pa, pb) if pa else post.name) + ")")
    inp["tag"] = None
    when = f"{date_text(a, b)} to {date_text(pa, pb)}" if a and pa else f"{pre.name} to {post.name}"
    inp["kmz_name"] = inp["title"] if (a and pa and not title) else f"{inp['title']} ({when})"
    inp["waves"] = None
    if a and pb and a <= pb:
        h0, h1 = sw.date_hour0(a), sw.date_hour0(pb) + 23
        bands = [("Before", sw.date_hour0(a), sw.date_hour0(b) + 24)]
        if sw.date_hour0(pa) > sw.date_hour0(b) + 24:
            bands.append(("Between", sw.date_hour0(b) + 24, sw.date_hour0(pa)))
        bands.append(("After", sw.date_hour0(pa), sw.date_hour0(pb) + 24))
        inp["waves"] = wave_series(base, cfg, h0, h1, bands, inp["notes"])
    tz = cfg.get("STORM_TZ")
    inp["footer"] = [intertidal_text(cfg, inp["pre"], np.isfinite(diff)), method_text(rec["headline"]),
                     f"Not rebuilt like for like: {pre.name} and {post.name} are compared as they were built (their "
                     "processing may differ; the storm watch rebuilds its pre-storm DEM from today's waterline points "
                     f"instead). {sw.station_of(cfg)}; drawn {local_stamp(datetime.now(timezone.utc), tz)}. "
                     f"Details: {stem.name}.png, dem_change.txt. " + ((inp["photo"] or {}).get("credit_text") or "")]
    inp["names"] = {"png": out / "storm_summary.png", "kmz": out / "storm_summary.kmz",
                    "json": out / "storm_summary.json"}
    inp["part"] = None
    return inp


# ---------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------

def color_scale(lim):
    """(ListedColormap, BoundaryNorm, boundaries): classes of CLASS_STEP a side (3 to 5, round edges), red
    (lower) to blue (higher), light to dark; no class straddles 0."""
    from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap, to_hex
    n = max(1, int(round(lim / CLASS_STEP.get(lim, lim / 5))))
    b = np.linspace(-lim, lim, 2 * n + 1)

    def arm(cols):
        cm = LinearSegmentedColormap.from_list("arm", cols)
        return [to_hex(cm(i / (n - 1))) for i in range(n)] if n > 1 else [cols[2]]
    cmap = ListedColormap(arm(LOST)[::-1] + arm(GAINED))
    return cmap, BoundaryNorm(b, cmap.N, clip=True), b


def required_box(h, ok):
    """The box the map must show (x0, x1, y0, y1): the compared cells with MAP_MARGIN_M around them, at least
    MIN_MAP_M each way."""
    Ec, Nc = cell_centers(h, ok.shape)
    c = h["cellsize"]
    b = [Ec[ok].min() - c / 2 - MAP_MARGIN_M, Ec[ok].max() + c / 2 + MAP_MARGIN_M,
         Nc[ok].min() - c / 2 - MAP_MARGIN_M, Nc[ok].max() + c / 2 + MAP_MARGIN_M]
    for i in (0, 2):
        if b[i + 1] - b[i] < MIN_MAP_M:
            mid = (b[i] + b[i + 1]) / 2
            b[i], b[i + 1] = mid - MIN_MAP_M / 2, mid + MIN_MAP_M / 2
    return tuple(float(x) for x in b)


def map_frame(R, box_w, box_h, photo_ext=None):
    """The map's extent and the size of its panel (in): the required box R widened (or heightened) toward the
    panel's shape, centered on R, but never past the aerial photo's edge (photo_ext; past it only where R itself
    is), so the map shows no blank margin beside the photo. When R's shape cannot fill the panel inside the photo,
    the panel shrinks to the extent (north up, one scale both ways): the page's background shows beside it.
    -> ((x0, x1, y0, y1), width_in, height_in)."""
    rw, rh = R[1] - R[0], R[3] - R[2]
    a = box_h / box_w
    Q = None
    qw = qh = float("inf")
    if photo_ext is not None:
        Q = (min(photo_ext[0], R[0]), max(photo_ext[1], R[1]), min(photo_ext[2], R[2]), max(photo_ext[3], R[3]))
        qw, qh = Q[1] - Q[0], Q[3] - Q[2]
    if rh / rw > a:
        w, hh = min(rh / a, qw), rh
    else:
        w, hh = rw, min(rw * a, qh)

    def place(lo, hi, size, qlo, qhi):
        # x0 with [lo, hi] inside [x0, x0 + size] inside [qlo, qhi]: centered on [lo, hi] as far as that allows
        a_, b_ = hi - size, lo
        if Q is not None:
            a_, b_ = max(a_, qlo), min(b_, qhi - size)
        return min(max((lo + hi) / 2 - size / 2, a_), b_)
    x0 = place(R[0], R[1], w, *(Q[:2] if Q else (0, 0)))
    y0 = place(R[2], R[3], hh, *(Q[2:] if Q else (0, 0)))
    s = min(box_w / w, box_h / hh)
    return (x0, x0 + w, y0, y0 + hh), w * s, hh * s


def wrap_px(fig, text, width_px, size, weight="normal"):
    """`text` wrapped to `width_px` as drawn at `size` pt (measured, not guessed)."""
    r = fig.canvas.get_renderer()
    probe = fig.text(0, 0, "", fontsize=size, fontweight=weight)

    def w(s):
        probe.set_text(s)
        return probe.get_window_extent(r).width
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for word in [x for x in para.split(" ") if x]:
            cand = (cur + " " + word).strip()
            if cur and w(cand) > width_px:
                lines.append(cur)
                cur = word
            else:
                cur = cand
        lines.append(cur)
    probe.remove()
    return lines


def ocean_spot(ext, ok, h, az, label_wh, inside=None, avoid=(), fallback=True):
    """Where the 'OCEAN' label goes (its center, m): wholly seaward of every compared cell (by a gap), inside the
    map and inside `inside` (the aerial photo: never on a blank margin), clear of the `avoid` boxes (x0, x1, y0, y1:
    the north arrow, the scale bar), as near as it can be to the middle of the room the map has seaward of the data,
    on the seaward line through the data's center. A map with no such room (and `fallback`): clear of the compared
    cells (by the gap) and seaward of their center. None when neither fits. label_wh: the label's box, width and
    height (m; a label turned on its side: its line height wide, its length tall)."""
    lw, lh = label_wh
    ux, uy = math.sin(math.radians(az)), math.cos(math.radians(az))
    Ec, Nc = cell_centers(h, ok.shape)
    c = h["cellsize"]
    cx, cy = float(Ec[ok].mean()), float(Nc[ok].mean())
    s_max = float(np.max((Ec[ok] - cx) * ux + (Nc[ok] - cy) * uy)) + c / 2 * (abs(ux) + abs(uy))
    line = min(lw, lh)                                       # the label's line height, however it is turned
    gap, pad = max(2.0, 0.3 * line), 0.15 * line
    b = list(ext)
    if inside is not None:
        b = [max(b[0], inside[0]), min(b[1], inside[1]), max(b[2], inside[2]), min(b[3], inside[3])]
    A = (b[0] + lw / 2 + pad, b[1] - lw / 2 - pad, b[2] + lh / 2 + pad, b[3] - lh / 2 - pad)
    if A[0] > A[1] or A[2] > A[3]:
        return None
    X, Y = np.meshgrid(np.linspace(A[0], A[1], 49), np.linspace(A[2], A[3], 49))
    t = (X - cx) * ux + (Y - cy) * uy
    perp = -(X - cx) * uy + (Y - cy) * ux
    free = np.ones(X.shape, bool)
    for a0, a1, b0, b1 in avoid:
        free &= ~((X + lw / 2 > a0) & (X - lw / 2 < a1) & (Y + lh / 2 > b0) & (Y - lh / 2 < b1))
    valid = free & (t - lw / 2 * abs(ux) - lh / 2 * abs(uy) >= s_max + gap)
    if not valid.any() and not fallback:
        return None
    if not valid.any():
        # no room seaward of all of it: anywhere seaward of the center, clear of every compared cell by the gap
        # (a summed-area table of the compared cells, looked up for each candidate's box)
        sat = np.zeros((ok.shape[0] + 1, ok.shape[1] + 1))
        sat[1:, 1:] = np.cumsum(np.cumsum(ok, 0), 1)

        def idx(v, o, n):
            return np.clip(np.floor((v - o) / c).astype(int), 0, n)
        c0 = idx(X - lw / 2 - gap, h["xllcorner"], ok.shape[1])
        c1 = idx(X + lw / 2 + gap, h["xllcorner"], ok.shape[1] - 1) + 1
        r0 = idx(Y - lh / 2 - gap, h["yllcorner"], ok.shape[0])
        r1 = idx(Y + lh / 2 + gap, h["yllcorner"], ok.shape[0] - 1) + 1
        hits = sat[r1, c1] - sat[r0, c1] - sat[r1, c0] + sat[r0, c0]
        valid = free & (t > 0) & (hits == 0)
        if not valid.any():
            return None
    target = (t[valid].min() + t[valid].max()) / 2
    score = np.where(valid, perp ** 2 + (t - target) ** 2, np.inf)
    i = int(np.argmin(score))
    return float(X.flat[i]), float(Y.flat[i])


PORT_MAP_W = 3.6          # in: the widest a portrait map is (its key beside it)
KEY_H = 1.45              # in: a landscape map's key under it (the color bar, the legend, the photo's words)
WAVES_MIN_H = 1.1         # in: the waves panel at its smallest


def draw_page(inp, output):
    """The page (PNG, ~1600 x 1000 px; taller when the words need it). -> {'size_px', 'map_extent', 'map_bbox_px',
    'height_in', 'photo', 'legend_px', 'layout' ('landscape' or 'portrait'), 'photo_extent', 'ocean' (the label's
    center and box, m, or None), 'ocean_rotation' (0 level, 90 on its side), 'texts' (every text drawn)}."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib import patheffects
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import LinearSegmentedColormap, ListedColormap
    from matplotlib.patches import FancyBboxPatch, Rectangle
    from matplotlib.text import Text
    import dem_aerial

    rec, h, diff, sig = inp["rec"], inp["h"], inp["diff"], inp["sig"]
    W = PAGE_W_IN
    ok = np.isfinite(diff)
    s_ok = np.isfinite(sig)
    cautions = rec["cautions"]
    texts = rec["texts"]
    halo = [patheffects.withStroke(linewidth=3, foreground="white")]
    with plt.rc_context({"font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2,
                         "ytick.color": INK2, "text.color": INK, "axes.linewidth": 0.8}):
        fig = plt.figure(figsize=(W, PAGE_H_IN), dpi=DPI, facecolor="white")
        renderer = fig.canvas.get_renderer()
        # the heights the text needs, measured: the tag, the banner, the footer
        ban_lines = []
        for c in cautions:
            wl = wrap_px(fig, c, (W - 1.2) * DPI, 11)
            ban_lines += [("• " if i == 0 else "   ") + t for i, t in enumerate(wl)]
        foot_lines = []
        for p in inp["footer"]:
            foot_lines += wrap_px(fig, p, (W - 0.7) * DPI, 8.5)
        tag_h = 0.36 if inp.get("tag") else 0.0
        ban_h = (0.42 + 0.215 * len(ban_lines)) if ban_lines else 0.0
        foot_h = 0.17 * len(foot_lines) + 0.15
        top = 1.0 + tag_h + (ban_h + 0.12 if ban_h else 0.0)          # content starts here (in from the top)

        # the right column's words, measured first: the page grows (its map with it) when they need the room
        rx, rw = 9.05, 6.6
        tile_w = rw / 2 - 0.1
        v_lines = wrap_px(fig, rec["verdict_sentence"], rw * DPI, 11.5)
        caption = texts.get("per_m_caption") or ""
        tiles = [("Sand lost", texts["lost_value"], texts["lost_sub"], LOST[2]),
                 ("Sand gained", texts["gained_value"], texts["gained_sub"], GAINED[2])]
        subs = [wrap_px(fig, sub, tile_w * DPI, 10) if sub else [] for _, _, sub, _ in tiles]
        net = texts.get("net") or ""
        para = [wrap_px(fig, s_, rw * DPI, 12) for s_ in (texts["change"], texts["share"])]
        r = {"sentence": 0.45}
        y = 0.45 + 0.21 * len(v_lines) + 0.1
        if caption:
            r["caption"], y = y, y + 0.27
        r["tiles"] = y
        y = y + 0.72 + 0.175 * max(len(s) for s in subs) + 0.1
        if net:
            r["net"], y = y, y + 0.32
        r["para"] = y
        y += sum(0.225 * len(p) + 0.08 for p in para)
        head_end = top + max(y, 2.9)
        prof_cap = wrap_px(fig, "Median heights across the measured beach: a change in one stretch of it shows more "
                                "on the map.", rw * DPI, 9.5)
        p_top = head_end + 0.05
        p_ax_top, p_ax_h = p_top + 0.6 + 0.17 * (len(prof_cap) - 1), 1.3
        w_top = p_ax_top + p_ax_h + 0.62
        w_ax_top = w_top + 0.36
        left_need = top + 8.05 + foot_h               # the left column: map, color bar, legend, photo words
        H = max(PAGE_H_IN, left_need, w_ax_top + WAVES_MIN_H + 0.7 + foot_h)
        m_h = 5.6 + (H - max(PAGE_H_IN, left_need))
        fig.set_size_inches(W, H)

        def box(x, t, w, hh):
            return [x / W, 1 - (t + hh) / H, w / W, hh / H]

        def text_at(x, t, s, **kw):
            return fig.text(x / W, 1 - t / H, s, va="top", **kw)

        # title, subtitle, tag
        text_at(0.35, 0.22, inp["title"], fontsize=21, fontweight="bold", color=INK)
        text_at(0.35, 0.66, inp["subtitle"], fontsize=12.5, color=INK2)
        if inp.get("tag"):
            fig.text(0.35 / W, 1 - 1.18 / H, inp["tag"], fontsize=11, fontweight="bold", color=INK, va="center",
                     bbox=dict(boxstyle="round,pad=0.35", fc="#f2f1ed", ec=INK, lw=1.0))
        # the caution banner
        if ban_lines:
            t0 = 1.0 + tag_h + 0.05
            fig.patches.append(FancyBboxPatch(((0.3) / W, 1 - (t0 + ban_h) / H), (W - 0.6) / W, ban_h / H,
                                              boxstyle="round,pad=0,rounding_size=0.006", transform=fig.transFigure,
                                              fc="white", ec=CAUTION, lw=2.2, figure=fig))
            text_at(0.5, t0 + 0.1, "CAUTION: these numbers may not mean that sand moved", fontsize=12,
                    fontweight="bold", color=INK)
            for i, ln in enumerate(ban_lines):
                text_at(0.5, t0 + 0.38 + 0.215 * i, ln, fontsize=11, color=INK)

        # ---- the map (left): landscape, its key under it; portrait (a tall measured area), its key beside it ----
        mx, mw = 0.35, 8.05
        text_at(mx, top + 0.02, "Where the beach changed", fontsize=14, fontweight="bold", color=INK)
        text_at(mx, top + 0.32, "Colored only where the change is larger than the method's noise", fontsize=10.5,
                color=INK2)
        m_top = top + 0.62
        photo = inp["photo"]
        pext = dem_aerial.photo_extent(photo) if photo is not None else None
        if ok.any():
            R = required_box(h, ok)
            portrait = (R[3] - R[2]) >= TALL_RATIO * (R[1] - R[0])
            ext, bw, bh = map_frame(R, PORT_MAP_W if portrait else mw, m_h + KEY_H if portrait else m_h, pext)
        else:
            portrait, ext, bw, bh = False, (0.0, 1.0, 0.0, 1.0), mw, m_h
        ax = fig.add_axes(box(mx, m_top, bw, bh))
        mode = "photo" if photo is not None else "plain"
        ax.set_facecolor(PLAIN_FACE)
        c = h["cellsize"]
        gext = (h["xllcorner"], h["xllcorner"] + diff.shape[1] * c, h["yllcorner"], h["yllcorner"] + diff.shape[0] * c)
        if photo is not None:
            crop, pe = dem_aerial.photo_crop(photo, ext, int(bw * DPI * 2))
            if crop is not None:
                washed = (0.8 * crop.astype(float) + 0.2 * 255).astype(np.uint8)
                ax.imshow(washed, extent=pe, origin="upper", interpolation="bilinear", zorder=1)
            else:
                mode = "plain"
        if mode == "plain" and inp.get("pre_full") is not None:
            pf, hp = inp["pre_full"], inp["h_pre"]
            fin = np.isfinite(pf)
            if fin.any():
                lo, hi = np.percentile(pf[fin], [2, 98])
                cm = LinearSegmentedColormap.from_list("pre_gray", list(PRE_SHADE))
                cp = hp["cellsize"]
                ax.imshow(pf, origin="lower", cmap=cm, vmin=lo, vmax=max(hi, lo + 0.1), interpolation="nearest",
                          extent=(hp["xllcorner"], hp["xllcorner"] + pf.shape[1] * cp, hp["yllcorner"],
                                  hp["yllcorner"] + pf.shape[0] * cp), zorder=1)
        face, alpha = NOT_SIG[mode]
        ax.imshow(np.where(ok & ~s_ok, 1.0, np.nan), origin="lower", extent=gext, cmap=ListedColormap([face]),
                  vmin=0, vmax=1, alpha=alpha, interpolation="nearest", zorder=2)
        cmap, norm, bounds = color_scale(inp["lim"])
        ax.imshow(np.clip(sig, -inp["lim"], inp["lim"]), origin="lower", extent=gext, cmap=cmap, norm=norm,
                  interpolation="nearest", zorder=3)
        if ok.any():
            # the outline of the measured area, on the cells' edges (the mask 4 x finer, a zero border)
            up = 4
            m_up = np.pad(np.kron(ok.astype(float), np.ones((up, up))), 1, mode="constant")
            xs = gext[0] + (np.arange(m_up.shape[1]) - 0.5) * c / up
            ys = gext[2] + (np.arange(m_up.shape[0]) - 0.5) * c / up
            ax.contour(xs, ys, m_up, levels=[0.5], colors=[MEASURED_EDGE], linewidths=0.9, alpha=0.85, zorder=4)
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        ax.set_aspect("equal", adjustable="box", anchor="NW")
        ax.set_xticks([])
        ax.set_yticks([])
        span, tall = ext[1] - ext[0], ext[3] - ext[2]
        mpp = span / (bw * DPI)                                      # m per pixel on the map
        avoid = []
        if not s_ok.any():
            msg = "\n".join(wrap_px(fig, "No cell changed by more than the method can tell apart", 0.9 * bw * DPI, 12))
            mt = ax.text(0.5, 0.5, msg, transform=ax.transAxes, ha="center", va="center", fontsize=12, color=INK,
                         path_effects=halo, zorder=8)
            e = mt.get_window_extent(renderer)
            avoid.append((ext[0] + span / 2 - e.width * mpp / 2, ext[0] + span / 2 + e.width * mpp / 2,
                          ext[2] + tall / 2 - e.height * mpp / 2, ext[2] + tall / 2 + e.height * mpp / 2))
        L = dem_aerial.nice_length(span / 6)
        bx, by = ext[0] + 0.05 * span, ext[2] + 0.04 * tall
        ax.plot([bx, bx + L], [by, by], color=INK, lw=4, solid_capstyle="butt", zorder=8,
                path_effects=[patheffects.withStroke(linewidth=7, foreground="white")])
        ax.text(bx + L / 2, by + 0.015 * tall, f"{L:g} m", ha="center", va="bottom", fontsize=10.5,
                fontweight="bold", color=INK, zorder=8, path_effects=halo)
        avoid.append((bx - 8 * mpp, bx + L + 8 * mpp, ext[2], by + 0.015 * tall + 24 * mpp))
        ax.annotate("", xy=(0.06, 0.97), xytext=(0.06, 0.88), xycoords="axes fraction",
                    arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.8, mutation_scale=16), zorder=8)
        ax.text(0.06, 0.865, "N", transform=ax.transAxes, ha="center", va="top", fontsize=12, fontweight="bold",
                color=INK, path_effects=halo, zorder=8)
        avoid.append((ext[0], ext[0] + 0.06 * span + 20 * mpp, ext[3] - 0.135 * tall - 26 * mpp, ext[3]))
        ocean, ocean_rot = None, None
        if inp["az"] is not None and ok.any():
            col, hal = (("white", INK) if mode == "photo" else (INK2, "white"))
            # seaward of every compared cell: level first, a smaller font next; on a beach running more north-south
            # than east-west (the sea east or west of it) then turned on its side, along the shore, when the sea the
            # map shows is too narrow for it level. Only then anywhere clear of the data, seaward of its center.
            tries = [(fs, 0) for fs in (15, 13, 11)]
            if abs(math.sin(math.radians(inp["az"]))) > abs(math.cos(math.radians(inp["az"]))):
                tries += [(fs, 90) for fs in (15, 13, 11)]
            for fallback, (fs, rot) in [(fb, t_) for fb in (False, True) for t_ in tries]:
                ot = ax.text(0, 0, "OCEAN", ha="center", va="center", fontsize=fs, fontweight="bold", color=col,
                             rotation=rot, zorder=9,
                             path_effects=[patheffects.withStroke(linewidth=3, foreground=hal)])
                e = ot.get_window_extent(renderer)
                wh = ((e.width + 6) * mpp, (e.height + 6) * mpp)
                spot = ocean_spot(ext, ok, h, inp["az"], wh, pext if mode == "photo" else None, avoid, fallback)
                if spot is not None:
                    ot.set_position(spot)
                    ocean, ocean_rot = (spot[0], spot[1], wh[0], wh[1]), rot
                    break
                ot.remove()
        for s in ax.spines.values():
            s.set_edgecolor(AXIS)

        # the map's key: the color bar, the legend in words, the background's words
        if portrait:
            kx, kw, kt = mx + bw + 0.45, mw - bw - 0.45, m_top
            cb_x, cb_t, cb_w = kx, kt + 0.3, min(3.9, kw - 0.1)
            lx, l_t = kx, kt + 1.22
            wx, w_t, w_w, w_n = kx, kt + 1.22 + 4 * 0.27 + 0.2, kw, 4
        else:
            kt = m_top + bh
            cb_x, cb_t, cb_w = mx, kt + 0.42, 3.9
            lx, l_t = mx + 4.45, kt + 0.14
            wx, w_t, w_w, w_n = mx, kt + 1.28, mw, 2
        text_at(cb_x, cb_t - 0.3, "change in beach height (m)", fontsize=10.5, fontweight="bold", color=INK)
        cax = fig.add_axes(box(cb_x, cb_t, cb_w, 0.2))
        sm = ScalarMappable(norm=norm, cmap=cmap)
        sm.set_array([])
        cb = fig.colorbar(sm, cax=cax, orientation="horizontal", ticks=bounds)
        cb.ax.set_xticklabels([("+" if t > 1e-9 else "") + f"{round(t, 2):g}".replace("-", "−") for t in bounds])
        cb.outline.set_visible(False)
        cb.ax.tick_params(labelsize=8.5, length=2)
        text_at(cb_x, cb_t + 0.5, "◀ lower: sand lost", fontsize=10, color=INK)
        text_at(cb_x + cb_w, cb_t + 0.5, "higher: sand gained ▶", fontsize=10, color=INK, ha="right")
        bg_sample = "#d8cdb4" if mode == "photo" else "#e9e8e3"      # sand on the photo; the pre DEM's mid shading
        entries = [("lost", "Sand lost (beach lower)"), ("gained", "Sand gained (beach higher)"),
                   ("ns", "Measured, no clear change"), ("none", "Not measured (dune, upper beach, water)")]
        legend_axes = {}
        for i, (k, lab) in enumerate(entries):
            t = l_t + 0.27 * i
            sx = fig.add_axes(box(lx, t, 0.34, 0.18))
            legend_axes[k] = sx
            sx.set_xticks([])
            sx.set_yticks([])
            sx.set_xlim(0, 1)
            sx.set_ylim(0, 1)
            if k == "lost":
                sx.add_patch(Rectangle((0, 0), 0.5, 1, fc=LOST[1], ec="none"))
                sx.add_patch(Rectangle((0.5, 0), 0.5, 1, fc=LOST[3], ec="none"))
            elif k == "gained":
                sx.add_patch(Rectangle((0, 0), 0.5, 1, fc=GAINED[1], ec="none"))
                sx.add_patch(Rectangle((0.5, 0), 0.5, 1, fc=GAINED[3], ec="none"))
            elif k == "ns":
                # the veil over what is under it on the map (sand on the photo; the pre DEM's shading), outlined
                sx.add_patch(Rectangle((0, 0), 1, 1, fc=bg_sample, ec="none"))
                sx.add_patch(Rectangle((0, 0), 1, 1, fc=face, alpha=alpha, ec="none"))
            else:
                # what the map shows where nothing was measured: the photo itself; or the plain background and the
                # pre DEM's pale shading (never a white the map does not have)
                if mode == "photo":
                    sx.add_patch(Rectangle((0, 0), 1, 1, fc=bg_sample, ec="none"))
                else:
                    sx.add_patch(Rectangle((0, 0), 0.5, 1, fc=PLAIN_FACE, ec="none"))
                    sx.add_patch(Rectangle((0.5, 0), 0.5, 1, fc=bg_sample, ec="none"))
            for s in sx.spines.values():
                s.set_edgecolor(MEASURED_EDGE if k == "ns" else INK2 if k == "none" else AXIS)
                s.set_linestyle("--" if k == "none" else "-")
                s.set_linewidth(0.9 if k == "ns" else 0.8)
            text_at(lx + 0.45, t + 0.005, lab, fontsize=10.5, color=INK)
        for i, ln in enumerate(wrap_px(fig, inp["photo_text"], w_w * DPI, 9)[:w_n]):
            text_at(wx, w_t + 0.16 * i, ln, fontsize=9, color=INK2)

        # ---- the headline (top right) ----
        verdict = rec["verdict"] + (" (see the caution above)" if cautions else "")
        text_at(rx, top + 0.0, verdict, fontsize=20 if not cautions else 17, fontweight="bold", color=INK)
        for i, ln in enumerate(v_lines):
            text_at(rx, top + r["sentence"] + 0.21 * i, ln, fontsize=11.5, color=INK2)
        if caption:
            text_at(rx, top + r["caption"], caption, fontsize=10.5, color=INK2)
        y = top + r["tiles"]
        for j, ((lab, val, _, colr), sub) in enumerate(zip(tiles, subs)):
            tx = rx + j * (tile_w + 0.2)
            fig.patches.append(Rectangle((tx / W, 1 - (y + 0.2) / H), 0.17 / W, 0.17 / H, transform=fig.transFigure,
                                         fc=colr, ec="none", figure=fig))
            text_at(tx + 0.26, y + 0.0, lab, fontsize=12, fontweight="bold", color=INK2)
            text_at(tx, y + 0.28, val, fontsize=22, fontweight="bold", color=INK)
            for i, ln in enumerate(sub):
                text_at(tx, y + 0.72 + 0.175 * i, ln, fontsize=10, color=INK2)
        if net:
            text_at(rx, top + r["net"], net, fontsize=12, fontweight="bold", color=INK)
        y = top + r["para"]
        for p in para:
            for ln in p:
                text_at(rx, y, ln, fontsize=12, color=INK)
                y += 0.225
            y += 0.08

        # ---- the profile (middle right) ----
        text_at(rx, p_top, "The typical beach profile, before and after", fontsize=13, fontweight="bold", color=INK)
        for i, ln in enumerate(prof_cap):
            text_at(rx, p_top + 0.3 + 0.17 * i, ln, fontsize=9.5, color=INK2)
        pr = inp["profile"]
        if len(pr["x"]) >= 2:
            pax = fig.add_axes(box(rx + 0.55, p_ax_top, rw - 0.7, p_ax_h))
            x = np.array(pr["x"])
            a_, b_ = np.array(pr["pre"]), np.array(pr["post"])
            pax.fill_between(x, a_, b_, where=b_ < a_, interpolate=True, color=LOST[2], alpha=0.4, lw=0, zorder=2)
            pax.fill_between(x, a_, b_, where=b_ > a_, interpolate=True, color=GAINED[2], alpha=0.4, lw=0, zorder=2)
            pax.plot(x, a_, color=BEFORE_LINE, lw=2, zorder=3)
            pax.plot(x, b_, color=INK, lw=2, zorder=4)
            lo, hi = min(a_.min(), b_.min()), max(a_.max(), b_.max())
            same = profile_same_text(pr, s_ok.any())
            # room under the lowest point for the 'same' label (bottom left), so it never sits on the lines
            pax.set_ylim(lo - (max(0.3, 0.6 * (hi - lo)) if same else max(0.1, 0.12 * (hi - lo))),
                         hi + max(0.15, 0.3 * (hi - lo)))
            pax.set_xlim(x.min() - 0.5 * h["cellsize"], x.max() + 0.5 * h["cellsize"])
            # direct labels where the two lines are farthest apart: the higher line's label above it, the
            # other's below (one label where they are the same within a few cm)
            k = int(np.argmax(np.abs(b_ - a_)))
            right = k > 0.65 * (len(x) - 1)
            ha, dx = ("right", -4) if right else ("left", 4)
            if same:
                # bottom left: empty under a profile falling toward the ocean
                pax.text(0.02, 0.05, same, transform=pax.transAxes, ha="left", va="bottom", fontsize=10.5,
                         fontweight="bold", color=INK, path_effects=halo, zorder=6, linespacing=1.3)
            else:
                up = a_[k] > b_[k]
                pax.annotate("Before", (x[k], a_[k]), xytext=(dx, 7 if up else -7), textcoords="offset points",
                             ha=ha, va="bottom" if up else "top", fontsize=10.5, fontweight="bold", color=INK2,
                             path_effects=halo, zorder=6)
                pax.annotate("After", (x[k], b_[k]), xytext=(dx, -7 if up else 7), textcoords="offset points",
                             ha=ha, va="top" if up else "bottom", fontsize=10.5, fontweight="bold", color=INK,
                             path_effects=halo, zorder=6)
            pax.text(0.99, 0.95, "red: lower after   blue: higher after", transform=pax.transAxes, ha="right",
                     va="top", fontsize=9, color=INK2, path_effects=halo, zorder=6)
            pax.grid(True, color=GRID, lw=0.6)
            pax.set_axisbelow(True)
            pax.tick_params(labelsize=9, length=2)
            pax.set_ylabel("height (m, NAVD88)", fontsize=10)
            pax.set_xlabel("distance across the beach (m)  →  toward the ocean", fontsize=10)
            for s in ("top", "right"):
                pax.spines[s].set_visible(False)
        else:
            for i, ln in enumerate(wrap_px(fig, "Too few measured cells across the beach to draw a profile.",
                                           rw * DPI, 11.5)):
                text_at(rx, p_ax_top + 0.3 + 0.21 * i, ln, fontsize=11.5, color=INK2)

        # ---- the waves (bottom right) ----
        wv = inp.get("waves")
        text_at(rx, w_top, "The waves" + (f" (near the beach, hourly; times {wv['tz']})" if wv else ""), fontsize=13,
                fontweight="bold", color=INK)
        w_ax_h = max(WAVES_MIN_H, (H - foot_h - 0.55) - w_ax_top - 0.15)
        if wv:
            wax = fig.add_axes(box(rx + 0.55, w_ax_top, rw - 0.7, w_ax_h))
            t, hs = wv["t"], wv["hs"]
            top_y = float(np.nanmax(hs)) * 1.42 + 0.1
            for lab, a_, b_ in wv["bands"]:
                wax.axvspan(a_, b_, color=BAND.get(lab, "#ecebe7"), lw=0, zorder=1.5 if lab in ("Storm", "Between")
                            else 1)
                mid = a_ + (b_ - a_) / 2
                wax.text(mid, top_y * 0.97, lab, ha="center", va="top", fontsize=10, fontweight="bold", color=INK2,
                         zorder=5, clip_on=True)
            wax.plot(t, hs, color=WAVE_LINE, lw=1.6, zorder=3)
            pk = wv.get("peak")
            if pk:
                wax.plot([pk["t"]], [pk["hs"]], marker="o", ms=6, color=WAVE_LINE, mec="white", mew=1.2, zorder=4)
                frac = (mdates.date2num(pk["t"]) - mdates.date2num(t[0])) / max(
                    1e-9, mdates.date2num(t[-1]) - mdates.date2num(t[0]))
                right = frac < 0.6
                wax.annotate(pk["text"], (pk["t"], pk["hs"]), xytext=(8 if right else -8, -2),
                             textcoords="offset points", ha="left" if right else "right", va="center", fontsize=10,
                             fontweight="bold", color=INK, path_effects=halo, zorder=6)
            wax.set_ylim(0, top_y)
            wax.set_xlim(t[0], t[-1])
            wax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4, maxticks=8))
            wax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
            wax.grid(True, axis="y", color=GRID, lw=0.6)
            wax.set_axisbelow(True)
            wax.tick_params(labelsize=9, length=2)
            wax.set_ylabel("wave height (m)", fontsize=10)
            for s in ("top", "right"):
                wax.spines[s].set_visible(False)
        else:
            msg = ("No wave record for these dates (archive/waves_marconi.csv and the buoys' files have none)."
                   if sw.is_caco05(inp["cfg"]) else "No wave record for these dates (the station's wave files have none).")
            for i, ln in enumerate(wrap_px(fig, msg, rw * DPI, 11.5)):
                text_at(rx, w_ax_top + 0.3 + 0.21 * i, ln, fontsize=11.5, color=INK2)

        # ---- the footer ----
        f_top = H - foot_h + 0.02
        fig.add_artist(plt.Line2D([0.35 / W, (W - 0.35) / W], [1 - (f_top - 0.06) / H] * 2, color=GRID, lw=1,
                                  transform=fig.transFigure))
        for i, ln in enumerate(foot_lines):
            text_at(0.35, f_top + 0.17 * i, ln, fontsize=8.5, color=INK2)

        fig.canvas.draw()
        bb = ax.get_window_extent()
        Hpx = fig.bbox.height
        lay = {"size_px": (int(round(W * DPI)), int(round(H * DPI))), "map_extent": ext,
               "map_bbox_px": (bb.x0, Hpx - bb.y1, bb.x1, Hpx - bb.y0), "height_in": H, "photo": mode == "photo",
               "legend_px": {}, "layout": "portrait" if portrait else "landscape", "photo_extent": pext,
               "ocean": ocean, "ocean_rotation": ocean_rot,
               "texts": [t.get_text() for t in fig.findobj(Text) if t.get_text()]}
        for k, sx in legend_axes.items():            # each legend sample's box (x0, top, x1, bottom), px
            e = sx.get_window_extent()
            lay["legend_px"][k] = (e.x0, Hpx - e.y1, e.x1, Hpx - e.y0)
        tmp = Path(str(output) + ".part")
        fig.savefig(str(tmp), dpi=DPI, format="png", facecolor="white")
        plt.close(fig)
    os.replace(str(tmp), str(output))
    return lay


# ---------------------------------------------------------------------
# the Google Earth file
# ---------------------------------------------------------------------

def legend_png(lim, title, texts=None):
    """Google Earth's legend: the layer's name (which map: first look or 7-day, its dates), the color bar, the
    three keys. Taller by the name's lines past two. texts: a list that gets every text drawn."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.cm import ScalarMappable
    from matplotlib.patches import Rectangle
    cmap, norm, bounds = color_scale(lim)
    lines = textwrap.wrap(title, 34)
    H0 = 2.2                                              # inches below the name's first two lines
    H = H0 + 0.15 * max(0, len(lines) - 2)
    fig = plt.figure(figsize=(2.9, H), dpi=100)

    def fy(y):                                            # a height laid out on the 2.2 in legend, from its bottom
        return y * H0 / H
    fig.patch.set_alpha(0.88)
    fig.text(0.05, 1 - 0.05 * H0 / H, "\n".join(lines), fontsize=8.5, fontweight="bold", va="top", color=INK)
    cax = fig.add_axes([0.07, fy(0.52), 0.86, fy(0.09)])
    sm = ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal", ticks=[-lim, 0, lim])
    cb.ax.set_xticklabels([f"−{lim:g}", "0", f"+{lim:g}"])
    cb.ax.tick_params(labelsize=8)
    fig.text(0.07, fy(0.66), "change in beach height (m)", fontsize=8, color=INK2)
    for i, (fc, lab) in enumerate(((LOST[2], "sand lost (lower)"), (GAINED[2], "sand gained (higher)"),
                                   (NOT_SIG["photo"][0], "measured, no clear change"))):
        y = 0.27 - 0.1 * i
        fig.patches.append(Rectangle((0.07, fy(y)), 0.06, fy(0.07), transform=fig.transFigure, fc=fc, ec=AXIS,
                                     figure=fig))
        fig.text(0.16, fy(y + 0.035), lab, fontsize=8, va="center", color=INK)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, facecolor=fig.get_facecolor())
    if texts is not None:
        from matplotlib.text import Text
        texts += [t.get_text() for t in fig.findobj(Text) if t.get_text()]
    plt.close(fig)
    return buf.getvalue()


def write_kmz(inp, output):
    """The significant-change map for Google Earth: a see-through PNG ground overlay placed with gx:LatLonQuad (its
    four UTM corners in latitude/longitude, geo_utm.py), the legend as a screen overlay; dem_aerial.write_kmz's
    conventions (doc.kml first, written whole or not at all). -> {'quad', 'corners_utm', 'bytes', 'legend_texts'}."""
    from PIL import Image
    diff, sig, h, lim = inp["diff"], inp["sig"], inp["h"], inp["lim"]
    epsg = inp["epsg"]
    ok = np.isfinite(diff)
    s_ok = np.isfinite(sig)
    if not ok.any():
        raise ValueError("no compared cells")
    rows, cols = np.flatnonzero(ok.any(axis=1)), np.flatnonzero(ok.any(axis=0))
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    cmap, norm, _ = color_scale(lim)
    sub, sok, dok = sig[r0:r1, c0:c1], s_ok[r0:r1, c0:c1], ok[r0:r1, c0:c1]
    rgba = (cmap(norm(np.clip(np.where(sok, sub, 0.0), -lim, lim))) * 255).astype(np.uint8)
    rgba[..., 3] = np.where(sok, 235, 0)
    ns = dok & ~sok
    rgba[ns] = (236, 235, 232, 120)
    rgba = np.flipud(rgba)
    rgba = np.repeat(np.repeat(rgba, KMZ_UPSAMPLE, axis=0), KMZ_UPSAMPLE, axis=1)
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG", optimize=True)
    c = h["cellsize"]
    x0, x1 = h["xllcorner"] + c0 * c, h["xllcorner"] + c1 * c
    y0, y1 = h["yllcorner"] + r0 * c, h["yllcorner"] + r1 * c
    cE, cN = np.array([x0, x1, x1, x0]), np.array([y0, y0, y1, y1])        # LL, LR, UR, UL
    lon, lat = geo_utm.utm_to_lonlat(cE, cN, epsg)
    lon, lat = np.atleast_1d(lon), np.atleast_1d(lat)
    quad = " ".join(f"{a:.8f},{b:.8f}" for a, b in zip(lon, lat))
    rec = inp["rec"]
    t = rec["texts"]
    esc = html.escape
    name = inp.get("kmz_name") or inp["title"]          # which map: post3's first look, post7's, the windows
    desc = (f"<b>{esc(name)}</b><br/>" + (f"<b>{esc(inp['tag'])}</b><br/>" if inp.get("tag") else "")
            + f"{esc(inp['subtitle'])}<br/>{esc(rec['verdict'])}: {esc(rec['verdict_sentence'])}<br/>"
            f"{esc(t['lost'])}<br/>{esc(t['gained'])}<br/>"
            + (f"{esc(t['net_sentence'])}<br/>" if t.get("net_sentence") else "")
            + f"{esc(t['change'])}<br/>{esc(t['share'])}<br/>"
            + "".join(f"<b>Caution:</b> {esc(x)}<br/>" for x in rec["cautions"])
            + f"Red: sand lost (beach lower); blue: sand gained (higher); darker = more (scale ±{lim:g} m); light "
              "gray: measured, no clear change; clear: not measured (dune, upper beach, water). Intertidal beach "
              "only." + (f" Volumes per meter of beach cover only the measured intertidal width (about "
                         f"{fmt_num(rec['headline']['width_m'])} m across here), not the whole beach profile: not a "
                         "sediment budget." if has_per_m(rec["headline"]) else "")
            + f"<br/>Frame: {esc(station_env.frame_label(epsg))}; {esc(geo_utm.DATUM_NOTE)}. Google Earth's "
              "own imagery is of its own date: the beach has changed since.")
    kml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">\n'
           f"<Document><name>{esc(name)}</name><open>1</open><description><![CDATA[{desc}]]></description>\n"
           f"<GroundOverlay><name>Beach change (m)</name><color>ffffffff</color><drawOrder>1</drawOrder>"
           f"<Icon><href>change.png</href></Icon><altitudeMode>clampToGround</altitudeMode>"
           f"<gx:LatLonQuad><coordinates>{quad}</coordinates></gx:LatLonQuad></GroundOverlay>\n"
           f"<ScreenOverlay><name>Legend</name><Icon><href>legend.png</href></Icon>"
           f'<overlayXY x="0" y="0" xunits="fraction" yunits="fraction"/>'
           f'<screenXY x="0.01" y="0.06" xunits="fraction" yunits="fraction"/>'
           f'<size x="0" y="0" xunits="pixels" yunits="pixels"/></ScreenOverlay>\n'
           "</Document></kml>\n")
    tmp = Path(str(output) + ".part")
    legend_texts = []
    with zipfile.ZipFile(str(tmp), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("doc.kml", kml)                       # first: Google Earth opens the first .kml
        z.writestr("change.png", buf.getvalue())
        z.writestr("legend.png", legend_png(lim, name, legend_texts))
    os.replace(str(tmp), str(output))
    return {"quad": list(zip(lon, lat)), "corners_utm": list(zip(cE, cN)), "bytes": Path(output).stat().st_size,
            "legend_texts": legend_texts}


# ---------------------------------------------------------------------
# drawing a set of inputs, the CLI
# ---------------------------------------------------------------------

def draw_all(inp):
    """The page, the KMZ and the .json of one set of inputs. -> (exit code, lines to print)."""
    names = inp["names"]
    out, rc = [], 0
    for p in names.values():
        with contextlib.suppress(OSError):
            Path(str(p) + ".part").unlink()
    lay = None
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            lay = draw_page(inp, names["png"])
            out.append(f"wrote {names['png']}  ({lay['size_px'][0]} x {lay['size_px'][1]} px, "
                       f"{Path(names['png']).stat().st_size / 1e6:.2f} MB; "
                       + ("over the aerial photo" if lay["photo"] else "no aerial photo") + ")")
        except Exception as exc:
            import traceback
            traceback.print_exc(file=sys.stdout)
            out.append(f"page not drawn ({type(exc).__name__}: {exc})")
            rc = 1
        try:
            k = write_kmz(inp, names["kmz"])
            out.append(f"wrote {names['kmz']}  ({k['bytes'] / 1e6:.2f} MB; open in Google Earth)")
        except Exception as exc:
            import traceback
            traceback.print_exc(file=sys.stdout)
            out.append(f"Google Earth file not written ({type(exc).__name__}: {exc})")
            rc = 1
    rec = inp["rec"]
    js = {"part": inp.get("part"), "title": inp["title"], "verdict": rec["verdict"],
          "verdict_sentence": rec["verdict_sentence"], "headline": rec["headline"], "cautions": rec["cautions"],
          "in_short": rec["in_short"], "color_limit_m": inp["lim"], "seaward_deg": inp["az"],
          "seaward_from": inp["az_how"], "photo": inp["photo_text"] if inp["photo"] is not None else None,
          "png": Path(names["png"]).name if Path(names["png"]).exists() else None,
          "kmz": Path(names["kmz"]).name if Path(names["kmz"]).exists() else None,
          "drawn_utc": sw.iso_z(datetime.now(timezone.utc))}
    t = Path(str(names["json"]) + ".part")
    t.write_text(json.dumps(js, indent=1, default=str) + "\n")
    os.replace(str(t), str(names["json"]))
    out.append(f"{rec['verdict']}: " + " ".join(rec["in_short"][1:3]))
    for c in rec["cautions"]:
        out.append(f"caution: {c}")
    for n in inp.get("notes") or []:
        out.append(f"note: {n}")
    return rc, out


def read_summary_json(p):
    """A storm_summary_<part>.json (or storm_summary.json), read by any version: the color scale's limit under
    color_limit_m (a page drawn before had colour_limit_m), and the headline's volumes per meter of beach None when
    it was written before them. None when it does not read."""
    js = read_json(p)
    if not isinstance(js, dict):
        return None
    if "color_limit_m" not in js:
        js["color_limit_m"] = js.pop("colour_limit_m", None)
    hl = js.get("headline")
    if isinstance(hl, dict):
        for k in PER_M_KEYS:
            hl.setdefault(k, None)
    return js


def say(lines):
    for ln in lines:
        print(ln.replace("ERROR", "error").replace("WARNING", "warning"))


def event_parts(ed):
    """The parts of an event folder with a change map: [(part, change_summary)]."""
    out = []
    for part in ("post3", "post7"):
        cs = read_json(Path(ed) / f"change_{part}" / "change_summary.json")
        if isinstance(cs, dict) and cs.get("status") == "map" and cs.get("stem"):
            out.append((part, cs))
    return out


def events_root(base):
    return Path(base) / "archive/storm_watch/events"


def list_events(base):
    root = events_root(base)
    rows = []
    if root.is_dir():
        for ed in sorted(p for p in root.iterdir() if p.is_dir()):
            if is_blind(ed.name):
                continue
            parts = event_parts(ed)
            if parts:
                rows.append(f"{ed.name}: " + ", ".join(
                    f"{p} ({'page drawn' if (ed / f'change_{p}' / f'storm_summary_{p}.png').exists() else 'no page yet'})"
                    for p, _ in parts))
    print("\n".join(rows) if rows else f"no event with a change map in {root}")
    return 0


def redraw_event(ed, parts, base, cfg, basemap, epsg):
    rc = 0
    if not parts:
        raise NothingToDraw(f"{Path(ed).name}: no change map (change_post3/ or change_post7/)")
    for part in parts:
        inp = event_inputs(ed, part, base, cfg, basemap, epsg)
        r, lines = draw_all(inp)
        say([f"{Path(ed).name} {part}:"] + ["  " + ln for ln in lines])
        rc = max(rc, r)
    return rc


def forbidden_out(out, base, stems):
    """Why --out may not be used (the DEMs' own folders, archive/dems*), or None."""
    o = Path(out).resolve()
    for d in (Path(base).resolve() / "archive/dems", Path(base).resolve() / "archive/dems_model"):
        if o == d or d in o.parents:
            return f"--out {out}: never inside {d} (the DEM archive)"
    for s in stems:
        if o == Path(s).resolve().parent:
            return f"--out {out}: never next to the DEMs ({Path(s).name})"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=str(HERE), help="the station folder (default: this script's)")
    ap.add_argument("--pre", help="the BEFORE DEM: a dem_from_contours.py stem (without _dem.asc)")
    ap.add_argument("--post", help="the AFTER DEM: a dem_from_contours.py stem")
    ap.add_argument("--out", help="with --pre/--post: the output folder (default "
                                  "BASE/archive/storm_summary/<pre>_to_<post>/)")
    ap.add_argument("--title", help="with --pre/--post: the page's title")
    ap.add_argument("--event", help="an event of the storm watch: redraw its page(s) from its folder")
    ap.add_argument("--event-dir", help="an event folder (storm_watch.py's own call)")
    ap.add_argument("--part", choices=("post3", "post7"), help="with --event / --event-dir: one part only")
    ap.add_argument("--list", action="store_true", help="the events with change maps")
    ap.add_argument("--basemap", help="the aerial photo's folder (default BASE/basemap)")
    ap.add_argument("--settings", help="the storm watch's settings file, as its own --settings (default "
                                       "BASE/storm_watch_settings.conf, after BASE/storm_watch_station.conf)")
    args = ap.parse_args(argv)
    base = Path(args.base).resolve()
    basemap = Path(args.basemap) if args.basemap else base / "basemap"
    modes = [bool(args.pre or args.post), bool(args.event), bool(args.event_dir), args.list]
    if sum(modes) != 1 or (modes[0] and not (args.pre and args.post)):
        print("give --pre and --post, or --event, --event-dir or --list (one of them)")
        return 2
    if args.list:
        return list_events(base)
    if args.settings and not Path(args.settings).exists():
        print(f"--settings {args.settings}: no such file")
        return 2
    try:
        epsg = station_env.geotiff_epsg()
        cfg = load_cfg(base, args.settings)
        if args.event or args.event_dir:
            if args.event and (is_blind(args.event) or "/" in args.event or args.event.startswith(".")):
                raise Refused(f"--event {args.event}: not an event id this script reads")
            ed = Path(args.event_dir) if args.event_dir else events_root(base) / args.event
            check_event_dir(ed)
            if not ed.is_dir():
                raise NothingToDraw(f"no event folder {ed}")
            parts = [args.part] if args.part else [p for p, _ in event_parts(ed)]
            return redraw_event(ed, parts, base, cfg, basemap, epsg)
        pre, post = Path(args.pre), Path(args.post)
        for s in (pre, post):
            if is_blind(s.name) or is_blind(s.parent.name):
                raise Refused(f"{s}: the blind check's date ({BLIND}) is never read")
        out = Path(args.out) if args.out else base / "archive/storm_summary" / f"{pre.name}_to_{post.name}"
        why = forbidden_out(out, base, (pre, post))
        if why:
            raise Refused(why)
        inp = standalone_inputs(pre, post, out, base, cfg, basemap, epsg, args.title)
        rc, lines = draw_all(inp)
        say(lines)
        return rc
    except Refused as exc:
        print(f"refused: {exc}")
        return 2
    except NothingToDraw as exc:
        print(f"nothing drawn: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
