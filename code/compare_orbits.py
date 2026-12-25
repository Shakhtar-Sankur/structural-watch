"""Ascending vs descending check for one city, then vertical / east-west decomposition (MintPy's routine).
Writes results/<city>/decomp.npz and a quick-look PNG."""
import sys, json, os, numpy as np
from scipy import ndimage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mintpy.asc_desc2horz_vert import asc_desc2horz_vert
city = sys.argv[1]; TC = 0.7
A = np.load(f'results/{city}-asc/fields.npz'); D = np.load(f'results/{city}-dsc/fields.npz')
ma = A['temporal_coherence'] >= TC; md = D['temporal_coherence'] >= TC; m = ma & md
va = A['vel_mm_yr'].astype(float); vd = D['vel_mm_yr'].astype(float)
va = va - np.median(va[m]); vd = vd - np.median(vd[m])            # common reference: median of pixels reliable in both
print(f'reliable: asc {ma.mean():.1%}  dsc {md.mean():.1%}  both {m.mean():.1%} of {m.size} px')
print(f'LOS velocity percentiles (both-reliable) p1/p5/p50/p95/p99')
for n, v in (('asc', va), ('dsc', vd)):
    print(f'  {n}: ' + ' / '.join(f'{x:.1f}' for x in np.percentile(v[m], [1, 5, 50, 95, 99])))
r = np.corrcoef(va[m], vd[m])[0, 1]
print(f'correlation asc vs dsc (pixel level): {r:.3f}')
sa = ndimage.uniform_filter(np.where(m, va, 0), 5) / np.maximum(ndimage.uniform_filter(m.astype(float), 5), 1e-6)
sd = ndimage.uniform_filter(np.where(m, vd, 0), 5) / np.maximum(ndimage.uniform_filter(m.astype(float), 5), 1e-6)
print(f'correlation asc vs dsc (100 m smoothed): {np.corrcoef(sa[m], sd[m])[0, 1]:.3f}')
for thr in (-20, -10):
    for n, x, y in (('asc', va, vd), ('dsc', vd, va)):
        s = m & (x < thr)
        if s.sum():
            print(f'  {n} pixels below {thr} mm/yr: {s.sum()} ({s.mean():.1%}); other orbit below {thr/2:.0f}: {(y[s] < thr/2).mean():.1%}, median there {np.median(y[s]):.1f}')
inc = np.array([np.nanmedian(A['incidence'][ma]), np.nanmedian(D['incidence'][md])])
az = np.array([np.nanmedian(A['azimuth'][ma]), np.nanmedian(D['azimuth'][md])])
print('incidence asc/dsc', inc.round(2), '| LOS azimuth asc/dsc', az.round(2))
dlos = np.stack([np.where(m, va, np.nan), np.where(m, vd, np.nan)])
dh, dv = asc_desc2horz_vert(dlos, inc, az, horz_az_angle=-90)   # -90: east-west (east positive)
print('vertical  p1/p5/p50/p95/p99: ' + ' / '.join(f'{x:.1f}' for x in np.nanpercentile(dv, [1, 5, 50, 95, 99])))
print('east-west p1/p5/p50/p95/p99: ' + ' / '.join(f'{x:.1f}' for x in np.nanpercentile(dh, [1, 5, 50, 95, 99])))
sub = m & (dv < -10)
lab, n = ndimage.label(sub); sizes = np.bincount(lab.ravel())[1:]
print(f'vertical below -10 mm/yr: {sub.sum()} px in {n} patches; patches >= 25 px (1 ha): {(sizes >= 25).sum()}; largest {sizes.max() if n else 0} px')
np.savez_compressed(f'results/{city}-decomp.npz', vert=dv.astype(np.float32), east=dh.astype(np.float32), los_asc=va.astype(np.float32), los_dsc=vd.astype(np.float32), mask=m)
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
fig, ax = plt.subplots(1, 4, figsize=(20, 5))
for a, (t, x) in zip(ax, (('asc LOS', np.where(m, va, np.nan)), ('dsc LOS', np.where(m, vd, np.nan)), ('vertical', dv), ('east-west', dh))):
    im = a.imshow(x, cmap='RdBu', vmin=-20, vmax=20); a.set_title(t); plt.colorbar(im, ax=a, shrink=.7)
plt.tight_layout(); plt.savefig(f'results/{city}-compare.png', dpi=80)
