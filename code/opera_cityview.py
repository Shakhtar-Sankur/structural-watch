"""Map and per-structure figures from NASA OPERA DISP-S1 for one city (validation reference, not our product)."""
import sys, json, numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from shapely import wkt
from shapely.ops import transform
from pyproj import Transformer
city = sys.argv[1]; disp = sys.argv[2] if len(sys.argv) > 2 else city.title()
d = np.load(f'results/opera_{city}.npz'); V = d['vel_mm_yr']; C = d['mean_temporal_coherence']
x, y, epsg = d['x'], d['y'], int(d['epsg'])
inv = json.load(open('inventory.json'))[city]
dx, dy = x[1] - x[0], y[1] - y[0]
rows = []
for s in inv:
    g = wkt.loads(s['wkt'])
    if int(s['epsg']) != epsg:
        t = Transformer.from_crs(int(s['epsg']), epsg, always_xy=True).transform; g = transform(t, g)
    L = g.length; n = max(2, int(L // 20))
    pts = [g.interpolate(i / (n - 1), normalized=True) for i in range(n)]
    vals = []
    for p in pts:
        j = int(round((p.x - x[0]) / dx)); i = int(round((p.y - y[0]) / dy))
        if 0 <= i < V.shape[0] and 0 <= j < V.shape[1] and np.isfinite(V[i, j]) and C[i, j] >= 0.5:
            vals.append(float(V[i, j]))
    if vals:
        rows.append(dict(name=s.get('name') or '(unnamed)', rail=bool(s.get('rail')), length_m=round(s['length_m']),
                         n=len(vals), median_los_mm_yr=round(float(np.median(vals)), 1),
                         min_los_mm_yr=round(float(np.min(vals)), 1),
                         spread_mm_yr=round(float(np.percentile(vals, 95) - np.percentile(vals, 5)), 1)))
rows.sort(key=lambda r: r['median_los_mm_yr'])
valid = np.isfinite(V) & (C >= 0.5)
summ = dict(product=f'NASA OPERA DISP-S1 ({city})', dates=[str(d['dates'][0]), str(d['dates'][-1])], n_dates=int(len(d['dates'])),
            valid_pixels=int(valid.sum()), structures_inventory=len(inv), structures_measured=len(rows),
            city_median_los_mm_yr=round(float(np.nanmedian(V[valid])), 1),
            city_p5_los_mm_yr=round(float(np.nanpercentile(V[valid], 5)), 1),
            note='Line-of-sight velocity relative to OPERA\'s reference; negative = moving away from the satellite (mostly sinking). Pixels with mean temporal coherence >= 0.5. Validation reference only; not a product of this project and not a safety rating.',
            structures=rows)
json.dump(summ, open(f'results/opera_{city}_structures.json', 'w'), indent=1)
fig, ax = plt.subplots(figsize=(8, 7.2), dpi=150)
lim = float(np.nanpercentile(np.abs(V[valid]), 98))
im = ax.imshow(np.where(valid, V, np.nan), extent=[x[0], x[-1], y[-1], y[0]] if dy < 0 else [x[0], x[-1], y[0], y[-1]],
               origin='upper' if dy < 0 else 'lower', cmap='RdBu', vmin=-lim, vmax=lim)
for s in inv:
    g = wkt.loads(s['wkt'])
    for part in getattr(g, 'geoms', [g]):
        xs, ys = part.xy; ax.plot(xs, ys, color='k', lw=0.6, alpha=.8)
ax.set_xticks([]); ax.set_yticks([])
ax.set_title(f'{disp}: ground motion from NASA OPERA DISP-S1, {d["dates"][0][:4]}–{d["dates"][-1][:4]}\n{len(inv)} bridges and flyovers (black)', fontsize=10)
cb = fig.colorbar(im, ax=ax, shrink=.75); cb.set_label('line-of-sight velocity, mm/yr (blue = toward satellite, red = away)')
fig.tight_layout(); fig.savefig(f'results/opera_{city}_map.png'); print(json.dumps({k: v for k, v in summ.items() if k != 'structures'}, indent=1)); print(rows[:5])
