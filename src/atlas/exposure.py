"""Descarga y resumen de exposición (población, OSM y cultivos) por zona.

Módulo T-14 del Atlas de inundaciones El Niño 2026–27 (Ecuador).
Almacena vectores en ``EPSG:4326`` y calcula áreas y longitudes en ``EPSG:32717``
(decisión ``D-005``).
"""

from __future__ import annotations

import contextlib
import json
import re
import tempfile
import unicodedata
import warnings
import zipfile
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import planetary_computer
import pyogrio
import pystac_client
import rasterio
import requests
from rasterio.crs import CRS
from rasterio.mask import mask as rio_mask
from rasterio.merge import merge as rio_merge
import shapely
from rasterio.warp import Resampling, calculate_default_transform, reproject
from shapely.geometry import LineString, Point, box
from shapely.geometry.base import BaseGeometry

from atlas.config import (
    CRS_METRIC,
    CRS_STORAGE,
    PROCESSED_DIR,
    RAW_DIR,
    START_DATE,
    get_data_dir,
    get_processed_dir,
    get_raw_dir,
)

# Referencias espaciales en EPSG:4326 (minx, miny, maxx, maxy)
MANABI_BBOX: tuple[float, float, float, float] = (-81.10, -1.95, -79.35, 0.40)
SAN_VICENTE_BBOX: tuple[float, float, float, float] = (-80.55, -0.75, -80.25, -0.45)

# Población primaria: WorldPop R2025A 2026 constrained 100 m (GHSL como respaldo)
WORLDPOP_YEAR = 2026
WORLDPOP_VERSION = "R2025A_v1"
WORLDPOP_DEFAULT_DATASET = "constrained_100m_2026"
WORLDPOP_LABEL = "WorldPop R2025A_v1 (2026, constrained 100m)"
_WORLDPOP_ECU_2026_URL = (
    "https://data.worldpop.org/GIS/Population/"
    "Global_2015_2030/R2025A/2026/ECU/v1/100m/constrained/"
    "ecu_pop_2026_CN_100m_R2025A_v1.tif"
)
WORLDPOP_ECU_URLS: dict[str, str] = {
    "constrained_100m_2026": _WORLDPOP_ECU_2026_URL,
    "constrained_100m": _WORLDPOP_ECU_2026_URL,
}

# ESA WorldCover vía Microsoft Planetary Computer STAC
PLANETARY_COMPUTER_STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
WORLDCOVER_COLLECTION = "esa-worldcover"
WORLDCOVER_CROPLAND_CLASS = 40
WORLDCOVER_BUILTUP_CLASS = 50
WORLDCOVER_WATER_CLASS = 80
WORLDCOVER_CLASSES: dict[int, str] = {
    10: "Árboles",
    20: "Matorral",
    30: "Pastizal",
    40: "Cultivos",
    50: "Área construida",
    60: "Suelo desnudo / vegetación escasa",
    70: "Nieve y hielo",
    80: "Cuerpos de agua permanente",
    90: "Humedal herbáceo",
    95: "Manglar",
    100: "Musgos y líquenes",
}

# OpenStreetMap (Overpass API y HDX HOTOSM Ecuador GeoPackage)
OVERPASS_API_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_HEADERS: dict[str, str] = {
    "User-Agent": (
        "atlas-inundaciones-elnino-ec/0.1 "
        "(https://github.com/JeffersonConza/atlas-inundaciones-elnino-ec)"
    ),
    "Accept": "application/json",
}
HOTOSM_ECU_URLS: dict[str, str] = {
    "schools": (
        "https://production-raw-data-api.s3.amazonaws.com/ISO3/ECU/"
        "education_facilities/hotosm_ecu_education_facilities_osm_gpkg.zip"
    ),
    "health": (
        "https://production-raw-data-api.s3.amazonaws.com/ISO3/ECU/"
        "health_facilities/hotosm_ecu_health_facilities_osm_gpkg.zip"
    ),
    "roads": (
        "https://production-raw-data-api.s3.amazonaws.com/ISO3/ECU/"
        "roads/hotosm_ecu_roads_osm_gpkg.zip"
    ),
}
OSM_ROAD_HIGHWAYS: tuple[str, ...] = (
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "unclassified",
    "residential",
    "motorway_link",
    "trunk_link",
    "primary_link",
    "secondary_link",
    "tertiary_link",
)
OSM_CATEGORIES: tuple[str, ...] = ("schools", "health", "roads")
OSM_SCHEMA_COLUMNS: tuple[str, ...] = (
    "osm_id",
    "osm_type",
    "category",
    "name",
    "subtype",
    "geometry",
)

BBox = tuple[float, float, float, float]
AOILike = BBox | BaseGeometry | gpd.GeoDataFrame


def _default_output_dir() -> Path:
    """Resuelve dinámicamente ``<data_dir>/raw/exposure``."""
    return get_raw_dir("exposure", create=True)


def _validate_bbox(bbox: BBox) -> BBox:
    """Valida que un bbox tenga formato ``(minx, miny, maxx, maxy)``."""
    if len(bbox) != 4:
        raise ValueError(f"El bbox debe tener 4 valores (minx, miny, maxx, maxy); recibido {len(bbox)}.")
    minx, miny, maxx, maxy = (float(v) for v in bbox)
    if not all(np.isfinite([minx, miny, maxx, maxy])):
        raise ValueError("El bbox contiene valores no finitos.")
    if minx >= maxx or miny >= maxy:
        raise ValueError(
            f"Bbox inválido: se requiere minx < maxx y miny < maxy; recibido {bbox}."
        )
    return (minx, miny, maxx, maxy)


def _zone_index(zones: gpd.GeoDataFrame, id_col: str | None) -> pd.Index:
    """Obtiene el índice de salida para las zonas."""
    if id_col is not None:
        if id_col not in zones.columns:
            raise KeyError(f"La columna '{id_col}' no existe en zones.")
        return pd.Index(zones[id_col], name=id_col)
    return zones.index


def _union_geometries(gdf: gpd.GeoDataFrame) -> BaseGeometry:
    """Combina todas las geometrías de un GeoDataFrame."""
    if hasattr(gdf.geometry, "union_all"):
        return gdf.geometry.union_all()
    return gdf.geometry.unary_union


