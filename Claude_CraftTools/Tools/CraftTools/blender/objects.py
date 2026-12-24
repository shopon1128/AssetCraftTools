"""MeshData(bpy なしで組んだ形)を Blender のオブジェクトにする.

手順ごとに関数を分けてある(メッシュ・材質・滑らかさ・UV・取り付け位置)。変形しない物は create_object で全部まとめて作り、
キャラクターなどは必要な関数だけを組み合わせて使う。
"""

from __future__ import annotations

import bpy

from mesh.data import SMOOTH_ANGLE, MeshData

# 自動で付ける UV の縮尺。1m = UV の 1。後から石目や木目のテクスチャを繰り返し貼れるようにするため
UV_METERS_PER_UNIT: float = 1.0

# 取り付け位置(空のオブジェクト)の表示の大きさ(m)。Blender で見るときだけのもの
POINT_DISPLAY_SIZE: float = 0.03

# 面の法線がいちばん近い軸 → UV に使う2軸
_UV_AXES: dict[int, tuple[int, int]] = {0: (1, 2), 1: (0, 2), 2: (0, 1)}


def new_mesh_object(data: MeshData, parent: bpy.types.Object | None = None) -> bpy.types.Object:
    """頂点と面だけのオブジェクトを作り、シーンに置く(名前は data.name。重なったら止める)."""
    mesh = bpy.data.meshes.new(data.name)
    mesh.from_pydata([list(v) for v in data.verts], [], [list(f) for f in data.faces])
    if mesh.validate(verbose=False):
        raise ValueError(f"{data.name}: メッシュに不正な箇所があり、Blender が修正した(形の組み立てを見直す)")
    mesh.update()
    obj = bpy.data.objects.new(data.name, mesh)
    bpy.context.collection.objects.link(obj)
    if obj.name != data.name:
        raise ValueError(f"オブジェクト名が '{obj.name}' になった(同名が残っている)")
    obj.parent = parent
    obj.location = data.location
    return obj


def assign_materials(obj: bpy.types.Object, data: MeshData, materials: dict[str, bpy.types.Material], order: list[str]) -> None:
    """材質スロットに「使っている材質を order(MATERIALS)の順」で入れ、面ごとに割り当てる。Unity 側もこの順で差し替えられる."""
    used = data.used_materials(order)
    for material_name in used:
        obj.data.materials.append(materials[material_name])
    slot = {name: index for index, name in enumerate(used)}
    for polygon, material_name in zip(obj.data.polygons, data.materials):
        polygon.material_index = slot[material_name]


def assign_smoothing(obj: bpy.types.Object, data: MeshData, angle: float = SMOOTH_ANGLE) -> None:
    """面ごとの滑らかさを入れ、angle(ラジアン)より急な角は立てる."""
    for polygon, smooth in zip(obj.data.polygons, data.smooth):
        polygon.use_smooth = smooth
    obj.data.use_auto_smooth = True  # Blender 4.1 で廃止(blender/__init__.py で 4.1 以降は止めている)
    obj.data.auto_smooth_angle = angle


def assign_uvs(obj: bpy.types.Object, data: MeshData) -> None:
    """UV を付ける。data.uvs で指定された面はその値、指定の無い面は面の向きに近い軸の平面へ投影する(1m = 1)."""
    mesh = obj.data
    layer = mesh.uv_layers.new(name="UVMap")
    for polygon, face_uv in zip(mesh.polygons, data.uvs):
        if face_uv is not None:
            for corner, loop_index in enumerate(polygon.loop_indices):
                layer.data[loop_index].uv = face_uv[corner]
            continue
        n = polygon.normal
        axis = max(range(3), key=lambda i: abs(n[i]))
        u_axis, v_axis = _UV_AXES[axis]
        for loop_index in polygon.loop_indices:
            co = mesh.vertices[mesh.loops[loop_index].vertex_index].co
            layer.data[loop_index].uv = (co[u_axis] / UV_METERS_PER_UNIT, co[v_axis] / UV_METERS_PER_UNIT)


def add_points(obj: bpy.types.Object, data: MeshData) -> None:
    """取り付け位置を空のオブジェクトとして子に付ける。FBX では中身の無いノード、Unity では空の GameObject になる."""
    for point_name, position in data.points.items():
        empty = bpy.data.objects.new(point_name, None)
        empty.empty_display_type = "PLAIN_AXES"
        empty.empty_display_size = POINT_DISPLAY_SIZE
        bpy.context.collection.objects.link(empty)
        if empty.name != point_name:
            raise ValueError(f"取り付け位置の名前が '{empty.name}' になった(同じ名前がモデル内に2つある)")
        empty.parent = obj
        empty.location = position


def create_object(data: MeshData, materials: dict[str, bpy.types.Material], material_order: list[str],
                  parent: bpy.types.Object | None = None, smooth_angle: float = SMOOTH_ANGLE) -> bpy.types.Object:
    """変形しない物のオブジェクトを、子と取り付け位置も含めて作る。根のオブジェクトを返す."""
    obj = new_mesh_object(data, parent)
    assign_materials(obj, data, materials, material_order)
    assign_smoothing(obj, data, smooth_angle)
    assign_uvs(obj, data)
    add_points(obj, data)
    for child in data.children:
        create_object(child, materials, material_order, obj, smooth_angle)
    return obj


def descendants(obj: bpy.types.Object) -> list[bpy.types.Object]:
    """自分と子孫を、親が先の順で返す."""
    result = [obj]
    for child in obj.children:
        result += descendants(child)
    return result
