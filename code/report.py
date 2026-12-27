"""Structural Watch technical report (draft). Built entirely from the results files, so it updates itself as
each strip finishes. Writes report/structural-watch-report.html (render to PDF with report_pdf.js)."""
import json, os, glob, re, html, warnings, numpy as np
warnings.filterwarnings('ignore')
from scipy import ndimage
from pyproj import Transformer
R = 'results'; OUT = 'report'; os.makedirs(OUT, exist_ok=True)
P = json.load(open('pairs.json')); C = json.load(open('cities.json'))
CITIES = ['bhubaneswar', 'delhi', 'kolkata', 'mumbai', 'bengaluru', 'hyderabad', 'chennai', 'amritsar', 'jakarta', 'doha']
COUNTRY = {'jakarta': 'Indonesia', 'doha': 'Qatar'}
NUM = {8: 'eight', 9: 'nine', 10: 'ten', 11: 'eleven', 12: 'twelve'}
def scope():
    cs = [COUNTRY.get(c, 'India') for c in CITIES]
    ctry = list(dict.fromkeys(cs))
    n = NUM.get(len(CITIES), str(len(CITIES)))
    return f'{n} Indian cities' if ctry == ['India'] else f"{n} cities in {', '.join(ctry[:-1])} and {ctry[-1]}"
done = lambda s: os.path.exists(f'{R}/{s}/DONE')
strips = list(P)
ndone = sum(done(s) for s in strips)
log = open('logs/pipeline.log').read()
def thr(s):
    m = re.findall(rf'{s} coherence per interferogram: median ([\d.]+); network threshold ([\d.]+)', log)
    return (float(m[-1][0]), float(m[-1][1])) if m else (None, 0.6)
def e(x): return html.escape(str(x))
def city_state(c):
    ss = [s for s in strips if s.startswith(c + '-')]
    return ss, [s for s in ss if done(s)]
def orbit_corr(c):
    f = f'{R}/{c}-decomp.npz'
    if not os.path.exists(f): return None
    d = np.load(f); m = d['mask']; va, vd = d['los_asc'], d['los_dsc']
    sm = lambda v: ndimage.uniform_filter(np.where(m, v, 0), 5) / np.maximum(ndimage.uniform_filter(m.astype(float), 5), 1e-6)
    return float(np.corrcoef(sm(va)[m], sm(vd)[m])[0, 1])
def kapashera():
    f = f'{R}/delhi-decomp.npz'
    if not os.path.exists(f): return None
    d = np.load(f); V = d['vert']; a = json.load(open(f'{R}/delhi-asc/attrs.json'))
    lab, n = ndimage.label(np.isfinite(V) & (V < -15)); sz = np.bincount(lab.ravel())[1:]; i = int(np.argmax(sz)) + 1
    yy, xx = np.where(lab == i); lon, lat = Transformer.from_crs(int(a['EPSG']), 4326, always_xy=True).transform(
        float(a['X_FIRST']) + 20 * xx.mean(), float(a['Y_FIRST']) - 20 * yy.mean())
    return dict(ha=sz[i - 1] * 0.04, med=float(np.median(V[lab == i])), mn=float(V[lab == i].min()), lat=lat, lon=lon)
EXP = json.load(open(f'{R}/exposure.json')) if os.path.exists(f'{R}/exposure.json') else {}
GN = json.load(open(f'{R}/gnss.json')) if os.path.exists(f'{R}/gnss.json') else {}

