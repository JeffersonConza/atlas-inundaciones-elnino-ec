# Resumen de impacto por inundación — Guayas

> **Estimación satelital independiente, no es cifra oficial.** Las cifras oficiales de emergencia corresponden a la Secretaría Nacional de Gestión de Riesgos (SNGR).

- **Periodo analizado:** 2026-08-29 → 2026-12-24
- **Generado el:** 2026-12-25T09:01:10+00:00
- **Fuentes:** Inundación: Copernicus GFM (ensemble_flood_extent, EODC STAC) + Copernicus EMS Rapid Mapping EMSR936 (Milagro, inundación, imagen 2026-11-17); EMSR936 (Milagro (monitoreo), inundación, imagen 2026-11-18) (317 escenas) · Población: WorldPop Global2 R2025A 2026, 100 m constrained · Infraestructura OSM: OpenStreetMap vía HDX HOTOSM Ecuador · Cultivos: ESA WorldCover 2021 v200 (clase 40)
- **Metodología:** Extensión máxima acumulada de inundación (Copernicus GFM; excluye el agua permanente según la máscara de referencia de GFM) cruzada con población por fracción de píxel (WorldPop), infraestructura OSM por intersección sin buffer y cultivos (ESA WorldCover clase 40).
- **Alcance:** Mínimo detectado por radar en llanuras (+ EMSR complementario)
- **Zonas persistentes (arrozales/humedales):** Excluidas del impacto las zonas con agua en ≥50 % de las pasadas sensibles (clase persistente de D-004; posibles arrozales o humedales, D-013) (147,91 km² excluidos)
- **Cobertura:** GFM solo puede detectar inundación en el 38,9 % del área de Guayas (fuera de su máscara de exclusión: relieve alto sobre el drenaje, vegetación densa, zonas urbanas, sombra de radar); por eso las parroquias con menos del 50 % de área sensible se marcan con cobertura baja. pct_area_observada (al menos una pasada válida) se conserva. Los polígonos de inundación EMSR se suman como capa complementaria (capa inundacion_emsr). Detalle por parroquia en guayas_gfm_cobertura.csv.

## Totales provinciales

| Indicador | Total | Expuesto / inundado | % |
|---|---:|---:|---:|
| Superficie (km²) | 15 743,2 | 736,2 | 4,7 % |
| Población estimada | 4 760 571 | 36 970 | 0,8 % |
| Escuelas (OSM) | 1 616 | 1 | 0,1 % |
| Centros de salud (OSM) | 1 668 | 0 | 0,0 % |
| Vías (km, OSM) | 19 600,0 | 299,1 | 1,5 % |
| Cultivos anuales (ha, WorldCover clase 40) | 170 108,4 | 43 840,7 | 25,8 % |

Parroquias analizadas: **54** · Cantones: **25** · Parroquias con cobertura radar sensible baja (<50 %): **27**.

## Resumen por cantón

