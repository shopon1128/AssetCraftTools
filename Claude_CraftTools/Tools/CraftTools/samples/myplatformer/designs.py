"""実例: MyPlatformer のキャラのデザイン案 4 つと、採用案(C: マフラー忍者)のアニメーション.

出典: MyPlatformer の Tools/SpriteGen/design_data.py(2026-11-18 移植。値は元のまま)。
描き方は platformer.py。パーツの文字列は 1 文字 = 1 ピクセルで、"." は透明。

色キーの意味: H=髪/フード, S=肌, E=目, C=服, c=服の影(手前の袖), B=ベルト, P=ズボン, F=靴, K=マフラー, O=輪郭線。
奥側の手足は "_back" 付きの暗い色を使い、手前の手足と見分けられるようにする。
"""

from __future__ import annotations

from platformer import Animation, Design, LegPose, Point, Pose, swap_sides
from sprite_api import Color

# ---------------------------------------------------------------------------
# 配色
# ---------------------------------------------------------------------------

PALETTE_ADVENTURER: dict[str, Color] = {
    "H": (92, 58, 41),
    "S": (242, 195, 154),
    "E": (32, 24, 40),
    "C": (216, 70, 58),
    "c": (168, 50, 44),
    "B": (120, 80, 50),
    "P": (52, 64, 107),
    "F": (58, 42, 34),
    "O": (27, 20, 36),
    "S_back": (201, 150, 116),
    "c_back": (130, 38, 40),
    "P_back": (38, 47, 80),
    "F_back": (40, 30, 26),
}

PALETTE_HOODIE: dict[str, Color] = {
    "H": (64, 140, 214),
    "S": (246, 204, 170),
    "E": (32, 24, 40),
    "C": (64, 140, 214),
    "c": (44, 104, 170),
    "B": (44, 104, 170),
    "P": (52, 56, 84),
    "F": (232, 96, 64),
    "O": (24, 28, 44),
    "S_back": (206, 160, 130),
    "c_back": (34, 80, 134),
    "P_back": (38, 40, 62),
    "F_back": (176, 70, 50),
}

PALETTE_NINJA: dict[str, Color] = {
    "H": (46, 50, 82),
    "S": (238, 196, 160),
    "E": (24, 20, 32),
    "C": (46, 50, 82),
    "c": (34, 36, 62),
    "B": (150, 120, 70),
    "P": (46, 50, 82),
    "F": (30, 30, 44),
    "K": (226, 60, 64),
    "O": (14, 12, 22),
    "S_back": (196, 152, 124),
    "c_back": (26, 28, 48),
    "P_back": (32, 34, 58),
    "F_back": (22, 22, 34),
    "K_back": (170, 40, 52),
}

PALETTE_SLIM: dict[str, Color] = {
    "H": (236, 196, 92),
    "S": (242, 198, 160),
    "E": (32, 40, 56),
    "C": (70, 150, 96),
    "c": (48, 112, 72),
    "B": (60, 44, 36),
    "P": (74, 62, 56),
    "F": (40, 32, 30),
    "O": (22, 24, 30),
    "S_back": (200, 154, 124),
    "c_back": (36, 86, 56),
    "P_back": (54, 44, 40),
    "F_back": (28, 22, 22),
}

# ---------------------------------------------------------------------------
# デザイン案
# ---------------------------------------------------------------------------

DESIGN_ADVENTURER = Design(
    key="A_adventurer",
    title="A: 冒険者(16x24 / 約2.6頭身)",
    cell_size=(16, 24),
    palette=PALETTE_ADVENTURER,
    head=[
        "..HHHH..",
        ".HHHHHH.",
        "HHHHHHHH",
        "HHHHSHHS",
        "HHHSSSES",
        "HHSSSSES",
        ".HSSSSSS",
        "..SSSSS.",
    ],
    head_blink=[
        "..HHHH..",
        ".HHHHHH.",
        "HHHHHHHH",
        "HHHHSHHS",
        "HHHSSSSS",
        "HHSSSSES",
        ".HSSSSSS",
        "..SSSSS.",
    ],
    head_pos=(4, 2),
    torso=[
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "BBBBBB",
        "PPPPPP",
    ],
    torso_pos=(5, 10),
    ground_y=22,
    back_hip=(6, 15),
    front_hip=(8, 15),
    back_shoulder=(6, 11),
    front_shoulder=(10, 11),
)

