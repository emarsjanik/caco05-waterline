"""Compare the detector reruns of window_test.sh: base (the cron's c2
settings) against the lower test windows (low, lower; lower_whole = lower
without the frame gates, to show where the signal is).

usage: window_compare.py WORK_DIR

For every frame and variant: saved whole / partial / discarded, the last
column with Has_Signal (col 0 = upper-left = FAR end of the beach on c2,
col 2447 = lower-right = NEAR end) and Has_Signal per tenth of the width.
Then a summary per variant; the 11 Sep 2026 hand-traced c2 timex lines in
ground_truth/ (where those photos are on this NUC) as a check that the
lower window does not spoil good days; and overlays of the frames that
changed most, with each variant's line and window on the photo.
"""
import glob
import json
import os
import re
import sys

sys.dont_write_bytecode = True
B = "/mnt/I2Rgus_Data/waterline"
sys.path.insert(0, B)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import waterline_detector_v5 as d  # noqa: E402

O = sys.argv[1]
VARIANTS = ["base", "low", "lower", "lower_whole"]
COLOUR = {"base": "red", "low": "yellow", "lower": "cyan", "lower_whole": "magenta"}
W = 2448


def windows(H):
    """Ceiling, floor and crop bottom rows per column for each variant."""
    p = d.CAMERAS["CACO05_C2"]
    out = {}
    for v in VARIANTS:
        prof = p
        jf = os.path.join(O, v.replace("_whole", "") + ".json")
        if v != "base" and os.path.exists(jf):
            ov = json.load(open(jf))["c2"]
            prof = d.replace(p, crop_top=ov["crop"][0], crop_bottom=ov["crop"][1],
                             envelope_points=tuple(tuple(e) for e in ov["envelope"]))
        top, bot = int(prof.crop_top * H), int(prof.crop_bottom * H)
        m = d.build_envelope_mask(bot - top, W, prof)
        ceil = m.argmax(0) + top
        floor = (bot - top) - 1 - m[::-1].argmax(0) + top
        out[v] = (ceil, floor, bot)
    return out


def discarded(v):
    """Stems the detector discarded in variant v, with the reason."""
    res, cur = {}, None
    log = os.path.join(O, "run_" + v, "log.txt")
    if not os.path.exists(log):
        return res
    for line in open(log, errors="replace"):
        m = re.match(r"Processing: (\S+)\.jpg", line)
        if m:
            cur = m.group(1)
        elif cur and line.startswith("DISCARDED"):
            res[cur] = ("dark" if "too dark" in line else "low signal" if "carry signal" in line
                        else "low confidence" if "confidence" in line else "other")
    return res


def load(v, stem):
    p = os.path.join(O, "run_" + v, "out", stem + ".csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p).sort_values("Column")
    return df


def tenths(df):
    c = df.Column.to_numpy(int)
    s = df.Has_Signal.to_numpy(int) == 1 if "Has_Signal" in df else np.ones(len(df), bool)
    edges = np.linspace(0, W, 11)
    return [100 * s[(c >= edges[i]) & (c < edges[i + 1])].mean() if ((c >= edges[i]) & (c < edges[i + 1])).any() else 0
            for i in range(10)]


def last_sig(df):
    s = df[df.Has_Signal.astype(int) == 1] if "Has_Signal" in df else df
    return int(s.Column.max()) if len(s) else -1


stems = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(O, "src", "*.jpg")))
disc = {v: discarded(v) for v in VARIANTS}
rows = []
print("Per frame: status (W whole, P partial, D. discarded: Dd dark, Ds low signal, Dc low confidence), last signal column")
for s in stems:
    line = f"{s[:34]:34s}"
    for v in VARIANTS:
        df = load(v, s)
        if df is None:
            why = disc[v].get(s, "?")
            st, ls, t = "D" + {"dark": "d", "low signal": "s", "low confidence": "c"}.get(why, "?"), -1, [0] * 10
        else:
            st, ls, t = ("P" if "Partial_Line" in df.columns else "W"), last_sig(df), tenths(df)
        rows.append({"stem": s, "variant": v, "status": st, "last": ls, **{f"t{i}": t[i] for i in range(10)}})
        if v in ("base", "low", "lower"):
            line += f" | {v[:5]:5s} {st:2s} {ls:5d}"
    print(line)
