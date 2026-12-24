"""実例: Gohassha のガンジーのモーション(待機・ボタンを押す・リザルトの反応 21 クリップ).

見どころ: 部屋のボタンへ手を伸ばす Reach と接触の測定・左右反転(mirror_pose)・つなぎ方(EASE_IN / EASE_OUT)・
体に対する手の IK(HandAt。合掌・拍手)・表情(Clip.expression)・親指(サムズアップ)。
出典と手本としての書き出し方は同じフォルダの character_defs.py の冒頭。以下は Gohassha での元の説明。

書き出し: sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py
軸・回転の決まりは Tools/CraftTools/character/anim_api.py の docstring を参照。
"""

from anim_api import EASE_IN, EASE_OUT, LINEAR, Clip, HandAt, Pose, Reach, combine, mirror_hand, mirror_pose

# モーションを付ける人物(character_defs.py の CHARACTERS のキー)と、書き出す FBX の名前
CHARACTER = "Gandhi"
FBX_NAME = "Gandhi_Motions"
FPS = 30

# 手を伸ばす先(ボタン)の位置を読む部屋の FBX(Assets/Models/Generated からの相対パス)
ROOM_FBX = "ControlRoom.fbx"

# ガンジーの足元(ルート)の、部屋の原点からの位置(キャラクターの軸 = Blender の軸)。
# Room.prefab で Gandhi を Unity の z = -0.1 に置いている。Unity の (x, y, z) は Blender の (-x, -z, y) なので y = +0.1。
# 部屋の PlayerPoint(y = -0.1)より 0.2m 後ろで、ボタンまでは前に 0.7m ある
STAND = (0.0, 0.10, 0.0)

# 一人称のカメラ(Gandhi.prefab の Camera。ルートからの位置と、下向きの角度・縦の視野角)。プレビューで見え方を確かめる
FIRST_PERSON_CAMERA = {"position": (0.0, -0.30, 1.50), "pitch_down": 12.0, "fov_y": 70.0}

# ----------------------------------------------------------------------
# 姿勢
# ----------------------------------------------------------------------

# 腕を体の横に下ろした基本の姿勢。真下(90度)まで下ろすと、細い胴でも腰布に腕が埋まるので少し開く
LEFT_ARM_DOWN = {
    "LeftUpperArm": (-6.0, 74.0, 0.0),
    "LeftLowerArm": (0.0, 0.0, -14.0),
}
RIGHT_ARM_DOWN = {
    "RightUpperArm": (-6.0, -74.0, 0.0),
    "RightLowerArm": (0.0, 0.0, 14.0),
}
ARMS_DOWN = combine(LEFT_ARM_DOWN, RIGHT_ARM_DOWN)

# 右手を胸の前へ引き上げた構え。下ろした腕からボタンの上へ直接つなぐと、手と前腕が操作卓の前面を通り抜けるので、
# いったん肘を曲げて手を卓の天板より高く・手前の縁より体側へ寄せてから前へ出す。
# 構えでは背を起こしたままにする(前かがみを足すと、体ごと前へ出て前腕が卓の前面に入る)
RIGHT_ARM_RAISED = {
    "RightUpperArm": (-25.0, -45.0, 0.0),
    "RightLowerArm": (0.0, 0.0, 120.0),
}

