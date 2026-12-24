"""企画書の魔法(全20種類)のエフェクト。色は魔法の属性のパレット(md_fx.SPELLS)で決まる.

置き方(一覧の pivot):
    射撃の弾  … 弾の真下の床。弾は胸の高さ(SHOT_HEIGHT)に浮かせて描き、真下に影を落とす。8方向(行 = 進む向き)
    着弾・爆発 … 当たった点の真下の床
    範囲・設置 … 範囲の中心の床。範囲の半径は一覧の areaRadius(画素)。Unity はこの半径をゲームの半径に合わせて拡大する
    キャラに付く物(身体強化・回復・ブリンク・凍結) … キャラの足元
        身体強化・回復・ドレインの吸収・凍結は、ボス用の大きい版(シート名の末尾 _large、md_fx.BODY_SCALES)も書き出す
"""

from __future__ import annotations

import math
from collections.abc import Callable

import md_fx as fx
import md_fx_common as common
from md_fx import FxTime, Pen
from sprite_api import ANCHOR, ease_in, ease_out, lerp

ORIGIN: fx.Vec = (0.0, 0.0, 0.0)
# 弾が浮く高さ。人間大のキャラの胸(md_fx.CHEST_HEIGHT)より少し下で、弾の影と離れすぎない高さ。
# 詠唱の点(一覧の castPoints)の高さはキャラごとに違うので、そろえていない(弾は放った後、この高さを飛ぶ)
SHOT_HEIGHT = 14.0
SHOT_CANVAS = fx.fx_canvas(56, 56, (28, 38), 8)
SHADOW_RY = 1.6
RING_RATIO = fx.RING_RATIO
FLOOR_Y = ANCHOR[1] + 1  # 崩れた塊が積もる高さ(描く座標)


def shot_shadow(pen: Pen, r: float = 4.0) -> None:
    pen.disc(ORIGIN, r, "s", ry=SHADOW_RY, raised=False)


def linspace(n: int) -> list[float]:
    """-1〜1 を n 等分した点."""
    return [-1.0 + 2.0 * i / (n - 1) for i in range(n)]


# =====================================================================
# 射撃
# =====================================================================

# ---- ファイアボール ----
FIRE_TAIL = 14.0
FIRE_TAIL_STEPS = 7
FIRE_EMBERS = 3


def fireball_shot(pen: Pen, tm: FxTime) -> None:
    """炎の玉。尾の炎が揺らめき、火の粉が後ろへこぼれる."""
    shot_shadow(pen)
    for i in range(FIRE_TAIL_STEPS, 0, -1):
        k = i / FIRE_TAIL_STEPS
        p = pen.along(-k * FIRE_TAIL, fx.jitter(i, tm.frame, 5, 1.3) * k, SHOT_HEIGHT + fx.jitter(i, tm.frame, 9, 1.0) * k)
        r = lerp(4.0, 1.0, k)
        pen.disc(p, r + 1.0, "f")
        pen.disc(p, r, "D" if k > 0.55 else "M")
    for i in range(FIRE_EMBERS):
        k = (tm.t + i / FIRE_EMBERS) % 1.0
        pen.dot(pen.along(-6.0 - 12.0 * k, fx.jitter(i, 0, 3, 3.0), SHOT_HEIGHT + 4.0 * k), "L" if k < 0.5 else "D")
    pen.glow(pen.along(1.0, 0.0, SHOT_HEIGHT), 4.6 + 0.5 * math.sin(2 * math.pi * 2 * tm.t))


# ---- 敵の魔法使いの通常攻撃(魔法弾)。魔法の一覧(md_fx.SPELLS)には入らない ----
MAGEBOLT_ELEMENT = "dark"
MAGEBOLT_TAIL = 8.0
MAGEBOLT_TAIL_STEPS = 4
MAGEBOLT_RADIUS = 3.6


def magebolt_shot(pen: Pen, tm: FxTime) -> None:
    """紫の小さな光の玉。短い尾が揺れる(ファイアボールより小さく、弱い攻撃と分かるように)."""
    shot_shadow(pen, 3.0)
    for i in range(MAGEBOLT_TAIL_STEPS, 0, -1):
        k = i / MAGEBOLT_TAIL_STEPS
        p = pen.along(-k * MAGEBOLT_TAIL, fx.jitter(i, tm.frame, 7, 1.0) * k, SHOT_HEIGHT)
        pen.disc(p, lerp(2.6, 0.8, k), "f" if k > 0.5 else "M")
    pen.glow(pen.along(0.5, 0.0, SHOT_HEIGHT), MAGEBOLT_RADIUS + 0.4 * math.sin(2 * math.pi * 2 * tm.t))


def magebolt_hit(pen: Pen, tm: FxTime) -> None:
    """魔法弾の当たり: 小さな輪が広がり、斜めにきらめきが散る."""
    t = tm.t
    pen.ring(ORIGIN, lerp(2.0, 9.0, ease_out(t)), 1.5, lambda x, y, _d: None if fx.dither(x, y, t) else "M")
    for i in range(4):
        a = math.radians(i * 90.0 + 45.0)
        d = lerp(3.0, 9.0, t)
        pen.sparkle((math.cos(a) * d, math.sin(a) * d, 0.0), 1.0, "L", "W")
    if t < 0.5:
        pen.glow(ORIGIN, lerp(3.5, 1.5, t * 2))


EXPLOSION_TONGUES = 3


def explosion(radius: float, rocks: bool, core: float = 1.0) -> fx.Paint:
    """爆発: 白い閃き → 炎の塊がふくらんで昇る → 煙になって散る。床には焦げと衝撃の輪.

    core は炎の塊・飛び散る岩の大きさの倍率(輪と煙の広がりは radius のまま)。メテオは範囲いっぱいに炎を広げるため大きくする。
    """

    def paint(pen: Pen, tm: FxTime) -> None:
        t = tm.t
        pen.disc(ORIGIN, radius * lerp(0.5, 0.85, t), fx.faded("e", 0.65 + 0.35 * t))
        pen.ring(ORIGIN, lerp(radius * 0.3, radius, ease_out(t)), lerp(3.0, 1.0, t), lambda x, y, _d: None if fx.dither(x, y, t) else ("L" if t < 0.35 else "M"))
        smoke = fx.window(t, 0.35, 1.0)
        for i in range(6):
            if smoke <= 0.0:
                break
            a = math.radians(i * 60.0 + 15.0)
            spread = radius * 0.45 * (0.6 + 0.4 * smoke)
            p = (math.cos(a) * spread, math.sin(a) * spread * 0.5, lerp(radius * 0.4, radius * 1.05, smoke))
            pen.soft_disc(p, lerp(3.0, radius * 0.24, smoke), "k", lerp(0.6, 0.0, smoke))
        burn = fx.window(t, 0.45, 0.8)
        if t < 0.8:
            grow = ease_out(fx.window(t, 0.0, 0.4))
            r = lerp(radius * 0.25, radius * 0.55, grow) * (1.0 - 0.5 * burn) * core
            h = lerp(radius * 0.25, radius * 0.6, t) * core
            for i in range(5):
                a = math.radians(i * 72.0 + 30.0)
                off = r * 0.5
                p = (math.cos(a) * off, math.sin(a) * off * 0.5, h + math.sin(a) * off * 0.6)
                pen.disc(p, r * 0.6, fx.faded("D", burn))
            # 玉の上へ舐めるように伸びる炎(丸いだけだと平たい円盤に見える)
            for i in range(EXPLOSION_TONGUES):
                x = (i - (EXPLOSION_TONGUES - 1) / 2) * r * 0.45
                tip = r * (0.9 + 0.5 * fx.hash01(i, tm.frame, 12)) * (1.0 - burn)
                pen.capsule((x, 0.0, h + r * 0.3), (x * 1.2, 0.0, h + r * 0.3 + tip), r * 0.28, 0.5, fx.faded("M", burn), 0.0)
            pen.glow((0.0, 0.0, h), r, ground_y=0.0)
        for i in range(8):
            a = math.radians(i * 45.0 + fx.jitter(i, 0, 4, 15.0))
            d = lerp(4.0, radius * 1.05, ease_out(t))
            h = radius * 0.6 * math.sin(math.pi * t) * (0.5 + 0.5 * fx.hash01(i, 1, 4))
            pen.dot((math.cos(a) * d, math.sin(a) * d * 0.6, h), "L" if t < 0.5 else "D")
        if rocks:
            for i in range(6):
                a = math.radians(i * 60.0 + 25.0)
                d = lerp(radius * 0.2, radius * 0.95, t)
                h = radius * 0.5 * math.sin(math.pi * t) * (0.6 + 0.4 * fx.hash01(i, 2, 8))
                p = (math.cos(a) * d, math.sin(a) * d * 0.7, h)
                pen.disc(p, 1.6 * core, "r")
                pen.disc((p[0] - 0.4, p[1], p[2] + 0.4), 1.0 * core, "R")

    return paint


