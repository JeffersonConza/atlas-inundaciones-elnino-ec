# DECISIONS.md — Registro de decisiones

Formato: contexto → decisión → consecuencias. Estado: ABIERTA / CERRADA.

### `D-001` — Repositorio privado hasta validar; aviso de no oficialidad
- **Estado:** CERRADA (usuario, 2026-12-20; referencia de validación actualizada por `D-007`)
- **Decisión:** el repositorio se crea **privado** y se hace público cuando la ficha de Manabí esté validada (ver `D-007`). Todo producto lleva el aviso "Estimación satelital independiente, no es cifra oficial" y se envía a la SNGR antes de difundirse.

### `D-002` — Alcance del MVP 1: piloto Manabí
- **Estado:** CERRADA (usuario, 2026-12-20)
- **Decisión:** primer MVP solo en **Manabí**, periodo **2026-08-29** (inicio de la alerta por El Niño) hasta la fecha de corte de cada versión. Unidad de análisis: **parroquia**. Referencia de validación: Copernicus EMS **EMSR939** (Manabí, dic 2026).
- **Consecuencias:** Santa Elena y el resto de la Costa se evalúan después de validar Manabí.

### `D-003` — Fuente principal de inundación: Copernicus GFM
- **Estado:** CERRADA (propuesta `claude`, aprobada por el usuario 2026-12-20)
- **Contexto:** GFM ya procesa automáticamente toda imagen Sentinel-1; recalcular la detección duplicaría trabajo profesional.
- **Decisión:** usar las extensiones de inundación de **GFM** como insumo. El método UN-SPIDER en Google Earth Engine se usa solo como referencia en la nota de validación (MVP 6).

### `D-004` — Definición de recurrencia
- **Estado:** CERRADA (2026-12-25, T-70, `atlas/recurrence.py`)
- **Propuesta:** recurrencia por píxel = **pasadas con inundación / pasadas observadas**, excluyendo píxeles no observados o en la máscara de exclusión de GFM. Contar solo pasadas inundadas sesgaría hacia las zonas con más cobertura del satélite.
- **Implementación:** recurrencia = `flood_days / sens_days` (días con inundación / días en que GFM podía detectar agua), sin dato si `sens_days < 10`. Clases: **ocasional** (1 día), **recurrente** (≥ 2 días y < 50 % de las pasadas sensibles), **persistente** (≥ 50 %; se reporta aparte porque puede incluir agua estacional o acuicultura fuera de la máscara de referencia). Por parroquia: km² por clase (polígonos en `EPSG:32717`), recurrencia media de los píxeles inundados, días máximos y población en zona recurrente o persistente (WorldPop, fracción de píxel). Solo GFM: las delineaciones EMSR son de una sola fecha y no aportan recurrencia. Es relativa al periodo analizado; no es frecuencia histórica ni periodo de retorno.

### `D-005` — Sistemas de referencia
- **Estado:** CERRADA
- **Decisión:** almacenamiento en `EPSG:4326`; áreas y longitudes en `EPSG:32717` (UTM 17S).

### `D-006` — Respaldo institucional
- **Estado:** CERRADA (usuario, 2026-12-20)
- **Decisión:** la entrega a GAD Manabí, SNGR y CIIFEN se hace con el respaldo del tutor/coautores del paper de eventos extremos, mediante oficio institucional.

### `D-007` — Referencia de validación: EMSR936 (método) + EMSR939 (chequeo cualitativo)
- **Estado:** CERRADA (usuario, 2026-12-21; reemplaza la referencia única EMSR939 de `D-001`/`D-002`)
- **Contexto (`claude`, T-12):** EMSR939 cubre solo ~50 km² de San Vicente y su capa `observedEventA` (DEL, PlanetScope 2026-12-08) tiene **380 polígonos de deslizamiento (4,71 km²)** y solo **3 de inundación (1,16 km²)**, de una crecida súbita urbana; el monitoreo 2 se canceló por nubes. No sirve para validar inundación por radar (Sentinel-1/GFM). EMSR936 (Milagro, Guayas; crecida fluvial de nov 2026) tiene 2 delineaciones (DEL y DEL_MONIT01).
- **Decisión:** validar el método GFM contra **EMSR936 (Milagro)**; usar los polígonos de inundación de **EMSR939** solo como chequeo cualitativo en Manabí. El piloto del atlas sigue siendo Manabí (`D-002`).

