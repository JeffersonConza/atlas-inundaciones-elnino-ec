# Datos

- `raw/`: descargas originales (GFM, EMSR, WorldPop, OSM, límites). **No se versionan**; se regeneran con los notebooks.
- `processed/`: resultados livianos (CSV, GeoPackage por parroquia) que sí se publican. Ej.: `manabi_parroquias.gpkg` (75 parroquias INEC de Manabí, generado con `atlas.boundaries`).

Cada dataset debe registrar su fuente, fecha de descarga y licencia en la tabla de abajo.

| Dataset | Fuente | Licencia | Fecha de descarga |
|---|---|---|---|
| Extensión de inundación | Copernicus GFM | Copernicus (libre, con atribución) | — |
| Referencia EMSR939 (San Vicente, Manabí) y EMSR936 (Milagro, Guayas) | Copernicus EMS Rapid Mapping (API pública) | Copernicus (libre, con atribución) | 2026-12-21 (EMSR939 DEL) |
| Población | WorldPop Global2 R2025A, Ecuador 2026, 100 m constrained (GHSL como respaldo) | CC-BY 4.0 | — |
| Agua permanente | JRC Global Surface Water (Planetary Computer) | Copernicus / JRC (libre, con atribución) | — |
| Cobertura del suelo (cultivos = clase 40) | ESA WorldCover (Planetary Computer) | CC-BY 4.0 | — |
| Escuelas, salud, vías | OpenStreetMap (Overpass / Geofabrik) | ODbL | — |
| Límites parroquiales (ADM3) | INEC vía HDX COD-AB Ecuador (`cod-ab-ecu`, act. 2026-12-18) | CC BY-IGO | 2026-12-21 |