| Cantón | Parroquias | Área inundada (km²) | % inundado | Población expuesta | Escuelas exp. | Salud exp. | Vías exp. (km) | Cultivos exp. (ha) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Daule | 5 | 126,9 | 27,2 % | 11 071 | 0 | 0 | 61,3 | 9 023,8 |
| Samborondón | 2 | 137,4 | 35,7 % | 6 605 | 0 | 0 | 74,0 | 7 267,1 |
| Salitre | 4 | 84,2 | 21,4 % | 4 378 | 0 | 0 | 22,5 | 4 082,7 |
| San Jacinto de Yaguachi | 4 | 103,7 | 20,1 % | 3 514 | 1 | 0 | 35,0 | 6 506,7 |
| Santa Lucía | 1 | 54,8 | 15,3 % | 3 371 | 0 | 0 | 17,4 | 4 866,4 |
| Alfredo Baquerizo Moreno | 1 | 36,5 | 16,7 % | 1 816 | 0 | 0 | 20,7 | 1 715,0 |
| Guayaquil (!) | 6 | 36,0 | 0,8 % | 1 072 | 0 | 0 | 26,7 | 365,8 |
| Palestina | 1 | 20,3 | 10,5 % | 1 040 | 0 | 0 | 10,8 | 1 472,7 |
| Durán (!) | 1 | 19,0 | 5,5 % | 999 | 0 | 0 | 3,6 | 816,5 |
| Colimes (!) | 2 | 32,8 | 4,3 % | 892 | 0 | 0 | 8,9 | 2 782,9 |
| Naranjal (!) | 5 | 35,7 | 2,0 % | 671 | 0 | 0 | 5,3 | 1 929,5 |
| Nobol (!) | 1 | 12,0 | 8,8 % | 564 | 0 | 0 | 7,2 | 1 084,3 |
| Balzar (!) | 1 | 11,6 | 1,0 % | 367 | 0 | 0 | 2,3 | 640,6 |
| Milagro | 4 | 4,9 | 1,2 % | 227 | 0 | 0 | 0,5 | 209,5 |
| Lomas de Sargentillo | 1 | 4,0 | 5,9 % | 151 | 0 | 0 | 0,4 | 338,3 |
| Simón Bolívar | 2 | 6,8 | 2,3 % | 75 | 0 | 0 | 2,3 | 215,6 |
| Isidro Ayora (!) | 1 | 3,3 | 0,7 % | 44 | 0 | 0 | 0,2 | 301,5 |
| El Triunfo (!) | 1 | 2,1 | 0,5 % | 42 | 0 | 0 | 0,0 | 108,4 |
| Playas (!) | 1 | 0,4 | 0,1 % | 30 | 0 | 0 | 0,0 | 0,3 |
| Pedro Carbo (!) | 3 | 1,1 | 0,1 % | 14 | 0 | 0 | 0,2 | 79,5 |
| Empalme (!) | 3 | 1,4 | 0,2 % | 14 | 0 | 0 | 0,0 | 0,3 |
| Balao (!) | 1 | 1,0 | 0,3 % | 11 | 0 | 0 | 0,0 | 15,8 |
| Naranjito | 1 | 0,1 | 0,1 % | 1 | 0 | 0 | 0,0 | 1,0 |
| Crnel. Marcelino Maridueña | 1 | 0,4 | 0,1 % | 0 | 0 | 0 | 0,1 | 16,2 |
| Gnral. Antonio Elizalde (!) | 1 | 0,0 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,0 |

Nota: (!) Cobertura radar sensible <50 % (máscara de exclusión GFM) → cifras probablemente subestimadas.

## Nota de validación

GFM frente a Copernicus EMSR936 (Milagro, Guayas). Misma pasada Sentinel-1 (17-nov-2026): F1 0,69, IoU 0,52, precisión 0,87, exhaustividad 0,57, sesgo 0,66 (área observada); F1 0,75 en el área donde GFM puede detectar agua. Frente a TerraSAR-X (18-nov) con GFM del 21-nov: F1 0,69. GFM subestima (~25-35 %) pero lo que marca es casi siempre agua real. En San Vicente (EMSR939, crecida súbita urbana del 8-dic) GFM no detectó inundación.

## Limitaciones conocidas

- El radar subestima la inundación en zonas urbanas densas (agua entre edificios).
- Sentinel-1 no observa a diario: inundaciones de pocas horas pueden no registrarse.
- No incluye deslizamientos de tierra.
- No incluye cultivos permanentes (cacao, plátano) ni pastos (solo WorldCover clase 40).
- GFM solo detecta agua fuera de su máscara de exclusión (relieve alto sobre el drenaje, vegetación densa, zonas urbanas, sombra de radar): las cifras son un mínimo detectado en llanuras.
- Se excluyen del impacto las zonas con agua en el 50 % o más de las pasadas (posibles arrozales con riego o humedales, capa zonas_persistentes); en zonas arroceras parte del área restante aún puede ser riego y no inundación.
