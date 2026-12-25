"""Flujo completo del atlas (MVP 1 + MVP 3: actualización semanal).

GFM (EODC STAC) + EMSR complementario → paquete ``D-009``/``D-011`` → tablas de la web y
fichas cantonales. Sin credenciales: todas las fuentes son públicas (``D-010``).

Uso::

    python -m atlas.pipeline                    # corte = hoy, con fichas
    python -m atlas.pipeline --hasta 2026-12-21 --sin-fichas

Salidas (versionadas, para revisión humana antes de difundir):
- ``data/processed/manabi_impacto_parroquias.{csv,gpkg}``, ``manabi_impacto_meta.json``,
  ``manabi_gfm_cobertura.csv``
- ``data/processed/manabi_recurrencia_parroquias.csv``, ``manabi_recurrencia.gpkg``,
  ``manabi_recurrencia_meta.json`` (MVP 2, ``D-004``)
- ``docs/data/`` (tablas + meta) y ``docs/fichas/`` (22 fichas PNG/PDF)

Varias provincias (``D-013``, ``config.PROVINCIAS``): mismos archivos con el prefijo de cada una
(``guayas_impacto_parroquias.csv``…) y salidas web en ``docs/data/<prov>/`` y ``docs/fichas/<prov>/``.
"""

from __future__ import annotations

import argparse
import gc
import json
import shutil
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio import features

from atlas import config, exposure, flood, gfm, impact, recurrence

# Delineaciones EMSR de inundación que se suman a GFM en cada provincia (D-011, D-013)
EMSR_COMPLEMENTARIOS: dict[str, list[dict[str, str]]] = {
    "manabi": [
        {"evento": "EMSR939", "producto": "EMSR939_AOI01_DEL_PRODUCT_v1.zip", "fecha_imagen": "2026-12-08",
         "lugar": "San Vicente"},
    ],
    "guayas": [
        {"evento": "EMSR936", "producto": "EMSR936_AOI01_DEL_PRODUCT_v1.zip", "fecha_imagen": "2026-11-17",
         "lugar": "Milagro"},
        {"evento": "EMSR936", "producto": "EMSR936_AOI01_DEL_MONIT01_v1.zip", "fecha_imagen": "2026-11-18",
         "lugar": "Milagro (monitoreo)"},
    ],
    "los_rios": [],
}
PROV = config.DEFAULT_PROVINCIA
VALIDATION_FILE = "validacion_t20_gfm_emsr.json"
ETIQUETA_ALCANCE = "Mínimo detectado por radar en llanuras (+ EMSR complementario)"
ETIQUETA_ALCANCE_SIN_EMSR = "Mínimo detectado por radar en llanuras"


