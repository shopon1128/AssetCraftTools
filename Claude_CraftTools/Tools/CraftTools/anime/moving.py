"""繰り返す動き(歩きなど)。鍵のポーズをなめらかにつないで揺れも解き、確認の画面で再生するシートにする."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import ceil
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.interpolate import CubicSpline

from anime import compare
from anime.expression import Expression
from anime.parts import Part, skinned
from anime.pose import Pose, Reach, Stance, moves, taken
from anime.rig import Skeleton
from anime.sway import STEP, Block, Sway
from anime.threeview import Spot, ThreeView
from anime.web import Rig
from common.motion_list import Motion, write_motions

FPS = 24       # 1秒のコマの数
_WARM = 6.0    # 描く前に回しておく時間(秒)。揺れは、しばらく回さないと、周期にそろわず、つなぎ目で飛ぶ
_COLUMNS = 8   # シートの1段に並べるコマの数


@dataclass(frozen=True)
class Clip:
    """繰り返す動き1つ."""

    keys: Sequence[Pose]                      # 1周を等分した時刻のポーズ。最後の次は、最初へ戻る
    seconds: float                            # 1周の時間
    looks: Mapping[str, tuple[float, float]]  # {見る向きの名前: (カメラの回り込み, 見下ろす角度)}(度)
    face: str = "Neutral"                     # 表情の表の名前
    wind: Spot = (0.0, 0.0, 0.0)              # 布を押す風(sway.py の Sway)。進む向きの逆から受ける風も、ここに書く


def _between(keys: Sequence[Pose]) -> Callable[[float], Pose]:
    """1周の中の時刻(0〜1)から、そのときのポーズを求める関数."""
    limbs = keys[0].reach
    if any(set(key.reach) != set(limbs) for key in keys):
        raise ValueError(f"{keys[0].label}: 手足の置き場所は、どの鍵にも同じ手足({sorted(limbs)})を書く")
    times = np.linspace(0.0, 1.0, len(keys) + 1)
    through = lambda spots: CubicSpline(times, np.array([*spots, spots[0]], dtype=float), bc_type="periodic")
    shift = through([key.shift for key in keys])
    turns = {name: through([key.turns.get(name, (0.0, 0.0, 0.0)) for key in keys]) for name in {name: None for key in keys for name in key.turns}}
    reach = {name: {part: through([getattr(key.reach[name], part) for key in keys]) for part, spot in vars(limb).items() if spot is not None} for name, limb in limbs.items()}
    return lambda at: Pose(keys[0].label, {name: tuple(curve(at)) for name, curve in turns.items()},
                           {name: Reach(**{part: tuple(curve(at)) for part, curve in curves.items()}) for name, curves in reach.items()}, tuple(shift(at)))


def cycled(clip: Clip, skeleton: Skeleton, view: ThreeView, count: int) -> list[Stance]:
    """1周を count 個に等分した時刻の、体の姿勢."""
    pose = _between(clip.keys)
    return [taken(skeleton, pose(step / count), view) for step in range(count)]


def played(clip: Clip, rig: Rig, blocks: Sequence[Block], view: ThreeView, floor: float) -> np.ndarray:
    """1周の、コマごとの骨の動き (コマの数, 骨の数, 4, 4)."""
    frames, every = round(clip.seconds * FPS), round(1.0 / (FPS * STEP))
    stances, sway = cycled(clip, rig.body, view, frames * every), Sway(rig, blocks, view, floor, clip.wind)
    cycle = [moves(rig.body, stance) for stance in stances]
    sway.go(stances[0])
    for body in cycle * ceil(_WARM / clip.seconds):
        sway.step(body)
    found = []
    for step, body in enumerate(cycle):
        sway.step(body)
        if step % every == 0:
            found.append(sway.moves(body))
    return np.stack(found)


def cameras(name: str, clip: Clip, frames: np.ndarray, parts: Sequence[Part], faces: Mapping[str, Expression], folder: Path, scale: float) -> list[dict]:
    """見る向きごとに、コマを時間の順に描くカメラ。枠は、全部のコマが収まる同じ大きさ。frames は played の結果。scale は、頭の高さを何画素で描くか."""
    points = np.concatenate([skinned(part.verts, part.bones, part.weights, now) for now in frames for part in parts])
    views = compare.evened([compare.framed(name, points, yaw, pitch, folder, scale) for yaw, pitch in clip.looks.values()])
    return [view | {"path": str(folder / f"render_{name}_{row}_{number:03d}.png"), "stance": number} | faces[clip.face].record()
            for row, view in enumerate(views) for number in range(len(frames))]


def laid(name: str, clip: Clip, renders: Sequence[Path], out: Path, known: set[str]) -> None:
    """コマを1枚のシートに並べ、確認の画面の「動き」に載せる。renders は cameras と同じ並び、known は定義にある動きの名前の全部."""
    drawn = [compare.on_paper(render) for render in renders]
    frames, (width, height) = len(drawn) // len(clip.looks), drawn[0].size
    motion = Motion(name, out.name, width, height, frames, len(clip.looks), min(_COLUMNS, frames), FPS, loop=True, row_names=tuple(clip.looks), pixel_art=False)
    sheet = Image.new("RGB", motion.sheet_size)
    for number, image in enumerate(drawn):
        sheet.paste(image, motion.box(*divmod(number, frames))[:2])
    sheet.save(out)
    write_motions(out.parent, [motion], known)
