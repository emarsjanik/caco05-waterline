#!/bin/bash
# Timex waterline capture, archive, and mapping -- safe to run repeatedly
# ------------------------------------------------------------------
# Runs the detector over whatever timex images are currently present,
# archives the results permanently, matches them to measured water
# level, and regenerates the elevation maps.
#
# WHY IT IS BUILT THIS WAY:
#   * waterline_detector_v5.py CLEARS its output folder at the start of
#     every run, so the working folder can never be the accumulator --
#     each run would destroy the previous day's detections. The
#     detector writes to a scratch folder and results are copied into
#     archive/processed_timex (archive/processed_timex_mid when
#     TIMING_MODE=mid) with `cp -n` (no clobber), which accumulates and
#     is idempotent.
#   * Because it is idempotent, running it more often than necessary is
#     harmless. That matters: cleanup.sh runs at 19:45 AND 21:00 local
#     while captures continue to 20:59, so a single nightly run cannot
#     cover the day.
#   * cleanup.sh uploads to S3 BEFORE deleting, and only deletes after
#     the upload is confirmed, so a missed run means "recover from S3",
#     not data loss.
#
# Crontab entries (LOCAL time, matching the rest of that file):
#   30 12 * * * /mnt/I2Rgus_Data/waterline/waterline_timex_cron.sh
#   25 19 * * * /mnt/I2Rgus_Data/waterline/waterline_timex_cron.sh
#   55 20 * * * /mnt/I2Rgus_Data/waterline/waterline_timex_cron.sh
#
# By hand, once, never from cron (EXTRA TIMEX below): detect every extra timex
# (:15/:45) already on the NUC that has no detection yet, all days, then stop:
#   /mnt/I2Rgus_Data/waterline/waterline_timex_cron.sh --extra-timex-backfill
# By hand, once, after the 20:55 run (THE DEM ARCHIVE below): a day folder of the
# local DEM archive from each dated window DEM already in archive/dems, then the
# uploads to S3 (never overwriting), then stop:
#   /mnt/I2Rgus_Data/waterline/waterline_timex_cron.sh --s3-archive-backfill

set -u

# The one argument there is (cron passes none). Anything else: usage, exit 2,
# nothing run. xt_window: the days of extra timex a run looks at (EXTRA TIMEX
# below); "" = every day (the backfill).
case "${1:-}" in
    "")
        xt_backfill=0; xt_window=3; s3_backfill=0 ;;
    --extra-timex-backfill)
        xt_backfill=1; xt_window=""; s3_backfill=0 ;;
    --s3-archive-backfill)
        xt_backfill=0; xt_window=3; s3_backfill=1 ;;
    *)
        echo "usage: $0 [--extra-timex-backfill | --s3-archive-backfill]   (cron: no argument)" >&2
        exit 2 ;;
esac

BASE=/mnt/I2Rgus_Data/waterline
SCRATCH="$BASE/processed_timex"
# The detector also CLEARS its input folder every run. Its default,
# $BASE/input, is where collect_all_ground_truth.py looks for images to
# click, so this job must never use it -- it would wipe images staged
# for ground-truth collection three times a day.
SCRATCH_INPUT="$BASE/input_timex"
LOCK="$BASE/.timex_cron.lock"

# Water-level timing (timex_timing.py; docs/VALIDATION.md section 2.7): ONE
# line for the detector and the contour step together, so the level time and
# the temporal blend can never change one without the other.
#   legacy  the level at each timex's file-name epoch (the START of its
#           10-min exposure), the detector's temporal blend on, the v6.8 timex
#           bias (calibration/timex_bias_legacy.json): the products as they
#           have always been made. A line is then 4-8 min older than its level
#           (the blend is recursive): high on the flood, low on the ebb, up to
#           ~0.1 m a frame at spring rates (review finding C-B1).
#   mid     the level, the waves and the stale-gap check at mid-exposure (the
#           file-name epoch + 300 s), the blend off, and the timex bias
#           re-derived with it off (calibration/timex_bias_mid.json, which only
#           recalibrate_timing.py writes, on this computer). Its detections are
#           archived in archive/processed_timex_mid, never mixed with the
#           blended ones (a blended line given a mid-exposure level is worse
#           than either mode).
# Before setting mid: recalibrate_timing.py (derive, then compare: it must
# print PASS), then its backfill, which re-detects archive/images_timex into
# archive/processed_timex_mid; run the backfill again right before the switch.
# Going back to legacy: the legacy archive is kept as it was, but holds no
# detection of the photos taken while the cron ran in mid (it archives only
# the mid ones): re-detect those days of archive/images_timex in legacy into
# archive/processed_timex, or the legacy maps and DEMs have a gap there.
TIMING_MODE=legacy
case "$TIMING_MODE" in
    mid) ARCHIVE_CSV="$BASE/archive/processed_timex_mid" ;;
    *)   ARCHIVE_CSV="$BASE/archive/processed_timex" ;;    # an unknown mode is refused below
esac
ARCHIVE_IMG="$BASE/archive/images_timex"
ARCHIVE_RAS="$BASE/archive/ras_c2"
LOG="$BASE/logs/timex_cron.log"

# Keep every timex image. Disk is not the constraint (1.7 TB free, this
# grows ~9 GB/year, about twice that with the extra :15/:45 timex) and
# keeping them is what allows the whole archive to be REPROCESSED when
# the detector or its thresholds change -- which
# has already been necessary several times. Set to a glob such as
# "*12_00_00*.timex.jpg" to keep only a daily backdrop instead.
BACKDROP_PATTERN="all"

# The detector's debug images (8 energy PNGs per frame, ~8 MB, one folder
# per frame under $BASE/debug) are written on every run and nothing in this
# job reads them back: they are for looking at a frame that went wrong. At
# ~60 daylight frames a day they grow ~0.5 GB a day without limit (the
# detector only clears its input and output folders). Each run removes the
# frame folders last changed DEBUG_KEEP_DAYS or more days ago (only folders
# named like a photo, so anything else kept in DEBUG_DIR stays; DEBUG_DIR
# may be a link to another disk: prune_debug_images below). Detection
# is unaffected: the detector never reads debug/ (its temporal blend uses
# the previous frame's CSV). Set to "" to keep every debug image.
DEBUG_DIR="$BASE/debug"
DEBUG_KEEP_DAYS=7

# The other Argus products, kept the same way, each in archive/images_<product>.
# The wave models read the BRIGHT image, so without it the live wave record
# can never be recomputed when a model improves; dark/snap/var are what a
# multi-product model would train on. About 4.5 GB/year per product per camera.
# Set to "" to stop (what is already archived stays).
ARCHIVE_PRODUCTS="bright dark snap var"

# Water level source. GNSS-R is preferred over the tide model: it is a
# MEASUREMENT at this station, already referenced to NAVD88 (so it
# needs no datum offset), and it includes surge and setup that an
# astronomical model cannot predict. Its cost is latency -- gnssrefl
# processing runs about 2 days behind, so the newest maps cover
# day-2 through day-8 rather than today. daily_elevation_map.py
# anchors its window to the last date present in the data, not to
# today, so that lag is reported honestly rather than silently
# shortening the range.
GNSSR_SPLINE=/home/argus_user/GNSS/v4.1/products/refl_code/Files/usgs/usgs_spline_out.txt
CONTOURS="$BASE/contour_points_timex.csv"

# Waterline consistency (waterline_consistency.py). In one image column
# the waterline row must move DOWN the photo as the water rises (nearer
# the camera); lines, or parts of lines, that the other lines from the
# same camera and nearby days clearly contradict (by more than 0.75 m of
# elevation) are left out of the maps, the ground points and the DEM. On
# 29 Sep - 5 Oct 2026 C1 drew +1 m lines seaward of -0.5 m lines on the
# right of its frame, and the DEM's southern ~80 m (C1 only) came out
# blanked for spread. Columns where the rows run AGAINST the water level
# -- the detector wrong for most lines there, e.g. a search-envelope
# floor above the high-tide waterline -- are named in a WARNING in this
# log, and the lines there are judged against the lower-water lines.
# Before that, a camera-day whose lines all sit a metre or more off where
# the other days put the same water level (snow or a wrack line on the
# beach, a camera that moved: 22 Jan 2025) is left out whole, with a
# WARNING naming it -- the station status reads WARN while that day is in
# the window. (The DEM step also drops runs of a line that cross the shore
# on the ground: dem_from_contours.py, waterline_track.py.)
# The unfiltered file is kept as it is; the filtered copy is
# CONTOURS_QC, the report of every line affected is CONSISTENCY_REPORT,
# and waterline_consistency_<cam>.png shows the last week's rejections on
# a photo. If the filter fails, everything downstream uses the unfiltered
# file (WARNING in the log) -- no product is lost. Set CONSISTENCY_ENABLE=0
# to skip it.
CONSISTENCY_ENABLE=1
CONTOURS_QC="$BASE/contour_points_timex_qc.csv"
CONSISTENCY_REPORT="$BASE/waterline_consistency_report.csv"
CONSISTENCY_PLOT="$BASE/waterline_consistency"

# Map windows. The 7-day map is the diagnostic one: over a week a
# filled band is still mostly measurement repeatability. Over 30 days
# real morphological change dominates, so the monthly map shows change
# but no longer says anything useful about repeatability.
#
# MAP_MONTH_MAX_LINES caps how many lines the monthly map draws. A
# 30-day window holds 500+ waterlines, which saturate the intertidal
# zone into a solid mass with the photo invisible behind it. The cap
# subsamples EVENLY IN TIME, not every Nth file, because captures are
# irregular -- nights and bad-weather frames are missing, so
# index-based thinning would over-represent the good stretches.
MAP_WEEK_DAYS=7
MAP_MONTH_DAYS=30
MAP_MONTH_MAX_LINES=0

# Georectification and DEM.
#
# The DEM is rebuilt from the FULL archive every run, not just the
# newest points: repeat tidal crossings are what make each cell well
# determined, so more history means a better surface, not a stale one.
#
# DEM_CELL of 2 m is a compromise. Below the georectification's own
# 0.33 m accuracy there is nothing to gain; well above it the beach
# profile gets smoothed away. DEM_MIN_POINTS rejects cells resting on
# one or two detections, and DEM_MAX_SPREAD blanks cells where repeat
# crossings disagree by more than half a metre -- those are not
# measuring a single surface.
#
# Set DEM_ENABLE=0 to skip this stage without editing anything else.
DEM_ENABLE=1
CAL="$BASE/calibration"
GROUND="$BASE/contour_points_ground.csv"
DEM_STEM="$BASE/dem_intertidal"
DEM_CELL=2.0
DEM_MIN_POINTS=3
DEM_MAX_SPREAD=0.5

# Runup from C2 timestacks (runup_from_timestack.py): swash positions
# along each line, in metres.
#
# cleanup.sh moves ras.tiff files to S3, but GNSS-R lags ~2 days, so
# the C2 stacks are copied into $ARCHIVE_RAS (~9 MB each, ~270 MB/day,
# ~100 GB/year) and the runup script runs over that archive with
# --require-water-level: each stack is processed once, on the first run
# after GNSS-R covers it. C2 lines 1 and 2 cross the swash; 3 and 4 sit
# on the upper beach and dune foot. Results: runup_c2_line<N>.csv.
#
# Set RUNUP_ENABLE=0 to skip this stage (stacks are still archived).
RUNUP_ENABLE=1
RUNUP_LINES="1 2"
RAS_SOURCE=/mnt/I2Rgus_Data/ImageProducts/products

