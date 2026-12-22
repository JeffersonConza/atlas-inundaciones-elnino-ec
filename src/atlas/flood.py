"""Datos de inundación.

- Copernicus EMS Rapid Mapping (activaciones EMSR): referencia para validar.
- Copernicus GFM (T-13): ver ``atlas.gfm`` (catálogo STAC público de EODC, sin cuenta; ``D-010``).
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

from atlas import config

RAPID_MAPPING_API = (
    "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/"
)

# event_type de la capa observedEventA
FLOOD_EVENT_PREFIX = "5-Flood"
LANDSLIDE_EVENT_PREFIX = "6-Mass Movement"


def get_activation(code: str) -> dict:
    """Metadatos públicos de una activación EMSR (p. ej. ``"EMSR939"``)."""
    url = RAPID_MAPPING_API + "?" + urllib.parse.urlencode({"code": code})
    with urllib.request.urlopen(url, timeout=60) as resp:
        data = json.load(resp)
    results = data.get("results", [])
    if not results:
        raise ValueError(f"Activación no encontrada: {code}")
    return results[0]


def list_products(activation: dict) -> pd.DataFrame:
    """Tabla de productos de una activación (una fila por AOI/producto)."""
    rows = []
    for aoi in activation.get("aois", []):
        for prod in aoi.get("products", []):
            version = prod.get("version") or {}
            rows.append(
                {
                    "activation": activation["code"],
                    "aoi_number": aoi.get("number"),
                    "aoi_name": aoi.get("name"),
                    "product_id": prod.get("id"),
                    "type": prod.get("type"),  # DEL = delineación, GRA = daños, FEP = pronóstico
                    "monitoring_number": prod.get("monitoringNumber"),
                    "status": version.get("statusCode"),  # F = entregado
                    "status_reason": version.get("reason") or "",
                    "delivery_time": version.get("deliveryTime"),
                    "download_url": prod.get("downloadPath") or "",
                }
            )
    return pd.DataFrame(rows)


def download_product(download_url: str, activation_code: str, force: bool = False) -> Path:
    """Descarga el ZIP de un producto a ``data/raw/emsr/<código>/``."""
    if not download_url:
        raise ValueError("Producto sin URL de descarga (¿cancelado o pendiente?)")
    dest = config.get_raw_dir("emsr", activation_code) / Path(download_url).name
    if force or not dest.exists():
        download_file(download_url, dest)
    return dest


def download_file(url: str, dest: Path, timeout: int = 300) -> Path:
    """Descarga ``url`` a ``dest`` vía un ``.part`` que se borra si falla."""
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp, open(tmp, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


def _gpkg_in_zip(zip_path: Path) -> str:
    import zipfile

    with zipfile.ZipFile(zip_path) as zf:
        member = next((n for n in zf.namelist() if n.endswith(".gpkg")), None)
    if member is None:
        raise ValueError(f"{Path(zip_path).name} no contiene un GeoPackage")
    return f"/vsizip/{zip_path}/{member}"


def read_observed_event(zip_path: Path) -> gpd.GeoDataFrame:
    """Capa ``observedEventA`` (inundación, deslizamientos…) de un producto EMSR."""
    gpkg = _gpkg_in_zip(zip_path)
    layer = next((name for name, _ in pyogrio.list_layers(gpkg) if "observedEventA" in name), None)
    if layer is None:
        raise ValueError(f"{Path(zip_path).name} no tiene capa observedEventA")
    return gpd.read_file(gpkg, layer=layer).to_crs(config.CRS_STORAGE)


def flood_polygons(observed: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Solo los polígonos de inundación (descarta deslizamientos y otros)."""
    mask = observed["event_type"].astype(str).str.startswith(FLOOD_EVENT_PREFIX)
    return observed.loc[mask].reset_index(drop=True)


def summarize_events(observed: gpd.GeoDataFrame) -> pd.DataFrame:
    """Área (km²) y número de polígonos por tipo de evento."""
    metric = observed.to_crs(config.CRS_METRIC)
    return (
        metric.assign(area_km2=metric.area / 1e6)
        .groupby("event_type", as_index=False)
        .agg(poligonos=("area_km2", "size"), area_km2=("area_km2", "sum"))
    )