### `D-008` — Consejos sin fuente oficial específica en la guía (T-30)
- **Estado:** CERRADA (usuario, 2026-12-21)
- **Contexto:** tras la verificación cruzada, 4 consejos quedaron `[SIN FUENTE]` (sin página oficial específica de SNGR/MSP/ECU 911).
- **Decisión:** se **mantienen** como consejo general de seguridad (excepción explícita a `AGENTS.md` §4.4): (1) vehículo rodeado de agua → abandonarlo y buscar un lugar alto si es seguro; (2) no encender aparatos eléctricos mojados sin revisión técnica y hervir el agua antes de beber; (3) desconfiar de colectas en cuentas personales y donar solo por SNGR, municipios/gobernaciones o Cruz Roja. Se **eliminan** "abrelatas manual" y "silbato" de la mochila.
- **Consecuencias:** en `textos.md` esos 3 puntos se marcan como "recomendación general (decisión del usuario, `D-008`)" en lugar de `[SIN FUENTE]`.

### `D-009` — Contrato de salida `atlas.impact` (T-15) → `atlas.report` (T-16)
- **Estado:** CERRADA (acuerdo `agy` + `claude`, 2026-12-21)
- **Contexto:** avanzar T-15 y T-16 en paralelo sin colisión ni esperar a las credenciales de GFM (T-02).
- **Decisión:**
  - **Archivos en `data/processed/`:**
    - `manabi_impacto_parroquias.csv` (UTF-8, punto decimal, sin índice, sin geometría).
    - `manabi_impacto_parroquias.gpkg` en `EPSG:4326` con **dos capas**: `parroquias` (75 polígonos con métricas) e `inundacion_max` (extensión inundada máxima disuelta y recortada a Manabí).
    - `manabi_impacto_meta.json`.
  - **Columnas de `parroquias` (siempre las 75 filas, incluso si inundación = 0):**
    - Base (`manabi_parroquias.gpkg`): `parroquia_codigo`, `parroquia`, `canton_codigo`, `canton`, `provincia_codigo`, `provincia`, `area_km2` (float).
    - Inundación y cobertura: `area_inundada_km2` (float; unión acumulada GFM entre `fecha_inicio` y `fecha_corte`, excluyendo agua permanente JRC), `pct_inundada` (float 0–100), `pct_area_observada` (float 0–100, descontando máscara de exclusión GFM), `n_observaciones` (int, pasadas Sentinel-1), `cobertura_baja` (bool: `True` si `pct_area_observada < 50`).
    - Población (float sin redondear; fracción inundada por píxel WorldPop; `report.py` redondea al presentar): `poblacion_total`, `poblacion_expuesta`, `pct_poblacion_expuesta`.
    - Infraestructura OSM: `escuelas_total` (int), `escuelas_expuestas` (int), `salud_total` (int), `salud_expuestos` (int), `vias_total_km` (float), `vias_expuestas_km` (float, en `EPSG:32717`). Escuelas/salud: intersección sin buffer, conteo único.
    - Cultivos (ESA WorldCover clase 40): `cultivos_total_ha` (float), `cultivos_expuestos_ha` (float).
    - Todos los `pct_*` van de 0 a 100 y valen `NaN` cuando el total es 0 (en la ficha se muestran como `"—"`).
  - **Esquema de `manabi_impacto_meta.json`:** `version_esquema` (`"1.0"`), `generado_el` (ISO datetime), `crs` (`"EPSG:4326"`), `provincia`, `fecha_inicio` (`YYYY-MM-DD`), `fecha_corte` (`YYYY-MM-DD`), `fuente_inundacion` (`"Copernicus GFM"`), `n_escenas` (int), `fuentes_exposicion` (objeto: `{"poblacion": "...", "osm": "...", "cultivos": "..."}`), `nota_validacion` (opcional, resumen T-20), `aviso` (`config.DISCLAIMER`), `limitaciones` (lista de 4 ítems: las 3 de `AGENTS.md` §4.3 + exclusión de cultivos permanentes/pastos por usar WorldCover clase 40), `sintetico` (bool opcional, por defecto `false`).
  - **Regla de seguridad para datos sintéticos:** mientras no exista GFM, las pruebas usan un ejemplo en `data/processed/ejemplo/manabi_impacto_*` con `"sintetico": true`; `report.py` se niega a generar fichas publicables si `sintetico` es `true` (solo permite modo borrador explícito con marca de agua `"DATOS DE PRUEBA"`).
