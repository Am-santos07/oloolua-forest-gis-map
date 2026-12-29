from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape

BASE = Path(".")
GPKG = BASE / "oloolua_forest.gpkg"
OUT = BASE / "analysis_outputs"
CRS = "EPSG:32737"

blocks = gpd.read_file(GPKG, layer="forest_blocks").to_crs(CRS)
sgr = gpd.read_file(GPKG, layer="sgr_railway").to_crs(CRS)
forest = blocks.geometry.union_all()
sgr_line = sgr.geometry.union_all()

with rasterio.open(OUT / "step3_change_2015_to_2026_30m.tif") as src:
    arr = src.read(1)
    tf, src_crs, nd = src.transform, src.crs, src.nodata

valid = np.isin(arr, [-1, 0, 1]) & (arr != nd if nd is not None else True)
feats = [
    {"cls": int(v), "geometry": shape(g).buffer(0)}
    for g, v in shapes(arr.astype(np.int16), mask=valid, transform=tf)
    if int(v) in (-1, 0, 1)
]
cls_gdf = gpd.clip(gpd.GeoDataFrame(feats, crs=src_crs).to_crs(CRS), forest)

with rasterio.open(OUT / "step3_dndvi_2015_to_2026_30m.tif") as src:
    dn = src.read(1).astype(float)
    dn_nd = src.nodata
    pm = valid & np.isfinite(dn) & (dn != dn_nd if dn_nd is not None else True)
    r, c = np.where(pm)
    xs, ys = rasterio.transform.xy(tf, r, c)
    pts = gpd.GeoDataFrame({"d": dn[r, c]}, geometry=gpd.points_from_xy(xs, ys), crs=src_crs).to_crs(CRS)
pts = pts[pts.within(forest)].copy()
pts["dist"] = pts.geometry.distance(sgr_line)

def measure(label, geom, pmask):
    tot = cls_gdf.geometry.intersection(geom).area.sum() / 10_000
    loss = cls_gdf.loc[cls_gdf["cls"] == -1].geometry.intersection(geom).area.sum() / 10_000
    gain = cls_gdf.loc[cls_gdf["cls"] == 1].geometry.intersection(geom).area.sum() / 10_000
    med = float(pts.loc[pmask, "d"].median()) if pmask.any() else np.nan
    return {
        "Band": label, "Forest_ha": round(tot, 2), "Loss_ha": round(loss, 2),
        "Loss_pct": round(100 * loss / tot, 1) if tot else 0.0,
        "Gain_pct": round(100 * gain / tot, 1) if tot else 0.0,
        "Median_dNDVI": round(med, 3),
    }

b20, b50, b100, b250, b500 = [sgr_line.buffer(d) for d in (20, 50, 100, 250, 500)]
rows = [
    measure("0-20m (SGR reserve)", forest.intersection(b20), pts["dist"] < 20),
    measure("20-50m (outside)", forest.intersection(b50.difference(b20)), (pts["dist"] >= 20) & (pts["dist"] < 50)),
    measure("50-100m", forest.intersection(b100.difference(b50)), (pts["dist"] >= 50) & (pts["dist"] < 100)),
    measure("100-250m", forest.intersection(b250.difference(b100)), (pts["dist"] >= 100) & (pts["dist"] < 250)),
    measure("250-500m", forest.intersection(b500.difference(b250)), (pts["dist"] >= 250) & (pts["dist"] < 500)),
    measure(">500m", forest.difference(b500), pts["dist"] >= 500),
]
df = pd.DataFrame(rows)
df.to_csv(OUT / "step4_sgr_reserve_split.csv", index=False)
print(df.to_string(index=False))

far = float(df.loc[df["Band"] == ">500m", "Loss_pct"].iloc[0])
tot_loss = float(df["Loss_ha"].sum())
print(f"\nTotal Forest: {df['Forest_ha'].sum():.2f} ha | Total Loss: {tot_loss:.2f} ha")
for lbl in ("0-20m (SGR reserve)", "20-50m (outside)", "50-100m"):
    row = df.loc[df["Band"] == lbl].iloc[0]
    print(f"{lbl:<20}: {row['Loss_ha']:.2f} ha ({100*row['Loss_ha']/tot_loss:.1f}% of loss) | {row['Loss_pct']:.1f}% rate ({row['Loss_pct']/far:.1f}x vs >500m)")