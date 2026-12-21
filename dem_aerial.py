#!/usr/bin/env python3
"""
The DEM And The Waterlines Over An Aerial Photo, And A Google Earth File
==========================================================================
Draws <stem>_dem_aerial.png, a north-up page for the daily email, and writes
<stem>_dem.kmz, the same DEM for Google Earth, from the grids
dem_from_contours.py writes (<stem>_dem.asc, _count.asc, _spread.asc,
_info.json), the waterline points the DEM is built from
(contour_points_ground.csv) and the aerial photo fetch_aerial.py keeps in
basemap/:

    python3 dem_aerial.py dem_intertidal_7day --contours contour_points_ground.csv

The cron (waterline_timex_cron.sh, step 6b, dem_aerial) runs it on the 7-day
DEM after its page, map and GeoTIFF, in a scratch folder, and moves the two
files into place, so the email never attaches a half-written one.

THE PAGE (about 1600 px wide), two maps side by side at the same scale, north
up, in the DEM's frame (CACO-05: NAD83(2011) / UTM 19N, EPSG:6348), both over
the aerial photo:
  * left: the DEM's 2 m cells, see-through, in dem_figure.py's single-hue
    elevation ramp (light = high, dark = low; its colour scale rule), with
    contours every 0.5 m traced the way dem_figure.py traces them (its
    smoothing for contours, pieces shorter than 12 m left out);
  * right: the waterlines of the DEM's window (the rows of the ground file
    for the same days, camera and wave limit, without the camera-days the
    DEM's day test left out), coloured by camera, as the cameras saw them;
  * the cameras (their live EO files, named explicitly: the cron passes its
    CAL_EO_C1 / CAL_EO_C2) with a short line where each looks; a scale bar,
    a north arrow, the colour bar, and a caption with the photo's source and
    year ("the beach has changed since") and the DEM's dates.
Each panel's title fits its own panel, measured as drawn: on a long, narrow
beach (tall, thin panels) it goes onto two lines, and only if that is still
too wide it is set smaller (not below 8 pt).
The photo is the one fetch_aerial.py chose (MassGIS before NAIP, newest
first) in the DEM's frame; one in another frame, or none, is no photo.

NO PHOTO: the page is not drawn (exit status 5, a NOTE naming the one-time
command, python3 fetch_aerial.py); the KMZ is still written. The cron logs a
WARNING and removes an old page, so the email says the file is missing
instead of sending an older one.

THE KMZ (Google Earth: double-click it, or File > Open; on the web, Projects >
New project > Import KML file): the DEM as a see-through PNG ground overlay
placed with gx:LatLonQuad (its four UTM corners in latitude/longitude, so the
small turn between the UTM grid and the meridians is kept), the 0.5 m contours
and the waterlines (a folder, off at first: tick it) as lines clamped to the
ground, the cameras, a colour-bar legend on the screen, and the dates in the
description. Latitude/longitude come from geo_utm.py (pyproj when installed,
else the transverse Mercator series), in the grid's datum used as WGS 84:
about 1-1.5 m apart on Cape Cod, less than the placement error of Google's
imagery.

Exit status: 0 page and KMZ written; 5 no usable aerial photo (KMZ written,
no page); 1 failure (no grids, unreadable files: nothing written; or the page
or the KMZ failed: a WARNING, the other one still written).

Usage:
    python3 dem_aerial.py <stem> [--contours CSV] [--basemap DIR | --photo FILE]
        [--eo EO.yaml ...] [--out-dir DIR] [--no-page] [--no-kmz] [--max-lines 600]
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
from pathlib import Path

import numpy as np

import dem_figure
import fetch_aerial
import geo_utm
import station_env

HERE = Path(__file__).resolve().parent
PAGE_W_PX = 1600
DPI = 150
DEM_ALPHA = 0.72                     # the DEM cells over the photo
CAMERA_COLOURS = {"c1": "#2a78d6", "c2": "#eb6834"}     # dem_figure's first two profile colours
OTHER_CAMERA = "#1baf7a"
NO_PHOTO_FACE = "#e9e8e3"
EXIT_NO_PHOTO = 5
MAP_MARGIN_M = 15.0
MAX_CAMERA_FROM_DEM_M = 600.0        # cameras farther than this from the DEM are not drawn on the page
LINE_BREAK_M = 8.0                   # a waterline is broken where two of its points are farther apart
KML_DEM_ALPHA = 215
KMZ_UPSAMPLE = 4
# The two panel titles: 11 pt bold on one line when they fit; a panel narrower than its title (a long, narrow
# north-south beach such as CACO-05 makes tall, thin panels) gets it on two lines, and only when that is still too
# wide a smaller size, never below PANEL_TITLE_MIN_PT. Each title fits its own panel's width, the left one too:
# letting it run on over the gap between the panels left it ending a few pixels before the right title, and the two
# headings read as one run-on line.
PANEL_TITLES = ("Elevation (m NAVD88), contours every 0.5 m", "Waterlines of the same days, by camera")
PANEL_TITLE_PT = 11.0
PANEL_TITLE_MIN_PT = 8.0


# ---------------------------------------------------------------------
# The photo
# ---------------------------------------------------------------------

def _world_file(img_path):
    for ext in (".jgw", ".pgw", ".tfw", ".wld"):
        for p in (img_path.with_suffix(ext), Path(str(img_path) + "w")):
            if p.exists():
                return p
    return None


def _geokeys(tags):
    """{GeoKey id: value} of a GeoTIFF's GeoKeyDirectory (the keys stored in the directory itself)."""
    k = list(tags.get(34735) or [])
    out = {}
    for i in range(4, len(k) - 3, 4):
        if k[i + 1] == 0:                                  # the value is in the directory (SHORT)
            out[k[i]] = int(k[i + 3])
        else:
            out[k[i]] = None                               # stored elsewhere: present, value not read here
    return out


def _aux_epsg(img_path):
    """The EPSG code a GDAL .aux.xml beside the image gives (<SRS>EPSG:n</SRS>, or the WKT's last
    AUTHORITY["EPSG","n"], which is the frame's own), else None."""
    p = Path(str(img_path) + ".aux.xml")
    if not p.exists():
        return None
    m = re.search(r"<SRS[^>]*>(.*?)</SRS>", p.read_text(errors="replace"), re.S)
    if not m:
        return None
    t = html.unescape(m.group(1))
    m1 = re.fullmatch(r"\s*EPSG:(\d+)\s*", t)
    if m1:
        return int(m1.group(1))
    if re.match(r"\s*GEOGCS|\s*GEOGCRS", t):
        return "geographic"
    a = re.findall(r'AUTHORITY\["EPSG",\s*"?(\d+)"?\]|ID\["EPSG",\s*(\d+)\]', t)
    return int(a[-1][0] or a[-1][1]) if a else None


