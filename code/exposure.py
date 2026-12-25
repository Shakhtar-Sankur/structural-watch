"""Buildings on sinking ground: for each finished city, how many building footprints (Overture Maps) sit on
reliable radar pixels sinking faster than 5 / 10 / 20 mm per year. Uses the same vertical field and
coherence >= 0.9 selection as engineering.py. Screening only."""
import sys, json, os, warnings, numpy as np
warnings.filterwarnings('ignore')
from pyproj import Transformer
from scipy import ndimage
sys.argv += []
R = 'results'
out = {}
for city in sys.argv[1:]:
    both = all(os.path.exists(f'{R}/{city}-{d}/DONE') for d in ('asc', 'dsc'))
    one = 'asc' if os.path.exists(f'{R}/{city}-asc/DONE') else 'dsc'
    a = json.load(open(f'{R}/{city}-{one}/attrs.json'))
    if both:
        A = np.load(f'{R}/{city}-asc/fields.npz'); D = np.load(f'{R}/{city}-dsc/fields.npz'); dec = np.load(f'{R}/{city}-decomp.npz')
        V = dec['vert'].astype(float); ok = (A['temporal_coherence'] >= 0.9) & (D['temporal_coherence'] >= 0.9) & np.isfinite(V)
    else:
        F = np.load(f'{R}/{city}-{one}/fields.npz')
        V = F['vel_mm_yr'].astype(float) / np.cos(np.deg2rad(F['incidence'].astype(float)))
        ok = (F['temporal_coherence'] >= 0.9) & np.isfinite(V) & (F['vel_mm_yr'] != 0); V = V - np.median(V[ok])
    # 3x3 median of reliable pixels so one noisy pixel does not decide a building
    Vm = ndimage.generic_filter(np.where(ok, V, np.nan), np.nanmedian, size=3, mode='constant', cval=np.nan)
    x0, y0, dx, dy = (float(a[k]) for k in ('X_FIRST', 'Y_FIRST', 'X_STEP', 'Y_STEP'))
    Bd = np.load(f'osm/{city}_buildings.npz')
    x, y = Transformer.from_crs(4326, int(a['EPSG']), always_xy=True).transform(Bd['lon'], Bd['lat'])
    j = ((x - x0) / dx).astype(int); i = ((y - y0) / dy).astype(int)
    inside = (i >= 0) & (i < V.shape[0]) & (j >= 0) & (j < V.shape[1])
    v = np.full(len(x), np.nan); v[inside] = Vm[i[inside], j[inside]]
    read = np.isfinite(v)
    r = dict(buildings=int(inside.sum()), with_reading=int(read.sum()),
             sinking_gt5=int((v < -5).sum()), sinking_gt10=int((v < -10).sum()), sinking_gt20=int((v < -20).sum()),
             median_rate=round(float(np.nanmedian(v)), 2))
    out[city] = r
    print(f"{city:12s} buildings {r['buildings']:7d}  with a reliable reading {r['with_reading']:7d} ({r['with_reading']/max(r['buildings'],1):.0%})"
          f"  on ground sinking >5 mm/yr {r['sinking_gt5']:6d}  >10 {r['sinking_gt10']:5d}  >20 {r['sinking_gt20']:5d}")
    np.savez_compressed(f'{R}/{city}-buildings-rate.npz', lon=Bd['lon'][inside], lat=Bd['lat'][inside], rate=v[inside])
json.dump(out, open(f'{R}/exposure.json', 'w'), indent=1)
