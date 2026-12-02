import os, glob
import pandas as pd
B = '/mnt/I2Rgus_Data/waterline'; OUT = '/tmp/c2diag'
LO, HI = int(os.environ.get("WEEK_LO", 1795392000)), int(os.environ.get("WEEK_HI", 1795996800))
q = pd.read_csv(os.path.join(B, 'contour_points_timex_qc.csv'), usecols=['source_file'])
st = sorted({s for s in q.source_file.astype(str) if '.c2.' in s.lower() and s.split('.')[0].isdigit() and LO <= int(s.split('.')[0]) < HI})
bg = [os.path.basename(p)[:-4] for p in glob.glob(os.path.join(B, 'archive/images_timex/' + os.environ.get('BG_EPOCH', '1795953600') + '.*c2.timex.jpg'))]
step = max(1, len(st) // 7)
chosen = list(dict.fromkeys(st[::step][:7] + bg))
os.makedirs(os.path.join(OUT, 'src'), exist_ok=True)
for s in chosen:
    img = os.path.join(B, 'archive/images_timex', s + '.jpg')
    dst = os.path.join(OUT, 'src', s + '.jpg')
    if os.path.exists(img) and not os.path.lexists(dst):
        os.symlink(img, dst)
    print(('linked  ' if os.path.exists(img) else 'MISSING ') + s)
print(f'{len(st)} map frames this week; {len(chosen)} chosen')