DESIGN_HOODIE = Design(
    key="B_chibi_hoodie",
    title="B: ちびパーカー(16x16 / 2頭身)",
    cell_size=(16, 16),
    palette=PALETTE_HOODIE,
    head=[
        "...HHHH...",
        ".HHHHHHHH.",
        "HHHHHHHHHH",
        "HHHSSSSSSS",
        "HHSSSSSESS",
        "HHSSSSSESS",
        ".HHSSSSSS.",
    ],
    head_blink=[
        "...HHHH...",
        ".HHHHHHHH.",
        "HHHHHHHHHH",
        "HHHSSSSSSS",
        "HHSSSSSSSS",
        "HHSSSSSESS",
        ".HHSSSSSS.",
    ],
    head_pos=(3, 1),
    torso=[
        "CCCCCC",
        "CCCCCC",
        "CccccC",
        "PPPPPP",
    ],
    torso_pos=(5, 8),
    ground_y=14,
    back_hip=(6, 11),
    front_hip=(8, 11),
    back_shoulder=(6, 9),
    front_shoulder=(10, 9),
    arm_scale=0.7,
)

DESIGN_NINJA = Design(
    key="C_ninja_scarf",
    title="C: マフラー忍者(16x24 / 約2.6頭身)",
    cell_size=(16, 24),
    palette=PALETTE_NINJA,
    head=[
        "..HHHH..",
        ".HHHHHHH",
        "HHHHHHHH",
        "HHHHHHHH",
        "HHHSSSES",
        "HHHHSSSS",
        ".HHHHHHH",
        "..HHHHH.",
    ],
    head_blink=[
        "..HHHH..",
        ".HHHHHHH",
        "HHHHHHHH",
        "HHHHHHHH",
        "HHHSSSSS",
        "HHHHSSES",
        ".HHHHHHH",
        "..HHHHH.",
    ],
    head_pos=(4, 2),
    torso=[
        "KKKKKK",
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "BBBBBB",
        "PPPPPP",
    ],
    torso_pos=(5, 10),
    ground_y=22,
    back_hip=(6, 15),
    front_hip=(8, 15),
    back_shoulder=(6, 11),
    front_shoulder=(10, 11),
    neck=(5, 10),
    has_scarf=True,
)

DESIGN_SLIM = Design(
    key="D_slim",
    title="D: スリム(16x32 / 約4頭身)",
    cell_size=(16, 32),
    palette=PALETTE_SLIM,
    head=[
        "..HHHH.",
        ".HHHHHH",
        "HHHHHHH",
        "HHHSHHS",
        "HHSSSES",
        "HSSSSSS",
        ".SSSSS.",
    ],
    head_blink=[
        "..HHHH.",
        ".HHHHHH",
        "HHHHHHH",
        "HHHSHHS",
        "HHSSSSS",
        "HSSSSES",
        ".SSSSS.",
    ],
    head_pos=(5, 3),
    torso=[
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "CCCCCC",
        "BBBBBB",
        "PPPPPP",
    ],
    torso_pos=(5, 10),
    ground_y=30,
    back_hip=(6, 18),
    front_hip=(8, 18),
    back_shoulder=(6, 11),
    front_shoulder=(10, 11),
    arm_scale=1.7,
)

DESIGNS: list[Design] = [
    DESIGN_ADVENTURER,
    DESIGN_HOODIE,
    DESIGN_NINJA,
    DESIGN_SLIM,
]

# ---------------------------------------------------------------------------
# 比較用ポーズ。基準はデザイン A の寸法(脚の長さ 7px)で、他のデザインには
# platformer.py が脚・腕の長さに合わせて拡大縮小して当てはめる
# ---------------------------------------------------------------------------

