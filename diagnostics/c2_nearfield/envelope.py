import os, glob, json
import numpy as np, pandas as pd
B = '/mnt/I2Rgus_Data/waterline'
LO, HI = int(os.environ.get("WEEK_LO", 1795392000)), int(os.environ.get("WEEK_HI", 1795996800))
W, IMG_H = 2448, 2048
top, bot = int(0.03 * IMG_H), int(0.50 * IMG_H); ch = bot - top
anch = [(0, .046, .191), (.2, .158, .306), (.4, .352, .509), (.6, .511, .666), (.8, .658, .826), (1, .812, .975)]
ax = np.array([a[0] for a in anch]); dx = np.linspace(0, 1, 25)
dmin = np.interp(dx, ax, [a[1] for a in anch]); dmax = np.interp(dx, ax, [a[2] for a in anch])
f = np.linspace(0, 1, W)
ceil = np.clip((np.interp(f, dx, dmin) * ch).astype(int), 0, ch - 1) + top
floor = np.clip((np.interp(f, dx, dmax) * ch).astype(int), 0, ch - 1) + top
pts = json.load(open(os.path.join(B, 'calibration/timex_bias_legacy.json')))['c2']
corr = np.interp(f, [p[0] for p in pts], [p[1] for p in pts])
TOL = 4.0
def week(s): e = s.split('.')[0]; return e.isdigit() and LO <= int(e) < HI and '.c2.' in s.lower()
qcf = os.path.join(B, 'contour_points_timex_qc.csv')
inmap = set(pd.read_csv(qcf, usecols=['source_file']).source_file.astype(str)) if os.path.exists(qcf) else set()
print(f'envelope at cols 0/490/980/1470/1958/2447: ceiling {ceil[[0,490,980,1470,1958,2447]]}, floor {floor[[0,490,980,1470,1958,2447]]} (full-image rows)')
print(f'pinned = raw row (Row_Precise + bias, {corr[-1]:+.2f} at the right) within {TOL:.0f} px of the envelope edge\n')
print('frame                              map partial last_sig  raw-floor raw-ceil @last | right of last_sig: n  %floor %ceil | kept cols: %floor %ceil')
for p in sorted(glob.glob(os.path.join(B, 'archive/processed_timex/*.csv'))):
    stem = os.path.basename(p)[:-4]
    if not week(stem): continue
    d = pd.read_csv(p).sort_values('Column')
    c = d.Column.to_numpy(int); raw = d.Row_Precise.to_numpy(float) + corr[c]
    sig = d.Has_Signal.to_numpy(int) == 1 if 'Has_Signal' in d else np.ones(len(d), bool)
    nf = np.abs(raw - floor[c]) <= TOL; nc = np.abs(raw - ceil[c]) <= TOL
    last = int(c[sig].max()) if sig.any() else -1
    tail = c > last
    i = np.searchsorted(c, last) if last >= 0 else 0
    pc = lambda m, sel: 100 * m[sel].mean() if sel.any() else float('nan')
    print(f'{stem[:34]:34s}  {int(stem in inmap)}    {int("Partial_Line" in d.columns)}   {last:6d}   {raw[i]-floor[last] if last>=0 else np.nan:8.1f} {raw[i]-ceil[last] if last>=0 else np.nan:8.1f}  | {tail.sum():5d} {pc(nf,tail):6.0f} {pc(nc,tail):5.0f} | {pc(nf,sig):6.0f} {pc(nc,sig):5.0f}')
