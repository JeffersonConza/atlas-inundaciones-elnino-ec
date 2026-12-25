import numpy as np
import geopandas as gpd
import pytest
from affine import Affine
from shapely.geometry import box

from atlas import gfm, recurrence

# 4 columnas de 0.01° (~1.1 km) cerca de Milagro; 1 fila
X0, Y0, D = -79.60, -2.10, 0.01
TR = Affine(D, 0, X0, 0, -D, Y0 + D)


def _stack(flood, sens):
    flood = np.array([flood], dtype="uint16")
    sens = np.array([sens], dtype="uint16")
    return gfm.GfmStack(flood_days=flood, obs_days=np.maximum(sens, flood), sens_days=sens,
                        transform=TR, crs="EPSG:4326", fechas=[], item_ids=[])


def test_classify_classes_and_nodata():
    flood = np.array([[0, 1, 5, 30, 3]], dtype="uint16")
    sens = np.array([[40, 40, 40, 40, 5]], dtype="uint16")
    cls = recurrence.classify(flood, sens)
    assert cls.tolist() == [[0, 1, 2, 3, recurrence.NODATA]]


def test_ratio_percent():
    pct = recurrence.ratio_percent(np.array([[0, 10, 40]], dtype="uint16"), np.array([[40, 40, 40]], dtype="uint16"))
    assert pct.tolist() == [[0, 25, 100]]


def test_compute_recurrence_table_and_polygons():
    st = _stack([0, 1, 5, 30], [40, 40, 40, 40])
    parr = gpd.GeoDataFrame(
        {"parroquia_codigo": ["A", "B"], "parroquia": ["A", "B"], "area_km2": [2.5, 2.5]},
        geometry=[box(X0, Y0, X0 + 2 * D, Y0 + D), box(X0 + 2 * D, Y0, X0 + 4 * D, Y0 + D)], crs="EPSG:4326",
    )
    table, polys = recurrence.compute_recurrence(st, parr)
    t = table.set_index("parroquia_codigo")
    assert set(polys["clase"]) == {"ocasional", "recurrente", "persistente"}
    assert t.loc["A", "area_ocasional_km2"] == pytest.approx(1.23, rel=0.05)  # 1 celda ~1.11 × 1.11 km
    assert t.loc["A", "area_recurrente_o_persistente_km2"] == 0
    assert t.loc["B", "area_recurrente_km2"] == pytest.approx(t.loc["B", "area_persistente_km2"], rel=0.01)
    assert t.loc["B", "dias_inundado_max"] == 30
    assert t.loc["B", "recurrencia_media_pct"] == pytest.approx(100 * (5 / 40 + 30 / 40) / 2)
    assert table.iloc[0]["parroquia_codigo"] == "B"  # ordenada por área recurrente


def test_write_package(tmp_path):
    st = _stack([0, 2, 2, 0], [40, 40, 40, 40])
    parr = gpd.GeoDataFrame({"parroquia_codigo": ["A"], "area_km2": [5.0]},
                            geometry=[box(X0, Y0, X0 + 4 * D, Y0 + D)], crs="EPSG:4326")
    table, polys = recurrence.compute_recurrence(st, parr)
    paths = recurrence.write_package(table, polys, {"fecha_corte": "2026-12-23"}, tmp_path)
    meta = __import__("json").loads(paths["meta"].read_text(encoding="utf-8"))
    assert meta["aviso"].startswith("Estimación satelital independiente")
    assert meta["fecha_corte"] == "2026-12-23" and len(meta["limitaciones"]) == 4
    assert gpd.read_file(paths["gpkg"], layer=recurrence.LAYER).crs.to_epsg() == 4326