# ---- アイスランス ----
LANCE_FRONT, LANCE_BACK, LANCE_WIDTH = 9.0, 8.0, 2.4
FROST_BITS = 5


def icelance_shot(pen: Pen, tm: FxTime) -> None:
    """氷の槍。冷気の尾を引き、稜線を光が走る."""
    shot_shadow(pen, 5.0)
    h = SHOT_HEIGHT
    pen.capsule(pen.along(-LANCE_BACK + 1.0, 0.0, h), pen.along(-LANCE_BACK - 8.0, 0.0, h), 2.0, 0.5, fx.faded("h", 0.3))
    for i in range(FROST_BITS):
        k = (tm.t + i / FROST_BITS) % 1.0
        pen.dot(pen.along(-LANCE_BACK - 10.0 * k, fx.jitter(i, 0, 2, 3.0) * k, h + fx.jitter(i, 1, 2, 2.0) * k), fx.faded("L", k))
    body = [pen.along(LANCE_FRONT, 0.0, h), pen.along(2.0, LANCE_WIDTH, h), pen.along(-LANCE_BACK, 0.0, h), pen.along(2.0, -LANCE_WIDTH, h)]
    pen.solid(body, "L", "M", "I", "W")
    pen.line(pen.along(LANCE_FRONT - 2.0, 0.0, h), pen.along(-LANCE_BACK + 2.0, 0.0, h), "W")
    pen.dot(pen.along(lerp(6.0, -5.0, tm.t), 0.0, h), "X")


ICE_SHARDS = 7


def ice_shatter(spread: float, size: float) -> fx.Paint:
    """氷が砕ける: 欠片が飛んで落ち、冷気が輪になって広がる."""

    def paint(pen: Pen, tm: FxTime) -> None:
        t = tm.t
        h0 = SHOT_HEIGHT
        pen.ring((0.0, 0.0, h0), lerp(3.0, spread * 0.8, ease_out(t)), 1.5, lambda x, y, _d: None if fx.dither(x, y, t) else "h")
        for i in range(ICE_SHARDS):
            a = math.radians(i * 360.0 / ICE_SHARDS + fx.jitter(i, 0, 6, 20.0))
            d = lerp(2.0, spread, ease_out(t))
            h = h0 + 6.0 * math.sin(math.pi * t) * fx.hash01(i, 1, 6) - 10.0 * t * t
            c = (math.cos(a) * d, math.sin(a) * d * 0.5, max(1.0, h))
            s = size * (1.0 - 0.6 * t)
            if t < 0.6:
                pen.solid([(c[0], c[1], c[2] + s), (c[0] + s * 0.7, c[1], c[2]), (c[0], c[1], c[2] - s), (c[0] - s * 0.7, c[1], c[2])], "L", "M", "I")
            else:
                pen.dot(c, "L")
        if t < 0.4:
            pen.glow((0.0, 0.0, h0), lerp(5.0, 2.0, t / 0.4), ground_y=0.0)

    return paint


# ---- カマイタチ ----
BLADE_HALF = 11.0
BLADE_BULGE = 4.0
BLADE_STEPS = 13


def kamaitachi_shot(pen: Pen, tm: FxTime) -> None:
    """風の刃: 進む向きに直角な三日月。後ろに風の筋を引く."""
    shot_shadow(pen, 6.0)
    h = SHOT_HEIGHT - 2.0
    for s in (-0.7, 0.0, 0.7):
        pen.line(pen.along(-3.0, s * 8.0, h), pen.along(-12.0 - 3.0 * fx.pulse(tm.t, 2.0), s * 8.0, h), fx.faded("h", 0.3))
    beat = 1.0 + 0.15 * math.sin(2 * math.pi * 2 * tm.t)
    ss = linspace(BLADE_STEPS)
    pts = [pen.along(BLADE_BULGE * (1 - s * s) - 2.0, s * BLADE_HALF, h) for s in ss]
    for i in range(BLADE_STEPS - 1):
        s = (ss[i] + ss[i + 1]) / 2
        w = (0.6 + 1.8 * (1 - s * s)) * beat
        pen.capsule(pts[i], pts[i + 1], w + 1.0, w + 1.0, "h")
    for i in range(BLADE_STEPS - 1):
        s = (ss[i] + ss[i + 1]) / 2
        w = (0.6 + 1.8 * (1 - s * s)) * beat
        pen.capsule(pts[i], pts[i + 1], w, w, "L")
        if abs(s) < 0.55:
            pen.line(pts[i], pts[i + 1], "W")
    for i in range(2):
        a = 2 * math.pi * (tm.t + i / 2)
        pen.dot(pen.along(-4.0 + 2.0 * math.cos(a), BLADE_HALF * 0.6 * math.sin(a), h + 2.0 * math.cos(a)), "M")


def gust_hit(pen: Pen, tm: FxTime) -> None:
    """風の刃の当たり: 交差する2本の切り傷と、回る風の弧."""
    t = tm.t
    c = (0.0, 0.0, 10.0)
    fade = fx.window(t, 0.4, 1.0)
    for i, (dx, dh) in enumerate(((7.0, 7.0), (7.0, -7.0))):
        if tm.frame >= i:
            pen.capsule((c[0] - dx, 0.0, c[2] - dh), (c[0] + dx, 0.0, c[2] + dh), 1.2, 0.4, fx.faded("W", fade), 0.0)
    r = lerp(4.0, 13.0, ease_out(t))
    spin = 200.0 * t
    pen.ring(c, r, 1.0, lambda x, y, deg: None if fx.dither(x, y, t) or (deg + spin) % 120.0 > 60.0 else "h")


# ---- チェインライトニング ----
def chain_shot(pen: Pen, tm: FxTime) -> None:
    """電撃の玉: 小さな稲妻が四方へはね、後ろにぎざぎざの尾を引く."""
    shot_shadow(pen, 3.5)
    h = SHOT_HEIGHT
    tail = pen.along(-13.0, 0.0, h)
    pen.zigzag(pen.along(-2.0, 0.0, h), tail, 4, 2.0, tm.frame + 3, "M")
    for i in range(4):
        a = math.radians(i * 90.0 + fx.jitter(i, tm.frame, 7, 40.0))
        end = (math.cos(a) * 7.0, math.sin(a) * 3.5, h + math.sin(a) * 4.0)
        pen.zigzag((0.0, 0.0, h), end, 3, 1.5, tm.frame * 5 + i, "L", 0.0)
    pen.glow((0.0, 0.0, h), 3.2)


CHAIN_LENGTH = 64.0  # つなぐ稲妻の長さ(一覧の lengthPx)。Unity で2体の間の長さに伸ばし、向きに回す


