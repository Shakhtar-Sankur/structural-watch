"""City report for Houston and Mexico City from NASA OPERA DISP-S1 (engineering_opera.py results)."""
import sys, json, os, html, time, re, numpy as np
from pyproj import Transformer
src = open('report.py').read(); css = re.search(r'css = """(.*?)"""', src, re.S).group(1) + ".lead{font-size:12pt}"
e = lambda x: html.escape(str(x)); R = 'results'; OUT = 'report/cities'; os.makedirs(OUT, exist_ok=True)
NAME = {'houston': 'Houston', 'mexicocity': 'Mexico City'}
for c in sys.argv[1:]:
    S = json.load(open(f'{R}/{c}-structures.json')); d = np.load(f'{R}/opera_{c}.npz')
    V = d['vel_mm_yr'].astype(float); ok = (d['mean_temporal_coherence'] >= S['coherence_min']) & np.isfinite(V)
    med = float(np.median(V[ok])); Vr = V - med
    B = np.load(f'osm/{c}_buildings.npz'); tr = Transformer.from_crs(4326, int(d['epsg']), always_xy=True)
    bx, by = tr.transform(B['lon'], B['lat']); xs, ys = d['x'], d['y']
    j = np.round((bx - xs[0]) / (xs[1] - xs[0])).astype(int); i = np.round((by - ys[0]) / (ys[1] - ys[0])).astype(int)
    inside = (i >= 0) & (i < V.shape[0]) & (j >= 0) & (j < V.shape[1])
    rel = np.full(len(bx), np.nan); ii, jj = i[inside], j[inside]
    good = ok[ii, jj]; rel[np.flatnonzero(inside)[good]] = Vr[ii[good], jj[good]]
    nb, nr = int(inside.sum()), int(np.isfinite(rel).sum()); s10, s20 = int((rel <= -10).sum()), int((rel <= -20).sum())
    seen = [o for o in S['structures'] if o['stretches']]
    flag = sorted([(o['name'] or o['cls'], x) for o in seen for x in o['stretches'] if abs(x['diff']) >= 2 and abs(x['diff']) > 3 * max(x['se'], 0.3)], key=lambda t: t[1]['diff'])
    sink5 = sorted([(o['name'] or o['cls'], x) for o in seen for x in o['stretches'] if x['ground'] <= -5], key=lambda t: t[1]['ground'])
    yrs = sorted((o['years_to_aashto_0_004'], o['name'] or o['cls']) for o in seen if o['years_to_aashto_0_004'])
    dates = [str(x) for x in d['dates']]; nm = NAME[c]
    H = [f'<!doctype html><html><head><meta charset="utf-8"><title>Structural Watch: {nm}</title><style>{css}</style></head><body>']
    H.append(f'<div class="kick">Strovia Group · Structural Watch · {time.strftime("%B %Y")}</div><h1>{nm}: ground and structure movement, 2021–2026</h1>')
    H.append(f'<p class="muted">Source: NASA OPERA DISP-S1 surface displacement, {len(dates)} dates from {dates[0][:4]}-{dates[0][4:6]} to {dates[-1][:4]}-{dates[-1][4:6]}, 30 m pixels; one viewing direction, line of sight; {ok.mean():.0%} of pixels reliable (mean temporal coherence ≥ {S["coherence_min"]}).</p>')
    H.append('<div class="box"><b>Screening results only, never a safety rating.</b> They show where movement is measurable and how it compares with published limits; only a qualified engineer\'s inspection can judge a structure.</div>')
    H.append('<div class="box"><b>Built on NASA&rsquo;s own processing.</b> For this city Structural Watch uses NASA&rsquo;s published OPERA ground-motion product instead of its own radar processing; the stretches, tests and limits are the same as for the other cities. Rates are along the satellite&rsquo;s line of sight (not converted to vertical) and relative to the city median'
             + ('. Much of the valley is sinking, so &ldquo;faster than&rdquo; below means faster than the city median, not an absolute rate.' if c == 'mexicocity' else '.') + ' No time series are shown, because the product used here gives rates only.</div>')
    H.append('<h2>Key findings</h2><ul>')
    H.append(f'<li>{len(seen)} of {len(S["structures"])} mapped bridges, flyovers and viaducts have reliable readings ({sum(len(o["stretches"]) for o in seen)} stretches).</li>')
    H.append(f'<li>{len(flag)} stretch{"es" if len(flag) != 1 else ""} move 2 mm per year or more differently from the ground around them.</li>')
    if yrs: H.append(f'<li>Shortest time to the AASHTO angular-distortion limit at current rates: about {yrs[0][0]} years ({e(yrs[0][1])}).</li>')
    H.append(f'<li>{len(sink5)} stretch{"es" if len(sink5) != 1 else ""} stand on ground sinking more than 5 mm per year faster than the city median.</li>')
    H.append(f'<li>{nb:,} buildings in the area, {nr:,} with a reliable reading; {s10:,} stand on ground sinking more than 10 mm per year faster than the city median ({s20:,} more than 20).</li></ul>')
    if os.path.exists(f'{R}/opera_{c}_map.png'): H.append(f'<h2 class="pb">Map</h2><img class="map" src="../../{R}/opera_{c}_map.png">')
    if flag:
        H.append('<h2 class="pb">Stretches that move differently from their ground</h2><table><tr><th>Structure</th><th>Location</th><th class="n">Structure</th><th class="n">Ground</th><th class="n">Difference (mm/yr)</th></tr>')
        for n, x in flag: H.append(f'<tr><td>{e(n)}</td><td>{x["lat"]:.4f}, {x["lon"]:.4f}</td><td class="n">{x["deck"]:+.1f}</td><td class="n">{x["ground"]:+.1f}</td><td class="n">{x["diff"]:+.1f} ± {x["se"]:.1f}</td></tr>')
        H.append('</table>')
    if sink5:
        H.append('<h2>Structures on fast-sinking ground (more than 5 mm/yr faster than the city median)</h2><table><tr><th>Structure</th><th>Location</th><th class="n">Ground</th><th class="n">Structure</th></tr>')
        for n, x in sink5[:25]: H.append(f'<tr><td>{e(n)}</td><td>{x["lat"]:.4f}, {x["lon"]:.4f}</td><td class="n">{x["ground"]:+.1f}</td><td class="n">{x["deck"]:+.1f}</td></tr>')
        H.append('</table>' + (f'<p class="small muted">The {len(sink5) - 25} further stretches are in the data file.</p>' if len(sink5) > 25 else ''))
    H.append('<h2>How to read this</h2><p class="small">Each structure is cut into stretches of about 500 m and compared with the ground 100–300 m away, using only reliable pixels. The engineering comparison uses the AASHTO deemed-to-satisfy limit for multi-span continuous bridges (angular distortion 0.004) with 500 m stretches as a proxy for spans. &ldquo;footway&rdquo; marks a mapped footbridge without a name. Full method, checks and limits are in the Structural Watch technical report.</p>')
    H.append('<p class="small muted">Contains NASA OPERA DISP-S1 data (NASA JPL / ASF DAAC), derived from Copernicus Sentinel-1 data (ESA). Structures and buildings: Overture Maps Foundation, including OpenStreetMap data (© OpenStreetMap contributors, ODbL).</p></body></html>')
    open(f'{OUT}/{c}.html', 'w').write('\n'.join(H))
    print(c, 'html written; buildings', nb, 'reliable', nr, 'sink>10', s10, '>20', s20, 'flagged', len(flag), 'sink5', len(sink5), 'median', round(med, 1))
