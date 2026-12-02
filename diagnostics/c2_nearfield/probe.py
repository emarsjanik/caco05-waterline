import os, sys, glob, dataclasses
sys.dont_write_bytecode = True
B = '/mnt/I2Rgus_Data/waterline'; OUT = '/tmp/c2diag'
sys.path.insert(0, B)
import numpy as np
import waterline_detector_v5 as d
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
prof0 = d.CAMERAS['CACO05_C2']
variants = {
    'as-is': prof0,
    'open-envelope': dataclasses.replace(prof0, envelope_points=((0.0, 0.0, 1.0), (1.0, 0.0, 1.0))),
    'flipped-near/far': dataclasses.replace(prof0, profile_scale_near=prof0.profile_scale_far, profile_scale_far=prof0.profile_scale_near, step_near=prof0.step_far, step_far=prof0.step_near),
}
print(f'signal floor {d.COLUMN_SIGNAL_FLOOR_FRACTION} of frame peak, prominence >= {d.COLUMN_PEAK_PROMINENCE_MIN}x, frame needs {d.MIN_SIGNAL_COLUMN_FRACTION:.0%}')
os.makedirs(os.path.join(OUT, 'probe'), exist_ok=True)
for img in sorted(glob.glob(os.path.join(OUT, 'src', '*.jpg'))):
    stem = os.path.basename(img)[:-4]
    print('\n' + stem)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(16, 10), sharex=True)
    for name, prof in variants.items():
        data = d.prepare_image(img); data.profile = prof
        energy, comp = d.build_shoreline_energy(data)
        sm = d.smooth_energy(energy)
        has, sig = d.assess_signal(sm, comp['envelope'])
        env = comp['envelope']; masked = np.where(env, sm, 0.0)
        peak = masked.max(0) / max(masked.max(), 1e-9)
        W = sm.shape[1]; t = np.array_split(np.arange(W), 10)
        print(f'  {name:16s} signal {100*sig["signal_fraction"]:5.1f}%  per tenth (far->near): ' + ' '.join(f'{100*has[i].mean():4.0f}' for i in t) + '   col-peak %: ' + ' '.join(f'{100*np.median(peak[i]):5.1f}' for i in t))
        a1.semilogy(np.arange(W), np.maximum(peak, 1e-4), lw=1, label=f'{name} ({100*sig["signal_fraction"]:.0f}% signal)')
        if name == 'as-is':
            for comp_name in ('water', 'profile', 'gradient'):
                c = comp[comp_name]; band = np.where(env, c, np.nan)
                print(f'    {comp_name:8s} max in band, per tenth: ' + ' '.join(f'{np.nanmedian(np.nanmax(band[:, i], 0)):5.2f}' for i in t))
        if name == 'open-envelope':
            r = sm.argmax(0) + data.crop_top
            env0 = d.build_envelope_mask(sm.shape[0], W, prof0)
            lo0 = env0.argmax(0) + data.crop_top; hi0 = sm.shape[0] - 1 - env0[::-1].argmax(0) + data.crop_top
            right = np.arange(W) >= int(0.6 * W)
            print(f'    strongest edge with the envelope open, right 40% of columns: {100*(r[right] < lo0[right]).mean():.0f}% above the c2 ceiling, {100*((r[right] >= lo0[right]) & (r[right] <= hi0[right])).mean():.0f}% inside, {100*(r[right] > hi0[right]).mean():.0f}% below the floor')
            a2.imshow(data.original[:, :, ::-1], extent=(0, W, data.original.shape[0], 0), aspect='auto')
            a2.plot(np.arange(W), r, 'y.', ms=1, label='strongest edge, envelope open')
            a2.plot(np.arange(W), lo0, 'w--', np.arange(W), hi0, 'w--'); a2.set_ylim(data.crop_top + sm.shape[0] + 60, 0)
    a1.axhline(d.COLUMN_SIGNAL_FLOOR_FRACTION, color='k', ls=':'); a1.set_ylabel('column peak / frame peak'); a1.legend(fontsize=8)
    a1.set_title(stem + ': per-column signal (dotted = 5% floor); col 0 = far/upper-left, right = near'); a2.legend(fontsize=8)
    fig.savefig(os.path.join(OUT, 'probe', stem + '.png'), dpi=80, bbox_inches='tight'); plt.close(fig)
print('\nplots in', os.path.join(OUT, 'probe'))