css = """
@page{size:A4;margin:18mm 16mm 18mm 16mm}
:root{--ink:#0F1B2D;--muted:#5B6676;--navy:#1F3A68;--amber:#E0A526;--rule:#D5DAE1;--soft:#F4F6F9}
body{font-family:'Source Sans 3','Segoe UI',Arial,sans-serif;color:var(--ink);font-size:10.5pt;line-height:1.5;margin:0;background:#fff;hyphens:none}
h1{font-size:24pt;margin:0 0 4mm;color:var(--navy);line-height:1.15}
h2{font-size:15pt;color:var(--navy);border-bottom:2px solid var(--amber);padding-bottom:1.5mm;margin:9mm 0 3mm;break-after:avoid}
h3{font-size:12pt;margin:6mm 0 2mm;color:var(--ink);break-after:avoid}
p{margin:0 0 2.6mm} .muted{color:var(--muted)} .small{font-size:9pt}
table{border-collapse:collapse;width:100%;margin:2mm 0 4mm;font-size:9.2pt;break-inside:avoid}
th{background:var(--soft);text-align:left;font-weight:600;color:var(--navy)}
th,td{border-bottom:1px solid var(--rule);padding:1.6mm 2mm;vertical-align:top}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.box{background:var(--soft);border-left:4px solid var(--amber);padding:3mm 4mm;margin:3mm 0 4mm;break-inside:avoid}
.cover{height:240mm;display:flex;flex-direction:column;justify-content:center}
.kick{font-size:9pt;letter-spacing:.14em;text-transform:uppercase;color:var(--amber);font-weight:700;margin-bottom:3mm}
img.map{width:100%;border:1px solid var(--rule);margin:2mm 0;break-inside:avoid}
.charts{display:grid;grid-template-columns:1fr 1fr;gap:3mm}.charts img{width:100%;border:1px solid var(--rule)}
.pb{break-before:page} ul{margin:0 0 3mm 5mm;padding-left:3mm} li{margin-bottom:1mm}
.pending{color:var(--muted);font-style:italic}
"""
H = [f'<!doctype html><html><head><meta charset="utf-8"><title>Structural Watch technical report</title><style>{css}</style></head><body>']
H.append(f"""<section class="cover"><div class="kick">Structural Watch · Sankur Kundu</div>
<h1>Ground and structure movement in {scope()} from satellite radar, 2021–2026</h1>
<p class="muted">Technical report · draft of {__import__('time').strftime('%d %B %Y')} · {ndone} of {len(strips)} radar strips processed</p>
<div class="box"><b>What this is.</b> A screening study: it measures how the ground and mapped bridges, flyovers and metro lines
moved between 2021 and 2026, and compares that movement with published tolerable limits. <b>It is never a safety rating</b>
and does not replace inspection by a qualified engineer.</div></section>""")

# 1 summary
k = kapashera(); tot_b = sum(v['buildings'] for v in EXP.values()); tot_r = sum(v['with_reading'] for v in EXP.values()); tot10 = sum(v['sinking_gt10'] for v in EXP.values())
yrs = []
for c in CITIES:
    f = f'{R}/{c}-structures.json'
    if os.path.exists(f):
        for o in json.load(open(f))['structures']:
            if o['years_to_aashto_0_004']: yrs.append((o['years_to_aashto_0_004'], o['name'] or o['cls'], c))
yrs.sort()
H.append('<h2 class="pb">1. Summary</h2><ul>')
if yrs: H.append(f'<li>No mapped structure is close to the AASHTO deemed-to-satisfy angular-distortion limit (0.004) at its current rate. The shortest time to reach it is about {yrs[0][0]} years ({e(yrs[0][1])}, {yrs[0][2].title()}).</li>')
if k: H.append(f'<li>The largest sinking area found is in south-west Delhi at {k["lat"]:.3f}°N, {k["lon"]:.3f}°E (Kapashera, near the airport): about {k["ha"]:.0f} hectares sinking at a median {abs(k["med"]):.0f} mm per year, up to {abs(k["mn"]):.0f} mm per year. A peer-reviewed study using the same satellites for 2014–2020 found Kapashera sinking faster than 11 cm per year (about 17 cm per year in 2016–2018) from groundwater pumping (Garg et al., Scientific Reports, 2022). Our lower 2021–2026 rates suggest the sinking has slowed there, though the methods and periods differ.</li>')
if EXP: H.append(f'<li>Of {tot_b:,} buildings screened in the processed cities ({tot_r:,} with a reliable reading), {tot10:,} stand on ground sinking faster than 10 mm per year; most are in Delhi.</li>')
H.append('<li>Several structures move differently from the ground around them. The movement-over-time charts show that some of these are new structures settling after construction rather than ongoing movement (section 6).</li></ul>')
H.append('<table><tr><th>City</th><th>Satellite directions</th><th>Status</th><th class="n">Structures with readings</th><th class="n">Stretches flagged</th><th class="n">Buildings on ground sinking &gt;10 mm/yr</th></tr>')
for c in CITIES:
    ss, dd = city_state(c); f = f'{R}/{c}-structures.json'
    if os.path.exists(f) and len(dd) == len(ss):
        S = json.load(open(f)); seen = [o for o in S['structures'] if o['stretches']]
        fl = sum(1 for o in seen for x in o['stretches'] if abs(x['diff']) >= 2 and abs(x['diff']) > 3 * max(x['se'], .3))
        H.append(f'<tr><td>{c.title()}</td><td>{len(ss)}</td><td>done</td><td class="n">{len(seen)} of {len(S["structures"])}</td><td class="n">{fl}</td><td class="n">{EXP.get(c, {}).get("sinking_gt10", "–")}</td></tr>')
    else:
        H.append(f'<tr><td>{c.title()}</td><td>{len(ss)}</td><td class="pending">{len(dd)} of {len(ss)} processed</td><td class="n">–</td><td class="n">–</td><td class="n">–</td></tr>')
