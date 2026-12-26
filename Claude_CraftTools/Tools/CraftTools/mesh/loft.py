"""断面を並べて繋いだ閉じた筒(ロフト).

出典: SOLDUSK の weapon_parts.py。

箱も円柱も弾倉も刃も、**断面の形**と**その断面をどこに並べるか**の組み合わせで表せる。

| 部品 | 断面 | 並べ方 |
|---|---|---|
| 角柱(スライド・機関部) | 角を落とした四角 | 軸に沿ってまっすぐ2枚 |
| 円柱(銃身) | 円 | 軸に沿ってまっすぐ2枚 |
| 傾いた柱(握り) | 四角 | 2枚。片方の断面をずらす |
| 曲がった柱(弾倉) | 四角 | 4枚。端ほどずらす |
| 刃 | 平たい六角形 | 並べ、最後は1点(切っ先)に窄める |

部品どうしは溶接せず**重ねて置くだけ**にする。溶接しようとすると交線の計算が要り、形の数だけ特別扱いが増える。
部品がそれぞれ閉じていれば、穴の検出(開いた辺)と裏返りの検出(符号付き体積)を部品単位でそのまま使える。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from mesh.geometry import Vec2, Vec3

# 面取りの上限(辺の半分に対する割合)。これを超えると、四角が八角形を通り越して菱形に近づく
MAX_CHAMFER_RATIO: float = 0.6

# 円い断面の既定の分割数。12 なら隣り合う面の角度が 30 度になり、
# 滑らかに見せる角度(mesh.data.SMOOTH_ANGLE)の内側に収まる
ROUND_SEG: int = 12

# 軸ごとに、断面の u / v がどの世界軸を向くか。
#
# **u × v = 軸 になる組み合わせ(右手系)にしてある。** こうすると、
# 断面を u-v 平面で反時計回りに並べるだけで、側面の法線が必ず外を向く。
# 組み合わせを崩すと、その軸の部品だけ裏返る(検証の符号付き体積で分かる)。
_AXES: dict[str, tuple[int, int, int]] = {
    #      (軸, u, v)   0=X 1=Y 2=Z
    "x": (0, 1, 2),  # Y × Z = X
    "y": (1, 2, 0),  # Z × X = Y
    "z": (2, 0, 1),  # X × Y = Z
}


# ----------------------------------------------------------------------
# 断面の形(単位形。-1〜+1 の範囲、u-v 平面で反時計回り)
# ----------------------------------------------------------------------


def profile_rect(chamfer: float = 0.0) -> list[Vec2]:
    """四角。chamfer(0〜1、辺の半分に対する割合)で四隅を斜めに落とす.

    角を落とすのは、ローポリの箱がそのままだと「工業製品の部品」ではなく
    「積み木」に見えるため。面が1枚増えるだけで印象がかなり変わる。
    """
    if chamfer <= 0.0:
        return [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]

    c = 1.0 - chamfer
    return [
        (-c, -1.0), (c, -1.0),
        (1.0, -c), (1.0, c),
        (c, 1.0), (-c, 1.0),
        (-1.0, c), (-1.0, -c),
    ]


def chamfer_ratio(chamfer: float, width: float, height: float) -> float:
    """面取りの量(m)を、profile_rect に渡す割合へ直す.

    割合のまま全部品に同じ値を渡すと、細い部品ほど面取りが大きく見えてしまう。
    メートルで揃えておけば、太さの違う部品でも角の落ち方が揃う。
    """
    shortest = min(width, height) * 0.5
    if shortest <= 0.0:
        return 0.0
    return min(chamfer / shortest, MAX_CHAMFER_RATIO)


def profile_round(segments: int = ROUND_SEG) -> list[Vec2]:
    """円(segments 角形)."""
    return [(math.cos(2.0 * math.pi * i / segments), math.sin(2.0 * math.pi * i / segments)) for i in range(segments)]


def profile_blade(flat: float = 0.55) -> list[Vec2]:
    """刃の断面。u が厚み、v が幅。両端(v=±1)が刃先.

    flat は平らな面が幅のどこまで続くか。1 に近いほど箱に、0 に近いほど菱形になる。
    """
    return [
        (0.0, -1.0), (1.0, -flat), (1.0, flat),
        (0.0, 1.0), (-1.0, flat), (-1.0, -flat),
    ]


def profile_plate(thickness_ratio: float, edge_steps: int = 6) -> list[Vec2]:
    """縁の丸い板の断面。u が板の幅、v が厚み。thickness_ratio は 厚み ÷ 幅(0〜1).

    楕円にすると縁が尖って見えるので、両端が半円の形にする。
    edge_steps は半円の分割数。6 なら隣の面と 30 度で、滑らかに見える角度(mesh.data.SMOOTH_ANGLE)に収まる。
    """
    if not 0.0 < thickness_ratio < 1.0:
        raise ValueError(f"板の 厚み ÷ 幅 は 0〜1 の間({thickness_ratio})")
    points: list[Vec2] = []
    for side, start in ((1.0, -0.5 * math.pi), (-1.0, 0.5 * math.pi)):
        for i in range(edge_steps + 1):
            angle = start + math.pi * i / edge_steps
            points.append((side * (1.0 - thickness_ratio) + thickness_ratio * math.cos(angle), math.sin(angle)))
    return points


# ----------------------------------------------------------------------
# 断面を並べた筒
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Section:
    """筒を構成する断面ひとつ.

    center は世界座標。size は**世界軸での全幅** (X, Y, Z) で、筒の軸方向の成分は使わない。
    軸によって u / v の割り当てが変わっても、呼び出し側は「X に何m、Z に何m」と世界の言葉で書ける。
    """

    center: Vec3
    size: Vec3


@dataclass
class Loft:
    """断面を軸の正の向きに並べた、閉じた筒.

    sections は**軸の正の向きの順**に並べる。逆順にすると裏返る(build_loft が止める)。
    apex_start / apex_end を与えると、その端は平らな蓋ではなく1点に窄める(切っ先など)。
    """

    name: str
    axis: str
    profile: list[Vec2]
    sections: list[Section]
    material: str
    apex_start: Vec3 | None = None
    apex_end: Vec3 | None = None


def _place(axis: str, section: Section, point: Vec2) -> Vec3:
    """単位形の1点を、断面の位置と大きさに合わせて世界座標へ置く."""
    _, u_axis, v_axis = _AXES[axis]
    position = list(section.center)
    position[u_axis] += point[0] * section.size[u_axis] * 0.5
    position[v_axis] += point[1] * section.size[v_axis] * 0.5
    return (position[0], position[1], position[2])


def build_loft(loft: Loft) -> tuple[list[Vec3], list[tuple[int, ...]]]:
    """筒を頂点と面に展開する。面の番号はこの部品の中だけで数える."""
    if loft.axis not in _AXES:
        raise ValueError(f"{loft.name}: 軸 '{loft.axis}' は x / y / z のどれか")
    if len(loft.sections) < 2:
        raise ValueError(f"{loft.name}: 断面が2枚未満では筒にならない")

    axis_index = _AXES[loft.axis][0]
    for before, after in zip(loft.sections, loft.sections[1:]):
        if after.center[axis_index] <= before.center[axis_index]:
            raise ValueError(f"{loft.name}: 断面が軸 {loft.axis} の正の向きに並んでいない。逆順だと面が裏返る")

    n = len(loft.profile)
    verts: list[Vec3] = []
    for section in loft.sections:
        verts.extend(_place(loft.axis, section, point) for point in loft.profile)

    faces: list[tuple[int, ...]] = []

    # --- 側面 ---
    # 断面は反時計回りなので (下j, 下k, 上k, 上j) の順で外向きになる
    for i in range(len(loft.sections) - 1):
        lower = i * n
        upper = (i + 1) * n
        for j in range(n):
            k = (j + 1) % n
            faces.append((lower + j, lower + k, upper + k, upper + j))

    # --- 手前の端(軸の負の向き) ---
    if loft.apex_start is None:
        # 軸の負の向きへ法線を向けるので、時計回りに並べる
        faces.append(tuple(reversed(range(n))))
    else:
        apex = len(verts)
        verts.append(loft.apex_start)
        for j in range(n):
            faces.append((apex, (j + 1) % n, j))

    # --- 奥の端(軸の正の向き) ---
    last = (len(loft.sections) - 1) * n
    if loft.apex_end is None:
        faces.append(tuple(last + j for j in range(n)))
    else:
        apex = len(verts)
        verts.append(loft.apex_end)
        for j in range(n):
            faces.append((last + j, last + (j + 1) % n, apex))

    return verts, faces


def straight_box(name: str, axis: str, start: Vec3, end: Vec3, size: Vec3, material: str, chamfer: float = 0.0) -> Loft:
    """まっすぐな角柱。start から end まで、同じ断面で伸ばす.

    chamfer は**メートル**。断面の小さいほうの辺に対する割合へ直して使う
    (割合で渡すと、細い部品ほど面取りが大きく見えてしまう)。
    """
    _, u_axis, v_axis = _AXES[axis]
    ratio = chamfer_ratio(chamfer, size[u_axis], size[v_axis])
    return Loft(name, axis, profile_rect(ratio), [Section(start, size), Section(end, size)], material)


def straight_cylinder(name: str, axis: str, start: Vec3, end: Vec3, radius: float, material: str, segments: int = ROUND_SEG) -> Loft:
    """まっすぐな円柱."""
    diameter = radius * 2.0
    size = (diameter, diameter, diameter)
    return Loft(name, axis, profile_round(segments), [Section(start, size), Section(end, size)], material)


def ellipsoid(name: str, axis: str, center: Vec3, size: Vec3, material: str, segments: int = ROUND_SEG, steps: int = 12) -> Loft:
    """楕円体(風防・ふくらみ・丸い先端)。size は全幅 (X, Y, Z)、steps は axis 方向の分割数.

    両端の極は axis の向きに来る。極は面が集まって陰影が乱れやすいので、目立たない向きの axis を選ぶ。
    """
    along = _AXES[axis][0]

    def at(offset: float) -> Vec3:
        point = list(center)
        point[along] += offset
        return (point[0], point[1], point[2])

    half = size[along] * 0.5
    sections = []
    for i in range(1, steps):
        angle = math.pi * i / steps
        ring = math.sin(angle)
        sections.append(Section(at(-half * math.cos(angle)), (size[0] * ring, size[1] * ring, size[2] * ring)))
    return Loft(name, axis, profile_round(segments), sections, material, apex_start=at(-half), apex_end=at(half))
