import html
import json
import math
from pathlib import Path

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from folium.plugins import Fullscreen, LocateControl, MiniMap
from rasterio.features import shapes
from shapely.geometry import shape

# 1. File paths (portable relative to repo root)
BASE_DIR = Path(__file__).resolve().parent
GPKG_PATH = BASE_DIR / "oloolua_forest.gpkg"
ANALYSIS_DIR = BASE_DIR / "analysis_outputs"
OUT_HTML = BASE_DIR / "oloolua_interactive_map.html"
OUT_INDEX = BASE_DIR / "index.html"
METRIC_CRS = "EPSG:32737"  # WGS 84 / UTM Zone 37S
WGS_CRS = "EPSG:4326"
CLASSES = ["Loss", "No Change", "Gain"]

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
        "label": "Surrounding Unnamed roads",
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

TIER_STYLES = {
    "High": {"fill": "#b91c1c", "stroke": "#450a0a"},
    "Medium": {"fill": "#f59e0b", "stroke": "#78350f"},
    "Low": {"fill": "#facc15", "stroke": "#713f12"},
}

BAND_STYLES = {
    "0-20m (SGR reserve)": {"fill": "#7f1d1d", "stroke": "#450a0a", "opacity": 0.48},
    "20-50m (outside)": {"fill": "#dc2626", "stroke": "#991b1b", "opacity": 0.38},
    "0-50m": {"fill": "#b91c1c", "stroke": "#7f1d1d", "opacity": 0.42},
    "50-100m": {"fill": "#ea580c", "stroke": "#9a3412", "opacity": 0.34},
    "100-250m": {"fill": "#f59e0b", "stroke": "#92400e", "opacity": 0.25},
    "250-500m": {"fill": "#64748b", "stroke": "#334155", "opacity": 0.18},
    ">500m": {"fill": "#475569", "stroke": "#1e293b", "opacity": 0.13},
}


def union_all(geoms):
    return geoms.union_all() if hasattr(geoms, "union_all") else geoms.unary_union


def normalize_label(raw):
    text = str(raw).strip().lower()
    if text in {"loss", "l", "-1"}:
        return "Loss"
    if text in {"no change", "nochange", "nc", "unchanged", "stable", "0"}:
        return "No Change"
    if text in {"gain", "g", "1"}:
        return "Gain"
    return None


def vectorize_change_class(tif_path, target_code, clip_gdf_utm):
    with rasterio.open(tif_path) as src:
        arr = src.read(1)
        tf = src.transform
        src_crs = src.crs
    mask = arr == target_code
    polys = [
        shape(g).buffer(0)
        for g, val in shapes(mask.astype(np.uint8), mask=mask, transform=tf)
        if int(val) == 1
    ]
    if not polys:
        return gpd.GeoDataFrame(columns=["class_code", "area_ha", "geometry"], crs=WGS_CRS)
    gdf = gpd.GeoDataFrame(
        {"class_code": [target_code] * len(polys), "geometry": polys}, crs=src_crs
    ).to_crs(METRIC_CRS)
    gdf = gpd.clip(gdf, clip_gdf_utm).explode(index_parts=False)
    gdf = gdf[(gdf.geometry.geom_type == "Polygon") & (~gdf.geometry.is_empty)].copy()
    dissolved = union_all(gdf.geometry)
    out = gpd.GeoDataFrame(
        {"class_code": [target_code], "geometry": [dissolved]}, crs=METRIC_CRS
    )
    out["area_ha"] = (out.geometry.area / 10_000.0).round(2)
    return out.to_crs(WGS_CRS)


def compute_weighted_accuracy(cm_csv, area_map):
    cm_full = pd.read_csv(cm_csv, index_col=0)
    cm = cm_full.loc[CLASSES, CLASSES].astype(float)
    n_total = int(cm.values.sum())
    diag_correct = int(sum(cm.loc[c, c] for c in CLASSES))
    total_area = sum(area_map.values())
    weights = {c: area_map[c] / total_area for c in CLASSES}

    weighted_oa = 0.0
    var_o = 0.0
    loss_user = 0.0
    gain_user = 0.0
    for c in CLASSES:
        n_i = float(cm.loc[c].sum())
        if n_i == 0:
            continue
        u_i = float(cm.loc[c, c]) / n_i
        weighted_oa += weights[c] * u_i
        if n_i > 1:
            var_o += (weights[c] ** 2) * (u_i * (1.0 - u_i) / (n_i - 1.0))
        if c == "Loss":
            loss_user = 100.0 * u_i
        if c == "Gain":
            gain_user = 100.0 * u_i

    return {
        "n_total": n_total,
        "diag_correct": diag_correct,
        "simple_oa": round(100.0 * diag_correct / n_total, 1) if n_total else 0.0,
        "weighted_oa": round(100.0 * weighted_oa, 1),
        "ci95": round(100.0 * 1.96 * math.sqrt(max(var_o, 0.0)), 1),
        "loss_user": round(loss_user, 1),
        "gain_user": round(gain_user, 1),
    }


# 3. Load core vector layers from GeoPackage
blocks = gpd.read_file(GPKG_PATH, layer="forest_blocks").to_crs(WGS_CRS)
roads_trails = gpd.read_file(GPKG_PATH, layer="roads_and_trails").to_crs(WGS_CRS)
sgr = gpd.read_file(GPKG_PATH, layer="sgr_railway").to_crs(WGS_CRS)
water = gpd.read_file(GPKG_PATH, layer="waterways").to_crs(WGS_CRS)

