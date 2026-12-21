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
- **Estado:** ABIERTA (se cierra al implementar MVP 2)
- **Propuesta:** recurrencia por píxel = **pasadas con inundación / pasadas observadas**, excluyendo píxeles no observados o en la máscara de exclusión de GFM. Contar solo pasadas inundadas sesgaría hacia las zonas con más cobertura del satélite.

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
