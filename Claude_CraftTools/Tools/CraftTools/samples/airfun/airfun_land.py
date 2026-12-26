"""AirFun の景色の部品: 島の地面・木・茂み・花・岩・滝。airfun_scenery.py が使う.

島は「草のかぶせ物・崖の段・垂れ下がる底」を重ねた、積み木のような形。草の縁は、ケーキの飾りのように丸く垂らす。
"""

from __future__ import annotations

import functools
import math
import random

import numpy as np

from model_api import MeshData, Solid, Vec3, ball, bumpy, carve, drum, egg, melt, pill, placed, ring_stack, skin

TAU: float = 2.0 * math.pi

# 上から見た島の形。丸(中心 x, y, 半径)を重ねて表す
Lobe = tuple[float, float, float]

# 草の層の厚みと、崖より外へ張り出す量(m)
GRASS_THICK: float = 2.4
GRASS_LIP: float = 0.9
# 草の縁の垂れの間隔(m)
DRIP_STEP: float = 3.0
# 木の葉の面の大きさ(m)。島の土台より近くで見るので細かくする
LEAF_CELL: float = 0.62
# 池の水面の高さと、掘り下げる深さ(m)
POND_LEVEL: float = -0.45
POND_DEPTH: float = 0.8


# ----------------------------------------------------------------------
# 共通
# ----------------------------------------------------------------------


def add_solids(mesh: MeshData, name: str, solids: list[Solid], material: str) -> None:
    for index, solid in enumerate(solids, 1):
        mesh.add_part(f"{name}{index}", *solid, material, closed=True, smooth=True)


def add_collision(mesh: MeshData, solid: Solid) -> None:
    """粗い凸の形を、当たり判定用の子として足す."""
    child = MeshData(f"Col{sum(c.collision for c in mesh.children) + 1}", collision=True)
    child.add_part("hull", *solid, "SceneryCollision", closed=True)
    mesh.children.append(child)


def round_stack(center: tuple[float, float], levels: list[tuple[float, float]], segments: int = 10) -> Solid:
    """(高さ, 半径) を下から並べた回転体."""
    x, y = center
    rings = [[(x + r * math.cos(TAU * i / segments), y + r * math.sin(TAU * i / segments), z) for i in range(segments)] for z, r in levels]
    return ring_stack(rings, (x, y, levels[0][0]), (x, y, levels[-1][0]))


# ----------------------------------------------------------------------
# 島の土台
# ----------------------------------------------------------------------


class Ground:
    """島の地面。物を置く高さを、実際の草の面から求める(丘やでこぼこの上に置いても、浮いたり埋まったりしない)."""

    def __init__(self, field, top: float) -> None:
        self._field = field
        self._heights = np.arange(top, -3.0, -0.05)

    def at(self, x: float, y: float, raised: float = 0.0) -> Vec3:
        column = np.column_stack([np.full_like(self._heights, x), np.full_like(self._heights, y), self._heights])
        below = np.flatnonzero(self._field(column) < 0.0)
        if not len(below):
            raise ValueError(f"({x:.1f}, {y:.1f}) は島の外。物を置けない")
        return (x, y, float(self._heights[below[0]]) + raised)


def add_ground(mesh: MeshData, p: dict) -> Ground:
    """島の土台(草と崖)を足し、物を置くための地面を返す."""
    lobes = p["lobes"]
    low = tuple(min(lobe[i] - lobe[2] for lobe in lobes) - 4.0 for i in range(2))
    high = tuple(max(lobe[i] + lobe[2] for lobe in lobes) + 4.0 for i in range(2))
    field = _grass_field(p)
    top = max((h for *_, h in p["hills"]), default=0.0) + 2.0
    mesh.add_part("grass", *skin(field, (*low, -9.0), (*high, top), p["cell"]), "SceneryGrass", closed=True, smooth=True)
    for index, (material, cliff) in enumerate(_cliff_fields(p).items()):
        mesh.add_part(f"cliff{index}", *skin(cliff, (*low, -p["depth"] - 5.0), (*high, 3.0), p["cell"]), material, closed=True, smooth=True)
    _add_ground_collision(mesh, p)
    return Ground(field, top)


