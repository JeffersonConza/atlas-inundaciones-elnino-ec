# Atlas de inundaciones El Niño 2026–27 (Ecuador)

Un granito de arena para la Costa ecuatoriana: traducir lo que ven los satélites
en **impacto por parroquia** (personas, escuelas, centros de salud, vías y cultivos
bajo el agua) y en **zonas de inundación recurrente**, para apoyar la preparación
ante la intensificación esperada en febrero–marzo de 2027.

> **Aviso:** estimación satelital independiente, **no es cifra oficial**.
> Las cifras oficiales son las de la Secretaría Nacional de Gestión de Riesgos (SNGR).

## Estado

| MVP | Descripción | Estado |
|---|---|---|
| 1 | Ficha de impacto por parroquia, piloto Manabí (29 ago 2026 → hoy) | 🔜 en preparación |
| 2 | Mapa de recurrencia (pasadas inundadas / pasadas observadas) | pendiente |
| 3 | Boletín semanal automático (GitHub Actions) | pendiente |
| 4 | Guía visual para WhatsApp (`guia-whatsapp/imagenes/`) | ✅ 5 tarjetas aprobadas |
| 6 | Nota técnica: validación GFM vs. EMSR936 (Milagro) + EMSR939 cualitativo (`D-007`) | pendiente |

## Datos y fuentes

| Qué | Fuente | Acceso |
|---|---|---|
| Extensión de inundación (Sentinel-1) | [Copernicus GFM](https://global-flood.emergency.copernicus.eu/technical-information/glofas-gfm) | EODC STAC API público (sin registro); API REST como respaldo (`D-010`) |
| Referencia para validar | Copernicus EMS Rapid Mapping (EMSR939, EMSR936) | descarga por activación |
| Agua permanente, cobertura del suelo | JRC Global Surface Water, ESA WorldCover | Planetary Computer (STAC) |
| Población | WorldPop R2025A 2026 (100 m, constrained); GHSL como respaldo | descarga |
| Escuelas, salud, vías | OpenStreetMap (Geofabrik / Overpass) | sin registro |
| Límites parroquiales | INEC / geoBoundaries | descarga |

Detalle de licencias y fechas de descarga en [`data/README.md`](data/README.md).

## Estructura

```
notebooks/        análisis paso a paso (01_..., 02_...)
src/atlas/        funciones reutilizables
tests/            pruebas de src/atlas
data/raw/         descargas (no se versionan)
data/processed/   resultados livianos publicables (CSV, GeoPackage)
docs/             página web (GitHub Pages) y fichas PDF/PNG
guia-whatsapp/    guía visual de preparación (MVP 4)
```

## Cómo reproducir

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src python -m atlas.pipeline   # atlas completo con corte = hoy (~10-15 min, sin cuentas)
jupyter lab                              # notebooks 01 (exposición) y 02 (GFM + impacto)
```

Todas las fuentes son públicas (GFM vía EODC STAC, `D-010`); `.env` es opcional (`ATLAS_DATA_DIR`).
Cada lunes una GitHub Action rehace el atlas y abre un PR para revisión humana (`D-012`); nada se publica sin revisar.

## Limitaciones conocidas

- El radar subestima la inundación en **zonas urbanas** (agua entre edificios).
- Sentinel-1 no pasa a diario: inundaciones cortas pueden no registrarse.
- No detecta **deslizamientos**.

## Cómo trabajamos

Dos asistentes (Claude Code y Antigravity CLI) coordinados por archivos: ver
[`AGENTS.md`](AGENTS.md), [`TASKS.md`](TASKS.md) y [`DECISIONS.md`](DECISIONS.md).

## Licencias

- Código: [MIT](LICENSE).
- Datos producidos aquí: [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Datos de terceros: según su fuente (Copernicus, ODbL de OpenStreetMap, etc.).
