"""実例: MyRogueTD の 12 ジョブの SD キャラ(髪型・服・頭の装備・持ち物・攻撃のアニメ・配色).

出典: MyRogueTD の Tools/SpriteGen/design_data.py(2026-11-18 移植。値は元のまま)。
描き方(人型の型)は humanoid.py。ここを書き換えるだけで、色・髪型・服・持ち物・ポーズを差し替えられる。

頭の楕円は横 ±9、縦 ±8.5。目は y=+2 付近なので、前髪の先は y=+1 くらいまで。
胴は肩の高さ 25〜腰 36。上下の揺れは描画側でまとめてずらす。
"""

from __future__ import annotations

from humanoid import CharacterDesign, HairStyle, ItemSpec, Pose
from look import Animation, arrow, note, plus, sparkle, speed
from sprite_api import Arc, Clipped, Color, Ellipse, Line, Point, Poly, Shape

SKIN: Color = (255, 224, 200)

# 待機: 息を吸って少し沈み、戻る
IDLE: Animation[Pose] = Animation(
    name="idle",
    frames=(
        Pose(0, 0, 0),
        Pose(0, 0, 0),
        Pose(1, 0, -1),
        Pose(1, 1, -1),
    ),
    fps=5,
    loop=True,
)

# ---------------------------------------------------------------------------
# 髪型(頭の中心からの相対)
# ---------------------------------------------------------------------------

# 前髪の切れ目が3本の、基本の短髪
CUT_BASIC: tuple[Point, ...] = (
    (-14, -14), (14, -14), (14, -1), (10, -1), (8.5, 1), (7, -1), (5, -1), (3.5, 1.5),
    (2, -1), (0, -1), (-1.5, 2.5), (-3, 0), (-3.5, 7), (-14, 7),
)

# 前髪を横に流した形
CUT_SWEPT: tuple[Point, ...] = (
    (-14, -14), (14, -14), (14, -3), (11, -2), (8, 0), (5, 1.5), (3, 0), (0, 1), (-2, 3),
    (-3, 0), (-3.5, 7), (-14, 7),
)

# 顔の横まで髪がかかる(長い髪の人向け)
CUT_LONG: tuple[Point, ...] = (
    (-14, -14), (14, -14), (14, -1), (10, -1), (8.5, 1), (7, -1), (5, -1), (3.5, 1.5),
    (2, -1), (0, -1), (-1, 3), (-1.5, 9), (-14, 9),
)

HAIR_SPIKY = HairStyle(
    cut=CUT_BASIC,
    front=(
        Poly(((-9, -4), (-14, -6), (-9, -8)), "hair", shine=True),
        Poly(((-7, -7), (-11, -12), (-4, -9)), "hair", shine=True),
        Poly(((-3, -8), (-3, -14), (2, -9)), "hair", shine=True),
        Poly(((2, -9), (7, -13), (6, -7)), "hair", shine=True),
        Poly(((7, -6), (12, -7), (9, -3)), "hair", shine=True),
    ),
)

HAIR_WILD = HairStyle(
    cut=CUT_SWEPT,
    front=(
        Poly(((-9, -3), (-15, -3), (-10, -7)), "hair", shine=True),
        Poly(((-9, -6), (-13, -12), (-5, -9)), "hair", shine=True),
        Poly(((-5, -8), (-4, -15), (1, -9)), "hair", shine=True),
        Poly(((0, -9), (6, -14), (5, -7)), "hair", shine=True),
        Poly(((5, -7), (12, -9), (9, -3)), "hair", shine=True),
        Poly(((-10, 1), (-14, 4), (-9, 5)), "hair"),
    ),
)

HAIR_PONYTAIL = HairStyle(
    cut=CUT_BASIC,
    back=(
        Poly(((-7, -6), (-13, -5), (-17, 2), (-16, 9), (-13, 4), (-11, 0), (-7, -2)), "hair", shine=True),
    ),
    front=(Poly(((-1, -9), (1, -13), (3, -9)), "hair", shine=True),),
)

HAIR_SHORT_NEAT = HairStyle(
    cut=CUT_SWEPT,
    front=(Poly(((1, -9), (4, -12), (5, -8)), "hair", shine=True),),
)

HAIR_LONG = HairStyle(
    cut=CUT_LONG,
    back=(
        Poly(((-9, -4), (-11, 4), (-12, 13), (-8, 16), (-2, 14), (-1, 6)), "hair", shine=True),
    ),
)

HAIR_TWINTAIL = HairStyle(
    cut=CUT_BASIC,
    back=(
        Poly(((-8, -6), (-14, -4), (-17, 4), (-16, 12), (-13, 8), (-12, 2), (-8, -1)), "hair", shine=True),
        Poly(((3, -8), (9, -10), (12, -4), (11, 4), (9, 0), (6, -4)), "hair", shine=True),
    ),
)