def _middle(lobes: tuple[Lobe, ...]) -> tuple[float, float]:
    total = sum(r * r for _, _, r in lobes)
    return (sum(x * r * r for x, _, r in lobes) / total, sum(y * r * r for _, y, r in lobes) / total)


def _rim_points(lobes: tuple[Lobe, ...], grow: float, rng: random.Random) -> list[tuple[float, float]]:
    """島の縁に沿って、およそ DRIP_STEP おきに並ぶ点."""
    points = []
    for index, (cx, cy, r) in enumerate(lobes):
        count = max(6, round(TAU * r / DRIP_STEP))
        start = rng.uniform(0.0, TAU / count)
        others = [lobe for k, lobe in enumerate(lobes) if k != index]
        for i in range(count):
            angle = start + TAU * i / count
            x, y = cx + (r + grow) * math.cos(angle), cy + (r + grow) * math.sin(angle)
            if all(math.hypot(x - ox, y - oy) > other + grow - 0.4 for ox, oy, other in others):
                points.append((x, y))
    return points


def _grass_field(p: dict):
    """草の層。丘と、縁から丸く垂れる所を含む."""
    rng = random.Random(p["seed"])
    parts = [drum((x, y, -GRASS_THICK * 0.5), r + GRASS_LIP, GRASS_THICK, 1.0) for x, y, r in p["lobes"]]
    parts += [egg((x, y, 0.0), (r, r, h)) for x, y, r, h in p["hills"]]
    for x, y in _rim_points(p["lobes"], GRASS_LIP - 0.7, rng):
        length = rng.uniform(0.6, 3.4)
        parts.append(pill((x, y, -1.3), (x, y, -1.3 - length), rng.uniform(1.15, 1.5), 0.85))
    grass = bumpy(melt(parts, 1.3), 0.22, 7.0, p["seed"])
    if not p["pond"]:
        return grass
    # 池と流れの所を掘り下げる。掘らずに水を置くと、起伏のある草に隠れて途切れる
    dig = [drum((x, y, POND_LEVEL - POND_DEPTH + 10.0), r + 0.5, 20.0, 0.4) for x, y, r in water_discs(p)]
    return carve(grass, [melt(dig, 0.8)], 0.5)


def water_discs(p: dict) -> list[Lobe]:
    """水のある所(池と、手前の縁までの流れ)を、丸の並びで表す."""
    px, py, pr = p["pond"]
    width = p["fall_width"] * 0.5
    return [(px, py, pr), *((px, float(y), width) for y in np.arange(fall_lip(p) + width, py - pr + width, 1.2))]


def fall_lip(p: dict) -> float:
    """滝が落ち始める、島の手前の縁の Y."""
    px = p["pond"][0]
    return min(y - math.sqrt((r + GRASS_LIP) ** 2 - (px - x) ** 2) for x, y, r in p["lobes"] if abs(px - x) < r)


# 崖の段。(上端, 下端, 太さ)を、崖の深さと島の半径に対する割合で上から並べる。隣の段と少し重ねる
_CLIFF_STEPS: tuple[tuple[float, float, float], ...] = ((0.00, 0.30, 1.00), (0.24, 0.52, 0.84), (0.46, 0.74, 0.62))
# 崖のいちばん上の高さ(m)。草の層の中に隠す。でこぼこの分(roughness)を足しても、池の水面より低くする
_CLIFF_TOP: float = -1.6


