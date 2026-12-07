#!/usr/bin/env python3
"""
Tests For The Level-Run Filter (extract_elevation_contours.py --level-runs)
=========================================================================
Plain python3 (no pytest needed on the station):

    python3 test_level_runs.py

WHAT.
  * load_level_runs: the candidate settings file
    (diagnostics/c2_nearfield/level_run_filter.json) loads; a file with a key
    missing or extra, an even or out-of-range window, max_slope 0 or 1, an
    unknown camera, a true/false or a fractional number, or no JSON at all is
    refused, saying why.
  * level_run_mask:
      - a sloping line (0.3 rows per column, c2's slope) with a little noise:
        nothing dropped, nor one sloping the other way;
      - a level tail from column 1900: dropped from within 12 columns of
        where it starts to the line's end;
      - a level piece in the middle, at another row (over open water): that
        piece exactly;
      - a level stretch shorter than min_run: kept;
      - every other column only (a detector --step): the same tail;
      - a line shorter than the window: nothing.
  * The 54 hand-traced c2 lines of ground_truth/ (the tracing tool's padded,
    constant ends left out: those are not traced): not one column dropped
    with the candidate settings. Their padded ends, level by construction,
    are what it finds when they are left in.
  * extract_elevation_contours.py end to end, on made-up c2 and c1 frames:
      - without --level-runs: the contour file and the log the same to the
        byte as main's extractor (git history; skipped without it);
      - with it: a c2 frame's level tail dropped and counted in the log; a
        c2 frame the filter shortens is then held to --partial-min-coverage
        (25%), not --min-coverage, if it passed --min-coverage before (one
        with 41% left kept, one with 18% left not, one under 50% already
        not); a good c2 frame and a c1 frame with a level tail (the file
        names c2 only) untouched;
      - a bad settings file: exit 1 saying why, before any frame is read.
"""
import csv
import glob
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import numpy as np                          # noqa: E402
import extract_elevation_contours as X     # noqa: E402

CANDIDATE = HERE / "diagnostics" / "c2_nearfield" / "level_run_filter.json"
CANDIDATE_ENDS = HERE / "diagnostics" / "c2_nearfield" / "level_run_filter_ends.json"
BASE_COMMIT = "0f18249"     # main before the filter
failures = []


def check(name, cond, detail=""):
    print(("  ok  " if cond else "  FAIL ") + name + ("" if cond else f"  ({detail})"))
    if not cond:
        failures.append(name)


def settings():
    return X.load_level_runs(str(CANDIDATE))


def mask(columns, rows, cfg):
    return X.level_run_mask(columns, rows, cfg["window"], cfg["max_slope"], cfg["min_run"], cfg["tolerance"])


def test_load():
    print("load_level_runs")
    cfg = settings()
    check("the candidate file loads: c2 only, window 151, max_slope 0.08, min_run 150, tolerance 3",
          cfg == {"cameras": ["c2"], "window": 151, "max_slope": 0.08, "min_run": 150, "tolerance": 3.0}, cfg)
    good = json.loads(CANDIDATE.read_text())
    bad = [
        ("a key missing", {k: v for k, v in good.items() if k != "tolerance"}, "needs exactly the keys"),
        ("an extra key", dict(good, step=2), "needs exactly the keys"),
        ("an even window", dict(good, window=150), "must be odd"),
        ("a window too small", dict(good, window=11), "must be 21-801"),
        ("max_slope 0", dict(good, max_slope=0), "above 0 and below 1"),
        ("max_slope 1", dict(good, max_slope=1), "above 0 and below 1"),
        ("an unknown camera", dict(good, cameras=["c3"]), "a list of c1 and/or c2"),
        ("no cameras", dict(good, cameras=[]), "a list of c1 and/or c2"),
        ("a camera twice", dict(good, cameras=["c2", "c2"]), "a list of c1 and/or c2"),
        ("true for a number", dict(good, min_run=True), "not a whole number"),
        ("a fractional min_run", dict(good, min_run=150.5), "not a whole number"),
        ("a text number", dict(good, tolerance="3"), "not a number"),
        ("a negative tolerance", dict(good, tolerance=-1), "must be 0.0-20.0"),
        ("a list, not an object", [good], "needs exactly the keys"),
        ("a camera that is a list", dict(good, cameras=[["c2"]]), "a list of c1 and/or c2"),
    ]
    with tempfile.TemporaryDirectory() as d:
        for name, obj, why in bad:
            p = os.path.join(d, "s.json")
            with open(p, "w") as fh:
                json.dump(obj, fh)
            try:
                X.load_level_runs(p)
                got = "loaded"
            except ValueError as exc:
                got = str(exc)
            check(f"refused, saying why: {name}", why in got, got)
        p = os.path.join(d, "s.json")
        with open(p, "w") as fh:
            fh.write("{cameras: c2}")
        try:
            X.load_level_runs(p)
            got = "loaded"
        except ValueError as exc:
            got = str(exc)
        check("refused, saying why: not JSON", got.startswith("not JSON"), got)


