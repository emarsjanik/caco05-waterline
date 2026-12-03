#!/usr/bin/env python3
"""
Re-detect CACO-05's c2 timex with the c2 search window (detector_c2_window.json)
==================================================================================
By hand on CACO-05 (as argus_user), never from cron. Plain python3 (3.8).

WHY. detector_c2_window.json (docs/VALIDATION.md 2.13) changes only NEW
detections: the cron archives each detection with `cp -pn`, so a frame
detected before the change keeps its old CSV for good. This tool detects
the c2 timex of a range of UTC days again, as the cron detects them now, and
puts the results in archive/processed_timex IN PLACE of the old ones, with
every replaced or removed CSV backed up and a restore.

    python3 redetect_c2.py --from 2026-11-23 --to 2026-12-03 --dry-run
    nohup python3 redetect_c2.py --from 2026-11-23 --to 2026-12-03 --yes > ~/redetect_c2.out 2>&1 &
    python3 redetect_c2.py --downstream STAMP [--dry-run]    after the next cron run (below)
    python3 redetect_c2.py --restore STAMP [--dry-run] [--force]

--to defaults to yesterday (UTC); today is never re-detected (the cron is
still detecting it). STAMP is the backup folder's name
(archive/redetect_backup/<STAMP>/, printed by the run and named in its README).
Without --yes it asks y/N; under nohup (no terminal) give --yes.

WHEN. A run holds the cron's lock (BASE/.timex_cron.lock, flock -n) for the
whole detection: about --sec-per-frame (25 s, docs/VALIDATION.md) per picture,
a few hundred pictures = 2-3 h. A cron run meanwhile would be SKIPPED, and
cleanup.sh (19:45, 21:00) would then delete that afternoon's timex from
ImageProducts before any run archived or detected them. So it is REFUSED
when a waterline cron run (12:30, 19:25, 20:55 local) starts before the
estimated end + 15 min, and before each detector run it checks again at the
rate measured so far, and stops (nothing changed) rather than hold the lock
into a cron run. Start it after the 20:55 run has finished (e.g. 21:15
local: nothing then until 12:30), under nohup (a dropped SSH session would
otherwise stop it; SIGTERM, or SIGHUP without nohup, stops it cleanly: the
scratch folder removed, nothing changed while detecting).

WHAT A RUN DOES (the cron's lock busy = refused):
  1. Every c2 *.timex.jpg of archive/images_timex in the range (by the UTC
     epoch of its name; empty pictures skipped, as the cron skips them),
     day by day and in two detector runs a day, as the cron detects them:
     the half-hourly :00/:30 frames, then the extra :15/:45 frames (two
     sequences, each at 30-min spacing: the temporal blend and the v6.8
     timex bias were tuned so; EXTRA TIMEX in the cron). Each run gets
     the cron's own detector options: --image-suffix timex.jpg
     --timing-mode legacy --profile-json BASE/detector_c2_window.json, its
     source, input, output and debug folders in BASE/work/redetect_<STAMP>/
     (never the cron's processed_timex, input_timex, extra_timex_source or
     debug/), the debug images deleted after each run, the whole folder
     removed at the end. The sequence's previous frame (the same sequence's
     c2 frame at most 35 min, TEMPORAL_MAX_GAP_MINUTES, before the day's
     first) goes into the source folder too, as the blend's previous
     frame, as the cron seeds its extra run; ITS new CSV is never used (a
     frame of the range comes from its own day's run, one outside the
     range is never touched). c1 is never given to the detector.
  2. When every run has finished (a detector that exits non-zero stops the
     tool before anything is changed), per frame of the range:
       replaced  the old c2 CSV moved to the backup, the new one put in
                 (same name), with the OLD file time (so the cron's step-4
                 check and station_status's "detections" age keep telling
                 when the detector last ran);
       added     a frame newly detected: its CSV put in, with the picture's
                 file time;
       removed   a frame the new run discards (dark, no signal, low
                 confidence): its old CSV moved to the backup, so the
                 archive holds what the cron now produces;
       kept      a frame the detector failed on (its ERROR): left as it was.
     A detector that reports more failures than it names ("Failed: N") stops
     it too, before anything is changed.
     Every CSV touched is first copied (times kept) into
     archive/redetect_backup/<STAMP>/processed_timex/, with manifest.csv
     (frame, before, after: the CSV's sha1 or "none", action), README.txt
     (the exact restore command), state.json and redetect.log (the
     detector's output: this tool never writes logs/timex_cron.log). c1
     CSVs and frames outside the range are never touched, nor a frame of a
     blind date (weekly_frames.BLIND_DATES, 2024-10-23: never listed for the
     detector, never opened, not even as a previous frame). Run again on the
     same range: a new backup, the same archive.
  The plan notes c2 detections AFTER the range that are older than
  detector_c2_window.json (made before the window was installed): re-detect
  those days too once they are complete.

WHAT IS REBUILT, AND HOW.
  * By the next cron run, by itself, from the whole archive: contour_points_
    timex.csv (+ _qc, the consistency report and plots), contour_points_
    ground.csv, the 7- and 30-day maps, the whole-archive DEM, the 7-day
    window DEM (+ map, GeoTIFF, and its dated copy for the newest date),
    the newest change map, the current weekly week (its next UTC date's
    daily step), station_status.txt. Nothing to do.
  * Made once and kept, so redone by --downstream STAMP, run AFTER that cron
    run (it refuses while contour_points_ground.csv is older than the
    re-detection), under the cron's lock, everything backed up first into
    the same backup folder:
      - the dated 7-day DEMs archive/dems/dem_<D>_7d_* whose window holds
        a re-detected day (D from --from to --to + 6, before the newest
        date, whose copy the cron re-made), each rebuilt with the cron's
        exact options (--end-date D --series-dir archive/dems, a scratch
        stem, --no-plot), and the change map ending on it (dem_change.py
        --b dem_<D>_7d --rebuild, as the cron runs it; an old change map
        ending on D that it does not write again -- no adequate reference
        now, or another one -- is removed, being backed up);
      - the FINAL weekly frames of the weeks in the range:
        weekly_frames.py rebuild --week <monday> --have-lock (its own backup
        in archive/weekly/rebuilt/, the frozen look kept, the videos
        re-made). An open week is left to the daily step.
    A --downstream that did not finish (a step failed, an error, a signal) is
    run again with the same command: only what is not done is redone, the
    first backups kept.
  * Storm watch event products (events/<id>/: pre/post DEMs, change maps,
    frames) are a record of what was built and emailed: NOT remade. The
    tool prints the read-only storm_watch.py --replay command for a
    side-by-side look. Runup, the optical wave gauge and the pointing log
    do not read the timex detections: unchanged.

--restore STAMP puts the archive back byte for byte (each CSV as it was,
with its time; each added CSV removed), and, when --downstream ran, the
dated DEMs and change maps, and the weekly weeks (weekly_frames.py rebuild
--restore). A CSV changed since the re-detection (not the new one any more)
is a conflict: refused, or with --force saved into the backup folder's
restore_<UTC stamp>/ and replaced. A restore that did not finish (e.g. the
weekly restore refused while another weekly_frames.py run holds its lock) is
not marked restored: the same command again finishes it. The next cron run
then rebuilds the maps, the whole-archive and 7-day DEMs and the newest dated
copy from the restored archive; what the cron made meanwhile from the
re-detected lines (the dated DEMs and change maps of later days, a week that
went final) is rebuilt by --downstream STAMP once more, after that cron run
(its old files kept in dems_after_restore/).

REFUSED (nothing done, exit 2): a waterline_station.conf (CACO-05 only);
no detector_c2_window.json or a detector_c2_window.off (the cron would not
use the window); the cron's lock busy; a waterline cron run due before the
estimated end; TIMING_MODE in the cron not legacy (read as station_status.py
reads it); less than --min-free-gb (2) free.
"""

