"""金具や靴底など、三面図でなぞった形に厚みを付けた板."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from anime.curves import Loop, Point, fill, inside_polygon, signed_area
from anime.layers import Surface, last_hit
from anime.parts import CORNER_REACH, SAME_SPOT, Part, drop_degenerate, grid_faces, unit
from anime.threeview import ThreeView

_CORNER_STEPS = 4      # 丸い角の、1つの角を刻む数
_BOW_STEPS = (0.0, 0.35, 0.65, 0.85, 0.95, 1.0)  # 角を丸めた板の、丸みの中を刻む位置(0 = 丸みの始まり、1 = 板の端)
_SMOOTH_UNDER = 40.0   # となりの面との角度がこれより小さければ、つながった丸みとして塗る(度)
_LIFT = 1.6            # 布の上に載せた板を浮かせる高さ(画素)。布に埋まると、輪郭線が隠れる
_PROBES = 9            # 載せる布の高さを調べる点の数(縦横それぞれ)
_FAR = 10.0            # 布を探す線を、どれだけ奥から引き始めるか(頭の高さに対する比)
_FLAT_ENOUGH = 0.02    # 角の開きがこれより小さければ、輪郭線を押し出す向きを決めるときに平らとみなす
_OPEN_EDGE = 0.1       # ふさいでいない底の縁で、輪郭線を押し出す割合

Contour = tuple[Loop, float]  # (輪, 板の底からの高さの画素)


@dataclass(frozen=True)
class Plate:
    """なぞった輪を、底から手前へつないだ板. どの輪も、点の数と始まりをそろえる.

    輪の内側へ折り返して底へ戻せば、穴の開いた枠になる(外の輪・底 → 外の輪・手前 → 内の輪・手前 → 内の輪・底)。
    底の位置は、on(載せる布の名前)か at(奥行き)で決める。どちらでも、なぞったビューから見た輪の形は変わらない。
    """

    name: str
    material: str
    view: str                                # なぞったビュー(front / side / back)
    loops: Sequence[Contour]
    on: Sequence[str] = ()                   # 載せる布の名前。その面の向きに傾け、どれにも埋まらない高さに置く
    at: float = 0.0                          # 載せる布がないときの、底の奥行き。正面図・背面図なら側面図の横、側面図なら中心からの横(設定画の画素)
    yaw: float | None = None                 # 縦の軸のまわりに回す角度(度。正でキャラクターの左を向く)。省くと、載せる布の向き
    caps: tuple[bool, bool] = (False, True)  # 最初の輪と、最後の輪をふさぐか
    sides: str = "left"                      # left: 書いたとおり / pair: 左右の対を作る / right: 返した側だけ
    line: float = 1.0                        # 輪郭線の太さの割合(0 なら引かない。線より小さい部品は、引くとつぶれる)


def rounded(left: float, top: float, right: float, bottom: float, radius: float) -> list[Point]:
    """角の丸い四角の輪."""
    turn = np.linspace(0.0, np.pi / 2, _CORNER_STEPS)
    out = []
    for x, y, start in ((right - radius, bottom - radius, 0.0), (left + radius, bottom - radius, 0.5), (left + radius, top + radius, 1.0), (right - radius, top + radius, 1.5)):
        out += [(x + radius * float(np.cos(a)), y + radius * float(np.sin(a))) for a in turn + start * np.pi]
    return out


def shrunk(loop: Loop, amount: float) -> list[Point]:
    """輪を、辺からの距離が amount の画素だけ内側へ寄せる."""
    p = np.asarray(loop, dtype=float)
    before, after = unit(p - np.roll(p, 1, axis=0)), unit(np.roll(p, -1, axis=0) - p)
    inward = lambda edge: np.stack([-edge[:, 1], edge[:, 0]], axis=1) * np.sign(signed_area(p))
    a, b = inward(before), inward(after)
    step = (a + b) / np.maximum(1.0 + (a * b).sum(axis=1), 0.4)[:, None]
    return [tuple(q) for q in (p + step * amount).tolist()]


def _trimmed(loop: np.ndarray, limit: float, side: float, axis: int = 0) -> np.ndarray:
    """輪の、線より外に出た点を、線と輪の交わる所へ寄せる。線は、axis の座標が limit の所(axis 0 なら縦の線)。side は外の向き(座標の小さい側が -1)."""
    out = loop.copy()
    beyond = (loop[:, axis] - limit) * side > 0.0
    for i in np.nonzero(beyond)[0]:
        # 端の点から近いほうの、線の内側にある点まで輪をたどる
        for step in range(1, len(loop)):
            found = next((j for j in ((i + step) % len(loop), (i - step) % len(loop)) if not beyond[j]), None)
            if found is not None:
                before = (found + (1 if (i - found) % len(loop) < len(loop) / 2 else -1)) % len(loop)
                a, b = loop[found], loop[before]
                out[i] = a + (b - a) * (limit - a[axis]) / (b[axis] - a[axis])
                break
    return out


def bowed(loop: Loop, half: float, front: float, rear: float, foot: float) -> list[Contour]:
    """側面図の輪を左右に half ずつ厚くし、上から見た前と後ろの角を半径 front・rear で、前から見た下の角を半径 foot で丸める(靴底)."""
    p = np.asarray(loop, dtype=float)
    low, high, ground = p[:, 0].min(), p[:, 0].max(), p[:, 1].max()
    reach = max(front, rear)
    inside = lambda radius, at: radius - np.sqrt(max(radius ** 2 - max(at - (half - radius), 0.0) ** 2, 0.0))
    offsets = [half - reach + reach * step for step in _BOW_STEPS]
    levels = []
    for offset in [*(-o for o in offsets[::-1]), *offsets]:
        cut = _trimmed(_trimmed(p, low + inside(front, abs(offset)), -1.0), high - inside(rear, abs(offset)), 1.0)
        cut = _trimmed(cut, ground - inside(foot, abs(offset)), 1.0, axis=1)
        levels.append(([tuple(q) for q in cut.tolist()], offset))
    return levels


def _base(plate: Plate, view: ThreeView, loop: np.ndarray, hosts: dict[str, Surface]) -> tuple[np.ndarray, np.ndarray]:
    """板の底の平面 (通る点, 法線)。loop はビューの平面の上の、最初の輪."""
    sheet = getattr(view, plate.view)
    sight = sheet.sight
    lay = lambda p: _on_view(p, sight)
    middle = (loop.min(axis=0) + loop.max(axis=0)) / 2
    turn = np.radians(plate.yaw or 0.0)
    normal = np.array([np.sin(turn), -np.cos(turn), 0.0]) if plate.yaw is not None else sight
    if not plate.on:
        depth = (plate.at - view.side.center) / view.head if plate.view != "side" else plate.at / view.head
        return lay(middle[None])[0] + sight * depth / sight[np.abs(sight).argmax()], normal
    low, high = loop.min(axis=0), loop.max(axis=0)
    grid = np.stack(np.meshgrid(*(np.linspace(a, b, _PROBES) for a, b in zip(low, high))), axis=-1).reshape(-1, 2)
    probes = np.concatenate([middle[None], grid[inside_polygon(grid, loop)], loop])
    start = lay(probes) - sight * _FAR
    counts = np.cumsum([0] + [len(hosts[name][0]) for name in plate.on])
    under = np.concatenate([hosts[name][0] for name in plate.on]), np.concatenate([hosts[name][1] + n for name, n in zip(plate.on, counts)])
    far, facing = last_hit(start, np.repeat(sight[None], len(probes), axis=0), under)
    found = ~np.isnan(far)
    if not found[0]:
        raise ValueError(f"{plate.name}: 真ん中の奥に、載せる布 {plate.on} が無い")
    if plate.yaw is None:
        normal = facing[0]
    points = (start + sight * far[:, None])[found]
    highest = (points @ normal).max() + _LIFT / view.head  # 布の一番高い所より、少し手前
    center = points[0]
    return center + sight * (highest - center @ normal) / (sight @ normal), normal


def _on_view(points: np.ndarray, sight: np.ndarray) -> np.ndarray:
    """ビューの平面の上の (横, 高さ) → 原点を通り、視線に垂直な平面の上の、立体の点."""
    right = np.array([-sight[1], sight[0], 0.0])
    return points[:, :1] * right + points[:, 1:] * np.array([0.0, 0.0, 1.0])


def _place(plate: Plate, view: ThreeView, hosts: dict[str, Surface]) -> tuple[list[np.ndarray], np.ndarray]:
    """(立体の位置に置いた輪, ビューの上での最後の輪)。輪は、見る側から左回りにそろえる(面の向きは、この回り方から決まる)."""
    sheet = getattr(view, plate.view)
    flat = [sheet.plane(np.asarray(loop, dtype=float)) for loop, _ in plate.loops]
    if signed_area(flat[0]) < 0:
        flat = [p[::-1] for p in flat]
    base, normal = _base(plate, view, flat[0], hosts)
    rings = []
    for p, (_, height) in zip(flat, plate.loops):
        seen = _on_view(p, sheet.sight)
        reach = ((base - seen) @ normal) / (sheet.sight @ normal)  # 視線に沿って、底の平面まで
        rings.append(seen + sheet.sight * reach[:, None] + normal * height / view.head)
    return rings, flat[-1]


def _creased(points: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """角は立て、ゆるい丸みはならした (頂点, 面, 法線)。同じ位置でも、法線が違えば頂点を分ける."""
    a, b, c = (points[faces[:, i]] for i in range(3))
    flat = np.cross(b - a, c - a)
    aim = unit(flat)
    _, spot = np.unique(np.round(points / SAME_SPOT).astype(np.int64), axis=0, return_inverse=True)
    corner = spot.reshape(-1)[faces].reshape(-1)       # 面の角ごとの、位置の番号
    owner = np.repeat(np.arange(len(faces)), 3)
    near = (corner[:, None] == corner[None]) & ((aim[owner] @ aim[owner].T) > np.cos(np.radians(_SMOOTH_UNDER)))
    normals = unit(near @ flat[owner])
    corners = points[faces.reshape(-1)]
    _, first, back = np.unique(np.round(np.hstack([corners / SAME_SPOT, normals * 1.0e3])).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    return corners[first], back.reshape(-1, 3), normals[first]


def _outline_push(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """輪郭線の面をふくらませる向き。接するどの面からも同じだけ外へ出る向きを選ぶ.

    面の向きの平均では、広い手前の面に引かれて横へ出ず、板の縁に輪郭線が付かない。
    ふさいでいない底の縁はほとんど動かさない。手前の縁との差で、側面の線の面が見る側を向き、布に載せた板のまわりに線が出る。
    """
    a, b, c = (points[faces[:, i]] for i in range(3))
    aim = np.repeat(unit(np.cross(b - a, c - a)), 3, axis=0)
    _, spot = np.unique(np.round(points / SAME_SPOT).astype(np.int64), axis=0, return_inverse=True)
    spot = spot.reshape(-1)
    at, count = spot[faces].reshape(-1), spot.max() + 1
    # 「どの面の法線 n とも n・push = 1」を最小二乗で解く
    square, total = np.zeros((count, 3, 3)), np.zeros((count, 3))
    np.add.at(square, at, aim[:, :, None] * aim[:, None])
    np.add.at(total, at, aim)
    push = np.einsum("nij,nj->ni", np.linalg.pinv(square, rcond=_FLAT_ENOUGH, hermitian=True), total)
    push /= np.maximum(np.linalg.norm(push, axis=1, keepdims=True) / CORNER_REACH, 1.0)
    corners = spot[faces]
    edges = np.sort(np.concatenate([corners[:, [i, (i + 1) % 3]] for i in range(3)]), axis=1)
    pair, used = np.unique(edges, axis=0, return_counts=True)
    push[np.unique(pair[used == 1])] *= _OPEN_EDGE  # 1枚の面にしか使われていない辺が、開いた縁
    return push[spot]


def build_plate(plate: Plate, view: ThreeView, hosts: dict[str, Surface]) -> Part:
    """hosts は、板を載せられる布の {名前: 面}."""
    rings, outline = _place(plate, view, hosts)
    count = len(outline)
    faces = [grid_faces(len(rings), count, wrap=True)[:, ::-1]]
    if any(plate.caps):
        _, inside = fill(outline, np.inf)  # 縁の点だけで埋める(中に点を足すと、帯の点とつながらない)
        faces += [part for part, cap in ((inside[:, ::-1], plate.caps[0]), (inside + count * (len(rings) - 1), plate.caps[1])) if cap]
    points = np.concatenate(rings)
    points, triangles, normals = _creased(points, drop_degenerate(points, np.concatenate(faces)))
    return Part(plate.name, plate.material, points, triangles, normals=normals, hull=_outline_push(points, triangles), line=np.full(len(points), plate.line))
