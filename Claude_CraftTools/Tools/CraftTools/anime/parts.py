"""組み上がった部品と、Blender へ渡すファイル(npz)の読み書き.

このファイルは Blender の Python からも使うので、numpy だけに頼る(scipy・Pillow は Blender に無い)。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

SAME_SPOT = 1.0e-5  # これより近い頂点は、同じ位置とみなす
CORNER_REACH = 2.0  # とがった角で、輪郭線が外へ伸びる長さの上限(線の太さに対する比)
MIN_LINE = 0.05     # 輪郭線がこの割合より細い所には、線の面を張らない。見えないほど細いうえ、本体の面とほとんど同じ所に重なって、黒い点になる


@dataclass
class Part:
    """1つのメッシュ。normals を渡すと、面の向きから計算した法線の代わりに使う(アニメ調の影を整えるため)."""

    name: str
    material: str
    verts: np.ndarray                  # (n, 3)
    faces: np.ndarray                  # (m, 3) 三角形
    normals: np.ndarray | None = None  # (n, 3)
    uvs: np.ndarray | None = None      # (n, 2)
    outline: bool = True               # 輪郭線を付けるか(目の中・線の部品には付けない)
    shade: np.ndarray | None = None    # (n,) 0〜1。1 なら光に関係なく影の色(あご下の首など)
    line: np.ndarray | None = None     # (n,) 0〜1。輪郭線の太さの割合(髪の根元・鼻先で細くする)
    hull: np.ndarray | None = None     # (n, 3) 輪郭線の面を押し出す向き。省くと面の向きから決める(細い毛先では乱れるので、毛束は自分で渡す)
    bones: np.ndarray | None = None    # (n, 数) 付いていく骨の番号。骨の並びは rig.py の Skeleton
    weights: np.ndarray | None = None  # (n, 数) その骨に付いていく割合。頂点ごとの合計は 1
    shapes: dict[str, np.ndarray] = field(default_factory=dict)  # {表情などの形の名前: (n, 3) 強さ 1 のときに頂点が動く量}

    def __post_init__(self) -> None:
        self.verts = np.asarray(self.verts, dtype=float)
        self.faces = np.asarray(self.faces, dtype=int)
        if self.faces.min() < 0 or self.faces.max() >= len(self.verts):
            raise ValueError(f"{self.name}: 面が無い頂点を指している")
        for label, data in [("verts", self.verts), *((label, getattr(self, label)) for label in _PER_VERTEX), *self.shapes.items()]:
            if data is not None and len(data) != len(self.verts):
                raise ValueError(f"{self.name}: {label} の数 {len(data)} が頂点の数 {len(self.verts)} と違う")
            if data is not None and not np.isfinite(data).all():
                raise ValueError(f"{self.name}: {label} に数でない値がある")

    def outline_hull(self) -> np.ndarray:
        """輪郭線の面を押し出す向き。長さは、線の太さを 1 としたときの、押し出す量."""
        out = self.hull if self.hull is not None else vertex_normals(self.verts, self.faces)
        return out if self.line is None else out * self.line[:, None]

    def outline_faces(self) -> np.ndarray:
        """輪郭線の面. 本体の面を裏返した物."""
        drawn = self.faces if self.line is None else self.faces[(self.line[self.faces] > MIN_LINE).any(axis=1)]
        return drawn[:, ::-1]

    def outline_mesh(self, width: float) -> tuple[np.ndarray, np.ndarray]:
        """輪郭線の面(本体を裏返して、外へふくらませた面)の (頂点, 面)."""
        return self.verts + self.outline_hull() * width, self.outline_faces()


_PER_VERTEX = ("normals", "uvs", "shade", "line", "hull", "bones", "weights")
_ARRAYS = ("verts", "faces", *_PER_VERTEX)
_SHAPE = "shape:"  # ファイルの中で、形の名前の前に付ける印


def save_parts(path: str, parts: list[Part]) -> None:
    names = [p.name for p in parts]
    if len(set(names)) != len(names):
        raise ValueError(f"部品の名前が重なっている: {sorted(n for n in set(names) if names.count(n) > 1)}")
    data: dict[str, np.ndarray] = {"names": np.array(names), "materials": np.array([p.material for p in parts]),
                                   "outlines": np.array([p.outline for p in parts])}
    for i, part in enumerate(parts):
        for key in _ARRAYS:
            value = getattr(part, key)
            if value is not None:
                data[f"{i}_{key}"] = value
        data |= {f"{i}_{_SHAPE}{name}": moves for name, moves in part.shapes.items()}
    np.savez_compressed(path, **data)


def load_parts(path: str) -> list[Part]:
    with np.load(path) as data:
        shapes: dict[int, dict[str, np.ndarray]] = {}
        for key in data.files:
            number, mark, name = key.partition("_" + _SHAPE)
            if mark:
                shapes.setdefault(int(number), {})[name] = data[key]
        return [
            Part(str(name), str(material), outline=bool(outline), shapes=shapes.get(i, {}),
                 **{key: data[f"{i}_{key}"] for key in _ARRAYS if f"{i}_{key}" in data})
            for i, (name, material, outline) in enumerate(zip(data["names"], data["materials"], data["outlines"]))
        ]


def skinned(points: np.ndarray, bones: np.ndarray, weights: np.ndarray, moves: np.ndarray) -> np.ndarray:
    """骨に付いていった点の位置。moves は、素立ちの位置を動いた後の位置へ移す行列(骨の数, 4, 4)."""
    blend = np.einsum("nk,nkij->nij", weights, moves[bones])
    return np.einsum("nij,nj->ni", blend[:, :3, :3], points) + blend[:, :3, 3]


def vertex_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """面積で重み付けした頂点の法線."""
    a, b, c = (verts[faces[:, i]] for i in range(3))
    face = np.cross(b - a, c - a)
    total = np.zeros_like(verts)
    for i in range(3):
        np.add.at(total, faces[:, i], face)
    return unit(total)


def unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1.0e-12)


def grid_faces(rows: int, cols: int, wrap: bool = False) -> np.ndarray:
    """rows × cols の頂点の格子に張る三角形。wrap なら列の端と端をつなぐ."""
    span = cols if wrap else cols - 1
    r, c = np.meshgrid(np.arange(rows - 1), np.arange(span), indexing="ij")
    a, b = r * cols + c, r * cols + (c + 1) % cols
    d, e = a + cols, b + cols
    return np.concatenate([np.stack([a, d, e], -1).reshape(-1, 3), np.stack([a, e, b], -1).reshape(-1, 3)])


def drop_degenerate(verts: np.ndarray, faces: np.ndarray, area: float = 1.0e-10) -> np.ndarray:
    a, b, c = (verts[faces[:, i]] for i in range(3))
    return faces[np.linalg.norm(np.cross(b - a, c - a), axis=1) > area]


def weld(verts: np.ndarray, faces: np.ndarray, eps: float = SAME_SPOT) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """同じ位置の頂点を1つにまとめる。(頂点, 面, 残した頂点の元の番号) を返す."""
    _, first, inverse = np.unique(np.round(verts / eps).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    faces = inverse.reshape(-1)[faces]
    keep = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 2] != faces[:, 0])
    faces = faces[keep]
    # 3つの頂点が同じ面が2枚あるのは、つぶれて厚みが無くなった所。表と裏が重なっているので両方とも捨てる
    _, group, count = np.unique(np.sort(faces, axis=1), axis=0, return_inverse=True, return_counts=True)
    return verts[first], faces[count[group.reshape(-1)] == 1], first
