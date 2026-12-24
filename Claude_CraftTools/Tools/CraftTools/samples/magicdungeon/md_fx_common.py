"""どの魔法にも使うエフェクト(溜めの光・放つ光・魔法を拾う)と、通常攻撃の当たり・ボスの予兆.

溜めの光と放つ光は、キャラのシートの一覧の castPoints(詠唱の点)に、使った魔法の属性のものを重ねる。
当たりの火花は物理の攻撃なので属性の色にせず、白と黄色の1色にする。
"""

from __future__ import annotations

import math

import md_fx as fx
from md_fx import FxTime, Pen
from sprite_api import ease_in, ease_out, lerp

ORIGIN: fx.Vec = (0.0, 0.0, 0.0)

# 当たりの火花(物理)と、予兆(危険)の色
IMPACT = fx.Element("#ffffff", "#fff2a8", "#ffc850", "#ff6a3a", "#3a1408")
DANGER = fx.Element("#fff0f0", "#ff9a9a", "#ff4a4a", "#b01830", "#300810")

# ---- 溜めの光(詠唱の点に重ねる・ループ) ----
CHARGE_RADIUS = 3.4
CHARGE_PULSE = 0.6
CHARGE_MOTES = 5
CHARGE_REACH = 11.0  # 光の粒が集まり始める距離
CHARGE_SWIRL_DEG = 160.0  # 粒が集まるまでに回る角度


def cast_charge(pen: Pen, tm: FxTime) -> None:
    """光の粒が渦を巻いて集まり、芯が脈打つ."""
    r = CHARGE_RADIUS + CHARGE_PULSE * math.sin(2 * math.pi * 2 * tm.t)
    for i in range(CHARGE_MOTES):
        k = (tm.t + i / CHARGE_MOTES) % 1.0
        a = math.radians(i * 360.0 / CHARGE_MOTES + CHARGE_SWIRL_DEG * k)
        d = lerp(CHARGE_REACH, r + 0.5, ease_in(k))
        pen.dot((math.cos(a) * (d + 1.5), math.sin(a) * (d + 1.5), 0.0), "f")
        pen.dot((math.cos(a) * d, math.sin(a) * d, 0.0), "L" if k > 0.5 else "M")
    pen.ring(ORIGIN, r + 2.5, 1.0, lambda x, y, _d: None if fx.dither(x, y, 0.5) else "h")
    pen.glow(ORIGIN, r)


# ---- 放つ光(詠唱の点に重ねる) ----
RELEASE_RAYS = 8


def cast_release(pen: Pen, tm: FxTime) -> None:
    """光が弾けて輪が広がり、筋が飛んで消える."""
    t = tm.t
    r = lerp(4.0, 15.0, ease_out(t))
    pen.ring(ORIGIN, r, lerp(3.0, 1.0, t), lambda x, y, _d: None if fx.dither(x, y, t * t) else ("L" if t < 0.5 else "M"))
    for i in range(RELEASE_RAYS):
        a = math.radians(i * 360.0 / RELEASE_RAYS + 22.5)
        c, s = math.cos(a), math.sin(a)
        pen.line((c * r * 0.6, s * r * 0.6, 0.0), (c * r * 1.1, s * r * 1.1, 0.0), fx.faded("L", t))
    if t < 0.7:
        pen.glow(ORIGIN, lerp(7.0, 2.0, t / 0.7))


# ---- 魔法を拾う(拾ったキャラの足元に重ねる・奥と手前) ----
ABSORB_MOTES = 6
ABSORB_TOP = 30.0  # 光の粒が昇りきる高さ
ABSORB_CHEST = fx.CHEST_HEIGHT  # 拾うのはプレイヤーだけなので、人間大の胸の高さ
RING_RATIO = fx.RING_RATIO


