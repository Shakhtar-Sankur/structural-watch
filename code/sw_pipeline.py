# Structural Watch pipeline, one strip at a time (disk is small):
#   1. fetch + crop every finished HyP3 product of the strip (sw_download.crop)
#   2. MintPy small-baseline time series
#   3. keep compact results: per-pixel velocity, annual (thermal/seasonal) amplitude and phase,
#      residual scatter, coherence, geometry; full time series only for pixels on and around
#      inventoried structures
#   4. delete the strip's inputs and MintPy work files, mark it done, go to the next strip
import glob, json, os, shutil, subprocess, sys, tempfile, time
import numpy as np, h5py
os.chdir(os.path.dirname(os.path.abspath(__file__)))
import sw_download as D          # importing runs nothing: its main loop is guarded below
BIN = os.path.dirname(sys.executable)
ORDER = ['bhubaneswar-asc', 'bhubaneswar-dsc', 'delhi-asc', 'delhi-dsc', 'kolkata-asc', 'kolkata-dsc',
         'mumbai-dsc', 'bengaluru-dsc', 'hyderabad-dsc', 'chennai-dsc', 'amritsar-asc', 'amritsar-dsc',
         'jakarta-asc', 'doha-asc', 'houston-dsc', 'mexicocity-dsc']   # last two: accuracy check only (their results come from NASA OPERA, engineering_opera.py)
C = json.load(open('cities.json'))
GNSS = {}   # reference chosen automatically for every city; GNSS stations (e.g. HYDE) are compared against the city median afterwards
MIN_FREE_GB = 0.7

def free_gb():
    s = os.statvfs('.'); return s.f_bavail * s.f_frsize / 1e9

def log(*a):
    print(time.strftime('%H:%M'), *a, flush=True)

os.environ.setdefault('CPL_VSIL_CURL_ALLOWED_EXTENSIONS', '.zip,.tif,.txt')
os.environ.setdefault('GDAL_HTTP_MAX_RETRY', '4'); os.environ.setdefault('GDAL_HTTP_RETRY_DELAY', '3')
from concurrent.futures import ThreadPoolExecutor
NEED = ('unw_phase', 'corr', 'conncomp')
GEOM = ('dem', 'lv_theta', 'lv_phi')

def complete(d):
    stem = os.path.basename(d)
    return all(os.path.exists(f'{d}/{stem}_{k}.tif.rsc') for k in NEED) and os.path.exists(f'{d}/{stem}.txt')

def crop_remote(job, city, root, geom):
    """Read only the city window straight from the remote HyP3 zip (GDAL /vsizip//vsicurl), no local download."""
    f = job.files[0]; stem = f['filename'].removesuffix('.zip'); base = f"/vsizip//vsicurl/{f['url']}/{stem}/{stem}"
    out = f'{root}/{stem}'; os.makedirs(out, exist_ok=True)
    info = D.gdal.Info(base + '_unw_phase.tif', format='json')
    srs = D.osr.SpatialReference(wkt=info['coordinateSystem']['wkt']); srs.AutoIdentifyEPSG()
    w = D.win(city, int(srs.GetAuthorityCode(None)))
    for k in NEED + (GEOM if geom else ()):
        D.gdal.Translate(f'{out}/{stem}_{k}.tif', f'{base}_{k}.tif', projWin=w, xRes=D.PIX, yRes=D.PIX,
                         creationOptions=['COMPRESS=DEFLATE', 'PREDICTOR=1' if k == 'conncomp' else 'PREDICTOR=3'])
    fp = D.gdal.VSIFOpenL(base + '.txt', 'rb'); txt = D.gdal.VSIFReadL(1, 10**6, fp); D.gdal.VSIFCloseL(fp)
    open(f'{out}/{stem}.txt', 'wb').write(txt)
    subprocess.run([D.prep, *glob.glob(f'{out}/*.tif')], check=True, capture_output=True)

