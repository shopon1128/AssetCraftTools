"""AirFun の景色(空に浮かぶ島・岩・遺跡・雲)の型とモデル。model_defs.py が読み込む.

作者が決めたこと(2026-12-25):
    自然(丸い木・花・岩・滝)と、古い遺跡(崩れた石柱・アーチ・苔むした塔)。人の暮らし(風車・小屋)は入れない。
    遺跡と岩のアーチは、くぐり抜けて遊べる場所にする。

大きさの方針:
    機体(全幅 約 6m)が 20m ほど横を通り抜けたときに形が分かる大きさにそろえる(木 4〜8m・花 1m・遺跡の石 2〜3m)。
    くぐる所の内幅は 16m 以上。曲がりながらでも抜けられる幅。

座標の約束: Z が上 / -Y が正面 / 単位メートル。島の原点は草の面の高さの中央。岩・輪・雲の原点は中心。

当たり判定: 子の Col1, Col2, ... が粗い凸の形。Unity ではこれだけを Collider にする(見た目の面の数だと重すぎる)。
    花・茂み・草の垂れ・雲には付けない(かすっただけでぶつかるのは理不尽に感じるため)。

要るモデルの一覧(名前 → 型 → 用途):
    Island_Small01  → island → 小さな丸い島。丸い木が数本
    Island_Small02  → island → 小さな島。折れた石柱が立つ
    Island_Mid01    → island → 森の島
    Island_Mid02    → island → 花畑と丘の島
    Island_Arch01   → island → 2つの山を橋の形の岩がつなぐ。橋の下をくぐれる
    Island_Fall01   → island → 池と滝のある大きな島
    Island_Ruins01  → island → 塔とアーチと石柱の残る大きな島。アーチをくぐれる
    Ruins_Ring01    → ring   → 空に浮かぶ石の輪。くぐれる
    Rock_01〜03     → rock   → 浮いている岩
    Cloud_01〜04    → cloud  → 近くを通り抜ける雲。材質は Unity で雲のシェーダーに差し替える
"""

from __future__ import annotations

import math
import random

from airfun_land import TAU, add_collision, add_ground, add_solids, add_waterfall, boulder, bush, round_stack, scatter
from airfun_ruins import Masonry
from model_api import (
    Archetype,
    MaxFaces,
    MeshData,
    ModelDef,
    SizeRange,
    ball,
    bumpy,
    egg,
    melt,
    pill,
    placed,
    ring_stack,
    skin,
)

# 島の土台の面の大きさ(m)
GROUND_CELL: float = 1.05
# 雲の底(原点より下)を縮める割合
_CLOUD_BOTTOM: float = 0.45
# 点を螺旋に並べるとき、どこも同じ混み具合になる角度(黄金角)
_GOLDEN_ANGLE: float = math.pi * (3.0 - math.sqrt(5.0))


# ----------------------------------------------------------------------
# 島
# ----------------------------------------------------------------------


def build_island(mesh: MeshData, p: dict) -> None:
    ground = add_ground(mesh, p)
    if p["pond"]:
        add_waterfall(mesh, ground, p)
    if p["bridge"]:
        _add_bridge(mesh, p)
    scatter(mesh, ground, p)

    stones = Masonry(mesh, "stone", p["seed"] + 400)
    for x, y, radius, drums, whole in p["columns"]:
        stones.column(ground.at(x, y), radius, drums, 2.1, whole)
    for x, y, radius, yaw in p["fallen"]:
        stones.fallen_drum(ground.at(x, y), radius, 2.4, yaw)
    for x, y, yaw, heights in p["walls"]:
        stones.wall(ground.at(x, y), yaw, heights, (3.0, 1.7, 1.9))
    for x, y, yaw, inner, spring in p["arches"]:
        stones.arch(ground.at(x, y), yaw, inner, spring, 2.6, 3.4)
    for x, y, radius, height, broken_side in p["towers"]:
        stones.tower(ground.at(x, y), radius, 1.5, height, 9, 10, broken_side)
    for x, y, z, spread in p["moss"]:
        stones.moss((x, y, z), spread)


