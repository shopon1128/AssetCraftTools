"""プレイヤー「フードの見習い魔術師」: 蜂蜜色のボブ・先の垂れた青緑のフードと肩掛け・生成りのワンピース・星の杖.

かわいく見せるため頭を大きく(2頭身半)、動きは跳ねるように弾ませる。通常攻撃は杖の突き、魔法は杖を構えて溜める(溜めの光は属性ごとのエフェクトを杖の先に重ねる)。
寸法はローカル座標(x: 右手側 / y: 前 / z: 上、単位は画素)。動作の共通部分は md_body.py。
"""

from __future__ import annotations

import math
from dataclasses import replace

import md_body as mb
from sprite_api import (
    Ball,
    CellCanvas,
    Custom,
    Drawable,
    Frustum,
    Ribbon,
    SpherePatch,
    SphereStamp,
    SurfacePatch,
    Timing,
    TurnedFacing,
    Vec3,
    add,
    camera_turn_deg,
    depth,
    fill_ellipse,
    lit,
    normalize,
    project,
    tube,
    tuck,
)

PALETTE: dict[str, str] = {
    "K": "#1b1626",  # 輪郭
    "z": "rgba(0,0,0,0.35)",  # 足元の影
    "S": "#f6d8c0",  # 肌
    "s": "#dcae94",  # 肌の影
    "D": "#f4b860",  # 髪(蜂蜜色)
    "d": "#c88a3a",  # 髪の影
    "E": "#7a5ad0",  # 瞳(すみれ色)
    "X": "#ffffff",  # 目の光
    "M": "#f49aa0",  # 頬
    "m": "#a8485a",  # 口
    "H": "#3ba6b8",  # フード・肩掛け(青緑)
    "h": "#2b7a8c",  # フードの影・内側
    "B": "#f4ead6",  # ワンピース(生成り)
    "b": "#cdbb98",  # ワンピースの影
    "G": "#f0c050",  # 金の縁取り・房
    "P": "#3a3050",  # 靴下
    "F": "#7a5030",  # 靴・杖の柄
    "C": "#ff8ac8",  # 杖の星
    "c": "#d0509a",  # 杖の星の影
    "T": "rgba(255,236,250,0.85)",  # 突きの軌跡(新しい側)
    "t": "rgba(255,138,200,0.45)",  # 突きの軌跡(古い側)
    "Y": "rgba(108,200,212,0.45)",  # ステップの残像
    "V": "rgba(140,230,255,0.55)",  # 防御の障壁の縁
    "v": "rgba(140,230,255,0.18)",  # 防御の障壁の面
    "W": "#ffffff",  # 被弾の白い点滅
    "Q": "#ffc8ec",  # 消えていくときの光の粒
}

HEAD_Z = 32.0
HEAD_RADIUS = 11.5  # 頭を大きくして2頭身半にする(小さい頭は見下ろしのドット絵で大人びて見える)
# 肩は頭の球の下に出す。大きな頭は人の肩の高さ(z 24)まで下りるので、そこから腕を出すと腕の付け根が頭の中に入り、
# 手前の腕が頭と髪の上に描かれる(描く順は部品の中心の奥行きで決まるため)
SHOULDER_X = 6.0
SHOULDER_Z = 20.5
HAIR_COLORS = {"D", "d"}
HOOD_COLORS = {"H", "h"}
LOCK_BLEND = HAIR_COLORS | HOOD_COLORS | {"S", "s"}  # 横の房が輪郭線を引かずになじむ色
DRESS_RINGS = [(25.5, 5.0, 3.8), (20.0, 6.0, 4.4), (14.0, 7.8, 5.6), (8.5, 10.0, 7.4)]
CAPELET_RINGS = [(26.5, 6.8, 5.0), (22.0, 8.6, 6.4), (18.5, 9.6, 7.2)]
WAND_LENGTH = 7.0
STAR_RADIUS = 1.9
# 横向きでは顔の面(開口・前髪・目)が球の縁に来て、頭がフードの青一色に見える(真横の顔は球の縁の数画素にしか写らない)。
# 頭とその付き物(房・フードの先)だけをカメラ(画面の下)のほうへ振り、横向きでも顔が 3/4 見えるようにする
# (見下ろしのドット絵でよく使うごまかし。振る量の決め方は camera_turn_deg)
HEAD_TURN_MAX_DEG = 40.0

# 杖を前上に向けて胸の前で持つ(下へ垂らすより、魔法を使う人に見える)
REST = mb.Pose(
    hand_r=(7.5, 4.5, 15.0),
    hand_l=(-8.5, 2.0, 14.0),
    elbow_r=(9.0, 0.5, 18.5),
    weapon=normalize((0.25, 0.7, 0.67)),
)