def test_mask():
    print("level_run_mask")
    cfg = settings()
    rng = np.random.default_rng(7)
    c = np.arange(2448)
    good = 160 + 0.3 * c + rng.normal(0, 0.4, c.size)
    keep, runs = mask(c, good, cfg)
    check("a line sloping 0.3 rows per column: nothing dropped", keep.all() and runs == [], runs)
    keep, runs = mask(c, 900 - 0.3 * c + rng.normal(0, 0.4, c.size), cfg)
    check("one sloping the other way: nothing dropped", keep.all() and runs == [], runs)

    tail = good.copy()
    tail[1900:] = good[1900] + rng.normal(0, 0.2, c.size - 1900)
    keep, runs = mask(c, tail, cfg)
    first = int(np.argmin(keep))
    check("a level tail from column 1900: one run, dropped from within 12 columns of 1900 to the end",
          len(runs) == 1 and 1888 <= first <= 1900 and not keep[first:].any() and keep[:first].all()
          and runs[0][:2] == (first, 2447), (runs, first))

    piece = good.copy()
    piece[1500:2100] = 500 + rng.normal(0, 0.2, 600)
    keep, runs = mask(c, piece, cfg)
    check("a level piece over open water, columns 1500-2099: that piece exactly",
          len(runs) == 1 and runs[0][:2] == (1500, 2099) and int((~keep).sum()) == 600, runs)

    short = good.copy()
    short[1000:1120] = good[1000]
    keep, runs = mask(c, short, cfg)
    check("a level stretch of 120 columns (under min_run): kept", keep.all() and runs == [], runs)

    keep, runs = mask(c[::2], tail[::2], cfg)
    first = int(c[::2][np.argmin(keep)])
    check("every other column (a detector --step): the same tail, counted in columns",
          len(runs) == 1 and 1886 <= first <= 1900 and runs[0][1] == 2446, (runs, first))

    keep, runs = mask(np.arange(100), np.full(100, 300.0), cfg)
    check("a line shorter than the window: nothing dropped", keep.all() and runs == [], runs)

    # the review's case: a level piece 1700-2399, then the real line sloping
    # away in the last 48 columns (inside the inherited half-window)
    end = good.copy()
    end[1700:2400] = good[1700] + rng.normal(0, 0.2, 700)
    end[2400:] = end[2399] + 0.3 * (c[2400:] - 2399)
    keep, runs = mask(c, end, cfg)
    off = np.abs(end - end[1700:2400].mean()) > 2 * cfg["tolerance"]
    check("a level piece reaching into the end's half-window, then the line sloping away: the piece dropped, "
          "the end's columns over twice the tolerance off the level line kept (all 48 were dropped before)",
          len(runs) == 1 and keep[off & (c >= 2400)].all() and int(keep[2400:].sum()) >= 30
          and not keep[1700:2400].any(), (runs, int(keep[2400:].sum())))

    bad_cols = [("columns not in order", c[::-1].copy(), tail), ("a column twice", np.repeat(c[:1224], 2), tail),
                ("a row that is not a number", c, np.where(c == 2000, np.nan, tail))]
    for what, cc, rr in bad_cols:
        keep, runs = mask(cc, rr, cfg)
        check(f"{what}: nothing dropped (the detector writes every column in order)", keep.all() and runs == [],
              runs)


def unpadded(rows):
    """The hand-traced line without its constant ends (collect_ground_truth.py pads with np.interp)."""
    a, b = 0, len(rows) - 1
    while a + 1 < len(rows) and rows[a + 1] == rows[0]:
        a += 1
    while b - 1 > 0 and rows[b - 1] == rows[-1]:
        b -= 1
    return a, b + 1