# Offshore waves (fetch_buoy_waves.py). NDBC keeps only 45 days online,
# so every run merges the buoy's recent record into WAVES_CSV. Each
# waterline is then tagged with the offshore wave height at its capture
# time, and the DEM leaves out frames above DEM_MAX_HS: in big waves the
# swash sits above still water by the wave setup, so those waterlines
# are given an elevation that is too low for where they lie. On Sep 23
# 2026 frames in 3.8-3.9 m waves (week median 1.0 m) plotted ~0.5 m high.
# 44008 faces the open Atlantic like Marconi; heights are an offshore
# index, not the breaking height. Set DEM_MAX_HS="" to keep all frames.
# GNSS-R quality control (gnssr_qc.py). GNSS-R degrades in big waves
# (Sep 25-26 2026: up to ~4 m above the tide). Each run archives the NOAA
# Chatham gauge in NAVD88, checks every GNSS-R reading against it
# (plus gross-range, spike and rate tests), writes a report and a 7-day
# plot, and the contour and runup stages drop failed readings.
TIDE_GAUGE=8447435
GAUGE_CSV="$BASE/archive/gauge_${TIDE_GAUGE}.csv"
GNSSR_QC_CSV="$BASE/archive/gnssr_qc.csv"

WAVE_BUOY=44008
WAVES_CSV="$BASE/archive/waves_${WAVE_BUOY}.csv"
DEM_MAX_HS=1.5

# Day consistency: leave out a camera-day whose waterlines sit, on median,
# more than this far (m) from the DEM built without that day. Catches days
# whose lines are displaced as a whole, which the tide-direction check
# (direction only) cannot see. Set to "" to disable.
DEM_MAX_DAY_OFFSET=0.15

# Rolling-window DEMs. The whole-archive DEM pools weeks of data, which
# blurs real beach change into "spread" (Sep 2026: 0.278 m for Sep 11-23
# against 0.231 m for Sep 11-14 alone, with more cells filled). Each run
# also builds a DEM from the last DEM_WINDOW_DAYS days, keeps a dated copy
# in DEM_SERIES, and maps the change from the DEM a window earlier
# (dem_change.py). Set DEM_WINDOW_DAYS="" to skip.
DEM_WINDOW_DAYS=7
DEM_SERIES="$BASE/archive/dems"
# Report-only check of the change map's level of detection when the crossings of one day share an
# error (its water level, setup, pointing): set to 1 and the window DEM also writes
# <stem>_sigma_day.asc (dem_from_contours.py --day-block-se) and dem_change.py prints a DAY-BLOCK
# LEVEL OF DETECTION block (--day-block-lod) beside its usual lines. The DEMs, the change grids and
# the map stay exactly as they are. "" = off (the default).
DEM_DAY_BLOCK_LOD=""

# Wave-setup correction (extract_elevation_contours.py --setup-coef): each
# waterline's elevation becomes water level + C*sqrt(Hs*L0), Hs and Tp from
# the wave record the contours carry (offshore_hs_m, offshore_tp_s). A timex
# shows the water's edge where waves run up to, above still water, so
# without it the DEM reads low in rough water.
#
# C = 0.037, kept after a recheck in Oct 2026. What each fit on the
# 29 Sep - 5 Oct 2026 waterlines gives:
#  - the first fit (8 Oct), against the 2026-09-29 RTK transects: per frame
#    C = -(line - RTK)/sqrt(Hs*L0), each line taken where it lay WITHOUT
#    setup: median 0.037, 90% 0.028-0.058 (14 frames; every crossing,
#    so the survey-floor bias below applies to it too);
#  - repeat crossings of a cell, no survey: dem_from_contours.py --fit-setup
#    on lines built with C = 0 prints a near-best band (the C whose median
#    spread is within 5 mm of its best) of +0.006 to +0.034 on the filtered
#    lines with --max-hs 1.5 (best 0.026, a flat minimum; 0.037 spreads
#    6 mm more) and +0.026 to +0.040 on the unfiltered rows, also with
#    --max-hs 1.5 (best 0.030); the same spread with each line re-projected
#    at still water + setup gives 0.029 (90% ~0.00-0.04); the within-cell
#    slope of elevation on sqrt(Hs*L0), each line re-projected, gives 0.043
#    (90% 0.026-0.053);
#  - the RTK transects stop at their lowest shot, +1.17 to +1.80 m. A line
#    below that can only read low on them, and one that would read high at
#    that level lands seaward of the survey and drops out, so a fit over
#    every crossing is biased by where the survey stops (re-projected, all
#    crossings: 0.067). Over only lines 0.1-0.2 m or more above the lowest
#    shots, re-projected: ~0.043-0.046 (day-block 90% ~0.02-0.055).
# (The re-projected fits, 0.029, 0.043, 0.067 and 0.043-0.046, come from a
# scratch analysis made in Oct 2026, not from code in this repository.)
# 0.037 lies inside each 90% interval above that the survey floor does not
# bias (~0.00-0.04, 0.026-0.053, ~0.02-0.055) and inside the --fit-setup
# band of the unfiltered rows; the filtered lines' band stops just below
# it. It is the Stockdon et al. (2006) setup, 0.35*beta_f*sqrt(H0*L0), for
# a ~1:10 beach face (beta_f ~0.106). The RTK cannot pin C more closely:
# an RTK survey reaching the low-tide line, on days with different waves,
# would. Refit (repeat crossings on contours built with SETUP_COEF="") if
# the wave source (WAVE_BUOY / USE_MARCONI_WAVES) changes, and read what
# --fit-setup prints: it offers a C to apply only when C = 0 and the C in
# use (this SETUP_COEF) both lie outside its near-best band and the
# minimum is not flat. One week's curve is noisy and can sit near 0 (the
# C = 0 lines of 29 Sep - 2 Oct 2026 alone, filtered, --max-hs 1.5: band
# -0.020 to +0.010, best -0.004, "not distinguishable from C = 0"), so
# adopt a C only when it holds over several weeks of different waves.
# About +0.37 m at Hs 1 m, Tp 8 s; the DEM moves ~0.06 m per 0.01 of C.
# Changing C changes every DEM, but the
# week-to-week change rebuilds both weeks with the current setting
# (dem_change.py --rebuild), so a new C does not show there as change.
# survey_products.py and historical_forcing.py carry the same C (their
# SETUP_COEF): change all three together.
SETUP_COEF="0.037"
# Which setup model SETUP_COEF switches on (setup_model.py). "" (the default,
# the station's since 6 Oct 2026): C*sqrt(Hs*L0) above. "stockdon" (opt-in,
# NOT the station's): Stockdon et al. (2006) k*beta_f*sqrt(H0*L0), with the
# foreshore slope beta_f measured for each frame on the dated DEM of
# DEM_SERIES nearest its day (within 7 days), over the frame's swash band,
# and H0 the Hs deshoaled from 21 m to deep water; a frame no DEM serves
# keeps C's setup (beta_f = SETUP_COEF/k). Switch only when
# evaluate_setup_model.py, run on the survey-date products, recommends it
# (it refits C and k against the RTK and lidar surveys with leave-one-
# survey-out cross-validation). SETUP_STOCKDON_K: k, "" = the paper's 0.35
# (or the k evaluate_setup_model.py recommends). Every DEM changes with the
# model, and survey_products.py keeps C (its products are recomputed with
# SETUP_COEF whatever this says).
SETUP_MODEL=""
SETUP_STOCKDON_K=""
# Where each frame's setup comes from (extract_elevation_contours.py --setup-source).
# "" or "model" (the default, the station's): the model above, the rows and
# every file exactly as before. "auto" (opt-in, NOT the station's): the setup
# MEASURED on the c2 runup timestack of the frame's own collection where
# there is one (archive/setup_measured_c2.csv, which measured_setup.py
# writes; this cron does not run it), the model's elsewhere; "measured":
# that one only, no setup without it. A measured setup must stand on a DEM
# built with the MODEL's setup: on DEMs built from measured setups the error
# passes from DEM to DEM with unit gain, and the DEM drifts and loses the
# beach's change (measured_setup.py, rule 2). So while it is on, this cron
# also runs the contour, filter, georectification and window-DEM steps a
# second time with the model's setup into DEM_SERIES_MODEL (its work files
# in MODEL_WORK; no page, map or change map), which measured_setup.py reads
# by default; that roughly doubles the contour stage's time. Switch only as
# docs/VALIDATION.md 4.12 says. Any other value is ignored (the model, with a
# WARNING); so is the switch while that file is missing, empty or not
# measured_setup.py's (a WARNING too).
SETUP_SOURCE=""
DEM_SERIES_MODEL="$BASE/archive/dems_model"
MODEL_WORK="$BASE/archive/setup_model_chain"
# If GNSS-R falls further behind than this, something has stopped --
# 2 days is normal, so this allows generous margin before complaining.
GNSSR_STALE_DAYS=5
# The date the GNSS-R record starts and the MOST days with readings it has
# had, remembered from the runs that accepted it ("YYYY-MM-DD N"). Contours,
# ground points, DEM and runup are all rebuilt from the WHOLE archive and
# drop every frame the spline does not cover, so a spline that suddenly
# starts later (gnssrefl refitted only part of the record -- what a
# calendar-year fit did on 2 January) or has lost days in the middle would
# silently remove those frames. Such a spline is refused and the previous
# products kept. N is a high-water mark, so a few days lost run after run
# add up and are refused too. Delete this file if the record was shortened
# on purpose (it is written again, from that spline, on the next run).
GNSSR_START_FILE="$BASE/archive/gnssr_record_start.txt"
GNSSR_MAX_LOST_DAYS=3

# Camera pointing log (pointing_daily.py). LOG ONLY: nothing here changes a
# product; every waterline is still georectified with the calibrations of
# step 6 as they are. Each run, for each camera and each complete UTC day of
# the last 7 not yet logged (at most 2 a run, so a backlog fills over a few
# runs; off the station a camera-day of 2 frames took 14 s with its
# reference, not yet timed on the NUC), up to 3 archived timex taken at the
# times of day of the camera's references are matched against the references
# nearest their time of day (land features, the survey products' matcher; a
# frame that passes on a day that reads 'ok' becomes the reference of its hour,
# archive/pointing_daily_reference/<cam>/rolling/), each gated as survey_products.py
# --correct-pointing gates a day (40+ inliers, turn_sigma 4+, inliers spread
# 180 px+, a turn of 2.5 deg or less), and the day's turn from the reference
# is written to archive/pointing_daily_<cam>.json with the EO a correction
# would use, and one line per day to this log (no WARNING: a camera that
# turned reads 'MOVED' there; look before trusting the maps). c1 turned
# -1.2 deg of pan on 26-28 Sep 2026 and nothing here saw it. The reference:
# pointing_check.py's bank (calibration/pointing/<cam>/) at this
# calibration, else a frame of the calibration's own day still in the
# archive, else none (the log says how to give one: --reference-day). Set
# POINTING_LOG_ENABLE=0 to skip.
POINTING_LOG_ENABLE=1

