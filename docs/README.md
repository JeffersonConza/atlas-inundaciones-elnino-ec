# Atlas de inundaciones El Niño 2026–27 — Ecuador

> **Estimación satelital independiente, no es cifra oficial.** Las cifras oficiales de emergencia corresponden a la Secretaría Nacional de Gestión de Riesgos (SNGR).

Portal web estático e interactivo con estimaciones de exposición por inundación en tres provincias de la Costa ecuatoriana: **Manabí**, **Guayas** y **Los Ríos** (159 parroquias, 60 cantones y 120 fichas descargables en PNG y PDF).

## Contenido del portal

- `index.html`, `styles.css`, `app.js`: interfaz adaptable con tema claro/oscuro, selector de provincia (`?prov=manabi`, `?prov=guayas`, `?prov=los_rios`), mapa interactivo Leaflet, tabla ordenable por cantón, visor de fichas, sección de validación, galería de preparación para WhatsApp y metodología.
- `.nojekyll`: desactiva Jekyll en GitHub Pages para servir archivos y subcarpetas tal cual.
- `data/`: tablas resumen, metadatos, recurrencia por parroquia y capas GeoJSON simplificadas en `EPSG:4326` para Manabí (en la raíz de `data/`), Guayas (`data/guayas/`) y Los Ríos (`data/los_rios/`), más el archivo de validación técnica `validacion_t20_gfm_emsr.json`.
  - Capas del mapa: parroquias, extensión máxima acumulada de inundación (Copernicus GFM), **zonas persistentes excluidas** (agua en ≥50 % de las pasadas sensibles; posibles arrozales con riego o humedales) y delineaciones complementarias de Copernicus EMS Rapid Mapping cuando existen (**EMSR939** en San Vicente, Manabí; **EMSR936** en Milagro, Guayas).
- `fichas/`: 60 fichas cantonales en PNG y PDF (120 archivos):
  - Manabí (`fichas/`): 22 cantones.
  - Guayas (`fichas/guayas/`): 25 cantones.
  - Los Ríos (`fichas/los_rios/`): 13 cantones.
- `assets/validacion/fig1_acuerdo_gfm_ems.png`: figura comparativa de acuerdo espacial entre Copernicus GFM y EMS.
- `assets/whatsapp/`: 5 tarjetas verticales (`1080×1920 px`) con recomendaciones de fuentes oficiales (SNGR, ECU 911, MSP, ARCOTEL y MINTEL).
- `assets/whatsapp/audio/`: 5 notas de voz MP3 para escuchar y reenviar junto a cada tarjeta (voz generada con inteligencia artificial).

## Vista previa local

No abras `index.html` directamente (`file://`), ya que el navegador bloquea la lectura de archivos JSON, CSV y GeoJSON locales. Inicia un servidor estático dentro de esta carpeta:

```bash
python3 -m http.server 8000
```

Luego abre `http://localhost:8000` en el navegador.

## Fuentes de datos y licencias

- **Inundación:** Copernicus Global Flood Monitoring (GFM, Sentinel-1) y Copernicus EMS Rapid Mapping (`EMSR939` y `EMSR936`).
- **Población:** WorldPop Global2 R2025A 2026 (100 m, *constrained*).
- **Infraestructura:** OpenStreetMap vía HDX HOTOSM Ecuador (ODbL).
- **Cultivos anuales:** ESA WorldCover 2021 v200 (clase 40).
- **Límites administrativos:** INEC vía HDX COD-AB Ecuador.
- **Licencias:** código del portal bajo licencia MIT; datos elaborados bajo CC-BY 4.0; datos de terceros sujetos a sus licencias originales.

## Limitaciones principales

- El radar Sentinel-1 subestima la inundación en zonas urbanas densas (agua entre edificios) y fuera de su máscara de sensibilidad.
- Sentinel-1 no observa a diario: inundaciones breves pueden no quedar registradas.
- El método no detecta deslizamientos ni incluye cultivos permanentes (cacao, plátano) ni pastos (solo WorldCover clase 40).
- Se excluyen del impacto las zonas con agua en el 50 % o más de las pasadas sensibles (posibles arrozales con riego o humedales); en zonas arroceras parte del área restante aún puede corresponder a riego.

## Protección frente a datos de prueba

Si cualquier archivo `*_impacto_meta.json` declara `"sintetico": true`, la interfaz oculta automáticamente las cifras de impacto y las descargas de fichas (salvo vista previa explícita con `?prueba=1`).
