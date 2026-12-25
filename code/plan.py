# Pairs per city and direction: Jul 2021 - Dec 2026, about one date per 12 days,
# each date paired with the next two plus one ~yearly pair (as Abanamon).
import json,collections,datetime as dt,asf_search as asf
STACKS={'bhubaneswar':{'asc':'085_180543_IW1','dsc':'121_258707_IW1'},
        'delhi':{'asc':'027_056012_IW2','dsc':'136_290876_IW1'},
        'kolkata':{'asc':'012_023757_IW2','dsc':'048_101894_IW1'},
        'mumbai':{'dsc':'034_071845_IW2'}}
START,END='2021-07-01','2026-12-22'; NEXT,MIN_GAP,YEAR,TOL=2,11,365,24
d=dt.date.fromisoformat
plan={}
for city,st in STACKS.items():
    for k,b in st.items():
        per={}
        for r in asf.search(fullBurstID=b,polarization='VV',start=START,end=END):
            per.setdefault(r.properties['startTime'][:10],r.properties['fileID'])
        dates=[]
        for x in sorted(per):
            if not dates or (d(x)-d(dates[-1])).days>=MIN_GAP: dates.append(x)
        pairs=[];seen=set()
        def add(i,j):
            if (i,j) in seen: return
            seen.add((i,j)); pairs.append(dict(ref=dates[i],sec=dates[j],g1=per[dates[i]],g2=per[dates[j]]))
        for i in range(len(dates)):
            for j in range(i+1,min(i+1+NEXT,len(dates))): add(i,j)
            bst=min(range(i+1,len(dates)),key=lambda j:abs((d(dates[j])-d(dates[i])).days-YEAR),default=None)
            if bst is not None and abs((d(dates[bst])-d(dates[i])).days-YEAR)<=TOL: add(i,bst)
        gaps=[(d(b2)-d(a)).days for a,b2 in zip(dates,dates[1:])]
        plan[f'{city}-{k}']=dict(burst=b,dates=dates,pairs=pairs)
        print(f'{city}-{k} {b}: {len(dates)} dates {dates[0]}..{dates[-1]}, {len(pairs)} pairs, max gap {max(gaps)} d, gaps>48: {sum(g>48 for g in gaps)}')
json.dump(plan,open('pairs.json','w'),indent=0)
print('TOTAL pairs (credits):',sum(len(v['pairs']) for v in plan.values()))
