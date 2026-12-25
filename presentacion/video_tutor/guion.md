# Video para el tutor (T-03) — guion de ~90 s

- **Uso:** interno, para explicar el proyecto al tutor y pedir su respaldo. No es material público.
- **Video listo:** `video_tutor.mp4` (~73 s, 1280×720). Se graba solo, sin intervención: `grabar_video.py` recorre el portal con un navegador automático (Playwright) sincronizado con las pausas de la narración y une imagen y voz con ffmpeg. Volver a correrlo cuando cambien las cifras: `/usr/bin/python3 presentacion/video_tutor/grabar_video.py` (no gasta créditos).
- **Narración:** `narracion.mp3` (voz de Paulina, ElevenLabs, generada con IA).

## Qué mostrar en cada parte

1. **0–15 s:** portada del portal (aviso amarillo visible).
2. **15–35 s:** mapa de Manabí, luego el selector cambiando a Guayas y Los Ríos.
3. **35–55 s:** abrir una ficha cantonal (por ejemplo Babahoyo o Daule).
4. **55–75 s:** sección de validación del portal.
5. **75–90 s:** galería de la guía de WhatsApp y cierre en la portada.

## Narración

Este es el Atlas de inundaciones por El Niño en la costa del Ecuador, un proyecto estudiantil independiente.
Usamos imágenes de radar del satélite Sentinel-1, procesadas por el servicio europeo Copernicus, para ver qué zonas se inundaron desde finales de agosto.
Las cruzamos con datos abiertos de población, escuelas, centros de salud, vías y cultivos, parroquia por parroquia.
Hoy cubre Manabí, Guayas y Los Ríos, y se actualiza solo cada semana.
Cada cantón tiene una ficha de una página, lista para imprimir o adjuntar a un oficio.
Comparamos el método con los mapas de emergencia de Copernicus en Milagro: lo que el radar marca casi siempre es agua real, pero se queda corto, sobre todo en ciudades y zonas con vegetación densa. Por eso presentamos las cifras como un mínimo.
También preparamos una guía de prevención para WhatsApp, solo con recomendaciones de fuentes oficiales.
Nada de esto es una cifra oficial. Nuestra propuesta es entregarlo como complemento técnico a la Secretaría de Gestión de Riesgos, a los gobiernos locales y al CIIFEN, con el respaldo de la universidad.
Narración generada con inteligencia artificial.
