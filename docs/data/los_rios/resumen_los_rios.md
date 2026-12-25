# Resumen de impacto por inundación — Los Ríos

> **Estimación satelital independiente, no es cifra oficial.** Las cifras oficiales de emergencia corresponden a la Secretaría Nacional de Gestión de Riesgos (SNGR).

- **Periodo analizado:** 2026-08-29 → 2026-12-23
- **Generado el:** 2026-12-25T09:06:42+00:00
- **Fuentes:** Inundación: Copernicus GFM (ensemble_flood_extent, EODC STAC) (240 escenas) · Población: WorldPop Global2 R2025A 2026, 100 m constrained · Infraestructura OSM: OpenStreetMap vía HDX HOTOSM Ecuador · Cultivos: ESA WorldCover 2021 v200 (clase 40)
- **Metodología:** Extensión máxima acumulada de inundación (Copernicus GFM; excluye el agua permanente según la máscara de referencia de GFM) cruzada con población por fracción de píxel (WorldPop), infraestructura OSM por intersección sin buffer y cultivos (ESA WorldCover clase 40).
- **Alcance:** Mínimo detectado por radar en llanuras
- **Zonas persistentes (arrozales/humedales):** Excluidas del impacto las zonas con agua en ≥50 % de las pasadas sensibles (clase persistente de D-004; posibles arrozales o humedales, D-013) (147,25 km² excluidos)
- **Cobertura:** GFM solo puede detectar inundación en el 38,7 % del área de Los Ríos (fuera de su máscara de exclusión: relieve alto sobre el drenaje, vegetación densa, zonas urbanas, sombra de radar); por eso las parroquias con menos del 50 % de área sensible se marcan con cobertura baja. pct_area_observada (al menos una pasada válida) se conserva. Detalle por parroquia en los_rios_gfm_cobertura.csv.

## Totales provinciales

| Indicador | Total | Expuesto / inundado | % |
|---|---:|---:|---:|
| Superficie (km²) | 7 203,2 | 399,7 | 5,5 % |
| Población estimada | 968 393 | 14 990 | 1,5 % |
| Escuelas (OSM) | 299 | 0 | 0,0 % |
| Centros de salud (OSM) | 128 | 0 | 0,0 % |
| Vías (km, OSM) | 7 725,0 | 119,6 | 1,5 % |
| Cultivos anuales (ha, WorldCover clase 40) | 47 504,9 | 12 366,3 | 26,0 % |

Parroquias analizadas: **30** · Cantones: **13** · Parroquias con cobertura radar sensible baja (<50 %): **17**.

## Resumen por cantón

| Cantón | Parroquias | Área inundada (km²) | % inundado | Población expuesta | Escuelas exp. | Salud exp. | Vías exp. (km) | Cultivos exp. (ha) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Babahoyo | 5 | 220,4 | 20,3 % | 9 696 | 0 | 0 | 83,6 | 7 216,4 |
| Baba | 3 | 54,2 | 10,5 % | 2 177 | 0 | 0 | 17,5 | 1 759,4 |
| Montalvo (!) | 2 | 44,0 | 12,1 % | 1 045 | 0 | 0 | 6,9 | 867,3 |
| Vinces | 2 | 36,1 | 5,2 % | 1 011 | 0 | 0 | 4,5 | 1 188,1 |
| Urdaneta (!) | 2 | 28,8 | 7,6 % | 774 | 0 | 0 | 5,7 | 1 046,3 |
| Puebloviejo | 3 | 4,8 | 1,4 % | 95 | 0 | 0 | 0,2 | 89,5 |
| Ventanas (!) | 4 | 3,7 | 0,7 % | 73 | 0 | 0 | 0,1 | 154,7 |
| Palenque (!) | 1 | 2,8 | 0,5 % | 63 | 0 | 0 | 0,0 | 30,0 |
| Buena Fe (!) | 2 | 2,9 | 0,5 % | 20 | 0 | 0 | 0,1 | 4,2 |
| Valencia (!) | 1 | 0,8 | 0,1 % | 17 | 0 | 0 | 0,0 | 3,4 |
| Mocache (!) | 1 | 0,6 | 0,1 % | 16 | 0 | 0 | 0,9 | 3,0 |
| Quevedo (!) | 3 | 0,4 | 0,1 % | 2 | 0 | 0 | 0,1 | 3,7 |
| Quinsaloma (!) | 1 | 0,1 | 0,0 % | 1 | 0 | 0 | 0,0 | 0,5 |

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