def absorb(pen: Pen, tm: FxTime) -> None:
    """足元の輪が縮み、光の粒が渦を巻いて昇って胸に集まる."""
    t = tm.t
    pen.ring(ORIGIN, lerp(16.0, 4.0, ease_in(t)), 1.5, lambda x, y, _d: None if fx.dither(x, y, t) else "L", RING_RATIO)
    for i in range(ABSORB_MOTES):
        k = fx.window(t, i * 0.06, 0.55 + i * 0.06)
        if k <= 0.0 or k >= 1.0:
            continue
        a = math.radians(i * 360.0 / ABSORB_MOTES + 300.0 * k)
        d = lerp(13.0, 2.0, k)
        p = (math.cos(a) * d, math.sin(a) * d * RING_RATIO, lerp(0.0, ABSORB_TOP, k) - lerp(0.0, ABSORB_TOP - ABSORB_CHEST, k * k))
        pen.sparkle(p, 1.0 if k < 0.6 else 2.0, "L", "W")
    flash = fx.window(t, 0.6, 1.0)
    if flash > 0.0:
        pen.glow((0.0, 0.0, ABSORB_CHEST), lerp(6.0, 2.0, flash), ground_y=0.0)


# ---- 通常攻撃の当たり ----
def hit_thrust(pen: Pen, tm: FxTime) -> None:
    """突きの当たり: 4本の長い筋と斜めの短い筋の星が光り、輪と火の粉が散る."""
    t = tm.t
    long_ray = lerp(8.0, 3.0, t)
    for i in range(4):
        a = math.radians(i * 90.0)
        pen.line(ORIGIN, (math.cos(a) * long_ray, math.sin(a) * long_ray, 0.0), fx.faded("L", t * 0.8))
        b = math.radians(i * 90.0 + 45.0)
        pen.line(ORIGIN, (math.cos(b) * long_ray * 0.5, math.sin(b) * long_ray * 0.5, 0.0), fx.faded("M", t))
    pen.ring(ORIGIN, lerp(3.0, 11.0, ease_out(t)), 1.0, lambda x, y, _d: None if fx.dither(x, y, t) else "M")
    for i in range(4):
        a = math.radians(i * 90.0 + 30.0)
        d = lerp(4.0, 12.0, t)
        pen.dot((math.cos(a) * d, math.sin(a) * d, 0.0), fx.faded("D", t * 0.7))
    if t < 0.6:
        pen.glow(ORIGIN, lerp(5.0, 2.0, t / 0.6))


SLASH_HALF = 12.0  # 斬りの線の半分の長さ
SLASH_BULGE = 3.5  # 線が攻撃の向きへふくらむ量


def hit_slash(pen: Pen, tm: FxTime) -> None:
    """斬りの当たり: 攻撃の向きに直角な弧が、片端から一気に走って消える."""
    reveal = min(1.0, (tm.frame + 1) / 2)
    fade = fx.window(tm.t, 0.5, 1.0)
    steps = 12
    pts = [pen.along(SLASH_BULGE * (1 - s * s), s * SLASH_HALF, 0.0) for s in (-1 + 2 * i / steps for i in range(steps + 1))]
    shown = math.ceil(steps * reveal)
    for i in range(shown):
        s = -1 + 2 * (i + 0.5) / steps
        width = 1.8 * (1 - s * s) + 0.5
        pen.capsule(pts[i], pts[i + 1], width + 1.0, width + 1.0, fx.faded("h", fade))
        pen.capsule(pts[i], pts[i + 1], width, width, fx.faded("W", fade))
    for i in range(3):
        d = lerp(2.0, 10.0, tm.t) + i * 2.0
        pen.dot(pen.along(d, (i - 1) * 4.0), fx.faded("L", fade))


FANG_COUNT = 3
FANG_SPACING = 5.0
FANG_LENGTH = 7.0
FANG_HALF = 1.6  # 牙の付け根の幅の半分(太いと縁取りと合わせて「T」の字に見える)