blocks_utm = blocks.to_crs(METRIC_CRS)
blocks["block_ha"] = (blocks_utm.geometry.area / 10_000).round(2)
if "block_id" not in blocks.columns:
    blocks["block_id"] = [f"OLOLUA_{i + 1}" for i in range(len(blocks))]

# 4. Separate internal trails from surrounding boundary roads
forest_zone = union_all(blocks.geometry).buffer(0.0012)
trail_types = ["path", "footway", "track", "cycleway", "bridleway", "steps", "unclassified"]

candidate_trails = roads_trails[roads_trails["highway"].isin(trail_types)].copy()
trails = gpd.clip(candidate_trails, blocks).copy()
trails["name"] = trails["name"].fillna("Forest Trail / Track")

perimeter_roads = roads_trails[
    ~roads_trails["highway"].isin(trail_types) & roads_trails.intersects(forest_zone.buffer(0.003))
].copy()
perimeter_roads["name"] = perimeter_roads["name"].fillna("Unnamed road")

# 5. Load landmarks directly from GeoPackage
landmarks_gdf = gpd.read_file(GPKG_PATH, layer="landmarks").to_crs(WGS_CRS)
landmarks_gdf["lon"] = landmarks_gdf.geometry.x
landmarks_gdf["lat"] = landmarks_gdf.geometry.y
landmarks_df = pd.DataFrame(landmarks_gdf.drop(columns="geometry"))
landmarks_data = landmarks_df[["name", "category", "lat", "lon", "desc", "tip"]].to_dict(orient="records")

# 6. Load Steps 3-6 SGR Impact, Restoration & Validation outputs
s3_df = pd.read_csv(ANALYSIS_DIR / "step3_change_summary.csv")
s3_main = s3_df[(s3_df["Comparison"] == "2015_to_2026") & (s3_df["Threshold"] == "+/-0.10")].iloc[0]
loss_ha = round(float(s3_main["Loss_ha"]), 2)
loss_pct = round(float(s3_main["Loss_pct"]), 1)
gain_ha = round(float(s3_main["Gain_ha"]), 2)
nochange_ha = round(float(s3_main["NoChange_ha"]), 2)

change_tif = ANALYSIS_DIR / "step3_change_2015_to_2026_30m.tif"
loss_gdf = vectorize_change_class(change_tif, -1, blocks_utm)
gain_gdf = vectorize_change_class(change_tif, 1, blocks_utm)

bands_df = pd.read_csv(ANALYSIS_DIR / "step4_sgr_distance_bands.csv")
bands_gdf = gpd.read_file(ANALYSIS_DIR / "step4_distance_bands.gpkg", layer="sgr_distance_bands").to_crs(WGS_CRS)
split_df = pd.read_csv(ANALYSIS_DIR / "step4_sgr_reserve_split.csv")
sgr_b20 = union_all(sgr.to_crs(METRIC_CRS).geometry).buffer(20)
sr = []
for _, br in bands_gdf.to_crs(METRIC_CRS).iterrows():
    bn, bg = str(br["band"]), br.geometry
    if bn == "0-50m":
        g1, g2 = bg.intersection(sgr_b20), bg.difference(sgr_b20)
        if not g1.is_empty: sr.append({"band": "0-20m (SGR reserve)", "geometry": g1})
        if not g2.is_empty: sr.append({"band": "20-50m (outside)", "geometry": g2})
    else:
        sr.append({"band": bn, "geometry": bg})
bands_gdf = gpd.GeoDataFrame(sr, crs=METRIC_CRS).to_crs(WGS_CRS).merge(split_df, left_on="band", right_on="Band", how="left")

res_r = split_df.loc[split_df["Band"] == "0-20m (SGR reserve)"].iloc[0]
out_r = split_df.loc[split_df["Band"] == "20-50m (outside)"].iloc[0]
far_pct = float(split_df.loc[split_df["Band"] == ">500m", "Loss_pct"].iloc[0])
res_pct, res_ha = float(res_r["Loss_pct"]), float(res_r["Loss_ha"])
res_share = round(100.0 * res_ha / loss_ha, 1) if loss_ha > 0 else 0.0
res_ratio = round(res_pct / far_pct, 1) if far_pct > 0 else 0.0
near_pct, near_loss_ha = float(out_r["Loss_pct"]), float(out_r["Loss_ha"])
sgr_ratio = round(near_pct / far_pct, 1) if far_pct > 0 else 0.0
near_share_pct = round(100.0 * near_loss_ha / loss_ha, 1) if loss_ha > 0 else 0.0
max_band_pct = max(float(split_df["Loss_pct"].max()), 1.0)

priority_gdf = gpd.read_file(ANALYSIS_DIR / "step5_restoration_priority_sites.gpkg", layer="priority_sites").to_crs(WGS_CRS)
priority_gdf = priority_gdf.sort_values(["rank"]).reset_index(drop=True)
n_sites = int(len(priority_gdf))
sites_total_ha = round(float(priority_gdf["area_ha"].sum()), 2)
tier_counts = priority_gdf["tier"].value_counts().to_dict()
n_high = int(tier_counts.get("High", 0))
n_med = int(tier_counts.get("Medium", 0))
n_low = int(tier_counts.get("Low", 0))

