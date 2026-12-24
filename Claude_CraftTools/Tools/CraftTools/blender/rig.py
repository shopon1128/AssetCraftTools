"""人型のボーン・追従・シェイプキー.

出典: PandoraJack の Tools/AssetGen/character/character_rig.py(SOLDUSK の body_rig.py から移植されたもの)。2026-10-07 に移植。

- ボーンは **Unity の Humanoid が自動で対応付けられる名前**(Hips / Spine / LeftUpperArm …)で 21 本組む。Mixamo のモーションも流用できる
- 位置は**基準形**の寸法から出す。体格は関節の高さを動かさない(character.checks で検証)ので、全員が同じボーンを共有でき、
  アニメーションも共有できる
- ウェイトは形を作る時点で頂点ごとに決めてある。**自動ウェイト(ARMATURE_AUTO)は使わない**(離れた部品を拾わない: SOLDUSK の LESSONS)
"""

from __future__ import annotations

import math

import bpy

from character.body import BodyData, thumb_landmarks
from character.skeleton import HUMANOID_BONES, THUMB_BONES  # noqa: F401  ボーン名の定義は bpy なしの側にある(rig から引く呼び出し元のため再公開)

# ボーンを入れるオブジェクトの名前。キャラクターとアニメーションの FBX でそろえる(Unity でクリップのパスが一致するように)
ARMATURE_NAME: str = "Armature"

# 自動で滑らかに見せる角度(ラジアン、約63度)。人の体は小物(約40度)より丸く見せる
CHARACTER_SMOOTH_ANGLE: float = 1.1


# 動作確認のポーズで曲げる角度(度。元の値: SOLDUSK の generate_character.py の apply_test_pose)。
# - 胴と胸: 胸が腰に引きずられていれば、ここで形が破綻して分かる
# - 頭: 髪が頭に追従していなければ、髪だけ取り残される
# - 脚は左右で違う曲げ方にする: 左右のウェイトを取り違えていれば、曲がる脚が逆になって分かる
TEST_POSE_DEGREES: dict[str, tuple[float, float, float]] = {
    "Spine": (-18.0, 0.0, 0.0),
    "Chest": (-12.0, 0.0, 0.0),
    "Head": (0.0, 0.0, 25.0),
    "LeftLowerArm": (0.0, 0.0, -55.0),
    "RightLowerArm": (0.0, 0.0, 55.0),
    "LeftUpperLeg": (35.0, 0.0, 0.0),
    "RightLowerLeg": (-45.0, 0.0, 0.0),
}


