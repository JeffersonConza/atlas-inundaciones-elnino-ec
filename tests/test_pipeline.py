"""Pruebas livianas de atlas.pipeline (sin red)."""

from __future__ import annotations

import numpy as np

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


def _package(tmp_path, *, emsr=False):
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
    table, _ = impact.synthetic_package(parr, exposure)
    # Inundación fija (el generador sintético es aleatorio y puede no inundar ninguna de 2 parroquias)
    flood = gpd.GeoDataFrame(geometry=[box(-80.48, -0.99, -80.42, -0.95)], crs="EPSG:4326")
    extra = None
    if emsr:
        extra = {impact.LAYER_EMSR: gpd.GeoDataFrame(
            {"evento": ["EMSR939"], "fuente": ["Copernicus EMS Rapid Mapping"], "fecha_imagen": ["2026-12-08"]},
            geometry=[box(-80.45, -0.98, -80.44, -0.97)], crs="EPSG:4326")}
    impact.write_package(table, flood, {"provincia": "Manabí", "fecha_inicio": "2026-08-29", "fecha_corte": "2026-12-24",
                                        "n_dias_observacion": 48, "n_escenas": 250},
                         tmp_path, extra_layers=extra)
    return tmp_path


def test_summary_from_package(tmp_path):
    _package(tmp_path)
    text = pipeline.summary(tmp_path)
    assert text.startswith("Corte 2026-12-24 (48 días con pasadas, 250 escenas)")
    assert "cobertura baja" in text


def test_main_parses_arguments(monkeypatch):
    calls = {"provs": []}
    monkeypatch.setattr(pipeline, "run_impact", lambda end, **kw: (calls.update(end=end, **kw), calls["provs"].append(kw["prov"])))
    monkeypatch.setattr(pipeline, "render_outputs",
                        lambda cards=True, prov="manabi", cantons=None: calls.update(cards=cards, cantons=cantons))
    monkeypatch.setattr(pipeline, "run_recurrence", lambda end, **kw: calls.update(rec_end=end))
    monkeypatch.setattr(pipeline, "recurrence_summary", lambda prov="manabi": "rec")
    monkeypatch.setattr(pipeline, "summary", lambda prov="manabi": "ok")
    monkeypatch.setattr(pipeline, "short_summary", lambda provs=None: "corto")
    pipeline.main(["--hasta", "2026-12-24", "--sin-fichas", "--usar-cache", "--provincias", "manabi,los_rios"])
    assert str(calls["end"]) == "2026-12-24" and calls["cards"] is False and calls["refresh_stack"] is False
    assert str(calls["rec_end"]) == "2026-12-24" and calls["provs"] == ["manabi", "los_rios"]


def test_main_rejects_unknown_province(monkeypatch):
    monkeypatch.setattr(pipeline, "run_impact", lambda *a, **k: pytest.fail("no debía empezar"))
    with pytest.raises(ValueError):
        pipeline.main(["--provincias", "manabi,pichincha"])


def test_main_summary_is_second_to_last_line(monkeypatch, capsys):
    # La Action toma la penúltima línea del log como resumen del PR
    for name in ("run_impact", "run_recurrence", "render_outputs"):
        monkeypatch.setattr(pipeline, name, lambda *a, **kw: None)
    monkeypatch.setattr(pipeline, "recurrence_summary", lambda prov="manabi": "rec")
    monkeypatch.setattr(pipeline, "summary", lambda prov="manabi": "ok")
    monkeypatch.setattr(pipeline, "short_summary", lambda provs=None: "RESUMEN")
    pipeline.main(["--hasta", "2026-12-24"])
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-2] == "RESUMEN"


def test_short_summary_multiple_provinces(tmp_path):
    _package(tmp_path)
    for name in ("manabi_impacto_parroquias.csv", "manabi_impacto_meta.json"):
        (tmp_path / name.replace("manabi", "los_rios")).write_bytes((tmp_path / name).read_bytes())
    text = pipeline.short_summary(tmp_path, ["manabi", "los_rios", "guayas"])  # guayas sin datos: se omite
    assert text.startswith("Corte 2026-12-24: Manabí ") and " · Los Ríos " in text and "Guayas" not in text

    meta = tmp_path / "los_rios_impacto_meta.json"
    m = json.loads(meta.read_text(encoding="utf-8"))
    m["fecha_corte"] = "2026-12-20"  # provincia con corte anterior al final: manda la fecha más reciente
    meta.write_text(json.dumps(m), encoding="utf-8")
    assert pipeline.short_summary(tmp_path, ["manabi", "los_rios"]).startswith("Corte 2026-12-24: ")


