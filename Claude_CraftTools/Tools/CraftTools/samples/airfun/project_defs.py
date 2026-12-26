"""実例: AirFun の共通の定義(材質の表・大きさの基準).

出典と書き出し方は同じフォルダの model_defs.py の冒頭。光る材質(emission)の手本でもある。以下は AirFun での元の説明。

すべての定義ファイルがここを import して同じ値を使う。
Unity は同じ名前の材質を1つにまとめるので、材質を定義ごとに別々に持つと、どちらかの色が黙って負ける。

見た目の方針:
    おもちゃっぽい、丸くて太めのデフォルメ。単色の塗り分けで、はっきりした原色寄り。
    舞台は空に浮かぶ島々。空の青・雲の白・島の緑に埋もれないよう、プレイヤーの機体は赤を主役にする。
    敵は紫と黄緑。色だけで敵味方が分かるようにし、赤とクリームは敵に使わない。
"""

from __future__ import annotations

from craft_api import Material

# キャラクターが出ないゲームなので、人の身長は基準にしない(機体の全長を基準にする。model_defs.py の冒頭)
REFERENCE_HEIGHT: float | None = None

# 材質。色は sRGB(画面で見る色)の 0〜1。FBX の材質スロットはこの順になる(後から並びを変えない)
MATERIALS: dict[str, Material] = {
    # --- プレイヤーの機体。本体とパーツで共有する ---
    "PlaneBody": Material((0.90, 0.24, 0.18), metallic=0.0, smoothness=0.55),
    "PlaneAccent": Material((0.97, 0.93, 0.84), metallic=0.0, smoothness=0.50),
    "PlaneTrim": Material((1.00, 0.74, 0.16), metallic=0.0, smoothness=0.50),
    "PlaneCanopy": Material((0.22, 0.62, 0.86), metallic=0.1, smoothness=0.90),
    "PlaneDark": Material((0.19, 0.22, 0.32), metallic=0.2, smoothness=0.45),
    "PlaneSteel": Material((0.66, 0.70, 0.76), metallic=0.5, smoothness=0.55),
    # 噴射口の奥
    "PlaneGlow": Material((1.00, 0.56, 0.14), metallic=0.0, smoothness=0.30, emission=1.5),
    # --- 敵機。プレイヤーの赤・クリームと見間違えないよう、紫を主役にし、目(風防)と噴射口だけを光らせる ---
    "EnemyBody": Material((0.44, 0.27, 0.66), metallic=0.0, smoothness=0.50),
    "EnemyDark": Material((0.17, 0.13, 0.27), metallic=0.0, smoothness=0.45),
    "EnemyGlow": Material((0.70, 0.95, 0.22), metallic=0.0, smoothness=0.60, emission=1.2),
    # --- 弾。淡い黄色だと白っぽい空に溶けるので、濃いオレンジにする ---
    "ShotGlow": Material((1.00, 0.36, 0.05), metallic=0.0, smoothness=0.30, emission=1.5),
    # --- 景色。機体(つやのあるプラスチック)と見分けがつくよう、つやを消す。
    #     崖は空の青の反対色にあたる暖かい土色にして、遠くからでも島の形が空から浮き出るようにする ---
    "SceneryGrass": Material((0.45, 0.74, 0.33), metallic=0.0, smoothness=0.10),
    "SceneryCliff": Material((0.84, 0.66, 0.49), metallic=0.0, smoothness=0.10),
    "SceneryCliffDark": Material((0.66, 0.47, 0.38), metallic=0.0, smoothness=0.10),
    "SceneryLeaf": Material((0.30, 0.62, 0.31), metallic=0.0, smoothness=0.12),
    "SceneryLeafDeep": Material((0.17, 0.48, 0.34), metallic=0.0, smoothness=0.12),
    "SceneryTrunk": Material((0.50, 0.34, 0.24), metallic=0.0, smoothness=0.10),
    # 遺跡の石。崖の土色から離すため、少し青みのある白にする(クリームはプレイヤーの色なので避ける)
    "SceneryStone": Material((0.83, 0.85, 0.83), metallic=0.0, smoothness=0.15),
    "SceneryStoneDark": Material((0.60, 0.64, 0.66), metallic=0.0, smoothness=0.15),
    "SceneryMoss": Material((0.38, 0.62, 0.36), metallic=0.0, smoothness=0.08),
    "SceneryFlower": Material((1.00, 0.80, 0.22), metallic=0.0, smoothness=0.20),
    "SceneryPetal": Material((1.00, 0.97, 0.98), metallic=0.0, smoothness=0.20),
    "SceneryWater": Material((0.27, 0.70, 0.85), metallic=0.0, smoothness=0.85),
    # Unity では専用のシェーダーの材質に差し替える(流れる滝・縁の柔らかい雲)
    "SceneryFall": Material((0.80, 0.94, 0.98), metallic=0.0, smoothness=0.40),
    "SceneryCloud": Material((0.98, 0.98, 1.00), metallic=0.0, smoothness=0.0),
    # --- イベントの敵。いつもの敵(紫と黄緑)と、ひと目で違うと分かる色にする。目だけは光らせて、敵の仲間だと分かるようにする ---
    "GoldBody": Material((1.00, 0.70, 0.12), metallic=0.6, smoothness=0.72),
    "EnemyLight": Material((0.66, 0.52, 0.86), metallic=0.0, smoothness=0.50),
    "ShipTrim": Material((0.62, 0.60, 0.72), metallic=0.3, smoothness=0.50),
    "AceBlack": Material((0.09, 0.09, 0.13), metallic=0.2, smoothness=0.70),
    "AceBlue": Material((0.10, 0.36, 0.78), metallic=0.1, smoothness=0.65),
    "AceWhite": Material((0.90, 0.94, 1.00), metallic=0.0, smoothness=0.60),
    "AceGlow": Material((1.00, 0.30, 0.22), metallic=0.0, smoothness=0.60, emission=1.6),
    # --- 空クジラ。空より濃い青にして、雲や空に溶けないようにする ---
    "WhaleSkin": Material((0.23, 0.42, 0.72), metallic=0.0, smoothness=0.45),
    "WhaleBelly": Material((0.97, 0.97, 0.95), metallic=0.0, smoothness=0.35),
    "WhaleGroove": Material((0.72, 0.78, 0.86), metallic=0.0, smoothness=0.30),
    "WhaleEye": Material((0.08, 0.10, 0.18), metallic=0.0, smoothness=0.85),
    "WhaleCheek": Material((1.00, 0.62, 0.62), metallic=0.0, smoothness=0.30),
    # --- そのほかのイベントの物 ---
    "MeteorRock": Material((0.24, 0.17, 0.19), metallic=0.0, smoothness=0.12),
    "MeteorGlow": Material((1.00, 0.42, 0.10), metallic=0.0, smoothness=0.30, emission=2.2),
    "ToyBalloon": Material((0.95, 0.30, 0.30), metallic=0.0, smoothness=0.80),
    "SupplyGreen": Material((0.24, 0.72, 0.42), metallic=0.0, smoothness=0.45),
    # 当たり判定の形。Unity では描かない
    "SceneryCollision": Material((0.90, 0.10, 0.60), metallic=0.0, smoothness=0.0),
}
