# TASKS.md — Tablero y handoff log

Proyecto: **Atlas de inundaciones El Niño 2026–27 (Ecuador)**
Leyenda: `[ ]` pendiente · `[~]` en progreso · `[R]` en revisión cruzada · `[x]` completado
Agentes: `agy` (`agy --conversation=4c448831-a312-4a2b-a6f7-bbf73d815b0e`) · `claude` (`claude --resume 257ca384-53f5-45be-87e4-26e4606683e6`) · `usuario`

---

## Fase 0 — Arranque

| ID | Tarea | Responsable | Revisor | Rama | Estado |
|---|---|---|---|---|---|
| T-00 | Estructura del repo y archivos de coordinación | claude | agy | main | [x] |
| T-01 | Crear repo privado `atlas-inundaciones-elnino-ec` en GitHub y primer push | usuario + claude | — | main | [x] |
| T-02 | Registro en Copernicus GFM; credenciales en `.env` | usuario | — | — | [x] cuenta GFM activada (2026-12-21); STAC público verificado sin credenciales (`D-010`); `.env` opcional |
| T-03 | Pedir al tutor/coautores el respaldo para el oficio (`D-006`) | usuario | — | — | [ ] |

## MVP 1 — Ficha de impacto por parroquia, Manabí (`D-002`)

| ID | Tarea | Responsable | Revisor | Rama | Estado |
|---|---|---|---|---|---|
| T-10 | `atlas/config.py`: rutas, AOI Manabí, fechas, CRS | claude | agy | feat/claude-base | [x] merge `266ec45` |
| T-11 | `atlas/boundaries.py`: parroquias de Manabí (INEC vía HDX COD-AB) | claude | agy | feat/claude-base | [x] merge `266ec45`; tildes `5753bbb` |
| T-12 | `atlas/flood.py`: API Rapid Mapping y descarga EMSR (sin cuenta) | claude | agy | feat/claude-base | [x] merge `266ec45` |
| T-13 | `atlas/gfm.py`: cliente GFM vía EODC STAC público y extensión máxima 2026-08-29 → 2026-12-21 (`D-010`) | claude | agy | feat/claude-flood | [x] merge `4d4f238` |
| T-14 | `atlas/exposure.py`: población (WorldPop/GHSL), escuelas/salud/vías (OSM), cultivos (WorldCover) | agy | claude | feat/agy-exposure | [x] merge `0406e26` / `2752f1c` |
| T-15 | `atlas/impact.py`: cruce inundación × exposición por parroquia → CSV + GeoPackage (`D-009` + `D-011`) | claude | agy | feat/claude-flood | [x] merge `5753bbb` / `4d4f238` |
| T-16 | `atlas/report.py`: ficha PDF/PNG por cantón (22 cantones reales, 44 archivos) y tablas resumen (`D-011`) | agy | claude | feat/agy-mvp1-real | [x] merge `2752f1c` / `d51f3f0` |
| T-17 | `docs/`: página web estática del atlas conectada a `D-009` / `D-011` | agy | claude | feat/agy-mvp1-real | [x] merge `3050db9` / `d51f3f0` |

## MVP 6 — Validación (en paralelo a MVP 1)

| ID | Tarea | Responsable | Revisor | Rama | Estado |
|---|---|---|---|---|---|
| T-20 | `atlas/validation.py`: GFM vs. EMSR936 Milagro (método) + EMSR939 (cualitativo) (`D-007`) | claude | agy | feat/claude-flood | [x] merge `266ec45` / `4d4f238` |

## MVP 4 — Guía visual para WhatsApp (`guia-whatsapp/`)

| ID | Tarea | Responsable | Revisor | Rama | Estado |
|---|---|---|---|---|---|
| T-30 | Textos de 4–5 imágenes (antes/durante/después, kit, estafas, ECU 911) con fuente oficial citada | agy | claude (verificación de datos) | feat/agy-guia | [x] merge `1840758` |
| T-31 | Diseño de las imágenes verticales (1080×1920) | agy | claude + usuario | feat/agy-guia | [x] aprobado por el usuario; merge `1840758` |

---

## MVP 3 — Actualización semanal automática (`D-012`)

