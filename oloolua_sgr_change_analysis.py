"""
Oloolua Forest: SGR Corridor Change Analysis
Step 3: Compute dNDVI change maps (Loss, No Change, Gain) in hectares,
        comparing both 2015 (dry-matched) and 2014-2015 baselines vs 2026.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import shape
import rasterio
from rasterio.features import shapes
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

# ---------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
GPKG_PATH = BASE_DIR / "oloolua_forest.gpkg"
OUT_DIR = BASE_DIR / "analysis_outputs"

UTM_CRS = "EPSG:32737"
NODATA_INT = -99

AFTER_TIF = OUT_DIR / "ndvi_2026_dry_30m.tif"
BASELINES = [
    ("2015_to_2026", "2015 vs 2026 (dry-matched)", OUT_DIR / "ndvi_2015_dry_30m.tif"),
    ("2014_15_to_2026", "2014-2015 vs 2026 (2-yr baseline)", OUT_DIR / "ndvi_2014_2015_baseline_30m.tif"),
]

# Primary cutoff for maps/GeoTIFFs, plus sensitivity checks
PRIMARY_THRESHOLD = 0.10
TEST_THRESHOLDS = [0.10, 0.12, 0.15]

CLASS_LABELS = {-1: "Loss", 0: "No Change", 1: "Gain"}
CLASS_COLORS = {-1: "#d62828", 0: "#dce7c8", 1: "#2d6a4f"}


def union_geoms(geom_series):
    if hasattr(geom_series, "union_all"):
        return geom_series.union_all()
    return geom_series.unary_union


def keep_polygons(gdf):
    if gdf.empty:
        return gdf
    return gdf[gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].copy()


def load_ndvi(path):
    with rasterio.open(path) as src:
        arr = src.read(1).astype(np.float32)
        profile = src.profile.copy()
        transform = src.transform
        bounds = src.bounds
    valid = np.isfinite(arr) & (arr >= -1.0) & (arr <= 1.0)
    return arr, valid, profile, transform, bounds


def classify_dndvi(dndvi, valid_mask, threshold):
    cls = np.full(dndvi.shape, NODATA_INT, dtype=np.int16)
    cls[valid_mask] = 0
    cls[valid_mask & (dndvi <= -threshold)] = -1
    cls[valid_mask & (dndvi >= threshold)] = 1
    return cls


def save_tif(arr, profile, out_path, dtype, nodata):
    prof = profile.copy()
    prof.update(dtype=dtype, count=1, nodata=nodata, compress="lzw")
    with rasterio.open(out_path, "w", **prof) as dst:
        dst.write(arr.astype(dtype), 1)


def vectorize_and_clip(cls_arr, valid_mask, transform, boundary_gdf):
    polys = [
        {"change_code": int(val), "geometry": shape(geom)}
        for geom, val in shapes(cls_arr.astype(np.int16), mask=valid_mask, transform=transform)
        if int(val) in (-1, 0, 1)
    ]
    gdf = gpd.GeoDataFrame(polys, crs=UTM_CRS)
    gdf = keep_polygons(gpd.clip(gdf, boundary_gdf))
    gdf["area_ha"] = gdf.geometry.area / 10_000.0
    return gdf


def summarize_areas(change_gdf):
    totals = change_gdf.groupby("change_code")["area_ha"].sum().reindex([-1, 0, 1], fill_value=0.0)
    total_ha = float(totals.sum())
    return {
        "Loss_ha": round(float(totals[-1]), 2),
        "Loss_pct": round(100.0 * float(totals[-1]) / total_ha, 1),
        "NoChange_ha": round(float(totals[0]), 2),
        "NoChange_pct": round(100.0 * float(totals[0]) / total_ha, 1),
        "Gain_ha": round(float(totals[1]), 2),
        "Gain_pct": round(100.0 * float(totals[1]) / total_ha, 1),
        "Total_ha": round(total_ha, 2),
    }


def main():
    print("Loading forest boundary and SGR line...")
    blocks = gpd.read_file(GPKG_PATH, layer="forest_blocks").to_crs(UTM_CRS)
    boundary_gdf = gpd.GeoDataFrame(geometry=[union_geoms(blocks.geometry)], crs=UTM_CRS)
    sgr = gpd.read_file(GPKG_PATH, layer="sgr_railway").to_crs(UTM_CRS)
    sgr_buf_60m = union_geoms(sgr.geometry).buffer(60)

    after, after_valid, profile, transform, bounds = load_ndvi(AFTER_TIF)
    in_sgr = rasterio.features.geometry_mask(
        [sgr_buf_60m], out_shape=after.shape, transform=transform, invert=True
    )

    summary_rows = []
    primary_maps = []

    for key, title, before_tif in BASELINES:
        before, before_valid, _, b_transform, _ = load_ndvi(before_tif)
        if before.shape != after.shape or b_transform != transform:
            raise RuntimeError(f"Raster grid mismatch between {before_tif.name} and {AFTER_TIF.name}")

        valid = before_valid & after_valid
        dndvi = np.where(valid, after - before, np.nan).astype(np.float32)

        forest_med = float(np.nanmedian(dndvi[valid]))
        sgr_med = float(np.nanmedian(dndvi[valid & in_sgr]))
        print(f"\n=== {title} ===")
        print(f"  Whole-forest median dNDVI : {forest_med:+.3f}")
        print(f"  SGR 60 m corridor dNDVI   : {sgr_med:+.3f}")

        # Save continuous dNDVI GeoTIFF
        dndvi_save = np.where(valid, dndvi, -9999.0).astype(np.float32)
        save_tif(dndvi_save, profile, OUT_DIR / f"step3_dndvi_{key}_30m.tif", "float32", -9999.0)

        for thresh in TEST_THRESHOLDS:
            cls = classify_dndvi(dndvi, valid, thresh)
            change_gdf = vectorize_and_clip(cls, valid, transform, boundary_gdf)
            stats = summarize_areas(change_gdf)
            row = {
                "Comparison": key,
                "Threshold": f"+/-{thresh:.2f}",
                **stats,
            }
            summary_rows.append(row)

            if thresh == PRIMARY_THRESHOLD:
                save_tif(cls, profile, OUT_DIR / f"step3_change_{key}_30m.tif", "int8", NODATA_INT)
                primary_maps.append((title, change_gdf, stats))

    summary_df = pd.DataFrame(summary_rows)
    csv_path = OUT_DIR / "step3_change_summary.csv"
    summary_df.to_csv(csv_path, index=False)

    print("\n=== Step 3: Change Area Summary (Clipped to Gazetted Boundary) ===")
    print(summary_df.to_string(index=False))

    # Side-by-side map at the primary threshold (+/-0.10)
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.2))
    legend_handles = [
        Patch(facecolor=CLASS_COLORS[c], edgecolor="none", label=CLASS_LABELS[c])
        for c in (-1, 0, 1)
    ]
    for ax, (title, gdf, stats) in zip(axes, primary_maps):
        for code in (0, 1, -1):
            sub = gdf[gdf["change_code"] == code]
            if not sub.empty:
                sub.plot(ax=ax, color=CLASS_COLORS[code], linewidth=0)
        boundary_gdf.boundary.plot(ax=ax, color="#1b4332", linewidth=1.0)
        sgr.plot(ax=ax, color="#111111", linestyle="--", linewidth=1.3)
        ax.set_xlim(bounds.left - 250, bounds.right + 250)
        ax.set_ylim(bounds.bottom - 250, bounds.top + 250)
        ax.set_title(
            f"{title}\n"
            f"Loss: {stats['Loss_ha']} ha ({stats['Loss_pct']}%) | "
            f"Gain: {stats['Gain_ha']} ha ({stats['Gain_pct']}%)",
            fontsize=10.5,
        )
        ax.set_axis_off()

    axes[0].legend(handles=legend_handles, loc="lower left", fontsize=9, frameon=True)
    fig.suptitle(
        f"Oloolua Forest NDVI Change (Threshold +/-{PRIMARY_THRESHOLD:.2f}, EPSG:32737)",
        fontsize=12.5,
    )
    plt.tight_layout()
    fig_path = OUT_DIR / "step3_change_map.png"
    fig.savefig(fig_path, dpi=180, bbox_inches="tight")

    print(f"\nSaved summary CSV : {csv_path}")
    print(f"Saved change map  : {fig_path}")


if __name__ == "__main__":
    main()
