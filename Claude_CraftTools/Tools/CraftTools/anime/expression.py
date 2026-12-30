"""表情。目・眉・口の形(シェイプキー)をどの強さで重ねるかの表と、一覧の絵のカメラ."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from anime import compare
from anime.parts import Part
from anime.sheet import SheetView

_FOLDED = 0.01  # 隠した部品を縮める割合


@dataclass(frozen=True)
class Expression:
    """1つの表情。強さは 0〜1 で、0.5 なら半分だけ表に出る."""

    label: str                                               # 一覧に書く名前
    shapes: Mapping[str, float] = field(default_factory=dict)  # {形の名前: 強さ}
    blush: float = 0.0                                       # 頬の赤みを足す強さ

    def record(self) -> dict:
        """Blender へ渡す形。絵1枚の指定(カメラ)に足すと、stage.py がこの表情で描く."""
        return {"shapes": dict(self.shapes), "blush": self.blush}


def folded(part: Part, shape: str) -> Part:
    """形 shape の強さを上げたときだけ広がって見える部品(汗など)。ふだんは1点の近くまで縮めておく."""
    center = part.verts.mean(axis=0)
    small = center + (part.verts - center) * _FOLDED
    return replace(part, verts=small, shapes={shape: part.verts - small})


def check(parts: Sequence[Part], expressions: Mapping[str, Expression]) -> None:
    """表情の表にある形が、部品に実際にあるかを確かめる(綴り違いは、何も動かないだけで気づきにくい)."""
    known = {name for part in parts for name in part.shapes}
    unknown = {f"{key}: {name}" for key, expression in expressions.items() for name in expression.shapes if name not in known}
    if unknown:
        raise ValueError(f"表情の形が、どの部品にも無い: {sorted(unknown)}。あるのは {sorted(known)}")


def views(expressions: Mapping[str, Expression], view: SheetView, folder: Path, zoom: int) -> list[dict]:
    """1つの向きから、表情を1つずつ描くカメラ."""
    return [compare.camera(f"face_{key}_{view.yaw:g}", view, folder, zoom) | expression.record() for key, expression in expressions.items()]