acc = compute_weighted_accuracy(
    ANALYSIS_DIR / "step6_confusion_matrix.csv",
    {"Loss": loss_ha, "No Change": nochange_ha, "Gain": gain_ha},
)

blind_df = pd.read_csv(ANALYSIS_DIR / "step6_blind_check.csv", dtype=str).fillna("")
key_df = pd.read_csv(ANALYSIS_DIR / "step6_sample_key.csv")
blind_df["Sample_ID"] = blind_df["Sample_ID"].str.strip()
key_df["Sample_ID"] = key_df["Sample_ID"].astype(str).str.strip()
val_df = blind_df.merge(
    key_df[["Sample_ID", "Predicted_Class", "ndvi_2015", "ndvi_2026", "dndvi", "dist_to_sgr_m"]],
    on="Sample_ID",
    how="inner",
)
val_df["Obs_Clean"] = val_df["Observed_Class"].apply(normalize_label)
val_df = val_df[val_df["Obs_Clean"].notna()].copy()
val_df["lat"] = pd.to_numeric(val_df["lat"], errors="coerce")
val_df["lon"] = pd.to_numeric(val_df["lon"], errors="coerce")
val_df = val_df.dropna(subset=["lat", "lon"]).copy()

# 7. Compute core GIS statistics
total_ha = round(float(blocks_utm.geometry.area.sum() / 10_000), 2)
total_trail_km = round(float(trails.to_crs(METRIC_CRS).geometry.length.sum() / 1_000), 2)
num_trail_segments = int(len(trails))
num_gates = int((landmarks_df["category"] == "Access Gates").sum())
num_facilities = int((landmarks_df["category"] == "Visitor Facilities").sum())
num_conservation = int((landmarks_df["category"] == "Conservation & CFA Zones").sum())
num_natural = int((landmarks_df["category"] == "Natural & Historical").sum())
num_safety = int((landmarks_df["category"] == "Trail & SGR Safety").sum())
total_landmarks = int(len(landmarks_df))

print("=== Computed Oloolua Forest GIS & Analysis Statistics ===")
print(f"Total Mapped Forest Area : {total_ha} ha")
print(f"Total Trail Length       : {total_trail_km} km ({num_trail_segments} segments: paths/tracks/uncl.)")
print(f"Total Mapped Landmarks   : {total_landmarks} ({num_gates} gates, {num_facilities} facilities, {num_conservation} conservation)")
print(f"2015-2026 Vegetation Loss    : {loss_ha} ha ({loss_pct}% | vectorized {float(loss_gdf['area_ha'].sum()):.2f} ha)")
print(f"2015-2026 Apparent Gain  : {gain_ha} ha (vectorized {float(gain_gdf['area_ha'].sum()):.2f} ha)")
print(f"SGR Loss (in / out 20m)  : {res_pct}% in 0-20m ({res_ratio}x) | {near_pct}% in 20-50m ({sgr_ratio}x vs >500m)")
print(f"Restoration Priority     : {n_sites} sites ({sites_total_ha} ha | {n_high} High, {n_med} Med, {n_low} Low)")

# Olofsson et al. (2014) dynamic Producer's Acc & error-adjusted Loss area
_cm = pd.read_csv(ANALYSIS_DIR / "step6_confusion_matrix.csv", index_col=0)
_am = pd.read_csv(ANALYSIS_DIR / "step6_accuracy_metrics.csv").set_index("Class")
_classes = ["Loss", "No Change", "Gain"]
_A_tot = float(_am["Mapped_ha"].sum())
_W = {c: float(_am.loc[c, "Mapped_ha"]) / _A_tot for c in _classes}
_n = {c: float(_cm.loc[c, "Row_Total"]) for c in _classes}
_p_loss_adj = sum(_W[c] * (float(_cm.loc[c, "Loss"]) / _n[c]) for c in _classes)
_var_loss = sum((_W[c] ** 2) * (float(_cm.loc[c, "Loss"]) / _n[c]) * (1.0 - float(_cm.loc[c, "Loss"]) / _n[c]) / (_n[c] - 1.0) for c in _classes)
adj_loss_ha = _A_tot * _p_loss_adj
adj_loss_ci = 1.96 * _A_tot * (_var_loss ** 0.5)
pa_loss = float(_am.loc["Loss", "Producers_Acc_Weighted_pct"])
pa_nc = float(_am.loc["No Change", "Producers_Acc_Weighted_pct"])
pa_gain = float(_am.loc["Gain", "Producers_Acc_Weighted_pct"])
print(f"Validation Accuracy      : {acc['weighted_oa']}% +/- {acc['ci95']}% (n={acc['n_total']}, Loss UA {acc['loss_user']}%)")

# 8. Build Folium Map (bottom-to-top overlay order)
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

# Base boundary
fg_blocks = folium.FeatureGroup(name=f"Gazetted Forest Boundary ({total_ha} ha)", show=True)
folium.GeoJson(
    blocks,
    style_function=lambda f: {
        "fillColor": SYMBOLOGY["boundary"]["fill"],
        "color": SYMBOLOGY["boundary"]["stroke"],
        "weight": 2.5,
        "fillOpacity": 0.20,
    },
    tooltip=folium.GeoJsonTooltip(fields=["block_id", "block_ha"], aliases=["Forest:", "Area (ha):"]),
).add_to(fg_blocks)
fg_blocks.add_to(m)

