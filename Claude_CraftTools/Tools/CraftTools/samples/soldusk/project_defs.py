"""実例: SOLDUSK のプロジェクト共通の定義(材質の表・大きさの基準).

同じフォルダの model_defs.py(武器)と character_defs.py(隊員)が、このファイルの値を共有する(ツールが自分で読む)。
隊員の服の色は ROSTER の色で塗るので、ここの材質は使わない。
出典: SOLDUSK の Tools/ModelGen/weapon_spec.py(材質)・キャラクターモデル設計.md(身長)。
"""

from __future__ import annotations

from craft_api import Material

# 大きさの基準: 素体の全高(m)。3.4頭身のデフォルメ・ローポリ。プレビューで横に同じ高さの棒を立てて釣り合いを見る
REFERENCE_HEIGHT = 1.60

# 材質。色は sRGB の 0〜1。武器は全部で共通の材質スロットを使う(戦場で1人1丁持つので、ドローコールをまとめるため)
MATERIALS: dict[str, Material] = {
    "WeaponMetal": Material((0.20, 0.21, 0.23), metallic=0.80, smoothness=0.45),  # 銃身・機関部。黒っぽい鋼
    "WeaponPolymer": Material((0.11, 0.11, 0.12), metallic=0.00, smoothness=0.30),  # 樹脂のフレーム・握り
    "WeaponWood": Material((0.40, 0.23, 0.12), metallic=0.00, smoothness=0.35),  # 木の銃床・被筒
    "WeaponBlade": Material((0.62, 0.64, 0.66), metallic=0.90, smoothness=0.55),  # 刃。明るい鉄
    "WeaponWrap": Material((0.28, 0.18, 0.11), metallic=0.00, smoothness=0.20),  # 柄に巻いた革
}
