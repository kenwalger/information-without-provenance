"""Drawing the certificate with ReportLab.

The layout mirrors the design canvas artboards (576 x 384 CSS px, which is
exactly 6 x 4 in). Coordinates here are in points from the card's
bottom-left corner: 1 CSS px = 0.75 pt, and the card is 432 x 288 pt.
"""

from dataclasses import dataclass
from importlib.resources import as_file, files
from pathlib import Path

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

CARD_W: float = 432.0
"""Card width in points (6 in)."""

CARD_H: float = 288.0
"""Card height in points (4 in)."""

BLEED: float = 9.0
"""Bleed on each edge in points (0.125 in)."""

PAPER = HexColor("#F3EFE4")
INK = HexColor("#1E2638")
MUTED = HexColor("#4E5463")
ACCENT = HexColor("#8A2B2B")

SERIF, SERIF_BOLD, SERIF_ITALIC = "Caslon", "Caslon-Bold", "Caslon-Italic"
MONO, MONO_BOLD = "PlexMono", "PlexMono-SemiBold"

_FONTS: dict[str, str] = {
    SERIF: "LibreCaslonText-Regular.ttf",
    SERIF_BOLD: "LibreCaslonText-Bold.ttf",
    SERIF_ITALIC: "LibreCaslonText-Italic.ttf",
    MONO: "IBMPlexMono-Regular.ttf",
    MONO_BOLD: "IBMPlexMono-SemiBold.ttf",
}


def _asset(name: str) -> Path:
    """Locate a bundled asset on disk.

    :param name: Path relative to the package's ``assets`` folder.
    :returns: A filesystem path to the asset.
    """
    with as_file(files("vernholt_certificate") / "assets" / name) as path:
        return Path(path)


def register_fonts() -> None:
    """Register the bundled Open Font License fonts with ReportLab, once."""
    registered: set[str] = set(pdfmetrics.getRegisteredFontNames())
    for name, filename in _FONTS.items():
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(_asset(f"fonts/{filename}"))))


@dataclass(frozen=True)
class CardOptions:
    """Everything that varies between printed cards.

    :param reference: The reference number printed on the front.
    :param url: Where the QR code points, or ``None`` for a labeled placeholder.
    :param event: The event name.
    :param date: The event date as printed.
    """

    reference: str
    url: str | None = None
    event: str = "Global AI Seattle"
    date: str = "23 February 2027"


def _px(value: float) -> float:
    """Convert design-canvas CSS pixels to points.

    :param value: A length in CSS px.
    :returns: The same length in points.
    """
    return value * 0.75


def _from_top(px_from_top: float) -> float:
    """Convert a distance from the card's top edge (CSS px) to a y coordinate in points.

    :param px_from_top: Distance from the top edge in CSS px.
    :returns: The y coordinate from the bottom edge in points.
    """
    return CARD_H - _px(px_from_top)


def _spaced(canvas: Canvas, x: float, y: float, text: str, font: str, size: float, spacing: float) -> None:
    """Draw letter-spaced text, the way the design's small caps headers are set.

    :param canvas: The canvas to draw on.
    :param x: Left edge in points.
    :param y: Baseline in points.
    :param text: The text.
    :param font: A registered font name.
    :param size: Font size in points.
    :param spacing: Extra space between characters in points.
    """
    canvas.saveState()  # character spacing persists in PDF text state; keep it scoped
    obj = canvas.beginText(x, y)
    obj.setFont(font, size)
    obj.setCharSpace(spacing)
    obj.textOut(text)
    canvas.drawText(obj)
    canvas.restoreState()


def _fit_size(text: str, font: str, preferred: float, max_width: float, minimum: float = 6.5) -> float:
    """Pick the largest font size, up to ``preferred``, at which text fits a width.

    :param text: The text.
    :param font: A registered font name.
    :param preferred: The size to use when it fits.
    :param max_width: The available width in points.
    :param minimum: Never go below this size.
    :returns: The chosen size in points.
    """
    width: float = pdfmetrics.stringWidth(text, font, preferred)
    if width <= max_width:
        return preferred
    return max(minimum, preferred * max_width / width)


