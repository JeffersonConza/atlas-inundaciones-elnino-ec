"""Pruebas offline para ``atlas.report`` (T-16, contrato ``D-009``)."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from atlas import config, report


def _sample_metadata(*, sintetico: bool = False) -> report.ReportMetadata:
    return report.ReportMetadata(
        provincia="Manabí",
        fecha_inicio="2026-08-29",
        fecha_corte="2026-12-21",
        fuente_inundacion="Copernicus GFM",
        n_escenas=14,
        fuentes_exposicion={
            "poblacion": "WorldPop R2025A 2026 100m constrained",
            "osm": "Overpass 2026-12-21",
            "cultivos": "ESA WorldCover 2021",
        },
        nota_validacion="EMSR936 (Milagro): F1=0,82, IoU=0,70 (ejemplo).",
        sintetico=sintetico,
    )


def _sample_impact_gdf(*, zero_flood: bool = False) -> gpd.GeoDataFrame:
    rows = [
        {
            "parroquia_codigo": "EC130101",
            "parroquia": "Portoviejo",
            "canton_codigo": "EC1301",
            "canton": "Portoviejo",
            "provincia_codigo": "EC13",
            "provincia": "Manabí",
            "area_km2": 100.0,
            "area_inundada_km2": 0.0 if zero_flood else 10.0,
            "pct_inundada": 0.0 if zero_flood else 10.0,
            "pct_area_observada": 35.0,  # cobertura baja (<50 %)
            "n_observaciones": 8,
            "cobertura_baja": True,
            "poblacion_total": 10000.0,
            "poblacion_expuesta": 0.0 if zero_flood else 1500.0,
            "pct_poblacion_expuesta": 0.0 if zero_flood else 15.0,
            "escuelas_total": 10,
            "escuelas_expuestas": 0 if zero_flood else 2,
            "salud_total": 4,
            "salud_expuestos": 0 if zero_flood else 1,
            "vias_total_km": 120.0,
            "vias_expuestas_km": 0.0 if zero_flood else 18.5,
            "cultivos_total_ha": 2000.0,
            "cultivos_expuestos_ha": 0.0 if zero_flood else 300.0,
            "geometry": box(-80.50, -1.10, -80.40, -1.00),
        },
        {
            "parroquia_codigo": "EC130102",
            "parroquia": "Crucita",
            "canton_codigo": "EC1301",
            "canton": "Portoviejo",
            "provincia_codigo": "EC13",
            "provincia": "Manabí",
            "area_km2": 300.0,
            "area_inundada_km2": 0.0 if zero_flood else 30.0,
            "pct_inundada": 0.0 if zero_flood else 10.0,
            "pct_area_observada": 95.0,
            "n_observaciones": 12,
            "cobertura_baja": False,
            "poblacion_total": 2000.0,
            "poblacion_expuesta": 0.0 if zero_flood else 100.0,
            "pct_poblacion_expuesta": 0.0 if zero_flood else 5.0,
            "escuelas_total": 0,  # denominador 0 → NaN en pct
            "escuelas_expuestas": 0,
            "salud_total": 1,
            "salud_expuestos": 0,
            "vias_total_km": 80.0,
            "vias_expuestas_km": 0.0 if zero_flood else 4.0,
            "cultivos_total_ha": 1000.0,
            "cultivos_expuestos_ha": 0.0 if zero_flood else 50.0,
            "geometry": box(-80.60, -1.00, -80.48, -0.82),
        },
        {
            "parroquia_codigo": "EC130201",
            "parroquia": "Manta",
            "canton_codigo": "EC1302",
            "canton": "Manta",
            "provincia_codigo": "EC13",
            "provincia": "Manabí",
            "area_km2": 50.0,
            "area_inundada_km2": 0.0 if zero_flood else 2.5,
            "pct_inundada": 0.0 if zero_flood else 5.0,
            "pct_area_observada": 60.0,
            "n_observaciones": 10,
            "cobertura_baja": False,
            "poblacion_total": 0.0,  # prueba denominador 0 → NaN en pct_poblacion_expuesta
            "poblacion_expuesta": 0.0,
            "pct_poblacion_expuesta": float("nan"),
            "escuelas_total": 5,
            "escuelas_expuestas": 0,
            "salud_total": 2,
            "salud_expuestos": 0,
            "vias_total_km": 50.0,
            "vias_expuestas_km": 0.0 if zero_flood else 1.2,
            "cultivos_total_ha": 100.0,
            "cultivos_expuestos_ha": 0.0,
            "geometry": box(-80.78, -1.02, -80.68, -0.92),
        },
    ]
    return gpd.GeoDataFrame(rows, crs=config.CRS_STORAGE)


def _sample_flood_gdf() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"tipo": ["inundacion_max"]},
        geometry=[box(-80.48, -1.07, -80.43, -1.02)],
        crs=config.CRS_STORAGE,
    )


def test_validate_impact_table_errors() -> None:
    gdf = _sample_impact_gdf()
    report.validate_impact_table(gdf)

    with pytest.raises(ValueError, match="Faltan columnas"):
        report.validate_impact_table(gdf.drop(columns=["cobertura_baja"]))

    bad_neg = gdf.copy()
    bad_neg.loc[0, "area_inundada_km2"] = -1.0
    with pytest.raises(ValueError, match="negativos"):
        report.validate_impact_table(bad_neg)

    bad_pct = gdf.copy()
    bad_pct.loc[0, "pct_inundada"] = 105.0
    with pytest.raises(ValueError, match="mayores a 100"):
        report.validate_impact_table(bad_pct)


def test_metadata_validation_and_roundtrip(tmp_path: Path) -> None:
    meta = _sample_metadata()
    meta_path = tmp_path / "manabi_impacto_meta.json"
    meta_path.write_text(json.dumps(meta.to_dict(), ensure_ascii=False), encoding="utf-8")

    loaded = report.ReportMetadata.from_json(meta_path)
    assert loaded.provincia == "Manabí"
    assert loaded.version_esquema == "1.0"
    assert loaded.aviso == config.DISCLAIMER
    assert len(loaded.limitaciones) == 4
    assert any("cultivos permanentes" in item for item in loaded.limitaciones)

    with pytest.raises(ValueError, match="aviso obligatorio"):
        report.ReportMetadata(
            provincia="Manabí",
            fecha_inicio="2026-08-29",
            fecha_corte="2026-12-21",
            aviso="Aviso incorrecto",
        )

    # Si un JSON antiguo trae solo las 3 limitaciones base, from_json agrega la de cultivos
    legacy = meta.to_dict()
    legacy["limitaciones"] = list(report.DEFAULT_LIMITATIONS[:3])
    legacy_path = tmp_path / "legacy_meta.json"
    legacy_path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
    loaded_legacy = report.ReportMetadata.from_json(legacy_path)
    assert len(loaded_legacy.limitaciones) == 4
    assert report.CROPLAND_LIMITATION in loaded_legacy.limitaciones


def test_summarize_by_canton_recomputes_weighted_percentages() -> None:
    gdf = _sample_impact_gdf()
    cantones = report.summarize_by_canton(gdf)

    assert list(cantones["canton"]) == ["Portoviejo", "Manta"]
    pv = cantones.loc[cantones["canton"] == "Portoviejo"].iloc[0]
    assert pv["n_parroquias"] == 2
    assert pv["n_parroquias_cobertura_baja"] == 1
    assert pv["area_km2"] == pytest.approx(400.0)
    assert pv["area_inundada_km2"] == pytest.approx(40.0)
    assert pv["pct_inundada"] == pytest.approx(10.0)
    # Ponderada: (1500 + 100) / (10000 + 2000) = 13.333...%, NO promedio simple (15 + 5)/2 = 10%
    assert pv["pct_poblacion_expuesta"] == pytest.approx(100.0 * 1600.0 / 12000.0)
    # Área observada ponderada: (100*0.35 + 300*0.95) / 400 = 80%
    assert pv["pct_area_observada"] == pytest.approx(80.0)
    assert not bool(pv["cobertura_baja"])
    assert pv["escuelas_expuestas"] == 2
    assert pv["salud_expuestos"] == 1
    assert pv["vias_expuestas_km"] == pytest.approx(22.5)
    assert pv["cultivos_expuestos_ha"] == pytest.approx(350.0)

    mt = cantones.loc[cantones["canton"] == "Manta"].iloc[0]
    assert np.isnan(mt["pct_poblacion_expuesta"])


def test_export_summary_tables_and_disclaimer(tmp_path: Path) -> None:
    gdf = _sample_impact_gdf()
    meta = _sample_metadata()
    paths = report.export_summary_tables(gdf, tmp_path, meta)

    assert paths["parroquias_csv"].exists()
    assert paths["cantones_csv"].exists()
    assert paths["resumen_md"].exists()
    assert paths["meta_json"].exists()
    reloaded = report.ReportMetadata.from_json(paths["meta_json"])
    assert reloaded.provincia == meta.provincia
    assert reloaded.fecha_corte == meta.fecha_corte

    md = paths["resumen_md"].read_text(encoding="utf-8")
    assert config.DISCLAIMER in md
    assert meta.fecha_inicio in md
    assert meta.fecha_corte in md
    assert "Cultivos anuales (ha, WorldCover clase 40)" in md
    assert "cifras probablemente subestimadas" in md
    for item in meta.limitaciones:
        assert item in md


def test_synthetic_guard_blocks_publishable_output(tmp_path: Path) -> None:
    gdf = _sample_impact_gdf()
    meta = _sample_metadata(sintetico=True)

    with pytest.raises(ValueError, match="sintetico=True"):
        report.export_summary_tables(gdf, tmp_path, meta)

    with pytest.raises(ValueError, match="sintetico=True"):
        report.render_canton_card("Portoviejo", gdf, meta, tmp_path / "pv.png")

    with pytest.raises(ValueError, match="sintetico=True"):
        report.generate_all_canton_cards(gdf, meta, tmp_path)

    # Con allow_synthetic=True sí genera borrador marcado
    out = report.render_canton_card(
        "Portoviejo",
        gdf,
        meta,
        tmp_path / "pv_borrador.png",
        flood_gdf=_sample_flood_gdf(),
        allow_synthetic=True,
    )
    assert out.exists() and out.stat().st_size > 10_000


def test_render_and_generate_cards_png_pdf_and_zero_flood(tmp_path: Path) -> None:
    gdf = _sample_impact_gdf()
    meta = _sample_metadata()
    paths = report.generate_all_canton_cards(
        gdf,
        meta,
        tmp_path / "fichas",
        formats=("png", "pdf"),
        flood_gdf=_sample_flood_gdf(),
        dpi=120,
    )
    assert len(paths) == 4
    for p in paths:
        assert p.exists() and p.stat().st_size > 5_000

    # Caso borde: 0 % inundación en todo el cantón
    zero_out = report.render_canton_card(
        "Portoviejo",
        _sample_impact_gdf(zero_flood=True),
        meta,
        tmp_path / "zero.png",
        dpi=100,
    )
    assert zero_out.exists() and zero_out.stat().st_size > 5_000

    with pytest.raises(ValueError, match="Cantón no encontrado"):
        report.render_canton_card("Inexistente", gdf, meta, tmp_path / "no.png")


def test_load_impact_package_two_layers(tmp_path: Path) -> None:
    gdf = _sample_impact_gdf()
    flood_gdf = _sample_flood_gdf()
    meta = _sample_metadata()

    gpkg_path = tmp_path / "manabi_impacto_parroquias.gpkg"
    gdf.to_file(gpkg_path, layer=report.GPKG_LAYER_PARROQUIAS, driver="GPKG")
    flood_gdf.to_file(gpkg_path, layer=report.GPKG_LAYER_FLOOD, driver="GPKG")
    (tmp_path / "manabi_impacto_meta.json").write_text(
        json.dumps(meta.to_dict(), ensure_ascii=False), encoding="utf-8"
    )

    loaded_p, loaded_f, loaded_m = report.load_impact_package(tmp_path)
    assert len(loaded_p) == 3
    assert loaded_f is not None and len(loaded_f) == 1
    assert loaded_m.n_escenas == 14
    assert report.load_emsr_layer(tmp_path) is None


def test_d011_sensitive_coverage_scope_and_emsr_layer(tmp_path: Path) -> None:
    gdf = _sample_impact_gdf()
    gdf["pct_area_observada"] = [100.0, 100.0, 98.0]
    gdf["pct_area_sensible"] = [10.0, 20.0, 60.0]
    gdf["cobertura_baja"] = gdf["pct_area_sensible"] < 50.0

    meta = report.ReportMetadata(
        provincia="Manabí",
        fecha_inicio="2026-08-29",
        fecha_corte="2026-12-21",
        etiqueta_alcance="Mínimo detectado por radar en llanuras (+ EMSR complementario)",
        criterio_cobertura="cobertura_baja = pct_area_sensible < 50 % (D-011)",
        pct_area_sensible_provincia=6.3,
        nota_cobertura="GFM solo detecta en 6,3 % de Manabí.",
    )

    cantones = report.summarize_by_canton(gdf)
    pv = cantones.loc[cantones["canton"] == "Portoviejo"].iloc[0]
    # Ponderado: (100*10 + 300*20) / 400 = 17.5 % < 50 % → True
    assert pv["pct_area_sensible"] == pytest.approx(17.5)
    assert bool(pv["cobertura_baja"]) is True
    mt = cantones.loc[cantones["canton"] == "Manta"].iloc[0]
    assert mt["pct_area_sensible"] == pytest.approx(60.0)
    assert bool(mt["cobertura_baja"]) is False

    paths = report.export_summary_tables(gdf, tmp_path, meta)
    md = paths["resumen_md"].read_text(encoding="utf-8")
    assert meta.etiqueta_alcance in md
    assert "sensible <50 %" in md
    assert "GFM solo detecta en 6,3 % de Manabí." in md

    emsr_gdf = gpd.GeoDataFrame(
        {"evento": ["EMSR939"]},
        geometry=[box(-80.46, -1.06, -80.42, -1.03)],
        crs=config.CRS_STORAGE,
    )
    gpkg_path = tmp_path / "manabi_impacto_parroquias.gpkg"
    gdf.to_file(gpkg_path, layer=report.GPKG_LAYER_PARROQUIAS, driver="GPKG")
    _sample_flood_gdf().to_file(gpkg_path, layer=report.GPKG_LAYER_FLOOD, driver="GPKG")
    emsr_gdf.to_file(gpkg_path, layer=report.GPKG_LAYER_EMSR, driver="GPKG")

    loaded_emsr = report.load_emsr_layer(tmp_path)
    assert loaded_emsr is not None and len(loaded_emsr) == 1

    card = report.render_canton_card(
        "Portoviejo",
        gdf,
        meta,
        tmp_path / "pv_d011.png",
        flood_gdf=_sample_flood_gdf(),
        emsr_gdf=loaded_emsr,
        dpi=120,
    )
    assert card.exists() and card.stat().st_size > 10_000


def test_render_canton_card_extreme_aspect_ratios(tmp_path: Path) -> None:
    meta = _sample_metadata()
    for name, geom in (
        ("Ancho", box(-80.90, -1.00, -80.00, -0.70)),   # W/H ~ 3
        ("Alto", box(-80.50, -1.50, -80.20, -0.60)),    # W/H ~ 0.33
    ):
        row = _sample_impact_gdf().iloc[[0]].copy()
        row["canton"] = name
        row["parroquia"] = name
        row["geometry"] = [geom]
        out = report.render_canton_card(
            name,
            row,
            meta,
            tmp_path / f"{name.lower()}.png",
            flood_gdf=gpd.GeoDataFrame(
                {"fuente": ["GFM"]},
                geometry=[geom.centroid.buffer(0.05)],
                crs=config.CRS_STORAGE,
            ),
            dpi=100,
        )
        assert out.exists() and out.stat().st_size > 5_000


def test_export_web_geometries_writes_valid_geojson(tmp_path: Path) -> None:
    gdf = _sample_impact_gdf()
    gdf["pct_area_sensible"] = [10.0, 20.0, 60.0]
    flood_gdf = gpd.GeoDataFrame(
        {"fuente": ["GFM + EMSR939"]},
        geometry=[box(-80.48, -1.07, -80.42, -1.02)],
        crs=config.CRS_STORAGE,
    )
    emsr_gdf = gpd.GeoDataFrame(
        {"evento": ["EMSR939"], "fuente": ["Copernicus EMS"], "fecha_imagen": ["2026-12-08"]},
        geometry=[box(-80.44, -1.07, -80.42, -1.02)],
        crs=config.CRS_STORAGE,
    )

    out = report.export_web_geometries(gdf, tmp_path, flood_gdf=flood_gdf, emsr_gdf=emsr_gdf)
    assert set(out) == {"parroquias_geojson", "gfm_geojson", "emsr_geojson"}

    def _reject_const(token: str) -> None:
        raise ValueError(f"JSON contiene constante inválida: {token}")

    parr_doc = json.loads(out["parroquias_geojson"].read_text(encoding="utf-8"), parse_constant=_reject_const)
    assert parr_doc["type"] == "FeatureCollection"
    assert len(parr_doc["features"]) == 3
    assert parr_doc["features"][0]["properties"]["pct_area_sensible"] == 10.0
    # Denominador 0 en Manta debe serializarse como null, no NaN
    assert parr_doc["features"][2]["properties"]["pct_poblacion_expuesta"] is None

    emsr_doc = json.loads(out["emsr_geojson"].read_text(encoding="utf-8"), parse_constant=_reject_const)
    assert len(emsr_doc["features"]) == 1
    assert emsr_doc["features"][0]["properties"]["evento"] == "EMSR939"

    gfm_doc = json.loads(out["gfm_geojson"].read_text(encoding="utf-8"), parse_constant=_reject_const)
    assert len(gfm_doc["features"]) == 1
    gfm_geom = gpd.read_file(out["gfm_geojson"]).geometry.union_all()
    emsr_geom = gpd.read_file(out["emsr_geojson"]).geometry.union_all()
    assert gfm_geom.intersection(emsr_geom).area < 1e-8


def test_spread_label_positions_separates_overlapping_labels() -> None:
    pts = [(50.0, 50.0), (52.0, 50.0)]
    widths = [20.0, 20.0]
    placed = report._spread_label_positions(pts, widths, min_dy=8.0, bounds=(0.0, 0.0, 100.0, 100.0))
    assert len(placed) == 2
    assert abs(placed[1][1] - placed[0][1]) >= 8.0 - 1e-6
    for x, y in placed:
        assert 0.0 <= x <= 100.0 and 0.0 <= y <= 100.0


def test_load_persistent_layer_and_recurrence_table(tmp_path: Path) -> None:
    assert report.load_persistent_layer(tmp_path, prefix="guayas_impacto") is None
    assert report.load_recurrence_table(tmp_path, prov="guayas") is None

    gdf = _sample_impact_gdf()
    pers_gdf = gpd.GeoDataFrame(
        {"clase": ["persistente (posible arrozal/humedal)"]},
        geometry=[box(-80.49, -1.08, -80.46, -1.05)],
        crs=config.CRS_STORAGE,
    )
    gpkg_path = tmp_path / "guayas_impacto_parroquias.gpkg"
    gdf.to_file(gpkg_path, layer=report.GPKG_LAYER_PARROQUIAS, driver="GPKG")
    pers_gdf.to_file(gpkg_path, layer=report.GPKG_LAYER_PERSISTENTES, driver="GPKG")

    loaded_pers = report.load_persistent_layer(tmp_path, prefix="guayas_impacto")
    assert loaded_pers is not None and len(loaded_pers) == 1
    assert str(loaded_pers.crs) == config.CRS_STORAGE

    rec_csv = tmp_path / "guayas_recurrencia_parroquias.csv"
    pd.DataFrame(
        [
            {
                "parroquia_codigo": "EC130101",
                "parroquia": "Portoviejo",
                "canton_codigo": "EC1301",
                "canton": "Portoviejo",
                "area_recurrente_km2": 12.5,
                "area_persistente_km2": 3.2,
                "poblacion_zona_recurrente": 420.0,
            }
        ]
    ).to_csv(rec_csv, index=False)
    loaded_rec = report.load_recurrence_table(tmp_path, prov="guayas")
    assert loaded_rec is not None and len(loaded_rec) == 1
    assert loaded_rec.iloc[0]["parroquia_codigo"] == "EC130101"


def test_render_canton_card_with_persistent_recurrence_and_six_limitations(tmp_path: Path) -> None:
    gdf = _sample_impact_gdf()
    gdf["pct_area_sensible"] = [35.0, 65.0, 80.0]
    gdf["cobertura_baja"] = gdf["pct_area_sensible"] < 50.0
    six_lims = (
        "El radar subestima la inundación en zonas urbanas densas (agua entre edificios).",
        "Sentinel-1 no observa a diario: inundaciones de pocas horas pueden no registrarse.",
        "No incluye deslizamientos de tierra.",
        report.CROPLAND_LIMITATION,
        "GFM solo detecta agua fuera de su máscara de exclusión (relieve alto, vegetación densa, zonas urbanas, sombra de radar).",
        "Se excluyen del impacto las zonas con agua en el 50 % o más de las pasadas (posibles arrozales con riego o humedales, capa zonas_persistentes); en zonas arroceras parte del área restante aún puede ser riego y no inundación.",
    )
    meta = report.ReportMetadata(
        provincia="Los Ríos",
        fecha_inicio="2026-08-29",
        fecha_corte="2026-12-23",
        fuente_inundacion="Copernicus GFM (ensemble_flood_extent, EODC STAC)",
        n_escenas=240,
        nota_validacion="GFM frente a EMSR936 (Milagro): F1 0,69 (área observada); F1 0,75 (área sensible). En San Vicente (EMSR939) GFM no detectó inundación.",
        limitaciones=six_lims,
        etiqueta_alcance="Mínimo detectado por radar en llanuras",
        criterio_cobertura="cobertura_baja = pct_area_sensible < 50 % (D-011)",
        pct_area_sensible_provincia=38.7,
        nota_cobertura="GFM solo detecta en 38,7 % de Los Ríos.",
        criterio_persistentes="Excluidas del impacto las zonas con agua en ≥50 % de las pasadas sensibles (D-013)",
        zonas_persistentes_excluidas_km2=147.25,
    )
    pers_gdf = gpd.GeoDataFrame(
        {"clase": ["persistente (posible arrozal/humedal)"]},
        geometry=[box(-80.49, -1.08, -80.46, -1.05)],
        crs=config.CRS_STORAGE,
    )
    rec_df = pd.DataFrame(
        [
            {
                "parroquia_codigo": "EC130101",
                "parroquia": "Portoviejo",
                "canton_codigo": "EC1301",
                "canton": "Portoviejo",
                "area_recurrente_km2": 12.5,
                "area_persistente_km2": 3.2,
                "poblacion_zona_recurrente": 420.0,
            },
            {
                "parroquia_codigo": "EC130102",
                "parroquia": "Crucita",
                "canton_codigo": "EC1301",
                "canton": "Portoviejo",
                "area_recurrente_km2": 4.1,
                "area_persistente_km2": 0.0,
                "poblacion_zona_recurrente": 55.0,
            },
        ]
    )

    note = report._build_canton_recurrence_note(gdf.loc[gdf["canton"] == "Portoviejo"], rec_df)
    assert note is not None
    assert "16,6 km²" in note and "475 hab." in note and "3,2 km²" in note

    tables = report.export_summary_tables(gdf, tmp_path, meta, meta_filename="los_rios_impacto_meta.json")
    md = tables["resumen_md"].read_text(encoding="utf-8")
    assert "147,25 km² excluidos" in md
    reloaded = report.ReportMetadata.from_json(tables["meta_json"])
    assert reloaded.zonas_persistentes_excluidas_km2 == pytest.approx(147.25)

    out = report.render_canton_card(
        "Portoviejo",
        gdf,
        meta,
        tmp_path / "card_t84.png",
        flood_gdf=_sample_flood_gdf(),
        persistent_gdf=pers_gdf,
        recurrence_df=rec_df,
        dpi=110,
    )
    assert out.exists() and out.stat().st_size > 10_000


def test_export_web_geometries_multiregion_and_size_cap(tmp_path: Path) -> None:
    from shapely.geometry import Point

    gdf = _sample_impact_gdf()
    gdf["pct_area_sensible"] = [10.0, 20.0, 60.0]
    # Anillo muy denso para ejercitar el escalado de tolerancia con max_bytes bajo
    dense = Point(-80.45, -1.05).buffer(0.03, quad_segs=300)
    flood_gdf = gpd.GeoDataFrame({"fuente": ["GFM"]}, geometry=[dense], crs=config.CRS_STORAGE)
    pers_gdf = gpd.GeoDataFrame(
        {"clase": ["persistente (posible arrozal/humedal)"]},
        geometry=[Point(-80.42, -1.02).buffer(0.02, quad_segs=150)],
        crs=config.CRS_STORAGE,
    )
    out = report.export_web_geometries(
        gdf,
        tmp_path,
        flood_gdf=flood_gdf,
        persistent_gdf=pers_gdf,
        prefix="guayas",
        max_bytes=5_000,
    )
    assert set(out) == {"parroquias_geojson", "gfm_geojson", "persistentes_geojson"}
    assert out["parroquias_geojson"].name == "guayas_parroquias_web.geojson"
    assert out["gfm_geojson"].name == "guayas_inundacion_gfm_web.geojson"
    assert out["persistentes_geojson"].name == "guayas_zonas_persistentes_web.geojson"
    for p in out.values():
        assert p.stat().st_size <= 5_000