# ---- 部品 ----


def head_frame(body: mb.Body) -> TurnedFacing:
    """頭とその付き物(房・フードの先)が使う、カメラのほうへ振った向き."""
    pivot = body.frame.world(body.head_local((0.0, 0.0, HEAD_Z)))
    return TurnedFacing(body.frame, pivot, camera_turn_deg(body.frame, HEAD_TURN_MAX_DEG))


def head(body: mb.Body) -> list[Drawable]:
    eyes = body.pose.eyes
    # 開口の中の髪(顔の横まで下りるボブ)→ 顔 → 前髪(ぎざぎざ)の順に重ねる
    bangs = [(-56, 40), (56, 40), (56, 8), (44, 18), (32, 6), (18, 16), (6, 4),
             (-8, 16), (-20, 5), (-34, 17), (-46, 6), (-56, 10)]  # fmt: skip
    patches = [
        SpherePatch(mb.ellipse(0, -4, 70, 56), "h"),
        SpherePatch(mb.ellipse(0, -8, 62, 50), "D", "d"),
        SpherePatch(mb.ellipse(0, -14, 46, 34), "S", "s"),
        SpherePatch(bangs, "D", "d"),
    ]
    stamps = [
        SphereStamp(20, -8, mb.pick_eye(eyes, "E")),
        SphereStamp(-20, -8, mb.pick_eye(eyes, "E")),
        SphereStamp(32, -22, mb.dot1("M")),
        SphereStamp(-32, -22, mb.dot1("M")),
        SphereStamp(0, -26, mb.dot1("m")),
    ]
    center = body.head_local((0.0, 0.0, HEAD_Z))
    turned = head_frame(body)
    skull = Ball(turned, center, body.r(HEAD_RADIUS), "H", "h", patches=patches, stamps=stamps)  # type: ignore[arg-type]
    return [skull, *locks(body, turned), *hood_tip(body, turned)]


def locks(body: mb.Body, turned: TurnedFacing) -> list[Drawable]:
    """フードの開口から下へはみ出す、ボブの両脇の房。少し遅れて揺れる."""
    parts: list[Drawable] = []
    sway = body.trail(0.3)
    for side in (1.0, -1.0):
        root = turned.turn_point(body.head((7.6 * side, 5.0, HEAD_Z - 6.5)))
        tip_local = add(body.head_local((8.2 * side, 4.6, HEAD_Z - 12.0)), sway, body.scale)
        tip = turned.turn_point(body.frame.world(tip_local))
        fill = lambda _z: ("D", "d")  # noqa: E731
        # 輪郭線は背景との境目だけに引く。顔・髪・フードの上に引くと、正面で目の横に黒い縦線が入って房が浮いて見える
        parts.append(Ribbon([root, tip], [body.r(2.4), body.r(1.6)], fill, outline_skip=LOCK_BLEND))
    return parts


def hood_tip(body: mb.Body, turned: TurnedFacing) -> list[Drawable]:
    """フードの垂れた先と金の房。先ほど大きく遅れる(頭が跳ねると、一拍おいてぴょこんと揺れる)."""
    base = turned.turn_point(body.head((0.0, -4.0, HEAD_Z + 7.5)))
    mid = turned.turn_point(body.frame.world(add(body.head_local((1.5, -8.5, HEAD_Z + 10.5)), body.trail(0.7), body.scale)))
    tip_local = add(body.head_local((3.5, -13.0, HEAD_Z + 7.0)), body.trail(1.4), body.scale)
    tip = turned.turn_point(body.frame.world(tip_local))
    fill = lambda _z: ("H", "h")  # noqa: E731
    return [
        Ribbon([base, mid, tip], [body.r(5.0), body.r(3.0), body.r(1.4)], fill, outline_skip=HOOD_COLORS),
        Ball(turned, add(tip_local, (0.0, 0.0, -1.0)), body.r(1.6), "G", None),  # type: ignore[arg-type]
    ]


def dress(body: mb.Body) -> Drawable:
    # 裾は床に着いたまま沈まないので(grounded_rings)、縁取りの高さも bob で動かさない
    hem = SurfacePatch([(-180, 10.0), (180, 10.0), (180, 8.5), (-180, 8.5)], "G")
    sway = body.cloth_sway(DRESS_RINGS[0][0], DRESS_RINGS[-1][0], 0.6)
    return Frustum(body.frame, body.grounded_rings(DRESS_RINGS), lit("B", "b"), sway=sway, patches=[hem])


