"""Render completion certificates for attendees who finished both days."""

import io
import os

from django.contrib.staticfiles import finders
from PIL import Image, ImageDraw, ImageFont

from .id_cards import _smart_title

# Certificate template copied from the uploaded artwork as
# `static/images/certificate.jpg` (2000 x 1414, same layout as the original
# 1491 x 1055 certificate with signature added).
CERTIFICATE_IMAGE_NAME = "images/certificate.jpg"

# Blank name band above the long rule. Coordinates are in the original
# 1491x1055 layout space; render_certificate() scales them to the actual image.
NAME_BOX = (217, 420, 1276, 506)
NAME_COLOR = "#0F1A3E"
NAME_FONT_MAX = 72
NAME_FONT_MIN = 18
NAME_SIDE_PADDING = 24
NAME_BOTTOM_GAP = 8
NAME_LINE_GAP = 8

# A4 landscape at 150 DPI, used for the PDF download.
PDF_SIZE = (1754, 1240)
PDF_DPI = 150

# The template image is decoded once per process and copied per request.
# The bytes are immutable; only the copy is drawn on.
_TEMPLATE_CACHE = {}


def attendee_full_name(user):
    """Return the best available full name for a user, without changing case."""
    profile = getattr(user, "attendee_profile", None)
    name = (getattr(profile, "full_name", "") or "").strip()
    if not name:
        name = user.get_full_name().strip()
    if not name:
        name = (user.first_name or "").strip()
    if not name:
        name = user.username
    return " ".join(name.split())


def certificate_display_name(user):
    """Return the title-cased full name printed on the certificate."""
    return attendee_full_name(user).title()


def certificate_name_for_manual(name):
    """Clean a manually typed certificate name for display.

    Mixed-case names (e.g. "McDonald") are kept as typed; ALL-CAPS or all
    lowercase input is title-cased the same way imported attendee names are.
    """
    return _smart_title(" ".join(str(name or "").split()))



def _font(size):
    # Prefer the bundled font so output is identical on Windows, Linux, Vercel.
    for name in ("fonts/DejaVuSans-Bold.ttf", "fonts/DejaVuSans.ttf"):
        path = finders.find(name)
        if path:
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _wrap_text(draw, text, font, max_width):
    """Wrap text into lines that fit max_width, keeping whole words."""
    words = text.split()
    if not words:
        return [""]

    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _fit_lines(draw, text, max_width, max_height):
    """Shrink the font until the wrapped name fits the name box."""
    for size in range(NAME_FONT_MAX, NAME_FONT_MIN - 1, -2):
        font = _font(size)
        lines = _wrap_text(draw, text, font, max_width)
        boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
        heights = [box[3] - box[1] for box in boxes]
        total_height = sum(heights) + NAME_LINE_GAP * (len(lines) - 1)
        if all((box[2] - box[0]) <= max_width for box in boxes) and (
            total_height <= max_height
        ):
            return font, lines, boxes, heights
    font = _font(NAME_FONT_MIN)
    lines = _wrap_text(draw, text, font, max_width)
    boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
    heights = [box[3] - box[1] for box in boxes]
    return font, lines, boxes, heights


def _load_template(path):
    """Return a private copy of the certificate template.

    Decoding the JPEG costs ~15 ms per render, so the decoded image is kept in
    memory and keyed by the file's modification time. Replacing
    ``static/images/certificate.jpg`` still takes effect immediately.
    """
    mtime = os.path.getmtime(path)
    cached = _TEMPLATE_CACHE.get(path)
    if cached and cached[0] == mtime:
        return cached[1].copy()
    image = Image.open(path).convert("RGB")
    _TEMPLATE_CACHE[path] = (mtime, image)
    return image.copy()


def render_certificate(user):
    """Return a rendered certificate image for one attendee."""
    return render_certificate_name(certificate_display_name(user))


def render_certificate_name(name):
    """Return a rendered certificate image for an arbitrary display name."""
    theme_path = finders.find(CERTIFICATE_IMAGE_NAME)
    if not theme_path:
        raise FileNotFoundError(f"Missing static/{CERTIFICATE_IMAGE_NAME}")

    image = _load_template(theme_path)

    draw = ImageDraw.Draw(image)

    width, height = image.size
    scale_x = width / 1491
    scale_y = height / 1055

    left = NAME_BOX[0] * scale_x
    top = NAME_BOX[1] * scale_y
    right = NAME_BOX[2] * scale_x
    bottom = NAME_BOX[3] * scale_y

    box_width = right - left - NAME_SIDE_PADDING * 2
    box_height = bottom - top - NAME_BOTTOM_GAP

    font, lines, boxes, heights = _fit_lines(draw, name, box_width, box_height)

    total_height = sum(heights) + NAME_LINE_GAP * (len(lines) - 1)
    y = bottom - total_height
    for line, box, line_height in zip(lines, boxes, heights):
        x = (left + right - (box[2] - box[0])) / 2 - box[0]
        text_y = y - box[1]
        draw.text((x, text_y), line, font=font, fill=NAME_COLOR)
        y += line_height + NAME_LINE_GAP

    return image


def _png_bytes(image):
    output = io.BytesIO()
    # compress_level 6 is the default and roughly 4x faster than optimize=True
    # for a barely smaller file.
    image.save(output, format="PNG", compress_level=6)
    return output.getvalue()


def render_certificate_png(user):
    """Return PNG bytes for one certificate."""
    return _png_bytes(render_certificate(user))


def render_name_png(name):
    """Return PNG bytes for a manually typed certificate name."""
    return _png_bytes(render_certificate_name(certificate_name_for_manual(name)))


def render_certificate_jpeg(user):
    """Return a print-quality JPEG for the browser print sheet.

    A 1491x1055 PNG is ~1 MB while the same artwork as a high-quality JPEG is
    roughly a quarter of that, which matters when printing a full room.
    """
    output = io.BytesIO()
    render_certificate(user).save(
        output, format="JPEG", quality=92, optimize=True, progressive=True
    )
    return output.getvalue()


def _pdf_bytes(image):
    output = io.BytesIO()
    image = image.resize(PDF_SIZE, Image.Resampling.LANCZOS)
    image.save(output, format="PDF", resolution=PDF_DPI)
    return output.getvalue()


def render_certificate_pdf(user):
    """Return an A4 landscape PDF for one certificate."""
    return _pdf_bytes(render_certificate(user))


def render_name_pdf(name):
    """Return an A4 landscape PDF for a manually typed certificate name."""
    return _pdf_bytes(render_certificate_name(certificate_name_for_manual(name)))


def _template_mtime():
    path = finders.find(CERTIFICATE_IMAGE_NAME)
    return os.path.getmtime(path) if path else 0


def certificate_cache_key(user):
    """Return a short value that changes when the name or template changes."""
    return f"{user.pk}:{certificate_display_name(user)}:{_template_mtime()}"


def manual_certificate_cache_key(name):
    """Return a short value that changes when the manual name or template changes."""
    return f"manual:{certificate_name_for_manual(name)}:{_template_mtime()}"