def url_lines(url: str, max_width: float) -> list[tuple[str, float]]:
    """Fit a URL into a narrow column: one line if it fits, else split after a slash.

    :param url: The URL as it should be shown.
    :param max_width: The column width in points.
    :returns: One or two ``(text, font size)`` pairs sharing one size.
    """
    if pdfmetrics.stringWidth(url, MONO, 8) <= max_width:
        return [(url, _fit_size(url, MONO, 9, max_width))]
    cut: int = url.rfind("/", 0, len(url) - 1) + 1
    if cut <= 0:
        return [(url, _fit_size(url, MONO, 9, max_width))]
    parts: list[str] = [url[:cut], url[cut:]]
    size: float = min(_fit_size(part, MONO, 8.5, max_width) for part in parts)
    return [(part, size) for part in parts]


def draw_background(canvas: Canvas, bleed: float) -> None:
    """Fill the page, bleed included, with paper color.

    :param canvas: The canvas, already translated so (0, 0) is the card's corner.
    :param bleed: Bleed on each edge in points.
    """
    canvas.setFillColor(PAPER)
    canvas.rect(-bleed, -bleed, CARD_W + 2 * bleed, CARD_H + 2 * bleed, stroke=0, fill=1)


def draw_front(canvas: Canvas, options: CardOptions) -> None:
    """Draw the front: the certificate itself.

    :param canvas: The canvas, translated to the card's corner.
    :param options: What to print.
    """
    left: float = _px(40)
    right: float = CARD_W - _px(40)
    canvas.drawImage(str(_asset("seal.png")), left, _from_top(94), _px(60), _px(60), mask="auto")
    canvas.setFillColor(INK)
    _spaced(canvas, _px(114), _from_top(60), "THE VERNHOLT SECRETARIAT", SERIF_BOLD, 12, 1.9)
    canvas.setFillColor(MUTED)
    canvas.setFont(SERIF_ITALIC, 9)
    canvas.drawString(_px(114), _from_top(76), "Office of the Public Register")

    canvas.setStrokeColor(INK)
    canvas.setLineWidth(1.5)
    canvas.line(left, _from_top(106), right, _from_top(106))
    canvas.setLineWidth(0.75)
    canvas.line(left, _from_top(110), right, _from_top(110))

    canvas.setFillColor(INK)
    canvas.setFont(SERIF, 21)
    canvas.drawString(left, _from_top(148), "Certificate of Attendance")

    rows: list[tuple[str, str, bool]] = [
        ("Reference", options.reference, False),
        ("Event", options.event, False),
        ("Date", options.date, False),
        ("Attendance status", "SELF-REPORTED", True),
        ("Verification status", "UNKNOWN", True),
    ]
    value_x: float = _px(208)
    value_end: float = _px(400)
    canvas.setDash(1, 1.5)
    canvas.setLineWidth(0.6)
    for index, (label, value, strong) in enumerate(rows):
        baseline: float = _from_top(180 + index * 23)
        canvas.setFillColor(MUTED)
        canvas.setFont(MONO, 9.4)
        canvas.drawString(left, baseline, label)
        canvas.setFillColor(INK)
        canvas.setFont(MONO_BOLD if strong else MONO, 9.4)
        canvas.drawString(value_x, baseline, value)
        canvas.setStrokeColor(MUTED)
        canvas.line(value_x, baseline - 3.5, value_end, baseline - 3.5)
    canvas.setDash()

    canvas.drawImage(str(_asset("stamp-pending.png")), _px(386), _from_top(262), _px(172), _px(107), mask="auto")

    canvas.setFillColor(MUTED)
    canvas.setFont(SERIF_ITALIC, 9)
    canvas.drawString(left, _from_top(350), "This certificate certifies nothing. Verification is subject to Register availability.")


