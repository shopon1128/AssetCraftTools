"""実例: PandoraJack の4人のプレイヤーのモーション(卓に向かって座った9クリップ)。座る・卓に手を置く・頬杖・椅子に飛び乗る.

出典: PandoraJack の Tools/AssetGen/anim_spec.py(2026-10-18 の最終版。2026-12-02 移植)。
姿勢の値・キーのフレームは元のまま。
変えたのは書き方だけ:
    - 角度は元が X → Y → Z の順なので、euler_xyz で Pose.bones の順(Y → X → Z)に直す(fk())
    - 手は元の WristHand / ElbowHand を WristAt / ElbowAt で書く(元と同じく、手首の位置か肘の位置で置く)
    - 座る姿勢は腰を下げて脚を角度で書く(plant_feet=False)。キーの間は毎フレーム解き直す(solve_every_frame。元の build_anims と同じ)
解き方(IK・手の向きの付け方)は CraftTools のもので、元とは細部が違う。元の FBX との位置の差は craft-character の手順書に書いた。

人物は4人で骨格が同じ(体格は太さだけを変える)なので、1つのモーションを4人で使う。腕の最も太い P1 で作り、
ほかの3人でも卓・椅子・床へのめり込みを測る(CHECK_CHARACTERS)。

書き出し(動作確認。卓と椅子と部屋の FBX を先に書き出す):
    O=<一時フォルダ>
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- \
        --defs Tools/CraftTools/samples/pandorajack/model_defs.py --out $O/models --preview $O/preview
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py -- \
        --defs Tools/CraftTools/samples/pandorajack/anim_defs.py \
        --character-defs Tools/CraftTools/samples/pandorajack/character_defs.py \
        --room-dir $O/models --out $O/models/Characters --preview $O/preview/anim

座標: Z が上 / -Y が正面 / +X がキャラクターの左。人物の原点 = 座ったときの足元 = 椅子の原点。卓は正面(-Y)にある。
"""

from __future__ import annotations

from anim_api import Clip, ElbowAt, Pose, RoomPart, WristAt, euler_xyz

import pandorajack_furniture as furniture

CHARACTER = "P1"  # 腕の最も太い人(Muscular)。卓に手を置く高さは、この人がめり込まない高さにする
CHECK_CHARACTERS = ("P2", "P3", "P4")
FBX_NAME = "Character_Anims"
FPS = 30

# ----------------------------------------------------------------------
# 寸法(元は人物と家具の定義から計算していた。卓・椅子はモデルと共有の pandorajack_furniture.py から読む。
# 素体の寸法は、モーションの定義から人物のツールを読めないので値で書く。人物の BODY を変えたら直す)
# ----------------------------------------------------------------------

# 素体(samples/pandorajack/character_defs.py の BODY は既定値。character/body.py の derive で求めた値)
THIGH_LEN = 0.21237  # 腿の長さ
KNEE_Z = 0.31587  # 立ったときの膝の高さ
HIP_Z = 0.52824  # 立ったときの股の高さ
ARM_T = 0.16858  # 腕の断面の大きさの基準
LIMB_MAX = 1.20  # 腕の最も太い P1(Muscular)の limb(character/body_spec.py の BUILDS)

# 卓と椅子(モデルの model_defs.py と同じ値を、同じフォルダの pandorajack_furniture.py から読む)
TABLE_TOP = furniture.TABLE_HEIGHT  # 卓の上面の高さ
CHAIR_FROM_EDGE = furniture.CHAIR_FROM_EDGE  # 卓の縁から椅子(座った人の足元)まで
SEAT_TOP = furniture.SEAT_TOP  # 座面の高さ
CUSHION = furniture.CUSHION  # 座面のクッションの厚み

# 座ったときの腰のずれ: 腿を水平・脛を垂直にして、足裏が立ち姿勢と同じ場所に残る位置
SIT_HIPS = (0.0, THIGH_LEN, KNEE_Z - HIP_Z)
TABLE_EDGE_Y = -CHAIR_FROM_EDGE  # 卓の縁は正面のこの Y にある

