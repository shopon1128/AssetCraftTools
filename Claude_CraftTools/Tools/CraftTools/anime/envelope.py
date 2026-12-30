"""髪全体の包み面。正面図の横幅と、側面図の前後の幅から作る、毛束の位置の基準になる面.

設定画でなぞった線は、この面の上の (角度, 高さ) に直して使う。毛束(hair)・頭頂の面(crown)・髪の絵の印が同じ面を使うので、
どの図でなぞった線も、立体の上で同じ所に来る。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from anime.curves import Point, fair_dome, profile, smooth
from anime.parts import unit

Band = tuple[float, float, float]  # 頭頂で何かが切り替わっていく高さの範囲: (正面からの開き(度), 下, 上)


def opening(angle: np.ndarray) -> np.ndarray:
    """角度(ラジアン) → 正面からの開き(度。左右対称で 0〜180)."""
    return np.degrees(np.abs((angle + np.pi) % (2 * np.pi) - np.pi))


def band_edges(bands: Sequence[Band]) -> list[Callable[[np.ndarray], np.ndarray]]:
    """範囲の [下, 上] の高さを、正面からの開き(度)から求める関数."""
    return [profile([(band[0], band[i]) for band in bands]) for i in (1, 2)]


@dataclass(frozen=True)
class Parting:
    """頭頂の分け目のくぼみ。左右の中央を、つむじから前へ下りる谷."""

    x: float
    depth: float
    width: Sequence[Point]        # (前後位置 y, 谷の幅)
    behind: tuple[float, float]   # つむじの後ろで谷が浅くなり始める所と、消える所(前後位置 y)


@dataclass(frozen=True)
class Gather:
    """頭頂では多くの毛束の根元が集まるので、重なりの高さをそろえる(ばらばらのままだと、毛束が互いに顔を出し合い、線が細切れになる)."""

    level: float              # そろえる高さ(包み面から外向き)
    between: Sequence[Band]   # この高さのあいだで、そろえていく
    uneven: float             # 残す段差の割合。0 にすると、毛束の重なりの順が決まらない


@dataclass(frozen=True)
class EnvelopeShape:
    """髪の包み面。(高さ, 値) の点."""

    half_width: Sequence[Point]
    front_y: Sequence[Point]
    back_y: Sequence[Point]
    # 水平に切った断面の角ばり。2 が楕円で、大きいほど角が張る。正面図と側面図だけでは決まらず、斜めから見た輪郭で決まる
    front_power: Sequence[Point]  # 顔の前。前髪は顔に沿うので、2 より小さく、頬へ向かって平らに寄る
    side_power: Sequence[Point]   # 頬の横。横髪はふくらむので、角が張る
    back_power: Sequence[Point]   # 後ろ半分
    parting: Parting
    gather: Gather
    inset: float = 0.0  # 輪郭は毛束の厚みを含んだ線なので、その分だけ包み面を内側へ下げる


# 輪郭の点をベジェ曲線に当てはめ直すときに許すずれ(設定画の 0.5 画素)。点を全部通すと、点の細かい揺れが、巻き付けた毛束の線すべてに出る
_OUTLINE_SLACK = 0.003
# 顔の前の断面から、頬の横の断面へ切り替わる角度
_CORNER_FROM, _CORNER_TO = np.radians(38.0), np.radians(68.0)
_LIFT_SPAN = 0.16           # 頭頂から下へこの高さまで、ふくらみを上へも効かせる
_VALLEY_FADE = (0.14, 0.07)  # 分け目のくぼみが消える高さと、本来の深さになる高さ(どちらも頭頂から下へ測る)
_SLOPE_STEP = 0.02          # 影のための面の向きを求めるときに、上下の輪郭を比べる幅
_PARTING_REACH = 0.3        # 分け目の線を、頭頂からどこまで下へたどるか
# 立体の点から面の上の位置を求めるときの、出発点の候補の数・点より下へさがす範囲・許すずれ
_STARTS, _STARTS_BELOW, _MISS = 64, 0.05, 2.0e-3
# 式を解くくり返しの、回数・傾きを測る幅・解けない所で動きを抑える小さな値・1回に動かす上限
_ROUNDS, _STEP, _DAMP, _MOVE_LIMIT = 24, 1.0e-4, 1.0e-6, 0.05
_FACING = 0.6  # 面の外向きと視線のそろい具合(内積)がこれより大きい所では、視線の向きだけに動かす


def _newton(place: Callable[[np.ndarray], np.ndarray], state: np.ndarray, target: np.ndarray) -> np.ndarray:
    """place(state) が target になる state を、くり返しで求める(どちらも (n, 3))."""
    for _ in range(_ROUNDS):
        base = place(state)
        slope = np.stack([(place(state + _STEP * axis) - base) / _STEP for axis in np.eye(3)], axis=2)
        pull = np.einsum("nki,nk->ni", slope, target - base)
        square = np.einsum("nki,nkj->nij", slope, slope) + _DAMP * np.eye(3)
        state = state + np.clip(np.linalg.solve(square, pull[..., None])[..., 0], -_MOVE_LIMIT, _MOVE_LIMIT)
    return state


def _solve_angle(reach: Callable[[np.ndarray], np.ndarray], target: np.ndarray) -> np.ndarray:
    """0〜90 度で増えていく reach が、target になる角度(二分法。角ばりが角度で変わるので、式では解けない)."""
    low, high = np.zeros(len(target)), np.full(len(target), np.pi / 2)
    for _ in range(40):
        middle = (low + high) / 2
        short = reach(middle) < target
        low, high = np.where(short, middle, low), np.where(short, high, middle)
    return (low + high) / 2


class HairEnvelope:
    """角度は正面 0・キャラクターの左 +90 度・背面 180 度(ラジアン)。どのビューでも、画面の右へ行くほど角度が増える."""

    def __init__(self, shape: EnvelopeShape) -> None:
        self.shape = shape
        self.width, self.front, self.back = (fair_dome(points, _OUTLINE_SLACK) for points in (shape.half_width, shape.front_y, shape.back_y))
        self._front_power, self._side_power = profile(shape.front_power), profile(shape.side_power)
        self._back_power = profile(shape.back_power)
        self._valley_width = profile(shape.parting.width)
        self._gather = band_edges(shape.gather.between)
        self.top = max(z for z, _ in shape.half_width)
        self.inset = shape.inset

    def _middle(self, z: np.ndarray) -> np.ndarray:
        return np.clip((self.front(z) + self.back(z)) / 2, -0.03, 0.05)

    def _power(self, angle: np.ndarray, z: np.ndarray) -> np.ndarray:
        from_front = np.arccos(np.clip(np.cos(angle), -1.0, 1.0))
        t = smooth((from_front - _CORNER_FROM) / (_CORNER_TO - _CORNER_FROM))
        ahead = self._front_power(z) * (1 - t) + self._side_power(z) * t
        return np.where(from_front < np.pi / 2, ahead, self._back_power(z))

    def _raised(self, z: np.ndarray, grow: np.ndarray | float, valley: np.ndarray | float) -> np.ndarray:
        """頭頂の近くで高さに足し引きする量。頭頂では横の幅が 0 に近づき、grow が高さに効かなくなるので、上向きの分を足す."""
        lift = np.clip((z - self.top) / _LIFT_SPAN + 1.0, 0.0, 1.0)
        fade, full = _VALLEY_FADE
        return (grow - self.inset) * lift - valley * smooth((z - self.top + fade) / (fade - full))

    def _valley(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """分け目のくぼみの、頭頂での深さ."""
        shape = self.shape.parting
        start, end = shape.behind
        return shape.depth * np.exp(-(((x - shape.x) / self._valley_width(y)) ** 2)) * (1.0 - smooth((y - start) / (end - start)))

    def point(self, angle: np.ndarray, z: np.ndarray, grow: np.ndarray | float = 0.0) -> np.ndarray:
        """grow は外へふくらませる量."""
        out = grow - self.inset
        s, c = np.sin(angle), np.cos(angle)
        n = self._power(angle, z)
        middle = self._middle(z)
        width = np.maximum(self.width(z) + out, 1.0e-4)
        front = np.minimum(self.front(z) - out - middle, -1.0e-4)
        back = np.maximum(self.back(z) + out - middle, 1.0e-4)
        x = width * np.sign(s) * np.abs(s) ** (2.0 / n)
        y = middle + np.where(c > 0, front, back) * np.abs(c) ** (2.0 / n)
        return np.stack([x, y, z + self._raised(z, grow, self._valley(x, y))], axis=-1)

    def normal(self, angle: np.ndarray, z: np.ndarray) -> np.ndarray:
        """影と縁の光を決める面の向き。毛束ごとの凹凸を拾わない、髪全体のなめらかな向きにする.

        断面は楕円とみなす(包み面の角ばった断面のままだと、正面の中央で向きが折れる)。
        """
        s, c = np.sin(angle), np.cos(angle)

        def axes(height: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            middle = self._middle(height)
            return np.maximum(self.width(height), 1.0e-3), np.maximum(np.where(c > 0, middle - self.front(height), self.back(height) - middle), 1.0e-3)

        z = np.minimum(z, self.top - 1.0e-3)
        width, depth = axes(z)
        above, below = (np.hypot(w * s, d * c) for w, d in (axes(np.minimum(z + _SLOPE_STEP, self.top)), axes(z - _SLOPE_STEP)))
        out = unit(np.stack([s / width, -c / depth], axis=-1))
        return unit(np.concatenate([out * 2 * _SLOPE_STEP, (below - above)[..., None]], axis=-1))

    def facing(self, points: np.ndarray) -> np.ndarray:
        """立体の点 (…, 3) → normal() と髪の絵に渡す角度。包み面から離れて置いた毛束に使う."""
        x, y, z = np.moveaxis(points, -1, 0)
        z = np.minimum(z, self.top - 1.0e-3)
        middle = self._middle(z)
        depth = np.where(y < middle, middle - self.front(z), self.back(z) - middle)
        return np.arctan2(x / np.maximum(self.width(z), 1.0e-3), (middle - y) / np.maximum(depth, 1.0e-3))

    def flatten(self, angle: np.ndarray, z: np.ndarray) -> np.ndarray:
        """(角度, 高さ) → 頭頂を原点にした平面の座標 (…, 2)。頭頂からの隔たり(高さの差の平方根)を半径、角度を向きとする.

        頭頂では角度が決まらず、高さのわずかな差で横へ大きく動く。平面の座標ならどちらも起きないので、
        頭頂の近くで式を解いたり傾きを測ったりするときに使う。
        """
        return np.sqrt(np.maximum(self.top - z, 0.0))[..., None] * np.stack([np.sin(angle), np.cos(angle)], axis=-1)

    def unflatten(self, flat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """flatten() の逆."""
        return np.arctan2(flat[..., 0], flat[..., 1]), self.top - (flat ** 2).sum(axis=-1)

    def from_flat(self, flat: np.ndarray, grow: np.ndarray | float = 0.0) -> np.ndarray:
        """point() と同じ点を、平面の座標 (…, 2) から求める."""
        return self.point(*self.unflatten(flat), grow)

    def coordinates(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """point() の逆。立体の点 (…, 3) → (角度, 高さ, ふくらませた量)."""
        target = points.reshape(-1, 3)
        # 出発点は、同じ角度の縦の線の上の、いちばん近い所。遠くから始めると「一番高い所から大きくふくらませた点」という別の答えに落ちる
        angle = self.facing(target)
        away = np.linspace(0.0, np.sqrt(self.top - target[:, 2].min(initial=self.top) + _STARTS_BELOW), _STARTS)[1:]
        line = self.point(angle[:, None], (self.top - away ** 2)[None], 0.0)
        nearest = np.linalg.norm(line - target[:, None], axis=2).argmin(axis=1)
        start = np.concatenate([self.flatten(angle, self.top - away[nearest] ** 2), np.zeros((len(target), 1))], axis=1)
        place = lambda state: self.from_flat(state[:, :2], state[:, 2])
        found = _newton(place, start, target)
        self._check(place(found), target)
        return tuple(value.reshape(points.shape[:-1]) for value in (*self.unflatten(found[:, :2]), found[:, 2]))

    @staticmethod
    def _check(found: np.ndarray, target: np.ndarray) -> None:
        miss = np.linalg.norm(found - target, axis=1)
        if miss.max(initial=0.0) > _MISS:
            raise ValueError(f"包み面の上の位置を求められない点がある: {target[miss.argmax()].round(3)}(ずれ {miss.max():.4f})")

    def slide(self, points: np.ndarray, sight: np.ndarray, goal: np.ndarray) -> np.ndarray:
        """点 (n, 3) を視線 sight に沿って動かし、包み面からの高さを goal にする。その視線の図では、位置が変わらない.

        頭の輪郭の近くでは、視線が面と平行に近づいて、わずかな高さのために遠くまで動いてしまうので、面の外向きに切り替える。
        """
        angle, z, _ = self.coordinates(points)
        out = self.normal(angle, z)
        facing = (out * sight).sum(axis=-1, keepdims=True)
        along = smooth(np.abs(facing) / _FACING)
        way = unit(np.sign(facing) * sight * along + out * (1.0 - along))
        start = np.concatenate([self.flatten(angle, z), np.zeros((len(points), 1))], axis=1)
        place = lambda state: self.from_flat(state[:, :2], goal) - state[:, 2:] * way
        found = _newton(place, start, points)
        self._check(place(found), points)
        return self.from_flat(found[:, :2], goal)

    def gathering(self, points: np.ndarray) -> np.ndarray:
        """立体の点 (…, 3) で、重なりの高さをそろえる処理(gathered)がどれだけ進んでいるか(0〜1)."""
        low, high = (edge(opening(self.facing(points))) for edge in self._gather)
        return smooth((points[..., 2] - low) / (high - low))

    def gathered(self, points: np.ndarray, sight: np.ndarray, swell: np.ndarray | float = 0.0) -> np.ndarray:
        """頭頂へ近づくほど重なりの高さをそろえた、毛束の点 (…, 3). sight はなぞった図の視線.

        swell は、そろえた点に足すふくらみ(向き付きの量。そろえた所ほど減らす)。先に足してからそろえると、視線の向きにしか動かないので、
        ふくらみが横へのずれに化けて、毛束の幅の線が弓なりに曲がる。
        """
        gather, done = self.shape.gather, self.gathering(points)
        near = done > 0.0
        moving = points[near]
        _, _, grow = self.coordinates(moving)
        share = (1.0 - gather.uneven) * done[near]
        out = points.copy()
        out[near] = self.slide(moving, np.broadcast_to(sight, points.shape)[near], grow + (gather.level - grow) * share)
        return out + swell * (1.0 - done)[..., None]

    def parting_point(self, y: float) -> tuple[float, float, float]:
        """分け目の線(正面の中央を、頭頂から前へ下りる線)の上の、前後位置 y の点。頭頂より後ろなら頭頂."""
        z = np.linspace(self.top - _PARTING_REACH, self.top - 2.0e-4, 200)
        line = self.front(z) + self.inset
        y = min(y, float(line[-1]))
        return self.shape.parting.x, y, float(np.interp(y, line, z))

    def before_lift(self, z: np.ndarray, grow: np.ndarray | float) -> np.ndarray:
        """point() が頭頂で足す分を差し引いて、結果がちょうど高さ z になる元の高さ(分け目のくぼみは含めない)."""
        low = self.top - _LIFT_SPAN
        return np.where(z > low, np.minimum(low + (z - low) / (1.0 + (grow - self.inset) / _LIFT_SPAN), self.top - 1.0e-3), z)

    def angle_on(self, view: str, across: np.ndarray, z: np.ndarray, grow: np.ndarray | float) -> np.ndarray:
        """設定画のビューの上での横位置 → 角度."""
        if view == "front":
            return self.angle_from_front(across, z, grow, behind=False)
        if view == "back":
            return self.angle_from_front(-across, z, grow, behind=True)
        if view == "side":
            return self.angle_from_side(across, z, grow)
        raise ValueError(f"知らないビュー {view}")

    def angle_from_front(self, x: np.ndarray, z: np.ndarray, grow: np.ndarray | float, behind: bool) -> np.ndarray:
        """正面図(背面図)の横位置 → 角度."""
        t = np.clip(np.abs(x) / np.maximum(self.width(z) + grow - self.inset, 1.0e-4), 0.0, 1.0)
        facing = (lambda a: np.pi - a) if behind else (lambda a: a)
        a = _solve_angle(lambda a: np.sin(a) ** (2.0 / self._power(facing(a), z)), t) * np.sign(x)
        return np.where(x >= 0, np.pi - a, -np.pi - a) if behind else a

    def angle_from_side(self, y: np.ndarray, z: np.ndarray, grow: np.ndarray | float) -> np.ndarray:
        """左側面図の前後位置 → 角度(キャラクターの左側)."""
        grow = grow - self.inset
        middle = self._middle(z)
        ahead = y < middle
        span = np.where(ahead, middle - (self.front(z) - grow), self.back(z) + grow - middle)
        t = np.clip(np.abs(y - middle) / np.maximum(span, 1.0e-6), 0.0, 1.0)
        facing = lambda a: np.where(ahead, a, np.pi - a)
        a = _solve_angle(lambda a: 1.0 - np.cos(a) ** (2.0 / self._power(facing(a), z)), 1.0 - t)
        return facing(a)
