"""HoutiDungeon のキャラの部品(1): 体・顔・髪・耳と角・かぶり物・服.

どの関数も (Body, 色キー, 形の値) を受けて部品(Drawable)のリストを返す。色はキャラのパレットの色キーで渡す。
寸法は Figure の比率から決め、ちび(CHIBI)・3頭身(TALL)・大柄(scale)で同じ関数を使う。
持ち物(武器・盾・杖・光)は hd_gear.py。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from hd_body import Body, elbow, shoulder
from sprite_api import (
    OUTLINE,
    Ball,
    Drawable,
    Frustum,
    Ground,
    Plate,
    Point,
    Ribbon,
    Rows,
    SpherePatch,
    SphereStamp,
    SurfacePatch,
    Vec3,
    add,
    lit,
    normalize,
    tube,
)

SHADOW_KEY = "z"


def ellipse(cx: float, cy: float, rx: float, ry: float, n: int = 20) -> list[Point]:
    """(方位角, 仰角) の空間での楕円。顔やフードの開口の形に使う."""
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


# ---- 体 ----


def shadow(body: Body, rx: float = 10.5, ry: float = 2.2) -> Drawable:
    return Ground(body.r(rx), body.r(ry), SHADOW_KEY)


def legs(body: Body, pants: str, pants_shade: str | None, boot: str, radius: float = 1.7, boot_radius: float = 2.2, boot_shade: str | None = None) -> list[Drawable]:
    parts: list[Drawable] = []
    pose, fig = body.pose, body.fig
    for side, ankle in ((1, pose.ankle_r), (-1, pose.ankle_l)):
        hip = (fig.hip_x * side, 0.0, fig.hip_z + pose.hip_drop)
        shin = (ankle[0], ankle[1] - 0.3, ankle[2] + 1.0)
        toe = (ankle[0], ankle[1] + 0.9, ankle[2] - 1.5)
        parts.append(tube(body.low(hip), body.low(shin), body.r(radius), body.r(radius), pants, pants_shade))
        parts.append(tube(body.low(ankle), body.low(toe), body.r(boot_radius), body.r(boot_radius), boot, boot_shade))
    return parts


def arm(
    body: Body,
    right: bool,
    color: str,
    shade: str | None = None,
    radii: tuple[float, float, float] = (1.9, 1.8, 1.9),
    wrist_gap: float = 1.6,
    outline_skip: set[str] | None = None,
) -> list[Drawable]:
    """肩 → 肘 → 手首の袖。肘を曲げる姿勢では上腕と前腕を別の部品にする(1部品だと奥行きが肩寄りに平均され、前に出した前腕が胴に隠れる)."""
    pose, fig = body.pose, body.fig
    hand_p = pose.hand_r if right else pose.hand_l
    bent = (pose.elbow_r if right else pose.elbow_l) is not None
    joint = elbow(fig, pose, right)
    up_dir = normalize((joint[0] - hand_p[0], joint[1] - hand_p[1], joint[2] - hand_p[2]))
    wrist = add(hand_p, up_dir, wrist_gap)
    pts = [body.up(shoulder(fig, right)), body.up(joint), body.up(wrist)]
    rr = [body.r(r) for r in radii]
    fill = lambda _z: (color, shade)  # noqa: E731
    if not bent:
        return [Ribbon(pts, rr, fill, outline_skip=outline_skip)]
    return [Ribbon(pts[:2], rr[:2], fill, outline_skip=outline_skip), Ribbon(pts[1:], rr[1:], fill, outline_skip=outline_skip)]


def hand(body: Body, right: bool, color: str, shade: str | None, radius: float = 1.8, bias: float = 0.5) -> Drawable:
    p = body.pose.hand_r if right else body.pose.hand_l
    return Ball(body.frame, body.up_local(p), body.r(radius), color, shade, bias=bias)


def arms(body: Body, sleeve: str, sleeve_shade: str | None, skin: str, skin_shade: str | None, radii: tuple[float, float, float] = (1.9, 1.8, 1.9), hand_radius: float = 1.8) -> tuple[list[Drawable], list[Drawable]]:
    """両腕(袖 + 手)。(右, 左) で返す(間に持ち物を挟めるように)."""
    right = [*arm(body, True, sleeve, sleeve_shade, radii), hand(body, True, skin, skin_shade, hand_radius)]
    left = [*arm(body, False, sleeve, sleeve_shade, radii), hand(body, False, skin, skin_shade, hand_radius)]
    return right, left


def band(z_top: float, z_bot: float, key: str, shade: str | None = None, az: tuple[float, float] = (-180.0, 180.0)) -> SurfacePatch:
    """筒の表面に巻く帯(ベルト・縁取り)。高さは筒の輪と同じ座標(scale・上下の動きを済ませた値)で渡す."""
    a0, a1 = az
    return SurfacePatch([(a0, z_top), (a1, z_top), (a1, z_bot), (a0, z_bot)], key, shade)


def garment(
    body: Body,
    rings: list[tuple[float, float, float]],
    fill: str,
    shade: str,
    light: str | None = None,
    grounded: bool = False,
    sway_gain: float = 0.0,
    patches: Callable[[Callable[[float], float]], list[SurfacePatch]] | None = None,
    hem: Callable[[float], float] | None = None,
    az_range: tuple[float, float] = (-180.0, 180.0),
    outline_skip: set[str] | None = None,
    bias: float = 0.0,
) -> Frustum:
    """胴・スカート・ローブ・マントの筒。grounded なら裾が床に着いたまま上だけ沈む.

    patches は「元の高さ → 描く高さ」の関数を受けて帯を返す(上下の動き・scale を帯にも同じようにかけるため)。
    """
    placed = body.grounded_rings(rings) if grounded else body.rings(rings)
    top, bottom = rings[0][0], rings[-1][0]

    def to_z(z: float) -> float:
        # 元の高さ z を、輪と同じ変換で描く高さにする(輪の間は線形に補う)
        for (z0, *_), (z1, *_), (p0, *_), (p1, *_) in zip(rings, rings[1:], placed, placed[1:]):
            if z1 <= z <= z0:
                k = 0.0 if z0 == z1 else (z0 - z) / (z0 - z1)
                return p0 + (p1 - p0) * k
        return placed[0][0] if z > top else placed[-1][0]

    return Frustum(
        body.frame,
        placed,
        lit(fill, shade, light),
        sway=body.cloth_sway(top, bottom, sway_gain),
        patches=patches(to_z) if patches else None,
        hem=hem,
        az_range=az_range,
        outline_skip=outline_skip,
        bias=bias,
    )


def cape(body: Body, top_z: float, bottom_z: float, width: float, fill: str, shade: str, gain: float = 1.2, hem: Callable[[float], float] | None = None, spread: float = 1.25) -> Frustum:
    """背中のマント(筒の背中側だけ)。裾ほど広がり、揺れものとして遅れてなびく."""
    rings = [(top_z, width * 0.8, width * 0.55), ((top_z + bottom_z) / 2, width * 1.0, width * 0.7), (bottom_z, width * spread, width * 0.85)]
    return garment(body, rings, fill, shade, sway_gain=gain, hem=hem, az_range=(105.0, 255.0))


def ragged(depth: float, teeth: int, seed: float = 0.0) -> Callable[[float], float]:
    """裂けた裾(方位角 → 裾の高さの差)。ぎざぎざの歯の数と深さ."""
    return lambda az: depth * abs(math.sin(math.radians(az) * teeth / 2 + seed))


def scallop(depth: float, bumps: int) -> Callable[[float], float]:
    """丸く波打つ裾(羊毛の襟・花びらの裾)."""
    return lambda az: -depth * abs(math.cos(math.radians(az) * bumps / 2))


# ---- 顔 ----

EyePick = Callable[[float, bool], tuple[Rows, Point]]


def eye_pick(style: str, iris: str, closed: bool, white: str = "X", glow: str = "X") -> EyePick:
    """目の絵(向きに近いほど細く)。style: round(丸い)/ sharp(つり目)/ sleepy(半目)/ smile(にっこり)/ dot(つぶら)/ glow(光る目)."""

    def pick(facing: float, left: bool) -> tuple[Rows, Point]:
        side = facing < 0.75
        if style == "glow":
            return ([glow], (0.5, 0.5)) if side else ([glow + glow], (1.0, 0.5))
        if style == "smile":
            return ([".K", "K."] if left else ["K.", ".K"], (1.0, 1.0)) if side else ([".K.", "K.K"], (1.5, 1.0))
        if closed:
            return (["K"], (0.5, 0.0)) if side else (["KK"], (1.0, 0.0))
        if style == "sharp":
            if side:
                return ["K", iris], (0.5, 0.5)
            return (["KKK", "." + white + iris] if left else ["KKK", iris + white + "."]), (1.5, 0.5)
        if style == "sleepy":
            return (["K", iris], (0.5, 0.0)) if side else (["KK", iris + iris], (1.0, 0.0))
        if style == "dot":
            return (["K", "K"], (0.5, 1.0)) if side else ([white + "K", "KK"], (1.0, 1.0))
        # round(既定。MagicDungeon のプレイヤー)
        return (["K", iris, iris], (0.5, 1.0)) if side else (["KK", white + iris, iris + iris], (1.0, 1.0))

    return pick


def dot1(color: str) -> EyePick:
    return lambda _f, _l: ([color], (0.5, 0.5))


def rows_stamp(rows: Rows) -> EyePick:
    return lambda _f, _l: (rows, (len(rows[0]) / 2, len(rows) / 2))


@dataclass(frozen=True)
class Face:
    """顔の作り。目の形・色、頬、口。位置は頭の球の (方位角, 仰角)."""

    skin: str = "S"
    skin_shade: str = "s"
    iris: str = "E"
    eye: str = "round"
    white: str = "X"
    glow: str = "X"  # eye が glow のときの色
    blush: str | None = "M"
    mouth: Rows | None = ("m",)
    eye_az: float = 20.0
    eye_el: float = -8.0
    mouth_el: float = -26.0
    blush_el: float = -22.0
    area: tuple[float, float, float, float] = (0.0, -12.0, 48.0, 36.0)  # 顔の肌の楕円 (中心の方位角, 仰角, 幅, 高さ)


# 前髪の形((方位角, 仰角) の多角形)。上は頭の球の色(髪)と同じなので、顔の肌に重なる下端の形だけが見た目を決める
BANGS_JAGGED = [(-62, 44), (62, 44), (62, 8), (44, 18), (32, 6), (18, 16), (6, 4), (-8, 16), (-20, 5), (-34, 17), (-46, 6), (-62, 10)]
BANGS_STRAIGHT = [(-62, 44), (62, 44), (62, 2), (50, 3), (-50, 3), (-62, 2)]  # ぱっつん


def head(
    body: Body,
    hair: str,
    hair_shade: str,
    face: Face,
    bangs: list[Point] | None = BANGS_JAGGED,
    under: list[SpherePatch] | None = None,
    over: list[SpherePatch] | None = None,
    stamps: list[SphereStamp] | None = None,
    radius_add: float = 0.0,
) -> Ball:
    """頭の球。球の色が髪(後頭部)で、顔の肌・前髪・目・頬・口を表面に貼る.

    under は肌より先に貼る模様(フードの開口の縁)、over は前髪より後に貼る模様(鉢巻・仮面)。
    """
    a_az, a_el, a_w, a_h = face.area
    patches = [*(under or []), SpherePatch(ellipse(a_az, a_el, a_w, a_h), face.skin, face.skin_shade)]
    if bangs:
        patches.append(SpherePatch(bangs, hair, hair_shade))
    patches.extend(over or [])
    closed = body.pose.eyes == "closed"
    marks = [
        SphereStamp(face.eye_az, face.eye_el, eye_pick(face.eye, face.iris, closed, face.white, face.glow)),
        SphereStamp(-face.eye_az, face.eye_el, eye_pick(face.eye, face.iris, closed, face.white, face.glow)),
    ]
    if face.blush:
        marks += [SphereStamp(32, face.blush_el, dot1(face.blush)), SphereStamp(-32, face.blush_el, dot1(face.blush))]
    if face.mouth:
        marks.append(SphereStamp(0, face.mouth_el, rows_stamp(list(face.mouth))))
    marks.extend(stamps or [])
    return Ball(body.head_frame, body.head_center_local(), body.r(body.fig.head_r + radius_add), hair, hair_shade, patches=patches, stamps=marks)  # type: ignore[arg-type]


# ---- 髪 ----


def back_hair(body: Body, length: float, width: float, hair: str, shade: str, gain: float = 0.7, hem: Callable[[float], float] | None = None, depth: float = 0.85) -> Frustum:
    """肩より下へ垂れる後ろ髪(筒の背中側)。length は頭の中心から毛先までの長さ."""
    fig = body.fig
    top = fig.head_z - 2.0
    bottom = fig.head_z - length
    r = fig.head_r
    rings = [(top, r * 0.95, r * 0.8), (top - (top - bottom) * 0.45, width, width * depth), (bottom, width * 0.9, width * depth * 0.9)]
    return Frustum(
        body.head_frame,  # type: ignore[arg-type]
        body.head_rings(rings),
        lit(hair, shade),
        az_range=(100.0, 260.0),
        sway=body.head_sway(top, bottom, gain, (0.0, -1.5)),
        hem=hem,
        outline_skip={hair, shade},
    )


def lock(body: Body, root: Vec3, tip: Vec3, radii: tuple[float, float], hair: str, shade: str, lag: float = 0.4, skip: set[str] | None = None) -> Ribbon:
    """顔の横・後ろへ垂れる髪の房(先が遅れて揺れる)。輪郭線は背景との境目だけに引く(顔の上に黒い縦線を出さない)."""
    return Ribbon([body.head(root), body.head(tip, lag)], [body.r(radii[0]), body.r(radii[1])], lambda _z: (hair, shade), outline_skip=skip)


def side_locks(body: Body, hair: str, shade: str, drop: float = 11.0, skip: set[str] | None = None) -> list[Drawable]:
    fig = body.fig
    r, hz = fig.head_r, fig.head_z
    parts: list[Drawable] = []
    for side in (1.0, -1.0):
        root = (r * 0.66 * side, r * 0.4, hz - r * 0.55)
        tip = (r * 0.72 * side, r * 0.36, hz - drop)
        parts.append(lock(body, root, tip, (2.3, 1.5), hair, shade, 0.3, skip))
    return parts


# ---- 耳・角 ----


def head_front(body: Body) -> Vec3:
    """頭の正面の向き(ワールド。カメラへ振った後)."""
    return body.head_frame.dir((0.0, 1.0, 0.0))


def beast_ears(
    body: Body,
    outer: str,
    outer_shade: str,
    inner: str,
    width: float = 6.0,
    height: float = 7.0,
    spread: float = 0.55,
    tilt: float = 1.0,
    tip: str | None = None,
) -> list[Drawable]:
    """三角の獣の耳(猫・狐)。外側の板と、表からだけ見える内側の板。右耳は Pose.ear_flick の量だけ外へ倒れる.

    spread は付け根の左右の位置(頭の半径に対する割合)、tilt は先を外へ倒す量。
    """
    fig, pose = body.fig, body.pose
    r, hz = fig.head_r, fig.head_z
    parts: list[Drawable] = []
    front = head_front(body)
    for side in (1.0, -1.0):
        flick = pose.ear_flick if side > 0 else 0.0
        bx = r * spread * side
        base_z = hz + r * math.sqrt(max(0.0, 1.0 - spread * spread)) - 1.5
        inner_x, outer_x = bx - width * 0.45 * side, bx + width * 0.55 * side
        tip_p = (bx + tilt * side * (1.0 + 2.5 * flick), -0.8, base_z + height * (1.0 - 0.3 * flick))
        a, b = (inner_x, 0.3, base_z), (outer_x, 0.3, base_z - 1.2)
        pts = [body.head(a), body.head(tip_p, 0.25), body.head(b)]
        parts.append(Plate(pts, outer, outer_shade, front=front, outline_skip={outer, outer_shade}))
        ia = add(a, ((outer_x - inner_x) * 0.22, 0.35, 0.6))
        ib = add(b, ((inner_x - outer_x) * 0.22, 0.35, 0.9))
        it = add(tip_p, (-tilt * side * 0.3, 0.35, -height * 0.32))
        parts.append(Plate([body.head(ia), body.head(it, 0.25), body.head(ib)], inner, None, front=front, cull_back=True, outline=None, bias=0.02))
        if tip:
            ta = add(tip_p, ((inner_x - tip_p[0]) * 0.3, 0.05, -height * 0.3))
            tb = add(tip_p, ((outer_x - tip_p[0]) * 0.3, 0.05, -height * 0.3))
            parts.append(Plate([body.head(ta), body.head(tip_p, 0.25), body.head(tb)], tip, None, front=front, outline=None, bias=0.03))
    return parts


def horns(body: Body, color: str, shade: str, spread: float = 0.42, height: float = 7.0, base_radius: float = 1.9, curve: float = 1.5, forward: float = 2.5) -> list[Drawable]:
    """額から上へ伸びる角(鬼)。付け根を太く、先を細く、少し外へ反らす."""
    fig = body.fig
    r, hz = fig.head_r, fig.head_z
    parts: list[Drawable] = []
    for side in (1.0, -1.0):
        base = (r * spread * side, forward, hz + r * 0.78)
        mid = (r * spread * side + curve * 0.4 * side, forward - 0.6, hz + r * 0.78 + height * 0.55)
        tip = (r * spread * side + curve * side, forward - 1.6, hz + r * 0.78 + height)
        parts.append(Ribbon([body.head(base), body.head(mid), body.head(tip)], [body.r(base_radius), body.r(base_radius * 0.7), body.r(0.5)], lambda _z: (color, shade)))
    return parts


def tail(
    body: Body,
    path: list[Vec3],
    radii: list[float],
    fill: str,
    shade: str,
    swish: float = 2.0,
    tip: tuple[str, str] | None = None,
    tip_from: int = -2,
) -> list[Drawable]:
    """尾。path は付け根から先への点(上半身のローカル)。先ほど左右に振れ(swish)、遅れてついてくる.

    tip を渡すと、path の tip_from 番目から先を別の色にする(狐の尾の白い先)。
    """
    pts = tail_points(body, path, swish)
    keep = {fill, shade} | ({tip[0], tip[1]} if tip else set())
    parts: list[Drawable] = [Ribbon(pts, [body.r(r) for r in radii], lambda _z: (fill, shade), outline_skip=keep)]
    if tip:
        start = len(path) + tip_from
        parts.append(Ribbon(pts[start:], [body.r(r) for r in radii[start:]], lambda _z: tip, outline_skip=keep, bias=0.01))
    return parts


def tail_points(body: Body, path: list[Vec3], swish: float) -> list[Vec3]:
    """尾の点(ワールド)。先ほど左右に振れ、遅れてついてくる."""
    s = math.sin(2 * math.pi * body.pose.phase)
    n = len(path) - 1
    pts = []
    for i, p in enumerate(path):
        k = i / n
        pts.append(body.lagged(add(p, (swish * s * k * k, 0.0, 0.0)), 1.4 * k))
    return pts


# ---- かぶり物 ----


def helm(body: Body, metal: str, shade: str, slit: str, light: str | None = None, extra: list[SpherePatch] | None = None, eyes: list[SphereStamp] | None = None, grow: float = 0.8) -> Ball:
    """頭を覆う兜。目の高さに横長の覗き穴(slit)。extra は鼻筋・額の飾りなどの模様."""
    fig = body.fig
    patches = [SpherePatch([(-58, -3), (58, -3), (58, -13), (-58, -13)], slit), *(extra or [])]
    return Ball(body.head_frame, body.head_center_local(), body.r(fig.head_r + grow), metal, shade, patches=patches, stamps=eyes or [])  # type: ignore[arg-type]


# ---- 服の小物 ----


def neck_ring(body: Body, z_top: float, z_bot: float, rx: float, ry: float, fill: str, shade: str, hem: Callable[[float], float] | None = None, light: str | None = None) -> Frustum:
    """首まわりの短い筒(襟・スカーフ・羊毛の襟)。前傾で傾けない(短い筒を傾けると見下ろしで縦に伸びる: 落とし穴)."""
    rings = [(z_top, rx * 0.85, ry * 0.85), (z_bot, rx, ry)]
    return Frustum(body.frame, body.rings(rings), lit(fill, shade, light), sway=lambda z: (0.0, body.lean_y(z / body.scale) * body.scale), hem=hem, outline_skip={fill, shade})


def pauldron(body: Body, right: bool, radius: float, metal: str, shade: str, light: str | None = None, spike: str | None = None) -> list[Drawable]:
    """肩当て(肩の球)。spike を渡すと、とげを1本立てる."""
    fig = body.fig
    sx = (fig.shoulder_x + 0.8) * (1 if right else -1)
    center = (sx, 0.0, fig.shoulder_z + 1.2)
    shine = [SpherePatch(ellipse(-30, 40, 30, 22), light)] if light else None
    parts: list[Drawable] = [Ball(body.frame, body.up_local(center), body.r(radius), metal, shade, bias=0.3, patches=shine)]
    if spike:
        base = body.up((sx * 1.1, 0.0, fig.shoulder_z + radius * 0.9))
        tip = body.up((sx * 1.45, -0.5, fig.shoulder_z + radius + 4.5))
        parts.append(tube(base, tip, body.r(1.6), body.r(0.4), spike, None, bias=0.35))
    return parts


# 全キャラに共通の色キー(キャラのパレットは {**BASE_COLORS, ...} で作る)
BASE_COLORS: dict[str, str] = {
    OUTLINE: "#1c1626",  # 輪郭(黒紫)
    "z": "rgba(0,0,0,0.35)",  # 足元の影
    "X": "#ffffff",  # 目の光
}
