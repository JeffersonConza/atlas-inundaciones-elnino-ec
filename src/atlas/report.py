"""Generación de tablas resumen y fichas cantonales PDF/PNG (T-16, ``D-009``).

Consume los productos definidos en el contrato ``D-009`` (``atlas.impact``):
- ``manabi_impacto_parroquias.gpkg`` (capas ``parroquias`` e ``inundacion_max``)
- ``manabi_impacto_parroquias.csv``
- ``manabi_impacto_meta.json``

Cumple las reglas de contenido de ``AGENTS.md`` §4:
- Aviso obligatorio de no oficialidad (``config.DISCLAIMER``).
- Fecha de datos, metodología y las tres limitaciones conocidas.
- Bloqueo de salidas publicables cuando ``sintetico=True`` (requiere
  ``allow_synthetic=True`` y agrega marca de agua ``"DATOS DE PRUEBA"``).
- Marcación visual de parroquias con cobertura radar baja (``cobertura_baja``).
"""

from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
import textwrap
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")  # backend sin pantalla para scripts, CLI y pruebas
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyogrio
from matplotlib.gridspec import GridSpec

from atlas import config

# --- Identidad visual D-015 (Costa al atardecer) ---
_FONT_DIR = Path(__file__).resolve().parent / "fonts"


def _register_fonts() -> tuple[str, str]:
    """Registra Fraunces y Atkinson Hyperlegible (OFL) si están; si no, cae a DejaVu Sans."""
    title, body = "DejaVu Sans", "DejaVu Sans"
    try:
        from matplotlib import font_manager

        # matplotlib relee el archivo de la fuente en cada texto: copiarlo a un disco local evita
        # que sea muy lento cuando el repositorio vive en un disco de red o de Windows (WSL /mnt/c).
        local_dir = Path(tempfile.gettempdir()) / "atlas-fonts"
        local_dir.mkdir(exist_ok=True)
        names = set()
        for ttf in sorted(_FONT_DIR.glob("*.ttf")):
            local = local_dir / ttf.name
            if not local.exists() or local.stat().st_size != ttf.stat().st_size:
                shutil.copyfile(ttf, local)
            font_manager.fontManager.addfont(str(local))
            names.add(font_manager.FontProperties(fname=str(local)).get_name())
        if "Fraunces" in names:
            title = "Fraunces"
        if "Atkinson Hyperlegible" in names:
            body = "Atkinson Hyperlegible"
    except Exception:  # pragma: no cover - fuentes opcionales
        pass
    return title, body


TITLE_FONT, BODY_FONT = _register_fonts()


def _font_width_factor(family: str) -> float:
    """Ancho de un texto en ``family`` relativo a DejaVu Sans (para ajustar el corte de líneas)."""
    try:
        fig = plt.figure(dpi=72)
        renderer = fig.canvas.get_renderer()
        sample = "Limitaciones: El radar subestima la inundación en zonas urbanas densas (agua entre edificios)."
        base = fig.text(0, 0, sample, fontsize=10, family="DejaVu Sans").get_window_extent(renderer).width
        width = fig.text(0, 0, sample, fontsize=10, family=family).get_window_extent(renderer).width
        plt.close(fig)
        return min(1.0, width / base)
    except Exception:  # pragma: no cover
        return 1.0


_BODY_WIDTH_FACTOR = _font_width_factor(BODY_FONT)

_INTERNAL_REF_RE = re.compile(r"\s*\b(?:de\s+|según\s+)?(?:D|T)-\d{2,3}\b")


def plain_text(text: str | None) -> str:
    """Quita referencias internas (``D-0xx``, ``T-xx``, ``MVP n``) de textos públicos."""
    if not text:
        return ""
    out = _INTERNAL_REF_RE.sub("", str(text))
    out = re.sub(r"\s*\bMVP\s?\d+\b", "", out)
    out = re.sub(r"\(\s*[;,]\s*", "(", out)
    out = re.sub(r"\s*[;,]\s*\)", ")", out)
    out = re.sub(r"\s*\(\s*\)", "", out)
    return re.sub(r"\s{2,}", " ", out).strip()

SCHEMA_VERSION = "1.0"
GPKG_LAYER_PARROQUIAS = "parroquias"
GPKG_LAYER_FLOOD = "inundacion_max"
GPKG_LAYER_EMSR = "inundacion_emsr"
GPKG_LAYER_PERSISTENTES = "zonas_persistentes"

OFFICIAL_SOURCE_NOTE = (
    "Las cifras oficiales de emergencia corresponden a la "
    "Secretaría Nacional de Gestión de Riesgos (SNGR)."
)

CROPLAND_LIMITATION = (
    "No incluye cultivos permanentes (cacao, plátano) ni pastos (solo WorldCover clase 40)."
)

DEFAULT_LIMITATIONS: tuple[str, ...] = (
    "El radar Sentinel-1 subestima la inundación en zonas urbanas (agua entre edificios).",
    "Sentinel-1 no pasa a diario: inundaciones breves pueden no quedar registradas.",
    "Este método no detecta deslizamientos ni movimientos en masa.",
    CROPLAND_LIMITATION,
)

BASE_COLUMNS: tuple[str, ...] = (
    "parroquia_codigo",
    "parroquia",
    "canton_codigo",
    "canton",
    "provincia_codigo",
    "provincia",
    "area_km2",
)

METRIC_COLUMNS: tuple[str, ...] = (
    "area_inundada_km2",
    "pct_inundada",
    "pct_area_observada",
    "n_observaciones",
    "cobertura_baja",
    "poblacion_total",
    "poblacion_expuesta",
    "pct_poblacion_expuesta",
    "escuelas_total",
    "escuelas_expuestas",
    "salud_total",
    "salud_expuestos",
    "vias_total_km",
    "vias_expuestas_km",
    "cultivos_total_ha",
    "cultivos_expuestos_ha",
)

REQUIRED_COLUMNS: tuple[str, ...] = BASE_COLUMNS + METRIC_COLUMNS

SUM_COLUMNS: tuple[str, ...] = (
    "area_km2",
    "area_inundada_km2",
    "poblacion_total",
    "poblacion_expuesta",
    "escuelas_total",
    "escuelas_expuestas",
    "salud_total",
    "salud_expuestos",
    "vias_total_km",
    "vias_expuestas_km",
    "cultivos_total_ha",
    "cultivos_expuestos_ha",
)

NON_NEGATIVE_COLUMNS: tuple[str, ...] = SUM_COLUMNS + (
    "pct_inundada",
    "pct_area_observada",
    "pct_poblacion_expuesta",
    "n_observaciones",
)

PERCENT_COLUMNS: tuple[str, ...] = (
    "pct_inundada",
    "pct_area_observada",
    "pct_poblacion_expuesta",
)


@dataclass(frozen=True)
class ReportMetadata:
    """Metadatos obligatorios de una corrida de impacto (``D-009``)."""

    provincia: str
    fecha_inicio: str
    fecha_corte: str
    fuente_inundacion: str = "Copernicus GFM"
    n_escenas: int = 0
    fuentes_exposicion: dict[str, str] = field(default_factory=dict)
    nota_validacion: str | None = None
    aviso: str = config.DISCLAIMER
    limitaciones: tuple[str, ...] = DEFAULT_LIMITATIONS
    version_esquema: str = SCHEMA_VERSION
    generado_el: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    crs: str = config.CRS_STORAGE
    sintetico: bool = False
    metodologia: str = (
        "Extensión máxima acumulada de inundación (Copernicus GFM; excluye el agua permanente según la máscara de referencia de GFM) "
        "cruzada con población por fracción de píxel (WorldPop), infraestructura OSM "
        "por intersección sin buffer y cultivos (ESA WorldCover clase 40)."
    )
    etiqueta_alcance: str | None = None
    criterio_cobertura: str | None = None
    pct_area_sensible_provincia: float | None = None
    nota_cobertura: str | None = None
    criterio_persistentes: str | None = None
    zonas_persistentes_excluidas_km2: float | None = None

    def __post_init__(self) -> None:
        if self.aviso.strip() != config.DISCLAIMER:
            raise ValueError(
                f"El aviso obligatorio debe ser exactamente {config.DISCLAIMER!r}; "
                f"recibido {self.aviso!r}."
            )
        if len(self.limitaciones) < 3:
            raise ValueError(
                "Se requieren al menos las 3 limitaciones conocidas de AGENTS.md §4.3."
            )
        if not isinstance(self.fuentes_exposicion, dict):
            raise ValueError("fuentes_exposicion debe ser un diccionario (clave → fuente).")
        if self.n_escenas < 0:
            raise ValueError("n_escenas no puede ser negativo.")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReportMetadata:
        raw_lim = data.get("limitaciones", DEFAULT_LIMITATIONS)
        lim_list = [str(item) for item in raw_lim]
        if not any(
            "cultivos permanentes" in item.lower() or "clase 40" in item.lower()
            for item in lim_list
        ):
            lim_list.append(CROPLAND_LIMITATION)
        lim = tuple(lim_list)
        fuentes = data.get("fuentes_exposicion") or {}
        if not isinstance(fuentes, dict):
            raise ValueError("fuentes_exposicion en metadatos debe ser un objeto JSON.")
        return cls(
            provincia=str(data["provincia"]),
            fecha_inicio=str(data["fecha_inicio"]),
            fecha_corte=str(data["fecha_corte"]),
            fuente_inundacion=str(data.get("fuente_inundacion", "Copernicus GFM")),
            n_escenas=int(data.get("n_escenas", 0)),
            fuentes_exposicion={str(k): str(v) for k, v in fuentes.items()},
            nota_validacion=(
                str(data["nota_validacion"]) if data.get("nota_validacion") is not None else None
            ),
            aviso=str(data.get("aviso", config.DISCLAIMER)),
            limitaciones=lim,
            version_esquema=str(data.get("version_esquema", SCHEMA_VERSION)),
            generado_el=str(
                data.get(
                    "generado_el",
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                )
            ),
            crs=str(data.get("crs", config.CRS_STORAGE)),
            sintetico=bool(data.get("sintetico", False)),
            metodologia=str(
                data.get(
                    "metodologia",
                    cls.__dataclass_fields__["metodologia"].default,
                )
            ),
            etiqueta_alcance=(
                str(data["etiqueta_alcance"])
                if data.get("etiqueta_alcance") is not None
                else None
            ),
            criterio_cobertura=(
                str(data["criterio_cobertura"])
                if data.get("criterio_cobertura") is not None
                else None
            ),
            pct_area_sensible_provincia=(
                float(data["pct_area_sensible_provincia"])
                if data.get("pct_area_sensible_provincia") is not None
                else None
            ),
            nota_cobertura=(
                str(data["nota_cobertura"])
                if data.get("nota_cobertura") is not None
                else None
            ),
            criterio_persistentes=(
                str(data["criterio_persistentes"])
                if data.get("criterio_persistentes") is not None
                else None
            ),
            zonas_persistentes_excluidas_km2=(
                float(data["zonas_persistentes_excluidas_km2"])
                if data.get("zonas_persistentes_excluidas_km2") is not None
                else None
            ),
        )

    @classmethod
    def from_json(cls, path: Path | str) -> ReportMetadata:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["limitaciones"] = list(self.limitaciones)
        return payload