def capelet(body: mb.Body) -> Drawable:
    bob = body.pose.bob
    trim = SurfacePatch([(-180, 19.8 + bob), (180, 19.8 + bob), (180, 18.5 + bob), (-180, 18.5 + bob)], "G")
    sway = body.cloth_sway(CAPELET_RINGS[0][0], CAPELET_RINGS[-1][0], 0.8)
    return Frustum(body.frame, body.rings(CAPELET_RINGS), lit("H", "h"), sway=sway, patches=[trim])


def wand_tip_local(body: mb.Body) -> Vec3:
    return add(body.pose.hand_r, body.pose.weapon, WAND_LENGTH)


def wand(body: mb.Body) -> list[Drawable]:
    h, d = body.pose.hand_r, body.pose.weapon
    tip = wand_tip_local(body)
    star = Ball(body.frame, body.up_local(add(tip, d, 0.8)), body.r(STAR_RADIUS), "C", "c", bias=0.3)
    return [tube(body.up(add(h, d, -2.0)), body.up(tip), body.r(0.9), body.r(0.7), "F"), star]


def tip_sparkle(body: mb.Body) -> list[Drawable]:
    """突きが当たる瞬間の、杖の先の十字の閃き(fx の強さで長さを変える)。光を溜めている間は出さない."""
    if body.pose.fx <= 0.0 or body.pose.orb > 0.0:
        return []
    tip = body.up(add(wand_tip_local(body), body.pose.weapon, 1.5))
    return [mb.sparkle(tip, 1.0 + 2.0 * body.pose.fx, "X", "C")]


CAST_AHEAD = 2.5  # 溜めの光を、杖の先の星から杖の向きへ離す距離


def cast_point(direction: int, pose: mb.Pose) -> Vec3:
    """魔法の光を溜める点: 杖の先の星の少し先."""
    body = mb.Body(direction, pose)
    return body.up(add(wand_tip_local(body), pose.weapon, CAST_AHEAD))


BARRIER_RX = 12.0
BARRIER_RY = 14.0
BARRIER_RIM = 1.6
BARRIER_SIDE_MIN = 0.3  # 真横を向いたときの障壁の幅の割合(0 にすると線になって見えない)


def barrier(body: mb.Body) -> list[Drawable]:
    """防御の障壁: 体の前に立つ半透明の楕円。横向きでは薄く見える。fx で脈打つ."""
    if body.pose.fx <= 0.0:
        return []
    center = body.up((0.0, 10.0, 18.0))
    side = abs(body.frame.dir((1.0, 0.0, 0.0))[0])
    pulse = body.pose.fx

    def draw(cv: CellCanvas) -> None:
        sx, sy = project(center)
        rx = body.r(BARRIER_RX) * max(BARRIER_SIDE_MIN, side) * pulse
        ry = body.r(BARRIER_RY) * pulse
        outer = fill_ellipse(sx, sy, rx, ry, cv.fill_bounds)
        inner = fill_ellipse(sx, sy, rx - BARRIER_RIM, ry - BARRIER_RIM, cv.fill_bounds)
        cv.blend(inner, lambda _x, _y: "v")
        cv.blend(outer - inner, lambda _x, _y: "V")

    return [Custom(draw, depth(center))]


def core(body: mb.Body) -> list[Drawable]:
    parts: list[Drawable] = [mb.shadow(body, 10.5, 2.2)]
    skirt = dress(body)
    parts.extend(tuck(mb.legs(body, "P", None, "F", radius=1.7, boot_radius=2.2, hip_x=3.0), skirt))
    parts.append(skirt)
    sleeve = dict(radii=(1.9, 1.8, 1.9), shoulder_x=SHOULDER_X, shoulder_z=SHOULDER_Z)
    parts.extend(mb.arm(body, True, "B", "b", **sleeve))  # type: ignore[arg-type]
    parts.extend(wand(body))
    parts.append(mb.hand(body, True, "S", "s", radius=1.8))
    parts.extend(mb.arm(body, False, "B", "b", **sleeve))  # type: ignore[arg-type]
    parts.append(mb.hand(body, False, "S", "s", radius=1.8))
    parts.append(capelet(body))
    parts.extend(head(body))
    return parts


# pose.fx の意味は動作ごとに違う(閃きの強さ・溜めの進み具合・障壁の脈打ち)ので、演出は build を分けて足す


def build(direction: int, pose: mb.Pose) -> list[Drawable]:
    body = mb.Body(direction, pose)
    return core(body) + tip_sparkle(body)


def build_guard(direction: int, pose: mb.Pose) -> list[Drawable]:
    body = mb.Body(direction, pose)
    return core(body) + barrier(body)


