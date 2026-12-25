"""Graba el video para el tutor sin intervención: recorre el portal con un navegador
automático, sincronizado con narracion.mp3, y une imagen y voz con ffmpeg.

Uso (desde la raíz del repositorio, con Playwright y ffmpeg instalados):
    /usr/bin/python3 presentacion/video_tutor/grabar_video.py

No usa ElevenLabs ni gasta créditos: la voz ya está en narracion.mp3.
Los tiempos de cada escena salen de las pausas de la narración (ffmpeg silencedetect).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[1] / "docs"
AUDIO = HERE / "narracion.mp3"
OUT = HERE / "video_tutor.mp4"
PORT = 8765
SIZE = {"width": 1280, "height": 720}

# (segundo de la narración, acción). Frases: 0 intro · 5 satélite · 12 datos · 17,4 provincias ·
# 22 fichas · 30,4 validación · 43,6 guía WhatsApp · 51 "no es cifra oficial" · 69 aviso IA.
TIMELINE = [
    (0.0, "top"),
    (6.0, "scroll:#mapa"),
    (17.4, "prov:guayas"),
    (19.8, "prov:los_rios"),
    (22.2, "scroll:#cantones"),
    (24.0, "ficha:Babahoyo"),
    (30.4, "close"),
    (31.0, "scroll:#validacion"),
    (43.6, "scroll:#guia"),
    (51.1, "prov:manabi"),
    (51.6, "top"),
]


def act(page, action: str) -> None:
    kind, _, arg = action.partition(":")
    if kind == "top":
        page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
    elif kind == "scroll":
        page.evaluate(f"document.querySelector('{arg}').scrollIntoView({{behavior: 'smooth', block: 'start'}})")
    elif kind == "prov":
        page.click(f".province-tab[data-prov='{arg}']")
    elif kind == "ficha":
        page.click(f"[data-ver='{arg}']")
    elif kind == "close":
        page.click("#modal-close")


def audio_seconds() -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(AUDIO)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def main() -> None:
    duration = audio_seconds()
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--directory", str(DOCS)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tmp = Path(tempfile.mkdtemp(prefix="video_tutor_"))
    try:
        time.sleep(1.0)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport=SIZE, record_video_dir=str(tmp), record_video_size=SIZE,
                                      color_scheme="light", locale="es-EC")
            page = ctx.new_page()
            t_page = time.monotonic()
            page.goto(f"http://localhost:{PORT}/?prov=manabi", wait_until="networkidle")
            page.wait_for_timeout(2500)  # mapa y teselas
            offset = time.monotonic() - t_page  # lo que se recorta del inicio del video
            t0 = time.monotonic()
            for at, action in TIMELINE:
                wait = at - (time.monotonic() - t0)
                if wait > 0:
                    page.wait_for_timeout(wait * 1000)
                act(page, action)
            rest = duration + 0.8 - (time.monotonic() - t0)
            if rest > 0:
                page.wait_for_timeout(rest * 1000)
            video_path = Path(page.video.path())
            ctx.close()
            browser.close()
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{offset:.2f}", "-i", str(video_path), "-i", str(AUDIO),
            "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "26",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-t", f"{duration + 0.8:.2f}",
            "-movflags", "+faststart", str(OUT),
        ], check=True)
        print(f"{OUT} ({OUT.stat().st_size / 1e6:.1f} MB, recorte inicial {offset:.1f} s)")
    finally:
        server.terminate()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
