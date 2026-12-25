"""Pruebas offline para ``atlas.exposure`` (T-14)."""

from __future__ import annotations

import zipfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import Resampling, calculate_default_transform, reproject
from shapely.geometry import LineString, Point, Polygon, box

from atlas import exposure


def _write_gtiff(
    path: Path,
    array: np.ndarray,
    *,
    transform,
    crs: str,
    nodata: float | int | None = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=array.shape[0],
        width=array.shape[1],
        count=1,
        dtype=array.dtype,
        crs=crs,
        transform=transform,
        nodata=nodata,
    ) as dst:
        dst.write(array, 1)
    return path


def _reproject_tif_to_4326(src_path: Path, dst_path: Path) -> Path:
    with rasterio.open(src_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs,
            "EPSG:4326",
            src.width,
            src.height,
            *src.bounds,
        )
        meta = src.meta.copy()
        meta.update(
            {
                "crs": "EPSG:4326",
                "transform": transform,
                "width": width,
                "height": height,
            }
        )
        with rasterio.open(dst_path, "w", **meta) as dst:
            reproject(
                source=rasterio.band(src, 1),
                destination=rasterio.band(dst, 1),
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=src.nodata,
                dst_transform=transform,
                dst_crs="EPSG:4326",
                dst_nodata=src.nodata,
                resampling=Resampling.nearest,
            )
    return dst_path


def test_normalize_aoi_variants_and_validation() -> None:
    bbox = exposure.SAN_VICENTE_BBOX
    geom_b, bounds_b = exposure.normalize_aoi(bbox)
    assert isinstance(geom_b, Polygon)
    assert bounds_b == pytest.approx(bbox)

    poly = box(*bbox)
    geom_p, bounds_p = exposure.normalize_aoi(poly)
    assert geom_p.equals(poly)
    assert bounds_p == pytest.approx(bbox)

    gdf_utm = gpd.GeoDataFrame(geometry=[poly], crs="EPSG:4326").to_crs("EPSG:32717")
    geom_g, bounds_g = exposure.normalize_aoi(gdf_utm)
    assert bounds_g == pytest.approx(bbox, abs=1e-4)
    assert not geom_g.is_empty

    with pytest.raises(ValueError):
        exposure.normalize_aoi((-80.2, -0.7, -80.5, -0.5))
    with pytest.raises(ValueError):
        exposure.normalize_aoi((-80.5, -0.5, -80.2, -0.7))
    with pytest.raises(ValueError):
        exposure.normalize_aoi(gpd.GeoDataFrame(geometry=[], crs="EPSG:4326"))


def test_build_overpass_query_bbox_order_and_categories() -> None:
    bbox = (-80.55, -0.75, -80.25, -0.45)  # minx, miny, maxx, maxy
    expected_ql = "(-0.75,-80.55,-0.45,-80.25)"

    q_schools = exposure.build_overpass_query(bbox, "schools")
    assert expected_ql in q_schools
    assert "school|kindergarten|college|university" in q_schools
    assert "out center tags;" in q_schools

    q_health = exposure.build_overpass_query(bbox, "health")
    assert expected_ql in q_health
    assert "hospital|clinic|doctors|pharmacy" in q_health
    assert '"healthcare"' in q_health

    q_roads = exposure.build_overpass_query(bbox, "roads")
    assert expected_ql in q_roads
    assert "motorway" in q_roads
    assert "residential" in q_roads
    assert "out geom;" in q_roads

    with pytest.raises(ValueError):
        exposure.build_overpass_query(bbox, "airports")


def test_parse_overpass_response_schools_health_roads() -> None:
    schools_payload = {
        "elements": [
            {
                "type": "node",
                "id": 1,
                "lat": -0.59,
                "lon": -80.41,
                "tags": {"amenity": "school", "name": "Escuela A"},
            },
            {
                "type": "node",
                "id": 1,  # duplicado
                "lat": -0.59,
                "lon": -80.41,
                "tags": {"amenity": "school", "name": "Escuela A"},
            },
            {
                "type": "way",
                "id": 2,
                "center": {"lat": -0.60, "lon": -80.42},
                "tags": {"amenity": "college", "name": "Colegio B"},
            },
        ]
    }
    schools_gdf = exposure.parse_overpass_response(schools_payload, "schools")
    assert list(schools_gdf.columns) == list(exposure.OSM_SCHEMA_COLUMNS)
    assert str(schools_gdf.crs) == "EPSG:4326"
    assert len(schools_gdf) == 2
    assert set(schools_gdf["osm_id"]) == {"node/1", "way/2"}

    health_payload = {
        "elements": [
            {
                "type": "node",
                "id": 10,
                "lat": -0.595,
                "lon": -80.405,
                "tags": {"healthcare": "centre", "name": "Centro Salud"},
            }
        ]
    }
    health_gdf = exposure.parse_overpass_response(health_payload, "health")
    assert len(health_gdf) == 1
    assert health_gdf.iloc[0]["subtype"] == "centre"

    roads_payload = {
        "elements": [
            {
                "type": "way",
                "id": 100,
                "geometry": [
                    {"lon": -80.42, "lat": -0.60},
                    {"lon": -80.40, "lat": -0.60},
                ],
                "tags": {"highway": "primary", "name": "E15"},
            },
            {
                "type": "way",
                "id": 101,
                "geometry": [{"lon": -80.42, "lat": -0.60}],  # < 2 puntos
                "tags": {"highway": "residential"},
            },
        ]
    }
    roads_gdf = exposure.parse_overpass_response(roads_payload, "roads")
    assert len(roads_gdf) == 1
    assert isinstance(roads_gdf.iloc[0].geometry, LineString)

    empty_gdf = exposure.parse_overpass_response({"elements": []}, "schools")
    assert empty_gdf.empty
    assert list(empty_gdf.columns) == list(exposure.OSM_SCHEMA_COLUMNS)
    assert str(empty_gdf.crs) == "EPSG:4326"


