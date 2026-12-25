import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point, box

from atlas import config, impact


def _parroquias():
    rows = []
    for i, code in enumerate(["EC130150", "EC130151", "EC130250"]):
        rows.append({
            "parroquia_codigo": code, "parroquia": f"P{i}", "canton_codigo": code[:6],
            "canton": f"C{code[4:6]}", "provincia_codigo": "EC13", "provincia": "Manabi",
            "geometry": box(-80.5 + i * 0.1, -1.1, -80.42 + i * 0.1, -1.02),
        })
    g = gpd.GeoDataFrame(rows, crs="EPSG:4326")
    g["area_km2"] = g.to_crs(config.CRS_METRIC).area / 1e6
    return g


def _exposure():
    return pd.DataFrame({
        "parroquia_codigo": ["EC130150", "EC130151", "EC130250"],
        "population": [10000.0, 0.0, 500.0], "schools_count": [10, 0, 2],
        "health_count": [3, 0, 1], "roads_km": [50.0, 5.0, 8.0], "cropland_ha": [100.0, 0.0, 20.0],
    })


def test_pct_is_nan_when_total_zero():
    out = impact.pct(pd.Series([0.0, 5.0]), pd.Series([0.0, 10.0]))
    assert np.isnan(out[0]) and out[1] == 50.0


def test_synthetic_package_respects_contract(tmp_path):
    table, flood = impact.synthetic_package(_parroquias(), _exposure(), seed=1)
    paths = impact.write_package(table, flood, {"sintetico": True, "n_escenas": 0}, tmp_path)
    csv = pd.read_csv(paths["csv"])
    assert list(csv.columns) == impact.BASE_COLUMNS + impact.METRIC_COLUMNS
    assert len(csv) == 3
    assert (csv["area_inundada_km2"] <= csv["area_km2"] + 1e-9).all()
    assert (csv["poblacion_expuesta"] <= csv["poblacion_total"] + 1e-9).all()
    assert (csv["escuelas_expuestas"] <= csv["escuelas_total"]).all()
    assert np.isnan(csv.loc[csv.poblacion_total == 0, "pct_poblacion_expuesta"]).all()
    assert csv["cobertura_baja"].tolist() == (csv["pct_area_observada"] < 50).tolist()
    import pyogrio
    assert {n for n, _ in pyogrio.list_layers(paths["gpkg"])} == {"parroquias", "inundacion_max"}
    meta = json.loads(paths["meta"].read_text(encoding="utf-8"))
    assert meta["sintetico"] is True and meta["aviso"] == config.DISCLAIMER
    assert meta["version_esquema"] == "1.0" and len(meta["limitaciones"]) == 4


def test_missing_column_raises():
    with pytest.raises(KeyError):
        impact.finalize_table(pd.DataFrame({"parroquia_codigo": ["x"]}))


# --- motor real ---------------------------------------------------------------
import rasterio
from rasterio.transform import from_origin

PX = 0.001  # tamaño de píxel (°)
X0R, Y0R = -80.50, -1.00


def _pop_raster(tmp_path, value=100.0, n=10):
    path = tmp_path / "pop.tif"
    with rasterio.open(
        path, "w", driver="GTiff", height=n, width=n, count=1, dtype="float32",
        crs="EPSG:4326", transform=from_origin(X0R, Y0R, PX, PX), nodata=-99999.0,
    ) as dst:
        dst.write(np.full((1, n, n), value, dtype="float32"))
    return path


def _pieces(*geoms):
    return gpd.GeoDataFrame(
        {"parroquia_codigo": [f"P{i}" for i in range(len(geoms))]}, geometry=list(geoms), crs="EPSG:4326"
    ).to_crs(config.CRS_METRIC)


def test_population_exposed_half_pixel(tmp_path):
    half = box(X0R, Y0R - PX, X0R + PX / 2, Y0R)  # medio píxel
    out = impact.population_exposed(_pop_raster(tmp_path), _pieces(half))
    assert out["P0"] == pytest.approx(50.0, rel=0.05)


def test_population_exposed_subpixel_is_not_zero(tmp_path):
    quarter = box(X0R + 3.2 * PX, Y0R - 3.7 * PX, X0R + 3.7 * PX, Y0R - 3.2 * PX)  # 0,25 píxel, sin centro
    out = impact.population_exposed(_pop_raster(tmp_path), _pieces(quarter))
    assert out["P0"] == pytest.approx(25.0, rel=0.15)


def test_population_exposed_full_block(tmp_path):
    block = box(X0R + 2 * PX, Y0R - 5 * PX, X0R + 5 * PX, Y0R - 2 * PX)  # 3×3 píxeles
    out = impact.population_exposed(_pop_raster(tmp_path), _pieces(block))
    assert out["P0"] == pytest.approx(900.0, rel=0.02)