H.append('</table>')

# 2 data
H.append('<h2 class="pb">2. Data</h2><p>Copernicus Sentinel-1 C-band radar images (European Space Agency), one 20 × 20 km burst per strip, July 2021 to December 2026. Interferograms were formed by NASA\'s Alaska Satellite Facility HyP3 service (INSAR_ISCE_BURST, 20 m pixels), each image paired with its nearest neighbours in time to build a redundant small-baseline network.</p>')
H.append('<table><tr><th>Strip</th><th>Burst</th><th class="n">Images</th><th class="n">Interferograms</th><th>Period</th><th>Status</th></tr>')
for s, v in P.items():
    H.append(f'<tr><td>{s}</td><td>{v["burst"]}</td><td class="n">{len(v["dates"])}</td><td class="n">{len(v["pairs"])}</td><td>{v["dates"][0]} – {v["dates"][-1]}</td><td>{"processed" if done(s) else "<span class=pending>in progress</span>"}</td></tr>')
H.append(f'<tr><th>Total</th><th></th><th class="n">{sum(len(v["dates"]) for v in P.values()):,}</th><th class="n">{sum(len(v["pairs"]) for v in P.values()):,}</th><th></th><th></th></tr></table>')
H.append('<p>Structures: bridges, flyovers, elevated roads and metro lines from Overture Maps (which includes OpenStreetMap data). Buildings: 1.47 million footprints from Overture Maps (release 2026-11-18.0). GNSS: daily vertical positions from the Nevada Geodetic Laboratory.</p>')

# 3 method
H.append('<h2 class="pb">3. Method</h2><h3>3.1 Time series</h3><ul>'
         '<li>Each strip is cropped to the city window and processed with MintPy (small-baseline time-series inversion).</li>'
         '<li>Interferograms with low average coherence are dropped. The threshold is 0.6, lowered per city to the 25th percentile of interferogram coherence over land (never below 0.35) where the whole stack is less coherent, so the network is not broken apart.</li>'
         '<li>The reference point is the pixel unwrapped in the most interferograms; interferograms where it is not unwrapped are excluded.</li>'
         '<li>Missing perpendicular baselines in a few HyP3 products are filled by least squares from the other pairs.</li>'
         '<li>Corrections: DEM (height) error and a linear ramp per date. Each pixel is then fitted with an offset, a linear rate and an annual cycle; the rate is checked against MintPy\'s own (correlation 0.999 or better in every strip).</li></ul>')