def load_photo(path, epsg_given=None):
    """The photo and where it lies: {'rgb': (H, W, 3) uint8, 'x0', 'ytop' (outer upper-left corner, m),
    'px' (m), 'epsg' (an EPSG code, 'geographic' (latitude/longitude, unusable), or None when the file does not
    say), 'rec' (its fetch_aerial .json, or {})}. Reads fetch_aerial's .json (pointing at a JPEG/PNG and its
    world file), a GeoTIFF (ModelPixelScale and ModelTiepoint, north up; its ProjectedCSTypeGeoKey, and
    PixelIsPoint shifts the tie half a pixel), or an image with a world file (its frame from a GDAL .aux.xml
    beside it). `epsg_given` (--photo-epsg) is the frame of a photo that does not say. ValueError when it
    cannot be placed."""
    from PIL import Image
    path = Path(path)
    rec = {}
    if path.suffix.lower() == ".json":
        rec = json.loads(path.read_text())
        path = path.parent / rec["image"]
    im = Image.open(path)
    epsg = rec.get("epsg")
    tags = getattr(im, "tag_v2", None)
    if tags is not None and 33550 in tags and 33922 in tags:
        sx, sy = tags[33550][:2]
        tie = tags[33922]
        if abs(sx - sy) > 1e-6 * sx or tie[0] or tie[1]:
            raise ValueError(f"{path.name}: not square pixels tied at the corner")
        x0, ytop, px = float(tie[3]), float(tie[4]), float(sx)
        gk = _geokeys(tags)
        if gk.get(1025) == 2:                              # PixelIsPoint: the tie is the pixel's centre
            x0, ytop = x0 - px / 2, ytop + px / 2
        if epsg is None:
            if gk.get(3072) not in (None, 32767):         # ProjectedCSTypeGeoKey (32767 = user-defined)
                epsg = gk[3072]
            elif gk.get(1024) == 2 or (2048 in gk and 3072 not in gk):   # ModelTypeGeographic
                epsg = "geographic"
    else:
        wf = _world_file(path)
        if wf is None:
            raise ValueError(f"{path.name}: no world file and no GeoTIFF tags: cannot place it")
        v = [float(x) for x in wf.read_text().split()[:6]]
        if abs(v[1]) > 1e-9 or abs(v[2]) > 1e-9 or abs(v[0] + v[3]) > 1e-6 * abs(v[0]):
            raise ValueError(f"{wf.name}: a rotated or non-square world file")
        px = v[0]
        x0, ytop = v[4] - px / 2, v[5] + px / 2
        if epsg is None:
            epsg = _aux_epsg(path)
    if epsg is None and epsg_given:
        epsg = int(epsg_given)
    rgb = np.asarray(im.convert("RGB"))
    return {"rgb": rgb, "x0": x0, "ytop": ytop, "px": px, "epsg": epsg, "rec": rec, "path": path}


def photo_extent(ph):
    """(x0, x1, y0, y1) of a photo."""
    H, W = ph["rgb"].shape[:2]
    return ph["x0"], ph["x0"] + W * ph["px"], ph["ytop"] - H * ph["px"], ph["ytop"]


def find_photo(basemap, epsg, photo=None, photo_epsg=None, over=None):
    """(photo or None, why not). `photo`: a file to use; else the preferred one in `basemap`
    (fetch_aerial.photo_records' order) that is in the DEM's frame. A photo must say its frame (its .json,
    GeoTIFF keys or .aux.xml; else `photo_epsg`) and, when `over` (x0, x1, y0, y1) is given, overlap it."""
    cand = [Path(photo)] if photo else [p for p, _ in fetch_aerial.photo_records(basemap)]
    if not cand:
        return None, f"no aerial photo in {basemap} (run once: python3 fetch_aerial.py)"
    why = []
    for p in cand:
        try:
            ph = load_photo(p, photo_epsg)
        except (OSError, ValueError, KeyError) as exc:
            why.append(f"{p.name}: {exc}")
            continue
        if ph["epsg"] is None:
            why.append(f"{p.name} does not say its frame (no GeoTIFF projection key, .json or .aux.xml): give "
                       f"--photo-epsg {epsg} if it is in the DEM's")
            continue
        if ph["epsg"] == "geographic":
            why.append(f"{p.name} is in latitude/longitude, the DEM in EPSG:{epsg}")
            continue
        if int(ph["epsg"]) != int(epsg):
            why.append(f"{p.name} is in EPSG:{ph['epsg']}, the DEM in EPSG:{epsg}")
            continue
        if over is not None:
            e = photo_extent(ph)
            if e[0] >= over[1] or e[1] <= over[0] or e[2] >= over[3] or e[3] <= over[2]:
                why.append(f"{p.name} does not overlap the DEM (photo {e[0]:.0f}-{e[1]:.0f} E, {e[2]:.0f}-"
                           f"{e[3]:.0f} N)")
                continue
        return ph, ""
    if not photo:
        why.append("python3 fetch_aerial.py --refresh fetches a photo again")
    return None, "; ".join(why)


def photo_crop(ph, ext, max_px):
    """The photo cut to extent `ext` (x0, x1, y0, y1) and shrunk to at most `max_px` pixels across:
    (rgb, its extent (x0, x1, y0, y1)), or (None, None) when it does not reach the extent."""
    from PIL import Image
    H, W = ph["rgb"].shape[:2]
    px = ph["px"]
    c0 = max(0, int(math.floor((ext[0] - ph["x0"]) / px)))
    c1 = min(W, int(math.ceil((ext[1] - ph["x0"]) / px)))
    r0 = max(0, int(math.floor((ph["ytop"] - ext[3]) / px)))
    r1 = min(H, int(math.ceil((ph["ytop"] - ext[2]) / px)))
    if c1 <= c0 or r1 <= r0:
        return None, None
    sub = ph["rgb"][r0:r1, c0:c1]
    e = (ph["x0"] + c0 * px, ph["x0"] + c1 * px, ph["ytop"] - r1 * px, ph["ytop"] - r0 * px)
    if sub.shape[1] > max_px:
        f = max_px / sub.shape[1]
        sub = np.asarray(Image.fromarray(sub).resize((max(1, int(round(sub.shape[1] * f))),
                                                       max(1, int(round(sub.shape[0] * f)))), Image.LANCZOS))
    return sub, e


# ---------------------------------------------------------------------
# The waterlines and the cameras
# ---------------------------------------------------------------------

