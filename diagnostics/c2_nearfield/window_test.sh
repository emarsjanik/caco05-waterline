#!/bin/bash
# diagnostics/c2_nearfield/window_test.sh -- TEST a lower c2 search window
# near the camera, before anything changes in production.
#
# run.sh (2 Dec 2026) showed that near the camera (the right, lower end of
# the c2 picture) the late-November water's edge lies below the c2 search
# band and below the crop bottom (row 1024), so the detector cannot see it
# and the line is cut there. This reruns the station's own detector (not
# changed: the windows are given with its --profile-json option) on this
# week's daylight c2 timex, and on the 11 Sep 2026 frames with hand-traced
# lines, in four variants:
#   base         the cron's c2 settings (as production)
#   low          crop to 0.62 of the height, band floor lowered up to 240 px near the camera
#   lower        crop to 0.70, floor lowered up to 380 px
#   lower_whole  lower, without the frame gates (shows where the signal is)
#
# READ-ONLY for the station: nothing in /mnt/I2Rgus_Data/waterline, the
# crontab or the cameras changes. Everything goes to /tmp/c2win (the photos
# are linked, read-only), and /tmp/c2win_results.tgz. Low priority (nice 19).
# The detector always writes debug images (about 8 MB a frame): each
# variant's are deleted as soon as it is done.
#
# On the NUC:
#     cd /mnt/I2Rgus_Data/waterline && nohup bash diagnostics/c2_nearfield/window_test.sh > /tmp/c2win_run.log 2>&1 &
#     tail -n 5 /tmp/c2win_run.log
# About 30-60 minutes. The summary is /tmp/c2win/SUMMARY.txt.
#
# WEEK_LO/WEEK_HI: the UTC week (default 23-29 Nov 2026); UTC_HOURS: the
# hours of the photos used (default 12-22, daylight on Central time).
set -u
B=/mnt/I2Rgus_Data/waterline
D=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
O=/tmp/c2win
export WEEK_LO=${WEEK_LO:-1795392000} WEEK_HI=${WEEK_HI:-1795996800}
UTC_HOURS=${UTC_HOURS:-12-22}
export PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg
PYBIN=${PYBIN:-/usr/bin/python3}
PY="nice -n 19 $PYBIN -B"
step() { printf '\n========== %s ==========\n' "$*"; }
mkdir -p "$O"
{
step "1. code and room"
cd "$B" || exit 1
md5sum waterline_detector_v5.py
git -C "$B" log --oneline -1 2>/dev/null
free_kb=$(df -Pk /tmp | awk 'NR == 2 { print $4 }')
echo "free in /tmp: $((free_kb / 1024)) MB"
if [ "$free_kb" -lt 3000000 ]; then
    echo "STOP: less than 3 GB free in /tmp (the detector's debug images need about 1 GB at a time). Nothing was run."
    exit 1
fi

step "2. the photos: this week's c2 timex at UTC hours $UTC_HOURS, and the 11 Sep hand-traced frames"
rm -rf "${O:?}/src"
mkdir -p "$O/src"
lo_h=${UTC_HOURS%-*} hi_h=${UTC_HOURS#*-}
n=0
for f in archive/images_timex/*.c2.timex.jpg; do
    s=${f##*/}
    e=${s%%.*}
    [[ $e =~ ^[0-9]+$ ]] || continue
    if [ "$e" -ge "$WEEK_LO" ] && [ "$e" -lt "$WEEK_HI" ]; then
        h=$((10#$(date -u -d "@$e" +%H)))
        if [ "$h" -ge "$lo_h" ] && [ "$h" -le "$hi_h" ]; then
            ln -s "$B/$f" "$O/src/$s" && n=$((n + 1))
        fi
    fi
done
echo "this week: $n photo(s)"
g=0
for t in ground_truth/*.c2.timex.csv; do
    s=${t##*/}
    s=${s%.csv}.jpg
    if [ -f "archive/images_timex/$s" ] && [ ! -e "$O/src/$s" ]; then
        ln -s "$B/archive/images_timex/$s" "$O/src/$s" && g=$((g + 1))
    fi
done
echo "11 Sep hand-traced: $g photo(s) found"
first=$(find "$O/src" -maxdepth 1 -name '*.jpg' | sort | head -n 1)
[ -n "$first" ] || { echo "STOP: no photos found."; exit 1; }

step "3. the test windows"
$PY "$D/make_profiles.py" "$O" "$first" || exit 1

step "4. the detector, four variants (in $O only)"
for v in base low lower lower_whole; do
    case $v in
        base) X=() ;;
        low) X=(--profile-json "$O/low.json") ;;
        lower) X=(--profile-json "$O/lower.json") ;;
        lower_whole) X=(--profile-json "$O/lower.json" --min-signal-fraction 0 --min-confidence 0) ;;
    esac
    rm -rf "${O:?}/run_$v"
    mkdir -p "$O/run_$v"
    start=$(date +%s)
    (cd "$O" && $PY "$B/waterline_detector_v5.py" --image-suffix timex.jpg --timing-mode legacy \
        --source-dir "$O/src" --input-dir "$O/run_$v/in" --output-dir "$O/run_$v/out" --debug-dir "$O/run_$v/debug" \
        "${X[@]}" > "$O/run_$v/log.txt" 2>&1)
    rc=$?
    rm -rf "${O:?}/run_$v/debug" "${O:?}/run_$v/in"
    echo "== $v: exit $rc, $(find "$O/run_$v/out" -maxdepth 1 -name '*.csv' 2>/dev/null | grep -c '') CSV(s), $(( $(date +%s) - start )) s"
    grep -E 'PROFILE OVERRIDE|Traceback|Error' "$O/run_$v/log.txt" | head -n 5
done

step "5. the comparison"
$PY "$D/window_compare.py" "$O"

step "6. the bundle"
cd /tmp && tar czf /tmp/c2win_results.tgz c2win/*.json c2win/overlays c2win/run_*/log.txt c2win/run_*/out 2>/dev/null
ls -l /tmp/c2win_results.tgz
echo "Done. Send the summary: cat /tmp/c2win/SUMMARY.txt"
} 2>&1 | tee "$O/SUMMARY.txt"