# 老人らしく、わずかに前かがみで首を前へ出す
STOOP = {
    "Spine": (3.0, 0.0, 0.0),
    "Chest": (2.0, 0.0, 0.0),
    "Neck": (3.0, 0.0, 0.0),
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

IDLE = combine(ARMS_DOWN, STOOP)

# --- ボタンを手のひらで叩く。STOP(右のボタン)は右手で作り、GO(左のボタン)は左右反転して左手で押す ---
# ボタンは左右対称(中心から ±0.21m)なので、反転するだけで GO にそのまま届く。
# どちらも肩のやや内側・前 0.7m にあり、腕だけでは少し届かないので、前かがみで肩を前へ出し、体を少しひねって肩を送る

# 振りかぶり: 背を起こし気味にして肩をすくめ、手を体へ寄せて高く上げる
WINDUP_STOP = combine(LEFT_ARM_DOWN, {
    "Spine": (5.0, 0.0, 2.0),
    "Chest": (3.0, 0.0, 2.0),
    "Neck": (6.0, 0.0, -2.0),
    "RightShoulder": (0.0, 6.0, 8.0),
})
# 叩く: 腕をほぼ伸ばして肘を卓の手前の縁より体側に置く。肩の高さ(約 1.05m)と天板(0.95m)の差が小さいので、
# 前かがみで肩を前へ出して腕に余りができると、下を向いた肘が天板へ沈む。前かがみは浅くし、肩を前へ出して届かせる
STRIKE_STOP = combine(LEFT_ARM_DOWN, {
    "Spine": (4.0, 0.0, 4.0),
    "Chest": (2.0, 0.0, 4.0),
    "Neck": (8.0, 0.0, -4.0),
    "RightShoulder": (0.0, 0.0, 12.0),
})

# 肘は下へ向け、少しだけ外へ開く。真下に向けると、叩いている間と跳ね返りで肘が卓の天板へ沈むので、
# 体側(後ろ)へも引いて、肘を卓の手前の縁より手前に置く
RIGHT_ELBOW_DOWN = (-0.3, 0.7, -1.0)

# ボタンのキャップが沈む深さ(model_defs.py の button_travel と同じ値)
PRESS_DEPTH = 0.02
# 振りかぶった手の位置(ボタンの上・体側へ寄せる)と、そのときの指先の向き(負で指先が上 = 手首を返す)
WINDUP_HEIGHT = 0.22
WINDUP_TOWARD_BODY = 0.12
WINDUP_HAND_PITCH = -15.0
# 叩くときの手の傾き。水平に近いほど手のひら全体で叩いて見えるが、手首が下がって前腕の下側が天板に触れる
STRIKE_HAND_PITCH = 22.0
# 叩いたあと跳ね返る高さ
REBOUND_HEIGHT = 0.07


def _reach(sink: float, hand_pitch: float, offset: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> Reach:
    return Reach(side="Right", target="ButtonStopPoint", sink=sink, hand_pitch=hand_pitch,
                 pole=RIGHT_ELBOW_DOWN, offset=offset)


# 右手で STOP を叩く一連の姿勢(構え → 振りかぶり → 叩く → 跳ね返り)
STOP_POSES: dict[str, Pose] = {
    "stop_raise": Pose(combine(STOOP, LEFT_ARM_DOWN, RIGHT_ARM_RAISED)),
    "stop_windup": Pose(WINDUP_STOP, _reach(-WINDUP_HEIGHT, WINDUP_HAND_PITCH, (0.0, WINDUP_TOWARD_BODY, 0.0))),
    "stop_strike": Pose(STRIKE_STOP, _reach(PRESS_DEPTH, STRIKE_HAND_PITCH)),
    "stop_rebound": Pose(STRIKE_STOP, _reach(-REBOUND_HEIGHT, STRIKE_HAND_PITCH)),
}

# 左手で GO を叩く姿勢は、STOP の左右反転
GO_POSES: dict[str, Pose] = {
    name.replace("stop_", "go_"): mirror_pose(pose, target="ButtonGoPoint") for name, pose in STOP_POSES.items()
}

# ----------------------------------------------------------------------
# リザルトの反応(表情は character_defs.py の GANDHI_EXPRESSIONS。組み合わせは CLIPS の expression)
# ----------------------------------------------------------------------
# 立ち位置は操作卓の後ろのまま(リザルトのカメラは卓越しに映す)。卓の天板は約 0.94m、手前の縁は体の中心から約 0.46m 前。
# 肩は 1.09m の高さで腕は 0.58m しかない(頭の大きいデフォルメ)ので、手は胸の前の狭い範囲に置く。
# HandAt の位置は T ポーズの足元からの位置で、胸の動きに追従する。肩の関節は (±0.336, 0, 1.093)

# 腰に拳を当てる(左手。右は mirror_hand)。肘は外・やや後ろへ張る
LEFT_HAND_ON_HIP = HandAt(side="Left", wrist=(0.33, 0.02, 0.74), hand_dir=(-0.35, -0.25, -0.90),
                          palm=(-1.0, 0.0, 0.0), pole=(1.0, 0.5, 0.0))
RIGHT_HAND_ON_HIP = mirror_hand(LEFT_HAND_ON_HIP)

# 胸を張って反り、あごを上げる
CHEST_OUT = {
    "Spine": (-4.0, 0.0, 0.0),
    "Chest": (-6.0, 0.0, 0.0),
    "Neck": (-3.0, 0.0, 0.0),
    "Head": (-8.0, 0.0, 0.0),
    "LeftShoulder": (0.0, 0.0, 4.0),
    "RightShoulder": (0.0, 0.0, -4.0),
}

# --- 誇らしい: 胸を張って両手を腰に ---
PROUD = Pose(CHEST_OUT, hands=(LEFT_HAND_ON_HIP, RIGHT_HAND_ON_HIP))
PROUD_INHALE = Pose(combine(CHEST_OUT, INHALE, {"Head": (-3.0, 0.0, 0.0)}), hands=PROUD.hands)

# --- やれやれ: 肩をすくめて両手のひらを上に向け、首をかしげる ---
# 手は天板より十分高く・体の外へ開く(高さ 0.86m・0.96m では手が天板の陰に入り、すくめた動きが伝わらなかった)
LEFT_PALM_UP = HandAt(side="Left", wrist=(0.46, -0.24, 1.03), hand_dir=(0.45, -0.85, 0.15),
                      palm=(0.0, 0.0, 1.0), pole=(0.3, 0.6, -1.0))
SHRUG_BODY = {
    "Spine": (2.0, 0.0, 0.0),
    "Neck": (2.0, 0.0, 0.0),
    "LeftShoulder": (0.0, -14.0, 0.0),
    "RightShoulder": (0.0, 14.0, 0.0),
}
SHRUG_HANDS = (LEFT_PALM_UP, mirror_hand(LEFT_PALM_UP))
# 首を左右へ振る(かしげたまま、あきれて振る)
SHRUG_SHAKE = 10.0
SHRUG_TILT = 8.0
SHRUG_LEFT = Pose(combine(SHRUG_BODY, {"Head": (0.0, SHRUG_TILT, SHRUG_SHAKE)}), hands=SHRUG_HANDS)
SHRUG_RIGHT = Pose(combine(SHRUG_BODY, {"Head": (0.0, SHRUG_TILT, -SHRUG_SHAKE)}), hands=SHRUG_HANDS)
SHRUG = Pose(combine(SHRUG_BODY, {"Head": (0.0, SHRUG_TILT, 0.0)}), hands=SHRUG_HANDS)

# --- 落ち込み: 背を丸めて首を垂れ、腕をだらりと下げる ---
# 胸が前へ倒れるぶん、腕が前へ振られるので、上腕を後ろ(+x)へ戻して真下へ垂らす。
# 首は垂らしすぎない(頭を 14 度・首を 10 度倒すと、リザルトのカメラから顔が見えず表情が伝わらなかった)
SLUMP = {
    "Spine": (6.0, 0.0, 0.0),
    "Chest": (6.0, 0.0, 0.0),
    "Neck": (4.0, 0.0, 0.0),
    "Head": (0.0, 0.0, 0.0),
    "LeftShoulder": (0.0, 4.0, -8.0),
    "RightShoulder": (0.0, -4.0, 8.0),
    "LeftUpperArm": (12.0, 78.0, 0.0),
    "LeftLowerArm": (0.0, 0.0, -10.0),
    "RightUpperArm": (12.0, -78.0, 0.0),
    "RightLowerArm": (0.0, 0.0, 10.0),
}
# ため息: 一度息を吸って肩を上げ、吐いてさらに沈む
SIGH_IN = {"Chest": (-4.0, 0.0, 0.0), "Head": (-4.0, 0.0, 0.0),
           "LeftShoulder": (0.0, -4.0, 0.0), "RightShoulder": (0.0, 4.0, 0.0)}
SIGH_OUT = {"Spine": (2.0, 0.0, 0.0), "Head": (3.0, 0.0, 0.0),
            "LeftShoulder": (0.0, 2.0, 0.0), "RightShoulder": (0.0, -2.0, 0.0)}

# --- 高笑い: のけぞって、左手で腹を押さえ、右の拳を腰に ---
LEAN_BACK = {
    "Spine": (-5.0, 0.0, 0.0),
    "Chest": (-8.0, 0.0, 0.0),
    "Neck": (-6.0, 0.0, 0.0),
    "Head": (-14.0, 0.0, 0.0),
}
LEFT_HAND_ON_BELLY = HandAt(side="Left", wrist=(0.20, -0.26, 0.84), hand_dir=(-0.95, -0.10, -0.20),
                            palm=(0.0, 1.0, 0.0), pole=(1.0, 0.0, -0.3))
LAUGH_HANDS = (LEFT_HAND_ON_BELLY, RIGHT_HAND_ON_HIP)
# 笑いに合わせて肩と胸を弾ませる差分
LAUGH_BOUNCE = {"Chest": (3.0, 0.0, 0.0), "Head": (4.0, 0.0, 0.0),
                "LeftShoulder": (0.0, -4.0, 0.0), "RightShoulder": (0.0, 4.0, 0.0)}

# --- キリッとサムズアップ: 右の拳を胸の前に出して親指を立て、左手は腰に ---
# 手のひらを内(+X)へ向けて手を前へ出すと、親指(手の手前側)が上を向く。親指は素立ちで 35 度開いているので、
# さらに 55 度開いて手と直角にする
# 拳は天板より十分高く、胸の高さに出す(1.03m では拳がボタンの陰に半分入った)
RIGHT_THUMB_UP = HandAt(side="Right", wrist=(-0.32, -0.36, 1.12), hand_dir=(0.10, -1.0, 0.15),
                        palm=(1.0, 0.0, 0.0), pole=(-1.0, 0.3, -0.8))
THUMB_RAISE = {"RightPollex": (0.0, 0.0, 55.0)}
KIRI_BODY = {
    "Spine": (-2.0, 0.0, 4.0),
    "Chest": (-2.0, 0.0, 4.0),   # リザルトのカメラ(キャラクターの左前)へ少し胸を向ける
    "Head": (3.0, -3.0, 0.0),    # あごを少し引いて、わずかに首をかしげる
}
THUMBS_UP = Pose(combine(KIRI_BODY, THUMB_RAISE), hands=(LEFT_HAND_ON_HIP, RIGHT_THUMB_UP))
# 振りかぶり: 拳を体へ引き寄せて構える(まだ親指は立てない)
THUMBS_UP_WINDUP = Pose(combine(KIRI_BODY, {"Chest": (0.0, 0.0, -6.0)}), hands=(
    LEFT_HAND_ON_HIP,
    HandAt(side="Right", wrist=(-0.30, -0.20, 0.95), hand_dir=(0.30, -0.80, 0.50), palm=(1.0, 0.0, 0.0),
           pole=(-1.0, 0.3, -0.8)),
))
# 突き出しすぎてから戻る(勢いを見せる)
THUMBS_UP_OVER = Pose(combine(KIRI_BODY, THUMB_RAISE, {"Chest": (0.0, 0.0, 3.0)}), hands=(
    LEFT_HAND_ON_HIP,
    HandAt(side="Right", wrist=(-0.31, -0.40, 1.15), hand_dir=(0.10, -1.0, 0.15), palm=(1.0, 0.0, 0.0),
           pole=(-1.0, 0.3, -0.8)),
))

# --- 合掌お辞儀: 胸の前で手を合わせ、軽く頭を下げる ---
# 手の厚みの半分(約 5cm)だけ中心から離すと、手のひらが合わさる
LEFT_GASSHO = HandAt(side="Left", wrist=(0.05, -0.27, 1.00), hand_dir=(-0.10, -0.45, 0.89),
                     palm=(-1.0, 0.0, 0.0), pole=(1.0, 0.3, -1.0))
GASSHO_HANDS = (LEFT_GASSHO, mirror_hand(LEFT_GASSHO))
GASSHO_STAND = Pose(STOOP, hands=GASSHO_HANDS)
BOW = Pose({
    "Spine": (12.0, 0.0, 0.0),
    "Chest": (6.0, 0.0, 0.0),
    "Neck": (6.0, 0.0, 0.0),
    "Head": (10.0, 0.0, 0.0),
}, hands=GASSHO_HANDS)

# --- 拍手: 胸の前で両手を打ち合わせる ---
LEFT_CLAP_OPEN = HandAt(side="Left", wrist=(0.17, -0.30, 1.00), hand_dir=(-0.30, -0.85, 0.45),
                        palm=(-1.0, 0.0, 0.0), pole=(1.0, 0.3, -1.0))
LEFT_CLAP_SHUT = HandAt(side="Left", wrist=(0.055, -0.31, 1.00), hand_dir=(-0.05, -0.85, 0.50),
                        palm=(-1.0, 0.0, 0.0), pole=(1.0, 0.3, -1.0))
CLAP_BODY = combine(STOOP, {"Head": (-4.0, 0.0, 0.0)})
CLAP_OPEN = Pose(CLAP_BODY, hands=(LEFT_CLAP_OPEN, mirror_hand(LEFT_CLAP_OPEN)))
CLAP_SHUT = Pose(combine(CLAP_BODY, {"Chest": (2.0, 0.0, 0.0)}), hands=(LEFT_CLAP_SHUT, mirror_hand(LEFT_CLAP_SHUT)))

# --- 万歳: 両手を上げる。下ろして、また上げる ---
BANZAI_BODY = {"Chest": (-6.0, 0.0, 0.0), "Neck": (-4.0, 0.0, 0.0), "Head": (-8.0, 0.0, 0.0)}
LEFT_BANZAI_UP = {"LeftUpperArm": (-10.0, -62.0, 0.0), "LeftLowerArm": (0.0, 0.0, -10.0)}
LEFT_BANZAI_DOWN = {"LeftUpperArm": (-20.0, 25.0, 0.0), "LeftLowerArm": (0.0, 0.0, -60.0)}
BANZAI_UP = Pose(combine(BANZAI_BODY, LEFT_BANZAI_UP, mirror_pose(Pose(LEFT_BANZAI_UP)).bones))
BANZAI_DOWN = Pose(combine(STOOP, LEFT_BANZAI_DOWN, mirror_pose(Pose(LEFT_BANZAI_DOWN)).bones))

# --- 驚き: のけぞって肩をすくめ、両手を胸の前に上げて手のひらを前へ向ける ---
FLINCH = {
    "Spine": (-4.0, 0.0, 0.0),
    "Chest": (-8.0, 0.0, 0.0),
    "Neck": (-4.0, 0.0, 0.0),
    "Head": (-6.0, 0.0, 0.0),
    "LeftShoulder": (0.0, -10.0, 0.0),
    "RightShoulder": (0.0, 10.0, 0.0),
}
LEFT_HAND_UP = HandAt(side="Left", wrist=(0.30, -0.26, 1.05), hand_dir=(0.15, -0.25, 0.95),
                      palm=(0.0, -1.0, 0.0), pole=(1.0, 0.4, -1.0))
SURPRISED_HANDS = (LEFT_HAND_UP, mirror_hand(LEFT_HAND_UP))
SURPRISED = Pose(FLINCH, hands=SURPRISED_HANDS)
# 跳ねるようにのけぞりすぎてから戻る
SURPRISED_OVER = Pose(combine(FLINCH, {"Chest": (-4.0, 0.0, 0.0), "Head": (-4.0, 0.0, 0.0)}), hands=SURPRISED_HANDS)
# 小刻みに震える差分
TREMBLE = {"Chest": (0.0, 1.2, 0.0), "Head": (0.0, -1.5, 0.0)}

RESULT_POSES: dict[str, Pose] = {
    "proud": PROUD,
    "proud_inhale": PROUD_INHALE,
    "shrug": SHRUG,
    "shrug_left": SHRUG_LEFT,
    "shrug_right": SHRUG_RIGHT,
    "slump": Pose(SLUMP),
    "slump_sigh_in": Pose(combine(SLUMP, SIGH_IN)),
    "slump_sigh_out": Pose(combine(SLUMP, SIGH_OUT)),
    "laugh": Pose(LEAN_BACK, hands=LAUGH_HANDS),
    "laugh_bounce": Pose(combine(LEAN_BACK, LAUGH_BOUNCE), hands=LAUGH_HANDS),
    "thumbs_up_windup": THUMBS_UP_WINDUP,
    "thumbs_up_over": THUMBS_UP_OVER,
    "thumbs_up": THUMBS_UP,
    "thumbs_up_inhale": Pose(combine(KIRI_BODY, THUMB_RAISE, INHALE), hands=THUMBS_UP.hands),
    "gassho": GASSHO_STAND,
    "gassho_inhale": Pose(combine(STOOP, INHALE), hands=GASSHO_HANDS),
    "bow": BOW,
    "clap_open": CLAP_OPEN,
    "clap_shut": CLAP_SHUT,
    "banzai_up": BANZAI_UP,
    "banzai_down": BANZAI_DOWN,
    "surprised_over": SURPRISED_OVER,
    "surprised": SURPRISED,
    "surprised_tremble_left": Pose(combine(FLINCH, TREMBLE), hands=SURPRISED_HANDS),
    "surprised_tremble_right": Pose(combine(FLINCH, {k: (x, -y, -z) for k, (x, y, z) in TREMBLE.items()}),
                                    hands=SURPRISED_HANDS),
}

POSES: dict[str, Pose] = {
    "idle": Pose(IDLE),
    "idle_inhale_left": Pose(combine(IDLE, INHALE, SWAY_LEFT)),
    "idle_inhale_right": Pose(combine(IDLE, INHALE, SWAY_RIGHT)),
    **STOP_POSES,
    **GO_POSES,
    **RESULT_POSES,
}

# ----------------------------------------------------------------------
# クリップ(30fps)
# ----------------------------------------------------------------------


def _press_clip(prefix: str) -> Clip:
    """待機 → 構え → 振りかぶり → 加速して叩く → 少し押さえる → 跳ね返る → 構え → 待機(約 1.5 秒)."""
    return Clip(
        keys=(
            (0, "idle"),
            (8, f"{prefix}_raise"),
            (15, f"{prefix}_windup", EASE_IN),  # 振り下ろしはだんだん速く、叩いた瞬間がいちばん速い
            (19, f"{prefix}_strike"),
            (22, f"{prefix}_strike", EASE_OUT),  # 跳ね返りは速く離れて、だんだん遅く
            (27, f"{prefix}_rebound"),
            (33, f"{prefix}_raise"),
            (46, "idle"),
        ),
        preview=(15, 19, 27),
    )


CLIPS: dict[str, Clip] = {
    # 8 秒で、吸う(左へ揺れる)→ 吐く → 吸う(右へ揺れる)→ 吐く
    "Idle": Clip(
        keys=((0, "idle"), (60, "idle_inhale_left"), (120, "idle"), (180, "idle_inhale_right"), (240, "idle")),
        loop=True,
        preview=(0, 60),
    ),
    "PressGo": _press_clip("go"),
    "PressStop": _press_clip("stop"),
}

# --- リザルトの反応 ---
# 1つの反応 = 登場の動き(<名前>。待機から始まり、決めの姿勢で終わる)と、繰り返しの動き(<名前>Loop。決めの姿勢で始まり、同じ姿勢で終わる)。
# Unity では <名前> の再生が終わったら <名前>Loop へ移す。表情(expression)は Gandhi_Motions.json に書き出され、
# Unity の FaceExpression がクリップの状態に入ったときにそれを読んで切り替える(組み合わせはここだけで決める)
RESULT_CLIPS: dict[str, Clip] = {
    "Proud": Clip(keys=((0, "idle"), (18, "proud", EASE_OUT), (24, "proud")), preview=(24,), expression="Proud"),
    "ProudLoop": Clip(keys=((0, "proud"), (45, "proud_inhale"), (90, "proud")), loop=True, preview=(45,),
                      expression="Proud"),
    "Shrug": Clip(keys=((0, "idle"), (16, "shrug", EASE_OUT), (24, "shrug")), preview=(24,), expression="Exasperated"),
    "ShrugLoop": Clip(keys=((0, "shrug"), (15, "shrug_left"), (45, "shrug_right"), (60, "shrug")), loop=True,
                      preview=(15,), expression="Exasperated"),
    "Depressed": Clip(keys=((0, "idle"), (40, "slump")), preview=(40,), expression="Depressed"),
    "DepressedLoop": Clip(keys=((0, "slump"), (40, "slump_sigh_in"), (75, "slump_sigh_out"), (120, "slump")), loop=True,
                          preview=(40, 75), expression="Depressed"),
    "Laugh": Clip(keys=((0, "idle"), (12, "laugh", EASE_OUT), (16, "laugh")), preview=(16,), expression="Laugh"),
    # 「ハッハッ」と 2 回弾む。弾みは速く上がって(EASE_OUT)だんだん戻る
    "LaughLoop": Clip(keys=((0, "laugh", EASE_OUT), (4, "laugh_bounce"), (10, "laugh", EASE_OUT), (14, "laugh_bounce"),
                            (20, "laugh")), loop=True, preview=(4,), expression="Laugh"),
    "ThumbsUp": Clip(keys=((0, "idle"), (10, "thumbs_up_windup", EASE_IN), (15, "thumbs_up_over", EASE_OUT),
                           (22, "thumbs_up")), preview=(10, 22), expression="Kiri"),
    "ThumbsUpLoop": Clip(keys=((0, "thumbs_up"), (30, "thumbs_up_inhale"), (60, "thumbs_up")), loop=True, preview=(30,),
                         expression="Kiri"),
    "Namaste": Clip(keys=((0, "idle"), (15, "gassho"), (28, "bow"), (38, "bow"), (52, "gassho")), preview=(15, 33),
                    expression="Serene"),
    "NamasteLoop": Clip(keys=((0, "gassho"), (45, "gassho_inhale"), (90, "gassho")), loop=True, preview=(45,),
                        expression="Serene"),
    "Clap": Clip(keys=((0, "idle"), (10, "clap_open")), preview=(10,), expression="Joy"),
    # 打ち合わせる瞬間がいちばん速く(EASE_IN)、離れるときは速く離れる(EASE_OUT)。1 回 12 フレーム = 1 秒に 2.5 回
    "ClapLoop": Clip(keys=((0, "clap_open", EASE_IN), (5, "clap_shut"), (6, "clap_shut", EASE_OUT), (12, "clap_open")),
                     loop=True, preview=(5,), expression="Joy"),
    "Banzai": Clip(keys=((0, "idle"), (6, "banzai_down", EASE_IN), (12, "banzai_up", EASE_OUT), (16, "banzai_up")),
                   preview=(16,), expression="Joy"),
    "BanzaiLoop": Clip(keys=((0, "banzai_up"), (12, "banzai_up", EASE_IN), (18, "banzai_down", EASE_IN),
                             (24, "banzai_up", EASE_OUT), (40, "banzai_up")), loop=True, preview=(18,), expression="Joy"),
    "Surprised": Clip(keys=((0, "idle", EASE_OUT), (6, "surprised_over"), (14, "surprised")), preview=(6, 14),
                      expression="Surprised"),
    "SurprisedLoop": Clip(keys=((0, "surprised", LINEAR), (3, "surprised_tremble_left", LINEAR),
                                (6, "surprised_tremble_right", LINEAR), (9, "surprised", LINEAR), (30, "surprised", LINEAR),
                                (33, "surprised_tremble_left", LINEAR), (36, "surprised_tremble_right", LINEAR),
                                (39, "surprised", LINEAR), (60, "surprised")),
                          loop=True, preview=(3,), expression="Surprised"),
}
CLIPS.update(RESULT_CLIPS)
