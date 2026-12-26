"""パーツを組んだ姿(アセンブリ)。確認用で、FBX にはしない.

出典: AirFun の機体カスタマイズ(2026-12-25)。パーツを1つずつ別の FBX に書き出すゲームでは、
1つずつのプレビューを見ても、付けたときの大きさの釣り合い・めり込み・向きの間違いに気づけない。
Unity と同じ「取り付け位置にパーツの原点を重ねる」規則で1つの形にまとめ、プレビューに描く。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from mesh.data import MeshData
from mesh.geometry import Vec3, add


@dataclass(frozen=True)
class AssemblyDef:
    """土台のモデルと、「取り付け位置の名前 → そこに付けるモデル」."""

    base: str
    label: str = ""
    parts: dict[str, str] = field(default_factory=dict)


def _append(target: MeshData, source: MeshData, prefix: str, offset: Vec3) -> None:
    """source(子を含む)を offset だけずらして target に足す。同じパーツを左右に付けても重ならないよう、部品名に prefix を付ける."""
    position = add(offset, source.location)
    for part in source.parts:
        faces = [tuple(i - part.vert_start for i in face) for face in source.faces[part.face_start : part.face_end]]
        target.add_part(
            f"{prefix}{source.name}/{part.name}",
            [add(v, position) for v in source.verts[part.vert_start : part.vert_end]],
            faces,
            source.materials[part.face_start : part.face_end],
            closed=part.closed,
            smooth=source.smooth[part.face_start : part.face_end],
        )
    for child in source.children:
        # 1つにまとめると「描かない」印が消えるので、当たり判定の形はここで除く(空クジラで、見た目の面から突き出て見えた)
        if not child.collision:
            _append(target, child, prefix, position)


def point_position(mesh: MeshData, name: str) -> Vec3:
    """取り付け位置の、モデルの原点から見た位置(子に付いた取り付け位置も探す)."""
    if name in mesh.points:
        return add(mesh.location, mesh.points[name])
    for child in mesh.children:
        try:
            return add(mesh.location, point_position(child, name))
        except KeyError:
            continue
    raise KeyError(f"{mesh.name}: 取り付け位置 '{name}' が無い")


def assemble(name: str, spec: AssemblyDef, built: dict[str, MeshData]) -> MeshData:
    """組んだ姿を1つの MeshData にする."""
    base = built[spec.base]
    result = MeshData(name)
    _append(result, base, "", (0.0, 0.0, 0.0))
    for point, part in spec.parts.items():
        _append(result, built[part], f"{point}:", point_position(base, point))
    return result