def test_recurrence_summary(tmp_path):
    pd.DataFrame({"parroquia": ["A", "B"], "area_recurrente_km2": [1234.5, 0.0], "area_persistente_km2": [0.25, 0.0],
                  "area_recurrente_o_persistente_km2": [1234.75, 0.0], "poblacion_zona_recurrente": [1500.4, 0.0]}
                 ).to_csv(tmp_path / "manabi_recurrencia_parroquias.csv", index=False)
    text = pipeline.recurrence_summary(tmp_path)
    assert "1 234,50 km² recurrente" in text and "población en zona recurrente 1 500" in text
    assert text.endswith("(principales: A).") and "1/2" in text


def test_emsr_layer_has_event_columns(monkeypatch, tmp_path):
    flood_polys = gpd.GeoDataFrame({"event_type": ["5-Flood"]}, geometry=[box(0, 0, 1, 1)], crs="EPSG:4326")
    zip_path = tmp_path / "x.zip"
    zip_path.write_bytes(b"")
    monkeypatch.setattr(pipeline, "EMSR_COMPLEMENTARIOS",
                        {"manabi": [{"evento": "EMSR999", "producto": "x.zip", "fecha_imagen": "2026-01-01", "lugar": "X"}]})
    monkeypatch.setattr(pipeline.config, "get_raw_dir", lambda *parts: tmp_path)
    monkeypatch.setattr(pipeline.flood, "read_observed_event", lambda p: flood_polys)
    layer = pipeline.emsr_complementary_layer()
    assert list(layer.columns) == ["evento", "fuente", "fecha_imagen", "geometry"]
    assert layer["evento"].tolist() == ["EMSR999"]
    assert pipeline.emsr_complementary_layer("los_rios").empty  # provincia sin EMSR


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


def test_render_outputs_exports_web_layers_and_validation(tmp_path):
    processed = _package(tmp_path / "processed", emsr=True)
    _t20(processed)
    docs = tmp_path / "docs"
    out = pipeline.render_outputs(processed, docs, cards=False)
    data_dir = docs / "data"
    names = ["manabi_parroquias_web.geojson", "manabi_inundacion_gfm_web.geojson", "manabi_inundacion_emsr_web.geojson"]
    for name in names:
        gj = json.loads((data_dir / name).read_text(encoding="utf-8"))
        assert gj["type"] == "FeatureCollection" and gj["features"], name
    assert len(json.loads((data_dir / names[0]).read_text(encoding="utf-8"))["features"]) == 2
    assert set(out["geojson"]) == {"parroquias_geojson", "gfm_geojson", "emsr_geojson"}
    copied = data_dir / pipeline.VALIDATION_FILE
    assert out["validacion"] == copied
    assert json.loads(copied.read_text(encoding="utf-8")) == json.loads((processed / pipeline.VALIDATION_FILE).read_text(encoding="utf-8"))
    assert not (docs / "fichas").exists()


def test_render_outputs_without_validation_file(tmp_path):
    processed = _package(tmp_path / "processed")
    out = pipeline.render_outputs(processed, tmp_path / "docs", cards=False)
    assert "validacion" not in out
    assert not (tmp_path / "docs" / "data" / pipeline.VALIDATION_FILE).exists()


def test_run_recurrence_reuses_cached_stack(monkeypatch, tmp_path):
    # No debe reconstruir el acumulado aunque su última pasada sea anterior al corte
    from datetime import date
    from types import SimpleNamespace
    cached = SimpleNamespace(fechas=[date(2026, 12, 23)])
    monkeypatch.setattr(pipeline, "load_parroquias", lambda prov="manabi": "parr")
    monkeypatch.setattr(pipeline.gfm, "stack_path", lambda name="manabi": tmp_path / "stack.tif")
    (tmp_path / "stack.tif").write_bytes(b"x")
    monkeypatch.setattr(pipeline.gfm.GfmStack, "load", classmethod(lambda cls, p: cached))
    monkeypatch.setattr(pipeline, "build_or_load_stack", lambda *a, **k: pytest.fail("reconstruyó el acumulado"))
    monkeypatch.setattr(pipeline.exposure, "download_worldpop", lambda parr, **kw: "pop.tif")
    seen = {}
    monkeypatch.setattr(pipeline.recurrence, "compute_recurrence",
                        lambda stack, parr, population_raster: (seen.update(stack=stack), ("t", "p"))[1])
    monkeypatch.setattr(pipeline.recurrence, "write_package", lambda *a, **k: {})
    pipeline.run_recurrence(date(2026, 12, 28), out_dir=tmp_path)
    assert seen["stack"] is cached


