"""確認用のプレビュー画像を描く(Workbench・平行投影).

- **真上からの視点を必ず入れる。** 閉じ忘れた上端の穴は、正面・側面・背面からは見えない(3DModelCreater の LESSONS)
- **裏面を描かない。** 面の向きを間違えた部品はプレビューで消えて見えるので、すぐ気づける
- **大きさは真横から人と並べて判断する。** 斜めだと長物は遠近で縮んで見え、長さを誤る(SOLDUSK の武器モデル設計)。
  人の代わりに、指定した高さの棒を横に立てる
"""

from __future__ import annotations

import os

import bpy
from mathutils import Vector

from blender.materials import create_material
from common.material import Material
from mesh.parts import hexahedron

# 画像の大きさ(ピクセル)
PREVIEW_RESOLUTION: int = 640

# 被写体の外接箱に対する、写す範囲の余白の倍率
FRAME_MARGIN: float = 1.25

# カメラを置く距離(写す範囲に対する倍率)。平行投影なので見え方には効かず、被写体にめり込まない距離であればよい
CAMERA_DISTANCE: float = 3.0

# 真上から見るとき、カメラの上方向と視線が重ならないようにずらす量(m)
TOP_VIEW_NUDGE: float = 1.0e-3

# 大きさの目安の棒の太さ(m)と、被写体からの間隔(棒の高さに対する割合)
REFERENCE_BAR_WIDTH: float = 0.08
REFERENCE_BAR_GAP_RATIO: float = 0.15
REFERENCE_BAR_MATERIAL = Material((0.85, 0.55, 0.45), metallic=0.0, smoothness=0.0)

# 背景の色(リニア)
BACKGROUND: tuple[float, float, float] = (0.20, 0.22, 0.25)


def setup_render(resolution: int = PREVIEW_RESOLUTION, show_textures: bool = False) -> None:
    """形の確認が目的なので、軽くて陰影が分かりやすい Workbench を使う.

    show_textures を立てると画像(顔テクスチャなど)を表示する。画像の無い材質は材質の色のまま。
    """
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.color_type = "TEXTURE" if show_textures else "MATERIAL"
    shading.show_shadows = True
    shading.show_cavity = True  # 面の境目が見えるようにする
    shading.show_backface_culling = True
    if scene.world is None:
        scene.world = bpy.data.worlds.new("PreviewWorld")
    scene.world.color = BACKGROUND


def render_view(path: str, location: Vector, target: Vector, ortho_scale: float) -> None:
    """location から target を注視して、平行投影で1枚描く(カメラの向きは角度で書かず注視点から計算する)."""
    camera_data = bpy.data.cameras.new("PreviewCamera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = ortho_scale
    camera_data.clip_start = 0.001
    camera_data.clip_end = ortho_scale * CAMERA_DISTANCE * 4.0
    camera = bpy.data.objects.new("PreviewCamera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = location
    camera.rotation_euler = (target - location).to_track_quat("-Z", "Y").to_euler()

    bpy.context.scene.camera = camera
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)


def _scene_bounds() -> tuple[Vector, Vector]:
    """シーンの描画されるメッシュ(hide_render でないもの)のワールドでの外接箱."""
    points = [obj.matrix_world @ v.co for obj in bpy.data.objects
              if obj.type == "MESH" and not obj.hide_render for v in obj.data.vertices]
    low = Vector((min(p[i] for p in points) for i in range(3)))
    high = Vector((max(p[i] for p in points) for i in range(3)))
    return low, high


def _views(center: Vector, size: Vector) -> dict[str, tuple[Vector, float]]:
    """視点の名前 → (カメラの位置, 写す範囲)。正面は -Y、側面は +X(右手系で -Y を向く物の左側)から見る.

    写す範囲は、その視点から見える2軸の長いほう(斜めは対角線)で決める。全視点で最長の辺を使うと、
    斜めから見たときに対角線のぶん見切れる。
    """
    diagonal = size.length
    distance = diagonal * FRAME_MARGIN * CAMERA_DISTANCE
    return {
        "front": (center + Vector((0.0, -distance, 0.0)), max(size.x, size.z) * FRAME_MARGIN),
        "side": (center + Vector((distance, 0.0, 0.0)), max(size.y, size.z) * FRAME_MARGIN),
        "top": (center + Vector((0.0, TOP_VIEW_NUDGE, distance)), max(size.x, size.y) * FRAME_MARGIN),
        "quarter": (center + Vector((distance * 0.6, -distance * 0.6, distance * 0.45)), diagonal * FRAME_MARGIN),
        # 後ろから追うカメラのゲームでは、いちばん長く見るのが後ろ姿になる
        "back": (center + Vector((distance * 0.35, distance * 0.8, distance * 0.35)), diagonal * FRAME_MARGIN),
    }


def render_model(out_dir: str, name: str, reference_height: float | None, show_textures: bool = False) -> list[str]:
    """シーンにある描画対象のメッシュを**全部**、正面・側面・真上・斜め前・斜め後ろから描く。reference_height があれば、棒と並べた真横の図も描く.

    対象を受け取らずシーン全体を写すので、呼ぶ前にシーンを写したいものだけにしておく(build.py は描く前に作り直している)。
    """
    os.makedirs(out_dir, exist_ok=True)
    setup_render(show_textures=show_textures)
    low, high = _scene_bounds()
    center = (low + high) * 0.5
    written = []
    for view, (location, span) in _views(center, high - low).items():
        path = os.path.join(out_dir, f"{name}_{view}.png")
        render_view(path, location, center, span)
        written.append(path)

    if reference_height:
        written.append(_render_with_reference(out_dir, name, low, high, reference_height))
    return written


def _render_with_reference(out_dir: str, name: str, low: Vector, high: Vector, height: float) -> str:
    """被写体の後ろ(+Y 側)に高さ height の棒を床(Z=0)から立て、真横(+X)から描く.

    棒を前後(Y)にずらして立てるのは、真横から見たときに被写体と重ならずに並ぶようにするため。
    棒はプレビュー専用で FBX には入らない。
    """
    gap = height * REFERENCE_BAR_GAP_RATIO
    half = REFERENCE_BAR_WIDTH * 0.5
    x = (low.x + high.x) * 0.5
    y0 = high.y + gap
    y1 = y0 + REFERENCE_BAR_WIDTH
    rect = [(x - half, y0), (x + half, y0), (x + half, y1), (x - half, y1)]
    verts, faces = hexahedron(rect, 0.0, rect, height)
    mesh = bpy.data.meshes.new("PreviewReference")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(create_material("PreviewReference", REFERENCE_BAR_MATERIAL))
    bar = bpy.data.objects.new("PreviewReference", mesh)
    bpy.context.collection.objects.link(bar)

    low_all, high_all = _scene_bounds()
    center = (low_all + high_all) * 0.5
    span = max(high_all.y - low_all.y, high_all.z - low_all.z) * FRAME_MARGIN
    path = os.path.join(out_dir, f"{name}_scale.png")
    render_view(path, center + Vector((span * CAMERA_DISTANCE, 0.0, 0.0)), center, span)
    bpy.data.objects.remove(bar, do_unlink=True)
    return path
