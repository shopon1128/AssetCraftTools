"""FBX の書き出しと、読み戻しによる検証.

**書き出しが成功したことと、中身が正しいことは別。** object_types から EMPTY を落とすと、エラーも出ずに
取り付け位置だけが消える。Unity で持たせてみるまで気づけないので、書き出した FBX を Blender に読み戻して確かめる。
"""

from __future__ import annotations

import os

import bpy
from mathutils import Vector

from blender.objects import descendants
from blender.scene import purge_scene
from mesh.data import MeshData
from mesh.geometry import bounds

# 読み戻したときに位置が一致したとみなす誤差(m)
ROUNDTRIP_EPS: float = 1.0e-4

# 読み戻したウェイトの合計を 1.0 とみなす誤差(FBX はウェイトを単精度で持つ。元の値: PandoraJack の build_characters.py)
WEIGHT_SUM_EPS: float = 1.0e-3

# FBX の軸。Unity(Y が上 / +Z が正面)に合わせる。Blender の正面 -Y が Unity の +Z になる
FBX_AXIS: dict[str, str] = {"axis_forward": "-Z", "axis_up": "Y"}


def export_static(path: str, root: bpy.types.Object) -> None:
    """変形しない物(小物・武器・家具)を FBX に書き出す。root と子孫(子メッシュ・取り付け位置)を入れる.

    単位(m)と軸の変換を FBX に**焼き込む**。焼き込まないと Unity でルートに回転 -90 とスケール 100 が付き、
    蓋を回す軸が分かりにくくなる(PandoraJack で採用し、読み戻しで回転 0・スケール 1 を確かめた設定)。
    """
    bpy.ops.object.select_all(action="DESELECT")
    for obj in descendants(root):
        obj.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.ops.export_scene.fbx(
        filepath=path,
        use_selection=True,
        object_types={"MESH", "EMPTY"},  # EMPTY を入れないと取り付け位置が消える
        bake_anim=False,
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=True,
        **FBX_AXIS,
    )


def _expected_world(data: MeshData, offset: Vector, material_order: list[str], out: dict) -> None:
    """MeshData の木から、名前 → (種類, 親の名前, ワールド位置, 頂点の範囲, 材質) を作る."""
    origin = offset + Vector(data.location)
    low, high = bounds(data.verts)
    out[data.name] = {
        "type": "MESH",
        "bounds": (origin + Vector(low), origin + Vector(high)),
        "materials": data.used_materials(material_order),
    }
    for name, position in data.points.items():
        out[name] = {"type": "EMPTY", "parent": data.name, "position": origin + Vector(position)}
    for child in data.children:
        _expected_world(child, origin, material_order, out)
        out[child.name]["parent"] = data.name


def verify_static_roundtrip(path: str, data: MeshData, material_order: list[str]) -> str:
    """書き出した FBX を読み戻して、名前・親子・位置・大きさ・材質の並び・回転とスケールが期待どおりかを確かめる.

    **副作用: シーンを空にしてから読み込むので、呼ぶ前のシーンは残らない。** 読み戻した FBX の中身がシーンに残る。
    続けてプレビューなどを描くときは、シーンを作り直してから描く。
    """
    purge_scene()
    bpy.ops.import_scene.fbx(filepath=path, bake_space_transform=True, **FBX_AXIS)

    expected: dict = {}
    _expected_world(data, Vector((0.0, 0.0, 0.0)), material_order, expected)
    actual_names = {obj.name for obj in bpy.data.objects}
    if actual_names != set(expected):
        raise ValueError(f"FBX のオブジェクトが違う: 余分 {sorted(actual_names - set(expected))} / 不足 {sorted(set(expected) - actual_names)}")

    for name, info in expected.items():
        obj = bpy.data.objects[name]
        if obj.type != info["type"]:
            raise ValueError(f"'{name}' の種類が {obj.type}(期待 {info['type']})")
        parent = info.get("parent")
        if (obj.parent.name if obj.parent else None) != parent:
            raise ValueError(f"'{name}' の親が '{obj.parent.name if obj.parent else None}'(期待 '{parent}')")

        if info["type"] == "EMPTY":
            if (obj.matrix_world.translation - info["position"]).length > ROUNDTRIP_EPS:
                raise ValueError(f"取り付け位置 '{name}' がずれた: {tuple(obj.matrix_world.translation)} / 期待 {tuple(info['position'])}")
            continue

        slots = [slot.material.name for slot in obj.material_slots]
        if slots != info["materials"]:
            raise ValueError(f"'{name}' の材質の並びが違う: {slots} / 期待 {info['materials']}")
        world = [obj.matrix_world @ v.co for v in obj.data.vertices]
        low, high = info["bounds"]
        for axis in range(3):
            got = (min(v[axis] for v in world), max(v[axis] for v in world))
            if abs(got[0] - low[axis]) > ROUNDTRIP_EPS or abs(got[1] - high[axis]) > ROUNDTRIP_EPS:
                raise ValueError(f"'{name}' の大きさが違う(軸 {axis}): {got} / 期待 {(low[axis], high[axis])}(単位か軸の取り違え)")
        # 蓋のように Unity で回すものがあるので、読み戻した時点で回転やスケールが付いていないことを確かめる
        if any(abs(r) > ROUNDTRIP_EPS for r in obj.rotation_euler) or any(abs(s - 1.0) > ROUNDTRIP_EPS for s in obj.scale):
            raise ValueError(f"'{name}' に回転かスケールが付いている: {tuple(obj.rotation_euler)} / {tuple(obj.scale)}")

    meshes = sum(1 for info in expected.values() if info["type"] == "MESH")
    return f"メッシュ {meshes} / 取り付け位置 {len(expected) - meshes} / 親子・位置・大きさ・材質・回転なしが一致"


