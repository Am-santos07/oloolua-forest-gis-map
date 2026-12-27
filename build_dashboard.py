import html
import json
from pathlib import Path
import geopandas as gpd
import pandas as pd
import folium
from folium.plugins import Fullscreen, MiniMap, LocateControl

# 1. File paths
BASE_DIR = Path(r"C:\Users\Administrator\oloolua-forest-gis-map")
GPKG_PATH = BASE_DIR / "oloolua_forest.gpkg"
OUT_HTML = BASE_DIR / "oloolua_interactive_map.html"
OUT_INDEX = BASE_DIR / "index.html"
METRIC_CRS = "EPSG:32737"  # Arc/WGS 84 UTM Zone 37S for accurate Nairobi/Kajiado meters

# 2. Central Symbology Palette (single source of truth for map + legend + popups)
SYMBOLOGY = {
    "boundary": {
        "fill": "#2e7d32",
        "stroke": "#1b5e20",
        "label": "Gazetted Forest Boundary",
    },
    "trails": {
        "color": "#ef6c00",
        "dash": "5, 5",
        "label": "Internal Hiking & MTB Trails",
    },
    "roads": {
        "color": "#546e7a",
        "label": "Surrounding Boundary Roads",
    },
    "water": {
        "color": "#0288d1",
        "label": "Mbagathi River & Waterways",
    },
    "sgr": {
        "color": "#212121",
        "dash": "8, 6",
        "label": "Standard Gauge Railway (SGR)",
    },
}

CATEGORY_STYLES = {
    "Natural & Historical": {
        "color": "green",
        "hex": "#2e7d32",
        "icon": "tree",
        "prefix": "fa",
    },
    "Access Gates": {
        "color": "blue",
        "hex": "#1565c0",
        "icon": "sign-in",
        "prefix": "fa",
    },
    "Visitor Facilities": {
        "color": "cadetblue",
        "hex": "#00838f",
        "icon": "info-circle",
        "prefix": "fa",
    },
    "Conservation & CFA Zones": {
        "color": "purple",
        "hex": "#7b1fa2",
        "icon": "leaf",
        "prefix": "fa",
    },
    "Trail & SGR Safety": {
        "color": "red",
        "hex": "#c62828",
        "icon": "exclamation-triangle",
        "prefix": "fa",
    },
}

# 3. Load layers from your local GeoPackage
blocks = gpd.read_file(GPKG_PATH, layer="forest_blocks").to_crs("EPSG:4326")
roads_trails = gpd.read_file(GPKG_PATH, layer="roads_and_trails").to_crs("EPSG:4326")
sgr = gpd.read_file(GPKG_PATH, layer="sgr_railway").to_crs("EPSG:4326")
water = gpd.read_file(GPKG_PATH, layer="waterways").to_crs("EPSG:4326")

# Calculate polygon areas in UTM Zone 37S
blocks_utm = blocks.to_crs(METRIC_CRS)
blocks["block_ha"] = (blocks_utm.geometry.area / 10_000).round(2)

if "block_id" not in blocks.columns:
    blocks["block_id"] = [f"OLOLUA_{i + 1}" for i in range(len(blocks))]

# 4. Separate internal trails from surrounding boundary roads
forest_zone = blocks.geometry.union_all().buffer(0.0012)
trail_types = ["path", "footway", "track", "cycleway", "bridleway", "steps", "unclassified"]

trails = roads_trails[
    roads_trails["highway"].isin(trail_types) & roads_trails.intersects(forest_zone)
].copy()
trails["name"] = trails["name"].fillna("Forest Trail / Track")

perimeter_roads = roads_trails[
    ~roads_trails["highway"].isin(trail_types) & roads_trails.intersects(forest_zone.buffer(0.003))
].copy()
perimeter_roads["name"] = perimeter_roads["name"].fillna("Boundary Road")

