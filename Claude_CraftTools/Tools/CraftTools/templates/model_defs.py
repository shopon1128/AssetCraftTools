"""このプロジェクトの3Dモデル(小物・武器・家具など)の定義.

置き場所: Tools/CraftData/model_defs.py(ひな形は Tools/CraftTools/templates/model_defs.py)。
材質の表と大きさの基準は、同じフォルダの project_defs.py(無ければ templates/project_defs.py をコピー)に書く。
ツールが project_defs.py を自分で読むので、ここには書かない(ここに MATERIALS を書くと止まる。表はプロジェクトに1つだけ)。
形の検証(1秒):   Tools/CraftTools/.venv/bin/python Tools/CraftTools/model/check.py
書き出し:        sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py

モデルの大きさの方針:
    (キャラクターに対する倍率など。例: 「武器は長物 0.7倍・小物 1.3倍・太さ 1.7倍(実寸比)」)

要るモデルの一覧(名前 → 型 → 用途・何個並ぶか):
    (例: Weapon_Sword01 → blade → 主人公の初期装備。画面に最大20本)

座標の約束: Z が上 / -Y が正面 / 単位メートル。原点は「Unity で親に付ける位置」(武器なら握る位置、家具なら床の中心)。
書き方の手本: Tools/CraftTools/samples/ の model_defs.py
"""

from __future__ import annotations

# import は model_api からだけにする(ツールの更新で中のファイル構成が変わっても壊れないように)
from model_api import (  # noqa: F401
    Archetype,
    AtFront,
    InsidePart,
    Loft,
    MaxFaces,
    MeshData,
    ModelDef,
    OriginInside,
    Section,
    SizeRange,
    chamfer_ratio,
    profile_blade,
    profile_rect,
    profile_round,
    quad_bezier,
    round_radii,
    straight_box,
    straight_cylinder,
)

# 型。組み立て関数 build(mesh, p) と、寸法の既定値・取り付け位置・規則
ARCHETYPES: dict[str, Archetype] = {}

# モデル。キーが FBX のファイル名・オブジェクト名になる(英字で始まる英数字と _)
MODELS: dict[str, ModelDef] = {}
