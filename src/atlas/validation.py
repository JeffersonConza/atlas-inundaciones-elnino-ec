"""Validación de extensiones de inundación contra referencias EMSR (T-20, ``D-007``).

Compara una extensión "predicha" (p. ej. GFM) con una de referencia (delineación
EMSR) dentro del área efectivamente analizada por la referencia:
``AOI de la referencia − zonas no analizadas``. Todo se mide en ``CRS_METRIC``.

Métricas (sobre áreas, no píxeles):
- ``precision`` (exactitud del usuario): área correcta / área predicha.
- ``recall`` (exactitud del productor): área correcta / área de referencia.
- ``f1`` y ``iou`` (intersección sobre unión).
- ``bias``: área predicha / área de referencia (>1 sobreestima, <1 subestima).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import geopandas as gpd
import pyogrio
from shapely.geometry.base import BaseGeometry

from atlas import config, flood


@dataclass(frozen=True)
class ExtentScores:
    area_eval_km2: float
    area_pred_km2: float
    area_ref_km2: float
    area_tp_km2: float
    precision: float
    recall: float
    f1: float
    iou: float
    bias: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def _union_metric(gdf: gpd.GeoDataFrame | None) -> BaseGeometry | None:
    if gdf is None or gdf.empty:
        return None
    return gdf.to_crs(config.CRS_METRIC).geometry.make_valid().union_all()


def _ratio(num: float, den: float) -> float:
    return num / den if den > 0 else float("nan")


def compare_extents(
    predicted: gpd.GeoDataFrame,
    reference: gpd.GeoDataFrame,
    eval_area: gpd.GeoDataFrame,
    not_analysed: gpd.GeoDataFrame | None = None,
) -> ExtentScores:
    """Métricas de acuerdo espacial entre dos extensiones de inundación."""
    area = _union_metric(eval_area)
    if area is None or area.is_empty:
        raise ValueError("El área de evaluación está vacía")
    excluded = _union_metric(not_analysed)
    if excluded is not None:
        area = area.difference(excluded)
    if area.is_empty or area.area == 0:
        raise ValueError("No queda área evaluable tras descontar las zonas no analizadas")

    pred = _union_metric(predicted)
    ref = _union_metric(reference)
    pred = pred.intersection(area) if pred is not None else None
    ref = ref.intersection(area) if ref is not None else None

    a_pred = pred.area if pred is not None else 0.0
    a_ref = ref.area if ref is not None else 0.0
    a_tp = pred.intersection(ref).area if (pred is not None and ref is not None) else 0.0
    a_union = a_pred + a_ref - a_tp

    precision = _ratio(a_tp, a_pred)
    recall = _ratio(a_tp, a_ref)
    f1 = _ratio(2 * a_tp, a_pred + a_ref)
    km2 = 1e6
    return ExtentScores(
        area_eval_km2=area.area / km2,
        area_pred_km2=a_pred / km2,
        area_ref_km2=a_ref / km2,
        area_tp_km2=a_tp / km2,
        precision=precision,
        recall=recall,
        f1=f1,
        iou=_ratio(a_tp, a_union),
        bias=_ratio(a_pred, a_ref),
    )


def read_emsr_reference(zip_path: Path | str) -> dict[str, gpd.GeoDataFrame | None]:
    """Capas de un producto EMSR para validar: inundación, AOI y no analizado.

    ``not_analysed`` y ``footprint`` pueden ser ``None`` si el producto no las trae.
    """
    zip_path = Path(zip_path)
    gpkg = flood._gpkg_in_zip(zip_path)
    layers = {name for name, _ in pyogrio.list_layers(gpkg)}

    def layer(key: str) -> gpd.GeoDataFrame | None:
        name = next((n for n in layers if key in n), None)
        return gpd.read_file(gpkg, layer=name).to_crs(config.CRS_STORAGE) if name else None

    observed = layer("observedEventA")
    aoi = layer("areaOfInterestA")
    if observed is None or aoi is None:
        raise ValueError(f"El producto {zip_path.name} no tiene observedEventA/areaOfInterestA")
    return {
        "flood": flood.flood_polygons(observed),
        "aoi": aoi,
        "not_analysed": layer("notAnalysedA"),
        "footprint": layer("imageFootprintA"),
    }


def validate_gfm(stack, reference: dict[str, gpd.GeoDataFrame | None]) -> dict[str, ExtentScores]:
    """GFM (``gfm.GfmStack`` de la(s) misma(s) pasada(s)) frente a una delineación EMSR.

    Devuelve dos evaluaciones sobre ``AOI − no analizado`` de la referencia:
    - ``"observada"``: dentro de la huella GFM con dato válido (todo lo que el radar vio).
    - ``"sensible"``: además fuera de la máscara de exclusión GFM (donde GFM *puede*
      detectar agua). La diferencia entre ambas mide lo que la exclusión deja fuera.
    """
    from atlas import gfm

    predicted = gfm.mask_to_polygons(stack.max_extent, stack.transform, stack.crs)
    aoi = reference["aoi"]
    out = {}
    for name, mask in (("observada", stack.obs_days > 0), ("sensible", stack.sens_days > 0)):
        area = gfm.mask_to_polygons(mask, stack.transform, stack.crs)
        aoi_valid = aoi.to_crs(config.CRS_STORAGE)[["geometry"]].copy()
        aoi_valid["geometry"] = aoi_valid.geometry.make_valid()
        eval_area = gpd.overlay(aoi_valid, area, how="intersection", keep_geom_type=False)
        out[name] = compare_extents(predicted, reference["flood"], eval_area, reference["not_analysed"])
    return out


# --- T-20 reproducible (T-60): GFM frente a EMSR936 y EMSR939 -----------------------

#: Casos de validación. ``pasada`` fija la hora (AAAA-MM-DDTHH, UTC) de la pasada GFM;
#: si es ``None`` se evalúan todas las pasadas del intervalo con cobertura suficiente.
T20_CASES: list[dict] = [
    {
        "clave": "EMSR936_DEL_S1_2026-11-17T11", "evento": "EMSR936",
        "producto": "EMSR936_AOI01_DEL_PRODUCT_v1.zip", "inicio": "2026-11-17", "fin": "2026-11-17",
        "pasada": "2026-11-17T11", "modo": "por_pasada",
        "descripcion": "Milagro (Guayas); delineación con la misma pasada Sentinel-1",
    },
    {
        "clave": "EMSR936_MONIT01_TSX_2026-11-18T23", "evento": "EMSR936",
        "producto": "EMSR936_AOI01_DEL_MONIT01_v1.zip", "inicio": "2026-11-18", "fin": "2026-11-22",
        "pasada": None, "modo": "por_pasada",
        "descripcion": "Milagro (Guayas); monitoreo TerraSAR-X 18-nov 23:33 UTC",
    },
    {
        "clave": "EMSR939_cualitativo_GFM_2026-12-01_15", "evento": "EMSR939",
        "producto": "EMSR939_AOI01_DEL_PRODUCT_v1.zip", "inicio": "2026-12-01", "fin": "2026-12-15",
        "pasada": None, "modo": "maximo",
        "descripcion": "San Vicente (Manabí); crecida súbita urbana, PlanetScope 8-dic (cualitativo)",
    },
]

#: Fracción mínima del AOI con dato GFM válido para evaluar una pasada.
T20_MIN_COVERAGE = 0.5


def run_t20(out_path: Path | str | None = None, *, progress=print) -> dict:
    """Recalcula la validación T-20 (``D-007``) y la escribe en ``validacion_t20_gfm_emsr.json``.

    Estructura de salida (la que lee ``atlas.pipeline.validation_note``):
    ``{clave: {pasada: {"observada": métricas, "sensible": métricas}}}`` para los casos
    ``por_pasada`` y ``{clave: {"observada": ..., "sensible": ...}}`` para ``maximo``.
    Requiere los productos EMSR en ``data/raw/emsr/<evento>/`` (``flood.download_product``).
    """
    import json
    from collections import defaultdict
    from datetime import date

    from atlas import gfm

    out: dict = {}
    for case in T20_CASES:
        ref = read_emsr_reference(config.get_raw_dir("emsr", case["evento"]) / case["producto"])
        items = gfm.search_items(ref["aoi"], date.fromisoformat(case["inicio"]), date.fromisoformat(case["fin"]))
        if case["modo"] == "maximo":
            stack = gfm.build_stack(items, ref["aoi"])
            scores = validate_gfm(stack, ref)
            out[case["clave"]] = {n: s.as_dict() for n, s in scores.items()}
            progress(f"{case['clave']}: {len(stack.fechas)} días, F1 observada {scores['observada'].f1:.3f}")
            continue
        groups: dict[str, list] = defaultdict(list)
        for item in items:
            groups[item.datetime.strftime("%Y-%m-%dT%H")].append(item)
        res = {}
        for hour, its in sorted(groups.items()):
            if case["pasada"] and hour != case["pasada"]:
                continue
            stack = gfm.build_stack(its, ref["aoi"])
            coverage = float((stack.obs_days > 0).mean())
            if coverage < T20_MIN_COVERAGE:
                progress(f"{case['clave']} {hour}: cobertura {coverage:.2f} → omitida")
                continue
            scores = validate_gfm(stack, ref)
            res[hour] = {n: s.as_dict() for n, s in scores.items()}
            progress(f"{case['clave']} {hour}: cobertura {coverage:.2f}, F1 observada {scores['observada'].f1:.3f}")
        out[case["clave"]] = res

    path = Path(out_path) if out_path else config.PROJECT_ROOT / "data" / "processed" / "validacion_t20_gfm_emsr.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def agreement_layers(stack, reference: dict[str, gpd.GeoDataFrame | None], area: str = "observada") -> gpd.GeoDataFrame:
    """Polígonos de acuerdo (``acierto``/``comision``/``omision``) para mapas de validación (EPSG:4326)."""
    from atlas import gfm

    if area not in {"observada", "sensible"}:
        raise ValueError(f"area debe ser 'observada' o 'sensible', no {area!r}")
    mask = stack.obs_days > 0 if area == "observada" else stack.sens_days > 0
    zone = gfm.mask_to_polygons(mask, stack.transform, stack.crs)
    zone_m = _union_metric(zone).intersection(_union_metric(reference["aoi"]))
    excluded = _union_metric(reference["not_analysed"])
    if excluded is not None:
        zone_m = zone_m.difference(excluded)
    pred = _union_metric(gfm.mask_to_polygons(stack.max_extent, stack.transform, stack.crs))
    ref = _union_metric(reference["flood"])
    empty = zone_m.difference(zone_m)
    pred = pred.intersection(zone_m) if pred is not None else empty
    ref = ref.intersection(zone_m) if ref is not None else empty
    parts = {
        "acierto": pred.intersection(ref),
        "comision": pred.difference(ref),
        "omision": ref.difference(pred),
    }
    gdf = gpd.GeoDataFrame({"clase": list(parts)}, geometry=list(parts.values()), crs=config.CRS_METRIC)
    return gdf[~gdf.geometry.is_empty].to_crs(config.CRS_STORAGE)


def main(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Recalcula la validación T-20 de GFM frente a EMSR (D-007).")
    parser.add_argument("--salida", help="Ruta del JSON (por defecto data/processed/validacion_t20_gfm_emsr.json)")
    args = parser.parse_args(argv)
    run_t20(args.salida)


if __name__ == "__main__":
    main()
