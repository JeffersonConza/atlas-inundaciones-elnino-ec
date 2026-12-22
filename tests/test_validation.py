import math

import geopandas as gpd
import pytest
from shapely.geometry import box

from atlas import validation

# Celda de 0.01° (~1.11 km) cerca del ecuador, zona UTM 17S
X0, Y0, D = -79.60, -2.10, 0.01


def _gdf(*geoms):
    return gpd.GeoDataFrame(geometry=list(geoms), crs="EPSG:4326")


def _cell(i, j, w=1, h=1):
    return box(X0 + i * D, Y0 + j * D, X0 + (i + w) * D, Y0 + (j + h) * D)


AOI = _gdf(_cell(0, 0, 4, 1))  # 4 celdas en fila


def test_perfect_agreement():
    s = validation.compare_extents(_gdf(_cell(1, 0)), _gdf(_cell(1, 0)), AOI)
    assert s.precision == pytest.approx(1) and s.recall == pytest.approx(1)
    assert s.iou == pytest.approx(1) and s.bias == pytest.approx(1)


def test_half_overlap():
    # predicho = celdas 0–1, referencia = celdas 1–2 → TP = 1 celda
    s = validation.compare_extents(_gdf(_cell(0, 0, 2)), _gdf(_cell(1, 0, 2)), AOI)
    assert s.precision == pytest.approx(0.5, rel=1e-3)
    assert s.recall == pytest.approx(0.5, rel=1e-3)
    assert s.iou == pytest.approx(1 / 3, rel=1e-3)
    assert s.f1 == pytest.approx(0.5, rel=1e-3)


def test_underestimation_bias():
    s = validation.compare_extents(_gdf(_cell(0, 0)), _gdf(_cell(0, 0, 2)), AOI)
    assert s.bias == pytest.approx(0.5, rel=1e-3)
    assert s.precision == pytest.approx(1, rel=1e-3)
    assert s.recall == pytest.approx(0.5, rel=1e-3)


def test_outside_aoi_and_not_analysed_are_ignored():
    pred = _gdf(_cell(0, 0, 2), _cell(10, 0))  # una celda fuera del AOI
    ref = _gdf(_cell(0, 0, 2))
    excl = _gdf(_cell(1, 0))  # la celda 1 no fue analizada por la referencia
    s = validation.compare_extents(pred, ref, AOI, not_analysed=excl)
    assert s.precision == pytest.approx(1, rel=1e-3)
    assert s.area_eval_km2 == pytest.approx(3 * s.area_ref_km2, rel=1e-3)


def test_empty_prediction_gives_zero_recall():
    s = validation.compare_extents(_gdf(), _gdf(_cell(0, 0)), AOI)
    assert s.recall == 0 and math.isnan(s.precision)


def test_empty_eval_area_raises():
    with pytest.raises(ValueError):
        validation.compare_extents(_gdf(_cell(0, 0)), _gdf(_cell(0, 0)), _gdf())


def test_fully_excluded_eval_area_raises():
    with pytest.raises(ValueError):
        validation.compare_extents(_gdf(_cell(0, 0)), _gdf(_cell(0, 0)), AOI, not_analysed=AOI)


def test_empty_reference():
    s = validation.compare_extents(_gdf(_cell(0, 0)), _gdf(), AOI)
    assert s.precision == 0
    assert math.isnan(s.recall) and math.isnan(s.bias)


def test_validate_gfm_observed_vs_sensitive():
    import numpy as np
    from rasterio.transform import from_origin

    from atlas import gfm

    crs = "EPSG:32717"
    tr = from_origin(600_000, 9_800_000, 20, 20)
    flood = np.zeros((10, 10), dtype="uint8")
    flood[0:5, 0:5] = 1  # GFM: 100 m × 100 m en la esquina
    obs = np.ones((10, 10), dtype="uint8")
    sens = np.ones((10, 10), dtype="uint8")
    sens[:, 5:] = 0  # mitad derecha excluida
    stack = gfm.GfmStack(flood, obs, sens, tr, crs, [], [])

    aoi = gpd.GeoDataFrame(geometry=[box(600_000, 9_799_800, 600_200, 9_800_000)], crs=crs)
    ref_flood = gpd.GeoDataFrame(
        geometry=[box(600_000, 9_799_900, 600_100, 9_800_000), box(600_100, 9_799_800, 600_200, 9_799_900)],
        crs=crs,
    )  # la esquina de GFM + un cuadro en la zona excluida
    ref = {"aoi": aoi, "flood": ref_flood, "not_analysed": None, "footprint": None}
    s = validation.validate_gfm(stack, ref)
    assert s["observada"].precision == pytest.approx(1.0)
    assert s["observada"].recall == pytest.approx(0.5)
    assert s["sensible"].recall == pytest.approx(1.0)
    assert s["sensible"].area_eval_km2 == pytest.approx(0.02)
