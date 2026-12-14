#!/usr/bin/env python3
"""
The Day's DEM Archive, Locally And On S3 (never overwritten)
=============================================================
    python3 s3_archive.py daily --base BASE --dem-rc RC --run-start EPOCH --stem STEM ...
        the cron's step 7d (waterline_timex_cron.sh, s3_archive): every run, acts on the evening one
    python3 s3_archive.py backfill --base BASE [--dry-run] [--s3-prefix s3://.../] ...
        by hand, once: day folders from the dated window DEMs already in archive/dems
        (waterline_timex_cron.sh --s3-archive-backfill runs it with the cron's settings and lock)

WHY. The station's DEM products (the 7-day DEM, its page, map, GeoTIFF, aerial page, KMZ, the change
map, the 7-day elevation maps) are rebuilt in place three times a day, so yesterday's are gone. The owner
wants them kept, one set a day, on the AWS server, "archived so we can view change over time", and never
overwritten there.

WHAT A DAY HOLDS (the NUC's local date of the run's start; every name starts with that date, so a
downloaded file says which day it is):
  <date>_<stem>_dem.tif        the 7-day DEM (the cron's own GeoTIFF: float32, NAD83(2011) / UTM 19N on
                               CACO-05, NAVD88 heights, nodata -9999); the data for change over time
  <date>_<stem>_spread.tif     the repeat-crossing spread and the crossings per cell, the same GeoTIFF
  <date>_<stem>_count.tif      kind (asc_to_geotiff.py, in this process); a grid that cannot be converted
                               is kept as <name>.asc.gz instead
  <date>_<stem>_info.json      the DEM's own record (window, frames, points, filters)
  <date>_<stem>_dem.png, _map.png, _dem_aerial.png, _dem.kmz
                               the page, the map, the aerial page and the Google Earth file
  <date>_change_<A>_to_<B>.png the week-to-week change map (archive/dems)
  <date>_elevation_map_<cam>_7day.png   the 7-day elevation map of each camera
  <date>_manifest.json         station, run time (UTC and local), the window's first and last day,
                               frames / points / cells, the calibration files (names, sha256), the
                               repository's commit, and every file with its size and sha256
Only files written by THIS run go in (modified at or after the run's start): a picture whose step failed
this run is left out, and the manifest says so (not_archived), never an older one in its place.

WHEN. The first run to reach this step at or after ARCHIVE_AFTER_LOCAL (20:30 on the NUC's clock) on the
day it started: normally the 20:55 run, the day's last (captures end 20:59); also a 19:25 run that is still
going then (its weekly frames, step 7c, can hold the cron's lock past 20:55, and the 20:55 run is then
SKIPPED). The day is the run's start's. Only when that run rebuilt the 7-day DEM (dem_from_contours.py exit
0 or 3: the cron's own signal for dem_aerial against dem_aerial_drop). Earlier runs print one line and do
nothing. An evening run whose DEM was not rebuilt archives nothing for its day (one line says so); the
older days still waiting for S3 are still uploaded.

LOCAL ARCHIVE (the source of truth for the uploads): BASE/archive/dem_daily/<YYYY-MM-DD>/. Named for
what it holds, not for where it goes: a station without S3 keeps it too, beside archive/dems (the dated
window grids it is made from). archive/ is not in git. A day is made in a hidden scratch folder
(.tmp-<date>-<pid>) and renamed into place whole; its files are made read-only. A day folder that
exists is never replaced or added to: a second evening run (or the backfill) leaves it as it is.

S3 (S3_ARCHIVE_PREFIX; CACO-05: s3://cmgp-coastcam/cameras/caco-05/waterline/; never CACO-05's folder at
a station with a waterline_station.conf):
    <prefix>daily/<YYYY>/<YYYY-MM-DD>/<YYYY-MM-DD>_<file>
NEVER OVERWRITTEN. Per day: one `aws s3 ls` of the day's prefix, then `aws s3 cp` of each file whose key
is absent, one file at a time, the manifest last (only when every other file went up). A key already there
is never uploaded again: the same size, it is taken as uploaded; another size, a WARNING (never
overwritten, never removed). A listing line that cannot be read stops that day (a key that cannot be seen
is never written). No `sync`, `--delete`, `rm` or `mv`, ever (aws_call refuses anything but `s3 ls` and
`s3 cp` local -> s3). Only ListBucket and PutObject are needed (no GetObject / HeadObject). Each file sent
is noted in BASE/archive/dem_daily/<date>.sent; once a second listing shows every file with its size, that
listing is written to BASE/archive/dem_daily/<date>.uploaded (beside the folder, which stays as it was:
the day's S3 folder, which files this station sent, which it found there, any of another size) and later
runs skip the day, for that prefix (a marker of another prefix: the day is uploaded again to the new one).
Catch-up: every day folder without its marker, oldest first, at most S3_ARCHIVE_MAX_DAYS (10) a run. A
failure is a WARNING (never ERROR: station_status.py reads ERROR as ALERT): a listing that fails or hangs
(killed after its timeout: network, credentials) stops the uploads for the run; a file that fails stops
its day after two such files, and the next day is tried, the uploads stopping after two days in a row
fail; the next evening run takes them up again. No S3 prefix (another station whose
waterline_station.conf sets none): the local archive only, one NOTE a run.

LOCAL PRUNING (S3_ARCHIVE_KEEP_DAYS, "" = keep every day): day folders older than N days are removed only
when their .uploaded marker is for the current prefix and says every file there is the one this station
sent (none there before it, none of another size); the marker stays, so neither the cron nor the backfill
makes the day again. Any other day is kept, with a NOTE.

BACKFILL. From the dated window DEMs in archive/dems (dem_<window end>_<N>d_{dem,spread,count}.asc and
_info.json, and the change map ending on that window, change_<A>_<N>d_to_<end>_<N>d.png, when kept):
their grids as GeoTIFF, their info.json, the change map and a manifest saying "backfilled from
archive/dems: no page, map or photo pictures for this day". Every window not already in a day folder gets
its own day: its end + 2 days (the station's usual GNSS-R lag, as a live day holds the window ending about
2 days before it), else the first free one of end + 3, + 1, + 4; never the file's date (archive/dems copies
are rewritten in place, e.g. by redetect_c2.py --downstream, so a file's date can be weeks after its
window). A window whose usual day is today or later is the evening runs' (skipped); a window with no free
day is skipped and said; nothing is replaced. Then the uploads, with the same never-overwrite rule, with
no cap. --dry-run prints each day to be made, the days waiting for S3 and the size, and writes nothing.

THE BLIND DATE. 2024-10-23 is never archived, built or uploaded here: a day of that date is refused, a
window DEM whose window holds it is never looked at (the backfill walks the dates and never even forms
the name of such a file), and a calibration file named for it is never opened.

Python 3.8, standard library (numpy only through asc_to_geotiff.py, when a grid is converted).
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

BLIND_DATE = "2024-10-23"          # the blind check's date (survey_products.py BLIND_DATES): never archived
BLIND_COMPACT = "20241023"
ARCHIVE_SUBDIR = "archive/dem_daily"
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MARKER_SUFFIX = ".uploaded"
FRESH_SLACK_S = 2.0                # the run's start comes from bash's SECONDS: whole seconds
LS_TIMEOUT_S = 120
CP_TIMEOUT_S = 300
UPLOAD_BUDGET_S = 1800             # a run starts no new upload after this long (the cron holds its lock)
BACKFILL_FROM = "2024-08-01"       # the station's first calibration (CACO05 IO 20240801): no DEM before
BACKFILL_LAG_DAYS = 2              # a backfilled window's day: its end + 2 (GNSS-R runs ~2 days behind)
BACKFILL_DAY_TRIES = (2, 3, 1, 4)  # ... else the first free one of these, never before its end
CHANGE_LOOKBACK_DAYS = 60          # how far before the window's end a change map's reference may end
STATION_DEFAULT = "CACO-05"
CACO05_FOLDER = "s3://cmgp-coastcam/cameras/caco-05/"   # CACO-05's: never another station's prefix
SENT_SUFFIX = ".sent"
MAX_FILE_FAILURES = 2              # a day stops after this many files failed to go up
MAX_FAILED_DAYS = 2                # the run's uploads stop after this many days in a row failed
PRUNE_OK = "the local day folder may be removed (S3_ARCHIVE_KEEP_DAYS): yes"


def say(text):
    print(text, flush=True)


def warn(text):
    print(f"WARNING: DEM archive: {text}", flush=True)


# ---------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------

def blind_name(name):
    """True when a file or folder name is named for the blind date (2024-10-23 / 20241023)."""
    return BLIND_DATE in str(name) or BLIND_COMPACT in str(name)


def window_holds_blind(first, last):
    """True when the window first..last (ISO dates, inclusive) holds the blind date."""
    return bool(first) and bool(last) and str(first) <= BLIND_DATE <= str(last)


def sha256_file(path):
    if blind_name(Path(path).name):
        raise ValueError(f"{Path(path).name}: named for the blind date, never read")
    h = hashlib.sha256()
    with open(str(path), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_fresh(path, run_start):
    """The file exists and was written at or after the run's start (run_start None: exists)."""
    try:
        st = os.stat(str(path))
    except OSError:
        return False
    return run_start is None or st.st_mtime >= run_start - FRESH_SLACK_S