def _check_synthetic_guard(metadata: ReportMetadata, *, allow_synthetic: bool) -> None:
    if metadata.sintetico and not allow_synthetic:
        raise ValueError(
            "Los metadatos indican 'sintetico=True'. No se generan productos publicables "
            "con datos de prueba; usa allow_synthetic=True únicamente para borradores con "
            "marca de agua 'DATOS DE PRUEBA'."
        )


def _safe_pct(num: float, den: float) -> float:
    if not math.isfinite(den) or den <= 0.0:
        return float("nan")
    return 100.0 * (num / den)


def _fmt_int(value: float | int | None) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "—"
    return f"{int(round(float(value))):,}".replace(",", " ")


def _fmt_num(value: float | int | None, decimals: int = 1) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "—"
    s = f"{float(value):,.{decimals}f}"
    return s.replace(",", " ").replace(".", ",")


def _fmt_pct(value: float | int | None, decimals: int = 1) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "—"
    return f"{_fmt_num(value, decimals=decimals)} %"


def validate_impact_table(df: pd.DataFrame) -> None:
    """Valida columnas requeridas y rangos básicos del esquema ``D-009``."""
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(
            "Faltan columnas requeridas por el contrato D-009: " + ", ".join(missing)
        )
    if df.empty:
        raise ValueError("La tabla de impacto está vacía.")

    for col in NON_NEGATIVE_COLUMNS:
        series = pd.to_numeric(df[col], errors="coerce")
        invalid_neg = series.dropna() < 0
        if invalid_neg.any():
            raise ValueError(f"La columna '{col}' contiene valores negativos inválidos.")

    for col in PERCENT_COLUMNS:
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if (series > 100.0 + 1e-6).any():
            raise ValueError(f"La columna '{col}' contiene porcentajes mayores a 100.")

    if "pct_area_sensible" in df.columns:
        sens = pd.to_numeric(df["pct_area_sensible"], errors="coerce")
        if (sens.dropna() < 0).any():
            raise ValueError("La columna 'pct_area_sensible' contiene valores negativos inválidos.")
        if (sens.dropna() > 100.0 + 1e-6).any():
            raise ValueError("La columna 'pct_area_sensible' contiene porcentajes mayores a 100.")


def _uses_sensitive_coverage(metadata: ReportMetadata | None, df: pd.DataFrame) -> bool:
    if metadata is not None and metadata.criterio_cobertura:
        if "sensib" in metadata.criterio_cobertura.lower():
            return True
    return "pct_area_sensible" in df.columns


def _coverage_legend_label(metadata: ReportMetadata | None, df: pd.DataFrame) -> str:
    if _uses_sensitive_coverage(metadata, df):
        return "Cobertura radar sensible <50 %"
    return "Cobertura radar baja (<50 %)"


def _coverage_note_text(metadata: ReportMetadata | None, df: pd.DataFrame) -> str:
    if _uses_sensitive_coverage(metadata, df):
        return (
            "(!) Cobertura radar sensible <50 % (máscara de exclusión GFM) "
            "→ cifras probablemente subestimadas."
        )
    return "(!) Cobertura radar observada <50 % → cifras probablemente subestimadas."


def load_emsr_layer(
    processed_dir: Path | str,
    prefix: str = "manabi_impacto",
) -> gpd.GeoDataFrame | None:
    """Carga la capa opcional ``inundacion_emsr`` (``D-011``) si existe en el GeoPackage."""
    gpkg_path = Path(processed_dir) / f"{prefix}_parroquias.gpkg"
    if not gpkg_path.exists():
        return None
    layers = {name for name, _ in pyogrio.list_layers(gpkg_path)}
    if GPKG_LAYER_EMSR not in layers:
        return None
    raw = gpd.read_file(gpkg_path, layer=GPKG_LAYER_EMSR)
    if raw.empty:
        return None
    return raw.to_crs(config.CRS_STORAGE)


def load_persistent_layer(
    processed_dir: Path | str,
    prefix: str = "manabi_impacto",
) -> gpd.GeoDataFrame | None:
    """Carga la capa opcional ``zonas_persistentes`` (``D-013``) si existe en el GeoPackage."""
    gpkg_path = Path(processed_dir) / f"{prefix}_parroquias.gpkg"
    if not gpkg_path.exists():
        return None
    layers = {name for name, _ in pyogrio.list_layers(gpkg_path)}
    if GPKG_LAYER_PERSISTENTES not in layers:
        return None
    raw = gpd.read_file(gpkg_path, layer=GPKG_LAYER_PERSISTENTES)
    if raw.empty:
        return None
    return raw.to_crs(config.CRS_STORAGE)


def load_recurrence_table(
    processed_dir: Path | str,
    prov: str = "manabi",
) -> pd.DataFrame | None:
    """Carga ``<prov>_recurrencia_parroquias.csv`` (``D-004``) si existe y no está vacío."""
    csv_path = Path(processed_dir) / f"{prov}_recurrencia_parroquias.csv"
    if not csv_path.exists():
        return None
    df = pd.read_csv(csv_path, dtype={"parroquia_codigo": str, "canton_codigo": str})
    if df.empty:
        return None
    return df


def _clip_layer_for_card(
    layer_gdf: gpd.GeoDataFrame | None,
    canton_union: Any,
) -> gpd.GeoDataFrame | None:
    """Pre-filtra por índice espacial y recorta una capa al contorno cantonal en ``CRS_METRIC``."""
    if layer_gdf is None or layer_gdf.empty:
        return None
    crs_str = str(layer_gdf.crs) if layer_gdf.crs is not None else ""
    layer_m = layer_gdf if crs_str == config.CRS_METRIC else layer_gdf.to_crs(config.CRS_METRIC)
    hits = layer_m.sindex.query(canton_union, predicate="intersects")
    if len(hits) == 0:
        return None
    clipped = layer_m.iloc[hits].clip(canton_union)
    clipped = clipped.loc[clipped.geometry.notna() & ~clipped.geometry.is_empty]
    return clipped if not clipped.empty else None


