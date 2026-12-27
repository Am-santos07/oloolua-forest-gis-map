# Oloolua Forest Interactive GIS Map

An interactive web map and geospatial workflow for **Oloolua Forest**, spanning the Karen side of Nairobi County and the Ngong side of Kajiado North.

**[Open the Live Interactive Map](https://am-santos07.github.io/oloolua-forest-gis-map/)**

![Oloolua Forest Map Preview](oloolua_preview.png)

## Purpose
Helps visitors and forest stakeholders see the boundary, trails, access gates and key sites in one place.

## Features
- Gazetted boundary, trails, waterways, Standard Gauge Railway and surrounding roads
- 16 categorised landmarks with visitor tips
- Landmark search and quick-jump buttons
- Switchable layers and Esri satellite and street basemaps

## Key Figures
| Measure | Value |
|---|---|
| Gazetted forest area | 637.03 ha |
| Trail length inside the boundary | 21.36 km |

## Data Sources
| Layer | Source |
|---|---|
| Forest boundary | [Publisher, dataset name, download date] |
| Trails, waterways, railway, roads | © OpenStreetMap contributors (ODbL), extracted with OSMnx on [date] |
| Landmarks | [How the coordinates were collected] |
| Basemaps | Esri World Imagery and World Street Map |

## Method
1. Extract vector layers from OpenStreetMap and load the forest boundary.
2. Reproject to WGS 84 / UTM Zone 37S (EPSG:32737) for measurements.
3. Split the forest along a 20 m railway buffer ([reason or source]) into management blocks.
4. Save the layers to a GeoPackage.
5. Build the web map with Folium in WGS 84 (EPSG:4326).

## Repository Contents
- `oloolua_forest.ipynb`: data extraction, processing and map generation
- `oloolua_forest.gpkg`: processed layers (`forest_blocks`, `roads_and_trails`, `sgr_railway`, `waterways`)
- `index.html`: the published web map
- `oloolua_preview.png`: static preview

## How to Run
1. Install Python 3.11.
2. Install `osmnx`, `geopandas`, `shapely`, `pandas`, `folium`, `matplotlib`, `contextily` and `jupyter`.
3. Open `oloolua_forest.ipynb` and run all cells.
4. Open `index.html` in a browser.

## Limitations
- Landmark positions have not been field-verified, and several plot outside the forest boundary.
- OpenStreetMap data may be incomplete or out of date.
- This map is not for navigation or legal boundary decisions.

## Next Steps
- GPS-check landmarks and trails
- Analyse forest cover change using Sentinel-2 imagery

## Author
Amon Kiprotich · [LinkedIn](https://www.linkedin.com/in/amon-kiprotich-02b070364) · [GitHub](https://github.com/Am-santos07)
