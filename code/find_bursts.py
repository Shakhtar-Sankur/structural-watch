import json,collections,asf_search as asf
from shapely.geometry import box
from shapely import wkt
C=json.load(open('cities.json'))
for city,c in C.items():
    w=box(*c['window'])
    res=asf.search(platform=asf.PLATFORM.SENTINEL1,processingLevel='BURST',polarization='VV',intersectsWith=w.wkt,start='2020-01-01',end='2026-12-22')
    by=collections.defaultdict(list); geom={}
    for r in res:
        p=r.properties; b=p['burst']['fullBurstID']; by[b].append(p['startTime'][:10]); geom[b]=r.geometry
    cand=[]
    for b,ds in by.items():
        from shapely.geometry import shape
        g=shape(geom[b]); cov=g.intersection(w).area/w.area
        dirn='ASC' if None else ''
        cand.append((b,len(set(ds)),round(cov,2)))
    # flight direction from any result
    fd={r.properties['burst']['fullBurstID']:r.properties['flightDirection'] for r in res}
    best={}
    for b,n,cov in sorted(cand,key=lambda x:(-x[2],-x[1])):
        d=fd[b]
        if d not in best and cov>=0.95: best[d]=(b,n,cov)
    print(city, 'candidates',len(cand)); 
    for b,n,cov in sorted(cand,key=lambda x:(-x[2],-x[1]))[:6]: print('   ',b,fd[b],n,'dates',cov,'coverage')
    print('  chosen:',best)
    c['bursts']={d:v[0] for d,v in best.items()}; c['ndates']={d:v[1] for d,v in best.items()}
json.dump(C,open('cities.json','w'),indent=1)