HAIR_MESSY = HairStyle(
    cut=CUT_BASIC,
    front=(
        Poly(((-8, -6), (-13, -9), (-6, -9)), "hair", shine=True),
        Poly(((-2, -9), (0, -13), (3, -9)), "hair", shine=True),
        Poly(((5, -7), (10, -9), (8, -4)), "hair", shine=True),
    ),
)

# 兜やフードで隠れる人向け。前髪だけ少し見える
HAIR_HIDDEN = HairStyle(cut=CUT_BASIC)


# ---------------------------------------------------------------------------
# 服(コマ上の座標)
# ---------------------------------------------------------------------------
TORSO = ((19, 25), (29, 25), (30, 37), (18, 37))
BELT = Poly(((18, 34), (30, 34), (30, 36), (18, 36)), "accent", shade=1)

BODY_TUNIC: tuple[Shape, ...] = (
    Poly(TORSO, "outfit"),
    Poly(((18, 34), (30, 34), (31, 39), (17, 39)), "outfit"),  # 裾
    BELT,
    Poly(((21, 25), (27, 25), (24, 29)), "accent", shade=0),  # 襟
)

BODY_LEATHER: tuple[Shape, ...] = (
    Poly(TORSO, "outfit"),
    Poly(((18, 34), (30, 34), (31, 39), (17, 39)), "outfit"),
    BELT,
    Ellipse((24, 26), (6, 2.5), "accent", shade=1),  # 毛皮の襟
)

BODY_ARMOR: tuple[Shape, ...] = (
    Poly(TORSO, "outfit"),
    Poly(((18, 34), (30, 34), (31, 39), (17, 39)), "outfit"),
    Poly(((20, 26), (29, 26), (29, 33), (20, 33)), "metal", shine=True),  # 胸当て
    BELT,
)

BODY_FULL_ARMOR: tuple[Shape, ...] = (
    Poly(TORSO, "metal", shine=True),
    Poly(((18, 34), (30, 34), (31, 39), (17, 39)), "metal", shine=True),
    BELT,
    Ellipse((19, 27), (3, 2.5), "metal", shine=True),  # 肩当て
)

BODY_ROBE: tuple[Shape, ...] = (
    Poly(((19, 25), (29, 25), (32, 43), (16, 43)), "outfit"),
    Poly(((23, 26), (25, 26), (26, 43), (22, 43)), "accent", shade=1),  # 前の縁取り
    BELT,
)

BODY_DRESS: tuple[Shape, ...] = (
    Poly(TORSO, "outfit"),
    Poly(((18, 33), (30, 33), (33, 40), (15, 40)), "outfit"),  # スカート
    Poly(((15, 39), (33, 39), (33, 40), (15, 40)), "accent", shade=0),  # 裾のフリル
    Poly(((22, 25), (26, 25), (24, 28)), "accent", shade=0),  # 胸のリボン
)

BODY_JUMPSUIT: tuple[Shape, ...] = (
    Poly(TORSO, "outfit"),
    Poly(((18, 34), (30, 34), (30, 38), (18, 38)), "outfit"),
    BELT,
    Poly(((23, 25), (25, 25), (25, 34), (23, 34)), "accent", shade=0),  # 胸のファスナー
)

BODY_ASSASSIN: tuple[Shape, ...] = (
    Poly(TORSO, "outfit"),
    Poly(((18, 34), (30, 34), (31, 39), (17, 39)), "outfit"),
    Poly(((18, 30), (30, 28), (30, 30), (18, 32)), "accent", shade=0),  # たすき
    BELT,
)


# ---------------------------------------------------------------------------
# 頭の装備(頭の中心からの相対)
# ---------------------------------------------------------------------------
HEADBAND: tuple[Shape, ...] = (
    Poly(((-10, -4), (10, -5), (10, -3), (-10, -2)), "accent", shade=0),
    Poly(((-10, -3), (-15, 0), (-14, 2), (-10, -1)), "accent", shade=0),  # 結び目のたれ
)

# 顔の前だけを開けた兜。顔が見えないと、誰なのか分かりにくいため
HELMET: tuple[Shape, ...] = (
    Clipped(
        Ellipse((0, -1), (10.5, 9.5), "metal", shine=True),
        ((-14, -14), (14, -14), (14, -1), (0, -1), (0, 7), (14, 7), (14, 14), (-14, 14)),
    ),
    Poly(((-4, -10), (-1, -15), (3, -14), (1, -9)), "plume", shine=True),  # 羽根飾り
)

FEATHER_CAP: tuple[Shape, ...] = (
    Poly(((-11, -2), (-6, -10), (4, -11), (10, -6), (11, -3)), "accent", shine=True),
    Poly(((-8, -6), (-16, -14), (-13, -8)), "feather", shade=0),
)

WITCH_HAT: tuple[Shape, ...] = (
    Poly(((-14, -3), (13, -3), (11, -6), (-12, -6)), "accent"),  # つば
    Poly(((-8, -5), (8, -5), (2, -14), (-6, -19), (-12, -17), (-5, -14)), "accent", shine=True),
    Poly(((-8, -7), (8, -7), (8, -5), (-8, -5)), "band", shade=0),
)

