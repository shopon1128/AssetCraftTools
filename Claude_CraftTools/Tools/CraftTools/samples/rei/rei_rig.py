"""レイの骨・骨への付き方・揺れ物の網・ポーズの絵・動きの定義(組み立て方は Tools/CraftTools/anime/ の rig.py・web.py・sway.py・posing.py・moving.py).

位置は三面図の画素の組 (中心からの横, 高さ, 側面図の横) で、体と服の定義(rei_outfit.py)と同じ。横はキャラクターの左が正。
骨の名前は Unity の HumanBodyBones にそろえる。左右の対になる骨は、左だけを書く。
"""

from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from anime.moving import Clip
from anime.pose import Pose, Reach
from anime.posing import Shot
from anime.rig import SIDE_MARK, Joint
from anime.sway import Block, Hold
from anime.web import Web, picked
from rei_outfit import POSE, SHEETS, SKIRT

# ----------------------------------------------------------------------
# 骨
# ----------------------------------------------------------------------

_FINGER_SOFT = 2.6  # 指の関節で、となりの骨へ移る幅の半分

JOINTS = {
    "Hips": Joint(None, (0, 520, 709)),
    "Spine": Joint("Hips", (0, 468, 706), soft=16),
    "Chest": Joint("Spine", (0, 438, 710), soft=14),
    "UpperChest": Joint("Chest", (0, 406, 716), soft=16),
    "Neck": Joint("UpperChest", (0, 360, 733), soft=12),
    "Head": Joint("Neck", (0, 316, 737), soft=10, tip=(0, 172, 737)),
    # 肩と腕の範囲を限るのは、ケープや前身ごろのうち、腕から遠い所まで持ち上げないため
    "LeftShoulder": Joint("UpperChest", (10, 382, 726), soft=14, aim=(1, 0, 0), reach=(20, 75)),
    "LeftUpperArm": Joint("LeftShoulder", (42, 386, 733), soft=22, aim=(0.55, 0.83, 0.1), reach=(28, 70)),
    "LeftLowerArm": Joint("LeftUpperArm", (100, 474, 748), soft=24, half="LeftElbow", twist=0.5, front=(0.25, 0.1, 1)),
    "LeftHand": Joint("LeftLowerArm", (157.5, 562, 761.5), soft=8, tip=(178, 582, 767.5), front=(-0.83, 0.55, 0)),
    "LeftThumbProximal": Joint("LeftHand", (160.6, 573, 753.1), soft=_FINGER_SOFT),
    "LeftThumbIntermediate": Joint("LeftThumbProximal", (165, 583, 750.4), soft=_FINGER_SOFT),
    "LeftThumbDistal": Joint("LeftThumbIntermediate", (168.6, 594, 749.4), soft=_FINGER_SOFT, tip=(170.9, 603.5, 749)),
    "LeftIndexProximal": Joint("LeftHand", (179, 582.5, 758.8), soft=_FINGER_SOFT),
    "LeftIndexIntermediate": Joint("LeftIndexProximal", (187, 595, 761.2), soft=_FINGER_SOFT),
    "LeftIndexDistal": Joint("LeftIndexIntermediate", (192.3, 606, 763.2), soft=_FINGER_SOFT, tip=(195.3, 616.4, 764.5)),
    "LeftMiddleProximal": Joint("LeftHand", (179, 582.5, 767.6), soft=_FINGER_SOFT),
    "LeftMiddleIntermediate": Joint("LeftMiddleProximal", (184, 595, 769.2), soft=_FINGER_SOFT),
    "LeftMiddleDistal": Joint("LeftMiddleIntermediate", (187.6, 607, 770.4), soft=_FINGER_SOFT, tip=(191.6, 619.4, 771.3)),
    "LeftRingProximal": Joint("LeftHand", (179, 582.5, 774.2), soft=_FINGER_SOFT),
    "LeftRingIntermediate": Joint("LeftRingProximal", (185.5, 595, 775.6), soft=_FINGER_SOFT),
    "LeftRingDistal": Joint("LeftRingIntermediate", (190.3, 605, 776.4), soft=_FINGER_SOFT, tip=(192.9, 615.4, 776)),
    "LeftLittleProximal": Joint("LeftHand", (177.5, 583, 778.7), soft=_FINGER_SOFT),
    "LeftLittleIntermediate": Joint("LeftLittleProximal", (183.5, 593, 780.7), soft=_FINGER_SOFT),
    "LeftLittleDistal": Joint("LeftLittleIntermediate", (187.6, 601, 781.4), soft=_FINGER_SOFT, tip=(190.2, 608.3, 781)),
    # 脚の付け根は、またの下から腰骨へ斜めに折れる
    "LeftUpperLeg": Joint("Hips", (31, 541, 712), soft=20, aim=(0.35, 0.94, 0)),
    "LeftLowerLeg": Joint("LeftUpperLeg", (34.5, 748, 721), soft=26, half="LeftKnee", front=(0.1, 0, -1)),
    "LeftFoot": Joint("LeftLowerLeg", (37.2, 959, 729), soft=12, aim=(0, 1, 0), front=(0, 1, 0)),
    "LeftToes": Joint("LeftFoot", (37.2, 1010, 690), soft=8, aim=(0, 0, -1), tip=(37.2, 1014, 662)),
}

