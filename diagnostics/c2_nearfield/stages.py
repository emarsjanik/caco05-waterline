import os, sys, glob
import numpy as np, pandas as pd
B = '/mnt/I2Rgus_Data/waterline'
LO, HI = int(os.environ.get("WEEK_LO", 1795392000)), int(os.environ.get("WEEK_HI", 1795996800))
W = 2448
def week(stem):
    s = str(stem); e = s.split('.')[0]
    return e.isdigit() and LO <= int(e) < HI and '.c2.' in s.lower()
def load(name):
    df = pd.read_csv(os.path.join(B, name), low_memory=False)
    df = df[df.source_file.map(week)].copy()
    df['z'] = df['beach_elevation_navd88'] if 'beach_elevation_navd88' in df else df['tide_elevation_navd88']
    return df
ext, qc = load('contour_points_timex.csv'), load('contour_points_timex_qc.csv')
dets = sorted(p for p in glob.glob(os.path.join(B, 'archive/processed_timex/*.csv')) if week(os.path.basename(p)[:-4]))
print(f'c2 detector CSVs 23-29 Nov: {len(dets)};  frames in contour_points_timex.csv: {ext.source_file.nunique()};  in contour_points_timex_qc.csv (the map): {qc.source_file.nunique()}')
edges = np.linspace(0, W, 11)
H = {k: np.zeros(10, int) for k in ('detector Has_Signal=1', 'extract', 'qc (map)')}
print('\nframe                              partial sig%  det_last ext_last qc_last  ext_n  qc_n  z(m)   stage that ends the line')
for p in dets:
    stem = os.path.basename(p)[:-4]
    d = pd.read_csv(p)
    s = d[d.Has_Signal.astype(int) == 1] if 'Has_Signal' in d else d
    e, q = ext[ext.source_file == stem], qc[qc.source_file == stem]
    for k, c in zip(H, (s.Column, e.pixel_column, q.pixel_column)):
        H[k] += np.histogram(c, bins=edges)[0]
    dl = int(s.Column.max()) if len(s) else -1
    el = int(e.pixel_column.max()) if len(e) else -1
    ql = int(q.pixel_column.max()) if len(q) else -1
    z = q.z.iloc[0] if len(q) else (e.z.iloc[0] if len(e) else np.nan)
    if dl < 0: why = 'detector: no signal column'
    elif el < 0: why = 'extract dropped whole frame'
    elif ql < 0: why = 'consistency dropped whole frame'
    elif dl < 0.95 * W and el >= dl - 15 and ql >= el - 15: why = 'DETECTOR (Has_Signal) ends it'
    elif el < dl - 15: why = 'EXTRACT trimmed the end'
    elif ql < el - 15: why = 'CONSISTENCY trimmed the end'
    else: why = 'reaches the right edge'
    print(f'{stem[:34]:34s}  {int("Partial_Line" in d.columns)}   {100*len(s)/max(len(d),1):5.1f}  {dl:6d}  {el:6d}  {ql:6d}  {len(e):5d} {len(q):5d}  {z:+.2f}  {why}')
print('\npoints per tenth of the image width (col 0 = upper-left/far ... col 2447 = lower-right/near):')
print(' ' * 22 + ''.join(f'{int(a):>7d}' for a in edges[:-1]))
for k, v in H.items():
    print(f'{k:22s}' + ''.join(f'{x:7d}' for x in v))
