"""モーションの定義ファイル(anim_defs.py)が import してよい名前の一覧.

定義ファイルは `from anim_api import ...` だけを使う(character_api.py と同じ考え方)。
組み立てと書き出しは character/anim_build.py(Blender で実行)。

## 軸と回転の決まり

座標と回転の軸は**キャラクターの軸**(Blender の軸そのもの): X = キャラクターの左、Y = 後ろ(正面は -Y)、Z = 上。
長さはメートル、角度は度。

Pose.bones の回転 (x, y, z) は、**T ポーズのときのキャラクターの軸**まわりに Y → X → Z の順で掛ける。
親の回転は子へ引き継がれる(普通の FK)。よく使う向き:

- 胴・首(上を向いたボーン): +x で前かがみ、+z で左を向く(体をひねる)、+y で左へ傾く
- 腕(T ポーズで横を向いたボーン): 左腕は +y、右腕は -y で下ろす。下ろした腕は -x で前へ振る
- 前腕: 左は -z、右は +z で肘を前へ曲げる
- 鎖骨(Shoulder): 左は -y、右は +y で肩をすくめる。左は -z、右は +z で肩を前へ出す
- 親指(LeftPollex / RightPollex。Character.thumbs の人物だけ): 左は -z、右は +z で親指を手前へ開く(約 55 度で手と直角 = サムズアップ)

左右反転(mirror_bones・mirror_pose・mirror_hand)は X を反転する鏡像。左右のボーンを入れ替え、y・z まわりの回転の符号を反転する
(x まわりの回転と、位置の y・z はそのまま)。

X → Y → Z の順の角度で書いた姿勢(PandoraJack の anim_spec.py など)は、euler_xyz で上の順の角度に直して書く
(角度が1つの軸だけなら、どちらの順でも同じ)。

## 手の置き方(Pose.hands。左右1つずつまで)

| 置き方 | 位置の基準 | 向いている姿勢 |
|---|---|---|
| HandAt | 胸(Chest)に追従する、T ポーズの足元からの位置 | 合掌・拍手・腰に手(体と一緒に動く手) |
| WristAt | 足元からの位置(体が動いても手は動かない) | 卓に手を置く・拳を突き上げる |
| ElbowAt | 肘の位置(左右と高さ)と前腕の向き | 肘を卓につく・頬杖 |
| Reach(Pose.reach) | 部屋の取り付け位置 | ボタンを押す |
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

Vec3 = tuple[float, float, float]

SIDES: tuple[str, ...] = ("Left", "Right")

# キーから次のキーまでのつなぎ方(Clip.keys の3つ目)。省略すると BEZIER(始めと終わりがゆっくり)
BEZIER = "bezier"
LINEAR = "linear"
EASE_IN = "ease_in"  # だんだん速く(振り下ろして叩く)
EASE_OUT = "ease_out"  # 速く動き出して、だんだん遅く(叩いて跳ね返る)
INTERPOLATIONS: tuple[str, ...] = (BEZIER, LINEAR, EASE_IN, EASE_OUT)


@dataclass(frozen=True)
class Reach:
    """片手を、部屋の取り付け位置(ボタンなど)へ伸ばす。肩から手首までを2関節の IK で解く.

    手の最も低い点が「狙う点の真上・sink だけ下」に来るよう、手首の位置を繰り返し合わせる
    (手の形はメッシュから測るので、手の厚みを定義に書かなくてよい)。
    """

    side: str  # "Left" / "Right"
    target: str  # 部屋の FBX の取り付け位置の名前(例: "ButtonGoPoint")
    sink: float  # 狙う点からの下げ幅(m)。0 で触れる、正で押し込む、負で浮かせる
    hand_pitch: float  # 手の向きを水平から下げる角度(度)。手は肩から狙う点への水平の向きを指す。負で指先が上を向く
    pole: Vec3  # 肘を張り出す向き(キャラクターの軸)。右腕なら -X が外側、-Z が下
    offset: Vec3 = (0.0, 0.0, 0.0)  # 狙う点をずらす量(キャラクターの軸)。振りかぶりで手を体へ寄せるときなどに使う

    def __post_init__(self) -> None:
        _check_side(self)


@dataclass(frozen=True)
class HandAt:
    """片手を、体に対する位置へ IK で置く(合掌・拍手・腰に手を当てるなど、部屋の物ではなく体の前や横に手を置く姿勢).

    位置と向きは **T ポーズのときのキャラクターの軸**で書き、胸(Chest)のボーンの動きに追従させる
    (前かがみ・お辞儀をすると、手も胸と一緒に動く)。肩から手首までを Reach と同じ2関節の IK で解く。
    """

    side: str  # "Left" / "Right"
    wrist: Vec3  # 手首の位置(T ポーズの足元からの位置。胸の動きに追従する)
    hand_dir: Vec3  # 手首から指先への向き
    palm: Vec3  # 手のひらの向き(hand_dir と直交させる。直交しない分は取り除く)
    pole: Vec3  # 肘を張り出す向き。右腕なら -X が外側、-Z が下

    def __post_init__(self) -> None:
        _check_side(self)

    def mirrored(self) -> HandAt:
        return replace(self, side=_mirror_name(self.side), wrist=mirror_vec(self.wrist), hand_dir=mirror_vec(self.hand_dir),
                       palm=mirror_vec(self.palm), pole=mirror_vec(self.pole))


@dataclass(frozen=True)
class WristAt:
    """片手を、足元(キャラクターの原点)からの位置へ IK で置く。体を傾けても手は動かない(卓に手を置く・拳を突き上げる).

    flat が True なら手のひらを水平・下向きにする(手の向きは前腕を水平に倒した向き。卓に置く・横に払う)。
    False なら手は前腕の延長のまま(手首を曲げない)。
    """

    side: str  # "Left" / "Right"
    wrist: Vec3  # 手首の位置(足元からの位置)
    pole: Vec3  # 肘を張り出す向き。右腕なら -X が外側、-Z が下
    flat: bool = False

    def __post_init__(self) -> None:
        _check_side(self)

    def mirrored(self) -> WristAt:
        return replace(self, side=_mirror_name(self.side), wrist=mirror_vec(self.wrist), pole=mirror_vec(self.pole))


@dataclass(frozen=True)
class ElbowAt:
    """片手を、肘の位置(左右 x と高さ z)と前腕の向きで置く(肘を卓につく・頬杖).

    肘の前後(y)は、その姿勢の肩から上腕の長さちょうどになる位置に決まる(背を傾けて肩が動いても、肘が狙った高さに乗る)。
    手首は肘から前腕の向きへ前腕の長さだけ先。flat は WristAt と同じ。
    """

    side: str  # "Left" / "Right"
    elbow_x: float
    elbow_z: float
    fore: Vec3  # 肘から手首への向き
    flat: bool = False

    def __post_init__(self) -> None:
        _check_side(self)

    def mirrored(self) -> ElbowAt:
        return replace(self, side=_mirror_name(self.side), elbow_x=-self.elbow_x, fore=mirror_vec(self.fore))


# 手の置き方を足すときは、side と mirrored() を持つクラスを1つ足し、anim_build.py の HAND_SOLVERS に解き方を1つ足す
Hand = HandAt | WristAt | ElbowAt


@dataclass(frozen=True)
class Pose:
    """1つの姿勢。bones は FK の回転(上の「軸と回転の決まり」)、reach は IK で伸ばす手(無ければ None).

    hands は IK で置く手(HandAt・WristAt・ElbowAt。左右1つずつまで。上の「手の置き方」)。
    reach と hands の腕(UpperArm・LowerArm・Hand)は IK で決まるので、bones に書いても上書きされる。
    hips は腰(Hips の付け根)を T ポーズの位置からずらす量(キャラクターの軸・m)。しゃがむ・腰を引く・座るときに使う。
    plant_feet が True(既定)で hips が 0 以外なら、両脚(UpperLeg・LowerLeg・Foot)を IK で解いて、足を T ポーズの位置と向きに残す
    (膝は前へ曲がる)。そのときは脚のボーンを bones に書かない(IK と食い違うので止まる)。
    IK で足を合わせるのはキーの姿勢だけで、キーの間は回転の補間なので足が浮き沈み・滑りする(書き出しの検査で 10mm を超えると止まる。
    Clip.solve_every_frame にすると、キーの間も毎フレーム足を合わせる)。
    伸びた脚は少し下げるだけで膝を大きく曲げるので、腰の高さを大きく変えるときは途中の姿勢をキーとして刻む
    (下げ始めほど細かく。例: samples/gohassha/civilian_anim_defs.py の CROUCH_STEPS)。足の位置を変える姿勢(一歩引く・片膝をつく)は作れない。
    plant_feet を False にすると、脚は bones の角度のまま(座る・椅子に飛び乗るなど、足を床から動かす姿勢。例: samples/pandorajack/anim_defs.py)。
    """

    bones: dict[str, Vec3] = field(default_factory=dict)
    reach: Reach | None = None
    hands: tuple[Hand, ...] = ()
    hips: Vec3 = (0.0, 0.0, 0.0)
    plant_feet: bool = True


@dataclass(frozen=True)
class Clip:
    """1本のモーション。keys は (フレーム, ポーズ名) または (フレーム, ポーズ名, つなぎ方) を時刻順に並べる.

    つなぎ方はそのキーから次のキーまでの動き方(INTERPOLATIONS)。省略すると BEZIER(始めと終わりがゆっくり)。
    loop のクリップは、最初と最後のキーを同じポーズにする(つなぎ目で止まって見えないように)。
    preview はプレビュー画像を描くフレーム。
    expression は、このクリップと組み合わせる人物の表情(Character.expressions の名前)。プレビューをその表情で描き、
    モーションの一覧 <FBX_NAME>.json に書き出す(FBX には入らない)。Unity はその JSON を読み、クリップの状態に入ったときに
    表情を切り替える(Gohassha の FaceExpression と ExpressionOnEnter)。組み合わせの正はここだけ。

    solve_every_frame が False(既定)なら、キーの姿勢だけを解いてキーを打ち、キーの間は Blender の回転の補間に任せる。
    True なら、キーの間も毎フレーム「角度・腰の位置・手首の位置と手の向き」を混ぜてから解き直し、全フレームにキーを打つ
    (つなぎ方は混ぜる割合の変わり方になる)。ボーンごとに回転を補間すると脚の角度の合計が保たれず、着地で足が傾いて沈む・
    手首が狙った軌道を外れる(PandoraJack の QA.md)。足を床に残す姿勢も毎フレーム足を合わせる。
    そのときは、手を IK で置くかどうか・脚を IK で解くかどうかを、つながるキーどうしでそろえる(違えば止まる)。
    肘の向き(pole)は**長さのまま**混ぜる(PandoraJack と同じ混ぜ方。ElbowAt の pole は肩から肘への向きで、長さは上腕の長さ)。
    長い pole ほど早く効くので、pole の長さを変えるとキーの間の肘の動きが変わる(キーの姿勢は変わらない)。
    """

    keys: tuple[tuple, ...]
    loop: bool = False
    preview: tuple[int, ...] = ()
    expression: str | None = None
    solve_every_frame: bool = False


@dataclass(frozen=True)
class RoomPart:
    """モーションと一緒に置き、めり込みを測り・手を伸ばす先を読むモデル(craft-model で書き出した FBX)の1つ.

    stand は「人物の足元が、この FBX の中のどこにあたるか」。位置(m)か、その FBX の取り付け位置の名前で書く
    (例: 卓の ChairPoint2 に座る → stand="ChairPoint2"。椅子の原点が座った人の足元なら stand=(0, 0, 0))。
    place_at は stand の代わりに、「この FBX の取り付け位置を、先に並べたモデルの原点に合わせる」と書く
    (例: 部屋の TablePoint に卓を置く → RoomPart("Room.fbx", place_at=("TablePoint", "Table")))。名前は FBX の名前(拡張子なし)。
    数値を手で計算しないので、部屋や卓の取り付け位置を変えても追従する。
    penetration_tolerance はこのモデルへのめり込みの許容(m。None なら既定の 5mm)。柔らかい物(クッション)だけ広げる。
    """

    fbx: str  # craft-model の書き出し先からの相対パス
    stand: Vec3 | str = (0.0, 0.0, 0.0)
    penetration_tolerance: float | None = None
    place_at: tuple[str, str] | None = None  # (この FBX の取り付け位置の名前, 合わせる先のモデルの名前)

    def __post_init__(self) -> None:
        if self.place_at is not None and self.stand != (0.0, 0.0, 0.0):
            raise ValueError(f"RoomPart({self.fbx}): stand と place_at は片方だけ書く")


def combine(*parts: dict[str, Vec3]) -> dict[str, Vec3]:
    """ボーンごとの回転を、軸ごとに足し合わせる(基本の姿勢に、呼吸や揺れの差分を重ねるため).

    角度を足すのは小さな回転どうしの近似。大きな回転を重ねるときは、合わせたあとの値を書く。
    """
    out: dict[str, Vec3] = {}
    for part in parts:
        for bone, (x, y, z) in part.items():
            ox, oy, oz = out.get(bone, (0.0, 0.0, 0.0))
            out[bone] = (ox + x, oy + y, oz + z)
    return out


def _check_side(hand) -> None:
    """手の置き方の side が Left / Right のどちらかか(定義を読んだ時点で止める)."""
    if hand.side not in SIDES:
        raise ValueError(f"{type(hand).__name__}.side は {SIDES} のどれか: {hand.side!r}")


def _mirror_name(bone: str) -> str:
    for a, b in (("Left", "Right"), ("Right", "Left")):
        if bone.startswith(a):
            return b + bone[len(a):]
    return bone


def mirror_bones(bones: dict[str, Vec3]) -> dict[str, Vec3]:
    """左右反転した回転(左右のボーンを入れ替え、y・z まわりの符号を反転)."""
    return {_mirror_name(bone): (x, -y, -z) for bone, (x, y, z) in bones.items()}


def mirror_vec(v: Vec3) -> Vec3:
    """左右反転した位置・向き(X を反転)."""
    return (-v[0], v[1], v[2])


def mirror_pose(pose: Pose, target: str | None = None) -> Pose:
    """左右反転した姿勢。手を伸ばす先は target に差し替える(左右対称に置いた物の、反対側の取り付け位置)."""
    reach = pose.reach
    if reach is not None:
        reach = replace(reach, side=_mirror_name(reach.side), target=target or reach.target,
                        pole=mirror_vec(reach.pole), offset=mirror_vec(reach.offset))
    return Pose(mirror_bones(pose.bones), reach, tuple(mirror_hand(h) for h in pose.hands), mirror_vec(pose.hips),
                pose.plant_feet)


def mirror_hand(hand: Hand) -> Hand:
    """左右反転した手の置き方(反対の手を対称に置く)."""
    return hand.mirrored()


def _axis_rotation(axis: int, degrees: float) -> list[list[float]]:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    if axis == 0:
        return [[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]]
    if axis == 1:
        return [[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]
    return [[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]


def _matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


# Pose.bones の角度の順(Y → X → Z)で、x まわりの回転が ±90 度の近くは y と z が分けられない(sin がこれを超えたら ±90 度とみなす)
_GIMBAL_LIMIT: float = 1.0 - 1.0e-9


def euler_xyz(x: float, y: float, z: float) -> Vec3:
    """X → Y → Z の順に掛ける角度(度)を、同じ回転になる Pose.bones の角度(Y → X → Z の順)に直す.

    PandoraJack の anim_spec.py は X → Y → Z の順(Blender の Euler の XYZ)で書いてある。2軸以上を回す角度を
    そのまま Pose.bones に写すと、掛ける順が違うので別の姿勢になる。
    """
    if x == 0.0 or y == 0.0:
        # x と y のどちらかが 0 なら、2つの順は同じ回転になる(Rz・Ry・Rx と Rz・Rx・Ry の違いは x と y の順だけ)
        return (x, y, z)
    # X → Y → Z の順に掛けた回転の行列 R = Rz・Ry・Rx を、Rz(c)・Rx(a)・Ry(b) に分け直す
    r = _matmul(_axis_rotation(2, z), _matmul(_axis_rotation(1, y), _axis_rotation(0, x)))
    sin_a = max(-1.0, min(1.0, r[2][1]))
    a = math.degrees(math.asin(sin_a))
    if abs(sin_a) > _GIMBAL_LIMIT:
        # x まわりが ±90 度だと b と c の和しか決まらないので、b を 0 にして c に寄せる(R = Rz(c)・Rx(±90))
        return (a, 0.0, math.degrees(math.atan2(r[1][0], r[0][0])))
    b = math.degrees(math.atan2(-r[2][0], r[2][2]))
    c = math.degrees(math.atan2(-r[0][1], r[1][1]))
    return (a, b, c)