def chain_arc(pen: Pen, tm: FxTime) -> None:
    """敵から敵へ飛ぶ稲妻(横向き。左端が始まり)。コマごとに形が変わる."""
    fade = fx.window(tm.t, 0.75, 1.0)
    end = (CHAIN_LENGTH, 0.0, 0.0)
    pts = pen.zigzag(ORIGIN, end, 8, 4.0, tm.frame * 13 + 1, fx.faded("h", fade))
    for a, b in zip(pts, pts[1:]):
        pen.capsule(a, b, 1.0, 1.0, fx.faded("h", fade))
    for a, b in zip(pts, pts[1:]):
        pen.line(a, b, fx.faded("W", fade))
    mid = pts[len(pts) // 2]
    pen.zigzag(mid, (mid[0] + 10.0, mid[1] + (6.0 if tm.frame % 2 else -6.0), 0.0), 3, 1.5, tm.frame + 40, fx.faded("L", fade))


def zap_hit(pen: Pen, tm: FxTime) -> None:
    """電撃の当たり: 稲妻の筋が四方へ走り、真ん中が光る."""
    t = tm.t
    for i in range(5):
        a = math.radians(i * 72.0 + fx.jitter(i, tm.frame, 9, 20.0))
        reach = lerp(6.0, 13.0, ease_out(t))
        pen.zigzag(ORIGIN, (math.cos(a) * reach, math.sin(a) * reach, 0.0), 3, 2.0, tm.frame * 7 + i, fx.faded("L", t))
    pen.ring(ORIGIN, lerp(3.0, 10.0, t), 1.0, lambda x, y, _d: None if fx.dither(x, y, t) else "M")
    if t < 0.6:
        pen.glow(ORIGIN, lerp(5.0, 2.0, t / 0.6))


# ---- ホーリーアロー ----
def arrow_shot(pen: Pen, tm: FxTime) -> None:
    """光の矢: 白い矢じりと光の柄。後ろに波打つ光の帯ときらめき."""
    shot_shadow(pen, 4.0)
    h = SHOT_HEIGHT
    for i in range(9):
        k = i / 8
        s = math.sin(i * 0.9 - 2 * math.pi * tm.t) * 1.8 * k
        pen.dot(pen.along(-7.0 - i * 1.4, s, h), "h" if k < 0.6 else fx.faded("h", 0.5))
    pen.capsule(pen.along(4.0, 0.0, h), pen.along(-6.0, 0.0, h), 1.3, 1.0, "h")
    pen.line(pen.along(4.0, 0.0, h), pen.along(-6.0, 0.0, h), "L")
    for side in (-1.0, 1.0):
        pen.line(pen.along(-5.0, 0.0, h), pen.along(-8.0, 2.0 * side, h), "M")
    pen.solid([pen.along(9.0, 0.0, h), pen.along(3.5, 2.6, h), pen.along(4.8, 0.0, h), pen.along(3.5, -2.6, h)], "W", "L", "D")
    k = (tm.t * 2) % 1.0
    pen.sparkle(pen.along(-10.0 - 4.0 * k, 2.5 * (1 if tm.frame % 2 else -1), h), 1.0, "L", "W")


def holy_hit(pen: Pen, tm: FxTime) -> None:
    """光の矢の当たり: 縦に長い十字が光り、輪ときらめきが散る."""
    t = tm.t
    tall, wide = lerp(11.0, 4.0, t), lerp(6.0, 2.0, t)
    pen.line((0.0, 0.0, -tall), (0.0, 0.0, tall), fx.faded("W", t * 0.8), 0.0)
    pen.line((-wide, 0.0, 0.0), (wide, 0.0, 0.0), fx.faded("L", t), 0.0)
    pen.ring(ORIGIN, lerp(3.0, 11.0, ease_out(t)), 1.0, lambda x, y, _d: None if fx.dither(x, y, t) else "M")
    for i in range(4):
        a = math.radians(i * 90.0 + 45.0)
        d = lerp(4.0, 11.0, t)
        pen.sparkle((math.cos(a) * d, math.sin(a) * d, 0.0), 1.0, "L", "W")
    if t < 0.5:
        pen.glow(ORIGIN, lerp(4.0, 2.0, t * 2))


# =====================================================================
# 範囲・設置
# =====================================================================

# ---- エレクトリック(自分のまわり) ----
ELECTRIC_RADIUS = 36.0
ELECTRIC_BOLTS = 6
ELECTRIC_BOLT_HEIGHT = 18.0
ELECTRIC_WEB = 3  # 範囲の中を横切る稲妻の数
AREA_FILL_THIN = 0.7  # 範囲の中の淡い光を間引く割合


def electric(pen: Pen, tm: FxTime) -> None:
    """足元から電撃の輪が広がり、輪の上で稲妻が立ち上がって弾ける."""
    t = tm.t
    r = lerp(8.0, ELECTRIC_RADIUS, ease_out(fx.window(t, 0.0, 0.3)))
    fade = fx.window(t, 0.7, 1.0)
    # 範囲の中は薄く間引く(半透明で塗りつぶすと、暗い床の上で濁った色の円盤になる)
    pen.disc(ORIGIN, r, fx.faded("g", AREA_FILL_THIN + (1.0 - AREA_FILL_THIN) * fade))
    for i in range(ELECTRIC_WEB):
        a0 = math.radians(fx.hash01(i, tm.frame, 13) * 360.0)
        a1 = a0 + math.radians(100.0 + 80.0 * fx.hash01(i, tm.frame, 14))
        p0 = (math.cos(a0) * r * 0.9, math.sin(a0) * r * 0.9, 0.0)
        p1 = (math.cos(a1) * r * 0.9, math.sin(a1) * r * 0.9, 0.0)
        pen.zigzag(p0, p1, 6, 3.0, tm.frame * 17 + i, fx.faded("L" if i else "W", fade))
    steps = 24
    ring = [
        (math.cos(math.radians(i * 15.0)) * (r + fx.jitter(i, tm.frame, 3, 1.5)), math.sin(math.radians(i * 15.0)) * (r + fx.jitter(i, tm.frame, 3, 1.5)), 0.0)
        for i in range(steps)
    ]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        pen.line(a, b, fx.faded("L", fade))
    for i in range(ELECTRIC_BOLTS):
        a = math.radians(i * 360.0 / ELECTRIC_BOLTS + tm.frame * 17.0)
        d = r * (0.5 + 0.45 * fx.hash01(i, tm.frame, 5))
        base = (math.cos(a) * d, math.sin(a) * d, 0.0)
        top = (base[0] + fx.jitter(i, tm.frame, 6, 3.0), base[1], ELECTRIC_BOLT_HEIGHT * (0.7 + 0.3 * fx.hash01(i, tm.frame, 8)))
        pts = pen.zigzag(base, top, 3, 2.0, tm.frame * 11 + i, fx.faded("h", fade), base[1])
        for a, b in zip(pts, pts[1:]):
            pen.capsule(a, b, 1.0, 1.0, fx.faded("h", fade), base[1])
        for a, b in zip(pts, pts[1:]):
            pen.line(a, b, fx.faded("W", fade), base[1])
        pen.sparkle(base, 1.0, "L", "W", base[1])


# ---- サンドウェーブ(前方) ----
SAND_REACH = 52.0  # 波が届く距離(一覧の reachPx)
SAND_HALF = 22.0  # 届いたときの波の幅の半分(一覧の widthPx はこの2倍)
SAND_STEPS = 15


def sand_wave(pen: Pen, tm: FxTime) -> None:
    """砂の波が前へ押し寄せ、通った跡に砂が残る。最後は崩れて消える."""
    t = tm.t
    travel = ease_out(fx.window(t, 0.0, 0.8))
    collapse = fx.window(t, 0.75, 1.0)
    d = lerp(8.0, SAND_REACH, travel)
    half = lerp(10.0, SAND_HALF, travel)
    crest = lerp(7.0, 12.0, math.sin(math.pi * min(1.0, t / 0.8))) * (1.0 - collapse)
    trail = [pen.along(6.0, -8.0), pen.along(6.0, 8.0), pen.along(d - 3.0, half), pen.along(d - 3.0, -half)]
    pen.poly(trail, fx.faded("g", 0.3 + 0.7 * collapse), flat=True)
    columns = []
    for s in linspace(SAND_STEPS):
        base = pen.along(d - 4.0 * s * s, s * half)
        columns.append((base, crest * (1.0 - 0.5 * s * s), s))
    for base, h, s in sorted(columns, key=lambda c: c[0][1]):
        if h > 0.5:
            top = (base[0], base[1], h)
            pen.capsule(base, top, 1.8, 1.2, fx.faded("D" if s < 0 else "M", collapse), base[1])
            pen.capsule((base[0], base[1], h * 0.5), top, 1.2, 1.0, fx.faded("M", collapse), base[1])
            pen.dot((base[0], base[1], h + 1.0), fx.faded("L", collapse), base[1])
        else:
            pen.dot(base, fx.faded("M", collapse))
    for i in range(6):
        k = (t * 2 + i / 6) % 1.0
        s = -0.8 + 1.6 * fx.hash01(i, 0, 3)
        pen.dot(pen.along(d + 2.0 + 4.0 * k, s * half, crest + 3.0 * math.sin(math.pi * k)), fx.faded("L", max(k, collapse)))


# ---- メテオ ----
METEOR_RADIUS = 40.0  # 爆発の半径(一覧の areaRadius)
# 隕石は範囲(直径 80)の 1/3 ほどの大きさにする。小さいと予測円に対して迫力が出なかったため
METEOR_ROCK = 13.0
METEOR_ROCK_BUMPS = 9  # 岩の輪郭の頂点数(でこぼこさせる)
METEOR_ROCK_JAG = 0.26  # 頂点ごとの半径のばらつき(岩の半径に対する割合)
METEOR_START = 150.0  # 落ち始めの高さ(Unity で範囲に合わせて拡大すると、画面の上の外から落ちてくる)
METEOR_SLANT = 0.3  # 高さ 1px あたりの横のずれ(左上から斜めに落ちる)
METEOR_TAIL = 52.0  # 炎の尾の長さ
METEOR_TAIL_STEPS = 12
METEOR_EMBERS = 8
METEOR_SHADOW = (6.0, 30.0)  # 床の影の半径(落ち始め → 床に届く直前)
METEOR_IMPACT_CORE = 1.5  # 着弾の炎の塊の大きさの倍率(範囲いっぱいに広げる)


def meteor_fall(pen: Pen, tm: FxTime) -> None:
    """燃える大岩が左上から加速して落ちてくる。炎の尾を長く引き、床の影と照り返しが近づくほど大きく濃くなる(最後のコマで床に届く).

    岩の後ろに丸い光を敷くと皿に見えたので、光は進む側(右下)の三日月の炎にし、尾は岩のすぐ後ろで岩と同じ太さにする。
    """
    k = ease_in(tm.end)
    h = lerp(METEOR_START, METEOR_ROCK * 0.8, k)
    x = -METEOR_SLANT * h
    # 進む向き(画面の右下)。高さが減るぶん、横へ METEOR_SLANT 進む
    norm = math.hypot(METEOR_SLANT, 1.0)
    fwd_x, fwd_h = METEOR_SLANT / norm, -1.0 / norm
    # 床: 影(近づくほど大きく濃く)と、迫る炎の照り返し
    shadow = lerp(*METEOR_SHADOW, k)
    pen.disc(ORIGIN, shadow, "s", ry=shadow * 0.4, raised=False)
    if k > 0.5:
        glow = METEOR_SHADOW[1] * lerp(0.4, 1.0, k)
        pen.disc(ORIGIN, glow, fx.faded("g", 1.0 - k), ry=glow * 0.45, raised=False)
    # 炎の尾(遠い細い先から岩へ向かって重ねる。外側ほど暗い炎、芯は明るい)
    for i in range(METEOR_TAIL_STEPS, 0, -1):
        u = i / METEOR_TAIL_STEPS
        step = u * METEOR_TAIL
        wob = fx.jitter(i, tm.frame, 7, 2.0) * u
        p = (x - METEOR_SLANT * step + wob, 0.0, h + step)
        r = lerp(METEOR_ROCK * 1.1, 2.0, u ** 0.8)
        pen.disc(p, r + 2.0, "f", raised=True)
        pen.disc(p, r, "e" if u > 0.8 else ("D" if u > 0.5 else "M"), raised=True)
        if u < 0.6:
            pen.disc(p, r * 0.5, "L", raised=True)
    for i in range(METEOR_EMBERS):
        u = (tm.t * 1.5 + i / METEOR_EMBERS) % 1.0
        side = fx.jitter(i, 0, 11, METEOR_ROCK)
        step = METEOR_TAIL * (0.2 + 0.9 * u)
        pen.dot((x - METEOR_SLANT * step + side, 0.0, h + step + side * 0.5), "L" if u < 0.5 else "D")
    # 進む側の炎の三日月: 岩より少し前にずらした炎の円を、岩で覆って縁だけ残す
    for shift, grow, key in ((0.3, 1.12, "M"), (0.22, 1.0, "L")):
        pen.disc((x + fwd_x * METEOR_ROCK * shift, 0.0, h + fwd_h * METEOR_ROCK * shift), METEOR_ROCK * grow, key, raised=True)
    # 岩: でこぼこの輪郭を縁取って塗り、熱で光る割れ目とくぼみを入れる
    rock = []
    for j in range(METEOR_ROCK_BUMPS):
        a = math.radians(j * 360.0 / METEOR_ROCK_BUMPS + 10.0)
        r = METEOR_ROCK * (1.0 + fx.jitter(j, 0, 21, METEOR_ROCK_JAG))
        rock.append((x + math.cos(a) * r, 0.0, h + math.sin(a) * r))
    pen.solid(rock, "R", "r", "I", "Rl", ground_y=0.0)
    for a0, a1, length in ((200.0, 330.0, 0.7), (20.0, 110.0, 0.65), (250.0, 170.0, 0.6)):
        p0 = (x + math.cos(math.radians(a0)) * METEOR_ROCK * 0.15, 0.0, h + math.sin(math.radians(a0)) * METEOR_ROCK * 0.15)
        p1 = (x + math.cos(math.radians(a1)) * METEOR_ROCK * length, 0.0, h + math.sin(math.radians(a1)) * METEOR_ROCK * length)
        pen.line(p0, p1, "M", ground_y=0.0)
    for cx, ch in ((-0.35, 0.3), (0.25, 0.45), (-0.1, -0.4)):
        pen.disc((x + cx * METEOR_ROCK, 0.0, h + ch * METEOR_ROCK), METEOR_ROCK * 0.13, "r", raised=True)


# ---- フロストノヴァ(自分のまわり) ----
NOVA_RADIUS = 40.0
NOVA_SPIKES = 14


def frost_nova(pen: Pen, tm: FxTime) -> None:
    """冷気が床を凍らせながら広がり、輪の上に氷の棘が立って、最後に砕ける."""
    t = tm.t
    r = lerp(6.0, NOVA_RADIUS, ease_out(fx.window(t, 0.0, 0.6)))
    fade = fx.window(t, 0.7, 1.0)
    pen.disc(ORIGIN, r, fx.faded("g", AREA_FILL_THIN + (1.0 - AREA_FILL_THIN) * fade))
    pen.ring(ORIGIN, r, 2.0, lambda x, y, _d: None if fx.dither(x, y, fade) else "L")
    for i in range(6):
        a = math.radians(i * 60.0 + 30.0)
        pen.line((math.cos(a) * 4.0, math.sin(a) * 4.0, 0.0), (math.cos(a) * r * 0.9, math.sin(a) * r * 0.9, 0.0), fx.faded("h", 0.3 + 0.7 * fade))
    spikes = []
    for i in range(NOVA_SPIKES):
        a = math.radians(i * 360.0 / NOVA_SPIKES + fx.jitter(i, 0, 5, 10.0))
        at = NOVA_RADIUS * (0.55 + 0.45 * fx.hash01(i, 1, 5))
        if r < at:
            continue
        grow = min(1.0, (r - at) / 6.0 + 0.3)
        height = (11.0 + 5.0 * fx.hash01(i, 2, 5)) * grow * (1.0 - 0.7 * fade)
        spikes.append(((math.cos(a) * at, math.sin(a) * at), height))
    for (sx, sy), height in sorted(spikes, key=lambda s: s[0][1]):
        if fade > 0.5:
            pen.dot((sx, sy, 1.0), "L", sy)
            continue
        pen.solid([(sx - 2.8, sy, 0.0), (sx + 2.8, sy, 0.0), (sx + 0.5, sy, height)], "L", "M", "I", "W", ground_y=sy)


FROZEN_SHAPE: list[tuple[float, float]] = [(-10.0, 1.0), (-13.0, 14.0), (-9.0, 33.0), (0.0, 39.0), (9.0, 31.0), (13.0, 12.0), (10.0, 0.0)]  # (x, 高さ)
FROZEN_FACETS: list[tuple[tuple[float, float], tuple[float, float]]] = [((-9.0, 33.0), (-3.0, 20.0)), ((-3.0, 20.0), (-10.0, 6.0)), ((9.0, 31.0), (4.0, 16.0)), ((4.0, 16.0), (10.0, 3.0))]


def frozen(phase: str, body: float = 1.0) -> fx.Paint:
    """凍結(キャラを包む氷の塊)。phase: in(床から伸びて包む)/ hold(ループ。表面を光が流れる)/ break(砕ける).

    body は包むキャラの体の倍率(md_fx.BODY_SCALES)。塊の形・広がり・破片の大きさを同じ割合で広げる。
    """

    def paint(pen: Pen, tm: FxTime) -> None:
        t = tm.t
        grow = ease_out(tm.end) if phase == "in" else 1.0
        gone = t if phase == "break" else 0.0
        pen.disc(ORIGIN, 14.0 * body, fx.faded("g", gone), ry=5.0 * body, raised=False)
        if gone < 0.35:
            rise = lerp(0.25, 1.0, grow) * body
            pts = [(x * body, 0.0, h * rise) for x, h in FROZEN_SHAPE]
            pen.poly(pts, fx.faded("h", 0.35 + gone * 2), 0.0)
            for a, b in zip(pts, pts[1:] + pts[:1]):
                pen.line(a, b, fx.faded("L", gone * 2), 0.0)
            for (x0, h0), (x1, h1) in FROZEN_FACETS:
                pen.line((x0 * body, 0.0, h0 * rise), (x1 * body, 0.0, h1 * rise), fx.faded("W", gone * 2), 0.0)
            if phase == "hold":
                h = lerp(4.0, 34.0, tm.t) * body
                pen.line((-8.0 * body, 0.0, h - 3.0 * body), (-4.0 * body, 0.0, h + 1.0 * body), "X", 0.0)
        if phase == "break":
            for i in range(9):
                a = math.radians(i * 40.0 + fx.jitter(i, 0, 3, 15.0))
                d = lerp(4.0, 20.0, ease_out(t)) * body
                h = (18.0 + 10.0 * math.sin(math.pi * t) * fx.hash01(i, 1, 3) - 22.0 * t * t) * body
                c = (math.cos(a) * d, math.sin(a) * d * 0.4, max(1.0, h))
                s = 2.2 * body * (1.0 - 0.6 * t)
                pen.solid([(c[0], c[1], c[2] + s), (c[0] + s * 0.7, c[1], c[2]), (c[0], c[1], c[2] - s), (c[0] - s * 0.7, c[1], c[2])], "L", "M", "I")

    return paint


# ---- グラビティ(設置) ----
GRAVITY_RADIUS = 36.0
GRAVITY_ARMS = 3
GRAVITY_MOTES = 10


def gravity_ground(pen: Pen, tm: FxTime) -> None:
    """床の渦: 3本の腕が内へ巻き込みながら回り、真ん中が黒く沈む."""
    t = tm.t
    pen.ring(ORIGIN, GRAVITY_RADIUS, 1.0, lambda _x, _y, deg: "f" if (deg + 60.0 * t) % 20.0 < 10.0 else None)
    for arm in range(GRAVITY_ARMS):
        for i in range(40):
            u = i / 39
            r = GRAVITY_RADIUS * (1.0 - u) + 4.0
            a = math.radians(arm * 360.0 / GRAVITY_ARMS + 420.0 * u + 360.0 * t)
            key = "M" if u > 0.6 else ("h" if u > 0.25 else "f")
            pen.disc((math.cos(a) * r, math.sin(a) * r, 0.0), lerp(0.6, 1.4, u), key)
    pen.disc(ORIGIN, 6.0, "D")
    pen.disc(ORIGIN, 4.0, "I")


def gravity_motes(pen: Pen, tm: FxTime) -> None:
    """渦に吸い込まれる粒(手前に描く)と、真ん中の上に浮く暗い光."""
    for i in range(GRAVITY_MOTES):
        k = (tm.t + i / GRAVITY_MOTES) % 1.0
        r = GRAVITY_RADIUS * (1.0 - k)
        a = math.radians(i * 360.0 / GRAVITY_MOTES + 300.0 * k)
        p = (math.cos(a) * r, math.sin(a) * r, 2.0 + 6.0 * (1.0 - k))
        pen.dot(p, "L" if k > 0.5 else "h")
    pen.ring((0.0, 0.0, 6.0), 4.0 + fx.pulse(tm.t, 2.0), 1.0, "M")
    pen.disc((0.0, 0.0, 6.0), 2.5, "I")


def gravity_end(pen: Pen, tm: FxTime) -> None:
    """渦が一点に縮んで弾ける."""
    t = tm.t
    shrink = ease_in(fx.window(t, 0.0, 0.5))
    if t < 0.5:
        for arm in range(GRAVITY_ARMS):
            for i in range(20):
                u = i / 19
                r = (GRAVITY_RADIUS * (1.0 - u) + 4.0) * (1.0 - shrink)
                a = math.radians(arm * 120.0 + 420.0 * u + 720.0 * t)
                pen.disc((math.cos(a) * r, math.sin(a) * r, 0.0), 1.0, "M")
    burst = fx.window(t, 0.5, 1.0)
    if burst > 0.0:
        pen.ring((0.0, 0.0, 6.0), lerp(3.0, 18.0, ease_out(burst)), 1.5, lambda x, y, _d: None if fx.dither(x, y, burst) else "L")
        if burst < 0.5:
            pen.glow((0.0, 0.0, 6.0), lerp(6.0, 2.0, burst * 2), ground_y=0.0)
    else:
        pen.disc((0.0, 0.0, 6.0), 3.0, "I")


# ---- ポイズンミスト(設置) ----
MIST_RADIUS = 36.0
MIST_PUFFS = 12
MIST_BUBBLES = 5
MIST_BLOTCH = 2  # 床のしみのまだらの粗さ(画素)


def mist_ground(pen: Pen, tm: FxTime) -> None:
    """床の毒のしみ(まだら)と、ぷくっと弾ける泡."""

    def blotch(x: int, y: int) -> str | None:
        v = fx.hash01(x // MIST_BLOTCH, y // MIST_BLOTCH, 21)
        if v < 0.45 or fx.dither(x, y, 0.35):
            return None
        return "e" if v > 0.9 else "g"

    pen.disc(ORIGIN, MIST_RADIUS, blotch)
    pen.ring(ORIGIN, MIST_RADIUS - 1.0, 1.0, lambda x, y, _d: None if fx.dither(x, y, 0.5) else "f")
    for i in range(MIST_BUBBLES):
        a = math.radians(i * 72.0 + 20.0)
        d = MIST_RADIUS * (0.25 + 0.55 * fx.hash01(i, 0, 22))
        k = (tm.t + i / MIST_BUBBLES) % 1.0
        p = (math.cos(a) * d, math.sin(a) * d, 0.0)
        if k < 0.7:
            pen.disc(p, lerp(0.8, 2.2, k / 0.7), "M")
            pen.dot((p[0] - 0.5, p[1] - 0.5, 0.0), "L")
        else:
            pen.ring(p, 2.8, 1.0, "h")


def mist_cloud(pen: Pen, tm: FxTime) -> None:
    """ゆっくり回りながら漂う毒の雲と、立ちのぼる粒."""
    puffs = []
    for i in range(MIST_PUFFS):
        a = math.radians(i * 40.0 + 40.0 * tm.t)
        d = MIST_RADIUS * (0.15 + 0.5 * fx.hash01(i, 1, 23))
        h = 3.0 + 6.0 * fx.hash01(i, 2, 23) + 1.5 * math.sin(2 * math.pi * (tm.t + i / MIST_PUFFS))
        puffs.append(((math.cos(a) * d, math.sin(a) * d, h), 8.0 + 3.0 * fx.hash01(i, 3, 23), i))
    for p, r, i in sorted(puffs, key=lambda q: q[0][1]):
        pen.soft_disc(p, r * 1.3, "e" if i % 3 == 0 else "f", 0.3)
        pen.soft_disc((p[0] - 1.5, p[1], p[2] + 1.5), r * 0.6, "h", 0.1)
    for i in range(4):
        k = (tm.t + i / 4) % 1.0
        x = -MIST_RADIUS * 0.6 + MIST_RADIUS * 1.2 * fx.hash01(i, 4, 23)
        pen.dot((x, 0.0, 4.0 + 18.0 * k), fx.faded("L", k), 0.0)


# ---- アースウォール(設置。壁は岩の柱を並べて作る) ----
WALL_SEGMENT = 16  # Unity で柱を並べる間隔(一覧の segmentPx)
PILLAR: list[tuple[float, float]] = [(-9.0, 0.0), (-10.0, 10.0), (-8.0, 24.0), (-4.0, 31.0), (3.0, 32.0), (8.0, 26.0), (10.0, 12.0), (9.0, 0.0)]  # (x, 高さ)
PILLAR_CRACKS: list[tuple[tuple[float, float], tuple[float, float]]] = [((-5.0, 26.0), (-1.0, 18.0)), ((-1.0, 18.0), (-4.0, 9.0)), ((5.0, 20.0), (3.0, 12.0))]
PILLAR_HEIGHT = 32.0


def draw_pillar(pen: Pen, sink: float) -> None:
    """岩の柱(sink だけ床に沈めた形。床より下は描かない)."""
    pts = [(x, 0.0, max(0.0, h - sink)) for x, h in PILLAR]
    pen.solid(pts, "M", "D", "I", "L", ground_y=0.0)
    for (x0, h0), (x1, h1) in PILLAR_CRACKS:
        if min(h0, h1) - sink > 1.0:
            pen.line((x0, 0.0, h0 - sink), (x1, 0.0, h1 - sink), "D", 0.0)


def wall_rise(pen: Pen, tm: FxTime) -> None:
    """床を割って岩の柱がせり上がる(最後のコマのまま止めて壁にする)."""
    k = ease_out(tm.end)
    draw_pillar(pen, PILLAR_HEIGHT * (1.0 - k))
    dust = 1.0 - tm.t
    for i in range(4):
        side = -1.0 if i % 2 == 0 else 1.0
        pen.disc((side * (8.0 + 4.0 * tm.t + i), 0.5, 1.0 + i), 2.0 + i * 0.5, fx.faded("k", 1.0 - dust))
    for i in range(3):
        pen.dot((fx.jitter(i, tm.frame, 4, 9.0), 0.0, 4.0 + 10.0 * tm.t * fx.hash01(i, 0, 4)), "r", 0.5)


def wall_crumble(pen: Pen, tm: FxTime) -> None:
    """柱が塊に割れて崩れ、床に積もって消える."""
    draw_pillar(pen, 0.0)
    pen.cv.crumble(tm.t, 3, FLOOR_Y, 14.0, 6.0, 31)


# ---- リフレクト(前方の障壁) ----
REFLECT_AHEAD = 10.0
REFLECT_HALF = 12.0
REFLECT_LOW, REFLECT_HIGH = 2.0, 28.0
REFLECT_STEPS = 9
REFLECT_CURVE = 6.0  # 両端が手前へ反る量
REFLECT_LEAN = 5.0  # 上の縁が前へ出る量


def reflect_barrier(pen: Pen, tm: FxTime) -> None:
    """体の前に立つ、湾曲した光の障壁。網目が光り、光の帯が下から上へ流れる."""
    # 上を前へ傾け、横にも大きく反らせる。まっすぐ立てると、真横(東・西)から見て1本の線になる
    ss = linspace(REFLECT_STEPS)
    bottom = [pen.along(REFLECT_AHEAD - REFLECT_CURVE * s * s, s * REFLECT_HALF, REFLECT_LOW) for s in ss]
    top = [pen.along(REFLECT_AHEAD + REFLECT_LEAN - REFLECT_CURVE * s * s, s * REFLECT_HALF, REFLECT_HIGH - 4.0 * s * s) for s in ss]
    gy = pen.along(REFLECT_AHEAD)[1]
    pen.poly(bottom + top[::-1], "g", gy)
    for row in (0.3, 0.6):
        line = [(b[0], b[1], lerp(b[2], tp[2], row)) for b, tp in zip(bottom, top)]
        for a, b in zip(line, line[1:]):
            pen.line(a, b, "h", gy)
    for i in range(1, REFLECT_STEPS - 1, 2):
        pen.line(bottom[i], top[i], "h", gy)
    band = (tm.t * 1.5) % 1.0
    line = [(b[0], b[1], lerp(b[2], tp[2], band)) for b, tp in zip(bottom, top)]
    for a, b in zip(line, line[1:]):
        pen.line(a, b, "W", gy)
    for edge in (bottom, top):
        for a, b in zip(edge, edge[1:]):
            pen.line(a, b, "L", gy)
    pen.line(bottom[0], top[0], "L", gy)
    pen.line(bottom[-1], top[-1], "L", gy)


def reflect_bounce(pen: Pen, tm: FxTime) -> None:
    """弾を跳ね返した瞬間: 六角の輪が大きく光り、くの字の光が跳ねる."""
    t = tm.t
    r = lerp(6.0, 14.0, ease_out(t))
    corners = [(math.cos(math.radians(60 * i + 30)) * r, math.sin(math.radians(60 * i + 30)) * r, 0.0) for i in range(6)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        pen.line(a, b, fx.faded("L", t))
    chevron = lerp(2.0, 9.0, ease_out(t))
    pen.line((chevron, -4.0, 0.0), (chevron + 4.0, 0.0, 0.0), fx.faded("W", t))
    pen.line((chevron + 4.0, 0.0, 0.0), (chevron, 4.0, 0.0), fx.faded("W", t))
    if t < 0.5:
        pen.glow(ORIGIN, lerp(5.0, 2.0, t * 2))


# ---- ブリンク(消える・現れる) ----
BLINK_TOP = 40.0
BLINK_PARTICLES = 8


def blink(appear: bool) -> fx.Paint:
    """光の柱になって消える / 光の柱から現れる。appear は消える動きを逆に再生した形で、粒は集まる向き."""

    def paint(pen: Pen, tm: FxTime) -> None:
        t = tm.t
        k = 1.0 - t if appear else t
        width = lerp(9.0, 0.6, ease_in(k)) if not appear else lerp(0.6, 9.0, ease_out(1.0 - k)) * (1.0 - fx.window(t, 0.7, 1.0))
        if width > 0.3:
            # 床から立つ光の柱(上ほど細い)。丸い端の帯にすると、下の端が床より下へはみ出す
            for w, key in ((width, "h"), (width * 0.4, "W")):
                pen.poly([(-w, 0.0, 0.0), (w, 0.0, 0.0), (w * 0.6, 0.0, BLINK_TOP), (-w * 0.6, 0.0, BLINK_TOP)], key, 0.0)
        pen.ring(ORIGIN, lerp(6.0, 14.0, t), 1.5, lambda x, y, _d: None if fx.dither(x, y, t) else "L", RING_RATIO)
        for i in range(BLINK_PARTICLES):
            u = fx.window(t, i * 0.05, 0.6 + i * 0.05)
            if u <= 0.0 or u >= 1.0:
                continue
            u = 1.0 - u if appear else u
            x = fx.jitter(i, 0, 12, 10.0) * (0.4 + u)
            pen.dot((x, 0.0, lerp(6.0, BLINK_TOP + 4.0, u)), "L" if i % 2 else "M", 0.0)

    return paint


# ---- ドレイン ----
def drain_hit(pen: Pen, tm: FxTime) -> None:
    """吸う相手に: 闇の爪が両側から閉じ、命の光が抜け出て昇る."""
    t = tm.t
    c = (0.0, 0.0, SHOT_HEIGHT)
    close = ease_in(fx.window(t, 0.0, 0.4))
    fade = fx.window(t, 0.5, 1.0)
    for side in (-1.0, 1.0):
        x = side * lerp(10.0, 2.0, close)
        for i in range(5):
            u = -1.0 + 0.5 * i
            a = (x - side * 2.0 * (1.0 - u * u), 0.0, c[2] + u * 7.0)
            b = (x - side * 2.0 * (1.0 - (u + 0.5) ** 2), 0.0, c[2] + (u + 0.5) * 7.0)
            if i < 4:
                pen.capsule(a, b, 1.3 * (1 - abs(u) * 0.5), 1.0, fx.faded("D", fade), 0.0)
                pen.line(a, b, fx.faded("L", fade), 0.0)
    rise = fx.window(t, 0.35, 1.0)
    for i in range(3):
        if rise <= 0.0:
            break
        pen.sparkle(((i - 1) * 4.0, 0.0, c[2] + 14.0 * rise + i), 1.0, "L", "W", 0.0)
    if 0.3 < t < 0.7:
        pen.glow(c, 3.0, ground_y=0.0)


DRAIN_MOTES = 8


def drain_absorb(body: float) -> fx.Paint:
    """使った側に: 命の光が渦を巻いて胸に吸い込まれ、光る。body は使ったキャラの体の倍率."""
    chest = fx.CHEST_HEIGHT * body

    def paint(pen: Pen, tm: FxTime) -> None:
        t = tm.t
        for i in range(DRAIN_MOTES):
            k = fx.window(t, i * 0.05, 0.55 + i * 0.05)
            if k <= 0.0 or k >= 1.0:
                continue
            a = math.radians(i * 45.0 + 240.0 * k)
            d = lerp(22.0, 1.0, ease_in(k)) * body
            gy = math.sin(a) * d * RING_RATIO
            start = (10.0 + 8.0 * fx.hash01(i, 0, 14)) * body
            pen.sparkle((math.cos(a) * d, gy, lerp(start, chest, k)), 1.0, "M" if k < 0.5 else "L", "W", gy)
        flash = fx.window(t, 0.5, 1.0)
        if flash > 0.0:
            pen.glow((0.0, 0.0, chest), lerp(2.0, 5.0, math.sin(math.pi * flash)) * body, ground_y=0.0)
        pen.ring(ORIGIN, 12.0 * body, 1.0, lambda x, y, _d: None if fx.dither(x, y, 0.5 + 0.5 * t) else "f", RING_RATIO)

    return paint


# ---- ヒール ----
HEAL_CROSSES = 6
HEAL_TOP = 34.0


def plus_sign(pen: Pen, p: fx.Vec, size: int, key: str, ground_y: float) -> None:
    pen.line((p[0] - size, p[1], p[2]), (p[0] + size, p[1], p[2]), key, ground_y)
    pen.line((p[0], p[1], p[2] - size), (p[0], p[1], p[2] + size), key, ground_y)
    pen.dot(p, "W", ground_y)


def heal(body: float) -> fx.Paint:
    """足元に光の輪が広がり、十字の光がまわりから昇る。body は回復するキャラの体の倍率."""

    def paint(pen: Pen, tm: FxTime) -> None:
        t = tm.t
        gone = fx.window(t, 0.5, 1.0)
        pen.ring(ORIGIN, lerp(6.0, 16.0, ease_out(t)) * body, 1.5, lambda x, y, _d: None if fx.dither(x, y, gone) else "L", RING_RATIO)
        spread = lerp(6.0, 15.0, ease_out(t)) * body
        pen.disc(ORIGIN, spread, fx.faded("g", 0.4 + 0.6 * gone), ry=spread * RING_RATIO, raised=False)
        around = 12.0 * body
        for i in range(HEAL_CROSSES):
            k = fx.window(t, i * 0.07, 0.6 + i * 0.07)
            if k <= 0.0 or k >= 1.0:
                continue
            a = math.radians(i * 60.0 + 15.0)
            gy = math.sin(a) * around * RING_RATIO
            p = (math.cos(a) * around, gy, lerp(2.0, HEAL_TOP * body, ease_out(k)))
            plus_sign(pen, p, round((3 if k < 0.6 else 2) * body), "L", gy)
        for i in range(3):
            k = (t * 1.5 + i / 3) % 1.0
            x = (i - 1) * 6.0 * body
            pen.line((x, 0.0, (4.0 + 24.0 * k) * body), (x, 0.0, (9.0 + 24.0 * k) * body), fx.faded("h", max(k, gone)), 0.0)

    return paint


# ---- 身体強化(形は共通、属性ごとに粒の動きだけ変える) ----
AURA_RADIUS = 13.0  # 人間大(倍率 1)のときの輪の半径。各模様は body を掛けて使う


def aura_fire(pen: Pen, tm: FxTime, body: float) -> None:
    radius = AURA_RADIUS * body
    for i in range(6):
        a = math.radians(i * 60.0 + 30.0 * tm.t)
        gy = math.sin(a) * radius * RING_RATIO
        base = (math.cos(a) * radius, gy, 0.0)
        flicker = 0.7 + 0.3 * fx.hash01(i, tm.frame, 3)
        top = (base[0], gy, (7.0 + 5.0 * fx.hash01(i, 0, 4)) * flicker * body)
        pen.capsule(base, top, 2.2 * body, 0.4 * body, "D", gy)
        pen.capsule(base, (top[0], gy, top[2] * 0.6), 1.4 * body, 0.3 * body, "M", gy)
        pen.dot((base[0], gy, 1.0), "L", gy)
    for i in range(3):
        k = (tm.t + i / 3) % 1.0
        x = fx.jitter(i, 0, 5, 10.0 * body)
        pen.dot((x, 0.0, (6.0 + 26.0 * k) * body), fx.faded("L", k), 0.0)


def aura_wind(pen: Pen, tm: FxTime, body: float) -> None:
    for j, h in enumerate((6.0, 16.0, 26.0)):
        start = 360.0 * tm.t * (1.0 if j % 2 == 0 else -1.0) + j * 120.0
        r = (AURA_RADIUS + 1.0 - j) * body
        for i in range(10):
            a = math.radians(start + i * 12.0)
            gy = math.sin(a) * r * RING_RATIO
            pen.dot((math.cos(a) * r, gy, h * body), "L" if i > 6 else "h", gy)


def aura_thunder(pen: Pen, tm: FxTime, body: float) -> None:
    radius = AURA_RADIUS * body
    for i in range(3):
        h0 = (4.0 + 26.0 * fx.hash01(i, tm.frame, 9)) * body
        x0 = 9.0 * body * (1 if (i + tm.frame) % 2 else -1)
        a = (x0, 1.0 if i == 1 else -1.0, h0)
        b = (-x0 * 0.4, a[1], h0 + fx.jitter(i, tm.frame, 10, 8.0 * body))
        pen.zigzag(a, b, 3, 1.5 * body, tm.frame * 9 + i, "W" if i == 0 else "L", a[1])
    for i in range(4):
        ang = math.radians(i * 90.0 + tm.frame * 40.0)
        gy = math.sin(ang) * radius * RING_RATIO
        pen.sparkle((math.cos(ang) * radius, gy, 1.0), 1.0, "L", "W", gy)


def aura_earth(pen: Pen, tm: FxTime, body: float) -> None:
    orbit = (AURA_RADIUS + 1.0) * body
    stones = []
    for i in range(5):
        a = math.radians(i * 72.0 + 120.0 * tm.t)
        gy = math.sin(a) * orbit * RING_RATIO
        h = (8.0 + 6.0 * fx.hash01(i, 0, 6) + 1.5 * math.sin(2 * math.pi * (tm.t + i / 5))) * body
        stones.append(((math.cos(a) * orbit, gy, h), gy))
    for (x, gy, h), _ in sorted(stones, key=lambda s: s[1]):
        corners = [(-1.6, -1.4), (1.6, -1.6), (1.8, 1.2), (-1.2, 1.6)]
        pen.solid([(x + dx * body, gy, h + dh * body) for dx, dh in corners], "M", "D", "I", "L", ground_y=gy)
    for i in range(3):
        k = (tm.t + i / 3) % 1.0
        pen.dot((fx.jitter(i, 0, 8, 12.0 * body), 2.0 * k, 1.0 + 3.0 * k), fx.faded("k", k), 2.0 * k)


AuraMotif = Callable[[Pen, FxTime, float], None]
AURA_MOTIFS: dict[str, AuraMotif] = {"fire": aura_fire, "wind": aura_wind, "thunder": aura_thunder, "earth": aura_earth}


def aura(element: str, body: float) -> fx.Paint:
    """身体強化: 足元の輪が脈打ち、属性ごとの粒(炎・風の筋・火花・浮かぶ石)が体のまわりを巡る。body は体の倍率."""
    motif = AURA_MOTIFS[element]
    radius = AURA_RADIUS * body

    def paint(pen: Pen, tm: FxTime) -> None:
        beat = fx.pulse(tm.t, 2.0)
        pen.ring(ORIGIN, radius + beat, 1.5, "h" if beat > 0.5 else "f", RING_RATIO)
        pen.disc(ORIGIN, radius, fx.faded("g", 0.5), ry=radius * RING_RATIO, raised=False)
        motif(pen, tm, body)

    return paint


# =====================================================================
# 書き出す一覧
# =====================================================================
FIREBALL_RADIUS = 24.0
BUFF_PREFIX = "Buff"  # 企画書の「身体強化・〇」。SPELLS の名前がこれで始まる魔法は、属性の模様(AURA_MOTIFS)で描く
BODY_SCALE_KEY = "bodyScale"  # 一覧の meta: キャラに付く物が、どの体の倍率に合わせた絵か


def spell_effects() -> list[fx.Effect]:
    """全魔法のエフェクト。SPELLS の魔法のうち1枚も書き出さないものがあれば止める(一覧の書き漏れに気づくため)."""

    def pal(spell: str) -> dict[str, str]:
        return fx.element_palette(fx.SPELLS[spell])

    def fx_of(spell: str, sheet: str, timing: str, canvas, paint: fx.Paint, **options: object) -> fx.Effect:
        return fx.Effect(f"Effects/Spells/{spell}/{sheet}", f"FX_{spell}", timing, canvas, paint, pal(spell), **options)  # type: ignore[arg-type]

    def attached(spell: str, sheet: str, timing: str, size: tuple[int, int, tuple[int, int]], paint_of: Callable[[float], fx.Paint], **options: object) -> list[fx.Effect]:
        """キャラに付く物を、体の倍率(BODY_SCALES)ごとに1枚ずつ。キャンバスも同じ倍率で広げる."""
        width, height, pivot = size
        return [
            fx_of(spell, sheet + suffix, timing, fx.fx_canvas(width, height, pivot, scale=body), paint_of(body), meta={BODY_SCALE_KEY: body}, **options)
            for suffix, body in fx.BODY_SCALES.items()
        ]

    feet = (64, 72, (32, 60))  # キャラの足元に付く物(倍率 1 のとき)
    frozen_size = (48, 64, (24, 56))
    area = {"areaRadius": ELECTRIC_RADIUS}
    effects = [
        fx_of("Fireball", "shot", "fireball_shot", SHOT_CANVAS, fireball_shot),
        fx_of("Fireball", "explode", "explosion", fx.fx_canvas(72, 80, (36, 46)), explosion(FIREBALL_RADIUS, rocks=False), meta={"areaRadius": FIREBALL_RADIUS}),
        fx_of("IceLance", "shot", "icelance_shot", SHOT_CANVAS, icelance_shot),
        fx_of("IceLance", "break", "icelance_break", fx.fx_canvas(40, 40, (20, 32)), ice_shatter(13.0, 1.6)),
        fx_of("Kamaitachi", "shot", "kamaitachi_shot", SHOT_CANVAS, kamaitachi_shot, meta={"widthPx": BLADE_HALF * 2}),
        fx_of("Kamaitachi", "hit", "kamaitachi_hit", fx.fx_canvas(40, 40, (20, 30)), gust_hit),
        fx_of("ChainLightning", "shot", "chain_shot", SHOT_CANVAS, chain_shot),
        fx_of("ChainLightning", "arc", "chain_arc", fx.fx_canvas(72, 24, (4, 12)), chain_arc, meta={"lengthPx": CHAIN_LENGTH, "rotate": True}),
        fx_of("ChainLightning", "hit", "chain_hit", fx.fx_canvas(40, 40, (20, 20)), zap_hit),
        fx_of("HolyArrow", "shot", "arrow_shot", SHOT_CANVAS, arrow_shot),
        fx_of("HolyArrow", "hit", "arrow_hit", fx.fx_canvas(32, 32, (16, 16)), holy_hit),
        fx_of("Electric", "burst", "electric", fx.fx_canvas(96, 104, (48, 62)), electric, layer=fx.SPLIT, meta=area),
        fx_of("SandWave", "wave", "sandwave", fx.fx_canvas(136, 136, (68, 72), 8), sand_wave, back_rows=fx.NORTH_ROWS, meta={"reachPx": SAND_REACH, "widthPx": SAND_HALF * 2}),
        fx_of("Meteor", "warn", "warn", fx.fx_canvas(96, 96, (48, 48)), common.warn_circle(METEOR_RADIUS), layer=fx.GROUND, meta={"areaRadius": METEOR_RADIUS}),
        fx_of("Meteor", "fall", "meteor_fall", fx.fx_canvas(128, 232, (84, 216)), meteor_fall),
        fx_of("Meteor", "impact", "meteor_impact", fx.fx_canvas(128, 160, (64, 112)), explosion(METEOR_RADIUS, rocks=True, core=METEOR_IMPACT_CORE), meta={"areaRadius": METEOR_RADIUS}),
        fx_of("FrostNova", "burst", "frostnova", fx.fx_canvas(104, 104, (52, 60)), frost_nova, layer=fx.SPLIT, meta={"areaRadius": NOVA_RADIUS}),
        *attached("FrostNova", "frozen_in", "frozen_in", frozen_size, lambda body: frozen("in", body)),
        *attached("FrostNova", "frozen", "frozen", frozen_size, lambda body: frozen("hold", body)),
        *attached("FrostNova", "frozen_break", "frozen_break", (56, 64, (28, 56)), lambda body: frozen("break", body)),
        fx_of("Gravity", "vortex_ground", "gravity", fx.fx_canvas(88, 88, (44, 44)), gravity_ground, layer=fx.GROUND, meta={"areaRadius": GRAVITY_RADIUS}),
        fx_of("Gravity", "vortex", "gravity", fx.fx_canvas(88, 96, (44, 50)), gravity_motes, meta={"areaRadius": GRAVITY_RADIUS}),
        fx_of("Gravity", "end", "gravity_end", fx.fx_canvas(88, 96, (44, 50)), gravity_end, meta={"areaRadius": GRAVITY_RADIUS}),
        fx_of("PoisonMist", "mist_ground", "poison", fx.fx_canvas(80, 80, (40, 40)), mist_ground, layer=fx.GROUND, meta={"areaRadius": MIST_RADIUS}),
        fx_of("PoisonMist", "mist", "poison", fx.fx_canvas(96, 104, (48, 58)), mist_cloud, meta={"areaRadius": MIST_RADIUS}),
        fx_of("EarthWall", "rise", "wall_rise", fx.fx_canvas(40, 48, (20, 42)), wall_rise, layer=fx.CHARACTER, meta={"segmentPx": WALL_SEGMENT}),
        fx_of("EarthWall", "crumble", "wall_crumble", fx.fx_canvas(40, 48, (20, 42)), wall_crumble, layer=fx.CHARACTER, meta={"segmentPx": WALL_SEGMENT}),
        fx_of("Reflect", "barrier", "reflect", fx.fx_canvas(72, 72, (36, 52), 8), reflect_barrier, back_rows=fx.NORTH_ROWS),
        fx_of("Reflect", "bounce", "reflect_bounce", fx.fx_canvas(40, 40, (20, 20)), reflect_bounce),
        fx_of("Blink", "vanish", "blink", fx.fx_canvas(48, 64, (24, 56)), blink(appear=False)),
        fx_of("Blink", "appear", "blink", fx.fx_canvas(48, 64, (24, 56)), blink(appear=True)),
        fx_of("Drain", "hit", "drain_hit", fx.fx_canvas(40, 48, (20, 34)), drain_hit),
        *attached("Drain", "absorb", "drain_absorb", (56, 56, (28, 44)), drain_absorb, layer=fx.SPLIT),
        *attached("Heal", "heal", "heal", feet, heal, layer=fx.SPLIT),
    ]
    for spell, element in fx.SPELLS.items():
        if spell.startswith(BUFF_PREFIX):
            effects += attached(spell, "aura", "buff", feet, lambda body, element=element: aura(element, body), layer=fx.SPLIT)
    bolt = fx.element_palette(MAGEBOLT_ELEMENT)
    effects += [
        fx.Effect("Effects/Spells/MageBolt/shot", "FX_MageBolt", "magebolt_shot", SHOT_CANVAS, magebolt_shot, bolt),
        fx.Effect("Effects/Spells/MageBolt/hit", "FX_MageBolt", "magebolt_hit", fx.fx_canvas(32, 32, (16, 16)), magebolt_hit, bolt),
    ]
    prefix = "Effects/Spells/"
    drawn = {effect.name[len(prefix) :].split("/")[0] for effect in effects}
    missing = [spell for spell in fx.SPELLS if spell not in drawn]
    if missing:
        raise ValueError(f"エフェクトが1枚もない魔法があります: {missing}(md_fx.SPELLS に足した魔法は spell_effects にも足す)")
    return effects


# ---- ボスの怒り状態(魔法ではない。HP が半分を切った中ボス・ラスボスに BossRage が重ねる) ----
# どの属性の身体強化とも見分けがつくよう、炎より暗い深紅にする(身体強化・火は橙)
RAGE_PALETTE = fx.palette_of(fx.Element("#ffe8e0", "#ff5a4e", "#d01830", "#6a0a24", "#1c040c"))
RAGE_BODY = fx.BODY_SCALES["_large"]  # 怒るのはボスだけなので、ボスの体の大きさの1枚だけ描く
RAGE_FLAMES = 8
RAGE_EMBERS = 6


def rage_aura(body: float) -> fx.Paint:
    """怒り: 足元の輪が速く脈打ち、身体強化・火より背の高い深紅の炎が足元を巡り、火の粉が頭の上まで立ちのぼる.

    大きい体に重ねても遠目で「何か起きた」と分かるよう、炎は腰の高さまで、火の粉は 2px の粒にする。
    """
    radius = AURA_RADIUS * body

    def paint(pen: Pen, tm: FxTime) -> None:
        beat = fx.pulse(tm.t, 4.0)
        pen.ring(ORIGIN, radius + 1.5 * beat, 1.5, "h" if beat > 0.5 else "M", RING_RATIO)
        pen.disc(ORIGIN, radius, fx.faded("e", 0.4), ry=radius * RING_RATIO, raised=False)
        for i in range(RAGE_FLAMES):
            a = math.radians(i * 360.0 / RAGE_FLAMES + 45.0 * tm.t)
            gy = math.sin(a) * radius * RING_RATIO
            base = (math.cos(a) * radius, gy, 0.0)
            flicker = 0.65 + 0.35 * fx.hash01(i, tm.frame, 13)
            height = (12.0 + 8.0 * fx.hash01(i, 0, 14)) * flicker * body
            pen.capsule(base, (base[0], gy, height), 2.6 * body, 0.4 * body, "D", gy)
            pen.capsule(base, (base[0], gy, height * 0.6), 1.6 * body, 0.3 * body, "M", gy)
            pen.dot((base[0], gy, 1.0), "L", gy)
        for i in range(RAGE_EMBERS):
            k = (tm.t + i / RAGE_EMBERS) % 1.0
            x = fx.jitter(i, 0, 11, 11.0 * body)
            h = (10.0 + 40.0 * k) * body
            pen.capsule((x, 0.0, h), (x, 0.0, h + 2.0), 1.0, 1.0, fx.faded("L" if i % 2 else "M", k), 0.0)

    return paint


def rage_effects() -> list[fx.Effect]:
    width, height, pivot = 64, 72, (32, 60)
    canvas = fx.fx_canvas(width, height, pivot, scale=RAGE_BODY)
    return [fx.Effect("Effects/Rage/aura", "FX_Rage", "buff", canvas, rage_aura(RAGE_BODY), RAGE_PALETTE, layer=fx.SPLIT, meta={BODY_SCALE_KEY: RAGE_BODY})]


EFFECTS: list[fx.Effect] = [*spell_effects(), *rage_effects()]
