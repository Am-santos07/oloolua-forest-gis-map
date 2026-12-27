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

# 2. Load layers from your local GeoPackage
blocks = gpd.read_file(GPKG_PATH, layer="forest_blocks").to_crs("EPSG:4326")
roads_trails = gpd.read_file(GPKG_PATH, layer="roads_and_trails").to_crs("EPSG:4326")
sgr = gpd.read_file(GPKG_PATH, layer="sgr_railway").to_crs("EPSG:4326")
water = gpd.read_file(GPKG_PATH, layer="waterways").to_crs("EPSG:4326")

# Ensure block_ha and block_id exist
if "block_ha" not in blocks.columns:
    blocks["block_ha"] = (blocks.to_crs("EPSG:32737").geometry.area / 10000).round(2)
else:
    blocks["block_ha"] = blocks["block_ha"].round(2)

if "block_id" not in blocks.columns:
    blocks["block_id"] = [f"OLOLUA_{i + 1}" for i in range(len(blocks))]

total_ha = round(float(blocks["block_ha"].sum()), 2)

# 3. Separate internal trails from surrounding boundary roads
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

# 4. Curated Landmarks Dataset
landmarks_data = [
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
    {"name": "Main Gate (KIPRE / Karen Road Entrance)", "category": "Visitor Facilities & Gates", "lat": -1.3581, "lon": 36.7069,
     "desc": "Located ~600 m from the Karen Rd / Bogani Rd junction (near Karen Blixen Museum), with parking, ticket verification, and bike rentals nearby.",
     "tip": "Tickets are verified via eCitizen at the gate; carry digital payment confirmation."},
    {"name": "Forest Line Road Gate (Kajiado North)", "category": "Visitor Facilities & Gates", "lat": -1.3685, "lon": 36.6935,
     "desc": "Access point along Forest Line Road (between Embulbul and Gataka) leading into the 30+ km mountain biking and hiking trail network.",
     "tip": "Primary entry point for mountain bikers and Kajiado North trail runners."},
    {"name": "Ushirika Road Access Gate", "category": "Visitor Facilities & Gates", "lat": -1.3740, "lon": 36.7010,
     "desc": "Southern boundary access connecting Ushirika Road into the Kajiado North forest blocks.",
     "tip": "Confirm gate opening hours with KFS rangers before planning a long loop."},
    {"name": "Designated Picnic Grounds", "category": "Visitor Facilities & Gates", "lat": -1.3562, "lon": 36.7108,
     "desc": "Cleared forest glades equipped with wooden benches, washrooms, and trash bins.",
     "tip": "Keep food sealed to avoid attracting Sykes monkeys."},
    {"name": "Overnight Campsite", "category": "Visitor Facilities & Gates", "lat": -1.3566, "lon": 36.7115,
     "desc": "Designated group camping zone with basic facilities (water tap and pit latrines).",
     "tip": "Requires advance booking through the Kenya Forest Service (KFS)."},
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
    {"name": "5 km / 10 km Trail Loop Junction", "category": "Trail & SGR Infrastructure", "lat": -1.3595, "lon": 36.7102,
     "desc": "Key trail intersection where the short Nature Trail loop splits from the longer forest circuit.",
     "tip": "Check the numbered trail post here before heading deeper south."},
    {"name": "SGR Railway Corridor & Underpass Crossing", "category": "Trail & SGR Infrastructure", "lat": -1.3618, "lon": 36.7065,
     "desc": "Intersection where forest trails cross the Standard Gauge Railway (SGR) line splitting the forest blocks.",
     "tip": "Use designated underpasses only; never climb the railway embankment."}
]
landmarks_df = pd.DataFrame(landmarks_data)

# 5. Build Folium Map
CENTER = [-1.3630, 36.7060]
m = folium.Map(location=CENTER, zoom_start=14, tiles=None, control_scale=True)

folium.TileLayer(
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri",
    name="Esri Satellite Imagery",
    overlay=False
).add_to(m)

folium.TileLayer(
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    attr="Esri",
    name="Esri Street Map",
    overlay=False
).add_to(m)

# Vector layers
fg_blocks = folium.FeatureGroup(name=f"Gazetted Forest Boundary ({total_ha} ha)", show=True)
folium.GeoJson(
    blocks,
    style_function=lambda f: {"fillColor": "#2e7d32", "color": "#1b5e20", "weight": 2.5, "fillOpacity": 0.22},
    tooltip=folium.GeoJsonTooltip(fields=["block_id", "block_ha"], aliases=["Forest:", "Area (ha):"])
).add_to(fg_blocks)
fg_blocks.add_to(m)

