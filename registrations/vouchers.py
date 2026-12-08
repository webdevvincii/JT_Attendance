"""Render attendance voucher cut-sheets as downloadable PDFs."""

import io
import hashlib

from django.contrib.staticfiles import finders
from PIL import Image, ImageDraw, ImageFont

# The sheet mirrors the printable HTML layout: 5 columns x 20 rows of slips on
# one portrait page. Rendering it at 150 DPI keeps the codes crisp when printed
# and matches the certificate PDF resolution.
DPI = 150
PX_PER_MM = DPI / 25.4
MARGIN_MM = 8
GAP_MM = 1.2
SLIP_HEIGHT_MM = 11.5
COLUMNS = 5
ROWS = 20
PER_PAGE = COLUMNS * ROWS

PAGE_SIZES_MM = {
    "a4": (210, 297),
    "letter": (215.9, 279.4),
}

INK = "#071F34"
CODE_FONT_SIZE = round(11 * DPI / 72)
LABEL_FONT_SIZE = round(6 * DPI / 72)

# Fonts are immutable and are reused for the life of the process.
_FONT_CACHE = {}


def _font(name, size):
    key = (name, size)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    path = finders.find(f"fonts/{name}")
    font = ImageFont.truetype(path, size) if path else ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _dashed_rect(draw, box, dash=5, gap=3, fill=INK, width=1):
    """Draw a cut-line rectangle, matching the dashed borders on the web sheet."""
    left, top, right, bottom = box
    step = dash + gap
    for x in range(left, right, step):
        end = min(x + dash, right)
        draw.line((x, top, end, top), fill=fill, width=width)
        draw.line((x, bottom, end, bottom), fill=fill, width=width)
    for y in range(top, bottom, step):
        end = min(y + dash, bottom)
        draw.line((left, y, left, end), fill=fill, width=width)
        draw.line((right, y, right, end), fill=fill, width=width)


def _render_page(codes, day, paper):
    """Render one portrait page with up to 100 voucher slips."""
    width_mm, height_mm = PAGE_SIZES_MM[paper]
    page = Image.new(
        "RGB", (round(width_mm * PX_PER_MM), round(height_mm * PX_PER_MM)), "white"
    )
    draw = ImageDraw.Draw(page)

    margin = MARGIN_MM * PX_PER_MM
    gap = GAP_MM * PX_PER_MM
    slip_width = (page.width - 2 * margin - gap * (COLUMNS - 1)) / COLUMNS
    slip_height = SLIP_HEIGHT_MM * PX_PER_MM
    code_font = _font("DejaVuSans-Bold.ttf", CODE_FONT_SIZE)
    label_font = _font("DejaVuSans.ttf", LABEL_FONT_SIZE)

    for index, code in enumerate(codes):
        column = index % COLUMNS
        row = index // COLUMNS
        left = margin + column * (slip_width + gap)
        top = margin + row * (slip_height + gap)
        right = left + slip_width
        bottom = top + slip_height
        _dashed_rect(draw, (round(left), round(top), round(right), round(bottom)))

        centre_x = (left + right) / 2
        draw.text(
            (centre_x, top + slip_height * 0.38),
            code,
            font=code_font,
            fill=INK,
            anchor="mm",
        )
        draw.text(
            (centre_x, top + slip_height * 0.72),
            f"JESUS TOUCH · DAY {day}",
            font=label_font,
            fill=INK,
            anchor="mm",
        )

    if not codes:
        draw.text(
            (page.width / 2, page.height / 2),
            "No vouchers generated yet.",
            font=_font("DejaVuSans.ttf", round(12 * DPI / 72)),
            fill="#64748B",
            anchor="mm",
        )

    return page


def render_voucher_sheet_pdf(vouchers, day, paper="a4"):
    """Return PDF bytes for the day's voucher cut-sheet pages."""
    if paper not in PAGE_SIZES_MM:
        paper = "a4"
    codes = [getattr(voucher, "code", str(voucher)) for voucher in vouchers]
    chunks = [codes[i:i + PER_PAGE] for i in range(0, len(codes), PER_PAGE)] or [[]]

    pages = [_render_page(chunk, day, paper) for chunk in chunks]
    output = io.BytesIO()
    pages[0].save(
        output,
        format="PDF",
        resolution=DPI,
        save_all=True,
        append_images=pages[1:],
    )
    return output.getvalue()


def voucher_sheet_cache_key(vouchers, day, paper):
    """Return a value that changes whenever the day's codes or paper change."""
    codes = "|".join(getattr(voucher, "code", str(voucher)) for voucher in vouchers)
    digest = hashlib.sha1(codes.encode("utf-8")).hexdigest()[:16]
    return f"vouchers:{day}:{paper}:{len(vouchers)}:{digest}"
