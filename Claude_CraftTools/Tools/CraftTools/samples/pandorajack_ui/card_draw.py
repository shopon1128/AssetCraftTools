"""トランプ画像を Pillow で描く。

寸法と色は card_spec.py に置き、ここは形の組み立てだけを持つ。

スートや紋章の形は**単位座標**(高さ 1、中心が原点、y は下向き)で定義し、
描くときに位置と大きさを掛ける。同じ形を角の小さな表示にもエースの大きなマークにも使うため。
"""

from __future__ import annotations

import math
import os

from PIL import Image, ImageChops, ImageDraw
from ui_api import draw_text_centered

import card_spec as spec

FONT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Cinzel-Variable.ttf")

# Cinzel は可変フォント。ランクは太字で描く
FONT_VARIATION = "Bold"

# 曲線を多角形にするときの分割数。縮小前の大きさでも角が見えない数にする
CURVE_SEGMENTS = 96

Point = tuple[float, float]
Color = tuple[int, int, int]


# ----------------------------------------------------------------------
# キャンバス
# ----------------------------------------------------------------------

class Canvas:
    """内部解像度(縮小前)で描くための入れ物。割合の座標を px に直す。"""

    def __init__(self, fill: Color) -> None:
        self.width = spec.CARD_WIDTH * spec.SUPERSAMPLE
        self.height = spec.CARD_HEIGHT * spec.SUPERSAMPLE
        self.image = Image.new("RGBA", (self.width, self.height), (*fill, 255))
        self.draw = ImageDraw.Draw(self.image)

    def x(self, ratio: float) -> float:
        return ratio * self.width

    def y(self, ratio: float) -> float:
        return ratio * self.height

    def size(self, ratio: float) -> float:
        """大きさは幅を基準にする(縦横で比率が違うと形が歪むため)。"""
        return ratio * self.width

    def new_layer(self) -> tuple[Image.Image, ImageDraw.ImageDraw]:
        layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        return layer, ImageDraw.Draw(layer)

    def paste_point_symmetric(self, layer: Image.Image) -> None:
        """上半分に描いた層を、そのままと 180 度回したものの2回重ねる。"""
        self.image.alpha_composite(layer)
        self.image.alpha_composite(layer.transpose(Image.Transpose.ROTATE_180))

    def finish(self) -> Image.Image:
        """縮小して、角丸の外側を透明にする。"""
        final_size = (spec.CARD_WIDTH, spec.CARD_HEIGHT)
        result = self.image.resize(final_size, Image.Resampling.LANCZOS)

        mask = Image.new("L", (self.width, self.height), 0)
        radius = self.size(spec.CORNER_RADIUS)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, self.width - 1, self.height - 1), radius=radius, fill=255)
        result.putalpha(mask.resize(final_size, Image.Resampling.LANCZOS))
        return result


# ----------------------------------------------------------------------
# 図形の部品(単位座標)
# ----------------------------------------------------------------------

def _transform(points: list[Point], cx: float, cy: float, size: float,
               flip: bool) -> list[Point]:
    sign = -1.0 if flip else 1.0
    return [(cx + sign * u * size, cy + sign * v * size) for u, v in points]


def _normalize(points: list[Point], height: float, top: float) -> list[Point]:
    """高さを a_height に揃え、上端を a_top、左右の中心を 0 に置く。"""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    scale = height / (max(ys) - min(ys))
    mid_x = (max(xs) + min(xs)) * 0.5
    return [((x - mid_x) * scale, top + (y - min(ys)) * scale) for x, y in points]


def _heart_curve() -> list[Point]:
    """ハートの輪郭(先端が下)。よく知られた媒介変数表示を y 下向きに直したもの。"""
    points = []
    for i in range(CURVE_SEGMENTS):
        t = 2.0 * math.pi * i / CURVE_SEGMENTS
        x = 16.0 * math.sin(t) ** 3
        y = 13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t)
        points.append((x, -y))
    return points


