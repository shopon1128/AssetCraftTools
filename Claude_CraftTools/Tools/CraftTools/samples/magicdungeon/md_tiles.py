"""ダンジョンのタイル: 周りの床の並びでつながる壁と、壁の外を埋める岩盤.

壁は「1マスの高さ」で描く。下(南)が床の壁は正面(レンガ)が見え、上 FACE_TOP 行だけが天面になる。
それ以外の壁は天面だけが見え、床に接する辺に輪郭と明るい縁を付ける。
光は左上の手前から(sprite_defs.py の方針)なので、北・西を向いた縁を明るくする。

コマの番号 = 周り8マスのうち床であるマスのビットの和(N=1, NE=2, E=4, SE=8, S=16, SW=32, W=64, NW=128)。
北は画面の上。シートは 16 列 × 16 行で、番号 = 行 × 16 + 列(左上から行ごと)。
Unity 側(FloorRenderer)も同じ決まりで番号を作るので、変えるときは両方を直す。

描き方: 真ん中のマスと周り8マスを画素の地図(床・天面・正面)にしてから、真ん中のマスの画素を
隣の画素の種類で塗り分ける。隣のマスの絵と同じ地図の決まりで描くので、継ぎ目で縁や影が食い違わない。

岩盤: 壁の外(床にも壁にも当たらないマス)を埋める、上下左右がつながる岩肌。
BEDROCK_PERIOD × BEDROCK_PERIOD マスぶんの1枚を描いて1マスずつに切り、Unity 側はマスの位置でコマを選ぶ
(1マスの絵を並べると 48px ごとに同じ模様が繰り返して目立つため)。
番号 = 行 × BEDROCK_PERIOD + 列(左上から)。北(画面の上)が行の小さいほう。
"""

from __future__ import annotations

import random
from functools import lru_cache

import numpy as np
from PIL import Image

from sprite_api import Frame, Sheet, scale, tiles

TILE = 48  # 1マスの画素(Unity の Pixels Per Unit と同じ)
NEIGHBOR_BITS = {  # (dx, dy) は y が下向き(画像の座標)
    (0, -1): 1,
    (1, -1): 2,
    (1, 0): 4,
    (1, 1): 8,
    (0, 1): 16,
    (-1, 1): 32,
    (-1, 0): 64,
    (-1, -1): 128,
}
MASK_COUNT = 256
SHEET_COLUMNS = 16

# 正面の壁で、上から天面として見える行数(残りがレンガの正面)
FACE_TOP = 12
# レンガ1段の高さと1個の幅。48 の約数にして、横に並んだ壁の継ぎ目で模様がずれないようにする
BRICK_HEIGHT = 12
BRICK_WIDTH = 24
# 天面の石畳の目地の間隔(48 の約数)
SLAB = 24
# 縁の明るい線の太さ(輪郭のすぐ内側から)。1px では等倍で見えなかったため 2px にする
RIM_WIDTH = 2
# 正面の上に引く、天面の手前の縁の太さ
LIP_ROWS = 2
# 正面の上端で、天面の張り出しが落とす影の行数
LIP_SHADOW_ROWS = 2

FLOOR, TOP, FACE = 0, 1, 2

OUTLINE = (22, 19, 26)
# 天面は暗く、目地も控えめにする。明るいと床の続き(歩ける場所)に見えたため
TOP_BASE = (78, 74, 92)
TOP_JOINT = (70, 66, 83)
RIM_LIT = (156, 152, 170)  # 北・西を向いた縁(光が当たる)
RIM_SHADE = (124, 120, 138)  # 南・東を向いた縁
LIP = (156, 152, 170)  # 正面の上の、天面の手前の縁
BRICK_A = (92, 88, 104)
BRICK_B = (84, 80, 96)
BRICK_HIGHLIGHT = (102, 98, 114)
MORTAR = (58, 56, 68)
FACE_SHADOW = (66, 63, 76)  # 張り出しの影・横の陰
FACE_CONTACT = (40, 38, 48)  # 床に接する下端


def _is_floor(mask: int, dx: int, dy: int) -> bool:
    if dx == 0 and dy == 0:
        return False
    return bool(mask & NEIGHBOR_BITS[(dx, dy)])


def _is_face_cell(mask: int, dx: int, dy: int) -> bool:
    """そのマスが正面の見える壁か(すぐ下が床か)。3×3 の外が下になる最下段は、天面として扱う.

    最下段のマスは真ん中のマスと上端の行でしか接さず、上端は正面の壁でも天面なので、結果は変わらない。
    """
    if _is_floor(mask, dx, dy) or dy == 1:
        return False
    return _is_floor(mask, dx, dy + 1)


