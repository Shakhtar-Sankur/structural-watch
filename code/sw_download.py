# Fetch finished structural-watch-<stack> jobs, crop each to its city window (20 m grid), keep only
# unw_phase/corr/conncomp (+ geometry layers once per stack), prepare for MintPy, delete the full product.
import glob,json,os,shutil,subprocess,sys,tempfile,time
import pyproj; os.environ.setdefault('PROJ_DATA',pyproj.datadir.get_data_dir())
from osgeo import gdal,osr; gdal.UseExceptions()
from pyproj import Transformer
import hyp3_sdk
C=json.load(open('cities.json')); PIX=20.0
hy=hyp3_sdk.HyP3()
prep=os.path.join(os.path.dirname(sys.executable),'prep_hyp3.py')
def win(city,epsg):
    lo0,la0,lo1,la1=C[city]['window']; t=Transformer.from_crs(4326,epsg,always_xy=True)
    xs,ys=zip(*[t.transform(a,b) for a in (lo0,lo1) for b in (la0,la1)])
    s=lambda v,up:(int(v//PIX)+(1 if up else 0))*PIX
    return s(min(xs),False),s(max(ys),True),s(max(xs),True),s(min(ys),False)
def crop(d,city,out_root,geom):
    f0=glob.glob(f'{d}/*_unw_phase.tif')[0]; srs=osr.SpatialReference(wkt=gdal.Open(f0).GetProjection()); srs.AutoIdentifyEPSG()
    w=win(city,int(srs.GetAuthorityCode(None))); out=os.path.join(out_root,os.path.basename(d.rstrip('/'))); os.makedirs(out,exist_ok=True)
    keep=('unw_phase','corr','conncomp')+(('dem','lv_theta','lv_phi','water_mask') if geom else ())
    for f in glob.glob(f'{d}/*.tif'):
        if any(f.endswith(f'_{k}.tif') for k in keep):
            gdal.Translate(os.path.join(out,os.path.basename(f)),f,projWin=w,xRes=PIX,yRes=PIX,creationOptions=['COMPRESS=DEFLATE','PREDICTOR=3' if not f.endswith('conncomp.tif') else 'PREDICTOR=1'])
    for f in glob.glob(f'{d}/*.txt'):
        if not f.endswith('README.md.txt'): shutil.copy(f,out)
    subprocess.run([prep,*glob.glob(f'{out}/*.tif')],check=True,capture_output=True)
if __name__=='__main__':
    stacks=sys.argv[1:] or [f'{c}-{k}' for c in ('bhubaneswar','delhi','kolkata','mumbai') for k in ('asc','dsc') if not (c=='mumbai' and k=='asc')]
    while True:
        pending=0
        for st in stacks:
            city=st.split('-')[0]; root=f'clip/{st}'; os.makedirs(root,exist_ok=True)
            jobs=hy.find_jobs(name=f'structural-watch-{st}')
            have={os.path.basename(x) for x in glob.glob(f'{root}/*')}
            ok=[j for j in jobs if j.status_code=='SUCCEEDED' and j.files and j.files[0]['filename'].removesuffix('.zip') not in have]
            pend=sum(j.status_code in('PENDING','RUNNING') for j in jobs); pending+=pend
            fail=sum(j.status_code=='FAILED' for j in jobs)
            print(time.strftime('%H:%M'),st,'jobs',len(jobs),'cropped',len(have),'to fetch',len(ok),'pending',pend,'failed',fail,flush=True)
            for k,j in enumerate(ok,1):
                try:
                    with tempfile.TemporaryDirectory(dir='.') as tmp:
                        for z in j.download_files(tmp):
                            d=hyp3_sdk.util.extract_zipped_product(z); crop(str(d),city,root,geom=not have and k==1)
                except Exception as e: print('  error',j.job_id,repr(e)[:200],flush=True)
                if k%50==0: print(f'  {st}: {k}/{len(ok)}',flush=True)
        if pending==0: print('all jobs finished'); break
        time.sleep(300)