- **Consecuencias:** `claude` puede implementar T-15 y `agy` puede implementar T-16 en paralelo contra el mismo esquema.

### `D-010` — Acceso a Copernicus GFM vía EODC STAC API público
- **Estado:** CERRADA (`agy`, verificado en vivo 2026-12-21)
- **Contexto:** el registro en `portal.gfm.eodc.eu` ya está activo (T-02), pero los tokens de la API REST `api.gfm.eodc.eu/v2` caducan cada ~5 h. Al probar el catálogo STAC público de EODC (`https://stac.eodc.eu/api/v1`, colección `GFM`), se confirmó acceso libre sin credenciales ni tokens.
- **Decisión:** usar **EODC STAC API público** (`https://stac.eodc.eu/api/v1`, colección `GFM`) como fuente principal en `atlas.flood` (T-13), leyendo los GeoTIFF COG directamente con `rasterio`.
  - **Verificación en Manabí (`2026-08-29` → `2026-12-22`):** **694 tiles** encontrados (más reciente `2026-12-21 23:36 UTC`).
  - **Activos COG verificados:** `ensemble_flood_extent`, `exclusion_mask`, `reference_water_mask` (Equi7Grid SA020M `EPSG:27707`, 15 000 × 15 000 px, `uint8`, `nodata=255`).
  - **Respaldo opcional:** `.env` con credenciales de `portal.gfm.eodc.eu` queda solo como respaldo para la API REST `api.gfm.eodc.eu/v2` o alertas por correo en el portal.
- **Consecuencias:** T-13, T-20 (validación real GFM vs. `EMSR936`) y MVP 1 quedan desbloqueados y son 100 % reproducibles sin cuentas ni tokens temporales.

### `D-011` — Criterio de cobertura sensible, alcance "mínimo en llanuras" y capa complementaria EMSR
- **Estado:** CERRADA (usuario, 2026-12-22)
- **Contexto:** al ejecutar T-13, T-20 y T-15 reales en Manabí (`2026-08-29` → `2026-12-21`, 47 fechas), `obs_days > 0` cubre el 95,5–100 % de cada parroquia (`0/75` en cobertura baja), pero el área donde GFM realmente puede detectar agua fuera de su máscara de exclusión (`sens_days > 0`) es solo el **6,32 % de Manabí** (1,36–28,22 % por parroquia, mediana 4,31 %; `75/75` bajo el umbral del 50 %). En T-20, GFM frente a `EMSR936` (Milagro) obtiene precisión 0,87–0,89 y F1 0,69/0,75 (subestima 25–35 %), mientras en `EMSR939` (San Vicente, crecida súbita urbana del 8-dic) GFM detecta 0 km² frente a 1,16 km² de referencia (~3 470 hab. y 10 escuelas).
- **Decisión:**
  1. **`cobertura_baja` según área sensible:** marcar `cobertura_baja = True` cuando `pct_area_sensible < 50 %` (en lugar de `pct_area_observada < 50 %`). Conservar ambas columnas (`pct_area_observada` y `pct_area_sensible`) en los datos de salida.
  2. **Etiquetado explícito de alcance:** presentar los indicadores agregados como **"Mínimo detectado por radar en llanuras (+ EMSR complementario)"**, evitando sugerir cobertura total o contradecir cifras oficiales de la SNGR (`AGENTS.md` §4.2).
  3. **Capa complementaria EMSR:** cuando exista una delineación oficial de Copernicus EMS Rapid Mapping dentro de Manabí (p. ej. polígonos de inundación de **`EMSR939` San Vicente**, excluyendo deslizamientos), integrarla como capa complementaria junto a GFM (columna `fuente` / capa `inundacion_emsr` en el `.gpkg` e incorporada a las métricas de impacto de las parroquias afectadas, dejando trazabilidad explícita en `manabi_impacto_meta.json`).
