"""画面(タイトル・出撃準備・リザルト)と、飛行中の耐久・倍率の部品を描く関数.

画面の部品は「おもちゃの箱に入っているステッカー」。厚みのある板と、白く縁取った太い絵にする。
飛行中の部品は airfun_hud_draw.py と同じく、白で描いて Unity で色を掛ける。
位置と大きさは、9スライスの部品だけ px、ほかは画像の辺に対する割合で持つ。
"""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ui_api import (
    Color,
    Frame,
    blank,
    coverage,
    fit_font_size,
    load_font,
    over,
    pixel_centers,
    require_glyphs,
    rounded_rect_distance,
    shrink,
    text_width,
    to_image,
)

# 書体は手本の fonts/ に同梱した(OFL)。AirFun では、Unity の文字と同じファイルを指していた(二重に置くと、片方だけ差し替わって食い違う)
FONT_PATH = Path(__file__).resolve().parent / "fonts" / "GenJyuuGothicX-Heavy.ttf"

SUPERSAMPLE = 3
OPAQUE = 255

# 機体の材質(project_defs.py)と同じ色。画面でも機体と同じおもちゃに見せる
RED: Color = (230, 61, 46)
CREAM: Color = (247, 237, 214)
YELLOW: Color = (255, 189, 41)
NAVY: Color = (40, 47, 78)
ENEMY_BODY: Color = (112, 69, 168)
ENEMY_DARK: Color = (43, 33, 69)
ENEMY_GLOW: Color = (178, 242, 56)
WHITE_UNIT = (1.0, 1.0, 1.0)

# --- ロゴ -------------------------------------------------------------
LOGO_NAME = "AirFun"
LOGO_SHOUT = "!!!"
LOGO_TEXT_WIDTH = 0.80  # 画像の幅に対する、文字の並びの幅
LOGO_TRACKING = -0.02  # 字間(文字の大きさに対する割合)。詰めて、ひとかたまりに見せる
LOGO_CLIMB = 0.30  # 左端から右端までに上がる高さ(画像の高さに対する割合)。機体が離陸して昇っていく線
LOGO_TILT = 13.0  # 右端の文字の傾き(度)。左端は 0
LOGO_RIM = 0.045  # クリームの縁取りの太さ(文字の大きさに対する割合)
LOGO_OUTLINE = 0.050  # その外の紺の縁取り
LOGO_DEPTH = 0.075  # 紺の厚みを下へ伸ばす量

Paint = Callable[[ImageDraw.ImageDraw, tuple[float, float], str, Color], None]


def _letters(width: int, height: int) -> tuple[int, list[tuple[str, Color, tuple[float, float], float]]]:
    """1文字ずつの (文字, 色, 中心, 傾き)。右へ行くほど高く、傾きも大きくする."""
    text = LOGO_NAME + LOGO_SHOUT
    require_glyphs(FONT_PATH, text)
    size = fit_font_size(FONT_PATH, text, width * LOGO_TEXT_WIDTH)
    font = load_font(FONT_PATH, size)
    advances = [text_width(font, char) + size * LOGO_TRACKING for char in text]
    total = sum(advances)
    x = (width - total) * 0.5
    letters = []
    for char, advance, color in zip(text, advances, [RED] * len(LOGO_NAME) + [YELLOW] * len(LOGO_SHOUT)):
        cx = x + advance * 0.5
        t = (cx - (width - total) * 0.5) / total
        cy = height * (0.5 + LOGO_CLIMB * (0.42 - t * t))
        letters.append((char, color, (cx, cy), LOGO_TILT * t))
        x += advance
    return size, letters


