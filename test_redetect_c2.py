#!/usr/bin/env python3
"""
Tests of redetect_c2.py (the c2 re-detection with detector_c2_window.json)
============================================================================
Plain python3 (no pytest), Python 3.8:

    python3 test_redetect_c2.py [--keep DIR]

Everything runs in a temporary fake BASE: a copy of the real
waterline_timex_cron.sh (its TIMING_MODE and DEM lines), the real
detector_c2_window.json, archive/images_timex with tiny stand-in pictures of
both cameras (half-hourly and extra timex), archive/processed_timex with
"old" CSVs, and a STUB waterline_detector_v5.py in the fake BASE (it clears its
input and output folders as the real one does, writes a CSV per picture that
records the run's profile, timing mode, its place in the run and its blend
predecessor, writes debug folders, discards a picture whose bytes say DISCARD,
fails on FAIL, and records its arguments). The --downstream steps call stub
dem_from_contours.py, dem_change.py and weekly_frames.py in the fake BASE.

  A  refusals: waterline_station.conf; no detector_c2_window.json; detector_c2_window.off; the cron's lock
     busy; TIMING_MODE=mid in the cron; low free space; today in the range; a waterline cron run due before
     the estimated end (19:00 and 12:10 local) -- nothing changed, no detector
  B  --dry-run: prints the plan and its time, changes nothing, never runs the detector; says when a run now
     would be refused; the NOTE on later detections older than the window file; a (stand-in) blind date left out
  C  stopped before any CSV is touched: a detector that fails; one that reports more failures than it names;
     an error during detection (named, recorded aborted); the schedule at the measured rate; SIGTERM --
     scratch removed, the lock released, the backup not restorable
  D  the run: replace (old file time kept), add (the picture's time), remove (backed up), kept on a detector
     ERROR; c1 untouched; frames outside the range untouched; the previous frame in the source folder
     (blended into the first frame, the stub's blend chained) but its CSV not replaced; :00/:30 and :15/:45 in
     separate runs; exactly the options of the cron's own detector call (read from the cron); scratch and debug
     folders removed; manifest, README (the restore command), the lock released
  E  idempotent: a second run makes a new backup and the same archive; E2 a failure while replacing CSVs,
     then --restore: the archive byte for byte
  F  --restore: a conflict refused (no --force); --downstream refused until the ground file is re-made and when
     a cron run is due, its dry run changes nothing, then the dated DEMs/change maps backed up and rebuilt with
     the cron's options (a change map not re-made removed), the final week rebuilt; a failed DEM: NOT finished,
     the same command redoes only it; --restore with a failing weekly restore: not marked restored, the same
     command finishes it; then what the cron made from the new lines meanwhile rebuilt by --downstream after
     the restore; the archive byte for byte
  G  the blind date: 2024-10-23 recognised by name or UTC day (strings only); a stand-in blind date in a range
     never given to the detector (nor as a previous frame), its CSVs untouched
STATION FILES. None are read; nothing named for the blind date is made or opened.
"""

import argparse
import csv
import fcntl
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "redetect_c2.py"
UTC = timezone.utc
FAILED = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


STUB_DETECTOR = r'''#!/usr/bin/env python3
# A stand-in for waterline_detector_v5.py (test_redetect_c2.py): records its arguments, clears its input and
# output folders, detects every *timex.jpg of --source-dir in name order with a per-camera "blend".
import argparse, json, os, re, shutil, sys, time
from pathlib import Path
ap = argparse.ArgumentParser()
for k in ("--image-suffix", "--timing-mode", "--source-dir", "--input-dir", "--output-dir", "--debug-dir",
          "--profile-json"):
    ap.add_argument(k)
a, rest = ap.parse_known_args()
src = sorted(Path(a.source_dir).rglob("*" + a.image_suffix))
dbg = Path(a.debug_dir)
rec = {"argv": sys.argv[1:], "cwd": os.getcwd(), "sources": [p.name for p in src],
       "debug_before": sorted(os.listdir(str(dbg))) if dbg.is_dir() else None,
       "env_mode": os.environ.get("TIMING_MODE")}
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps(rec) + "\n")
for d in (a.input_dir, a.output_dir):
    Path(d).mkdir(parents=True, exist_ok=True)
    for p in Path(d).iterdir():
        if p.is_file():
            p.unlink()
for p in src:
    shutil.copy2(str(p), str(Path(a.input_dir) / p.name))
prev, failed = {}, 0
tag = os.environ.get("STUB_TAG", "new")
for i, p in enumerate(sorted(Path(a.input_dir).glob("*.jpg"))):
    time.sleep(float(os.environ.get("STUB_SLEEP", "0")))
    ep = int(p.name.split(".")[0])
    cam = p.name[:-len(".timex.jpg")].split(".")[-1]
    data = p.read_bytes()
    (dbg / p.stem).mkdir(parents=True, exist_ok=True)
    (dbg / p.stem / "energy.png").write_bytes(b"x" * 100)
    if data.startswith(b"FAIL"):
        print("\nERROR\n" + str(p) + "\nboom")
        failed += 1
        continue
    if data.startswith(b"DISCARD"):
        print("DISCARDED")
        continue
    if os.environ.get("STUB_DIR_CSV") and i == 0:
        (Path(a.output_dir) / (p.stem + ".csv")).mkdir()   # an output the tool cannot copy: an error mid-detection
        continue
    # the blend is chained, as the real one: each frame stores its blended line, the next blends with that
    pv = prev.get(cam)
    blended = pv is not None and ep - pv[0] <= 2100
    chain = pv[2] + 1 if blended else 0
    prev[cam] = (ep, p.name, chain)
    (Path(a.output_dir) / (p.stem + ".csv")).write_text(
        "%s %s profile=%s mode=%s pos=%d prev=%s chain=%d\n" % (tag, p.name, Path(a.profile_json or "-").name,
                                                              a.timing_mode, i, pv[1] if blended else "none", chain))
print("Failed                     : %d" % (failed + int(os.environ.get("STUB_FAILED_EXTRA", "0"))))
sys.exit(int(os.environ.get("STUB_RC", "0")))
'''

