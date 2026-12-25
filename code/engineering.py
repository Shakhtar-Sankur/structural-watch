"""Engineering screening layer for one city: how each mapped structure moves compared with the ground
around it, using only the most reliable radar pixels.

Pixel selection (tighter than the processing step):
  - temporal coherence >= 0.9 in every direction used
  - two-direction cities: the vertical from the ascending/descending decomposition, and the two directions
    must agree in sign wherever either moves faster than 2 mm/yr (sign agreement)
  - one-direction cities: line-of-sight converted to vertical assuming no sideways motion
  - water and vegetation drop out through the coherence threshold

Each structure is cut into stretches of about 500 m. For every stretch:
  deck   = median vertical rate of reliable pixels within 15 m of the structure line
  ground = median vertical rate of reliable pixels 100-300 m away
  diff   = deck - ground (mm/yr), with a standard error from the median absolute deviation
Along a structure, the change in deck rate between neighbouring stretches divided by their spacing gives an
angular-distortion rate, compared with the AASHTO deemed-to-satisfy limit for multi-span continuous bridges
(0.004) as "years to reach the limit at this rate". This is screening only, never a safety rating.

Writes results/<city>-structures.json and prints a summary.
"""
import sys, json, os, warnings, numpy as np
warnings.filterwarnings('ignore', category=DeprecationWarning)
from shapely import wkt as W
from shapely.ops import substring, transform as T
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.transform import from_origin

city = sys.argv[1]
TC = 0.9
R = 'results'
both = all(os.path.exists(f'{R}/{city}-{d}/DONE') for d in ('asc', 'dsc'))
one = next((d for d in ('asc', 'dsc') if os.path.exists(f'{R}/{city}-{d}/DONE')), None)
if one is None: sys.exit(f'{city}: no finished strip')
attrs = json.load(open(f'{R}/{city}-{one}/attrs.json'))
x0, y0, dx, dy = (float(attrs[k]) for k in ('X_FIRST', 'Y_FIRST', 'X_STEP', 'Y_STEP'))
epsg = int(attrs['EPSG'])

if both:
    A = np.load(f'{R}/{city}-asc/fields.npz'); D = np.load(f'{R}/{city}-dsc/fields.npz')
    dec = np.load(f'{R}/{city}-decomp.npz')
    V = dec['vert'].astype(float); va, vd = dec['los_asc'], dec['los_dsc']
    ok = (A['temporal_coherence'] >= TC) & (D['temporal_coherence'] >= TC) & np.isfinite(V)
    fast = (np.abs(va) > 2) | (np.abs(vd) > 2)
    ok &= ~fast | (np.sign(va) == np.sign(vd))
    mode = 'two directions (vertical from ascending + descending)'
else:
    F = np.load(f'{R}/{city}-{one}/fields.npz')
    V = F['vel_mm_yr'].astype(float) / np.cos(np.deg2rad(F['incidence'].astype(float)))
    ok = (F['temporal_coherence'] >= TC) & np.isfinite(V) & (F['vel_mm_yr'] != 0)
    V = V - np.median(V[ok])
    mode = f'one direction ({one}), vertical assuming no sideways motion'
H, Wd = V.shape
TR = from_origin(x0, y0, dx, -dy)
print(f'{city}: {mode}; reliable pixels {ok.mean():.1%} of {ok.size}')

inv = json.load(open('inventory.json'))[city]
def mask(g): return ~geometry_mask([g.__geo_interface__], (H, Wd), TR, all_touched=True)
def stat(sel):
    v = V[sel & ok]
    if v.size == 0: return None, 0, None
    med = float(np.median(v)); mad = float(np.median(np.abs(v - med))) * 1.4826
    return med, int(v.size), mad / np.sqrt(v.size) if v.size > 1 else None

