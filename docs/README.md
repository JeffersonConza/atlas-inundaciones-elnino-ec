# Página web estática del atlas (`docs/`)

Sitio ligero, *mobile-first* y sin paso de compilación para publicar los resultados del **Atlas de inundaciones El Niño 2026–27 (Ecuador)**.

## Estructura

- `index.html`, `styles.css`, `app.js`: interfaz principal (tema claro/oscuro, aviso obligatorio SNGR, tabla ordenable de cantones y las 4 limitaciones conocidas).
- `data/`: datos servidos por GitHub Pages (todas las rutas se leen desde `./data/`):
  - `resumen_cantones.csv` y `manabi_impacto_meta.json`: escritos por `atlas.report.export_summary_tables(..., output_dir="docs/data")`.
  - `manabi_exposicion_base.csv`: copia de `data/processed/manabi_exposicion_base.csv` usada como respaldo de línea base mientras no exista una corrida real validada de Copernicus GFM.
- `fichas/`: fichas cantonales `ficha_<slug>.png` y `ficha_<slug>.pdf` generadas por `atlas.report.generate_all_canton_cards(..., output_dir="docs/fichas")`.

## Reglas de publicación

- Modo `impact` exige **ambos**: `docs/data/resumen_cantones.csv` y `docs/data/manabi_impacto_meta.json`. Si falta el archivo de metadatos, la web no muestra cifras de impacto.
- Si `manabi_impacto_meta.json` tiene `"sintetico": true`, la web oculta las cifras de impacto salvo que se abra explícitamente con `?prueba=1` (mostrando el banner rojo de datos de prueba y deshabilitando enlaces a fichas).
- El repositorio permanece privado hasta completar la validación (`D-001`).