import argparse
import csv
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
UTC = timezone.utc
CAMERA = "c2"
SUFFIX = ".timex.jpg"
MAX_GAP_S = 2100                      # the detector's TEMPORAL_MAX_GAP_MINUTES (35), as the cron seeds
ARCHIVE_CSV = "archive/processed_timex"
ARCHIVE_IMG = "archive/images_timex"
BACKUP_ROOT = "archive/redetect_backup"
WINDOW_JSON = "detector_c2_window.json"
WINDOW_OFF = "detector_c2_window.off"
STATION_CONF = "waterline_station.conf"
CRON = "waterline_timex_cron.sh"
LOCK = ".timex_cron.lock"
MIN_FREE_GB = 2.0
SEC_PER_FRAME = 25.0                  # the detector's time per photo (docs/VALIDATION.md: 20-25 s); --sec-per-frame
SCHEDULE_MARGIN_S = 900               # the lock is never held within 15 min of a waterline cron run's start
DOWNSTREAM_S_PER_DATE = 180          # a dated DEM and its change map (with its rebuilt reference), roughly
T0 = time.monotonic()
EPOCH_RE = re.compile(r"^([1-9]\d{8,9})\.")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEQ_NAMES = {"half": "half-hourly :00/:30", "extra": "extra :15/:45"}
MANIFEST_FIELDS = ["frame", "before", "after", "action", "sequence", "csv"]

LOG = {"path": None}


def say(msg=""):
    print(msg, flush=True)
    if LOG["path"]:
        with open(str(LOG["path"]), "a") as f:
            f.write(msg + "\n")


def now_utc():
    return datetime.now(UTC)


def stamp_of(t):
    return t.strftime("%Y%m%dT%H%M%SZ")


