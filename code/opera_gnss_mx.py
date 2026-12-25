"""Check NASA OPERA's Houston rates (results/opera_mexicocity.npz) against every GNSS station in the window.
GNSS east/north/up rates (offset + rate + annual cycle, same period as the OPERA series) are projected into
OPERA's line of sight with its own east/north/up look vector (refs/opera_F10860_los_enu_mexicocity.tif),
so the comparison is like for like. OPERA rates are relative, so one common offset is removed.
Writes results/opera_gnss_mexicocity.json"""
import json, numpy as np
from osgeo import gdal
from pyproj import Transformer
O = np.load('results/opera_mexicocity.npz'); V = O['vel_mm_yr']; X, Y = O['x'], O['y']
d = [str(t) for t in O['dates']]
yr = lambda t: 1970 + np.datetime64(f'{t[:4]}-{t[4:6]}-{t[6:]}').astype('datetime64[D]').astype(float) / 365.25
y0, y1 = yr(d[0]), yr(d[-1])
L = gdal.Open('refs/opera_F10860_los_enu_mexicocity.tif'); los = [L.GetRasterBand(i + 1).ReadAsArray() for i in range(3)]
gt = L.GetGeoTransform()
LL = {}
for l in open('refs/ngl_llh.txt'):
    p = l.split()
    try: LL[p[0]] = (float(p[1]), ((float(p[2]) + 180) % 360) - 180)
    except (IndexError, ValueError): pass
W = json.load(open('cities.json'))['mexicocity']['window']
tr = Transformer.from_crs(4326, 32614, always_xy=True)
XX, YY = np.meshgrid(X, Y)
rows = []
for k, (la, lo) in LL.items():
    if not (W[0] <= lo <= W[2] and W[1] <= la <= W[3]): continue
    try: G = np.loadtxt(f'refs/{k}.tenv3', skiprows=1, usecols=(2, 8, 10, 12))
    except OSError: continue
    G = G[(G[:, 0] >= y0) & (G[:, 0] <= y1)]
    if len(G) < 300 or G[-1, 0] - G[0, 0] < 1.5:
        rows.append(dict(station=k, used=False, why=f'{len(G)} days in the OPERA period')); continue
    t = G[:, 0] - y0; A = np.c_[np.ones_like(t), t, np.sin(2*np.pi*t), np.cos(2*np.pi*t)]
    enu = [np.linalg.lstsq(A, G[:, i] * 1000, rcond=None)[0][1] for i in (1, 2, 3)]
    x, y = tr.transform(lo, la)
    ci, ri = int((x - gt[0]) / gt[1]), int((y - gt[3]) / gt[5])
    e, n, u = (float(b[ri, ci]) for b in los)
    g_los = e * enu[0] + n * enu[1] + u * enu[2]
    near = (np.hypot(XX - x, YY - y) <= 150) & np.isfinite(V)
    if near.sum() < 3:
        rows.append(dict(station=k, used=False, why=f'{int(near.sum())} OPERA pixels within 150 m')); continue
    rows.append(dict(station=k, used=True, gnss_days=int(len(G)), gnss_enu_mm_yr=[round(float(v), 2) for v in enu],
                     gnss_los_mm_yr=round(float(g_los), 2), opera_los_mm_yr=round(float(np.median(V[near])), 2), opera_pixels=int(near.sum())))
U = [r for r in rows if r['used']]
out = dict(product='NASA OPERA DISP-S1 frame F10860', period=[round(y0, 2), round(y1, 2)], stations=rows)
if len(U) >= 2:
    g = np.array([r['gnss_los_mm_yr'] for r in U]); o = np.array([r['opera_los_mm_yr'] for r in U])
    off = float(np.median(o - g)); dd = o - off - g
    out.update(n=len(U), offset_mm_yr=round(off, 2), rmse_mm_yr=round(float(np.sqrt(np.mean(dd**2))), 2),
               mae_mm_yr=round(float(np.mean(np.abs(dd))), 2), corr=round(float(np.corrcoef(g, o)[0, 1]), 3) if len(U) >= 3 else None)
    for r, x in zip(U, dd): r['difference_mm_yr'] = round(float(x), 2)
json.dump(out, open('results/opera_gnss_mexicocity.json', 'w'), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != 'stations'}))
for r in rows: print(' ', r)
