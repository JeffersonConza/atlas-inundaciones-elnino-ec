"""Pruebas de atlas.gfm con tiles locales falsos (sin red)."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from atlas import gfm

CRS = "EPSG:27707"
X0, Y0 = 4_800_000.0, 7_000_000.0  # origen del tile falso (múltiplo de 20 m)
N = 50  # tile de 50 × 50 px (1 km)


def _tif(path, arr):
    with rasterio.open(
        path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1, dtype="uint8",
        crs=CRS, transform=from_origin(X0, Y0, 20, 20), nodata=255,
    ) as dst:
        dst.write(arr, 1)
    return str(path)


def _item(tmp_path, name, when, flood, excl):
    return SimpleNamespace(
        id=name,
        datetime=when,
        properties={"proj:wkt2": CRS, "Equi7Tile": "SA020M_TEST", "parent": name, "processing:version": "test"},
        assets={
            gfm.FLOOD_ASSET: SimpleNamespace(href=_tif(tmp_path / f"{name}_f.tif", flood)),
            gfm.EXCLUSION_ASSET: SimpleNamespace(href=_tif(tmp_path / f"{name}_e.tif", excl)),
        },
    )


def _aoi():
    # AOI = 20 × 20 px empezando en el píxel (10, 10) del tile
    return gpd.GeoDataFrame(
        {"parroquia_codigo": ["A"]},
        geometry=[box(X0 + 200, Y0 - 600, X0 + 600, Y0 - 200)],
        crs=CRS,
    )


@pytest.fixture
def items(tmp_path):
    d1 = datetime(2026, 11, 1, 11, 0, tzinfo=timezone.utc)
    d2 = datetime(2026, 11, 13, 11, 0, tzinfo=timezone.utc)
    zeros = np.zeros((N, N), dtype="uint8")

    f1 = zeros.copy()
    f1[15, 15] = 1  # inundado el día 1
    e1 = zeros.copy()
    e1[10:12, :] = 1  # dos filas excluidas

    # Mismo día, escena contigua que se solapa: no debe contar dos veces
    f1b = np.full((N, N), 255, dtype="uint8")
    f1b[10:20, :] = 0
    f1b[15, 15] = 1

    # Día 2: mitad del tile sin dato (fuera de la pasada), otro píxel inundado
    f2 = zeros.copy()
    f2[:, 20:] = 255
    f2[12, 12] = 1

    return [
        _item(tmp_path, "d1a", d1, f1, e1),
        _item(tmp_path, "d1b", d1.replace(minute=1), f1b, e1),  # misma máscara estática
        _item(tmp_path, "d2", d2, f2, zeros),
    ]


def test_aoi_grid_is_aligned():
    tr, w, h = gfm.aoi_grid(_aoi(), CRS)
    assert (tr.c, tr.f, w, h) == (X0 + 200, Y0 - 200, 20, 20)


def test_build_stack_counts_days(items):
    stack = gfm.build_stack(items, _aoi(), max_workers=2)
    assert stack.flood_days.shape == (20, 20)
    assert len(stack.fechas) == 2
    # (15,15) del tile → (5,5) en la malla: inundado solo el día 1 (dos escenas = 1 día)
    assert stack.flood_days[5, 5] == 1
    assert stack.flood_days[2, 2] == 1  # (12,12) inundado el día 2
    assert stack.max_extent.sum() == 2
    # observación: columnas 0–9 de la malla (tile 10–19) observadas ambos días; el resto solo el día 1
    assert stack.obs_days[0, 0] == 2 and stack.obs_days[0, 15] == 1
    # filas excluidas el día 1 (tile 10–11 → malla 0–1) solo son sensibles el día 2 donde hay dato
    assert stack.sens_days[0, 0] == 1 and stack.sens_days[0, 15] == 0 and stack.sens_days[5, 15] == 1


def test_stack_roundtrip_and_zonal(items, tmp_path):
    stack = gfm.build_stack(items, _aoi(), max_workers=1)
    path = stack.save(tmp_path / "stack.tif")
    back = gfm.GfmStack.load(path)
    assert np.array_equal(back.flood_days, stack.flood_days)
    assert back.fechas == stack.fechas

    z = gfm.zonal_stats(back, _aoi(), block_rows=7)
    assert z.loc["A", "pct_area_observada"] == pytest.approx(100.0)
    # 2 filas × 10 columnas nunca sensibles (excluidas el día 1, sin dato el día 2)
    assert z.loc["A", "pct_area_sensible"] == pytest.approx(100.0 * (400 - 20) / 400)
    assert z.loc["A", "n_observaciones"] == pytest.approx((200 * 2 + 200 * 1) / 400)


def test_mask_to_polygons_area(items):
    stack = gfm.build_stack(items, _aoi(), max_workers=1)
    polys = gfm.mask_to_polygons(stack.max_extent, stack.transform, stack.crs)
    assert len(polys) == 2 and polys.crs.to_string() == "EPSG:4326"
    assert polys.to_crs(CRS).area.sum() == pytest.approx(2 * 400.0, rel=1e-6)


def test_build_stack_requires_items():
    with pytest.raises(ValueError):
        gfm.build_stack([], _aoi())


def test_read_item_skips_items_without_exclusion_mask():
    from types import SimpleNamespace
    from affine import Affine
    item = SimpleNamespace(id="X", assets={gfm.FLOOD_ASSET: SimpleNamespace(href="no-se-abre.tif")})
    with pytest.warns(UserWarning, match="sin exclusion_mask"):
        assert gfm._read_item(item, Affine.identity(), 10, 10, True) is None
