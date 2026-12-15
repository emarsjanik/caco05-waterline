#!/usr/bin/env python3
"""
Tests For The Day's DEM Archive, Locally And On S3 (s3_archive.py, the cron's step 7d)
========================================================================================
Plain python3 (no pytest needed on the station; no network, no real aws):

    python3 test_s3_archive.py [--keep DIR]

WHAT.
  a. the evening run (at or after ARCHIVE_AFTER_LOCAL at this step) whose 7-day DEM was rebuilt archives the
     day in archive/dem_daily/<date>/ (every product of the run, dated names, the grids as GeoTIFF with the
     .asc's values, the manifest with the window, counts, calibration sha256 and every file's size and
     sha256, which match the files) and uploads every file to <prefix>daily/<YYYY>/<date>/ (the manifest
     last), then writes <date>.uploaded with the listing; 20:30 archives, 20:29 does not; a 19:25 run
     reaching this step at 20:41 archives the day (20:10: not); a run reaching it after midnight: its
     start's day;
  b. an earlier run (12:30) does nothing: no folder, no aws call;
  c. a failed or missing 7-day DEM (exit 1, 4, or not built) archives nothing, says so, no WARNING;
     a build that reports success with an older .asc archives nothing (a WARNING);
  d. a second evening run the same day changes nothing, locally or on S3 (no aws call at all);
  e. pictures not written this run (an older map, a failed page) are left out and named in the manifest;
     an older GeoTIFF is replaced by one made from this run's .asc; exit 3 (no page) still archives;
  f. a key already on S3 is never uploaded again: the same size taken as there, another size a WARNING
     (the object on S3 unchanged); the day is then marked, the clash and the key found recorded, and its
     local folder is never pruned (S3_ARCHIVE_KEEP_DAYS: kept, a NOTE);
  g. an upload failure (credentials, network) is a WARNING (never ERROR, no key-like text in the log),
     the folder is complete, no marker; the next evening uploads both days, each under its own date;
     a failure part way: the files already sent are not sent again (and count as this station's);
     one day's files always failing: the later days still go up; two days in a row failing: the run's
     uploads stop; a cp that says it went up but is not listed (or listed cut short): a WARNING, no
     marker, then never overwritten; a listing line that cannot be read: nothing sent to that day; a new
     S3 prefix: the days marked for the old one go up again to it; the pruning rules one by one;
  h. a hung aws call is killed after its timeout: a WARNING, the run goes on and ends;
  i. the cap: 14 days waiting, S3_ARCHIVE_MAX_DAYS 10 -> the 10 oldest, the 4 others the next evening;
  j. no S3 prefix (another station): the local archive only, one NOTE, no aws call; a bad prefix: a
     WARNING, no aws call; CACO-05's folder at a BASE with a waterline_station.conf: refused (daily and
     backfill);
  k. pruning (S3_ARCHIVE_KEEP_DAYS): only day folders on S3 as this station sent them and old enough,
     their markers kept;
  l. the backfill from a fake archive/dems: --dry-run writes nothing and lists each day, the days waiting
     and the size (with or without --s3-prefix); each window its own day, its end + 2 (taken: + 3, + 1,
     + 4; none free: skipped, said), never the file's date (windows rewritten weeks later keep theirs); the
     change map ending on it; a window already in a day folder skipped, today's left to the evening run,
     nothing replaced; the GeoTIFFs hold the grids; uploaded with the same rule; refused while the cron's
     lock is held;
  m. the blind date 2024-10-23: never a day (a window whose usual day it is takes the next), never a
     window holding it (the backfill never forms the name of such a file), a calibration named for it
     never opened;
  n. aws is only ever `s3 ls URL` and `s3 cp LOCAL s3://KEY` (every call recorded in every case:
     never rm, mv, sync, --delete, --recursive, never CACO-05's real folder; aws_call refuses them);
  o. the cron: the settings (': "${NAME=value}"' lines, unset first; CACO-05's prefix only without a
     station file), s3_archive and s3_archive_backfill taken from its text and run by bash with the real
     s3_archive.py and the fake aws; the call at column 0 after every product step (7c the last) and
     before the status; the backfill argument; bash -n;
  p. Python 3.8 syntax; no ERROR line in any output.

HOW. A fake `aws` (a Python script on PATH) records each call and keeps "S3" in a folder; modes make it
fail, fail part way, fail for one day, report a copy it did not store (or stored cut short), print a
listing line it should not, or hang. The products are synthetic files in a temporary BASE.

STATION FILES. None are read. The calibration files are made in the temporary folder under the names the
cron uses, given by name. Part j writes a stand-in waterline_station.conf in its temporary BASE (only its
presence is looked at).
"""

import argparse
import ast
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import s3_archive as sa                       # noqa: E402
from compare_dem_survey import read_tiff     # noqa: E402

SCRIPT = HERE / "s3_archive.py"
CRON = (HERE / "waterline_timex_cron.sh").read_text()
PREFIX = "s3://test-bucket/cameras/caco-05/waterline/"
PREFIX_OLD = "s3://test-bucket/old-place/waterline/"      # an earlier prefix (S3_ARCHIVE_PREFIX changed)
STEM = "dem_intertidal_7day"
CAL = ("CACO05_c1_20240801_IO.yaml", "CACO05_c1_20251113_EO-CV.yaml",
       "CACO05_c2_20240801_IO.yaml", "CACO05_c2_20251113_EO-CV.yaml")
failures = []
OUTPUTS = []          # every output of every run (no ERROR anywhere)
ALL_CALLS = []        # every aws call of every run