def _build_canton_recurrence_note(
    canton_gdf: gpd.GeoDataFrame,
    recurrence_df: pd.DataFrame | None,
) -> str | None:
    """Resume en 1–2 líneas la recurrencia ``D-004`` de las parroquias del cantón."""
    if recurrence_df is None or recurrence_df.empty or "parroquia_codigo" not in recurrence_df.columns:
        return None
    codes = set(canton_gdf["parroquia_codigo"].astype(str))
    sub = recurrence_df.loc[recurrence_df["parroquia_codigo"].astype(str).isin(codes)].copy()
    if sub.empty:
        return None
    rec_km2 = float(pd.to_numeric(sub.get("area_recurrente_km2", 0.0), errors="coerce").fillna(0.0).sum())
    pers_km2 = float(pd.to_numeric(sub.get("area_persistente_km2", 0.0), errors="coerce").fillna(0.0).sum())
    pop_rec = float(pd.to_numeric(sub.get("poblacion_zona_recurrente", 0.0), errors="coerce").fillna(0.0).sum())
    if rec_km2 <= 0.0 and pers_km2 <= 0.0:
        return (
            "Zonas que se inundan una y otra vez (agua en 2 o más pasadas): 0,0 km² — "
            "no se detectaron zonas recurrentes ni con agua casi permanente."
        )
    parts = [f"Se inunda una y otra vez (agua en 2 o más pasadas): {_fmt_num(rec_km2, 1)} km²"]
    if pop_rec >= 1.0:
        parts[-1] += f" (~{_fmt_int(pop_rec)} hab.)"
    if pers_km2 > 0.0:
        parts.append(f"Agua casi permanente, no contada: {_fmt_num(pers_km2, 1)} km²")
    sub["_rec"] = pd.to_numeric(sub.get("area_recurrente_km2", 0.0), errors="coerce").fillna(0.0)
    top = sub.loc[sub["_rec"] > 0.05].sort_values("_rec", ascending=False).head(3)
    if not top.empty:
        top_txt = ", ".join(
            f"{_short_label(str(r['parroquia']), 16, drop_parens=True)} ({_fmt_num(r['_rec'], 1)})"
            for _, r in top.iterrows()
        )
        parts.append(f"Principales (km²): {top_txt}")
    return " · ".join(parts) + "."


def load_impact_package(
    processed_dir: Path | str,
    prefix: str = "manabi_impacto",
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame | None, ReportMetadata]:
    """Carga ``parroquias``, ``inundacion_max`` (si existe) y metadatos JSON (``D-009``)."""
    base = Path(processed_dir)
    gpkg_path = base / f"{prefix}_parroquias.gpkg"
    meta_path = base / f"{prefix}_meta.json"
    if not gpkg_path.exists():
        raise FileNotFoundError(gpkg_path)
    if not meta_path.exists():
        raise FileNotFoundError(meta_path)

    layers = {name for name, _ in pyogrio.list_layers(gpkg_path)}
    if GPKG_LAYER_PARROQUIAS not in layers:
        raise ValueError(
            f"{gpkg_path.name} no contiene la capa '{GPKG_LAYER_PARROQUIAS}'."
        )
    parroquias = gpd.read_file(gpkg_path, layer=GPKG_LAYER_PARROQUIAS).to_crs(
        config.CRS_STORAGE
    )
    validate_impact_table(parroquias)

    flood_gdf: gpd.GeoDataFrame | None = None
    if GPKG_LAYER_FLOOD in layers:
        raw_flood = gpd.read_file(gpkg_path, layer=GPKG_LAYER_FLOOD)
        if not raw_flood.empty:
            flood_gdf = raw_flood.to_crs(config.CRS_STORAGE)

    metadata = ReportMetadata.from_json(meta_path)
    return parroquias, flood_gdf, metadata


def summarize_by_canton(impact_df: pd.DataFrame) -> pd.DataFrame:
    """Agrega métricas por cantón recalculando porcentajes sobre totales cantonales."""
    validate_impact_table(impact_df)
    df = impact_df.copy()
    df["cobertura_baja"] = df["cobertura_baja"].astype(bool)
    has_sens = "pct_area_sensible" in df.columns
    df["_obs_area_km2"] = df["area_km2"].astype(float) * (
        df["pct_area_observada"].astype(float).fillna(0.0) / 100.0
    )
    if has_sens:
        df["_sens_area_km2"] = df["area_km2"].astype(float) * (
            df["pct_area_sensible"].astype(float).fillna(0.0) / 100.0
        )

    agg_dict: dict[str, Any] = {col: (col, "sum") for col in SUM_COLUMNS}
    agg_dict.update(
        {
            "n_parroquias": ("parroquia_codigo", "nunique"),
            "n_parroquias_cobertura_baja": ("cobertura_baja", "sum"),
            "_obs_area_km2": ("_obs_area_km2", "sum"),
            "n_observaciones_prom": ("n_observaciones", "mean"),
        }
    )
    if has_sens:
        agg_dict["_sens_area_km2"] = ("_sens_area_km2", "sum")

    grouped = (
        df.groupby(["canton_codigo", "canton", "provincia_codigo", "provincia"], as_index=False)
        .agg(**agg_dict)
    )

    grouped["pct_inundada"] = [
        _safe_pct(a, t) for a, t in zip(grouped["area_inundada_km2"], grouped["area_km2"])
    ]
    grouped["pct_poblacion_expuesta"] = [
        _safe_pct(p, t) for p, t in zip(grouped["poblacion_expuesta"], grouped["poblacion_total"])
    ]
    grouped["pct_area_observada"] = [
        _safe_pct(o, t) for o, t in zip(grouped["_obs_area_km2"], grouped["area_km2"])
    ]
    if has_sens:
        grouped["pct_area_sensible"] = [
            _safe_pct(s, t) for s, t in zip(grouped["_sens_area_km2"], grouped["area_km2"])
        ]
        grouped["cobertura_baja"] = grouped["pct_area_sensible"] < 50.0
        grouped = grouped.drop(columns=["_obs_area_km2", "_sens_area_km2"])
    else:
        grouped["cobertura_baja"] = grouped["pct_area_observada"] < 50.0
        grouped = grouped.drop(columns=["_obs_area_km2"])

    for col in ("escuelas_total", "escuelas_expuestas", "salud_total", "salud_expuestos"):
        grouped[col] = grouped[col].round().astype(int)

    ordered_cols = [
        "canton_codigo",
        "canton",
        "provincia_codigo",
        "provincia",
        "n_parroquias",
        "n_parroquias_cobertura_baja",
        "area_km2",
        "area_inundada_km2",
        "pct_inundada",
        "pct_area_observada",
        *(["pct_area_sensible"] if has_sens else []),
        "n_observaciones_prom",
        "cobertura_baja",
        "poblacion_total",
        "poblacion_expuesta",
        "pct_poblacion_expuesta",
        "escuelas_total",
        "escuelas_expuestas",
        "salud_total",
        "salud_expuestos",
        "vias_total_km",
        "vias_expuestas_km",
        "cultivos_total_ha",
        "cultivos_expuestos_ha",
    ]
    return (
        grouped[ordered_cols]
        .sort_values(["poblacion_expuesta", "area_inundada_km2", "canton"], ascending=[False, False, True])
        .reset_index(drop=True)
    )


def _format_sources_line(metadata: ReportMetadata) -> str:
    parts = [f"Inundación: {metadata.fuente_inundacion}"]
    if metadata.n_escenas > 0:
        parts[-1] += f" ({metadata.n_escenas} escenas)"
    labels = {
        "poblacion": "Población",
        "osm": "Infraestructura OSM",
        "cultivos": "Cultivos",
    }
    for key, val in metadata.fuentes_exposicion.items():
        parts.append(f"{labels.get(key, key.capitalize())}: {val}")
    return " · ".join(parts)