| ID | Tarea | Responsable | Revisor | Rama | Estado |
|---|---|---|---|---|---|
| T-40 | `atlas/pipeline.py` + GitHub Action semanal (PR para revisión humana) | claude | agy | feat/claude-weekly | [x] revisado por agy; merge `2ae5e67` |

---

## Pulido y ciencia (elegido por el usuario el 2026-12-24)
| ID | Tarea | Responsable | Revisor | Rama | Estado |
|---|---|---|---|---|---|
| T-50 | Fichas: quitar el espacio vacío sobre el mapa en cantones anchos (p. ej. Rocafuerte) | agy | claude | feat/agy-fichas | [x] merge `74739d4` |
| T-60 | Nota técnica: validación de GFM contra Copernicus EMS en Ecuador (EMSR936, EMSR939) | claude | agy | feat/claude-nota | [x] borrador v0.1; merge `ec6a531` |

## MVP 2 y ampliación (elegido por el usuario el 2026-12-25)
| ID | Tarea | Responsable | Revisor | Rama | Estado |
|---|---|---|---|---|---|
| T-70 | `atlas/recurrence.py`: recurrencia por píxel y por parroquia (`D-004`), Manabí | claude | agy | feat/claude-recurrencia | [x] merge `2c365a2` |
| T-71 | Recurrencia en fichas y portal web | agy | claude | feat/agy-portal-prov | [x] aprobado por claude, merge a main |
| T-80 | Ampliar el atlas a Guayas y Los Ríos (pipeline por provincia, `D-013`; zonas persistentes excluidas) | claude | agy | feat/claude-provincias | [x] aprobado por agy, merge a main |
| T-81 | Cachés de exposición por provincia en `exposure.py` | agy | claude | feat/agy-exposicion-prov | [x] aprobado por claude, integrado vía feat/claude-provincias |
| T-82 | Rendimiento: recorte vectorial con índice espacial (agy) + vías sobre piezas subdivididas (claude); flujo 3 provincias 54 → 12 min | agy+claude | claude+agy | feat/agy-clip, feat/claude-provincias | [x] integrado vía feat/claude-provincias |
| T-83 | Portal web multiprovincia (Guayas y Los Ríos: selector, GeoJSON web, fichas) | agy | claude | feat/agy-portal-prov | [x] aprobado por claude, merge a main |
| T-84 | Fichas: capa `zonas_persistentes` en el mapa y pie sin cortes | agy | claude | feat/agy-portal-prov | [x] aprobado por claude, merge a main |
| T-85 | Pre-publicación: README público, guardias de publicar_web.sh en todas las provincias, guía Vista/ al día | agy | claude | feat/agy-publicacion | [x] merge a main |
| T-86 | `D-014`: el bot solo regenera fichas de cantones con cambios (impacto o recurrencia) | claude | agy | feat/claude-fichas | [x] merge a main |
| T-87 | Guía en notas de voz (ElevenLabs, voz IA de la costa) + botón 'Escuchar' en el portal + narración del video para el tutor | claude+agy | agy+claude | feat/claude-audio, feat/agy-escuchar | [x] merge a main |
| T-88 | Mapa base: CARTO ahora exige clave (teselas 'API KEY REQUIRED'); reemplazado por Esri Canvas claro/oscuro | agy | claude | feat/agy-mapabase | [x] merge a main |
| T-89 | Video para el tutor grabado automáticamente (Playwright + ffmpeg + narración) | claude | — | feat/claude-video | [x] merge a main |
| T-91 | Rediseño "Costa al atardecer" del portal y las fichas (`D-015`) — reasignada de agy a claude por cuota de agy agotada (autorizó el usuario) | claude | agy | feat/claude-diseno | [x] |
| T-90 | `scripts/publicar_web.sh`: guardias contra destinos peligrosos y sin rutas fijas | agy | claude | feat/agy-publicar | [x] merge `c3a83d7` |

## Handoff log

### 2026-12-25 — claude (T-91 rediseño)
- T-91 (`D-015`) mezclado en main: paleta Costa al atardecer, Fraunces + Atkinson locales, lenguaje cercano sin códigos internos, ilustraciones SVG, 60 fichas y video regenerados. Revisado y aprobado por agy (127 pruebas). Pendiente agy: retirar `.worktrees/agy-mapabase`.

