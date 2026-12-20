"""Generates a printable Tamil Keepsake Book PDF with embedded Noto Sans Tamil."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from fpdf import FPDF

FONTS_DIR = Path(__file__).resolve().parent / "fonts"
FONT_REGULAR = FONTS_DIR / "NotoSansTamil-Regular.ttf"
FONT_BOLD = FONTS_DIR / "NotoSansTamil-Bold.ttf"


class KeepsakePDF(FPDF):
    """Warm cream & deep teal PDF keepsake book with HarfBuzz Tamil shaping."""

    def header(self) -> None:
        # Warm cream page canvas (#FFF8F3)
        self.set_fill_color(255, 248, 243)
        self.rect(0, 0, self.w, self.h, style="F")

        # Subtle marigold top accent bar (#E5951A)
        self.set_fill_color(229, 149, 26)
        self.rect(0, 0, self.w, 4, style="F")

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("NotoTamil", style="", size=10)
        self.set_text_color(75, 84, 83)
        self.cell(0, 8, f"Thunai Keepsake Book  ·  Page {self.page_no()}", align="C")


def build_keepsake_pdf(stories: Iterable[dict], elder_name_ta: str = "மீனாட்சி அம்மா") -> bytes:
    """Create a PDF byte stream embedding Noto Sans Tamil for saved stories."""
    if not FONT_REGULAR.is_file() or not FONT_BOLD.is_file():
        raise FileNotFoundError(
            f"Missing Noto Sans Tamil fonts in {FONTS_DIR}"
        )

    pdf = KeepsakePDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.set_margins(left=18, top=18, right=18)

    # Register embedded TTF fonts and enable HarfBuzz complex script shaping for Tamil
    pdf.add_font("NotoTamil", style="", fname=str(FONT_REGULAR))
    pdf.add_font("NotoTamil", style="B", fname=str(FONT_BOLD))
    pdf.set_text_shaping(use_shaping_engine=True)

    pdf.add_page()

    # Deep teal cover/header banner (#003D3A)
    pdf.set_fill_color(0, 61, 58)
    pdf.rect(18, 16, pdf.w - 36, 30, style="F")
    pdf.set_xy(24, 20)
    pdf.set_font("NotoTamil", style="B", size=18)
    pdf.set_text_color(255, 255, 255)
    pdf.multi_cell(pdf.w - 48, 10, f"{elder_name_ta} — நினைவுப் புத்தகம்")

    pdf.set_x(24)
    pdf.set_font("NotoTamil", style="", size=12)
    pdf.set_text_color(255, 238, 225)
    pdf.cell(0, 8, "Meenakshi Amma's Life Stories · Thunai Keepsake Edition")

    pdf.set_y(54)

    story_list = list(stories)
    for story in story_list:
        date_label = str(story.get("date_label", ""))
        title_ta = str(story.get("title_ta", ""))
        body_ta = str(story.get("body_ta", ""))

        # Estimate card height cleanly so a card doesn't split awkwardly across pages
        card_w = pdf.w - 36
        inner_w = card_w - 14

        pdf.set_font("NotoTamil", style="", size=13)
        body_lines = pdf.multi_cell(
            inner_w, 8, body_ta, dry_run=True, output="LINES"
        )
        pdf.set_font("NotoTamil", style="B", size=15)
        title_lines = pdf.multi_cell(
            inner_w, 9, title_ta, dry_run=True, output="LINES"
        )
        card_h = 10 + 7 + (len(title_lines) * 9) + 3 + (len(body_lines) * 8) + 8

        if pdf.get_y() + card_h > pdf.h - 22:
            pdf.add_page()
            pdf.set_y(20)

        top_y = pdf.get_y()
        # White card (#FFFFFF) with outline border (#8A8277)
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(138, 130, 119)
        pdf.set_line_width(0.4)
        pdf.rect(18, top_y, card_w, card_h, style="DF")

        # Left marigold accent stripe
        pdf.set_fill_color(229, 149, 26)
        pdf.rect(18, top_y, 2.5, card_h, style="F")

        pdf.set_xy(25, top_y + 6)
        pdf.set_font("NotoTamil", style="", size=11)
        pdf.set_text_color(0, 61, 58)
        pdf.cell(inner_w, 7, date_label, new_x="LMARGIN", new_y="NEXT")

        pdf.set_x(25)
        pdf.set_font("NotoTamil", style="B", size=15)
        pdf.set_text_color(22, 16, 7)
        pdf.multi_cell(inner_w, 9, title_ta)

        pdf.set_xy(25, pdf.get_y() + 2)
        pdf.set_font("NotoTamil", style="", size=13)
        pdf.set_text_color(22, 16, 7)
        pdf.multi_cell(inner_w, 8, body_ta)

        pdf.set_y(top_y + card_h + 7)

    return bytes(pdf.output())
