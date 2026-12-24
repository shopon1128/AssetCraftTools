"""Blender(bpy)を使う共通処理。モデル・キャラクター・アニメーションの書き出しで共用する.

対象は Blender 3.4(README.md の「必要なもの」)。起動は blender/run.sh を通す。
"""

import sys

import bpy

# mesh.use_auto_smooth は Blender 4.1 で廃止された。それより新しい版では書き出しが途中で壊れるので、入口で止める
SUPPORTED_BELOW: tuple[int, int] = (4, 1)

if bpy.app.version[:2] >= SUPPORTED_BELOW:
    raise RuntimeError(
        f"Blender {bpy.app.version_string} は未対応(3.4 で確認。4.1 以降は mesh.use_auto_smooth が無い)。"
        "環境変数 BLENDER で 3.x の Blender を指定する"
    )


def script_args() -> list[str]:
    """Blender は '--' より後ろをスクリプトの引数として渡してくる。その部分だけを返す."""
    argv = sys.argv
    return argv[argv.index("--") + 1 :] if "--" in argv else []