fg_trails = folium.FeatureGroup(name="Internal Hiking & MTB Trails", show=True)
folium.GeoJson(
    trails,
    style_function=lambda f: {"color": "#ff6d00", "weight": 2.2, "dashArray": "4, 4"},
    tooltip=folium.GeoJsonTooltip(fields=["name", "highway"], aliases=["Trail:", "Class:"])
).add_to(fg_trails)
fg_trails.add_to(m)

fg_roads = folium.FeatureGroup(name="Surrounding Boundary Roads", show=False)
folium.GeoJson(
    perimeter_roads,
    style_function=lambda f: {"color": "#546e7a", "weight": 2.5},
    tooltip=folium.GeoJsonTooltip(fields=["name", "highway"], aliases=["Road:", "Class:"])
).add_to(fg_roads)
fg_roads.add_to(m)

fg_sgr = folium.FeatureGroup(name="SGR Railway & Mbagathi River", show=True)
folium.GeoJson(
    sgr,
    style_function=lambda f: {"color": "#212121", "weight": 3, "dashArray": "8, 6"},
    tooltip="Standard Gauge Railway (SGR)"
).add_to(fg_sgr)
folium.GeoJson(
    water,
    style_function=lambda f: {"color": "#0288d1", "weight": 2.5},
    tooltip=folium.GeoJsonTooltip(fields=["name", "waterway"], aliases=["Waterway:", "Type:"])
).add_to(fg_sgr)
fg_sgr.add_to(m)

# Landmark markers
category_styles = {
    "Natural & Historical": {"color": "green", "hex": "#2e7d32", "icon": "tree", "prefix": "fa"},
    "Visitor Facilities & Gates": {"color": "blue", "hex": "#1565c0", "icon": "sign-in", "prefix": "fa"},
    "Conservation & CFA Zones": {"color": "orange", "hex": "#ef6c00", "icon": "leaf", "prefix": "fa"},
    "Trail & SGR Infrastructure": {"color": "red", "hex": "#c62828", "icon": "exclamation-triangle", "prefix": "fa"}
}
feature_groups = {cat: folium.FeatureGroup(name=cat, show=True).add_to(m) for cat in category_styles}