def fetch(stack, workers=6):
    city = stack.split('-')[0]; root = f'clip/{stack}'; os.makedirs(root, exist_ok=True)
    stall = 0
    while True:
        jobs = D.hy.find_jobs(name=f'structural-watch-{stack}')
        dirs = [x for x in glob.glob(f'{root}/*') if os.path.isdir(x)]
        for x in dirs:
            if not complete(x): shutil.rmtree(x)           # half-written: redo
        have = {os.path.basename(x) for x in glob.glob(f'{root}/*') if os.path.isdir(x)}
        has_geom = bool(glob.glob(f'{root}/*/*_dem.tif'))
        todo = [j for j in jobs if j.status_code == 'SUCCEEDED' and j.files
                and j.files[0]['filename'].removesuffix('.zip') not in have]
        pend = sum(j.status_code in ('PENDING', 'RUNNING') for j in jobs)
        fail = [j for j in jobs if j.status_code == 'FAILED']
        log(stack, 'jobs', len(jobs), 'cropped', len(have), 'to fetch', len(todo), 'pending', pend, 'failed', len(fail), f'free {free_gb():.2f} GB')
        if todo and not has_geom:                            # geometry layers once, first
            crop_remote(todo[0], city, root, True); todo = todo[1:]
        if free_gb() < MIN_FREE_GB:
            log('STOP: free disk below', MIN_FREE_GB, 'GB'); sys.exit(2)
        def one(j):
            for attempt in range(3):
                try:
                    crop_remote(j, city, root, False); return True
                except Exception as e:
                    err = repr(e)[:160]; time.sleep(5)
            log('  error', j.job_id, err); return False
        done = 0
        with ThreadPoolExecutor(workers) as ex:
            for ok in ex.map(one, todo):
                done += ok
                if done and done % 100 == 0: log(f'  {stack}: {done}/{len(todo)}')
        if pend == 0 and done == len(todo):
            return len(have) + done, len(fail)
        # stragglers: go ahead with >=90% of the network once NASA has delivered nothing new for 3 polls
        stall = stall + 1 if not todo else 0
        if stall >= 3 and (len(have) + done) >= 0.9 * len(jobs):
            log(stack, f'proceeding with {len(have) + done} of {len(jobs)} pairs; {pend} still pending at NASA, {len(fail)} failed')
            json.dump({'pending_skipped': pend, 'failed': len(fail), 'used': len(have) + done, 'jobs': len(jobs)}, open((os.makedirs(f'results/{stack}', exist_ok=True), f'results/{stack}/network-note.json')[1], 'w'))
            return len(have) + done, len(fail)
        time.sleep(120 if pend else 5)

def stub_stack(path):
    """Replace ifgramStack.h5 by a stand-in with the same metadata and empty (unallocated) big datasets."""
    tmp = path + '.stub'
    with h5py.File(path, 'r') as a, h5py.File(tmp, 'w') as b:
        b.attrs.update(dict(a.attrs))
        for k, d in a.items():
            if d.ndim == 3:
                b.create_dataset(k, shape=d.shape, dtype=d.dtype, chunks=(1,) + d.shape[1:], fillvalue=0)
            else:
                b.create_dataset(k, data=d[()])
            b[k].attrs.update(dict(d.attrs))
    os.replace(tmp, path)

def choose_reference(w, ref_lalo=None, min_area=2500):
    """Choose the reference pixel ourselves: inside an unwrapped region of >=min_area px in as many
    interferograms as possible (worst case over a 5x5 window, then highest mean coherence), or the
    GNSS station's pixel when one is given. Returns (y, x) and the interferograms (YYYYMMDD_YYYYMMDD)
    where that pixel is not in such a region, which are then left out (MintPy's bridging needs it)."""
    from skimage import measure
    from scipy import ndimage
    with h5py.File(f'{w}/inputs/ifgramStack.h5', 'r') as f:
        cc = f['connectComponent']; coh = f['coherence']; d = f['date'][:].astype(str); at = dict(f.attrs)
        n, L, W = cc.shape
        good = np.zeros((n, L, W), bool); cmean = np.zeros((L, W))
        for i in range(n):
            lab = measure.label(cc[i], connectivity=1, background=0)
            size = np.bincount(lab.ravel()); size[0] = 0
            good[i] = size[lab] >= min_area; cmean += coh[i] / n
    if ref_lalo:
        from pyproj import Transformer
        x, y = Transformer.from_crs(4326, int(at['EPSG']), always_xy=True).transform(ref_lalo[1], ref_lalo[0])
        ry = int((y - float(at['Y_FIRST'])) / float(at['Y_STEP'])); rx = int((x - float(at['X_FIRST'])) / float(at['X_STEP']))
    else:
        worst = ndimage.minimum_filter(good.sum(0), 5)
        score = worst + ndimage.uniform_filter(cmean, 5)          # coherence (0-1) only breaks ties
        ry, rx = np.unravel_index(np.argmax(score), score.shape)
    bad = [f'{d[i][0]}_{d[i][1]}' for i in range(n) if not good[i, ry, rx]]
    return (int(ry), int(rx)), bad