def load_waterlines(csv_path, info, max_lines=600):
    """The waterlines of the DEM's window, as the DEM read them: the same days (window_start/end, else
    first/last_date: UTC days), camera and wave limit (max_hs, when the file carries offshore_hs_m), without
    the camera-days its day test left out. -> (lines, note) with lines [{'cam', 'frame', 'z', 'segs': [(k, 2)
    arrays of E, N]}], at most `max_lines`, evenly in time."""
    import csv as _csv
    import dem_from_contours as dfc
    p = Path(csv_path) if csv_path else None
    if p is None or not p.exists():
        return [], "no waterline file"
    with open(p, newline="") as f:
        head = next(_csv.reader(f), [])
    if "easting_utm19" not in head:
        return [], f"{p.name} has no ground coordinates"
    start = info.get("window_start") or info.get("first_date")
    end = info.get("window_end") or info.get("last_date")
    filters = info.get("filters") or {}
    max_hs = filters.get("max_hs") if "offshore_hs_m" in head else None
    camera = info.get("camera") if info.get("camera") not in (None, "both") else None
    stats = {}
    with contextlib.redirect_stdout(io.StringIO()):
        E, N, Z, cams, dates, frames, _ = dfc.load_points(str(p), camera, start, end, max_hs, None, stats)
    if len(E) == 0:
        return [], "no waterline points in the window"
    ucol = stats.get("pixel_column", np.full(len(E), np.nan))
    rejected = set(filters.get("camera_days_rejected") or [])
    order = np.argsort(frames, kind="stable")
    E, N, Z, cams, frames, ucol = E[order], N[order], Z[order], cams[order], frames[order], ucol[order]
    cut = np.flatnonzero(frames[1:] != frames[:-1]) + 1
    lines = []
    for a, b in zip(np.r_[0, cut], np.r_[cut, len(E)]):
        fr, cam = str(frames[a]), str(cams[a])
        epoch = int(fr[:10]) if fr[:10].isdigit() else None
        if rejected and epoch is not None and f"{cam} {dfc.local_day(epoch)}" in rejected:
            continue
        e, n, u = E[a:b], N[a:b], ucol[a:b]
        if np.isfinite(u).all():
            k = np.argsort(u, kind="stable")
        else:                                            # no pixel columns: along the line's own axis
            xy = np.column_stack([e - e.mean(), n - n.mean()])
            ax = np.linalg.svd(xy, full_matrices=False)[2][0] if len(e) > 1 else np.array([1.0, 0.0])
            k = np.argsort(xy @ ax, kind="stable")
        xy = np.column_stack([e[k], n[k]])
        gaps = np.flatnonzero(np.hypot(*np.diff(xy, axis=0).T) > LINE_BREAK_M) + 1
        segs = [s for s in np.split(xy, gaps) if len(s) >= 2]
        if segs:
            lines.append({"cam": cam, "frame": fr, "epoch": epoch, "z": float(np.median(Z[a:b])), "segs": segs})
    note = ""
    if len(lines) > max_lines:
        lines.sort(key=lambda d: (d["epoch"] or 0, d["frame"]))
        keep = np.unique(np.round(np.linspace(0, len(lines) - 1, max_lines)).astype(int))
        note = f"{len(keep)} of {len(lines)} lines drawn, evenly in time"
        lines = [lines[i] for i in keep]
    return lines, note


def camera_name(path, i):
    m = re.search(r"_(c\d+)_", Path(path).name)
    return m.group(1) if m else f"c{i + 1}"


def load_cameras(eo_files):
    """[{'cam', 'x', 'y', 'azimuth' (deg or None), 'file'}] from the EO files given (named explicitly)."""
    out = []
    for i, p in enumerate(eo_files or []):
        v = fetch_aerial.read_eo(p)
        if v:
            out.append({"cam": camera_name(p, i), "x": v["x"], "y": v["y"], "azimuth": v.get("azimuth"),
                        "file": Path(p).name})
    return out


# ---------------------------------------------------------------------
# The DEM
# ---------------------------------------------------------------------

def dem_scale(dem):
    """dem_figure's colour scale: the 1-99 percentiles of the cells, out to whole half metres (at least 0.5 m),
    its single-hue ramp (light = high). -> (vmin, vmax, cmap, norm)."""
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    ok = np.isfinite(dem)
    zmin, zmax = np.percentile(dem[ok], [1, 99]) if ok.any() else (0.0, 1.0)
    vmin, vmax = np.floor(zmin * 2) / 2, np.ceil(zmax * 2) / 2
    if vmax - vmin < 0.5:
        vmax = vmin + 0.5
    cmap = LinearSegmentedColormap.from_list("sand_low_dark", dem_figure.SAND[::-1])
    return vmin, vmax, cmap, Normalize(vmin, vmax)


def load_dem(stem):
    """The DEM's grids and the cell centres/edges. Row 0 = south (dem_figure.load_grids)."""
    info = dem_figure.load_info(stem)
    g = dem_figure.load_grids(stem, interpolated=info.get("interpolated"))
    dem = g["dem"]
    nr, nc = dem.shape
    cell, e0, n0 = g["cell"], g["e0"], g["n0"]
    Ec, Nc = np.meshgrid(e0 + (np.arange(nc) + 0.5) * cell, n0 + (np.arange(nr) + 0.5) * cell)
    return dict(g, info=info, Ec=Ec, Nc=Nc, nr=nr, nc=nc)


def contour_lines(d, levels):
    """[(level, [(k, 2) E, N arrays])], dem_figure's way: smoothed for tracing, pieces under 12 m left out."""
    zs = dem_figure.smooth_for_contours(d["dem"])
    if np.isfinite(zs).sum() <= 20 or not len(levels):
        return []
    out = []
    for L, segs in dem_figure.contour_segments(d["Ec"], d["Nc"], zs, levels):
        segs = [s for s in segs if np.hypot(*np.diff(s, axis=0).T).sum() >= dem_figure.CONTOUR_MIN_M]
        if segs:
            out.append((L, segs))
    return out


def data_extent(d):
    """(x0, x1, y0, y1) of the cells with a value or a frame count, or None."""
    ok = np.isfinite(d["dem"]) | (d["count"] > 0)
    if not ok.any():
        return None
    c = d["cell"]
    return (d["Ec"][ok].min() - c / 2, d["Ec"][ok].max() + c / 2, d["Nc"][ok].min() - c / 2, d["Nc"][ok].max() + c / 2)