# Step 4: SGR distance bands (off by default to keep satellite view crisp)
fg_bands = folium.FeatureGroup(name="SGR Distance Bands (Step 4)", show=False)
folium.GeoJson(
    bands_gdf,
    style_function=lambda f: {
        "fillColor": BAND_STYLES.get(f["properties"].get("band"), {}).get("fill", "#64748b"),
        "color": BAND_STYLES.get(f["properties"].get("band"), {}).get("stroke", "#334155"),
        "weight": 1.2,
        "fillOpacity": BAND_STYLES.get(f["properties"].get("band"), {}).get("opacity", 0.2),
    },
    tooltip=folium.GeoJsonTooltip(
        fields=["band", "Forest_ha", "Loss_ha", "Loss_pct", "Median_dNDVI"],
        aliases=["SGR band:", "Forest (ha):", "Loss (ha):", "Loss (%):", "Median dNDVI:"],
    ),
).add_to(fg_bands)
fg_bands.add_to(m)

# Step 3: Apparent Gain (off by default — low User's accuracy caveat)
fg_gain = folium.FeatureGroup(name=f"Apparent Gain 2015-2026 ({gain_ha} ha, unconfirmed)", show=False)
if not gain_gdf.empty:
    folium.GeoJson(
        gain_gdf,
        style_function=lambda f: {
            "fillColor": "#22c55e",
            "color": "#15803d",
            "weight": 0.8,
            "fillOpacity": 0.42,
        },
        tooltip=f"Apparent NDVI Gain (2015-2026): {gain_ha} ha total — unconfirmed ({acc['gain_user']}% User's acc.)",
    ).add_to(fg_gain)
fg_gain.add_to(m)

# Step 3: Vegetation Loss (on by default)
fg_loss = folium.FeatureGroup(name=f"Vegetation Loss 2015-2026 ({loss_ha} ha)", show=True)
if not loss_gdf.empty:
    folium.GeoJson(
        loss_gdf,
        style_function=lambda f: {
            "fillColor": "#dc2626",
            "color": "#991b1b",
            "weight": 0.7,
            "fillOpacity": 0.40,
        },
        tooltip=f"Vegetation Loss 2015-2026 (dNDVI <= -0.10): {loss_ha} ha ({loss_pct}% of forest)",
    ).add_to(fg_loss)
fg_loss.add_to(m)

