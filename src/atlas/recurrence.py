"""Recurrencia de inundación por píxel y por parroquia (MVP 2, ``D-004``).

Recurrencia por píxel = días con inundación / días en que GFM podía detectar agua
(``flood_days / sens_days``). Contar solo los días inundados sesgaría hacia las zonas
con más pasadas del satélite; dividir por los días *sensibles* corrige ese sesgo.

Clases (``uint8``):

- ``0`` sin inundación detectada;
- ``1`` **ocasional**: inundado un solo día;
- ``2`` **recurrente**: inundado 2 días o más, en menos de la mitad de las pasadas sensibles;
- ``3`` **persistente**: inundado en al menos la mitad de las pasadas sensibles (agua que no
  drena; puede incluir cuerpos de agua estacionales o acuicultura no incluidos en la máscara
  de referencia de GFM, por eso se reporta aparte);
- ``255`` sin dato: menos de ``MIN_SENS_DAYS`` días sensibles (la proporción no es confiable).

La recurrencia es **relativa al periodo analizado** (desde ``config.START_DATE`` hasta el
corte); no es una frecuencia histórica ni un periodo de retorno.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from affine import Affine
from rasterio import features

from atlas import config, gfm, impact

MIN_SENS_DAYS = 10
RECURRENT_MIN_DAYS = 2
PERSISTENT_MIN_RATIO = 0.5
NODATA = 255

CLASS_NAMES = {1: "ocasional", 2: "recurrente", 3: "persistente"}
LAYER = "recurrencia"

LIMITACIONES_RECURRENCIA = [
    "La recurrencia es relativa al periodo analizado (El Niño 2026–27); no es una frecuencia histórica ni un periodo de retorno.",
    "Solo cuenta días con pasada de Sentinel-1: inundaciones que suben y bajan entre pasadas no se registran.",
    "Solo se calcula donde GFM puede detectar agua (fuera de su máscara de exclusión): zonas urbanas, vegetación densa y relieve alto quedan fuera.",
    "La clase persistente puede incluir cuerpos de agua estacionales o acuicultura que no están en la máscara de referencia de GFM.",
]


def classify(
    flood_days: np.ndarray,
    sens_days: np.ndarray,
    *,
    min_sens: int = MIN_SENS_DAYS,
    recurrent_min_days: int = RECURRENT_MIN_DAYS,
    persistent_ratio: float = PERSISTENT_MIN_RATIO,
) -> np.ndarray:
    """Clase de recurrencia por píxel (ver docstring del módulo). Opera sin copias ``int64``."""
    cls = np.zeros(flood_days.shape, dtype="uint8")
    flooded = flood_days > 0
    cls[flooded] = 1
    cls[flood_days >= recurrent_min_days] = 2
    # persistente: flood >= ratio * sens, evaluado solo en píxeles inundados para ahorrar memoria
    idx = np.nonzero(flooded)
    f = flood_days[idx].astype("float32")
    s = sens_days[idx].astype("float32")
    persistent = (s > 0) & (f >= persistent_ratio * s) & (f >= recurrent_min_days)
    cls[idx[0][persistent], idx[1][persistent]] = 3
    cls[sens_days < min_sens] = NODATA
    return cls


def ratio_percent(flood_days: np.ndarray, sens_days: np.ndarray, *, min_sens: int = MIN_SENS_DAYS) -> np.ndarray:
    """Recurrencia en % entero (0–100, ``uint8``); ``255`` donde hay menos de ``min_sens`` días sensibles."""
    out = np.zeros(flood_days.shape, dtype="uint8")
    idx = np.nonzero(flood_days)
    f = flood_days[idx].astype("float32")
    s = np.maximum(sens_days[idx].astype("float32"), 1)
    out[idx] = np.clip(np.rint(100 * np.minimum(f, s) / s), 0, 100).astype("uint8")
    out[sens_days < min_sens] = NODATA
    return out


def class_polygons(classes: np.ndarray, transform: Affine, crs: str, inside: np.ndarray | None = None) -> gpd.GeoDataFrame:
    """Polígonos disueltos por clase (1–3) en ``EPSG:4326``, columna ``clase`` (texto) y ``clase_id``."""
    rows = []
    for cid, name in CLASS_NAMES.items():
        mask = classes == cid
        if inside is not None:
            mask &= inside
        if not mask.any():
            continue
        polys = gfm.mask_to_polygons(mask, transform, crs)
        rows.append({"clase_id": cid, "clase": name, "geometry": polys.geometry.union_all()})
    if not rows:
        return gpd.GeoDataFrame({"clase_id": [], "clase": []}, geometry=[], crs=config.CRS_STORAGE)
    return gpd.GeoDataFrame(rows, crs=config.CRS_STORAGE)


def zonal_recurrence(
    stack: gfm.GfmStack,
    zones: gpd.GeoDataFrame,
    classes: np.ndarray,
    id_col: str = "parroquia_codigo",
    block_rows: int = 1024,
) -> pd.DataFrame:
    """Por zona: recurrencia media de los píxeles inundados, días máximos y % de píxeles por clase.

    Las áreas en km² se calculan aparte, sobre polígonos en ``CRS_METRIC`` (AGENTS §3.4).
    """
    z = zones.to_crs(stack.crs).reset_index(drop=True)
    shapes = [(geom, i + 1) for i, geom in enumerate(z.geometry)]
    n = len(z) + 1
    flooded = np.zeros(n)
    ratio_sum = np.zeros(n)
    days_max = np.zeros(n)
    height, width = stack.flood_days.shape
    for r0 in range(0, height, block_rows):
        r1 = min(r0 + block_rows, height)
        tr = stack.transform @ Affine.translation(0, r0)
        labels = features.rasterize(shapes, out_shape=(r1 - r0, width), transform=tr, fill=0, dtype="int32").ravel()
        f = stack.flood_days[r0:r1].ravel()
        s = stack.sens_days[r0:r1].ravel()
        c = classes[r0:r1].ravel()
        ok = (f > 0) & (c != NODATA)
        if not ok.any():
            continue
        lab = labels[ok]
        fv = f[ok].astype("float64")
        sv = np.maximum(s[ok].astype("float64"), 1)
        flooded += np.bincount(lab, minlength=n)
        ratio_sum += np.bincount(lab, weights=np.minimum(fv, sv) / sv, minlength=n)
        np.maximum.at(days_max, lab, fv)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_ratio = np.where(flooded > 0, ratio_sum / flooded, np.nan)
    return pd.DataFrame(
        {
            "recurrencia_media_pct": 100.0 * mean_ratio[1:],
            "dias_inundado_max": days_max[1:].astype(int),
        },
        index=pd.Index(z[id_col].to_numpy(), name=id_col),
    )


def class_areas(parroquias: gpd.GeoDataFrame, polygons: gpd.GeoDataFrame) -> pd.DataFrame:
    """km² por parroquia y clase (``area_ocasional_km2``, ``area_recurrente_km2``, ``area_persistente_km2``)."""
    cols = [f"area_{name}_km2" for name in CLASS_NAMES.values()]
    out = pd.DataFrame(0.0, index=pd.Index(parroquias["parroquia_codigo"], name="parroquia_codigo"), columns=cols)
    if polygons.empty:
        return out
    parr_m = parroquias[["parroquia_codigo", "geometry"]].to_crs(config.CRS_METRIC)
    poly_m = polygons.to_crs(config.CRS_METRIC)
    poly_m["geometry"] = poly_m.geometry.make_valid()
    inter = gpd.overlay(parr_m, poly_m, how="intersection", keep_geom_type=False)
    inter["km2"] = inter.geometry.area / 1e6
    piv = inter.pivot_table(index="parroquia_codigo", columns="clase", values="km2", aggfunc="sum")
    for name in CLASS_NAMES.values():
        if name in piv:
            out.loc[piv.index, f"area_{name}_km2"] = piv[name]
    return out.fillna(0.0)


def compute_recurrence(
    stack: gfm.GfmStack,
    parroquias: gpd.GeoDataFrame,
    *,
    population_raster: Path | str | None = None,
) -> tuple[pd.DataFrame, gpd.GeoDataFrame]:
    """Tabla por parroquia (todas) y polígonos de recurrencia recortados a las parroquias."""
    inside = features.rasterize(
        [(g, 1) for g in parroquias.to_crs(stack.crs).geometry], out_shape=stack.flood_days.shape,
        transform=stack.transform, dtype="uint8",
    ).astype(bool)
    classes = classify(stack.flood_days, stack.sens_days)
    polygons = class_polygons(classes, stack.transform, stack.crs, inside=inside)

    base_cols = [c for c in ("parroquia_codigo", "parroquia", "canton_codigo", "canton", "area_km2") if c in parroquias]
    table = parroquias[base_cols].set_index("parroquia_codigo")
    table = table.join(class_areas(parroquias, polygons))
    table["area_recurrente_o_persistente_km2"] = table["area_recurrente_km2"] + table["area_persistente_km2"]
    table = table.join(zonal_recurrence(stack, parroquias, classes))

    table["poblacion_zona_recurrente"] = 0.0
    if population_raster is not None:
        rec = polygons[polygons["clase_id"] >= 2]
        if not rec.empty:
            pieces = impact.flood_pieces(parroquias, rec)
            pop = impact.population_exposed(population_raster, pieces)
            pop = pop.groupby(level=0).sum()
            table.loc[pop.index, "poblacion_zona_recurrente"] = pop.to_numpy()
    table = table.sort_values(["area_recurrente_o_persistente_km2", "poblacion_zona_recurrente"], ascending=False)
    return table.reset_index(), polygons


def write_package(table: pd.DataFrame, polygons: gpd.GeoDataFrame, meta: dict, out_dir: Path | str,
                  prefix: str = "manabi") -> dict[str, Path]:
    """``<prefix>_recurrencia_parroquias.csv``, ``<prefix>_recurrencia.gpkg`` (capa ``recurrencia``) y meta JSON."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "csv": out_dir / f"{prefix}_recurrencia_parroquias.csv",
        "gpkg": out_dir / f"{prefix}_recurrencia.gpkg",
        "meta": out_dir / f"{prefix}_recurrencia_meta.json",
    }
    table.to_csv(paths["csv"], index=False, encoding="utf-8")
    paths["gpkg"].unlink(missing_ok=True)
    polygons.to_crs(config.CRS_STORAGE).to_file(paths["gpkg"], layer=LAYER, driver="GPKG")
    meta = {
        "version_esquema": "1.0",
        "generado_el": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "crs": config.CRS_STORAGE,
        "definicion": "recurrencia = días con inundación / días sensibles (GFM fuera de la máscara de exclusión), D-004",
        "umbrales": {
            "min_dias_sensibles": MIN_SENS_DAYS,
            "recurrente_min_dias": RECURRENT_MIN_DAYS,
            "persistente_min_proporcion": PERSISTENT_MIN_RATIO,
        },
        "clases": {"ocasional": "1 día", "recurrente": "2 días o más, < 50 % de las pasadas sensibles",
                   "persistente": "≥ 50 % de las pasadas sensibles"},
        "aviso": config.DISCLAIMER,
        "sintetico": False,
        "limitaciones": LIMITACIONES_RECURRENCIA,
        **meta,
    }
    paths["meta"].write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return paths
