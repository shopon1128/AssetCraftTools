"""実例: GRADIENT の廃教会の背景(戦う場所の床と奥の壁)。画面いっぱいの1枚絵.

出典: GRADIENT の Tools/Stage/church.py(2026-11-25 移植。名前を snake_case に直した。
描き方は元のまま。書き出しの入口(main)は build.py が担うので消し、確認用の絵はキャラのシートのファイルではなく
描いたコマを受け取る形にした)。

ゲームの画面(論理解像度 640×360)と同じ大きさの1枚の画像を書き出す。床の範囲は
GRADIENT の Docs/ゲーム設計.md ⑪(床は (16, 80)〜(624, 344))に合わせる。

作者のイメージ: 灰色で、崩れた柱があり、画面の上側に祭壇、その近くに一部が欠けた白い石の神像。
左右には、吹き飛ばされた長椅子(作者の案)。
- 奥の壁の帯(高さ 80)の中央に、祭壇と神像を置く。HUD は帯の左右の角に出るので、神像は中央に収める
- 神像は手描きのドット絵(statue.txt)。ヴェールを被って祈る聖女で、左腕と頭の右上が欠けている
- 背の高い柱は奥の壁際に立てる(飾り。キャラも弾も通り抜ける)。床の上には低い瓦礫だけを置く
- 長椅子は左右の壁際の細い帯に積み重ね、半分ほどは画面の外へはみ出して切れる
- 床はキャラの暗い色(ボスのドレス・輪郭線)とも明るい色(ボスの髪)とも明るさで差がつく中間の灰色にする
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

from sprite_api import ANCHOR, Frame

WIDTH, HEIGHT = 640, 360
# 床(キャラが動ける範囲)。左右の床の外(壁際の細い帯)には、壊れた長椅子が画面の外へはみ出すように積み重なる
SIDE_WIDTH = 16
FLOOR_LEFT, FLOOR_TOP, FLOOR_RIGHT, FLOOR_BOTTOM = SIDE_WIDTH, 80, WIDTH - SIDE_WIDTH, 344
SEED = 20261101  # 石の明るさのばらつきやひびを、毎回同じにするため

Color = tuple[int, int, int]

# ---- 色 ----
# 床は輝度 110 前後。キャラの輪郭線(10〜24)・プレイヤーの外套(65〜88)・ボスの髪(160〜220)のどれとも差がつく
FLOOR: Color = (108, 109, 117)
FLOOR_MORTAR: Color = (78, 79, 87)
FLOOR_EDGE_LIGHT: Color = (128, 129, 137)  # 石の手前の縁(上から光が当たる面)
FLOOR_CRACK: Color = (70, 71, 79)
WALL: Color = (72, 73, 82)
WALL_MORTAR: Color = (50, 51, 59)
WALL_LIGHT: Color = (88, 89, 98)
LEDGE: Color = (120, 121, 130)
LEDGE_LIGHT: Color = (146, 147, 156)
LEDGE_SHADOW: Color = (58, 59, 67)
BORDER_TOP: Color = (92, 93, 101)  # 手前の壁の上面
BORDER_FACE: Color = (46, 47, 55)
SIDE_GROUND: Color = (66, 67, 76)  # 床の左右の外。長椅子の山の下の暗い地面
SIDE_GROUND_LIGHT: Color = (82, 83, 92)
SIDE_GRAVEL_COUNT = 180  # 左右それぞれに散らす細かい瓦礫の数
PILLAR_LIGHT: Color = (150, 151, 160)
PILLAR: Color = (120, 121, 130)
PILLAR_DARK: Color = (86, 87, 96)
ALTAR: Color = (132, 133, 142)
ALTAR_TOP: Color = (160, 161, 170)
ALTAR_DARK: Color = (94, 95, 104)
STATUE_LIGHT: Color = (238, 238, 242)
STATUE: Color = (212, 212, 220)
STATUE_SHADE: Color = (168, 169, 180)
STATUE_LINE: Color = (96, 97, 108)  # 白い像の輪郭。黒にすると像だけ浮いて見えるので、暗い灰色にする
STATUE_DEEP: Color = (130, 131, 142)
STATUE_BROKEN: Color = (150, 146, 140)  # 割れた面。石の内側の少し黄ばんだ色
# statue.txt の文字と色の対応(. は透明)
STATUE_COLORS: dict[str, Color] = {
    "K": STATUE_LINE,
    "L": STATUE_LIGHT,
    "W": STATUE,
    "S": STATUE_SHADE,
    "D": STATUE_DEEP,
    "B": STATUE_BROKEN,
}
RUBBLE: Color = (126, 127, 136)
RUBBLE_DARK: Color = (84, 85, 94)
# 長椅子の木。灰色の石の中で唯一の暖色だが、彩度を落として浮かないようにする
WOOD_LIGHT: Color = (132, 108, 88)
WOOD: Color = (104, 84, 68)
WOOD_DARK: Color = (74, 58, 48)
WOOD_LINE: Color = (40, 32, 30)
WOOD_SPLINTER: Color = (156, 132, 106)  # 折れ口の白っぽい木肌
PEW_SHADOW = (20, 18, 24, 110)

# ---- 形 ----
WALL_BRICK_W, WALL_BRICK_H = 24, 10
LEDGE_HEIGHT = 8
TILE_W, TILE_H = 40, 22
TILE_TONE_JITTER = 6  # 石ごとの明るさのばらつき
CRACKED_TILE_RATE = 0.18
PILLAR_XS = (88, 552)  # 奥の壁際に立つ柱の中心
PILLAR_WIDTH = 24
PILLAR_BROKEN_TOPS = (18, 34)  # 柱が折れている高さ(左・右)
ALTAR_CENTER_X = 320
STATUE_PATH = Path(__file__).resolve().parent / "statue.txt"
STATUE_BOTTOM = 50  # 像の台座の下端。祭壇の上面と同じ高さで、祭壇の奥に立って見える

# 光: 天井の穴から祭壇へ差す光の筋と、床の端ほど暗くなる影
LIGHT_STRENGTH = 0.10
VIGNETTE_STRENGTH = 0.22

# 4×4 のディザの閾値(明るさの段階の境目を、ドットの混ぜ方でなだらかにする)
BAYER_4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def shade(color: Color, amount: int) -> Color:
    return tuple(max(0, min(255, c + amount)) for c in color)  # type: ignore[return-value]


def rect(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, color: Color) -> None:
    """[a_x0, a_x1) × [a_y0, a_y1) を塗る(右下を含まない)。"""
    if x1 > x0 and y1 > y0:
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=color)


# ---- 奥の壁 ----


def draw_back_wall(draw: ImageDraw.ImageDraw, rng: random.Random) -> None:
    """石積みの壁。上ほど暗くして、天井の暗がりへ溶かす。"""
    wall_bottom = FLOOR_TOP - LEDGE_HEIGHT
    for row, y in enumerate(range(0, wall_bottom, WALL_BRICK_H)):
        offset = (WALL_BRICK_W // 2) if row % 2 else 0
        depth = -int(18 * (1.0 - y / wall_bottom))  # 上ほど暗い
        for x in range(-offset, WIDTH, WALL_BRICK_W):
            tone = shade(WALL, depth + rng.randint(-4, 4))
            rect(draw, x, y, x + WALL_BRICK_W, min(y + WALL_BRICK_H, wall_bottom), tone)
            # 目地は下と右だけに引く(隣のレンガの上と左の目地と兼ねる)
            rect(draw, x, y + WALL_BRICK_H - 1, x + WALL_BRICK_W, y + WALL_BRICK_H, shade(WALL_MORTAR, depth))
            rect(draw, x + WALL_BRICK_W - 1, y, x + WALL_BRICK_W, y + WALL_BRICK_H, shade(WALL_MORTAR, depth))
            rect(draw, x, y, x + WALL_BRICK_W - 1, y + 1, shade(WALL_LIGHT, depth))
    # 壁の足元の段(床との境目)。上面に光、下に影
    rect(draw, 0, wall_bottom, WIDTH, FLOOR_TOP, LEDGE)
    rect(draw, 0, wall_bottom, WIDTH, wall_bottom + 1, LEDGE_LIGHT)
    rect(draw, 0, FLOOR_TOP - 1, WIDTH, FLOOR_TOP, LEDGE_SHADOW)


def draw_pillar(draw: ImageDraw.ImageDraw, rng: random.Random, cx: int, broken_top: int) -> None:
    """壁際の柱。上が折れてぎざぎざになっている。光は左上から当たる。"""
    half = PILLAR_WIDTH // 2
    base = FLOOR_TOP - LEDGE_HEIGHT
    # 台座(柱より少し太い)
    rect(draw, cx - half - 3, base - 6, cx + half + 3, base, PILLAR)
    rect(draw, cx - half - 3, base - 6, cx + half + 3, base - 5, PILLAR_LIGHT)
    rect(draw, cx + half, base - 6, cx + half + 3, base, PILLAR_DARK)
    # 柱身。左の 1/3 を明るく、右の 1/3 を暗くして円柱に見せ、縦の溝を入れる
    for x in range(cx - half, cx + half):
        u = (x - (cx - half)) / PILLAR_WIDTH
        color = PILLAR_LIGHT if u < 0.3 else PILLAR if u < 0.7 else PILLAR_DARK
        if (x - cx) % 6 == 0:
            color = shade(color, -14)
        rect(draw, x, broken_top, x + 1, base - 6, color)
    # 折れた上端のぎざぎざ。列ごとに数ドット削る
    for x in range(cx - half, cx + half):
        bite = rng.randint(0, 5)
        rect(draw, x, broken_top, x + 1, broken_top + bite, shade(WALL, -10))
        draw.point((x, broken_top + bite), fill=PILLAR_LIGHT)


def draw_altar(draw: ImageDraw.ImageDraw) -> None:
    """祭壇。2段の段の上に石の台を置く。手前の面にひびが一本走る。"""
    cx = ALTAR_CENTER_X
    step_bottom = FLOOR_TOP
    # 段(下の段ほど幅が広い)
    for i, (half_width, height) in enumerate(((70, 4), (60, 4))):
        y1 = step_bottom - i * height
        rect(draw, cx - half_width, y1 - height, cx + half_width, y1, ALTAR)
        rect(draw, cx - half_width, y1 - height, cx + half_width, y1 - height + 1, ALTAR_TOP)
        rect(draw, cx - half_width, y1 - 1, cx + half_width, y1, ALTAR_DARK)
    # 台: 上面と、手前の面
    top, face_top, face_bottom = 50, 54, step_bottom - 8
    rect(draw, cx - 46, top, cx + 46, face_top, ALTAR_TOP)
    rect(draw, cx - 44, face_top, cx + 44, face_bottom, ALTAR)
    rect(draw, cx - 44, face_top, cx + 44, face_top + 1, ALTAR_DARK)
    rect(draw, cx + 38, face_top, cx + 44, face_bottom, ALTAR_DARK)
    # 手前の面の浮き彫りの枠
    draw.rectangle((cx - 30, face_top + 3, cx + 30, face_bottom - 3), outline=ALTAR_DARK)
    # ひび
    draw.line(((cx - 10, face_top + 1), (cx - 6, face_top + 6), (cx - 9, face_top + 10), (cx - 4, face_bottom - 1)), fill=ALTAR_DARK)


def draw_statue(image: Image.Image) -> None:
    """祈る聖女の石像。手描きのドット絵(statue.txt)を、台座の下端が祭壇の上面に来るように置く。

    像のような印象を左右する絵は、図形の組み合わせでは数ドットずつ崩れて粗く見えるため、手で描いた絵を使う(LESSONS.md)。
    """
    rows = [line for line in STATUE_PATH.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
    width = len(rows[0])
    left = ALTAR_CENTER_X - width // 2
    top = STATUE_BOTTOM - len(rows)
    for y, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(f"{STATUE_PATH.name} の {y} 行目の長さが {len(row)} で、1行目({width})とそろっていない")
        for x, key in enumerate(row):
            if key != ".":
                image.putpixel((left + x, top + y), STATUE_COLORS[key])


# ---- 床 ----


def draw_floor(draw: ImageDraw.ImageDraw, rng: random.Random) -> None:
    """敷石。列ごとに半分ずらして並べ、石ごとに明るさを少し変える。ひびの入った石もある。"""
    for row, y in enumerate(range(FLOOR_TOP, HEIGHT, TILE_H)):
        offset = (TILE_W // 2) if row % 2 else 0
        for x in range(-offset, WIDTH, TILE_W):
            tone = shade(FLOOR, rng.randint(-TILE_TONE_JITTER, TILE_TONE_JITTER))
            rect(draw, x, y, x + TILE_W, y + TILE_H, tone)
            rect(draw, x, y, x + TILE_W - 1, y + 1, shade(FLOOR_EDGE_LIGHT, tone[0] - FLOOR[0]))
            rect(draw, x, y + TILE_H - 1, x + TILE_W, y + TILE_H, FLOOR_MORTAR)
            rect(draw, x + TILE_W - 1, y, x + TILE_W, y + TILE_H, FLOOR_MORTAR)
            if rng.random() < CRACKED_TILE_RATE:
                draw_crack(draw, rng, x + rng.randint(4, TILE_W - 12), y + rng.randint(3, TILE_H - 8))


def draw_crack(draw: ImageDraw.ImageDraw, rng: random.Random, x: int, y: int) -> None:
    """折れ曲がりながら伸びる細いひび。"""
    points = [(x, y)]
    for _ in range(rng.randint(2, 4)):
        px, py = points[-1]
        points.append((px + rng.randint(1, 4), py + rng.randint(-1, 3)))
    draw.line(points, fill=FLOOR_CRACK)


def draw_rubble(draw: ImageDraw.ImageDraw, rng: random.Random) -> None:
    """崩れた柱や壁の瓦礫。背が低いので、キャラが上を歩いても不自然にならない。床の端と柱の足元に寄せる。"""
    spots = [(PILLAR_XS[0] - 14, FLOOR_TOP + 6), (PILLAR_XS[0] + 18, FLOOR_TOP + 4), (PILLAR_XS[1] + 12, FLOOR_TOP + 7),
             (FLOOR_LEFT + 22, 330), (FLOOR_RIGHT - 18, 232), (FLOOR_RIGHT - 30, 322), (200, 330), (470, 104)]  # fmt: skip
    for x, y in spots:
        for _ in range(rng.randint(2, 4)):
            w, h = rng.randint(3, 7), rng.randint(2, 4)
            dx, dy = rng.randint(-6, 6), rng.randint(-3, 3)
            rect(draw, x + dx, y + dy, x + dx + w, y + dy + h, RUBBLE)
            rect(draw, x + dx, y + dy + h - 1, x + dx + w, y + dy + h, RUBBLE_DARK)
    # 床に倒れた柱の一部(左下の隅)。横倒しの円柱を、上半分を明るくして描く
    x0, y0, length, thick = FLOOR_LEFT + 10, 292, 46, 10
    rect(draw, x0, y0, x0 + length, y0 + thick // 2, PILLAR_LIGHT)
    rect(draw, x0, y0 + thick // 2, x0 + length, y0 + thick, PILLAR_DARK)
    draw.rectangle((x0, y0, x0 + length - 1, y0 + thick - 1), outline=RUBBLE_DARK)
    rect(draw, x0 + length - 4, y0 + 1, x0 + length - 1, y0 + thick - 1, PILLAR)  # 折れ口


def draw_border(draw: ImageDraw.ImageDraw, rng: random.Random) -> None:
    """床の外側。左右は長椅子が積み重なる暗い石の地面(敷石は無く、細かい瓦礫が散る)、手前は壁。

    床の敷石は床の範囲だけに見せ、キャラが動ける範囲を絵で分かるようにする。
    """
    for x0, x1 in ((0, FLOOR_LEFT), (FLOOR_RIGHT, WIDTH)):
        rect(draw, x0, FLOOR_TOP, x1, FLOOR_BOTTOM, SIDE_GROUND)
        for _ in range(SIDE_GRAVEL_COUNT):
            x, y = rng.randint(x0, x1 - 2), rng.randint(FLOOR_TOP, FLOOR_BOTTOM - 2)
            rect(draw, x, y, x + rng.randint(1, 2), y + 1, rng.choice((RUBBLE_DARK, SIDE_GROUND_LIGHT)))
    # 床の縁: 敷石の端を1段高く見せる(光の当たる縁と、外側へ落ちる影)
    rect(draw, FLOOR_LEFT, FLOOR_TOP, FLOOR_LEFT + 1, FLOOR_BOTTOM, FLOOR_EDGE_LIGHT)
    rect(draw, FLOOR_LEFT - 1, FLOOR_TOP, FLOOR_LEFT, FLOOR_BOTTOM, LEDGE_SHADOW)
    rect(draw, FLOOR_RIGHT - 1, FLOOR_TOP, FLOOR_RIGHT, FLOOR_BOTTOM, FLOOR_MORTAR)
    rect(draw, FLOOR_RIGHT, FLOOR_TOP, FLOOR_RIGHT + 1, FLOOR_BOTTOM, LEDGE_SHADOW)
    # 手前の壁。見下ろしなので上面が見え、その下に暗い面が少し見える
    rect(draw, 0, FLOOR_BOTTOM, WIDTH, HEIGHT, BORDER_FACE)
    rect(draw, 0, FLOOR_BOTTOM, WIDTH, FLOOR_BOTTOM + 4, BORDER_TOP)


# ---- 壊れた長椅子 ----

PEW_LENGTH = 48
PEW_END_RISE = 3  # 側板が背もたれより高く出る量
PEW_BACK = 7  # 背もたれの高さ(座面の奥に立って見える)
PEW_SEAT = 6  # 座面の奥行き(見下ろしで見える上面)
PEW_LEG = 3  # 座面の下に見える脚の長さ
PEW_END = 4  # 両端の側板の厚み


def make_pew(length: int, break_left: bool, break_right: bool, overturned: bool, rng: random.Random) -> Image.Image:
    """横向きの長椅子1脚(またはその折れた一部)。上から、側板の丸い頭・背もたれ・座面・脚の順に見える。

    a_overturned なら倒れて裏返った姿(座面の裏と、上を向いた脚と、補強の横木が見える)。折れた端はぎざぎざにする。
    """
    top = PEW_END_RISE
    seat_top = top + PEW_BACK
    seat_bottom = seat_top + PEW_SEAT
    height = seat_bottom + PEW_LEG
    pew = Image.new("RGBA", (length, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(pew)
    if overturned:
        # 裏返り: 座面の裏(暗い板)と横木、上を向いた脚
        rect(draw, 0, top, length, seat_bottom, WOOD_DARK)
        rect(draw, 0, top + 4, length, top + 6, WOOD)
        for x in (2, length // 2 - 1, length - 4):
            rect(draw, x, 0, x + 2, top + 1, WOOD)
        draw.rectangle((0, top, length - 1, seat_bottom - 1), outline=WOOD_LINE)
    else:
        rect(draw, 0, top, length, seat_top, WOOD_DARK)  # 背もたれの板
        rect(draw, 0, top, length, top + 1, WOOD)
        rect(draw, 0, seat_top, length, seat_bottom, WOOD_LIGHT)  # 座面
        rect(draw, 0, seat_bottom - 1, length, seat_bottom, WOOD)
        for x in range(4, length - 4, 8):  # 座面の板の継ぎ目
            draw.point((x, seat_top + 2), fill=WOOD)
        draw.rectangle((0, top, length - 1, seat_bottom - 1), outline=WOOD_LINE)
        # 両端の側板(背もたれより高く、頭を丸く)と、座面の下の脚
        for edge, broken in ((0, break_left), (length - PEW_END, break_right)):
            if broken:
                continue
            rect(draw, edge, 1, edge + PEW_END, seat_bottom, WOOD)
            rect(draw, edge + 1, 0, edge + PEW_END - 1, 1, WOOD)
            rect(draw, edge, 1, edge + 1, seat_bottom, WOOD_LIGHT)
            draw.rectangle((edge, 1, edge + PEW_END - 1, seat_bottom - 1), outline=WOOD_LINE)
            rect(draw, edge + 1, seat_bottom, edge + PEW_END - 1, height, WOOD_LINE)
    # 折れた端: 列ごとに数ドット削り、折れ口に白っぽい木肌を見せる
    for broken, xs in ((break_left, range(0, 4)), (break_right, range(length - 4, length))):
        if not broken:
            continue
        for y in range(height):
            bite = rng.randint(0, 3)
            cut = list(xs)[:bite] if xs.start == 0 else list(xs)[len(xs) - bite :]
            for x in cut:
                pew.putpixel((x, y), (0, 0, 0, 0))
            edge_x = (bite if xs.start == 0 else length - 1 - bite)
            if 0 <= edge_x < length and pew.getpixel((edge_x, y))[3] > 0:
                pew.putpixel((edge_x, y), (*WOOD_SPLINTER, 255))
    return pew


def paste_rotated(image: Image.Image, piece: Image.Image, center: tuple[int, int], deg: float) -> None:
    """部品を回して、影を少しずらして敷いてから置く。回したときにドットがにじまないよう最近傍で回す。"""
    rotated = piece.rotate(deg, resample=Image.NEAREST, expand=True)
    shadow = Image.new("RGBA", rotated.size, PEW_SHADOW)
    shadow.putalpha(rotated.getchannel("A").point(lambda a: PEW_SHADOW[3] if a > 0 else 0))
    x, y = center[0] - rotated.width // 2, center[1] - rotated.height // 2
    # 画面の外へはみ出す位置にも置けるよう、画面と同じ大きさの透明な層に貼ってから重ねる(はみ出した分は切れる)
    for piece, offset in ((shadow, (2, 3)), (rotated, (0, 0))):
        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        layer.paste(piece, (x + offset[0], y + offset[1]), piece)
        image.alpha_composite(layer)


def draw_pews(image: Image.Image, rng: random.Random) -> None:
    """吹き飛ばされて左右の壁際に積み重なった長椅子。中央から外へ向かって倒れたように、向きをばらばらに重ねる。

    壁際の帯は細いので、長椅子の半分ほどは画面の外へはみ出して切れる。床へ大きくはみ出さないよう、縦に近い向きで置く。
    床へは平たい板切れだけを散らす。
    """
    # 帯ごとに3〜4か所の山にまとめ、山の中では向きをばらばらに重ねる(等間隔に並べると、置いたように見える)。
    # (中心の x の、帯の内側の端からの距離, 中心の y, 長さ, 左が折れ, 右が折れ, 裏返り, 角度)。
    # 距離が正なら画面の外寄り。奥(上)の山から順に描き、手前を上に重ねる
    left = [
        (6, 96, PEW_LENGTH, False, True, False, 70),
        (12, 112, 30, True, False, True, 112),
        (2, 126, 26, True, True, False, 58),
        (8, 176, PEW_LENGTH, False, False, True, 86),
        (14, 194, 34, True, False, False, 124),
        (3, 210, 24, True, True, False, 64),
        (9, 252, PEW_LENGTH, False, True, False, 100),
        (4, 270, 28, True, False, True, 120),
        (10, 310, PEW_LENGTH, True, False, False, 74),
        (2, 328, 28, False, True, True, 108),
    ]
    right = [
        (7, 104, 36, True, False, False, -64),
        (12, 122, PEW_LENGTH, False, False, True, -98),
        (3, 150, 26, True, True, False, -58),
        (8, 200, PEW_LENGTH, False, True, False, -116),
        (13, 220, 30, True, True, True, -72),
        (4, 236, 24, True, False, False, -122),
        (9, 290, PEW_LENGTH, True, False, False, -68),
        (3, 312, 32, False, True, True, -110),
    ]
    for (inset, y, length, break_l, break_r, overturned, deg), is_left in [(p, True) for p in left] + [(p, False) for p in right]:
        cx = FLOOR_LEFT - inset if is_left else FLOOR_RIGHT + inset
        pew = make_pew(length, break_l, break_r, overturned, rng)
        paste_rotated(image, pew, (cx, y), deg + rng.uniform(-4.0, 4.0))
    # 床へ散った板切れ(平たいので、キャラが上を歩いても不自然でない)。帯の近くほど多い
    draw = ImageDraw.Draw(image)
    for _ in range(26):
        side = rng.random() < 0.5
        x = FLOOR_LEFT + rng.randint(0, 36) if side else FLOOR_RIGHT - rng.randint(0, 36)
        y = rng.randint(FLOOR_TOP + 6, FLOOR_BOTTOM - 6)
        length = rng.randint(3, 8)
        dx, dy = (length, rng.randint(-2, 2)) if rng.random() < 0.6 else (rng.randint(-2, 2), length // 2)
        draw.line(((x, y), (x + dx, y + dy)), fill=WOOD)
        draw.point((x + dx, y + dy), fill=WOOD_SPLINTER)


# ---- 光 ----


def apply_light(image: Image.Image) -> None:
    """祭壇に差す光と、床の端ほど暗い影。明るさの段階はディザで混ぜ、ドット絵の質感を保つ。"""
    px = image.load()
    cx = ALTAR_CENTER_X
    for y in range(HEIGHT):
        for x in range(WIDTH):
            # 祭壇の上から手前へ広がる光の筋(上ほど細い)
            spread = 30 + 0.45 * y
            beam = max(0.0, 1.0 - abs(x - cx) / spread) * max(0.0, 1.0 - y / HEIGHT)
            # 画面の端ほど暗い
            nx, ny = (x - WIDTH / 2) / (WIDTH / 2), (y - HEIGHT / 2) / (HEIGHT / 2)
            vignette = min(1.0, math.hypot(nx, ny * 1.2) / 1.3)
            amount = LIGHT_STRENGTH * beam - VIGNETTE_STRENGTH * vignette * vignette
            # 段階を 1/16 ごとにし、端数はディザで混ぜる
            steps = amount * 16.0
            level = math.floor(steps) + (1 if (steps - math.floor(steps)) * 16 > BAYER_4[y % 4][x % 4] else 0)
            factor = 1.0 + level / 16.0
            r, g, b = px[x, y][:3]
            px[x, y] = (min(255, round(r * factor)), min(255, round(g * factor)), min(255, round(b * factor)))


def build_background() -> Image.Image:
    rng = random.Random(SEED)
    image = Image.new("RGB", (WIDTH, HEIGHT), WALL)
    draw = ImageDraw.Draw(image)
    draw_back_wall(draw, rng)
    for cx, top in zip(PILLAR_XS, PILLAR_BROKEN_TOPS):
        draw_pillar(draw, rng, cx, top)
    draw_statue(image)
    draw_altar(draw)
    draw_floor(draw, rng)
    draw_rubble(draw, rng)
    draw_border(draw, rng)
    # 長椅子は影を半透明で重ねるので、透明度つきの画像に移してから置く
    image = image.convert("RGBA")
    draw_pews(image, rng)
    image = image.convert("RGB")
    apply_light(image)
    return image


# ---- 確認用 ----

PREVIEW_SCALE = 2  # ゲームと同じ倍率
PLAYER_POS, BOSS_POS = (200, 180), (440, 180)
CHARACTER_ANCHOR = (round(ANCHOR[0]), round(ANCHOR[1]))  # キャラの絵の中の足元(キャラの絵と同じ値を使う)
HUD_GREEN: Color = (110, 230, 120)
HUD_DAMAGE: Color = (220, 70, 80)
HUD_BACK: Color = (50, 50, 60)
HUD_FRAME: Color = (12, 12, 16)
HUD_STAMINA: Color = (230, 200, 80)


def paste_character(image: Image.Image, frame: Frame, pos: tuple[int, int]) -> None:
    """キャラの1コマを、足元が pos に来るように置く."""
    frame = frame.convert("RGBA")
    image.paste(frame, (pos[0] - CHARACTER_ANCHOR[0], pos[1] - CHARACTER_ANCHOR[1]), frame)


def draw_hud_mock(draw: ImageDraw.ImageDraw) -> None:
    """HP は明るい緑。減ったところは少し遅れて赤が追いかけて減る(その途中の様子)。"""

    def bar(x: int, y: int, w: int, h: int, rate: float, trail: float, color: Color) -> None:
        draw.rectangle((x - 1, y - 1, x + w, y + h), fill=HUD_FRAME)
        rect(draw, x, y, x + w, y + h, HUD_BACK)
        rect(draw, x, y, x + round(w * trail), y + h, HUD_DAMAGE)
        rect(draw, x, y, x + round(w * rate), y + h, color)

    bar(16, 12, 160, 6, 0.62, 0.78, HUD_GREEN)
    bar(16, 21, 160, 3, 0.8, 0.8, HUD_STAMINA)
    bar(384, 12, 240, 6, 0.7, 0.74, HUD_GREEN)
    draw.line(((504, 10), (504, 19)), fill=(240, 240, 250))


def build_preview(background: Image.Image, player_east: Frame, boss_west: Frame, boss_south: Frame) -> Image.Image:
    """背景にキャラと HUD の見本を重ね、ゲームと同じ2倍にした確認用の絵。引数はキャラの待機の最初のコマ."""
    image = background.convert("RGBA")
    paste_character(image, player_east, PLAYER_POS)
    paste_character(image, boss_west, BOSS_POS)
    # 床の上端に立ったときの見え方も確かめる
    paste_character(image, boss_south, (ALTAR_CENTER_X + 70, FLOOR_TOP + 18))
    draw_hud_mock(ImageDraw.Draw(image))
    return image.resize((WIDTH * PREVIEW_SCALE, HEIGHT * PREVIEW_SCALE), Image.NEAREST)