def _empty_osm_gdf() -> gpd.GeoDataFrame:
    """Crea un GeoDataFrame OSM vacío con esquema y CRS estándar."""
    return gpd.GeoDataFrame(
        {
            "osm_id": pd.Series(dtype="object"),
            "osm_type": pd.Series(dtype="object"),
            "category": pd.Series(dtype="object"),
            "name": pd.Series(dtype="object"),
            "subtype": pd.Series(dtype="object"),
        },
        geometry=gpd.GeoSeries([], crs=CRS_STORAGE),
        crs=CRS_STORAGE,
    )


def normalize_aoi(
    aoi: AOILike,
    target_crs: str = CRS_STORAGE,
) -> tuple[BaseGeometry, BBox]:
    """Normaliza un AOI a ``(geometría, bounds)`` en ``target_crs``.

    Acepta una tupla/lista ``(minx, miny, maxx, maxy)`` en ``EPSG:4326``, una
    geometría Shapely (asumida en ``EPSG:4326``) o un ``GeoDataFrame`` con CRS
    definido (que se reproyecta a ``target_crs``).
    """
    if isinstance(aoi, gpd.GeoDataFrame):
        if aoi.empty:
            raise ValueError("El GeoDataFrame de AOI está vacío.")
        if aoi.crs is None:
            raise ValueError("El GeoDataFrame de AOI no tiene CRS definido.")
        projected = aoi.to_crs(target_crs)
        geom = _union_geometries(projected)
        if geom.is_empty:
            raise ValueError("La geometría unificada del AOI está vacía.")
        bounds = _validate_bbox(geom.bounds)
        return geom, bounds

    if isinstance(aoi, BaseGeometry):
        if aoi.is_empty:
            raise ValueError("La geometría de AOI está vacía.")
        geom = gpd.GeoSeries([aoi], crs=CRS_STORAGE).to_crs(target_crs).iloc[0]
        bounds = _validate_bbox(geom.bounds)
        return geom, bounds

    if isinstance(aoi, (tuple, list)):
        bbox = _validate_bbox(aoi)  # type: ignore[arg-type]
        geom = gpd.GeoSeries([box(*bbox)], crs=CRS_STORAGE).to_crs(target_crs).iloc[0]
        bounds = _validate_bbox(geom.bounds)
        return geom, bounds

    raise TypeError(
        "aoi debe ser un bbox (minx, miny, maxx, maxy), una geometría Shapely o un GeoDataFrame."
    )


