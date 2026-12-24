"""実例: MyRogueTD のドット絵で、キャラ・敵が共有する見た目(コマの大きさ・輪郭・影・エフェクトの色・アニメの型).

出典: MyRogueTD の Tools/SpriteGen/design_data.py(2026-11-18 移植)。
キャラも敵も右向きに描く(左向きは Unity 側で反転する)。色は名前(パレットのキー)で指定し、
影と明るい縁の色は描画側(ShapePainter)が元の色から作る。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from sprite_api import Color, Ellipse, Line, Poly, RigStyle, Shading, Shape, ShapePainter

# 1 コマの大きさ(px)
CELL_SIZE = (48, 48)

OUTLINE: Color = (38, 26, 44)
# 光は右上(キャラの向いている前方の上)から当たるものとして、左下側に影を付ける(Shading の既定値)
PAINTER = ShapePainter(CELL_SIZE, Shading())
RIG_STYLE = RigStyle(PAINTER, OUTLINE)

# Unity 側でダメージを出す時機が無いアニメ(一覧の hitFrame)
NO_HIT_FRAME = -1

# エフェクト(輪郭線なしで描く光や軌跡)の色。キャラ・敵のパレットより先にここから引く
EFFECT_COLORS: dict[str, Color] = {
    "slash": (252, 252, 255),
    "slashEdge": (160, 206, 255),
    "speed": (214, 226, 255),
    "impact": (255, 226, 112),
    "magic": (206, 150, 255),
    "magicCore": (255, 244, 255),
    "heal": (120, 236, 140),
    "healCore": (236, 255, 236),
    "note": (255, 108, 168),
    "poisonFx": (150, 240, 80),
    "fire": (255, 150, 60),
    "flash": (255, 255, 255),
    "dust": (226, 220, 206),
}

P = TypeVar("P")


@dataclass(frozen=True)
class Animation(Generic[P]):
    """1 つのアニメ。frames はコマごとのポーズ(キャラは humanoid.Pose、敵は RigPose)."""

    name: str
    frames: tuple[P, ...]
    fps: int
    loop: bool
    hit_frame: int | None = None  # 攻撃が当たる(効果が出る)コマ。Unity 側でダメージを出す時機の目安


def sparkle(x: float, y: float, size: float, color: str) -> Poly:
    """4 方向に尖ったきらめき."""
    s = size
    return Poly(
        ((x, y - s), (x + 0.6, y - 0.6), (x + s, y), (x + 0.6, y + 0.6), (x, y + s), (x - 0.6, y + 0.6), (x - s, y), (x - 0.6, y - 0.6)),
        color,
        shade=0,
    )


def plus(x: float, y: float, color: str) -> tuple[Shape, ...]:
    """回復の「+」."""
    return (Line((x - 2, y), (x + 2, y), 1, color), Line((x, y - 2), (x, y + 2), 1, color))


def note(x: float, y: float) -> tuple[Shape, ...]:
    """八分音符。(x, y) が玉の中心."""
    return (
        Ellipse((x, y), (1.6, 1.2), "note", shade=0),
        Line((x + 1, y), (x + 1, y - 5), 1, "note"),
        Line((x + 1, y - 5), (x + 3, y - 3), 1, "note"),
    )


def arrow(tail_x: float, y: float, length: float = 12) -> tuple[Shape, ...]:
    """右向きの矢。(tail_x, y) が矢筈."""
    tip = tail_x + length
    return (
        Line((tail_x, y), (tip - 2, y), 1, "wood"),
        Poly(((tip - 2, y - 1.5), (tip + 1, y), (tip - 2, y + 1.5)), "metal", shade=0),
        Poly(((tail_x, y - 1.5), (tail_x + 2, y), (tail_x, y + 1.5)), "feather", shade=0),
    )


def speed(y: float, x_from: float, x_to: float) -> Line:
    """踏み込みの速さを表す横線."""
    return Line((x_from, y), (x_to, y), 1, "speed")
