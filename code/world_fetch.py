import duckdb,json,time,collections,sys
NEWC=['mexicocity']
con=duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
con.execute("CREATE SECRET anon (TYPE S3, KEY_ID '', SECRET '', REGION 'us-west-2', URL_STYLE 'path')"); con.execute("SET threads=4")
C=json.load(open('cities.json'))
src="s3://overturemaps-us-west-2/release/2026-12-16.0/theme=transportation/type=segment/*.parquet"
for city in NEWC:
    w,s,e,n=C[city]['window']; t=time.time()
    rows=con.execute(f"""SELECT id, subtype, class, names.primary, to_json(road_flags), to_json(rail_flags), ST_AsText(geometry)
    FROM read_parquet('{src}') WHERE bbox.xmin<{e} AND bbox.xmax>{w} AND bbox.ymin<{n} AND bbox.ymax>{s}""").fetchall()
    br=[]
    for id_,sub,cl,nm,rf,lf,wkt in rows:
        fl=[]
        for j in (rf,lf):
            if j:
                for f in json.loads(j): fl.append(dict(values=f.get('values'),between=f.get('between')))
        if any('is_bridge' in (f['values'] or []) for f in fl): br.append(dict(id=id_,subtype=sub,cls=cl,name=nm,flags=fl,wkt=wkt))
    json.dump(br,open(f'osm/{city}_overture_bridges.json','w'))
    print(city,len(rows),'segments',len(br),'with bridge flags',round(time.time()-t),'s',collections.Counter(b['subtype'] for b in br),flush=True)
print('bridges done',flush=True)
