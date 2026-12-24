# Validación del producto Copernicus GFM frente a delineaciones de Copernicus EMS durante El Niño 2026–27 en la costa ecuatoriana

**Nota técnica · borrador v0.1 · 24 de diciembre de 2026**
Jefferson A. Conza (Yachay Tech University) · *[coautores y tutor por confirmar, `D-006`]*

> *Estimación satelital independiente, no es cifra oficial.* Las cifras oficiales de la emergencia corresponden a la Secretaría Nacional de Gestión de Riesgos (SNGR). Este documento evalúa un método; no informa daños.

---

## Resumen

Evaluamos la extensión de inundación del Global Flood Monitoring (GFM) de Copernicus, derivada automáticamente de Sentinel-1, frente a dos delineaciones de Copernicus Emergency Management Service (EMS) Rapid Mapping activadas por El Niño 2026–27 en Ecuador. En Milagro (Guayas, EMSR936), comparando con la delineación EMS hecha sobre **la misma pasada Sentinel-1** (17-nov-2026), GFM alcanza una **precisión de 0,87**, una **exhaustividad de 0,57**, **F1 = 0,69** e **IoU = 0,52**, con un sesgo de área de 0,66: subestima la inundación en torno a un tercio, pero casi todo lo que marca es agua real. Frente a una delineación independiente TerraSAR-X (18-nov), los valores son prácticamente iguales (F1 = 0,69). Al restringir la evaluación al área donde GFM puede detectar agua (fuera de su máscara de exclusión), F1 sube a 0,75. Un tercio del área omitida en Milagro (32 %) cae dentro de esa máscara. En San Vicente (Manabí, EMSR939), una crecida súbita urbana delineada con PlanetScope (8-dic) **no fue detectada** por GFM en ninguna pasada del 1 al 15 de diciembre; el 60 % del área inundada de referencia está en zona excluida por GFM. Concluimos que GFM sirve como **estimación mínima y confiable** de inundación en llanuras agrícolas, pero no capta crecidas súbitas ni inundación urbana, lo que debe declararse en todo producto derivado.

## 1. Introducción

El Niño 2026–27 provocó lluvias intensas en la costa ecuatoriana desde finales de agosto de 2026, con emergencia nacional declarada el 13 de diciembre. Los mapas de inundación por satélite permiten dimensionar el impacto donde no hay observación en terreno, pero su calidad varía con el tipo de inundación y de paisaje.

GFM produce, de forma automática y global, la extensión de inundación de cada escena Sentinel-1 poco después de su adquisición (Copernicus GloFAS, s. f.). Sus productos son de acceso libre a través del catálogo STAC de EODC. Existen también métodos abiertos de umbral sobre Sentinel-1 que cualquiera puede aplicar, como la práctica recomendada de UN-SPIDER en Google Earth Engine (UN-SPIDER, s. f.); GFM tiene la ventaja de ser operativo y continuo. Rapid Mapping de Copernicus EMS, en cambio, entrega delineaciones bajo activación, con revisión de analistas y fuentes de mayor resolución. Usamos las segundas como referencia para cuantificar el desempeño de las primeras en Ecuador, con un objetivo práctico: decidir cómo presentar el *Atlas de inundaciones El Niño 2026–27* por parroquia, piloto en Manabí, que usa GFM como fuente principal.

## 2. Datos

| Conjunto | Uso | Detalle |
|---|---|---|
| Copernicus GFM, `ensemble_flood_extent` | Predicción | Sentinel-1 IW, 20 m, Equi7Grid SA020M (EPSG:27707). Consenso de tres algoritmos independientes. Acceso: `https://stac.eodc.eu/api/v1`, colección `GFM` (sin credenciales). |
| GFM `exclusion_mask` | Área sensible | Píxeles donde el método no puede detectar agua (p. ej. relieve alto sobre el drenaje, sombra o escorzo del radar, vegetación densa, zonas urbanas). |
| EMSR936 AOI01 DEL `PRODUCT` v1 | Referencia principal | Milagro (Guayas). Delineación con Sentinel-1 del 17-nov-2026 ~11:00 UTC, **la misma pasada** usada por GFM. |
| EMSR936 AOI01 DEL `MONIT01` v1 | Referencia independiente | TerraSAR-X del 18-nov-2026 23:33 UTC. |
| EMSR939 AOI01 DEL `PRODUCT` v1 | Chequeo cualitativo | San Vicente (Manabí). PlanetScope del 8-dic-2026. Se usan solo los polígonos de inundación (`5-Flood`); la activación es mayormente de deslizamientos. |

