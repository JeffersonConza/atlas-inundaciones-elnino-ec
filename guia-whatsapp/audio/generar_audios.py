"""Genera las notas de voz de la guía a partir de guiones.md con la CLI de ElevenLabs.

Uso (cuesta créditos; probar primero con --dry-run y un solo audio):
    python guia-whatsapp/audio/generar_audios.py 01 --dry-run
    python guia-whatsapp/audio/generar_audios.py 01
    python guia-whatsapp/audio/generar_audios.py 02 03 04 05

No reintenta automáticamente: cada llamada cobra de nuevo. Si un audio falla, revisar
primero si se cobró antes de repetirlo.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOICE_ID = "A9OFofjAh6JEy1MNk5Mz"  # Paulina (acento de la costa ecuatoriana), elegida por el usuario 2026-12-25
MODEL_ID = "eleven_multilingual_v2"
NAMES = {"01": "01_antes", "02": "02_durante", "03": "03_despues", "04": "04_mochila", "05": "05_estafas_911"}


def scripts() -> dict[str, str]:
    text = (HERE / "guiones.md").read_text(encoding="utf-8")
    out = {}
    for block in re.split(r"\n## ", text)[1:]:
        title, _, body = block.partition("\n")
        out[title.split(" ", 1)[0]] = " ".join(line.strip() for line in body.strip().splitlines() if line.strip())
    return out


def generate(key: str, dry_run: bool = False) -> Path:
    target = HERE / f"{NAMES[key]}.mp3"
    cmd = [
        "elevenlabs", "text-to-speech", "convert",
        "--voice-id", VOICE_ID, "--model-id", MODEL_ID,  # el modelo multilingüe detecta el español; no acepta --language-code
        "--output-format", "mp3_44100_128",
        "--voice-settings.stability", "0.55", "--voice-settings.similarity-boost", "0.8",
        "--voice-settings.speed", "0.95",
        "--text", scripts()[key], "--no-retry",
        "--intent", "emergency preparedness voice note for flood-affected coastal communities in Ecuador",
        "-o", str(target),
    ]
    if dry_run:
        cmd.insert(3, "--dry-run")
    subprocess.run(cmd, check=True)
    return target


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    for key in args or []:
        print(generate(key, dry_run="--dry-run" in sys.argv))
