"""Configuración común del atlas: rutas de datos, área de estudio, fechas y CRS.

Orden para resolver la carpeta de datos (``AGENTS.md`` §3.2):
1. variable de entorno ``ATLAS_DATA_DIR``;
2. ``ATLAS_DATA_DIR`` en el archivo ``.env`` de la raíz del proyecto;
3. ``./data`` en la raíz del proyecto.

Las rutas relativas se resuelven contra la raíz del proyecto. En los worktrees
(``.worktrees/<nombre>``) conviene apuntar ``ATLAS_DATA_DIR`` a la carpeta
``data/`` de la raíz para no duplicar descargas.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# --- Área de estudio y periodo (DECISIONS.md D-002) -------------------------
PROVINCE_NAME = "Manabí"
PROVINCE_INEC_CODE = "EC13"  # adm1_srcid en los límites INEC (HDX COD-AB)
START_DATE = date(2026, 8, 29)  # inicio de la alerta por El Niño

# Provincias del atlas (D-013): clave corta → código INEC (adm1_srcid) y nombre.
# La clave se usa como prefijo de archivos (``<clave>_impacto_parroquias.csv``).
PROVINCIAS: dict[str, dict[str, str]] = {
    "manabi": {"codigo": "EC13", "nombre": "Manabí"},
    "guayas": {"codigo": "EC09", "nombre": "Guayas"},
    "los_rios": {"codigo": "EC12", "nombre": "Los Ríos"},
}
DEFAULT_PROVINCIA = "manabi"


def provincia(clave: str) -> dict[str, str]:
    """Datos de una provincia del atlas; error claro si la clave no existe."""
    try:
        return PROVINCIAS[clave]
    except KeyError:
        raise ValueError(f"Provincia desconocida {clave!r}; opciones: {', '.join(PROVINCIAS)}") from None

# --- Sistemas de referencia (DECISIONS.md D-005) ----------------------------
CRS_STORAGE = "EPSG:4326"
CRS_METRIC = "EPSG:32717"  # UTM 17S: áreas y longitudes

DISCLAIMER = "Estimación satelital independiente, no es cifra oficial."


def _read_dotenv(path: Path) -> dict[str, str]:
    """Lee un .env simple (CLAVE=valor) sin depender de python-dotenv."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def get_env(key: str, default: str | None = None) -> str | None:
    """Valor de configuración: entorno → ``.env`` de la raíz → ``default``."""
    if os.environ.get(key):
        return os.environ[key]
    value = _read_dotenv(PROJECT_ROOT / ".env").get(key)
    return value if value else default


def get_data_dir() -> Path:
    """Carpeta raíz de datos (ver orden de resolución en el docstring del módulo)."""
    raw = get_env("ATLAS_DATA_DIR")
    path = Path(raw).expanduser() if raw else PROJECT_ROOT / "data"
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def get_raw_dir(*parts: str, create: bool = True) -> Path:
    """Subcarpeta de ``data/raw`` (descargas, no versionadas)."""
    path = get_data_dir().joinpath("raw", *parts)
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def get_processed_dir(*parts: str, create: bool = True) -> Path:
    """Subcarpeta de ``data/processed`` (resultados livianos publicables)."""
    path = get_data_dir().joinpath("processed", *parts)
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


# Atajos evaluados al importar (usar las funciones si ATLAS_DATA_DIR cambia en ejecución).
RAW_DIR = get_data_dir() / "raw"
PROCESSED_DIR = get_data_dir() / "processed"
