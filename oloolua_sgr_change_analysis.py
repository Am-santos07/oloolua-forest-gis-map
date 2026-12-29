"""Oloolua Forest Step 6: Blind stratified accuracy validation & scoring."""

from pathlib import Path
import math
from xml.sax.saxutils import escape
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

BASE_DIR = Path(__file__).resolve().parent
GPKG_PATH = BASE_DIR / "oloolua_forest.gpkg"
OUT_DIR = BASE_DIR / "analysis_outputs"

UTM_CRS = "EPSG:32737"
WGS_CRS = "EPSG:4326"

SAMPLES_PER_CLASS = 30
MIN_SPACING_M = 45.0
RANDOM_SEED = 42

CODE_TO_LABEL = {-1: "Loss", 0: "No Change", 1: "Gain"}
CLASSES = ["Loss", "No Change", "Gain"]

BLIND_CSV = OUT_DIR / "step6_blind_check.csv"
KEY_CSV = OUT_DIR / "step6_sample_key.csv"
KML_PATH = OUT_DIR / "step6_validation_points.kml"
PTS_GPKG = OUT_DIR / "step6_validation_points.gpkg"
MAP_PNG = OUT_DIR / "step6_sample_map.png"
CM_CSV = OUT_DIR / "step6_confusion_matrix.csv"
METRICS_CSV = OUT_DIR / "step6_accuracy_metrics.csv"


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


def pick_spaced_indices(xs, ys, target_n, min_dist, rng):
    order = rng.permutation(len(xs))
    chosen = []
    chosen_xy = []
    min_d2 = min_dist * min_dist

    for idx in order:
        x, y = xs[idx], ys[idx]
        if all((x - cx) ** 2 + (y - cy) ** 2 >= min_d2 for cx, cy in chosen_xy):
            chosen.append(idx)
            chosen_xy.append((x, y))
            if len(chosen) >= target_n:
                return chosen

    # If a small class runs out of spaced spots, top up from remaining candidates
    chosen_set = set(chosen)
    for idx in order:
        if idx not in chosen_set:
            chosen.append(idx)
            if len(chosen) >= target_n:
                break
    return chosen


def write_kml(df, out_path):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        "  <Document>",
        "    <name>Oloolua Forest Validation Points (Blind)</name>",
    ]
    for _, r in df.iterrows():
        sid = escape(str(r["Sample_ID"]))
        lat, lon = float(r["lat"]), float(r["lon"])
        lines.extend([
            "    <Placemark>",
            f"      <name>{sid}</name>",
            f"      <description>Blind validation point {sid} (compare ~2015 vs 2025/2026)</description>",
            f"      <Point><coordinates>{lon:.6f},{lat:.6f},0</coordinates></Point>",
            "    </Placemark>",
        ])
    lines.extend(["  </Document>", "</kml>"])
    out_path.write_text("\n".join(lines), encoding="utf-8")