def _kind(mask: int, x: int, y: int) -> int:
    """真ん中のマスの左上を原点とした画素 (x, y) の種類(周り8マスの範囲まで)."""
    dx, dy = x // TILE, y // TILE
    if _is_floor(mask, dx, dy):
        return FLOOR
    if _is_face_cell(mask, dx, dy) and y % TILE >= FACE_TOP:
        return FACE
    return TOP


def _top_color(kind_at, x: int, y: int) -> tuple[int, int, int]:
    if any(kind_at(x + dx, y + dy) == FLOOR for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))):
        return OUTLINE
    # 正面の横の辺(天面が正面と横に並ぶ角)は、輪郭で区切る
    if kind_at(x - 1, y) == FACE or kind_at(x + 1, y) == FACE:
        return OUTLINE
    if any(kind_at(x, y + d) == FACE for d in range(1, LIP_ROWS + 1)):
        return LIP
    reach = RIM_WIDTH + 1  # 輪郭(距離 1)の内側に RIM_WIDTH 画素
    near = [
        (dx, dy)
        for dx in range(-reach, reach + 1)
        for dy in range(-reach, reach + 1)
        if kind_at(x + dx, y + dy) == FLOOR
    ]
    if near:
        lit = any(dx < 0 or dy < 0 for dx, dy in near)
        return RIM_LIT if lit else RIM_SHADE
    if x % SLAB == 0 or y % SLAB == 0:
        return TOP_JOINT
    return TOP_BASE


