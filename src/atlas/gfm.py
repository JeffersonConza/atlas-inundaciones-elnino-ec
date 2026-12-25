"""Copernicus GFM (Global Flood Monitoring) vía el catálogo STAC público de EODC (T-13, ``D-010``).

Sin credenciales: ``https://stac.eodc.eu/api/v1``, colección ``GFM``. Cada ítem es una
escena Sentinel-1 recortada a un tile Equi7Grid ``SA020M`` (``EPSG:27707``, 20 m, 300 km).
Todos los tiles comparten la misma malla, así que se acumula sin remuestrear.

Capas usadas (``uint8``, ``nodata=255``):
- ``ensemble_flood_extent``: 1 = inundado (ya excluye el agua de referencia de GFM).
- ``exclusion_mask``: 1 = zona donde GFM no puede detectar inundación (sombra/inversión de
  radar, urbano, vegetación densa, terreno alto sobre el drenaje [HAND]).

Acumulados por píxel (``GfmStack``), contando **días de adquisición** (no ítems), para no
duplicar las escenas consecutivas de una misma pasada:
- ``flood_days``: días con inundación detectada → extensión máxima = ``flood_days > 0``.
- ``obs_days``: días con dato válido (dentro de la pasada) → frecuencia de observación.
- ``sens_days``: días con dato válido y fuera de la máscara de exclusión.
La recurrencia (``D-004``) es ``flood_days / sens_days``: GFM nunca marca inundación dentro
de la máscara de exclusión, así que el denominador son los días en que el píxel *pudo* detectarse.
"""

from __future__ import annotations

import warnings

import json
import math
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from rasterio.transform import Affine
from rasterio.windows import Window
from shapely.geometry import shape

from atlas import config

STAC_URL = "https://stac.eodc.eu/api/v1"
COLLECTION = "GFM"
FLOOD_ASSET = "ensemble_flood_extent"
EXCLUSION_ASSET = "exclusion_mask"
NODATA = 255
PIXEL_SIZE = 20.0
GDAL_ENV = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_MAX_RETRY": "4",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
}
STACK_LAYERS = ("flood_days", "obs_days", "sens_days")


def search_items(aoi: gpd.GeoDataFrame, start: date, end: date) -> list:
    """Ítems GFM que intersectan el AOI entre ``start`` y ``end`` (inclusive)."""
    from pystac_client import Client

    # Geometría simplificada (~1 km) para no enviar cientos de KB en la consulta
    geom = aoi.to_crs(config.CRS_STORAGE).union_all().simplify(0.01).buffer(0.01)
    client = Client.open(STAC_URL)
    search = client.search(
        collections=[COLLECTION],
        intersects=geom.__geo_interface__,
        datetime=f"{start.isoformat()}/{end.isoformat()}T23:59:59Z",
    )
    return sorted(search.items(), key=lambda it: (it.datetime, it.id))


def items_table(items: list) -> pd.DataFrame:
    """Resumen legible de los ítems (para registro y metadatos)."""
    return pd.DataFrame(
        {
            "id": [it.id for it in items],
            "datetime": [it.datetime for it in items],
            "fecha": [it.datetime.date() for it in items],
            "tile": [it.properties.get("Equi7Tile") for it in items],
            "parent": [it.properties.get("parent") for it in items],
            "version": [it.properties.get("processing:version") for it in items],
        }
    )


