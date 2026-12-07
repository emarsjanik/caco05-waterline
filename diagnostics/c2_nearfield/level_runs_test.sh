#!/bin/bash
# diagnostics/c2_nearfield/level_runs_test.sh -- TEST the level-run filter
# (extract_elevation_contours.py --level-runs) on CACO-05's own c2 lines,
# before it is switched on in production.
#
# Where the detector loses the water's edge it runs on flat: on c2 that shows
# as horizontal pieces over open water and as level tails at the near (right)
# end of good lines. The filter drops long, nearly level stretches from the
# lines after the detector (which is not changed). This runs the station's
# own contour step on the c2 lines of a date range twice, as it is and with
# the filter (diagnostics/c2_nearfield/level_run_filter.json, the candidate
# settings), then the consistency filter and the c2 map of the range for
# both, and lists and draws what the filter drops. It also checks the 54
# hand-traced c2 lines (ground_truth/): they must lose nothing.
#
# READ-ONLY for the station: nothing in /mnt/I2Rgus_Data/waterline, the
# crontab or the cameras changes. Everything goes to /tmp/c2level (the line
# files are linked, read-only) and /tmp/c2level_results.tgz. Low priority (nice 19).
#
# On the NUC:
#     cd /mnt/I2Rgus_Data/waterline && nohup bash diagnostics/c2_nearfield/level_runs_test.sh > /tmp/c2level_run.log 2>&1 &
#     tail -n 5 /tmp/c2level_run.log
# A few minutes. The summary is /tmp/c2level/SUMMARY.txt.
#
# FROM/TO: the UTC days (YYYY-MM-DD, both included; default the 14 days
# before today). SETTINGS: another settings file to try, e.g. the level-end
# rule (docs/VALIDATION.md 2.14):
#     SETTINGS=$PWD/diagnostics/c2_nearfield/level_run_filter_ends.json nohup bash diagnostics/c2_nearfield/level_runs_test.sh > /tmp/c2level_run.log 2>&1 &
set -u
B=${B:-/mnt/I2Rgus_Data/waterline}
D=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
O=/tmp/c2level
SETTINGS=${SETTINGS:-$D/level_run_filter.json}
TO=${TO:-$(date -u -d yesterday +%F)}
FROM=${FROM:-$(date -u -d "$TO - 13 days" +%F)}
GNSSR=${GNSSR:-/home/argus_user/GNSS/v4.1/products/refl_code/Files/usgs/usgs_spline_out.txt}
GAUGE=$B/archive/gauge_8447435.csv
export PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg MPLCONFIGDIR=$O/mpl
PYBIN=${PYBIN:-/usr/bin/python3}
PY="nice -n 19 $PYBIN -B"
step() { printf '\n========== %s ==========\n' "$*"; }

date_re='^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
if ! [[ $FROM =~ $date_re && $TO =~ $date_re ]] || ! lo=$(date -u -d "$FROM" +%s 2>/dev/null) \
        || ! hi=$(date -u -d "$TO + 1 day" +%s 2>/dev/null); then
    echo "STOP: FROM=$FROM / TO=$TO are not dates (YYYY-MM-DD)."
    exit 1
fi
if [ "$lo" -ge "$hi" ]; then echo "STOP: FROM ($FROM) is after TO ($TO)."; exit 1; fi
# the blind date (survey_products.py BLIND_DATES) is never part of a test: a
# range holding any of 22-24 Oct 2024 is refused
blind=$(date -u -d 2024-10-23 +%s)
if [ "$lo" -lt $((blind + 2 * 86400)) ] && [ "$hi" -gt $((blind - 86400)) ]; then
    echo "STOP: the range $FROM to $TO is at or next to 2024-10-23 (a blind date). Nothing was run."; exit 1
