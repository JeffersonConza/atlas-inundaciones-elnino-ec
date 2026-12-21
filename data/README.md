# Datos

- `raw/`: descargas originales (GFM, EMSR, WorldPop, OSM, límites). **No se versionan**; se regeneran con los notebooks.
- `processed/`: resultados livianos (CSV, GeoPackage por parroquia) que sí se publican.

Cada dataset debe registrar su fuente, fecha de descarga y licencia en la tabla de abajo.

| Dataset | Fuente | Licencia | Fecha de descarga |
|---|---|---|---|
| Extensión de inundación | Copernicus GFM | Copernicus (libre, con atribución) | — |
| Referencia EMSR939 (San Vicente, Manabí) y EMSR936 (Milagro, Guayas) | Copernicus EMS Rapid Mapping (API pública) | Copernicus (libre, con atribución) | 2026-12-21 (EMSR939 DEL) |
| Población | WorldPop / GHSL | CC-BY 4.0 | — |
| Escuelas, salud, vías | OpenStreetMap | ODbL | — |
| Límites parroquiales (ADM3) | INEC vía HDX COD-AB Ecuador (`cod-ab-ecu`, act. 2026-12-18) | CC BY-IGO | 2026-12-21 |