def _stamp(image: Image.Image, char: str, size: int, center: tuple[float, float], tilt: float, color: Color, stroke: float) -> None:
    """1文字を傾けて重ねる。文字ごとに向きが違うので、別の画像に描いてから回す."""
    font = load_font(FONT_PATH, size)
    box = size * 2
    layer = Image.new("RGBA", (box, box), (*color, 0))
    # 縦の位置は、どの文字も基線でそろえる(文字の高さの中心でそろえると、小文字が浮く)
    ImageDraw.Draw(layer).text((box * 0.5, box * 0.5 + size * 0.36), char, font=font, anchor="ms", fill=(*color, OPAQUE),
                               stroke_width=round(stroke), stroke_fill=(*color, OPAQUE))
    turned = layer.rotate(tilt, resample=Image.Resampling.BICUBIC)
    image.alpha_composite(turned, (round(center[0] - box * 0.5), round(center[1] - box * 0.5)))


def make_logo(width: int, height: int) -> Frame:
    """「AirFun!!!」。赤い文字と黄色い「!!!」が、離陸するように右上へ昇る。クリームと紺で縁取り、下に厚みを付ける."""
    w, h = width * SUPERSAMPLE, height * SUPERSAMPLE
    size, letters = _letters(w, h)
    # 縁と厚みは全部の文字を先に描く。1文字ずつ仕上げると、隣の文字の上に縁がかぶる
    image = Image.new("RGBA", (w, h), (*NAVY, 0))
    for step in np.linspace(LOGO_DEPTH, 0.0, 6):
        for char, _color, (cx, cy), tilt in letters:
            _stamp(image, char, size, (cx, cy + size * step), tilt, NAVY, size * (LOGO_RIM + LOGO_OUTLINE))
    for char, _color, center, tilt in letters:
        _stamp(image, char, size, center, tilt, CREAM, size * LOGO_RIM)
    for char, color, center, tilt in letters:
        _stamp(image, char, size, center, tilt, color, 0.0)
    return shrink(image, (width, height))


# --- 板とボタン(9スライス。寸法は px) ----------------------------------
PANEL_RADIUS = 34
PANEL_RIM = 7
PANEL_LIP = 9  # 下に見える厚み
BUTTON_RADIUS = 38
BUTTON_LIP = 10
BUTTON_LIP_SHADE = 0.68  # 厚みの明るさ。Unity で色を掛けると、掛けた色の暗い版になる


def _plate(size: int, radius: float, lip: int) -> tuple[np.ndarray, np.ndarray]:
    """(上の面, 下の厚みまで含めた全体) の、縁からの距離。画像の下端 lip px に厚みが見える."""
    top = np.full((size, size), -float(size))
    face = rounded_rect_distance(size, size - lip, 1.0, radius)
    top[: size - lip] = face
    bottom = np.full((size, size), -float(size))
    bottom[lip:] = face
    ys, xs = pixel_centers(size, size)
    middle = np.minimum(np.minimum(xs - 1.0, size - 1.0 - xs), np.minimum(ys - 1.0 - radius, size - 1.0 - radius - ys))
    return top, np.maximum(np.maximum(top, bottom), middle)


def make_panel(size: int) -> Frame:
    """情報を載せる板。クリームの面に白い縁、下に紺の厚み."""
    top, whole = _plate(size, PANEL_RADIUS, PANEL_LIP)
    canvas = blank(size, size)
    over(canvas, tuple(c / OPAQUE for c in NAVY), coverage(whole))
    over(canvas, WHITE_UNIT, coverage(top))
    over(canvas, tuple(c / OPAQUE for c in CREAM), coverage(top - PANEL_RIM))
    return to_image(canvas)


def make_button(size: int) -> Frame:
    """押すと沈みそうな、厚みのあるボタン。白で描き、Unity で色を掛ける."""
    top, whole = _plate(size, BUTTON_RADIUS, BUTTON_LIP)
    canvas = blank(size, size)
    over(canvas, (BUTTON_LIP_SHADE,) * 3, coverage(whole))
    over(canvas, WHITE_UNIT, coverage(top))
    return to_image(canvas)


