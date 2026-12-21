"""Generador reproducible de tarjetas verticales (1080×1920) para WhatsApp (T-31).

Renderiza imágenes PNG de alto contraste pensadas para lectura móvil en grupos
barriales de la Costa ecuatoriana. Renderiza a 2× y reduce con filtro LANCZOS
para obtener bordes y tipografía nítidos.

Uso:
    /home/jconza/.venvs/atlas/bin/python guia-whatsapp/imagenes/generar_tarjetas.py --card 1
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont

BASE_WIDTH = 1080
BASE_HEIGHT = 1920
SCALE = 2  # Supersampling para antialiasing nítido

OUT_DIR = Path(__file__).resolve().parent

FONT_CANDIDATES: dict[str, tuple[str, ...]] = {
    "black": (
        "/usr/share/fonts/truetype/lato/Lato-Black.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    "heavy": (
        "/usr/share/fonts/truetype/lato/Lato-Heavy.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    "bold": (
        "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    "semibold": (
        "/usr/share/fonts/truetype/lato/Lato-Semibold.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Medium.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    "medium": (
        "/usr/share/fonts/truetype/lato/Lato-Medium.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ),
    "regular": (
        "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ),
}


def load_font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    """Carga una fuente TrueType del sistema con respaldo a DejaVu Sans."""
    scaled = size * SCALE
    for path in FONT_CANDIDATES[weight]:
        if Path(path).is_file():
            return ImageFont.truetype(path, scaled)
    raise FileNotFoundError(f"No se encontró fuente para el peso '{weight}'.")


@dataclass(frozen=True)
class ActionItem:
    """Elemento numerado dentro de una tarjeta."""

    number: int
    title: str
    body: str
    highlight_pill: str | None = None


@dataclass(frozen=True)
class CardPalette:
    """Paleta de alto contraste para una tarjeta."""

    canvas: str = "#F3F6FA"
    header_bg: str = "#0D3B66"
    header_wave: str = "#165A8E"
    eyebrow_bg: str = "#1C5D99"
    eyebrow_border: str = "#5594C8"
    eyebrow_text: str = "#FFFFFF"
    title_text: str = "#FFFFFF"
    subtitle_text: str = "#D6E8F8"
    card_bg: str = "#FFFFFF"
    card_border: str = "#D4E0EC"
    accent: str = "#16697A"
    accent_dark: str = "#0D3B66"
    body_text: str = "#1B2A38"
    pill_bg: str = "#E6F2F8"
    pill_border: str = "#16697A"
    pill_text: str = "#0D3B66"
    callout_bg: str = "#E3F1FA"
    callout_border: str = "#16697A"
    footer_bg: str = "#09233B"
    footer_line: str = "#16697A"
    footer_primary: str = "#FFFFFF"
    footer_secondary: str = "#C8E0F4"
    footer_muted: str = "#9AB8D3"


@dataclass(frozen=True)
class CardSpec:
    """Especificación completa de una tarjeta 1080×1920."""

    index: int
    filename: str
    eyebrow: str
    title_lines: tuple[str, ...]
    subtitle: str
    items: tuple[ActionItem, ...]
    callout_title: str
    callout_subtitle: str
    footer_source: str
    footer_urls: str
    footer_disclaimer: str = (
        "Guía ciudadana basada en fuentes oficiales · No es un comunicado institucional"
    )
    palette: CardPalette = CardPalette()


CARDS: dict[int, CardSpec] = {
    1: CardSpec(
        index=1,
        filename="01_antes_inundacion.png",
        eyebrow="GUÍA DE PREPARACIÓN  ·  1 DE 5",
        title_lines=("ANTES DE UNA", "INUNDACIÓN"),
        subtitle="Prepárate hoy en familia y protege tu hogar",
        items=(
            ActionItem(
                number=1,
                title="Arma tu Plan Familiar de Emergencia",
                body=(
                    "Define rutas de evacuación, puntos de encuentro, zonas seguras "
                    "y quién apoya a niñas, niños, adultos mayores, personas con "
                    "discapacidad y mascotas."
                ),
            ),
            ActionItem(
                number=2,
                title="Limpia desagües y techos",
                body=(
                    "Despeja canaletas, sumideros y bajantes. No botes basura ni "
                    "escombros en calles, alcantarillas, quebradas o ríos."
                ),
            ),
            ActionItem(
                number=3,
                title="Pon a salvo tus documentos",
                body=(
                    "Guarda cédulas y documentos importantes en una funda "
                    "impermeable y conserva una copia digital."
                ),
            ),
            ActionItem(
                number=4,
                title="Alista tu mochila de emergencia",
                body=(
                    "Prepárala para al menos 3 días y déjala en un lugar de fácil "
                    "acceso cerca de la salida."
                ),
            ),
            ActionItem(
                number=5,
                title="Consulta albergues y zonas de riesgo",
                body=(
                    "Revisa Alístate Ecuador (SNGR) e infórmate solo por canales "
                    "oficiales: SNGR, INAMHI, INOCAR y ECU 911."
                ),
                highlight_pill="alertasecuador.gob.ec/el_nino",
            ),
        ),
        callout_title="Prevenir en casa y en el barrio salva vidas.",
        callout_subtitle="Emergencias 24/7: llama gratis al 9-1-1",
        footer_source="Fuente oficial: Secretaría Nacional de Gestión de Riesgos (SNGR)",
        footer_urls="alertasecuador.gob.ec/el_nino  ·  gestionderiesgos.gob.ec",
    ),
}


def _s(value: float) -> int:
    """Escala una coordenada lógica (1×) al lienzo supersampleado."""
    return int(round(value * SCALE))


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> float:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width_px: int,
) -> list[str]:
    """Divide ``text`` en líneas que quepan dentro de ``max_width_px``."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if _text_width(draw, candidate, font) <= max_width_px:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _draw_wave_polygon(
    draw: ImageDraw.ImageDraw,
    width: int,
    base_y: float,
    amplitude: float,
    phase: float,
    bottom_y: float,
    fill: str,
) -> None:
    """Dibuja una onda decorativa geométrica en el borde inferior del encabezado."""
    points: list[tuple[int, int]] = []
    steps = 120
    for i in range(steps + 1):
        x = (width * i) / steps
        y = base_y + amplitude * math.sin((2.0 * math.pi * i) / steps + phase)
        points.append((_s(x), _s(y)))
    points.append((_s(width), _s(bottom_y)))
    points.append((0, _s(bottom_y)))
    draw.polygon(points, fill=fill)


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    center_x: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str,
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    draw.text((_s(center_x) - text_w / 2 - bbox[0], _s(y) - bbox[1]), text, font=font, fill=fill)


