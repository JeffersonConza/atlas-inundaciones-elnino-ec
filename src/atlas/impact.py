"""Impacto por parroquia: inundación × exposición (T-15), con el contrato ``D-009``.

- ``compute_impact``: motor real. Recibe la extensión inundada (polígonos; de GFM
  en T-13 o de EMSR para pruebas), el área observada y la exposición, y devuelve
  la tabla D-009 de las 75 parroquias + la capa ``inundacion_max``.
- ``write_package``: escribe CSV + GPKG (2 capas) + JSON.
- ``synthetic_package``: datos **inventados** para desarrollar ``atlas.report``.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from rasterio import features, windows
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from atlas import config

SCHEMA_VERSION = "1.0"
PREFIX = "manabi_impacto"
LAYER_PARROQUIAS = "parroquias"
LAYER_FLOOD = "inundacion_max"
LAYER_EMSR = "inundacion_emsr"  # capa complementaria opcional (D-011)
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
# Columna opcional (D-011): si existe, define ``cobertura_baja`` en vez de pct_area_observada
SENSITIVE_COLUMN = "pct_area_sensible"
LIMITACION_SENSIBLE = (
    "GFM solo detecta agua fuera de su máscara de exclusión (relieve alto sobre el drenaje, "
    "vegetación densa, zonas urbanas, sombra de radar): las cifras son un mínimo detectado en llanuras."
)
LIMITACION_PERSISTENTE = (
    "Se excluyen del impacto las zonas con agua en el 50 % o más de las pasadas (posibles arrozales con "
    "riego o humedales, capa zonas_persistentes); en zonas arroceras parte del área restante aún puede "
    "ser riego y no inundación."
)
LAYER_PERSISTENTES = "zonas_persistentes"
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
    coverage_col = SENSITIVE_COLUMN if SENSITIVE_COLUMN in out else "pct_area_observada"
    out["cobertura_baja"] = out[coverage_col].astype(float) < LOW_COVERAGE_PCT
    for col in INT_COLUMNS:
        out[col] = out[col].round().astype(int)
    missing = [c for c in BASE_COLUMNS + METRIC_COLUMNS if c not in out.columns]
    if missing:
        raise ValueError(f"Faltan columnas D-009: {missing}")
    metrics = list(METRIC_COLUMNS)
    if SENSITIVE_COLUMN in out:
        metrics.insert(metrics.index("pct_area_observada") + 1, SENSITIVE_COLUMN)
    return out[BASE_COLUMNS + metrics + (["geometry"] if "geometry" in out else [])]


def write_package(
    table: gpd.GeoDataFrame,
    flood: gpd.GeoDataFrame,
    metadata: dict,
    out_dir: Path | str,
    prefix: str = PREFIX,
    extra_layers: dict[str, gpd.GeoDataFrame] | None = None,
) -> dict[str, Path]:
    """Escribe CSV + GPKG (2 capas + ``extra_layers`` opcionales, p. ej. ``inundacion_emsr``) + JSON."""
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
    for name, layer in (extra_layers or {}).items():
        layer.to_crs(config.CRS_STORAGE).to_file(paths["gpkg"], layer=name, driver="GPKG")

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


# ---------------------------------------------------------------------------
# Motor real (T-15)
# ---------------------------------------------------------------------------

# Columnas de la línea base de exposición de ``agy`` (manabi_exposicion_base.csv)
BASELINE_COLUMNS = {
    "population": "poblacion_total",
    "schools_count": "escuelas_total",
    "health_count": "salud_total",
    "roads_km": "vias_total_km",
    "cropland_ha": "cultivos_total_ha",
}


def _union(gdf: gpd.GeoDataFrame | None, crs: str) -> BaseGeometry | None:
    if gdf is None or gdf.empty:
        return None
    geom = gdf.to_crs(crs).geometry.make_valid().union_all()
    return None if geom.is_empty else geom


def flood_pieces(
    parroquias: gpd.GeoDataFrame,
    flood: gpd.GeoDataFrame,
    permanent_water: gpd.GeoDataFrame | None = None,
) -> gpd.GeoDataFrame:
    """Inundación (menos agua permanente) recortada por parroquia, en ``CRS_METRIC``.

    Devuelve una fila por parroquia con inundación (``parroquia_codigo``, geometry).
    """
    union = _union(flood, config.CRS_METRIC)
    if union is None:
        return gpd.GeoDataFrame({"parroquia_codigo": []}, geometry=[], crs=config.CRS_METRIC)
    water = _union(permanent_water, config.CRS_METRIC)
    if water is not None:
        union = union.difference(water)
    parr = parroquias[["parroquia_codigo", "geometry"]].to_crs(config.CRS_METRIC)
    parr = parr[parr.intersects(union)]
    pieces = parr.assign(geometry=parr.geometry.intersection(union))
    pieces = pieces[~pieces.geometry.is_empty & (pieces.area > 0)]
    return gpd.GeoDataFrame(pieces.reset_index(drop=True), geometry="geometry", crs=config.CRS_METRIC)


MAX_PIECE_VERTICES = 2000


def _quad_split(geom: BaseGeometry, max_vertices: int = MAX_PIECE_VERTICES, depth: int = 0) -> list[BaseGeometry]:
    """Parte un polígono en cuadrantes hasta que cada parte tenga <= ``max_vertices`` vértices.

    Las partes son disjuntas y cubren exactamente ``geom``: las longitudes o áreas que se
    midan sobre ellas suman lo mismo que sobre ``geom``, pero cada operación es barata.
    """
    if shapely.get_num_coordinates(geom) <= max_vertices or depth >= 16:
        return [geom]
    xmin, ymin, xmax, ymax = geom.bounds
    xm, ym = (xmin + xmax) / 2, (ymin + ymax) / 2
    out: list[BaseGeometry] = []
    for quad in (box(xmin, ymin, xm, ym), box(xm, ymin, xmax, ym), box(xmin, ym, xm, ymax), box(xm, ym, xmax, ymax)):
        part = geom.intersection(quad)
        for g in getattr(part, "geoms", [part]):
            if g.geom_type in ("Polygon", "MultiPolygon") and g.area > 0:
                out.extend(_quad_split(g, max_vertices, depth + 1))
    return out


def subdivide_pieces(pieces: gpd.GeoDataFrame, max_vertices: int = MAX_PIECE_VERTICES) -> gpd.GeoDataFrame:
    """Piezas de inundación partidas en polígonos pequeños y disjuntos (``parroquia_codigo``, geometry).

    Los polígonos de inundación vienen de píxeles y tienen cientos de miles de vértices: cruzar
    cada vía contra ellos es lentísimo (Guayas: ~10 min). Con piezas pequeñas el índice espacial
    descarta casi todo y cada intersección es local.
    """
    exploded = pieces[["parroquia_codigo", "geometry"]].explode(index_parts=False, ignore_index=True)
    codes, geoms = [], []
    for code, geom in zip(exploded["parroquia_codigo"], exploded.geometry):
        for g in _quad_split(geom, max_vertices):
            codes.append(code)
            geoms.append(g)
    return gpd.GeoDataFrame({"parroquia_codigo": codes}, geometry=geoms, crs=pieces.crs)


def roads_km_exposed(pieces: gpd.GeoDataFrame, roads: gpd.GeoDataFrame) -> pd.Series:
    """Km de vías dentro de la inundación por parroquia (medidos en ``CRS_METRIC``)."""
    from atlas import exposure

    small = subdivide_pieces(pieces.to_crs(config.CRS_METRIC)).reset_index(drop=True)
    small["_pid"] = np.arange(len(small))
    km = exposure.summarize_osm_exposure(small, roads=roads, id_col="_pid")["roads_km"].to_numpy()
    return pd.Series(km, index=small["parroquia_codigo"].to_numpy()).groupby(level=0).sum()


def population_exposed(
    population_raster: Path | str,
    pieces: gpd.GeoDataFrame,
    factor: int = 10,
) -> pd.Series:
    """Población expuesta por parroquia = Σ población_píxel × fracción inundada del píxel.

    La fracción se obtiene rasterizando la inundación a una malla ``factor`` veces
    más fina dentro de cada píxel; así los polígonos menores a un píxel (100 m)
    aportan su parte proporcional en vez de 0.
    """
    out = pd.Series(0.0, index=pieces["parroquia_codigo"], name="poblacion_expuesta", dtype=float)
    if pieces.empty:
        return out
    with rasterio.open(population_raster) as src:
        geoms = pieces.to_crs(src.crs)
        for code, geom in zip(geoms["parroquia_codigo"], geoms.geometry):
            win = windows.from_bounds(*geom.bounds, transform=src.transform)
            col0, row0 = math.floor(win.col_off), math.floor(win.row_off)
            col1 = math.ceil(win.col_off + win.width)
            row1 = math.ceil(win.row_off + win.height)
            col0, row0 = max(col0, 0), max(row0, 0)
            col1, row1 = min(col1, src.width), min(row1, src.height)
            if col1 <= col0 or row1 <= row0:
                continue
            win = windows.Window(col0, row0, col1 - col0, row1 - row0)
            pop = src.read(1, window=win, masked=True).filled(0).astype("float64")
            pop[~np.isfinite(pop) | (pop < 0)] = 0.0
            h, w = pop.shape
            fine_transform = src.window_transform(win) @ rasterio.Affine.scale(1 / factor)
            mask = features.rasterize(
                [(geom, 1)], out_shape=(h * factor, w * factor), transform=fine_transform,
                fill=0, dtype="uint8",
            )
            frac = mask.reshape(h, factor, w, factor).mean(axis=(1, 3))
            out.loc[code] += float((pop * frac).sum())
    return out


def observed_pct(parroquias: gpd.GeoDataFrame, observed: gpd.GeoDataFrame | None) -> pd.Series:
    """% del área de cada parroquia efectivamente observada (100 si no se indica)."""
    idx = parroquias["parroquia_codigo"].to_numpy()
    obs = _union(observed, config.CRS_METRIC)
    if obs is None:
        return pd.Series(100.0 if observed is None else 0.0, index=idx)
    parr = parroquias.to_crs(config.CRS_METRIC)
    inter = parr.geometry.intersection(obs).area.to_numpy()
    return pd.Series(np.clip(100.0 * inter / parr.area.to_numpy(), 0, 100), index=idx)


def compute_impact(
    parroquias: gpd.GeoDataFrame,
    flood: gpd.GeoDataFrame,
    baseline: pd.DataFrame,
    *,
    population_raster: Path | str,
    worldcover_raster: Path | str | None = None,
    schools: gpd.GeoDataFrame | None = None,
    health: gpd.GeoDataFrame | None = None,
    roads: gpd.GeoDataFrame | None = None,
    observed: gpd.GeoDataFrame | pd.Series | None = None,
    permanent_water: gpd.GeoDataFrame | None = None,
    n_observaciones: int | pd.Series = 0,
    sensible: pd.Series | None = None,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Tabla D-009 (todas las parroquias) y capa ``inundacion_max`` disuelta.

    ``baseline`` es la línea base de exposición (totales por parroquia, de ``agy``).
    ``observed`` es el área que el sensor pudo observar (p. ej. huella GFM menos la
    máscara de exclusión); si es ``None`` se asume 100 % observada. También acepta una
    ``Series`` ya calculada (% observado por ``parroquia_codigo``, p. ej. de ``gfm.zonal_stats``).
    ``sensible`` (opcional, ``D-011``): % del área donde el sensor *puede* detectar agua; si se
    entrega, se agrega ``pct_area_sensible`` y define ``cobertura_baja``.
    """
    from atlas import exposure

    base = parroquias.merge(
        baseline[["parroquia_codigo", *BASELINE_COLUMNS]].rename(columns=BASELINE_COLUMNS),
        on="parroquia_codigo", how="left",
    )
    for col in BASELINE_COLUMNS.values():
        base[col] = base[col].fillna(0.0)

    pieces = flood_pieces(parroquias, flood, permanent_water)
    table = base[BASE_COLUMNS + list(BASELINE_COLUMNS.values()) + ["geometry"]].copy()
    table = table.set_index("parroquia_codigo", drop=False)

    area_inund = pieces.set_index("parroquia_codigo").area / 1e6
    table["area_inundada_km2"] = area_inund.reindex(table.index).fillna(0.0)
    if isinstance(observed, pd.Series):
        table["pct_area_observada"] = observed.reindex(table.index).fillna(0.0).astype(float)
    else:
        table["pct_area_observada"] = observed_pct(parroquias, observed).reindex(table.index)
    if sensible is not None:
        table[SENSITIVE_COLUMN] = sensible.reindex(table.index).fillna(0.0).astype(float)
    table["n_observaciones"] = (
        n_observaciones.reindex(table.index).fillna(0) if isinstance(n_observaciones, pd.Series) else n_observaciones
    )
    table["poblacion_expuesta"] = population_exposed(population_raster, pieces).reindex(table.index).fillna(0.0)

    pieces_4326 = pieces.to_crs(config.CRS_STORAGE)
    osm_cols = ["schools_count", "health_count", "roads_km"]
    osm = pd.DataFrame(0.0, index=table.index, columns=osm_cols)
    if not pieces.empty and (schools is not None or health is not None):
        # summarize_osm_exposure solo devuelve las capas pedidas: completar las faltantes con 0
        points = exposure.summarize_osm_exposure(
            pieces_4326, schools=schools, health=health, id_col="parroquia_codigo"
        ).reindex(index=table.index).fillna(0)
        for col in ("schools_count", "health_count"):
            if col in points:
                osm[col] = points[col]
    if not pieces.empty and roads is not None:
        osm["roads_km"] = roads_km_exposed(pieces, roads).reindex(table.index).fillna(0.0)
    table["escuelas_expuestas"] = osm["schools_count"]
    table["salud_expuestos"] = osm["health_count"]
    table["vias_expuestas_km"] = osm["roads_km"].astype(float)

    if worldcover_raster is not None and not pieces.empty:
        crop = exposure.summarize_cropland_area_ha(worldcover_raster, pieces_4326, id_col="parroquia_codigo")
        table["cultivos_expuestos_ha"] = crop.reindex(table.index).fillna(0.0).astype(float)
    else:
        table["cultivos_expuestos_ha"] = 0.0

    # Coherencia: lo expuesto no puede superar el total (bordes de píxel / conteos)
    for exp_col, tot_col in [
        ("poblacion_expuesta", "poblacion_total"), ("escuelas_expuestas", "escuelas_total"),
        ("salud_expuestos", "salud_total"), ("vias_expuestas_km", "vias_total_km"),
        ("cultivos_expuestos_ha", "cultivos_total_ha"),
    ]:
        table[exp_col] = np.minimum(table[exp_col].astype(float), table[tot_col].astype(float))

    union = _union(pieces, config.CRS_METRIC)
    flood_layer = gpd.GeoDataFrame(geometry=[union] if union is not None else [], crs=config.CRS_METRIC)
    table = gpd.GeoDataFrame(table.reset_index(drop=True), geometry="geometry", crs=parroquias.crs)
    return finalize_table(table), flood_layer.to_crs(config.CRS_STORAGE)