def _stem(top: float, half_width: float) -> list[Point]:
    """スペードとクラブの軸。下に向かって反り返りながら広がる。"""
    steps = CURVE_SEGMENTS // 4
    right = []
    for i in range(steps + 1):
        t = i / steps
        right.append((0.02 + half_width * t * t, top + (0.5 - top) * t))
    left = [(-x, y) for x, y in reversed(right)]
    return right + left


def _quad_bezier(p0: Point, p1: Point, p2: Point, steps: int) -> list[Point]:
    points = []
    for i in range(steps):
        t = i / steps
        a = (1 - t) ** 2
        b = 2 * (1 - t) * t
        c = t * t
        points.append((a * p0[0] + b * p1[0] + c * p2[0],
                       a * p0[1] + b * p1[1] + c * p2[1]))
    return points


def _ellipse_polygon(cx: float, cy: float, rx: float, ry: float,
                     angle: float) -> list[Point]:
    """回転した楕円(葉の形に使う)。"""
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    points = []
    for i in range(CURVE_SEGMENTS // 2):
        t = 2.0 * math.pi * i / (CURVE_SEGMENTS // 2)
        x, y = rx * math.cos(t), ry * math.sin(t)
        points.append((cx + x * cos_a - y * sin_a, cy + x * sin_a + y * cos_a))
    return points


# 図形 = ("poly", 点の並び) または ("circle", (cx, cy, r))
Shape = tuple[str, object]


def suit_shapes(suit: str) -> list[Shape]:
    """スートの形を、高さ 1(-0.5〜0.5)の単位座標で返す。"""
    if suit == "H":
        return [("poly", _normalize(_heart_curve(), 1.0, -0.5))]

    if suit == "D":
        # 辺を少し内側に反らせて、ただの菱形より締まった形にする
        tips = [(0.0, -0.5), (0.36, 0.0), (0.0, 0.5), (-0.36, 0.0)]
        points: list[Point] = []
        for i, start in enumerate(tips):
            end = tips[(i + 1) % len(tips)]
            control = ((start[0] + end[0]) * 0.35, (start[1] + end[1]) * 0.35)
            points += _quad_bezier(start, control, end, CURVE_SEGMENTS // 4)
        return [("poly", points)]

    if suit == "S":
        # ハートを逆さにして上 8 割に置き、下に軸を足す
        heart = [(x, -y) for x, y in _heart_curve()]
        return [("poly", _normalize(heart, 0.8, -0.5)), ("poly", _stem(0.1, 0.2))]

    if suit == "C":
        radius = 0.235
        return [
            ("circle", (0.0, -0.5 + radius, radius)),
            ("circle", (-0.255, 0.07, radius)),
            ("circle", (0.255, 0.07, radius)),
            ("circle", (0.0, 0.0, radius * 0.6)),   # 3つの円の間の隙間を埋める
            ("poly", _stem(0.05, 0.2)),
        ]

    raise ValueError(f"未知のスート: {suit}")


def draw_shapes(draw: ImageDraw.ImageDraw, shapes: list[Shape], cx: float, cy: float,
                size: float, color: Color, flip: bool = False,
                outline: Color | None = None, outline_width: int = 0) -> None:
    """単位座標の図形を、中心 (a_cx, a_cy)・高さ a_size px で描く。"""
    for kind, data in shapes:
        if kind == "poly":
            points = _transform(data, cx, cy, size, flip)
            draw.polygon(points, fill=color, outline=outline, width=outline_width)
        elif kind == "circle":
            u, v, r = data
            (px, py), = _transform([(u, v)], cx, cy, size, flip)
            pr = r * size
            draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=color,
                           outline=outline, width=outline_width)
        else:
            raise ValueError(f"未知の図形: {kind}")


# ----------------------------------------------------------------------
# 文字
# ----------------------------------------------------------------------

def _draw_rank_text(draw: ImageDraw.ImageDraw, text: str, cx: float, cy: float,
                    height: float, max_width: float, color: Color) -> None:
    """ランクの文字を、見た目の外接矩形の中心を (cx, cy) に合わせて描く(Cinzel の太字)。"""
    draw_text_centered(draw, text, cx, cy, height, max_width, color, FONT_PATH, FONT_VARIATION)


# ----------------------------------------------------------------------
# 絵札の紋章(単位座標、高さ 1)
# ----------------------------------------------------------------------

def _draw_crown(draw, cx, cy, size, jewel: Color, line: int) -> None:
    """K: 3つの尖りを持つ王冠。"""
    body = [(-0.42, 0.18), (-0.48, -0.28), (-0.22, -0.02), (0.0, -0.38), (0.22, -0.02),
            (0.48, -0.28), (0.42, 0.18)]
    band = [(-0.44, 0.16), (0.44, 0.16), (0.44, 0.38), (-0.44, 0.38)]
    tips = [(-0.48, -0.30), (0.0, -0.40), (0.48, -0.30)]
    shapes: list[Shape] = [("poly", body), ("poly", band)]
    shapes += [("circle", (x, y, 0.07)) for x, y in tips]
    draw_shapes(draw, shapes, cx, cy, size, spec.COLOR_GOLD,
                outline=spec.COLOR_GOLD_DARK, outline_width=line)
    jewels = [("circle", (x, 0.27, 0.055)) for x in (-0.25, 0.0, 0.25)]
    draw_shapes(draw, jewels, cx, cy, size, jewel)


def _draw_tiara(draw, cx, cy, size, jewel: Color, line: int) -> None:
    """Q: なだらかな山が3つ並ぶ宝冠。中央の山を高くする。"""
    peaks = [(-0.27, 0.42), (0.0, 0.58), (0.27, 0.42)]   # (x, 高さ)
    width = 0.11
    top = []
    steps = CURVE_SEGMENTS
    for i in range(steps + 1):
        x = -0.45 + 0.9 * i / steps
        rise = max(h * math.exp(-((x - px) / width) ** 2) for px, h in peaks)
        top.append((x, 0.12 - rise))
    body = top + [(0.45, 0.36), (-0.45, 0.36)]
    shapes: list[Shape] = [("poly", body)]
    shapes += [("circle", (px, 0.12 - h - 0.02, 0.06)) for px, h in peaks]
    draw_shapes(draw, shapes, cx, cy, size, spec.COLOR_GOLD,
                outline=spec.COLOR_GOLD_DARK, outline_width=line)
    draw_shapes(draw, [("circle", (0.0, 0.0, 0.085))], cx, cy, size, jewel)
    band = [("poly", [(-0.45, 0.24), (0.45, 0.24), (0.45, 0.30), (-0.45, 0.30)])]
    draw_shapes(draw, band, cx, cy, size, spec.COLOR_GOLD_DARK)


def _draw_laurel(draw, cx, cy, size, jewel: Color, line: int) -> None:
    """J: 上が開いた月桂冠。左右の枝に葉を並べ、下で結ぶ。"""
    # 横長にし、上側を大きく開ける。真円に近いと冠ではなく指輪に見える
    radius_x = 0.46
    radius = 0.40
    center_y = -0.18   # 結び目の玉がランクの文字に触れない高さ
    leaves_per_side = 7
    shapes: list[Shape] = []
    for side in (-1.0, 1.0):
        for i in range(leaves_per_side):
            # 下(0度)から上へ向かって 22〜122 度の範囲に並べる
            theta = math.radians(22.0 + 100.0 * i / (leaves_per_side - 1))
            x = side * radius_x * math.sin(theta)
            y = center_y + radius * math.cos(theta)
            tangent = math.atan2(-math.sin(theta), side * math.cos(theta))
            for offset in (-0.35, 0.35):   # 枝の外側と内側に1枚ずつ
                angle = tangent + offset * side
                lx = x + 0.07 * math.cos(angle + math.pi / 2 * side)
                ly = y + 0.07 * math.sin(angle + math.pi / 2 * side)
                shapes.append(("poly", _ellipse_polygon(lx, ly, 0.10, 0.04, angle)))
    draw_shapes(draw, shapes, cx, cy, size, spec.COLOR_GOLD,
                outline=spec.COLOR_GOLD_DARK, outline_width=line)
    draw_shapes(draw, [("circle", (0.0, center_y + radius + 0.02, 0.07))],
                cx, cy, size, jewel, outline=spec.COLOR_GOLD_DARK,
                outline_width=line)


EMBLEM_DRAWERS = {"crown": _draw_crown, "tiara": _draw_tiara, "laurel": _draw_laurel}


# ----------------------------------------------------------------------
# 表面
# ----------------------------------------------------------------------

def _draw_border(canvas: Canvas, color: Color, inset: float, width: float) -> None:
    inset = canvas.size(inset)
    radius = canvas.size(spec.CORNER_RADIUS) - inset * 0.5
    canvas.draw.rounded_rectangle(
        (inset, inset, canvas.width - inset, canvas.height - inset),
        radius=max(radius, 1), outline=color, width=max(1, int(canvas.size(width))))


def _draw_index(canvas: Canvas, suit: str, rank: str, color: Color) -> None:
    layer, draw = canvas.new_layer()
    cx = canvas.x(spec.INDEX_CENTER_X)
    _draw_rank_text(draw, rank, cx, canvas.y(spec.INDEX_RANK_Y),
                    canvas.size(spec.INDEX_RANK_SIZE),
                    canvas.size(spec.INDEX_RANK_MAX_WIDTH), color)
    draw_shapes(draw, suit_shapes(suit), cx, canvas.y(spec.INDEX_SUIT_Y),
                canvas.size(spec.INDEX_SUIT_SIZE), color)
    canvas.paste_point_symmetric(layer)


def _draw_pips(canvas: Canvas, suit: str, rank: str, color: Color) -> None:
    shapes = suit_shapes(suit)
    size = canvas.size(spec.PIP_SIZE)
    for u, v in spec.PIP_LAYOUTS[rank]:
        x = canvas.x(spec.PIP_AREA_LEFT + (spec.PIP_AREA_RIGHT - spec.PIP_AREA_LEFT) * u)
        y = canvas.y(spec.PIP_AREA_TOP + (spec.PIP_AREA_BOTTOM - spec.PIP_AREA_TOP) * v)
        draw_shapes(canvas.draw, shapes, x, y, size, color, flip=v > 0.5)


def _draw_ace(canvas: Canvas, suit: str, color: Color) -> None:
    cx, cy = canvas.x(0.5), canvas.y(0.5)
    ring = canvas.size(spec.ACE_RING_RADIUS)
    width = max(1, int(canvas.size(spec.ACE_RING_WIDTH)))
    for scale in (1.0, spec.ACE_RING_INNER_SCALE):
        r = ring * scale
        canvas.draw.ellipse((cx - r, cy - r, cx + r, cy + r),
                              outline=spec.COLOR_GOLD, width=width)
    draw_shapes(canvas.draw, suit_shapes(suit), cx, cy,
                canvas.size(spec.ACE_PIP_SIZE), color)


def _draw_face(canvas: Canvas, suit: str, rank: str, color: Color) -> None:
    left, right = canvas.x(spec.FACE_PANEL_LEFT), canvas.x(spec.FACE_PANEL_RIGHT)
    top, bottom = canvas.y(spec.FACE_PANEL_TOP), canvas.y(1.0 - spec.FACE_PANEL_TOP)
    line = max(1, int(canvas.size(spec.BORDER_WIDTH)))
    canvas.draw.rectangle((left, top, right, bottom), outline=spec.COLOR_GOLD, width=line)
    gap = line * spec.DOUBLE_LINE_GAP
    canvas.draw.rectangle((left + gap, top + gap, right - gap, bottom - gap),
                            outline=spec.COLOR_GOLD, width=max(1, line // 2))
    mid = canvas.y(0.5)
    canvas.draw.line((left + gap, mid, right - gap, mid), fill=spec.COLOR_GOLD, width=line)

    layer, draw = canvas.new_layer()
    cx = canvas.x(0.5)
    EMBLEM_DRAWERS[spec.FACE_EMBLEMS[rank]](
        draw, cx, canvas.y(spec.FACE_EMBLEM_Y), canvas.size(spec.FACE_EMBLEM_SIZE),
        color, max(1, line // 2))
    letter_y = canvas.y(spec.FACE_LETTER_Y)
    letter = canvas.size(spec.FACE_LETTER_SIZE)
    _draw_rank_text(draw, rank, cx, letter_y, letter, letter, color)
    shapes = suit_shapes(suit)
    for side in (-1.0, 1.0):
        draw_shapes(draw, shapes, cx + side * canvas.size(spec.FACE_SIDE_PIP_X), letter_y,
                    canvas.size(spec.FACE_SIDE_PIP_SIZE), color)
    canvas.paste_point_symmetric(layer)


def make_card(suit: str, rank: str) -> Image.Image:
    """表面を1枚描く。"""
    _name, color = spec.SUITS[suit]
    canvas = Canvas(spec.COLOR_PAPER)
    _draw_border(canvas, spec.COLOR_GOLD, spec.BORDER_INSET, spec.BORDER_WIDTH)
    _draw_index(canvas, suit, rank, color)

    if rank == "A":
        _draw_ace(canvas, suit, color)
    elif rank in spec.FACE_RANKS:
        _draw_face(canvas, suit, rank, color)
    else:
        _draw_pips(canvas, suit, rank, color)
    return canvas.finish()


# ----------------------------------------------------------------------
# 裏面
# ----------------------------------------------------------------------

# 雷文 1 マスの線(マスは横 6 × 縦 5 の格子、線の太さは 1 マス)。
# 底辺を隣のマスまで伸ばすと、渦が途切れずにつながる
_KEY_CELL_W = 6.0
_KEY_CELL_H = 5.0
_KEY_SEGMENTS: list[tuple[Point, Point]] = [
    ((0.5, 4.5), (6.5, 4.5)),
    ((0.5, 4.5), (0.5, 0.5)),
    ((0.5, 0.5), (4.5, 0.5)),
    ((4.5, 0.5), (4.5, 2.5)),
    ((4.5, 2.5), (2.5, 2.5)),
]


def draw_key_band(draw: ImageDraw.ImageDraw, left: float, top: float, right: float,
                  cells: int, color: Color) -> float:
    """雷文の帯を描き、帯の高さ(px)を返す。

    最後のマスの底辺は右端で止める(隣のマスが無いのに伸ばすと枠をはみ出す)。
    カードの裏面と UI の帯(ui_draw.py)で同じ雷文を使うので、公開している。
    """
    unit = (right - left) / (cells * _KEY_CELL_W + 1.0)
    for i in range(cells):
        ox = left + i * _KEY_CELL_W * unit
        for (x0, y0), (x1, y1) in _KEY_SEGMENTS:
            if i == cells - 1 and y0 == y1 == 4.5:
                x1 = _KEY_CELL_W + 0.5
            lo_x, hi_x = sorted((x0, x1))
            lo_y, hi_y = sorted((y0, y1))
            draw.rectangle((ox + (lo_x - 0.5) * unit, top + (lo_y - 0.5) * unit,
                              ox + (hi_x + 0.5) * unit, top + (hi_y + 0.5) * unit),
                             fill=color)
    return _KEY_CELL_H * unit


def make_back() -> Image.Image:
    """裏面を描く。点対称なので、どの席から見ても同じに見える。"""
    canvas = Canvas(spec.COLOR_BACK)
    w, h = canvas.width, canvas.height
    inset = canvas.size(spec.BACK_BORDER_INSET)
    line = max(1, int(canvas.size(spec.BORDER_WIDTH)))

    # 雷文の帯(上だけ描いて 180 度回す)
    layer, draw = canvas.new_layer()
    gap = line * spec.DOUBLE_LINE_GAP
    band_left = inset + gap
    band_top = canvas.y(spec.BACK_KEY_BAND_TOP)
    band_h = draw_key_band(draw, band_left, band_top, w - band_left,
                            spec.BACK_KEY_CELLS, spec.COLOR_GOLD)
    canvas.paste_point_symmetric(layer)

    # 内側の枠と、その中の斜め格子
    field = (band_left, band_top + band_h + gap, w - band_left, h - band_top - band_h - gap)
    lattice, lattice_draw = canvas.new_layer()
    step = canvas.size(spec.BACK_LATTICE_STEP)
    span = int((w + h) / step) + 2
    # 線がカードの中心を通るように起点を決める。ずれると点対称にならない
    falling = (w - h) * 0.5
    rising = (w + h) * 0.5
    for i in range(-span, span + 1):
        offset = i * step
        lattice_draw.line((falling + offset, 0, falling + offset + h, h),
                          fill=spec.COLOR_BACK_LINE, width=line)
        lattice_draw.line((rising + offset, 0, rising + offset - h, h),
                          fill=spec.COLOR_BACK_LINE, width=line)
    clip = Image.new("L", (w, h), 0)
    ImageDraw.Draw(clip).rectangle(field, fill=255)
    lattice.putalpha(ImageChops.multiply(lattice.getchannel("A"), clip))
    canvas.image.alpha_composite(lattice)
    canvas.draw.rectangle(field, outline=spec.COLOR_GOLD, width=line)
    _draw_border(canvas, spec.COLOR_GOLD, spec.BACK_BORDER_INSET, spec.BORDER_WIDTH)

    # 中央のメダル
    _draw_medallion(canvas.draw, w * 0.5, h * 0.5, canvas.size(spec.BACK_MEDALLION_RADIUS), line)
    return canvas.finish()


def _draw_medallion(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float,
                    line: int) -> None:
    """裏面中央のメダル: 紺の円に金の二重の輪と、ヴェルギナの太陽。"""
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                   fill=spec.COLOR_BACK, outline=spec.COLOR_GOLD, width=line * 2)
    inner = radius * spec.BACK_MEDALLION_INNER
    draw.ellipse((cx - inner, cy - inner, cx + inner, cy + inner),
                   outline=spec.COLOR_GOLD, width=line)

    core = radius * spec.BACK_SUN_CORE
    rays = spec.BACK_SUN_RAYS
    half_angle = math.pi / rays * spec.BACK_SUN_RAY_WIDTH
    base = core * spec.BACK_SUN_RAY_BASE
    for i in range(rays):
        angle = 2.0 * math.pi * i / rays - math.pi / 2
        ratio = spec.BACK_SUN_RAY_LONG if i % 2 == 0 else spec.BACK_SUN_RAY_SHORT
        length = radius * ratio
        points = [
            (cx + base * math.cos(angle - half_angle), cy + base * math.sin(angle - half_angle)),
            (cx + length * math.cos(angle), cy + length * math.sin(angle)),
            (cx + base * math.cos(angle + half_angle), cy + base * math.sin(angle + half_angle)),
        ]
        draw.polygon(points, fill=spec.COLOR_GOLD)
    draw.ellipse((cx - core, cy - core, cx + core, cy + core), fill=spec.COLOR_GOLD,
                   outline=spec.COLOR_GOLD_DARK, width=line)