def _draw_left_accent_stripe(
    canvas: Image.Image,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    width: float,
    radius: float,
    fill: str,
) -> None:
    """Dibuja una franja lateral de acento recortada con exactitud al borde de la tarjeta."""
    sx0, sy0, sx1, sy1 = _s(x0), _s(y0), _s(x1), _s(y1)
    mask = Image.new("L", (sx1 - sx0, sy1 - sy0), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, sx1 - sx0 - 1, sy1 - sy0 - 1], radius=_s(radius), fill=255)
    # Recorta a la franja izquierda de ancho ``width``
    mdraw.rectangle([_s(width), 0, sx1 - sx0, sy1 - sy0], fill=0)
    stripe = Image.new("RGB", (sx1 - sx0, sy1 - sy0), fill)
    canvas.paste(stripe, (sx0, sy0), mask)


def render_card(spec: CardSpec, out_path: Path | None = None) -> Path:
    """Renderiza una tarjeta ``CardSpec`` a PNG RGB de exactamente 1080×1920 px."""
    pal = spec.palette
    canvas = Image.new("RGB", (_s(BASE_WIDTH), _s(BASE_HEIGHT)), pal.canvas)
    draw = ImageDraw.Draw(canvas)

    # Tipografías
    f_eyebrow = load_font("bold", 23)
    f_title = load_font("black", 76)
    f_subtitle = load_font("medium", 31)
    f_num = load_font("black", 36)
    f_item_title = load_font("heavy", 31)
    f_item_body = load_font("regular", 26)
    f_pill = load_font("heavy", 26)
    f_callout_title = load_font("black", 31)
    f_callout_sub = load_font("bold", 26)
    f_footer_1 = load_font("bold", 24)
    f_footer_2 = load_font("medium", 22)
    f_footer_3 = load_font("regular", 20)

    margin_x = 48.0
    card_w = BASE_WIDTH - 2 * margin_x

    # 1. Encabezado costero (sin logos institucionales)
    header_bottom = 412.0
    draw.rectangle([0, 0, _s(BASE_WIDTH), _s(header_bottom)], fill=pal.header_bg)
    _draw_wave_polygon(
        draw,
        width=BASE_WIDTH,
        base_y=368.0,
        amplitude=14.0,
        phase=0.4,
        bottom_y=header_bottom + 2,
        fill=pal.header_wave,
    )
    _draw_wave_polygon(
        draw,
        width=BASE_WIDTH,
        base_y=389.0,
        amplitude=12.0,
        phase=2.4,
        bottom_y=header_bottom + 4,
        fill=pal.canvas,
    )

    # Etiqueta superior (eyebrow pill)
    eb_bbox = draw.textbbox((0, 0), spec.eyebrow, font=f_eyebrow)
    eb_text_w = (eb_bbox[2] - eb_bbox[0]) / SCALE
    eb_text_h = (eb_bbox[3] - eb_bbox[1]) / SCALE
    eb_pad_x, eb_h = 26.0, 48.0
    eb_x0, eb_y0 = margin_x, 54.0
    eb_x1 = eb_x0 + eb_text_w + 2 * eb_pad_x
    draw.rounded_rectangle(
        [_s(eb_x0), _s(eb_y0), _s(eb_x1), _s(eb_y0 + eb_h)],
        radius=_s(eb_h / 2),
        fill=pal.eyebrow_bg,
        outline=pal.eyebrow_border,
        width=_s(2),
    )
    eb_text_y = eb_y0 + (eb_h - eb_text_h) / 2
    draw.text(
        (_s(eb_x0 + eb_pad_x) - eb_bbox[0], _s(eb_text_y) - eb_bbox[1]),
        spec.eyebrow,
        font=f_eyebrow,
        fill=pal.eyebrow_text,
    )

    # Título principal (2 líneas)
    title_y = 128.0
    title_lh = 84.0
    for idx, line in enumerate(spec.title_lines):
        tb = draw.textbbox((0, 0), line, font=f_title)
        draw.text(
            (_s(margin_x) - tb[0], _s(title_y + idx * title_lh) - tb[1]),
            line,
            font=f_title,
            fill=pal.title_text,
        )

    # Subtítulo
    sub_y = title_y + len(spec.title_lines) * title_lh + 14.0
    sb = draw.textbbox((0, 0), spec.subtitle, font=f_subtitle)
    draw.text(
        (_s(margin_x) - sb[0], _s(sub_y) - sb[1]),
        spec.subtitle,
        font=f_subtitle,
        fill=pal.subtitle_text,
    )

    # 2. Medición dinámica de tarjetas numeradas
    area_top = 428.0
    area_bottom = 1528.0
    pad_top = 24.0
    pad_bottom = 24.0
    pad_left = 114.0
    pad_right = 26.0
    title_gap = 10.0
    body_lh = 35.0
    pill_gap = 16.0
    pill_h = 52.0
    accent_w = 10.0
    radius = 22.0
    badge_d = 66.0

    text_max_w = _s(card_w - pad_left - pad_right)

    layouts: list[tuple[ActionItem, list[str], float]] = []
    for item in spec.items:
        wrapped = _wrap_text(draw, item.body, f_item_body, text_max_w)
        item_title_h = 37.0
        body_h = len(wrapped) * body_lh
        extra_pill_h = (pill_gap + pill_h) if item.highlight_pill else 0.0
        card_h = pad_top + item_title_h + title_gap + body_h + extra_pill_h + pad_bottom
        layouts.append((item, wrapped, card_h))

    n_cards = len(layouts)
    total_cards_h = sum(h for _, _, h in layouts)
    available_h = area_bottom - area_top
    if total_cards_h > available_h:
        raise ValueError(
            f"Desborde vertical en tarjeta {spec.index}: "
            f"{total_cards_h:.1f} px > {available_h:.1f} px disponibles."
        )

    gap = (available_h - total_cards_h) / (n_cards - 1) if n_cards > 1 else 0.0
    gap = min(gap, 30.0)
    used_h = total_cards_h + gap * max(n_cards - 1, 0)
    cur_y = area_top + (available_h - used_h) / 2

    # 3. Dibujar tarjetas numeradas
    for item, wrapped, card_h in layouts:
        x0 = margin_x
        y0 = cur_y
        x1 = x0 + card_w
        y1 = y0 + card_h

        # Sombra sutil
        draw.rounded_rectangle(
            [_s(x0), _s(y0 + 4), _s(x1), _s(y1 + 4)],
            radius=_s(radius),
            fill="#DCE5F0",
        )
        # Cuerpo de la tarjeta
        draw.rounded_rectangle(
            [_s(x0), _s(y0), _s(x1), _s(y1)],
            radius=_s(radius),
            fill=pal.card_bg,
            outline=pal.card_border,
            width=_s(2),
        )
        # Franja lateral de acento recortada con exactitud al contorno
        _draw_left_accent_stripe(canvas, x0, y0, x1, y1, accent_w, radius, pal.accent)

        # Insignia circular numerada
        badge_cx = x0 + accent_w + 54.0
        badge_cy = y0 + card_h / 2
        draw.ellipse(
            [
                _s(badge_cx - badge_d / 2),
                _s(badge_cy - badge_d / 2),
                _s(badge_cx + badge_d / 2),
                _s(badge_cy + badge_d / 2),
            ],
            fill=pal.accent,
        )
        num_text = str(item.number)
        nb = draw.textbbox((0, 0), num_text, font=f_num)
        num_w = nb[2] - nb[0]
        num_h = nb[3] - nb[1]
        draw.text(
            (_s(badge_cx) - num_w / 2 - nb[0], _s(badge_cy) - num_h / 2 - nb[1]),
            num_text,
            font=f_num,
            fill="#FFFFFF",
        )

        # Título del punto
        tx = x0 + pad_left
        ty = y0 + pad_top
        itb = draw.textbbox((0, 0), item.title, font=f_item_title)
        draw.text((_s(tx) - itb[0], _s(ty) - itb[1]), item.title, font=f_item_title, fill=pal.accent_dark)

        # Cuerpo del punto
        by = ty + 37.0 + title_gap
        for line_idx, line in enumerate(wrapped):
            lb = draw.textbbox((0, 0), line, font=f_item_body)
            draw.text(
                (_s(tx) - lb[0], _s(by + line_idx * body_lh) - lb[1]),
                line,
                font=f_item_body,
                fill=pal.body_text,
            )

        # Destacado URL (p. ej. Alístate Ecuador)
        if item.highlight_pill:
            py = by + len(wrapped) * body_lh + pill_gap
            pb = draw.textbbox((0, 0), item.highlight_pill, font=f_pill)
            pw = (pb[2] - pb[0]) / SCALE
            ph = (pb[3] - pb[1]) / SCALE
            pill_pad_x = 24.0
            draw.rounded_rectangle(
                [_s(tx), _s(py), _s(tx + pw + 2 * pill_pad_x), _s(py + pill_h)],
                radius=_s(14),
                fill=pal.pill_bg,
                outline=pal.pill_border,
                width=_s(2.5),
            )
            draw.text(
                (_s(tx + pill_pad_x) - pb[0], _s(py + (pill_h - ph) / 2) - pb[1]),
                item.highlight_pill,
                font=f_pill,
                fill=pal.pill_text,
            )

        cur_y = y1 + gap

    # 4. Recordatorio destacado
    callout_y0 = 1554.0
    callout_y1 = 1704.0
    draw.rounded_rectangle(
        [_s(margin_x), _s(callout_y0), _s(margin_x + card_w), _s(callout_y1)],
        radius=_s(20),
        fill=pal.callout_bg,
        outline=pal.callout_border,
        width=_s(3),
    )
    _draw_centered_text(
        draw,
        BASE_WIDTH / 2,
        callout_y0 + 34.0,
        spec.callout_title,
        f_callout_title,
        pal.accent_dark,
    )
    _draw_centered_text(
        draw,
        BASE_WIDTH / 2,
        callout_y0 + 88.0,
        spec.callout_subtitle,
        f_callout_sub,
        pal.accent,
    )

    # 5. Pie de fuentes oficiales + aviso ciudadano
    footer_y0 = 1736.0
    draw.rectangle([0, _s(footer_y0), _s(BASE_WIDTH), _s(BASE_HEIGHT)], fill=pal.footer_bg)
    draw.rectangle([0, _s(footer_y0), _s(BASE_WIDTH), _s(footer_y0 + 6)], fill=pal.footer_line)

    _draw_centered_text(
        draw,
        BASE_WIDTH / 2,
        footer_y0 + 34.0,
        spec.footer_source,
        f_footer_1,
        pal.footer_primary,
    )
    _draw_centered_text(
        draw,
        BASE_WIDTH / 2,
        footer_y0 + 76.0,
        spec.footer_urls,
        f_footer_2,
        pal.footer_secondary,
    )
    _draw_centered_text(
        draw,
        BASE_WIDTH / 2,
        footer_y0 + 124.0,
        spec.footer_disclaimer,
        f_footer_3,
        pal.footer_muted,
    )

    # Downsample final 2× -> 1× (1080×1920)
    final_img = canvas.resize((BASE_WIDTH, BASE_HEIGHT), Image.Resampling.LANCZOS)
    target = out_path if out_path is not None else OUT_DIR / spec.filename
    target.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(target, format="PNG", optimize=True)
    return target


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Genera tarjetas 1080×1920 para la guía visual de WhatsApp (T-31)."
    )
    parser.add_argument(
        "--card",
        type=int,
        default=1,
        choices=sorted(CARDS),
        help="Número de tarjeta a generar (por defecto: 1).",
    )
    args = parser.parse_args(argv)
    output = render_card(CARDS[args.card])
    print(f"Generada: {output} ({BASE_WIDTH}x{BASE_HEIGHT})")


if __name__ == "__main__":
    main()
