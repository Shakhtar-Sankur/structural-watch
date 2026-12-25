"""NASA OPERA DISP-S1 over a Structural Watch window (usage: opera_city.py <city> <frame> <epsg>), same geometry as our strip,
read remotely (only the window's chunks), stitched across reference-date changes into one 2021-2026 series,
then a per-pixel line-of-sight rate (offset + rate + annual cycle).  Output: results/opera_<city>.npz"""
import json, re, time, sys, numpy as np, fsspec, h5py
from pyproj import Transformer
CITY, FRAME, EPSG = sys.argv[1], sys.argv[2], int(sys.argv[3])
P = json.load(open(f'../opera_{CITY}.json'))[FRAME]
best = {}
for name, url in P:
    m = re.search(r'_(\d{8}T\d{6})Z_(\d{8}T\d{6})Z_v1\.0_(\d{8}T\d{6})Z', name)
    k = (m.group(1)[:8], m.group(2)[:8])
    if k not in best or m.group(3) > best[k][0]: best[k] = (m.group(3), url)
pairs = sorted(best.items(), key=lambda kv: (kv[0][1], kv[0][0]))
print(len(P), 'products,', len(pairs), 'unique reference/secondary pairs', flush=True)
W = json.load(open('cities.json'))[CITY]['window']
tr = Transformer.from_crs(4326, EPSG, always_xy=True)
xs, ys = zip(*[tr.transform(x, y) for x in (W[0], W[2]) for y in (W[1], W[3])])
fs = fsspec.filesystem('https', client_kwargs={'trust_env': True}, headers={'User-Agent': 'research-list-builder/1.0'})
win = None; D = {}; Q = []
for i, ((r, s), (_, url)) in enumerate(pairs):
    for attempt in range(3):
        try:
            with fs.open(url, block_size=2**20, cache_type='blockcache') as f, h5py.File(f, 'r') as h:
                if win is None:
                    x = h['x'][:]; y = h['y'][:]
                    c0, c1 = np.searchsorted(x, min(xs)), np.searchsorted(x, max(xs))
                    r0, r1 = np.searchsorted(-y, -max(ys)), np.searchsorted(-y, -min(ys))
                    win = (r0, r1, c0, c1); X, Y = x[c0:c1], y[r0:r1]
                    units = h['displacement'].attrs.get('units', b'')
                r0, r1, c0, c1 = win
                d = h['displacement'][r0:r1, c0:c1].astype(np.float32)
                m = h['recommended_mask'][r0:r1, c0:c1]; q = h['temporal_coherence'][r0:r1, c0:c1]
            break
        except Exception as e:
            print('retry', i, repr(e)[:120], flush=True); time.sleep(10)
    else:
        print('skip', r, s, flush=True); continue
    d[m == 0] = np.nan
    D[(r, s)] = d; Q.append(q)
    if i % 10 == 0: print(i, r, s, f'{np.isfinite(d).mean():.2f} valid', flush=True)
# stitch: cumulative displacement at each secondary date, relative to the first reference date
cum = {}
first = pairs[0][0][0]; cum[first] = np.zeros_like(next(iter(D.values())))
for (r, s), d in sorted(D.items(), key=lambda kv: (kv[0][1], kv[0][0])):
    if r not in cum:
        # reference date not yet known: use the latest earlier secondary date
        prev = max((t for t in cum if t <= r), default=None)
        if prev is None: continue
        cum[r] = cum[prev]
    cum[s] = cum[r] + d
dates = sorted(t for t in cum if t >= '20210701')
T = np.array([np.datetime64(f'{t[:4]}-{t[4:6]}-{t[6:]}').astype('datetime64[D]').astype(float) / 365.25 + 1970 for t in dates])
S = np.stack([cum[t] for t in dates])
t = T - T[0]; A = np.c_[np.ones_like(t), t, np.sin(2*np.pi*t), np.cos(2*np.pi*t)]
flat = S.reshape(len(t), -1); ok = np.isfinite(flat).sum(0) >= 0.7 * len(t)
vel = np.full(flat.shape[1], np.nan, np.float32)
for j in np.flatnonzero(ok):
    v = np.isfinite(flat[:, j]); c, *_ = np.linalg.lstsq(A[v], flat[v, j], rcond=None); vel[j] = c[1]
vel = vel.reshape(S.shape[1:]) * 1000
np.savez_compressed(f'opera_{CITY}_ts.npz', S=S.astype(np.float32), T=T, vel_mm_yr=vel, x=X, y=Y, epsg=EPSG, dates=np.array(dates),
                    mean_temporal_coherence=np.nanmean(np.stack(Q), 0).astype(np.float32), units=str(units))
print('done', len(dates), 'dates', T[0], T[-1], 'valid rate pixels', int(np.isfinite(vel).sum()), 'median', float(np.nanmedian(vel)), 'units', units, flush=True)
