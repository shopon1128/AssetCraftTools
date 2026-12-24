"""実例: Gohassha の宇宙飛行士のモーション(待機・手を振る・敬礼・ガッツポーズ・困惑 9 クリップ).

出典と手本としての書き出し方は同じフォルダの character_defs.py の冒頭。以下は Gohassha での元の説明。

書き出し(定義ファイルとプレビューの出力先を、ガンジーの anim_defs.py と分けて渡す):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py -- \
        --defs Tools/CraftData/astronaut_anim_defs.py --preview Tools/CraftData/preview/anim_astronaut
軸・回転の決まりは Tools/CraftTools/character/anim_api.py の docstring を参照。

一般人(Salaryman・Tourist・Kid・Worker)も同じ素体の寸法(character_defs.py の BODY)なのでボーンの位置が同じで、
Unity の Humanoid のリターゲットでこのモーションをそのまま使える(Avatar は各人物の FBX のもの)。
手の位置は宇宙飛行士の太い宇宙服とヘルメットに当たらないように決めてあるので、私服の人物ではそのぶん体から離れて見える。
"""

from anim_api import EASE_IN, EASE_OUT, Clip, HandAt, Pose, combine

# モーションを付ける人物(character_defs.py の CHARACTERS のキー)と、書き出す FBX の名前
CHARACTER = "Astronaut"
FBX_NAME = "Astronaut_Motions"
FPS = 30

# めり込みを測る相手。宇宙飛行士は発射台の上に立つので、発射台の FBX(Assets/Models/Generated からの相対パス)
ROOM_FBX = "LaunchPad.fbx"

# 宇宙飛行士の足元の、発射台の原点からの位置(キャラクターの軸 = Blender の軸)。
# RocketLauncher.prefab で Charas を Unity の (1, 0.5, 1.5) に置いている(回転 0)。Unity の (x, y, z) は Blender の (-x, -z, y)
STAND = (-1.0, -1.5, 0.5)

# 一人称のプレビュー用のカメラ(anim_build.py が必ず描く)。宇宙飛行士は一人称で使わないので、目の高さに置くだけ
FIRST_PERSON_CAMERA = {"position": (0.0, -0.30, 1.50), "pitch_down": 12.0, "fov_y": 70.0}

# ----------------------------------------------------------------------
# 姿勢
# ----------------------------------------------------------------------

# 腕を体の横に下ろした基本の姿勢。宇宙服は胴が太く背中に装置があるので、ガンジー(74 度)より開いて袖を胴から離す
LEFT_ARM_DOWN = {
    "LeftUpperArm": (-4.0, 64.0, 0.0),
    "LeftLowerArm": (0.0, 0.0, -12.0),
}
RIGHT_ARM_DOWN = {
    "RightUpperArm": (-4.0, -64.0, 0.0),
    "RightLowerArm": (0.0, 0.0, 12.0),
}
ARMS_DOWN = combine(LEFT_ARM_DOWN, RIGHT_ARM_DOWN)

# 胸を張って立つ(宇宙飛行士らしく背筋を伸ばす)
STAND_TALL = {
    "Chest": (-2.0, 0.0, 0.0),
    "Head": (-2.0, 0.0, 0.0),
}

# 息を吸ったときの差分。胸を起こして肩を少しすくめる
INHALE = {
    "Chest": (-1.5, 0.0, 0.0),
    "LeftShoulder": (0.0, -2.0, 0.0),
    "RightShoulder": (0.0, 2.0, 0.0),
}

# 体の左右の揺れ(左へ傾く差分。右は符号を反転する)
SWAY = 1.2
SWAY_LEFT = {"Spine": (0.0, SWAY, 0.0), "Neck": (0.0, -SWAY * 0.5, 0.0)}
SWAY_RIGHT = {"Spine": (0.0, -SWAY, 0.0), "Neck": (0.0, SWAY * 0.5, 0.0)}

# 見物客の墜落の反応(civilian_anim_defs.py)も、この IDLE と INHALE から始まる。変えたら Civilian_Motions も書き出し直す
IDLE = combine(ARMS_DOWN, STAND_TALL)

# --- 手を振る: 右手を頭の横より高く上げ、手首から先を左右に振る ---
# 肩の関節は (±0.336, 0, 1.093)。ヘルメットは半径 約 0.3m なので、手は頭の中心から横へ 0.5m より外に出す
WAVE_WRIST = (-0.55, -0.12, 1.50)
WAVE_POLE = (-1.0, 0.3, -0.6)   # 肘を外・やや下へ張る


def _wave_hand(a_tilt: float, a_shift: float) -> HandAt:
    """右手を上げて、指先を a_tilt だけ外(-X)へ倒す。手首も a_shift だけ横へずらし、腕ごと振って見せる."""
    wrist = (WAVE_WRIST[0] + a_shift, WAVE_WRIST[1], WAVE_WRIST[2])
    return HandAt(side="Right", wrist=wrist, hand_dir=(-a_tilt, -0.10, 1.0), palm=(0.0, -1.0, 0.0), pole=WAVE_POLE)