def test_fetch_osm_layer_caches_and_clips_polygon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"count": 0}
    payload = {
        "elements": [
            {
                "type": "node",
                "id": 1,
                "lon": -80.48,
                "lat": -0.68,
                "tags": {"amenity": "school", "name": "Dentro"},
            },
            {
                "type": "node",
                "id": 2,
                "lon": -80.32,
                "lat": -0.52,
                "tags": {"amenity": "school", "name": "Fuera del triangulo"},
            },
        ]
    }

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return payload

    def fake_post(
        url: str,
        data: dict,
        timeout: int,
        headers: dict | None = None,
    ) -> FakeResponse:
        assert headers and "User-Agent" in headers
        calls["count"] += 1
        return FakeResponse()

    monkeypatch.setattr(exposure.requests, "post", fake_post)

    # Triángulo inferior izquierdo dentro del bbox (-80.5, -0.7, -80.3, -0.5)
    triangle = Polygon([(-80.5, -0.7), (-80.3, -0.7), (-80.5, -0.5)])
    gdf1 = exposure.fetch_osm_layer(triangle, "schools", output_dir=tmp_path)
    assert calls["count"] == 1
    assert len(gdf1) == 1
    assert gdf1.iloc[0]["name"] == "Dentro"
    assert str(gdf1.crs) == "EPSG:4326"
    assert (tmp_path / "osm_schools.gpkg").exists()

    # Segunda llamada debe leer de caché
    gdf2 = exposure.fetch_osm_layer(triangle, "schools", output_dir=tmp_path)
    assert calls["count"] == 1
    assert len(gdf2) == 1


def test_load_osm_from_file_reprojects_and_clips(tmp_path: Path) -> None:
    pts = gpd.GeoDataFrame(
        {"name": ["A", "B"]},
        geometry=[Point(-80.45, -0.60), Point(-80.10, -0.60)],
        crs="EPSG:4326",
    ).to_crs("EPSG:32717")
    src_gpkg = tmp_path / "local_schools.gpkg"
    pts.to_file(src_gpkg, driver="GPKG")

    loaded = exposure.load_osm_from_file(src_gpkg, "schools", aoi=exposure.SAN_VICENTE_BBOX)
    assert str(loaded.crs) == "EPSG:4326"
    assert len(loaded) == 1
    assert loaded.iloc[0]["name"] == "A"
    assert loaded.iloc[0]["category"] == "schools"


def test_clip_raster_to_aoi_reprojects_polygon(tmp_path: Path) -> None:
    data = np.arange(16, dtype="float32").reshape((4, 4))
    transform = from_origin(-80.50, -0.50, 0.05, 0.05)
    src_tif = _write_gtiff(tmp_path / "src.tif", data, transform=transform, crs="EPSG:4326", nodata=-9999.0)

    poly_utm = gpd.GeoDataFrame(
        geometry=[box(-80.449, -0.649, -80.351, -0.551)],
        crs="EPSG:4326",
    ).to_crs("EPSG:32717")
    out_tif = tmp_path / "clipped.tif"
    result = exposure.clip_raster_to_aoi(src_tif, poly_utm, out_tif)
    assert result == out_tif
    with rasterio.open(out_tif) as src:
        clipped = src.read(1)
    assert clipped.shape == (2, 2)
    # Filas 1..2, columnas 1..2 del arreglo 4x4
    np.testing.assert_array_equal(clipped, np.array([[5, 6], [9, 10]], dtype="float32"))


def test_summarize_population_preserves_counts_and_ignores_nodata(tmp_path: Path) -> None:
    arr = np.array(
        [
            [10.0, 20.0, -99999.0, 5.0],
            [30.0, 40.0, 15.0, 25.0],
        ],
        dtype="float32",
    )
    transform = from_origin(-80.50, -0.50, 0.05, 0.05)
    pop_tif = _write_gtiff(tmp_path / "pop.tif", arr, transform=transform, crs="EPSG:4326", nodata=-99999.0)

    zones = gpd.GeoDataFrame(
        {"parroquia_codigo": ["EC130150", "EC130151", "EC132050"]},
        geometry=[
            box(-80.50, -0.60, -80.40, -0.50),  # 10 + 20 + 30 + 40 = 100
            box(-80.40, -0.60, -80.30, -0.50),  # nodata + 5 + 15 + 25 = 45
            box(-79.50, -1.50, -79.40, -1.40),  # fuera del ráster -> 0
        ],
        crs="EPSG:4326",
    )
    pop = exposure.summarize_population(pop_tif, zones, id_col="parroquia_codigo")
    assert pop.name == "population"
    assert pop["EC130150"] == pytest.approx(100.0)
    assert pop["EC130151"] == pytest.approx(45.0)
    assert pop["EC132050"] == pytest.approx(0.0)
    assert pop.attrs["population_year"] == 2026
    assert pop.attrs["population_version"] == "R2025A_v1"
    assert pop.attrs["population_source"] == exposure.WORLDPOP_LABEL