def generate_sample():
    print("Generating blind stratified random validation sample...")
    blocks = gpd.read_file(GPKG_PATH, layer="forest_blocks").to_crs(UTM_CRS)
    sgr = gpd.read_file(GPKG_PATH, layer="sgr_railway").to_crs(UTM_CRS)
    bnd_union = union_all(blocks.geometry)
    sgr_union = union_all(sgr.geometry)

    with rasterio.open(OUT_DIR / "step3_change_2015_to_2026_30m.tif") as src:
        cls_arr = src.read(1)
        tf = src.transform
        bnds = src.bounds
    with rasterio.open(OUT_DIR / "ndvi_2015_dry_30m.tif") as src:
        n15 = src.read(1).astype(np.float32)
    with rasterio.open(OUT_DIR / "ndvi_2026_dry_30m.tif") as src:
        n26 = src.read(1).astype(np.float32)
    with rasterio.open(OUT_DIR / "step3_dndvi_2015_to_2026_30m.tif") as src:
        dndvi = src.read(1).astype(np.float32)

    rng = np.random.default_rng(RANDOM_SEED)
    records = []

    for code, label in CODE_TO_LABEL.items():
        rows, cols = np.where(cls_arr == code)
        if len(rows) == 0:
            raise RuntimeError(f"No pixels found for class {label}.")
        xs, ys = rasterio.transform.xy(tf, rows, cols)
        xs = np.asarray(xs, dtype=float)
        ys = np.asarray(ys, dtype=float)

        pts_gs = gpd.GeoSeries(gpd.points_from_xy(xs, ys), crs=UTM_CRS)
        inside = pts_gs.within(bnd_union).to_numpy()
        rows, cols, xs, ys = rows[inside], cols[inside], xs[inside], ys[inside]

        k = min(SAMPLES_PER_CLASS, len(rows))
        picked = pick_spaced_indices(xs, ys, k, MIN_SPACING_M, rng)
        print(f"  {label:<10}: {k} points selected from {len(rows)} interior pixels")

        for idx in picked:
            r, c = int(rows[idx]), int(cols[idx])
            records.append({
                "Predicted_Class": label,
                "x_utm": xs[idx],
                "y_utm": ys[idx],
                "ndvi_2015": round(float(n15[r, c]), 3),
                "ndvi_2026": round(float(n26[r, c]), 3),
                "dndvi": round(float(dndvi[r, c]), 3),
            })

    # Shuffle order so Sample_ID gives no clue about predicted class
    order = rng.permutation(len(records))
    records = [records[i] for i in order]

    gdf_utm = gpd.GeoDataFrame(
        records,
        geometry=gpd.points_from_xy([r["x_utm"] for r in records], [r["y_utm"] for r in records]),
        crs=UTM_CRS,
    )
    gdf_utm["Sample_ID"] = [f"P{i + 1:03d}" for i in range(len(gdf_utm))]
    gdf_utm["dist_to_sgr_m"] = gdf_utm.geometry.distance(sgr_union).round(1)

    gdf_wgs = gdf_utm.to_crs(WGS_CRS)
    gdf_wgs["lat"] = gdf_wgs.geometry.y.round(6)
    gdf_wgs["lon"] = gdf_wgs.geometry.x.round(6)
    gdf_wgs["Google_Maps_Sat"] = gdf_wgs.apply(
        lambda r: f"https://www.google.com/maps?q={r['lat']:.6f},{r['lon']:.6f}&t=k&z=19",
        axis=1,
    )

    # Save blind check sheet (no predicted class)
    blind_df = gdf_wgs[["Sample_ID", "lat", "lon", "Google_Maps_Sat"]].copy()
    blind_df["Observed_Class"] = ""
    blind_df["Notes"] = ""
    blind_df.to_csv(BLIND_CSV, index=False)

    # Save answer key separately
    key_cols = [
        "Sample_ID", "Predicted_Class", "ndvi_2015", "ndvi_2026",
        "dndvi", "dist_to_sgr_m", "lat", "lon",
    ]
    gdf_wgs[key_cols].to_csv(KEY_CSV, index=False)

    # Save KML and GeoPackage without class labels (blind viewing)
    write_kml(blind_df, KML_PATH)
    gdf_wgs[["Sample_ID", "lat", "lon", "geometry"]].to_file(
        PTS_GPKG, layer="validation_points", driver="GPKG"
    )

    # Quick overview map showing spatial spread (points colored black = blind reference map)
    fig, ax = plt.subplots(figsize=(7.2, 6.8))
    blocks.plot(ax=ax, color="#e8f3e8", edgecolor="#1b4332", lw=1.0)
    sgr.plot(ax=ax, color="#111111", ls="--", lw=1.4)
    gdf_utm.plot(ax=ax, color="#2563eb", edgecolor="white", markersize=28, lw=0.6, zorder=4)
    ax.set_xlim(bnds.left - 250, bnds.right + 250)
    ax.set_ylim(bnds.bottom - 250, bnds.top + 250)
    ax.set_title(f"Oloolua Forest: {len(gdf_utm)} Stratified Random Validation Points")
    ax.set_axis_off()
    ax.legend(
        handles=[
            Patch(facecolor="#e8f3e8", edgecolor="#1b4332", label="Gazetted Forest"),
            Line2D([0], [0], color="#111111", ls="--", lw=1.4, label="SGR Railway"),
            Line2D([0], [0], marker="o", color="w", markerfacecolor="#2563eb",
                   markersize=7, label=f"Sample Points (n={len(gdf_utm)})"),
        ],
        loc="lower left",
        fontsize=8.5,
        frameon=True,
    )
    plt.tight_layout()
    fig.savefig(MAP_PNG, dpi=170, bbox_inches="tight")

    print("\nSaved Step 6 sample files:")
    print(f"  Blind check CSV : {BLIND_CSV}")
    print(f"  Google Earth KML: {KML_PATH}")
    print(f"  GeoPackage pts  : {PTS_GPKG}")
    print(f"  Answer key CSV  : {KEY_CSV}  (keep closed until done checking)")
    print(f"  Overview map    : {MAP_PNG}")
    print("\nNext: Fill 'Observed_Class' (Loss, No Change, or Gain) in step6_blind_check.csv,")
    print("save it, and run this script again to compute the confusion matrix and accuracy.")


