"""骨の位置と、部品が骨に付いていく割合(重み).

重みは「素立ちの位置だけで決まる場」から取る。重なった布の同じ所は同じ重みになるので、曲げても互いに突き抜けない。
部品ごとに決めるのは「どの骨に付いていってよいか」だけ(体のすぐ横にある袖が、胴に付いていかないように)。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np

from anime.parts import Part, unit
from anime.threeview import Spot, ThreeView

MOST_BONES = 4      # 1つの頂点が付いていく骨の数の上限(Unity の既定の品質で使われる数)
SIDES = ("Left", "Right")
SIDE_MARK = "@"     # 部品の側の印。左の部品では Left、右の部品では Right に読み替える
_MIDDLE_MIX = 0.05  # 体の中央をまたいで、左の骨から右の骨へ移る幅の半分(頭の高さに対する比)
_SAME_WAY = 0.5     # 親と自分の向きの内積がこれより小さければ(60 度より折れていれば)、移っていく向きは自分の向きにする


@dataclass(frozen=True)
class Joint:
    """骨1本の定義。位置は三面図の画素の組。左右の対になる骨は、左(名前が Left で始まる)だけを書く."""

    parent: str | None
    at: Spot                                  # 付け根
    soft: float = 0.0                         # 付け根の前後それぞれこの画素のあいだで、親から自分へ少しずつ移る
    aim: Spot | None = None                   # 移っていく向き。省くと、親の骨と自分の骨の向きのまん中
    reach: tuple[float, float] | None = None  # 付いていく範囲。骨からの距離が1つ目の画素を超えると弱まり、2つ目でなくなる。省くと限りがない
    tip: Spot | None = None                   # 先。省くと、最初の子の付け根
    half: str | None = None                   # 付け根に足す、自分の半分だけ回る骨の名前。深く曲げたときに、付け根が細くつぶれるのを防ぐ
    twist: float = 0.0                        # 子の骨のひねりを、代わりに引き受ける割合。手首だけがねじれて、細くしぼれるのを防ぐ
    front: Spot | None = None                 # 骨の表の向き。ひじ・ひざの骨なら曲げたときに張り出す向き、手なら手のひら、足なら足の裏の向き


@dataclass(frozen=True)
class Bone:
    """組み上がった骨1本。位置と長さは立体の座標."""

    name: str
    parent: int  # 親の番号。無ければ -1
    head: np.ndarray
    tail: np.ndarray
    aim: np.ndarray
    soft: float = 0.0
    reach: tuple[float, float] | None = None
    twist: float = 0.0
    front: np.ndarray | None = None
    half_of: str | None = None  # 半分だけ回る骨なら、もとの骨の名前


@dataclass(frozen=True)
class Skeleton:
    """骨のひとそろい。親が子より先に並ぶ."""

    bones: tuple[Bone, ...]

    @property
    def names(self) -> list[str]:
        return [bone.name for bone in self.bones]

    def record(self) -> dict[str, list]:
        """Blender へ渡す形(stage.py が、これで骨を組む)."""
        return {"names": self.names, "parents": [bone.parent for bone in self.bones],
                "heads": [bone.head.tolist() for bone in self.bones], "tails": [bone.tail.tolist() for bone in self.bones]}

    def index(self, name: str) -> int:
        try:
            return self.names.index(name)
        except ValueError:
            raise ValueError(f"骨 {name} が無い") from None

    def weights(self, points: np.ndarray, names: Sequence[str]) -> np.ndarray:
        """names の骨だけに付いていく割合 (点の数, 骨の数)。一番上の骨から始めて、子の骨の付け根を越えるほど、子へ譲っていく."""
        allowed = sorted(self.index(name) for name in names)
        above = {i: self._above(i, allowed) for i in allowed}
        roots = [i for i in allowed if above[i] < 0]
        if len(roots) != 1:
            raise ValueError(f"付いていく骨 {list(names)} は、1本の骨から枝分かれするように選ぶ")
        share = np.zeros((len(points), len(self.bones)))
        share[:, roots[0]] = 1.0
        for i in allowed:
            kids = [k for k in allowed if above[k] == i]
            if not kids:
                continue
            passed = np.stack([self._passed(k, points) for k in kids], axis=1)
            passed /= np.maximum(passed.sum(axis=1, keepdims=True), 1.0)
            whole = share[:, i].copy()
            share[:, i] = whole * (1.0 - passed.sum(axis=1))
            for kid, part in zip(kids, passed.T):
                half = next((h for h, bone in enumerate(self.bones) if bone.half_of == self.bones[kid].name), None)
                if half is None:
                    share[:, kid] = whole * part
                    continue
                # 親 → 半分だけ回る骨 → 子 の順に移る
                share[:, i] += whole * (np.maximum(1.0 - 2.0 * part, 0.0) - (1.0 - part))
                share[:, half] = whole * (1.0 - np.abs(2.0 * part - 1.0))
                share[:, kid] = whole * np.maximum(2.0 * part - 1.0, 0.0)
        return share

    def _above(self, bone: int, allowed: Sequence[int]) -> int:
        """allowed の中で、一番近い先祖。無ければ -1."""
        up = self.bones[bone].parent
        while up >= 0 and up not in allowed:
            up = self.bones[up].parent
        return up

    def _passed(self, number: int, points: np.ndarray) -> np.ndarray:
        """親の重みのうち、この骨へ譲られる割合."""
        bone = self.bones[number]
        passed = _ease(((points - bone.head) @ bone.aim) / (2.0 * bone.soft) + 0.5)
        if bone.reach is not None:
            near, far = bone.reach
            passed *= 1.0 - _ease((_apart(points, bone.head, bone.tail) - near) / (far - near))
        side = next((sign for sign, name in zip((1.0, -1.0), SIDES) if bone.name.startswith(name)), 0.0)
        if side and not self.bones[bone.parent].name.startswith(SIDES):
            passed *= _ease(points[:, 0] * side / (2.0 * _MIDDLE_MIX) + 0.5)
        return passed


def _ease(share: np.ndarray) -> np.ndarray:
    """0〜1 のあいだを、両端がなめらかな曲線でつなぐ."""
    share = np.clip(share, 0.0, 1.0)
    return share * share * (3.0 - 2.0 * share)


def _apart(points: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """線分 ab からの距離."""
    along = np.clip((points - a) @ (b - a) / ((b - a) @ (b - a)), 0.0, 1.0)
    return np.linalg.norm(points - a - along[:, None] * (b - a), axis=1)


def heading(spot: Spot) -> np.ndarray:
    """画素の組で書いた向き(高さは下が正)→ 立体の向き."""
    return unit(np.array([spot[0], spot[2], -spot[1]], dtype=float))


def other_side(name: str) -> str:
    """反対の側の骨の名前。左右の対でない骨は、そのまま."""
    for mine, other in (SIDES, SIDES[::-1]):
        if name.startswith(mine):
            return other + name.removeprefix(mine)
    return name


def across(spot: Spot | None) -> Spot | None:
    """左右を入れ替えた位置や向き."""
    return None if spot is None else (-spot[0], *spot[1:])


def _mirrored(joint: Joint) -> Joint:
    name = lambda label: None if label is None else other_side(label)
    return replace(joint, parent=name(joint.parent), half=name(joint.half), **{key: across(getattr(joint, key)) for key in ("at", "aim", "tip", "front")})


def build_skeleton(joints: Mapping[str, Joint], view: ThreeView) -> Skeleton:
    """定義から骨を組む。左だけの定義は、右を返して足す."""
    both = dict(joints) | {other_side(name): _mirrored(joint) for name, joint in joints.items() if name.startswith(SIDES[0])}
    names: list[str] = []
    for name, joint in both.items():
        if joint.parent is not None and joint.parent not in names:
            raise ValueError(f"骨 {name} の親 {joint.parent} を、先に書く")
        names += [joint.half, name] if joint.half else [name]
    spot = lambda at: view.line([at])[0]
    bones = []
    for name, joint in both.items():
        head = spot(joint.at)
        tail = spot(joint.tip or next(kid.at for kid in both.values() if kid.parent == name))
        along = unit(tail - head)
        before = unit(head - spot(both[joint.parent].at)) if joint.parent else along
        aim = unit(before + along) if before @ along > _SAME_WAY else along
        reach = tuple(far / view.head for far in joint.reach) if joint.reach else None
        bone = Bone(name, names.index(joint.parent) if joint.parent else -1, head, tail, aim if joint.aim is None else heading(joint.aim), joint.soft / view.head, reach,
                    joint.twist, None if joint.front is None else heading(joint.front))
        if joint.half:
            bones.append(replace(bone, name=joint.half, twist=0.0, half_of=name))
        bones.append(bone)
    return Skeleton(tuple(bones))


def follows(name: str, table: Mapping[str, Sequence[str]]) -> tuple[str, ...]:
    """部品が付いていく骨の名前。table のうち、部品の名前の頭と一番長く合う行を使う."""
    found = max((key for key in table if name.startswith(key)), key=len, default=None)
    if found is None:
        raise ValueError(f"部品 {name} が、どの骨に付いていくかが決まっていない")
    side = SIDES[1] if name.endswith("_R") else SIDES[0]
    return tuple(bone.replace(SIDE_MARK, side) for bone in table[found])


def weighted(part: Part, skeleton: Skeleton, table: Mapping[str, Sequence[str]], solid: Sequence[str]) -> np.ndarray:
    """部品の頂点ごとの、骨に付いていく割合。solid の部品は、曲がらない1つの物として、まん中の割合を全体に使う."""
    names = follows(part.name, table)
    if part.name.startswith(tuple(solid)):
        middle = (part.verts.min(axis=0) + part.verts.max(axis=0)) / 2
        return np.repeat(skeleton.weights(middle[None], names), len(part.verts), axis=0)
    return skeleton.weights(part.verts, names)


def clipped(parts: Sequence[Part], onto: Part) -> list[Part]:
    """onto に留めた部品 parts を、留めた所の onto と同じ付き方にする。parts は、全体で1つの塊として動く."""
    middle = np.concatenate([part.verts for part in parts]).mean(axis=0)
    at = np.linalg.norm(onto.verts - middle, axis=1).argmin()
    whole = lambda row, part: np.repeat(row[at][None], len(part.verts), axis=0)
    return [replace(part, bones=whole(onto.bones, part), weights=whole(onto.weights, part)) for part in parts]


def packed(share: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """骨ごとの割合を、割合の大きい MOST_BONES 本だけの (骨の番号, 割合) にする."""
    bones = np.argsort(-share, axis=1, kind="stable")[:, :MOST_BONES]
    weights = np.take_along_axis(share, bones, axis=1)
    return bones, weights / weights.sum(axis=1, keepdims=True)
