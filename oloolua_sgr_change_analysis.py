"""Oloolua Forest Step 5: Rank plantable restoration priority sites."""

from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import shape
import rasterio
from rasterio.features import shapes
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

BASE_DIR = Path(__file__).resolve().parent
GPKG_PATH = BASE_DIR / "oloolua_forest.gpkg"
OUT_DIR = BASE_DIR / "analysis_outputs"

UTM_CRS = "EPSG:32737"
WGS_CRS = "EPSG:4326"

LOSS_THRESHOLD = -0.10
SGR_RESERVE_M = 20.0       # Matches README 20 m railway buffer (not plantable)
MIN_PATCH_HA = 0.25        # Drop small 1-2 pixel speckles
ADJ_RING_M = 60.0          # 60 m ring around each patch to measure surviving forest

WEIGHT_AREA = 0.40
WEIGHT_FOREST = 0.35
WEIGHT_TRAIL = 0.25

TRAIL_TYPES = {"path", "track", "footway", "cycleway", "bridleway", "steps"}
TIER_COLORS = {"High": "#b91c1c", "Medium": "#d97706", "Low": "#eab308"}


def union_all(geoms):
    return geoms.union_all() if hasattr(geoms, "union_all") else geoms.unary_union


def keep_polys(geom, crs=UTM_CRS):
    if geom is None or geom.is_empty:
        return gpd.GeoDataFrame(geometry=[], crs=crs)
    gdf = gpd.GeoDataFrame(geometry=[geom], crs=crs).explode(index_parts=False)
    gdf = gdf[(gdf.geometry.geom_type == "Polygon") & (~gdf.geometry.is_empty)].copy()
    gdf["geometry"] = gdf.geometry.buffer(0)
    gdf = gdf[gdf.geometry.area > 0].reset_index(drop=True)
    return gdf


def min_max(series, invert=False):
    rng = series.max() - series.min()
    if rng == 0:
        return pd.Series(1.0, index=series.index)
    scaled = (series - series.min()) / rng
    return 1.0 - scaled if invert else scaled


def vectorize_mask(mask, transform):
    polys = [
        shape(g).buffer(0)
        for g, val in shapes(mask.astype(np.uint8), mask=mask, transform=transform, connectivity=8)
        if int(val) == 1
    ]
    if not polys:
        return None
    return union_all(gpd.GeoSeries(polys, crs=UTM_CRS))


def assign_tier(score):
    if score >= 0.65:
        return "High"
    if score >= 0.45:
        return "Medium"
    return "Low"