def test_extract_cropland_mask_and_area_ha_utm17s(tmp_path: Path) -> None:
    # Malla de 20x20 píxeles de 25 m x 25 m en UTM 17S (16 píxeles = 100m x 100m = 1.0 ha)
    arr = np.full((20, 20), 10, dtype="uint8")
    arr[6:10, 6:10] = 40  # cuadrado exacto de 100 m x 100 m de cultivos
    arr[12:15, 12:15] = 50  # área construida
    origin_x, origin_y = 560000.0, 9935000.0
    transform_utm = from_origin(origin_x, origin_y, 25.0, 25.0)
    wc_utm = _write_gtiff(tmp_path / "wc_utm.tif", arr, transform=transform_utm, crs="EPSG:32717", nodata=0)
    wc_4326 = _reproject_tif_to_4326(wc_utm, tmp_path / "wc_4326.tif")

    mask_out = tmp_path / "cropland_mask.tif"
    mask_arr, _ = exposure.extract_cropland_mask(wc_4326, out_path=mask_out)
    assert mask_arr.dtype == np.uint8
    assert mask_out.exists()
    with rasterio.open(mask_out) as src:
        assert src.dtypes[0] == "uint8"
        assert set(np.unique(src.read(1))).issubset({0, 1})

    zone_utm = gpd.GeoDataFrame(
        {"parroquia_codigo": ["EC132050"]},
        geometry=[box(origin_x, origin_y - 500.0, origin_x + 500.0, origin_y)],
        crs="EPSG:32717",
    ).to_crs("EPSG:4326")

    crop_ha = exposure.summarize_cropland_area_ha(wc_4326, zone_utm, id_col="parroquia_codigo")
    assert crop_ha.name == "cropland_ha"
    assert crop_ha["EC132050"] == pytest.approx(1.0, rel=0.05)


def test_summarize_osm_exposure_counts_and_roads_km() -> None:
    x0, y0 = 560000.0, 9935000.0
    zones_utm = gpd.GeoDataFrame(
        {"parroquia_codigo": ["EC130150", "EC130151"]},
        geometry=[
            box(x0, y0, x0 + 1000.0, y0 + 1000.0),
            box(x0 + 1000.0, y0, x0 + 2000.0, y0 + 1000.0),
        ],
        crs="EPSG:32717",
    )
    zones = zones_utm.to_crs("EPSG:4326")

    schools = gpd.GeoDataFrame(
        {"osm_id": ["node/1", "node/2", "node/3"]},
        geometry=[
            Point(x0 + 200.0, y0 + 200.0),
            Point(x0 + 500.0, y0 + 500.0),
            Point(x0 + 1500.0, y0 + 500.0),
        ],
        crs="EPSG:32717",
    ).to_crs("EPSG:4326")

    health = gpd.GeoDataFrame(
        {"osm_id": ["node/10"]},
        geometry=[Point(x0 + 1200.0, y0 + 800.0)],
        crs="EPSG:32717",
    ).to_crs("EPSG:4326")

    # Vía recta de 2000 m que atraviesa EC130150 (1 km) y EC130151 (1 km)
    roads = gpd.GeoDataFrame(
        {"osm_id": ["way/1"]},
        geometry=[LineString([(x0, y0 + 500.0), (x0 + 2000.0, y0 + 500.0)])],
        crs="EPSG:32717",
    ).to_crs("EPSG:4326")

    df = exposure.summarize_osm_exposure(
        zones,
        schools=schools,
        health=health,
        roads=roads,
        id_col="parroquia_codigo",
    )
    assert df.loc["EC130150", "schools_count"] == 2
    assert df.loc["EC130151", "schools_count"] == 1
    assert df.loc["EC130150", "health_count"] == 0
    assert df.loc["EC130151", "health_count"] == 1
    assert df.loc["EC130150", "roads_km"] == pytest.approx(1.0, abs=0.01)
    assert df.loc["EC130151", "roads_km"] == pytest.approx(1.0, abs=0.01)
    assert df["roads_km"].sum() == pytest.approx(2.0, abs=0.02)


