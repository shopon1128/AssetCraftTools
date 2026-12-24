"""このプロジェクト共通の定義(材質の表・大きさの基準).

置き場所: Tools/CraftData/project_defs.py(ひな形は Tools/CraftTools/templates/project_defs.py)。
モデル・キャラクターなど、すべての定義ファイルがここを import して同じ値を使う。
Unity は同じ名前の材質を1つにまとめるので、材質を定義ごとに別々に持つと、どちらかの色が黙って負ける。

見た目の方針:
    (絵柄・頭身・デフォルメの度合い・色の雰囲気。例: 「3.4頭身のデフォルメ・ローポリ。くすんだ色、金属は暗め」)
"""

from __future__ import annotations

from craft_api import Material

# 大きさの基準(m)。キャラクターの身長。プレビューで横に同じ高さの棒を立て、大きさの釣り合いを見る。決まっていなければ None
REFERENCE_HEIGHT: float | None = None

# 材質。色は sRGB(画面で見る色)の 0〜1。FBX の材質スロットはこの順になる(後から並びを変えない)
MATERIALS: dict[str, Material] = {}