def wand_trail_segment(direction: int, pose: mb.Pose) -> tuple[Vec3, Vec3]:
    """突きの軌跡: 杖の先の上下に幅を持たせた線。まっすぐ突くと杖の通り道は面にならないので、先の点を帯にする."""
    body = mb.Body(direction, pose)
    tip = wand_tip_local(body)
    return body.up(add(tip, (0.0, 0.0, -1.3))), body.up(add(tip, (0.0, 0.0, 1.3)))


RIG = mb.humanoid_rig(
    build,
    mb.disperse_fade(rise=11.0, spread=4.0, color="Q", seed=7),  # 光の粒になって、ふわっと上へほどける
    segment=wand_trail_segment,
    head_z=HEAD_Z,
    trail_color=lambda age: "T" if age > 0.5 else "t",
    ghost_key="Y",
    flash_key="W",
    follow_stiffness=0.3,
    follow_damping=0.22,
    follow_gain=1.6,
    cast_point=cast_point,
)


# ---- 動作 ----

# 突き: 杖を胸元へ引いて縮こまる → 体ごと伸びて前へ突く
THRUST_WIND = mb.Pose(
    bob=-1.5,
    lean=-8.0,
    hand_r=(6.0, -1.5, 18.5),
    hand_l=(-7.5, 4.0, 15.0),
    elbow_r=(9.5, -2.5, 19.0),
    weapon=normalize((0.1, 0.6, 0.8)),
    ankle_r=(3.0, -1.0, 3.0),
    ankle_l=(-3.0, 1.5, 3.0),
    stretch=0.9,
    head_off=(0.0, -0.5, -0.5),
)
THRUST_HIT = mb.Pose(
    bob=0.5,
    lean=14.0,
    hand_r=(3.5, 13.0, 21.0),
    hand_l=(-8.5, -2.0, 15.5),
    weapon=normalize((0.0, 1.0, 0.12)),
    ankle_r=(3.0, 2.5, 3.0),
    ankle_l=(-3.0, -2.0, 4.0),
    stretch=1.1,
    trail=(0.0, -2.5, 0.5),
    fx=1.0,
)
THRUST_HOLD = replace(THRUST_HIT, hand_r=(3.5, 12.0, 20.5), stretch=1.02, fx=0.4)

# 魔法: 両手で杖を立てて光を溜める → 杖を前へ倒して放つ(反動でのけぞる)
CAST_CHARGE = mb.Pose(
    bob=-1.0,
    lean=2.0,
    # 杖は胸の前で前へ傾ける。立てると、杖の先の光が正面で顔に重なる
    hand_r=(2.5, 8.5, 16.5),
    hand_l=(-1.5, 8.5, 15.0),
    weapon=normalize((0.05, 0.75, 0.66)),
    ankle_r=(3.5, 1.0, 3.0),
    ankle_l=(-3.5, -0.5, 3.0),
    stretch=0.95,
    orb=mb.CHARGING,
)
CAST_RELEASE = replace(
    CAST_CHARGE,
    bob=0.5,
    lean=-6.0,
    hand_r=(2.5, 11.0, 22.0),
    hand_l=(-2.0, 10.0, 20.0),
    weapon=normalize((0.0, 0.9, 0.42)),
    stretch=1.08,
    trail=(0.0, -2.0, 0.5),
    orb=0.0,
    fx=1.0,
)

# 防御: 杖を横にして体の前に掲げ、障壁を張る
GUARD = mb.Pose(
    bob=-1.0,
    hip_drop=-0.5,
    lean=4.0,
    hand_r=(5.0, 8.5, 20.0),
    hand_l=(-4.5, 8.5, 19.0),
    elbow_r=(8.5, 3.5, 18.5),
    elbow_l=(-8.0, 3.5, 18.0),
    weapon=normalize((-0.95, 0.15, 0.3)),
    ankle_r=(4.0, 1.0, 3.0),
    ankle_l=(-4.0, -0.5, 3.0),
    eyes="open",
    stretch=0.97,
    fx=1.0,
)
GUARD_PULSE = 0.06  # 障壁の脈打ち(大きさの割合)

