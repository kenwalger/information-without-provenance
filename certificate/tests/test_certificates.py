"""Tests for the certificate generator."""

from pathlib import Path

import pytest
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import stringWidth

from vernholt_certificate.cli import main, references
from vernholt_certificate.draw import MONO, register_fonts, url_lines


def test_references_are_numbered_and_padded() -> None:
    assert references(3, 1, False) == ["VS/2027/0223-001", "VS/2027/0223-002", "VS/2027/0223-003"]


def test_hand_numbered_is_one_blank_design() -> None:
    assert references(60, 1, True) == ["VS/2027/0223-____"]


def test_long_urls_split_and_fit_the_column() -> None:
    register_fonts()
    lines = url_lines("github.com/kenwalger/vernholt-evidence-demo", 96.0)
    assert [text for text, _ in lines] == ["github.com/kenwalger/", "vernholt-evidence-demo"]
    assert all(stringWidth(text, MONO, size) <= 96.0 for text, size in lines)


@pytest.mark.parametrize(
    ("args", "pages"),
    [([], 2), (["--count", "3", "--bleed"], 6), (["--hand-numbered", "--url", "https://example.org/repo"], 2)],
)
def test_pdf_has_front_and_back_per_card(args: list[str], pages: int, tmp_path: Path) -> None:
    out: Path = tmp_path / "cards.pdf"
    assert main([*args, "--out", str(out)]) == 0
    reader = PdfReader(out)
    assert len(reader.pages) == pages
    text: str = reader.pages[0].extract_text() + reader.pages[1].extract_text()
    assert "Certificate of Attendance" in text
    assert "Five kinds of nothing" in text
