"""画像(テクスチャ)の保存と、画像を貼った材質.

出典: SOLDUSK の body_rig.py(save_image・マスクの扱い)と PandoraJack の character_rig.py(make_material)。2026-10-07 に移植。
"""

from __future__ import annotations

import bpy
import numpy as np

from blender.materials import principled_node

# 画像を貼った材質の既定のつやの無さ(元の値)
DEFAULT_ROUGHNESS: float = 0.85


def save_image(rgba: np.ndarray, path: str, name: str, non_color: bool = False) -> bpy.types.Image:
    """numpy の (H, W, 4) 配列(sRGB)を PNG として保存する.

    `bpy.data.images.new()` が作るのはバイト画像で、pixels に書いた値はカラースペース変換を経ずにそのまま PNG のバイトになる。
    non_color はマスク画像のとき(色ではなく数値なので、sRGB として解釈されるとずれる)。

    **カラースペースは pixels を入れる前に決める。** あとから変えるとバッファが作り直されて**中身がゼロになる**
    (SOLDUSK の LESSONS: マスクが真っ黒になり、エラーも警告も出なかった)。
    """
    height, width = rgba.shape[0], rgba.shape[1]
    image = bpy.data.images.new(name, width=width, height=height, alpha=True)
    if image.name != name:
        raise ValueError(f"画像の名前が '{image.name}' になった(同名が残っている)")
    if non_color:
        image.colorspace_settings.name = "Non-Color"
    image.pixels = rgba.reshape(-1)
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    return image


def load_pixels(path: str) -> np.ndarray:
    """描いた画像を (H, W, 4) の配列で読む(上の行から。値はファイルのまま)."""
    image = bpy.data.images.load(path)
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(height, width, 4)[::-1]


def save_pixels(rgba: np.ndarray, path: str, name: str) -> None:
    """上の行から並んだ (H, W, 4) の配列を PNG に書き、画像のデータは残さない(材質に貼る画像は save_image)."""
    height, width = rgba.shape[0], rgba.shape[1]
    image = bpy.data.images.new(name, width=width, height=height, alpha=True)
    # Blender の画素は下の行から並ぶ。大きなシートでも待たないよう、1つずつの代入ではなく foreach_set でまとめて渡す
    image.pixels.foreach_set(np.ascontiguousarray(rgba[::-1], dtype=np.float32).reshape(-1))
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def create_textured_material(name: str, image: bpy.types.Image, roughness: float = DEFAULT_ROUGHNESS) -> bpy.types.Material:
    """画像をベースカラーに繋いだ材質を作る。FBX には画像の参照が入る(書き出しの path_mode=RELATIVE で相対パス)."""
    material = bpy.data.materials.new(name)
    if material.name != name:
        raise ValueError(f"材質の名前が '{material.name}' になった(同名が残っている)")
    material.use_nodes = True
    bsdf = principled_node(material)
    bsdf.inputs["Roughness"].default_value = roughness
    texture = material.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    material.node_tree.links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
    material.node_tree.nodes.active = texture  # Workbench はアクティブな画像ノードを表示する
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    material.diffuse_color = (1.0, 1.0, 1.0, 1.0)
    return material