def iso_z(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch_of(name):
    m = EPOCH_RE.match(name)
    return int(m.group(1)) if m else None


def utc_day(ep):
    return datetime.fromtimestamp(ep, UTC).strftime("%Y-%m-%d")


def sequence_of(ep):
    """'half' for a :00/:30 frame, 'extra' for a :15/:45 one (the cron's two detector runs)."""
    r = ep % 1800
    return "half" if (r < 450 or r >= 1350) else "extra"


def is_c2_timex(name):
    """The cron's camera test (detect_extra_timex: the last dotted field before .timex.jpg)."""
    return name.endswith(SUFFIX) and name[:-len(SUFFIX)].split(".")[-1] == CAMERA


def csv_name(photo_name):
    return photo_name[:-len(".jpg")] + ".csv"      # the detector's <photo stem>.csv


def sha1(path):
    try:
        h = hashlib.sha1()
        with open(str(path), "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
    except FileNotFoundError:
        return "none"


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n")
    os.replace(str(tmp), str(path))


def tool_cmd(base):
    """How to call this tool again, as printed in README.txt and the next steps."""
    me = Path(__file__).resolve()
    cmd = f"python3 {me}"
    if Path(base).resolve() != me.parent:
        cmd += f" --base {base}"
    return cmd


def confirm(args, question):
    if args.yes:
        return True
    try:
        ans = input(f"{question} [y/N] ")
    except EOFError:
        ans = ""
    return ans.strip().lower() in ("y", "yes")


class Stopped(Exception):
    """SIGTERM (or SIGHUP, unless ignored as under nohup): stop as after an error, cleaning up."""


def _stopped(signum, frame):
    raise Stopped(f"stopped by signal {signum}")


@contextmanager
def stop_on_signals():
    old = {}
    for s in (signal.SIGTERM, signal.SIGHUP):
        cur = signal.getsignal(s)
        if s == signal.SIGHUP and cur == signal.SIG_IGN:
            continue                                 # nohup: a hang-up stays ignored
        old[s] = cur
        signal.signal(s, _stopped)
    try:
        yield
    finally:
        for s, h in old.items():
            signal.signal(s, h)


@contextmanager
def signals_held():
    """SIGTERM/SIGHUP/SIGINT held back (delivered at the end) while the archive is being changed."""
    sigs = {signal.SIGTERM, signal.SIGHUP, signal.SIGINT}
    signal.pthread_sigmask(signal.SIG_BLOCK, sigs)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, sigs)


def blind_dates(args=None):
    sys.path.insert(0, str(HERE))
    import weekly_frames
    return tuple(weekly_frames.BLIND_DATES) + tuple(getattr(args, "test_blind_date", None) or ())


def is_blind(name, ep, dates):
    """A frame of a blind date (its UTC day, or any name form of it, weekly_frames.blind_forms): never listed
    for the detector, never opened, its CSV never touched."""
    sys.path.insert(0, str(HERE))
    import weekly_frames
    if ep is not None and utc_day(ep) in dates:
        return True
    low = name.lower()
    for d in dates:
        forms, rx = weekly_frames.blind_forms(d)
        if any(f.lower() in low for f in forms) or rx.search(name):
            return True
    return False


# --------------------------------------------------------------------------------------------
# the cron's schedule: the lock is never held when a waterline cron run is due
# --------------------------------------------------------------------------------------------

def local_now(args):
    """The NUC's local time (the crontab's); --now-local (tests) plus the time this tool has run."""
    if getattr(args, "now_local", None):
        return datetime.fromisoformat(args.now_local) + timedelta(seconds=time.monotonic() - T0)
    return datetime.now()


def cron_runs_due(seconds, now_local):
    """The waterline cron runs (12:30, 19:25, 20:55 local) starting within `seconds` of now_local."""
    return [h for h in sw_mod().station_jobs_due(seconds, now_local) if "waterline_timex_cron" in h]


def hm(secs):
    secs = int(round(secs))
    return f"{secs // 3600} h {secs % 3600 // 60:02d} min" if secs >= 3600 else f"{max(secs // 60, 1)} min"


def schedule_clash(args, n_frames, rate):
    """'' when n_frames at `rate` s a frame (+ SCHEDULE_MARGIN_S) end before the next waterline cron run, else why
    not: a cron run meanwhile would be SKIPPED, and cleanup.sh (19:45, 21:00) would then delete that afternoon's
    timex from ImageProducts before any run archived or detected them."""
    secs = n_frames * rate
    now = local_now(args)
    hits = cron_runs_due(secs + SCHEDULE_MARGIN_S, now)
    if not hits:
        return ""
    return (f"{n_frames} frame(s) at {rate:.0f} s a frame take about {hm(secs)}, so the cron's lock would still be "
            f"held (or held within {SCHEDULE_MARGIN_S // 60} min) at the waterline cron run of {', '.join(hits)} "
            f"local (now {now:%H:%M} local): that run would be SKIPPED and cleanup.sh would then delete its timex "
            "unarchived. Start after the 20:55 run has finished (e.g. 21:15 local; nothing runs then until 12:30), "
            "or re-detect fewer days at a time (--to)")


# --------------------------------------------------------------------------------------------
# the cron's lock and the refusals
# --------------------------------------------------------------------------------------------

def take_lock(base):
    """The cron's lock (flock -n on BASE/.timex_cron.lock, as `exec 9>$LOCK; flock -n 9`). -> file or None."""
    try:
        f = open(str(Path(base) / LOCK), "a")
    except OSError:
        return None
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def release(f):
    if f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        finally:
            f.close()


def lock_free(base):
    f = take_lock(base)
    release(f)
    return f is not None


def cron_timing_mode(base):
    """TIMING_MODE as the cron's readers read it (station_status.cron_timing_mode)."""
    sys.path.insert(0, str(HERE))
    import station_status
    return station_status.cron_timing_mode(base)


def common_refusals(base):
    out = []
    if (base / STATION_CONF).exists():
        out.append(f"{STATION_CONF} exists: this tool is for CACO-05 only (another station's cron does not "
                   "use detector_c2_window.json)")
    return out


def redetect_refusals(base, min_free_gb):
    out = common_refusals(base)
    if not (base / WINDOW_JSON).is_file():
        out.append(f"no {WINDOW_JSON}: the cron does not use the c2 window, so there is nothing to re-detect with")
    if (base / WINDOW_OFF).exists():
        out.append(f"{WINDOW_OFF} exists: the c2 window is switched off in the cron (remove that file first, or "
                   "do not re-detect)")
    if not (base / CRON).is_file():
        out.append(f"no {CRON}: its TIMING_MODE cannot be checked")
    else:
        mode = cron_timing_mode(base)
        if mode != "legacy":
            out.append(f"TIMING_MODE={mode} in {CRON}: this tool re-detects the legacy archive only")
    if not (base / ARCHIVE_IMG).is_dir():
        out.append(f"no {ARCHIVE_IMG}")
    if not (base / ARCHIVE_CSV).is_dir():
        out.append(f"no {ARCHIVE_CSV}")
    try:
        free = shutil.disk_usage(str(base)).free / 1e9
        if free < min_free_gb:
            out.append(f"only {free:.2f} GB free on {base} (at least {min_free_gb:g} GB: the detector's input copies "
                       "and debug images of a day, ~8 MB a frame, before they are deleted)")
    except OSError as exc:
        out.append(f"free space of {base} unknown ({exc})")
    return out


# --------------------------------------------------------------------------------------------
# the plan: the frames, day by day, sequence by sequence
# --------------------------------------------------------------------------------------------

def list_c2_photos(base, blind=(), skipped=None):
    """[(epoch, name, size)] of every c2 timex in archive/images_timex with a leading epoch, by epoch. A picture of a
    blind date is left out before anything else (not even stat'ed), its name counted in `skipped`."""
    out = []
    with os.scandir(str(base / ARCHIVE_IMG)) as it:
        for e in it:
            if not is_c2_timex(e.name):
                continue
            ep = epoch_of(e.name)
            if ep is None:
                continue
            if blind and is_blind(e.name, ep, blind):
                if skipped is not None:
                    skipped.append(e.name)
                continue
            try:
                if not e.is_file():
                    continue
                size = e.stat().st_size
            except OSError:
                continue
            out.append((ep, e.name, size))
    out.sort()
    return out


def day_bounds(d_from, d_to):
    t0 = int(datetime.strptime(d_from, "%Y-%m-%d").replace(tzinfo=UTC).timestamp())
    t1 = int(datetime.strptime(d_to, "%Y-%m-%d").replace(tzinfo=UTC).timestamp()) + 86400
    return t0, t1


def make_plan(base, d_from, d_to, blind=()):
    """The runs (one per UTC day and sequence, with the blend's previous frame), the empty pictures, the c2 CSVs of
    the range with no picture (left as they are). A blind date's frames are never part of it (nor a previous
    frame), and their CSVs never touched."""
    t0, t1 = day_bounds(d_from, d_to)
    skipped = []
    photos = list_c2_photos(base, blind, skipped)
    n_blind = sum(1 for n in skipped if t0 <= (epoch_of(n) or 0) < t1)
    by_seq = {"half": [], "extra": []}
    for ep, name, size in photos:
        if size > 0:
            by_seq[sequence_of(ep)].append((ep, name))
    runs, empty, frames = [], [], []
    for ep, name, size in photos:
        if t0 <= ep < t1 and size == 0:
            empty.append(name)
    days = sorted({utc_day(ep) for ep, name, size in photos if t0 <= ep < t1 and size > 0})
    for d in days:
        for seq in ("half", "extra"):
            todo = [(ep, n) for ep, n in by_seq[seq] if utc_day(ep) == d and t0 <= ep < t1]
            if not todo:
                continue
            e0 = todo[0][0]
            prev = [(ep, n) for ep, n in by_seq[seq] if e0 - MAX_GAP_S <= ep < e0]
            pred = prev[-1][1] if prev else None
            runs.append({"day": d, "seq": seq, "photos": [n for _, n in todo], "pred": pred})
            frames += [(n, seq) for _, n in todo]
    # c2 CSVs of the range in the archive whose picture is not there (or empty): never touched
    have = {csv_name(n) for n, _ in frames} | {csv_name(n) for n in empty}
    orphans = []
    with os.scandir(str(base / ARCHIVE_CSV)) as it:
        for e in it:
            n = e.name
            if not n.endswith(".timex.csv") or n[:-len(".timex.csv")].split(".")[-1] != CAMERA:
                continue
            ep = epoch_of(n)
            if ep is not None and t0 <= ep < t1 and n not in have and not (blind and is_blind(n, ep, blind)):
                orphans.append(n)
    return {"from": d_from, "to": d_to, "runs": runs, "frames": frames, "empty": sorted(empty),
            "orphans": sorted(orphans), "blind": n_blind, "blind_dates": list(blind),
            "n_detect": len(frames) + sum(1 for r in runs if r["pred"])}


def detected_before_window(base, d_to):
    """c2 CSVs of the archive AFTER the range whose file time (the detector's, cp -p) is older than
    detector_c2_window.json's: detected before the window was installed. -> (count, first day, last day)."""
    try:
        w_t = (base / WINDOW_JSON).stat().st_mtime
    except OSError:
        return 0, None, None
    t1 = day_bounds(d_to, d_to)[1]
    days_ = []
    with os.scandir(str(base / ARCHIVE_CSV)) as it:
        for e in it:
            n = e.name
            if not n.endswith(".timex.csv") or n[:-len(".timex.csv")].split(".")[-1] != CAMERA:
                continue
            ep = epoch_of(n)
            if ep is None or ep < t1:
                continue
            try:
                if e.stat().st_mtime < w_t:
                    days_.append(utc_day(ep))
            except OSError:
                continue
    return (len(days_), min(days_), max(days_)) if days_ else (0, None, None)


def print_plan(base, pl):
    arch = base / ARCHIVE_CSV
    n_old = sum(1 for n, _ in pl["frames"] if (arch / csv_name(n)).exists())
    say(f"c2 re-detection with {WINDOW_JSON}: UTC days {pl['from']}..{pl['to']}")
    say(f"  {len(pl['frames'])} c2 timex in {ARCHIVE_IMG} "
        f"({sum(1 for _, s in pl['frames'] if s == 'half')} half-hourly :00/:30, "
        f"{sum(1 for _, s in pl['frames'] if s == 'extra')} extra :15/:45), "
        f"{n_old} with a c2 CSV in {ARCHIVE_CSV} now")
    for r in pl["runs"]:
        say(f"  {r['day']}  {SEQ_NAMES[r['seq']]:<20} {len(r['photos']):3d} frame(s)"
            + (f"; the blend's previous frame: {r['pred']} (its CSV not replaced by this run)" if r["pred"] else
               "; no previous frame within 35 min (the first frame unblended, as in the cron)"))
    if pl["empty"]:
        say(f"  {len(pl['empty'])} empty picture(s) (0 bytes) skipped, as the cron skips them; their CSVs, if any, "
            f"left as they are (e.g. {pl['empty'][0]})")
    if pl["orphans"]:
        say(f"  {len(pl['orphans'])} c2 CSV(s) of the range with no picture in {ARCHIVE_IMG}: left as they are "
            f"(e.g. {pl['orphans'][0]})")
    if pl.get("blind"):
        say(f"  {pl['blind']} picture(s) of a blind date ({', '.join(pl['blind_dates'])}) left out: never given to "
            "the detector, never opened, their CSVs left as they are")
    n, a, b = detected_before_window(base, pl["to"])
    if n:
        say(f"  NOTE: {n} c2 detection(s) of UTC days {a}..{b}, after this range, were made before {WINDOW_JSON} was "
            f"installed (older file times): they keep the old line. Re-detect those days too once they are complete "
            f"(--from {a} --to {b}; a range may not reach today, UTC)")


# --------------------------------------------------------------------------------------------
# the detector
# --------------------------------------------------------------------------------------------

def place(src, dst):
    """Hard link, else copy (times kept): the detector only reads it."""
    try:
        os.link(str(src), str(dst))
    except OSError:
        shutil.copy2(str(src), str(dst))


def failed_names(output):
    """Pictures the detector failed on: its 'ERROR' line, then the picture's path. -> (names, reported count)."""
    lines = output.splitlines()
    names = set()
    for i, ln in enumerate(lines[:-1]):
        if ln.strip() == "ERROR":
            p = lines[i + 1].strip()
            if p.endswith(SUFFIX):
                names.add(Path(p).name)
    m = re.findall(r"^Failed\s*:\s*(\d+)\s*$", output, re.M)
    return names, (int(m[-1]) if m else None)


def run_detector(base, work, run, staging):
    """One detector run (one UTC day, one sequence) in work/run/; the new CSVs of the day's frames (never the
    previous frame's) into staging. -> (rc, set of frames the detector failed on, message)."""
    rdir = work / "run"
    shutil.rmtree(str(rdir), ignore_errors=True)
    src, inp, out, dbg = rdir / "source", rdir / "input", rdir / "output", rdir / "debug"
    for d in (src, inp, out, dbg):
        d.mkdir(parents=True)
    img = base / ARCHIVE_IMG
    for n in ([run["pred"]] if run["pred"] else []) + run["photos"]:
        place(img / n, src / n)
    cmd = [sys.executable, str(base / "waterline_detector_v5.py"),
           "--image-suffix", "timex.jpg",
           "--timing-mode", "legacy",
           "--source-dir", str(src),
           "--input-dir", str(inp),
           "--output-dir", str(out),
           "--debug-dir", str(dbg),
           "--profile-json", str(base / WINDOW_JSON)]
    env = dict(os.environ, TIMING_MODE="legacy")
    say(f"--- {run['day']} {SEQ_NAMES[run['seq']]}: {len(run['photos'])} frame(s)"
        + (f" + previous frame {run['pred']}" if run["pred"] else ""))
    try:
        p = subprocess.run(cmd, cwd=str(base), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, errors="replace")
        rc, output = p.returncode, p.stdout
    except OSError as exc:
        rc, output = 127, f"could not start the detector: {exc}"
    if LOG["path"]:
        with open(str(LOG["path"]), "a") as f:
            f.write(output if output.endswith("\n") else output + "\n")
    shutil.rmtree(str(dbg), ignore_errors=True)            # the debug images, as we go
    shutil.rmtree(str(inp), ignore_errors=True)            # the detector's own copies
    if rc != 0:
        return rc, set(), f"the detector exited {rc}"
    names, reported = failed_names(output)
    if reported is not None and reported > len(names):
        return 1, set(), (f"the detector reports {reported} failed picture(s) but names {len(names)}: which CSVs "
                          "to keep cannot be told")
    want = {csv_name(n) for n in run["photos"]}
    for f in out.glob("*.csv"):
        if f.name in want:
            shutil.copy2(str(f), str(staging / f.name))
    shutil.rmtree(str(rdir), ignore_errors=True)
    return 0, names & set(run["photos"]), ""


# --------------------------------------------------------------------------------------------
# the re-detection
# --------------------------------------------------------------------------------------------

def new_backup_dir(base, t):
    root = base / BACKUP_ROOT
    root.mkdir(parents=True, exist_ok=True)
    s = stamp_of(t)
    k = 1
    while (root / s).exists():
        k += 1
        s = f"{stamp_of(t)}_{k}"
    (root / s).mkdir()
    return s, root / s


def readme_text(base, stamp, st):
    c = st["counts"]
    tc = tool_cmd(base)
    return (f"c2 re-detection with {WINDOW_JSON} (redetect_c2.py), {stamp}\n"
            f"UTC days {st['from']}..{st['to']}; made {st['made_utc']}\n"
            f"frames {c['frames']}: replaced {c['replaced']} (of which unchanged {c['unchanged']}), "
            f"added {c['added']}, removed {c['removed']}, kept on a detector error {c['kept']}\n\n"
            "processed_timex/  every CSV this run replaced or removed, as it was (file times kept)\n"
            "manifest.csv      frame, before, after (the CSV's sha1; none = no CSV), action, sequence, csv\n"
            "redetect.log      what the tool and the detector printed\n"
            "state.json        the record (and, after --downstream, what it rebuilt and backed up in dems/)\n\n"
            "NEXT, after the next cron run has re-made contour_points_ground.csv (the maps, DEMs and the current\n"
            "week are re-made by that run by itself):\n"
            f"    {tc} --downstream {stamp} --dry-run\n"
            f"    {tc} --downstream {stamp}\n\n"
            "TO UNDO (the archive back byte for byte, and what --downstream rebuilt):\n"
            f"    {tc} --restore {stamp} --dry-run\n"
            f"    {tc} --restore {stamp}\n")


def cmd_redetect(args, base):
    t = now_utc()
    today = t.strftime("%Y-%m-%d")
    d_to = args.to or (t - timedelta(days=1)).strftime("%Y-%m-%d")
    for k, v in (("--from", args.d_from), ("--to", d_to)):
        if not DATE_RE.match(v or ""):
            say(f"REFUSED: {k} {v!r}: not a date YYYY-MM-DD")
            return 2
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            say(f"REFUSED: {k} {v!r}: not a date YYYY-MM-DD")
            return 2
    if args.d_from > d_to:
        say(f"REFUSED: --from {args.d_from} is after --to {d_to}")
        return 2
    if d_to >= today:
        say(f"REFUSED: --to {d_to}: only complete UTC days (through {(t - timedelta(days=1)):%Y-%m-%d}); the cron "
            "is still detecting today")
        return 2
    bad = redetect_refusals(base, args.min_free_gb)
    if bad:
        for b in bad:
            say(f"REFUSED: {b}")
        say("nothing done")
        return 2
    blind = blind_dates(args)
    pl = make_plan(base, args.d_from, d_to, blind)
    print_plan(base, pl)
    if not pl["runs"]:
        say("no c2 timex in the range: nothing to do")
        return 0
    spf = args.sec_per_frame
    say(f"  about {hm(pl['n_detect'] * spf)} of detection ({pl['n_detect']} picture(s), the previous frames "
        f"included, at {spf:g} s a frame: --sec-per-frame), the cron's lock held all that time")
    if args.dry_run:
        say("")
        say(f"DRY RUN: nothing changed. A run would detect these {len(pl['frames'])} frame(s) in "
            f"{len(pl['runs'])} detector run(s) (scratch folders in work/redetect_<STAMP>/), then replace, add or "
            f"remove their c2 CSVs in {ARCHIVE_CSV} as the new detections say, every old CSV backed up first in "
            f"{BACKUP_ROOT}/<STAMP>/ (restore: --restore <STAMP>). Which frames are replaced, added or removed only "
            "the detector can tell.")
        say("Then: the next cron run rebuilds the maps and DEMs; --downstream <STAMP> after it redoes the dated "
            "DEMs, change maps and final weekly frames of the range.")
        why = schedule_clash(args, pl["n_detect"], spf)
        if why:
            say(f"NOTE: a run now would be refused: {why}")
        if not lock_free(base):
            say(f"NOTE: the cron's lock ({LOCK}) is busy right now: a run now would be refused")
        return 0
    if not confirm(args, f"Re-detect {len(pl['frames'])} c2 frame(s) and replace their CSVs (backed up)?"):
        say("nothing done")
        return 1
    why = schedule_clash(args, pl["n_detect"], spf)
    if why:
        say(f"REFUSED: {why}")
        say("nothing done")
        return 2
    lockf = take_lock(base)
    if lockf is None:
        say(f"REFUSED: the cron's lock ({LOCK}) is busy (a cron run or another tool): nothing done; try again later")
        return 2
    try:
        with stop_on_signals():
            return redetect_locked(args, base, t, d_to, blind)
    except (Exception, KeyboardInterrupt) as exc:
        say(f"ERROR: {type(exc).__name__}: {exc}")
        st = RUN.get("st")
        bdir, stamp = RUN.get("bdir"), RUN.get("stamp")
        if st is None or st.get("status") == "detecting":
            if st is not None:
                st.update(status="aborted", aborted=f"{type(exc).__name__}: {exc}")
                write_json(bdir / "state.json", st)
            say(f"STOPPED before any CSV was changed: nothing in {ARCHIVE_CSV} changed"
                + (f" (record: {bdir.relative_to(base)})" if bdir else ""))
        elif st.get("status") == "backed_up":
            say(f"STOPPED while replacing CSVs: every CSV touched is in {bdir.relative_to(base)}; undo with "
                f"{tool_cmd(base)} --restore {stamp}")
        else:
            say(f"stopped after the CSVs were replaced ({bdir.relative_to(base)}); undo with "
                f"{tool_cmd(base)} --restore {stamp}")
        return 1
    finally:
        work = RUN.get("work")
        if work is not None:
            shutil.rmtree(str(work), ignore_errors=True)
            try:
                (base / "work").rmdir()            # only if empty
            except OSError:
                pass
        release(lockf)
        LOG["path"] = None
        RUN.clear()


RUN = {}                                           # the run under way: its state, folder, stamp, scratch folder


def redetect_locked(args, base, t, d_to, blind):
    """The re-detection proper, under the cron's lock."""
    pl = make_plan(base, args.d_from, d_to, blind)    # again, under the lock
    stamp, bdir = new_backup_dir(base, t)
    RUN.update(stamp=stamp, bdir=bdir)
    LOG["path"] = bdir / "redetect.log"
    say(f"backup folder: {bdir.relative_to(base)}  (lock {LOCK} held)")
    st = {"tool": "redetect_c2.py", "stamp": stamp, "from": args.d_from, "to": d_to, "made_utc": iso_z(t),
          "base": str(base), "status": "detecting", "profile_json": WINDOW_JSON}
    RUN["st"] = st
    write_json(bdir / "state.json", st)
    work = base / "work" / f"redetect_{stamp}"
    RUN["work"] = work
    staging = work / "new"
    staging.mkdir(parents=True)
    failed = set()
    left = pl["n_detect"]
    t_det, n_det = time.monotonic(), 0
    for r in pl["runs"]:
        # the schedule again, at the rate measured so far: never hold the lock into a cron run
        rate = max(args.sec_per_frame, (time.monotonic() - t_det) / n_det) if n_det else args.sec_per_frame
        why = schedule_clash(args, left, rate)
        if why:
            st.update(status="aborted", aborted=f"{r['day']} {r['seq']}: the cron's schedule")
            write_json(bdir / "state.json", st)
            say(f"STOPPED before {r['day']} {SEQ_NAMES[r['seq']]}: {why}. Nothing in {ARCHIVE_CSV} changed; the "
                "lock released")
            return 1
        k = len(r["photos"]) + (1 if r["pred"] else 0)
        rc, bad, why = run_detector(base, work, r, staging)
        n_det += k
        left -= k
        if rc != 0:
            st["status"] = "aborted"
            st["aborted"] = f"{r['day']} {r['seq']}: {why}"
            write_json(bdir / "state.json", st)
            say(f"ERROR: {r['day']} {SEQ_NAMES[r['seq']]}: {why} (see {LOG['path'].relative_to(base)}): STOPPED, "
                f"nothing in {ARCHIVE_CSV} changed")
            return 1
        failed |= bad
    # what each frame becomes
    arch, img = base / ARCHIVE_CSV, base / ARCHIVE_IMG
    rows = []
    for name, seq in pl["frames"]:
        c = csv_name(name)
        before, after_new = sha1(arch / c), sha1(staging / c)
        if name in failed:
            if before != "none":
                rows.append({"frame": name, "before": before, "after": before, "action": "kept", "sequence": seq,
                             "csv": c})
            continue
        if before == "none" and after_new == "none":
            continue
        action = ("added" if before == "none" else "removed" if after_new == "none" else
                  "unchanged" if before == after_new else "replaced")
        rows.append({"frame": name, "before": before, "after": after_new, "action": action, "sequence": seq,
                     "csv": c})
    with signals_held():
        # 1. the backup (copies, times kept), checked, and the manifest -- before anything changes
        bk = bdir / "processed_timex"
        bk.mkdir()
        for r in rows:
            if r["before"] != "none" and r["action"] != "kept":
                shutil.copy2(str(arch / r["csv"]), str(bk / r["csv"]))
                if sha1(bk / r["csv"]) != r["before"]:
                    raise RuntimeError(f"backup of {r['csv']} does not match the archive's copy")
        with open(str(bdir / "manifest.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
            w.writeheader()
            w.writerows(rows)
        counts = {k: sum(1 for r in rows if r["action"] == k) for k in ("replaced", "unchanged", "added", "removed",
                                                                         "kept")}
        counts["replaced"] += counts["unchanged"]
        counts["frames"] = len(pl["frames"])
        st.update(status="backed_up", counts=counts, failed=sorted(failed), empty=pl["empty"], orphans=pl["orphans"])
        write_json(bdir / "state.json", st)
        (bdir / "README.txt").write_text(readme_text(base, stamp, st))
        # 2. into the archive: each new CSV written beside its name and renamed over it (atomic), the old time kept
        for r in rows:
            dst = arch / r["csv"]
            if r["action"] in ("replaced", "unchanged", "added"):
                old = os.stat(str(dst)) if r["action"] != "added" else os.stat(str(img / r["frame"]))
                tmp = arch / f".{r['csv']}.redetect.tmp"
                shutil.copyfile(str(staging / r["csv"]), str(tmp))
                os.utime(str(tmp), ns=(old.st_atime_ns, old.st_mtime_ns))
                os.replace(str(tmp), str(dst))
            elif r["action"] == "removed":
                os.unlink(str(dst))
        st.update(status="applied", replaced_utc=iso_z(now_utc()), replaced_epoch=now_utc().timestamp())
        write_json(bdir / "state.json", st)
    say("")
    say(f"done: {counts['frames']} c2 frame(s) re-detected: {counts['replaced']} CSV(s) replaced "
        f"({counts['unchanged']} came out the same), {counts['added']} added, {counts['removed']} removed "
        f"(discarded by the new run), {counts['kept']} kept (the detector failed on them; see the log)")
    say(f"backup, manifest, README and log: {bdir}")
    next_steps(base, stamp)
    return 0


def next_steps(base, stamp):
    tc = tool_cmd(base)
    say("")
    say("NEXT:")
    say("  * the next cron run rebuilds, by itself, from the whole archive: contour_points_timex(_qc).csv,")
    say("    contour_points_ground.csv, the 7/30-day maps, the whole-archive and 7-day DEMs (map, GeoTIFF, the")
    say("    newest dated copy), the newest change map, the current weekly week (next UTC date), station status;")
    say("  * after that run, the products made once (dated DEMs and change maps of the range, final weekly frames):")
    say(f"      {tc} --downstream {stamp} --dry-run")
    say(f"      {tc} --downstream {stamp}")
    say("  * undo:")
    say(f"      {tc} --restore {stamp} --dry-run")


# --------------------------------------------------------------------------------------------
# downstream: the products made once
# --------------------------------------------------------------------------------------------

def load_backup(base, stamp):
    if not stamp or "/" in stamp or stamp.startswith("."):
        return None, None, f"{stamp!r}: give the backup folder's name (archive/redetect_backup/<STAMP>)"
    bdir = base / BACKUP_ROOT / stamp
    st = read_json(bdir / "state.json")
    if not isinstance(st, dict) or st.get("tool") != "redetect_c2.py":
        return None, None, f"{bdir.relative_to(base)}: no redetect_c2.py backup there"
    return bdir, st, ""


def sw_mod():
    sys.path.insert(0, str(HERE))
    import storm_watch
    return storm_watch


def cron_var(base, name, default):
    try:
        v = sw_mod().var_lines((base / CRON).read_text(errors="replace")).get(name)
    except OSError:
        v = None
    v = v[0] if v else default
    return v.replace("${BASE}", str(base)).replace("$BASE", str(base))


def dem_files(series, d, n):
    """The dated copy of D and the change maps ending on it."""
    out = sorted(series.glob(f"dem_{d}_{n}d_*"))
    out += sorted(series.glob(f"change_*_to_{d}_{n}d[._]*"))      # _diff.asc, _sig.asc, .png
    return [p for p in out if p.is_file()]


def mondays(d_from, d_to):
    a = datetime.strptime(d_from, "%Y-%m-%d").date()
    b = datetime.strptime(d_to, "%Y-%m-%d").date()
    m = a - timedelta(days=a.weekday())
    out = []
    while m <= b:
        out.append(m.isoformat())
        m += timedelta(days=7)
    return out


def made_since(paths, epoch):
    for p in paths:
        try:
            if p.stat().st_mtime > epoch:
                return True
        except OSError:
            pass
    return False


def downstream_plan(base, st, mode="redetect"):
    """mode 'redetect': every dated DEM whose window holds a re-detected day (but the newest); 'restore' (after a
    --restore): those of them still made from the re-detected lines (newer than the re-detection: the cron's own
    dated copies of the days after --downstream ran, and those --downstream left)."""
    sw = sw_mod()
    cron, notes = sw.cron_settings(base)
    n = int(cron["DEM_WINDOW_DAYS"])
    ground = Path(cron["GROUND"])
    series = Path(cron_var(base, "DEM_SERIES", "$BASE/archive/dems"))
    stem = Path(cron_var(base, "DEM_STEM", "$BASE/dem_intertidal"))
    info = read_json(Path(f"{stem}_{n}day_info.json"), {}) or {}
    end = info.get("window_end") or ""
    try:
        with open(str(ground), newline="", errors="replace") as f:
            head = next(csv.reader(f), [])
    except OSError:
        head = []
    has_hs = "offshore_hs_m" in head
    last = (datetime.strptime(st["to"], "%Y-%m-%d") + timedelta(days=n - 1)).strftime("%Y-%m-%d")
    dates = sorted({p.name.split("_")[1] for p in series.glob(f"dem_*_{n}d_dem.asc")
                    if DATE_RE.match(p.name.split("_")[1])})
    dates = [d for d in dates if st["from"] <= d <= last and (not end or d < end)]
    if mode == "restore":
        since = float(st.get("replaced_epoch") or
                      datetime.strptime(st["made_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp())
        dates = [d for d in dates if made_since(dem_files(series, d, n), since)]
    wst = read_json(base / "archive/weekly/state.json", {}) or {}
    weeks = {m: (wst.get("weeks") or {}).get(m) for m in mondays(st["from"], st["to"])}
    args = sw.dem_args(cron, has_hs)
    change_args = [a for a in args if a != "--day-block-se"]
    return {"n": n, "ground": ground, "series": series, "end": end, "dates": dates, "weeks": weeks,
            "dem_args": args, "change_args": change_args, "lod": bool(cron.get("DEM_DAY_BLOCK_LOD")),
            "notes": notes, "weekly": (base / "archive/weekly/state.json").exists()}


def storm_note(base, st, stamp):
    a = (datetime.strptime(st["from"], "%Y-%m-%d") - timedelta(days=3)).strftime("%Y-%m-%d")
    say("  * storm watch: the event products already made (events/<id>/: pre/post DEMs, change maps, frames) are")
    say("    a record of what was built and emailed: NOT remade (products made from now on use the new lines).")
    say("    For a side-by-side look (read-only, its own folder, no email, no fetch), away from the cron's times:")
    say(f"      python3 {base}/storm_watch.py --replay {a} {now_utc():%Y-%m-%d} --out-dir "
        f"{base}/work/storm_replay_{stamp}")


def date_done(r):
    return r.get("dem_rc") == 4 or (r.get("dem_rc") == 0 and r.get("change_rc") == 0)


def cmd_downstream(args, base):
    """After the next cron run: rebuild what is made once (dated DEMs, change maps, final weeks). Once per
    re-detection (mode 'redetect'), and once more after a --restore (mode 'restore': from the restored archive).
    A run that did not finish (a step failed, an error, a signal) is run again with the same command: only what
    is not done yet is redone, and the backups of the first attempt are kept."""
    bad = common_refusals(base)
    bdir, st, why = load_backup(base, args.downstream)
    mode = key = None
    if why:
        bad.append(why)
    elif st.get("restore_partial"):
        bad.append(f"{args.downstream}: a --restore of it did not finish: run --restore {args.downstream} again first")
    elif st.get("status") == "applied":
        mode, key, since, sub = "redetect", "downstream", st.get("replaced_epoch"), "dems"
    elif st.get("status") == "restored":
        mode, key, since, sub = "restore", "downstream_after_restore", st.get("restored_epoch"), "dems_after_restore"
    else:
        bad.append(f"{args.downstream}: its re-detection is {st.get('status')}, not applied: nothing to rebuild")
    if mode and (st.get(key) or {}).get("complete"):
        bad.append(f"{args.downstream}: --downstream already ran{' after the restore' if mode == 'restore' else ''} "
                   f"({st[key].get('done_utc')})" + ("; restore it first to run it again" if mode == "redetect"
                                                       else ""))
    if bad:
        for b in bad:
            say(f"REFUSED: {b}")
        return 2
    prev = st.get(key) or {}
    dp = downstream_plan(base, st, mode)
    n = dp["n"]
    # an unfinished earlier attempt: its dates not done are redone even if no longer in the plan
    for d, r in sorted((prev.get("dems") or {}).items()):
        if not date_done(r) and d not in dp["dates"]:
            dp["dates"].append(d)
    dp["dates"].sort()
    todo_dates = [d for d in dp["dates"] if not date_done((prev.get("dems") or {}).get(d) or {})]
    try:
        g_mtime = dp["ground"].stat().st_mtime
    except OSError:
        g_mtime = None
    if g_mtime is None or g_mtime <= float(since or 0):
        what = "re-detection" if mode == "redetect" else "restore"
        say(f"REFUSED: {dp['ground'].name} has not been re-made since the {what} "
            f"({st.get('replaced_utc') if mode == 'redetect' else st.get('restored_utc')}): wait for the next cron "
            "run (12:30, 19:25 or 20:55 local), then run this again")
        return 2
    for n_ in dp["notes"]:
        say(f"NOTE: {n_}")
    say(f"downstream of the c2 re-detection {args.downstream} (UTC days {st['from']}..{st['to']})"
        + (" AFTER ITS RESTORE: the products still made from the re-detected lines, rebuilt from the restored archive"
           if mode == "restore" else "") + ":")
    if prev:
        say(f"  an earlier attempt ({prev.get('done_utc')}) did not finish: only what it did not do is redone")
    say(f"  dated {n}-day DEMs (+ the change map ending on each) to rebuild from the re-made "
        f"{dp['ground'].name}: {', '.join(todo_dates) or 'none'}")
    if dp["end"]:
        say(f"  ({dp['end']}, the newest, was re-made by the cron run itself)")
    say(f"  dem_from_contours.py options: {' '.join(dp['dem_args'])} --last-days {n} --end-date D --series-dir "
        f"{dp['series']} --no-plot (the cron's; a scratch stem in work/)")
    final = [m for m, s_ in dp["weeks"].items() if s_ in ("final", "empty")]
    weekly_todo = bool(final) and not prev.get("weekly_done")
    if not dp["weekly"]:
        say("  weekly frames: not set up (no archive/weekly/state.json): nothing to do")
    for m, s_ in dp["weeks"].items():
        if s_ in ("final", "empty"):
            say(f"  weekly week {m}: {s_}: " + ("rebuilt if its rows changed" if weekly_todo else "done already")
                + f" (weekly_frames.py rebuild --week {m} --have-lock)")
        elif dp["weekly"]:
            say(f"  weekly week {m}: {s_ or 'not built'}: left to the cron's daily step (next UTC date; now: "
                f"python3 {base}/weekly_frames.py daily --base {base} --force)")
    if args.dry_run:
        storm_note(base, st, args.downstream)
        say("DRY RUN: nothing changed")
        if not lock_free(base):
            say(f"NOTE: the cron's lock ({LOCK}) is busy right now: a run now would be refused")
        return 0
    if not todo_dates and not weekly_todo:
        if prev:
            prev["complete"] = True
            write_json(bdir / "state.json", st)
        say("nothing made once to redo")
        storm_note(base, st, args.downstream)
        return 0
    if not confirm(args, "Rebuild these (old files backed up first)?"):
        say("nothing done")
        return 1
    hits = cron_runs_due(SCHEDULE_MARGIN_S + DOWNSTREAM_S_PER_DATE * len(todo_dates) + (600 if weekly_todo else 0),
                         local_now(args))
    if hits:
        say(f"REFUSED: a waterline cron run is due ({', '.join(hits)} local): nothing done; run this after it")
        return 2
    lockf = take_lock(base)
    if lockf is None:
        say(f"REFUSED: the cron's lock ({LOCK}) is busy: nothing done; try again later")
        return 2
    LOG["path"] = bdir / "redetect.log"
    work = base / "work" / f"redetect_{args.downstream}_downstream"
    rec = prev or {"dems": {}, "weekly": [], "weekly_rc": None, "mode": mode}
    rec.update(done_utc=iso_z(now_utc()), complete=False)
    rec.pop("error", None)
    st[key] = rec
    dbk = bdir / sub
    series = dp["series"]
    try:
        with stop_on_signals():
            say(f"=== --downstream{' (after the restore)' if mode == 'restore' else ''} {iso_z(now_utc())} ===")
            dbk.mkdir(exist_ok=True)
            for d in todo_dates:
                if d in rec["dems"]:
                    continue                              # backed up by the earlier attempt: keep that backup
                before = {}
                for p in dem_files(series, d, n):
                    shutil.copy2(str(p), str(dbk / p.name))
                    before[p.name] = sha1(p)
                rec["dems"][d] = {"before": before}
            write_json(bdir / "state.json", st)             # recorded before anything changes
            work.mkdir(parents=True, exist_ok=True)
            for d in todo_dates:
                r = rec["dems"][d]
                r.pop("dem_rc", None)
                r.pop("change_rc", None)
                try:
                    rebuild_date(base, dp, d, r, work)
                finally:
                    r["after"] = {p.name: sha1(p) for p in dem_files(series, d, n)}
                    write_json(bdir / "state.json", st)
            if weekly_todo:
                rb = base / "archive/weekly/rebuilt"
                old = set(os.listdir(str(rb))) if rb.is_dir() else set()
                cmd = [sys.executable, str(base / "weekly_frames.py"), "rebuild", "--base", str(base)]
                for m in final:
                    cmd += ["--week", m]
                try:
                    rc = run_logged(cmd + ["--have-lock"], base)
                finally:
                    new = sorted(set(os.listdir(str(rb))) - old) if rb.is_dir() else []
                    rec["weekly"] = (rec.get("weekly") or []) + [f"archive/weekly/rebuilt/{x}" for x in new]
                    write_json(bdir / "state.json", st)
                rec["weekly_rc"] = rc
                rec["weekly_done"] = rc == 0
                say(f"  weekly frames rebuild: exit {rc}; backups: {', '.join(rec['weekly']) or 'none (rows unchanged?)'}")
            rec["complete"] = all(date_done(r) for r in rec["dems"].values()) and (not final or
                                                                                     bool(rec.get("weekly_done")))
            write_json(bdir / "state.json", st)
    except (Exception, KeyboardInterrupt) as exc:
        rec.update(complete=False, error=f"{type(exc).__name__}: {exc}")
        write_json(bdir / "state.json", st)
        say(f"ERROR: {type(exc).__name__}: {exc}")
        say(f"--downstream did not finish: run the same command again ({tool_cmd(base)} --downstream "
            f"{args.downstream}) to redo what is not done, or undo with --restore {args.downstream}")
        return 1
    finally:
        shutil.rmtree(str(work), ignore_errors=True)
        try:
            (base / "work").rmdir()
        except OSError:
            pass
        release(lockf)
        LOG["path"] = None
    if rec["complete"]:
        say(f"downstream done; old files in {dbk.relative_to(base)} (and the weekly backups above); undo with "
            f"--restore {args.downstream}" if mode == "redetect" else
            f"downstream after the restore done; the files it replaced are in {dbk.relative_to(base)}")
    else:
        LOG["path"] = bdir / "redetect.log"
        say(f"downstream NOT finished (WARNINGs above; see {bdir.relative_to(base)}/redetect.log): run the same "
            f"command again once the cause is fixed: only what is not done is redone")
        LOG["path"] = None
    storm_note(base, st, args.downstream)
    return 0 if rec["complete"] else 1


def rebuild_date(base, dp, d, r, work):
    """The dated DEM of D and the change map ending on it. A change map ending on D that dem_change.py did not write
    (no adequate reference now, a degenerate DEM, or another reference) would keep the old lines: it is removed
    (it is in the backup)."""
    n, series = dp["n"], dp["series"]
    cmd = [sys.executable, str(base / "dem_from_contours.py"), str(dp["ground"]), str(work / "win")] \
        + dp["dem_args"] + ["--last-days", str(n), "--end-date", d, "--series-dir", str(series), "--no-plot"]
    rc = run_logged(cmd, base)
    r["dem_rc"] = rc
    if rc == 4:
        say(f"  dem_{d}_{n}d: no points in its window now (exit 4): the old copy left as it was")
        return
    if rc != 0:
        say(f"  WARNING: dem_{d}_{n}d: dem_from_contours.py exit {rc} (see the log): the old copy left")
        return
    old_maps = {p.name: p.stat().st_mtime_ns for p in sorted(series.glob(f"change_*_to_{d}_{n}d[._]*"))
                if p.is_file()}
    cc = [sys.executable, str(base / "dem_change.py"), "--series", str(series), "--days", str(n),
          "--b", str(series / f"dem_{d}_{n}d")] + (["--day-block-lod"] if dp["lod"] else []) \
        + ["--rebuild", str(dp["ground"]), "--"] + dp["change_args"]
    r["change_rc"] = run_logged(cc, base)
    if r["change_rc"] != 0:
        say(f"  WARNING: dem_{d}_{n}d rebuilt; change map: dem_change.py exit {r['change_rc']} (see the log)")
        return
    stale = []
    for name, mt in old_maps.items():
        p = series / name
        try:
            if p.stat().st_mtime_ns == mt and name in (r.get("before") or {}):
                p.unlink()
                stale.append(name)
        except OSError:
            pass
    written = sorted(p.name for p in series.glob(f"change_*_to_{d}_{n}d[._]*") if p.is_file())
    say(f"  dem_{d}_{n}d rebuilt; change map: {', '.join(written) or 'none made now (see the log)'}"
        + (f"; {len(stale)} old change file(s) not re-made, removed (backed up): {', '.join(stale)}" if stale else ""))


def run_logged(cmd, base):
    """A step of --downstream, its output into the backup folder's log. -> exit code."""
    say("$ " + " ".join(str(c) for c in cmd))
    try:
        p = subprocess.run([str(c) for c in cmd], cwd=str(base), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, errors="replace", env=dict(os.environ, TIMING_MODE="legacy"))
        out, rc = p.stdout, p.returncode
    except OSError as exc:
        out, rc = str(exc), 127
    if LOG["path"]:
        with open(str(LOG["path"]), "a") as f:
            f.write(out if out.endswith("\n") else out + "\n")
    return rc


# --------------------------------------------------------------------------------------------
# restore
# --------------------------------------------------------------------------------------------

def cmd_restore(args, base):
    bad = common_refusals(base)
    bdir, st, why = load_backup(base, args.restore)
    if why:
        bad.append(why)
    elif st.get("status") == "restored":
        bad.append(f"{args.restore}: restored already ({st.get('restored_utc')})")
    elif st.get("status") not in ("backed_up", "applied"):
        bad.append(f"{args.restore}: its re-detection is {st.get('status')}: nothing in the archive was changed")
    if bad:
        for b in bad:
            say(f"REFUSED: {b}")
        return 2
    arch, bk = base / ARCHIVE_CSV, bdir / "processed_timex"
    with open(str(bdir / "manifest.csv"), newline="") as f:
        rows = list(csv.DictReader(f))
    todo, done, conflicts = [], 0, []
    for r in rows:
        if r["before"] == r["after"] and r["action"] == "kept":
            continue
        cur = sha1(arch / r["csv"])
        if cur == r["before"] and (r["before"] == "none" or
                                   os.stat(str(arch / r["csv"])).st_mtime_ns ==
                                   os.stat(str(bk / r["csv"])).st_mtime_ns):
            done += 1
        elif cur == r["after"]:
            todo.append(r)
        else:
            conflicts.append(r)
    ds = st.get("downstream") or {}
    weekly_done = set(ds.get("weekly_restored") or [])
    weekly_todo = [w for w in (ds.get("weekly") or []) if w not in weekly_done]
    dem_todo, dem_conf = [], []
    series = Path(cron_var(base, "DEM_SERIES", "$BASE/archive/dems")) if ds.get("dems") else None
    for d, rec in sorted((ds.get("dems") or {}).items()):
        after = rec.get("after") or {}
        for name in sorted(set(rec.get("before") or {}) | set(after)):
            cur = sha1(series / name)
            if cur == (rec.get("before") or {}).get(name, "none"):
                continue
            (dem_todo if cur == after.get(name, "none") else dem_conf).append(name)
    say(f"restore of the c2 re-detection {args.restore} (UTC days {st['from']}..{st['to']}):")
    say(f"  {len(todo)} CSV(s) to put back ({sum(1 for r in todo if r['before'] == 'none')} of them removed: added "
        f"by the re-detection), {done} as they were already")
    if st.get("restore_partial"):
        say(f"  an earlier --restore ({st['restore_partial']}) did not finish: what it did is kept, the rest is done now")
    if ds:
        say(f"  --downstream ran: {len(dem_todo)} dated DEM / change file(s) to put back; weekly backups to restore: "
            f"{', '.join(weekly_todo) or 'none'}")
    if conflicts or dem_conf:
        say(f"  CONFLICT: {len(conflicts) + len(dem_conf)} file(s) changed since the re-detection (neither the "
            f"re-detected nor the original version), e.g. {(conflicts[0]['csv'] if conflicts else dem_conf[0])}")
    if args.dry_run:
        say("DRY RUN: nothing changed")
        return 0
    if (conflicts or dem_conf) and not args.force:
        say("REFUSED: conflicts (above); --force puts the originals back anyway, the current files saved first into "
            "the backup folder's restore_<stamp>/")
        return 2
    if not confirm(args, "Put these back?"):
        say("nothing done")
        return 1
    hits = cron_runs_due(SCHEDULE_MARGIN_S, local_now(args))
    if hits:
        say(f"REFUSED: a waterline cron run is due ({', '.join(hits)} local): nothing done; run this after it")
        return 2
    lockf = take_lock(base)
    if lockf is None:
        say(f"REFUSED: the cron's lock ({LOCK}) is busy: nothing done; try again later")
        return 2
    LOG["path"] = bdir / "redetect.log"
    rc_all = 0
    try:
        say(f"=== --restore {iso_z(now_utc())} ===")
        keep = bdir / f"restore_{stamp_of(now_utc())}"
        for r in conflicts:
            if (arch / r["csv"]).exists():
                (keep / "processed_timex").mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(arch / r["csv"]), str(keep / "processed_timex" / r["csv"]))
        for r in todo + conflicts:
            dst = arch / r["csv"]
            if r["before"] == "none":
                if dst.exists():
                    dst.unlink()
            else:
                tmp = arch / f".{r['csv']}.restore.tmp"
                shutil.copy2(str(bk / r["csv"]), str(tmp))
                os.replace(str(tmp), str(dst))
        if ds:
            for name in dem_conf:
                if (series / name).exists():
                    (keep / "dems").mkdir(parents=True, exist_ok=True)
                    shutil.copy2(str(series / name), str(keep / "dems" / name))
            for d, rec in sorted((ds.get("dems") or {}).items()):
                for name in sorted(set(rec.get("before") or {}) | set(rec.get("after") or {})):
                    if name not in dem_todo and name not in dem_conf:
                        continue
                    if name in (rec.get("before") or {}):
                        shutil.copy2(str(bdir / "dems" / name), str(series / name))
                    elif (series / name).exists():
                        (series / name).unlink()
            for w in reversed(weekly_todo):
                rc = run_logged([sys.executable, str(base / "weekly_frames.py"), "rebuild", "--base", str(base),
                                 "--restore", w, "--have-lock"], base)
                say(f"  weekly restore {w}: exit {rc}")
                if rc != 0:
                    rc_all = 1
                    break                                 # the older backups only after this one is back
                ds.setdefault("weekly_restored", []).append(w)
                write_json(bdir / "state.json", st)
        bad_rows = [r["csv"] for r in rows if r["action"] != "kept" and sha1(arch / r["csv"]) != r["before"]]
        if bad_rows:
            say(f"WARNING: {len(bad_rows)} CSV(s) still differ from before the re-detection (e.g. {bad_rows[0]})")
            rc_all = 1
        if rc_all:
            st["restore_partial"] = iso_z(now_utc())
            write_json(bdir / "state.json", st)
            say(f"restore NOT finished (see above and {bdir.relative_to(base)}/redetect.log): the backup is not "
                f"marked restored; once the cause is fixed (e.g. another weekly_frames.py run), run the same "
                f"command again ({tool_cmd(base)} --restore {args.restore}): only what is not back yet is done")
            return 1
        st.pop("restore_partial", None)
        st.update(status="restored", restored_utc=iso_z(now_utc()), restored_epoch=now_utc().timestamp())
        write_json(bdir / "state.json", st)
        say(f"restored: the {sum(1 for r in rows if r['action'] != 'kept')} CSV(s) of the re-detection are as "
            "before it (bytes and file times)")
        restore_next(base, st, args.restore)
        return 0
    finally:
        release(lockf)
        LOG["path"] = None


def restore_next(base, st, stamp):
    """After a restore: what the cron does by itself, and what is still made from the re-detected lines."""
    try:
        dp = downstream_plan(base, st, "restore")
    except Exception:                               # no cron settings: nothing to say about the DEMs
        dp = None
    say("NEXT: the next cron run rebuilds the contour and ground files, the maps, the whole-archive and 7-day DEMs,")
    say("  the newest dated DEM and change map, the current weekly week, from the restored archive.")
    if dp and dp["dates"]:
        say(f"  Still made from the re-detected lines (by the cron since the re-detection, not by --downstream): the "
            f"dated DEMs and change maps of {', '.join(dp['dates'])}.")
    say("  After that cron run, rebuild those (and any final week of the range whose rows changed) with:")
    say(f"      {tool_cmd(base)} --downstream {stamp} --dry-run")
    say(f"      {tool_cmd(base)} --downstream {stamp}")


# --------------------------------------------------------------------------------------------

def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Re-detect CACO-05's c2 timex with detector_c2_window.json "
                                             "(replacing their CSVs, backed up), and what is made once after it.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--from", dest="d_from", metavar="YYYY-MM-DD", help="first UTC day to re-detect")
    g.add_argument("--downstream", metavar="STAMP", help="after the next cron run: redo the dated DEMs, change "
                                                         "maps and final weekly frames of that re-detection")
    g.add_argument("--restore", metavar="STAMP", help="put a re-detection's backup back")
    ap.add_argument("--to", metavar="YYYY-MM-DD", help="last UTC day (default: yesterday, UTC)")
    ap.add_argument("--dry-run", action="store_true", help="print exactly what would be done; change nothing")
    ap.add_argument("--yes", action="store_true", help="do not ask y/N")
    ap.add_argument("--force", action="store_true", help="--restore: put back files changed since (saved first)")
    ap.add_argument("--min-free-gb", type=float, default=MIN_FREE_GB, help=f"refuse below this (default {MIN_FREE_GB:g})")
    ap.add_argument("--base", default=str(HERE), help="the waterline folder (default: this script's folder)")
    ap.add_argument("--sec-per-frame", type=float, default=SEC_PER_FRAME,
                    help=f"the detector's time per picture for the schedule check (default {SEC_PER_FRAME:g})")
    ap.add_argument("--now-local", help=argparse.SUPPRESS)              # tests: the NUC's local time (ISO)
    ap.add_argument("--test-blind-date", action="append", help=argparse.SUPPRESS)   # tests: a stand-in blind date
    a = ap.parse_args(argv)
    if a.to and not a.d_from:
        ap.error("--to goes with --from")
    if not a.sec_per_frame > 0:
        ap.error("--sec-per-frame must be > 0")
    return a


def main(argv=None):
    a = parse_args(argv)
    base = Path(a.base).resolve()
    if a.restore:
        return cmd_restore(a, base)
    if a.downstream:
        return cmd_downstream(a, base)
    return cmd_redetect(a, base)


if __name__ == "__main__":
    sys.exit(main())
