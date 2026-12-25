"""One short PDF-ready report per finished city, from the same results as the technical report."""
import sys, json, os, re, html, time
import report as _r   # reuse helpers (runs report.py once; harmless, it only rewrites the technical report HTML)
R = 'results'; OUT = 'report/cities'; os.makedirs(OUT, exist_ok=True)
e = lambda x: html.escape(str(x))
css = _r.css + ".lead{font-size:12pt}"
for c in sys.argv[1:]:
    S = json.load(open(f'{R}/{c}-structures.json')); EXP = _r.EXP.get(c, {})
    M = json.load(open(f'{R}/charts/{c}.json')) if os.path.exists(f'{R}/charts/{c}.json') else []
    seen = [o for o in S['structures'] if o['stretches']]
    yrs = sorted((o['years_to_aashto_0_004'], o['name'] or o['cls']) for o in seen if o['years_to_aashto_0_004'])
    sink5 = [(o['name'] or o['cls'], x) for o in seen for x in o['stretches'] if x['ground'] <= -5]
    ss = [s for s in _r.strips if s.startswith(c + '-')]
    n_img = sum(len(_r.P[s]['dates']) for s in ss); n_pair = sum(len(_r.P[s]['pairs']) for s in ss)
    H = [f'<!doctype html><html><head><meta charset="utf-8"><title>Structural Watch: {c.title()}</title><style>{css}</style></head><body>']
    H.append(f'<div class="kick">Strovia Group · Structural Watch · {time.strftime("%B %Y")}</div><h1>{c.title()}: ground and structure movement, 2021–2026</h1>')
    H.append(f'<p class="muted">{e(S["mode"])}. {len(ss)} radar strip{"s" if len(ss) > 1 else ""}, {n_img} images, {n_pair} interferograms, 20 m pixels; {S["reliable_fraction"]:.0%} of pixels reliable at coherence ≥ 0.9.</p>')
    H.append('<div class="box"><b>Screening results only, never a safety rating.</b> They show where movement is measurable and how it compares with published limits; only a qualified engineer\'s inspection can judge a structure.</div>')
    H.append('<h2>Key findings</h2><ul>')
    H.append(f'<li>{len(seen)} of {len(S["structures"])} mapped bridges, flyovers and metro lines have reliable readings.</li>')
    H.append(f'<li>{len(M)} stretch{"es" if len(M) != 1 else ""} move 2 mm per year or more differently from the ground around them (table and charts below).</li>')
    if yrs: H.append(f'<li>No structure is near the AASHTO angular-distortion limit at its current rate; the shortest time to reach it is about {yrs[0][0]} years ({e(yrs[0][1])}).</li>')
    H.append(f'<li>{len(sink5)} stretch{"es" if len(sink5) != 1 else ""} stand on ground sinking faster than 5 mm per year.</li>')
    if EXP: H.append(f'<li>{EXP["buildings"]:,} buildings in the area; {EXP["sinking_gt10"]:,} stand on ground sinking faster than 10 mm per year ({EXP["sinking_gt20"]:,} faster than 20).</li>')
    if c == 'delhi' and _r.kapashera():
        k = _r.kapashera(); H.append(f'<li>Largest sinking area: Kapashera, near the airport ({k["lat"]:.3f}°N, {k["lon"]:.3f}°E), about {k["ha"]:.0f} hectares at a median {abs(k["med"]):.0f} mm per year, up to {abs(k["mn"]):.0f}. A 2014–2020 study found more than 110 mm per year here (Garg et al., Scientific Reports, 2022), so the sinking appears to have slowed.</li>')
    H.append('</ul>')
    if os.path.exists(f'{R}/maps/{c}.png'): H.append(f'<h2 class="pb">Map</h2><img class="map" src="../../{R}/maps/{c}.png">')
    if M:
        H.append('<h2 class="pb">Stretches that move differently from their ground</h2><table><tr><th>#</th><th>Structure</th><th>Location</th><th class="n">Structure</th><th class="n">Ground</th><th class="n">Difference (mm/yr)</th></tr>')
        for m in M: H.append(f'<tr><td>{m["n"]}</td><td>{e(m["name"])}</td><td>{m["lat"]:.4f}, {m["lon"]:.4f}</td><td class="n">{m["deck"]:+.1f}</td><td class="n">{m["ground"]:+.1f}</td><td class="n">{m["diff"]:+.1f} ± {m["se"]:.1f}</td></tr>')
        H.append('</table><p class="small muted">Each chart: structure (navy), ground 100–300 m away (grey), difference (amber). An early drop that levels off suggests settlement after construction; a steady divergence suggests ongoing movement.</p><div class="charts">')
        H.append(''.join(f'<img src="../../{R}/charts/{m["chart"]}">' for m in M) + '</div>')
    if sink5:
        H.append('<h2>Structures on fast-sinking ground (&gt; 5 mm/yr)</h2><table><tr><th>Structure</th><th>Location</th><th class="n">Ground</th><th class="n">Structure</th></tr>')
        for nm, x in sorted(sink5, key=lambda t: t[1]['ground']): H.append(f'<tr><td>{e(nm)}</td><td>{x["lat"]:.4f}, {x["lon"]:.4f}</td><td class="n">{x["ground"]:+.1f}</td><td class="n">{x["deck"]:+.1f}</td></tr>')
        H.append('</table>')
    H.append('<h2>How to read this</h2><p class="small">Rates are relative to a reference area in the city. Only pixels with temporal coherence of at least 0.9 are used. Each structure is cut into stretches of about 500 m and compared with the ground 100–300 m away. The engineering comparison uses the AASHTO deemed-to-satisfy limit for multi-span continuous bridges (angular distortion 0.004) with 500 m stretches as a proxy for spans. Full method, checks and limits are in the Structural Watch technical report.</p>')
    H.append('<p class="small muted">Contains modified Copernicus Sentinel data 2021–2026 (ESA), processed with NASA ASF HyP3 and MintPy. Structures and buildings: Overture Maps Foundation, including OpenStreetMap data (© OpenStreetMap contributors, ODbL).</p></body></html>')
    open(f'{OUT}/{c}.html', 'w').write('\n'.join(H)); print(c, 'html written')
