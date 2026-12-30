"""部品をアニメ調(2段階の影 + 輪郭線)で描く。Blender の中で動く(build.py が呼ぶ)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

from anime.parts import SAME_SPOT, Part, load_parts, skinned  # noqa: E402
from anime.toon import RIM_FEATHER, RIM_SOFT, SHADE_EDGE, SHADE_SOFT, THROUGH_REACH  # noqa: E402
from blender import script_args  # noqa: E402
from blender.materials import srgb_to_linear  # noqa: E402
from blender.scene import purge_scene  # noqa: E402
from common.runner import run_main  # noqa: E402

SHADE_ATTRIBUTE = "Shade"
RIM_MASK = "Rim"  # 縁の光を受ける所を、材質が書き出す層の名前
LIGHT_ANGLE = (58.0, 0.0, -14.0)  # 正面から見て左上の手前から(度)
CAMERA_DISTANCE = 8.0
ARMATURE_NAME = "Armature"
SKIN_MISS = 1.0e-4    # 骨で動かした形と、計算した形との、許す差(頭の高さに対する比。単精度の丸めのぶん)


def _linear(color: str) -> tuple[float, float, float, float]:
    return (*(srgb_to_linear(int(color[i: i + 2], 16) / 255) for i in (1, 3, 5)), 1.0)


def _dial(name: str, socket: str, node: str) -> tuple[bpy.types.NodeTree, bpy.types.Node]:
    """値を1か所で持つノードの部品と、その値のノード。材質はどれもこの部品を使うので、ここの値を変えれば全部に効く."""
    group = bpy.data.node_groups.new(name, "ShaderNodeTree")
    group.outputs.new(socket, "Value")
    value, out = group.nodes.new(node), group.nodes.new("NodeGroupOutput")
    group.links.new(value.outputs[0], out.inputs[0])
    return group, value


def _toon(name: str, spec: dict, textures: dict[str, str], light: bpy.types.NodeTree, flush: bpy.types.NodeTree) -> bpy.types.Material:
    """材質。light は光の来る向き、flush は頬に足す赤みの強さを持つノードの部品."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.use_backface_culling = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()

    def picture(texture: str) -> bpy.types.Node:
        node = nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(textures[texture], check_existing=True)
        node.image.alpha_mode = "CHANNEL_PACKED"  # 透明度には影の割合が入る。透けの指定として色に掛けさせない
        return node

    if "texture" in spec:
        source = picture(spec["texture"])
    else:
        source = nodes.new("ShaderNodeRGB")
        source.outputs[0].default_value = _linear(spec["color"])
    emit, out = nodes.new("ShaderNodeEmission"), nodes.new("ShaderNodeOutputMaterial")
    links.new(emit.outputs[0], out.inputs[0])
    if spec.get("flat"):
        links.new(source.outputs[0], emit.inputs[0])
        return material

    def math_node(operation: str, a: bpy.types.NodeSocket, b: bpy.types.NodeSocket) -> bpy.types.NodeSocket:
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        links.new(a, node.inputs[0])
        links.new(b, node.inputs[1])
        return node.outputs[0]

    def dot(a: bpy.types.NodeSocket, b: bpy.types.NodeSocket) -> bpy.types.NodeSocket:
        node = nodes.new("ShaderNodeVectorMath")
        node.operation = "DOT_PRODUCT"
        links.new(a, node.inputs[0])
        links.new(b, node.inputs[1])
        return node.outputs["Value"]

    def above(value: bpy.types.NodeSocket, edge: float, soft: float) -> bpy.types.NodeSocket:
        """value が edge を超えた所で 1(soft の幅でぼかす)."""
        node = nodes.new("ShaderNodeMapRange")
        node.interpolation_type = "SMOOTHSTEP"
        node.inputs["From Min"].default_value, node.inputs["From Max"].default_value = edge - soft, edge + soft
        links.new(value, node.inputs["Value"])
        return node.outputs[0]

    def paint_over(amount: bpy.types.NodeSocket, under: bpy.types.NodeSocket | str, over: bpy.types.NodeSocket | str) -> bpy.types.NodeSocket:
        node = nodes.new("ShaderNodeMixRGB")
        links.new(amount, node.inputs[0])
        for socket, color in zip(node.inputs[1:3], (under, over)):
            if isinstance(color, str):
                socket.default_value = _linear(color)
            else:
                links.new(color, socket)
        return node.outputs[0]

    surface, toward, mark = (nodes.new(f"ShaderNode{kind}") for kind in ("NewGeometry", "Group", "Attribute"))
    toward.node_tree = light
    mark.attribute_name = SHADE_ATTRIBUTE
    normal = surface.outputs["Normal"]
    lit = above(math_node("SUBTRACT", dot(normal, toward.outputs[0]), mark.outputs["Fac"]), spec.get("edge", SHADE_EDGE), spec.get("soft", SHADE_SOFT))
    shade = spec.get("shade")
    if "shade_texture" in spec:  # 影の色も絵で持つ材質では、色の絵の透明度が、光の向きによらない影(0 が影)になる
        shade = picture(spec["shade_texture"]).outputs[0]
        lit = math_node("MINIMUM", lit, source.outputs["Alpha"])
    color = paint_over(lit, shade, source.outputs[0])
    if "flush" in spec:  # 赤みを足す範囲は、色の絵の透明度(1 - 濃さ)に入っている
        strength, bare = nodes.new("ShaderNodeGroup"), nodes.new("ShaderNodeMath")
        strength.node_tree = flush
        bare.operation, bare.inputs[0].default_value = "SUBTRACT", 1.0
        links.new(source.outputs["Alpha"], bare.inputs[1])
        color = paint_over(math_node("MULTIPLY", bare.outputs[0], strength.outputs[0]), color, spec["flush"])
    links.new(color, emit.inputs[0])
    if "rim" in spec:
        split, mask = nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeOutputAOV")
        links.new(normal, split.inputs[0])
        mask.name = RIM_MASK
        links.new(math_node("MULTIPLY", above(split.outputs["Z"], spec["rim"], RIM_SOFT), lit), mask.inputs["Value"])
    return material