PREVIEW_POSES: list[Pose] = [
    Pose(
        name="idle",
        body_dy=0,
        back_leg=LegPose(foot_dx=0, foot_lift=0),
        front_leg=LegPose(foot_dx=0, foot_lift=0),
        back_arm=[(0, 2), (0, 3)],
        front_arm=[(0, 2), (0, 4)],
        scarf=[(-1, 2), (-1, 4)],
    ),
    Pose(
        name="run_contact",
        body_dy=0,
        back_leg=LegPose(foot_dx=-3, foot_lift=2, knee_offset=(1, 0)),
        front_leg=LegPose(foot_dx=3, foot_lift=0, knee_offset=(1, -1)),
        back_arm=[(1, 2), (3, 2)],
        front_arm=[(-1, 2), (-3, 3)],
        scarf=[(-3, 0), (-6, 1)],
    ),
    Pose(
        name="run_pass",
        body_dy=-1,
        back_leg=LegPose(foot_dx=-1, foot_lift=3, knee_offset=(2, -1)),
        front_leg=LegPose(foot_dx=0, foot_lift=0),
        back_arm=[(0, 2), (1, 3)],
        front_arm=[(0, 2), (-1, 3)],
        scarf=[(-3, -1), (-6, 0)],
    ),
    Pose(
        name="jump",
        body_dy=0,
        back_leg=LegPose(foot_dx=-2, foot_lift=3, knee_offset=(1, 0)),
        front_leg=LegPose(foot_dx=1, foot_lift=4, knee_offset=(3, -1)),
        back_arm=[(-1, 1), (-3, 2)],
        front_arm=[(1, -2), (2, -5)],
        scarf=[(-2, 2), (-3, 5)],
    ),
    Pose(
        name="fall",
        body_dy=0,
        back_leg=LegPose(foot_dx=-2, foot_lift=0),
        front_leg=LegPose(foot_dx=2, foot_lift=1, knee_offset=(1, 0)),
        back_arm=[(-1, -2), (-2, -4)],
        front_arm=[(2, -1), (4, -3)],
        scarf=[(-2, -2), (-3, -5)],
        blink=True,
    ),
]

# ---------------------------------------------------------------------------
# 採用案(C)のアニメーション。座標の基準はデザイン A / C 共通の寸法
# ---------------------------------------------------------------------------

PLAYER_DESIGN = DESIGN_NINJA

IDLE_ARMS_BACK: list[Point] = [(0, 2), (0, 3)]
IDLE_ARMS_FRONT: list[Point] = [(0, 2), (0, 4)]
STANDING = LegPose(foot_dx=0, foot_lift=0)

RUN_CONTACT = Pose(
    name="run_1",
    body_dy=0,
    back_leg=LegPose(foot_dx=-3, foot_lift=2, knee_offset=(1, 0)),
    front_leg=LegPose(foot_dx=3, foot_lift=0, knee_offset=(1, -1)),
    back_arm=[(1, 2), (3, 2)],
    front_arm=[(-1, 2), (-3, 3)],
    # 首(x=5)から 4px まで。それより長いと先端と輪郭線がコマの左端で切れる
    scarf=[(-2, 0), (-4, 1)],
)
RUN_DOWN = Pose(
    name="run_2",
    body_dy=1,
    back_leg=LegPose(foot_dx=-3, foot_lift=3, knee_offset=(1, 1)),
    front_leg=LegPose(foot_dx=1, foot_lift=0, knee_offset=(1, 0)),
    back_arm=[(1, 2), (2, 3)],
    front_arm=[(-1, 2), (-2, 3)],
    scarf=[(-2, -1), (-4, 0)],
)
RUN_PASS = Pose(
    name="run_3",
    body_dy=0,
    back_leg=LegPose(foot_dx=-1, foot_lift=3, knee_offset=(2, -1)),
    front_leg=LegPose(foot_dx=-1, foot_lift=0),
    back_arm=[(0, 2), (1, 3)],
    front_arm=[(0, 2), (-1, 3)],
    scarf=[(-2, 0), (-4, -1)],
)

