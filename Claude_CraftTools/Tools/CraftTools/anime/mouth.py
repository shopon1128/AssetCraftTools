"""口とあご。閉じた口は左右2本の線、開いた口は 中・舌・歯・ふち の4枚を重ねる.

開いた口の部品は、閉じているあいだは口の線の上へ潰れていて見えない。形の強さを上げると、その線から上下へ開く。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from anime.curves import Point, Stroke, resample, smooth, stroke
from anime.decal import decal
from anime.head import FaceSurface
from anime.parts import Part, grid_faces
from anime.sheet import SheetView

_COLUMNS, _ROWS = 33, 7  # 開いた口の、横と縦の点の数
# 口の線の上へ潰した部品に残す厚みの半分(画素)。0 にすると、同じ位置の頂点を1つにまとめる取り込み側の処理で、形が開かなくなる
_SEAM = 0.1
_LINE_LIFT = -0.003      # 閉じた口の線を、顔の面から手前へ浮かせる量
_PANES = {"MouthIn": ("MouthIn", -0.0030), "MouthTongue": ("MouthTongue", -0.0035), "MouthTeeth": ("MouthTeeth", -0.0035),
          "MouthLip": ("MouthLine", -0.0042)}  # {部品: (材質, 浮かせる量)}
_JAW_FROM, _JAW_FULL = 0.125, 0.015    # 口を開けたとき、肌がこの高さから下がり始め、この高さより下は全部があごと一緒に下がる
_JAW_KEEP, _JAW_AHEAD = -0.05, -0.25   # 首と耳の側(この前後位置より後ろ)は動かさず、この位置より前は全部動く


@dataclass(frozen=True)
class ClosedMouth:
    """閉じた口の、左右2本の線(絵の左から). 座標は正面図でなぞった画素."""

    lines: tuple[Stroke, Stroke]
    jaw: float = 0.0  # あごの先が下がる量(頭の高さに対する比)

    @property
    def path(self) -> np.ndarray:
        """2本をつないだ、口角から口角までの線."""
        return resample(np.array([point for points, _ in self.lines for point in points], dtype=float), _COLUMNS)


@dataclass(frozen=True)
class OpenMouth:
    """開いた口。(口の中央からの横, 正面図の高さの画素) の点で、左半分だけを中央から口角へ書く(右は鏡写し)."""

    upper: Stroke                 # 上の縁。最初の点は中央(横 0)、最後の点は口角
    lower: Stroke                 # 下の縁。同じ並び
    teeth: Sequence[Point] = ()   # 歯の下の縁。省くと歯は見えない
    tongue: Sequence[Point] = ()  # 舌の上の縁。省くと舌は見えない
    jaw: float = 0.0              # あごの先が下がる量


MouthShape = ClosedMouth | OpenMouth


@dataclass(frozen=True)
class MouthTrace:
    view: SheetView
    center: float        # 口の中央の横の画素
    closed: ClosedMouth  # ふだんの口


def jaw_share(points: np.ndarray) -> np.ndarray:
    """顔の点が、あごの先と一緒に動く割合."""
    return smooth((_JAW_FROM - points[:, 2]) / (_JAW_FROM - _JAW_FULL)) * smooth((_JAW_KEEP - points[:, 1]) / (_JAW_KEEP - _JAW_AHEAD))


def jaw_skin(head: Part, shapes: Mapping[str, MouthShape]) -> dict[str, np.ndarray]:
    """口を開けたときの、あごの肌の動き."""
    share = jaw_share(head.verts)
    return {name: share[:, None] * [0.0, 0.0, -shape.jaw] for name, shape in shapes.items() if shape.jaw}


def _on_dropped(face: FaceSurface, plane: np.ndarray, drop: float, offset: float) -> np.ndarray:
    """あごが下がった顔の上へ、平面の点を置く。肌は下がるときに前後の位置を変えないので、下がる前の高さの所の面を拾う."""
    source = plane.copy()
    for _ in range(8):  # 「source から下がった先が plane」になる高さを、繰り返しで求める
        source[:, 1] = plane[:, 1] + drop * jaw_share(face.lift(source))
    return np.stack([plane[:, 0], face.lift(source)[:, 1] + offset, plane[:, 1]], axis=1)


def _edge(line: Stroke) -> tuple[np.ndarray, np.ndarray]:
    """左半分の縁 → 口角から口角までの (点, 線の太さ)."""
    half, widths = np.asarray(line[0], dtype=float), np.asarray(line[1], dtype=float)
    if half[0, 0] != 0.0:
        raise ValueError(f"開いた口の縁は、中央(横 0)から書く: {half[0]}")
    full = np.concatenate([half[:0:-1] * [-1.0, 1.0], half])
    length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(full, axis=0), axis=1))])
    return resample(full, _COLUMNS), np.interp(np.linspace(0.0, length[-1], _COLUMNS), length, np.concatenate([widths[:0:-1], widths]))


def _panes(top: np.ndarray, bottom: np.ndarray, widths: tuple[np.ndarray, np.ndarray], teeth: np.ndarray, tongue: np.ndarray) -> dict[str, np.ndarray]:
    """4枚の部品の点。teeth は上の縁から歯の下の縁まで、tongue は舌の上の縁までの割合(縦の列ごと)."""
    down = np.linspace(0.0, 1.0, _ROWS)[:, None]
    between = lambda start, end: (top + (bottom - top) * (start + (end - start) * down)[..., None]).reshape(-1, 2)
    whole = np.zeros(_COLUMNS), np.ones(_COLUMNS)
    ring, width = np.concatenate([top, bottom[-2:0:-1]]), np.concatenate([widths[0], widths[1][-2:0:-1]])
    along = np.roll(ring, -1, axis=0) - np.roll(ring, 1, axis=0)
    out = np.stack([along[:, 1], -along[:, 0]], axis=1) / np.linalg.norm(along, axis=1, keepdims=True) * width[:, None] / 2
    return {"MouthIn": between(*whole), "MouthTongue": between(tongue, whole[1]), "MouthTeeth": between(whole[0], teeth),
            "MouthLip": np.concatenate([ring + out, ring - out])}


def _shares(edge: Sequence[Point], top: np.ndarray, bottom: np.ndarray, missing: float) -> np.ndarray:
    """縦の列ごとに、線 edge が上下の縁のあいだのどこを通るか(上 0 〜 下 1)."""
    if not edge:
        return np.full(_COLUMNS, missing)
    tall = bottom[:, 1] - top[:, 1]
    height = np.interp(np.abs(top[:, 0]), *np.array(edge, dtype=float).T)
    return np.clip(np.divide(height - top[:, 1], tall, out=np.full(_COLUMNS, missing), where=tall > _SEAM), 0.0, 1.0)


def _layout(shape: MouthShape, center: float) -> dict[str, np.ndarray]:
    """形 → 4枚の部品の点(正面図の画素)."""
    if isinstance(shape, ClosedMouth):
        path, thin = shape.path, np.full(_COLUMNS, _SEAM)
        return _panes(path - [0.0, _SEAM], path + [0.0, _SEAM], (thin, thin), np.full(_COLUMNS, 0.5), np.full(_COLUMNS, 0.5))
    (top, over), (bottom, under) = _edge(shape.upper), _edge(shape.lower)
    panes = _panes(top, bottom, (over, under), _shares(shape.teeth, top, bottom, 0.0), _shares(shape.tongue, top, bottom, 1.0))
    return {name: points + [center, 0.0] for name, points in panes.items()}


def _lines(shape: MouthShape, center: float) -> list[np.ndarray]:
    """形 → 閉じた口の2本の線の多角形。口が開いたら、上の縁の上で細くなって消える."""
    if isinstance(shape, ClosedMouth):
        return [stroke(*line) for line in shape.lines]
    top, middle = _edge(shape.upper)[0] + [center, 0.0], _COLUMNS // 2
    return [stroke(top[[start, (start + end) // 2, end]], [_SEAM] * 3) for start, end in ((0, middle - 1), (middle + 1, _COLUMNS - 1))]


def build_mouth(trace: MouthTrace, face: FaceSurface, shapes: Mapping[str, MouthShape]) -> list[Part]:
    """口の部品。shapes は、表情で使う {形の名前: 口の形}."""
    outline = lambda shape: [trace.view.plane(polygon) for polygon in _lines(shape, trace.center)]
    parts = [decal(face, "Mouth", "LineSoft", outline(trace.closed), _LINE_LIFT, {name: outline(shape) for name, shape in shapes.items()})]
    layouts = {name: _layout(shape, trace.center) for name, shape in shapes.items()}
    for name, points in _layout(trace.closed, trace.center).items():
        material, offset = _PANES[name]
        verts = _on_dropped(face, trace.view.plane(points), 0.0, offset)
        faces = grid_faces(2, len(points) // 2, wrap=True) if name == "MouthLip" else grid_faces(_ROWS, _COLUMNS)
        moves = {key: _on_dropped(face, trace.view.plane(layouts[key][name]), shape.jaw, offset) - verts for key, shape in shapes.items()}
        parts.append(Part(name, material, verts, faces, normals=face.shading_normals(verts), outline=False, shapes=moves))
    return parts