# ----------------------------------------------------------------------
# 部品がどの骨に付いていくか。部品の名前の頭と、一番長く合う行を使う。@ は、部品の側(左の部品なら Left)
# ----------------------------------------------------------------------


def _own(*names: str) -> tuple[str, ...]:
    return tuple(SIDE_MARK + name for name in names)


_TRUNK = ("Hips", "Spine", "Chest", "UpperChest")
_ARMS = ("LeftShoulder", "RightShoulder", "LeftUpperArm", "RightUpperArm")
_NECK = ("UpperChest", "Neck")
_SHOULDER = ("UpperChest", *_own("Shoulder", "UpperArm"))  # 肩のケープ。背骨の下のほうを入れると、胸より低い所にある裾が、腕に付いていかない
_LEFT_LEG, _RIGHT_LEG = (tuple(side + name for name in ("UpperLeg", "LowerLeg", "Foot")) for side in ("Left", "Right"))

FOLLOW = {
    # 頭
    **dict.fromkeys(("Head", "Ear", "Eye", "Iris", "Lash", "LowerLid", "Crease", "Brow", "Mouth", "Nose", "Sweat", "Hair", "Pin"), ("Head",)),
    # 首
    "Neck": (*_NECK, "Head"), **dict.fromkeys(("NeckBand", "Turtleneck", "Collar"), _NECK),
    # 胴
    **dict.fromkeys(("Blouse", "Corset", "Tie"), _TRUNK), **dict.fromkeys(("Belt", "Buckle", "Pouch"), ("Hips", "Spine")), "Skirt": ("Hips",),
    "TieKnot": ("UpperChest",),
    # 脚
    "Shorts": ("Hips", "LeftUpperLeg", "RightUpperLeg"),
    **dict.fromkeys(("LegBare", "ShortSock"), _RIGHT_LEG), **dict.fromkeys(("LegThigh", "Stocking", "ThighBelt", "ThighBuckle"), _LEFT_LEG),
    "BootUpper": _own("LowerLeg", "Foot", "Toes"), **dict.fromkeys(("BootCuff", "BootFlap", "BootLoop", "BootTag"), _own("LowerLeg")),
    "Ankle": _own("LowerLeg", "Foot"), "Sole": _own("Foot", "Toes"), "Heel": _own("Foot"),
    # 腕
    "Sleeve": _own("UpperArm", "LowerArm"), **dict.fromkeys(("ArmCover", "Palm"), _own("LowerArm", "Hand")),
    **{part: _own("Hand", *(name + joint for joint in ("Proximal", "Intermediate", "Distal")))
       for part, name in (("Thumb", "Thumb"), ("Index", "Index"), ("Middle", "Middle"), ("Ring", "Ring"), ("Pinky", "Little"))},
    # コートとケープ
    "Coat": _TRUNK, "CoatFront": (*_TRUNK, *_own("Shoulder")), "Cape": (*_TRUNK, *_ARMS), "Capelet": _SHOULDER,
    "Hood": ("UpperChest", *_ARMS), "Clasp": ("UpperChest",),
}
# 曲がらない物(金具など)。全体が1つの塊で動く
SOLID = ("Clasp", "TieKnot", "Buckle", "ThighBuckle", "BootLoop", "BootTag", "AnkleDisc", "AnkleRing", "AnkleWindow", "Heel")
# ほかの部品に留めた物。{留めた相手: 留めた部品}。相手と同じ付き方で動く(髪飾りを頭に付けたままにすると、留めた毛束だけが揺れて、髪飾りが髪に埋もれる)
CLIPPED = {"Hair_left_a": ("PinFrame", "PinLine", "PinGemUpper", "PinGemLower")}