# --- 撃墜マーク ---------------------------------------------------------
def _mirrored(points: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    return [points, [(1.0 - x, y) for x, y in points]]


def make_kill_mark(size: int) -> Frame:
    """倒した敵の数だけ並べる印。真上から見た敵の戦闘機を、白く縁取ったステッカーにする."""
    s = size * SUPERSAMPLE
    image = Image.new("RGBA", (s, s), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)

    def shape(points: list[tuple[float, float]], color: Color, grow: float) -> None:
        scaled = [(x * s, y * s) for x, y in points]
        draw.polygon(scaled, fill=(*color, OPAQUE))
        # 角を丸めながら太らせる
        draw.line([*scaled, scaled[0]], fill=(*color, OPAQUE), width=round(grow * s * 2.0), joint="curve")
        for x, y in scaled:
            draw.ellipse((x - grow * s, y - grow * s, x + grow * s, y + grow * s), fill=(*color, OPAQUE))

    def oval(cx: float, cy: float, rx: float, ry: float, color: Color, grow: float) -> None:
        draw.ellipse(((cx - rx - grow) * s, (cy - ry - grow) * s, (cx + rx + grow) * s, (cy + ry + grow) * s), fill=(*color, OPAQUE))

    wings = _mirrored([(0.46, 0.44), (0.12, 0.68), (0.12, 0.78), (0.46, 0.72)])
    tips = _mirrored([(0.215, 0.614), (0.12, 0.68), (0.12, 0.78), (0.215, 0.763)])
    tails = _mirrored([(0.44, 0.70), (0.36, 0.84), (0.44, 0.82)])
    # 1周目は白い縁、2周目は本体
    for rim in (0.045, 0.0):
        for points in wings:
            shape(points, (255, 255, 255) if rim else ENEMY_BODY, 0.022 + rim)
        if not rim:
            for points in tips:
                shape(points, ENEMY_DARK, 0.022)
        for points in tails:
            shape(points, (255, 255, 255) if rim else ENEMY_DARK, 0.015 + rim)
        oval(0.5, 0.49, 0.135, 0.37, (255, 255, 255) if rim else ENEMY_BODY, rim)
    # 鼻先は、胴の楕円の上のほうだけを塗り替える
    nose = Image.new("L", (s, s), 0)
    ImageDraw.Draw(nose).ellipse((0.365 * s, 0.12 * s, 0.635 * s, 0.86 * s), fill=OPAQUE)
    ImageDraw.Draw(nose).rectangle((0, 0.235 * s, s, s), fill=0)
    image.paste(Image.new("RGBA", (s, s), (*ENEMY_DARK, OPAQUE)), mask=nose)
    oval(0.5, 0.385, 0.082, 0.10, ENEMY_GLOW, 0.0)
    oval(0.5, 0.46, 0.082, 0.115, ENEMY_DARK, 0.0)
    return shrink(image, (size, size))


# 印の線が通る点(画像の辺に対する割合)と太さ
CHECK_LINE = ((0.20, 0.52), (0.42, 0.73), (0.81, 0.28))
CHECK_WIDTH = 0.19


def make_bar(size: int, radius: float) -> Frame:
    """性能の棒。角の丸い白い帯で、9スライスで伸ばして色を掛ける。radius より低い帯にすると、両端が半円になる."""
    canvas = blank(size, size)
    over(canvas, WHITE_UNIT, coverage(rounded_rect_distance(size, size, 0.0, radius)))
    return to_image(canvas)


def make_check(size: int) -> Frame:
    """付けているパーツの印。角の丸い太いチェック。白なので色を掛ける."""
    s = size * SUPERSAMPLE
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    points = [(x * s, y * s) for x, y in CHECK_LINE]
    half = CHECK_WIDTH * s * 0.5
    draw.line(points, fill=(255, 255, 255, OPAQUE), width=round(half * 2.0))
    for x, y in points:
        draw.ellipse((x - half, y - half, x + half, y + half), fill=(255, 255, 255, OPAQUE))
    return shrink(image, (size, size))


# --- 設定のつまみと、新記録のステッカー ------------------------------------
# どちらも板と同じ、白い縁と、下に見える紺の厚み。長さは画像の辺に対する割合
KNOB_RADIUS = 0.40
KNOB_RIM = 0.09
KNOB_LIP = 0.07

BURST_SPIKES = 16
BURST_OUTER = 0.435  # とがった先までの長さ
BURST_INNER = 0.365  # 谷までの長さ
BURST_RIM = 0.022
BURST_LIP = 0.030


def make_knob(size: int) -> Frame:
    """設定のスライダーのつまみ。計器盤のつまみのような、厚みのある黄色い丸."""
    s = size * SUPERSAMPLE
    image = Image.new("RGBA", (s, s), (*NAVY, 0))
    draw = ImageDraw.Draw(image)

    def disc(radius: float, y: float, color: Color) -> None:
        draw.ellipse(((0.5 - radius) * s, (y - radius) * s, (0.5 + radius) * s, (y + radius) * s), fill=(*color, OPAQUE))

    top = 0.5 - KNOB_LIP * 0.5
    disc(KNOB_RADIUS, top + KNOB_LIP, NAVY)
    disc(KNOB_RADIUS, top, (255, 255, 255))
    disc(KNOB_RADIUS - KNOB_RIM, top, YELLOW)
    return shrink(image, (size, size))


def make_burst(size: int) -> Frame:
    """新記録のステッカー。ギザギザの黄色い丸。文字は Unity で載せる."""
    s = size * SUPERSAMPLE
    image = Image.new("RGBA", (s, s), (*NAVY, 0))
    draw = ImageDraw.Draw(image)
    angles = np.arange(BURST_SPIKES * 2) * np.pi / BURST_SPIKES - np.pi * 0.5
    radii = np.where(np.arange(BURST_SPIKES * 2) % 2 == 0, BURST_OUTER, BURST_INNER)

    def star(y: float, grow: float, color: Color) -> None:
        points = [((0.5 + r * np.cos(a)) * s, (y + r * np.sin(a)) * s) for r, a in zip(radii, angles)]
        draw.polygon(points, fill=(*color, OPAQUE))
        # 角を丸めながら太らせる。とがったままだと、縮めたときに先が消える
        half = grow * s
        draw.line([*points, points[0]], fill=(*color, OPAQUE), width=round(half * 2.0))
        for x, py in points:
            draw.ellipse((x - half, py - half, x + half, py + half), fill=(*color, OPAQUE))

    top = 0.5 - BURST_LIP * 0.5
    for step in np.linspace(BURST_LIP, 0.0, 5):
        star(top + step, BURST_RIM + 0.008, NAVY)
    star(top, BURST_RIM + 0.008, (255, 255, 255))
    star(top, 0.006, YELLOW)
    return shrink(image, (size, size))


# --- マウスのカーソル ---------------------------------------------------
# 画面では指の先ほどの大きさなので、機体をそのまま描くと、どこを指しているか分からなくなる。矢印の形を先に決め、翼と尾に見立てる。
# 長さは画像の辺に対する割合。機首の先から尾へ向かう軸と、そこからの横の幅で持つ
CURSOR_WING = (0.594, 0.359)  # 翼の先
CURSOR_ROOT = (0.469, 0.094)  # 翼の付け根(後ろ側)と、胴の太さ
CURSOR_TAIL_ROOT = 0.735  # 尾翼の付け根
CURSOR_FIN = (0.845, 0.194)  # 尾翼の先
CURSOR_END = 0.826  # 胴の後ろの端
CURSOR_TIP_PART = 0.66  # 翼の、ここから先を黄色に塗る
CURSOR_CANOPY = (0.3625, 0.103, 0.055)  # 風防の中心・長さ・幅
CURSOR_OUTLINE = 0.0875
CURSOR_RIM = 0.039
CURSOR_MARGIN = 0.05  # 機首の縁と、画像の端の間
CANOPY_LIGHT: Color = (150, 215, 250)


def make_cursor(size: int) -> Frame:
    """左上を指す矢印。よく見ると自機で、翼の先と風防が付いている."""
    s = size * SUPERSAMPLE
    image = Image.new("RGBA", (s, s), (*NAVY, 0))
    draw = ImageDraw.Draw(image)
    nose = CURSOR_OUTLINE + CURSOR_MARGIN
    slant = math.sqrt(0.5)

    def at(along: float, across: float) -> tuple[float, float]:
        return (nose + (along - across) * slant) * s, (nose + (along + across) * slant) * s

    def plate(points: list[tuple[float, float]], grow: float, color: Color) -> None:
        draw.polygon(points, fill=(*color, OPAQUE))
        half = grow * s
        for start, end in zip(points, [*points[1:], points[0]]):
            draw.line([start, end], fill=(*color, OPAQUE), width=round(half * 2.0))
            draw.ellipse((start[0] - half, start[1] - half, start[0] + half, start[1] + half), fill=(*color, OPAQUE))

    root, thick = CURSOR_ROOT
    side = [(0.0, 0.0), CURSOR_WING, (root, thick), (CURSOR_TAIL_ROOT, thick), CURSOR_FIN, (CURSOR_END, 0.0)]
    hull = [at(u, v) for u, v in side] + [at(u, -v) for u, v in reversed(side[1:-1])]
    plate(hull, CURSOR_OUTLINE, NAVY)
    plate(hull, CURSOR_RIM, CREAM)
    draw.polygon(hull, fill=(*RED, OPAQUE))

    wing, width = CURSOR_WING
    k = CURSOR_TIP_PART
    for sign in (1.0, -1.0):
        tip = [at(wing * k, width * k * sign), at(wing, width * sign), at(root + (wing - root) * k, (thick + (width - thick) * k) * sign)]
        draw.polygon(tip, fill=(*YELLOW, OPAQUE))
    center, length, breadth = CURSOR_CANOPY
    angles = np.linspace(0.0, np.pi * 2.0, 24, endpoint=False)
    draw.polygon([at(center + length * np.cos(a), breadth * np.sin(a)) for a in angles], fill=(*CANOPY_LIGHT, OPAQUE))
    return shrink(image, (size, size))


# --- 飛行中の部品(白で描く) ---------------------------------------------
HUD_DARK = (18 / 255, 22 / 255, 40 / 255)


def make_gauge_frame(width: int, height: int) -> Frame:
    """耐久や倍率のゲージの枠。端の丸い白い線と、半透明の暗い地."""
    line = height * 0.10
    inset = height * 0.06
    distance = rounded_rect_distance(width, height, inset, height * 0.5 - inset)
    canvas = blank(width, height)
    over(canvas, HUD_DARK, coverage(distance + inset * 0.7) * 0.55)
    over(canvas, WHITE_UNIT, coverage(distance) - coverage(distance - line))
    return to_image(canvas)


def make_gauge_fill(width: int, height: int) -> Frame:
    """ゲージの中身。枠と同じ大きさの画像で、枠の線との間に隙間を空ける(同じ位置に重ねるだけで合う)."""
    inset = height * 0.24
    distance = rounded_rect_distance(width, height, inset, height * 0.5 - inset)
    canvas = blank(width, height)
    over(canvas, WHITE_UNIT, coverage(distance))
    return to_image(canvas)


def make_damage_edge(width: int, height: int) -> Frame:
    """撃たれたときに画面の縁を染める。中央は透明のままにして、敵を隠さない."""
    ys, xs = pixel_centers(width, height)
    # 四隅ほど濃くなるように、縦横それぞれの端からの近さを重ねる
    x = np.abs(xs / width * 2.0 - 1.0)
    y = np.abs(ys / height * 2.0 - 1.0)
    reach = np.clip((np.power(x, 6.0) + np.power(y, 6.0)) * 0.75, 0.0, 1.0)
    canvas = blank(width, height)
    over(canvas, WHITE_UNIT, reach)
    return to_image(canvas)