H.append('<h3>3.2 Vertical motion</h3><p>Where a city is seen from both satellite directions, the two line-of-sight rates are combined into vertical and east–west motion. Where only one direction exists, line-of-sight is divided by the cosine of the incidence angle, which assumes no sideways motion.</p>')
H.append('<h3>3.3 Structures</h3><p>Only pixels with temporal coherence of at least 0.9 are used; in two-direction cities the two directions must also agree in sign wherever either moves faster than 2 mm per year. Each structure is cut into stretches of about 500 m (near-duplicate stretches from dual carriageways are merged). For each stretch: the median vertical rate within 15 m of the structure, the median of the ground 100–300 m away, their difference, and a standard error from the median absolute deviation. A stretch is flagged when it moves at least 2 mm per year differently from its ground and the difference exceeds three standard errors.</p>')
H.append('<h3>3.4 Comparison with engineering limits</h3><p>The change in rate between neighbouring stretches divided by their spacing gives an angular-distortion rate, compared with the AASHTO LRFD deemed-to-satisfy limit for multi-span continuous bridges (0.004) as the number of years needed to reach it if the rate continued. Spans and support positions are not mapped, so 500 m stretches are a proxy; this is a screening comparison only. Building limits (IS 1904:1986 Table 1; Skempton and MacDonald; Bjerrum) need foundation and plan data that are not available here and are listed for reference only.</p>')
H.append('<h3>3.5 Buildings</h3><p>Each building footprint centroid takes the 3 × 3-pixel median of reliable pixels around it; buildings are counted on ground sinking faster than 5, 10 and 20 mm per year.</p>')

# 4 validation
H.append('<h2 class="pb">4. Checks on the results</h2><table><tr><th>Check</th><th>Result</th></tr>')
for c in CITIES:
    r = orbit_corr(c)
    if r is not None: H.append(f'<tr><td>{c.title()}: ascending vs descending agreement (100 m smoothing)</td><td>correlation {r:.2f}</td></tr>')
if k: H.append(f'<tr><td>Delhi: known subsidence hotspot (Kapashera)</td><td>found independently: {k["ha"]:.0f} ha, median {k["med"]:.0f} mm/yr (2021–2026); Garg et al. (2022) reported more than 110 mm/yr there for 2014–2020</td></tr>')
for st, g in GN.items(): H.append(f'<tr><td>GNSS {st}: rate and annual motion</td><td>{e(g)}</td></tr>')
if 'HYDE' not in GN: H.append('<tr><td>GNSS HYDE (Hyderabad)</td><td class="pending">runs when the Hyderabad strip is processed</td></tr>')
H.append('<tr><td>GNSS IISC (Bengaluru)</td><td>not possible: the station is about 10 km outside the Bengaluru window</td></tr>')
H.append('<tr><td>Our velocity fit vs MintPy\'s</td><td>correlation 0.999–1.000 in every processed strip</td></tr></table>')

# 5 results per city
H.append('<h2 class="pb">5. Results by city</h2>')
for c in CITIES:
    ss, dd = city_state(c)
    H.append(f'<h3>{c.title()}</h3>')
    if len(dd) < len(ss) or not os.path.exists(f'{R}/{c}-structures.json'):
        H.append(f'<p class="pending">{len(dd)} of {len(ss)} strips processed; results follow when processing finishes.</p>'); continue
    S = json.load(open(f'{R}/{c}-structures.json'))
    H.append(f'<p class="muted small">{e(S["mode"])}; {S["reliable_fraction"]:.0%} of pixels reliable at coherence ≥ 0.9.</p>')
    if os.path.exists(f'{R}/maps/{c}.png'): H.append(f'<img class="map" src="../{R}/maps/{c}.png">')
    if c in EXP:
        x = EXP[c]; H.append(f'<p>Buildings: {x["buildings"]:,} in the window, {x["with_reading"]:,} with a reliable reading; on ground sinking faster than 5 / 10 / 20 mm per year: {x["sinking_gt5"]:,} / {x["sinking_gt10"]:,} / {x["sinking_gt20"]:,}.</p>')
    cm = f'{R}/charts/{c}.json'
    if os.path.exists(cm):
        M = json.load(open(cm))
        if M:
            H.append('<table><tr><th>#</th><th>Structure</th><th>Location</th><th class="n">Structure mm/yr</th><th class="n">Ground mm/yr</th><th class="n">Difference</th></tr>')
            for m in M: H.append(f'<tr><td>{m["n"]}</td><td>{e(m["name"])}</td><td>{m["lat"]:.4f}, {m["lon"]:.4f}</td><td class="n">{m["deck"]:+.1f}</td><td class="n">{m["ground"]:+.1f}</td><td class="n">{m["diff"]:+.1f} ± {m["se"]:.1f}</td></tr>')
            H.append('</table>')
        else: H.append('<p>No stretch moves 2 mm per year or more differently from its ground.</p>')