STUB_DEM = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
a = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"dem": a}) + "\n")
v = lambda k: a[a.index(k) + 1]
if v("--end-date") == os.environ.get("STUB_DEM_FAIL_DATE"):
    sys.exit(1)
s = Path(v("--series-dir")) / ("dem_%s_%sd" % (v("--end-date"), v("--last-days")))
for x in ("_dem.asc", "_spread.asc", "_count.asc", "_sigma.asc"):
    Path(str(s) + x).write_text("rebuilt " + s.name + x + "\n")
Path(str(s) + "_info.json").write_text('{"window_end": "%s"}\n' % v("--end-date"))
Path(a[1] + "_dem.asc").write_text("scratch\n")
'''

STUB_CHANGE = r'''#!/usr/bin/env python3
import json, os, sys
from datetime import date, timedelta
from pathlib import Path
a = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"change": a}) + "\n")
b = Path(a[a.index("--b") + 1])
d = b.name.split("_")[1]
ref = (date.fromisoformat(d) - timedelta(days=8)).isoformat()
if d == os.environ.get("STUB_CHANGE_NONE_DATE"):
    print("No change map this run: no adequate reference window.")
    sys.exit(0)
for x in ("_diff.asc", "_sig.asc", ".png"):
    (b.parent / ("change_%s_7d_to_%s%s" % (ref, b.name[4:], x))).write_text("rebuilt change\n")
'''

STUB_WEEKLY = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
a = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"weekly": a}) + "\n")
base = Path(a[a.index("--base") + 1])
if "--week" in a:
    for i, x in enumerate(a):
        if x == "--week":
            d = base / "archive/weekly/rebuilt" / (a[i + 1] + "_20261203T150000Z")
            k = 1
            while d.exists():
                k += 1
                d = base / "archive/weekly/rebuilt" / (a[i + 1] + "_20261203T150000Z_%d" % k)
            d.mkdir(parents=True)
            (d / "backup.json").write_text("{}\n")
            (base / "archive/weekly/frames.png").write_text("rebuilt week %s\n" % a[i + 1])
if "--restore" in a:
    if os.environ.get("STUB_WEEKLY_RESTORE_RC"):
        print("ERROR: another weekly_frames.py run is busy (logs/weekly_frames.lock): try again later")
        sys.exit(int(os.environ["STUB_WEEKLY_RESTORE_RC"]))
    (base / "archive/weekly/frames.png").write_text("old frames\n")
'''


# --------------------------------------------------------------------------------------------
# the fake BASE
# --------------------------------------------------------------------------------------------

def ep_of(s):
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=UTC).timestamp())


def photo_name(ep, cam):
    t = datetime.fromtimestamp(ep, UTC)
    return f"{ep}.{t:%a.%b.%d_%H_%M_%S}.GMT.{t:%Y}.CACO05.{cam}.timex.jpg"


def days(a, b):
    d0 = datetime.strptime(a, "%Y-%m-%d").date()
    out = []
    while d0.isoformat() <= b:
        out.append(d0.isoformat())
        d0 += timedelta(days=1)
    return out


def make_base(tmp):
    base = Path(tmp) / "base"
    img, arch = base / "archive/images_timex", base / "archive/processed_timex"
    img.mkdir(parents=True)
    arch.mkdir(parents=True)
    (base / "logs").mkdir()
    shutil.copy(str(HERE / "waterline_timex_cron.sh"), str(base))
    shutil.copy(str(HERE / "detector_c2_window.json"), str(base))
    (base / ".timex_cron.lock").write_text("")
    (base / "waterline_detector_v5.py").write_text(STUB_DETECTOR)
    (base / "dem_from_contours.py").write_text(STUB_DEM)
    (base / "dem_change.py").write_text(STUB_CHANGE)
    (base / "weekly_frames.py").write_text(STUB_WEEKLY)
    F = {}                                                     # name -> what it is

    def photo(when, cam, content=None, old_csv=True):
        ep = ep_of(when)
        n = photo_name(ep, cam)
        p = img / n
        p.write_bytes(content if content is not None else b"JPG " + n.encode())
        os.utime(str(p), (ep + 610, ep + 610))
        if old_csv:
            c = arch / (n[:-4] + ".csv")
            c.write_text("old " + n + "\n")
            os.utime(str(c), (ep + 900, ep + 900))
        F[when + " " + cam] = n
        return n

    photo("2026-11-22 23:30", "c2")                            # the previous frame of 23 Nov's first (outside)
    photo("2026-11-22 23:30", "c1")
    for d in days("2026-11-23", "2026-12-02"):
        for hm in ("00:00", "12:00", "12:30", "13:00", "23:30"):
            for cam in ("c1", "c2"):
                photo(f"{d} {hm}", cam, old_csv=not (cam == "c2" and hm == "12:30" and d == "2026-11-25"))
        if d >= "2026-12-01":
            for hm in ("00:15", "12:15", "12:45", "13:15"):
                for cam in ("c1", "c2"):
                    photo(f"{d} {hm}", cam, old_csv=(hm != "12:45"))
    photo("2026-11-30 23:45", "c2")                            # an extra frame: the previous one of 1 Dec 00:15
    # special cases (all inside the range unless said)
    photo("2026-11-26 14:00", "c2", content=b"DISCARD")         # new run discards it: old CSV removed
    photo("2026-11-26 14:30", "c2", content=b"FAIL")            # detector ERROR: old CSV kept
    photo("2026-11-27 14:00", "c2", content=b"")                # empty picture: skipped, CSV untouched
    photo("2026-11-27 14:30", "c2", content=b"DISCARD", old_csv=False)   # nothing before, nothing after
    orphan = arch / (photo_name(ep_of("2026-11-28 14:00"), "c2")[:-4] + ".csv")
    orphan.write_text("old orphan\n")                          # a c2 CSV of the range with no picture
    return base, F


