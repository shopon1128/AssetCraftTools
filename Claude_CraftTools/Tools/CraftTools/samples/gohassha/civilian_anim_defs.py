"""実例: Gohassha の見物客のモーション(頭を抱える・口を覆う・しゃがみ込む 12 クリップ).

見どころ: 腰を下げる姿勢(Pose.hips)と脚の IK・頭の大きさごとに手の位置を分ける(HeadFit)。
出典と手本としての書き出し方は同じフォルダの character_defs.py の冒頭。以下は Gohassha での元の説明。

書き出し(定義ファイルとプレビューの出力先を、ほかのモーションと分けて渡す):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py -- \
        --defs Tools/CraftData/civilian_anim_defs.py --preview Tools/CraftData/preview/anim_civilian
軸・回転の決まりは Tools/CraftTools/character/anim_api.py の docstring を参照。

見物客の待機・手振り・ガッツポーズは宇宙飛行士のモーション(astronaut_anim_defs.py)を流用している。
宇宙飛行士の手の位置はヘルメット(半径 約 0.3m)に合わせてあり、頭に手を添える反応には使えないので、ここで会社員の体に合わせて作る。
一般人4人はボーンの位置が同じなので(character_defs.py の BODY)、Unity の Humanoid のリターゲットで4人とも同じ手の位置になる。
頭の大きさだけは違うので、手を頭に添える位置を2組作る:
- 大人(会社員・観光客・作業員): 髪の左右の半幅 約 0.288m。作業員のヘルメットのつば(z 1.55m より上)より下を持つ
- 子ども(頭の大きい体格 LargeHead): 髪の左右の半幅 約 0.33m。クリップ名の末尾に Kid を付ける
どの見物客にどちらを使わせるかは、Unity の SceneryBuilder の CIVILIANS が決める。

始まりの姿勢は、見物客の待機(宇宙飛行士の Idle)と同じにする(切り替えるときの混ぜ方が小さくて済むように)。
待機のクリップはこのファイルに入れない(Animator の状態の名前が宇宙飛行士の Idle とぶつかるため)。
"""

from dataclasses import dataclass

from anim_api import EASE_IN, EASE_OUT, Clip, HandAt, Pose, combine, mirror_hand
from astronaut_anim_defs import IDLE, INHALE

# モーションを付ける人物(character_defs.py の CHARACTERS のキー)と、書き出す FBX の名前
CHARACTER = "Salaryman"
FBX_NAME = "Civilian_Motions"
FPS = 30

# めり込みを測る相手。見物客は発射場の景色(LaunchSite)のフェンスの外に立つ
ROOM_FBX = "LaunchSite.fbx"

# 見物客の足元の、発射場の原点からの位置(キャラクターの軸 = Blender の軸)。
# フェンスの外の立ち見の真ん中(model_defs.py の watch_x_min・watch_x_max の中央、fence_half + watch_distance)。
# 立ち見は発射台(-Y)の方を向くので、キャラクターの正面(-Y)と向きがそろう。前 1.2m にフェンスがある
STAND = (-0.25, 16.2, 0.0)

# 一人称のプレビュー用のカメラ(anim_build.py が必ず描く)。見物客は一人称で使わないので、目の高さに置くだけ
FIRST_PERSON_CAMERA = {"position": (0.0, -0.30, 1.50), "pitch_down": 12.0, "fov_y": 70.0}

# ----------------------------------------------------------------------
# 手を添える位置(頭の大きさごと)
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class HeadFit:
    """頭の大きさに合わせた、手を添える位置(左手。右手は左右反転)。T ポーズの足元からの位置(m)."""

    suffix: str  # クリップ名の末尾
    grip_wrist: tuple[float, float, float]  # 頭の横を持つ手首
    grip_dir: tuple[float, float, float]  # 頭の横を持つ指先の向き(上・やや後ろ)
    mouth_wrist: tuple[float, float, float]  # 口を覆う手首(あごの前)