def _normalize_cache_tag(cache_tag: str | None) -> str | None:
    """Normaliza una etiqueta de caché para aislar recortes por provincia/AOI."""
    if cache_tag is None:
        return None
    ascii_text = (
        unicodedata.normalize("NFKD", str(cache_tag))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    normalized = re.sub(r"[^a-z0-9_-]+", "_", ascii_text.lower()).strip("_")
    if not normalized:
        raise ValueError(f"cache_tag inválido: {cache_tag!r}")
    return normalized


def _cache_suffix(cache_tag: str | None) -> str:
    """Devuelve ``''`` sin etiqueta o ``'_<tag>'`` con etiqueta normalizada."""
    tag = _normalize_cache_tag(cache_tag)
    return "" if tag is None else f"_{tag}"


def _bbox_covers(outer: BBox, inner: BBox, *, tol: float = 0.0) -> bool:
    """Indica si ``outer`` cubre completamente a ``inner`` dentro de ``tol``."""
    return (
        outer[0] <= inner[0] + tol
        and outer[1] <= inner[1] + tol
        and outer[2] >= inner[2] - tol
        and outer[3] >= inner[3] - tol
    )


def _format_bbox_tag(bbox: BBox) -> str:
    """Serializa un bbox ``(minx, miny, maxx, maxy)`` para metadatos."""
    return ",".join(f"{float(v):.6f}" for v in bbox)


def _parse_bbox_tag(raw: str | None) -> BBox | None:
    """Parsea una etiqueta ``aoi_bbox`` y devuelve ``None`` si falta o es inválida."""
    if not raw:
        return None
    parts = [p.strip() for p in str(raw).split(",")]
    if len(parts) != 4:
        return None
    try:
        values = tuple(float(p) for p in parts)
        return _validate_bbox(values)  # type: ignore[arg-type]
    except ValueError:
        return None


def _raster_covers_aoi(raster_path: Path, aoi: AOILike) -> bool:
    """Verifica que un ráster en caché cubra el AOI solicitado."""
    geom_4326, req_bbox = normalize_aoi(aoi, target_crs=CRS_STORAGE)
    try:
        with rasterio.open(raster_path) as src:
            if src.crs is None:
                return False
            tagged_bbox = _parse_bbox_tag((src.tags() or {}).get("aoi_bbox"))
            if tagged_bbox is not None:
                return _bbox_covers(tagged_bbox, req_bbox, tol=1e-4)
            geom_src = gpd.GeoSeries([geom_4326], crs=CRS_STORAGE).to_crs(src.crs).iloc[0]
            req_bounds = tuple(float(v) for v in geom_src.bounds)
            # rio_mask(crop=True, all_touched=False) conserva los píxeles cuyo centro cae
            # dentro del polígono: el borde recortado puede quedar hasta ~0.5 píxel dentro.
            tol = max(abs(float(src.res[0])), abs(float(src.res[1]))) * 0.55 + 1e-6
            outer_bounds = (
                float(src.bounds.left),
                float(src.bounds.bottom),
                float(src.bounds.right),
                float(src.bounds.top),
            )
            return _bbox_covers(outer_bounds, req_bounds, tol=tol)  # type: ignore[arg-type]
    except Exception:
        return False


def _vector_cache_meta_path(cache_path: Path) -> Path:
    """Ruta del sidecar JSON con el bbox AOI del GeoPackage cacheado."""
    return cache_path.with_name(f"{cache_path.stem}.meta.json")


def _save_vector_cache(
    gdf: gpd.GeoDataFrame,
    cache_path: Path,
    bbox: BBox,
    cache_tag: str | None,
) -> None:
    """Guarda un GeoPackage de caché y su sidecar de metadatos AOI."""
    gdf.to_file(cache_path, driver="GPKG")
    meta = {
        "bbox": [float(v) for v in bbox],
        "cache_tag": _normalize_cache_tag(cache_tag),
    }
    _vector_cache_meta_path(cache_path).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _vector_cache_covers_aoi(cache_path: Path, req_bbox: BBox) -> bool:
    """Verifica mediante el sidecar ``.meta.json`` que la caché vectorial cubra ``req_bbox``."""
    meta_path = _vector_cache_meta_path(cache_path)
    if not meta_path.exists():
        return False
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
        raw_bbox = payload.get("bbox")
        if not isinstance(raw_bbox, list) or len(raw_bbox) != 4:
            return False
        cached_bbox = _validate_bbox(tuple(float(v) for v in raw_bbox))  # type: ignore[arg-type]
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return False
    return _bbox_covers(cached_bbox, req_bbox, tol=1e-4)


def _clip_gdf_to_geom(gdf: gpd.GeoDataFrame, geom: BaseGeometry) -> gpd.GeoDataFrame:
    """Recorta ``gdf`` a ``geom`` usando el índice espacial para evitar intersecciones innecesarias.

    Consulta ``sindex`` con predicado ``intersects`` (la geometría de recorte
    queda preparada en GEOS), conserva sin tocar los elementos completamente
    cubiertos por ``geom`` (predicado ``covers``) e intersecta solo los que
    cruzan el borde.
    """
    if gdf.empty or geom is None or geom.is_empty:
        return gdf.iloc[0:0].reset_index(drop=True)
    hit_idx = np.sort(np.asarray(gdf.sindex.query(geom, predicate="intersects"), dtype=np.intp))
    if hit_idx.size == 0:
        return gdf.iloc[0:0].reset_index(drop=True)
    covered_idx = np.asarray(gdf.sindex.query(geom, predicate="covers"), dtype=np.intp)
    covered_mask = (
        np.isin(hit_idx, covered_idx)
        if covered_idx.size
        else np.zeros(hit_idx.size, dtype=bool)
    )
    result = gdf.iloc[hit_idx].copy()
    border_pos = np.flatnonzero(~covered_mask)
    if border_pos.size:
        geoms = result.geometry.to_numpy().copy()
        geoms[border_pos] = shapely.intersection(geoms[border_pos], geom)
        result = result.set_geometry(gpd.GeoSeries(geoms, index=result.index, crs=gdf.crs))
        result = result[result.geometry.notna() & ~result.geometry.is_empty]
    return result.reset_index(drop=True)


def _read_and_clip_vector_cache(cache_path: Path, geom_4326: BaseGeometry) -> gpd.GeoDataFrame:
    """Lee una caché vectorial verificada en ``EPSG:4326`` y la recorta al AOI pedido."""
    gdf = gpd.read_file(cache_path)
    if gdf.empty:
        return _empty_osm_gdf()
    if gdf.crs is None:
        gdf = gdf.set_crs(CRS_STORAGE)
    elif str(gdf.crs) != CRS_STORAGE:
        gdf = gdf.to_crs(CRS_STORAGE)
    clipped = _clip_gdf_to_geom(gdf, geom_4326)
    if clipped.empty:
        return _empty_osm_gdf()
    return clipped


def clip_raster_to_aoi(
    raster_path: Path | str,
    aoi: AOILike,
    out_path: Path | str,
    *,
    all_touched: bool = False,
    nodata: float | int | None = None,
    tags: dict[str, str] | None = None,
) -> Path:
    """Recorta un ráster al polígono del AOI y guarda un GeoTIFF comprimido."""
    src_path = Path(raster_path)
    dst_path = Path(out_path)
    geom_4326, _ = normalize_aoi(aoi, target_crs=CRS_STORAGE)

    with rasterio.open(src_path) as src:
        if src.crs is None:
            raise ValueError(f"El ráster '{src_path}' no tiene CRS definido.")
        geom_src = gpd.GeoSeries([geom_4326], crs=CRS_STORAGE).to_crs(src.crs).iloc[0]
        mask_nodata = src.nodata if nodata is None else nodata
        data, transform = rio_mask(
            src,
            [geom_src],
            crop=True,
            filled=True,
            all_touched=all_touched,
            nodata=mask_nodata,
        )
        meta = src.meta.copy()
        meta.update(
            {
                "driver": "GTiff",
                "height": data.shape[1],
                "width": data.shape[2],
                "transform": transform,
                "compress": "deflate",
            }
        )
        if nodata is not None:
            meta["nodata"] = nodata

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(dst_path, "w", **meta) as dst:
        dst.write(data)
        if tags:
            dst.update_tags(**tags)
    return dst_path


def download_worldpop(
    aoi: AOILike | None = None,
    *,
    output_dir: Path | str | None = None,
    dataset: str = WORLDPOP_DEFAULT_DATASET,
    url: str | None = None,
    filename: str | None = None,
    overwrite: bool = False,
    timeout: int = 120,
    cache_tag: str | None = None,
) -> Path:
    """Descarga población WorldPop R2025A 2026 constrained 100 m para Ecuador.

    Usa ``WorldPop R2025A_v1 (2026, constrained 100m)`` como fuente primaria
    (GHSL queda como respaldo). Almacena caché local en ``<output_dir>`` (por
    defecto ``get_raw_dir("exposure")``) y escribe de forma atómica con ``.part``.
    La descarga nacional se comparte; si se especifica ``aoi``, recorta al
    polígono (aislado por ``cache_tag`` cuando se indica) y registra metadatos
    de año, versión y ``aoi_bbox`` en las etiquetas del GeoTIFF resultante.
    """
    tag = _normalize_cache_tag(cache_tag)
    if url is None:
        if dataset not in WORLDPOP_ECU_URLS:
            valid = ", ".join(sorted(WORLDPOP_ECU_URLS))
            raise ValueError(f"Dataset WorldPop desconocido: '{dataset}'. Opciones: {valid}.")
        download_url = WORLDPOP_ECU_URLS[dataset]
    else:
        download_url = url

    out_dir = Path(output_dir) if output_dir is not None else _default_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    target_name = filename or Path(download_url).name or "ecu_pop_2026_CN_100m_R2025A_v1.tif"
    raw_path = out_dir / target_name

    if overwrite or not raw_path.exists():
        part_path = raw_path.with_suffix(raw_path.suffix + ".part")
        try:
            with requests.get(download_url, stream=True, timeout=timeout) as resp:
                resp.raise_for_status()
                with part_path.open("wb") as fh:
                    for chunk in resp.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            fh.write(chunk)
            part_path.replace(raw_path)
        except Exception:
            if part_path.exists():
                part_path.unlink()
            raise

    if aoi is None:
        return raw_path

    _, req_bbox = normalize_aoi(aoi, target_crs=CRS_STORAGE)
    suffix = "" if tag is None else f"_{tag}"
    clipped_path = out_dir / f"{raw_path.stem}_clipped{suffix}.tif"
    if clipped_path.exists() and not overwrite:
        if _raster_covers_aoi(clipped_path, aoi):
            return clipped_path
        warnings.warn(
            f"La caché WorldPop '{clipped_path.name}' no cubre el bbox solicitado "
            f"{_format_bbox_tag(req_bbox)}; se recalculará desde '{raw_path.name}'. "
            "Use cache_tag para aislar múltiples provincias.",
            UserWarning,
            stacklevel=2,
        )

    wp_tags = {
        "source": "WorldPop",
        "year": str(WORLDPOP_YEAR),
        "version": WORLDPOP_VERSION,
        "dataset": dataset,
        "aoi_bbox": _format_bbox_tag(req_bbox),
    }
    if tag is not None:
        wp_tags["cache_tag"] = tag
    return clip_raster_to_aoi(raw_path, aoi, clipped_path, tags=wp_tags)


def summarize_population(
    raster_path: Path | str,
    zones: gpd.GeoDataFrame,
    *,
    id_col: str | None = None,
    all_touched: bool = False,
) -> pd.Series:
    """Suma la población por polígono sin remuestrear el ráster de conteos.

    Pensada para resúmenes de exposición base a escala de parroquia/zona; **no**
    es apta para polígonos de inundación sub-píxel menores a la malla de 100 m
    (p. ej. píxeles GFM de 20 m con ``all_touched=False``), caso que resuelve
    ``atlas.impact`` mediante fracción inundada por píxel.

    Reproyecta las geometrías de ``zones`` al CRS nativo del ráster para
    preservar los valores de conteo por píxel. Ignora valores nodata, no
    finitos o negativos. Zonas fuera de la extensión del ráster devuelven 0.0.
    Adjunta metadatos de fuente, año y versión en ``Series.attrs``.
    """
    idx = _zone_index(zones, id_col)
    if zones.empty:
        empty_series = pd.Series([], index=idx, name="population", dtype=float)
        empty_series.attrs.update(
            {
                "population_source": WORLDPOP_LABEL,
                "population_year": WORLDPOP_YEAR,
                "population_version": WORLDPOP_VERSION,
            }
        )
        return empty_series
    if zones.crs is None:
        raise ValueError("El GeoDataFrame de zonas no tiene CRS definido.")

    totals: list[float] = []
    raster_tags: dict[str, str] = {}
    with rasterio.open(Path(raster_path)) as src:
        if src.crs is None:
            raise ValueError(f"El ráster '{raster_path}' no tiene CRS definido.")
        raster_tags = dict(src.tags() or {})
        zones_src = zones.to_crs(src.crs)
        nodata_val = src.nodata

        for geom in zones_src.geometry:
            if geom is None or geom.is_empty:
                totals.append(0.0)
                continue
            try:
                masked, _ = rio_mask(
                    src,
                    [geom],
                    crop=True,
                    filled=False,
                    all_touched=all_touched,
                )
            except ValueError:
                totals.append(0.0)
                continue

            band = masked[0]
            valid_vals = np.asarray(band.compressed(), dtype="float64")
            if nodata_val is not None and np.isfinite(nodata_val):
                valid_vals = valid_vals[valid_vals != float(nodata_val)]
            valid_vals = valid_vals[np.isfinite(valid_vals) & (valid_vals >= 0.0)]
            totals.append(float(valid_vals.sum()) if valid_vals.size else 0.0)

    series = pd.Series(totals, index=idx, name="population", dtype=float)
    raw_year = raster_tags.get("year")
    pop_year: int | str = (
        int(raw_year) if raw_year and str(raw_year).isdigit() else (raw_year or WORLDPOP_YEAR)
    )
    series.attrs.update(
        {
            "population_source": raster_tags.get("source", WORLDPOP_LABEL),
            "population_year": pop_year,
            "population_version": raster_tags.get("version", WORLDPOP_VERSION),
        }
    )
    return series


def build_overpass_query(
    bbox: BBox,
    category: str,
    *,
    timeout: int = 180,
) -> str:
    """Construye una consulta Overpass QL para escuelas, salud o vías.

    Convierte ``bbox = (minx, miny, maxx, maxy)`` al orden requerido por
    Overpass: ``(south, west, north, east)``.
    """
    if category not in OSM_CATEGORIES:
        valid = ", ".join(OSM_CATEGORIES)
        raise ValueError(f"Categoría OSM no soportada: '{category}'. Opciones: {valid}.")
    minx, miny, maxx, maxy = _validate_bbox(bbox)
    bbox_ql = f"{miny},{minx},{maxy},{maxx}"

    if category == "schools":
        return (
            f"[out:json][timeout:{timeout}];\n"
            f"(\n"
            f'  nwr["amenity"~"^(school|kindergarten|college|university)$"]({bbox_ql});\n'
            f");\n"
            f"out center tags;"
        )

    if category == "health":
        return (
            f"[out:json][timeout:{timeout}];\n"
            f"(\n"
            f'  nwr["amenity"~"^(hospital|clinic|doctors|pharmacy)$"]({bbox_ql});\n'
            f'  nwr["healthcare"]({bbox_ql});\n'
            f");\n"
            f"out center tags;"
        )

    highway_regex = "|".join(OSM_ROAD_HIGHWAYS)
    return (
        f"[out:json][timeout:{timeout}];\n"
        f"(\n"
        f'  way["highway"~"^({highway_regex})$"]({bbox_ql});\n'
        f");\n"
        f"out geom;"
    )


def parse_overpass_response(
    payload: dict[str, Any],
    category: str,
) -> gpd.GeoDataFrame:
    """Convierte la respuesta JSON de Overpass en un GeoDataFrame en EPSG:4326."""
    if category not in OSM_CATEGORIES:
        valid = ", ".join(OSM_CATEGORIES)
        raise ValueError(f"Categoría OSM no soportada: '{category}'. Opciones: {valid}.")

    elements = payload.get("elements", []) if isinstance(payload, dict) else []
    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for el in elements:
        if not isinstance(el, dict):
            continue
        osm_type = el.get("type")
        el_id = el.get("id")
        if osm_type is None or el_id is None:
            continue
        osm_id = f"{osm_type}/{el_id}"
        if osm_id in seen_ids:
            continue

        tags = el.get("tags") or {}
        name = tags.get("name")
        geom: BaseGeometry | None = None

        if category in ("schools", "health"):
            if "lon" in el and "lat" in el:
                geom = Point(float(el["lon"]), float(el["lat"]))
            elif isinstance(el.get("center"), dict):
                center = el["center"]
                if "lon" in center and "lat" in center:
                    geom = Point(float(center["lon"]), float(center["lat"]))
            subtype = tags.get("amenity") or tags.get("healthcare")
        else:
            coords_raw = el.get("geometry") or []
            coords = [
                (float(pt["lon"]), float(pt["lat"]))
                for pt in coords_raw
                if isinstance(pt, dict) and "lon" in pt and "lat" in pt
            ]
            if len(coords) < 2:
                continue
            geom = LineString(coords)
            subtype = tags.get("highway")

        if geom is None:
            continue

        seen_ids.add(osm_id)
        records.append(
            {
                "osm_id": osm_id,
                "osm_type": str(osm_type),
                "category": category,
                "name": name,
                "subtype": subtype,
                "geometry": geom,
            }
        )

    if not records:
        return _empty_osm_gdf()

    return gpd.GeoDataFrame(records, columns=list(OSM_SCHEMA_COLUMNS), crs=CRS_STORAGE)


def fetch_osm_layer(
    aoi: AOILike,
    category: str,
    *,
    output_dir: Path | str | None = None,
    overpass_url: str = OVERPASS_API_URL,
    overwrite: bool = False,
    timeout: int = 180,
    cache_tag: str | None = None,
) -> gpd.GeoDataFrame:
    """Descarga o carga desde caché una capa OSM (escuelas, salud o vías)."""
    if category not in OSM_CATEGORIES:
        valid = ", ".join(OSM_CATEGORIES)
        raise ValueError(f"Categoría OSM no soportada: '{category}'. Opciones: {valid}.")

    tag = _normalize_cache_tag(cache_tag)
    suffix = "" if tag is None else f"_{tag}"
    geom_4326, bbox = normalize_aoi(aoi, target_crs=CRS_STORAGE)
    out_dir = Path(output_dir) if output_dir is not None else _default_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_path = out_dir / f"osm_{category}{suffix}.gpkg"

    if cache_path.exists() and not overwrite:
        if _vector_cache_covers_aoi(cache_path, bbox):
            return _read_and_clip_vector_cache(cache_path, geom_4326)
        warnings.warn(
            f"La caché OSM '{cache_path.name}' no cubre el bbox solicitado "
            f"{_format_bbox_tag(bbox)} (o no tiene metadatos AOI); se recalculará. "
            "Use cache_tag para aislar múltiples provincias.",
            UserWarning,
            stacklevel=2,
        )

    query = build_overpass_query(bbox, category, timeout=timeout)
    resp = requests.post(
        overpass_url,
        data={"data": query},
        headers=OVERPASS_HEADERS,
        timeout=timeout,
    )
    resp.raise_for_status()
    gdf = parse_overpass_response(resp.json(), category)

    if not gdf.empty:
        gdf = _clip_gdf_to_geom(gdf, geom_4326)
        if gdf.empty:
            gdf = _empty_osm_gdf()

    _save_vector_cache(gdf, cache_path, bbox, tag)
    return gdf


def download_hotosm_gpkg(
    category: str,
    *,
    output_dir: Path | str | None = None,
    url: str | None = None,
    overwrite: bool = False,
    timeout: int = 300,
) -> Path:
    """Descarga un ZIP GeoPackage de HDX HOTOSM Ecuador con escritura atómica ``.part``."""
    if category not in OSM_CATEGORIES:
        valid = ", ".join(OSM_CATEGORIES)
        raise ValueError(f"Categoría OSM no soportada: '{category}'. Opciones: {valid}.")
    download_url = url or HOTOSM_ECU_URLS[category]

    out_dir = Path(output_dir) if output_dir is not None else _default_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    target_name = Path(download_url).name or f"hotosm_ecu_{category}_osm_gpkg.zip"
    dest = out_dir / target_name
    if dest.exists() and not overwrite:
        return dest

    part_path = dest.with_suffix(dest.suffix + ".part")
    headers = {"User-Agent": OVERPASS_HEADERS["User-Agent"]}
    try:
        with requests.get(download_url, stream=True, headers=headers, timeout=timeout) as resp:
            resp.raise_for_status()
            with part_path.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        fh.write(chunk)
        part_path.replace(dest)
    except Exception:
        part_path.unlink(missing_ok=True)
        raise
    return dest


def _normalize_hotosm_id(raw_id: Any, geom_type: str, fallback_idx: int) -> tuple[str, str]:
    """Devuelve ``(osm_id, osm_type)`` consistente con el esquema OSM."""
    default_type = "node" if "Point" in geom_type else "way"
    if raw_id is None or (isinstance(raw_id, float) and np.isnan(raw_id)):
        return f"{default_type}/{fallback_idx}", default_type
    text = str(raw_id).strip()
    if "/" in text:
        osm_type, _, _ = text.partition("/")
        return text, osm_type
    return f"{default_type}/{text}", default_type


def fetch_hotosm_layer(
    aoi: AOILike,
    category: str,
    *,
    output_dir: Path | str | None = None,
    url: str | None = None,
    overwrite: bool = False,
    timeout: int = 300,
    cache_tag: str | None = None,
) -> gpd.GeoDataFrame:
    """Descarga y recorta una capa OSM de HDX HOTOSM Ecuador (GeoPackage ZIP).

    Evita timeouts y límites de Overpass en provincias completas. El ZIP
    nacional se comparte en ``output_dir`` y el recorte se guarda en
    ``osm_{category}[_{cache_tag}].gpkg`` junto a un sidecar ``.meta.json``
    con el bbox AOI para evitar reutilizaciones silenciosas entre provincias.
    """
    if category not in OSM_CATEGORIES:
        valid = ", ".join(OSM_CATEGORIES)
        raise ValueError(f"Categoría OSM no soportada: '{category}'. Opciones: {valid}.")

    tag = _normalize_cache_tag(cache_tag)
    suffix = "" if tag is None else f"_{tag}"
    geom_4326, bbox = normalize_aoi(aoi, target_crs=CRS_STORAGE)
    out_dir = Path(output_dir) if output_dir is not None else _default_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_path = out_dir / f"osm_{category}{suffix}.gpkg"

    if cache_path.exists() and not overwrite:
        if _vector_cache_covers_aoi(cache_path, bbox):
            return _read_and_clip_vector_cache(cache_path, geom_4326)
        warnings.warn(
            f"La caché HOTOSM '{cache_path.name}' no cubre el bbox solicitado "
            f"{_format_bbox_tag(bbox)} (o no tiene metadatos AOI); se recalculará "
            "desde el ZIP nacional. Use cache_tag para aislar múltiples provincias.",
            UserWarning,
            stacklevel=2,
        )

    zip_path = download_hotosm_gpkg(
        category,
        output_dir=out_dir,
        url=url,
        overwrite=overwrite,
        timeout=timeout,
    )
    with tempfile.TemporaryDirectory(prefix="atlas_hotosm_") as tmpdir:
        with zipfile.ZipFile(zip_path) as zf:
            member = next((n for n in zf.namelist() if n.endswith(".gpkg")), None)
            if member is None:
                raise ValueError(f"{zip_path.name} no contiene un archivo GeoPackage (.gpkg).")
            extracted = Path(zf.extract(member, path=tmpdir))

        layers = [name for name, _ in pyogrio.list_layers(extracted)]
        if not layers:
            raise ValueError(f"{zip_path.name} no contiene capas legibles.")

        parts: list[gpd.GeoDataFrame] = []
        for lyr in layers:
            raw = pyogrio.read_dataframe(extracted, layer=lyr, bbox=bbox)
            if raw.empty:
                continue
            if raw.crs is None:
                raw = raw.set_crs(CRS_STORAGE)
            elif str(raw.crs) != CRS_STORAGE:
                raw = raw.to_crs(CRS_STORAGE)
            parts.append(raw)

    if not parts:
        result = _empty_osm_gdf()
        _save_vector_cache(result, cache_path, bbox, tag)
        return result

    raw_all = gpd.GeoDataFrame(
        pd.concat(parts, ignore_index=True),
        geometry="geometry",
        crs=CRS_STORAGE,
    )
    raw_all = raw_all[raw_all.geometry.notna() & ~raw_all.geometry.is_empty].copy()
    if raw_all.empty:
        result = _empty_osm_gdf()
        _save_vector_cache(result, cache_path, bbox, tag)
        return result

    if category == "roads":
        if "highway" in raw_all.columns:
            raw_all = raw_all.loc[raw_all["highway"].isin(OSM_ROAD_HIGHWAYS)].copy()
        is_line = raw_all.geometry.geom_type.isin(["LineString", "MultiLineString"])
        raw_all = raw_all.loc[is_line].copy()
        subtypes = (
            raw_all["highway"].where(raw_all["highway"].notna(), None)
            if "highway" in raw_all.columns
            else pd.Series([None] * len(raw_all), index=raw_all.index)
        )
        geoms = raw_all.geometry
    else:
        amenity_s = (
            raw_all["amenity"]
            if "amenity" in raw_all.columns
            else pd.Series([None] * len(raw_all), index=raw_all.index)
        )
        healthcare_s = (
            raw_all["healthcare"]
            if "healthcare" in raw_all.columns
            else pd.Series([None] * len(raw_all), index=raw_all.index)
        )
        subtypes = amenity_s.where(amenity_s.notna(), healthcare_s)
        geoms = raw_all.geometry.copy()
        non_point = geoms.geom_type != "Point"
        if non_point.any():
            geoms.loc[non_point] = (
                geoms.loc[non_point].to_crs(CRS_METRIC).centroid.to_crs(CRS_STORAGE)
            )

    if raw_all.empty:
        result = _empty_osm_gdf()
        _save_vector_cache(result, cache_path, bbox, tag)
        return result

    id_col = "osm_id" if "osm_id" in raw_all.columns else ("id" if "id" in raw_all.columns else None)
    raw_ids = raw_all[id_col].tolist() if id_col else [None] * len(raw_all)
    norm_ids = [
        _normalize_hotosm_id(rid, gtype, idx)
        for idx, (rid, gtype) in enumerate(zip(raw_ids, raw_all.geometry.geom_type.tolist()))
    ]
    names = (
        raw_all["name"].where(raw_all["name"].notna(), None)
        if "name" in raw_all.columns
        else pd.Series([None] * len(raw_all), index=raw_all.index)
    )

    result = gpd.GeoDataFrame(
        {
            "osm_id": [pair[0] for pair in norm_ids],
            "osm_type": [pair[1] for pair in norm_ids],
            "category": category,
            "name": names.tolist(),
            "subtype": [None if pd.isna(v) else str(v) for v in subtypes.tolist()],
        },
        geometry=geoms.reset_index(drop=True),
        crs=CRS_STORAGE,
    ).drop_duplicates(subset=["osm_id"]).reset_index(drop=True)

    result = _clip_gdf_to_geom(result, geom_4326)
    if result.empty:
        result = _empty_osm_gdf()

    _save_vector_cache(result, cache_path, bbox, tag)
    return result


def load_osm_from_file(
    path: Path | str,
    category: str,
    aoi: AOILike | None = None,
) -> gpd.GeoDataFrame:
    """Carga una capa OSM local (Geofabrik/GPKG/GeoJSON), reproyecta y recorta."""
    if category not in OSM_CATEGORIES:
        valid = ", ".join(OSM_CATEGORIES)
        raise ValueError(f"Categoría OSM no soportada: '{category}'. Opciones: {valid}.")

    gdf = gpd.read_file(Path(path))
    if gdf.crs is None:
        raise ValueError(f"El archivo OSM '{path}' no tiene CRS definido.")
    gdf = gdf.to_crs(CRS_STORAGE)

    if aoi is not None and not gdf.empty:
        geom_4326, _ = normalize_aoi(aoi, target_crs=CRS_STORAGE)
        gdf = _clip_gdf_to_geom(gdf, geom_4326)

    if "category" not in gdf.columns:
        gdf["category"] = category
    return gdf


def _count_points_by_zone(
    zones: gpd.GeoDataFrame,
    features: gpd.GeoDataFrame,
) -> pd.Series:
    """Cuenta elementos únicos que intersectan cada zona."""
    counts = pd.Series(0, index=np.arange(len(zones)), dtype=int)
    if zones.empty or features.empty:
        return counts
    if features.crs is None:
        raise ValueError("La capa de elementos OSM no tiene CRS definido.")

    zones_tmp = gpd.GeoDataFrame(
        {"_zone_pos": np.arange(len(zones))},
        geometry=zones.geometry.values,
        crs=zones.crs,
    )
    feats_tmp = gpd.GeoDataFrame(
        {"_feat_pos": np.arange(len(features))},
        geometry=features.to_crs(zones.crs).geometry.values,
        crs=zones.crs,
    )
    joined = gpd.sjoin(feats_tmp, zones_tmp, how="inner", predicate="intersects")
    if joined.empty:
        return counts
    dedup = joined.drop_duplicates(subset=["_zone_pos", "_feat_pos"])
    grouped = dedup.groupby("_zone_pos").size()
    counts.loc[grouped.index] = grouped.astype(int)
    return counts


def _sum_road_km_by_zone(
    zones: gpd.GeoDataFrame,
    roads: gpd.GeoDataFrame,
) -> pd.Series:
    """Calcula la longitud de vías en km por zona usando ``CRS_METRIC``."""
    lengths = pd.Series(0.0, index=np.arange(len(zones)), dtype=float)
    if zones.empty or roads.empty:
        return lengths
    if roads.crs is None:
        raise ValueError("La capa de vías no tiene CRS definido.")

    zones_m = gpd.GeoDataFrame(
        {"_zone_pos": np.arange(len(zones))},
        geometry=zones.to_crs(CRS_METRIC).geometry.values,
        crs=CRS_METRIC,
    )
    roads_m = gpd.GeoDataFrame(
        geometry=roads.to_crs(CRS_METRIC).geometry.values,
        crs=CRS_METRIC,
    )
    roads_m = roads_m[roads_m.geometry.notna() & ~roads_m.geometry.is_empty]
    if roads_m.empty:
        return lengths

    clipped = gpd.overlay(roads_m, zones_m, how="intersection", keep_geom_type=False)
    if clipped.empty:
        return lengths
    clipped["_len_km"] = clipped.geometry.length / 1000.0
    grouped = clipped.groupby("_zone_pos")["_len_km"].sum()
    lengths.loc[grouped.index] = grouped.astype(float)
    return lengths


def summarize_osm_exposure(
    zones: gpd.GeoDataFrame,
    *,
    schools: gpd.GeoDataFrame | None = None,
    health: gpd.GeoDataFrame | None = None,
    roads: gpd.GeoDataFrame | None = None,
    id_col: str | None = None,
) -> pd.DataFrame:
    """Resume escuelas, salud y longitud vial (km en EPSG:32717) por zona."""
    idx = _zone_index(zones, id_col)
    if zones.crs is None:
        raise ValueError("El GeoDataFrame de zonas no tiene CRS definido.")

    data: dict[str, pd.Series] = {}
    if schools is not None:
        vals = _count_points_by_zone(zones, schools).to_numpy()
        data["schools_count"] = pd.Series(vals, index=idx, dtype=int)
    if health is not None:
        vals = _count_points_by_zone(zones, health).to_numpy()
        data["health_count"] = pd.Series(vals, index=idx, dtype=int)
    if roads is not None:
        vals = _sum_road_km_by_zone(zones, roads).to_numpy()
        data["roads_km"] = pd.Series(vals, index=idx, dtype=float)

    return pd.DataFrame(data, index=idx)


def search_worldcover_items(
    aoi: AOILike,
    *,
    year: int = 2021,
    stac_url: str = PLANETARY_COMPUTER_STAC_URL,
) -> list[Any]:
    """Busca escenas de ``esa-worldcover`` en Planetary Computer para el AOI."""
    _, bbox = normalize_aoi(aoi, target_crs=CRS_STORAGE)
    catalog = pystac_client.Client.open(
        stac_url,
        modifier=planetary_computer.sign_inplace,
    )
    search = catalog.search(
        collections=[WORLDCOVER_COLLECTION],
        bbox=list(bbox),
        datetime=f"{year}-01-01/{year}-12-31",
    )
    return list(search.items())


def download_worldcover(
    aoi: AOILike,
    *,
    output_dir: Path | str | None = None,
    year: int = 2021,
    stac_url: str = PLANETARY_COMPUTER_STAC_URL,
    overwrite: bool = False,
    cache_tag: str | None = None,
) -> Path:
    """Descarga, mosaica y recorta ESA WorldCover (banda ``map``) para el AOI."""
    tag = _normalize_cache_tag(cache_tag)
    suffix = "" if tag is None else f"_{tag}"
    geom_4326, bbox = normalize_aoi(aoi, target_crs=CRS_STORAGE)
    out_dir = Path(output_dir) if output_dir is not None else _default_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"worldcover_{year}{suffix}.tif"

    if out_path.exists() and not overwrite:
        if _raster_covers_aoi(out_path, aoi):
            return out_path
        warnings.warn(
            f"La caché WorldCover '{out_path.name}' no cubre el bbox solicitado "
            f"{_format_bbox_tag(bbox)}; se recalculará. "
            "Use cache_tag para aislar múltiples provincias.",
            UserWarning,
            stacklevel=2,
        )

    items = search_worldcover_items(aoi, year=year, stac_url=stac_url)
    if not items:
        raise FileNotFoundError(
            f"No se encontraron tiles de {WORLDCOVER_COLLECTION} ({year}) para bbox {bbox}."
        )

    tmp_mosaic_path = out_dir / f".worldcover_{year}{suffix}_mosaic_tmp.tif"
    try:
        with contextlib.ExitStack() as stack:
            datasets = [
                stack.enter_context(rasterio.open(item.assets["map"].href))
                for item in items
            ]
            mosaic, transform = rio_merge(datasets, bounds=bbox)
            meta = datasets[0].meta.copy()
            meta.update(
                {
                    "driver": "GTiff",
                    "height": mosaic.shape[1],
                    "width": mosaic.shape[2],
                    "transform": transform,
                    "compress": "deflate",
                }
            )

        with rasterio.open(tmp_mosaic_path, "w", **meta) as dst:
            dst.write(mosaic)

        wc_tags = {
            "source": "ESA WorldCover",
            "year": str(year),
            "aoi_bbox": _format_bbox_tag(bbox),
        }
        if tag is not None:
            wc_tags["cache_tag"] = tag
        clip_raster_to_aoi(tmp_mosaic_path, geom_4326, out_path, tags=wc_tags)
    finally:
        if tmp_mosaic_path.exists():
            tmp_mosaic_path.unlink()

    return out_path


def extract_cropland_mask(
    worldcover_path: Path | str,
    out_path: Path | str | None = None,
    *,
    class_values: tuple[int, ...] = (WORLDCOVER_CROPLAND_CLASS,),
) -> tuple[np.ndarray, dict[str, Any]]:
    """Genera una máscara binaria (``uint8``) de cultivos (clase 40 por defecto)."""
    with rasterio.open(Path(worldcover_path)) as src:
        data = src.read(1)
        meta = src.meta.copy()

    mask = np.isin(data, class_values).astype("uint8")
    meta.update(
        {
            "driver": "GTiff",
            "count": 1,
            "dtype": "uint8",
            "nodata": 0,
            "compress": "deflate",
        }
    )

    if out_path is not None:
        dst_path = Path(out_path)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(dst_path, "w", **meta) as dst:
            dst.write(mask, 1)

    return mask, meta


def _open_worldcover_in_metric_crs(
    worldcover_path: Path | str,
    stack: contextlib.ExitStack,
) -> rasterio.io.DatasetReader:
    """Devuelve un dataset abierto de WorldCover en ``CRS_METRIC`` (usa disco temporal si reproyecta)."""
    target_crs = CRS.from_string(CRS_METRIC)
    src = stack.enter_context(rasterio.open(Path(worldcover_path)))
    if src.crs is None:
        raise ValueError(f"El ráster WorldCover '{worldcover_path}' no tiene CRS definido.")
    if src.crs == target_crs:
        return src

    transform, width, height = calculate_default_transform(
        src.crs,
        target_crs,
        src.width,
        src.height,
        *src.bounds,
    )
    meta = src.meta.copy()
    meta.update(
        {
            "driver": "GTiff",
            "crs": target_crs,
            "transform": transform,
            "width": width,
            "height": height,
            "count": 1,
            "compress": "deflate",
            "tiled": True,
        }
    )
    tmpdir = stack.enter_context(tempfile.TemporaryDirectory(prefix="atlas_wc_"))
    tmp_path = Path(tmpdir) / "worldcover_metric.tif"
    with rasterio.open(tmp_path, "w", **meta) as dst:
        reproject(
            source=rasterio.band(src, 1),
            destination=rasterio.band(dst, 1),
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=transform,
            dst_crs=target_crs,
            dst_nodata=src.nodata,
            resampling=Resampling.nearest,
        )
    return stack.enter_context(rasterio.open(tmp_path))


def summarize_cropland_area_ha(
    worldcover_path: Path | str,
    zones: gpd.GeoDataFrame,
    *,
    class_values: tuple[int, ...] = (WORLDCOVER_CROPLAND_CLASS,),
    id_col: str | None = None,
) -> pd.Series:
    """Calcula el área de cultivos (ha) por zona reproyectando a ``EPSG:32717``.

    Usa remuestreo ``nearest`` para preservar los códigos categóricos de
    ESA WorldCover y calcula el área en hectáreas a partir de la resolución
    métrica en UTM 17S.
    """
    idx = _zone_index(zones, id_col)
    if zones.empty:
        return pd.Series([], index=idx, name="cropland_ha", dtype=float)
    if zones.crs is None:
        raise ValueError("El GeoDataFrame de zonas no tiene CRS definido.")

    areas_ha: list[float] = []
    with contextlib.ExitStack() as stack:
        ds = _open_worldcover_in_metric_crs(worldcover_path, stack)
        pixel_area_ha = abs(ds.transform.a * ds.transform.e) / 10_000.0
        zones_m = zones.to_crs(CRS_METRIC)
        nodata_val = ds.nodata

        for geom in zones_m.geometry:
            if geom is None or geom.is_empty:
                areas_ha.append(0.0)
                continue
            try:
                masked, _ = rio_mask(
                    ds,
                    [geom],
                    crop=True,
                    filled=False,
                )
            except ValueError:
                areas_ha.append(0.0)
                continue

            band = masked[0]
            valid_vals = band.compressed()
            if nodata_val is not None:
                valid_vals = valid_vals[valid_vals != nodata_val]
            count = int(np.isin(valid_vals, class_values).sum())
            areas_ha.append(count * pixel_area_ha)

    return pd.Series(areas_ha, index=idx, name="cropland_ha", dtype=float)


def summarize_exposure_by_zone(
    zones: gpd.GeoDataFrame,
    *,
    population_raster: Path | str | None = None,
    worldcover_raster: Path | str | None = None,
    schools: gpd.GeoDataFrame | None = None,
    health: gpd.GeoDataFrame | None = None,
    roads: gpd.GeoDataFrame | None = None,
    id_col: str | None = None,
) -> pd.DataFrame:
    """Combina todas las capas de exposición disponibles en una tabla por zona."""
    idx = _zone_index(zones, id_col)
    parts: list[pd.DataFrame | pd.Series] = []
    pop_attrs: dict[str, Any] = {}

    if population_raster is not None:
        pop_series = summarize_population(population_raster, zones, id_col=id_col)
        pop_attrs = dict(pop_series.attrs)
        parts.append(pop_series)
    if worldcover_raster is not None:
        parts.append(summarize_cropland_area_ha(worldcover_raster, zones, id_col=id_col))
    if schools is not None or health is not None or roads is not None:
        parts.append(
            summarize_osm_exposure(
                zones,
                schools=schools,
                health=health,
                roads=roads,
                id_col=id_col,
            )
        )

    if not parts:
        return pd.DataFrame(index=idx)
    result = pd.concat(parts, axis=1)
    if pop_attrs:
        result.attrs.update(pop_attrs)
    return result


__all__ = [
    "CRS_METRIC",
    "CRS_STORAGE",
    "HOTOSM_ECU_URLS",
    "MANABI_BBOX",
    "OSM_CATEGORIES",
    "OSM_ROAD_HIGHWAYS",
    "OVERPASS_API_URL",
    "OVERPASS_HEADERS",
    "PLANETARY_COMPUTER_STAC_URL",
    "PROCESSED_DIR",
    "RAW_DIR",
    "SAN_VICENTE_BBOX",
    "START_DATE",
    "WORLDCOVER_BUILTUP_CLASS",
    "WORLDCOVER_CLASSES",
    "WORLDCOVER_COLLECTION",
    "WORLDCOVER_CROPLAND_CLASS",
    "WORLDCOVER_WATER_CLASS",
    "WORLDPOP_DEFAULT_DATASET",
    "WORLDPOP_ECU_URLS",
    "WORLDPOP_LABEL",
    "WORLDPOP_VERSION",
    "WORLDPOP_YEAR",
    "build_overpass_query",
    "clip_raster_to_aoi",
    "download_hotosm_gpkg",
    "download_worldcover",
    "download_worldpop",
    "extract_cropland_mask",
    "fetch_hotosm_layer",
    "fetch_osm_layer",
    "get_data_dir",
    "get_processed_dir",
    "get_raw_dir",
    "load_osm_from_file",
    "normalize_aoi",
    "parse_overpass_response",
    "search_worldcover_items",
    "summarize_cropland_area_ha",
    "summarize_exposure_by_zone",
    "summarize_osm_exposure",
    "summarize_population",
]
