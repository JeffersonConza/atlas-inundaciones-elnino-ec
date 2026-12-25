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
"""

from __future__ import annotations

import argparse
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

# Delineaciones EMSR de inundación dentro de Manabí que se suman a GFM (D-011)
EMSR_COMPLEMENTARIOS = [
    {"evento": "EMSR939", "producto": "EMSR939_AOI01_DEL_PRODUCT_v1.zip", "fecha_imagen": "2026-12-08",
     "lugar": "San Vicente"},
]
VALIDATION_FILE = "validacion_t20_gfm_emsr.json"
ETIQUETA_ALCANCE = "Mínimo detectado por radar en llanuras (+ EMSR complementario)"


@dataclass
class ExposureInputs:
    population_raster: Path
    worldcover_raster: Path
    schools: gpd.GeoDataFrame
    health: gpd.GeoDataFrame
    roads: gpd.GeoDataFrame


def load_parroquias() -> gpd.GeoDataFrame:
    """Parroquias versionadas en el repo (``data/processed``, con tildes)."""
    return gpd.read_file(config.PROJECT_ROOT / "data" / "processed" / "manabi_parroquias.gpkg")


def load_baseline() -> pd.DataFrame:
    return pd.read_csv(
        config.PROJECT_ROOT / "data" / "processed" / "manabi_exposicion_base.csv",
        dtype={"parroquia_codigo": str, "canton_codigo": str, "provincia_codigo": str},
    )


def prepare_exposure(parroquias: gpd.GeoDataFrame) -> ExposureInputs:
    """Descarga (o reutiliza la caché de ``data/raw/exposure``) las capas de exposición."""
    return ExposureInputs(
        population_raster=exposure.download_worldpop(parroquias),
        worldcover_raster=exposure.download_worldcover(parroquias, year=2021),
        schools=exposure.fetch_hotosm_layer(parroquias, "schools"),
        health=exposure.fetch_hotosm_layer(parroquias, "health"),
        roads=exposure.fetch_hotosm_layer(parroquias, "roads"),
    )


def emsr_complementary_layer() -> gpd.GeoDataFrame:
    """Polígonos de inundación (sin deslizamientos) de ``EMSR_COMPLEMENTARIOS``; descarga si falta."""
    frames = []
    for spec in EMSR_COMPLEMENTARIOS:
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
                        progress: bool = False) -> gfm.GfmStack:
    """Acumulado GFM desde ``config.START_DATE`` hasta ``end``; caché en ``data/raw/gfm``."""
    path = gfm.stack_path("manabi")
    if path.exists() and not refresh:
        stack = gfm.GfmStack.load(path)
        if stack.fechas and stack.fechas[-1] >= end:
            return stack
    items = gfm.search_items(parroquias, config.START_DATE, end)
    gfm.items_table(items).to_csv(config.get_raw_dir("gfm") / "manabi_items.csv", index=False)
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
               out_dir: Path | None = None) -> dict[str, Path]:
    """Calcula y escribe el paquete D-009/D-011 de Manabí con corte ``end``."""
    out_dir = out_dir or config.PROJECT_ROOT / "data" / "processed"
    parr = load_parroquias()
    base = load_baseline()
    stack = build_or_load_stack(parr, end, refresh=refresh_stack, progress=progress)

    inside = features.rasterize(
        [(g, 1) for g in parr.to_crs(stack.crs).geometry], out_shape=stack.flood_days.shape,
        transform=stack.transform, dtype="uint8",
    ).astype(bool)
    flood_gfm = gfm.mask_to_polygons(stack.max_extent & inside, stack.transform, stack.crs).assign(fuente="GFM")
    emsr = emsr_complementary_layer()
    flood_all = pd.concat([flood_gfm[["fuente", "geometry"]], emsr[["fuente", "geometry"]]], ignore_index=True)

    zonal = gfm.zonal_stats(stack, parr)
    zonal.rename_axis("parroquia_codigo").reset_index().to_csv(
        out_dir / "manabi_gfm_cobertura.csv", index=False, encoding="utf-8"
    )

    exp = prepare_exposure(parr)
    table, flood_layer = impact.compute_impact(
        parr, flood_all, base,
        population_raster=exp.population_raster, worldcover_raster=exp.worldcover_raster,
        schools=exp.schools, health=exp.health, roads=exp.roads,
        observed=zonal["pct_area_observada"], n_observaciones=zonal["n_observaciones"],
        sensible=zonal["pct_area_sensible"],
    )
    eventos = " + ".join(s["evento"] for s in EMSR_COMPLEMENTARIOS)
    flood_layer["fuente"] = f"GFM + {eventos}" if eventos else "GFM"

    area = parr.set_index("parroquia_codigo")["area_km2"]
    pct_sens = float((zonal["pct_area_sensible"] * area).sum() / area.sum())
    emsr_txt = "; ".join(f"{s['evento']} ({s['lugar']}, inundación, imagen {s['fecha_imagen']})"
                         for s in EMSR_COMPLEMENTARIOS)
    meta = {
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
        "etiqueta_alcance": ETIQUETA_ALCANCE,
        "criterio_cobertura": "cobertura_baja = pct_area_sensible < 50 % (D-011)",
        "pct_area_sensible_provincia": round(pct_sens, 1),
        "nota_cobertura": (
            f"GFM solo puede detectar inundación en el {pct_sens:.1f} % del área de Manabí".replace(".", ",")
            + " (fuera de su máscara de exclusión: relieve alto sobre el drenaje, vegetación densa, zonas "
            "urbanas, sombra de radar); por eso las parroquias con menos del 50 % de área sensible se marcan "
            "con cobertura baja. pct_area_observada (al menos una pasada válida) se conserva. Los polígonos de "
            "inundación EMSR se suman como capa complementaria (capa inundacion_emsr). Detalle por parroquia "
            "en manabi_gfm_cobertura.csv."
        ),
        "capas_gpkg": [impact.LAYER_PARROQUIAS, impact.LAYER_FLOOD, impact.LAYER_EMSR],
        "limitaciones": impact.LIMITACIONES + [impact.LIMITACION_SENSIBLE],
    }
    return impact.write_package(table, flood_layer, meta, out_dir, extra_layers={impact.LAYER_EMSR: emsr})


def run_recurrence(end: date, *, refresh_stack: bool = False, out_dir: Path | None = None) -> dict[str, Path]:
    """Recurrencia por parroquia (MVP 2, ``D-004``) sobre el mismo acumulado GFM del corte."""
    out_dir = out_dir or config.PROJECT_ROOT / "data" / "processed"
    parr = load_parroquias()
    path = gfm.stack_path("manabi")
    if not refresh_stack and path.exists():
        # run_impact acaba de construir el acumulado del corte: se reutiliza tal cual
        # (su última pasada suele ser anterior a ``end``, así que no se compara con ``end``)
        stack = gfm.GfmStack.load(path)
    else:
        stack = build_or_load_stack(parr, end, refresh=refresh_stack)
    population = exposure.download_worldpop(parr)  # solo hace falta la población
    table, polygons = recurrence.compute_recurrence(stack, parr, population_raster=population)
    meta = {
        "provincia": "Manabí",
        "fecha_inicio": config.START_DATE.isoformat(),
        "fecha_corte": str(stack.fechas[-1]) if stack.fechas else end.isoformat(),
        "n_dias_observacion": int(len(stack.fechas)),
        "fuente_inundacion": "Copernicus GFM (ensemble_flood_extent + exclusion_mask, EODC STAC)",
        "fuente_poblacion": "WorldPop Global2 R2025A 2026, 100 m constrained",
    }
    return recurrence.write_package(table, polygons, meta, out_dir)


def recurrence_summary(processed_dir: Path | None = None) -> str:
    """Una línea con los totales de recurrencia (para el log)."""
    processed_dir = processed_dir or config.PROJECT_ROOT / "data" / "processed"
    path = processed_dir / "manabi_recurrencia_parroquias.csv"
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
                   cards: bool = True) -> dict[str, object]:
    """Tablas y meta para la web (``docs/data``) y fichas cantonales (``docs/fichas``) con ``atlas.report``."""
    from atlas import report

    processed_dir = processed_dir or config.PROJECT_ROOT / "data" / "processed"
    docs_dir = docs_dir or config.PROJECT_ROOT / "docs"
    parroquias, flood_gdf, meta = report.load_impact_package(processed_dir)
    emsr_gdf = report.load_emsr_layer(processed_dir)
    data_dir = docs_dir / "data"
    out = {"tablas": report.export_summary_tables(parroquias, data_dir, meta)}
    # Capas GeoJSON del mapa Leaflet: se regeneran junto con las cifras (T-40)
    out["geojson"] = report.export_web_geometries(parroquias, data_dir, flood_gdf=flood_gdf, emsr_gdf=emsr_gdf)
    validation_file = processed_dir / VALIDATION_FILE
    if validation_file.exists():
        out["validacion"] = Path(shutil.copy2(validation_file, data_dir / VALIDATION_FILE))
    if cards:
        out["fichas"] = report.generate_all_canton_cards(
            parroquias, meta, docs_dir / "fichas", flood_gdf=flood_gdf, emsr_gdf=emsr_gdf,
        )
    return out


def summary(processed_dir: Path | None = None) -> str:
    """Totales de Manabí en texto (para el log y la descripción del PR)."""
    processed_dir = processed_dir or config.PROJECT_ROOT / "data" / "processed"
    t = pd.read_csv(processed_dir / "manabi_impacto_parroquias.csv")
    m = json.loads((processed_dir / "manabi_impacto_meta.json").read_text(encoding="utf-8"))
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


def figures_changed(previous_csv: Path | str, current_csv: Path | str, tol: float = 1e-6) -> bool:
    """¿Cambiaron las cifras de impacto? Compara con tolerancia (no texto exacto).

    Distintas versiones de GEOS/PROJ dan diferencias de ~1e-12 que no son datos nuevos;
    sin esta tolerancia la Action abriría un PR cada semana aunque no haya pasadas nuevas.
    """
    prev_path, cur_path = Path(previous_csv), Path(current_csv)
    if not prev_path.exists():
        return True
    prev = pd.read_csv(prev_path).set_index("parroquia_codigo").sort_index()
    cur = pd.read_csv(cur_path).set_index("parroquia_codigo").sort_index()
    if list(prev.columns) != list(cur.columns) or not prev.index.equals(cur.index):
        return True
    num = prev.select_dtypes("number").columns
    other = prev.columns.difference(num)
    if not prev[other].equals(cur[other]):
        return True
    a, b = prev[num].to_numpy(dtype=float), cur[num].to_numpy(dtype=float)
    return not np.allclose(a, b, rtol=tol, atol=tol, equal_nan=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Actualiza el atlas de inundaciones de Manabí.")
    parser.add_argument("--hasta", type=date.fromisoformat, default=date.today(), help="Fecha de corte (AAAA-MM-DD)")
    parser.add_argument("--sin-fichas", action="store_true", help="No regenerar las fichas PNG/PDF")
    parser.add_argument("--usar-cache", action="store_true", help="Reutilizar el acumulado GFM si ya cubre el corte")
    parser.add_argument("--comparar", metavar="CSV_ANTERIOR",
                        help="Solo compara: código 0 si las cifras cambiaron respecto a CSV_ANTERIOR, 2 si no (1 = error)")
    args = parser.parse_args(argv)
    if args.comparar:
        current = config.PROJECT_ROOT / "data" / "processed" / "manabi_impacto_parroquias.csv"
        changed = figures_changed(args.comparar, current)
        print("Cifras de impacto con cambios." if changed else "Sin cambios en las cifras de impacto.")
        raise SystemExit(0 if changed else 2)

    t0 = time.time()
    run_impact(args.hasta, refresh_stack=not args.usar_cache, progress=True)
    run_recurrence(args.hasta)  # reutiliza el acumulado recién construido
    render_outputs(cards=not args.sin_fichas)
    print(recurrence_summary())
    print(summary())  # penúltima línea: la Action la usa como resumen del PR
    print(f"Listo en {(time.time() - t0) / 60:.1f} min. {config.DISCLAIMER}")


if __name__ == "__main__":
    main()