def _cliff_fields(p: dict) -> dict:
    """崖。段ごとにすぼめ、明るい土と暗い土を交互に重ねる。いちばん下は、つららが寄り集まった尖った底にする."""
    depth = p["depth"]
    rng = random.Random(p["seed"] + 100)
    parts: dict[str, list] = {"SceneryCliff": [], "SceneryCliffDark": []}
    for lobes in _mountains(p["lobes"]):
        cx, cy = _middle(lobes)
        for index, (top, bottom, scale) in enumerate(_CLIFF_STEPS):
            z0, z1 = _CLIFF_TOP - depth * top, _CLIFF_TOP - depth * bottom
            dx, dy = (rng.uniform(-0.9, 0.9), rng.uniform(-0.9, 0.9)) if index else (0.0, 0.0)
            parts["SceneryCliffDark" if index % 2 else "SceneryCliff"] += [
                drum((cx + (x - cx) * scale + dx, cy + (y - cy) * scale + dy, (z0 + z1) * 0.5), max(r * scale, 1.8), z0 - z1,
                     min(2.2, (z0 - z1) * 0.35, max(r * scale, 1.8) * 0.8)) for x, y, r in lobes]
        biggest = max(r for _, _, r in lobes)
        for i in range(p["roots"]):
            # 1本目は真ん中の太くて長いつらら。残りはそのまわりに、外ほど短く
            angle, reach = rng.uniform(0.0, TAU), rng.uniform(0.18, 0.46) * biggest if i else 0.0
            x, y = cx + reach * math.cos(angle), cy + reach * math.sin(angle)
            end = _CLIFF_TOP - depth * (rng.uniform(0.94, 1.02) - 0.42 * reach / biggest)
            parts["SceneryCliffDark"].append(pill((x, y, -depth * 0.56), (x + rng.uniform(-1, 1), y + rng.uniform(-1, 1), end),
                                                  biggest * (0.40 if i == 0 else rng.uniform(0.20, 0.30)), 0.8))
    return {material: bumpy(melt(fields, 2.4), p["roughness"], 6.0, p["seed"] + 10 + i) for i, (material, fields) in enumerate(parts.items())}


def _mountains(lobes: tuple[Lobe, ...]) -> list[list[Lobe]]:
    """重なり合う丸ごとの組。離れた組を1つの山として扱うと、下の段が山と山の間へ寄ってしまう."""
    groups: list[list[Lobe]] = []
    for lobe in lobes:
        touching = [g for g in groups if any(math.hypot(lobe[0] - x, lobe[1] - y) < lobe[2] + r for x, y, r in g)]
        groups = [g for g in groups if g not in touching] + [[lobe, *(other for g in touching for other in g)]]
    return groups


def _add_ground_collision(mesh: MeshData, p: dict) -> None:
    depth = p["depth"]
    for x, y, r in p["lobes"]:
        add_collision(mesh, round_stack((x, y), [(_CLIFF_TOP - depth * 0.40, r * 0.80), (-1.6, r + GRASS_LIP * 0.5), (-0.1, r)]))
    for lobes in _mountains(p["lobes"]):
        biggest = max(r for _, _, r in lobes)
        add_collision(mesh, round_stack(_middle(lobes), [(-depth * 0.95, biggest * 0.10), (-depth * 0.70, biggest * 0.48),
                                                         (-depth * 0.36, biggest * 0.80)]))
    for x, y, r, h in p["hills"]:
        if h > 2.5:  # 低い起伏は、島の平らな当たり判定で足りる
            add_collision(mesh, round_stack((x, y), [(-0.5, r * 0.95), (h * 0.55, r * 0.78), (h * 0.95, r * 0.25)]))


# ----------------------------------------------------------------------
# 木・茂み・花・岩
# ----------------------------------------------------------------------

# 木の種類ごとの、幹の高さ・当たり判定の葉の半径と高さ(m)。
# 葉の当たり判定は見た目より小さくする(葉の端をかすっただけでぶつかるのは理不尽に感じる)
_TREES: dict[str, tuple[float, float, float]] = {"round": (2.6, 2.3, 3.6), "tall": (1.5, 1.5, 5.0), "wide": (3.2, 2.8, 3.0)}