# Step 5: Ranked Restoration Priority Sites (on by default, clickable popups)
fg_priority = folium.FeatureGroup(name=f"Restoration Priority Sites ({n_sites} patches)", show=True)
site_js_refs = {}
for _, row in priority_gdf.iterrows():
    rank = int(row["rank"])
    tier = str(row["tier"])
    tstyle = TIER_STYLES.get(tier, TIER_STYLES["Low"])
    lat_val = float(row["lat"])
    lon_val = float(row["lon"])
    score_val = float(row["priority_score"])
    area_val = float(row["area_ha"])
    surv_val = float(row["surrounding_forest_pct"])
    trail_m = float(row["dist_to_trail_m"])
    sgr_m = float(row["dist_to_sgr_m"])
    zone_txt = html.escape(str(row["zone"]))
    gmaps_url = f"https://www.google.com/maps?q={lat_val:.6f},{lon_val:.6f}&t=k&z=18"

    popup_html = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; width: 255px; line-height: 1.45;">
      <span style="display:inline-block; background:{tstyle['fill']}; color:#fff; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:700;">
        Rank #{rank} &bull; {html.escape(tier)} Priority
      </span>
      <h4 style="margin:7px 0 5px 0; color:#1b4332; font-size:14px;">Score: {score_val:.3f} &bull; {area_val:.2f} ha</h4>
      <table style="width:100%; font-size:12px; color:#263238; border-collapse:collapse;">
        <tr><td style="padding:2px 0; color:#607d8b;">Zone</td><td style="text-align:right; font-weight:600;">{zone_txt}</td></tr>
        <tr><td style="padding:2px 0; color:#607d8b;">Surviving forest (60 m)</td><td style="text-align:right; font-weight:600;">{surv_val:.1f}%</td></tr>
        <tr><td style="padding:2px 0; color:#607d8b;">Distance to trail</td><td style="text-align:right; font-weight:600;">{trail_m:.1f} m</td></tr>
        <tr><td style="padding:2px 0; color:#607d8b;">Distance to SGR</td><td style="text-align:right; font-weight:600;">{sgr_m:.1f} m</td></tr>
        <tr><td style="padding:2px 0; color:#607d8b;">Coordinates</td><td style="text-align:right;">{lat_val:.5f}, {lon_val:.5f}</td></tr>
      </table>
      <div style="margin-top:7px;">
        <a href="{gmaps_url}" target="_blank" rel="noopener" style="font-size:11.5px; color:#1565c0; font-weight:600; text-decoration:none;">
          Open patch in Google Maps &rarr;
        </a>
      </div>
    </div>
    """
    feat = {
        "type": "Feature",
        "properties": {"rank": rank, "tier": tier},
        "geometry": row.geometry.__geo_interface__,
    }
    gj = folium.GeoJson(
        feat,
        style_function=lambda f, fc=tstyle["fill"], sc=tstyle["stroke"]: {
            "fillColor": fc,
            "color": sc,
            "weight": 1.6,
            "fillOpacity": 0.65,
        },
        highlight_function=lambda f: {"weight": 3, "fillOpacity": 0.85},
        tooltip=f"#{rank} ({tier}) — {area_val:.2f} ha | Score {score_val:.3f}",
        popup=folium.Popup(popup_html, max_width=285),
    ).add_to(fg_priority)
    site_js_refs[str(rank)] = gj.get_name()
fg_priority.add_to(m)

# Base linear infrastructure layers
fg_roads = folium.FeatureGroup(name=SYMBOLOGY["roads"]["label"], show=False)
folium.GeoJson(
    perimeter_roads,
    style_function=lambda f: {"color": SYMBOLOGY["roads"]["color"], "weight": 2.5},
    tooltip=folium.GeoJsonTooltip(fields=["name", "highway"], aliases=["Road:", "Class:"]),
).add_to(fg_roads)
fg_roads.add_to(m)

fg_water = folium.FeatureGroup(name=SYMBOLOGY["water"]["label"], show=True)
folium.GeoJson(
    water,
    style_function=lambda f: {"color": SYMBOLOGY["water"]["color"], "weight": 2.8},
    tooltip=folium.GeoJsonTooltip(fields=["name", "waterway"], aliases=["Waterway:", "Type:"]),
).add_to(fg_water)
fg_water.add_to(m)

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

# Step 6: Validation Points (off by default)
fg_validation = folium.FeatureGroup(name=f"Validation Points (n={acc['n_total']})", show=False)
for _, vr in val_df.iterrows():
    pred = str(vr["Predicted_Class"])
    obs = str(vr["Obs_Clean"])
    agreed = pred == obs
    pt_color = "#16a34a" if agreed else "#ea580c"
    status = "Match" if agreed else "Mismatch"
    sid = html.escape(str(vr["Sample_ID"]))
    note_txt = html.escape(str(vr.get("Notes", "")))
    note_line = f"<div style='margin-top:4px;font-size:11px;color:#455a64;'><b>Note:</b> {note_txt}</div>" if note_txt else ""
    v_popup = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; width: 225px; line-height: 1.4;">
      <div style="font-weight:700; color:#1b4332; font-size:13px;">{sid} &bull; <span style="color:{pt_color};">{status}</span></div>
      <table style="width:100%; font-size:11.5px; margin-top:4px; border-collapse:collapse;">
        <tr><td style="color:#607d8b;">Map (Predicted)</td><td style="text-align:right; font-weight:600;">{html.escape(pred)}</td></tr>
        <tr><td style="color:#607d8b;">Google Earth (Obs.)</td><td style="text-align:right; font-weight:600;">{html.escape(obs)}</td></tr>
        <tr><td style="color:#607d8b;">NDVI 2015 &rarr; 2026</td><td style="text-align:right;">{float(vr['ndvi_2015']):.3f} &rarr; {float(vr['ndvi_2026']):.3f}</td></tr>
        <tr><td style="color:#607d8b;">dNDVI</td><td style="text-align:right; font-weight:600;">{float(vr['dndvi']):+.3f}</td></tr>
        <tr><td style="color:#607d8b;">Dist. to SGR</td><td style="text-align:right;">{float(vr['dist_to_sgr_m']):.1f} m</td></tr>
      </table>
      {note_line}
    </div>
    """
    folium.CircleMarker(
        location=[float(vr["lat"]), float(vr["lon"])],
        radius=5.5,
        color="#ffffff",
        weight=1.1,
        fill=True,
        fill_color=pt_color,
        fill_opacity=0.92,
        tooltip=f"{sid}: {pred} vs {obs} ({status})",
        popup=folium.Popup(v_popup, max_width=250),
    ).add_to(fg_validation)
fg_validation.add_to(m)

# Landmark markers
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

# 9. Build dynamic sidebar HTML fragments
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
    "vegetation_loss": fg_loss.get_name(),
    "priority_sites": fg_priority.get_name(),
    "sgr_bands": fg_bands.get_name(),
    "apparent_gain": fg_gain.get_name(),
    "validation_pts": fg_validation.get_name(),
    **{cat: fg.get_name() for cat, fg in feature_groups.items()},
}
layer_map_js = "{\n" + ",\n".join(f"    {json.dumps(k)}: {v}" for k, v in layer_refs.items()) + "\n  }"
marker_map_js = "{\n" + ",\n".join(f"    {json.dumps(name)}: {var}" for name, var in marker_js_refs.items()) + "\n  }"
site_map_js = "{\n" + ",\n".join(f"    {json.dumps(rk)}: {var}" for rk, var in site_js_refs.items()) + "\n  }"

point_legend_html = "\n".join(
    f"""
    <label class="legend-item legend-toggle">
      <input type="checkbox" checked data-layer="{cat}">
      <span class="legend-icon-badge" style="background: {s['hex']};">
        <i class="fa fa-{s['icon']}"></i>
      </span>
      <span>{cat}</span>
    </label>"""
    for cat, s in CATEGORY_STYLES.items()
)

short_b = {"0-20m (SGR reserve)": "0-20m*", "20-50m (outside)": "20-50m"}
band_bars_html = "\n".join(
    f"""
    <div class="band-row">
      <span class="band-label">{html.escape(short_b.get(str(r['Band']), str(r['Band'])))}</span>
      <div class="band-track">
        <div class="band-fill" style="width: {min(100.0, 100.0 * float(r['Loss_pct']) / max_band_pct):.1f}%; background: {BAND_STYLES.get(str(r['Band']), {}).get('fill', '#64748b')};"></div>
      </div>
      <span class="band-val">{float(r['Loss_pct']):.1f}%</span>
    </div>"""
    for _, r in split_df.iterrows()
)