# 5. Curated Landmarks Dataset
landmarks_data = [
    # Natural & Historical
    {"name": "Oloolua Waterfall", "category": "Natural & Historical", "lat": -1.3568, "lon": 36.7126,
     "desc": "A ~20-foot (5-6 m) waterfall along the Mbagathi River.",
     "tip": "Flow is best during and immediately after the rainy seasons (April-May, Nov-Dec)."},
    {"name": "Mau Mau Caves", "category": "Natural & Historical", "lat": -1.3585, "lon": 36.7112,
     "desc": "A 37-meter-deep natural cave historically used as a hideout during Kenya's independence struggle, also home to a bat colony.",
     "tip": "Bring a flashlight/torch and watch your footing on damp rock."},
    {"name": "Giant Bamboo Grove & Rest Point", "category": "Natural & Historical", "lat": -1.3574, "lon": 36.7135,
     "desc": "A dense stand of tall riverside bamboo with shaded seating areas along the Mbagathi River.",
     "tip": "Ideal midway rest stop on the main Karen Nature Trail loop."},
    {"name": "Papyrus Swamp & Old Quarry", "category": "Natural & Historical", "lat": -1.3602, "lon": 36.7145,
     "desc": "Wetlands rich in birdlife adjacent to an old quarry site marked on the official reserve map.",
     "tip": "Best visited early morning for wetland birdwatching."},
    {"name": "Suspension Bridge & Wooden Watchtower", "category": "Natural & Historical", "lat": -1.3578, "lon": 36.7131,
     "desc": "River crossing near the bamboo grove paired with an elevated wooden observation tower for birdwatching and canopy views.",
     "tip": "Great vantage point for spotting Sykes monkeys and forest raptors."},

    # Access Gates
    {"name": "Main Gate (KIPRE / Karen Road Entrance)", "category": "Access Gates", "lat": -1.3581, "lon": 36.7069,
     "desc": "Located ~600 m from the Karen Rd / Bogani Rd junction (near Karen Blixen Museum), with parking, ticket verification, and bike rentals nearby.",
     "tip": "Tickets are verified via eCitizen at the gate; carry digital payment confirmation."},
    {"name": "Forest Line Road Gate (Kajiado North)", "category": "Access Gates", "lat": -1.3685, "lon": 36.6935,
     "desc": "Access point along Forest Line Road (between Embulbul and Gataka) leading into the 30+ km mountain biking and hiking trail network.",
     "tip": "Primary entry point for mountain bikers and Kajiado North trail runners."},
    {"name": "Ushirika Road Access Gate", "category": "Access Gates", "lat": -1.3740, "lon": 36.7010,
     "desc": "Southern boundary access connecting Ushirika Road into the Kajiado North forest blocks.",
     "tip": "Confirm gate opening hours with KFS rangers before planning a long loop."},

    # Visitor Facilities
    {"name": "Designated Picnic Grounds", "category": "Visitor Facilities", "lat": -1.3562, "lon": 36.7108,
     "desc": "Cleared forest glades equipped with wooden benches, washrooms, and trash bins.",
     "tip": "Keep food sealed to avoid attracting Sykes monkeys."},
    {"name": "Overnight Campsite", "category": "Visitor Facilities", "lat": -1.3566, "lon": 36.7115,
     "desc": "Designated group camping zone with basic facilities (water tap and pit latrines).",
     "tip": "Requires advance booking through the Kenya Forest Service (KFS)."},

    # Conservation & CFA Zones
    {"name": "Oloolua Forest Station (KFS / CFA Base)", "category": "Conservation & CFA Zones", "lat": -1.3634, "lon": 36.7015,
     "desc": "Operational hub on the Kajiado North side and base for the Oloolua Youth Guardians CFA.",
     "tip": "Contact point for guided eco-tours, group tree planting, and trail permits."},
    {"name": "Indigenous Tree Nursery", "category": "Conservation & CFA Zones", "lat": -1.3638, "lon": 36.7022,
     "desc": "Seedling beds cultivating native species including Olea europaea, Croton megalocarpus, Markhamia lutea, and Drypetes gerrardii.",
     "tip": "Seedlings are available for community restoration projects and public purchase."},
    {"name": "Beekeeping Apiaries", "category": "Conservation & CFA Zones", "lat": -1.3645, "lon": 36.7035,
     "desc": "Active hive zones supporting forest pollination and community honey production.",
     "tip": "Maintain a safe distance from active hive flight paths."},
    {"name": "Reforestation & Perimeter Fence Zone", "category": "Conservation & CFA Zones", "lat": -1.3690, "lon": 36.7060,
     "desc": "Active indigenous tree-planting restoration blocks along the 25 km perimeter fence alignment.",
     "tip": "Stay on established tracks to protect newly planted saplings."},

    # Trail & SGR Safety
    {"name": "5 km / 10 km Trail Loop Junction", "category": "Trail & SGR Safety", "lat": -1.3595, "lon": 36.7102,
     "desc": "Key trail intersection where the short Nature Trail loop splits from the longer forest circuit.",
     "tip": "Check the numbered trail post here before heading deeper south."},
    {"name": "SGR Railway Corridor & Underpass Crossing", "category": "Trail & SGR Safety", "lat": -1.3618, "lon": 36.7065,
     "desc": "Intersection where forest trails cross the Standard Gauge Railway (SGR) line splitting the forest blocks.",
     "tip": "Use designated underpasses only; never climb the railway embankment."},
]
landmarks_df = pd.DataFrame(landmarks_data)

