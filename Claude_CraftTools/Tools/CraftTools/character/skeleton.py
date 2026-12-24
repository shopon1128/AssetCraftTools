"""人型のボーンの名前(bpy なし).

ボーンは **Unity の Humanoid が自動で対応付けられる名前**で 21 本組む(Mixamo のモーションも流用できる)。
ボーン名は形の検査(ウェイトが実在するボーンを指しているか)と Blender での組み立ての両方が使うので、bpy を使わないここに置く。
ボーンの位置と親子は blender/rig.py の build_armature。
"""

from __future__ import annotations

# 親が先。アニメーションの生成もこの名前を使う
HUMANOID_BONES: tuple[str, ...] = (
    "Hips", "Spine", "Chest", "Neck", "Head",
    "LeftShoulder", "LeftUpperArm", "LeftLowerArm", "LeftHand",
    "RightShoulder", "RightUpperArm", "RightLowerArm", "RightHand",
    "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "LeftToes",
    "RightUpperLeg", "RightLowerLeg", "RightFoot", "RightToes",
)

# 親指のボーン(Character.thumbs が True の人物だけに足す。親は左右の Hand)。
# わざと Humanoid の指の名前(LeftThumbProximal など)にしない。Humanoid の指は筋肉の可動範囲が狭く
# (親指の付け根は数十度)、サムズアップのように親指を大きく立てる回転が Unity で切り詰められるため。
# Humanoid ではないボーンとして、クリップの Transform のカーブ(取り込みの Mask で残す)でそのまま回す。
# "Thumb" を含む名前は Unity の Avatar の自動の割り当てが指と取り違えるおそれがあるので、ラテン語の pollex(親指)にした
THUMB_BONES: tuple[str, ...] = ("LeftPollex", "RightPollex")

# ウェイトが参照してよいボーン(親指は人物によっては無いが、無いボーンへのウェイトは Blender で組むときに止まる)
ALL_BONES: tuple[str, ...] = HUMANOID_BONES + THUMB_BONES
