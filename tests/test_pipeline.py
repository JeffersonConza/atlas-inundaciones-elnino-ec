"""Pruebas livianas de atlas.pipeline (sin red)."""

from __future__ import annotations

import json

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from atlas import impact, pipeline


def _t20(tmp_path):
    s = {"f1": 0.688, "iou": 0.524, "precision": 0.867, "recall": 0.57, "bias": 0.658}
    data = {
        "EMSR936_DEL_S1_2026-11-17T11": {"2026-11-17T11": {"observada": s, "sensible": {**s, "f1": 0.749}}},
        "EMSR936_MONIT01_TSX_2026-11-18T23": {"2026-11-21T23": {"observada": s, "sensible": s}},
    }
    path = tmp_path / pipeline.VALIDATION_FILE
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_validation_note(tmp_path):
    note = pipeline.validation_note(_t20(tmp_path))
    assert "F1 0,69" in note and "F1 0,75" in note and "EMSR936" in note
    assert pipeline.validation_note(tmp_path / "no_existe.json") == ""


def test_summary_from_package(tmp_path):
    parr = gpd.GeoDataFrame(
        {
            "parroquia_codigo": ["A", "B"], "parroquia": ["A", "B"], "canton_codigo": ["C", "C"],
            "canton": ["C", "C"], "provincia_codigo": ["P", "P"], "provincia": ["Manabí", "Manabí"],
        },
        geometry=[box(-80.5, -1.0, -80.4, -0.9), box(-80.4, -1.0, -80.3, -0.9)], crs="EPSG:4326",
    )
    parr["area_km2"] = parr.to_crs("EPSG:32717").area / 1e6
    exposure = pd.DataFrame({"parroquia_codigo": ["A", "B"], "population": [1000.0, 500.0],
                             "schools_count": [2, 1], "health_count": [1, 0], "roads_km": [10.0, 5.0],
                             "cropland_ha": [50.0, 0.0]})
    table, flood = impact.synthetic_package(parr, exposure)
    impact.write_package(table, flood, {"fecha_corte": "2026-12-24", "n_dias_observacion": 48, "n_escenas": 250},
                         tmp_path)
    text = pipeline.summary(tmp_path)
    assert text.startswith("Corte 2026-12-24 (48 días con pasadas, 250 escenas)")
    assert "cobertura baja" in text


def test_main_parses_arguments(monkeypatch):
    calls = {}
    monkeypatch.setattr(pipeline, "run_impact", lambda end, **kw: calls.update(end=end, **kw))
    monkeypatch.setattr(pipeline, "render_outputs", lambda cards=True: calls.update(cards=cards))
    monkeypatch.setattr(pipeline, "summary", lambda: "ok")
    pipeline.main(["--hasta", "2026-12-24", "--sin-fichas", "--usar-cache"])
    assert str(calls["end"]) == "2026-12-24" and calls["cards"] is False and calls["refresh_stack"] is False


def test_emsr_layer_has_event_columns(monkeypatch, tmp_path):
    flood_polys = gpd.GeoDataFrame({"event_type": ["5-Flood"]}, geometry=[box(0, 0, 1, 1)], crs="EPSG:4326")
    zip_path = tmp_path / "x.zip"
    zip_path.write_bytes(b"")
    monkeypatch.setattr(pipeline, "EMSR_COMPLEMENTARIOS",
                        [{"evento": "EMSR999", "producto": "x.zip", "fecha_imagen": "2026-01-01", "lugar": "X"}])
    monkeypatch.setattr(pipeline.config, "get_raw_dir", lambda *parts: tmp_path)
    monkeypatch.setattr(pipeline.flood, "read_observed_event", lambda p: flood_polys)
    layer = pipeline.emsr_complementary_layer()
    assert list(layer.columns) == ["evento", "fuente", "fecha_imagen", "geometry"]
    assert layer["evento"].tolist() == ["EMSR999"]


def test_figures_changed_ignores_numeric_noise(tmp_path):
    base = pd.DataFrame({"parroquia_codigo": ["A", "B"], "parroquia": ["A", "B"],
                         "area_inundada_km2": [0.04157397157006176, 0.0], "cobertura_baja": [True, True]})
    prev, cur = tmp_path / "prev.csv", tmp_path / "cur.csv"
    base.to_csv(prev, index=False)
    noisy = base.assign(area_inundada_km2=[0.04157397157001494, 0.0])
    noisy.to_csv(cur, index=False)
    assert pipeline.figures_changed(prev, cur) is False
    base.assign(area_inundada_km2=[0.05, 0.0]).to_csv(cur, index=False)
    assert pipeline.figures_changed(prev, cur) is True
    base.assign(cobertura_baja=[True, False]).to_csv(cur, index=False)
    assert pipeline.figures_changed(prev, cur) is True
    assert pipeline.figures_changed(tmp_path / "no_existe.csv", cur) is True


def test_comparar_exit_codes(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "figures_changed", lambda prev, cur: False)
    with pytest.raises(SystemExit) as exc:
        pipeline.main(["--comparar", str(tmp_path / "prev.csv")])
    assert exc.value.code == 2
    monkeypatch.setattr(pipeline, "figures_changed", lambda prev, cur: True)
    with pytest.raises(SystemExit) as exc:
        pipeline.main(["--comparar", str(tmp_path / "prev.csv")])
    assert exc.value.code == 0
