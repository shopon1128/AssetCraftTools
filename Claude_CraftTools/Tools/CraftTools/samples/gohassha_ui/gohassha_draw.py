"""Gohassha のモニターの画像を描く関数(画面に重ねるパネルと、着弾時の砂嵐).

Gohassha の Tools/CraftData/make_monitor_art.py の描画を移したもの(2026-12-01)。式と順番は元のまま。
変えたのは、角丸の距離・塗りの割合・重ね塗り・画像への変換を ui_api の共通の関数にしたことと、PNG の書き出しを
craft-ui(build.py)に任せたことだけ。元の出力と画素まで一致することを image/compare.py で確かめた。

パネルは画面の Canvas の一番手前に、画面いっぱい(1:1)で重ねる。中身(奥から):
  画面の縁の暗がり(ブラウン管の丸みの代わり)/ 走査線 / ガラスの映り込み / 角を丸めた黒い縁(ベゼル)/
  中央だけ、カメラの映像だと分かる四隅の枠。
  中央の画面は外の映像をそのまま映していて窓に見えていたので、「ガラスの向こうに映っている」手がかりを重ねる。
"""

from __future__ import annotations

import numpy as np
from ui_api import UNIT_BLACK, UNIT_WHITE, Frame, blank, coverage, over, pixel_centers, rounded_rect_distance, to_image

import gohassha_spec as spec


def make_panel(width: int, height: int, brackets: bool) -> Frame:
    p = spec.PANEL_STYLE
    rgba = blank(width, height)
    ys, xs = pixel_centers(width, height)
    inner = rounded_rect_distance(width, height, p["bezel_width"], p["corner_radius"])

    fade = np.clip(1.0 - inner / p["vignette_width"], 0.0, 1.0) ** p["vignette_power"]
    over(rgba, UNIT_BLACK, p["vignette_alpha"] * fade)

    wave = 0.5 - 0.5 * np.cos(2.0 * np.pi * ys / p["scanline_period"])
    over(rgba, UNIT_BLACK, p["scanline_alpha"] * wave)

    angle = np.radians(p["glare_angle_deg"])
    along = (xs * np.cos(angle) + ys * np.sin(angle)) / (width * np.cos(angle) + height * np.sin(angle))
    glare = np.exp(-(((along - p["glare_center"]) / p["glare_width"]) ** 2))
    sheen = np.clip(1.0 - ys / (height * p["sheen_height"]), 0.0, 1.0) ** p["sheen_power"]
    over(rgba, UNIT_WHITE, p["glare_alpha"] * glare + p["sheen_alpha"] * sheen)

    if brackets:
        over(rgba, p["bracket_color"], p["bracket_alpha"] * brackets_mask(width, height))

    lip = coverage(inner) * (1.0 - coverage(inner - p["lip_width"]))
    over(rgba, p["lip_color"], p["lip_alpha"] * lip)
    over(rgba, p["bezel_color"], 1.0 - coverage(inner))
    return to_image(rgba)


def bracket_boxes(width: int, height: int) -> list[tuple[int, int, int, int]]:
    """四隅の L 字の枠を作る棒の矩形 (x0, y0, x1, y1)。横棒と縦棒を、角の側(画像の外側寄り)にそろえて置く."""
    p = spec.PANEL_STYLE
    edge =p["bezel_width"] + p["bracket_inset"]
    length = p["bracket_length"]
    thick = p["bracket_thickness"]
    boxes = []
    for x0 in (edge, width - edge - length):
        for y0 in (edge, height - edge - length):
            bar_y = y0 if y0 == edge else y0 + length - thick
            bar_x = x0 if x0 == edge else x0 + length - thick
            boxes.append((x0, bar_y, x0 + length, bar_y + thick))
            boxes.append((bar_x, y0, bar_x + thick, y0 + length))
    return boxes


def brackets_mask(width: int, height: int) -> np.ndarray:
    """四隅の L 字の枠(1 = 枠)."""
    mask = np.zeros((height, width))
    for x0, y0, x1, y1 in bracket_boxes(width, height):
        mask[y0:y1, x0:x1] = 1.0
    return mask


def make_noise() -> Frame:
    """砂嵐。縦横に繰り返して貼る(Unity 側で uvRect をずらして動かす)ので、上端と下端がつながるように作る."""
    n = spec.NOISE
    rng = np.random.default_rng(n["seed"])
    size = n["size"]
    grain = rng.random((size, size // n["grain_run"])) ** n["gamma"]
    value = np.repeat(grain, n["grain_run"], axis=1)

    gain = rng.uniform(n["row_gain_min"], n["row_gain_max"], size)
    kernel = np.ones(n["row_gain_smooth"]) / n["row_gain_smooth"]
    # 縦にも繰り返して使うので、上端と下端をつないだまま(巡回して)ならす
    padded = np.concatenate([gain[-len(kernel):], gain, gain[:len(kernel)]])
    gain = np.convolve(padded, kernel, mode="same")[len(kernel):-len(kernel)]
    value = value * gain[:, None]

    for row in rng.choice(size, n["tear_count"], replace=False):
        height = int(rng.integers(1, n["tear_height_max"] + 1))
        rows = np.arange(row, row + height) % size
        value[rows] = np.maximum(value[rows], n["tear_level"])

    value = np.clip(value, 0.0, 1.0)
    # 不透明なので、premultiplied でもそのままの値と同じ
    return to_image(np.dstack([value, value, value, np.ones_like(value)]))
