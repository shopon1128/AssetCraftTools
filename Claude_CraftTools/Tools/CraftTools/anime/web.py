"""揺れる布や髪の上に置く、骨の網. 網の骨の並びと、部品がその骨に付いていく割合を決める.

網は「縦の線 × 節」の点の並びで、線の節から次の節までが骨1本になる。一番上の節は体に付いていき、残りが揺れる(sway.py)。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np

from anime.cloth import Sheet, flipped, weave
from anime.parts import Part, grid_faces, unit
from anime.rig import SIDE_MARK, SIDES, Bone, Skeleton, packed, weighted

_PART_ENDS = dict(zip(SIDES, ("_L", "_R")))  # 左右の対になる部品の、名前の終わり
_CHUNK = 256  # 近い所を、一度に調べる点の数(まとめて調べると、メモリを使いすぎる)
_FINE = 5     # 付いていく割合を調べるとき、網の1マスを縦横それぞれ何か所で代表させるか
_BLUR = 0.05  # 付いていく割合を混ぜる広さ(頭の高さに対する比)


@dataclass(frozen=True)
class Web:
    """網の定義。縦の線は上から下へ書き、点の数をそろえる(点が、そのまま節になる)."""

    name: str
    lines: Sequence[np.ndarray]
    parts: Sequence[str]        # この網に付いていく部品(名前の、最初の _ より前)
    follow: Sequence[str]       # 一番上の節の位置と、網の骨の元の向きが、付いていく体の骨
    hits: Sequence[str]         # 当たる体の部分(sway.py の Block の group)
    sides: str = "pair"         # pair: 左右の対を作る / whole: 中央をまたぐ1枚(左だけを書き、最後の線を中央に置く)/ one: 書いたとおり
    ring: bool = False          # 最後の線と最初の線をつないで、一周させるか
    stiff: float = 1.0          # 形を保つ強さ。布の重さの何倍の力で、元の向き(follow の骨と一緒に向きが変わる)へ戻ろうとするか
    drag: float = 8.0           # 動きの収まる速さ(1秒あたり)
    room: tuple[float, float] = (0.55, 1.08)  # となりの線との間が、素立ちの何倍まで縮み、何倍まで伸びるか
    gap: float = 5.0            # 体との間(画素)。線と線のあいだでは布がまっすぐ張るので、その分のゆとりも含める
    over: Sequence[str] = ()    # すぐ内側に重なる網。離れるのはよいが、めり込まない
    beside: Sequence[str] = ()  # hits のうち、布の外側を通る物(腕)。布が吊られている所の側へ押すだけで、動く向きへは運ばない(運ぶと、腕が横切った布が、腕の反対側に引っかかったまま残る)
    sewn: np.ndarray | None = None  # 最後の線のさらに先で、体に縫い付けた縁(線と同じ数の点)。縁に近い布ほど、揺れずに体へ付いていく

    def __post_init__(self) -> None:
        if not set(self.beside) <= set(self.hits):
            raise ValueError(f"{self.name}: 外側を通る物(beside)は、当たる物(hits)の中から選ぶ")
        if self.sewn is not None and (self.ring or self.sides == "whole" or len(self.sewn) != len(self.lines[-1])):
            raise ValueError(f"{self.name}: 縫い付けた縁(sewn)は、一周せず中央もまたがない網に、線と同じ数の点で書く")


@dataclass(frozen=True)
class Woven:
    """左右を作り終えた網."""

    web: Web
    nodes: np.ndarray         # (節, 線, 3)
    side: str | None = None   # 左右の対の、どちら側か

    @property
    def rows(self) -> int:
        """縦の線1本の、骨の数."""
        return len(self.nodes) - 1

    @property
    def columns(self) -> int:
        return self.nodes.shape[1]

    def holds(self, part: str) -> bool:
        """部品 part が、この網に付いていくか."""
        return part.split("_")[0] in self.web.parts and (self.side is None or part.endswith(_PART_ENDS[self.side]))

    @property
    def closed(self) -> np.ndarray:
        """最後に線をもう1本足して、面を張れるようにした節。足すのは、縫い付けた縁があればその縁、一周する網では最初の線、線が1本だけの網では同じ線."""
        if self.web.sewn is not None:
            return np.concatenate([self.nodes, self.web.sewn[:, None]], axis=1)
        return np.concatenate([self.nodes, self.nodes[:, :1]], axis=1) if self.web.ring or self.columns == 1 else self.nodes

    def place(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """点に一番近い、網の上の (線の番号, 節の番号, そこから点への向き)。番号は小数で、あいだの位置を表す."""
        nodes = self.closed
        flat, faces = nodes.reshape(-1, 3), grid_faces(*nodes.shape[:2])
        face, share = _nearest(points, flat, faces)
        row, column = np.divmod(faces[face], nodes.shape[1])
        return (column * share).sum(axis=1), (row * share).sum(axis=1), points - (flat[faces[face]] * share[..., None]).sum(axis=1)

    def shares(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(体の骨に残る割合 (点の数,), 網の骨に付いていく割合 (点の数, 骨の数)).

        網の上の近い所ほど重くして、まわりの割合を混ぜる。一番近い所だけで決めると、布の角の内側のように、どちらの面にも近い所で、付いていく骨が急に変わって布が裏返る。
        """
        spots, own = self._samples
        out = np.empty((len(points), own.shape[1]))
        for first in range(0, len(points), _CHUNK):
            far = ((points[first: first + _CHUNK, None] - spots) ** 2).sum(axis=2)
            near = np.exp((far.min(axis=1, keepdims=True) - far) / _BLUR ** 2)
            out[first: first + _CHUNK] = near @ own / near.sum(axis=1, keepdims=True)
        return out[:, 0], out[:, 1:]

    @cached_property
    def _samples(self) -> tuple[np.ndarray, np.ndarray]:
        """網の面の上に細かく取った点と、そこで付いていく割合(1列目が体の骨、残りが網の骨)。体に付いたままの、上の端より上へも、骨1本分だけ伸ばしておく."""
        nodes = self.closed
        nodes = np.concatenate([2.0 * nodes[:1] - nodes[1:2], nodes])
        share = (np.arange(_FINE) + 0.5) / _FINE
        a, b = (axis.reshape(-1, 1, 1) for axis in np.meshgrid(share, share, indexing="ij"))  # マスの中の、縦の位置と横の位置
        r, c = (axis.reshape(1, -1) for axis in np.indices((len(nodes) - 1, nodes.shape[1] - 1)))
        spots = (nodes[r, c] * (1.0 - a) + nodes[r + 1, c] * a) * (1.0 - b) + (nodes[r, c + 1] * (1.0 - a) + nodes[r + 1, c + 1] * a) * b
        row, column = (r - 1 + a[..., 0]).reshape(-1), (c + b[..., 0]).reshape(-1)
        # 骨と骨の境は、前後の半分ずつで混ぜる
        own, point = np.zeros((len(row), 1 + self.rows * self.columns)), np.arange(len(row))
        own[:, 0] = np.clip(0.5 - row, 0.0, 1.0)
        left = column.astype(int)
        for number in range(self.rows):
            along = np.clip(1.0 - np.abs(row - (number + 0.5)), 0.0, 1.0)
            if number == self.rows - 1:
                along[row > number + 0.5] = 1.0
            for at, part in ((left, 1.0 - (column - left)), (left + 1, column - left)):
                bone = 1 + number * self.columns + at % self.columns
                if self.web.sewn is not None:
                    bone[at == self.columns] = 0  # 縫い付けた縁は、体の骨に付いていく
                own[point, bone] += along * part
        return spots.reshape(-1, 3), own


