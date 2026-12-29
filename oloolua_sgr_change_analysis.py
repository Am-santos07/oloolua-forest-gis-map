"""Oloolua Forest Step 4: SGR distance bands, edge control, and correlation."""

from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import shape
import rasterio
from rasterio.features import shapes, geometry_mask
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

BASE_DIR = Path(__file__).resolve().parent
GPKG_PATH = BASE_DIR / "oloolua_forest.gpkg"
OUT_DIR = BASE_DIR / "analysis_outputs"
UTM_CRS = "EPSG:32737"
PRIMARY_T, SEVERE_T = 0.10, 0.15

SGR_BANDS = [
    (0, 50, "0-50m"),
    (50, 100, "50-100m"),
    (100, 250, "100-250m"),
    (250, 500, "250-500m"),
    (500, None, ">500m"),
]
BAND_COLORS = ["#f1f5f9", "#e2e8f0", "#cbd5e1", "#94a3b8", "#64748b"]

def union_all(s):
    return s.union_all() if hasattr(s, "union_all") else s.unary_union

def keep_polys(gdf):
    if gdf.empty:
        return gdf
    gdf = gdf.explode(index_parts=False)
    return gdf[gdf.geometry.geom_type == "Polygon"].copy()

def load_dndvi(path):
    with rasterio.open(path) as src:
        arr, tf, bnd = src.read(1).astype(np.float32), src.transform, src.bounds
    return arr, np.isfinite(arr) & (arr >= -2.0) & (arr <= 2.0), tf, bnd

def classify_clip(d, valid, thresh, tf, bnd_gdf):
    cls = np.full(d.shape, -99, dtype=np.int16)
    cls[valid] = 0
    cls[valid & (d <= -thresh)] = -1
    cls[valid & (d >= thresh)] = 1
    polys = [{"code": int(v), "geometry": shape(g)} for g, v in shapes(cls, mask=valid, transform=tf) if int(v) in (-1, 0, 1)]
    return keep_polys(gpd.clip(gpd.GeoDataFrame(polys, crs=UTM_CRS), bnd_gdf))

def area_in(gdf, mask_gdf):
    if gdf.empty or mask_gdf.empty:
        return 0.0
    return float(keep_polys(gpd.clip(gdf, mask_gdf)).geometry.area.sum() / 10_000.0)

def spearman(x, y):
    return float(pd.Series(x).rank().corr(pd.Series(y).rank()))