R = pd.DataFrame(rows)
day = R[~R.status.eq("Dd")]
print("\nSummary over the daylight frames (not 'too dark'):")
print(f"{'variant':12s} {'frames':>6s} {'whole':>6s} {'partial':>8s} {'discarded':>10s} {'reach>=90%':>11s} {'median last col':>16s}   signal % per tenth (far -> near), saved frames")
for v in VARIANTS:
    g = day[day.variant == v]
    saved = g[g.status.isin(["W", "P"])]
    med = int(saved["last"].median()) if len(saved) else -1
    t = " ".join(f"{saved[f't{i}'].mean():4.0f}" if len(saved) else "   -" for i in range(10))
    print(f"{v:12s} {len(g):6d} {(g.status == 'W').sum():6d} {(g.status == 'P').sum():8d} {g.status.str.startswith('D').sum():10d} "
          f"{(g['last'] >= 0.9 * W).sum():11d} {med:16d}   {t}")

# The 11 Sep hand-traced lines: does the lower window spoil a good day?
gt_files = {os.path.basename(p)[:-4]: p for p in glob.glob(os.path.join(B, "ground_truth", "*.c2.timex.csv"))}
gts = [s for s in stems if s in gt_files]
if gts:
    print(f"\n11 Sep check against the hand-traced lines ({len(gts)} frames): coverage = % of traced columns with Has_Signal;"
          " error = |detected row - traced row| over those columns (median / 90th pct, px), whole width and right 30%")
    for v in VARIANTS:
        cov, err, errn = [], [], []
        for s in gts:
            g = pd.read_csv(gt_files[s]).rename(columns={"Row": "GT_Row"})[["Column", "GT_Row"]]
            df = load(v, s)
            if df is None:
                cov.append(0.0)
                continue
            m = g.merge(df, on="Column")
            sig = m[m.Has_Signal.astype(int) == 1] if "Has_Signal" in m else m
            cov.append(100 * len(sig) / max(len(g), 1))
            e = (sig.Row_Precise - sig.GT_Row).abs()
            err += e.tolist()
            errn += e[sig.Column >= 0.7 * W].tolist()
        e, en = np.array(err), np.array(errn)
        f = lambda a: f"{np.median(a):5.1f} / {np.percentile(a, 90):5.1f}" if len(a) else "    -"
        print(f"  {v:12s} coverage {np.mean(cov):5.1f}%   error {f(e)}   right 30%: {f(en)}")
else:
    print("\n11 Sep check: none of the hand-traced frames' photos were found on this NUC (archive/images_timex)")

# Overlays: the frames the lower windows helped most and hurt most (last signal column), two good base frames, two 11 Sep frames.
piv = R.pivot(index="stem", columns="variant", values="last")
gain = (piv[["low", "lower"]].max(axis=1) - piv["base"]).sort_values(ascending=False)
pick = [s for s in gain.index if gain[s] > 200][:6]                       # helped most
pick += [s for s in gain.index[::-1] if gain[s] < -200 and s not in pick][:3]  # hurt most
pick += [s for s in piv.index if piv.loc[s, "base"] >= 0.9 * W and s not in pick][:2]
pick += [s for s in gts[:2] if s not in pick]
os.makedirs(os.path.join(O, "overlays"), exist_ok=True)
for s in pick:
    img = plt.imread(os.path.join(O, "src", s + ".jpg"))
    H = img.shape[0]
    win = windows(H)
    fig, ax = plt.subplots(figsize=(W / 100, H / 100), dpi=40)
    ax.imshow(img)
    for v in ("base", "lower"):
        ceil, floor, bot = win[v]
        ax.plot(np.arange(W), ceil, "--", color=COLOUR[v], lw=2)
        ax.plot(np.arange(W), floor, "--", color=COLOUR[v], lw=2)
        ax.axhline(bot - 1, color=COLOUR[v], lw=1)
    if s in gt_files:
        g = pd.read_csv(gt_files[s])
        ax.plot(g.Column, g.Row, color="white", lw=2, label="hand-traced (11 Sep)")
    for v in VARIANTS:
        df = load(v, s)
        if df is None:
            continue
        c = df.Column.to_numpy(int)
        r = df.Row_Precise.to_numpy(float)
        sig = df.Has_Signal.to_numpy(int) == 1
        ax.plot(c, np.where(sig, r, np.nan), color=COLOUR[v], lw=3, label=f"{v} (solid = Has_Signal)")
        ax.plot(c, np.where(sig, np.nan, r), color=COLOUR[v], lw=1.2, ls=":")
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    ax.legend(loc="lower left", fontsize=24)
    ax.set_title(s + "   dashed: window (red = now, cyan = 'lower'), thin solid: its crop bottom", fontsize=24)
    fig.savefig(os.path.join(O, "overlays", s + ".png"), bbox_inches="tight")
    plt.close(fig)
print(f"\n{len(pick)} overlays in {os.path.join(O, 'overlays')}: " + " ".join(pick))
