# Validation: waterline filter, DEM page, week-to-week change, GNSS-R guard and survey-date products

This file backs every claim made by the pull request from `claude/zen-hypatia-voks3l`
(waterline products plus survey-date products). For each claim it says what was
measured, on which data, the number, how to reproduce it from this repository,
and how to check it on the station computer (the NUC) with the real data.

## How to read this file

Every number carries one of these tags. Numbers from different tags are never pooled.

| tag | meaning |
|---|---|
| **[REAL]** | Real station data: the live waterlines of 29 Sep - 5 Oct 2026 (`contour_points_timex.csv` rows copied from the NUC), the 29 Sep 2026 RTK check shots, the Jan and Mar 2025 lidar DSMs, the ADCP, Chatham, WIS and NDBC records, and two real photos of 7 Oct 2026. |
| **[SYNTH]** | Synthetic data with a planted truth: the self-tests, a synthetic 24-day station for the cron, and a fixture of photos rendered from the 2025 lidar. These test the code. They say nothing about the real beach. |
| **[SCRATCH]** | Real data analysed with scripts that are **not** in this repository (the Oct 2026 setup-coefficient refit and its adversarial check). The numbers are real, but only the parts that repo tools also reproduce can be re-run from here. |
| **[NUC]** | Can only be checked on the NUC. The real January and March 2025 photos, and the 26-28 Sep 2026 rows and photos, are there and nowhere else. |

Where a check runs a self-test, it is in this repository and runs in a few minutes.
"Here" means the development sandbox, where the checks were run on three Python setups:
3.11; 3.8 with numpy 1.24, pandas 2.0 and matplotlib 3.7; and 3.8 with the station's
oldest libraries (numpy 1.17.4, pandas 1.1.5, matplotlib 3.3.4, OpenCV 4.5.1, no scipy).

---

## 1. Fifteen-minute check on the NUC after the pull

```
cd /mnt/I2Rgus_Data/waterline
mkdir -p ~/before_pr && cp dem_intertidal_7day_dem.png elevation_map_c?_7day.png \
    waterline_consistency_c?.png ~/before_pr/ 2>/dev/null   # BEFORE pulling: today's pictures, for your own before/after
git status --short            # tracked files must show no local edits, or the pull stops
git pull                      # main, after this PR is merged
bash -n waterline_timex_cron.sh && echo "cron syntax OK"
python3 waterline_consistency.py --self-test     # ends "SELF-TEST PASSED" (90-110 s here)
python3 dem_figure.py --self-test                # ends "SELF-TEST PASSED"
python3 daily_elevation_map.py --self-test       # ends "SELF-TEST PASSED"
python3 test_survey_products.py                  # ends "all survey_products tests passed" (see below)
python3 test_survey_compare.py                   # ends "all survey_compare tests passed"
python3 test_historical_forcing.py               # ends "101/101 checks passed"
python3 test_dem_day_test.py                     # ends "all DEM day-test tests passed" (section 2.3a)
python3 test_timing_mode.py                      # ends "all timing-mode tests passed" (section 2.7)
python3 test_georectify.py                       # ends "all georectify tests passed" (section 3.5, re-pin)
python3 test_validation_stats.py                 # ends "all validation statistics tests passed" (section 2.4a)
python3 test_pointing_daily.py                   # ends "all pointing_daily tests passed" (section 4.6b)
python3 test_cron_debug_prune.py                 # ends "all cron debug-prune tests passed"
python3 test_station_status.py                  # ends "all station status tests passed"
python3 test_setup_model.py                      # ends "all setup model tests passed" (section 4.1)
python3 test_evaluate_setup_model.py             # ends "all setup-model evaluation tests passed" (section 4.1)
python3 test_dem_loess.py                        # ends "all loess DEM tests passed" (section 2.8)
python3 test_partial_lines.py                    # ends "all partial-line tests passed" (section 2.9)
python3 test_dem_diagnostics.py                  # ends "all DEM diagnostics tests passed"
python3 test_dem_geotiff_cron.py                 # ends "all DEM GeoTIFF cron tests passed"
python3 test_dem_aerial.py                       # ends "all aerial page tests passed" (section 2.3b)
python3 test_s3_archive.py                       # ends "all DEM archive tests passed" (section 2.3c)
python3 fetch_aerial.py                          # ONCE: the aerial photo for the email's aerial page (section 2.3b)
python3 test_owg_plots.py                        # ends "all wave-gauge plot tests passed"
python3 test_georectify_uncertainty.py           # ends "all georectification uncertainty tests passed" (section 4.10)
python3 test_calibrate_eo.py                     # ends "all calibrate_eo tests passed" (section 4.6c, a diagnostic)
python3 test_timestack_wave_height.py            # ends "all timestack wave height tests passed" (section 4.11, opt-in)
python3 test_measured_setup.py                   # ends "all measured setup tests passed" (section 4.12, opt-in)
python3 test_storm_watch.py                      # ends "all storm watch tests passed" (section 2.10, opt-in)
python3 test_storm_summary.py                    # ends "all storm summary tests passed" (section 2.10, the summary page)
python3 test_weekly_frames.py                    # ends "all weekly frames tests passed" (docs/WEEKLY_FRAMES.md)
python3 test_station_overlay.py                  # ends "all station overlay tests passed" (sections 2.11, 2.12)
python3 test_station_env.py                      # ends "all station_env checks passed" (section 2.11)
python3 test_waterline_station_check.py          # ends "ALL CHECKS PASSED" (section 2.11)
bash -n storm_watch.sh && echo "storm watch syntax OK"
cat archive/gnssr_record_start.txt               # note "YYYY-MM-DD N"; see section 2.5
```

What a survey-date build reruns after this pull: a step reruns when a script in its signature
changes, and everything after it with it. This PR changes `historical_forcing.py` (forcing),
`pointing_check.py` and the pointing rule (`POINTING_VERSION` 11: pointing), `dem_from_contours.py`,
`dem_figure.py` and `asc_to_geotiff.py` (DEM) and `survey_compare.py` (plan-view map, compare).
So the next build of a 2025 date reruns every step once, its forcing first and so its detection
too: here, under load, a full rebuild took ~38 min for 2025-01-23 (two cameras, a week) and ~20 min
for 2025-03-06 (c2). The live 2026-09-29 date keeps its forcing (the live forcing does not use
`historical_forcing.py`), reruns its pointing check, and reruns its detection (a georectification
of the station's own rows, minutes) only if the new rule leaves out other days than the detection
on disk did; then its DEM, plan view and comparisons. The GeoTIFFs are then tagged EPSG:6348
(section 4.8), and a further run skips every step. (PR #87's own note, that its pull reran only
the plan-view map and the comparisons, was checked on a 2026-09-29 build then.) The per-day pointing
log and its opt-in correction (`pointing_daily.py`, section 4.6b) add nothing to a step's signature
unless `--correct-pointing` is given. `survey_compare.py` gains `--camera-eo-day`, which only a
corrected build passes; its new sha256 reruns a default build's comparisons and plan-view map once,
with the same numbers. The measured setup (section 4.12) changes `extract_elevation_contours.py`
(detection) and `dem_from_contours.py` (DEM): the next build of a survey date reruns its detection and
every step after it once, with the same numbers (the extractor's default is byte for byte as before;
`timestack_wave_height.py`, whose series hook it extends, is in no step's signature).

`view_reproject.py --self-test` needs scipy, which does not import on the NUC. That file's
only change since this PR is the in-front-of-camera test of 20 Oct 2026 (section 3.5, re-pin;
`test_georectify.py` checks it without scipy), and the survey products use only its
`ground_to_pixel`, which does not need scipy. **Do not run `pointing_check.py --self-test` on the NUC**: it rotates a frame
with `view_reproject.reproject_image`, which needs scipy; without a scipy that imports (none, or
one installed but broken) it now says `SKIPPED (nothing checked)` and exits 0 (it needs `--image
<a c2 frame>` too). The survey products'
pointing step does not use it. Here, with scipy, on the real 7 Oct 2026 16:00 c2 frame: four
planted turns (up to 2.5 deg of pan) recovered to 0.000 deg, PASS.

The self-tests give the same result on the NUC as in a clean checkout: they run on fixtures
and folders of their own, with the station's search folders and archive files switched off
(`test_historical_forcing.py`'s last check confirms that no build named a station file). The
four `test_*.py` files above run in a temporary folder that is also their current folder; the
three `--self-test` runs write only into temporary folders of their own and look for nothing in
the current folder but matplotlib's own `matplotlibrc` (checked with strace). What they read of
the station is said. What `test_survey_products.py` reads of the station, all of it: the tables
`surveys/survey_dates.csv` and `surveys/surveys.csv` and the live cron `waterline_timex_cron.sh`
(below), the real 2026-09-29 RTK file where `surveys/surveys.csv` says (below), and the
repository's own files as COMMITTED (git): its fixtures copy the calibration folder from `git
ls-files calibration`, never a file the station keeps there untracked and never a file named like
the held 23 Oct 2024 survey (review round 1 of the integration: a copy of the whole folder had
opened every untracked file there). A test run stopped with Ctrl-C, SIGTERM or SIGHUP removes its
temporary folder (with the synthetic canary files, named like the held survey, that the blind
tests put there); only a SIGKILL leaves it in `/tmp`.

`test_survey_products.py` checks `surveys/survey_dates.csv` and `surveys/surveys.csv` as the
owner has them now last of all, so a table problem cannot hide the results of the code's
checks, and lists every problem. It asserts only what `survey_products.py` itself needs of
them or does with them: both tables read with no warning (a comma in a text outside double
quotes cuts the text); every date switched off refused, and planned with `--force-disabled`;
every date switched on planned; the calibration of every camera switched on found in
`calibration/`; and the product's own label rules applied to their rows (a survey the search
envelope was placed with, or a points survey made on its calibration's day unless
`label_override_reason` is written, is no better than PARTLY-CIRCULAR). An edit written as
`surveys/README.md` says (a date added, switched on or off, a survey file given, a second
survey of a date, a row without its optional last column, a text with a comma inside double
quotes) never fails it. A comma outside double quotes does, as the README says: the product
then warns and cuts the text; a row that only ends in a comma loses nothing and is not
warned about. A table the product cannot read at all (e.g. saved by a spreadsheet in Latin-1,
not UTF-8) is one of the problems listed, after the code's checks. Every
`label_override_reason` the tables hold is listed (the text after such a comma, in a row
without its last column, would land there unwarned). With the tables, and whether or not they
pass, it checks the live cron as it is on the computer: `SETUP_COEF` in
`waterline_timex_cron.sh`, read as `survey_products.py` reads it (empty is C = 0), must be the
products' C, or the live waterlines and the products carry different setups (the cron's own
comments say `SETUP_COEF=""` for a refit: the test then FAILs, naming the cron's value, as
`survey_products.py` warns).

What was asked for in the tables (19 Mar 2025 switched off; 23 Oct 2024 switched on and BLIND,
its survey withheld, calibration A from the table; the windows, the 29 Sep 2026 RTK row and its
text, envelopes from the other lidar, every calibration in the repository, the Oct GCPs
PARTLY-CIRCULAR with no path, held by Chris Sherwood, every row with all its columns) is checked on the
tables as the repository shipped them with the test: read with git as of the last commit of
`test_survey_products.py`, not of HEAD, so the owner's edits never reach it, even when they
are committed on the station to pull past them. A commit that changes the shipped tables
therefore changes the test's expectations with them; when `surveys/*.csv` at HEAD differ from
the shipped ones, the test says so (`(surveys/... changed in N later commit(s) ...)`): those
later tables are then checked only for what the product needs (above).

The checks of a pointing fit that is not on the computer (a correction carried from a lidar
fit that cannot be found must be CIRCULAR as a rule) name that fit after the test's own
temporary folder: the products also look for such a fit in the repository's `calibration/`,
where the station keeps its own fits, and no station file can have that name.

Three kinds of check depend on the computer, and are skipped, counted and explained when they
cannot run. Two checks of `test_survey_products.py` (the real RTK file renamed, and re-exported
under another date, must still be CIRCULAR) need the real `2026-09-29_Marconi_Checkshots.csv`
(the same rules are also checked, everywhere, on a test fit of the test's own). The test looks
for it as the survey products do (the path `surveys/surveys.csv` gives: one with a folder in it
as given, a bare name in the station's survey folders: `Chelsea_calibration`, `waterline`,
`waterline/calibration`, the repo's `calibration` and `surveys`; `--survey-dirs <folder>` adds
one) and confirms it by its sha256. If it is not
found, the two checks print `skip` and the last line reads `all survey_products tests passed (2
skipped: renamed-RTK check, re-exported-RTK check: the real RTK file
2026-09-29_Marconi_Checkshots.csv is not in ...)`: put the file in one of those folders, or
pass `--survey-dirs`, to run them. A file of that name whose sha256 differs (e.g. re-saved with
other line endings) is named as such. The commit a build stamp records, and the tables as
shipped, are checked when git can read the code's checkout; otherwise `skipped: commit check:
git cannot read a checkout at ...` and `skipped: shipped-tables checks: git cannot read a
checkout at ...` (a copy that is not a checkout, or a user git refuses: "dubious ownership").

**The DEM day test's trend message on the station's DEMs is a NOTE, not a WARNING.** The day test
reports when a camera's camera-day offsets run one way with time (section 2.3a). The cron passes
`--trend-note`, so on the whole-archive and 7-day DEMs this is printed as `NOTE: ...` in
`logs/timex_cron.log`, which `station_status.py` does not count; the same record is in each DEM's
`_info.json` (`filters.day_test.trend_warnings`). Why not a WARNING there: the replay of the real
5-11 Oct 2026 week gives the message for c1, and the review of this PR found it would recur on
roughly half of all 7-day windows, following the spring-neap tidal range (the real c1 5-11 Oct and
the static Mar 2025 replica both track it: a detection or setup bias that grows with the tidal range
gives this pattern; not yet tested against the tide record). On the whole-archive DEM a sustained
beach change (a 0.5 m drift over 13 weeks, simulated) gives it on every run for as long as the change
lasts. As WARNINGs these would hold the station status at WARN on every run and hide a real WARN.
The day test's other message (a day it could not judge) stays a WARNING, and survey-date builds
(`survey_products.py`) keep the trend as a WARNING among their caveats. The day-test text says what
the method alone gives on a static synthetic beach (the same pattern at rho -0.96 and 0.165 m over 7
days), so a camera fault or a beach change needs more than the message.

After the next cron run (12:30, 19:25 or 20:55 local):

```
grep -nE "run start|waterline consistency|consistency filter:|DEM written|window DEM|BEACH CHANGE|reference rebuild|No change map|WARNING|ERROR|run end" \
    logs/timex_cron.log | tail -60
cat archive/gnssr_record_start.txt               # N must not have fallen
```

Then compare `dem_intertidal_7day_dem.png`, `elevation_map_c1_7day.png`,
`elevation_map_c2_7day.png` and `waterline_consistency_c?.png` with the copies in `~/before_pr/`.
Section 2 says what should have changed.

---

## 2. The station's daily products (cron)

### 2.1 Consistency filter: what it drops and what it keeps

**Claim.** Lines (or parts of lines) that are out of order with the other lines of the same
camera, by the physics of a beach, are left out of the maps, the ground points and the DEM.
Real beach change, a storm cut included, is kept.

**Rule in one paragraph** (full text: `waterline_consistency.py` docstring). In one image
column, a higher water level puts the waterline further landward, i.e. lower in the photo,
and this direction is fixed by the camera geometry, not voted on by the data. Per camera and
32-px column bin, each line is compared with the lines of its day and the 3 days either side
(weight `exp(-|dt|/1 day)`) through a monotone fit of row against elevation. A bin fails
when the elevation residual exceeds `max(0.75 m, 4 x robust scatter)`. A failing line is
judged again against the lines **before** it and those **after** it in time, and goes only
when both sides contradict it, so a storm cut (which moves the lines on one side only) is
kept and counted as "beach change". The most seaward lines are judged one at a time against
the others, so a stray out on the water cannot become the end of the fit.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Systematic c1 error (high-tide lines drawn seaward on the right half of c1) | [SYNTH] self-test, real calibration | 16,254 of 16,384 wrong points dropped (99.2%); REVERSED warning on c1 columns 1408-2431 | `python3 waterline_consistency.py --self-test` | same command |
| 0.4 m erosion of the upper beach | [SYNTH] self-test | 8 of 161,970 honest points dropped (0.00%) | same | same |
| Storm cut 0.8 m in 6 h, setup +0.15 to +0.74 m | [SYNTH] self-test | day before: 0 of 22,722 honest points dropped; all honest lines 0 of 228,100 | same | same |
| Cuts of 0.8 m and 0.5 m on the surveyed beach, and one on the record's first day | [SYNTH] self-test | 0 honest points dropped after each cut; 13, 14 and 3 lines kept as beach change | same | same |
| Stray at the window's lowest level, 38-40 m out (c2) | [SYNTH] self-test | 136 of 136 points dropped | same | same |
| Two strays in consecutive frames | [SYNTH] self-test | 136 of 136 and 119 of 119 dropped; honest lines 0 of 85,312 | same | same |
| Stray 30 m out, 3 cm below the window's lowest line | [SYNTH] self-test | 204 of 204 dropped; honest 0 of 73,356 | same | same |
| Megacusps (15 m every 140 m) | [SYNTH] self-test | 3,823 of 117,424 honest points dropped (3.26%; the test's limit is 5%) | same | same |
| Whole cron on a synthetic 24-day station (571 frames, 1.28 M points, 31 wrong c1 lines and 3 c2 strays planted) | [SYNTH] cron harness (scratch, not shipped) | all 31 wrong c1 lines hit: 20,214 of ~21.2k defect points dropped; all 3 c2 strays hit: 1,366 of 1,704; 0 honest points dropped | not in the repo | - |
| Real 29 Sep - 5 Oct 2026 contours (393,668 points, 198 lines), setup C = 0.037 added as the cron adds it, before (main `af8e1bd`) and after (this PR) | [REAL] | **main**: c1 22 lines dropped, 19 trimmed, 44,768 of 269,694 points (16.6%); c2 2 dropped, 24 trimmed, 7,122 of 123,974 (5.7%). **this PR**: c1 20 dropped, 17 trimmed, 41,738 (15.5%), 12 lines kept as beach change; c2 2 dropped, 28 trimmed, 8,163 (6.6%), 6 kept as beach change | `python3 waterline_consistency.py <contours with the setup columns, section 5> --output qc.csv --report rep.csv --plot wc --image-dir <photos> --plot-days 7` | the cron log line `waterline consistency: c1: ... ; c2: ...` |
| Station log before this PR | [REAL] station log, 8-9 Oct 2026, reported by the owner | c1 drops ~10.8% of its points, mostly high-tide frames placed out on the water (residual +1.4 to +4 m) | - | compare with the log line after the pull |

**Two checks before the per-line pass** (Oct 2026, after the first survey-date builds on the
station's real photos). What they drop is not in the per-line pass's reference.

* **The day check** (`judge_days`, `--max-day-residual 1.0`): a camera-day whose lines sit, on
  median, more than 1.0 m of water level from where the OTHER days' lines (within 3 days) put
  their level is left out whole, with a WARNING naming the camera and the day. On 22 Jan 2025
  snow lay on the upper beach and both cameras drew every low-tide line of the day along the
  snow's edge, ~250 px landward of where 18-21 Jan put the same level: the lines read 1.7-1.9 m
  low against the 23 Jan lidar, the DEM's c1 cells -1.80 m. The per-line pass kept them: the
  day's own ten lines were each other's reference (weighted by closeness in time), and on the
  window's last day no later line said otherwise; the DEM's day test could not compare them
  (no cell shared with another day). A line landward of every other day's line and LOWER than
  the highest of them is out of order; the beach is taken to keep rising landward at half the
  rate of the other days' curve (as seaward, step 4), so a day of such lines reads about what
  it is off by, not the 0.2 m the bound alone gives.
* **Cross-shore runs** (`waterline_track.py`; here only when the file carries the ground, as
  the survey-date products' files do; `dem_from_contours.py` applies the same rule to every
  DEM, the live cron's included): a line's track that runs more than 45 deg from the shore
  over 10 m on the ground, and the rest of the line beyond it, is dropped. Where the edge it
  follows fades out, c2's line tracer carries on along one pixel row out over the water.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Snow edge: every c1 line of one day along the +1.8 m contour, on the window's last day and mid-window | [SYNTH] self-test | 14,568 of 14,568 points dropped both times, WARNING given; honest lines 0 of ~188,800 | `python3 waterline_consistency.py --self-test` | same command |
| Cross-shore tails: every 3 h a c2 line runs flat from column 1300 to the right edge | [SYNTH] self-test, on the ground | 4,327 of 4,327 points more than 20 px off dropped; honest 176 of 48,610 (0.36%) | same | same |
| Every earlier case of this table with both checks on | [SYNTH] self-test | unchanged (the storm cuts: 0 honest points dropped) | same | same |
| 2025-01-23 (18-23 Jan), the survey-date build's lines | [REAL] owner's files, 15 Oct 2026 | day check: c1 22 Jan (10 lines, -1.91 m) and c2 22 Jan (2 lines, -2.34 m) left out, nothing else; cross-shore: c2 4 lines, 3,643 points | `python3 waterline_consistency.py <date>/waterlines/contour_points_ground.csv --output f.csv --report r.csv` | `survey_products.py --date 2025-01-23 --steps filter,dem,maps,compare` |
| 2025-03-06, 2024-10-23, 2026-09-29 (the same) | [REAL] | no day left out on any; cross-shore: Mar c2 2 lines (891 points), Oct c2 15 of 47 lines (7,793 points), Sep 2026 c1 4 lines (1,605), c2 19 of 42 (5,560); no Oct c1 line | same | same |
| What it did to the 2025-01-23 DEM against the Jan lidar (measured AFTER the rules were set, from the photos and the contours alone) | [REAL] | DEM - lidar: median +0.023 -> +0.044 m, NMAD 0.271 -> 0.218, RMSE 1.005 -> 0.207 m, within +/-0.20 m 51% -> 64%; by camera c1 -1.799 -> -0.218 (52 cells), c2 +0.117 -> +0.131 (106); lines c1 -1.826 -> -0.180 (16 frames), c2 +0.099 -> +0.135 (21) | `dem_from_contours.py` + `survey_compare.py` as the build runs them, on the filtered file | the rebuilt README |

The snow failure was found BY the Jan lidar comparison, so the Jan numbers after the fix are
not a blind test of these two rules; the rules were set from the photos (the snow is plain in
c1's photo map and in the detector's overlays of 22 Jan) and the contours, before the lidar
comparison of the filtered lines was run, and they change no line of the 2025-03-06 build but
4 cross-shore runs (DEM - Mar lidar -0.293 -> -0.288 m).

What changes in the log: the summary line now also counts `N line(s) out of order with one
side in time only, kept as beach change` and the column bins judged. A column whose rows run
against the water level gets one `consistency filter: ... REVERSED ...` WARNING line.

**Known limits** (all [SYNTH] unless marked):
* A single stray about 80 px out at the window's lowest level is kept; a once-a-day stray
  pattern is caught 24% of the time; a scattered 8-stray week 33%.
* After a cut, a line that sits wrongly LANDWARD in columns the later lines do not reach
  (c1's high tides fall below its search-envelope floor) is kept as "beach change" until a
  later line reaches its level there.
* [SCRATCH] Some points that their bin-day's fit puts beyond its threshold are still kept.
  The waterline track's count (a scratch script, not in this repository, no longer at hand)
  on the real **still-water** contours (`tide_elevation_navd88`, no setup) found 175 c2 and
  67 c1 such points, on lines that fail in no bin; it was not made on the setup-added
  contours of the table above. A re-count with a wider definition (every kept point of a
  judged bin-day whose residual against that fit exceeds the fit's threshold, the time
  test's excused direction aside; a scratch script built on `waterline_consistency.run`)
  gives on the setup-added contours c2 509 of 115,811 kept points (0.44%) and c1 225 of
  227,956 (0.10%), 209 and 110 of them on lines that fail in some other bin; on the
  still-water contours it gives 530 and 229, so the count depends on the definition.
  [REAL] Three short dashes remain on the real c2 7-day map of 29 Sep - 5 Oct (the PR's
  after figure).
* [REAL] The 2 Oct 11:30-14:30 c2 line ends this PR drops are judged wrong from the
  contours alone (25-50 px seaward of the 3 Oct lines at the same level); no photo of 2 Oct
  was available to confirm. On the NUC: look at `waterline_consistency_c2.png` for a week
  that includes such lines, against the photos of that day.

### 2.2 Elevation maps on the photos

**Claim.** The shaded bands show the 16-84% spread of the lines that agree (3 or more), and
never a box drawn from one stray line. Lines and bands are coloured by the elevation the DEM
uses (water level + wave setup when the contours carry it).

**Since 7 Dec 2026 the cron's 7- and 30-day maps draw the lines only** (`daily_elevation_map.py
--no-bands`; the title says "lines only (no shaded bands)"): with the extra timex and the lower c2
window a week holds 150+ c2 lines, which show their own spread, and the bands only hid the photo.
The survey-date and historical maps (`survey_products.py`, `process_historical.py`) still draw them.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| A stray and two shore lines; two strays 1 px apart; 0.35 m real change; a 245 px band; columns with only two lines | [SYNTH] self-test | band in 0 of 600 columns from the stray; band top at the shore lines (702 vs 700); change band 703-740; band edges move <= 2 px per column; gaps bridged | `python3 daily_elevation_map.py --self-test` | same |
| Real 7-day maps, 29 Sep - 5 Oct 2026, main vs this PR | [REAL] contours; backdrop = the real 7 Oct 16:00 photo | **main** colours by the still-water level (c1 -0.91 to +1.28 m) while the DEM grids water level + setup; a translucent box from stray lines out on the water in c2. **this PR**: colour = water level + setup (c1 -0.66 to +1.55 m, says so in the title and colour bar); no box; the title says `7 days, 6 with lines` for c2 | the commands in section 5 of this file | `elevation_map_c?_7day.png` after the next run, against `~/before_pr/` |

The backdrop used here is a 7 Oct photo linked under a 5 Oct frame name (no photo of the
window was available in the sandbox). On the NUC the backdrop is the clearest photo of the
window's last day.

### 2.3 The 7-day DEM page (the email's picture)

**Claim.** `dem_intertidal_7day_dem.png` (same file name, so the email keeps attaching it) is
now drawn in the beach's own frame: alongshore distance from the cameras, cross-shore
distance seaward, the c1/c2 seam, the camera, "no value" told apart from "blanked: spread >
0.5 m", a repeatability panel and 3-4 cross-shore profiles with their slopes. The DEM grids
themselves change only through the filter.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Page orientation (sea away from the cameras, NNW to the left) on five shapes, including a flat strip | [SYNTH] self-test | seaward direction within 0.0-0.2 deg of the truth (limits 1-10 deg); the flat strip, which the old rule turned 180 deg, now 0.0 deg off | `python3 dem_figure.py --self-test` | same |
| Orientation of 16 pages (an independent reviewer's check), including the archived real 27 Sep 2026 DEM that was upside down | [SCRATCH] (real archived DEMs and synthetic pages, through a review script not in this repository) | correct signs on all 16; 27 Sep 2026: corr(page x, NNW) +1.000 -> -1.000 | scratch review script | look at the page: sea at the top, cameras at alongshore 0 on the right |
| Real 7-day DEM, 29 Sep - 5 Oct 2026, main vs this PR, cron settings (2 m cells, >= 3 frames, spread <= 0.5 m, Hs <= 1.5 m, day offset 0.15 m) | [REAL] | main 1,577 cells filled of 2,081 crossed; this PR 1,552 of 2,025 (90 blanked for spread, 383 crossed by < 3 frames); median spread 0.249 m both; on the 1,546 common cells the difference is median 0.000 m, 27 cells over 0.05 m, largest 0.20 m | `python3 dem_from_contours.py <ground.csv> dem_intertidal_7day --max-hs 1.5 --max-day-offset 0.15 --last-days 7 --series-dir series --cell 2.0 --min-points 3 --max-spread 0.5` | the cron's `dem_intertidal_7day_dem.png` and `_info.json` |
| Foreshore slope on the real page, profiles A-D, over -0.5 to +0.5 m NAVD88 | [REAL] | tan(beta) 0.105, 0.089, 0.125, 0.104 (1:8 to 1:11) | same build | the page's profile legend |
| The page's REMINDER | [REAL] | main printed "the DEM reads LOW ... Not corrected here" although the contours carry the setup since 6 Oct; this PR prints "Elevations include the wave setup ... on 100% of the points" | same | the cron log after `DEM written` |
| Two camera-days 0.3 m apart with `--max-day-offset 0.15` | [SYNTH] test | both kept, DEM built; the pre-PR script crashed (ValueError) | `python3 test_survey_products.py` (`test_dem_two_days`) | - |
| Exit codes: 0 built, 3 grids but no page, 4 no points (or every camera-day rejected); the old page is removed first | code | the cron logs a distinct WARNING for 3 and for 4 (`waterline_timex_cron.sh`, section 6); the survey products report the reason from `logs/dem.log` | read the cron's branches | the cron log |

### 2.3a The DEM's day test (`--max-day-offset`, every DEM: cron and survey dates)

**Claim.** The day test leaves out a camera-day whose waterlines sit, on median, more than the
limit (0.15 m) from the DEM of the other days, judged against days that are themselves kept,
and says when it could not judge or when a camera's days drift. Before this PR it ran once,
each day against the DEM of all the others, so the days it was about to reject shaped that
DEM: on the station's whole-archive DEM of 13 Oct 2026 c1's pre-storm days (+0.27 to +1.40 m)
pulled c1's cells up and four post-storm c1 days were rejected as LOW [REAL].

How it decides (`dem_from_contours.day_consistency`; the rule as printed is
`DAY_TEST_METHOD`, also in `<stem>_info.json` `filters.day_test.method`):
* **Iterative.** First pass: every camera-day against the DEM of all the other days. Then the
  day furthest over the limit is left out, the others are measured again without it, and so
  on until no kept day is over (ties by name; the result does not depend on sample order).
* **Judging.** A day is left out only when the test can judge it: at least 3 testable days
  are kept, and in at least half the cells where it is compared its DEM holds two or more
  other kept days, or one other day (a **lone partner**) that the rest confirm (that day's
  offset from them, without the day judged, is within the limit). Otherwise (two days that
  only see each other, a day whose cells only a day as far off reaches, the last two days)
  the test cannot tell which day is off.
* **Unjudged days** keep the first pass's verdict (the one-pass test's: over the limit there,
  left out; within it, kept) and are tried again in later rounds; once the test can judge
  one it is treated like any other. When the final DEM still leaves out a day it could not
  judge, keeps one over the limit it could not judge, or keeps a day **untested** (testable in
  the first pass, but too few comparable samples are left once the days left out are gone;
  it keeps its place whatever its first-pass offset), the log prints one `WARNING: the day
  test could not judge every camera-day -- ...` line naming them, with their offsets.
* **Take-back.** Each day left out is then measured against the DEM of the kept days; the
  closest one within the limit is taken back, one at a time, if that puts no kept day over the
  limit. A day within the limit whose return would put a kept day over stays out and is
  recorded as a **refused take-back**: it is NOT "off the rest by more than the limit", and no
  page or README says it is (`dem_figure.day_test_reason`: "within +/-0.15 m of the kept days,
  left out as taking them back would put a kept day over").
* **Even split.** With the days in two groups of about equal weight (say three at 0 m and three
  at +0.6 m on the same cells), the first day left out decides which group stays, whichever
  the noise puts further out (one pass rejected both). Nothing warns of this: read a day left
  out at little over the limit, or a camera's days left out together, with care.
* **More days left out than one pass, on long archives.** It leaves out fewer days than one pass
  on 7-day windows (real-week samples: 2.29 vs 2.65 per window at a day scatter of 0.08 m, 3.00
  vs 3.50 at 0.10 m) and in the planted cases above, but on a long archive whose day scatter is
  near the limit it can leave out MORE (26 weeks: 91 vs 76 over the limit in the first pass at
  0.10 m, 55 vs 48 at 0.08 m), because it trims the ends of the scatter as it goes [SYNTH,
  integration review round 1].
* **Trend WARNING.** A camera whose final day offsets run one way with time gets `WARNING:
  <cam>'s camera-day offsets run one way with time ...`: real beach change through the window,
  or an error that drifts with time (pointing, lens, a detection bias that follows the tides
  or waves); the day test then trims whichever end lies further out, and iterating does not
  cure that. The rule (`day_trends`): at least 5 testable days, max - min offset above the
  limit, |Spearman rho| of offset against date above 0.8 and, up to 8 days, a rho that days in
  random order reach in that direction at most 2 % of the time (exact over every order, for
  the offsets' own ties; `DAY_TREND_ALPHA` 0.02). That asks rho 1.00 over 5 days and 0.89 over
  6; from 7 days on it is |rho| > 0.8 itself (0.82 over 7, 0.81 over 8). The 2 % is one-sided:
  as the rule fires for either direction, its false-alarm chance per camera is up to twice that
  (1.7-3.4 % at the thresholds), and the WARNING gives both chances ('1 time in 720 (either way
  1 in 360)'). Its range is over all the camera's days, with the lowest and highest day, from
  the unrounded offsets. **The method alone can give it**: on a static synthetic beach with a
  fixed pointing (the Mar 2025 replica) c2's offsets give rho -0.96 and 0.165 m over 7 days, the
  same warning, so the WARNING says so, and only a drift clearly larger than that, or one the
  pointing check or a survey confirms, points at the camera or the beach.
* **The end-day rule.** One bad day at an end ranks first or last and lifts rho, so when exactly
  one of a camera's days was left out and it is its first or last, the camera's other days
  must still run the same way, |rho| > 0.8 in that direction (not the chance part, which the 4
  days left of 5 can never reach). When they would not pass the whole rule on their own the
  WARNING says the trend **rests on** that day ("it rests on <day>, the one day left out, at an
  end: ... the end of the trend or one bad day beyond it").

* **Survey-date anchor (`--anchor-date`, the survey-date builds only; Oct 2026).** On a camera
  whose days drift through the window the test keeps whichever end weighs more: c2 of the
  2024-10-23 build (first pass +0.33, +0.26, +0.11, +0.09, -0.13, -0.26 m over 20-26 Oct) kept
  24 and 26 Oct only and left out the survey's own day. `survey_products.py` now passes the
  survey date: each camera's testable days within 1 day of it are the reference -- every other
  day is measured first against their DEM and left out over the limit -- and the day(s)
  nearest the date are never left out; the iterative test then goes on with the rest. On the
  owner's real 2024-10-23 lines (after the Oct 2026 filter): c2 keeps 22, 23 and 24 Oct, leaves
  out 20 (+0.32 m), 21 (+0.29) and 26 Oct (-0.18 m from 22-24 Oct); 22 Oct stays +0.21 m off
  23-24 Oct, unjudged (only two c2 days left to judge it by), with the WARNING; 471 DEM cells
  (349 without the anchor). 2025-01-23, 2025-03-06 (no testable day within a day of the
  survey) and 2026-09-29 (no day over the limit): unchanged. Chosen by the owner, 15 Oct 2026,
  before DEM A went to Dr Sherwood; nothing of his survey is read (`test_anchor`: the days
  around the survey kept when the other days outweigh them; a date with no testable day near
  it: the test as without).

Where it shows: the log's `Day consistency` block (first-pass and final offsets, order left
out, not judged, taken back, refused) and its WARNING lines (`station_status.py` counts them,
one per warning); `<stem>_info.json` `filters.day_test` (`rejected`: each day left out with
`how` -- left out, not judged, refused take-back --, `offset_m`, `offset_at_step_m` and `why`;
`warning`; `trend_warnings` with `without.alone`); the DEM page's heading ("N camera-days off
the rest by > 0.15 m", or "left out by the day test (±0.15 m; K within it but at odds with a
kept day)", and the number of WARNINGs); a survey-date README (WHAT WAS USED, under the DEM:
each camera-day left out, how, its offsets and why; KNOWN CAVEATS: the WARNINGs, as
`provenance.json` caveats too); the comparison's FRAMES line (frames left out per reason).

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| One bad day; two that mask each other in one pass; a cluster that swamps good days (the whole-archive case, replayed); a day left out because a worse day shaped its DEM (taken back); a take-back that would push a kept day over (refused, recorded) | [SYNTH] test | only the planted days left out in each; the swamp replay keeps every post-storm day (one pass lost 4) | `python3 test_dem_day_test.py` (118 checks) | - |
| Lone partner, unjudged days, untested days, a day judged later, every day disagreeing | [SYNTH] test | a fringe day 0.57 m LOW whose cells one other day reaches is left out (the low beach -0.497 / -0.283 m, truth -0.50 / -0.30; kept, it read -1.07 / -0.86); two days that only see each other keep the first pass's verdict with the WARNING; four days that all disagree: every day rejected, exit 4, `dem_failure_reason` "rejected every camera-day" | same | the cron log |
| The station's 7-day offsets of 5-11 Oct 2026, replayed | [REAL offsets, SYNTH samples] | within 5.4 mm of the station's; 5 Oct c1 and 8 Oct c2 left out (as one pass), 11 Oct kept, the c1 trend WARNING; without 7 or 9 Oct (5 days, the low end trimmed): the WARNING, resting on 5 Oct | same (`test_nuc_7day`, `test_trend_end`) | `grep -n "Day consistency\|WARNING" logs/timex_cron.log` after a run |
| Trend WARNING rates, simulated full-pipeline windows (limit 0.15 m, fixed seeds, 1000 of each kind) | [SYNTH] | 7-day two-camera windows: no trend 2-6 %, one bad day (0.4 m) at an end 3-6 %, a trend of 0.03-0.06 m/day 67-87 %; a camera on 5 of 7 days: trend of 0.04-0.08 m/day 31-68 %, bad end day 4-6 %, no trend 1 %; on 6 days: trend 62-94 %, bad end day 6 %, no trend 1 % | the scratch simulation (numbers quoted in `dem_from_contours.py` above `DAY_TREND_MIN_DAYS`); the exact rule values in `test_dem_day_test.py` (`test_trend_rule`) | - |
| Survey-date fixture builds 2025-01-23 and 2025-03-06 with the first iterative version (daytest-fix d28b5ec); 2025-03-06 rebuilt at the integrated code (651dffb, floor venv) | [SYNTH] | DEM grids byte-identical to the one-pass builds, comparisons unchanged; at the integrated code 2025-03-06's grids identical again (Mar lidar median -0.034 m, NMAD 0.057 m, n 1263; waterlines -0.026 m, n 119643); Mar gets the trend WARNING (c2 +0.066 to -0.093 m over 3-9 Mar, range 0.165 m with 4 Mar's +0.072, rho -0.96, the fixture's known detector drift) | `survey_products.py --date ... --output-root <fixture root>` | the README's WHAT WAS USED and KNOWN CAVEATS |
| Run time | [SYNTH] | a synthetic year (730 camera-days, 668k samples, 167 left out) 68 s on Python 3.8 / numpy 1.17 (23 min for the first iterative version; 175 s CPU for the pre-PR one-pass code, 1-8 s for this PR's one pass); ~2.5 min of CPU at the station's density (1.5M samples). On the cron's whole-archive DEM the cost grows about as samples x days left out: seconds now; 52 weeks of real-week samples 25-163 s, 104 weeks with a seasonal +/-0.3 m swing 765 s (the old one pass ~370 s) [SYNTH, integration review round 1]. Before the archive is ~2 years old, cap the whole-archive DEM (e.g. its last N months) | `python3 test_dem_day_test.py --year` | the cron's run time |
| What goes to Chris says each day's reason | [SYNTH] test | a refused take-back reads "within +/-0.15 m of the kept days, left out as taking them back would put a kept day over", never "off the rest"; README lines per day (how, offsets, why); WARNINGs among the caveats; a trend 'rests on' its trimmed end day only when `without.alone` is false | `python3 test_survey_products.py` (`test_day_test_record`), `python3 test_survey_compare.py` (`test_fix2`) | a built README |

### 2.3b The 7-day DEM over an aerial photo, and in Google Earth (`dem_aerial.py`, `fetch_aerial.py`)

**Claim.** After the 7-day DEM's page, map and GeoTIFF, the cron draws `dem_intertidal_7day_dem_aerial.png`
(the DEM's cells see-through over an aerial photo with 0.5 m contours, beside the window's waterlines by
camera; north up, UTM 19N) and writes `dem_intertidal_7day_dem.kmz` (the DEM for Google Earth). The photo is
fetched once by hand (`python3 fetch_aerial.py`: MassGIS orthophotos, else USDA NAIP) into `basemap/`;
without it only the page is skipped, with a WARNING. Nothing else in the cron changes. docs/DEM_AERIAL.md has
the details, the licences and the one-line change for the GPS daily email.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Georegistration of the page | [SYNTH] test | a red square planted at a known UTM point in a synthetic GeoTIFF (and in the JPEG + world file fetch_aerial writes) lands within 1 px of where the axes put it, on both maps | `python3 test_dem_aerial.py` (b) | a landmark on the page (the stairs, the parking lot) where it is on the ground |
| Web Mercator tiles onto the UTM grid | [SYNTH] test, network stood in for | a mark at a known UTM point on synthetic tiles lands within 1 px on the clip | same (e) | - |
| KMZ corners | [SYNTH] test | each corner back in UTM within 0.5 m (the series round trip is under 1 mm; it agrees with the repository's independent forward series to 0.3 mm) | same (a, c) | open the .kmz in Google Earth: the DEM on the beach, within a metre or two |
| The real fetch | not run here (the network to the services was closed) | - | - | `python3 fetch_aerial.py`: prints the service, year, size; `basemap/aerial_*.json` |
| The photo's frame | [SYNTH] test | a GeoTIFF in latitude/longitude, one with no projection key (unless `--photo-epsg`), a world-file image whose `.aux.xml` says EPSG:26986, and a photo that does not overlap the DEM are all "no photo" (exit 5, the reason printed); a PixelIsPoint GeoTIFF is placed half a pixel over | same (d) | - |
| The fetch's robustness | [SYNTH] test, network stood in for | 0.2 m pixels at 42 N take tile level 19; a 720 x 720 m area needs at most 600 tiles; too many tiles: a coarser level, not a failure; a tile timing out twice arrives on the third try; every tile timing out: "try again later", NAIP; a --refresh that falls back to NAIP moves the MassGIS photo to `basemap/old/` | same (e) | - |
| Stale files | [SYNTH] test | the 7-day DEM not rebuilt (disabled, no calibration, georectification failed, no points, build failed): the older page and KMZ removed with a WARNING; the page failing: a WARNING (never ERROR), the KMZ still moved in | same (f) | - |

### 2.3c The day's DEM archive, locally and on S3 (`s3_archive.py`, the cron's step 7d)

**Claim.** The first run to reach step 7d at or after `ARCHIVE_AFTER_LOCAL` (20:30) on the day it started (the
20:55 run, or a 19:25 run still going then) whose 7-day DEM was rebuilt (exit 0 or 3, the dem_aerial signal)
keeps the day's DEM products in `archive/dem_daily/<YYYY-MM-DD>/` (the DEM, spread and count GeoTIFFs, the DEM's
info.json, its page, map, aerial page, KMZ, the change map and the 7-day elevation maps that this run wrote, every
name starting with the date, and a manifest with the window, the counts, the calibration files' sha256, the commit
and each file's size and sha256), and uploads every day not yet there to
`s3://cmgp-coastcam/cameras/caco-05/waterline/daily/<YYYY>/<YYYY-MM-DD>/`, **never overwriting**: `aws s3 ls`,
then `aws s3 cp` of each absent key, one file at a time, each call with a timeout; never `sync`, `--delete`, `rm`
or `mv`. Earlier runs do nothing; a failed upload is a WARNING and is taken up by the next evening run, a day that
fails never holding up the next. A local day folder is pruned (only with `S3_ARCHIVE_KEEP_DAYS`) only when S3
holds the copy this station sent of each of its files under the current prefix. The history in `archive/dems`
goes in once by hand (`--s3-archive-backfill`), each window on its own day (its end + 2). docs/DEM_ARCHIVE.md has
the layout, the commands and the sizes.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| The day archived and uploaded | [SYNTH] test, a fake `aws` | 12 files a day, each on S3 under its dated key, the manifest last; the manifest's sha256 match the files; the spread GeoTIFF holds the grid | `python3 test_s3_archive.py` (a) | after a 20:55 run: `grep "DEM archive" logs/timex_cron.log \| tail -3`; `aws s3 ls s3://cmgp-coastcam/cameras/caco-05/waterline/daily/$(date +%Y)/$(date +%F)/` |
| Once a day, only a rebuilt DEM, only this run's files | [SYNTH] test | 12:30, 19:25 and 20:29 at step 7d: nothing; a 19:25 run at step 7d at 20:41: the day archived; a run past midnight: its start's day; DEM exit 1, 4 or not built: nothing; an older map or GeoTIFF: left out (named in the manifest) or made again from the run's `.asc`; a second evening run: nothing changed, no aws call | same (a-e) | the 12:30 run's line `not the day's archiving run` |
| Never overwritten | [SYNTH] test | a key already on S3 of another size: not uploaded, unchanged there, one WARNING, the day never pruned; of the same size: taken as there; a listing line that cannot be read: nothing sent to that day; every recorded aws call (600+) is `s3 ls` or one-file `s3 cp` under the prefix | same (f, g, n) | - |
| Failures and catch-up | [SYNTH] test | credentials refused: a WARNING (no ERROR, no key-like text), no marker; next evening both days uploaded under their own dates; a part-way failure resends nothing; one day's files always failing: the later days still uploaded; two days in a row failing: the run's uploads stop; a cp that reports success but is not listed (or listed cut short): a WARNING, no marker; a hung aws killed after its timeout; 14 days waiting with the cap 10: the 10 oldest, then the rest | same (g-i) | - |
| Pruning and a new prefix | [SYNTH] test | `S3_ARCHIVE_KEEP_DAYS`: removed only when marked for this prefix with every file this station's; kept (a NOTE): a clash, a key found there, another prefix, not on S3; a new prefix: the marked days uploaded again to it | same (g, k) | - |
| Another station | [SYNTH] test | no `S3_ARCHIVE_PREFIX` in its `waterline_station.conf`: local archive only, one NOTE, never CACO-05's prefix; CACO-05's folder refused (check-overlay, and the script at a BASE with a station file) | same (j); `test_station_overlay.py` (b, e) | - |
| Backfill | [SYNTH] test | from a fake `archive/dems`: each window its own day (its end + 2; taken: + 3, + 1, + 4; none free: skipped, said), never the file's date (windows rewritten weeks later keep theirs); the change map ending on it; nothing replaced; uploaded with the same rule; `--dry-run` lists each day and writes nothing, the upload's estimate with or without `--s3-prefix` | same (l) | `python3 s3_archive.py backfill --base /mnt/I2Rgus_Data/waterline --s3-prefix s3://cmgp-coastcam/cameras/caco-05/waterline/ --dry-run` |
| The blind date | [SYNTH] test | 2024-10-23 never a day (a backfilled window whose usual day it is takes the next), a window holding it never looked at, a calibration named for it never opened | same (m) | - |
| Size | not measured here (no real products in the sandbox) | about 5-15 MB a day, 2-5 GB a year (estimate: docs/DEM_ARCHIVE.md); the backfill 0.3-1 MB a day | - | each day's log line and manifest `total_bytes`; the backfill's `--dry-run` |

### 2.4 Week-to-week change map

**Claim.** The change map compares like with like, never draws a verdict from a handful of
cells, and tells "stable" from "not compared".

* The reference week is rebuilt from the **current** ground file with the same settings as
  the new 7-day DEM (`dem_change.py --rebuild`), so a change of processing (setup, filter,
  datum) does not show as beach change.
* A reference with fewer than 200 cells of >= 5 crossings, or less than 0.5 m of relief
  (5-95%), is degenerate and skipped, saying so; the window ending a day earlier is tried,
  back 7 days.
* A "uniform change" warning needs >= 50 compared cells; every change statement gives the
  number of cells.
* The new DEM is the series copy this run wrote (`--b`), not whatever is newest in the folder.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| The station's own change map of 8 Oct 2026 (main), against the archived `dem_2026-09-27_7d` | [REAL] station output | "100% of overlapping cells moved the same way, median -0.75 m" on **7 cells**; the reference had 144 cells, all +0.58 to +0.64 m (storm days) | - | `archive/dems/change_2026-09-27_7d_to_2026-10-06_7d.png` |
| Like-for-like rebuild on the station's ground file, 17-22 Sep vs 1-6 Oct 2026 (8 Oct 2026) | [REAL] | 354 cells; median -0.12 m, p10 -0.50, p90 +0.32; level of detection 0.156 m; erosion 137 cells -235 m3, accretion 64 cells +89 m3; largest loss (to ~-1 m) at N 4638400-4638470 near the c1/c2 seam: real, not uniform | `dem_change.py --a <A> --b <B>` | `python3 dem_from_contours.py contour_points_ground.csv /tmp/wA --start-date 2026-09-17 --end-date 2026-09-22 --max-hs 1.5 --max-day-offset 0.15 --cell 2.0 --min-points 3 --max-spread 0.5 --no-plot`, the same for 2026-10-01..2026-10-06 into `/tmp/wB`, then `python3 dem_change.py --a /tmp/wA --b /tmp/wB --output-dir /tmp`; expect similar, not identical, numbers (the filter changed) |
| 29-30 Sep vs 1-5 Oct 2026 from the real contours, each version's own DEMs | [REAL] | main: 102 cells, median -0.046 m; this PR: 106 cells, median -0.044 m, LoD 0.097 m, erosion 30 cells -17.0 m3, accretion 8 cells +4.8 m3 | `dem_change.py --a wkA --b wkB` | - |
| The cron's own call on a ground file that starts 29 Sep | [REAL] | main: "Only DEMs less than 7 days apart so far"; this PR: "reference rebuild: 0 rows from 2026-09-15 to 2026-09-28 ... No change map this run: no adequate reference window" (no false map) | the cron's call, section 6b | the cron log after `window DEM written` |
| Whole cron, synthetic 24-day station | [SYNTH] cron harness (scratch) | 989 cells compared, median -0.021 m; a planted 2-day-old `dem_change_ref_*` folder removed | not in the repo | - |

On the NUC after the pull, expect the change map to name the cells it rests on in its title,
grey for "not compared" and light grey for "compared, within the level of detection". If the
archive before the window is thin, the log says "No change map this run: no adequate
reference window" instead of drawing one.

### 2.4a How much the validation numbers and the change map's LoD are worth (text and json only)

**Claim.** The survey comparison now says how far its headline can be trusted, splits the
waterlines by the conditions that should move their error, and the change map's level of
detection can be checked for errors a day's crossings share. No figure, CSV, grid or default
number changes.

* `survey_compare.py`: an `INTERVAL` line under the `HEADLINE` and an `UNCERTAINTY` table:
  95% intervals of the median, mean and RMSE of DEM - survey (overall, per camera, per distance
  band) by a block bootstrap of stretches along the shore (along: across the survey's mean slope
  where compared, a plane fitted to the survey, not to the DEM under test), a stretch as long as
  the residuals' correlogram says they stay correlated (at least `--block-m`, 50 m), and the
  effective sample size. Fewer than 5 stretches: no interval, and how many independent stretches
  there are. If the intervals cannot be computed the comparison goes on without them (`INTERVAL :
  not computed (...)`, `intervals: null` in the json); the same holds for the strata.
* **For the station's surveys so far DEM - survey gets no interval.** The Jan and Mar 2025 lidars
  hold ~4 and ~3 independent stretches, the 2026-09-29 RTK shots one 50 m stretch. A percentile
  interval from resampling 2-4 blocks is the spread of 2-4 numbers (4 blocks give only 35 distinct
  resamples), so none is given, and the `INTERVAL` line says how many independent stretches the
  comparison holds instead. A t interval on so few is not given either: the count itself comes from
  a noisy correlogram of 160-250 cells. The waterlines' flood - ebb rests on 2 (Jan 2025) and 3
  (2026 RTK) camera-days that hold both stages: no interval either. A survey that runs further
  along the shore, or more camera-days on it, gets one.
* With `--contours`: `WATERLINES BY TIDE STAGE, WAVES AND RANGE`, one value per frame, by flood /
  ebb / slack (dz/dt beyond +/-0.1 m/h, as the DEM log's residual diagnostic), Hs thirds and range
  from the camera, with intervals from resampling camera-days. The timing test is flood - ebb
  WITHIN each camera-day that holds both stages (its median over those camera-days, with an
  interval from resampling them; pooled and per camera): a day's own error (its water level,
  pointing, a bad day) cancels in its difference. The flood and ebb rows pool different days and
  carry those days' errors; the daylight hours move by ~50 min of tide phase a day, so the stage
  mix changes from day to day, and the difference of the pooled rows is not a timing test. Highest
  - lowest Hs third (the setup error) is between days by construction (Hs hardly changes within a
  day): an error of whole days that falls on the big- or small-wave days reads the same way. The
  strata stay in `NAME_comparison.json`; survey_products.py's provenance.json does not copy them.
* `dem_change.py` reads each DEM's `<stem>_sigma.asc` and says so; it takes the file's SE only
  where that differs from the formula by more than the file's 4-decimal rounding (a file of
  another definition), so the default map is byte for byte the same as from the formula alone;
  `--day-block-lod` (report only) prints the LoD from the day-block SE of
  `dem_from_contours.py --day-block-se` (`<stem>_sigma_day.asc`).
* Labels: calibration targets that a calibration names in its notes are PARTLY-CIRCULAR (they were
  CIRCULAR, against the label's own definition and the GCP-day rule); a pointing "fitted to the
  Jan 2025 lidar" that names no file is unresolved (CIRCULAR as a rule), no longer "fitted to
  another survey" (a file name, a path or an underscored stem such as
  `2025005FA_Marconi_Mar_YSMP` still names a file: `names_file`); a provenance sentence (a
  history note, a `how`) naming the survey is a rule surveys.csv can overrule, a file a step used
  still a chain fact. The worst finding wins (`suggested_label`, the one rule `compare()` and
  the tests use). None of these changes a label of the station's real comparisons: the
  calibrations in `calibration/` carry no such notes, and on the NUC's provenance.json of
  2025-01-23 and 2025-03-06 the findings for the two lidars and the 2026 RTK are the same, line
  for line, before and after.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Figure, CSV and difference grid of a comparison, before and after | [REAL] Jan 2025 lidar, 2026-09-29 RTK, DEMs built here from the NUC's contour files | byte for byte the same (`cmp`); the txt only gains lines, the json keeps every key and value | run `survey_compare.py` of `42e3e86` and of this branch on the same inputs | `cmp` a rebuilt `compare/*_comparison.png` with the copy made before the pull |
| Jan 2025 lidar, DEM - survey | [REAL] | 163 cells over 179 m along the shore (across the survey's 1:9 slope: along 174 deg; a plane fitted to the DEM, flattened by c1's -1.8 m cells, gave 1:217); residual correlation +0.74 at 0-5 m, +0.56 at 20-40 m, -0.04 at 40-80 m: ~50 m, so ~4 independent stretches and no interval | `survey_compare.py` as in survey_products.py, on a DEM from the filtered rows | the `INTERVAL` line of `compare/2025-01-23_jan_lidar_comparison.txt` |
| Mar 2025 lidar, DEM - survey | [REAL] | 249 cells over 285 m (survey slope 1:17, along 164 deg); correlation +0.22 to +0.32 out to 40-80 m, -0.03 at 80-160 m: ~84 m, ~3 stretches, no interval (with 50 m stretches regardless of the correlation it gave median -0.29 m [-0.46, -0.17], too narrow) | as above | the same for 2025-03-06 |
| Jan 2025 waterlines by stage | [REAL] | flood -0.152 m (22 frames), ebb -1.704 m (9). The pooled rows differ by +1.55 m because 7 of the 9 ebb frames are from 2025-01-22, a bad day on both cameras (c1 -1.90 m, c2 -1.72 m that day): a day error, not timing, and the camera split does not remove it (c2's ebb frames are that day too). Within camera-days only 2 hold both stages: flood - ebb -0.028 m (c1 2025-01-22 -0.083 m, c2 2025-01-21 +0.027 m), no interval | as above | the `WATERLINES BY TIDE STAGE` block |
| 2026-09-29 RTK waterlines | [REAL] | 16 frames on 4 camera-days: no interval; flood - ebb within camera-days +0.009 m over the 3 camera-days that hold both stages (5 / 7 frames; c1 -0.09 m on 2, c2 +0.03 m on 1) | as above | - |
| Day-block SE, live window 26 Sep - 2 Oct 2026 | [REAL] | 946 cells of 2+ days: median 1.0 x the independent SE, p90 1.6 x, a tenth at 0 (days cancelling by chance; dem_change never takes it below the independent SE); 216 cells of one day have none | `dem_from_contours.py ... --day-block-se` | `DEM_DAY_BLOCK_LOD=1` in the cron for a few weeks; read the `DAY-BLOCK LEVEL OF DETECTION` block of the log |
| Change 28-30 Sep vs 1-2 Oct 2026 | [REAL] | 48 cells; the map's LoD median 0.154 m; day-block LoD on the 22 cells of 2+ days in both 0.142 m, 1.12 x the map's on those cells; 12 of their 14 significant cells stay significant; `_diff` / `_sig` byte for byte the same with and without `--day-block-lod` | `dem_change.py --a A --b B --day-block-lod` | as above |
| The statistics and labels by construction | [SYNTH] | resamples spelled out equal the fast ones to 1e-12; 20 blocks of shared errors give n_eff 20 of 300; the block interval holds the truth 94% of 150 simulations, the n-value one 46%; a planted 60 m error comes back as ~40 m of correlation; a planted 0.1 m timing error as flood - ebb +0.20 m [+0.20, +0.21]; with no timing error, a 0.02 m/day pointing drift while the daylight frames move from ebb to flood reads +0.07 m [+0.03, +0.11] from the pooled medians and -0.002 m [-0.004, +0.003] within camera-days; one crossing per day gives the independent SE exactly | `python3 test_validation_stats.py` | the same |

The intervals hold the errors that differ from one stretch of the shore (or one camera-day) to
the next. An error every cell shares (the GNSS-R datum, the setup coefficient, a camera's pointing
over the whole window) moves the median and not its interval: the intervals are a floor on the
uncertainty, not its whole.

### 2.5 GNSS-R record guard

**Claim.** `archive/gnssr_record_start.txt` ("YYYY-MM-DD N") now keeps N as the **most** days
with readings any accepted spline has had. A spline that starts more than a day later than
the record, or has lost more than 3 days against that best, is refused and the previous
products are kept. Deleting the file accepts a shortening made on purpose.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| 20 cases: header-only spline, missing spline, first run, slow loss (59 -> 56 accepted, -> 53 refused, -> 50 refused, back to 57 accepted), files written by the old version, shortening on purpose | [SYNTH] harness that runs the cron with every python3 call faked (scratch, not shipped) | 20 PASS, 0 FAIL on the final cron | not in the repo | `cat archive/gnssr_record_start.txt` before and after the first run: same start date, N equal or higher |
| QC spike test rewritten from O(n^2) to O(n log n) | [SYNTH] + [REAL] Aug-Sep 2026 spline with the Chatham gauge (commit `08a0cfc`) | identical flags, reasons and fit; a 4-year record ~4 s instead of ~17 s | - | `gnssr_qc_7day.png` looks as before |

The station's record started on 2026-07-09 when this was written (start file "2026-07-09 90").

### 2.6 Code health

| what | number | reproduce |
|---|---|---|
| Python 3.8 syntax of every `.py` changed since `af8e1bd` | vermin: minimum 3.8, no violations; `py_compile` passes on the station-floor venv | `pip install vermin && vermin -t=3.8- --no-tips $(git diff --name-only af8e1bd -- '*.py')` |
| Shell syntax | `bash -n` passes on the three `.sh` files (`waterline_timex_cron.sh`, `owg.sh`, `storm_watch.sh`) | `for f in *.sh; do bash -n "$f"; done` |
| Self-tests on three Python setups (section "How to read this file") | all pass, except `view_reproject.py` on the two 3.8 venvs (no scipy) | section 1 |
| Whole cron on the station-floor venv, synthetic station | rc 0 in 381 s, every processing stage rc 0 (the network fetch stubs exit 1 and station_status exits 2, as expected offline) | scratch harness |

### 2.7 Water-level timing (`TIMING_MODE`): the fix, switched OFF, and how to switch it on

**Claim.** A timex waterline is given the water level at its file-name epoch, the START of its
10-min exposure (`extract_elevation_contours.py`), while the detector blends 30% of the previous
saved frame (30 min older) into every line (`waterline_detector_v5.py`, `temporal_filter`). The
blend is recursive: the stored previous line is itself blended, so a line trails mid-exposure by
0, 9, 11.7, ... up to 12.9 min along a chain of frames. Net, a line is 4 to 7.9 min OLDER than the
level it is given: high on the flood, low on the ebb (review finding C-B1, reproduced twice). The fix
is three changes that work only together (any one alone leaves an error or makes it worse):

* the level, the waves and the stale-gap check at mid-exposure, the file-name epoch +
  `TIMEX_MID_OFFSET_S` (300 s) for a timex, + 0 s for a snap; `capture_time_utc` and
  `capture_epoch` stay the file-name time, so nothing that joins on them changes;
* the detector's blend off (a causal blend cannot be made lag-free);
* timex bias corrections re-derived with the blend off. The v6.8 values were fitted with the
  blend on, on 11 Sep 2026 frames that were all on the flood, and absorbed ~2.8 px (c1) / ~2.6 px
  (c2) of blend lag: with the blend off they would over-correct.

All three sit behind ONE switch, `TIMING_MODE` (`timex_timing.py`), and the default is NOT
changed:

| mode | level time | blend | timex bias | detections archived in |
|---|---|---|---|---|
| `legacy` (default) | file-name epoch | on | `calibration/timex_bias_legacy.json` (the built-in v6.8 values) | `archive/processed_timex` |
| `mid` | epoch + 300 s (timex), + 0 s (snap) | off | `calibration/timex_bias_mid.json`, written only by `recalibrate_timing.py` on the NUC | `archive/processed_timex_mid` |

The cron sets it in one line (`TIMING_MODE=legacy` in `waterline_timex_cron.sh`) and passes it to
the detector and the contour step together, and exports it. `process_historical.py` and
`process_chelsea.py` take `--timing-mode` (default: the `TIMING_MODE` environment variable, else
legacy) and pass the same mode to both steps. `detect_original_view.py` is not edited (it is one of
the modules the GCP-free pre-registration pins by sha256, `survey_products.py` `GCPFREE_PINS`): its
detector and contour step are subprocesses that inherit the environment, so both read the same
`TIMING_MODE`; `survey_products.py` passes the environment on to it and makes a mode other than
legacy part of the detection's signature. A mid detection CSV says so on every row
(`Timing_Mode`), and the contour step gives a line a level only in the mode it was detected in:
a blended line given a mid-exposure level is 11.5 min behind it, worse than either mode, so such
files are left out with a WARNING and counted. A mid detector run without its timex bias file is
refused. A DEM built from mid contours records it in `<stem>_info.json` (`water_level_timing`) and
WARNs on a mix; a legacy DEM's log and info.json are as before. `TIMEX_MID_OFFSET_S` is the one
definition of the 300 s: `runup_from_timestack.py`, `timestack_wave_period.py`,
`relabel_manifests.py` and `reaim_figure.py` read it and keep their 300.0 s.

After the pull, in legacy: the scripts of a survey-date build's detection step changed
(`waterline_detector_v5.py`, `extract_elevation_contours.py`, the new `timex_timing.py`), so its
next build reruns the detection and everything after it once. In
legacy the detector, contour and DEM steps give byte-identical files (`test_timing_mode.py`), so
those builds and the cron's products come out as before; a whole survey-date build was not
re-run here to compare.

No plot changes format. After a switch to mid the numbers drawn change (the per-frame
`tide_elevation_navd88` by up to about +/-0.05 m at peak rates, the DEM and map elevations by a few
cm), nothing else.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Legacy is the code without the switch, bit for bit | [SYNTH] test (8 synthetic photos; 43 detection files; a 5-day ground file) | detector: 16/16 CSVs and overlays byte-identical to the code without the switch (this checkout with the changes of the commit that brought the switch in taken out by `git merge-file`: the switch commit on its own line, else the merge that joined it, against its first parent; so a fix merged after it is on both sides; on its branch, `--before 42e3e86`), also with `TIMING_MODE=legacy`, `--timing-mode legacy`, no calibration folder (the built-in values) and an unreadable legacy file (a WARNING, the built-in values); contour file byte-identical; DEM grids, `_sigma.asc`, `_info.json` and log byte-identical | `python3 test_timing_mode.py` | after the pull the cron's products are as before (section 1) |
| `timex_bias_legacy.json` is the built-in v6.8 timex bias | [SYNTH] test | every float equal (c1 constant -11.03 px; c2's 10 points, the last three -17.22) | same | - |
| Mid does all three, together | [SYNTH] test | detector: blend off, the mid file's corrections, `Timing_Mode=mid` on every row; refused without its file (unless that camera's bias is off, as in `detect_original_view.py`); contour step: level, waves and stale-gap check at +300 s (timex) / +0 s (snap), capture time unchanged, `level_time_offset_s` last; the other mode's detections left out, both ways | same | - |
| The pass rule finds a planted lag | [SYNTH] test: synthetic lines shaped like a real 11 Sep 2026 hand-clicked line, georectified with the real CACO05 calibration, 4 days, a 7.9 min lag planted in the legacy lines and none in the mid ones | legacy lag 5.6 (c1) / 6.7 (c2) min, flood minus ebb +0.083 / +0.099 m; mid 0.1 / 0.8 min, +0.010 / +0.024 m: PASS | same | `recalibrate_timing.py --steps compare` |
| The derive step's rules give back the v6.8 corrections from the v6.8 numbers | [SYNTH] test | c1 spread/SEM 2.7: constant -11.03; c2 spread/SEM 12.0: the 10-point curve, its far two segments clamped to -17.22 | same | `--steps derive` prints control (blend on) beside the v6.8 values |
| Size of the error today | [SCRATCH] the review's reproduction: the real `process_image` chain and contour step, a harmonic tide fitted to the real Marconi ADCP, 29 Sep - 5 Oct 2026, 322 daylight frames | live: c1 -0.065 m + 6.46 min x dz/dt, c2 -0.098 m + 6.46 min x dz/dt (flood -0.007 / -0.040 m, ebb -0.117 / -0.150 m); blend off alone: -0.070 m - 5.00 min x dz/dt; level at epoch + 300 s alone: +11.45 min x dz/dt (worse); all three: RMS 3 mm, largest 5 mm (the linear interpolation of the 30-min spline) | not in the repository | `--steps compare` |
| Blend lag in the v6.8 timex bias | [SCRATCH] same reproduction, the real 11 Sep ground-truth rows | -2.78 px of c1's -11.03 px; -2.58 px of c2's mean -8.41 px | not in the repository | `--steps derive`: "blend lag the v6.8 values absorbed" |
| What reaches the DEM | [SCRATCH] the real IO and EO at the ground-truth pixels (beta 0.106) | share of a level error: c1 0.62, c2 0.26; on switching, c1 cells rise ~+0.04 m on average (to ~+0.07 m where built on the ebb), c2 ~+0.02 m | not in the repository | `--steps compare`: "DEM: mid minus legacy" |

**Not known yet, and what the NUC must confirm.** The 10-min exposure and "the name is the start"
are the repository's assumption (the four scripts above, the :00/:30 names, 1200-row 2 Hz
timestacks), not read off the arguseyes collection settings. If the exposure is not 600 s named by
its start, `TIMEX_MID_OFFSET_S` in `timex_timing.py` is the one number to change (half the
exposure; -300 if the name were the END of a 10-min exposure).

**On the NUC, step by step.** Nothing below changes a station product until step 6. Each step
prints what it found; `recalibrate_timing.py` writes into `timing_recalibration/` (its work
folder), `calibration/timex_bias_mid.json` (derive) and `archive/processed_timex_mid` (backfill),
never `calibration/timex_bias_legacy.json`. It runs at lower priority (`--nice 10`), and its
detections take the detector's rate per photo (printed as it goes), twice for compare.

```
cd /mnt/I2Rgus_Data/waterline
python3 test_timing_mode.py                      # ends "all timing-mode tests passed"
```

On an integrated tree the "without the switch" code is built from git (the test's first lines say
from which commit). Where it cannot be built exactly (a later change on the switch's own lines, or a
squash: the commit that added `timex_timing.py` then carries other branches' changes), a difference
is a SKIP that names the command to decide it: `python3 test_timing_mode.py --before REF`, REF a
commit with every change of the tree but the switch's (after a merge, the merge's first parent). The
branch-level proof is `python3 test_timing_mode.py --before 42e3e86` on `deep/cam-timing`; merge the
branch with a merge commit (not a squash) to keep the default check exact. A copy of the scripts
elsewhere (a mirror) needs `timex_timing.py`, `calibration/timex_bias_legacy.json`,
`calibration/README.md`, `recalibrate_timing.py` and `test_timing_mode.py` beside them: the detector,
the contour step, `process_chelsea.py` and `process_historical.py` import `timex_timing.py`.

1. **The exposure.** `python3 recalibrate_timing.py --steps exposure` reads when the newest
   archived timex were written (their modification time, kept by the cron's `cp -p`, minus the time
   in their names) and how long the c2 timestacks last (rows at 2 Hz). Expect `EXPOSURE:
   CONSISTENT`: written ~600-700 s after their names, stacks 600 s. A collection named by its START
   can only be written after it ends, so files written sooner than 600 s after their names give
   `MISMATCH` (exit 4), and the later steps refuse to run until the constant is right
   (`--ignore-exposure` overrides). The same by hand, and in the collection settings:

   ```
   for f in $(ls archive/images_timex/*.c2.timex.jpg | tail -5); do
       e=$(basename "$f" | cut -d. -f1); echo "$(basename "$f"): written $(( $(stat -c %Y "$f") - e )) s after its name"
   done
   ```

   The write-time test cannot tell a 10-min exposure from a shorter one written late, and the
   timestacks are their own collection: read the timex's collection length once in the arguseyes
   collection settings (under `/home/argus_user/arguseyes/`). A different exposure means changing
   `TIMEX_MID_OFFSET_S`, which also moves the time `runup_from_timestack.py`,
   `timestack_wave_period.py`, `relabel_manifests.py` and `reaim_figure.py` take their levels and
   waves at (they assume the same collection), and the 300 s that `test_timing_mode.py` pins.

2. **Ground truth (optional).** `derive` uses every `ground_truth/*.timex.csv` whose photo it can
   find (`--image-dirs`; by default `archive/images_timex`, `input`, `input_timex` and
   `/mnt/I2Rgus_Data/ImageProducts`), at least 6 per camera (`--min-frames`). With the blend off
   the fit compares a detection with the hand-clicked line ON THE SAME PHOTO, so the tide's stage
   no longer enters it; more frames and more days still make it sturdier (v6.8 had one day, 12 c1
   and 13 c2 frames). `collect_all_ground_truth.py --filter <epoch prefix>` adds some, ideally on
   an ebb.

3. **Derive.** `python3 recalibrate_timing.py --steps derive` detects the ground-truth photos twice
   with the bias off, blend ON (the CONTROL, as when the v6.8 values were fitted) and blend OFF,
   runs `derive_bias_correction.py --suffix .timex. --uncorrected` on both, and writes the blend-off
   result to `calibration/timex_bias_mid.json` by the v6.8 rules (a constant unless spread/SEM > 3;
   a curve's segments beyond x = 0.8, the detector's far field, take the value of the outermost
   segment at x <= 0.8, as v6.8; nothing at x <= 0.8 is clamped, whatever its scatter). A table those
   rules cannot settle (a segment at x <= 0.8 that too few frames reach, another segmentation) writes
   nothing and stops with exit 5: read the table, click more ground truth, or set the points by hand. Read its table: mid minus
   control is the blend lag the v6.8 values absorbed (expect about +2.8 px c1, +2.6 px c2); control
   minus the v6.8 values says whether the old fit is reproducible (a NOTE above 3 px: the detector
   or the ground truth changed since; mid is still a like-for-like fit). `--dry-run` writes
   nothing. Keep the file with the station's other calibrations (a previous one is kept as `.bak`).

4. **Compare.** `python3 recalibrate_timing.py --steps compare --start-date 2026-09-29 --end-date
   2026-10-05 --fit-setup` (any window of `archive/images_timex`; a week of mixed waves is best)
   detects the window in BOTH modes and runs each through the cron's own chain, with the cron's
   settings read from `waterline_timex_cron.sh` (contours with GNSS-R QC, waves and setup C, the
   consistency filter, georectify, the DEM with `--max-hs`, `--max-day-offset`). Then, per camera,
   the DEM's residual diagnostic (`dem_from_contours.py`, `diagnostics.residuals`: each frame's
   median offset from the other frames' cell medians against dz/dt) for legacy and mid, the
   verdict, and mid minus legacy over the shared DEM cells. **The pass rule:** a camera PASSes when,
   from legacy to mid, BOTH the |slope| of the residual on dz/dt AND |flood - ebb| (the median
   residual of frames with dz/dt above +0.1 m/h minus that below -0.1 m/h) shrink; overall PASS when
   every camera that could be judged passes (exit 0; FAIL exit 2; NOT JUDGED, too few flood or ebb
   frames, exit 3: take a longer window). The slope and the contrast are blind to a wrong offset or
   shape in the mid bias file, so each camera's DEM is also built alone in both modes, and a camera
   FAILs when its median mid minus legacy is more than 0.1 m from what the fix predicts (c1 +0.04 m,
   c2 +0.02 m); without such a DEM in both modes it is not judged. Expected if the timing error is real: legacy lag about +4
   to +8 min with flood above ebb, mid near 0. The minutes are indicative (a planted 6 min comes back
   as 5.5-8 min); the sign, the contrast and which mode is smaller are the test. The report is in
   `timing_recalibration/compare/<window>/report.txt` and `.json`.

5. **Backfill** (after a PASS). `python3 recalibrate_timing.py --steps backfill` re-detects every
   photo of `archive/images_timex` in mode mid into `archive/processed_timex_mid`, one UTC day at a
   time, never overwriting a file there; a stopped run resumes (days done are listed in
   `timing_recalibration/backfill/done_days.txt`; today's UTC day is never listed, as the cron is
   still adding its photos). Hours for a few months of photos. Run it again right before step 6, so
   the days since the first run are in `archive/processed_timex_mid` too.

6. **Switch.** In `waterline_timex_cron.sh` change `TIMING_MODE=legacy` to `TIMING_MODE=mid`. The
   next run logs `timing mode: mid (...)` and WARNs while `archive/processed_timex_mid` holds fewer
   than 90% of the legacy archive's detections (the backfill not finished). The 7-day DEM's
   `_info.json` then has `water_level_timing` (`+300 s`, not mixed), and its residual diagnostic
   should show a slope near 0. Survey-date builds follow with `TIMING_MODE=mid python3
   survey_products.py ...`, historical runs with `--timing-mode mid`.

7. **Setup C.** C = 0.037 was fitted on legacy lines and may have absorbed a little of their timing
   error (~0.004-0.008, review C-B1). `--fit-setup` in step 4 prints the refit for both modes on
   contours built with C = 0. Change `SETUP_COEF` (and its copies, section 4.1) only by the rule
   of section 4.1: when it holds over several weeks of different waves.

8. **Going back.** `TIMING_MODE=legacy` again. The legacy archive was never changed, but while the
   cron ran in mid it archived only mid detections (`ImageProducts` is cleared daily): re-detect the
   photos of that period from `archive/images_timex` in legacy into `archive/processed_timex`, or
   the legacy maps and DEMs have a gap there.

**If compare FAILs.** Keep `TIMING_MODE=legacy`. Look at: the exposure (step 1: a wrong
`TIMEX_MID_OFFSET_S` moves the mid lines' level by that error x dz/dt); the mid file's table (a
camera whose fit rests on few frames); whether legacy showed a lag at all (a legacy slope near 0 with
no flood/ebb contrast means the timing error is not what moves the residuals of that window: try
another window before concluding).

**Not every flood/ebb difference is timing.** On a falling tide the beach's water table lags the
sea and seeps out on the beach face above the waterline, a seepage face (Turner 1993; Vousdoukas
2014). It can put an ebb line landward of still water, where the sand is higher than the level the
line is given: low on the ebb, the same sign as the timing error. It is the same in both modes, so
it does not decide the comparison (what mid removes is the timing), but it can be what is left in
mid. A flood/ebb contrast left in mid is therefore no reason to change `TIMEX_MID_OFFSET_S` to null
it: only the exposure (step 1) changes that constant.
### 2.8 The loess DEM and its prediction error (opt-in, not in the cron: `--loess`, `--dem-loess`)

**Claim.** `dem_from_contours.py --loess` (and `survey_products.py --dem-loess`) also writes
`<stem>_loess.asc`, the DEM's points interpolated by scale-controlled quadratic loess (Plant,
Holland & Puleo 2002; half-widths 20 m alongshore x 5 m cross-shore), and its prediction error
`<stem>_loess_err.asc` (with `_loess_nmse` and `_loess_skill`; GeoTIFFs in the survey products).
Off by default: the cron and the survey products do not ask for it, and without it every grid,
`_info.json`, page and command is what it was. No figure draws it. `err` is the random error of
the smoothed surface; it leaves out what the frames share (datum, setup, pointing, detector).

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Default unchanged | [REAL] 2026-09-29 survey-date lines (26 Sep - 2 Oct, the dem step's settings) | `_dem/_spread/_count/_sigma.asc` and `_info.json` byte-identical to `42e3e86`'s; with `--loess` the same grids and the same `_info.json` but its `loess` key | `python3 dem_from_contours.py <ground.csv> x --start-date 2026-09-26 --end-date 2026-10-02 --max-hs 1.5 --max-day-offset 0.15 --anchor-date 2026-09-29 --no-plot [--loess]` | `cmp` the grids of a build with and without `--loess` |
| A known surface recovered within its error bars | [SYNTH] curved profile + alongshore wave, a 0.04 m level error per frame, 0.3 m detection scatter, 4 seeds | bias -0.002 to +0.012 m, RMS 0.013-0.018 m; truth within err 59-76%, within 2 err 97-100% | `python3 test_dem_loess.py` | same |
| err the size of the error it predicts | [SYNTH] the same 30 lines 20 times over, only a 0.04 m level error per frame | RMS error / RMS err per cell median 0.94; truth within err 70%, within 2 err 92% (the n/(n - 6) of an unweighted fit put err ~2 x too high here) | same | same |
| The error grows away from the data | [SYNTH] a gap between the lines; the lowest line | into the gap nmse 0.13 -> 0.90 -> 9.8 (among the lines 0.08), its middle nodata; beyond the lowest line nodata (with extrapolation on, tests only: err 0.007 -> 0.016 -> 0.12 m over 4 m) | same | same |
| The DEM page is not touched | [SYNTH] | the page with `--loess` is the same to the pixel | same | - |
| err against a survey | [REAL] NUC survey-date lines (copies of 15 Oct 2026) vs the 2025 lidar, median offset removed | Mar 2025 (c2): NMAD 0.137 m vs median err 0.038 m (3.6 x), 47% within 2 err; Jan 2025 (c2 alone, `--camera c2`: c1's lines in those builds sit ~1.8 m below the lidar): 0.123 vs 0.024 m (5.2 x), 33%. The binned DEM's `_sigma.asc` on the same builds: 6.2 x and 4.1 x | `python3 dem_loess.py evaluate <stem> <lidar.tif>` on builds made with `--loess` | `python3 survey_products.py --date 2025-03-06 --steps dem --dem-loess`, then `python3 dem_loess.py evaluate <root>/2025-03-06/dem/2025-03-06 <the Mar 2025 lidar .tif> --json loess_check.json` (and 2025-01-23 with the Jan lidar). Read "NMAD / median err" and the shares by nmse |

What would make `err` more than a floor: the frames' shared errors (setup per day, pointing,
detection offset) as terms of their own; until then read it as the interpolation's part of the
error, the cells' relative quality, and where the lines are too far apart (nmse).

---

### 2.9 Partial waterlines (detector v6.11: `PARTIAL_MIN_FRACTION`, `--partial-min-coverage`)

**Claim.** A frame with fewer than 60% of its columns carrying signal was always discarded. After
the 20-24 Oct 2026 storm, c2's far field stayed hazy for a week while the near field was clear
(median frame sharpness 29-88, as on any clear day): the station saved 1-6 of its 31 c2 photos a day
on 25-31 Oct, 27 in all, against 18 on the clear 18 Oct (its archive, one CSV per photo; the cron
log's 1-12 and 24-36 "saved" count some photos twice, as the cron detects a photo again on later
runs). Such a frame is now saved as a PARTIAL line when its clear run from the near edge (column 0,
the left edge, which the detector calls near; starting within 49 columns of it) covers 30% of the
columns, inside `--column-limits`: the hazy far end is dropped. The run is at least 10% of the
columns and never spans a gap of more than 49 columns (2% of c2's width); within that, it is a
stretch whose every part starting at either end is more than 80% clear, and that no longer such
stretch contains (the maximal scoring segments of Ruzzo & Tompa 1999, +0.2 per clear column and -0.8
per other), so a dropout is bridged (still no-signal) only when the clear columns either side
outweigh it, and the haze's chance clear columns neither carry the run into the haze nor sink it.
Its flat end is cut (`flat_end`): from the far end back, every 61 columns at once more level than
0.05 px per column, with the line on a local energy maximum in under 85% of them and of mean peak
sharpness under 0.03 (relative to the frame's sharpest column), where the solver, past its last clear
edge, holds its row on no edge or a faint level streak; then 12 columns where it meets the haze. A
level stretch whose row sits on a peak nearly everywhere is never cut, however faint. Only those columns are flagged `Has_Signal`, and
the CSV gains a last column `Partial_Line` = 1, so the extractor, the maps and the DEM use the clear
stretch. The extractor judges a CSV marked `Partial_Line` by `--partial-min-coverage` (0.25, never
more than `--min-coverage`) and every other frame by `--min-coverage` (0.50) as before, however few
of its columns carry signal (a line detected with a lower `--min-signal-fraction`, or cut by
`--column-limits`, is a whole line). Every frame saved before is untouched; a partial line never
seeds the next frame's temporal blend; `--partial-min-fraction 0` turns partial lines off.
`batch_bias_analysis.py` skips partial lines and `sweep_profile_scale.py` does not score them (both
score every row, and theirs are haze where `Has_Signal` = 0); `compare_to_ground_truth.py` and
`bias_analysis.py` warn on one. Checked on the station's c2 frames of 18, 22 and 25-31 Oct 2026 (below:
25-31 Oct 27 -> 45 photos, none of the station's lost, the flat ends gone), and on c1's for the
same days (69 -> 70, none lost); not yet on a second hazy spell (`waterline_consistency.py`'s report
on the next one).

**Where it can go wrong.** The solver's line may start and end anywhere, so where it ends beside a
stronger edge (swash, a wet/dry sand line) that edge can take it, and the confidence there is as high
as on the waterline: v6.10 already does this at the frame's own edges (below). A partial line moves
one of those free ends to where the haze begins -- at the far end or the near end alike; neither is
safer. Partial lines take only the run from the near edge because the late-Oct 2026 haze lay at the
far end, which is what this change was asked to keep; a first version that also kept runs beyond
near or middle haze, and retried whole frames failing the confidence gate, saved a synthetic frame
v6.10 discarded with 205 of 408 columns 80 px off. A synthetic waterline with a ridge 1.3 times as
strong 80 px off beside the end of the clear stretch, by where the haze is (columns flagged / of
them more than 15 px off; the 8-column limits of the first real-frame run):

| haze | v6.10 | v6.11 |
|---|---|---|
| none, the ridge in the middle | saved 600 / 0 | the same |
| none, the ridge running to the far edge | saved 600 / 306 | the same |
| far 30% / 40% | saved 420 / 225, 360 / 205 | the same |
| far 50%, the ridge 80 px above | discarded (no signal) | partial 288 / 174 |
| far 50%, a ridge 1.05 times as strong 60 px off | discarded (no signal) | partial 288 / 0 |
| near 30% / 50% | discarded | discarded |

So a partial line fails as a whole line already fails at the frame's edges, no other way. On the
real frames below no line was taken by another edge for its length; a milder failure showed instead,
the flat end: past its last clear edge the solver held a level line, on a local energy maximum in
only 12-73% of its columns (a faint level streak in the swash band, or none) and faint (sharpness
0.00-0.02), tens of pixels above the sand edge, in columns that still passed the signal test and the
extractor's straightness test. `flat_end` cuts it; its three thresholds were set on those same
lines (the others' tenths: sloping 0.11 px per column at least, on a peak in 82-100%), so the rerun
with it is their check. A first form (level and mean sharpness only) was found by a review to cut a
level stretch of real waterline on a faint edge, depending on how sharp the line was elsewhere in
the frame; the on-a-peak share, which does not depend on the rest of the frame, stops that.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Whole frames unchanged | [SYNTH] signal in every column; 85% clear; whole -> partial -> whole with the temporal blend on | the CSV the same to the byte as the v6.10 detector's (from git, `fd7d021`), and the third frame of the sequence too (v6.10 discarded the second); the blend state after the partial line is the first frame's | `python3 test_partial_lines.py` | same |
| The far half hazy kept as a partial line | [SYNTH] far half flat haze | discarded with partial lines off; saved with them on, only the near half flagged, marked `Partial_Line`, rows within 1.5 px of the true line, cut 12 columns from the haze, the overlay drawing only the kept stretch | same | the rerun below |
| Near or middle haze not | [SYNTH] near half; near 35%; clear near third and far sixth; the review's ridge case | discarded (no signal); discarded for confidence, not retried; only the near run kept; not saved | same | the rerun below |
| The thresholds at their edges | [SYNTH] the module's defaults | a 9.9% run left out, 10% kept; a 49-column dropout bridged, 50 not; a run starting at column 49 taken as the near run, at 50 not; 28% kept discarded, 31.3% saved; a flat end 0.04 px per column level cut, 0.06 not; on a peak in 80% of its columns cut, 90% not; mean sharpness 0.025 cut, 0.035 not | same | - |
| The flat end | [SYNTH] a line level, on a peak in about 30% of its columns and faint for its last 200 of 700 kept columns; level on a clear edge, and on a faint but real one (on a peak everywhere, sharpness 0.02); off any peak but sloping; a few sharp columns or a 3 px step in its last 61 columns; in the detector, from column 200, 150 and 240 of a 288-column run; the near 49 / 50 columns hazy | cut back to where it levels (within 20 columns), exactly 12 more; not cut; not cut; not cut; still cut; cut, none of it kept, saved, logged; under 30% left, discarded saying so; 48 columns after a sharp line left to the 12-column cut (the one window over it holds 13 columns of that line), at c2's sharpness cut at most 20 columns into the line; saved from column 49, discarded | same | the rerun below |
| The haze's chance clear columns | [SYNTH] a 40% clear run (2448 columns) with 12%, 25% or 50% of the haze's columns clear at random (400 frames each), or every 4th / 10th | no hazy column flagged at 12% and 25% (at most 1% of frames at 50%); half the 12 cut columns kept in under 1% (10% at 50%); every 4th: the run kept, not lost. The first cut of v6.11 (plain bridging) flagged hazy columns in 21% of frames at 12% and lost the every-4th frame | same | - |
| `--column-limits` | [SYNTH] the near half clear, limits 0.5-1, 0.4-1, 0-0.6, 0.1-1 | discarded, discarded (8% inside), partial, partial, every flagged column inside the limits | same | - |
| Scattered clear bits are not a line | [SYNTH] 40% of columns in 40-column bits; a comb of single columns | discarded ("clear run from the near edge covers ..."); clear_runs keeps nothing | same | - |
| The extractor's floors | [SYNTH] 100%, 62%, 40% and 27% lines (300 columns); unmarked 27% and 59% lines | 40% partial used, 27% (22.7% after the fragment trim) not; whole lines judged by `--min-coverage` whatever their share (the unmarked 27%, 23% after the trim, used at 0.15; the 59% dropped at 0.50); `--min-coverage 0` turns every floor off; the log's partial count is of the frames left after the tide-agreement filter | same | - |
| Ground-truth tools | [SYNTH] a whole and a partial detection with their ground truth | `batch_bias_analysis.py` scores the whole one and lists the partial one as skipped; `sweep_profile_scale.py` scores the whole one only; `compare_to_ground_truth.py` and `bias_analysis.py` warn on the partial one only | same | - |
| The tests catch the faults | 40 faults put in by hand (the blend state, the overlay, the limits, the marker, the floors, the count, the log, the version, the run finder's gap, run length, ties, trim and near edge, the 30%, the ground-truth tools, the flat-end cut, its three thresholds, its AND, its walk and its 12-column cut in flat_end and in process_image, the 49-column limit and process_image's allowance, the confidence) | 39 fail the suite. Not: a partial line's confidence judged over all its columns instead of the kept ones -- on these frames the two agree to within 0.003 (the far haze takes the clear stretch's lead), so the stricter kept-column gate is kept without a frame that tells them apart | - | - |
| Real frames, 8-column limits | [REAL] c2's 279 photos of 18 Oct (clear), 22 Oct (fog) and 25-31 Oct 2026, rerun in a scratch folder | every photo the station saved (its archive) saved again and no whole line added; 6 partial lines (27, 30, 31 Oct): 25-31 Oct 27 -> 33; on their photos all six on the sand/water boundary; none on 18 or 22 Oct; of the 119 weak-signal frames 25-31 Oct, 88 had no clear run from the near edge (most under 25% signal, scattered: fog, rain, low light) and 31 a near run under 30%, often split by a dropout of more than 8 columns | - | done, 2 Nov 2026 |
| Real frames, 49-column limits | [REAL] those frames' 143 weak-signal ones, rerun | 13 more partial lines (25-31 Oct 33 -> 46), none on 18 or 22 Oct; on their photos 4 (25 Oct 17:00, 26 Oct 12:30, 13:00, 14:00) ended level for their last 10-20%: slope 0.03 px per column at most and mean peak sharpness 0.00-0.02 in those tenths, against 0.11 at least on the other lines' last two tenths but for 26 Oct 15:00's last tenth, level at sharpness 0.04 (not cut at 0.03); the extractor kept 70-96% of those last quarters | - | done, 2 Nov 2026 |
| Real frames, with the flat-end cut | [REAL] the 279 photos again, this code (2 Nov 2026) | every photo the station saved saved again, no whole line added; 18 partial lines, 25-31 Oct 27 -> 45 photos (+67%), none on 18 or 22 Oct; the flat ends gone: on the full-resolution crops of the 6 flattest ends the kept line stops where it stops sloping (two keep a level tip of about 30-45 columns, under the 61-column window), every tenth of every line sloping 0.09-0.61 px per column; all 18 used by the contour step, 91-97% of each last quarter kept, on the sand/water boundary by eye. One line kept at the 8-column limits (31 Oct 16:30, 31%) is not saved now: its run from the near edge, bridged to about 50% at 49 columns, keeps 28.5% after a 520-column flat end is cut (the detector's log), under the 30% | - | done, 2 Nov 2026; then `waterline_consistency.py`'s report on the next hazy spell |
| Real frames, c1 | [REAL] c1's 279 photos of the same days, this code (3 Nov 2026) | every photo the station saved saved again, no whole line added; 1 partial line (31 Oct 19:30, 34% kept, used): 25-31 Oct 69 -> 70. c1's 70 weak-signal frames that week had their clear columns in patches across the frame: none with a clear run of 30% from either edge (from column 0 17% at most, from the last column 12%, anywhere 35%), so a partial line from the other edge would gain nothing. The one c1 line runs nearly level in the photo (5 of its 10 tenths 0.05 px per column or less) and on a local energy maximum in 86-100% of each tenth's columns: the on-a-peak condition is what keeps the flat-end cut off a level waterline | - | done, 3 Nov 2026 |

### 2.10 Storm watch (daily, its own crontab line, opt-in until `storm_watch.sh --install-cron`: `storm_watch.py`)

**Claim.** Once a day (07:50 on the NUC's clock) `storm_watch.py` reads the forecast for Marconi Beach
(NWS alerts for ANZ254 and MAZ022, the NWS grid's wind and waves, Open-Meteo marine and wind, the
GFS-Wave 44008 bulletin) and, when the rule below is met within 96 h, opens an EVENT: a pre-storm DEM from
the calm days before, a heads-up email (for planning a GPS or drone survey), the storm followed on the
observed waves, post-storm DEMs from post-storm days only (a first one from 3 usable days, then a 7-day
one) and the change, pre against post, by email. A source that fails is unavailable for that run: it
never triggers and never crashes the job (exit 0, the run line says which). A storm the forecast missed
is opened from the observed waves and its pre DEM built after the fact from the saved waterline points.
Every DEM is built with exactly the cron's 7-day window-DEM method and options (`dem_from_contours.py`,
read from the cron's `DEM_*` lines at run time, never copied), over explicit UTC date windows that leave
the storm dates out; the change is `dem_change.py --a/--b` with the pre DEM rebuilt from the current
ground file like for like. **INTERTIDAL ONLY**: the camera DEM covers the beach between the low and high
waterlines (about -0.8 to +1.0 m NAVD88 on a 7-day DEM); dune and bluff change are not seen, and every
email says so. Nothing in the cron changes; the job writes only under `archive/storm_watch/` and `logs/`,
plus `archive/waves_44008.csv` (`fetch_buoy_waves.py`, the file owg.sh keeps) when that archive is over 6 h
old, and then only while it holds owg.sh's lock.

* **Trigger** (offshore Hs, deep water; settings in `storm_watch_settings.conf.example`): (a) Hs >= 3.5 m
  from 0-160 deg for >= 3 h on either Open-Meteo point (offshore Marconi 41.90N 69.80W, the 44008
  position), else the GFS-Wave 44008 bulletin, else the NWS grid waves; (b) a strong NWS warning (High
  Surf, Coastal Flood, Storm Surge, Storm, Hurricane Force Wind, Hurricane, Tropical Storm); (c) Hs >= 3.0
  m with a support alert (Gale Warning, High Surf / Coastal Flood Advisory, Coastal Flood Watch, ...);
  (d) Hs >= 3.0 m at a peak period >= 12 s (mean period >= 10 s on Open-Meteo, whose `wave_period` is a
  mean); (e) only without any wave forecast: NE-E wind of gale force for 6 h. A source with an implausible
  value (Hs over 20 m, a bulletin row whose total height does not match its partitions) is unusable for
  the run. Days 5-10 are an outlook in the email, never a trigger.
* **Observed waves** (Marconi currency: `hs_best` of `archive/waves_marconi.csv` from its blend/buoy rows,
  else 44013 converted, else 44008 x 0.83; camera-only rows count only in the calm test, as the larger of
  the two, and never open or confirm). A storm segment is the run of hours above 1.5 m (the cron's
  `DEM_MAX_HS`) ending at the first of 24 calm hours with >= 20 values (a missing hour is never calm).
  Confirm 2.5 m (or 44008 >= 3.0 m for 2 h in the sector); open a missed storm at a 3.0 m peak with 2 h >=
  2.5 m (or 44008 >= 3.5 m for 2 h).
* **Windows** (UTC dates, as `dem_from_contours.py` filters them): pre = the 7 dates before the onset date
  (extended back to 14 while fewer than 3 dates are usable: a camera with >= 4 frames passing `--max-hs`;
  started after a wave event inside it when 3 usable dates remain, else flagged); storm dates = the onset
  date to the date before the first post date, which is the end's date when no ground frame of that date
  is earlier than the end; post3 = from the first post date to its 3rd usable date; post7 = 7 dates. A wave
  event inside the post window (peak >= 2.0 m, >= 24 rough hours, or a confirming storm) cuts it; with
  fewer than 3 usable dates before it the two storms are MERGED into one compound event. A date is built
  only once the ground file covers it (GNSS-R runs ~2 days behind) and the wave record has >= 20 h on it
  (waited for 3 days, then built with a flag). A forecast event's planned pre window ends before a wave
  event that starts from 48 h before its forecast onset and starts after one lying earlier in it (a short
  blip above 1.5 m that cuts nothing changes nothing); the provisional pre DEM sent with the heads-up is the
  7 dates up to the ground file's last complete date, only after any storm or wave event that came before
  this one (none until the ground file has 3 usable dates after it: never the beach before the storm
  before); a thin window is extended back, but never past the storm before or into a wave event.
* **Events.** A trigger belongs to an open event when its onset is within 72 h of that event's (forecast or
  observed) end; to a storm still going on only when its onset is by now + 24 h (a later onset is a storm
  of its own: its own watch event and heads-up, the storm before named). A forecast storm whose waves never
  reach the confirm level is a FALSE ALARM (its planned pre DEM is kept as a calm-days DEM); one whose
  waves came as part of another event's storm is closed MERGED into it, with a short email; one whose
  window has buoy-based waves on < 50 % of its hours (camera-only hours do not count) is UNVERIFIED. A storm
  the forecast missed opens its own event at once, also inside another event's post window while that
  window's cut is pending (merged into it later when fewer than 3 usable dates lie between). Given up: no
  end 14 days after the peak (a note after 7), a date the ground file has not completed 21 days on (a note
  after 7), a forecast onset still receding after 10 days (a false alarm).
* **Locks.** The cron's lock (`.timex_cron.lock`) is held only for the one pass that copies the dates
  needed into `archive/storm_watch/work/`, never when a cron run starts within 15 min; owg.sh's lock only
  while the waves are read, and released first (the cron takes its own lock before owg.sh's). A ground file
  that looks cut or half-written (short last line, a camera gone, frames on read dates down > 20 %, the
  cron's last run unfinished, or its main chain's "ERROR: georectification failed"; the model-only
  series' WARNING does not count, it does not write the ground file) is not used that run (accepted after 3
  runs in a row: a reprocessing). The 44008 archive is fetched only while owg.sh's lock is held.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| Observed rules, day by day, on a whole winter | [REAL] ADCP 9 Dec 2024 - 10 Mar 2025 (`sig1000_waves_ALL.csv`) as `waves_marconi.csv`; [SYNTH] ground: 1 frame per hour per camera at 13-20 UTC, coverage = run date - 2 | the table below: 4 events, all closed complete by 26 Feb, and the 16 Feb storm's own event (2025-02-16_obs: opened on the 02-17 run, closed as merged into 2025-02-12_obs on 02-18); no event for 20 Jan (2.87 m, one hour at 2.5 m); no event's own storm listed as a wave event in its windows; again with 4 missed run days: the same windows | `python3 test_storm_watch.py` (T7) | same |
| The wave rule on the ADCP as a perfect forecast (ADCP / 0.83) | [REAL] the same record | of the 5 storms that open an event: 3.5 m for >= 6 h catches 1, >= 3 h 3, >= 1 h 5; 3.0 m for >= 3 h 4 (so `STORM_MIN_HOURS` = 3; the observed rule catches the rest) | `python3 storm_watch.py --climatology --input sig1000_waves_ALL.csv` (T12) | - |
| Trigger rules (a)-(e), onset, outlook, gating | [SYNTH] hourly series and alerts | as specified; a 4.5 m SW sea, 3.6 m for 2 h, a CF.W beyond 96 h and a day-5 peak do not trigger | `python3 test_storm_watch.py` (T3) | - |
| Parsers | [SYNTH] responses written from the providers' documentation (`test_fixtures/storm_watch/`): **no real response could be fetched from the sandbox** (its network policy refused every forecast host) | durations, units, alert filter (Actual only, no Cancel/CAN/EXP/UPG), offsets and "Z", Open-Meteo arrays and the Cape Cod Bay cell, the bulletin's month rollover and staleness, headers (generic User-Agent; `NWS_CONTACT` on api.weather.gov only), retries | `python3 test_storm_watch.py` (T2) | `./storm_watch.sh --dry-run --save-raw /tmp/sw_raw; python3 test_storm_watch.py --real-captures /tmp/sw_raw` |
| Cron-option drift | [SYNTH] the cron's own text run by bash with a python3 shim | its window-DEM call (minus `--last-days 7 --series-dir`) and its `dem_change.py` call give exactly the options storm_watch builds with, in all 8 cases of waves / `DEM_DAY_BLOCK_LOD` / `DEM_MAX_DAY_OFFSET`; each needed VAR set once at column 0 | `python3 test_storm_watch.py` (T1) | - |
| Planted erosion, real builds | [SYNTH] station of 25 frames a day per camera, 0.2 m per 2 m row; storm 10-11 Nov (Hs 3.0, lines +0.5 m); 0.30 m cut west of E 420020 tapering to 0 at 420030 | pre 3-9 Nov (390 cells), storm dates in no window; post3 12-14 Nov: 255 cells, full-cut median -0.328 m, erosion -98.7 m3 against -95.0 m3 planted over the compared cells, 0 significant cells where nothing was planted, no accretion; post7 12-18 Nov: 365 cells, -174.7 m3 against -167.0 m3 planted; ~16 s for the whole event | `python3 test_storm_watch.py` (T8) | - |
| Like for like | [SYNTH] the same; every row +0.10 m before post7 (a reprocessing) | post7 change outside the cut +0.000 m; the rebuilt pre +0.100 m from the original pre record (reported) | same | - |
| Failures and locks | [SYNTH] | every source down or invalid JSON: exit 0, "blind", no event, the observed side still opens a storm; the cron's or owg.sh's lock held by another process (no 44008 fetch without the latter); a cron run due; a cut ground file (the cron's model-only series failing is not one); a crash while sending (never sent twice); msmtp failing (retried 3 runs; its error text logged without addresses); an email that cannot be composed (a stand-in once, the real email on the next run that composes it, given up after 3 runs); `--status` read-only; a missing or unreadable `state.json` restored from `state.json.prev` | `python3 test_storm_watch.py` (T4, T6, T9, T9b, T10, T13) | - |
| Event edge cases | [SYNTH] | a missed storm inside a pending post-window cut, GNSS-R stalled: its own event and email on the first run; a storm forecast while the one before is still rough: its own heads-up on the first triggering run; a forecast storm merged into a compound event: closed MERGED, no false-alarm email, no pre DEM; a heads-up 3 days after a storm: no provisional pre DEM over it; camera-only waves: UNVERIFIED; a false alarm or unverified event's pre DEM built after the wave-record wait; the give-up rules on their days | `python3 test_storm_watch.py` (T9, T9b) | - |
| No foreign writes | [SYNTH] | every file created or changed lies under `archive/storm_watch/` or `logs/` (T8 does not fetch; a fetching run also refreshes a stale `archive/waves_44008.csv`, see the claim); `contour_points_timex.csv`, `archive/dems/` and `dem_intertidal_7day_dem.tif` untouched; no `--series-dir` / `--last-days`; `--dry-run` leaves the folder byte-for-byte as it was, also when it fetches every source (and `--save-raw` keeps each response, which passes `--real-captures`); a live run archives each response gzipped and prunes after 730 days; a replay writes only under its `--out-dir` and reads the archived forecasts of each day | same (T8, T10, T11) | - |
| Storm frames, real builds | [SYNTH] T8's station and event, with a frozen weekly frame spec made first (as the cron's `weekly_frames.py daily` makes it) | 8 frames in `events/2026-11-09_fc/frames/`: the DEM and waterline frames of pre (3-9 Nov), post3 (12-14 Nov) and post7 (12-18 Nov), and both change maps; `frames.json` dates each by its window's end (a change map by its post window's end); every PNG 1920 x 1080 with the spec's hash; banners `STORM 2026-11-09_fc: BEFORE (pre-storm, 2026-11-03 to 2026-11-09)`, `AFTER (first 3 usable days, ...)`, `AFTER (7 days, ...)`, `CHANGE before -> after (pre ... -> post ...)`; waterline points 7000 / 3000 / 7000, as `weekly_frames.read_points` gives them; `weekly_frames.collect_frames` puts them into the DEM video (change after that date's DEM) and the waterlines video at their dates; still no write outside `archive/storm_watch/` and `logs/` (the spec is only read); at the default settings every wording as before (`first look (3 usable days)`, `the cron's 7-day DEM options`, `the 3-day DEM ... the 7-day one`) | `python3 test_storm_watch.py` (T8) | after the first storm: `ls archive/storm_watch/events/*/frames/` |
| Storm frames, the rules | [SYNTH] fake builder; `STORM_PRE_DAYS=5`, `STORM_POST1_USABLE=4`, `STORM_POST_DAYS=6` | no frame spec yet: no frame, a NOTE on the run line and in the event's `log.txt`, nothing under `archive/weekly/`; the spec made while the event is open: the frames on the next run; the banners, titles, subjects (`first look (4 usable days)`, `6-day map`), the report (`the 4-day DEM ... the 6-day one`) and the plan (`about 6 days ... about 8-9 days`) follow the settings; a drawing that raises: a NOTE, the event still closes complete with its report; no ground rows at hand: no waterline frame, a NOTE; a product reset (as a merge resets post3): its frames withdrawn from `frames/` and `frames.json`; alerts mode and a dry run: none | `python3 test_storm_watch.py` (T17) | - |
| The storm DEM windows in `--check-settings` | [SYNTH] | `STORM_PRE_DAYS` / `STORM_POST_DAYS` 0, 31, -2, 45: exit 1, `is out of range (whole days, 1 to 30; ...)`; empty, 1..30 accepted; a run keeps the value before (the cron's 7) with a note; WARN (exit 0) when one raises its `_MAX_DAYS`, when `STORM_POST1_USABLE` exceeds `STORM_POST_DAYS`, when `STORM_MIN_USABLE_DAYS` exceeds either; none at the defaults | `python3 test_storm_watch.py` (T17) | `./storm_watch.sh --check-settings` |
| The storm summary page, its numbers | [SYNTH] planar beaches sloping seaward (1.2 to -0.8 m over 40 m) with a planted cut, a gain, both, none, a uniform -0.2 m shift, a 24-cell patch, a -0.8 m (and +0.8 m) cut into ~4 % of the beach; a real `dem_change.compare` of each | the cells, areas, volumes, net and share equal `storm_watch.change_numbers`' on the same grids; "up to" is the 5th percentile of the erosion cells (one cell planted at -2.5 m reads 0.37 m); m3 / m2 to 2 significant figures, heights to 0.05 m, whole percent from the cell counts (1 cell of 2500 reads "less than 1 %", never "0 %"; 996 of 1000 "more than 99 %"), whole dump-truck loads halves up (5 m3 is "about 1", never "about 0"); the color limit 0.25..2 m at or above the 98th percentile; verdicts "Mostly erosion", "Mostly accretion", "Mixed: erosion and accretion", "Little measurable change", and under 10 % of the cells changed "Erosion in places" / "Accretion in places" / "Erosion and accretion in places" when a side stands out from the noise (a dump-truck load, and 2 LoDs typically or 5 % of the cells alone): the ~4 % cut of 240 m3 is not "little"; the setup caution in cm beside the headline's noise limit ("about 7 cm, more than the 6 cm"). **Per meter of beach** (a2; 450 x 12 m strips of 2 m cells running N-S, E-W and at 45 deg, with alongshore gaps, planted cuts and gains): L = 450 m each way (the diagonal too), 355 / 360 m with 100 m of gaps (L counts only the 5 m stretches holding compared cells), the width 12 m; `STORM_FACING` sets the axis (east: 450 m; a wrong north: 20 m); m3/m x L equals the m3 sums (erosion, accretion, net) within the 0.1 m3 rounding; the most in one stretch 6.00 m3/m for a 0.5 m cut over 12 m (2 m cells shared between 5 m stretches: not 7.2 / 4.8 by turns) "near the north end", 3.6 gained "near the south end", "east / west end" on an E-W strip, "in the middle" in the middle third; the same 6.00 (6.36 at 45 deg) for a cut running to either end of the strip and for a loss its whole length, then equal to its mean (the end cells' outer halves are not folded into the end stretches, which read 7.2 "near the south end" for a uniform loss), and that uniform loss "in the middle", a loss over the south half "near the south end" (the middle of the stretches within 10 % of the most when they run on together; also at 30 deg, where the cells' rounding varies the stretches by 5 %), two equal cuts at either end at one of them, never "in the middle" between them; 2 significant figures (0.011, 0.24, 1.3, 12, 1,200, never powers of ten), "none measurable" at zero, the unit in words at the first value; IN SHORT m3/m first, the totals in parentheses, the net; storm_watch's CHANGE lines the m3/m beside each m3 (as before for an older record); a record or `.json` written before (no m3/m, `colour_limit_m`) still words, draws and reads | `python3 test_storm_summary.py` (a, a2) | after a storm: `cat archive/storm_watch/events/*/change_post7/storm_summary_post7.json` |
| The storm summary page, its map, profile and caution | [SYNTH] beaches facing E, W, N, S and 75.8 deg; a round patch; patches longer across the beach than along it (16-24 m by 40 m: a narrow view); `STORM_FACING`; each caution trigger alone and four together; fetch_aerial's photo files (JPEG + world file + .json); a post DEM narrower than the pre; owg.sh's lock held | seaward within 3 deg for each facing (minor principal axis, the pre DEM falling), a plane's downhill direction for a round patch, the long axis pointed downhill for a narrow view (the minor axis there was 90 deg off), `STORM_FACING` (+0.64 deg to grid north) used when set; the profile falls toward the ocean and shows the cut, and says the changes are in places when its median hides them; one caution line per trigger (uniform change, < 50 cells, setup flag, a camera turned in the post window only, a pre drift over the LoD), none otherwise; the page 1600 px wide (1000-1100 px: taller by the post3 tag, a caution box and the headline's words), < 3 MB, over the photo and without; the map's extent inside the photo (landscape for the test beach; for a real-like strip, 450 m by 12 m north-south, whose old landscape extent was 702 m wide over a 232 m photo: a portrait map inside the photo, every compared cell in view, no pixel of blank margin, OCEAN over the photo's sea seaward of every compared cell; the same strip without a photo: OCEAN over the background; the photo ending 30 m seaward of the strip: OCEAN turned along the shore, over its sea; 10 m, the map past the photo's edge: no label rather than one on the blank margin; `ocean_spot` keeps the label inside the photo when the map runs 60 m past the data and the photo 25 m); the page draws the m3/m headline (the caption with the unit in words, the tiles and their small lines, the net, the most in one place, the footer's width across); `STORM_FACING` through an event's numbers and storm_watch's own step (its IN SHORT along 20 m with a wrong north, 450 m without); no colour, grey, metre or centre in any drawn text, the KMZ, the IN SHORT lines or the output; the post3 FIRST LOOK tag promising only what `try_post7` makes (none when the first look took the whole 7-day window or the next storm cut it there: `try_post7` then says "same as post3"; a shorter map when the cut came later; what followed, on a redraw); without a photo the measured-no-change veil and the unmeasured pre-storm shading 30+ gray levels apart, each legend sample matching its own part of the map; the waves panel's peak in local time, and no waves; the waves read under `logs/owg.lock` (read without it, a note, when owg.sh holds it; nothing created when it does not exist); the KMZ's name and legend say which map (first look, its dates), its description in m3/m too; the KMZ (doc.kml first, gx:LatLonQuad at the compared cells' corners, back to UTM within 0.05 m (in fact ~1 mm), a legend); standalone `--pre/--post` writes only under `--out` (default `archive/storm_summary/<pre>_to_<post>/`; refused in `archive/dems/` or next to the DEMs; a `--pre` newer than its `--post` refused, "swap them"; windows sharing dates a caution); `--settings FILE` used; `--event` redraws, `--list`; a stem, window or event on 2024-10-23 refused (exit 2) with nothing named for it opened; also on Python 3.8, numpy 1.17.4, matplotlib 3.3.4 | `python3 test_storm_summary.py` (b-h) | `python3 storm_summary.py --list` |
| The storm summary page in the storm watch | [SYNTH] the fake builder's event with the real `storm_summary.py`; T8's real builds | after each change map the page and KMZ in `change_<part>/`, recorded (`summary_png`, `summary_kmz`, the headline equal to the change map's sums, the verdict); the report emails attach it first (then the technical map and both DEM maps, all kept, the KMZ last; under `MAX_ATTACH` it keeps its place) and open with `IN SHORT:` (in m3/m first: 8 m3/m along the fake builder's 40 m, 320 m3 in all), the rest of the body as before (its CHANGE lines with the m3/m beside each m3); run with the 300 s timeout; a stand-in exiting 1 and one hanging past a 2 s timeout (after writing a `.part`, which is removed): a NOTE in the run line and `log.txt` (never ERROR or WARNING), the report still goes with the technical map and its IN SHORT; the run's `--settings FILE` passed on; T8's planted cut reads "Mostly erosion", and its post7 page carries the drift caution of the +0.10 m reprocessing (post3's does not); alerts mode: none | `python3 test_storm_watch.py` (T8, T18, T15) | after a storm: the report email's first attachment |
| Replay of the Sep 2026 storm | [NUC] the live ground file and wave archives | expect one event for the 23-28 Sep storm (from the 44008 perfect forecast about 4 days ahead, or the buoy), pre ending ~22 Sep, post from ~29 Sep, and a POST7 change close to 2.4's like-for-like (median -0.12 m over 354 cells, LoD 0.156 m; the windows are not the same) | - | `python3 storm_watch.py --replay 2026-09-15 2026-10-20 --out-dir /tmp/sw_replay` |
| Events per year | [NUC] NDBC 44008 history | the counts at 3.0 / 3.5 / 4.0 m per year and month; the 6-10 a year at 3.5 m expected from one winter may be off by 2x | - | `python3 storm_watch.py --climatology --station 44008 --years 2010-2025` |

The ADCP winter, run day by day at 12:50Z (T7; dates UTC, "(run)" = the run that did it):

| event | opened | onset | peak | end (found) | storm dates | pre (run) | post3 (run) | post7 (run) |
|---|---|---|---|---|---|---|---|---|
| 2024-12-10_obs | 12-12 | 12-10 03Z | 3.06 m, 12-12 03Z | 12-12 08Z (12-13) | 12-10..12-11 | INADEQUATE (12-12): 0 usable dates, the record starts 12-09 18Z | 12-12..12-14 (12-17) | 12-12..12-18 (12-21) |
| 2024-12-20_obs | 12-21 | 12-20 13Z | 3.56 m, 12-21 03Z | 12-23 02Z (12-24); MERGED with the 25-27 Dec wave event (2.29 m, 47 h; 2 usable dates between) on 12-27: 12-27 13Z (12-28) | 12-20..12-26 | 12-13..12-19 (12-22) | 12-27..12-29 (01-01) | 12-27..12-31, cut by the 1 Jan wave event (2.24 m) (01-03) |
| 2025-02-01_obs | 02-02 | 02-01 11Z | 3.27 m, 02-01 18Z | 02-02 13Z (02-03); the first frame of 02-02 (13:00) is not before it, so 02-02 is a post date | 02-01..02-01 | 01-25..01-31 (02-03), flagged: the 30 Jan wave event (2.09 m) lies inside | 02-02..02-04 (02-07) | 02-02..02-08 (02-11) |
| 2025-02-12_obs | 02-14 | 02-12 16Z | 3.16 m, 02-16 16Z (after the merge) | 02-14 03Z (02-15); MERGED with the 16 Feb storm (2 usable dates between) on 02-18, closing that storm's own event 2025-02-16_obs (opened 02-17): 02-17 02Z (02-19) | 02-12..02-16 | 02-05..02-11 (02-14), flagged: 9-10 Feb (2.05 m) inside | 02-17..02-19 (02-22) | 02-17..02-23 (02-26) |

Files: `archive/storm_watch/state.json` (the events; written atomically, its previous copy kept),
`events/<id>/` (`pre/`, `pre_provisional/`, `post3/`, `post7/`, `change_post3/`, `change_post7/` with
`change_summary.json` and `dem_change.txt`, `emails/`, `event.json`, `log.txt`, and `frames/`: the storm
frames for the weekly videos with their `frames.json`, docs/WEEKLY_FRAMES.md), `forecasts/<date>/` (each
run's raw responses, gzipped, kept 2 years), `logs/storm_watch.log` (one line per run),
`logs/storm_watch_last_run` (read by `station_status.py`: WARN over 36 h, ALERT over 96 h, WARN when no
forecast source answered for 3 days running). `change_summary.json` also gives: the rebuilt pre against
its original record (processing drift), the wave setup of the frames used pre and post and what a 25 %
error in C would move the change by (flagged when over the LoD), frames without a wave height, the wave
events above 1.5 m inside each window, each window's camera pointing from `archive/pointing_daily_<cam>.json`,
and, when a camera turned in the post window only, each camera's change on its own.

**The storm summary page** (`storm_summary.py`; T18 and `test_storm_summary.py`). After each change map
the storm watch also draws one page in plain words for anyone, `change_<part>/storm_summary_<part>.png`
(with a Google Earth `.kmz` and its numbers in a `.json`), the report email's first attachment, and opens
the email with an `IN SHORT:` paragraph. Its numbers are the change map's own: the sand lost and gained
are the sums of the significant cells of the `_sig` grid (m3 over m2, recomputed from the grids as
`change_numbers` does, so they equal `change_summary.json`'s), headlined per meter of beach (m3/m, cubic
meters per meter of beach): the alongshore axis is at right angles to the profile's seaward direction
(below; `STORM_FACING` when set), the centers of the compared cells are binned along it in stretches of
B = max(5 m, 2 cells), and L, the measured length of beach, is the number of stretches holding at least
one compared cell times B (a gap alongshore with no compared cell is not counted); erosion and accretion
m3/m are the same m3 sums over L (so m3/m x L = m3), the net their difference, and "the most in one place"
the largest loss (gain) in one stretch, its sum over B (a cell straddling two stretches shared between them
by its alongshore width, so 2 m cells do not put 2 rows in one 5 m stretch and 3 in the next; the end
cells' outer halves, past the first and last stretch, in part-stretches of their own, so the end stretches
do not hold 6 m of data over 5 m), placed at the middle of the stretches within 10 % of it when they run
on together (a long, even change at its middle), else at the one of them nearest that middle (peaks apart:
one of them, never between), "near the north (south, east, west) end" in the outer thirds of
the measured span (the first compared cell to the last along the axis, gaps included), else "in the middle";
they cover only the measured intertidal width (the compared area over L, on the page), not the whole
profile. The `IN SHORT:` lines give
the m3/m first and the totals in parentheses, the report's CHANGE lines the m3/m beside each m3, and the
summary's `.json` (and the change record) the new fields beside the old (`color_limit_m`; an older `.json`
with `colour_limit_m` still reads). The typical lowering is the median of the
erosion cells and "up to" their 5th percentile (not the raw minimum), the share is the significant cells
over the compared cells (from the cell counts), the limit of what can be told from noise the median LoD.
The verdict reads the shares and sizes: under 10 % of the cells changed is "Little measurable change"
only when neither side stands out from the noise (a 95 % LoD passes ~2.5 % of the cells a side by chance,
by about one LoD); a side with a dump-truck load (10 m3) and a typical change of 2 LoDs, or 5 % of the
cells on its own, makes it "Erosion in places" (or accretion, or both): a scarp cut into a few % of the
beach is not "little". They are the same
significant-change sums as above, over the compared intertidal cells only: **not a sediment budget**, and
the dune and the bluff are not in them (the page says so, and that a GPS or drone survey is needed for
those). The map shows only the significant cells (red lower, blue higher) over the aerial photo, the
compared cells within their LoD under a gray veil, the measured area outlined, north up, its extent never
past the photo's edge (when the data's shape cannot fill the panel inside the photo the panel shrinks; a
measured area 3 times taller than wide gets a portrait map, its key beside it), "OCEAN" seaward of every
compared cell over the photo (never on a blank margin or the data; turned along the shore of a beach running
north-south when the photo's sea is too narrow for it level, and left off when even that does not fit inside
the photo); the profile is the median
of the compared cells across the beach (the minor principal axis, seaward where the pre DEM falls; the long
axis when a plane through the pre DEM says the patch is longer across the beach than along it;
`STORM_FACING` when set), and says so when that median hides changes in places; a red
CAUTION box lists each reason the numbers may not mean sand moved (dem_change's uniform-change WARNING
and its few-cells NOTE, the setup flag, a camera that turned in the post window only, a pre drift over the
LoD). The post3 page's FIRST LOOK tag says what follows by `try_post7`'s own rules (the 7-day map, a
shorter one when the next storm cut the window, or none). It is drawn in a subprocess stopped after 300 s
(with the run's `--settings FILE`; the waves read under owg.sh's lock); a failure is a NOTE and never
stops the event, and the IN SHORT numbers (computed in the storm watch's own process) still go.
`storm_summary.py --event ID` redraws an event's pages; `--pre STEM --post STEM` draws one for any two
DEMs (compared as built, not rebuilt like for like, which the page says), into `archive/storm_summary/`;
a `--pre` newer than its `--post` is refused, and windows that share dates are a caution.

Not built (yet): the USGS Total Water Level and Coastal Change forecast (Marconi's coverage and whether
its API needs a key are not confirmed); the NOMADS copy of the GFS-Wave bulletin (its folder is not
verified); the tgftp marine text; the IEM archive of past warnings for replays (a replay uses the
archived forecasts of each day, else the observed waves as a perfect forecast); a spring-tide flag; an
entry in `survey_products.py`'s station job list (that file is not edited; it already keeps clear of
07:50). The job fetches 44008 itself (`fetch_buoy_waves.py`, under owg.sh's lock) only when its archive is
over 6 h old.

### 2.11 Another station: the station file, its settings and setup's checks (`waterline_station.conf`, `station_env.py`, `waterline_station_check.py`; nothing changes on CACO-05)

**Claim.** CACO-05 has no `waterline_station.conf`, so without the file nothing changes:

- the cron runs the same commands, writes the same log and files, and exits as before;
- every Python step writes byte-identical outputs;
- the storm watch behaves as before.

On a new station, coastcam-station-setup writes the file (docs/NEW_STATION.md). There:

- `waterline_station_check.py check-overlay` accepts setup's files and refuses anything else.
- The cron takes the station's cameras, calibration, detector options, sources and switches. A
  stage-1 file keeps only the timex pictures.
- The exported settings (antenna height, time zone, EPSG, name, PROVISIONAL text, wave currency, QC
  range, buoy) take effect where they are read, and a bad value stops the script, never falling back
  to CACO-05's value.
- `pair`, `profile`, `trial` and `pointing` give setup the answers it reads.

Every test below runs on fixtures and temporary folders of its own, with no network. Each names
CACO-05's calibration files one by one: the 2025-11-13 set and `gcp_uv_c?.csv`, never a glob of
`calibration/`.

```
python3 test_station_overlay.py                  # ends "all station overlay tests passed"
python3 test_station_env.py                      # ends "all station_env checks passed"
python3 test_station_env.py --before 0b5e98e     # the same, plus byte-identical against the scripts before the edit
python3 test_waterline_station_check.py          # ends "ALL CHECKS PASSED" (about 35 s here)
python3 test_storm_watch.py                      # ends "all storm watch tests passed" (T14-T16 here, section 2.10)
```

**Notes on running them.**

- **`test_station_overlay.py` needs git.** It compares with the cron at `0b5e98e`, origin/main before
  the overlay, read with `git show`. Without git, or without that revision, parts a and d print SKIP
  lines. `--baseline REV|FILE` gives another revision or a copy of the old cron.
- **`--before` stays opt-in.** `test_station_env.py --before` requires the seven edited scripts to
  match REF byte for byte, so a later, unrelated edit to one of them would fail it.
- **Some checks need OpenCV.** Without it, `test_waterline_station_check.py` prints SKIP lines for
  the real-detector run and the pointing checks.
- **A new station's NUC cannot run two of them.** `test_waterline_station_check.py` and
  `test_station_env.py` read CACO-05's calibration files, which a new station's sparse clone leaves
  out. Run them on CACO-05 or in a development checkout.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| No station file: the cron as before | [SYNTH] the cron run by bash in a temporary `$BASE`, with a stand-in python3 (it records each call and runs the real checker) and a stand-in owg.sh. The real owg.sh and calibration folder are never read. Compared with the cron at `0b5e98e`. | The same commands in the same order (station_status.py gains `--buoy-csv`/`--gauge-csv`, the same files as its defaults; exactly one call more, the weekly frames step just before it), the same log line for line, the same files and contents, and the same exit status. The overlay's names set in the job's environment change nothing. | `python3 test_station_overlay.py` (a) | same |
| The weekly frames step (7c) | [SYNTH] the same harness; the stand-in python3 answers for `weekly_frames.py` | The cron calls `weekly_frames.py daily --base BASE --have-lock` once, between the pointing log (7b) and the station status (8), inside `if [ "$DEM_ENABLE" = "1" ]`, with no new column-0 `NAME=` line. Exit 0: its line in the log, no WARNING. Exit 1: its line, then `WARNING: weekly frames failed (see above)`; the station status still runs and the run ends cleanly. `DEM_ENABLE=0`: no call. | `python3 test_station_overlay.py` (g) | `grep "weekly frames" logs/timex_cron.log` |
| The five readers of the cron's `VAR=` lines | [SYNTH] the cron's text, now and at `0b5e98e` | Every column-0 `NAME=` line unchanged. The new defaults are `: "${NAME=default}"` lines. survey_products.py, recalibrate_timing.py, storm_watch.py, station_status.py and dem_from_contours.py read identical, non-empty CACO-05 values. | same (d) | same |
| A station file, one and two cameras | [SYNTH] | No owg.sh, runup or pointing log. The station's `DETECTOR_ARGS`, `CAL` and calibration names, GNSS-R file, gauge, buoy and `DEM_MAX_HS`, and no setup coefficient. The exports reach the Python steps. No timestacks or other products kept. With the pointing log on, a one-camera station passes only `--eo-c1`. A missing station calibration file gives an ERROR. | same (b) | - |
| Stage 1 (`WATERLINE_STAGE="archive"`) | [SYNTH] | The only Python call is the check, the timex pictures are kept and nothing else is written. A second run adds new pictures and never overwrites one. | same (c) | on a new NUC: `grep "stage 1" logs/timex_cron.log` |
| `check-overlay`, and the cron on a refused file | [SYNTH] 7 good and 56 bad station files | Setup's files accepted. Refused: an unquoted value, `$`, a backtick, a backslash, a quote, a control character, an unknown or forbidden key, a bad number, a bad export line, a missing station fact, and others. The cron then exits 1 with a FATAL line and the reason in its log, and runs nothing else. A `$(touch ...)` value is never executed. A fresh folder without `logs/` works. | same (e, f) | - |
| The exported settings: defaults and effect | [SYNTH] a one-camera chain on a planar-beach c1 fixture through the CACO05 c1 2025-11-13 calibration: extract, georectify (c1 only), DEM and page, map, GeoTIFF, change | **Unset, and CACO-05's values set explicitly:** every file byte-identical (21 + 2 + 3 files). **A new station's values (antenna +1 m):** every contour level +1.000 m and the DEM median +1.00 m, the PROVISIONAL line in `_info.json` and on the page, the station's name, the EPSG 6339 tag and the "UTM 10N" labels. **Bad values:** an empty, blank, non-numeric, NaN or infinite antenna height, or an unknown zone, gives an ERROR with exit 1 and no traceback, never CACO-05's value. | `python3 test_station_env.py` | same |
| The raw-buoy line of `extract_elevation_contours.py` | [SYNTH] | With `--setup-coef`: a WARNING at every station. Without one: CACO-05 keeps its WARNING (`waves_marconi.csv` missing), and another station gets a NOTE. No warning when `STATION_WAVE_CURRENCY` is the buoy's. | same | - |
| `pair` (which lens, position and picks belong together) | [REAL] CACO05's 2025-11-13 calibration, targets and picks, each named | **c1:** 0.33 m mean (14 targets); the next position is 122 times worse. **c2:** 0.33 m (13 targets), 166 times. **The swapped position fails** (best 40.2 m, exit 1). A copied lens is an `io_tie` (exit 0), a copied position an `eo_tie`; a wrong `--image`, 3 shared targets, or a picks file without its header is refused. | `python3 test_waterline_station_check.py` | same |
| `profile`, `trial`, `pointing` | [SYNTH] a survey (points with and without a header, and as a DEM `.asc`); five timex frames with one of each outcome; planted turns of a synthetic scene | **profile:** the band lies inside the envelope, written as detect_original_view writes it. Geometry only is PROVISIONAL. The pinned `envelope_from_survey`'s exit is caught. **trial:** the detector's options as expected, every folder in scratch, the input pictures unchanged; a work folder in the station's own folders is refused. **pointing:** turns of 0.1, 0.6 and 1.6 deg give PASS, WARN and FAIL; unrelated pictures give UNMATCHED, exit 1. | same | - |
| The storm watch at another station, alerts mode | [SYNTH] (section 2.10's harness) | **T14:** no 44008/44013 outside the defaults table, the settings-file order, `--check-settings`, `waterline_station.conf`'s `DEM_MAX_HS`, no owg.sh recipients, `STORM_BUOY`/`STORM_BUOY2`, the facing test and `STORM_TZ`. **T15:** storm-over email, closed 72 h after the end, one `events.csv` row, no DEM. **T16:** `--install-cron` refused on a setup-managed NUC; the station file checked and sourced. | `python3 test_storm_watch.py` | same |

### 2.12 Four samples an hour: the extra timex (:15/:45) in the cron (`waterline_timex_cron.sh`, EXTRA TIMEX; nothing changes without `/mnt/I2Rgus_Data/extra_timex`)

**What.** coastcam-station-setup's `extra_timex.sh` (on CACO-05 installed by its
`tools/extra_timex_install.sh`, never by `setup.sh`) records one more 10-min timex of each camera at
:15 and at :45, between the half-hourly captures, into `/mnt/I2Rgus_Data/extra_timex/YYYY-MM-DD/`
(the picture's local date; timex and snap). They are never stamped or watermarked, never go to
`latest/` and never into ImageProducts, so before this change no extra timex was detected or archived.
Now the cron:

- after step 2 (the CSVs of the ImageProducts run archived), runs the detector a SECOND time (step
  2b): `--source-dir` a scratch folder, `extra_timex_source/`, holding only the extra timex pictures of
  the last 3 days' dated folders (today and the 2 before, by folder name) that have no CSV in the
  archive yet. Every other option is step 1's: `TIMING_MODE`, `DETECTOR_ARGS`, the scratch and debug
  folders. `waterline_detector_v5.py` is unchanged.
- archives that run's CSVs as step 2 does (`cp -pn`), and in step 3 keeps the extra timex pictures of
  the same days in `archive/images_timex` (`cp -pn`, with `BACKDROP_PATTERN`), so the maps, the
  consistency plot and the pointing log find them where they find the others.
- in stage 1 (`WATERLINE_STAGE="archive"`, another station) keeps the extra pictures too, nothing else.

**Why two runs.** Each sequence keeps its 30-min spacing, :00/:30 in the first run and :15/:45 in the
second. In legacy mode the detector blends 30% of the same camera's previous frame (up to 35 min
earlier, `TEMPORAL_MAX_GAP_MINUTES`), and the blend and the v6.8 timex bias were tuned at 30 min. One
run over all four would blend every frame with one 15 min older: a different lag from the one the
bias absorbed (section 2.7). The first new extra frame of each camera in a run would have no previous
frame in that run, because its predecessor was detected by an earlier run. With the extra frames filed
at about :27/:57, these are the previous day's 20:45 (at the 12:30 run), 12:45 (19:25 run) and 19:15
(20:55 run): 3 frames per camera a day, mostly daylight ones, that would be detected unblended but with
the bias fitted with the blend on. So when a new frame's predecessor of the same camera, at most 35 min
older, was detected by an earlier run, that predecessor goes into the source folder too, as the blend's
previous frame. Its CSV is already archived and `cp -pn` keeps it; the log line counts it apart
(`... (total N; k frame(s) detected before given as the blend's previous frame, their CSVs kept)`).
The new frame is then blended as in one long sequence (with the predecessor's line re-detected
unblended, a second-order difference). The first frame after a real gap stays unblended, as in the
first run, e.g. the 20:00 frame at the 20:55 run, after `cleanup.sh` has moved 19:30 away. In mid mode
the blend is off: the predecessor is detected for nothing (about 3 frames per camera a day).

**Empty or uncopyable pictures.** `extra_timex.sh` files whatever timex a stopped (timeout or KILL)
extra run left, which can be a 0-byte file. The detector cannot read it and would print `ERROR`
(the station status's last-cron-run row: ALERT) on every run for 3 days, so it is skipped with a
line (`extra timex: N empty picture(s) ... skipped, never detected`), never given to the detector.
A picture `cp` cannot copy into the source folder (a full disk) is a `WARNING` naming it, with
`cp`'s message in the log, and the run never says "every picture detected". A truncated but
non-empty picture is given to the detector as any other.

**Why 3 days.** The window covers a missed run or two and keeps each run short: the frames of the
day so far, plus those a missed run left. Older pictures, and everything already on the NUC when the
detection is switched on, take the backfill below. A picture the detector rejects (no CSV) is tried
again by each run while it is in the window: at most 3 days of retries.

**Backfill, once, by hand (never from cron).** Run it after the 20:55 run. It holds the cron's lock,
and a cron run that starts meanwhile logs `SKIPPED`; the storm watch (07:50) waits 30 min for that lock and then skips
its ground steps that day (`cron busy`), so let it end by about 08:00.

```
cd /mnt/I2Rgus_Data/waterline
ls /mnt/I2Rgus_Data/extra_timex/                          # dated folders YYYY-MM-DD
./waterline_timex_cron.sh --extra-timex-backfill           # every dated folder, oldest first
grep -n "extra timex" logs/timex_cron.log | tail -40
```

It runs one detector call per dated folder, each day a sequence of its own, then keeps the pictures.
It writes no maps or DEM: the next cron run rebuilds them from the archive. Its debug images go to
`extra_timex_backfill_debug/`, which is removed after each day. Stopped and started again, it takes
only what is still missing. Its time is the detector's time per frame times up to 2 frames per camera
per capture hour [NUC: not timed]. Any other argument to the cron is refused (usage, exit 2, nothing
run). Cron passes none.

| what | data | number | reproduce here | check on the NUC |
|---|---|---|---|---|
| No extra timex folder: the cron as before | [SYNTH] section 2.11's harness, parts a-g unchanged (the harness now also points `/mnt/I2Rgus_Data/extra_timex` into its temporary folder, so a NUC that has one never shows it to a test) | the same commands, log, files and exit status as before; no extra line in the log | `python3 test_station_overlay.py` (a) | same |
| The second detector call | [SYNTH] the same harness; a stand-in detector writes a CSV per picture of its source folder and lists that folder; dated folders of today and 1, 2 and 3 days ago, a snap, a `raw/` run folder, ArgusEyes' `products/`, a folder not dated, one frame already detected | the second call comes right after the first, with the same options plus `--source-dir /B/extra_timex_source`. Its folder holds the 4 undetected pictures of the window only (not the detected one, not 3 days ago's, no snap, nothing from `raw/`, `products/` or the undated folder), each with its own file time. Their CSVs are archived and the old CSV is kept. The window's 5 pictures go to `archive/images_timex` (7 with the 2 ImageProducts ones), none from 3 days ago. Logged: `extra timex detections archived: +4 of 4 new picture(s) (total 7)`. The scratch folder is removed and the extra timex folder left as it was. | same (h) | `grep -n "extra timex" logs/timex_cron.log \| tail` |
| Nothing new; one new; a failing detector; the station's options | [SYNTH] | nothing new: no second call, `extra timex: nothing new to detect`, no WARNING. A new picture: the call holds it and the same camera's frame 30 min before it, detected by an earlier run, as the blend's previous frame (its CSV kept, logged `+1 of 1 new picture(s) (total 8; 1 frame(s) detected before ...)`). Detector exit 1: `WARNING: extra timex: detector exited 1 ...`, what it wrote still archived. A station file: both calls carry its `DETECTOR_ARGS`. Only folders older than the window: a line, no call, nothing kept | same (h) | - |
| The blend's previous frame; empty and uncopyable pictures; the local date | [SYNTH] | a 15:15 c1 frame gets its 14:45 one (30 min); a 15:15 c2 frame none (its last detected frame 60 min before); an empty 14:45 c2 picture skipped with a line, no `ERROR`, no CSV, skipped again on the next run. A picture `cp` fails on (a stand-in `cp`): `WARNING: extra timex: 1 picture(s) could not be copied ...`, `cp`'s message, no second call, no "every picture detected". Part h runs in a time zone (UTC-12 or UTC+14) whose date is not UTC's at that moment, so the window is proven to be by the LOCAL date (a `date -u` there fails it) | same (h) | `grep -n "extra timex" logs/timex_cron.log \| tail` |
| Stage 1 and the backfill | [SYNTH] | stage 1: the only Python call is the check, the window's extra pictures kept (`timex kept: 7`); with `--extra-timex-backfill`, every day's (8). The backfill: one call per dated folder, oldest first, each on that day's undetected pictures, `--debug-dir` its scratch folder (removed); no other Python call, no owg.sh; every CSV and picture archived. Run again: no call. Without the folder: says so. A wrong argument: exit 2, nothing written | same (h) | the backfill's lines in the log |
| No new column-0 `NAME=` line; the readers of the `VAR=` lines | [SYNTH] | the folder is a `local` of `extra_timex_step`; the window and the backfill switch are set inside the argument `case`; every column-0 line as before | same (d, h) | - |
| A trial's work folder | [SYNTH] | `waterline_station_check.py trial` refuses `extra_timex_source/`, `extra_timex_backfill_debug/` and `/mnt/I2Rgus_Data/extra_timex` as work folders (the cron makes and removes the first two) | `python3 test_waterline_station_check.py` | - |
| What counts or reports frames, at 4 an hour | code read, 24 Nov 2026; [SYNTH] for the weekly frames | `station_status.py`: newest file times only (timex images, detections), and its lens check reads `owg_live.py`'s c2 bright scores, and `owg_live.py` reads only `archive/images_bright` and ImageProducts, never `extra_timex/` or the upload staging folder `extra_timex_upload/` (where, with the upload on, as on CACO-05, the extra bright images wait for S3; without it `extra_timex.sh` deletes them), so it is unchanged. Step 4 (no detection today): any CSV of today. `daily_elevation_map.py`: no cap (`MAP_MONTH_MAX_LINES=0`), so the 30-day map draws about twice the lines and its "Lines per day" doubles. `weekly_frames.py`: the ground file's points, no frame count. `pointing_daily.py`: up to 3 frames a day spread over it. The DEM: more crossings a cell (`DEM_MIN_POINTS` counts frames, so more cells reach 3; a weaker guard, see the caveats). `survey_products.py frames_per_day`: a report of counts. `storm_watch.py`: a date is usable at `STORM_MIN_FRAMES_PER_DAY` (4) frames passing `--max-hs`, reached sooner (in half the time of day: a weaker guard, see the caveats); its ground-file check only flags frames that drop. `station_status.py`'s last-cron-run row reads the last `=== run start ===` block: a backfill's, until the next cron run. Run: a week of frames every 15 min keeps every line and point and goes final with both frames | read the code; `python3 test_weekly_frames.py` (T9) | the first maps after the switch: about twice the lines, the same picture |

**Caveats.**

- **Masking.** The timex-images line of the station status, and step 4, are now satisfied by the extra
  timex alone. If the :00/:30 capture stopped while the extra timex went on, nothing in this repository would
  say so (the maps and DEMs would go on, at half the frames).
- **Tools that re-detect a whole day of `archive/images_timex` in one run.** `recalibrate_timing.py
  --steps compare` runs its legacy pass this way, and so would a survey-date build that re-detects
  live-era photos. In legacy mode these tools now blend each frame with one 15 min older, unlike the
  cron. Not changed here: `detect_original_view.py` may not be edited. Mid mode (blend off) and
  `recalibrate_timing.py`'s backfill, which is mid, are unaffected. Until such a tool splits its photos
  by sequence, read its legacy numbers with this in mind, or give it only the :00/:30 photos.
- **QC gates that count frames as if they were 30 min apart (not retuned).** At 15-min spacing
  consecutive frames are less independent, and these gates were set on 30-min data:
  - `waterline_consistency.py` `seaward_end()`: the most seaward line is judged only while fewer
    than `SEAWARD_RUN` (3) other lines lie within the guard of it. One hour of glare or fog at slack
    low water now gives 4 strays a few px apart: the most seaward has 3 lines near it, so the peel
    stops at once and the whole run is kept, where at 30 min the same hour gave 2 strays, held back
    and judged.
  - `extract_elevation_contours.py` `tide_agreement_by_day()`: it judges consecutive frames of a
    camera (at most 90 min apart, tide change > 0.05 m) against `--min-tide-agreement` 0.70 and
    `--min-agreement-transitions` 5. A 15-min transition carries half the tide change, so more of
    them sit near the 0.05 m floor, where detector noise sets the sign: a marginal good camera-day
    can fall below 0.70 and be dropped whole. The size of this is unmeasured.
  - `DEM_MIN_POINTS` (3) and `STORM_MIN_FRAMES_PER_DAY` (4) count frames: 3 frames can now come
    from 30 min of one glare or fog episode, and a storm-watch date is usable on half the hours.
  None of these is retuned here (no 4-an-hour data yet to tune on). Check on the NUC after the
  switch: the consistency step's dropped-line counts and the `Tide-direction agreement` table in
  `logs/timex_cron.log` against the weeks before; a fix would pair or count by sequence (:00/:30
  and :15/:45 apart), or retune with 4-an-hour data.
- **The cron runs at :25 and :55**, the minutes in which `extra_timex.sh`'s ArgusEyes makes its
  products (its timeout stops it about 25 s before :29/:59). Step 1's detector already ran in that
  window before this change; step 2b runs after step 1 and step 2, so it adds to the overlap only
  when step 1 is short. CPU contention could push an extra run past its timeout: that extra timex
  is lost and `extra_timex.sh` logs FAIL (an empty picture it leaves is skipped, above)
  [NUC: not timed]. The cron minutes are the station's crontab, not changed here.
- **The extra snap** stays in `extra_timex/YYYY-MM-DD/` and is not copied into `archive/images_snap`
  (`ARCHIVE_PRODUCTS` covers ImageProducts only).

### 2.13 The c2 search window near the camera (`detector_c2_window.json`, `--profile-json`; the detector is not changed)

**What was wrong.** On the weekly c2 map of 23-29 Nov 2026 every waterline started at the left
edge of the picture and stopped, one after another, before the right; one reached it. In the c2
view column 0 (left) is the FAR end of the beach and the right the NEAR end (on the 11 Sep
hand-traced timex the tide moves the line 31 px at column 0 and 157 px at column 2447). The
diagnostics (`diagnostics/c2_nearfield/run.sh`, run on CACO-05 on 2 Dec 2026) found:
- every partial c2 line that week (14 of 26 detections) was ended by the detector itself
  (Has_Signal), not by extract, consistency or the map;
- in those frames the column edge strength near the camera was 1-2% of the frame's strongest,
  under the 5% floor, so the partial-line rule (`clear_runs`, waterline_detector_v5.py:1756) kept
  the clear run from column 0 and cut the rest;
- the overlays of 28 Nov 15:00 and 16:00 (+0.32 and +0.86 m) showed why: near the camera the
  water's edge (the landward edge of the bright swash band) lay at about rows 1100-1200, below the
  c2 band's floor (row 1000 at the right edge) and below the c2 crop itself (rows 61-1024), so the
  detector could not see it. (The strong edge "above the band" that the probe found with the band
  fully open was the horizon.) The band and crop are the 24 Jul 2026 summer ones (:928-953).

**The change.** `detector_c2_window.json`, read by the detector's own `--profile-json` option, which
`waterline_timex_cron.sh` passes on CACO-05 only (no `waterline_station.conf`), to both detector
calls (the half-hourly and the extra timex):
- the c2 crop goes from 0.03-0.50 to 0.03-0.70 of the height (rows 61-1433);
- the band's ceiling stays where it was in full-image rows, and so does its floor up to 30% of the
  width (the far end, where the lines were good);
- from there the floor is lowered toward the camera: 35%, 65% and 100% of 380 px at 60%, 80% and
  100% of the width (row 1380 at the right edge, 715 at mid-width);
- made from the detector's own c2 profile by `diagnostics/c2_nearfield/make_profiles.py`
  ("lower"), so it is the window the test below used, number for number.

`waterline_detector_v5.py` and the pinned modules are not changed. The timex bias correction is
applied as before.

**The test** (`diagnostics/c2_nearfield/window_test.sh`, CACO-05, 2 Dec 2026): the station's
detector on the week's 104 daylight c2 timex (UTC 12-22) and on the 14 frames of 11 Sep 2026 with
hand-traced lines, as production (`base`) and with two lower windows (`low`: crop 0.62, floor up to
240 px lower; `lower`: this file):

| | base | low | lower |
|---|---|---|---|
| frames kept (whole + partial), 105 daylight frames incl. 11 Sep | 38 | 41 | 45 |
| lines reaching 90% of the width | 18 | 28 | 33 |
| Has_Signal in the nearest tenth of the width (kept lines) | 31% | 44% | 52% |
| 11 Sep: coverage of the traced columns | 79.3% | 77.8% | 77.7% |
| 11 Sep: median / 90th-pct row error, whole width (px) | 7.1 / 19.3 | 6.5 / 18.4 | 6.6 / 18.9 |
| 11 Sep: median / 90th-pct row error, nearest 30% (px) | 12.9 / 28.7 | 10.1 / 27.5 | 10.9 / 29.8 |

The overlays (checked by eye) of two frames it gained (24 Nov 12:30 and 23 Nov 20:00, both thrown
out by `base`) show the new lines on the water's edge to the near end. The one frame it "lost"
(29 Nov 13:00: `base` 2394 columns, `lower` 879) was a `base` line running flat across open water
past about a third of the width (production's extract had already trimmed it to column 1757), so
the shorter line is the right one. On 23 Nov 20:00 the line lies inside even the old band: the
taller band also raises each column's prominence (its peak against the band's median, which now
holds more plain sand), so some frames pass the signal test that did not before.

**What it does not fix.**
- Low contrast: 59 of the week's 91 daylight frames were discarded as "too little signal" across the
  whole picture (fog, rain or glare), nearly the same with any window.
- Weak edges at low tide on clear days: on 28 Nov 12:30-14:30 and 29 Nov 13:00 the line stays cut at
  about column 870 with every window, and the solver then runs flat across open water (flagged
  no-signal, or trimmed by extract as implausibly straight).
- Lines detected before the change stay as they were, unless those days are detected again
  (`redetect_c2.py`, below).

**Check after the change:** the weekly c2 map and the `c2 search window:` line in
`logs/timex_cron.log`; the consistency step's dropped-line counts for c2 against the weeks before
(a wrong near-field line would sit far from the other lines of its level). **To stop it:**
`touch detector_c2_window.off` in the waterline folder (logged as off); remove that file to use the
window again. Tests: `test_station_overlay.py` part i.

**Re-detecting the days before the change (`redetect_c2.py`, by hand on CACO-05).** The cron archives
with `cp -pn`, so a frame detected before 3 Dec 2026 keeps its old c2 line. `redetect_c2.py` detects the
c2 timex of a range of complete UTC days again, as the cron now detects them, and puts the results in
`archive/processed_timex` in place of the old ones (23 Nov 2026 on: the week of the weekly map above).
In the waterline folder, as argus_user, after the 20:55 cron run has finished (e.g. 21:15 local on 3 Dec,
which is 4 Dec UTC, so 3 Dec is a complete UTC day):

    python3 redetect_c2.py --from 2026-11-23 --to 2026-12-03 --dry-run      # the plan and its time; changes nothing
    nohup python3 redetect_c2.py --from 2026-11-23 --to 2026-12-03 --yes > ~/redetect_c2.out 2>&1 &
    tail -f ~/redetect_c2.out                                                # Ctrl-C stops only the tail

- **When.** It holds the cron's lock (`.timex_cron.lock`, `flock -n`) for the whole detection, at
  20-25 s a picture (`--sec-per-frame`, 25 by default): a few hundred pictures take 2-3 h. A cron run
  meanwhile is SKIPPED, and `cleanup.sh` (19:45, 21:00) would then delete that afternoon's timex from
  ImageProducts before any run archived or detected them (recoverable only from S3). So it refuses
  when a waterline cron run (12:30, 19:25, 20:55 local) starts before its estimated end + 15 min, and
  before each detector run it checks again at the rate measured so far and stops (nothing changed)
  rather than hold the lock into a cron run. After 21:15 local nothing runs until 12:30. The dry run
  prints the estimate and whether a run now would be refused. Run it under `nohup` (with `--yes`: there
  is no terminal to answer y/N): a dropped SSH session would stop it. A SIGTERM stops it cleanly
  (nothing changed while detecting; the scratch folder removed).
- **Which days.** `--to` must reach the last UTC day the cron detected before `detector_c2_window.json`
  was installed: the dry run prints a NOTE (with the command) when c2 detections after the range are
  older than that file. Today (UTC) is never re-detected; re-detect such a day once it is complete.
- It refuses (nothing done) with a `waterline_station.conf`, without `detector_c2_window.json` or with
  `detector_c2_window.off`, with `TIMING_MODE` not legacy in the cron, under 2 GB free, while the
  cron's lock is busy, or when a cron run is due (above).
- Every c2 `*.timex.jpg` of `archive/images_timex` in the range (by its UTC epoch; empty pictures
  skipped), day by day, in two detector runs a day as the cron does: :00/:30, then :15/:45. The cron's
  options (`--image-suffix timex.jpg --timing-mode legacy --profile-json detector_c2_window.json`), with
  its own scratch, input, output and debug folders under `work/redetect_<STAMP>/` (the debug images
  deleted after each run, the folder removed at the end; `debug/` and the cron's scratch folders are
  never used). The sequence's previous frame (at most 35 min before the day's first) goes into the
  source folder as the blend's previous frame, as the cron seeds its extra run; its CSV is not taken
  from that run. c1 is never given to the detector, nor a frame of the blind date 2024-10-23 (never
  opened; its CSVs left as they are).
- When every run has finished (a detector that exits non-zero stops it before any CSV changes), per
  frame (a detector that reports more failures than it names stops it too): the old c2 CSV replaced by
  the new one, keeping the old file time (so the step-4 check and
  `station_status` still show when the detector last ran); a frame newly detected added (the picture's
  time); a frame the new window discards has its old CSV removed, so the archive holds what the cron
  now produces; a frame the detector failed on keeps its CSV. Every CSV replaced or removed is first
  copied into `archive/redetect_backup/<STAMP>/processed_timex/`, with `manifest.csv` (frame, before,
  after: sha1 or none, action), `README.txt` (the restore command) and `redetect.log` (it never writes
  `logs/timex_cron.log`). c1 and frames outside the range are never touched. Run again on the same
  range: a new backup, the same archive.
- **The next cron run** rebuilds from the whole archive, by itself: the contour file (and `_qc`), the
  ground file, the 7- and 30-day maps, the whole-archive and 7-day DEMs (map, GeoTIFF, the newest dated
  copy), the newest change map, the current weekly week (on its next UTC date) and the station status.
  A removed extra frame of the cron's 3-day window is tried again by its step 2b, with the same window.
- **After that run**, the products made once:

      python3 redetect_c2.py --downstream <STAMP> --dry-run
      python3 redetect_c2.py --downstream <STAMP>

  It refuses until `contour_points_ground.csv` is newer than the re-detection. Under the cron's lock it
  backs up into the same backup folder (`dems/`) and rebuilds the dated DEMs `archive/dems/dem_<D>_7d_*`
  whose window holds a re-detected day (all but the newest, which the cron re-made), with the cron's
  options and a scratch stem, and the change map ending on each (`dem_change.py --b ... --rebuild`, as
  the cron; an old change map ending on that date that it does not write again -- no adequate
  reference now, or another one -- is removed, being backed up); then the final weeks of the range with
  `weekly_frames.py rebuild --week <monday> --have-lock` (docs/WEEKLY_FRAMES.md 7b: backed up, the frozen
  look kept, the videos re-made). It also refuses when a cron run is due. If a step fails (or it is
  stopped), it says `NOT finished`: run the same command again; only what is not done is redone. Storm
  watch event products are a record of what was emailed and are not remade: it prints a read-only
  `storm_watch.py --replay` command for a comparison. Runup, the wave gauge and the pointing log do not
  read the detections.
- **Undo**: `python3 redetect_c2.py --restore <STAMP> --dry-run`, then without `--dry-run`: each CSV
  back as it was (bytes and file time), each added one removed, and what `--downstream` rebuilt put
  back (dated DEMs and change maps; the weeks with `weekly_frames.py rebuild --restore`). A CSV changed
  since is a conflict: refused, or with `--force` saved into `restore_<stamp>/` first. A restore that
  did not finish (e.g. the weekly restore refused while another `weekly_frames.py` holds its lock) is not
  marked restored: the same command finishes it. The next cron run rebuilds the maps, the whole-archive
  and 7-day DEMs and the newest dated copy from the restored archive, but not what the cron made
  meanwhile from the re-detected lines (the dated DEMs and change maps of the days after `--downstream`,
  a week that went final): the restore lists them, and after that cron run `--downstream <STAMP>` once
  more (dry run first) rebuilds them from the restored archive (the files it replaces kept in
  `dems_after_restore/`). Tests: `test_redetect_c2.py` (a fake BASE and a stub detector).

### 2.14 The level-run filter: flat pieces of the c2 lines (`extract_elevation_contours.py --level-runs`; the detector is not changed)

**What was wrong.** On the c2 map of 28 Nov-4 Dec 2026 (111 waterlines, after 2.13) some lines held
straight, level pieces: pieces running across open water in the upper right, and level tails at the
near (right) end of otherwise good lines. Where the detector loses the water's edge its solver runs on
flat (the smoothness penalty with nothing to follow). The detector already trims a level tail of a
partial line (`flat_end`), and extract drops what is flagged no-signal and what is dead straight (under
0.05 px from a 31-column fit), but a flat stretch with some energy in the band and a little
sub-pixel wiggle passes both.

**The filter** (`level_run_mask`, after the detector, on the lines extract reads). The shoreline slopes
across the c2 picture: 0.25-0.33 rows per column (the median of each of the 54 hand-traced c2 lines in
`ground_truth/`). A stretch is dropped when at least `min_run` columns in a row have a local fit (over
`window` columns, centred) flatter than `max_slope`, and the whole stretch fits a line flatter than
`max_slope`; its ends are first held to the columns within `tolerance` of that line (so a real end
sloping away inside the last half-window is kept), then it is widened along the line while the row
stays within `tolerance` of it, which takes in the half-window at each side and the line's end, but
stops where the real line slopes away (on a made-up line with a level tail from column 1900: dropped
from 1891). Columns out of order, a column twice or a row that is not a number (never in the
detector's CSVs) leave the line untouched. Judged on every column the
detector wrote (as the straightness test is), folded into the kept columns before anything else is
judged; the rest of the line is kept. A line it shortens that would have been used without it (the
staircase check, then `--min-coverage`, 50%, judged on its columns before the level runs are dropped)
is then held to `--partial-min-coverage` (25%, never more than `--min-coverage`), as the detector's
partial lines are: what is left is the line without its flat pieces, and those pieces were what held
good half-width lines over 50% (below). A line under 50% or a staircase without the filter gets no
such floor. Every other frame is held to `--min-coverage` as always. The log has a `Trimmed (level
runs)` line and a `Kept (shortened by level runs)` line (the frames of the output kept only by that
floor, after the tide-direction check).

Settings (`diagnostics/c2_nearfield/level_run_filter.json`, the candidate): c2 only, `window` 151,
`max_slope` 0.08, `min_run` 150, `tolerance` 3 px. On the 54 hand-traced c2 lines (the tracing tool's
padded, constant ends left out: `collect_ground_truth.py` pads with `np.interp`) the longest stretch of
151-column fits flatter than 0.08 is 95 columns, so 150 leaves a margin, and the filter drops not one
column of them. Left in, the padded ends of two lines (10 Sep 16:30 from column 1927, 11 Sep 11:00 from
2251) are found: level tails by construction.

**Where it acts.** Only on CACO-05 (no `waterline_station.conf`), only when `level_run_filter.json`
is in the waterline folder (installed 7 Dec 2026, after the two runs below), on both contour runs of the
cron (the station's and the model-only DEM series). The contour file is rebuilt from the whole archive
every run, so from the first run with the file the maps, the ground file and the whole-archive and
7-day DEMs leave the level runs out of every c2 line, old ones included; the dated DEMs, change maps
and final weekly frames made before keep theirs. The detections in `archive/processed_timex` are not
changed, and `survey_products.py` (the survey dates, the blind date among them) does not use it.
**To stop it:** `touch level_run_filter.off` in the waterline folder (logged as off); remove that file
to use it again. A settings file extract cannot read stops the contour step loudly (`ERROR: contour
extraction failed`, the maps not regenerated) until it is fixed or switched off; `test_level_runs.py`
checks that the installed file loads. With `--include-no-signal` it is not applied (a NOTE says so). Without `level_run_filter.json` the cron and extract are as before (to the byte:
`test_level_runs.py`, `test_station_overlay.py` part a).

**The test before production** (`diagnostics/c2_nearfield/level_runs_test.sh`, read-only, on CACO-05):
the station's own contour step on the c2 lines of a range of UTC days (default the 14 days before
today), as it is and with the candidate settings, then the consistency filter and the c2 map of the
range for both; per line, what the filter drops (`frames.csv`) and pictures of the lines it cuts most
(red dropped, green kept, grey already left out); the hand-traced lines (must lose nothing); and on
the station's own detections of the 11 Sep frames, the row error of the columns it drops against
those it keeps. Everything goes to `/tmp/c2level` (last run's results removed first) and
`/tmp/c2level_results.tgz`; a run that stops packs nothing and exits 1. It refuses a range holding any of
22-24 Oct 2024 (the blind date and the days either side).

    cd /mnt/I2Rgus_Data/waterline && nohup bash diagnostics/c2_nearfield/level_runs_test.sh > /tmp/c2level_run.log 2>&1 &

**First run** (CACO-05, 7 Dec 2026, the c2 lines of 23 Nov-6 Dec, 199 lines; the filter as merged in
#113, with every shortened line still held to 50%):
- The 54 hand-traced lines: 0 columns dropped. On the station's own detections of the 12 hand-traced
  11 Sep timex frames the 52 columns it drops have a median row error of 17.6 px, the 24,891 it keeps
  7.0 px.
- 18,624 columns dropped from 85 lines (5.7% of the columns kept today), 73% of them in the near (right)
  30% of the picture. The overlays show what it was for: 29 Nov 15:30 follows the water's edge on the left
  half, then runs level out over open water (most of that already no-signal or straight; the filter took
  the last 147 columns); 5 Dec 14:30 runs level while the lower edge of the bright swash band slopes on
  below it, so a strong edge (99% Has_Signal there) does not make a level run real. The one doubtful cut
  is a 277-column level bridge in the middle of a good line (5 Dec 12:15, fog).
- The consistency filter then had less to do: 3 lines dropped (5 without), 25 trimmed (44), 3.9% of the
  points (5.7%), 0 unclear column bins (16).
- The map went from 174 to 146 lines. 8 lines (29 Nov 15:30 and 16:00, 1 Dec 16:30 and 16:45, 2 Dec 12:00,
  3 Dec 14:00 and 16:00, 4 Dec 19:45) lost 48-276 flat columns and fell to 43-49% coverage, under
  `--min-coverage`, and with them their left parts (on 29 Nov 15:30, checked by eye, good shoreline):
  hence the partial-line floor above. 5 Dec went as a whole
  in the tide-direction check: 10/14 (71%) without the filter, 9/13 (69%) with it, against 70%. That day
  was at the limit anyway (fog; on 14:30 the line jumps from the upper to the lower edge of the bright
  band), and over the judged days the agreement went up, 98/118 (83.1%) to 95/112 (84.8%), with 2 Dec
  70% -> 79% and 3 Dec 83% -> 91%.
- Short flat pieces remained on the map (dashes above the band right of centre, a short level end at the
  bottom right): under `min_run`. The test now lists the level pieces of about 70 columns or more that the
  filter keeps (31-column fits; at least 80% of the piece kept after the filter, so not the edges of a
  stretch it dropped), in `short_pieces.csv`, each with its offset from the rest of its line nearby and
  its gap to it, and draws the most seaward, then those standing alone (`short_*.jpg`, the piece in
  magenta). The hand-traced lines have 11
  such pieces, at -35, -12 ... +6 px from their line: a rule for stray pieces would have to sit well
  beyond 35 px seaward. Not yet decided: the second run shows what the remaining ones are.

**Second run** (CACO-05, 7 Dec 2026, the same lines; with the partial-line floor, #114):
- The map: 154 lines (174 without the filter, 146 in the first run). 8 frames kept only by the
  partial-line floor (`Kept (shortened by level runs)`); the coverage skips back to 5, as without the
  filter. The 20 lines still out: 5 Dec as a whole (tide-direction check, 69%: above) and one staircase.
- Tide-direction agreement over the judged days 99/117 (84.6%) against 98/118 (83.1%) without the filter
  (2 Dec 70% -> 75%, 3 Dec 83% -> 92%, 4 Dec 91% -> 86%).
- The consistency filter: 3 lines dropped (5 without), 23 trimmed (44), 3.7% of the points (5.7%), 0
  unclear column bins (16).
- The hand-traced lines: 0 columns dropped; on the 11 Sep detections 17.6 px median error dropped against
  7.0 px kept, as before.
- Short level pieces the filter keeps: 47 in 39 lines, only 1 more than 20 px above the rest of its line
  and 1 standing apart: on their lines, as the hand-traced lines' 11 are, so no rule for stray pieces.
  Left on the map: gently sloping ends above the band right of centre (not level), and short level ends
  under about 225 columns (a 151-column fit at the end of a line still takes in the sloping line).

**Switched on** 7 Dec 2026: `level_run_filter.json` in the waterline folder, the candidate settings
above (`test_level_runs.py` checks it loads and is one of the candidates). Other stations (with a
`waterline_station.conf`, e.g. CACO-06) do not use it.

**The level-end rule (built 7 Dec 2026; off until tested).** On the first map with the filter on (28 Nov-
4 Dec, 144 lines) short level ends were left at the near (right) end of some lines. `short_pieces.csv`
of the second run: 18 of the 199 lines ended with a level piece on the right, 62-172 columns, 0-22 px
above the rest of the line; 12 had one at the far (left) end, at column 0 (55-83 columns, rows 130-170,
-5 to +14 px: where the far beach runs nearly level in the picture); 17 in the middle, on their lines. None
of the 11 short level pieces of the 54 hand-traced lines is at an end (all in the middle). So, optional
in the settings file (all three keys or none), `end_side` "right", `end_window` 31, `end_min_run` 40:
after the long runs, a level run of the 31-column fits holding the line's last kept column on that side,
with at least 40 kept columns (80% of the run up to the line's end kept, so a flat end that runs on into
columns not kept still counts), is dropped too (`level_filter`; with the widening along the level line,
level ends from about 45 columns where they join the line smoothly, about 55 where it steps to them).
A line that then fails the staircase check is skipped, as with the long runs. The log has a `Trimmed (level ends)` line; a
line it shortens counts for the partial-line floor as with the long runs. The candidate is
`diagnostics/c2_nearfield/level_run_filter_ends.json`; the hand-traced lines lose nothing with it. To
test it read-only on CACO-05:

    SETTINGS=$PWD/diagnostics/c2_nearfield/level_run_filter_ends.json nohup bash diagnostics/c2_nearfield/level_runs_test.sh > /tmp/c2level_run.log 2>&1 &

and to switch it on, `level_run_filter.json` becomes that candidate. Tests: `test_level_runs.py`
(`test_ends`: the keys and their refusals; a level end on the right dropped, on the left, in the middle,
under ~45 columns or under 80% kept not; one before columns not kept; the hand-traced lines; extract end
to end with its own log line).

**Test run of the level-end rule** (CACO-05, 7 Dec 2026, the c2 lines of 23 Nov-6 Dec, 199 lines,
`SETTINGS=.../level_run_filter_ends.json`): 2,800 columns dropped as level ends from 30 lines (more than
the 18 right-end pieces of `short_pieces.csv`: the ends whose flat runs on into columns not kept count
now); the map 154 lines, as without the rule (9 kept by the partial-line floor, 8 before); the
hand-traced lines 0 columns dropped; 5 Dec as before (69%). On the map the level end at the bottom right
and the short level stubs at the right edge are gone; the gently sloping ends above the band right of
centre stay (not level).

**Switched on** 7 Dec 2026: `level_run_filter.json` is the ends candidate
(`diagnostics/c2_nearfield/level_run_filter_ends.json`). To go back to the long runs only, without
stopping the filter: put `level_run_filter.json` back to `diagnostics/c2_nearfield/level_run_filter.json`.
The read-only test's maps are drawn with `--no-bands`, as the cron's are.

Tests: `test_level_runs.py` (the settings file and its refusals; synthetic lines: a sloping line, a
level tail, a level piece over open water, a short level stretch, a detector `--step`; the hand-traced
lines; extract end to end, with and without the option, against main's extractor byte for byte, the
trimmed count exact) and
`test_station_overlay.py` part j (both contour runs, the off switch, never with a station file). An
independent review on a copy of the station found no serious bug; its findings (the end's half-window
held to the tolerance, the trimmed count, the test script's stops and date checks) are fixed, each
with a test. A second review, of the partial-line floor, found that it was granted on the columns
before the staircase trim (so a line the staircase check leaves under 50%, or drops, could get it) and
that the short-piece list could hold the edges of stretches the filter had dropped; both are fixed,
the first with tests (a staircase frame, a frame under 50% only through the straightness test, a
partial line with a level stretch, `--partial-min-coverage` over `--min-coverage`) that fail without
the fix.

## 3. Survey-date products (`survey_products.py`)

One command per survey date builds the waterlines, a filtered copy, a DEM (+ GeoTIFFs), maps
and the comparison with that date's survey, with an independence label and its reason.
Output: `/mnt/I2Rgus_Data/survey_products/<date>/` (`README.txt`, `compare/`, `dem/`,
`maps/`, `waterlines/`, `provenance.json`) and, with `--summary`, `summary.txt/.csv/.png` at
the root. Full documentation: `surveys/README.md`.

**Labels.** INDEPENDENT: nothing in the chain was fitted to or placed with this survey.
CROSS-VALIDATED: fitted on other data from the same source, held out. PARTLY-CIRCULAR: some
step used this survey. CIRCULAR: pointing or offsets fitted to this survey. A comparison is
never labelled better than its weakest step, and the reason is printed next to the label.

Sign convention everywhere: **DEM (or waterline) minus survey; negative = the camera product
is LOW.**

### 3.0 Pass rule (set 5 Nov 2026, before the rebuilds of the 2025 dates)

Set by the owner on 5 Nov 2026, before any number of the rebuilds that follow was read, and
fitted to no survey. Amended the same day, still before any rebuild number was read, after an
independent check of its first version (`69304b3`): the record's 2025 rows, the day check's
circularity and what the report can compute. The numbers are this entry's, not the code's: a
constant named here that changes in the code does not change the rule. A later change is a new
dated entry under this one and judges only surveys none of whose comparisons was read before
it; a result is judged by the rule in force when it was first read.

**What it judges.** Every DEM - survey and waterline - survey comparison of a survey-date
build, separately for the DEM and for the waterlines. A verdict is that build's (its commit,
output root and options), not its date's: a pointing-corrected or C = 0 build in another root
is judged apart, and its pass is not the default build's.
- INDEPENDENT or CROSS-VALIDATED: judged as below.
- PARTLY-CIRCULAR or CIRCULAR: it can only FAIL; if tests 1-4 hold it is NOT JUDGED. The label
  is the build's as first read: a surveys.csv `label_override_reason` added after that does not
  count.
- A fix found from a comparison: a change made after a comparison was read and found from it (a
  pointing, lens, setup, detector or filter change found from its residuals) makes every later
  comparison of the changed product with that survey PARTLY-CIRCULAR, whatever label its report
  prints. The waterline filter's day check was found from the Jan 2025 lidar comparison
  (section 2.1), so every build of 2025-01-23 since 15 Oct 2026, the rebuild included, can only
  FAIL against the Jan lidar, the DEM and the waterlines alike.
- A [SYNTH] fixture build is NOT JUDGED (it tests the pipeline, not the beach).
- Fewer than 10 values, pooled or for a camera, are NOT JUDGED (`MIN_BAND_N`,
  `survey_compare.py`). Values are counted as the report's "(few)" mark counts them: DEM cells
  or survey points for the DEM; for the waterlines, frames (distinct survey points against
  isolated points), never line points. Tests 3 and 4 count values the same way.

**The numbers read.** All from the comparison's own report (txt or json), each as it prints
it, to 0.001 m: for the DEM over every compared cell or point (not the fully covered cells
alone); for the waterlines over the frames the DEM gridded at the build's own C (not the frames
it left out, nor the C = 0 sensitivity). Waterlines against RTK transects are read on the
report's above-the-floor rows only (`SURVEY_FLOOR_MARGIN` 0.10 m, `above_floor_summary`): the
transect points whose line lies at least 0.10 m above their transect's lowest shot, 3 of them
to a frame, as a line below it can only read low (section 3.3). Those rows give a median and
NMAD, pooled and per camera, and no bands and no interval: tests 4 and 5 are not applied to
them, and the all-frames bands and strata are not read in their place.

**The five tests.**

1. Level: |median| <= 0.10 m, pooled and for each camera.
2. Scatter: NMAD <= 0.20 m, pooled and for each camera.
3. The cameras agree: |median c1 - median c2| <= 0.10 m, when each has 10 or more values.
4. No elevation band is off: no 0.5 m band of survey elevation holding 10 or more values has a
   median beyond +/-0.15 m (the DEM's day test limit, `--max-day-offset 0.15`, section 2.3a).
   The report's bands pool both cameras, so test 4, like test 3, is judged on the pooled values.
5. The uncertainty: where the report gives a 95% interval of the median, it lies within
   +/-0.10 m. For the DEM: the INTERVAL line (pooled) and the UNCERTAINTY table's camera rows,
   on 5 or more alongshore stretches of >= 50 m (section 2.4a). For the waterlines: the strata's
   `all frames` row (one value per frame, pooled only, on 5 or more camera-days; section 4.9),
   read with that row's own median. An interval the report calls too narrow (errors correlated
   over the whole stretch), or whose stretches it resampled as if independent, is no interval.

A test not applied (a camera under 10 values, no band of 10, no interval) is not failed. The
interval holds only the errors that differ from one stretch or camera-day to the next (section
2.4a); an error every cell shares moves the median, not the interval, so test 1 is the only
test of it.

**Verdict**, for the DEM and for the waterlines of a build:
- FAIL: any of tests 1-4 fails, pooled or for a camera.
- PASS: tests 1-5 hold.
- PASS, NO INTERVAL: tests 1-4 hold and test 5 has no interval to read, whatever the reason the
  report gives (too few stretches or camera-days, none for these values, not computed): a pass
  on the numbers, not on their uncertainty.
- UNDECIDED: tests 1-4 hold but an interval reaches beyond +/-0.10 m.
- NOT JUDGED: as above (too few values, a fixture build, or a circular comparison whose tests
  1-4 hold).

A pooled pass does not pass a camera that fails: the DEM's verdict, and the waterlines', is the
worst of the pooled and per-camera ones, in the order FAIL, UNDECIDED, PASS, NO INTERVAL, PASS.

**The record before the rule** (read before it was set, so not a test of it):

| comparison | label | numbers | tests failed | verdict |
|---|---|---|---|---|
| 2025-01-23 DEM - Jan lidar, the owner's build of 15 Oct 2026 | INDEPENDENT | pooled +0.023 m, NMAD 0.271 m; c1 -1.799 m, c2 +0.117 m (section 2.1, before; c1's snow) | 2 (pooled), 1 (c1, c2), 3 (split 1.916 m) | FAIL |
| 2025-01-23 waterlines - Jan lidar, the build of 15 Oct 2026 | INDEPENDENT | c1 -1.826 m, c2 +0.099 m (section 2.1, before) | 1 (c1), 3 (split 1.925 m) | FAIL |
| 2025-01-23 DEM - Jan lidar, the 15 Oct lines through the Oct 2026 day check and cross-shore rule, built here | PARTLY-CIRCULAR (the day check was found from this comparison, section 2.1) | pooled +0.044 m, NMAD 0.218 m; c1 -0.218 m (52 cells), c2 +0.131 m (106) (section 2.1, after) | 2 (pooled), 1 (c1, c2), 3 (split 0.349 m) | FAIL |
| 2025-01-23 waterlines - Jan lidar, the same, built here | PARTLY-CIRCULAR (the same) | c1 -0.180 m (16 frames), c2 +0.135 m (21) (section 2.1, after) | 1 (c1, c2), 3 (split 0.315 m) | FAIL |
| 2025-03-06 DEM - Mar lidar (c2), the build of 15 Oct 2026 | INDEPENDENT | -0.293 m (section 2.1, before) | 1 | FAIL |
| 2025-03-06 DEM - Mar lidar (c2), the same lines through the Oct 2026 filter, built here | INDEPENDENT | -0.288 m, 249 cells, ~3 stretches, no interval (sections 2.1, 2.4a) | 1 | FAIL |
| 2026-09-29 waterlines - RTK, C = 0.037 | CIRCULAR (C fitted to these shots) | above the floor -0.069 m on 7 frames (section 3.3) | - | NOT JUDGED (under 10 frames) |
| 2026-09-29 waterlines - RTK, C = 0 build | INDEPENDENT | -0.330 m on 12 frames, every one below the lowest shot: none above the floor (section 3.3) | - | NOT JUDGED (no frame above the floor) |
| 2026-09-29 DEM - RTK | CIRCULAR at C = 0.037, INDEPENDENT at C = 0 | 2 cells (C = 0.037), 3 (C = 0) (section 3.3) | - | NOT JUDGED (under 10 cells) |

The first results read under the rule are the rebuilds of 2025-01-23 (PARTLY-CIRCULAR for the
day check: it can only FAIL) and 2025-03-06 (judged) with the code of 5 Nov 2026 (detector
v6.11 with its partial lines, pointing rule version 11), in their own output root,
`/mnt/I2Rgus_Data/survey_products_2026-11-05`; the builds of 15 Oct 2026 stay in the default
root for the comparison of the two. Their verdicts are recorded, when they are read, in a new
dated entry under this one, with each build's commit, output root and options.

#### 3.0a The first verdicts under the rule: the 2025 rebuilds (read 6 Nov 2026)

Judged by section 3.0 as set on 5 Nov 2026 (unchanged since `ba424bb`), on the first reading of
these builds' numbers.

**The builds.**
- Output root `/mnt/I2Rgus_Data/survey_products_2026-11-05`. The run script (`~/rebuild_2025.sh`,
  given to the owner on 5 Nov) runs
  `python3 survey_products.py --date 2025-01-23 --output-root /mnt/I2Rgus_Data/survey_products_2026-11-05`,
  the same with `--date 2025-03-06`, then
  `python3 survey_products.py --summary --output-root /mnt/I2Rgus_Data/survey_products_2026-11-05`
  (the run log shows all three exiting 0). Each build's README.txt gives its rebuild line, made
  from the settings its outputs were built with and listing every option that changes the result
  and is not at its default:
  `/usr/bin/python3 /mnt/I2Rgus_Data/waterline/survey_products.py --date 2025-01-23 --output-root
  /mnt/I2Rgus_Data/survey_products_2026-11-05` (and `--date 2025-03-06`): no other such option.
- Settings: C = 0.037 (fitted to the 2026-09-29 RTK), era adcp.
- Run on the NUC on 5 Nov 2026, 21:35-21:55 CST (built 2026-11-06T03:47:09Z and 03:54:53Z).
  Both exited 0 with status complete (729 s and 463 s).
- Commit: `4a9e644d058c7c9ff0e49fa7f554f9c2a39e29ab` for both builds. Each README.txt says
  "every output was built at commit 4a9e644... with the scripts as committed".
- Frames used (README.txt `WHAT WAS USED`):
  * **Jan.** Photos 18-23 Jan, 57 per camera. The waterlines the DEM was given (after the merge
    and the filter) are on 18-21 Jan: c1 17 (10 / 4 / 1 / 2 a day), c2 24 (3 / 10 / 3 / 8). The
    filter's day check left out 22 Jan for both cameras (c1 10 lines, c2 2). The DEM left out 4
    frames with Hs > 1.5 m and gridded 37 (c1 16, c2 21) on 3 days.
  * **Mar.** c2 only (station CACO04), 70 photos of 3-9 Mar. The waterlines the DEM was given are
    on 4, 8 and 9 Mar only (10 / 8 / 10); none on 3 Mar or on 5-7 Mar, the lidar's day included
    (see "Where 3 and 5-7 Mar went" below). The filter dropped no March
    line. The DEM's day test left out 4 Mar, "+0.429 m from the DEM of
    the kept days", and warned: "the day test could not judge every camera-day -- kept over the
    limit without being judged: c2 2025-03-08". It gridded 18 frames on 8-9 Mar.
  * Both lidars lie 2 days outside the days of the frames gridded.

**The numbers** were read from the root `summary.txt`. `survey_products.py --summary` copies
them, unrounded, from each `compare/<date>_<survey>_comparison.json` (`summary_comparison`) and
prints them to 0.001 m as the report does (`summary`). Its "lines" value is the report's headline: the frames the
DEM gridded, at the build's own C, not the C = 0 sensitivity.

| comparison | label as the rule judges it | numbers | tests failed | verdict |
|---|---|---|---|---|
| 2025-01-23 DEM - Jan lidar | PARTLY-CIRCULAR (the day check, the fix clause; it prints INDEPENDENT) | pooled +0.044 m, NMAD 0.218 m, 159 cells; c1 -0.218 m (52 cells), c2 +0.131 m (106) | 1 (c1, c2), 2 (pooled), 3 (split 0.349 m) | FAIL |
| 2025-01-23 waterlines - Jan lidar | PARTLY-CIRCULAR (the same) | pooled -0.026 m (37 frames); c1 -0.180 m (16 frames), c2 +0.135 m (21) | 1 (c1, c2), 3 (split 0.315 m) | FAIL |
| 2025-03-06 DEM - Mar lidar (c2) | INDEPENDENT | -0.288 m, NMAD 0.255 m, 248 cells | 1, 2 | FAIL |
| 2025-03-06 waterlines - Mar lidar (c2) | INDEPENDENT | -0.265 m (18 frames) | 1 | FAIL |

- **Not read.** The per-camera NMADs, the waterlines' NMAD, the bands (test 4) and the intervals
  (test 5) are not in `summary.txt`. None of them can change a FAIL.
- **Counts.** All counts are 10 or more: frames for the lines, not line points. Mar's c1 has no
  photos, so test 3 is not applied there.
- **The Jan label.** Jan could only FAIL, and it does under either label.

**What the verdicts mean.**
- **March.** This build of 2025-03-06 (c2) fails both of its judged comparisons: the DEM is
  0.288 m low and the lines 0.265 m low. The verdict is this build's (its commit, root and
  options), not the date's.
- **January.** The Jan comparisons could only FAIL. They fail test 1 on both cameras and test 3
  on the camera split.
- **What a change found from these residuals can still be tested on.** Such a change might be to
  the pointing, lens, setup, detector or filter. By the fix clause it makes every later
  comparison of the changed product with that lidar PARTLY-CIRCULAR, for 2025-01-23 and
  2025-03-06 alike: such a comparison can still FAIL the change, but never pass it. Only these
  can pass it:
  * the blind 2024-10-23 product (section 3.5), for the DEM only;
  * the 2026-09-29 RTK where its label allows (section 3.3: CIRCULAR at C = 0.037);
  * surveys not yet read.

**Facts beside the verdicts** (not causes):
- **Jan reproduces the earlier rebuild.** It matches the record's "built here" rows (section
  2.1, after) to 0.001 m in every per-camera median and count (52 / 106 cells, 16 / 21
  frames). Mar's median is the same, -0.288 m, on 248 cells against 249.
- **No partial lines in this era.** Partial lines (detector v6.11, section 2.9) cannot occur in
  these builds. `detect_original_view.py` passes `--min-signal-fraction 0.15`, and the detector
  tries a partial line only below that fraction. There its run, a subset of the signal columns,
  can never reach `PARTIAL_MIN_FRACTION` (0.30). So "detector v6.11 with its partial lines" in
  section 3.0 describes the code, not these builds: their lines are whole lines, as before v6.11.
- **Against section 3.1's expectation.** It expected c1 -0.29 to -0.24 m and c2 +0.02 to
  +0.07 m. The lines read c1 -0.180 and c2 +0.135 m: 0.060 and 0.065 m above the top of their
  ranges. Their split, 0.315 m, is inside the 0.26-0.36 m the expectation implies.
- **The setup in March.** At C = 0 the same March line points read -0.489 m. The setup at
  C = 0.037 raises them 0.224 m, to -0.265 m. Jan at C = 0: c1 -0.345, c2 -0.074 m (-0.180 and
  +0.102 m with it, on the shared points).
- **March's frames.** March's DEM rests on 2 days of frames (8-9 Mar), 2-3 days after the
  lidar. The only earlier day with frames, 4 Mar, was left out by the day test at +0.429 m from
  them. The test could not judge 8 Mar and kept it over the limit (README.txt, above).
- **Where 3 and 5-7 Mar went** (`2025-03-06/waterlines/`, read 6 Nov 2026):
  * **The detector.** It ran on 10 photos on each day of 3-9 Mar and discarded 3, for low mean
    confidence: 1 on 6 Mar, 2 on 8 Mar (`c2/processing.log`).
  * **The merge.** It dropped no frame for a missing wave record (`no_setup_frames.csv` holds
    only its header).
  * **The contour extraction.** `extract_elevation_contours.py`'s tide-direction agreement test
    (`--min-tide-agreement`, default 0.70) rejects a whole camera-day (local date) with at least
    5 counted transitions when the line moves with the tide on fewer than 70% of them. A
    transition is a pair of consecutive frames at most 90 min apart, with a tide change over
    0.05 m and enough shared columns. It rejected 3 Mar (5 of 9,
    56%), 5 Mar (6 of 9, 67%), 6 Mar (5 of 8, 62%) and 7 Mar (3 of 7, 43%): "dropped 76805
    point(s) from 4 camera-day(s)". It kept 4 Mar (7 of 8, 88%), 8 Mar (6 of 6) and 9 Mar (9 of
    9). No frame was skipped for coverage or a tide gap. It wrote 58,915 points from 28 frames.
  * **Together.** Of the lidar day's 10 photos, the detector kept 9, and the agreement test then
    dropped all 9. Of the three days the agreement test kept, the DEM's day test kept two:
    9 Mar, and 8 Mar, which it kept over the limit without judging it.
- **The sea horizon against the calibration over each window** (README.txt): Jan c1 tilt/roll
  +1.54 / +0.35 deg (71.2 px, 6 clear days), Jan c2 +0.43 / -0.47 deg (31.1 px), Mar c2
  +0.33 / +0.17 deg (21.5 px, 5 clear days).
- **Read after the comparison.** The frame and day facts above were read after the comparison's
  residuals. This entry does not change the rule. A change suggested by them comes after the
  residuals were read: to the day test, the tide-direction agreement test, the frame
  selection or the pointing, for example. Whether the fix clause covers it is for that change's
  own dated entry to argue. The safe test of it is a survey not yet read.

### 3.1 2025-01-23: Jan 2025 lidar (c1 + c2, 18-23 Jan)

**Label: INDEPENDENT.** Calibration `CACO03_<cam>_20250123_EO` solved from GCPs surveyed that
day, not from the lidar; the detection search envelope is placed with the **March** lidar;
water level and waves from the ADCP; C fitted in 2026 to other data.

| what | data | number | reproduce |
|---|---|---|---|
| DEM - Jan lidar | [SYNTH] fixture photos rendered from the lidar with the ADCP water level and the setup planted | median -0.043 m, NMAD 0.062, n 526 cells (c1 -0.035 on 176, c2 -0.047 on 344) | fixture build (scratch fixture, not shipped) |
| Waterlines - Jan lidar | [SYNTH] | -0.036 m on 100 frames (c1 -0.039, c2 -0.033) | same |
| Same lines without setup (C = 0 sensitivity) | [SYNTH] | -0.204 m (c1 -0.215, c2 -0.193) | same |
| Fixture's expected answers (from its README) | [SYNTH] | detector with setup: lines c1 -0.035, c2 -0.028 m; DEM -0.034 m. The build lands within 0.01 m of them | - |
| Earlier check of the REAL photos (pointing_fix_figure.py, same GCP calibrations, NO setup, unfiltered) | [REAL], run on the NUC before this PR; itself PARTLY-CIRCULAR (its envelope came from this lidar) | printed "lidar - water level at the waterline" c1 +0.46 m (NMAD 0.19), c2 +0.15 m (NMAD 0.23), i.e. **waterline - lidar c1 -0.46, c2 -0.15 m: the lines read LOW** | held in `survey_products.py` PRIOR_CHECKS |
| Forcing for the window | [REAL] ADCP | setup median 0.291 m (daytime 0.281), range 0.147-0.708 m at C = 0.037 | `historical_forcing.py --start 2025-01-18 --end 2025-01-23 --output-dir <dir>` (the build's window; line `Setup in window` of `forcing_report.txt`) |

**[NUC] What to expect from the real photos.** With C = 0.037 each line keeps 0.6-0.8 of its
~0.28 m setup once re-projected, so, unless the new search envelope changes the detections,
waterline - lidar about **c1 -0.29 to -0.24 m, c2 +0.02 to +0.07 m**. The build's README
gives its own expectation from its paired C = 0 sensitivity. A ~0.3 m difference between
the cameras, measured over the same hours, points at the pointing or the lens model, not at
C. The ADCP-era still-water question (section 4.1) may move both by a few centimetres.

```
python3 survey_products.py --date 2025-01-23 --dry-run     # photos per day, files found, label, run time
python3 survey_products.py --date 2025-01-23               # 45 min here (120 photos, 20-25 s each); the NUC prints its own rate as it runs
```
Read: `/mnt/I2Rgus_Data/survey_products/2025-01-23/README.txt` (COMPARISON AND ITS LABEL:
`DEM - survey`, `waterlines - survey`, `by camera`, `without the wave setup (C = 0...)`,
and the expectation line), then `compare/2025-01-23_jan_lidar_comparison.png`.

### 3.2 2025-03-06: Mar 2025 lidar (c2 only, 3-9 Mar)

**Label: INDEPENDENT.** Calibration `CACO04_c2_20250219_EO` (GCPs), envelope from the
**January** lidar, ADCP water level and waves. c1 has no photos on the NUC for this period.

| what | data | number |
|---|---|---|
| DEM - Mar lidar | [SYNTH] fixture | median -0.034 m, NMAD 0.057, n 1,263 cells |
| Waterlines - Mar lidar | [SYNTH] | -0.026 m on 63 frames |
| C = 0 sensitivity | [SYNTH] | -0.243 m |
| Fixture's expected answers | [SYNTH] | detector with setup: lines -0.026 m; DEM -0.034 m: matched |

**[NUC]** No earlier real number exists for March. `python3 survey_products.py --date 2025-03-06`
(26 min here, 70 photos). Read `2025-03-06/README.txt` and
`compare/2025-03-06_mar_lidar_comparison.png`.

On the static synthetic beach the per-day medians drift by ~0.09 m (Jan) and ~0.17 m (Mar)
over the week, and two days at the same elevation differ by ~0.13 m: a day-to-day difference
below ~0.15-0.2 m on the real dates is not by itself evidence of beach change.

### 3.3 2026-09-29: RTK check shots of 29 Sep 2026 (live station, window 26 Sep - 2 Oct)

**Label: CIRCULAR with the station's C = 0.037**, because that C was first fitted to these
very shots (`survey_products.py` SETUP_FITS; recognised by content, name, coordinates or
date). The comparison then cannot test the setup or the overall level, only the spread over
the elevations the survey covers. **A build with C = 0 is INDEPENDENT** (nothing else in its
chain used the shots).

| what | data | number |
|---|---|---|
| Waterlines - RTK at C = 0.037 (CIRCULAR) | [REAL] live rows 29 Sep - 2 Oct (the sandbox copy starts 29 Sep) and the RTK | median -0.127 m, NMAD 0.098, 16 frames (c1 -0.164 on 10, c2 -0.121 on 6) |
| Where the survey stops | [REAL] | the transects end at their lowest shot, +1.17 to +1.80 m; 6 of 16 frames lie below it, where a line can only read low. Over only the lines >= 0.10 m above it: -0.069 m on 7 frames (too few to be an estimate) |
| DEM - RTK | [REAL] | n 2 cells: too few (the DEM hardly reaches the transects) |
| C = 0 build (INDEPENDENT) | [REAL] | waterlines - RTK -0.330 m on 12 frames (c1 -0.389 on 7, c2 -0.272 on 5); **all 12 lie below the lowest shot, so this is biased LOW by construction**; DEM n 3 (too few) |
| Same frames both ways (paired) | [REAL] | -0.330 m without the setup, -0.108 m with it (12 frames) |
| Repo tool on the whole 29 Sep - 5 Oct week (`compare_rtk.py`), this PR's filter, C = 0.037 | [REAL] | RTK - waterline +0.140 m over 23 frames (c1 +0.138 on 16, c2 +0.140 on 7); trend with water level: offset = +0.578 - 0.466 x level (the signature of the survey floor) |
| Same tool on the unfiltered still-water rows (C = 0) | [REAL] | +0.333 m over 18 frames (c1 +0.369 on 12, c2 +0.291 on 6) |

In the sandbox this date is `partial` (exit 3) only because there is no photo of the window
there (no pointing check, no photo maps); with two real 7 Oct photos standing in it builds
`complete`. Every output of the final builds was made at commit `3c03f0e` (README `software`
line).

**[NUC]** The station has the 26-28 Sep rows (the storm's last day included) and the photos,
so the numbers there will differ from the sandbox's; the product should be `complete`. After a
pull that changes the pointing rule, the same command reruns the pointing step (its version
number changed) and every step whose inputs that changes; each camera's table is followed by
each day's why.

**[NUC] Which days the first NUC build left out, and its README caveats (fixed Oct 2026).** Its
pointing step left out c1 26-28 Sep and c2 26-27 Sep, c2's on a misread horizon: under the rule
of section 4.6 c2 26-27 Sep are kept and c1 26-28 Sep are left out with their measured reason
(UNCONFIRMED, DIFFERENT POINTING, UNCONFIRMED). Its README also said things the DEM did not do.
The STORM caveat said "the frames of 2026-09-28 ... are gridded with the rest", but the DEM gridded
29 Sep - 2 Oct only (c1 28 Sep was left out by the pointing step, every c2 28 Sep frame by the
DEM's wave filter, Hs > 1.5 m); the three HIGH WAVES caveats (27 Sep 11:30, 27 Sep 20:30,
28 Sep 20:00) counted every waterline ("95 after", "4 during") and said the DEM grids "both
sides together", where it gridded 86 frames, all after; and the note on the per-day rows was
printed four times. Both caveats now read the DEM's own record (`dem/<date>_info.json`: its
window, wave filter and rejected camera-days, against the waterline file it read): the STORM
caveat names the tail days the DEM grids and, for each day it does not, why; the HIGH WAVES
caveat counts the frames it gridded and those it left out, before, between, during and after;
spans less than 48 h apart are one caveat; the note is printed once ([SYNTH]
`test_survey_products.py`, test_storm_and_wave_caveats, on a copy of that window's layout). The
comparison's FRAMES line counted the frames the DEM left out from its first GRIDDED day on only
(its photo dates), so on the NUC it said "left out 5" where the DEM's own record says 9 frames with
Hs > 1.5 m; `survey_compare.py` now looks for them over the DEM's whole window
(`window_start`..`window_end`), as the DEM and the HIGH WAVES caveat count them, and keeps its
statistics on the gridded days' frames ([SYNTH] `test_survey_compare.py`,
test_left_out_frames_window).

```
python3 survey_products.py --date 2026-09-29        # ~1-2 min (52-79 s here): no detection, reads the station's contour file
python3 survey_products.py --date 2026-09-29 --setup-coef 0 \
    --output-root /mnt/I2Rgus_Data/survey_products_c0   # the INDEPENDENT C = 0 build, in its own root
python3 survey_products.py --summary --output-root /mnt/I2Rgus_Data/survey_products_c0
```
Read: `2026-09-29/README.txt`, the lines `waterlines - survey`, `WHERE THE SURVEY STOPS` and
`without the wave setup`, and `compare/2026-09-29_rtk_2026-09-29_comparison.png`.

**No unbiased real-data level number exists for the 2026 lines yet.** The RTK walks the
upper beach only; an RTK survey reaching the low-tide line, on days with different waves,
would give one (section 6).

### 3.4 Disabled dates and safety behaviour

| what | data | number | reproduce |
|---|---|---|---|
| 2025-03-19 (no photos, no ADCP) refused | config | exit 2: "Not built. To build it anyway: --force-disabled" | `python3 survey_products.py --date 2025-03-19` |
| 2024-10-23 is BLIND (DEM only): its survey is held by Dr Chris Sherwood for an independent check | [SYNTH] tests, files named like the Oct GCPs planted in every survey folder, the calibration folder, the output root and the current folder | never globbed, stat-ed or opened (a tracer on pathlib, os and open(), and an audit hook on every open and every command run); any look-up of a row of the date raises BlindSurvey (not an Exception: no `except Exception` swallows it); the compare step does not run; status `complete`; README and provenance say "blind: the survey is held by Dr Chris Sherwood (USGS) for an independent check; nothing in this build read it"; `--summary` lists it as `blind (DEM only)`; as a backstop, a runtime guard (an audit hook) refuses, in survey_products.py's own process, a Python-level open for reading of any `.csv`/`.txt`/... named like a survey of that date (by its name or the name a link points to; the in-process photo scan, run before any step is handed the photo folders, is stopped by a photo-named link to one), and no step is started with such a file as an argument; NOT covered: readers that open files in C (pandas' default CSV engine, OpenCV) and the steps' own processes, safe only because no look-up ever hands them such a path | `test_survey_products.py` (test_blind_and_calibration) |
| One calibration variant per root (`--eo ... --calibration-variant NAME`) | tests | a variant build outside a root named `<root>_NAME`, a table build in a root holding a variant, a missing `--eo` file (never the table's instead), an `--eo` file whose stated acceptance is FAIL (`NOT DELIVERED`, `# acceptance: FAIL`), or (on a blind date) states none: each refused, exit 5, nothing written; another calibration (by sha256) in the same root: refused without `--replace`; `--eo` without `--calibration-variant` or with `--all`: exit 6 | same |
| Another C in a root that holds a build | [SYNTH] tests + refreshes over copies of the real C = 0 and C = 0.037 2026 builds | refused, exit 5, nothing changed, no lock left; the message names the root that C belongs in (`<root>_c<C>`, the base root for the station's C); a root whose name gives it to the refused C although it holds another (a root without suffix holding a C = 0 build; a `..._c0` root holding C = 0.037) is said to hold that other C, and the run is given a root beside it (`<root>_c<C>`), never the same root; the same in the dry run, the compare-step warning, the CIRCULAR caveat and the end-of-run REPLACED line; `--replace` overwrites on purpose | `test_survey_products.py` |
| A `--setup-coef` of unknown origin | tests | exit 5, nothing written, unless `--setup-fitted-to` says where it was fitted | same |
| A usage error (unknown option; a bad `--steps`, `--window` or `--utc-hours`; a negative `--setup-coef`) | tests | exit 6, nothing written: never 2, which means a disabled date | same |
| Two builds of one date at once | tests | the second exits 4 and names the build holding the lock | same |
| `--all` exit code | tests | the worst by severity: failed (1) > refused (5) > busy (4) > partial (3) > 0 | same |
| Rerun on unchanged inputs | [SYNTH] + [REAL] | every step skipped, numbers identical (every date rerun several times on the final code) | rerun the same command |

### 3.5 2024-10-23: BLIND (DEM only), calibrations A and B

The 23 Oct 2024 GCPs are held by Dr Chris Sherwood (USGS) to check our DEM of that date blind.
Two DEMs, each in its own root: **A** with the table's calibration `CACO03_<cam>_20241023_EO`,
solved from those GCPs (his check of A tests the water level, the detection and the setup, not
the camera geometry: PARTLY-CIRCULAR for the geometry); **B** with a calibration made without
them, the 23 Jan 2025 GCP solution of the same mount turned back to the October pointing by
matching photos (c2 directly or through Dec 2024; or the Aug 2024 solution, if Chris sends Aug
photos), its camera position that solution's. B is computed on the NUC, LATER, by the
pre-registered GCP-free procedure `gcpfree_eo.py` (its docstring is the procedure; its gates and
thresholds were fixed on 13-14 Oct 2026, the horizon band and its two window parameters on 14 Oct,
before any run on real October photos; what its makers had seen of A: its EXPOSURE statement), under an outcome rule
the owner pre-registers and commits (`calibration/gcpfree/PREREGISTERED.txt`: both-or-none or
per-camera; the file also pins the photos a run selects, by name, size and sha256). Every run, a
trial too, is made under that committed file (there is no other), so the rule is fixed before the
code solves any photo, and every run is recorded in `calibration/gcpfree/runs/`. Expected before
any run: c1 NOT DELIVERED from the NUC's photos, c2 uncertain.
`survey_products.py` calls B's check INDEPENDENT only when the pinned procedure made it here and
delivered it (`GCPFREE_PINS`: its 'Made by' sha256, its modules and pre-registered constants; the
report beside it with the same B, verdict and file sha256 from a delivery run; true 'rotated by',
'pan change' and 'Position kept from' lines; its run folder this repository's
`calibration/gcpfree/runs/<id>`, under this repository's `PREREGISTERED.txt` unchanged since the
run, from the station's photo folders and the photos it pins, the first delivery run there with
every run's record intact and committed; nothing outside the branch's history (another branch, a
stash, the reflog) holding another pre-registration or run; the B file, report, run.json and
run_report.txt committed once), and only when the B DEM is the pre-registered B BUILD: the
committed tables, every result-changing option as A's build recorded it, the search envelope A's
detection used (path and sha256), A's forcing, one root (`B_BUILD.txt`); anything else is 'NOT the
pre-registered procedure' (or B build), PARTLY-CIRCULAR, and never built or shared under the
procedure's names. What no check can see: a B edited before its first commit with its report and
run.json rewritten to agree by an edit that keeps the 'rotated by' magnitude (a small tilt); a copy
of the procedure run outside this repository (another clone, a copy of the script) before the
pre-registration, or a re-clone after a first run; a branch or stash removed with its reflog; a
trial or cut-off run whose folder was deleted before its commit. Only the sha256s sent to Chris
beforehand (the procedure's before A, the pre-registration's, each B file's when its run ends)
answer those, with the time GitHub received the pre-registration commit: the owner commits AND
pushes `PREREGISTERED.txt` before any run of `gcpfree_eo.py`, a trial included (a commit's own
date is set by the computer that made it; the push time on GitHub is not). B's README (BLIND)
and the share MANIFEST say this plainly -- WHAT THE CODE ENFORCES, WHAT RESTS ON THE OWNER
FOLLOWING THE PROCEDURE, and the PRE-REGISTRATION COMMIT with whether a remote branch this
computer has fetched holds it (`surveys/README.md`, "What the code enforces, and what rests on
the owner").

**Re-pin of 20 Oct 2026: two modules corrected, no number changed.** Two of the procedure's
pinned modules were corrected. The single pin in `GCPFREE_PINS` was replaced in the same commit,
as its comment allows while nothing has run on the station:
* `georectify.pixel_to_ground` and `view_reproject.ground_to_pixel` judged "in front of the
  camera" by the sign of the projective scale. `build_P` divides by `P[2,3] = -R[2].C`, so that
  sign depends on the camera's absolute UTM position. At this site every in-view point was lost
  for a camera aimed at about 95-275 deg, and some points behind the camera were taken as in
  view (review finding C-B3). Both now use the point's depth along the optical axis,
  `R[2].(X - C) > 0` (`georectify.camera_depth`; Hartley & Zisserman 2003, section 6.2.3).
* `georectify.undistort_uv` gives NaN, not a finite wrong pixel, where its 20 passes do not
  converge (forward residual > 0.01 px) or beyond the radius where the lens polynomial folds
  back (C-B7). The fold limit is the one CIRN's UAV-Processing-Toolbox applies ("no folding
  back", `makeRadDist.m`); the Quantitative Coastal Imaging Toolbox's `distortUV.m` (Bruder &
  Brodie 2020) has no such test, its flag marking only points outside the image and points with
  more tangential distortion than the frame's corners.

Neither change moves a number on this station. Over every pixel of the 2448 x 2048 frame, each
of the 8 IO files in `calibration/` was paired with each of the 10 EO files of its camera (20 EO
files in all; 80 pairs), at z = -1, 0.5 and 2.5 m. Every output hashed bit-identical before and
after: `pixel_to_ground`'s X and Y, and `ground_to_pixel`'s U, V and valid flag, on those points
and on points all round the camera out to 3 km. The two files of calibration A
(`CACO03_<cam>_20241023_EO`) were not opened: the NUC check in `surveys/README.md` ("Deploying
on the station") says whether they agree too. The 20 EOs are aimed at 11.9-79.7 deg. Every lens
inverts to 1e-12 px, reaching 0.01 px in 4-5 passes. Each folds at 1.33 x the radius of the
frame's corners or further out, or never folds. `gcpfree_eo.py` and its pre-registered constants
are the same files (sha256 `e97c24f045c5...`, the one the deploy notes send to Chris).
The pin was replaced, not appended: `gcpfree_pin_of` takes the first pin with a given
`gcpfree_eo.py` sha256, so a second pin of the same file would never be read. B's ORDER line
dates the pin by `gcpfree_eo.py`'s sha256, so it still gives that file's first pinned commit
(14 Oct 2026), not this re-pin of its modules. So the holder's record shows the change only when
he is told: before A's DEM is shared, and before any run of `gcpfree_eo.py`, Chris is sent
`sha256sum georectify.py view_reproject.py` with the reason (`surveys/README.md`, "The re-pin of
20 Oct 2026").

| what | data | number | reproduce |
|---|---|---|---|
| The procedure recovers a known turn, and says NOT DELIVERED otherwise | [SYNTH] rendered direction-only worlds (lens and EO files of CACO03), the brief's test turns (c1 -12.5, c2 -13.4 deg pan) | c2 direct: 0.0025 deg from the truth, the Dec chain within 0.0005 deg of it, DELIVERED; c1 with Aug photos: Jan-based B primary, B_aug compared on the beach; c1 when Jan shares nothing with Oct but Aug does: B = the Aug solve (0.002 deg), the Aug position; Oct photos of another world: NOT DELIVERED, no B file | `test_gcpfree_eo.py` |
| The horizon check in a band | [SYNTH] the 'Jan solution' 3 deg of tilt off the world's truth | a perfect B: differential -0.084 / +0.727 deg = the measured expected bias -0.082 / +0.716 (the Jan photos turned by Q): PASS in the band, where a gate around 0 (+/-0.25 / 0.35) FAILED it; B off by 0.8 deg roll or 0.6 deg tilt: FAIL; fog: unavailable. (Found while testing: a turned frame's side has no reference content, whose fill was read as a horizon; fixed before any run) | `test_gcpfree_eo.py` |
| Pre-registration and run history | [SYNTH] temporary git repositories | no pre-registration, uncommitted, changed since its commit, committed but not pushed (its commit on no remote-tracking branch), its rule changed after a (trial) run: refused, exit 2 (a TRIAL too: one camera or other folders, before the pre-registration: refused, nothing solved, no run folder; the `--preregistered` option is gone); `--preregister` pins the 39 photos a run selects (name, size, sha256), and refuses with a station folder missing; a pinned photo removed or of other content (one byte added) after the pre-registration: a run refused before anything is solved, and the dry run says so; one-camera or other-folder runs: TRIAL, recorded in the same runs/, reports only, never a B file; a branch made from before the pre-registration (also with the other branch deleted: the reflog): `--preregister` there refused; the same records cherry-picked onto it (a rebase's copy): nothing foreign; run 1 per-camera: a c2 B and c1's NOT DELIVERED report; a second run without Aug photos and a third run: refused; with Aug photos: c1 solved, c2 kept, a SECOND product (gcpfree-aug); both-or-none with one camera passing: no B file (WITHHELD in its report); an unmounted photo folder, no Oct photo, an empty --aug-dir: refused, never a verdict, and `--dry-run` says beforehand that a delivery run would be refused; a link to A under the Jan EO's name: refused; a photo-named link to a forbidden file: never opened, not even for its size; run.json records the pre-registered constants in effect (their sha256 pinned with the code) and every repository module loaded, with its sha256 | `test_gcpfree_eo.py` |
| Never opened by the procedure | [SYNTH] decoys of calibration A, the calibration history and a GCP file in the test's calibration folder | none opened (an audit hook on every open made through Python, by any module, and a watch on `cv2.imread`, whose C++ reads no audit hook sees; both first shown to see a planted read of the decoy) | `test_gcpfree_eo.py` |
| The pre-registered B BUILD | [SYNTH] a scratch git repository with the tables committed, a fake A product (options, envelope and forcing recorded) | B built as A was: no problem; another `--dem-cell`, `--keep-moved-days` with another `--window`, another `--config`, no A product (`--a-root`), the envelope edited since A's detection: refused (`NOT the pre-registered B build`), the edited envelope also PARTLY-CIRCULAR; an envelope that is A's DEM (its GeoTIFF description: calibration A): PARTLY-CIRCULAR; B's forcing not A's byte for byte: the build stops; B's first build records its root and command (`B_BUILD.txt`), once; a second root: refused; `--share` before that record exists or is committed: refused; an uncommitted TRIAL in runs/: B not (yet) pinned, committed: pinned, its ORDER listing the trial with a NOTE; the first run reset away and a new run committed: NOT the pre-registered procedure (the reflog). A's DEM rebuilt: its first build time kept (`logs/first_built.json`), B's ORDER saying 'first built ... (last rebuilt ...)' and keeping the NOTEs; no A product: a NOTE | `test_survey_products.py` (test_gcpfree_b_build) |
| What each calibration rests on | [SYNTH] B files written by `gcpfree_eo.py`'s own writer, hand-made files in both formats | A: the 23 Oct 2024 GCPs, PARTLY-CIRCULAR for the geometry; the procedure's B traced to Jan 2025: INDEPENDENT; the same B with its tilt edited, another 'Made by' sha256, no report beside it, from a trial run, other modules, no 'rotated by' line, or withheld, and (its report and run.json made to agree with the edit) a 'rotated by' line naming another reference than its report's, a turn its numbers do not bear out (> 0.01 deg), its reference here of other content than the report recorded, or not here, and (the run written by `gcpfree_eo.py`'s own writer in a scratch git repository standing for this one) a copy out of the runs folder, a run under a second pre-registration (another folder or repository, the other rule), a run folder not committed, committed in a nested repository, edited after its commit (report and run.json rewritten: 'changed since its commit'; committed again: '2 commits'), photo folders not the station's (ROOTS patched in the running process: its constants not the pinned ones), a camera position 0.5 m off its reference, a false 'pan change' line, a second delivery run without Aug photos, the pre-registration changed and committed again after the run, the first run's record removed (from the working tree or in a commit) or rewritten as a trial: NOT the pre-registered procedure, never INDEPENDENT, not built or shared as `gcpfree`; NOT seen (said in the docs): a 0.05 deg tilt edit made before the first commit with the report and run.json rewritten; a hand-turned file (estimate_eo_rotation.py notes): traced, PARTLY-CIRCULAR; DELIVERED / DELIVERED-WIDER read as PASS / PASS-WIDER, NOT DELIVERED refused; a stated reference sha256, pan change or kept position the files do not bear out: NOT KNOWN | `test_survey_products.py` (test_gcpfree_b, test_gcpfree_where, test_gcpfree_turn_line, test_blind_and_calibration) |
| A one-camera B, and the procedure's names | [SYNTH] | `--eo c2` alone from a run that did not deliver c1: c1 left out, NOT DELIVERED with its report in the README, KNOWN CAVEATS, provenance and the GeoTIFF description; from a run that delivered c1: refused; B files of two runs, a run-1 B as gcpfree-aug, any other file as gcpfree: refused (exit 5) | `test_survey_products.py` (test_gcpfree_b) |
| A and B told apart once shared | [SYNTH] | B's DEM `2024-10-23_gcpfree_dem.tif` and maps `maps/2024-10-23_gcpfree_waterlines_plan.png`, `_c1`, `_c2` (A's `2024-10-23_dem.tif`, `maps/2024-10-23_waterlines_plan.png`), the plan view titled with the calibration identity; the GeoTIFF description read back: EPSG 6348 and 'calibration variant gcpfree (--eo): c2 CACO03_c2_gcpfree-oct2024_EO.yaml sha256 ... INDEPENDENT; c1 NOT DELIVERED ...'; `--share`: `2024-10-23_A_official_calibration.tgz` and `2024-10-23_B_gcpfree.tgz`, their MANIFESTs naming the calibration and the label, B's holding the pre-registration, the procedure line (run folder, pre-registration, commit), the stated uncertainty, EXPOSURE and ORDER; never written over; refused: a B no longer the procedure's (edited, its pre-registration changed after the run), and any product (A or B) whose calibration file is no longer the one it was built with (sha256 against the provenance and the detection's stamp) | `test_survey_products.py` (test_gcpfree_b) |
| B's stated uncertainty | [SYNTH] the estimator's sets (ultra/H) | rotation max(2 x spread, 4 px): the 4 px floor is above every delivered synthetic B's true error (1.8-3.6 px); those errors were almost all roll (tilt 0.008-0.02 deg), so their millimetre DEM errors say nothing of the term as a tilt, and no synthetic DEM figure is given for it: B's README and MANIFEST state the DEM effect of the rotation term taken as a pure tilt, per range band, from the date's own DEM and calibration (4 px is 0.06-0.09 deg of tilt, which moves waterlines metres at 200-400 m from the camera); inherited position: in the largest of five synthetic position cases, c1 median 0.011 m, p90 0.026 m; c2 0.018 m, 0.086 m (not a bound; the cases were written after A's rows had been seen, and c1's comes from a -0.55 m height case equal to c1's A minus Jan offset: said in EXPOSURE). Neither is a validated bound on real photos. Where the date's DEM gives no tilt table (too few cells with a local slope in a camera's view, even from one-sided differences), the README and MANIFEST say why, not 'no DEM yet' | `gcpfree_eo.py` constants; B's README (`test_survey_products.py` test_gcpfree_b) |
| What Chris is told the checks cannot prove | [SYNTH] test | B's README BLIND section and its MANIFEST: what the code enforces; what rests on the owner (the pre-registration committed AND pushed to GitHub before any run, a trial included; no copy run elsewhere; no history deleted; no B edited before its commit; the clock); the pre-registration commit, said to be on no remote branch when none holds it; A's MANIFEST: none of it. A NOTE when A's DEM was rebuilt, or first built, after B's run began (B's options are A's as last built; said 'first built' when it was) | `test_survey_products.py` (test_gcpfree_b, test_gcpfree_b_build) |
| B's camera position | `calibration/calibration_history.csv` [REAL] | the Aug 2024 and Jan 2025 GCP solutions of the same mount differ by 0.36 m (c1: 0.34 m horizontally, 0.11 m in height) and 1.23 m (c2: 1.08 m, 0.59 m); B keeps the Jan (or Aug) position; B's build uses nothing of the Oct solution | B's README, KNOWN CAVEATS |
| B's build never opens A's calibration file | [SYNTH] tests (audit hook) | none opened | `test_survey_products.py` |
| What Chris is told of B's making | [SYNTH] tests | the procedure's EXPOSURE statement (A's rows seen on 13 Oct 2026 before the design; the synthetic turns are A minus Jan; the position-inheritance cases written five minutes after A's rows were seen, three of them matching c1's A minus Jan offset; A's azimuths read on 14 Oct, the day the horizon band and its two window parameters were set) in every B file, report and run.json, and in B's README BLIND section and MANIFEST; the ORDER, with dates: the procedure's pin (its first commit in `survey_products.py`), the pre-registration (the commit that set the rule in force, every commit of the file with its rule), A's DEM (first built, kept across rebuilds, and last rebuilt; from A's root), the B run and B's commit, every run of the procedure in runs/ with its start; a NOTE when the rule was changed, when A's DEM came before the rule in force was committed or before B's commit, when a run started before the rule, a trial before B's run, a run never finished, no A product was found, or B was built with other code than A; each camera's search envelope with its sha256 | `test_survey_products.py` (test_gcpfree_b), `test_gcpfree_eo.py` (test_runs) |
| A and B built end to end on the synthetic October fixture, at oct-blind's code (before the integration; the rows below it give the integrated code) | [SYNTH] the October fixture (photos of 20-26 Oct, the Chatham transfer, files named like the Oct GCPs planted in the survey, calibration and current folders); clean clones of the branch standing for the station's repository; B made there as on the station (deploy notes B1-B3): `gcpfree_eo.py --dry-run`, `--preregister` (rule per-camera, chosen by the test) and its commit, the delivery run with no option, its run folder committed in one commit, the station's three photo folders bound in a private mount namespace to rendered direction-only photos (plumbing: their turns are the brief's test sizes, not the fixture's pointing); every process under strace -f and an audit hook | gcpfree: the dry run without the folders says a delivery run would be REFUSED; both cameras DELIVERED (exit 0); a second set (c1's October photos share nothing with Jan): c1 NOT DELIVERED, c2 DELIVERED (exit 3); a second pre-registration (both-or-none) made after that run in another folder and committed there: its run is a TRIAL (exit 4), reports only, no B file. A: `status complete`, compare not run, PARTLY-CIRCULAR per camera, `dem/2024-10-23_dem.tif` (808 cells) EPSG:6348 with the calibration identity, plan view titled with it. B, both cameras: complete, INDEPENDENT, `dem/2024-10-23_gcpfree_dem.tif` (609 cells), maps `2024-10-23_gcpfree_waterlines_*`, provenance recording B's commit; B, c2 only (`--a-root`): complete, INDEPENDENT, c1 NOT DELIVERED in the README, provenance, GeoTIFF description and MANIFEST (478 cells); their READMEs carry the procedure line (run folder, pre-registration, commit), the rotation term's DEM effect as a tilt per range band (c2, 0.062 deg: waterlines move 0.5-2.6 m, DEM 0.04-0.12 m at 0-250 m), EXPOSURE and ORDER with dates; the DEM page heading fits. Refused (exit 5, nothing written): the c2-only B before its run folder was committed (saying so), A into B's root, B into A's root, B as `gcpfree2`, a delivered camera left out, B files of two repositories' runs, a B copied out of `runs/`, a B edited after the run with its report and run.json rewritten (build and `--share`: 'not the one this product was built with', 'changed since its commit'). `--share`: `2024-10-23_A_official_calibration.tgz` (15 files), `2024-10-23_B_gcpfree.tgz` (22 files; 19 for c2 only), never written over. Reruns at the final code: every step skipped. No process of any build, dry run, share or gcpfree run opened, stat-ed or read a file named like the held survey (strace: 0, after one lstat of a GeoTIFF-description argument string, removed in 6506a38); calibration A opened only by A's own runs and by one refused B dry run (naming the table's calibration of the camera it left out); B builds only stat it. The 2025-01-23 and 2025-03-06 fixture builds rebuilt from the forcing up at the final code (a clone at another path: the step commands name the script's path): DEM, spread and count grids identical cell by cell to the builds of 10 Oct (ultra/C/final), every comparison number and label identical (Jan lidar -0.043 m, NMAD 0.062, n 526; Mar lidar -0.034 m, NMAD 0.057, n 1263); GeoTIFFs EPSG:6348 (was 32619) with the calibration identity; waterline rows' water_level_source `adcp` (was `tide_model`, the Oct 2024 path fix 0f97a27); re-detection rounding in pixel_row (<= 0.007 px), peak_sharpness (<= 0.04) and easting/northing (1-2 mm) on a few % of rows; beach elevations identical | a scratch fixture, not in the repository |
| A and B rebuilt end to end on the synthetic October fixture at the code of the integration's review round 1 (`68253ea`, floor venv) | [SYNTH] the October fixture's photos only (a survey folder holding nothing but the Jan lidar envelope; no file named like the held survey in any folder given); a clone of the branch for the station's repository with a bare repository for GitHub; B made as on the station (dry run; `--preregister` per-camera, committed; a `--camera c2` run then REFUSED, exit 2, 'its commit ... is on no remote-tracking branch (not pushed)'; pushed; dry run 'pushed: on origin/...'; the delivery run, 174 s, both DELIVERED; its folder committed and pushed), the station's photo folders bound in a private mount namespace to rendered direction-only photos (plumbing, as above); an audit recorder in every Python process | A: exit 0, `status complete` in 880 s (at 651dffb/123224b it was PARTIAL, exit 3: c2's two planted pan days 20-21 Oct outnumbered the reference day, and the README advised leaving out the calibration's own day); no other pointing named (2 moved days against the reference day and four zero-turn days); c2 20-21 Oct DIFFERENT POINTING and 22 Oct UNCONFIRMED (its 263 features at 0.00 deg are no reading next to 21 Oct's pan: a day lost, not a wrong one), all left out; `dem/2024-10-23_dem.tif` 660 cells (54 frames: c1 36, c2 18; 808 cells and c2 30 frames at oct-blind's code, which kept 22 Oct); the README's unchecked days say their features matched within their own noise, the converted-waves setup error, the ADCP datum's size and the 0.6-0.8 x DEM share. B (both cameras): exit 0, complete in 892 s, INDEPENDENT, 460 cells (35 frames: c1 17, c2 18), its reference 'the day nearest the survey (this calibration was turned to the window's own photos, pooled: it has no solve day)' with no 'no photo of the calibration day' caveat, its ORDER NOTEs (A before the rule; B committed after A's DEM), the PRE-REGISTRATION COMMIT 'held by origin/...', provenance `dem.files` naming `2024-10-23_gcpfree_*`; the rerun after `B_BUILD.txt`'s commit skips every step. `--share`: A 38 files (12.0 MB), B 48 files (10.8 MB), each with forcing/, pointing/, the waterline file the DEM used and logs; B's with the Jan 2025 GCP solutions it was turned from at the sha256 its reports recorded and its MANIFEST label 'INDEPENDENT (procedure made with stated exposure to A ...)'. `--summary` over each root: exit 0. The audit recorder: 0 of ~50,000 paths opened or listed by any build, run, share or summary named like the held survey; calibration A opened by A's builds only (none by B's build, the procedure or B's share) | a scratch fixture, not in the repository |
| The real A and B DEMs | [NUC] | A: built on the NUC first; B: later, after the owner's pre-registration of the outcome rule (and, ideally, Aug 2024 photos from Chris); to be filled in from their READMEs | the commands in `surveys/README.md` |

---

## 4. OFFSETS AND CORRECTIONS

Every offset or correction in the chain from photo to DEM, with its equation, value, reason,
source, how well it is verified, its limits, and how to re-check it on the NUC.

### 4.1 Wave setup on the waterline elevation (the setup coefficient C)

**Equation used.** Each waterline is given

    z_line = eta_still + C * sqrt(Hs * L0),     L0 = g * Tp^2 / (2 * pi)

where `eta_still` is the still-water level (GNSS-R on the live station, the ADCP for the 2025
dates), `Hs` the offshore significant wave height and `Tp` the peak period of the frame
(`extract_elevation_contours.py --setup-coef`; `survey_products.apply_setup` uses the same
formula and rounding; since Oct 2026 the formula exists once, in `setup_model.py`, which every
module that uses it calls, bit-identical to the copies it replaced: `test_setup_model.py`).
**Value: C = 0.037** (`waterline_timex_cron.sh` SETUP_COEF; the same
value in `survey_products.py` and `historical_forcing.py`, checked by a test). Not changed by
this PR.

**Reference: Stockdon et al. (2006).** From 10 field experiments, Stockdon et al. parameterise
the wave-driven water levels at the shoreline as

* setup:            `<eta> = 0.35 * beta_f * sqrt(H0 * L0)`
* incident swash:   `S_inc = 0.75 * beta_f * sqrt(H0 * L0)`
* infragravity swash: `S_IG = 0.06 * sqrt(H0 * L0)`
* total swash:      `S = sqrt(S_inc^2 + S_IG^2) = sqrt(H0 * L0 * (0.563 * beta_f^2 + 0.004))`
* 2% exceedance runup: `R2% = 1.1 * (<eta> + S / 2)`

with `H0` the deep-water significant wave height, `L0 = g T0^2 / (2 pi)` the deep-water
wavelength from the peak period, and `beta_f` the foreshore beach slope. (For very
dissipative beaches, Iribarren number below 0.3, they give `R2% = 0.043 sqrt(H0 L0)`
instead; Marconi's foreshore is not in that range: at beta_f 0.1, Hs 1 m, Tp 8 s the
Iribarren number is ~1.0.) The repository implements the same equations in
`setup_model.py` (`stockdon_setup`, `stockdon_swash`; `foreshore_slope.py` and the opt-in
slope-aware setup below use them) and in `gnssr_qc.py` (its QC allowance, slope fixed at 0.10).

**What our C means.** Our form is Stockdon's setup with `C = 0.35 * beta_f`. C = 0.037 implies
**beta_f = 0.037 / 0.35 = 0.106 (about 1:9.5)**. The real 7-day DEM of 29 Sep - 5 Oct 2026
measures foreshore slopes of 0.089-0.125 (1:8 to 1:11) over -0.5 to +0.5 m NAVD88 at four
positions (section 2.3), i.e. Stockdon's setup coefficient 0.031-0.044 there. Worked example,
Hs 1 m, Tp 8 s (L0 = 99.9 m, sqrt(H0 L0) = 10.0 m), beta_f 0.106: setup 0.37 m (= C x 10.0 m,
the cron comment's "+0.37 m"), S = 1.02 m, R2% = 0.97 m. A line marked at R2% would need an
effective C of ~0.10; the fits below are near 0.03-0.05, so the lines sit near the mean setup
level, not near the runup maximum.

**Why it is needed.** A timex (10-minute time-exposure) image does not show the still-water
line. It shows the time-averaged edge of the water, which sits above still water by the wave
setup and part of the swash. Video shoreline-elevation models therefore add wave terms to the
tide (Plant and Holman, 1997; Aarninkhof et al., 2003), and detection methods differ in how
far above still water their line lies (Plant et al., 2007). Without a setup term every line
reads low, by more in rough water. **So our C is an empirical coefficient for this detector,
this camera geometry and this wave record, not pure Stockdon setup.** It can absorb part of
the swash, any detector offset that grows with the waves, and it is reduced by whatever setup
the still-water reference already contains (below). It was fitted with `Hs` in ADCP currency
at 21 m depth (`hs_best` of `archive/waves_marconi.csv`) and NDBC 44008 peak periods, not
Stockdon's deshoaled deep-water `H0`.

**Re-projection: why the DEM moves less than the setup.** The setup changes the elevation
plane a pixel is projected onto. A higher plane moves the georectified point landward along
the camera ray, onto higher beach. So a line gains only part of its setup in the DEM: the
fixture gives the error of a no-setup line as `-setup * (1 - beta / tan(ray depression))`,
about -0.65 x setup there. Measured shares kept: ~0.71 per frame on the 2026 RTK frames
[REAL], 0.6 (c1 0.64, c2 0.59) and 0.8 in the Jan and Mar 2025 fixture builds [SYNTH],
0.64-0.75 for most frames in the refit [SCRATCH]. **DEM sensitivity: 0.057 m per 0.01 in C**
on the real 29 Sep - 5 Oct DEM [SCRATCH]; DEM(C = 0) is 0.22 m below DEM(0.037).

**Where 0.037 came from, and every fit made since.**

| fit | data | C | 90% interval | status |
|---|---|---|---|---|
| First fit, 8 Oct 2026: per frame `C = -(line - RTK)/sqrt(Hs L0)`, each line at its still-water position (no re-projection) | [REAL] 14 frames, 29 Sep - 5 Oct 2026, 2026-09-29 RTK | **0.037** (median) | 0.028-0.058 | the value in use; every crossing used, so the survey-floor bias below applies |
| `dem_from_contours.py --fit-setup` (spread of repeat crossings per 2 m cell, no survey, no re-projection), unfiltered still-water rows, Hs <= 1.5 m | [REAL] 193 frames | best 0.030; near-best band +0.026 to +0.040; spread 0.309 m at C = 0, 0.283 at best, 0.285 at 0.037 | (band, not an interval) | prints "Not distinguishable from the C in use (0.037) ... keep it" (re-run for this file) |
| same, filtered C = 0 lines, Hs <= 1.5 m | [REAL] | best 0.026; band +0.006 to +0.034, FLAT; 0.037 spreads 6 mm more | - | "do not apply on this window alone" |
| same, C = 0 lines of 29 Sep - 2 Oct only, filtered, Hs <= 1.5 m | [REAL] | best -0.004; band -0.020 to +0.010, FLAT | - | "not distinguishable from C = 0": one week can sit near 0 |
| Same spread metric with each line re-projected | [SCRATCH] | 0.029 | frame 0.000-0.040; day-block 0.000-0.086 | a flat minimum (spread 0.255 at 0, 0.249 at 0.028, 0.256 at 0.036) |
| Within-cell slope of elevation on sqrt(Hs L0), re-projected (no survey) | [SCRATCH] | **0.043** | frame 0.026-0.053; day-block 0.017-0.069 | the best-behaved internal estimate |
| RTK, re-projected, all crossings | [SCRATCH] | 0.067 | frame 0.056-0.076; day-block 0.045-0.087 | **biased high by where the survey stops** (below) |
| RTK, re-projected, only lines >= 0.1 / 0.2 m above each transect's lowest shot | [SCRATCH] | **0.046 / 0.043** | day-block ~0.02-0.055 | waterline - RTK at 0.037 there: -0.037 / -0.028 m on 10 / 7 frames (too few for an estimate) |
| RTK, two parameters (`z = tide + a + C phi`), all crossings | [SCRATCH] | 0.049, a = +0.11 m | 0.017-0.085 | also affected by the survey floor |

**The survey-floor bias.** The 29 Sep 2026 transects end at their lowest shot, +1.17 to
+1.80 m NAVD88. A line enters the comparison only if it lands on a surveyed stretch. A line
whose plane lies below the lowest shot can only read low there (the RTK under it is higher),
and a line that would read high at that water level lands seaward of the survey and is never
compared. So every all-crossings RTK number is biased low, and a one-parameter fit pushes C
up to compensate. At C = 0.036, 9 of 23 frames (38% of the points) lie entirely below their
transect's lowest shot; their median is -0.24 m, the other 14 frames -0.09 m [SCRATCH]. A
simulation through the real camera model, lines planted on the RTK profiles with a true C of
0.037 [SCRATCH]: with Gaussian frame errors of 0.15-0.25 m the all-crossings fit returned
0.041-0.045; with 20-30% of frames reading 0.3-0.8 m low (as some real crossings do) it
returned 0.053-0.058, with a median residual at 0.037 of -0.11 to -0.15 m (real: -0.14 m),
while the above-floor fit returned 0.042-0.044. A true constant +0.12 m level offset, by
contrast, is not removed by the above-floor cut (0.055 -> 0.051 in the simulation); the real
data fall from 0.067 to 0.043-0.046, which matches the survey floor, not a level offset. The
same bias affects the old first-fit numbers and the survey-product numbers "0.33 m low without
setup, 0.13 m low with it": they are not a measured level error.

**Decision: C stays 0.037.** It lies inside the 90% intervals of every estimate the survey
floor does not bias (~0.00-0.04, 0.026-0.053, ~0.02-0.055) and inside the unfiltered rows'
`--fit-setup` band (the filtered lines' band stops just below it). Moving to ~0.043-0.046
would raise the DEM by ~0.03-0.05 m. **The RTK cannot pin C more closely.** An RTK survey
reaching down to the low-tide line, on two or more days with different waves, would.

**Still-water reference: ADCP (2025) vs GNSS-R (2026).** C was fitted with each line at the
GNSS-R level. The GNSS-R footprint is the surf zone (reflections 70-210 m from the antenna,
waterline 55-90 m: `gnssir_reflection_audit.py`), where breaking waves raise the mean level,
so GNSS-R contains a share s of the setup and C carries only the rest. The 2025 dates use the
ADCP at 21 m depth (outside the surf zone), which sees none. The mean part of the GNSS-R share
is already in the datum chain (GNSS-R sits ~0.02 m below Chatham after its datum fix, and the
ADCP datum is tied to Chatham's mean), so `historical_forcing.py` expects each 2025 frame at
about **+0.02 m - s x (its setup - the mean setup of the GNSS-R/Chatham comparison period)**:
~0.02 m high in average waves, low only in above-average waves. s is not measurable in the
sandbox (the ADCP and GNSS-R records never overlap). [NUC] `historical_forcing.py` measures s
from the 2026 record (GNSS-R spline, `archive/gauge_8447435.csv`, `archive/waves_marconi.csv`)
and writes it into `forcing/forcing_report.txt` of each 2025 product. (The refit's coarser
bound [SCRATCH], which ignores the mean part, put the 2025 DEMs up to 0.03-0.10 m low: an
upper estimate, not a measurement.)

**Wave currency.** The 2025 dates use the ADCP's own Hs (C's currency) and its peak period;
`historical_forcing.py` measured ADCP Tp / WIS Tp = 1.061 (r 0.67, 534 h) [REAL], so setup
from the ADCP period sits +0.020 m (median) above setup from an open-ocean period. Not
corrected; stated in each forcing report.

**Known limits.** C differs with beach slope (the internal slope estimator gives 0.017 for
frames below -0.2 m, 0.045 at -0.2 to 0.6 m, 0.035 above 0.6 m [SCRATCH]), and the slope
changes with storms. The 2025 beach faces differed from the Sep-Oct 2026 one (tan(beta)
0.089-0.125). The profiles of the fixture DEMs, whose shape comes from the real 2025 lidar
(the fixture is rendered from it), give over -0.5 to +0.5 m:
* 18-23 Jan 2025: 0.125-0.135 (1:7-1:8), where Stockdon's form would scale C to ~0.044-0.047;
* 3-9 Mar 2025: 0.067-0.075 (1:13-1:15), i.e. C ~0.024-0.026.

If the real C follows the slope, 0.037 leaves the January lines ~0.03-0.05 m low and lifts the
March lines ~0.05-0.07 m too high: the difference in C (January 0.0068-0.0103, March -0.0136
to -0.0108) x the window's daytime median sqrt(Hs L0) (daytime setup median / 0.037: 0.281 m ->
7.6 m in January, 0.228 m -> 6.2 m in March; the builds' READMEs use the same) x the share kept
in that month's build (0.6 in January, 0.8 in March; at 0.8 January would be ~0.04-0.06 m).
These are estimates, not measurements. They add to the ADCP still-water effect above. The
real builds on the NUC are the test.

The re-projecting repeat-crossing fits exist only as scratch scripts; `dem_from_contours.py
--fit-setup` does not re-project and is in principle biased low by roughly the re-projection
factor. The re-projecting fit against the surveys is now in the repository:
`evaluate_setup_model.py` (below).

**Re-check on the NUC.**
```
python3 survey_products.py --date 2026-09-29 --setup-coef 0 --output-root /mnt/I2Rgus_Data/survey_products_c0
python3 dem_from_contours.py /mnt/I2Rgus_Data/survey_products_c0/2026-09-29/waterlines/contour_points_ground_filtered.csv \
    /tmp/fit_2026-09-29 --fit-setup --max-hs 1.5 --no-plot
```
Read the printed curve, the near-best band and the verdict. It offers a C to apply only when
C = 0 and the C in use both lie outside the band and the minimum is not flat. Adopt a new C
only if it holds over several weeks of different waves; then change it in all three places
(the cron, `survey_products.py`, `historical_forcing.py`) and give it a SETUP_FITS entry.

**The slope-aware alternative (opt-in; the station stays on C).** `setup_model.py` also holds
Stockdon's own form, `setup = k * beta_f * sqrt(H0 * L0)` with k = 0.35 (Eq. 10), selected by
`extract_elevation_contours.py --setup-model stockdon` or, on the station, by
`SETUP_MODEL="stockdon"` in `waterline_timex_cron.sh` (default `""`: C, unchanged). What it does:

* `beta_f` is measured for each frame on the dated 7-day DEM of `archive/dems` nearest its day
  (within 7 days), as the median slope (5 x 5 plane fits, `foreshore_slope.surface_slope`) of the
  DEM cells inside the frame's swash band, still water + setup +/- S/2 (Stockdon's definition of the
  foreshore slope, over the region of significant swash), iterated three passes as
  `foreshore_slope.py --iterate` does. One value per frame: the contours are tagged in pixel space,
  before their ground positions are known.
* `H0` is Stockdon's DEEP-WATER height. The station's Hs is the ADCP's at 21 m (`hs_best`), so it
  is deshoaled with linear theory, `H0 = Hs / Ks`: Ks at 21 m is 0.97 (Tp 6 s), 0.92 (8 s), 0.913
  (9 s, its minimum), 0.94 (12 s), so H0 is 0.7-9.5% above Hs over Tp 5-14 s and sqrt(H0 L0)
  0.3-4.7% above sqrt(Hs L0) [SYNTH, `test_setup_model.py`]. Refraction is not undone (no wave
  direction or offshore bathymetry here). The raw-buoy currency is taken as deep water.
  `--setup-deshoal-depth none` uses Hs as it is.
* A frame no DEM can serve (none within 7 days, fewer than 20 cells in its band, or a slope
  outside 0.01-0.30) keeps `beta_f = C / k` (0.106): C's setup, up to the deshoaling. The rows
  carry `setup_beta_f` and `setup_model`; the extractor prints the slopes used and how many
  frames fell back and why; the DEM's `_info.json` names the model (only for such contours: the
  station's C rows and their DEM records are unchanged).
* `survey_products.py` keeps C whatever the cron says (its live rows are recomputed with C, the
  two slope-aware columns dropped), and warns when the cron runs `stockdon`.

| check | data | result | reproduce |
|---|---|---|---|
| One formula: every replaced copy against the expression as written before | [SYNTH] Hs 0-6 m by 0.01, Tp 1-25 s by 0.1, 3000 random pairs, 0 / NaN / negative Hs, four C | the same bits everywhere; the extractor's rows the old expression's text; `--setup-model c` the same file, byte for byte | `python3 test_setup_model.py` |
| Slope-aware rows | [SYNTH] a 0.08 plane DEM; a two-slope beach (0.13 above +0.5 m, 0.06 below) | `setup_beta_f` 0.08, setup = 0.35 x 0.08 x sqrt(H0 L0) to the 0.1 mm rounding; high water 0.130, low water 0.060; no DEM: every frame C/k with a WARNING | same |

**Choosing between them: `evaluate_setup_model.py`.** On the station, over the survey-date
products `survey_products.py` built (`/mnt/I2Rgus_Data/survey_products/<date>`), it refits C and
Stockdon's k against each date's survey, every line RE-PROJECTED at every setup it scores (two
`pixel_to_ground` planes per camera; the ray is straight, so any other plane is exact
interpolation), the survey-floor rule applied (RTK: the transect's lowest shot; lidar: its local
floor within ~10 m, i.e. its water edge), lines more than 1 m off at C = 0.037 left out as
detection failures. It reports, per survey, bias, median, RMSE and NMAD of the per-frame residuals
for C = 0, C = 0.037 (CIRCULAR on the 2026-09-29 RTK, which it was fitted to), Stockdon's own k =
0.35 (no fit), and the refits: in-sample, each survey alone, and LEAVE-ONE-SURVEY-OUT (each survey
scored with the coefficient fitted on the others), each also WITH A FREE OFFSET PER SURVEY AND
CAMERA (the residuals less their mean: only how the lines follow the waves within a survey). That
second score is needed because with a few surveys of one dominant slope each, C and Stockdon differ
mostly by a scale on each survey's setup, so a level offset of a survey (pointing, the still-water
datum: ADCP in 2025, GNSS-R in 2026; a camera's bias) that lines up with the slopes is credited to
Stockdon by the absolute score. It recommends Stockdon (k refitted, H0 = Hs/Ks, fixed beforehand;
H0 = Hs is a sensitivity) only when, with 3 or more surveys, against the C refit held out and over
the frames both keep, its cross-validated RMSE is at least 0.01 m below C's and lower on a majority
of the held-out surveys, AND with the free offset its cross-validated RMSE is below C's and lower on
a majority; otherwise the station keeps C. A coefficient on the edge of its grid is flagged. The
BLIND 2024-10-23 row is skipped before anything of it is opened, and so is any row whose survey file
is named like a survey of that date (the run also arms `survey_products.arm_blind_guard`); a survey
row without a path is never looked up by its date.

| check | data | result | reproduce |
|---|---|---|---|
| Truth C = 0.045 on beaches of slope 0.13, 0.07, 0.10 (two DSMs, one RTK transect file; real c1 calibration) | [SYNTH] | C refit 0.045 in-sample and held out on each; held-out RMSE 0.016-0.019 m; Stockdon's cross-validated RMSE 0.145 m against C's 0.018 m: keep C | `python3 test_evaluate_setup_model.py` |
| Truth Stockdon k = 0.35 (H0 deshoaled) on the same beaches | [SYNTH] | k refit 0.35 (held out 0.35-0.355); the paper's k 0.013-0.018 m RMSE; H0 = Hs needs k 0.365; C's cross-validated RMSE 0.133 m against 0.016 m: switch, with the cron lines | same |
| Truth C = 0.037, each survey's lines offset in level with its slope (+0.10 m on the 0.13 beach, -0.08 m on the 0.07 one) | [SYNTH] | absolute: Stockdon 0.065 m against C's 0.080 m, lower on 2 of 3 (it alone would switch); free offset: Stockdon 0.045 m against C's 0.019 m, C held out 0.037-0.038: keep C. Jan held out = the fit on Mar and the RTK alone, every model; no DEM: every frame C / k | same |
| Survey floor, gross failures, BLIND | [SYNTH] | lines below a DSM's water edge (-0.5 m) or the transects' lowest shot are not scored; two lines planted 1.5 m low: 2 gross failures; the blind row's survey file and product never opened, nor another date's survey file named like a survey of the blind date (audit hook) | same |
| Two surveys only | [SYNTH] | no recommendation, keep C | same |

**[NUC] Run it** once the survey-date products are built (each with its DEM):
```
python3 evaluate_setup_model.py --json /mnt/I2Rgus_Data/survey_products/setup_model_eval.json
```
Read the LEAVE-ONE-SURVEY-OUT tables (absolute and with a free offset) and the RECOMMENDATION's
two tests. To switch, set
`SETUP_MODEL="stockdon"` and `SETUP_STOCKDON_K="<k>"` in the cron as the report prints; the
next run re-tags every contour row (the cron re-extracts the whole archive) and builds its DEMs
with it; the dated copies already in `archive/dems` stay as they were built (they are the slopes'
source), and `dem_change.py --rebuild` rebuilds the reference week like for like. Frames older
than the series, or more than 7 days from its nearest DEM, keep C's setup.

### 4.2 GNSS-R water level onto NAVD88: +0.349 m

* **Value.** `GNSSR_ANTENNA_NAVD88_M = 19.014` in `extract_elevation_contours.py`; the
  correction applied is 19.014 m minus the height in the spline header (18.665 m), +0.349 m.
* **Reason.** The gnssrefl station height came from CSRS-PPP, which reports CGVD2013 (Canadian
  datum), not NAVD88. NGS OPUS on the same RINEX (2026-09-28; NAD83(2011), GEOID18) gives
  19.014 m NAVD88. The two solutions agree on the ellipsoid height to 2 mm (-10.025 vs
  -10.023 m), so only the height system differed.
* **Source.** Commit `4932100` (this repository) and `fb10545` (gps_code).
* **Verified.** The uncorrected levels were low by an amount consistent with the Chatham
  gauge (-0.37 m including a harbour effect) and a global tide model (0.26 m)
  (`extract_elevation_contours.py` comment). After the fix GNSS-R sits ~0.02 m below Chatham
  (`historical_forcing.py`). Against the EOT20 tide model (Hart-Davis et al., 2021), moved
  +0.090 m onto NAVD88, a 9 Oct 2026 run reported mean -0.047 m, de-meaned RMS 0.111 m,
  r 0.989 (`compare_gnssr_to_tidemodel.py`; not re-run for this PR).
* **Limits.** +/-0.061 m, mostly the geoid model. Every live elevation shares it; it largely
  cancels against RTK shots on GEOID18. A +/-0.06 m datum error is about +/-0.011 in an RTK
  fit of C [SCRATCH].
* **Re-check.** `head -5 /home/argus_user/GNSS/v4.1/products/refl_code/Files/usgs/usgs_spline_out.txt`
  (the header height); if gnssrefl is ever set to 19.014 m the correction falls to 0 by itself.

### 4.3 ADCP water level onto NAVD88: +0.1012 m

* **Value.** `adcp_water_level_navd88.csv` = ADCP `water_level` + 0.1012 m (`adcp_to_navd88.py`).
* **Reason.** The Signature 1000 ADCP measures pressure depth, not a datum height.
* **Source.** The mean Chatham (8447435, NAVD88) minus the mean ADCP over the same hours.
  This **assumes Marconi's mean level equals Chatham's** over the deployment (Dec 2024 - Mar
  2025). The tide-model MSL-to-NAVD88 constant (+0.09 m) would give 0.1127 m.
* **Verified.** `historical_forcing.py` recomputes it (0.101 m) and reports both [REAL].
* **Limits.** A real mean-level difference between the open coast and the harbour shifts
  every ADCP level, and every 2025 DEM, by the same amount; it is not in `sigma_m`.
* **Re-check.** `forcing/forcing_report.txt` of each 2025 product, line `ADCP datum`.

### 4.4 Chatham to Marconi water-level transfer (only for dates outside the ADCP)

* **Used for.** 2024-10-23 (BLIND, DEM only: no comparison here) and hours the ADCP lacks. The 2025-01-23 and
  2025-03-06 windows are inside the ADCP record: water level measured.
* **Value** [REAL], fitted on the ADCP overlap: harmonic transfer, 13 constituents, M2 ratio
  1.481, Marconi leads by 70 min, residual x 0.85; leave-one-week-out RMS 0.076 m,
  extrapolation RMS 0.085 m pooled (`sigma_m` inside the record's span). A period wholly
  before the record gets the backward test's error: RMS 0.095 m (daytime 0.085), bias
  +0.037 m (fit 2025-01-01..03-10, predict 2024-12-09..12-31); after it, the forward test's
  0.077 m. The mean error of a whole left-out week (13.5-18 UTC) ranged -0.089..+0.102 m,
  RMS 0.051 m over 13 weeks: a week-long DEM carries one such mean in every frame
  (`forcing.json` `water_level.week_mean_error`). The linear alternative
  (Marconi = 1.403 x Chatham(t + 72 min) - 0.033 m, i.e. Marconi leads by 72 min; the code's
  `lag` is -72 min in `Marconi(t) = a x Chatham(t - lag) + b`) scored 0.166 / 0.174 m and is
  not used.
* **Live station** (`marconi_water_level.py`, for the OWG products, not the waterlines):
  refitted to GNSS-R over the last 30 days on every run; default (1.24, -48 min, -0.10 m,
  sigma 0.13 m) only without GPS overlap.
* **Limits.** The transfer changes with the inlet and harbour; months from the overlap the
  error can exceed the extrapolation RMS, which the two tests measure on predictions 0-23 days
  before and 0-29 days after their fit windows. 20-26 Oct 2024 lies 44-51 days before the ADCP
  record, beyond the backward test's 23 days: further than tested (the forcing report, its
  `transfer_sigma_measured: false` in forcing.json and the product README say so).
  [SCRATCH] Within the backward test the far half (15-23 days back) scored RMS 0.140 m, bias
  +0.109 m, but that is the calendar stretch (9-24 Dec 2024) that every backward fit predicts
  worst (fit from 23 Jan: 30-45 days back RMS 0.114, bias +0.068; fit from 1 Feb: 45-60 days
  back RMS 0.136, bias +0.102, while its 15-45 days back stay at 0.057-0.063): an event of
  those weeks, not an error measured to grow with distance. How it grows beyond 23 days back
  is not known.
* **Re-check.** `forcing_report.txt`, block `Chatham -> Marconi transfer`.

### 4.5 Wave height and period conversions (dates or hours without the ADCP)

* WIS ST63064 Hs -> ADCP Hs: linear form `0.833 x Hs + 0.004 m` (r 0.67, CV RMS 0.456 m) or
  the direction-aware form (r 0.84, CV RMS 0.330 m), which wins; WIS Tp scaled by 1.061.
  NDBC 44013: `0.827 x Hs + 0.151 m` or direction-aware (r 0.87). Combined setup CV RMS
  0.079 m [REAL], 534 h of December overlap for WIS. Not used by the two enabled 2025 dates
  (ADCP waves throughout). Source: `historical_forcing.py`, `forcing_report.txt`.
* The conversions are chosen by the setup error they cause. Until this PR's review round a
  `--setup-coef 0` build of hours without the ADCP (no setup, no error to choose by) took the
  first conversion listed (Hs linear, Tp raw: WIS Tp bias -0.35 s), another wave currency than
  the C = 0.037 build's. That mattered as soon as 2024-10-23 was switched on (`chatham` era,
  WIS/NDBC waves throughout): its README recommends a C = 0 build with `--fit-setup` to refit C,
  whose lines would then have carried other waves. Fixed: with C = 0, `historical_forcing.py`
  judges the conversions with the station's C (`conversions_judged_with_c` in forcing.json), so a
  C = 0 build converts every hour exactly as the C build does [SYNTH] (`test_historical_forcing.py`,
  "C = 0 currency": the same Hs, Tp and sigmas on all 168 converted hours). It costs no extra
  rebuild: `historical_forcing.py` changes in this PR anyway, so every date's forcing and
  detection rerun once after the pull.

### 4.6 Camera pointing (calibrations) and the sea-horizon check

* **Calibrations per period** (`calibration/calibration_history.csv`, `calibration/README.md`):
  on 24 Jan 2025 the cameras were re-set: c1 moved 5.6 m and turned -15.3 deg, c2 moved 5.8 m
  and turned -15.5 deg (CACO03 20250123 -> CACO04 20250219). Between 23 Oct 2024 and 23 Jan 2025
  the CACO03 cameras turned ~13 deg. The live CACO05 20251113 calibration: c1 has the
  2025-11-04 values, c2 moved 3.1 m and turned -3.1 deg.
* **Why the source of the pointing matters.** A pointing fitted to the lidar
  (`fit_eo_to_survey.py`) keeps the camera position fixed, so it absorbed the 24 Jan move as
  ~22 deg of pan (`calibration/README.md`, `project_survey.py`) where the calibrations have a
  ~15 deg turn and a 5.6-5.8 m move [REAL]. With the February 2025 pointing applied to January
  (what had been used before), the Jan 18-23 lines read "lidar - water level" +1.78 m (c1) and
  +3.31 m (c2) [REAL, station runs before this PR; no file in this repository holds these
  two]; with the GCP calibration of 23 Jan, +0.46 / +0.15 m (NMAD 0.19 / 0.23 m) [REAL,
  pointing_fix_figure.py on the NUC before this PR, no setup; held in `survey_products.py`
  PRIOR_CHECKS]. The products therefore use the station's GCP calibration of each period and
  never a lidar-fitted pointing (a survey-fitted or carried pointing makes the comparison
  CIRCULAR, by rule).
* **Sea-horizon check.** Each build compares each camera's sea horizon with where its
  calibration puts it (`estimate_eo_rotation.horizon_rows`, full Earth-curvature dip with
  refraction k = 0.13; until Oct 2026 it held half the dip and read +0.06-0.07 deg on a perfect
  camera). Only day-to-day changes leave days out; a constant offset is reported with its DEM
  sensitivity.
  * [REAL] 2026 cameras (the 7 Oct 2026 photos): c1 41 px (+0.90 deg tilt / +0.23 deg roll),
    c2 34 px (+0.57 / -0.69 deg) against CACO05 20251113. The calibration puts the horizon at
    the top edge of the frame, partly off it, where the lens model is extrapolated far beyond
    its GCPs, so this may be the lens model rather than the pointing.
  * Is it pointing? Judged only on what fitted nothing to the RTK (C = 0 lines minus what a
    repeat-crossing C of 0.029-0.043 explains), up to about 29-49% of c1's and 12-23% of c2's
    full offset cannot be ruled out [REAL + SCRATCH]; that share is **overstated**, because
    every C = 0 line lies below the survey's lowest shot.
  * [NUC] The 2025 horizon offsets can only be measured on the real 2025 photos. The sandbox
    fixture's horizon is an artefact of the rendering (c1 +0.17, c2 +0.14 deg in January): the
    fixture build reports it like any other offset, under its SYNTHETIC FIXTURE banner, and it
    says nothing about the real cameras.
  * Sensitivity: 0.1 deg of tilt moves a line ~6-9 m at 250-350 m range, ~0.13-0.17 m of DEM.
* **Which days the pointing check leaves out (the rule of Oct 2026).** The NUC's first
  2026-09-29 build left out c2 26-27 Sep as DIFFERENT POINTING because the horizon read a
  2.6-3.3 deg change of tilt, although 73 and 375 matched features measured a turn of at most
  0.07 deg. On the real 17:00 UTC frames of 26-28 Sep (sent from the NUC; for c2 26/27 Sep the
  very frames its feature match used) no horizon is visible: the edge picked is the top of a foam
  or fog band 187-233 px below the predicted horizon, near the end of the +/-250 px search, and the
  tilt + roll fit explains it to 1.0-7.5 px (on CACO05 the horizon is inside the frame on 9 of the
  22 columns only, so any smooth edge fits) [REAL]. The step now decides each day from both
  methods (`survey_products.py` pointing_verdicts, its constants and their comments). The numbers
  below come from a scratch investigation (not code here) on the only real frames there are: the
  six storm frames, 7 Oct 2026 16:00 c1/c2 and CACO03 c1 21 Jan 2025 15:00, exact rotations of
  them, planted rotations and synthetic weather [REAL frames, SYNTH changes, SCRATCH analysis].
  * **Matched features decide, both ways, at 40 inliers** (pointing_check.py's own minimum; the
    trust threshold measured): on real pairs with a known answer the rotation erred by <= 0.063 deg
    (69 results at >= 40 inliers); on 402 planted 0.05-2.5 deg rotations by <= 0.053 deg (a frame
    against itself) and <= 0.101 deg (against another day; 40-59 inliers: <= 0.10 deg on 45
    trials, 29 of them against another day); no matched trial under 0.45 deg was called MOVED (0 of 229), every one of 0.55 deg or
    more was (157 of 157). Below 40 the errors grow (20-39 inliers: up to 0.18 deg; 10-19: 0.58;
    under 10: anything). A turn of more than 0.1 deg is the scene (dirt matches at zero) and
    measures the day's change from the reference directly: a change of tilt or roll over 0.3 deg
    (the step's tilt/roll tolerance, as for the horizon) or of pan over 0.5 deg (pointing_check's)
    is a DIFFERENT POINTING whatever the horizon reads; a smaller turn is a 'small change', kept (a
    review probe: 1500 inliers at +0.15 deg against a clear-looking +2.0 deg jump). A match reads
    tilt and roll to ~0.1 deg (MATCH_ERR_DEG; the same planted rotations against another day: <= 0.101
    deg at 40-59 inliers, 29 trials; <= 0.094 at 60-99, 41; <= 0.060 at 100-199, 11, over every run
    of that study -- its first summary, without one run, read 28 / 35 / 10; this last bound rests on
    11 trials only), and a clear horizon scatters about as much from day to day at rest (the
    NUC's clear days of 29 Sep - 2 Oct, their features within 0.02 deg: c1 +0.90 to +0.96 deg of tilt,
    +0.16 to +0.26 of roll): a CLEAR horizon that reads a change over 0.3 deg and agrees with the
    features within 0.1 deg in tilt and in roll makes the day DIFFERENT POINTING too, at any inlier
    count (review 3: 0.28 deg read on 50 inliers, the clear
    horizon at +0.37, was a 'small change', kept; the deployed rule left it out). Review 3's fix cut
    this at 100 inliers and confirmed within 0.3 deg; review 4 found it not monotonic: on 50 inliers a
    0.05 deg tilt was confirmed by a clear +0.34 and not by +0.40, and at 150 inliers 0.29 deg was never
    confirmed by a clear +0.36. A horizon further than 0.1 deg from the features is not the change
    they measured, and the features decide: a jump of 0.34 or 0.40 against 0.05 is a 'small change'
    alike, and the band where a horizon confirms is the features' own error, whatever the inlier
    count. What it does not do: a real change of 0.3-0.4 deg read 0.1-0.2 deg apart by the two (each
    within its own scatter) is judged by the features alone (DIFFERENT POINTING if they read over 0.3).
    The cost is at the tolerance itself: a true 0.30 deg tilt (review 4's T03_L2, round 3's T03) read 0.30
    by the features and 0.300-0.303 by the clear horizon is now DIFFERENT POINTING on the days where
    the horizon reads over 0.300 (round 3's T03: c1 1/2 Oct, c2 2 Oct; review 4's T03_L2: c2 2 Oct),
    a 'small change' on the others: a day lost at a change equal to the tolerance. A turn of
    0.1 deg or less keeps the day ('matches') whatever a horizon reading that is NOT a clear horizon
    says, and the why gives both readings, as long as the turn is more than its own noise (window
    dirt, below); against a CLEAR horizon edge that jumps a zero turn is not enough: the day is
    UNCONFIRMED. The first version of this rule judged a turned match's tilt and roll by 0.5 deg and
    let a clear horizon decide between: review 2 turned the real c2 27 Sep storm frame by exact ray
    rotations, and +0.30, +0.40 and +0.45 deg of tilt and +0.45 deg of roll, read by the features
    as 0.303 / 0.402 / 0.446 / 0.388 deg on 90-105 inliers against the misread horizon, were 'small
    change', kept (0.45 deg of tilt is ~0.6-0.75 m of DEM at 250-350 m; the deployed rule had left
    them out for the misread horizon's jump); and in a clear window the same 0.300 deg read by the
    features was a 'small change' on one day and DIFFERENT POINTING on the next, as the horizon read
    0.298 or 0.300 deg. A turned match's tilt/roll is now judged on its own (with a clear horizon's
    confirmation within 0.1 deg, above). An earlier
    proposal to require 60 inliers was not taken: it was chosen to make c1 27 Sep (48 inliers)
    weak, but that day's -1.21 deg of pan is real: tracked dune landmarks and a more sensitive
    match read -1.20 to -1.25 deg on 26-28 Sep, and the camera was back by 29 Sep.
  * **What the ~0.1 deg rests on** (integration review round 1). The planted rotations against
    another day are of CACO05 c2 2026 only; the matches of a frame against itself add CACO05 c1 2026
    and CACO03 c1 Jan 2025; no CACO04 view (2025-03-06) and no CACO03 c2 view was tried. Every match
    against another day had its inliers spread 180-292 px along the minor axis of their scatter
    (292-618 px along the major one). A match whose inliers are bunched reads roll, and tilt, less
    well: a review model (pointing_check.solve_rotation, the real CACO05 c2 lens, 50 rays, 0.015 deg
    noise, kept at >= 40 inliers) read roll to <= 0.022 deg with the inliers over the whole frame,
    but up to 0.17 deg (p90 0.09) in a 300 px patch and 0.12 deg in a 500 px one [SYNTH, SCRATCH].
    So the step now writes each match's spread (`inlier_spread_px` in pointing_<cam>.csv,
    `pointing_check.inlier_spread`), and a deciding match spread under 180 px says so in its why and
    in the README (the days kept on such a match); the verdict is not changed, as there is no
    real-photo evidence to set a threshold by. The whys read 'a match of 40 or more features spread
    over the frame is good to ~0.1 deg on the views tested'.
  * **Window dirt** is the one known way a confident match is wrong (drops at the same pixels in
    both frames match at zero turn): a near-zero winner with a runner-up consensus of 40+ inliers
    turned more than 0.3 deg from it is 'ambiguous' and decides nothing (planted heavy drops: 17 of
    120 trials read 0.00 deg on 388-1573 inliers, each with a runner-up of 64-561 at the true turn;
    without dirt the runner-up had <= 35 inliers on 551 trials and the real pairs). The runner-up
    shows the dirt only while the scene still matches. With the land fogged the dirt is the only
    consensus: in a review scenario (the real 7 Oct 16:00 frames with the same synthetic drops on
    every day, an exact +0.6 deg tilt on a fogged 2 Oct) c1 2 Oct read 68 inliers at 0.00 deg with
    a runner-up of 6 while its clear horizon read the true +0.60 deg, and the first version of this
    rule kept the day. A dirt winner can hold 388-1573 inliers, so no count tells it from the
    scene: a zero turn never overrules a clear horizon jump (that day is now UNCONFIRMED, left out,
    as the old rule left it out). [SYNTH] `test_survey_products.py`, test_feature_runner_up, runs
    pointing_check.measure(second=True) on a drawn scene turned 1.0 deg under drawn dirt: the
    scene wins (runner-up: the dirt at zero), heavier dirt wins ('ambiguous'), or the scene is
    lost ('ok' at zero turn, runner-up 2) and the verdict against a clear jump is UNCONFIRMED.
  * **A zero turn within its own noise shows nothing.** Review 2 found the same dirt against a
    horizon that is NOT clear, or with none fitted, which is what a storm gives: in DIRT2 (the real
    c1 26/27 Sep storm frames, c1 turned -1.2 deg, the same 500 synthetic drops on every frame)
    113 and 165 inliers read 0.00 deg with a runner-up of 3-5 and both days were 'matches', kept;
    in DIRT2_ST10 c2 28 Sep, turned +1.0 deg, read 0.00 deg on 244 inliers (runner-up 26 at the
    true turn, under 40) with its horizon fit failed, kept. The deployed rule left out the first
    two. Dirt moves with the camera, so its consensus sits at EXACTLY zero turn, while a scene
    matched between two days reads the camera's own small turns: `pointing_check.turn_sigma` gives
    the fitted turn's distance from none in units of its standard error (from the inliers' residual
    scatter; a chi of 3 degrees of freedom for noise alone, 99.9% below ~4.0), written to the CSV as
    `turn_sigma`. Measured on the station-floor venv [REAL frames, SYNTH dirt, SCRATCH]: the drops
    alone 0.5-2.7 (21 matches of 113-483 inliers, the scene turned or lost); the real c2 26-28 Sep
    storm frames, the camera at rest, against the real 7 Oct 16:00 frame and a copy of it 4.9-16 (6
    matches of 25-102 inliers; the lowest, 28 Sep, is a 0.06-0.07 deg roll, the turn a match
    constrains least); copies of one frame (no true turn, as the sandbox's stand-ins) 1.2-5.0. A
    second measurement with other drops (500 soft blobs of 3-12 px on the land, the same pixels in
    the reference and the probe; system Python) read the drops alone 0.4-3.3 (18 consensuses of
    16-117 inliers, the scene turned 0.6-1.0 deg or lost; 2.6 at most on the 8 of 40 or more
    inliers; drops over a scene at rest, both at zero, 3.2-5.9, where either answer is right), the
    real c2 storm frames against the real 7 Oct frame 6.5-13.4 and against each other
    (26, 27 and 28 Sep, the camera at rest: 64-292 inliers) 15.6-18.5, and copies of the 7 Oct frames
    1.0-2.4: real scene matches between two days read 6.5 or more, the drops 3.3 or less. With
    those standard errors scaled to the NUC's inlier counts, the NUC's own c2 26, 27 and 28 Sep
    matches (0.07 / 0.02 / 0.01 deg on 73 / 375 / 393 inliers; their 3-decimal d columns turned into
    the rotation and weighed by the normal matrix and residual scatter of the same real frames
    matched here, against 7 Oct and against each other) project to ~17-18 / ~9 / ~8-9.5. A zero-turn
    match under 4.0 (TURN_SIGMA_MIN) is therefore no reading at all: the day is judged as one without
    matched features (a clear horizon at the reference's pointing: 'horizon only', kept; a misread
    horizon that jumps: UNCONFIRMED; no horizon fitted: 'unchecked', and UNCONFIRMED next to a day
    left out on firm evidence, below). The reference day's own frames are exempt (two frames of one
    day match at zero by nature), and a row of an older build without `turn_sigma` counts as a reading (the NUC's
    2026-09-29 table below). What it does not catch: a dirt consensus of thousands of inliers may
    read up to ~5 by the images' own systematic errors (the copies did, at 3600-4800 inliers) and is
    then still taken for the scene; under a clear horizon that does not jump, dirt can still hide a
    pan (no horizon sees one); a day nothing could read at all (its horizon unfitted, its match
    blind) is 'unchecked' and kept unless a day left out on firm evidence is next to it (below;
    review 2's DIRT: c1 26-28 Sep, turned -1.2 deg, the dirt also broke all three horizon fits:
    kept, as by every earlier rule; review 2's DIRT2_ST10, below: c2 tilted +1.0 deg, the scene and
    the drops both under 40 inliers, the fits failed: kept, as by the deployed rule); a real match
    under 4.0 is not a reading, so its day is judged without it (a lost day at worst, not a wrong
    one). Only the NUC's next build of 2026-09-29 gives the real values for its
    storm days (`turn_sigma` in `pointing_c2.csv`).
  * **A horizon reading counts only on a clear edge**: prominence (its gradient over the median of
    its search) >= 12, the strongest rival edge 20+ px away <= 0.65 of it, sky over sea on >= 2/3
    of the columns, and > 50 px from the end of the search. The six storm frames read 2.2-6.7 /
    0.57-0.96 / 0.00-0.22 (26-27 Sep) / 15-62 px (26-27 Sep) and each fails two tests or more; the
    real clear frames 61-85 / 0.06-0.24 / >= 0.89 / 174-214 px; exact rotations of the clear frames
    by up to 2 deg of tilt or roll pass (not clear: c2 tilted -2 deg, whose horizon leaves the top of
    the frame, and +3 deg of tilt on c2 and the Jan c1, where it reaches the end of the search;
    matched features measure such turns). On synthetic weather put on the clear frames, the tests
    remove 135 of 206 false jumps; a horizon-like fog front can still pass, which is why each clear
    reading is checked against the matched features (below). The fit residual (FIT_OK_PX 8 px) is not tightened: the NUC's
    storm days fitted to 1.6-5.0 px against 0.2-0.4 px on its clear days, but single storm frames
    fit to 0.97 px and the fixture's rendered horizon to 1.4 px.
  * **Each day is judged against the reference, as the features are.** The anchor is the
    reference's tilt/roll as the horizon reads it: each clear day with matched features gives its
    horizon less the tilt/roll its features measured, and the anchor is the median of a group of
    these that agree within 0.3 deg: the reference day's when another day confirms its reading, else
    the largest (else the reference day's own clear reading; else the
    largest group of clear readings, with nothing tying it to the reference; else, no day clear,
    the fitted readings' median). A day of the first kind outside that group is CONTRADICTED (its
    horizon and its features disagree about its change): it is no clear day, and a day without
    features reading the same jump is UNCONFIRMED (a fog front on 26-28 Sep that passes the edge
    tests, review simulation sB: 27 Sep's 154 matched features measure its real pan and no tilt
    where the front reads +2.9 deg). The first version judged every day against the window's
    median, which falls between two pointings when a camera moved on half the clear days: in review
    scenario E (real frames, an exact +0.6 deg tilt on 30 Sep and 1 Oct with the land fogged) c1
    read 0.91/1.51/1.51/0.90 deg, median 1.21, and both moved days were 'horizon only', 'tilt and
    roll agree with the other days'. Against the reference day they are DIFFERENT POINTING. The
    anchor group is the reference day's own whenever another day confirms its reading, and only
    otherwise the largest: in review 2's simX2 (a planted clear-looking edge at +130 px on c2 26, 27,
    28 and 30 Sep with features matched at zero turn; 29 Sep, the reference, and 1 and 2 Oct real
    clear frames) the four-day front outvoted the reference day, so 1 and 2 Oct were UNCONFIRMED and
    left out and the README gave the front as the calibration offset (131 px, +1.96/+0.02 deg; the
    true one is 34 px, +0.56/-0.67). A lone reference reading that the other days outnumber is
    still the odd one (a fog front on the reference day), and the step and the README then warn
    that the days are judged against a group that leaves the reference day's own clear horizon out.
  * **Misread days are not clear days.** The window's offset against the calibration and the
    README's 'N day(s) with a clear horizon' are those of the clear days at the reference's
    pointing (neither jumping nor contradicted). NUC c1: 4 clear days, +0.93/+0.24 deg, 42.5 px (it
    was 7 days, +0.96/+0.23, the three storm misreads included); c2: 4 days, +0.54/-0.68 deg,
    32.5 px (was 6, +0.56/-0.64). A window with more misread days than clear ones no longer flags
    its clear days. With no clear day at all the readings are compared with each other only and no
    offset against the calibration is reported.
  * **Without matched features** a jump of tilt or roll over 0.3 deg from the reference is a
    DIFFERENT POINTING only on a clear edge that two or more days share, none of them contradicted
    (real re-aims persist; the storm misreads changed by 0.6-3.1 deg from day to day); otherwise the
    day is **UNCONFIRMED**: a change one method reported that nothing could confirm or rule out. A
    day nothing could read ('unchecked': no feature reading, and no horizon fitted, or one fitted
    that is not a clear horizon) next to a FIRM day is UNCONFIRMED too, as are runs of such days from
    it: nothing shows the camera back (review 2's simR, the real storm frames as 17:00 with perturbed
    copies as 16:30/17:30: c1 28 Sep's 3-frame fit failed at 14.6 px, and the day was 'unchecked',
    kept and gridded while c1 was turned -1.2 deg; on the NUC its fit held, 3.5 px, and the day was
    UNCONFIRMED anyway). Firm: a day measured to differ; UNCONFIRMED on more than a horizon reading
    that is not clear (a clear-looking jump, an ambiguous match); or UNCONFIRMED on such a misread
    horizon alone in a STORM. A misread horizon alone never shows a day moved, so on a calm day one
    never reaches past itself: in review 3's fog week (one misread fog edge with unmatched features on
    19 Jan between matching days, the fits failing on 20-22 Jan) an earlier form of this rule left out
    19-22 Jan, 4 of 7 days, where the same days next to a matching day stayed kept; 20-22 Jan are
    'unchecked', kept, as by the deployed rule. In a storm a camera can turn (c1 turned -1.2 deg over
    the three storm days of 26-28 Sep 2026) while foam or spray hides both the horizon and the land,
    and the storm's days come misread or unread in any order. A storm is a run of consecutive days,
    each left out on its own readings or read by nothing, that holds a firm day of the first two
    kinds, misread horizons on two days or more, or a storm day: inside a known storm (STORMS) or with
    offshore Hs over 1.5 m (STORM_HS_M, the DEM's own limit) in the forcing's waves, which the forcing
    step writes before the pointing step (`storm_days_of`; without them, the STORMS days only; the
    window's storm days are part of the pointing step's signature, so a new wave record reruns the
    verdicts when it changes them). Review 3's fix asked for two misread days side by side; review 4
    found two shapes it kept, turned (exact ray rotations of the six real storm frames, `--steps
    pointing` on the station-floor venv): ST10_S3 (c1 tilted +1.0 deg on 26-28 Sep: 26 Sep misread,
    the fits of 27/28 Sep failed at 33.0 / 10.7 px with 6 / 2 inliers) and S2728_T10_FOG (+1.0 deg on
    27-28 Sep with the land fogged: c1 misread, unread, misread; c2 misread, unread, unread): both are
    now left out (26 Sep is inside the 25-26 Sep storm; c1 26 and 28 Sep are two misread days in one
    run), and the NUC's own c1 rows with 27 Sep made unread (fit failed, no features) leave out 26-28
    Sep (pinned in the test, with ST10-like rows: 'unchecked' on calm days, UNCONFIRMED with STORMS or
    the waves over 1.5 m on a day of the run). What a storm costs on calm-looking rows: a misread day
    with Hs over 1.5 m (2026-09-29 itself read 1.52 m at its peak) passes UNCONFIRMED to the days
    nothing read next to it, lost days, and the DEM's wave filter leaves many of their frames out
    anyway. A 'horizon only' day (a clear horizon at the reference's pointing, no feature reading)
    shows tilt and roll back but never the pan: next to a day that measured a pan over 0.5 deg (or an
    ambiguous match whose runner-up put one forward), it is UNCONFIRMED too (review 4, P10_30_FOG01:
    a 1.0 deg pan on 30 Sep and 1 Oct, 1 Oct fogged over the land; 30 Sep measured, +1.00 / +1.02 deg
    on 1851 / 4239 inliers, 1 Oct 'horizon only', kept on both cameras; P10_L2_FOG02 the same on 1-2
    Oct; by review 4's estimate a 1 deg pan moves ground points ~3.8 m at 150-400 m, ~0.1-0.4 m of
    DEM at beach slopes of 0.05-0.1). Next to a measured tilt or roll with no pan, a clear horizon at the reference's shows
    the camera back, and the day stays 'horizon only' (pinned). Without a reference day between, a
    window whose features match on one day only and show a pan takes in every 'horizon only' day
    connected to it: nothing measured the pan anywhere else. Never the reference day itself: the
    others are measured against its frame, so a neighbour that differs from it says nothing of it,
    and runs stop there. The row's `next_to` column names the day a run starts at.
    UNCONFIRMED days are left out like DIFFERENT POINTING ones (`--keep-moved-days` keeps both),
    whatever share of the window they are. **'Most days differ from the reference' no longer keeps
    days.** That guard (older than this rule) kept EVERY day when more than half of the measured
    days differed from the reference, the UNCONFIRMED ones and days that differ from each other
    included (review 3: H_T06, real frames with an exact +0.6 deg tilt of c1 on 30 Sep - 2 Oct, read
    +0.592-0.598 deg on 1674-1686 inliers with a clear horizon agreeing: 3 of 4 measured days
    differ, all 7 c1 days kept, 26-28 Sep with them, by the previous form of this rule and by the
    deployed one; and a
    NUC-like window with c1's -1.21 deg pan on 27 Sep and an exact +0.45 deg roll on 30 Sep and
    1 Oct: 3 of 5 differ, all kept, the rolled days gridded, ~0.6 m of DEM at 250-350 m). Now every
    such day is left out, and when the days measured to differ agree with each other (0.3 deg of
    tilt and roll, 0.5 deg of pan) and outnumber the days at the reference's pointing, the step and
    the README name that other pointing: the window holds two, and the product rests on the
    reference's; if the reference day is the odd one out, that is the wrong one, which only the
    photos tell (`--keep-moved-days` keeps both). The warning and the build's missing part give the
    way to build on the other pointing instead: a `--window` over the other pointing's days on one
    side of the reference day (the side with more of them), in another output root, makes the day
    nearest the survey in it the reference (review 4, REF_T06: 29 Sep, the survey day and the
    reference, tilted 0.6 deg; every other day measured -0.60 deg and left out, the product resting
    on the one moved day: `--window 2026-09-30 2026-10-02`). Refusing to grid such a window until the
    owner chooses is not done (an owner's ruling). Since the integration's review round 1
    (POINTING_VERSION 11) two things more: (1) the days at the reference's pointing are the days
    measured there AND the days that read nothing else whose 40 or more features matched the
    reference at zero turn within their own noise (`zero_turn_days`: no reading of a turn, but what
    the reference's pointing gives, or dirt): on the synthetic Oct 2024 fixture c2's two planted
    +1.0 deg pan days (20-21 Oct) outnumbered the reference day alone, while 22 and 24-26 Oct matched
    it at 0.00 deg on 222-263 features, and the build was PARTIAL, its README saying 'the
    reference's is the smaller group'; (2) when the reference is the calibration's own solve day
    (`reference_is_calibration_day`: the date in the calibration's file name, which the step takes
    as the reference whenever it has photos), its pointing is the calibration's: the warning says
    the product rests on the calibration's pointing, gives no rebuild without that day (for A on
    2024-10-23 that would put the 23-Oct calibration on the other pointing's days, a pan error no
    horizon sees), and it is a partial reason only while the detection has not run with these
    results or keeps both pointings (`--keep-moved-days`). A day that read nothing but a blind
    zero-turn match next to a measured pan (22 Oct there) stays UNCONFIRMED and left out: a day
    lost, not a wrong one [SYNTH] (`test_survey_products.py` test_oct_pointing_pattern). When the days left out are more than half of the
    window's, the step and the README say so with the count, how many of them rest on a horizon
    reading alone that is not a clear horizon, how many are left out only for the day next to them,
    and the options there are: `--keep-moved-days` keeps every such day, and there is no per-day option
    (`--window FIRST LAST` narrows the photo days; the warnings named `--skip-days`, which is
    detect_original_view.py's, not survey_products.py's) (a review probe: a hazy week, one clear day and six hazy
    readings 0.33-0.55 deg off it, lost six of seven days with no word). Such days are still left
    out: keeping them when they are most of the window was tried and dropped, because the sandbox
    build with the six real storm frames (a 4-day window there) then KEPT c1 26-28 Sep, the very
    days c1 turned -1.2 deg. No saved why says 'left out' (with `--keep-moved-days` the README
    quoted a why that said so for a day it called KEPT). Which days the README calls left out or
    KEPT, and why, comes from the detection's own stamp (its left-out days, and whether it ran with
    `--keep-moved-days`), never from the options of the run that rewrites the README: a pointing-only
    or partial build said both 'KEPT in the detection (most days differ ...)' and 'left out of the
    detection' for the same days (review 2); a build whose detection has not run now says so, and
    so does one whose detection ran with other pointing results (the pointing step run again on its
    own since, e.g. after a change of the rule: its stamp's left-out days are not those the current
    results give), naming what that detection left out. A stamp of an older build (the deployed
    code's) does not record `--keep-moved-days`; it is never read as having run with it: when its
    left-out days are not those the current results leave out by default, the README says it ran
    with other pointing results or with `--keep-moved-days` and that its record does not say which
    (review 3: such a stamp that left out no day, after `--steps pointing` with this rule flagged
    c2 26 Sep, made the README say 'KEPT in the detection (--keep-moved-days)' while the step said
    'LEFT OUT of the detection'). `--keep-moved-days` leaves out no day, so it is offered as the
    reason only for a stamp that left out none; one that left days out ran with other pointing
    results, and the README says that alone. Days these results keep against the horizon are 'kept'
    only once the detection has run with them: after a pointing-only rerun over a deployed build that
    left c2 26/27 Sep out on the old rule, the README said 'kept, although the sea-horizon check alone
    would have left them out' for the days the detection on disk had left out, and the STORM caveat
    called them '(matches) left out by the pointing check' (review 4); it now says these results keep
    them and the detection on disk left them out, kept once it runs again, and the STORM caveat says
    'left out by an earlier pointing result'. The documented full command reruns the detection and
    its README matched a fresh build's (review 4). The console of a pointing-only run (`--steps
    pointing`) said 'LEFT OUT of the detection' as if done; it now says 'to be LEFT OUT of the
    detection ... when the detection runs again with these results', with what the detection on
    disk left out (or that none has run), and 'LEFT OUT' only when the run includes the detection
    (`test_pointing_verdicts`).
  * **The NUC's 2026-09-29 table under the rule** (`test_survey_products.py`,
    test_pointing_verdicts, on the NUC's rows with the edge numbers of the real frames): c1 26 and
    28 Sep UNCONFIRMED (no matched features, a misread horizon), 27 Sep DIFFERENT POINTING (the
    features' -1.21 deg of pan on 48 inliers; the horizon's +4.82 deg named a misread), 29 Sep -
    2 Oct matches; c2 every day matches (26/27 Sep kept, the horizon overruled; 28 Sep: its fit
    failed, 393 features decide). Left out: c1 26-28 Sep, as before, with the measured reason; c2
    none (was 26-27 Sep). The NUC's rows predate `turn_sigma`; with the values the real storm frames
    project for c2 26-28 Sep (~17 / ~9 / ~9, the window-dirt bullet above) the verdicts are the same.
    If 26 and 27 Sep read under 4, both are UNCONFIRMED and left out, as the deployed rule left them
    out; 28 Sep (its fit failed) follows them only if its own match also reads under 4: at its
    projected ~9 its 393-inlier match is a reading and the day matches (3 / 3 / 8.4: 26-27 Sep left
    out; 2.0 on all three: 26-28 Sep left out, one day more than the deployed rule, a day lost, not a
    wrong one; all three cases pinned in the test). A value under 4 loses a feature reading; it never
    keeps a day the deployed rule left out.
  * **The six real frames end to end** (a sandbox build of 2026-09-29 with them and a 7 Oct frame
    standing in for 29 Sep as its reference): c1 26-28 Sep UNCONFIRMED (2-9 inliers against 7 Oct; the
    NUC's 29 Sep reference gave 48 on 27 Sep), c2 26 Sep UNCONFIRMED (25 inliers against 7 Oct; 73
    against the NUC's 29 Sep), c2 27/28 Sep matches (102 / 69 inliers, <= 0.08 deg, against the
    7 Oct 16:00 frame itself; a review build that used a gamma and noise copy of it as the
    reference read 106 / 77: the counts depend on the stand-in). The only real clear 2026 frame in
    the sandbox is 7 Oct 16:00 (c1 and c2): the 198 stand-in frames named 29 Sep - 5 Oct are byte
    copies of it (md5; that folder has since been removed, and this round's rebuilds link the
    7 Oct frame as 29 Sep 14:00 instead), and the lens4 'Oct 5' frames are renders. The same days
    come out of this build under the final rule, c2 27/28 Sep at turn_sigma 14.0 / 6.5 (its window
    holds 4 days, so c1's three left out days are most of it and the step says so).
  * **Review scenarios, end to end** (`survey_products.py --steps pointing` on the Python 3.8 /
    numpy 1.17 / OpenCV 4.5 venv; real 7 Oct 16:00 and storm frames, exact ray rotations, fogged
    land, the same synthetic drops on every day; scratch, outside this repository) [REAL frames,
    SYNTH changes]: dirt with a fogged, tilted 2 Oct (G): c1 2 Oct UNCONFIRMED, left out (was
    'matches'); a 0.6 deg tilt on 30 Sep and 1 Oct with the land fogged (E): DIFFERENT POINTING on
    both cameras (were 'horizon only'), the one-day 1 deg roll UNCONFIRMED; dirt on every day with a
    pan, a tilt and a fogged tilt (F): all three found on c2 (the fogged one confirmed by the
    matched tilt of 1 Oct), c1's fogged one UNCONFIRMED. On c1 in E and F only three days are
    measured (the storm days are not), two of them moved, so the 'most days differ from the
    reference' guard kept them, with its warning; c2 left them out. Since review 3 c1 leaves them
    out too, and names the other pointing where the moved days agree (E's two tilted days: pinned in
    the test). Scenarios A-D (moves of
    0.3-1.0 deg on clear and storm days): every clear day moved by more than 0.3 deg of tilt or roll
    or 0.5 deg of pan is DIFFERENT POINTING, and the 0.3 deg ones are 'small change'; storm days
    whose features matched are measured (c2 27/28 Sep in A); storm days without matched features
    are UNCONFIRMED, except a pure 1 deg pan with the horizon unfitted (A, c1 28 Sep: 'unchecked',
    nothing there can see a pan). The 'most days differ' guard turned on where the scenario moved
    most measured days (A c2, D c1) and kept them; since review 3 they are left out.
  * **Review 2 scenarios, end to end with this rule** (`--steps pointing`, the station-floor venv;
    scratch, outside this repository) [REAL frames, SYNTH changes]. The review's own folders were
    removed from the scratchpad, so its scenarios were re-made from its recipe: the six real storm
    frames as 26-28 Sep 17:00, the real 7 Oct 16:00 frame (gamma, noise and JPEG per frame) as 29 Sep
    - 2 Oct at 16:30 and 17:00, exact ray rotations, and for DIRT2* the same 500 soft drops on the
    land in every frame, the reference included. Each was also run with the deployed rule (ddde694)
    on the same photos. c2 27/28 Sep turned +0.40, +0.45 or +1.0 deg of tilt or +0.45 deg of roll
    read 0.39-1.01 deg on 63-95 inliers: DIFFERENT POINTING on both days, left out (deployed, +0.45
    deg of tilt or roll: 27 Sep DIFFERENT POINTING, 28 Sep a 'small change', kept). +0.30 deg: 27 Sep
    read 0.303, DIFFERENT POINTING, 28 Sep 0.297, a small change (deployed: the same). A 0.4 deg pan:
    a small change on both days (the pan is judged by 0.5 deg). A clear-window 0.3 deg tilt on 1-2 Oct
    (T03): a small change on both days on both cameras (deployed: the same; since review 4, whose clear
    horizon confirms within 0.1 deg at any inlier count, DIFFERENT POINTING where the horizon read just
    over 0.3: c1 1/2 Oct and c2 2 Oct, recomputed from the rows); 0.6 deg (T06):
    DIFFERENT POINTING. DIRT2 (c1 turned -1.2 deg on 26-28 Sep, under the drops): c1 27/28 Sep read
    0.00 deg on 50 / 66 inliers at turn_sigma 1.3 / 2.2, UNCONFIRMED and left out with 26 Sep
    (deployed: 28 Sep 'matches', kept); c2, at rest, 26/27 Sep 'matches' at 5.7 / 6.6 and 28 Sep
    blind at 3.3 with its fit failed, 'unchecked', kept. DIRT2_ST10 (DIRT2 with c2 tilted +1.0 deg on
    27-28 Sep): with these drops neither the scene (32 / 29 inliers, at the true turn) nor the dirt
    reached 40 inliers and both horizon fits failed (52 / 71 px): 'unchecked', KEPT, as by the
    deployed rule. A turned camera whose features stay under 40 inliers and whose horizon cannot be
    fitted is not seen by either rule (the review's own DIRT2_ST10, with other drops, had a dirt
    winner of 244 inliers, blind at 2.1, next to an ambiguous 27 Sep: UNCONFIRMED there). Without
    drops c2 27/28 Sep match at turn_sigma 12.2 / 4.9 and stay 'matches'; the clear stand-in days read
    'horizon only' where the first version read 'matches' (copies of one frame: blind, 0.8-3.5), kept
    either way. Earlier in this round: a re-made simR (the real 17:00 frames with perturbed copies at
    16:30/17:30): c1 28 Sep's 3-frame fit failed (11.8 px) and is UNCONFIRMED next to 27 Sep (was
    'unchecked', kept); c2 27/28 Sep read turn_sigma 14.6 / 5.6, 'matches'. A re-made simX2 (a
    planted clear-looking edge at +130 px on c2 26, 27, 28 and 30 Sep): the window's offset is the
    true 34 px over the 3 clear days (was 131 px); the stand-ins' matches are blind, so the four
    front days, sharing a clear jump with no feature reading, read DIFFERENT POINTING and, as 4 of
    the 7 measured days, the 'most days differ' guard kept them, with its warning (with real
    day-to-day matches, as in the pinned test, they are contradicted and UNCONFIRMED). Since review
    3 the guard keeps nothing: those 4 days, which agree with each other, are left out as the
    window's other pointing and the build is partial (4 days lost to a front that the stand-ins'
    blind matches could not contradict).
  * **Review 3 scenarios, end to end with this rule** (the review's own photo sets: the six real
    storm frames as 26-28 Sep, the real 7 Oct 16:00 frame with the NUC's day-to-day turns as 29 Sep
    - 2 Oct, exact ray rotations; `--steps pointing`, the station-floor venv; the 20 sets run once,
    their verdicts recomputed from the rows with the final rule, and H_T06, REF_T06, S_T06, S_T10 and
    the base set run again with it) [REAL frames, SYNTH changes]. Against the review's run of the
    previous form of this rule: the base set and the seven L_* sets (0.3-1.0 deg of tilt, roll or pan
    on 1-2 Oct) give the same verdicts and the same days left out. H_T06 (c1 and c2 tilted exactly
    +0.6 deg on 30 Sep - 2 Oct): c1 read +0.59-0.60 deg on 1674-1686 inliers, 3 of its 4 measured
    days, so the 'most days differ' guard had kept all 7 c1 days, the UNCONFIRMED storm days with
    them; now 6 of 7 are left out, the other pointing is named (+0.60 deg of tilt, median) and the
    build is partial; c2 (3 differ, 3 at the reference's) as before. REF_T06 (the reference day 29 Sep
    tilted 0.6 deg, every other day at the calibration's pointing, the case the guard was for):
    both cameras name the other pointing (c1 3 days, c2 5) and leave out every day but the reference
    day, so the product rests on the one day that moved, and the build is partial, saying so; the
    guard had kept every day (6 right, 1 wrong). S_* (c1 and c2 turned 0.3-1.0 deg on all three
    storm days): c1 28 Sep, its fit failed (8.3-50.5 px) and its features unmatched, stays UNCONFIRMED
    next to 26/27 Sep, misread two days running, in 8 of 9; S_T10, where 27 Sep's fit failed too,
    kept 27/28 Sep under review 3's rule (its photo set is gone; review 4's ST10_S3, the same shape,
    is now left out, above). A NUC-like window (turn_full: c1 as on the NUC, and an exact +0.45 deg
    roll on 30 Sep and 1 Oct read on 2103-2286 inliers): 3 of 5 measured days differ, not in one way
    (a -1.21 deg pan, a +0.45 deg roll): no other pointing; the guard had kept all 7, now 5 are left
    out (pinned in the test, with H_T06). End to end (the review runner's full build of that window,
    its synthetic storm waterlines): c1's waterlines hold 29 Sep and 2 Oct only, where the DEM had
    gridded 52 c1 frames of all 7 days, the rolled ones among them. A detection stamp written as the deployed code writes it
    (no `--keep-moved-days` recorded, no day left out) under results that leave out c1 26-28 and
    c2 26 Sep: the README says the detection left out no day where these results leave out those,
    by other pointing results or `--keep-moved-days`, never 'KEPT in the detection
    (--keep-moved-days)'. A turned match under 100 inliers that reads 0.28 deg with a clear horizon
    at +0.37 is DIFFERENT POINTING (it was a 'small change'; since review 4 at any inlier count, the
    two agreeing within 0.1 deg).
  * **Review 4 scenarios** (the review's 40 photo sets: the six real storm frames as 26-28 Sep, the
    real 7 Oct 16:00 frame with the NUC's day-to-day turns as 29 Sep - 2 Oct, exact ray rotations of
    0.3-1.0 deg of tilt, roll or pan on storm and clear days, fogged land; `--steps pointing`, the
    station-floor venv, no forcing built, so the storm days are the STORMS ones, 25-26 Sep) [REAL
    frames, SYNTH changes]. Their measured rows were judged again with this rule, and the eight sets
    it changes or that test it (ST10_S3, S2728_T10_FOG, P10_30_FOG01, P10_L2_FOG02, T03_L2, REF_T06,
    T06_30_FOG01, base) were run again end to end: the same verdicts. Turned days kept on either
    camera, over the 33 sets whose turns the review's summary lists: 27 by review 3's rule, 17 by
    this one; the 10 now left out are ST10_S3 c1 27/28 Sep,
    S2728_T10_FOG c1 27 and c2 27/28 Sep (storm runs), P10_30_FOG01 1 Oct and P10_L2_FOG02 2 Oct on
    both cameras ('horizon only' next to a measured pan), and T03_L2 c2 2 Oct (a 0.30 deg tilt, the
    tolerance itself, confirmed by a clear horizon reading 0.303). The 17 still kept: STAY_T06_27
    (10: the camera moved on 27 Sep and stayed, the reference with it: one pointing, the
    reference's), REF_T06's reference day (2: the product rests on it, the build partial, with the
    `--window` that builds on the other pointing), and 0.30 deg turns at the tolerance (ST03_S3 c2
    27/28 Sep, T03_L2 c1 1/2 Oct and c2 1 Oct). No unturned day outside the storm is newly left out.
    A pointing-only rerun over a deployed build (the review's synthB_dep, which left c2 26/27 Sep out
    on the deployed rule) now writes a README that says what the detection on disk did and keeps
    nothing it left out.
  * [NUC] With c2 26-27 Sep kept, their live rows reach the detection, and the DEM unless its wave
    filter (offshore Hs > 1.5 m) drops them: the 2026-09-29 numbers of section 3.3 may move.
  * [SYNTH] The sandbox fixture's rendered horizon sits near the limits: Jan c1 and Mar c2 pass
    (prominence 14.9-22, rival 0.49-0.62), Jan c2 does not (prominence 6.5-8.0), so the fixture's
    Jan c2 days now read 'unchecked' (were 'horizon only') and its rendered offset is no longer
    reported as one. Nothing is left out on either fixture date, as before.
  * **Sandbox rebuilds with this rule** (the commands of section 3, fresh output roots; outputs
    outside this repository): 2025-01-23 and 2025-03-06 [SYNTH] and 2026-09-29 with and without the
    7 Oct stand-in photos [REAL rows] give the same left-out days (none) and the same headline
    numbers as section 3 (every DEM - survey and waterlines - survey value). What differs: the
    pointing CSVs carry the edge and runner-up columns; Jan c2 'unchecked' (above); a day with no
    second photo says so, not 'features unmatched'; the HIGH WAVES caveats count the frames the DEM
    gridded (Jan: 40 before, 60 after, the 20 during left out by its wave filter, where it said "the
    DEM grids the frames of both sides together: ... 20 during"; Mar: 36 after, not 40, and 4 left
    out); the 2026-09-29 STORM caveat says the DEM grids no frame of 26-28 Sep (the sandbox rows
    start 29 Sep). The pointing step took 29 s (Jan) and 39 s (Mar, on a loaded machine) against
    41 and 26 s before: the second consensus and the edge numbers cost little. Rebuilt again with
    the final rule (turn_sigma, review 2; Jan, Mar and 2026-09-29 in their own output roots, the
    detection up to date, so only the pointing step and what follows it reran; plus the photo
    stand-in and six-storm-frame builds): the same left-out days and the same headline lines. The
    fixture's Mar c2 days, whose rendered photos match at 51-59 inliers and 0.001-0.022 deg (no
    drift between days: turn_sigma 0.7-3.4), now read 'horizon only' instead of 'matches', kept
    either way, and the README adds 'pan not measured' for them. A real camera that did not move
    at all between two days reads the same way: its day loses the feature reading, which only
    matters when its horizon also jumps on an edge that is not clear (then UNCONFIRMED). Rebuilt
    once more with the rule of review 3 (POINTING_VERSION 9; the same roots and commands; the Jan
    and Mar detection up to date, so their pointing step and what follows it reran, 26 s and 16 s;
    the live-era roots rebuild every step): the same left-out days (none on the fixture dates and
    the live roots; the storm build c1 26-28 Sep and c2 26 Sep) and every headline line identical.
    The Mar README now says why the pan was not measured on its 'horizon only' days (their features
    matched within their own noise), and the stand-in and storm builds' WHAT THIS IS line adds the
    DEM's own count (85 of the 90 waterline frames, on 29 Sep - 2 Oct). Rebuilt again with the rule
    of review 4 (POINTING_VERSION 10; the same roots and commands, the Jan and Mar detection up to
    date): the same left-out days and every headline line identical; the pointing CSVs add
    `next_to`, the pointing JSON the window's storm days (Jan 19-20, Mar 6-7: offshore Hs over 1.5 m;
    the 2026 roots 26 Sep, inside STORMS, and 29 Sep, 1.52 m), which change no verdict there (no
    misread day with unread neighbours, no measured pan next to a 'horizon only' day). The review
    runner's full builds of the storm window (real, synth and synthB photos, its synthetic storm
    waterlines) give the same left-out days and headlines; one why adds the measured pan it names
    ('a pan of -1.22 deg, which no horizon sees').
* **Re-check.** Each product README, `sea horizon vs the calibration` and the KNOWN CAVEATS
  pointing block; `pointing/pointing_<cam>.csv` (with the edge numbers `horizon_edge`,
  `horizon_prominence`, `horizon_rival`, `horizon_sky_above`, `horizon_to_limit_px`, and the
  match's `turn_sigma`, `runner_up_inliers`, `runner_up_d`); the step prints each day's why under
  its table.

### 4.6b Per-day pointing: the live log and the opt-in correction (`pointing_daily.py`)

* **Why.** Section 4.6 measures each day's turn and leaves a turned day out; the live cron
  measures nothing and grids every frame with one calibration. The coastal-imaging practice
  is to measure the turn on static land features in each image and to update the pointing with
  it (Rodriguez-Padilla et al. 2020; Pearre & Puleo 2009). At Sisal, stabilisation cut the
  shoreline position error by about 40% (Arriaga et al. 2022). View angles also drift with the sun
  (Bouvier et al. 2019), which a day-by-day record can test here.
* **What changed, and what did not.**
  * `pointing_daily.py` (new). It has the gates, the corrected pointing and the live log; its
    docstring gives each rule and its evidence. The gates are: a matched reading (not ambiguous),
    40 or more inliers, `turn_sigma` 4 or more, inliers spread 180 px or more, a turn of 2.5 deg or
    less, not UNCONFIRMED and not the reference day. The first three are `survey_products.py`'s own
    constants.
  * `--correct-pointing` adds two gates of the day, both at `MATCH_ERR_DEG` (0.1 deg):
    * **A turn of more than 0.1 deg** in pan, tilt or roll. A smaller one is within the match's own
      error against another day, so that day is at rest and is gridded as by default. `turn_sigma`
      does not include this error: real at-rest matches read 4.9-18.5. The corrected days are
      therefore the turned ones: the days the default leaves out or keeps as a 'small change'.
    * **The pointing held through the day.** The turn is measured on one probe frame (nearest
      17:00 UTC) and maps every row of the UTC day. The pointing step therefore also matches the
      day's first and last photos of the detection against the same reference. Each must pass the
      gates and read the probe's turn within 0.1 deg. A day the camera turned or came back during
      is not corrected. Neither is a day whose first or last photo cannot be read (fog, rain): it
      stays left out when the default leaves it out, and the README gives the reason. These extra
      matches run only with the option, and only on days that would otherwise be corrected.
  * The compare step's C = 0 sensitivity re-projects a corrected day's lines with that day's EO
    (`survey_compare.py --camera-eo-day`), not the calibration's. Otherwise it would undo the
    correction and count the difference as setup effect.
  * The corrected EO is the calibration's position with its angles plus the measured change. This
    is exact for `pointing_check.measure`. It is written next to the waterlines it mapped, and no
    pinned file is edited.
  * `survey_products.py --correct-pointing` is **opt-in**. It builds only in a root named
    `<root>_pointing-corrected`, refuses a blind date and refuses `--eo`. It detects a passing day
    instead of leaving it out and maps its rows with that day's pointing. Every other day is handled
    as in a default build. The README has a KNOWN CAVEATS line `POINTING CORRECTED PER DAY` and a
    camera line. Provenance has `pointing_check.pointing_correction`, the record the detection's
    stamp keeps.
  * **Default builds are unchanged.** Without the option no signature gains a key, and the compare
    command is the same. The new `survey_compare.py` reruns the comparisons and the plan-view map
    once, with the same numbers. The default README and provenance gain no line or key, and the
    default detection leaves out the same days (`test_pointing_daily.py`).
  * The live cron (step 7b, `POINTING_LOG_ENABLE=1`) **only logs**. It writes
    `archive/pointing_daily_<cam>.json`, its own reference frame in
    `archive/pointing_daily_reference/<cam>/` and one `pointing <cam> <day>: ...` line per day in
    `logs/timex_cron.log`, with no WARNING unless the script itself fails. The live calibrations are
    used as they are. Nothing is written to `calibration/pointing/`, where `owg.sh`'s hourly monitor
    reads its bank.
* **[SYNTH] Recovery** (`test_pointing_daily.py`; `pointing_daily.py --self-test`; c2's lens and
  live EO, a synthetic scene).
  * Planted turns of 0.05 to 2 deg were read back to under 0.001 deg (4,570-4,900 inliers; the same on
    Python 3.11 / OpenCV 5.0 and on the station floor, Python 3.8 / OpenCV 4.5.1 / numpy 1.17).
  * Waterline points at 56-397 m sat 0.09 / 2.08 / 4.98 / 3.63 m (median) off with the calibration,
    up to 56 m at range. Corrected, they sat 0.001 m off (0.010 m at most).
  * c1's measured storm pan (-1.214/+0.004/+0.030 deg), planted on c2: the live-era build put that
    day's lines 1.9 m (median) off uncorrected and within 4 mm with `--correct-pointing`. Every
    other row was identical to the default build's. The historical path behaved the same way, with
    the day no longer in `--skip-days`.
  * The corrected rows are string for string what `georectify.py` gives with the day's EO file.
    Every other row is unchanged, byte for byte.
  * Not corrected:
    * an unturned frame (`turn_sigma` 1.2-1.6);
    * dirt on the window that wins the match ('ambiguous', `turn_sigma` 1.5-1.9);
    * a scene too faint to match ('ok' at zero turn, `turn_sigma` 3.1);
    * a 3.0 deg turn (measured and logged, but over the limit).
  * Two copies of one image match with no noise at all and read a zero turn as many standard errors
    from none. The live-log test therefore gives each synthetic frame its own sensor noise, as a
    camera does.
* **[NUC] Evaluation, step by step.** Nothing here is validated on real photos yet.
  1. After the pull, run both of these:
     ```
     python3 test_pointing_daily.py               # ends "all pointing_daily tests passed" (~3 min on the floor venv)
     python3 pointing_daily.py --self-test --image archive/images_timex/<a clear c2 timex>.jpg   # ends PASS
     ```
     The second plants the same turns on a real c2 frame (no scipy needed) and recovers them.
  2. **The live log**, after the next cron run:
     ```
     grep "^pointing c" logs/timex_cron.log | tail
     ```
     * If it says `no reference`, the calibration's own day (2025-11-13) is no longer in the archive.
       Give a clear day whose pointing is the calibration's:
       `python3 pointing_daily.py --camera c1 --reference-day <day>`. A day a survey-product pointing
       table reads 'matches' against the calibration day is one.
     * Then backfill the storm:
       ```
       python3 pointing_daily.py --camera c1 c2 --days 2026-09-20 2026-10-10
       ```
       (~3 frames a camera-day; time it). Expect c1 26-28 Sep at about -1.2 deg of pan ('MOVED')
       where the survey product measured -1.214 deg on 27 Sep, and back by 29 Sep. If the land was
       unread on 26 and 28 Sep, the log says 'no reading' for those days.
     * The log's `d_deg` should agree with each survey build's `pointing/pointing_<cam>.csv` within
       ~0.1 deg on days both read: the same matcher, other frames and another reference.
     * `range_deg`, the spread between one day's frames, is the diurnal-drift test. Spreads over
       ~0.1 deg on sunny days and not on overcast ones would be the thermal drift of Bouvier et al.
       (2019).
  3. **The correction against surveys.** Compare each date three ways, each in its own root: the
     default product (already in the default root), the corrected one, and every day kept
     uncorrected (the before/after on the same frames).
     ```
     R=/mnt/I2Rgus_Data/survey_products            # the default products: already built there
     for D in 2025-01-23 2025-03-06 2026-09-29; do
         python3 survey_products.py --date $D --correct-pointing --output-root ${R}_pointing-corrected
         python3 survey_products.py --date $D --keep-moved-days --output-root ${R}_keepmoved
     done
     ```
     * A 2025 date reruns its detection in each new root (~38 min for 2025-01-23 and ~20 min for
       2025-03-06, section 1). Start after ~21:30 local.
     * 2025-01-23 and 2025-03-06 compare with INDEPENDENT lidar. The 2026-09-29 window (26 Sep -
       2 Oct) holds the c1 storm. Its RTK is CIRCULAR for C, but C is the same in all three builds,
       so their difference tests the pointing alone.
     * Read the corrected README's `POINTING CORRECTED PER DAY` line: which days, by how much, on
       which frames, and how far their lines moved. Its 'NOT corrected' list gives, for each day
       measured to differ, the gate that kept it out (for example, the pointing did not hold
       through the day).
     * Only turned days are corrected (over 0.1 deg). On a date with no such day, the corrected
       build's waterlines are the default's, row for row. The README line then says 'no day passed
       the gates'.
     * Compare per camera in `compare/` the DEM - survey median and NMAD of the three, and the
       waterlines - survey of the corrected days against the other days.
  4. **Decision.** Make the correction the default only if both hold on the INDEPENDENT surveys:
     * the corrected DEM - survey (median, NMAD, per camera) is no worse than the default's;
     * a corrected day's waterlines - survey agree with the unturned days' within their NMAD, where
       the same days uncorrected (`_keepmoved`) do not.

     An independent date with no corrected day gives no evidence either way, because its two
     builds are the same. The rule is read only on the independent dates that have a corrected day.
     If none has one, the rule cannot be applied and the correction stays opt-in. The storm window
     (2026-09-29) then shows only that the correction is consistent with its own survey.

     Until then it stays opt-in. A live correction would follow only after this, and as its own
     change.
* **Not corrected, by design.**
  * The window's constant offset against the calibration: the sea horizon's +0.5 to +0.9 deg of
    tilt on the 2026 cameras (section 4.6) may be the lens model. The correction aligns each day
    with the reference frame's pointing, taken as the calibration's, as the pointing step does.
  * Days nothing could read: they stay left out, as by default.
  * The detector's search. Only the georectification is corrected. A historical era's search
    envelope is placed with `--eo`, and the live crop is fixed. Both are the calibration's, padded by
    0.03 / 0.06 of the frame height (~61 / ~123 px). That is ~1.4 / ~2.7 deg of tilt for c1
    (fy ~2573 px) and ~1.0 / ~1.9 deg for c2 (fy ~3681 px). On a corrected day tilted ~1 deg or
    more, or rolled so that the band's ends move as far, part of the waterline band can fall
    outside the search, and the detector can follow another edge. c1's +1.17 m lines already sit
    ~33 px below its envelope floor at the calibration (`waterline_consistency.py`). The gates still
    allow up to 2.5 deg, so read such a day's lines in the comparison before trusting them.

* **References by time of day, and a bank that grows from passing frames (Dec 2026).**
  * **What went wrong.** `archive/pointing_daily_c1.json` and `_c2.json` read 'no reading' on every
    day from 20 Oct to 9 Dec 2026 (25-26 Nov: 'no frames'). A read-only diagnostic on the NUC (10 Dec;
    `pointing_check.match` / `solve_rotation` on `archive/images_timex`, 2448 x 2048, against the one
    bank frame of 2 Oct 14:30 UTC, the live EO, no mask), inliers at 0.05 deg:

    | pair | c1 | c2 |
    |---|---|---|
    | bank 2 Oct 14:30 -> 2 Oct 17:00 (same day) | 631 | 965 |
    | 10 Dec 15:00 -> 10 Dec 18:00 (same day, 3 h apart) | 2 | 6 |
    | bank 2 Oct 14:30 -> 10 Dec 18:00 | 3 | 2 |
    | 2 Oct 17:00 -> 10 Dec 18:00 | 2 | 7 |
    | 15 Nov 17:00 -> 10 Dec 18:00 (about the same time of day) | (15 Nov foggy) | **77** |

    In winter the low sun moves the bluff's shadow across the beach through the day (c1's 13:00
    EST picture is mostly shadow), so frames hours apart do not match, and the October 14:30 frame
    matches no December frame. Frames at the same time of day weeks apart still do. The log sampled
    3 frames spread over 13-20 UTC (13:00 / ~16:30 / 20:00), never 14:30. The hourly monitor
    (`owg.sh` -> `pointing_check.py`, the same single reference) logged c1 79 ok / 998 unmatched and
    c2 137 ok / 1 moved / 939 unmatched of 1,077.
  * **What changed** (`pointing_daily.py`'s docstring, part 3, gives each rule):
    * Each frame is matched against up to 3 references nearest its UTC time of day (then the closest
      date), and a day's frames are taken within 45 min of the references' times of day, the frame
      nearest each reference's time first (the 14:30 frame for the 14:30 anchor), the last one
      45-90 min away where the bank may grow (`--frames`, `--utc-hours` keep their meaning; with no
      reference near, the frames spread over the hours as before).
    * The bank's ANCHOR is the reference as before (the owner's bank at this calibration, else the
      log's own). A frame that passes every gate on a day that reads 'ok' becomes the rolling
      reference of its UTC hour in `archive/pointing_daily_reference/<cam>/rolling/`, with its
      absolute pointing (the calibration plus the change measured through its chain), its chain
      depth and its accumulated 1-sigma error. Per link: the larger of
      `pointing_check.rotation_se_deg` (the rotation's formal error about its worst axis from the
      inliers' residuals, 0.0003-0.02 deg) and a floor from the planted rotations against another
      day (0.040 / 0.038 / 0.024 deg at 40-59 / 60-99 / 100+ inliers: the study's largest errors
      0.101 / 0.094 / 0.060 taken as ~2.5 sigma), since a change of light moves the features more
      than their scatter says; links add in quadrature. So the 0.05 deg cap binds as the error it
      means: 4 links of 100+ inliers, 1 of fewer; past it the frames still read but nothing is
      added, and once the slots' last references stop matching the log reads 'no reading' until an
      anchor of the season is given. One reference per hour in use, superseded by a newer passing
      frame once 7 days old (`--refresh-days`) or by a shallower one, and only by one of 80+
      inliers or no fewer than it had. Superseded references are kept (~1 MB each, ~8 a week a
      camera): a day is measured against the references its hours held before it, so a range
      measured again reads as before. Caps: depth 30, 0.05 deg (`--max-chain-depth`,
      `--max-chain-sigma`). Never added: a day that reads 'moved' / 'MOVED', a frame over 0.1 deg
      from the calibration, a BLIND date, and a frame read through a rolling reference at
      turn_sigma under 8 unless a reference of another day reads it within 0.1 deg (dirt on the
      window that stays for days is in last week's frame too and matches at zero turn from it: in
      the review's trials a dirt-only consensus passed the gates at turn_sigma 4.0, ~5% of such
      frames). A new calibration, or a change of the anchor frames, starts a new chain in its own
      folder (`rolling/<chain_id>/`).
    * `d_deg` is still the change from the calibration (through the anchor), so the gates,
      `would_correct_eo_deg` and `storm_watch.py` read the same quantity. `turn_sigma` and the
      'ambiguous' call stay relative to the matched reference, where dirt on the window matches at
      zero turn. Each frame records its reference, `chain_depth` and `chain_sigma_deg`.
    * `--no-rolling` gives the behaviour before, for comparison. `pointing_check.measure` gained
      `feat=` (a frame's features computed once for several references) and `rot_se_deg`.
  * **[SYNTH]** (`test_pointing_daily.py`): a scene whose look changes with the time of day and, slowly,
    with the season. One 14:30 reference with frames spread over the hours reads no day of 7. The new
    log reads all 7 within 0.005 deg of a planted drift (0.05 required), through the anchor while it
    matches and then a chain 3 links deep (accumulated 0.042 deg with the floor; formal 0.005 deg).
    The same range measured again reads exactly as before. A planted 0.5 deg turn reads MOVED that
    day and the next, and neither is added. The caps, the bank's rules one by one (a 'moved' day, a
    frame over 0.1 deg on an 'ok' day, a weaker frame, a re-measured day), `--redo-no-reading`, a new
    calibration, a new anchor frame, dirt against a rolling reference (dirt in both the reference
    and the frame, scene lost, a 0.2 deg turn: never added) and the lock are tested too.
  * **[NUC] Try it first, without touching the live log** (`--log-dir` a scratch folder: the log, its
    lock and its rolling bank go there; the archive's frames and `calibration/pointing/` are only
    read):
    ```
    python3 pointing_daily.py --days 2026-10-02 2026-12-09 --log-dir /tmp/pointing_try
    python3 -c "import json; d=json.load(open('/tmp/pointing_try/pointing_daily_c2.json'))['days']; [print(k, v['status'], v.get('d_deg'), v.get('chain_depth'), v.get('chain_sigma_deg'), [(f['time_utc'], f.get('inliers'), f.get('turn_sigma'), f.get('reference_kind')) for f in v['frames']]) for k, v in d.items()]"
    ```
    A range that starts late (e.g. `--days 2026-11-20 2026-12-09`) has only the 2 Oct anchor to start
    from, 7 weeks of season away, and will mostly read 'no reading': the bank has to grow from the
    anchor's day.
  * **[NUC] Backfill, once** (both cameras, in date order from the anchor's day to yesterday, so the
    bank grows forward; every day of the range is measured again):
    ```
    python3 pointing_daily.py --days 2026-10-02 $(date -u -d yesterday +%F)
    grep "^pointing c" logs/timex_cron.log | tail     # the cron's own lines after; the backfill prints its own
    ```
    About 4.4 s a camera-day at `--frames 3` on the floor venv (2.3 GHz Xeon: SIFT ~0.5 s a frame, a
    match ~0.5 s, up to 3 matches a frame and 2 more to confirm one for the bank): ~10 min for 69
    days and both cameras there. Expect a few times that on the NUC (~30-60 min, untimed;
    `--frames 2` takes two thirds). It locks each camera's log (`archive/.pointing_daily_<cam>.lock`):
    a cron run meanwhile skips the camera, and logs its days on a later run. The cron never revisits
    a day it logged, so end the range at yesterday, not at a fixed date. Run again over the same
    range, it reads the same. `--redo-no-reading` keeps the days that read as logged (still measured,
    so the bank grows through them). To start the bank afresh, remove
    `archive/pointing_daily_reference/<cam>/rolling/` first. Then read the log's `chain_depth`,
    `chain_sigma_deg` and each day's `bank`. A day 'no reading' in a row of readings is fog or rain. A
    run of them that starts at some date means the chain lost the light or reached its cap: give an
    anchor of that season (`pointing_check.py --add-reference`, which also starts a new chain). Also
    count the frames read through a rolling reference whose `why_not` is "turn_sigma ... under 4": a
    camera at rest against a near-identical same-hour reference reads within its own noise, as
    against the anchor today; many of them mean the bank stalls on a still camera.
  * **Still missing: the hourly monitor.** `owg.sh`'s `pointing_check.py` still matches every hour
    against the one bank of `calibration/pointing/<cam>/` and logs the winter frames 'unmatched'.
    It is unchanged here. Adding bank frames of other hours and seasons
    (`pointing_check.py --add-reference`) helps both it and this log's anchor. Until then, this log is
    the winter record.

### 4.6c Re-solving the live calibration (`calibrate_eo.py`, a diagnostic)

* **What it does.** It solves the live CACO05 2025-11-13 EO of each camera again from the targets
  that calibration was made from (`calibration/2025-11-13_Marconi_Extrinsic_Targets_<cam>_xyz.csv`,
  `gcp_uv_<cam>.csv`, the 2024-08-01 IO, the live EO as the start), and reports how well the pointing
  is known, with one solver for every check, so each check describes the EO it writes. The solver
  is whitened least squares on the pixel residuals (Levenberg-Marquardt, numpy only). The pixel
  sigma is each parameter set's own residual RMS per coordinate. A surveyed camera position can be
  added as a prior (`--camera-position E N Z SIGMA_H SIGMA_Z`). It runs:
  * **The free set.** `--free auto` solves all six parameters and the three angles (the position held
    at the live EO's), leaves each target out with this solver, and keeps the set with the lower
    leave-one-out ground RMS. The other set is a sensitivity, with its cross-shore difference at the
    data's ranges (the model-choice term).
  * **The checks.** Multi-start (12 starts, +/-1 m, +/-2 deg). A soft-L1 robust re-run with each
    target's weight (a check: the plain solve is the one written). Jacobian and jackknife
    covariances, with Student's t intervals and correlations.
  * **On the ground.** The cross-shore sigma at the data's ranges (c1 60/75/90 m, c2 100-300 m;
    z = 0 and 1 m; the middle columns; `georectify_uncertainty.monte_carlo`), its DEM equivalent
    at slope 0.10, the shift from the live EO, 1 px of pick origin and the pixel footprint.
  * **The lens test.** d1, and d1 + d2, freed with each set. The verdict is the best leave-one-out
    RMS with the lens term against the best without it, flagged above a 10% gain. Each verdict
    (d1 and d1 + d2) is re-tested with each target dropped in turn, to say whether one target
    carries it. It is not an F-test on 2n pixel coordinates, which treats U and V of one target
    as independent.
  * **The sea horizon.** `--horizon <frames>` only: frames within 3 days of the EO's day unless
    `--horizon-any-epoch`, judged with `survey_products`' clear-horizon tests. It is diagnostic
    only and never a constraint: on the frame's one-sided segment, tilt, roll and the lens cannot
    be told apart.
* **Outputs.** It writes `<out-dir>/CACO05_<cam>_20251113_EO-refit.yaml` (the plain solve, headed
  `# NOT ADOPTED: ...`, with its inputs' sha256s, the free set and why, the pixel sigma, the
  leave-one-out RMS and the sds) and `<cam>_eo_report.txt` / `.json`.
* **What it refuses.** It refuses (exit 2) an out-dir in `calibration/`, any output that exists, a
  calibration's name, inputs named for 23 Oct 2024, `calibration_history.csv`, and any survey file
  (lidar, RTK, `.tif`, `.asc`, DEM, a lidar-fitted EO).
  * **The day's names.** The common spellings count: 2024-10-23, 20241023, 2024-Oct-23,
    10-23-2024, Oct_23_2024, October 23 2024, 23Oct2024 and the station's frame names
    (`...Wed.Oct.23_16_00_00.GMT.2024...`). So does a horizon frame whose epoch falls on that day.
  * **Links and folders.** Every name counts: the path's folders, each link it goes through and
    the file it reaches. The path is resolved as the system opens it, so in `link/..` the `..`
    climbs from where the link leads. Horizon frames are screened (camera, station, date) on the
    name of the file they reach, not on a link's.
  * **Usage errors (exit 6).** A NaN or infinite `--camera-position`, and a `--seed` outside
    0 to 2^32 - 1.
* **What it never does.** It never writes an IO, never touches `<cam>_geom_sigma.csv`, and nothing
  reads its output.
* **[REAL] The live inputs** (`python3 calibrate_eo.py --out-dir <dir>`: both cameras, 2000 draws,
  12 starts, seed 0; ~22 s on 3.11, ~34 s on the floor venv, the same numbers):

  | | c1 (14 targets, 29-92 m) | c2 (13 targets, 36-150 m) |
  |---|---|---|
  | leave-one-out ground RMS: all six / angles | 0.589 / **0.453** m | 1.060 / **0.410** m |
  | set used (`--free auto`) | angles | angles |
  | pixel sigma (all six / angles) | 8.66 / 8.14 px | 5.60 / 6.57 px |
  | the refit against the live EO | 0.000 m, 0.008 deg (reproduces) | 0.000 m, 0.076 deg (roll; reproduces) |
  | multi-start, both sets | 12 of 12 at one minimum | 12 of 12 at one minimum |
  | leave-one-out over 3 x the median | #214 (1.28 m, 92 m out) | none (worst #214, 0.63 m) |
  | robust: lowest weights; its move | #110 0.52, #214 0.52, #111 0.57; 0.023 deg | #212 0.23, #214 0.42, #310 0.58; 0.030 deg |
  | sd (angles), Jacobian | azimuth 0.052, tilt 0.053, roll 0.184 deg | azimuth 0.034, tilt 0.029, roll 0.175 deg |
  | sd (angles), jackknife | azimuth 0.066, tilt 0.026, roll 0.088 deg | azimuth 0.026, tilt 0.027, roll 0.084 deg |
  | tilt sd, all six (Jacobian / jackknife); z-tilt correlation | 0.203 / 0.170 deg; -0.90 | 0.089 / 0.129 deg; -0.90 |
  | cross-shore sigma, z = 0 (Jacobian, the larger) | 0.17 / 0.26 / 0.37 m at 60 / 75 / 90 m | 0.14 / 0.31 / 0.54 / 0.84 / 1.20 m at 100 / 150 / 200 / 250 / 300 m |
  | its DEM equivalent at slope 0.10 | 0.02 / 0.03 / 0.04 m | 0.01 / 0.03 / 0.05 / 0.08 / 0.12 m |
  | model choice (all six minus angles), cross-shore | 0.01 / 0.02 / 0.03 m | 0.12 / 0.62 / 1.46 / 2.65 / 4.16 m |
  | the refit's shift from the live EO | 0.00 m | +0.10 / 0.22 / 0.37 / 0.57 / 0.80 m (seaward) |
  | 1 px of pick origin (excluded) | 0.022 deg of tilt: 0.07 / 0.11 / 0.15 m | 0.016 deg: 0.07 / 0.15 / 0.26 / 0.41 / 0.58 m |

  On z = 1 m the sigmas are 4-6% larger. The cross-shore pixel footprint at those ranges is 0.07-0.16 m (c1)
  and 0.09-0.67 m (c2).
* **How this differs from 4.10.** For c1, `georectify_uncertainty.py`'s table is made with all six
  parameters (the most free set that reproduces the calibration). Leave-one-out prefers the angles,
  whose cross-shore sigma at 60 / 75 / 90 m is 0.17 / 0.26 / 0.37 m, against 0.24 / 0.45 / 0.75 m
  with all six (`--free all`). That smaller sigma holds only if c1's position is exact. Where the live positions came from, and how accurate they are, is not documented:
  * c1's EO is the 2025-11-04 values (calibration/README.md). If it was solved on 4 Nov, its
    2025-11-13 targets are an out-of-sample check.
  * c2's solve held its position.

  For c2, the two sets agree within the sigma at 100 m, and differ by 2.0 times it at 150 m and
  2.7-3.5 times at 200-300 m. Holding the position predicts the left-out targets far better (0.410 against 1.060 m;
  all six miss the far #314 and #317 by 2.3-2.7 m). So the far field rests on a position nobody
  has documented. The angles refit on the same targets also moves c2's lines 0.8 m at 300 m from
  the live EO (a 0.076 deg roll, inside the 0.1 deg reproduction rule).
* **[REAL] The lens model.**
  * **Where the targets sit.** The picks reach normalised lens radius 0.43 (c1) and 0.28 (c2).
    The frame's corners are at 0.63 and 0.51. The horizon is at 0.42-0.56 (rows 1-140) and
    0.32-0.37 (rows 0-67), where the highest picks are at rows 690 and 420. The targets can test
    the lens model, not refit it near the top.
  * **c1, flagged.** d1 with all six gives a leave-one-out RMS of 0.400 m against the best without
    a lens term, 0.453 m (angles): +12%. The verdict is marginal: without any one of 7 targets it
    is no longer flagged (without #214, -4%). The fitted d1 is -0.328 against the IO's -0.216, and
    the camera moves 0.78 m. With d1 + d2 the RMS is 0.347 m (+24%), with d1 -0.73 and d2 +1.83
    and a 1.63 m move: no lens anyone measured. That verdict is marginal too: without #214 (-5%)
    or #216 (-14%) it is no longer flagged.
  * **c2, not flagged.** d1 gains nothing: 0.410 m with or without it. Without #212 (the robust
    loss's lowest weight) it would be flagged (+26%). With all six, d1 lowers the RMS from 1.060
    to 0.718 m, still worse than the angles alone. With d1 + d2 the best is 1.085 m (all six),
    far worse than the angles (-164%), yet without #317 alone it would be flagged (+31%). Both of
    c2's verdicts rest on one target.
  * **What the d1 refit does to the horizon.** With all six free, the targets-only d1 refit moves
    the predicted horizon down the frame: +31 px for c1 (as +0.42 deg of tilt) and +18 px for c2
    (+0.26 deg). That is the direction of the 7 Oct 2026 offset of section 4.6 (41 / 34 px, +0.90 /
    +0.57 deg of tilt), so it is evidence that part of that offset may be the lens model. It is
    not a decision. The roll the segment gives (-1.29 / +0.58 deg) is not reliable: the horizon is
    on 9-10 columns on one side of the frame.
  * **The synthetic rates.** On c1's geometry with 3 px of noise, the verdict is flagged in 2 of 50
    trials with the lens unchanged, and in 10 of 10 with d1 off by -0.1 [SYNTH]. On c2's geometry,
    in a scratch run, it was flagged in 8 of 50 with the lens unchanged and 16 of 30 with d1 off
    [SYNTH, SCRATCH]. So c2's verdict is the weaker one.
* **[SYNTH] Checks** (`test_calibrate_eo.py`, all on the real target geometry and lens):
  * A known EO (0.3 m, 0.2 deg off) is recovered within 3 sd from picks with 3 px of noise. Over
    200 trials, the Jacobian's 68 / 95% intervals (Student's t) cover tilt 68.0 / 91.5% of the
    time (azimuth 65.5 / 94.5%, roll 67.5 / 94.0%).
  * A 40 px blunder on #117 gets a robust weight of 0.14, the robust solve lands nearer the truth
    (0.033 against 0.210 m cross-shore), and leave-one-out flags it.
  * 12 starts reach one minimum. A start 5 deg off with `--starts 1` reaches the same minimum and
    is reported as one start that does not reproduce the start EO.
  * `--free auto` takes all six when the position is 1 m off (0.484 against 1.457 m), and the
    angles when the position is exact.
  * A 3 cm position prior cuts c1's six-parameter tilt sd from 0.066 to 0.036 deg.
  * A rendered horizon (+0.3 / -0.2 deg) reads back as +0.294 / -0.200 deg. A frame 10 days late
    is refused, and used with `--horizon-any-epoch` with the moved-camera warning. A grey frame
    is not clear.
  * The horizon screen: a frame 1 day before the EO's day or 4 days after is refused, and one
    3 days after is used. A 4-day frame is used with `--horizon-max-days 5`. Another station's
    frame is refused, and so is a link with a c1 name to a c2 frame. An inverted frame and a bent
    horizon (36.8 px left by the tilt + roll fit, over `horizon_check.FIT_OK_PX`) are not clear. A
    half-size frame is refused.
  * Every guard refuses without opening the file. An audit hook records every open, and
    `cv2.imread` is recorded with it, since cv2 reads outside the hook's sight. The guard cases
    include frames of 23 Oct 2024 by name, by epoch and behind links with innocent names (all
    refused before anything is solved), a chain whose middle link alone has the day's name,
    `link/..` paths, a link to a `.tif` and a dozen spellings of the day.
  * The prior is used by every start and every leave-one-out fold. SIGMA_H holds x and y and
    SIGMA_Z holds z. A tie within 1 mm goes to the fewer parameters.
  * On the live inputs, the test pins the table's numbers: the leave-one-out RMS (within 0.01 m
    of the design review's figures), the cross-shore sigma, model choice, shift and pick origin
    at the data's ranges, the angles' sds, and the lens verdicts with the targets that carry them.
* **What it cannot settle.**
  * **Lens, pointing or a move.** It cannot tell a lens error from a pointing error from a camera
    moved since 2025-11-13. The 7 Oct 2026 horizon is 11 months later, and c1 panned on 26-28 Sep
    2026.
  * **The far field.** It cannot pin the tilt beyond the targets (c2's waterlines reach 307 m, its
    targets 150 m).
* **What would settle it.**
  * A GNSS survey of both mounts, including the antenna-to-lens offset (`--camera-position`). A
    3 cm prior halves the tilt sd here [SYNTH].
  * Targets at 200-400 m in c2's view.
  * An in-situ lens calibration through the housing window, with the focus unchanged.
  * Frames of the calibration days for the horizon (`--horizon`, [NUC]: no such frame is in this
    repository, so the horizon diagnostic has not been run on real frames). New data calibrate
    the pointing of the day they are taken, and each later day would need tying to it
    (section 4.6b).
* **Nothing adopts its output.** Adopting a re-solved calibration is a separate change. It is
  decided only on target leave-one-out and horizon evidence from the right days, never on
  residuals against the 2026-09-29 RTK or the 2025 lidar. It is recorded as a dated entry here
  (section 3.0's fix clause applies), and is followed by a rerun of
  `georectify_uncertainty.py`.
* **[NUC] Re-check.**
  ```
  python3 test_calibrate_eo.py                       # ends "all calibrate_eo tests passed" (~57 s here, ~90 s on the floor venv)
  python3 calibrate_eo.py --out-dir ~/eo_refit       # the table above, in ~/eo_refit/c?_eo_report.txt
  python3 calibrate_eo.py --out-dir ~/eo_refit_hz --cameras c1 --horizon archive/images_timex/*.Nov.1[3-6]_*.GMT.2025.CACO05.c1.timex.jpg
  ```
  On 5 Nov 2026 no frame of 13-16 Nov 2025 was found on the NUC under that name; a pattern that
  matches nothing is listed as refused in the report and the run goes on without the horizon.

### 4.7 Detector edge position

* The detector places its line where a water pixel has foam around it. In the fixture this is
  ~28 rows seaward of the foam/wet-sand edge, and the fixture was drawn to match; on the
  rendered beach the detector then reads -0.04 to -0.07 m on the low beach and +0.01 to +0.05 m
  on the upper beach [SYNTH]. **Its real-world bias is unknown**: it is part of what C absorbs
  and part of the c1/c2 difference the real January build will show.

### 4.8 Survey datums and coordinates

* RTK 29 Sep 2026: NAD83(2011) / UTM 19N + NAVD88 (GEOID18), stated in the file's `CS name`;
  the file's own ellipsoid-minus-elevation is -27.80 m (e.g. RM2: -14.725 - 13.076) [REAL].
* Lidar 2025: no vertical datum in the files; NAVD88 assumed (GEOID12B and GEOID18 differ by a
  few cm here).
* Camera GCP frame: no CRS in the GCP files; assumed NAD83(2011) / UTM 19N (EPSG:6348). Were
  they WGS 84 / ITRF, the grids would sit ~1-1.5 m off the surveys, up to ~0.1-0.15 m of
  elevation across a 1:10 foreshore. GeoTIFFs are tagged EPSG:6348 by default since Oct 2026
  (the 2025 lidar files and the 2026 RTK are in that frame); before, EPSG:32619 (WGS 84 / UTM 19N),
  a nominal tag a GIS places ~1-1.5 m off; a product keeps its tag until its DEM step reruns.

### 4.9 Thresholds that move the numbers (not offsets, but each changes a result)

| setting | value | where | why |
|---|---|---|---|
| Max offshore Hs for the DEM | 1.5 m | cron `DEM_MAX_HS` | the setup errs most in big waves |
| Day-offset test | 0.15 m, iterative (a day left out only when judged; take-back; section 2.3a); not run on fewer than 3 camera-days | cron `DEM_MAX_DAY_OFFSET` | catches a camera-day displaced as a whole |
| Day-trend WARNING | >= 5 testable days, range > the limit, \|rho\| > 0.8 and, up to 8 days, a chance <= 2 % (1.00 over 5 days, 0.89 over 6); the lone-end-day rule | `dem_from_contours.py` `DAY_TREND_*` | section 2.3a |
| DEM cell / frames / spread | 2 m / >= 3 / <= 0.5 m | cron | repeatability |
| Change: LoD floor / crossings | 0.05 m / >= 5 in both | `dem_change.py` | errors a single week cannot see |
| Change: degenerate reference | < 200 cells or < 0.5 m relief | `dem_change.py` | the 8 Oct false "uniform" map |
| Change: uniform warning | >= 50 cells | `dem_change.py` | no verdict on a handful of cells |
| Filter: threshold / window / bins | max(0.75 m, 4 x robust scatter) / +/-3 d, exp(-dt/1 d) / 32 px | `waterline_consistency.py` | section 2.1 |
| Survey floor margin | 0.10 m above each transect's lowest shot | `survey_compare.py` SURVEY_FLOOR_MARGIN | section 4.1 |
| Intervals of DEM - survey | stretches >= 50 m (`--block-m`), as long as the residual correlation stays above 0.1; >= 5 stretches; 1000 resamples, seed 1 | `survey_compare.py` ALONGSHORE_BLOCK_M, RHO_GONE, MIN_CI_BLOCKS | section 2.4a (text and json only) |
| Waterline strata | flood / ebb beyond +/-0.1 m/h, flood - ebb within camera-days; Hs thirds; intervals by camera-day, >= 5 | `survey_compare.py` STAGE_RATE | section 2.4a (text and json only) |
| Change: day-block LoD | report only, off (`--day-block-lod`; cron `DEM_DAY_BLOCK_LOD`) | `dem_change.py` | section 2.4a |
| Detector: whole-frame signal | >= 60% of columns | `waterline_detector_v5.py` `MIN_SIGNAL_COLUMN_FRACTION` | no line through noise |
| Detector: partial lines | the clear run from the near edge (starting within 49 columns of it): >= 10% of the columns, every part from either end > 80% clear, no gap over 49, its flat end cut (61 columns more level than 0.05 px/column, on a peak in under 85% and of mean peak sharpness under 0.03), 12-column cut at the haze, >= 30% inside `--column-limits` (set on one hazy week of c2 frames) | `PARTIAL_*`, `--partial-min-fraction` | section 2.9 |
| Extractor: coverage | >= 50% (whole lines), >= 25% (lines marked `Partial_Line`; never above the whole-line floor) | `--min-coverage`, `--partial-min-coverage` | section 2.9 |
| Storm watch: wave trigger | offshore Hs >= 3.5 m from 0-160 deg for >= 3 h within 96 h, on either Open-Meteo point (else the GFS-Wave 44008 bulletin, else the NWS grid) | `storm_watch_settings.conf` `STORM_HS_M`, `STORM_DIR_SECTOR`, `STORM_MIN_HOURS`, `STORM_LEAD_HOURS` | ~Marconi p99 (2.83 m) / 0.83; 44008 read 3.8-3.9 m in the erosive Sep 2026 storm; >= 3 h caught 3 of 5 ADCP storms, >= 6 h 1 (section 2.10) |
| Storm watch: alerts | strong on its own: SU.W, CF.W, SS.W, SR.W, HF.W, HU.W, TR.W; support (with Hs >= 3.0 m): SU.Y, CF.Y, CF.A, GL.W, SR.A, HF.A, SE.W, HW.W, TR.A, HU.A, SS.A; zones ANZ254, MAZ022 | `STORM_ALERT_STRONG`, `STORM_ALERT_SUPPORT`, `STORM_ALERT_ZONES` (`STORM_ALERT_WAVE_GATED` makes e.g. CF.W support-only while a wave forecast exists: MAZ022 also covers the bay shore) | the Sep 2026 storm carried a Coastal Flood Warning for Barnstable |
| Storm watch: swell, wind | Hs >= 3.0 m at Tp >= 12 s (mean period >= 10 s); wind only without a wave forecast: 0-135 deg, >= 17 m/s, or >= 12 m/s with gusts >= 20 m/s, for 6 h | `STORM_SWELL_*`, `STORM_WIND_*` | setup grows with sqrt(Hs L0); the Sep 2026 forecast's NE 20-30 mph, gusts 50-60 mph |
| Storm watch: calm and end | Marconi Hs <= the cron's `DEM_MAX_HS` (1.5 m) for 24 h with >= 20 values; a missing hour never calm | `STORM_CALM_HS`, `STORM_END_CALM_HOURS`, `STORM_END_MIN_PRESENT` | ADCP: calm returned 5-47 h after the six biggest peaks |
| Storm watch: confirm / open | confirm: Marconi >= 2.5 m, or 44008 >= 3.0 m for 2 h in the sector; open a missed storm: a 3.0 m peak with 2 h >= 2.5 m, or 44008 >= 3.5 m for 2 h | `STORM_CONFIRM_*`, `STORM_OBS_OPEN_*` | ADCP winter p98; 3 of its 5 storms had only one hour >= 3.0 m |
| Storm watch: windows | pre 7 dates (to 14); post3 the first 3 usable dates; post7 7 dates (to 14); usable = a camera with >= 4 frames passing `--max-hs`; >= 3 usable dates a DEM; a wave event (>= 2.0 m peak or >= 24 rough hours) cuts a post window, merged (compound) when < 3 usable dates lie before it | `STORM_PRE_*`, `STORM_POST*`, `STORM_MIN_*`, `STORM_BREAK_*` | the day test needs 3 days; 2-day DEMs gave 48-106 comparable cells; `survey_products.py` EVENT_HS_M 2.0 m |
| Storm watch: change | `dem_change.py` defaults (>= 5 crossings, LoD floor 0.05 m, 200-cell / 0.5 m degenerate rule) | `dem_change.py` | as the week-to-week map |

### 4.10 Georectification uncertainty (`georectify_uncertainty.py`; opt-in `--sigma-obs`)

* **What.** The 2025-11-13 solve repeated with each of its targets left out, and its parameter
  uncertainty drawn through `georectify.pixel_to_ground` to every pixel (Monte Carlo, 2000
  draws, seed 0), written to `calibration/<cam>_geom_sigma.csv` (calibration/README.md).
  `dem_from_contours.py --sigma-obs` turns it into `<stem>_sigma_obs.asc` =
  sqrt(SE^2 + sigma_wl^2 + sigma_setup^2 + (tan(beta) x sigma_x)^2), tan(beta) from the DEM's own
  3 x 3-cell plane. **Off by default**: without the switch every output is byte for byte what
  42e3e86 wrote [SYNTH: builds with and without the day and frame tests, interpolation, the
  fine DEM, the series copy and the page]. No pinned file is touched.
* **Leave-one-out** [REAL], the error at the target left out, horizontal:

  | camera | solve (the most parameters whose refit reproduces the calibration) | targets | in-sample mean / RMS / max | left out RMS / max |
  |---|---|---|---|---|
  | c1 | all 6 (the refit moves 0.045 m, 0.044 deg) | 14 at 29-92 m | 0.328 / 0.416 / 1.181 m | 0.589 m (1.41 x) / 1.80 m (#214, 92 m) |
  | c2 | 3 angles, position held (6 would move 0.33 m) | 13 at 36-150 m | 0.330 / 0.416 / 0.994 m | 0.410 m (0.99 x) / 0.63 m (#214, 90 m) |

  So the in-sample figure understates little AT the targets; what it cannot show is the
  extrapolation in range.
* **Parameter uncertainty** [REAL]: the Jacobian of the solve (CIRN's extrinsics error) and the
  jackknife of the leave-one-out solves; the table uses the larger, the Jacobian for both
  cameras. c1: x 0.17, y 0.15, z 0.18 m, azimuth 0.21, tilt 0.20, roll 0.25 deg (the position
  was solved from targets within 92 m, so position and angles trade off); c2: azimuth 0.034,
  tilt 0.029, roll 0.175 deg.
* **Horizontal sigma on z = 0 m** [REAL], median over the columns (Jacobian; jackknife in
  brackets), and the cross-shore pixel footprint:

  | range | 50 m | 100 m | 150 m | 200 m | 300 m | 400 m |
  |---|---|---|---|---|---|---|
  | c1 sigma_h | 0.20 (0.16) | 1.05 (0.64) | 2.9 (1.8) | 5.6 (3.7) | 13.7 (9.6) | 23.8 (19.2) |
  | c2 sigma_h | 0.11 (0.08) | 0.38 (0.28) | 0.83 (0.61) | 1.46 (1.07) | 3.3 (2.4) | 5.8 (4.2) |
  | c1 / c2 footprint | 0.05 / 0.03 | 0.19 / 0.09 | 0.42 / 0.19 | 0.73 / 0.31 | 1.63 / 0.67 | 2.89 / 1.15 |

  The far field is the tilt: (h^2 + r^2)/h x 0.20 deg is ~15 m at 300 m for c1 (h 20.5 m). In the station's
  own rows (the 2026-09-29 survey-date build, 27 Sep - 2 Oct) c1's waterlines lie 63-89 m out
  (p10-p90; sigma_h 0.34-0.71 m) and c2's 105-307 m (0.36-5.2 m). There `--sigma-obs` gives
  median 0.258 m, p90 0.315 m on 1193 cells; the georectification term median 0.047 m, p90
  0.18 m (tan(beta) median 0.10): the water level and setup defaults dominate [REAL].
* **Defaults** (`dem_from_contours.py` SIGMA_WL_M, SIGMA_SETUP_M; `--sigma-wl`, `--sigma-setup`):
  water level 0.12 m, the GNSS-R vs Chatham-transfer residual RMS of `gnssr_qc.py` (an upper bound:
  the harbour transfer is in it; the datum's +/-0.061 m, section 4.2, is not); setup 0.21 m, the
  RMSE of Stockdon et al. (2006)'s setup formula on its own 10 experiments as re-evaluated by
  Dalinghaus, Coco & Higuera (2023, NHESS 23, 2157-2169) [secondary: Stockdon's full text was not
  retrievable here]. Both are counted in full, not divided by sqrt(n) (errors the crossings share);
  their random part is also in the SE, so `_sigma_obs` is an upper estimate.
* **Limits.** Beyond 150 m the sigma is the solve's extrapolation, not a measurement; it holds for
  the 2025-11-13 calibration only (the 2025 survey-date builds use other calibrations); it does
  not include a camera turned since (section 4.6), the pick origin (VERIFIED L27) or the
  detector's own pixel error (that is in the SE). The sea horizon, which pins tilt and roll,
  is not used as an observation in the solve; adding it would shrink the far field most.
* **[NUC] Is it honest?** `georectify_uncertainty.py --evaluate <stem> --survey <survey>` gives the
  share of cells (or RTK shots) within 1 and 2 sigma_obs (about 68 / 95 % if right), raw and with
  the median offset removed, and the RMS by thirds of sigma_obs. It needs a survey of a window
  georectified with the 2025-11-13 calibration that reaches the waterlines: the 29 Sep 2026 RTK
  stops at +1.17 m and meets only 2 cells of that week's DEM [REAL]. A calm low-tide RTK or
  lidar survey (section 6) is the test. [SYNTH] residuals drawn from sigma_obs come back 68.3 /
  95.0 %; the code reads the real 2025 lidar BigTIFFs (smoke test).
* **Re-check.** `python3 georectify_uncertainty.py --no-write` (both cameras, ~20 s) prints the
  tables above; `python3 test_georectify_uncertainty.py` (~50 s; `--quick` ~30 s) checks it on a
  synthetic camera with known answers and the committed tables against a fresh run.

### 4.11 Camera-only wave height from the runup timestacks (opt-in, not in the cron: `timestack_wave_height.py`)

* **What.** For each c2 runup timestack (10 min, 2 Hz) and line (1 and 2): the swash edge of
  `runup_from_timestack.py`, put on the beach where each pixel's ray meets the station's 7-day DEM
  (`archive/dems`), less the still-water level (`marconi_water_level.py`, GPS first); from that
  series R2 (98th percentile of the uprush maxima), the setup (mean) and the swash split at
  0.05 Hz (S = 4 sigma), as Stockdon et al. (2006) defined them; inverted for the deep-water H0
  three ways, (a) R2 by Eq. 19 (`runup_inversion.h0_from_runup`), (b) S_IG = 0.06 sqrt(H0 L0)
  (Eq. 12, no slope in it) and (c) setup = 0.35 beta_f sqrt(H0 L0) (Eq. 10), beta_f the DEM's
  foreshore slope over <eta> +/- 2 sigma, L0 from the camera's Tp (`timestack_wave_period.py`,
  status ok) or else the buoy peak period; below xi0 = 0.3 Stockdon's dissipative forms instead
  (R2 0.043, setup 0.016, S_IG 0.046 x sqrt(H0 L0)); combined by inverse variance in log H0.
  `hs_m` = H0 x Ks(T0, 21 m), the currency of the ADCP, `hs_best` and the OWG; `hs_sig_m` the
  same from S_IG alone, the **camera-only candidate** (next bullet). Every step, its evidence and
  its limits are in the module docstring.
* **Opt-in.** It writes only `archive/hs_timestack_c2.csv` (one row per stack and line,
  appended every 50 line-stacks; `--reprocess` rewrites). The cron, `owg.sh`, every plot and
  every published value are untouched; `test_timestack_wave_height.py` checks that none of the
  cron, `owg.sh`, `owg_report.py`, `owg_live.py`, `marconi_waves.py` or `station_status.py` calls
  it. `runup_from_timestack.py` was only refactored, so that the new module uses its edge rather
  than a copy (`swash_edge`, the first half of `process()`; `peak_mask`, inside `runup_peaks`;
  `build_parser`, out of `main()`; `bridge_gaps`, out of `band_sig`; `LAND_REF_FRACTION`, the
  0.85 of `find_edge`): on four synthetic stacks its CSV and diagnostic PNG are byte for byte
  what the code of `main` writes [SYNTH]. `setup_model.py` and `survey_compare.py` are used as
  they are (`EvolvingSlope.for_epoch` picks the DEM, `bilinear` reads it): both are in
  `survey_products.py`'s step signatures, which an edit would rebuild.
* **Only S_IG is independent of the references.** The DEM's level carries the station's setup
  `C x sqrt(Hs x L0)`: Hs = `hs_best` on the live DEMs (`setup_model.py`; in storms
  `hs_buoy_marconi` carries that blend, `marconi_waves.py`), the ADCP's own `wh_4061` on the
  survey-date DEMs of Dec 2024 - Mar 2025 (`historical_forcing.py`: "ADCP hours use wh_4061 and
  wp_peak as measured"). R2 and setup read that LEVEL. A DEM of waterlines at the mean swash
  position is off by (model setup - true setup) there, so for a stack inside its own week the
  measured setup tends to `C x sqrt(Hs_ref x L0)` itself, H0 from setup to `Hs_ref x (0.106 /
  beta_f)^2`, and the setup inside R2 (<eta> is ~38% of R2 at beta_f 0.10) likewise. R2, setup
  and the combined `hs_m` are therefore NOT independent of `hs_best`, of `hs_buoy_marconi`, or of
  the ADCP on a DEM forced by it, and their bias (criterion 3) least of all. S_IG reads only the
  DEM's SLOPE (a setup error common to a frame cancels in it): `from S_IG` is the candidate.
  `--compare` lists the others as `[not indep.]`. With a buoy period S_IG shares the buoy's Tp,
  which `buoy_transfer.py` also uses for `hs_buoy_marconi`.
* **Still water is not setup-free.** Stockdon's R2 and setup are above the tide; the GNSS-R
  footprint is the surf zone, so its level holds part of the setup (`historical_forcing.py`, whose
  report measures the share), and the Chatham fallback, fitted to the GPS, the share's mean. R2
  and setup read low by share x setup, most in storms: at H0 2 m, T0 10 s, beta_f 0.10 (setup
  0.62 m) a 20% share reads H0 from setup 1.28 m and from R2 1.71 m, 40% 0.72 m and 1.44 m. S_IG is
  unaffected. `--compare` splits its scores by `water_level_source`.
* **Evidence: synthetic only [SYNTH].** No real timestack was available here.
  * `--self-test`: swash series built to Stockdon's setup, S_IG and R2 for four (H0, T0, beta)
    and a tide rising 0.12 m through the burst, read through a curved profile: H0 back to 0.00%
    (each estimate and the combination); with 3 cm noise and 4% of the rows lost, within 2.0%.
  * A synthetic scene: the image the real c2 calibration would record of a planar beach (a 2 m
    DEM of it covering -1.0 to +1.6 m), its swash Stockdon-shaped with backwash at most 2 m/s,
    through the whole chain (the runup edge detection included). `test_timestack_wave_height.py`
    prints this table:

    | H0 m, T0 s, beta | R2 read vs the swash's own | setup | S_IG | H0 from R2 | from S_IG | from setup | combined |
    |---|---|---|---|---|---|---|---|
    | 0.8, 8, 0.12 | -0.1% | +0.056 m | +16.6% | -0% | +32% | +38% | +19% |
    | 1.5, 10, 0.10 | -0.4% | +0.066 m | +16.4% | -1% | +24% | +44% | +15% |
    | 3.0, 12, 0.09 | above the DEM's extension: no R2 | +0.066 m | +3.5% | - | -8% | +59% | +11% |
    | 2.0, 9, 0.14 | -0.6% | +0.104 m | +17.0% | -1% | +25% | +50% | +18% |

    So on synthetic foam the uprush maxima are read well, the setup is high (the edge trails a
    fast tip: the detector's 3 x 3 blur spans neighbouring rows; part of the setup row is the
    synthetic swash's own asymmetry) and S_IG is high (the edge drops seaward at the deepest
    rundowns). The error model (`SCATTER`) is a priori, not fitted to this table. With the
    runup script's backwash limit left on the plane (not rescaled), setup read +0.09 to +0.20 m,
    S_inc 10-21% low and the 3 m case gave nothing; the rescale made only the 0.8 m case worse
    (S_IG +6.5% -> +16.6%, combined +9% -> +20%).
  * Edge contrast (blurred window): 0.226 clear; with 50% haze and a 2 / 4 / 6 / 10 px blur 0.096
    / 0.065 / 0.047 / 0.027 (`low contrast` below 0.05). On the same swash the 2 and 4 px blurs
    stay `ok` while moving `hs_m` 16-17% and `hs_sig_m` 34% below the clear stack's: 0.05 is too
    lenient there. Real stacks will differ.
  * S_IG's sampling error (Gaussian records, 10 min at 2 Hz): sd/mean 0.096 for a flat
    infragravity spectrum, 0.116 for 1/f, 0.174 peaked at 0.01 Hz; the per-stack estimate
    (`ig_dof_eff`) gives 0.094 / 0.109 / 0.162, the flat-spectrum count 0.093 for all.
* **Found on the way, not changed [SYNTH geometry, real c2 calibration].** `runup_from_timestack.py`
  measures positions as the path along the line on the horizontal plane at still water, the sum
  of its pixel-to-pixel steps. On a synthetic line of single-pixel steps over a 1:7-1:14 beach
  230 m away, that path is 2.0-3.0 m per beach metre over the swash: 1.1-1.8 of it the plane
  geometry (c2 is 19.8 m up, so a point above still water lands further along its ray), the rest
  the staircase's zigzag (a line drawn from 1 m ground samples, as `make_timestack_line.py` draws
  its surf lines, has none; how the runup lines were drawn is not known here). On such a line its
  `*_horiz_m` columns are 2-3 times the swash excursion on the beach, and its 3 m/s backwash limit
  is 1.0-1.5 m/s on the beach. The new module rescales that limit for its own use (3 m/s on the
  beach, measured on the actual line); the runup CSVs are as they were.
* **Known limits.** R2 and setup are not independent of the references and read low by the
  GNSS-R's setup share (above). H0 goes as 1/T0^2 (a period 25% too long reads H0 36% low, 25%
  too short 78% high). Ten minutes give S_IG 9% of sampling error for a flat spectrum (19% in
  H0), 12-17% for red or peaked ones (23-35%). An uprush that reaches the line's landward 15%
  (`find_edge`'s land reference) or runs above the DEM (a week's mean swash) and its 10 m
  extension gives no R2. The low-contrast threshold (0.05) and the error model (the 15% slope
  term among it) are provisional, and the combination treats its three estimates as
  independent, which they are not: `h0_sigma_rel` is a floor.
* **[NUC] Evaluation procedure.**
  ```
  python3 test_timestack_wave_height.py              # ends "all timestack wave height tests passed"
  python3 timestack_wave_height.py --self-test       # ends "PASS: ..."
  ls archive/ras_c2/*.c2.ras.tiff | wc -l; ls archive/dems/ | tail -3     # stacks and dated DEMs
  python3 timestack_wave_height.py                   # every archived stack (~0.4 s per stack and line here;
                                                     # hours for months: run overnight, or --since/--until)
  python3 timestack_wave_height.py --period-source camera --output archive/hs_timestack_c2_camT.csv
  python3 timestack_wave_height.py --period-source buoy --output archive/hs_timestack_c2_buoyT.csv
  python3 timestack_wave_height.py --no-gps --output archive/hs_timestack_c2_chatham.csv
  python3 timestack_wave_height.py --compare --since <D+1>
  python3 timestack_wave_height.py --compare --since <D+1> --output archive/hs_timestack_c2_camT.csv
  ```
  1. **The lens threshold, first, on stacks before D only.** Compare `edge_contrast` on 20-24 Oct
     2026 (the blurred window: `window_sharpness` 3.4-4.7) with clear days (sharpness 49-88), AND
     look at where the heights start to drift with it:
     `python3 -c "import pandas as p; d=p.read_csv('archive/hs_timestack_c2.csv'); d['day']=d.time_utc.str[:10]; print(d.groupby('day')[['edge_contrast','window_sharpness','hs_sig_m','hs_m']].median().tail(30))"`;
     then, against `hs_buoy_marconi` (`--compare --until <D>` gives the scores; for the drift, bin
     `edge_contrast` of the pre-D stacks in steps of 0.02 and compare each bin's median `hs_sig_m` /
     `hs_buoy_marconi` with the clearest bin's). Set `--min-contrast` where that ratio starts to
     move (on the synthetic scene it had moved 34% at 0.096), and at least between the clear days'
     5th percentile and the blurred days' 95th; rerun with `--reprocess`. If nothing separates,
     use `--min-contrast 0` (the window sharpness alone) and write down which.
  2. **Eyes on the edge.** For a few stacks of each kind (calm, storm, high and low water):
     `python3 runup_from_timestack.py <stack> --camera c2 --line 1 --output /tmp/r.csv --plot-dir /tmp/p`
     shows the edge on the stack; in `archive/hs_timestack_c2.csv` read `z_extrapolated_fraction`,
     `off_profile_fraction`, `beta_f` and `note` for the same stack (how often 'R2 above the line'
     or 'regime unsure' appears is worth writing down).
  3. **Pre-register, then hold out.** Before looking at any comparison, write down (commit) a split
     day D: the method, `--scatter` (default) and `--min-contrast` (step 1, chosen on stacks before
     D) are frozen; only stacks after D are scored (`--compare --since <D+1>`). A storm is a
     reference Hs of 2 m or more; storm stacks 24 h or more apart are separate storms.
  4. **References.** The ADCP (`sig1000_waves_ALL.csv`, Dec 2024 - Mar 2025) only if c2 stacks of
     that winter can be fetched back from S3 (`cleanup.sh` moved the ras.tiff files there): run
     them into their own `--output`, with that period's pixel list (`--pix`, its stack width),
     calibration (`--eo`, `calibration/calibration_history.csv`: the cameras were re-set on 24 Jan
     2025), a DEM of the window (`--dem`) and a water level (`--level-csv
     adcp_water_level_navd88.csv`, the ADCP's level from `adcp_to_navd88.py`). On the survey-date
     DEM, whose setup comes from the ADCP's own `wh_4061`, only `from S_IG` is independent of the
     ADCP; R2 and setup may be scored against it only on a DEM whose setup comes from a third
     source (WIS or the raw buoy, its level bias stated) or none (the level then low by the true
     setup: their bias is then not interpretable). Otherwise the converted buoy (`hs_buoy_marconi`:
     no camera in it, but carried into the live DEMs' level through `hs_best`) is the reference
     for `from S_IG` and the OWG alike, with the camera's period (`_camT`; with the buoy's period
     S_IG shares the Tp the conversion uses). `hs_best` is a consistency check only. The
     `_chatham` run's R2 and setup, beside the GPS ones (`--compare` splits by level source), show
     the GNSS-R's setup share.
* **Decision rule: when it may be shown or blended.** The candidate is `from S_IG` (`hs_sig_m`).
  On held-out clear stacks (status `ok`) after D, against the ADCP or else `hs_buoy_marconi`, with
  the OWG scored on the same stacks (`--compare --since <D+1>` prints all of it: each estimate
  alone; each with the OWG on the stacks all three have, overall and by band, with the error
  correlation and the 50:50 blend; and the counts of 1), ALL of:
  1. at least 200 stacks from 14 or more days, including 30 or more storm stacks from at least two
     separate storms;
  2. it BEATS the OWG (RMSE no larger, overall and in storms) or COMPLEMENTS it (error correlation
     with the OWG under 0.5 and the 50:50 blend's RMSE at most 0.9 x the OWG's, overall and in
     storms);
  3. bias within +/-0.15 m overall and +/-0.30 m in storms, `from S_IG` on its own;
  4. the labels earn their keep: `low contrast` stacks score worse than clear ones, and no Hs band
     of the clear stacks has an RMSE over twice the overall.

  Then it may be SHOWN as its own, labelled series, and only once the owner approves that plot
  change (no plot changes before). It may be BLENDED into `hs_best` only after 1-4 hold again on a
  second, later held-out period, with its sigma by Hs band from the held-out RMSE (as
  `marconi_waves.py --camera-sigma` does for the OWG) and the blend scored again. `from R2`,
  `from setup` and the combined `hs_m` (`[not indep.]`) cannot pass against a reference their
  DEM's setup was computed from; they may be considered only after passing 1-4 on DEMs whose
  level carries no setup from the reference (step 4), on a NEW held-out period, with `--scatter`
  then set from their held-out errors. Otherwise it stays opt-in.

### 4.12 Measured wave setup from the runup timestacks (opt-in, off in the cron: `measured_setup.py`, `--setup-source`)

* **What.** The DEM gives each waterline still water + the MODELLED setup `C x sqrt(Hs x L0)`
  (C = 0.037, section 4.1), which needs the buoy period: a frame without Tp gets no setup at all
  (finding H2 of the review register). `measured_setup.py` MEASURES the setup of each 10-minute
  collection instead, from the c2 runup timestack of the same collection: per line (1 and 2)
  `timestack_wave_height.estimate_stack` unchanged (section 4.11: the swash edge put on a beach
  profile ray by ray, less still water; `setup_m` is the mean of that series, Stockdon's <eta>),
  then the median over the lines that pass the QC, with its own uncertainty. It writes
  `archive/setup_measured_c2.csv`, one row per collection (appended; `--reprocess` rewrites; a
  file of other columns is refused). Three of that script's settings differ, none of them in the
  setup's arithmetic: the profile is the strictly-earlier, model-built DEM (below), never a plane;
  the edge-contrast label is off (on the real stacks of Oct 2026 `edge_contrast` had a median of
  0.00-0.02 on every day, clear days included, so its provisional 0.05 labelled everything 'low
  contrast'; the window's sharpness is the blur check instead, and the contrast is kept per line
  as a diagnostic, `line_edge_contrast`); the period is a placeholder (a mean has no period in it;
  the period gates only the H0 inversion, which is not used), so a collection has a measured setup
  in a buoy outage too. The same real-stack finding means nothing checks that a passed clear-day
  edge is a real swash edge: that is criterion 4's audit below.
* **The QC, per line, all of:** status `ok`; `window_sharpness >= 10` (`station_status.LENS_BLURRED`,
  owg_live.py's sharpness of the bright frame of the same collection; a collection without one
  fails; for a period without the OWG record `evaluate_measured_setup.py --sharpness-images`
  scores the period's own c2 images instead, `--allow-no-sharpness` being the last resort);
  `valid_fraction >= 0.8` with `n_peaks >= 20`; `off_profile_fraction <= 0.02`;
  `z_extrapolated_fraction <= 0.10` (PROVISIONAL: 10% of the edge on the profile's 10 m extension
  moves the mean by ~7 mm on a 1:10 foreshore whose slope changes by 0.03 there); a finite
  `setup_m`; the still water from the source the frames get (`gps` by default: a setup measured
  above one level and added to another carries their difference 1:1). A collection passes with 1
  line or more (`--min-lines`). A young stack (under 3 days) waits for the GPS level wherever the
  GPS is an allowed source, also in a run whose GNSS-R spline could not be read.
* **Its uncertainty.** `setup_sigma_m` = sqrt(sampling^2 + lines^2) is the collection's OWN RANDOM
  error, between collections standing on the same profile. Sampling: the standard error of a
  10-minute mean from the series' own low-frequency level (the mean periodogram over 0 < f <=
  0.005 Hz taken as the level at zero frequency, sqrt(G0 / 2T)); the lines' sampling errors taken
  as fully correlated (infragravity swash is coherent between the lines). Lines: the sd of the
  lines' setups / sqrt(n) (two lines: half their difference); with one line unknown, and then
  `setup_sigma_m` is the sampling term alone (noted). It is NOT the error of the setup a waterline
  is given, and it is the smaller part: the timex of the same collection sees the same 10 minutes
  of swash, so for that frame the sampling term is no error at all. The larger terms are
  `sigma_profile_m`, the profile's: the DEM's own standard-error grid along the swash
  (`_sigma_obs.asc` beside the DEM where there is one, else `_sigma.asc`, repeatability only)
  times `profile_gain` = 1 / (1 - beta / tan(delta)) at the mean swash position, from the ray's
  geometry [SYNTH: 1.538 on the 1:10 scene, against 1.540 measured by raising the DEM 0.10 m]; at
  the station DEM's median `sigma_obs` of 0.258 m per cell [REAL, section 4.10] that is ~0.4 m, a
  bias shared by every collection on that DEM, and still short of the DEM's level error, which no
  grid holds; and the detector's own bias (+0.04 to +0.10 m on the synthetic scenes), which is in
  no column.
* **THE CIRCULARITY RULE: the DEM is strictly earlier AND built with the model's setup.** The swash
  elevation is read off a DEM, and a DEM of waterlines carries the setup its lines were given. Two
  loops follow; the rule breaks both.
  1. *Strictly earlier.* On the DEM of its own week the measured setup tends to the model's
     `C x sqrt(Hs x L0)` itself (section 4.11): it echoes the model. So the profile comes ONLY from
     a DEM built from days strictly before the stack's UTC day: of the dated series
     (`dem_<window end>_<days>d_dem.asc`), the one whose window ends latest before that day, at
     most 3 days before (`--max-dem-age-days`); none, no measurement. A DEM whose window holds the
     frame's day, the DEM being built from the frame's own window included, is never used. A DEM
     file whose window is not known (not a series name) is refused.
  2. *Model-built.* A DEM built from lines that were given MEASURED setups passes its error on with
     UNIT GAIN. A DEM off the beach by e reads the setup off by e / (1 - beta / tan(delta)) (the
     rays meet the wrong surface), and the waterline of the same collection, given that setup and
     re-projected on its own ray, lands off by e again: the ray factor and its inverse, whatever
     their value (section 4.1 measures the factor at ~0.71 per frame on the 2026 RTK [REAL]). On
     top come the constant offsets the measurement carries and C absorbs (the detector's bias, the
     gap between the timex line and the mean swash edge). Through the cron's 7-day windows nothing
     pulls such a DEM back to the beach: each generation adds those offsets again, random errors
     add up as a random walk, and beach change at the lines is erased (numbers in the table
     below). So a DEM is used only when its `dem_<end>_<days>d_info.json` (which
     `dem_from_contours.py` writes beside every series DEM) says it was built with the model's
     setup: no `setup_source` count other than `model` and `none` (the extractor labels every frame
     under `--setup-source`; the default rows carry no such column), and `setup_share > 0` (a DEM of
     lines at still water would put every setup low by the whole setup x ~1.5). A DEM without an
     info file, or one that cannot be read, is refused too. With `SETUP_SOURCE` on, the cron keeps
     a model-only series beside its own (`archive/dems_model`, below), and `measured_setup.py
     --dem` defaults to that folder when it exists, else to `archive/dems` (the cron's own series,
     model-built while `SETUP_SOURCE` is off). Every measured setup is then ONE generation from the
     model: the offsets stay a constant and the change is kept.

  Each row records the DEM, its window, its age, its sha256 (12 hex) and its `setup_share`, and a
  run lists every DEM it refused, so the rule can be checked afterwards.
* **What the live measured setup corrects, and what it cannot.** Standing on a model-built DEM of
  earlier days, it corrects the model's DAY-TO-DAY departures, those the offshore Hs and Tp do not
  see: the buoy outages (no Tp, no model setup), the wave direction (sheltered south-west seas),
  groupiness and infragravity energy. It INHERITS the level of that DEM at the c2 lines: the DEM's
  error there (the model's setup error averaged over its window, its own noise, and beach change
  since its window) reads as setup error x ~1.5 [SYNTH, real c2 calibration: a DEM 0.10 m above a
  1:10 beach read the setup +0.154 m, 0.10 m below -0.154 m; +0.13 / +0.19 m on 1:14 / 1:8
  beaches]. Given back to the waterline of the same collection, which lies near the mean swash
  position, that setup puts the line onto the DEM it stood on: **at the timestack lines a DEM
  built with measured setups follows the model-built DEM of the day before, offset by a
  constant**, and keeps its change, lagged by the DEM's age (1-3 days); elsewhere in the view (c1,
  the rest of c2) the lines get the c2 lines' setup, its error included. It cannot correct C's
  long-term level: only the survey-date check below tests that.
* **Opt-in.** `extract_elevation_contours.py --setup-source model` (the default) writes the
  station's files exactly as before: `test_measured_setup.py` runs the extractor this branch
  started from (commit `33221c8`) and the new one on the same inputs, with no waves, with waves,
  with `--setup-coef 0.037`, with the slope-aware model, with `--setup-source model` and with
  `--setup-measured` alone: the same file and the same log, byte for byte, and the default's
  output has a pinned sha256; the default does not even import `measured_setup.py`. `measured`:
  a frame whose file-name epoch lies within 300 s of a QC-passed collection's start gets that
  collection's setup (the frames of both cameras), the others none (blank, the water level, as a
  frame without Tp). `auto`: the measured one where there is one, the model's elsewhere (and none
  where there is neither a measured setup nor a Tp). Either adds a last column `setup_source`
  (`measured` / `model` / `none`); every reader reads by name (checked: `georectify.py`,
  `waterline_consistency.py`, `evaluate_setup_model.read_lines`, `dem_from_contours.py`, which then
  counts the frames of each source in its log and `_info.json`, and nothing new where the column
  is absent). `survey_products.apply_setup` recomputes C's setup on live rows, as before, and now
  drops `setup_source` with it (it would misname C's setup); the survey-date products keep C
  whatever the cron says. The cron: `SETUP_SOURCE=""` or `"model"` (default: every option and file
  as before); `"auto"` or `"measured"` add `--setup-source ... --setup-measured
  $BASE/archive/setup_measured_c2.csv` only when that file is there, not empty and starts with
  `measured_setup.py`'s header (otherwise the model's setup and a WARNING, so the contour stage
  never fails for it); any other value a WARNING and the model's setup. While it is on, step 6c
  (`build_model_series`) runs the extraction, the consistency filter, the georectification and the
  window DEM a second time with the model's own options (the slope-aware model's slope from the
  model-only series) into `archive/dems_model`, its work files in `archive/setup_model_chain`; no
  page, map or change map; a failure there is a WARNING and the station's own chain is untouched.
  That roughly doubles the contour stage's time. The cron runs neither `measured_setup.py` nor
  `timestack_wave_height.py`: the file is kept current by hand or by its own crontab line (below),
  and with `auto` a stale file falls back to the model frame by frame. Editing the extractor and
  `dem_from_contours.py` changes their sha256, so the next survey-date build reruns its detection
  and everything after it once, with the same numbers (section 1).
* **Evidence: synthetic only here [SYNTH]** (`test_measured_setup.py`; the synthetic c2 scene of
  section 4.11: the real c2 calibration, a planar 1:10 beach, Stockdon-shaped swash, H0 1.5 m, T
  10 s):

  | check | result |
  |---|---|
  | The setup on the DEM of the day before | 0.642 m against the swash's own 0.576 m (+0.066 m: the detector, section 4.11); sampling 0.028 m |
  | The DEM 0.10 m too high / too low | +0.154 / -0.154 m (inherited level; beach change read as setup) |
  | `profile_gain` from the ray's geometry | 1.538, against the 1.540 the DEM offsets give; `sigma_profile_m` = gain x the DEM's sigma grid |
  | One generation: a line at the mean swash position given the setup read on a DEM off by e | error +0.049 + 0.997 e (unit gain); with the true setup +0.006 m |
  | The loop rule 2b forbids (each day on the last DEM built from measured setups), 7-day windows | the DEM at the c2 line +0.075 / +0.158 / +0.349 / +0.704 m off after 7 / 14 / 30 / 60 days; a 0.30 m erosion on day 20 shows as +0.237 m of change between days 15 and 35 |
  | Deployed: the measured setups on `archive/dems_model` (the default `--dem`) | +0.049 m on day 15 and on day 60 (constant), the erosion -0.300 m; measured on 60 of 60 days |
  | No model-only series, `archive/dems` alone (the `_info.json` rule only) | no drift (worst 0.021 m off the storm), erosion -0.300 m, but measured on only 18 of 60 days: hence the cron's series |
  | Only the DEM of the stack's own day, or only one built with measured setups | not used: no measurement (old stack), waits (young) |
  | Sampling error against Gaussian records (rms predicted / true sd of the mean) | 1.10 flat to zero frequency, 2.55 empty below 0.005 Hz, 0.96 level below 1/T |
  | The same plane as a survey's surface (`evaluate_measured_setup.py`) | the same setup as on the station DEM, within 5 mm |
  | Lines planted at truth C = 0.045 (the c1 fixture of section 4.1), every other frame with its true setup as the measured one | measured: bias +0.002 m, RMSE 0.015 m; model C = 0.037: bias -0.082 m, RMSE 0.086 m; paired RMSE difference -0.071 m [90%: -0.072, -0.070] over 3 days; `auto` over every frame 0.066 m |
  | The same, as a historical date whose forcing record makes the reference correction exactly the gap (k 0.008, x_typ 10 m, Tp offset -0.10 m) | the corrected model: bias +0.002 m, RMSE 0.015 m; paired difference 0.000 |
  | The interval of C_fit with 3 / 5 days (day effect 0.05 m, 5-25 collections a day) | the day jackknife covers C 0.86 / 0.90 of the time (nominal 0.90); the day-block bootstrap it replaced 0.61-0.64 at 3 days |
  | The extractor, default | byte for byte as `33221c8`'s in 7 option sets; `measured` / `auto`: the 300 s window, both cameras, the outage frame filled, a frame with neither none |

* **[REAL] what exists.** On the clear days 17-18 Oct 2026 `timestack_wave_height.py` read setups
  of 0.16-0.55 m against Stockdon's ~0.31 m for H0 ~1 m, T 7 s, beta_f 0.10, on the nearest DEM
  (the circular one); its edge contrast was useless on every day (above). Those are the station's
  numbers of 27 Oct 2026, not reproduced here.
* **[NUC] Evaluation procedure.**
  ```
  python3 test_measured_setup.py                      # ends "all measured setup tests passed"
  python3 -c "import glob, os, collections, datetime as d; c = collections.Counter(str(d.datetime.utcfromtimestamp(int(os.path.basename(p).split('.')[0])).date()) for p in glob.glob('archive/ras_c2/*.ras.tiff')); [print(k, n) for k, n in sorted(c.items())]"   # stacks per UTC day
  ```
  1. **The survey-date check first (the clean test, and an UPPER BOUND).** `evaluate_measured_setup.py`
     puts the swash edge on the SURVEY's surface (independent of the station's DEM and of C),
     measures the setup per collection with the QC above, and compares it with the model of the
     same collections' frames: the C that would match (least squares through the origin, its 90%
     day-jackknife interval with the number of days), measured - model by Hs band, tide phase and
     day offset from the survey; then it scores the product's lines against the survey with the
     model's setup, with the model's setup corrected to C's still-water reference (on a historical
     date: the GNSS-R share s, the datum's 0.02 m and the Tp currency, from the product's
     `forcing.json`, rule 6 of that script) and with the measured one, on the same frames, with the
     paired differences and their 90% day-jackknife intervals, and `auto` over every frame. It
     measures on the true surface, with no DEM error: the live setup also inherits its DEM's level
     (x ~1.5), so a win here is necessary, not sufficient. Survey dates with stacks: 2026-09-29 (the
     RTK checkshots, window 26 Sep - 2 Oct, if `archive/ras_c2` holds that week; the transects
     cover only ~+1.2 m and up, so only high-water stacks within 5 m of a transect pass; and C was
     fitted to these shots, so the model is CIRCULAR there and the report says so); 2025-01-23 and
     2025-03-06 (the lidars: INDEPENDENT) only once their c2 stacks are fetched back from S3, with
     that period's pixel list (`--pix`) and the window's sharpness scored from that period's own c2
     images (`--sharpness-images`; look at the report's distribution per image product: the limit
     10 was set on bright frames). Their forcing must hold the measured share (the report's
     `reference (rule 6)` line; if it says "not measured", rebuild the date with the 2026 record on
     the computer: `python3 survey_products.py --date 2025-01-23` reruns its forcing step when those
     files change). The BLIND 2024-10-23 row is never opened.
     ```
     python3 survey_products.py --date 2026-09-29        # the product the check reads (if not built yet)
     python3 evaluate_measured_setup.py --dates 2026-09-29 --json /mnt/I2Rgus_Data/survey_products/msetup_2026-09-29.json
     python3 evaluate_measured_setup.py --dates 2025-01-23 --ras-dir <the fetched Jan 2025 c2 stacks> \
         --pix <the c2 .pix of that width> --sharpness-images <that period's c2 images> \
         --json /mnt/I2Rgus_Data/survey_products/msetup_2025-01-23.json
     ```
     Read: how many collections pass and why the others fail (the `failed:` lines; the share
     extrapolated decides whether 0.10 is right); C_fit and its interval against 0.037 (at C's
     reference on a historical date); measured - model by Hs band (storms: Hs >= 2 m) and by flood /
     ebb; THE LINES ON THE SURVEY, model, model+ref and measured on the same frames, per camera, and
     the paired line.
  2. **The real-data checks of the measurement (criterion 4).** Measure the archive (the first run
     reads every archived stack: hours; then minutes a day, e.g. a crontab line before the cron's
     contour stage, `python3 measured_setup.py >> archive/measured_setup.log 2>&1`), then audit it:
     ```
     python3 measured_setup.py
     python3 measured_setup.py --audit 30      # -> archive/measured_setup_audit/*.png and index.csv
     ```
     Read the table of |line 1 - line 2| by window sharpness (clear >= 25, low 10-25) with the edge
     contrast beside it, the QC's failures, the refused DEMs (every one must be a DEM built with
     measured setups, or without an info file), and look at all 30 PNGs: the foam anomaly, and the
     edge in red, which must follow the uprush tips.
  3. **Then a live trial window, which is the deployed setup.** The measured setups always stand on
     model-built DEMs: `archive/dems` while `SETUP_SOURCE` is off (the trial), `archive/dems_model`
     once it is on (the same chain run with the model's setup), so the trial measures the setup
     that would be switched on, one generation from the model in both. Build the DEMs of one
     window three ways from the same rows and score each against the NEXT survey (one that fitted
     nothing, best a calm low-tide RTK across the intertidal after a storm, or a lidar):
     ```
     python3 measured_setup.py
     for s in model measured auto; do
       python3 extract_elevation_contours.py /home/argus_user/GNSS/v4.1/products/refl_code/Files/usgs/usgs_spline_out.txt \
           --processed-dir archive/processed_timex \
           --waves archive/waves_marconi.csv --setup-coef 0.037 --gnssr-qc-reference archive/gauge_8447435.csv \
           --timing-mode legacy --setup-source $s --setup-measured archive/setup_measured_c2.csv \
           --output /tmp/trial/contours_$s.csv
       python3 waterline_consistency.py /tmp/trial/contours_$s.csv --output /tmp/trial/qc_$s.csv \
           --report /tmp/trial/report_$s.csv --plot /tmp/trial/qc_$s --image-dir archive/images_timex --plot-days 7
       python3 georectify.py /tmp/trial/qc_$s.csv /tmp/trial/ground_$s.csv \
           --io-c1 calibration/CACO05_c1_20240801_IO.yaml --eo-c1 calibration/CACO05_c1_20251113_EO-CV.yaml \
           --io-c2 calibration/CACO05_c2_20240801_IO.yaml --eo-c2 calibration/CACO05_c2_20251113_EO-CV.yaml
       python3 dem_from_contours.py /tmp/trial/ground_$s.csv /tmp/trial/dem_$s --max-hs 1.5 --max-day-offset 0.15 \
           --start-date <first> --end-date <last> --cell 2.0 --min-points 3 --max-spread 0.5
       python3 survey_compare.py --dem /tmp/trial/dem_${s}_dem.asc --survey <the next survey> --survey-type <dsm|points> \
           --name trial_$s --output-dir /tmp/trial/compare_$s --label INDEPENDENT --why "live trial, setup $s" \
           --survey-date <its date> --photo-dates <first> <last> --contours /tmp/trial/ground_$s.csv
     done
     ```
     (the `_info.json` of each DEM counts its frames per `setup_source`; `--setup-source model`'s
     contour file is the station's own, byte for byte.) Then THE DRIFT CHECK, over at least 4 weeks
     with a storm in them: the 7-day window DEMs of `auto` and of `model` ending on every third day
     from the same two ground files, and their difference, window by window (`dem_change.py`
     prints its median, auto - model, over the shared cells):
     ```
     for D in <every third day of the trial>; do
       for s in model auto; do
         python3 dem_from_contours.py /tmp/trial/ground_$s.csv /tmp/trial/w_${s}_$D --max-hs 1.5 --max-day-offset 0.15 \
             --last-days 7 --end-date $D --cell 2.0 --min-points 3 --max-spread 0.5 --no-plot
       done
       python3 dem_change.py --a /tmp/trial/w_model_$D --b /tmp/trial/w_auto_$D --no-plot | grep "^change"
     done
     ```
     and the change across the storm two ways, `dem_change.py` on the model window DEMs and on
     the `auto` ones of the week before and the week after.
* **Decision rule: when `auto` (or `measured`) may become the default.** The station stays on the
  model unless ALL of:
  1. on the survey-date check (an upper bound, above), on the INDEPENDENT dates (not the 2026-09-29
     RTK, which C was fitted to), over the frames all setups score, against the model CORRECTED to
     C's reference (a date whose forcing does not hold the measured share cannot count), the
     measured setup's lines are not worse beyond the uncertainty: the paired RMSE difference
     (measured - corrected model) at most 0 and the upper end of its 90% day-jackknife interval at
     most +0.01 m; the paired |bias| difference at most +0.02 m and its upper end at most +0.03 m
     (both margins PROVISIONAL); on each date or, with 3 or more dates, on average and on a
     majority. A date with fewer than 3 days of measured collections has no interval and cannot
     meet it. And C_fit's interval (at C's reference) says what the difference is: a measured setup
     that only rescales C argues for refitting C (section 4.1), not for switching;
  2. ESPECIALLY where the model is weak: in storms (frames with Hs >= 2 m) the measured RMSE is no
     larger than the corrected model's, and where the buoy period is missing (the H2 frames,
     counted by the check; in the live trial the DEM with `auto` holds them where the model's
     leaves them at still water) the measured setup is available for most of them (half or more of
     those collections pass the QC). If neither condition arises on the dates checked, the rule is
     not met: the switch is for those conditions;
  3. in the live trial, the `auto` (or `measured`) DEM against the next survey is at least as good
     as the model's (RMSE and bias, the same cells); AND THE DRIFT CHECK holds: the median auto -
     model of the window DEMs moves by no more than 0.02 m from the first to the last window
     (PROVISIONAL; on model-built DEMs it is a constant, on a chain it grows: the table above),
     and across the storm the `auto` DEMs' change agrees with the model DEMs' within 0.05 m; and
     `measured_setup.py`'s rows stand only on model-built DEMs (its refused-DEM list, the `dem`
     column against the series' `_info.json`); and
  4. the QC holds on real stacks: the `failed:` reasons make sense (no rule rejecting nearly every
     stack, e.g. the extrapolated share), blurred-window days fail as they should, on clear days
     (window sharpness >= 25) the median |line 1 - line 2| is at most 0.10 m (PROVISIONAL: the
     between-line term then ~0.05 m), and every one of the 30 audited stacks shows its red edge on
     the uprush tips (one that does not names a hole in the QC, to be closed before switching).
     For 2025 the window's sharpness comes from that period's own images, not
     `--allow-no-sharpness`.

  Then `SETUP_SOURCE="auto"` in the cron (which from then on keeps `archive/dems_model` itself,
  and `measured_setup.py` reads it by default), with `measured_setup.py` run before the contour
  stage, and the owner's approval (every DEM changes with it). Otherwise it stays opt-in.
* **Known limits.** The inheritance and the beach change (above): the level of the model-built DEM
  at the c2 lines and beach change since it are read as setup. A switched-on chain must keep its
  model-only series: without it the `_info.json` rule still stops the drift but starves the
  measurement (18 of 60 days on the synthetic chain). Still water is not setup-free (the GNSS-R
  footprint holds part of the setup, section 4.11): the measured setup is above the same level the
  lines get, which is what a line needs, not Stockdon's setup above the tide; on the 2025 dates it
  is above the ADCP / Chatham level, and the model's comparison rests on the reference correction
  (a share measured over 2026, a datum known to +/-0.061 m, a median Tp offset). The timex
  waterline is the edge of a time-averaged image, not the mean elevation of the instantaneous
  edge: how the two relate is what the survey-date check measures (C, fitted to lines, absorbs it;
  the measurement does not). One place, c2's lines 1 and 2, for the whole view of both cameras.
  The detector's bias (+0.04 to +0.10 m on the synthetic scenes). Night, fog and a wet window give
  no measurement; no check tells a real swash edge from a false one on a clear day but the audit.
  Ten minutes: sampling 0.02-0.03 m on the synthetic swash, the smaller part of the error.

---

## 5. Reproducing the before/after on the real contours

The before/after figures of the PR were made from the real rows of 29 Sep - 5 Oct 2026, with
the setup added as the cron adds it, with main (`af8e1bd`, in a git worktree) and with this
branch, the same commands for both.

**The setup columns first.** `contours.csv` must carry `setup_correction_m` and
`beach_elevation_navd88`, as `extract_elevation_contours.py --setup-coef 0.037 --waves ...`
writes them on the station: per row, setup = `round(0.037 x sqrt(Hs x 9.81 x Tp^2 / (2 pi)), 4)`
and beach = `round(tide_elevation_navd88 + setup, 4)`; where Hs or Tp is missing the setup is
blank and beach = tide. The sandbox copy of the rows (`contour_points_timex.csv` rows from
before the setup went live) had no such columns; they were added with a scratch script (not in
this repository) that applies exactly that formula and rounding, so it matches the station's
columns to 0.1 mm (393,668 rows, setup 0.171-0.489 m). On the NUC use the station's `contour_points_timex.csv` when its rows of the week carry
`beach_elevation_navd88`; otherwise add the two columns as above. Then:

```
python3 waterline_consistency.py contours.csv --output contour_points_timex_qc.csv \
    --report waterline_consistency_report.csv --plot waterline_consistency --image-dir <photos> --plot-days 7
python3 daily_elevation_map.py contour_points_timex_qc.csv <photos> c1 elevation_map_c1_7day.png --days 7   # and c2
python3 georectify.py contour_points_timex_qc.csv contour_points_ground.csv \
    --io-c1 calibration/CACO05_c1_20240801_IO.yaml --eo-c1 calibration/CACO05_c1_20251113_EO-CV.yaml \
    --io-c2 calibration/CACO05_c2_20240801_IO.yaml --eo-c2 calibration/CACO05_c2_20251113_EO-CV.yaml
python3 dem_from_contours.py contour_points_ground.csv dem_intertidal_7day --max-hs 1.5 --max-day-offset 0.15 \
    --last-days 7 --series-dir series --cell 2.0 --min-points 3 --max-spread 0.5
python3 dem_from_contours.py contour_points_ground.csv wkA --max-hs 1.5 --max-day-offset 0.15 \
    --start-date 2026-09-29 --end-date 2026-09-30 --cell 2.0 --min-points 3 --max-spread 0.5 --no-plot   # wkB: 10-01..10-05
python3 dem_change.py --a wkA --b wkB --output-dir .
```

main's `daily_elevation_map.py` needs matplotlib 3.5 or newer (`matplotlib.colormaps`); this
branch's falls back to `plt.get_cmap` on 3.3/3.4. On the NUC the simplest before/after is the
copy of today's pictures made before the pull (section 1).

---

## 6. What is not verified yet, and what would verify it

* **The 23 Oct 2024 DEMs.** Checked blind by Dr Chris Sherwood against the GCPs he holds: A
  tests the water level, detection and setup (its geometry is fitted to his points), B the
  whole chain, geometry included. Nothing on our side may read his file; A and B are compared
  with each other (DEM difference, `dem_change.py`) only after both are built.

* **The camera-only timestack wave height (section 4.11).** Checked on synthetic stacks only; its
  real errors, its low-contrast threshold and whether its camera-only estimate (from S_IG; R2 and
  setup read a DEM level that carries the references' setup) beats or complements the OWG are for
  the NUC's held-out comparison and the decision rule there. Until then it stays opt-in.
* **The measured setup (section 4.12).** Checked on synthetic stacks and surveys only. Whether the
  setup measured on the timestacks places the lines better than the model is for the survey-date check
  (`evaluate_measured_setup.py`, an upper bound: the 2025 lidar dates need their c2 stacks back from S3
  and the model corrected to C's still-water reference) and then a live trial against the next survey,
  with its drift check; live, it stands only on model-built DEMs of earlier days (on DEMs built from
  measured setups its error would pass on with unit gain), inherits their level at the c2 lines and
  reads beach change since as setup. Until the decision rule there is met it stays opt-in.
* **The real 2025 numbers.** Only the NUC has the real January and March 2025 photos. The
  sandbox numbers for those dates are synthetic and test the pipeline only.
* **An unbiased 2026 level.** The 2026 RTK stops at +1.17 to +1.80 m; every C = 0 line, and some
  C = 0.037 lines, lie below it. A calm, spring-low-tide RTK survey reaching the low-tide line,
  on two or more days with different waves, would give an INDEPENDENT level check of the whole
  intertidal and pin C and any level offset separately.
* **The ADCP-era still-water share s.** Measured by `historical_forcing.py` on the NUC.
* **The 2026 pointing.** A sea-horizon (or GCP) check of the CACO05 20251113 calibration would
  tell lens model from pointing.
* **The pointing rule on real winter photos.** Its thresholds rest on six storm frames of one
  storm, three real clear frames and their rotations (section 4.6). The real Jan and Mar 2025
  horizons and feature matches are on the NUC only: each build's `pointing/pointing_<cam>.csv`
  gives the edge numbers and inliers per day. The NUC's edge numbers are 3-frame medians, where
  the storm values above are single 17:00 frames. Why c1 turned ~1.2 deg on 26-28 Sep 2026 and
  was back by 29 Sep (wind load, or a slip reset) is not known.
* **The per-day pointing correction on real photos.** `--correct-pointing` and the live log
  (section 4.6b) are checked on synthetic turns only. Their evaluation is the three-root comparison
  of section 4.6b on the Jan and Mar 2025 lidar dates and the 2026 storm window, which only the NUC
  can run. Until it is done the correction stays opt-in and the live cron only logs.
* **Window dirt in a storm.** The zero-turn guard (`turn_sigma` under 4.0 shows nothing) rests on
  synthetic drops on real frames and on real cross-day matches of one camera's storm frames (c2 26-28
  Sep against 7 Oct and against each other; section 4.6); real
  salt or drops on the housing window have not been seen here. The NUC's next 2026-09-29 build
  writes the real `turn_sigma` of its storm days (projected ~17 / ~9 / ~9 for c2 26 / 27 / 28 Sep; 27 and
  28 Sep have the least margin; real frames here read 28 Sep closest to the limit, 5.3-6.5). Read
  them in `pointing_c2.csv` before relying on c2 26-28 Sep. Below 4 the error is not a harmful one:
  c2 26/27 Sep would be UNCONFIRMED and left out, as the deployed rule left them out, and 28 Sep,
  whose fit failed, with them only if its own match also reads under 4 (days lost, not wrong ones).
  Not caught: a dirt consensus of thousands of inliers reading above the threshold, and dirt hiding
  a pan under a clear horizon that does not jump.
* **Storms the rows cannot see.** A storm is told from a calm fog spell by the wave record (offshore
  Hs over 1.5 m on a day of the run, or a STORMS entry) or by two misread days in one run of days
  left out or unread. A storm whose every day nothing could read (review 2's DIRT: c1 26-28 Sep,
  turned -1.2 deg, the drops breaking every horizon fit and match) is still kept: no day of it is left
  out on its own readings. Leaving such days out on the wave record alone, or keeping calm misread
  days' neighbours whatever the waves, is the owner's call; the 1.5 m threshold is the DEM's own,
  not measured as a storm signal for camera turns (the one storm seen: 1.95 / 3.71 / 2.11 m at its
  peak on 26 / 27 / 28 Sep 2026).
* **The water-level timing fix (section 2.7).** The 10-min timex exposure named by its start is the
  repository's assumption, not read off the arguseyes settings; the mid-mode timex bias needs the
  ground-truth photos, and the test of the fix a window of photos, both on the NUC. Until
  `recalibrate_timing.py` has PASSed there, the station stays on `TIMING_MODE=legacy`, whose lines
  are 4-8 min older than their levels (up to ~0.1 m a frame at spring rates).
* **The storm watch (section 2.10).** Its thresholds rest on one ADCP winter (Dec 2024 - Mar 2025) and
  one station storm (Sep 2026); the events a year it implies (~6-10 at 3.5 m) may be off by 2x until
  `--climatology` has run on the 44008 history on the NUC. Its forecast parsers were written from
  documentation and tested on synthetic responses only (no forecast host could be reached from the
  sandbox): capture one real response of each on the NUC (`--dry-run --save-raw`, then
  `test_storm_watch.py --real-captures`) before trusting them, and confirm the NUC reaches
  api.weather.gov, open-meteo.com and polar.ncep.noaa.gov. Its forecast skill for Marconi at 4 days is not
  measured. No USGS TWL&CC forecast and no spring-tide flag yet. Open-Meteo's free tier is for
  non-commercial use (drop `om_*` from `STORM_SOURCES` if USGS use is not covered). And the camera DEM is
  intertidal only: dune and bluff erosion, often the larger loss in a storm, are invisible to it.
* **The detector's rate on the NUC10i3.** Measured here at 20-25 s per photo on a 2.8 GHz
  Xeon; the NUC prints its own rate.
* **Reviews.** The waterline work had three review rounds (the last: all lenses "ship"), the
  survey products three verification and three fix rounds, the combined branch two review
  rounds (interactions; operator and documents) and two fix rounds, and the setup refit an
  adversarial check that found the survey-floor bias. After the PR was opened, a final
  verification (a review of `3c03f0e` and a fact-check of this file against the data) found
  one wrong refusal advice (a root whose name does not say which C it holds), a backwards time
  shift in the printed Chatham formula, and wrong or untraceable numbers and tags in this file;
  they were fixed in the commit after `b54c255`. That last fix round was checked by its own
  tests, the full check list and re-runs on the real data, not by a further independent review.
  (That is PR #87's history.) THIS PR: three branches, each built and adversarially verified on
  its own before they were integrated: pointing-verdict-fix (four review rounds of the pointing
  rule, reviews 1-4 in section 4.6), oct-blind (two review rounds of the blind 23 Oct 2024 A/B
  path and the GCP-free procedure) and daytest-fix (the iterative day test; its last commit,
  `846a2be` -- the lone-end-day rule and the exact tie chances -- had NO independent review of its
  own). The integration commits that write the day test's record into what Chris reads, the
  frame counts and the B protocol texts (`6096fe1` .. `651dffb`) were then reviewed in one
  integration review round (runner on a simulated NUC, real-data and fixture builds, blind,
  science, station and merge lenses), whose findings were fixed in the commits after `123224b`
  (the `--summary` crash, the Oct fixture's partial A, the pushed pre-registration and its
  re-pin, the share archive, the error budget, the trend warning, the inlier spread). Those
  fixes were checked by their own tests, the full test list on Python 3.11 and the station floor
  and an Oct fixture rebuild, not yet by a further independent review.

## References

* Aarninkhof, S.G.J., Turner, I.L., Dronkers, T.D.T., Caljouw, M., Nipius, L., 2003. A
  video-based technique for mapping intertidal beach bathymetry. Coastal Engineering 49(4),
  275-289.
* Arriaga, J., Medellin, G., Ojeda, E., Salles, P., 2022. Shoreline detection accuracy from video
  monitoring systems. Journal of Marine Science and Engineering 10(1), 95.
  https://doi.org/10.3390/jmse10010095
* Bouvier, C., Balouin, Y., Castelle, B., Holman, R., 2019. Modelling camera viewing angle
  deviation to improve nearshore video monitoring. Coastal Engineering 147, 99-106.
* Carlstein, E., 1986. The use of subseries values for estimating the variance of a general
  statistic from a stationary sequence. Annals of Statistics 14(3), 1171-1179 (non-overlapping
  blocks, as resampled here).
* Davison, A.C., Hinkley, D.V., 1997. Bootstrap Methods and their Application. Cambridge
  University Press (section 3.8: resampling clustered data).
* Hart-Davis, M.G., Piccioni, G., Dettmering, D., Schwatke, C., Passaro, M., Seitz, F., 2021.
  EOT20: a global ocean tide model from multi-mission satellite altimetry. Earth System Science
  Data 13, 3869-3884.
* Holman, R.A., Stanley, J., 2007. The history and technical capabilities of Argus. Coastal
  Engineering 54(6-7), 477-491.
* Lahiri, S.N., 2003. Resampling Methods for Dependent Data. Springer (non-overlapping and
  moving blocks).
* Liang, K.-Y., Zeger, S.L., 1986. Longitudinal data analysis using generalized linear models.
  Biometrika 73(1), 13-22.
* Parente, P.M.D.C., Santos Silva, J.M.C., 2016. Quantile regression with clustered data.
  Journal of Econometric Methods 5(1), 1-15.
* Pearre, N.S., Puleo, J.A., 2009. Quantifying seasonal shoreline variability at Rehoboth Beach,
  Delaware, using automated imaging techniques. Journal of Coastal Research 25(4), 900-914.
  https://doi.org/10.2112/08-1029.1
* Plant, N.G., Holland, K.T., Puleo, J.A., 2002. Analysis of the scale of errors in nearshore
  bathymetric data. Marine Geology 191(1-2), 71-86.
* Plant, N.G., Holman, R.A., 1997. Intertidal beach profile estimation using video images.
  Marine Geology 140(1-2), 1-24.
* Plant, N.G., Aarninkhof, S.G.J., Turner, I.L., Kingston, K.S., 2007. The performance of
  shoreline detection models applied to video imagery. Journal of Coastal Research 23(3),
  658-670.
* Rodriguez-Padilla, I., Castelle, B., Marieu, V., Morichon, D., 2020. A simple and efficient
  image stabilization method for coastal monitoring video systems. Remote Sensing 12(1), 70.
  https://doi.org/10.3390/rs12010070
* Rolstad, C., Haug, T., Denby, B., 2009. Spatially integrated geodetic glacier mass balance and
  its uncertainty based on geostatistical analysis. Journal of Glaciology 55(192), 666-680.
* Stockdon, H.F., Holman, R.A., Howd, P.A., Sallenger, A.H., 2006. Empirical parameterization
  of setup, swash, and runup. Coastal Engineering 53(7), 573-588.
  https://doi.org/10.1016/j.coastaleng.2005.12.005
* Turner, I.L., 1993. Water table outcropping on macro-tidal beaches: a simulation model.
  Marine Geology 115(3-4), 227-238.
* Vousdoukas, M.I., 2014. Observations of wave run-up and groundwater seepage line motions on a
  reflective-to-intermediate, meso-tidal beach. Marine Geology 350, 52-70.
