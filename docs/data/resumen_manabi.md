# Resumen de impacto por inundación — Manabí

> **Estimación satelital independiente, no es cifra oficial.** Las cifras oficiales de emergencia corresponden a la Secretaría Nacional de Gestión de Riesgos (SNGR).

- **Periodo analizado:** 2026-08-29 → 2026-12-23
- **Generado el:** 2026-12-25T08:56:43+00:00
- **Fuentes:** Inundación: Copernicus GFM (ensemble_flood_extent, EODC STAC) + Copernicus EMS Rapid Mapping EMSR939 (San Vicente, inundación, imagen 2026-12-08) (248 escenas) · Población: WorldPop Global2 R2025A 2026, 100 m constrained · Infraestructura OSM: OpenStreetMap vía HDX HOTOSM Ecuador · Cultivos: ESA WorldCover 2021 v200 (clase 40)
- **Metodología:** Extensión máxima acumulada de inundación (Copernicus GFM; excluye el agua permanente según la máscara de referencia de GFM) cruzada con población por fracción de píxel (WorldPop), infraestructura OSM por intersección sin buffer y cultivos (ESA WorldCover clase 40).
- **Alcance:** Mínimo detectado por radar en llanuras (+ EMSR complementario)
- **Zonas persistentes (arrozales/humedales):** Excluidas del impacto las zonas con agua en ≥50 % de las pasadas sensibles (clase persistente de D-004; posibles arrozales o humedales, D-013) (0,72 km² excluidos)
- **Cobertura:** GFM solo puede detectar inundación en el 6,3 % del área de Manabí (fuera de su máscara de exclusión: relieve alto sobre el drenaje, vegetación densa, zonas urbanas, sombra de radar); por eso las parroquias con menos del 50 % de área sensible se marcan con cobertura baja. pct_area_observada (al menos una pasada válida) se conserva. Los polígonos de inundación EMSR se suman como capa complementaria (capa inundacion_emsr). Detalle por parroquia en manabi_gfm_cobertura.csv.

## Totales provinciales

| Indicador | Total | Expuesto / inundado | % |
|---|---:|---:|---:|
| Superficie (km²) | 19 018,7 | 22,0 | 0,1 % |
| Población estimada | 1 697 946 | 4 503 | 0,3 % |
| Escuelas (OSM) | 2 103 | 10 | 0,5 % |
| Centros de salud (OSM) | 483 | 5 | 1,0 % |
| Vías (km, OSM) | 19 320,4 | 23,5 | 0,1 % |
| Cultivos anuales (ha, WorldCover clase 40) | 15 845,6 | 903,4 | 5,7 % |

Parroquias analizadas: **75** · Cantones: **22** · Parroquias con cobertura radar sensible baja (<50 %): **75**.

## Resumen por cantón

| Cantón | Parroquias | Área inundada (km²) | % inundado | Población expuesta | Escuelas exp. | Salud exp. | Vías exp. (km) | Cultivos exp. (ha) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| San Vicente (!) | 2 | 2,4 | 0,3 % | 3 491 | 10 | 5 | 19,1 | 52,6 |
| Tosagua (!) | 3 | 4,8 | 1,3 % | 328 | 0 | 0 | 2,0 | 274,6 |
| Rocafuerte (!) | 1 | 4,1 | 1,5 % | 250 | 0 | 0 | 0,1 | 358,0 |
| Sucre (!) | 3 | 1,3 | 0,2 % | 206 | 0 | 0 | 0,3 | 54,7 |
| Chone (!) | 8 | 3,2 | 0,1 % | 61 | 0 | 0 | 1,0 | 107,1 |
| Portoviejo (!) | 8 | 0,6 | 0,1 % | 50 | 0 | 0 | 0,3 | 41,9 |
| Pedernales (!) | 4 | 0,7 | 0,0 % | 37 | 0 | 0 | 0,0 | 0,1 |
| Pichincha (!) | 3 | 3,5 | 0,3 % | 31 | 0 | 0 | 0,0 | 0,1 |
| Santa Ana (!) | 5 | 0,1 | 0,0 % | 19 | 0 | 0 | 0,0 | 0,4 |
| Jama (!) | 1 | 0,8 | 0,1 % | 18 | 0 | 0 | 0,6 | 11,4 |
| Bolívar (!) | 3 | 0,2 | 0,0 % | 7 | 0 | 0 | 0,0 | 1,6 |
| Montecristi (!) | 2 | 0,1 | 0,0 % | 2 | 0 | 0 | 0,0 | 0,1 |
| Manta (!) | 3 | 0,0 | 0,0 % | 1 | 0 | 0 | 0,0 | 0,0 |
| Jipijapa (!) | 8 | 0,0 | 0,0 % | 1 | 0 | 0 | 0,0 | 0,4 |
| Puerto López (!) | 3 | 0,0 | 0,0 % | 1 | 0 | 0 | 0,0 | 0,0 |
| Paján (!) | 5 | 0,0 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,0 |
| Olmedo (!) | 1 | 0,0 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,3 |
| Jaramijó (!) | 1 | 0,0 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,0 |
| El Carmen (!) | 3 | 0,1 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,0 |
| 24 de Mayo (!) | 4 | 0,0 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,0 |
| Flavio Alfaro (!) | 3 | 0,0 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,0 |
| Junín (!) | 1 | 0,0 | 0,0 % | 0 | 0 | 0 | 0,0 | 0,0 |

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
