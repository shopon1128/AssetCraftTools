"""まぶたの動き。上下のまぶたの線の行き先から、まわりの肌・まつ毛・二重の線の動く先を決める.

座標は、左目をなぞった絵の画素(y は下向き)。点は縦にだけ動く。列ごとに上下の順が入れ替わらない写し方をするので、面が裏返らない。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from anime.curves import Point, Stroke, resample, smooth, stroke

_FINE = 80  # 線を刻む数
_REACH = (130.0, 45.0)      # まぶたの線から、上と下へどこまで肌が動くか。下は、頬の赤みが目の動きで縦に伸びないように狭くする
_ROOM = 1.6                 # 下のまぶたが大きく下がる所では、下がる量のこの倍まで動く範囲を広げる(狭いままだと、面が裏返る)
_OPEN_BAND = (46.0, 16.0)   # 開いたままのとき、線と一緒に形を変えずに動く帯の幅(上はまつ毛の太さ)
_SHUT_BAND = (26.0, 16.0)   # 閉じたとき、1本の線へ寄せる帯の幅(目の穴の縁が収まる幅)
_FADE = (80.0, 100.0)       # 目頭の外と目尻の外へ、どこまで行くと肌が動かなくなるか。目尻の外は、顔の側面へ回り込む肌に沿って測る
_SHUT_CORNER = (0.88, 0.94)  # 閉じたまつ毛の下の縁のうち、目尻の縦のまつ毛が収まる範囲(目頭 0 〜 目尻 1)
SAME_HEIGHT = 1.0e-6  # これより小さい高さの差は、計算の誤差とみなす(画素)


@dataclass(frozen=True)
class OpenLids:
    """開いたまま形を変えるまぶた。(横, まぶたの線が下へ動く量) の点。下のまぶたは、目頭と目尻の動きを書かなければ、そこでは上と一緒に動く."""

    upper: Sequence[Point]
    lower: Sequence[Point] = ()
    crease: Stroke | None = None  # 二重の線。省くと、まぶたと一緒に動く


@dataclass(frozen=True)
class ShutLids:
    """閉じたまぶた。線はどちらも目頭から目尻へ書く."""

    line: Stroke    # 閉じたまつ毛
    crease: Stroke  # 二重の線。まぶたの動きに任せると、開いた目の丸みが残って波打つので、行き先を直に書く


LidShape = OpenLids | ShutLids


class LidLines:
    """開いているときの、上下のまぶたの線."""

    def __init__(self, upper: Sequence[Point], opening: Sequence[Point]) -> None:
        """upper は上まぶたの線(まつ毛の下の縁)、opening は目の穴の縁(閉じた多角形)."""
        self._upper = resample(np.array(sorted(upper), dtype=float), _FINE)
        hole = np.asarray(opening, dtype=float)
        across = np.linspace(hole[:, 0].min(), hole[:, 0].max(), _FINE)
        self._lower = np.stack([across, [_lowest(hole, x) for x in across]], axis=1)

    def move(self, shape: LidShape, points: Sequence[Point] | np.ndarray, outward: np.ndarray | float = 0.0) -> np.ndarray:
        """まぶたのまわりの点の、動いた先。outward は、目尻から外へ肌に沿って測った距離(画素)."""
        x, y = np.asarray(points, dtype=float).T
        beyond = np.maximum((self._upper[0, 0] - x) / _FADE[0], outward / _FADE[1])
        return np.stack([x, y + self._drop(shape, x, y) * smooth(1.0 - beyond)], axis=1)

    def _drop(self, shape: LidShape, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """点が下へ動く量。目頭より内側・目尻より外側では、端の列と同じだけ動く."""
        upper = np.interp(x, *self._upper.T)
        lower = np.maximum(np.interp(x, *self._lower.T), upper)
        if isinstance(shape, ShutLids):
            above, below = _SHUT_BAND
            level = np.interp(x, *resample(np.asarray(shape.line[0], dtype=float), _FINE).T)
            goals, sink = [level] * 4, np.zeros_like(x)
        else:
            above, below = _OPEN_BAND
            above_line = np.array(shape.upper, dtype=float)
            up = np.interp(x, *above_line.T)
            written = [at for at, _ in shape.lower]
            ends = [(at, float(np.interp(at, *above_line.T))) for at in (self._upper[0, 0], self._upper[-1, 0])
                    if not (written and min(written) <= at <= max(written))]
            down = np.interp(x, *np.array(sorted([*ends, *shape.lower]), dtype=float).T)
            meet = np.maximum(lower + down, upper + up)  # 上のまぶたが追い付いた所では、下のまぶたと重なって閉じる
            goals, sink = [upper - above + up, upper + up, meet, meet + below], meet + below - lower
        # 列ごとに、上から順の6つの高さと、その行き先。あいだは直線で分ける
        marks = np.stack([upper - _REACH[0], upper - above, upper, lower, lower + below, lower + np.maximum(_REACH[1], sink * _ROOM)])
        goals = np.stack([marks[0], *goals, marks[-1]])
        crossed = (np.diff(goals, axis=0) < -SAME_HEIGHT).any(axis=0)
        if crossed.any():
            raise ValueError(f"まぶたの線が、肌の動く範囲を越える(横 {x[crossed].min():.0f}〜{x[crossed].max():.0f}): {shape}")
        moved = y.copy()
        for top, bottom, to_top, to_bottom in zip(marks, marks[1:], goals, goals[1:]):
            within = (y >= top) & (y <= bottom) & (bottom > top)
            share = (y[within] - top[within]) / (bottom - top)[within]
            moved[within] = to_top[within] + (to_bottom - to_top)[within] * share
        return moved - y

    def line(self, shape: LidShape, traced: Stroke) -> Stroke:
        """まぶたと一緒に動く線(下まぶた・目尻)の、動いた先."""
        return self.move(shape, traced[0]), traced[1]

    def crease(self, shape: LidShape, traced: Stroke) -> Stroke:
        """二重の線の、動いた先."""
        return shape.crease or self.line(shape, traced)

    def lash(self, shape: LidShape, edges: Sequence[Sequence[Point]]) -> list[np.ndarray]:
        """まつ毛の縁の線(EyeTrace.lash と同じ並びの4本)の、動いた先."""
        if isinstance(shape, OpenLids):  # 目尻の外へはねる先も、まぶたと一緒に動かす(肌のように外側で止めると、先だけが元の高さに残る)
            return [p + np.stack([np.zeros(len(p)), self._drop(shape, *p.T)], axis=1) for p in (np.asarray(edge, dtype=float) for edge in edges)]
        ring = stroke(*shape.line)
        lower, upper = np.split(ring, 2)
        upper = upper[::-1].copy()
        upper[[0, -1]] = lower[[0, -1]] = (upper[[0, -1]] + lower[[0, -1]]) / 2  # 両端はとがらせる
        cuts = [0, *(int(round(share * (len(lower) - 1))) for share in _SHUT_CORNER), len(lower) - 1]
        inner, corner, tip = (lower[a: b + 1][::-1] for a, b in zip(cuts, cuts[1:]))
        return [upper, tip, corner, inner]


def _lowest(polygon: np.ndarray, x: float) -> float:
    """縦の線 x が多角形と交わる、一番下の高さ."""
    ahead = np.roll(polygon, -1, axis=0)
    span = ahead[:, 0] - polygon[:, 0]
    crosses = (np.minimum(polygon[:, 0], ahead[:, 0]) <= x) & (x <= np.maximum(polygon[:, 0], ahead[:, 0]))
    share = np.divide(x - polygon[:, 0], span, out=np.zeros(len(polygon)), where=span != 0.0)
    heights = np.concatenate([(polygon[:, 1] + (ahead[:, 1] - polygon[:, 1]) * share)[crosses], ahead[crosses & (span == 0.0), 1]])
    return float(heights.max())