def tree(root, sub=""):
    out = {}
    r = Path(root) / sub
    for dp, dn, fn in os.walk(str(r)):
        for n in fn:
            p = Path(dp) / n
            st = p.stat()
            out[str(p.relative_to(root))] = (p.read_bytes(), st.st_mtime_ns)
    return out


NOW_LOCAL = "2026-12-03T21:15:00"          # the NUC's local time the tests run at: after the 20:55 cron run


def tool_argv(base, args, now_local=NOW_LOCAL):
    return [sys.executable, str(TOOL), "--base", str(base)] + args + ["--now-local", now_local]


def tool_env(stub_log, env_extra=None):
    env = dict(os.environ, STUB_LOG=str(stub_log))
    env.pop("TIMING_MODE", None)
    env.update(env_extra or {})
    return env


def run(base, args, stub_log, env_extra=None, stdin=None, now_local=NOW_LOCAL):
    p = subprocess.run(tool_argv(base, args, now_local), env=tool_env(stub_log, env_extra),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       input=stdin if stdin is not None else "")
    return p.returncode, p.stdout


def cron_detector_options(base):
    """The options of the cron's extra-timex detector call (waterline_timex_cron.sh, the indented call with
    --source-dir), with $TIMING_MODE and CACO-05's DETECTOR_ARGS (the c2 window) filled in. -> {option: value}."""
    txt = (HERE / "waterline_timex_cron.sh").read_text()
    lines = txt.splitlines()
    i = [k for k, ln in enumerate(lines) if re.match(r"^\s+python3 waterline_detector_v5\.py \\$", ln)][0]
    call = []
    for ln in lines[i + 1:]:
        call.append(ln.rstrip("\\").strip())
        if "$DETECTOR_ARGS" in ln:
            break
    toks = shlex.split(" ".join(call).split(">>")[0].replace("$DETECTOR_ARGS", "DETECTOR_ARGS"))
    mode = re.search(r"^TIMING_MODE=(\w+)$", txt, re.M).group(1)
    win = re.search(r'^\s+DETECTOR_ARGS="\$\{DETECTOR_ARGS:\+\$DETECTOR_ARGS \}(--profile-json \S+)"$', txt, re.M).group(1)
    toks = [x for t in toks for x in (win.replace("$BASE", str(base)).split() if t == "DETECTOR_ARGS" else [t])]
    out = {}
    for k in range(0, len(toks), 2):
        out[toks[k]] = toks[k + 1].replace("$TIMING_MODE", mode)
    return out


def calls(stub_log):
    if not Path(stub_log).exists():
        return []
    return [json.loads(x) for x in Path(stub_log).read_text().splitlines() if x.strip()]


def csvp(base, F, key):
    return base / "archive/processed_timex" / (F[key][:-4] + ".csv")


def stamp_in(out):
    m = re.search(r"backup folder: archive/redetect_backup/(\S+)", out)
    return m.group(1) if m else None


def lock_is_free(base):
    with open(str(base / ".timex_cron.lock"), "a") as f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return True


# --------------------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="build the fake BASE here and leave it")
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix="redetect_test_")
    Path(tmp).mkdir(parents=True, exist_ok=True)
    t_all = time.time()
    try:
        tests(Path(tmp))
    finally:
        if not a.keep:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{str(len(FAILED)) + ' check(s) FAILED' if FAILED else 'all redetect_c2 tests passed'} "
          f"({time.time() - t_all:.0f} s)")
    return 1 if FAILED else 0