# 手首・肘を卓に置くときの高さ。腕の太さ(半径。腕の断面の比)に、少しの隙間を足す
WRIST_CLEARANCE = 0.012
WRIST_ON_TABLE = TABLE_TOP + ARM_T * 0.5 * LIMB_MAX * 0.74 + WRIST_CLEARANCE
ELBOW_ON_TABLE = TABLE_TOP + ARM_T * 0.5 * LIMB_MAX * 0.94 + WRIST_CLEARANCE

# 腿の上に手を置くときの、膝の高さ(= 座ったときの腿の軸の高さ)からの手首の高さ。腿の半径(約 0.13m)と手首の太さぶん上
LAP_WRIST_HEIGHT = 0.20

# 卓・椅子・部屋(床)。卓の ChairPoint2(卓の中心から +Y 側の席)に座る。椅子の原点が座った人の足元。
# 部屋は TablePoint に卓を置く。
# 座面のクッションは柔らかいので、厚みの 8 割まで沈んでよい(腿の太さが4人で違い、全員がちょうど座面に接する高さは無い)。
# 卓と床の許容は元と同じ 12mm(服の厚みとして見逃せる程度)
ROOM = (
    RoomPart("Table.fbx", stand="ChairPoint2", penetration_tolerance=0.012),
    RoomPart("Chair.fbx", stand=(0.0, 0.0, 0.0), penetration_tolerance=CUSHION * 0.8),
    RoomPart("Room.fbx", place_at=("TablePoint", "Table"), penetration_tolerance=0.012),
)
# 座ると足は床に着いたまま、ふくらはぎは座枠のすぐ前に下りる。低い所も測る(元は全部の点を測っていた)
PENETRATION_IGNORE_BELOW_Z = -1.0

# プレビューの横・斜め・正面の図。最終勝利で椅子の上に立つと頭が 2m を超えるので、中心を上げて広く写す
PREVIEW_TARGET = (0.0, -0.35, 1.2)
PREVIEW_SPAN = 2.6

# ----------------------------------------------------------------------
# 書き方の補助
# ----------------------------------------------------------------------


def fk(bones: dict[str, tuple[float, float, float]]) -> dict[str, tuple[float, float, float]]:
    """元の X → Y → Z の順の角度を、Pose.bones の順に直す."""
    return {name: euler_xyz(*rotation) for name, rotation in bones.items()}


def sym(suffix: str, rotation: tuple[float, float, float]) -> dict[str, tuple[float, float, float]]:
    """左右の同じボーンに、鏡に映した回転を入れる(X はそのまま、Y と Z は符号を反転)."""
    rx, ry, rz = rotation
    return {f"Left{suffix}": (rx, ry, rz), f"Right{suffix}": (rx, -ry, -rz)}


