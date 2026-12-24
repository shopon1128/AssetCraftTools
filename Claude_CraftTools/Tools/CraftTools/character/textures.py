"""顔テクスチャへの色の焼き込みと、単色テクスチャ(bpy なし。numpy を使う).

出典: PandoraJack の Tools/AssetGen/character/character_rig.py の bake_face / solid_rgba(2026-10-07 移植)。計算は元のまま。

顔テクスチャ(character.face)の肌は白・虹彩は灰色で描かれ、別画像のマスク(R=肌 / G=虹彩)を持つ。
- 固定キャスト: 人物の肌と目の色を焼き込んだ画像だけを使う
- 体格可変: 既定の色を焼き込んだ画像と、マスクの両方を書き出す(後から Unity のシェーダーで色を変えられるように)
色はすべて sRGB のまま扱う(PNG のバイトにそのまま入る。リニアに直すと二重変換で暗く濁る)。
"""

from __future__ import annotations

import numpy as np

from character.face import FaceCanvas
from character.face_spec import COLOR

# 肌の単色テクスチャの一辺(px)。単色なので小さくてよい
SKIN_TEX_SIZE: int = 8


def bake_face(canvas: FaceCanvas, skin: tuple[float, float, float], iris: tuple[float, float, float]) -> np.ndarray:
    """顔テクスチャ(sRGB の (H, W, 4))に肌と目の色を焼き込む.

    - 肌マスク(R)のぶんだけ肌の色を掛ける
    - 虹彩マスク(G)のぶんだけ、灰色の明るさを保ったまま目の色に置き換える
    """
    base = canvas.base_color_rgba()
    mask = canvas.mask_rgba()
    rgb = base[:, :, :3]
    skin_mask = mask[:, :, 0:1]
    iris_mask = mask[:, :, 1:2]

    # 虹彩の灰色(face_spec の "iris")を 1 とみなして、目の色で塗り直す
    iris_gray = COLOR["iris"][0]
    iris_rgb = np.clip(rgb / iris_gray * np.array(iris, dtype=np.float32), 0.0, 1.0)
    rgb = rgb * (1.0 - iris_mask) + iris_rgb * iris_mask
    rgb = rgb * (1.0 - skin_mask + skin_mask * np.array(skin, dtype=np.float32))

    result = np.ones_like(base)
    result[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    return result


def solid_rgba(color: tuple[float, float, float]) -> np.ndarray:
    """単色の小さなテクスチャ(sRGB)。肌を顔テクスチャと同じく画像で塗り、境目の色をそろえるために使う."""
    rgba = np.ones((SKIN_TEX_SIZE, SKIN_TEX_SIZE, 4), dtype=np.float32)
    rgba[:, :, :3] = np.array(color, dtype=np.float32)
    return rgba
