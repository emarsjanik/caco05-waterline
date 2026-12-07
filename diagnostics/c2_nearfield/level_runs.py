"""Per-frame numbers and pictures for level_runs_test.sh (read-only).

usage: level_runs.py OUT_DIR SETTINGS_JSON [BASE]

For each c2 line linked in OUT_DIR/csv: the columns extract_elevation_contours.py
keeps today (Has_Signal, the sparse-region truncation and the straightness
test, at the cron's defaults), and the level runs --level-runs SETTINGS_JSON
would drop from them. (The staircase and mostly-straight frame checks are not
repeated here: the exact counts are the extractor's own, in SUMMARY.txt.)
Writes OUT_DIR/frames.csv and OUT_DIR/overlays/*.jpg:
  red    what the filter drops
  green  what is kept
  grey   columns already left out today (no signal, sparse, straight)
Then the hand-traced check: the 54 hand-traced c2 lines of ground_truth/ (May-Sep
2026; their padded, constant ends left out) must lose nothing, and on the
station's own detections of the 11 Sep 2026 timex frames, the columns dropped
should be the ones far from the traced line.
"""
import csv
import glob
import os
import sys

sys.dont_write_bytecode = True
B = sys.argv[3] if len(sys.argv) > 3 else "/mnt/I2Rgus_Data/waterline"
sys.path.insert(0, B)
import numpy as np  # noqa: E402
import extract_elevation_contours as X  # noqa: E402

# the extractor's defaults (the cron passes none of these)
TRUNC_WINDOW, TRUNC_MIN, STRAIGHT_WINDOW, STRAIGHT_C2 = 120, 0.60, 31, 0.05
MIN_COVERAGE, PARTIAL_MIN_COVERAGE = 0.50, 0.25
N_DROPPED_PICTURES, N_CLEAN_PICTURES = 16, 4


def kept_today(cols, rows, sig):
    keep = sig & X.local_coverage_mask(sig, TRUNC_WINDOW, TRUNC_MIN)
    if len(rows) >= STRAIGHT_WINDOW:
        keep &= X.straightness_mask(rows.copy(), STRAIGHT_WINDOW, STRAIGHT_C2)
    return keep


def level(cfg, cols, rows):
    return X.level_run_mask(cols, rows, cfg["window"], cfg["max_slope"], cfg["min_run"], cfg["tolerance"])


