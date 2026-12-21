"""Impacto por parroquia: inundación × exposición (T-15), con el contrato ``D-009``.

Por ahora solo contiene el escritor del paquete D-009 y un generador de datos
**sintéticos** para desarrollar ``atlas.report`` sin esperar a GFM (T-13).
El cálculo real (fracción inundada por píxel de población) se agrega con T-13.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from atlas import config

SCHEMA_VERSION = "1.0"
PREFIX = "manabi_impacto"
LAYER_PARROQUIAS = "parroquias"
LAYER_FLOOD = "inundacion_max"
LOW_COVERAGE_PCT = 50.0

LIMITACIONES = [
    "El radar subestima la inundación en zonas urbanas densas (agua entre edificios).",
    "Sentinel-1 no observa a diario: inundaciones de pocas horas pueden no registrarse.",
    "No incluye deslizamientos de tierra.",
    "No incluye cultivos permanentes (cacao, plátano) ni pastos (solo WorldCover clase 40).",
]

BASE_COLUMNS = [
    "parroquia_codigo", "parroquia", "canton_codigo", "canton",
    "provincia_codigo", "provincia", "area_km2",
]
METRIC_COLUMNS = [
    "area_inundada_km2", "pct_inundada", "pct_area_observada", "n_observaciones",
    "cobertura_baja", "poblacion_total", "poblacion_expuesta", "pct_poblacion_expuesta",
    "escuelas_total", "escuelas_expuestas", "salud_total", "salud_expuestos",
    "vias_total_km", "vias_expuestas_km", "cultivos_total_ha", "cultivos_expuestos_ha",
]
INT_COLUMNS = ["n_observaciones", "escuelas_total", "escuelas_expuestas", "salud_total", "salud_expuestos"]


def pct(num: pd.Series, den: pd.Series) -> pd.Series:
    """Porcentaje 0–100; ``NaN`` cuando el total es 0 (``D-009``)."""
    num = num.astype(float)
    den = den.astype(float)
    return (100.0 * num / den).where(den > 0)


def finalize_table(df: pd.DataFrame) -> pd.DataFrame:
    """Recalcula porcentajes y la bandera de cobertura; ordena y tipa columnas."""
    out = df.copy()
    out["pct_inundada"] = pct(out["area_inundada_km2"], out["area_km2"])
    out["pct_poblacion_expuesta"] = pct(out["poblacion_expuesta"], out["poblacion_total"])
    out["cobertura_baja"] = out["pct_area_observada"].astype(float) < LOW_COVERAGE_PCT
    for col in INT_COLUMNS:
        out[col] = out[col].round().astype(int)
    missing = [c for c in BASE_COLUMNS + METRIC_COLUMNS if c not in out.columns]
    if missing:
        raise ValueError(f"Faltan columnas D-009: {missing}")
    return out[BASE_COLUMNS + METRIC_COLUMNS + (["geometry"] if "geometry" in out else [])]


def write_package(
    table: gpd.GeoDataFrame,
    flood: gpd.GeoDataFrame,
    metadata: dict,
    out_dir: Path | str,
    prefix: str = PREFIX,
) -> dict[str, Path]:
    """Escribe CSV + GPKG (2 capas) + JSON según ``D-009``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    table = finalize_table(table).to_crs(config.CRS_STORAGE)
    flood = flood.to_crs(config.CRS_STORAGE)

    paths = {
        "csv": out_dir / f"{prefix}_parroquias.csv",
        "gpkg": out_dir / f"{prefix}_parroquias.gpkg",
        "meta": out_dir / f"{prefix}_meta.json",
    }
    pd.DataFrame(table.drop(columns="geometry")).to_csv(paths["csv"], index=False, encoding="utf-8")
    paths["gpkg"].unlink(missing_ok=True)
    table.to_file(paths["gpkg"], layer=LAYER_PARROQUIAS, driver="GPKG")
    flood.to_file(paths["gpkg"], layer=LAYER_FLOOD, driver="GPKG")

    meta = {
        "version_esquema": SCHEMA_VERSION,
        "generado_el": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "crs": config.CRS_STORAGE,
        "provincia": config.PROVINCE_NAME,
        "aviso": config.DISCLAIMER,
        "limitaciones": LIMITACIONES,
        "sintetico": False,
        **metadata,
    }
    paths["meta"].write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths


