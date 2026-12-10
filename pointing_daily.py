#!/usr/bin/env python3
"""
Camera Pointing Day By Day: A Log, And An Opt-In Correction
==============================================================
WHY. Every waterline is georectified with ONE calibration per period:
the live cron uses CACO05_<cam>_20251113_EO-CV.yaml for the whole
archive, a survey-date product the date's calibration for its week. A
camera that turns moves its lines with it: 0.1 deg of tilt moves a line
~6-9 m at 250-350 m range, ~0.13-0.17 m of DEM (docs/VALIDATION.md 4.6),
and c1 turned -1.2 deg of pan over 26-28 Sep 2026, in a storm, which only
a survey-date build found. survey_products.py measures each day's turn
(pointing_check.measure: land features matched against a reference
frame) and LEAVES OUT a day that turned; nothing measures the live
cameras day by day.

The coastal-imaging practice is to measure the turn on each image from
static land features and to correct the camera's extrinsics with it:
keypoints and sub-pixel correlation in static land sub-images, then the
pointing updated (Rodriguez-Padilla et al. 2020: movements of up to
10 px of pan, 30 px of tilt and 0.4 deg of roll at Anglet, up to 400 m
of rectification error at 2.5 km when left uncorrected; Pearre & Puleo
2009 corrected small azimuth and tilt changes by image correlation at
Rehoboth Beach). At Sisal, stabilisation cut the shoreline position
error by ~40% and the error of its trend from 0.25 to 0.01 m/yr (Arriaga
et al. 2022). View angles also drift with the sun on sunny days (Bouvier
et al. 2019), which a record of the turn frame by frame can test here.

THREE PARTS, none of which changes a product unless asked:

  1. THE GATES (day_correction). A day's feature match corrects that
     day only when it is a reading the survey products already trust,
     and more:
       * matched: features 'ok', 'moved' or 'MOVED', not 'ambiguous' (a
         second consensus at another turn: dirt or drops on the housing
         window match at zero turn whatever the camera did), not
         unmatched, not measured, unreadable;
       * on MATCH_INLIERS (40) or more inliers: good to ~0.1 deg
         (survey_products.py MATCH_ERR_DEG, from 402 planted turns and 69
         real pairs with a known answer);
       * turn_sigma TURN_SIGMA_MIN (4) or more: the turn is that many of
         its own standard errors from none, which a dirt consensus (at
         exactly zero) does not reach; a turn within its noise is no
         correction either;
       * its inliers spread MATCH_SPREAD_TESTED_PX (180 px) or more along
         the minor axis of their scatter: every match the 0.1 deg rests
         on did; a bunched match reads roll and tilt worse;
       * a turn of at most CORRECT_MAX_DEG (2.5 deg) in pan, tilt and
         roll: the largest planted turn the matching was tested on; the
         larger turns seen here were re-sets that also MOVED the camera
         (24 Jan 2025: ~15 deg and 5.6-5.8 m), which no rotation
         describes;
       * not the reference day itself (the others are measured against
         its frame), and, in the survey products, not UNCONFIRMED (the
         pointing step's two methods disagree, an ambiguous match, or a
         day nothing could read next to one left out:
         survey_products.pointing_verdicts).
     The survey products (--correct-pointing) add two gates of the day:
       * a turn of MORE than MATCH_ERR_DEG (0.1 deg) in pan, tilt or
         roll: a smaller one is within the match's own error against
         another day (<= 0.101 deg at 40-59 inliers), so a day at rest
         is left as the default build grids it, not moved by the
         matcher's noise (turn_sigma is a distance from no turn in the
         inliers' own scatter, not this error: real at-rest matches
         read 4.9-18.5). The corrected days are then the turned ones,
         those the default leaves out or keeps as a 'small change';
       * the pointing HELD through the day: the day's first and last
         photos of the detection (other than its probe frame and the
         reference frame) are matched against the same reference, and
         each must pass the gates above and read the probe's turn
         within MATCH_ERR_DEG in pan, tilt and roll. The correction is
         measured on one probe frame (nearest 17:00 UTC) and maps every
         row of the UTC day; on a day the camera turned or came back
         (wind load, a slip) the frames before the change would be
         moved by the whole turn. A frame that cannot be read (fog,
         rain) shows nothing held: the day is not corrected, and stays
         left out when the default leaves it out.
     The first three thresholds and MATCH_ERR_DEG are survey_products.py's
     own, passed in (correction_rules), so there is one definition of
     each.

  2. THE CORRECTED POINTING (corrected_eo, regeorectify). The camera
     only rotates, so its pointing on the day is the reference's turned
     by the measured change. pointing_check.measure fits the day's
     rotation R = Q R_ref (Kabsch inside RANSAC) and reports R's CIRN
     angles less the reference's, so the day's EO is the calibration's
     position with its angles plus that change: exact, to the 0.001 deg
     the pointing rows keep (~6-9 cm of line position in range, ~1.5 mm
     of DEM, at 250-350 m). The day's waterline points
     are mapped again with it (georectify.pixel_to_ground, each on its
     own elevation plane, written as georectify.py writes them); every
     other row is left as it was, byte for byte. The pinned files
     (georectify.py, estimate_eo_rotation.py, view_reproject.py, ...)
     are used, not changed: the corrected EO is a new object made here,
     written next to the waterlines it mapped. The correction aligns each
     day with the REFERENCE frame's pointing, taken as the calibration's
     (as the pointing step does): a constant offset of the whole window
     against the calibration (the sea horizon's, reported in the README)
     is not corrected.
     survey_products.py --correct-pointing corrects so every day that
     passes, in its own output root (<root>_pointing-corrected), keeps
     every other day as the default build does (a day measured to differ
     that fails a gate is still left out), and says which days, by how
     much, on which frames and how far their lines moved, in its README.
     Its compare step re-projects a corrected day's lines for the C = 0
     sensitivity with that day's EO (survey_compare.py --camera-eo-day).
     Only the georectification is corrected: the detector's search
     (the envelope of a historical era, placed with --eo; the live
     crop) is the calibration's, padded by 0.03 / 0.06 of the frame
     height (~61 / ~123 px: ~1.4 / ~2.7 deg of tilt for c1, fy ~2573
     px, ~1.0 / ~1.9 deg for c2, fy ~3681 px), so a corrected day
     tilted ~1 deg or more (or rolled so the band's ends move as far)
     may have part of its waterline band outside the search, where the
     detector can follow another edge (docs/VALIDATION.md 4.6b).

  3. THE LIVE LOG (main; waterline_timex_cron.sh). For each camera and
     each complete UTC day not yet logged (the last --lookback-days, at
     most --max-days a run): up to --frames archived timex chosen at the
     times of day where the camera has references (below), each matched
     against the references nearest its own time of day, gated as above
     (the feature gates only: the survey products also weigh the sea
     horizon and the neighbouring days), and the day's median turn FROM
     THE CALIBRATION over the frames that pass, the spread between them
     (a drift through the day), and the EO a correction WOULD use ->
     archive/pointing_daily_<cam>.json, plus one line per day in the
     cron's log. LOG ONLY: the live products keep the calibration as it
     is ('applied_live': false), and nothing is written where another job
     reads (not calibration/pointing/, owg.sh's monitor bank).
     The ANCHOR reference, in this order:
       * the frames of pointing_check.py's bank (calibration/pointing/
         <cam>/, the owner's) taken at the live calibration;
       * else this log's own (archive/pointing_daily_reference/<cam>/),
         made once from the frame nearest 17:00 UTC of --reference-day,
         or of the calibration's own day (the date in its file name) when
         the archive still holds it: then the changes are against the
         calibration's pointing, as survey_products' reference on the
         calibration day (never of a BLIND date);
       * else nothing is measured, and the log says how to give one.

     BY TIME OF DAY (Dec 2026). From 20 Oct to 9 Dec 2026 every day of
     both cameras read 'no reading' against the one anchor, c2's and c1's
     bank frame of 2 Oct 14:30 UTC. Measured on the NUC's frames (10 Dec):
     the low winter sun moves the bluff's shadow across the beach through
     the day, so two frames of ONE day 3 h apart (15:00 -> 18:00 UTC)
     share 2 (c1) and 6 (c2) inliers, and the anchor matches no December
     frame (2-7), while frames at the SAME time of day weeks apart still
     match (c2 15 Nov -> 10 Dec: 77; the anchor -> 2 Oct 17:00, same day:
     631 / 965). The log sampled 3 frames spread over 13-20 UTC, none at
     14:30. So:
       * each frame is matched against at most --refs-per-frame (3)
         references, nearest its UTC time of day first (to 15 min), then
         the closest date, then the shallowest (candidates); of the
         matches that pass every gate the one through the shallowest
         reference is kept (the anchor first; then the smaller accumulated
         error), else the one with the most inliers, as measure() keeps
         over a bank (measure_frame);
       * the day's frames are chosen within TOD_WINDOW_MIN (45 min) of a
         reference's time of day (the same half-hour and its neighbours:
         the sun's azimuth moves ~11 deg in 45 min, a quarter of the 3 h
         over which December frames stopped matching): first the frame
         nearest each reference's time (the 14:30 frame for a 14:30
         reference), then the others spread; with --frames 2 or more the
         last one is a frame 45-90 min from a reference, where the bank may
         grow; with no reference near any frame, spread over --utc-hours as
         before (choose_frames).
     THE ROLLING BANK (archive/pointing_daily_reference/<cam>/rolling/).
     A frame that passes every gate may become a reference for its UTC
     hour, its .json holding its ABSOLUTE pointing (the calibration's
     angles plus the change measured through its chain: CIRN angles add
     exactly), its time, its chain depth (anchor 0; a frame measured
     against a depth-k reference is depth k+1) and its accumulated 1-sigma
     turn error. Per link, the error is the larger of
     pointing_check.rotation_se_deg (the fitted rotation's formal error
     about its worst axis, roll for a narrow view, from the inliers'
     residual scatter: sqrt of the largest eigenvalue of s^2 N^-1, the s
     and N of turn_sigma; 0.0003-0.02 deg, logged as
     link_sigma_formal_deg) and LINK_FLOOR_DEG for its inliers: 0.040,
     0.038 and 0.024 deg at 40-59, 60-99 and 100+ inliers, a change of
     light between two frames moving the features more than their scatter
     says (the planted rotations against another day: <= 0.101, 0.094,
     0.060 deg in those bands, taken as ~2.5 sigma). Along a chain the
     links add in quadrature, sigma_k+1 = sqrt(sigma_k^2 + link^2), so the
     0.05 deg cap binds as the error it means: 4 links of 100+ inliers, 1
     of fewer. The rules (grow_bank):
       * at most one rolling reference per camera and UTC hour in use; it
         is superseded only by a NEWER frame that passes, once it is
         --refresh-days (7) old or by a shallower one, and only by a frame
         of 2 x MATCH_INLIERS (80) inliers or more, or no fewer than it had
         (a hazy frame does not displace a crisp one): the chain grows one
         link a week, not a day, and a week of season is well inside what
         same-time frames bridge. A superseded reference is KEPT (~1 MB a
         frame, ~8 a week a camera): a day is measured against the
         references its hours held BEFORE it (bank_as_of), never one of
         that day or later, so a range measured again reads as it did the
         first time and never displaces what the bank learnt since;
       * a frame whose chain would be deeper than --max-chain-depth (30)
         or whose accumulated error would exceed --max-chain-sigma
         (0.05 deg) gives its reading but is not added;
       * a frame read through a ROLLING reference is added only when its
         match cannot be dirt on the window that reference shares (a drop
         or a salt film that stays for days is in last week's frame too and
         matches at zero turn from it; on a day the scene is lost it can
         pass the gates, ~5% of such frames at turn_sigma ~4): turn_sigma
         ROLLING_ADMIT_SIGMA (8) or more (dirt alone: 0.5-4.3 in every
         synthetic trial; real matches of different days 4.9-18.5), or the
         frame read within MATCH_ERR_DEG through a second reference of
         ANOTHER capture day that passes on its own (a superseded one
         counts; up to CORROBORATE_MAX more matches). Its 'admission' says
         which. The READING needs the gates only, as before;
       * nothing of a day that reads 'moved' or 'MOVED' is added (a turned
         camera must not become the new normal silently: the days after a
         turn read against the references from before it, and say 'moved'
         for as long as those still match; references never expire, they
         stop matching as the season moves, and then the log reads 'no
         reading' until the owner gives a new calibration or anchor), nor a
         frame more than POINT_WARN_DEG (0.1 deg) from the calibration in
         pan, tilt or roll (the anchor's own turn from it being none), nor
         a frame of a BLIND date;
       * a new calibration (EO file and angles) or a change of the anchor
         frames (the owner adds one to pointing_check's bank: its pointing
         is the calibration's by the owner's word, which the old chain's
         need not agree with) starts a new chain in a folder of its own,
         rolling/<chain_id>/ (chain_id: the calibration's angles and the
         anchors' names); the old chain's files are left as they are.
     Once the chain is capped, nothing more is added: the slots keep their
     last references, which read the days for as long as they match.
     What stays RELATIVE to the matched reference: turn_sigma and the
     'ambiguous' call (frame_record), since dirt on the window matches at
     zero turn from the REFERENCE frame; d_deg, the runner-up's turn and
     would_correct_eo_deg are from the calibration, as before, so
     day_correction, storm_watch and anyone reading the log read the same
     quantity. Each frame records the reference it was read through
     ('reference', 'reference_kind', 'tried'), 'chain_depth',
     'link_sigma_deg' and 'chain_sigma_deg'; each day what the bank gained
     ('bank': added, replaced, not_added with the reason).
     A camera whose anchor cannot be matched day after day (a foggy
     reference frame) shows 'no reading' every day: remove
     archive/pointing_daily_reference/<cam>/ and give --reference-day.

     BACKFILL. The cron logs new days only (--lookback-days 7 --max-days
     2): a day logged 'no reading' is not measured again. Re-run a range
     in date order, from the anchor's day to YESTERDAY (UTC: the cron never
     revisits a day it logged, so stopping earlier leaves the days between
     as they are), so the bank grows forward from the anchor's day:
       python3 pointing_daily.py --days 2026-10-02 $(date -u -d yesterday +%F)
     (every day of the range again; --redo-no-reading keeps the days that
     already read as logged, but still measures them so the bank grows
     through them: the same time). About 4-5 s a camera-day at --frames 3
     on the floor venv's 2.3 GHz Xeon (SIFT on 2448x2048 ~0.5 s a frame, a
     match ~0.5 s, up to 3 matches a frame, up to 2 more to confirm a frame
     for the bank): ~10 min for 60 days and both cameras there; at a few
     times that on the NUC, ~30-60 min (--frames 2: two thirds; untimed
     there). Each camera's log is locked while a run writes it
     (log_dir/.pointing_daily_<cam>.lock): a run of --days waits for it, the
     cron's call skips a camera a backfill holds (its days are logged by a
     later run). Run again over the same range, it reads the same (the
     superseded references are kept). To start the rolling bank afresh,
     remove archive/pointing_daily_reference/<cam>/rolling/ first. To try it
     without touching the live log: --log-dir <a scratch folder> (the bank
     dir and the archive are only read).

     THE HOURLY MONITOR (owg.sh -> pointing_check.py, archive/
     pointing_<cam>.csv) is unchanged: it still matches every hour's frame
     against the one bank of calibration/pointing/<cam>/ and logs the
     winter frames 'unmatched' (c1 998, c2 939 of ~1077). Until the bank
     holds frames of several times of day and seasons (pointing_check.py
     --add-reference), this log, not the monitor, is the record of the
     pointing through the winter.

EVALUATION ON THE NUC: docs/VALIDATION.md section 4.6b (the corrected
and the default product of the same date against its survey; the log's
days against the survey products' pointing tables).

Usage:
    python3 pointing_daily.py                          the cron's call: new days, both cameras
    python3 pointing_daily.py --camera c1 --days 2026-09-25 2026-10-02     these days again
    python3 pointing_daily.py --days 2026-10-02 $(date -u -d yesterday +%F)    the backfill, in date order
    python3 pointing_daily.py --days 2026-10-02 <yesterday> --redo-no-reading  the same, the days that read kept as logged
    python3 pointing_daily.py --days ... --no-rolling --log-dir /tmp/pointing_old
        the behaviour before Dec 2026 (one anchor, frames spread), into a folder of its own
    python3 pointing_daily.py --reference-day 2026-10-07 --camera c2       a reference of that day
    python3 pointing_daily.py --self-test [--image <c2 timex.jpg>]
        planted turns of a synthetic scene (or of a real c2 frame) recovered through the gates, the
        corrected EO and the waterline points mapped again; no scipy needed (the NUC has none)

References:
  Arriaga, J., Medellin, G., Ojeda, E., Salles, P., 2022. Shoreline detection accuracy from video
    monitoring systems. Journal of Marine Science and Engineering 10(1), 95. doi:10.3390/jmse10010095
  Bouvier, C., Balouin, Y., Castelle, B., Holman, R., 2019. Modelling camera viewing angle deviation to
    improve nearshore video monitoring. Coastal Engineering 147, 99-106.
  Pearre, N.S., Puleo, J.A., 2009. Quantifying seasonal shoreline variability at Rehoboth Beach, Delaware,
    using automated imaging techniques. Journal of Coastal Research 25(4), 900-914. doi:10.2112/08-1029.1
  Rodriguez-Padilla, I., Castelle, B., Marieu, V., Morichon, D., 2020. A simple and efficient image
    stabilization method for coastal monitoring video systems. Remote Sensing 12(1), 70.
    doi:10.3390/rs12010070
"""

