# Oloolua Forest Interactive GIS Map & SGR Impact Analysis

An interactive web map and spatio-temporal remote sensing workflow for **Oloolua Forest** (spanning the Karen side of Nairobi County and the Ngong side of Kajiado North), assessing 2015-2026 vegetation change along the Standard Gauge Railway (SGR) corridor and ranking plantable restoration priority sites.

**[Open the Live Interactive Map](https://am-santos07.github.io/oloolua-forest-gis-map/)**

![Oloolua Forest Map Preview](oloolua_preview.png)

## Purpose
Combines visitor navigation (boundary, trails, gates, waterways, and landmarks) with a reproducible, accuracy-checked analysis of SGR-corridor vegetation loss to support conservation and restoration planning.

## Dashboard Features
- Gazetted boundary, internal trails, waterways, Standard Gauge Railway, and surrounding roads
- 16 categorized landmarks with visitor tips, search, and quick-jump buttons
- Dry-matched **2015-2026 NDVI vegetation loss** overlay, **SGR distance bands**, **30 ranked restoration priority patches** (High/Medium/Low) with clickable popups and top-10 sidebar navigation, optional **apparent gain** layer (flagged as unconfirmed), and **n = 90 validation points**
- Bidirectional sidebar and Leaflet layer-control sync, mobile-responsive collapsible menu, and Esri satellite and street basemaps

## Key Figures
| Measure | Value |
|---|---|
| Gazetted forest area (`EPSG:32737`) | 637.03 ha (rasterized clipped total: 637.02 ha) |
| Internal trails on dashboard (`path`, `track`, `unclassified`) | 21.36 km (33 clipped segments) |
| Trails used for Step 5 accessibility (`path`, `track` only) | 17.18 km (18 `path`, 3 `track` clipped) |
| Vegetation loss, 2015 vs 2026 (`dNDVI <= -0.10`) | 37.07 ha (5.8%) |
| Loss inside 20 m SGR reserve (0-20 m, cleared strip) | 9.04 ha / 82.1% (24.4% of loss; 28.3x vs >500 m) |
| Loss outside 20 m reserve (20-50 m band) | 8.55 ha / 52.4% (23.1% of loss; 18.1x vs >500 m) |
| Ranked restoration patches (`>= 0.25 ha`, excl. 20 m rail reserve) | 30 patches (23.19 ha: 3 High, 15 Medium, 12 Low) |
| Area-weighted map accuracy (`n = 90`, Olofsson et al. 2014) | 80.4% (±12.4%, 95% CI) |

## SGR Corridor Impact Analysis (Steps 1-6)

### 1. NDVI Baseline & Change Area Summary (Steps 1-3)
Cloud-masked dry-season (Jan-Feb) Landsat 8/9 Level 2 composites (30 m) were compared against 2026. The dry-matched **2015 vs 2026** pair serves as the primary baseline (whole-forest median dNDVI `-0.010`, 60 m SGR corridor median `-0.116`); the wetter **2014-2015 vs 2026** two-year baseline provides an upper-bound sensitivity check (whole-forest `-0.045`, SGR corridor `-0.163`).

| Comparison | Threshold | Loss (ha / %) | No Change (ha / %) | Apparent Gain (ha / %) | Total (ha) |
|---|---|---|---|---|---|
| 2015 vs 2026 (primary) | ±0.10 | 37.07 / 5.8% | 581.47 / 91.3% | 18.48 / 2.9% | 637.02 |
| 2015 vs 2026 | ±0.12 | 29.97 / 4.7% | 598.36 / 93.9% | 8.69 / 1.4% | 637.02 |
| 2015 vs 2026 | ±0.15 | 20.55 / 3.2% | 614.32 / 96.4% | 2.15 / 0.3% | 637.02 |
| 2014-2015 vs 2026 | ±0.10 | 62.04 / 9.7% | 568.97 / 89.3% | 6.00 / 0.9% | 637.02 |
| 2014-2015 vs 2026 | ±0.12 | 45.24 / 7.1% | 588.69 / 92.4% | 3.09 / 0.5% | 637.02 |
| 2014-2015 vs 2026 | ±0.15 | 31.03 / 4.9% | 604.90 / 95.0% | 1.09 / 0.2% | 637.02 |

### 2. Distance Bands & Outer-Edge Control (Step 4)
Evaluating 7,482 valid 30 m pixels confirms that vegetation loss is sharply concentrated along the railway corridor rather than driven by general outer-edge encroachment:

| Distance from SGR | Forest (ha) | Loss (ha) | Loss (%) | Severe `<= -0.15` (%) | Gain (%) | Median dNDVI | 2014-15 Loss (%) |
|---|---|---|---|---|---|---|---|
| 0-20 m (SGR reserve) | 11.00 | 9.04 | 82.1% | n/a | 0.6% | -0.218 | n/a |
| 20-50 m (outside) | 16.33 | 8.55 | 52.4% | n/a | 0.3% | -0.106 | n/a |
| 50-100 m | 27.17 | 2.65 | 9.8% | 5.7% | 0.6% | -0.021 | 19.7% |
| 100-250 m | 87.17 | 3.89 | 4.5% | 2.7% | 1.9% | -0.012 | 9.3% |
| 250-500 m | 165.79 | 3.48 | 2.1% | 0.7% | 4.4% | -0.011 | 6.1% |
| >500 m | 329.56 | 9.46 | 2.9% | 0.8% | 2.8% | -0.006 | 5.3% |

*Note:* Splitting the combined `0-50 m` band (`27.34 ha`, `17.59 ha` / `64.3%` loss, `47.4%` severe, `76.5%` in 2014-15, `22.2x` vs `>500 m`) separates the cleared railway strip from neighboring forest. `Severe` and `2014-15` shares were not re-split at 20 m.

**Outer-edge control (2015 vs 2026):**

| Zone | Forest (ha) | Loss (ha) | Loss (%) | Severe (%) | Median dNDVI |
|---|---|---|---|---|---|
| Near SGR (0-100 m), interior (>100 m edge) | 41.85 | 16.18 | 38.7% | 29.6% | -0.052 |
| Near SGR (0-100 m) + outer edge (0-100 m) | 12.65 | 4.05 | 32.0% | 17.1% | -0.054 |
| Mid-buffer (100-250 m from SGR) | 87.17 | 3.89 | 4.5% | 2.7% | -0.012 |
| Outer edge (0-100 m), far from SGR (>250 m) | 158.59 | 9.65 | 6.1% | 1.5% | -0.003 |
| Core interior (>100 m edge, >250 m SGR) | 336.76 | 3.29 | 1.0% | 0.4% | -0.009 |

- Pixel-level Spearman correlation: Distance to SGR vs dNDVI **`rho = +0.199`** (less loss farther from tracks); Distance to outer edge vs dNDVI **`rho = -0.061`** (affected by the SGR bisecting the forest interior).
- Within **100 m** of the SGR (8.6% of forest area), **20.24 ha** was lost (**54.6%** of all mapped vegetation loss): **9.04 ha** inside the 20 m railway reserve and **11.20 ha** outside it (**40.0%** of the `28.03 ha` loss outside the reserve).

### 3. Restoration Priority Ranking (Step 5)
Excluding the non-plantable **20 m SGR railway reserve** (`9.04 ha` of loss, 24.4%) leaves **`28.03 ha`** of plantable loss outside the reserve: **30 contiguous patches `>= 0.25 ha`** (`23.19 ha`, 82.7% of plantable loss) were ranked, while 60 smaller speckles (`< 0.25 ha`, `4.84 ha`) were excluded from formal ranking.

- **Weighted score (0-1, min-max normalized):** 40% patch area + 35% surrounding surviving forest (60 m ring) + 25% proximity to `path`/`track` trails (`17.18 km`).
- **Tiers:** High (`>= 0.65`): **3 sites, 6.92 ha** · Medium (`0.45-0.64`): **15 sites, 9.78 ha** · Low (`< 0.45`): **12 sites, 6.50 ha**.

| Rank | Tier | Score | Area (ha) | Surviving Forest (60 m) | Trail Dist. (m) | SGR Dist. (m) | Zone | Lat, Lon |
|---|---|---|---|---|---|---|---|---|
| #1 | High | 0.874 | 2.64 | 100.0% | 51.5 | 20.0 | SGR Corridor (20-100 m) | -1.354854, 36.689585 |
| #2 | High | 0.749 | 3.41 | 88.9% | 86.4 | 20.0 | SGR Corridor (20-100 m) | -1.373025, 36.705335 |
| #3 | High | 0.678 | 0.87 | 100.0% | 0.0 | 718.5 | Outer Edge (<=100 m) | -1.380632, 36.703842 |

*Scoring note:* Because most patches are surrounded by 83%-100% surviving forest, min-max scaling amplifies small differences in that factor (for example, Rank #15 is a 2.05 ha SGR-corridor site 18.2 m from a trail that scored `0.500` mainly because its 60 m surrounding forest is `82.8%`).

### 4. Blind Stratified Accuracy Validation (Step 6)
Ninety pixel centers strictly inside the boundary (7,073 eligible interior pixels; 30 per predicted class, 45 m minimum spacing attempt) were checked blind against high-resolution historical imagery in Google Earth (~2014-2016 vs latest available).

| Predicted \ Observed | Loss | No Change | Gain | Row Total |
|---|---|---|---|---|
| **Loss** | 22 | 8 | 0 | 30 |
| **No Change** | 5 | 25 | 0 | 30 |
| **Gain** | 3 | 26 | 1 | 30 |
| **Col Total** | 30 | 59 | 1 | 90 |

- **Simple sample overall accuracy:** **53.3%** (`48/90`)
- **Area-weighted overall accuracy (Olofsson et al. 2014):** **80.4% (±12.4%, 95% CI)**

| Class | Mapped (ha / weight) | n | User's Acc. | Weighted Producer's Acc. | Sample Producer's Acc. |
|---|---|---|---|---|---|
| Loss | 37.07 / 5.8% | 30 | 73.3% | 21.6% | 73.3% |
| No Change | 581.47 / 91.3% | 30 | 83.3% | 94.9% | 42.4% |
| Gain | 18.48 / 2.9% | 30 | 3.3% | 100.0%* | 100.0%* |

*\*Gain Producer's accuracy reflects a single observed Gain point (1/1) and should not be interpreted as reliable regrowth detection.*

## Data Sources
| Layer | Source |
|---|---|
| Forest boundary | Gazetted forest boundary GeoJSON (`kenya_gazetted_forest.geojson`, `OLOLUA` block) |
| Trails, waterways, railway, roads | © OpenStreetMap contributors (ODbL), extracted with OSMnx |
| Satellite imagery (change analysis) | Landsat 8/9 Level 2 Surface Reflectance dry-season (Jan-Feb) composites (2014-2026, 30 m) |
| Validation reference | Blind visual check of historical satellite imagery in Google Earth (`n = 90`) |
| Landmarks | 16 categorized point features stored in `oloolua_forest.gpkg` (`landmarks` layer) |
| Basemaps | Esri World Imagery and World Street Map |

## Repository Contents
- `oloolua_forest.ipynb`: initial OSM vector extraction and exploratory map notebook
- `oloolua_forest.gpkg`: core layers (`forest_blocks`, `roads_and_trails`, `sgr_railway`, `waterways`, `landmarks`)
- `kenya_gazetted_forest.geojson`: gazetted forest boundary input GeoJSON
- `oloolua_sgr_change_analysis.py`: SGR change, distance-band, restoration ranking, and blind validation pipeline (current script runs Step 6 sample/scoring; Steps 1-5 are preserved in Git history)
- `analysis_outputs/`: NDVI/dNDVI GeoTIFFs, change maps, CSV summaries, distance bands, ranked priority sites GeoPackage, blind validation sheet/key/KML, and confusion matrix outputs
- `build_dashboard.py`: builds the interactive dashboard HTML from `oloolua_forest.gpkg` and `analysis_outputs/`
- `index.html` / `oloolua_interactive_map.html`: published interactive web map
- `oloolua_preview.png`: static preview image

## How to Run
1. Install Python 3.11 and packages: `osmnx`, `geopandas`, `shapely`, `rasterio`, `numpy`, `pandas`, `folium`, `matplotlib`, `contextily`, `jupyter`.
2. Re-score validation metrics from `analysis_outputs/step6_blind_check.csv`: `python oloolua_sgr_change_analysis.py`
3. Rebuild the dashboard (`index.html` and `oloolua_interactive_map.html`): `python build_dashboard.py`
4. Open `index.html` in a browser (press F12 to confirm zero console errors).

## Limitations & Caveats
- **Vegetation loss is conservative (`37.07 ha`):** 30 m Landsat detects sharp vegetation greenness loss well (73.3% User's accuracy), but 5 of 30 `No Change` validation points showed subtle loss in high-res imagery (21.6% weighted Producer's accuracy), so light thinning and narrow trails are undercounted. Because NDVI tracks greenness rather than tree structure, the Google Earth check is needed to distinguish clearing from dry-season stress.
- **Do not treat apparent gain (`18.48 ha`) as confirmed regrowth:** 26 of 30 `Gain` points looked unchanged and 3 looked like loss (`3.3%` User's accuracy), indicating `+0.10` NDVI increases between dry seasons mostly reflect phenology, rainfall timing, or shadow noise.
- **Reference date & field limits:** Google Earth historical dates do not always match Jan-Feb 2015 and 2026 exactly; the 16 landmarks have not been GPS-verified in the field.
- **Mixed pixels at the reserve edge:** A 30 m Landsat pixel spans the 20 m SGR boundary, so part of the apparent loss in `20-50 m` reflects darkened pixels straddling the cleared strip.
- **Scope:** OpenStreetMap features may be incomplete, and this map is not for navigation or legal boundary demarcation.

## Next Steps
- Field GPS-verify the 16 landmarks and inspect the Top 3 High-priority restoration patches (`6.92 ha`) on the ground
- Re-run change detection with 10 m Sentinel-2 imagery to capture subtle edge clearing and subtle vegetation thinning
- Check multi-year phenology trends before mapping vegetation regrowth or recovery claims

## Author
Amon Kiprotich · [LinkedIn](https://www.linkedin.com/in/amon-kiprotich-02b070364) · [GitHub](https://github.com/Am-santos07)