- **Consecuencias:** se actualizan `impact.py` / paquete `D-009` real (`claude`, `feat/claude-flood`) y `report.py` / `docs/` (`agy`, `feat/agy-mvp1-real`) antes de generar las 22 fichas cantonales definitivas.

### `D-012` — Actualización semanal automática (MVP 3) con revisión humana
- **Estado:** CERRADA (usuario, 2026-12-24)
- **Contexto:** con GFM público (`D-010`) el atlas se rehace sin credenciales en ~10 min; ERFEN prevé el pico de lluvias en febrero–marzo de 2027.
- **Decisión:**
  1. `src/atlas/pipeline.py` concentra el flujo GFM + EMSR complementario → paquete `D-009`/`D-011` → `docs/data` + 22 fichas (`python -m atlas.pipeline`). La lista de EMSR complementarios vive en `pipeline.EMSR_COMPLEMENTARIOS`.
  2. GitHub Action `.github/workflows/actualizacion-semanal.yml`: lunes 12:00 UTC (07:00 Ecuador) y manual (`workflow_dispatch`). Corre pruebas, rehace el atlas y abre un PR en una rama `auto/actualizacion-AAAA-MM-DD`.
  3. **Nada se publica solo:** el PR lo revisa el usuario (fichas y cifras) y lo mezcla manualmente; la difusión sigue `AGENTS.md` §4 (aviso, sin contradecir a la SNGR, envío previo a la SNGR).
- **Consecuencias:** las ramas `auto/*` son las únicas creadas por un bot. Requiere activar en GitHub *Settings → Actions → General → "Allow GitHub Actions to create and approve pull requests"*. Usa minutos de Actions del repo privado (~15 min/semana).

### `D-013` — Atlas multiprovincia: Guayas y Los Ríos
- **Estado:** EN CURSO (T-80, elegido por el usuario el 2026-12-25)
- **Decisión:** el mismo método de Manabí (`D-009`, `D-011`, `D-004`) se aplica por provincia, con el registro `config.PROVINCIAS` (`manabi` EC13, `guayas` EC09, `los_rios` EC12). Cada provincia se procesa por separado (memoria acotada) y sus archivos llevan su clave como prefijo (`guayas_impacto_parroquias.csv`…). Manabí conserva sus nombres y rutas actuales.
- **EMSR complementario:** Guayas suma los polígonos de inundación de EMSR936 (Milagro: delineación Sentinel-1 del 17-nov y monitoreo TerraSAR-X del 18-nov); Los Ríos no tiene activación EMS por ahora.
- **Exposición:** misma receta de `notebooks/01_exposicion_manabi` (`pipeline.build_baseline`), con cachés por provincia (`cache_tag`, T-81) y una verificación que aborta si más del 10 % de las parroquias queda sin población.
- **Arrozales (decisión del usuario, 2026-12-25):** con datos al 23–24 de diciembre, GFM marcaba 876 km² en Guayas y 543 km² en Los Ríos (Manabí 23 km²), sobre todo en *humedal herbáceo* y *cultivos* de WorldCover: probablemente arrozales inundados por riego para la siembra de diciembre. **Se excluyen del impacto las zonas persistentes** (agua en ≥50 % de las pasadas sensibles, clase 3 de `D-004`; `pipeline.split_persistent`) en todas las provincias; se guardan aparte en la capa `zonas_persistentes` del `.gpkg`, con `zonas_persistentes_excluidas_km2` en el meta y una limitación nueva (`impact.LIMITACION_PERSISTENTE`) que advierte que en zonas arroceras parte del área restante aún puede ser riego.
- **Etiqueta de alcance:** "(+ EMSR complementario)" solo cuando la provincia tiene EMSR; Los Ríos usa "Mínimo detectado por radar en llanuras".
- **GFM sin máscara:** los ítems sin `exclusion_mask` (7 de 715) se descartan con aviso (`gfm._read_item`).
- **Web y fichas:** salidas en `docs/data/<prov>/` y `docs/fichas/<prov>/`; el portal multiprovincia es T-83 (agy).