# ----------------------------------------------------------------------
# リグ付き(キャラクター)
# ----------------------------------------------------------------------


def export_rigged(path: str, armature: bpy.types.Object, meshes: list[bpy.types.Object], with_animation: bool = False) -> None:
    """ボーン付きのキャラクター(またはボーンだけのアニメーション)を FBX に書き出す.

    設定は SOLDUSK / PandoraJack で Unity に Humanoid として取り込めたものと同じ。小物と違って軸の焼き込み
    (bake_space_transform)は使わない(ボーンとアニメーションでは試験的な扱いのため、実績のある設定を優先する)。
    テクスチャは FBX からの相対パスで参照する(path_mode=RELATIVE)。
    """
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    options = dict(
        filepath=path,
        use_selection=True,
        object_types={"ARMATURE", "MESH"} if meshes else {"ARMATURE"},
        use_armature_deform_only=True,
        add_leaf_bones=False,  # Unity 側で余計な末端ボーン(_end)が増えるのを防ぐ
        path_mode="RELATIVE",
        **FBX_AXIS,
    )
    if with_animation:
        options.update(bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                       bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0)
    else:
        options.update(bake_anim=False)
    bpy.ops.export_scene.fbx(**options)


def _check_weights_sum(obj: bpy.types.Object, bone_names: set[str]) -> None:
    """全頂点がボーンに合計 1.0 で追従しているか(ウェイトの無い頂点は Unity で置き去りになる)."""
    group_names = {g.index: g.name for g in obj.vertex_groups}
    for vertex in obj.data.vertices:
        total = sum(g.weight for g in vertex.groups if group_names[g.group] in bone_names)
        if abs(total - 1.0) > WEIGHT_SUM_EPS:
            raise ValueError(f"'{obj.name}' の頂点 {vertex.index} のウェイト合計が {total:.4f}(1.0 でない)")


def _check_bounds(obj: bpy.types.Object, low: Vector, high: Vector) -> None:
    world = [obj.matrix_world @ v.co for v in obj.data.vertices]
    for axis in range(3):
        got = (min(v[axis] for v in world), max(v[axis] for v in world))
        if abs(got[0] - low[axis]) > ROUNDTRIP_EPS or abs(got[1] - high[axis]) > ROUNDTRIP_EPS:
            raise ValueError(f"'{obj.name}' の大きさが違う(軸 {axis}): {got} / 期待 {(low[axis], high[axis])}(単位か軸の取り違え)")


def _check_shape_key(obj: bpy.types.Object, key_name: str, expected_verts: list) -> None:
    """シェイプキーの頂点位置(メッシュのローカル座標)が期待どおりか。名前だけ合っていて形が崩れている場合を拾う."""
    block = obj.data.shape_keys.key_blocks[key_name]
    worst = max((Vector(block.data[i].co) - Vector(v)).length for i, v in enumerate(expected_verts))
    if worst > ROUNDTRIP_EPS:
        raise ValueError(f"'{obj.name}' のシェイプキー '{key_name}' の形がずれた(最大 {worst:.5f} m)")


def _referenced_textures() -> set[str]:
    """読み込んだ材質が参照している画像の絶対パス。ファイルが無ければ止める."""
    paths = set()
    for material in bpy.data.materials:
        if material.node_tree is None:
            continue
        for node in material.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                path = os.path.abspath(bpy.path.abspath(node.image.filepath))
                if not os.path.isfile(path):
                    raise ValueError(f"材質 '{material.name}' のテクスチャ {path} が見つからない")
                paths.add(path)
    return paths


def _check_face_materials(obj: bpy.types.Object, expected: list[str]) -> None:
    """面ごとの材質の名前が、組み立てたときと同じか(並びではなく、どの面がどの材質かを見る)."""
    if len(obj.data.polygons) != len(expected):
        raise ValueError(f"'{obj.name}' の面の数が違う: {len(obj.data.polygons)} / 期待 {len(expected)}")
    names = [slot.material.name for slot in obj.material_slots]
    wrong = [p.index for p in obj.data.polygons if names[p.material_index] != expected[p.index]]
    if wrong:
        raise ValueError(f"'{obj.name}' の {len(wrong)} 面で材質が入れ替わった(例: 面 {wrong[:5]})")


