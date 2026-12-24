"""実例: PandoraJack のプロジェクト共通の定義(材質の表・大きさの基準).

同じフォルダの model_defs.py(小物)と character_defs.py(4人)が、このファイルの値を共有する(ツールが自分で読む)
(例: Leather はキャラクターのサンダル、Gold は帯の材質。小物と同じ表に置き、Unity で1つにまとまっても値が食い違わないようにする)。
出典: PandoraJack の Tools/AssetGen/model_spec.py(材質。元はリニア値だったので sRGB に変換した。往復の誤差 1e-4 未満)・
character/body_spec.py(全高)。
"""

from __future__ import annotations

from craft_api import Material

# 大きさの基準: キャラクターの全高(m)。3.65頭身のデフォルメ体型
REFERENCE_HEIGHT = 1.704

# 雰囲気: ダークなギリシャ神話風。大理石・金・深い赤。カードの象牙色と紺の裏面が映えるよう、卓面のラシャは深い赤にする
MATERIALS: dict[str, Material] = {
    "Gold": Material((0.9212, 0.8095, 0.5064), metallic=1.00, smoothness=0.70),
    "Leather": Material((0.3656, 0.2209, 0.1177), metallic=0.00, smoothness=0.15),  # キャラクターのサンダル
    "Marble": Material((0.9357, 0.9261, 0.9013), metallic=0.00, smoothness=0.75),
    "BoxWood": Material((0.3318, 0.2478, 0.2209), metallic=0.00, smoothness=0.55),  # 黒檀
    "BoxInner": Material((0.5064, 0.2717, 0.5657), metallic=0.00, smoothness=0.20),  # 箱の内側。Unity で発光させる想定
    "BoxKeyhole": Material((0.1517, 0.1517, 0.1517), metallic=0.00, smoothness=0.10),
    "ChairWood": Material((0.4366, 0.3318, 0.2478), metallic=0.00, smoothness=0.45),  # 椅子。箱より明るい木
    "TableFelt": Material((0.6097, 0.2478, 0.2934), metallic=0.00, smoothness=0.05),  # 深い赤のラシャ
    "FloorLight": Material((0.8962, 0.8808, 0.8543), metallic=0.00, smoothness=0.70),  # 床の市松(明)
    "FloorDark": Material((0.4366, 0.4236, 0.4731), metallic=0.00, smoothness=0.70),  # 床の市松(暗)
    "Wall": Material((0.7084, 0.6726, 0.6343), metallic=0.00, smoothness=0.15),  # 砂岩
    "WallFrieze": Material((0.5657, 0.2717, 0.2934), metallic=0.00, smoothness=0.20),  # 壁上部の帯。雷文を貼る想定
    "Ceiling": Material((0.3811, 0.3656, 0.4236), metallic=0.00, smoothness=0.10),
}