mkdir -p "$SCRATCH" "$SCRATCH_INPUT" "$ARCHIVE_CSV" "$ARCHIVE_IMG" "$ARCHIVE_RAS" "$(dirname "$LOG")"

log() { echo "[$(date -u '+%Y-%m-%dT%H:%M:%SZ')] $*" >> "$LOG"; }

# ANOTHER STATION. coastcam-station-setup (./setup.sh --waterline) writes
# waterline_station.conf beside this script on a station other than CACO-05:
# its cameras, calibration files, detector options, GNSS-R file, gauge, buoy,
# setup and DEM choices, and the switches below. It is read here, after every
# CACO-05 setting above, so its values win; waterline_station_check.py first
# checks it (KEY="value" lines of known names only, nothing a shell would run)
# and a refused file stops the run with a FATAL line. CACO-05 has no such
# file: every name below then keeps the CACO-05 value written next to it, and
# this script runs exactly as before. Not tracked by git (.gitignore).
#   WATERLINE_STAGE  "archive": stage 1, the timex pictures are kept and
#                    nothing else runs (no detection, maps or DEM); "" runs all
#   CAMS             the cameras mapped; CAL_IO_C2="" / CAL_EO_C2="" for one
#   OWG_ENABLE       1 runs owg.sh (CACO-05's optical wave gauge) in step 5c
#   DETECTOR_ARGS    added to the detector's options (e.g. a profile JSON)
#   CAL_IO_C1 ...    calibration file names, in $CAL
# (The station file can only set names; these come from it, never from the
# environment the job was started with.)
unset WATERLINE_STAGE CAMS OWG_ENABLE DETECTOR_ARGS CAL_IO_C1 CAL_EO_C1 CAL_IO_C2 CAL_EO_C2
# ... and the DEM archive's settings (THE DEM ARCHIVE below; S3_ARCHIVE_PREFIX the only one a station file sets)
unset S3_ARCHIVE_PREFIX ARCHIVE_AFTER_LOCAL S3_ARCHIVE_MAX_DAYS S3_ARCHIVE_KEEP_DAYS S3_ARCHIVE_AWS
if [ -f "$BASE/waterline_station.conf" ]; then
    if ! python3 "$BASE/waterline_station_check.py" check-overlay --conf "$BASE/waterline_station.conf" \
            2>> "$LOG" > /dev/null; then
        log "FATAL: $BASE/waterline_station.conf refused (see above): nothing run. It is coastcam-station-setup's file: run ./setup.sh --waterline again"
        exit 1
    fi
    . "$BASE/waterline_station.conf"
fi
: "${WATERLINE_STAGE=}" "${CAMS=c1 c2}" "${OWG_ENABLE=1}" "${DETECTOR_ARGS=}"

# THE C2 SEARCH WINDOW (CACO-05 only: no waterline_station.conf). Near the
# camera (the right, lower end of the c2 picture) the late-November water's
# edge lay below the detector's c2 search band and below its crop (row 1024),
# so the c2 lines stopped there (docs/VALIDATION.md 2.13). detector_c2_window.json
# keeps the far end as tuned and lowers the band's floor toward the camera,
# with the crop to 0.70 of the height; the detector reads it with its own
# --profile-json option (waterline_detector_v5.py itself is not changed). It
# reaches both detector calls (the half-hourly timex and the extra timex).
# To stop it without editing anything: touch detector_c2_window.off here;
# remove that file to use the window again.
if [ ! -f "$BASE/waterline_station.conf" ] && [ -f "$BASE/detector_c2_window.json" ]; then
    if [ -e "$BASE/detector_c2_window.off" ]; then
        log "c2 search window: off ($BASE/detector_c2_window.off), the detector's own c2 band and crop"
    else
        DETECTOR_ARGS="${DETECTOR_ARGS:+$DETECTOR_ARGS }--profile-json $BASE/detector_c2_window.json"
        log "c2 search window: $BASE/detector_c2_window.json (crop to 0.70, band floor lowered near the camera; to stop it: touch $BASE/detector_c2_window.off)"
    fi
fi
: "${CAL_IO_C1=CACO05_c1_20240801_IO.yaml}" "${CAL_EO_C1=CACO05_c1_20251113_EO-CV.yaml}"
: "${CAL_IO_C2=CACO05_c2_20240801_IO.yaml}" "${CAL_EO_C2=CACO05_c2_20251113_EO-CV.yaml}"

# THE DEM ARCHIVE (step 7d: s3_archive below, s3_archive.py, docs/DEM_ARCHIVE.md). The 7-day DEM's
# products are rebuilt in place three times a day, so one set a day is kept, for change over time: by
# the first run to reach step 7d at or after ARCHIVE_AFTER_LOCAL on this computer's clock on the day
# it started (the 20:55 run, the day's last; or a 19:25 run still going then, whose weekly frames made
# the 20:55 run SKIPPED), and only when that run rebuilt the 7-day DEM (dem_from_contours.py exit 0 or
# 3, the signal dem_aerial / dem_aerial_drop use: never an older DEM as the day's), into
# archive/dem_daily/<YYYY-MM-DD>/ (the local date): the DEM, spread and count GeoTIFFs, the DEM's
# info.json, its page, map, aerial page and KMZ, the change map and the 7-day elevation maps that THIS
# run wrote, each name starting with the date, and <date>_manifest.json (the window, the counts, the
# calibration files and their sha256, the commit, each file's size and sha256). A day folder is made
# whole, then never replaced or added to. Then every day folder not yet on S3 (oldest first, at most
# S3_ARCHIVE_MAX_DAYS a run) goes to ${S3_ARCHIVE_PREFIX}daily/<YYYY>/<YYYY-MM-DD>/, NEVER
# OVERWRITING: one `aws s3 ls` of the day, then `aws s3 cp` of each file whose key is absent, one file
# a call, each call with a timeout; a key already there is never sent again (another size: a
# WARNING); never sync, --delete, rm or mv. archive/dem_daily/<date>.uploaded then keeps the listing
# and later runs skip the day. A failed upload (network, credentials, a hung call) is a WARNING, never
# an ERROR (station_status.py reads ERROR as ALERT); a day that fails does not hold up the next; the
# next evening run takes it up again. The earlier runs print one line and do nothing. An evening run
# whose 7-day DEM was not rebuilt archives no day.
#   S3_ARCHIVE_PREFIX     CACO-05: s3://cmgp-coastcam/cameras/caco-05/waterline/. Another station: its
#                         waterline_station.conf's (its own folder: CACO-05's is refused), else "": the
#                         local archive only
#   ARCHIVE_AFTER_LOCAL   HH:MM on this computer's clock (its crontab's): the first run to reach step 7d
#                         from then on (on the day it started) archives the day
#   S3_ARCHIVE_MAX_DAYS   day folders uploaded a run, at most (the catch-up after failed uploads)
#   S3_ARCHIVE_KEEP_DAYS  "" keeps every local day folder; N removes those older than N days, and only
#                         once S3 holds this station's copy of each of their files under this prefix
#                         (their .uploaded marker stays)
#   S3_ARCHIVE_AWS        the AWS CLI with the station's credentials (cron's PATH has no /usr/local/bin)
# The history already in archive/dems: --s3-archive-backfill (above; docs/DEM_ARCHIVE.md has the size).
# These are ': "${NAME=value}"' lines (unset above, so never from the job's environment), not NAME=
# lines: the readers of the cron's column-0 NAME= lines see the same lines (test_station_overlay.py d).
if [ -f "$BASE/waterline_station.conf" ]; then
    : "${S3_ARCHIVE_PREFIX=}"
else
    : "${S3_ARCHIVE_PREFIX=s3://cmgp-coastcam/cameras/caco-05/waterline/}"
fi
: "${ARCHIVE_AFTER_LOCAL=20:30}" "${S3_ARCHIVE_MAX_DAYS=10}" "${S3_ARCHIVE_KEEP_DAYS=}"
: "${S3_ARCHIVE_AWS=/usr/local/bin/aws}"