def _add_bridge(mesh: MeshData, p: dict) -> None:
    """2つの山をつなぐ、反った岩の橋。上に草をのせる。(左端 x, 右端 x, 太さ, 反りの高さ)."""
    left, right, radius, rise = p["bridge"]
    count = 8
    path = [(left + (right - left) * i / count, rise * math.sin(math.pi * i / count)) for i in range(count + 1)]

    def beam(width: float, below: float) -> list:
        return [pill((x0, 0.0, z0 - below), (x1, 0.0, z1 - below), width) for (x0, z0), (x1, z1) in zip(path, path[1:])]

    low, high = (left - 9.0, -radius - 4.0, -radius * 2.0 - 7.0), (right + 9.0, radius + 4.0, rise + 5.0)
    rock = bumpy(melt(beam(radius, radius + 1.0), 1.5), 0.55, 5.0, p["seed"] + 30)
    mesh.add_part("bridge_rock", *skin(rock, low, high, p["cell"]), "SceneryCliff", closed=True, smooth=True)
    # 草は、橋の上半分だけに見えるよう、岩より少し太い棒を上へずらして重ねる
    grass = bumpy(melt(beam(radius * 0.82, radius * 0.55), 1.5), 0.25, 5.0, p["seed"] + 31)
    mesh.add_part("bridge_grass", *skin(grass, low, high, p["cell"]), "SceneryGrass", closed=True, smooth=True)

    def ring(x: float, z: float) -> list:
        """当たり判定の断面(橋の向きに垂直な八角形)."""
        return [(x, radius * math.cos(TAU * i / 8), z - radius - 0.4 + radius * math.sin(TAU * i / 8)) for i in range(8)]

    for (x0, z0), (x1, z1) in zip(path[0:-1:2], path[2::2]):
        add_collision(mesh, ring_stack([ring(x0, z0), ring(x1, z1)], (x0, 0.0, z0 - radius - 0.4), (x1, 0.0, z1 - radius - 0.4)))


# ----------------------------------------------------------------------
# 空に浮かぶ石の輪・岩・雲
# ----------------------------------------------------------------------


def build_ring(mesh: MeshData, p: dict) -> None:
    """石の輪。下側は土と草のかたまりに埋もれている."""
    stones = Masonry(mesh, "stone", p["seed"])
    stones.ring((0.0, 0.0, 0.0), p["inner"], p["wall"], p["depth"], p["stones"], p["missing"])
    base = -p["inner"] - p["wall"]
    rng = random.Random(p["seed"])
    earth = [egg((0.0, 0.0, base - 1.2), (8.0, 4.6, 3.0)), egg((4.6, 0.5, base - 0.2), (4.2, 3.6, 2.4)), egg((-5.0, -0.4, base - 0.1), (4.0, 3.4, 2.3)),
             pill((0.6, 0.0, base - 2.5), (1.2, 0.4, base - 8.5), 2.8, 0.8), pill((-3.0, 0.3, base - 2.0), (-3.8, 0.0, base - 5.8), 1.9, 0.7)]
    mesh.add_part("earth", *skin(bumpy(melt(earth, 1.8), 0.4, 4.0, p["seed"]), (-13.0, -8.0, base - 12.0), (13.0, 8.0, base + 6.0), 0.8),
                  "SceneryCliff", closed=True, smooth=True)
    turf = [egg((0.0, 0.0, base + 1.2), (7.6, 4.6, 1.3)), egg((5.4, 0.5, base + 1.7), (3.9, 3.6, 1.3)), egg((-5.6, -0.4, base + 1.7), (3.7, 3.4, 1.3))]
    turf += [pill((x, y, base + 0.9), (x, y, base - rng.uniform(0.2, 1.8)), 1.0, 0.7)
             for x, y in ((-8.2, -1.2), (-5.2, -3.4), (-1.5, -4.2), (2.4, -4.1), (6.2, -2.8), (8.4, 0.6), (5.0, 3.6), (0.4, 4.2), (-4.4, 2.7))]
    mesh.add_part("turf", *skin(bumpy(melt(turf, 0.9), 0.15, 3.0, p["seed"] + 1), (-13.0, -8.0, base - 4.0), (13.0, 8.0, base + 6.0), 0.7),
                  "SceneryGrass", closed=True, smooth=True)
    add_solids(mesh, "bush", [placed(bush(), (x, y, base + 2.6), yaw, size=size) for x, y, yaw, size in ((-6.0, -1.8, 0.4, 0.9), (6.4, 1.2, 2.0, 0.75))], "SceneryLeaf")
    add_collision(mesh, round_stack((0.0, 0.0), [(base - 7.0, 1.4), (base - 1.0, 6.4), (base + 2.2, 6.0)], 8))
    # 抜け落ちた石のかけらが、まだそばに浮いている
    gap = math.pi - TAU * (sum(p["missing"]) / len(p["missing"]) + 0.5) / p["stones"]
    middle = p["inner"] + p["wall"] * 0.5
    for reach, turn, size in ((3.4, 0.12, 1.0), (6.2, -0.10, 0.7), (2.2, -0.22, 0.6)):
        spot = ((middle + reach) * math.cos(gap + turn), 0.6 * size, (middle + reach) * math.sin(gap + turn))
        mesh.add_part(f"chip{size}", *placed(boulder(1), spot, turn * 9.0, (0.5, 0.3), size), "SceneryStoneDark", closed=True, smooth=True)
    for angle, spread in ((2.30, 1.7), (1.35, 1.4), (0.35, 1.5)):
        reach = p["inner"] + p["wall"] + 0.05
        stones.moss((reach * math.cos(angle), 0.0, reach * math.sin(angle)), spread)