def create_rigged_mesh(data: BodyData, name: str, smooth_angle: float = CHARACTER_SMOOTH_ANGLE) -> bpy.types.Object:
    """BodyData からメッシュを作り、UV(頂点ごと)・面ごとの材質番号・頂点グループ(ウェイト)を付ける."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([list(v) for v in data.verts], [], [list(f) for f in data.faces])
    if mesh.validate(verbose=False):
        raise ValueError(f"{name}: メッシュに不正な箇所があり、Blender が修正した")
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if obj.name != name:
        raise ValueError(f"オブジェクト名が '{obj.name}' になった(同名が残っている)")

    # UV は**ループ(面の角)ごと**に持つ。平面投影なので頂点ごとの値をそのまま写す
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        uv_layer.data[loop.index].uv = data.uvs[loop.vertex_index]
    for polygon, material_index in zip(mesh.polygons, data.materials):
        polygon.material_index = material_index

    groups: dict[str, bpy.types.VertexGroup] = {}
    for index, weights in enumerate(data.weights):
        for bone_name, value in weights:
            if bone_name not in groups:
                groups[bone_name] = obj.vertex_groups.new(name=bone_name)
            groups[bone_name].add([index], value, "REPLACE")

    mesh.use_auto_smooth = True  # Blender 4.1 で廃止(blender/__init__.py で 4.1 以降は止めている)
    mesh.auto_smooth_angle = smooth_angle
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    return obj


def build_armature(lm: dict[str, float], thumbs: bool = False) -> bpy.types.Object:
    """人型のボーンを組む。lm は**基準形**の body.derive() の結果。thumbs が True なら親指のボーン(THUMB_BONES)を足す."""
    data = bpy.data.armatures.new(ARMATURE_NAME)
    armature = bpy.data.objects.new(ARMATURE_NAME, data)
    bpy.context.collection.objects.link(armature)
    if armature.name != ARMATURE_NAME:
        raise ValueError(f"アーマチュア名が '{armature.name}' になった(同名が残っている)")

    # エディットボーンは EDIT モードでしか作れない(ここだけは bpy.ops が要る)。アクティブを明示してから切り替える
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = data.edit_bones

    def add_bone(name, head, tail, parent=None, connected=False):
        bone = edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        if parent is not None:
            bone.parent = parent
            bone.use_connect = connected
        return bone

    hips = add_bone("Hips", (0, 0, lm["hip_z"]), (0, 0, lm["spine_z"]))
    spine = add_bone("Spine", (0, 0, lm["spine_z"]), (0, 0, lm["chest_z"]), hips, True)
    chest = add_bone("Chest", (0, 0, lm["chest_z"]), (0, 0, lm["neck_z"]), spine, True)
    neck = add_bone("Neck", (0, 0, lm["neck_z"]), (0, 0, lm["head_z"]), chest, True)
    add_bone("Head", (0, 0, lm["head_z"]), (0, 0, lm["head_top_z"]), neck, True)

    for side, sign in (("Left", 1.0), ("Right", -1.0)):
        shoulder = add_bone(f"{side}Shoulder", (sign * lm["shoulder_x"] * 0.25, 0, lm["arm_z"]),
                            (sign * lm["shoulder_x"], 0, lm["arm_z"]), chest)
        upper = add_bone(f"{side}UpperArm", (sign * lm["shoulder_x"], 0, lm["arm_z"]),
                         (sign * lm["elbow_x"], 0, lm["arm_z"]), shoulder, True)
        lower = add_bone(f"{side}LowerArm", (sign * lm["elbow_x"], 0, lm["arm_z"]),
                         (sign * lm["wrist_x"], 0, lm["arm_z"]), upper, True)
        hand = add_bone(f"{side}Hand", (sign * lm["wrist_x"], 0, lm["arm_z"]),
                        (sign * lm["hand_end_x"], 0, lm["arm_z"]), lower, True)
        if thumbs:
            # 位置は素体の親指(character/body.py の _thumb)と同じ式から取る。左の値を作るので、右は X を反転する
            marks = thumb_landmarks(lm)
            root, tip = marks["root"], marks["tip"]
            add_bone(f"{side}Pollex", (sign * root[0], root[1], root[2]), (sign * tip[0], tip[1], tip[2]), hand)

    for side, sign in (("Left", 1.0), ("Right", -1.0)):
        upper_leg = add_bone(f"{side}UpperLeg", (sign * lm["leg_x"], 0, lm["hip_z"]),
                             (sign * lm["leg_x"], 0, lm["knee_z"]), hips)
        lower_leg = add_bone(f"{side}LowerLeg", (sign * lm["leg_x"], 0, lm["knee_z"]),
                             (sign * lm["leg_x"], 0, lm["ankle_z"]), upper_leg, True)
        foot = add_bone(f"{side}Foot", (sign * lm["leg_x"], 0, lm["ankle_z"]),
                        (sign * lm["leg_x"], lm["toe_y"], 0.0), lower_leg, True)
        add_bone(f"{side}Toes", (sign * lm["leg_x"], lm["toe_y"], 0.0),
                 (sign * lm["leg_x"], lm["toe_y"] * 1.6, 0.0), foot, True)

    bpy.ops.object.mode_set(mode="OBJECT")
    names = tuple(bone.name for bone in data.bones)
    expected = set(HUMANOID_BONES) | (set(THUMB_BONES) if thumbs else set())
    if set(names) != expected:
        raise ValueError(f"ボーンが Humanoid の一覧と違う: {sorted(set(names) ^ expected)}")
    return armature


def bind(obj: bpy.types.Object, armature: bpy.types.Object) -> None:
    """メッシュをアーマチュアに追従させる(頂点グループは作成時に割り当て済み)。アーマチュアに無いボーンを参照していたら止める."""
    obj.parent = armature
    modifier = obj.modifiers.new("Armature", "ARMATURE")
    modifier.object = armature
    bone_names = {bone.name for bone in armature.data.bones}
    missing = {group.name for group in obj.vertex_groups} - bone_names
    if missing:
        raise ValueError(f"{obj.name}: アーマチュアに無いボーンを参照している {sorted(missing)}")


def add_shape_keys(obj: bpy.types.Object, variants: dict[str, BodyData]) -> None:
    """体格バリアントをシェイプキーとして流し込む(体格可変の方式)。基準形と頂点数・並び順が同じでなければ止める."""
    obj.shape_key_add(name="Basis", from_mix=False)
    base_count = len(obj.data.vertices)
    for name, data in variants.items():
        if len(data.verts) != base_count:
            raise ValueError(f"{obj.name}: シェイプキー '{name}' の頂点数が基準形と違う({len(data.verts)} != {base_count})")
        key = obj.shape_key_add(name=name, from_mix=False)
        for index, position in enumerate(data.verts):
            key.data[index].co = position


def set_shape_key(obj: bpy.types.Object, name: str | None) -> None:
    """指定したシェイプキーだけを 1.0 にする(None ですべて 0。書き出しは全キー 0 の素立ちで行う)."""
    if obj.data.shape_keys is None:
        return
    for block in obj.data.shape_keys.key_blocks[1:]:
        block.value = 1.0 if block.name == name else 0.0


def apply_test_pose(armature: bpy.types.Object) -> None:
    """肘・膝・胴を曲げる(ウェイトが効いているかを目で確かめるため)。書き出しの後に使う."""
    for bone_name, degrees in TEST_POSE_DEGREES.items():
        pose_bone = armature.pose.bones[bone_name]
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = tuple(math.radians(d) for d in degrees)


def clear_pose(armature: bpy.types.Object) -> None:
    for pose_bone in armature.pose.bones:
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
        pose_bone.location = (0.0, 0.0, 0.0)