VEIL: tuple[Shape, ...] = (
    Poly(((-11, -6), (-3, -11), (7, -10), (11, -5), (6, -6), (-5, -5), (-10, 2), (-13, 12), (-7, 10)), "veil", shade=1),
    Poly(((-2, -10), (2, -10), (2, -6), (-2, -6)), "band", shade=0),  # 額の飾り
)

GOGGLES: tuple[Shape, ...] = (
    Poly(((-10, -4), (10, -5), (10, -2), (-10, -1)), "band", shade=0),
    Ellipse((2, -5), (2.5, 2.5), "metal", shine=True),
    Ellipse((7, -5), (2.5, 2.5), "metal", shine=True),
    Ellipse((2, -5), (1.2, 1.2), "lens", shade=0),
    Ellipse((7, -5), (1.2, 1.2), "lens", shade=0),
)

HOOD: tuple[Shape, ...] = (
    Poly(((-11, 6), (-12, -4), (-6, -11), (4, -12), (11, -6), (11, -2), (6, -4), (-2, -3), (-5, 2), (-6, 8)), "accent", shine=True),
)

RIBBONS: tuple[Shape, ...] = (
    Poly(((-9, -8), (-12, -11), (-12, -6)), "accent", shade=0),
    Poly(((-9, -8), (-6, -11), (-6, -6)), "accent", shade=0),
    Poly(((5, -9), (2, -12), (2, -7)), "accent", shade=0),
    Poly(((5, -9), (8, -12), (8, -7)), "accent", shade=0),
)

# 目より下だけを覆う。目まで隠すと表情がなくなるため
MASK_SCARF: tuple[Shape, ...] = (
    Poly(((-3, 4.5), (10, 4.5), (9, 9), (-2, 9)), "mask", shade=1),
)

# 背中のマント・たなびく布
SCARF_TAIL: tuple[Shape, ...] = (
    Poly(((18, 26), (12, 28), (8, 33), (11, 32), (14, 30), (19, 29)), "mask", shade=1),
)


# ---------------------------------------------------------------------------
# 持ち物(握る点が原点、+x が先端の向き)
# ---------------------------------------------------------------------------
SWORD = ItemSpec(
    shapes=(
        Line((-3, 0), (1, 0), 2, "grip"),
        Poly(((1, -3), (2, -3), (2, 3), (1, 3)), "accent2", shade=0),  # つば
        Poly(((2, -1), (14, -1), (16, 0), (14, 1), (2, 1)), "metal", shine=True),
    ),
    front_hand=(30, 34),
    angle=-60,
)

# 片刃の大斧。刃は +y 側(構えたときに前を向く側)に付ける
AXE = ItemSpec(
    shapes=(
        Line((-6, 0), (17, 0), 2, "grip"),
        # 柄の近くは細く、刃先に向かって広がる三日月形にする(四角いと金槌に見えるため)
        Poly(((11, 1), (9, 4), (7, 7), (9, 8), (13, 7.5), (17, 8), (19, 7), (17, 4), (15, 1)), "metal", shine=True),
        Poly(((12, -1), (14, -4), (15, -1)), "metal", shade=0),
    ),
    front_hand=(30, 34),
    angle=-75,
)

SPEAR = ItemSpec(
    shapes=(
        # 突いたときにコマ(48px)からはみ出さない長さにしている
        Line((-8, 0), (18, 0), 2, "grip"),
        Poly(((17, -2), (23, 0), (17, 2)), "metal", shine=True),
        Poly(((16, -1), (17, -2), (17, 2), (16, 1)), "accent2", shade=0),
    ),
    front_hand=(30, 33),
    angle=-80,
)

SHIELD = ItemSpec(
    shapes=(
        Poly(((-1, -9), (6, -9), (6, 4), (2.5, 9), (-1, 4)), "shield", shine=True),
        Poly(((1, -6), (4, -6), (4, 3), (2.5, 6), (1, 3)), "accent2", shade=0),
    ),
    front_hand=(30, 32),
    angle=0,
)

BOW = ItemSpec(
    shapes=(
        Poly(((0, -12), (3, -9), (4, -3), (4, 3), (3, 9), (0, 12), (2, 9), (2.5, 3), (2.5, -3), (2, -9)), "wood", shade=0),
        Poly(((2, -2), (5, -2), (5, 2), (2, 2)), "grip", shade=0),
    ),
    front_hand=(31, 31),
    angle=0,
    string_tips=((1, -11), (1, 11)),
)

MAGIC_STAFF = ItemSpec(
    shapes=(
        Line((-8, 0), (12, 0), 2, "wood"),
        Ellipse((15, 0), (3, 3), "orb", shine=True),
        Poly(((12, -2), (13, -3), (13, 3), (12, 2)), "accent2", shade=0),
    ),
    front_hand=(30, 32),
    angle=-80,
)

