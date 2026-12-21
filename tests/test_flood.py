import geopandas as gpd
from shapely.geometry import box

from atlas import flood

ACTIVATION = {
    "code": "EMSR939",
    "aois": [
        {
            "number": 1,
            "name": "San Vicente",
            "products": [
                {"id": 1, "type": "DEL", "monitoringNumber": 0,
                 "version": {"statusCode": "F", "reason": "", "deliveryTime": "2026-12-10T02:38"},
                 "downloadPath": "https://x/EMSR939_AOI01_DEL_PRODUCT_v1.zip"},
                {"id": 2, "type": "GRA", "monitoringNumber": 2,
                 "version": {"statusCode": "N", "reason": "Product cancelled because of persistent cloud coverage"},
                 "downloadPath": ""},
            ],
        }
    ],
}


def test_list_products():
    df = flood.list_products(ACTIVATION)
    assert list(df["type"]) == ["DEL", "GRA"]
    assert df.loc[0, "status"] == "F"
    assert df.loc[1, "download_url"] == ""
    assert "cloud" in df.loc[1, "status_reason"]


def _observed():
    return gpd.GeoDataFrame(
        {
            "event_type": ["5-Flood", "6-Mass Movement", "6-Mass Movement"],
            "geometry": [box(-80.40, -0.60, -80.39, -0.59)] * 3,
        },
        crs="EPSG:4326",
    )


def test_flood_polygons_drop_landslides():
    out = flood.flood_polygons(_observed())
    assert list(out["event_type"]) == ["5-Flood"]


def test_summarize_events():
    s = flood.summarize_events(_observed()).set_index("event_type")
    assert s.loc["6-Mass Movement", "poligonos"] == 2
    assert s.loc["5-Flood", "area_km2"] > 1.0


def test_download_file_cleans_part_on_error(tmp_path):
    import pytest
    dest = tmp_path / "x.zip"
    with pytest.raises(Exception):
        flood.download_file("http://127.0.0.1:9/nada.zip", dest, timeout=2)
    assert not dest.exists()
    assert not (tmp_path / "x.zip.part").exists()
