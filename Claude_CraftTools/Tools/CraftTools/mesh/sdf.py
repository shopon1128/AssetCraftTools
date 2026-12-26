"""丸い形を溶け合わせて、継ぎ目のない1枚の面にする(島・岩・木の葉・雲).

出典: AirFun の景色(2026-12-25)。楕円体を重ねて置くだけだと、重なりの境目に線が出て「玉の寄せ集め」に見えた。
形を「表面までの距離を返す関数(距離関数)」で表すと、足す・溶かす・削る・でこぼこにするが、どれも関数の合成で書ける。
最後に `skin` で面を張る。

    body = melt([ball((0, 0, 0), 4.0), ball((5, 0, 1), 3.0)], 1.5)     # 1.5m の幅で溶け合わせる
    mesh.add_part("body", *skin(bumpy(body, 0.3, 4.0, seed=1), low, high, cell=0.8), "Rock", closed=True, smooth=True)

距離関数(Field)は (点の数, 3) の配列を受け取り、点ごとの距離を返す。**負が中、正が外。**
厳密な距離でなくてもよい(楕円体や先細りの棒は近似)。表面の位置さえ合っていれば、面は正しく張れる。
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import numpy as np

from mesh.geometry import Vec3
from mesh.solids import Solid

Field = Callable[[np.ndarray], np.ndarray]

# 面を張ったあと、頂点を本当の表面へ寄せる回数と、1回に動かす量の上限(マス目の大きさに対する割合)。
# 寄せないと、マス目の段々が表面に薄く残る。動かしすぎると、くびれた所で面が裏返る
_SNAP_STEPS: int = 3
_SNAP_LIMIT: float = 0.35
# これより小さくなった面は、つぶれたとみなす(マス目の面積に対する割合)
_CRUSHED_AREA: float = 0.01
# 表面の向きを測るときにずらす量(マス目の大きさに対する割合)
_GRADIENT_STEP: float = 0.05

# でこぼこの模様が繰り返す周期(マス)。1つの島の中では繰り返しが見えない大きさ
_NOISE_PERIOD: int = 64


# ----------------------------------------------------------------------
# 基本の形
# ----------------------------------------------------------------------


def ball(center: Vec3, radius: float) -> Field:
    """球."""
    c = np.array(center)
    return lambda p: np.linalg.norm(p - c, axis=1) - radius


def egg(center: Vec3, radii: Vec3) -> Field:
    """楕円体(X・Y・Z の半径)."""
    c, r = np.array(center), np.array(radii)

    def field(p: np.ndarray) -> np.ndarray:
        q = p - c
        k0 = np.linalg.norm(q / r, axis=1)
        k1 = np.linalg.norm(q / (r * r), axis=1)
        # 中心では向きが決まらず 0 で割ることになるので、いちばん短い半径を深さとする
        return np.where(k1 > 1.0e-9, k0 * (k0 - 1.0) / np.maximum(k1, 1.0e-9), -r.min())

    return field


def pill(start: Vec3, end: Vec3, radius: float, end_radius: float | None = None) -> Field:
    """両端の丸い棒。end_radius を渡すと先細り(幹・つらら・草の垂れ)."""
    a, b = np.array(start), np.array(end)
    axis = b - a
    r1 = radius if end_radius is None else end_radius

    def field(p: np.ndarray) -> np.ndarray:
        t = np.clip((p - a) @ axis / float(axis @ axis), 0.0, 1.0)
        return np.linalg.norm(p - a - t[:, None] * axis, axis=1) - (radius + (r1 - radius) * t)

    return field


def drum(center: Vec3, radius: float, height: float, rounding: float) -> Field:
    """縁の丸い円柱(Z 方向)。height は全高."""
    cx, cy, cz = center
    inner_r, inner_h = radius - rounding, height * 0.5 - rounding
    if inner_r < 0.0 or inner_h < 0.0:
        raise ValueError(f"縁の丸み {rounding} が、半径 {radius} か高さの半分 {height * 0.5} より大きい")

    def field(p: np.ndarray) -> np.ndarray:
        dr = np.hypot(p[:, 0] - cx, p[:, 1] - cy) - inner_r
        dz = np.abs(p[:, 2] - cz) - inner_h
        return np.hypot(np.maximum(dr, 0.0), np.maximum(dz, 0.0)) + np.minimum(np.maximum(dr, dz), 0.0) - rounding

    return field


# ----------------------------------------------------------------------
# 組み合わせ
# ----------------------------------------------------------------------


def _soft_min(a: np.ndarray, b: np.ndarray, width: float) -> np.ndarray:
    if width <= 0.0:
        return np.minimum(a, b)
    h = np.maximum(width - np.abs(a - b), 0.0) / width
    return np.minimum(a, b) - h * h * width * 0.25


def melt(fields: Sequence[Field], width: float) -> Field:
    """全部を足し合わせ、境目を width(m)の幅で溶け合わせる。0 なら境目がはっきり残る."""
    if not fields:
        raise ValueError("足し合わせる形が無い")

    def field(p: np.ndarray) -> np.ndarray:
        d = fields[0](p)
        for other in fields[1:]:
            d = _soft_min(d, other(p), width)
        return d

    return field


def carve(base: Field, cutters: Sequence[Field], width: float = 0.0) -> Field:
    """base から cutters を削る。width は削った縁の丸み(m)."""
    tool = melt(cutters, width)
    return lambda p: -_soft_min(-base(p), tool(p), width)


def bumpy(base: Field, amount: float, size: float, seed: int) -> Field:
    """表面をでこぼこにする。amount は高低差の片側(m)、size はこぶの大きさ(m)。大きなこぶと、その半分のこぶを重ねる."""
    big, small = _Noise(seed), _Noise(seed + 1)
    return lambda p: base(p) + amount * (0.7 * big(p / size) + 0.3 * small(p / (size * 0.5)))


def warped(base: Field, warp: Callable[[np.ndarray], np.ndarray]) -> Field:
    """点を warp で動かしてから測る(曲げる・ひねる・向きを変える)。warp は「置いた先 → 元の形の位置」の向きで書く."""
    return lambda p: base(warp(p))


class _Noise:
    """なめらかな乱数(-1〜1)。格子点に乱数を置いて間を滑らかにつなぐ."""

    def __init__(self, seed: int) -> None:
        self._table = np.random.default_rng(seed).uniform(-1.0, 1.0, (_NOISE_PERIOD,) * 3)

    def __call__(self, p: np.ndarray) -> np.ndarray:
        cell = np.floor(p).astype(int)
        t = p - cell
        t = t * t * (3.0 - 2.0 * t)
        total = np.zeros(len(p))
        for corner in range(8):
            offset = np.array([corner & 1, (corner >> 1) & 1, (corner >> 2) & 1])
            weight = np.where(offset == 1, t, 1.0 - t).prod(axis=1)
            i, j, k = ((cell + offset) % _NOISE_PERIOD).T
            total += weight * self._table[i, j, k]
        return total


# ----------------------------------------------------------------------
# 面を張る
# ----------------------------------------------------------------------


def skin(field: Field, low: Vec3, high: Vec3, cell: float) -> Solid:
    """距離関数の表面に、およそ cell(m)おきの四角い面を張る.

    low〜high は形をすべて含む箱(はみ出していたら止める)。cell より薄い所・細い所は消えるので、細部の 1/2 以下にする。
    面の数はおよそ「表面積 ÷ cell の2乗」。
    """
    axes = [np.arange(math.ceil((high[i] - low[i]) / cell) + 1) * cell + low[i] for i in range(3)]
    grid = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 3)
    values = field(grid).reshape([len(axis) for axis in axes])
    _require_inside_box(values, low, high)
    values = _fill_ambiguous(values, cell)

    cell_of, verts = _cell_vertices(values, np.array(low), cell)
    faces = _faces(values < 0.0, cell_of)
    verts = _restore_crushed(verts, _snap(field, verts, cell), faces, cell)
    return [tuple(v) for v in verts.tolist()], [tuple(f) for f in faces.tolist()]


def _require_inside_box(values: np.ndarray, low: Vec3, high: Vec3) -> None:
    inside = values < 0.0
    if not inside.any():
        raise ValueError(f"形が箱 {low}〜{high} の中に無い(か、マス目より小さい)")
    for axis, name in enumerate("XYZ"):
        layers = np.moveaxis(inside, axis, 0)
        for index, side in ((0, "小さい"), (-1, "大きい")):
            if layers[index].any():
                raise ValueError(f"形が箱からはみ出している({name} の{side}側)。はみ出した所は面が張られず穴になる")


def _fill_ambiguous(values: np.ndarray, cell: float) -> np.ndarray:
    """面を張ると1本の辺を4枚が共有してしまう所(マスの面の対角だけが中にある所)を、わずかに中へ寄せて埋める."""
    values = np.where(values == 0.0, 1.0e-9, values)
    for _ in range(16):
        changed = False
        for u, v in ((0, 1), (1, 2), (0, 2)):
            moved = np.moveaxis(values, (u, v), (0, 1))  # 元の配列を書き換える窓
            a, b, c, d = moved[:-1, :-1], moved[1:, :-1], moved[1:, 1:], moved[:-1, 1:]
            for p, q, r, s in ((a, c, b, d), (b, d, a, c)):
                bad = (p < 0.0) & (q < 0.0) & (r >= 0.0) & (s >= 0.0)
                if bad.any():
                    r[bad] = -1.0e-3 * cell
                    changed = True
        if not changed:
            return values
    raise ValueError("形が細かすぎて面を張れない所がある。cell を小さくするか、細い所を太くする")


# マスの8つの角と、それを結ぶ12本の辺
_CORNERS = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
_EDGES = [(a, b) for a in range(8) for b in range(a + 1, 8) if np.abs(_CORNERS[a] - _CORNERS[b]).sum() == 1]


def _cell_vertices(values: np.ndarray, low: np.ndarray, cell: float) -> tuple[np.ndarray, np.ndarray]:
    """表面が通るマスごとに、辺と表面の交点の平均を頂点にする。(マス → 頂点の番号, 頂点) を返す."""
    shape = np.array(values.shape) - 1
    corner_values = np.stack([values[i: i + shape[0], j: j + shape[1], k: k + shape[2]] for i, j, k in _CORNERS], axis=-1)
    inside = corner_values < 0.0
    crossing = inside.any(axis=-1) & ~inside.all(axis=-1)
    cells = np.argwhere(crossing)
    corner_values, inside = corner_values[crossing], inside[crossing]

    total = np.zeros((len(cells), 3))
    count = np.zeros(len(cells))
    for a, b in _EDGES:
        cut = inside[:, a] != inside[:, b]
        va, vb = corner_values[cut, a], corner_values[cut, b]
        t = (va / (va - vb))[:, None]
        total[cut] += _CORNERS[a] + t * (_CORNERS[b] - _CORNERS[a])
        count[cut] += 1.0
    cell_of = np.full(tuple(shape), -1)
    cell_of[crossing] = np.arange(len(cells))
    return cell_of, low + (cells + total / count[:, None]) * cell


def _faces(inside: np.ndarray, cell_of: np.ndarray) -> np.ndarray:
    """中と外を結ぶ格子の辺ごとに、まわりの4つのマスの頂点をつないだ四角形を、外向きに張る."""
    faces = []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        solid = np.moveaxis(inside, (axis, u, v), (0, 1, 2))
        index = np.moveaxis(cell_of, (axis, u, v), (0, 1, 2))
        near, far = solid[:-1, 1:-1, 1:-1], solid[1:, 1:-1, 1:-1]
        # 軸の正の側から見て反時計回り
        quad = np.stack([index[:, :-1, :-1], index[:, 1:, :-1], index[:, 1:, 1:], index[:, :-1, 1:]], axis=-1)
        faces.append(quad[near & ~far])
        faces.append(quad[~near & far][:, ::-1])
    return np.concatenate(faces)


def _restore_crushed(before: np.ndarray, after: np.ndarray, faces: np.ndarray, cell: float) -> np.ndarray:
    """表面へ寄せたせいで面がつぶれた所だけ、頂点を寄せる前の位置へ戻す(鋭い谷では、隣り合う頂点が同じ所へ寄ることがある)."""
    verts = after.copy()
    for _ in range(4):
        corners = verts[faces]
        normal = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
        crushed = np.linalg.norm(normal, axis=1) * 0.5 < _CRUSHED_AREA * cell * cell
        if not crushed.any():
            break
        touched = np.unique(faces[crushed])
        verts[touched] = before[touched]
    return verts


def _snap(field: Field, verts: np.ndarray, cell: float) -> np.ndarray:
    step = cell * _GRADIENT_STEP
    start = verts
    for _ in range(_SNAP_STEPS):
        gradient = np.stack([(field(verts + offset) - field(verts - offset)) / (2.0 * step) for offset in np.eye(3) * step], axis=-1)
        slope = np.maximum((gradient * gradient).sum(axis=1), 0.05)  # 形の芯の近くで向きが消えても、遠くへ飛ばさない
        verts = verts - gradient * (field(verts) / slope)[:, None]
        shift = verts - start
        length = np.maximum(np.linalg.norm(shift, axis=1), 1.0e-9)
        verts = start + shift * np.minimum(1.0, _SNAP_LIMIT * cell / length)[:, None]
    return verts
