"""Сборка шрифта со знаком белорусского рубля → frontend/src/assets/fonts/byn-sign-{400,700}.woff.

Знак ещё не включён в Unicode, поэтому он лежит в личной области (U+E000), а клиент подключает
шрифт только для этого символа (unicode-range). Запуск: python build_byn_font.py (нужен fonttools).
"""

from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

OUT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "assets" / "fonts"
CODE_POINT = 0xE000
ADVANCE = 660
CAP = 700  # высота прописных как у Nunito
BOWL = 435  # высота чаши


def rect(pen: TTGlyphPen, x0: float, y0: float, x1: float, y1: float) -> None:
    """Прямоугольник по часовой стрелке (контуры с заливкой)."""
    pen.moveTo((x0, y0))
    pen.lineTo((x0, y1))
    pen.lineTo((x1, y1))
    pen.lineTo((x1, y0))
    pen.closePath()


def bowl(pen: TTGlyphPen, x0: float, x_arc: float, y0: float, y1: float, clockwise: bool) -> None:
    """Чаша: прямой участок от x0 до x_arc и полукруг справа (две квадратичные дуги на четверть)."""
    r = (y1 - y0) / 2
    mid = (y0 + y1) / 2
    k = 0.414  # контрольные точки дуги на 45°; средняя точка на кривой подразумевается
    top, right_up = (x_arc + r * k, y1), (x_arc + r, mid + r * k)
    right_down, bottom = (x_arc + r, mid - r * k), (x_arc + r * k, y0)
    pen.moveTo((x0, y0))
    if clockwise:
        pen.lineTo((x0, y1))
        pen.lineTo((x_arc, y1))
        pen.qCurveTo(top, right_up, (x_arc + r, mid))
        pen.qCurveTo(right_down, bottom, (x_arc, y0))
    else:
        pen.lineTo((x_arc, y0))
        pen.qCurveTo(bottom, right_down, (x_arc + r, mid))
        pen.qCurveTo(right_up, top, (x_arc, y1))
        pen.lineTo((x0, y1))
    pen.closePath()


def glyph(t: int):
    """Прописная «Б» с горизонтальной чертой, пересекающей основу. t — толщина штриха."""
    pen = TTGlyphPen(None)
    left = 130
    stem_right = left + t
    x_arc = 340
    bar = round(t * 0.85)
    mid = BOWL / 2
    rect(pen, left, 0, stem_right, CAP)  # основа
    rect(pen, stem_right, CAP - t, 575, CAP)  # верхняя черта
    rect(pen, 25, mid - bar / 2, 385, mid + bar / 2)  # горизонтальная черта
    bowl(pen, left, x_arc, 0, BOWL, clockwise=True)
    bowl(pen, stem_right, x_arc, t, BOWL - t, clockwise=False)
    return pen.glyph()


def build(weight: int, t: int) -> None:
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "bynSign"])
    fb.setupCharacterMap({CODE_POINT: "bynSign"})
    fb.setupGlyf({".notdef": TTGlyphPen(None).glyph(), "bynSign": glyph(t)})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "bynSign": (ADVANCE, 25)})
    fb.setupHorizontalHeader(ascent=1011, descent=-353)
    fb.setupNameTable({"familyName": "BYN Sign", "styleName": "Bold" if weight >= 700 else "Regular"})
    fb.setupOS2(sTypoAscender=1011, sTypoDescender=-353, usWinAscent=1011, usWinDescent=353, usWeightClass=weight)
    fb.setupPost()
    fb.font.flavor = "woff"
    OUT.mkdir(parents=True, exist_ok=True)
    fb.save(OUT / f"byn-sign-{weight}.woff")


if __name__ == "__main__":
    build(400, 84)
    build(700, 124)