# 6. Compute Actual GIS Statistics from Spatial Datasets
total_ha = round(float(blocks_utm.geometry.area.sum() / 10_000), 2)
total_trail_km = round(float(trails.to_crs(METRIC_CRS).geometry.length.sum() / 1_000), 2)
num_trail_segments = int(len(trails))
num_gates = int((landmarks_df["category"] == "Access Gates").sum())
num_facilities = int((landmarks_df["category"] == "Visitor Facilities").sum())
num_conservation = int((landmarks_df["category"] == "Conservation & CFA Zones").sum())
num_natural = int((landmarks_df["category"] == "Natural & Historical").sum())
num_safety = int((landmarks_df["category"] == "Trail & SGR Safety").sum())
total_landmarks = int(len(landmarks_df))

print("=== Computed Oloolua Forest GIS Statistics ===")
print(f"Total Mapped Forest Area : {total_ha} ha")
print(f"Total Trail Length       : {total_trail_km} km ({num_trail_segments} segments)")
print(f"Access Gates             : {num_gates}")
print(f"Mapped Facilities        : {num_facilities}")
print(f"Conservation Sites       : {num_conservation}")
print(f"Natural & Historical     : {num_natural}")
print(f"Trail & SGR Safety       : {num_safety}")
print(f"Total Mapped Landmarks   : {total_landmarks}")

# 7. Build Folium Map
CENTER = [-1.3630, 36.7060]
m = folium.Map(location=CENTER, zoom_start=14, tiles=None, control_scale=True)

folium.TileLayer(
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri",
    name="Esri Satellite Imagery",
    overlay=False,
).add_to(m)

folium.TileLayer(
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    attr="Esri",
    name="Esri Street Map",
    overlay=False,
).add_to(m)

# Vector layers using SYMBOLOGY
fg_blocks = folium.FeatureGroup(name=f"Gazetted Forest Boundary ({total_ha} ha)", show=True)
folium.GeoJson(
    blocks,
    style_function=lambda f: {
        "fillColor": SYMBOLOGY["boundary"]["fill"],
        "color": SYMBOLOGY["boundary"]["stroke"],
        "weight": 2.5,
        "fillOpacity": 0.22,
    },
    tooltip=folium.GeoJsonTooltip(fields=["block_id", "block_ha"], aliases=["Forest:", "Area (ha):"]),
).add_to(fg_blocks)
fg_blocks.add_to(m)

fg_trails = folium.FeatureGroup(name=f"{SYMBOLOGY['trails']['label']} ({total_trail_km} km)", show=True)
folium.GeoJson(
    trails,
    style_function=lambda f: {
        "color": SYMBOLOGY["trails"]["color"],
        "weight": 2.4,
        "dashArray": SYMBOLOGY["trails"]["dash"],
    },
    tooltip=folium.GeoJsonTooltip(fields=["name", "highway"], aliases=["Trail:", "Class:"]),
).add_to(fg_trails)
fg_trails.add_to(m)

fg_roads = folium.FeatureGroup(name=SYMBOLOGY["roads"]["label"], show=False)
folium.GeoJson(
    perimeter_roads,
    style_function=lambda f: {
        "color": SYMBOLOGY["roads"]["color"],
        "weight": 2.5,
    },
    tooltip=folium.GeoJsonTooltip(fields=["name", "highway"], aliases=["Road:", "Class:"]),
).add_to(fg_roads)
fg_roads.add_to(m)

fg_water = folium.FeatureGroup(name=SYMBOLOGY["water"]["label"], show=True)
folium.GeoJson(
    water,
    style_function=lambda f: {
        "color": SYMBOLOGY["water"]["color"],
        "weight": 2.8,
    },
    tooltip=folium.GeoJsonTooltip(fields=["name", "waterway"], aliases=["Waterway:", "Type:"]),
).add_to(fg_water)
fg_water.add_to(m)