HEAL_STAFF = ItemSpec(
    shapes=(
        Line((-8, 0), (12, 0), 2, "accent2"),
        Ellipse((15, 0), (3.5, 3.5), "accent2", shine=True),
        Ellipse((15, 0), (1.8, 1.8), "orb", shade=0),
    ),
    front_hand=(30, 32),
    angle=-80,
)

# 肩に担ぐ大きな旗。竿は頭の後ろを通って左上へ伸び、布は竿の -y 側(担いだときに後ろ下)へ垂れる。
# 布は竿の先の方に付け、頭の左上に大きく見えるようにする(頭に重なると大部分が隠れるため)
FLAG = ItemSpec(
    shapes=(
        Line((-6, 0), (32, 0), 2, "wood"),
        Poly(((16, 0), (32, 0), (31, -14), (24, -11), (17, -13)), "flag", shade=1),
        Poly(((24, -3), (26.5, -6.5), (24, -10), (21.5, -6.5)), "accent2", shade=0),  # 菱形の紋章
        Ellipse((33, 0), (1.5, 1.5), "accent2", shine=True),
    ),
    front_hand=(28, 30),
    angle=-128,
    behind=True,
)

BOMB = ItemSpec(
    shapes=(
        Ellipse((3, 0), (4, 4), "bomb", shine=True),
        Line((5, -3), (7, -6), 1, "grip"),
        Ellipse((7.5, -7), (1.2, 1.2), "spark", shade=0),
    ),
    front_hand=(30, 33),
    angle=0,
)

FLASK = ItemSpec(
    shapes=(
        Ellipse((3, 1), (3.5, 3.5), "glass", shine=True),
        Poly(((1, 0), (5, 0), (6, 4), (0, 4)), "liquid", shade=0),
        Poly(((2, -5), (4, -5), (4, -2), (2, -2)), "glass", shade=0),
        Poly(((1.5, -6), (4.5, -6), (4.5, -5), (1.5, -5)), "grip", shade=0),
    ),
    front_hand=(30, 33),
    angle=0,
)

DAGGER = ItemSpec(
    shapes=(
        Line((-2, 0), (1, 0), 2, "grip"),
        Poly(((1, -2), (2, -2), (2, 2), (1, 2)), "accent2", shade=0),
        Poly(((2, -1), (9, -1), (10, 0), (9, 1), (2, 1)), "metal", shine=True),
    ),
    front_hand=(30, 34),
    angle=110,  # 逆手に持ち、刃を下へ向ける
)

LYRE = ItemSpec(
    shapes=(
        Poly(((-1, -6), (1, -6), (2, -1), (6, -1), (7, -6), (9, -6), (8, 2), (5, 4), (3, 4), (0, 2)), "accent2", shine=True),
        Line((3, -1), (3, 3), 1, "string"),
        Line((5, -1), (5, 3), 1, "string"),
        Poly(((-1, -7), (9, -7), (9, -6), (-1, -6)), "wood", shade=0),
    ),
    front_hand=(29, 32),
    angle=0,
)


# ---------------------------------------------------------------------------
# 攻撃アニメ(手の位置はコマ上の座標。待機の位置は各持ち物の front_hand を参照)
# ---------------------------------------------------------------------------

# 剣: 振りかぶって、前へ横に斬り払う
SWORD_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        # 腰の後ろへ引いて構える(頭の上へ振りかぶると、48px では剣が頭に隠れるか顔を横切るため)
        Pose(body_dx=-1, front_hand=(24, 33), item_angle=170, item_behind=True),
        Pose(body_dx=-2, front_hand=(22, 32), item_angle=190, item_behind=True),
        Pose(body_dx=2, front_hand=(33, 32), item_angle=-10,
             effects=(Arc((31, 29), 15, 3, -80, 40, "slashEdge"), Arc((31, 29), 14, 1.5, -70, 35, "slash"))),
        Pose(body_dx=2, front_hand=(32, 35), item_angle=40, effects=(Arc((31, 29), 15, 1.5, -10, 45, "slashEdge"),)),
        Pose(body_dx=1, front_hand=(31, 35), item_angle=10),
        Pose(front_hand=(30, 34), item_angle=-40),
    ),
    fps=12,
    loop=False,
    hit_frame=2,
)

# 斧: 頭の後ろまで振りかぶり、前の地面へ叩きつける
AXE_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        # 腰の後ろへ引き、下から大きく回して叩きつける(頭の後ろへ振りかぶると、48px では斧が頭に隠れるため)
        Pose(body_dx=-1, front_hand=(24, 32), item_angle=175, item_behind=True),
        Pose(body_dx=-2, body_dy=-1, front_hand=(23, 30), item_angle=-165, item_behind=True),
        Pose(body_dx=0, front_hand=(31, 25), item_angle=-60),
        Pose(body_dx=2, body_dy=1, front_hand=(32, 34), item_angle=25,
             effects=(Arc((30, 26), 17, 4, -90, 40, "slashEdge"), Arc((30, 26), 16, 1.5, -80, 35, "slash"))),
        Pose(body_dx=2, body_dy=1, front_hand=(32, 35), item_angle=30,
             effects=(sparkle(44, 42, 3, "impact"), sparkle(39, 43, 2, "impact"), sparkle(46, 38, 1.5, "impact"))),
        Pose(body_dx=1, front_hand=(31, 35), item_angle=-20),
        Pose(front_hand=(30, 34), item_angle=-60),
    ),
    fps=10,
    loop=False,
    hit_frame=3,
)