def _rim_light(scene: bpy.types.Scene, color: str) -> bpy.types.Node:
    """輪郭のすぐ内側を、一定の幅で光らせる合成。幅(画素)は、返したノードの distance に負の数で入れる.

    面の向きで決めると、丸みのゆるい所ほど幅が広がる。設定画の縁の光はどこも同じ幅なので、描き終えた絵の輪郭からの距離で決める。
    どこが光るか(材質の rim)は、材質が RIM_MASK の層に書き出す。
    """
    mask = scene.view_layers[0].aovs.add()
    mask.name, mask.type = RIM_MASK, "VALUE"
    scene.use_nodes = True
    nodes, links = scene.node_tree.nodes, scene.node_tree.links
    nodes.clear()
    layers, shrink, edge, amount, mix, out = (nodes.new(f"CompositorNode{kind}") for kind in ("RLayers", "DilateErode", "MapRange", "Math", "MixRGB", "Composite"))
    shrink.mode, shrink.falloff = "FEATHER", "LINEAR"  # 輪郭で 0、distance だけ内側で 1 になる
    links.new(layers.outputs["Alpha"], shrink.inputs[0])
    links.new(shrink.outputs[0], edge.inputs["Value"])
    for name, value in (("From Min", 1.0), ("From Max", RIM_FEATHER), ("To Min", 0.0), ("To Max", 1.0)):
        edge.inputs[name].default_value = value
    edge.use_clamp = True
    amount.operation = "MULTIPLY"
    links.new(edge.outputs[0], amount.inputs[0])
    links.new(layers.outputs[RIM_MASK], amount.inputs[1])
    links.new(amount.outputs[0], mix.inputs[0])
    links.new(layers.outputs["Image"], mix.inputs[1])
    mix.inputs[2].default_value = _linear(color)
    links.new(mix.outputs[0], out.inputs[0])
    return shrink


