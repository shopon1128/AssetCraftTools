"""実例: GRADIENT のプレイヤー「フードの旅人」の形とポーズ(8方向の疑似3D).

出典: GRADIENT の Tools/Sprites/player.py(2026-11-25 移植。名前を snake_case に直し、
import を sprite_api に向けた以外は元のまま。名前の変換は機械的に行い、出力が元と画素まで一致することを確かめた)。

寸法はローカル座標(x: 右手側 / y: 前 / z: 上、単位はピクセル)。
GRADIENT の Design/Character/player_c_idle.png(承認済みの正面)に合わせてある。

各動作は「進み具合 → ポーズ」の関数で、ポーズ(Pose)から部品を組み立てる(build)。
要所のポーズ(キーポーズ)を置き、その間をなめらかにつなぐ。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import partial
from typing import Callable

import effects
from sprite_api import (
    TILT_TAN,
    Ball,
    Canvas,
    Custom,
    Drawable,
    Facing,
    Frustum,
    Ground,
    Point,
    Ribbon,
    Rows,
    SpherePatch,
    SphereStamp,
    SurfacePatch,
    Timing,
    Vec3,
    add,
    blend_keys,
    breath,
    depth,
    guard_axis,
    is_blink,
    lerp,
    lerp_vec,
    lit,
    mix_fields,
    normalize,
    project,
    smooth,
    toward,
    tube,
    wave,
)

PALETTE: dict[str, str] = {
    "K": "#1a1620",  # 輪郭
    "z": "rgba(0,0,0,0.35)",  # 足元の影
    "H": "#4a5a72",  # フード・外套
    "h": "#36425a",  # 外套の影
    "L": "#6a7c96",  # フードの縁
    "i": "#252c3b",  # フードの内側
    "S": "#f3d6c2",  # 肌
    "s": "#d9b29c",  # 肌の影
    "D": "#3b2e2a",  # 髪
    "E": "#e0a040",  # 瞳
    "X": "#ffffff",  # ハイライト
    "O": "#f08a2c",  # マフラー
    "o": "#c8661c",  # マフラーの影
    "T": "#e8dcc4",  # 服
    "t": "#bfae90",  # 服の影
    "P": "#5b4a3c",  # ズボン
    "B": "#3c2f26",  # 靴
    "R": "#6b4a2f",  # 籠手
    "W": "#dfe6ee",  # 剣身
    "w": "#9aa3b0",  # 剣身の影
    "G": "#8a8f99",  # 鍔
    "M": "#f2a0a0",  # 頬
}
# 魔法の光の玉は、弾(エフェクト)と同じ白と橙にする
PALETTE |= {tone: effects.PALETTE[tone] for tone in effects.PLAYER_TONES}

# ---- 体の寸法 ----
HIP_Z = 10.0
HOOD_Z = 35.0
HOOD_RADIUS = 11.5
HOOD_TIP_BASE: Vec3 = (0.0, -4.0, 41.0)
HOOD_TIP: Vec3 = (0.0, -9.0, 47.0)
HOOD_TIP_RADIUS = 4.0
HOOD_COLORS = {"H", "h", "L", "i"}
CLOAK_RINGS = [(27.0, 7.5, 5.5), (18.0, 9.5, 6.5), (9.0, 11.5, 7.5)]
CLOAK_TOP_Z = 27.0
SCARF_RINGS = [(28.0, 9.0, 7.0), (22.0, 10.0, 7.5)]
SCARF_FRONT_DIP = 1.5  # 首の前だけマフラーを垂らす
SCARF_NECK_Z = 25.0  # 前傾でマフラーを動かすときの基準の高さ(首)
# 見る人から離れる方位ほど上端を下げる量(輪の前後の半径 × tan(見下ろしの角度) にほぼ等しい)。
# これで上端が画面上でまっすぐになり、承認済みの正面の平らなマフラーの上端に近づく
SCARF_TOP_FLATTEN = SCARF_RINGS[0][2] * TILT_TAN
SCARF_KEY_GAP = 0.5
SCARF_RING_PARTS = 2  # Scarf が返す部品のうち、首の輪(手前と奥の半分)の数。尾はその後ろ
FOREARM_KEY_GAP = 0.1  # 構えた前腕をマフラーの直後に描くための差  # 頭の手前・奥に描くときの、頭との描く順の差
SCARF_TAIL_SWING = 2.5
SHOULDER_R: Vec3 = (6.5, 0.5, 24.0)
SHOULDER_L: Vec3 = (-6.5, 0.5, 24.0)
SLEEVE_STOP = 1.6  # 袖の端から手首までの長さ
BRACER_FROM, BRACER_TO = 2.0, 4.5  # 籠手は手首からこの範囲の前腕を覆う
SWORD_LENGTH = 14.0
SWORD_GUARD_HALF = 2.5

# ---- 待機のポーズ(承認済みの正面) ----
HAND_R_REST: Vec3 = (9.5, 2.5, 14.5)
HAND_L_REST: Vec3 = (-9.0, 2.0, 13.5)
ANKLE_R_REST: Vec3 = (3.5, 0.3, 3.0)
ANKLE_L_REST: Vec3 = (-3.5, 0.3, 3.0)
SWORD_REST: Vec3 = (0.47, 0.25, -0.88)  # 剣先の向き(下向きに、体の外へ 28° 開く)


@dataclass(frozen=True)
class Pose:
    """ある瞬間の姿勢。手・足首の位置と剣の向きはローカル座標(前傾をかける前)。

    ポーズ同士を混ぜて中間を作るので、数値と座標だけで表す。
    """

    root: Vec3 = (0.0, 0.0, 0.0)  # 体全体のずれ(のけぞって下がる、など)
    bob: float = 0.0  # 上半身の上下(負で沈む)
    hip_drop: float = 0.0  # 腰の沈み(膝を曲げる)
    lean: float = 0.0  # 前傾の角度(度)。負でのけぞる
    hand_r: Vec3 = HAND_R_REST
    hand_l: Vec3 = HAND_L_REST
    # 肘。None なら肩と手の中点(まっすぐな腕)。ガードのように前腕を横たえるときに指定する
    elbow_r: Vec3 | None = None
    elbow_l: Vec3 | None = None
    sword: Vec3 = SWORD_REST
    ankle_r: Vec3 = ANKLE_R_REST
    ankle_l: Vec3 = ANKLE_L_REST
    trail: Vec3 = (
        0.0,
        0.0,
        0.0,
    )  # 布(外套の裾・マフラー・フードの尖り)がなびく向きと量
    swing: tuple[float, float] = (0.0, 0.0)  # マフラーの2本の尾の横揺れ(-1〜1)
    eyes: str = "open"  # open / closed / hurt
    orb: float = 0.0  # 左手の先に溜める魔法の光の玉の半径。0 なら出さない


REST = Pose()


def elbow(pose: Pose, right: bool) -> Vec3:
    """肘の位置。指定が無ければ肩と手の中点(まっすぐな腕)。"""
    elbow = pose.elbow_r if right else pose.elbow_l
    if elbow is not None:
        return elbow
    shoulder, hand = (
        (SHOULDER_R, pose.hand_r) if right else (SHOULDER_L, pose.hand_l)
    )
    return lerp_vec(shoulder, hand, 0.5)


def mix(a: Pose, b: Pose, t: float) -> Pose:
    """2つのポーズの中間。肘の指定が片方にしか無ければ、もう片方はまっすぐな腕として混ぜる。"""
    return mix_fields(
        a, b, t, lambda p, name: elbow(p, name == "elbow_r"), frozenset({"sword"})
    )


# ---- 部品の組み立て ----


def ellipse(
    cx: float, cy: float, rx: float, ry: float, n: int = 20
) -> list[Point]:
    """(方位角, 仰角) の空間での楕円。顔やフードの開口の形に使う。"""
    return [
        (
            cx + rx * math.cos(2 * math.pi * i / n),
            cy + ry * math.sin(2 * math.pi * i / n),
        )
        for i in range(n)
    ]


def pick_eye(eyes: str) -> Callable[[float, bool], tuple[Rows, Point]]:
    """横向きに近いほど目を細くする。痛がるときは「><」にする。"""

    def pick(facing: float, left: bool) -> tuple[Rows, Point]:
        if eyes == "closed":
            return ["..", "KK"], (1.0, 1.0)
        if eyes == "hurt":
            return (["K.", ".K", "K."] if left else [".K", "K.", ".K"]), (1.0, 1.0)
        if facing < 0.75:
            return ["K", "E", "E"], (0.5, 1.0)
        return ["KK", "XE", "EE"], (1.0, 1.0)

    return pick


def dot1(color: str) -> Callable[[float, bool], tuple[Rows, Point]]:
    return lambda _f, _l: ([color], (0.5, 0.5))


class Body:
    """ポーズを当てはめた体。上半身の点を、前傾と上下の動きをかけた位置に直す。"""

    def __init__(self, direction: int, pose: Pose) -> None:
        base = Facing(direction)
        self._pose = pose
        self._frame = Facing(direction, base.dir(pose.root))
        self._tan = math.tan(math.radians(pose.lean))

    def get_pose(self) -> Pose:
        return self._pose

    def get_frame(self) -> Facing:
        return self._frame

    def lean_y(self, z: float) -> float:
        return (z - HIP_Z) * self._tan

    def upper(self, p: Vec3) -> Vec3:
        """上半身の点(前傾と上下の動きをかける)をワールド座標で。"""
        x, y, z = p
        return self._frame.world((x, y + self.lean_y(z), z + self._pose.bob))

    def upper_local(self, p: Vec3) -> Vec3:
        x, y, z = p
        return (x, y + self.lean_y(z), z + self._pose.bob)

    def trail(self, amount: float) -> Vec3:
        tx, ty, tz = self._pose.trail
        return (tx * amount, ty * amount, tz * amount)


def legs(body: Body) -> list[Drawable]:
    parts: list[Drawable] = []
    fr, pose = body.get_frame(), body.get_pose()
    for side, ankle in ((1, pose.ankle_r), (-1, pose.ankle_l)):
        hip = (3.5 * side, 0.0, HIP_Z + pose.hip_drop)
        knee = (ankle[0], ankle[1] - 0.3, ankle[2] + 1.0)
        parts.append(tube(fr.world(hip), fr.world(knee), 2.0, 2.0, "P", "B"))
        toe = (ankle[0], ankle[1] + 0.9, ankle[2] - 1.5)
        parts.append(tube(fr.world(ankle), fr.world(toe), 2.6, 2.6, "B"))
    return parts


def cloak(body: Body) -> Drawable:
    pose = body.get_pose()
    rings = [(z + pose.bob, rx, ry) for z, rx, ry in CLOAK_RINGS]
    bottom = CLOAK_RINGS[-1][0]

    def sway(z: float) -> tuple[float, float]:
        # 裾ほど大きくなびく。上端は肩に固定
        k = max(0.0, min(1.0, (CLOAK_TOP_Z - z) / (CLOAK_TOP_Z - bottom)))
        tx, ty, _ = pose.trail
        return (tx * k, body.lean_y(z) + ty * k)

    tunic = SurfacePatch(
        [(-11, 23 + pose.bob), (11, 23 + pose.bob), (11, 8.5), (-11, 8.5)], "T", "t"
    )
    return Frustum(
        body.get_frame(), rings, lit("H", "h"), sway=sway, patches=[tunic]
    )


def sword(body: Body, hand: Vec3) -> list[Drawable]:
    fr, d = body.get_frame(), body.get_pose().sword
    hand = body.upper_local(hand)
    guard = add(hand, d, 2.5)
    axis = guard_axis(d)
    return [
        tube(fr.world(add(hand, d, -3.5)), fr.world(hand), 1.1, 0.8, "B"),
        tube(
            fr.world(add(hand, d, 3.0)),
            fr.world(add(hand, d, 3.0 + SWORD_LENGTH)),
            1.3,
            0.4,
            "W",
            "w",
        ),
        tube(
            fr.world(add(guard, axis, -SWORD_GUARD_HALF)),
            fr.world(add(guard, axis, SWORD_GUARD_HALF)),
            0.9,
            0.9,
            "G",
        ),
    ]


def sleeve(
    fr: Facing, shoulder: Vec3, elbow: Vec3, wrist: Vec3, bent: bool
) -> list[Drawable]:
    """袖。肘を曲げる姿勢では上腕と前腕を別の部品にする。

    1部品だと奥行きが肩寄りに平均され、顔の前に出した前腕がマフラーの後ろに隠れる。
    まっすぐな腕は1部品のまま(分けると肘の位置に継ぎ目の線が出る)。
    """
    sleeve = lambda _z: ("h", None)  # noqa: E731
    shoulder, elbow, wrist = (
        fr.world(shoulder),
        fr.world(elbow),
        fr.world(wrist),
    )
    if not bent:
        return [Ribbon([shoulder, elbow, wrist], [2.0, 1.9, 1.8], sleeve)]
    return [
        Ribbon([shoulder, elbow], [2.0, 1.9], sleeve),
        Ribbon([elbow, wrist], [1.9, 1.8], sleeve),
    ]


def arm_parts(body: Body) -> tuple[list[Drawable], list[Drawable]]:
    """両腕の部品と、そのうち「肘を曲げた左の前腕(袖・籠手・拳)」の部品を返す。

    後者はガードで顔の前に構える部分で、マフラーとの前後を Build で決め直す。
    """
    fr, pose = body.get_frame(), body.get_pose()
    parts: list[Drawable] = []
    shoulder_r, hand_r = body.upper_local(SHOULDER_R), body.upper_local(pose.hand_r)
    elbow_r = body.upper_local(elbow(pose, True))
    up = toward(hand_r, elbow_r)
    parts.extend(
        sleeve(
            fr,
            shoulder_r,
            elbow_r,
            add(hand_r, up, SLEEVE_STOP),
            pose.elbow_r is not None,
        )
    )
    parts.extend(sword(body, pose.hand_r))
    parts.append(Ball(fr, hand_r, 2.1, "S", "s", bias=0.5))

    # 左腕は前腕に籠手を着けている(ガードで受ける腕)
    shoulder_l, hand_l = body.upper_local(SHOULDER_L), body.upper_local(pose.hand_l)
    elbow_l = body.upper_local(elbow(pose, False))
    up = toward(hand_l, elbow_l)
    bent = pose.elbow_l is not None
    sleeve_l = sleeve(fr, shoulder_l, elbow_l, add(hand_l, up, 3.5), bent)
    bracer = tube(
        fr.world(add(hand_l, up, BRACER_TO)),
        fr.world(add(hand_l, up, BRACER_FROM)),
        2.2,
        2.2,
        "R",
    )
    fist = Ball(fr, hand_l, 2.0, "S", "s")
    parts.extend(sleeve_l)
    parts.extend([bracer, fist])
    forearm = [sleeve_l[-1], bracer, fist] if bent else []
    return parts, forearm


def hood(body: Body) -> list[Drawable]:
    eyes = body.get_pose().eyes
    bangs = [(-48, 40), (48, 40), (48, 2), (36, 16), (25, 6), (12, 18), (0, 6),
             (-12, 18), (-25, 6), (-36, 16), (-48, 2)]  # fmt: skip
    patches = [
        SpherePatch(ellipse(0, 13, 62, 50), "L"),
        SpherePatch(ellipse(0, 13, 55, 44), "i"),
        SpherePatch(ellipse(0, -2, 41, 32), "S", "s"),
        SpherePatch(bangs, "D"),
    ]
    stamps = [
        SphereStamp(18, 3, pick_eye(eyes)),
        SphereStamp(-18, 3, pick_eye(eyes)),
        SphereStamp(32, -10, dot1("M")),
        SphereStamp(-32, -10, dot1("M")),
    ]
    fr = body.get_frame()
    head = Ball(
        fr,
        body.upper_local((0.0, 0.0, HOOD_Z)),
        HOOD_RADIUS,
        "H",
        "h",
        patches=patches,
        stamps=stamps,
    )
    # フードの尖りは本体と同じ布なので、重なるところに継ぎ目の線を引かない
    tip = add(body.upper_local(HOOD_TIP), body.trail(0.4), 1.0)
    point = tube(
        fr.world(body.upper_local(HOOD_TIP_BASE)),
        fr.world(tip),
        HOOD_TIP_RADIUS,
        0.8,
        "H",
        "h",
        outline_skip=HOOD_COLORS,
    )
    return [head, point]


def view_azimuth(fr: Facing) -> float:
    """見ている人のほうの方位角(ローカル。0 が正面、正が右手側)。"""
    right, fwd = fr.dir((1.0, 0.0, 0.0)), fr.dir((0.0, 1.0, 0.0))
    # 見ている人のほう = ワールドの +Y(南)。その向きをローカルの左右・前後に分ける
    return math.degrees(math.atan2(right[1], fwd[1]))


def scarf_parts(body: Body) -> list[Drawable]:
    pose = body.get_pose()
    rings = [(z + pose.bob, rx, ry) for z, rx, ry in SCARF_RINGS]

    def hem(az: float) -> float:
        return -SCARF_FRONT_DIP * max(0.0, math.cos(math.radians(az)))

    def sway(_z: float) -> tuple[float, float]:
        # 輪は傾けず、首の位置ごと平行に動かす。高さごとにずらすと輪が斜めになり、
        # のけぞったときに画面上で縦に伸びて顔を覆ってしまう
        return (0.0, body.lean_y(SCARF_NECK_Z))

    # 首を一周する輪なので、頭より奥の半分と手前の半分に分けて描く。
    # 前後は中心の奥行きではなく頭との関係で決める。のけぞると頭が首より大きく後ろへ下がり、
    # 中心どうしの比較では首の後ろの布が顔の上に描かれてしまう
    fr = body.get_frame()
    head_key = depth(body.upper((0.0, 0.0, HOOD_Z)))
    parts: list[Drawable] = []
    # 分け目は「見ている人の側の半分」と「奥の半分」の境(輪郭の端)に置く。
    # キャラの前後で分けると、斜めから見たときに分け目が輪の途中に見えて角ができる
    view_az = view_azimuth(fr)
    halves = (
        ((view_az - 90.0, view_az + 90.0), True),
        ((view_az + 90.0, view_az + 270.0), False),
    )

    def top(az: float) -> float:
        # 見下ろすと輪の上端は奥ほど高く写り、輪郭の端が頬に食い込んで見える。
        # 見る人から離れる方位ほど上端を下げ、画面上でまっすぐな線にする
        return -SCARF_TOP_FLATTEN * (1.0 - math.cos(math.radians(az - view_az)))

    for az_range, near in halves:
        half = Frustum(
            fr,
            rings,
            lit("O", "o"),
            az_range=az_range,
            hem=hem,
            sway=sway,
            top=top,
        )
        # 頭との前後だけを決め、外套や腕との順は本来の奥行きのままにする
        natural = half.sort_key()
        if near:
            half.pin_sort_key(max(natural, head_key + SCARF_KEY_GAP))
        else:
            half.pin_sort_key(min(natural, head_key - SCARF_KEY_GAP))
        parts.append(half)
    # 尾は首の左後ろから、外側やや後ろへ流す。真横へ流すと、斜め前を向いたときに
    # 尾が見る人のほうへ伸び、胴の前に縦に垂れて見える
    tails = [
        ((-6.0, -3.0, 25.0), (-2.2, -1.2, -3.0), 5, pose.swing[0]),
        ((-6.0, -3.0, 26.0), (-2.6, -1.2, -2.2), 4, pose.swing[1]),
    ]
    for anchor, step, count, wave in tails:
        root = body.upper_local(anchor)
        swing = wave * SCARF_TAIL_SWING
        points: list[Vec3] = []
        for k in range(count + 1):
            # 先へ行くほど大きく揺らし、なびかせる。付け根は首に固定
            s = swing * k / count
            drift = body.trail(k / count)
            points.append(
                fr.world(
                    (
                        root[0] + step[0] * k - s + drift[0],
                        root[1] + step[1] * k + drift[1],
                        root[2] + step[2] * k + abs(s) * 0.3 + drift[2],
                    )
                )
            )
        parts.append(Ribbon(points, [1.6] + [1.3] * count, lambda _z: ("O", "o")))
    return parts


def build(direction: int, pose: Pose) -> list[Drawable]:
    body = Body(direction, pose)
    parts: list[Drawable] = [Ground(13.0, 2.2, "z")]
    parts.extend(legs(body))
    parts.append(cloak(body))
    arms, forearm = arm_parts(body)
    parts.extend(arms)
    parts.extend(hood(body))
    scarf = scarf_parts(body)
    parts.extend(scarf)
    # 首より手前に構えた前腕は、マフラーより後に描く。前腕の奥行きは奥にある肘に
    # 引っぱられ、斜め向きでは拳だけがマフラーの上に出て、手が埋まって見える
    neck = depth(body.upper((0.0, 0.0, SCARF_NECK_Z)))
    scarf_front = max(p.sort_key() for p in scarf[:SCARF_RING_PARTS])
    for p in forearm:
        if p.depth() > neck:
            p.pin_sort_key(max(p.sort_key(), scarf_front + FOREARM_KEY_GAP))
    if pose.orb > 0.0:
        parts.append(hand_orb(body))
    return parts


ORB_AHEAD = 3.0  # 光の玉を、左の拳の中心から前へ離す距離


def hand_orb(body: Body) -> Drawable:
    """左手の先に溜める魔法の光の玉。弾(effects.py の PlayerBolt)と同じ作りで、体の上に半透明で重ねる。

    奥行きは玉の位置で決まるので、奥を向けば体に隠れ、手前を向けば体の前に出る。
    """
    pose = body.get_pose()
    hx, hy, hz = pose.hand_l
    center = body.get_frame().world(body.upper_local((hx, hy + ORB_AHEAD, hz)))

    def draw(cv: Canvas) -> None:
        sx, sy = project(center)
        effects.orb(cv, sx, sy, pose.orb)

    return Custom(draw, depth(center))


# ---- 動作 ----
# 構え(ガード): 肘を曲げ、籠手を着けた左の前腕を顔の前に横たえて受ける。剣は後ろへ引く
GUARD = Pose(
    bob=-1.0,
    lean=6.0,
    hand_r=(8.5, -1.5, 16.0),
    # 前腕はマフラー(首から前へ約7.5)より手前に出す。近いと斜め向きで前腕がマフラーを貫いて見える
    hand_l=(2.0, 10.5, 25.0),
    elbow_l=(-8.5, 8.5, 23.0),
    sword=normalize((0.35, -0.55, -0.75)),
    ankle_r=(4.2, 1.2, 3.0),
    ankle_l=(-4.2, -0.6, 3.0),
)
# 走り・歩きの1周の振れ幅
STRIDE = 3.0
STEP_LIFT = 1.5
ARM_SWING = 2.5
GUARD_STRIDE_RATE = 0.6  # ガード中は移動が遅いので歩幅も狭くする


def idle_swing(t: float) -> tuple[float, float]:
    return (wave(t), wave(t, -0.9))


def idle(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    eyes = "closed" if is_blink(frame, timing.frames()) else "open"
    pose = replace(REST, bob=-float(breath(t)), swing=idle_swing(t), eyes=eyes)
    return build(direction, pose)


def gait_fields(t: float, rate: float) -> dict[str, object]:
    """走りの脚と腕の動き。a_rate は歩幅の倍率。"""
    phi = 2 * math.pi * t
    s, c = math.sin(phi), math.cos(phi)
    return {
        # 前へ振り出している足だけを持ち上げる
        "ankle_r": (
            3.5,
            0.3 + STRIDE * rate * s,
            3.0 + STEP_LIFT * rate * max(0.0, c),
        ),
        "ankle_l": (
            -3.5,
            0.3 - STRIDE * rate * s,
            3.0 + STEP_LIFT * rate * max(0.0, -c),
        ),
        # 足が前後に開いた瞬間に体が沈む(1周で2回)
        "bob": -float(round(abs(s))),
    }


def move(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    s = math.sin(2 * math.pi * t)
    pose = replace(
        REST,
        lean=10.0,
        # 腕は脚と逆に振る
        hand_r=(9.5, 2.5 - ARM_SWING * s, 14.5 + max(0.0, -s)),
        hand_l=(-9.0, 2.0 + ARM_SWING * s, 13.5 + max(0.0, s)),
        trail=(0.0, -3.0, 1.0),
        swing=(wave(2 * t), wave(2 * t, -0.9)),
        **gait_fields(t, 1.0),  # type: ignore[arg-type]
    )
    return build(direction, pose)


def guard_start(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    return build(direction, mix(REST, GUARD, smooth(t)))


def guard_hold(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    hand_l = (GUARD.hand_l[0], GUARD.hand_l[1], GUARD.hand_l[2] + 0.5 * wave(t))
    eyes = "closed" if is_blink(frame, timing.frames()) else "open"
    pose = replace(GUARD, hand_l=hand_l, swing=idle_swing(t), eyes=eyes)
    return build(direction, pose)


def guard_move(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    gait = gait_fields(t, GUARD_STRIDE_RATE)
    gait["bob"] = GUARD.bob + float(gait["bob"])  # type: ignore[arg-type]
    pose = replace(
        GUARD,
        trail=(0.0, -1.5, 0.5),
        swing=(wave(2 * t) * 0.6, wave(2 * t, -0.9) * 0.6),
        **gait,  # type: ignore[arg-type]
    )
    return build(direction, pose)


# ステップ: 沈み込んで溜め → 低く飛び込む → 着地して戻る
STEP_CROUCH = Pose(
    bob=-2.0, hip_drop=-1.0, lean=15.0, hand_r=(9.5, 0.5, 15.0), hand_l=(-9.0, 0.0, 14.0)
)
STEP_DASH = Pose(
    bob=-1.0,
    lean=25.0,
    hand_r=(9.0, -3.0, 17.0),
    hand_l=(-8.5, -2.5, 16.0),
    sword=normalize((0.3, -0.6, -0.75)),
    ankle_r=(3.5, 4.0, 3.5),
    ankle_l=(-3.5, -4.0, 4.5),
    trail=(0.0, -6.0, 2.0),
    swing=(1.0, 0.6),
)
STEP_LAND = Pose(
    bob=-2.0,
    hip_drop=-1.0,
    lean=8.0,
    ankle_r=(3.5, 1.5, 3.0),
    ankle_l=(-3.5, -1.0, 3.0),
    trail=(0.0, -2.0, 0.5),
)


def step(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    keys = [
        (0.0, REST),
        (0.15, STEP_CROUCH),
        (0.3, STEP_DASH),
        (0.62, STEP_DASH),
        (0.78, STEP_LAND),
        (1.0, REST),
    ]
    return build(direction, blend_keys(keys, t, mix))


# バックステップ: 相手を向いたまま、沈み込んで後ろへ跳び退く → 着地して戻る。
# 体は向いている方向の逆へ進むので、布は前へなびく。のけぞりすぎると被弾(Hit)と見分けがつかないため、後ろへの傾きは浅くする
BACKSTEP_CROUCH = Pose(
    bob=-2.0, hip_drop=-1.0, lean=6.0, hand_r=(9.5, 1.0, 15.0), hand_l=(-9.0, 0.5, 14.0)
)
BACKSTEP_LEAP = Pose(
    bob=-1.0,
    lean=-8.0,
    hand_r=(9.5, 2.0, 16.0),
    hand_l=(-9.0, 1.5, 15.0),
    # 前の足は蹴り出したあと浮き、後ろの足で着地に向かう
    ankle_r=(3.5, 2.5, 4.5),
    ankle_l=(-3.5, -3.5, 3.5),
    trail=(0.0, 5.0, 1.5),
    swing=(-0.6, -0.4),
)
BACKSTEP_LAND = Pose(
    bob=-2.0,
    hip_drop=-1.0,
    lean=4.0,
    ankle_r=(3.5, 1.0, 3.0),
    ankle_l=(-3.5, -1.5, 3.0),
    trail=(0.0, 2.0, 0.5),
)


def back_step(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """後ろへのステップ。区切りの割合は前へのステップ(Step)と同じにして、ゲームでの長さを共通にする。"""
    t = timing.progress(frame)
    keys = [
        (0.0, REST),
        (0.15, BACKSTEP_CROUCH),
        (0.3, BACKSTEP_LEAP),
        (0.62, BACKSTEP_LEAP),
        (0.78, BACKSTEP_LAND),
        (1.0, REST),
    ]
    return build(direction, blend_keys(keys, t, mix))


# 被弾: 後ろへのけぞり、目を「><」にする → 体勢を戻す
HIT_RECOIL = Pose(
    root=(0.0, -1.5, 0.0),
    bob=-1.0,
    lean=-18.0,
    hand_r=(10.5, 0.0, 17.0),
    hand_l=(-10.5, 0.0, 16.0),
    trail=(0.0, 3.0, 1.0),
    swing=(-0.8, -0.5),
    eyes="hurt",
)


def hit(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    keys = [
        (0.0, REST),
        (0.1, HIT_RECOIL),
        (0.45, replace(HIT_RECOIL, lean=-14.0)),
        (1.0, REST),
    ]
    return build(direction, blend_keys(keys, t, mix))


# ガードブレイク: 構えを弾かれて大きくのけぞる → ふらつく → 立て直す
BREAK_OPEN = Pose(
    root=(0.0, -2.0, 0.0),
    lean=-22.0,
    hand_r=(10.0, -2.0, 18.0),
    # 弾かれた腕はフードに隠れないよう、体の外へ大きく跳ね上げる
    hand_l=(-14.5, 1.0, 31.0),
    elbow_l=(-11.0, 0.5, 26.0),
    sword=normalize((0.6, -0.3, -0.75)),
    ankle_r=(4.2, 1.2, 3.0),
    ankle_l=(-4.2, -0.6, 3.0),
    trail=(0.0, 3.0, 2.0),
    swing=(-1.0, -0.6),
    eyes="hurt",
)
BREAK_SLUMP = Pose(
    bob=-2.0,
    hip_drop=-1.0,
    lean=8.0,
    hand_r=(9.0, 3.0, 12.0),
    hand_l=(-9.0, 3.0, 12.0),
    eyes="hurt",
)


def guard_break(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    keys = [
        (0.0, GUARD),
        (0.07, BREAK_OPEN),
        (0.2, BREAK_SLUMP),
        # 前後に揺れながら、揺れ幅を小さくしていく
        (0.35, replace(BREAK_SLUMP, bob=-1.0, lean=-6.0)),
        (0.5, replace(BREAK_SLUMP, lean=6.0)),
        (0.65, replace(BREAK_SLUMP, bob=-1.0, lean=-3.0)),
        (0.8, replace(REST, bob=-1.0, lean=2.0)),
        (1.0, REST),
    ]
    return build(direction, blend_keys(keys, t, mix))


# 攻撃: 剣を右上へ振りかぶる(発生) → 右から左へ水平に薙ぐ(持続) → 振り抜いて戻す(硬直)
SWING_RADIUS = 9.0
SWING_FROM_DEG = 70.0  # 振り始めの剣の向き(正面から右へ)
SWING_TO_DEG = -80.0  # 振り終わりの剣の向き(正面から左へ)
FOLLOW_HOLD = 0.35  # 硬直のうち、振り抜いた姿勢で止まっている割合
ATTACK_WIND = Pose(
    bob=-1.0,
    lean=-4.0,
    hand_r=(8.5, -2.5, 25.0),
    hand_l=(-7.0, 5.0, 18.0),
    sword=normalize((0.55, -0.55, 0.62)),
    ankle_r=(3.5, -0.8, 3.0),
    ankle_l=(-3.5, 1.8, 3.0),
    trail=(0.0, -1.0, 0.0),
)


def swing_pose(deg: float) -> Pose:
    a = math.radians(deg)
    return replace(
        ATTACK_WIND,
        lean=12.0,
        hand_r=(SWING_RADIUS * math.sin(a), 2.0 + 7.0 * math.cos(a), 20.0),
        hand_l=(-7.0, 1.0, 15.0),
        sword=normalize((math.sin(a), math.cos(a), -0.15)),
        ankle_r=(3.5, -1.0, 3.0),
        ankle_l=(-3.5, 2.5, 3.0),
        trail=(0.0, -2.0, 0.0),
        swing=(0.8, 0.8),
    )


def attack(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    phase, t = timing.phase(frame)
    if phase == "startup":
        pose = mix(REST, ATTACK_WIND, smooth(t))
    elif phase == "active":
        pose = swing_pose(lerp(SWING_FROM_DEG, SWING_TO_DEG, t))
    else:
        follow = swing_pose(SWING_TO_DEG)
        pose = mix(follow, REST, smooth((t - FOLLOW_HOLD) / (1.0 - FOLLOW_HOLD)))
    return build(direction, pose)


# 魔法の溜め: 籠手を着けた左手を前へ突き出し、手の先に光の玉を溜める。剣は右手に下げたまま。
# 溜めきると玉が大きくなる(溜めは2段階。Docs/プレイヤー設計.md ㉚)
# 小さいとマフラーの橙に埋もれて見分けられないので、拳(半径 2)より大きくする
ORB_CHARGING = 3.5
ORB_FULL = 7.5
ORB_PULSE_PX = 0.5  # 玉が脈打つ幅(半径に足し引きするピクセル)
CHARGE = Pose(
    bob=-0.5,
    lean=6.0,
    hand_r=(9.0, -1.0, 15.0),
    # マフラー(首から前へ約 7.5)より前に出し、斜め向きで拳が布に埋まらないようにする
    hand_l=(-3.5, 12.0, 21.0),
    ankle_r=(4.0, 1.0, 3.0),
    ankle_l=(-4.0, -0.5, 3.0),
    trail=(0.0, 1.0, 0.5),
    orb=ORB_CHARGING,
)
# 撃った瞬間: 左手をさらに押し出し、反動で上半身がわずかに起きる
CAST_PUSH = replace(CHARGE, lean=1.0, hand_l=(-3.0, 14.5, 21.5), trail=(0.0, 2.0, 0.5), orb=0.0)
CAST_HOLD = 0.3  # 撃った後の硬直のうち、押し出した姿勢で止まっている割合


def charge_hold(direction: int, frame: int, timing: Timing, orb: float = ORB_CHARGING) -> list[Drawable]:
    t = timing.progress(frame)
    eyes = "closed" if is_blink(frame, timing.frames()) else "open"
    pose = replace(CHARGE, swing=idle_swing(t), eyes=eyes, orb=orb + ORB_PULSE_PX * wave(2 * t))
    return build(direction, pose)


def charge_move(direction: int, frame: int, timing: Timing, orb: float = ORB_CHARGING) -> list[Drawable]:
    """溜めながら歩く。移動の速さがガード中と同じなので、歩幅もガード中と同じにする。"""
    t = timing.progress(frame)
    gait = gait_fields(t, GUARD_STRIDE_RATE)
    gait["bob"] = CHARGE.bob + float(gait["bob"])  # type: ignore[arg-type]
    pose = replace(
        CHARGE,
        trail=(0.0, -1.5, 0.5),
        swing=(wave(2 * t) * 0.6, wave(2 * t, -0.9) * 0.6),
        orb=orb + ORB_PULSE_PX * wave(2 * t),
        **gait,  # type: ignore[arg-type]
    )
    return build(direction, pose)


def charge_start(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """手を突き出しながら、玉が灯って大きくなる。"""
    t = smooth(timing.progress(frame))
    return build(direction, replace(mix(REST, CHARGE, t), orb=ORB_CHARGING * t))


def cast(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """撃った後の硬直。押し出した姿勢で少し止まり、構えを解いて戻る。"""
    t = timing.progress(frame)
    return build(direction, mix(CAST_PUSH, REST, smooth((t - CAST_HOLD) / (1.0 - CAST_HOLD))))


ACTIONS: dict[str, Callable[[int, int, Timing], list[Drawable]]] = {
    "idle": idle,
    "move": move,
    "attack": attack,
    "guard_start": guard_start,
    "guard_hold": guard_hold,
    "guard_move": guard_move,
    "step": step,
    "backstep": back_step,
    "hit": hit,
    "guard_break": guard_break,
    "magic_charge_start": charge_start,
    "magic_charge_hold": charge_hold,
    "magic_charge_move": charge_move,
    "magic_full_hold": partial(charge_hold, orb=ORB_FULL),
    "magic_full_move": partial(charge_move, orb=ORB_FULL),
    "magic_cast": cast,
}
