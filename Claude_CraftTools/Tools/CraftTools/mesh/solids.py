"""閉じた立体の汎用部品(道筋に沿う筒・輪・球・角を落としたブロック)と、置き方(向きを変える・曲げる).

出典: Gohassha の Tools/CraftData/garments.py(眼鏡・ひげ・白髪・ヘルメット・首のリング)。2026-11-11 に移植。
作風に関係ない幾何がプロジェクトの定義に自作されていたので、ここへ移した。計算は移植元と同じ。

どの関数も (頂点, 面) を返す。ウェイトや材質は呼ぶ側が付ける(服なら全頂点に同じボーン、など)。
面は外向きにそろえて返す。巻き方向を式で決めず、最後に体積の符号で直している
(道筋の向き・左右の反転で巻き方向が変わり、式で追うと取り違えるため)。
"""

from __future__ import annotations

import math
from collections.abc import Callable

from mesh.geometry import Vec3, cross, dot, normalize, sub

Solid = tuple[list[Vec3], list[tuple[int, ...]]]

# 道筋に沿う筒の「縦」を決める基準の向き。道筋がこの向きと平行だと断面の向きが決まらない
PATH_UP: Vec3 = (0.0, 0.0, 1.0)

# 輪を置ける平面(輪の軸の名前 → 輪の平面の2軸と、軸そのものの添字)
TORUS_PLANES: dict[str, tuple[int, int, int]] = {
    "y": (0, 2, 1),   # XZ 平面の輪。正面(-Y)から見て丸い(眼鏡の縁)
    "z": (0, 1, 2),   # XY 平面の輪。真上から見て丸い(首のリング・腕輪)
}


def signed_volume(verts: list[Vec3], faces: list[tuple[int, ...]]) -> float:
    """閉じたメッシュの符号付き体積。面が外向きなら正."""
    total = 0.0
    for face in faces:
        v0 = verts[face[0]]
        for i in range(1, len(face) - 1):
            total += dot(v0, cross(verts[face[i]], verts[face[i + 1]]))
    return total / 6.0


def outward(verts: list[Vec3], faces: list[tuple[int, ...]]) -> Solid:
    """面を外向きにそろえる。自前で組んだ閉じた立体の仕上げに使う."""
    if signed_volume(verts, faces) < 0.0:
        faces = [tuple(reversed(face)) for face in faces]
    return verts, faces


def ring_stack(rings: list[list[Vec3]], bottom: Vec3, top: Vec3) -> Solid:
    """リングを積んで両端を扇で塞いだ閉じた筒。頂点の並びは [リング…, 下の中心, 上の中心].

    服の部品の tube(character/cloth_parts.py)と同じ作りで、1周の点の数を自由にできる
    (tube は素体と同じ SEG に固定。顔の前で大きく見える部品は SEG では角ばる)。
    """
    segments = len(rings[0])
    verts: list[Vec3] = [point for ring in rings for point in ring]
    faces: list[tuple[int, ...]] = []
    for i in range(len(rings) - 1):
        lower, upper = i * segments, (i + 1) * segments
        for j in range(segments):
            k = (j + 1) % segments
            faces.append((lower + j, lower + k, upper + k, upper + j))
    bottom_index = len(verts)
    verts.append(bottom)
    top_index = len(verts)
    verts.append(top)
    last = (len(rings) - 1) * segments
    for j in range(segments):
        k = (j + 1) % segments
        faces.append((bottom_index, k, j))
        faces.append((top_index, last + j, last + k))
    return outward(verts, faces)


def mapped(solid: Solid, move: Callable[[Vec3], Vec3]) -> Solid:
    """頂点を1つずつ move で動かした立体(まっすぐ作ったブロックを、輪やアーチに沿わせて曲げる)."""
    verts, faces = solid
    return outward([move(v) for v in verts], faces)


def placed(solid: Solid, position: Vec3, yaw: float = 0.0, tilt: tuple[float, float] = (0.0, 0.0), size: float = 1.0) -> Solid:
    """同じ形を、大きさと向きを変えて置く。角度はラジアン。大きさ → 傾き(X 軸・Y 軸まわり) → 向き(Z 軸まわり) → 位置の順にかける."""
    (sx, cx), (sy, cy), (sz, cz) = ((math.sin(a), math.cos(a)) for a in (*tilt, yaw))

    def move(v: Vec3) -> Vec3:
        x, y, z = v[0] * size, v[1] * size, v[2] * size
        y, z = y * cx - z * sx, y * sx + z * cx
        x, z = x * cy + z * sy, -x * sy + z * cy
        x, y = x * cz - y * sz, x * sz + y * cz
        return (x + position[0], y + position[1], z + position[2])

    return mapped(solid, move)


def brick(size: Vec3, chamfer: float, segments: int = 1) -> Solid:
    """12本の辺をすべて斜めに落とした直方体(石のブロック・積み木)。中心が原点.

    segments は X 方向の分割数。曲げるとき(`mapped`)に増やす。
    """
    hx, hy, hz = (length * 0.5 for length in size)
    if not 0.0 < chamfer * 2.0 < min(hx, hy, hz):
        raise ValueError(f"角を落とす幅 {chamfer} は、0 より大きく、いちばん短い辺の 1/4({min(hx, hy, hz) * 0.5})より小さくする")

    def ring(x: float, inset: float) -> list[Vec3]:
        y1, z1 = hy - inset, hz - inset
        y0, z0 = y1 - chamfer, z1 - chamfer
        return [(x, y1, -z0), (x, y1, z0), (x, y0, z1), (x, -y0, z1), (x, -y1, z0), (x, -y1, -z0), (x, -y0, -z1), (x, y0, -z1)]

    inner = hx - chamfer
    middle = [ring(-inner + 2.0 * inner * i / segments, 0.0) for i in range(segments + 1)]
    return ring_stack([ring(-hx, chamfer), *middle, ring(hx, chamfer)], (-hx, 0.0, 0.0), (hx, 0.0, 0.0))


