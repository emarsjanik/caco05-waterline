#!/bin/bash
# diagnostics/c2_nearfield/run.sh -- why do the c2 waterlines stop before
# the near end of the beach (the lower right of the c2 picture)?
#
# READ-ONLY for the station: it never changes anything in
# /mnt/I2Rgus_Data/waterline, the crontab or the cameras. Everything it
# writes goes to /tmp/c2diag (and the bundle /tmp/c2diag_results.tgz).
# It reruns the station's own detector on a few copies (symlinks) of this
# week's c2 timex, in /tmp only, at low priority (nice 19).
#
# On the NUC:
#     cd /mnt/I2Rgus_Data/waterline && nohup bash diagnostics/c2_nearfield/run.sh > /tmp/c2diag_run.log 2>&1 &
#     tail -f /tmp/c2diag_run.log            (Ctrl-C stops only the tail)
# It takes about 30-60 minutes. The summary is /tmp/c2diag/SUMMARY.txt.
#
# WEEK: the UTC week to look at, as two epochs (default 23-29 Nov 2026,
# the week of the picture): WEEK_LO=1795392000 WEEK_HI=1795996800.
# BG_EPOCH: the background timex the map used (29 Nov 12:00 UTC).
#
# What each step answers (col 0 = upper-left = FAR end of the beach on c2;
# col 2447 = lower-right = NEAR end):
#   1. the station runs the code this was written for; this week's c2 files
#   2. which stage ends each line: detector Has_Signal, extract or consistency
#   3. whether the line ends where it touches the detector's c2 search envelope
#   4. the detector's own verdict per frame from the cron log (PARTIAL/DISCARDED)
#   5. what extract/consistency/map logged in the last cron run
#   6. the consistency filter's drops for this week's c2 lines
#   7. a few of this week's frames, linked (read-only) into /tmp/c2diag/src
#   8. the per-column signal test as the detector computes it, for the c2
#      settings as they are, with the envelope opened, and with near/far flipped
#   9. the detector rerun on those frames in four variants (in /tmp only)
#  10. the four reruns compared, with an overlay per frame
#  11. one bundle of the results: /tmp/c2diag_results.tgz
set -u
B=/mnt/I2Rgus_Data/waterline
D=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
O=/tmp/c2diag
export WEEK_LO=${WEEK_LO:-1795392000} WEEK_HI=${WEEK_HI:-1795996800} BG_EPOCH=${BG_EPOCH:-1795953600}
export PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg
PY="nice -n 19 /usr/bin/python3 -B"
mkdir -p "$O"
step() { printf '\n========== %s ==========\n' "$*"; }
{
step "1. code and files (expected md5: detector 4a00330c..., extract e4cf6ad7..., consistency d768626e...)"
cd "$B" || exit 1
/usr/bin/python3 --version
md5sum waterline_detector_v5.py extract_elevation_contours.py waterline_consistency.py
git -C "$B" log --oneline -1 2>/dev/null
ls -l contour_points_timex.csv contour_points_timex_qc.csv waterline_consistency_report.csv elevation_map_c2_7day.png calibration/timex_bias_legacy.json
find archive/processed_timex -maxdepth 1 -name '*.c2.timex.csv' -printf '%f\n' | sort | awk -F. -v lo="$WEEK_LO" -v hi="$WEEK_HI" '$1>=lo && $1<hi && /\.c2\.timex\.csv$/' > "$O/week_c2_csvs.txt"
echo "c2 detector CSVs this week: $(grep -c '' "$O/week_c2_csvs.txt")"
echo "of them partial lines: $(cd archive/processed_timex && xargs -r grep -l Partial_Line < "$O/week_c2_csvs.txt" 2>/dev/null | grep -c '')"

step "2. which stage ends each line"
$PY "$D/stages.py" | tee "$O/stages.txt"

step "3. line ends against the c2 search envelope"
$PY "$D/envelope.py" | tee "$O/envelope.txt"

step "4. the detector's verdicts in the cron log (a photo can appear more than once: the cron re-detects)"
awk -v lo="$WEEK_LO" -v hi="$WEEK_HI" '/^Processing: /{keep=0; split($2,a,"."); if (a[1]>=lo && a[1]<hi && $2 ~ /\.c2\.timex\.jpg$/) {keep=1; print ""; print $2}} keep && /Image contrast|Signal columns|PARTIAL LINE|DISCARDED|Mean confidence|Finished/' logs/timex_cron.log > "$O/detector_log_c2_week.txt"
tail -n 150 "$O/detector_log_c2_week.txt"
echo
echo "partial: $(grep -c 'PARTIAL LINE' "$O/detector_log_c2_week.txt")  discarded: $(grep -c DISCARDED "$O/detector_log_c2_week.txt")  finished: $(grep -c Finished "$O/detector_log_c2_week.txt")"

step "5. the last cron run: extract, consistency and map messages"
tac logs/timex_cron.log | awk '/=== run start ===/{print; exit} {print}' | tac > "$O/last_run.log"
grep -nE 'Dropped \(no signal\)|Trimmed \(implausibly straight\)|Skipped \(mostly straight\)|Staircase lines|Truncated \(sparse region\)|Skipped \(all columns|Skipped \(coverage|^   c2 |^CONSISTENCY|consistency filter:|REVERSED|Waterlines drawn|Lines per bin|Elevation bins|map written: elevation_map_c2' "$O/last_run.log" | tail -n 80

step "6. the consistency filter's actions on this week's c2 lines"
$PY -c "
import os, pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_rows', 500)
lo, hi = int(os.environ['WEEK_LO']), int(os.environ['WEEK_HI'])
r = pd.read_csv('waterline_consistency_report.csv')
e = r.source_file.astype(str).str.extract(r'^(\d{10})')[0].astype(float)
r = r[(r.camera.astype(str).str.lower() == 'c2') & e.between(lo, hi - 1)]
print(r[['source_file', 'elevation_navd88', 'action', 'points_in_frame', 'points_dropped', 'bins_judged', 'bins_failed', 'bins_reversed', 'pixel_column_from', 'pixel_column_to', 'reason']].to_string(index=False))
" | tee "$O/consistency_c2_week.txt"

step "7. frames for the reruns"
$PY "$D/pick.py" && ls -l "$O/src"

step "8. the per-column signal test, three c2 settings"
(cd "$O" && $PY "$D/probe.py") 2>&1 | tee "$O/probe.txt"

step "9. the detector rerun in /tmp, four variants"
printf '%s\n' '{"c2": {"profile_scale": [0.4, 1.0], "step": [4, 18]}}' > "$O/flip.json"
for v in base whole pad flip; do
    case $v in
        base) X=() ;;
        whole) X=(--min-signal-fraction 0 --min-confidence 0) ;;
        pad) X=(--min-signal-fraction 0 --min-confidence 0 --envelope-pad 0.15) ;;
        flip) X=(--min-signal-fraction 0 --min-confidence 0 --profile-json "$O/flip.json") ;;
    esac
    mkdir -p "$O/run_$v"
    (cd "$O" && $PY "$B/waterline_detector_v5.py" --image-suffix timex.jpg --timing-mode legacy \
        --source-dir "$O/src" --input-dir "$O/run_$v/in" --output-dir "$O/run_$v/out" --debug-dir "$O/run_$v/debug" \
        "${X[@]}" > "$O/run_$v/log.txt" 2>&1)
    rc=$?
    echo "== $v: exit $rc, $(find "$O/run_$v/out" -maxdepth 1 -name '*.csv' 2>/dev/null | grep -c '') CSV(s)"
    grep -E '^Processing|Signal columns|PARTIAL LINE|DISCARDED' "$O/run_$v/log.txt"
done

step "10. the four reruns compared, overlays"
(cd "$O" && $PY "$D/runs.py") | tee "$O/runs.txt"

step "11. the bundle"
cd /tmp && tar czf /tmp/c2diag_results.tgz c2diag/*.txt c2diag/overlays c2diag/probe c2diag/run_*/log.txt c2diag/run_*/out 2>/dev/null
ls -l /tmp/c2diag_results.tgz
echo "Done. Send the summary: cat /tmp/c2diag/SUMMARY.txt"
} 2>&1 | tee "$O/SUMMARY.txt"