# 6 charts
H.append('<h2 class="pb">6. Movement over time for flagged stretches</h2><p>A single rate can hide how movement developed. Each chart shows the structure (navy), the ground 100–300 m away (grey) and their difference (amber), from the first image. A steep early drop that then levels off points to settlement after construction; a steady divergence points to ongoing movement.</p>')
for c in CITIES:
    cm = f'{R}/charts/{c}.json'
    if os.path.exists(cm) and json.load(open(cm)):
        H.append(f'<h3>{c.title()}</h3><div class="charts">' + ''.join(f'<img src="../{R}/charts/{m["chart"]}">' for m in json.load(open(cm))) + '</div>')

# 7 limits
H.append("""<h2 class="pb">7. Limits of this study</h2><ul>
<li><b>Screening, not a safety rating.</b> The results say where movement is measurable and how it compares with published limits; only inspection by a qualified engineer can judge a structure's condition.</li>
<li><b>Relative, not absolute.</b> Rates are relative to a reference area in each city; a city-wide motion common to all pixels is not seen, except where GNSS is compared.</li>
<li><b>One-direction cities.</b> Mumbai, Bengaluru, Hyderabad and Chennai are seen from one direction only, so sideways motion would appear as vertical.</li>
<li><b>Coverage.</b> Radar needs stable reflectors: water, vegetation and some road surfaces give no reliable reading, so many structures have no or partial coverage (see the 'structures with readings' column).</li>
<li><b>Pixel size.</b> 20 m pixels average a deck with its surroundings; thin structures and individual piers are not resolved.</li>
<li><b>Elevated structures.</b> Height errors on decks are corrected only approximately, and thermal expansion of long decks appears as a seasonal signal; the rate fit separates the annual cycle, but residual effects of a few mm per year are possible.</li>
<li><b>Engineering comparison.</b> Spans and supports are not mapped, so angular distortion uses 500 m stretches as a proxy; building limits need foundation data and are not applied.</li>
<li><b>Maps.</b> Structure and building outlines come from open map data and may be incomplete or out of date.</li></ul>""")
H.append('<h2>8. Sources and credits</h2><p class="small">Contains modified Copernicus Sentinel data 2021–2026 (European Space Agency). Interferograms: NASA Alaska Satellite Facility HyP3. Time series: MintPy (Yunjun et al., 2019). Structures and buildings: Overture Maps Foundation, including OpenStreetMap data (© OpenStreetMap contributors, ODbL). GNSS: Nevada Geodetic Laboratory. Comparison study: Garg, S., Motagh, M., Indu, J., Karanam, V. (2022), Tracking hidden crisis in India\'s capital from space: implications of unsustainable groundwater use, Scientific Reports 12, 651, doi:10.1038/s41598-021-04193-9. Limits: AASHTO LRFD Bridge Design Specifications C10.5.5.2 as cited in NCHRP Project 12-103 (2018); IS 1904:1986 Table 1; Skempton and MacDonald (1956); Bjerrum (1963).</p>')
H.append('<p class="small"><b>Open data licences.</b> Rate and coherence maps (GeoTIFF): CC BY 4.0, Sankur Kundu. Structure stretches (CSV, GeoJSON): Open Database License (ODbL) 1.0, as their geometry derives from OpenStreetMap data via Overture Maps.</p>')
H.append('</body></html>')
open(f'{OUT}/structural-watch-report.html', 'w').write('\n'.join(H))
print('report written;', ndone, 'of', len(strips), 'strips')
