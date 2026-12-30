"""ポーズの絵。揺れがおさまった姿勢を求め、手本の絵と並べて1枚にする."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from anime import compare
from anime.expression import Expression
from anime.parts import Part, skinned
from anime.pose import Pose, taken
from anime.sheet import Box
from anime.sway import Block, Hold, Sway
from anime.threeview import Spot, ThreeView
from anime.web import Rig


@dataclass(frozen=True)
class Shot:
    """ポーズの絵1枚. ポーズと、それをどう見せるか."""

    pose: Pose
    yaw: float                    # カメラの回り込み(度。正面 0・キャラクターの左 90)
    like: tuple[str, Box] | None = None  # 手本の絵(プロジェクトの一番上からの場所か、絶対パス)と、その中の範囲。手本が無ければ、描いた絵だけを並べる
    pitch: float = 0.0            # 見下ろす角度(度)
    face: str = "Neutral"         # 表情の表の名前
    wind: Spot = (0.0, 0.0, 0.0)  # 布を押す風(sway.py の Sway)
    holds: Sequence[Hold] = ()    # 手や脚で押さえておく布


def stances(shots: Mapping[str, Shot], rig: Rig, blocks: Sequence[Block], view: ThreeView, floor: float) -> np.ndarray:
    """ポーズごとの、揺れがおさまったときの骨の動き (ポーズの数, 骨の数, 4, 4)."""
    return np.stack([Sway(rig, blocks, view, floor, shot.wind, shot.holds).settled(taken(rig.body, shot.pose, view)) for shot in shots.values()])


def cameras(shots: Mapping[str, Shot], moves: np.ndarray, parts: Sequence[Part], faces: Mapping[str, Expression], folder: Path, scale: float) -> list[dict]:
    """ポーズを1つずつ、全身が収まる枠で描くカメラ。moves は stances の結果。scale は、頭の高さを何画素で描くか."""
    views = []
    for number, (name, shot) in enumerate(shots.items()):
        points = np.concatenate([skinned(part.verts, part.bones, part.weights, moves[number]) for part in parts])
        views.append(compare.framed(f"pose_{name}", points, shot.yaw, shot.pitch, folder, scale) | {"stance": number} | faces[shot.face].record())
    return views


def beside(shots: Mapping[str, Shot], renders: Sequence[Path], root: Path, out: Path) -> None:
    """手本の絵を上に、描いた絵を下に並べて1枚にする。renders は shots と同じ並び."""
    likes = [None if shot.like is None else Image.open(root / shot.like[0]).convert("RGB").crop(shot.like[1]) for shot in shots.values()]
    compare.paired([(name, shot.pose.label, like, render) for (name, shot), like, render in zip(shots.items(), likes, renders, strict=True)], out)
