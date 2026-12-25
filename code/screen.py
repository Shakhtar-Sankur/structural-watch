import os, json,collections,math,numpy as np,rasterio
from pyproj import Transformer
from shapely.geometry import LineString,MultiLineString
from shapely.ops import linemerge,unary_union
from rasterio.features import geometry_mask
d=json.load(open(os.environ.get('ROADS_JSON', 'roads_topo.json')))['elements']
nodes={x['id']:(x['lon'],x['lat']) for x in d if x['type']=='node'}
R=rasterio.open(os.environ.get('VERTICAL_TIF', 'vertical_mm_yr.tif')); V=R.read(1); EW=rasterio.open(os.environ.get('EASTWEST_TIF', 'east_west_mm_yr.tif')).read(1)
tr=Transformer.from_crs('EPSG:4326',R.crs,always_xy=True)
KEEP={'primary','secondary','tertiary','trunk','motorway','motorway_link','trunk_link','primary_link','secondary_link','residential','unclassified','service','rail','subway','light_rail','monorail'}
ways=[]
for x in d:
    t=x.get('tags',{})
    if x['type']!='way' or t.get('bridge') in (None,'no'): continue
    kind=t.get('railway') or t.get('highway')
    if kind not in KEEP: continue
    pts=[tr.transform(*nodes[n]) for n in x['nodes'] if n in nodes]
    if len(pts)<2: continue
    ways.append(dict(id=x['id'],name=t.get('name') or t.get('bridge:name') or '',kind=kind,rail=kind in('rail','subway','light_rail','monorail'),line=LineString(pts),layer=t.get('layer','')))
# group: connected ways of same mode (rail vs road) touching within 15 m
import itertools
n=len(ways); parent=list(range(n))
def f(i):
    while parent[i]!=i: parent[i]=parent[parent[i]]; i=parent[i]
    return i
from shapely.strtree import STRtree
geoms=[w['line'] for w in ways]; tree=STRtree(geoms)
for i,w in enumerate(ways):
    for j in tree.query(w['line'].buffer(15)):
        if j!=i and ways[j]['rail']==w['rail'] and w['line'].distance(ways[j]['line'])<15: parent[f(i)]=f(j)
groups=collections.defaultdict(list)
for i in range(n): groups[f(i)].append(ways[i])
H,W=V.shape; T=R.transform
def stats(geom):
    if geom.is_empty: return np.array([])
    m=~geometry_mask([geom.__geo_interface__],(H,W),T,all_touched=True)
    return m
out=[]
for g in groups.values():
    line=unary_union([w['line'] for w in g]); L=line.length
    if L<80: continue
    names=collections.Counter(w['name'] for w in g if w['name']); kinds=collections.Counter(w['kind'] for w in g)
    deck=stats(line.buffer(20)); ring=stats(line.buffer(300).difference(line.buffer(100)))
    dv=V[deck]; rv=V[ring]; dv=dv[np.isfinite(dv)]; rv=rv[np.isfinite(rv)]
    c=line.centroid; lon,lat=Transformer.from_crs(R.crs,'EPSG:4326',always_xy=True).transform(c.x,c.y)
    rec=dict(name=names.most_common(1)[0][0] if names else '',kind=kinds.most_common(1)[0][0],rail=g[0]['rail'],length_m=round(L),lat=round(lat,5),lon=round(lon,5),
             deck_px=int(deck.sum()),deck_ok=int(dv.size),ring_ok=int(rv.size),
             deck_v=round(float(np.median(dv)),2) if dv.size else None, ring_v=round(float(np.median(rv)),2) if rv.size>=10 else None)
    rec['diff']=round(rec['deck_v']-rec['ring_v'],2) if rec['deck_v'] is not None and rec['ring_v'] is not None else None
    rec['coverage']=round(dv.size/max(1,deck.sum()),2)
    out.append(rec)
json.dump(out,open('bridges_screen.json','w'),indent=1)
ok=[r for r in out if r['diff'] is not None and r['deck_ok']>=3 and r['coverage']>=0.5]
print('structures >=80 m:',len(out),' with readings:',len(ok),' no/low reading:',len(out)-len(ok))
print('rail',sum(r['rail'] for r in ok),'road',sum(not r['rail'] for r in ok))
ds=np.array([r['diff'] for r in ok]); print('deck-minus-ground mm/yr p5/p50/p95:',np.percentile(ds,[5,50,95]).round(2))
flag=sorted([r for r in ok if abs(r['diff'])>=2],key=lambda r:r['diff'])
print('differ by >=2 mm/yr:',len(flag))
for r in flag[:25]: print(r)
named=[r for r in out if r['name']]; print('named structures',len(named))