def _draw_qr(canvas: Canvas, url: str | None, x: float, y: float, size: float) -> None:
    """Draw a QR code for a URL, or a labeled placeholder when there is none.

    :param canvas: The canvas.
    :param url: The QR target, or ``None``.
    :param x: Left edge in points.
    :param y: Bottom edge in points.
    :param size: Side length in points.
    """
    if url is None:
        canvas.setStrokeColor(MUTED)
        canvas.setLineWidth(1.1)
        canvas.setDash(3, 2)
        canvas.rect(x, y, size, size, stroke=1, fill=0)
        canvas.setDash()
        canvas.setFillColor(MUTED)
        canvas.setFont(MONO, 9)
        canvas.drawCentredString(x + size / 2, y + size / 2 - 3, "QR code")
        return
    widget = QrCodeWidget(url, barLevel="M", barFillColor=INK, barBorder=0)
    left, bottom, right, top = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (right - left), 0, 0, size / (top - bottom), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, canvas, x, y)


def draw_back(canvas: Canvas, options: CardOptions) -> None:
    """Draw the back: the reference card people keep.

    :param canvas: The canvas, translated to the card's corner.
    :param options: What to print.
    """
    left: float = _px(40)
    right: float = CARD_W - _px(40)

    canvas.setFillColor(INK)
    _spaced(canvas, left, _from_top(44), "REFERENCE CARD", SERIF_BOLD, 9, 1.45)
    canvas.setFillColor(MUTED)
    canvas.setFont(SERIF_ITALIC, 9)
    canvas.drawRightString(right, _from_top(44), "Information Without Provenance Is Just Gossip")
    canvas.setStrokeColor(INK)
    canvas.setLineWidth(0.75)
    canvas.line(left, _from_top(53), right, _from_top(53))

    canvas.setFillColor(INK)
    canvas.setFont(SERIF_BOLD, 12)
    canvas.drawString(left, _from_top(80), "Five kinds of nothing")
    states: list[tuple[str, str]] = [
        ("FOUND", "We hold a copy."),
        ("NOT_FOUND", "Absent, per this source, at this time."),
        ("UNAUTHORIZED", "Existence is not disclosed."),
        ("WITHHELD", "It exists. We may not see it."),
        ("UNKNOWN", "Couldn't check. Never report as absent."),
    ]
    for index, (state, meaning) in enumerate(states):
        baseline: float = _from_top(101 + index * 20.5)
        canvas.setFillColor(ACCENT if state == "UNKNOWN" else INK)
        canvas.setFont(MONO_BOLD, 9)
        canvas.drawString(left, baseline, state)
        canvas.setFillColor(INK)
        canvas.setFont(SERIF, 9)
        canvas.drawString(_px(154), baseline, meaning)

    qr_size: float = _px(92)
    centre: float = _px(470)
    _draw_qr(canvas, options.url, centre - qr_size / 2, _from_top(154), qr_size)
    canvas.setFillColor(INK)
    canvas.setFont(SERIF_BOLD, 9)
    canvas.drawCentredString(centre, _from_top(169), "Verify this certificate")
    shown_url: str = options.url.removeprefix("https://").removeprefix("http://") if options.url else "[DEMO REPO URL]"
    canvas.setFillColor(MUTED)
    for index, line in enumerate(url_lines(shown_url, _px(128))):
        canvas.setFont(MONO, line[1])
        canvas.drawCentredString(centre, _from_top(182 + index * 11), line[0])

    canvas.setStrokeColor(INK)
    canvas.line(left, _from_top(232), right, _from_top(232))
    canvas.setFillColor(INK)
    canvas.setFont(SERIF_BOLD, 9.75)
    canvas.drawString(left, _from_top(251), "Three patterns")
    patterns: list[str] = [
        "1. Know which kind of record you're holding.",
        "2. Model absence explicitly. Never collapse it into null.",
        "3. Boundary outside the model. Anchor outside the custodian.",
    ]
    canvas.setFont(SERIF, 9)
    for index, line in enumerate(patterns):
        canvas.drawString(left, _from_top(269 + index * 16), line)

    canvas.setFillColor(MUTED)
    canvas.setFont(SERIF_ITALIC, 9)
    canvas.drawString(left, _from_top(352), "The Register is down for maintenance. The repository is not.")
    canvas.setFont(MONO, 9)
    canvas.drawRightString(right, _from_top(352), "Ken W. Alger")