def hit_bite(pen: Pen, tm: FxTime) -> None:
    """噛みつきの当たり: 上下の牙が閉じて、閉じた瞬間に火花が散る."""
    t = tm.t
    close = ease_in(fx.window(t, 0.0, 0.45))
    gap = lerp(10.0, 1.0, close)
    fade = fx.window(t, 0.55, 1.0)
    if fade < 1.0:
        for i in range(FANG_COUNT):
            x = (i - (FANG_COUNT - 1) / 2) * FANG_SPACING
            for sign in (-1.0, 1.0):
                base = sign * (gap + FANG_LENGTH)
                tip = sign * gap
                pts = [(x - FANG_HALF, base, 0.0), (x + FANG_HALF, base, 0.0), (x, tip, 0.0)]
                if fade > 0.0:
                    pen.poly(pts, fx.faded("X", fade), flat=True)
                else:
                    pen.solid(pts, "X", "L", "I")
    if close >= 1.0:
        k = fx.window(t, 0.45, 1.0)
        for i in range(6):
            a = math.radians(i * 60.0 + 15.0)
            d = lerp(3.0, 13.0, ease_out(k))
            pen.dot((math.cos(a) * d, math.sin(a) * d, 0.0), fx.faded("M", k))
        if k < 0.5:
            pen.glow(ORIGIN, lerp(5.0, 2.0, k * 2))


# 叩きつけ(ゴーレム): 床の衝撃(床に描く)と、舞う土煙・石(手前に描く)の2枚
SLAM_RADIUS = 32.0  # 衝撃の届く半径(一覧の areaRadius)
SLAM_CRACKS = 7
SLAM_PUFFS = 8
SLAM_CHIPS = 6


def slam_ground(pen: Pen, tm: FxTime) -> None:
    t = tm.t
    pen.ring(ORIGIN, lerp(6.0, SLAM_RADIUS, ease_out(t)), lerp(4.0, 1.0, t), lambda x, y, _d: None if fx.dither(x, y, t) else ("h" if t < 0.4 else "f"))
    reach = lerp(8.0, SLAM_RADIUS * 0.8, ease_out(fx.window(t, 0.0, 0.4)))
    gone = fx.window(t, 0.6, 1.0)
    for i in range(SLAM_CRACKS):
        a = math.radians(i * 360.0 / SLAM_CRACKS + fx.jitter(i, 0, 3, 18.0))
        c, s = math.cos(a), math.sin(a)
        pen.zigzag((c * 4.0, s * 4.0, 0.0), (c * reach, s * reach, 0.0), 4, 2.0, i + 11, fx.faded("I", gone))
    pen.disc(ORIGIN, lerp(8.0, 4.0, t), fx.faded("e", t))


def slam_debris(pen: Pen, tm: FxTime) -> None:
    t = tm.t
    for i in range(SLAM_PUFFS):
        a = math.radians(i * 360.0 / SLAM_PUFFS + 20.0)
        d = lerp(8.0, SLAM_RADIUS * 0.9, ease_out(t))
        p = (math.cos(a) * d, math.sin(a) * d, lerp(1.0, 7.0, t))
        pen.soft_disc(p, lerp(3.0, 6.0, t), "k", lerp(0.6, 0.0, t))
    for i in range(SLAM_CHIPS):
        a = math.radians(i * 360.0 / SLAM_CHIPS + fx.jitter(i, 1, 7, 25.0))
        d = lerp(4.0, SLAM_RADIUS * 0.85, t)
        h = 14.0 * math.sin(math.pi * t) * (0.7 + 0.3 * fx.hash01(i, 2, 7))
        p = (math.cos(a) * d, math.sin(a) * d, h)
        pen.disc(p, 1.2, "R")
        pen.dot((p[0] - 0.5, p[1], p[2] + 0.5), "Rl")