for _, row in landmarks_df.iterrows():
    style = category_styles[row["category"]]
    popup_html = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; width: 260px; line-height: 1.45;">
        <span style="background-color: {style['hex']}18; color: {style['hex']}; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 600;">
            {row['category']}
        </span>
        <h4 style="margin: 6px 0 4px 0; color: #1b5e20; font-size: 14px;">{row['name']}</h4>
        <p style="margin: 0 0 6px 0; font-size: 12.5px; color: #263238;">{row['desc']}</p>
        <div style="background-color: #f1f8e9; border-left: 3px solid #558b2f; padding: 5px 8px; font-size: 12px; color: #33691e;">
            <b>Tip:</b> {row['tip']}
        </div>
    </div>
    """
    folium.Marker(
        location=[row["lat"], row["lon"]],
        popup=folium.Popup(popup_html, max_width=290),
        tooltip=row["name"],
        icon=folium.Icon(color=style["color"], icon=style["icon"], prefix=style["prefix"])
    ).add_to(feature_groups[row["category"]])

# Map controls
Fullscreen(position="topleft").add_to(m)
MiniMap(toggle_display=True, position="bottomright").add_to(m)
LocateControl(position="topleft", auto_start=False).add_to(m)
folium.LayerControl(collapsed=True, position="topright").add_to(m)

# 6. Inject Dashboard Header, Collapsible Sidebar & Navigation JS
map_var_name = m.get_name()
landmarks_json = json.dumps(landmarks_data)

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
  .header-title h1 {
    margin: 0;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.2px;
  }
  .header-title p {
    margin: 0;
    font-size: 11.5px;
    opacity: 0.88;
  }
  .header-actions {
    display: flex;
    align-items: center;
    gap: 8px;
  }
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
    top: 58px;
    left: 0;
    bottom: 0;
    width: 310px;
    background: #ffffff;
    border-right: 1px solid #d8e2dc;
    z-index: 1500;
    overflow-y: auto;
    padding: 16px;
    box-sizing: border-box;
    box-shadow: 2px 0 12px rgba(0,0,0,0.08);
    transition: transform 0.25s ease;
  }
  .dashboard-sidebar.collapsed {
    transform: translateX(-100%);
  }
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
    padding: 8px 10px;
  }
  .stat-value {
    font-size: 16px;
    font-weight: 700;
    color: #1b5e20;
  }
  .stat-label {
    font-size: 11px;
    color: #556b2f;
  }
  .sidebar-section {
    margin-bottom: 16px;
  }
  .sidebar-section h3 {
    margin: 0 0 8px 0;
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: #455a64;
    border-bottom: 1px solid #eceff1;
    padding-bottom: 4px;
  }
  .legend-item {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12.5px;
    color: #263238;
    margin-bottom: 5px;
  }
  .legend-swatch {
    width: 14px;
    height: 14px;
    border-radius: 3px;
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
    text-align: left;
    background: #fafafa;
    border: 1px solid #eceff1;
    border-radius: 6px;
    padding: 7px 9px;
    margin-bottom: 5px;
    cursor: pointer;
    font-size: 12.5px;
    color: #263238;
    transition: background 0.15s;
  }
  .landmark-btn:hover {
    background: #e8f5e9;
    border-color: #a5d6a7;
  }
  .landmark-cat {
    display: block;
    font-size: 10.5px;
    color: #607d8b;
  }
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
    left: 310px !important;
    right: 0 !important;
    bottom: 0 !important;
    width: auto !important;
    height: auto !important;
    transition: left 0.25s ease;
  }
  body.sidebar-closed .folium-map {
    left: 0 !important;
  }
  @media (max-width: 768px) {
    .header-actions { display: none; }
    .dashboard-sidebar { width: 270px; }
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
    <button class="nav-pill" onclick="flyToPoint(-1.3581, 36.7069, 16)">Main Gate</button>
    <button class="nav-pill" onclick="flyToPoint(-1.3568, 36.7126, 16)">Waterfall</button>
    <button class="nav-pill" onclick="flyToPoint(-1.3585, 36.7112, 16)">Mau Mau Caves</button>
    <button class="nav-pill" onclick="flyToPoint(-1.3634, 36.7015, 16)">CFA Base</button>
  </div>
</header>

<aside class="dashboard-sidebar" id="dashboardSidebar">
  <div class="stats-grid">
    <div class="stat-card">
      <div class="stat-value">{total_ha} ha</div>
      <div class="stat-label">Gazetted Area</div>
    </div>
    <div class="stat-card">
      <div class="stat-value">{len(landmarks_df)}</div>
      <div class="stat-label">Key Landmarks</div>
    </div>
    <div class="stat-card">
      <div class="stat-value">{len(trails)}</div>
      <div class="stat-label">Trail Segments</div>
    </div>
    <div class="stat-card">
      <div class="stat-value">EPSG:4326</div>
      <div class="stat-label">Web Projection</div>
    </div>
  </div>

  <div class="sidebar-section">
    <h3>Map Legend</h3>
    <div class="legend-item"><span class="legend-swatch" style="background: rgba(46,125,50,0.35); border: 2px solid #1b5e20;"></span>Gazetted Forest Boundary</div>
    <div class="legend-item"><span class="legend-swatch" style="background: #ff6d00;"></span>Internal Hiking &amp; MTB Trails</div>
    <div class="legend-item"><span class="legend-swatch" style="background: #0288d1;"></span>Mbagathi River &amp; Waterways</div>
    <div class="legend-item"><span class="legend-swatch" style="background: #212121;"></span>Standard Gauge Railway (SGR)</div>
    <div class="legend-item"><span class="legend-swatch" style="background: #2e7d32; border-radius: 50%;"></span>Natural &amp; Historical Sites</div>
    <div class="legend-item"><span class="legend-swatch" style="background: #1565c0; border-radius: 50%;"></span>Visitor Facilities &amp; Gates</div>
    <div class="legend-item"><span class="legend-swatch" style="background: #ef6c00; border-radius: 50%;"></span>Conservation &amp; CFA Zones</div>
    <div class="legend-item"><span class="legend-swatch" style="background: #c62828; border-radius: 50%;"></span>Trail &amp; SGR Safety Markers</div>
  </div>

  <div class="sidebar-section">
    <h3>Jump to Landmark</h3>
    <input type="text" id="landmarkSearch" class="search-input" placeholder="Search landmarks...">
    <div id="landmarkList"></div>
  </div>

  <div class="sidebar-section">
    <h3>About This Map</h3>
    <div class="info-note">
      Built with GeoPandas and Folium using the official Kenya gazetted forest boundary (<code>OLOLUA</code>), local GeoPackage vector layers, and Esri basemaps. Use the layer button in the top-right corner of the map to switch between Satellite Imagery and Street Map.
    </div>
  </div>
</aside>

<script>
  const LANDMARKS = {landmarks_json};
  const DEFAULT_CENTER = [{CENTER[0]}, {CENTER[1]}];
  const DEFAULT_ZOOM = 14;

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
      const btn = document.createElement("button");
      btn.className = "landmark-btn";
      btn.innerHTML = `<strong>${{item.name}}</strong><span class="landmark-cat">${{item.category}}</span>`;
      btn.onclick = () => {{
        flyToPoint(item.lat, item.lon, 17);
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

# 7. Save both HTML outputs
m.save(str(OUT_HTML))
m.save(str(OUT_INDEX))
print(f"Dashboard saved to:\n  - {OUT_HTML}\n  - {OUT_INDEX}")