def check(name, cond, detail=""):
    print(f"  {'ok ' if cond else 'FAIL'} {name}" + (f"  ({str(detail)[:900]})" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


FAKE_AWS = r'''#!%(py)s
import json, os, shutil, sys, time
args = sys.argv[1:]
root = os.environ["FAKE_S3_ROOT"]
mode = os.environ.get("FAKE_AWS_MODE", "")
with open(os.environ["FAKE_AWS_LOG"], "a") as f:
    f.write(json.dumps(args) + "\n")
def path_of(url):
    assert url.startswith("s3://"), url
    return os.path.join(root, url[5:])
def fail():
    sys.stderr.write("upload failed: An ERROR occurred (AccessDenied) when calling the PutObject operation: "
                     "key AKIAIOSFODNN7EXAMPLE secret wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY\n")
    sys.exit(255)
if mode == "hang":
    time.sleep(120)
    sys.exit(0)
if mode == "fail":
    fail()
if args[:2] == ["s3", "ls"]:
    url = args[2]
    d = path_of(url)
    if not url.endswith("/") or not os.path.isdir(d) or not os.listdir(d):
        sys.exit(1)
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if os.path.isdir(p):
            print("                           PRE %%s/" %% n)
        else:
            print("2026-12-12 02:56:01 %%10d %%s" %% (os.path.getsize(p), n))
    if mode == "ls_garbage":
        print("2026-12-12 02:56:01 (a line in a format not seen before)")
    sys.exit(0)
if args[:2] == ["s3", "cp"]:
    words = [a for a in args[2:] if not a.startswith("--")]
    src, dst = words
    if mode.startswith("cp_ok:"):
        cnt = os.environ["FAKE_AWS_LOG"] + ".cp"
        n = int(open(cnt).read()) if os.path.exists(cnt) else 0
        if n >= int(mode.split(":")[1]):
            fail()
        open(cnt, "w").write(str(n + 1))
    if mode.startswith("cp_fail_match:") and mode.split(":", 1)[1] in dst:
        fail()
    if mode.startswith("cp_drop:") and mode.split(":", 1)[1] in dst:
        sys.exit(0)                                   # says it went up; nothing stored
    p = path_of(dst)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    shutil.copyfile(src, p)
    if mode.startswith("cp_trunc:") and mode.split(":", 1)[1] in dst:
        with open(p, "rb") as f:
            body = f.read()
        with open(p, "wb") as f:
            f.write(body[:len(body) // 2])            # stored cut short
    sys.exit(0)
sys.stderr.write("fake aws: not handled\n")
sys.exit(2)
'''


class World:
    """A temporary BASE with the fake aws, its "S3" folder and its call log."""

    def __init__(self, root, name):
        self.base = Path(root) / name
        self.bin = self.base / "bin"
        self.s3 = self.base / "fake_s3"
        for p in (self.bin, self.s3, self.base / "archive/dems", self.base / "calibration"):
            p.mkdir(parents=True, exist_ok=True)
        (self.bin / "aws").write_text(FAKE_AWS % {"py": sys.executable})
        (self.bin / "aws").chmod(0o755)
        (self.bin / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        (self.bin / "python3").chmod(0o755)
        self.calls_file = self.base / "aws_calls.jsonl"
        for i, n in enumerate(CAL):
            (self.base / "calibration" / n).write_text(f"calibration {i}\n")

    @property
    def adir(self):
        return self.base / "archive/dem_daily"

    def env(self, mode=""):
        return dict(os.environ, PATH=f"{self.bin}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                    FAKE_S3_ROOT=str(self.s3), FAKE_AWS_LOG=str(self.calls_file), FAKE_AWS_MODE=mode,
                    PYTHONDONTWRITEBYTECODE="1")

    def calls(self):
        if not self.calls_file.exists():
            return []
        return [json.loads(x) for x in self.calls_file.read_text().splitlines() if x.strip()]

    def reset_calls(self):
        ALL_CALLS.extend(self.calls())
        if self.calls_file.exists():
            self.calls_file.unlink()
        for p in self.base.glob("aws_calls.jsonl.cp"):
            p.unlink()

    def s3_files(self, day=None, prefix=PREFIX):
        root = self.s3 / prefix[len("s3://"):] / "daily"
        if day:
            root = root / day[:4] / day
        return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()) if root.exists() else []

    def products(self, t_written, win=("2026-12-03", "2026-12-09"), pictures=True, cams=("c1", "c2")):
        """This run's 7-day DEM products, written (mtime) at t_written."""
        b, s = self.base, self.base / STEM
        rng = np.random.default_rng(len(str(t_written)))
        grid = np.round(rng.uniform(-1.0, 3.0, (30, 40)), 3)
        grid[:4, :] = np.nan
        files = []
        for layer, g in (("dem", grid), ("spread", np.abs(grid) / 10), ("count", np.where(np.isfinite(grid), 5, np.nan))):
            p = Path(f"{s}_{layer}.asc")
            write_asc(p, g)
            files.append(p)
        tif = Path(f"{s}_dem.tif")
        sa.grid_to_tif(Path(f"{s}_dem.asc"), tif, "the cron's")
        files.append(tif)
        info = {"first_date": win[0], "last_date": win[1], "days": 7, "last_days": 7, "window_start": win[0],
                "window_end": win[1], "frames": {"c1": 30, "c2": 31}, "points": {"c1": 3000, "c2": 3100},
                "cell": 2.0}
        Path(f"{s}_info.json").write_text(json.dumps(info))
        files.append(Path(f"{s}_info.json"))
        if pictures:
            for suf, body in (("_dem.png", b"page"), ("_map.png", b"map"), ("_dem_aerial.png", b"aerial page"),
                              ("_dem.kmz", b"kmz")):
                p = Path(f"{s}{suf}")
                p.write_bytes(body)
                files.append(p)
            ch = b / "archive/dems" / f"change_2026-12-02_7d_to_{win[1]}_7d.png"
            ch.write_bytes(b"change map")
            files.append(ch)
            for c in cams:
                p = b / f"elevation_map_{c}_7day.png"
                p.write_bytes(b"elevation map " + c.encode())
                files.append(p)
        for p in files:
            os.utime(str(p), (t_written, t_written))
        return grid

    def daily(self, now, rc="0", run_start=None, prefix=PREFIX, mode="", extra=(), timeout=120, at=None):
        run_start = time.time() - 3600 if run_start is None else run_start
        argv = [sys.executable, str(SCRIPT), "daily", "--base", str(self.base), "--dem-rc", rc,
                "--run-start", str(run_start), "--stem", str(self.base / STEM),
                "--series", str(self.base / "archive/dems"), "--window-days", "7", "--cams", "c1 c2",
                "--map-days", "7", "--after", "20:30", "--s3-prefix", prefix, "--max-days", "10",
                "--keep-days", "", "--aws", "aws", "--now", now]
        for n in CAL:
            argv += ["--cal", str(self.base / "calibration" / n)]
        argv += list(extra) + (["--at", at] if at else [])
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                           env=self.env(mode), timeout=timeout)
        OUTPUTS.append(r.stdout)
        return r.returncode, r.stdout


def write_asc(path, grid, xll=420000.0, yll=4638000.0, cell=2.0):
    rows = ["ncols %d" % grid.shape[1], "nrows %d" % grid.shape[0], f"xllcorner {xll}", f"yllcorner {yll}",
            f"cellsize {cell}", "NODATA_value -9999"]
    rows += [" ".join("-9999" if not np.isfinite(v) else f"{v:.3f}" for v in r) for r in grid]
    Path(path).write_text("\n".join(rows) + "\n")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def snapshot(folder):
    """{name: (sha256, mtime)} of the files under folder."""
    return {str(p.relative_to(folder)): (sha(p), p.stat().st_mtime) for p in sorted(Path(folder).rglob("*"))
            if p.is_file()}


def manifest(w, day):
    return json.loads((w.adir / day / f"{day}_manifest.json").read_text())


EXPECTED = ["{d}_change_2026-12-02_7d_to_2026-12-09_7d.png", "{d}_dem_intertidal_7day_count.tif",
            "{d}_dem_intertidal_7day_dem.kmz", "{d}_dem_intertidal_7day_dem.png",
            "{d}_dem_intertidal_7day_dem.tif", "{d}_dem_intertidal_7day_dem_aerial.png",
            "{d}_dem_intertidal_7day_info.json", "{d}_dem_intertidal_7day_map.png",
            "{d}_dem_intertidal_7day_spread.tif", "{d}_elevation_map_c1_7day.png",
            "{d}_elevation_map_c2_7day.png", "{d}_manifest.json"]


# ---------------------------------------------------------------------

def test_evening(root):
    print("a. the evening run archives the day and uploads every file; d. a second run changes nothing")
    w = World(root, "a")
    t0 = time.time() - 600
    grid = w.products(t0 + 60)
    rc, out = w.daily("2026-12-11T20:55:03", run_start=t0)
    day = "2026-12-11"
    folder = w.adir / day
    names = sorted(os.listdir(folder)) if folder.exists() else []
    check("exit 0; the day folder holds every product of the run, each name starting with the date",
          rc == 0 and names == [x.format(d=day) for x in EXPECTED], (rc, out, names))
    m = manifest(w, day) if folder.exists() else {}
    files = {f["name"]: f for f in m.get("files", [])}
    check("the manifest lists every other file, with the right sizes and sha256",
          set(files) == set(names) - {f"{day}_manifest.json"}
          and all(files[n]["bytes"] == (folder / n).stat().st_size and files[n]["sha256"] == sha(folder / n)
                  for n in files), m.get("files"))
    check("... the station, the run time (UTC and local), the window's first and last day, frames, points, cells",
          m.get("station") == "CACO-05" and m.get("date") == day and m.get("kind") == "daily"
          and re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", m.get("run_time_utc") or "")
          and (m.get("run_time_local") or "")[:4].isdigit()
          and m["dem"]["window_first_day"] == "2026-12-03" and m["dem"]["window_last_day"] == "2026-12-09"
          and m["dem"]["frames"] == {"c1": 30, "c2": 31} and m["dem"]["cells_with_data"] == int(np.isfinite(grid).sum())
          and m["dem"]["epsg"] == 6348 and m.get("s3") == PREFIX + "daily/2026/2026-12-11/", m)
    check("... the four calibration files by name with their sha256; the commit",
          [c["file"] for c in m.get("calibration", [])] == list(CAL)
          and all(c["sha256"] == sha(w.base / "calibration" / c["file"]) for c in m.get("calibration", []))
          and (m.get("repo_commit") is None or re.match(r"^[0-9a-f]{40}$", m["repo_commit"])), m.get("calibration"))
    data, tags = read_tiff(folder / f"{day}_{STEM}_spread.tif")
    want = np.abs(grid) / 10
    check("the spread GeoTIFF holds the grid (nodata where none), EPSG 6348",
          data.shape == want.shape and np.allclose(np.where(np.isfinite(want), want, -9999),
                                                   np.where(np.isfinite(data), data, -9999), atol=1e-3)
          and 6348 in tags.get(34735, ()), data.shape)
    check("the cron's own GeoTIFF is the one archived (byte for byte)",
          sha(folder / f"{day}_{STEM}_dem.tif") == sha(w.base / f"{STEM}_dem.tif"))
    check("the files are read-only (mode 444)", names and all((folder / n).stat().st_mode & 0o777 == 0o444
                                                              for n in names))
    calls = w.calls()
    cps = [c for c in calls if c[:2] == ["s3", "cp"]]
    check("uploaded: one listing, one cp a file (the manifest last), one listing again; S3 has them all",
          calls[0] == ["s3", "ls", PREFIX + "daily/2026/2026-12-11/"] and len(cps) == len(names)
          and cps[-1][-1].endswith(f"{day}_manifest.json") and calls[-1][:2] == ["s3", "ls"]
          and w.s3_files(day) == names, calls)
    check("... each key is <prefix>daily/<YYYY>/<date>/<name>, from the day folder",
          all(c[-1] == PREFIX + f"daily/2026/{day}/" + Path(c[-2]).name and Path(c[-2]).parent == folder
              for c in cps))
    mk = w.adir / f"{day}.uploaded"
    check("the .uploaded marker beside the folder holds the S3 listing",
          mk.exists() and all(n in mk.read_text() for n in names) and "daily/2026/2026-12-11/" in mk.read_text())
    check("logged: archived and on S3, no WARNING",
          f"DEM archive: {day} archived:" in out and f"DEM archive: {day} on S3: {len(names)} file(s) uploaded" in out
          and "WARNING" not in out, out)

    # d. a second evening run the same day (products rebuilt again)
    before_local, before_s3 = snapshot(w.adir), snapshot(w.s3)
    w.reset_calls()
    t1 = time.time() - 30
    w.products(t1 + 5)
    rc, out = w.daily("2026-12-11T22:10:00", run_start=t1)
    check("a second evening run: nothing changed locally or on S3, no aws call, 'already archived'",
          rc == 0 and snapshot(w.adir) == before_local and snapshot(w.s3) == before_s3 and w.calls() == []
          and f"DEM archive: {day} already archived" in out and "WARNING" not in out, (out, w.calls()))

    # the time gate's edge
    w2 = World(root, "a_edge")
    t0 = time.time() - 600
    w2.products(t0 + 60)
    rc, out = w2.daily("2026-12-11T20:29:59", run_start=t0)
    check("20:29: not the archiving run", rc == 0 and not w2.adir.exists() and w2.calls() == []
          and "20:29 is before ARCHIVE_AFTER_LOCAL 20:30" in out, out)
    rc, out = w2.daily("2026-12-11T20:30:00", run_start=t0)
    check("20:30: archived", rc == 0 and (w2.adir / "2026-12-11").is_dir(), out)
    w2.reset_calls()
    w.reset_calls()

    # the time at this step decides, the day is the run's start's: a 19:25 run still going at 20:30 (its weekly
    # frames hold the lock past 20:55, and the 20:55 run is SKIPPED) archives the day
    w3 = World(root, "a_late")
    w3.products(t0 + 60)
    rc, out = w3.daily("2026-12-11T19:25:00", run_start=t0, at="2026-12-11T20:10:00")
    check("a 19:25 run at this step at 20:10: not the archiving run",
          rc == 0 and not w3.adir.exists() and w3.calls() == [] and "20:10 is before ARCHIVE_AFTER_LOCAL" in out, out)
    rc, out = w3.daily("2026-12-11T19:25:00", run_start=t0, at="2026-12-11T20:41:00")
    check("a 19:25 run reaching this step at 20:41: the day archived and uploaded (the 20:55 run may be SKIPPED)",
          rc == 0 and (w3.adir / "2026-12-11").is_dir() and (w3.adir / "2026-12-11.uploaded").exists(), out)
    w3.reset_calls()
    w4 = World(root, "a_midnight")
    w4.products(t0 + 60)
    rc, out = w4.daily("2026-12-11T20:55:00", run_start=t0, at="2026-12-12T00:20:00")
    check("a 20:55 run reaching this step after midnight: its start's day (2026-12-11)",
          rc == 0 and sa.day_folders(w4.adir) == ["2026-12-11"], (sa.day_folders(w4.adir), out))
    w4.reset_calls()


def test_earlier_and_failed(root):
    print("b. an earlier run does nothing; c. a DEM not rebuilt archives nothing")
    w = World(root, "b")
    t0 = time.time() - 600
    w.products(t0 + 60)
    for hm in ("12:30:04", "19:25:10"):
        rc, out = w.daily(f"2026-12-11T{hm}", run_start=t0)
        check(f"{hm[:5]}: one line, no folder, no aws call", rc == 0 and not w.adir.exists() and w.calls() == []
              and out.strip().count("\n") == 0 and "not the day's archiving run" in out, out)
    for rcd, why in (("1", "its build failed"), ("4", "no points"), ("", "not built (no GNSS-R, no calibration ...)")):
        rc, out = w.daily("2026-12-11T20:55:00", rc=rcd, run_start=t0)
        check(f"DEM exit {rcd!r} ({why}): nothing archived, said, no WARNING, no aws call (nothing waiting)",
              rc == 0 and not (w.adir / "2026-12-11").exists() and w.calls() == []
              and "7-day DEM was not rebuilt this run (see above): 2026-12-11 NOT archived" in out
              and "WARNING" not in out, out)
    t1 = time.time() - 30
    rc, out = w.daily("2026-12-11T20:55:00", rc="0", run_start=t1)       # the .asc is from before this run
    check("a build reporting success with an older .asc: nothing archived, a WARNING (never an older DEM)",
          rc == 0 and not (w.adir / "2026-12-11").exists() and "WARNING: DEM archive:" in out
          and "NOT archived" in out, out)
    w.reset_calls()


def test_stale_pictures(root):
    print("e. only this run's files: older pictures left out (named), an older GeoTIFF made again")
    w = World(root, "e")
    t0 = time.time() - 600
    w.products(t0 + 60)
    old = t0 - 7200
    for p in (w.base / f"{STEM}_map.png", w.base / "elevation_map_c2_7day.png", w.base / f"{STEM}_dem.tif"):
        os.utime(str(p), (old, old))
    (w.base / f"{STEM}_dem_aerial.png").unlink()
    rc, out = w.daily("2026-12-11T20:55:00", rc="3", run_start=t0)
    day = "2026-12-11"
    names = sorted(os.listdir(w.adir / day))
    m = manifest(w, day)
    na = m.get("not_archived", {})
    check("the older map and c2 elevation map and the missing aerial page left out, named in the manifest",
          f"{day}_{STEM}_map.png" not in names and f"{day}_elevation_map_c2_7day.png" not in names
          and f"{day}_{STEM}_dem_aerial.png" not in names and f"{STEM}_map.png" in na
          and "elevation_map_c2_7day.png" in na and f"{STEM}_dem_aerial.png" in na
          and "older" in na[f"{STEM}_map.png"], (names, na))
    check("the older GeoTIFF not archived: one made here from this run's .asc (with a note); exit 3 noted",
          f"{day}_{STEM}_dem.tif" in names and sha(w.adir / day / f"{day}_{STEM}_dem.tif") != sha(w.base / f"{STEM}_dem.tif")
          and any("GeoTIFF made here" in n for n in m.get("notes", []))
          and any("exit 3" in n for n in m.get("notes", [])) and m.get("dem_build_exit") == 3, m.get("notes"))
    data, _ = read_tiff(w.adir / day / f"{day}_{STEM}_dem.tif")
    ref, _ = read_tiff(w.base / f"{STEM}_dem.tif")
    check("... with the same values as the .asc", np.allclose(np.nan_to_num(data, nan=-9999), np.nan_to_num(ref, nan=-9999)))
    w.reset_calls()


def test_existing_key(root):
    print("f. a key already on S3 is never uploaded again (another size: a WARNING)")
    w = World(root, "f")
    t0 = time.time() - 600
    w.products(t0 + 60)
    day = "2026-12-11"
    d = w.s3 / "test-bucket/cameras/caco-05/waterline/daily/2026" / day
    d.mkdir(parents=True)
    (d / f"{day}_{STEM}_map.png").write_bytes(b"someone else's, longer")       # another size
    (d / f"{day}_elevation_map_c1_7day.png").write_bytes(b"elevation map c1")   # the same size
    rc, out = w.daily(f"{day}T20:55:00", run_start=t0)
    cps = [Path(c[-1]).name for c in w.calls() if c[:2] == ["s3", "cp"]]
    check("neither key uploaded again; the one of another size untouched on S3",
          f"{day}_{STEM}_map.png" not in cps and f"{day}_elevation_map_c1_7day.png" not in cps
          and (d / f"{day}_{STEM}_map.png").read_bytes() == b"someone else's, longer"
          and len(cps) == len(EXPECTED) - 2, cps)
    check("a WARNING for the one of another size: NOT overwritten, both sizes",
          re.search(r"WARNING: DEM archive: .*_map\.png is already on S3 with another size \(22 bytes there, 3 here\): "
                    r"NOT overwritten", out) and out.count("WARNING") == 1, out)
    mk = w.adir / f"{day}.uploaded"
    check("the day marked done, the clash and the same-size key found there recorded in its marker; its local "
          "folder marked never to be pruned (S3 does not hold this station's copy of each file)",
          mk.exists() and f"NOT overwritten: {day}_{STEM}_map.png" in mk.read_text()
          and re.search(r"already there before this station sent it, the same size .*: "
                        + re.escape(f"{day}_elevation_map_c1_7day.png"), mk.read_text())
          and "may be removed (S3_ARCHIVE_KEEP_DAYS): no" in mk.read_text() and f"# {sa.PRUNE_OK}" not in mk.read_text()
          and not sa.read_marker(w.adir, day)["prune_ok"] and not (w.adir / f"{day}.sent").exists(),
          mk.read_text() if mk.exists() else out)
    w.reset_calls()

    # the clash, then S3_ARCHIVE_KEEP_DAYS: the day's folder (the only copy of its map) is never pruned
    t1 = time.time() - 300
    w.products(t1 + 10, win=("2026-12-08", "2026-12-14"))
    rc, out = w.daily("2026-12-16T20:55:00", run_start=t1, extra=["--keep-days", "3"])
    check("the clash, then --keep-days 3 five days on: the day's folder and its map kept (a NOTE), never 'removed'",
          rc == 0 and (w.adir / day / f"{day}_{STEM}_map.png").exists() and "removed" not in out
          and re.search(r"NOTE: DEM archive: 1 day folder\(s\) older than 3 days kept \(2026-12-11 first\)", out)
          and (d / f"{day}_{STEM}_map.png").read_bytes() == b"someone else's, longer", out)
    w.reset_calls()


def test_failure_catchup(root):
    print("g. an upload failure, then the catch-up next evening under the right dates; h. a hung call")
    w = World(root, "g")
    t0 = time.time() - 600
    w.products(t0 + 60)
    rc, out = w.daily("2026-12-11T20:55:00", run_start=t0, mode="fail")
    check("credentials refused: a WARNING (never ERROR), the local day complete, no marker",
          rc == 0 and "WARNING: DEM archive: upload of 2026-12-11 stopped" in out and "ERROR" not in out
          and (w.adir / "2026-12-11/2026-12-11_manifest.json").exists()
          and not (w.adir / "2026-12-11.uploaded").exists() and w.s3_files() == [], out)
    check("... and no key-like text from aws in the log",
          "AKIAIOSFODNN7EXAMPLE" not in out and "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" not in out, out)
    w.reset_calls()
    t1 = time.time() - 300
    w.products(t1 + 10, win=("2026-12-04", "2026-12-10"))
    rc, out = w.daily("2026-12-12T20:55:00", run_start=t1)
    cps = [c[-1] for c in w.calls() if c[:2] == ["s3", "cp"]]
    check("next evening: both days on S3, the older first, each under its own date, both marked",
          rc == 0 and w.s3_files("2026-12-11") == sorted(os.listdir(w.adir / "2026-12-11"))
          and w.s3_files("2026-12-12") == sorted(os.listdir(w.adir / "2026-12-12"))
          and cps and "/2026-12-11/2026-12-11_" in cps[0] and "/2026-12-12/2026-12-12_" in cps[-1]
          and (w.adir / "2026-12-11.uploaded").exists() and (w.adir / "2026-12-12.uploaded").exists()
          and "WARNING" not in out, (out, cps))
    w.reset_calls()

    # a failure part way: what was sent is not sent again
    w = World(root, "g2")
    w.products(t0 + 60)
    rc, out = w.daily("2026-12-11T20:55:00", run_start=t0, mode="cp_ok:4")
    sent = w.s3_files("2026-12-11")
    check("part way: 4 files on S3, a WARNING, no marker",
          len(sent) == 4 and "WARNING: DEM archive: upload of 2026-12-11 stopped" in out
          and not (w.adir / "2026-12-11.uploaded").exists(), (sent, out))
    w.reset_calls()
    rc, out = w.daily("2026-12-11T22:00:00", run_start=t0)
    cps = [Path(c[-1]).name for c in w.calls() if c[:2] == ["s3", "cp"]]
    check("... the next run sends only the others, then marks the day",
          sorted(cps) == sorted(set(os.listdir(w.adir / "2026-12-11")) - set(sent))
          and (w.adir / "2026-12-11.uploaded").exists() and "8 file(s) uploaded" in out
          and "4 already there" in out, (cps, out))
    mk = (w.adir / "2026-12-11.uploaded").read_text() if (w.adir / "2026-12-11.uploaded").exists() else ""
    check("... the 4 sent before are this station's (its .sent notes): all 12 sent from here, the day may be "
          "pruned; the notes folded into the marker",
          "sent from this station: 12 of 12 file(s)" in mk and f"# {sa.PRUNE_OK}" in mk
          and "already there before" not in mk and not (w.adir / "2026-12-11.sent").exists(), mk)
    w.reset_calls()

    # h. a hung aws
    w = World(root, "h")
    w.products(t0 + 60)
    start = time.time()
    rc, out = w.daily("2026-12-11T20:55:00", run_start=t0, mode="hang", extra=["--aws-timeout", "2"])
    took = time.time() - start
    check("a hung aws s3 ls: killed after its timeout, a WARNING, the run ends (well before the fake's 120 s)",
          rc == 0 and took < 60 and "did not answer in 2 s (stopped)" in out and "WARNING: DEM archive:" in out
          and not (w.adir / "2026-12-11.uploaded").exists(), (took, out))
    w.reset_calls()


def local_days(w, days, prefix=""):
    """Day folders made by evening runs, without uploading (prefix "")."""
    for day in days:
        t0 = time.time() - 600
        w.products(t0 + 60)
        rc, out = w.daily(f"{day}T20:55:00", run_start=t0, prefix=prefix)
        assert (w.adir / day).is_dir(), out
    w.reset_calls()


def test_failures_more(root):
    print("g. a day that fails does not hold up the next; two days in a row stop the run; a file that 'went up' "
          "but is not listed; a listing line not understood; a new prefix; the rules of pruning")
    w = World(root, "g3")
    local_days(w, ["2026-12-01", "2026-12-02", "2026-12-03"])
    t0 = time.time() - 600
    w.products(t0 + 60)
    rc, out = w.daily("2026-12-04T20:55:00", run_start=t0, mode="cp_fail_match:/2026-12-01/")
    up = sorted(p.name[:-len(".uploaded")] for p in w.adir.glob("*.uploaded"))
    cps01 = [c for c in w.calls() if c[:2] == ["s3", "cp"] and "/2026-12-01/" in c[-1]]
    check("one day's files always failing (2026-12-01): its WARNING, then the next days uploaded and marked",
          rc == 0 and up == ["2026-12-02", "2026-12-03", "2026-12-04"]
          and out.count("WARNING: DEM archive: upload of 2026-12-01 stopped: 2 file(s) did not go up") == 1
          and out.count("WARNING") == 1 and "1 more day(s) waiting for S3 (2026-12-01 first)" in out
          and len(cps01) == 2 and not w.s3_files("2026-12-01"), (up, out))
    w.reset_calls()
    local_days(w, ["2026-12-05", "2026-12-06"])
    t0 = time.time() - 600
    w.products(t0 + 60)
    rc, out = w.daily("2026-12-07T20:55:00", run_start=t0, mode="cp_fail_match:/2026-12-0")
    lsd = sorted({c[2].rstrip("/").rsplit("/", 1)[1] for c in w.calls() if c[:2] == ["s3", "ls"]})
    check("two days in a row failing: the uploads stop for the run (the next days not even listed), 2 WARNINGs",
          rc == 0 and lsd == ["2026-12-01", "2026-12-05"] and out.count("WARNING") == 2
          and "the uploads stop for this run (2 days in a row failed)" in out
          and "4 more day(s) waiting for S3 (2026-12-01 first)" in out, (lsd, out))
    w.reset_calls()

    # a cp that says it went up, but the second listing does not show it (or shows another size)
    w = World(root, "g4")
    t0 = time.time() - 600
    w.products(t0 + 60)
    rc, out = w.daily("2026-12-11T20:55:00", run_start=t0, mode=f"cp_drop:_{STEM}_map.png")
    check("cp exit 0 but nothing stored: the check after the upload sees it: a WARNING, no marker",
          rc == 0 and re.search(r"WARNING: DEM archive: upload of 2026-12-11 stopped: 1 file\(s\) not listed on S3 "
                                r"with their size after the upload \(e\.g\. 2026-12-11_dem_intertidal_7day_map\.png: "
                                r"absent there", out)
          and not (w.adir / "2026-12-11.uploaded").exists(), out)
    w.reset_calls()
    rc, out = w.daily("2026-12-11T22:00:00", run_start=t0)
    cps = [Path(c[-1]).name for c in w.calls() if c[:2] == ["s3", "cp"]]
    check("... the next run sends that file only, then marks the day",
          cps == [f"2026-12-11_{STEM}_map.png"] and (w.adir / "2026-12-11.uploaded").exists()
          and "WARNING" not in out, (cps, out))
    w.reset_calls()
    w = World(root, "g5")
    w.products(t0 + 60)
    rc, out = w.daily("2026-12-11T20:55:00", run_start=t0, mode=f"cp_trunc:_{STEM}_dem.png")
    check("cp exit 0 but stored cut short: a WARNING (its size), no marker",
          rc == 0 and "not listed on S3 with their size after the upload" in out
          and not (w.adir / "2026-12-11.uploaded").exists(), out)
    w.reset_calls()
    rc, out = w.daily("2026-12-11T22:00:00", run_start=t0)
    mk = sa.read_marker(w.adir, "2026-12-11")
    check("... the next run: that key is there with another size: never overwritten (a WARNING); the day marked, "
          "never to be pruned",
          [c for c in w.calls() if c[:2] == ["s3", "cp"]] == [] and out.count("WARNING") == 1
          and "_dem.png is already on S3 with another size (2 bytes there, 4 here): NOT overwritten" in out
          and mk is not None and not mk["prune_ok"], out)
    w.reset_calls()

    # a listing line not understood: fail closed (nothing sent to that day, the run's uploads stop)
    w = World(root, "g6")
    w.products(t0 + 60)
    rc, out = w.daily("2026-12-11T20:55:00", run_start=t0, mode="ls_garbage")
    rc2, out2 = w.daily("2026-12-11T21:55:00", run_start=t0, mode="ls_garbage")      # S3 holds a file now
    check("a listing line that cannot be read: nothing sent to that day, a WARNING, no marker (fails closed)",
          rc2 == 0 and "a line not understood" in out2 and "WARNING" in out2
          and [c for c in w.calls() if c[:2] == ["s3", "cp"] and "manifest" in c[-1]] != []
          and len([c for c in w.calls() if c[:2] == ["s3", "cp"]]) == len(EXPECTED)
          and not (w.adir / "2026-12-11.uploaded").exists(), (out, out2))
    w.reset_calls()

    # S3_ARCHIVE_PREFIX changed: the days marked for the old one go up again to the new one
    w = World(root, "g7")
    local_days(w, ["2026-11-01"])
    rc, out = w.daily("2026-11-02T20:55:00", run_start=time.time() - 600, prefix=PREFIX_OLD)
    check("(the days uploaded under the old prefix)", sorted(p.name for p in w.adir.glob("*.uploaded"))
          == ["2026-11-01.uploaded", "2026-11-02.uploaded"] and w.s3_files("2026-11-01", PREFIX_OLD), out)
    w.reset_calls()
    t0 = time.time() - 600
    w.products(t0 + 60)
    rc, out = w.daily("2026-11-09T20:55:00", run_start=t0, extra=["--keep-days", "3"])
    check("a new prefix: the days marked for the old one uploaded again to the new one (a NOTE), each marker "
          "now the new prefix's (the old one's lines kept); then pruned under the new one",
          rc == 0 and "NOTE: DEM archive: 2 day(s) (2026-11-01 first) were marked as uploaded under another S3 "
          "prefix" in out and w.s3_files("2026-11-01") and w.s3_files("2026-11-02")
          and sa.marked_for(w.adir, "2026-11-01", PREFIX) and not sa.marked_for(w.adir, "2026-11-01", PREFIX_OLD)
          and "# before: " + PREFIX_OLD + "daily/2026/2026-11-01/" in (w.adir / "2026-11-01.uploaded").read_text()
          and sa.day_folders(w.adir) == ["2026-11-09"] and "removed 2 local day folder(s)" in out, out)
    w.reset_calls()

    # the pruning rules, one by one
    adir = Path(root) / "prune_rules"
    adir.mkdir()
    s3d = lambda pre, d: pre + f"daily/2026/{d}/"           # noqa: E731
    rules = {"2026-10-01": ["# 2026-10-01: ...", "# " + s3d(PREFIX, "2026-10-01"), f"# {sa.PRUNE_OK}"],
             "2026-10-02": ["# 2026-10-02: ...", "# " + s3d(PREFIX, "2026-10-02"),
                            "# already there with another size, NOT overwritten: x",
                            "# the local day folder may be removed (S3_ARCHIVE_KEEP_DAYS): no (...)"],
             "2026-10-03": ["# 2026-10-03: ...", "# " + s3d(PREFIX_OLD, "2026-10-03"), f"# {sa.PRUNE_OK}"],
             "2026-10-04": ["# 2026-10-04: ...", "# " + s3d(PREFIX, "2026-10-04")],      # made before the rule
             "2026-10-05": None,                                                       # not on S3
             "2026-11-28": ["# 2026-11-28: ...", "# " + s3d(PREFIX, "2026-11-28"), f"# {sa.PRUNE_OK}"]}
    for d, head in rules.items():
        (adir / d).mkdir()
        (adir / d / f"{d}_x.png").write_bytes(b"x")
        if head:
            (adir / f"{d}.uploaded").write_text("\n".join(head) + "\n2026-12-12 02:56:01 1 x\n")
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        sa.prune_local(adir, 3, date(2026, 12, 1), PREFIX)
    left = sa.day_folders(adir)
    check("prune: only a day marked for this prefix as all this station's (10-01); kept: a clash (10-02), "
          "another prefix (10-03), a marker that does not say (10-04), not on S3 (10-05), a recent day (11-28)",
          left == ["2026-10-02", "2026-10-03", "2026-10-04", "2026-10-05", "2026-11-28"]
          and (adir / "2026-10-01.uploaded").exists() and "removed 1 local day folder(s)" in buf.getvalue()
          and "NOTE: DEM archive: 3 day folder(s) older than 3 days kept (2026-10-02 first)" in buf.getvalue(),
          (left, buf.getvalue()))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        sa.prune_local(adir, 3, date(2026, 12, 1), "")
    check("prune without a prefix: nothing removed", sa.day_folders(adir) == left, buf.getvalue())
    OUTPUTS.append(buf.getvalue())


def test_cap_and_local(root):
    print("i. the cap on days a run; j. no S3 prefix: local only; k. pruning")
    w = World(root, "i")
    for k in range(1, 13):
        t0 = time.time() - 600
        w.products(t0 + 60)
        rc, out = w.daily(f"2026-11-{k:02d}T20:55:00", run_start=t0, prefix="")
        if k == 1:
            check("j. no S3 prefix: the day archived, one NOTE, no aws call",
                  rc == 0 and (w.adir / "2026-11-01").is_dir() and w.calls() == []
                  and out.count("NOTE: DEM archive: no S3_ARCHIVE_PREFIX") == 1 and "WARNING" not in out, out)
    rc, out = w.daily("2026-11-13T20:55:00", run_start=time.time() - 600, prefix="s3://not a prefix/")
    check("j. a bad prefix: a WARNING, no aws call, the day still archived locally",
          rc == 0 and "WARNING: DEM archive: S3_ARCHIVE_PREFIX='s3://not a prefix/'" in out and w.calls() == []
          and (w.adir / "2026-11-13").is_dir(), out)
    # another station (it has a waterline_station.conf) given CACO-05's folder: refused, by hand too
    w2 = World(root, "j2")
    (w2.base / "waterline_station.conf").write_text("# a stand-in: only its presence is looked at\n")
    caco = "s3://cmgp-coastcam/cameras/caco-05/waterline/"
    t0 = time.time() - 600
    w2.products(t0 + 60)
    rc, out = w2.daily("2026-11-13T20:55:00", run_start=t0, prefix=caco)
    check("j. another station given CACO-05's folder: a WARNING, no aws call, the day archived locally",
          rc == 0 and f"WARNING: DEM archive: S3_ARCHIVE_PREFIX={caco} is CACO-05's folder" in out
          and w2.calls() == [] and (w2.adir / "2026-11-13").is_dir() and "NOTE" not in out, out)
    r = subprocess.run([sys.executable, str(SCRIPT), "backfill", "--base", str(w2.base), "--s3-prefix", caco,
                        "--now", "2026-12-11T21:30:00"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, env=w2.env())
    OUTPUTS.append(r.stdout)
    check("j. ... and the backfill refuses it (exit 2, nothing done)",
          r.returncode == 2 and "is CACO-05's folder" in r.stdout and w2.calls() == [], r.stdout)
    w2.reset_calls()
    t0 = time.time() - 600
    w.products(t0 + 60)
    rc, out = w.daily("2026-11-14T20:55:00", run_start=t0)
    up = sorted(p.name[:-len(".uploaded")] for p in w.adir.glob("*.uploaded"))
    check("i. 14 days waiting, cap 10: the 10 oldest uploaded, the 4 others named for the next evening",
          up == [f"2026-11-{k:02d}" for k in range(1, 11)]
          and "4 more day(s) waiting for S3 (2026-11-11 first)" in out and "WARNING" not in out, (up, out))
    w.reset_calls()
    t0 = time.time() - 600
    w.products(t0 + 60)
    rc, out = w.daily("2026-11-15T20:55:00", run_start=t0)
    up = sorted(p.name[:-len(".uploaded")] for p in w.adir.glob("*.uploaded"))
    check("... the next evening takes them (and its own day)", len(up) == 15 and "more day(s) waiting" not in out, up)
    w.reset_calls()
    # k. pruning: keep 3 days; one old day not on S3 (its marker gone, its S3 copy gone, its upload failing) stays
    (w.adir / "2026-11-02.uploaded").unlink()
    shutil.rmtree(str(w.s3 / PREFIX[len("s3://"):] / "daily/2026/2026-11-02"))
    t0 = time.time() - 600
    w.products(t0 + 60)
    w.reset_calls()
    rc, out = w.daily("2026-11-16T20:55:00", run_start=t0, mode="cp_fail_match:/2026-11-02/",
                      extra=["--keep-days", "3"])
    left = [d for d in sa.day_folders(w.adir)]
    check("k. --keep-days 3: folders older than 3 days removed only when on S3 as this station sent them "
          "(2026-11-02 is not: kept); markers kept",
          left == ["2026-11-02", "2026-11-13", "2026-11-14", "2026-11-15", "2026-11-16"]
          and (w.adir / "2026-11-01.uploaded").exists() and not (w.adir / "2026-11-01").exists()
          and (w.adir / "2026-11-16.uploaded").exists()
          and "removed 11 local day folder(s) older than 3 days" in out, (left, out))
    rc, out = w.daily("2026-11-01T21:00:00", run_start=t0, prefix="")
    check("... a pruned day is never made again (its marker says it is archived)",
          not (w.adir / "2026-11-01").exists() and "2026-11-01 already archived" in out, out)
    w.reset_calls()


def series_dem(series, end, written, grid=None):
    s = Path(series) / f"dem_{end}_7d"
    grid = grid if grid is not None else np.full((10, 12), 1.5)
    for layer, g in (("dem", grid), ("spread", grid / 10), ("count", grid * 0 + 4)):
        write_asc(f"{s}_{layer}.asc", g)
    d0 = (date.fromisoformat(end).toordinal() - 6)
    Path(f"{s}_info.json").write_text(json.dumps({"window_start": date.fromordinal(d0).isoformat(),
                                                  "window_end": end, "last_days": 7, "days": 7,
                                                  "frames": {"c1": 9}, "points": {"c1": 900}, "cell": 2.0}))
    t = datetime.fromisoformat(written).timestamp()
    for f in Path(series).glob(f"dem_{end}_7d_*"):
        os.utime(str(f), (t, t))


def test_backfill(root):
    print("l. the backfill from archive/dems; m. the blind date")
    w = World(root, "l")
    series = w.base / "archive/dems"
    series_dem(series, "2024-10-20", "2024-10-22T20:56:00")        # before the blind date: its day 2024-10-22
    series_dem(series, "2024-10-21", "2024-10-22T21:10:00")        # its usual day is the blind date: 2024-10-24
    series_dem(series, "2024-10-25", "2024-10-27T20:56:00")        # its window holds 2024-10-23: never touched
    series_dem(series, "2026-11-01", "2026-11-03T20:56:00")        # its day 2026-11-03
    series_dem(series, "2026-11-02", "2026-11-03T12:31:00")        # written the same day: its own day, 2026-11-04
    for end in ("2026-11-05", "2026-11-06", "2026-11-07"):         # rewritten weeks later (redetect_c2 --downstream)
        series_dem(series, end, "2026-12-02T10:00:00")
    series_dem(series, "2026-11-10", "2026-11-12T20:56:00", grid=np.arange(120.0).reshape(10, 12) / 50)
    (series / "change_2026-11-03_7d_to_2026-11-10_7d.png").write_bytes(b"change map to 2026-11-10")
    series_dem(series, "2026-11-14", "2026-11-16T20:56:00")        # every day near its end taken: not backfilled
    for d in ("2026-11-15", "2026-11-16", "2026-11-17", "2026-11-18"):
        (w.adir).mkdir(parents=True, exist_ok=True)
        (w.adir / f"{d}.uploaded").write_text(f"# {d}: (a pruned day)\n# {PREFIX}daily/2026/{d}/\n")
    series_dem(series, "2026-11-20", "2026-11-22T20:56:00")        # already in a live day folder
    series_dem(series, "2026-11-25", "2026-11-27T20:56:00")        # its usual day has a live folder: 2026-11-28
    series_dem(series, "2026-12-08", "2026-12-10T20:56:00")        # its day is yesterday: backfilled
    series_dem(series, "2026-12-09", "2026-12-11T12:31:00")        # its day is today: the evening run's
    live = w.adir / "2026-11-22"
    live.mkdir(parents=True)
    (live / "2026-11-22_manifest.json").write_text(json.dumps({"dem": {"window_last_day": "2026-11-20"}}))
    other = w.adir / "2026-11-27"
    other.mkdir()
    (other / "2026-11-27_manifest.json").write_text(json.dumps({"dem": {"window_last_day": "2026-11-24"}}))
    keep = snapshot(w.adir)
    plan = ["2024-10-22", "2024-10-24", "2026-11-03", "2026-11-04", "2026-11-07", "2026-11-08", "2026-11-09",
            "2026-11-12", "2026-11-28", "2026-12-10"]
    base_argv = [sys.executable, str(SCRIPT), "backfill", "--base", str(w.base), "--now", "2026-12-11T21:30:00",
                 "--aws", "aws"]
    r = subprocess.run(base_argv + ["--dry-run"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, env=w.env())
    OUTPUTS.append(r.stdout)
    check("--dry-run without --s3-prefix: the days and the size, the uploads' estimate all the same, nothing "
          "written",
          r.returncode == 0 and "10 day(s) to make (2024-10-22 to 2026-12-10)" in r.stdout
          and "no --s3-prefix: this command uploads nothing" in r.stdout
          and re.search(r"with a prefix: 12 day\(s\), about \d+\.\d MB, \d+ aws calls", r.stdout)
          and "nothing written" in r.stdout and snapshot(w.adir) == keep and w.calls() == [], r.stdout)
    r = subprocess.run(base_argv + ["--s3-prefix", PREFIX, "--dry-run"], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, env=w.env())
    OUTPUTS.append(r.stdout)
    check("--dry-run: every window its own day (its end + 2), each listed with its window; the days already made "
          "and waiting for S3; the upload's size and calls; nothing written, no aws call",
          r.returncode == 0 and "10 day(s) to make (2024-10-22 to 2026-12-10)" in r.stdout
          and all(f"  {d} <- dem_" in r.stdout for d in plan)
          and "  2026-11-12 <- dem_2026-11-10_7d (window 2026-11-04 to 2026-11-10; its end + 2 days; 6 files" in r.stdout
          and "already made and not yet on S3 under " + PREFIX + ": 2 day(s) (2026-11-22 to 2026-11-27" in r.stdout
          and re.search(r"upload \(never overwriting\) to .*: 12 day\(s\), about \d+\.\d MB, \d+ aws calls", r.stdout)
          and re.search(r"about \d+\.\d MB", r.stdout) and "nothing written" in r.stdout
          and snapshot(w.adir) == keep and w.calls() == [], r.stdout)
    check("... windows rewritten weeks later each keep their own day (never the rewrite's date), said; two windows "
          "written the same day each have theirs",
          "  2026-11-07 <- dem_2026-11-05_7d (window 2026-10-30 to 2026-11-05; its end + 2 days; " in r.stdout
          and "  2026-11-09 <- dem_2026-11-07_7d (" in r.stdout and r.stdout.count("its file rewritten 2026-12-02") == 3
          and "  2026-11-03 <- dem_2026-11-01_7d (" in r.stdout and "  2026-11-04 <- dem_2026-11-02_7d (" in r.stdout
          and "2026-12-02 <-" not in r.stdout, r.stdout)
    check("... a taken usual day: the next free one (2026-11-28 for the window ending 2026-11-25); none free near "
          "its end: skipped and said; already archived; today's",
          "  2026-11-28 <- dem_2026-11-25_7d (window 2026-11-19 to 2026-11-25; its end + 3 days (its usual day not "
          "free)" in r.stdout
          and "skipped 2026-11-14: no free day for it (2026-11-15 to 2026-11-18 each have a folder or a marker)" in r.stdout
          and "skipped 2026-11-20: its window is already in day 2026-11-22" in r.stdout
          and "skipped 2026-12-09: its day (2026-12-11, the window's end + 2 days) is not over" in r.stdout
          and "3 window(s) skipped" in r.stdout, r.stdout)
    check("... the blind date: never a day (2024-10-21's window goes to 2024-10-24), a window holding it never "
          "named", "  2024-10-24 <- dem_2024-10-21_7d (" in r.stdout and not re.search(r"2024-10-2[35-9]|20241023", r.stdout),
          r.stdout)
    base_argv += ["--s3-prefix", PREFIX]
    # the cron's lock held: refused
    lockf = open(str(w.base / ".timex_cron.lock"), "a")
    fcntl.flock(lockf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    r = subprocess.run(base_argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       env=w.env())
    OUTPUTS.append(r.stdout)
    check("the cron's lock held: refused (exit 3), nothing written", r.returncode == 3 and "holds" in r.stdout
          and snapshot(w.adir) == keep, r.stdout)
    lockf.close()
    r = subprocess.run(base_argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       env=w.env())
    OUTPUTS.append(r.stdout)
    made = sorted(d for d in sa.day_folders(w.adir))
    check("the backfill: the 10 days made, the existing folders untouched",
          r.returncode == 0 and made == sorted(plan + ["2026-11-22", "2026-11-27"])
          and all(snapshot(w.adir).get(k) == v for k, v in keep.items()), (made, r.stdout))
    d = "2026-11-12"
    names = sorted(os.listdir(w.adir / d)) if (w.adir / d).exists() else []
    m = manifest(w, d) if names else {}
    check("a backfilled day: the three grids as GeoTIFF, the info.json, the change map ending on its window and "
          "the manifest, dated names",
          names == [f"{d}_change_2026-11-03_7d_to_2026-11-10_7d.png", f"{d}_{STEM}_count.tif", f"{d}_{STEM}_dem.tif",
                    f"{d}_{STEM}_info.json", f"{d}_{STEM}_spread.tif", f"{d}_manifest.json"]
          and (w.adir / d / names[0]).read_bytes() == b"change map to 2026-11-10", names)
    check("... its manifest: backfilled from archive/dems, the change map, no pictures, its day the end + 2, the "
          "window, the source, sha256 that match",
          m.get("kind") == "backfill" and m.get("source") == "archive/dems/dem_2026-11-10_7d"
          and any("and the change map ending on it" in n and "no page, map or photo pictures" in n
                  for n in m.get("notes", []))
          and any("the day is the window's end + 2 days" in n for n in m.get("notes", []))
          and m.get("day_after_window_end") == 2
          and m["dem"]["window_last_day"] == "2026-11-10" and m["dem"]["window_first_day"] == "2026-11-04"
          and all(f["sha256"] == sha(w.adir / d / f["name"]) for f in m.get("files", [])), m)
    data, _ = read_tiff(w.adir / d / f"{d}_{STEM}_dem.tif")
    check("... its DEM GeoTIFF holds the series grid", np.allclose(data, np.arange(120.0).reshape(10, 12) / 50, atol=1e-3))
    m7 = manifest(w, "2026-11-07")
    check("a window rewritten later: its own day, its manifest says when its grids were written (the rewrite's)",
          m7["source"] == "archive/dems/dem_2026-11-05_7d" and m7["source_written_local"].startswith("2026-12-02")
          and any("after its day: they are that rewrite's" in n for n in m7["notes"]), m7.get("notes"))
    check("the window ending 2026-11-25: day 2026-11-28 (end + 3), said",
          manifest(w, "2026-11-28")["day_after_window_end"] == 3
          and manifest(w, "2026-11-28")["source"] == "archive/dems/dem_2026-11-25_7d")
    check("uploaded with the same rule: every backfilled day on S3 and marked; the existing local folders too",
          all(w.s3_files(x) == sorted(os.listdir(w.adir / x)) for x in plan)
          and all((w.adir / f"{x}.uploaded").exists() for x in made), r.stdout)
    w.reset_calls()
    r = subprocess.run(base_argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       env=w.env())
    OUTPUTS.append(r.stdout)
    check("run again: nothing made, nothing uploaded, no aws call",
          r.returncode == 0 and "0 day folder(s) made" in r.stdout and w.calls() == [], r.stdout)
    w.reset_calls()

    # m. the blind date
    tree = ast.parse((HERE / "survey_products.py").read_text())
    held = [ast.literal_eval(k) for n in tree.body if isinstance(n, ast.Assign)
            and any(getattr(x, "id", "") == "BLIND_DATES" for x in n.targets) for k in n.value.keys]
    check("m. the blind date here is survey_products.py's BLIND_DATES (one date: 2024-10-23)",
          held == [sa.BLIND_DATE] == ["2024-10-23"] and sa.BLIND_COMPACT == "20241023", held)
    seen = []
    got = sa.series_candidates(series, 7, date(2024, 10, 1), date(2024, 11, 10),
                               exists=lambda p: seen.append(p) or os.path.exists(p))
    check("m. the backfill's walk never forms a name of a window holding 2024-10-23 (23..29 Oct)",
          seen and not any("2024-10-2" + x in p for p in seen for x in "3456789")
          and got == [date(2024, 10, 20), date(2024, 10, 21)], (got, [p for p in seen if "2024-10-2" in p]))
    w2 = World(root, "m")
    t0 = time.time() - 600
    w2.products(t0 + 60)
    rc, out = w2.daily("2024-10-23T20:55:00", run_start=t0)
    check("m. a run dated 2024-10-23: never archived (a NOTE)", rc == 0 and not (w2.adir / "2024-10-23").exists()
          and "blind date 2024-10-23: never archived" in out, out)
    w2.products(t0 + 60, win=("2024-10-20", "2024-10-26"))
    rc, out = w2.daily("2024-10-28T20:55:00", run_start=t0)
    check("m. a window holding 2024-10-23: never archived", rc == 0 and not (w2.adir / "2024-10-28").exists()
          and "blind date" in out, out)
    held = Path(root) / "m_never_there" / "CACO05_c1_20241023_EO.yaml"
    recs = sa.calibration_records([held, w2.base / "calibration" / CAL[0]])
    check("m. a calibration named for the blind date is never opened (not even looked for)",
          recs[0] == {"file": held.name, "sha256": None, "note": "not read: named for the blind date"}
          and recs[1]["sha256"] == sha(w2.base / "calibration" / CAL[0]), recs)
    w2.reset_calls()


def test_aws_calls():
    print("n. aws: only `s3 ls URL` and `s3 cp LOCAL s3://KEY`, ever")
    under = lambda u: u.startswith((PREFIX + "daily/", PREFIX_OLD + "daily/"))      # noqa: E731
    bad = [c for c in ALL_CALLS
           if not (c[:2] == ["s3", "ls"] and len(c) == 3 and under(c[2])
                   or c[:2] == ["s3", "cp"] and [a for a in c[2:] if a.startswith("--")] == ["--only-show-errors", "--no-progress"]
                   and len(c) == 6 and not c[4].startswith("s3://") and under(c[5]))
           or any(a in ("rm", "mv", "sync", "--delete", "--recursive") for a in c)
           or any("caco-05/waterline/" in a and a.startswith("s3://cmgp-coastcam") for a in c)]
    check(f"every recorded call ({len(ALL_CALLS)}) is a listing or one file up, under the prefix's daily/ (never "
          "CACO-05's real folder)", len(ALL_CALLS) > 100 and not bad, bad[:5])
    refused = 0
    for args in (["s3", "rm", PREFIX + "daily/x"], ["s3", "sync", "/tmp", PREFIX], ["s3", "mv", "/tmp/x", PREFIX + "x"],
                 ["s3", "cp", "--recursive", "/tmp", PREFIX + "daily/"], ["s3", "cp", PREFIX + "daily/x", "/tmp/x"],
                 ["s3", "ls", "--recursive", PREFIX], ["s3", "cp", "/tmp/x", PREFIX + "daily/"],
                 ["s3", "cp", "--delete", "/tmp/x", PREFIX + "daily/x"], ["s3api", "delete-object", "x"]):
        try:
            sa.aws_call("/bin/false", args, 5)
        except ValueError:
            refused += 1
    check("aws_call refuses rm, sync, mv, --recursive, a download, a folder target, --delete, s3api", refused == 9,
          refused)


def function_text(name):
    m = re.search(r"^%s\(\) \{\n.*?^\}\n" % re.escape(name), CRON, re.S | re.M)
    return m.group(0) if m else ""


def test_cron(root):
    print("o. the cron: settings, s3_archive and s3_archive_backfill, the call, the argument")
    col0 = [ln for ln in CRON.splitlines() if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", ln)]
    check("no column-0 NAME= line for the archive's settings",
          not [ln for ln in col0 if ln.split("=")[0] in ("S3_ARCHIVE_PREFIX", "ARCHIVE_AFTER_LOCAL",
                                                         "S3_ARCHIVE_MAX_DAYS", "S3_ARCHIVE_KEEP_DAYS",
                                                         "S3_ARCHIVE_AWS")])
    i_unset = CRON.find("unset S3_ARCHIVE_PREFIX ARCHIVE_AFTER_LOCAL S3_ARCHIVE_MAX_DAYS S3_ARCHIVE_KEEP_DAYS "
                        "S3_ARCHIVE_AWS\n")
    i_src = CRON.find('    . "$BASE/waterline_station.conf"')
    i_def = CRON.find(': "${ARCHIVE_AFTER_LOCAL=20:30}" "${S3_ARCHIVE_MAX_DAYS=10}" "${S3_ARCHIVE_KEEP_DAYS=}"')
    pre = re.search(r'^if \[ -f "\$BASE/waterline_station.conf" \]; then\n    : "\$\{S3_ARCHIVE_PREFIX=\}"\nelse\n'
                    r'    : "\$\{S3_ARCHIVE_PREFIX=s3://cmgp-coastcam/cameras/caco-05/waterline/\}"\nfi\n', CRON, re.M)
    check("the settings unset before the station file is read, the defaults after; CACO-05's prefix only "
          "without a station file (another station: its own or none); the aws at /usr/local/bin/aws",
          0 < i_unset < i_src < i_def and pre is not None and pre.start() > i_src
          and ': "${S3_ARCHIVE_AWS=/usr/local/bin/aws}"' in CRON, (i_unset, i_src, i_def, pre))
    fn = function_text("s3_archive")
    calls = [m.start() for m in re.finditer(r"^\s*s3_archive ", CRON, re.M)]
    i7 = CRON.find("# 7. Runup from the archived C2 timestacks")
    i7c = CRON.find("# 7c. Weekly DEM and waterline frames")
    i8 = CRON.find("# 8. Station health summary")
    check("s3_archive called once, at column 0, after every product step (the DEM, runup, the pointing log and "
          "the weekly frames: step 7d) and before the status (8), with win_rc",
          bool(fn) and len(calls) == 1 and 0 < i7 < i7c < calls[0] < i8 and CRON[calls[0] - 1] == "\n"
          and CRON[calls[0]:].startswith('s3_archive "${win_rc-}"\n')
          and "\nfi\n" in CRON[i7c:calls[0]], calls)
    i_win = CRON.find("win_rc=$?")
    check("win_rc is set in step 6b only (by the 7-day DEM's build), and only s3_archive reads it outside 6b",
          CRON.count("win_rc=") == 1 and i_win > 0, CRON.count("win_rc="))
    check("its python call: the stem, the series, the cams, the calibration, the settings, the run's start; "
          "a failure a WARNING",
          all(s in fn for s in ('--dem-rc "$1"', '--run-start "$(( $(date +%s) - SECONDS ))"',
                                '--stem "${DEM_STEM}_${DEM_WINDOW_DAYS}day"', '--series "$DEM_SERIES"',
                                '--cams "$CAMS"', '--cal "$CAL/$CAL_EO_C1"', '${CAL_EO_C2:+--cal "$CAL/$CAL_EO_C2"}',
                                '--after "$ARCHIVE_AFTER_LOCAL"', '--s3-prefix "$S3_ARCHIVE_PREFIX"',
                                '--max-days "$S3_ARCHIVE_MAX_DAYS"', '--keep-days "$S3_ARCHIVE_KEEP_DAYS"',
                                '--aws "$S3_ARCHIVE_AWS"', '|| log "WARNING: DEM archive (s3_archive.py) failed'))
          and "ERROR" not in fn, fn)

    w = World(root, "o")
    for f in ("s3_archive.py", "asc_to_geotiff.py"):        # $BASE holds the scripts, as on the station
        shutil.copy(str(HERE / f), str(w.base / f))
    t_old = time.time() - 4000
    w.products(time.time())

    def run_fn(call, extra=""):
        script = (f'set -u\nBASE="{w.base}"\nLOG="{w.base}/cron.log"\nDEM_STEM="{w.base}/dem_intertidal"\n'
                  f'DEM_WINDOW_DAYS=7\nDEM_SERIES="{w.base}/archive/dems"\nMAP_WEEK_DAYS=7\nCAMS="c1 c2"\n'
                  f'CAL="{w.base}/calibration"\nCAL_IO_C1="{CAL[0]}"\nCAL_EO_C1="{CAL[1]}"\n'
                  f'CAL_IO_C2="{CAL[2]}"\nCAL_EO_C2="{CAL[3]}"\nS3_ARCHIVE_PREFIX="{PREFIX}"\n'
                  'ARCHIVE_AFTER_LOCAL="00:00"\nS3_ARCHIVE_MAX_DAYS=10\nS3_ARCHIVE_KEEP_DAYS=""\nS3_ARCHIVE_AWS=aws\n'
                  + extra + 'log() { echo "LOG $*" >> "$LOG"; }\n' + fn + function_text("s3_archive_backfill")
                  + call + "\n")
        r = subprocess.run(["bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, env=w.env())
        log = (w.base / "cron.log").read_text() if (w.base / "cron.log").exists() else ""
        if (w.base / "cron.log").exists():
            (w.base / "cron.log").unlink()
        OUTPUTS.append(log + r.stdout)
        return r.returncode, r.stdout, log

    today = datetime.now().date().isoformat()
    rc, out, log = run_fn('s3_archive ""')
    check("the function with the real script: DEM not rebuilt -> the run's day not archived, said in the log",
          rc == 0 and f"{today} NOT archived" in log and not (w.adir / today).exists(), log)
    today = datetime.fromtimestamp(t_old).date().isoformat()        # the day of the run's start
    rc, out, log = run_fn('s3_archive 0', extra=f"SECONDS={int(time.time() - t_old)}\n")
    check("... rebuilt (exit 0): today's folder made with every product and the four calibration files, "
          "uploaded and marked",
          rc == 0 and (w.adir / today).is_dir() and (w.adir / f"{today}.uploaded").exists()
          and len(os.listdir(w.adir / today)) == len(EXPECTED)
          and [c["file"] for c in manifest(w, today)["calibration"]] == list(CAL)
          and f"DEM archive: {today} archived:" in log, log)
    rc, out, log = run_fn('s3_archive 0', extra='DEM_WINDOW_DAYS=""\n')
    check("... no window DEM (DEM_WINDOW_DAYS=\"\"): nothing run", rc == 0 and log == "", log)
    rc, out, log = run_fn('s3_archive 0', extra=f'BASE="{w.base}/nowhere"\n')
    check("... the script failing: the cron's WARNING, never ERROR",
          rc == 0 and "LOG WARNING: DEM archive (s3_archive.py) failed (see above)" in log and "ERROR" not in log, log)
    w.reset_calls()
    series_dem(w.base / "archive/dems", "2026-11-10", "2026-11-12T20:56:00")
    rc, out, log = run_fn("s3_archive_backfill")
    check("s3_archive_backfill: under the cron's lock (--have-lock), the settings; to the log and the terminal",
          rc == 0 and "DEM archive backfill: 2026-11-12 made from dem_2026-11-10_7d" in log
          and "DEM archive backfill: 2026-11-12 made from dem_2026-11-10_7d" in out
          and (w.adir / "2026-11-12.uploaded").exists(), (out, log))
    w.reset_calls()
    xb = function_text("s3_archive_backfill")
    check("... its call", '--have-lock' in xb and '--series "$DEM_SERIES"' in xb
          and '--stem-name "$(basename "$DEM_STEM")_${DEM_WINDOW_DAYS}day"' in xb
          and '--s3-prefix "$S3_ARCHIVE_PREFIX"' in xb and '| tee -a "$LOG"' in xb, xb)
    i_arg = CRON.find("    --s3-archive-backfill)\n        xt_backfill=0; xt_window=3; s3_backfill=1 ;;")
    i_branch = CRON.find('if [ "$s3_backfill" = "1" ]; then\n    s3_archive_backfill\n    log "=== run end ==="\n'
                         '    exit 0\nfi')
    i_lock = CRON.find('exec 9>"$LOCK"')
    i_det = CRON.find("# 1. Detect.")
    check("--s3-archive-backfill: accepted, run under the lock before any other step, then exit",
          i_arg > 0 and 0 < i_lock < i_branch < i_det, (i_arg, i_lock, i_branch, i_det))
    r = subprocess.run(["bash", "-n", str(HERE / "waterline_timex_cron.sh")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True)
    check("bash -n waterline_timex_cron.sh", r.returncode == 0, r.stdout)


def test_py38_and_errors():
    print("p. Python 3.8 syntax; no ERROR line in any output")
    for f in ("s3_archive.py", "test_s3_archive.py"):
        try:
            ast.parse((HERE / f).read_text(), filename=f, feature_version=(3, 8))
            ok = True
        except SyntaxError as e:
            ok = e
        check(f"{f} parses as Python 3.8", ok is True, ok)
    bad = [ln for o in OUTPUTS for ln in o.splitlines() if "ERROR" in ln]
    check(f"no line with ERROR in the {len(OUTPUTS)} outputs (station_status.py reads ERROR as ALERT)", not bad, bad[:3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", default=None, help="keep the temporary files in this folder")
    args = ap.parse_args()
    root = args.keep or tempfile.mkdtemp(prefix="test_s3_archive_")
    Path(root).mkdir(parents=True, exist_ok=True)
    try:
        test_evening(root)
        test_earlier_and_failed(root)
        test_stale_pictures(root)
        test_existing_key(root)
        test_failure_catchup(root)
        test_failures_more(root)
        test_cap_and_local(root)
        test_backfill(root)
        test_cron(root)
        test_aws_calls()
        test_py38_and_errors()
    finally:
        if not args.keep:
            for p in Path(root).rglob("*"):
                try:
                    if p.is_file():
                        p.chmod(0o644)
                except OSError:
                    pass
            shutil.rmtree(root, ignore_errors=True)
    if failures:
        print(f"\n{len(failures)} FAILED:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("\nall DEM archive tests passed")


if __name__ == "__main__":
    main()