def build_rock(mesh: MeshData, p: dict) -> None:
    """浮いている岩。島と同じ段の崖を、細く小さくした形."""
    ground = add_ground(mesh, p)
    add_solids(mesh, "bush", [placed(bush(), ground.at(x, y, -0.15), x * 3.0, size=size) for x, y, size in p["bushes"]], "SceneryLeaf")


def build_cloud(mesh: MeshData, p: dict) -> None:
    """積雲。大きな玉のまわりに小さな玉をたくさん付けて、もこもこの輪郭を作る。底はやや平らにする."""
    rng = random.Random(p["seed"])
    middle = max(z + r for _, _, z, r in p["cores"]) * 0.5
    puffs = [ball((x, y, z), r) for x, y, z, r in p["cores"]]
    for x, y, z, r in p["cores"]:
        for i in range(p["puffs"]):
            # 玉の上側と横へ、螺旋に散らす(乱数だけで置くと、玉が固まってはげた所ができる)
            up = 0.92 - 1.12 * (i + 0.5) / p["puffs"]
            around = i * _GOLDEN_ANGLE + rng.uniform(-0.35, 0.35)
            flat = math.sqrt(1.0 - up * up)
            size = r * rng.uniform(0.34, 0.52)
            reach = r * rng.uniform(0.74, 0.90)
            puffs.append(ball((x + reach * flat * math.cos(around), y + reach * flat * math.sin(around), z + reach * up), size))
    low = tuple(min(core[i] - core[3] * 1.5 for core in p["cores"]) for i in range(3))
    high = tuple(max(core[i] + core[3] * 1.5 for core in p["cores"]) for i in range(3))
    verts, faces = skin(melt(puffs, p["melt"]), low, high, p["cell"])
    # 底を平らに近づける。底より下を縮めるだけなので、面はつながったまま
    verts = [(x, y, (z if z > 0.0 else z * _CLOUD_BOTTOM) - middle) for x, y, z in verts]
    mesh.add_part("cloud", verts, faces, "SceneryCloud", closed=True, smooth=True)
    # 雲のシェーダーは面を法線の向きへ押し出す。角を立てると、そこから面が裂ける
    mesh.smooth_angle = math.pi


# ----------------------------------------------------------------------
# 型とモデル
# ----------------------------------------------------------------------