import os
import re
import sys
import csv
import json
import shutil
import hashlib
import argparse
from pathlib import Path
from datetime import datetime, timezone, timedelta

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from georectify import load_intrinsics, load_extrinsics, pixel_to_ground   # noqa: E402

CAL = HERE / "calibration"

# The largest turn (deg; the largest of pan, tilt and roll) a correction is made from. The feature match was
# measured on planted turns of 0.05-2.5 deg (survey_products.py MATCH_INLIERS/MATCH_ERR_DEG; pointing_check.py
# --self-test up to 2.5 deg of pan); a larger turn is outside what was tested, and the larger turns seen here
# were re-sets that also MOVED the camera (24 Jan 2025: ~15 deg and 5.6-5.8 m), which no rotation describes.
CORRECT_MAX_DEG = 2.5
# The correction's version (its gates, and how the corrected pointing is made and applied): part of
# survey_products' detection signature with --correct-pointing, bumped when either changes, so a corrected
# product is rebuilt.
CORRECTION_VERSION = 2
# The live log: the cron's calibrations and archive (waterline_timex_cron.sh: step 6 and ARCHIVE_IMG).
LIVE_EO = {c: CAL / f"CACO05_{c}_20251113_EO-CV.yaml" for c in ("c1", "c2")}
ARCHIVE = HERE / "archive"
FRAME_EPOCH = re.compile(r"^(\d{9,11})\.")


