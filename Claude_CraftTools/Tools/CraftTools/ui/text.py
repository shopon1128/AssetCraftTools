"""画像に焼き込む文字(フォントの読み込み・幅に合わせた大きさ・見た目の中心そろえ・字形の有無の照合).

PandoraJack の教訓: フォントに無い文字(「〜」など)は、エラーにならず □ で描かれる。描く前に照合して止める。
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from image.color import Color

FIT_PROBE_SIZE = 100  # 幅に合わせる大きさを求めるときに、一度測る文字の大きさ(px)
CENTER_PROBE_SIZE = 1000  # 見た目の外接矩形を測る大きさ(大きいほど丸めの誤差が小さい)
# フォントに無いはずの文字(私用領域の先頭)。無い文字は、どれも「字形が無い印」と同じ形で描かれるので、これと比べる
MISSING_GLYPH_PROBE = ""


@cache
def load_font(path: str | Path, size: int, variation: str = "") -> ImageFont.FreeTypeFont:
    """フォントを読み込む。variation は可変フォントの名前付きの太さ("Bold" など)。同じ指定は使い回す."""
    font = ImageFont.truetype(str(path), size)
    if variation:
        font.set_variation_by_name(variation)
    return font


def text_width(font: ImageFont.FreeTypeFont, text: str) -> float:
    """文字列の送り幅(px)。RGBA の画像に描くときと同じ測り方."""
    return ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(text, font=font)


def fit_font_size(font_path: str | Path, text: str, width: float, variation: str = "") -> int:
    """text の送り幅がほぼ width(px)になる文字の大きさ。描く処理と検証で同じ値を使う."""
    probe_width = text_width(load_font(font_path, FIT_PROBE_SIZE, variation), text)
    return int(FIT_PROBE_SIZE * width / probe_width)


def draw_text_centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    cx: float,
    cy: float,
    height: float,
    max_width: float,
    fill: Color,
    font_path: str | Path,
    variation: str = "",
) -> None:
    """文字の**見た目の外接矩形**の中心を (cx, cy) に置き、高さ height・幅 max_width に収まる大きさで描く.

    フォントの anchor="mm" はアセンダーとディセンダーの中間を基準にするので、大文字や数字だけだと上下にずれる。
    """
    probe = load_font(font_path, CENTER_PROBE_SIZE, variation)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=probe, anchor="ls")
    scale = min(height / (bottom - top), max_width / (right - left))
    font = load_font(font_path, max(1, int(CENTER_PROBE_SIZE * scale)), variation)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font, anchor="ls")
    draw.text((cx - (left + right) * 0.5, cy - (top + bottom) * 0.5), text, font=font, fill=fill, anchor="ls")


def missing_glyphs(font_path: str | Path, text: str) -> list[str]:
    """text のうち、フォントに字形が無い文字(fontTools を使わずに、字形が無い印と同じ形かで判定する)."""
    font = load_font(font_path, FIT_PROBE_SIZE)

    def shape(char: str) -> tuple[tuple[int, int], bytes]:
        mask = font.getmask(char)
        return mask.size, bytes(mask)

    missing = shape(MISSING_GLYPH_PROBE)
    return sorted({c for c in text if not c.isspace() and shape(c) == missing})


def require_glyphs(font_path: str | Path, text: str) -> None:
    """text の全部の文字がフォントにあることを確かめ、無ければ止める(□ の入った画像を書き出さないように)."""
    absent = missing_glyphs(font_path, text)
    if absent:
        raise ValueError(f"フォント {Path(font_path).name} に字形が無い文字: {absent}(文字を変えるか、その文字のあるフォントにする)")
