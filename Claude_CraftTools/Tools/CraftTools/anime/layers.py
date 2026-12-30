"""重ね着の前後をそろえる。外側の布からはみ出した内側の布を、外側の布の裏へ押し込む.

三面図でなぞれるのは見えている縁だけで、隠れている所の奥行きは分からない。そのまま張ると、内側の布が外側の布を突き抜け、
重なりの境の輪郭線も隠れる。布はどれも体の縦の軸を囲んでいるので、軸から外へ引いた線と最後に交わる面を「一番外の布」とみなす。
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from anime.cloth import Net, Sheet, flipped, seamless_normals
from anime.parts import unit

Surface = tuple[np.ndarray, np.ndarray]  # (頂点, 面)

_ROUNDS = 4           # 押し込みを繰り返す回数の上限(動かすと、交わる相手の面が変わる)
_CLOSE_ENOUGH = 0.05  # 足りない間が、求める間のこの割合より小さければ終える
_ASLANT = 0.75        # 押し込む向きと、相手の面に垂直な向きの内積の下限(小さいほど、ねじれた布どうしで大きく動く)
_KEEP = 0.03          # 押し込んだ所から、この距離までは同じだけ押し込む(頂点のあいだで、縁から顔を出さないように)
_FADE = 0.30          # それより離れた所で、押し込む量を減らす割合(距離 1 あたり)
_SOFTEN = 0.03        # 押し込む量をならす範囲(どれも頭の高さに対する比)
_CHUNK = 256          # 一度に調べる線の数(まとめて調べると、メモリを使いすぎる)
_CELL = 0.1           # 線を近い順にまとめるときの、ます目の大きさ(頭の高さに対する比)


def surfaces(sheet: Sheet, net: Net) -> list[Surface]:
    """布の面。左右の対になる布は、両側とも."""
    found = [(net.points, net.faces)]
    return found + [(flipped(net.points), net.faces[:, ::-1])] if sheet.sides == "pair" else found


def _reach(start: np.ndarray, ray: np.ndarray, a: np.ndarray, e1: np.ndarray, e2: np.ndarray) -> np.ndarray:
    """線と三角形(頂点 a と、そこから出る2つの辺)の総当たりの、交わる所までの距離。交わらなければ -1(Möller–Trumbore の交差判定)."""
    h = np.cross(ray[:, None], e2)
    det = (e1 * h).sum(axis=2)
    begin = start[:, None] - a
    q = np.cross(begin, e1)
    with np.errstate(divide="ignore", invalid="ignore"):
        u, v, t = (begin * h).sum(axis=2) / det, (ray[:, None] * q).sum(axis=2) / det, (e2 * q).sum(axis=2) / det
        hit = (np.abs(det) > 1.0e-12) & (u >= 0.0) & (v >= 0.0) & (u + v <= 1.0) & (t > 0.0)
    return np.where(hit, t, -1.0)


def blocked(start: np.ndarray, ray: np.ndarray, surface: Surface, reach: float) -> np.ndarray:
    """start から ray の向きへ、reach までのあいだに面があるか."""
    verts, faces = surface
    a, b, c = (verts[faces[:, i]] for i in range(3))
    low, high = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
    out = np.zeros(len(start), dtype=bool)
    order = np.lexsort(np.floor(start / _CELL).T)  # 近い線をまとめると、調べる三角形が少なくて済む
    for first in range(0, len(start), _CHUNK):
        part = order[first: first + _CHUNK]
        ends = np.concatenate([start[part], start[part] + ray[part] * reach])
        near = ((high >= ends.min(axis=0)) & (low <= ends.max(axis=0))).all(axis=1)  # 届かない三角形は調べない
        if near.any():
            t = _reach(start[part], ray[part], a[near], b[near] - a[near], c[near] - a[near])
            out[part] = ((t > 0.0) & (t < reach)).any(axis=1)
    return out


def last_hit(start: np.ndarray, ray: np.ndarray, surface: Surface) -> tuple[np.ndarray, np.ndarray]:
    """start から ray の向きへ引いた線が、面と最後に交わる所の (距離, 線の進む側を向いた面の法線)。交わらない線は nan."""
    verts, faces = surface
    a, b, c = (verts[faces[:, i]] for i in range(3))
    e1, e2 = b - a, c - a
    normal = unit(np.cross(e1, e2))
    far, out = np.full(len(start), np.nan), np.full((len(start), 3), np.nan)
    for first in range(0, len(start), _CHUNK):
        part = slice(first, first + _CHUNK)
        t = _reach(start[part], ray[part], a, e1, e2)
        last, row = t.argmax(axis=1), np.arange(len(t))
        found = t[row, last] > 0.0
        side = np.sign((normal[last] * ray[part]).sum(axis=1))
        far[part] = np.where(found, t[row, last], np.nan)
        out[part] = np.where(found[:, None], normal[last] * side[:, None], np.nan)
    return far, out


def _shortage(points: np.ndarray, outward: np.ndarray, covers: Sequence[Surface], gap: float) -> tuple[np.ndarray, np.ndarray]:
    """covers の裏へ gap だけ離れて収まるために、点を動かす (距離, 向き)。outward は、動かす布の面の向き.

    布の面に垂直に動かせば、見えている裾の線がずれない。ただし相手の面とのねじれが大きい所では、_ASLANT まで相手の面に垂直な向きへ寄せる。
    """
    flat = points * [1.0, 1.0, 0.0]
    radius, ahead = np.linalg.norm(flat, axis=1), unit(flat)
    need, aim = np.zeros(len(points)), np.zeros_like(points)
    for surface in covers:
        far, normal = last_hit(points - flat, ahead, surface)
        facing = (normal * outward).sum(axis=1)
        aslant = _ASLANT * normal + np.sqrt(1.0 - _ASLANT ** 2) * unit(outward - facing[:, None] * normal)
        lack = (radius - far) * (normal * ahead).sum(axis=1) + gap  # 面に垂直に測る(水平に測ると、上を向いた面で押し込みすぎる)
        lack = lack / np.maximum(facing, _ASLANT)
        worse = lack > need  # 交わらない線の nan は、ここで外れる
        need[worse], aim[worse] = lack[worse], -np.where(facing[:, None] < _ASLANT, aslant, outward)[worse]
    return need, aim


def tucked(points: np.ndarray, faces: np.ndarray, covers: Sequence[Surface], gap: float) -> np.ndarray:
    """covers のどの面からも gap だけ内側に収まるよう、はみ出した点を押し込む。まわりの点も、離れるほど弱く押し込んで段を作らない."""
    outward = seamless_normals(points, faces)
    apart = np.linalg.norm(points[:, None] - points[None], axis=2)
    near = np.exp(-((apart / _SOFTEN) ** 2))
    reach = _FADE * np.maximum(apart - _KEEP, 0.0)
    for _ in range(_ROUNDS):
        need, aim = _shortage(points, outward, covers, gap)
        if need.max() <= gap * _CLOSE_ENOUGH:
            break
        move = np.maximum((need[None] - reach).max(axis=1), 0.0)
        move = np.maximum(near @ move / near.sum(axis=1), need)
        # 押し込む向きは、近くで押し込まれる点の向きの平均
        points = points + unit(np.exp(-reach / gap) @ (aim * need[:, None])) * move[:, None]
    return points
