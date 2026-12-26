"""スマホ・タブレットで、指で操作するための部品を描く関数.

置いておくだけの物(スティックの台)は、敵や島を隠さないよう、HUD と同じ半透明の暗い地と白い線にする。
指で触る物(スティックの玉・撃つボタン)は、設定のつまみと同じ、白い縁と紺の厚みのある物にする。
触れる物だけが色付きで厚いので、説明がなくても、どこを触ればよいか分かる。
位置と大きさは画像の辺に対する割合で持つ。
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from airfun_screen_draw import CREAM, HUD_DARK, NAVY, OPAQUE, RED, SUPERSAMPLE, WHITE_UNIT, YELLOW
from ui_api import Color, Frame, blank, coverage, over, pixel_centers, shrink, to_image

WHITE: Color = (255, 255, 255)

# --- 半透明の台 ---------------------------------------------------------
GROUND_ALPHA = 0.38
LINE_WIDTH = 0.020
EDGE = 0.02  # 画像の端との間
STICK_ARROW = (0.385, 0.045)  # 上下左右の矢じりの、中心からの距離と大きさ

# --- 厚みのある丸 ---------------------------------------------------------
DISC_RADIUS = 0.455
DISC_RIM = 0.045
DISC_LIP = 0.045


def _chevron(draw: ImageDraw.ImageDraw, center: tuple[float, float], angle: float, reach: float, width: float, color: tuple[int, int, int, int]) -> None:
    """angle(度)の方を指す、角の丸い「く」の字."""
    points = []
    for along, across in ((-0.5, -1.0), (0.5, 0.0), (-0.5, 1.0)):
        a = math.radians(angle)
        points.append((center[0] + (along * math.cos(a) - across * math.sin(a)) * reach, center[1] + (along * math.sin(a) + across * math.cos(a)) * reach))
    draw.line(points, fill=color, width=round(width), joint="curve")
    for x, y in points:
        draw.ellipse((x - width * 0.5, y - width * 0.5, x + width * 0.5, y + width * 0.5), fill=color)


def make_stick_base(size: int) -> Frame:
    """スティックの台。倒せる向きを、上下左右の矢じりで示す."""
    ys, xs = pixel_centers(size, size)
    radius = size * (0.5 - EDGE)
    distance = radius - np.hypot(xs - size * 0.5, ys - size * 0.5)
    canvas = blank(size, size)
    over(canvas, HUD_DARK, coverage(distance) * GROUND_ALPHA)
    over(canvas, WHITE_UNIT, coverage(distance - size * 0.012) - coverage(distance - size * (0.012 + LINE_WIDTH)))
    ground = Image.fromarray(np.asarray(to_image(canvas))).convert("RGBA")

    s = size * SUPERSAMPLE
    arrows = Image.new("RGBA", (s, s), (*WHITE, 0))
    draw = ImageDraw.Draw(arrows)
    reach, half = STICK_ARROW
    for angle in (0.0, 90.0, 180.0, 270.0):
        a = math.radians(angle)
        _chevron(draw, ((0.5 + reach * math.cos(a)) * s, (0.5 + reach * math.sin(a)) * s), angle, half * s, LINE_WIDTH * 1.3 * s, (*WHITE, OPAQUE))
    ground.alpha_composite(shrink(arrows, (size, size)))
    return ground


def _disc(size: int, color: Color) -> tuple[Image.Image, ImageDraw.ImageDraw, float]:
    """白い縁と紺の厚みのある丸を、拡大した大きさで描く。(画像, 描く先, 面の中心の高さ) を返す."""
    s = size * SUPERSAMPLE
    image = Image.new("RGBA", (s, s), (*NAVY, 0))
    draw = ImageDraw.Draw(image)

    def disc(radius: float, y: float, fill: Color) -> None:
        draw.ellipse(((0.5 - radius) * s, (y - radius) * s, (0.5 + radius) * s, (y + radius) * s), fill=(*fill, OPAQUE))

    top = 0.5 - DISC_LIP * 0.5
    disc(DISC_RADIUS, top + DISC_LIP, NAVY)
    disc(DISC_RADIUS, top, WHITE)
    disc(DISC_RADIUS - DISC_RIM, top, color)
    return image, draw, top


def make_stick_ball(size: int) -> Frame:
    """スティックの玉。ゲームセンターのレバーのような、つやのある赤い玉."""
    image, draw, top = _disc(size, RED)
    s = image.width
    # つや。左上に1つだけ置くと、平らな丸ではなく玉に見える
    draw.ellipse((0.24 * s, (top - 0.27) * s, 0.44 * s, (top - 0.13) * s), fill=(255, 176, 160, OPAQUE))
    return shrink(image, (size, size))


def make_fire_button(size: int) -> Frame:
    """主武器を撃つボタン。赤い面に、弾が3発."""
    image, draw, top = _disc(size, RED)
    s = image.width
    for x, y, height in ((-0.155, 0.045, 0.27), (0.155, 0.045, 0.27), (0.0, -0.02, 0.36)):
        half = 0.052
        left, right = (0.5 + x - half) * s, (0.5 + x + half) * s
        upper, lower = (top + y - height * 0.5) * s, (top + y + height * 0.5) * s
        # 弾の頭は丸く、薬きょうとの間に切れ目を入れる
        cut = upper + (lower - upper) * 0.52
        draw.rounded_rectangle((left, upper, right, cut), radius=half * s, fill=(*CREAM, OPAQUE), corners=(True, True, False, False))
        draw.rectangle((left, cut + 0.018 * s, right, lower), fill=(*YELLOW, OPAQUE))
    return shrink(image, (size, size))


def make_missile_button(size: int) -> Frame:
    """副武器を撃つボタン。黄色い面に、上を向いたミサイル。右下は、残りの数を載せるために空ける."""
    image, draw, top = _disc(size, YELLOW)
    s = image.width
    cx, half = 0.44, 0.066
    upper, lower = top - 0.29, top + 0.21

    def polygon(points: list[tuple[float, float]], color: Color) -> None:
        draw.polygon([(x * s, y * s) for x, y in points], fill=(*color, OPAQUE))

    for sign in (-1.0, 1.0):
        polygon([(cx + sign * half * 0.5, lower - 0.17), (cx + sign * 0.165, lower - 0.02), (cx + sign * 0.165, lower + 0.055), (cx + sign * half * 0.5, lower - 0.01)], RED)
    draw.rounded_rectangle(((cx - half) * s, upper * s, (cx + half) * s, lower * s), radius=half * s, fill=(*NAVY, OPAQUE), corners=(True, True, False, False))
    draw.rectangle(((cx - half) * s, (upper + 0.13) * s, (cx + half) * s, (upper + 0.165) * s), fill=(*CREAM, OPAQUE))
    return shrink(image, (size, size))


def make_pause(size: int) -> Frame:
    """一時停止のボタン。半透明の暗い丸に、白い2本の棒."""
    ys, xs = pixel_centers(size, size)
    distance = size * (0.5 - EDGE) - np.hypot(xs - size * 0.5, ys - size * 0.5)
    canvas = blank(size, size)
    over(canvas, HUD_DARK, coverage(distance) * GROUND_ALPHA * 1.4)
    line = size * 0.035
    over(canvas, WHITE_UNIT, coverage(distance - size * 0.012) - coverage(distance - size * 0.012 - line))
    for side in (-1.0, 1.0):
        dx = np.maximum(np.abs(xs - size * (0.5 + side * 0.105)) - size * 0.012, 0.0)
        dy = np.maximum(np.abs(ys - size * 0.5) - size * 0.13, 0.0)
        over(canvas, WHITE_UNIT, coverage(size * 0.045 - np.hypot(dx, dy)))
    return to_image(canvas)


def make_turn_device(size: int) -> Frame:
    """縦に持った端末を、横へ回すように促す絵。横の端末の上に、回す向きの矢印."""
    s = size * SUPERSAMPLE
    image = Image.new("RGBA", (s, s), (*CREAM, 0))
    draw = ImageDraw.Draw(image)

    def device(box: tuple[float, float, float, float], color: Color, alpha: int) -> None:
        draw.rounded_rectangle([v * s for v in box], radius=0.045 * s, outline=(*color, alpha), width=round(0.028 * s))

    device((0.10, 0.10, 0.40, 0.60), CREAM, 120)
    draw.rounded_rectangle([v * s for v in (0.34, 0.54, 0.92, 0.90)], radius=0.05 * s, fill=(*CREAM, OPAQUE))
    draw.rounded_rectangle([v * s for v in (0.40, 0.585, 0.86, 0.855)], radius=0.02 * s, fill=(*RED, OPAQUE))
    # 縦の端末の上から、横の端末の上へ回る矢印
    center, radius, width = (0.46, 0.46), 0.30, 0.045
    box = [(center[0] - radius) * s, (center[1] - radius) * s, (center[0] + radius) * s, (center[1] + radius) * s]
    draw.arc(box, -70.0, 0.0, fill=(*YELLOW, OPAQUE), width=round(width * s))
    tip = (center[0] + radius - width * 0.5, center[1])
    draw.polygon([((tip[0] - 0.075) * s, (tip[1] - 0.012) * s), ((tip[0] + 0.075) * s, (tip[1] - 0.012) * s), (tip[0] * s, (tip[1] + 0.068) * s)], fill=(*YELLOW, OPAQUE))
    return shrink(image, (size, size))