def _build_summary_markdown(
    parroquias_df: pd.DataFrame,
    cantones_df: pd.DataFrame,
    metadata: ReportMetadata,
) -> str:
    total_area = float(cantones_df["area_km2"].sum())
    total_flood = float(cantones_df["area_inundada_km2"].sum())
    total_pop = float(cantones_df["poblacion_total"].sum())
    total_pop_exp = float(cantones_df["poblacion_expuesta"].sum())
    total_esc = int(cantones_df["escuelas_total"].sum())
    total_esc_exp = int(cantones_df["escuelas_expuestas"].sum())
    total_sal = int(cantones_df["salud_total"].sum())
    total_sal_exp = int(cantones_df["salud_expuestos"].sum())
    total_vias = float(cantones_df["vias_total_km"].sum())
    total_vias_exp = float(cantones_df["vias_expuestas_km"].sum())
    total_cult = float(cantones_df["cultivos_total_ha"].sum())
    total_cult_exp = float(cantones_df["cultivos_expuestos_ha"].sum())
    n_low_cov = int(parroquias_df["cobertura_baja"].astype(bool).sum())

    lines: list[str] = [
        f"# Resumen de impacto por inundación — {metadata.provincia}",
        "",
        f"> **{metadata.aviso}** {OFFICIAL_SOURCE_NOTE}",
        "",
    ]
    if metadata.sintetico:
        lines.extend(
            [
                "> **DATOS DE PRUEBA (sintéticos):** este documento no representa una "
                "estimación real ni debe publicarse.",
                "",
            ]
        )

    lines.extend(
        [
            f"- **Periodo analizado:** {metadata.fecha_inicio} → {metadata.fecha_corte}",
            f"- **Generado el:** {metadata.generado_el}",
            f"- **Fuentes:** {_format_sources_line(metadata)}",
            f"- **Metodología:** {metadata.metodologia}",
            *([f"- **Alcance:** {metadata.etiqueta_alcance}"] if metadata.etiqueta_alcance else []),
            *(
                [
                    f"- **Zonas persistentes (arrozales/humedales):** {metadata.criterio_persistentes}"
                    + (
                        f" ({_fmt_num(metadata.zonas_persistentes_excluidas_km2, 2)} km² excluidos)"
                        if metadata.zonas_persistentes_excluidas_km2 is not None
                        else ""
                    )
                ]
                if metadata.criterio_persistentes
                else []
            ),
            *([f"- **Cobertura:** {metadata.nota_cobertura}"] if metadata.nota_cobertura else []),
            "",
            "## Totales provinciales",
            "",
            "| Indicador | Total | Expuesto / inundado | % |",
            "|---|---:|---:|---:|",
            f"| Superficie (km²) | {_fmt_num(total_area)} | {_fmt_num(total_flood)} | {_fmt_pct(_safe_pct(total_flood, total_area))} |",
            f"| Población estimada | {_fmt_int(total_pop)} | {_fmt_int(total_pop_exp)} | {_fmt_pct(_safe_pct(total_pop_exp, total_pop))} |",
            f"| Escuelas (OSM) | {_fmt_int(total_esc)} | {_fmt_int(total_esc_exp)} | {_fmt_pct(_safe_pct(total_esc_exp, total_esc))} |",
            f"| Centros de salud (OSM) | {_fmt_int(total_sal)} | {_fmt_int(total_sal_exp)} | {_fmt_pct(_safe_pct(total_sal_exp, total_sal))} |",
            f"| Vías (km, OSM) | {_fmt_num(total_vias)} | {_fmt_num(total_vias_exp)} | {_fmt_pct(_safe_pct(total_vias_exp, total_vias))} |",
            f"| Cultivos anuales (ha, WorldCover clase 40) | {_fmt_num(total_cult)} | {_fmt_num(total_cult_exp)} | {_fmt_pct(_safe_pct(total_cult_exp, total_cult))} |",
            "",
            f"Parroquias analizadas: **{len(parroquias_df)}** · "
            f"Cantones: **{len(cantones_df)}** · "
            f"{'Parroquias con cobertura radar sensible baja (<50 %)' if _uses_sensitive_coverage(metadata, parroquias_df) else 'Parroquias con cobertura radar baja (<50 %)'}: **{n_low_cov}**.",
            "",
            "## Resumen por cantón",
            "",
            "| Cantón | Parroquias | Área inundada (km²) | % inundado | Población expuesta | Escuelas exp. | Salud exp. | Vías exp. (km) | Cultivos exp. (ha) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )

    for _, row in cantones_df.iterrows():
        marca = " (!)" if bool(row["cobertura_baja"]) else ""
        lines.append(
            f"| {row['canton']}{marca} | {int(row['n_parroquias'])} | "
            f"{_fmt_num(row['area_inundada_km2'])} | {_fmt_pct(row['pct_inundada'])} | "
            f"{_fmt_int(row['poblacion_expuesta'])} | {int(row['escuelas_expuestas'])} | "
            f"{int(row['salud_expuestos'])} | {_fmt_num(row['vias_expuestas_km'])} | "
            f"{_fmt_num(row['cultivos_expuestos_ha'])} |"
        )

    if n_low_cov > 0:
        lines.extend(
            [
                "",
                f"Nota: {_coverage_note_text(metadata, parroquias_df)}",
            ]
        )

    if metadata.nota_validacion:
        lines.extend(["", "## Nota de validación", "", metadata.nota_validacion])

    lines.extend(["", "## Limitaciones conocidas", ""])
    for item in metadata.limitaciones:
        lines.append(f"- {item}")

    lines.append("")
    return "\n".join(lines)


def export_summary_tables(
    impact_df: pd.DataFrame,
    output_dir: Path | str,
    metadata: ReportMetadata,
    *,
    allow_synthetic: bool = False,
    meta_filename: str = "manabi_impacto_meta.json",
) -> dict[str, Path]:
    """Exporta tablas resumen y metadatos JSON (``output_dir="docs/data"`` alimenta la web).

    Escribe ``resumen_parroquias.csv``, ``resumen_cantones.csv``, ``resumen_<provincia>.md``
    y el archivo de metadatos ``meta_filename`` (por defecto ``manabi_impacto_meta.json``).
    """
    _check_synthetic_guard(metadata, allow_synthetic=allow_synthetic)
    validate_impact_table(impact_df)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    parroquias_clean = (
        pd.DataFrame(impact_df.drop(columns=["geometry"], errors="ignore"))
        .sort_values(["poblacion_expuesta", "area_inundada_km2", "parroquia"], ascending=[False, False, True])
        .reset_index(drop=True)
    )
    cantones_df = summarize_by_canton(impact_df)

    parroquias_csv = out_dir / "resumen_parroquias.csv"
    cantones_csv = out_dir / "resumen_cantones.csv"
    slug = metadata.provincia.lower().replace("í", "i").replace("á", "a").replace("é", "e").replace("ó", "o").replace("ú", "u").replace(" ", "_")
    summary_md = out_dir / f"resumen_{slug}.md"
    meta_json = out_dir / meta_filename

    parroquias_clean.to_csv(parroquias_csv, index=False, encoding="utf-8")
    cantones_df.to_csv(cantones_csv, index=False, encoding="utf-8")
    summary_md.write_text(
        _build_summary_markdown(parroquias_clean, cantones_df, metadata),
        encoding="utf-8",
    )
    meta_json.write_text(
        json.dumps(metadata.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "parroquias_csv": parroquias_csv,
        "cantones_csv": cantones_csv,
        "resumen_md": summary_md,
        "meta_json": meta_json,
    }


def _short_label(text: str, max_len: int = 20, *, drop_parens: bool = False) -> str:
    clean = str(text).strip()
    if drop_parens:
        clean = re.sub(r"\s*\([^)]*\)", "", clean).strip()
    return clean if len(clean) <= max_len else clean[: max_len - 1] + "…"


def _spread_label_positions(
    points: list[tuple[float, float]],
    widths: list[float],
    *,
    min_dy: float,
    bounds: tuple[float, float, float, float],
    max_iter: int = 30,
) -> list[tuple[float, float]]:
    """Separa verticalmente etiquetas cercanas para evitar solapamientos en el mapa."""
    n = len(points)
    if n < 2:
        return list(points)
    x_min, y_min, x_max, y_max = bounds
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]

    for _ in range(max_iter):
        moved = False
        for i in range(n):
            for j in range(i + 1, n):
                min_dx = 0.5 * (widths[i] + widths[j])
                dx = xs[j] - xs[i]
                dy = ys[j] - ys[i]
                if abs(dx) < min_dx and abs(dy) < min_dy:
                    overlap_y = min_dy - abs(dy)
                    step = 0.55 * overlap_y
                    if dy >= 0:
                        ys[i] -= step
                        ys[j] += step
                    else:
                        ys[i] += step
                        ys[j] -= step
                    moved = True
        for i in range(n):
            half_w = min(0.5 * widths[i], 0.45 * (x_max - x_min))
            xs[i] = min(max(xs[i], x_min + half_w), x_max - half_w)
            half_h = min(0.5 * min_dy, 0.45 * (y_max - y_min))
            ys[i] = min(max(ys[i], y_min + half_h), y_max - half_h)
        if not moved:
            break
    return list(zip(xs, ys))


def _slugify(name: str) -> str:
    table = str.maketrans("áéíóúÁÉÍÓÚñÑ ", "aeiouAEIOUnN_")
    cleaned = "".join(ch for ch in name.translate(table).lower() if ch.isalnum() or ch == "_")
    return cleaned.strip("_")


def render_canton_card(*args: Any, **kwargs: Any) -> Path:
    """Genera una ficha de 1 página (PNG o PDF) para un cantón según ``D-009``.

    Usa la identidad visual ``D-015`` (Atkinson Hyperlegible en el texto, Fraunces en títulos).
    """
    with plt.rc_context({"font.family": [BODY_FONT, "DejaVu Sans"], "pdf.fonttype": 42}):
        return _render_canton_card(*args, **kwargs)


def _render_canton_card(
    canton_name: str,
    impact_gdf: gpd.GeoDataFrame,
    metadata: ReportMetadata,
    out_path: Path | str,
    *,
    flood_gdf: gpd.GeoDataFrame | None = None,
    emsr_gdf: gpd.GeoDataFrame | None = None,
    persistent_gdf: gpd.GeoDataFrame | None = None,
    recurrence_df: pd.DataFrame | None = None,
    dpi: int = 200,
    allow_synthetic: bool = False,
) -> Path:
    """Genera una ficha de 1 página (PNG o PDF) para un cantón según ``D-009``."""
    _check_synthetic_guard(metadata, allow_synthetic=allow_synthetic)
    validate_impact_table(impact_gdf)
    if impact_gdf.crs is None:
        raise ValueError("impact_gdf no tiene CRS definido.")

    mask = impact_gdf["canton"].astype(str).str.casefold() == canton_name.strip().casefold()
    canton_gdf = impact_gdf.loc[mask].copy()
    if canton_gdf.empty:
        raise ValueError(f"Cantón no encontrado en impact_gdf: {canton_name!r}")

    canton_label = str(canton_gdf["canton"].iloc[0])
    canton_gdf = canton_gdf.to_crs(config.CRS_METRIC)
    canton_gdf["cobertura_baja"] = canton_gdf["cobertura_baja"].astype(bool)
    canton_summary = summarize_by_canton(canton_gdf.drop(columns=["geometry"])).iloc[0]
    has_low_cov = bool(canton_gdf["cobertura_baja"].any())
    rec_note = _build_canton_recurrence_note(canton_gdf, recurrence_df)

    # --- Preparar bloques del pie antes de la rejilla para altura dinámica (T-84) ---
    fig = plt.figure(figsize=(11.69, 8.27), dpi=dpi, facecolor="#FFFDF8")
    sources_line = textwrap.fill(
        f"Fuentes ({metadata.fecha_corte}): {_format_sources_line(metadata)}",
        width=int(208 / _BODY_WIDTH_FACTOR),
    )
    method_line = textwrap.fill(f"Metodología: {plain_text(metadata.metodologia)}", width=int(206 / _BODY_WIDTH_FACTOR))
    lim_text = textwrap.fill(
        "Limitaciones: " + " · ".join(plain_text(x) for x in metadata.limitaciones), width=int(208 / _BODY_WIDTH_FACTOR)
    )
    val_note = plain_text(metadata.nota_validacion) or "Validación GFM vs. EMSR936 (Milagro) pendiente."
    cov_note = f" · {_coverage_note_text(metadata, canton_gdf)}" if has_low_cov else ""
    val_text = textwrap.fill(
        f"Validación: {val_note}{cov_note} · Generado: {metadata.generado_el} · Proyecto estudiantil independiente",
        width=int(212 / _BODY_WIDTH_FACTOR),
    )
    footer_blocks = [
        (sources_line, 5.25, "#4A3F37", "bold"),
        (method_line, 5.2, "#6B5D52", "normal"),
        (lim_text, 5.1, "#6B5D52", "normal"),
        (val_text, 4.95, "#8C7E70", "normal"),
    ]
    footer_top_pad = 0.008
    footer_bottom_pad = 0.011
    footer_block_gap = 0.0040
    footer_linespacing = 1.18
    # Alto real de cada bloque con la fuente en uso (evita que se monten al cambiar de tipografía)
    renderer = fig.canvas.get_renderer()
    fig_h_px = fig.get_figheight() * fig.dpi
    block_heights = []
    for block, fsize, _, fweight in footer_blocks:
        probe = fig.text(0, 0, block, fontsize=fsize, fontweight=fweight, linespacing=footer_linespacing)
        block_heights.append(probe.get_window_extent(renderer).height / fig_h_px)
        probe.remove()
    needed_footer_h = (
        footer_top_pad + footer_bottom_pad + sum(block_heights) + footer_block_gap * (len(footer_blocks) - 1)
    )
    footer_h = max(0.148, min(needed_footer_h, 0.24))

    # --- Rejilla A4 horizontal (11.69 x 8.27 in) ---
    gs = GridSpec(
        nrows=3,
        ncols=2,
        height_ratios=[0.88, 1.92, 1.98],
        width_ratios=[1.12, 1.05],
        left=0.04,
        right=0.965,
        top=0.84,
        bottom=footer_h + 0.022,
        hspace=0.33,
        wspace=0.26,
    )

    # --- Cabecera ---
    header_color = "#123F4A"
    accent_color = "#1F6F8B"
    fig.patches.append(
        mpatches.Rectangle(
            (0.0, 0.905), 1.0, 0.095, transform=fig.transFigure, facecolor=header_color, edgecolor="none", zorder=1
        )
    )
    fig.text(
        0.045,
        0.962,
        f"Cantón {canton_label} — {metadata.provincia}",
        color="#FFFDF8",
        fontsize=19,
        fontweight="semibold",
        fontfamily=TITLE_FONT,
        va="center",
    )
    n_parr_c = int(canton_summary["n_parroquias"])
    parr_word = "parroquia" if n_parr_c == 1 else "parroquias"
    scope_suffix = f"   ·   {plain_text(metadata.etiqueta_alcance)}" if metadata.etiqueta_alcance else ""
    fig.text(
        0.045,
        0.928,
        f"Periodo: {metadata.fecha_inicio} → {metadata.fecha_corte}   ·   "
        f"{n_parr_c} {parr_word}{scope_suffix}",
        color="#D9CDB8",
        fontsize=8.6,
        va="center",
    )

    # Banda de aviso obligatorio
    banner_bg = "#F6DEDA" if metadata.sintetico else "#FCEBC0"
    banner_fg = "#7A231B" if metadata.sintetico else "#6E4206"
    banner_text = metadata.aviso
    if metadata.sintetico:
        banner_text += "  |  DATOS DE PRUEBA (SINTÉTICOS) — NO PUBLICABLE"
    else:
        banner_text += f"  |  {OFFICIAL_SOURCE_NOTE}"
    fig.patches.append(
        mpatches.Rectangle(
            (0.0, 0.862), 1.0, 0.043, transform=fig.transFigure, facecolor=banner_bg, edgecolor="none", zorder=1
        )
    )
    fig.text(
        0.5,
        0.8835,
        banner_text,
        color=banner_fg,
        fontsize=9.0,
        fontweight="bold",
        ha="center",
        va="center",
    )

    # --- Fila 1 (completa): Panel de KPIs ---
    ax_kpi = fig.add_subplot(gs[0, :])
    ax_kpi.set_axis_off()
    ax_kpi.set_xlim(0, 6)
    ax_kpi.set_ylim(0, 1)

    kpis = [
        (
            "ÁREA BAJO EL AGUA",
            f"{_fmt_num(canton_summary['area_inundada_km2'])} km²",
            f"{_fmt_pct(canton_summary['pct_inundada'])} del cantón",
            "#A8432B",
        ),
        (
            "PERSONAS EN LA ZONA",
            _fmt_int(canton_summary["poblacion_expuesta"]),
            f"{_fmt_pct(canton_summary['pct_poblacion_expuesta'])} de {_fmt_int(canton_summary['poblacion_total'])}",
            "#1F6F8B",
        ),
        (
            "ESCUELAS",
            f"{int(canton_summary['escuelas_expuestas'])}",
            f"de {int(canton_summary['escuelas_total'])} registradas",
            "#3F6B4E",
        ),
        (
            "CENTROS DE SALUD",
            f"{int(canton_summary['salud_expuestos'])}",
            f"de {int(canton_summary['salud_total'])} registrados",
            "#C98A1B",
        ),
        (
            "VÍAS CON AGUA",
            f"{_fmt_num(canton_summary['vias_expuestas_km'])} km",
            f"de {_fmt_num(canton_summary['vias_total_km'])} km (OSM)",
            "#123F4A",
        ),
        (
            "CULTIVOS ANUALES",
            f"{_fmt_num(canton_summary['cultivos_expuestos_ha'])} ha",
            f"de {_fmt_num(canton_summary['cultivos_total_ha'])} ha (WorldCover c. 40)",
            "#8A9A2B",
        ),
    ]

    for i, (label, big, sub, color) in enumerate(kpis):
        x0 = i + 0.035
        width = 0.93
        card = mpatches.FancyBboxPatch(
            (x0, 0.10),
            width,
            0.80,
            boxstyle="round,pad=0.0,rounding_size=0.04",
            facecolor="#F7F0E3",
            edgecolor="#E3D5BF",
            linewidth=1.0,
        )
        ax_kpi.add_patch(card)
        stripe = mpatches.Rectangle((x0, 0.85), width, 0.055, facecolor=color, edgecolor="none")
        ax_kpi.add_patch(stripe)
        ax_kpi.text(x0 + width / 2, 0.71, label, fontsize=6.8, fontweight="bold", color="#6B5D52", ha="center", va="center")
        ax_kpi.text(x0 + width / 2, 0.45, big, fontsize=14, fontweight="semibold", color="#2A2320", ha="center", va="center", fontfamily=TITLE_FONT)
        ax_kpi.text(x0 + width / 2, 0.22, sub, fontsize=6.4, color="#8C7E70", ha="center", va="center")

    # --- Mapa del cantón (columna izquierda, filas 1 y 2) ---
    ax_map = fig.add_subplot(gs[1:, 0])
    ax_map.set_facecolor("#FFFDF8")

    pct_vals = canton_gdf["pct_inundada"].astype(float).fillna(0.0)
    vmax = max(float(pct_vals.max()), 5.0)
    norm = mcolors.Normalize(vmin=0.0, vmax=vmax)
    # Escala neutra recortada (sin llegar a negro) para distinguir bordes, etiquetas e inundación azul
    cmap = mcolors.LinearSegmentedColormap.from_list("arena", ["#F7F0E3", "#C9B99F", "#8C7E70"])

    canton_gdf.plot(
        ax=ax_map,
        column="pct_inundada",
        cmap=cmap,
        norm=norm,
        edgecolor="#6B5D52",
        linewidth=0.75,
        missing_kwds={"color": "#E3D5BF", "edgecolor": "#8C7E70", "label": "Sin dato"},
        zorder=2,
    )

    uses_sens = _uses_sensitive_coverage(metadata, canton_gdf)
    if has_low_cov:
        low_gdf = canton_gdf.loc[canton_gdf["cobertura_baja"]]
        low_gdf.plot(
            ax=ax_map,
            facecolor="none",
            edgecolor="#C98A1B" if uses_sens else "#9A5B12",
            linewidth=0.55 if uses_sens else 1.1,
            alpha=0.48 if uses_sens else 1.0,
            hatch="//" if uses_sens else "///",
            zorder=3,
        )

    # Recorte de capas opcionales al cantón (pre-filtradas por índice espacial)
    canton_union = canton_gdf.geometry.union_all()
    persistent_clip = _clip_layer_for_card(persistent_gdf, canton_union)
    has_persistent_in_canton = persistent_clip is not None
    if has_persistent_in_canton:
        persistent_clip.plot(
            ax=ax_map,
            facecolor="#8A9A2B",
            edgecolor="#5A6619",
            linewidth=0.45,
            alpha=0.50,
            hatch="\\\\",
            zorder=3.6,
        )

    flood_clip = _clip_layer_for_card(flood_gdf, canton_union)
    if flood_clip is not None:
        flood_clip.plot(
            ax=ax_map,
            facecolor="#1F6F8B",
            edgecolor="#0E3D4D",
            linewidth=0.65,
            alpha=0.72,
            zorder=4,
        )

    emsr_clip = _clip_layer_for_card(emsr_gdf, canton_union)
    has_emsr_in_canton = emsr_clip is not None
    if has_emsr_in_canton:
        emsr_clip.plot(
            ax=ax_map,
            facecolor="#B83227",
            edgecolor="#6E1D17",
            linewidth=0.85,
            alpha=0.82,
            zorder=4.5,
        )

    # Márgenes limpios
    minx, miny, maxx, maxy = canton_gdf.total_bounds
    dx = max((maxx - minx) * 0.08, 500.0)
    dy = max((maxy - miny) * 0.08, 500.0)
    ax_map.set_xlim(minx - dx, maxx + dx)
    ax_map.set_ylim(miny - dy, maxy + dy)
    ax_map.set_xlabel("")
    ax_map.set_ylabel("")
    ax_map.set_xticks([])
    ax_map.set_yticks([])
    for spine in ax_map.spines.values():
        spine.set_edgecolor("#D9CDB8")
        spine.set_linewidth(0.8)

    # Etiquetas para hasta 10 parroquias más relevantes (por área o inundación)
    label_candidates = canton_gdf.sort_values(
        ["pct_inundada", "area_km2"], ascending=[False, False]
    ).head(10)
    data_w_lbl = (maxx + dx) - (minx - dx)
    data_h_lbl = (maxy + dy) - (miny - dy)
    raw_pts: list[tuple[float, float]] = []
    label_texts: list[str] = []
    label_widths: list[float] = []
    label_rows = list(label_candidates.iterrows())
    for _, row in label_rows:
        pt = row.geometry.representative_point()
        suffix = " (!)" if bool(row["cobertura_baja"]) else ""
        base_name = _short_label(str(row["parroquia"]), max_len=15, drop_parens=True)
        txt = f"{base_name}{suffix}"
        raw_pts.append((float(pt.x), float(pt.y)))
        label_texts.append(txt)
        label_widths.append(max(len(txt) * data_w_lbl * 0.019, data_w_lbl * 0.16))

    placed_pts = _spread_label_positions(
        raw_pts,
        label_widths,
        min_dy=data_h_lbl * 0.058,
        bounds=(minx - dx * 0.85, miny - dy * 0.85, maxx + dx * 0.85, maxy + dy * 0.85),
    )

    for (_, row), (lx, ly), txt in zip(label_rows, placed_pts, label_texts):
        text_color = "#FFFDF8" if (row["pct_inundada"] > vmax * 0.65) else "#2A2320"
        ax_map.text(
            lx,
            ly,
            txt,
            fontsize=6.2,
            fontweight="bold" if row["pct_inundada"] > 0 else "normal",
            color=text_color,
            ha="center",
            va="center",
            zorder=5,
            bbox={
                "boxstyle": "round,pad=0.14",
                "facecolor": "#2A2320" if text_color == "#FFFDF8" else "#FFFDF8",
                "alpha": 0.45 if text_color == "#FFFDF8" else 0.72,
                "edgecolor": "none",
            },
        )

    legend_handles = []
    if flood_gdf is not None and not flood_gdf.empty:
        legend_handles.append(
            mpatches.Patch(facecolor="#1F6F8B", edgecolor="#0E3D4D", alpha=0.72, label="Agua vista por radar (máx.)")
        )
    if has_emsr_in_canton:
        legend_handles.append(
            mpatches.Patch(facecolor="#B83227", edgecolor="#6E1D17", alpha=0.82, label="EMSR complementario")
        )
    if has_persistent_in_canton:
        legend_handles.append(
            mpatches.Patch(
                facecolor="#8A9A2B",
                edgecolor="#5A6619",
                alpha=0.55,
                hatch="\\\\",
                label="Agua casi permanente (posible arrozal/humedal), no se cuenta",
            )
        )
    if has_low_cov:
        legend_handles.append(
            mpatches.Patch(
                facecolor="none",
                edgecolor="#C98A1B" if uses_sens else "#9A5B12",
                hatch="//" if uses_sens else "///",
                label=_coverage_legend_label(metadata, canton_gdf),
            )
        )

    # Anclar el mapa arriba respetando la relación de aspecto del cantón (T-50)
    slot = gs[1:, 0].get_position(fig)
    fig_w, fig_h = fig.get_size_inches()
    fig.text(
        slot.x0,
        slot.y1 + 8.0 / (fig_h * 72.0),
        "Porcentaje de área inundada por parroquia",
        fontsize=11,
        fontweight="semibold",
        fontfamily=TITLE_FONT,
        color="#2A2320",
        va="bottom",
        ha="left",
    )

    leg_gap = 0.008
    use_two_rows = len(legend_handles) >= 3
    leg_h = (0.052 if use_two_rows else 0.029) if legend_handles else 0.0
    cbar_gap = 0.030
    cbar_h = 0.019
    cbar_bottom_pad = 0.016
    below_h = (leg_gap + leg_h if legend_handles else 0.0) + cbar_gap + cbar_h + cbar_bottom_pad

    data_w = (maxx + dx) - (minx - dx)
    data_h = (maxy + dy) - (miny - dy)
    data_aspect = (data_w / data_h) if data_h > 0 else 1.0

    avail_w_in = slot.width * fig_w
    avail_h_in = max((slot.height - below_h) * fig_h, 0.5)
    if data_aspect >= avail_w_in / avail_h_in:
        map_w_in = avail_w_in
        map_h_in = avail_w_in / data_aspect
    else:
        map_h_in = avail_h_in
        map_w_in = avail_h_in * data_aspect

    map_w = map_w_in / fig_w
    map_h = map_h_in / fig_h
    map_x0 = slot.x0 + (slot.width - map_w) / 2.0
    map_y0 = slot.y1 - map_h
    ax_map.set_position([map_x0, map_y0, map_w, map_h])
    ax_map.set_anchor("N")

    if legend_handles:
        fig.legend(
            handles=legend_handles,
            loc="upper center",
            bbox_to_anchor=(slot.x0 + slot.width / 2.0, map_y0 - leg_gap),
            bbox_transform=fig.transFigure,
            ncol=2 if use_two_rows else len(legend_handles),
            fontsize=6.0 if use_two_rows else 6.2,
            frameon=True,
            framealpha=0.95,
            edgecolor="#D9CDB8",
            columnspacing=0.9,
            handlelength=1.35,
            borderpad=0.42,
        )

    # Barra de colores horizontal inmediatamente debajo de la leyenda (o del mapa)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar_y0 = map_y0 - (leg_gap + leg_h if legend_handles else 0.0) - cbar_gap - cbar_h
    cax = fig.add_axes([slot.x0, cbar_y0, slot.width, cbar_h])
    cbar = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cbar.ax.xaxis.set_label_position("top")
    cbar.set_label("% de área inundada (escala cantonal)", fontsize=7.2, color="#4A3F37", labelpad=3)
    cbar.ax.tick_params(labelsize=6.9, colors="#4A3F37")

    # --- Gráfico de barras horizontal (arriba derecha): población expuesta ---
    ax_bar = fig.add_subplot(gs[1, 1])
    top_parr = canton_gdf.sort_values(
        ["poblacion_expuesta", "area_inundada_km2", "parroquia"], ascending=[False, False, True]
    ).head(8)
    top_plot = top_parr.iloc[::-1]
    labels_bar = [
        f"{_short_label(str(r['parroquia']), 18, drop_parens=True)}{' (!)' if r['cobertura_baja'] else ''}"
        for _, r in top_plot.iterrows()
    ]
    vals_bar = top_plot["poblacion_expuesta"].astype(float).fillna(0.0).to_numpy()
    bar_colors = ["#9A5B12" if bool(c) else accent_color for c in top_plot["cobertura_baja"]]

    y_pos = np.arange(len(top_plot))
    ax_bar.barh(y_pos, vals_bar, color=bar_colors, height=0.62, edgecolor="none")
    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels(labels_bar, fontsize=7.6, color="#2A2320")
    ax_bar.set_title(
        "Población estimada expuesta por parroquia",
        fontsize=10.0,
        fontweight="bold",
        color="#2A2320",
        pad=8,
        loc="left",
    )
    xmax = max(float(vals_bar.max()) * 1.24, 10.0)
    ax_bar.set_xlim(0, xmax)
    ax_bar.xaxis.grid(True, linestyle="--", alpha=0.45, color="#D9CDB8")
    ax_bar.set_axisbelow(True)
    ax_bar.tick_params(axis="x", labelsize=7.2, colors="#6B5D52")
    for spine in ("top", "right"):
        ax_bar.spines[spine].set_visible(False)
    ax_bar.spines["left"].set_color("#D9CDB8")
    ax_bar.spines["bottom"].set_color("#D9CDB8")

    for yi, v in zip(y_pos, vals_bar):
        ax_bar.text(
            v + xmax * 0.018,
            yi,
            _fmt_int(v),
            va="center",
            ha="left",
            fontsize=7.2,
            color="#2A2320",
            fontweight="bold",
        )

    # --- Tabla de parroquias (abajo derecha) ---
    ax_tbl = fig.add_subplot(gs[2, 1])
    ax_tbl.set_axis_off()
    ax_tbl.set_title(
        f"Detalle por parroquia ({min(len(top_parr), 8)} de {len(canton_gdf)}, ordenadas por impacto)",
        fontsize=9.2,
        fontweight="bold",
        color="#2A2320",
        pad=4,
        loc="left",
    )

    col_labels = ["Parroquia", "Inund. km² (%)", "Pob. exp.", "Esc./Sal.", "Vías km", "Cult. ha"]
    table_rows = []
    for _, row in top_parr.iterrows():
        suffix = " (!)" if bool(row["cobertura_baja"]) else ""
        base_name = _short_label(str(row["parroquia"]), 16, drop_parens=True)
        table_rows.append(
            [
                f"{base_name}{suffix}",
                f"{_fmt_num(row['area_inundada_km2'])} ({_fmt_pct(row['pct_inundada'])})",
                _fmt_int(row["poblacion_expuesta"]),
                f"{int(row['escuelas_expuestas'])} / {int(row['salud_expuestos'])}",
                _fmt_num(row["vias_expuestas_km"]),
                _fmt_num(row["cultivos_expuestos_ha"], 0),
            ]
        )

    table_bbox = [0.0, 0.20, 1.0, 0.74] if rec_note else [0.0, 0.0, 1.0, 0.94]
    table = ax_tbl.table(
        cellText=table_rows,
        colLabels=col_labels,
        colWidths=[0.27, 0.23, 0.13, 0.12, 0.12, 0.13],
        loc="upper center",
        bbox=table_bbox,
        cellLoc="center",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(6.6)

    for (r_idx, c_idx), cell in table.get_celld().items():
        cell.set_edgecolor("#E3D5BF")
        cell.set_linewidth(0.6)
        if r_idx == 0:
            cell.set_facecolor("#123F4A")
            cell.set_text_props(color="#FFFDF8", fontweight="bold", fontsize=6.6)
        else:
            row_bg = "#FFFDF8" if r_idx % 2 == 1 else "#F7F0E3"
            if bool(top_parr.iloc[r_idx - 1]["cobertura_baja"]):
                row_bg = "#FDF3DC"
            cell.set_facecolor(row_bg)
            cell.set_text_props(color="#2A2320")
            if c_idx == 0:
                cell._loc = "left"  # noqa: SLF001

    if rec_note:
        ax_tbl.add_patch(
            mpatches.FancyBboxPatch(
                (0.0, 0.0),
                1.0,
                0.165,
                boxstyle="round,pad=0.0,rounding_size=0.02",
                facecolor="#E2EDE3",
                edgecolor="#D9CDB8",
                linewidth=0.7,
                transform=ax_tbl.transAxes,
            )
        )
        ax_tbl.text(
            0.018,
            0.0825,
            textwrap.fill(rec_note, width=int(96 / _BODY_WIDTH_FACTOR)),
            fontsize=5.85,
            color="#4A3F37",
            va="center",
            ha="left",
            linespacing=1.22,
            transform=ax_tbl.transAxes,
        )

    # --- Marca de agua para borradores sintéticos ---
    if metadata.sintetico:
        fig.text(
            0.5,
            0.5,
            "DATOS DE PRUEBA",
            color="#B83227",
            fontsize=56,
            fontweight="bold",
            alpha=0.16,
            ha="center",
            va="center",
            rotation=28,
            zorder=20,
        )

    # --- Pie de página obligatorio (AGENTS.md §4.3) con altura dinámica (T-84) ---
    fig.patches.append(
        mpatches.Rectangle(
            (0.0, 0.0), 1.0, footer_h, transform=fig.transFigure, facecolor="#F7F0E3", edgecolor="#D9CDB8", linewidth=0.8
        )
    )
    y_cursor = footer_h - footer_top_pad
    for (block, fsize, fcolor, fweight), block_h in zip(footer_blocks, block_heights):
        fig.text(
            0.036,
            y_cursor,
            block,
            fontsize=fsize,
            color=fcolor,
            fontweight=fweight,
            va="top",
            linespacing=footer_linespacing,
        )
        y_cursor -= block_h + footer_block_gap

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    save_kwargs: dict[str, Any] = {"facecolor": fig.get_facecolor()}
    if out.suffix.lower() == ".png":
        save_kwargs["dpi"] = dpi
    fig.savefig(out, **save_kwargs)
    plt.close(fig)
    return out


def _prepare_card_layer(layer_gdf: gpd.GeoDataFrame | None) -> gpd.GeoDataFrame | None:
    """Reproyecta a ``CRS_METRIC`` y explota multipolígonos una sola vez para acelerar las fichas."""
    if layer_gdf is None or layer_gdf.empty:
        return None
    projected = layer_gdf.to_crs(config.CRS_METRIC).explode(index_parts=False, ignore_index=True)
    projected = projected.loc[projected.geometry.notna() & ~projected.geometry.is_empty].reset_index(drop=True)
    if projected.empty:
        return None
    _ = projected.sindex  # construir índice espacial una vez
    return projected


def generate_all_canton_cards(
    impact_gdf: gpd.GeoDataFrame,
    metadata: ReportMetadata,
    output_dir: Path | str,
    *,
    formats: tuple[str, ...] = ("png", "pdf"),
    cantons: list[str] | tuple[str, ...] | None = None,
    flood_gdf: gpd.GeoDataFrame | None = None,
    emsr_gdf: gpd.GeoDataFrame | None = None,
    persistent_gdf: gpd.GeoDataFrame | None = None,
    recurrence_df: pd.DataFrame | None = None,
    dpi: int = 200,
    allow_synthetic: bool = False,
) -> list[Path]:
    """Genera fichas cantonales en los formatos pedidos y devuelve las rutas creadas."""
    _check_synthetic_guard(metadata, allow_synthetic=allow_synthetic)
    validate_impact_table(impact_gdf)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    flood_m = _prepare_card_layer(flood_gdf)
    emsr_m = _prepare_card_layer(emsr_gdf)
    persistent_m = _prepare_card_layer(persistent_gdf)

    available = sorted(impact_gdf["canton"].astype(str).unique())
    targets = list(cantons) if cantons is not None else available

    generated: list[Path] = []
    for canton in targets:
        slug = _slugify(canton)
        for fmt in formats:
            ext = fmt.lstrip(".").lower()
            if ext not in ("png", "pdf"):
                raise ValueError(f"Formato no soportado: {fmt!r}. Usa 'png' o 'pdf'.")
            dest = out_dir / f"ficha_{slug}.{ext}"
            generated.append(
                render_canton_card(
                    canton,
                    impact_gdf,
                    metadata,
                    dest,
                    flood_gdf=flood_m,
                    emsr_gdf=emsr_m,
                    persistent_gdf=persistent_m,
                    recurrence_df=recurrence_df,
                    dpi=dpi,
                    allow_synthetic=allow_synthetic,
                )
            )
    return generated


def _round_coords(obj: Any, precision: int) -> Any:
    if isinstance(obj, float):
        return round(obj, precision)
    if isinstance(obj, list):
        return [_round_coords(item, precision) for item in obj]
    return obj


def _clean_json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        fval = float(value)
        return fval if math.isfinite(fval) else None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if pd.isna(value):
        return None
    return value


def _write_geojson_clean(
    gdf: gpd.GeoDataFrame,
    dest: Path,
    *,
    coord_precision: int = 5,
    prop_decimals: dict[str, int] | None = None,
) -> Path:
    raw = json.loads(gdf.to_json(drop_id=True))
    features: list[dict[str, Any]] = []
    for feat in raw.get("features", []):
        geom = feat.get("geometry")
        if geom is None:
            continue
        geom_clean = {
            "type": geom["type"],
            "coordinates": _round_coords(geom["coordinates"], coord_precision),
        }
        props: dict[str, Any] = {}
        for k, v in (feat.get("properties") or {}).items():
            cleaned = _clean_json_value(v)
            if cleaned is not None and isinstance(cleaned, float) and prop_decimals and k in prop_decimals:
                cleaned = round(cleaned, prop_decimals[k])
            props[k] = cleaned
        features.append({"type": "Feature", "properties": props, "geometry": geom_clean})

    payload = {"type": "FeatureCollection", "features": features}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )
    return dest


def _write_simplified_web_layer(
    gdf: gpd.GeoDataFrame,
    dest: Path,
    *,
    initial_tolerance: float,
    coord_precision: int,
    max_bytes: int,
    prop_decimals: dict[str, int] | None = None,
    drop_micro_polygons: bool = False,
) -> Path:
    """Simplifica y escribe una capa GeoJSON; si supera ``max_bytes``, escala tolerancia."""
    work = gdf.copy()
    if initial_tolerance > 0:
        work["geometry"] = work.geometry.simplify(initial_tolerance, preserve_topology=True)
        work = work.loc[~work.geometry.is_empty & work.geometry.notna()].copy()
    _write_geojson_clean(work, dest, coord_precision=coord_precision, prop_decimals=prop_decimals)
    if max_bytes <= 0 or dest.stat().st_size <= max_bytes:
        return dest

    for tol in (0.0005, 0.0008, 0.0012, 0.0018, 0.0025, 0.0035):
        if tol <= initial_tolerance:
            continue
        candidate = gdf.copy()
        if drop_micro_polygons:
            min_area_deg2 = (tol * 1.5) ** 2
            candidate = candidate.loc[candidate.geometry.area >= min_area_deg2].copy()
            if candidate.empty:
                candidate = gdf.copy()
        candidate["geometry"] = candidate.geometry.simplify(tol, preserve_topology=True)
        candidate = candidate.loc[~candidate.geometry.is_empty & candidate.geometry.notna()].copy()
        _write_geojson_clean(
            candidate,
            dest,
            coord_precision=min(coord_precision, 4),
            prop_decimals=prop_decimals,
        )
        if dest.stat().st_size <= max_bytes:
            return dest
    return dest


def export_web_geometries(
    parroquias_gdf: gpd.GeoDataFrame,
    output_dir: Path | str,
    *,
    flood_gdf: gpd.GeoDataFrame | None = None,
    emsr_gdf: gpd.GeoDataFrame | None = None,
    persistent_gdf: gpd.GeoDataFrame | None = None,
    prefix: str = "manabi",
    parish_tolerance: float = 0.001,
    flood_tolerance: float = 0.00025,
    persistent_tolerance: float = 0.00035,
    coord_precision: int = 5,
    max_bytes: int = 2_800_000,
) -> dict[str, Path]:
    """Exporta capas GeoJSON livianas (``< 3 MB``) en ``EPSG:4326`` para el mapa web.

    - ``{prefix}_parroquias_web.geojson``: parroquias con métricas ``D-009``/``D-011``.
    - ``{prefix}_inundacion_gfm_web.geojson``: extensión GFM sin solapar con ``emsr_gdf``.
    - ``{prefix}_inundacion_emsr_web.geojson``: capa complementaria EMSR (si existe).
    - ``{prefix}_zonas_persistentes_web.geojson``: agua persistente excluida (si existe).
    """
    validate_impact_table(parroquias_gdf)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    parr = parroquias_gdf.to_crs(config.CRS_STORAGE).copy()
    parr["geometry"] = parr.geometry.make_valid()
    parr = parr.loc[~parr.geometry.is_empty & parr.geometry.notna()].copy()
    parr["cobertura_baja"] = parr["cobertura_baja"].astype(bool)

    prop_decimals = {
        "area_km2": 2,
        "area_inundada_km2": 3,
        "pct_inundada": 2,
        "pct_area_observada": 1,
        "pct_area_sensible": 1,
        "poblacion_total": 1,
        "poblacion_expuesta": 1,
        "pct_poblacion_expuesta": 2,
        "vias_total_km": 2,
        "vias_expuestas_km": 2,
        "cultivos_total_ha": 1,
        "cultivos_expuestos_ha": 1,
    }
    written["parroquias_geojson"] = _write_simplified_web_layer(
        parr,
        out_dir / f"{prefix}_parroquias_web.geojson",
        initial_tolerance=parish_tolerance,
        coord_precision=coord_precision,
        max_bytes=max_bytes,
        prop_decimals=prop_decimals,
        drop_micro_polygons=False,
    )

    emsr_clean: gpd.GeoDataFrame | None = None
    if emsr_gdf is not None and not emsr_gdf.empty:
        emsr_clean = emsr_gdf.to_crs(config.CRS_STORAGE).copy()
        emsr_clean["geometry"] = emsr_clean.geometry.make_valid()
        emsr_clean = emsr_clean.loc[~emsr_clean.geometry.is_empty & emsr_clean.geometry.notna()].copy()
        keep_cols = [c for c in ("evento", "fuente", "fecha_imagen") if c in emsr_clean.columns]
        emsr_clean = emsr_clean[[*keep_cols, "geometry"]]
        written["emsr_geojson"] = _write_simplified_web_layer(
            emsr_clean,
            out_dir / f"{prefix}_inundacion_emsr_web.geojson",
            initial_tolerance=0.0,
            coord_precision=coord_precision,
            max_bytes=max_bytes,
            drop_micro_polygons=False,
        )

    if flood_gdf is not None and not flood_gdf.empty:
        flood_clean = (
            flood_gdf.to_crs(config.CRS_STORAGE)
            .explode(index_parts=False, ignore_index=True)
            .copy()
        )
        flood_clean["geometry"] = flood_clean.geometry.make_valid()
        if emsr_clean is not None and not emsr_clean.empty:
            emsr_union = emsr_clean.geometry.union_all()
            hits = flood_clean.sindex.query(emsr_union, predicate="intersects")
            if len(hits):
                flood_clean.iloc[hits, flood_clean.columns.get_loc("geometry")] = (
                    flood_clean.iloc[hits].geometry.difference(emsr_union).make_valid()
                )
        flood_clean = flood_clean.loc[~flood_clean.geometry.is_empty & flood_clean.geometry.notna()].copy()
        if not flood_clean.empty:
            gfm_out = gpd.GeoDataFrame(
                {"fuente": ["GFM"] * len(flood_clean)},
                geometry=flood_clean.geometry.values,
                crs=config.CRS_STORAGE,
            )
            written["gfm_geojson"] = _write_simplified_web_layer(
                gfm_out,
                out_dir / f"{prefix}_inundacion_gfm_web.geojson",
                initial_tolerance=flood_tolerance,
                coord_precision=coord_precision,
                max_bytes=max_bytes,
                drop_micro_polygons=True,
            )

    if persistent_gdf is not None and not persistent_gdf.empty:
        pers_clean = (
            persistent_gdf.to_crs(config.CRS_STORAGE)
            .explode(index_parts=False, ignore_index=True)
            .copy()
        )
        pers_clean["geometry"] = pers_clean.geometry.make_valid()
        pers_clean = pers_clean.loc[~pers_clean.geometry.is_empty & pers_clean.geometry.notna()].copy()
        if not pers_clean.empty:
            clase_vals = (
                pers_clean["clase"].astype(str).tolist()
                if "clase" in pers_clean.columns
                else ["persistente (posible arrozal/humedal)"] * len(pers_clean)
            )
            pers_out = gpd.GeoDataFrame(
                {"clase": clase_vals},
                geometry=pers_clean.geometry.values,
                crs=config.CRS_STORAGE,
            )
            written["persistentes_geojson"] = _write_simplified_web_layer(
                pers_out,
                out_dir / f"{prefix}_zonas_persistentes_web.geojson",
                initial_tolerance=persistent_tolerance,
                coord_precision=coord_precision,
                max_bytes=max_bytes,
                drop_micro_polygons=True,
            )

    return written


__all__ = [
    "DEFAULT_LIMITATIONS",
    "GPKG_LAYER_EMSR",
    "GPKG_LAYER_FLOOD",
    "GPKG_LAYER_PARROQUIAS",
    "GPKG_LAYER_PERSISTENTES",
    "OFFICIAL_SOURCE_NOTE",
    "REQUIRED_COLUMNS",
    "SCHEMA_VERSION",
    "ReportMetadata",
    "export_summary_tables",
    "export_web_geometries",
    "generate_all_canton_cards",
    "load_emsr_layer",
    "load_impact_package",
    "load_persistent_layer",
    "load_recurrence_table",
    "render_canton_card",
    "summarize_by_canton",
    "validate_impact_table",
]
