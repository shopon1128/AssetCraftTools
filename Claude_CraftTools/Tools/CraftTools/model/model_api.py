"""定義ファイル(model_defs.py)が import してよい名前の一覧.

定義ファイルは `from model_api import ...` だけを使い、mesh・model の中のモジュールを直接 import しない。
ツールの更新で中のファイルを分けたり名前を変えたりしても、各プロジェクトの定義ファイルを直さずに済むようにするため。
ここに載せた名前を消す・意味を変えるときは、利用者のデータを壊す変更として扱う。

材質の表(MATERIALS)は model_defs.py には書かない。プロジェクト共通の project_defs.py に書く(ツールがそちらを読む)。
Material はここからも import できる(古い形式の定義ファイルが import していたため、名前は残す)。
"""

from mesh.checks import AtFront, InsidePart, MaxFaces, ModelRule, OriginInside, PointRule, SizeRange
from mesh.data import MeshData, fluted_radii, hexahedron, round_radii
from mesh.geometry import Vec2, Vec3, quad_bezier
from mesh.loft import (
    ROUND_SEG,
    Loft,
    Section,
    chamfer_ratio,
    profile_blade,
    profile_rect,
    profile_round,
    straight_box,
    straight_cylinder,
)
from common.material import Material
from model.defs import Archetype, ModelDef

__all__ = [
    # 定義
    "Material", "Archetype", "ModelDef",
    # 形
    "MeshData", "Vec2", "Vec3", "hexahedron", "round_radii", "fluted_radii", "quad_bezier",
    # ロフト(断面を並べた筒)
    "Loft", "Section", "ROUND_SEG", "profile_rect", "profile_round", "profile_blade", "chamfer_ratio",
    "straight_box", "straight_cylinder",
    # 規則
    "ModelRule", "PointRule", "SizeRange", "OriginInside", "MaxFaces", "AtFront", "InsidePart",
]