# 頭の横を持つ手は、こめかみ〜耳の高さに置く。頭身が低く腕が短い(肩から手首まで 0.577m)ので、頭頂には届かない。
# 手のひらは頭の方(内)へ向け、肘を前・外へ張る。手首を頭の中心より後ろ(+Y)に置き、前腕で顔を隠さない
ADULT = HeadFit(
    suffix="",
    grip_wrist=(0.315, 0.08, 1.40),
    grip_dir=(0.10, 0.35, 1.0),
    mouth_wrist=(0.05, -0.275, 1.25),
)
KID = HeadFit(
    suffix="Kid",
    grip_wrist=(0.355, 0.08, 1.45),
    grip_dir=(0.10, 0.35, 1.0),
    mouth_wrist=(0.05, -0.300, 1.26),
)
# 頭の大きさの版。足すときはここに足し、Unity の SceneryBuilder の CIVILIANS で人物に割り当てる
HEAD_FITS = (ADULT, KID)

# 頭の横を持つ手の、手のひらの向き(内・やや下)と肘を張る向き(外・前・やや下)
GRIP_PALM = (-1.0, 0.0, 0.10)
GRIP_POLE = (1.0, -0.8, -0.3)
# 口を覆う手の、指先の向き(上・やや内)・手のひらの向き(後ろ = 顔の方)・肘を張る向き(外・下)
MOUTH_DIR = (-0.30, 0.05, 1.0)
MOUTH_PALM = (0.0, 1.0, -0.05)
MOUTH_POLE = (1.0, -0.2, -1.0)


def _hands(a_wrist: tuple[float, float, float], a_dir: tuple[float, float, float],
           a_palm: tuple[float, float, float], a_pole: tuple[float, float, float]) -> tuple[HandAt, HandAt]:
    """左手を置き、右手を左右反転して両手にする."""
    left = HandAt(side="Left", wrist=a_wrist, hand_dir=a_dir, palm=a_palm, pole=a_pole)
    return left, mirror_hand(left)


# ----------------------------------------------------------------------
# 姿勢(体)
# ----------------------------------------------------------------------

# 爆発を見た瞬間にびくっとする: 肩をすくめて上体を少し反らし、顔を上げる。腕は待機のまま少し開く
FLINCH = combine(IDLE, {
    "Spine": (-4.0, 0.0, 0.0),
    "Chest": (-3.0, 0.0, 0.0),
    "Head": (-5.0, 0.0, 0.0),
    "LeftShoulder": (0.0, -6.0, 0.0),
    "RightShoulder": (0.0, 6.0, 0.0),
    "LeftUpperArm": (-8.0, -10.0, 0.0),
    "RightUpperArm": (-8.0, 10.0, 0.0),
})

# 頭を抱える: 少し前かがみで首をすくめる。手は胸に追従するので、頭は胸に対して大きく回さない(手が頭から離れる)
GRIEF = {
    "Spine": (6.0, 0.0, 0.0),
    "Chest": (4.0, 0.0, 0.0),
    "Head": (4.0, 0.0, 0.0),
    "LeftShoulder": (0.0, -4.0, 0.0),
    "RightShoulder": (0.0, 4.0, 0.0),
}
# 嘆いて上体を左右にひねる量(度)。胸のひねりは手と頭を一緒に回すので、手が頭からずれない
GRIEF_TWIST = 9.0

# 口を覆ってのけぞる: 上体を反らして一歩引いたように見せる
RECOIL = {
    "Spine": (-7.0, 0.0, 0.0),
    "Chest": (-5.0, 0.0, 0.0),
    "LeftShoulder": (0.0, -3.0, 0.0),
    "RightShoulder": (0.0, 3.0, 0.0),
}
# 震え(のけぞったまま小刻みに揺れる)の、胸の前後と左右の傾き(度)
TREMBLE = 1.5