def picked(sheet: Sheet, across: Sequence[float], down: Sequence[float]) -> list[np.ndarray]:
    """布 sheet の面の上から、縦の位置 down・横の位置 across(どちらも 0〜1)の点を取った、縦の線."""
    net = weave(sheet)
    rows = np.linspace(0.0, 1.0, len(net.grid))
    column = lambda at: np.stack([[np.interp(at, net.across, line) for line in axis] for axis in np.moveaxis(net.grid, 2, 0)])
    return [np.stack([np.interp(down, rows, axis) for axis in column(at)], axis=1) for at in across]


def _nearest(points: np.ndarray, verts: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """一番近い面の番号と、その面の一番近い所を表す、3つの頂点の割合."""
    corners = verts[faces]
    e1, e2 = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    d11, d12, d22 = (e1 * e1).sum(axis=1), (e1 * e2).sum(axis=1), (e2 * e2).sum(axis=1)
    area = np.maximum(d11 * d22 - d12 * d12, 1.0e-18)
    faces_out, shares_out = [], []
    for first in range(0, len(points), _CHUNK):
        p = points[first: first + _CHUNK, None]
        q = p - corners[:, 0]
        d1, d2 = (q * e1).sum(axis=2), (q * e2).sum(axis=2)
        v, w = (d22 * d1 - d12 * d2) / area, (d11 * d2 - d12 * d1) / area
        inside = np.stack([1.0 - v - w, v, w], axis=2)
        options = [np.where((inside >= 0.0).all(axis=2, keepdims=True), inside, np.nan)]
        for i in range(3):  # 面の外に足が下りるときは、3つの辺の上で一番近い所
            j = (i + 1) % 3
            edge = corners[:, j] - corners[:, i]
            along = np.clip(((p - corners[:, i]) * edge).sum(axis=2) / np.maximum((edge * edge).sum(axis=1), 1.0e-18), 0.0, 1.0)
            on = np.zeros((*along.shape, 3))
            on[..., i], on[..., j] = 1.0 - along, along
            options.append(on)
        shares = np.concatenate(options, axis=1)  # (点, 4 × 面, 3)
        owner = np.tile(np.arange(len(faces)), len(options))
        far = np.linalg.norm(p - np.einsum("nfk,fkd->nfd", shares, corners[owner]), axis=2)
        best = np.where(np.isnan(far), np.inf, far).argmin(axis=1)
        faces_out.append(owner[best])
        shares_out.append(shares[np.arange(len(best)), best])
    return np.concatenate(faces_out), np.concatenate(shares_out)


def _wove(web: Web) -> list[Woven]:
    lines = [np.asarray(line, dtype=float) for line in web.lines]
    if web.sides == "one":
        return [Woven(web, np.stack(lines, axis=1))]
    if web.sides == "whole":
        return [Woven(web, np.stack([*lines, *(flipped(line) for line in lines[-2::-1])], axis=1))]
    nodes = np.stack(lines, axis=1)
    named = lambda side, sewn: replace(web, name=web.name + side, follow=[bone.replace(SIDE_MARK, side) for bone in web.follow], sewn=sewn)
    edges = (None, None) if web.sewn is None else (web.sewn, flipped(web.sewn))
    return [Woven(named(side, sewn), points, side) for side, points, sewn in zip(SIDES, (nodes, flipped(nodes)), edges)]


class Rig:
    """体の骨に、網の骨を足した全体。部品の付き方を決める."""

    def __init__(self, body: Skeleton, webs: Sequence[Web]) -> None:
        self.body = body
        self.webs = [woven for web in webs for woven in _wove(web)]
        self.starts = [int(at) for at in np.cumsum([len(body.bones), *(woven.rows * woven.columns for woven in self.webs)])]  # 網ごとの、最初の骨の番号
        bones = list(body.bones)
        for woven, start in zip(self.webs, self.starts):
            above = body.weights(woven.nodes[0], woven.web.follow).argmax(axis=1)
            for row in range(woven.rows):
                for column in range(woven.columns):
                    head, tail = woven.nodes[row, column], woven.nodes[row + 1, column]
                    parent = int(above[column]) if row == 0 else start + (row - 1) * woven.columns + column
                    bones.append(Bone(f"{woven.web.name}{column}_{row}", parent, head, tail, unit(tail - head)))
        self.skeleton = Skeleton(tuple(bones))

    def on_web(self, number: int, points: np.ndarray, body: np.ndarray) -> np.ndarray:
        """number 番目の網に付いていく点の、骨ごとの割合。body は、体の骨だけに付いていくときの割合."""
        out = np.zeros((len(points), self.starts[-1]))
        keep, own = self.webs[number].shares(points)
        out[:, : body.shape[1]] = body * keep[:, None]
        out[:, self.starts[number]: self.starts[number + 1]] = own
        return out

    def bound(self, part: Part, table: Mapping[str, Sequence[str]], solid: Sequence[str]) -> Part:
        """部品に、付いていく骨を書き込む."""
        body = weighted(part, self.body, table, solid)
        number = next((i for i, woven in enumerate(self.webs) if woven.holds(part.name)), None)
        bones, weights = packed(body if number is None else self.on_web(number, part.verts, body))
        return replace(part, bones=bones, weights=weights)