def test_ground_truth():
    print("the hand-traced c2 lines (ground_truth/)")
    cfg = settings()
    files = sorted(glob.glob(str(HERE / "ground_truth" / "*.c2.*.csv")))
    dropped, padded = {}, []
    for f in files:
        with open(f) as fh:
            rd = list(csv.DictReader(fh))
        cols = np.array([int(r["Column"]) for r in rd])
        rows = np.array([float(r["Row"]) for r in rd])
        a, b = unpadded(rows)
        keep, _runs = mask(cols[a:b], rows[a:b], cfg)
        if not keep.all():
            dropped[os.path.basename(f)] = int((~keep).sum())
        keep, runs = mask(cols, rows, cfg)
        if runs:
            padded.append((os.path.basename(f)[:10], runs[0][0]))
    check(f"all {len(files)} lines (54 expected), their padded ends left out: not one column dropped",
          len(files) == 54 and not dropped, dropped)
    check("with the padded ends left in: only the two longest padded tails are found (10 Sep 16:30 from "
          "column 1927, 11 Sep 11:00 from 2251)",
          padded == [("1789057800", 1927), ("1789124400", 2251)], padded)


def name(ep, cam):
    t = datetime.fromtimestamp(ep, tz=timezone.utc)
    return f"{ep}.{t:%a.%b.%d_%H_%M_%S}.GMT.{t:%Y}.CACO05.{cam}.timex.csv"


def write_frame(folder, ep, cam, rows, sig=None, partial=False):
    sig = np.ones(len(rows), int) if sig is None else sig
    out = ["Column,Row,Confidence,Row_Precise,Peak_Sharpness,Has_Signal" + (",Partial_Line" if partial else "")]
    for c, (r, s) in enumerate(zip(rows, sig)):
        out.append(f"{c},{int(r)},0.95,{r:.3f},0.5,{s}" + (",1" if partial else ""))
    (folder / name(ep, cam)).write_text("\n".join(out) + "\n")


def run_extract(script, d, extra=()):
    out = d / "contours.csv"
    if out.exists():
        out.unlink()
    r = subprocess.run([sys.executable, str(script), str(d / "tide.csv"), "--processed-dir", str(d / "processed"),
                        "--output", str(out)] + list(extra),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, cwd=str(d))
    per = {}
    if out.exists():
        with open(out) as f:
            for row in csv.DictReader(f):
                per[row["source_file"][:10]] = per.get(row["source_file"][:10], 0) + 1
    return r.returncode, per, r.stdout, (out.read_bytes() if out.exists() else b"")


