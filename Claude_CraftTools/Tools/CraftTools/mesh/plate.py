"""曲面に沿う、縁の丸い板(装甲板・当て板・外付けのカバー).

出典: AirFun の装甲(2026-12-25)。箱やロフトの板は平らか一方向にしか曲がらず、丸い胴に当てると
端が浮くか、めり込んで消えた。土台の曲面そのものから板を起こすので、どこに当てても同じ厚みで沿う。

土台の曲面は「(u, v) を渡すと、表面の点と外向きの法線を返す関数」で渡す。u・v の単位は曲面の側で決めてよい
(胴なら u が角度、v が前後の位置)。
"""

from __future__ import annotations

import math
from collections.abc import Callable

from mesh.geometry import Vec2, Vec3, add, scale
from mesh.solids import Solid, ring_stack

# (u, v) → (表面の点, 外向きの法線)
Surface = Callable[[float, float], tuple[Vec3, Vec3]]

# 縁の丸み。(縁から内側へ入る量, 高さ)を、どちらも厚みに対する割合で外側から並べる(四分円)
_EDGE_STEPS: int = 3
_EDGE: list[tuple[float, float]] = [
    (1.0 - math.cos(0.5 * math.pi * i / _EDGE_STEPS), math.sin(0.5 * math.pi * i / _EDGE_STEPS)) for i in range(1, _EDGE_STEPS + 1)
]
# 上の面に、曲面に沿わせるために足す輪の位置(中心からの割合)
_TOP_RINGS: tuple[float, ...] = (0.72, 0.45, 0.2)


def rounded_outline(width: float, length: float, radius: float, corner_steps: int = 4, side_steps: int = 4) -> list[Vec2]:
    """角の丸い四角の輪郭(中心が原点、反時計回り)。辺の途中にも点を置き、曲面に沿って曲がれるようにする."""
    if not 0.0 < radius <= min(width, length) * 0.5:
        raise ValueError(f"角の半径 {radius} は、0 より大きく短い辺の半分({min(width, length) * 0.5})以下にする")
    half_w, half_l = width * 0.5 - radius, length * 0.5 - radius
    corners: list[list[Vec2]] = []
    for index, (cx, cy) in enumerate(((half_w, half_l), (-half_w, half_l), (-half_w, -half_l), (half_w, -half_l))):
        start = 0.5 * math.pi * index
        corners.append([(cx + radius * math.cos(start + 0.5 * math.pi * i / corner_steps),
                         cy + radius * math.sin(start + 0.5 * math.pi * i / corner_steps)) for i in range(corner_steps + 1)])
    points: list[Vec2] = []
    for index, corner in enumerate(corners):
        points += corner
        a, b = corner[-1], corners[(index + 1) % 4][0]
        # 角を最大まで丸めると辺の長さが 0 になり、点が重なる
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1.0e-6:
            points.pop()
            continue
        points += [(a[0] + (b[0] - a[0]) * i / side_steps, a[1] + (b[1] - a[1]) * i / side_steps) for i in range(1, side_steps)]
    return points


def surface_plate(surface: Surface, center: Vec2, outline: list[Vec2], unit: Vec2, thickness: float, sink: float) -> Solid:
    """曲面に沿う板の (頂点, 面).

    center は板の中心の (u, v)。outline は表面に沿って測った輪郭(m)で、unit は 1m が u・v でいくつにあたるか
    (半径 1.1m の胴の角度なら 1/1.1)。thickness は表面から盛り上がる高さ、sink は土台へ沈める深さ。
    板の裏は平らに塞ぐので、土台は外へふくらんだ面であること(へこんだ面だと裏が表へ出る)。
    """
    reach = min(math.hypot(x, y) for x, y in outline)
    if thickness >= reach:
        raise ValueError(f"板の厚み {thickness} が、中心から縁までの距離 {reach:.3f} 以上ある(縁の丸みを作れない)")

    def ring(shrink: float, height: float) -> list[Vec3]:
        points = []
        for x, y in outline:
            base, normal = surface(center[0] + x * shrink * unit[0], center[1] + y * shrink * unit[1])
            points.append(add(base, scale(normal, height)))
        return points

    rings = [ring(1.0, -sink), ring(1.0, 0.0)]
    rings += [ring(1.0 - inset * thickness / reach, height * thickness) for inset, height in _EDGE]
    inner = 1.0 - _EDGE[-1][0] * thickness / reach
    rings += [ring(inner * ratio, thickness) for ratio in _TOP_RINGS]
    base, normal = surface(*center)
    return ring_stack(rings, add(base, scale(normal, -sink)), add(base, scale(normal, thickness)))