def fix_bperp(w, stack):
    """Fill perpendicular baselines that HyP3 left out (NaN) for some pairs, by least squares from the
    other pairs, so one missing value cannot turn the whole baseline history into NaN."""
    with h5py.File(f'{w}/inputs/ifgramStack.h5', 'r+') as f:
        b = f['bperp'][:].astype(float); d = f['date'][:].astype(str)
        dates = sorted(set(d.ravel())); ix = {x: k for k, x in enumerate(dates)}
        ok = np.isfinite(b)
        A = np.zeros((len(b), len(dates)))
        for i, (d1, d2) in enumerate(d): A[i, ix[d1]] -= 1; A[i, ix[d2]] += 1
        x = np.zeros(len(dates)); x[1:] = np.linalg.lstsq(A[ok][:, 1:], b[ok], rcond=None)[0]
        if (~ok).any():
            b[~ok] = (A @ x)[~ok]; f['bperp'][:] = b.astype(f['bperp'].dtype)
            log(stack, 'filled missing baselines for', int((~ok).sum()), 'pairs:', ' '.join(f'{a}_{c}' for a, c in d[~ok]))
    if os.path.exists(f'{w}/timeseries.h5'):
        with h5py.File(f'{w}/timeseries.h5', 'r+') as f:
            tb = f['bperp'][:]
            if not np.isfinite(tb).all():
                td = f['date'][:].astype(str); v = np.array([x[ix[t]] for t in td]); v -= v[0]
                f['bperp'][:] = v.astype(tb.dtype); log(stack, 'rebuilt the time-series baseline history from the pair baselines')

def network_threshold(w, stack):
    """Coherence threshold for dropping interferograms: 0.6 where the city allows it, lower where the
    whole stack is less coherent (coastal or vegetated cities), so the network is not cut to pieces."""
    with h5py.File(f'{w}/inputs/ifgramStack.h5', 'r') as f:
        ds = f['coherence']; n = ds.shape[0]
        avg = np.zeros(ds.shape[1:])
        for i in range(n): avg += ds[i]
        land = avg / n >= 0.3          # leaves out sea and rivers, which never stay coherent
        means = np.array([ds[i][land].mean() for i in range(n)])
    thr = float(np.clip(np.percentile(means, 25), 0.35, 0.6))
    log(stack, f'coherence per interferogram: median {np.median(means):.2f}; network threshold {thr:.2f}',
        f'keeps {int((means >= thr).sum())} of {n} before the spanning-tree rule')
    return round(thr, 2)