@functools.lru_cache(maxsize=None)
def _leaves(kind: str) -> Solid:
    """葉のかたまり(幹の上端が原点)。round = 丸い木 / tall = 背の高い木 / wide = 横に広い木."""
    shapes = {
        "round": [ball((0.0, 0.0, 1.5), 2.3), ball((1.5, 0.5, 0.9), 1.6), ball((-1.4, 0.7, 1.0), 1.7), ball((0.1, -1.5, 0.9), 1.6),
                  ball((0.3, 0.4, 3.0), 1.5)],
        "tall": [egg((0.0, 0.0, 0.8), (1.9, 1.9, 1.7)), egg((0.0, 0.0, 2.8), (1.55, 1.55, 1.6)), egg((0.0, 0.0, 4.6), (1.1, 1.1, 1.6))],
        "wide": [egg((0.0, 0.0, 0.9), (3.0, 2.6, 1.5)), ball((1.9, 0.6, 1.3), 1.5), ball((-1.8, -0.4, 1.2), 1.6), ball((0.2, 0.2, 2.1), 1.7)],
    }
    field = bumpy(melt(shapes[kind], 0.45), 0.10, 1.6, seed=3)
    return skin(field, (-4.0, -4.0, -2.0), (4.5, 4.0, 7.2), LEAF_CELL)


@functools.lru_cache(maxsize=None)
def _trunk(height: float) -> Solid:
    """根元が広がった幹(根元が原点)。上端は葉の中へ入れる."""
    return round_stack((0.0, 0.0), [(-0.6, 0.85), (0.2, 0.62), (height * 0.5, 0.40), (height + 0.6, 0.36)], segments=9)


def add_tree(mesh: MeshData, name: str, foot: Vec3, kind: str, size: float, rng: random.Random) -> None:
    height, radius, crown = _TREES[kind]
    yaw = rng.uniform(0.0, TAU)
    lean = (rng.uniform(-0.07, 0.07), rng.uniform(-0.07, 0.07))
    x, y, z = foot
    top = z + height * size
    mesh.add_part(f"{name}_trunk", *placed(_trunk(height), foot, yaw, size=size), "SceneryTrunk", closed=True, smooth=True)
    mesh.add_part(f"{name}_leaves", *placed(_leaves(kind), (x, y, top), yaw, lean, size),
                  "SceneryLeafDeep" if kind == "tall" else "SceneryLeaf", closed=True, smooth=True)
    add_collision(mesh, round_stack((x, y), [(z, 0.6 * size), (top + 0.4 * size, radius * size), (top + crown * size, radius * 0.35 * size)], 8))


@functools.lru_cache(maxsize=None)
def bush() -> Solid:
    field = melt([ball((0.0, 0.0, 0.5), 1.25), ball((1.15, 0.2, 0.3), 0.95), ball((-1.0, 0.45, 0.3), 1.0), ball((0.2, -0.95, 0.25), 0.9)], 0.3)
    return skin(field, (-2.8, -2.6, -1.4), (2.8, 2.4, 2.4), 0.5)


@functools.lru_cache(maxsize=None)
def _flower() -> Solid:
    """花1輪(丸い粒)。空から見ると点にしか見えない大きさなので、花びらは作らない."""
    return round_stack((0.0, 0.0), [(-0.30, 0.22), (0.0, 0.46), (0.28, 0.30)], segments=6)


@functools.lru_cache(maxsize=None)
def boulder(seed: int) -> Solid:
    field = bumpy(melt([egg((0.0, 0.0, 0.0), (1.5, 1.2, 1.1)), egg((0.9, 0.5, -0.2), (0.9, 0.9, 0.8))], 0.3), 0.22, 1.1, seed)
    return skin(field, (-2.4, -2.2, -2.0), (2.8, 2.4, 2.0), 0.42)