def test_any_figures_changed_with_directory(tmp_path):
    prev, cur = tmp_path / "prev", tmp_path / "cur"
    prev.mkdir(); cur.mkdir()
    df = pd.DataFrame({"parroquia_codigo": ["A"], "area_inundada_km2": [1.0]})
    for prov in ("manabi", "guayas"):
        df.to_csv(prev / f"{prov}_impacto_parroquias.csv", index=False)
        df.to_csv(cur / f"{prov}_impacto_parroquias.csv", index=False)
    assert pipeline.any_figures_changed(prev, cur) is False
    df.assign(area_inundada_km2=[2.0]).to_csv(cur / "guayas_impacto_parroquias.csv", index=False)
    assert pipeline.any_figures_changed(prev, cur) is True
    df.to_csv(cur / "guayas_impacto_parroquias.csv", index=False)
    df.to_csv(cur / "los_rios_impacto_parroquias.csv", index=False)  # provincia nueva → cambio
    assert pipeline.any_figures_changed(prev, cur) is True


def test_exposure_cache_kwargs():
    assert pipeline._exposure_kwargs("manabi") == {}
    assert pipeline._exposure_kwargs("guayas") == {"cache_tag": "guayas"}


def test_split_persistent_excludes_paddy_like_pixels():
    from types import SimpleNamespace
    flood = np.array([[0, 1, 6, 2]], dtype="uint16")   # días inundados
    sens = np.array([[12, 12, 12, 12]], dtype="uint16")  # días sensibles
    stack = SimpleNamespace(flood_days=flood, sens_days=sens, max_extent=flood > 0)
    inside = np.array([[True, True, True, False]])
    impacto, persist = pipeline.split_persistent(stack, inside)
    assert impacto.tolist() == [[False, True, False, False]]  # 6/12 = 50 % → persistente; col 3 fuera
    assert persist.tolist() == [[False, False, True, False]]


def test_render_outputs_non_main_province_exports_web_geojson(tmp_path):
    processed = tmp_path / "processed"
    parr = gpd.GeoDataFrame(
        {
            "parroquia_codigo": ["EC090650", "EC090652"], "parroquia": ["Daule", "Laurel"],
            "canton_codigo": ["EC0906", "EC0906"], "canton": ["Daule", "Daule"],
            "provincia_codigo": ["EC09", "EC09"], "provincia": ["Guayas", "Guayas"],
        },
        geometry=[box(-80.0, -1.9, -79.9, -1.8), box(-79.9, -1.9, -79.8, -1.8)], crs="EPSG:4326",
    )
    parr["area_km2"] = parr.to_crs("EPSG:32717").area / 1e6
    exp = pd.DataFrame({
        "parroquia_codigo": ["EC090650", "EC090652"], "population": [1000.0, 500.0],
        "schools_count": [2, 1], "health_count": [1, 0], "roads_km": [10.0, 5.0], "cropland_ha": [50.0, 0.0],
    })
    table, _ = impact.synthetic_package(parr, exp)
    flood = gpd.GeoDataFrame(geometry=[box(-79.98, -1.88, -79.92, -1.82)], crs="EPSG:4326")
    pers = gpd.GeoDataFrame({"clase": ["persistente (posible arrozal/humedal)"]},
                            geometry=[box(-79.88, -1.88, -79.84, -1.84)], crs="EPSG:4326")
    impact.write_package(
        table, flood,
        {"provincia": "Guayas", "fecha_inicio": "2026-08-29", "fecha_corte": "2026-12-24",
         "n_dias_observacion": 68, "n_escenas": 317},
        processed, prefix="guayas_impacto", extra_layers={impact.LAYER_PERSISTENTES: pers},
    )
    docs = tmp_path / "docs"
    out = pipeline.render_outputs(processed, docs, cards=False, prov="guayas")
    data_dir = docs / "data" / "guayas"
    for name in ("guayas_parroquias_web.geojson", "guayas_inundacion_gfm_web.geojson",
                 "guayas_zonas_persistentes_web.geojson"):
        gj = json.loads((data_dir / name).read_text(encoding="utf-8"))
        assert gj["type"] == "FeatureCollection" and gj["features"], name
    assert set(out["geojson"]) == {"parroquias_geojson", "gfm_geojson", "persistentes_geojson"}
    assert not (docs / "data" / "manabi_parroquias_web.geojson").exists()


def _impact_csv(path, values, cantons=("C1", "C1", "C2")):
    pd.DataFrame({"parroquia_codigo": ["A", "B", "D"], "parroquia": ["A", "B", "D"], "canton": list(cantons),
                  "area_inundada_km2": values}).to_csv(path, index=False)


