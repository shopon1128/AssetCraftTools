"""三面図でなぞった線を、立体の線にする.

三面図は高さがそろっているので、正面図(か背面図)の横と、側面図の横を同じ高さで組にすれば、点の立体の位置が決まる。
線はこの組 (中心からの横, 高さ, 側面図の横) の並びで書く。単位は設定画の画素で、横はキャラクターの左が正。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator

from anime.parts import unit
from anime.sheet import SheetView

Spot = tuple[float, float, float]                # (中心からの横, 高さ, 側面図の横)
Ring = tuple[float, float, float, float, float]  # 筒を水平に切った輪: (高さ, 正面図の右の縁, 左の縁, 側面図の前の縁, 後ろの縁)
Level = float | Sequence[tuple[float, float]]    # 決まった値か、(位置, 値) の表。表のあいだは直線でつなぐ

EIGHT = tuple(range(0, 360, 45))  # 筒の縦の線を引く角度(度。正面 0、キャラクターの左 90)
_LINE_STEPS = 14  # 筒の縦の線を刻む数
_HOOP_STEPS = 24  # 輪を刻む数
_GROOVE_TOP = 0.15    # ひだの谷の、上端での開き(裾での開きに対する比)。0 にすると線どうしが重なる
_GROOVE_FLOOR = 0.90  # ひだの谷底の幅(開きに対する比)


@dataclass(frozen=True)
class ThreeView:
    """高さのそろった正面図・側面図・背面図."""

    front: SheetView
    side: SheetView
    back: SheetView

    @property
    def head(self) -> float:
        """立体の座標の 1 にあたる画素数."""
        return self.front.head

    @property
    def views(self) -> dict[str, SheetView]:
        return {"front": self.front, "side": self.side, "back": self.back}

    def line(self, spots: Sequence[Spot] | np.ndarray) -> np.ndarray:
        """画素の組の並び → 立体の線."""
        p = np.asarray(spots, dtype=float)
        return np.stack([p[..., 0] / self.head, (p[..., 2] - self.side.center) / self.head, (self.front.chin - p[..., 1]) / self.head], axis=-1)

    def spots(self, points: np.ndarray) -> np.ndarray:
        """line の逆. 立体の点 → 画素の組."""
        p = np.asarray(points, dtype=float) * self.head
        return np.stack([p[..., 0], self.front.chin - p[..., 2], p[..., 1] + self.side.center], axis=-1)

    def pipe(self, path: Sequence[Spot], radii: Sequence[tuple[float, float]], power: float = 2.0, tip: bool = True) -> list[np.ndarray]:
        """道筋に沿う筒の縦の線。radii は (左右, 前後) の半径の画素、power は切り口の角張り(2 が楕円)。tip なら先を丸く閉じる(半径の分だけ、道筋より先へ伸びる)."""
        middle, radius = self.line(path), np.array(radii, dtype=float) / self.head
        along = unit(np.gradient(middle, axis=0))
        if tip:
            round_off = np.radians([35.0, 65.0, 90.0])
            middle = np.concatenate([middle, middle[-1] + along[-1] * radius[-1].min() * np.sin(round_off)[:, None]])
            radius = np.concatenate([radius, radius[-1] * np.cos(round_off)[:, None]])
            along = np.concatenate([along, np.repeat(along[-1:], len(round_off), axis=0)])
        ahead = np.array([0.0, -1.0, 0.0])
        front = unit(ahead - (along @ ahead)[:, None] * along)
        left = np.cross(front, along)
        turn = np.radians(EIGHT)
        return [middle + left * radius[:, :1] * _swell(np.sin(t), power) + front * radius[:, 1:] * _swell(np.cos(t), power) for t in turn]

    def hoop(self, front: tuple[float, float], rear: tuple[float, float], middle: float, half: float, power: float = 2.0) -> np.ndarray:
        """側面図の上の2点 (側面図の横, 高さ) を結ぶ、斜めに切った輪。middle は中心からの横、half は半分の幅."""
        turn = np.linspace(0.0, 2 * np.pi, _HOOP_STEPS, endpoint=False)
        share = (1.0 - _swell(np.cos(turn), power)) / 2
        a, b = np.array(front, dtype=float), np.array(rear, dtype=float)
        at = a + (b - a) * share[:, None]
        return self.line(np.stack([middle + half * _swell(np.sin(turn), power), at[:, 1], at[:, 0]], axis=1))


@dataclass(frozen=True)
class Trunk:
    """水平に切った輪を積んだ筒(首・胴・脚)。服は、この表面に沿わせて巻く."""

    view: ThreeView
    rings: Sequence[Ring]
    power: float = 2.0  # 輪の角張り。2 が楕円

    def _cut(self, height: np.ndarray) -> np.ndarray:
        """その高さの輪の (右の縁, 左の縁, 前の縁, 後ろの縁)."""
        data = np.array(sorted(self.rings), dtype=float)
        return PchipInterpolator(data[:, 0], data[:, 1:])(np.clip(height, data[0, 0], data[-1, 0])).T

    def traced(self, spots: Sequence[tuple[float, float]], grow: float = 0.0) -> np.ndarray:
        """正面図でなぞった線 (中心からの横, 高さ) を、表面の手前側に載せる。grow は表面から浮かせる画素."""
        across, height = np.asarray(spots, dtype=float).T
        right, left, _, _ = self._cut(height)
        share = np.clip((across - (right + left) / 2) / ((left - right) / 2 + grow), -1.0, 1.0)
        return self.surface(np.degrees(np.arcsin(_swell(share, 4.0 / self.power))), height, grow)

    def surface(self, angle: np.ndarray | float, height: np.ndarray, grow: np.ndarray | float = 0.0) -> np.ndarray:
        """表面の点。angle は度、grow は外へふくらませる画素."""
        right, left, front, rear = self._cut(height)
        turn = np.radians(angle)
        across = (right + left) / 2 + ((left - right) / 2 + grow) * _swell(np.sin(turn), self.power)
        depth = (front + rear) / 2 - ((rear - front) / 2 + grow) * _swell(np.cos(turn), self.power)
        return self.view.line(np.stack([across, np.asarray(height, dtype=float), depth], axis=-1))

    def wrap(self, top: Level, bottom: Level, grow: float = 0.0, angles: Sequence[Level] = EIGHT) -> list[np.ndarray]:
        """表面に巻く布の、縦の線。top・bottom は、高さか (角度, 高さ) の表。angles の1つ1つは、角度か (高さ, 角度) の表(斜めの縁)."""
        lines = []
        for angle in angles:
            level = angle if isinstance(angle, (int, float)) else float(np.mean([a for _, a in angle]))
            height = np.linspace(_level(top, level, 360.0), _level(bottom, level, 360.0), _LINE_STEPS)
            lines.append(self.surface(_level(angle, height), height, grow))
        return lines

    def pleats(self, top: float, bottom: Level, grooves: Sequence[tuple[Level, float]], depth: float) -> list[np.ndarray]:
        """ひだのある筒の、縦の線。grooves は、谷の (角度か (高さ, 角度) の表, 裾での幅の半分の角度)。谷は裾へ行くほど開き、depth の画素だけ奥へ入る.

        線は谷ごとに5本(手前の縁・谷底の両端・手前の縁・次の谷までの中央)。最初の4本が折り目になる。
        """
        share = np.linspace(0.0, 1.0, _LINE_STEPS)
        down = lambda angle: top + (_level(bottom, angle, 360.0) - top) * share
        aim = np.stack([_level(angle, down(0.0)) for angle, _ in grooves])
        lines = []
        for middle, after, (_, half) in zip(aim, np.concatenate([aim[1:], aim[:1] + 360.0]), grooves):
            open_ = half * (_GROOVE_TOP + (1.0 - _GROOVE_TOP) * share)
            for side, floor in ((-1.0, False), (-1.0, True), (1.0, True), (1.0, False)):
                lines.append(self.surface(middle + side * open_ * (_GROOVE_FLOOR if floor else 1.0), down(middle[-1]), -depth * share * floor))
            between = (middle + after) / 2
            lines.append(self.surface(between, down(between[-1])))
        return lines


def _swell(value: np.ndarray, power: float) -> np.ndarray:
    """円の座標を、角張った輪(power が 2 より大きい)の座標にする."""
    return np.sign(value) * np.abs(value) ** (2.0 / power)


def _level(level: Level, at: np.ndarray | float, period: float | None = None) -> np.ndarray | float:
    if isinstance(level, (int, float)):
        return np.full_like(at, level, dtype=float) if isinstance(at, np.ndarray) else float(level)
    where, value = np.array(sorted(level), dtype=float).T
    return np.interp(at, where, value, period=period)
