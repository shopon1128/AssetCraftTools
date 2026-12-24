"""このプロジェクトのドット絵(キャラ・敵・エフェクト・背景)の定義.

置き場所: Tools/CraftData/sprite_defs.py(ひな形は Tools/CraftTools/templates/sprite_defs.py)。書き出しは:
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py
組み立て関数・データは、このファイルと同じフォルダに別のモジュールとして置いてよい(手本の humanoid.py・jobs.py のように)。

絵の方針:
    (画面の解像度と表示の倍率・1コマの大きさ・向き(横向き / 8方向の見下ろし)・輪郭線の色・光の向き。
     例: 「640×360 を整数倍で表示。キャラは 48×48 の横向き、輪郭は (38, 26, 44)、光は右上から」)

要る絵の一覧(出来事・役 → シートの名前 → 中身 → コマ数・fps):
    (例: プレイヤーの待機 → characters/hero_idle → 呼吸で 1px 沈む → 4コマ・5fps・ループ)

書き方の手本: Tools/CraftTools/samples/myroguetd/(人型の型・部位リグの敵・エフェクト・つながる背景)
              Tools/CraftTools/samples/myplatformer/(文字列の頭 + 線の手足。色キーで描く)
              Tools/CraftTools/samples/gradient/(8方向の見下ろしの疑似3D・キャラに重ねるエフェクト・画面いっぱいの背景)
"""

from __future__ import annotations

# import は sprite_api からだけにする(ツールの更新で中のファイル構成が変わっても壊れないように)
from sprite_api import (  # noqa: F401
    Arc,
    Canvas,
    Color,
    Ellipse,
    Frame,
    Line,
    PartPose,
    Poly,
    RigDesign,
    RigPart,
    RigPose,
    RigStyle,
    Shading,
    ShapePainter,
    Sheet,
    fx,
    render_rig,
    tiles,
)

# 書き出すシートの並び。1枚 = 1つのアニメ(またはエフェクト・背景)。名前は出力先からの相対パス(拡張子なし)
SHEETS: list[Sheet] = []