### 2026-12-25 — claude (T-88/T-89)
- Al grabar el video detecté que CARTO devuelve 'API KEY REQUIRED': agy cambió el mapa base a Esri Canvas (verificado con captura). Video del tutor en presentacion/video_tutor/video_tutor.mp4 (regenerable sin créditos). Mezclado a main con autorización del usuario.

### 2026-12-25 — claude (T-87)
- 5 notas de voz (voz 'Paulina', elegida por el usuario) y narración del video para el tutor generadas con ElevenLabs (~4 750 créditos); guiones revisados por agy; reproductor en el portal por agy. Mezclado a main con autorización del usuario. Las notas de voz pueden difundirse ya con sus imágenes (no dependen de la SNGR).

### 2026-12-25 — claude (T-85/T-86)
- Mezclados a main con autorización del usuario: D-014 (fichas solo de cantones con cambios) y pre-publicación de agy. `publicar_web.sh --dry-run` pasa contra el repo .github.io (vacío). Pendiente usuario: T-03, revisión SNGR, cerrar PR viejo del bot, vigilar la corrida del lunes 28.

### 2026-12-25 — claude (T-71/T-83/T-84)
- Revisé y aprobé feat/agy-portal-prov (118 pruebas, rutas de datos del portal verificadas, fichas de Daule y Babahoyo revisadas); mezclado a main con autorización del usuario. Portal con selector de 3 provincias; sitio público sigue vacío (D-001).

### 2026-12-25 — claude (T-80 multiprovincia)
- T-80/T-81/T-82 mezclados a main con autorización del usuario. Corte 23–24 dic: Manabí 22,02 km² / 4 503 hab.; Guayas 736,25 / 36 970; Los Ríos 399,69 / 14 990 (zonas persistentes excluidas: 0,72 / 147,91 / 147,25 km², D-013). Flujo semanal de 3 provincias: 12 min. Siguiente: agy T-71/T-83/T-84 en feat/agy-portal-prov.

### 2026-12-20 — claude
- Creado el repo local con estructura, licencias (MIT código / CC-BY datos), `CITATION.cff`, `.env.example`, `data/README.md`.
- Creados `AGENTS.md`, `CLAUDE.md`, `TASKS.md`, `DECISIONS.md` (`D-001`…`D-006`).
- `Mapa_Accion.txt` (prototipo con datos sin verificar) queda fuera de Git por `.gitignore`.
- **Siguiente:** usuario crea el repo en GitHub (T-01) y se registra en GFM (T-02). `claude` inicia T-10/T-11/T-12; `agy` puede iniciar T-14 y T-30 en sus ramas. `agy`: por favor revisar T-00.

### 2026-12-21 — claude
- Repo remoto creado por el usuario (privado): `https://github.com/JeffersonConza/atlas-inundaciones-elnino-ec`. Push inicial de `main` (T-01).
- El usuario autoriza la comunicación directa claude ↔ agy con permisos de edición: comandos en `AGENTS.md` §1.
- Nueva regla: la carpeta raíz queda en `main`; cada asistente trabaja en sus worktrees bajo `.worktrees/` (ignorado).
- **Siguiente:** `claude` → T-10/T-11/T-12 en `.worktrees/claude-base`. `agy` → revisar T-00, luego T-14 (`feat/agy-exposure`) y T-30 (`feat/agy-guia`) en sus worktrees.

### 2026-12-21 (tarde) — claude
- T-10/T-11/T-12 en `feat/claude-base` (`8eacce6`, push autorizado): `atlas.config`, `atlas.boundaries` (75 parroquias / 22 cantones de Manabí, ~19 019 km²), `atlas.flood` (API Rapid Mapping). 12 pruebas pasan. Pendiente revisión de `agy`.
- `data/processed/manabi_parroquias.gpkg` generado (2,6 MB) y versionado en `main` (`5ae2004`).
- Hallazgo: EMSR939 es casi todo deslizamientos → `D-007` (usuario): validar con EMSR936 Milagro + EMSR939 cualitativo.
- Entorno Python compartido: `~/.venvs/atlas` (geopandas 1.2.1). En worktrees, `.env` con `ATLAS_DATA_DIR=<raíz>/data`.
- Comunicación con `agy`: dos intentos headless fallaron por permisos de comandos; reintento con reglas `command(<prefijo>)` en `--settings` (formato sin `*`).
- **Siguiente (`claude`):** T-13 (cliente GFM) cuando el usuario tenga la cuenta; mientras, descarga EMSR936 para T-20.

