"""形のデータ(多角形・楕円・線・弧・切り抜き)と、それを RGB で塗る規則(MyRogueTD の方式).

形は「色の名前(パレットのキー)・影の帯の太さ・明るい縁を付けるか」を持つデータで、塗り手(ShapePainter)が
パレットの RGB から影と明るい縁の色を自動で作って塗る。形の塗りは Pillow の ImageDraw で行う
(GRADIENT は自前の判定「画素の中心が形の内側か」で塗っていて、塗られる画素が少し違う。8方向の方式を移すときは
移植元の絵と一致させるため、その判定を別に足し、こちらは変えない)。

座標: 左上が (0, 0)、x は右、y は下が正。角度は度で、0 = 右、時計回りが正(y が下向きのため)。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from PIL import Image, ImageDraw

from image.color import BYTE_MAX, Color
from sprite.raster import Mask, Pixel, Point, edge_paint, merge

MASK_ON = 255


@dataclass(frozen=True)
class Poly:
    points: tuple[Point, ...]
    color: str
    shade: int = 2  # 影の帯の太さ(px)。0 なら影を付けない
    shine: bool = False  # 光の当たる側の縁を明るくするか(髪・金属)


@dataclass(frozen=True)
class Ellipse:
    center: Point
    radius: Point
    color: str
    shade: int = 2
    shine: bool = False


@dataclass(frozen=True)
class Line:
    start: Point
    end: Point
    width: int
    color: str
    shade: int = 0
    shine: bool = False


@dataclass(frozen=True)
class Clipped:
    """形 base のうち、多角形 cut の内側だけを使う(兜の顔の開きなど、穴のある形に使う)."""

    base: Shape
    cut: tuple[Point, ...]

    @property
    def color(self) -> str:
        return self.base.color

    @property
    def shade(self) -> int:
        return self.base.shade

    @property
    def shine(self) -> bool:
        return self.base.shine


@dataclass(frozen=True)
class Arc:
    """円弧の帯(斬撃の軌跡など)。start から end へ描く."""

    center: Point
    radius: float
    width: float
    start: float
    end: float
    color: str
    shade: int = 0
    shine: bool = False


Shape = Poly | Ellipse | Line | Clipped | Arc


def transform(point: Point, origin: Point, angle: float = 0.0) -> Pixel:
    """angle 度回してから origin へ動かし、画素の座標に丸める."""
    rad = math.radians(angle)
    x, y = point
    rx = x * math.cos(rad) - y * math.sin(rad)
    ry = x * math.sin(rad) + y * math.cos(rad)
    return (round(rx + origin[0]), round(ry + origin[1]))


def translate_shape(shape: Shape, dx: float, dy: float) -> Shape:
    """形をずらした写し。回転の中心を原点に寄せるのに使う."""

    def move(p: Point) -> Point:
        return (p[0] + dx, p[1] + dy)

    if isinstance(shape, Poly):
        return replace(shape, points=tuple(move(p) for p in shape.points))
    if isinstance(shape, Ellipse | Arc):
        return replace(shape, center=move(shape.center))
    if isinstance(shape, Line):
        return replace(shape, start=move(shape.start), end=move(shape.end))
    if isinstance(shape, Clipped):
        return replace(shape, base=translate_shape(shape.base, dx, dy), cut=tuple(move(p) for p in shape.cut))
    raise TypeError(f"知らない形: {shape}")


def mask_of(image: Image.Image) -> Mask:
    width, height = image.size
    data = image.load()
    return {(x, y) for y in range(height) for x in range(width) if data[x, y] > 0}


@dataclass(frozen=True)
class Shading:
    """RGB から影と明るい縁の色を作る規則。既定値は MyRogueTD のもの(光は右上から)."""

    shadow_factor: tuple[float, float, float] = (0.70, 0.68, 0.82)  # 影は少し青みに寄せると、くすまずに見える
    shine_mix: float = 0.38  # 明るい縁は元の色に白をこの割合で混ぜる
    shadow_step: Pixel = (-1, 1)  # 影を付ける縁の向き(光の反対側)
    shine_step: Pixel = (1, -1)  # 明るくする縁の向き(光の側)

    def shadow(self, color: Color) -> Color:
        return tuple(int(c * f) for c, f in zip(color, self.shadow_factor))  # type: ignore[return-value]

    def shine(self, color: Color) -> Color:
        return tuple(int(c + (BYTE_MAX - c) * self.shine_mix) for c in color)  # type: ignore[return-value]


def darken(color: Color, factor: float) -> Color:
    """奥の手足など、手前と見分けるために暗くした色(切り捨て)."""
    return tuple(int(c * factor) for c in color)  # type: ignore[return-value]


class ShapePainter:
    """1コマの大きさと影の規則を持って、形を塗る."""

    def __init__(self, cell_size: tuple[int, int], shading: Shading = Shading()) -> None:
        self.cell_size = cell_size
        self.shading = shading

    def mask(self, shape: Shape, origin: Point, angle: float = 0.0) -> Mask:
        """形が覆う画素(origin へ動かし、angle 度回したもの)."""
        if isinstance(shape, Clipped):
            return self.mask(shape.base, origin, angle) & self.mask(Poly(shape.cut, ""), origin, angle)
        if isinstance(shape, Arc):
            # 外側の扇形から、内側の円をくり抜いて帯にする
            cx, cy = transform(shape.center, origin, angle)
            outer = Image.new("L", self.cell_size, 0)
            r = shape.radius
            ImageDraw.Draw(outer).pieslice([cx - r, cy - r, cx + r, cy + r], shape.start + angle, shape.end + angle, fill=MASK_ON)
            inner = self.mask(Ellipse((0, 0), (r - shape.width, r - shape.width), ""), (cx, cy))
            return mask_of(outer) - inner
        image = Image.new("L", self.cell_size, 0)
        draw = ImageDraw.Draw(image)
        if isinstance(shape, Poly):
            draw.polygon([transform(p, origin, angle) for p in shape.points], fill=MASK_ON)
        elif isinstance(shape, Ellipse):
            cx, cy = transform(shape.center, origin, angle)
            rx, ry = shape.radius
            draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=MASK_ON)
        elif isinstance(shape, Line):
            draw.line([transform(shape.start, origin, angle), transform(shape.end, origin, angle)], fill=MASK_ON, width=shape.width)
        else:
            raise TypeError(f"知らない形: {shape}")
        return mask_of(image)

    def paint(self, mask: Mask, color: Color, shade: int, shine: bool) -> dict[Pixel, Color]:
        """光の反対側の縁に shade 段の影、shine なら光の側の縁に明るい線を入れて塗る."""
        sx, sy = self.shading.shadow_step
        return edge_paint(
            mask,
            color,
            self.shading.shadow(color),
            self.shading.shine(color) if shine else None,
            [(sx * step, sy * step) for step in range(1, shade + 1)],
            [self.shading.shine_step],
        )

    def paint_shape(self, shape: Shape, palette: dict[str, Color], origin: Point, angle: float = 0.0) -> dict[Pixel, Color]:
        if shape.color not in palette:
            raise KeyError(f"パレットに色 '{shape.color}' が無い(パレットのキー: {sorted(palette)})")
        return self.paint(self.mask(shape, origin, angle), palette[shape.color], shape.shade, shape.shine)

    def paint_all(self, shapes: tuple[Shape, ...], palette: dict[str, Color], origin: Point, angle: float = 0.0) -> dict[Pixel, Color]:
        """形をまとめて塗る(境目の線は付けない)."""
        return merge(self.paint_shape(s, palette, origin, angle) for s in shapes)