def guard_spark(pen: Pen, tm: FxTime) -> None:
    """防いだときの火花: 六角の輪が光って、短い筋が散る."""
    t = tm.t
    r = lerp(5.0, 10.0, ease_out(t))
    corners = [(math.cos(math.radians(60 * i + 30)) * r, math.sin(math.radians(60 * i + 30)) * r, 0.0) for i in range(6)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        pen.line(a, b, fx.faded("L", t))
    for i in range(6):
        a = math.radians(60 * i)
        pen.line((math.cos(a) * r * 0.4, math.sin(a) * r * 0.4, 0.0), (math.cos(a) * r * 0.8, math.sin(a) * r * 0.8, 0.0), fx.faded("W", t))
    if t < 0.5:
        pen.glow(ORIGIN, lerp(4.0, 2.0, t * 2))


# ---- 予兆(床に描く・ループ) ----
WARN_RADIUS = 36.0
WARN_DASH_DEG = 30.0


def warn_circle(radius: float) -> fx.Paint:
    """攻撃の落ちる・届く範囲の予告: 縁の輪が脈打ち、内側の点線の輪が回り、中が淡く光る."""

    def paint(pen: Pen, tm: FxTime) -> None:
        beat = fx.pulse(tm.t, 2.0)
        pen.disc(ORIGIN, radius - 1.0, lambda x, y: None if fx.dither(x, y, 0.75 - 0.3 * beat) else "g")
        pen.ring(ORIGIN, radius, 2.0, "M" if beat > 0.5 else "D")
        spin = 90.0 * tm.t
        pen.ring(ORIGIN, radius - 5.0, 1.0, lambda _x, _y, deg: "h" if (deg + spin) % WARN_DASH_DEG < WARN_DASH_DEG / 2 else None)
        for i in range(4):
            a = math.radians(i * 90.0 + 45.0)
            c, s = math.cos(a), math.sin(a)
            inner = radius * lerp(0.35, 0.25, beat)
            pen.line((c * inner, s * inner, 0.0), (c * (inner + 4.0), s * (inner + 4.0), 0.0), "L")

    return paint


# ---- 書き出す一覧 ----
def _cast_effects() -> list[fx.Effect]:
    effects: list[fx.Effect] = []
    for element in fx.ELEMENTS:
        palette = fx.element_palette(element)
        effects.append(fx.Effect(f"Effects/Cast/charge_{element}", "FX_Cast", "cast_charge", fx.fx_canvas(32, 32, (16, 16)), cast_charge, palette))
        effects.append(fx.Effect(f"Effects/Cast/release_{element}", "FX_Cast", "cast_release", fx.fx_canvas(40, 40, (20, 20)), cast_release, palette))
        effects.append(fx.Effect(f"Effects/Pickup/absorb_{element}", "FX_Pickup", "absorb", fx.fx_canvas(48, 56, (24, 44)), absorb, palette, layer=fx.SPLIT))
    return effects


IMPACT_PALETTE = fx.palette_of(IMPACT)

EFFECTS: list[fx.Effect] = [
    *_cast_effects(),
    fx.Effect("Effects/Hit/thrust", "FX_Hit", "hit_thrust", fx.fx_canvas(32, 32, (16, 16)), hit_thrust, IMPACT_PALETTE),
    fx.Effect("Effects/Hit/slash", "FX_Hit", "hit_slash", fx.fx_canvas(48, 48, (24, 24), 8), hit_slash, IMPACT_PALETTE),
    fx.Effect("Effects/Hit/bite", "FX_Hit", "hit_bite", fx.fx_canvas(40, 40, (20, 20)), hit_bite, IMPACT_PALETTE),
    fx.Effect("Effects/Hit/slam_ground", "FX_Hit", "hit_slam", fx.fx_canvas(80, 80, (40, 40)), slam_ground, IMPACT_PALETTE, layer=fx.GROUND, meta={"areaRadius": SLAM_RADIUS}),
    fx.Effect("Effects/Hit/slam_debris", "FX_Hit", "hit_slam", fx.fx_canvas(80, 72, (40, 44)), slam_debris, IMPACT_PALETTE, meta={"areaRadius": SLAM_RADIUS}),
    fx.Effect("Effects/Hit/guard", "FX_Hit", "hit_guard", fx.fx_canvas(32, 32, (16, 16)), guard_spark, fx.element_palette("arcane")),
    fx.Effect("Effects/Telegraph/warn_circle", "FX_Telegraph", "warn", fx.fx_canvas(80, 80, (40, 40)), warn_circle(WARN_RADIUS), fx.palette_of(DANGER), layer=fx.GROUND, meta={"areaRadius": WARN_RADIUS}),
]