def main():
    blocks = gpd.read_file(GPKG_PATH, layer="forest_blocks").to_crs(UTM_CRS)
    sgr = gpd.read_file(GPKG_PATH, layer="sgr_railway").to_crs(UTM_CRS)
    bnd_union = union_all(blocks.geometry)
    bnd_gdf = gpd.GeoDataFrame(geometry=[bnd_union], crs=UTM_CRS)
    sgr_union = union_all(sgr.geometry)
    parts = len(bnd_union.geoms) if hasattr(bnd_union, "geoms") else 1
    print(f"Dissolved forest polygons: {parts} | Area: {bnd_union.area / 10_000.0:.2f} ha")

    # Close narrow SGR split gap so it is not treated as an outer forest edge
    outer_edge = bnd_union.buffer(20).buffer(-20).boundary

    d15, v15, tf, bnds = load_dndvi(OUT_DIR / "step3_dndvi_2015_to_2026_30m.tif")
    d1415, v1415, _, _ = load_dndvi(OUT_DIR / "step3_dndvi_2014_15_to_2026_30m.tif")

    g15 = classify_clip(d15, v15, PRIMARY_T, tf, bnd_gdf)
    loss15, gain15 = g15[g15["code"] == -1], g15[g15["code"] == 1]
    loss15_sev = classify_clip(d15, v15, SEVERE_T, tf, bnd_gdf)
    loss15_sev = loss15_sev[loss15_sev["code"] == -1]
    loss1415 = classify_clip(d1415, v1415, PRIMARY_T, tf, bnd_gdf)
    loss1415 = loss1415[loss1415["code"] == -1]

    # 1. Distance bands from SGR
    band_rows, band_polys = [], []
    for inner, outer, label in SGR_BANDS:
        if inner == 0:
            raw = sgr_union.buffer(outer)
        elif outer is None:
            raw = bnd_union.difference(sgr_union.buffer(inner))
        else:
            raw = sgr_union.buffer(outer).difference(sgr_union.buffer(inner))
        inter = raw.intersection(bnd_union)
        if inter.is_empty:
            continue
        rg = keep_polys(gpd.GeoDataFrame([{"band": label, "geometry": inter}], crs=UTM_CRS))
        b_ha = float(rg.geometry.area.sum() / 10_000.0)
        if b_ha <= 0:
            continue
        clean = union_all(rg.geometry)
        l15_ha, g15_ha = area_in(loss15, rg), area_in(gain15, rg)
        lsev_ha, l1415_ha = area_in(loss15_sev, rg), area_in(loss1415, rg)
        in_b = geometry_mask([clean], out_shape=d15.shape, transform=tf, invert=True)
        vals = d15[v15 & in_b]
        band_rows.append({
            "Distance_Band": label, "Forest_ha": round(b_ha, 2),
            "Loss_ha_2015": round(l15_ha, 2), "Loss_pct_2015": round(100 * l15_ha / b_ha, 1),
            "Severe_pct_2015": round(100 * lsev_ha / b_ha, 1), "Gain_pct_2015": round(100 * g15_ha / b_ha, 1),
            "Median_dNDVI_2015": round(float(np.median(vals)), 3) if vals.size else np.nan,
            "Loss_pct_2014_15": round(100 * l1415_ha / b_ha, 1),
        })
        band_polys.append({"band": label, "geometry": clean})

    bands_df = pd.DataFrame(band_rows)
    bands_df.to_csv(OUT_DIR / "step4_sgr_distance_bands.csv", index=False)
    bands_gdf = gpd.GeoDataFrame(band_polys, crs=UTM_CRS)
    bands_gdf.to_file(OUT_DIR / "step4_distance_bands.gpkg", layer="sgr_distance_bands", driver="GPKG")
    print("\n=== Step 4A: Forest Change by Distance from SGR ===")
    print(bands_df.to_string(index=False))

    near = bands_df.loc[bands_df["Distance_Band"] == "0-50m", "Loss_pct_2015"]
    far = bands_df.loc[bands_df["Distance_Band"] == ">500m", "Loss_pct_2015"]
    if not near.empty and not far.empty and float(far.iloc[0]) > 0:
        print(f"\nRatio (0-50m / >500m): {float(near.iloc[0]) / float(far.iloc[0]):.2f}x higher next to SGR")

    # 2. Control check: SGR corridor vs outer forest edge
    sgr100, sgr250, edge100 = sgr_union.buffer(100), sgr_union.buffer(250), outer_edge.buffer(100)
    zones = [
        ("Near SGR (0-100m), interior (>100m edge)", sgr100.difference(edge100)),
        ("Near SGR (0-100m) + outer edge (0-100m)", sgr100.intersection(edge100)),
        ("Mid-buffer (100-250m from SGR)", sgr250.difference(sgr100)),
        ("Outer edge (0-100m), far from SGR (>250m)", edge100.difference(sgr250)),
        ("Core interior (>100m edge, >250m SGR)", bnd_union.difference(edge100.union(sgr250))),
    ]
    ctrl_rows = []
    for name, raw in zones:
        inter = raw.intersection(bnd_union)
        if inter.is_empty:
            continue
        zg = keep_polys(gpd.GeoDataFrame([{"zone": name, "geometry": inter}], crs=UTM_CRS))
        z_ha = float(zg.geometry.area.sum() / 10_000.0)
        if z_ha <= 0:
            continue
        clean_z = union_all(zg.geometry)
        l15_ha, lsev_ha = area_in(loss15, zg), area_in(loss15_sev, zg)
        in_z = geometry_mask([clean_z], out_shape=d15.shape, transform=tf, invert=True)
        vals = d15[v15 & in_z]
        ctrl_rows.append({
            "Zone": name, "Forest_ha": round(z_ha, 2), "Loss_ha_2015": round(l15_ha, 2),
            "Loss_pct_2015": round(100 * l15_ha / z_ha, 1), "Severe_pct_2015": round(100 * lsev_ha / z_ha, 1),
            "Median_dNDVI_2015": round(float(np.median(vals)), 3) if vals.size else np.nan,
        })
    ctrl_df = pd.DataFrame(ctrl_rows)
    ctrl_df.to_csv(OUT_DIR / "step4_sgr_vs_edge_control.csv", index=False)
    print("\n=== Step 4B: SGR Corridor vs Outer Forest Edge Control ===")
    print(ctrl_df.to_string(index=False))

    # 3. Pixel-level Spearman correlation
    rows, cols = np.where(v15)
    xs, ys = rasterio.transform.xy(tf, rows, cols)
    pts = gpd.GeoSeries(gpd.points_from_xy(np.asarray(xs, float), np.asarray(ys, float)), crs=UTM_CRS)
    r_sgr = spearman(pts.distance(sgr_union).to_numpy(), d15[v15])
    r_edge = spearman(pts.distance(outer_edge).to_numpy(), d15[v15])
    print("\n=== Step 4C: Pixel-Level Spearman Correlation (2015 vs 2026) ===")
    print(f"Valid pixels: {int(v15.sum())} | Dist to SGR rho: {r_sgr:+.3f} | Dist to edge rho: {r_edge:+.3f}")

    # 4. Two-panel figure
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.6))
    for i, (_, row) in enumerate(bands_gdf.iterrows()):
        gpd.GeoDataFrame(geometry=[row.geometry], crs=UTM_CRS).plot(ax=ax1, color=BAND_COLORS[i % 5], edgecolor="#64748b", lw=0.35)
    if not loss15.empty:
        loss15.plot(ax=ax1, color="#d62828", lw=0, alpha=0.88)
    sgr.plot(ax=ax1, color="#111111", ls="--", lw=1.5)
    bnd_gdf.boundary.plot(ax=ax1, color="#1b4332", lw=1.1)
    ax1.set_xlim(bnds.left - 250, bnds.right + 250)
    ax1.set_ylim(bnds.bottom - 250, bnds.top + 250)
    ax1.set_title("SGR Distance Bands & 2015-2026 Loss")
    ax1.set_axis_off()
    ax1.legend(handles=[
        Patch(facecolor="#d62828", label="Loss (dNDVI <= -0.10)"),
        Line2D([0], [0], color="#111111", ls="--", lw=1.5, label="SGR Railway"),
        Line2D([0], [0], color="#1b4332", lw=1.2, label="Forest Boundary"),
    ], loc="lower left", fontsize=8.5, frameon=True)

    x, w = np.arange(len(bands_df)), 0.36
    b1 = ax2.bar(x - w / 2, bands_df["Loss_pct_2015"], width=w, color="#d62828", label="Loss (dNDVI <= -0.10)")
    b2 = ax2.bar(x + w / 2, bands_df["Severe_pct_2015"], width=w, color="#7f1d1d", label="Severe (dNDVI <= -0.15)")
    ax2.bar_label(b1, fmt="%.1f%%", padding=2, fontsize=8)
    ax2.bar_label(b2, fmt="%.1f%%", padding=2, fontsize=8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(bands_df["Distance_Band"])
    ax2.set_xlabel("Distance Band from SGR")
    ax2.set_ylabel("% of Forest Band Lost")
    ax2.set_title("Forest Loss (%) by Distance from SGR (2015-2026)")
    ax2.grid(axis="y", ls=":", alpha=0.6)
    ax2.legend(fontsize=8.5, frameon=True)
    ax2.set_ylim(0, max(bands_df["Loss_pct_2015"].max() * 1.25, 10))
    plt.tight_layout()
    fig.savefig(OUT_DIR / "step4_sgr_distance_bands.png", dpi=180, bbox_inches="tight")
    print(f"\nSaved CSVs, step4_distance_bands.gpkg, and step4_sgr_distance_bands.png in {OUT_DIR}")

if __name__ == "__main__":
    main()