def _face_color(kind_at, x: int, y: int) -> tuple[int, int, int]:
    if kind_at(x - 1, y) == FLOOR or kind_at(x + 1, y) == FLOOR:
        return OUTLINE
    if kind_at(x, y + 1) == FLOOR:
        return FACE_CONTACT
    row = y % TILE - FACE_TOP
    if row < LIP_SHADOW_ROWS or kind_at(x - 1, y) == TOP or kind_at(x + 1, y) == TOP:
        return FACE_SHADOW
    course = row // BRICK_HEIGHT
    in_course = row % BRICK_HEIGHT
    shifted = x + (BRICK_WIDTH // 2 if course % 2 else 0)
    if in_course == BRICK_HEIGHT - 1 or shifted % BRICK_WIDTH == 0:
        return MORTAR
    if in_course == 0:
        return BRICK_HIGHLIGHT
    # 同じ色のレンガが縦横に並ばないよう、段と列でずらして2色を混ぜる
    return BRICK_B if (shifted // BRICK_WIDTH + course * 2) % 3 == 0 else BRICK_A


def draw_wall(mask: int) -> Frame:
    def kind_at(x: int, y: int) -> int:
        return _kind(mask, x, y)

    image = Image.new("RGBA", (TILE, TILE))
    pixels = image.load()
    for y in range(TILE):
        for x in range(TILE):
            if kind_at(x, y) == FACE:
                color = _face_color(kind_at, x, y)
            else:
                color = _top_color(kind_at, x, y)
            pixels[x, y] = (*color, 255)
    return image


# ---------------------------------------------------------------------------
# 岩盤
# ---------------------------------------------------------------------------
BEDROCK_PERIOD = 8  # 模様が繰り返すまでのマス数(縦横)
BEDROCK_SIZE = TILE * BEDROCK_PERIOD
BEDROCK_SEED = 20261211  # 何度書き出しても同じ絵にする
# 岩の塊。2〜3マスの大きさにして、ひびで区切る。小さく揃うと石畳(歩ける床)に見えたため
BEDROCK_CHUNKS = 22
BEDROCK_CHUNK_GAP = 70
# 塊の中の面。ひびは入れず、縁の明暗だけでごつごつさせる
BEDROCK_FACETS = 260
BEDROCK_FACET_GAP = 17
# 境目からの距離(px。2番目に近い中心との差)。ひびの太さと、縁の明暗を付ける幅
BEDROCK_CRACK_WIDTH = 1.8
BEDROCK_BEVEL_WIDTH = 6.0
BEDROCK_FACET_BEVEL_WIDTH = 3.0
# 塊ごと・面ごとの明るさのばらつき
BEDROCK_CHUNK_SHADE = (0.9, 1.05)
BEDROCK_FACET_SHADE = (0.95, 1.04)
# 面の縁の明暗の強さ(塊の縁より弱くする)
BEDROCK_FACET_LIT = 1.07
BEDROCK_FACET_DARK = 0.92
# 岩肌のくぼみ(1px の暗い点)とざらつき
BEDROCK_PITS = 500
BEDROCK_SPECKLES = 2200

# 壁の天面(TOP_BASE)と同じ色味で一段暗くする。天面より明るいと壁の上に見え、黒に近いと外が抜けて見えるため
BEDROCK_BASE = (58, 54, 68)
# 縁とひびは控えめにする。強いと、歩けない外側が床や壁より目を引いたため
BEDROCK_LIT = (68, 64, 79)  # 塊の左上の縁(光は左上から)
BEDROCK_SHADE = (47, 44, 56)  # 塊の右下の縁
BEDROCK_CRACK = (34, 31, 40)


def _voronoi(size: int, seeds: list[tuple[float, float]]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """各画素の (いちばん近い中心の番号, 境目からの距離, 中心から見た向き x, y)。端をまたいでつながる."""
    ys, xs = np.mgrid[0:size, 0:size].astype(np.float64)
    nearest = np.full((size, size), np.inf)
    second = np.full((size, size), np.inf)
    owner = np.zeros((size, size), dtype=np.int32)
    off_x = np.zeros((size, size))
    off_y = np.zeros((size, size))
    for i, (sx, sy) in enumerate(seeds):
        dx = (xs - sx + size / 2) % size - size / 2
        dy = (ys - sy + size / 2) % size - size / 2
        dist = np.hypot(dx, dy)
        closer = dist < nearest
        second = np.where(closer, nearest, np.minimum(second, dist))
        nearest = np.where(closer, dist, nearest)
        owner = np.where(closer, i, owner)
        off_x = np.where(closer, dx, off_x)
        off_y = np.where(closer, dy, off_y)
    return owner, second - nearest, off_x, off_y


@lru_cache(maxsize=1)
def bedrock_image() -> Image.Image:
    """岩盤の1枚(BEDROCK_SIZE 四方、上下左右がつながる)."""
    rng = random.Random(BEDROCK_SEED)
    size = BEDROCK_SIZE
    chunk_seeds = tiles.scatter(size, rng, BEDROCK_CHUNKS, BEDROCK_CHUNK_GAP)
    facet_seeds = tiles.scatter(size, rng, BEDROCK_FACETS, BEDROCK_FACET_GAP)
    chunk_shades = [rng.uniform(*BEDROCK_CHUNK_SHADE) for _ in chunk_seeds]
    facet_shades = [rng.uniform(*BEDROCK_FACET_SHADE) for _ in facet_seeds]
    chunk, chunk_edge, chunk_dx, chunk_dy = _voronoi(size, chunk_seeds)
    facet, facet_edge, facet_dx, facet_dy = _voronoi(size, facet_seeds)

    canvas = tiles.WrapCanvas(size, BEDROCK_BASE)
    pixels = canvas.image.load()
    for y in range(size):
        for x in range(size):
            e = chunk_edge[y, x]
            # 光は左上から: 中心から見て左上の縁は明るく、右下の縁は暗い
            if e < BEDROCK_CRACK_WIDTH:
                color = BEDROCK_CRACK
            elif e < BEDROCK_BEVEL_WIDTH:
                color = BEDROCK_LIT if chunk_dx[y, x] + chunk_dy[y, x] < 0 else BEDROCK_SHADE
            else:
                shade = chunk_shades[chunk[y, x]] * facet_shades[facet[y, x]]
                if facet_edge[y, x] < BEDROCK_FACET_BEVEL_WIDTH:
                    shade *= BEDROCK_FACET_LIT if facet_dx[y, x] + facet_dy[y, x] < 0 else BEDROCK_FACET_DARK
                color = scale(BEDROCK_BASE, shade)
            pixels[x, y] = color
    tiles.speckle(canvas, rng, [scale(BEDROCK_BASE, 0.93), scale(BEDROCK_BASE, 1.07)], BEDROCK_SPECKLES)
    tiles.speckle(canvas, rng, [BEDROCK_SHADE], BEDROCK_PITS)
    return canvas.image.convert("RGBA")


def bedrock_sheet() -> Sheet:
    def draw(row: int, index: int) -> Frame:
        x, y = index * TILE, row * TILE
        return bedrock_image().crop((x, y, x + TILE, y + TILE))

    return Sheet(
        name="Tiles/Bedrock",
        frame_size=(TILE, TILE),
        frame_count=BEDROCK_PERIOD,
        rows=BEDROCK_PERIOD,
        draw=draw,
        group="Tiles",
        allow_edge="岩盤は隣のマスの絵とつながるよう、マスの端まで塗る",
        pivot=(TILE // 2, TILE // 2),
    )


def wall_sheet() -> Sheet:
    def draw(row: int, index: int) -> Frame:
        return draw_wall(row * SHEET_COLUMNS + index)

    return Sheet(
        name="Tiles/Wall",
        frame_size=(TILE, TILE),
        frame_count=SHEET_COLUMNS,
        rows=MASK_COUNT // SHEET_COLUMNS,
        draw=draw,
        group="Tiles",
        allow_edge="タイルは隣のマスの絵とつながるよう、マスの端まで塗る",
        pivot=(TILE // 2, TILE // 2),
    )


SHEETS: list[Sheet] = [wall_sheet(), bedrock_sheet()]