def _num(v):
    """A number from a row's column ('' or None, as an older build's row without it: None)."""
    try:
        return None if v in ("", None) else float(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------
# 1. The gates
# ---------------------------------------------------------------------

def correction_rules(min_inliers, min_turn_sigma, min_spread_px, max_turn_deg=CORRECT_MAX_DEG, min_turn_deg=None,
                     max_day_spread_deg=None):
    """The gates of day_correction, as numbers. The first three are the survey products' own (survey_products.py
    MATCH_INLIERS, TURN_SIGMA_MIN, MATCH_SPREAD_TESTED_PX), passed in so each has one definition; max_turn_deg is
    this module's CORRECT_MAX_DEG. The gates of the day, given by the survey products only (MATCH_ERR_DEG; the
    live log reads frames, not days to correct): min_turn_deg, the turn a day needs to be corrected at all, and
    max_day_spread_deg, how far the day's other frames (its row's day_check) may read from its probe."""
    r = {"min_inliers": int(min_inliers), "min_turn_sigma": float(min_turn_sigma),
         "min_spread_px": float(min_spread_px), "max_turn_deg": float(max_turn_deg)}
    if min_turn_deg is not None:
        r["min_turn_deg"] = float(min_turn_deg)
    if max_day_spread_deg is not None:
        r["max_day_spread_deg"] = float(max_day_spread_deg)
    return r


def station_rules():
    """correction_rules with survey_products.py's thresholds (the live log has no survey product to pass them)."""
    import survey_products as sp
    return correction_rules(sp.MATCH_INLIERS, sp.TURN_SIGMA_MIN, sp.MATCH_SPREAD_TESTED_PX)


def day_correction(row, rules, ref_day=None):
    """
    Whether one day's feature match may correct that day's pointing, and by how much. row: a day as the survey
    products' pointing step writes it (survey_products.feature_record's columns, and its 'verdict' once
    pointing_verdicts judged it; the live log's rows have no verdict). rules: correction_rules. ref_day: the day of
    the reference frame. -> (d_deg [pan, tilt, roll] or None, [why not, ...]): the change measured from the
    reference, when every gate (the module's docstring) passes; a row of an older build without turn_sigma or the
    inliers' spread fails those gates (not measured is not passed). With the rules' gates of the day: a turn of
    min_turn_deg or less is at rest, and the row's day_check must show the pointing held (day_held).
    """
    why = []
    if ref_day and row.get("date") == ref_day:
        return None, ["the reference day (the other days are measured against its frame)"]
    if row.get("verdict") == "UNCONFIRMED":
        why.append("UNCONFIRMED by the pointing step (its methods disagree, or nothing could read it)")
    f = row.get("features") or "not measured"
    if f not in ("ok", "moved", "MOVED"):
        why.append(f"no feature reading ({f})")
    n = _num(row.get("inliers"))
    if n is None or n < rules["min_inliers"]:
        why.append(f"{int(n or 0)} inliers, under {rules['min_inliers']}")
    ts = _num(row.get("turn_sigma"))
    if ts is None or ts < rules["min_turn_sigma"]:
        why.append("turn_sigma not measured" if ts is None else
                   f"turn_sigma {ts:.1f}, under {rules['min_turn_sigma']:g} (the turn is within its own noise)")
    try:
        minor = float(str(row.get("inlier_spread_px") or "").split("/")[0])
    except ValueError:
        minor = None
    if minor is None or minor < rules["min_spread_px"]:
        why.append("inlier spread not measured" if minor is None else
                   f"inliers bunched ({minor:.0f} px along the minor axis, under {rules['min_spread_px']:g})")
    d = [_num(row.get(k)) for k in ("d_azimuth_deg", "d_tilt_deg", "d_roll_deg")]
    if any(x is None for x in d):
        if f in ("ok", "moved", "MOVED"):
            why.append("no measured turn")
        return None, why
    turn = max(abs(x) for x in d)
    if turn > rules["max_turn_deg"]:
        why.append(f"a turn of {turn:.2f} deg, over {rules['max_turn_deg']:g} (a re-set? it may have moved too)")
    if "min_turn_deg" in rules and turn <= rules["min_turn_deg"]:
        why.append(f"a turn of {turn:.3f} deg, within the match's own error against another day "
                   f"({rules['min_turn_deg']:g} deg): at rest, as the default build grids it")
    if not why and "max_day_spread_deg" in rules:
        why = day_held(row, d, rules)
    return (None if why else d), why


def frame_gates(rules):
    """The gates of one frame's reading (correction_rules without the gates of the day)."""
    return {k: rules[k] for k in ("min_inliers", "min_turn_sigma", "min_spread_px", "max_turn_deg")}


def day_held(row, d, rules):
    """
    Did the pointing a day's probe measured (d) hold through the day? row["day_check"]: the feature records
    (survey_products.feature_record, with 'time_utc') of the day's other frames, its first and last photos of the
    detection (survey_products.check_pointing; [] when the probe is the day's only photo). Each must pass the gates
    of a frame and read d within rules["max_day_spread_deg"] in pan, tilt and roll. -> [why not] ([]: it held).
    """
    chk = row.get("day_check")
    if chk is None:
        return ["the pointing through the day not checked (only the probe frame was matched)"]
    lim = rules["max_day_spread_deg"]
    why = []
    for fr in chk:
        dd, w = day_correction(fr, frame_gates(rules))
        t = f"the {fr.get('time_utc') or '?'} UTC frame"
        if dd is None:
            why.append(f"{t} gives no reading ({'; '.join(w)}): the pointing is not shown to hold through the day")
        elif max(abs(a - b) for a, b in zip(dd, d)) > lim:
            why.append(f"{t} reads {dd[0]:+.3f}/{dd[1]:+.3f}/{dd[2]:+.3f} deg, more than {lim:g} deg from the "
                       f"probe's {d[0]:+.3f}/{d[1]:+.3f}/{d[2]:+.3f}: the pointing did not hold through the day "
                       f"(turned or came back)")
    return why


def window_corrections(rows, rules, ref_day=None):
    """day_correction for each day of a window's pointing rows. -> ({day: {d_deg, inliers, turn_sigma,
    inlier_spread_px, verdict, and with the gates of the day: probe_frame, day_check [{frame, time_utc, d_deg}],
    day_spread_deg (the largest difference from the probe's turn)}} of the days that pass, {day: [why not]} of the
    others), by date."""
    corr, why_not = {}, {}
    for r in sorted(rows or [], key=lambda r_: str(r_.get("date") or "")):
        d, why = day_correction(r, rules, ref_day)
        if d is None:
            why_not[r.get("date")] = why
            continue
        corr[r["date"]] = {"d_deg": [round(float(x), 3) for x in d], "inliers": int(_num(r.get("inliers"))),
                           "turn_sigma": _num(r.get("turn_sigma")),
                           "inlier_spread_px": r.get("inlier_spread_px"), "verdict": r.get("verdict")}
        if "max_day_spread_deg" in rules:
            chk = [{"frame": f.get("feature_frame"), "time_utc": f.get("time_utc"),
                    "d_deg": [_num(f.get(k)) for k in ("d_azimuth_deg", "d_tilt_deg", "d_roll_deg")]}
                   for f in r.get("day_check") or []]
            corr[r["date"]].update(probe_frame=r.get("feature_frame"), probe_time_utc=r.get("feature_time_utc"),
                                   day_check=chk, day_spread_deg=round(max(
                                       [abs(a - b) for f in chk for a, b in zip(f["d_deg"], d)] or [0.0]), 3))
    return corr, why_not


# ---------------------------------------------------------------------
# 2. The corrected pointing and the waterlines mapped with it
# ---------------------------------------------------------------------

def corrected_eo(eo, d_deg):
    """The EO of a camera that turned by d_deg ([pan, tilt, roll], deg) from eo: the same position, the angles plus
    the change. Exact for pointing_check.measure's change, which is R's CIRN angles less the reference's
    (R_to_angles, the inverse of georectify.cirn_angles_to_R), R the day's fitted rotation."""
    out = np.array(eo, float).copy()
    out[3:6] = out[3:6] + np.radians(np.asarray(d_deg, float))
    return out


def write_day_eo(path, eo, notes):
    """An EO file in the station's format (key: value, degrees), with more decimals than a calibration's (its
    angles are the calibration's plus a change), and '#' note lines saying what it is. -> the EO as read back by
    georectify.load_extrinsics: what the rows are mapped with, so georectify.py with this file gives them again."""
    a = np.degrees(np.asarray(eo, float)[3:6])
    Path(path).write_text(f"x: {eo[0]:.6f}\ny: {eo[1]:.6f}\nz: {eo[2]:.6f}\n"
                          f"azimuth: {a[0]:.8f}\ntilt: {a[1]:.8f}\nroll: {a[2]:.8f}\n"
                          + "".join(f"# {n}\n" for n in notes))
    return load_extrinsics(path)


def row_day(r):
    """A waterline row's UTC day: from capture_epoch (the photo name's epoch, as the pointing step's days), else the
    first 10 characters of capture_time_utc."""
    try:
        return datetime.fromtimestamp(float(r["capture_epoch"]), tz=timezone.utc).strftime("%Y-%m-%d")
    except (KeyError, TypeError, ValueError, OverflowError):
        return str(r.get("capture_time_utc") or "")[:10]


def regeorectify(ground_csv, cam, io, eo_by_day):
    """
    Maps again, in place, the rows of `cam` on the days of eo_by_day ({day: EO}) of a georectified waterline file
    (georectify.py's output): each point on its own plane (beach_elevation_navd88, else tide_elevation_navd88) with
    that day's EO, by georectify.pixel_to_ground as georectify.py does (the same 1000 m range limit, 3 decimals,
    blank where the ray does not reach the plane). Every other row is written back as it was read, which for
    georectify.py's files (csv's own quoting and line ends) is the same bytes; with no row of those days the file is
    not touched. -> {day: {rows, georectified, moved_m_median, moved_m_max}}: how far the day's points moved from
    where the calibration had put them (points mapped both ways).
    """
    with open(ground_csv, newline="") as f:
        rd = csv.DictReader(f)
        fields = list(rd.fieldnames or [])
        rows = list(rd)
    by = {}
    for i, r in enumerate(rows):
        if r.get("camera") == cam:
            d = row_day(r)
            if d in eo_by_day:
                by.setdefault(d, []).append(i)
    stats = {}
    for d, idx in sorted(by.items()):
        g = [rows[i] for i in idx]
        U = np.array([float(r["pixel_column"]) for r in g])
        V = np.array([float(r["pixel_row"]) for r in g])
        Z = np.array([float(r.get("beach_elevation_navd88") or r["tide_elevation_navd88"]) for r in g])
        E, N = pixel_to_ground(U, V, Z, io, eo_by_day[d])
        moved, n_ok = [], 0
        for r, e, n in zip(g, E, N):
            e0, n0 = _num(r.get("easting_utm19")), _num(r.get("northing_utm19"))
            if np.isfinite(e) and np.isfinite(n):
                r["easting_utm19"], r["northing_utm19"] = f"{e:.3f}", f"{n:.3f}"
                n_ok += 1
                if e0 is not None and n0 is not None:
                    moved.append(float(np.hypot(e - e0, n - n0)))
            else:
                r["easting_utm19"], r["northing_utm19"] = "", ""
        stats[d] = {"rows": len(g), "georectified": n_ok,
                    "moved_m_median": round(float(np.median(moved)), 3) if moved else None,
                    "moved_m_max": round(float(np.max(moved)), 3) if moved else None}
    if by:
        tmp = str(ground_csv) + ".tmp"
        with open(tmp, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, str(ground_csv))
    return stats


def apply_corrections(ground_csv, cam, io, eo, eo_name, corrections, eo_dir, reference=""):
    """
    survey_products.py --correct-pointing, for one camera: for each corrected day ({day: window_corrections'
    record}) the EO file of its corrected pointing in eo_dir (<cam>_<day>_pointing_corrected_EO.yaml; the folder is
    emptied first, so it holds this build's only) and its rows of ground_csv mapped again with it (regeorectify).
    -> {day: the record, with the file, its sha256, and the rows and how far they moved}.
    """
    eo_dir = Path(eo_dir)
    shutil.rmtree(eo_dir, ignore_errors=True)
    eo_dir.mkdir(parents=True)
    eos, out = {}, {}
    for day, c in sorted(corrections.items()):
        a, t, r = c["d_deg"]
        p = eo_dir / f"{cam}_{day}_pointing_corrected_EO.yaml"
        eos[day] = write_day_eo(p, corrected_eo(eo, c["d_deg"]), [
            f"Made by pointing_daily.py (survey_products.py --correct-pointing): the pointing of {cam} on {day} = "
            f"{eo_name} with the turn matched features measured that day from the reference frame "
            f"{reference or '(the pointing step)'} added: {a:+.3f}/{t:+.3f}/{r:+.3f} deg pan/tilt/roll "
            f"({c['inliers']} inliers, turn_sigma {c['turn_sigma']}); position unchanged.",
            "Not a calibration: valid for that day's photos only."])
        out[day] = dict(c, eo_file=p.name, eo_sha256=hashlib.sha256(p.read_bytes()).hexdigest()[:16])
    st = regeorectify(ground_csv, cam, io, eos)
    for day in out:
        out[day].update(st.get(day) or {"rows": 0, "georectified": 0, "moved_m_median": None, "moved_m_max": None})
    return out


# ---------------------------------------------------------------------
# A camera that only turned, for the checks (no scipy)
# ---------------------------------------------------------------------

def rotated_view(img, io, eo_src, eo_dst, step=4):
    """The exact image a camera that only turned, from eo_src to eo_dst, would take of what img (taken at eo_src)
    shows: each pixel's ray rotated into the source frame and projected with the lens model (view_reproject's
    distort_uv, georectify's undistort_uv); OpenCV only, as the NUC has no scipy (view_reproject.reproject_image,
    which pointing_check.py --self-test uses, needs it)."""
    import cv2
    import pointing_check as pc
    from georectify import cirn_angles_to_R, undistort_uv
    from view_reproject import distort_uv
    nu, nv = int(io[0]), int(io[1])
    UU, VV = np.meshgrid(np.arange(0, nu + step, step, dtype=float), np.arange(0, nv + step, step, dtype=float))
    uu, vv = undistort_uv(UU.ravel(), VV.ravel(), io)
    r1 = cirn_angles_to_R(*eo_src[3:6]) @ (cirn_angles_to_R(*eo_dst[3:6]).T @ (pc.K_inv(io) @ np.vstack(
        [uu, vv, np.ones_like(uu)])))
    q = np.linalg.inv(pc.K_inv(io)) @ r1
    su, sv = distort_uv(q[0] / q[2], q[1] / q[2], io)
    mx, my = np.meshgrid(np.arange(nu, dtype=np.float32) / step, np.arange(nv, dtype=np.float32) / step)
    mapx = cv2.remap(su.reshape(UU.shape).astype(np.float32), mx, my, cv2.INTER_LINEAR)
    mapy = cv2.remap(sv.reshape(UU.shape).astype(np.float32), mx, my, cv2.INTER_LINEAR)
    return cv2.remap(img, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def textured_scene(io, contrast=40.0, seed=1):
    """A frame-sized grey texture (blurred noise): features everywhere, for the synthetic checks."""
    import cv2
    rng = np.random.default_rng(seed)
    t = cv2.GaussianBlur(rng.normal(0, 1, (int(io[1]), int(io[0]))).astype(np.float32), (0, 0), 3.0)
    t = 128 + contrast * t / t.std()
    return np.clip(np.repeat(t[:, :, None], 3, axis=2), 0, 255).astype(np.uint8)


def beach_points(io, eo, z=0.5, n=400, seed=3, max_range=400.0):
    """Ground points on the plane z that the camera at eo sees up to max_range m away (the waterlines lie at ~100-350
    m): (E, N), for the checks."""
    rng = np.random.default_rng(seed)
    u = rng.uniform(0.05, 0.95, 4 * n) * io[0]
    v = rng.uniform(0.08, 0.6, 4 * n) * io[1]
    E, N = pixel_to_ground(u, v, z, io, eo)
    ok = np.isfinite(E) & np.isfinite(N)
    ok[ok] = np.hypot(E[ok] - eo[0], N[ok] - eo[1]) <= max_range
    return E[ok][:n], N[ok][:n]


def self_test(image=None, quiet=False):
    """
    Planted turns recovered end to end: a synthetic scene (or a real c2 frame, --image) seen by c2 at its live
    calibration is turned by known angles (rotated_view: exact for a camera that only turns); pointing_check.measure
    (second=True) against the unturned frame, survey_products.feature_record, the gates (day_correction), the
    corrected EO (corrected_eo) and waterline points mapped again (regeorectify) must give the planted turn back
    to 0.02 deg and the points where they lie on the ground to 0.5 m; an unturned frame, whose match is within its
    own noise, must correct nothing and leave its rows as they were. -> 0 (PASS) or 1.
    """
    import cv2
    import tempfile
    import pointing_check as pc
    import survey_products as sp
    from view_reproject import ground_to_pixel
    say = (lambda *a: None) if quiet else print
    io = load_intrinsics(CAL / "CACO05_c2_20240801_IO.yaml")
    eo = load_extrinsics(LIVE_EO["c2"])
    img = cv2.imread(str(image)) if image else textured_scene(io)
    if img is None or img.shape[:2] != (int(io[1]), int(io[0])):
        say(f"pointing_daily.py --self-test: {image} is not a {int(io[0])} x {int(io[1])} c2 frame")
        return 1
    rules = station_rules()
    tmp = Path(tempfile.mkdtemp(prefix="pointing_daily_selftest_"))
    ok = True
    try:
        ref = tmp / "ref.jpg"
        cv2.imwrite(str(ref), img)
        ref.with_suffix(".json").write_text(json.dumps({"eo": eo.tolist()}))
        refs = [pc.Reference(ref)]
        E0, N0 = beach_points(io, eo)
        say(f"pointing_daily.py self-test ({'real frame ' + Path(image).name if image else 'synthetic scene'}, c2 "
            f"at {LIVE_EO['c2'].name}; {len(E0)} waterline points at z = +0.5 m, "
            f"{np.hypot(E0 - eo[0], N0 - eo[1]).min():.0f}-{np.hypot(E0 - eo[0], N0 - eo[1]).max():.0f} m away)")
        for turn in ((0.0, 0.0, 0.0), (0.30, -0.20, 0.10), (-1.0, 0.5, -0.3), (2.0, 0.0, 0.0), (0.05, 0.0, 0.0)):
            eo2 = corrected_eo(eo, turn)
            m = pc.measure(rotated_view(img, io, eo, eo2), refs, io, min_inliers=rules["min_inliers"], second=True)
            row = sp.feature_record(m, Path("probe.jpg"))
            d, why = day_correction(row, rules)
            # the points the turned camera sees, as its detector would report them; georectified with the
            # calibration (what the default products do), then mapped again
            U, V, vis = ground_to_pixel(E0, N0, np.full_like(E0, 0.5), io, eo2)
            ec, nc = pixel_to_ground(U[vis], V[vis], 0.5, io, eo)
            g = tmp / "ground.csv"
            with open(g, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["source_file", "camera", "capture_time_utc", "capture_epoch", "pixel_column", "pixel_row",
                            "tide_elevation_navd88", "beach_elevation_navd88", "easting_utm19", "northing_utm19"])
                for u_, v_, e_, n_ in zip(U[vis], V[vis], ec, nc):
                    w.writerow(["f", "c2", "2026-10-07T16:00:00Z", 1791388800, f"{u_:.2f}", f"{v_:.2f}", "0.5", "0.5",
                                f"{e_:.3f}" if np.isfinite(e_) else "", f"{n_:.3f}" if np.isfinite(n_) else ""])
            before = g.read_bytes()
            err0 = np.hypot(ec - E0[vis], nc - N0[vis])
            if d is None:
                good = max(abs(x) for x in turn) < 0.1 and before == g.read_bytes()
                say(f"  turn {turn[0]:+.2f}/{turn[1]:+.2f}/{turn[2]:+.2f} deg: not corrected ({'; '.join(why)}); "
                    f"{row.get('inliers')} inliers; the uncorrected lines lie {np.nanmedian(err0):.2f} m (median) off "
                    f"-> {'ok' if good else 'FAIL (a planted turn was not corrected)'}")
                ok &= good
                continue
            regeorectify(g, "c2", io, {"2026-10-07": corrected_eo(eo, d)})
            back = list(csv.DictReader(open(g, newline="")))
            e1 = np.array([_num(r["easting_utm19"]) if r["easting_utm19"] else np.nan for r in back])
            n1 = np.array([_num(r["northing_utm19"]) if r["northing_utm19"] else np.nan for r in back])
            err1 = np.hypot(e1 - E0[vis], n1 - N0[vis])
            derr = max(abs(a - b) for a, b in zip(d, turn))
            good = derr < 0.02 and np.nanmax(err1) < 0.5 and np.isfinite(err1).mean() > 0.95
            say(f"  turn {turn[0]:+.2f}/{turn[1]:+.2f}/{turn[2]:+.2f} deg -> measured {d[0]:+.3f}/{d[1]:+.3f}/"
                f"{d[2]:+.3f} ({row.get('inliers')} inliers, turn_sigma {row.get('turn_sigma')}; error {derr:.3f} "
                f"deg); waterline points off by {np.nanmedian(err0):.2f} m median ({np.nanmax(err0):.2f} max) with "
                f"the calibration, {np.nanmedian(err1):.3f} m ({np.nanmax(err1):.3f} max) corrected "
                f"-> {'ok' if good else 'FAIL'}")
            ok &= bool(good)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    say("PASS" if ok else "FAIL")
    return 0 if ok else 1


# ---------------------------------------------------------------------
# 3. The live log
# ---------------------------------------------------------------------

def eo_day(eo_file):
    """The day in a calibration's file name (CACO05_c1_20251113_EO-CV.yaml -> 2025-11-13), or None."""
    m = re.search(r"_(\d{8})_", Path(str(eo_file)).name)
    return f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}" if m else None


def eo_station(eo_file):
    """The station ID a calibration's file name starts with (CACO05_...), or None."""
    m = re.match(r"^([A-Z]+\d+)_", Path(str(eo_file)).name)
    return m.group(1) if m else None


def archive_frames(image_dir, cam, station=None):
    """{UTC day: [(epoch, Path), ...] by time} of a folder's <cam> timex photos (the cron's archive/images_timex,
    flat), of `station` only when given (the station ID in the name, detect_original_view.station_of; a name
    without one is kept)."""
    from detect_original_view import station_of
    out = {}
    for p in Path(image_dir).glob(f"*.{cam}.timex.jpg"):
        m = FRAME_EPOCH.match(p.name)
        if not m:
            continue
        st = station_of(p.name)
        if station and st and st != station:
            continue
        e = int(m.group(1))
        out.setdefault(datetime.fromtimestamp(e, tz=timezone.utc).strftime("%Y-%m-%d"), []).append((e, p))
    for v in out.values():
        v.sort()
    return out


def _evenly(items, n):
    """Up to n of items (in order), spread evenly over them (first, middle, last)."""
    if len(items) <= n:
        return list(items)
    if n <= 0:
        return []
    return [items[i] for i in sorted(set(np.linspace(0, len(items) - 1, n).round().astype(int).tolist()))]


def spread_frames(frames, n, hours):
    """Up to n of a day's frames inside the UTC hours (h0, h1), spread evenly over the day (first, middle, last)."""
    h0, h1 = hours
    inside = [(e, p) for e, p in frames if h0 <= tod_of(e) / 60.0 <= h1]
    return _evenly(inside, n)


def same_eo(meta_path, eo, key="eo"):
    """Was the reference whose .json this is taken at this EO? (key: the .json's EO to compare; a rolling
    reference's is 'anchor_eo', the calibration its chain started from, its 'eo' being its own pointing)"""
    try:
        meta = json.loads(Path(meta_path).read_text())
        return bool(np.allclose(np.asarray(meta.get(key), float), eo, rtol=0, atol=1e-9))
    except (OSError, ValueError, TypeError):
        return False


# --- references by time of day, and a bank that grows from passing frames ---------------------------------------
#
# The light, not the camera, decides whether two frames match: in winter the low sun moves the bluff's shadow across
# the beach through the day, so frames hours apart share few features (CACO-05, 10 Dec 2026: 15:00 -> 18:00 UTC of
# one day, 2 and 6 inliers), while frames at the SAME time of day weeks apart still match (c2 15 Nov -> 10 Dec 17:00
# -> 18:00 UTC: 77). So each frame is matched against the references nearest its own UTC time of day, and the
# frames of a day are chosen at the times of day the references were taken.
#
# TOD_WINDOW_MIN: a frame within this of a reference's time of day is 'at' it. 45 min holds the frame of the same
# half-hour and its neighbours (the archive's timex are every 30 min): the sun's azimuth moves ~11 deg in 45 min,
# a quarter of the 3 h (~45 deg) over which December frames of one day stopped matching, while October frames 2.5 h
# apart still matched (631/965 inliers): the shadows are long only in winter. TOD_REACH_MIN: a frame further than
# that but within 90 min of a reference (the next hour's slot) may still match it on a day of soft light, and is
# tried as the day's last frame so the bank can spread to the hours it lacks.
TOD_WINDOW_MIN = 45.0
TOD_REACH_MIN = 90.0
TOD_BUCKET_MIN = 15.0          # time-of-day gaps closer than this rank as equal (then the closest date first)
REFS_PER_FRAME = 3             # the references a frame is matched against at most (a few s each on the NUC)
# The rolling bank (log_dir/pointing_daily_reference/<cam>/rolling/<chain>/): at most one reference per camera and UTC
# hour (its slot) in use, superseded only by a newer frame that passes, and only once it is ROLLING_REFRESH_DAYS old (or
# by a shallower one): a chain grows one link per refresh, not per day (the error cap then binds), and a week of
# season is well inside what same-time frames bridge (c2: 25 days, 15 Nov -> 10 Dec). The chain's caps: a frame
# measured through a reference whose chain would then be deeper than ROLLING_MAX_DEPTH links, or whose accumulated
# 1-sigma turn error would exceed ROLLING_MAX_SIGMA_DEG, gives its reading but is not added.
ROLLING_REFRESH_DAYS = 7
ROLLING_MAX_DEPTH = 30
ROLLING_MAX_SIGMA_DEG = 0.05
# A link's 1-sigma error is at least LINK_FLOOR_DEG for its inlier count: the formal error (rotation_se_deg, from the
# inliers' own scatter: 0.0003-0.02 deg) leaves out what a change of light between two frames does to where the
# features sit, which the planted rotations against ANOTHER day measured (survey_products.py MATCH_ERR_DEG: the
# largest error <= 0.101 deg at 40-59 inliers, 29 trials; <= 0.094 at 60-99, 41; <= 0.060 at 100-199, 11). Taking
# each band's largest error as ~2.5 sigma (the largest of a few dozen trials, each of three angles), the floors are
# 0.040, 0.038 and 0.024 deg; 200 inliers or more were not studied and keep the 100-199 floor. So the chain cap binds
# as the error it means: at 0.05 deg, 4 links of 100+ inliers (0.048), 1 of fewer.
LINK_FLOOR_DEG = ((60, 0.040), (100, 0.038), (None, 0.024))
# A frame read through a ROLLING reference is ADDED to the bank only when its match cannot be dirt on the window that
# the reference shares (a drop or a salt film that stays for days is in last week's frame too, and matches at zero
# turn from it): turn_sigma ROLLING_ADMIT_SIGMA or more (dirt-only consensus read 0.5-4.3 in every synthetic trial
# here, Oct and Dec 2026; real matches of different days 4.9-18.5), or the same frame read within MATCH_ERR_DEG through
# a second reference of ANOTHER capture day that passes the gates on its own (two independent dirt passes: ~0.25%).
# Its READING needs the gates only, as before.
ROLLING_ADMIT_SIGMA = 8.0
CORROBORATE_MAX = 2            # further references tried at most to corroborate a frame read through a rolling one


def link_floor_deg(inliers):
    """The least 1-sigma error (deg) of one link with this many inliers (LINK_FLOOR_DEG)."""
    n = int(inliers or 0)
    for top, v in LINK_FLOOR_DEG:
        if top is None or n < top:
            return v
    return LINK_FLOOR_DEG[-1][1]


def tod_of(epoch):
    """An epoch's UTC time of day, in minutes (to the minute, as the frames' names and --utc-hours)."""
    t = datetime.fromtimestamp(epoch, tz=timezone.utc)
    return t.hour * 60.0 + t.minute


def tod_gap(a, b):
    """Minutes between two times of day (around midnight too); 720 (the most there is) when either is unknown."""
    if a is None or b is None:
        return 720.0
    g = abs(float(a) - float(b)) % 1440.0
    return min(g, 1440.0 - g)


def day_gap(a, b):
    try:
        return abs((datetime.strptime(a, "%Y-%m-%d") - datetime.strptime(b, "%Y-%m-%d")).days)
    except (TypeError, ValueError):
        return 10 ** 6


def anchor_entries(paths):
    """The anchor references (pointing_check's bank at this calibration, else the log's own: depth 0, no error of
    their own: the changes are measured from them) as bank entries."""
    out = []
    for p in paths:
        m = FRAME_EPOCH.match(Path(p).name)
        e = int(m.group(1)) if m else None
        out.append({"path": Path(p), "name": Path(p).name, "kind": "anchor", "depth": 0, "sigma_deg": 0.0,
                    "tod": tod_of(e) if e else None,
                    "day": datetime.fromtimestamp(e, tz=timezone.utc).strftime("%Y-%m-%d") if e else None})
    return out


def chain_id(eo, anchors):
    """A rolling chain's name: the calibration's angles and the anchor frames it started from. A new calibration,
    or a change of the anchors (the owner adds a frame to pointing_check's bank: its pointing is the calibration's by
    the owner's word, which the old chain's need not agree with), starts a new chain in a folder of its own."""
    key = json.dumps({"eo": [round(float(x), 9) for x in np.asarray(eo, float)],
                      "anchors": sorted(Path(a).name for a in anchors)}, sort_keys=True)
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def rolling_dir(log_dir, cam, chain=None):
    """The rolling bank of a camera (log_dir/pointing_daily_reference/<cam>/rolling/), one folder per chain."""
    d = Path(log_dir) / "pointing_daily_reference" / cam / "rolling"
    return d / chain if chain else d


def rolling_entries(rdir, eo, anchors=None):
    """Every rolling reference of a chain (its folder rdir), the ones a newer frame superseded too (kept: a day
    measured again reads through the references it had the first time, bank_as_of), as bank entries; only those
    whose 'anchor_eo' is this calibration and whose 'anchors' are these anchor frames (when given), never one of a
    BLIND date."""
    import survey_products as sp
    want = sorted(Path(a).name for a in anchors) if anchors is not None else None
    out = []
    for j in sorted(Path(rdir).glob("*.json")):
        img = j.with_suffix(".jpg")
        if not img.exists() or not same_eo(j, eo, "anchor_eo"):
            continue
        try:
            meta = json.loads(j.read_text())
            r = meta["rolling"]
            if want is not None and sorted(meta.get("anchors") or []) != want:
                continue
            ent = {"path": img, "name": img.name, "kind": "rolling", "depth": int(r["depth"]),
                   "sigma_deg": float(r["sigma_deg"]), "tod": float(r["tod_min"]), "day": str(r["day"]),
                   "slot": int(r["slot"]), "inliers": int(r.get("inliers") or 0)}
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if ent["day"] not in sp.BLIND_DATES:
            out.append(ent)
    return out


def slot_current(refs, slot, day):
    """The rolling reference a slot held when `day` was measured in date order: its newest one of an EARLIER day
    (of one day, the smaller accumulated error), or None."""
    held = [r for r in refs if r["kind"] == "rolling" and r.get("slot") == slot and (r.get("day") or "") < day]
    return max(held, key=lambda r: (r["day"], -r["sigma_deg"], r["name"])) if held else None


def bank_as_of(refs, day):
    """The references a day is measured against: the anchors, and of each hour's rolling references the one it held
    before that day (slot_current). Never a reference of that day or later: a range measured again reads as it did
    the first time, in date order, whatever the bank gained since."""
    slots = sorted({r["slot"] for r in refs if r["kind"] == "rolling"})
    cur = [slot_current(refs, s, day) for s in slots]
    return [r for r in refs if r["kind"] != "rolling"] + [r for r in cur if r is not None]


def choose_frames(frames, n, hours, refs, day):
    """
    Up to n of a day's frames inside the UTC hours, chosen where the references are: first the frame nearest each
    reference's time of day (within TOD_WINDOW_MIN; the references in order of that gap), then the other frames
    within TOD_WINDOW_MIN spread evenly over them, and the last one (n >= 2) a frame further than that but within
    TOD_REACH_MIN, nearest a reference (on even days the earlier of a tie, on odd days the later: the bank grows both
    ways), so the bank can reach the hours it lacks. A day with no frame near any reference: spread_frames (the
    frames spread over the hours, as before). -> [(epoch, Path, why chosen)] by time.
    """
    h0, h1 = hours
    inside = [(e, p) for e, p in frames if h0 <= tod_of(e) / 60.0 <= h1]
    if n <= 0 or not inside:
        return []
    tods = [r["tod"] for r in refs if r.get("tod") is not None]
    gap = {e: min([tod_gap(tod_of(e), t) for t in tods] or [720.0]) for e, _ in inside}
    at = [(e, p) for e, p in inside if gap[e] <= TOD_WINDOW_MIN]
    near = [(e, p) for e, p in inside if TOD_WINDOW_MIN < gap[e] <= TOD_REACH_MIN]
    if not at and not near:
        return [(e, p, "spread over the hours (no reference near this time of day)")
                for e, p in spread_frames(frames, n, hours)]
    m = n - 1 if (at and near and n >= 2) else n
    nearest = set()
    for t in set(tods):
        g = min(((tod_gap(tod_of(e), t), e) for e, _ in at), default=None)
        if g is not None and g[0] <= TOD_WINDOW_MIN:
            nearest.add(g[1])
    first = set(_evenly(sorted(nearest), m))          # more references than picks: spread over them
    rest = [(e, p) for e, p in at if e not in first]
    picks = [(e, p, "at a reference's time of day (the nearest frame)") for e, p in at if e in first]
    picks += [(e, p, "at a reference's time of day") for e, p in _evenly(rest, m - len(first))]
    odd = datetime.strptime(day, "%Y-%m-%d").toordinal() % 2 if day else 0
    near = sorted(near, key=lambda ep: (gap[ep[0]], -ep[0] if odd else ep[0]))
    picks += [(e, p, "next to a reference's time of day (where the bank may grow)") for e, p in near[:n - len(picks)]]
    return sorted(picks, key=lambda x: x[0])


def _cand_key(t, day):
    return lambda r: (int(tod_gap(t, r.get("tod")) // TOD_BUCKET_MIN), day_gap(day, r.get("day")), r["depth"],
                      r["name"])


def candidates(epoch, frame_name, day, refs, k=REFS_PER_FRAME):
    """The references a frame is matched against, in order: nearest its UTC time of day (to TOD_BUCKET_MIN), then
    the closest date, then the shallowest; at most k. Never itself (a frame already in the bank, measured again),
    nor a rolling reference of its own day or a later one (the same light and pointing: a match within its own
    noise; and a day measured again reads as it did, bank_as_of)."""
    t = tod_of(epoch)
    ok = [r for r in refs if r["name"] != frame_name and (r["kind"] == "anchor" or (r.get("day") or "") < day)]
    return sorted(ok, key=_cand_key(t, day))[:max(int(k), 1)]


def corroborators(epoch, frame_name, day, refs, used, tried, k=CORROBORATE_MAX):
    """References that can confirm a frame read through the rolling reference `used`: of ANOTHER capture day (its
    dirt is not that frame's), not tried yet, of an earlier day (or an anchor), nearest the frame's time of day
    first; superseded rolling references count (refs: the whole chain). At most k."""
    t = tod_of(epoch)
    ok = [r for r in refs if r["name"] != frame_name and r["name"] not in tried and r.get("day") != used.get("day")
          and (r["kind"] == "anchor" or (r.get("day") or "") < day)
          and tod_gap(t, r.get("tod")) <= TOD_REACH_MIN]
    return sorted(ok, key=_cand_key(t, day))[:max(int(k), 0)]


def frame_record(m, probe, ref_eo, eo):
    """
    survey_products.feature_record of a match against a reference that may be a rolling one, with its turn made
    ABSOLUTE: from the calibration eo, not from the reference (a rolling reference's own pointing, ref_eo, is the
    calibration turned by what its chain measured; the change from it plus its own change from the calibration is
    the change from the calibration, exactly, as the CIRN angles add). The runner-up's turn likewise. What stays
    RELATIVE to the reference: turn_sigma (dirt on the window matches at zero turn from the REFERENCE frame, so a
    consensus within its noise of the reference is what the gate must catch) and the 'ambiguous' call (a near-zero
    winner against the reference with a turned runner-up). The record adds d_rel_deg, the change from the
    reference. For an anchor (taken at the calibration) this is feature_record itself.
    """
    import survey_products as sp
    rel = sp.feature_record(m, probe)
    if m is None or m.get("status") == "unmatched":
        return rel
    off = np.degrees(np.asarray(ref_eo, float)[3:6] - np.asarray(eo, float)[3:6])
    off[0] = (off[0] + 180.0) % 360.0 - 180.0
    rel["d_rel_deg"] = [float(rel[k]) for k in ("d_azimuth_deg", "d_tilt_deg", "d_roll_deg")]
    if np.abs(off).max() < 1e-6:
        return rel
    ma = dict(m, d_azimuth=(m["d_azimuth"] + off[0] + 180.0) % 360.0 - 180.0, d_tilt=m["d_tilt"] + off[1],
              d_roll=m["d_roll"] + off[2])
    if m.get("runner_up_d") is not None:
        ma["runner_up_d"] = [float(a + b) for a, b in zip(m["runner_up_d"], off)]
    rec = sp.feature_record(ma, probe)
    if rel["features"] == "ambiguous":
        rec["features"] = "ambiguous"
    elif rec["features"] == "ambiguous":            # a winner that turned from its reference is the scene, not dirt
        rec["features"] = "ok"                      # (an absolute 'ambiguous' is within POINT_WARN_DEG)
    rec["d_rel_deg"] = rel["d_rel_deg"]
    return rec


def _wrap(a):
    a = np.asarray(a, float).copy()
    a[0] = (a[0] + 180.0) % 360.0 - 180.0
    return a


def _match(img, f, ents, p, io, eo, rules, cache):
    """One match of a frame (features f) against the references ents (pointing_check.measure keeps the one with the
    most inliers), its record made absolute (frame_record), its gates, its link error (the formal one and the one
    used: at least link_floor_deg) and, when it passes, its absolute change in full precision."""
    import pointing_check as pc
    refs = []
    for r in ents:
        key = str(r["path"])
        if key not in cache:
            cache[key] = pc.Reference(r["path"])
        refs.append(cache[key])
    m = pc.measure(img, refs, io, min_inliers=rules["min_inliers"], second=True, feat=f)
    i = next((k for k, x in enumerate(refs) if x.path.name == m.get("reference")), 0)
    r, ref = ents[i], refs[i]
    rec = frame_record(m, p, ref.eo, eo)
    d, why = day_correction(rec, rules)
    formal = m.get("rot_se_deg") if m.get("status") != "unmatched" else None
    link = None if formal is None else max(float(formal), link_floor_deg(m.get("inliers")))
    full = None
    if d is not None:
        off = np.degrees(np.asarray(ref.eo, float)[3:6] - np.asarray(eo, float)[3:6])
        full = _wrap(np.array([m["d_azimuth"], m["d_tilt"], m["d_roll"]], float) + off)
    return {"r": r, "m": m, "rec": rec, "d": d, "why": why, "link": link, "formal": formal, "full": full,
            "chain": None if link is None else float(np.hypot(r["sigma_deg"], link))}


def _tried(res, why=None):
    t = {"reference": res["r"]["name"], "kind": res["r"]["kind"], "depth": res["r"]["depth"],
         "inliers": int(_num(res["rec"].get("inliers")) or 0), "passes": res["d"] is not None}
    if why:
        t["for"] = why
    return t


def admission(keep, results, corrob, match, err_deg):
    """
    Whether a frame's kept match (keep, of results) may make it a reference (grow_bank), beyond passing the gates:
    through an anchor, yes; through a rolling reference only with turn_sigma >= ROLLING_ADMIT_SIGMA, or the same
    frame read within err_deg (MATCH_ERR_DEG) in pan, tilt and roll through another reference of ANOTHER capture day
    that passes the gates on its own (already among results, else the corroborators corrob(keep) tried one by one
    with match(ref)). Dirt on the window that the rolling reference shares matches at zero turn from it, and can pass
    the gates when the scene is lost (fog, spray) and the camera has turned: added, it would carry the pre-turn
    pointing forward as the new normal. -> ({"ok": bool, "why": str}, [the further results tried]).
    """
    r = keep["r"]
    ts = _num(keep["rec"].get("turn_sigma")) or 0.0
    if r["kind"] != "rolling":
        return {"ok": True, "why": "read through an anchor"}, []
    if ts >= ROLLING_ADMIT_SIGMA:
        return {"ok": True, "why": f"turn_sigma {ts:.1f} >= {ROLLING_ADMIT_SIGMA:g} from its rolling reference"}, []

    def agrees(o):
        return (o is not keep and o["d"] is not None and o["r"].get("day") != r.get("day")
                and float(np.abs(_wrap(o["full"] - keep["full"])).max()) <= err_deg)
    conf, more = next((o for o in results if agrees(o)), None), []
    if conf is None and corrob is not None:
        for c in corrob(r):
            o = match(c)
            more.append(o)
            if agrees(o):
                conf = o
                break
    if conf is not None:
        return {"ok": True, "why": (f"turn_sigma {ts:.1f} from its rolling reference, confirmed within {err_deg:g} deg "
                                    f"through {conf['r']['name']} ({conf['r']['kind']}, {conf['r'].get('day')})")}, more
    return {"ok": False, "why": (f"turn_sigma {ts:.1f} from its rolling reference, under {ROLLING_ADMIT_SIGMA:g}, and no "
                                 f"reference of another day reads it within {err_deg:g} deg ({len(more)} more tried): "
                                 f"the match may be dirt on the window that reference shares")}, more


def measure_frame(img, p, cands, io, eo, rules, cache, corrob=None, most_inliers=False):
    """
    One frame matched against its candidate references (candidates()) one at a time, its features computed once:
    pointing_check.measure(second=True) and frame_record and the gates (day_correction) for each. The result kept:
    of the matches that pass every gate, the one through the shallowest reference (then the smaller accumulated
    error), the anchor before any rolling reference; with none passing, the most inliers (as measure() keeps over
    a bank). Stops once a match passes and no reference left to try is shallower. A frame kept through a rolling
    reference is then judged for the bank (admission; corrob(ref, names tried) -> further references of other days
    to confirm it). most_inliers (--no-rolling, the behaviour before Dec 2026): one pointing_check.measure over all of cands,
    the most inliers kept, whether it passes or not. -> (the frame's log fields, the absolute change in full
    precision or None, the reference entry kept or None).
    """
    import pointing_check as pc
    import survey_products as sp
    f = pc.features(img)
    tried, results, best, keep = [], [], None, None
    groups = [list(cands)] if most_inliers else [[r] for r in cands]
    for i, g in enumerate(groups):
        if not g:
            continue
        res = _match(img, f, g, p, io, eo, rules, cache)
        results.append(res)
        tried.append(_tried(res))
        if best is None or tried[-1]["inliers"] > (_num(best["rec"].get("inliers")) or 0):
            best = res
        if res["d"] is not None and (keep is None or (res["r"]["depth"], res["chain"] or 0.0)
                                     < (keep["r"]["depth"], keep["chain"] or 0.0)):
            keep = res
        if keep is not None and all(c["depth"] >= keep["r"]["depth"] for c in cands[i + 1:]):
            break
    res = keep or best
    if res is None:
        return {"features": "not measured", "tried": tried}, None, None
    adm = None
    if keep is not None and not most_inliers:
        adm, more = admission(keep, results,
                              (lambda u: corrob(u, {t["reference"] for t in tried})) if corrob is not None else None,
                              lambda c: _match(img, f, [c], p, io, eo, rules, cache), sp.MATCH_ERR_DEG)
        tried += [_tried(o, "corroboration") for o in more]
    rec, r = res["rec"], res["r"]
    fr = {k: rec.get(k) for k in ("features", "inliers", "turn_sigma", "inlier_spread_px", "runner_up_inliers",
                                  "runner_up_d")}
    fr.update(reference=r["name"], reference_kind=r["kind"], tried=tried)
    if rec.get("d_azimuth_deg") not in ("", None):
        fr["d_deg"] = [rec["d_azimuth_deg"], rec["d_tilt_deg"], rec["d_roll_deg"]]
        fr["d_rel_deg"] = rec.get("d_rel_deg")
    if res["link"] is not None:
        fr.update(chain_depth=r["depth"] + 1, link_sigma_deg=round(res["link"], 4),
                  link_sigma_formal_deg=round(res["formal"], 5), chain_sigma_deg=round(res["chain"], 4))
    fr.update(passes=res["d"] is not None, why_not=res["why"])
    if adm is not None:
        fr["admission"] = adm
    return fr, res["full"], (r if res["d"] is not None else None)


def live_references(cam, io, eo, eo_file, frames, args):
    """The reference frame(s) of a camera's log (the order of the module's docstring), made when needed. ->
    (paths, info {kind, frames, text}) or ([], info with 'why' and 'how')."""
    bank = Path(args.bank_dir) / cam
    refs = [p for p in sorted(bank.glob("*.jpg")) if not p.stem.endswith("_mask") and same_eo(p.with_suffix(".json"), eo)]
    if refs:
        return refs, {"kind": "bank", "frames": [p.name for p in refs],
                      "text": f"pointing_check.py's reference bank {bank}, taken at {eo_file}: the changes are against "
                              f"the calibration's pointing as those frames show it"}
    own = Path(args.log_dir) / "pointing_daily_reference" / cam
    have = [p for p in sorted(own.glob("*.jpg")) if not p.stem.endswith("_mask") and same_eo(p.with_suffix(".json"), eo)]
    if have:
        info = json.loads(have[0].with_suffix(".json").read_text()).get("info") or {"kind": "own"}
        if args.reference_day and args.reference_day != info.get("day"):
            print(f"pointing {cam}: --reference-day {args.reference_day} not used: the log keeps its reference "
                  f"{have[0].name} ({info.get('day') or '?'}) at this calibration; to replace it, remove {own} and "
                  f"run again with --reference-day")
        return have[:1], info
    day = args.reference_day or eo_day(eo_file)
    kind = "reference day" if args.reference_day else "calibration day"
    import survey_products as sp
    if day in sp.BLIND_DATES:
        return [], {"kind": None, "why": f"no reference: {day} is a BLIND date (survey_products.py BLIND_DATES): its "
                                         f"frames are never made a reference",
                    "how": "give another --reference-day"}
    cands = (frames.get(day) or []) if day else []
    if not cands:
        what = "--reference-day" if args.reference_day else f"the calibration day of {eo_file}"
        return [], {"kind": None,
                    "why": (f"no reference: no {cam} frame of {day} ({what}) in {args.image_dir}, and no frame in "
                            f"{bank} taken at {eo_file}"),
                    "how": (f"python3 pointing_daily.py --camera {cam} --reference-day <a clear day at the "
                            f"calibration's pointing>, or python3 pointing_check.py --camera {cam} --add-reference "
                            f"<image.jpg> --eo {eo_file} (the hourly monitor in owg.sh then uses it too)")}
    import cv2
    from estimate_eo_rotation import land_mask
    e, src = min(cands, key=lambda ep: abs(datetime.fromtimestamp(ep[0], tz=timezone.utc).hour
                                           + datetime.fromtimestamp(ep[0], tz=timezone.utc).minute / 60.0 - 17))
    img = cv2.imread(str(src))
    if img is None:
        return [], {"kind": None, "why": f"no reference: {src} cannot be read", "how": "give another --reference-day"}
    own.mkdir(parents=True, exist_ok=True)
    dst = own / src.name
    shutil.copy2(str(src), str(dst))
    info = {"kind": kind, "frames": [src.name], "day": day,
            "text": (f"the frame nearest 17:00 UTC of the calibration's own day {day}: the changes are against the "
                     f"calibration's pointing" if kind == "calibration day" else
                     f"the frame nearest 17:00 UTC of {day} (--reference-day), taken as at {eo_file}: the changes are "
                     f"against that day's pointing, not the calibration's"),
            "made_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    dst.with_suffix(".json").write_text(json.dumps({"eo": np.asarray(eo, float).tolist(), "eo_file": str(eo_file),
                                                    "info": info}, indent=1) + "\n")
    cv2.imwrite(str(dst.with_name(dst.stem + "_mask.png")), land_mask(img.shape[:2], io, eo))
    return [dst], info


