"""Helpers for reading applicant spreadsheets and rendering event ID badges."""

import csv
import io
import os

from django.contrib.staticfiles import finders
from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont

NAME_HEADER_HINTS = (
    "full name",
    "complete name",
    "fullname",
    "name of applicant",
    "applicant name",
    "attendee name",
    "participant name",
    "name",
    "applicant",
    "attendee",
    "participant",
)

# Some sheets split the name into two columns instead of one "Full Name"
# column. Those must be combined, otherwise the "Last Name" column would be
# mistaken for the person's name and the first name would come out wrong.
FIRST_NAME_HEADER_HINTS = ("first name", "firstname", "given name")
LAST_NAME_HEADER_HINTS = ("last name", "lastname", "surname", "family name")

EMAIL_HEADER_HINTS = (
    "gmail/email",
    "gmail address",
    "google email",
    "email address",
    "e-mail address",
    "email",
    "e-mail",
    "gmail",
    "mail",
)

ZONE_HEADER_HINTS = (
    "zone / congregation",
    "zone/congregation",
    "congregation",
    "zone",
)

# ID template copied from the uploaded image as `static/images/id.jpg`.
# The Name placeholder is the large blank band at roughly x=288..1344,
# y=656..864 in the 1536 × 1024 JPEG. Only the first name is drawn there;
# no badge number or extra text is added.
BADGE_IMAGE_NAME = "images/id.jpg"
# Blank name band in the 1536 × 1024 source image. Text is top-aligned inside
# this box. The band is tall enough for the fixed 140px name font.
NAME_BOX = (200, 656, 1340, 864)

SOURCE_WIDTH = 1536
SOURCE_HEIGHT = 1024
OUTPUT_WIDTH = 1200
OUTPUT_HEIGHT = 800  # Keep the 3:2 aspect ratio of the new ID image.
NAME_COLOR = "#071F34"
NAME_FONT_SIZE = 140

# Decoded images and fonts are immutable, so they are reused across requests
# and only copied before drawing.
_FONT_CACHE = {}
_TEMPLATE_CACHE = {}


def _find_column(header_row, hints):
    """Return the index of the first column matching one of the hints."""
    if not header_row:
        return None
    normalized = [str(value or "").strip().lower() for value in header_row]
    for hint in hints:
        for index, value in enumerate(normalized):
            if hint == value or hint in value:
                return index
    return None


def _find_name_column(header_row):
    """Return the index of the best full-name column, or None."""
    return _find_column(header_row, NAME_HEADER_HINTS)


def _find_email_column(header_row):
    """Return the index of the Gmail/email column, or None."""
    return _find_column(header_row, EMAIL_HEADER_HINTS)


def _find_zone_column(header_row):
    """Return the index of the Zone / Congregation column, or None."""
    return _find_column(header_row, ZONE_HEADER_HINTS)


def _cell(row, index):
    if index is None or index >= len(row):
        return None
    return row[index]


TITLE_PREFIXES = {
    "bro",
    "dr",
    "fr",
    "hon",
    "mr",
    "mrs",
    "ms",
    "pastor",
    "ps",
    "rev",
    "sis",
}


SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v", "vi"}


def _smart_title(value):
    """Title-case ALL-CAPS or all-lowercase names, but leave mixed case alone.

    Sheets are often typed in caps ("DELA CRUZ, JUAN"), while the badge and the
    account page show "Juan". Normalizing here keeps both places identical.
    """
    words = []
    for word in str(value or "").split():
        if word.isupper() or word.islower():
            words.append(word.title())
        else:
            words.append(word)
    return " ".join(words)