SCENERY_ARCHETYPES: dict[str, Archetype] = {
    "island": Archetype(
        build=build_island,
        label="空に浮かぶ島",
        rules=(SizeRange("x", 20.0, 80.0), MaxFaces(30000)),
        defaults={
            "seed": 1, "cell": GROUND_CELL,
            "lobes": ((0.0, 0.0, 10.0),),  # 上から見た形。(x, y, 半径)
            "depth": 20.0,  # 草の面から、いちばん下までの深さ
            "roots": 5,  # 底に垂れ下がるつららの数
            "roughness": 0.7,  # 崖のでこぼこの大きさ
            "hills": (),  # 丘。(x, y, 半径, 高さ)
            "trees": (),  # 木。(x, y, 種類, 大きさ)
            "bushes": (),  # 茂み。(x, y, 大きさ)
            "boulders": (),  # 岩。(x, y, 大きさ)
            "flowers": (),  # 花畑。(x, y, 半径, 花の数)
            "columns": (),  # 石柱。(x, y, 半径, 石の数, 上まで残っているか)
            "fallen": (),  # 倒れた石柱。(x, y, 半径, 向き)
            "walls": (),  # 崩れた壁。(x, y, 向き, 列ごとの段数)
            "arches": (),  # くぐれる門。(x, y, 向き, 内側の幅の半分, まっすぐな柱の高さ)
            "towers": (),  # 塔。(x, y, 半径, 高さ, 崩れている側の角度)
            "moss": (),  # 苔。(x, y, z, 広がり)
            "bridge": (),  # 岩の橋。(左端 x, 右端 x, 太さ, 反りの高さ)
            "pond": (),  # 池。(x, y, 半径)。手前(-Y)の縁から滝が落ちる
            "pond_stones": 13, "fall_width": 5.0, "fall_drop": 34.0,
        },
    ),
    "ring": Archetype(
        build=build_ring,
        label="空に浮かぶ石の輪",
        rules=(SizeRange("z", 28.0, 46.0), MaxFaces(8000)),
        defaults={"seed": 5, "inner": 10.0, "wall": 2.7, "depth": 3.6, "stones": 22, "missing": (12, 13)},
    ),
    "rock": Archetype(
        build=build_rock,
        label="浮いている岩",
        rules=(SizeRange("z", 10.0, 45.0), MaxFaces(5000)),
        # 書き方は島と同じ。岩には池も丘も無いが、土台の作り方を島と共有するので項目は置いておく
        defaults={"seed": 1, "cell": 0.75, "lobes": ((0.0, 0.0, 4.0),), "depth": 20.0, "roots": 2, "roughness": 0.55, "hills": (), "pond": (), "bushes": ()},
    ),
    "cloud": Archetype(
        build=build_cloud,
        label="近くの雲",
        rules=(SizeRange("x", 25.0, 110.0), MaxFaces(6000)),
        # cores は大きな玉 (x, y, z, 半径)。底は z = 0 のあたり。puffs は玉1つに付ける小さな玉の数
        defaults={"seed": 1, "cell": 1.7, "cores": ((0.0, 0.0, 6.0, 10.0),), "puffs": 14, "melt": 0.8},
    ),
}

