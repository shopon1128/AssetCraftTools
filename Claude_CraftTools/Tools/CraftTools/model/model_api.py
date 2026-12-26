"""定義ファイル(model_defs.py)が import してよい名前の一覧.

定義ファイルは `from model_api import ...` だけを使い、mesh・model の中のモジュールを直接 import しない。
ツールの更新で中のファイルを分けたり名前を変えたりしても、各プロジェクトの定義ファイルを直さずに済むようにするため。
ここに載せた名前を消す・意味を変えるときは、利用者のデータを壊す変更として扱う。

材質の表(MATERIALS)は model_defs.py には書かない。プロジェクト共通の project_defs.py に書く(ツールがそちらを読む)。
Material はここからも import できる(古い形式の定義ファイルが import していたため、名前は残す)。
"""

from mesh.blade import Blade, blade_band, blade_lofts
from mesh.checks import AtFront, InsidePart, MaxFaces, ModelRule, OriginInside, PointRule, SizeRange
from mesh.data import MeshData, fluted_radii, hexahedron, round_radii
from mesh.geometry import Vec2, Vec3, quad_bezier
from mesh.loft import (
    ROUND_SEG,
    Loft,
    Section,
    chamfer_ratio,
    ellipsoid,
    profile_blade,
    profile_plate,
    profile_rect,
    profile_round,
    straight_box,
    straight_cylinder,
)
from mesh.plate import rounded_outline, surface_plate
from mesh.sdf import ball, bumpy, carve, drum, egg, melt, pill, skin, warped
from mesh.solids import Solid, brick, mapped, path_tube, placed, ring_stack, sphere_dome, torus
from common.material import Material
from model.assembly import AssemblyDef
from model.defs import Archetype, ModelDef

__all__ = [
    # 定義
    "Material", "Archetype", "ModelDef", "AssemblyDef",
    # 形
    "MeshData", "Vec2", "Vec3", "hexahedron", "round_radii", "fluted_radii", "quad_bezier",
    # ロフト(断面を並べた筒)
    "Loft", "Section", "ROUND_SEG", "profile_rect", "profile_round", "profile_blade", "profile_plate", "chamfer_ratio",
    "straight_box", "straight_cylinder", "ellipsoid",
    # 縁の丸い翼(主翼・尾翼・ひれ)
    "Blade", "blade_lofts", "blade_band",
    # 閉じた立体((頂点, 面) を返す。mesh.add_part(名前, *torus(...), 材質, closed=True, smooth=True) で足す)
    "Solid", "torus", "sphere_dome", "path_tube", "ring_stack", "brick",
    # 閉じた立体の置き方(同じ形の使い回し・曲げ)
    "placed", "mapped",
    # 溶け合う丸い形(島・岩・木・雲)。skin(melt([ball(...), egg(...)], 溶かす幅), 箱の小さい角, 大きい角, 面の大きさ) で立体になる
    "ball", "egg", "pill", "drum", "melt", "carve", "bumpy", "warped", "skin",
    # 曲面に沿う板(装甲・当て板。足し方は上の閉じた立体と同じ)
    "surface_plate", "rounded_outline",
    # 規則
    "ModelRule", "PointRule", "SizeRange", "OriginInside", "MaxFaces", "AtFront", "InsidePart",
]
