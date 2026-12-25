"""Límites administrativos (parroquias) del INEC, vía HDX COD-AB Ecuador.

Fuente: "Ecuador - Subnational Administrative Boundaries" (INEC), publicado en
Humanitarian Data Exchange; licencia CC BY-IGO. geoBoundaries no tiene el
nivel parroquial (ADM3) de Ecuador.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import geopandas as gpd

from atlas import config, flood

HDX_GEOJSON_ZIP_URL = (
    "https://data.humdata.org/dataset/ab3c7592-3b0c-41cd-999a-2919a6b243f2/"
    "resource/51ef1668-c404-4473-b994-ca6696344526/download/"
    "ecu_admin_boundaries.geojson.zip"
)
ZIP_NAME = "ecu_admin_boundaries.geojson.zip"
ADM3_MEMBER = "ecu_admin3.geojson"

# Columnas de salida (nombres en español, estables para el resto del pipeline)
COLUMNS = {
    "adm3_srcid": "parroquia_codigo",
    "adm3_name": "parroquia",
    "adm2_srcid": "canton_codigo",
    "adm2_name": "canton",
    "adm1_srcid": "provincia_codigo",
    "adm1_name": "provincia",
}


# Los nombres INEC/HDX vienen sin tildes. Corrección explícita por palabra completa
# (revisada para Manabí, Guayas y Los Ríos); los códigos (``*_codigo``) no cambian.
ACCENTED_WORDS = {
    "Abdon": "Abdón", "Calderon": "Calderón", "Rio": "Río", "Placido": "Plácido",
    "Boyaca": "Boyacá", "Junin": "Junín", "America": "América", "Union": "Unión",
    "Gomez": "Gómez", "Pajan": "Paján", "Sebastian": "Sebastián", "Vasquez": "Vásquez",
    "Bahia": "Bahía", "Caraquez": "Caráquez", "Angel": "Ángel", "Duran": "Durán",
    "Ballen": "Ballén", "Cojimies": "Cojimíes", "Lopez": "López", "Jaramijo": "Jaramijó",
    "Manabi": "Manabí", "Bolivar": "Bolívar", "Charapoto": "Charapotó",
    # Guayas y Los Ríos (D-013)
    "Rios": "Ríos", "Samborondon": "Samborondón", "Puna": "Puná", "Lucia": "Lucía", "Simon": "Simón",
    "Jesus": "Jesús", "Maria": "María", "Fatima": "Fátima", "Jujan": "Juján", "Rendon": "Rendón",
    "Angeles": "Ángeles",
}
_ACCENT_RE = re.compile(r"\b(" + "|".join(ACCENTED_WORDS) + r")\b")


def add_accents(name: str) -> str:
    """``"Bahia de Caraquez"`` → ``"Bahía de Caráquez"`` (solo palabras completas)."""
    return _ACCENT_RE.sub(lambda m: ACCENTED_WORDS[m.group(1)], name)


def download_boundaries(force: bool = False) -> Path:
    """Descarga el ZIP GeoJSON de HDX a ``data/raw/boundaries`` (si no existe)."""
    dest = config.get_raw_dir("boundaries") / ZIP_NAME
    if force or not dest.exists():
        flood.download_file(HDX_GEOJSON_ZIP_URL, dest)
    return dest


def tidy_parroquias(adm3: gpd.GeoDataFrame, province_code: str) -> gpd.GeoDataFrame:
    """Filtra una provincia y deja columnas en español + área en km² (CRS métrico)."""
    subset = adm3.loc[adm3["adm1_srcid"] == province_code, list(COLUMNS) + ["geometry"]]
    if subset.empty:
        raise ValueError(f"No hay parroquias para la provincia {province_code!r}")
    out = subset.rename(columns=COLUMNS).to_crs(config.CRS_STORAGE)
    for col in ("parroquia", "canton", "provincia"):
        out[col] = out[col].astype(str).map(add_accents)
    out["area_km2"] = out.to_crs(config.CRS_METRIC).area / 1e6
    return out.sort_values("parroquia_codigo").reset_index(drop=True)


def load_parroquias(
    province_code: str = config.PROVINCE_INEC_CODE, download: bool = True
) -> gpd.GeoDataFrame:
    """Parroquias de una provincia (por defecto Manabí, ``EC13``)."""
    zip_path = config.get_raw_dir("boundaries") / ZIP_NAME
    if download:
        zip_path = download_boundaries()
    elif not zip_path.exists():
        raise FileNotFoundError(zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        member = next((n for n in zf.namelist() if n.endswith(ADM3_MEMBER)), None)
    if member is None:
        raise ValueError(f"{zip_path.name} no contiene {ADM3_MEMBER}")
    adm3 = gpd.read_file(f"/vsizip/{zip_path}/{member}")
    return tidy_parroquias(adm3, province_code)