def extract_first_name(value):
    """Pull the first name, keeping a title such as "Ps." with the name."""
    text = " ".join(str(value or "").replace("\u00a0", " ").split())
    if not text:
        return ""

    # Support "Last, First" and "First Last, Jr." as well as "First Last".
    if "," in text:
        before, _, after = text.partition(",")
        after_parts = [
            part.strip()
            for part in after.split(",")
            if part.strip() and part.strip().rstrip(".").lower() not in SUFFIXES
        ]
        if after_parts:
            text = " ".join(after_parts)
        elif before.strip():
            text = before.strip()

    parts = text.split()
    # A stray suffix on its own ("Jr.") is not a first name.
    while parts and parts[0].rstrip(".").lower() in SUFFIXES:
        parts.pop(0)
    if not parts:
        return ""

    first = parts[0]
    title = first.rstrip(".").lower()
    if len(parts) > 1 and (first.endswith(".") or title in TITLE_PREFIXES):
        first = f"{first} {parts[1]}"
    return _smart_title(first)


def format_badge_name(value):
    """Display the badge name in Aa format without losing title spacing."""
    return " ".join(str(value or "").split()).title()


def _read_rows(upload):
    """Return all rows from an uploaded .xlsx/.xlsm/.csv applicant file."""
    upload.seek(0)
    filename = (upload.name or "").lower()
    if filename.endswith(".csv"):
        text = upload.read().decode("utf-8-sig", errors="replace")
        return list(csv.reader(io.StringIO(text)))

    workbook = load_workbook(upload, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        return [list(row) for row in sheet.iter_rows(values_only=True)]
    finally:
        workbook.close()


def read_attendees(upload):
    """Read name and email details from an uploaded applicant file.

    Returns a list of dicts with ``full_name``, ``first_name``, ``email`` and
    ``zone_congregation``. Both ``First Last`` and ``Last, First`` full-name
    formats are supported.
    """
    rows = _read_rows(upload)
    if not rows:
        return []

    header = rows[0]
    name_column = _find_name_column(header)
    first_column = _find_column(header, FIRST_NAME_HEADER_HINTS)
    last_column = _find_column(header, LAST_NAME_HEADER_HINTS)
    email_column = _find_email_column(header)
    zone_column = _find_zone_column(header)

    name_header = str(_cell(header, name_column) or "").strip().lower()
    # Combine separate "First Name" / "Last Name" columns unless the file also
    # has a real full-name column.
    split_names = (
        first_column is not None
        and last_column is not None
        and first_column != last_column
        and "full" not in name_header
        and "complete" not in name_header
    )

    has_header = (
        name_column is not None
        or first_column is not None
        or last_column is not None
        or email_column is not None
        or zone_column is not None
    )
    data_rows = rows[1:] if has_header else rows
    if name_column is None:
        name_column = 0

    attendees = []
    for row in data_rows:
        if split_names:
            first_part = str(_cell(row, first_column) or "").strip()
            last_part = str(_cell(row, last_column) or "").strip()
            full_name = " ".join(part for part in (first_part, last_part) if part)
        else:
            full_name = str(_cell(row, name_column) or "").strip()
        first_name = extract_first_name(full_name)
        if not first_name:
            continue
        email = str(_cell(row, email_column) or "").strip() if email_column is not None else ""
        zone_congregation = (
            str(_cell(row, zone_column) or "").strip() if zone_column is not None else ""
        )
        attendees.append(
            {
                "full_name": full_name,
                "first_name": first_name,
                "email": email,
                "zone_congregation": zone_congregation,
            }
        )
    return attendees


def read_first_names(upload):
    """Backward-compatible helper returning only the extracted first names."""
    return [attendee["first_name"] for attendee in read_attendees(upload)]


def _font(size, bold=True):
    # Fonts are cached per size: rebuilding a Truetype object for every name
    # and every shrink step is measurable on a badge page with hundreds of IDs.
    key = (size, bold)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached

    # Prefer the bundled open-source font so badges render identically on
    # Windows, Linux, and Vercel. Windows fonts remain as local fallbacks.
    bundled_name = "fonts/DejaVuSans-Bold.ttf" if bold else "fonts/DejaVuSans.ttf"
    bundled_path = finders.find(bundled_name)
    if bundled_path:
        font = ImageFont.truetype(bundled_path, size)
        _FONT_CACHE[key] = font
        return font

    candidates = (
        [
            r"C:\Windows\Fonts\seguisb.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\georgiab.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\georgia.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            font = ImageFont.truetype(path, size)
            _FONT_CACHE[key] = font
            return font
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _fit_font(draw, text, max_width, max_height):
    """Return the 140px bold font, shrinking only if the name cannot fit."""
    for size in range(NAME_FONT_SIZE, 11, -2):
        font = _font(size, bold=True)
        box = draw.textbbox((0, 0), text, font=font)
        if box[2] - box[0] <= max_width and box[3] - box[1] <= max_height:
            return font
    return _font(12, bold=True)


def render_badge(event_id, optimize=False):
    """Return PNG bytes for one event ID badge using the conference artwork.

    ``optimize`` trades a little speed for a slightly smaller file; the bulk
    ZIP download uses it, interactive pages do not.
    """
    image = _draw_badge(event_id)
    output = io.BytesIO()
    # compress_level 6 is ~4x faster than optimize=True for a very small size
    # difference; badge pages render many images at once.
    image.save(output, format="PNG", compress_level=6, optimize=optimize)
    return output.getvalue()


def render_badge_thumbnail(event_id, width=480):
    """Return a small JPEG preview of one badge for the badge grid.

    The full 1200x800 PNG is ~500 KB, so a page with hundreds of badges would
    pull tens of megabytes. The grid only needs a few hundred pixels.
    """
    image = _draw_badge(event_id)
    height = round(image.height * width / image.width)
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=85, optimize=True, progressive=True)
    return output.getvalue()


def badge_cache_key(event_id):
    """Return a short value that changes when the name or template changes."""
    path = finders.find(BADGE_IMAGE_NAME)
    mtime = os.path.getmtime(path) if path else 0
    return f"{event_id.pk}:{event_id.first_name}:{mtime}"


def _draw_badge(event_id):
    """Return a freshly drawn 1200x800 badge image."""
    theme_path = finders.find(BADGE_IMAGE_NAME)
    if not theme_path:
        raise FileNotFoundError(f"Missing static/{BADGE_IMAGE_NAME}")

    image = _load_badge_template(theme_path)
    draw = ImageDraw.Draw(image)

    scale_x = OUTPUT_WIDTH / SOURCE_WIDTH
    scale_y = OUTPUT_HEIGHT / SOURCE_HEIGHT
    left, top, right, bottom = NAME_BOX
    box = (
        left * scale_x,
        top * scale_y,
        right * scale_x,
        bottom * scale_y,
    )

    # Aa format: capitalize the first name only. No full name, no badge number.
    name = format_badge_name(event_id.first_name)
    font = _fit_font(draw, name, box[2] - box[0] - 20, box[3] - box[1] - 8)
    text_box = draw.textbbox((0, 0), name, font=font)
    text_width = text_box[2] - text_box[0]
    x = (box[0] + box[2] - text_width) / 2 - text_box[0]
    # Top-align with a small inset so the name stays high even when the box is
    # tall or the font size is increased.
    y = box[1] + 4 - text_box[1]
    draw.text((x, y), name, font=font, fill=NAME_COLOR)
    return image


def _load_badge_template(path):
    """Return a private copy of the resized badge template.

    Opening and resizing the 1536x1024 JPEG costs ~40 ms on every badge, which
    adds up quickly on the preview and print pages.
    """
    mtime = os.path.getmtime(path)
    cached = _TEMPLATE_CACHE.get(path)
    if cached and cached[0] == mtime:
        return cached[1].copy()
    image = Image.open(path).convert("RGB")
    image = image.resize((OUTPUT_WIDTH, OUTPUT_HEIGHT), Image.Resampling.LANCZOS)
    _TEMPLATE_CACHE[path] = (mtime, image)
    return image.copy()