# 槍: 両手で引いてから、まっすぐ突く
SPEAR_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        # 突きとの差が見えるように、穂先がはっきり下がるまで引く
        Pose(body_dx=-1, front_hand=(20, 33), back_hand=(14, 34), item_angle=-5),
        Pose(body_dx=-2, front_hand=(17, 33), back_hand=(11, 34), item_angle=-3),
        Pose(body_dx=2, front_hand=(25, 32), back_hand=(19, 33), item_angle=-3,
             effects=(speed(29, 30, 40), speed(35, 32, 42), sparkle(46, 31, 2.5, "slash"))),
        Pose(body_dx=2, front_hand=(25, 32), back_hand=(19, 33), item_angle=-3, effects=(speed(29, 34, 40),)),
        Pose(body_dx=1, front_hand=(27, 33), item_angle=-40),
        Pose(front_hand=(30, 33), item_angle=-70),
    ),
    fps=12,
    loop=False,
    hit_frame=2,
)

# 盾: 構えた盾で前へ体当たりする
SHIELD_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        Pose(body_dx=-1, front_hand=(28, 32)),
        Pose(body_dx=-2, front_hand=(27, 31)),
        Pose(body_dx=2, front_hand=(34, 31),
             effects=(sparkle(43, 28, 3, "impact"), sparkle(44, 35, 2, "impact"), speed(24, 12, 20), speed(38, 10, 18))),
        Pose(body_dx=2, front_hand=(34, 31), effects=(sparkle(44, 31, 1.5, "impact"),)),
        Pose(body_dx=1, front_hand=(32, 32)),
        Pose(),
    ),
    fps=10,
    loop=False,
    hit_frame=2,
)

# 弓: 弦を引き絞って放つ
BOW_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        Pose(back_hand=(27, 31), pull=(27, 31), props=arrow(26, 31, 11)),
        Pose(body_dx=-1, back_hand=(22, 31), pull=(22, 31), props=arrow(21, 31, 13)),
        Pose(body_dx=-1, back_hand=(21, 31), pull=(21, 31), props=arrow(20, 31, 13)),
        Pose(back_hand=(21, 30), props=arrow(37, 31, 11), effects=(speed(29, 26, 34), speed(33, 28, 36))),
        Pose(back_hand=(20, 31)),
        Pose(),
    ),
    fps=10,
    loop=False,
    hit_frame=3,
)

# 術: 杖を掲げて光をため、前へ魔法の玉を撃つ
MAGIC_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        # 杖は顔の右端より前で掲げる(顔の前を横切らないように)
        Pose(front_hand=(32, 29), item_angle=-82, item_effects=(Arc((15, 0), 5, 1, 0, 359, "magic"),)),
        Pose(body_dy=-1, front_hand=(32, 27), item_angle=-85,
             item_effects=(Arc((15, 0), 6.5, 1, 0, 359, "magic"), sparkle(15, -9, 2, "magicCore"), sparkle(22, 6, 1.5, "magic"))),
        Pose(body_dx=1, front_hand=(32, 30), item_angle=-60, item_effects=(Arc((15, 0), 5, 1, 0, 359, "magic"),)),
        Pose(body_dx=1, front_hand=(33, 31), item_angle=-55,
             effects=(Ellipse((44, 15), (3, 3), "magic", shade=0), Ellipse((44, 15), (1.5, 1.5), "magicCore", shade=0),
                      sparkle(39, 19, 1.5, "magic"))),
        Pose(body_dx=1, front_hand=(32, 31), item_angle=-65,
             effects=(Ellipse((46, 12), (2, 2), "magic", shade=0), sparkle(42, 17, 1.5, "magicCore"))),
        Pose(),
    ),
    fps=10,
    loop=False,
    hit_frame=3,
)

# 癒: 目を閉じて杖を掲げ、回復の光を広げる
HEAL_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        # 杖は顔の右端より前で掲げる(顔の前を横切らないように)
        Pose(front_hand=(32, 29), item_angle=-84, eyes_closed=True),
        Pose(body_dy=-1, front_hand=(32, 27), item_angle=-86, eyes_closed=True,
             item_effects=(Arc((15, 0), 5.5, 1, 0, 359, "heal"),),
             effects=(*plus(11, 24, "heal"), *plus(40, 28, "heal"))),
        Pose(body_dy=-1, front_hand=(32, 27), item_angle=-86, eyes_closed=True,
             item_effects=(Arc((15, 0), 7, 1, 0, 359, "heal"), Ellipse((15, 0), (1, 1), "healCore", shade=0)),
             effects=(*plus(11, 19, "heal"), *plus(40, 23, "healCore"), sparkle(23, 3, 2, "healCore"))),
        Pose(front_hand=(32, 29), item_angle=-84, effects=(*plus(12, 14, "healCore"), *plus(40, 18, "heal"))),
        Pose(),
    ),
    fps=8,
    loop=False,
    hit_frame=2,
)

