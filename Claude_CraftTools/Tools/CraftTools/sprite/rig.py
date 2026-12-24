"""横向きの部位リグ: 部位(形の組 + 回転の中心)を奥から重ね、ポーズで部位ごとにずらす・回す(MyRogueTD の敵).

人型・四つ足・浮遊など、形がばらばらなものを同じ仕組みで描ける。決まった骨格は持たない
(人型の型は、手本の samples/myroguetd/humanoid.py のように定義側の組み立て関数で作る)。
部位の形はコマ上の座標で書き、回転の中心(pivot)まわりに回す。角度は時計回りが正
(下に垂れた脚を正に回すと、足先が後ろへ行く)。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PIL import Image

from image.color import Color
from sprite.raster import Canvas, Point
from sprite.shapes import Shape, ShapePainter, translate_shape

OPAQUE = 255


@dataclass(frozen=True)
class RigPart:
    """部位1つ。shapes はコマ上の座標。pivot は回転の中心(関節の位置)."""

    name: str
    shapes: tuple[Shape, ...]
    pivot: Point = (24, 24)


@dataclass(frozen=True)
class PartPose:
    dx: float = 0
    dy: float = 0
    angle: float = 0  # 度。pivot まわりに回す(時計回りが正)


@dataclass(frozen=True)
class RigPose:
    """1コマ分。書いていない部位は動かさない."""

    parts: dict[str, PartPose] = field(default_factory=dict)
    body_dy: int = 0  # 全部位の上下(呼吸・弾み)。fixed_parts(脚・影)には効かない
    effects: tuple[Shape, ...] = ()  # 輪郭線なしで一番手前に描く(コマ上の座標)
    shift_y: int = 0  # 全体(脚も含む)の上下。effects は動かさない
    silhouette: str | None = None  # 全体をこのパレットの色 1 色で塗る(登場・退場の光)
    dissolve: float = 0.0  # 画素を網目状に消す割合(0〜1)


@dataclass(frozen=True)
class RigDesign:
    """部位の並び(奥から順)と色."""

    parts: tuple[RigPart, ...]
    palette: dict[str, Color]
    fixed_parts: tuple[str, ...] = ()  # body_dy で動かさない部位(脚・影)


@dataclass(frozen=True)
class RigStyle:
    """描き方(作品ごとに1つ)."""

    painter: ShapePainter
    outline: Color  # 外周の輪郭と、部位の境目の線の色


def render_rig(design: RigDesign, pose: RigPose, style: RigStyle) -> Image.Image:
    """1コマ描く。部位ごとに境目の線を付けて重ね、外周に輪郭を付けてから、退場などの加工と effects をのせる."""
    names = {part.name for part in design.parts}
    unknown = set(pose.parts) - names
    if unknown:
        # 名前の打ち間違いは、黙って「動かない部位」になるので止める
        raise KeyError(f"ポーズに無い部位の名前 {sorted(unknown)}(部位: {sorted(names)})")
    painter, palette = style.painter, design.palette
    canvas: Canvas[Color] = Canvas(painter.cell_size)
    for part in design.parts:
        part_pose = pose.parts.get(part.name, PartPose())
        body_dy = 0 if part.name in design.fixed_parts else pose.body_dy
        px, py = part.pivot
        # 回転の中心を原点に寄せてから回し、中心の位置(+ずれ)へ戻す
        origin = (px + part_pose.dx, py + part_pose.dy + body_dy)
        shapes = tuple(translate_shape(s, -px, -py) for s in part.shapes)
        canvas.add(painter.paint_all(shapes, palette, origin, part_pose.angle), separator=style.outline)
    canvas.outline_silhouette(style.outline)
    silhouette = palette[pose.silhouette] if pose.silhouette else None
    canvas.restyle(pose.shift_y, silhouette, pose.dissolve, keep=style.outline)
    canvas.add(painter.paint_all(pose.effects, palette, (0, 0)))
    return canvas.to_image(lambda color: (*color, OPAQUE))
