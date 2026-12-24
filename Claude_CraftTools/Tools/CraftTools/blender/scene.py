"""シーンの初期化."""

from __future__ import annotations

import bpy

# 毎回すべて消すデータの種類(bpy.data の属性名)。モデル・キャラクター・アニメーションで使うものを全部並べる。
# **残したまま同じ名前で作ると `Gold.001` や `Armature.001` になり、その名前で FBX に入る**(Unity で名前の対応が取れなくなる)。
# 参照が切れたものだけを消す方式では残るものがあるので、参照の有無にかかわらず消す
PURGED_DATA: tuple[str, ...] = (
    "objects", "meshes", "materials", "cameras", "lights", "armatures", "actions",
    "curves", "textures", "node_groups", "worlds",
)

# 画像のうち、Blender が自分で使っている種類。消すとエラーになるので残す
_KEEP_IMAGE_TYPES = {"RENDER_RESULT", "COMPOSITING"}


def purge_scene() -> None:
    """PURGED_DATA と画像(Blender が使う種類を除く)を、参照の有無にかかわらず全部消す."""
    for attr in PURGED_DATA:
        collection = getattr(bpy.data, attr)
        for item in list(collection):
            if attr == "objects":
                collection.remove(item, do_unlink=True)
            else:
                collection.remove(item)
    for image in list(bpy.data.images):
        if image.type not in _KEEP_IMAGE_TYPES:
            bpy.data.images.remove(image)
