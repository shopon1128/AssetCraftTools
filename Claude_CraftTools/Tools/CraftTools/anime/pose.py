"""ポーズ。骨ごとの回転と、手足の置き場所から、骨の動きを求める.

骨の動きは、素立ちの位置を動いた後の位置へ移す 4×4 の行列で持つ(素立ちではどの骨も単位行列)。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from anime.parts import unit
from anime.rig import SIDES, Skeleton, across, heading, other_side
from anime.threeview import Spot, ThreeView

Turn = tuple[float, float, float]  # 度。(前へ倒す, 左へ倒す, 左へ向ける)。上を向いた骨・前を向いた骨にとっての向きで、この順に回す

_FULL_STRETCH = 0.9999  # 腕や脚を伸ばしきったとみなす、長さの割合(ちょうど 1 だと、ひじの向きが決まらない)
_MISS = 0.02            # 手足が、置き場所からこれ以上離れていたら、定義の誤りとして止める(頭の高さに対する比)
# T の字の姿勢で、骨と、骨の表(Joint の front)を向ける向き。{左右を除いた骨の名前の頭: (表の向きを書いてある骨, 骨の向き, 表の向き)}。左の骨で書く
_T_WAYS = {
    **dict.fromkeys(("UpperArm", "LowerArm"), ("LowerArm", (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))),
    **dict.fromkeys(("Hand", "Index", "Middle", "Ring", "Little"), ("Hand", (1.0, 0.0, 0.0), (0.0, 0.0, -1.0))),
    "Thumb": ("Hand", (1.0, -1.0, 0.0), (0.0, 0.0, -1.0)),
    **dict.fromkeys(("UpperLeg", "LowerLeg"), ("LowerLeg", (0.0, 0.0, -1.0), (0.0, -1.0, 0.0))),
}


@dataclass(frozen=True)
class Reach:
    """手首・足首の置き場所. 位置は三面図の画素の組。向きも同じ並び(横は左が正、高さは下が正、前後は後ろが正)で書く."""

    at: Spot
    bend: Spot                 # ひじ・ひざを張り出す向き
    face: Spot | None = None   # 手のひら・足の裏を向ける向き。省くと、腕・すねの続きのまま
    ahead: Spot | None = None  # 手・足の先を向ける向き


@dataclass(frozen=True)
class Pose:
    """ポーズ1つ. 書いていない骨は、親と一緒に動くだけで曲がらない."""

    label: str
    turns: Mapping[str, Turn] = field(default_factory=dict)
    reach: Mapping[str, Reach] = field(default_factory=dict)  # {手・足の骨の名前: 置き場所}
    shift: Spot = (0.0, 0.0, 0.0)                             # 腰を動かす量(画素)


def mirrored(pose: Pose) -> Pose:
    """左右を入れ替えたポーズ."""
    turns = {other_side(name): (bow, -lean, -face) for name, (bow, lean, face) in pose.turns.items()}
    reach = {other_side(name): Reach(**{part: across(spot) for part, spot in vars(limb).items()}) for name, limb in pose.reach.items()}
    return Pose(pose.label, turns, reach, across(pose.shift))


@dataclass(frozen=True)
class Stance:
    """骨ごとの、親に対する回転と、一番上の骨の移動. ポーズのあいだをつなぐときは、この形で混ぜる."""

    turns: np.ndarray  # (骨の数, 3, 3)
    shift: np.ndarray  # (3,)

    def toward(self, other: Stance, share: float) -> Stance:
        """自分から other へ、share(0〜1)だけ近づけた姿勢."""
        turns = [Slerp((0.0, 1.0), Rotation.from_matrix(np.stack(pair)))(share).as_matrix() for pair in zip(self.turns, other.turns)]
        return Stance(np.stack(turns), self.shift + (other.shift - self.shift) * share)


def at_rest(skeleton: Skeleton) -> Stance:
    return Stance(np.repeat(np.eye(3)[None], len(skeleton.bones), axis=0), np.zeros(3))


def t_pose(skeleton: Skeleton) -> Stance:
    """腕を真横へ、脚を真下へ伸ばし、手のひらを下へ向けた姿勢. Unity の Humanoid は、骨の動きを、この姿勢からのずれで覚える."""
    whole = at_rest(skeleton).turns  # 骨ごとの、体全体から見た回転。表に無い骨(背骨・肩・足)は、素立ちの向きのまま
    for i, bone in enumerate(skeleton.bones):
        side = next((side for side in SIDES if bone.name.startswith(side)), "")
        way = next((way for name, way in _T_WAYS.items() if bone.name.removeprefix(side).startswith(name)), None)
        if way is not None:
            owner, along, front = way
            mirror = np.array([-1.0 if side == SIDES[1] else 1.0, 1.0, 1.0])
            whole[i] = _frame(along * mirror, front * mirror) @ _frame(bone.tail - bone.head, skeleton.bones[skeleton.index(side + owner)].front).T
        elif bone.half_of:
            whole[i] = whole[bone.parent]
    return Stance(np.stack([turn if bone.parent < 0 else whole[bone.parent].T @ turn for bone, turn in zip(skeleton.bones, whole)]), np.zeros(3))


def moves(skeleton: Skeleton, stance: Stance) -> np.ndarray:
    """姿勢 → 骨の動き (骨の数, 4, 4)."""
    out = np.empty((len(skeleton.bones), 4, 4))
    for i, bone in enumerate(skeleton.bones):
        own = np.eye(4)
        own[:3, :3], own[:3, 3] = stance.turns[i], bone.head - stance.turns[i] @ bone.head
        if bone.parent < 0:
            own[:3, 3] += stance.shift
            out[i] = own
        else:
            out[i] = out[bone.parent] @ own
    return out


def taken(skeleton: Skeleton, pose: Pose, view: ThreeView) -> Stance:
    """ポーズを取った姿勢."""
    turns = at_rest(skeleton).turns
    for name, turn in pose.turns.items():
        turns[skeleton.index(name)] = Rotation.from_euler("xyz", turn, degrees=True).as_matrix()
    shift = view.line([(pose.shift[0], view.front.chin + pose.shift[1], view.side.center + pose.shift[2])])[0]
    for name, reach in pose.reach.items():
        _stretch(skeleton, turns, shift, name, reach, view, pose)
    for i, bone in enumerate(skeleton.bones):
        if bone.twist:
            kid = next(k for k, other in enumerate(skeleton.bones) if other.parent == i)
            along = unit(bone.tail - bone.head)
            angle = _twist(turns[kid], along) * bone.twist
            turns[i], turns[kid] = turns[i] @ _around(along, angle), _around(along, -angle) @ turns[kid]
    for i, bone in enumerate(skeleton.bones):
        if bone.half_of:
            turns[i] = Rotation.from_rotvec(Rotation.from_matrix(turns[skeleton.index(bone.half_of)]).as_rotvec() / 2).as_matrix()
    return Stance(turns, shift)


def _stretch(skeleton: Skeleton, turns: np.ndarray, shift: np.ndarray, name: str, reach: Reach, view: ThreeView, pose: Pose) -> None:
    """手首・足首が置き場所に来るように、腕・脚の骨の回転 turns を書き換える."""
    end = skeleton.index(name)
    middle = skeleton.bones[end].parent
    start = skeleton.bones[middle].parent
    chain = [skeleton.bones[number] for number in (start, middle, end)]
    written = [bone.name for bone in chain[:2] if bone.name in pose.turns]
    if written:
        raise ValueError(f"{pose.label}: {written} は {name} の置き場所から決まるので、回転を書かない")
    above = moves(skeleton, Stance(turns, shift))[chain[0].parent]
    begin, elbow, wrist = (bone.head for bone in chain)
    root, goal = above[:3, :3] @ begin + above[:3, 3], view.line([reach.at])[0]
    a, b, far = np.linalg.norm(elbow - begin), np.linalg.norm(wrist - elbow), np.linalg.norm(goal - root)
    if not abs(a - b) - _MISS < far < a + b + _MISS:
        raise ValueError(f"{pose.label}: {name} が置き場所に届かない(付け根から {far * view.head:.0f} 画素。届くのは {abs(a - b) * view.head:.0f}〜{(a + b) * view.head:.0f})")
    far = min(far, (a + b) * _FULL_STRETCH)
    line, bend = unit(goal - root), heading(reach.bend)
    out = unit(bend - (bend @ line) * line)
    down = (a * a - b * b + far * far) / (2.0 * far)
    corner = line * down + out * np.sqrt(max(a * a - down * down, 0.0))
    # 曲がる軸(ひじ・ひざの蝶番)も一緒に合わせる。腕の向きだけを合わせると、ひじがねじれる
    before, after = np.cross(wrist - begin, chain[1].front), np.cross(line, out)
    upper = _frame(corner, after) @ _frame(elbow - begin, before).T
    lower = _frame(line * far - corner, after) @ _frame(wrist - elbow, before).T
    turns[start], turns[middle] = above[:3, :3].T @ upper, upper.T @ lower
    if reach.face is not None:
        turns[end] = lower.T @ _frame(heading(reach.face), heading(reach.ahead)) @ _frame(chain[2].front, chain[2].tail - wrist).T


def _frame(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """1つ目の軸を first に合わせ、2つ目の軸をできるだけ second に近づけた、座標の軸."""
    a = unit(first)
    b = unit(second - (second @ a) * a)
    return np.stack([a, b, np.cross(a, b)], axis=1)


def _twist(turn: np.ndarray, axis: np.ndarray) -> float:
    """回転のうち、axis のまわりのひねりの角度(ラジアン。-π〜π)."""
    x, y, z, w = Rotation.from_matrix(turn).as_quat()
    angle = 2.0 * np.arctan2(np.array([x, y, z]) @ axis, w)
    return float((angle + np.pi) % (2.0 * np.pi) - np.pi)


def _around(axis: np.ndarray, angle: float) -> np.ndarray:
    return Rotation.from_rotvec(axis * angle).as_matrix()