# 旗: 担いだ旗を後ろへ引き、竿の石突きで前を突く(旗が大きく、振り回すとコマからはみ出すため)
FLAG_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        Pose(body_dx=-1, front_hand=(26, 30), item_angle=-122),
        Pose(body_dx=-1, front_hand=(26, 30), item_angle=-118),
        Pose(body_dx=2, front_hand=(33, 31), item_angle=-160,
             effects=(sparkle(41, 29, 3, "impact"), speed(26, 30, 38), speed(34, 32, 40))),
        Pose(body_dx=2, front_hand=(33, 31), item_angle=-160, effects=(sparkle(41, 29, 1.5, "impact"),)),
        Pose(body_dx=1, front_hand=(30, 30), item_angle=-135),
        Pose(),
    ),
    fps=10,
    loop=False,
    hit_frame=2,
)

# 爆: 振りかぶって爆弾を放り投げる
BOMB_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        Pose(body_dx=-1, front_hand=(25, 30)),
        Pose(body_dx=-2, front_hand=(23, 27), item_behind=True),
        Pose(body_dx=2, front_hand=(34, 26), hide_item=True, thrown_item_at=(37, 19)),
        Pose(body_dx=2, front_hand=(34, 29), hide_item=True, thrown_item_at=(41, 11), effects=(sparkle(38, 18, 1.5, "fire"),)),
        Pose(body_dx=1, front_hand=(31, 32), hide_item=True),
        Pose(),
    ),
    fps=10,
    loop=False,
    hit_frame=2,
)

# 毒: 薬瓶を放り投げる(しぶきが散る)
POISON_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        Pose(body_dx=-1, front_hand=(25, 31)),
        Pose(body_dx=-2, front_hand=(23, 28), item_behind=True),
        Pose(body_dx=2, front_hand=(34, 27), hide_item=True, thrown_item_at=(37, 19)),
        Pose(body_dx=2, front_hand=(34, 30), hide_item=True, thrown_item_at=(41, 12),
             effects=(Ellipse((39, 21), (1, 1), "poisonFx", shade=0), Ellipse((42, 20), (0.8, 0.8), "poisonFx", shade=0))),
        Pose(body_dx=1, front_hand=(31, 32), hide_item=True),
        Pose(),
    ),
    fps=10,
    loop=False,
    hit_frame=2,
)

# 影: 踏み込んで素早く2回斬る
SHADOW_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        Pose(body_dx=-1, front_hand=(27, 30), item_angle=200),
        Pose(body_dx=3, front_hand=(35, 31), item_angle=70,
             effects=(Arc((33, 31), 11, 2, -70, 60, "slashEdge"), Arc((33, 31), 10, 1, -60, 50, "slash"))),
        Pose(body_dx=3, front_hand=(34, 34), item_angle=120),
        Pose(body_dx=2, front_hand=(29, 28), item_angle=220),
        Pose(body_dx=3, front_hand=(35, 33), item_angle=40,
             effects=(Arc((33, 30), 10, 2, -40, 80, "slashEdge"), Arc((33, 30), 9, 1, -30, 70, "slash"))),
        Pose(body_dx=1, front_hand=(31, 34), item_angle=110),
        Pose(),
    ),
    fps=14,
    loop=False,
    hit_frame=1,
)

# 歌: 目を閉じて竪琴を鳴らし、音符を飛ばす
SONG_ATTACK: Animation[Pose] = Animation(
    name="attack",
    frames=(
        Pose(front_hand=(29, 33), eyes_closed=True, mouth_open=True, effects=note(38, 22)),
        Pose(body_dx=1, front_hand=(29, 31), eyes_closed=True, mouth_open=True, effects=(*note(39, 17), *note(43, 26))),
        Pose(front_hand=(29, 33), eyes_closed=True, mouth_open=True,
             effects=(*note(41, 12), *note(44, 21), sparkle(36, 26, 1.5, "note"))),
        Pose(body_dx=-1, front_hand=(29, 32), effects=(*note(43, 7),)),
        Pose(),
    ),
    fps=8,
    loop=False,
    hit_frame=1,
)


# ---------------------------------------------------------------------------
# 全員共通のアニメ(登場・撤退)
# ---------------------------------------------------------------------------

# 登場: 白く光った姿で上から降りてきて着地し、土煙が立つ
DEPLOY: Animation[Pose] = Animation(
    name="deploy",
    frames=(
        Pose(shift_y=-14, silhouette="flash"),
        Pose(shift_y=-6, silhouette="flash"),
        Pose(body_dy=2, eyes_closed=True,
             effects=(Ellipse((15, 43), (2.5, 1.5), "dust", shade=0), Ellipse((33, 43), (2.5, 1.5), "dust", shade=0))),
        Pose(body_dy=1,
             effects=(Ellipse((12, 42), (1.5, 1), "dust", shade=0), Ellipse((36, 42), (1.5, 1), "dust", shade=0),
                      sparkle(36, 18, 2, "flash"))),
        Pose(),
    ),
    fps=12,
    loop=False,
)