# ----------------------------------------------------------------------
# 揺れ物の網と、体の当たり
# ----------------------------------------------------------------------

_SHEET = {sheet.name: sheet for sheet in SHEETS}


def _around(table: Mapping[int, Sequence[tuple[float, float]]], middle: float) -> list[np.ndarray]:
    """(高さ, 半径) の並びで書いた、頭を囲む縦の線。角度は度で、正面 0・キャラクターの左 90。middle は中心の、側面図の横."""
    return [POSE.line([(r * np.sin(np.radians(a)), y, middle - r * np.cos(np.radians(a))) for y, r in spots]) for a, spots in table.items()]


# 前髪(0 と ±30 度)は短く、横と後ろは肩の上まで。半径は、重なった毛束の厚みのまん中
_HAIR = {0: [(205, 68), (230, 76), (254, 76), (277, 73)], 30: [(205, 57), (235, 61), (264, 65), (292, 63)], 60: [(215, 50), (250, 58), (290, 62), (328, 52)],
         90: [(215, 46), (250, 53), (290, 54), (326, 44)], 120: [(215, 50), (250, 60), (290, 68), (328, 60)], 150: [(215, 54), (250, 65), (290, 66), (328, 50)],
         180: [(215, 56), (250, 65), (290, 67), (328, 50)]}

_CAPELET_DOWN = (0.08, 0.25, 0.45, 0.63, 0.82, 1.0)  # 肩のケープの節を置く、縦の位置