def path_tube(path: list[Vec3], radii: list[tuple[float, float]], segments: int) -> Solid:
    """道筋に沿った閉じた筒(ひげ・眉・髪の房・眼鏡のつる・紐).

    radii は道筋の点ごとの (横の半径, 縦の半径)。両端を 0 に近づけると先細りになる。
    縦の向きを +Z から取るので、**道筋は水平に近いこと**(真上・真下へ向かう区間があると断面の向きが決まらず止まる)。
    頂点の並びは [点ごとの断面…, 始点, 終点]。
    """
    verts: list[Vec3] = []
    count = len(path)
    for i, point in enumerate(path):
        tangent = normalize(sub(path[min(i + 1, count - 1)], path[max(i - 1, 0)]))
        side = normalize(cross(tangent, PATH_UP))
        up = cross(side, tangent)
        ra, rb = radii[i]
        for j in range(segments):
            angle = 2.0 * math.pi * j / segments
            ca, sa = math.cos(angle) * ra, math.sin(angle) * rb
            verts.append((point[0] + side[0] * ca + up[0] * sa,
                          point[1] + side[1] * ca + up[1] * sa,
                          point[2] + side[2] * ca + up[2] * sa))

    faces: list[tuple[int, ...]] = []
    for i in range(count - 1):
        lower, upper = i * segments, (i + 1) * segments
        for j in range(segments):
            k = (j + 1) % segments
            faces.append((lower + j, lower + k, upper + k, upper + j))
    start = len(verts)
    verts.append(path[0])
    end = len(verts)
    verts.append(path[-1])
    last = (count - 1) * segments
    for j in range(segments):
        k = (j + 1) % segments
        faces.append((start, k, j))
        faces.append((end, last + j, last + k))
    return outward(verts, faces)


def torus(center: Vec3, radius: float, wire_radial: float, wire_axial: float, axis: str,
          segments: int, wire_segments: int) -> Solid:
    """輪(眼鏡の縁・首のリング・腕輪).

    radius は輪の中心線の半径。針金の断面は楕円で、wire_radial が輪の半径方向、wire_axial が輪の軸方向の半径
    (同じ値なら丸い針金、変えると平たい帯になる)。axis は輪の軸: "y" は正面から見て丸い輪、"z" は真上から見て丸い輪。
    """
    if axis not in TORUS_PLANES:
        raise ValueError(f"輪の軸 '{axis}' は使えない(使えるのは {sorted(TORUS_PLANES)})")
    a, b, n = TORUS_PLANES[axis]
    verts: list[Vec3] = []
    for i in range(segments):
        phi = 2.0 * math.pi * i / segments
        ea, eb = math.cos(phi), math.sin(phi)
        for j in range(wire_segments):
            theta = 2.0 * math.pi * j / wire_segments
            r = radius + wire_radial * math.cos(theta)
            point = [0.0, 0.0, 0.0]
            point[a] = center[a] + ea * r
            point[b] = center[b] + eb * r
            point[n] = center[n] + wire_axial * math.sin(theta)
            verts.append((point[0], point[1], point[2]))

    faces: list[tuple[int, ...]] = []
    for i in range(segments):
        i2 = (i + 1) % segments
        for j in range(wire_segments):
            j2 = (j + 1) % wire_segments
            faces.append((i * wire_segments + j, i2 * wire_segments + j,
                          i2 * wire_segments + j2, i * wire_segments + j2))
    return outward(verts, faces)


def sphere_point(center: Vec3, radius: float, azimuth: float, elevation: float) -> Vec3:
    """球の表面の点。方位角 0 = 左(+X)、π/2 = 後ろ(+Y)、-π/2 = 正面(-Y)。仰角 0 = 赤道、π/2 = 真上."""
    cx, cy, cz = center
    ce = math.cos(elevation)
    return (cx + radius * ce * math.cos(azimuth),
            cy + radius * ce * math.sin(azimuth),
            cz + radius * math.sin(elevation))


def sphere_dome(center: Vec3, radius: float, opening: float, segments: int, levels: int) -> Solid:
    """球を仰角 opening の高さで水平に切った、上側の閉じた立体(ヘルメット・ドーム・丸い蓋).

    opening は切り口の仰角(-π/2 より大きく π/2 より小さい。負なら赤道より下まで覆う)。切り口は平らに塞ぐ。
    頭頂の極は扇の要の点にするので、リングは切り口から極の手前まで等間隔に levels 本置く。
    """
    if not -math.pi / 2.0 < opening < math.pi / 2.0:
        raise ValueError(f"切り口の仰角 {opening:.3f} が球の外(-π/2 〜 π/2 の内側にする)")
    rings: list[list[Vec3]] = []
    for level in range(levels):
        elevation = opening + (math.pi / 2.0 - opening) * level / levels
        rings.append([sphere_point(center, radius, 2.0 * math.pi * j / segments, elevation)
                      for j in range(segments)])
    bottom = (center[0], center[1], center[2] + radius * math.sin(opening))
    top = (center[0], center[1], center[2] + radius)
    return ring_stack(rings, bottom, top)
