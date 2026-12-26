"""AirFun のイベント(天気・大物・お楽しみ)に使うモデルの型とモデル。model_defs.py が読み込む.

飛行機の形をした物(金の輸送機・エース機・編隊の小型機)は、胴や翼の作り方が他の敵機と同じなので model_defs.py にある。

要るモデルの一覧(名前 → 型 → 用途):
    Enemy_Battleship01 → battleship    → 空中戦艦。Turret1〜6 に砲台(Enemy_Turret01)を載せる
    Whale_Body01       → whale_body    → 空クジラの胴。背中に小さな島を載せている
    Whale_Tail01       → whale_tail    → 尾の付け根。胴の Tail に付け、上下に振る
    Whale_Fluke01      → whale_fluke   → 尾びれ。尾の Fluke に付け、少し遅れて振る
    Whale_FinL / FinR  → whale_fin     → 胸びれ。胴の FinL / FinR に付ける
    Event_Meteor01     → meteor        → 燃える岩。割れ目の奥が光る
    Event_Balloon01    → toy_balloon   → 風船。色は Unity の材質で変える
    Event_SupplyRepair → supply        → 補給の気球(修理)
    Event_SupplyPower  → supply        → 補給の気球(武器の強化)
    Race_Ring01        → race_ring     → リングレースの石の輪
    Race_Glow01        → race_glow     → 輪の内側の光る帯。石と別にして、光り方だけを Unity で変える
    Fx_Bolt01 / 02     → bolt          → 雷。根元(原点)から真下へ伸びる
    Fx_Coin01          → coin          → 輸送機がこぼす金貨

座標の約束: Z が上 / -Y が正面 / 左は +X / 単位メートル。Fx_ は長さ1が基準(大きさは Unity の拡大で決める)。
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

import numpy as np

from airfun_land import TAU, add_collision, add_solids, boulder, bush
from airfun_ruins import Masonry
from model_api import (
    Archetype,
    Loft,
    MaxFaces,
    MeshData,
    ModelDef,
    OriginInside,
    Section,
    SizeRange,
    Vec3,
    ball,
    brick,
    bumpy,
    carve,
    egg,
    ellipsoid,
    melt,
    path_tube,
    pill,
    placed,
    profile_rect,
    profile_round,
    ring_stack,
    skin,
    straight_box,
    straight_cylinder,
    torus,
)

SIDES: tuple[tuple[str, float], ...] = (("L", 1.0), ("R", -1.0))
# 点を球の上に並べるとき、どこも同じ混み具合になる角度(黄金角)
_GOLDEN_ANGLE: float = math.pi * (3.0 - math.sqrt(5.0))


# ----------------------------------------------------------------------
# 空中戦艦
# ----------------------------------------------------------------------


def _ship_width(y: float, p: dict) -> float:
    """船体の太さの割合。船首は丸く尖り、船尾は少しだけすぼまる."""
    if y < p["fat_y"]:
        t = (y - p["front"]) / (p["fat_y"] - p["front"])
        return (1.0 - (1.0 - t) ** 2.2) ** 0.62
    t = (y - p["fat_y"]) / (p["back"] - p["fat_y"])
    return 1.0 - 0.34 * t * t


def _boat_profile(segments: int) -> list[tuple[float, float]]:
    """船の断面(u が上下、v が左右)。下は丸く、上は切り落として、縁の内側に甲板のくぼみを作る."""
    lower = [(-math.sin(math.pi * i / segments), math.cos(math.pi * i / segments)) for i in range(segments + 1)]
    # 反時計回り(u-v 平面)に、左の縁 → 船底 → 右の縁 → 甲板 の順
    return [(0.62, 1.07), *lower, (0.62, -1.07), (0.66, -0.94), (0.42, -0.88), (0.42, 0.88), (0.66, 0.94)]


def _add_ship_hull(mesh: MeshData, p: dict) -> None:
    steps, front, back = p["steps"], p["front"], p["back"]
    ys = [front + (back - front) * (0.5 - 0.5 * math.cos(math.pi * i / steps)) for i in range(1, steps + 1)]

    def lift(y: float) -> float:
        # 船首ほど反り上げる。水平なままだと、船に見えない
        return p["bow_lift"] * max(0.0, (p["fat_y"] - y) / (p["fat_y"] - front)) ** 2.0

    def ring(y: float, wide: float, high: float, z: float) -> Section:
        scale = _ship_width(y, p)
        return Section((0.0, y, z + lift(y)), (wide * scale, 0.0, high * (0.45 + 0.55 * scale)))

    boat, circle = _boat_profile(p["segments"] // 2), profile_round(p["segments"])
    mesh.add_loft(Loft("hull", "y", boat, [ring(y, p["width"], p["height"], 0.0) for y in ys], p["body_material"], apex_start=(0.0, front, p["bow_lift"] + 1.5)))
    # 腹の色を変えて、下から見上げたときに船底だと分かるようにする
    mesh.add_loft(Loft("belly", "y", circle, [ring(y, p["width"] * 0.82, p["height"] * 0.84, -p["height"] * 0.115) for y in ys[1:-1]], p["dark_material"],
                       apex_start=(0.0, front + 6.0, p["bow_lift"] - 1.0)))
    # 甲板。縁より暗くして、上から見たときに砲台が浮き出るようにする
    mesh.add_loft(Loft("deck", "y", profile_rect(0.2), [
        Section((0.0, y, p["deck_z"] - 0.6 + lift(y)), (p["width"] * 0.90 * _ship_width(y, p), 0.0, 1.2)) for y in ys[2:-1]
    ], p["trim_material"]))
    for suffix, sign in SIDES:
        # 船首の両側の、怒った目。大きな顔に見せて、おもちゃの悪役にする
        y = front + 13.0
        x = sign * p["width"] * 0.5 * _ship_width(y, p)
        mesh.add_loft(ellipsoid(f"bow_eye{suffix}", "y", (x * 0.93, y, lift(y) + 1.6), (3.4, 7.6, 4.6), p["glow_material"], p["segments"]))
        mesh.add_loft(Loft(f"bow_brow{suffix}", "y", profile_rect(0.5), [
            Section((x * 0.80, y - 5.2, lift(y) + 2.2), (4.6, 0.0, 1.5)), Section((x * 1.10, y + 5.4, lift(y) + 5.0), (3.6, 0.0, 1.9)),
        ], p["dark_material"]))
        # 舷側の丸窓
        for index in range(5):
            y = -16.0 + index * 9.0
            x = sign * p["width"] * 0.5 * _ship_width(y, p)
            mesh.add_loft(ellipsoid(f"window{suffix}{index + 1}", "y", (x * 1.0, y, lift(y) + 2.6), (0.9, 2.3, 2.3), p["glow_material"], 16, 8))


def _add_bridge_tower(mesh: MeshData, p: dict) -> None:
    """艦橋。段を重ねた塔のてっぺんに、敵の印の光る目を付ける."""
    y, z = p["tower_y"], p["deck_z"] + 0.6
    for index, (width, length, height, material) in enumerate(((13.0, 21.0, 5.0, "body_material"), (10.2, 15.0, 4.8, "dark_material"), (8.4, 11.0, 5.6, "body_material")), 1):
        mesh.add_loft(straight_box(f"tower{index}", "z", (0.0, y, z), (0.0, y, z + height), (width, length, 0.0), p[material], 0.9))
        z += height - 0.3
    mesh.add_loft(ellipsoid("eye", "y", (0.0, y - 3.4, z + 0.8), (8.8, 7.4, 5.4), p["glow_material"], p["segments"]))
    mesh.add_loft(ellipsoid("brow", "y", (0.0, y - 1.5, z + 1.25), (10.0, 10.0, 6.2), p["dark_material"], p["segments"]))
    # 煙突とアンテナ
    for suffix, sign in SIDES:
        mesh.add_loft(straight_cylinder(f"stack{suffix}", "z", (sign * 3.6, y + 10.5, p["deck_z"]), (sign * 3.6, y + 13.0, z + 0.5), 2.1, p["trim_material"], 18))
        mesh.add_part(f"stack_lip{suffix}", *torus((sign * 3.6, y + 13.0, z + 0.5), 2.0, 0.6, 0.9, "z", 18, 8), p["dark_material"], closed=True, smooth=True)
    mesh.add_loft(straight_cylinder("mast", "z", (0.0, y + 2.0, z), (0.0, y + 2.0, z + 9.0), 0.32, p["dark_material"], 10))
    mesh.add_loft(straight_box("mast_arm", "x", (-3.2, y + 2.0, z + 6.4), (3.2, y + 2.0, z + 6.4), (0.0, 0.5, 0.5), p["dark_material"], 0.1))


def _add_ship_engine(mesh: MeshData, name: str, center: Vec3, p: dict) -> None:
    """推進器1つ。前が丸く閉じ、後ろに噴射口が開く太い筒."""
    x, y, z = center
    radius, length = p["engine_radius"], p["engine_length"]
    circle = profile_round(p["segments"])

    def ring(dy: float, scale: float) -> Section:
        return Section((x, y + dy, z), (radius * 2.0 * scale, 0.0, radius * 2.0 * scale))

    angles = [0.5 * math.pi * i / 6 for i in range(1, 7)]
    mesh.add_loft(Loft(name, "y", circle, [*(ring(radius * (1.0 - math.cos(a)), math.sin(a)) for a in angles), ring(length, 0.94)], p["body_material"], apex_start=center))
    mesh.add_loft(Loft(f"{name}_band", "y", circle, [ring(length * 0.45, 1.05), ring(length * 0.62, 1.05)], p["trim_material"]))
    mesh.add_part(f"{name}_nozzle", *torus((x, y + length + radius * 0.2, z), radius * 0.72, radius * 0.24, radius * 0.45, "y", p["segments"], 10),
                  p["dark_material"], closed=True, smooth=True)
    mesh.add_loft(ellipsoid(f"{name}_glow", "y", (x, y + length + radius * 0.05, z), (radius * 1.3, radius * 0.8, radius * 1.3), p["glow_material"], p["segments"]))
    mesh.points["Exhaust" + name.removeprefix("engine")] = (x, y + length + radius * 0.6, z)


def build_battleship(mesh: MeshData, p: dict) -> None:
    """空中戦艦。原点 = 船体の中心。太った船の形に、敵の仲間の印(光る目・紫・黄緑の光)を付ける."""
    _add_ship_hull(mesh, p)
    _add_bridge_tower(mesh, p)
    for suffix, sign in SIDES:
        x, z = sign * p["engine_x"], p["engine_z"]
        for index, y in enumerate((p["engine_front_y"], p["engine_back_y"]), 1):
            # 船体から推進器を支える太い腕
            mesh.add_loft(straight_box(f"arm{suffix}{index}", "x", (min(x, x * 0.35), y + p["engine_length"] * 0.5, z + 0.6), (max(x, x * 0.35), y + p["engine_length"] * 0.5, z + 0.6),
                                       (0.0, 6.5, 1.8), p["dark_material"], 0.6))
            _add_ship_engine(mesh, f"engine{suffix}{index}", (x, y, z), p)
    # 船尾の舵。上は左右に離して2枚、下は1枚。上を真ん中に置くと、後ろの砲台が撃てる向きをふさぐ
    for name, x, sign, height in (("rudder_topL", 9.6, 1.0, 12.0), ("rudder_topR", -9.6, 1.0, 12.0), ("rudder_bottom", 0.0, -1.0, 9.0)):
        y, z = p["back"] - 6.5, sign * p["height"] * 0.22
        tip = z + sign * height
        ends = [Section((x, y, z), (2.0, 13.0, 0.0)), Section((x * 1.12, y + 4.5, tip), (1.2, 7.0, 0.0))]
        mesh.add_loft(Loft(name, "z", profile_rect(0.5), ends if sign > 0.0 else ends[::-1], p["trim_material"]))
    # 船首の衝角
    mesh.add_loft(ellipsoid("ram", "y", (0.0, p["front"] + 1.0, p["bow_lift"] - 2.6), (5.2, 13.0, 5.2), p["trim_material"], p["segments"]))

    # 砲台を載せる輪。上に4つ、腹に2つ
    for index, (y, z, sign) in enumerate((*((y, p["deck_z"] + 0.9 + rise, 1.0) for y, rise in p["top_turrets"]), *((y, -p["height"] * drop, -1.0) for y, drop in p["belly_turrets"])), 1):
        mesh.add_loft(straight_cylinder(f"mount{index}", "z", (0.0, y, min(z, z - sign * 2.4)), (0.0, y, max(z, z - sign * 2.4)), p["mount_radius"], p["trim_material"], 24))
        mesh.add_part(f"mount_ring{index}", *torus((0.0, y, z), p["mount_radius"] * 0.96, 0.5, 0.5, "z", 24, 8), p["dark_material"], closed=True, smooth=True)
        mesh.points[f"Turret{index}"] = (0.0, y, z)

    # 当たり判定。船体は前後3つの凸の形に分ける(1つの凸だと、船首の下に見えない壁ができる)
    half, tall = p["width"] * 0.5, p["height"] * 0.5
    cuts = ((p["front"], -30.0), (-30.0, 8.0), (8.0, p["back"]))
    for start, end in cuts:
        rings = []
        for y in (start + 0.5, (start + end) * 0.5, end):
            scale = max(_ship_width(max(y, p["front"] + 0.6), p), 0.2)
            lift = p["bow_lift"] * max(0.0, (p["fat_y"] - y) / (p["fat_y"] - p["front"])) ** 2.0
            rings.append([(half * scale * math.cos(TAU * i / 8), y, lift + tall * (0.35 + 0.65 * scale) * math.sin(TAU * i / 8)) for i in range(8)])
        add_collision(mesh, ring_stack(rings, (0.0, start + 0.5, rings[0][0][2]), (0.0, end, 0.0)))
    add_collision(mesh, placed(brick((11.0, 19.0, 18.0), 0.5), (0.0, p["tower_y"], p["deck_z"] + 8.0)))
    for sign in (1.0, -1.0):
        add_collision(mesh, placed(brick((p["engine_radius"] * 2.0, p["engine_back_y"] - p["engine_front_y"] + p["engine_length"] + 3.0, p["engine_radius"] * 2.0), 0.6),
                                   (sign * p["engine_x"], (p["engine_front_y"] + p["engine_back_y"] + p["engine_length"]) * 0.5, p["engine_z"])))


# ----------------------------------------------------------------------
# 空クジラ
# ----------------------------------------------------------------------


def _face_dot(mesh: MeshData, name: str, center: Vec3, size: Vec3, material: str) -> None:
    mesh.add_loft(ellipsoid(name, "y", center, size, material, 20))


def build_whale_body(mesh: MeshData, p: dict) -> None:
    """クジラの胴。原点 = 胴の中心。前(-Y)が頭。丸く太った体に、白い腹と、背中の小さな島."""
    cell = p["cell"]
    back = melt([egg((0.0, -8.0, 0.0), (15.0, 21.0, 12.5)), egg((0.0, 8.0, 0.6), (12.0, 22.0, 9.6)), pill((0.0, 14.0, 1.6), (0.0, 34.0, 3.6), 7.4, 4.0)], 8.0)
    mesh.add_part("back", *skin(back, (-17.0, -32.0, -15.0), (17.0, 42.0, 15.0), cell), p["skin_material"], closed=True, smooth=True)
    # 腹。背中より少し下へずらして外へ出し、口から腹までを白くする
    belly = melt([egg((0.0, -10.5, -3.2), (14.2, 19.6, 10.2)), egg((0.0, 6.0, -2.2), (10.4, 19.0, 8.0))], 6.0)
    mesh.add_part("belly", *skin(belly, (-16.0, -33.0, -15.5), (16.0, 28.0, 9.0), cell), p["belly_material"], closed=True, smooth=True)
    # 腹のすじ
    for index in range(7):
        x = (index - 3) * 3.1
        path, radii = [], []
        for i in range(13):
            y = -28.0 + 30.0 * i / 12.0
            inside = 1.0 - (x / 14.2) ** 2 - ((y + 10.5) / 19.6) ** 2
            if inside <= 0.04:
                continue
            # 線の大半を腹に埋める。浮かせると、正面から見たときに棘が生えたように見える
            path.append((x, y, -3.2 - 10.2 * math.sqrt(inside) + 0.22))
            radii.append((0.32, 0.32))
        for end, thin in ((0, 0.05), (1, 0.2), (-2, 0.2), (-1, 0.05)):
            radii[end] = (thin, thin)
        mesh.add_part(f"groove{index + 1}", *path_tube(path, radii, 6), p["groove_material"], closed=True, smooth=True)
    for suffix, sign in SIDES:
        _face_dot(mesh, f"eye{suffix}", (sign * 14.0, -14.5, 0.6), (1.6, 3.6, 3.8), p["eye_material"])
        _face_dot(mesh, f"shine{suffix}", (sign * 14.75, -15.4, 1.5), (0.7, 1.2, 1.2), p["belly_material"])
        _face_dot(mesh, f"cheek{suffix}", (sign * 13.7, -18.2, -2.4), (1.4, 3.6, 2.4), p["cheek_material"])
        mesh.points[f"Fin{suffix}"] = (sign * 12.6, -4.0, -4.2)
    _add_back_island(mesh, p)
    mesh.points["Tail"] = (0.0, 36.0, 3.8)
    mesh.points["Blowhole"] = (0.0, -17.0, 11.2)
    add_collision(mesh, ring_stack([[(r * math.cos(TAU * i / 10), y, z + r * 0.86 * math.sin(TAU * i / 10)) for i in range(10)] for y, r, z in ((-28.0, 5.0, -1.0), (-20.0, 12.6, -0.8), (-4.0, 14.6, -0.4))],
                                   (0.0, -28.5, -1.0), (0.0, -4.0, 0.0)))
    add_collision(mesh, ring_stack([[(r * math.cos(TAU * i / 10), y, z + r * 0.86 * math.sin(TAU * i / 10)) for i in range(10)] for y, r, z in ((-4.0, 14.6, -0.4), (12.0, 11.4, 0.4), (34.0, 4.6, 3.6))],
                                   (0.0, -4.0, 0.0), (0.0, 34.5, 3.6)))


def _add_back_island(mesh: MeshData, p: dict) -> None:
    """長生きして苔むした背中。草地に茂みと木、小さな石柱が残っている."""
    turf = [egg((0.0, 0.0, 10.9), (8.8, 13.4, 3.4)), egg((-3.0, -9.0, 11.2), (5.2, 6.2, 2.6)), egg((3.0, 9.0, 9.9), (4.8, 6.4, 2.8))]
    turf += [pill((8.0 * math.cos(a), 12.6 * math.sin(a), 10.9), (9.6 * math.cos(a), 14.0 * math.sin(a), 8.4 + 1.2 * math.sin(a * 3.0)), 1.7, 1.0) for a in (TAU * i / 13 for i in range(13))]
    mesh.add_part("turf", *skin(melt(turf, 1.4), (-13.0, -18.5, 2.0), (13.0, 18.5, 16.5), 0.85), "SceneryGrass", closed=True, smooth=True)
    add_solids(mesh, "bush", [placed(bush(), spot, yaw, size=size) for spot, yaw, size in (((4.6, 6.0, 12.9), 0.4, 1.35), ((-5.2, 3.2, 13.0), 1.8, 1.15), ((-2.4, -11.0, 13.4), 2.6, 1.0))], "SceneryLeaf")
    add_solids(mesh, "stone", [placed(boulder(5), (4.8, -4.6, 13.4), 0.7, size=1.0)], "SceneryStone")
    # 1本だけ立つ丸い木。遠くから見ても、背中に島があると分かる目印にする
    foot = (-0.8, 1.0, 13.2)
    mesh.add_part("trunk", *skin(pill(foot, (0.2, 1.4, foot[2] + 5.2), 0.95, 0.6), (-3.0, -2.0, 10.0), (3.0, 4.0, 21.0), 0.42), "SceneryTrunk", closed=True, smooth=True)
    crown = melt([ball((0.2, 1.4, 20.6), 4.0), ball((2.8, 0.6, 19.4), 2.8), ball((-2.4, 2.4, 19.6), 2.9), ball((0.4, -1.2, 19.0), 2.5)], 0.8)
    mesh.add_part("crown", *skin(crown, (-7.0, -5.5, 14.5), (7.0, 7.5, 26.0), 0.8), "SceneryLeafDeep", closed=True, smooth=True)


def build_whale_tail(mesh: MeshData, p: dict) -> None:
    """尾の付け根。原点 = 胴とつながる関節。関節は丸くして、曲げても隙間が見えないようにする."""
    field = melt([ball((0.0, 0.0, 0.0), 4.1), pill((0.0, 2.0, 0.1), (0.0, 17.0, 1.2), 3.8, 2.1)], 1.5)
    mesh.add_part("tail", *skin(field, (-5.5, -5.5, -5.5), (5.5, 21.0, 5.5), 0.95), p["skin_material"], closed=True, smooth=True)
    mesh.points["Fluke"] = (0.0, 17.0, 1.2)


def build_whale_fluke(mesh: MeshData, p: dict) -> None:
    """尾びれ。原点 = 尾とつながる関節。左右に大きく開いたハートの形."""
    parts = [ball((0.0, 0.0, 0.0), 2.3)]
    for sign in (1.0, -1.0):
        parts += [egg((sign * 5.0, 4.4, 0.2), (5.6, 3.6, 1.5)), egg((sign * 9.4, 7.0, 0.4), (4.4, 3.2, 1.35)), pill((sign * 0.8, 1.0, 0.0), (sign * 5.0, 4.0, 0.2), 1.9, 1.3)]
    mesh.add_part("fluke", *skin(melt(parts, 1.4), (-15.5, -4.0, -3.5), (15.5, 12.5, 3.5), 0.66), p["skin_material"], closed=True, smooth=True)


def build_whale_fin(mesh: MeshData, p: dict) -> None:
    """胸びれ。原点 = 胴とつながる関節。side が 1 なら左(+X)、-1 なら右へ伸びる."""
    side = p["side"]
    parts = [ball((0.0, 0.0, 0.0), 2.6), egg((side * 6.4, 2.8, -1.6), (7.4, 3.8, 1.55)), egg((side * 11.4, 5.6, -2.8), (4.0, 3.0, 1.35))]
    low, high = (-4.0, 17.0) if side > 0.0 else (-17.0, 4.0)
    mesh.add_part("fin", *skin(melt(parts, 1.6), (low, -4.5, -6.0), (high, 10.5, 4.0), 0.64), p["skin_material"], closed=True, smooth=True)


# ----------------------------------------------------------------------
# 流星・風船・補給の気球
# ----------------------------------------------------------------------


def build_meteor(mesh: MeshData, p: dict) -> None:
    """燃える岩。でこぼこの岩を割れ目で切り分け、奥に光る玉を入れる。割れ目が、赤く光って見える."""
    mesh.add_loft(ellipsoid("core", "y", (0.0, 0.0, 0.0), (1.74, 1.74, 1.74), p["glow_material"], 18, 10))
    rng = random.Random(p["seed"])
    count = p["plates"]
    spots = []
    for i in range(count):
        up = 1.0 - 2.0 * (i + 0.5) / count + rng.uniform(-0.06, 0.06)
        around = i * _GOLDEN_ANGLE + rng.uniform(-0.25, 0.25)
        flat = math.sqrt(1.0 - up * up)
        spots.append(np.array((flat * math.cos(around), flat * math.sin(around), up)))

    def beyond(spot: np.ndarray, other: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
        # 2つの岩の真ん中の面から、割れ目の幅の半分だけ手前までを削り取る
        toward = (other - spot) / np.linalg.norm(other - spot)
        return lambda q: -(q @ toward + p["crack"] * 0.5)

    whole = bumpy(ball((0.0, 0.0, 0.0), 1.02), 0.10, 0.55, p["seed"])
    for i, spot in enumerate(spots):
        plate = carve(whole, [beyond(spot, other) for j, other in enumerate(spots) if j != i], 0.06)
        mesh.add_part(f"rock{i + 1}", *skin(plate, (-1.35, -1.35, -1.35), (1.35, 1.35, 1.35), 0.15), p["rock_material"], closed=True, smooth=False)


def build_toy_balloon(mesh: MeshData, p: dict) -> None:
    """風船。原点 = ふくらみの中心。下がすぼまった玉・結び目・ひも."""
    steps, circle = 14, profile_round(p["segments"])
    top, bottom = 0.96, -1.18

    def ring(i: int) -> Section:  # i: 下から上へ
        angle = math.pi * (1.0 - i / steps)
        height = math.cos(angle)
        # 上半分は丸いまま、下半分だけを長くして、口へ向かってすぼめる
        z = height * (top if height > 0.0 else -bottom)
        wide = 1.62 * math.sin(angle) * (1.0 - 0.26 * max(0.0, -height) ** 1.5)
        return Section((0.0, 0.0, z), (wide, wide, 0.0))

    mesh.add_loft(Loft("balloon", "z", circle, [ring(i) for i in range(1, steps)], p["skin_material"], apex_start=(0.0, 0.0, bottom), apex_end=(0.0, 0.0, top)))
    mesh.add_loft(Loft("knot", "z", profile_round(10), [Section((0.0, 0.0, bottom - 0.20), (0.34, 0.34, 0.0)), Section((0.0, 0.0, bottom + 0.04), (0.12, 0.12, 0.0))], p["skin_material"]))
    # ひも。path_tube は水平に近い道筋にしか使えないので、断面を積む
    string = [Section((0.10 * math.sin(i * 0.9), 0.08 * math.cos(i * 1.1), bottom - 0.16 - 0.17 * (11 - i)), (0.05, 0.05, 0.0)) for i in range(12)]
    mesh.add_loft(Loft("string", "z", profile_round(5), string, p["string_material"]))
    mesh.smooth_angle = math.pi


def build_supply(mesh: MeshData, p: dict) -> None:
    """補給の気球。原点 = 気球の中心。縦じまの気球に、中身の印を付けた箱を吊るす."""
    gores, radius, steps = p["gores"], p["radius"], 16
    top, bottom = radius * 1.02, -radius * 1.16

    fat = top / (top - bottom)  # いちばん太い高さ(原点)までの割合

    def width(t: float) -> float:  # t: 上から下へ 0〜1
        return radius * (math.sqrt(1.0 - (1.0 - t / fat) ** 2) if t < fat else 1.0 - 0.70 * ((t - fat) / (1.0 - fat)) ** 1.9)

    for g in range(gores):
        # 1枚のしまは、上から下まで続く細長い舟形。隣と同じ角度の範囲を分け合う
        a0, a1 = TAU * g / gores, TAU * (g + 1) / gores
        rings = []
        for i in range(1, steps + 1):
            # 上の丸い所は急に曲がるので、断面を細かく取る
            t = (i / steps) ** 1.7
            z, w = top + (bottom - top) * t, width(t)
            bulge = 1.0 + 0.05 * math.sin(math.pi * t)  # しまの真ん中を少しふくらませ、縫い合わせた布に見せる
            outer = [(w * k * math.cos(a0 + (a1 - a0) * j / 4), w * k * math.sin(a0 + (a1 - a0) * j / 4), z) for j, k in enumerate((1.0, bulge, bulge + 0.01, bulge, 1.0))]
            inner = [(w * 0.5 * math.cos(a), w * 0.5 * math.sin(a), z) for a in (a1, a0)]
            rings.append(outer + inner)
        middle = 0.5 * (a0 + a1)
        tip = (0.02 * math.cos(middle), 0.02 * math.sin(middle), top)
        foot = (width(1.0) * 0.72 * math.cos(middle), width(1.0) * 0.72 * math.sin(middle), bottom)
        mesh.add_part(f"gore{g + 1}", *ring_stack(rings, tip, foot), p["first_material"] if g % 2 == 0 else p["second_material"], closed=True, smooth=True)
    mouth = width(1.0)
    mesh.add_part("mouth", *torus((0.0, 0.0, bottom), mouth * 0.98, 0.16, 0.22, "z", 24, 8), p["trim_material"], closed=True, smooth=True)

    size, crate_z = p["crate"], bottom - p["drop"]
    for sx in (1.0, -1.0):
        for sy in (1.0, -1.0):
            foot = (sx * size * 0.42, sy * size * 0.42, crate_z + size * 0.4)
            head = (sx * mouth * 0.70, sy * mouth * 0.70, bottom)
            mesh.add_loft(Loft(f"rope{int(sx)}{int(sy)}", "z", profile_round(6), [Section(foot, (0.12, 0.12, 0.0)), Section(head, (0.12, 0.12, 0.0))], p["dark_material"]))
    mesh.add_part("crate", *placed(brick((size, size, size), 0.14), (0.0, 0.0, crate_z)), p["crate_material"], closed=True)
    for name, z in (("band_top", crate_z + size * 0.40), ("band_bottom", crate_z - size * 0.40)):
        mesh.add_part(name, *placed(brick((size + 0.16, size + 0.16, size * 0.16), 0.06), (0.0, 0.0, z)), p["dark_material"], closed=True)
    for index in range(4):
        _add_mark(mesh, index, size, crate_z, p)


def _add_mark(mesh: MeshData, side: int, size: float, z: float, p: dict) -> None:
    """箱の側面の印。cross は修理、bolt は武器の強化."""
    out, yaw = size * 0.5 + 0.05, 0.5 * math.pi * side

    def turn(solid):
        return placed(solid, (0.0, 0.0, 0.0), yaw)

    if p["mark"] == "cross":
        for name, wide, tall in (("cross_v", 0.22, 0.60), ("cross_h", 0.60, 0.22)):
            mesh.add_part(f"{name}{side}", *turn(placed(brick((size * wide, 0.14, size * tall), 0.03), (0.0, -out, z))), p["mark_material"], closed=True)
        return
    # 上向きの矢じりを2つ重ねた「強くなる」印
    for index, height in enumerate((-0.12, 0.16)):
        for sign in (1.0, -1.0):
            arm = placed(brick((size * 0.36, 0.14, size * 0.13), 0.03), (sign * size * 0.125, -out, z + size * height), 0.0, (0.0, sign * 0.72))
            mesh.add_part(f"chevron{side}_{index}{'L' if sign > 0 else 'R'}", *turn(arm), p["mark_material"], closed=True)


# ----------------------------------------------------------------------
# リング・雷・金貨
# ----------------------------------------------------------------------


def build_race_ring(mesh: MeshData, p: dict) -> None:
    """欠けのない石の輪。景色の壊れた輪(Ruins_Ring01)と同じ石積みで、軽くするため地面は付けない."""
    Masonry(mesh, "stone", p["seed"]).ring((0.0, 0.0, 0.0), p["inner"], p["wall"], p["depth"], p["stones"], ())
    # くぐり損ねてぶつかっても、輪はすり抜ける(速さを競う遊びなので、跳ね返して流れを止めない)
    mesh.children.clear()


def build_race_glow(mesh: MeshData, p: dict) -> None:
    mesh.add_part("glow", *torus((0.0, 0.0, 0.0), p["radius"], p["wire"], p["wire"] * 1.5, "y", 56, 10), p["glow_material"], closed=True, smooth=True)


def build_bolt(mesh: MeshData, p: dict) -> None:
    """雷。原点から真下(-Z)へ長さ1。折れ曲がる太い筋と、途中から分かれる細い枝."""
    rng = random.Random(p["seed"])
    count = p["steps"]
    points = [(0.0, 0.0, 0.0)]
    for i in range(1, count + 1):
        side = 1.0 if i % 2 else -1.0
        points.append((side * rng.uniform(0.012, 0.030), rng.uniform(-0.014, 0.014), -i / count))
    points[-1] = (0.0, 0.0, -1.0)

    def run(name: str, path: list[Vec3], start: float, end: float) -> None:
        sections = [Section(point, (start + (end - start) * i / (len(path) - 1),) * 2 + (0.0,)) for i, point in enumerate(path)]
        # 断面は軸の正の向きの順に並べる約束なので、下から上へ逆にする
        mesh.add_loft(Loft(name, "z", profile_round(6), sections[::-1], p["glow_material"]))

    run("bolt", points, p["width"], p["width"] * 0.55)
    for index, start in enumerate(p["branches"], 1):
        x, y, z = points[start]
        lean = rng.choice((1.0, -1.0))
        path = [(x, y, z)]
        for step in range(1, 5):
            path.append((x + lean * (0.022 * step + rng.uniform(-0.008, 0.008)), y + 0.010 * step * rng.choice((1.0, -1.0)), z - 0.030 * step))
        run(f"branch{index}", path, p["width"] * 0.55, p["width"] * 0.10)


def build_coin(mesh: MeshData, p: dict) -> None:
    """金貨。縁を高くした丸い板に、星の印."""
    mesh.add_loft(straight_cylinder("coin", "y", (0.0, -0.05, 0.0), (0.0, 0.05, 0.0), 0.44, p["gold_material"], 20))
    mesh.add_part("rim", *torus((0.0, 0.0, 0.0), 0.44, 0.06, 0.09, "y", 20, 6), p["gold_material"], closed=True, smooth=True)
    star = [(0.27 * (1.0 if i % 2 == 0 else 0.46) * math.sin(math.pi * i / 5), 0.27 * (1.0 if i % 2 == 0 else 0.46) * math.cos(math.pi * i / 5)) for i in range(10)]
    mesh.add_part("star", *ring_stack([[(x, y, z) for x, z in star] for y in (-0.085, 0.085)], (0.0, -0.085, 0.0), (0.0, 0.085, 0.0)), p["mark_material"], closed=True)


# ----------------------------------------------------------------------
# 型とモデル
# ----------------------------------------------------------------------

_WHALE = {"skin_material": "WhaleSkin", "belly_material": "WhaleBelly"}

EVENT_ARCHETYPES: dict[str, Archetype] = {
    "battleship": Archetype(
        build=build_battleship,
        label="空中戦艦",
        points={**{f"Turret{i}": None for i in range(1, 7)}, **{f"Exhaust{s}{i}": None for s, _ in SIDES for i in (1, 2)}},
        # 画面に1隻だけ。すぐ横を飛ぶ大物なので、面数を多めに取る
        rules=(OriginInside("hull"), SizeRange("y", 95.0, 125.0), SizeRange("x", 40.0, 65.0), MaxFaces(10000)),
        defaults={
            "segments": 28, "steps": 22,
            "body_material": "EnemyBody", "dark_material": "EnemyDark", "trim_material": "ShipTrim", "glow_material": "EnemyGlow",
            "front": -52.0, "fat_y": -4.0, "back": 48.0, "width": 31.0, "height": 27.0, "bow_lift": 6.0, "deck_z": 6.2,
            "tower_y": 9.0,
            "engine_radius": 5.4, "engine_length": 17.0, "engine_x": 23.5, "engine_z": -4.0, "engine_front_y": -21.0, "engine_back_y": 19.0,
            "mount_radius": 4.2,
            # (前後の位置, 甲板からの高さ)。前の2基は、奥を一段高くして、重なって見えないようにする
            "top_turrets": ((-32.0, 1.9), (-17.0, 2.6), (29.5, 2.6), (40.5, 0.6)),
            # (前後の位置, 船体の高さに対する、下げる割合)
            "belly_turrets": ((-16.0, 0.56), (18.0, 0.56)),
        },
    ),
    "whale_body": Archetype(
        build=build_whale_body,
        label="空クジラの胴",
        points={"Tail": None, "FinL": None, "FinR": None, "Blowhole": None},
        rules=(OriginInside("back"), SizeRange("y", 60.0, 80.0), MaxFaces(11500)),
        defaults={**_WHALE, "groove_material": "WhaleGroove", "eye_material": "WhaleEye", "cheek_material": "WhaleCheek", "cell": 1.5},
    ),
    "whale_tail": Archetype(build=build_whale_tail, label="空クジラの尾", points={"Fluke": None}, rules=(SizeRange("y", 18.0, 26.0), MaxFaces(1500)), defaults=_WHALE),
    "whale_fluke": Archetype(build=build_whale_fluke, label="空クジラの尾びれ", rules=(SizeRange("x", 22.0, 32.0), MaxFaces(2600)), defaults=_WHALE),
    "whale_fin": Archetype(build=build_whale_fin, label="空クジラの胸びれ", rules=(SizeRange("x", 14.0, 20.0), MaxFaces(1800)), defaults={**_WHALE, "side": 1.0}),
    "meteor": Archetype(
        build=build_meteor, label="燃える岩",
        # 夜空に何個も降るので、軽くする
        rules=(OriginInside("core"), SizeRange("x", 1.8, 2.5), MaxFaces(3000)),
        defaults={"rock_material": "MeteorRock", "glow_material": "MeteorGlow", "seed": 3, "plates": 11, "crack": 0.15},
    ),
    "toy_balloon": Archetype(
        build=build_toy_balloon, label="風船",
        # 空いっぱいに 60 個ほど並ぶ
        rules=(OriginInside("balloon"), SizeRange("x", 1.4, 2.0), MaxFaces(520)),
        defaults={"segments": 18, "skin_material": "ToyBalloon", "string_material": "PlaneAccent"},
    ),
    "supply": Archetype(
        build=build_supply, label="補給の気球",
        rules=(SizeRange("x", 8.0, 14.0), MaxFaces(3200)),
        defaults={
            "gores": 12, "radius": 5.0, "crate": 3.4, "drop": 4.2, "mark": "cross",
            "first_material": "SupplyGreen", "second_material": "PlaneAccent", "trim_material": "PlaneTrim", "dark_material": "PlaneDark",
            "crate_material": "PlaneAccent", "mark_material": "SupplyGreen",
        },
    ),
    "race_ring": Archetype(
        build=build_race_ring, label="レースの石の輪",
        rules=(SizeRange("x", 28.0, 36.0), MaxFaces(1500)),
        defaults={"seed": 5, "inner": 13.0, "wall": 3.0, "depth": 3.4, "stones": 22},
    ),
    "race_glow": Archetype(build=build_race_glow, label="輪の光る帯", rules=(SizeRange("x", 24.0, 28.0), MaxFaces(700)),
                           defaults={"radius": 12.8, "wire": 0.55, "glow_material": "ShotGlow"}),
    "bolt": Archetype(build=build_bolt, label="雷", rules=(SizeRange("z", 0.99, 1.01), MaxFaces(400)),
                      defaults={"glow_material": "ShotGlow", "seed": 1, "steps": 13, "width": 0.021, "branches": (3, 6, 8)}),
    "coin": Archetype(build=build_coin, label="金貨", rules=(SizeRange("x", 0.9, 1.1), MaxFaces(260)), defaults={"gold_material": "GoldBody", "mark_material": "PlaneTrim"}),
}

EVENT_MODELS: dict[str, ModelDef] = {
    "Enemy_Battleship01": ModelDef("battleship", label="空中戦艦"),
    "Whale_Body01": ModelDef("whale_body", label="空クジラの胴"),
    "Whale_Tail01": ModelDef("whale_tail", label="空クジラの尾"),
    "Whale_Fluke01": ModelDef("whale_fluke", label="空クジラの尾びれ"),
    "Whale_FinL": ModelDef("whale_fin", label="空クジラの胸びれ(左)"),
    "Whale_FinR": ModelDef("whale_fin", label="空クジラの胸びれ(右)", params={"side": -1.0}),
    "Event_Meteor01": ModelDef("meteor", label="燃える岩"),
    "Event_Balloon01": ModelDef("toy_balloon", label="風船"),
    "Event_SupplyRepair": ModelDef("supply", label="補給の気球(修理)"),
    "Event_SupplyPower": ModelDef("supply", label="補給の気球(武器の強化)", params={"mark": "chevron", "first_material": "PlaneTrim", "mark_material": "PlaneBody"}),
    "Race_Ring01": ModelDef("race_ring", label="レースの石の輪"),
    "Race_Glow01": ModelDef("race_glow", label="輪の光る帯"),
    "Fx_Bolt01": ModelDef("bolt", label="雷"),
    "Fx_Bolt02": ModelDef("bolt", label="雷(形違い)", params={"seed": 8, "branches": (2, 5, 9)}),
    "Fx_Coin01": ModelDef("coin", label="金貨"),
}
