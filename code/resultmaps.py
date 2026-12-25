"""Draft result maps for the Strovia site: one per finished city.
Vertical ground motion (reliable pixels only), the mapped structures, and the stretches that move
differently from their ground. Screening only; never a safety rating."""
import sys, json, os, warnings, numpy as np
warnings.filterwarnings('ignore')
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from shapely import wkt as W
from shapely.ops import transform as T
from pyproj import Transformer

R = 'results'; OUT = 'results/maps'; os.makedirs(OUT, exist_ok=True)
INK, MUTED, AMBER = '#0F1B2D', '#5B6676', '#E0A526'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'text.color': INK, 'axes.labelcolor': MUTED,
                     'xtick.color': MUTED, 'ytick.color': MUTED})

def city_grid(city):
    both = all(os.path.exists(f'{R}/{city}-{d}/DONE') for d in ('asc', 'dsc'))
    one = 'asc' if os.path.exists(f'{R}/{city}-asc/DONE') else 'dsc'
    a = json.load(open(f'{R}/{city}-{one}/attrs.json'))
    if both:
        A = np.load(f'{R}/{city}-asc/fields.npz'); D = np.load(f'{R}/{city}-dsc/fields.npz'); dec = np.load(f'{R}/{city}-decomp.npz')
        V = dec['vert'].astype(float); ok = (A['temporal_coherence'] >= 0.9) & (D['temporal_coherence'] >= 0.9) & np.isfinite(V)
        label = 'Vertical ground motion, from both satellite directions'
    else:
        F = np.load(f'{R}/{city}-{one}/fields.npz')
        V = F['vel_mm_yr'].astype(float) / np.cos(np.deg2rad(F['incidence'].astype(float)))
        ok = (F['temporal_coherence'] >= 0.9) & np.isfinite(V) & (F['vel_mm_yr'] != 0); V = V - np.median(V[ok])
        label = 'Vertical ground motion, from one satellite direction (assumes no sideways motion)'
    x0, y0, dx, dy = (float(a[k]) for k in ('X_FIRST', 'Y_FIRST', 'X_STEP', 'Y_STEP'))
    H, Wd = V.shape
    ext = (x0, x0 + dx * Wd, y0 + dy * H, y0)
    return V, ok, ext, int(a['EPSG']), label

for city in sys.argv[1:]:
    V, ok, ext, epsg, label = city_grid(city)
    S = json.load(open(f'{R}/{city}-structures.json'))
    inv = {s['name'] + s['wkt'][:40]: s for s in json.load(open('inventory.json'))[city]}
    fig, ax = plt.subplots(figsize=(7.2, 6.6), dpi=150)
    img = np.where(ok, np.clip(V, -15, 15), np.nan)
    im = ax.imshow(img, extent=ext, cmap='RdBu', norm=TwoSlopeNorm(0, -15, 15), interpolation='nearest')
    for s in json.load(open('inventory.json'))[city]:
        g = W.loads(s['wkt'])
        if s['epsg'] != epsg: g = T(Transformer.from_crs(s['epsg'], epsg, always_xy=True).transform, g)
        for L in (g.geoms if g.geom_type.startswith('Multi') else [g]):
            xs, ys = L.xy; ax.plot(xs, ys, color=INK, lw=0.9, alpha=0.75)
    nflag = 0
    for o in S['structures']:
        for x in o['stretches']:
            if abs(x['diff']) >= 2 and abs(x['diff']) > 3 * max(x['se'], 0.3):
                ax.scatter(x['x'], x['y'], s=46, facecolor='none', edgecolor=AMBER, lw=1.8, zorder=5); nflag += 1
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values(): sp.set_color('#D5DAE1')
    # 2 km scale bar
    sx, sy = ext[0] + 0.05 * (ext[1] - ext[0]), ext[2] + 0.05 * (ext[3] - ext[2])
    ax.plot([sx, sx + 2000], [sy, sy], color=INK, lw=2.5); ax.text(sx + 1000, sy + 0.015 * (ext[3] - ext[2]), '2 km', ha='center', fontsize=8)
    cb = fig.colorbar(im, ax=ax, shrink=0.7, pad=0.02); cb.set_label('mm per year (blue rising, red sinking)')
    cb.outline.set_edgecolor('#D5DAE1')
    ax.set_title(f'{city.title()}: {label}\nLines: mapped bridges, flyovers and metro lines.  Rings: stretches moving 2 mm/yr or more unlike their ground ({nflag})',
                 fontsize=8.5, loc='left', color=INK)
    fig.text(0.01, 0.01, 'Sentinel-1 radar, 2021–2026. Screening results only, never a safety rating. Pixels shown only where the signal is reliable.', fontsize=7, color=MUTED)
    plt.tight_layout(rect=(0, 0.02, 1, 1)); plt.savefig(f'{OUT}/{city}.png', facecolor='white'); plt.close()
    print(city, 'map written,', nflag, 'flagged stretches')