# ステップ: ぎゅっと縮む → 伸びて前へ跳ぶ(残像) → つぶれて着地
STEP_CROUCH = mb.Pose(bob=-2.5, hip_drop=-1.0, lean=12.0, hand_r=(8.0, 0.5, 14.0), hand_l=(-8.0, 0.0, 13.0), weapon=normalize((0.3, -0.4, 0.86)), stretch=0.84)
STEP_DASH = mb.Pose(
    root=(0.0, 0.0, 2.0),
    lean=20.0,
    hand_r=(8.0, -3.0, 17.0),
    hand_l=(-8.0, -2.5, 16.0),
    weapon=normalize((0.3, -0.7, 0.6)),
    ankle_r=(3.0, 2.5, 4.5),
    ankle_l=(-3.0, -3.5, 5.5),
    trail=(0.0, -5.0, 1.5),
    stretch=1.12,
)
STEP_LAND = mb.Pose(bob=-2.0, hip_drop=-1.0, lean=6.0, ankle_r=(3.5, 1.5, 3.0), ankle_l=(-3.5, -1.0, 3.0), trail=(0.0, -2.0, 0.5), stretch=0.86, weapon=REST.weapon, hand_r=REST.hand_r, elbow_r=REST.elbow_r)
STEP_GHOSTS = ((0.6, (0.0, -4.0, 0.0)), (1.2, (0.0, -8.0, 0.0)))  # (何コマ前のポーズか, 後ろへのずらし)

HIT_RECOIL = replace(mb.HIT_RECOIL, hand_r=(9.5, 1.0, 18.0), weapon=normalize((0.5, 0.3, 0.8)), head_off=(0.0, -1.0, 0.5))

# 倒れる: ぺたんと座り込み、杖が手から傾く
DEATH_RECOIL = replace(mb.DEATH_RECOIL, hand_r=(9.5, 1.0, 18.0), weapon=normalize((0.5, 0.3, 0.8)))
DEATH_SLUMP = mb.Pose(
    bob=-6.5,
    hip_drop=-5.0,
    lean=10.0,
    hand_r=(5.0, 6.0, 15.5),
    hand_l=(-4.5, 6.0, 15.0),
    weapon=normalize((0.75, 0.55, -0.35)),
    ankle_r=(5.0, 4.0, 2.0),
    ankle_l=(-5.0, 4.0, 2.0),
    trail=(0.0, 1.0, -1.0),
    eyes="closed",
    stretch=0.92,
    head_off=(0.0, 0.5, -1.0),
)


def idle_quirk(_f: float, t: float, pose: mb.Pose) -> mb.Pose:
    """首を小さく左右へかしげ、杖の先をゆらす(待っている間も楽しそうに見せる)."""
    tilt = math.sin(2 * math.pi * t)
    return replace(pose, head_off=(0.5 * tilt, 0.0, 0.0), weapon=normalize(add(pose.weapon, (0.12 * tilt, 0.0, 0.0))))


def guard_action(timing: Timing) -> mb.Action[mb.Pose]:
    n = timing.frames()

    def pose_at(f: float) -> mb.Pose:
        w = math.sin(2 * math.pi * f / n)
        return replace(GUARD, bob=GUARD.bob - 0.5 * (1 - w), fx=1.0 + GUARD_PULSE * w)

    return mb.Action(pose_at)


def step_action(timing: Timing) -> mb.Action[mb.Pose]:
    s = mb.phase_starts(timing)
    keys = [
        (0.0, STEP_CROUCH, mb.smooth),
        (float(s["dash"]), STEP_DASH, mb.ease_out),
        (float(s["land"] - 1), replace(STEP_DASH, root=(0.0, 0.0, 1.0), stretch=1.05), mb.smooth),
        (float(s["land"]), STEP_LAND, lambda k: k),
        (float(s["end"]), REST, mb.back_k),
    ]
    return mb.Action(lambda f: mb.keyed(f, keys, mb.mix), ghost_phases=("dash",), ghosts=STEP_GHOSTS)


GUARD_RIG = replace(RIG, build=build_guard)

MOTIONS: dict[str, mb.Motion] = {
    "idle": mb.Motion(RIG, lambda tm: mb.idle(tm, REST, sink=1.2, squash=0.05, quirk=idle_quirk)),
    "walk": mb.Motion(RIG, lambda tm: mb.walk(tm, REST, stride=0.9, lean=5.0, hop=1.5, sink=0.8, squash=0.07, arm_swing=2.0)),
    "attack": mb.Motion(RIG, lambda tm: mb.strike(tm, REST, THRUST_WIND, THRUST_HIT, THRUST_HOLD)),
    "cast": mb.Motion(RIG, lambda tm: mb.cast(tm, REST, CAST_CHARGE, CAST_RELEASE)),
    "guard": mb.Motion(GUARD_RIG, guard_action),
    "step": mb.Motion(RIG, step_action),
    "hit": mb.Motion(RIG, lambda tm: mb.hit(tm, REST, HIT_RECOIL)),
    "death": mb.Motion(RIG, lambda tm: mb.death(tm, REST, DEATH_RECOIL, DEATH_SLUMP)),
}