# The detector's debug images (see DEBUG_KEEP_DAYS): removes the frame
# folders directly in folder $1 last changed $2 or more days ago, by their
# modification time, and logs how many went -- and, with a WARNING, how many
# could not (each folder found is looked for again afterwards, not assumed
# gone).
#   * Only folders named as the detector names them (debug_directory(): the
#     photo's name without its extension, an Argus epoch of 10 digits and a
#     dot first, e.g. 1727712000.Mon.Sep.30_16_00_00.GMT.2024.CACO05.c1.timex),
#     so a folder kept there by hand, or the wrong folder in DEBUG_DIR, is
#     never removed.
#   * find -H: $1 may itself be a link (the debug images on another disk);
#     without -H find looked at the link, not the folder, and pruned nothing.
#     Links inside it are never followed (-type d does not match a link).
#   * A days value that is not a whole number is a WARNING in the log (the
#     arithmetic on it failed with a message on the job's stderr only, and
#     nothing was pruned, run after run, with no word in the log). A whole
#     number is read in base 10: bash reads 08 or 09 as a bad octal number.
#   * One cut-off time, $2 days before now, taken once and used by both
#     finds (! -newermt: last changed at or before it; the same folders
#     -mtime +($2 - 1) matches). With -mtime each find measured the age from
#     its own start, so a folder that reached the limit while rm was running
#     was counted as left but never tried: a false WARNING (the station
#     status WARN for that run) and one fewer logged as removed.
#   * What is left is counted from the list the first find returned, each
#     folder looked for again by its name. A second find missed a folder rm
#     had emptied but could not remove (DEBUG_DIR not writable by the job, a
#     subfolder of another user): emptying it makes it new again, so it was
#     logged as removed, with no WARNING. The list is only counted, a line
#     at a time (a frame name never holds a newline); rm is handed the
#     names by find itself.
prune_debug_images() {
    local dir="$1" keep="$2" cut old p n_old=0 n_left=0
    local frame='[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9].*'
    if [ -z "$keep" ] || [ ! -d "$dir" ]; then
        return 0
    fi
    if ! [[ "$keep" =~ ^[0-9]+$ ]]; then
        log "WARNING: DEBUG_KEEP_DAYS='$keep' is not a whole number of days: debug images NOT pruned"
        return 0
    fi
    cut=$(( $(date +%s) - 10#$keep * 86400 ))
    old=$(find -H "$dir" -mindepth 1 -maxdepth 1 -type d -name "$frame" ! -newermt "@$cut" 2>/dev/null)
    if [ -z "$old" ]; then
        return 0
    fi
    find -H "$dir" -mindepth 1 -maxdepth 1 -type d -name "$frame" ! -newermt "@$cut" -exec rm -rf {} + 2>/dev/null
    while IFS= read -r p; do
        n_old=$((n_old + 1))
        if [ -e "$p" ]; then
            n_left=$((n_left + 1))
        fi
    done <<< "$old"
    log "debug images: removed $((n_old - n_left)) frame folder(s) $keep or more days old"
    if [ "$n_left" -gt 0 ]; then
        log "WARNING: debug images: $n_left frame folder(s) $keep or more days old could not be removed (permissions?)"
    fi
    return 0
}

# The 7-day DEM as a GeoTIFF (step 6b), for the GPS daily email, which
# attaches it (GPS_code station_health_mail.sh): asc_to_geotiff.py's
# baseline float32 GeoTIFF, NAD83(2011) / UTM 19N with NAVD88 heights,
# nodata -9999, written next to the .asc. It is made in a scratch folder
# beside it and moved into place, so the email never attaches a
# half-written file. A failed conversion (or no .asc) removes the old
# GeoTIFF, with a WARNING: the email then says the file is missing instead
# of sending an older surface as the day's.
dem_geotiff() {
    local asc="$1" tif="${1%.asc}.tif" tmp name
    name="$(basename "$tif")"
    if [ ! -f "$asc" ]; then
        rm -f "$tif"
        log "WARNING: no $(basename "$asc"): window DEM GeoTIFF NOT written"
        return 0
    fi
    if ! tmp=$(mktemp -d "$(dirname "$asc")/.geotiff.XXXXXX"); then
        rm -f "$tif"
        log "WARNING: window DEM GeoTIFF NOT written (no scratch folder beside $(basename "$asc"))"
        return 0
    fi
    if cp "$asc" "$tmp/" && python3 "$BASE/asc_to_geotiff.py" "$tmp/$(basename "$asc")" >> "$LOG" 2>&1             && [ -s "$tmp/$name" ] && mv -f "$tmp/$name" "$tif"; then
        log "window DEM GeoTIFF written: $name"
    else
        rm -f "$tif"
        log "WARNING: window DEM GeoTIFF NOT written (asc_to_geotiff.py, see above); the GPS email will say it is missing"
    fi
    rm -rf "$tmp"
    return 0
}

# The 7-day DEM over an aerial photo, and the same DEM for Google Earth (step
# 6b, dem_aerial.py): <stem>_dem_aerial.png, drawn over the photo that
# fetch_aerial.py keeps in basemap/ (MassGIS orthophoto, else USDA NAIP;
# fetched ONCE, by hand: cd $BASE && python3 fetch_aerial.py), and
# <stem>_dem.kmz (the DEM as a see-through overlay, contours and waterlines,
# to open in Google Earth over its own imagery). Both are made in a scratch
# folder beside the DEM and moved into place, so the email never attaches a
# half-written file. A file not made this run is removed, with a WARNING: the
# email then says it is missing instead of sending an older one. Without the
# photo only the page is skipped (the KMZ needs none). The waterlines are the
# ground file's ($GROUND), the cameras the live EO files ($CAL_EO_C1/_C2).
# When the 7-day DEM is not rebuilt at all (no points in the window, its build
# failed, georectification failed, no calibration, DEM_ENABLE=0) dem_aerial is
# not run: dem_aerial_drop removes the old page and KMZ instead, so they are
# never sent with an older DEM as today's.
dem_aerial() {
    local stem="$1" dir png kmz tmp rc
    dir="$(dirname "$stem")"
    png="$(basename "$stem")_dem_aerial.png"
    kmz="$(basename "$stem")_dem.kmz"
    if ! tmp=$(mktemp -d "$dir/.aerial.XXXXXX"); then
        rm -f "$dir/$png" "$dir/$kmz"
        log "WARNING: aerial page and Google Earth file NOT written (no scratch folder beside $(basename "$stem"))"
        return 0
    fi
    python3 "$BASE/dem_aerial.py" "$stem" --contours "$GROUND" --basemap "$BASE/basemap" \
        --eo "$CAL/$CAL_EO_C1" ${CAL_EO_C2:+--eo "$CAL/$CAL_EO_C2"} --out-dir "$tmp" >> "$LOG" 2>&1
    rc=$?
    if [ $rc -eq 0 ] && [ -s "$tmp/$png" ] && mv -f "$tmp/$png" "$dir/$png"; then
        log "aerial page written: $png"
    else
        rm -f "$dir/$png"
        if [ $rc -eq 5 ]; then
            log "WARNING: aerial page NOT drawn: no usable aerial photo in $BASE/basemap (see the NOTE above; to fetch one: cd $BASE && python3 fetch_aerial.py, with --refresh if one is there); the DEM page, map and GeoTIFF are fine"
        else
            log "WARNING: aerial page NOT drawn (dem_aerial.py, see above); the DEM page, map and GeoTIFF are fine"
        fi
    fi
    # dem_aerial.py writes the KMZ whole or not at all (.part, then renamed), also when the page failed
    if [ -s "$tmp/$kmz" ] && mv -f "$tmp/$kmz" "$dir/$kmz"; then
        log "Google Earth file written: $kmz"
    else
        rm -f "$dir/$kmz"
        log "WARNING: Google Earth file NOT written (dem_aerial.py, see above)"
    fi
    rm -rf "$tmp"
    return 0
}

# The 7-day DEM was not rebuilt this run: its aerial page and KMZ are removed
# (a WARNING when there was one), not left to be sent as today's.
dem_aerial_drop() {
    local stem f gone=""
    [ -n "$DEM_WINDOW_DAYS" ] || return 0
    stem="${DEM_STEM}_${DEM_WINDOW_DAYS}day"
    for f in "${stem}_dem_aerial.png" "${stem}_dem.kmz"; do
        if [ -e "$f" ]; then
            rm -f "$f"
            gone="$gone $(basename "$f")"
        fi
    done
    [ -n "$gone" ] && log "WARNING: the ${DEM_WINDOW_DAYS}-day DEM was not rebuilt ($1): removed the older$gone"
    return 0
}

# The day's DEM archive (step 7d; THE DEM ARCHIVE above): s3_archive.py daily, on every run, given the
# 7-day DEM's exit this run ($1: 0 or 3 = rebuilt, as for dem_aerial; "" = not built this run), the
# run's start (bash's SECONDS: only files written since then are archived, never an older picture), the
# calibration files the build used and the settings above. It acts from ARCHIVE_AFTER_LOCAL on only. The
# script failing is a WARNING here; no product depends on it.
s3_archive() {
    [ -n "$DEM_WINDOW_DAYS" ] || return 0
    python3 "$BASE/s3_archive.py" daily --base "$BASE" --dem-rc "$1" \
        --run-start "$(( $(date +%s) - SECONDS ))" \
        --stem "${DEM_STEM}_${DEM_WINDOW_DAYS}day" --series "$DEM_SERIES" --window-days "$DEM_WINDOW_DAYS" \
        --cams "$CAMS" --map-days "$MAP_WEEK_DAYS" \
        --cal "$CAL/$CAL_IO_C1" --cal "$CAL/$CAL_EO_C1" \
        ${CAL_IO_C2:+--cal "$CAL/$CAL_IO_C2"} ${CAL_EO_C2:+--cal "$CAL/$CAL_EO_C2"} \
        --after "$ARCHIVE_AFTER_LOCAL" --s3-prefix "$S3_ARCHIVE_PREFIX" --max-days "$S3_ARCHIVE_MAX_DAYS" \
        --keep-days "$S3_ARCHIVE_KEEP_DAYS" --aws "$S3_ARCHIVE_AWS" >> "$LOG" 2>&1 \
        || log "WARNING: DEM archive (s3_archive.py) failed (see above); the DEM products are unaffected"
    return 0
}

# --s3-archive-backfill (by hand; THE DEM ARCHIVE above): s3_archive.py backfill under this run's lock,
# with the settings above: a day folder from each dated window DEM in DEM_SERIES that no day folder
# holds, then the uploads (never overwriting). Its lines go to the log and to the terminal.
s3_archive_backfill() {
    if [ -z "$DEM_WINDOW_DAYS" ]; then
        log "DEM archive backfill: DEM_WINDOW_DAYS is empty: no window DEMs, nothing to do"
        return 0
    fi
    python3 "$BASE/s3_archive.py" backfill --base "$BASE" --have-lock --series "$DEM_SERIES" \
        --window-days "$DEM_WINDOW_DAYS" --stem-name "$(basename "$DEM_STEM")_${DEM_WINDOW_DAYS}day" \
        --s3-prefix "$S3_ARCHIVE_PREFIX" --aws "$S3_ARCHIVE_AWS" 2>&1 | tee -a "$LOG"
    [ "${PIPESTATUS[0]}" -eq 0 ] || log "WARNING: DEM archive backfill (s3_archive.py) failed (see above)"
    return 0
}

# The model-only DEM series (step 6c; only while SETUP_SOURCE is on): the
# measured setups must stand on DEMs built with the MODEL's setup
# (measured_setup.py, rule 2), so the contour, consistency, georectification
# and window-DEM steps of this run go again with the model's options
# ($model_setup_arg: the station's own chain as it would be with SETUP_SOURCE
# off) into DEM_SERIES_MODEL, measured_setup.py's default profile. Every
# file of it is in MODEL_WORK or that series: no page, map or change map,
# nothing the station shows. A failure is a WARNING; measured_setup.py then
# finds no DEM young enough after 3 days, and those collections keep the
# model's setup (auto).
build_model_series() {
    local mc="$MODEL_WORK/contour_points_model.csv" mq="$MODEL_WORK/contour_points_model_qc.csv"
    local mg="$MODEL_WORK/contour_points_ground_model.csv" use rc
    mkdir -p "$MODEL_WORK" "$DEM_SERIES_MODEL"
    rm -f "$mc" "$mq" "$mg"
    if ! python3 "$BASE/extract_elevation_contours.py" "$GNSSR_SPLINE" \
            --processed-dir "$ARCHIVE_CSV" $waves_arg $model_setup_arg $qc_arg $level_arg \
            --timing-mode "$TIMING_MODE" \
            --output "$mc" >> "$LOG" 2>&1; then
        log "WARNING: model-only DEM series: contour extraction failed (see above); $DEM_SERIES_MODEL not updated"
        return 0
    fi
    use="$mc"
    if [ "$CONSISTENCY_ENABLE" = "1" ]; then
        if python3 "$BASE/waterline_consistency.py" "$mc" --output "$mq" \
                --report "$MODEL_WORK/waterline_consistency_report_model.csv" >> "$LOG" 2>&1 && [ -s "$mq" ]; then
            use="$mq"
        else
            log "WARNING: model-only DEM series: consistency filter failed; its DEM uses the unfiltered lines (as the station's chain would)"
        fi
    fi
    if ! python3 "$BASE/georectify.py" "$use" "$mg" \
            --io-c1 "$CAL/$CAL_IO_C1" \
            --eo-c1 "$CAL/$CAL_EO_C1" \
            ${CAL_IO_C2:+--io-c2 "$CAL/$CAL_IO_C2"} \
            ${CAL_EO_C2:+--eo-c2 "$CAL/$CAL_EO_C2"} >> "$LOG" 2>&1; then
        log "WARNING: model-only DEM series: georectification failed (see above); $DEM_SERIES_MODEL not updated"
        return 0
    fi
    python3 "$BASE/dem_from_contours.py" "$mg" "$MODEL_WORK/dem_window" $hs_arg \
        --last-days "$DEM_WINDOW_DAYS" --series-dir "$DEM_SERIES_MODEL" \
        ${DEM_DAY_BLOCK_LOD:+--day-block-se} \
        --cell "$DEM_CELL" \
        --min-points "$DEM_MIN_POINTS" \
        --max-spread "$DEM_MAX_SPREAD" --no-plot >> "$LOG" 2>&1
    rc=$?
    if [ $rc -eq 0 ]; then
        log "model-only window DEM written (dated copy in $DEM_SERIES_MODEL: measured_setup.py's profile)"
    elif [ $rc -eq 4 ]; then
        log "WARNING: model-only window DEM not built: no waterline points left in the last ${DEM_WINDOW_DAYS} days"
    else
        log "WARNING: model-only window DEM build failed (exit $rc, see above)"
    fi
    return 0
}

# EXTRA TIMEX: four samples an hour (steps 2b and 3, stage 1, --extra-timex-backfill).
# coastcam-station-setup's extra_timex.sh (on CACO-05 installed by its
# tools/extra_timex_install.sh, never by setup.sh) records one more 10-min timex
# of each camera at :15 and at :45, between the half-hourly captures, into
# /mnt/I2Rgus_Data/extra_timex/YYYY-MM-DD/ (the picture's local date; the timex
# and snap; never into ImageProducts, never stamped, never to latest/). Named as
# the capture names its timex, so every step after detection takes them as it
# takes the :00/:30 ones. Without that folder (no extra timex installed) none of
# this runs and the run logs nothing more: the cron as before.
#   * A SECOND detector run, after step 2 has archived the first one's CSVs (the
#     detector clears its input and output folders on start), with --source-dir
#     a scratch folder holding only the extra timex pictures with no detection
#     yet (no <photo>.csv in ARCHIVE_CSV) in the dated folders of the last
#     xt_window days (3: today and the 2 days before, by folder name; enough for
#     a missed run or two). Its other options are step 1's (TIMING_MODE,
#     DETECTOR_ARGS, the scratch and debug folders). Older days: the backfill.
#   * Separate runs keep each sequence at 30-min spacing, :00/:30 in the first
#     and :15/:45 in the second: the detector's temporal blend (legacy mode: 30%
#     of the same camera's previous frame, up to 35 min earlier) and the v6.8
#     timex bias were tuned at that spacing. One run over all four would blend
#     each frame with one 15 min older. Within the second run the first new
#     frame of each camera would have no previous frame (its predecessor was
#     detected by an earlier run: at the 12:30, 19:25 and 20:55 runs the
#     previous day's 20:45, 12:45 and 19:15, 3 a camera a day), so that
#     predecessor, when it is at most 35 min older, goes into the source folder
#     too, as the blend's previous frame (its CSV is already archived and
#     cp -pn keeps it); the new frame is then blended as in one long sequence.
#     The first frame after a real gap stays unblended, as in the first run
#     (e.g. the 20:00 frame at the 20:55 run, after cleanup.sh has moved 19:30).
#     An empty picture (0 bytes: an extra run stopped while writing it) is
#     skipped with a line in the log, never given to the detector (it would
#     log an ERROR every run); one cp cannot copy is a WARNING.
#   * Its CSVs are archived as step 2 archives (cp -pn), and step 3 keeps the
#     extra timex pictures of the same days in ARCHIVE_IMG (cp -pn,
#     BACKDROP_PATTERN as for the others), so the maps draw them on their own
#     photo. A picture the detector rejects (no CSV) is tried again by every
#     run while it is in the window.
#   * Stage 1 (WATERLINE_STAGE=archive) keeps the extra timex pictures of the
#     window too, nothing else.
#   * --extra-timex-backfill (by hand, once, e.g. after the 20:55 run: it holds
#     the cron's lock, and a cron run meanwhile is SKIPPED): every dated folder,
#     oldest first, one detector run per day (each a sequence of its own), the
#     pictures kept; the debug images of a backfill go to a scratch folder,
#     removed after each day. No maps or DEM: the next cron run rebuilds them
#     from the archive. Stopped or run again, it takes only what is missing.
# extra_timex_step MODE: detect (step 2b), keep (step 3), stage1 or backfill.
extra_timex_step() {
    local mode="$1" xt=/mnt/I2Rgus_Data/extra_timex cut="" d days=()
    if [ ! -d "$xt" ]; then
        [ "$mode" = backfill ] && log "extra timex backfill: no $xt (extra timex not installed): nothing to do"
        return 0
    fi
    if [ -n "$xt_window" ]; then
        cut=$(date -d "today -$((xt_window - 1)) days" +%F)
    fi
    for d in "$xt"/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]; do
        [ -d "$d" ] || continue
        if [ -n "$cut" ] && [[ "${d##*/}" < "$cut" ]]; then
            continue
        fi
        days+=("$d")
    done
    if [ ${#days[@]} -eq 0 ]; then
        case "$mode" in
            detect) log "extra timex: no dated folder of the last $xt_window days in $xt: nothing to detect" ;;
            backfill) log "extra timex backfill: no dated folder in $xt: nothing to do" ;;
        esac
        return 0
    fi
    case "$mode" in
        detect)
            detect_extra_timex "$DEBUG_DIR" "${days[@]}" ;;
        keep)
            keep_extra_timex "$BACKDROP_PATTERN" "${days[@]}" ;;
        stage1)
            keep_extra_timex all "${days[@]}" ;;
        backfill)
            log "extra timex backfill: ${#days[@]} dated folder(s) in $xt"
            for d in "${days[@]}"; do
                log "extra timex backfill: ${d##*/}"
                detect_extra_timex "$BASE/extra_timex_backfill_debug" "$d"
                rm -rf "$BASE/extra_timex_backfill_debug"
                keep_extra_timex "$BACKDROP_PATTERN" "$d"
            done
            log "extra timex backfill: done; the next cron run rebuilds the maps and DEMs with them" ;;
    esac
    return 0
}

