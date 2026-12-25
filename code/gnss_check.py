"""Compare radar results with a long-record GNSS station: seasonal (annual) amplitude and phase of vertical
motion, and the vertical rate relative to the city's median ground. Usage: gnss_check.py <strip> <STATION>"""
import sys, json, numpy as np
from pyproj import Transformer
strip, st = sys.argv[1], sys.argv[2]
R = f'results/{strip}'
a = json.load(open(f'{R}/attrs.json')); dates = json.load(open(f'{R}/dates.json'))
F = np.load(f'{R}/fields.npz')
d0 = np.datetime64(f'{dates[0][:4]}-{dates[0][4:6]}-{dates[0][6:]}'); d1 = np.datetime64(f'{dates[-1][:4]}-{dates[-1][4:6]}-{dates[-1][6:]}')
yr0 = 1970 + d0.astype('datetime64[D]').astype(float) / 365.25; yr1 = 1970 + d1.astype('datetime64[D]').astype(float) / 365.25
# GNSS: decimal year (col 3), up metres (col 13)
G = np.loadtxt(f'refs/{st}.tenv3', skiprows=1, usecols=(2, 12))
G = G[(G[:, 0] >= yr0) & (G[:, 0] <= yr1)]
t = G[:, 0] - yr0; u = G[:, 1] * 1000
A = np.c_[np.ones_like(t), t, np.sin(2 * np.pi * t), np.cos(2 * np.pi * t)]
c, *_ = np.linalg.lstsq(A, u, rcond=None); res = u - A @ c
g_rate, g_amp, g_ph = c[1], np.hypot(c[2], c[3]), np.arctan2(c[3], c[2])
# radar at the station: reliable pixels within 150 m
lat, lon = [l for l in open('refs/ngl_llh.txt') if l.startswith(st + ' ')][0].split()[1:3]
lat, lon = float(lat), float(lon) % 360; lon = lon - 360 if lon > 180 else lon
x, y = Transformer.from_crs(4326, int(a['EPSG']), always_xy=True).transform(lon, lat)
x0, y0, dx, dy = (float(a[k]) for k in ('X_FIRST', 'Y_FIRST', 'X_STEP', 'Y_STEP'))
H, W = F['vel_mm_yr'].shape
jj, ii = np.meshgrid(np.arange(W), np.arange(H))
dist = np.hypot(x0 + dx * (jj + .5) - x, y0 + dy * (ii + .5) - y)
inc = np.deg2rad(F['incidence'].astype(float)); ok = F['temporal_coherence'] >= 0.7
near = (dist <= 150) & ok
cosi = np.cos(inc)
v_all = F['vel_mm_yr'] / cosi
amp = F['annual_amp_mm'] / cosi; ph = F['annual_phase']
r_rate = np.median(v_all[near]) - np.median(v_all[ok])
r_amp = np.median(amp[near]); r_ph = np.angle(np.mean(np.exp(1j * ph[near])))
dph = (np.degrees(r_ph - g_ph) + 180) % 360 - 180
print(f'{st} vs {strip}: GNSS days used {len(t)} ({yr0:.2f}–{yr1:.2f}); radar pixels within 150 m: {int(near.sum())}')
print(f'  annual vertical amplitude: GNSS {g_amp:.1f} mm, radar {r_amp:.1f} mm; phase difference {dph:+.0f} deg ({dph/360*365:+.0f} days)')
print(f'  vertical rate: GNSS {g_rate:+.1f} mm/yr (absolute, ITRF); radar {r_rate:+.1f} mm/yr relative to the city median')
print(f'  GNSS daily scatter after fit: {res.std():.1f} mm')