def iso_local(t):
    return datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def iso_utc(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_now(text=None):
    """The NUC's local time (aware): now, or `text` (ISO, local; the tests' --now)."""
    if text:
        return datetime.fromisoformat(text).astimezone()
    return datetime.now().astimezone()


def read_json(path):
    try:
        with open(str(path)) as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def repo_commit():
    """The commit of the checkout this script runs from, or None."""
    try:
        r = subprocess.run(["git", "-C", str(HERE), "rev-parse", "HEAD"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, universal_newlines=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    v = r.stdout.strip()
    return v if r.returncode == 0 and re.match(r"^[0-9a-f]{40}$", v) else None


def mb(n):
    return f"{n / 1e6:.1f} MB"


def tidy(text):
    """aws's message for the log: one line, short, no key-like strings, never the words ERROR/WARNING."""
    t = " ".join(str(text or "").split())
    t = re.sub(r"\b(AKIA|ASIA)[A-Z0-9]{12,}\b", "[key id]", t)
    t = re.sub(r"(?<![A-Za-z0-9/+=])[A-Za-z0-9/+=]{40}(?![A-Za-z0-9/+=])", "[secret]", t)
    t = t.replace("ERROR", "error").replace("WARNING", "warning")
    return (t[-300:] if len(t) > 300 else t) or "no message"


def valid_prefix(prefix):
    """'' (no upload) or s3://bucket/path/ (a slash added at the end). -> (prefix, problem)."""
    p = (prefix or "").strip()
    if not p:
        return "", None
    if not p.endswith("/"):
        p += "/"
    if not re.match(r"^s3://[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]/([A-Za-z0-9_.+-]+/)*$", p) or "/../" in p \
            or "/./" in p:
        return "", (f"S3_ARCHIVE_PREFIX={prefix!r} is not s3://<bucket>/<path>/ (letters, digits, _ . + - "
                    f"in the path)")
    return p, None


def day_s3_dir(prefix, day):
    return f"{prefix}daily/{day[:4]}/{day}/"


def archive_dir(base):
    return Path(base) / ARCHIVE_SUBDIR


def caco05_refused(base, prefix):
    """CACO-05's S3 folder is CACO-05's alone (the same key names at another station would take its days):
    with a waterline_station.conf in BASE (another station; CACO-05 has none) it is refused. -> why, or None."""
    if prefix and prefix.startswith(CACO05_FOLDER) and (Path(base) / "waterline_station.conf").exists():
        return (f"S3_ARCHIVE_PREFIX={prefix} is CACO-05's folder ({CACO05_FOLDER}) and this is another station "
                f"(it has a waterline_station.conf): nothing is uploaded there")
    return None


def marker_path(adir, day):
    return Path(adir) / f"{day}{MARKER_SUFFIX}"


def sent_path(adir, day):
    return Path(adir) / f"{day}{SENT_SUFFIX}"


def read_marker(adir, day):
    """The day's .uploaded marker: None (none), else {"s3dir": the day's S3 folder it was made for (None if
    unreadable), "prune_ok": every file there is the one this station sent, "head": its comment lines}."""
    p = marker_path(adir, day)
    if not p.exists():
        return None
    try:
        text = p.read_text()
    except OSError:
        return {"s3dir": None, "prune_ok": False, "head": []}
    head = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        head.append(line)
    s3dir = next((h[1:].strip() for h in head if h[1:].strip().startswith("s3://")), None)
    return {"s3dir": s3dir, "prune_ok": f"# {PRUNE_OK}" in head, "head": head}


def marked_for(adir, day, prefix):
    """The day is on S3 under this prefix (its marker was made for this prefix's day folder)."""
    m = read_marker(adir, day)
    return bool(prefix) and m is not None and m["s3dir"] == day_s3_dir(prefix, day)


def read_sent(adir, day, s3dir):
    """{name: bytes} of the files this station sent to s3dir (the .sent notes; a cut-off run's too)."""
    out = {}
    try:
        lines = sent_path(adir, day).read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        w = line.split()
        if len(w) >= 2 and w[0].startswith(s3dir) and "/" not in w[0][len(s3dir):] and w[1].isdigit():
            out[w[0][len(s3dir):]] = int(w[1])
    return out


def note_sent(adir, day, key, size):
    with open(str(sent_path(adir, day)), "a") as f:
        f.write(f"{key} {size} {iso_utc(time.time())}\n")


def day_folders(adir):
    """The day folders of the local archive (names YYYY-MM-DD), oldest first."""
    try:
        names = os.listdir(str(adir))
    except OSError:
        return []
    return sorted(n for n in names if DAY_RE.match(n) and not blind_name(n) and (Path(adir) / n).is_dir())


def clean_scratch(adir):
    """Scratch folders a killed run left (.tmp-*), older than a day."""
    try:
        names = os.listdir(str(adir))
    except OSError:
        return
    for n in names:
        p = Path(adir) / n
        if n.startswith(".tmp-") and p.is_dir():
            try:
                if time.time() - p.stat().st_mtime > 86400:
                    shutil.rmtree(str(p), ignore_errors=True)
                    say(f"DEM archive: removed {n}, left by an interrupted run")
            except OSError:
                pass


# ---------------------------------------------------------------------
# grids
# ---------------------------------------------------------------------

def grid_to_tif(asc, tif, note=""):
    """asc_to_geotiff.py's GeoTIFF of an ESRI ASCII grid (its description, EPSG and NAVD88 rule). -> cells
    with a value."""
    sys.path.insert(0, str(HERE))
    import numpy as np
    import asc_to_geotiff as a2g
    data, h = a2g.read_asc(str(asc))
    stem = Path(asc).stem
    desc = next((d for k, d in a2g.DESCRIPTIONS.items() if stem.endswith(k)), stem)
    epsg = a2g.env_epsg()
    vert = a2g.NAVD88_EPSG if stem.endswith(a2g.ELEVATION_LAYERS) else None
    a2g.write_geotiff(str(tif), data, h["xllcorner"], h["yllcorner"], h["cellsize"], epsg,
                      f"{stem}: {desc}; EPSG:{epsg}" + ("+5703 (NAVD88 height)" if vert else "")
                      + (f"; {note}" if note else ""), vertical_epsg=vert)
    return int(np.isfinite(data).sum())


def asc_header(path):
    """The six header values of an ESRI ASCII grid (lower-case keys), or {}."""
    out = {}
    try:
        with open(str(path)) as f:
            for _ in range(6):
                k, v = f.readline().split()[:2]
                out[k.lower()] = float(v)
    except (OSError, ValueError):
        return {}
    return out


def asc_cells(path):
    """Cells with a value in an ESRI ASCII grid, or None."""
    try:
        sys.path.insert(0, str(HERE))
        import numpy as np
        import asc_to_geotiff as a2g
        data, _ = a2g.read_asc(str(path))
        return int(np.isfinite(data).sum())
    except Exception:                            # noqa: BLE001 (a count for the manifest only)
        return None


def epsg_in_use():
    try:
        sys.path.insert(0, str(HERE))
        import asc_to_geotiff as a2g
        return a2g.env_epsg()
    except BaseException:                        # noqa: BLE001 (SystemExit on a bad GEOTIFF_EPSG)
        return None


# ---------------------------------------------------------------------
# one day folder
# ---------------------------------------------------------------------

class Item:
    """One file of a day: made into the scratch folder by `make(dest)`."""

    def __init__(self, name, what, make, source=None):
        self.name, self.what, self.make, self.source = name, what, make, source


def copier(src):
    def make(dest):
        shutil.copyfile(str(src), str(dest))
    return make


def grid_maker(asc, note):
    """The grid as GeoTIFF; if that fails, the .asc gzipped (the item's name then changes)."""
    def make(dest):
        grid_to_tif(asc, dest, note)
    return make


def gzip_copy(src, dest):
    with open(str(src), "rb") as fi, gzip.open(str(dest), "wb") as fo:
        shutil.copyfileobj(fi, fo)


def build_day(adir, day, items, manifest):
    """Makes adir/day from the items (in a scratch folder, renamed into place whole), with
    <day>_manifest.json last. Never replaces or adds to a folder that is there. -> (folder, manifest) or
    (None, why)."""
    final = Path(adir) / day
    if final.exists() or marker_path(adir, day).exists():
        return None, "there already"
    tmp = Path(adir) / f".tmp-{day}-{os.getpid()}"
    shutil.rmtree(str(tmp), ignore_errors=True)
    tmp.mkdir(parents=True)
    files, failed = [], {}
    try:
        for it in items:
            dest = tmp / it.name
            try:
                it.make(dest)
            except Exception as exc:                 # noqa: BLE001
                if dest.exists():
                    dest.unlink()
                if it.source is not None and str(it.source).endswith(".asc"):
                    # a grid that would not convert: kept as the .asc, gzipped
                    gz = tmp / (f"{day}_{Path(it.source).name}.gz")
                    try:
                        gzip_copy(it.source, gz)
                        files.append({"name": gz.name, "what": it.what + " (ESRI ASCII grid, gzipped: the GeoTIFF "
                                      f"could not be made: {tidy(repr(exc))})"})
                        continue
                    except OSError:
                        if gz.exists():
                            gz.unlink()
                failed[it.name] = f"could not be copied: {tidy(repr(exc))}"
                continue
            files.append({"name": it.name, "what": it.what})
        for f in files:
            p = tmp / f["name"]
            f["bytes"] = p.stat().st_size
            f["sha256"] = sha256_file(p)
        manifest["files"] = files
        if failed:
            manifest.setdefault("not_archived", {}).update(failed)
        manifest["total_bytes"] = sum(f["bytes"] for f in files)
        mname = f"{day}_manifest.json"
        with open(str(tmp / mname), "w") as fo:
            json.dump(manifest, fo, indent=1)
            fo.write("\n")
        for p in tmp.iterdir():
            p.chmod(0o444)
        if final.exists():                            # (the cron's lock makes this impossible; never replace)
            shutil.rmtree(str(tmp), ignore_errors=True)
            return None, "there already"
        os.rename(str(tmp), str(final))
    except BaseException:
        shutil.rmtree(str(tmp), ignore_errors=True)
        raise
    return final, manifest


def calibration_records(paths):
    out = []
    for p in paths:
        p = Path(p)
        rec = {"file": p.name}
        if blind_name(p.name):
            rec.update(sha256=None, note="not read: named for the blind date")
        elif not p.is_file():
            rec.update(sha256=None, note="not found")
        else:
            try:
                rec["sha256"] = sha256_file(p)
            except OSError as exc:
                rec.update(sha256=None, note=f"not read: {exc.strerror or exc}")
        out.append(rec)
    return out


# ---------------------------------------------------------------------
# aws (only `s3 ls` and `s3 cp` local -> s3; a timeout on every call)
# ---------------------------------------------------------------------

class AwsFailed(Exception):
    """An aws call failed. stop_run: the run's uploads stop (a listing: network, credentials, a hang); else only
    this day's (one of its files), and the next day may be tried."""

    def __init__(self, text, stop_run=True):
        super().__init__(text)
        self.stop_run = stop_run


def resolve_aws(aws):
    if "/" in aws:
        return aws if os.path.isfile(aws) and os.access(aws, os.X_OK) else None
    return shutil.which(aws)


def aws_call(aws, args, timeout):
    """Runs `aws s3 ls URL` or `aws s3 cp [opts] LOCAL s3://KEY`. -> (rc, stdout, stderr); raises AwsFailed
    on a timeout (the call is killed, with its process group) or when aws cannot be started."""
    words = [a for a in args if not a.startswith("--")]
    if len(words) < 3 or words[0] != "s3" or words[1] not in ("ls", "cp"):
        raise ValueError(f"refused: aws {' '.join(args)} (only 's3 ls' and 's3 cp' are ever run)")
    if any(a in ("--delete", "--recursive", "--exclude", "--include") for a in args) \
            or any(w in ("rm", "mv", "sync", "rb", "mb") for w in words[2:]):
        raise ValueError(f"refused: aws {' '.join(args)}")
    if words[1] == "cp" and (len(words) != 4 or words[2].startswith("s3://") or not words[3].startswith("s3://")
                             or words[3].endswith("/")):
        raise ValueError(f"refused: aws {' '.join(args)} (cp is only ever one local file to one S3 key)")
    env = dict(os.environ)
    env["AWS_PAGER"] = ""
    try:
        p = subprocess.Popen([aws] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL, universal_newlines=True, env=env, start_new_session=True)
    except OSError as exc:
        raise AwsFailed(f"{aws} could not be started ({exc.strerror or exc})")
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            p.kill()
        p.communicate()
        raise AwsFailed(f"aws s3 {words[1]} did not answer in {timeout:g} s (stopped)")
    return p.returncode, out, err


LS_LINE = re.compile(r"^\d{4}-\d\d-\d\d\s+\d\d:\d\d:\d\d\s+(\d+)\s+(.+?)\s*$")
PRE_LINE = re.compile(r"^\s*PRE\s+\S.*/\s*$")


def s3_listing(aws, s3dir, timeout):
    """{name: size} of the objects directly under s3dir, and the listing's text. An empty prefix is
    `aws s3 ls`'s exit 1 with nothing on stderr; anything else but exit 0 is a failure (AwsFailed). Fails
    closed: a line that is neither an object nor a folder (PRE) stops the day (a key that cannot be seen in
    the listing would otherwise look absent, and be written)."""
    rc, out, err = aws_call(aws, ["s3", "ls", s3dir], timeout)
    if rc == 1 and not err.strip() and not out.strip():
        return {}, ""
    if rc != 0:
        raise AwsFailed(f"aws s3 ls {s3dir} exited {rc}: {tidy(err)}")
    have = {}
    for line in out.splitlines():
        if not line.strip() or PRE_LINE.match(line):
            continue
        m = LS_LINE.match(line)
        if not m:
            raise AwsFailed(f"aws s3 ls {s3dir}: a line not understood ({tidy(line)[:120]}): nothing uploaded to "
                            f"that day (a key the listing does not show plainly is never written)")
        have[m.group(2)] = int(m.group(1))
    return have, out


def upload_day(adir, day, prefix, aws, timeouts, deadline):
    """Every file of adir/day to <prefix>daily/<YYYY>/<day>/ that is not there yet (the manifest last, and only
    when every other file went up); the .uploaded marker when a second listing shows all of them. -> "done" or
    "stopped" (time budget); raises AwsFailed (stop_run: a listing failed or could not be read; else one or
    more files of this day did not go up, and the next day may be tried)."""
    folder = Path(adir) / day
    s3dir = day_s3_dir(prefix, day)
    names = sorted(n for n in os.listdir(str(folder)) if (folder / n).is_file())
    mname = f"{day}_manifest.json"
    names = [n for n in names if n != mname] + ([mname] if mname in names else [])
    size = {n: (folder / n).stat().st_size for n in names}
    have, _ = s3_listing(aws, s3dir, timeouts[0])
    sent, same, clash, failed = [], [], [], []
    for n in names:
        if n in have:
            if have[n] == size[n]:
                same.append(n)
            else:
                clash.append(n)
                warn(f"{s3dir}{n} is already on S3 with another size ({have[n]} bytes there, {size[n]} here): "
                     f"NOT overwritten (never is); the local copy stays in {folder} (never pruned); compare them "
                     f"by hand")
            continue
        if n == mname and failed:
            break                                     # the manifest only once every other file is there
        if time.time() > deadline:
            say(f"DEM archive: {day}: the run's upload time ({UPLOAD_BUDGET_S // 60} min) is used up; "
                f"the next evening run goes on from here")
            return "stopped"
        try:
            rc, out, err = aws_call(aws, ["s3", "cp", "--only-show-errors", "--no-progress", str(folder / n),
                                          s3dir + n], timeouts[1])
            why = None if rc == 0 else f"aws s3 cp {n} exited {rc}: {tidy(err or out)}"
        except AwsFailed as exc:                      # hung (killed after its timeout) or not started
            why = f"{n}: {exc}"
        if why:
            failed.append(why)
            if len(failed) >= MAX_FILE_FAILURES:
                break
            continue
        note_sent(adir, day, s3dir + n, size[n])
        sent.append(n)
    if failed:
        raise AwsFailed(f"{len(failed)} file(s) did not go up ({'; '.join(failed)})", stop_run=False)
    have2, listing = s3_listing(aws, s3dir, timeouts[0])
    missing = [n for n in names if n not in have2 or (have2[n] != size[n] and n not in clash)]
    if missing:
        raise AwsFailed(f"{len(missing)} file(s) not listed on S3 with their size after the upload (e.g. "
                        f"{missing[0]}: {have2.get(missing[0], 'absent')} there, {size[missing[0]]} bytes here)",
                        stop_run=False)
    noted = read_sent(adir, day, s3dir)
    from_here = [n for n in names if n in sent or (n in same and noted.get(n) == size[n])]
    found = [n for n in same if n not in from_here]
    head = [f"# {day}: every file of {folder} is on S3 (checked {iso_utc(time.time())})",
            f"# {s3dir}",
            f"# sent from this station: {len(from_here)} of {len(names)} file(s)"]
    if found:
        head.append(f"# already there before this station sent it, the same size (its content not checked: no "
                    f"GetObject): {' '.join(found)}")
    if clash:
        head.append(f"# already there with another size, NOT overwritten: {' '.join(clash)}")
    if clash or found:
        head.append("# the local day folder may be removed (S3_ARCHIVE_KEEP_DAYS): no (S3 does not hold "
                    "this station's copy of every file: the local folder is the only sure copy)")
    else:
        head.append(f"# {PRUNE_OK}")
    old = read_marker(adir, day)
    if old is not None:
        head += [f"# before: {h[1:].strip()}" for h in old["head"]]
    mk = marker_path(adir, day)
    tmp = mk.with_name(mk.name + ".tmp")
    tmp.write_text("\n".join(head) + "\n" + listing)
    os.replace(str(tmp), str(mk))
    try:
        sent_path(adir, day).unlink()
    except OSError:
        pass
    say(f"DEM archive: {day} on S3: {len(sent)} file(s) uploaded ({mb(sum(size[n] for n in sent))}), "
        f"{len(same)} already there"
        + (f", {len(clash)} there with another size (not overwritten)" if clash else "") + f": {s3dir}")
    return "done"


def upload_pending(adir, prefix, aws_name, max_days, timeouts, budget_s=UPLOAD_BUDGET_S):
    """The catch-up: every local day folder not marked for this prefix, oldest first, at most max_days (None:
    all). Failures are WARNINGs: a listing that fails stops the run's uploads; a day whose files fail is left
    for the next evening and the next day is tried, until MAX_FAILED_DAYS days in a row fail. -> days done."""
    todo = [d for d in day_folders(adir) if not marked_for(adir, d, prefix)]
    if not todo:
        return 0
    other = [d for d in todo if marker_path(adir, d).exists()]
    if other:
        say(f"NOTE: DEM archive: {len(other)} day(s) ({other[0]} first) were marked as uploaded under another S3 "
            f"prefix: they are uploaded again to {prefix} (nothing is removed anywhere)")
    aws = resolve_aws(aws_name)
    if aws is None:
        warn(f"aws not found ({aws_name}): {len(todo)} day(s) not uploaded ({todo[0]} first); the next evening "
             f"run tries again")
        return 0
    take = todo if max_days is None else todo[:max_days]
    deadline = time.time() + budget_s
    done, in_a_row = 0, 0
    for day in take:
        try:
            r = upload_day(adir, day, prefix, aws, timeouts, deadline)
        except AwsFailed as exc:
            in_a_row += 1
            warn(f"upload of {day} stopped: {exc}. Nothing on S3 was overwritten or removed; the local day is "
                 f"complete; the next evening run tries again")
            if exc.stop_run or in_a_row >= MAX_FAILED_DAYS:
                say(f"DEM archive: the uploads stop for this run ("
                    + ("the listing failed" if exc.stop_run else f"{in_a_row} days in a row failed") + ")")
                break
            continue
        in_a_row = 0
        if r != "done":
            break
        done += 1
    rest = [d for d in todo if not marked_for(adir, d, prefix)]
    if rest:
        say(f"DEM archive: {len(rest)} more day(s) waiting for S3 ({rest[0]} first): the next evening run "
            f"takes up to {max_days if max_days is not None else 'all'}")
    return done


def prune_local(adir, keep_days, today, prefix):
    """Day folders older than keep_days days, ONLY when their .uploaded marker is for this prefix and says S3
    holds this station's copy of every file (none found there before it, none of another size); the marker
    is kept. Any other old day is kept, with a NOTE."""
    if keep_days is None:
        return
    cut = (today - timedelta(days=keep_days)).isoformat()
    gone, kept = 0, []
    for d in day_folders(adir):
        if d >= cut:
            continue
        m = read_marker(adir, d)
        if m is None:
            continue                                  # not on S3 yet: waiting (said by the uploads)
        if not (marked_for(adir, d, prefix) and m["prune_ok"]):
            kept.append(d)
            continue
        p = Path(adir) / d
        for f in p.iterdir():
            try:
                f.chmod(0o644)
            except OSError:
                pass
        shutil.rmtree(str(p), ignore_errors=True)
        if not p.exists():
            gone += 1
    if gone:
        say(f"DEM archive: removed {gone} local day folder(s) older than {keep_days} days, each on S3 as this "
            f"station sent it (S3_ARCHIVE_KEEP_DAYS; their .uploaded markers kept)")
    if kept:
        say(f"NOTE: DEM archive: {len(kept)} day folder(s) older than {keep_days} days kept ({kept[0]} first): "
            f"S3 does not surely hold this station's copy of every file under "
            f"{prefix or 'an S3 prefix (none set)'} (see their .uploaded markers)")


# ---------------------------------------------------------------------
# daily (the cron)
# ---------------------------------------------------------------------

def change_map(series, window_days, win_end, run_start):
    """This run's change map in the series folder: change_<A>_<N>d_to_<win_end>_<N>d.png, written this run.
    The reference's end A is looked for by date (never a glob), never a window holding the blind date."""
    if not series or not win_end or not DAY_RE.match(str(win_end)):
        return None
    end = date.fromisoformat(win_end)
    best = None
    for k in range(1, CHANGE_LOOKBACK_DAYS + 1):
        a = end - timedelta(days=k)
        first = a - timedelta(days=window_days - 1)
        if window_holds_blind(first.isoformat(), a.isoformat()):
            continue
        p = Path(series) / f"change_{a.isoformat()}_{window_days}d_to_{win_end}_{window_days}d.png"
        if is_fresh(p, run_start):
            if best is None or p.stat().st_mtime > best.stat().st_mtime:
                best = p
    return best


def daily_items(args, day, run_start, notes, missing):
    """The day's files from this run's products (only those written this run)."""
    stem = Path(args.stem)
    sname = stem.name
    items = []
    asc = Path(f"{stem}_dem.asc")
    tif = Path(f"{stem}_dem.tif")
    note = f"archived {day} (s3_archive.py)"
    if is_fresh(tif, run_start):
        items.append(Item(f"{day}_{sname}_dem.tif", "the 7-day DEM, m NAVD88 (the cron's GeoTIFF)", copier(tif)))
    else:
        notes.append(f"{tif.name} not written this run: the GeoTIFF made here from {asc.name}")
        items.append(Item(f"{day}_{sname}_dem.tif", "the 7-day DEM, m NAVD88 (GeoTIFF made from the .asc here)",
                          grid_maker(asc, note), source=asc))
    for layer, what in (("spread", "16-84 percentile spread of repeat crossings, m"),
                        ("count", "waterline crossings (frames) per cell")):
        g = Path(f"{stem}_{layer}.asc")
        if is_fresh(g, run_start):
            items.append(Item(f"{day}_{sname}_{layer}.tif", what + " (GeoTIFF)", grid_maker(g, note), source=g))
        else:
            missing[g.name] = "not written this run"
    info = Path(f"{stem}_info.json")
    items.append(Item(f"{day}_{sname}_info.json", "the DEM's own record: window, frames, points, filters",
                      copier(info)))
    pics = [(Path(f"{stem}_dem.png"), "the DEM page (dem_from_contours.py)"),
            (Path(f"{stem}_map.png"), "the DEM map, north up (dem_map.py)"),
            (Path(f"{stem}_dem_aerial.png"), "the DEM over the aerial photo (dem_aerial.py)"),
            (Path(f"{stem}_dem.kmz"), "the DEM for Google Earth (dem_aerial.py)")]
    win_end = read_json(info).get("window_end")
    ch = change_map(args.series, args.window_days, win_end, run_start)
    if ch is not None:
        pics.append((ch, "the week-to-week change map (dem_change.py)"))
    else:
        missing["change map"] = f"none written this run (change_*_to_{win_end}_{args.window_days}d.png)"
    for cam in (args.cams or "").split():
        pics.append((Path(args.base) / f"elevation_map_{cam}_{args.map_days}day.png",
                     f"the {args.map_days}-day elevation map of {cam} (daily_elevation_map.py)"))
    for p, what in pics:
        if blind_name(p.name):
            missing[p.name] = "named for the blind date: never read"
        elif is_fresh(p, run_start):
            items.append(Item(f"{day}_{p.name}", what, copier(p)))
        elif p.exists():
            missing[p.name] = "not written this run (the one there is older: not archived)"
        else:
            missing[p.name] = "not there this run"
    return items


def manifest_base(kind, day, station, run_t, info, cells, cal, extra=None):
    m = {
        "station": station,
        "date": day,
        "kind": kind,
        "run_time_utc": iso_utc(run_t) if run_t else None,
        "run_time_local": iso_local(run_t) if run_t else None,
        "archived_utc": iso_utc(time.time()),
        "dem": {
            "window_days": info.get("last_days"),
            "window_first_day": info.get("window_start") or info.get("first_date"),
            "window_last_day": info.get("window_end") or info.get("last_date"),
            "days_with_data": info.get("days"),
            "frames": info.get("frames"),
            "points": info.get("points"),
            "cells_with_data": cells,
            "cell_m": info.get("cell"),
            "epsg": epsg_in_use(),
            "vertical": "NAVD88 height, m (EPSG:5703)",
        },
        "calibration": cal,
        "repo_commit": repo_commit(),
    }
    m.update(extra or {})
    return m


def cmd_daily(args):
    # The day is the run's start's (NUC local; a run that ends after midnight is still its day's). The time
    # that decides is NOW, at this step: a 19:25 run still going at 20:30 (its weekly frames can hold the lock
    # past 20:55, and the 20:55 run is then SKIPPED) archives the day. --now / --at: the tests' start / now.
    start = local_now(args.now) if args.now else datetime.fromtimestamp(args.run_start).astimezone()
    at = local_now(args.at) if args.at else (start if args.now else datetime.now().astimezone())
    day = start.date().isoformat()
    after = args.after
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", after or ""):
        warn(f"ARCHIVE_AFTER_LOCAL={after!r} is not HH:MM: 20:30 used")
        after = "20:30"
    gate = start.replace(hour=int(after[:2]), minute=int(after[3:]), second=0, microsecond=0)
    if at < gate:
        say(f"DEM archive: {at.strftime('%H:%M')} is before ARCHIVE_AFTER_LOCAL {after}: not the day's archiving "
            f"run, nothing archived or uploaded")
        return 0
    prefix, bad = valid_prefix(args.s3_prefix)
    if bad:
        warn(bad + ": nothing uploaded (the local archive is kept)")
    elif caco05_refused(args.base, prefix):
        bad = caco05_refused(args.base, prefix)
        warn(bad + " (the local archive is kept)")
        prefix = ""
    adir = archive_dir(args.base)
    adir.mkdir(parents=True, exist_ok=True)
    clean_scratch(adir)
    rebuilt = args.dem_rc in ("0", "3")
    stem = Path(args.stem)
    info_p = Path(f"{stem}_info.json")
    info = read_json(info_p) if rebuilt else {}
    first, last = info.get("window_start") or info.get("first_date"), info.get("window_end") or info.get("last_date")
    if blind_name(day) or window_holds_blind(first, last):
        say(f"NOTE: DEM archive: {day} (window {first} to {last}) is or holds the blind date {BLIND_DATE}: "
            f"never archived")
    elif (adir / day).exists() or marker_path(adir, day).exists():
        say(f"DEM archive: {day} already archived ({adir / day}): left as it is")
    elif not rebuilt:
        say(f"DEM archive: the {args.window_days}-day DEM was not rebuilt this run (see above): {day} NOT archived")
    elif not (is_fresh(Path(f"{stem}_dem.asc"), args.run_start) and is_fresh(info_p, args.run_start)):
        warn(f"{stem.name}_dem.asc or _info.json was not written by this run although its build reported "
             f"success: {day} NOT archived (an older DEM is never archived as today's)")
    else:
        notes, missing = [], {}
        items = daily_items(args, day, args.run_start, notes, missing)
        cal = calibration_records(args.cal or [])
        m = manifest_base("daily", day, os.environ.get("STATION_NAME", "").strip() or STATION_DEFAULT,
                          args.run_start, info, asc_cells(Path(f"{stem}_dem.asc")), cal,
                          {"dem_stem": stem.name, "dem_build_exit": int(args.dem_rc),
                           "s3": day_s3_dir(prefix, day) if prefix else None})
        if args.dem_rc == "3":
            notes.append("the DEM's page was not drawn this run (dem_from_contours.py exit 3)")
        if notes:
            m["notes"] = notes
        if missing:
            m["not_archived"] = missing
        folder, res = build_day(adir, day, items, m)
        if folder is None:
            say(f"DEM archive: {day} already archived ({adir / day}): left as it is")
        else:
            say(f"DEM archive: {day} archived: {folder} ({len(res['files']) + 1} files, {mb(res['total_bytes'])})"
                + (f"; not archived: {', '.join(sorted(res.get('not_archived', {})))}"
                   if res.get("not_archived") else ""))
    if not prefix:
        if not bad:
            say(f"NOTE: DEM archive: no S3_ARCHIVE_PREFIX (waterline_station.conf): kept locally only, in {adir}")
    else:
        upload_pending(adir, prefix, args.aws, args.max_days, (args.aws_timeout, args.aws_timeout_cp))
    prune_local(adir, args.keep_days, start.date(), prefix)
    return 0


# ---------------------------------------------------------------------
# backfill (by hand)
# ---------------------------------------------------------------------

def series_candidates(series, window_days, start, end, exists=os.path.exists):
    """The window ends d (start..end) with a dated window DEM dem_<d>_<N>d_dem.asc in the series folder.
    Walks the dates: a window holding the blind date is skipped before its file name is even formed."""
    out = []
    d = start
    while d <= end:
        first = d - timedelta(days=window_days - 1)
        if not window_holds_blind(first.isoformat(), d.isoformat()):
            p = os.path.join(str(series), f"dem_{d.isoformat()}_{window_days}d_dem.asc")
            if exists(p):
                out.append(d)
        d += timedelta(days=1)
    return out


def archived_windows(adir):
    """{window_last_day: day} of the day folders' manifests."""
    out = {}
    for d in day_folders(adir):
        m = read_json(Path(adir) / d / f"{d}_manifest.json")
        w = (m.get("dem") or {}).get("window_last_day")
        if w:
            out[str(w)] = d
    return out


def marker_days(adir):
    """The days with an .uploaded marker (their folder may have been pruned)."""
    try:
        names = os.listdir(str(adir))
    except OSError:
        return set()
    days = (n[:-len(MARKER_SUFFIX)] for n in names if n.endswith(MARKER_SUFFIX))
    return {d for d in days if DAY_RE.match(d)}


def backfill_plan(args, today):
    """Every window DEM of the series not already in a day folder gets a day of its own: its end + 2 days (the
    station's usual GNSS-R lag: a live day holds the window ending about 2 days before it), else the first free
    one of end + 3, + 1, + 4. Never the file's date: archive/dems copies are rewritten in place (redetect_c2.py
    --downstream; an end date moving back), so a file's date can be weeks after its window. A window whose
    usual day is today or later is the evening runs'; a day with a folder or a marker is never taken; a window
    with no free day is skipped, and said. -> (adir, series, {day: (window end, stem, lag days)}, skipped)."""
    adir = archive_dir(args.base)
    series = Path(args.series) if args.series else Path(args.base) / "archive/dems"
    n = args.window_days
    start = date.fromisoformat(args.date_from)
    end = date.fromisoformat(args.date_to) if args.date_to else today - timedelta(days=1)
    end = min(end, today - timedelta(days=1))
    have_w = archived_windows(adir)
    taken = set(day_folders(adir)) | marker_days(adir)
    plan, skipped = {}, []
    for w in series_candidates(series, n, start, end):
        ws = w.isoformat()
        if ws in have_w:
            skipped.append(f"{ws}: its window is already in day {have_w[ws]}")
            continue
        usual = w + timedelta(days=BACKFILL_LAG_DAYS)
        if usual >= today:
            skipped.append(f"{ws}: its day ({usual.isoformat()}, the window's end + {BACKFILL_LAG_DAYS} days) is "
                           f"not over: the evening runs archive it")
            continue
        pick = None
        for k in BACKFILL_DAY_TRIES:
            c = (w + timedelta(days=k)).isoformat()
            if c < today.isoformat() and not blind_name(c) and c not in taken and c not in plan:
                pick = (c, k)
                break
        if pick is None:
            skipped.append(f"{ws}: no free day for it ({(w + timedelta(days=min(BACKFILL_DAY_TRIES))).isoformat()} "
                           f"to {(w + timedelta(days=max(BACKFILL_DAY_TRIES))).isoformat()} each have a folder or a "
                           f"marker): not backfilled (it stays in archive/dems)")
            continue
        plan[pick[0]] = (w, series / f"dem_{ws}_{n}d", pick[1])
    return adir, series, plan, skipped


def grid_bytes(asc):
    h = asc_header(asc)
    if not h:
        return 0
    return int(h.get("ncols", 0)) * int(h.get("nrows", 0)) * 4 + 400


def folder_bytes(folder):
    try:
        return sum(p.stat().st_size for p in Path(folder).iterdir() if p.is_file())
    except OSError:
        return 0


def cmd_backfill(args):
    today = local_now(args.now).date()
    prefix, bad = valid_prefix(args.s3_prefix)
    bad = bad or caco05_refused(args.base, prefix)
    if bad:
        say(f"DEM archive backfill: {bad}")
        return 2
    lockf = None
    if not args.dry_run and not args.have_lock:
        import fcntl
        lock = Path(args.base) / ".timex_cron.lock"
        try:
            lockf = open(str(lock), "a")
            fcntl.flock(lockf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            say(f"DEM archive backfill: the cron (or another backfill) holds {lock}: run again after it ends")
            return 3
    adir, series, plan, skipped = backfill_plan(args, today)
    n = args.window_days
    total, nfiles, lines = 0, 0, []
    for md, (w, stem, lag) in sorted(plan.items()):
        size = sum(grid_bytes(Path(f"{stem}_{g}.asc")) for g in ("dem", "spread", "count")) + 3000
        files = 1 + sum(Path(f"{stem}_{g}.asc").exists() for g in ("dem", "spread", "count"))
        for p in (Path(f"{stem}_info.json"), change_map(series, n, w.isoformat(), None)):
            if p is not None and p.exists():
                size += p.stat().st_size
                files += 1
        total += size
        nfiles += files
        mt = datetime.fromtimestamp(os.stat(f"{stem}_dem.asc").st_mtime).date()
        lines.append(f"  {md} <- {stem.name} (window {(w - timedelta(days=n - 1)).isoformat()} to {w.isoformat()}; "
                     f"its end + {lag} days{'' if lag == BACKFILL_LAG_DAYS else ' (its usual day not free)'}; {files} "
                     f"files, {mb(size)}"
                     + (f"; its file rewritten {mt.isoformat()}" if mt > w + timedelta(days=max(BACKFILL_DAY_TRIES))
                        else "") + ")")
    nd = len(plan)
    say(f"DEM archive backfill: {series} -> {adir}: {nd} day(s) to make "
        f"({min(plan) if plan else '-'} to {max(plan) if plan else '-'}), about {mb(total)} "
        f"({mb(total / nd) if nd else '0 MB'} a day: 3 GeoTIFFs, the info.json, the change map when kept, a "
        f"manifest); {len(skipped)} window(s) skipped")
    for s in lines:
        say(s)
    for s in skipped:
        say(f"  skipped {s}")
    waiting = [d for d in day_folders(adir)
               if (not marked_for(adir, d, prefix) if prefix else read_marker(adir, d) is None)]
    wbytes = sum(folder_bytes(adir / d) for d in waiting)
    wfiles = sum(len(os.listdir(str(adir / d))) for d in waiting)
    up_days, up_bytes = nd + len(waiting), total + wbytes
    calls = 2 * up_days + nfiles + wfiles                # per day: 2 listings and one cp a file
    est = (f"{up_days} day(s), about {mb(up_bytes)}, {calls} aws calls (at ~2 s a call and 1 MB/s, roughly "
           f"{int((calls * 2 + up_bytes / 1e6) // 60) + 1} min)")
    if waiting:
        say(f"  already made and not yet on S3{' under ' + prefix if prefix else ''}: {len(waiting)} day(s) "
            f"({waiting[0]} to {waiting[-1]}, {mb(wbytes)})")
    if prefix:
        say(f"  upload (never overwriting) to {prefix}daily/<YYYY>/<date>/: {est}")
    else:
        say(f"  no --s3-prefix: this command uploads nothing; the cron's evening runs upload every day folder to "
            f"its S3_ARCHIVE_PREFIX (CACO-05: s3://cmgp-coastcam/cameras/caco-05/waterline/), at most "
            f"S3_ARCHIVE_MAX_DAYS (10) a run and {UPLOAD_BUDGET_S // 60} min; with a prefix: {est}")
    if args.dry_run:
        say("DEM archive backfill: --dry-run, nothing written and nothing sent")
        return 0
    made = 0
    for md, (w, stem, lag) in sorted(plan.items()):
        info = read_json(Path(f"{stem}_info.json"))
        note = f"backfilled {md} from {stem.name} (s3_archive.py)"
        items = []
        for layer, what in (("dem", "the 7-day DEM, m NAVD88"),
                            ("spread", "16-84 percentile spread of repeat crossings, m"),
                            ("count", "waterline crossings (frames) per cell")):
            g = Path(f"{stem}_{layer}.asc")
            if g.exists():
                items.append(Item(f"{md}_{args.stem_name}_{layer}.tif", what + " (GeoTIFF, from archive/dems)",
                                  grid_maker(g, note), source=g))
        if Path(f"{stem}_info.json").exists():
            items.append(Item(f"{md}_{args.stem_name}_info.json", "the DEM's own record (its archive/dems copy)",
                              copier(Path(f"{stem}_info.json"))))
        ch = change_map(series, n, w.isoformat(), None)
        if ch is not None:
            items.append(Item(f"{md}_{ch.name}", "the week-to-week change map ending on this window (dem_change.py, "
                                                 "its archive/dems copy)", copier(ch)))
        mt = os.stat(f"{stem}_dem.asc").st_mtime
        notes = ["backfilled from archive/dems: the window DEM's grids (as GeoTIFF), its info.json"
                 + (" and the change map ending on it" if ch is not None else " (no change map ending on it was kept)")
                 + "; no page, map or photo pictures for this day (archive/dems keeps none)",
                 f"the day is the window's end + {lag} days"
                 + (f" (the station's usual GNSS-R lag: a live day holds the window ending about "
                    f"{BACKFILL_LAG_DAYS} days before it)" if lag == BACKFILL_LAG_DAYS
                    else f" (its usual day, the end + {BACKFILL_LAG_DAYS}, was not free)")
                 + ", not the file's date (archive/dems copies are rewritten in place)",
                 "calibration not recorded (archive/dems keeps no record of it); repo_commit is the code that "
                 "converted the grids"]
        if datetime.fromtimestamp(mt).date() > w + timedelta(days=max(BACKFILL_DAY_TRIES)):
            notes.append(f"its grids were last written {iso_local(mt)}, after its day: they are that rewrite's (e.g. "
                         f"redetect_c2.py --downstream), not what the station showed on {md}")
        m = manifest_base("backfill", md, os.environ.get("STATION_NAME", "").strip() or STATION_DEFAULT,
                          None, info, asc_cells(Path(f"{stem}_dem.asc")), None,
                          {"dem_stem": args.stem_name, "source": f"archive/dems/{stem.name}",
                           "source_written_local": iso_local(mt), "day_after_window_end": lag,
                           "s3": day_s3_dir(prefix, md) if prefix else None, "notes": notes})
        if info.get("window_end") and info.get("window_end") != w.isoformat():
            m["notes"].append(f"its info.json says window_end {info.get('window_end')}, its name {w.isoformat()}")
        folder, res = build_day(adir, md, items, m)
        if folder is None:
            say(f"DEM archive backfill: {md} already there: left as it is")
            continue
        made += 1
        say(f"DEM archive backfill: {md} made from {stem.name} ({len(res['files']) + 1} files, "
            f"{mb(res['total_bytes'])})")
    say(f"DEM archive backfill: {made} day folder(s) made")
    if prefix and not args.no_upload:
        upload_pending(adir, prefix, args.aws, args.max_days, (args.aws_timeout, args.aws_timeout_cp),
                       budget_s=args.budget)
    if lockf is not None:
        lockf.close()
    return 0


# ---------------------------------------------------------------------

def opt_int(v):
    v = (v or "").strip()
    if not v:
        return None
    if not re.match(r"^\d+$", v):
        raise argparse.ArgumentTypeError(f"{v!r} is not a whole number")
    return int(v)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd")
    sub.required = True

    def common(p):
        p.add_argument("--base", required=True, help="the waterline folder (BASE)")
        p.add_argument("--s3-prefix", default="", help="S3_ARCHIVE_PREFIX: s3://bucket/path/ ('' = no upload)")
        p.add_argument("--aws", default="/usr/local/bin/aws", help="the aws CLI (default /usr/local/bin/aws)")
        p.add_argument("--aws-timeout", type=float, default=LS_TIMEOUT_S, help="seconds for each aws s3 ls")
        p.add_argument("--aws-timeout-cp", type=float, default=CP_TIMEOUT_S, help="seconds for each aws s3 cp")
        p.add_argument("--window-days", type=int, default=7, help="DEM_WINDOW_DAYS")
        p.add_argument("--now", default=None, help="(tests) the NUC's local time to act as, ISO (daily: the run's "
                                               "start, else --run-start's)")

    p = sub.add_parser("daily", help="the cron's step: the day's archive on the evening run, then the uploads")
    common(p)
    p.add_argument("--dem-rc", default="", help="dem_from_contours.py's exit on the 7-day DEM this run "
                                                "('' = not built): 0 or 3 = rebuilt")
    p.add_argument("--run-start", type=float, required=True, help="the cron run's start, epoch seconds")
    p.add_argument("--stem", required=True, help="the 7-day DEM's stem (${DEM_STEM}_${DEM_WINDOW_DAYS}day)")
    p.add_argument("--series", default=None, help="DEM_SERIES (the change map is there)")
    p.add_argument("--cams", default="c1 c2", help="CAMS (the 7-day elevation maps)")
    p.add_argument("--map-days", default="7", help="MAP_WEEK_DAYS")
    p.add_argument("--cal", action="append", help="a calibration file the build used (IO/EO), repeated")
    p.add_argument("--after", default="20:30", help="ARCHIVE_AFTER_LOCAL, HH:MM on the NUC's clock")
    p.add_argument("--at", default=None, help="(tests) the NUC's local time at this step, ISO (else now; with --now "
                                              "and no --at, --now's)")
    p.add_argument("--max-days", type=opt_int, default=10, help="S3_ARCHIVE_MAX_DAYS: day folders uploaded a run")
    p.add_argument("--keep-days", type=opt_int, default=None,
                   help="S3_ARCHIVE_KEEP_DAYS: remove local day folders older than this once on S3 ('' = keep all)")
    p.set_defaults(func=cmd_daily)

    p = sub.add_parser("backfill", help="by hand: day folders from archive/dems, then the uploads")
    common(p)
    p.add_argument("--series", default=None, help="DEM_SERIES (default BASE/archive/dems)")
    p.add_argument("--stem-name", default="dem_intertidal_7day", help="the 7-day DEM's name in the files")
    p.add_argument("--from", dest="date_from", default=BACKFILL_FROM, help="first window end looked at")
    p.add_argument("--to", dest="date_to", default=None, help="last window end looked at (default yesterday)")
    p.add_argument("--dry-run", action="store_true", help="print each day to make, the days waiting for S3 and the "
                                                          "size; write nothing, send nothing (no aws call)")
    p.add_argument("--no-upload", action="store_true", help="make the day folders only")
    p.add_argument("--max-days", type=opt_int, default=None, help="day folders uploaded (default all)")
    p.add_argument("--budget", type=float, default=6 * 3600, help="seconds of uploading (default 6 h)")
    p.add_argument("--have-lock", action="store_true", help="the caller holds the cron's lock (the cron does)")
    p.set_defaults(func=cmd_backfill)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