def test_extract():
    print("extract_elevation_contours.py --level-runs")
    rng = np.random.default_rng(11)
    c = np.arange(2448)
    t0 = 1796040000       # 2026-11-30 12:00 UTC
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "processed").mkdir()
        good = 160 + 0.3 * c + rng.normal(0, 0.4, c.size)
        tail = good.copy()
        tail[1900:] = good[1900] + rng.normal(0, 0.2, c.size - 1900)
        sig_tail = np.ones(c.size, int)
        sig_tail[2300:] = 0          # the end of the tail already flagged no-signal: not counted again
        mostly = good.copy()            # level from 1000: 41% left, kept at the partial floor
        mostly[1000:] = good[1000] + rng.normal(0, 0.2, c.size - 1000)
        most = good.copy()              # level from 450: 18% left, under even the partial floor
        most[450:] = good[450] + rng.normal(0, 0.2, c.size - 450)
        thin = good.copy()              # under 50% today (no signal to 1300), level from 2200
        thin[2200:] = good[2200] + rng.normal(0, 0.2, c.size - 2200)
        sig_thin = np.ones(c.size, int)
        sig_thin[:1300] = 0
        half = good.copy()              # level from 1400: 57% left (over 50%)
        half[1400:] = good[1400] + rng.normal(0, 0.2, c.size - 1400)
        # the review's case: no signal to 700, level to 1000, a 120 px cliff at
        # 1248, then 1200 good columns (49%): a frame the staircase trim leaves
        # under 50% without the filter, whose level run lies in the piece that
        # trim drops anyway -- no partial floor for it
        stair = good.copy()
        stair[:1000] = good[1000] + rng.normal(0, 0.2, 1000)
        stair[1248:] += 120
        sig_stair = np.ones(c.size, int)
        sig_stair[:700] = 0
        # under 50% only through the straightness test (no signal to 200, dead
        # straight 200-1300: 92% on raw Has_Signal, 47% kept), level from 2200
        strt = good.copy()
        strt[200:1300] = 160.0 + 0.3 * c[200:1300]
        strt[2200:] = good[2200] + rng.normal(0, 0.2, c.size - 2200)
        sig_strt = np.ones(c.size, int)
        sig_strt[:200] = 0
        # a partial line (signal to 1400) with a level stretch from 900: kept at
        # the partial floor as a partial line, not counted as kept by the level rule
        part = good.copy()
        part[900:] = good[900] + rng.normal(0, 0.2, c.size - 900)
        sig_part = np.ones(c.size, int)
        sig_part[1400:] = 0
        frames = {t0: ("c2", good), t0 + 1800: ("c2", tail), t0 + 3600: ("c2", mostly), t0 + 5400: ("c1", tail),
                  t0 + 7200: ("c2", most), t0 + 9000: ("c2", thin), t0 + 10800: ("c2", half),
                  t0 + 12600: ("c2", stair), t0 + 14400: ("c2", strt), t0 + 16200: ("c2", part)}
        sigs = {t0 + 1800: sig_tail, t0 + 9000: sig_thin, t0 + 12600: sig_stair, t0 + 14400: sig_strt,
                t0 + 16200: sig_part}
        for ep, (cam, rows) in frames.items():
            write_frame(d / "processed", ep, cam, rows, sigs.get(ep), partial=(ep == t0 + 16200))
        tide = ["time,level"] + [f"{datetime.fromtimestamp(t0 - 3600 + k * 600, tz=timezone.utc):%Y-%m-%d %H:%M:%S},"
                                 f"{0.2 + 0.01 * k:.4f}" for k in range(30)]
        (d / "tide.csv").write_text("\n".join(tide) + "\n")
        (d / "level.json").write_text(CANDIDATE.read_text())

        rc, per, log, body = run_extract(HERE / "extract_elevation_contours.py", d)
        ids = {str(ep): ep for ep in frames}
        # what the extractor keeps today, column by column (its defaults), and what the filter drops
        today, level_ok = {}, {}
        for ep, (cam, rows) in frames.items():
            sig = sigs.get(ep, np.ones(c.size, int)).astype(bool)
            k = sig & X.local_coverage_mask(sig, 120, 0.60)
            if cam == "c2":
                k &= X.straightness_mask(rows.copy(), 31, 0.05)
            today[str(ep)] = k
            level_ok[str(ep)] = mask(c, rows, settings())[0] if cam == "c2" else np.ones(c.size, bool)
        thin_id, half_id, stair_id = str(t0 + 9000), str(t0 + 10800), str(t0 + 12600)
        strt_id, part_id = str(t0 + 14400), str(t0 + 16200)
        under = (thin_id, stair_id, strt_id)
        check("without --level-runs: every frame as the extractor keeps it today (the tail frame's no-signal "
              "end left out); out, under 50%: the frame without signal to 1300, the staircase frame once trimmed "
              "(49%), the frame with a straight stretch (47%); nothing logged about level runs",
              rc == 0 and per == {k: int(v.sum()) for k, v in today.items() if k not in under}
              and per[str(t0)] == 2448 and per[str(t0 + 1800)] < 2300 and 0.40 < today[thin_id].mean() < 0.50
              and 0.40 < today[strt_id].mean() < 0.50 and "Skipped (coverage < 50%): 3 frame(s)" in log
              and "level runs" not in log, (rc, per, log[-600:]))
        try:
            old = subprocess.run(["git", "-C", str(HERE), "show", f"{BASE_COMMIT}:extract_elevation_contours.py"],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                 check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            old = None
        if old is None:
            print("  --  main's extractor not in the git history here: the byte-for-byte check is skipped")
        else:
            (d / "old_extract.py").write_text(old)
            env_path = d / "old_extract.py"
            # the old script imports its neighbours (station_env, timex_timing, ...) from HERE
            r = subprocess.run([sys.executable, "-c",
                                "import sys, runpy; sys.path.insert(0, sys.argv[1]); sys.argv = sys.argv[2:]; "
                                "runpy.run_path(sys.argv[0], run_name='__main__')",
                                str(HERE), str(env_path), str(d / "tide.csv"), "--processed-dir",
                                str(d / "processed"), "--output", str(d / "old.csv")],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, cwd=str(d))
            same = (r.returncode == 0 and (d / "old.csv").read_bytes() == body
                    and r.stdout.replace(str(d / "old.csv"), "OUT") == log.replace(str(d / "contours.csv"), "OUT"))
            check("without --level-runs: the contour file and the log the same to the byte as main's extractor",
                  same, r.stdout[-400:])

        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d, ["--level-runs", str(d / "level.json")])
        tail_id = str(t0 + 1800)
        first = int(np.argmin(level_ok[tail_id]))
        check("with --level-runs: the good c2 frame and the c1 frame with a level tail whole (the file names c2 "
              "only)", rc == 0 and per.get(str(t0)) == 2448 and per.get(str(t0 + 5400)) == 2448, (rc, per))
        check("... the c2 frame's level tail dropped from within 12 columns of 1900: its points are the columns "
              "kept today less the level run, exactly",
              1888 <= first <= 1900 and not level_ok[tail_id][first:].any()
              and per.get(tail_id) == int((today[tail_id] & level_ok[tail_id]).sum()), (per.get(tail_id), first))
        m_id, most_id = str(t0 + 3600), str(t0 + 7200)
        kept_m = int((today[m_id] & level_ok[m_id]).sum())
        check("... the c2 frame level from column 1000 (41% left once shortened) is kept, held to the "
              "partial-line floor (25%): its points the columns before the level run, exactly",
              per.get(m_id) == kept_m and 0.25 <= kept_m / c.size < 0.5, (per.get(m_id), kept_m))
        check("... the frame level from column 450 (18% left) fails even that floor; the frame under 50% "
              "today stays out, though what the filter leaves (37%) is over 25%",
              most_id not in per and thin_id not in per
              and 0.25 < (today[thin_id] & level_ok[thin_id]).mean() < 0.5, (per, log[-900:]))
        check("... the staircase frame (49% once the staircase trim has cut it, its level run in the piece cut) "
              "stays out: it would not have been used without the filter",
              stair_id not in per and not level_ok[stair_id][700:1000].all() and level_ok[stair_id][1248:].all(),
              (per, int((~level_ok[stair_id]).sum())))
        check("... the frame under 50% only through the straightness test (92% on raw Has_Signal) stays out, "
              "though what the filter leaves is over 25%",
              strt_id not in per and sig_strt.mean() > 0.9
              and 0.25 < (today[strt_id] & level_ok[strt_id]).mean() < 0.5, per)
        check("... a partial line with a level stretch: kept at the partial floor as a partial line; the frame "
              "with 57% left kept",
              per.get(part_id) == int((today[part_id] & level_ok[part_id]).sum())
              and 0.25 < per[part_id] / c.size < 0.5
              and per.get(half_id) == int((today[half_id] & level_ok[half_id]).sum()) and per[half_id] / c.size > 0.5,
              per)
        check("... the coverage skips: the four frames above (18%, under 50% today, staircase, straight)",
              "Skipped (coverage < 50%): 4 frame(s)" in log, log[-900:])
        cut = [k for k in today if k != str(t0 + 5400) and (today[k] & ~level_ok[k]).any()]
        n_trim = sum(int((today[k] & ~level_ok[k]).sum()) for k in cut)
        want = [f"Trimmed (level runs)     : {n_trim} column(s) in {len(cut)} frame(s) of c2 -- 150+ columns flatter than "
                f"0.08 rows per column (151-column fits; --level-runs {d / 'level.json'}), where the line ran on flat",
                "Kept (shortened by level runs): 1 frame(s) under 50% coverage once their level runs were dropped, "
                "held to 25% as a partial line is"]
        got = [ln for ln in log.splitlines() if ln.startswith(("Trimmed (level runs)", "Kept (shortened"))]
        check("... the log counts the columns trimmed (not those already left out as no-signal), the frames, "
              "and the one frame kept only at the partial floor (not the partial line, not the 57% one)",
              got == want and len(cut) == 8 and n_trim < sum(int((~level_ok[k]).sum()) for k in cut), (got, want))
        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d,
                                      ["--level-runs", str(d / "level.json"), "--include-no-signal"])
        check("with --include-no-signal: a NOTE that it is not applied, every frame whole",
              rc == 0 and "NOTE: --level-runs " in log and "not applied with --include-no-signal" in log
              and per == {k: 2448 for k in ids}, (per, log[-400:]))
        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d,
                                      ["--level-runs", str(d / "level.json"), "--partial-min-coverage", "0.45"])
        check("--partial-min-coverage 0.45: the frame with 41% left once shortened is out too",
              rc == 0 and m_id not in per and tail_id in per, per)
        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d,
                                      ["--level-runs", str(d / "level.json"), "--partial-min-coverage", "0.6"])
        check("--partial-min-coverage 0.6 (over --min-coverage): never more than --min-coverage, so the frame "
              "with 57% left once shortened is kept",
              rc == 0 and half_id in per and m_id not in per, per)

        (d / "bad.json").write_text('{"cameras": ["c2"]}')
        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d, ["--level-runs", str(d / "bad.json")])
        check("a bad settings file: exit 1 saying why, before any frame is read",
              rc == 1 and "ERROR: --level-runs " in log and "needs exactly the keys" in log
              and "processed shoreline file" not in log, log[-400:])
        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d, ["--level-runs", str(d / "none.json")])
        check("a missing settings file: exit 1 saying so", rc == 1 and "ERROR: --level-runs " in log, log[-300:])


