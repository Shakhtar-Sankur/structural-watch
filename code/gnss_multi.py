"""Accuracy check of a radar strip against every public GNSS station inside its window (Nevada Geodetic
Laboratory daily solutions, refs/<STATION>.tenv3). For each station with at least 1.5 years inside the radar
period: GNSS vertical rate (offset + rate + annual cycle fit) against the radar vertical rate (median of reliable
pixels within 150 m; line of sight divided by cos(incidence), which assumes no sideways motion). Radar rates are
relative, so one common offset (the median difference) is removed before the errors are computed.
Usage: gnss_multi.py <strip> [STATION ...]   (no stations: every station in the window that has a file)
Writes results/gnss_multi_<strip>.json"""
import sys, os, json, numpy as np
from pyproj import Transformer
strip = sys.argv[1]; R = f'results/{strip}'; city = strip.split('-')[0]
a = json.load(open(f'{R}/attrs.json')); dates = json.load(open(f'{R}/dates.json')); F = np.load(f'{R}/fields.npz')
yr = lambda d: 1970 + np.datetime64(f'{d[:4]}-{d[4:6]}-{d[6:]}').astype('datetime64[D]').astype(float) / 365.25
yr0, yr1 = yr(dates[0]), yr(dates[-1])
LL = {}
for l in open('refs/ngl_llh.txt'):
    p = l.split()
    try: LL[p[0]] = (float(p[1]), ((float(p[2]) + 180) % 360) - 180)
    except (IndexError, ValueError): pass
w, s, e, n = json.load(open('cities.json'))[city]['window']
st = sys.argv[2:] or [k for k, (la, lo) in LL.items() if w <= lo <= e and s <= la <= n and os.path.exists(f'refs/{k}.tenv3')]
tr = Transformer.from_crs(4326, int(a['EPSG']), always_xy=True)
x0, y0, dx, dy = (float(a[k]) for k in ('X_FIRST', 'Y_FIRST', 'X_STEP', 'Y_STEP'))
H, W = F['vel_mm_yr'].shape; jj, ii = np.meshgrid(np.arange(W), np.arange(H))
X = x0 + dx * (jj + .5); Y = y0 + dy * (ii + .5)
ok = F['temporal_coherence'] >= 0.7; vv = F['vel_mm_yr'] / np.cos(np.deg2rad(F['incidence'].astype(float)))
rows = []
for k in st:
    G = np.loadtxt(f'refs/{k}.tenv3', skiprows=1, usecols=(2, 12)); G = G[(G[:, 0] >= yr0) & (G[:, 0] <= yr1)]
    if len(G) < 300 or G[-1, 0] - G[0, 0] < 1.5:
        rows.append(dict(station=k, used=False, why=f'only {len(G)} days in the radar period')); continue
    t = G[:, 0] - yr0; u = G[:, 1] * 1000
    A = np.c_[np.ones_like(t), t, np.sin(2 * np.pi * t), np.cos(2 * np.pi * t)]
    c, *_ = np.linalg.lstsq(A, u, rcond=None)
    sig = np.sqrt(np.sum((u - A @ c) ** 2) / (len(u) - 4) * np.linalg.inv(A.T @ A)[1, 1])
    x, y = tr.transform(LL[k][1], LL[k][0]); near = (np.hypot(X - x, Y - y) <= 150) & ok
    if near.sum() < 3:
        rows.append(dict(station=k, used=False, why=f'{int(near.sum())} reliable radar pixels within 150 m')); continue
    rows.append(dict(station=k, used=True, gnss_days=int(len(G)), gnss_years=round(float(G[-1, 0] - G[0, 0]), 1),
                     gnss_up_mm_yr=round(float(c[1]), 2), gnss_sigma=round(float(sig), 2), radar_pixels=int(near.sum()),
                     radar_up_mm_yr=round(float(np.median(vv[near])), 2)))
U = [r for r in rows if r['used']]
out = dict(strip=strip, period=[round(yr0, 2), round(yr1, 2)], stations=rows)
if len(U) >= 2:
    g = np.array([r['gnss_up_mm_yr'] for r in U]); r_ = np.array([r['radar_up_mm_yr'] for r in U])
    off = float(np.median(r_ - g)); d = r_ - off - g
    out.update(n=len(U), offset_mm_yr=round(off, 2), rmse_mm_yr=round(float(np.sqrt(np.mean(d ** 2))), 2),
               mae_mm_yr=round(float(np.mean(np.abs(d))), 2), max_abs_mm_yr=round(float(np.max(np.abs(d))), 2),
               corr=round(float(np.corrcoef(g, r_)[0, 1]), 3) if len(U) >= 3 and g.std() > 0 else None)
    for r, di in zip(U, d): r['difference_mm_yr'] = round(float(di), 2)
json.dump(out, open(f'results/gnss_multi_{strip}.json', 'w'), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != 'stations'}))
for r in rows: print(' ', r)