out = []
for s in inv:
    g = W.loads(s['wkt'])
    if s['epsg'] != epsg:
        tr = Transformer.from_crs(s['epsg'], epsg, always_xy=True); g = T(tr.transform, g)
    lines = list(g.geoms) if g.geom_type.startswith('Multi') else [g]
    stretches = []
    for L in lines:
        n = max(1, int(round(L.length / 500)))
        for i in range(n):
            seg = substring(L, i * L.length / n, (i + 1) * L.length / n)
            if seg.length < 80: continue
            dm = mask(seg.buffer(15)); rm = mask(seg.buffer(300).difference(seg.buffer(100)))
            cover = (dm & ok).sum() / max(dm.sum(), 1)
            deck, nd, sd = stat(dm); ground, ng, sg = stat(rm)
            if deck is None or ground is None or nd < 3 or ng < 10 or cover < 0.3: continue
            se = float(np.hypot(sd or 0, sg or 0))
            c = seg.centroid
            stretches.append(dict(wkt=seg.simplify(5).wkt, x=round(c.x), y=round(c.y), len=round(seg.length), deck=round(deck, 2), ground=round(ground, 2),
                                  diff=round(deck - ground, 2), se=round(se, 2), px=nd, cover=round(float(cover), 2)))
    # dual carriageways and overlapping ways give near-identical stretches: keep the one with most pixels
    keep = []
    for x in sorted(stretches, key=lambda x: -x['px']):
        if all(np.hypot(x['x'] - k['x'], x['y'] - k['y']) > 60 for k in keep): keep.append(x)
    stretches = [x for x in stretches if x in keep]
    # angular-distortion rate between neighbouring stretches (same line order)
    ad = []
    for a, b in zip(stretches, stretches[1:]):
        dist = float(np.hypot(a['x'] - b['x'], a['y'] - b['y']))
        if 200 < dist < 900: ad.append(abs(a['deck'] - b['deck']) / 1000 / dist)   # per year
    adr = max(ad) if ad else None
    out.append(dict(name=s['name'], cls=s['cls'], rail=s['rail'], length_m=s['length_m'], stretches=stretches,
                    max_abs_diff=max((abs(x['diff']) for x in stretches), default=None),
                    angular_distortion_per_yr=adr,
                    years_to_aashto_0_004=(round(0.004 / adr) if adr else None)))

back = Transformer.from_crs(epsg, 4326, always_xy=True)
for o in out:
    for x in o['stretches']:
        x['lon'], x['lat'] = (round(v, 5) for v in back.transform(x['x'], x['y']))
json.dump(dict(city=city, mode=mode, coherence_min=TC, reliable_fraction=round(float(ok.mean()), 3), structures=out),
          open(f'{R}/{city}-structures.json', 'w'), indent=1)

seen = [o for o in out if o['stretches']]
allst = [x for o in seen for x in o['stretches']]
print(f'structures with readings: {len(seen)} of {len(out)}; stretches: {len(allst)}')
if allst:
    d = np.array([x['diff'] for x in allst])
    print('deck minus ground (mm/yr) p1/p5/p50/p95/p99:', np.percentile(d, [1, 5, 50, 95, 99]).round(2))
    flag = [(o['name'] or o['cls'], x) for o in seen for x in o['stretches'] if abs(x['diff']) >= 2 and abs(x['diff']) > 3 * max(x['se'], 0.3)]
    print(f'stretches moving >= 2 mm/yr differently from their ground (and > 3 standard errors): {len(flag)}')
    for nm, x in sorted(flag, key=lambda t: t[1]['diff'])[:10]:
        print(f"   {nm[:40]:40s} diff {x['diff']:+.1f} ±{x['se']:.1f}  deck {x['deck']:+.1f} ground {x['ground']:+.1f}  px {x['px']}  {x['lat']},{x['lon']}")
    sink = [(o['name'] or o['cls'], x) for o in seen for x in o['stretches'] if x['ground'] <= -5]
    print(f'stretches on ground sinking faster than 5 mm/yr: {len(sink)}')
    for nm, x in sorted(sink, key=lambda t: t[1]['ground'])[:6]:
        print(f"   {nm[:40]:40s} ground {x['ground']:+.1f} deck {x['deck']:+.1f}  {x['lat']},{x['lon']}")
    yrs = sorted((o['years_to_aashto_0_004'], o['name'] or o['cls']) for o in seen if o['years_to_aashto_0_004'])
    if yrs: print('shortest years to the AASHTO 0.004 angular-distortion limit at current rates:', yrs[:5])
