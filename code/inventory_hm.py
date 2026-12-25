import json,collections,glob
from shapely import wkt as W
from shapely.ops import substring,unary_union,transform
from shapely.geometry import box
from shapely.strtree import STRtree
from pyproj import Transformer
C=json.load(open('cities.json'))
inv=json.load(open('inventory.json'))
for city,c in [(k,C[k]) for k in ('houston','madrid')]:
    lon0=(c['window'][0]+c['window'][2])/2; zone=int((lon0+180)//6)+1
    EP=(32600 if c['window'][1]>=0 else 32700)+zone; fw=Transformer.from_crs(4326,EP,always_xy=True)
    win=transform(fw.transform,box(*c['window']))
    parts=[]
    for b in json.load(open(f'osm/{city}_overture_bridges.json')):
        g=transform(fw.transform,W.loads(b['wkt']))
        for f in b['flags']:
            if 'is_bridge' not in (f['values'] or []): continue
            a,z=(f['between'] or [0,1]); seg=substring(g,a*g.length,z*g.length) if (a,z)!=(0,1) else g
            seg=seg.intersection(win)
            if seg.length>=10: parts.append(dict(g=seg,name=b['name'] or '',rail=b['subtype']=='rail',cls=b['cls']))
    tree=STRtree([p['g'] for p in parts]); par=list(range(len(parts)))
    def f(i):
        while par[i]!=i: par[i]=par[par[i]]; i=par[i]
        return i
    for i,p in enumerate(parts):
        for j in tree.query(p['g'].buffer(15)):
            if j!=i and parts[j]['rail']==p['rail'] and p['g'].distance(parts[j]['g'])<15: par[f(i)]=f(j)
    grp=collections.defaultdict(list)
    for i in range(len(parts)): grp[f(i)].append(parts[i])
    structs=[]
    for g in grp.values():
        u=unary_union([p['g'] for p in g]); L=u.length
        if L<60: continue
        nm=collections.Counter(p['name'] for p in g if p['name']); cl=collections.Counter(p['cls'] for p in g)
        structs.append(dict(name=nm.most_common(1)[0][0] if nm else '',rail=g[0]['rail'],cls=cl.most_common(1)[0][0],length_m=round(L),epsg=EP,wkt=u.wkt))
    inv[city]=structs
    tot=sum(s['length_m'] for s in structs)/1000
    print(f"{city:12s} structures>=60m: {len(structs):4d}  total {tot:6.1f} km  rail {sum(s['rail'] for s in structs):3d}  longest:",
          [(s['name'] or s['cls'],round(s['length_m']/1000,1)) for s in sorted(structs,key=lambda s:-s['length_m'])[:4]])
json.dump(inv,open('inventory.json','w'))
print('TOTAL structures',sum(len(v) for v in inv.values()),' total length km',round(sum(s['length_m'] for v in inv.values() for s in v)/1000,1))