def test_station_file():
    print("level_run_filter.json in the waterline folder (when it is installed)")
    f = HERE / "level_run_filter.json"
    if not f.exists():
        print("  --  not installed (the filter is off): nothing to check")
        return
    try:
        cfg = X.load_level_runs(str(f))
        ok = True
    except ValueError as exc:
        cfg, ok = str(exc), False
    check("it loads (a bad file would stop the cron's contour step)", ok, cfg)
    cands = {c.name: X.load_level_runs(str(c)) for c in (CANDIDATE, CANDIDATE_ENDS)}
    check("it is one of the candidates the read-only test on CACO-05 ran (diagnostics/c2_nearfield/"
          "level_run_filter.json, or level_run_filter_ends.json with the level-end rule)",
          ok and cfg in cands.values(), (cfg, cands))


def test_ends():
    print("the level-end rule (end_side, end_window, end_min_run; level_filter)")
    ends = X.load_level_runs(str(CANDIDATE_ENDS))
    check("the ends candidate loads: the long-run settings of level_run_filter.json, plus the right end, "
          "31-column fits, 40 kept columns",
          ends == dict(settings(), end_side="right", end_window=31, end_min_run=40), ends)
    good = json.loads(CANDIDATE_ENDS.read_text())
    bad = [("two of the three end keys", {k: v for k, v in good.items() if k != "end_min_run"}, "optionally all of"),
           ("an unknown end side", dict(good, end_side="near"), '"right" or "left"'),
           ("an even end window", dict(good, end_window=30), "must be odd"),
           ("an end window too small", dict(good, end_window=9), "must be 11-201"),
           ("an end run too short", dict(good, end_min_run=10), "must be 20-1000")]
    with tempfile.TemporaryDirectory() as d:
        for what, obj, why in bad:
            p = os.path.join(d, "s.json")
            with open(p, "w") as fh:
                json.dump(obj, fh)
            try:
                X.load_level_runs(p)
                got = "loaded"
            except ValueError as exc:
                got = str(exc)
            check(f"refused, saying why: {what}", why in got, got)

    rng = np.random.default_rng(4)
    c = np.arange(2448)
    good_line = 160 + 0.3 * c + rng.normal(0, 0.4, c.size)
    allk = np.ones(c.size, bool)

    def run(rows, cfg=ends, keep=allk):
        return X.level_filter(cfg, c, rows, keep)
    ok, long_ok, runs, e = run(good_line)
    check("a sloping line: nothing dropped", ok.all() and not runs and not e, e)
    end = good_line.copy()
    end[2348:] = end[2348] + rng.normal(0, 0.2, 100)
    ok, long_ok, runs, e = run(end)
    check("a 100-column level end on the right (too short for the long runs): dropped, from within 12 columns "
          "of where it starts, as a level end",
          long_ok.all() and not runs and len(e) == 1 and 2336 <= e[0][0] <= 2348 and e[0][1] == 2447
          and not ok[2348:].any() and ok[:e[0][0]].all(), (runs, e))
    ok, long_ok, runs, e = run(end, cfg=settings())
    check("... kept without the end keys (level_filter is then level_run_mask)", ok.all() and not e, e)
    left = good_line.copy()
    left[:100] = left[100] + rng.normal(0, 0.2, 100)
    mid = good_line.copy()
    mid[1200:1300] = mid[1200] + rng.normal(0, 0.2, 100)
    check("a 100-column level end on the LEFT, and a 100-column level stretch in the middle: kept (end_side "
          "right)", run(left)[0].all() and run(mid)[0].all(), (run(left)[3], run(mid)[3]))
    k = allk.copy()
    k[2200:] = False
    e2 = good_line.copy()
    e2[2100:2200] = e2[2100] + rng.normal(0, 0.2, 100)
    ok, _l, _r, e = run(e2, keep=k)
    check("a level end just before columns not kept (no signal to the edge): the line's end, dropped",
          len(e) == 1 and e[0][1] == 2199 and not ok[2110:2200].any(), e)
    k = allk.copy()
    k[2360:2447:2] = False
    ok, _l, _r, e = run(end, keep=k)
    check("a level end only half of whose columns are kept: not dropped (under 80% kept)", not e, e)
    k = allk.copy()
    k[2388:] = False
    flat_on = good_line.copy()
    flat_on[2288:] = flat_on[2288] + rng.normal(0, 0.2, 160)
    ok, _l, _r, e = run(flat_on, keep=k)
    check("a 100-column level end whose flat runs on into 60 columns not kept (the solver's flat past the "
          "signal): dropped (the 80% is of the line's own columns)",
          len(e) == 1 and e[0][1] == 2387 and not (ok & k)[2300:].any(), e)
    k = allk.copy()
    k[2378:] = False
    ok, _l, _r, e = run(flat_on, keep=k)
    check("... with only 90 of its columns kept: dropped (90% of them is over 80%)",
          len(e) == 1 and not (ok & k)[2300:].any(), e)
    k = allk.copy()
    k[2313:] = False
    ok, _l, _r, e = run(flat_on, keep=k)
    check("... with only 25 of its columns kept (the flat on into 135 not kept; 33 with the widening): kept, "
          "under end_min_run", not e and (ok & k)[2288:2313].all(), e)
    k = allk.copy()
    k[2340:2448:10] = False
    ok, _l, _r, e = run(end, keep=k)
    check("a level end with every tenth column not kept (90% kept): dropped", len(e) == 1, e)
    stepped = good_line.copy()
    stepped[1840:1900] = stepped[1840] + rng.normal(0, 0.2, 60)
    stepped[1900:] = stepped[1840] + 30 + rng.normal(0, 0.2, 548)
    ok, long_ok, runs, e = run(stepped)
    check("a 60-column level piece just before a long level tail (30 px apart): the tail dropped by the long "
          "runs, then the piece as the line's new end",
          len(runs) == 1 and runs[0][0] >= 1895 and len(e) == 1 and 1825 <= e[0][0] <= 1845 and e[0][1] <= 1899
          and not ok[1845:].any() and ok[:e[0][0]].all() and ok[:1825].all(), (runs, e))
    lcfg = dict(ends, end_side="left")
    lefty = good_line.copy()
    lefty[:100] = lefty[100] + rng.normal(0, 0.2, 100)
    ok, _l, _r, e = run(lefty, cfg=lcfg)
    ok2 = run(end, cfg=lcfg)[0]
    check("end_side left: a 100-column level end on the left dropped, one on the right kept",
          len(e) == 1 and e[0][0] == 0 and 100 <= e[0][1] <= 112 and ok[e[0][1] + 1:].all() and ok2.all(), e)
    c2 = c[::2]
    s2 = good_line.copy()
    s2[2388:] = s2[2388] + rng.normal(0, 0.2, 60)
    e_step = X.level_filter(ends, c2, s2[::2], np.ones(c2.size, bool))[3]
    e_one = X.level_filter(ends, c, s2, allk)[3]
    check("every other column (a detector --step): a 60-column level end dropped, as with every column "
          "(end_min_run counted in columns)", len(e_step) == 1 and len(e_one) == 1, (e_step, e_one))
    short = good_line.copy()
    short[2413:] = short[2413] + rng.normal(0, 0.2, 35)
    check("a 35-column level end (under end_min_run; the rule takes level ends from about 45 columns): kept",
          run(short)[0].all(), run(short)[3])
    lost, files = 0, sorted(glob.glob(str(HERE / "ground_truth" / "*.c2.*.csv")))
    for f in files:
        with open(f) as fh:
            rd = list(csv.DictReader(fh))
        cols = np.array([int(r["Column"]) for r in rd])
        rows = np.array([float(r["Row"]) for r in rd])
        a, b = unpadded(rows)
        okg = X.level_filter(ends, cols[a:b], rows[a:b], np.ones(b - a, bool))[0]
        lost += int((~okg).sum())
    check(f"the {len(files)} hand-traced c2 lines (padded ends left out): not one column dropped with the ends "
          f"candidate", len(files) == 54 and lost == 0, lost)

    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "processed").mkdir()
        t0 = 1796040000
        frames = {t0: good_line, t0 + 1800: end, t0 + 3600: left, t0 + 5400: end}
        sig53 = np.ones(c.size, int)
        sig53[:1150] = 0                # 53% kept today; 49% once the level end is dropped
        for ep, rows in frames.items():
            write_frame(d / "processed", ep, "c2", rows, sig53 if ep == t0 + 5400 else None)
        tide = ["time,level"] + [f"{datetime.fromtimestamp(t0 - 3600 + k * 600, tz=timezone.utc):%Y-%m-%d %H:%M:%S},"
                                 f"{0.2 + 0.01 * k:.4f}" for k in range(30)]
        (d / "tide.csv").write_text("\n".join(tide) + "\n")
        (d / "ends.json").write_text(CANDIDATE_ENDS.read_text())
        (d / "level.json").write_text(CANDIDATE.read_text())
        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d, ["--level-runs", str(d / "ends.json")])
        n_end = int((~run(end)[0]).sum())
        k53 = sig53.astype(bool) & X.local_coverage_mask(sig53.astype(bool), 120, 0.60)
        n_end53 = int((k53 & ~run(end, keep=k53)[0]).sum())
        want = (f"Trimmed (level ends)     : {n_end + n_end53} column(s) in 2 frame(s) -- a level piece of 40+ kept columns "
                f"at the right end of the line (31-column fits flatter than 0.08), too short for the long runs")
        got = [ln for ln in log.splitlines() if ln.startswith(("Trimmed (level", "Kept (shortened"))]
        check("extract with the ends candidate: the level end dropped (its points exactly), the left-end and the "
              "good frame whole; the log counts it apart from the long runs",
              rc == 0 and per.get(str(t0 + 1800)) == 2448 - n_end and per.get(str(t0)) == 2448
              and per.get(str(t0 + 3600)) == 2448 and want in got
              and any(g.startswith("Trimmed (level runs)     : 0 column(s) in 0 frame(s)") for g in got), (per, got))
        check("... a frame at 53% today, 49% once its level end is dropped: kept at the partial-line floor, "
              "counted as kept by it",
              per.get(str(t0 + 5400)) == int((k53 & run(end, keep=k53)[0]).sum())
              and 0.25 < per[str(t0 + 5400)] / c.size < 0.5 and 0.5 <= k53.mean()
              and "Kept (shortened by level runs): 1 frame(s)" in log, (per, got))
        rc, per, log, _ = run_extract(HERE / "extract_elevation_contours.py", d, ["--level-runs", str(d / "level.json")])
        check("... with level_run_filter.json (no end keys): the level end kept, no level-ends line",
              rc == 0 and per.get(str(t0 + 1800)) == 2448 and "Trimmed (level ends)" not in log, per)


def main():
    test_load()
    test_station_file()
    test_mask()
    test_ground_truth()
    test_extract()
    test_ends()
    if failures:
        print(f"\n{len(failures)} FAILED:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("\nall level-run tests passed")


if __name__ == "__main__":
    main()
