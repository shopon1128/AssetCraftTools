"""なぞった点から滑らかな曲線を作る."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator, make_interp_spline, make_lsq_spline
from scipy.spatial import Delaunay

Point = tuple[float, float]
Loop = Sequence[Point]  # 閉じた多角形
Stroke = tuple[Sequence[Point], Sequence[float]]  # 太さの変わる線: (なぞった点, 各点の太さ)

_STROKE_POINTS = 40  # 太さの変わる線を刻む数
_PINNED = 1.0e3      # ベジェに当てはめるときの、両端の重み(ほかの点は 1)
_OUTLINE_POINTS = 300       # 当てはめ直す前に、輪郭を刻む数
_DOME_KEEP = (0.050, 0.015)  # 当てはめ直した輪郭から、元の丸い形へ移り始める所と、移り終える所(どちらも頂点から下へ測る)
_FEWEST = 10         # 点がこれより少ない区間は、もう割らない(半分に割ると、曲線が決まる最低の4点を切る)


def smooth(t: np.ndarray) -> np.ndarray:
    """0〜1 に収めて、両端をなめらかにする."""
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def profile(points: Sequence[Point]) -> Callable[[np.ndarray], np.ndarray]:
    """(高さ, 値) の点を通る滑らかな関数。範囲の外は端の値.

    PCHIP を使うのは、点のあいだで行き過ぎない(輪郭に余計なふくらみが出ない)ため。
    """
    data = np.array(sorted(points), dtype=float)
    low, high = data[0, 0], data[-1, 0]
    curve = PchipInterpolator(data[:, 0], data[:, 1])
    return lambda z: curve(np.clip(z, low, high))


def dome(points: Sequence[Point]) -> Callable[[np.ndarray], np.ndarray]:
    """一番高い点で丸く閉じる輪郭の関数。profile と同じく (高さ, 値) の点を通る.

    値をそのまま補間すると頂点が屋根のようにとがるので、頂点からの離れの2乗を補間する(丸い頂点では、2乗が高さに比例する)。
    """
    middle = max(points)[1]
    side = np.sign(sum(value - middle for _, value in points))
    square = profile([(z, (value - middle) ** 2) for z, value in points])
    return lambda z: middle + side * np.sqrt(np.maximum(square(z), 0.0))  # 頂点では丸め誤差で負になることがある


def resample(points: np.ndarray, count: int, closed: bool = False, pins: Sequence[tuple[int, int]] = ()) -> np.ndarray:
    """折れ線を、長さで等間隔の count 点に滑らかに取り直す。closed なら一周つないだ輪にする(最後の点は最初の点と同じ位置).

    pins は (取り直した点の番号, 元の点の番号) を小さい順に並べたもの。その番号の点は元の点に重ね、間隔は、そのあいだごとに等しくする。
    """
    points = np.asarray(points, dtype=float)
    if closed:
        points = np.concatenate([points, points[:1]])
    step = np.linalg.norm(np.diff(points, axis=0), axis=1)
    if (step <= 0.0).any():
        raise ValueError(f"同じ点が続いている: {points.tolist()}")
    # 点の間隔の平方根で刻む(求心パラメータ)。間隔がそろわない点でも、輪や行き過ぎができにくい
    at = np.concatenate([[0.0], np.cumsum(np.sqrt(step))])
    if closed:
        curve = CubicSpline(at, points, axis=0, bc_type="periodic")
    else:
        curve = make_interp_spline(at, points, k=min(3, len(points) - 1), axis=0)
    fine = np.linspace(0.0, at[-1], count * 8)
    dense = curve(fine)
    length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))])
    target = np.linspace(0.0, length[-1], count)
    if pins:
        numbers, spots = zip(*pins)
        target = np.interp(np.arange(count), [0, *numbers, count - 1], [0.0, *np.interp(at[list(spots)], fine, length), length[-1]])
    return np.stack([np.interp(target, length, dense[:, i]) for i in range(points.shape[1])], axis=1)


def fair(lines: np.ndarray, tolerance: float) -> np.ndarray:
    """(点, …, 座標) の線を、ずれが tolerance に収まる範囲で、なるべく少ない区間の3次ベジェ曲線に当てはめ直す。両端は動かさない.

    なぞった線には、手の細かい揺れが残る。全部の点を通る曲線にすると揺れがそのまま形に出るが、絵の線は少ない区間の曲線で描かれて
    いるので、同じように区間を減らせば、流れを残して揺れだけが消える。区間のつなぎ目では、向きだけでなく曲がり具合も続く。
    面(行, 列, 座標)を渡すと、全部の列を同じ区切りで当てはめる。
    """
    count = len(lines)
    step = np.linalg.norm(np.diff(lines, axis=0), axis=-1).reshape(count - 1, -1).mean(axis=1)
    at = np.concatenate([[0.0], np.cumsum(step)])
    at /= at[-1]
    weight = np.ones(count)
    weight[[0, -1]] = _PINNED
    knots = np.array([0.0, 1.0])
    while True:
        curve = make_lsq_spline(at, lines, np.concatenate([[0.0] * 3, knots, [1.0] * 3]), k=3, w=weight)(at)
        off = np.linalg.norm(curve - lines, axis=-1).reshape(count, -1).max(axis=1)
        k = int(np.clip(np.searchsorted(knots, at[off.argmax()]), 1, len(knots) - 1))  # ずれが一番大きい区間
        if off.max() <= tolerance or ((at >= knots[k - 1]) & (at <= knots[k])).sum() < _FEWEST:
            return curve
        knots = np.insert(knots, k, (knots[k - 1] + knots[k]) / 2)


def fair_dome(points: Sequence[Point], tolerance: float) -> Callable[[np.ndarray], np.ndarray]:
    """dome と同じ、頂点で丸く閉じる輪郭。ただし点の細かい揺れを、ベジェ曲線に当てはめ直して(fair)消す."""
    rounded, top, bottom = dome(points), max(points)[0], min(points)[0]
    down = top - (top - bottom) * np.linspace(0.0, 1.0, _OUTLINE_POINTS) ** 2  # 高さがほとんど変わらない頂点の近くほど、細かく刻む
    line = fair(np.stack([rounded(down), down], axis=1), tolerance)
    heights = np.minimum.accumulate(line[:, 1])

    def value(z: np.ndarray) -> np.ndarray:
        # 頂点のすぐ近くは、わずかなずれで一番高い所が横へ大きく動くので、元の丸い形のままにする
        near_top = smooth((z - top + _DOME_KEEP[0]) / (_DOME_KEEP[0] - _DOME_KEEP[1]))
        even = np.interp(z, heights[::-1], line[::-1, 0])
        return even + (rounded(z) - even) * near_top

    return value


def calm(values: np.ndarray, strength: float) -> np.ndarray:
    """(行, 列) の値を、最初と最後の行を動かさずに、行の方向へなめらかにする。およそ 6 × strength^(1/4) 行より短い波が消える."""
    rows = len(values)
    keep = np.ones(rows)
    keep[[0, -1]] = 1.0e6
    bend = np.diff(np.eye(rows), 2, axis=0)
    return np.linalg.solve(np.diag(keep) + strength * bend.T @ bend, keep[:, None] * values)


def stroke(points: Sequence[Point], widths: Sequence[float]) -> np.ndarray:
    """太さの変わる線を、滑らかな閉じた多角形にする."""
    given = np.asarray(points, dtype=float)
    length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(given, axis=0), axis=1))])
    line = resample(given, _STROKE_POINTS)
    half = np.interp(np.linspace(0.0, 1.0, _STROKE_POINTS), length / length[-1], widths)[:, None] / 2
    tangent = np.gradient(line, axis=0)
    normal = np.stack([-tangent[:, 1], tangent[:, 0]], axis=1) / np.linalg.norm(tangent, axis=1, keepdims=True)
    return np.concatenate([line + normal * half, (line - normal * half)[::-1]])


def closed_loop(points: Sequence[Point], spacing: float) -> np.ndarray:
    """閉じた多角形の辺を、およそ spacing おきに刻む(角は残す)."""
    corners = np.asarray(points, dtype=float)
    out = []
    for a, b in zip(corners, np.roll(corners, -1, axis=0)):
        n = max(1, int(round(np.linalg.norm(b - a) / spacing)))
        out.append(a + (b - a) * (np.arange(n) / n)[:, None])
    return np.concatenate(out)


def signed_area(loop: np.ndarray) -> float:
    """閉じた多角形の面積。左回りなら正、右回りなら負."""
    ahead = np.roll(loop, -1, axis=0)
    return 0.5 * float(np.sum(loop[:, 0] * ahead[:, 1] - ahead[:, 0] * loop[:, 1]))


def smooth_loop(points: Sequence[Point], spacing: float) -> np.ndarray:
    """点を順に通る、角の無い閉じた線を、およそ spacing おきに刻む."""
    closed = np.asarray([*points, points[0]], dtype=float)
    at = np.concatenate([[0.0], np.cumsum(np.sqrt(np.linalg.norm(np.diff(closed, axis=0), axis=1)))])
    dense = CubicSpline(at, closed, bc_type="periodic")(np.linspace(0.0, at[-1], len(points) * 16))
    length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))])
    target = np.linspace(0.0, length[-1], max(8, int(round(length[-1] / spacing))), endpoint=False)
    return np.stack([np.interp(target, length, dense[:, i]) for i in range(2)], axis=1)


def fill(polygon: np.ndarray, spacing: float) -> tuple[np.ndarray, np.ndarray]:
    """平面の多角形を三角形で埋める。(点, 面。平面を手前から見て表)."""
    loop = closed_loop(polygon, spacing)
    low, high = loop.min(axis=0), loop.max(axis=0)
    grid = np.stack(np.meshgrid(np.arange(low[0], high[0], spacing), np.arange(low[1], high[1], spacing)), axis=-1).reshape(-1, 2)
    grid = grid[inside_polygon(grid, loop)]
    if len(grid):
        gap = np.linalg.norm(grid[:, None] - loop[None], axis=2).min(axis=1)
        grid = grid[gap > spacing * 0.5]
    points = np.concatenate([loop, grid])
    faces = Delaunay(points).simplices
    faces = faces[inside_polygon(points[faces].mean(axis=1), loop)]
    a, b, c = (points[faces[:, i]] for i in range(3))
    turn = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    faces[turn < 0] = faces[turn < 0][:, ::-1]
    return points, faces


def inside_polygon(points: np.ndarray, polygon: np.ndarray) -> np.ndarray:
    """点が多角形の中にあるか(偶奇の規則)."""
    x, y = points[:, 0], points[:, 1]
    result = np.zeros(len(points), dtype=bool)
    for (x0, y0), (x1, y1) in zip(polygon, np.roll(polygon, -1, axis=0)):
        crosses = (y0 > y) != (y1 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (x1 - x0) * (y - y0) / (y1 - y0) + x0
        result ^= crosses & (x < at)
    return result
