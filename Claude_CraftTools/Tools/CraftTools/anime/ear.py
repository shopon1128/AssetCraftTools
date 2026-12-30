"""耳。側面図でなぞった輪郭の浅い皿を頭の横に付け、内側の線を皿の表に載せる."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import LinearNDInterpolator

from anime.curves import Point, fill, smooth, smooth_loop
from anime.head import FaceSurface
from anime.parts import Part, drop_degenerate, grid_faces, unit, vertex_normals, weld
from anime.uvmap import skin_uv


@dataclass(frozen=True)
class Ear:
    """横から見た形(前後, 高さ)と、頭への付き方."""

    outline: Sequence[Point]
    lines: Sequence[tuple[str, Sequence[Point]]]  # 内側の線の (材質, 閉じた多角形)
    flare: float           # 後ろの縁が、頭の表面から外へ開く量
    tuck: float = 0.0      # 前の縁を、頭の表面より内側へ沈める量(耳の前にかかる髪を突き抜けないようにする)
    tint: float = 0.35     # くぼみの影の濃さ
    rim: float = 0.014     # ふちの盛り上がり
    bowl: float = 0.012    # 真ん中のくぼみ


_SPACING, _RINGS = 0.010, 10
_THICK = 0.018       # 縁の裏側の厚み
_TUCK_TO = 0.27      # 前の縁を沈める範囲(耳の前後の幅に対する割合)
_LINE_DETAIL = 0.004
_LINE_FLOAT = 0.002  # 内側の線を、皿の表から浮かせる量


def build_ear(ear: Ear, face: FaceSurface, side: float) -> list[Part]:
    """side は、キャラクターの左の耳が 1、右の耳が -1."""
    tag, flip = ("L", 1.0) if side > 0 else ("R", -1.0)
    loop = smooth_loop(ear.outline, _SPACING)
    center = loop.mean(axis=0)
    front_edge, back_edge = loop[:, 0].min(), loop[:, 0].max()
    ratio = np.linspace(1.0, 0.0, _RINGS)[:, None]  # 縁 1 〜 真ん中 0
    plane = center + (loop - center)[None] * ratio[..., None]
    back = (plane[..., 0] - front_edge) / (back_edge - front_edge)  # 前の縁 0 〜 後ろの縁 1
    base = face.side_x(plane[..., 0], plane[..., 1]) + ear.flare * back - ear.tuck * (1.0 - smooth(back / _TUCK_TO))
    # ふちの盛り上がりは、裏の面と閉じるように、縁でちょうど 0 にする
    outer = base + ear.rim * np.exp(-(((ratio - 0.84) / 0.14) ** 2)) * smooth((1.0 - ratio) / 0.12) - ear.bowl * (1.0 - smooth((ratio - 0.35) / 0.4))
    inner = base - _THICK * np.sqrt(1.0 - ratio ** 2)
    count = len(loop)
    solid = lambda x: np.concatenate([x[..., None], plane], axis=2).reshape(-1, 3)
    quads = grid_faces(_RINGS, count, wrap=True)
    verts = np.concatenate([solid(outer), solid(inner)])
    faces = np.concatenate([quads, quads[:, ::-1] + len(verts) // 2])
    shade = np.concatenate([np.repeat(smooth((0.74 - ratio[:, 0]) / 0.16), count), np.zeros(_RINGS * count)]) * ear.tint
    verts, faces, first = weld(verts, faces)
    faces = _outward(verts, drop_degenerate(verts, faces))
    # 縁を押し出す向きは、皿の面の中の外向き。面の向きから決めると、薄い縁で表と裏の向きが打ち消し合って乱れる
    away = np.concatenate([np.zeros((count * _RINGS, 1)), (plane - center).reshape(-1, 2)], axis=1)
    away = unit(np.concatenate([away + [0.004, 0.0, 0.0], away - [0.004, 0.0, 0.0]]))[first]

    surface = LinearNDInterpolator(plane[:-1].reshape(-1, 2), outer[:-1].reshape(-1))
    parts = [_side(Part(f"Ear_{tag}", "Skin", verts, faces, normals=vertex_normals(verts, faces), shade=shade[first], hull=away), flip)]
    for i, (material, polygon) in enumerate(ear.lines):
        points, triangles = fill(np.asarray(polygon, dtype=float), _LINE_DETAIL)
        x = surface(points) + _LINE_FLOAT
        if np.isnan(x).any():
            raise ValueError(f"耳の内側の線 {i} が、耳の輪郭からはみ出している")
        parts.append(_side(Part(f"EarLine{i}_{tag}", material, np.concatenate([x[:, None], points], axis=1), triangles, outline=False), flip))
    return parts


def _outward(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    a, b, c = (verts[faces[:, i]] for i in range(3))
    return faces[:, ::-1] if np.einsum("ij,ij->", np.cross(a, b), c) < 0 else faces


def _side(part: Part, flip: float) -> Part:
    """左の耳の部品を、flip が -1 なら右の耳にする."""
    mirror = np.array([flip, 1.0, 1.0])
    part.verts = part.verts * mirror
    part.normals = None if part.normals is None else part.normals * mirror
    part.hull = None if part.hull is None else part.hull * mirror
    part.faces = part.faces if flip > 0 else part.faces[:, ::-1]
    part.uvs = skin_uv(part.verts)
    return part
