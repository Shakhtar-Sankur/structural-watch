import json,sys,hyp3_sdk
plan=json.load(open('pairs.json')); hy=hyp3_sdk.HyP3()
print('credits before',hy.check_credits())
total=0
for stack,v in [(s,plan[s]) for s in sys.argv[1:] if not s.startswith('--')]:
    name=f'structural-watch-{stack}'
    done={(j.job_parameters['granules'][0],j.job_parameters['granules'][1]) for j in hy.find_jobs(name=name) if j.status_code!='FAILED'}
    todo=[p for p in v['pairs'] if (p['g1'],p['g2']) not in done]
    print(stack,'already',len(done),'to submit',len(todo)); 
    if '--submit' not in sys.argv: continue
    prepared=[hy.prepare_insar_isce_burst_job(p['g1'],p['g2'],name=name,apply_water_mask=False,looks='5x1') for p in todo]
    for i in range(0,len(prepared),200):
        b=hy.submit_prepared_jobs(prepared[i:i+200]); total+=len(b)
print('submitted',total,'credits after',hy.check_credits())
