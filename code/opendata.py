"""Open data per finished city: vertical-rate GeoTIFF (reliable pixels, coherence >= 0.9), a coherence
GeoTIFF, structure stretches as CSV and GeoJSON, and a README with licence and caveats.
Writes opendata/<city>/ and opendata/<city>.zip."""
import sys, json, os, csv, zipfile, warnings, numpy as np
warnings.filterwarnings('ignore')
import rasterio
from rasterio.transform import from_origin
from shapely import wkt as W
from shapely.ops import transform as T
from pyproj import Transformer
R = 'results'
for city in sys.argv[1:]:
    d = f'opendata/{city}'; os.makedirs(d, exist_ok=True)
    both = all(os.path.exists(f'{R}/{city}-{x}/DONE') for x in ('asc', 'dsc'))
    one = 'asc' if os.path.exists(f'{R}/{city}-asc/DONE') else 'dsc'
    a = json.load(open(f'{R}/{city}-{one}/attrs.json'))
    if both:
        A = np.load(f'{R}/{city}-asc/fields.npz'); D = np.load(f'{R}/{city}-dsc/fields.npz'); dec = np.load(f'{R}/{city}-decomp.npz')
        V = dec['vert'].astype(np.float32); E = dec['east'].astype(np.float32)
        coh = np.minimum(A['temporal_coherence'], D['temporal_coherence']).astype(np.float32)
    else:
        F = np.load(f'{R}/{city}-{one}/fields.npz')
        V = (F['vel_mm_yr'] / np.cos(np.deg2rad(F['incidence']))).astype(np.float32); E = None
        coh = F['temporal_coherence'].astype(np.float32); V = V - np.median(V[coh >= 0.9])
    ok = (coh >= 0.9) & np.isfinite(V)
    prof = dict(driver='GTiff', height=V.shape[0], width=V.shape[1], count=1, dtype='float32', nodata=np.nan, compress='deflate',
                crs=f"EPSG:{a['EPSG']}", transform=from_origin(float(a['X_FIRST']), float(a['Y_FIRST']), float(a['X_STEP']), -float(a['Y_STEP'])))
    with rasterio.open(f'{d}/{city}_vertical_mm_per_year.tif', 'w', **prof) as o: o.write(np.where(ok, V, np.nan), 1)
    with rasterio.open(f'{d}/{city}_temporal_coherence.tif', 'w', **prof) as o: o.write(coh, 1)
    if E is not None:
        with rasterio.open(f'{d}/{city}_east_west_mm_per_year.tif', 'w', **prof) as o: o.write(np.where(ok, E, np.nan), 1)
    S = json.load(open(f'{R}/{city}-structures.json')); back = Transformer.from_crs(int(a['EPSG']), 4326, always_xy=True)
    rows, feats = [], []
    for o in S['structures']:
        for x in o['stretches']:
            flag = abs(x['diff']) >= 2 and abs(x['diff']) > 3 * max(x['se'], .3)
            r = dict(structure=o['name'] or o['cls'], kind=o['cls'], rail=o['rail'], lat=x['lat'], lon=x['lon'], length_m=x['len'],
                     structure_mm_yr=x['deck'], ground_mm_yr=x['ground'], difference_mm_yr=x['diff'], std_error_mm_yr=x['se'],
                     reliable_pixels=x['px'], coverage=x['cover'], flagged=flag)
            rows.append(r)
            g = T(back.transform, W.loads(x['wkt']))
            feats.append(dict(type='Feature', geometry=g.__geo_interface__, properties=r))
    if rows:
        with open(f'{d}/{city}_structure_stretches.csv', 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    json.dump(dict(type='FeatureCollection', features=feats), open(f'{d}/{city}_structure_stretches.geojson', 'w'))
    open(f'{d}/README.txt', 'w').write(f"""Strovia Structural Watch: {city.title()} open data
{S['mode']}. Period 2021-2026. Pixel 20 m. CRS EPSG:{a['EPSG']} (GeoTIFFs), WGS84 (CSV, GeoJSON).

Files
  {city}_vertical_mm_per_year.tif   vertical rate, mm/yr (positive = rising); only pixels with temporal coherence >= 0.9
  {city}_temporal_coherence.tif     temporal coherence (0-1)
  {"%s_east_west_mm_per_year.tif   east-west rate, mm/yr (positive = east)" % city if E is not None else ""}
  {city}_structure_stretches.csv / .geojson   ~500 m stretches of mapped bridges, flyovers and metro lines:
      structure and ground (100-300 m away) rates, difference, standard error, flag (>= 2 mm/yr and > 3 standard errors)

Caveats: screening results only, never a safety rating. Rates are relative to a reference area in the city.
One-direction cities assume no sideways motion. See the technical report for method and limits.

Licences:
  GeoTIFFs: CC BY 4.0, Strovia Group. Contains modified Copernicus Sentinel data 2021-2026 (ESA),
            processed with NASA ASF HyP3 and MintPy.
  Structure stretches (CSV, GeoJSON): Open Database License (ODbL) 1.0, because their geometry is derived
            from Overture Maps data that includes OpenStreetMap (c) OpenStreetMap contributors.
""")
    with zipfile.ZipFile(f'opendata/{city}.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(os.listdir(d)): z.write(f'{d}/{fn}', f'{city}/{fn}')
    print(city, len(rows), 'stretches;', round(os.path.getsize(f'opendata/{city}.zip') / 1e6, 1), 'MB zip')