def test_changed_cantons(tmp_path):
    prev, cur = tmp_path / "prev.csv", tmp_path / "cur.csv"
    _impact_csv(prev, [1.0, 2.0, 3.0])
    _impact_csv(cur, [1.0 + 1e-12, 2.0, 3.0])  # ruido numérico: nada que regenerar
    assert pipeline.changed_cantons(prev, cur) == []
    _impact_csv(cur, [1.0, 2.5, 3.0])  # cambia B → solo su cantón
    assert pipeline.changed_cantons(prev, cur) == ["C1"]
    _impact_csv(cur, [1.0, 2.0, 3.0], cantons=("C1", "C1", "C2 nuevo"))  # texto distinto también cuenta
    assert pipeline.changed_cantons(prev, cur) == ["C2 nuevo"]
    assert pipeline.changed_cantons(tmp_path / "no_existe.csv", cur) is None  # sin anterior: todas
    pd.read_csv(cur).iloc[:2].to_csv(cur, index=False)  # cambian las parroquias: todas
    assert pipeline.changed_cantons(prev, cur) is None


def test_main_with_previous_only_regenerates_changed_cards(monkeypatch, tmp_path):
    calls = []
    for name in ("run_impact", "run_recurrence"):
        monkeypatch.setattr(pipeline, name, lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "render_outputs", lambda cards=True, prov="manabi", cantons=None: calls.append(cantons))
    for name in ("summary", "recurrence_summary"):
        monkeypatch.setattr(pipeline, name, lambda prov=None: "")
    monkeypatch.setattr(pipeline, "short_summary", lambda provs=None: "")
    monkeypatch.setattr(pipeline, "_processed_root", lambda: tmp_path / "cur")
    (tmp_path / "cur").mkdir()
    (tmp_path / "prev").mkdir()
    _impact_csv(tmp_path / "prev" / "manabi_impacto_parroquias.csv", [1.0, 2.0, 3.0])
    _impact_csv(tmp_path / "cur" / "manabi_impacto_parroquias.csv", [1.0, 2.0, 4.0])
    pipeline.main(["--provincias", "manabi", "--anterior", str(tmp_path / "prev")])
    assert calls == [["C2"]]
    pipeline.main(["--provincias", "manabi", "--anterior", str(tmp_path / "prev"), "--todas-las-fichas"])
    assert calls[-1] is None


def test_render_outputs_skips_cards_when_nothing_changed(tmp_path, monkeypatch):
    from atlas import report

    processed = _package(tmp_path / "p")
    called = []
    monkeypatch.setattr(report, "generate_all_canton_cards", lambda *a, **k: called.append(k.get("cantons")))
    pipeline.render_outputs(processed, tmp_path / "docs", cards=True, cantons=[])
    assert called == []
    pipeline.render_outputs(processed, tmp_path / "docs", cards=True, cantons=["C"])
    assert called == [["C"]]


def _rec_csv(path, recurrente, media=(10.0, 20.0, 30.0)):
    pd.DataFrame({"parroquia_codigo": ["A", "B", "D"], "parroquia": ["A", "B", "D"], "canton": ["C1", "C1", "C2"],
                  "area_recurrente_km2": recurrente, "area_persistente_km2": [0.0, 0.0, 0.0],
                  "poblacion_zona_recurrente": [0.0, 0.0, 0.0], "recurrencia_media_pct": list(media)}
                 ).to_csv(path, index=False)


def test_recurrence_changes_count_for_cards_and_pr(tmp_path):
    prev, cur = tmp_path / "prev", tmp_path / "cur"
    prev.mkdir(); cur.mkdir()
    for d in (prev, cur):
        _impact_csv(d / "guayas_impacto_parroquias.csv", [1.0, 2.0, 3.0])
    _rec_csv(prev / "guayas_recurrencia_parroquias.csv", [0.5, 0.0, 1.0])
    # Solo cambia la recurrencia media (pasada nueva sin inundación): ni PR ni fichas
    _rec_csv(cur / "guayas_recurrencia_parroquias.csv", [0.5, 0.0, 1.0], media=(11.0, 21.0, 31.0))
    assert pipeline.any_figures_changed(prev, cur) is False
    assert pipeline.cards_to_regenerate(prev, "guayas", cur) == []
    # Cambia el área recurrente de D (sin cambio de impacto): PR y ficha de su cantón
    _rec_csv(cur / "guayas_recurrencia_parroquias.csv", [0.5, 0.0, 1.5])
    assert pipeline.any_figures_changed(prev, cur) is True
    assert pipeline.cards_to_regenerate(prev, "guayas", cur) == ["C2"]
    (prev / "guayas_recurrencia_parroquias.csv").unlink()  # sin recurrencia anterior: todas
    assert pipeline.cards_to_regenerate(prev, "guayas", cur) is None
