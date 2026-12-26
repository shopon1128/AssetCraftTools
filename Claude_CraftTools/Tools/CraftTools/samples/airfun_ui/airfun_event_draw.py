"""イベント(大嵐・リングレースなど)の知らせと、目標の印を描く関数.

知らせは「小さな飛行機が引いて飛ぶ横断幕」に見立てる。布は白で描き、Unity で色を掛ける
(始まり = 赤、成功 = 金、逃した = 灰青)。飛行機は自機と同じ赤のステッカー。
目標の印は、敵の枠(四隅)・矢印(1本)・ロックの印(ひし形)と、形だけで見分けられるようにする。
"""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from ui_api import Color, Frame, shrink

from airfun_hud_draw import OUTLINE_INK, WHITE_INK, _line, _outlined
from airfun_screen_draw import CREAM, NAVY, OPAQUE, RED, YELLOW

SUPERSAMPLE = 4

# --- 横断幕(9スライス。寸法は px) ---------------------------------------
BAND_MARGIN = 4  # 縁取りの外に空ける幅
BAND_RIM = 6  # 紺の縁取り
BAND_NOTCH = 40  # 左端の、つばめの尾の切れ込み
BAND_HEM = 9  # 上下の縫い代の幅
BAND_HEM_SHADE = 205  # 縫い代の明るさ。色を掛けると、掛けた色の少し暗い版になる
BAND_EYELET = 9  # 右端の、綱を通す穴の半径


def make_event_band(width: int, height: int) -> Frame:
    """横断幕の布。左がつばめの尾、右に綱を通す穴。真ん中だけが伸びる."""
    k = SUPERSAMPLE
    image = Image.new("RGBA", (width * k, height * k), (*NAVY, 0))
    draw = ImageDraw.Draw(image)

    def cloth(inset: float) -> list[tuple[float, float]]:
        left, top, right, bottom = BAND_MARGIN + inset, BAND_MARGIN + inset, width - BAND_MARGIN - inset, height - BAND_MARGIN - inset
        # 縁取りの太さが切れ込みの所でも同じに見えるよう、斜めの辺は余分に寄せる
        slant = inset * 0.7
        return [(x * k, y * k) for x, y in ((left + slant, top), (right, top), (right, bottom), (left + slant, bottom), (left + slant + BAND_NOTCH, height * 0.5))]

    draw.polygon(cloth(0.0), fill=(*NAVY, OPAQUE))
    draw.polygon(cloth(BAND_RIM), fill=(BAND_HEM_SHADE,) * 3 + (OPAQUE,))
    # 縫い代を残して、布の面を塗る。左右の端まで通すので、上下だけを縮める
    face = Image.new("L", image.size, 0)
    ImageDraw.Draw(face).polygon(cloth(BAND_RIM), fill=OPAQUE)
    hem = (BAND_MARGIN + BAND_RIM + BAND_HEM) * k
    ImageDraw.Draw(face).rectangle((0, 0, image.width, hem), fill=0)
    ImageDraw.Draw(face).rectangle((0, image.height - hem, image.width, image.height), fill=0)
    image.paste(Image.new("RGBA", image.size, WHITE_INK), mask=face)
    for y in (height * 0.30, height * 0.70):
        x, r = (width - BAND_MARGIN - BAND_RIM - BAND_EYELET * 1.6) * k, BAND_EYELET * k
        draw.ellipse((x - r, y * k - r, x + r, y * k + r), fill=(*NAVY, OPAQUE))
    return shrink(image, (width, height))


