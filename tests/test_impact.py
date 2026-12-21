import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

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
