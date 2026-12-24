"""雑魚・近接型「骸骨の剣士」: 骨の体・赤く光る目・錆びた剣・ぼろ布の腰巻き.

体の線を細くして、プレイヤー(布と鎧で太い)と一目で見分けられるようにする。動作の共通部分は md_body.py。
種族の癖: 首の据わらない頭がばねで揺れ、あごがカタカタ鳴り、体が小刻みに震える。剣は頭上から叩きつける。
被弾で頭が跳ね上がり、倒れると骨がばらばらに崩れて床に積もる。
"""

from __future__ import annotations

import math
from dataclasses import replace

import md_body as mb
from sprite_api import (
    Ball,
    Drawable,
    Frustum,
    SpherePatch,
    SphereStamp,
    SurfacePatch,
    lit,
    noise,
    normalize,
    tube,
    tuck,
)

PALETTE: dict[str, str] = {
    "K": "#1b1626",  # 輪郭
    "z": "rgba(0,0,0,0.35)",  # 足元の影
    "I": "#e8e0c8",  # 骨
    "i": "#b4a888",  # 骨の影
    "k": "#3a2e3e",  # 眼窩・骨のすき間(輪郭線より明るくする)
    "Y": "#ff5a48",  # 光る目
    "C": "#6e3b33",  # 腰巻き
    "c": "#4d2824",  # 腰巻きの影
    "F": "#5a4030",  # 柄
    "W": "#b8a890",  # 錆びた刀身
    "w": "#80705e",  # 刀身の影
    "G": "#8a6a48",  # 鍔
    "T": "rgba(255,210,190,0.8)",  # 振りの軌跡(新しい側)
    "t": "rgba(200,120,90,0.45)",  # 振りの軌跡(古い側・錆の色)
    "L": "#ffffff",  # 被弾の白い点滅
}

SKULL_Z = 33.0
SKULL_RADIUS = 8.0
RIB_RINGS = [(28.5, 6.0, 4.2), (22.0, 6.5, 4.5), (17.5, 4.8, 3.4)]
LOIN_RINGS = [(13.5, 5.5, 4.0), (7.0, 6.8, 5.0)]
BONE_COLORS = {"I", "i"}
SWORD_LENGTH = 11.0
JAW_DROP = 1.8  # あごが開ききったときに下がる量
BOBBLE = 0.6  # 頭が体の動きに遅れる割合(首の骨が細くて据わっていない)
RATTLE = 0.35  # 体の小刻みな震え(画素)


def skull(body: mb.Body) -> list[Drawable]:
    glowing = body.pose.eyes != "closed"
    wobble = body.trail(BOBBLE)
    # 頭の半径が 8px なので、模様は角度で 20° 前後ないと 1px 未満に縮んで消える
    patches = [
        SpherePatch(mb.ellipse(23, 2, 21, 19), "k"),
        SpherePatch(mb.ellipse(-23, 2, 21, 19), "k"),
        SpherePatch([(-8, -22), (8, -22), (0, -10)], "k"),  # 鼻の穴
    ]
    stamps = [SphereStamp(az, 1, mb.glow_eye("Y")) for az in (23, -23)] if glowing else []
    center = mb.add(body.head_local((0.0, 0.5, SKULL_Z)), wobble, body.scale)
    cranium = Ball(body.frame, center, body.r(SKULL_RADIUS), "I", "i", patches=patches, stamps=stamps)
    # 下あご。頭蓋の前下に小さな球を出して、卵形の頭を骸骨の顔に見せる。歯は暗い横線
    teeth = [SpherePatch([(-55, 12), (55, 12), (55, -5), (-55, -5)], "k")]
    jaw_center = mb.add(body.head_local((0.0, 3.5, SKULL_Z - 6.5 - JAW_DROP * body.pose.jaw)), wobble, body.scale)
    jaw = Ball(body.frame, jaw_center, body.r(4.6), "I", "i", patches=teeth)
    # あごは必ず頭蓋の奥に描く。2つの球の中心の奥行きがほぼ同じなので、震えやあごの開きでコマごとに前後が入れ替わり、
    # 正面であごの球が眼窩の上にかぶさるコマが出る
    return [*tuck([jaw], cranium), cranium]


