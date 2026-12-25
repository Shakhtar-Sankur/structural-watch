"""Building footprints (Overture Maps, release 2026-11-18.0, open bucket) for each Structural Watch window.
Step 1 finds which files cover the windows from parquet row-group statistics; step 2 reads only those.
Writes osm/<city>_buildings.npz with centroid lon/lat, footprint area (m2) and height where given."""
import duckdb, json, sys, numpy as np, concurrent.futures as cf
B = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
FILES = [B + k.strip() for k in open('bldg_files.txt') if k.strip()]
C = {k: v for k, v in json.load(open('cities.json')).items() if k in ('houston', 'madrid')}
def con():
    c = duckdb.connect(); c.sql("INSTALL httpfs; LOAD httpfs; SET http_timeout=120000;"); return c
def ranges(f):
    try:
        r = con().sql(f"""SELECT path_in_schema, stats_min, stats_max FROM parquet_metadata('{f}')
                          WHERE path_in_schema IN ('bbox, xmin','bbox, ymin','bbox, xmax','bbox, ymax')""").fetchall()
        d = {}
        for p, lo, hi in r:
            k = p.split(', ')[1]; lo, hi = float(lo), float(hi)
            a, b = d.get(k, (1e9, -1e9)); d[k] = (min(a, lo), max(b, hi))
        return f, d
    except Exception as e:
        return f, str(e)[:80]
with cf.ThreadPoolExecutor(16) as ex: meta = list(ex.map(ranges, FILES))
bad = [m for m in meta if isinstance(m[1], str)]
print('files', len(FILES), 'metadata errors', len(bad), flush=True)
for city, c in C.items():
    x0, y0, x1, y1 = c['window']
    hit = [f for f, d in meta if isinstance(d, dict) and d and d['xmin'][0] <= x1 and d['xmax'][1] >= x0 and d['ymin'][0] <= y1 and d['ymax'][1] >= y0]
    files = ", ".join(repr(f) for f in hit)
    rows = con().sql(f"""SELECT (bbox.xmin+bbox.xmax)/2, (bbox.ymin+bbox.ymax)/2, ST_Area_Spheroid(geometry) AS a, height
        FROM read_parquet([{files}]) WHERE bbox.xmin <= {x1} AND bbox.xmax >= {x0} AND bbox.ymin <= {y1} AND bbox.ymax >= {y0}""" if False else
        f"""SELECT (bbox.xmin+bbox.xmax)/2, (bbox.ymin+bbox.ymax)/2, (bbox.xmax-bbox.xmin)*(bbox.ymax-bbox.ymin), height
        FROM read_parquet([{files}]) WHERE bbox.xmin <= {x1} AND bbox.xmax >= {x0} AND bbox.ymin <= {y1} AND bbox.ymax >= {y0}""").fetchall()
    A = np.array([(r[0], r[1], r[2], r[3] if r[3] is not None else np.nan) for r in rows], float).reshape(-1, 4)
    lat = np.deg2rad(A[:, 1]) if len(A) else 0
    area = A[:, 2] * (111320 ** 2) * np.cos(lat) if len(A) else A[:, 2]   # bbox area in m2 (upper bound of footprint)
    np.savez_compressed(f'osm/{city}_buildings.npz', lon=A[:, 0], lat=A[:, 1], bbox_area_m2=area, height=A[:, 3])
    print(city, 'files', len(hit), 'buildings', len(A), flush=True)