def mintpy(stack, start=0):
    city = stack.split('-')[0]; w = os.path.abspath(f'work/{stack}'); os.makedirs(w, exist_ok=True)
    clip = os.path.abspath(f'clip/{stack}')
    gg = glob.glob(f'{clip}/*/*_dem.tif')
    geom = gg[0].removesuffix('_dem.tif') if gg else 'unused'
    ref = GNSS.get(city)
    cfg = f"""mintpy.load.processor = hyp3
mintpy.load.unwFile = {clip}/*/*_unw_phase.tif
mintpy.load.corFile = {clip}/*/*_corr.tif
mintpy.load.connCompFile = {clip}/*/*_conncomp.tif
mintpy.load.demFile = {geom}_dem.tif
mintpy.load.incAngleFile = {geom}_lv_theta.tif
mintpy.load.azAngleFile = {geom}_lv_phi.tif
mintpy.reference.lalo = {f'{ref[0]}, {ref[1]}' if ref else 'auto'}
mintpy.network.coherenceBased = yes
mintpy.network.minCoherence = 0.6
mintpy.unwrapError.method = bridging
mintpy.troposphericDelay.method = no
mintpy.deramp = linear
mintpy.topographicResidual = yes
mintpy.compute.cluster = local
mintpy.compute.numWorker = 4
mintpy.save.kmz = no
mintpy.plot = no
"""
    if start < 2: open(f'{w}/{stack}.cfg', 'w').write(cfg)
    # run in stages so the disk peak stays small: inputs are deleted once loaded, the interferogram
    # stack once the time series is inverted
    stages = [['--dostep', 'load_data'], ['--start', 'modify_network', '--stop', 'invert_network'], ['--start', 'correct_LOD']]
    logtxt = ''
    for i, st in enumerate(stages):
        if i < start: continue
        if i >= 1: fix_bperp(w, stack)
        if i == 1:
            (ry, rx), bad = choose_reference(w, ref)
            with open(f'{w}/{stack}.cfg') as fh: c = fh.read()
            thr = network_threshold(w, stack)
            c = '\n'.join(l for l in c.splitlines() if not l.startswith(('mintpy.reference.lalo', 'mintpy.reference.yx', 'mintpy.network.minCoherence', 'mintpy.network.excludeDate12')))
            c += f'\nmintpy.network.minCoherence = {thr}\nmintpy.reference.yx = {ry}, {rx}\n'
            if bad: c += f"mintpy.network.excludeDate12 = {','.join(bad)}\n"
            open(f'{w}/{stack}.cfg', 'w').write(c)
            log(stack, f'reference pixel y={ry} x={rx}; excluding {len(bad)} interferograms where it is not unwrapped:', ' '.join(bad))
        r = subprocess.run([f'{BIN}/smallbaselineApp.py', f'{stack}.cfg', *st], cwd=w, capture_output=True, text=True)
        logtxt += f'\n=== stage {st}\n' + r.stdout[-8000:] + '\n--- stderr ---\n' + r.stderr[-8000:]
        open(f'logs/mintpy-{stack}.log', 'w').write(logtxt)
        if r.returncode != 0:
            log('MintPy failed for', stack, 'at stage', st, '(see logs/mintpy-%s.log)' % stack); return None
        if i == 0:
            shutil.rmtree(clip, ignore_errors=True); log(stack, 'inputs loaded; cropped inputs deleted', f'free {free_gb():.2f} GB')
        if i == 1:
            stub_stack(f'{w}/inputs/ifgramStack.h5')
            log(stack, 'time series inverted; interferogram stack reduced to metadata', f'free {free_gb():.2f} GB')
    return w

def inversion_finished(w):
    """True only if the inversion wrote every date and a coherence map (a full disk can leave a file of zeros)."""
    try:
        with h5py.File(f'{w}/timeseries.h5', 'r') as t, h5py.File(f'{w}/temporalCoherence.h5', 'r') as c:
            d = t['timeseries']
            # one date (the reference date) is zero by definition
            zero = sum(not np.any(d[i]) for i in range(d.shape[0]))
            if zero <= 1 and np.any(c['temporalCoherence'][()] > 0): return True
    except (OSError, KeyError):
        pass
    for f in ('timeseries.h5', 'temporalCoherence.h5', 'numInvIfgram.h5'):
        if os.path.exists(f'{w}/{f}'): os.remove(f'{w}/{f}')
    return False