WEBS = [
    Web("Hair", _around(_HAIR | {360 - angle: spots for angle, spots in reversed(_HAIR.items()) if angle % 180}, 735), ("Hair", "HairCrown", "HairCrownLines"), ("Head",),
        ("head", "hood"), sides="one", ring=True, stiff=2.0, drag=6.0, gap=2.0),
    Web("Tie", [POSE.line([(0, 398, 668), (0, 425, 658), (0, 452, 657)])], ("Tie",), _TRUNK, ("trunk",), sides="one", stiff=1.0),
    # 正面と背中のまん中・真横と、脚の前と後ろに線を置く。
    # 元の向きをももからも取る(腰だけから取ると、座ったときに、ももに乗った布を真下へ戻そうとする力が残り、少しずつ滑り落ちる)
    Web("Skirt", [SKIRT.surface(angle, np.array([492.0, 530.0, 568.0, 604.0])) for angle in range(0, 360, 30)], ("Skirt", "PouchBig", "PouchSmall"),
        # お腹には当てない(座ると、ももとお腹の間で布がはさまれて乱れる)。ひだが開くので、横へは大きく広がる。間は、ひだの谷の深さより広く
        ("Hips", "Spine", "LeftUpperLeg", "RightUpperLeg"), ("leg", "hip"), sides="one", ring=True, stiff=1.5, room=(0.5, 1.6), gap=10.0),
    # 前の縁(裾は、尖った裏地の先まで)・前身ごろと脇の境・背中の角・背中の板・中央
    Web("Coat", [POSE.line(line) for line in (
        [(38.6, 440, 689), (55.8, 505, 698.7), (75.8, 575, 709), (92.6, 650, 721), (106.5, 730, 733.5), (119.5, 805, 764), (131.4, 880, 779.5)],
        [(53.6, 440, 710.7), (71, 505, 729), (96, 575, 752), (126, 650, 772), (154.5, 712, 786), (159, 754, 822), (169, 790, 823.5)],
        [(59, 440, 767), (71.8, 505, 766), (96, 575, 771), (126.8, 650, 806.3), (151, 702, 821.5), (146, 731, 829), (127, 751, 832)],
        [(34, 440, 768), (48, 505, 767), (68, 575, 772), (85, 650, 791), (90, 705, 804), (93, 750, 812), (95, 795, 815)],
        [(0, 440, 770), (0, 505, 768), (0, 575, 779), (0, 650, 797), (0, 705, 807), (0, 760, 812), (0, 814, 810.5)],
    )], ("CoatFront", "CoatSide", "CoatGusset", "CoatPanel", "CoatPanelMid", "CoatBack", "CoatTail"), _TRUNK, ("leg", "hip", "trunk", "arm"), sides="whole", stiff=0.7, over=("Skirt",),
        beside=("arm",)),
    Web("Cape", picked(_SHEET["CapeBack"], (0.0, 0.25, 0.5), (0.3, 0.48, 0.66, 0.83, 1.0)), ("CapeBack", "CapeTrim"), (*_TRUNK, *_ARMS), ("leg", "hip", "trunk", "arm"), sides="whole", stiff=0.7,
        over=("Coat",)),
    Web("Sleeve", picked(_SHEET["Sleeve"], [i / 6 for i in range(6)], (0.42, 0.7, 1.0)), ("Sleeve", "SleeveUnder"), _own("UpperArm", "LowerArm"), ("arm",), ring=True, stiff=1.2,
        gap=10.0),  # 腕の当たりは骨の太さなので、手首の黒い布の厚みも入れる。脚には当てない(腕をひざに置くと、両側から押されて裏返る)
    # 背中のケープの縁のすぐ内側で、体に縫い付ける(端まで揺らすと、腕を開いたときに抜け出てすき間が開くか、背中のケープの上へ跳ね上がる)
    Web("Capelet", picked(_SHEET["CapeletLow"], (0.105, 0.25, 0.4, 0.55, 0.69), _CAPELET_DOWN), ("CapeletLow", "CapeletTop"), _SHOULDER, ("arm", "trunk"),
        stiff=1.5, gap=10.0, sewn=picked(_SHEET["CapeletLow"], (0.82,), _CAPELET_DOWN)[0]),
]

BLOCKS = [
    Block("hip", "Hips", ((-24, 538, 712), (24, 538, 712)), (37, 37)),
    Block("trunk", "Spine", ((0, 495, 705), (0, 446, 709)), (36, 35)),
    Block("trunk", "UpperChest", ((0, 430, 711), (0, 392, 717)), (35, 34)),
    Block("leg", "LeftUpperLeg", ((32, 556, 713), (34, 738, 720)), (34, 22)),
    Block("leg", "LeftLowerLeg", ((35, 752, 722), (37, 900, 731)), (23, 16)),
    Block("leg", "LeftLowerLeg", ((37, 912, 731), (37, 944, 732)), (27, 24)),
    Block("leg", "LeftFoot", ((37.2, 990, 738), (37.2, 1000, 686)), (23, 23)),
    Block("arm", "LeftUpperArm", ((46, 396, 735), (99, 473, 748)), (14, 14)),
    Block("arm", "LeftLowerArm", ((101, 475, 748), (155, 558, 761)), (13, 11)),
    Block("arm", "LeftHand", ((166, 572, 764), (178, 590, 767)), (10, 10)),
    Block("head", "Head", ((0, 262, 733), (0, 285, 728)), (52, 44)),
    # フードと襟の上の面。頭を傾けたときに、毛先がのる
    Block("hood", "UpperChest", ((22, 376, 738), (60, 384, 740)), (30, 18)),
    Block("hood", "UpperChest", ((-22, 376, 738), (-60, 384, 740)), (30, 18)),
    Block("hood", "UpperChest", ((0, 372, 764), (0, 376, 772)), (30, 24)),
]
FLOOR = 1025.5  # 床の高さ(靴底の下)
HEAD_METERS = 0.277  # Unity での、頭の高さ。身長が約 155cm になる

