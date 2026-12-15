# The day's DEM archive, locally and on S3 (never overwritten)

The station cron rebuilds the 7-day DEM and its pictures in place three times a day (12:30, 19:25 and
20:55 on the NUC's clock), so until now each day's products were gone the next day, and nothing in this
repository uploaded them to S3 (the camera images, RINEX and GNSS-IR plots go up through other scripts).
Since this change the cron keeps **one set a day**, dated, in a local archive, and copies every day of it to
the AWS server, **never overwriting** anything there, so the beach can be compared day by day.

The cron's step 7d (`waterline_timex_cron.sh`, function `s3_archive`, settings under "THE DEM ARCHIVE")
calls `s3_archive.py daily` on every run, after every product step (the DEM, runup, pointing log and weekly
frames) and before the station status. Only the evening run does anything.

## What is kept each day

One folder a day, named by the NUC's local date of the run's start, every file name starting with that date
(a downloaded file still says which day it is). On CACO-05:

| file | what it is |
|---|---|
| `2026-12-11_dem_intertidal_7day_dem.tif` | the 7-day DEM as GeoTIFF (float32, NAD83(2011) / UTM 19N, NAVD88 heights, nodata -9999): **the data for change over time**. The cron's own GeoTIFF (the one the GPS email attaches) |
| `2026-12-11_dem_intertidal_7day_spread.tif`, `..._count.tif` | the repeat-crossing spread (m) and the crossings per cell, the same kind of GeoTIFF (`asc_to_geotiff.py`) |
| `2026-12-11_dem_intertidal_7day_info.json` | the DEM's own record: its window, frames, points, filters |
| `2026-12-11_dem_intertidal_7day_dem.png` | the DEM page |
| `2026-12-11_dem_intertidal_7day_map.png` | the plain north-up map |
| `2026-12-11_dem_intertidal_7day_dem_aerial.png`, `..._dem.kmz` | the DEM over the aerial photo, and for Google Earth (docs/DEM_AERIAL.md), when made |
| `2026-12-11_change_<A>_7d_to_<B>_7d.png` | the week-to-week change map, when made |
| `2026-12-11_elevation_map_c1_7day.png`, `..._c2_7day.png` | the 7-day elevation maps on the photos |
| `2026-12-11_manifest.json` | the station; the run's time (UTC and local); the DEM window's first and last day, its days, frames, points and cells; the calibration files the build used (names and sha256); the repository's commit; every file with its size and sha256; what was not archived and why |

**Only what this run made.** A file goes in only if the archiving run wrote it (modified at or after the
run's start). A picture whose step failed that run is left out and named in the manifest (`not_archived`),
never an older one in its place. If the cron's GeoTIFF was not written, one is made from the run's `.asc`;
a grid that cannot be converted is kept as `<name>.asc.gz`.

**When.** The first run to reach step 7d at or after `ARCHIVE_AFTER_LOCAL` (20:30 on the NUC's clock) on the
day it started: normally the 20:55 run, the day's last (captures end 20:59). It is the time at step 7d that
counts, not the run's start: the 19:25 run is the first after 00:00 UTC and makes the weekly frames and
videos (step 7c); if that holds the cron's lock past 20:55, the 20:55 run is `SKIPPED`, and the 19:25 run,
reaching step 7d after 20:30, archives the day instead (its DEM is the same or nearly: the window ends about
2 days back, where GNSS-R stops). The day is always the run's start's, even when step 7d is reached after
midnight. The day is archived only when that run rebuilt the 7-day DEM (`dem_from_contours.py` exit 0 or 3:
the same signal the cron uses to draw the aerial page or remove it). The earlier runs print one line and do
nothing. If the evening run's DEM is not rebuilt (no points, its build failed, georectification failed,
GNSS-R refused, no calibration, `DEM_ENABLE=0`), that day is not archived; the log says
`DEM archive: the 7-day DEM was not rebuilt this run (see above): <date> NOT archived`.

## Where it lives

**Locally (the source of truth for the uploads):** `/mnt/I2Rgus_Data/waterline/archive/dem_daily/<YYYY-MM-DD>/`.
Named for what it holds, not for where it goes: a station without S3 keeps it too, beside `archive/dems`
(the dated window grids it is made from). `archive/` is not in git. A day is made in a hidden scratch folder
and renamed into place whole; its files are read-only; a day folder that exists is never replaced or added
to (a second evening run, or the backfill, leaves it as it is).

**On S3 (CACO-05):**

```
s3://cmgp-coastcam/cameras/caco-05/waterline/daily/<YYYY>/<YYYY-MM-DD>/<YYYY-MM-DD>_<file>
```

**Beside each day folder:** `archive/dem_daily/<YYYY-MM-DD>.sent` notes each file this station sent (so a
run cut off part way still knows which keys are its own), and `archive/dem_daily/<YYYY-MM-DD>.uploaded`, the
marker, once every file of the day is listed on S3 with its size. The marker holds the day's S3 folder (so
it counts for that prefix only), how many files this station sent, any key it found there already (the same
size, or another size: never overwritten), whether the local folder may ever be pruned, and the S3 listing.
Later runs skip a marked day; the `.sent` notes are folded into the marker.

## Never overwritten

For each day not yet marked for the current prefix, oldest first:

1. one `aws s3 ls` of the day's prefix; a line of the listing that cannot be read stops the day (a key the
   listing does not show plainly is never written);