PLAYER_ANIMATIONS: list[Animation] = [
    Animation(
        name="idle",
        fps=6,
        loop=True,
        frames=[
            Pose("idle_1", 0, STANDING, STANDING, IDLE_ARMS_BACK, IDLE_ARMS_FRONT, scarf=[(-1, 2), (-1, 4)]),
            Pose("idle_2", 0, STANDING, STANDING, IDLE_ARMS_BACK, IDLE_ARMS_FRONT, scarf=[(-1, 2), (-2, 4)]),
            Pose("idle_3", 1, STANDING, STANDING, IDLE_ARMS_BACK, IDLE_ARMS_FRONT, scarf=[(-1, 2), (-2, 4)]),
            Pose("idle_4", 1, STANDING, STANDING, IDLE_ARMS_BACK, IDLE_ARMS_FRONT, scarf=[(-1, 2), (-1, 4)]),
        ],
    ),
    Animation(
        name="run",
        fps=12,
        loop=True,
        frames=[
            RUN_CONTACT,
            RUN_DOWN,
            RUN_PASS,
            swap_sides(RUN_CONTACT, "run_4"),
            swap_sides(RUN_DOWN, "run_5"),
            swap_sides(RUN_PASS, "run_6"),
        ],
    ),
    # 上昇中。1 コマ目は踏み切り直後の伸び、2 コマ目で膝を抱える。最後のコマで止める想定
    Animation(
        name="jump",
        fps=10,
        loop=False,
        frames=[
            Pose(
                name="jump_1",
                body_dy=0,
                back_leg=LegPose(foot_dx=-1, foot_lift=1),
                front_leg=LegPose(foot_dx=1, foot_lift=2, knee_offset=(1, 0)),
                back_arm=[(-1, 2), (-2, 4)],
                front_arm=[(1, -2), (2, -5)],
                scarf=[(-2, 2), (-3, 5)],
            ),
            Pose(
                name="jump_2",
                body_dy=0,
                back_leg=LegPose(foot_dx=-2, foot_lift=3, knee_offset=(1, 0)),
                front_leg=LegPose(foot_dx=1, foot_lift=4, knee_offset=(3, -1)),
                back_arm=[(-1, 1), (-3, 2)],
                front_arm=[(1, -2), (2, -5)],
                scarf=[(-2, 1), (-4, 4)],
            ),
        ],
    ),
    # 下降中。両腕を上げてばたつかせる
    Animation(
        name="fall",
        fps=10,
        loop=True,
        frames=[
            Pose(
                name="fall_1",
                body_dy=0,
                back_leg=LegPose(foot_dx=-2, foot_lift=0),
                front_leg=LegPose(foot_dx=2, foot_lift=1, knee_offset=(1, 0)),
                back_arm=[(-1, -2), (-2, -4)],
                front_arm=[(2, -1), (4, -3)],
                scarf=[(-2, -2), (-3, -5)],
            ),
            Pose(
                name="fall_2",
                body_dy=0,
                back_leg=LegPose(foot_dx=-2, foot_lift=1),
                front_leg=LegPose(foot_dx=2, foot_lift=0, knee_offset=(1, 0)),
                back_arm=[(-1, -2), (-3, -3)],
                front_arm=[(2, -1), (4, -2)],
                scarf=[(-1, -2), (-2, -5)],
            ),
        ],
    ),
    # 壁は右(向いている側)にある前提。手がコマの右端に触れる。左の壁では左右反転して使う
    Animation(
        name="wall_slide",
        fps=8,
        loop=True,
        frames=[
            Pose(
                name="wall_slide_1",
                body_dy=0,
                back_leg=LegPose(foot_dx=-1, foot_lift=1),
                front_leg=LegPose(foot_dx=3, foot_lift=3, knee_offset=(2, -1)),
                back_arm=[(2, 0), (4, -1)],
                front_arm=[(2, -2), (4, -4)],
                scarf=[(-2, -2), (-4, -4)],
            ),
            Pose(
                name="wall_slide_2",
                body_dy=0,
                back_leg=LegPose(foot_dx=-1, foot_lift=0),
                front_leg=LegPose(foot_dx=3, foot_lift=3, knee_offset=(2, -1)),
                back_arm=[(2, 0), (4, -1)],
                front_arm=[(2, -2), (4, -4)],
                scarf=[(-2, -1), (-4, -5)],
            ),
        ],
    ),
]