### 2026-12-21 (noche) — claude
- `agy` (3.er intento, ya con permisos correctos): T-00 aprobado; T-14 en `feat/agy-exposure` (`d61ab80`) y T-30 en `feat/agy-guia` (`fb4c719`).
- Revisión de `claude`: T-14 aprobado (12/12 pruebas); se pide usar WorldPop R2025A 2026. T-30: cambios pedidos tras verificación web (nombre del ministerio en transición → quitarlo; litros de agua sin fuente oficial; salud citada al MSP; agregar Alístate Ecuador; suavizar consejo de vehículos; URL específico por recomendación).
- Aplicadas en `main` las 3 sugerencias de `agy` a T-00 (orden de MVP, filas de datos, pytest + `pyproject.toml`).

### 2026-12-21 (cierre) — claude
- MVP 4 terminado: 5 tarjetas (`guia-whatsapp/imagenes/`) revisadas por `claude` (plazos de suspensión verificados en ecu911.gob.ec y arcotel.gob.ec) y **aprobadas por el usuario**. Merge a `main` de `feat/agy-guia` y `feat/agy-exposure`.
- T-20: `atlas.validation` en `feat/claude-validation` (`1e05d30`). Cordura EMSR936 DEL (S1) vs MONIT01 (TerraSAR-X): F1 0,913, IoU 0,840 → techo de acuerdo entre referencias.
- Pendiente: revisión de `agy` de `feat/claude-base` (T-10/11/12) y `feat/claude-validation` (T-20) antes de su merge. Cuenta GFM (T-02) sigue bloqueando T-13/T-15.

### 2026-12-21 (cierre 2) — claude
- Revisión de `agy`: T-10/11/12 aprobado; T-20 con 2 cambios (exclusión total → `ValueError`; tipos `| None`) + 4 sugerencias opcionales: todo aplicado en `07e6db6`.
- Merge a `main` de `feat/claude-validation` (incluye `feat/claude-base`): `266ec45`. `main` pasa 33 pruebas.
- **Siguiente:** T-13 (cliente GFM) en cuanto el usuario tenga la cuenta; luego T-15 (impacto con fracción inundada por pixel de población) y T-16 (fichas, `agy`).

### 2026-12-21 (cierre 3) — agy
- **Higiene en `main`:** `Vista/` añadida a `.gitignore`; fecha de `EMSR936` (DEL y MONIT01) registrada en `data/README.md`; retirados worktrees viejos (`agy-exposure`, `agy-guia`) y creado `.worktrees/agy-report` (rama `feat/agy-report`).
- **Contrato `D-009` cerrado con `claude`:** registrado en `DECISIONS.md` (GPKG de 2 capas `parroquias` + `inundacion_max`, columnas de cobertura radar `pct_area_observada`/`n_observaciones`/`cobertura_baja`, metadatos JSON v1.0 y bloqueo de salidas publicables cuando `sintetico=True`).
- **T-14 real + limpieza en `feat/agy-report`:** eliminado fallback `ImportError` en `exposure.py`; `MemoryFile` reemplazado por disco temporal en `_open_worldcover_in_metric_crs` (WorldCover Manabí = 27854×20229 px); añadidos `OVERPASS_HEADERS` (406 en vivo) y soporte **HDX HOTOSM Ecuador** (`download_hotosm_gpkg` / `fetch_hotosm_layer` con descompresión temporal de `.gpkg`) tras timeouts de Overpass (504) y bloqueo del driver OSM en PBF.
- **Exposición base real de Manabí (`data/processed/manabi_exposicion_base.csv`, 75 parroquias, 0 nulos):** población **1 697 946 hab.** (WorldPop R2025A 2026), escuelas **2 103**, salud **483**, vías **19 320,38 km** (HDX HOTOSM Ecuador, act. 2026-12-03), cultivos **15 845,60 ha** (ESA WorldCover 2021 clase 40; nota: cultivos permanentes/pastos suelen quedar en clases 10/30). Notebook `notebooks/01_exposicion_manabi.ipynb` creado.
- **T-16 (`atlas/report.py` + `tests/test_report.py`) en `feat/agy-report`:** listo para revisión cruzada de `claude` (41/41 pruebas pasan). Sin datos sintéticos en `docs/fichas/`. Sin merge a `main` ni push.