2. `aws s3 cp` of each file **whose key is not there**, one file a call; the manifest last, and only once
   every other file went up;
3. a key already there is never uploaded again: with the same size it is taken as uploaded (an earlier run
   was cut off part way); with **another size** it is left alone and the log says
   `WARNING: DEM archive: s3://.../<file> is already on S3 with another size (...): NOT overwritten (never is)`;
4. a second listing; when every file is listed with its size, the `.uploaded` marker. A file `aws` said it
   sent but the listing does not show (or shows with another size) is a WARNING, and the day stays unmarked.

The script never runs `aws s3 sync`, `--delete`, `--recursive`, `rm` or `mv`: it refuses any aws command but
`s3 ls URL` and `s3 cp <one local file> <one S3 key>`. It needs only ListBucket and PutObject on the prefix (no
GetObject or HeadObject). The aws CLI is `/usr/local/bin/aws`, with the credentials that already upload the
camera products. The rule is "list, then copy only what is absent", not a write S3 itself refuses: a second
writer between the listing and the copy could still be overwritten, and nothing else writes this prefix.
(`aws s3api put-object --if-none-match "*"` would close that gap, on an aws CLI recent enough; it is not used.)

**Failures.** Every failure is a `WARNING` (never an `ERROR`: `station_status.py` reads ERROR as ALERT). A
listing that fails or does not answer within its timeout (120 s; the call is killed: the cron holds its
lock) stops the uploads for the run (network, credentials). A file that fails or hangs (300 s) is left for
the next evening; its day stops after two such files, without its manifest, and the next day is tried, so
one bad day never holds up the others; after two days in a row fail, the uploads stop for the run. The local
day is complete either way. The next evening run uploads every day still waiting, oldest first, at most
`S3_ARCHIVE_MAX_DAYS` (10) a run, each under its own date. A run starts no new upload after 30 minutes. The
12:30 and 19:25 runs do not retry: the next evening run does.

**Another station.** A station's `waterline_station.conf` may set its own `S3_ARCHIVE_PREFIX`; without it the
archive stays local (one NOTE a run). CACO-05's folder (`s3://cmgp-coastcam/cameras/caco-05/`) is refused
there (`waterline_station_check.py` refuses the file; `s3_archive.py` refuses it at any BASE with a station
file): the key names are the same at every station, so whichever wrote a date first would keep it.

## Browsing and downloading

```
aws s3 ls s3://cmgp-coastcam/cameras/caco-05/waterline/daily/                     # the years
aws s3 ls s3://cmgp-coastcam/cameras/caco-05/waterline/daily/2026/                # the days of 2026
aws s3 ls s3://cmgp-coastcam/cameras/caco-05/waterline/daily/2026/2026-12-11/     # one day's files
aws s3 ls --recursive --summarize --human-readable s3://cmgp-coastcam/cameras/caco-05/waterline/daily/2026/ | tail -2
```