def map_extent(d, lines, cams):
    """The maps' extent (x0, x1, y0, y1): the DEM's cells, the waterlines (2-98 %), the cameras near them,
    a margin; at most 3 times taller than wide or wider than tall."""
    xs, ys = [], []
    de = data_extent(d)
    if de:
        xs += [de[0], de[1]]
        ys += [de[2], de[3]]
    if lines:
        pts = np.vstack([s for ln in lines for s in ln["segs"]])
        lo, hi = np.percentile(pts, [2, 98], axis=0)
        xs += [lo[0], hi[0]]
        ys += [lo[1], hi[1]]
    if not xs:
        if not cams:
            return None
        xs = [c["x"] for c in cams]
        ys = [c["y"] for c in cams]
    cx, cy = np.mean(xs), np.mean(ys)
    near = [c for c in cams if math.hypot(c["x"] - cx, c["y"] - cy) < MAX_CAMERA_FROM_DEM_M]
    xs += [c["x"] for c in near]
    ys += [c["y"] for c in near]
    x0, x1 = min(xs) - MAP_MARGIN_M, max(xs) + MAP_MARGIN_M
    y0, y1 = min(ys) - MAP_MARGIN_M, max(ys) + MAP_MARGIN_M
    w, h = max(x1 - x0, 60.0), max(y1 - y0, 60.0)
    if h > 3 * w:
        w = h / 3
    elif w > 3 * h:
        h = w / 3
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return (cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2)


