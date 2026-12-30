"""折れ目のある毛束。耳の前の横髪のように、正面を向く面と、横から見える面が、1本の束の中でつながる.

1枚の設定画でなぞった2本の縁だけでは、横へ回り込む束は作れない(正面図には横の面が、側面図には正面の面が写らない)。
正面の縁・折れ目・後ろの縁の3本を、それぞれ2枚の設定画から立体の線に解いて、そのあいだに面を張る。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from anime.curves import Point, profile, smooth
from anime.envelope import HairEnvelope
from anime.hair import FULL_WIDTH, Amount, Seam, Side, Strand, amount_at, outward, row_places, solidify, traced_line
from anime.head import FaceSurface
from anime.parts import unit
from anime.sheet import SheetView


@dataclass(frozen=True)
class SolidLine:
    """2枚の設定画から位置を決めた線。view の図でなぞり、その図に写らない向きの位置を depth(高さ → 値)で与える."""

    view: str
    points: Sequence[Point]
    depth: Sequence[Point]  # 正面図でなぞったなら y、側面図でなぞったなら x


@dataclass(frozen=True)
class Lock:
    """キャラクターの左側の束として書く(正面図で、内側が左)."""

    name: str
    front: SolidLine  # 顔の側の縁
    fold: SolidLine   # 折れ目。正面から見たときの、束の外側の輪郭
    rear: SolidLine   # 後ろの縁
    line: tuple[Amount, Amount]  # (顔の側の縁, 後ろの縁) の輪郭線の太さ。なぞった図の縦の画素で決める
    # (下, 上)。後ろの縁は、上の高さまでは折れ目と同じ1本の線で、下の高さへ向けて離れていく。同じ境の線でも、正面図と側面図では
    # 前後位置が少し食い違うので、別々に置くと頭頂で線が二重になる
    join: tuple[float, float]
    bulge: float = 0.012
    thick: float = 0.020
    side: Side = "drawn"

    def build(self, views: dict[str, SheetView], envelope: HairEnvelope, face: FaceSurface) -> Strand:
        return build_lock(self, views, envelope)


_DENSE = 400
_FACE = 6           # 1つの面を横に分ける数
_NARROW = 0.004     # 面の幅がこれより狭い所(折れ目と後ろの縁が重なる所)は、面の向きが決まらないので、隣の面の向きを使う
_GATHER = 0.94      # 3本の線を、毛先の1点へ集め始める所(根元 0 〜 毛先 1)


class _Placed:
    """立体に置いた線."""

    def __init__(self, line: SolidLine, view: SheetView) -> None:
        self.traced = traced_line(view, line.points, _DENSE)
        plane, depth = view.plane(self.traced), profile(line.depth)
        across, hidden = (1, 0) if line.view == "side" else (0, 1)
        self.points = np.empty((_DENSE, 3))
        self.points[:, across], self.points[:, hidden], self.points[:, 2] = plane[:, 0], depth(plane[:, 1]), plane[:, 1]
        self.peak = int(np.argmax(self.points[:, 2]))  # つむじから登る部分は頭頂の面に隠れるので、束の面には使わない
        self.top, self.tip = self.points[self.peak, 2], self.points[-1, 2]
        if (np.diff(self.points[self.peak:, 2]) >= 0.0).any():
            raise ValueError(f"折れ目のある毛束の線が、途中で上へ戻っている: {line.points[0]} 〜 {line.points[-1]}")

    def at(self, z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """高さ z での (立体の位置, なぞった図の縦の画素)."""
        rising = lambda values: values[self.peak:][::-1]
        columns = [np.interp(z, rising(self.points[:, 2]), rising(values)) for values in (*self.points.T, self.traced[:, 1])]
        return np.stack(columns[:3], axis=1), columns[3]


def build_lock(lock: Lock, views: dict[str, SheetView], envelope: HairEnvelope, rows: int = 64) -> Strand:
    lines = [_Placed(line, views[line.view]) for line in (lock.front, lock.fold, lock.rear)]
    sights = [views[line.view].sight for line in (lock.front, lock.fold, lock.rear)]
    top, tip = min(line.top for line in lines), max(line.tip for line in lines)
    u = row_places(rows)
    z = top + (tip - top) * u
    (front, front_trace), (fold, _), (rear, rear_trace) = (line.at(z) for line in lines)
    low, high = lock.join
    leave = lambda height: smooth((high - height) / (high - low))[:, None]  # 後ろの縁が、折れ目からどれだけ離れたか
    rear = fold + (rear - fold) * leave(z)
    gather = smooth((u - _GATHER) / (1.0 - _GATHER))[:, None]
    end = (front + fold + rear) / 3
    front, fold, rear = (edge + (end - edge) * gather for edge in (front, fold, rear))

    q = np.linspace(0.0, 1.0, _FACE + 1)
    c = np.linspace(-1.0, 1.0, 2 * _FACE + 1)
    down = unit(np.gradient(fold, axis=0))
    sheets, across, ahead, swell = [], [], [], []
    for a, b in ((front, fold), (fold, rear)):
        wide = np.linalg.norm(b - a, axis=1)[:, None]
        direction = unit(b - a)
        sheets.append(a[:, None] * (1 - q[None, :, None]) + b[:, None] * q[None, :, None])
        across.append(direction)
        ahead.append(unit(np.cross(down, direction)))
        swell.append(np.clip(wide / FULL_WIDTH, 0.0, 1.0) * 4 * q[None] * (1 - q[None]))
    thin = (np.linalg.norm(rear - fold, axis=1) < _NARROW)[:, None]
    across[1], ahead[1] = np.where(thin, across[0], across[1]), np.where(thin, ahead[0], ahead[1])

    def join(pair: list[np.ndarray]) -> np.ndarray:
        """2つの面の向き (行, 3) を列ごとに並べる。折れ目の列は、両方の面の中間."""
        ahead_face, side_face = (np.repeat(values[:, None], _FACE, axis=1) for values in pair)
        return np.concatenate([ahead_face, unit(pair[0] + pair[1])[:, None], side_face], axis=1)

    sheet = np.concatenate([sheets[0], sheets[1][:, 1:]], axis=1)
    across, ahead = join(across), outward(join(ahead), sheet, envelope)
    bulge = np.concatenate([swell[0], swell[1][:, 1:]], axis=1) * lock.bulge
    slim = np.clip(np.linalg.norm(fold - front, axis=1) / FULL_WIDTH, 0.0, 1.0)[:, None]
    inner = sheet - ahead * (lock.thick * slim * np.sqrt(1.0 - c[None] ** 2))[..., None]
    # 3本の線はなぞった図が違うので、あいだの列では、両側の線の視線の中間の向きに動かす
    toward_fold, toward_rear = np.clip(c + 1.0, 0.0, 1.0)[None, :, None], (np.clip(c, 0.0, 1.0)[None] * leave(z))[..., None]
    sight = unit(sights[0] + (sights[1] - sights[0]) * toward_fold + (sights[2] - sights[1]) * toward_rear)
    outer, inner = envelope.gathered(sheet, sight, ahead * bulge[..., None]), envelope.gathered(inner, sight)
    mix = (c[None] + 1) / 2
    edges = amount_at(lock.line[0], front_trace)[:, None] * (1 - mix) + amount_at(lock.line[1], rear_trace)[:, None] * mix
    part = solidify(lock.name, outer, inner, across, ahead, c, u[:, None], edges, slim, envelope.facing(outer), envelope)

    # 境の線は、つむじから折れ目をたどり、途中から後ろの縁へ離れていく
    path = lines[1].points
    behind, trace = lines[2].at(path[:, 2])
    left = np.where(np.arange(len(path)) < lines[1].peak, 0.0, leave(path[:, 2])[:, 0])[:, None]
    seam_sight = unit(sights[1] + (sights[2] - sights[1]) * left)
    return Strand(part, [Seam(envelope.gathered(path + (behind - path) * left, seam_sight), amount_at(lock.line[1], trace), 1.0, seam_sight)])
