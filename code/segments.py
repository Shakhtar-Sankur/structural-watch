import os, json,collections,numpy as np,rasterio
from pyproj import Transformer
from shapely.geometry import LineString
from shapely.ops import substring
from rasterio.features import geometry_mask
d=json.load(open(os.environ.get('ROADS_JSON', 'roads_topo.json')))['elements']
nodes={x['id']:(x['lon'],x['lat']) for x in d if x['type']=='node'}
R=rasterio.open(os.environ.get('VERTICAL_TIF', 'vertical_mm_yr.tif')); V=R.read(1); H,W=V.shape; T=R.transform
fw=Transformer.from_crs('EPSG:4326',R.crs,always_xy=True); bw=Transformer.from_crs(R.crs,'EPSG:4326',always_xy=True)
KEEP={'primary','secondary','tertiary','trunk','motorway','motorway_link','trunk_link','primary_link','secondary_link','residential','unclassified','service','rail','subway','light_rail','monorail'}
segs=[]
for x in d:
    t=x.get('tags',{})
    if x['type']!='way' or t.get('bridge') in (None,'no'): continue
    k=t.get('railway') or t.get('highway')
    if k not in KEEP: continue
    pts=[fw.transform(*nodes[n]) for n in x['nodes'] if n in nodes]
    if len(pts)<2: continue
    L=LineString(pts)
    n=max(1,int(round(L.length/500)))
    for i in range(n):
        s=substring(L,i*L.length/n,(i+1)*L.length/n)
        if s.length<80: continue
        segs.append((t.get('name',''),k,s,x['id']))
def mask(g): return ~geometry_mask([g.__geo_interface__],(H,W),T,all_touched=True)
res=[]
for name,k,s,wid in segs:
    dm=mask(s.buffer(20)); rm=mask(s.buffer(300).difference(s.buffer(100)))
    if dm.sum()<2: continue
    dv=V[dm]; rv=V[rm]; dvf=dv[np.isfinite(dv)]; rvf=rv[np.isfinite(rv)]
    if dvf.size<3 or dvf.size/dm.sum()<0.5 or rvf.size<10: continue
    c=s.centroid; lon,lat=bw.transform(c.x,c.y)
    res.append(dict(name=name,kind=k,way=wid,len=round(s.length),lat=round(lat,5),lon=round(lon,5),deck=round(float(np.median(dvf)),2),ground=round(float(np.median(rvf)),2),diff=round(float(np.median(dvf)-np.median(rvf)),2),px=int(dvf.size)))
json.dump(res,open('segments_screen.json','w'),indent=0)
D=np.array([r['diff'] for r in res]); G=np.array([r['ground'] for r in res])
print('segments with readings',len(res),' (of',len(segs),')')
print('deck minus ground p1/p5/p50/p95/p99',np.percentile(D,[1,5,50,95,99]).round(2))
print('|diff|>=2:',int((abs(D)>=2).sum()),'  >=1.5:',int((abs(D)>=1.5).sum()))
for r in sorted(res,key=lambda r:r['diff'])[:8]: print('  ',r)
print('segments on ground sinking faster than 2 mm/yr:',int((G<=-2).sum()), ' faster than 3:',int((G<=-3).sum()))
for r in sorted(res,key=lambda r:r['ground'])[:10]: print('  ground',r['ground'],r['name'] or r['kind'],r['lat'],r['lon'])
