"""HoutiDungeon のキャラの部品(2): 持ち物(剣・盾・杖)と、体のまわりの光(狐火・光の粒・刃の気).

持ち物の向きは Pose.item_r(右手)・item_l(左手)。盾は item_l を「表が向く向き」として使う。
形は持ち物のローカルの平面((横, 縦) の2次元)で書いて、体の座標に置く(plane)。
"""

from __future__ import annotations

import math

from hd_body import Body
from sprite_api import (
    Ball,
    Drawable,
    Glow,
    Plate,
    PointStamp,
    Ribbon,
    Vec3,
    add,
    cross,
    guard_axis,
    normalize,
    tube,
)

UP: Vec3 = (0.0, 0.0, 1.0)


def plane(front: Vec3, up_hint: Vec3 = UP) -> tuple[Vec3, Vec3]:
    """表が front を向く平面の (横, 縦) の向き(ローカル)。縦はなるべく up_hint に沿わせる."""
    side = cross(up_hint, front)
    if sum(c * c for c in side) < 1e-6:  # 表が真上・真下を向くときは前を縦にする
        side = cross((0.0, 1.0, 0.0), front)
    side = normalize(side)
    up = normalize(cross(front, side))
    return side, up


def place(center: Vec3, side: Vec3, up: Vec3, shape: list[tuple[float, float]], w: float, h: float) -> list[Vec3]:
    """平面の2次元の形 (横, 縦)(-0.5〜0.5 程度)を、中心と向きに置いたローカルの点にする."""
    return [add(add(center, side, u * w), up, v * h) for u, v in shape]


def scaled(shape: list[tuple[float, float]], k: float) -> list[tuple[float, float]]:
    return [(u * k, v * k) for u, v in shape]


# ---- 剣 ----

GRIP_BACK = 3.0
BLADE_FROM = 3.0
GUARD_AT = 2.5


def sword(body: Body, length: float, grip: str, blade: str, blade_shade: str, guard: str, guard_half: float = 2.5, width: float = 1.3, blade_light: str | None = None) -> list[Drawable]:
    """右手の剣(柄・刀身・鍔)。md_body.sword と同じ形."""
    d, h = body.pose.item_r, body.pose.hand_r
    g = add(h, d, GUARD_AT)
    axis = guard_axis(d)
    return [
        tube(body.up(add(h, d, -GRIP_BACK)), body.up(h), body.r(1.1), body.r(0.8), grip),
        tube(body.up(add(h, d, BLADE_FROM)), body.up(add(h, d, BLADE_FROM + length)), body.r(width), body.r(0.4), blade, blade_shade, light=blade_light),
        tube(body.up(add(g, axis, -guard_half)), body.up(add(g, axis, guard_half)), body.r(0.9), body.r(0.9), guard),
    ]


BLADE_SHOULDER = 0.8  # まっすぐな剣の刃が細くなり始める位置(刃の長さに対する割合)
POMMEL_GAP = 0.7  # 柄の端から柄頭の球の中心まで


def straight_sword(
    body: Body,
    length: float,
    grip: str,
    blade: str,
    blade_shade: str,
    guard: str,
    grip_len: float = GRIP_BACK,
    guard_half: float = 2.5,
    width: float = 1.4,
    blade_light: str | None = None,
    pommel: str | None = None,
) -> list[Drawable]:
    """右手のまっすぐな両刃の剣(片手直剣・長剣)。刃は先の手前まで同じ幅で、先だけ尖る(sword は付け根から先へ細っていく).

    grip_len を長くすると両手で握れる長剣になる(左手は Pose.hand_l を柄の上に置く)。pommel を渡すと柄頭の球を付ける。
    """
    d, h = body.pose.item_r, body.pose.hand_r
    axis = guard_axis(d)
    g = add(h, d, GUARD_AT)
    base, taper, tip = (add(h, d, BLADE_FROM + length * k) for k in (0.0, BLADE_SHOULDER, 1.0))
    parts: list[Drawable] = [
        tube(body.up(add(h, d, -grip_len)), body.up(h), body.r(1.0), body.r(0.9), grip),
        Ribbon([body.up(base), body.up(taper), body.up(tip)], [body.r(width), body.r(width * 0.85), body.r(0.35)], lambda _z: (blade, blade_shade), light=blade_light),
        tube(body.up(add(g, axis, -guard_half)), body.up(add(g, axis, guard_half)), body.r(0.9), body.r(0.9), guard),
    ]
    if pommel:
        parts.append(Ball(body.frame, body.up_local(add(h, d, -grip_len - POMMEL_GAP)), body.r(1.2), pommel, None, bias=0.05))
    return parts


def blade_point(body: Body, along: float) -> Vec3:
    """右手の剣の刃の上の点(ローカル。刃の付け根から along の距離)。刃に沿った光・鍔の飾りを置くのに使う."""
    return add(body.pose.hand_r, body.pose.item_r, BLADE_FROM + along)


def blade_glow(body: Body, length: float, keys: list[str], radii: list[float], count: int = 3, bias: float = 0.2) -> list[Drawable]:
    """刃に沿って並ぶ光(魔剣の気)。Pose.glow で明るさ(光の大きさ)が揺らぐ."""
    k = 0.6 + 0.4 * body.pose.glow
    return [Glow(body.up(blade_point(body, length * (i + 0.5) / count)), [body.r(r * k) for r in radii], keys, bias=bias) for i in range(count)]