def test_summarize_exposure_by_zone_end_to_end(tmp_path: Path) -> None:
    x0, y0 = 560000.0, 9935000.0
    zones = gpd.GeoDataFrame(
        {"parroquia_codigo": ["EC132050"]},
        geometry=[box(x0, y0 - 500.0, x0 + 500.0, y0)],
        crs="EPSG:32717",
    ).to_crs("EPSG:4326")

    pop_arr = np.full((5, 5), 20.0, dtype="float32")
    pop_tif = _write_gtiff(
        tmp_path / "pop_utm.tif",
        pop_arr,
        transform=from_origin(x0, y0, 100.0, 100.0),
        crs="EPSG:32717",
        nodata=-1.0,
    )

    wc_arr = np.full((5, 5), 40, dtype="uint8")
    wc_arr[0:3, :] = 10
    wc_tif = _write_gtiff(
        tmp_path / "wc_utm.tif",
        wc_arr,
        transform=from_origin(x0, y0, 100.0, 100.0),
        crs="EPSG:32717",
        nodata=0,
    )

    schools = gpd.GeoDataFrame(
        geometry=[Point(x0 + 250.0, y0 - 250.0)],
        crs="EPSG:32717",
    ).to_crs("EPSG:4326")
    health = gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    roads = gpd.GeoDataFrame(
        geometry=[LineString([(x0, y0 - 250.0), (x0 + 500.0, y0 - 250.0)])],
        crs="EPSG:32717",
    ).to_crs("EPSG:4326")

    df = exposure.summarize_exposure_by_zone(
        zones,
        population_raster=pop_tif,
        worldcover_raster=wc_tif,
        schools=schools,
        health=health,
        roads=roads,
        id_col="parroquia_codigo",
    )
    assert list(df.columns) == [
        "population",
        "cropland_ha",
        "schools_count",
        "health_count",
        "roads_km",
    ]
    assert df.loc["EC132050", "population"] == pytest.approx(500.0)
    assert df.loc["EC132050", "cropland_ha"] == pytest.approx(10.0)
    assert df.loc["EC132050", "schools_count"] == 1
    assert df.loc["EC132050", "health_count"] == 0
    assert df.loc["EC132050", "roads_km"] == pytest.approx(0.5, abs=0.01)
    assert df.attrs["population_year"] == 2026
    assert df.attrs["population_version"] == "R2025A_v1"
    assert df.attrs["population_source"] == exposure.WORLDPOP_LABEL


