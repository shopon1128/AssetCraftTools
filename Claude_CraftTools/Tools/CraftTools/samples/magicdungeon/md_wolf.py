"""雑魚・素早い型「影の狼」: 紫がかった黒い毛並み・水色に光る目・煙のような尾。噛みつきで飛びかかる.

四つ足なので人型のポーズ(md_body.Pose)は使わず、専用のポーズを持つ。動作の組み立て(残像・白い点滅・消え方・ばね)は md_body の共通部分を使う。
寸法はローカル座標(x: 右手側 / y: 前 / z: 上、単位は画素)。体の長さは尾から鼻先まで 約38px。
暗い色は暗い床で消えないよう、輪郭線より明るい紫にする(craft-sprite の落とし穴)。
種族の癖: 低く構えて頭を左右に振りながら獲物を探す。駆け足は体を伸び縮みさせる跳ねる走り。
噛みつきは残像を残して飛びかかり、倒れると影の煙になってほどける。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import md_body as mb
from sprite_api import (
    Ball,
    Drawable,
    Facing,
    Ribbon,
    SphereStamp,
    Timing,
    Vec3,
    add,
    ease_in,
    ease_out,
    lerp,
    mix_fields,
    smooth,
    tube,
)

PALETTE: dict[str, str] = {
    "K": "#1b1626",  # 輪郭
    "z": "rgba(0,0,0,0.35)",  # 足元の影
    "F": "#4e4870",  # 毛
    "f": "#38325a",  # 毛の影
    "H": "#6c6496",  # 胸の明るい毛
    "N": "#241c30",  # 鼻
    "Y": "#7af0ff",  # 光る目
    "T": "#8a78d8",  # 尾の先の煙
    "t": "#5e50a8",  # 煙の影
    "M": "#c04a5a",  # 口の中
    "W": "#f0eef8",  # 牙
    "G": "rgba(120,100,220,0.45)",  # 飛びかかりの残像
    "L": "#ffffff",  # 被弾の白い点滅
    "Q": "#9a88e8",  # ほどけていく影の煙
}

FUR = {"F", "f", "H"}
CHEST: Vec3 = (0.0, 5.0, 12.0)
HIP: Vec3 = (0.0, -6.0, 11.5)
HEAD: Vec3 = (0.0, 12.0, 17.0)
HEAD_RADIUS = 5.6
SHOULDER_X = 3.0
FRONT_Y, BACK_Y = 6.0, -6.5
LEG_TOP_Z = 9.0
PAW_Z = 1.2
STRIDE = 3.5
PAW_LIFT = 2.0
TAIL_LAG = 1.6  # 尾の先が体の動きに遅れる割合
EAR_LAG = 0.4


@dataclass(frozen=True)
class WolfPose:
    root: Vec3 = (0.0, 0.0, 0.0)  # 体全体のずれ(飛びかかりで前へ)
    bob: float = 0.0  # 胴の上下
    pitch: float = 0.0  # 前のめり(正で頭が下がる。前後の差に掛ける高さ)
    head: Vec3 = (0.0, 0.0, 0.0)  # 頭のずれ(遠吠えで上へ)
    jaw: float = 0.0  # 口の開き(0〜1)
    legs: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # 右前・左前・右後・左後の前後のずれ
    lifts: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # 同じ順の持ち上げ
    tail: float = 0.0  # 尾の横振り(-1〜1)
    tail_up: float = 0.0  # 尾の持ち上げ
    eyes: str = "open"
    orb: float = 0.0  # 遠吠えで溜めている間は md_body.CHARGING(光そのものは属性ごとのエフェクトを重ねる。md_body.Pose.orb)
    stretch: float = 1.0  # 体の伸び縮み(1 より小さいと低く長く伸びる)
    lag: Vec3 = (0.0, 0.0, 0.0)  # 尾と耳の遅れ(ばねで計算して入れる)


REST = WolfPose()


def mix(a: WolfPose, b: WolfPose, t: float) -> WolfPose:
    return mix_fields(a, b, t)


class WolfBody:
    def __init__(self, direction: int, pose: WolfPose) -> None:
        self.pose = pose
        self.frame = Facing(direction, Facing(direction).dir(pose.root), pose.stretch)

    def local(self, p: Vec3) -> Vec3:
        """胴の点(上下と前のめりをかけた、ローカル座標)."""
        x, y, z = p
        return (x, y, z + self.pose.bob - y * self.pose.pitch)

    def at(self, p: Vec3) -> Vec3:
        return self.frame.world(self.local(p))

    def head_local(self, p: Vec3) -> Vec3:
        return self.local(add(p, self.pose.head))

    def head_at(self, p: Vec3) -> Vec3:
        return self.frame.world(self.head_local(p))


def legs(body: WolfBody) -> list[Drawable]:
    pose = body.pose
    parts: list[Drawable] = []
    spots = ((SHOULDER_X, FRONT_Y), (-SHOULDER_X, FRONT_Y), (SHOULDER_X, BACK_Y), (-SHOULDER_X, BACK_Y))
    for (x, y), dy, lift in zip(spots, pose.legs, pose.lifts):
        top = body.at((x, y, LEG_TOP_Z))
        # 足先は地面に置く(胴の上下に引っぱられない)
        paw = body.frame.world((x, y + dy, PAW_Z + lift))
        parts.append(tube(top, paw, 2.0, 1.4, "F", "f", outline_skip=FUR))
    return parts


def torso(body: WolfBody) -> list[Drawable]:
    return [
        Ball(body.frame, body.local(HIP), 5.2, "F", "f"),
        tube(body.at(HIP), body.at(CHEST), 4.8, 5.4, "F", "f", outline_skip=FUR),
        Ball(body.frame, body.local(CHEST), 5.8, "H", "f"),
    ]


def head(body: WolfBody) -> list[Drawable]:
    pose = body.pose
    glowing = pose.eyes != "closed"
    # 目は鼻先(半径 2.6)より外側・上に置く。正面から見たとき鼻先に隠れないように
    stamps = [SphereStamp(az, 16, mb.glow_eye("Y")) for az in (42, -42)] if glowing else []
    skull = Ball(body.frame, body.head_local(HEAD), HEAD_RADIUS, "F", "f", stamps=stamps)
    # 鼻先は頭の前下へ。口を開くと下あごが下がる
    snout_base = body.head_at((0.0, HEAD[1] + 2.0, HEAD[2] - 1.0))
    snout_tip = body.head_at((0.0, HEAD[1] + 7.5, HEAD[2] - 2.0 + 0.5 * pose.jaw))
    jaw_tip = body.head_at((0.0, HEAD[1] + 6.5, HEAD[2] - 3.5 - 2.5 * pose.jaw))
    parts: list[Drawable] = [skull]
    if pose.jaw > 0.2:
        parts.append(tube(snout_base, jaw_tip, 1.8, 1.2, "M"))
        parts.append(tube(body.head_at((0.0, HEAD[1] + 6.0, HEAD[2] - 2.6)), body.head_at((0.0, HEAD[1] + 6.2, HEAD[2] - 3.6)), 0.6, 0.6, "W", outline=None))
    parts.append(tube(snout_base, snout_tip, 2.6, 1.7, "F", "f", outline_skip=FUR))
    parts.append(Ball(body.frame, body.head_local((0.0, HEAD[1] + 8.3, HEAD[2] - 1.6 + 0.5 * pose.jaw)), 1.1, "N", bias=0.3))
    ear_sway = tuple(c * EAR_LAG for c in pose.lag)
    for side in (1, -1):
        ear_base = body.head_at((2.6 * side, HEAD[1] - 1.0, HEAD[2] + 3.5))
        ear_tip = body.frame.world(add(body.head_local((3.2 * side, HEAD[1] - 2.5, HEAD[2] + 8.0)), ear_sway))  # type: ignore[arg-type]
        parts.append(tube(ear_base, ear_tip, 1.9, 0.5, "F", "f"))
    return parts


def tail(body: WolfBody) -> Drawable:
    pose = body.pose
    swing = pose.tail * 3.0
    lx, ly, lz = (c * TAIL_LAG for c in pose.lag)
    pts = [
        body.at((0.0, -10.0, 13.0)),
        body.at((swing * 0.4 + lx * 0.4, -14.0 + ly * 0.4, 15.5 + pose.tail_up + lz * 0.4)),
        body.at((swing + lx * 0.8, -18.0 + ly * 0.8, 15.0 + pose.tail_up * 1.5 + lz * 0.8)),
        body.at((swing * 1.3 + lx, -20.5 + ly, 12.5 + pose.tail_up * 1.5 + lz)),
    ]
    # 付け根は毛、先へ行くほど煙の色にする(影の魔物らしく)
    return Ribbon(pts, [2.2, 2.6, 2.0, 0.8], lambda z: ("F", "f") if z > 14.8 + pose.bob + pose.tail_up else ("T", "t"))


SHADOW_RX, SHADOW_RY = 13.0, 3.0


def build(direction: int, pose: WolfPose) -> list[Drawable]:
    body = WolfBody(direction, pose)
    lift = max(0.0, pose.root[2])
    k = max(mb.SHADOW_MIN, 1.0 - lift * mb.SHADOW_SHRINK_PER_PX)
    parts: list[Drawable] = [mb.Ground(SHADOW_RX * k, SHADOW_RY * k, mb.SHADOW_KEY)]
    parts.extend(legs(body))
    parts.extend(torso(body))
    parts.append(tail(body))
    parts.extend(head(body))
    return parts


CAST_ABOVE = 10.0  # 遠吠えで溜める光の、頭の上への高さ


def cast_point(direction: int, pose: WolfPose) -> Vec3:
    """魔法の光を溜める点: 遠吠えする頭の上."""
    return WolfBody(direction, pose).head_at((0.0, HEAD[1], HEAD[2] + CAST_ABOVE))


RIG = mb.Rig(
    build=build,
    mixer=mix,
    anchor=lambda p: add(p.root, (0.0, 0.0, p.bob)),
    with_lag=lambda p, lag: replace(p, lag=lag),
    with_root=lambda p, shift: replace(p, root=add(p.root, shift)),
    fade_fx=mb.disperse_fade(rise=9.0, spread=7.0, color="Q", seed=5),  # 影の煙になって横へ流れながら立ちのぼる
    ghost_key="G",
    flash_key="L",
    follow_stiffness=0.3,
    follow_damping=0.2,
    follow_gain=1.0,
    cast_point=cast_point,
)


# ---- 動作 ----

PROWL_SWAY = 1.2  # 待機で頭を左右に振る幅(獲物を探す)


def idle(timing: Timing) -> mb.Action[WolfPose]:
    """低く構えて、頭を左右に振りながら唸る。尾はゆっくり揺れる."""
    n = timing.frames()

    def pose_at(f: float) -> WolfPose:
        t = f / n
        s = math.sin(2 * math.pi * t)
        dip = (1.0 - math.cos(4 * math.pi * t)) / 2.0
        eyes = "closed" if round(f) == round(n * mb.BLINK_AT) else "open"
        return replace(
            REST,
            bob=-1.0 - 0.6 * dip,
            pitch=0.04,
            head=(PROWL_SWAY * s, 0.0, -1.0),
            jaw=0.25 + 0.15 * dip,
            tail=s,
            stretch=1.0 - 0.03 * dip,
            eyes=eyes,
        )

    return mb.Action(pose_at)


GALLOP_HOP = 1.5


def walk(timing: Timing) -> mb.Action[WolfPose]:
    """跳ねる駆け足: 足を前後に伸ばして低く長く跳び(伸び)、足を体の下に集めて縮む."""
    n = timing.frames()

    def pose_at(f: float) -> WolfPose:
        s = math.sin(2 * math.pi * f / n)
        reach = STRIDE * s
        air = max(0.0, s)
        return replace(
            REST,
            root=(0.0, 0.0, GALLOP_HOP * air),
            bob=-1.0 * max(0.0, -s),
            pitch=0.04 * s,
            legs=(reach, reach * 0.8, -reach, -reach * 0.8),
            lifts=(PAW_LIFT * air, PAW_LIFT * air, PAW_LIFT * 0.5 * air, PAW_LIFT * 0.5 * air),
            tail=0.3 * s,
            tail_up=-1.0,
            stretch=1.0 - 0.07 * s,
        )

    return mb.Action(pose_at)


CROUCH = WolfPose(root=(0.0, -2.0, 0.0), bob=-2.5, pitch=0.08, head=(0.0, -1.0, -1.5), jaw=0.4, legs=(1.0, 1.0, 1.5, 1.5), tail_up=1.5, stretch=0.88)
LUNGE = WolfPose(
    root=(0.0, 4.0, 2.0),
    bob=1.0,
    pitch=-0.03,
    head=(0.0, 1.5, 0.0),
    jaw=1.0,
    legs=(4.5, 4.0, -4.0, -3.5),
    lifts=(3.0, 2.5, 1.0, 1.0),
    tail_up=2.0,
    stretch=0.9,
)
BITE = replace(LUNGE, root=(0.0, 4.0, 0.5), jaw=0.0, stretch=1.0, lifts=(0.5, 0.5, 0.5, 0.5))
# 残像は前のコマのポーズなので、それ自体が後ろにある。ずらしは小さくする(横向きで尾の残像がコマの端に届く)
LUNGE_GHOSTS = ((0.5, (0.0, -1.5, 0.0)), (1.0, (0.0, -3.0, 0.0)))


def attack(timing: Timing) -> mb.Action[WolfPose]:
    """伏せて溜める → 残像を残して飛びかかる(口を大きく開ける)→ 噛み閉じる → 跳ね戻る."""
    s = mb.phase_starts(timing)
    keys = [
        (-1.0, REST, smooth),
        (float(s["strike"] - 1), CROUCH, ease_out),
        (float(s["hold"] - 1), LUNGE, ease_out),
        (float(s["hold"]), BITE, lambda k: k),
        (float(s["end"]), REST, mb.back_k),
    ]
    return mb.Action(lambda f: mb.keyed(f, keys, mix), ghost_phases=("strike",), ghosts=LUNGE_GHOSTS)


HOWL = WolfPose(bob=-0.5, pitch=-0.06, head=(0.0, -1.5, 3.5), jaw=0.8, tail_up=1.0, orb=mb.CHARGING, stretch=1.06)


def cast(timing: Timing) -> mb.Action[WolfPose]:
    """頭を上げて吠え(口が震える)、頭の上に光を溜めて放つ."""
    s = mb.phase_starts(timing)
    charge_end = float(s["release"] - 1)

    def pose_at(f: float) -> WolfPose:
        if f <= charge_end:
            k = smooth(f / max(1.0, charge_end))
            pose = mix(REST, HOWL, k)
            quiver = 0.15 * math.sin(f * math.pi)
            return replace(pose, orb=mb.CHARGING, jaw=pose.jaw + quiver)
        if f <= s["release"]:
            return replace(HOWL, orb=0.0, root=(0.0, 1.5, 0.0), stretch=0.94)
        k = (f - s["release"]) / max(1.0, s["end"] - s["release"])
        return mix(replace(HOWL, orb=0.0), REST, mb.back_k(k))

    return mb.Action(pose_at)


RECOIL = WolfPose(root=(0.0, -2.5, 0.0), bob=-1.0, pitch=-0.05, head=(0.0, -1.5, 1.0), jaw=0.5, legs=(-1.0, -1.0, -1.0, -1.0), tail_up=-1.5, eyes="hurt", stretch=0.88)


def hit(timing: Timing) -> mb.Action[WolfPose]:
    end = float(timing.frames() - 1)
    return mb.Action(lambda f: RECOIL if f <= 0 else mix(RECOIL, REST, mb.back_k(f / end)), flash=(0,))


# 頭と尾を下げすぎない。正面向きでは鼻先が、背中向きでは尾が手前(画面の下)へ出て、煙になって散るとき下端に触れるため
SLUMP = WolfPose(bob=-6.0, pitch=0.0, head=(0.0, -1.5, -2.5), legs=(2.0, 2.5, -2.0, -2.5), tail_up=1.5, eyes="closed", stretch=0.92)


def death(timing: Timing) -> mb.Action[WolfPose]:
    """のけぞる → 伏せるように崩れる(落ちるほど速い)→ 影の煙になってほどける."""
    s = mb.phase_starts(timing)
    land = float(s["fade"] - 1)
    keys = [(0.0, RECOIL, smooth), (land, SLUMP, ease_in)]
    return mb.Action(lambda f: mb.keyed(f, keys, mix), flash=(0,), fade="fade")


MOTIONS: dict[str, mb.Motion] = {
    "idle": mb.Motion(RIG, idle),
    "walk": mb.Motion(RIG, walk),
    "attack": mb.Motion(RIG, attack),
    "cast": mb.Motion(RIG, cast),
    "hit": mb.Motion(RIG, hit),
    "death": mb.Motion(RIG, death),
}