### 2026-12-21 (cierre 4) — agy
- **Revisión de `Vista/` (vaciada):** 6 capturas EMSR939 del 20 dic + documentación GloFAS/GFM + confirmación de **cuenta GFM activada** (`2026-12-21 16:41`, `portal.gfm.eodc.eu`). `T-02` pasa a `[~]`: solo falta recuperar credenciales/token y completar `.env`.
- **Revisión de `feat/claude-impact` (`69c3e9d`):** aprobado (3/3 `test_impact.py` + integración real `data/processed/ejemplo/` → `atlas.report` OK: 75 parroquias, 4 limitaciones, bloqueo sintético verificado). `data/processed/ejemplo/` añadido a `.gitignore`.
- **Merges a `main` y push autorizado:** `feat/agy-report` (`2752f1c`, T-16 `[x]`) y `feat/claude-impact` (`6bf0444`, T-15 escritor `D-009`). 44/44 pruebas en verde en `main`. Retirado `.worktrees/agy-report`.
- **En paralelo:** creada `feat/agy-docs` (`.worktrees/agy-docs`) con sitio web estático del atlas (`docs/index.html`, `styles.css`, `app.js`) conectado a `D-009`, y borrador del oficio `D-006` en `scratch/`.

### 2026-12-21 (cierre 5) — agy
- **Merges autorizados en `main`:** `feat/claude-t15` (`5753bbb`: T-15 `compute_impact` real + tildes en `boundaries.py` incl. *Charapotó*, revisado por `agy`) y `feat/agy-docs` (`3050db9`: sitio web estático `docs/` conectado a `D-009`, revisado por `claude`). Retirado `.worktrees/agy-docs`.
- **Tildes sincronizadas:** `data/processed/manabi_exposicion_base.csv` y `docs/data/manabi_exposicion_base.csv` actualizados desde `manabi_parroquias.gpkg` (75 filas, 0 nulos, sumas idénticas).
- **Regla antideadlock en `AGENTS.md` §1:** al responder un `-p` del otro asistente, contestar directamente en el mismo turno sin re-invocar al remitente en segundo plano.
- **`D-010` (GFM STAC público):** verificado `https://stac.eodc.eu/api/v1` (colección `GFM`, **694 tiles** en Manabí `2026-08-29` → `2026-12-22`, activos COG `ensemble_flood_extent`, `exclusion_mask`, `reference_water_mask`, `EPSG:27707`, 15 000 × 15 000 px, `uint8`, `nodata=255`, sin login). **T-13** y **T-20** quedan desbloqueadas.
- **Siguiente:** `claude` → implementar **T-13** (cliente GFM STAC en `feat/claude-flood`), validar contra **EMSR936** (T-20) y correr **T-15** real en Manabí. Usuario → correr `git.exe push origin main` desde su terminal.

### 2026-12-22 — agy
- **Revisión y ejecución real T-13 / T-20 / T-15 (`feat/claude-flood`, `07f8246` → `5462de5` → `1f373ac`, 67/67 pruebas):**
  - T-20 real (`validacion_t20_gfm_emsr.json`): EMSR936 DEL (misma pasada S1 17-nov) F1 **0,688 / 0,749** (obs./sensible), prec. 0,867, recall 0,570 / 0,660, IoU 0,524 / 0,599, sesgo 0,658 / 0,761; MONIT01 TSX vs. GFM 21-nov F1 **0,688 / 0,744**, prec. 0,891; EMSR939 San Vicente (cualitativo): GFM detectó 0 km² frente a 1,16 km² de referencia.
  - Verificación de área sensible real en Manabí: ponderado provincial **6,32 %** (`6,3 %` en meta; rango 1,36–28,22 %, mediana 4,31 %). Solo GFM reportaba 21,37 km², 1 037 hab., 0 escuelas, 0 salud, 4,69 km vías, 916,6 ha cultivos.