top_sites_html = "\n".join(
    f"""
    <button class="site-btn" onclick="flyToSite({int(r['rank'])}, {float(r['lat'])}, {float(r['lon'])}, 16)">
      <span class="site-rank" style="background: {TIER_STYLES.get(str(r['tier']), TIER_STYLES['Low'])['fill']};">#{int(r['rank'])}</span>
      <span class="site-meta">
        <strong>{float(r['area_ha']):.2f} ha &bull; {html.escape(str(r['tier']))}</strong>
        <span class="landmark-cat">Score {float(r['priority_score']):.3f} &bull; {html.escape(str(r['zone']))}</span>
      </span>
    </button>"""
    for _, r in priority_gdf.head(10).iterrows()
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
  .header-left { display: flex; align-items: center; gap: 12px; }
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
    margin-bottom: 10px;
  }
  .stat-card {
    background: #f1f8e9;
    border: 1px solid #dcedc8;
    border-radius: 8px;
    padding: 8px 10px;
  }
  .stat-card.alert {
    background: #fef2f2;
    border-color: #fecaca;
  }
  .stat-card.alert .stat-value { color: #991b1b; }
  .stat-card.accent {
    background: #fffbeb;
    border-color: #fde68a;
  }
  .stat-card.accent .stat-value { color: #92400e; }
  .stat-card.info {
    background: #eff6ff;
    border-color: #bfdbfe;
  }
  .stat-card.info .stat-value { color: #1e40af; }
  .stat-value { font-size: 16px; font-weight: 700; color: #1b4332; }
  .stat-label { font-size: 10.5px; color: #4e634f; font-weight: 600; }
  .stat-sub { font-size: 9.8px; color: #607d63; margin-top: 1px; }
  .band-chart {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 7px;
    padding: 8px 9px;
    margin-bottom: 8px;
  }
  .band-chart-title {
    font-size: 10.5px;
    font-weight: 700;
    color: #334155;
    margin-bottom: 5px;
  }
  .band-row {
    display: flex;
    align-items: center;
    gap: 6px;
    margin-bottom: 4px;
    font-size: 10.5px;
  }
  .band-row:last-child { margin-bottom: 0; }
  .band-label { width: 52px; color: #475569; flex-shrink: 0; }
  .band-track {
    flex: 1;
    height: 8px;
    background: #e2e8f0;
    border-radius: 4px;
    overflow: hidden;
  }
  .band-fill { height: 100%; border-radius: 4px; }
  .band-val { width: 34px; text-align: right; font-weight: 700; color: #1e293b; flex-shrink: 0; }
  .caveat-note {
    font-size: 10.5px;
    color: #475569;
    background: #fffbeb;
    border-left: 3px solid #d97706;
    padding: 6px 8px;
    border-radius: 3px;
    line-height: 1.4;
  }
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
    font-size: 12.2px;
    color: #263238;
    margin-bottom: 5px;
  }
  .legend-poly { width: 22px; height: 12px; border-radius: 2px; flex-shrink: 0; }
  .legend-line { width: 22px; height: 0; flex-shrink: 0; }
  .legend-dot { width: 11px; height: 11px; border-radius: 50%; flex-shrink: 0; border: 1px solid #fff; box-shadow: 0 0 0 1px #94a3b8; }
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
  .tier-key {
    display: flex;
    gap: 8px;
    margin: -2px 0 6px 26px;
    font-size: 10.5px;
    color: #475569;
  }
  .tier-swatch {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 2px;
    margin-right: 3px;
    vertical-align: middle;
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
  .sites-scroll {
    max-height: 220px;
    overflow-y: auto;
    padding-right: 2px;
  }
  .site-btn, .landmark-btn {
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
    font-size: 12px;
    color: #263238;
    transition: background 0.15s;
  }
  .site-btn:hover, .landmark-btn:hover { background: #e8f5e9; border-color: #a5d6a7; }
  .site-rank {
    min-width: 26px;
    height: 22px;
    border-radius: 5px;
    color: #ffffff;
    font-size: 10.5px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .site-meta { display: block; line-height: 1.25; }
  .landmark-cat { display: block; font-size: 10.2px; color: #607d8b; }
  .info-note {
    background: #f8f9fa;
    border-left: 3px solid #2d6a4f;
    padding: 8px 10px;
    font-size: 11.8px;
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
    .dashboard-header {
      height: auto;
      min-height: 56px;
      flex-direction: column;
      align-items: flex-start;
      padding: 8px 12px 10px 12px;
      gap: 8px;
    }
    .header-left { width: 100%; }
    .header-title h1 { font-size: 15.5px; }
    .header-title p { display: none; }
    .header-actions {
      display: flex;
      width: 100%;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      scrollbar-width: none;
      gap: 6px;
      padding-bottom: 2px;
    }
    .header-actions::-webkit-scrollbar { display: none; }
    .nav-pill { flex-shrink: 0; font-size: 11.5px; padding: 5px 10px; }
    .dashboard-sidebar { top: 94px; width: 275px; }
    .leaflet-control-minimap { display: none !important; }
    .folium-map { top: 94px !important; left: 0 !important; }
  }
</style>
"""

dashboard_body = f"""
<header class="dashboard-header">
  <div class="header-left">
    <button class="sidebar-toggle-btn" id="toggleSidebarBtn" title="Toggle Sidebar">&#9776; Menu</button>
    <div class="header-title">
      <h1>Oloolua Forest Interactive GIS Map</h1>
      <p>Gazetted Boundary &bull; SGR Impact (2015&ndash;2026) &bull; Restoration Priorities</p>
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
        <div class="stat-sub">{num_trail_segments} segments (paths/tracks/uncl.)</div>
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
    <h3>SGR Impact &amp; Validation (2015&ndash;2026)</h3>
    <div class="stats-grid">
      <div class="stat-card alert">
        <div class="stat-value">{loss_ha} ha</div>
        <div class="stat-label">Vegetation Loss ({loss_pct}%)</div>
        <div class="stat-sub">dNDVI &le; -0.10 (30 m)</div>
      </div>
      <div class="stat-card alert">
        <div class="stat-value">{sgr_ratio:.1f}x</div>
        <div class="stat-label">20&ndash;50m vs &gt;500m</div>
        <div class="stat-sub">Outside strip ({res_pct:.1f}% inside 20m)</div>
      </div>
      <div class="stat-card accent">
        <div class="stat-value">{n_sites} sites</div>
        <div class="stat-label">Priority ({sites_total_ha} ha)</div>
        <div class="stat-sub">{n_high} High &bull; {n_med} Med &bull; {n_low} Low</div>
      </div>
      <div class="stat-card info">
        <div class="stat-value">{acc['weighted_oa']}%</div>
        <div class="stat-label">Weighted Accuracy</div>
        <div class="stat-sub">&plusmn;{acc['ci95']}% CI (n={acc['n_total']})</div>
      </div>
    </div>

    <div class="band-chart">
      <div class="band-chart-title">Vegetation Loss (%) by Distance from SGR</div>
      {band_bars_html}
      <div style="font-size:9.6px;color:#64748b;margin-top:5px;line-height:1.3;">*0&ndash;20m cleared SGR strip: {res_ha:.2f} ha ({res_share}% of loss). 20&ndash;50m can still catch 30 m edge-pixel bleed.</div>
    </div>

    <div class="caveat-note">
      Blind check (n={acc['n_total']}): Loss User&rsquo;s acc. <strong>{acc['loss_user']}%</strong>. Apparent NDVI gain ({gain_ha} ha) had only <strong>{acc['gain_user']}%</strong> User&rsquo;s acc. and is unchecked by default.
    </div>
  </div>

  <div class="sidebar-section">
    <h3>Map Legend</h3>

    <div class="legend-group-label">SGR Impact &amp; Restoration</div>
    <label class="legend-item legend-toggle">
      <input type="checkbox" checked data-layer="vegetation_loss">
      <span class="legend-poly" style="background: rgba(220,38,38,0.45); border: 1.5px solid #991b1b;"></span>
      <span>Vegetation Loss 2015&ndash;2026 ({loss_ha} ha)</span>
    </label>
    <label class="legend-item legend-toggle">
      <input type="checkbox" checked data-layer="priority_sites">
      <span class="legend-poly" style="background: rgba(245,158,11,0.65); border: 1.5px solid #78350f;"></span>
      <span>Restoration Priority Sites ({n_sites})</span>
    </label>
    <div class="tier-key">
      <span><span class="tier-swatch" style="background:#b91c1c;"></span>High</span>
      <span><span class="tier-swatch" style="background:#f59e0b;"></span>Med</span>
      <span><span class="tier-swatch" style="background:#facc15;"></span>Low</span>
    </div>
    <label class="legend-item legend-toggle">
      <input type="checkbox" data-layer="sgr_bands">
      <span class="legend-poly" style="background: rgba(234,88,12,0.34); border: 1.5px solid #9a3412;"></span>
      <span>SGR Distance Bands</span>
    </label>
    <label class="legend-item legend-toggle">
      <input type="checkbox" data-layer="apparent_gain">
      <span class="legend-poly" style="background: rgba(34,197,94,0.42); border: 1.5px solid #15803d;"></span>
      <span>Apparent Gain (unconfirmed)</span>
    </label>
    <label class="legend-item legend-toggle">
      <input type="checkbox" data-layer="validation_pts">
      <span class="legend-dot" style="background: #16a34a;"></span>
      <span>Validation Points (n={acc['n_total']})</span>
    </label>

    <div class="legend-group-label">Boundaries &amp; Linear Features</div>
    <label class="legend-item legend-toggle">
      <input type="checkbox" checked data-layer="boundary">
      <span class="legend-poly" style="background: rgba(46,125,50,0.28); border: 2px solid {SYMBOLOGY['boundary']['stroke']};"></span>
      <span>{SYMBOLOGY['boundary']['label']}</span>
    </label>
    <label class="legend-item legend-toggle">
      <input type="checkbox" checked data-layer="trails">
      <span class="legend-line" style="border-top: 3px dashed {SYMBOLOGY['trails']['color']};"></span>
      <span>{SYMBOLOGY['trails']['label']}</span>
    </label>
    <label class="legend-item legend-toggle">
      <input type="checkbox" checked data-layer="water">
      <span class="legend-line" style="border-top: 3px solid {SYMBOLOGY['water']['color']};"></span>
      <span>{SYMBOLOGY['water']['label']}</span>
    </label>
    <label class="legend-item legend-toggle">
      <input type="checkbox" checked data-layer="sgr">
      <span class="legend-line" style="border-top: 3px dashed {SYMBOLOGY['sgr']['color']};"></span>
      <span>{SYMBOLOGY['sgr']['label']}</span>
    </label>
    <label class="legend-item legend-toggle">
      <input type="checkbox" data-layer="roads">
      <span class="legend-line" style="border-top: 3px solid {SYMBOLOGY['roads']['color']};"></span>
      <span>{SYMBOLOGY['roads']['label']}</span>
    </label>

    <div class="legend-group-label">Points of Interest</div>
    {point_legend_html}
  </div>

  <div class="sidebar-section">
    <h3>Top 10 Restoration Sites</h3>
    <div class="sites-scroll">
      {top_sites_html}
    </div>
  </div>

  <div class="sidebar-section">
    <h3>Jump to Landmark</h3>
    <input type="text" id="landmarkSearch" class="search-input" placeholder="Search gates, trails, sites...">
    <div id="landmarkList"></div>
  </div>

  <div class="sidebar-section">
    <h3>About This Map</h3>
    <div class="info-note">
      Built with GeoPandas, Rasterio, and Folium using the gazetted <code>OLOLUA</code> boundary, OpenStreetMap layers, dry-matched Landsat 8/9 Level 2 NDVI (2015 vs 2026), and Esri basemaps. Metric calculations use <code>EPSG:32737</code>.
    </div>
  </div>
</aside>
"""

dashboard_script = f"""
<script>
  const LANDMARKS = {landmarks_json};
  const CAT_COLORS = {category_hex_json};
  const CAT_ICONS = {category_icon_json};
  const DEFAULT_CENTER = [{CENTER[0]}, {CENTER[1]}];
  const DEFAULT_ZOOM = 14;
  const LANDMARK_MARKERS = {marker_map_js};
  const SITE_LAYERS = {site_map_js};
  const LAYER_GROUPS = {layer_map_js};

  function getLeafletMap() {{
    return window.{map_var_name};
  }}

  function escapeHtml(text) {{
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  function bindLegendToggles() {{
    const map = getLeafletMap();
    if (!map) return;

    document.querySelectorAll('.legend-toggle input[data-layer]').forEach(cb => {{
      const key = cb.getAttribute('data-layer');
      const layer = LAYER_GROUPS[key];
      if (!layer) return;

      cb.addEventListener('change', () => {{
        if (cb.checked) {{
          if (!map.hasLayer(layer)) map.addLayer(layer);
        }} else {{
          if (map.hasLayer(layer)) map.removeLayer(layer);
        }}
      }});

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

    const item = LANDMARKS.find(l => l.name === name);
    if (item && LAYER_GROUPS[item.category]) {{
      const layer = LAYER_GROUPS[item.category];
      if (!map.hasLayer(layer)) {{
        map.addLayer(layer);
        const cb = document.querySelector(`.legend-toggle input[data-layer="${{item.category}}"]`);
        if (cb) cb.checked = true;
      }}
    }}

    map.once("moveend", () => {{
      if (marker && map.hasLayer(marker)) marker.openPopup();
    }});
    map.flyTo([lat, lon], zoom, {{ duration: 0.8 }});
  }}

  function flyToSite(rank, lat, lon, zoom = 16) {{
    const map = getLeafletMap();
    if (!map) return;

    const priorityGroup = LAYER_GROUPS["priority_sites"];
    if (priorityGroup && !map.hasLayer(priorityGroup)) {{
      map.addLayer(priorityGroup);
      const cb = document.querySelector('.legend-toggle input[data-layer="priority_sites"]');
      if (cb) cb.checked = true;
    }}

    const layer = SITE_LAYERS[String(rank)];
    map.once("moveend", () => {{
      if (layer && typeof layer.eachLayer === "function") {{
        let opened = false;
        layer.eachLayer(sub => {{
          if (!opened && sub.openPopup) {{
            sub.openPopup([lat, lon]);
            opened = true;
          }}
        }});
      }}
    }});
    map.flyTo([lat, lon], zoom, {{ duration: 0.8 }});
    if (window.innerWidth <= 768) toggleSidebar(true);
  }}

  function resetMapView() {{
    const map = getLeafletMap();
    if (map) map.flyTo(DEFAULT_CENTER, DEFAULT_ZOOM, {{ duration: 0.8 }});
  }}

  function renderLandmarkList(filterText = "") {{
    const container = document.getElementById("landmarkList");
    container.innerHTML = "";
    const q = filterText.trim().toLowerCase();
    const matches = LANDMARKS.filter(item =>
      item.name.toLowerCase().includes(q) || item.category.toLowerCase().includes(q)
    );

    if (matches.length === 0) {{
      container.innerHTML = '<div style="font-size: 12px; color: #78909c; text-align: center; padding: 12px 4px;">No landmarks found</div>';
      return;
    }}

    matches.forEach(item => {{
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


def save_with_script_at_bottom(folium_map, output_path, script_html):
    folium_map.save(str(output_path))
    page = output_path.read_text(encoding="utf-8")
    if "</html>" in page:
        page = page.replace("</html>", f"{script_html}\n</html>", 1)
    else:
        page += f"\n{script_html}\n"
    output_path.write_text(page, encoding="utf-8")


save_with_script_at_bottom(m, OUT_HTML, dashboard_script)
save_with_script_at_bottom(m, OUT_INDEX, dashboard_script)
print(f"\nDashboard saved to:\n  - {OUT_HTML}\n  - {OUT_INDEX}")
