import json,collections,asf_search as asf
from shapely.geometry import box,shape
NEW={"bengaluru":[77.60,12.83,77.70,12.93],"hyderabad":[78.37,17.33,78.47,17.44],"chennai":[80.18,12.98,80.28,13.08],"amritsar":[74.82,31.60,74.92,31.68]}
C=json.load(open('cities.json'))
for city,wb in NEW.items():
    w=box(*wb); res=asf.search(platform=asf.PLATFORM.SENTINEL1,processingLevel='BURST',polarization='VV',intersectsWith=w.wkt,start='2021-07-01',end='2026-12-22')
    by=collections.defaultdict(set); geom={}; fd={}
    for r in res:
        p=r.properties; b=p['burst']['fullBurstID']; by[b].add(p['startTime'][:10]); geom[b]=r.geometry; fd[b]=p['flightDirection']
    cand=sorted([(b,len(ds),round(shape(geom[b]).intersection(w).area/w.area,2)) for b,ds in by.items()],key=lambda x:(-x[2],-x[1]))
    best={}
    for b,n,cov in cand:
        if n>=100 and cov>=0.75 and fd[b] not in best: best[fd[b]]=(b,n,cov)
    print(city,[(b,fd[b][:3],n,cov) for b,n,cov in cand[:6]]); print('  chosen',best)
    C[city]={'window':wb,'bursts':{d:v[0] for d,v in best.items()}}
json.dump(C,open('cities.json','w'),indent=1)