def scatter(mesh: MeshData, ground: Ground, p: dict) -> None:
    """木・茂み・岩・花畑を、定義に書いた位置へ置く."""
    rng = random.Random(p["seed"] + 200)
    for index, (x, y, kind, size) in enumerate(p["trees"], 1):
        add_tree(mesh, f"tree{index}", ground.at(x, y), kind, size, rng)
    add_solids(mesh, "bush", [placed(bush(), ground.at(x, y, -0.15), rng.uniform(0.0, TAU), size=size) for x, y, size in p["bushes"]], "SceneryLeaf")
    for index, (x, y, size) in enumerate(p["boulders"], 1):
        spot = ground.at(x, y, 0.35 * size)
        mesh.add_part(f"boulder{index}", *placed(boulder(index % 3), spot, rng.uniform(0.0, TAU), size=size), "SceneryCliffDark", closed=True, smooth=True)
        if size >= 1.5:  # 小さい岩は、草の高さとほとんど変わらない
            z = spot[2]
            add_collision(mesh, round_stack((x, y), [(z - size, 1.1 * size), (z + 0.2 * size, 1.1 * size), (z + 0.9 * size, 0.5 * size)], 8))
    flowers: dict[str, list[Solid]] = {"SceneryPetal": [], "SceneryFlower": []}
    for x, y, radius, count in p["flowers"]:
        for i in range(count):
            angle, reach = rng.uniform(0.0, TAU), radius * math.sqrt(rng.uniform(0.0, 1.0))
            spot = ground.at(x + reach * math.cos(angle), y + reach * math.sin(angle), 0.22)
            flowers["SceneryFlower" if i % 3 == 0 else "SceneryPetal"].append(placed(_flower(), spot, size=rng.uniform(0.75, 1.15)))
    for material, solids in flowers.items():
        add_solids(mesh, material, solids, material)


# ----------------------------------------------------------------------
# 池と滝
# ----------------------------------------------------------------------

# 滝の帯の分割(縦・横)
_FALL_ROWS: int = 18
_FALL_COLUMNS: int = 8


def add_waterfall(mesh: MeshData, ground: Ground, p: dict) -> None:
    """池と、島の手前(-Y)の縁から空へ落ちる滝。滝は Unity で流れる模様の材質に替えるので、別のメッシュにする."""
    (px, py, pr), width = p["pond"], p["fall_width"]
    rng = random.Random(p["seed"] + 300)
    lip = fall_lip(p)
    water = melt([drum((x, y, POND_LEVEL - 0.8), r + 0.9, 1.6, 0.2) for x, y, r in water_discs(p)], 0.6)
    mesh.add_part("water", *skin(water, (px - pr - 3.0, lip - 6.0, POND_LEVEL - 3.0), (px + pr + 3.0, py + pr + 3.0, POND_LEVEL + 1.5), 0.8),
                  "SceneryWater", closed=True, smooth=True)

    stones = []
    for i in range(p["pond_stones"]):
        angle = TAU * (i + 0.5) / p["pond_stones"]
        x, y = px + (pr + 1.0) * math.cos(angle), py + (pr + 1.0) * math.sin(angle)
        if y < py and abs(x - px) < width * 0.75:  # 流れの口は空ける
            continue
        stones.append(placed(boulder(i % 3), ground.at(x, y, 0.1), rng.uniform(0.0, TAU), size=rng.uniform(0.6, 0.95)))
    add_solids(mesh, "pond_stone", stones, "SceneryStoneDark")
    mesh.children.append(_fall_sheet((px, lip - 0.4, POND_LEVEL), width, p["fall_drop"]))


def _fall_sheet(lip: Vec3, width: float, drop: float) -> MeshData:
    """滝の帯。流れ出してから真下へ曲がり、下ほど広がる。UV は横・縦とも 0〜1(縦は下が 1)."""
    x0, y0, z0 = lip
    verts: list[Vec3] = []
    for i in range(_FALL_ROWS + 1):
        t = i / _FALL_ROWS
        y = y0 + 1.6 - 4.2 * (1.0 - math.exp(-3.2 * t))
        z = z0 + 0.12 - drop * t * t * (0.35 + 0.65 * t) - 1.2 * t
        half = width * (0.46 + 0.30 * t)
        for j in range(_FALL_COLUMNS + 1):
            side = 2.0 * j / _FALL_COLUMNS - 1.0
            verts.append((x0 + half * side, y - 1.1 * (1.0 - side * side) * min(1.0, 3.0 * t), z))
    faces, uvs = [], []
    for i in range(_FALL_ROWS):
        for j in range(_FALL_COLUMNS):
            corners = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            faces.append(tuple(r * (_FALL_COLUMNS + 1) + c for r, c in corners))
            uvs.append(tuple((c / _FALL_COLUMNS, r / _FALL_ROWS) for r, c in corners))
    sheet = MeshData("Waterfall")
    sheet.add_part("fall", verts, faces, "SceneryFall", closed=False, smooth=True, uvs=uvs)
    return sheet
