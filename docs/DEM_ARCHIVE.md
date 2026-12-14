# The day's DEM archive, locally and on S3 (never overwritten)

The station cron rebuilds the 7-day DEM and its pictures in place three times a day (12:30, 19:25 and
20:55 on the NUC's clock), so until now each day's products were gone the next day, and nothing in this
repository uploaded them to S3 (the camera images, RINEX and GNSS-IR plots go up through other scripts).
Since this change the cron keeps **one set a day**, dated, in a local archive, and copies every day of it to
the AWS server, **never overwriting** anything there, so the beach can be compared day by day.

The cron's step 6d (`waterline_timex_cron.sh`, function `s3_archive`, settings under "THE DEM ARCHIVE")
calls `s3_archive.py daily` on every run. Only the evening run does anything.

## What is kept each day

One folder a day, named by the NUC's local date of the run, every file name starting with that date (a
downloaded file still says which day it is). On CACO-05:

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

**Only what this run made.** A file goes in only if the evening run wrote it (modified at or after the run's
start). A picture whose step failed that run is left out and named in the manifest (`not_archived`), never
an older one in its place. If the cron's GeoTIFF was not written, one is made from the run's `.asc`; a grid
that cannot be converted is kept as `<name>.asc.gz`.

**When.** Only the run at or after `ARCHIVE_AFTER_LOCAL` (20:30: the 20:55 run, the day's last; captures end
20:59), and only when that run rebuilt the 7-day DEM (`dem_from_contours.py` exit 0 or 3: the same signal
the cron uses to draw the aerial page or remove it). The earlier runs print one line and do nothing. If the
evening run's DEM is not rebuilt (no points, its build failed, georectification failed, GNSS-R refused, no
calibration, `DEM_ENABLE=0`), that day is not archived; the log says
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

**The upload marker:** `archive/dem_daily/<YYYY-MM-DD>.uploaded`, beside the folder (which stays as it was),
holds the S3 listing once every file of the day is there. Later runs skip that day.

## Never overwritten

For each day not yet marked, oldest first:

1. one `aws s3 ls` of the day's prefix;
2. `aws s3 cp` of each file **whose key is not there**, one file a call, the manifest last;
3. a key already there is never uploaded again: with the same size it is taken as uploaded (an earlier run
   was cut off part way); with **another size** it is left alone and the log says
   `WARNING: DEM archive: s3://.../<file> is already on S3 with another size (...): NOT overwritten (never is)`;
4. a second listing; when every file is listed, the `.uploaded` marker.

The script never runs `aws s3 sync`, `--delete`, `--recursive`, `rm` or `mv`: it refuses any aws command but
`s3 ls URL` and `s3 cp <one local file> <one S3 key>`. It needs only ListBucket and PutObject on the prefix (no
GetObject or HeadObject). The aws CLI is `/usr/local/bin/aws`, with the credentials that already upload the
camera products.