SCENERY_MODELS: dict[str, ModelDef] = {
    "Island_Small01": ModelDef("island", label="小さな丸い島", params={
        "seed": 11, "lobes": ((0.0, 0.0, 10.5), (6.0, 3.0, 7.5)), "depth": 21.0,
        "hills": ((-2.0, 1.0, 6.0, 1.3),),
        "trees": ((-3.0, 2.5, "round", 1.15), (3.0, 5.0, "round", 0.85), (8.5, 3.0, "tall", 0.95)),
        "bushes": ((-7.0, -1.0, 0.9), (1.5, -6.5, 0.8), (9.5, -0.8, 0.75)), "boulders": ((-3.0, -5.5, 1.0), (5.2, -2.0, 0.7)),
        "flowers": ((2.5, -1.5, 3.0, 9), (-7.0, 4.5, 1.8, 6)),
    }),
    "Island_Small02": ModelDef("island", label="石柱の残る小さな島", params={
        "seed": 23, "lobes": ((0.0, 0.0, 9.5), (-6.0, 2.0, 7.0), (4.0, -4.5, 6.5)), "depth": 18.0, "roots": 4,
        "trees": ((-8.5, 3.5, "wide", 1.0),),
        "bushes": ((-3.0, -5.0, 0.8), (6.5, 3.0, 1.0)), "boulders": ((-9.5, -1.0, 0.8),),
        "flowers": ((-2.0, 6.5, 2.2, 7),),
        "columns": ((0.0, 2.0, 1.05, 4, True), (5.0, -1.5, 1.05, 2, False), (-3.5, -1.5, 1.05, 1, False)),
        "fallen": ((3.0, -6.8, 1.05, 0.6),),
        "moss": ((5.0, -1.5, 5.4, 1.0),),
    }),
    "Island_Mid01": ModelDef("island", label="森の島", params={
        "seed": 37, "lobes": ((0.0, 0.0, 14.0), (10.0, 5.0, 10.0), (-9.0, -5.0, 9.5)), "depth": 29.0, "roots": 6,
        "hills": ((2.0, 4.0, 9.0, 3.0), (-9.0, -4.0, 6.0, 1.4)),
        "trees": ((1.0, 5.0, "round", 1.35), (6.5, 8.0, "tall", 1.15), (-4.5, 6.5, "tall", 1.3), (12.5, 3.0, "round", 1.1),
                  (-11.5, -4.0, "wide", 1.1), (-6.5, -8.5, "round", 0.95), (7.0, -1.0, "wide", 0.9), (14.5, 9.0, "tall", 0.95),
                  (-9.5, 3.0, "round", 0.8)),
        "bushes": ((-2.0, -9.0, 1.1), (4.0, -7.5, 0.9), (-14.5, -8.0, 0.8), (17.0, 4.0, 0.9), (9.5, 12.0, 0.8)),
        "boulders": ((1.0, -5.0, 1.6), (3.4, -4.0, 0.8), (-14.8, -2.0, 0.9)),
        "flowers": ((-3.0, -4.0, 3.0, 10), (11.0, -2.0, 2.2, 7)),
    }),
    "Island_Mid02": ModelDef("island", label="花畑の島", params={
        "seed": 41, "lobes": ((0.0, 0.0, 15.0), (-10.0, 6.0, 10.5), (9.0, -6.0, 10.0)), "depth": 26.0, "roots": 5,
        "hills": ((-6.0, 5.0, 10.0, 4.2), (8.0, -5.0, 7.0, 1.6)),
        "trees": ((-6.0, 5.5, "wide", 1.6), (12.5, -8.0, "round", 1.0), (4.0, 11.0, "tall", 1.1), (7.5, 9.0, "tall", 0.85)),
        "bushes": ((-15.5, 9.0, 1.0), (-13.0, 0.5, 0.8), (15.0, -3.0, 0.9), (0.5, -13.0, 1.0)),
        "boulders": ((-2.0, -10.0, 1.1), (11.5, 2.0, 1.5)),
        "flowers": ((2.0, -3.0, 6.0, 26), (6.0, -11.0, 3.2, 10), (-9.0, -3.5, 3.0, 10), (5.0, 4.0, 3.0, 9)),
    }),
    "Island_Arch01": ModelDef("island", label="岩の橋の島", params={
        "seed": 53, "lobes": ((-23.0, 0.0, 12.5), (-28.0, 6.0, 8.0), (23.0, 0.0, 11.5), (27.0, -6.0, 8.0)), "depth": 27.0, "roots": 4,
        "bridge": (-14.0, 14.0, 3.6, 5.0),
        "trees": ((-25.0, 3.0, "round", 1.3), (-30.5, 7.0, "tall", 1.1), (-19.5, -6.5, "round", 0.9), (25.0, 2.0, "wide", 1.2), (28.5, -8.0, "tall", 1.05)),
        "bushes": ((-31.0, -1.0, 0.9), (18.0, 6.5, 0.9), (22.0, -9.0, 0.8)), "boulders": ((-22.0, 9.0, 1.0), (31.0, -2.5, 1.2)),
        "flowers": ((-24.0, -4.0, 3.0, 9), (21.0, -3.5, 3.0, 9)),
    }),
    "Island_Fall01": ModelDef("island", label="滝の島", params={
        "seed": 67, "lobes": ((0.0, 0.0, 19.0), (14.0, 7.0, 13.0), (-13.0, 6.0, 13.5)), "depth": 36.0, "roots": 7,
        "hills": ((-13.0, 9.0, 11.0, 6.0), (13.0, 10.0, 10.0, 4.0), (-3.0, 14.0, 9.0, 3.0)),
        "pond": (0.0, -5.0, 7.0), "fall_width": 6.0, "fall_drop": 38.0,
        "trees": ((-14.0, 9.0, "round", 1.6), (-20.0, 6.0, "tall", 1.35), (-8.5, 13.0, "tall", 1.2), (13.0, 11.0, "wide", 1.5),
                  (20.0, 6.0, "round", 1.1), (7.0, 15.0, "round", 1.0), (11.5, -4.5, "round", 0.95), (-14.5, -3.0, "wide", 1.0),
                  (22.0, 12.0, "tall", 1.0)),
        "bushes": ((9.5, 1.0, 1.1), (-9.5, -1.0, 1.0), (-12.0, -9.0, 0.9), (12.0, -11.0, 0.9), (0.0, 7.5, 1.0)),
        "boulders": ((-6.0, -14.5, 1.3), (6.5, -14.8, 1.6), (9.0, -13.0, 0.8), (17.0, 1.0, 1.1)),
        "flowers": ((-9.5, 4.0, 3.0, 10), (10.5, 5.0, 3.0, 9), (15.0, -2.5, 2.4, 7)),
    }),
    "Island_Ruins01": ModelDef("island", label="遺跡の島", params={
        "seed": 79, "lobes": ((0.0, 0.0, 20.0), (15.0, 5.0, 14.0), (-15.0, 3.0, 13.5)), "depth": 34.0, "roots": 6,
        "hills": ((-15.0, 7.0, 9.0, 1.6),),
        "towers": ((-14.0, 5.0, 5.6, 17.0, 0.7),),
        "arches": ((9.5, 1.0, 0.0, 8.5, 7.5),),
        "columns": ((-3.5, -8.0, 1.25, 4, True), (-3.5, -15.0, 1.25, 3, False), (3.0, -17.0, 1.25, 1, False), (-9.5, -12.5, 1.25, 5, True), (23.5, 9.0, 1.25, 2, False)),
        "fallen": ((1.5, -11.5, 1.25, 1.1), (19.5, -5.5, 1.25, 0.3)),
        "walls": ((6.0, 14.5, 0.12, (1, 3, 4, 3, 2, 1)), (-23.0, -3.0, 1.35, (2, 2, 1))),
        "trees": ((-3.0, 11.5, "round", 1.3), (21.0, 13.5, "wide", 1.1), (-22.5, 10.5, "tall", 1.2), (15.0, -5.5, "round", 0.8)),
        "bushes": ((-8.0, 0.5, 1.1), (-19.0, -4.0, 1.0), (10.0, -13.5, 0.9), (25.5, 3.5, 0.9), (0.0, 5.0, 0.8)),
        "boulders": ((-14.0, -10.5, 1.0), (13.5, 12.0, 1.0)),
        "flowers": ((9.0, -7.5, 3.4, 12), (0.0, -4.5, 2.6, 8), (-20.5, 0.5, 2.0, 6)),
        "moss": ((9.5, 1.0, 19.9, 2.2), (2.0, 1.0, 16.6, 1.5), (-3.5, -15.0, 7.4, 1.2), (6.0, 14.6, 7.3, 1.7), (-17.8, 3.0, 17.4, 1.7)),
    }),
    "Ruins_Ring01": ModelDef("ring", label="空に浮かぶ石の輪"),
    "Rock_01": ModelDef("rock", label="細長い岩", params={"seed": 3, "lobes": ((0.0, 0.0, 3.6), (1.6, 1.0, 2.8)), "depth": 22.0, "bushes": ((0.4, 0.6, 0.9),)}),
    "Rock_02": ModelDef("rock", label="ずんぐりした岩", params={"seed": 8, "lobes": ((0.0, 0.0, 5.2), (-3.2, 1.4, 3.8)), "depth": 15.0, "bushes": ((-2.5, 1.5, 1.0), (2.2, -1.4, 0.7))}),
    "Rock_03": ModelDef("rock", label="高くそびえる岩", params={"seed": 14, "lobes": ((0.0, 0.0, 4.8), (2.4, -1.8, 3.6)), "depth": 35.0, "roots": 3, "bushes": ((-1.0, 1.2, 1.1),)}),
    "Cloud_01": ModelDef("cloud", label="大きな雲", params={
        "seed": 2, "cell": 2.0, "puffs": 16, "melt": 1.0,
        "cores": ((0.0, 0.0, 12.0, 13.5), (-17.0, 3.0, 7.0, 10.5), (17.0, -3.0, 8.0, 11.0), (-30.0, -1.0, 4.0, 7.0), (31.0, 2.0, 4.0, 7.0), (4.0, 10.0, 6.0, 9.5), (-6.0, -10.0, 5.0, 8.5)),
    }),
    "Cloud_02": ModelDef("cloud", label="まるい雲", params={
        "seed": 7, "puffs": 16, "cores": ((0.0, 0.0, 11.0, 11.5), (-11.0, 2.0, 5.0, 8.0), (11.5, -1.0, 5.5, 8.5), (1.0, 8.5, 4.5, 7.5)),
    }),
    "Cloud_03": ModelDef("cloud", label="小さな雲", params={
        "seed": 9, "cell": 1.3, "puffs": 13, "melt": 0.6, "cores": ((0.0, 0.0, 4.5, 6.2), (-7.5, 1.0, 2.5, 4.6), (7.5, -0.8, 2.8, 4.8)),
    }),
    "Cloud_04": ModelDef("cloud", label="たなびく雲", params={
        "seed": 12, "puffs": 12, "cores": ((-34.0, 2.0, 2.5, 5.0), (-22.0, -1.0, 4.0, 7.0), (-8.0, 1.5, 5.5, 8.5), (7.0, -1.0, 4.5, 7.5), (20.0, 1.0, 5.0, 8.0), (33.0, -1.5, 2.8, 5.5)),
    }),
}