# しゃがみ込む: 腰を下げて後ろへ引き、背を丸めて頭を抱える(脚は IK で解き、足は地面に残る)。
# 腰を 0.22m 下げる(膝の曲げ 123 度)と、膝の肌がズボンを突き抜けて見えた。下げ幅を抑え、そのぶん背を丸める
CROUCH_HIPS = (0.0, 0.05, -0.18)
CROUCH = {
    "Spine": (26.0, 0.0, 0.0),
    "Chest": (14.0, 0.0, 0.0),
    "Head": (6.0, 0.0, 0.0),
    "LeftShoulder": (0.0, -4.0, 0.0),
    "RightShoulder": (0.0, 4.0, 0.0),
}
# しゃがむ途中の姿勢を置く、腰の下げ幅の割合(CROUCH_HIPS に対する)。キーの間は回転の補間なので、
# 伸びた脚は少し下げるだけで膝を大きく曲げる(下げ幅と膝の角度が比例しない)ぶん、足が浮き沈みする。
# 下げ始めほど細かく刻んで、足の動きを anim_build の検査の許容(10mm)に収める
CROUCH_STEPS = (0.08, 0.25, 0.5, 0.75)
# しゃがんだまま、背を丸めて小さく前後に揺れる量(度)と、腰の上下(m)
ROCK = 4.0
ROCK_HIPS = 0.015


def _twist(a_side: float) -> dict:
    """a_side = +1 で左へ、-1 で右へ上体をひねる(腰と胸で分ける)."""
    return {"Spine": (0.0, 0.0, GRIEF_TWIST * 0.5 * a_side), "Chest": (0.0, 0.0, GRIEF_TWIST * 0.5 * a_side)}


def _add(a_base: tuple[float, float, float], a_delta: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a_base[0] + a_delta[0], a_base[1] + a_delta[1], a_base[2] + a_delta[2])


def _scale(a_vec: tuple[float, float, float], a_k: float) -> tuple[float, float, float]:
    return (a_vec[0] * a_k, a_vec[1] * a_k, a_vec[2] * a_k)


def _blend(a_from: dict, a_to: dict, a_t: float) -> dict:
    """2つの姿勢の回転を、ボーンごとに a_t の割合で混ぜる(しゃがむ途中の上体)."""
    return {bone: tuple(f + (t - f) * a_t for f, t in zip(a_from.get(bone, (0.0, 0.0, 0.0)), a_to.get(bone, (0.0, 0.0, 0.0))))
            for bone in set(a_from) | set(a_to)}


def _crouch_step(a_index: int) -> str:
    return f"crouch_step{a_index}"


def _reaction_poses(a_fit: HeadFit) -> dict[str, Pose]:
    """頭の大きさ a_fit に合わせた、3つの反応の姿勢(名前の末尾に a_fit.suffix を付ける)."""
    grip = _hands(a_fit.grip_wrist, a_fit.grip_dir, GRIP_PALM, GRIP_POLE)
    mouth = _hands(a_fit.mouth_wrist, MOUTH_DIR, MOUTH_PALM, MOUTH_POLE)
    s = a_fit.suffix
    rock_hips = _add(CROUCH_HIPS, (0.0, 0.0, -ROCK_HIPS))
    steps = {f"{_crouch_step(i)}{s}": Pose(_blend(GRIEF, CROUCH, t), hands=grip, hips=_scale(CROUCH_HIPS, t))
             for i, t in enumerate(CROUCH_STEPS)}
    return {
        **steps,
        # ① 頭を抱える
        f"grief{s}": Pose(GRIEF, hands=grip),
        f"grief_left{s}": Pose(combine(GRIEF, _twist(1.0)), hands=grip),
        f"grief_right{s}": Pose(combine(GRIEF, _twist(-1.0)), hands=grip),
        # ② 口を覆ってのけぞる
        f"recoil{s}": Pose(RECOIL, hands=mouth),
        f"recoil_shake_a{s}": Pose(combine(RECOIL, INHALE, {"Chest": (TREMBLE, TREMBLE, 0.0)}), hands=mouth),
        f"recoil_shake_b{s}": Pose(combine(RECOIL, {"Chest": (-TREMBLE, -TREMBLE, 0.0)}), hands=mouth),
        # ③ 頭を抱えてしゃがみ込む
        f"crouch{s}":Pose(CROUCH, hands=grip, hips=CROUCH_HIPS),
        f"crouch_rock{s}": Pose(combine(CROUCH, {"Spine": (ROCK, 0.0, 0.0)}), hands=grip, hips=rock_hips),
    }


