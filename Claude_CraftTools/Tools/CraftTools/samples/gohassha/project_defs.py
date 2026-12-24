"""実例: Gohassha の共通の定義(材質の表・大きさの基準)。人物・モデルで共有する.

出典と書き出し方は同じフォルダの character_defs.py の冒頭。以下は Gohassha での元の説明。

置き場所: Tools/CraftData/project_defs.py(ひな形は Tools/CraftTools/templates/project_defs.py)。
モデル・キャラクターなど、すべての定義ファイルがここを import して同じ値を使う。
Unity は同じ名前の材質を1つにまとめるので、材質を定義ごとに別々に持つと、どちらかの色が黙って負ける。

見た目の方針:
    ローポリ・単色の塗り分け。ロケットは白い胴体に赤の差し色、ノズルは暗い金属。
    (2026-11-07 時点で絵柄・キャラクターの頭身は未定。決まったらここに書き足す)
"""

from __future__ import annotations

from craft_api import Material

# 大きさの基準(m)。キャラクターの身長。プレビューで横に同じ高さの棒を立て、大きさの釣り合いを見る。
# 2026-11-07 時点でキャラクターが未定のため None
REFERENCE_HEIGHT: float | None = None

# 材質。色は sRGB(画面で見る色)の 0〜1。FBX の材質スロットはこの順になる(後から並びを変えない)
# ロケットはパーツごとに材質を分ける。Unity の PartColorizer が材質の名前でパーツを見分けて色を塗り替えるため、
# 2つのパーツで材質を共有すると別々の色にできない。ここの色は PartColorizer を付けていないときの既定の色
MATERIALS: dict[str, Material] = {
    "RocketBody": Material((0.92, 0.92, 0.90), metallic=0.0, smoothness=0.55),
    "RocketNose": Material((0.82, 0.16, 0.12), metallic=0.0, smoothness=0.50),
    "RocketFin": Material((0.82, 0.16, 0.12), metallic=0.0, smoothness=0.50),
    "RocketBand": Material((0.82, 0.16, 0.12), metallic=0.0, smoothness=0.50),
    "RocketWindow": Material((0.35, 0.65, 0.85), metallic=0.1, smoothness=0.90),
    "RocketWindowFrame": Material((0.32, 0.33, 0.36), metallic=0.85, smoothness=0.50),
    "RocketNozzle": Material((0.32, 0.33, 0.36), metallic=0.85, smoothness=0.50),
    # --- ミサイル(Missile01)。ロケットと別の名前にする(同じ名前だと Unity で1つにまとまり、既定の色を分けられないため)。
    # ノズルはロケットと同じ RocketNozzle を使う
    "MissileBody": Material((0.36, 0.40, 0.27), metallic=0.10, smoothness=0.35),
    "MissileFin": Material((0.27, 0.30, 0.21), metallic=0.10, smoothness=0.35),
    # 先端の誘導部(シーカー)の窓
    "MissileSeeker": Material((0.10, 0.10, 0.11), metallic=0.20, smoothness=0.80),
    # 弾頭を示す黄色い帯
    "MissileBand": Material((0.92, 0.72, 0.12), metallic=0.0, smoothness=0.45),
    # --- 発射管制室(ControlRoom) ---
    "RoomWall": Material((0.30, 0.34, 0.40), metallic=0.0, smoothness=0.30),
    "RoomFloorLight": Material((0.42, 0.44, 0.47), metallic=0.0, smoothness=0.35),
    "RoomFloorDark": Material((0.36, 0.38, 0.41), metallic=0.0, smoothness=0.35),
    "RoomCeiling": Material((0.55, 0.57, 0.60), metallic=0.0, smoothness=0.20),
    "RoomTrim": Material((0.20, 0.22, 0.26), metallic=0.3, smoothness=0.40),
    # 天井の照明板。材質の表には発光が無いので、光らせるなら Unity で Emission を付ける
    "CeilingLight": Material((0.95, 0.95, 0.90), metallic=0.0, smoothness=0.60),
    "MonitorHousing": Material((0.55, 0.57, 0.60), metallic=0.70, smoothness=0.50),
    # 画面は1枚ずつ別の材質にする。Unity で画面ごとに別の RenderTexture(UI)を貼るため。UV は画面全体で 0〜1
    "ScreenCenter": Material((0.06, 0.09, 0.14), metallic=0.0, smoothness=0.85),
    "ScreenLeft": Material((0.06, 0.09, 0.14), metallic=0.0, smoothness=0.85),
    "ScreenRight": Material((0.06, 0.09, 0.14), metallic=0.0, smoothness=0.85),
    "LedStrip": Material((0.95, 0.55, 0.10), metallic=0.0, smoothness=0.60),
    "ConsoleBody": Material((0.62, 0.70, 0.74), metallic=0.2, smoothness=0.40),
    "ConsoleTop": Material((0.72, 0.78, 0.80), metallic=0.2, smoothness=0.45),
    "ButtonBase": Material((0.40, 0.42, 0.45), metallic=0.60, smoothness=0.45),
    "ButtonGo": Material((0.26, 0.50, 0.24), metallic=0.0, smoothness=0.55),
    "ButtonStop": Material((0.70, 0.20, 0.18), metallic=0.0, smoothness=0.55),
    # ボタンの上面だけ別の材質にする(UV 0〜1)。「GO」「STOP」の文字のテクスチャを Unity で貼るため
    "ButtonGoLabel": Material((0.26, 0.50, 0.24), metallic=0.0, smoothness=0.55),
    "ButtonStopLabel": Material((0.70, 0.20, 0.18), metallic=0.0, smoothness=0.55),
    "Lamp": Material((0.95, 0.75, 0.20), metallic=0.0, smoothness=0.70),
    "RackBody": Material((0.22, 0.24, 0.28), metallic=0.50, smoothness=0.40),
    "Door": Material((0.45, 0.48, 0.52), metallic=0.30, smoothness=0.40),
    # 袖の計器盤の小さな画面(飾り)。全部で1つの材質を共有し、UV は画面ごとに 0〜1(同じ絵が並んでよい)
    "SubScreen": Material((0.05, 0.18, 0.20), metallic=0.0, smoothness=0.85),
    # --- 発射台(LaunchPad)。中央モニターに映す ---
    "PadConcrete": Material((0.66, 0.66, 0.63), metallic=0.0, smoothness=0.20),
    "PadConcreteDark": Material((0.48, 0.48, 0.46), metallic=0.0, smoothness=0.20),
    # 炎を逃がす穴の内側。噴射で煤けた色
    "PadPit": Material((0.12, 0.12, 0.13), metallic=0.0, smoothness=0.10),
    "PadMarking": Material((0.95, 0.78, 0.15), metallic=0.0, smoothness=0.40),
    # 塔とアーム。白いロケット・赤い鼻と見分けやすい橙にする(灰色だとモニターの小さな画で台に埋もれる)
    "TowerSteel": Material((0.85, 0.45, 0.12), metallic=0.40, smoothness=0.45),
    # 塔の上の標識灯。材質の表には発光が無いので、光らせるなら Unity で Emission を付ける
    "PadBeacon": Material((0.90, 0.12, 0.10), metallic=0.0, smoothness=0.70),
    # --- 街(City01)。ミサイルの着弾先として遠くから映す。爆発の橙と白が映えるように、落ち着いた色にする ---
    "CityGround": Material((0.20, 0.21, 0.23), metallic=0.0, smoothness=0.20),
    "CitySidewalk": Material((0.55, 0.55, 0.53), metallic=0.0, smoothness=0.20),
    "CityPark": Material((0.30, 0.45, 0.25), metallic=0.0, smoothness=0.15),
    # ビルの外壁は3色。隣どうしが同じ色で塊に見えないように、ビルごとに選ぶ
    "CityBuildingA": Material((0.78, 0.76, 0.70), metallic=0.0, smoothness=0.30),
    "CityBuildingB": Material((0.55, 0.60, 0.66), metallic=0.1, smoothness=0.40),
    "CityBuildingC": Material((0.66, 0.52, 0.42), metallic=0.0, smoothness=0.25),
    # 窓の帯。遠くからでも「ビル」と分かるように、外壁を横に区切る
    "CityWindow": Material((0.18, 0.30, 0.42), metallic=0.3, smoothness=0.85),
    "CityRoof": Material((0.35, 0.36, 0.38), metallic=0.2, smoothness=0.30),
    # --- 発射場の周り(LaunchSite)。発射台の白いロケット・橙の塔が埋もれないよう、地面と建物は落ち着いた色にする ---
    "SiteGrass": Material((0.36, 0.50, 0.28), metallic=0.0, smoothness=0.10),
    "SiteApron": Material((0.58, 0.58, 0.56), metallic=0.0, smoothness=0.20),
    "SiteRoad": Material((0.26, 0.27, 0.29), metallic=0.0, smoothness=0.20),
    "SiteRoadLine": Material((0.92, 0.92, 0.88), metallic=0.0, smoothness=0.30),
    "SiteFence": Material((0.70, 0.72, 0.74), metallic=0.60, smoothness=0.45),
    "SiteStand": Material((0.32, 0.45, 0.70), metallic=0.0, smoothness=0.35),   # 見物スタンドの座席
    "SiteStandFrame": Material((0.55, 0.57, 0.60), metallic=0.50, smoothness=0.40),
    "SiteTank": Material((0.90, 0.90, 0.88), metallic=0.20, smoothness=0.50),
    "SiteBuilding": Material((0.82, 0.82, 0.80), metallic=0.0, smoothness=0.25),
    "SiteBuildingDoor": Material((0.45, 0.47, 0.50), metallic=0.40, smoothness=0.40),
    "SiteStripe": Material((0.20, 0.32, 0.62), metallic=0.0, smoothness=0.40),   # 組立棟の青い帯
    "FloodPole": Material((0.50, 0.52, 0.55), metallic=0.70, smoothness=0.45),
    # 照明塔の灯具。材質の表には発光が無いので、光らせるなら Unity で Emission を付ける
    "FloodLamp": Material((0.95, 0.93, 0.80), metallic=0.0, smoothness=0.70),
    # --- 木(発射場・街の外周で共有) ---
    "TreeTrunk": Material((0.40, 0.28, 0.18), metallic=0.0, smoothness=0.15),
    "TreeLeaf": Material((0.24, 0.42, 0.22), metallic=0.0, smoothness=0.15),
    "TreeLeafDark": Material((0.17, 0.32, 0.18), metallic=0.0, smoothness=0.15),
    # --- 街の外周(CityOutskirts)。遠くから見るので、畑と家の色の塊で郊外に見せる ---
    "OutskirtsGround": Material((0.42, 0.52, 0.32), metallic=0.0, smoothness=0.10),
    "FieldA": Material((0.62, 0.60, 0.36), metallic=0.0, smoothness=0.10),   # 麦畑
    "FieldB": Material((0.33, 0.48, 0.25), metallic=0.0, smoothness=0.10),   # 青い畑
    "FieldC": Material((0.50, 0.40, 0.28), metallic=0.0, smoothness=0.10),   # 耕した土
    "Highway": Material((0.24, 0.25, 0.27), metallic=0.0, smoothness=0.20),
    "HouseWallA": Material((0.90, 0.87, 0.80), metallic=0.0, smoothness=0.25),
    "HouseWallB": Material((0.80, 0.74, 0.62), metallic=0.0, smoothness=0.25),
    "HouseWallC": Material((0.70, 0.76, 0.80), metallic=0.0, smoothness=0.25),
    "HouseRoofA": Material((0.62, 0.24, 0.18), metallic=0.0, smoothness=0.30),
    "HouseRoofB": Material((0.28, 0.32, 0.38), metallic=0.0, smoothness=0.30),
    "Hill": Material((0.34, 0.45, 0.30), metallic=0.0, smoothness=0.10),
    "HillFar": Material((0.42, 0.50, 0.44), metallic=0.0, smoothness=0.10),   # 遠い丘。霞んで見えるよう青みと明るさを足す
}