def overlay(path_img, out, cols, rows, keep_before, level_ok, title):
    import cv2
    img = cv2.imread(path_img)
    if img is None:
        return False
    for mask, colour, width in ((~keep_before, (150, 150, 150), 2), (keep_before & level_ok, (0, 200, 0), 4),
                                (keep_before & ~level_ok, (0, 0, 255), 6)):
        for c, r in zip(cols[mask], rows[mask]):
            cv2.circle(img, (int(c), int(round(r))), width // 2, colour, -1)
    img = cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2), interpolation=cv2.INTER_AREA)
    cv2.putText(img, title, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
    return cv2.imwrite(out, img, [cv2.IMWRITE_JPEG_QUALITY, 80])


def main():
    out_dir, settings = sys.argv[1], sys.argv[2]
    cfg = X.load_level_runs(settings)
    print(f"settings: {settings}: {cfg}")
    files = sorted(glob.glob(os.path.join(out_dir, "csv", "*.c2.timex.csv")))
    table = []
    for f in files:
        stem = os.path.basename(f)[:-4]
        cols, rows, _sharp, sig = X.load_shoreline_csv(f)
        if len(cols) == 0:
            continue
        before = kept_today(cols, rows, sig)
        ok, runs = level(cfg, cols, rows)
        drop = before & ~ok
        partial = X.is_partial_line(f)
        floor = min(PARTIAL_MIN_COVERAGE, MIN_COVERAGE) if partial else MIN_COVERAGE
        cov_b, cov_a = before.sum() / len(cols), (before & ok).sum() / len(cols)
        where = "; ".join(f"{a}-{b} at row {m:.0f} ({100 * sig[(cols >= a) & (cols <= b)].mean():.0f}% Has_Signal)"
                          for a, b, m in runs)
        table.append(dict(stem=stem, columns=len(cols), kept_today=int(before.sum()), dropped=int(drop.sum()),
                          kept_after=int((before & ok).sum()), coverage_today=round(cov_b, 3),
                          coverage_after=round(cov_a, 3), partial=int(partial),
                          used_today=int(cov_b >= floor), used_after=int(cov_a >= floor), level_runs=where,
                          _data=(cols, rows, before, ok)))
    with open(os.path.join(out_dir, "frames.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[k for k in table[0] if not k.startswith("_")] if table else ["stem"])
        w.writeheader()
        for t in table:
            w.writerow({k: v for k, v in t.items() if not k.startswith("_")})

    used_b = [t for t in table if t["used_today"]]
    hit = [t for t in used_b if t["dropped"]]
    lost = [t for t in used_b if not t["used_after"]]
    print(f"c2 lines in the range: {len(table)}; passing the coverage test today: {len(used_b)} "
          f"(approximate: the extractor's own counts are above)")
    print(f"  with a level run dropped: {len(hit)} line(s), {sum(t['dropped'] for t in hit)} column(s) "
          f"(of {sum(t['kept_today'] for t in used_b)} kept today)")
    print(f"  of those, then under the coverage floor and left out: {len(lost)}")
    right = sum(int(((t['_data'][0] >= 0.7 * t['columns']) & t['_data'][2] & ~t['_data'][3]).sum()) for t in hit)
    print(f"  dropped columns in the right (near) 30% of the picture: {right}")

    od = os.path.join(out_dir, "overlays")
    os.makedirs(od, exist_ok=True)
    pics = sorted(hit, key=lambda t: -t["dropped"])[:N_DROPPED_PICTURES]
    clean = [t for t in used_b if not t["dropped"]]
    pics += clean[:: max(1, len(clean) // N_CLEAN_PICTURES)][:N_CLEAN_PICTURES]
    n_pic = 0
    for t in pics:
        cols, rows, before, ok = t["_data"]
        tag = "dropped" if t["dropped"] else "nothing"
        title = f"{t['stem'][:32]}  dropped {t['dropped']} of {t['kept_today']}"
        n_pic += overlay(os.path.join(B, "archive", "images_timex", t["stem"] + ".jpg"),
                         os.path.join(od, f"{tag}_{t['stem'][:10]}.jpg"), cols, rows, before, ok, title)
    print(f"pictures: {n_pic} in {od} (red dropped, green kept, grey already left out today)")

    print()
    print("The hand-traced lines (ground_truth/):")
    gt = sorted(glob.glob(os.path.join(B, "ground_truth", "*.c2.*.csv")))
    lost_gt = 0
    for g in gt:
        with open(g) as fh:
            rd = list(csv.DictReader(fh))
        c = np.array([int(r["Column"]) for r in rd])
        r = np.array([float(r["Row"]) for r in rd])
        a, b = 0, len(r) - 1
        while a + 1 < len(r) and r[a + 1] == r[0]:
            a += 1
        while b - 1 > 0 and r[b - 1] == r[-1]:
            b -= 1
        ok, _ = level(cfg, c[a:b + 1], r[a:b + 1])
        lost_gt += int((~ok).sum())
    print(f"  the {len(gt)} hand-traced c2 lines (padded ends left out): {lost_gt} column(s) dropped (must be 0)")
    errs_d, errs_k, n_det = [], [], 0
    for g in sorted(glob.glob(os.path.join(B, "ground_truth", "*.c2.timex.csv"))):
        det = os.path.join(B, "archive", "processed_timex", os.path.basename(g))
        if not os.path.isfile(det):
            continue
        n_det += 1
        cols, rows, _s, sig = X.load_shoreline_csv(det)
        before = kept_today(cols, rows, sig)
        ok, _ = level(cfg, cols, rows)
        with open(g) as fh:
            truth = {int(x["Column"]): float(x["Row"]) for x in csv.DictReader(fh)}
        err = np.array([abs(rr - truth.get(int(cc), np.nan)) for cc, rr in zip(cols, rows)])
        errs_d += list(err[before & ~ok])
        errs_k += list(err[before & ok])
    med = lambda v: f"{np.nanmedian(v):.1f} px" if len(v) else "-"  # noqa: E731
    print(f"  the station's detections of {n_det} hand-traced 11 Sep timex frames: {len(errs_d)} column(s) dropped "
          f"(median error {med(errs_d)}), {len(errs_k)} kept (median error {med(errs_k)})")


if __name__ == "__main__":
    main()
