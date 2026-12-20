# DECISIONS.md — Registro de decisiones

Formato: contexto → decisión → consecuencias. Estado: ABIERTA / CERRADA.

### `D-001` — Repositorio privado hasta validar; aviso de no oficialidad
- **Estado:** CERRADA (usuario, 2026-12-20)
- **Decisión:** el repositorio se crea **privado** y se hace público cuando la ficha de Manabí esté validada contra EMSR939. Todo producto lleva el aviso "Estimación satelital independiente, no es cifra oficial" y se envía a la SNGR antes de difundirse.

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