def ribcage(body: mb.Body) -> Drawable:
    bob = body.pose.bob
    # 肋骨のすき間を3本、胴を一周させる(前だけだと横と後ろから骨の塊に見える)。
    # 胸骨(前)と背骨(後ろ)の上はすき間を空けない
    gaps = [
        SurfacePatch([(a0, z + bob), (a1, z + bob), (a1, z - 1.2 + bob), (a0, z - 1.2 + bob)], "k")
        for z in (26.0, 23.0, 20.0)
        for a0, a1 in ((10, 165), (-165, -10))
    ]
    sternum = SurfacePatch([(-6, 28 + bob), (6, 28 + bob), (6, 18 + bob), (-6, 18 + bob)], "I", "i")
    sway = body.cloth_sway(RIB_RINGS[0][0], RIB_RINGS[-1][0], 0.0)
    return Frustum(body.frame, body.rings(RIB_RINGS), lit("I", "i"), sway=sway, patches=[*gaps, sternum])


def spine(body: mb.Body) -> Drawable:
    return tube(body.up((0.0, -1.0, 18.0)), body.up((0.0, -0.5, 12.0)), body.r(1.6), body.r(1.6), "I", "i")


def loincloth(body: mb.Body) -> Drawable:
    sway = body.cloth_sway(LOIN_RINGS[0][0], LOIN_RINGS[-1][0])
    # 裾を方位ごとに上下させて、ぼろ布の裂けた裾にする
    hem = lambda az: -1.5 if int((az + 180) // 30) % 2 == 0 else 0.5  # noqa: E731
    return Frustum(body.frame, body.rings(LOIN_RINGS), lit("C", "c"), sway=sway, hem=hem)


def build(direction: int, pose: mb.Pose) -> list[Drawable]:
    body = mb.Body(direction, pose)
    parts: list[Drawable] = [mb.shadow(body, 10.0, 2.2)]
    cloth = loincloth(body)
    parts.extend(tuck(mb.legs(body, "I", "i", "I", radius=1.3, boot_radius=1.7, hip_x=3.0), cloth))
    parts.append(cloth)
    parts.append(spine(body))
    parts.append(ribcage(body))
    bone_arm = dict(radii=(1.4, 1.3, 1.2), wrist_gap=0.8, outline_skip=BONE_COLORS)
    parts.extend(mb.arm(body, True, "I", "i", **bone_arm))  # type: ignore[arg-type]
    parts.extend(mb.sword(body, SWORD_LENGTH, "F", "W", "w", "G"))
    parts.append(mb.hand(body, True, "I", "i", radius=1.7))
    parts.extend(mb.arm(body, False, "I", "i", **bone_arm))  # type: ignore[arg-type]
    parts.append(mb.hand(body, False, "I", "i", radius=1.7))
    parts.extend(skull(body))
    return parts


RIG = mb.humanoid_rig(
    build,
    mb.crumble_fade(block=2, fall=22.0, spread=5.0, seed=3),
    segment=mb.sword_segment(SWORD_LENGTH),
    trail_color=lambda age: "T" if age > 0.5 else "t",
    flash_key="L",
    follow_stiffness=0.25,  # 柔らかいばね: 頭がぐらぐらと遅れて揺れる
    follow_damping=0.15,
    follow_gain=1.4,
    cast_point=mb.hand_cast(),
)


# ---- 種族の癖 ----


def rattle(f: float, pose: mb.Pose, amount: float = RATTLE, chatter: float = 0.5) -> mb.Pose:
    """骨の小刻みな震えと、あごのカタカタ(コマ番号から決まる揺らぎ。何度書き出しても同じ絵になる)."""
    i = round(f)
    jitter = (noise(i, 0, 11) * amount, 0.0, noise(i, 1, 11) * amount)
    jaw = max(pose.jaw, chatter * (0.5 + 0.5 * noise(i, 2, 11)))
    return replace(pose, head_off=mb.add(pose.head_off, jitter), jaw=jaw)


def idle_quirk(f: float, _t: float, pose: mb.Pose) -> mb.Pose:
    return rattle(f, pose)


def walk_quirk(f: float, t: float, pose: mb.Pose) -> mb.Pose:
    # 歩くたびに頭が左右へかくかく傾く(関節がゆるい)
    tilt = math.copysign(0.8, math.sin(2 * math.pi * t))
    return rattle(f, replace(pose, head_off=(tilt, 0.0, 0.0)))


def cackle(f: float, t: float, pose: mb.Pose) -> mb.Pose:
    """魔法の溜め: 頭をのけぞらせて、あごを大きく開け閉めして笑う."""
    if pose.orb <= 0.0:
        return pose
    laugh = abs(math.sin(f * math.pi * 0.75))
    return replace(pose, jaw=laugh, head_off=(0.0, -1.2 * t, 0.8 * t))


def head_pop(f: float, _t: float, pose: mb.Pose) -> mb.Pose:
    """被弾: 頭が首から浮き上がり、あごが外れかけて、戻ってくる."""
    lift = max(0.0, 1.0 - f / 3.0)
    return replace(pose, head_off=(0.0, -1.0 * lift, 3.0 * lift), jaw=lift)


# ---- 動作 ----

REST = mb.Pose(weapon=normalize((0.3, 0.6, -0.74)), jaw=0.0)
# 叩きつけ: 剣を頭上へ振りかぶって背を反らす → 前へ振り下ろす
CHOP_WIND = mb.Pose(
    bob=-1.0,
    lean=-10.0,
    hand_r=(6.0, -1.5, 31.0),
    hand_l=(-7.5, 4.0, 17.0),
    elbow_r=(9.0, -1.0, 26.0),
    weapon=normalize((0.1, -0.55, 0.83)),
    ankle_r=(3.5, -1.5, 3.0),
    ankle_l=(-3.5, 2.0, 3.0),
    stretch=1.06,
    jaw=1.0,
)
CHOP_HIT = mb.Pose(
    bob=-2.0,
    hip_drop=-1.0,
    lean=16.0,
    hand_r=(3.0, 10.0, 17.0),
    hand_l=(-7.5, -1.0, 15.0),
    weapon=normalize((0.05, 0.8, -0.6)),
    ankle_r=(3.5, 2.5, 3.0),
    ankle_l=(-3.5, -1.5, 3.0),
    stretch=0.9,
    trail=(0.0, -2.0, 1.0),
)
CHOP_THROUGH = replace(CHOP_HIT, hand_r=(3.0, 9.0, 16.0), weapon=normalize((0.1, 0.62, -0.78)), stretch=0.94)

CAST_CHARGE = replace(mb.CAST_CHARGE, weapon=REST.weapon)
CAST_RELEASE = replace(mb.CAST_RELEASE, weapon=REST.weapon)

MOTIONS: dict[str, mb.Motion] = {
    "idle": mb.Motion(RIG, lambda tm: mb.idle(tm, REST, sink=1.0, squash=0.03, quirk=idle_quirk)),
    "walk": mb.Motion(RIG, lambda tm: mb.walk(tm, REST, lean=4.0, squash=0.05, quirk=walk_quirk)),
    "attack": mb.Motion(RIG, lambda tm: mb.strike(tm, REST, CHOP_WIND, CHOP_HIT, CHOP_THROUGH)),
    "cast": mb.Motion(RIG, lambda tm: mb.cast(tm, REST, CAST_CHARGE, CAST_RELEASE, quirk=cackle)),
    "hit": mb.Motion(RIG, lambda tm: mb.hit(tm, REST, mb.HIT_RECOIL, quirk=head_pop)),
    "death": mb.Motion(RIG, lambda tm: mb.death(tm, REST, mb.DEATH_RECOIL, mb.DEATH_SLUMP)),
}