# ---- 杖 ----


def pole(body: Body, hand: Vec3, d: Vec3, below: float, above: float, color: str, shade: str | None = None, radius: float = 0.9) -> tuple[Drawable, Vec3, Vec3]:
    """手を通る長い柄。(部品, 下端, 上端)(ローカル)."""
    lo, hi = add(hand, d, -below), add(hand, d, above)
    return tube(body.up(lo), body.up(hi), body.r(radius), body.r(radius * 0.85), color, shade), lo, hi


def staff(
    body: Body,
    shaft: str,
    shaft_shade: str,
    below: float = 12.0,
    above: float = 14.0,
    right: bool = True,
) -> tuple[list[Drawable], Vec3, Vec3]:
    """杖の柄。(部品, 上端(ローカル), 柄の向き)。上の飾り(御幣の紙垂など)は返した上端に足す."""
    pose = body.pose
    h, d = (pose.hand_r, pose.item_r) if right else (pose.hand_l, pose.item_l)
    part, _lo, hi = pole(body, h, d, below, above, shaft, shaft_shade, radius=0.85)
    return [part], hi, d


# ---- 盾 ----

TOWER = [(-0.5, 0.42), (-0.3, 0.5), (0.3, 0.5), (0.5, 0.42), (0.5, -0.5), (-0.5, -0.5)]


def shield(
    body: Body,
    shape: list[tuple[float, float]],
    w: float,
    h: float,
    rim: str,
    rim_shade: str,
    face: str,
    emblem: list[tuple[list[tuple[float, float]], str]] | None = None,
    back: str | None = None,
    rim_width: float = 0.82,
    lift: float = 0.0,
    boss: tuple[str, str] | None = None,
) -> list[Drawable]:
    """左手の盾。item_l を表の向きにした平面に、縁(rim)と面(face)と紋章(emblem: (形, 色) の並び)を描く.

    lift は盾の中心を手より上へずらす量。boss を渡すと中心に丸い金具を付ける(丸盾)。
    """
    front = body.pose.item_l
    side, up = plane(front)
    center = add(add(body.pose.hand_l, front, 1.2), up, lift)
    world_front = body.frame.dir(front)
    marks = [([body.up(p) for p in place(center, side, up, scaled(shape, rim_width), w, h)], face)]
    for poly, key in emblem or []:
        marks.append(([body.up(p) for p in place(center, side, up, poly, w, h)], key))
    plate = Plate([body.up(p) for p in place(center, side, up, shape, w, h)], rim, rim_shade, back=back or rim_shade, front=world_front, marks=marks, bias=0.4)
    parts: list[Drawable] = [plate]
    if boss and plate.front_visible():  # 裏から見えるときは金具は盾の向こう側
        parts.append(Ball(body.frame, body.up_local(add(center, front, 0.9)), body.r(min(w, h) * 0.13), boss[0], boss[1], bias=0.45))
    return parts


# ---- 光 ----


def orbiting_flames(body: Body, count: int, radius: float, height: float, keys: list[str], radii: list[float], core: str, bob: float = 1.5) -> list[Drawable]:
    """体のまわりを回る火の玉(狐火)。奥を回るときは体の後ろに描かれる(位置の奥行きで並ぶ)."""
    parts: list[Drawable] = []
    for i in range(count):
        a = 2 * math.pi * (body.pose.phase / count + i / count)
        p = (radius * math.cos(a), radius * 0.75 * math.sin(a), height + bob * math.sin(2 * math.pi * body.pose.phase * 2 + i))
        parts.append(Glow(body.low(p), [body.r(r) for r in radii], keys, core, body.r(0.9)))
    return parts


def rising_sparkles(body: Body, count: int, around: Vec3, spread: float, rise: float, key: str, small: str) -> list[Drawable]:
    """足元から立ちのぼる光の粒(聖なる光・癒し)。ループで下から上へ昇り、上で小さくなる."""
    parts: list[Drawable] = []
    for i in range(count):
        k = (body.pose.phase + i / count) % 1.0
        a = 2.4 * i + 1.3
        p = add(around, (spread * math.cos(a), spread * 0.6 * math.sin(a), rise * k))
        rows = [".%s." % small, "%s%s%s" % (small, key, small), ".%s." % small] if k < 0.6 else [key]
        parts.append(PointStamp(body.low(p), rows, bias=0.5))
    return parts


def streamers(body: Body, top: Vec3, paper: str, paper_shade: str, length: float = 8.0, zig: float = 1.6) -> list[Drawable]:
    """御幣の紙垂(しで)。杖の先から左右へ稲妻形に垂らす(先ほど遅れて揺れる)."""
    parts: list[Drawable] = []
    s = math.sin(2 * math.pi * body.pose.phase)
    for side in (1.0, -1.0):
        pts = []
        steps = 4
        for i in range(steps + 1):
            k = i / steps
            x = side * (1.4 + (zig if i % 2 else 0.0) + 0.6 * s * k)
            pts.append(body.lagged(add(top, (x, -0.6 * k, -length * k)), 1.2 * k))
        parts.append(Ribbon(pts, [body.r(1.0)] * len(pts), lambda _z: (paper, paper_shade), outline_skip={paper, paper_shade}, bias=0.05))
    return parts