def test_download_worldpop_streams_caches_and_clips(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arr = np.full((4, 4), 12.0, dtype="float32")
    src_tif = _write_gtiff(
        tmp_path / "remote_wp.tif",
        arr,
        transform=from_origin(-80.50, -0.50, 0.05, 0.05),
        crs="EPSG:4326",
        nodata=-99999.0,
    )
    raw_bytes = src_tif.read_bytes()
    calls = {"count": 0}

    class FakeStreamResponse:
        def __enter__(self) -> FakeStreamResponse:
            return self

        def __exit__(self, *args) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_content(self, chunk_size: int = 1024):
            yield raw_bytes[: len(raw_bytes) // 2]
            yield raw_bytes[len(raw_bytes) // 2 :]

    def fake_get(url: str, stream: bool, timeout: int) -> FakeStreamResponse:
        calls["count"] += 1
        return FakeStreamResponse()

    monkeypatch.setattr(exposure.requests, "get", fake_get)

    assert (
        exposure.WORLDPOP_ECU_URLS[exposure.WORLDPOP_DEFAULT_DATASET]
        == "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2026/ECU/v1/100m/constrained/ecu_pop_2026_CN_100m_R2025A_v1.tif"
    )
    assert exposure.WORLDPOP_YEAR == 2026
    assert exposure.WORLDPOP_VERSION == "R2025A_v1"
    assert isinstance(exposure.START_DATE, date)
    assert exposure.START_DATE == date(2026, 8, 29)

    out_dir = tmp_path / "cache"
    aoi = (-80.449, -0.649, -80.351, -0.551)
    clipped = exposure.download_worldpop(aoi=aoi, output_dir=out_dir, filename="ecu_wp.tif")
    assert calls["count"] == 1
    assert clipped.exists()
    with rasterio.open(clipped) as src:
        assert src.read(1).shape == (2, 2)
        tags = src.tags()
        assert tags.get("year") == "2026"
        assert tags.get("version") == "R2025A_v1"
        assert tags.get("source") == "WorldPop"

    # Segunda llamada reutiliza caché
    clipped2 = exposure.download_worldpop(aoi=aoi, output_dir=out_dir, filename="ecu_wp.tif")
    assert calls["count"] == 1
    assert clipped2 == clipped


def test_download_worldcover_mosaics_two_stac_tiles(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tile1 = _write_gtiff(
        tmp_path / "tile1.tif",
        np.full((4, 4), 40, dtype="uint8"),
        transform=from_origin(-80.50, -0.50, 0.05, 0.05),
        crs="EPSG:4326",
        nodata=0,
    )
    tile2 = _write_gtiff(
        tmp_path / "tile2.tif",
        np.full((4, 4), 10, dtype="uint8"),
        transform=from_origin(-80.30, -0.50, 0.05, 0.05),
        crs="EPSG:4326",
        nodata=0,
    )
    fake_items = [
        SimpleNamespace(assets={"map": SimpleNamespace(href=str(tile1))}),
        SimpleNamespace(assets={"map": SimpleNamespace(href=str(tile2))}),
    ]
    monkeypatch.setattr(exposure, "search_worldcover_items", lambda *a, **kw: fake_items)

    out_dir = tmp_path / "wc_out"
    out_path = exposure.download_worldcover(
        (-80.40, -0.65, -80.20, -0.55),
        output_dir=out_dir,
        year=2021,
    )
    assert out_path.exists()
    assert not (out_dir / ".worldcover_2021_mosaic_tmp.tif").exists()
    with rasterio.open(out_path) as src:
        mosaic = src.read(1)
    assert mosaic.shape == (2, 4)
    # Mitad izquierda de tile1 (40), mitad derecha de tile2 (10)
    assert set(np.unique(mosaic[:, :2])) == {40}
    assert set(np.unique(mosaic[:, 2:])) == {10}


def _make_gpkg_zip(zip_path: Path, gpkg_name: str, layers: dict[str, gpd.GeoDataFrame]) -> Path:
    tmp_gpkg = zip_path.parent / gpkg_name
    for lyr_name, gdf in layers.items():
        gdf.to_file(tmp_gpkg, layer=lyr_name, driver="GPKG")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(tmp_gpkg, arcname=gpkg_name)
    tmp_gpkg.unlink()
    return zip_path


def test_fetch_hotosm_layer_reads_zip_clips_and_caches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_dir = tmp_path / "hotosm"
    out_dir.mkdir(parents=True, exist_ok=True)

    schools_zip = _make_gpkg_zip(
        out_dir / "hotosm_ecu_education_facilities_osm_gpkg.zip",
        "education_facilities.gpkg",
        {
            "points": gpd.GeoDataFrame(
                {
                    "id": ["10", "11"],
                    "name": ["Esc 1", "Fuera"],
                    "amenity": ["school", "school"],
                },
                geometry=[Point(-80.45, -1.05), Point(-79.00, -1.00)],
                crs="EPSG:4326",
            ),
            "polygons": gpd.GeoDataFrame(
                {
                    "id": ["way/20"],
                    "name": ["Colegio Poli"],
                    "amenity": ["college"],
                },
                geometry=[box(-80.46, -1.06, -80.455, -1.055)],
                crs="EPSG:4326",
            ),
        },
    )
    health_zip = _make_gpkg_zip(
        out_dir / "hotosm_ecu_health_facilities_osm_gpkg.zip",
        "health_facilities.gpkg",
        {
            "health_facilities": gpd.GeoDataFrame(
                {
                    "id": ["30"],
                    "name": ["Centro Salud"],
                    "amenity": [None],
                    "healthcare": ["clinic"],
                },
                geometry=[Point(-80.44, -1.04)],
                crs="EPSG:4326",
            )
        },
    )
    roads_zip = _make_gpkg_zip(
        out_dir / "hotosm_ecu_roads_osm_gpkg.zip",
        "roads.gpkg",
        {
            "roads": gpd.GeoDataFrame(
                {
                    "id": ["100", "101"],
                    "name": ["Via Principal", "Sendero"],
                    "highway": ["primary", "footway"],
                },
                geometry=[
                    LineString([(-80.48, -1.05), (-80.42, -1.05)]),
                    LineString([(-80.48, -1.04), (-80.42, -1.04)]),
                ],
                crs="EPSG:4326",
            )
        },
    )

    dl_calls = {"count": 0}

    def fake_download(category: str, **kwargs) -> Path:
        dl_calls["count"] += 1
        return {"schools": schools_zip, "health": health_zip, "roads": roads_zip}[category]

    monkeypatch.setattr(exposure, "download_hotosm_gpkg", fake_download)

    aoi = box(-80.50, -1.10, -80.40, -1.00)
    schools = exposure.fetch_hotosm_layer(aoi, "schools", output_dir=out_dir)
    assert list(schools.columns) == list(exposure.OSM_SCHEMA_COLUMNS)
    assert len(schools) == 2
    assert set(schools["osm_id"]) == {"node/10", "way/20"}
    assert all(schools.geometry.geom_type == "Point")
    assert (out_dir / "osm_schools.gpkg").exists()

    # Segunda llamada reutiliza caché (sin volver a invocar download_hotosm_gpkg)
    schools2 = exposure.fetch_hotosm_layer(aoi, "schools", output_dir=out_dir)
    assert dl_calls["count"] == 1
    assert len(schools2) == 2

    health = exposure.fetch_hotosm_layer(aoi, "health", output_dir=out_dir)
    assert list(health.columns) == list(exposure.OSM_SCHEMA_COLUMNS)
    assert len(health) == 1
    assert health.iloc[0]["subtype"] == "clinic"

    roads = exposure.fetch_hotosm_layer(aoi, "roads", output_dir=out_dir)
    assert list(roads.columns) == list(exposure.OSM_SCHEMA_COLUMNS)
    assert len(roads) == 1
    assert roads.iloc[0]["subtype"] == "primary"


def test_cache_tag_validation_and_normalization() -> None:
    assert exposure._normalize_cache_tag(None) is None
    assert exposure._normalize_cache_tag("Los Ríos") == "los_rios"
    assert exposure._normalize_cache_tag("  guayas ") == "guayas"
    assert exposure._normalize_cache_tag("Manabí-2026") == "manabi-2026"
    for invalid in ("   ", "!!!", "___"):
        with pytest.raises(ValueError):
            exposure._normalize_cache_tag(invalid)


def test_worldpop_cache_tag_shares_raw_and_validates_aoi(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Grilla de 4x4: mitad superior (filas 0..1) = 10, mitad inferior (filas 2..3) = 50
    arr = np.vstack(
        [
            np.full((2, 4), 10.0, dtype="float32"),
            np.full((2, 4), 50.0, dtype="float32"),
        ]
    )
    src_tif = _write_gtiff(
        tmp_path / "ecu_pop_src.tif",
        arr,
        transform=from_origin(-80.50, -0.50, 0.05, 0.05),
        crs="EPSG:4326",
        nodata=-99999.0,
    )
    raw_bytes = src_tif.read_bytes()
    calls = {"count": 0}

    class FakeStreamResponse:
        def __enter__(self) -> FakeStreamResponse:
            return self

        def __exit__(self, *args) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_content(self, chunk_size: int = 1024):
            yield raw_bytes

    def fake_get(url: str, stream: bool, timeout: int) -> FakeStreamResponse:
        calls["count"] += 1
        return FakeStreamResponse()

    monkeypatch.setattr(exposure.requests, "get", fake_get)

    out_dir = tmp_path / "wp_cache"
    aoi_a = (-80.49, -0.59, -80.31, -0.51)  # filas superiores (10)
    aoi_b = (-80.49, -0.69, -80.31, -0.61)  # filas inferiores (50)

    clip_a = exposure.download_worldpop(
        aoi_a, output_dir=out_dir, filename="ecu_wp.tif", cache_tag="manabi"
    )
    clip_b = exposure.download_worldpop(
        aoi_b, output_dir=out_dir, filename="ecu_wp.tif", cache_tag="guayas"
    )
    assert calls["count"] == 1
    assert clip_a == out_dir / "ecu_wp_clipped_manabi.tif"
    assert clip_b == out_dir / "ecu_wp_clipped_guayas.tif"
    with rasterio.open(clip_a) as src:
        assert np.all(src.read(1) == 10.0)
        assert src.tags().get("cache_tag") == "manabi"
    with rasterio.open(clip_b) as src:
        assert np.all(src.read(1) == 50.0)
        assert src.tags().get("cache_tag") == "guayas"

    # Sin cache_tag conserva nombre histórico, pero NO reutiliza en silencio ante otro AOI
    clip_default_a = exposure.download_worldpop(aoi_a, output_dir=out_dir, filename="ecu_wp.tif")
    assert clip_default_a == out_dir / "ecu_wp_clipped.tif"
    assert calls["count"] == 1
    with rasterio.open(clip_default_a) as src:
        assert np.all(src.read(1) == 10.0)

    with pytest.warns(UserWarning, match="no cubre el bbox solicitado"):
        clip_default_b = exposure.download_worldpop(aoi_b, output_dir=out_dir, filename="ecu_wp.tif")
    assert clip_default_b == out_dir / "ecu_wp_clipped.tif"
    assert calls["count"] == 1
    with rasterio.open(clip_default_b) as src:
        assert np.all(src.read(1) == 50.0)

    # Caché legada sin etiqueta aoi_bbox: hit si cubre AOI A, recalcula si se pide AOI B
    exposure.clip_raster_to_aoi(src_tif, aoi_a, clip_default_a)
    with rasterio.open(clip_default_a) as src:
        assert "aoi_bbox" not in (src.tags() or {})
    hit_legacy = exposure.download_worldpop(aoi_a, output_dir=out_dir, filename="ecu_wp.tif")
    assert hit_legacy == clip_default_a
    with rasterio.open(hit_legacy) as src:
        assert np.all(src.read(1) == 10.0)

    with pytest.warns(UserWarning, match="no cubre el bbox solicitado"):
        rebuilt_legacy = exposure.download_worldpop(aoi_b, output_dir=out_dir, filename="ecu_wp.tif")
    with rasterio.open(rebuilt_legacy) as src:
        assert np.all(src.read(1) == 50.0)
        assert "aoi_bbox" in (src.tags() or {})


def test_worldcover_cache_tag_and_aoi_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tile_a = _write_gtiff(
        tmp_path / "tile_a.tif",
        np.full((4, 4), 40, dtype="uint8"),
        transform=from_origin(-80.50, -0.50, 0.05, 0.05),
        crs="EPSG:4326",
        nodata=0,
    )
    tile_b = _write_gtiff(
        tmp_path / "tile_b.tif",
        np.full((4, 4), 10, dtype="uint8"),
        transform=from_origin(-79.50, -1.50, 0.05, 0.05),
        crs="EPSG:4326",
        nodata=0,
    )
    search_calls = {"count": 0}

    def fake_search(aoi, year=2021, stac_url=...):
        search_calls["count"] += 1
        _, bbox = exposure.normalize_aoi(aoi)
        if bbox[0] < -80.0:
            return [SimpleNamespace(assets={"map": SimpleNamespace(href=str(tile_a))})]
        return [SimpleNamespace(assets={"map": SimpleNamespace(href=str(tile_b))})]

    monkeypatch.setattr(exposure, "search_worldcover_items", fake_search)

    out_dir = tmp_path / "wc_cache"
    aoi_a = (-80.45, -0.65, -80.35, -0.55)
    aoi_b = (-79.45, -1.65, -79.35, -1.55)

    wc_manabi = exposure.download_worldcover(aoi_a, output_dir=out_dir, year=2021, cache_tag="manabi")
    wc_guayas = exposure.download_worldcover(aoi_b, output_dir=out_dir, year=2021, cache_tag="guayas")
    assert wc_manabi == out_dir / "worldcover_2021_manabi.tif"
    assert wc_guayas == out_dir / "worldcover_2021_guayas.tif"
    assert search_calls["count"] == 2
    with rasterio.open(wc_manabi) as src:
        assert set(np.unique(src.read(1))) == {40}
    with rasterio.open(wc_guayas) as src:
        assert set(np.unique(src.read(1))) == {10}

    # Sin cache_tag: hit en AOI A, recálculo con warning en AOI B
    wc_default_a = exposure.download_worldcover(aoi_a, output_dir=out_dir, year=2021)
    assert wc_default_a == out_dir / "worldcover_2021.tif"
    assert search_calls["count"] == 3
    wc_default_a2 = exposure.download_worldcover(aoi_a, output_dir=out_dir, year=2021)
    assert wc_default_a2 == wc_default_a
    assert search_calls["count"] == 3

    with pytest.warns(UserWarning, match="no cubre el bbox solicitado"):
        wc_default_b = exposure.download_worldcover(aoi_b, output_dir=out_dir, year=2021)
    assert wc_default_b == out_dir / "worldcover_2021.tif"
    assert search_calls["count"] == 4
    with rasterio.open(wc_default_b) as src:
        assert set(np.unique(src.read(1))) == {10}


def test_fetch_hotosm_layer_cache_tag_shares_zip_and_validates_aoi(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_dir = tmp_path / "hotosm_cache"
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_name = "hotosm_ecu_education_facilities_osm_gpkg.zip"
    schools_zip = _make_gpkg_zip(
        out_dir / zip_name,
        "education_facilities.gpkg",
        {
            "points": gpd.GeoDataFrame(
                {
                    "id": ["10", "20"],
                    "name": ["Esc Manabi", "Esc Guayas"],
                    "amenity": ["school", "school"],
                },
                geometry=[Point(-80.45, -1.05), Point(-79.85, -2.15)],
                crs="EPSG:4326",
            )
        },
    )
    zip_bytes = schools_zip.read_bytes()
    schools_zip.unlink()

    req_calls = {"count": 0}

    class FakeStreamResponse:
        def __enter__(self) -> FakeStreamResponse:
            return self

        def __exit__(self, *args) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_content(self, chunk_size: int = 1024):
            yield zip_bytes

    def fake_get(url: str, stream: bool, headers: dict, timeout: int) -> FakeStreamResponse:
        req_calls["count"] += 1
        return FakeStreamResponse()

    monkeypatch.setattr(exposure.requests, "get", fake_get)

    aoi_a = box(-80.50, -1.10, -80.40, -1.00)
    aoi_b = box(-79.90, -2.20, -79.80, -2.10)

    gdf_manabi = exposure.fetch_hotosm_layer(aoi_a, "schools", output_dir=out_dir, cache_tag="manabi")
    gdf_guayas = exposure.fetch_hotosm_layer(aoi_b, "schools", output_dir=out_dir, cache_tag="guayas")
    assert req_calls["count"] == 1
    assert (out_dir / zip_name).exists()
    assert (out_dir / "osm_schools_manabi.gpkg").exists()
    assert (out_dir / "osm_schools_manabi.meta.json").exists()
    assert (out_dir / "osm_schools_guayas.gpkg").exists()
    assert (out_dir / "osm_schools_guayas.meta.json").exists()
    assert list(gdf_manabi["name"]) == ["Esc Manabi"]
    assert list(gdf_guayas["name"]) == ["Esc Guayas"]

    # Sin cache_tag: crea osm_schools.gpkg para AOI A, recalcula con warning para AOI B sin redescargar ZIP
    gdf_default_a = exposure.fetch_hotosm_layer(aoi_a, "schools", output_dir=out_dir)
    assert list(gdf_default_a["name"]) == ["Esc Manabi"]
    assert (out_dir / "osm_schools.gpkg").exists()
    assert (out_dir / "osm_schools.meta.json").exists()
    assert req_calls["count"] == 1

    with pytest.warns(UserWarning, match="no cubre el bbox solicitado"):
        gdf_default_b = exposure.fetch_hotosm_layer(aoi_b, "schools", output_dir=out_dir)
    assert list(gdf_default_b["name"]) == ["Esc Guayas"]
    assert req_calls["count"] == 1

    # Caché legada sin .meta.json: no se reutiliza en silencio; se recalcula y se escribe el sidecar
    meta_path = out_dir / "osm_schools.meta.json"
    meta_path.unlink()
    with pytest.warns(UserWarning, match="no tiene metadatos AOI"):
        gdf_rebuilt = exposure.fetch_hotosm_layer(aoi_a, "schools", output_dir=out_dir)
    assert list(gdf_rebuilt["name"]) == ["Esc Manabi"]
    assert meta_path.exists()
    assert req_calls["count"] == 1


def test_fetch_osm_layer_cache_tag_and_aoi_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"count": 0}

    class FakeResponse:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

    def fake_post(url: str, data: dict, timeout: int, headers: dict | None = None) -> FakeResponse:
        calls["count"] += 1
        query = data["data"]
        if "-80.5" in query:
            return FakeResponse(
                {
                    "elements": [
                        {
                            "type": "node",
                            "id": 1,
                            "lon": -80.45,
                            "lat": -1.05,
                            "tags": {"amenity": "school", "name": "Esc A"},
                        }
                    ]
                }
            )
        return FakeResponse(
            {
                "elements": [
                    {
                        "type": "node",
                        "id": 2,
                        "lon": -79.85,
                        "lat": -2.15,
                        "tags": {"amenity": "school", "name": "Esc B"},
                    }
                ]
            }
        )

    monkeypatch.setattr(exposure.requests, "post", fake_post)

    aoi_a = box(-80.50, -1.10, -80.40, -1.00)
    aoi_b = box(-79.90, -2.20, -79.80, -2.10)

    gdf_a = exposure.fetch_osm_layer(aoi_a, "schools", output_dir=tmp_path, cache_tag="manabi")
    gdf_b = exposure.fetch_osm_layer(aoi_b, "schools", output_dir=tmp_path, cache_tag="guayas")
    assert calls["count"] == 2
    assert (tmp_path / "osm_schools_manabi.gpkg").exists()
    assert (tmp_path / "osm_schools_guayas.gpkg").exists()
    assert list(gdf_a["name"]) == ["Esc A"]
    assert list(gdf_b["name"]) == ["Esc B"]

    # Sin cache_tag: hit en AOI A, recálculo con warning en AOI B
    default_a = exposure.fetch_osm_layer(aoi_a, "schools", output_dir=tmp_path)
    assert list(default_a["name"]) == ["Esc A"]
    assert calls["count"] == 3
    default_a_hit = exposure.fetch_osm_layer(aoi_a, "schools", output_dir=tmp_path)
    assert list(default_a_hit["name"]) == ["Esc A"]
    assert calls["count"] == 3

    with pytest.warns(UserWarning, match="no cubre el bbox solicitado"):
        default_b = exposure.fetch_osm_layer(aoi_b, "schools", output_dir=tmp_path)
    assert list(default_b["name"]) == ["Esc B"]
    assert calls["count"] == 4


def test_clip_gdf_to_geom_matches_geopandas_clip(tmp_path: Path) -> None:
    from shapely.geometry import MultiPolygon

    # MultiPolygon con hueco interior + isla separada
    main_poly = Polygon(
        [(0, 0), (10, 0), (10, 10), (0, 10)],
        holes=[[(3, 3), (7, 3), (7, 7), (3, 7)]],
    )
    island = box(12, 0, 15, 5)
    aoi_geom = MultiPolygon([main_poly, island])
    aoi_gdf = gpd.GeoDataFrame(geometry=[aoi_geom], crs="EPSG:4326")

    gdf = gpd.GeoDataFrame(
        {
            "id": [
                "pt_in",
                "pt_border",
                "pt_hole",
                "pt_out",
                "ln_in",
                "ln_cross_border",
                "ln_cross_hole",
                "ln_touch_border",
                "ln_out",
                "poly_in",
                "poly_cross",
            ]
        },
        geometry=[
            Point(1, 1),
            Point(0, 5),
            Point(5, 5),
            Point(20, 20),
            LineString([(1, 1), (2, 2)]),
            LineString([(-2, 1), (2, 1)]),
            LineString([(1, 5), (9, 5)]),
            LineString([(0, 0), (0, 10)]),
            LineString([(20, 0), (25, 0)]),
            box(13, 1, 14, 2),
            box(9, 1, 13, 4),
        ],
        index=[101, 105, 110, 112, 200, 203, 207, 211, 215, 301, 309],
        crs="EPSG:4326",
    )

    fast = exposure._clip_gdf_to_geom(gdf, aoi_geom)
    # gpd.clip agrupa internamente por tipo de geometría; comparamos tras ordenar por id
    ref = gpd.clip(gdf, aoi_gdf)

    fast_sorted = fast.sort_values("id").reset_index(drop=True)
    ref_sorted = ref.sort_values("id").reset_index(drop=True)
    assert list(fast_sorted["id"]) == list(ref_sorted["id"])
    assert str(fast_sorted.crs) == str(ref_sorted.crs)
    for g_fast, g_ref in zip(fast_sorted.geometry, ref_sorted.geometry):
        assert g_fast.equals(g_ref)

    # Casos borde: GeoDataFrame vacío y sin intersección
    empty_res = exposure._clip_gdf_to_geom(gdf.iloc[0:0], aoi_geom)
    assert empty_res.empty
    disjoint_res = exposure._clip_gdf_to_geom(gdf, box(50, 50, 60, 60))
    assert disjoint_res.empty

    # Lectura de caché vectorial (.gpkg) con líneas que cruzan el borde
    lines_only = gdf[gdf["id"].str.startswith("ln_")].copy()
    cache_gpkg = tmp_path / "lines_cache.gpkg"
    lines_only.to_file(cache_gpkg, driver="GPKG")
    cached_fast = exposure._read_and_clip_vector_cache(cache_gpkg, aoi_geom).sort_values("id").reset_index(drop=True)
    cached_ref = gpd.clip(lines_only, aoi_gdf).sort_values("id").reset_index(drop=True)
    assert list(cached_fast["id"]) == list(cached_ref["id"])
    for g_fast, g_ref in zip(cached_fast.geometry, cached_ref.geometry):
        assert g_fast.equals(g_ref)