fi
# last run's results go first, so a run that stops leaves nothing that looks current
rm -rf "${O:?}" /tmp/c2level_results.tgz
mkdir -p "$O"
set -o pipefail
{
step "1. code and room"
cd "$B" || exit 1
git -C "$B" log --oneline -1 2>/dev/null
echo "range (UTC days): $FROM to $TO; settings: $SETTINGS"
cat "$SETTINGS"
free_kb=$(df -Pk /tmp | awk 'NR == 2 { print $4 }')
echo "free in /tmp: $((free_kb / 1024)) MB"
if [ "$free_kb" -lt 500000 ]; then
    echo "STOP: less than 500 MB free in /tmp. Nothing was run."
    exit 1
fi
[ -f "$GNSSR" ] || { echo "STOP: no GNSS-R file $GNSSR (set GNSSR=...). Nothing was run."; exit 1; }

step "2. the c2 lines of $FROM to $TO (archive/processed_timex, linked)"
mkdir -p "$O/csv" "$O/base" "$O/level"
n=0
for f in archive/processed_timex/*.c2.timex.csv; do
    s=${f##*/}
    e=${s%%.*}
    [[ $e =~ ^[0-9]+$ ]] || continue
    if [ "$e" -ge "$lo" ] && [ "$e" -lt "$hi" ]; then
        ln -s "$B/$f" "$O/csv/$s" && n=$((n + 1))
    fi
done
echo "c2 lines: $n"
[ "$n" -gt 0 ] || { echo "STOP: no c2 lines in the range."; exit 1; }
qc=""
[ -f "$GAUGE" ] && qc="--gnssr-qc-reference $GAUGE"

for v in base level; do
    step "3. $v: the contour step, the consistency filter and the c2 map"
    extra=""
    [ "$v" = level ] && extra="--level-runs $SETTINGS"
    # shellcheck disable=SC2086
    $PY "$B/extract_elevation_contours.py" "$GNSSR" --processed-dir "$O/csv" $qc $extra \
        --timing-mode legacy --output "$O/$v/contours.csv" > "$O/$v/extract.log" 2>&1
    echo "extract: exit $?"
    grep -E "^(Frames used|Wrote|Trimmed|Kept|Skipped|Staircase|Dropped \(no signal\)|Tide-direction|   c2 +20[0-9-]+ |   dropped [0-9]+ point)" "$O/$v/extract.log"
    $PY "$B/waterline_consistency.py" "$O/$v/contours.csv" --output "$O/$v/contours_qc.csv" \
        --report "$O/$v/consistency_report.csv" > "$O/$v/consistency.log" 2>&1
    echo "consistency: exit $?; $(grep '^CONSISTENCY ' "$O/$v/consistency.log" | tail -1)"
    $PY "$B/daily_elevation_map.py" "$O/$v/contours_qc.csv" "$B/archive/images_timex" c2 \
        "$O/$v/map_c2_${FROM}_${TO}.png" --start-date "$FROM" --end-date "$TO" --no-bands > "$O/$v/map.log" 2>&1
    echo "map: exit $?; $(grep -E "^(Waterlines drawn|Saved)" "$O/$v/map.log" | tr '\n' ' ')"
done
for v in base level; do
    if [ -s "$O/$v/contours_qc.csv" ]; then
        echo "$v: $(awk -F, 'NR > 1 && $2 == "c2" { n++; f[$1] = 1 } END { printf "%d c2 point(s), %d c2 line(s) after consistency", n, length(f) }' "$O/$v/contours_qc.csv")"
    fi
done

step "4. per line: what the filter drops, pictures, and the hand-traced check"
$PY "$D/level_runs.py" "$O" "$SETTINGS" "$B"
} 2>&1 | tee "$O/SUMMARY.txt"
if [ "${PIPESTATUS[0]}" -ne 0 ]; then
    echo
    echo "stopped (see above): nothing packed"
    exit 1
fi

tar -czf /tmp/c2level_results.tgz -C /tmp c2level/SUMMARY.txt c2level/frames.csv c2level/short_pieces.csv c2level/overlays \
    c2level/base/map_c2_"$FROM"_"$TO".png c2level/level/map_c2_"$FROM"_"$TO".png \
    c2level/base/extract.log c2level/level/extract.log 2>/dev/null
echo
echo "done: /tmp/c2level/SUMMARY.txt; everything in /tmp/c2level_results.tgz ($(du -h /tmp/c2level_results.tgz 2>/dev/null | cut -f1))"
