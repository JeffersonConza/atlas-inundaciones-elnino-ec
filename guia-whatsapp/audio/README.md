# Notas de voz de la guía (MVP 4)

Cinco notas de voz de ~45 s, una por tarjeta de `../imagenes/`, para reenviar por WhatsApp junto a la imagen.

| Archivo | Tarjeta |
|---|---|
| `01_antes.mp3` | Antes de una inundación |
| `02_durante.mp3` | Durante una inundación |
| `03_despues.mp3` | Después de una inundación |
| `04_mochila.mp3` | Mochila de emergencia |
| `05_estafas_911.mp3` | Evita estafas y usa bien el 9-1-1 |

- **Texto:** `guiones.md`, adaptado para escuchar desde `../textos.md` (aprobado con `D-008`), sin recomendaciones nuevas. Cada audio dice su fuente oficial en voz alta.
- **Voz:** generada con inteligencia artificial (ElevenLabs, voz de biblioteca "Paulina", acento de la costa ecuatoriana; modelo `eleven_multilingual_v2`). Cada audio lo dice al final. No se clonó ni se imitó la voz de ninguna persona real.
- **Regenerar** (cuesta créditos; ver `generar_audios.py`): `python guia-whatsapp/audio/generar_audios.py 01 --dry-run` y luego sin `--dry-run`. Si cambia `textos.md`, actualizar primero `guiones.md`.
- **Generado:** 2026-12-25.
