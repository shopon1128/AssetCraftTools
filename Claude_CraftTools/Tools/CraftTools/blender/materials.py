"""材質の作成.

定義ファイルの色は sRGB(画面で見る色)で書き、ここで1回だけリニアに変換して Blender に入れる。
変換を2か所でやると二重にかかって色が沈む(3DModelCreater の技術.md「色空間の二重変換」)。
"""

from __future__ import annotations

import bpy

from common.material import Material

# sRGB の伝達関数の定数(IEC 61966-2-1)
_SRGB_LINEAR_KNEE = 0.04045
_SRGB_LINEAR_SLOPE = 12.92
_SRGB_GAMMA = 2.4
_SRGB_OFFSET = 0.055


def srgb_to_linear(value: float) -> float:
    """sRGB の 0〜1 を、Blender の材質が持つリニアの値に直す."""
    if value <= _SRGB_LINEAR_KNEE:
        return value / _SRGB_LINEAR_SLOPE
    return ((value + _SRGB_OFFSET) / (1.0 + _SRGB_OFFSET)) ** _SRGB_GAMMA


def principled_node(material: bpy.types.Material) -> bpy.types.Node:
    """Principled BSDF を**種類で**探す.

    ノードの名前("Principled BSDF")は、Blender の UI が日本語だと翻訳されて見つからなくなる
    (run.sh の --factory-startup でも防いでいるが、名前に頼らない書き方をしておく)。
    """
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            return node
    raise ValueError(f"{material.name}: Principled BSDF が無い")


def create_material(name: str, spec: Material) -> bpy.types.Material:
    """材質を1つ作る。FBX には Principled BSDF の色・金属らしさが入り、Unity はそれを取り込む."""
    material = bpy.data.materials.new(name)
    if material.name != name:
        raise ValueError(f"材質の名前が '{material.name}' になった(同名が残っている。purge_scene を先に呼ぶ)")
    material.use_nodes = True
    linear = tuple(srgb_to_linear(c) for c in spec.color)
    bsdf = principled_node(material)
    bsdf.inputs["Base Color"].default_value = (*linear, 1.0)
    bsdf.inputs["Metallic"].default_value = spec.metallic
    bsdf.inputs["Roughness"].default_value = 1.0 - spec.smoothness
    if spec.emission > 0.0:
        bsdf.inputs["Emission"].default_value = (*linear, 1.0)
        bsdf.inputs["Emission Strength"].default_value = spec.emission
    material.diffuse_color = (*linear, 1.0)  # Workbench のプレビューはこちらを見る
    return material


def create_materials(table: dict[str, Material]) -> dict[str, bpy.types.Material]:
    """材質の表(MATERIALS)をすべて作る."""
    return {name: create_material(name, spec) for name, spec in table.items()}