@dataclass
class GfmStack:
    """Acumulados por píxel sobre una malla Equi7 alineada a 20 m."""

    flood_days: np.ndarray
    obs_days: np.ndarray
    sens_days: np.ndarray
    transform: Affine
    crs: str
    fechas: list[date]
    item_ids: list[str]

    @property
    def max_extent(self) -> np.ndarray:
        return self.flood_days > 0

    def save(self, path: Path | str) -> Path:
        """GeoTIFF de 3 bandas (``flood_days``, ``obs_days``, ``sens_days``) + metadatos."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        h, w = self.flood_days.shape
        profile = dict(
            driver="GTiff", height=h, width=w, count=3, dtype="uint16", crs=self.crs,
            transform=self.transform, compress="deflate", tiled=True, blockxsize=512, blockysize=512,
        )
        tmp = path.with_name(path.name + ".part")  # escritura atómica: no deja cachés a medias
        try:
            with rasterio.open(tmp, "w", **profile) as dst:
                for i, name in enumerate(STACK_LAYERS, start=1):
                    dst.write(getattr(self, name).astype("uint16"), i)
                    dst.set_band_description(i, name)
                dst.update_tags(
                    fechas=json.dumps([d.isoformat() for d in self.fechas]),
                    item_ids=json.dumps(self.item_ids),
                )
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        return path

    @classmethod
    def load(cls, path: Path | str) -> GfmStack:
        with rasterio.open(path) as src:
            bands = {name: src.read(i) for i, name in enumerate(STACK_LAYERS, start=1)}
            tags = src.tags()
            return cls(
                **bands,
                transform=src.transform,
                crs=src.crs.to_wkt(),
                fechas=[date.fromisoformat(d) for d in json.loads(tags.get("fechas", "[]"))],
                item_ids=json.loads(tags.get("item_ids", "[]")),
            )


def aoi_grid(aoi: gpd.GeoDataFrame, crs: str) -> tuple[Affine, int, int]:
    """Malla alineada a 20 m (múltiplos del origen Equi7) que cubre el AOI."""
    xmin, ymin, xmax, ymax = aoi.to_crs(crs).total_bounds
    x0 = math.floor(xmin / PIXEL_SIZE) * PIXEL_SIZE
    y1 = math.ceil(ymax / PIXEL_SIZE) * PIXEL_SIZE
    width = int(math.ceil((xmax - x0) / PIXEL_SIZE))
    height = int(math.ceil((y1 - ymin) / PIXEL_SIZE))
    return Affine(PIXEL_SIZE, 0, x0, 0, -PIXEL_SIZE, y1), width, height


def _read_item(item, grid: Affine, width: int, height: int, with_exclusion: bool):
    """Lee la porción del ítem que cae en la malla; devuelve (fila, col, flood, excl) o None.

    Algunos ítems de GFM vienen sin ``exclusion_mask`` (7 de 715 en Guayas/Los Ríos, dic-2026).
    Sin máscara no se sabe dónde la detección es fiable, así que el ítem se descarta entero
    (ni observado, ni sensible, ni inundado) para no inflar ``flood_days`` frente a ``sens_days``.
    """
    if with_exclusion and EXCLUSION_ASSET not in item.assets:
        warnings.warn(f"GFM: {item.id} sin {EXCLUSION_ASSET}; se descarta", stacklevel=2)
        return None
    with rasterio.Env(**GDAL_ENV):
        with rasterio.open(item.assets[FLOOD_ASSET].href) as src:
            # desplazamiento entero entre el tile y la malla (misma resolución y alineación)
            col_off = round((grid.c - src.transform.c) / PIXEL_SIZE)
            row_off = round((src.transform.f - grid.f) / PIXEL_SIZE)
            c0, r0 = max(col_off, 0), max(row_off, 0)
            c1, r1 = min(col_off + width, src.width), min(row_off + height, src.height)
            if c1 <= c0 or r1 <= r0:
                return None
            win = Window(c0, r0, c1 - c0, r1 - r0)
            flood = src.read(1, window=win)
        excl = None
        if with_exclusion and (flood != NODATA).any():
            with rasterio.open(item.assets[EXCLUSION_ASSET].href) as src:
                excl = src.read(1, window=win)
    if not (flood != NODATA).any():
        return None
    return r0 - row_off, c0 - col_off, flood, excl


def build_stack(
    items: list,
    aoi: gpd.GeoDataFrame,
    *,
    with_exclusion: bool = True,
    max_workers: int = 8,
    progress: bool = False,
) -> GfmStack:
    """Acumula días inundados / observados / sensibles sobre la malla del AOI.

    Varias escenas del mismo día (pasadas contiguas) cuentan una sola vez por píxel.
    """
    if not items:
        raise ValueError("No hay ítems GFM para acumular.")
    crs = items[0].properties["proj:wkt2"]
    grid, width, height = aoi_grid(aoi, crs)

    by_day: dict[date, list] = defaultdict(list)
    for it in items:
        by_day[it.datetime.date()].append(it)
    dtype = "uint8" if len(by_day) < 255 else "uint16"  # cuenta días: uint8 ahorra memoria
    counts = {name: np.zeros((height, width), dtype=dtype) for name in STACK_LAYERS}
    day_masks = {name: np.zeros((height, width), dtype=bool) for name in STACK_LAYERS}

    used_days: list[date] = []
    used_ids: list[str] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for n, (day, day_items) in enumerate(sorted(by_day.items()), start=1):
            reads = list(pool.map(lambda it: _read_item(it, grid, width, height, with_exclusion), day_items))
            for m in day_masks.values():
                m.fill(False)
            any_valid = False
            for it, res in zip(day_items, reads):
                if res is None:
                    continue
                r, c, flood, excl = res
                sl = (slice(r, r + flood.shape[0]), slice(c, c + flood.shape[1]))
                valid = flood != NODATA
                day_masks["obs_days"][sl] |= valid
                day_masks["flood_days"][sl] |= flood == 1
                if excl is not None:
                    day_masks["sens_days"][sl] |= valid & (excl == 0)
                any_valid = True
                used_ids.append(it.id)
            if any_valid:
                used_days.append(day)
                for name in STACK_LAYERS:
                    counts[name] += day_masks[name].astype(dtype)
            if progress:
                print(f"[{n}/{len(by_day)}] {day} ítems={len(day_items)} válido={any_valid}", flush=True)

    return GfmStack(**counts, transform=grid, crs=crs, fechas=used_days, item_ids=used_ids)


def mask_to_polygons(mask: np.ndarray, transform: Affine, crs: str) -> gpd.GeoDataFrame:
    """Polígonos (``EPSG:4326``) de los píxeles ``True`` de una máscara."""
    mask = np.ascontiguousarray(mask, dtype="uint8")
    geoms = [
        shape(geom)
        for geom, val in features.shapes(mask, mask=mask.astype(bool), transform=transform, connectivity=4)
        if val == 1
    ]
    gdf = gpd.GeoDataFrame(geometry=geoms, crs=crs)
    return gdf.to_crs(config.CRS_STORAGE)


def zonal_stats(
    stack: GfmStack, zones: gpd.GeoDataFrame, id_col: str = "parroquia_codigo", block_rows: int = 1024
) -> pd.DataFrame:
    """Por zona: % del área observada al menos una vez, % sensible y días observados (media).

    Columnas: ``pct_area_observada``, ``pct_area_sensible``, ``n_observaciones``.
    Se rasteriza en la malla del stack (20 m) por bloques de filas para acotar la memoria;
    un píxel pertenece a la zona que contiene su centro.
    """
    z = zones.to_crs(stack.crs).reset_index(drop=True)
    shapes = [(geom, i + 1) for i, geom in enumerate(z.geometry)]
    n = len(z) + 1
    total, obs, sens, days = (np.zeros(n) for _ in range(4))
    height, width = stack.obs_days.shape
    for r0 in range(0, height, block_rows):
        r1 = min(r0 + block_rows, height)
        tr = stack.transform @ Affine.translation(0, r0)
        labels = features.rasterize(shapes, out_shape=(r1 - r0, width), transform=tr, fill=0, dtype="int32").ravel()
        o = stack.obs_days[r0:r1].ravel()
        total += np.bincount(labels, minlength=n)
        obs += np.bincount(labels, weights=o > 0, minlength=n)
        sens += np.bincount(labels, weights=stack.sens_days[r0:r1].ravel() > 0, minlength=n)
        days += np.bincount(labels, weights=o, minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = pd.DataFrame(
            {
                "pct_area_observada": 100.0 * obs[1:] / total[1:],
                "pct_area_sensible": 100.0 * sens[1:] / total[1:],
                "n_observaciones": days[1:] / total[1:],
            },
            index=z[id_col].to_numpy(),
        )
    return out.fillna(0.0)


def stack_path(name: str = "manabi") -> Path:
    """Ruta de caché del stack (``data/raw/gfm/<name>_stack.tif``)."""
    return config.get_raw_dir("gfm") / f"{name}_stack.tif"