A range of days for comparison, e.g. only the DEM GeoTIFFs of December 2026 (the filters apply to the key
below the given prefix; the last matching filter wins):

```
aws s3 cp --recursive s3://cmgp-coastcam/cameras/caco-05/waterline/daily/2026/ ./dems_dec2026/ \
    --exclude "*" --include "2026-12-*_dem_intertidal_7day_dem.tif"
```

the maps of one week: `--exclude "*" --include "2026-12-0[1-7]/*_map.png"`; everything of a month:
`--exclude "*" --include "2026-12-*"`; every manifest (to see which window each day holds):
`--exclude "*" --include "*_manifest.json"`. Each day's `<date>_manifest.json` says which window its DEM
covers (the DEM ends about 2 days before the day: GNSS-R runs behind); compare DEMs by their windows. The
GeoTIFFs open directly in QGIS, ArcGIS and GDAL (difference two days' `_dem.tif` for the change between them).
Downloading needs GetObject on the bucket: on a computer whose credentials only upload, `aws s3 ls` works and
`aws s3 cp` from S3 is refused.

## The backfill: the history already on the NUC

The dated window DEMs the cron has kept in `archive/dems` since the rolling window started
(`dem_<window end>_7d_{dem,spread,count}.asc`, `_info.json`, and the change map ending on each window,
`change_<A>_7d_to_<end>_7d.png`) can be put into the archive once, by hand. First see what it would do (reads
only: no folder made, no aws call, no lock):

```
cd /mnt/I2Rgus_Data/waterline
python3 s3_archive.py backfill --base /mnt/I2Rgus_Data/waterline \
    --s3-prefix s3://cmgp-coastcam/cameras/caco-05/waterline/ --dry-run
```

It prints one line per day it would make (`2026-11-07 <- dem_2026-11-05_7d (window 2026-10-30 to 2026-11-05;
its end + 2 days; 6 files, 0.6 MB)`), each window it skips and why, the day folders already made and not yet
on S3, and the upload's days, MB, aws calls and a rough time. Then, after a 20:55 run:

```
./waterline_timex_cron.sh --s3-archive-backfill
```

This holds the cron's lock (a cron run meanwhile is SKIPPED, as for `--extra-timex-backfill`), uses the cron's
settings, and prints to the terminal and `logs/timex_cron.log`. For each window DEM not already in a day
folder it makes a day folder with its three grids as GeoTIFF, its `info.json`, the change map ending on it
(when kept) and a manifest saying "backfilled from archive/dems ... no page, map or photo pictures for this
day". **Its day is the window's end + 2 days**, the station's usual GNSS-R lag (a live day holds the window
ending about 2 days before it); if that day already has a folder or a marker, the first free one of end + 3,
end + 1, end + 4; if none is free, the window is skipped and said (it stays in `archive/dems`). It is never
the file's date: `archive/dems` copies are rewritten in place (`redetect_c2.py --downstream`, or an end date
moving back), so a file can be weeks newer than its window, and two windows written on one day would
otherwise share it; the manifest gives `day_after_window_end` and the date the grids were last written, and
says when that was a later rewrite. A window whose usual day is today or later is left to the evening runs.
Nothing is replaced. Then every day waiting is uploaded with the same never-overwrite rule, with no cap. Run
again, it does nothing.

**How long, how much.** Per backfilled day: three float32 GeoTIFFs of the window's grid (4 bytes a cell,
`ncols x nrows` of the `.asc` headers: 80-250 KB each for a grid of 20,000-60,000 cells), the `info.json`
(a few KB to tens of KB), the change map (a 1540 x 770 px PNG, some 100-300 KB, when kept) and the manifest
(3-4 KB): about 0.3-1 MB a day, and 8 aws calls (2 listings, 6 uploads). With the series started in autumn
2026, about 60-100 days: some 20-100 MB and 500-800 calls, roughly 20-45 minutes on the NUC's link. These
are estimates from the grids' sizes, not measured on the NUC: `--dry-run` prints the exact days and bytes
from the series itself.

## Size of the daily archive