# 撤退: 目を閉じてよろめき、光になって崩れて消える
RETREAT: Animation[Pose] = Animation(
    name="retreat",
    frames=(
        Pose(body_dx=-1, body_dy=1, eyes_closed=True),
        Pose(body_dx=-1, body_dy=2, eyes_closed=True, dissolve=0.25, effects=(sparkle(14, 30, 1.5, "flash"),)),
        Pose(body_dy=2, eyes_closed=True, silhouette="flash", dissolve=0.5, effects=(sparkle(32, 20, 2, "flash"),)),
        Pose(body_dy=2, eyes_closed=True, silhouette="flash", dissolve=0.8,
             effects=(sparkle(18, 14, 1.5, "flash"), sparkle(30, 8, 2, "flash"))),
        Pose(dissolve=1.0, effects=(sparkle(24, 4, 1.5, "flash"),)),
    ),
    fps=10,
    loop=False,
)


def animations(design: CharacterDesign) -> list[Animation[Pose]]:
    """1人分の書き出すアニメ(待機・攻撃・登場・撤退)."""
    return [IDLE, design.attack, DEPLOY, RETREAT]


# ---------------------------------------------------------------------------
# 12 人のデザイン
# ---------------------------------------------------------------------------
DESIGNS: list[CharacterDesign] = [
    CharacterDesign(
        key="sword",
        job="剣",
        title="青髪の少年剣士",
        palette={
            "skin": SKIN, "hair": (60, 92, 190), "eye": (40, 80, 170),
            "outfit": (70, 112, 205), "accent": (232, 232, 242), "legs": (60, 56, 82), "shoes": (96, 64, 42),
            "metal": (205, 212, 228), "grip": (110, 70, 40), "accent2": (226, 186, 72),
        },
        hair=HAIR_SPIKY,
        body=BODY_TUNIC,
        item=SWORD,
        attack=SWORD_ATTACK,
    ),
    CharacterDesign(
        key="axe",
        job="斧",
        title="赤髪の荒くれ戦士",
        palette={
            "skin": (246, 206, 176), "hair": (206, 62, 44), "eye": (120, 60, 30),
            "outfit": (146, 94, 54), "accent": (232, 214, 172), "legs": (84, 62, 50), "shoes": (70, 50, 40),
            "metal": (196, 200, 210), "grip": (120, 80, 44),
        },
        hair=HAIR_WILD,
        headgear=HEADBAND,
        body=BODY_LEATHER,
        item=AXE,
        attack=AXE_ATTACK,
    ),
    CharacterDesign(
        key="spear",
        job="槍",
        title="金髪ポニーテールの槍騎士",
        palette={
            "skin": SKIN, "hair": (242, 202, 92), "eye": (40, 130, 120),
            "outfit": (44, 150, 142), "accent": (110, 76, 50), "legs": (240, 240, 244), "shoes": (110, 76, 50),
            "metal": (210, 216, 230), "grip": (130, 90, 56), "accent2": (226, 186, 72),
        },
        hair=HAIR_PONYTAIL,
        body=BODY_ARMOR,
        item=SPEAR,
        attack=SPEAR_ATTACK,
    ),
    CharacterDesign(
        key="shield",
        job="盾",
        title="全身鎧の重騎士",
        palette={
            "skin": SKIN, "hair": (120, 90, 70), "eye": (60, 60, 80),
            "outfit": (70, 80, 150), "accent": (90, 66, 50), "legs": (150, 158, 176), "shoes": (110, 116, 132),
            "metal": (176, 186, 204), "plume": (214, 52, 52),
            "shield": (64, 86, 168), "accent2": (232, 196, 80),
        },
        hair=HAIR_HIDDEN,
        headgear=HELMET,
        body=BODY_FULL_ARMOR,
        item=SHIELD,
        attack=SHIELD_ATTACK,
        blush=False,
    ),
    CharacterDesign(
        key="bow",
        job="弓",
        title="緑髪のエルフの射手",
        palette={
            "skin": SKIN, "hair": (110, 190, 100), "eye": (50, 140, 70),
            "outfit": (62, 124, 64), "accent": (150, 104, 60), "legs": (110, 84, 60), "shoes": (90, 64, 44),
            "feather": (236, 70, 60), "wood": (150, 100, 56), "grip": (90, 60, 40), "string": (236, 236, 236),
            "metal": (205, 212, 228),
        },
        hair=HAIR_SHORT_NEAT,
        headgear=FEATHER_CAP,
        body=BODY_TUNIC,
        item=BOW,
        attack=BOW_ATTACK,
        elf_ears=True,
    ),
    CharacterDesign(
        key="magic",
        job="術",
        title="とんがり帽子の魔法使い",
        palette={
            "skin": SKIN, "hair": (150, 96, 206), "eye": (130, 70, 190),
            "outfit": (92, 62, 156), "accent": (66, 42, 112), "legs": (60, 50, 80), "shoes": (60, 46, 70),
            "band": (232, 196, 80), "wood": (120, 80, 50), "orb": (196, 140, 255), "accent2": (232, 196, 80),
        },
        hair=HAIR_LONG,
        headgear=WITCH_HAT,
        body=BODY_ROBE,
        show_legs=False,
        item=MAGIC_STAFF,
        attack=MAGIC_ATTACK,
    ),
    CharacterDesign(
        key="heal",
        job="癒",
        title="白いヴェールの僧侶",
        palette={
            "skin": SKIN, "hair": (248, 232, 182), "eye": (90, 150, 210),
            "outfit": (242, 242, 250), "accent": (232, 196, 80), "legs": (220, 220, 230), "shoes": (200, 170, 90),
            "band": (232, 196, 80), "orb": (130, 220, 255), "accent2": (232, 196, 80), "veil": (246, 246, 252),
        },
        hair=HAIR_LONG,
        headgear=VEIL,
        body=BODY_ROBE,
        show_legs=False,
        item=HEAL_STAFF,
        attack=HEAL_ATTACK,
    ),
    CharacterDesign(
        key="flag",
        job="旗",
        title="はちまきの旗手",
        palette={
            "skin": (250, 214, 186), "hair": (242, 142, 44), "eye": (170, 80, 30),
            "outfit": (206, 56, 56), "accent": (244, 244, 244), "legs": (60, 60, 80), "shoes": (80, 56, 40),
            "wood": (150, 104, 60), "flag": (64, 96, 196), "accent2": (240, 204, 80),
        },
        hair=HAIR_SPIKY,
        headgear=HEADBAND,
        body=BODY_TUNIC,
        item=FLAG,
        attack=FLAG_ATTACK,
    ),
    CharacterDesign(
        key="bomb",
        job="爆",
        title="ゴーグルの爆弾技師",
        palette={
            "skin": (246, 210, 180), "hair": (130, 86, 52), "eye": (150, 90, 40),
            "outfit": (234, 126, 42), "accent": (60, 54, 60), "legs": (234, 126, 42), "shoes": (60, 54, 60),
            "band": (60, 54, 60), "metal": (190, 196, 206), "lens": (255, 200, 80),
            "bomb": (56, 56, 72), "grip": (200, 180, 140), "spark": (255, 220, 80),
        },
        hair=HAIR_MESSY,
        headgear=GOGGLES,
        body=BODY_JUMPSUIT,
        item=BOMB,
        attack=BOMB_ATTACK,
    ),
    CharacterDesign(
        key="poison",
        job="毒",
        title="フードとマスクの薬師",
        palette={
            "skin": SKIN, "hair": (176, 222, 84), "eye": (226, 150, 40),
            "outfit": (56, 96, 66), "accent": (74, 124, 84), "legs": (50, 60, 56), "shoes": (50, 44, 50),
            "mask": (120, 80, 140), "glass": (210, 236, 236), "liquid": (130, 240, 80), "grip": (130, 90, 56),
        },
        hair=HAIR_HIDDEN,
        headgear=HOOD,
        face_cover=MASK_SCARF,
        body=BODY_ROBE,
        show_legs=False,
        item=FLASK,
        attack=POISON_ATTACK,
        blush=False,
    ),
    CharacterDesign(
        key="shadow",
        job="影",
        title="赤いマフラーの暗殺者",
        palette={
            # 輪郭線より明るい紺にする。黒に近いと輪郭が見えず、形が分からなくなるため
            "skin": SKIN, "hair": (60, 60, 84), "eye": (226, 56, 66),
            "outfit": (66, 68, 98), "accent": (80, 76, 112), "legs": (56, 56, 80), "shoes": (46, 44, 62),
            "mask": (204, 40, 54), "metal": (210, 216, 230), "grip": (60, 40, 40), "accent2": (120, 120, 140),
        },
        hair=HAIR_HIDDEN,
        headgear=HOOD,
        face_cover=MASK_SCARF,
        cape=SCARF_TAIL,
        body=BODY_ASSASSIN,
        item=DAGGER,
        attack=SHADOW_ATTACK,
        blush=False,
    ),
    CharacterDesign(
        key="song",
        job="歌",
        title="ピンクのツインテールの歌姫",
        palette={
            "skin": SKIN, "hair": (250, 142, 192), "eye": (210, 80, 150),
            "outfit": (240, 120, 172), "accent": (255, 244, 250), "legs": (255, 244, 250), "shoes": (200, 70, 120),
            "accent2": (236, 196, 84), "wood": (160, 110, 60), "string": (255, 255, 255),
        },
        hair=HAIR_TWINTAIL,
        headgear=RIBBONS,
        body=BODY_DRESS,
        item=LYRE,
        attack=SONG_ATTACK,
    ),
]