def verify_rigged_roundtrip(path: str, expected_bones: dict[str, Vector], expected_meshes: dict[str, dict],
                            expected_textures: set[str] | None = None) -> tuple[str, dict[str, list[str]]]:
    """書き出したリグ付き FBX を読み戻して確かめ、(報告の1行, メッシュ名 → FBX の中の材質の並び) を返す.

    expected_bones: ボーン名 → 根元のワールド位置。
    expected_meshes: メッシュ名 → {"verts", "groups", "materials"(組み立てたときの並び), "face_materials"(面ごとの材質名),
    "bounds": (low, high), "shape_keys": {キー名: 頂点位置の並び}(Basis を除き、書き出した順)}。
    expected_textures: 材質が参照するはずの画像の絶対パス(None なら画像の確認をしない)。

    **材質の並びは比べない(面ごとの名前を比べる)。** Blender 3.4 の FBX 書き出しは、メッシュごとの材質を「シーン全体で最初に
    出てきた順」に並べ直す(export_fbx_bin.py の data_materials)。共有の材質をメッシュごとに違う位置に置くと並びが変わるが、
    面の材質番号も合わせて付け替えるので、どの面がどの材質かは保たれる。実際の並びは戻り値で受け取り、一覧に書く。
    **副作用: シーンを空にしてから読み込む。** 読み込みでアニメーションが1フレームずれる既定(anim_offset=1)は 0 にしておく
    (PandoraJack の LESSONS: 動きの速いクリップだけ 2cm ずれた)。
    """
    purge_scene()
    bpy.ops.import_scene.fbx(filepath=path, anim_offset=0.0, **FBX_AXIS)
    armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if len(armatures) != 1:
        raise ValueError(f"FBX のアーマチュアが1つでない: {[o.name for o in armatures]}")
    armature = armatures[0]
    bones = {bone.name: armature.matrix_world @ bone.head_local for bone in armature.data.bones}
    if set(bones) != set(expected_bones):
        raise ValueError(f"FBX のボーンが違う: 余分 {sorted(set(bones) - set(expected_bones))} / 不足 {sorted(set(expected_bones) - set(bones))}")
    for name, position in expected_bones.items():
        if (bones[name] - position).length > ROUNDTRIP_EPS:
            raise ValueError(f"ボーン '{name}' の位置がずれた: {tuple(bones[name])} / 期待 {tuple(position)}")

    meshes = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
    if set(meshes) != set(expected_meshes):
        raise ValueError(f"FBX のメッシュが違う: 余分 {sorted(set(meshes) - set(expected_meshes))} / 不足 {sorted(set(expected_meshes) - set(meshes))}")
    slot_orders: dict[str, list[str]] = {}
    for name, info in expected_meshes.items():
        obj = meshes[name]
        if len(obj.data.vertices) != info["verts"]:
            raise ValueError(f"'{name}' の頂点数が違う: {len(obj.data.vertices)} / 期待 {info['verts']}")
        groups = {g.name for g in obj.vertex_groups}
        if groups != info["groups"]:
            raise ValueError(f"'{name}' の頂点グループ(ウェイト)が違う: {sorted(groups ^ info['groups'])}")
        keys = [k.name for k in obj.data.shape_keys.key_blocks[1:]] if obj.data.shape_keys else []
        if keys != list(info["shape_keys"]):
            raise ValueError(f"'{name}' のシェイプキーが違う: {keys} / 期待 {list(info['shape_keys'])}")
        for key_name, key_verts in info["shape_keys"].items():
            _check_shape_key(obj, key_name, key_verts)
        slots = [slot.material.name for slot in obj.material_slots]
        if sorted(slots) != sorted(info["materials"]):
            raise ValueError(f"'{name}' の材質が違う: {slots} / 期待 {info['materials']}")
        _check_face_materials(obj, info["face_materials"])
        slot_orders[name] = slots
        if obj.parent != armature:
            raise ValueError(f"'{name}' の親がアーマチュアでない")
        _check_weights_sum(obj, set(bones))
        _check_bounds(obj, *info["bounds"])

    texture_note = ""
    if expected_textures is not None:
        textures = _referenced_textures()
        if textures != expected_textures:
            raise ValueError(f"材質が参照するテクスチャが違う: 余分 {sorted(textures - expected_textures)} / 不足 {sorted(expected_textures - textures)}")
        texture_note = f" / テクスチャ {len(textures)} 枚の参照"
    keys = sum(len(info["shape_keys"]) for info in expected_meshes.values())
    summary = f"ボーン {len(bones)} / メッシュ {len(meshes)} / シェイプキー {keys} / 位置・頂点数・ウェイト合計・大きさ・面ごとの材質が一致{texture_note}"
    return summary, slot_orders