## 3. Métodos

1. **Área de evaluación.** AOI de la delineación EMS menos sus zonas *no analizadas*, intersectada con la huella GFM que tiene dato válido en la pasada evaluada. La llamamos **área observada**. El **área sensible** excluye además la máscara de exclusión de GFM.
2. **Selección de pasadas.** Para EMSR936 `PRODUCT` se usa la pasada GFM de la misma hora (2026-11-17T11). Para `MONIT01` se evalúan todas las pasadas GFM del 18 al 22 de noviembre con al menos 50 % de cobertura del AOI; solo la del 21-nov-2026 23 UTC la cumple. Para EMSR939 se usa la extensión máxima de las 5 fechas GFM del 1 al 15 de diciembre.
3. **Métricas por área** (no por píxel), calculadas en UTM 17S (EPSG:32717): precisión = acierto / área GFM; exhaustividad = acierto / área EMS; F1; IoU; y sesgo = área GFM / área EMS (< 1 subestima).
4. **Reproducibilidad.** Todo el cálculo está en `atlas.validation.run_t20` (`python -m atlas.validation`) y en `notebooks/03_validacion_gfm_emsr.ipynb`. Una segunda ejecución independiente reprodujo las métricas publicadas sin diferencias.

## 4. Resultados

### 4.1 Milagro (EMSR936)

| Referencia | Pasada GFM | Área | Precisión | Exhaustividad | F1 | IoU | Sesgo |
|---|---|---|---|---|---|---|---|
| DEL, Sentinel-1 17-nov (misma pasada) | 17-nov 11 UTC | observada | 0,867 | 0,570 | 0,688 | 0,524 | 0,658 |
| | | sensible | 0,867 | 0,660 | 0,749 | 0,599 | 0,761 |
| MONIT01, TerraSAR-X 18-nov | 21-nov 23 UTC | observada | 0,891 | 0,560 | 0,688 | 0,524 | 0,628 |
| | | sensible | 0,891 | 0,639 | 0,744 | 0,593 | 0,717 |

En el área observada de la delineación del 17-nov (188 km²), EMS marca 28,1 km² inundados y GFM 18,5 km², con 16,0 km² en común. La **omisión (12,1 km²) supera ampliamente a la comisión (2,5 km²)**. De la omisión, 3,8 km² (32 %) están dentro de la máscara de exclusión de GFM, es decir, donde el método no intenta detectar agua; el resto (8,3 km²) es omisión dentro del área sensible. Las métricas frente a TerraSAR-X son casi idénticas, lo que indica que el resultado no depende de que referencia y predicción compartan imagen (Figura 1a).

### 4.2 San Vicente (EMSR939)

La referencia marca 1,16 km² de inundación en el casco urbano de San Vicente. GFM no detecta inundación en ninguna de las 5 fechas con pasada (F1 = 0). El **60 %** del área inundada de referencia cae en zona excluida por GFM, y el resto corresponde a una crecida súbita que probablemente ya había drenado cuando pasó Sentinel-1 (Figura 1b).

![Figura 1](figuras/fig1_acuerdo_gfm_ems.png)

**Figura 1.** Acuerdo espacial entre GFM y Copernicus EMS. Azul: inundación en ambos; naranja: solo GFM (comisión); magenta: solo EMS (omisión); gris: excluido por GFM; rayado: no analizado por EMS. a) Milagro, misma pasada Sentinel-1. b) San Vicente, máximo GFM del 1 al 15 de diciembre frente a PlanetScope del 8-dic.

