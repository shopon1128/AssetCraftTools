"""部品を、Unity で一度に描く数個のメッシュにまとめる.

部品のままだと、描く命令が部品の数だけ要る。色だけが違う単色の部品は、色を並べた小さな絵(Palette)から色を取らせて、1つの材質で塗る。
輪郭線の面は、本体と同じ頂点を裏返しに使い、押し出すのはシェーダーに任せる(表情や骨の動きに、そのまま付いてくる)。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from anime.outfit import OUTFIT
from anime.parts import SAME_SPOT, Part, vertex_normals

SOLID = "Solid"      # 単色の部品をまとめた材質
OUTLINE = "Outline"  # 輪郭線の材質
_HAIR = ("Hair", "Pin")  # 髪のメッシュに入れる部品(名前の頭)。小指(Pinky)も頭が合うが、体と服は先に材質で分けるので混ざらない
_CELL = 4            # 色の絵の、1色のます目の大きさ(画素)


def material_name(name: str, spec: Mapping) -> str:
    """部品の材質 name(spec はその塗り方)が、Unity でどの材質になるか."""
    return name if "texture" in spec else SOLID


def through_name(name: str) -> str:
    """部品の材質 name のうち、手前の髪に透けて見える分の材質."""
    return f"{name}Through"


class Palette:
    """単色の材質の色を、横に並べた絵. 光の当たる色と、影の色の2枚."""

    def __init__(self, materials: Mapping[str, Mapping]) -> None:
        self._colors = {name: (spec["color"], spec.get("shade", spec["color"])) for name, spec in materials.items() if material_name(name, spec) == SOLID}

    def uv(self, material: str) -> tuple[float, float]:
        return (list(self._colors).index(material) + 0.5) / len(self._colors), 0.5

    def save(self, lit: Path, shade: Path) -> None:
        for column, path in enumerate((lit, shade)):
            row = np.array([list(bytes.fromhex(colors[column][1:])) for colors in self._colors.values()], dtype=np.uint8)
            Image.fromarray(np.repeat(np.repeat(row[None], _CELL, axis=0), _CELL, axis=1)).save(path)


@dataclass(frozen=True)
class Mesh:
    """1つにまとめた部品. 頂点ごとの値は、どれも同じ並び."""

    name: str
    verts: np.ndarray
    normals: np.ndarray
    hull: np.ndarray     # 輪郭線の面を押し出す向き。長さは、線の太さを 1 としたときの、押し出す量
    shade: np.ndarray
    uvs: np.ndarray
    bones: np.ndarray
    weights: np.ndarray
    faces: dict[str, np.ndarray]                      # {Unity での材質の名前: 面}
    shapes: dict[str, tuple[np.ndarray, np.ndarray]]  # {形の名前: (動く頂点の番号, 動く量)}


def merged(parts: Sequence[Part], materials: Mapping[str, Mapping], palette: Palette) -> list[Mesh]:
    """顔・髪・服に分けて、まとめる."""
    groups: dict[str, list[Part]] = {}
    for part in parts:
        name = "Outfit" if part.material == OUTFIT else "Hair" if part.name.startswith(_HAIR) else "Head"
        groups.setdefault(name, []).append(part)
    return [_joined(name, group, materials, palette) for name, group in groups.items()]


def _joined(name: str, parts: Sequence[Part], materials: Mapping[str, Mapping], palette: Palette) -> Mesh:
    faces: dict[str, list[np.ndarray]] = {}
    shapes: dict[str, list[tuple[np.ndarray, np.ndarray]]] = {}
    start = 0
    for part in parts:
        spec = materials[part.material]
        faces.setdefault(material_name(part.material, spec), []).append(part.faces + start)
        if "through" in spec:
            faces.setdefault(through_name(part.material), []).append(part.faces + start)
        if part.outline:
            faces.setdefault(OUTLINE, []).append(part.outline_faces() + start)
        for shape, moves in part.shapes.items():
            moving = np.nonzero(np.abs(moves).max(axis=1) > SAME_SPOT)[0]
            if len(moving):
                shapes.setdefault(shape, []).append((moving + start, moves[moving]))
        start += len(part.verts)
    every = lambda value: np.concatenate([value(part) for part in parts])
    return Mesh(
        name,
        verts=every(lambda part: part.verts),
        normals=every(lambda part: vertex_normals(part.verts, part.faces) if part.normals is None else part.normals),
        hull=every(Part.outline_hull),
        shade=every(lambda part: np.zeros(len(part.verts)) if part.shade is None else part.shade),
        uvs=every(lambda part: _uvs(part, materials[part.material], palette)),
        bones=every(lambda part: part.bones),
        weights=every(lambda part: part.weights),
        faces={material: np.concatenate(found) for material, found in faces.items()},
        shapes={shape: tuple(np.concatenate(column) for column in zip(*found)) for shape, found in shapes.items()},
    )


def _uvs(part: Part, spec: Mapping, palette: Palette) -> np.ndarray:
    return np.tile(palette.uv(part.material), (len(part.verts), 1)) if material_name(part.material, spec) == SOLID else part.uvs
