"""実例: MyRogueTD の戦闘マップの外側(余白)に敷く背景。テーマ 4 種(森・荒野・雪山・魔王城).

出典: MyRogueTD の Tools/SpriteGen/background_data.py(2026-11-18 移植。値は元のまま)。
マップと同じく真上から見た絵にする。Unity では 1 枚を並べて画面全体を覆うので、上下左右の端がつながる絵にする
(部品は sprite_api の tiles.WrapCanvas が反対側の端に描き足す)。乱数はテーマごとに種を固定し、何度書き出しても同じ絵にする。
キャラや敵と違い、背景は描き方そのものがテーマの中身なので、描く処理もここに置く。
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from sprite_api import WHITE, Frame, mix, scale, tiles

TILE_PX = 256  # 1 枚の大きさ(px)。端がつながるので、Unity で何枚並べても継ぎ目が出ない
PIXELS_PER_UNIT = 32  # マップのタイル(1 マス 32px)と同じ細かさ
SHADOW_OFFSET = (3, 4)  # 木や岩の影をずらす量(光は左上から)
TREE_POINTS = 16  # 針葉樹の葉の星形の頂点数(外と内が交互)
TREE_INNER_RATE = 0.78  # 星形の内側の頂点の、外側に対する半径の割合
# 背景はマップやキャラより目立たせない。描いた後に、彩度・明るさ・コントラストを落としてぼかす
SATURATION = 0.55
BRIGHTNESS = 0.72
CONTRAST = 0.65
BLUR_RADIUS = 2.5  # px


def scatter(rng: random.Random, count: int, min_gap: float) -> list[tuple[float, float]]:
    return tiles.scatter(TILE_PX, rng, count, min_gap)


# ---------------------------------------------------------------------------
# 森: 草地に丸い木の茂みと、花・草むら
# ---------------------------------------------------------------------------
def draw_forest(rng: random.Random) -> tiles.WrapCanvas:
    grass = (74, 120, 58)
    canvas = tiles.WrapCanvas(TILE_PX, grass)
    tiles.speckle(canvas, rng, [scale(grass, 0.85), scale(grass, 1.12), (92, 140, 66)], 2600)
    # 草むら
    for x, y in scatter(rng, 26, 14):
        for _ in range(5):
            canvas.ellipse(x + rng.uniform(-4, 4), y + rng.uniform(-2, 2), 2.5, 2, (60, 102, 48))
    # 花
    for x, y in scatter(rng, 18, 10):
        color = rng.choice(((236, 220, 96), (232, 132, 160), (240, 240, 240)))
        canvas.dot(int(x), int(y), color)
        canvas.dot(int(x) + 1, int(y), color)
    # 木(影 → 幹のまわりの暗い葉 → 明るい葉 → つや の順に重ねる)
    leaf_dark, leaf, leaf_light = (34, 74, 38), (48, 98, 46), (76, 132, 62)
    for x, y in scatter(rng, 18, 36):
        r = rng.uniform(14, 20)
        canvas.ellipse(x + SHADOW_OFFSET[0] * 2, y + SHADOW_OFFSET[1] * 2, r, r * 0.9, scale(grass, 0.6))
        canvas.ellipse(x, y, r, r, leaf_dark)
        for _ in range(6):
            canvas.ellipse(x + rng.uniform(-r * 0.4, r * 0.3), y + rng.uniform(-r * 0.4, r * 0.3), r * 0.5, r * 0.5, leaf)
        canvas.ellipse(x - r * 0.3, y - r * 0.35, r * 0.3, r * 0.25, leaf_light)
    return canvas


# ---------------------------------------------------------------------------
# 荒野: 乾いた赤茶の地面に、ひび・岩・枯れた草
# ---------------------------------------------------------------------------
def draw_wasteland(rng: random.Random) -> tiles.WrapCanvas:
    sand = (170, 128, 86)
    canvas = tiles.WrapCanvas(TILE_PX, sand)
    tiles.speckle(canvas, rng, [scale(sand, 0.9), scale(sand, 1.08), (186, 146, 102)], 3000)
    # 色むら(少し暗い大きな斑)
    for x, y in scatter(rng, 8, 60):
        canvas.ellipse(x, y, rng.uniform(18, 30), rng.uniform(10, 18), scale(sand, 0.94))
    for _ in range(14):
        tiles.crack(canvas, rng, scale(sand, 0.62), rng.randrange(18, 40))
    # 小石
    for x, y in scatter(rng, 40, 8):
        canvas.ellipse(x, y, 1.2, 1, scale(sand, 0.72))
    # 枯れた草(短い線を放射状に)。端をまたがない短い線なので、描き足さずに1回だけ描く(移植元のまま)
    dry = (120, 92, 56)
    for x, y in scatter(rng, 14, 30):
        for dx, dy in ((-3, -2), (0, -4), (3, -2), (-2, 1), (2, 1)):
            canvas.draw.line((round(x), round(y), round(x + dx), round(y + dy)), fill=dry)
    # 岩(影 → 本体 → 上面の明るい面)
    rock = (128, 110, 96)
    for x, y in scatter(rng, 9, 50):
        w, h = rng.uniform(9, 16), rng.uniform(7, 11)
        canvas.ellipse(x + SHADOW_OFFSET[0], y + SHADOW_OFFSET[1], w, h * 0.8, scale(sand, 0.6))
        canvas.polygon([(x - w, y), (x - w * 0.5, y - h), (x + w * 0.6, y - h * 0.9), (x + w, y + h * 0.2), (x + w * 0.4, y + h), (x - w * 0.6, y + h * 0.8)], rock)
        canvas.polygon([(x - w * 0.5, y - h * 0.6), (x + w * 0.4, y - h * 0.6), (x + w * 0.2, y), (x - w * 0.4, y)], mix(rock, WHITE, 0.25))
    return canvas


# ---------------------------------------------------------------------------
# 雪山: 雪原に、雪をかぶった針葉樹と岩、吹きだまり
# ---------------------------------------------------------------------------
def draw_snow(rng: random.Random) -> tiles.WrapCanvas:
    snow = (222, 230, 242)
    canvas = tiles.WrapCanvas(TILE_PX, snow)
    tiles.speckle(canvas, rng, [(206, 216, 234), (236, 242, 250), (196, 208, 228)], 2400)
    # 吹きだまり(青みの影を少しずらして重ね、ふくらみに見せる)
    for x, y in scatter(rng, 10, 50):
        w = rng.uniform(16, 28)
        canvas.ellipse(x + 2, y + 3, w, w * 0.35, (198, 210, 232))
        canvas.ellipse(x, y, w, w * 0.35, (240, 245, 252))
    # 岩(雪をかぶる)
    rock = (96, 104, 122)
    for x, y in scatter(rng, 7, 50):
        w = rng.uniform(7, 12)
        canvas.ellipse(x + SHADOW_OFFSET[0], y + SHADOW_OFFSET[1], w, w * 0.7, (180, 192, 216))
        canvas.ellipse(x, y, w, w * 0.75, rock)
        canvas.ellipse(x - w * 0.15, y - w * 0.25, w * 0.75, w * 0.4, (246, 248, 252))
    # 針葉樹(上から見た星形の葉を 3 段重ね、先に雪)
    needle, needle_light = (36, 74, 62), (54, 98, 80)
    for x, y in scatter(rng, 12, 40):
        r = rng.uniform(13, 18)
        canvas.ellipse(x + SHADOW_OFFSET[0] * 2, y + SHADOW_OFFSET[1] * 2, r, r * 0.9, (176, 190, 216))
        for size, color in ((1.0, needle), (0.7, needle_light), (0.4, needle)):
            points = []
            for i in range(TREE_POINTS):
                angle = i * math.tau / TREE_POINTS
                # 内側の頂点をあまりへこませない(へこませすぎると雪の結晶に見える)
                radius = r * size * (1.0 if i % 2 == 0 else TREE_INNER_RATE)
                points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
            canvas.polygon(points, color)
        for i in range(0, TREE_POINTS, 4):
            angle = i * math.tau / TREE_POINTS + 0.3
            canvas.ellipse(x + r * 0.55 * math.cos(angle), y + r * 0.55 * math.sin(angle), 1.5, 1.5, (240, 245, 252))
        canvas.ellipse(x, y, 1.5, 1.5, (240, 245, 252))
    return canvas


# ---------------------------------------------------------------------------
# 魔王城: 暗い石畳に、紫に光るひびと燭台
# ---------------------------------------------------------------------------
def draw_castle(rng: random.Random) -> tiles.WrapCanvas:
    stone = (54, 46, 66)
    mortar = (32, 26, 40)
    canvas = tiles.WrapCanvas(TILE_PX, mortar)
    brick_w, brick_h = 32, 16
    # 石畳(段ごとに半分ずらす。1 枚の大きさは割り切れるので端がつながる)
    for row in range(TILE_PX // brick_h):
        shift = (brick_w // 2) * (row % 2)
        for col in range(-1, TILE_PX // brick_w + 1):
            x0 = col * brick_w + shift
            color = scale(stone, rng.uniform(0.85, 1.12))
            canvas.rect(x0 + 1, row * brick_h + 1, x0 + brick_w - 1, row * brick_h + brick_h - 1, color)
            canvas.rect(x0 + 1, row * brick_h + 1, x0 + brick_w - 1, row * brick_h + 1, scale(color, 1.25))
    tiles.speckle(canvas, rng, [scale(stone, 0.75), scale(stone, 1.2)], 1400)
    # 光るひび(芯の明るい線のまわりに、暗い紫のにじみ)
    glow, core = (120, 52, 150), (214, 140, 255)
    for _ in range(7):
        points = tiles.crack(canvas, rng, glow, rng.randrange(20, 46))
        for x, y in points[::2]:
            canvas.dot(x + 1, y, glow)
            canvas.dot(x, y + 1, glow)
        for x, y in points:
            canvas.dot(x, y, core)
    # 燭台(床の光の輪 → 台 → 炎)
    for x, y in scatter(rng, 5, 80):
        canvas.ellipse(x, y, 14, 12, mix(stone, (170, 90, 60), 0.25))
        canvas.ellipse(x, y, 9, 8, mix(stone, (200, 120, 70), 0.35))
        canvas.ellipse(x, y, 4, 4, (40, 34, 44))
        canvas.ellipse(x, y - 1, 2.5, 2.5, (255, 170, 70))
        canvas.ellipse(x, y - 1, 1, 1, (255, 240, 180))
    return canvas


@dataclass(frozen=True)
class BackgroundTheme:
    key: str  # ファイル名。Unity のマップの表はこの名前で背景を引く
    name: str
    seed: int
    draw: Callable[[random.Random], tiles.WrapCanvas]


THEMES: list[BackgroundTheme] = [
    BackgroundTheme("Forest", "森", 101, draw_forest),
    BackgroundTheme("Wasteland", "荒野", 202, draw_wasteland),
    BackgroundTheme("SnowMountain", "雪山", 303, draw_snow),
    BackgroundTheme("DemonCastle", "魔王城", 404, draw_castle),
]


def render(theme: BackgroundTheme) -> Frame:
    """テーマの1枚(目立たなくする加工まで)."""
    return tiles.subdue(theme.draw(random.Random(theme.seed)).image, SATURATION, CONTRAST, BRIGHTNESS, BLUR_RADIUS)