def score_validation():
    blind = pd.read_csv(BLIND_CSV, dtype=str).fillna("")
    key = pd.read_csv(KEY_CSV)

    filled_mask = blind["Observed_Class"].str.strip() != ""
    if int(filled_mask.sum()) == 0:
        print("step6_blind_check.csv already exists, but Observed_Class is still empty.")
        print(f"Open {BLIND_CSV} (and drag {KML_PATH.name} into Google Earth Pro),")
        print("enter Loss, No Change, or Gain for each checked point, save, and re-run.")
        return

    merged = blind[filled_mask].merge(key[["Sample_ID", "Predicted_Class"]], on="Sample_ID", how="inner")
    merged["Obs_Clean"] = merged["Observed_Class"].apply(normalize_label)

    bad = merged[merged["Obs_Clean"].isna()]
    if not bad.empty:
        print("Warning: skipping rows with unrecognized Observed_Class values:")
        print(bad[["Sample_ID", "Observed_Class"]].to_string(index=False))
        merged = merged[merged["Obs_Clean"].notna()].copy()

    n_total = len(merged)
    if n_total == 0:
        raise RuntimeError("No valid Observed_Class labels found.")

    # Confusion matrix: rows = Predicted (map), columns = Observed (reference)
    cm = pd.crosstab(
        pd.Categorical(merged["Predicted_Class"], categories=CLASSES),
        pd.Categorical(merged["Obs_Clean"], categories=CLASSES),
        dropna=False,
    )
    cm.index.name = "Predicted \\ Observed"
    cm_with_tot = cm.copy()
    cm_with_tot["Row_Total"] = cm_with_tot.sum(axis=1)
    cm_with_tot.loc["Col_Total"] = cm_with_tot.sum(axis=0)
    cm_with_tot.to_csv(CM_CSV)

    # Mapped area weights from Step 3 (2015 vs 2026, +/-0.10)
    s3 = pd.read_csv(OUT_DIR / "step3_change_summary.csv")
    row_s3 = s3[(s3["Comparison"] == "2015_to_2026") & (s3["Threshold"] == "+/-0.10")].iloc[0]
    area_map = {
        "Loss": float(row_s3["Loss_ha"]),
        "No Change": float(row_s3["NoChange_ha"]),
        "Gain": float(row_s3["Gain_ha"]),
    }
    total_area = sum(area_map.values())
    weights = {c: area_map[c] / total_area for c in CLASSES}

    # Area-proportion matrix (Olofsson et al. 2014)
    p_ij = pd.DataFrame(0.0, index=CLASSES, columns=CLASSES)
    user_acc = {}
    var_o = 0.0
    for pred in CLASSES:
        n_i = int(cm.loc[pred].sum())
        if n_i == 0:
            user_acc[pred] = np.nan
            continue
        p_ij.loc[pred] = weights[pred] * (cm.loc[pred].astype(float) / n_i)
        u_i = float(cm.loc[pred, pred]) / n_i
        user_acc[pred] = u_i
        if n_i > 1:
            var_o += (weights[pred] ** 2) * (u_i * (1.0 - u_i) / (n_i - 1))

    diag_correct = sum(int(cm.loc[c, c]) for c in CLASSES)
    simple_oa = 100.0 * diag_correct / n_total
    weighted_oa = 100.0 * sum(float(p_ij.loc[c, c]) for c in CLASSES)
    ci95 = 100.0 * 1.96 * math.sqrt(max(var_o, 0.0))

    metric_rows = []
    for c in CLASSES:
        col_prop = float(p_ij[c].sum())
        prod_w = (float(p_ij.loc[c, c]) / col_prop) if col_prop > 0 else np.nan
        col_raw = int(cm[c].sum())
        prod_raw = (float(cm.loc[c, c]) / col_raw) if col_raw > 0 else np.nan
        u = user_acc[c]
        metric_rows.append({
            "Class": c,
            "Mapped_ha": round(area_map[c], 2),
            "Area_Weight_pct": round(100.0 * weights[c], 1),
            "n_Predicted": int(cm.loc[c].sum()),
            "Users_Acc_pct": round(100.0 * u, 1) if pd.notna(u) else np.nan,
            "Producers_Acc_Weighted_pct": round(100.0 * prod_w, 1) if pd.notna(prod_w) else np.nan,
            "Producers_Acc_Sample_pct": round(100.0 * prod_raw, 1) if pd.notna(prod_raw) else np.nan,
        })

    metrics_df = pd.DataFrame(metric_rows)
    metrics_df.to_csv(METRICS_CSV, index=False)

    print(f"\n=== Step 6A: Confusion Matrix (n = {n_total} checked points) ===")
    print(cm_with_tot.to_string())
    print("\n=== Step 6B: Accuracy Summary ===")
    print(f"  Simple sample overall accuracy : {simple_oa:.1f}% ({diag_correct}/{n_total})")
    print(f"  Area-weighted overall accuracy : {weighted_oa:.1f}% (+/- {ci95:.1f}%, 95% CI)")
    print("\n=== Step 6C: Per-Class Accuracy ===")
    print(metrics_df.to_string(index=False))
    print(f"\nSaved {CM_CSV.name} and {METRICS_CSV.name} in {OUT_DIR}")


def main():
    if not BLIND_CSV.exists():
        generate_sample()
    else:
        score_validation()


if __name__ == "__main__":
    main()
