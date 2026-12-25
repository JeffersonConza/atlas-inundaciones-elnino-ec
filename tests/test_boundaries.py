import geopandas as gpd
import pytest
from shapely.geometry import box

from atlas import boundaries


def _adm3():
    rows = []
    for i, (prov, canton) in enumerate([("EC13", "EC1301"), ("EC13", "EC1302"), ("EC09", "EC0901")]):
        rows.append(
            {
                "adm3_srcid": f"{canton}5{i}",
                "adm3_name": f"P{i}",
                "adm2_srcid": canton,
                "adm2_name": f"C{i}",
                "adm1_srcid": prov,
                "adm1_name": "Manabi" if prov == "EC13" else "Guayas",
                # ~0.01° x 0.01° cerca de Portoviejo
                "geometry": box(-80.46 + i * 0.01, -1.06, -80.45 + i * 0.01, -1.05),
            }
        )
    return gpd.GeoDataFrame(rows, crs="EPSG:4326")


def test_tidy_filters_province_and_renames():
    out = boundaries.tidy_parroquias(_adm3(), "EC13")
    assert len(out) == 2
    assert set(out["provincia_codigo"]) == {"EC13"}
    assert {"parroquia", "canton", "area_km2"} <= set(out.columns)
    assert out.crs.to_string() == "EPSG:4326"


def test_area_is_in_km2():
    out = boundaries.tidy_parroquias(_adm3(), "EC13")
    # 0.01° ≈ 1.11 km por lado cerca del ecuador → ≈ 1.23 km²
    assert out["area_km2"].between(1.1, 1.35).all()


def test_unknown_province_raises():
    with pytest.raises(ValueError):
        boundaries.tidy_parroquias(_adm3(), "EC99")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Bahia de Caraquez", "Bahía de Caráquez"),
        ("Abdon Calderon (San Francisco)", "Abdón Calderón (San Francisco)"),
        ("Riochico (Rio Chico)", "Riochico (Río Chico)"),
        ("Manabi", "Manabí"),
        ("Charapoto", "Charapotó"),
        ("Riochico", "Riochico"),  # no toca palabras que solo contienen el patrón
        ("Angel Pedro Giler (La Estancilla)", "Ángel Pedro Giler (La Estancilla)"),
        ("Los Rios", "Los Ríos"),
        ("Samborondon", "Samborondón"),
        ("Narcisa de Jesus", "Narcisa de Jesús"),
        ("Alfredo Baquerizo Moreno (Jujan)", "Alfredo Baquerizo Moreno (Juján)"),
        ("Punta", "Punta"),  # "Puna" solo como palabra completa
    ],
)
def test_add_accents(raw, expected):
    assert boundaries.add_accents(raw) == expected


def test_tidy_adds_accents():
    out = boundaries.tidy_parroquias(_adm3(), "EC13")
    assert set(out["provincia"]) == {"Manabí"}


def test_provincias_registry():
    from atlas import config
    assert config.provincia("guayas")["codigo"] == "EC09"
    assert config.provincia("los_rios")["nombre"] == "Los Ríos"
    with pytest.raises(ValueError):
        config.provincia("pichincha")