# 振る幅(指先の傾き)と、手首を横へずらす量(m)
WAVE_TILT = 0.45
WAVE_SHIFT = 0.04
# 振っている間、体を少し手のほうへ傾けて、首をかしげる
WAVE_BODY = combine(STAND_TALL, LEFT_ARM_DOWN, {"Spine": (0.0, -2.0, 0.0), "Head": (0.0, 4.0, 0.0)})
WAVE_OUT = Pose(WAVE_BODY, hands=(_wave_hand(WAVE_TILT, -WAVE_SHIFT),))
WAVE_IN = Pose(WAVE_BODY, hands=(_wave_hand(-WAVE_TILT, WAVE_SHIFT),))
WAVE_MID = Pose(WAVE_BODY, hands=(_wave_hand(0.0, 0.0),))

# --- 敬礼: 右手の指先をバイザーの上の端(ヘルメットの右前)へ添え、肘を横へ張る ---
SALUTE_BODY = combine(LEFT_ARM_DOWN, {
    "Spine": (-2.0, 0.0, 0.0),
    "Chest": (-3.0, 0.0, 0.0),
    "Head": (-3.0, 0.0, 0.0),
})
# 指先を内(+X)へ寝かせて、ヘルメットの球(中心 約 (0, 0, 1.48)・半径 約 0.3m)のすぐ外に添える。
# 指先を上へ立てる(hand_dir の z を大きくする)と、バイザーから離れて拳を上げたように見えた
SALUTE_HAND = HandAt(side="Right", wrist=(-0.34, -0.27, 1.50), hand_dir=(0.85, -0.15, 0.35),
                     palm=(0.0, -0.4, -0.9), pole=(-1.0, 0.0, -0.2))
SALUTE = Pose(SALUTE_BODY, hands=(SALUTE_HAND,))
SALUTE_INHALE = Pose(combine(SALUTE_BODY, INHALE), hands=SALUTE.hands)

# --- ガッツポーズ: 右の拳を顔の横で握り、前腕を立てる。左手は下ろしたまま ---
GUTS_BODY = combine(LEFT_ARM_DOWN, {
    "Spine": (2.0, 0.0, -4.0),
    "Chest": (2.0, 0.0, -4.0),
    "Head": (-2.0, 0.0, 0.0),
})
GUTS_HAND = HandAt(side="Right", wrist=(-0.46, -0.20, 1.32), hand_dir=(0.10, -0.15, 1.0),
                   palm=(1.0, 0.0, 0.0), pole=(-1.0, 0.2, -1.0))
# 振りかぶり: 拳を腰の前に引いて構える
GUTS_WINDUP_HAND = HandAt(side="Right", wrist=(-0.34, -0.26, 0.92), hand_dir=(0.30, -0.80, 0.50),
                          palm=(1.0, 0.0, 0.0), pole=(-1.0, 0.4, -0.6))
GUTS = Pose(GUTS_BODY, hands=(GUTS_HAND,))
GUTS_WINDUP = Pose(combine(LEFT_ARM_DOWN, {"Spine": (6.0, 0.0, 4.0), "Chest": (4.0, 0.0, 4.0)}),
                   hands=(GUTS_WINDUP_HAND,))
# 拳を突き上げすぎてから戻る(勢いを見せる)。繰り返しでは拳を小さく突き上げる
GUTS_OVER = Pose(combine(GUTS_BODY, {"Chest": (-3.0, 0.0, -2.0)}), hands=(
    HandAt(side="Right", wrist=(-0.47, -0.18, 1.38), hand_dir=(0.10, -0.15, 1.0), palm=(1.0, 0.0, 0.0),
           pole=(-1.0, 0.2, -1.0)),
))
GUTS_PUMP = Pose(combine(GUTS_BODY, {"Spine": (2.0, 0.0, 0.0)}), hands=(
    HandAt(side="Right", wrist=(-0.45, -0.21, 1.27), hand_dir=(0.15, -0.20, 1.0), palm=(1.0, 0.0, 0.0),
           pole=(-1.0, 0.2, -1.0)),
))