def tests(tmp):
    base, F = make_base(tmp)
    log = tmp / "stub_calls.jsonl"
    R = ["--from", "2026-11-23", "--to", "2026-12-01"]
    S0 = tree(base)

    print("A refusals")
    for what, setup, undo, want in (
            ("waterline_station.conf", lambda: (base / "waterline_station.conf").write_text('CAMS="c1"\n'),
             lambda: (base / "waterline_station.conf").unlink(), "CACO-05 only"),
            ("no detector_c2_window.json", lambda: (base / "detector_c2_window.json").rename(base / "w.json"),
             lambda: (base / "w.json").rename(base / "detector_c2_window.json"), "no detector_c2_window.json"),
            ("detector_c2_window.off", lambda: (base / "detector_c2_window.off").write_text(""),
             lambda: (base / "detector_c2_window.off").unlink(), "switched off"),
            ("TIMING_MODE=mid", lambda: (base / "waterline_timex_cron.sh").write_text(
                (HERE / "waterline_timex_cron.sh").read_text().replace("\nTIMING_MODE=legacy\n", "\nTIMING_MODE=mid\n")),
             lambda: shutil.copy2(str(HERE / "waterline_timex_cron.sh"), str(base / "waterline_timex_cron.sh")),
             "TIMING_MODE=mid")):
        setup()
        rc, out = run(base, R + ["--yes"], log)
        undo()
        check(rc == 2 and want in out and "nothing done" in out and not calls(log), f"{what}: refused ({rc})")
    rc, out = run(base, R + ["--yes", "--min-free-gb", "1e12"], log)
    check(rc == 2 and "GB free" in out and not calls(log), "low free space: refused")
    rc, out = run(base, ["--from", "2026-11-23", "--to", "2099-01-01", "--yes"], log)
    check(rc == 2 and "only complete UTC days" in out and not calls(log), "a range reaching today: refused")
    with open(str(base / ".timex_cron.lock"), "a") as lk:
        fcntl.flock(lk.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        rc, out = run(base, R + ["--yes"], log)
        fcntl.flock(lk.fileno(), fcntl.LOCK_UN)
    check(rc == 2 and "lock" in out and "busy" in out and not calls(log), "the cron's lock held: refused")
    rc, out = run(base, R + ["--yes"], log, now_local="2026-12-03T19:00:00")
    check(rc == 2 and "19:25 waterline_timex_cron.sh" in out and "SKIPPED" in out and "after the 20:55 run" in out
          and not calls(log) and lock_is_free(base),
          "a waterline cron run due before the run would end (19:00 local, ~26 min at 25 s a frame): refused")
    rc, out = run(base, R + ["--yes"], log, now_local="2026-12-03T12:10:00")
    check(rc == 2 and "12:30 waterline_timex_cron.sh" in out and not calls(log), "the same before the 12:30 run")
    rc, out = run(base, R, log, stdin="n\n")
    check(rc == 1 and "nothing done" in out and not calls(log), "answered N: nothing done")
    shutil.copy2(str(HERE / "waterline_timex_cron.sh"), str(base / "waterline_timex_cron.sh"))
    S0 = {k: v for k, v in S0.items() if k != "waterline_timex_cron.sh"}
    check({k: v for k, v in tree(base).items() if k != "waterline_timex_cron.sh"} == S0,
          "after every refusal the fake BASE is as it was")

    print("B dry run")
    rc, out = run(base, R + ["--dry-run"], log)
    check(rc == 0 and "DRY RUN: nothing changed" in out and not calls(log)
          and {k: v for k, v in tree(base).items() if k != "waterline_timex_cron.sh"} == S0,
          "--dry-run: rc 0, nothing changed, the detector never run")
    check(F["2026-11-22 23:30 c2"] in out and "2026-12-01  extra :15/:45" in out and "1 empty picture" in out
          and "1 c2 CSV(s) of the range with no picture" in out,
          "the plan names the previous frame, the extra runs, the empty picture, the CSV with no picture")
    check("about 26 min of detection (63 picture(s)" in out and "a run now would be refused" not in out,
          "the plan estimates the time the lock is held (63 pictures at 25 s); 21:15 local is clear of the cron")
    check("UTC days 2026-12-02..2026-12-02, after this range, were made before detector_c2_window.json" in out
          and "--from 2026-12-02 --to 2026-12-02" in out,
          "NOTE: the detections after the range made before the window was installed, and the command for them")
    rc, out = run(base, R + ["--dry-run"], log, now_local="2026-12-03T19:00:00")
    check(rc == 0 and "NOTE: a run now would be refused" in out and "19:25 waterline_timex_cron.sh" in out
          and not calls(log), "--dry-run at 19:00 local: says a run now would be refused (the 19:25 run)")
    rc, out = run(base, R + ["--dry-run", "--test-blind-date", "2026-11-28"], log)
    check(rc == 0 and "5 picture(s) of a blind date (2024-10-23, 2026-11-28) left out" in out
          and "c2 CSV(s) of the range with no picture" not in out and "  2026-11-28  " not in out,
          "a blind date's pictures (a stand-in blind date) left out of the plan, its CSV with no picture too")
    rc, out = run(base, ["--from", "2026-12-02", "--to", "2026-12-02", "--dry-run"], log)
    check(rc == 0 and "were made before detector_c2_window.json" not in out, "no NOTE when no later day is older")

    print("C a detector that fails")
    rc, out = run(base, R + ["--yes"], log, env_extra={"STUB_RC": "3"})
    st = stamp_in(out)
    check(rc == 1 and "STOPPED" in out and len(calls(log)) == 1
          and tree(base, "archive/processed_timex") == {k: v for k, v in S0.items()
                                                         if k.startswith("archive/processed_timex/")},
          "detector exit 3: stopped at its first run, no CSV touched")
    check(not (base / "work").exists() and lock_is_free(base), "scratch folder removed, the lock released")
    rc, out = run(base, ["--restore", st, "--yes"], log)
    check(rc == 2 and "aborted" in out, "its backup cannot be restored (nothing was changed)")
    shutil.rmtree(str(base / "archive/redetect_backup" / st))
    log.unlink()
    A0 = tree(base, "archive/processed_timex")

    def stopped_clean(rc, out, n_calls, what):
        st_ = stamp_in(out)
        stj = json.loads((base / "archive/redetect_backup" / st_ / "state.json").read_text()) if st_ else {}
        check(rc == 1 and len(calls(log)) == n_calls and tree(base, "archive/processed_timex") == A0
              and stj.get("status") == "aborted" and not (base / "work").exists() and lock_is_free(base),
              f"{what}: stopped, no CSV touched, recorded aborted, scratch removed, the lock released")
        rc2, out2 = run(base, ["--restore", st_, "--yes"], log)
        check(rc2 == 2 and "aborted" in out2, f"{what}: its backup cannot be restored (nothing was changed)")
        shutil.rmtree(str(base / "archive/redetect_backup" / st_), ignore_errors=True)
        log.unlink()

    rc, out = run(base, R + ["--yes"], log, env_extra={"STUB_FAILED_EXTRA": "1"})
    check("reports 1 failed picture(s) but names 0" in out, "the detector reports more failures than it names: "
          "which CSVs to keep cannot be told")
    stopped_clean(rc, out, 1, "'Failed: N' above the pictures named")
    rc, out = run(base, R + ["--yes"], log, env_extra={"STUB_DIR_CSV": "1"})
    st = stamp_in(out)
    check("STOPPED before any CSV was changed" in out and f"record: archive/redetect_backup/{st}" in out
          and "--restore" not in out, "an error during detection: says nothing changed, names its record, no restore")
    stopped_clean(rc, out, 9, "an error during detection")       # at the first frame it keeps: 30 Nov 23:45
    # the schedule again, at the rate measured: the first run takes ~1 s a picture, not the 0.01 s assumed
    rc, out = run(base, R + ["--yes", "--sec-per-frame", "0.01"], log, env_extra={"STUB_SLEEP": "1.0"},
                  now_local="2026-12-03T19:09:30")
    check("STOPPED before 2026-11-24 half-hourly" in out and "19:25 waterline_timex_cron.sh" in out,
          "a run slower than assumed: stopped before the next detector run would hold the lock into the 19:25 run")
    stopped_clean(rc, out, 1, "stopped for the schedule")
    # SIGTERM (a kill, or a hang-up without nohup) during detection
    pr = subprocess.Popen(tool_argv(base, R + ["--yes"]), env=tool_env(log, {"STUB_SLEEP": "0.5"}),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    t_end = time.time() + 60
    while not calls(log) and time.time() < t_end:
        time.sleep(0.1)
    time.sleep(0.3)
    pr.send_signal(signal.SIGTERM)
    out = pr.communicate(timeout=60)[0]
    check("Stopped" in out and "STOPPED before any CSV was changed" in out, "SIGTERM during detection: stopped")
    stopped_clean(pr.returncode, out, 1, "SIGTERM")

    print("D the run")
    arch0 = tree(base, "archive/processed_timex")
    rc, out = run(base, R + ["--yes"], log)
    st1 = stamp_in(out)
    C = calls(log)
    bdir = base / "archive/redetect_backup" / st1
    check(rc == 0 and st1 and "done:" in out, f"rc 0, backup {st1}")
    # the runs
    srcs = [c["sources"] for c in C]
    check(all(".c2.timex.jpg" in n for s in srcs for n in s), "only c2 pictures given to the detector")
    seq_ok = all(len({(int(n.split(".")[0]) % 1800) in (0,) for n in s}) == 1 for s in srcs)
    check(seq_ok and len(C) == 9 + 2, f"one run per UTC day and sequence: 9 half-hourly + 2 extra ({len(C)})")
    want = cron_detector_options(base)
    folders = ("--source-dir", "--input-dir", "--output-dir", "--debug-dir")
    opts = lambda c: {c["argv"][k]: c["argv"][k + 1] for k in range(0, len(c["argv"]), 2)}
    check(set(want) == set(folders) | {"--image-suffix", "--timing-mode", "--profile-json"}
          and want["--profile-json"] == str(base / "detector_c2_window.json") and want["--timing-mode"] == "legacy",
          f"the cron's extra-timex detector call read from waterline_timex_cron.sh ({sorted(want)})")
    check(all(len(c["argv"]) == 2 * len(opts(c)) and set(opts(c)) == set(want)
              and all(opts(c)[k] == v for k, v in want.items() if k not in folders)
              and all(opts(c)[k].startswith(str(base / "work" / "redetect_")) for k in folders)
              and c["cwd"] == str(base) and c["env_mode"] == "legacy" for c in C),
          "every run gets exactly the cron's detector options (taken from the cron), scratch folders under "
          "work/redetect_*")
    check(all(c["debug_before"] == [] for c in C), "every run starts with an empty debug folder (deleted as it goes)")
    check(not (base / "work").exists() and not (base / "debug").exists() and not (base / "processed_timex").exists()
          and not (base / "extra_timex_source").exists(), "work/ removed; the cron's debug/ and scratch never used")
    check(not (base / "logs/timex_cron.log").exists() and (bdir / "redetect.log").exists(),
          "its own log in the backup folder, never logs/timex_cron.log")
    check(lock_is_free(base), "the lock released")
    check(srcs[0][0] == F["2026-11-22 23:30 c2"] and F["2026-11-23 23:30 c2"] == srcs[1][0]
          and srcs[9][0] == F["2026-11-30 23:30 c2"] and srcs[10][0] == F["2026-11-30 23:45 c2"]
          and srcs[8] == [F["2026-11-30 23:45 c2"]],
          "each run's first source is its sequence's previous frame (<= 35 min; :15/:45 from the extra sequence)")
    # the archive
    arch1 = tree(base, "archive/processed_timex")
    c1_same = all(v == arch0[k] for k, v in arch0.items() if ".c1." in k)
    check(c1_same and sum(1 for k in arch1 if ".c1." in k) == sum(1 for k in arch0 if ".c1." in k),
          "every c1 CSV untouched (bytes and times)")
    outside = [k for k in arch0 if ".c2." in k and (k.split("/")[-1].split(".")[0] < str(ep_of("2026-11-23 00:00"))
                                                    or k.split("/")[-1].split(".")[0] >= str(ep_of("2026-12-02 00:00")))]
    check(len(outside) == 9 and all(arch1[k] == arch0[k] for k in outside),
          f"c2 CSVs outside the range untouched ({len(outside)}), the previous frame's too")
    p = csvp(base, F, "2026-11-23 00:00 c2")
    check(p.read_text().startswith("new ") and f"prev={F['2026-11-22 23:30 c2']}" in p.read_text()
          and "profile=detector_c2_window.json mode=legacy" in p.read_text(),
          "the first frame of the range blended with the previous frame (in the source folder)")
    check("chain=1" in p.read_text() and "chain=2" in csvp(base, F, "2026-11-23 13:00 c2").read_text()
          and "prev=none chain=0" in csvp(base, F, "2026-11-23 12:00 c2").read_text(),
          "the chained blend: the previous frame seeds it unblended (as at the start of each cron run), then "
          "12:00 -> 12:30 -> 13:00 chain on")
    k = str(p.relative_to(base))
    check(arch1[k][1] == arch0[k][1] and (bdir / "processed_timex" / p.name).read_bytes() == arch0[k][0]
          and (bdir / "processed_timex" / p.name).stat().st_mtime_ns == arch0[k][1],
          "replaced: the new CSV keeps the old file time; the old one in the backup (bytes and time)")
    p = csvp(base, F, "2026-11-23 23:30 c2")
    check("pos=0" not in p.read_text() and p.read_text().startswith("new "),
          "a frame that was the next day's previous frame keeps its own day's detection")
    p = csvp(base, F, "2026-11-25 12:30 c2")
    ph = base / "archive/images_timex" / F["2026-11-25 12:30 c2"]
    check(p.exists() and p.read_text().startswith("new ") and p.stat().st_mtime_ns == ph.stat().st_mtime_ns,
          "added: a frame with no CSV before gets one, with the picture's file time")
    p = csvp(base, F, "2026-12-01 12:45 c2")
    check(p.exists() and p.read_text().startswith("new "), "added: an extra frame too")
    p = csvp(base, F, "2026-11-26 14:00 c2")
    check(not p.exists() and (bdir / "processed_timex" / p.name).read_text().startswith("old "),
          "removed: a frame the new run discards, its old CSV moved to the backup")
    p = csvp(base, F, "2026-11-26 14:30 c2")
    check(p.read_text().startswith("old ") and arch1[str(p.relative_to(base))] == arch0[str(p.relative_to(base))],
          "kept: a frame the detector failed on keeps its CSV")
    p = csvp(base, F, "2026-11-27 14:00 c2")
    check(p.read_text().startswith("old "), "an empty picture: not detected, its CSV untouched")
    check(not csvp(base, F, "2026-11-27 14:30 c2").exists(), "discarded with no CSV before: none after")
    orphan = [k for k in arch0 if arch0[k][0] == b"old orphan\n"][0]
    check(arch1[orphan] == arch0[orphan], "a c2 CSV of the range with no picture: untouched")
    with open(str(bdir / "manifest.csv"), newline="") as f:
        man = list(csv.DictReader(f))
    acts = {}
    for r in man:
        acts[r["action"]] = acts.get(r["action"], 0) + 1
    check(list(man[0].keys())[:3] == ["frame", "before", "after"] and acts.get("added") == 2
          and acts.get("removed") == 1 and acts.get("kept") == 1,
          f"manifest: frame, before, after, action ({acts})")
    rd = (bdir / "README.txt").read_text()
    check(f"--restore {st1}" in rd and f"--downstream {st1}" in rd, "README names the restore and downstream commands")
    check(not any(".c1." in r["frame"] for r in man) and all(".c2." in r["csv"] for r in man), "manifest: c2 only")

    print("E idempotent")
    rc, out = run(base, R + ["--yes"], log)
    st2 = stamp_in(out)
    arch2 = tree(base, "archive/processed_timex")
    check(rc == 0 and st2 and st2 != st1 and (base / "archive/redetect_backup" / st2 / "manifest.csv").exists(),
          f"a second run: a new backup ({st2})")
    check(arch2 == arch1, "the same archive (bytes and file times)")

    print("E2 a failure while replacing CSVs, then --restore")
    victim = csvp(base, F, "2026-11-27 12:00 c2")
    vk = str(victim.relative_to(base))
    blocker = victim.parent / f".{victim.name}.redetect.tmp"
    blocker.mkdir()                                            # the tool cannot write its temporary file there
    rc, out = run(base, R + ["--yes"], log, env_extra={"STUB_TAG": "v2"})
    st3 = stamp_in(out)
    mid = tree(base, "archive/processed_timex")
    s3 = json.loads((base / "archive/redetect_backup" / st3 / "state.json").read_text())
    check(rc == 1 and "STOPPED while replacing CSVs" in out and f"--restore {st3}" in out
          and s3["status"] == "backed_up" and mid[vk] == arch2[vk]
          and mid[str(csvp(base, F, "2026-11-23 12:00 c2").relative_to(base))][0].startswith(b"v2 ")
          and mid[str(csvp(base, F, "2026-12-01 12:00 c2").relative_to(base))][0].startswith(b"new "),
          "a failure partway: the CSVs before it replaced, the rest not, recorded backed_up, the restore named")
    blocker.rmdir()
    rc, out = run(base, ["--restore", st3, "--yes"], log)
    check(rc == 0 and tree(base, "archive/processed_timex") == arch2,
          "--restore after it: the archive back byte for byte (bytes and file times)")

    print("F restore and downstream")
    # a conflict
    p = csvp(base, F, "2026-11-24 12:00 c2")
    keep = (p.read_bytes(), p.stat().st_mtime_ns)
    p.write_text("changed by hand\n")
    rc, out = run(base, ["--restore", st2, "--yes"], log)
    check(rc == 2 and "CONFLICT" in out and tree(base, "archive/processed_timex")[str(p.relative_to(base))][0]
          == b"changed by hand\n", "a CSV changed since: restore refused without --force, nothing changed")
    p.write_bytes(keep[0])
    os.utime(str(p), ns=(keep[1], keep[1]))
    # downstream
    dems, wk = base / "archive/dems", base / "archive/weekly"
    dems.mkdir()
    wk.mkdir()
    t_old = time.time() - 5 * 86400                            # made before the re-detections, as on the NUC
    for d in days("2026-11-16", "2026-12-01"):
        for x in ("_dem.asc", "_spread.asc", "_count.asc", "_sigma.asc", "_info.json"):
            (dems / f"dem_{d}_7d{x}").write_text(f"old {d}{x}\n")
        (dems / f"change_X_7d_to_{d}_7d_diff.asc").write_text("old change\n")
    for f in dems.iterdir():
        os.utime(str(f), (t_old, t_old))
    (base / "dem_intertidal_7day_info.json").write_text('{"window_end": "2026-12-01"}\n')
    (wk / "state.json").write_text(json.dumps({"weeks": {"2026-11-16": "final", "2026-11-23": "final",
                                                         "2026-11-30": "current"}}))
    (wk / "frames.png").write_text("old frames\n")
    g = base / "contour_points_ground.csv"
    g.write_text("source_file,camera,capture_time_utc,easting_utm19,offshore_hs_m\n")
    os.utime(str(g), (time.time() - 3600, time.time() - 3600))
    D0 = tree(base, "archive/dems")
    n = len(calls(log))
    rc, out = run(base, ["--downstream", st2, "--yes"], log)
    check(rc == 2 and "has not been re-made" in out and len(calls(log)) == n and tree(base, "archive/dems") == D0,
          "--downstream refused while the ground file is older than the re-detection")
    os.utime(str(g), (time.time() + 5, time.time() + 5))
    rc, out = run(base, ["--downstream", st2, "--dry-run"], log)
    check(rc == 0 and "DRY RUN" in out and len(calls(log)) == n and tree(base, "archive/dems") == D0
          and "2026-11-23, 2026-11-24" in out and "storm_watch.py --replay" in out,
          "--downstream --dry-run: the plan, nothing changed")
    rc, out = run(base, ["--downstream", st2, "--yes"], log, now_local="2026-12-03T12:20:00")
    check(rc == 2 and "12:30 waterline_timex_cron.sh" in out and len(calls(log)) == n,
          "--downstream refused when a waterline cron run is due")
    # a first attempt with a dated DEM that fails (25 Nov) and a change map not made now (26 Nov)
    rc, out = run(base, ["--downstream", st2, "--yes"], log,
                  env_extra={"STUB_DEM_FAIL_DATE": "2026-11-25", "STUB_CHANGE_NONE_DATE": "2026-11-26"})
    C = calls(log)[n:]
    dem_c = [c["dem"] for c in C if "dem" in c]
    ch_c = [c["change"] for c in C if "change" in c]
    wk_c = [c["weekly"] for c in C if "weekly" in c]
    ends = [c[c.index("--end-date") + 1] for c in dem_c]
    check(rc == 1 and "downstream NOT finished" in out and ends == days("2026-11-23", "2026-11-30"),
          f"dated DEMs rebuilt for the windows holding a re-detected day, not the newest; one failed: rc 1 ({ends})")
    c0 = dem_c[0]
    check(c0[0].endswith("contour_points_ground.csv") and "/work/redetect_" in c0[1]
          and " ".join(c0[2:]).startswith("--max-hs 1.5 --max-day-offset 0.15 --trend-note --cell 2.0 "
                                           "--min-points 3 --max-spread 0.5 --last-days 7 --end-date 2026-11-23 "
                                           f"--series-dir {dems} --no-plot"),
          "the cron's DEM options, a scratch stem (never dem_intertidal_7day)")
    check(len(ch_c) == 7 and ch_c[0][:6] == ["--series", str(dems), "--days", "7", "--b", str(dems / "dem_2026-11-23_7d")]
          and ch_c[0][6:9] == ["--rebuild", str(g), "--"] and "--trend-note" in ch_c[0],
          "the change map ending on each rebuilt DEM, as the cron runs dem_change.py")
    check(wk_c == [["rebuild", "--base", str(base), "--week", "2026-11-23", "--have-lock"]],
          "the final week 23-29 Nov rebuilt (the current week left to the daily step)")
    bk2 = base / "archive/redetect_backup" / st2 / "dems"
    check(all((bk2 / k.split("/")[-1]).read_bytes() == v[0]
              for k, v in D0.items() if any(f"_{d}_7d" in k for d in days("2026-11-23", "2026-11-30"))),
          "every dated DEM and change file rebuilt was backed up first")
    check(not (dems / "change_X_7d_to_2026-11-23_7d_diff.asc").exists()
          and (dems / "change_2026-11-15_7d_to_2026-11-23_7d_diff.asc").exists()
          and not list(dems.glob("change_*_to_2026-11-26_7d*"))
          and (dems / "change_X_7d_to_2026-11-25_7d_diff.asc").read_text() == "old change\n",
          "an old change map not re-made (another reference, or none now) removed (backed up); 25 Nov (its DEM "
          "failed) left as it was")
    check(tree(base, "archive/dems")["archive/dems/dem_2026-11-22_7d_dem.asc"] == D0["archive/dems/dem_2026-11-22_7d_dem.asc"]
          and D0["archive/dems/dem_2026-12-01_7d_dem.asc"] == tree(base, "archive/dems")["archive/dems/dem_2026-12-01_7d_dem.asc"],
          "dated DEMs before the range and the newest one untouched")
    check(not (base / "work").exists() and lock_is_free(base), "scratch removed, the lock released")
    # the same command again: only what failed is redone, the first backups kept
    n = len(calls(log))
    rc, out = run(base, ["--downstream", st2, "--yes"], log)
    C = calls(log)[n:]
    check(rc == 0 and [c["dem"][c["dem"].index("--end-date") + 1] for c in C if "dem" in c] == ["2026-11-25"]
          and not [c for c in C if "weekly" in c] and "did not finish" in out
          and (bk2 / "dem_2026-11-25_7d_dem.asc").read_text() == "old 2026-11-25_dem.asc\n"
          and "rebuilt" in (dems / "dem_2026-11-25_7d_dem.asc").read_text(),
          "--downstream again after a failure: only 25 Nov redone, the week not again, the first backup kept")
    rc, out = run(base, ["--downstream", st2, "--yes"], log)
    check(rc == 2 and "already ran" in out, "--downstream once it has finished: refused")
    # restore the second run (its downstream too), then the first: the original archive
    rc, out = run(base, ["--restore", st2, "--dry-run"], log)
    check(rc == 0 and "DRY RUN" in out and tree(base, "archive/processed_timex") == arch2, "--restore --dry-run")
    # meanwhile the cron made the next dated DEM (1 Dec, from the re-detected lines) and a newer one
    for x in ("_dem.asc", "_spread.asc", "_count.asc", "_sigma.asc", "_info.json"):
        (dems / f"dem_2026-12-01_7d{x}").write_text("cron, re-detected lines\n")
        (dems / f"dem_2026-12-02_7d{x}").write_text("cron, newest\n")
    (base / "dem_intertidal_7day_info.json").write_text('{"window_end": "2026-12-02"}\n')
    cron_made = {k for k in tree(base, "archive/dems") if "2026-12-01_7d" in k or "2026-12-02_7d" in k}
    # a weekly restore that fails (another weekly_frames.py run): not marked restored, the same command finishes it
    rc, out = run(base, ["--restore", st2, "--yes"], log, env_extra={"STUB_WEEKLY_RESTORE_RC": "1"})
    s2 = json.loads((base / "archive/redetect_backup" / st2 / "state.json").read_text())
    check(rc == 1 and "restore NOT finished" in out and "restored:" not in out and s2["status"] == "applied"
          and s2.get("restore_partial") and tree(base, "archive/processed_timex") == arch1,
          "a weekly restore that fails: rc 1, not marked restored (the CSVs back already)")
    rc, out = run(base, ["--downstream", st2, "--yes"], log)
    check(rc == 2 and "did not finish" in out, "--downstream refused while a restore is half done")
    n = len(calls(log))
    rc, out = run(base, ["--restore", st2, "--yes"], log)
    wr = [c["weekly"] for c in calls(log)[n:] if "weekly" in c]
    D1 = tree(base, "archive/dems")
    check(rc == 0 and {k: v for k, v in D1.items() if k not in cron_made} == {k: v for k, v in D0.items()
                                                                               if k not in cron_made}
          and tree(base, "archive/processed_timex") == arch1
          and wr == [["rebuild", "--base", str(base), "--restore", "archive/weekly/rebuilt/2026-11-23_20261203T150000Z",
                      "--have-lock"]],
          "restore again: the week restored, the dated DEMs and change maps back (stale ones too, new files removed)")
    check("Still made from the re-detected lines" in out and "of 2026-12-01." in out
          and f"--downstream {st2}" in out, "the restore names what the cron made from the re-detected lines since")
    # after the restore: the cron re-makes the ground file; --downstream rebuilds what is still from the new lines
    os.utime(str(g), (time.time() - 60, time.time() - 60))
    rc, out = run(base, ["--downstream", st2, "--yes"], log)
    check(rc == 2 and "since the restore" in out, "--downstream after the restore waits for the ground file")
    os.utime(str(g), (time.time() + 10, time.time() + 10))
    n = len(calls(log))
    rc, out = run(base, ["--downstream", st2, "--yes"], log)
    C = calls(log)[n:]
    check(rc == 0 and [c["dem"][c["dem"].index("--end-date") + 1] for c in C if "dem" in c] == ["2026-12-01"]
          and (base / "archive/redetect_backup" / st2 / "dems_after_restore/dem_2026-12-01_7d_dem.asc").read_text()
          == "cron, re-detected lines\n" and "rebuilt" in (dems / "dem_2026-12-01_7d_dem.asc").read_text()
          and (dems / "dem_2026-12-02_7d_dem.asc").read_text() == "cron, newest\n",
          "--downstream after the restore: only 1 Dec (made by the cron from the re-detected lines) rebuilt, backed up")
    rc, out = run(base, ["--downstream", st2, "--yes"], log)
    check(rc == 2 and "already ran after the restore" in out, "--downstream after the restore: once")
    rc, out = run(base, ["--restore", st1, "--yes"], log)
    check(rc == 0 and tree(base, "archive/processed_timex") == arch0,
          "restore of the first: archive/processed_timex back byte for byte (and file times)")
    rc, out = run(base, ["--restore", st1, "--yes"], log)
    check(rc == 2 and "restored already" in out, "a second restore refused")
    allf = tree(base)
    check(all(".c1." not in k or v == S0.get(k) for k, v in allf.items() if k.startswith("archive/")),
          "c1 never touched, end to end")

    print("G the blind date")
    sys.path.insert(0, str(HERE))
    import redetect_c2 as rd
    real = "1729695600.Wed.Oct.23_15_00_00.GMT.2024.CACO05.c2.timex.jpg"     # a name only: no such file made or opened
    bl = rd.blind_dates()
    check(bl == ("2024-10-23",) and rd.is_blind(real, None, bl) and rd.is_blind("x.c2.timex.jpg", 1729695600, bl)
          and not rd.is_blind(F["2026-11-28 12:00 c2"], ep_of("2026-11-28 12:00"), bl),
          "the blind date 2024-10-23 (weekly_frames.BLIND_DATES): by its UTC day or its name form, no other")
    n = len(calls(log))
    rc, out = run(base, ["--from", "2026-11-28", "--to", "2026-11-28", "--yes", "--test-blind-date", "2026-11-28"], log)
    check(rc == 0 and "nothing to do" in out and len(calls(log)) == n, "a range of a blind date only: nothing done")
    rc, out = run(base, ["--from", "2026-11-27", "--to", "2026-11-29", "--yes", "--test-blind-date", "2026-11-28"], log)
    stb = stamp_in(out)
    C = calls(log)[n:]
    arch_b = tree(base, "archive/processed_timex")
    b28 = [k for k in arch0 if ".Nov.28_" in k]
    check(rc == 0 and C and not any(".Nov.28_" in x for c in C for x in c["sources"])
          and all(c["sources"][0] != F["2026-11-28 23:30 c2"] for c in C)
          and len(b28) == 11 and all(arch_b[k] == arch0[k] for k in b28)
          and arch_b[str(csvp(base, F, "2026-11-29 12:00 c2").relative_to(base))][0].startswith(b"new "),
          "a stand-in blind date in the range: its pictures never given to the detector (nor as a previous frame), "
          "its CSVs untouched; the days around it re-detected")
    rc, out = run(base, ["--restore", stb, "--yes"], log)
    check(rc == 0 and tree(base, "archive/processed_timex") == arch0, "restored")

if __name__ == "__main__":
    sys.exit(main())
