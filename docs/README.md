# Portal web interactivo — Atlas de inundaciones El Niño 2026–27 (Manabí)

Carpeta estática **autocontenida** (HTML, CSS y JS sin paso de compilación) pensada para:

1. **Revisar en local** mientras el repositorio principal `atlas-inundaciones-elnino-ec` permanece privado (`D-001`).
2. **Publicarse en una Organización independiente de GitHub Pages** (`https://github.com/atlas-inundaciones-ec/atlas-inundaciones-ec.github.io` → `https://atlas-inundaciones-ec.github.io/`) una vez completado el envío previo a la SNGR (`AGENTS.md` §4.2).

## Contenido

- `index.html`, `styles.css`, `app.js`: interfaz móvil con tema claro/oscuro, mapa interactivo Leaflet, tabla ordenable de los 22 cantones, visor de fichas (modal con navegación), sección de validación (`T-20` / `T-60`), galería de la guía de WhatsApp y metodología.
- `.nojekyll`: desactiva Jekyll en GitHub Pages para servir carpetas y archivos tal cual.
- `data/`:
  - `manabi_impacto_meta.json`, `resumen_cantones.csv`, `resumen_parroquias.csv`, `resumen_manabi.md`
  - `validacion_t20_gfm_emsr.json`
  - `manabi_parroquias_web.geojson`, `manabi_inundacion_gfm_web.geojson`, `manabi_inundacion_emsr_web.geojson` (exportados con `atlas.report.export_web_geometries`)
  - `manabi_exposicion_base.csv` (respaldo si aún no existe corrida de impacto)
- `fichas/`: 22 fichas cantonales (`ficha_<canton>.png` y `ficha_<canton>.pdf`, 44 archivos).
- `assets/validacion/fig1_acuerdo_gfm_ems.png`: figura comparativa `T-60` (Milagro y San Vicente).
- `assets/whatsapp/`: 5 tarjetas verticales (`1080×1920`) con recomendaciones de fuentes oficiales (SNGR, ECU 911, MSP, ARCOTEL, MINTEL y `D-008`).

## Vista previa local

**No abras `index.html` con doble clic (`file://`)**, porque el navegador bloquea la lectura de JSON/CSV/GeoJSON locales. Levanta un servidor desde la raíz del repositorio:

```bash
python3 -m http.server 8000 --directory docs
```

Luego abre `http://localhost:8000` en el navegador.

## Cómo publicar en `https://atlas-inundaciones-ec.github.io/`

> **Recordatorio (`D-001` / `AGENTS.md` §4.2):** publicar solo después de enviar los resultados a la SNGR y contar con el respaldo institucional (`T-03`).

1. Crea la organización gratuita `atlas-inundaciones-ec` en GitHub y dentro crea el repositorio público `atlas-inundaciones-ec.github.io` (manteniendo `JeffersonConza/atlas-inundaciones-elnino-ec` privado).
2. Clónalo en `C:\Users\jconza\Documents\atlas-inundaciones-ec.github.io` (junto a `PLAN_EL_NINO_EC`) y copia **únicamente el contenido de `docs/`** (incluyendo `.nojekyll`):
   ```bash
   cd /mnt/c/Users/jconza/Documents
   git clone https://github.com/atlas-inundaciones-ec/atlas-inundaciones-ec.github.io.git
   cp -r /mnt/c/Users/jconza/Documents/PLAN_EL_NINO_EC/docs/. /mnt/c/Users/jconza/Documents/atlas-inundaciones-ec.github.io/
   cd /mnt/c/Users/jconza/Documents/atlas-inundaciones-ec.github.io
   git branch -M main
   git add -A
   git commit -m "Publicar portal Atlas de inundaciones (corte AAAA-MM-DD)"
   git.exe push -u origin main
   ```
3. En GitHub, entra a **Settings → Pages → Deploy from a branch → `main` / `(root)`** y guarda.
4. La página quedará disponible en `https://atlas-inundaciones-ec.github.io/`.
5. Opcional: enlázala desde tu portada `https://jeffersonconza.github.io/`.

## Regla de seguridad para datos sintéticos

Si `data/manabi_impacto_meta.json` tiene `"sintetico": true`, la web oculta automáticamente las cifras de impacto y los enlaces a fichas salvo que se abra con `?prueba=1`.

> **Estimación satelital independiente, no es cifra oficial.** Las cifras oficiales de emergencia corresponden a la Secretaría Nacional de Gestión de Riesgos (SNGR).