# keep_extra_timex PATTERN FOLDER...: the extra timex pictures of the folders
# into ARCHIVE_IMG (cp -pn); PATTERN "all" = every timex, else BACKDROP_PATTERN.
keep_extra_timex() {
    local pat="$1" d
    shift
    for d in "$@"; do
        if [ "$pat" = "all" ]; then
            cp -pn "$d"/*.timex.jpg "$ARCHIVE_IMG"/ 2>/dev/null
        else
            # shellcheck disable=SC2086  # the pattern is a glob, as in step 3
            cp -pn "$d"/$pat "$ARCHIVE_IMG"/ 2>/dev/null
        fi
    done
    return 0
}

# detect_extra_timex DEBUG FOLDER...: the second detector run (EXTRA TIMEX) on
# the folders' timex pictures with no detection in ARCHIVE_CSV yet, its CSVs
# archived with cp -pn. Its scratch source folder is made new and removed after.
# Each new picture whose camera's previous extra frame, at most 35 min earlier
# (the detector's TEMPORAL_MAX_GAP_MINUTES), was detected by an earlier run
# gets that frame in the source folder too, as the blend's previous frame, so
# that the new one is blended as in one long sequence; that frame's CSV is
# already archived and cp -pn keeps it. An empty picture (0 bytes: an extra run
# killed while writing it) is never detected: skipped, with a line in the log.
detect_extra_timex() {
    local dbg="$1" src="$BASE/extra_timex_source" d f name ep cam n=0 seeds=0 empty=0 failed=0 first_fail=""
    local before after rc
    local -A last_ep=() last_det=()
    shift
    rm -rf "$src"
    if ! mkdir -p "$src"; then
        log "WARNING: extra timex: cannot make $src: not detected this run"
        return 0
    fi
    # every timex picture of the folders as "epoch path", in time order (a name
    # with no leading epoch as 0: copied, never a blend's previous frame)
    while read -r ep f; do
        name=${f##*/}
        cam=${name%.timex.jpg}
        cam=${cam##*.}
        if [ -e "$ARCHIVE_CSV/${name%.jpg}.csv" ]; then
            if [ "$ep" != 0 ]; then
                last_ep[$cam]=$ep
                last_det[$cam]=$f
            fi
            continue
        fi
        if [ ! -s "$f" ]; then
            empty=$((empty + 1))
            continue
        fi
        if [ "$ep" != 0 ]; then
            if [ -n "${last_det[$cam]:-}" ] && [ $((ep - last_ep[$cam])) -le 2100 ]; then
                if cp -p "${last_det[$cam]}" "$src"/ 2>> "$LOG"; then
                    seeds=$((seeds + 1))
                else
                    failed=$((failed + 1)); first_fail=${first_fail:-${last_det[$cam]}}
                fi
            fi
            last_ep[$cam]=$ep
            last_det[$cam]=""
        fi
        if cp -p "$f" "$src"/ 2>> "$LOG"; then
            n=$((n + 1))
        else
            failed=$((failed + 1)); first_fail=${first_fail:-$f}
        fi
    done < <(for d in "$@"; do
                 for f in "$d"/*.timex.jpg; do
                     [ -f "$f" ] || continue
                     ep=${f##*/}
                     ep=${ep%%.*}
                     [[ "$ep" =~ ^[1-9][0-9]{8,9}$ ]] || ep=0     # the detector's leading epoch
                     printf '%s %s\n' "$ep" "$f"
                 done
             done | sort -s -n -k1,1)
    [ "$empty" -eq 0 ] || log "extra timex: $empty empty picture(s) (0 bytes: an extra run stopped while writing them) skipped, never detected"
    if [ "$failed" -gt 0 ]; then
        log "WARNING: extra timex: $failed picture(s) could not be copied into $src (e.g. $first_fail; see above): not detected this run"
    fi
    if [ "$n" -eq 0 ]; then
        if [ "$failed" -eq 0 ]; then
            log "extra timex: nothing new to detect (${#} dated folder(s), every picture detected)"
        fi
        rm -rf "$src"
        return 0
    fi
    before=$(find "$ARCHIVE_CSV" -name '*.csv' 2>/dev/null | wc -l)
    # shellcheck disable=SC2086  # DETECTOR_ARGS word-split on purpose, as in step 1
    python3 waterline_detector_v5.py \
        --image-suffix timex.jpg \
        --timing-mode "$TIMING_MODE" \
        --source-dir "$src" \
        --input-dir "$SCRATCH_INPUT" \
        --output-dir "$SCRATCH" \
        --debug-dir "$dbg" $DETECTOR_ARGS >> "$LOG" 2>&1
    rc=$?
    if [ $rc -ne 0 ]; then
        log "WARNING: extra timex: detector exited $rc (archiving whatever it produced)"
    fi
    cp -pn "$SCRATCH"/*.csv "$ARCHIVE_CSV"/ 2>/dev/null
    after=$(find "$ARCHIVE_CSV" -name '*.csv' 2>/dev/null | wc -l)
    if [ "$seeds" -eq 0 ]; then
        log "extra timex detections archived: +$((after - before)) of $n new picture(s) (total $after)"
    else
        log "extra timex detections archived: +$((after - before)) of $n new picture(s) (total $after; $seeds frame(s) detected before given as the blend's previous frame, their CSVs kept)"
    fi
    rm -rf "$src"
    return 0
}

# One run at a time. The detector clears its scratch folders on start,
# so an overlapping run (a slow run meeting the next cron slot, or a
# manual run) would delete the files the first run is still working on.
exec 9>"$LOCK"
if ! flock -n 9; then
    log "SKIPPED: another run holds $LOCK"
    exit 0
fi

log "=== run start ==="

cd "$BASE" || { log "FATAL: cannot cd to $BASE"; exit 1; }

# The timing mode (see TIMING_MODE above), exported so that every script this
# run starts takes its level at the same time.
case "$TIMING_MODE" in
    legacy|mid) export TIMING_MODE ;;
    *) log "FATAL: TIMING_MODE=$TIMING_MODE is not legacy or mid (see its comment in this file)"; exit 1 ;;
esac
if [ "$TIMING_MODE" != "legacy" ]; then
    log "timing mode: $TIMING_MODE (level at mid-exposure, blend off; detections in $ARCHIVE_CSV)"
    [ -f "$BASE/calibration/timex_bias_$TIMING_MODE.json" ] \
        || log "ERROR: calibration/timex_bias_$TIMING_MODE.json not found (recalibrate_timing.py writes it): the detector will refuse to run"
    n_legacy=$(find "$BASE/archive/processed_timex" -name '*.csv' 2>/dev/null | wc -l)
    n_mode=$(find "$ARCHIVE_CSV" -name '*.csv' 2>/dev/null | wc -l)
    if [ "$n_mode" -lt $(( n_legacy * 9 / 10 )) ]; then
        log "WARNING: $ARCHIVE_CSV holds $n_mode detection(s) against $n_legacy in the legacy archive: the"
        log "         backfill (recalibrate_timing.py --steps backfill) has not run or not finished, so the"
        log "         maps and DEMs cover only the frames detected in mode $TIMING_MODE so far."
    fi
fi

# Stage 1 of a new station (WATERLINE_STAGE="archive" in waterline_station.conf;
# never on CACO-05): only the timex pictures are kept, as step 3 keeps them,
# until setup's continue step (./setup.sh --waterline) installs the full file.
if [ "$WATERLINE_STAGE" = "archive" ]; then
    cp -pn /mnt/I2Rgus_Data/ImageProducts/*.timex.jpg "$ARCHIVE_IMG"/ 2>/dev/null
    extra_timex_step stage1          # the extra timex pictures too (EXTRA TIMEX above)
    log "stage 1 (WATERLINE_STAGE=archive): timex kept: $(find "$ARCHIVE_IMG" -name '*.jpg' 2>/dev/null | wc -l); no detection, maps or DEM until setup's continue step"
    log "=== run end ==="
    exit 0
fi

# --extra-timex-backfill (by hand; EXTRA TIMEX above): only the extra timex of
# every day, detected and kept; no other step.
if [ "$xt_backfill" = "1" ]; then
    extra_timex_step backfill
    log "=== run end ==="
    exit 0
fi

# --s3-archive-backfill (by hand; THE DEM ARCHIVE above): only the DEM archive's
# backfill (day folders from archive/dems, then the uploads); no other step.
if [ "$s3_backfill" = "1" ]; then
    s3_archive_backfill
    log "=== run end ==="
    exit 0
fi

# 1. Detect. Bias correction is ON: timex-specific corrections were
#    derived in v6.8 and the detector selects them by image suffix, so
#    a timex run no longer picks up the snap-tuned values. --timing-mode
#    chooses the blend and the timex bias file (TIMING_MODE above).
#    DETECTOR_ARGS: a new station's own options (waterline_station.conf;
#    "" on CACO-05), word-split on purpose.
python3 waterline_detector_v5.py \
    --image-suffix timex.jpg \
    --timing-mode "$TIMING_MODE" \
    --input-dir "$SCRATCH_INPUT" \
    --output-dir "$SCRATCH" \
    --debug-dir "$DEBUG_DIR" $DETECTOR_ARGS >> "$LOG" 2>&1
status=$?
if [ $status -ne 0 ]; then
    log "WARNING: detector exited $status (continuing to archive whatever it produced)"
fi
# 1b. Prune old debug images (see DEBUG_KEEP_DAYS and prune_debug_images):
#     only the detector's frame folders directly inside DEBUG_DIR.
prune_debug_images "$DEBUG_DIR" "$DEBUG_KEEP_DAYS"

# 2. Accumulate. -n never overwrites, so re-running is safe and a
#    filename already archived is left alone.
before=$(find "$ARCHIVE_CSV" -name '*.csv' 2>/dev/null | wc -l)
cp -pn "$SCRATCH"/*.csv "$ARCHIVE_CSV"/ 2>/dev/null
after=$(find "$ARCHIVE_CSV" -name '*.csv' 2>/dev/null | wc -l)
log "detections archived: +$((after - before)) (total $after)"

# 2b. The extra timex (:15/:45; EXTRA TIMEX above): a second detector run on
#     those of the last xt_window days with no detection yet, archived as in 2.
#     Nothing at all without /mnt/I2Rgus_Data/extra_timex.
extra_timex_step detect

# 3. Keep the source images before cleanup.sh moves them to S3.
if [ "$BACKDROP_PATTERN" = "all" ]; then
    cp -pn /mnt/I2Rgus_Data/ImageProducts/*.timex.jpg "$ARCHIVE_IMG"/ 2>/dev/null
else
    cp -pn /mnt/I2Rgus_Data/ImageProducts/$BACKDROP_PATTERN "$ARCHIVE_IMG"/ 2>/dev/null
fi
extra_timex_step keep            # the extra timex pictures of step 2b's days (EXTRA TIMEX above)
img_count=$(find "$ARCHIVE_IMG" -name '*.jpg' 2>/dev/null | wc -l)
log "images in archive: $img_count"
for prod in $ARCHIVE_PRODUCTS; do
    mkdir -p "$BASE/archive/images_$prod"
    for src in /mnt/I2Rgus_Data/ImageProducts /mnt/I2Rgus_Data/ImageProducts/products; do
        cp -pn "$src"/*."$prod".jpg "$BASE/archive/images_$prod"/ 2>/dev/null
    done
    log "$prod images in archive: $(find "$BASE/archive/images_$prod" -name '*.jpg' 2>/dev/null | wc -l)"
done

# RAS_SOURCE="" (a new station's waterline_station.conf): no timestacks kept
[ -n "$RAS_SOURCE" ] && cp -pn "$RAS_SOURCE"/*.c2.ras.tiff "$ARCHIVE_RAS"/ 2>/dev/null
ras_count=$(find "$ARCHIVE_RAS" -name '*.ras.tiff' 2>/dev/null | wc -l)
log "C2 timestacks in archive: $ras_count"

# 4. Flag if today produced nothing -- this is the failure mode that
#    would otherwise go unnoticed, since the maps still render from
#    older archived data and look fine.
# LOCAL date: find -newermt reads the string as local midnight, so a UTC
# date put the reference in the future at the 20:55 run (already the
# next day in UTC) and the warning fired every evening.
today=$(date '+%Y-%m-%d')
recent=$(find "$ARCHIVE_CSV" -name '*.csv' -newermt "$today" 2>/dev/null | wc -l)
if [ "$recent" -eq 0 ]; then
    log "WARNING: no detections archived with today's date ($today). If this repeats,"
    log "         the capture chain or the detector is failing and the maps will"
    log "         quietly go stale rather than erroring."
fi

# 5a. Offshore waves. A failed download is only a warning: the archive
#     still covers everything up to the last successful run.
python3 "$BASE/fetch_buoy_waves.py" --station "$WAVE_BUOY" --output "$WAVES_CSV" >> "$LOG" 2>&1 \
    || log "WARNING: buoy $WAVE_BUOY download failed; using the existing wave archive"
waves_arg=""
[ -f "$WAVES_CSV" ] && waves_arg="--waves $WAVES_CSV"
# USE_MARCONI_WAVES=1: frame tagging, the DEM wave filter and the GNSS-R wave
# allowances use the waves AT MARCONI (archive/waves_marconi.csv: camera +
# direction-converted buoy, written hourly by owg.sh) instead of the raw
# offshore buoy, which overstates sheltered south-west seas. 0 = raw buoy.
USE_MARCONI_WAVES=1
MARCONI_WAVES="$BASE/archive/waves_marconi.csv"
if [ "$USE_MARCONI_WAVES" = 1 ] && [ -f "$MARCONI_WAVES" ]; then
    waves_arg="--waves $MARCONI_WAVES"
    export CACO_LOCAL_WAVES=1
fi

# 5b. Tide gauge for GNSS-R QC. First run backfills 120 days.
gauge_days=7
[ -f "$GAUGE_CSV" ] || gauge_days=120
python3 "$BASE/fetch_tide_gauge.py" --station "$TIDE_GAUGE" --days "$gauge_days" --output "$GAUGE_CSV" >> "$LOG" 2>&1 \
    || log "WARNING: tide gauge $TIDE_GAUGE download failed; using the existing gauge archive"
qc_arg=""
[ -f "$GAUGE_CSV" ] && qc_arg="--gnssr-qc-reference $GAUGE_CSV"
# THE LEVEL-RUN FILTER (CACO-05 only: no waterline_station.conf). Where the
# detector loses the water's edge it runs on flat, and on c2 those level
# stretches showed as horizontal pieces over open water and as level tails at
# the near (right) end of good lines (docs/VALIDATION.md 2.14).
# level_run_filter.json names the cameras and the limits; the contour step
# (extract_elevation_contours.py --level-runs) drops those stretches from the
# lines it reads, so the maps, the ground file and the DEMs leave them out.
# The detections in the archive are not changed. Both contour runs get it (the
# station's and the model-only DEM series). To stop it without editing
# anything: touch level_run_filter.off here; remove that file to use it again.
if [ ! -f "$BASE/waterline_station.conf" ] && [ -f "$BASE/level_run_filter.json" ]; then
    if [ -e "$BASE/level_run_filter.off" ]; then
        level_arg=""
        log "level-run filter: off ($BASE/level_run_filter.off), the lines as the detector drew them"
    else
        level_arg="--level-runs $BASE/level_run_filter.json"
        log "level-run filter: $BASE/level_run_filter.json (long level stretches dropped from the lines; to stop it: touch $BASE/level_run_filter.off)"
    fi
else
    level_arg=""
fi

# 5c. Optical wave gauge: owg.sh runs both wave models on the new c2
#     bright images (it also runs hourly from its own cron entry, and
#     emails the daily report; see owg.sh). After 5b, which has just
#     downloaded the buoy and gauge, so no second download here; its
#     lock keeps this from colliding with the hourly run.
#     OWG_ENABLE=0 (a new station's waterline_station.conf): not run.
if [ "$OWG_ENABLE" = "1" ]; then
    "$BASE/owg.sh" --no-fetch --no-report >> "$LOG" 2>&1 \
        || log "WARNING: optical wave gauge (owg.sh) reported a problem; see logs/owg.log"
fi

# 5. Match detections to measured water level, then draw the maps.
#    Both read from the ARCHIVE, not the working folders, so they see
#    the full accumulated record rather than just this run.
# Days with readings, columns 3/4/5 = YYYY MM DD: the first, and how many.
gnssr_first=""; gnssr_ndays=0
if [ -f "$GNSSR_SPLINE" ]; then
    gnssr_days=$(grep -v -e '^%' -e '^[[:space:]]*$' "$GNSSR_SPLINE" \
        | awk '{printf "%04d-%02d-%02d\n", $3, $4, $5}' | uniq)
    gnssr_first=$(echo "$gnssr_days" | head -1)
    gnssr_ndays=$(echo "$gnssr_days" | grep -c .)
fi
gnssr_known_first=""; gnssr_known_ndays=""
{ read -r gnssr_known_first gnssr_known_ndays < "$GNSSR_START_FILE"; } 2>/dev/null
if [ ! -f "$GNSSR_SPLINE" ]; then
    log "ERROR: GNSS-R file not found: $GNSSR_SPLINE"
    log "       Skipping contour extraction and maps. Check daily_gnss.sh."
elif [ -z "$gnssr_first" ]; then
    log "ERROR: GNSS-R file has no readings: $GNSSR_SPLINE"
    log "       Skipping contour extraction and maps. Check daily_gnss.sh."
elif [ -n "$gnssr_known_first" ] \
     && [[ "$gnssr_first" > "$(date -u -d "$gnssr_known_first +1 day" +%F)" ]]; then
    log "ERROR: GNSS-R now starts $gnssr_first, but the record starts $gnssr_known_first:"
    log "       rebuilding from it would drop every frame in between. Contours, maps, DEM"
    log "       and runup NOT rebuilt; the previous ones are kept. Check daily_gnss.sh on"
    log "       the GNSS side, or delete $GNSSR_START_FILE if this is intended."
elif [[ "${gnssr_known_ndays:-}" =~ ^[0-9]+$ ]] \
     && [ "$gnssr_ndays" -lt $(( gnssr_known_ndays - GNSSR_MAX_LOST_DAYS )) ]; then
    log "ERROR: GNSS-R now has readings on $gnssr_ndays days, but the record has had $gnssr_known_ndays:"
    log "       rebuilding from it would drop the frames of the missing days. Contours,"
    log "       maps, DEM and runup NOT rebuilt; the previous ones are kept. Check"
    log "       daily_gnss.sh on the GNSS side, or delete $GNSSR_START_FILE if intended."
else
    # remember the earliest start, and the most days covered (not just
    # now's, so a slow loss is still measured from the best record)
    keep_first="$gnssr_first"
    [ -n "$gnssr_known_first" ] && [[ "$gnssr_known_first" < "$gnssr_first" ]] && keep_first="$gnssr_known_first"
    keep_ndays="$gnssr_ndays"
    [[ "${gnssr_known_ndays:-}" =~ ^[0-9]+$ ]] && [ "$gnssr_known_ndays" -gt "$gnssr_ndays" ] \
        && keep_ndays="$gnssr_known_ndays"
    echo "$keep_first $keep_ndays" > "$GNSSR_START_FILE"
    # How far behind is GNSS-R? Last data row, columns 3/4/5 = YYYY MM DD.
    last_row=$(grep -v '^%' "$GNSSR_SPLINE" | tail -1)
    gnssr_last=$(echo "$last_row" | awk '{printf "%04d-%02d-%02d", $3, $4, $5}')
    if [ -n "$gnssr_last" ]; then
        lag_days=$(( ( $(date -u +%s) - $(date -u -d "$gnssr_last" +%s) ) / 86400 ))
        log "GNSS-R coverage ends $gnssr_last (${lag_days}d behind today)"
        if [ "$lag_days" -gt "$GNSSR_STALE_DAYS" ]; then
            log "WARNING: GNSS-R is ${lag_days} days behind (expected ~2). Processing may have"
            log "         stopped -- check daily_gnss.sh. Maps will keep rendering from older"
            log "         data and will NOT look broken, so this warning is the only signal."
        fi
    fi

    setup_arg=""
    [ -n "$SETUP_COEF" ] && [ -n "$waves_arg" ] && setup_arg="--setup-coef $SETUP_COEF"
    # the opt-in slope-aware setup (SETUP_MODEL above); an unknown value keeps C's
    if [ -n "$setup_arg" ] && [ "$SETUP_MODEL" = "stockdon" ]; then
        setup_arg="$setup_arg --setup-model stockdon --setup-slope-dem $DEM_SERIES"
        [ -n "$SETUP_STOCKDON_K" ] && setup_arg="$setup_arg --setup-stockdon-k $SETUP_STOCKDON_K"
        log "setup: slope-aware (SETUP_MODEL=stockdon, k ${SETUP_STOCKDON_K:-0.35}), foreshore slope from $DEM_SERIES"
    elif [ -n "$SETUP_MODEL" ] && [ "$SETUP_MODEL" != "c" ] && [ "$SETUP_MODEL" != "stockdon" ]; then
        log "WARNING: SETUP_MODEL=\"$SETUP_MODEL\" is not \"\", \"c\" or \"stockdon\": the setup stays C*sqrt(Hs*L0)"
    fi
    # the opt-in measured setup (SETUP_SOURCE above): only with the setup on, only "measured" or "auto",
    # only when measured_setup.py's file is there, not empty and its own (else the model's, with a WARNING);
    # while it is on, the model-only series is built too (step 6c), with the model's options
    setup_measured_on=0
    model_setup_arg="$setup_arg"
    case "$SETUP_SOURCE" in
        ""|model) ;;
        measured|auto)
            if [ -z "$setup_arg" ]; then
                :
            elif [ -s "$BASE/archive/setup_measured_c2.csv" ] \
              && head -1 "$BASE/archive/setup_measured_c2.csv" | grep -q '^collection_epoch,'; then
                # the model-only chain: the same options, its slope (SETUP_MODEL=stockdon) from its own series
                model_setup_arg="${setup_arg/"--setup-slope-dem $DEM_SERIES"/--setup-slope-dem $DEM_SERIES_MODEL}"
                setup_arg="$setup_arg --setup-source $SETUP_SOURCE --setup-measured $BASE/archive/setup_measured_c2.csv"
                setup_measured_on=1
                log "setup: SETUP_SOURCE=$SETUP_SOURCE, the measured setup of $BASE/archive/setup_measured_c2.csv; the model-only DEM series in $DEM_SERIES_MODEL"
            else
                log "WARNING: SETUP_SOURCE=$SETUP_SOURCE but $BASE/archive/setup_measured_c2.csv is missing, empty or not measured_setup.py's (measured_setup.py writes it): the model's setup"
            fi ;;
        *)
            log "WARNING: SETUP_SOURCE=\"$SETUP_SOURCE\" is not \"\", \"model\", \"measured\" or \"auto\": ignored, the setup stays the model's" ;;
    esac
    # GNSS-R QC report and plot (the contour and runup stages apply the
    # same QC themselves through $qc_arg).
    if [ -f "$GAUGE_CSV" ]; then
        python3 "$BASE/gnssr_qc.py" "$GNSSR_SPLINE" --reference "$GAUGE_CSV" \
            --output "$GNSSR_QC_CSV" --plot "$BASE/gnssr_qc_7day.png" >> "$LOG" 2>&1 \
            || log "WARNING: GNSS-R QC report failed (see above)"
    fi

    python3 "$BASE/extract_elevation_contours.py" "$GNSSR_SPLINE" \
        --processed-dir "$ARCHIVE_CSV" $waves_arg $setup_arg $qc_arg $level_arg \
        --timing-mode "$TIMING_MODE" \
        --output "$CONTOURS" >> "$LOG" 2>&1
    if [ $? -ne 0 ]; then
        log "ERROR: contour extraction failed -- see above. Maps not regenerated."
    else
        # 5d. Consistency filter. MAP_CONTOURS is what the maps and
        #     georectification read: the filtered copy when the filter ran
        #     cleanly, otherwise the unfiltered file. Last run's filtered copy,
        #     report and diagnostic plots are removed first, so a failed (or
        #     disabled) run can never leave them looking current.
        MAP_CONTOURS="$CONTOURS"
        rm -f "$CONTOURS_QC" "$CONTOURS_QC.tmp" "$CONSISTENCY_REPORT" "$CONSISTENCY_REPORT.tmp" \
            "${CONSISTENCY_PLOT}_c1.png" "${CONSISTENCY_PLOT}_c2.png"
        if [ "$CONSISTENCY_ENABLE" = "1" ]; then
            qc_out=$(python3 "$BASE/waterline_consistency.py" "$CONTOURS" \
                --output "$CONTOURS_QC" --report "$CONSISTENCY_REPORT" \
                --plot "$CONSISTENCY_PLOT" --image-dir "$ARCHIVE_IMG" \
                --plot-days "$MAP_WEEK_DAYS" 2>&1)
            qc_rc=$?
            echo "$qc_out" >> "$LOG"
            if [ $qc_rc -eq 0 ] && [ -s "$CONTOURS_QC" ]; then
                MAP_CONTOURS="$CONTOURS_QC"
                log "waterline consistency: $(echo "$qc_out" | grep '^CONSISTENCY ' | tail -1 | cut -c13-)"
                # e.g. rows running AGAINST the water level in a camera's columns
                # (the detector wrong for most lines there): first line of each
                # (the full output, WARNING lines included, is in the log just
                # above; repeated here without the word, so station_status.py
                # counts each filter warning once)
                echo "$qc_out" | grep '^WARNING' | while read -r l; do log "  consistency filter: ${l#WARNING: }"; done
            else
                rm -f "$CONTOURS_QC" "$CONTOURS_QC.tmp" "$CONSISTENCY_REPORT" "$CONSISTENCY_REPORT.tmp" \
                    "${CONSISTENCY_PLOT}_c1.png" "${CONSISTENCY_PLOT}_c2.png"
                log "WARNING: waterline consistency filter failed (exit $qc_rc) -- maps, ground points"
                log "         and DEM use the UNFILTERED $(basename "$CONTOURS"). See above."
            fi
        else
            log "waterline consistency filter disabled (CONSISTENCY_ENABLE=$CONSISTENCY_ENABLE)"
        fi

        for cam in $CAMS; do
            # Both maps draw the lines only (--no-bands): a week now holds 150+
            # lines (on CACO-05), which show their own spread; the shaded bands
            # only hid the photo behind them.
            # Rolling week -- the diagnostic view.
            python3 "$BASE/daily_elevation_map.py" "$MAP_CONTOURS" "$ARCHIVE_IMG" "$cam" \
                "$BASE/elevation_map_${cam}_${MAP_WEEK_DAYS}day.png" \
                --days "$MAP_WEEK_DAYS" --no-bands >> "$LOG" 2>&1
            if [ $? -eq 0 ]; then
                log "map written: elevation_map_${cam}_${MAP_WEEK_DAYS}day.png"
            else
                log "WARNING: ${MAP_WEEK_DAYS}-day map failed for $cam (see above)"
            fi

            # Rolling month -- the change view.
            python3 "$BASE/daily_elevation_map.py" "$MAP_CONTOURS" "$ARCHIVE_IMG" "$cam" \
                "$BASE/elevation_map_${cam}_${MAP_MONTH_DAYS}day.png" \
                --days "$MAP_MONTH_DAYS" \
                --max-lines "$MAP_MONTH_MAX_LINES" --no-bands >> "$LOG" 2>&1
            if [ $? -eq 0 ]; then
                log "map written: elevation_map_${cam}_${MAP_MONTH_DAYS}day.png"
            else
                log "WARNING: ${MAP_MONTH_DAYS}-day map failed for $cam (see above)"
            fi
        done

        # 6. Georectify to UTM and rebuild the DEM.
        #
        #    Runs only if the calibration is present. A missing
        #    calibration is reported rather than skipped silently,
        #    because the maps above would still be produced and the
        #    absence of a DEM would otherwise look like success.
        if [ "$DEM_ENABLE" != "1" ]; then
            log "DEM stage disabled (DEM_ENABLE=$DEM_ENABLE)"
            dem_aerial_drop "DEM stage disabled"
        elif [ ! -f "$CAL/$CAL_IO_C1" ] \
          || { [ -n "$CAL_IO_C2" ] && [ ! -f "$CAL/$CAL_IO_C2" ]; }; then
            log "ERROR: calibration not found in $CAL -- skipping georectification and DEM."
            dem_aerial_drop "no calibration"
        else
            python3 "$BASE/georectify.py" "$MAP_CONTOURS" "$GROUND" \
                --io-c1 "$CAL/$CAL_IO_C1" \
                --eo-c1 "$CAL/$CAL_EO_C1" \
                ${CAL_IO_C2:+--io-c2 "$CAL/$CAL_IO_C2"} \
                ${CAL_EO_C2:+--eo-c2 "$CAL/$CAL_EO_C2"} >> "$LOG" 2>&1
            if [ $? -ne 0 ]; then
                log "ERROR: georectification failed -- DEM not rebuilt."
                dem_aerial_drop "georectification failed"
            else
                georef_n=$(( $(wc -l < "$GROUND") - 1 ))
                log "georectified: $georef_n point(s) -> $(basename "$GROUND")"

                hs_arg=""
                [ -n "$waves_arg" ] && [ -n "$DEM_MAX_HS" ] && hs_arg="--max-hs $DEM_MAX_HS"
                # --trend-note: a camera's offsets running one way with time is printed as a
                # NOTE, not a WARNING. On the whole-archive DEM (beach change pooled by design)
                # and the 7-day DEM (a bias that follows the spring-neap tides gives the same
                # pattern) it is expected, and as a WARNING it would hold the station status at
                # WARN on every run, hiding a real WARN. info.json keeps the full record.
                [ -n "$DEM_MAX_DAY_OFFSET" ] && hs_arg="$hs_arg --max-day-offset $DEM_MAX_DAY_OFFSET --trend-note"
                # dem_from_contours.py exit: 0 built, 4 no points in the window or
                # every camera-day rejected by the day test (a short page says
                # so), 3 grids written but NO page, 1 other failure. The old page
                # is removed first, so the email never attaches a stale one.
                python3 "$BASE/dem_from_contours.py" "$GROUND" "$DEM_STEM" $hs_arg \
                    --cell "$DEM_CELL" \
                    --min-points "$DEM_MIN_POINTS" \
                    --max-spread "$DEM_MAX_SPREAD" >> "$LOG" 2>&1
                dem_rc=$?
                if [ $dem_rc -eq 0 ]; then
                    log "DEM written: $(basename "$DEM_STEM")_dem.asc (+ spread, count, png)"
                elif [ $dem_rc -eq 3 ]; then
                    log "WARNING: DEM grids written but its page was NOT drawn -- no $(basename "$DEM_STEM")_dem.png this run (see above)"
                elif [ $dem_rc -eq 4 ]; then
                    log "WARNING: DEM not built: no waterline points left (none in the window, or the day test rejected every camera-day; its page says so; see above)"
                else
                    log "WARNING: DEM build failed (see above)"
                fi

                # 6b. Rolling-window DEM and week-to-week change.
                if [ -n "$DEM_WINDOW_DAYS" ]; then
                    python3 "$BASE/dem_from_contours.py" "$GROUND" "${DEM_STEM}_${DEM_WINDOW_DAYS}day" $hs_arg \
                        --last-days "$DEM_WINDOW_DAYS" --series-dir "$DEM_SERIES" \
                        ${DEM_DAY_BLOCK_LOD:+--day-block-se} \
                        --cell "$DEM_CELL" \
                        --min-points "$DEM_MIN_POINTS" \
                        --max-spread "$DEM_MAX_SPREAD" >> "$LOG" 2>&1
                    win_rc=$?
                    if [ $win_rc -eq 0 ] || [ $win_rc -eq 3 ]; then
                        # The plain north-up map of the same DEM (dem_map.py): the picture
                        # for the daily email, easier to read than the page.
                        if python3 "$BASE/dem_map.py" "${DEM_STEM}_${DEM_WINDOW_DAYS}day" >> "$LOG" 2>&1; then
                            log "window DEM map written: $(basename "$DEM_STEM")_${DEM_WINDOW_DAYS}day_map.png"
                        else
                            log "WARNING: window DEM map NOT drawn (dem_map.py, see above); the grids and page are fine"
                        fi
                        # ... and the same DEM as a GeoTIFF, for the GPS daily email
                        dem_geotiff "${DEM_STEM}_${DEM_WINDOW_DAYS}day_dem.asc"
                        # ... over the aerial photo (the email's), and for Google Earth (.kmz)
                        dem_aerial "${DEM_STEM}_${DEM_WINDOW_DAYS}day"
                        if [ $win_rc -eq 0 ]; then
                            log "window DEM written: $(basename "$DEM_STEM")_${DEM_WINDOW_DAYS}day_dem.asc (+ dated copy in $DEM_SERIES)"
                        else
                            log "WARNING: window DEM grids written but its page was NOT drawn -- no $(basename "$DEM_STEM")_${DEM_WINDOW_DAYS}day_dem.png this run (see above)"
                        fi
                        # Week-to-week change. The reference week is rebuilt from the
                        # CURRENT ground file with this DEM's settings (like for like:
                        # the archived copies were built by the processing of their
                        # day); a degenerate one (too few cells, < 0.5 m of relief) is
                        # skipped for the nearest adequate one, and a change statement
                        # always says how many cells it rests on.
                        # The new DEM is the series copy THIS run wrote (named by
                        # the window's end date, from its _info.json), not whatever
                        # is newest in the folder: an earlier run's copy can be newer
                        # when the ground file's last date moves back.
                        win_end=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("window_end") or "")' \
                            "${DEM_STEM}_${DEM_WINDOW_DAYS}day_info.json" 2>/dev/null)
                        new_dem=""
                        if [ -n "$win_end" ] && [ -f "$DEM_SERIES/dem_${win_end}_${DEM_WINDOW_DAYS}d_dem.asc" ]; then
                            new_dem="$DEM_SERIES/dem_${win_end}_${DEM_WINDOW_DAYS}d"
                        fi
                        python3 "$BASE/dem_change.py" --series "$DEM_SERIES" --days "$DEM_WINDOW_DAYS" \
                            ${new_dem:+--b "$new_dem"} ${DEM_DAY_BLOCK_LOD:+--day-block-lod} \
                            --rebuild "$GROUND" -- $hs_arg \
                            --cell "$DEM_CELL" \
                            --min-points "$DEM_MIN_POINTS" \
                            --max-spread "$DEM_MAX_SPREAD" >> "$LOG" 2>&1 \
                            || log "WARNING: beach-change map failed (see above)"
                    elif [ $win_rc -eq 4 ]; then
                        log "WARNING: window DEM not built: no waterline points left in the last ${DEM_WINDOW_DAYS} days (none, or the day test rejected every camera-day; its page says so; see above)"
                        dem_aerial_drop "no waterline points"
                    else
                        log "WARNING: window DEM build failed (see above)"
                        dem_aerial_drop "its build failed"
                    fi
                fi

                # 6c. The model-only DEM series, only while the measured setup is on
                #     (SETUP_SOURCE): build_model_series above.
                if [ "$setup_measured_on" = "1" ] && [ -n "$DEM_WINDOW_DAYS" ]; then
                    build_model_series
                fi
            fi
        fi

        # 7. Runup from the archived C2 timestacks. Needs only GNSS-R
        #    and the calibration. Positions only: elevations would need
        #    an independently surveyed beach profile (the DEM is built
        #    from the waterlines, so reading setup off it is circular).
        if [ "$RUNUP_ENABLE" != "1" ]; then
            log "runup stage disabled (RUNUP_ENABLE=$RUNUP_ENABLE)"
        else
            for line in $RUNUP_LINES; do
                python3 "$BASE/runup_from_timestack.py" "$ARCHIVE_RAS" \
                    --camera c2 --line "$line" \
                    --gnssr "$GNSSR_SPLINE" --require-water-level $qc_arg \
                    --output "$BASE/runup_c2_line${line}.csv" >> "$LOG" 2>&1
                if [ $? -eq 0 ]; then
                    log "runup updated: runup_c2_line${line}.csv"
                else
                    log "WARNING: runup failed for C2 line $line (see above)"
                fi
            done
        fi
    fi
fi

# 7b. Camera pointing log (see POINTING_LOG_ENABLE): log only, after the
#     products so a slow match never holds them up; its failure is a WARNING
#     (the products are unaffected).
if [ "$POINTING_LOG_ENABLE" = "1" ]; then
    python3 "$BASE/pointing_daily.py" --image-dir "$ARCHIVE_IMG" --log-dir "$BASE/archive" \
        --eo-c1 "$CAL/$CAL_EO_C1" \
        ${CAL_EO_C2:+--eo-c2 "$CAL/$CAL_EO_C2"} >> "$LOG" 2>&1 \
        || log "WARNING: camera pointing log failed (see above); the products are unaffected"
fi

# 7c. Weekly DEM and waterline frames, and their videos (weekly_frames.py,
#     docs/WEEKLY_FRAMES.md): once per UTC date (a later run that day prints
#     one line and returns), only while the DEM stage is on. This run holds the
#     cron's lock, so --have-lock: the script reads the ground file directly and
#     never waits for the lock. Its settings are weekly_frames_settings.conf's.
if [ "$DEM_ENABLE" = "1" ]; then
    python3 "$BASE/weekly_frames.py" daily --base "$BASE" --have-lock >> "$LOG" 2>&1 \
        || log "WARNING: weekly frames failed (see above)"
fi

# 7d. The day's DEM archive (THE DEM ARCHIVE above; s3_archive): every run, after every product step
#     (the DEM, runup, pointing log and weekly frames: a 19:25 run whose weekly frames hold the lock past
#     20:55 still archives the day; the 20:55 run is SKIPPED then) and before the status, which reads its
#     WARNINGs. Given the 7-day DEM's exit this run (win_rc, set in 6b only; empty when 6b did not run:
#     GNSS-R refused or missing, contours or georectification failed, no calibration, DEM_ENABLE=0). It
#     archives only from ARCHIVE_AFTER_LOCAL on and only a DEM rebuilt this run; that run also uploads the
#     days still waiting for S3, whatever its own DEM did.
s3_archive "${win_rc-}"

# 8. Station health summary (station_status.py): also written to
#    station_status.txt; exit status 1 = warnings, 2 = alerts. The buoy and
#    gauge files are this script's (on CACO-05 the same as its defaults).
python3 "$BASE/station_status.py" --base "$BASE" --gnssr "$GNSSR_SPLINE" \
    --buoy-csv "$WAVES_CSV" --gauge-csv "$GAUGE_CSV" > "$BASE/station_status.txt" 2>&1
status_rc=$?
log "station status: $(head -1 "$BASE/station_status.txt")"
[ "$status_rc" -ge 1 ] && grep -E "^ +(WARN|ALERT)" "$BASE/station_status.txt" | while read -r l; do log "  $l"; done

log "=== run end ==="
