"""8方向の見下ろしの疑似3D: キャラを立体の部品人形として置き、8方向から見た絵を同じ定義から作る(GRADIENT の方式).

出典: GRADIENT の Tools/Sprites/rig.py と raster.py の塗り(2026-11-25 移植。
名前を snake_case に直した以外は元のまま。元の立ち位置と向きのクラス Frame は、1コマの画像の型とぶつかるので Facing にした)。

座標:
    ワールド … X: 東(画面右) / Y: 南(画面の手前) / Z: 上。単位は画面のピクセル
    ローカル … キャラから見た座標。x: キャラの右手側 / y: 前 / z: 上
投影:
    少し上から見下ろす正射影。高さはそのまま画面の上下に、奥行きは TILT の分だけ上下にずれる。
    手前にあるものほど後に描く(画家のアルゴリズム)。
キャラの絵:
    SPRITE_W × SPRITE_H のコマで、足元の中心が ANCHOR に来る。キャラより大きいエフェクトは CanvasSpec の offset
    だけずらしたキャンバスに描く(キャラ座標の (x, y) がキャンバスの (x + ox, y + oy))。
    見下ろしの角度・コマの大きさ・足元の位置を変えるなら、このファイルの定数を直す(実例が GRADIENT だけなので設定項目にしていない)。
色:
    色キー(1文字)とパレット(CSS の色)。半透明は Canvas.blend で重ね塗りし、書き出しで合成する(raster.key_resolver)。

8方向の順は 東・南東・南・南西・西・北西・北・北東。画面座標(下が +y)での角度 = 45° × 番号。
落とし穴(前後関係・傾き・手描きの頭との組み合わせ)は craft-sprite の references/pitfalls.md の「8方向」。
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

from sprite.raster import (
    NEIGHBORS_4,
    Bounds,
    Canvas,
    Mask,
    Point,
    Rows,
)

SPRITE_W = 64
SPRITE_H = 64
OUTLINE = "K"  # 輪郭線の色キー(手本のパレットはこのキーを黒っぽい色にする)

DIRECTION_NAMES = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"]
DIRECTION_STEP_DEG = 45.0
FRONT_DIRECTION = 2  # 南(正面)。向きの無いもの(1行のシート)はこの向きで描く

# 正面寄りに見せたいので浅めに見下ろす。深くすると顔が下に寄って頭頂ばかり見える
TILT_DEG = 20.0
TILT_SIN = math.sin(math.radians(TILT_DEG))
TILT_COS = math.cos(math.radians(TILT_DEG))
TILT_TAN = math.tan(math.radians(TILT_DEG))
ANCHOR: Point = (32.0, 58.0)  # 足元の中心が来る画面上の位置

Vec3 = tuple[float, float, float]
VIEW: Vec3 = (0.0, TILT_COS, TILT_SIN)  # 見ている人のほうへ向かう向き

# 面の向きで色を変えるときの、光の向き(左上の手前から)
_LIGHT_RAW: Vec3 = (-0.6, 0.5, 0.6)
_LIGHT_LEN = math.sqrt(sum(c * c for c in _LIGHT_RAW))
LIGHT: Vec3 = (
    _LIGHT_RAW[0] / _LIGHT_LEN,
    _LIGHT_RAW[1] / _LIGHT_LEN,
    _LIGHT_RAW[2] / _LIGHT_LEN,
)

# 表面に貼る模様の辺を細かく割る間隔。曲面に沿わせるため
PATCH_STEP_DEG = 6.0
PATCH_STEP_PX = 1.5
PIXEL_CENTER = 0.5  # 画素の中心(塗るかどうかは、画素の中心が形の内側かで決める)
EDGE_RADIUS = 0.5  # 筒の面どうしの継ぎ目に塗る、辺の太さ(半径)


CELL_BOUNDS: Bounds = (0, 0, SPRITE_W, SPRITE_H)  # キャラの絵の範囲(描く座標)


class CellCanvas(Canvas[str]):
    """色キーのキャンバス。部品を「輪郭を外周へ描いてから塗る」(part)の既定の輪郭を OUTLINE にしたもの.

    fill_bounds は、組み込みの部品(球・筒・帯など)が形を塗る範囲(描く座標)。既定はキャラの絵の範囲で、
    キャンバスがそれより大きくても、はみ出した部分は塗られない(GRADIENT の絵はこの切り方で描かれている)。
    """

    def __init__(self, size: tuple[int, int], offset: tuple[int, int] = (0, 0), fill_bounds: Bounds = CELL_BOUNDS) -> None:
        super().__init__(size, offset)
        self.fill_bounds = fill_bounds

    def part(
        self,
        mask: Mask,
        fill: str,
        shade: str | None = None,
        outline: str | None = OUTLINE,
        light: str | None = None,
        outline_onto: set[str] | None = None,
    ) -> None:
        """輪郭を先に外周へ描いてから塗る。輪郭が背後の部品との境目になる."""
        if outline is not None:
            self.outline(mask, outline, outline_onto)
        self.paint(mask, fill, shade, light)


@dataclass(frozen=True)
class CanvasSpec:
    """1コマのキャンバスの大きさ・キャラ座標から見たずれ・向きの数(シートの行数).

    centered は、ゲームでの置き方。True ならキャンバスの中心を当たった点などに置く
    (魔力弾・火花など)。False なら足元をキャラの足元にそろえて置く(キャラ・斬撃など)。
    fill_to_canvas を True にすると、組み込みの部品がキャンバス全体まで塗る(キャラの絵の範囲で切らない)。
    64×64 に収まらない大きなキャラを、大きいキャンバスで描くときに使う(手本の GRADIENT は既定の False で描かれている)。
    """

    width: int = SPRITE_W
    height: int = SPRITE_H
    offset: tuple[int, int] = (0, 0)
    directions: int = 8
    centered: bool = False
    fill_to_canvas: bool = False

    def new(self) -> CellCanvas:
        canvas = CellCanvas((self.width, self.height), self.offset)
        if self.fill_to_canvas:
            canvas.fill_bounds = canvas.bounds()
        return canvas

    def anchor(self) -> list[int]:
        """コマの中で、ゲームの位置(キャラの足元、または当たった点などの中心)に合わせる画素."""
        if self.centered:
            return [self.width // 2, self.height // 2]
        ox, oy = self.offset
        return [round(ANCHOR[0]) + ox, round(ANCHOR[1]) + oy]


def pixel_span(lo: float, hi: float, start: int, stop: int) -> range:
    """lo〜hi にかかる画素の番号(start 以上 stop 未満に切る)."""
    return range(max(start, math.floor(lo)), min(stop, math.ceil(hi) + 1))


def fill_polygon(pts: list[Point], bounds: Bounds = CELL_BOUNDS) -> Mask:
    """画素の中心が多角形の内側にある画素を集める(偶奇規則).

    bounds(x0, y0, x1, y1)の範囲で切る。既定はキャラの絵の範囲(範囲を広げると絵の端の影が変わる: GRADIENT の LESSONS)。
    キャラの絵より大きいキャンバスに描くときは、そのキャンバスの範囲(Canvas.bounds())を渡す。
    """
    if len(pts) < 3:
        return set()
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    bx0, by0, bx1, by1 = bounds
    row_range = pixel_span(min(ys), max(ys), by0, by1)
    col_range = pixel_span(min(xs), max(xs), bx0, bx1)
    mask: Mask = set()
    for y in row_range:
        cy = y + PIXEL_CENTER
        for x in col_range:
            cx = x + PIXEL_CENTER
            inside = False
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 > cy) != (y2 > cy) and cx < x1 + (cy - y1) * (x2 - x1) / (y2 - y1):
                    inside = not inside
            if inside:
                mask.add((x, y))
    return mask


def fill_ellipse(cx: float, cy: float, rx: float, ry: float, bounds: Bounds = CELL_BOUNDS) -> Mask:
    """楕円(bounds の範囲で切る。既定はキャラの絵の範囲)."""
    bx0, by0, bx1, by1 = bounds
    mask: Mask = set()
    for y in pixel_span(cy - ry, cy + ry, by0, by1):
        for x in pixel_span(cx - rx, cx + rx, bx0, bx1):
            dx = (x + PIXEL_CENTER - cx) / rx
            dy = (y + PIXEL_CENTER - cy) / ry
            if dx * dx + dy * dy <= 1.0:
                mask.add((x, y))
    return mask


def fill_capsule(p0: Point, p1: Point, r0: float, r1: float, bounds: Bounds = CELL_BOUNDS) -> Mask:
    """両端の太さが違うカプセル(腕・剣・髪の房など。bounds の範囲で切る。既定はキャラの絵の範囲)."""
    (x0, y0), (x1, y1) = p0, p1
    vx, vy = x1 - x0, y1 - y0
    length2 = vx * vx + vy * vy
    reach = max(r0, r1)
    bx0, by0, bx1, by1 = bounds
    mask: Mask = set()
    for y in pixel_span(min(y0, y1) - reach, max(y0, y1) + reach, by0, by1):
        for x in pixel_span(min(x0, x1) - reach, max(x0, x1) + reach, bx0, bx1):
            px, py = x + PIXEL_CENTER - x0, y + PIXEL_CENTER - y0
            t = 0.0 if length2 == 0 else max(0.0, min(1.0, (px * vx + py * vy) / length2))
            dx, dy = px - t * vx, py - t * vy
            r = r0 + (r1 - r0) * t
            if dx * dx + dy * dy <= r * r:
                mask.add((x, y))
    return mask


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    """外積(板の面を張る向きを、表の向きと上の向きから作る。HoutiDungeon で追加)."""
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def project(p: Vec3) -> Point:
    return (ANCHOR[0] + p[0], ANCHOR[1] - (p[2] - p[1] * TILT_TAN))


def depth(p: Vec3) -> float:
    return p[1] * TILT_COS + p[2] * TILT_SIN


class Facing:
    """キャラの立ち位置と向き。ローカル座標をワールド座標に直す。

    stretch は体の伸び縮み(MagicDungeon で追加)。高さを stretch 倍、前後左右を 1/√stretch 倍にして
    体積を保ったまま、跳ぶときに伸び・着地でつぶれる。位置(world)にだけかけ、向き(dir)にはかけない。
    球の半径にはかからないので、頭や手は丸いまま位置だけが動く(つぶれた頭はドット絵では崩れて見える)。
    """

    def __init__(self, dir_index: int, offset: Vec3 = (0.0, 0.0, 0.0), stretch: float = 1.0) -> None:
        angle = math.radians(DIRECTION_STEP_DEG * dir_index)
        self._fwd = (math.cos(angle), math.sin(angle))
        # 前を向いたときの右手側。南を向けば西(画面左)になる
        self._right = (-math.sin(angle), math.cos(angle))
        self._offset = offset
        self._stretch = stretch
        self._spread = 1.0 / math.sqrt(stretch)

    def dir(self, local: Vec3) -> Vec3:
        lx, ly, lz = local
        return (
            lx * self._right[0] + ly * self._fwd[0],
            lx * self._right[1] + ly * self._fwd[1],
            lz,
        )

    def world(self, local: Vec3) -> Vec3:
        lx, ly, lz = local
        if self._stretch != 1.0:
            lx, ly, lz = lx * self._spread, ly * self._spread, lz * self._stretch
        x, y, z = self.dir((lx, ly, lz))
        return (x + self._offset[0], y + self._offset[1], z + self._offset[2])


def add(a: Vec3, b: Vec3, scale: float = 1.0) -> Vec3:
    return (
        a[0] + b[0] * scale,
        a[1] + b[1] * scale,
        a[2] + b[2] * scale,
    )


def normalize(v: Vec3) -> Vec3:
    length = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    return (v[0] / length, v[1] / length, v[2] / length)


def toward(start: Vec3, end: Vec3) -> Vec3:
    """start から end へ向かう向き(長さ1)."""
    return normalize((end[0] - start[0], end[1] - start[1], end[2] - start[2]))


def guard_axis(blade: Vec3) -> Vec3:
    """剣の鍔の向き。剣身と直交し、なるべく左右に伸びる向き。"""
    x, y, z = blade
    axis = (-z, 0.0, x)
    if abs(axis[0]) + abs(axis[2]) < 0.2:  # 剣先がほぼ前後を向くときは上下に伸ばす
        axis = (y, -x, 0.0)
    return normalize(axis)


def densify(poly: list[Point], step_u: float, step_v: float) -> list[Point]:
    """パラメータ空間の多角形の辺を細かく割る。"""
    out: list[Point] = []
    for i in range(len(poly)):
        (u0, v0), (u1, v1) = poly[i], poly[(i + 1) % len(poly)]
        count = max(1, math.ceil(max(abs(u1 - u0) / step_u, abs(v1 - v0) / step_v)))
        for k in range(count):
            t = k / count
            out.append((u0 + (u1 - u0) * t, v0 + (v1 - v0) * t))
    return out


def clip_visible(
    poly: list[Point], visible_fn: Callable[[float, float], float]
) -> list[Point]:
    """パラメータ空間の多角形を「visible_fn ≥ 0(見える側)」で切り取る."""
    out: list[Point] = []
    for i in range(len(poly)):
        cur, nxt = poly[i], poly[(i + 1) % len(poly)]
        fc, fn = visible_fn(*cur), visible_fn(*nxt)
        if fc >= 0:
            out.append(cur)
        if (fc >= 0) != (fn >= 0):
            t = fc / (fc - fn)
            out.append((cur[0] + (nxt[0] - cur[0]) * t, cur[1] + (nxt[1] - cur[1]) * t))
    return out


ColorFn = Callable[
    [float, float, float], str
]  # (高さ, 光の当たり具合, 方位角) → 色キー
# (画面の x, y, 高さ, 光の当たり具合, 方位角) → 色キー。ピクセルごとに色を変えるとき用
PixelColorFn = Callable[[int, int, float, float, float], str]


def lit(fill: str, shade: str, light: str | None = None) -> ColorFn:
    """面の向きで塗り分ける色。光に背を向けた面を影、正対した面を明るくする。"""

    def fn(z: float, lambert: float, _az: float) -> str:
        if lambert < -0.15:
            return shade
        if light is not None and lambert > 0.55:
            return light
        return fill

    return fn


class Drawable(ABC):
    """奥行きで並べて描く部品。bias で描く順を微調整できる."""

    def __init__(self, bias: float = 0.0) -> None:
        self._bias = bias
        self._pinned_key: float | None = None

    def sort_key(self) -> float:
        if self._pinned_key is not None:
            return self._pinned_key
        return self.depth() + self._bias

    def pin_sort_key(self, key: float) -> None:
        """描く順を、ほかの部品との関係で決めた値に固定する。

        部品の中心どうしの奥行き比べが、大きく傾いた姿勢で見た目と合わなくなるときに使う
        (例: のけぞると首の後ろの布が頭より手前と判定される)。
        """
        self._pinned_key = key

    @abstractmethod
    def depth(self) -> float: ...

    @abstractmethod
    def draw(self, cv: CellCanvas) -> None: ...


TUCK_GAP = 0.01  # 覆う部品との奥行きの差。同じ値だと並べ替えの順しだいになるので、わずかに奥へずらす


def tuck(inner: list[Drawable], outer: Drawable, gap: float = TUCK_GAP) -> list[Drawable]:
    """inner(脚など)を、それを覆う outer(スカート・ローブ・腰巻き)より必ず奥に描く.

    描く順は部品の中心どうしの奥行きで決まる。沈む・つぶれる動き(bob・stretch)で覆う側の中心が下がると、
    中にあるはずの脚の中心のほうが手前と判定され、脚がスカートの上に描かれる。中にあるものは順を固定する。
    出典: MagicDungeon。HoutiDungeon でも同じものが要ったので本体に移した。
    """
    limit = outer.sort_key() - gap
    for part in inner:
        part.pin_sort_key(min(part.sort_key(), limit))
    return inner


def ground_ellipse(rx: float, ry: float, bounds: Bounds = CELL_BOUNDS) -> Mask:
    """足元を中心にした影の楕円。キャラの絵の影と、地面に別に描く影(開始の演出)で同じ形にする."""
    return fill_ellipse(ANCHOR[0], ANCHOR[1] + PIXEL_CENTER, rx, ry, bounds)


class Ground(Drawable):
    """足元の影。いつもいちばん先に描く。"""

    def __init__(self, rx: float, ry: float, color: str) -> None:
        super().__init__()
        self._rx, self._ry, self._color = rx, ry, color

    def depth(self) -> float:
        return -math.inf

    def draw(self, cv: CellCanvas) -> None:
        cv.paint(ground_ellipse(self._rx, self._ry, cv.fill_bounds), self._color)


class Ribbon(Drawable):
    """点列をつないだ太い線(腕・脚・剣・髪の房・マフラーの尾・光輪)。

    color は高さごとの (塗り, 影) を返す。髪の毛先だけ色を変える、などに使う。
    """

    def __init__(
        self,
        points: list[Vec3],
        radii: list[float],
        color: Callable[[float], tuple[str, str | None]],
        outline: str | None = OUTLINE,
        light: str | None = None,
        bias: float = 0.0,
        outline_skip: set[str] | None = None,
    ) -> None:
        super().__init__(bias)
        self._points, self._radii = points, radii
        self._color, self._outline, self._light = color, outline, light
        self._outline_skip = outline_skip

    def depth(self) -> float:
        return sum(depth(p) for p in self._points) / len(self._points)

    def draw(self, cv: CellCanvas) -> None:
        segments: list[tuple[Mask, float]] = []
        for i in range(len(self._points) - 1):
            p0, p1 = self._points[i], self._points[i + 1]
            mask = fill_capsule(project(p0), project(p1), self._radii[i], self._radii[i + 1], cv.fill_bounds)
            segments.append((mask, (p0[2] + p1[2]) / 2))
        union: Mask = set().union(*(m for m, _ in segments)) if segments else set()
        if self._outline is not None:
            cv.outline(union, self._outline, skip=self._outline_skip)
        for mask, z in segments:
            fill, shade = self._color(z)
            cv.paint(mask, fill, shade, self._light, union)


def tube(
    p0: Vec3,
    p1: Vec3,
    r0: float,
    r1: float,
    fill: str,
    shade: str | None = None,
    outline: str | None = OUTLINE,
    light: str | None = None,
    bias: float = 0.0,
    outline_skip: set[str] | None = None,
) -> Ribbon:
    return Ribbon(
        [p0, p1],
        [r0, r1],
        lambda _z: (fill, shade),
        outline,
        light,
        bias,
        outline_skip,
    )


class SpherePatch:
    """球の表面に貼る模様(顔・前髪・フードの開口など)。

    poly は (方位角, 仰角) の度数。方位角 0 がキャラの正面、正がキャラの右手側。
    """

    def __init__(
        self,
        poly: list[Point],
        fill: str,
        shade: str | None = None,
        outline: str | None = None,
        outline_onto: set[str] | None = None,
    ) -> None:
        self._poly = densify(poly, PATCH_STEP_DEG, PATCH_STEP_DEG)
        self._fill, self._shade = fill, shade
        self._outline, self._outline_onto = outline, outline_onto

    def draw(self, cv: CellCanvas, ball: Ball) -> None:
        visible = clip_visible(
            self._poly, lambda az, el: dot(ball.normal(az, el), VIEW)
        )
        mask = fill_polygon([project(ball.surface(az, el)) for az, el in visible], cv.fill_bounds)
        if self._outline is not None:
            cv.outline(mask, self._outline, self._outline_onto)
        cv.paint(mask, self._fill, self._shade)


class SphereStamp:
    """球の表面の1点に置く小さな絵(目・口)。

    pick(正対の度合い, 画面上で中心より左か) → (絵, 絵の中で表面の点に合わせる位置)。
    """

    VISIBLE_MIN = 0.35

    def __init__(
        self,
        az: float,
        el: float,
        pick: Callable[[float, bool], tuple[Rows, Point]],
    ) -> None:
        self._az, self._el, self._pick = az, el, pick

    def draw(self, cv: CellCanvas, ball: Ball) -> None:
        facing = dot(ball.normal(self._az, self._el), VIEW)
        if facing < self.VISIBLE_MIN:
            return
        sx, sy = project(ball.surface(self._az, self._el))
        rows, (ax, ay) = self._pick(facing, sx < project(ball.center())[0])
        cv.stamp(round(sx - ax), round(sy - ay), rows)


class Ball(Drawable):
    """球(頭・フード・手)。表面に模様と小さな絵を貼れる。"""

    def __init__(
        self,
        facing: Facing,
        center: Vec3,
        radius: float,
        fill: str,
        shade: str | None = None,
        outline: str | None = OUTLINE,
        patches: list[SpherePatch] | None = None,
        stamps: list[SphereStamp] | None = None,
        bias: float = 0.0,
        outline_skip: set[str] | None = None,
    ) -> None:
        super().__init__(bias)
        self._facing, self._center, self._radius = facing,center, radius
        self._fill, self._shade, self._outline = fill, shade, outline
        self._patches = patches or []
        self._stamps = stamps or []
        # 同じ素材の球を重ねて形を作るとき(羊毛のもこもこ)、球どうしの境目に輪郭線を引かない(HoutiDungeon で追加)
        self._outline_skip = outline_skip

    def center(self) -> Vec3:
        return self._facing.world(self._center)

    def normal(self, az: float, el: float) -> Vec3:
        az, el = math.radians(az), math.radians(el)
        return self._facing.dir(
            (math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))
        )

    def surface(self, az: float, el: float) -> Vec3:
        return add(self.center(), self.normal(az, el), self._radius)

    def depth(self) -> float:
        return depth(self.center())

    def draw(self, cv: CellCanvas) -> None:
        cx, cy = project(self.center())
        # 見下ろしているぶん、球は縦に 1/cos だけ伸びて写る
        mask = fill_ellipse(cx, cy, self._radius, self._radius / TILT_COS, cv.fill_bounds)
        if self._outline is not None:
            cv.outline(mask, self._outline, skip=self._outline_skip)
        cv.paint(mask, self._fill, self._shade)
        for patch in self._patches:
            patch.draw(cv, self)
        for stamp in self._stamps:
            stamp.draw(cv, self)


Ring = tuple[float, float, float]  # (高さ, 左右の半径, 前後の半径)


class SurfacePatch:
    """筒の表面に貼る模様(服の前合わせ・襟など)。poly は (方位角[度], 高さ)."""

    def __init__(
        self, poly: list[Point], fill: str, shade: str | None = None
    ) -> None:
        self._poly = densify(poly, PATCH_STEP_DEG, PATCH_STEP_PX)
        self._fill, self._shade = fill, shade

    def draw(self, cv: CellCanvas, body: Frustum) -> None:
        visible = clip_visible(self._poly, lambda az, z: dot(body.normal(az), VIEW))
        mask = fill_polygon([project(body.surface(az, z)) for az, z in visible], cv.fill_bounds)
        cv.paint(mask, self._fill, self._shade)


class Frustum(Drawable):
    """輪切りの楕円を縦に重ねた筒(胴・外套・スカート・後ろ髪)。

    面ごとに光の当たり具合で色を変えるので、向きを変えても立体感が保たれる。
    az_range で筒の一部だけにできる(後ろ髪は背中側の半分だけ)。
    hem は裾の高さのずらし(方位角 → 高さの差)。裂けた裾などに使う。
    top は上端の高さのずらし(方位角 → 高さの差)。見下ろすと輪の上端は奥ほど高く写るので、
    それを打ち消して上端を画面上でまっすぐにするときに使う(マフラーが頬に食い込まないように)。
    sway は高さごとのずれ(高さ → ローカルの (x, y))。髪やスカートの揺れ、
    前傾、走ったときに裾が後ろへなびく表現に使う。
    pixel_color を渡すと、面ごとの1色ではなくピクセルごとに色を決める
    (高さでなめらかに色を変えるグラデーション用)。ピクセルの高さは面の上端と下端から求める。
    """

    SEGMENTS = 32

    def __init__(
        self,
        facing: Facing,
        rings: list[Ring],
        color: ColorFn,
        outline: str | None = OUTLINE,
        az_range: tuple[float, float] = (-180.0, 180.0),
        hem: Callable[[float], float] | None = None,
        sway: Callable[[float], tuple[float, float]] | None = None,
        patches: list[SurfacePatch] | None = None,
        bias: float = 0.0,
        outline_skip: set[str] | None = None,
        top: Callable[[float], float] | None = None,
        pixel_color: PixelColorFn | None = None,
    ) -> None:
        super().__init__(bias)
        self._facing, self._rings, self._color = facing,rings, color
        self._pixel_color = pixel_color
        self._outline, self._az_range = outline, az_range
        self._outline_skip = outline_skip
        self._hem = hem or (lambda _az: 0.0)
        self._top = top or (lambda _az: 0.0)
        self._sway = sway or (lambda _z: (0.0, 0.0))
        self._patches = patches or []

    def _radii(self, z: float) -> tuple[float, float]:
        rings = self._rings
        if z >= rings[0][0]:
            return rings[0][1], rings[0][2]
        for (z0, rx0, ry0), (z1, rx1, ry1) in zip(rings, rings[1:]):
            if z1 <= z <= z0:
                t = (z0 - z) / (z0 - z1)
                return rx0 + (rx1 - rx0) * t, ry0 + (ry1 - ry0) * t
        return rings[-1][1], rings[-1][2]

    def normal(self, az: float) -> Vec3:
        az = math.radians(az)
        return self._facing.dir((math.sin(az), math.cos(az), 0.0))

    def surface(self, az: float, z: float) -> Vec3:
        rx, ry = self._radii(z)
        az = math.radians(az)
        dx, dy = self._sway(z)
        return self._facing.world((rx * math.sin(az) + dx, ry * math.cos(az) + dy, z))

    def depth(self) -> float:
        mid = (self._rings[0][0] + self._rings[-1][0]) / 2
        a0, a1 = self._az_range
        center_az = (a0 + a1) / 2
        rx, ry = self._radii(mid)
        # 筒の一部(後ろ髪など)は、その部分のある側に寄せて奥行きを測る
        reach = 0.0 if a1 - a0 >= 360 else 0.6 * ry
        return depth(
            self._facing.world(
                (
                    reach * math.sin(math.radians(center_az)),
                    reach * math.cos(math.radians(center_az)),
                    mid,
                )
            )
        )

    def _quad_color(
        self,
        corners: list[Vec3],
        z_top: float,
        z_bot: float,
        lambert: float,
        az: float,
    ) -> Callable[[int, int], str]:
        """1つの面の、ピクセル位置 → 色キー。"""
        if self._pixel_color is None:
            flat = self._color((z_top + z_bot) / 2, lambert, az)
            return lambda _x, _y: flat
        pixel = self._pixel_color
        y_top = (project(corners[0])[1] + project(corners[1])[1]) / 2
        y_bot = (project(corners[2])[1] + project(corners[3])[1]) / 2
        span = y_bot - y_top

        def fn(x: int, y: int) -> str:
            k = 0.0 if span == 0 else max(0.0, min(1.0, (y + 0.5 - y_top) / span))
            return pixel(x, y, z_top + (z_bot - z_top) * k, lambert, az)

        return fn

    def draw(self, cv: CellCanvas) -> None:
        a0, a1 = self._az_range
        azs = [a0 + (a1 - a0) * i / self.SEGMENTS for i in range(self.SEGMENTS + 1)]
        last = len(self._rings) - 1
        quads: list[tuple[float, Mask, Callable[[int, int], str]]] = []
        for ri in range(last):
            for ai in range(self.SEGMENTS):
                az_l, az_r = azs[ai], azs[ai + 1]
                z_top_l = self._rings[ri][0] + (self._top(az_l) if ri == 0 else 0.0)
                z_top_r = self._rings[ri][0] + (self._top(az_r) if ri == 0 else 0.0)
                z_bot_l = self._rings[ri + 1][0] + (
                    self._hem(az_l) if ri + 1 == last else 0.0
                )
                z_bot_r = self._rings[ri + 1][0] + (
                    self._hem(az_r) if ri + 1 == last else 0.0
                )
                corners = [
                    self.surface(az_l, z_top_l),
                    self.surface(az_r, z_top_r),
                    self.surface(az_r, z_bot_r),
                    self.surface(az_l, z_bot_l),
                ]
                az_mid = (az_l + az_r) / 2
                quad_depth = sum(depth(c) for c in corners) / 4
                lambert = dot(self.normal(az_mid), LIGHT)
                mask = fill_polygon([project(c) for c in corners], cv.fill_bounds)
                # 隣の面と隙間ができないよう、輪郭の外へ1ピクセル広げずに辺の点も含める
                for c0, c1 in zip(corners, corners[1:] + corners[:1]):
                    mask |= fill_capsule(project(c0), project(c1), EDGE_RADIUS, EDGE_RADIUS, cv.fill_bounds)
                z_top, z_bot = (z_top_l + z_top_r) / 2, (z_bot_l + z_bot_r) / 2
                quads.append(
                    (quad_depth, mask, self._quad_color(corners, z_top, z_bot, lambert, az_mid))
                )
        union: Mask = set().union(*(m for _, m, _ in quads)) if quads else set()
        if self._outline is not None:
            cv.outline(union, self._outline, skip=self._outline_skip)
        for _, mask, color in sorted(quads, key=lambda q: q[0]):
            for x, y in mask:
                cv.put(x, y, color(x, y))
        for patch in self._patches:
            patch.draw(cv, self)


class GlassPane(Drawable):
    """空間に置いた平らな半透明の板(ガラスの翼の欠片など)。頂点はワールド座標。

    下の色に重ねて透けて見える。色はピクセルの位置ごとに color で決める(グラデーション)。
    黒い輪郭線は付けず、縁だけを rim の色にしてガラスの縁らしく見せる。
    """

    def __init__(
        self,
        points: list[Vec3],
        color: Callable[[int, int], str],
        rim: str,
        bias: float = 0.0,
    ) -> None:
        super().__init__(bias)
        self._points, self._color, self._rim = points, color, rim

    def depth(self) -> float:
        return sum(depth(p) for p in self._points) / len(self._points)

    def draw(self, cv: CellCanvas) -> None:
        mask = fill_polygon([project(p) for p in self._points], cv.fill_bounds)
        rim = {
            (x, y)
            for x, y in mask
            if any((x + dx, y + dy) not in mask for dx, dy in NEIGHBORS_4)
        }
        cv.blend(mask, lambda x, y: self._rim if (x, y) in rim else self._color(x, y))


def plane_normal(points: list[Vec3]) -> Vec3:
    """多角形の面の向き(ニューウェルの方法。頂点が少しずれて同じ平面に乗っていなくても安定する)."""
    nx = ny = nz = 0.0
    for (x0, y0, z0), (x1, y1, z1) in zip(points, points[1:] + points[:1]):
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length == 0.0:
        return (0.0, 1.0, 0.0)
    return (nx / length, ny / length, nz / length)


PlateMark = tuple[list[Vec3], str]  # 板の表に描く模様(ワールド座標の頂点, 色キー)。紋章・札の文字など


class Plate(Drawable):
    """空間に置いた平らな不透明の板(盾・本・獣の耳・刃・札・羽根。HoutiDungeon で追加)。

    筒(Frustum)や球(Ball)では厚みの無い物が作れず、GlassPane は半透明で輪郭線も無いため。
    points はワールド座標の頂点(ほぼ同じ平面の上)。front はワールドで「表」が向く向き(省略すると頂点の並びから決める)。
    見えている側の面の向きと光の向きで、表は fill / shade / light、裏は back / back_shade で塗る(lit と同じしきい値)。
    cull_back なら裏から見えるときは描かない(耳の内側・盾の紋章のように、表にだけある部品)。
    marks は表から見えるときだけ上に描く模様(輪郭線なし)。
    """

    SHADE_BELOW = -0.15  # lit と同じしきい値(面が光に背を向けたら影の色)
    LIGHT_ABOVE = 0.55

    def __init__(
        self,
        points: list[Vec3],
        fill: str,
        shade: str | None = None,
        light: str | None = None,
        back: str | None = None,
        back_shade: str | None = None,
        front: Vec3 | None = None,
        outline: str | None = OUTLINE,
        cull_back: bool = False,
        marks: list[PlateMark] | None = None,
        bias: float = 0.0,
        outline_skip: set[str] | None = None,
    ) -> None:
        super().__init__(bias)
        self._points = points
        normal = plane_normal(points)
        if front is not None and dot(normal, front) < 0:
            normal = (-normal[0], -normal[1], -normal[2])
        self._normal = normal
        self._fill, self._shade, self._light = fill, shade, light
        self._back = back if back is not None else fill
        self._back_shade = back_shade if back_shade is not None else shade
        self._outline, self._cull_back = outline, cull_back
        self._marks = marks or []
        self._outline_skip = outline_skip

    def depth(self) -> float:
        return sum(depth(p) for p in self._points) / len(self._points)

    def front_visible(self) -> bool:
        return dot(self._normal, VIEW) >= 0.0

    def draw(self, cv: CellCanvas) -> None:
        showing_front = self.front_visible()
        if self._cull_back and not showing_front:
            return
        mask = fill_polygon([project(p) for p in self._points], cv.fill_bounds)
        if not mask:
            return
        n = self._normal if showing_front else (-self._normal[0], -self._normal[1], -self._normal[2])
        lambert = dot(n, LIGHT)
        fill, shade = (self._fill, self._shade) if showing_front else (self._back, self._back_shade)
        light = self._light if showing_front and lambert > self.LIGHT_ABOVE else None
        if lambert < self.SHADE_BELOW and shade is not None:
            fill, shade = shade, None  # 光に背を向けた面は、面全体を影の色にする(縁の影は付けない)
        if self._outline is not None:
            cv.outline(mask, self._outline, skip=self._outline_skip)
        cv.paint(mask, fill, shade, light)
        if not showing_front:
            return
        for points, key in self._marks:
            mark = fill_polygon([project(p) for p in points], cv.fill_bounds) & mask
            for x, y in mark:
                cv.put(x, y, key)


class Glow(Drawable):
    """光のにじみ(杖の宝珠・ランタン・狐火・聖なる光。HoutiDungeon で追加)。

    半透明の色キーを、外側の大きい円から内側の小さい円へ重ね塗りする(重なった中心ほど濃くなり、にじんで見える)。
    radii と keys は外側から順。core を渡すと中心に不透明な芯を置く(小さい白い芯があると光源の位置が読める)。
    円は画面の上で丸い(光の玉はどの向きから見ても丸いため。見下ろしでつぶさない)。
    """

    def __init__(
        self,
        center: Vec3,
        radii: list[float],
        keys: list[str],
        core: str | None = None,
        core_radius: float = 0.0,
        bias: float = 0.0,
    ) -> None:
        super().__init__(bias)
        if len(radii) != len(keys):
            raise ValueError(f"Glow: radii({len(radii)})と keys({len(keys)})の数が違う")
        self._center, self._radii, self._keys = center, radii, keys
        self._core, self._core_radius = core, core_radius

    def depth(self) -> float:
        return depth(self._center)

    def draw(self, cv: CellCanvas) -> None:
        sx, sy = project(self._center)
        for radius, key in zip(self._radii, self._keys):
            if radius <= 0.0:
                continue
            cv.blend(fill_ellipse(sx, sy, radius, radius, cv.fill_bounds), lambda _x, _y, k=key: k)
        if self._core is not None and self._core_radius > 0.0:
            for x, y in fill_ellipse(sx, sy, self._core_radius, self._core_radius, cv.fill_bounds):
                cv.put(x, y, self._core)


CAMERA_SIDE = (0.0, 1.0)  # ワールドの +y(画面の下)がカメラのいる側


def camera_turn_deg(facing: Facing, max_deg: float) -> float:
    """頭をカメラのほうへ振る角度(度)。正なら、向きの角度が増える側(東から南へ)へ振る(HoutiDungeon で追加).

    頭の大きいちびキャラは、横向きで顔の面(目・前髪)が球の縁の数画素にしか写らず、頭が髪や帽子の1色に見える。
    頭とその付き物だけをカメラのほうへ振ると、横向きでも顔が 3/4 見える(見下ろしのドット絵でよく使うごまかし)。
    振る量は「横を向いている度合い」の2乗に比べ、正面・背面は振らず、斜めは控えめにする。
    出典: MagicDungeon のプレイヤー(使い方は手本の md_player.head_frame)。
    """
    fx, fy, _ = facing.dir((0.0, 1.0, 0.0))
    cx, cy = CAMERA_SIDE
    # 前の向きからカメラのいる側への回転角。真横で ±90°、正面で 0°、背面で 180°
    delta = math.atan2(fx * cy - fy * cx, fx * cx + fy * cy)
    side = math.sin(delta)
    return max_deg * side * abs(side)


class TurnedFacing:
    """向き(Facing)を、pivot(ワールド)を軸に水平に回したもの(HoutiDungeon で追加).

    Ball・Frustum に Facing の代わりに渡すと、表面の模様(顔・前髪)ごと回る。頭の付き物(耳・角・帽子・髪の房)は
    turn_point で同じ軸のまわりに回す。camera_turn_deg と組み合わせて、頭をカメラのほうへ振るのに使う。
    """

    def __init__(self, base: Facing, pivot: Vec3, turn_deg: float) -> None:
        self._base, self._pivot = base, pivot
        rad = math.radians(turn_deg)
        self._cos, self._sin = math.cos(rad), math.sin(rad)

    def turn(self, v: Vec3) -> Vec3:
        """水平の向き(ベクトル)を回す."""
        x, y, z = v
        return (x * self._cos - y * self._sin, x * self._sin + y * self._cos, z)

    def turn_point(self, p: Vec3) -> Vec3:
        """ワールドの点を、pivot を軸に回す."""
        px, py, pz = self._pivot
        x, y, z = self.turn((p[0] - px, p[1] - py, p[2] - pz))
        return (x + px, y + py, z + pz)

    def dir(self, local: Vec3) -> Vec3:
        return self.turn(self._base.dir(local))

    def world(self, local: Vec3) -> Vec3:
        return self.turn_point(self._base.world(local))


class PointStamp(Drawable):
    """空間の1点に置く小さな絵(魔法の欠片・瘴気の粒など)。"""

    def __init__(self, point: Vec3, rows: Rows, bias: float = 0.0) -> None:
        super().__init__(bias)
        self._point, self._rows = point, rows

    def depth(self) -> float:
        return depth(self._point)

    def draw(self, cv: CellCanvas) -> None:
        sx, sy = project(self._point)
        h, w = len(self._rows), max(len(r) for r in self._rows)
        cv.stamp(round(sx - w / 2), round(sy - h / 2), self._rows)


# 向き番号 → (向きごとの絵の種類, 左右反転するか)。右向き側を描き、左向き側は反転で作る
VIEW_OF_DIRECTION: dict[int, tuple[str, bool]] = {
    0: ("side", False),
    1: ("front3q", False),
    2: ("front", False),
    3: ("front3q", True),
    4: ("side", True),
    5: ("back3q", True),
    6: ("back", False),
    7: ("back3q", False),
}


class FlatSprite(Drawable):
    """向きごとに手で描いたドット絵を、空間の1点に貼る部品(顔まわりなど)。

    顔は数ピクセルの差で印象が変わるので、立体から自動で作らず向きごとに描く。
    奥行きは基準点で決まるので、体や髪との前後関係は立体の部品と同じ規則で決まる。
    origin は絵の左上の、基準点を写した点からの位置(右向き側の絵での値)。
    """

    def __init__(
        self,
        anchor: Vec3,
        origin: tuple[int, int],
        rows: Rows,
        mirror: bool,
        bias: float = 0.0,
    ) -> None:
        super().__init__(bias)
        self._anchor, self._origin = anchor, origin
        self._rows, self._mirror = rows, mirror

    def depth(self) -> float:
        return depth(self._anchor)

    def draw(self, cv: CellCanvas) -> None:
        sx, sy = project(self._anchor)
        ox, oy = round(sx), round(sy)
        x0, y0 = self._origin
        if not self._mirror:
            cv.stamp(ox + x0, oy + y0, self._rows)
            return
        # ピクセル x([x, x+1) の範囲)は、反転すると -x-1 に移る
        width = max(len(r) for r in self._rows)
        rows = [r.ljust(width, ".")[::-1] for r in self._rows]
        cv.stamp(ox - x0 - width, oy + y0, rows)


class SweptTrail(Drawable):
    """振った武器の跡(スミア。MagicDungeon で追加)。

    segments は古い順の (根元, 先) の並び(ワールド座標)。隣り合う2本の間の帯を塗る。
    color(新しさ 0〜1) → 色キー。新しい帯ほど明るい色にすると、振りの速さと向きが1コマで読める。
    translucent なら重ね塗り(下が透ける)。帯どうしが重なる画素は新しいほうの色で1回だけ塗る(重ねて濃くしない)。
    """

    def __init__(self, segments: list[tuple[Vec3, Vec3]], color: Callable[[float], str], translucent: bool = True, bias: float = 0.0) -> None:
        super().__init__(bias)
        self._segments, self._color, self._translucent = segments, color, translucent

    def depth(self) -> float:
        pts = [p for seg in self._segments for p in seg]
        return sum(depth(p) for p in pts) / len(pts)

    def draw(self, cv: CellCanvas) -> None:
        count = len(self._segments) - 1
        if count < 1:
            return
        newest: dict[tuple[int, int], float] = {}
        for i in range(count):
            (b0, t0), (b1, t1) = self._segments[i], self._segments[i + 1]
            corners = [project(b0), project(t0), project(t1), project(b1)]
            mask = fill_polygon(corners, cv.fill_bounds)
            for c0, c1 in zip(corners, corners[1:] + corners[:1]):
                mask |= fill_capsule(c0, c1, EDGE_RADIUS, EDGE_RADIUS, cv.fill_bounds)
            age = (i + 1) / count
            for pixel in mask:
                newest[pixel] = max(newest.get(pixel, 0.0), age)
        if self._translucent:
            cv.blend(set(newest), lambda x, y: self._color(newest[(x, y)]))
            return
        for (x, y), age in newest.items():
            cv.put(x, y, self._color(age))


class Afterimage(Drawable):
    """残像(MagicDungeon で追加)。parts を別のキャンバスに描き、その形を color の1色で重ね塗りする。

    半透明の色キーを渡すと透ける。奥行きは渡した値(既定は足元の影の直後 = キャラより奥)。
    残像の parts には足元の影(Ground)を入れない(影まで1色の楕円になる)。
    """

    BEHIND_CHARACTER = -1.0e6

    def __init__(self, parts: list[Drawable], color: str, depth_value: float = BEHIND_CHARACTER) -> None:
        super().__init__()
        self._parts, self._color, self._depth = parts, color, depth_value

    def depth(self) -> float:
        return self._depth

    def draw(self, cv: CellCanvas) -> None:
        ghost = CellCanvas(cv.size, cv.offset, cv.fill_bounds)
        render(self._parts, ghost)
        cv.blend(ghost.painted_mask(), lambda _x, _y: self._color)


class Custom(Drawable):
    """描き方を関数で渡す部品(エフェクトのように、形を式で直接決めるもの)。"""

    def __init__(self, draw: Callable[[CellCanvas], None], depth: float = 0.0) -> None:
        super().__init__()
        self._draw, self._depth = draw, depth

    def depth(self) -> float:
        return self._depth

    def draw(self, cv: CellCanvas) -> None:
        self._draw(cv)


def unproject(sx: float, sy: float, z: float) -> tuple[float, float]:
    """画面上の点が、高さ z の水平な面のどこに当たるか(ワールドの X, Y)。

    地面と平行な弧(斬撃の軌跡など)をピクセルごとに塗るときに使う。Project の逆。
    """
    return (sx - ANCHOR[0], (z - (ANCHOR[1] - sy)) / TILT_TAN)


def render(parts: list[Drawable], canvas: CellCanvas | None = None) -> CellCanvas:
    """奥のものから順に描いて1コマにする。canvas でキャンバスの大きさを変えられる(既定はキャラの絵の大きさ)."""
    cv = canvas if canvas is not None else CanvasSpec().new()
    for part in sorted(parts, key=lambda d: d.sort_key()):
        part.draw(cv)
    return cv