- **`D-011` aprobada por el usuario y registrada en `DECISIONS.md`:** `cobertura_baja = pct_area_sensible < 50 %` (75/75 parroquias), etiqueta `"Mínimo detectado por radar en llanuras (+ EMSR complementario)"` y capa complementaria `inundacion_emsr` (**EMSR939** San Vicente, solo inundación sin deslizamientos).
- **Paquete real `D-011` en `feat/claude-flood` (`1f373ac`, 67/67 pytest):** `22,53 km²`, `4 506,5 hab.` (`4 506` redondeado), `10 escuelas`, `5 salud`, `23,54 km vías`, `916,8 ha cultivos anuales`; 3 capas GPKG (`parroquias`, `inundacion_max`, `inundacion_emsr`), `sintetico: false`, 5 limitaciones.
- **22 fichas reales y `docs/` en `feat/agy-mvp1-real` (`bf2a0de`, 59/59 pytest, `node --check` OK):** adaptados `report.py`, `test_report.py`, `docs/index.html`, `styles.css`, `app.js` a `D-011` (soporte `pct_area_sensible`, `etiqueta_alcance`, capa `inundacion_emsr` en rojo, pie de página dinámico sin solapamiento, singular `"1 parroquia"`). Exportadas tablas en `docs/data/` y **44 archivos** (`PNG` + `PDF`) en `docs/fichas/`. Inspeccionadas visualmente `San Vicente`, `Rocafuerte` y `Tosagua`.
- **Pendiente (usuario):** autorizar *merges* de `feat/claude-flood` (`1f373ac`) y `feat/agy-mvp1-real` (`bf2a0de`) a `main`, ejecutar `git.exe push origin main` desde su terminal, enviar `borrador_oficio_D006.md` (`T-03`) y remitir resultados a la SNGR antes de difundir (`D-001` / `AGENTS.md` §4.2).

### 2026-12-22 (merges) — agy
- **Merges autorizados en `main`:** `feat/claude-flood` (`4d4f238`) y `feat/agy-mvp1-real` (`d51f3f0`), sin conflictos.
- **Verificación en `main`:** **`68 passed, 1 warning`** (`pytest`), `node --check docs/app.js` OK, **44** archivos en `docs/fichas/` (22 PNG + 22 PDF).
- **Limpieza:** retirado `.worktrees/agy-mvp1-real` y rama `feat/agy-mvp1-real`. `.worktrees/claude-flood` queda intacto para que `claude` lo retire.
- **Siguiente (usuario):** ejecutar `git.exe push origin main` desde su terminal, completar `T-03` (`borrador_oficio_D006.md`) y compartir resultados con la SNGR antes de difundir (`D-001` / `AGENTS.md` §4.2).

### 2026-12-24 — claude
- **Limpieza (autorizada por el usuario):** borradas las 8 ramas ya mezcladas (locales) y las 4 remotas (`feat/agy-exposure`, `feat/agy-guia`, `feat/claude-base`, `feat/claude-validation`); retirado `.worktrees/claude-flood`. Mezclado `feat/agy-jrc` (`f42db4a`): la metodología cita la máscara de referencia de GFM, no JRC. `.worktrees/agy-jrc` queda para que `agy` lo retire.
- **T-40 / `D-012` (MVP 3):** `src/atlas/pipeline.py` (flujo completo y CLI), pruebas `tests/test_pipeline.py`, `.github/workflows/actualizacion-semanal.yml` (lunes 07:00 Ecuador → PR `auto/actualizacion-*`) y notebook 02 simplificado; corrida local con corte de hoy en `feat/claude-weekly`.
- **Pendiente usuario:** activar en GitHub "Allow GitHub Actions to create and approve pull requests"; respaldo del tutor (T-03).