POSES: dict[str, Pose] = {
    "idle": Pose(IDLE),
    "flinch": Pose(FLINCH),
    **{name: pose for fit in HEAD_FITS for name, pose in _reaction_poses(fit).items()},
}

# ----------------------------------------------------------------------
# クリップ(30fps)
# ----------------------------------------------------------------------
# 1つの反応 = 登場の動き(<名前>。待機から始まり、決めの姿勢で終わる)と、繰り返しの動き(<名前>Loop)。
# Unity では <名前> の再生が終わったら <名前>Loop へ移す(SceneryBuilder が遷移を張る)。
# どれも爆発を見た瞬間にびくっとしてから(EASE_OUT で素早く)、反応の姿勢へ移る

# しゃがみ込みのフレーム: 途中の姿勢の1つ目・途中の姿勢の間隔・最後の途中の姿勢からしゃがみきるまでに足す間(間隔に加えて)・
# しゃがみきってから止まる長さ
CROUCH_FIRST_STEP = 8
CROUCH_STEP_FRAMES = 3
CROUCH_SETTLE_FRAMES = 2
CROUCH_HOLD_FRAMES = 6
CROUCH_DOWN = CROUCH_FIRST_STEP + CROUCH_STEP_FRAMES * len(CROUCH_STEPS) + CROUCH_SETTLE_FRAMES
CROUCH_END = CROUCH_DOWN + CROUCH_HOLD_FRAMES


def _reaction_clips(a_fit: HeadFit) -> dict[str, Clip]:
    s = a_fit.suffix
    return {
        # ① 頭を抱える → 上体を左右にひねって嘆く(2 秒で1往復)
        f"HeadHold{s}": Clip(keys=((0, "idle"), (4, "flinch", EASE_OUT), (16, f"grief{s}", EASE_OUT), (20, f"grief{s}")),
                             preview=(4, 20)),
        f"HeadHold{s}Loop": Clip(keys=((0, f"grief{s}"), (15, f"grief_left{s}"), (30, f"grief{s}"),
                                       (45, f"grief_right{s}"), (60, f"grief{s}")), loop=True, preview=(15,)),
        # ② 口を覆ってのけぞる → のけぞったまま小刻みに震える(0.4 秒で1回)
        f"CoverMouth{s}": Clip(keys=((0, "idle"), (4, "flinch", EASE_OUT), (14, f"recoil{s}", EASE_OUT),
                                     (20, f"recoil{s}")), preview=(14,)),
        f"CoverMouth{s}Loop": Clip(keys=((0, f"recoil{s}"), (3, f"recoil_shake_a{s}"), (6, f"recoil{s}"),
                                         (9, f"recoil_shake_b{s}"), (12, f"recoil{s}"), (36, f"recoil{s}")),
                                   loop=True, preview=(3,)),
        # ③ 頭を抱えてしゃがみ込む → しゃがんだまま背を丸めて前後に揺れる(1.6 秒で1往復)
        # 手を頭へ上げながら膝を折る。途中の姿勢は CROUCH_STEPS の順に CROUCH_STEP_FRAMES おき
        f"Crouch{s}": Clip(keys=((0, "idle"), (4, "flinch", EASE_OUT),
                                 *((CROUCH_FIRST_STEP + CROUCH_STEP_FRAMES * i, f"{_crouch_step(i)}{s}")
                                   for i in range(len(CROUCH_STEPS))),
                                 (CROUCH_DOWN, f"crouch{s}"), (CROUCH_END, f"crouch{s}")),
                           preview=(14, CROUCH_END)),
        f"Crouch{s}Loop": Clip(keys=((0, f"crouch{s}"), (24, f"crouch_rock{s}"), (48, f"crouch{s}")), loop=True,
                               preview=(24,)),
    }


CLIPS: dict[str, Clip] = {name: clip for fit in HEAD_FITS for name, clip in _reaction_clips(fit).items()}
