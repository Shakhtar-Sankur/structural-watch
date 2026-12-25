"""Movement-over-time charts for every flagged stretch (moving >= 2 mm/yr unlike its ground, > 3 standard
errors). For each satellite direction available: median displacement of the structure's pixels and of the
ground 100-300 m around it, converted to vertical-equivalent (line of sight / cos incidence), plus their
difference. Writes results/charts/<city>-<n>.png and results/charts/<city>.json."""
import sys, json, os, warnings, numpy as np
warnings.filterwarnings('ignore')
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from shapely import wkt as W
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
R = 'results'; OUT = f'{R}/charts'; os.makedirs(OUT, exist_ok=True)
INK, MUTED, NAVY, AMBER, GREY = '#0F1B2D', '#5B6676', '#1F3A68', '#E0A526', '#9AA3AE'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 8.5, 'text.color': INK, 'axes.labelcolor': MUTED,
                     'xtick.color': MUTED, 'ytick.color': MUTED, 'axes.edgecolor': '#D5DAE1'})
for city in sys.argv[1:]:
    S = json.load(open(f'{R}/{city}-structures.json'))
    dirs = [d for d in ('asc', 'dsc') if os.path.exists(f'{R}/{city}-{d}/DONE')]
    data = {}
    for d in dirs:
        a = json.load(open(f'{R}/{city}-{d}/attrs.json')); F = np.load(f'{R}/{city}-{d}/fields.npz')
        z = np.load(f'{R}/{city}-{d}/ts_near_structures.npz'); H, Wd = (int(v) for v in z['shape'])
        full = np.full((z['ts_mm'].shape[0], H * Wd), np.nan, np.float32); full[:, z['idx']] = z['ts_mm']
        ok = (F['temporal_coherence'] >= 0.9).ravel()
        cosi = np.cos(np.deg2rad(F['incidence'].astype(float))).ravel()
        dates = [np.datetime64(f'{x[:4]}-{x[4:6]}-{x[6:]}') for x in json.load(open(f'{R}/{city}-{d}/dates.json'))]
        x0, y0, dx, dy = (float(a[k]) for k in ('X_FIRST', 'Y_FIRST', 'X_STEP', 'Y_STEP'))
        data[d] = (full, ok, cosi, dates, from_origin(x0, y0, dx, -dy), (H, Wd))
    flagged = [(o['name'] or o['cls'], x) for o in S['structures'] for x in o['stretches']
               if abs(x['diff']) >= 2 and abs(x['diff']) > 3 * max(x['se'], 0.3)]
    flagged.sort(key=lambda t: -abs(t[1]['diff']))
    meta = []
    for n, (name, x) in enumerate(flagged, 1):
        seg = W.loads(x['wkt'])
        fig, ax = plt.subplots(figsize=(7.2, 3.9), dpi=150)
        for d, (full, ok, cosi, dates, TR, shp) in data.items():
            m = lambda g: (~geometry_mask([g.__geo_interface__], shp, TR, all_touched=True)).ravel()
            dk = m(seg.buffer(15)) & ok; gr = m(seg.buffer(300).difference(seg.buffer(100))) & ok
            if dk.sum() < 3 or gr.sum() < 10: continue
            deck = np.nanmedian(full[:, dk] / cosi[dk], axis=1); grd = np.nanmedian(full[:, gr] / cosi[gr], axis=1)
            deck -= deck[0]; grd -= grd[0]
            ls = '-' if d == 'asc' or len(data) == 1 else '--'
            ax.plot(dates, deck, color=NAVY, lw=1.3, ls=ls, label=f'structure ({d})')
            ax.plot(dates, grd, color=GREY, lw=1.1, ls=ls, label=f'ground 100–300 m away ({d})')
            ax.plot(dates, deck - grd, color=AMBER, lw=1.6, ls=ls, label=f'difference ({d})')
        ax.axhline(0, color='#D5DAE1', lw=0.8)
        ax.set_ylabel('vertical movement since first image (mm)')
        ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax.legend(fontsize=7, frameon=False, ncol=3, loc='upper center', bbox_to_anchor=(0.5, -0.12))
        ax.set_title(f"{city.title()} · {name} · {x['lat']:.4f}°N {x['lon']:.4f}°E\n"
                     f"structure {x['deck']:+.1f} mm/yr, ground {x['ground']:+.1f} mm/yr, difference {x['diff']:+.1f} ± {x['se']:.1f} mm/yr",
                     fontsize=8.5, loc='left')
        for s in ('top', 'right'): ax.spines[s].set_visible(False)
        fig.text(0.01, 0.01, 'Sentinel-1 radar. Screening only, never a safety rating.', fontsize=6.5, color=MUTED)
        plt.tight_layout(rect=(0, 0.03, 1, 1)); f = f'{OUT}/{city}-{n:02d}.png'; plt.savefig(f, facecolor='white'); plt.close()
        meta.append(dict(n=n, name=name, lat=x['lat'], lon=x['lon'], deck=x['deck'], ground=x['ground'], diff=x['diff'], se=x['se'], chart=os.path.basename(f)))
    json.dump(meta, open(f'{OUT}/{city}.json', 'w'), indent=1)
    print(city, len(meta), 'charts')
