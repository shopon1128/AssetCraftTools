"""定義ファイル(ui_defs.py とその隣の描画モジュール)が import してよい名前の一覧.

定義ファイルは `from ui_api import ...` だけを使い、ui/・image/ の中のモジュールを直接 import しない。
ツールの中の構成を変えても、定義ファイルを直さずに済むようにするため。
ここに載せるのは、手本(samples/pandorajack_ui・samples/gohassha_ui)と手引き(craft-ui の references)が使う名前だけにする。
載せた名前を消す・意味を変えるときは、利用者のデータを壊す変更として扱う。
"""

from image.color import WHITE, Color, Rgba, contrast_ratio, linear_to_srgb, mix, relative_luminance, with_alpha
from image.sheet import Frame, MetaValue, Sheet
from ui.field import (
    UNIT_BLACK,
    UNIT_WHITE,
    UnitColor,
    blank,
    coverage,
    over,
    panorama_directions,
    pixel_centers,
    rounded_rect_distance,
    to_image,
    to_rgb_image,
)
from ui.readback import colors_close, edge_alpha_max, open_output
from ui.smooth import nine_slice, shrink, still, tinted
from ui.text import draw_text_centered, fit_font_size, load_font, missing_glyphs, require_glyphs, text_width

__all__ = [
    "UNIT_BLACK",
    "UNIT_WHITE",
    "UnitColor",
    "WHITE",
    "Color",
    "Frame",
    "MetaValue",
    "Rgba",
    "Sheet",
    "blank",
    "colors_close",
    "contrast_ratio",
    "coverage",
    "draw_text_centered",
    "edge_alpha_max",
    "fit_font_size",
    "linear_to_srgb",
    "load_font",
    "missing_glyphs",
    "mix",
    "nine_slice",
    "open_output",
    "over",
    "panorama_directions",
    "pixel_centers",
    "relative_luminance",
    "require_glyphs",
    "rounded_rect_distance",
    "shrink",
    "still",
    "text_width",
    "tinted",
    "to_image",
    "to_rgb_image",
    "with_alpha",
]