def _veil(name: str, color: str, amount: float) -> bpy.types.Material:
    """手前の物にうっすら重ねる色(髪に透ける眉)."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.use_backface_culling = True
    material.blend_method = "BLEND"
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()
    clear, emit, mix, out = (nodes.new(f"ShaderNode{kind}") for kind in ("BsdfTransparent", "Emission", "MixShader", "OutputMaterial"))
    emit.inputs[0].default_value = _linear(color)
    mix.inputs[0].default_value = amount
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(emit.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs[0])
    return material


def _line_material(color: str) -> bpy.types.Material:
    material = bpy.data.materials.new("Line")
    material.use_nodes = True
    material.use_backface_culling = True
    nodes = material.node_tree.nodes
    nodes.clear()
    emit, out = nodes.new("ShaderNodeEmission"), nodes.new("ShaderNodeOutputMaterial")
    emit.inputs[0].default_value = _linear(color)
    material.node_tree.links.new(emit.outputs[0], out.inputs[0])
    return material


def _add_shapes(obj: bpy.types.Object, verts: np.ndarray, shapes: dict[str, np.ndarray]) -> None:
    """表情などの形の違いを、シェイプキーにする。動かない形は付けない."""
    moving = {name: moves for name, moves in shapes.items() if np.abs(moves).max() > SAME_SPOT}
    if moving:
        obj.shape_key_add(name="Basis", from_mix=False)
    for name, moves in moving.items():
        obj.shape_key_add(name=name, from_mix=False).data.foreach_set("co", (verts + moves).astype("f").ravel())


def _add(part: Part, material: bpy.types.Material, line: bpy.types.Material, width: float) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(part.name)
    mesh.from_pydata(part.verts.tolist(), [], part.faces.tolist())
    if mesh.validate(verbose=False):
        raise ValueError(f"{part.name}: メッシュに不正な箇所があり、Blender が修正した")
    mesh.update()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    if part.uvs is not None:
        layer = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            layer.data[loop.index].uv = part.uvs[loop.vertex_index]
    shade = mesh.attributes.new(SHADE_ATTRIBUTE, "FLOAT", "POINT")
    if part.shade is not None:
        shade.data.foreach_set("value", part.shade.astype("f").tolist())
    if part.normals is not None:
        mesh.use_auto_smooth = True
        mesh.normals_split_custom_set_from_vertices([Vector(n) for n in part.normals.tolist()])
    obj = bpy.data.objects.new(part.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(material)
    _add_shapes(obj, part.verts, part.shapes)
    if part.outline:
        verts, faces = part.outline_mesh(width)
        hull = bpy.data.meshes.new(part.name + "_Line")
        hull.from_pydata(verts.tolist(), [], faces.tolist())
        hull.update()
        hull.materials.append(line)
        shell = bpy.data.objects.new(hull.name, hull)
        shell.parent = obj
        bpy.context.scene.collection.objects.link(shell)
        _add_shapes(shell, verts, part.shapes)  # 輪郭線の面は、本体と同じ頂点の並びなので、同じだけ動かせば付いてくる
    return obj


def _armature(skeleton: dict) -> bpy.types.Object:
    """骨を組む。skeleton は {"names", "parents"(親の番号。無ければ -1), "heads", "tails"}."""
    data = bpy.data.armatures.new(ARMATURE_NAME)
    rig = bpy.data.objects.new(ARMATURE_NAME, data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")  # 骨は、編集モードでしか足せない
    made = []
    for name, parent, head, tail in zip(skeleton["names"], skeleton["parents"], skeleton["heads"], skeleton["tails"]):
        bone = data.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        bone.parent = made[parent] if parent >= 0 else None
        made.append(bone)
    bpy.ops.object.mode_set(mode="OBJECT")
    lost = set(skeleton["names"]) - {bone.name for bone in data.bones}
    if lost:
        raise ValueError(f"骨 {sorted(lost)} が組めていない(長さ 0 の骨は、Blender が消す)")
    return rig


def _bind(obj: bpy.types.Object, part: Part, rig: bpy.types.Object, names: list[str]) -> None:
    """部品(と輪郭線)を骨に付ける。どちらも頂点の並びは part と同じ."""
    groups = {}
    for vertex, (bones, weights) in enumerate(zip(part.bones.tolist(), part.weights.tolist())):
        for bone, weight in zip(bones, weights):
            if weight > 0.0:
                if bone not in groups:
                    groups[bone] = obj.vertex_groups.new(name=names[bone])
                groups[bone].add([vertex], weight, "REPLACE")
    modifier = obj.modifiers.new(ARMATURE_NAME, "ARMATURE")
    modifier.object = rig


def _strike(rig: bpy.types.Object, skeleton: dict, moves: np.ndarray) -> None:
    """骨を動かす。moves は、素立ちの位置を動いた後の位置へ移す行列(骨の数, 4, 4)."""
    rest = [rig.data.bones[name].matrix_local for name in skeleton["names"]]
    now = [Matrix(move.tolist()) @ before for move, before in zip(moves, rest)]
    for i, (name, parent) in enumerate(zip(skeleton["names"], skeleton["parents"])):
        own_rest = rest[parent].inverted() @ rest[i] if parent >= 0 else rest[i]
        own_now = now[parent].inverted() @ now[i] if parent >= 0 else now[i]
        rig.pose.bones[name].matrix_basis = own_rest.inverted() @ own_now


def _farthest_apart(parts: list[Part], made: dict[str, list[bpy.types.Object]], moves: np.ndarray) -> float:
    """Blender が骨で動かした頂点と、rig.py の式で動かした頂点の、離れ具合の最大。違えば、動きを解いた形と、描かれる形が違うことになる."""
    graph, worst = bpy.context.evaluated_depsgraph_get(), 0.0
    for part in parts:
        mesh = made[part.name][0].evaluated_get(graph).data
        there = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", there)
        worst = max(worst, float(np.abs(there.reshape(-1, 3) - skinned(part.verts, part.bones, part.weights, moves)).max()))
    return worst


def main() -> tuple[bool, str]:
    job = json.loads(Path(script_args()[0]).read_text(encoding="utf-8"))
    purge_scene()
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.eevee.taa_render_samples = 32

    light, light_value = _dial("Light", "NodeSocketVector", "ShaderNodeCombineXYZ")
    flush, flush_value = _dial("Flush", "NodeSocketFloat", "ShaderNodeValue")
    materials = {name: _toon(name, spec, job["textures"], light, flush) for name, spec in job["materials"].items()}
    line = _line_material(job["line"]["color"])
    rim = _rim_light(scene, job["rim"]["color"])
    parts = load_parts(job["parts"])
    skeleton, stances = job["skeleton"], {name: np.load(path) for name, path in job["stances"].items()}  # stances は {絵の名前: 姿勢ごとの骨の動き}
    rig = _armature(skeleton) if skeleton else None
    straight = np.repeat(np.eye(4)[None], len(skeleton["names"]), axis=0) if rig else None
    seen_through = []  # (髪に透ける眉の物, それが付いている骨の番号)
    made = {}  # {部品の名前: その部品の物(本体・輪郭線・髪に透ける分)}
    for part in parts:
        obj = _add(part, materials[part.material], line, job["line"]["width"])
        made[part.name] = [obj, *obj.children]
        through = job["materials"][part.material].get("through")
        if through:
            veil = bpy.data.objects.new(part.name + "_Through", obj.data.copy())
            veil.data.materials[0] = _veil(veil.name, through["color"], through["amount"])
            scene.collection.objects.link(veil)
            seen_through.append((veil, int(part.bones[0, 0]) if rig else None))
            made[part.name].append(veil)
        if rig:
            for each in made[part.name]:
                _bind(each, part, rig, skeleton["names"])
            obj.parent = rig

    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.type = "ORTHO"
    scene.collection.objects.link(camera)
    scene.camera = camera

    def moved(view: dict) -> np.ndarray | None:
        """その絵での、骨の動き。姿勢が書いてなければ素立ち."""
        if "stance" not in view:
            return straight
        name, number = view["stance"]
        return stances[name][number]

    def face(view: dict) -> None:
        """カメラと、向きに合わせて動く物(光・縁の光の幅・髪に透ける眉)を、その向きに合わせる."""
        yaw, pitch = math.radians(view["yaw"]), math.radians(view["pitch"])
        right = Vector((math.cos(yaw), math.sin(yaw), 0))
        back = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))  # 見ている所からカメラへ向かう向き
        camera.location = right * view["aim"][0] + Vector((0, 0, view["aim"][1])) + back * CAMERA_DISTANCE
        turn = Quaternion(back, math.radians(-view["roll"]))
        camera.rotation_euler = (turn @ Euler((math.pi / 2 - pitch, 0, yaw)).to_quaternion()).to_euler()
        camera.data.ortho_scale = view["span"]
        rim.distance = -round(job["rim"]["width"] * max(view["size"]) / view["span"])
        for veil, bone in seen_through:
            # 平行投影なので、カメラのほうへ動かしても見える位置は変わらず、手前の髪だけを越える。
            # 骨は、物を動かした後の位置ごと回す。頭が傾いているときは、回った後にカメラのほうを向くよう、先に逆へ回しておく
            turned = Matrix(moved(view)[bone, :3, :3].tolist()).inverted() if rig else Matrix.Identity(3)
            veil.location = turned @ back * THROUGH_REACH
        tilt = [math.radians(a) for a in LIGHT_ANGLE]
        # 設定画はどの向きも同じ側から光が当たる。設定画に無い反対側の向きでは、光も反対へ振る(そのままだと、横顔が後ろから照らされて全部影になる)
        swing = tilt[2] if yaw >= 0.0 else -tilt[2]
        toward = Euler((tilt[0], tilt[1], yaw + swing)).to_matrix() @ Vector((0, 0, 1))
        for socket, value in zip(light_value.inputs, toward):
            socket.default_value = value
        scene.render.resolution_x, scene.render.resolution_y = view["size"]

    def show(names: list[str] | None) -> None:
        """names の部品だけを描く。None なら全部."""
        for name, objects in made.items():
            for obj in objects:
                obj.hide_render = names is not None and name not in names

    def wear(expression: dict) -> None:
        """表情を付ける。書いてない形の強さは 0."""
        for obj in (obj for objects in made.values() for obj in objects if obj.data.shape_keys):
            for key in obj.data.shape_keys.key_blocks[1:]:
                key.value = expression.get("shapes", {}).get(key.name, 0.0)
        flush_value.outputs[0].default_value = expression.get("blush", 0.0)

    for name, (sample, *_) in stances.items():
        # 形を解いた側と、描く側・FBX へ渡す側とで、骨の付き方の計算が同じことを、1つの姿勢で確かめる
        _strike(rig, skeleton, sample)
        apart = _farthest_apart(parts, made, sample)
        if apart > SKIN_MISS:
            raise ValueError(f"{name}: 骨で動かした形が、計算した形と {apart:.5f} ずれている")
    if rig:
        _strike(rig, skeleton, straight)

    struck = None  # いま取っている姿勢。None は素立ち
    for view in job["views"]:
        if view.get("stance") != struck:  # 同じ姿勢を続けて描くときは、動かし直さない
            struck = view.get("stance")
            _strike(rig, skeleton, moved(view))
        face(view)
        wear(view)
        show(view.get("only"))
        scene.render.filepath = view["path"]
        bpy.ops.render.render(write_still=True)
        if not Path(view["path"]).exists():
            raise RuntimeError(f"{view['path']} が描かれていない")
    show(None)
    wear({})
    if job["blend"]:
        if rig:
            _strike(rig, skeleton, straight)
        face(job["views"][0])  # 最後に描いた向きのままだと、開いて正面から見たときに影になる
        for veil, _ in seen_through:
            veil.hide_viewport = True  # 正面のカメラの手前へずらした眉なので、画面で回すと、顔の前に浮いて見える(レンダーには出る)
        bpy.ops.wm.save_as_mainfile(filepath=job["blend"])
    return True, f"部品 {len(parts)}・絵 {len(job['views'])}"


run_main(main, "[STAGE-OK]", "[STAGE-NG]")