def summarise(stack, w):
    out = f'results/{stack}'; os.makedirs(out, exist_ok=True)
    # the corrected displacement history; never a *Residual* file
    for name in ('timeseries_ramp_demErr.h5', 'timeseries_demErr.h5', 'timeseries_ramp.h5', 'timeseries.h5'):
        if os.path.exists(f'{w}/{name}'):
            ts_file = f'{w}/{name}'; break
    log(stack, 'time series file', os.path.basename(ts_file))
    if os.path.exists(f'{w}/velocity.h5'):
        shutil.copy(f'{w}/velocity.h5', f'{out}/mintpy_velocity.h5')
    with h5py.File(ts_file) as f:
        ts = f['timeseries'][:].astype(np.float32); dates = [d.decode() for d in f['date'][:]]; attrs = dict(f.attrs)
    t = np.array([(np.datetime64(f'{d[:4]}-{d[4:6]}-{d[6:]}') - np.datetime64(f'{dates[0][:4]}-{dates[0][4:6]}-{dates[0][6:]}')).astype(float) / 365.25 for d in dates])
    # model per pixel: offset + velocity*t + annual sine/cosine
    A = np.c_[np.ones_like(t), t, np.sin(2 * np.pi * t), np.cos(2 * np.pi * t)]
    n, H, W = ts.shape; Y = ts.reshape(n, -1)
    coef, *_ = np.linalg.lstsq(A, np.nan_to_num(Y), rcond=None)
    resid = Y - A @ coef
    vel = coef[1].reshape(H, W) * 1000; amp = np.hypot(coef[2], coef[3]).reshape(H, W) * 1000
    phase = np.arctan2(coef[3], coef[2]).reshape(H, W); rstd = resid.std(0).reshape(H, W) * 1000
    tcoh = h5py.File(f'{w}/temporalCoherence.h5')['temporalCoherence'][:]
    if os.path.exists(f'{w}/velocity.h5'):
        mv = h5py.File(f'{w}/velocity.h5')['velocity'][:] * 1000
        good = np.isfinite(mv) & np.isfinite(vel) & (tcoh > 0.7)
        if good.sum() > 100:
            log(stack, 'check: our velocity vs MintPy velocity, correlation %.3f, median abs diff %.2f mm/yr' %
                (np.corrcoef(vel[good], mv[good])[0, 1], np.median(np.abs(vel[good] - mv[good]))))
    with h5py.File(f'{w}/inputs/geometryGeo.h5') as g:
        inc = g['incidenceAngle'][:]; az = g['azimuthAngle'][:] if 'azimuthAngle' in g else None; hgt = g['height'][:]
    np.savez_compressed(f'{out}/fields.npz', vel_mm_yr=vel, annual_amp_mm=amp, annual_phase=phase, resid_std_mm=rstd,
                        temporal_coherence=tcoh, incidence=inc, azimuth=az if az is not None else np.zeros_like(inc), height=hgt)
    json.dump({k: (v.decode() if isinstance(v, bytes) else (v.item() if hasattr(v, 'item') else str(v))) for k, v in attrs.items()},
              open(f'{out}/attrs.json', 'w'), default=str)
    json.dump(dates, open(f'{out}/dates.json', 'w'))
    # full time series only near structures (60 m deck buffer + 300 m ground ring)
    try:
        from shapely import wkt as WKT
        from shapely.ops import unary_union
        from rasterio.features import geometry_mask
        from rasterio.transform import from_origin
        from pyproj import Transformer
        city = stack.split('-')[0]
        x0, y0 = float(attrs['X_FIRST']), float(attrs['Y_FIRST']); dx, dy = float(attrs['X_STEP']), float(attrs['Y_STEP'])
        epsg = int(attrs.get('EPSG', 0)) or None
        inv = json.load(open('inventory.json'))[city]
        geoms = [WKT.loads(s['wkt']) for s in inv]
        src = inv[0]['epsg'] if inv else None
        if epsg and src and epsg != src:
            tr = Transformer.from_crs(src, epsg, always_xy=True)
            from shapely.ops import transform as T
            geoms = [T(tr.transform, g) for g in geoms]
        near = unary_union([g.buffer(300) for g in geoms])
        m = ~geometry_mask([near.__geo_interface__], (H, W), from_origin(x0, y0, dx, -dy), all_touched=True)
        idx = np.flatnonzero(m.ravel())
        np.savez_compressed(f'{out}/ts_near_structures.npz', idx=idx, shape=(H, W), ts_mm=(Y[:, idx] * 1000).astype(np.float32))
        log(stack, 'kept time series for', idx.size, 'pixels near structures')
    except Exception as e:
        log(stack, 'structure time-series extraction skipped:', repr(e)[:200])
    shutil.copy(f'{w}/{stack}.cfg', out)
    for f in glob.glob(f'{w}/pic/*.png')[:6]:
        shutil.copy(f, out)

if __name__ == '__main__':
    for stack in ORDER:
        if os.path.exists(f'results/{stack}/DONE'):
            continue
        log('=== strip', stack)
        if inversion_finished(f'work/{stack}'):
            start = 2; log(stack, 'resuming after the inversion step')
        elif os.path.exists(f'work/{stack}/inputs/ifgramStack.h5') and not os.path.isdir(f'clip/{stack}'):
            start = 1; log(stack, 'resuming after the load step')
        else:
            start = 0; n, nfail = fetch(stack)
        w = mintpy(stack, start=start)
        if w is None:
            log('leaving inputs of', stack, 'in place for inspection; stopping'); sys.exit(3)
        summarise(stack, w)
        shutil.rmtree(f'clip/{stack}', ignore_errors=True); shutil.rmtree(w, ignore_errors=True)
        open(f'results/{stack}/DONE', 'w').write(time.strftime('%Y-%m-%d %H:%M UTC'))
        log('=== done', stack, f'free {free_gb():.2f} GB')
    log('ALL STRIPS DONE')