## 5. Discusión

- **GFM es conservador.** Su alta precisión (0,87–0,89) y su sesgo menor a 1 lo convierten en una **cota inferior** fiable de la inundación en llanuras agrícolas, el paisaje de Milagro.
- **La máscara de exclusión explica parte de la omisión, no toda.** En Milagro reduce la exhaustividad de 0,66 a 0,57. El resto de la omisión ocurre donde GFM sí podía detectar agua, por ejemplo en bordes de parcelas y agua somera bajo vegetación.
- **Crecidas súbitas e inundación urbana quedan fuera.** San Vicente reúne los dos problemas: casco urbano (excluido o con retrodispersión de doble rebote) y una crecida de pocas horas entre pasadas que, en Manabí, ocurrieron en promedio cada 2–3 días (48 días con pasada entre el 29-ago y el 23-dic-2026).
- **Consecuencia para el atlas de Manabí.** En Manabí solo el **6,3 %** del territorio es área sensible para GFM (mediana por parroquia: 4,3 %). Por eso el atlas presenta sus cifras como *"mínimo detectado por radar en llanuras"*, marca todas las parroquias con cobertura baja (`D-011`) e integra las delineaciones EMS disponibles como capa complementaria.

## 6. Limitaciones

1. Dos eventos y un solo paisaje evaluado cuantitativamente (llanura agrícola de Guayas); no se generaliza a otros tipos de cobertura.
2. Las delineaciones EMS también tienen error y pueden diferir de la verdad de terreno; aquí se tratan como referencia.
3. La comparación TerraSAR-X usa una pasada GFM 3 días posterior: parte de la diferencia puede ser real (agua que bajó o subió).
4. Las métricas por área no distinguen errores pequeños dispersos de errores grandes concentrados; la Figura 1 complementa esa lectura.
5. No se analizó el tipo de cobertura de la omisión (urbano, cultivo, vegetación); queda como trabajo futuro con ESA WorldCover.

## 7. Conclusiones y recomendaciones

1. Usar GFM como **estimación mínima** de inundación en llanuras, declarando la subestimación (~25–35 % del área en Milagro) y la máscara de exclusión.
2. **No** usar GFM solo para crecidas súbitas ni para zonas urbanas: complementar con Rapid Mapping de Copernicus EMS u observación en terreno.
3. Ampliar la validación a otras activaciones en Guayas y Los Ríos, donde el área sensible es mayor, y desagregar la omisión por cobertura del suelo.

## Disponibilidad de datos y código

Código: `src/atlas/validation.py`, `src/atlas/gfm.py`, `notebooks/03_validacion_gfm_emsr.ipynb`. Métricas: `data/processed/validacion_t20_gfm_emsr.json`. Repositorio privado `atlas-inundaciones-elnino-ec` hasta su validación (`D-001`); se publicará con licencia MIT (código) y CC-BY 4.0 (datos).

## Referencias

- Copernicus Emergency Management Service. *Rapid Mapping, activaciones EMSR936 (Ecuador, inundación, Guayas) y EMSR939 (Ecuador, San Vicente)*, 2026. `https://rapidmapping.emergency.copernicus.eu/`
- Copernicus GloFAS. *GFM — Technical information*. `https://global-flood.emergency.copernicus.eu/technical-information/glofas-gfm`
- Copernicus GloFAS. *Accessing and using GFM data* (PDF). `https://global-flood.emergency.copernicus.eu/media/events/4/accessing_and_using_gfm_data.pdf`
- EODC. *STAC API, colección GFM*. `https://stac.eodc.eu/api/v1`
- UN-SPIDER. *Recommended Practice: Flood mapping and damage assessment using Sentinel-1 SAR data in Google Earth Engine*. `https://www.un-spider.org/advisory-support/recommended-practices/recommended-practice-google-earth-engine-flood-mapping`
