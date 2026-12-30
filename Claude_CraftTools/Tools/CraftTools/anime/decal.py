"""顔の面に貼る線や絵の部品(まつ毛・眉・口など)。平面の多角形を三角形で埋めて、顔の面のすぐ手前へ持ち上げる.

表情の形は、元の多角形と同じ並び・同じ点の数の、動いた先の多角形で渡す。頂点の数と面は変わらないので、シェイプキーにできる。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from anime.curves import fill
from anime.head import FaceSurface
from anime.parts import Part

DETAIL = 0.005  # 線の部品の細かさ
_ON_EDGE = 1.0e-7  # 多角形の辺までの近さがこれ以下の点は、辺の上にあるとみなす(辺の長さに対する比)


def carry(points: np.ndarray, base: np.ndarray, target: np.ndarray) -> np.ndarray:
    """多角形 base の中と縁の点を、頂点どうしの対応に合わせて、多角形 target の上へ写す(平均値座標)."""
    if len(base) != len(target):
        raise ValueError(f"多角形の点の数が違う: 元 {len(base)}・動いた先 {len(target)}")
    here, ahead = base[None] - points[:, None], np.roll(base, -1, axis=0)[None] - points[:, None]
    near, far = np.linalg.norm(here, axis=2), np.linalg.norm(ahead, axis=2)
    cross = here[..., 0] * ahead[..., 1] - here[..., 1] * ahead[..., 0]
    dot = np.einsum("ijk,ijk->ij", here, ahead)
    with np.errstate(divide="ignore", invalid="ignore"):
        half = (near * far - dot) / cross  # 点から見た、辺の両端のあいだの角の半分の正接
        weight = (half + np.roll(half, 1, axis=1)) / near
        out = weight @ target / weight.sum(axis=1, keepdims=True)
    # 辺の上の点は、上の式では割り切れない。辺の両端のあいだを、長さの比で分ける
    length = np.linalg.norm(np.roll(base, -1, axis=0) - base, axis=1)
    off = near + far - length
    row, edge = np.arange(len(points)), off.argmin(axis=1)
    touching = off[row, edge] <= _ON_EDGE * length[edge]
    share = (near[row, edge] / length[edge])[:, None]
    return np.where(touching[:, None], target[edge] * (1.0 - share) + np.roll(target, -1, axis=0)[edge] * share, out)


def decal(face: FaceSurface, name: str, material: str, polygons: Sequence[np.ndarray], offset: float,
          shapes: Mapping[str, Sequence[np.ndarray]] | None = None) -> Part:
    """顔の面のすぐ手前に置く線の部品。shapes は {形の名前: polygons の1つ1つの、動いた先}."""
    filled = [fill(polygon, DETAIL) for polygon in polygons]

    def place(planes: Sequence[np.ndarray]) -> np.ndarray:
        return np.concatenate([face.lift(plane, offset) for plane in planes])

    verts = place([points for points, _ in filled])
    start = np.cumsum([0] + [len(points) for points, _ in filled])
    moves = {key: place([carry(points, polygon, target) for (points, _), polygon, target in zip(filled, polygons, targets, strict=True)]) - verts
             for key, targets in (shapes or {}).items()}
    return Part(name, material, verts, np.concatenate([faces + s for (_, faces), s in zip(filled, start)]),
                normals=face.shading_normals(verts), outline=False, shapes=moves)