def nice_length(target):
    for v in (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if v >= target:
            return v
    return 1000


def _fmt_int(v, _pos=None):
    return f"{v:.0f}"


def text_measure(plt, weight="bold"):
    """(scratch figure, measure): measure(text, pt) -> (width, height) in inches of `text` as the page draws it,
    taken from a matplotlib renderer at the page's dpi (call it inside the page's rc_context, so the fonts are the
    page's), not guessed from the number of characters. Close the figure when done."""
    fig = plt.figure(dpi=DPI)
    renderer = fig.canvas.get_renderer()
    probe = fig.text(0, 0, "", fontweight=weight)

    def measure(text, pt):
        probe.set_text(text)
        probe.set_fontsize(pt)
        bb = probe.get_window_extent(renderer)
        return bb.width / DPI, bb.height / DPI
    return fig, measure


def fit_panel_title(text, width_in, measure, size=PANEL_TITLE_PT, min_size=PANEL_TITLE_MIN_PT):
    """A panel title as it fits `width_in` inches. -> (text, pt, height in inches).
    One line at `size` when it fits (the page as it always was). Else two lines broken between two words: after a
    comma when both lines fit that way (the clause reads whole), else wherever the longer line is shortest. Else
    those two lines (the shortest longer line) at a smaller size, in half points, down to `min_size` and no further:
    a title that would need less is left at `min_size`, still readable, rather than shrunk to nothing."""
    w, h = measure(text, size)
    if w <= width_in:
        return text, size, h
    words = text.split()
    cands = []
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        wide = max(measure(a, size)[0], measure(b, size)[0])
        too_wide = wide > width_in
        cands.append((too_wide, too_wide or not a.endswith(","), wide, a + "\n" + b))
    two = min(cands)[3] if cands else text
    pt = size
    while True:
        w, h = measure(two, pt)
        if w <= width_in or pt <= min_size:
            return two, pt, h
        pt = max(min_size, pt - 0.5)


# ---------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------

def page_text(d, photo, lines, line_note, cams, station, epsg, extent, gamma, photo_covers):
    info = d["info"]
    if info.get("first_date") and info.get("last_date"):
        dates = dem_figure.date_range_text(info["first_date"], info["last_date"])
        span = info.get("last_days") or info.get("days")
        dates += f" ({span} days)" if span else ""
    else:
        dates = "dates unknown (no _info.json)"
    filled = int(np.isfinite(d["dem"]).sum())
    what = f"the {info['last_days']}-day DEM" if info.get("last_days") else "the DEM"
    title = f"{station}: {what} over an aerial photo"
    per_cam = {}
    for ln in lines:
        per_cam[ln["cam"]] = per_cam.get(ln["cam"], 0) + 1
    sub = (f"{dates}  ·  {filled:,} cells of {d['cell']:g} m with a value  ·  waterlines: "
           + (", ".join(f"{c} {n}" for c, n in sorted(per_cam.items())) if per_cam else "none") )
    rec = photo["rec"] if photo else {}
    if photo:
        name = rec.get("short") or rec.get("name") or Path(photo["path"]).name
        when = rec.get("flown") or rec.get("year")
        cap1 = (f"Aerial photo: {name}" + (f" (flown {when})" if when and str(when) not in name else "")
                + f", {photo['px']:.2f} m pixels; the beach has changed since it was taken: read the lines "
                  f"against the land, not against the photo's shoreline. The lines may sit a metre or so off "
                  f"the photo (its placement and the datum)."
                + (f" Photo credit: {rec['credit']}." if rec.get("credit") else ""))
        if not photo_covers:
            cap1 += " The photo does not cover the whole map (plain grey)."
    else:
        cap1 = "No aerial photo."
    left_out = (info.get("filters") or {}).get("camera_days_rejected") or []
    cap2 = ("Left: the DEM's cells, see-through over the photo (light = high, dark = low; empty where no "
            "value), contours every 0.5 m. Right: the waterlines of the same days that the DEM is built from, "
            "coloured by camera, as the cameras saw them"
            + (f" (without the {len(left_out)} camera-day(s) the DEM's day test left out)" if left_out else "")
            + (f"; {line_note}" if line_note else "") + ".")
    side = "right" if gamma >= 0 else "left"
    cap3 = (f"North up: grid north of {station_env.frame_label(epsg)}; true north is {abs(gamma):.1f}° to the "
            f"{side}. Both maps at the same scale."
            + (f" Cameras (triangle) from {', '.join(c['file'] for c in cams)}; the short line is where each "
               f"looks." if cams else ""))
    return title, sub, [cap1, cap2, cap3]


def draw_page(d, photo, lines, line_note, cams, output, station, epsg):
    """Draws the page. -> {'panels': [{'bbox_px': (x0, y0, x1, y1) from the top-left, 'xlim', 'ylim'}],
    'size_px', 'titles': [{'text', 'fontsize', 'bbox_px'}] (the two panel titles, as drawn), 'subtitle_px'}
    (for the tests: where a UTM point lands on the PNG, and that the panel titles fit)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import patheffects
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    ext = map_extent(d, lines, cams)
    if ext is None:
        raise ValueError("nothing to map: no DEM cells, waterlines or cameras")
    cx, cy = (ext[0] + ext[1]) / 2, (ext[2] + ext[3]) / 2
    gamma = geo_utm.grid_convergence_deg(cx, cy, epsg)
    W = PAGE_W_PX / DPI
    left, gap, right_pad, cb_w, cb_lab = 0.78, 0.32, 0.2, 0.16, 0.95
    pw = (W - left - gap - right_pad - cb_w - cb_lab) / 2
    ratio = (ext[3] - ext[2]) / (ext[1] - ext[0])
    ph = pw * ratio
    if ph > 8.6:
        ph = 8.6
        pw = ph / ratio
    vis = [c for c in cams if ext[0] <= c["x"] <= ext[1] and ext[2] <= c["y"] <= ext[3]]
    crop, covers = (None, None), True
    if photo:
        crop = photo_crop(photo, ext, int(pw * DPI * 2))
        pe = crop[1]
        covers = pe is not None and pe[0] <= ext[0] + photo["px"] and pe[1] >= ext[1] - photo["px"] \
            and pe[2] <= ext[2] + photo["px"] and pe[3] >= ext[3] - photo["px"]
    title, sub, caps = page_text(d, photo, lines, line_note, vis, station, epsg, ext, gamma, covers)
    wrap = int((W - 0.4) * 72 / (9.5 * 0.5))
    cap_lines = [l for c in caps for l in textwrap.wrap(c, wrap)]
    # The panel titles, measured as drawn: each must fit its own panel (the left one not counting the gap, so it
    # never ends just short of the right title). On a long, narrow beach the panels are narrower than the titles,
    # and the left title ran into the right one; fit_panel_title wraps them (or, failing that, sets them smaller).
    # The band above the panels grows by what a second line adds, so a title stays as far above its panel as before
    # and clear of the subtitle; titles that fit on one line leave the page exactly as it was.
    with plt.rc_context(dem_figure.PAGE_RC):
        mfig, measure = text_measure(plt)
        try:
            one_line = max(measure(t, PANEL_TITLE_PT)[1] for t in PANEL_TITLES)
            ptitles = [fit_panel_title(t, pw, measure) for t in PANEL_TITLES]
        finally:
            plt.close(mfig)
    top = 0.95                                     # title block
    head = 0.34 + max(0.0, max(t[2] for t in ptitles) - one_line)   # panel titles (0.34 with one line)
    bottom = 0.42 + 0.19 * len(cap_lines) + 0.15
    H = top + head + ph + bottom

    def box(x, t, w, h):
        return [x / W, 1 - (t + h) / H, w / W, h / H]

    vmin, vmax, cmap, norm = dem_scale(d["dem"])
    levels = np.arange(np.ceil(vmin * 2) / 2, vmax + 1e-9, 0.5)
    conts = contour_lines(d, levels)
    with plt.rc_context(dem_figure.PAGE_RC):
        fig = plt.figure(figsize=(W, H), dpi=DPI, facecolor="white")
        fig.text(0.2 / W, 1 - 0.38 / H, title, fontsize=14, fontweight="bold", color=dem_figure.INK)
        sub_t = fig.text(0.2 / W, 1 - 0.68 / H, sub, fontsize=10.5, color=dem_figure.INK2)
        halo = [patheffects.withStroke(linewidth=2.6, foreground="white")]
        panels = []
        axes = []
        for k in range(2):
            x = left + k * (pw + gap)
            ax = fig.add_axes(box(x, top + head, pw, ph))
            ax.set_xlim(ext[0], ext[1])
            ax.set_ylim(ext[2], ext[3])
            ax.set_facecolor(NO_PHOTO_FACE)
            if crop[0] is not None:
                ax.imshow(crop[0], extent=crop[1], origin="upper", interpolation="bilinear", zorder=1)
            ax.set_xlim(ext[0], ext[1])
            ax.set_ylim(ext[2], ext[3])
            ax.xaxis.set_major_locator(MaxNLocator(4))
            ax.yaxis.set_major_locator(MaxNLocator(5))
            ax.xaxis.set_major_formatter(FuncFormatter(_fmt_int))
            ax.yaxis.set_major_formatter(FuncFormatter(_fmt_int))
            ax.tick_params(labelsize=8, length=3)
            if k == 1:
                ax.tick_params(labelleft=False)
            axes.append(ax)
            panels.append({"x_in": x, "top_in": top + head})
        ax_a, ax_b = axes
        title_ts = [
            fig.text(left / W, 1 - (top + head - 0.1) / H, ptitles[0][0],
                     fontsize=ptitles[0][1], fontweight="bold", color=dem_figure.INK, va="bottom"),
            fig.text((left + pw + gap) / W, 1 - (top + head - 0.1) / H, ptitles[1][0],
                     fontsize=ptitles[1][1], fontweight="bold", color=dem_figure.INK, va="bottom")]
        ax_a.set_ylabel(f"northing (m, {station_env.frame_label(epsg, short=True)})", fontsize=9)
        for ax in axes:
            ax.set_xlabel("easting (m)", fontsize=9)

        # DEM cells, see-through
        dem = d["dem"]
        filled = np.isfinite(dem)
        if filled.any():
            rgba = cmap(norm(np.where(filled, dem, vmin)))
            rgba[..., 3] = np.where(filled, DEM_ALPHA, 0.0)
            c = d["cell"]
            ax_a.imshow(rgba, extent=(d["e0"], d["e0"] + d["nc"] * c, d["n0"], d["n0"] + d["nr"] * c),
                        origin="lower", interpolation="nearest", zorder=2)
            ax_a.set_xlim(ext[0], ext[1])
            ax_a.set_ylim(ext[2], ext[3])
        if filled.sum() < dem_figure.MIN_CORE_CELLS:
            ax_a.text(0.5, 0.5, f"Too few DEM cells to map ({int(filled.sum())})", transform=ax_a.transAxes,
                      ha="center", va="center", fontsize=11, color=dem_figure.INK, path_effects=halo, zorder=8)
        # contours; labels on the longest pieces, staggered so that no two touch (at most two a level)
        placed = []
        to_px = ax_a.transData.transform
        for li, (L, segs) in enumerate(conts):
            for s in segs:
                ax_a.plot(s[:, 0], s[:, 1], color=dem_figure.INK, lw=1.0, zorder=4, solid_capstyle="round",
                          path_effects=[patheffects.withStroke(linewidth=2.4, foreground="white", alpha=0.8)])
            longest = sorted(segs, key=lambda s: -np.hypot(*np.diff(s, axis=0).T).sum())[:2]
            for i, s in enumerate(longest):
                if i and np.hypot(*np.diff(s, axis=0).T).sum() < 40:
                    break
                dist = np.r_[0.0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))]
                fracs = [0.5, 0.3, 0.7, 0.4, 0.6, 0.2, 0.8] if i == 0 else [0.25, 0.75, 0.15, 0.85]
                fracs = fracs[li % 3:] + fracs[:li % 3]
                for fr in fracs:
                    k = int(np.argmin(np.abs(dist - fr * dist[-1])))
                    p = to_px(s[k])
                    if all(abs(p[0] - q[0]) > 60 or abs(p[1] - q[1]) > 28 for q in placed):
                        placed.append(p)
                        ax_a.text(s[k][0], s[k][1], dem_figure.minus(L), fontsize=8.5, fontweight="bold",
                                  ha="center", va="center", color=dem_figure.INK, zorder=5,
                                  bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
                        break

        # waterlines, by camera
        cams_seen = []
        for cam in sorted({ln["cam"] for ln in lines}):
            segs = [s for ln in lines if ln["cam"] == cam for s in ln["segs"]]
            col = CAMERA_COLOURS.get(cam, OTHER_CAMERA)
            ax_b.add_collection(LineCollection(segs, colors=col, linewidths=0.8, alpha=0.6, zorder=3))
            cams_seen.append((cam, col, sum(ln["cam"] == cam for ln in lines)))
        if cams_seen:
            hs = [Line2D([], [], color=col, lw=2.2, label=f"{cam} ({n} lines)") for cam, col, n in cams_seen]
            lg = ax_b.legend(handles=hs, loc="upper right", fontsize=8.5, framealpha=0.9, borderpad=0.4)
            lg.set_zorder(9)
        else:
            ax_b.text(0.5, 0.5, "No waterlines found for these days", transform=ax_b.transAxes, ha="center",
                      va="center", fontsize=11, color=dem_figure.INK, path_effects=halo, zorder=8)

        # cameras
        span = ext[1] - ext[0]
        for ax in axes:
            for c in vis:
                col = CAMERA_COLOURS.get(c["cam"], OTHER_CAMERA)
                if c.get("azimuth") is not None:
                    a = math.radians(c["azimuth"])
                    L = 0.12 * span
                    tx, ty = c["x"] + L * math.sin(a), c["y"] + L * math.cos(a)
                    ax.plot([c["x"], tx], [c["y"], ty], color=col, lw=1.8, zorder=6, path_effects=halo)
                    ax.text(tx, ty, c["cam"], fontsize=8.5, fontweight="bold", color=col, ha="center",
                            va="center", zorder=7, path_effects=halo)
            if vis:
                ax.plot([np.mean([c["x"] for c in vis])], [np.mean([c["y"] for c in vis])], marker="^", ms=9,
                        color=dem_figure.INK, mec="white", mew=1.2, zorder=7, ls="none")

        # scale bar (bottom left of the left map) and north arrow (top left)
        L = nice_length(span / 5)
        bx, by = ext[0] + 0.05 * span, ext[2] + 0.04 * (ext[3] - ext[2])
        ax_a.plot([bx, bx + L], [by, by], color=dem_figure.INK, lw=3.5, solid_capstyle="butt", zorder=8,
                  path_effects=[patheffects.withStroke(linewidth=6, foreground="white")])
        ax_a.text(bx + L / 2, by + 0.012 * (ext[3] - ext[2]), f"{L:g} m", ha="center", va="bottom", fontsize=9,
                  fontweight="bold", color=dem_figure.INK, zorder=8, path_effects=halo)
        ax_a.annotate("", xy=(0.08, 0.97), xytext=(0.08, 0.89), xycoords="axes fraction",
                      arrowprops=dict(arrowstyle="-|>", color=dem_figure.INK, lw=1.6, mutation_scale=14),
                      zorder=8)
        ax_a.text(0.08, 0.86, "N", transform=ax_a.transAxes, ha="center", va="top", fontsize=11,
                  fontweight="bold", color=dem_figure.INK, path_effects=halo, zorder=8)

        # colour bar
        from matplotlib.cm import ScalarMappable
        cax = fig.add_axes(box(left + 2 * pw + gap + 0.12, top + head, cb_w, ph * 0.6))
        sm = ScalarMappable(norm=norm, cmap=cmap)
        sm.set_array([])
        cb = fig.colorbar(sm, cax=cax, ticks=levels)
        cb.ax.set_yticklabels([dem_figure.minus(t) for t in levels])
        cb.outline.set_visible(False)
        cb.ax.tick_params(labelsize=9, length=2)
        cb.set_label("elevation (m NAVD88)\nlight = high", fontsize=9, color=dem_figure.INK2)

        for i, t in enumerate(cap_lines):
            fig.text(0.2 / W, 1 - (top + head + ph + 0.5 + 0.19 * i) / H, t, fontsize=9.5,
                     color=dem_figure.INK2, va="top")
        fig.canvas.draw()
        out_px = []
        # Boxes in the PNG's pixels, counted from its top. matplotlib draws on a whole number of pixels: the figure's
        # height is cut down to one (3.3, the station's, even makes 1741.000 px into 1740), and the PNG's rows count
        # from the top of that canvas. Measured from the figure's fractional height instead, the boxes were off by
        # the cut, up to a pixel (a wrapped panel title adds 24.7 px to the page, and on 3.3 the photo test's square
        # then lay 1.2 px from where the axes put it, though the photo was where it should be).
        Hpx = np.asarray(fig.canvas.buffer_rgba()).shape[0]
        for ax in axes:
            bb = ax.get_window_extent()
            out_px.append({"bbox_px": (bb.x0, Hpx - bb.y1, bb.x1, Hpx - bb.y0), "xlim": ax.get_xlim(),
                           "ylim": ax.get_ylim()})
        renderer = fig.canvas.get_renderer()
        titles_px = []
        for t in title_ts:
            bb = t.get_window_extent(renderer)
            titles_px.append({"text": t.get_text(), "fontsize": t.get_fontsize(),
                              "bbox_px": (bb.x0, Hpx - bb.y1, bb.x1, Hpx - bb.y0)})
        bb = sub_t.get_window_extent(renderer)
        sub_px = (bb.x0, Hpx - bb.y1, bb.x1, Hpx - bb.y0)
        tmp = Path(str(output) + ".part")
        fig.savefig(str(tmp), dpi=DPI, format="png", facecolor="white")
        plt.close(fig)
    os.replace(str(tmp), str(output))
    return {"panels": out_px, "size_px": (int(round(W * DPI)), int(round(H * DPI))), "extent": ext,
            "titles": titles_px, "subtitle_px": sub_px}


# ---------------------------------------------------------------------
# The KMZ
# ---------------------------------------------------------------------

def kml_colour(rgb, alpha=1.0):
    """matplotlib colour -> KML aabbggrr."""
    from matplotlib.colors import to_rgba
    r, g, b, _ = to_rgba(rgb)
    return "%02x%02x%02x%02x" % (int(round(alpha * 255)), int(round(b * 255)), int(round(g * 255)),
                                  int(round(r * 255)))


def _coords(E, N, epsg, z=None):
    lon, lat = geo_utm.utm_to_lonlat(np.asarray(E, float), np.asarray(N, float), epsg)
    lon, lat = np.atleast_1d(lon), np.atleast_1d(lat)
    return " ".join(f"{a:.7f},{b:.7f}" + ("" if z is None else f",{z:g}") for a, b in zip(lon, lat))


def _thin(s, step=1.0):
    """A polyline with points at least `step` m apart (its ends kept)."""
    keep, last = [0], s[0]
    for i in range(1, len(s) - 1):
        if math.hypot(*(s[i] - last)) >= step:
            keep.append(i)
            last = s[i]
    keep.append(len(s) - 1)
    return s[keep]


def _style_id(level):
    """A KML style id for a contour level (an XML name: no '+' or leading digit): c_p05 for +0.5 m, c_m10 for -1.0."""
    k = int(round(level * 10))
    return f"c_{'m' if k < 0 else 'p'}{abs(k):02d}"


def legend_png(vmin, vmax, cmap, norm, levels, dates):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.cm import ScalarMappable
    fig = plt.figure(figsize=(1.6, 3.4), dpi=100)
    fig.patch.set_alpha(0.85)
    cax = fig.add_axes([0.12, 0.16, 0.18, 0.7])
    sm = ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])
    cb = fig.colorbar(sm, cax=cax, ticks=levels)
    cb.ax.set_yticklabels([dem_figure.minus(t) for t in levels])
    cb.ax.tick_params(labelsize=9)
    fig.text(0.06, 0.95, "m NAVD88", fontsize=10, fontweight="bold", va="top")
    fig.text(0.06, 0.07, "\n".join(textwrap.wrap(dates, 22)), fontsize=7.5, va="center")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, facecolor=fig.get_facecolor())
    plt.close(fig)
    return buf.getvalue()


def write_kmz(d, lines, cams, output, station, epsg, photo=None):
    """<stem>_dem.kmz. -> {'quad': [(lon, lat) LL, LR, UR, UL], 'corners_utm': [...], 'bytes'}."""
    from PIL import Image
    info = d["info"]
    dem = d["dem"]
    ok = np.isfinite(dem)
    vmin, vmax, cmap, norm = dem_scale(dem)
    levels = np.arange(np.ceil(vmin * 2) / 2, vmax + 1e-9, 0.5)
    dates = (dem_figure.date_range_text(info["first_date"], info["last_date"])
             if info.get("first_date") and info.get("last_date") else "dates unknown")
    name = f"{station} DEM, {dates}"
    files = {}
    c = d["cell"]
    if ok.any():
        rows, cols = np.flatnonzero(ok.any(axis=1)), np.flatnonzero(ok.any(axis=0))
        r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    else:
        r0, r1, c0, c1 = 0, d["nr"], 0, d["nc"]
    sub = dem[r0:r1, c0:c1]
    rgba = (cmap(norm(np.where(np.isfinite(sub), sub, vmin))) * 255).astype(np.uint8)
    rgba[..., 3] = np.where(np.isfinite(sub), KML_DEM_ALPHA, 0)
    rgba = np.flipud(rgba)                               # row 0 = north for the image
    rgba = np.repeat(np.repeat(rgba, KMZ_UPSAMPLE, axis=0), KMZ_UPSAMPLE, axis=1)
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG", optimize=True)
    files["dem.png"] = buf.getvalue()
    files["legend.png"] = legend_png(vmin, vmax, cmap, norm, levels, dates)
    x0, x1 = d["e0"] + c0 * c, d["e0"] + c1 * c
    y0, y1 = d["n0"] + r0 * c, d["n0"] + r1 * c
    cornersE, cornersN = np.array([x0, x1, x1, x0]), np.array([y0, y0, y1, y1])   # LL, LR, UR, UL
    lon, lat = geo_utm.utm_to_lonlat(cornersE, cornersN, epsg)
    quad = " ".join(f"{a:.8f},{b:.8f}" for a, b in zip(lon, lat))

    esc = html.escape
    desc = (f"<b>{esc(name)}</b><br/>Intertidal DEM from the station's waterlines, {d['cell']:g} m cells, "
            f"{int(ok.sum()):,} with a value; elevation in m NAVD88, light = high, dark = low; see-through "
            f"where no value. Contours every 0.5 m. The waterlines folder (off at first) holds every line of "
            f"the window ({len(lines)}).<br/>Frame: {esc(station_env.frame_label(epsg))}; "
            f"{esc(geo_utm.DATUM_NOTE)}, less than the placement error of the imagery, so a shift of a "
            f"metre or two against the photo is expected. The photo under it is Google Earth's own, of its "
            f"own date: the beach has changed since.")
    if photo is not None and photo.get("rec"):
        desc += f"<br/>The daily email's page uses {esc(photo['rec'].get('short') or '')} instead."
    styles = []
    for L in levels:
        ink = dem_figure.INK if dem_figure._luminance(cmap(norm(L))) > 0.30 else "#ffffff"
        styles.append(f'<Style id="{_style_id(L)}"><LineStyle><color>{kml_colour(ink)}</color><width>1.6</width>'
                      f'</LineStyle></Style>')
    for cam in sorted({ln["cam"] for ln in lines} | {k["cam"] for k in cams}):
        col = CAMERA_COLOURS.get(cam, OTHER_CAMERA)
        styles.append(f'<Style id="w{cam}"><LineStyle><color>{kml_colour(col, 0.8)}</color><width>1.2</width>'
                      f'</LineStyle></Style>')
    cont_pm = []
    for L, segs in contour_lines(d, levels):
        geoms = "".join(f"<LineString><tessellate>1</tessellate><altitudeMode>clampToGround</altitudeMode>"
                        f"<coordinates>{_coords(*_thin(s).T, epsg)}</coordinates></LineString>" for s in segs)
        cont_pm.append(f"<Placemark><name>{esc(dem_figure.minus(L))} m NAVD88</name>"
                       f"<styleUrl>#{_style_id(L)}</styleUrl><MultiGeometry>{geoms}</MultiGeometry></Placemark>")
    wl_pm = []
    for ln in lines:
        when = ln["frame"]
        if ln.get("epoch"):
            from datetime import datetime, timezone
            when = datetime.fromtimestamp(ln["epoch"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        geoms = "".join(f"<LineString><tessellate>1</tessellate><altitudeMode>clampToGround</altitudeMode>"
                        f"<coordinates>{_coords(*_thin(s).T, epsg)}</coordinates></LineString>" for s in ln["segs"])
        wl_pm.append(f"<Placemark><name>{esc(ln['cam'])} {esc(when)}, {dem_figure.minus(ln['z'], '{:.2f}')} m"
                     f"</name><styleUrl>#w{esc(ln['cam'])}</styleUrl><MultiGeometry>{geoms}</MultiGeometry>"
                     f"</Placemark>")
    cam_pm = []
    for k in cams:
        cam_pm.append(f"<Placemark><name>{esc(k['cam'])} camera</name><description>{esc(k['file'])}</description>"
                      f"<Point><coordinates>{_coords([k['x']], [k['y']], epsg)}</coordinates></Point></Placemark>")
    kml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">\n'
        f"<Document><name>{esc(name)}</name><open>1</open><description><![CDATA[{desc}]]></description>\n"
        + "\n".join(styles) + "\n"
        f"<GroundOverlay><name>DEM (m NAVD88)</name><color>ffffffff</color><drawOrder>1</drawOrder>"
        f"<Icon><href>dem.png</href></Icon><altitudeMode>clampToGround</altitudeMode>"
        f"<gx:LatLonQuad><coordinates>{quad}</coordinates></gx:LatLonQuad></GroundOverlay>\n"
        f"<Folder><name>Contours every 0.5 m</name>{''.join(cont_pm)}</Folder>\n"
        f"<Folder><name>Waterlines ({len(lines)})</name><visibility>0</visibility>{''.join(wl_pm)}</Folder>\n"
        f"<Folder><name>Cameras</name>{''.join(cam_pm)}</Folder>\n"
        f"<ScreenOverlay><name>Legend</name><Icon><href>legend.png</href></Icon>"
        f'<overlayXY x="0" y="0" xunits="fraction" yunits="fraction"/>'
        f'<screenXY x="0.01" y="0.06" xunits="fraction" yunits="fraction"/>'
        f'<size x="0" y="0" xunits="pixels" yunits="pixels"/></ScreenOverlay>\n'
        "</Document></kml>\n")
    tmp = Path(str(output) + ".part")
    with zipfile.ZipFile(str(tmp), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("doc.kml", kml)                       # first: Google Earth opens the first .kml
        for k, v in files.items():
            z.writestr(k, v)
    os.replace(str(tmp), str(output))
    return {"quad": list(zip(np.atleast_1d(lon), np.atleast_1d(lat))),
            "corners_utm": list(zip(cornersE, cornersN)), "bytes": Path(output).stat().st_size}


# ---------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("stem", help="DEM stem, e.g. dem_intertidal_7day for dem_intertidal_7day_dem.asc")
    ap.add_argument("--contours", default=None,
                    help="the georectified waterline points the DEM is built from (default "
                         "contour_points_ground.csv beside the stem)")
    ap.add_argument("--basemap", default=str(fetch_aerial.BASEMAP_DIR),
                    help="folder of fetch_aerial.py's photo (default basemap/ here)")
    ap.add_argument("--photo", default=None, help="a photo to use instead: its .json, a GeoTIFF, or an image "
                                                  "with a world file, in the DEM's frame")
    ap.add_argument("--photo-epsg", type=int, default=None,
                    help="the frame (EPSG) of a --photo that does not say it (no .json, GeoTIFF key or .aux.xml)")
    ap.add_argument("--eo", action="append", default=None,
                    help="camera EO file (repeatable; default the cron's live calibration/"
                         "CACO05_c1_20251113_EO-CV.yaml and _c2_)")
    ap.add_argument("--out-dir", default=None, help="where to write (default: beside the stem)")
    ap.add_argument("--no-page", action="store_true", help="the KMZ only")
    ap.add_argument("--no-kmz", action="store_true", help="the page only")
    ap.add_argument("--max-lines", type=int, default=600, help="waterlines drawn at most (default 600)")
    ap.add_argument("--station", default=station_env.station_name("CACO05 Marconi Beach"))
    args = ap.parse_args(argv)

    stem = Path(args.stem)
    if not Path(str(stem) + "_dem.asc").exists():
        print(f"ERROR: not found: {stem}_dem.asc")
        return 1
    epsg = station_env.geotiff_epsg()
    try:
        geo_utm.utm_zone(epsg)
        d = load_dem(stem)
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}")
        return 1
    out_dir = Path(args.out_dir) if args.out_dir else stem.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    page = out_dir / (stem.name + "_dem_aerial.png")
    kmz = out_dir / (stem.name + "_dem.kmz")
    contours = args.contours or str(stem.parent / "contour_points_ground.csv")
    lines, line_note = load_waterlines(contours, d["info"], args.max_lines)
    print(f"waterlines        : {len(lines)} line(s) from {Path(contours).name}"
          + (f" ({line_note})" if line_note else ""))
    eos = args.eo or [str(HERE / "calibration" / dem_figure.EO_FILE.format(cam=c)) for c in dem_figure.CAMERAS]
    cams = load_cameras(eos)
    if not cams:
        print("NOTE: no camera EO file found: cameras not drawn")
    rc = 0
    photo = None
    if not args.no_page:
        photo, why = find_photo(args.basemap, epsg, args.photo, args.photo_epsg, data_extent(d))
        if photo is None:
            print(f"NOTE: aerial page NOT drawn: {why}")
            rc = EXIT_NO_PHOTO
        else:
            # a failure here is a WARNING, not an ERROR (an optional page: station_status.py reads ERROR in the
            # cron log as ALERT), and the KMZ below is still written
            try:
                lay = draw_page(d, photo, lines, line_note, cams, page, args.station, epsg)
                rec = photo["rec"]
                print(f"wrote {page}  ({lay['size_px'][0]} x {lay['size_px'][1]} px; photo "
                      f"{rec.get('short') or Path(photo['path']).name})")
            except Exception as exc:
                import traceback
                traceback.print_exc(file=sys.stdout)
                print(f"WARNING: aerial page NOT drawn ({exc!r})")
                rc = 1
    if not args.no_kmz:
        try:
            k = write_kmz(d, lines, cams, kmz, args.station, epsg, photo)
        except Exception as exc:
            import traceback
            traceback.print_exc(file=sys.stdout)
            print(f"WARNING: KMZ NOT written ({exc!r})")
            return 1
        print(f"wrote {kmz}  ({k['bytes'] / 1e6:.2f} MB; open in Google Earth)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