# ----------------------------------------------------------------------
# ポーズの絵
# ----------------------------------------------------------------------

_FINGERS = {"Index": 0.8, "Middle": 0.95, "Ring": 1.1, "Little": 1.2}  # 力を抜いた手の、指ごとの曲がり具合(小指ほど深く曲がる)
_KNUCKLES = {"Proximal": 0.8, "Intermediate": 1.0, "Distal": 0.7}


def _curl(left: float, right: float) -> dict[str, tuple[float, float, float]]:
    """左右の指を、手のひらの側へ、およそこの角度(度)ずつ軽く曲げる."""
    turns = {}
    for side, amount, inward in (("Left", left, 1.0), ("Right", right, -1.0)):
        turns |= {side + finger + joint: (0.0, inward * amount * deep * share, 0.0) for finger, deep in _FINGERS.items() for joint, share in _KNUCKLES.items()}
        turns |= {side + joint: (amount / 2, 0.0, 0.0) for joint in ("ThumbProximal", "ThumbIntermediate")}
    return turns


_LIKE = str(Path(__file__).resolve().parent / "sheets" / "poses.png")  # この絵の「ポーズ参考」を手本にする(3つ目の歩きは、下の CLIPS で作り直す)

SHOTS = {
    "Stand": Shot(Pose("立つ", {"Head": (4, 0, 0), **_curl(12, 12)}, {
        "LeftHand": Reach((108, 588, 742), (1, 0, 0.6)),
        "RightHand": Reach((-108, 588, 742), (-1, 0, 0.6)),
    }), yaw=20, like=(_LIKE, (605, 618, 737, 990))),
    "Chest": Shot(Pose("胸に手", {"Head": (7, -3, -4), **_curl(14, 10)}, {
        "LeftHand": Reach((108, 588, 742), (1, 0, 0.6)),
        "RightHand": Reach((-30, 420, 650), (-0.6, 1, 0.3), (0, 0, 1), (0.6, -0.7, 0)),
    }), yaw=20, like=(_LIKE, (742, 618, 868, 984))),
    # 手本は少し見下ろした絵。骨盤を後ろへ倒して背中を丸めないと、ももが腰へ深く入り、スカートの行き場がなくなる
    "Sit": Shot(Pose("ひざを抱えて座る", {"Hips": (-24, 0, 0), "Spine": (16, 0, 0), "Chest": (14, 0, 0), "UpperChest": (6, 0, 0), "Neck": (4, 0, 6), "Head": (-2, -6, 12), **_curl(14, 14)}, {
        "LeftFoot": Reach((25, 959, 430), (0.05, -1, -0.2), (0, 1, 0), (0.1, 0, -1)),
        "RightFoot": Reach((-25, 959, 430), (-0.05, -1, -0.2), (0, 1, 0), (-0.1, 0, -1)),
        "LeftHand": Reach((4, 786, 594), (1, 0.9, 0.4), (0, 1, 0.2), (-1, 0.1, -0.2)),
        "RightHand": Reach((-2, 770, 578), (-1, 0.9, 0.4), (0, 1, 0.2), (1, 0.2, -0.3)),  # 左の袖の上。これより低いと、指が袖の布に沈む
    }, shift=(0, 450, 0)), yaw=28, pitch=18, like=(_LIKE, (990, 728, 1152, 977)),
        # コートの前の縁を、ひざとすねの脇に押さえておく(重さだけに任せると、開いた前から脚が抜けて、コートが後ろへ落ちる)
        holds=[Hold("Coat", column, row, side + bone, (sign * x, y, s)) for side, sign, column in (("Left", 1, 0), ("Right", -1, 8))
               for row, bone, (x, y, s) in ((2, "UpperLeg", (56, 735, 696)), (4, "LowerLeg", (62, 850, 728)))]),
}

# ----------------------------------------------------------------------
# 繰り返す動き。その場で足踏みする形で、前へは進まない
# ----------------------------------------------------------------------

# 歩きは、設定画のポーズ1枚から想像で作った物が可愛くならず、外した。手本になる動き(Mixamo など)を見つけてから作る
CLIPS: dict[str, Clip] = {}