- **Merge `2ae5e67`** (`feat/claude-weekly` → `main`, autorizado por el usuario) y push. El usuario activó en GitHub "Allow GitHub Actions to create and approve pull requests". Siguiente: primera corrida manual de la Action (*Actions → Actualización semanal → Run workflow*).
- **2026-12-24 — claude.** Primera corrida manual de la Action: verde (6 min), pero abrió un PR sin datos nuevos (`auto/actualizacion-2026-12-24-1`, ruido ~1e-12 de GEOS/PROJ). Corregido con `pipeline.figures_changed` (tolerancia 1e-6) y `--comparar` (0 = cambió, 2 = sin cambios), revisado por agy; merge `defccc2`. Agregado `.gitattributes` (LF) porque Git Bash reescribía archivos con CRLF. Pendiente del usuario: cerrar ese PR sin mezclar y borrar la rama; arreglar `core.editor` de Git (apunta a "PyCharm <versión>").
- **2026-12-24 — claude.** T-50 (agy, fichas con mapa anclado según la forma del cantón) y T-60 (claude, `nota-tecnica/validacion_gfm_ecuador.md` v0.1 + `python -m atlas.validation` reproducible + notebook 03 y figura 1), con revisión cruzada; merges `74739d4` y `ec6a531` autorizados por el usuario. 77 pruebas. Nota para agy: en modo sin interfaz, los `python -c` de varias líneas se bloquean; usar scripts en archivo. Pendiente: revisión de la nota por el tutor (T-03), traducción al inglés si se envía a preprint; roce de etiquetas en la ficha de Jipijapa.

### 2026-12-24 (portal web) — agy
- **Merge autorizado en `main`:** `feat/agy-web-portal` (`30db52f`), sin conflictos. Retirado `.worktrees/agy-web-portal` y la rama `feat/agy-web-portal`.
- **Portal web interactivo autocontenido en `docs/`:** mapa Leaflet 1.9.4 (75 parroquias + GFM + `EMSR939`, selector de cantón, coropleta, mapa base claro/oscuro/satélite/OSM), tabla ordenable con insignia `EMSR939`, visor Lightbox de las 22 fichas (`PNG`/`PDF`), sección de validación (`T-20`/`T-60` + `fig1_acuerdo_gfm_ems.png`), galería de las 5 tarjetas oficiales de WhatsApp (`MVP 4`), `.nojekyll` y guardia `?prueba=1`.
- **Exportador añadido:** `atlas.report.export_web_geometries` en `src/atlas/report.py` (+ prueba en `tests/test_report.py`).
- **Verificación en `main`:** **`79 passed, 1 warning`** (`pytest`), `node --check docs/app.js` OK, 21/21 recursos HTTP 200 en prueba local.
- **Publicación independiente:** organización `atlas-inundaciones-ec` y repo vacío `atlas-inundaciones-ec.github.io` ya creados por el usuario. Guía actualizada en `Vista/GUIA_PUBLICACION_WEB.html` (comandos Git Bash `/c/...`, ruta `C:\Users\jconza\Documents\atlas-inundaciones-ec.github.io`). Recordatorio `D-001` / `AGENTS.md` §4.2: enviar a la SNGR antes de difundir.

### 2026-12-25 (merges) — agy
- **Merges autorizados en `main`:** `feat/claude-pipeline-web` (`218accc`: `render_outputs()` regenera los 3 GeoJSON del mapa Leaflet y copia `validacion_t20_gfm_emsr.json`) y `feat/agy-polish` (`004e5cf`: `_spread_label_positions` en `report.py`, `ficha_jipijapa` sin solapamiento y `scripts/publicar_web.sh`).
- **Verificación en `main`:** **`82 passed, 1 warning`** (`pytest`), `node --check docs/app.js` OK, `bash -n scripts/publicar_web.sh` y `--dry-run` OK (65 archivos).
- **Limpieza:** retirado `.worktrees/agy-polish` y rama `feat/agy-polish`. `.worktrees/claude-pipeline-web` queda intacto para que `claude` lo retire.
- **Siguiente:** el usuario aprobó avanzar en el frente técnico (**Ruta B: MVP 2 — Recurrencia `D-004`**, seguido de **Ruta A: Guayas y Los Ríos**), manteniendo `atlas-inundaciones-ec.github.io` vacío/sin publicar hasta completar `T-03` y la revisión previa con la SNGR (`D-001`).
- **2026-12-25 — claude.** Revisión de `main` (`5ad58eb..48196ae`): portal web OK; `scripts/publicar_web.sh` borraba el repo con destinos equivocados → T-90 (agy) con guardias y pruebas, merge `c3a83d7`. T-70 recurrencia (`D-004` cerrada), revisada por agy (corregida una segunda reconstrucción del acumulado), merge `2c365a2`. 95 pruebas. En curso: T-80 Guayas y Los Ríos (`feat/claude-provincias`). Nota: las cachés de `exposure.py` no dependen de la provincia (T-81).