**Failures.** A network or credential failure, or an aws call that does not answer within its timeout (120 s
a listing, 300 s a file; the call is killed: the cron holds its lock), is a `WARNING` (never an `ERROR`:
`station_status.py` reads ERROR as ALERT). The uploads stop for that run; the local day is complete; the next
evening run uploads every day still waiting, oldest first, at most `S3_ARCHIVE_MAX_DAYS` (10) a run, each
under its own date. A run starts no new upload after 30 minutes.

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
`--exclude "*" --include "2026-12-*"`. Each day's `<date>_manifest.json` says which window its DEM covers
(the DEM ends about 2 days before the day: GNSS-R runs behind); compare DEMs by their windows. The
GeoTIFFs open directly in QGIS, ArcGIS and GDAL (difference two days' `_dem.tif` for the change between them).

## The backfill: the history already on the NUC

The dated window DEMs the cron has kept in `archive/dems` since the rolling window started
(`dem_<window end>_7d_{dem,spread,count}.asc` and `_info.json`) can be put into the archive once, by hand:

```
cd /mnt/I2Rgus_Data/waterline
python3 s3_archive.py backfill --base /mnt/I2Rgus_Data/waterline --dry-run   # the days and the size; writes nothing
./waterline_timex_cron.sh --s3-archive-backfill                              # the backfill, after the 20:55 run
```

The second command holds the cron's lock (a cron run meanwhile is SKIPPED, as for `--extra-timex-backfill`),
uses the cron's settings, and prints to the terminal and `logs/timex_cron.log`. For each window DEM it makes
a day folder with its three grids as GeoTIFF, its `info.json` and a manifest saying "backfilled from
archive/dems: the grids only; no page, map or photo pictures for this day (they were not kept)". The day is
the local date the station last wrote that window DEM (the day it was made, as a live day is named); when two
windows fall on one day, the later window is kept. Skipped, never replaced: a window already in a day folder,
a day that already has a folder (or an `.uploaded` marker), and today (the evening run's). Then every day
waiting is uploaded with the same never-overwrite rule, with no cap. Run again, it does nothing.

**How long, how much.** Per backfilled day: three float32 GeoTIFFs of the window's grid (4 bytes a cell,
`ncols x nrows` of the `.asc` headers: 80-250 KB each for a grid of 20,000-60,000 cells), the `info.json`
(a few KB to tens of KB) and the manifest (3-4 KB), so about 0.3-0.8 MB a day, and 7 aws calls (2 listings,
5 uploads). With the series started in autumn 2026, about 60-100 days: some 20-80 MB and 400-700 calls,
roughly 15-40 minutes on the NUC's link. `--dry-run` prints the exact number of days and bytes from the
series itself and an estimate of the time.

## Size of the daily archive

Per day, on CACO-05: the three GeoTIFFs (0.2-0.8 MB), the DEM page, map, aerial page, KMZ and change map
(about 1-3 MB together), and the two 7-day elevation maps, drawn at the photos' full 2448 x 2048 size (most
of the rest: a few MB each). About **5-15 MB a day, 2-5 GB a year**. The PNGs are kept as they are. The log
line of each archived day gives its real size (`DEM archive: <date> archived: ... (12 files, N MB)`), and its
manifest `total_bytes`. Measure a day before relying on these numbers:

```
cd /mnt/I2Rgus_Data/waterline
du -ch dem_intertidal_7day_dem.tif dem_intertidal_7day_*.png dem_intertidal_7day_dem.kmz \
    elevation_map_c?_7day.png | tail -1
```

`S3_ARCHIVE_KEEP_DAYS` (default `""`, keep all) removes local day folders older than N days, and only those
already on S3 (their `.uploaded` marker stays, so the day is never made again).

## Settings (`waterline_timex_cron.sh`, THE DEM ARCHIVE)

| setting | CACO-05 | what it does |
|---|---|---|
| `S3_ARCHIVE_PREFIX` | `s3://cmgp-coastcam/cameras/caco-05/waterline/` | where the days go. Another station: its `waterline_station.conf`'s `S3_ARCHIVE_PREFIX` (checked by `waterline_station_check.py`), else `""`: the local archive only, one NOTE a run. Never CACO-05's at another station. |
| `ARCHIVE_AFTER_LOCAL` | `20:30` | the runs from this time on (the NUC's clock, its crontab's) archive the day |
| `S3_ARCHIVE_MAX_DAYS` | `10` | days uploaded a run at most (the catch-up after failed uploads) |
| `S3_ARCHIVE_KEEP_DAYS` | `""` | `""` keeps every local day folder; N removes those older than N days once on S3 |
| `S3_ARCHIVE_AWS` | `/usr/local/bin/aws` | the AWS CLI (the cron's PATH has no `/usr/local/bin`) |

They are `: "${NAME=value}"` lines, unset before the station file is read (so never taken from the job's
environment), not column-0 `NAME=` lines: the scripts that read the cron's `NAME=` lines see the same lines
(`test_station_overlay.py`, part d). Only `S3_ARCHIVE_PREFIX` may be set in a `waterline_station.conf`.

## The blind date

2024-10-23 is never archived, built or uploaded by this: a day of that date is refused, a window DEM whose
window holds it is never looked at (the backfill walks the dates and never forms the name of such a file),
and a calibration file named for it is never opened (its manifest entry says "not read").

## Checking it on the NUC

After the first 20:55 run:

```
cd /mnt/I2Rgus_Data/waterline
grep -n "DEM archive" logs/timex_cron.log | tail -5        # "<date> archived: ..." and "<date> on S3: N file(s) uploaded"
ls archive/dem_daily/ && cat archive/dem_daily/*.uploaded | tail -15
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