def main():
    print("Loading forest layers and Step 3 dry-matched dNDVI raster...")
    blocks = gpd.read_file(GPKG_PATH, layer="forest_blocks").to_crs(UTM_CRS)
    sgr = gpd.read_file(GPKG_PATH, layer="sgr_railway").to_crs(UTM_CRS)
    roads_trails = gpd.read_file(GPKG_PATH, layer="roads_and_trails").to_crs(UTM_CRS)

    bnd_union = union_all(blocks.geometry)
    bnd_gdf = gpd.GeoDataFrame(geometry=[bnd_union], crs=UTM_CRS)
    outer_edge = bnd_union.buffer(25).buffer(-25).boundary
    sgr_union = union_all(sgr.geometry)
    sgr_reserve = sgr_union.buffer(SGR_RESERVE_M).intersection(bnd_union)

    # Filter trail network inside the forest boundary
    if "highway" in roads_trails.columns:
        hw = roads_trails["highway"].astype(str).str.lower()
        trails_raw = roads_trails[hw.isin(TRAIL_TYPES)].copy()
        counts = trails_raw["highway"].astype(str).value_counts().to_dict()
        print(f"  Trail highway types kept: {counts}")
    else:
        trails_raw = roads_trails.copy()
    trails = gpd.clip(trails_raw, bnd_gdf)
    if trails.empty:
        raise RuntimeError("No trails found inside forest_blocks after clipping.")
    trails_union = union_all(trails.geometry)
    print(f"  Trail length inside boundary: {trails.geometry.length.sum() / 1000.0:.2f} km")

    # Load 2015 vs 2026 dNDVI raster
    dndvi_path = OUT_DIR / "step3_dndvi_2015_to_2026_30m.tif"
    with rasterio.open(dndvi_path) as src:
        d15 = src.read(1).astype(np.float32)
        tf = src.transform
        bnds = src.bounds

    valid = np.isfinite(d15) & (d15 >= -2.0) & (d15 <= 2.0)
    loss_mask = valid & (d15 <= LOSS_THRESHOLD)
    surv_mask = valid & (d15 > LOSS_THRESHOLD)

    loss_all = vectorize_mask(loss_mask, tf).intersection(bnd_union)
    surv_union = vectorize_mask(surv_mask, tf).intersection(bnd_union).difference(sgr_reserve)

    total_loss_ha = loss_all.area / 10_000.0
    rail_loss_ha = loss_all.intersection(sgr_reserve).area / 10_000.0
    plantable_union = loss_all.difference(sgr_reserve)
    plantable_ha = plantable_union.area / 10_000.0

    print("\n=== Step 5A: Plantable Loss Accounting (2015 vs 2026) ===")
    print(f"  Total forest loss (dNDVI <= {LOSS_THRESHOLD:.2f}) : {total_loss_ha:.2f} ha")
    print(f"  Inside {SGR_RESERVE_M:.0f} m SGR rail reserve    : {rail_loss_ha:.2f} ha (excluded)")
    print(f"  Plantable loss outside reserve    : {plantable_ha:.2f} ha")

    # Explode contiguous plantable loss patches and filter small speckles
    patches = keep_polys(plantable_union)
    patches["area_ha"] = patches.geometry.area / 10_000.0
    small_ha = patches.loc[patches["area_ha"] < MIN_PATCH_HA, "area_ha"].sum()
    candidates = patches[patches["area_ha"] >= MIN_PATCH_HA].copy().reset_index(drop=True)
    print(f"  Patches >= {MIN_PATCH_HA:.2f} ha (ranked)      : {len(candidates)} patches ({candidates['area_ha'].sum():.2f} ha)")
    print(f"  Smaller scattered patches (<{MIN_PATCH_HA:.2f} ha): {int((patches['area_ha'] < MIN_PATCH_HA).sum())} patches ({small_ha:.2f} ha)")

    if candidates.empty:
        raise RuntimeError(f"No plantable patches >= {MIN_PATCH_HA} ha found. Lower MIN_PATCH_HA.")

    # Compute scoring criteria in EPSG:32737
    surv_pct_list = []
    zone_list = []
    for geom in candidates.geometry:
        ring = geom.buffer(ADJ_RING_M).difference(geom).intersection(bnd_union).difference(sgr_reserve)
        if ring.area > 0:
            pct = 100.0 * ring.intersection(surv_union).area / ring.area
        else:
            pct = 0.0
        surv_pct_list.append(round(pct, 1))

        d_sgr = geom.distance(sgr_union)
        d_edge = geom.distance(outer_edge)
        if d_sgr <= 100.0:
            zone_list.append("SGR Corridor (20-100m)")
        elif d_edge <= 100.0:
            zone_list.append("Outer Edge (<=100m)")
        else:
            zone_list.append("Forest Interior")

    candidates["surrounding_forest_pct"] = surv_pct_list
    candidates["dist_to_trail_m"] = candidates.geometry.distance(trails_union).round(1)
    candidates["dist_to_sgr_m"] = candidates.geometry.distance(sgr_union).round(1)
    candidates["zone"] = zone_list

    # Min-max weighted priority score
    candidates["score_area"] = min_max(candidates["area_ha"], invert=False)
    candidates["score_forest"] = min_max(candidates["surrounding_forest_pct"], invert=False)
    candidates["score_trail"] = min_max(candidates["dist_to_trail_m"], invert=True)
    candidates["priority_score"] = (
        WEIGHT_AREA * candidates["score_area"]
        + WEIGHT_FOREST * candidates["score_forest"]
        + WEIGHT_TRAIL * candidates["score_trail"]
    ).round(3)

    candidates = candidates.sort_values(
        ["priority_score", "area_ha"], ascending=[False, False]
    ).reset_index(drop=True)
    candidates["rank"] = candidates.index + 1
    candidates["tier"] = candidates["priority_score"].apply(assign_tier)
    candidates["area_ha"] = candidates["area_ha"].round(2)

    # Representative point lat/lon (guaranteed inside each polygon for field checks)
    rep_pts_utm = candidates.geometry.representative_point()
    rep_pts_wgs = gpd.GeoSeries(rep_pts_utm, crs=UTM_CRS).to_crs(WGS_CRS)
    candidates["lat"] = rep_pts_wgs.y.round(6)
    candidates["lon"] = rep_pts_wgs.x.round(6)

    # Print ranked summary
    cols_out = [
        "rank", "tier", "priority_score", "area_ha",
        "surrounding_forest_pct", "dist_to_trail_m", "dist_to_sgr_m",
        "zone", "lat", "lon",
    ]
    print("\n=== Step 5B: Top 15 Restoration Priority Sites ===")
    print(candidates[cols_out].head(15).to_string(index=False))

    tier_sum = candidates.groupby("tier").agg(
        Sites=("rank", "count"),
        Area_ha=("area_ha", "sum"),
    ).reindex(["High", "Medium", "Low"]).fillna(0)
    print("\n=== Step 5C: Priority Tier Summary ===")
    print(tier_sum.to_string())

    # Save CSV and GeoPackage (EPSG:4326 so it loads straight into Folium)
    csv_path = OUT_DIR / "step5_restoration_priority_sites.csv"
    candidates[cols_out].to_csv(csv_path, index=False)

    gpkg_out = OUT_DIR / "step5_restoration_priority_sites.gpkg"
    keep_gpkg_cols = cols_out + ["geometry"]
    candidates[keep_gpkg_cols].to_crs(WGS_CRS).to_file(
        gpkg_out, layer="priority_sites", driver="GPKG"
    )

    # Two-panel map + top-10 bar chart
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 6.0), gridspec_kw={"width_ratios": [1.25, 1]})

    bnd_gdf.plot(ax=ax1, color="#e8f3e8", edgecolor="#1b4332", lw=1.0)
    keep_polys(sgr_reserve).plot(ax=ax1, color="#94a3b8", alpha=0.55, lw=0)
    trails.plot(ax=ax1, color="#64748b", lw=0.7, ls=":", alpha=0.9)
    sgr.plot(ax=ax1, color="#111111", lw=1.3, ls="--")

    for tier in ("Low", "Medium", "High"):
        sub = candidates[candidates["tier"] == tier]
        if not sub.empty:
            sub.plot(ax=ax1, color=TIER_COLORS[tier], edgecolor="#1f2937", lw=0.45)

    # Label top 10 sites
    top10 = candidates.head(10)
    for _, row in top10.iterrows():
        pt = row.geometry.representative_point()
        ax1.annotate(
            str(int(row["rank"])),
            xy=(pt.x, pt.y),
            fontsize=7.5,
            fontweight="bold",
            color="#ffffff",
            ha="center",
            va="center",
            bbox=dict(boxstyle="circle,pad=0.18", fc="#111827", ec="white", lw=0.5, alpha=0.85),
        )

    ax1.set_xlim(bnds.left - 250, bnds.right + 250)
    ax1.set_ylim(bnds.bottom - 250, bnds.top + 250)
    ax1.set_title("Ranked Restoration Sites (Excl. 20 m SGR Reserve)")
    ax1.set_axis_off()
    ax1.legend(
        handles=[
            Patch(facecolor=TIER_COLORS["High"], edgecolor="#1f2937", label="High (>=0.65)"),
            Patch(facecolor=TIER_COLORS["Medium"], edgecolor="#1f2937", label="Medium (0.45-0.64)"),
            Patch(facecolor=TIER_COLORS["Low"], edgecolor="#1f2937", label="Low (<0.45)"),
            Patch(facecolor="#94a3b8", alpha=0.55, label="20 m SGR Reserve (excl.)"),
            Line2D([0], [0], color="#64748b", ls=":", lw=1.2, label="Trails"),
            Line2D([0], [0], color="#111111", ls="--", lw=1.4, label="SGR Railway"),
        ],
        loc="lower left",
        fontsize=8,
        frameon=True,
    )

    # Top 10 horizontal bar chart
    y_labels = [f"#{int(r['rank'])} ({r['area_ha']:.2f} ha)" for _, r in top10.iterrows()]
    bar_colors = [TIER_COLORS[t] for t in top10["tier"]]
    bars = ax2.barh(y_labels, top10["priority_score"], color=bar_colors, edgecolor="#1f2937", lw=0.4)
    ax2.bar_label(bars, fmt="%.3f", padding=3, fontsize=8)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 1.05)
    ax2.set_xlabel("Priority Score (0-1)")
    ax2.set_title("Top 10 Sites by Score & Size")
    ax2.grid(axis="x", ls=":", alpha=0.6)

    plt.tight_layout()
    fig_path = OUT_DIR / "step5_restoration_map.png"
    fig.savefig(fig_path, dpi=180, bbox_inches="tight")

    print(f"\nSaved CSV       : {csv_path}")
    print(f"Saved GeoPackage: {gpkg_out}")
    print(f"Saved map/chart : {fig_path}")


if __name__ == "__main__":
    main()