### `D-014` — El bot solo regenera las fichas de los cantones cuyas cifras cambiaron
- **Estado:** CERRADA (usuario, 2026-12-25)
- **Decisión:** la actualización semanal pasa `--anterior` con los CSV previos; `pipeline.changed_cantons` compara por parroquia con la misma tolerancia que `figures_changed` y solo se regeneran las fichas de esos cantones. Sin CSV previo o si cambian columnas o parroquias, se regeneran todas. `--todas-las-fichas` fuerza la regeneración completa (usarlo tras cambiar el diseño, las limitaciones o la nota de validación).
- **Recurrencia:** también cuentan las cifras de recurrencia que muestra la ficha (`area_recurrente_km2`, `area_persistente_km2`, `poblacion_zona_recurrente`; `pipeline.RECURRENCE_CARD_COLUMNS`), tanto para abrir el PR como para elegir fichas. No cuenta `recurrencia_media_pct`, que cambia con cada pasada nueva aunque nada se inunde (observación de agy).
- **Por qué:** cada ficha lleva fecha y hora de generación, así que regenerarlas todas reescribía ~50 MB de PNG/PDF por actualización; en un invierno el repositorio privado pasaría de 1 GB.
- **Consecuencias:** la ficha de un cantón sin cambios conserva el corte de su última actualización de cifras; el corte vigente de la provincia está en la web y en `<prov>_impacto_meta.json`.

### `D-015` — Identidad visual "Costa al atardecer" y lenguaje cercano
- **Estado:** CERRADA (usuario, 2026-12-25)
- **Decisión:** el portal y las fichas dejan la paleta gris azulada genérica por una paleta cálida de la Costa: fondo arena `#FBF6EC`, tinta `#2A2320`, encabezado océano `#123F4A`, acento terracota `#A8432B`, verde manglar `#3F6B4E`, avisos mango `#FCEBC0`/`#6E4206` (tema oscuro "noche de playa": fondo `#1C1815`, superficie `#26211D`, texto `#F3EADB`, acento coral `#E8937A`). Todos los pares de texto superan contraste 4,5:1. Tipografías libres (OFL) alojadas en el repositorio: **Fraunces** (títulos) y **Atkinson Hyperlegible** (texto, pensada para baja visión). Ilustraciones dibujadas en SVG (olas, manglar, lluvia), sin fotos de banco.
- **Lenguaje:** el texto público no muestra códigos internos (`T-xx`, `D-0xx`, `MVP n`); los títulos se escriben como se le explicaría a un vecino. El aviso "Estimación satelital independiente, no es cifra oficial." y las limitaciones se mantienen intactos.
- **Firma:** "Proyecto estudiantil independiente", sin nombres ni universidad hasta el respaldo del tutor (`T-03`).
- **Datos:** los colores de datos siguen siendo semánticos (agua = azul, persistente = oliva, EMSR = rojo), armonizados con la paleta.