Per day, on CACO-05: the three GeoTIFFs (0.2-0.8 MB), the DEM page, map, aerial page, KMZ and change map
(about 1-3 MB together), and the two 7-day elevation maps, drawn at the photos' full 2448 x 2048 size (most
of the rest: a few MB each). About **5-15 MB a day, 2-5 GB a year** (an estimate, not measured: no real
products here). The PNGs are kept as they are. The log line of each archived day gives its real size
(`DEM archive: <date> archived: ... (12 files, N MB)`), and its manifest `total_bytes`. Measure a day before
relying on these numbers:

```
cd /mnt/I2Rgus_Data/waterline
du -ch dem_intertidal_7day_dem.tif dem_intertidal_7day_*.png dem_intertidal_7day_dem.kmz \
    elevation_map_c?_7day.png | tail -1
```

`S3_ARCHIVE_KEEP_DAYS` (default `""`, keep all) removes local day folders older than N days, and only those
whose marker is for the current prefix and says S3 holds the copy this station sent of every file (the
marker stays, so the day is never made again). A day with a key found on S3 before this station sent it (the
same size, or another size) or marked for another prefix is kept, with a NOTE: its local folder may be the
only sure copy.

## Settings (`waterline_timex_cron.sh`, THE DEM ARCHIVE)

| setting | CACO-05 | what it does |
|---|---|---|
| `S3_ARCHIVE_PREFIX` | `s3://cmgp-coastcam/cameras/caco-05/waterline/` | where the days go. Another station: its `waterline_station.conf`'s `S3_ARCHIVE_PREFIX` (checked by `waterline_station_check.py`; CACO-05's folder is refused), else `""`: the local archive only, one NOTE a run. Changed later: the days marked for the old prefix are uploaded again to the new one (a NOTE), nothing removed |
| `ARCHIVE_AFTER_LOCAL` | `20:30` | from this time on (the NUC's clock, its crontab's), the first run to reach step 7d archives the day |
| `S3_ARCHIVE_MAX_DAYS` | `10` | days uploaded a run at most (the catch-up after failed uploads) |
| `S3_ARCHIVE_KEEP_DAYS` | `""` | `""` keeps every local day folder; N removes those older than N days once S3 holds this station's copy of each file |
| `S3_ARCHIVE_AWS` | `/usr/local/bin/aws` | the AWS CLI (the cron's PATH has no `/usr/local/bin`) |

They are `: "${NAME=value}"` lines, unset before the station file is read (so never taken from the job's
environment), not column-0 `NAME=` lines: the scripts that read the cron's `NAME=` lines see the same lines
(`test_station_overlay.py`, part d). Only `S3_ARCHIVE_PREFIX` may be set in a `waterline_station.conf`.

## The blind date

2024-10-23 is never archived, built or uploaded by this: a day of that date is refused (a backfilled window
whose usual day it would be takes the next free day), a window DEM whose window holds it is never looked at
(the backfill walks the dates and never forms the name of such a file), and a calibration file named for it
is never opened (its manifest entry says "not read").

## Checking it on the NUC

After the first 20:55 run:

```
cd /mnt/I2Rgus_Data/waterline
grep -n "DEM archive" logs/timex_cron.log | tail -5        # "<date> archived: ..." and "<date> on S3: N file(s) uploaded"
ls archive/dem_daily/ && head -6 archive/dem_daily/$(date +%F).uploaded
aws s3 ls s3://cmgp-coastcam/cameras/caco-05/waterline/daily/$(date +%Y)/$(date +%F)/
python3 - archive/dem_daily/$(date +%F) <<'EOF'
import hashlib, json, os, sys
d = sys.argv[1]; day = os.path.basename(d)
m = json.load(open(os.path.join(d, day + "_manifest.json")))
ok = all(hashlib.sha256(open(os.path.join(d, f["name"]), "rb").read()).hexdigest() == f["sha256"] for f in m["files"])
print(m["dem"]["window_first_day"], m["dem"]["window_last_day"], len(m["files"]), "files; sha256 all match:", ok)
EOF
```

The tests (`python3 test_s3_archive.py`, no network, a fake `aws`) cover each rule above.