# --- 横断幕を引く飛行機(幅と高さに対する割合) ---------------------------
def make_tow_plane(width: int, height: int) -> Frame:
    """右へ飛ぶ、横から見た自機。左へ2本の綱が延び、横断幕の穴につながる."""
    k = SUPERSAMPLE
    w, h = width * k, height * k
    image = Image.new("RGBA", (w, h), (*NAVY, 0))
    draw = ImageDraw.Draw(image)
    hook = (0.40 * w, 0.52 * h)
    for y in (0.30, 0.70):
        draw.line([(0, y * h), hook], fill=(*NAVY, OPAQUE), width=round(0.018 * w))

    def oval(box: tuple[float, float, float, float], color: Color, grow: float) -> None:
        g = grow * h
        draw.ellipse((box[0] * w - g, box[1] * h - g, box[2] * w + g, box[3] * h + g), fill=(*color, OPAQUE))

    def plate(points: list[tuple[float, float]], color: Color, grow: float) -> None:
        scaled = [(x * w, y * h) for x, y in points]
        draw.polygon(scaled, fill=(*color, OPAQUE))
        _line(draw, [*scaled, scaled[0]], (0.05 + grow * 2.0) * h, (*color, OPAQUE))

    fin = [(0.40, 0.46), (0.36, 0.20), (0.44, 0.20), (0.54, 0.44)]
    body, wing, canopy = (0.38, 0.34, 0.93, 0.76), (0.54, 0.56, 0.78, 0.70), (0.62, 0.22, 0.80, 0.56)
    # 紺の縁 → クリームの縁 → 本体の順に重ねる
    for rim, tint in ((0.095, NAVY), (0.050, CREAM), (0.0, None)):
        plate(fin, tint or RED, rim)
        oval(canopy, tint or NAVY, rim)
        oval(body, tint or RED, rim)
    # 鼻先は、胴の楕円の右のほうだけを塗り替える
    nose = Image.new("L", (w, h), 0)
    ImageDraw.Draw(nose).ellipse((body[0] * w, body[1] * h, body[2] * w, body[3] * h), fill=OPAQUE)
    ImageDraw.Draw(nose).rectangle((0, 0, 0.83 * w, h), fill=0)
    image.paste(Image.new("RGBA", (w, h), (*YELLOW, OPAQUE)), mask=nose)
    oval(wing, CREAM, 0.0)
    return shrink(image, (width, height))


# --- 目標の印 -------------------------------------------------------------
def _star(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    """上を向いた、ずんぐりした星."""
    points = []
    for i in range(10):
        r = radius if i % 2 == 0 else radius * 0.52
        angle = math.pi * (i / 5.0 - 0.5)
        points.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    return points


def make_goal_pin(size: int) -> Frame:
    """行ってほしい場所を、上から指すピン。画像の中心が目標の位置なので、目標そのものは隠れない."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        cx, cy, r, tip = s * 0.5, s * 0.21, s * 0.155, s * 0.45
        draw.ellipse((cx - r - grow, cy - r - grow, cx + r + grow, cy + r + grow), fill=ink)
        # 先端から円へ引いた接線の所でつなぐと、付け根に角が出ない
        lean = math.acos(r / (tip - cy))
        foot_x, foot_y = r * math.sin(lean), cy + r * math.cos(lean)
        corners = [(cx - foot_x, foot_y), (cx, tip), (cx + foot_x, foot_y)]
        draw.polygon(corners, fill=ink)
        if grow > 0.0:
            _line(draw, corners, grow * 2.0, ink)
        if ink == WHITE_INK:
            draw.polygon(_star(cx, cy, r * 0.74), fill=OUTLINE_INK)

    return _outlined(size, 0.024, shape)


def make_goal_arrow(size: int) -> Frame:
    """画面の外にある目標の方向。右を指す、二重の山形."""

    def shape(draw: ImageDraw.ImageDraw, s: float, grow: float, ink: tuple[int, int, int, int]) -> None:
        for x in (0.24, 0.50):
            _line(draw, [(x * s, 0.20 * s), ((x + 0.25) * s, 0.50 * s), (x * s, 0.80 * s)], s * 0.115 + grow * 2.0, ink)

    return _outlined(size, 0.026, shape)
