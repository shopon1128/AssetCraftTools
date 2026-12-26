"""飛行中の画面表示(HUD)の部品を描く関数.

どれも白で描き、Unity の Image の色で塗る。空の青・雲の白・島の緑のどれに重なっても見えるよう、
周りに暗い縁を付ける(色を掛けても、暗い縁は暗いまま残る)。
空の下半分は真っ白な雲海なので、縁が細かったり薄かったりすると、白い印が消える。
位置と大きさは画像の1辺に対する割合で持つ。
"""

from __future__ import annotations

import math
from collections.abc import Callable

from PIL import Image, ImageDraw

from ui_api import Frame, shrink

SUPERSAMPLE = 4
WHITE_INK = (255, 255, 255, 255)
OUTLINE_INK = (18, 22, 40, 225)

Draw = Callable[[ImageDraw.ImageDraw, float, float, tuple[int, int, int, int]], None]  # (描く先, 1辺, 太らせる量, 色)


def _outlined(size: int, outline: float, draw_shape: Draw) -> Frame:
    """同じ形を、暗い色で一回り太く描いてから白で描く."""
    large = size * SUPERSAMPLE
    image = Image.new("RGBA", (large, large), (0, 0, 0, 0))
    draw_shape(ImageDraw.Draw(image), large, outline * large, OUTLINE_INK)
    draw_shape(ImageDraw.Draw(image), large, 0.0, WHITE_INK)
    return shrink(image, (size, size))


def _line(draw: ImageDraw.ImageDraw, points: list[tuple[float, float]], width: float, ink: tuple[int, int, int, int]) -> None:
    """端と角の丸い折れ線."""
    draw.line(points, fill=ink, width=round(width), joint="curve")
    r = width * 0.5
    for x, y in points:
        draw.ellipse((x - r, y - r, x + r, y + r), fill=ink)


def make_gun_reticle(size: int) -> Frame:
    """機首(弾が飛ぶ先)の照準。4か所が切れた輪と、中心の点."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        c, radius, width = s * 0.5, s * 0.38, s * 0.055 + grow * 2.0
        gap = 17.0 - math.degrees(grow / radius)
        box = (c - radius - width * 0.5, c - radius - width * 0.5, c + radius + width * 0.5, c + radius + width * 0.5)
        for quarter in range(4):
            draw.arc(box, quarter * 90.0 + gap, (quarter + 1) * 90.0 - gap, fill=ink, width=round(width))
        dot = s * 0.040 + grow
        draw.ellipse((c - dot, c - dot, c + dot, c + dot), fill=ink)

    return _outlined(size, 0.030, shape)


def make_aim_dot(size: int) -> Frame:
    """マウスで動かす照準(向かいたい先)。小さなひし形."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        c, r = s * 0.5, s * 0.27
        _line(draw, [(c, c - r), (c + r, c), (c, c + r), (c - r, c), (c, c - r)], s * 0.10 + grow * 2.0, ink)

    return _outlined(size, 0.060, shape)


def make_enemy_arrow(size: int) -> Frame:
    """画面の外にいる敵の方向。右(+X)を指す。Unity では Z 軸の角度をそのまま方向にできる."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        points = [(0.30, 0.20), (0.78, 0.50), (0.30, 0.80), (0.42, 0.50)]
        scaled = [(x * s, y * s) for x, y in points]
        draw.polygon(scaled, fill=ink)
        _line(draw, [*scaled, scaled[0]], s * 0.07 + grow * 2.0, ink)

    return _outlined(size, 0.030, shape)


def make_enemy_frame(size: int) -> Frame:
    """画面に映っている敵を囲む、四隅だけの枠."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        low, high, arm, width = s * 0.12, s * 0.88, s * 0.20, s * 0.055 + grow * 2.0
        for x, dx in ((low, arm), (high, -arm)):
            for y, dy in ((low, arm), (high, -arm)):
                _line(draw, [(x + dx, y), (x, y), (x, y + dy)], width, ink)

    return _outlined(size, 0.028, shape)


def make_lock_frame(size: int) -> Frame:
    """ミサイルが狙っている敵の印。敵の枠(四角)・機首の照準(丸)と重なっても見分けられるよう、ひし形の角だけを描く."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        c, reach, arm, width = s * 0.5, s * 0.42, s * 0.15, s * 0.045 + grow * 2.0
        for dx, dy in ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)):
            tip = (c + dx * reach, c + dy * reach)
            # 角から中心の方へ、左右 45 度に腕を伸ばす
            _line(draw, [(tip[0] - (dx + dy) * arm, tip[1] - (dy - dx) * arm), tip, (tip[0] - (dx - dy) * arm, tip[1] - (dy + dx) * arm)], width, ink)

    return _outlined(size, 0.026, shape)


def make_missile_icon(size: int) -> Frame:
    """残りのミサイル1発ぶんの印。上を向いたミサイル."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        c, half = s * 0.5, s * 0.10 + grow
        top, bottom = s * 0.10 - grow, s * 0.82 + grow
        draw.rounded_rectangle((c - half, top, c + half, bottom), radius=half, fill=ink, corners=(True, True, False, False))
        for side in (-1.0, 1.0):
            fin = [(c + side * s * 0.08, s * 0.56), (c + side * s * 0.25, s * 0.74), (c + side * s * 0.25, s * 0.86), (c + side * s * 0.08, s * 0.80)]
            draw.polygon(fin, fill=ink)
            _line(draw, [*fin, fin[0]], s * 0.02 + grow * 2.0, ink)

    return _outlined(size, 0.030, shape)
