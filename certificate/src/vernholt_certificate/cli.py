"""Command line: ``uv run make-certificates``.

Writes one PDF with each card as a front page followed by its back page,
the order a duplex printer or print shop expects.

Examples::

    uv run make-certificates                                  # proof: card 001, QR placeholder
    uv run make-certificates --count 60 --url https://github.com/you/repo --bleed
    uv run make-certificates --hand-numbered --url https://github.com/you/repo --bleed
"""

import argparse
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from vernholt_certificate.draw import (
    BLEED,
    CARD_H,
    CARD_W,
    SERIF,
    CardOptions,
    draw_back,
    draw_background,
    draw_front,
    register_fonts,
)

REFERENCE_PREFIX: str = "VS/2027/0223-"


def references(count: int, start: int, hand_numbered: bool) -> list[str]:
    """Build the reference number for every card.

    :param count: How many cards.
    :param start: The first serial number.
    :param hand_numbered: Leave a blank for a pen instead of printing numbers.
    :returns: One reference per card.
    """
    if hand_numbered:
        return [f"{REFERENCE_PREFIX}____"]
    return [f"{REFERENCE_PREFIX}{serial:03d}" for serial in range(start, start + count)]


def write_pdf(path: Path, cards: list[CardOptions], bleed: bool) -> None:
    """Write the cards to a PDF, front then back for each.

    :param path: Where to write.
    :param cards: One entry per card.
    :param bleed: Add 0.125 in of paper color around every edge.
    """
    register_fonts()
    margin: float = BLEED if bleed else 0.0
    canvas = Canvas(str(path), pagesize=(CARD_W + 2 * margin, CARD_H + 2 * margin), initialFontName=SERIF, initialFontSize=9)
    canvas.setTitle("Vernholt Secretariat Certificate of Attendance")
    canvas.setAuthor("Ken W. Alger")
    for card in cards:
        for side in (draw_front, draw_back):
            canvas.translate(margin, margin)
            draw_background(canvas, margin)
            side(canvas, card)
            canvas.showPage()
    canvas.save()


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser.

    :returns: The parser.
    """
    parser = argparse.ArgumentParser(prog="make-certificates", description="Vernholt Secretariat Certificates of Attendance")
    parser.add_argument("--count", type=int, default=1, help="How many numbered cards (default 1).")
    parser.add_argument("--start", type=int, default=1, help="First serial number (default 1).")
    parser.add_argument("--hand-numbered", action="store_true", help="Print one design with a blank for a pen.")
    parser.add_argument("--url", help="QR code target. Without it, the back shows a labeled placeholder.")
    parser.add_argument("--bleed", action="store_true", help="Add 0.125 in bleed for a print shop.")
    parser.add_argument("--out", type=Path, default=Path("certificates.pdf"), help="Output PDF (default certificates.pdf).")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Generate certificates.

    :param argv: Arguments, defaulting to ``sys.argv``.
    :returns: A process exit code.
    """
    args = build_parser().parse_args(argv)
    if args.count < 1:
        build_parser().error("--count must be at least 1")
    cards = [CardOptions(reference=ref, url=args.url) for ref in references(args.count, args.start, args.hand_numbered)]
    write_pdf(args.out, cards, args.bleed)
    print(f"Wrote {len(cards)} card(s), {2 * len(cards)} pages, to {args.out}")
    return 0
