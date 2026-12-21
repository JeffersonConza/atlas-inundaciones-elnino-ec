"""Generador reproducible de tarjetas verticales (1080×1920) para WhatsApp (T-31).

Renderiza imágenes PNG de alto contraste pensadas para lectura móvil en grupos
barriales de la Costa ecuatoriana. Renderiza a 2× y reduce con filtro LANCZOS
para obtener bordes y tipografía nítidos.

Uso:
    /home/jconza/.venvs/atlas/bin/python guia-whatsapp/imagenes/generar_tarjetas.py --cards 2 3 4 5
    /home/jconza/.venvs/atlas/bin/python guia-whatsapp/imagenes/generar_tarjetas.py --all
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


@dataclass(frozen=True)
class LayoutTier:
    """Nivel tipográfico adaptable para que las 5 viñetas quepan sin corte."""

    title_size: int
    title_lh: float
    body_size: int
    body_lh: float
    pad_v: float
    title_gap: float


LAYOUT_TIERS: tuple[LayoutTier, ...] = (
    # Nivel 0: idéntico a la tarjeta 1 aprobada
    LayoutTier(title_size=31, title_lh=37.0, body_size=26, body_lh=35.0, pad_v=24.0, title_gap=10.0),
    LayoutTier(title_size=29, title_lh=35.0, body_size=24, body_lh=32.0, pad_v=20.0, title_gap=8.0),
    LayoutTier(title_size=27, title_lh=33.0, body_size=23, body_lh=30.0, pad_v=17.0, title_gap=7.0),
    LayoutTier(title_size=26, title_lh=31.0, body_size=22, body_lh=28.0, pad_v=15.0, title_gap=6.0),
)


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
    2: CardSpec(
        index=2,
        filename="02_durante.png",
        eyebrow="GUÍA DE RESPUESTA  ·  2 DE 5",
        title_lines=("DURANTE UNA", "INUNDACIÓN"),
        subtitle="Tu vida es primero: aléjate del agua y de la corriente",
        items=(
            ActionItem(
                number=1,
                title="Evacúa a tiempo",
                body=(
                    "Ante disposición oficial o peligro inminente, lleva tu mochila de "
                    "emergencia y dirígete por las rutas establecidas hacia una zona "
                    "segura o albergue (alertasecuador.gob.ec/el_nino)."
                ),
            ),
            ActionItem(
                number=2,
                title="Corta servicios solo si es seguro",
                body=(
                    "Desconecta la energía eléctrica y cierra las llaves de gas y agua "
                    "únicamente cuando pueda hacerse sin ponerse en riesgo."
                ),
            ),
            ActionItem(
                number=3,
                title="NO cruces zonas inundadas",
                body=(
                    "No cruces ríos, quebradas, puentes afectados, calles inundadas "
                    "ni zonas con corrientes de agua, a pie ni en vehículo."
                ),
            ),
            ActionItem(
                number=4,
                title="Si el agua rodea tu vehículo",
                body="Abandónalo y busca un lugar alto si es seguro hacerlo.",
            ),
            ActionItem(
                number=5,
                title="Aléjate del peligro",
                body=(
                    "Mantente lejos de laderas inestables, muros, postes, cables "
                    "eléctricos y árboles con riesgo de caída."
                ),
            ),
        ),
        callout_title="En caso de emergencia, llama gratis al 9-1-1.",
        callout_subtitle="Servicio gratuito disponible 24/7",
        footer_source="Fuentes oficiales: Secretaría Nacional de Gestión de Riesgos (SNGR) y ECU 911",
        footer_urls="alertasecuador.gob.ec/el_nino/recomendaciones  ·  ecu911.gob.ec",
        palette=CardPalette(
            header_bg="#7F1D1D",
            header_wave="#991B1B",
            eyebrow_bg="#B91C1C",
            eyebrow_border="#F87171",
            subtitle_text="#FEE2E2",
            accent="#B91C1C",
            accent_dark="#7F1D1D",
            callout_bg="#FEF2F2",
            callout_border="#B91C1C",
            footer_bg="#450A0A",
            footer_line="#DC2626",
            footer_secondary="#FECACA",
            footer_muted="#FCA5A5",
        ),
    ),
    3: CardSpec(
        index=3,
        filename="03_despues.png",
        eyebrow="GUÍA DE RECUPERACIÓN  ·  3 DE 5",
        title_lines=("DESPUÉS DE UNA", "INUNDACIÓN"),
        subtitle="Regresa con cuidado y cuida la salud de tu familia",
        items=(
            ActionItem(
                number=1,
                title="Vuelve solo con autorización oficial",
                body=(
                    "No regreses a una zona evacuada hasta que las autoridades "
                    "confirmen que es seguro hacerlo."
                ),
            ),
            ActionItem(
                number=2,
                title="Revisa riesgos antes de entrar",
                body=(
                    "Observa si hay grietas o hundimientos. No enciendas la luz ni "
                    "aparatos eléctricos mojados sin revisión técnica."
                ),
            ),
            ActionItem(
                number=3,
                title="Cuida el agua y los alimentos",
                body=(
                    "No consumas agua ni alimentos que hayan estado en contacto con "
                    "aguas de inundación. Consume agua segura (embotellada o hervida)."
                ),
            ),
            ActionItem(
                number=4,
                title="Previene la leptospirosis",
                body=(
                    "Usa botas de caucho si debes transitar o limpiar en zonas "
                    "inundadas y evita contacto directo con agua o tierra contaminada "
                    "con orina o heces de animales. Reporta animales enfermos o muertos."
                ),
            ),
            ActionItem(
                number=5,
                title="Previene el dengue y cuida tu salud",
                body=(
                    "Elimina o lava periódicamente recipientes con agua estancada "
                    "(bota tarrinas y llantas). Si tienes fiebre o malestar, no te "
                    "automediques y acude al centro de salud más cercano."
                ),
            ),
        ),
        callout_title=(
            "Protege a tu familia: no camines descalzo en agua estancada "
            "y no te automediques ante fiebre."
        ),
        callout_subtitle="",
        footer_source="Fuentes oficiales: Ministerio de Salud Pública (MSP) y SNGR",
        footer_urls="salud.gob.ec  ·  alertasecuador.gob.ec/el_nino/recomendaciones",
        palette=CardPalette(
            header_bg="#14532D",
            header_wave="#166534",
            eyebrow_bg="#15803D",
            eyebrow_border="#4ADE80",
            subtitle_text="#DCFCE7",
            accent="#15803D",
            accent_dark="#14532D",
            callout_bg="#ECFDF5",
            callout_border="#15803D",
            footer_bg="#052E16",
            footer_line="#16A34A",
            footer_secondary="#BBF7D0",
            footer_muted="#86EFAC",
        ),
    ),
    4: CardSpec(
        index=4,
        filename="04_mochila.png",
        eyebrow="GUÍA DE PREPARACIÓN  ·  4 DE 5",
        title_lines=("MOCHILA DE", "EMERGENCIA"),
        subtitle="Lista las 24 h y de fácil acceso (para al menos 3 días)",
        items=(
            ActionItem(
                number=1,
                title="Agua y alimentos",
                body=(
                    "Agua potable embotellada para al menos 3 días y alimentos "
                    "no perecibles (enlatados, granos secos)."
                ),
            ),
            ActionItem(
                number=2,
                title="Salud e higiene",
                body=(
                    "Botiquín de primeros auxilios, medicamentos de uso permanente "
                    "con recetas médicas, elementos de apoyo para personas con "
                    "discapacidad y artículos de higiene personal."
                ),
            ),
            ActionItem(
                number=3,
                title="Luz y comunicación",
                body="Linterna, radio portátil y baterías de repuesto.",
            ),
            ActionItem(
                number=4,
                title="Documentos y ropa",
                body=(
                    "Documentos importantes en funda impermeable (con copia digital) "
                    "y muda de ropa."
                ),
            ),
            ActionItem(
                number=5,
                title="Mascotas",
                body="Alimentos, agua, medicamentos y elementos de identificación.",
            ),
        ),
        callout_title=(
            "Prepara la mochila según las necesidades de cada integrante "
            "de tu familia."
        ),
        callout_subtitle="",
        footer_source="Fuente oficial: Secretaría Nacional de Gestión de Riesgos (SNGR)",
        footer_urls=(
            "alertasecuador.gob.ec/el_nino/recomendaciones  ·  "
            "gestionderiesgos.gob.ec/plan-familiar-de-emergencias"
        ),
        palette=CardPalette(
            header_bg="#134E4A",
            header_wave="#115E59",
            eyebrow_bg="#0F766E",
            eyebrow_border="#5EEAD4",
            subtitle_text="#CCFBF1",
            accent="#0F766E",
            accent_dark="#134E4A",
            callout_bg="#F0FDFA",
            callout_border="#0F766E",
            footer_bg="#042F2E",
            footer_line="#14B8A6",
            footer_secondary="#99F6E4",
            footer_muted="#5EEAD4",
        ),
    ),
    5: CardSpec(
        index=5,
        filename="05_estafas_911.png",
        eyebrow="SEGURIDAD Y CANALES OFICIALES  ·  5 DE 5",
        title_lines=("EVITA ESTAFAS Y", "USA BIEN EL 9-1-1"),
        subtitle="Tu ayuda y tu llamada deben llegar a quienes las necesitan",
        items=(
            ActionItem(
                number=1,
                title="Desconfía de fraudes digitales y colectas no verificadas",
                body=(
                    "Verifica siempre la identidad del remitente, desconfía de "
                    "mensajes urgentes, enlaces sospechosos o pedidos de transferencia "
                    "a cuentas personales, y no compartas datos personales o bancarios "
                    "por canales no oficiales."
                ),
            ),
            ActionItem(
                number=2,
                title="Dona solo por canales oficiales",
                body=(
                    "Confirma puntos de acopio y campañas de ayuda únicamente en "
                    "SNGR, municipios/gobernaciones o Cruz Roja Ecuatoriana."
                ),
            ),
            ActionItem(
                number=3,
                title="No difundas rumores",
                body=(
                    "No reenvíes audios, imágenes ni alertas cuya procedencia no haya "
                    "sido verificada; confirma en alertasecuador.gob.ec, "
                    "gestionderiesgos.gob.ec o ecu911.gob.ec."
                ),
            ),
            ActionItem(
                number=4,
                title="Usa los canales reales de emergencia",
                body=(
                    "Llama gratis al 9-1-1 (24/7) o reporta con ubicación GPS desde la "
                    "app oficial ECU 911 (mantén presionado el botón 911 por 3 segundos)."
                ),
            ),
            ActionItem(
                number=5,
                title="Cuida la línea 9-1-1",
                body=(
                    "El ECU 911 y ARCOTEL pueden suspender las líneas que hagan llamadas "
                    "falsas (30 días por afectación leve, 180 días + bloqueo del equipo "
                    "por afectación grave y hasta suspensión definitiva)."
                ),
            ),
        ),
        callout_title=(
            "Verifica primero. Una alerta falsa o una broma al 9-1-1 "
            "pone vidas en riesgo."
        ),
        callout_subtitle="",
        footer_source="Fuentes oficiales: ECU 911, ARCOTEL, SNGR y MINTEL",
        footer_urls=(
            "ecu911.gob.ec · arcotel.gob.ec · "
            "alertasecuador.gob.ec · telecomunicaciones.gob.ec"
        ),
        palette=CardPalette(
            header_bg="#1E1B4B",
            header_wave="#312E81",
            eyebrow_bg="#3730A3",
            eyebrow_border="#818CF8",
            subtitle_text="#E0E7FF",
            accent="#3730A3",
            accent_dark="#1E1B4B",
            callout_bg="#EEF2FF",
            callout_border="#3730A3",
            footer_bg="#0F0D2E",
            footer_line="#4F46E5",
            footer_secondary="#C7D2FE",
            footer_muted="#A5B4FC",
        ),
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


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    weight: str,
    start_size: int,
    min_size: int,
    max_width_px: int,
) -> ImageFont.FreeTypeFont:
    """Reduce el tamaño de fuente paso a paso hasta que el texto quepa en una línea."""
    for size in range(start_size, min_size - 1, -1):
        font = load_font(weight, size)
        if _text_width(draw, text, font) <= max_width_px:
            return font
    raise ValueError(
        f"El texto '{text}' excede {max_width_px / SCALE:.1f} px incluso en tamaño {min_size}."
    )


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

    margin_x = 48.0
    card_w = BASE_WIDTH - 2 * margin_x
    header_max_w = _s(card_w)
    footer_max_w = _s(BASE_WIDTH - 80.0)

    # Tipografías base con ajuste horizontal seguro
    f_eyebrow = _fit_font(draw, spec.eyebrow, "bold", 23, 18, _s(card_w - 60.0))
    widest_title = max(spec.title_lines, key=lambda s: _text_width(draw, s, load_font("black", 76)))
    f_title = _fit_font(draw, widest_title, "black", 76, 56, header_max_w)
    f_subtitle = _fit_font(draw, spec.subtitle, "medium", 31, 22, header_max_w)
    f_num = load_font("black", 36)
    f_pill = load_font("heavy", 26)
    f_callout_title = load_font("black", 31)
    f_callout_sub = load_font("bold", 26)
    f_footer_1 = _fit_font(draw, spec.footer_source, "bold", 24, 17, footer_max_w)
    f_footer_2 = _fit_font(draw, spec.footer_urls, "medium", 22, 15, footer_max_w)
    f_footer_3 = _fit_font(draw, spec.footer_disclaimer, "regular", 20, 14, footer_max_w)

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

    # 2. Medición dinámica con niveles tipográficos adaptables
    area_top = 428.0
    area_bottom = 1528.0
    min_gap = 16.0
    pad_left = 114.0
    pad_right = 26.0
    pill_gap = 16.0
    pill_h = 52.0
    accent_w = 10.0
    radius = 22.0
    badge_d = 66.0

    text_max_w = _s(card_w - pad_left - pad_right)
    available_h = area_bottom - area_top

    chosen_tier: LayoutTier | None = None
    f_item_title: ImageFont.FreeTypeFont | None = None
    f_item_body: ImageFont.FreeTypeFont | None = None
    layouts: list[tuple[ActionItem, list[str], list[str], float]] = []

    for tier in LAYOUT_TIERS:
        cand_title_font = load_font("heavy", tier.title_size)
        cand_body_font = load_font("regular", tier.body_size)
        cand_layouts: list[tuple[ActionItem, list[str], list[str], float]] = []
        for item in spec.items:
            wrapped_title = _wrap_text(draw, item.title, cand_title_font, text_max_w)
            wrapped_body = _wrap_text(draw, item.body, cand_body_font, text_max_w)
            item_title_h = len(wrapped_title) * tier.title_lh
            body_h = len(wrapped_body) * tier.body_lh
            extra_pill_h = (pill_gap + pill_h) if item.highlight_pill else 0.0
            card_h = (
                tier.pad_v
                + item_title_h
                + tier.title_gap
                + body_h
                + extra_pill_h
                + tier.pad_v
            )
            cand_layouts.append((item, wrapped_title, wrapped_body, card_h))

        total_h = sum(h for _, _, _, h in cand_layouts)
        min_needed_h = total_h + min_gap * max(len(cand_layouts) - 1, 0)
        if min_needed_h <= available_h:
            chosen_tier = tier
            f_item_title = cand_title_font
            f_item_body = cand_body_font
            layouts = cand_layouts
            break

    if chosen_tier is None or f_item_title is None or f_item_body is None:
        raise ValueError(
            f"Desborde vertical en tarjeta {spec.index}: no cabe ni en el nivel más compacto."
        )

    n_cards = len(layouts)
    total_cards_h = sum(h for _, _, _, h in layouts)
    gap = (available_h - total_cards_h) / (n_cards - 1) if n_cards > 1 else 0.0
    gap = min(gap, 30.0)
    used_h = total_cards_h + gap * max(n_cards - 1, 0)
    cur_y = area_top + (available_h - used_h) / 2

    # 3. Dibujar tarjetas numeradas
    for item, wrapped_title, wrapped_body, card_h in layouts:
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

        # Título del punto (envuelto si excede el ancho)
        tx = x0 + pad_left
        ty = y0 + chosen_tier.pad_v
        for t_idx, t_line in enumerate(wrapped_title):
            itb = draw.textbbox((0, 0), t_line, font=f_item_title)
            draw.text(
                (_s(tx) - itb[0], _s(ty + t_idx * chosen_tier.title_lh) - itb[1]),
                t_line,
                font=f_item_title,
                fill=pal.accent_dark,
            )

        # Cuerpo del punto
        by = ty + len(wrapped_title) * chosen_tier.title_lh + chosen_tier.title_gap
        for line_idx, line in enumerate(wrapped_body):
            lb = draw.textbbox((0, 0), line, font=f_item_body)
            draw.text(
                (_s(tx) - lb[0], _s(by + line_idx * chosen_tier.body_lh) - lb[1]),
                line,
                font=f_item_body,
                fill=pal.body_text,
            )

        # Destacado URL (p. ej. Alístate Ecuador)
        if item.highlight_pill:
            py = by + len(wrapped_body) * chosen_tier.body_lh + pill_gap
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

    # 4. Recordatorio destacado (con envoltura y centrado vertical automático)
    callout_y0 = 1554.0
    callout_y1 = 1704.0
    callout_h = callout_y1 - callout_y0
    draw.rounded_rectangle(
        [_s(margin_x), _s(callout_y0), _s(margin_x + card_w), _s(callout_y1)],
        radius=_s(20),
        fill=pal.callout_bg,
        outline=pal.callout_border,
        width=_s(3),
    )

    callout_max_w = _s(card_w - 72.0)
    ct_lines = _wrap_text(draw, spec.callout_title, f_callout_title, callout_max_w)
    cs_lines = (
        _wrap_text(draw, spec.callout_subtitle, f_callout_sub, callout_max_w)
        if spec.callout_subtitle.strip()
        else []
    )
    ct_lh = 40.0
    cs_lh = 34.0
    mid_gap = 14.0 if cs_lines else 0.0
    block_h = len(ct_lines) * ct_lh + mid_gap + len(cs_lines) * cs_lh
    if block_h > callout_h - 24.0:
        raise ValueError(
            f"Desborde vertical en el recuadro destacado de la tarjeta {spec.index}: "
            f"{block_h:.1f} px > {callout_h - 24.0:.1f} px."
        )

    cy = callout_y0 + (callout_h - block_h) / 2
    for line in ct_lines:
        _draw_centered_text(draw, BASE_WIDTH / 2, cy, line, f_callout_title, pal.accent_dark)
        cy += ct_lh
    if cs_lines:
        cy += mid_gap
        for line in cs_lines:
            _draw_centered_text(draw, BASE_WIDTH / 2, cy, line, f_callout_sub, pal.accent)
            cy += cs_lh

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
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--card",
        type=int,
        choices=sorted(CARDS),
        help="Número de una sola tarjeta a generar.",
    )
    group.add_argument(
        "--cards",
        type=int,
        nargs="+",
        choices=sorted(CARDS),
        help="Lista de tarjetas a generar (p. ej. --cards 2 3 4 5).",
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="Genera las 5 tarjetas (1 a 5).",
    )
    args = parser.parse_args(argv)

    if args.all:
        selected = sorted(CARDS)
    elif args.cards:
        selected = args.cards
    elif args.card is not None:
        selected = [args.card]
    else:
        selected = [1]

    for idx in selected:
        output = render_card(CARDS[idx])
        print(f"Generada: {output} ({BASE_WIDTH}x{BASE_HEIGHT})")


if __name__ == "__main__":
    main()
