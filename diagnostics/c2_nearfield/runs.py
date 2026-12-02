import os, glob, json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
B = '/mnt/I2Rgus_Data/waterline'; OUT = '/tmp/c2diag'
W, IMG_H = 2448, 2048
top, bot = int(0.03 * IMG_H), int(0.50 * IMG_H); ch = bot - top
anch = [(0, .046, .191), (.2, .158, .306), (.4, .352, .509), (.6, .511, .666), (.8, .658, .826), (1, .812, .975)]
ax_ = np.array([a[0] for a in anch]); dx = np.linspace(0, 1, 25)
dmin = np.interp(dx, ax_, [a[1] for a in anch]); dmax = np.interp(dx, ax_, [a[2] for a in anch])
f = np.linspace(0, 1, W); cols = np.arange(W)
ceil = np.clip((np.interp(f, dx, dmin) * ch).astype(int), 0, ch - 1) + top
floor = np.clip((np.interp(f, dx, dmax) * ch).astype(int), 0, ch - 1) + top
pts = json.load(open(os.path.join(B, 'calibration/timex_bias_legacy.json')))['c2']
corr = np.interp(f, [p[0] for p in pts], [p[1] for p in pts])
runs = {'base': 'cron settings', 'whole': 'no partial cut, no gates', 'pad': 'whole + envelope-pad 0.15', 'flip': 'whole + near/far flipped'}
colour = {'base': 'red', 'whole': 'yellow', 'pad': 'cyan', 'flip': 'magenta'}
os.makedirs(os.path.join(OUT, 'overlays'), exist_ok=True)
stems = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(OUT, 'src', '*.jpg')))
print('Has_Signal % per tenth of the width (col 0 far/upper-left ... col 2447 near/lower-right); fl = % of the right 30% riding the floor (raw row within 4 px)')
for s in stems:
    print('\n' + s)
    img = plt.imread(os.path.join(OUT, 'src', s + '.jpg'))
    fig, ax = plt.subplots(figsize=(W / 100, IMG_H / 100), dpi=50)
    ax.imshow(img); ax.plot(cols, ceil, 'w--', lw=2); ax.plot(cols, floor, 'w--', lw=2)
    ax.plot(cols, floor - corr, 'w:', lw=1.5); ax.axhline(bot - 1, color='w', lw=1)
    for r, label in runs.items():
        p = os.path.join(OUT, 'run_' + r, 'out', s + '.csv')
        if not os.path.exists(p):
            print(f'  {r:5s} not saved (see run_{r}/log.txt)'); continue
        d = pd.read_csv(p).sort_values('Column')
        c = d.Column.to_numpy(int); row = d.Row_Precise.to_numpy(float); sig = d.Has_Signal.to_numpy(int) == 1
        tenths = [100 * sig[(c >= a) & (c < a + W // 10 + 1)].mean() for a in range(0, W, W // 10 + 1)]
        right = c >= int(0.7 * W)
        fl = 100 * (np.abs(row[right] + corr[c[right]] - floor[c[right]]) <= 4).mean()
        print(f'  {r:5s} {"partial" if "Partial_Line" in d.columns else "whole  "} ' + ' '.join(f'{t:4.0f}' for t in tenths) + f'  | fl {fl:3.0f}%  row@2447 {row[-1]:6.1f}')
        ax.plot(c, np.where(sig, row, np.nan), color=colour[r], lw=3, label=f'{r}: {label} (solid = Has_Signal)')
        ax.plot(c, np.where(sig, np.nan, row), color=colour[r], lw=1.5, ls=':')
    ax.set_xlim(0, W); ax.set_ylim(IMG_H, 0); ax.axis('off')
    ax.legend(loc='lower left', fontsize=22); ax.set_title(s + '   dashed: envelope, dotted white: floor + bias, solid white: crop bottom', fontsize=22)
    fig.savefig(os.path.join(OUT, 'overlays', s + '.png'), bbox_inches='tight'); plt.close(fig)
print('\noverlays in', os.path.join(OUT, 'overlays'))