def measure_day(cam, day, frames, refs, ref_names, io, eo, rules, args, cache=None):
    """
    One camera-day of the log: the frames chosen where the references are (choose_frames; with --no-rolling the
    frames spread over the hours, as before Dec 2026), each matched against the references nearest its time of day
    (candidates, measure_frame: pointing_check.measure, survey_products.feature_record made absolute, the gates of
    day_correction); the day's median turn FROM THE CALIBRATION over the frames that pass, the spread between them
    and the EO a correction would use. refs: bank entries (anchor_entries, rolling_entries: the whole chain, of
    which the day uses what bank_as_of gives it, and its superseded references to confirm a frame for the bank);
    ref_names: the anchors' frames (never measured against themselves). -> (the day's entry, [(frame entry, epoch,
    Path, absolute change, reference entry) of the frames that pass], for grow_bank).
    """
    import cv2
    import survey_products as sp
    cache = {} if cache is None else cache
    hours = tuple(float(x) for x in args.utc_hours.split("-"))
    no_rolling = getattr(args, "no_rolling", False)
    now = refs if no_rolling else bank_as_of(refs, day)
    if no_rolling:
        chosen = [(e, p, "spread over the hours (--no-rolling)") for e, p in spread_frames(frames, args.frames, hours)]
    else:
        chosen = choose_frames(frames, args.frames, hours, now, day)
    ent = {"checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "frames_in_day": len(frames),
           "frames": []}
    passing = []
    for e, p, chosen_why in chosen:
        fr = {"frame": p.name, "time_utc": datetime.fromtimestamp(e, tz=timezone.utc).strftime("%H:%M"),
              "chosen": chosen_why}
        if p.name in ref_names:
            fr.update(passes=False, why_not=["the reference frame itself"])
            ent["frames"].append(fr)
            continue
        img = cv2.imread(str(p))
        if img is None:
            rec = sp.feature_record(None, p)
            fr.update(features=rec["features"], passes=False, why_not=day_correction(rec, rules)[1])
            ent["frames"].append(fr)
            continue
        if no_rolling:
            out, full, used = measure_frame(img, p, [r for r in refs if r["name"] != p.name], io, eo, rules, cache,
                                            most_inliers=True)
        else:
            cands = candidates(e, p.name, day, now, getattr(args, "refs_per_frame", REFS_PER_FRAME))
            corrob = (lambda u, names, e=e, p=p: corroborators(e, p.name, day, refs, u, names))
            out, full, used = measure_frame(img, p, cands, io, eo, rules, cache, corrob=corrob)
        fr.update(out)
        ent["frames"].append(fr)
        if full is not None:
            passing.append((fr, e, p, full, used))
    ok = [f["d_deg"] for f in ent["frames"] if f.get("passes")]
    ent["frames_passing"] = len(ok)
    if not chosen:
        ent.update(status="no frames", d_deg=None)
        return ent, []
    if not ok:
        why = sorted({w for f in ent["frames"] for w in f.get("why_not") or []})
        ent.update(status="no reading", d_deg=None, why_not=why)
        return ent, []
    a = np.array(ok, float)
    d = [round(float(x), 3) for x in np.median(a, axis=0)]
    turn = max(abs(x) for x in d)
    ent.update(d_deg=d, range_deg=[round(float(x), 3) for x in a.max(axis=0) - a.min(axis=0)],
               status="MOVED" if turn > sp.POINT_FAIL_DEG else "moved" if turn > sp.POINT_WARN_DEG else "ok",
               would_correct_eo_deg=[round(float(x), 4) for x in np.degrees(corrected_eo(eo, d)[3:6])])
    dep = [f["chain_depth"] for f in ent["frames"] if f.get("passes") and "chain_depth" in f]
    sig = [f["chain_sigma_deg"] for f in ent["frames"] if f.get("passes") and "chain_sigma_deg" in f]
    if dep:
        ent.update(chain_depth=[min(dep), max(dep)], chain_sigma_deg=round(max(sig), 4))
    return ent, passing