def split_persistent(stack: gfm.GfmStack, inside: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Separa la extensión máxima en (inundación para el impacto, zonas persistentes excluidas).

    Persistente = clase 3 de ``D-004`` (agua en ≥50 % de las pasadas sensibles): se comporta como
    arrozal con riego o humedal, no como inundación episódica (decisión del usuario, ``D-013``).
    """
    persistent = (recurrence.classify(stack.flood_days, stack.sens_days) == 3) & inside
    return stack.max_extent & inside & ~persistent, persistent


@dataclass
class ExposureInputs:
    population_raster: Path
    worldcover_raster: Path
    schools: gpd.GeoDataFrame
    health: gpd.GeoDataFrame
    roads: gpd.GeoDataFrame


def _processed_root() -> Path:
    return config.PROJECT_ROOT / "data" / "processed"


def load_parroquias(prov: str = PROV) -> gpd.GeoDataFrame:
    """Parroquias versionadas en el repo (``data/processed/<prov>_parroquias.gpkg``, con tildes).

    Si aún no existen (provincia nueva), se generan desde los límites INEC/HDX y se guardan.
    """
    path = _processed_root() / f"{prov}_parroquias.gpkg"
    if not path.exists():
        from atlas import boundaries

        parr = boundaries.load_parroquias(config.provincia(prov)["codigo"])
        parr.to_file(path, layer=f"{prov}_parroquias", driver="GPKG")
    return gpd.read_file(path)


def _exposure_kwargs(prov: str) -> dict:
    """Caché de exposición por provincia (T-81): Manabí conserva los nombres de archivo actuales."""
    return {} if prov == "manabi" else {"cache_tag": prov}


def prepare_exposure(parroquias: gpd.GeoDataFrame, prov: str = PROV) -> ExposureInputs:
    """Descarga (o reutiliza la caché de ``data/raw/exposure``) las capas de exposición."""
    kw = _exposure_kwargs(prov)
    return ExposureInputs(
        population_raster=exposure.download_worldpop(parroquias, **kw),
        worldcover_raster=exposure.download_worldcover(parroquias, year=2021, **kw),
        schools=exposure.fetch_hotosm_layer(parroquias, "schools", **kw),
        health=exposure.fetch_hotosm_layer(parroquias, "health", **kw),
        roads=exposure.fetch_hotosm_layer(parroquias, "roads", **kw),
    )


BASE_COLS = ["parroquia_codigo", "parroquia", "canton_codigo", "canton", "provincia_codigo", "provincia", "area_km2"]


def build_baseline(prov: str, parroquias: gpd.GeoDataFrame, exp: ExposureInputs | None = None) -> pd.DataFrame:
    """Línea base de exposición por parroquia (misma receta que ``notebooks/01_exposicion_manabi``)."""
    exp = exp or prepare_exposure(parroquias, prov)
    df = exposure.summarize_exposure_by_zone(
        parroquias, population_raster=exp.population_raster, worldcover_raster=exp.worldcover_raster,
        schools=exp.schools, health=exp.health, roads=exp.roads, id_col="parroquia_codigo",
    )
    base = parroquias[BASE_COLS].merge(df.reset_index(), on="parroquia_codigo", how="left")
    if not (base["population"].fillna(0) > 0).mean() > 0.9:
        raise ValueError(f"Línea base de {prov}: más del 10 % de parroquias sin población; ¿caché de otra provincia?")
    base.to_csv(_processed_root() / f"{prov}_exposicion_base.csv", index=False, encoding="utf-8")
    return base


def load_baseline(prov: str = PROV, parroquias: gpd.GeoDataFrame | None = None) -> pd.DataFrame:
    path = _processed_root() / f"{prov}_exposicion_base.csv"
    if not path.exists():
        build_baseline(prov, parroquias if parroquias is not None else load_parroquias(prov))
    return pd.read_csv(path, dtype={"parroquia_codigo": str, "canton_codigo": str, "provincia_codigo": str})


def emsr_complementary_layer(prov: str = PROV) -> gpd.GeoDataFrame:
    """Polígonos de inundación (sin deslizamientos) de ``EMSR_COMPLEMENTARIOS[prov]``; descarga si falta."""
    frames = []
    for spec in EMSR_COMPLEMENTARIOS.get(prov, []):
        zip_path = config.get_raw_dir("emsr", spec["evento"]) / spec["producto"]
        if not zip_path.exists():
            products = flood.list_products(flood.get_activation(spec["evento"]))
            match = products[products["download_url"].str.endswith(spec["producto"])]
            if match.empty:
                raise ValueError(f"No se encontró {spec['producto']} en {spec['evento']}")
            zip_path = flood.download_product(match["download_url"].iloc[0], spec["evento"])
        polys = flood.flood_polygons(flood.read_observed_event(zip_path)).to_crs(config.CRS_STORAGE)
        frames.append(
            gpd.GeoDataFrame(geometry=polys.geometry.values, crs=config.CRS_STORAGE).assign(
                evento=spec["evento"], fuente="Copernicus EMS Rapid Mapping", fecha_imagen=spec["fecha_imagen"]
            )
        )
    cols = ["evento", "fuente", "fecha_imagen", "geometry"]
    if not frames:
        return gpd.GeoDataFrame(columns=cols, geometry="geometry", crs=config.CRS_STORAGE)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True)[cols], crs=config.CRS_STORAGE)


def build_or_load_stack(parroquias: gpd.GeoDataFrame, end: date, *, refresh: bool = True,
                        progress: bool = False, prov: str = PROV) -> gfm.GfmStack:
    """Acumulado GFM desde ``config.START_DATE`` hasta ``end``; caché en ``data/raw/gfm``."""
    path = gfm.stack_path(prov)
    if path.exists() and not refresh:
        stack = gfm.GfmStack.load(path)
        if stack.fechas and stack.fechas[-1] >= end:
            return stack
    items = gfm.search_items(parroquias, config.START_DATE, end)
    gfm.items_table(items).to_csv(config.get_raw_dir("gfm") / f"{prov}_items.csv", index=False)
    stack = gfm.build_stack(items, parroquias, progress=progress)
    stack.save(path)
    return stack


def _fmt(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def validation_note(path: Path) -> str:
    """Resumen T-20 (``D-007``) a partir de ``validacion_t20_gfm_emsr.json``."""
    if not path.exists():
        return ""
    t20 = json.loads(path.read_text(encoding="utf-8"))
    d = next(iter(t20["EMSR936_DEL_S1_2026-11-17T11"].values()))
    m = next(iter(t20["EMSR936_MONIT01_TSX_2026-11-18T23"].values()))
    return (
        "GFM frente a Copernicus EMSR936 (Milagro, Guayas). Misma pasada Sentinel-1 (17-nov-2026): "
        f"F1 {_fmt(d['observada']['f1'])}, IoU {_fmt(d['observada']['iou'])}, "
        f"precisión {_fmt(d['observada']['precision'])}, exhaustividad {_fmt(d['observada']['recall'])}, "
        f"sesgo {_fmt(d['observada']['bias'])} (área observada); F1 {_fmt(d['sensible']['f1'])} en el área "
        f"donde GFM puede detectar agua. Frente a TerraSAR-X (18-nov) con GFM del 21-nov: "
        f"F1 {_fmt(m['observada']['f1'])}. GFM subestima (~25-35 %) pero lo que marca es casi siempre "
        "agua real. En San Vicente (EMSR939, crecida súbita urbana del 8-dic) GFM no detectó inundación."
    )


def run_impact(end: date, *, refresh_stack: bool = True, progress: bool = False,
               out_dir: Path | None = None, prov: str = PROV) -> dict[str, Path]:
    """Calcula y escribe el paquete D-009/D-011 de una provincia con corte ``end``."""
    out_dir = out_dir or _processed_root()
    nombre = config.provincia(prov)["nombre"]
    parr = load_parroquias(prov)
    exp = prepare_exposure(parr, prov)
    base_path = _processed_root() / f"{prov}_exposicion_base.csv"
    if not base_path.exists():
        build_baseline(prov, parr, exp)
    base = load_baseline(prov)
    stack = build_or_load_stack(parr, end, refresh=refresh_stack, progress=progress, prov=prov)

    inside = features.rasterize(
        [(g, 1) for g in parr.to_crs(stack.crs).geometry], out_shape=stack.flood_days.shape,
        transform=stack.transform, dtype="uint8",
    ).astype(bool)
    flood_mask, persistent_mask = split_persistent(stack, inside)
    persistent_km2 = float(persistent_mask.sum()) * gfm.PIXEL_SIZE**2 / 1e6
    persistentes = gfm.mask_to_polygons(persistent_mask, stack.transform, stack.crs).to_crs(config.CRS_STORAGE)
    persistentes = persistentes[["geometry"]].assign(clase="persistente (posible arrozal/humedal)")
    del persistent_mask
    flood_gfm = gfm.mask_to_polygons(flood_mask, stack.transform, stack.crs).assign(fuente="GFM")
    del flood_mask
    emsr = emsr_complementary_layer(prov)
    flood_all = pd.concat([flood_gfm[["fuente", "geometry"]], emsr[["fuente", "geometry"]]], ignore_index=True)

    zonal = gfm.zonal_stats(stack, parr)
    zonal.rename_axis("parroquia_codigo").reset_index().to_csv(
        out_dir / f"{prov}_gfm_cobertura.csv", index=False, encoding="utf-8"
    )

    table, flood_layer = impact.compute_impact(
        parr, flood_all, base,
        population_raster=exp.population_raster, worldcover_raster=exp.worldcover_raster,
        schools=exp.schools, health=exp.health, roads=exp.roads,
        observed=zonal["pct_area_observada"], n_observaciones=zonal["n_observaciones"],
        sensible=zonal["pct_area_sensible"],
    )
    specs = EMSR_COMPLEMENTARIOS.get(prov, [])
    eventos = " + ".join(dict.fromkeys(s["evento"] for s in specs))
    flood_layer["fuente"] = f"GFM + {eventos}" if eventos else "GFM"

    area = parr.set_index("parroquia_codigo")["area_km2"]
    pct_sens = float((zonal["pct_area_sensible"] * area).sum() / area.sum())
    emsr_txt = "; ".join(f"{s['evento']} ({s['lugar']}, inundación, imagen {s['fecha_imagen']})"
                         for s in specs)
    meta = {
        "provincia": nombre,
        "fecha_inicio": config.START_DATE.isoformat(),
        "fecha_corte": str(stack.fechas[-1]) if stack.fechas else end.isoformat(),
        "fuente_inundacion": "Copernicus GFM (ensemble_flood_extent, EODC STAC)"
        + (f" + Copernicus EMS Rapid Mapping {emsr_txt}" if emsr_txt else ""),
        "n_escenas": int(len(stack.item_ids)),
        "n_dias_observacion": int(len(stack.fechas)),
        "fuentes_exposicion": {
            "poblacion": "WorldPop Global2 R2025A 2026, 100 m constrained",
            "osm": "OpenStreetMap vía HDX HOTOSM Ecuador",
            "cultivos": "ESA WorldCover 2021 v200 (clase 40)",
        },
        "nota_validacion": validation_note(out_dir / VALIDATION_FILE),
        "aviso": config.DISCLAIMER,
        "sintetico": False,
        "etiqueta_alcance": ETIQUETA_ALCANCE if specs else ETIQUETA_ALCANCE_SIN_EMSR,
        "criterio_persistentes": "Excluidas del impacto las zonas con agua en ≥50 % de las pasadas sensibles "
                                 "(clase persistente de D-004; posibles arrozales o humedales, D-013)",
        "zonas_persistentes_excluidas_km2": round(persistent_km2, 2),
        "criterio_cobertura": "cobertura_baja = pct_area_sensible < 50 % (D-011)",
        "pct_area_sensible_provincia": round(pct_sens, 1),
        "nota_cobertura": (
            f"GFM solo puede detectar inundación en el {pct_sens:.1f} % del área de {nombre}".replace(".", ",")
            + " (fuera de su máscara de exclusión: relieve alto sobre el drenaje, vegetación densa, zonas "
            "urbanas, sombra de radar); por eso las parroquias con menos del 50 % de área sensible se marcan "
            "con cobertura baja. pct_area_observada (al menos una pasada válida) se conserva. "
            + ("Los polígonos de inundación EMSR se suman como capa complementaria (capa inundacion_emsr). "
               if specs else "")
            + f"Detalle por parroquia en {prov}_gfm_cobertura.csv."
        ),
        "capas_gpkg": [impact.LAYER_PARROQUIAS, impact.LAYER_FLOOD, impact.LAYER_EMSR, impact.LAYER_PERSISTENTES],
        "limitaciones": impact.LIMITACIONES + [impact.LIMITACION_SENSIBLE, impact.LIMITACION_PERSISTENTE],
    }
    return impact.write_package(table, flood_layer, meta, out_dir, prefix=f"{prov}_impacto",
                                extra_layers={impact.LAYER_EMSR: emsr, impact.LAYER_PERSISTENTES: persistentes})


def run_recurrence(end: date, *, refresh_stack: bool = False, out_dir: Path | None = None,
                   prov: str = PROV) -> dict[str, Path]:
    """Recurrencia por parroquia (MVP 2, ``D-004``) sobre el mismo acumulado GFM del corte."""
    out_dir = out_dir or _processed_root()
    parr = load_parroquias(prov)
    path = gfm.stack_path(prov)
    if not refresh_stack and path.exists():
        # run_impact acaba de construir el acumulado del corte: se reutiliza tal cual
        # (su última pasada suele ser anterior a ``end``, así que no se compara con ``end``)
        stack = gfm.GfmStack.load(path)
    else:
        stack = build_or_load_stack(parr, end, refresh=refresh_stack, prov=prov)
    population = exposure.download_worldpop(parr, **_exposure_kwargs(prov))  # solo hace falta la población
    table, polygons = recurrence.compute_recurrence(stack, parr, population_raster=population)
    meta = {
        "provincia": config.provincia(prov)["nombre"],
        "fecha_inicio": config.START_DATE.isoformat(),
        "fecha_corte": str(stack.fechas[-1]) if stack.fechas else end.isoformat(),
        "n_dias_observacion": int(len(stack.fechas)),
        "fuente_inundacion": "Copernicus GFM (ensemble_flood_extent + exclusion_mask, EODC STAC)",
        "fuente_poblacion": "WorldPop Global2 R2025A 2026, 100 m constrained",
    }
    return recurrence.write_package(table, polygons, meta, out_dir, prefix=prov)


def recurrence_summary(processed_dir: Path | None = None, prov: str = PROV) -> str:
    """Una línea con los totales de recurrencia (para el log)."""
    processed_dir = processed_dir or _processed_root()
    path = processed_dir / f"{prov}_recurrencia_parroquias.csv"
    if not path.exists():
        return ""
    t = pd.read_csv(path)
    top = t[t["area_recurrente_o_persistente_km2"] > 0].head(3)["parroquia"].tolist()

    def num(x: float, d: int = 0) -> str:  # 1 234,5 (formato es-EC)
        return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")

    return (
        f"Recurrencia (D-004): {num(t.area_recurrente_km2.sum(), 2)} km² recurrente y "
        f"{num(t.area_persistente_km2.sum(), 2)} km² persistente; población en zona recurrente "
        f"{num(t.poblacion_zona_recurrente.sum())}; parroquias con zona recurrente "
        f"{int((t.area_recurrente_o_persistente_km2 > 0).sum())}/{len(t)}"
        + (f" (principales: {', '.join(top)})." if top else ".")
    )


def render_outputs(processed_dir: Path | None = None, docs_dir: Path | None = None,
                   cards: bool = True, prov: str = PROV,
                   cantons: list[str] | None = None) -> dict[str, object]:
    """Tablas, capas GeoJSON web, metadatos y fichas cantonales con ``atlas.report``.

    Manabí escribe en ``docs/data`` y ``docs/fichas`` (compatibilidad con rutas actuales);
    las demás provincias en ``docs/data/<prov>/`` y ``docs/fichas/<prov>/`` (T-83).
    ``cantons``: solo esas fichas (``None`` = todas; lista vacía = ninguna).
    """
    from atlas import report

    processed_dir = processed_dir or _processed_root()
    docs_dir = docs_dir or config.PROJECT_ROOT / "docs"
    prefix = f"{prov}_impacto"
    parroquias, flood_gdf, meta = report.load_impact_package(processed_dir, prefix=prefix)
    emsr_gdf = report.load_emsr_layer(processed_dir, prefix=prefix)
    persistent_gdf = report.load_persistent_layer(processed_dir, prefix=prefix)
    recurrence_df = report.load_recurrence_table(processed_dir, prov=prov)
    main_prov = prov == "manabi"
    data_dir = docs_dir / "data" if main_prov else docs_dir / "data" / prov
    cards_dir = docs_dir / "fichas" if main_prov else docs_dir / "fichas" / prov
    out: dict[str, object] = {
        "tablas": report.export_summary_tables(parroquias, data_dir, meta, meta_filename=f"{prefix}_meta.json"),
        "geojson": report.export_web_geometries(
            parroquias,
            data_dir,
            flood_gdf=flood_gdf,
            emsr_gdf=emsr_gdf,
            persistent_gdf=persistent_gdf,
            prefix=prov,
        ),
    }
    rec_csv = processed_dir / f"{prov}_recurrencia_parroquias.csv"
    if rec_csv.exists():
        out["recurrencia_csv"] = Path(shutil.copy2(rec_csv, data_dir / rec_csv.name))
    if main_prov:
        validation_file = processed_dir / VALIDATION_FILE
        if validation_file.exists():
            out["validacion"] = Path(shutil.copy2(validation_file, data_dir / VALIDATION_FILE))
    if cards and cantons != []:
        out["fichas"] = report.generate_all_canton_cards(
            parroquias,
            meta,
            cards_dir,
            flood_gdf=flood_gdf,
            emsr_gdf=emsr_gdf,
            persistent_gdf=persistent_gdf,
            recurrence_df=recurrence_df,
            cantons=cantons,
        )
    return out


def summary(processed_dir: Path | None = None, prov: str = PROV) -> str:
    """Totales de una provincia en texto (para el log y la descripción del PR)."""
    processed_dir = processed_dir or _processed_root()
    t = pd.read_csv(processed_dir / f"{prov}_impacto_parroquias.csv")
    m = json.loads((processed_dir / f"{prov}_impacto_meta.json").read_text(encoding="utf-8"))
    s = t[["area_inundada_km2", "poblacion_expuesta", "escuelas_expuestas", "salud_expuestos",
           "vias_expuestas_km", "cultivos_expuestos_ha"]].sum()
    def num(x: float, d: int = 0) -> str:  # 1 234,5 (formato es-EC)
        return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")

    return (
        f"Corte {m['fecha_corte']} ({m['n_dias_observacion']} días con pasadas, {m['n_escenas']} escenas). "
        f"Área inundada {num(s.area_inundada_km2, 2)} km²; población expuesta {num(s.poblacion_expuesta)}; "
        f"escuelas {int(s.escuelas_expuestas)}; salud {int(s.salud_expuestos)}; vías {num(s.vias_expuestas_km, 2)} km; "
        f"cultivos anuales {num(s.cultivos_expuestos_ha, 1)} ha; parroquias con inundación "
        f"{int((t.area_inundada_km2 > 0).sum())}/{len(t)}; cobertura baja {int(t.cobertura_baja.sum())}/{len(t)}."
    )


# Cifras de recurrencia que se muestran en fichas y web: si cambian, también hay actualización (D-014).
# No se compara recurrencia_media_pct: cambia con cada pasada nueva aunque nada se inunde.
RECURRENCE_CARD_COLUMNS = ["area_recurrente_km2", "area_persistente_km2", "poblacion_zona_recurrente"]


def _changed_rows(previous_csv: Path | str, current_csv: Path | str, tol: float = 1e-6,
                  columns: list[str] | None = None) -> pd.Series | None:
    """Filas (por ``parroquia_codigo``) con cifras distintas, con tolerancia numérica.

    ``None`` si no hay CSV anterior o cambió la estructura (columnas o parroquias).
    """
    prev_path, cur_path = Path(previous_csv), Path(current_csv)
    if not prev_path.exists():
        return None
    prev = pd.read_csv(prev_path).set_index("parroquia_codigo").sort_index()
    cur = pd.read_csv(cur_path).set_index("parroquia_codigo").sort_index()
    if list(prev.columns) != list(cur.columns) or not prev.index.equals(cur.index):
        return None
    cols = [c for c in columns if c in cur.columns] if columns is not None else list(cur.columns)
    num = [c for c in cols if pd.api.types.is_numeric_dtype(prev[c])]
    other = [c for c in cols if c not in num]
    a, b = prev[num].to_numpy(dtype=float), cur[num].to_numpy(dtype=float)
    row_num = ~np.isclose(a, b, rtol=tol, atol=tol, equal_nan=True).all(axis=1)
    row_other = (prev[other].astype(str) != cur[other].astype(str)).any(axis=1).to_numpy()
    return pd.Series(row_num | row_other, index=cur.index)


def figures_changed(previous_csv: Path | str, current_csv: Path | str, tol: float = 1e-6,
                    columns: list[str] | None = None) -> bool:
    """¿Cambiaron las cifras? Compara con tolerancia (no texto exacto).

    Distintas versiones de GEOS/PROJ dan diferencias de ~1e-12 que no son datos nuevos;
    sin esta tolerancia la Action abriría un PR cada semana aunque no haya pasadas nuevas.
    """
    rows = _changed_rows(previous_csv, current_csv, tol, columns)
    return True if rows is None else bool(rows.any())


def changed_cantons(previous_csv: Path | str, current_csv: Path | str, tol: float = 1e-6,
                    columns: list[str] | None = None) -> list[str] | None:
    """Cantones con al menos una parroquia cuyas cifras cambiaron (misma tolerancia que ``figures_changed``).

    Devuelve ``None`` (= regenerar todas las fichas) si no hay CSV anterior o cambió su estructura
    (columnas o parroquias); ``[]`` si nada cambió. Así el bot no reescribe ~50 MB de fichas
    idénticas en cada actualización (D-014).
    """
    rows = _changed_rows(previous_csv, current_csv, tol, columns)
    if rows is None:
        return None
    cur = pd.read_csv(current_csv).set_index("parroquia_codigo").sort_index()
    return sorted(cur.loc[rows.to_numpy(), "canton"].astype(str).unique())


def cards_to_regenerate(previous_dir: Path | str, prov: str, current_dir: Path | None = None) -> list[str] | None:
    """Cantones de ``prov`` cuyas cifras de impacto o de recurrencia (las de la ficha) cambiaron."""
    previous_dir, current_dir = Path(previous_dir), current_dir or _processed_root()
    impact_name, rec_name = f"{prov}_impacto_parroquias.csv", f"{prov}_recurrencia_parroquias.csv"
    out = changed_cantons(previous_dir / impact_name, current_dir / impact_name)
    if out is None:
        return None
    if (current_dir / rec_name).exists():
        rec = changed_cantons(previous_dir / rec_name, current_dir / rec_name, columns=RECURRENCE_CARD_COLUMNS)
        if rec is None:
            return None
        out = sorted(set(out) | set(rec))
    return out


def any_figures_changed(previous: Path | str, current_dir: Path | None = None) -> bool:
    """``previous`` es un CSV (Manabí, compatibilidad) o una carpeta con los CSV anteriores.

    Hay cambios si alguna provincia difiere en ``<prov>_impacto_parroquias.csv`` o en las cifras de
    recurrencia de la ficha (``<prov>_recurrencia_parroquias.csv``), o no tenía versión anterior.
    """
    current_dir = current_dir or _processed_root()
    previous = Path(previous)
    if previous.is_file() or not previous.exists():
        return figures_changed(previous, current_dir / "manabi_impacto_parroquias.csv")
    impacts = sorted(current_dir.glob("*_impacto_parroquias.csv"))
    recs = sorted(current_dir.glob("*_recurrencia_parroquias.csv"))
    return (any(figures_changed(previous / cur.name, cur) for cur in impacts)
            or any(figures_changed(previous / cur.name, cur, columns=RECURRENCE_CARD_COLUMNS) for cur in recs))


def short_summary(processed_dir: Path | None = None, provs: list[str] | None = None) -> str:
    """Una línea con todas las provincias: área inundada y población expuesta (título y cuerpo del PR)."""
    processed_dir = processed_dir or _processed_root()
    parts, cortes = [], []
    for prov in provs or [PROV]:
        path = processed_dir / f"{prov}_impacto_parroquias.csv"
        if not path.exists():
            continue
        t = pd.read_csv(path)
        cortes.append(json.loads((processed_dir / f"{prov}_impacto_meta.json").read_text(encoding="utf-8"))["fecha_corte"])
        area = f"{t.area_inundada_km2.sum():.2f}".replace(".", ",")
        pob = f"{t.poblacion_expuesta.sum():,.0f}".replace(",", " ")
        parts.append(f"{config.provincia(prov)['nombre']} {area} km², {pob} hab.")
    return f"Corte {max(cortes)}: " + " · ".join(parts) if parts else ""


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Actualiza el atlas de inundaciones por provincia (D-013).")
    parser.add_argument("--hasta", type=date.fromisoformat, default=date.today(), help="Fecha de corte (AAAA-MM-DD)")
    parser.add_argument("--sin-fichas", action="store_true", help="No regenerar las fichas PNG/PDF")
    parser.add_argument("--usar-cache", action="store_true", help="Reutilizar el acumulado GFM si ya cubre el corte")
    parser.add_argument("--provincias", default=",".join(config.PROVINCIAS),
                        help=f"Claves separadas por coma (por defecto todas: {','.join(config.PROVINCIAS)})")
    parser.add_argument("--anterior", metavar="CARPETA",
                        help="Carpeta con los *_impacto_parroquias.csv previos: solo se regeneran las fichas de "
                             "los cantones cuyas cifras cambiaron (sin CSV previo: todas)")
    parser.add_argument("--todas-las-fichas", action="store_true",
                        help="Regenerar todas las fichas aunque sus cifras no cambien (p. ej. tras cambiar el diseño)")
    parser.add_argument("--comparar", metavar="ANTERIOR",
                        help="Solo compara con un CSV o carpeta de CSV anteriores: código 0 si cambiaron, 2 si no (1 = error)")
    args = parser.parse_args(argv)
    if args.comparar:
        changed = any_figures_changed(args.comparar)
        print("Cifras de impacto con cambios." if changed else "Sin cambios en las cifras de impacto.")
        raise SystemExit(0 if changed else 2)

    provs = [p.strip() for p in args.provincias.split(",") if p.strip()]
    for prov in provs:
        config.provincia(prov)  # error claro antes de empezar si la clave no existe
    t0 = time.time()
    for prov in provs:
        print(f"== {config.provincia(prov)['nombre']} ==", flush=True)
        run_impact(args.hasta, refresh_stack=not args.usar_cache, progress=True, prov=prov)
        run_recurrence(args.hasta, prov=prov)  # reutiliza el acumulado recién construido
        cantons = None
        if args.anterior and not args.todas_las_fichas:
            cantons = cards_to_regenerate(args.anterior, prov)
            print(f"Fichas a regenerar: {'todas' if cantons is None else len(cantons)}", flush=True)
        render_outputs(cards=not args.sin_fichas, prov=prov, cantons=cantons)
        gc.collect()  # libera el acumulado antes de la siguiente provincia (memoria acotada)
    for prov in provs:
        print(f"{config.provincia(prov)['nombre']}: {summary(prov=prov)}")
        print(f"{config.provincia(prov)['nombre']}: {recurrence_summary(prov=prov)}")
    print(short_summary(provs=provs))  # penúltima línea: la Action la usa como resumen del PR
    print(f"Listo en {(time.time() - t0) / 60:.1f} min. {config.DISCLAIMER}")


if __name__ == "__main__":
    main()