fg_sgr = folium.FeatureGroup(name=SYMBOLOGY["sgr"]["label"], show=True)
folium.GeoJson(
    sgr,
    style_function=lambda f: {
        "color": SYMBOLOGY["sgr"]["color"],
        "weight": 3,
        "dashArray": SYMBOLOGY["sgr"]["dash"],
    },
    tooltip="Standard Gauge Railway (SGR)",
).add_to(fg_sgr)
fg_sgr.add_to(m)

# Landmark markers using CATEGORY_STYLES
feature_groups = {
    cat: folium.FeatureGroup(name=cat, show=True).add_to(m) for cat in CATEGORY_STYLES
}

marker_js_refs = {}
for _, row in landmarks_df.iterrows():
    style = CATEGORY_STYLES[row["category"]]
    popup_html = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; width: 265px; line-height: 1.45;">
        <span style="display: inline-flex; align-items: center; gap: 5px; background-color: {style['hex']}1a; color: {style['hex']}; padding: 2px 8px; border-radius: 12px; font-size: 11px; font-weight: 600;">
            <i class="fa fa-{style['icon']}"></i> {html.escape(str(row['category']))}
        </span>
        <h4 style="margin: 7px 0 4px 0; color: #1b4332; font-size: 14px;">{html.escape(str(row['name']))}</h4>
        <p style="margin: 0 0 7px 0; font-size: 12.5px; color: #263238;">{html.escape(str(row['desc']))}</p>
        <div style="background-color: #f1f8e9; border-left: 3px solid {style['hex']}; padding: 5px 8px; font-size: 12px; color: #2e3b2e;">
            <b>Tip:</b> {html.escape(str(row['tip']))}
        </div>
    </div>
    """
    marker = folium.Marker(
        location=[row["lat"], row["lon"]],
        popup=folium.Popup(popup_html, max_width=295),
        tooltip=f"{html.escape(str(row['name']))} ({html.escape(str(row['category']))})",
        icon=folium.Icon(color=style["color"], icon=style["icon"], prefix=style["prefix"]),
    ).add_to(feature_groups[row["category"]])
    marker_js_refs[row["name"]] = marker.get_name()

# Map controls
Fullscreen(position="topleft").add_to(m)
MiniMap(toggle_display=True, position="bottomright").add_to(m)
LocateControl(position="topleft", auto_start=False).add_to(m)
folium.LayerControl(collapsed=True, position="topright").add_to(m)

# 8. Inject Dashboard Header, GIS Statistics Panel, Legend & Collapsible Sidebar
map_var_name = m.get_name()
landmarks_json = json.dumps(landmarks_data)
category_hex_json = json.dumps({k: v["hex"] for k, v in CATEGORY_STYLES.items()})
category_icon_json = json.dumps({k: v["icon"] for k, v in CATEGORY_STYLES.items()})
layer_refs = {
    "boundary": fg_blocks.get_name(),
    "trails": fg_trails.get_name(),
    "water": fg_water.get_name(),
    "sgr": fg_sgr.get_name(),
    "roads": fg_roads.get_name(),
    **{cat: fg.get_name() for cat, fg in feature_groups.items()}
}
layer_map_js = "{\n" + ",\n".join(f'    {json.dumps(k)}: {v}' for k, v in layer_refs.items()) + "\n  }"

marker_map_js = "{\n" + ",\n".join(f'    {json.dumps(name)}: {var_name}' for name, var_name in marker_js_refs.items()) + "\n  }"

point_legend_html = "\n".join(
    f"""
    <div class="legend-item">
      <span class="legend-icon-badge" style="background: {s['hex']};">
        <i class="fa fa-{s['icon']}"></i>
      </span>
      <span>{cat}</span>
    </div>"""
    for cat, s in CATEGORY_STYLES.items()
)

dashboard_head = """
<style>
  html, body {
    margin: 0;
    padding: 0;
    height: 100%;
    overflow: hidden;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
  }
  .dashboard-header {
    position: fixed;
    top: 0; left: 0; right: 0;
    height: 58px;
    background: linear-gradient(90deg, #1b4332 0%, #2d6a4f 100%);
    color: #ffffff;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 16px;
    z-index: 2000;
    box-shadow: 0 2px 10px rgba(0,0,0,0.22);
  }
  .header-left {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .sidebar-toggle-btn {
    background: rgba(255,255,255,0.16);
    border: 1px solid rgba(255,255,255,0.3);
    color: #fff;
    padding: 6px 11px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 14px;
    font-weight: 600;
  }
  .sidebar-toggle-btn:hover { background: rgba(255,255,255,0.28); }
  .header-title h1 { margin: 0; font-size: 17px; font-weight: 700; letter-spacing: 0.2px; }
  .header-title p { margin: 0; font-size: 11.5px; opacity: 0.88; }
  .header-actions { display: flex; align-items: center; gap: 8px; }
  .nav-pill {
    background: rgba(255,255,255,0.14);
    border: 1px solid rgba(255,255,255,0.25);
    color: #fff;
    padding: 5px 10px;
    border-radius: 16px;
    font-size: 12px;
    cursor: pointer;
    white-space: nowrap;
  }
  .nav-pill:hover { background: rgba(255,255,255,0.28); }
  .dashboard-sidebar {
    position: fixed;
    top: 58px; left: 0; bottom: 0;
    width: 325px;
    background: #ffffff;
    border-right: 1px solid #d8e2dc;
    z-index: 1500;
    overflow-y: auto;
    padding: 16px;
    box-sizing: border-box;
    box-shadow: 2px 0 12px rgba(0,0,0,0.08);
    transition: transform 0.25s ease;
  }
  .dashboard-sidebar.collapsed { transform: translateX(-100%); }
  .stats-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-bottom: 14px;
  }
  .stat-card {
    background: #f1f8e9;
    border: 1px solid #dcedc8;
    border-radius: 8px;
    padding: 9px 10px;
  }
  .stat-card.wide {
    grid-column: span 2;
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: #e8f5e9;
    border-color: #c8e6c9;
  }
  .stat-value { font-size: 16.5px; font-weight: 700; color: #1b4332; }
  .stat-label { font-size: 11px; color: #4e634f; font-weight: 500; }
  .stat-sub { font-size: 10px; color: #607d63; margin-top: 1px; }
  .sidebar-section { margin-bottom: 16px; }
  .sidebar-section h3 {
    margin: 0 0 8px 0;
    font-size: 11.5px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: #455a64;
    border-bottom: 1px solid #eceff1;
    padding-bottom: 4px;
  }
  .legend-group-label {
    font-size: 10.5px;
    font-weight: 700;
    color: #78909c;
    text-transform: uppercase;
    margin: 8px 0 5px 0;
  }
  .legend-toggle { cursor: pointer; padding: 3px 4px; border-radius: 5px; transition: background 0.15s; }
  .legend-toggle:hover { background: #f1f8e9; }
  .legend-toggle input { accent-color: #2d6a4f; cursor: pointer; margin: 0; }
  .legend-item {
    display: flex;
    align-items: center;
    gap: 9px;
    font-size: 12.5px;
    color: #263238;
    margin-bottom: 6px;
  }
  .legend-poly {
    width: 22px;
    height: 12px;
    border-radius: 2px;
    flex-shrink: 0;
  }
  .legend-line {
    width: 22px;
    height: 0;
    flex-shrink: 0;
  }
  .legend-icon-badge {
    width: 20px;
    height: 20px;
    border-radius: 50%;
    color: #ffffff;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 10px;
    flex-shrink: 0;
  }
  .search-input {
    width: 100%;
    box-sizing: border-box;
    padding: 7px 10px;
    border: 1px solid #cfd8dc;
    border-radius: 6px;
    font-size: 12.5px;
    margin-bottom: 8px;
  }
  .landmark-btn {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 8px;
    text-align: left;
    background: #fafafa;
    border: 1px solid #eceff1;
    border-radius: 6px;
    padding: 6px 8px;
    margin-bottom: 5px;
    cursor: pointer;
    font-size: 12.5px;
    color: #263238;
    transition: background 0.15s;
  }
  .landmark-btn:hover { background: #e8f5e9; border-color: #a5d6a7; }
  .landmark-cat { display: block; font-size: 10.5px; color: #607d8b; }
  .info-note {
    background: #f8f9fa;
    border-left: 3px solid #2d6a4f;
    padding: 8px 10px;
    font-size: 12px;
    color: #37474f;
    line-height: 1.45;
  }
  .folium-map {
    position: fixed !important;
    top: 58px !important;
    left: 325px !important;
    right: 0 !important;
    bottom: 0 !important;
    width: auto !important;
    height: auto !important;
    transition: left 0.25s ease;
  }
  body.sidebar-closed .folium-map { left: 0 !important; }
  @media (max-width: 768px) {
    .header-actions { display: none; }
    .dashboard-sidebar { width: 275px; }
    .folium-map { left: 0 !important; }
  }
</style>
"""

dashboard_body = f"""
<header class="dashboard-header">
  <div class="header-left">
    <button class="sidebar-toggle-btn" id="toggleSidebarBtn" title="Toggle Sidebar">&#9776; Menu</button>
    <div class="header-title">
      <h1>Oloolua Forest Interactive GIS Map</h1>
      <p>Gazetted Boundary &bull; Visitor Trails &bull; Conservation Zones</p>
    </div>
  </div>
  <div class="header-actions">
    <button class="nav-pill" onclick="resetMapView()">Reset View</button>
    <button class="nav-pill" onclick="flyToLandmark('Main Gate (KIPRE / Karen Road Entrance)', -1.3581, 36.7069, 16)">Main Gate</button>
    <button class="nav-pill" onclick="flyToLandmark('Oloolua Waterfall', -1.3568, 36.7126, 16)">Waterfall</button>
    <button class="nav-pill" onclick="flyToLandmark('Mau Mau Caves', -1.3585, 36.7112, 16)">Mau Mau Caves</button>
    <button class="nav-pill" onclick="flyToLandmark('Oloolua Forest Station (KFS / CFA Base)', -1.3634, 36.7015, 16)">CFA Base</button>
  </div>
</header>

<aside class="dashboard-sidebar" id="dashboardSidebar">
  <div class="sidebar-section">
    <h3>GIS Statistics</h3>
    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-value">{total_ha} ha</div>
        <div class="stat-label">Total Forest Area</div>
        <div class="stat-sub">UTM 37S calculation</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{total_trail_km} km</div>
        <div class="stat-label">Total Trail Length</div>
        <div class="stat-sub">{num_trail_segments} mapped segments</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{num_gates}</div>
        <div class="stat-label">Access Gates</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{num_facilities}</div>
        <div class="stat-label">Mapped Facilities</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{num_conservation}</div>
        <div class="stat-label">Conservation Sites</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{total_landmarks}</div>
        <div class="stat-label">Total Landmarks</div>
        <div class="stat-sub">{num_natural} natural &bull; {num_safety} safety</div>
      </div>
    </div>
  </div>

  <div class="sidebar-section">
    <h3>Map Legend</h3>

    <div class="legend-group-label">Boundaries &amp; Linear Features</div>
    <div class="legend-item">
      <span class="legend-poly" style="background: rgba(46,125,50,0.28); border: 2px solid {SYMBOLOGY['boundary']['stroke']};"></span>
      <span>{SYMBOLOGY['boundary']['label']}</span>
    </div>
    <div class="legend-item">
      <span class="legend-line" style="border-top: 3px dashed {SYMBOLOGY['trails']['color']};"></span>
      <span>{SYMBOLOGY['trails']['label']}</span>
    </div>
    <div class="legend-item">
      <span class="legend-line" style="border-top: 3px solid {SYMBOLOGY['water']['color']};"></span>
      <span>{SYMBOLOGY['water']['label']}</span>
    </div>
    <div class="legend-item">
      <span class="legend-line" style="border-top: 3px dashed {SYMBOLOGY['sgr']['color']};"></span>
      <span>{SYMBOLOGY['sgr']['label']}</span>
    </div>
    <div class="legend-item">
      <span class="legend-line" style="border-top: 3px solid {SYMBOLOGY['roads']['color']};"></span>
      <span>{SYMBOLOGY['roads']['label']} (off by default)</span>
    </div>

    <div class="legend-group-label">Points of Interest</div>
    {point_legend_html}
  </div>

  <div class="sidebar-section">
    <h3>Jump to Landmark</h3>
    <input type="text" id="landmarkSearch" class="search-input" placeholder="Search gates, trails, sites...">
    <div id="landmarkList"></div>
  </div>

  <div class="sidebar-section">
    <h3>About This Map</h3>
    <div class="info-note">
      Built with GeoPandas and Folium using the official Kenya gazetted forest boundary (<code>OLOLUA</code>), local GeoPackage vector layers, and Esri basemaps. Metric area and trail length are computed in <code>EPSG:32737</code> (UTM Zone 37S).
    </div>
  </div>
</aside>

<script>
  const LANDMARKS = {landmarks_json};
  const CAT_COLORS = {category_hex_json};
  const CAT_ICONS = {category_icon_json};
  const DEFAULT_CENTER = [{CENTER[0]}, {CENTER[1]}];
  const DEFAULT_ZOOM = 14;
  const LANDMARK_MARKERS = {marker_map_js};
  const LAYER_GROUPS = {layer_map_js};

  function bindLegendToggles() {{
    const map = getLeafletMap();
    if (!map) return;

    document.querySelectorAll('.legend-toggle input[data-layer]').forEach(cb => {{
      const key = cb.getAttribute('data-layer');
      const layer = LAYER_GROUPS[key];
      if (!layer) return;

      // Toggle layer when sidebar checkbox changes
      cb.addEventListener('change', () => {{
        if (cb.checked) {{
          if (!map.hasLayer(layer)) map.addLayer(layer);
        }} else {{
          if (map.hasLayer(layer)) map.removeLayer(layer);
        }}
      }});

      // Keep sidebar checkbox in sync if toggled from Leaflet's top-right control
      map.on('overlayadd', e => {{
        if (e.layer === layer) cb.checked = true;
      }});
      map.on('overlayremove', e => {{
        if (e.layer === layer) cb.checked = false;
      }});
    }});
  }}

  function flyToLandmark(name, lat, lon, zoom = 17) {{
    const map = getLeafletMap();
    const marker = LANDMARK_MARKERS[name];
    if (!map) return;
    map.once("moveend", () => {{
      if (marker && map.hasLayer(marker)) marker.openPopup();
    }});
    map.flyTo([lat, lon], zoom, {{ duration: 0.8 }});
  }}

  function escapeHtml(text) {{
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  function getLeafletMap() {{
    return window.{map_var_name};
  }}

  function resetMapView() {{
    const map = getLeafletMap();
    if (map) map.flyTo(DEFAULT_CENTER, DEFAULT_ZOOM, {{ duration: 0.8 }});
  }}

  function flyToPoint(lat, lon, zoom = 16) {{
    const map = getLeafletMap();
    if (map) map.flyTo([lat, lon], zoom, {{ duration: 0.8 }});
  }}

  function renderLandmarkList(filterText = "") {{
    const container = document.getElementById("landmarkList");
    container.innerHTML = "";
    const q = filterText.trim().toLowerCase();
    LANDMARKS.filter(item =>
      item.name.toLowerCase().includes(q) || item.category.toLowerCase().includes(q)
    ).forEach(item => {{
      const color = CAT_COLORS[item.category] || "#2e7d32";
      const icon = CAT_ICONS[item.category] || "map-marker";
      const btn = document.createElement("button");
      btn.className = "landmark-btn";
      btn.innerHTML = `
        <span class="legend-icon-badge" style="background: ${{color}};">
          <i class="fa fa-${{icon}}"></i>
        </span>
        <span>
          <strong>${{escapeHtml(item.name)}}</strong>
          <span class="landmark-cat">${{escapeHtml(item.category)}}</span>
        </span>`;
      btn.onclick = () => {{
        flyToLandmark(item.name, item.lat, item.lon, 17);
        if (window.innerWidth <= 768) toggleSidebar(true);
      }};
      container.appendChild(btn);
    }});
  }}

  function toggleSidebar(forceClose = false) {{
    const sidebar = document.getElementById("dashboardSidebar");
    const closed = forceClose ? true : !sidebar.classList.contains("collapsed");
    sidebar.classList.toggle("collapsed", closed);
    document.body.classList.toggle("sidebar-closed", closed);
    setTimeout(() => {{
      const map = getLeafletMap();
      if (map) map.invalidateSize();
    }}, 280);
  }}

  document.addEventListener("DOMContentLoaded", () => {{
    renderLandmarkList();
    bindLegendToggles();
    document.getElementById("landmarkSearch").addEventListener("input", e => {{
      renderLandmarkList(e.target.value);
    }});
    document.getElementById("toggleSidebarBtn").addEventListener("click", () => toggleSidebar());
    if (window.innerWidth <= 768) toggleSidebar(true);
  }});
</script>
"""

m.get_root().header.add_child(folium.Element(dashboard_head))
m.get_root().html.add_child(folium.Element(dashboard_body))

# 9. Save both HTML outputs
m.save(str(OUT_HTML))
m.save(str(OUT_INDEX))
print(f"\nDashboard saved to:\n  - {OUT_HTML}\n  - {OUT_INDEX}")