def grow_bank(cam, day, ent, passing, refs, rdir, io, eo, eo_file, args, anchors=()):
    """
    The rolling bank's rules, after a day is measured: a frame that passed every gate becomes the reference of its
    UTC hour (its slot) when
      * the day reads 'ok' (a day that reads 'moved' or 'MOVED' adds nothing: a turned camera must not become the
        new normal silently), and the frame itself is within POINT_WARN_DEG of the calibration in pan, tilt and
        roll (the anchors' own turn from it is none);
      * its chain stays within the caps: depth (its reference's + 1) <= --max-chain-depth and accumulated 1-sigma
        error (each link at least link_floor_deg) <= --max-chain-sigma (deg);
      * read through a rolling reference, its match cannot be dirt that reference shares (the frame's 'admission':
        turn_sigma >= ROLLING_ADMIT_SIGMA, or confirmed through a reference of another day);
      * the slot holds no reference of this day or a later one (a day measured again never displaces what the bank
        learnt after it), and its reference before this day (slot_current) is none, or --refresh-days old or more,
        or deeper; and the frame has 2 x MATCH_INLIERS inliers or more, or no fewer than that reference had (a hazy
        frame does not displace a crisp one);
      * it is not of a BLIND date (survey_products.BLIND_DATES).
    Of several frames of one slot, the one with the smallest accumulated error (then the most inliers). Its .json
    holds its ABSOLUTE pointing ('eo': the calibration turned by the measured change, which pointing_check.Reference
    matches from), the calibration and the anchor frames its chain started from ('anchor_eo', 'anchors'), its time,
    chain depth and accumulated error; a land mask is written with it. The reference it supersedes is KEPT (a day
    measured again reads through it: bank_as_of; ~1 MB a frame). refs (bank entries) is updated in place.
    -> {"added": [...], "replaced": [...], "not_added": [{frame, why}]} for the day's entry (empty: nothing passed).
    """
    import cv2
    import survey_products as sp
    from estimate_eo_rotation import land_mask
    out = {"added": [], "replaced": [], "not_added": []}
    if not passing:
        return out
    if ent.get("status") != "ok":
        out["not_added"] = [{"frame": fr["frame"], "why": f"the day reads {ent.get('status')}: a turned camera is "
                                                          f"not made a reference"} for fr, *_ in passing]
        return out
    if day in sp.BLIND_DATES:
        out["not_added"] = [{"frame": fr["frame"], "why": "a BLIND date"} for fr, *_ in passing]
        return out
    best = {}
    for fr, e, p, full, used in passing:
        slot = datetime.fromtimestamp(e, tz=timezone.utc).hour
        depth, sig = fr.get("chain_depth"), fr.get("chain_sigma_deg")
        adm = fr.get("admission") or {}
        why = None
        if max(abs(x) for x in full) > sp.POINT_WARN_DEG:
            why = (f"turned {max(abs(x) for x in full):.3f} deg from the calibration, more than "
                   f"{sp.POINT_WARN_DEG:g} (the anchors' turn is none)")
        elif depth is None or sig is None:
            why = "no chain error measured"
        elif depth > args.max_chain_depth:
            why = f"a chain of {depth} links, over the cap of {args.max_chain_depth}"
        elif sig > args.max_chain_sigma:
            why = f"an accumulated 1-sigma error of {sig:.4f} deg, over the cap of {args.max_chain_sigma:g}"
        elif not adm.get("ok"):
            why = adm.get("why") or "not judged for the bank"
        if why:
            out["not_added"].append({"frame": fr["frame"], "why": why})
            continue
        rank = (sig, -int(_num(fr.get("inliers")) or 0))
        if slot not in best or rank < best[slot][0]:
            if slot in best:
                out["not_added"].append({"frame": best[slot][1][0]["frame"], "why": "another frame of its hour kept"})
            best[slot] = (rank, (fr, e, p, full, used))
        else:
            out["not_added"].append({"frame": fr["frame"], "why": "another frame of its hour kept"})
    for slot, (_, (fr, e, p, full, used)) in sorted(best.items()):
        later = [r for r in refs if r["kind"] == "rolling" and r.get("slot") == slot and (r.get("day") or "") >= day]
        if later:
            last = max(later, key=lambda r: (r["day"], r["name"]))
            out["not_added"].append({"frame": fr["frame"], "why": (
                f"its hour ({slot:02d} UTC) holds {last['name']} of {last['day']}, of this day or later: a day measured "
                f"again never displaces it")})
            continue
        old = slot_current(refs, slot, day)
        n_in = int(_num(fr.get("inliers")) or 0)
        if old is not None and not (day_gap(day, old["day"]) >= args.refresh_days or fr["chain_depth"] < old["depth"]):
            out["not_added"].append({"frame": fr["frame"], "why": (
                f"its hour ({slot:02d} UTC) holds {old['name']} of {old['day']} (depth {old['depth']}), replaced by a "
                f"newer frame once {args.refresh_days} days old or by a shallower one")})
            continue
        if old is not None and n_in < 2 * sp.MATCH_INLIERS and n_in < int(old.get("inliers") or 0):
            out["not_added"].append({"frame": fr["frame"], "why": (
                f"{n_in} inliers, under {2 * sp.MATCH_INLIERS} and under the {old.get('inliers')} of its hour's "
                f"reference {old['name']}: a weaker frame does not replace it")})
            continue
        img = cv2.imread(str(p))
        if img is None:
            continue
        rdir.mkdir(parents=True, exist_ok=True)
        dst = rdir / p.name
        shutil.copy2(str(p), str(dst))
        eo_abs = corrected_eo(eo, full)
        meta = {"eo": eo_abs.tolist(), "eo_file": str(eo_file), "anchor_eo": np.asarray(eo, float).tolist(),
                "anchors": sorted(Path(a).name for a in anchors), "chain": rdir.name,
                "what": ("pointing_daily.py's rolling reference: a frame that passed every gate, its pointing the "
                         "calibration turned by the change measured through its chain (log only)"),
                "rolling": {"day": day, "time_utc": fr["time_utc"], "tod_min": tod_of(e), "slot": slot,
                            "depth": fr["chain_depth"], "sigma_deg": fr["chain_sigma_deg"],
                            "link_sigma_deg": fr.get("link_sigma_deg"),
                            "link_sigma_formal_deg": fr.get("link_sigma_formal_deg"),
                            "d_deg": [round(float(x), 4) for x in full],
                            "measured_against": used["name"], "inliers": fr.get("inliers"),
                            "turn_sigma": fr.get("turn_sigma"), "admission": (fr.get("admission") or {}).get("why"),
                            "made_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}}
        dst.with_suffix(".json").write_text(json.dumps(meta, indent=1) + "\n")
        cv2.imwrite(str(dst.with_name(dst.stem + "_mask.png")), land_mask(img.shape[:2], io, eo_abs))
        if old is not None:
            out["replaced"].append({"frame": old["name"], "day": old["day"], "depth": old["depth"],
                                    "kept": "superseded, kept for days measured again"})
        refs[:] = [r for r in refs if r["name"] != dst.name]
        refs.append({"path": dst, "name": dst.name, "kind": "rolling", "depth": fr["chain_depth"],
                     "sigma_deg": fr["chain_sigma_deg"], "tod": tod_of(e), "day": day, "slot": slot, "inliers": n_in})
        out["added"].append({"frame": p.name, "time_utc": fr["time_utc"], "slot_utc": f"{slot:02d}",
                             "depth": fr["chain_depth"], "sigma_deg": fr["chain_sigma_deg"]})
    return out


def load_log(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def save_log(path, log):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(log, indent=1, sort_keys=False) + "\n")
    os.replace(str(tmp), str(path))


def rolling_summary(bank, rdir, args):
    """The log header's account of the rolling bank: its folder, its rules and its references by hour."""
    if getattr(args, "no_rolling", False):
        return {"used": False, "why": "--no-rolling"}
    cur = [r for r in bank_as_of(bank, "9999-12-31") if r["kind"] == "rolling"]
    return {"used": True, "dir": str(rdir), "chain": Path(rdir).name,
            "rules": {"tod_window_min": TOD_WINDOW_MIN, "tod_reach_min": TOD_REACH_MIN,
                      "refs_per_frame": args.refs_per_frame, "refresh_days": args.refresh_days,
                      "max_chain_depth": args.max_chain_depth, "max_chain_sigma_deg": args.max_chain_sigma,
                      "link_floor_deg": [list(x) for x in LINK_FLOOR_DEG], "admit_turn_sigma": ROLLING_ADMIT_SIGMA},
            "references": [{"frame": r["name"], "slot_utc": f"{r['slot']:02d}", "day": r["day"], "depth": r["depth"],
                            "sigma_deg": r["sigma_deg"]}
                           for r in sorted(cur, key=lambda r_: (r_.get("slot", -1), r_["name"]))],
            "superseded": sum(1 for r in bank if r["kind"] == "rolling") - len(cur)}


def day_line(cam, day, ent, eo_name):
    """The cron log's line for one camera-day (never the word WARNING: station_status.py counts those)."""
    n = ent.get("frames_in_day", 0)
    if ent.get("status") == "no frames":
        return (f"pointing {cam} {day}: no frames" + (f" ({n} in the archive that day, none in the UTC hours)" if n else
                                                     " in the archive") + "; log only")
    if ent.get("status") == "no reading":
        return f"pointing {cam} {day}: no reading ({n} frame(s) that day; {'; '.join(ent.get('why_not') or [])}); log only"
    d, rg = ent["d_deg"], ent.get("range_deg") or [0, 0, 0]
    dep = ent.get("chain_depth")
    chain = ""
    if dep and dep[1] > 1:
        chain = (f", through rolling references {dep[0]}-{dep[1]} link(s) from the anchor" if dep[0] != dep[1] else
                 f", through a rolling reference {dep[0]} links from the anchor")
        chain += f" (+-{ent.get('chain_sigma_deg', 0):.3f} deg 1-sigma)"
    bank = ent.get("bank") or {}
    grew = "".join(f"; its {a['time_utc']} frame made the {a['slot_utc']} UTC reference (depth {a['depth']})"
                   for a in bank.get("added") or [])
    return (f"pointing {cam} {day}: {ent['status']} {d[0]:+.3f}/{d[1]:+.3f}/{d[2]:+.3f} deg pan/tilt/roll from the "
            f"anchor ({ent['frames_passing']} of {len(ent['frames'])} frame(s) pass the gates"
            + (f", spread {max(rg):.3f} deg between them" if ent["frames_passing"] > 1 else "") + chain + grew
            + f"); log only: the live products keep {eo_name}")


def take_lock(path, wait, cam):
    """One run per camera's log at a time (a backfill by hand and the cron's call would each rewrite the log and the
    rolling bank): an exclusive lock on log_dir/.pointing_daily_<cam>.lock, held until the process ends. The cron's
    call (wait False) skips the camera when it is held, its days logged by a later run; a run of --days waits. ->
    the open lock file, or None (skipped). Where fcntl is missing (not Linux), no lock."""
    try:
        import fcntl
    except ImportError:
        return True
    f = open(str(path), "a")
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if not wait:
            print(f"pointing {cam}: another pointing_daily.py run holds {path} (a backfill?): skipped; its days are "
                  f"logged by a later run")
            f.close()
            return None
        print(f"pointing {cam}: waiting for {path} (another pointing_daily.py run)")
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    _LOCKS.append(f)
    return f


_LOCKS = []


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--camera", nargs="+", default=["c1", "c2"], choices=["c1", "c2"])
    ap.add_argument("--image-dir", default=str(ARCHIVE / "images_timex"),
                    help="the archived timex photos (default the cron's archive/images_timex)")
    ap.add_argument("--log-dir", default=str(ARCHIVE), help="where pointing_daily_<cam>.json goes (default archive/)")
    ap.add_argument("--bank-dir", default=str(CAL / "pointing"),
                    help="pointing_check.py's reference banks, <dir>/<cam>/ (read only; default calibration/pointing)")
    ap.add_argument("--eo-c1", default=str(LIVE_EO["c1"]), help="c1's live calibration (default the cron's)")
    ap.add_argument("--eo-c2", default=str(LIVE_EO["c2"]), help="c2's live calibration (default the cron's)")
    ap.add_argument("--days", nargs=2, metavar=("FIRST", "LAST"), default=None,
                    help="measure these UTC days (again, if logged); default: the complete days not yet logged")
    ap.add_argument("--lookback-days", type=int, default=7, help="how far back new days are looked for (default 7)")
    ap.add_argument("--max-days", type=int, default=2,
                    help="days measured per camera and run, newest first (default 2: a backlog fills over a few runs)")
    ap.add_argument("--redo-no-reading", action="store_true",
                    help="with --days: the days logged with a reading are kept as logged; they are still measured, "
                         "in date order, so the rolling bank grows through them (as long as the full run)")
    ap.add_argument("--frames", type=int, default=3,
                    help="frames per day (default 3): at the references' times of day, the last one next to them "
                         "where the bank may grow; spread over --utc-hours when no reference is near")
    ap.add_argument("--utc-hours", default="13-20",
                    help="the UTC hours the frames are chosen in (default 13-20: daylight all year)")
    ap.add_argument("--refs-per-frame", type=int, default=REFS_PER_FRAME,
                    help=f"references a frame is matched against at most, nearest its time of day first "
                         f"(default {REFS_PER_FRAME})")
    ap.add_argument("--refresh-days", type=int, default=ROLLING_REFRESH_DAYS,
                    help=f"a rolling reference is replaced by a newer passing frame of its hour once this old "
                         f"(default {ROLLING_REFRESH_DAYS})")
    ap.add_argument("--max-chain-depth", type=int, default=ROLLING_MAX_DEPTH,
                    help=f"no reference is added more than this many links from the anchor (default "
                         f"{ROLLING_MAX_DEPTH})")
    ap.add_argument("--max-chain-sigma", type=float, default=ROLLING_MAX_SIGMA_DEG,
                    help=f"nor one whose accumulated 1-sigma turn error is over this, deg (default "
                         f"{ROLLING_MAX_SIGMA_DEG:g})")
    ap.add_argument("--no-rolling", action="store_true",
                    help="the behaviour before Dec 2026, for comparison: the anchor(s) only, frames spread over the "
                         "hours, no rolling reference used or added; needs a --log-dir of its own (never the live "
                         "log's)")
    ap.add_argument("--reference-day", default=None,
                    help="make the log's own reference from this day's frame nearest 17:00 UTC (when it has none)")
    ap.add_argument("--self-test", action="store_true", help="planted turns recovered (no scipy needed)")
    ap.add_argument("--image", default=None, help="with --self-test: plant the turns on this real c2 frame")
    args = ap.parse_args()
    if args.self_test:
        return self_test(args.image)
    try:
        h0, h1 = (float(x) for x in args.utc_hours.split("-"))
    except ValueError:
        ap.error(f"--utc-hours {args.utc_hours!r}: expected e.g. 13-20")
    if args.redo_no_reading and not args.days:
        ap.error("--redo-no-reading needs --days FIRST LAST")
    if args.no_rolling and Path(args.log_dir).resolve() == ARCHIVE.resolve():
        ap.error(f"--no-rolling is for comparison: give it a --log-dir of its own (e.g. /tmp/pointing_old), not the "
                 f"live log's {ARCHIVE}")
    rules = station_rules()
    today = datetime.now(timezone.utc).date()
    for cam in args.camera:
        eo_path = Path(getattr(args, f"eo_{cam}"))
        io = load_intrinsics(CAL / f"CACO05_{cam}_20240801_IO.yaml")
        eo = load_extrinsics(eo_path)
        log_path = Path(args.log_dir) / f"pointing_daily_{cam}.json"
        Path(args.log_dir).mkdir(parents=True, exist_ok=True)
        lock = take_lock(Path(args.log_dir) / f".pointing_daily_{cam}.lock", wait=bool(args.days), cam=cam)
        if lock is None:
            continue
        log = load_log(log_path) or {}
        frames = archive_frames(args.image_dir, cam, eo_station(eo_path))
        refs, rinfo = live_references(cam, io, eo, eo_path.name, frames, args)
        log.update(camera=cam, what=(
            "pointing_daily.py: each complete UTC day's turn of the camera from the calibration's pointing as its "
            "anchor reference shows it, by matched land features on up to a few archived timex taken at the times of "
            "day of its references, each matched against the references nearest its time of day (the anchor, or a "
            "rolling reference: an earlier frame that passed, whose pointing its chain measured), gated as "
            "survey_products.py --correct-pointing gates a day (the feature gates only); d_deg is pan/tilt/roll (deg) "
            "from the anchor, the median of the frames that pass; chain_depth the links from the anchor and "
            "chain_sigma_deg their accumulated 1-sigma error; would_correct_eo_deg the EO angles a correction would "
            "use. LOG ONLY: the live products are georectified with the calibration below as it is"),
            calibration={"eo_file": eo_path.name, "eo_sha256": hashlib.sha256(eo_path.read_bytes()).hexdigest()[:16]},
            reference=rinfo, rules=rules, applied_live=False)
        log.setdefault("days", {})
        if not refs:
            print(f"pointing {cam}: {rinfo['why']}: nothing measured. To start: {rinfo['how']}")
            Path(args.log_dir).mkdir(parents=True, exist_ok=True)
            save_log(log_path, log)
            continue
        keep = set()
        if args.days:
            a, b = (datetime.strptime(x, "%Y-%m-%d").date() for x in args.days)
            todo = [(a + timedelta(days=k)).isoformat() for k in range((b - a).days + 1)]
            if args.redo_no_reading:
                keep = {d for d in todo if (log["days"].get(d) or {}).get("status") not in (None, "no reading",
                                                                                             "no frames")}
                if args.no_rolling:
                    todo = [d for d in todo if d not in keep]
        else:
            new = [(today - timedelta(days=k)).isoformat() for k in range(1, max(args.lookback_days, 1) + 1)]
            todo = sorted([d for d in new if d not in log["days"]], reverse=True)[:max(args.max_days, 0)]
        rdir = rolling_dir(args.log_dir, cam, chain_id(eo, refs))
        bank = anchor_entries(refs) + ([] if args.no_rolling else rolling_entries(rdir, eo, refs))
        names = set(p.name for p in refs)
        cache = {}
        for day in sorted(todo):
            if not args.no_rolling:                 # the features of references this day cannot use are let go
                now = {str(r["path"]) for r in bank_as_of(bank, day)}
                for k in [k for k in cache if k not in now]:
                    del cache[k]
            ent, passing = measure_day(cam, day, frames.get(day) or [], bank, names, io, eo, rules, args, cache)
            if not args.no_rolling:
                ent["bank"] = grow_bank(cam, day, ent, passing, bank, rdir, io, eo, eo_path.name, args, refs)
            if day in keep:                         # --redo-no-reading: measured for the bank only, kept as logged
                grew = "; ".join(f"its {x['time_utc']} frame made the {x['slot_utc']} UTC reference"
                                 for x in (ent.get("bank") or {}).get("added") or [])
                print(f"pointing {cam} {day}: kept as logged ({log['days'][day].get('status')}; --redo-no-reading), "
                      f"measured for the rolling bank only" + (f": {grew}" if grew else ""))
                log["rolling"] = rolling_summary(bank, rdir, args)
                save_log(log_path, log)
                continue
            # what this day was measured against (the header's calibration and reference are the latest run's; each
            # frame says which reference, anchor or rolling, it was read through)
            ent.update(calibration=dict(log["calibration"]),
                       reference={k: rinfo.get(k) for k in ("kind", "day", "frames")})
            log["days"][day] = ent
            log["days"] = dict(sorted(log["days"].items()))
            log["rolling"] = rolling_summary(bank, rdir, args)
            save_log(log_path, log)
            print(day_line(cam, day, ent, eo_path.name))
        log["rolling"] = rolling_summary(bank, rdir, args)
        save_log(log_path, log)
        if not todo:
            print(f"pointing {cam}: no new complete day to log (the last {args.lookback_days} are in {log_path})"
                  if not args.days else f"pointing {cam}: no day of {args.days[0]} - {args.days[1]} to measure again")
    return 0


if __name__ == "__main__":
    sys.exit(main())