def test_compute_impact_contract(tmp_path):
    parr = _parroquias()
    baseline = _exposure()
    flood = gpd.GeoDataFrame(geometry=[box(-80.49, -1.09, -80.46, -1.06)], crs="EPSG:4326")  # solo en P0
    observed = gpd.GeoDataFrame(geometry=[box(-80.6, -1.2, -80.3, -0.9)], crs="EPSG:4326")  # P0 y P1, no P2
    table, flood_layer = impact.compute_impact(
        parr, flood, baseline, population_raster=_pop_raster(tmp_path, n=200),
        observed=observed, n_observaciones=12,
    )
    t = table.set_index("parroquia_codigo")
    assert list(table.columns) == impact.BASE_COLUMNS + impact.METRIC_COLUMNS + ["geometry"]
    assert len(table) == 3
    assert t.loc["EC130150", "area_inundada_km2"] > 0
    assert t.loc["EC130151", "area_inundada_km2"] == 0
    assert t.loc["EC130250", "pct_area_observada"] == pytest.approx(0, abs=1e-6)
    assert bool(t.loc["EC130250", "cobertura_baja"]) is True
    assert t.loc["EC130150", "pct_area_observada"] == pytest.approx(100, rel=1e-6)
    assert (t["poblacion_expuesta"] <= t["poblacion_total"] + 1e-9).all()
    assert len(flood_layer) == 1 and flood_layer.crs.to_string() == "EPSG:4326"


def test_compute_impact_without_flood(tmp_path):
    empty = gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    table, flood_layer = impact.compute_impact(
        _parroquias(), empty, _exposure(), population_raster=_pop_raster(tmp_path)
    )
    assert (table["area_inundada_km2"] == 0).all() and flood_layer.empty


def test_compute_impact_partial_osm_layers(tmp_path):
    """Solo escuelas (sin salud ni vías): no debe fallar y las capas faltantes quedan en 0."""
    flood = gpd.GeoDataFrame(geometry=[box(-80.49, -1.09, -80.46, -1.06)], crs="EPSG:4326")
    schools = gpd.GeoDataFrame(geometry=[Point(-80.475, -1.075), Point(-80.2, -1.5)], crs="EPSG:4326")
    table, _ = impact.compute_impact(
        _parroquias(), flood, _exposure(), population_raster=_pop_raster(tmp_path), schools=schools
    )
    t = table.set_index("parroquia_codigo")
    assert t.loc["EC130150", "escuelas_expuestas"] == 1
    assert (table["salud_expuestos"] == 0).all() and (table["vias_expuestas_km"] == 0).all()


def test_compute_impact_accepts_observed_series(tmp_path):
    flood = gpd.GeoDataFrame(geometry=[box(-80.49, -1.09, -80.46, -1.06)], crs="EPSG:4326")
    obs = pd.Series({"EC130150": 80.0, "EC130151": 30.0})  # EC130250 falta → 0
    table, _ = impact.compute_impact(
        _parroquias(), flood, _exposure(), population_raster=_pop_raster(tmp_path), observed=obs
    )
    t = table.set_index("parroquia_codigo")
    assert t.loc["EC130150", "pct_area_observada"] == 80.0
    assert bool(t.loc["EC130151", "cobertura_baja"]) and t.loc["EC130250", "pct_area_observada"] == 0.0


def test_sensitive_column_drives_low_coverage(tmp_path):
    """D-011: con pct_area_sensible, cobertura_baja = sensible < 50 y se conserva pct_area_observada."""
    flood = gpd.GeoDataFrame(geometry=[box(-80.49, -1.09, -80.46, -1.06)], crs="EPSG:4326")
    sens = pd.Series({"EC130150": 60.0, "EC130151": 10.0, "EC130250": 49.9})
    table, _ = impact.compute_impact(
        _parroquias(), flood, _exposure(), population_raster=_pop_raster(tmp_path), sensible=sens
    )
    t = table.set_index("parroquia_codigo")
    cols = list(table.columns)
    assert cols.index("pct_area_sensible") == cols.index("pct_area_observada") + 1
    assert (t["pct_area_observada"] == 100.0).all()
    assert t["cobertura_baja"].tolist() == [False, True, True]


def test_write_package_extra_layer(tmp_path):
    import pyogrio

    parr = _parroquias()
    table, flood = impact.synthetic_package(parr, _exposure())
    emsr = gpd.GeoDataFrame({"evento": ["EMSR939"]}, geometry=[box(-80.48, -1.08, -80.47, -1.07)], crs="EPSG:4326")
    paths = impact.write_package(table, flood, {}, tmp_path, extra_layers={impact.LAYER_EMSR: emsr})
    layers = [name for name, _ in pyogrio.list_layers(paths["gpkg"])]
    assert layers == [impact.LAYER_PARROQUIAS, impact.LAYER_FLOOD, impact.LAYER_EMSR]


def test_subdivided_pieces_keep_area_and_road_length():
    from shapely.geometry import LineString, Point

    from atlas import impact

    # Polígono "pixelado" con muchos vértices (anillo dentado) en UTM 17S
    blob = Point(600_000, 9_800_000).buffer(3_000, quad_segs=400).difference(
        Point(600_500, 9_800_200).buffer(800, quad_segs=200))
    pieces = gpd.GeoDataFrame({"parroquia_codigo": ["130101"]}, geometry=[blob], crs="EPSG:32717")
    small = impact.subdivide_pieces(pieces, max_vertices=50)
    assert len(small) > 4 and (small["parroquia_codigo"] == "130101").all()
    assert abs(small.area.sum() - blob.area) < 1e-3 * blob.area
    roads = gpd.GeoDataFrame(geometry=[LineString([(595_000, 9_800_000), (605_000, 9_800_100)]),
                                       LineString([(600_000, 9_795_000), (600_100, 9_805_000)])], crs="EPSG:32717")
    expected = roads.geometry.intersection(blob).length.sum() / 1000
    got = impact.roads_km_exposed(pieces, roads)
    assert got.index.tolist() == ["130101"] and abs(got.iloc[0] - expected) < 1e-6