def synthetic_package(
    parroquias: gpd.GeoDataFrame,
    exposure: pd.DataFrame,
    seed: int = 42,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Tabla e inundación **inventadas** (plausibles) para probar ``atlas.report``.

    ``exposure`` es la línea base de ``agy`` (``manabi_exposicion_base.csv``):
    columnas ``population``, ``schools_count``, ``health_count``, ``roads_km``,
    ``cropland_ha`` por ``parroquia_codigo``. Nunca debe publicarse.
    """
    rng = np.random.default_rng(seed)
    base = parroquias.merge(
        exposure[["parroquia_codigo", "population", "schools_count", "health_count", "roads_km", "cropland_ha"]],
        on="parroquia_codigo",
        how="left",
    ).fillna({"population": 0, "schools_count": 0, "health_count": 0, "roads_km": 0, "cropland_ha": 0})

    n = len(base)
    # ~40 % de parroquias con inundación; fracción inundada 0,5–12 %
    flooded = rng.random(n) < 0.4
    frac = np.where(flooded, rng.uniform(0.005, 0.12, n), 0.0)
    urban = base["parroquia_codigo"].str.endswith("50").to_numpy()  # cabeceras cantonales
    pct_obs = np.where(urban, rng.uniform(35, 75, n), rng.uniform(80, 100, n))

    metric = base.to_crs(config.CRS_METRIC)
    flood_geoms = []
    for geom, f in zip(metric.geometry, frac):
        if f <= 0:
            continue
        target = geom.area * f
        c = geom.representative_point()
        r = np.sqrt(target / np.pi)
        for _ in range(20):  # crecer el círculo hasta cubrir el área objetivo dentro de la parroquia
            piece = c.buffer(r).intersection(geom)
            if piece.area >= target * 0.95:
                break
            r *= 1.25
        flood_geoms.append(piece)
    flood = gpd.GeoDataFrame(geometry=flood_geoms, crs=config.CRS_METRIC)
    flood_union = flood.union_all() if len(flood) else None
    inter = metric.geometry.intersection(flood_union) if flood_union is not None else None
    area_inund = (inter.area / 1e6) if inter is not None else pd.Series(0.0, index=metric.index)

    expo_share = np.clip(frac * rng.uniform(0.6, 1.6, n), 0, 1)
    table = base[BASE_COLUMNS + ["geometry"]].copy()
    table["area_inundada_km2"] = area_inund.to_numpy()
    table["pct_area_observada"] = pct_obs
    table["n_observaciones"] = rng.integers(8, 16, n)
    table["poblacion_total"] = base["population"].astype(float)
    table["poblacion_expuesta"] = base["population"] * expo_share
    table["escuelas_total"] = base["schools_count"]
    table["escuelas_expuestas"] = rng.binomial(base["schools_count"].astype(int), expo_share)
    table["salud_total"] = base["health_count"]
    table["salud_expuestos"] = rng.binomial(base["health_count"].astype(int), expo_share)
    table["vias_total_km"] = base["roads_km"].astype(float)
    table["vias_expuestas_km"] = base["roads_km"] * expo_share
    table["cultivos_total_ha"] = base["cropland_ha"].astype(float)
    table["cultivos_expuestos_ha"] = base["cropland_ha"] * expo_share
    dissolved = gpd.GeoDataFrame(geometry=[flood_union] if flood_union is not None else [], crs=config.CRS_METRIC)
    return gpd.GeoDataFrame(table, geometry="geometry", crs=base.crs), dissolved


def write_synthetic_example(exposure_csv: Path | str, seed: int = 42) -> dict[str, Path]:
    """Genera ``data/processed/ejemplo/manabi_impacto_*`` con ``sintetico: true``."""
    from atlas import boundaries

    parroquias = boundaries.load_parroquias()
    exposure = pd.read_csv(exposure_csv, dtype={"parroquia_codigo": str})
    table, flood = synthetic_package(parroquias, exposure, seed=seed)
    meta = {
        "sintetico": True,
        "fecha_inicio": config.START_DATE.isoformat(),
        "fecha_corte": date.today().isoformat(),
        "fuente_inundacion": "SINTÉTICO (no es GFM)",
        "n_escenas": 0,
        "fuentes_exposicion": {
            "poblacion": "WorldPop R2025A 2026 100m constrained",
            "osm": "HDX HOTOSM Ecuador (act. 2026-12-03)",
            "cultivos": "ESA WorldCover 2021 clase 40",
        },
        "nota_validacion": "Datos de prueba: sin validación.",
    }
    return write_package(table, flood, meta, config.get_processed_dir("ejemplo"))
