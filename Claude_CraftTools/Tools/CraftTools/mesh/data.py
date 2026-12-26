"""1つのオブジェクトになるメッシュの入れ物(MeshData).

出典: PandoraJack の model_mesh.py の MeshData に、SOLDUSK の部品の範囲(頂点)と、任意の UV を足したもの。
部品の作り方(box・prism・sweep・ロフトなど)は mesh.parts にあり、MeshData から `mesh.box(...)` のように呼べる。

## 部品は重ねて置く
部品どうしは溶接しない。各部品が閉じた殻なら、穴と裏返りを部品ごとに検査できる。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from mesh.geometry import Vec2, Vec3
from mesh.parts import PartBuilders, fluted_radii, hexahedron, round_radii  # noqa: F401  ここからも引けるようにする

# 滑らかに見せる角度の上限(ラジアン、約40度)。Blender に流し込むときの既定の閾値。
# 円柱(12角形 = 隣の面と30度。mesh.loft.ROUND_SEG)は滑らかに、箱の角(90度)と面取り(45度)は立てる。
# 面取りまで滑らかにすると、箱がぼやけて石鹸のように見える
SMOOTH_ANGLE: float = 0.70

FaceUV = tuple[Vec2, ...]


@dataclass
class PartRange:
    """部品1つが使っている面と頂点の範囲。閉じた立体かどうかで検証の仕方を変える."""

    name: str
    face_start: int
    face_end: int
    vert_start: int
    vert_end: int
    closed: bool


@dataclass
class MeshData(PartBuilders):
    """1つのオブジェクトになるメッシュ。子(箱の蓋など)と取り付け位置を持てる.

    name はそのまま Blender・FBX・Unity のオブジェクト名になる。
    """

    name: str
    location: Vec3 = (0.0, 0.0, 0.0)  # 親からの位置
    verts: list[Vec3] = field(default_factory=list)
    faces: list[tuple[int, ...]] = field(default_factory=list)
    materials: list[str] = field(default_factory=list)  # 面ごとの材質名
    smooth: list[bool] = field(default_factory=list)  # 面ごとの滑らかさ(角度の閾値は Blender 側で効く)
    uvs: list[FaceUV | None] = field(default_factory=list)  # 面ごとの UV(角ごと)。None の面は自動で投影する
    parts: list[PartRange] = field(default_factory=list)
    points: dict[str, Vec3] = field(default_factory=dict)  # 取り付け位置。FBX では空のオブジェクトになる
    children: list[MeshData] = field(default_factory=list)
    # 当たり判定に使う粗い形。FBX には入るが、プレビューには描かない(Unity 側で Renderer を外し、Collider に使う)
    collision: bool = False
    # これより急な角は立てる(ラジアン)。math.pi なら、どんな角も丸く見せる(シェーダーで面を外へ押し出す雲など、角が割れると困る物)
    smooth_angle: float = SMOOTH_ANGLE

    def add_part(
        self,
        name: str,
        verts: list[Vec3],
        faces: list[tuple[int, ...]],
        material: str | list[str],
        closed: bool,
        smooth: bool | list[bool] = False,
        uvs: list[FaceUV] | None = None,
    ) -> None:
        """頂点と面を直接渡して部品を足す。面の番号は verts の中だけで数える.

        uvs を渡すと面ごと・角ごとの UV になる(顔のテクスチャなど、作り手が決めた貼り方が要るとき)。
        渡さなければ、Blender に流し込むときに面の向きに応じて自動で投影する(1m = 1)。
        """
        if any(part.name == name for part in self.parts):
            raise ValueError(f"{self.name}: 部品名 '{name}' が重複している")
        materials = material if isinstance(material, list) else [material] * len(faces)
        if len(materials) != len(faces):
            raise ValueError(f"{self.name}/{name}: 材質の数が面の数と違う")
        smooths = smooth if isinstance(smooth, list) else [smooth] * len(faces)
        if len(smooths) != len(faces):
            raise ValueError(f"{self.name}/{name}: 滑らかさの数が面の数と違う")
        face_uvs: list[FaceUV | None] = list(uvs) if uvs is not None else [None] * len(faces)
        if len(face_uvs) != len(faces) or any(uv is not None and len(uv) != len(f) for uv, f in zip(face_uvs, faces)):
            raise ValueError(f"{self.name}/{name}: UV の数が面(と角)の数と違う")

        offset = len(self.verts)
        start = len(self.faces)
        self.verts.extend(verts)
        self.faces.extend(tuple(i + offset for i in face) for face in faces)
        self.materials.extend(materials)
        self.smooth.extend(smooths)
        self.uvs.extend(face_uvs)
        self.parts.append(PartRange(name, start, len(self.faces), offset, len(self.verts), closed))

    def part(self, name: str) -> PartRange:
        """部品を名前で引く。無ければ例外."""
        for part in self.parts:
            if part.name == name:
                return part
        raise KeyError(f"{self.name}: 部品 '{name}' が無い")

    def part_verts(self, name: str) -> list[Vec3]:
        part = self.part(name)
        return self.verts[part.vert_start : part.vert_end]

    def used_materials(self, order: list[str]) -> list[str]:
        """使っている材質を order(MATERIALS の順)で返す。FBX の材質スロットはこの順になる."""
        used = set(self.materials)
        return [name for name in order if name in used]

    def walk(self) -> list[MeshData]:
        """自分と子孫を、親が先の順で返す."""
        result = [self]
        for child in self.children:
            result += child.walk()
        return result
