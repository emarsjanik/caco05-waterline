"""Per-frame numbers and pictures for level_runs_test.sh (read-only).

usage: level_runs.py OUT_DIR SETTINGS_JSON [BASE]

For each c2 line linked in OUT_DIR/csv: the columns extract_elevation_contours.py
keeps today (Has_Signal, the sparse-region truncation and the straightness
test, at the cron's defaults), and the level runs --level-runs SETTINGS_JSON
would drop from them. (The staircase and mostly-straight frame checks are not
repeated here: the exact counts are the extractor's own, in SUMMARY.txt.)
A line the filter shortens that passed --min-coverage today is held to the
partial-line floor afterwards, as the extractor does (here without the
staircase check, so approximately).
Writes OUT_DIR/frames.csv and OUT_DIR/overlays/*.jpg:
  red      what the filter drops
  green    what is kept
  grey     columns already left out today (no signal, sparse, straight)
  magenta  (short_*.jpg) a short level piece the filter KEEPS (below)
Then the SHORT level pieces the filter keeps: stretches of about 70 columns or
more whose 31-column fits are level, made (at least 80%) of columns kept after
the filter -- too short for it, or not level over its 151 columns:
OUT_DIR/short_pieces.csv, each with its offset from the rest of its line nearby
(negative: above it, toward the sea; empty when too little of the line is near)
and its gap to it, and pictures of the most seaward first, then those standing
alone. The same count on the hand-traced lines says how often a real line has
such a piece.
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
N_DROPPED_PICTURES, N_CLEAN_PICTURES, N_SHORT_PICTURES = 16, 4, 8
SHORT_WINDOW, SHORT_MIN_RUN, SHORT_NEAR = 31, 40, 300


def kept_today(cols, rows, sig):
    keep = sig & X.local_coverage_mask(sig, TRUNC_WINDOW, TRUNC_MIN)
    if len(rows) >= STRAIGHT_WINDOW:
        keep &= X.straightness_mask(rows.copy(), STRAIGHT_WINDOW, STRAIGHT_C2)
    return keep


def level(cfg, cols, rows, keep=None):
    """The filter as the extractor applies it (level_filter): (ok, long runs, level ends)."""
    keep = np.ones(len(cols), bool) if keep is None else keep
    ok, _long_ok, runs, ends = X.level_filter(cfg, cols, rows, keep)
    return ok, runs, ends


def short_pieces(cfg, cols, rows, kept):
    """
    The short level pieces among the kept columns: (first, last, mean row,
    offset px, gap columns), first and last being the piece's kept columns.
    A level run mostly made of columns not kept (the filter's own drops, or
    left out today) is not one: only its edges would be left.
    """
    ok, runs = X.level_run_mask(cols, rows, SHORT_WINDOW, cfg["max_slope"], SHORT_MIN_RUN, cfg["tolerance"])
    out = []
    for a0, b0, _m in runs:
        run = (cols >= a0) & (cols <= b0)
        mine = run & kept
        if int(mine.sum()) < SHORT_MIN_RUN or mine.sum() < 0.8 * run.sum():
            continue
        a, b = int(cols[mine].min()), int(cols[mine].max())
        inside = (cols >= a) & (cols <= b)
        rest = kept & ~inside & (cols >= a - SHORT_NEAR) & (cols <= b + SHORT_NEAR)
        mid = 0.5 * (a + b)
        piece_row = float(rows[inside & kept].mean())
        if rest.sum() >= 50:
            fit = np.polyfit(cols[rest], rows[rest], 1)
            offset = piece_row - float(np.polyval(fit, mid))
        else:
            offset = float("nan")
        others = cols[kept & ~inside]
        # columns between the piece and the nearest kept column of the rest of the line (0: touching)
        gap = int(min(np.abs(others - a).min(), np.abs(others - b).min())) - 1 if len(others) else -1
        out.append((int(a), int(b), piece_row, offset, gap))
    return out


def overlay(path_img, out, cols, rows, keep_before, level_ok, title, extra=None):
    import cv2
    img = cv2.imread(path_img)
    if img is None:
        return False
    extra = np.zeros(len(cols), bool) if extra is None else extra
    for mask, colour, width in ((~keep_before, (150, 150, 150), 2), (keep_before & level_ok, (0, 200, 0), 4),
                                (keep_before & ~level_ok, (0, 0, 255), 6), (extra, (255, 0, 255), 6)):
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
        ok, runs, ends = level(cfg, cols, rows, before)
        drop = before & ~ok
        partial = X.is_partial_line(f)
        floor = min(PARTIAL_MIN_COVERAGE, MIN_COVERAGE) if partial else MIN_COVERAGE
        cov_b, cov_a = before.sum() / len(cols), (before & ok).sum() / len(cols)
        # shortened by the filter after passing today: held to the partial-line floor
        floor_a = min(PARTIAL_MIN_COVERAGE, MIN_COVERAGE) if drop.any() and cov_b >= MIN_COVERAGE else floor
        where = "; ".join([f"{a}-{b} at row {m:.0f} ({100 * sig[(cols >= a) & (cols <= b)].mean():.0f}% Has_Signal)"
                           for a, b, m in runs] + [f"end {a}-{b} at row {m:.0f}" for a, b, m in ends])
        table.append(dict(stem=stem, columns=len(cols), kept_today=int(before.sum()), dropped=int(drop.sum()),
                          kept_after=int((before & ok).sum()), coverage_today=round(cov_b, 3),
                          coverage_after=round(cov_a, 3), partial=int(partial),
                          used_today=int(cov_b >= floor), used_after=int(cov_a >= floor_a), level_runs=where,
                          level_ends=len(ends),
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
    print(f"  with a level run (or end) dropped: {len(hit)} line(s), {sum(t['dropped'] for t in hit)} column(s) "
          f"(of {sum(t['kept_today'] for t in used_b)} kept today)")
    print(f"  of those, then under the coverage floor and left out: {len(lost)}")
    if cfg.get("end_side"):
        ended = [t for t in used_b if t["level_ends"]]
        print(f"  with a level end dropped ({cfg['end_side']} end): {len(ended)} line(s)")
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
    print(f"Short level pieces the filter keeps (about {SHORT_MIN_RUN + SHORT_WINDOW - 1}+ columns whose "
          f"{SHORT_WINDOW}-column fits are flatter than {cfg['max_slope']:g}):")
    pieces = []
    for t in table:
        if not t["used_after"]:
            continue
        cols, rows, before, ok = t["_data"]
        for a, b, row, off, gap in short_pieces(cfg, cols, rows, before & ok):
            pieces.append(dict(stem=t["stem"], first=a, last=b, row=round(row, 1),
                               offset_px=round(off, 1) if off == off else "", gap_columns=gap))
    with open(os.path.join(out_dir, "short_pieces.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["stem", "first", "last", "row", "offset_px", "gap_columns"])
        w.writeheader()
        w.writerows(pieces)
    sea = [p for p in pieces if p["offset_px"] != "" and p["offset_px"] < -20]
    alone = [p for p in pieces if p["gap_columns"] > 30 or p["gap_columns"] < 0 or p["offset_px"] == ""]
    print(f"  {len(pieces)} piece(s) in {len({p['stem'] for p in pieces})} line(s) used after the filter; "
          f"more than 20 px above (seaward of) the rest of the line nearby: {len(sea)}; "
          f"more than 30 columns from the rest of the line, or alone: {len(alone)}  ({out_dir}/short_pieces.csv)")
    by_stem = {t["stem"]: t for t in table}
    # the most seaward first, then those standing alone (the furthest from their line first)
    worst = (sorted(sea, key=lambda p: p["offset_px"])
             + sorted([p for p in alone if p not in sea], key=lambda p: -p["gap_columns"]))[:N_SHORT_PICTURES]
    n_pic = 0
    for p in worst:
        cols, rows, before, ok = by_stem[p["stem"]]["_data"]
        extra = before & ok & (cols >= p["first"]) & (cols <= p["last"])
        title = f"{p['stem'][:32]}  short piece {p['first']}-{p['last']}, offset {p['offset_px']} px"
        n_pic += overlay(os.path.join(B, "archive", "images_timex", p["stem"] + ".jpg"),
                         os.path.join(od, f"short_{p['stem'][:10]}_{p['first']}.jpg"), cols, rows, before, ok,
                         title, extra)
    print(f"  pictures: {n_pic} (short_*.jpg, the piece in magenta)")

    print()
    print("The hand-traced lines (ground_truth/):")
    gt = sorted(glob.glob(os.path.join(B, "ground_truth", "*.c2.*.csv")))
    lost_gt = gt_short = 0
    gt_offsets = []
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
        ok, _runs, _ends = level(cfg, c[a:b + 1], r[a:b + 1])
        lost_gt += int((~ok).sum())
        sp = short_pieces(cfg, c[a:b + 1], r[a:b + 1], np.ones(b + 1 - a, bool))
        gt_short += len(sp)
        gt_offsets += [p[3] for p in sp if p[3] == p[3]]
    print(f"  the {len(gt)} hand-traced c2 lines (padded ends left out): {lost_gt} column(s) dropped (must be 0); "
          f"short level pieces in them (as above): {gt_short}, offsets from the line nearby "
          f"{', '.join(f'{o:+.0f}' for o in sorted(gt_offsets))} px")
    errs_d, errs_k, n_det = [], [], 0
    for g in sorted(glob.glob(os.path.join(B, "ground_truth", "*.c2.timex.csv"))):
        det = os.path.join(B, "archive", "processed_timex", os.path.basename(g))
        if not os.path.isfile(det):
            continue
        n_det += 1
        cols, rows, _s, sig = X.load_shoreline_csv(det)
        before = kept_today(cols, rows, sig)
        ok, _runs, _ends = level(cfg, cols, rows, before)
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