# --- 困惑(発射が中止されて「え?」): 一瞬のけぞって肩をすくめ、両手を腰の前に浮かせたまま、首を左右に振って見回す ---
# 両手は体の前で半分上げる(何が起きたのか分からず、手のやり場に困る)。下ろした腕から前へ振り、肘を曲げる
CONFUSED_ARMS = {
    "LeftUpperArm": (-14.0, 54.0, 0.0),
    "LeftLowerArm": (0.0, 0.0, -38.0),
    "RightUpperArm": (-14.0, -54.0, 0.0),
    "RightLowerArm": (0.0, 0.0, 38.0),
}
SHRUG = {
    "LeftShoulder": (0.0, -5.0, 0.0),
    "RightShoulder": (0.0, 5.0, 0.0),
}
# 首をかしげて見回す基本の姿勢
CONFUSED_BODY = combine(CONFUSED_ARMS, {"Head": (0.0, 7.0, 0.0)})
# 「え?」の瞬間。上体を少し反らし、顔を上げ、肩をすくめる
STARTLE = combine(CONFUSED_ARMS, SHRUG, {
    "Spine": (-4.0, 0.0, 0.0),
    "Chest": (-3.0, 0.0, 0.0),
    "Head": (-6.0, 0.0, 0.0),
})
# 見回すときの首の向き(度)。Humanoid の首・頭の左右の可動域(既定 ±40 度)に収まるよう、首と頭に分けて回す
LOOK_NECK = 15.0
LOOK_HEAD = 20.0
LOOK_CHEST = 6.0


def _look(a_side: float) -> dict:
    """a_side = +1 で左、-1 で右を見る(胸を少しひねり、首と頭で残りを回す)."""
    return combine(CONFUSED_BODY, {
        "Chest": (0.0, 0.0, LOOK_CHEST * a_side),
        "Neck": (0.0, 0.0, LOOK_NECK * a_side),
        "Head": (0.0, 0.0, LOOK_HEAD * a_side),
    })


POSES: dict[str, Pose] = {
    "idle": Pose(IDLE),
    "idle_inhale_left": Pose(combine(IDLE, INHALE, SWAY_LEFT)),
    "idle_inhale_right": Pose(combine(IDLE, INHALE, SWAY_RIGHT)),
    "wave_mid": WAVE_MID,
    "wave_out": WAVE_OUT,
    "wave_in": WAVE_IN,
    "salute": SALUTE,
    "salute_inhale": SALUTE_INHALE,
    "guts_windup": GUTS_WINDUP,
    "guts_over": GUTS_OVER,
    "guts": GUTS,
    "guts_pump": GUTS_PUMP,
    "startle": Pose(STARTLE),
    "confused": Pose(CONFUSED_BODY),
    "look_left": Pose(_look(1.0)),
    "look_right": Pose(_look(-1.0)),
}
# ----------------------------------------------------------------------
# クリップ(30fps)
# ----------------------------------------------------------------------
# 1つの動き = 登場の動き(<名前>。待機から始まり、決めの姿勢で終わる)と、繰り返しの動き(<名前>Loop)。
# Unity では <名前> の再生が終わったら <名前>Loop へ移す(ガンジーのリザルトの反応と同じ組み方)

CLIPS: dict[str, Clip] = {
    # 8 秒で、吸う(左へ揺れる)→ 吐く → 吸う(右へ揺れる)→ 吐く
    "Idle": Clip(
        keys=((0, "idle"), (60, "idle_inhale_left"), (120, "idle"), (180, "idle_inhale_right"), (240, "idle")),
        loop=True,
        preview=(0,),
    ),
    "Wave": Clip(keys=((0, "idle"), (14, "wave_mid", EASE_OUT), (18, "wave_mid")), preview=(18,)),
    # 外 → 内 → 外 を 1 秒に 1 往復
    "WaveLoop": Clip(keys=((0, "wave_mid"), (8, "wave_out"), (23, "wave_in"), (30, "wave_mid")), loop=True,
                     preview=(8, 23)),
    "Salute": Clip(keys=((0, "idle"), (12, "salute", EASE_OUT), (18, "salute")), preview=(18,)),
    "SaluteLoop": Clip(keys=((0, "salute"), (45, "salute_inhale"), (90, "salute")), loop=True, preview=(45,)),
    "GutsPose": Clip(keys=((0, "idle"), (10, "guts_windup", EASE_IN), (15, "guts_over", EASE_OUT), (22, "guts")),
                     preview=(10, 22)),
    # 拳を 2 回小さく突き上げて、少し止める
    "GutsPoseLoop": Clip(keys=((0, "guts", EASE_IN), (5, "guts_pump", EASE_OUT), (10, "guts", EASE_IN),
                               (15, "guts_pump", EASE_OUT), (20, "guts"), (45, "guts")), loop=True, preview=(5,)),
    # 発射中止(STOP)の反応。素早くのけぞってから(EASE_OUT)、首をかしげた姿勢に落ち着く
    "Confused": Clip(keys=((0, "idle"), (5, "startle", EASE_OUT), (16, "confused")), preview=(5, 16)),
    # 左を見て少し止まり、右を見て少し止まり、正面へ戻る(2 秒)
    "ConfusedLoop": Clip(keys=((0, "confused"), (10, "look_left", EASE_OUT), (20, "look_left"),
                               (34, "look_right", EASE_OUT), (46, "look_right"), (60, "confused")),
                         loop=True, preview=(10, 34)),
}
