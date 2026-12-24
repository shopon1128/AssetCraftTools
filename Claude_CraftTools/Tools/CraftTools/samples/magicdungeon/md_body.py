"""MagicDungeon のキャラの共通部分: ポーズ・体の座標変換・よく使う部品・動作の組み立て(軌跡・残像・白い点滅・消え方・揺れもの).

動作の作り方(手本 samples/gradient から変えたところ):
    - 動作は「コマ(小数) → ポーズ」の関数(Action.pose_at)。キーポーズの間を区間ごとのイージングでつなぐ(keyed)。
      どの区間も smooth でつなぐと、溜めも勢いも同じ速さの変化になって機械的に見えるため
    - 振り(strike)の区間は、前のコマから今のコマまでの武器の通り道を軌跡として描く(Action.smear)
    - 揺れもの(髪・フードの先・マント・尾)は、動作の全コマを通してばねで体を遅れて追わせる(Rig.follow_*)
    - 白い点滅・残像・種族ごとの消え方は、コマごとに部品へ足す(assemble)
寸法はローカル座標(x: 右手側 / y: 前 / z: 上、単位は画素)で、人間大のキャラ(身長 約45px)を基準に書く。
ボスは Body の scale で同じポーズを大きくする。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable, Generic, TypeVar

from sprite_api import (
    ANCHOR,
    OUTLINE,
    Afterimage,
    Ball,
    CanvasSpec,
    CellCanvas,
    Custom,
    Drawable,
    Facing,
    Ground,
    Point,
    Ribbon,
    Rows,
    SweptTrail,
    Timing,
    Vec3,
    add,
    depth,
    ease_out,
    ease_out_back,
    fill_ellipse,
    guard_axis,
    lerp,
    lerp_vec,
    mix_fields,
    normalize,
    project,
    smooth,
    spring_track_vec,
    tube,
)

# ---- 体の寸法(人間大) ----
HIP_Z = 10.0
SHOULDER_R: Vec3 = (7.0, 0.5, 24.0)
SHOULDER_L: Vec3 = (-7.0, 0.5, 24.0)

# ---- 待機のポーズ ----
HAND_R_REST: Vec3 = (9.5, 2.5, 14.5)
HAND_L_REST: Vec3 = (-9.0, 2.0, 13.5)
ANKLE_R_REST: Vec3 = (3.5, 0.3, 3.0)
ANKLE_L_REST: Vec3 = (-3.5, 0.3, 3.0)
# 武器は前下へ構える。真下へ垂らすと、南東を向いたとき剣先がコマの下端で切れる(craft-sprite の落とし穴)
WEAPON_REST: Vec3 = normalize((0.3, 0.6, -0.74))

# ---- キャンバス ----
CHARACTER_CANVAS = CanvasSpec()  # 64×64・足元 (32, 58)
# ボス用(この手本の3体は使わない。大きな体を描くときの例として残す)は 112×112。足元を下寄りの中央 (56, 96) に置き、部品がキャンバス全体まで塗るようにする。
# 1.5 倍前後に大きくした体で武器を振っても端に届かない大きさ。足元の下に 16px 空けるのは、
# 叩きつけの土煙・崩れた岩・こぼれる砂・手前へ振り下ろす剣が足元より下(画面の手前)へ広がるため
BOSS_CANVAS = CanvasSpec(112, 112, (24, 38), fill_to_canvas=True)

SHADOW_KEY = "z"
SHADOW_SHRINK_PER_PX = 0.05  # 浮いた高さ 1px ごとに影を縮める割合
SHADOW_MIN = 0.55
SMEAR_STEPS = 5  # 軌跡を作るとき、前のコマから今のコマまでを何分割して武器の位置を取るか
SMEAR_SPAN = 1.0  # 軌跡を何コマ前から伸ばすか


@dataclass(frozen=True)
class Pose:
    """ある瞬間の姿勢。手・足首の位置と武器の向きはローカル座標(前傾をかける前)."""

    root: Vec3 = (0.0, 0.0, 0.0)  # 体全体のずれ(跳ぶ・浮く・のけぞって下がる)
    bob: float = 0.0  # 上半身の上下(負で沈む)
    hip_drop: float = 0.0  # 腰の沈み(膝を曲げる)
    lean: float = 0.0  # 前傾の角度(度)。負でのけぞる
    hand_r: Vec3 = HAND_R_REST
    hand_l: Vec3 = HAND_L_REST
    elbow_r: Vec3 | None = None  # None なら肩と手の中点(まっすぐな腕)
    elbow_l: Vec3 | None = None
    weapon: Vec3 = WEAPON_REST  # 右手の武器の先の向き
    ankle_r: Vec3 = ANKLE_R_REST
    ankle_l: Vec3 = ANKLE_L_REST
    trail: Vec3 = (0.0, 0.0, 0.0)  # 布(マント・裾)を意図してなびかせる向きと量
    eyes: str = "open"  # open / closed / hurt
    # 魔法を溜めている間は CHARGING、それ以外は 0(種族の癖の切り替えに使う)。光そのものはキャラの絵に描かず、
    # 属性ごとのエフェクトを Unity で詠唱の点(一覧の castPoints)に重ねる(魔法は抽選で、キャラと色が決まらないため)
    orb: float = 0.0
    stretch: float = 1.0  # 体の伸び縮み(1 より大きいと縦に伸びて細く、小さいとつぶれて太る)
    lag: Vec3 = (0.0, 0.0, 0.0)  # 揺れものの遅れ(ばねで計算して入れる。手で書かない)
    head_off: Vec3 = (0.0, 0.0, 0.0)  # 頭だけのずれ(骨の頭が跳ねる、首をかしげる)
    jaw: float = 0.0  # 口・あごの開き(0〜1)
    fx: float = 0.0  # キャラごとの演出の強さ(杖の先の閃き・着地の土煙など)
    glow: float = 1.0  # 光る目・紋の明るさ(0〜1。点滅に使う)


REST = Pose()


def elbow(pose: Pose, right: bool) -> Vec3:
    """肘の位置。指定が無ければ肩と手の中点(まっすぐな腕)."""
    chosen = pose.elbow_r if right else pose.elbow_l
    if chosen is not None:
        return chosen
    shoulder, hand = (SHOULDER_R, pose.hand_r) if right else (SHOULDER_L, pose.hand_l)
    return lerp_vec(shoulder, hand, 0.5)


def mix(a: Pose, b: Pose, t: float) -> Pose:
    return mix_fields(a, b, t, lambda p, name: elbow(p, name == "elbow_r"), frozenset({"weapon"}))


class Body:
    """ポーズを当てはめた体。上半身の点に前傾と上下の動きをかけ、scale 倍してワールド座標に直す."""

    def __init__(self, direction: int, pose: Pose, scale: float = 1.0) -> None:
        self.pose = pose
        self.scale = scale
        base = Facing(direction)
        offset = base.dir(tuple(c * scale for c in pose.root))  # type: ignore[arg-type]
        self.frame = Facing(direction, offset, pose.stretch)
        self._tan = math.tan(math.radians(pose.lean))

    def lean_y(self, z: float) -> float:
        return (z - HIP_Z) * self._tan

    def r(self, radius: float) -> float:
        return radius * self.scale

    def up_local(self, p: Vec3) -> Vec3:
        """上半身の点(前傾と上下の動きをかけ、scale 倍)をローカル座標で."""
        x, y, z = p
        s = self.scale
        return (x * s, (y + self.lean_y(z)) * s, (z + self.pose.bob) * s)

    def up(self, p: Vec3) -> Vec3:
        return self.frame.world(self.up_local(p))

    def head_local(self, p: Vec3) -> Vec3:
        """頭まわりの点。上半身の動きに、頭だけのずれ(head_off)を足す."""
        return self.up_local(add(p, self.pose.head_off))

    def head(self, p: Vec3) -> Vec3:
        return self.frame.world(self.head_local(p))

    def low(self, p: Vec3) -> Vec3:
        """下半身の点(前傾をかけない)."""
        s = self.scale
        return self.frame.world((p[0] * s, p[1] * s, p[2] * s))

    def trail(self, amount: float) -> Vec3:
        """揺れもの(先へ行くほど amount を大きく渡す)のずれ。意図したなびき(trail)と、ばねの遅れ(lag)の和."""
        tx, ty, tz = self.pose.trail
        lx, ly, lz = self.pose.lag
        return ((tx + lx) * amount, (ty + ly) * amount, (tz + lz) * amount)

    def rings(self, rings: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
        """筒の輪(高さ・左右・前後の半径)に上下の動きと scale をかける."""
        s = self.scale
        return [((z + self.pose.bob) * s, rx * s, ry * s) for z, rx, ry in rings]

    def grounded_rings(self, rings: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
        """裾が床に着いたまま、上ほど上半身と一緒に沈む筒の輪(ローブ・マント・竜巻)。全部を沈めると裾が床の下へ抜ける."""
        top, hem = rings[0][0], rings[-1][0]
        bob, s = self.pose.bob, self.scale
        return [((z + bob * (z - hem) / (top - hem)) * s, rx * s, ry * s) for z, rx, ry in rings]

    def cloth_sway(self, top_z: float, bottom_z: float, gain: float = 1.0) -> Callable[[float], tuple[float, float]]:
        """布の揺れ(高さ → ローカルの x, y)。上端は体に固定し、裾ほど大きくなびく。高さは scale 済みの値で受ける."""
        s = self.scale

        def sway(z: float) -> tuple[float, float]:
            k = max(0.0, min(1.0, (top_z * s - z) / ((top_z - bottom_z) * s)))
            tx, ty, _ = self.trail(gain)
            return (tx * k * s, (self.lean_y(z / s) + ty * k) * s)

        return sway


# ---- よく使う部品 ----


def shadow(body: Body, rx: float = 12.0, ry: float = 2.4) -> Drawable:
    """足元の影。跳んだり浮いたりした高さだけ小さくする(高さが影との距離で読める)."""
    k = max(SHADOW_MIN, 1.0 - max(0.0, body.pose.root[2]) * SHADOW_SHRINK_PER_PX)
    return Ground(body.r(rx * k), body.r(ry * k), SHADOW_KEY)


def legs(body: Body, pants: str, pants_shade: str | None, boot: str, radius: float = 2.0, boot_radius: float = 2.5, hip_x: float = 3.5) -> list[Drawable]:
    parts: list[Drawable] = []
    pose = body.pose
    for side, ankle in ((1, pose.ankle_r), (-1, pose.ankle_l)):
        hip = (hip_x * side, 0.0, HIP_Z + pose.hip_drop)
        shin = (ankle[0], ankle[1] - 0.3, ankle[2] + 1.0)
        toe = (ankle[0], ankle[1] + 0.9, ankle[2] - 1.5)
        parts.append(tube(body.low(hip), body.low(shin), body.r(radius), body.r(radius), pants, pants_shade))
        parts.append(tube(body.low(ankle), body.low(toe), body.r(boot_radius), body.r(boot_radius), boot))
    return parts


def arm(
    body: Body,
    right: bool,
    color: str,
    shade: str | None = None,
    radii: tuple[float, float, float] = (2.0, 1.9, 1.8),
    wrist_gap: float = 1.6,
    outline_skip: set[str] | None = None,
    shoulder_x: float | None = None,
    shoulder_z: float | None = None,
) -> list[Drawable]:
    """肩 → 肘 → 手首の袖。肘を曲げる姿勢では上腕と前腕を別の部品にする(1部品だと奥行きが肩寄りに平均され、前に出した前腕が胴に隠れる).

    shoulder_x・shoulder_z は肩幅の広い体・肩の盛り上がった体(ゴーレムなど)の肩の位置(右肩の値。左は x の符号を反転する)。
    """
    pose = body.pose
    shoulder = SHOULDER_R if right else SHOULDER_L
    if shoulder_x is not None:
        shoulder = (shoulder_x if right else -shoulder_x, shoulder[1], shoulder[2])
    if shoulder_z is not None:
        shoulder = (shoulder[0], shoulder[1], shoulder_z)
    hand_p = pose.hand_r if right else pose.hand_l
    bent = (pose.elbow_r if right else pose.elbow_l) is not None
    joint = elbow(pose, right)
    up_dir = normalize((joint[0] - hand_p[0], joint[1] - hand_p[1], joint[2] - hand_p[2]))
    wrist = add(hand_p, up_dir, wrist_gap)
    pts = [body.up(shoulder), body.up(joint), body.up(wrist)]
    rr = [body.r(r) for r in radii]
    fill = lambda _z: (color, shade)  # noqa: E731
    if not bent:
        return [Ribbon(pts, rr, fill, outline_skip=outline_skip)]
    return [Ribbon(pts[:2], rr[:2], fill, outline_skip=outline_skip), Ribbon(pts[1:], rr[1:], fill, outline_skip=outline_skip)]


def hand(body: Body, right: bool, color: str, shade: str | None, radius: float = 2.0, bias: float = 0.5) -> Drawable:
    p = body.pose.hand_r if right else body.pose.hand_l
    return Ball(body.frame, body.up_local(p), body.r(radius), color, shade, bias=bias)


GRIP_BACK = 3.0  # 柄の、手より後ろへ出る長さ
BLADE_FROM = 3.0  # 手から刀身の付け根まで
GUARD_AT = 2.5  # 手から鍔まで


def blade_segment(body: Body, length: float) -> tuple[Vec3, Vec3]:
    """右手の刀身の付け根と先(ワールド座標)。振りの軌跡はこの2点の通り道."""
    h, d = body.pose.hand_r, body.pose.weapon
    return body.up(add(h, d, BLADE_FROM)), body.up(add(h, d, BLADE_FROM + length))


def sword(body: Body, length: float, grip: str, blade: str, blade_shade: str, guard: str, guard_half: float = 2.5, width: float = 1.3) -> list[Drawable]:
    """右手に持つ剣。柄・刀身・鍔の3部品."""
    d = body.pose.weapon
    h = body.pose.hand_r
    g = add(h, d, GUARD_AT)
    axis = guard_axis(d)
    base, tip = blade_segment(body, length)
    return [
        tube(body.up(add(h, d, -GRIP_BACK)), body.up(h), body.r(1.1), body.r(0.8), grip),
        tube(base, tip, body.r(width), body.r(0.4), blade, blade_shade),
        tube(body.up(add(g, axis, -guard_half)), body.up(add(g, axis, guard_half)), body.r(0.9), body.r(0.9), guard),
    ]


def ellipse(cx: float, cy: float, rx: float, ry: float, n: int = 20) -> list[Point]:
    """(方位角, 仰角) の空間での楕円。顔やフードの開口の形に使う."""
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def pick_eye(eyes: str, iris: str, white: str = "X") -> Callable[[float, bool], tuple[Rows, Point]]:
    """横向きに近いほど目を細くする。痛がるときは「><」、閉じるときは横線."""

    def pick(facing: float, left: bool) -> tuple[Rows, Point]:
        if eyes == "closed":
            return ["..", "KK"], (1.0, 1.0)
        if eyes == "hurt":
            return (["K.", ".K", "K."] if left else [".K", "K.", ".K"]), (1.0, 1.0)
        if facing < 0.75:
            return ["K", iris, iris], (0.5, 1.0)
        return ["KK", white + iris, iris + iris], (1.0, 1.0)

    return pick


def glow_eye(color: str) -> Callable[[float, bool], tuple[Rows, Point]]:
    """魔物の光る目。正面寄りは2画素、横向きは1画素."""

    def pick(facing: float, _left: bool) -> tuple[Rows, Point]:
        if facing < 0.75:
            return [color], (0.5, 0.5)
        return [color + color], (1.0, 0.5)

    return pick


def dot1(color: str) -> Callable[[float, bool], tuple[Rows, Point]]:
    return lambda _f, _l: ([color], (0.5, 0.5))


ORB_AHEAD = 3.0  # 溜めの光を、左手の中心から前へ離す距離


def hand_cast_point(body: Body) -> Vec3:
    """左手の先の、魔法の光を溜める点(空間)."""
    hx, hy, hz = body.pose.hand_l
    return body.up((hx, hy + ORB_AHEAD, hz))


def hand_cast(scale: float = 1.0) -> Callable[[int, Pose], Vec3]:
    """Rig.cast_point に渡す、左手の先で溜めるキャラの詠唱の点."""
    return lambda direction, p: hand_cast_point(Body(direction, p, scale))


def sparkle(center: Vec3, size: float, core: str, ray: str) -> Drawable:
    """十字の閃き(白い芯 + 4本の光の筋)。size は筋の長さ(画素)."""

    def draw(cv: CellCanvas) -> None:
        sx, sy = project(center)
        cx, cy = round(sx), round(sy)
        reach = max(1, round(size))
        for k in range(1, reach + 1):
            for dx, dy in ((k, 0), (-k, 0), (0, k), (0, -k)):
                cv.put(cx + dx, cy + dy, ray)
        cv.put(cx, cy, core)

    return Custom(draw, depth(center) + 1.0)


# ---- 動作の組み立て ----

P = TypeVar("P")


def phase_starts(timing: Timing) -> dict[str, int]:
    """区切りの名前 → 始まりのコマ。"end" は最後のコマ."""
    starts: dict[str, int] = {}
    at = 0
    for name, count in timing.phases():
        starts[name] = at
        at += count
    starts["end"] = timing.frames() - 1
    return starts


def phase_of(timing: Timing, frame: int) -> str:
    at = 0
    for name, count in timing.phases():
        if frame < at + count:
            return name
        at += count
    return ""


Ease = Callable[[float], float]


def keyed(f: float, keys: list[tuple[float, P, Ease]], mixer: Callable[[P, P, float], P]) -> P:
    """キーポーズ (コマ, ポーズ, そのキーへ向かう区間のイージング) の間をつなぐ.

    blend_keys と違い、区間ごとにイージングを選べる(溜めはゆっくり・振りは急に・戻りは行き過ぎて戻る)。
    """
    if f <= keys[0][0]:
        return keys[0][1]
    for (f0, p0, _e0), (f1, p1, e1) in zip(keys, keys[1:]):
        if f <= f1:
            if f1 == f0:
                return p1
            return mixer(p0, p1, e1((f - f0) / (f1 - f0)))
    return keys[-1][1]


@dataclass(frozen=True)
class Action(Generic[P]):
    """1つの動作。pose_at(コマ) がポーズを返す。そのほかは、コマごとに足す演出の指定."""

    pose_at: Callable[[float], P]
    smear: tuple[str, ...] = ()  # 武器の軌跡を描く区切り
    ghost_phases: tuple[str, ...] = ()  # 残像を出す区切り
    ghosts: tuple[tuple[float, Vec3], ...] = ()  # 残像ごとの (何コマ前のポーズか, ローカルのずらし)
    flash: tuple[int, ...] = ()  # 白く光らせるコマ
    fade: str = ""  # 種族ごとの消え方をする区切り
    follow: bool = True  # 揺れものをばねで遅らせるか


@dataclass(frozen=True)
class Rig(Generic[P]):
    """キャラ1体の、ポーズから絵を作る方法と、演出の色・揺れものの硬さ."""

    build: Callable[[int, P], list[Drawable]]
    mixer: Callable[[P, P, float], P]
    anchor: Callable[[P], Vec3]  # 揺れものが追う体の点(ローカル)
    with_lag: Callable[[P, Vec3], P]
    with_root: Callable[[P, Vec3], P]  # 残像をずらすときに使う
    fade_fx: Callable[[CellCanvas, float], None]  # 消え方(描き終えたキャンバスと進み具合)
    segment: Callable[[int, P], tuple[Vec3, Vec3]] | None = None  # 武器の (付け根, 先)
    trail_color: Callable[[float], str] = lambda _age: "X"
    ghost_key: str = "X"
    flash_key: str = "X"
    follow_stiffness: float = 0.35
    follow_damping: float = 0.25
    follow_gain: float = 1.0
    follow_max: float = 3.0  # 遅れの長さの上限(画素)。素早い突きや跳びで、揺れものが体から離れて伸びすぎないように
    cast_point: Callable[[int, P], Vec3] | None = None  # (向き, ポーズ) → 魔法の光を溜める点(空間)


def clamp_lag(follow: Vec3, target: Vec3, gain: float, limit: float) -> Vec3:
    lag = tuple((f - t) * gain for f, t in zip(follow, target))
    length = math.sqrt(sum(c * c for c in lag))
    k = limit / length if length > limit else 1.0
    return (lag[0] * k, lag[1] * k, lag[2] * k)


@dataclass(frozen=True)
class FrameSpec(Generic[P]):
    pose: P
    smear: tuple[P, ...] = ()
    ghosts: tuple[P, ...] = ()
    flash: bool = False
    fade: float = 0.0


def frame_specs(rig: Rig[P], action: Action[P], timing: Timing) -> list[FrameSpec[P]]:
    """動作の全コマの指定。揺れものは全コマを通してばねで計算する(1コマずつでは遅れが作れない)."""
    count = timing.frames()
    poses = [action.pose_at(float(i)) for i in range(count)]
    if action.follow:
        targets = [rig.anchor(p) for p in poses]
        follow = spring_track_vec(targets, rig.follow_stiffness, rig.follow_damping, timing.loop)
        poses = [rig.with_lag(p, clamp_lag(f, t, rig.follow_gain, rig.follow_max)) for p, f, t in zip(poses, follow, targets)]
    starts = phase_starts(timing)
    specs: list[FrameSpec[P]] = []
    for i, pose in enumerate(poses):
        phase = phase_of(timing, i)
        smear: tuple[P, ...] = ()
        if phase in action.smear:
            smear = tuple(action.pose_at(i - SMEAR_SPAN + SMEAR_SPAN * k / SMEAR_STEPS) for k in range(SMEAR_STEPS + 1))
        ghosts: tuple[P, ...] = ()
        if phase in action.ghost_phases:
            ghosts = tuple(rig.with_root(action.pose_at(i - back), shift) for back, shift in action.ghosts)
        fade = 0.0
        if action.fade and phase == action.fade:
            first = starts[action.fade]
            # 最後のコマでも消えきらずに粒が少し残るよう、1 の手前で止める(空のコマは検査で不合格になり、消えた瞬間も読めない)
            span = max(1, count - first) + 1
            fade = (i - first + 1) / span
        specs.append(FrameSpec(pose, smear, ghosts, i in action.flash, fade))
    return specs


def assemble(rig: Rig[P], direction: int, spec: FrameSpec[P]) -> list[Drawable]:
    """1コマの部品: 体 + 軌跡 + 残像 + 白い点滅 + 消え方."""
    parts = rig.build(direction, spec.pose)
    if spec.smear and rig.segment is not None:
        segments = [rig.segment(direction, p) for p in spec.smear]
        parts.append(SweptTrail(segments, rig.trail_color))
    for ghost in spec.ghosts:
        body_only = [p for p in rig.build(direction, ghost) if not isinstance(p, Ground)]
        parts.append(Afterimage(body_only, rig.ghost_key))
    if spec.flash:
        # 当たった瞬間は輪郭線を残して全体を1色に光らせる(どの向きでも被弾が1コマで読める)
        no_shadow = [p for p in parts if not isinstance(p, Ground)]
        no_shadow.append(Custom(lambda cv: cv.restyle(0, rig.flash_key, 0.0, OUTLINE), math.inf))
        parts = no_shadow
    if spec.fade > 0.0:
        parts = [p for p in parts if not isinstance(p, Ground)]
        amount = spec.fade
        parts.append(Custom(lambda cv: rig.fade_fx(cv, amount), math.inf))
    return parts


FLOOR_Y = ANCHOR[1] + 1  # 崩れた塊が積もる高さ(描く座標)。足元の1px 下まで散らばらせる


def crumble_fade(block: int, fall: float, spread: float, seed: int) -> Callable[[CellCanvas, float], None]:
    """塊になって崩れ、床に積もってから消える(骨・岩)."""
    return lambda cv, progress: cv.crumble(progress, block, FLOOR_Y, fall, spread, seed)


def disperse_fade(rise: float, spread: float, color: str | None, seed: int) -> Callable[[CellCanvas, float], None]:
    """画素がほどけて流れ去る(影・魔力・砂)。rise が負なら下へこぼれる."""
    return lambda cv, progress: cv.disperse(progress, rise, spread, color, seed)


def humanoid_rig(
    build: Callable[[int, Pose], list[Drawable]],
    fade_fx: Callable[[CellCanvas, float], None],
    segment: Callable[[int, Pose], tuple[Vec3, Vec3]] | None = None,
    head_z: float = 33.0,
    **options: object,
) -> Rig[Pose]:
    """人型のキャラの Rig。揺れものは頭の位置を追う(頭が動くと、髪・フード・マントが遅れてついてくる).

    options は Rig の色(trail_color・ghost_key・flash_key)とばねの硬さ(follow_*)。
    """

    def anchor(p: Pose) -> Vec3:
        tan = math.tan(math.radians(p.lean))
        x, y, z = add(p.root, p.head_off)
        return (x, y + (head_z - HIP_Z) * tan, z + p.bob + (head_z * (p.stretch - 1.0)))

    def with_root(p: Pose, shift: Vec3) -> Pose:
        return replace(p, root=add(p.root, shift))

    return Rig(
        build=build,
        mixer=mix,
        anchor=anchor,
        with_lag=lambda p, lag: replace(p, lag=lag),
        with_root=with_root,
        fade_fx=fade_fx,
        segment=segment,
        **options,  # type: ignore[arg-type]
    )


def sword_segment(length: float, scale: float = 1.0) -> Callable[[int, Pose], tuple[Vec3, Vec3]]:
    """剣の振りの軌跡に使う、刀身の (付け根, 先)."""
    return lambda direction, p: blade_segment(Body(direction, p, scale), length)


# ---- 人型の動作のひな形(キーポーズを渡して使う。種族の癖は quirk で足す) ----

Quirk = Callable[[float, float, Pose], Pose]  # (コマ, 進み具合, ポーズ) → ポーズ
NO_QUIRK: Quirk = lambda _f, _t, p: p  # noqa: E731
BLINK_AT = 0.875  # 待機のループの、目を閉じる位置


def idle(timing: Timing, rest: Pose, sink: float = 1.0, squash: float = 0.03, quirk: Quirk = NO_QUIRK) -> Action[Pose]:
    """呼吸。沈むときにつぶれ、戻るときに伸びる(1px 沈むだけより柔らかく見える)."""
    n = timing.frames()

    def pose_at(f: float) -> Pose:
        t = f / n
        dip = (1.0 - math.cos(2 * math.pi * t)) / 2.0  # 0 → 1 → 0
        eyes = "closed" if round(f) == round(n * BLINK_AT) and rest.eyes == "open" else rest.eyes
        pose = replace(rest, bob=rest.bob - sink * dip, stretch=rest.stretch * (1.0 - squash * dip), eyes=eyes)
        return quirk(f, t, pose)

    return Action(pose_at)


def walk(
    timing: Timing,
    rest: Pose,
    stride: float = 1.0,
    lean: float = 6.0,
    hop: float = 0.0,
    sink: float = 1.0,
    squash: float = 0.04,
    sway: float = 0.0,
    arm_swing: float = 2.5,
    quirk: Quirk = NO_QUIRK,
) -> Action[Pose]:
    """歩き。1周で2歩。足が着く瞬間に沈んでつぶれ、蹴り出しで伸びる。hop で跳ねる歩き、sway で左右に揺れる重い歩き."""
    n = timing.frames()
    step_len, lift = 3.0 * stride, 1.5 * stride

    def pose_at(f: float) -> Pose:
        t = f / n
        s, c = math.sin(2 * math.pi * t), math.cos(2 * math.pi * t)
        air = abs(s)  # 足が前後に開いた瞬間が 1(着地)。跳ねる歩きでは 0 が着地
        contact = 1.0 - air
        ar, al, hr, hl = rest.ankle_r, rest.ankle_l, rest.hand_r, rest.hand_l
        pose = replace(
            rest,
            root=(rest.root[0] + sway * c, rest.root[1], rest.root[2] + hop * air),
            lean=rest.lean + lean,
            ankle_r=(ar[0], ar[1] + step_len * s, ar[2] + lift * max(0.0, c)),
            ankle_l=(al[0], al[1] - step_len * s, al[2] + lift * max(0.0, -c)),
            hand_r=(hr[0], hr[1] - arm_swing * s, hr[2] + 0.4 * arm_swing * max(0.0, -s)),
            hand_l=(hl[0], hl[1] + arm_swing * s, hl[2] + 0.4 * arm_swing * max(0.0, s)),
            bob=rest.bob - sink * (contact if hop > 0 else air),
            stretch=1.0 + squash * ((air if hop > 0 else contact) * 2.0 - 1.0),
            trail=(0.0, -3.0, 1.0),
        )
        return quirk(f, t, pose)

    return Action(pose_at)


def strike(
    timing: Timing,
    rest: Pose,
    wind: Pose,
    hit: Pose,
    follow_through: Pose | None = None,
    quirk: Quirk = NO_QUIRK,
) -> Action[Pose]:
    """攻撃: ゆっくり溜める(anticipate)→ 一気に振る(strike。軌跡を描く)→ 振り抜いて止まる(hold)→ 行き過ぎて戻る(recover)."""
    s = phase_starts(timing)
    through = follow_through or hit
    # 待機のキーを最初のコマより1コマ前に置く。最初のコマから溜めが始まっている方が、入力への反応が速く見える
    keys = [
        (-1.0, rest, smooth),
        (float(s["strike"] - 1), wind, ease_out),
        (float(s["strike"]), hit, lambda k: k),
        (float(s["recover"] - 1), through, ease_out),
        (float(s["end"]), rest, back_k),
    ]

    def pose_at(f: float) -> Pose:
        return quirk(f, f / max(1, s["end"]), keyed(f, keys, mix))

    return Action(pose_at, smear=("strike", "hold"))


BACK_OVERSHOOT = 1.4  # 戻りの行き過ぎ。ツールの既定(1.70158)だと、のけぞりから戻るとき前へつんのめりすぎる


def back_k(k: float) -> float:
    """行き過ぎて戻る(戻りの最後に、反対側へ少し揺れ返す)."""
    return ease_out_back(k, BACK_OVERSHOOT)


CHARGING = 1.0  # Pose.orb: 溜めている間の値(溜めの光の大きさ・脈打ちは Effects/Cast の側で描く)


def cast(timing: Timing, rest: Pose, charge: Pose, release: Pose, quirk: Quirk = NO_QUIRK) -> Action[Pose]:
    """魔法: 構えて溜める → 放つ瞬間に伸びる → 行き過ぎて戻る(溜めの光は描かず、Effects/Cast を重ねる)."""
    s = phase_starts(timing)
    charge_end = float(s["release"] - 1)

    def pose_at(f: float) -> Pose:
        if f <= charge_end:
            k = smooth(f / max(1.0, charge_end))
            pose = replace(mix(rest, charge, k), orb=CHARGING)
        elif f <= s["release"]:
            pose = mix(replace(charge, orb=0.0), release, (f - charge_end))
        else:
            k = (f - s["release"]) / max(1.0, s["end"] - s["release"])
            pose = mix(release, rest, back_k(k))
        return quirk(f, f / max(1, s["end"]), pose)

    return Action(pose_at)


def hit(timing: Timing, rest: Pose, recoil: Pose, quirk: Quirk = NO_QUIRK) -> Action[Pose]:
    """被弾: 当たった瞬間に白く光ってつぶれる → のけぞりから行き過ぎて戻る."""
    end = float(timing.frames() - 1)

    def pose_at(f: float) -> Pose:
        pose = recoil if f <= 0 else mix(recoil, rest, back_k(f / end))
        return quirk(f, f / end, pose)

    return Action(pose_at, flash=(0,))


def death(timing: Timing, rest: Pose, recoil: Pose, slump: Pose, quirk: Quirk = NO_QUIRK) -> Action[Pose]:
    """死亡: のけぞる → 重さで崩れ落ちる(落ちるほど速い)→ 種族ごとの消え方(fade)."""
    s = phase_starts(timing)
    land = float(s["fade"] - 1)
    keys = [
        (0.0, recoil, smooth),
        (min(1.0, land), recoil, smooth),
        (land, slump, lambda k: k * k),
    ]

    def pose_at(f: float) -> Pose:
        pose = keyed(f, keys, mix) if f <= land else slump
        return quirk(f, f / max(1, s["end"]), pose)

    return Action(pose_at, flash=(0,), fade="fade", follow=True)


# よく使うキーポーズ ----

ATTACK_WIND = Pose(
    bob=-1.5,
    lean=-8.0,
    hand_r=(8.5, -4.5, 26.0),
    hand_l=(-7.0, 5.0, 18.0),
    weapon=normalize((0.45, -0.65, 0.6)),
    ankle_r=(3.5, -1.2, 3.0),
    ankle_l=(-3.5, 2.0, 3.0),
    stretch=0.94,
    trail=(0.0, 1.0, 0.0),
)
SWING_RADIUS = 9.0


def swing(deg: float, base: Pose) -> Pose:
    """右手の武器を水平に振った姿勢(deg: 0 = 正面、正 = 右手側)."""
    a = math.radians(deg)
    return replace(
        base,
        lean=14.0,
        hand_r=(SWING_RADIUS * math.sin(a), 2.0 + 7.0 * math.cos(a), 20.0),
        hand_l=(-7.0, 1.0, 15.0),
        weapon=normalize((math.sin(a), math.cos(a), -0.15)),
        ankle_r=(3.5, -1.0, 3.0),
        ankle_l=(-3.5, 3.0, 3.0),
        stretch=1.05,
        trail=(0.0, -2.5, 0.0),
    )


ATTACK_HIT = swing(-35.0, ATTACK_WIND)
ATTACK_THROUGH = replace(swing(-85.0, ATTACK_WIND), stretch=1.0, lean=10.0)

CAST_CHARGE = Pose(
    bob=-1.5,
    lean=4.0,
    hand_r=(9.0, -1.0, 15.0),
    hand_l=(-3.5, 11.0, 21.0),
    weapon=normalize((0.3, -0.4, -0.86)),
    ankle_r=(4.0, 1.0, 3.0),
    ankle_l=(-4.0, -0.5, 3.0),
    stretch=0.95,
    trail=(0.0, 1.0, 0.5),
    orb=CHARGING,
)
CAST_RELEASE = replace(CAST_CHARGE, bob=0.5, lean=-4.0, hand_l=(-3.0, 15.0, 22.0), stretch=1.07, trail=(0.0, 2.5, 0.5), orb=0.0)

HIT_RECOIL = Pose(
    root=(0.0, -2.0, 0.0),
    bob=-1.5,
    lean=-18.0,
    hand_r=(11.0, 0.0, 18.0),
    hand_l=(-11.0, 0.0, 17.0),
    trail=(0.0, 3.0, 1.0),
    eyes="hurt",
    stretch=0.86,
)
DEATH_RECOIL = replace(HIT_RECOIL, lean=-22.0, stretch=0.9)
# 前傾を深くすると、筒の胴が斜めに伸びてコマの下端からはみ出す。膝をついて頭を垂れる程度にとどめる
DEATH_SLUMP = Pose(
    bob=-6.0,
    hip_drop=-4.0,
    lean=12.0,
    # 武器を体の前の地面に突き立て、両手ですがる。手の高さは bob で沈む分を足しておく
    # (武器を横へ倒すと、どの向きでも先がコマの下端に届く)
    hand_r=(4.5, 7.0, 21.0),
    hand_l=(-1.5, 7.5, 20.0),
    weapon=normalize((0.05, 0.25, -0.97)),
    ankle_r=(4.0, 3.0, 2.0),
    ankle_l=(-4.0, -1.0, 2.0),
    trail=(0.0, 1.5, -1.0),
    eyes="closed",
    stretch=0.94,
)


# ---- シートの組み立てに渡すもの ----


@dataclass(frozen=True)
class Motion:
    """1つのシートの動作: Rig と、タイミングから Action を作る関数."""

    rig: Rig
    make: Callable[[Timing], Action]


def motion_parts(motion: Motion, timing: Timing) -> Callable[[int, int], list[Drawable]]:
    """direction_sheet の parts に渡す関数(コマの指定は1回だけ計算して使い回す)."""
    specs = frame_specs(motion.rig, motion.make(timing), timing)
    return lambda direction, index: assemble(motion.rig, direction, specs[index])


def cast_points(motion: Motion, timing: Timing, spec: CanvasSpec) -> list[int]:
    """詠唱の光を重ねる画素(コマの左上が原点・y は下)を、行(向き)→ コマ → (x, y) の順に平らに並べたもの.

    一覧の値は入れ子にできないので平らにする。Unity では index = (行 × コマ数 + コマ) × 2 で引く。
    揺れものの遅れを入れたポーズ(絵と同じポーズ)から計算する。
    """
    points: list[int] = []
    ox, oy = spec.offset
    for direction, pose in _cast_frames(motion, timing, spec):
        sx, sy = project(motion.rig.cast_point(direction, pose))  # type: ignore[misc]
        points.extend((math.floor(sx) + ox, math.floor(sy) + oy))
    return points


CAST_BEHIND_MARGIN = 1.0  # 体の中心よりこれだけ奥(画面の上)にあれば、光を体の後ろに描く


def cast_behind(motion: Motion, timing: Timing, spec: CanvasSpec) -> list[int]:
    """詠唱の光を体より奥に描くコマ(1)か手前か(0)を、cast_points と同じ並びで返す.

    北向きや、杖の手が体の向こうにある向きでは、手前に重ねると光が頭や背中に乗ってしまうため。
    奥行きは床の前後(ワールドの y。大きいほど手前)で、体の立ち位置(root)と比べる。
    """
    flags: list[int] = []
    for direction, pose in _cast_frames(motion, timing, spec):
        point_y = motion.rig.cast_point(direction, pose)[1]  # type: ignore[misc]
        body_y = Facing(direction).dir(pose.root)[1]
        flags.append(1 if point_y < body_y - CAST_BEHIND_MARGIN else 0)
    return flags


def _cast_frames(motion: Motion, timing: Timing, spec: CanvasSpec) -> list[tuple[int, object]]:
    """行(向き)→ コマの順の (向き, ポーズ)。揺れものの遅れを入れたポーズ(絵と同じポーズ)."""
    if motion.rig.cast_point is None:
        raise ValueError("cast_points: Rig に cast_point が無い(詠唱の点を決めていないキャラ)")
    specs = frame_specs(motion.rig, motion.make(timing), timing)
    return [(direction, frame.pose) for direction in range(spec.directions) for frame in specs]
