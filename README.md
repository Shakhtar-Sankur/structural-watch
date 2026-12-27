# Structural Watch: ground and structure movement in Indian cities from satellite radar

Structural Watch measures how the ground, and the mapped bridges, flyovers and metro lines on it, moved between 2021 and 2026.
It uses free Copernicus Sentinel-1 radar (processed with NASA ASF HyP3 and MintPy) and NASA OPERA displacement products,
then compares the movement with published tolerable limits.

> Screening only, never a safety rating. It does not replace inspection by a qualified engineer.

## Findings so far (27 December 2026; 9 of 14 radar strips processed)
- **No mapped structure is close to the AASHTO angular-distortion limit (0.004)** at its current rate. The shortest time to
  reach it is about 118 years (Bijwasan Railway Flyover, Delhi).
- **Largest sinking area: Kapashera, south-west Delhi** (28.528°N, 77.081°E, near the airport). About 257 hectares are sinking at a median
  53 mm/yr, and up to 118 mm/yr. A peer-reviewed study for 2014–2020 found more than 11 cm/yr there from groundwater pumping (Garg et al.,
  *Scientific Reports*, 2022), so the sinking appears to have slowed, though the methods and periods differ.
- **1,176,490 buildings in six cities were screened, and 964,089 have a reliable reading. 15,043 stand on ground sinking faster than
  10 mm/yr**, most of them in Delhi and none in Hyderabad.
- Several structures move differently from the ground around them. Their time series show that some are new structures
  settling after construction rather than ongoing movement.

| city | radar directions | structures with readings | stretches flagged | buildings on ground sinking >10 mm/yr |
|---|---|---|---|---|
| Bhubaneswar | 2 | 15 of 34 | 4 | 1,425 |
| Delhi | 2 | 27 of 83 | 19 | 8,079 |
| Kolkata | 2 | 17 of 67 | 3 | 519 |
| Mumbai | 1 | 44 of 113 | 2 | 4,987 |
| Bengaluru | 1 | 14 of 21 | 3 | 33 |
| Hyderabad | 1 | 16 of 33 | 0 | 0 |

Comparison cities from NASA OPERA: Houston and Mexico City (`reports/cities/`).

**Hyderabad (added 27 December 2026)** uses all 451 radar comparisons, 160 images from July 2021 to December 2026. Its limits:
- The satellite saw the city from one direction only, so sideways movement could look vertical.
- 17 of its 33 mapped structures have no reliable reading.
- GPS neither confirms nor contradicts it. The one public station (HYDE) rises 5.8 mm/yr in a global frame, with a shift of about
  16 mm in mid-2025; the radar shows +0.6 mm/yr there relative to the city median. The two use different baselines.

The technical report is dated 24 December and still describes Hyderabad as interim.

## Contents
| path | what |
|---|---|
| `reports/Strovia-Structural-Watch-Technical-Report-DRAFT.pdf` | method, validation, limits, all results (18 pages) |
| `reports/cities/` | one report per city |
| `opendata/<city>.zip` | vertical and east–west rates (GeoTIFF, 20 m), temporal coherence, and structure stretches (CSV/GeoJSON) with their own README |
| `code/` | the pipeline: HyP3 job planning and download (`plan*.py`, `submit*.py`, `sw_download.py`), time series (`sw_pipeline.py`), structures and engineering checks (`segments.py`, `engineering*.py`), building exposure (`exposure.py`, `buildings_fetch*.py`), GNSS checks (`gnss_*.py`), NASA OPERA cities (`opera_*.py`), reports and open data (`report.py`, `cityreport.py`, `opendata.py`) |

Inputs are not included (radar stacks are many GB). HyP3 needs your own Earthdata login.

## Licences
- **Code:** MIT.
- **GeoTIFFs:** CC BY 4.0, Strovia Group (Hyderabad: Sankur Kundu). They contain modified Copernicus Sentinel data 2021–2026 (ESA).
- **Structure stretches:** ODbL 1.0 (geometry from Overture Maps, including © OpenStreetMap contributors).