def offset(vec, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> tuple[float, float, float]:
    return (vec[0] + dx, vec[1] + dy, vec[2] + dz)


def hand(wrist, pole, flat: bool = False) -> WristAt:
    """左手を手首の位置で置く(右手は .mirrored() で作る)."""
    return WristAt("Left", wrist, pole, flat)


def _side(pose_: Pose, side: str):
    return next(h for h in pose_.hands if h.side == side)


def pose(base: Pose, hips=None, bones=None, left=None, right=None, both=None) -> Pose:
    """base を元に、指定したところだけ差し替えた姿勢を作る。bones は元の順の角度で書く(fk で直す).

    both は左手の指定で、右手はそれを鏡に映したもの。
    """
    left_hand, right_hand = _side(base, "Left"), _side(base, "Right")
    if both is not None:
        left_hand, right_hand = both, both.mirrored()
    left_hand = left if left is not None else left_hand
    right_hand = right if right is not None else right_hand
    merged = dict(base.bones)
    merged.update(fk(bones or {}))
    return Pose(bones=merged, hands=(left_hand, right_hand), hips=base.hips if hips is None else hips, plant_feet=False)


# ----------------------------------------------------------------------
# 基本の姿勢
# ----------------------------------------------------------------------

# 肘の向き。外側やや後ろ・やや下(座って卓に手を置くときの自然な向き)
POLE_OUT = (1.0, 0.5, -0.6)
POLE_DOWN = (0.4, 0.2, -1.0)  # 肘を下に落とす(頬杖・膝に手を置く)
POLE_UP_OUT = (1.0, 0.2, -0.3)  # 腕を上げるとき

LEGS_SIT = {**sym("UpperLeg", (-90.0, 0.0, 0.0)), **sym("LowerLeg", (90.0, 0.0, 0.0))}
LEGS_STAND = {**sym("UpperLeg", (0.0, 0.0, 0.0)), **sym("LowerLeg", (0.0, 0.0, 0.0))}

# 卓に腕を置く姿勢(左手。右は鏡)。肘を卓に乗せ、前腕を平らに前へ(やや内向きに)伸ばす。
# 手首だけを卓に置くと IK が肘を卓の縁より下に落とし、前腕が縁の角を横切ってめり込む
REST_ELBOW_X = 0.30
REST_FORE = (-0.35, -1.0, 0.0)
REST_ARM = ElbowAt("Left", REST_ELBOW_X, ELBOW_ON_TABLE, REST_FORE, flat=True)

# 卓に置いた手首のおよその位置(手を卓から動かす姿勢の基準。肩の位置で多少ずれる)
REST_WRIST = (0.20, TABLE_EDGE_Y - 0.30, ELBOW_ON_TABLE)

SIT = Pose(
    bones=fk({**LEGS_SIT, "Spine": (5.0, 0.0, 0.0), "Chest": (3.0, 0.0, 0.0),
              "Neck": (0.0, 0.0, 0.0), "Head": (2.0, 0.0, 0.0)}),
    hands=(REST_ARM, REST_ARM.mirrored()),
    hips=SIT_HIPS,
    plant_feet=False,
)

# 息を吸ったところ。胸を少し起こし、頭をわずかに傾ける
SIT_BREATH_IN = pose(SIT, bones={"Spine": (4.0, 0.0, 0.0), "Chest": (1.0, 0.0, 0.0), "Head": (0.0, 2.0, 0.0)})
SIT_BREATH_OUT = pose(SIT, bones={"Spine": (6.0, 0.0, 0.0), "Chest": (4.5, 0.0, 0.0), "Head": (3.0, -1.5, 2.0)})

# 右手の手首の位置(右は -X 側)
R_REST = (-REST_WRIST[0], REST_WRIST[1], REST_WRIST[2])
# 手を卓から浮かせて動かすときの肘の向き。外へ張り、少し上げる(下げると肘が卓に入る)
POLE_REACH = (-1.0, 0.3, 0.15)
POLE_REACH_L = (-POLE_REACH[0], POLE_REACH[1], POLE_REACH[2])


def right_hand(wrist, pole, flat: bool = False) -> WristAt:
    return WristAt("Right", wrist, pole, flat)


# 考え中: 右の肘を卓につき、前腕を立てて頬杖をつく。頭は手の方へ傾ける
THINK = pose(SIT, bones={"Spine": (8.0, 0.0, -4.0), "Chest": (4.0, 0.0, 0.0), "Head": (2.0, -9.0, -6.0)},
             right=ElbowAt("Right", -0.16, ELBOW_ON_TABLE, (0.30, -0.10, 1.0)))
THINK_SWAY = pose(THINK, bones={"Head": (4.0, -6.0, -10.0), "Spine": (8.0, 0.0, -2.0)})

# ヒット: 右手を前へ出し、指先で卓を2回叩く
HIT_RAISE = pose(SIT, bones={"Spine": (9.0, 0.0, -3.0), "Head": (8.0, 0.0, -6.0)},
                 right=right_hand(offset(R_REST, 0.02, 0.10, 0.08), POLE_REACH, flat=True))
HIT_TAP = pose(HIT_RAISE, right=right_hand(offset(R_REST, 0.02, 0.10, WRIST_ON_TABLE - REST_WRIST[2]), POLE_REACH, flat=True))

# スタンド: 手のひらを下にして、右手を横へ払う。首を横に振る
STAND_START = pose(SIT, bones={"Head": (2.0, 0.0, 6.0)},
                   right=right_hand(offset(R_REST, 0.08, 0.12, 0.06), POLE_REACH, flat=True))
STAND_SWEEP = pose(SIT, bones={"Head": (2.0, 0.0, -10.0), "Spine": (5.0, 0.0, -4.0)},
                   right=right_hand(offset(R_REST, -0.14, 0.14, 0.06), POLE_REACH, flat=True))

# 勝利: 右の拳を突き上げて、引き下ろす(ガッツポーズ)
WIN_UP = pose(SIT, bones={"Spine": (-3.0, 0.0, 3.0), "Chest": (-2.0, 0.0, 0.0), "Head": (-10.0, 0.0, -4.0)},
              right=right_hand((-0.30, 0.10, 1.32), (-1.0, 0.2, -0.3)))
WIN_PUMP = pose(SIT, bones={"Spine": (8.0, 0.0, -4.0), "Chest": (4.0, 0.0, 0.0), "Head": (0.0, 0.0, -6.0)},
                right=right_hand((-0.26, -0.04, 1.04), (-1.0, 0.3, -0.6)))

# 敗北: うなだれ、肩を落とし、両手を膝(腿の上)に置く。
# 卓から膝へ手を直接動かすと、途中で前腕が卓の縁を突き抜ける。いったん手を持ち上げて手前へ引く。
# 背骨と胸を深く曲げると頭が前下へ大きく動き(前へ約25cm)、頭の位置にある本人の手番用カメラに自分の頭が映り込んだ。
# 背骨と胸の曲げは浅くし、落ち込みは頭のうなずきと肩の落ちで見せる
LOSE_LIFT = pose(SIT, bones={"Spine": (3.0, 0.0, 0.0), "Chest": (2.0, 0.0, 0.0), "Head": (12.0, 0.0, 0.0)},
                 both=hand((0.26, TABLE_EDGE_Y + 0.08, TABLE_TOP + 0.20), (1.0, 0.4, -0.2)))
LOSE = pose(SIT, bones={"Spine": (5.0, 0.0, 0.0), "Chest": (3.0, 0.0, 0.0), "Neck": (8.0, 0.0, 0.0),
                        "Head": (26.0, 0.0, 0.0), **sym("Shoulder", (0.0, 10.0, 0.0))},
            # 手首より先に手(約 0.09m)が前へ伸びるので、手首は腿の付け根寄りに置く。前に置くと、下ろす途中で手の先が卓の縁をかすめる
            both=hand((0.17, 0.10, KNEE_Z + LAP_WRIST_HEIGHT), POLE_DOWN))

# 被ダメージ: のけぞって手が卓から浮き、前へ戻る
DAMAGE_HIT = pose(SIT, bones={"Spine": (-9.0, 0.0, 0.0), "Chest": (-7.0, 0.0, 0.0), "Head": (-16.0, 0.0, 4.0)},
                  both=hand(offset(REST_WRIST, 0.03, 0.08, 0.08), POLE_REACH_L, flat=True))
DAMAGE_RECOVER = pose(SIT, bones={"Spine": (9.0, 0.0, 0.0), "Head": (8.0, 0.0, 0.0)})

# 死亡: のけぞったあと、卓に突っ伏す(顔を横に向け、両腕を卓に投げ出す)
DEATH_DOWN = pose(SIT, bones={"Spine": (26.0, 0.0, 0.0), "Chest": (18.0, 0.0, 0.0), "Neck": (6.0, 0.0, 0.0),
                              "Head": (6.0, 0.0, 28.0)},
                  both=hand((0.30, TABLE_EDGE_Y - 0.38, WRIST_ON_TABLE), POLE_REACH_L, flat=True))

# 最終勝利: 椅子の上に飛び乗り、両手を上げて振る(その場で立つと、腹が卓の縁にめり込む。椅子と卓の間に立つ隙間が無い)。
# 卓に手をついて体を少し浮かせる。腰を下げると足が床に沈み、浮かせずに次の腿を傾ける動きへ移ると腿の裏が座枠に当たる
VICTORY_CROUCH = pose(SIT, hips=offset(SIT_HIPS, 0.0, -0.02, 0.03),
                      bones={"Spine": (22.0, 0.0, 0.0), "Chest": (6.0, 0.0, 0.0), "Head": (-6.0, 0.0, 0.0)},
                      both=hand(offset(REST_WRIST, 0.0, 0.08, WRIST_ON_TABLE - REST_WRIST[2]), POLE_REACH_L, flat=True))

# 腰を上げる。足と膝の間合いが狭く、順番を守らないとどこかに当たる:
#   - 膝は卓の縁の下に入っている → 腿が水平のまま上げすぎると、膝が縁を下から突き上げる
#   - 足のすぐ後ろは座枠 → 腿を下へ傾けると膝ごと足が後ろへ動き、ふくらはぎが座枠に入る
# そこで、まず腿を水平のまま、膝が縁に届かない高さまで腰を上げる(足は床から浮く)。
# 手は卓から真上へ離す(卓の上から頭上へ直接動かすと、手が後ろへ引かれながら縁をかすめる)
VICTORY_PUSH = pose(VICTORY_CROUCH, hips=offset(SIT_HIPS, 0.0, -0.02, 0.12), bones={"Spine": (16.0, 0.0, 0.0)},
                    both=hand(offset(REST_WRIST, 0.04, 0.12, 0.30), POLE_REACH_L))

# 次に、腿を下へ傾けながら腰を後ろへ引き、膝を卓の縁より手前に出す(足は座枠より上へ上がる)。引きすぎると背中が背もたれに当たる
LEGS_HANG = {**sym("UpperLeg", (-60.0, 0.0, 0.0)), **sym("LowerLeg", (60.0, 0.0, 0.0))}
VICTORY_BACK = pose(VICTORY_PUSH, hips=offset(SIT_HIPS, 0.0, 0.05, 0.34),
                    bones={**LEGS_HANG, "Spine": (8.0, 0.0, 0.0), "Head": (-6.0, 0.0, 0.0)},
                    both=hand((0.34, 0.12, 1.25), POLE_UP_OUT))

STAND_ON_SEAT = (0.0, 0.24, SEAT_TOP)  # 座面の上に立ったときの腰のずれ
VICTORY_JUMP = pose(SIT, hips=offset(STAND_ON_SEAT, 0.0, 0.0, 0.20),
                    bones={**sym("UpperLeg", (-45.0, 0.0, 0.0)), **sym("LowerLeg", (90.0, 0.0, 0.0)),
                           "Spine": (6.0, 0.0, 0.0), "Chest": (0.0, 0.0, 0.0), "Head": (-8.0, 0.0, 0.0)},
                    both=hand((0.36, 0.14, 1.55), POLE_UP_OUT))

# 膝を曲げて着地の衝撃を受ける。腰を下げる量は、膝を曲げて脚が縮む量(この角度で約 2.5cm)まで。それより下げると足が座面に沈む
VICTORY_LAND = pose(VICTORY_JUMP, hips=offset(STAND_ON_SEAT, 0.0, 0.0, -0.012),
                    bones={**sym("UpperLeg", (-22.0, 0.0, 0.0)), **sym("LowerLeg", (40.0, 0.0, 0.0)),
                           **sym("Foot", (-18.0, 0.0, 0.0)), "Spine": (6.0, 0.0, 0.0)})
VICTORY_UP = pose(VICTORY_JUMP, hips=STAND_ON_SEAT,
                  bones={**LEGS_STAND, **sym("Foot", (0.0, 0.0, 0.0)), "Spine": (-4.0, 0.0, 0.0),
                         "Chest": (-3.0, 0.0, 0.0), "Head": (-12.0, 0.0, 0.0)},
                  both=hand((0.40, 0.20, 1.78), POLE_UP_OUT))
VICTORY_WAVE = pose(VICTORY_UP, hips=offset(STAND_ON_SEAT, 0.0, 0.0, -0.005),
                    bones={**sym("UpperLeg", (-8.0, 0.0, 0.0)), **sym("LowerLeg", (16.0, 0.0, 0.0)),
                           **sym("Foot", (-8.0, 0.0, 0.0)), "Head": (-12.0, 0.0, 8.0)},
                    left=hand((0.28, 0.18, 1.76), POLE_UP_OUT),
                    right=hand((0.48, 0.20, 1.70), POLE_UP_OUT).mirrored())

POSES: dict[str, Pose] = {
    "sit": SIT, "sit_breath_in": SIT_BREATH_IN, "sit_breath_out": SIT_BREATH_OUT,
    "think": THINK, "think_sway": THINK_SWAY,
    "hit_raise": HIT_RAISE, "hit_tap": HIT_TAP,
    "stand_start": STAND_START, "stand_sweep": STAND_SWEEP,
    "win_up": WIN_UP, "win_pump": WIN_PUMP,
    "lose_lift": LOSE_LIFT, "lose": LOSE,
    "damage_hit": DAMAGE_HIT, "damage_recover": DAMAGE_RECOVER, "death_down": DEATH_DOWN,
    "victory_crouch": VICTORY_CROUCH, "victory_push": VICTORY_PUSH, "victory_back": VICTORY_BACK,
    "victory_jump": VICTORY_JUMP, "victory_land": VICTORY_LAND, "victory_up": VICTORY_UP, "victory_wave": VICTORY_WAVE,
}

# ----------------------------------------------------------------------
# クリップ(名前は Unity でクリップ名になる)。ループするクリップは最初と最後を同じ姿勢にする
# ----------------------------------------------------------------------

CLIPS: dict[str, Clip] = {
    "Sit_Idle": Clip(keys=((0, "sit"), (40, "sit_breath_in"), (80, "sit_breath_out"), (120, "sit")),
                     loop=True, preview=(0,), solve_every_frame=True),
    "Sit_Think": Clip(keys=((0, "think"), (60, "think_sway"), (120, "think")), loop=True, preview=(0,),
                      solve_every_frame=True),
    "Sit_Hit": Clip(keys=((0, "sit"), (8, "hit_raise"), (13, "hit_tap"), (18, "hit_raise"), (23, "hit_tap"),
                          (30, "hit_raise"), (40, "sit")), preview=(13,), solve_every_frame=True),
    "Sit_Stand": Clip(keys=((0, "sit"), (9, "stand_start"), (21, "stand_sweep"), (40, "sit")), preview=(21,),
                      solve_every_frame=True),
    "Sit_Win": Clip(keys=((0, "sit"), (10, "win_up"), (18, "win_pump"), (26, "win_up"), (34, "win_pump"), (60, "sit")),
                    preview=(10,), solve_every_frame=True),
    "Sit_Lose": Clip(keys=((0, "sit"), (10, "lose_lift"), (26, "lose"), (60, "lose")), preview=(60,),
                     solve_every_frame=True),
    "Sit_Damage": Clip(keys=((0, "sit"), (4, "damage_hit"), (12, "damage_recover"), (30, "sit")), preview=(4,),
                       solve_every_frame=True),
    "Sit_Death": Clip(keys=((0, "sit"), (6, "damage_hit"), (34, "death_down"), (90, "death_down")), preview=(90,),
                      solve_every_frame=True),
    "Final_Victory": Clip(keys=((0, "sit"), (8, "victory_crouch"), (14, "victory_push"), (19, "victory_back"),
                                (24, "victory_jump"), (30, "victory_land"), (36, "victory_up"), (48, "victory_wave"),
                                (60, "victory_up"), (72, "victory_wave"), (90, "victory_up")),
                          preview=(14, 19, 24, 30, 48), solve_every_frame=True),
}
