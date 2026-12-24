"""実例: GRADIENT のエフェクトの形と動き(斬撃・魔力弾・着弾・術式陣・属性の色替えなど).

出典: GRADIENT の Tools/Sprites/effects.py(2026-11-25 移植。名前を snake_case に直し、
import を sprite_api に向けた以外は元のまま。出力が元と画素まで一致することを確かめた)。

色の方針(企画書と、作者と決めた使い分け):
    プレイヤー … 白と橙の光(マフラーの色)。ボスの寒色・虹色と被らないように
    ボス       … 斬撃は半透明の玉虫色の光(第二形態の翼と同じ)。
                 魔力弾と破片は、黒い線で区切った色ガラス片(ステンドグラス)

斬撃は向きがあるので8方向、丸いもの(魔力弾・火花など)は1方向で作る。
斬撃のキャンバスは足元の位置をキャラの絵とそろえる(ゲームでは同じ位置に重ねて描く)。
丸いものはキャンバスの中心が当たった点。

ボスの溜め斬り・薙ぎ払いは、体の奥と手前にまたがって剣を振るので、
奥側(_back、ボスより先に描く)と手前側(_front、ボスより後に描く)の2枚に分ける。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import partial
from typing import Callable

import boss
from sprite_api import (
    ANCHOR,
    TILT_TAN,
    Canvas,
    CanvasSpec,
    Custom,
    Drawable,
    Facing,
    Mask,
    Point,
    Rows,
    Timing,
    Vec3,
    add,
    dither,
    fill_capsule,
    fill_ellipse,
    fill_polygon,
    ground_ellipse,
    lerp,
    lerp_vec,
    project,
    smooth,
    unproject,
    wave,
)

PALETTE: dict[str, str] = {
    "K": "#0a0810",  # ステンドグラスの鉛の線
    "X": "#ffffff",
    # プレイヤーの光(白と橙)。芯ほど白く、尾ほど橙で薄い
    "pCore": "rgba(255,255,255,0.95)",
    "pLight": "rgba(255,222,165,0.85)",
    "pOrange": "rgba(245,150,60,0.7)",
    "pDeep": "rgba(205,95,35,0.45)",
    # ボスの光(半透明の玉虫色。第二形態の翼と同じ色)
    "rb0": "rgba(255,90,120,0.7)",
    "rb1": "rgba(255,160,70,0.7)",
    "rb2": "rgba(255,230,90,0.7)",
    "rb3": "rgba(90,240,140,0.7)",
    "rb4": "rgba(90,225,255,0.7)",
    "rb5": "rgba(90,140,255,0.7)",
    "rb6": "rgba(185,110,255,0.7)",
    "bCore": "rgba(240,250,255,0.9)",
    # ボスの足元の影(開始の演出で地面に別に描く)。ボスの絵の影と同じ色
    "bShadow": boss.PALETTE["z"],
    # 魔力弾のまわりのにじみ(玉虫色を薄く)
    "rf0": "rgba(255,90,120,0.3)",
    "rf1": "rgba(255,160,70,0.3)",
    "rf2": "rgba(255,230,90,0.3)",
    "rf3": "rgba(90,240,140,0.3)",
    "rf4": "rgba(90,225,255,0.3)",
    "rf5": "rgba(90,140,255,0.3)",
    "rf6": "rgba(185,110,255,0.3)",
    # ステンドグラスの色ガラス(不透明)
    "gR": "#e8556b",
    "gY": "#f5dd5a",
    "gB": "#3fa2e8",
    "gG": "#4cc38a",
    "gP": "#a77ad8",
    # ジャストガードの金
    "gold": "rgba(255,215,90,0.9)",
    "goldFaint": "rgba(255,215,90,0.45)",
    # ガードブレイクの破片(橙の盾の欠片)と赤い閃き
    "brk": "#f08a2c",
    "brkDark": "#a8501c",
    "flashRed": "#ff5a46",
    # 属性の粒(属性ごとの色。色替えの対象にはしない)
    "fireY": "#ffe066",
    "fireO": "#ff9a2e",
    "fireR": "#e8402c",
    "iceW": "#f0fbff",
    "iceB": "#8fd8ff",
    "iceFrost": "rgba(170,225,255,0.45)",
    "windW": "rgba(235,255,245,0.9)",
    "windG": "rgba(120,240,180,0.7)",
    "lightW": "#fffbe8",
    "lightG": "#ffd85a",
    "darkL": "rgba(200,150,255,0.85)",
    "darkP": "rgba(140,70,200,0.75)",
    "darkD": "rgba(60,20,100,0.75)",
}

RAINBOW = [f"rb{i}" for i in range(7)]
RAINBOW_FAINT = [f"rf{i}" for i in range(7)]
GLASS = ["gR", "gY", "gB", "gG", "gP"]
PLAYER_TONES = ["pDeep", "pOrange", "pLight", "pCore"]  # 尾 → 芯

# 武器から離れて出るエフェクト(斬撃の弧・当たりやガードの閃き・ジャストの光)の大きさの倍率。
# 2倍表示にしたとき、キャラの体に対して小さく見えたため大きくした(2026-10-31)。
# 剣に纏わせるもの(溜めの光・溜め斬りや薙ぎ払いの剣の軌跡)は、剣の大きさに合わせたまま変えない
IMPACT_SCALE = 1.5

# 剣の軌跡のキャンバス。足元(キャラ座標の (32, 58))がキャンバスの (48, 64) に来る
SLASH_CANVAS = CanvasSpec(96, 80, (16, 6), 8)
# 溜め斬り・薙ぎ払いの軌跡のキャンバス。HEAVY_REACH で剣先より外へ伸ばした軌跡が、炎の属性の倍率まで収まる大きさ
# (キャラ座標で横 -30〜94・縦 -30〜78 に出る。2026-11-04 に測った)。足元がキャンバスの (64, 90) に来る
TRAIL_CANVAS = CanvasSpec(128, 112, (32, 32), 8)
# TRAIL_CANVAS を使う、剣の軌跡の絵(LAYERED の名前)
TRAILS = ("boss_charge_slash", "boss_sweep")
# 振り抜く弧の斬撃(プレイヤーの攻撃・ボスの弱攻撃)のキャンバス。炎の属性で広げた弧まで収まる大きさ。
# 足元がキャンバスの (60, 58) に来る。弧は胸の高さを水平に回るので、足元より上の左右に広がる
SWING_CANVAS = CanvasSpec(120, 64, (28, 0), 8)
SPARK_CANVAS = CanvasSpec(48, 48, (0, 0), 1, centered=True)
BURST_CANVAS = CanvasSpec(40, 40, (0, 0), 1, centered=True)
# ガードブレイクの欠片は落ちていくので、ほかの閃きより下に余白が要る
BREAK_CANVAS = CanvasSpec(68, 68, (0, 0), 1, centered=True)
FLASH_CANVAS = CanvasSpec(72, 72, (0, 0), 1, centered=True)
BOLT_CANVAS = CanvasSpec(24, 24, (0, 0), 1, centered=True)
BOLT_AMP_CANVAS = CanvasSpec(36, 36, (0, 0), 1, centered=True)
BURST_AMP_CANVAS = CanvasSpec(56, 56, (0, 0), 1, centered=True)

# ---- 斬撃の形 ----
# プレイヤーの攻撃範囲は半径 50・角度 90°(ゲームの値。長さの単位は絵の1ドット)
PLAYER_SLASH_RADIUS = 33.0 * IMPACT_SCALE
PLAYER_SLASH_THICKNESS = 11.0 * IMPACT_SCALE
PLAYER_SLASH_Z = 18.0  # 剣を振る高さ(胸)
PLAYER_SLASH_FROM, PLAYER_SLASH_TO = 50.0, -50.0  # 振り始めと振り終わり(正面から右へ正)
# ボスの弱攻撃は「射程が短く範囲も狭い」(企画書)。ゲームの範囲は半径 39
BOSS_LIGHT_RADIUS = 26.0 * IMPACT_SCALE
BOSS_LIGHT_THICKNESS = 9.0 * IMPACT_SCALE
BOSS_LIGHT_Z = 21.0
BOSS_LIGHT_FROM, BOSS_LIGHT_TO = 55.0, -55.0
SLASH_TAIL_THIN = 0.25  # 軌跡の尾の太さ(先端に対する割合)
SLASH_FADE_DISSOLVE = 0.8  # 消えていく区切りの最後に、どれだけ間引くか
RAINBOW_BAND_DEG = 12.0  # ボスの斬撃の虹の帯の幅(角度)
RAINBOW_BAND_PX = 4.0  # 同じく(半径方向)


SlashColor = Callable[
    [int, int, float, float], str
]  # (x, y, 先端からの近さ u, 外側への近さ v)


def slash(
    direction: int,
    frame: int,
    timing: Timing,
    radius: float,
    thickness: float,
    z: float,
    start: float,
    end: float,
    color: SlashColor,
) -> list[Drawable]:
    """地面と平行な弧の斬撃。持続の区切りで先端が振り抜かれ、消えていく区切りで尾が縮む。

    弧は高さ a_z の水平な面の上にあり、ピクセルごとにその面へ逆算して形と色を決める。
    そのため8方向それぞれで、キャラの向きと見下ろしの角度に合った形になる。
    """
    phase, t = timing.phase(frame)
    if phase == "active":
        lead, tail, dissolve = lerp(start, end, smooth(t)), start, 0.0
    else:
        lead, tail = end, lerp(start, end, smooth(t))
        dissolve = SLASH_FADE_DISSOLVE * t
    span = tail - lead
    fr = Facing(direction)
    right, fwd = fr.dir((1.0, 0.0, 0.0)), fr.dir((0.0, 1.0, 0.0))

    def draw(cv: Canvas) -> None:
        if abs(span) < 1e-6:
            return
        x0, y0, x1, y1 = cv.bounds()
        for y in range(y0, y1):
            for x in range(x0, x1):
                wx, wy = unproject(x + 0.5, y + 0.5, z)
                lx = wx * right[0] + wy * right[1]
                ly = wx * fwd[0] + wy * fwd[1]
                angle = math.degrees(math.atan2(lx, ly))
                u = (tail - angle) / span  # 0 が尾、1 が先端
                if not 0.0 <= u <= 1.0:
                    continue
                width = thickness * (SLASH_TAIL_THIN + (1.0 - SLASH_TAIL_THIN) * u)
                inner, outer = radius - width, radius + width * 0.15
                r = math.hypot(lx, ly)
                if not inner <= r <= outer or dither(x, y, dissolve):
                    continue
                cv.put(x, y, color(x, y, u, (r - inner) / (outer - inner)))

    return [Custom(draw)]


def player_slash_color(x: int, y: int, u: float, v: float) -> str:
    """白と橙。先端の外側ほど白い芯、尾ほど薄い橙。段階の境目はディザで混ぜる。"""
    tone = (u * 0.8 + v * 0.35) * (len(PLAYER_TONES) - 1)
    base = min(int(tone), len(PLAYER_TONES) - 1)
    step = 1 if dither(x, y, tone - base) else 0
    return PLAYER_TONES[min(base + step, len(PLAYER_TONES) - 1)]


def boss_slash_color(_x: int, _y: int, u: float, v: float) -> str:
    """玉虫色。先端の外側は白い芯、ほかは弧に沿った位置と半径で虹の帯が移り変わる。"""
    if u > 0.88 and v > 0.45:
        return "bCore"
    band = math.floor(u * 100.0 / RAINBOW_BAND_DEG + v * 10.0 / RAINBOW_BAND_PX)
    return RAINBOW[band % len(RAINBOW)]


def player_slash(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    return slash(
        direction,
        frame,
        timing,
        PLAYER_SLASH_RADIUS,
        PLAYER_SLASH_THICKNESS,
        PLAYER_SLASH_Z,
        PLAYER_SLASH_FROM,
        PLAYER_SLASH_TO,
        player_slash_color,
    )


def boss_light_slash(
    direction: int, frame: int, timing: Timing, reach: float = 1.0
) -> list[Drawable]:
    """ボスの弱攻撃の斬撃。a_reach は範囲の広さの倍率(炎の属性で広げる)。"""
    return slash(
        direction,
        frame,
        timing,
        BOSS_LIGHT_RADIUS * reach,
        BOSS_LIGHT_THICKNESS * reach,
        BOSS_LIGHT_Z,
        BOSS_LIGHT_FROM,
        BOSS_LIGHT_TO,
        boss_slash_color,
    )


# ---- 丸いエフェクトの部品 ----


def disc(cv: Canvas, cx: float, cy: float, r: float, color: str) -> None:
    for y in range(math.floor(cy - r), math.ceil(cy + r) + 1):
        for x in range(math.floor(cx - r), math.ceil(cx + r) + 1):
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r:
                cv.put(x, y, color)


def Ring(
    cv: Canvas,
    cx: float,
    cy: float,
    r: float,
    width: float,
    color: Callable[[int, int, float], str | None],
) -> None:
    """輪。a_color(x, y, 角度[度]) が None のピクセルは塗らない(間引きや虹の帯に使う)。"""
    reach = r + width
    for y in range(math.floor(cy - reach), math.ceil(cy + reach) + 1):
        for x in range(math.floor(cx - reach), math.ceil(cx + reach) + 1):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            if abs(math.hypot(dx, dy) - r) <= width / 2:
                key = color(x, y, math.degrees(math.atan2(dy, dx)))
                if key is not None:
                    cv.put(x, y, key)


def ray(
    cv: Canvas, cx: float, cy: float, deg: float, r0: float, r1: float,
    color: Callable[[float], str],
) -> None:  # fmt: skip
    """中心から外へ伸びる光の線。a_color(中心からの割合 0〜1) で色を決める。"""
    a = math.radians(deg)
    steps = max(1, math.ceil((r1 - r0) * 2))
    for k in range(steps + 1):
        r = lerp(r0, r1, k / steps)
        cv.put(
            math.floor(cx + r * math.cos(a)),
            math.floor(cy + r * math.sin(a)),
            color(k / steps),
        )


def glass_shard(cv: Canvas, x: float, y: float, color: str, big: bool) -> None:
    """ステンドグラスの小さな破片。大きいうちは光る芯、小さくなったら色だけ。

    輪郭線は付けない。数ピクセルの破片に線を付けると、黒い点に見えてしまう。
    """
    x, y = math.floor(x), math.floor(y)
    if big:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            cv.put(x + dx, y + dy, color)
        cv.put(x, y, "X")
    else:
        cv.put(x, y, color)


# ---- 魔力弾 ----
@dataclass(frozen=True)
class BoltLook:
    """魔力弾の大きさ。増幅術式の弾は、同じ作りで大きく、ガラスの枚数を増やす。"""

    canvas: CanvasSpec
    panes: int  # 色ガラスの枚数(4 でひし形、8 で八角のバラ窓)
    radius: float
    glow_radius: float
    glow_width: float
    core: Rows  # 中心の白い芯


BOLT = BoltLook(BOLT_CANVAS, 4, 6.0, 9.0, 3.0, ["XX", "XX"])
BOLT_AMP = BoltLook(BOLT_AMP_CANVAS, 8, 10.0, 13.5, 4.0, [".X.", "XXX", ".X."])


def magic_bolt(
    _direction: int, frame: int, timing: Timing, look: BoltLook = BOLT
) -> list[Drawable]:
    """魔力弾。ステンドグラス(色ガラスを鉛の線で区切る)が、玉虫色のにじみをまとう。

    ガラスの色が順に入れ替わって回って見え、にじみの虹も回る。
    """
    t = timing.progress(frame)
    cx = cy = look.canvas.width / 2
    shift = frame // 2

    def draw(cv: Canvas) -> None:
        spin = 360.0 * t
        Ring(
            cv, cx, cy, look.glow_radius, look.glow_width,
            lambda _x, _y, deg: RAINBOW_FAINT[math.floor((deg + spin) / 51.4) % 7],
        )  # fmt: skip
        r, n = look.radius, look.panes
        # 角は真上から時計回り。三角関数の誤差で塗るピクセルが揺れないよう丸める
        corners: list[Point] = [
            (
                round(cx + r * math.cos(math.radians(-90.0 + i * 360.0 / n)), 6),
                round(cy + r * math.sin(math.radians(-90.0 + i * 360.0 / n)), 6),
            )
            for i in range(n)
        ]
        for i in range(n):
            pane = [(cx, cy), corners[i], corners[(i + 1) % n]]
            cv.part(fill_polygon(pane), GLASS[(i + shift) % len(GLASS)])
        half = len(look.core) // 2
        cv.stamp(round(cx) - half, round(cy) - half, look.core)

    return [Custom(draw)]


# ---- プレイヤーの魔法の弾 ----
# 光の玉。外から順に、尾の橙から芯の白へ重ねる(PLAYER_TONES と同じ並び)。溜めている手の玉(player.py)も同じ作り
ORB_LAYER_RATES = (1.0, 0.72, 0.45, 0.2)  # 玉の半径に対する、各層の半径の割合
ORB_PULSE = 0.08  # 脈打つ大きさの割合
ORB_SPARK_GAP = 2.0  # 玉の縁から、まわりを回る光の粒までの距離


def orb_masks(cx: float, cy: float, radius: float) -> list[tuple[Mask, str]]:
    """光の玉の層ごとの塗る範囲と色。半透明を重ねるので、Canvas.Blend で塗る。"""
    layers: list[tuple[Mask, str]] = []
    for rate, tone in zip(ORB_LAYER_RATES, PLAYER_TONES):
        r = radius * rate
        mask: Mask = {
            (x, y)
            for y in range(math.floor(cy - r), math.ceil(cy + r) + 1)
            for x in range(math.floor(cx - r), math.ceil(cx + r) + 1)
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r
        }
        layers.append((mask, tone))
    return layers


def orb(cv: Canvas, cx: float, cy: float, r: float) -> None:
    for mask, tone in orb_masks(cx, cy, r):
        cv.blend(mask, lambda _x, _y, tone=tone: tone)


@dataclass(frozen=True)
class PlayerBoltLook:
    """プレイヤーの魔法の弾の大きさ。溜めきった弾は、同じ作りで大きく、光の粒を増やす。"""

    canvas: CanvasSpec
    radius: float  # ゲームの当たり判定の半径(PlayerParams の MAGIC)に合わせる
    sparks: int  # まわりを回る光の粒の数


PLAYER_BOLT = PlayerBoltLook(BOLT_CANVAS, 5.0, 4)
PLAYER_BOLT_FULL = PlayerBoltLook(BOLT_AMP_CANVAS, 12.0, 6)


def player_bolt(
    _direction: int, frame: int, timing: Timing, look: PlayerBoltLook = PLAYER_BOLT
) -> list[Drawable]:
    """プレイヤーの魔法の弾。白と橙の光の玉が脈打ち、まわりを光の粒が回る。

    ボスの魔力弾(色ガラス)と見分けられるよう、プレイヤーの斬撃と同じ白と橙にする。
    """
    t = timing.progress(frame)
    cx = cy = look.canvas.width / 2

    def draw(cv: Canvas) -> None:
        r = look.radius * (1.0 + ORB_PULSE * wave(t))
        orb(cv, cx, cy, r)
        for i in range(look.sparks):
            a = 2 * math.pi * (t + i / look.sparks)
            d = look.radius + ORB_SPARK_GAP
            cv.put(math.floor(cx + d * math.cos(a)), math.floor(cy + d * math.sin(a)), "pLight")

    return [Custom(draw)]


PLAYER_IMPACT_RAYS = 6
PLAYER_IMPACT_FULL_SCALE = 1.6  # 溜めきった弾の着弾の大きさ


def player_bolt_impact(
    _direction: int,
    frame: int,
    timing: Timing,
    canvas: CanvasSpec = BURST_CANVAS,
    scale: float = 1.0,
) -> list[Drawable]:
    """プレイヤーの魔法の弾の着弾。光が弾けて輪が広がり、間引きながら消える。"""
    t = timing.progress(frame)
    cx = cy = canvas.width / 2
    s = scale

    def draw(cv: Canvas) -> None:
        if t <= IMPACT_RING_END:
            k = t / IMPACT_RING_END
            Ring(cv, cx, cy, lerp(3.0, 13.0, smooth(k)) * s, lerp(3.0, 1.0, k) * s,
                 lambda x, y, _deg: None if dither(x, y, k * k)
                 else PLAYER_TONES[1 if k < 0.5 else 0])  # fmt: skip
        for i in range(PLAYER_IMPACT_RAYS):
            r1 = (4.0 + 8.0 * math.sqrt(t)) * s
            ray(cv, cx, cy, i * 360.0 / PLAYER_IMPACT_RAYS + 30.0, r1 * lerp(0.0, 0.8, t), r1,
                lambda k: PLAYER_TONES[3 - min(3, int((k + t) * 2))])  # fmt: skip
        if t <= IMPACT_FLASH_END:
            orb(cv, cx, cy, lerp(5.0, 2.0, t / IMPACT_FLASH_END) * s)

    return [Custom(draw)]


# 体の真ん中の、足元からの高さ。ゲームの CharacterSprite.h の BODY_CENTER_HEIGHT と同じ値にする
BODY_CENTER_Z = 20.0
# 溜めきった合図はキャラに付いて動くので、足元をキャラの絵とそろえる。中心が体の真ん中に来るようずらす
CHARGED_CANVAS = CanvasSpec(72, 72, (4, -2), 1)
CHARGED_GATHER_END = 0.35  # 光が集まりきるまでの割合。その後に輪が弾ける
CHARGED_MOTES = 8


def magic_charged(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """魔法を溜めきった合図。光の粒が体へ集まり、白と橙の輪になって弾けて、きらめきが散る。

    ジャストガード(金の輪が広がるだけ)と見分けられるよう、集まってから弾ける動きと、プレイヤーの色にする。
    """
    t = timing.progress(frame)
    cx, cy = ANCHOR[0], ANCHOR[1] - BODY_CENTER_Z
    s = IMPACT_SCALE

    def draw(cv: Canvas) -> None:
        if t <= CHARGED_GATHER_END:
            k = smooth(t / CHARGED_GATHER_END)
            for i in range(CHARGED_MOTES):
                a = math.radians(i * 360.0 / CHARGED_MOTES + 90.0 * k)
                d = lerp(20.0, 4.0, k) * s
                draw_twinkle(cv, cx + d * math.cos(a), cy + d * math.sin(a), 1, "pLight")
            return
        k = (t - CHARGED_GATHER_END) / (1.0 - CHARGED_GATHER_END)
        if k < 0.3:
            orb(cv, cx, cy, lerp(7.0, 3.0, k / 0.3) * s)
        Ring(cv, cx, cy, lerp(6.0, 20.0, smooth(k)) * s, lerp(2.5, 1.0, k) * s,
             lambda x, y, _deg: None if dither(x, y, k * k)
             else PLAYER_TONES[2 if k < 0.4 else 1])  # fmt: skip
        size = round(2.0 * math.sin(math.pi * k) * s)
        if size > 0:
            for i in range(CHARGED_MOTES):
                a = math.radians(i * 360.0 / CHARGED_MOTES + 22.5)
                d = lerp(8.0, 20.0, k) * s
                draw_twinkle(cv, cx + d * math.cos(a), cy + d * math.sin(a), size, "pCore")

    return [Custom(draw)]


IMPACT_SHARDS = 8
IMPACT_SPREAD = 15.0  # 破片が飛ぶ距離
IMPACT_FALL = 6.0  # 破片が落ちる量(最後のコマで)
IMPACT_FLASH_END = 0.3  # 着弾の閃きが続く割合
IMPACT_RING_END = 0.65  # 虹の輪が消えきる割合。閃きより長く残し、間引きながら消す
IMPACT_AMP_SCALE = 1.5  # 増幅術式の弾の着弾の大きさ
IMPACT_AMP_SHARDS = 12


def magic_bolt_impact(
    _direction: int,
    frame: int,
    timing: Timing,
    canvas: CanvasSpec = BURST_CANVAS,
    scale: float = 1.0,
    shards: int = IMPACT_SHARDS,
) -> list[Drawable]:
    """魔力弾の着弾。ステンドグラスが砕けて破片が飛び散り、落ちる。"""
    t = timing.progress(frame)
    cx = cy = canvas.width / 2
    s = scale

    def draw(cv: Canvas) -> None:
        if t <= IMPACT_RING_END:
            k = t / IMPACT_RING_END
            Ring(cv, cx, cy, lerp(3.0, 15.0, smooth(k)) * s, lerp(3.0, 1.0, k) * s,
                 lambda x, y, deg: None if dither(x, y, k * k)
                 else RAINBOW[math.floor(deg / 51.4) % 7])  # fmt: skip
        if t <= IMPACT_FLASH_END:
            disc(cv, cx, cy, lerp(4.0, 1.0, t / IMPACT_FLASH_END) * s, "bCore")
        for i in range(shards):
            a = math.radians(i * 360.0 / shards + 20.0)
            d = (3.0 + IMPACT_SPREAD * smooth(t)) * s
            x = cx + d * math.cos(a)
            y = cy + d * math.sin(a) * 0.8 + IMPACT_FALL * t * t * s
            glass_shard(cv, x, y, GLASS[i % len(GLASS)], t < 0.6)

    return [Custom(draw)]


# ---- 火花・閃き ----
SPARK_RAYS = 8


def make_burst(
    frame: int,
    timing: Timing,
    center: float,
    color: Callable[[int, float], str],
) -> Callable[[Canvas], None]:
    """中心から光の線が放射状に飛び出して消える(当たったときの火花)。"""
    t = timing.progress(frame)
    s = IMPACT_SCALE

    def draw(cv: Canvas) -> None:
        for i in range(SPARK_RAYS):
            long = i % 2 == 0
            r1 = (4.0 + (11.0 if long else 7.0) * math.sqrt(t)) * s
            r0 = r1 * lerp(0.0, 0.75, t)
            ray(cv, center, center, i * 360.0 / SPARK_RAYS + 22.5, r0, r1,
                lambda k, i=i: color(i, k))  # fmt: skip
        if t < 0.4:
            disc(cv, center, center, lerp(4.0, 1.5, t / 0.4) * s, color(0, 0.0))

    return draw


def player_hit_spark(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """プレイヤーの攻撃が当たったときの火花(白と橙)。"""

    def Color(_i: int, k: float) -> str:
        return PLAYER_TONES[3 - min(3, int(k * 4))]

    return [Custom(make_burst(frame, timing, SPARK_CANVAS.width / 2, Color))]


def boss_hit_spark(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """ボスの攻撃が当たったときの火花(玉虫色の光の線と、ステンドグラスの破片)。"""
    t = timing.progress(frame)
    c = SPARK_CANVAS.width / 2

    def Color(i: int, k: float) -> str:
        return "bCore" if k < 0.25 else RAINBOW[i % len(RAINBOW)]

    burst = make_burst(frame, timing, c, Color)

    def draw(cv: Canvas) -> None:
        burst(cv)
        for i in range(4):
            a = math.radians(i * 90.0 + 45.0)
            d = (3.0 + 10.0 * smooth(t)) * IMPACT_SCALE
            glass_shard(
                cv, c + d * math.cos(a), c + d * math.sin(a), GLASS[i], t < 0.5
            )

    return [Custom(draw)]


def guard_spark(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """ガードで受けたときの火花。受けた衝撃の輪が広がり、火の粉が左右へ散る。"""
    t = timing.progress(frame)
    c = SPARK_CANVAS.width / 2
    s = IMPACT_SCALE

    def draw(cv: Canvas) -> None:
        Ring(cv, c, c, lerp(3.0, 11.0, smooth(t)) * s, lerp(2.5, 1.0, t) * s,
             lambda x, y, _deg: None if dither(x, y, t * 0.9) else "pLight")  # fmt: skip
        for i in range(6):
            a = math.radians(-150.0 + i * 24.0 if i < 3 else -30.0 + (i - 3) * 24.0)
            d = (2.0 + 12.0 * smooth(t)) * s
            x, y = c + d * math.cos(a), c + d * math.sin(a) + 5.0 * t * t * s
            cv.put(math.floor(x), math.floor(y), "pCore" if t < 0.5 else "pOrange")
        if t < 0.25:
            disc(cv, c, c, 3.0 * s, "pCore")

    return [Custom(draw)]


BREAK_SHARDS = 10
BREAK_CRACKS = 5
BREAK_CRACK_END = 0.35  # ひびが見えている割合
BREAK_RING_END = 0.7
# 輪と欠片が出始める割合。最初の一瞬は閃きとひびだけにする
# (中心に輪と欠片が重なると、ひびが埋もれて塊に見えるため)
BREAK_BURST_START = 0.15
CRACK_ZIGZAG_DEG = 14.0  # ひびの折れ曲がりの角度
CRACK_SEGMENTS = 3


def line_pixels(p0: Point, p1: Point) -> list[tuple[int, int]]:
    (x0, y0), (x1, y1) = p0, p1
    steps = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0))))
    return [
        (math.floor(lerp(x0, x1, k / steps)), math.floor(lerp(y0, y1, k / steps)))
        for k in range(steps + 1)
    ]


def line(cv: Canvas, p0: Point, p1: Point, color: str) -> None:
    for x, y in line_pixels(p0, p1):
        cv.put(x, y, color)


def guard_break(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """ガードブレイク。白い閃きから赤いひびが走り、衝撃の輪が広がって、
    橙の盾の欠片が砕けて飛び散り、落ちる。

    塗りつぶした円の閃きは、ドットでは平たい円盤に見えて「割れた」感じが出ないため、
    ひび(折れ線)と輪で割れを表す。
    """
    t = timing.progress(frame)
    c = BREAK_CANVAS.width / 2
    scale = IMPACT_SCALE

    def draw(cv: Canvas) -> None:
        if BREAK_BURST_START <= t <= BREAK_RING_END:
            k = (t - BREAK_BURST_START) / (BREAK_RING_END - BREAK_BURST_START)
            Ring(cv, c, c, lerp(9.0, 18.0, smooth(k)) * scale, lerp(2.0, 1.0, k) * scale,
                 lambda x, y, _deg: None if dither(x, y, k * k) else "flashRed")  # fmt: skip
        if t <= BREAK_CRACK_END:
            k = t / BREAK_CRACK_END
            reach = lerp(6.0, 13.0, smooth(k)) * scale
            for i in range(BREAK_CRACKS):
                base = i * 360.0 / BREAK_CRACKS - 90.0
                p: Point = (c, c)
                for s in range(CRACK_SEGMENTS):
                    a = math.radians(base + CRACK_ZIGZAG_DEG * (1 if s % 2 else -1))
                    step = reach / CRACK_SEGMENTS
                    q: Point = (p[0] + step * math.cos(a), p[1] + step * math.sin(a))
                    line(cv, p, q, "X" if s == 0 and k < 0.5 else "flashRed")
                    p = q
            disc(cv, c, c, lerp(4.0, 1.5, k) * scale, "pCore")
        if t < BREAK_BURST_START:
            return
        for i in range(BREAK_SHARDS):
            a = math.radians(i * 360.0 / BREAK_SHARDS + 10.0)
            d = (6.0 + 11.0 * smooth(t)) * scale
            x = c + d * math.cos(a)
            y = c + d * math.sin(a) * 0.8 + 8.0 * t * t * scale
            size = (2.0 if t < 0.6 else 1.0) * scale
            shard: list[Point] = [
                (x, y - size),
                (x + size, y + size * 0.6),
                (x - size, y + size * 0.6),
            ]
            mask = fill_polygon(shard)
            if mask:
                cv.part(mask, "brk", "brkDark", None)
            else:
                cv.put(math.floor(x), math.floor(y), "brk")

    return [Custom(draw)]


def draw_twinkle(cv: Canvas, x: float, y: float, size: int, color: str) -> None:
    """十字のきらめき。"""
    x, y = math.floor(x), math.floor(y)
    for k in range(-size, size + 1):
        cv.put(x + k, y, color)
        cv.put(x, y + k, color)


def just_evade(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """ジャスト回避。白い輪が大きく広がって薄れ、四隅にきらめきが瞬く。"""
    t = timing.progress(frame)
    c = FLASH_CANVAS.width / 2
    s = IMPACT_SCALE

    def draw(cv: Canvas) -> None:
        Ring(cv, c, c, lerp(4.0, 20.0, smooth(t)) * s, 1.6 * s,
             lambda x, y, _deg: None if dither(x, y, t) else "pCore")  # fmt: skip
        twinkle = math.sin(math.pi * t)
        size = round(2.5 * twinkle * s)
        if size > 0:
            for i in range(4):
                a = math.radians(i * 90.0 + 45.0)
                d = 13.0 * s
                draw_twinkle(cv, c + d * math.cos(a), c + d * math.sin(a), size, "pLight")

    return [Custom(draw)]


def just_guard(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """ジャストガード。金の閃きのあと、二重の輪が広がり、きらめきが散る。"""
    t = timing.progress(frame)
    c = FLASH_CANVAS.width / 2
    s = IMPACT_SCALE

    def draw(cv: Canvas) -> None:
        if t < 0.25:
            disc(cv, c, c, lerp(4.0, 9.0, t / 0.25) * s, "gold")
        for lag, color in ((0.0, "gold"), (0.15, "goldFaint")):
            k = max(0.0, t - lag) / (1.0 - lag)
            if k > 0.0:
                Ring(cv, c, c, lerp(5.0, 21.0, smooth(k)) * s, 1.6 * s,
                     lambda x, y, _deg, k=k, color=color: None
                     if dither(x, y, k * 0.9) else color)  # fmt: skip
        size = round(2.0 * math.sin(math.pi * t) * s)
        if size > 0:
            for i in range(6):
                a = math.radians(i * 60.0)
                d = lerp(6.0, 17.0, t) * s
                draw_twinkle(cv, c + d * math.cos(a), c + d * math.sin(a), size, "pCore")

    return [Custom(draw)]


# ---- ボスの剣の実際の位置から作る軌跡(溜め斬り・薙ぎ払い) ----
# 縦の振り下ろしは水平な弧(Slash)では表せない。ボスの動きの関数から剣身の位置を求めて
# 帯にすると、どの向きでも剣と軌跡がずれない
BACK, FRONT = "back", "front"
TRAIL_SAMPLES = 24  # 軌跡を何本の剣の位置でつなぐか
TRAIL_TIP_EXTEND = 1.5  # 剣先より少し外まで光らせる
# 帯の内側の端(剣身の根元を 0、剣先を 1)。尾ほど剣先寄りで細く、先端ほど太い
TRAIL_INNER_TAIL, TRAIL_INNER_LEAD = 0.85, 0.45

PoseAt = Callable[[float], boss.Pose]


def blade(
    direction: int, pose: boss.Pose, extend: float = TRAIL_TIP_EXTEND
) -> tuple[Vec3, Vec3, Vec3]:
    """剣身の根元・剣先(a_extend だけ外まで)・体の中心(足元)のワールド座標。

    boss.Sword と同じ計算。
    """
    body = boss.Body(direction, pose)
    fr, d = body.get_frame(), pose.sword
    hand = body.upper_local(pose.hand_r)
    start = boss.SWORD_BLADE_START
    reach = start + boss.SWORD_LENGTH + extend
    return (
        fr.world(add(hand, d, start)),
        fr.world(add(hand, d, reach)),
        fr.world((0, 0, 0)),
    )


def on_layer(layer: str, p: Vec3, center: Vec3) -> bool:
    """点がこの層(体の奥か手前か)に入るか。体の中心より画面手前(南)なら手前の層。"""
    return (p[1] > center[1]) == (layer == FRONT)


def sword_trail(
    direction: int,
    frame: int,
    timing: Timing,
    pose_at: PoseAt,
    layer: str,
    extend: float = TRAIL_TIP_EXTEND,
) -> Callable[[Canvas], None]:
    """剣身が通った面を玉虫色の帯にする。持続の区切りで先端が剣を追い、消えていく区切りで尾が縮む。

    a_poseAt(持続の中の進み具合) はボスの動きと同じ関数(boss.ChargeStrikePose など)。
    a_extend は帯を剣先より外へ伸ばす長さ(炎の属性で範囲を広く見せる)。
    """
    phase, t = timing.phase(frame)
    if phase == "active":
        tail, lead, dissolve = 0.0, t, 0.0
    else:
        tail, lead, dissolve = smooth(t), 1.0, SLASH_FADE_DISSOLVE * t
    # (内側の端, 外側の端, 奥行きを決める点)
    edges: list[tuple[Point, Point, Vec3]] = []
    center: Vec3 = (0.0, 0.0, 0.0)
    for k in range(TRAIL_SAMPLES + 1):
        u = k / TRAIL_SAMPLES
        pose = pose_at(lerp(tail, lead, u))
        root, tip, center = blade(direction, pose, extend)
        # 伸ばした剣先は地面に潜らせない(元の剣先がもう地面より下なら、そこまでは許す)
        floor = min(0.0, blade(direction, pose)[1][2])
        if tip[2] < floor < root[2]:
            tip = lerp_vec(root, tip, (root[2] - floor) / (root[2] - tip[2]))
        inner = lerp_vec(root, tip, lerp(TRAIL_INNER_TAIL, TRAIL_INNER_LEAD, u))
        edges.append((project(inner), project(tip), lerp_vec(inner, tip, 0.5)))

    def draw(cv: Canvas) -> None:
        if lead - tail < 1e-6:
            return
        for i in range(TRAIL_SAMPLES):
            (in0, out0, mid0), (in1, out1, mid1) = edges[i], edges[i + 1]
            if not on_layer(layer, lerp_vec(mid0, mid1, 0.5), center):
                continue
            # 帯の横方向(内 → 外)の割合は、この区間の内側と外側の端の中点を結ぶ線で測る
            ax, ay = (in0[0] + in1[0]) / 2, (in0[1] + in1[1]) / 2
            bx, by = (out0[0] + out1[0]) / 2 - ax, (out0[1] + out1[1]) / 2 - ay
            length2 = max(bx * bx + by * by, 1e-6)
            u = (i + 0.5) / TRAIL_SAMPLES
            for x, y in fill_polygon([in0, out0, out1, in1], cv.bounds()):
                if dither(x, y, dissolve):
                    continue
                v = ((x + 0.5 - ax) * bx + (y + 0.5 - ay) * by) / length2
                cv.put(x, y, boss_slash_color(x, y, u, min(1.0, max(0.0, v))))

    return draw


# 溜め斬りの振り下ろしで、剣先が地面を打った所に広がる虹の輪とガラス片
GROUND_RING_RADIUS = 13.0
GROUND_SHARDS = 6
GROUND_SHARD_SPREAD = 12.0
GROUND_SHARD_HOP = 7.0  # 破片が跳ねる高さ


def landing(direction: int) -> tuple[Vec3, Vec3]:
    """振り下ろした剣が地面に届いた点と、体の中心。剣先が地面より下なら、剣身と地面の交点。"""
    root, tip, center = blade(direction, boss.charge_strike_pose(1.0))
    if tip[2] < 0.0 <= root[2]:
        k = root[2] / (root[2] - tip[2])
        tip = lerp_vec(root, tip, k)
    return (tip[0], tip[1], 0.0), center


def ground_impact(
    direction: int, t: float, layer: str, reach: float = 1.0
) -> Callable[[Canvas], None]:
    land, center = landing(direction)

    def draw(cv: Canvas) -> None:
        radius = lerp(2.0, GROUND_RING_RADIUS * reach, smooth(t))
        width = lerp(3.0, 1.2, t)
        x0, y0, x1, y1 = cv.bounds()
        for y in range(y0, y1):
            for x in range(x0, x1):
                wx, wy = unproject(x + 0.5, y + 0.5, 0.0)
                dx, dy = wx - land[0], wy - land[1]
                if abs(math.hypot(dx, dy) - radius) > width / 2:
                    continue
                if not on_layer(layer, (wx, wy, 0.0), center) or dither(
                    x, y, t * t
                ):
                    continue
                deg = math.degrees(math.atan2(dy, dx))
                cv.put(x, y, RAINBOW[math.floor(deg / 51.4) % len(RAINBOW)])
        for i in range(GROUND_SHARDS):
            a = math.radians(i * 360.0 / GROUND_SHARDS + 15.0)
            d = GROUND_SHARD_SPREAD * reach * smooth(t)
            p: Vec3 = (
                land[0] + d * math.cos(a),
                land[1] + d * math.sin(a),
                GROUND_SHARD_HOP * 4.0 * t * (1.0 - t),
            )
            if on_layer(layer, p, center):
                sx, sy = project(p)
                glass_shard(cv, sx, sy, GLASS[i % len(GLASS)], t < 0.5)

    return draw


# 溜め斬り・薙ぎ払いの範囲の広さの倍率(軌跡を剣先より外へ伸ばし、地面の輪を広げる)。
# 剣の大きさのままでは、1.5 倍に広げた弱攻撃の弧より小さく、重い攻撃に見えなかった(2026-11-04、作者の要望)。
# 属性の倍率(炎の FIRE_REACH)は、これに掛けて使う
HEAVY_REACH = 2.0


def reach_extend(reach: float) -> float:
    """範囲の広さの倍率を、剣の軌跡を剣先より外へ伸ばす長さに直す。"""
    return TRAIL_TIP_EXTEND + boss.SWORD_LENGTH * (reach - 1.0)


def boss_charge_slash(
    direction: int,
    frame: int,
    timing: Timing,
    layer: str,
    reach: float = HEAVY_REACH,
) -> list[Drawable]:
    """溜め斬りの軌跡。頭上から前の地面へ振り下ろし、剣先が地面を打つと虹の輪が広がる。"""
    trail = sword_trail(
        direction, frame, timing, boss.charge_strike_pose, layer, reach_extend(reach)
    )
    parts = [Custom(trail)]
    phase, t = timing.phase(frame)
    if phase == "fade":
        parts.append(Custom(ground_impact(direction, t, layer, reach)))
    return parts


def boss_sweep(
    direction: int,
    frame: int,
    timing: Timing,
    layer: str,
    reach: float = HEAVY_REACH,
) -> list[Drawable]:
    """薙ぎ払いの軌跡。右後ろから前を通って左後ろまで、大きな玉虫色の帯。"""
    trail = sword_trail(
        direction, frame, timing, boss.sweep_swing_pose, layer, reach_extend(reach)
    )
    return [Custom(trail)]


# 溜め: 掲げた剣へ光の粒が集まって剣が光をまとい、振り下ろす直前に白く光る(プレイヤーへの予兆)
CHARGE_MOTES = 10
CHARGE_GATHER_START = 0.15  # 粒が集まり始める割合(剣を掲げ始めてすぐ)
CHARGE_MOTE_CYCLE = 0.3  # 1粒が集まりきるまでにかかる割合
CHARGE_MOTE_REACH = 18.0  # 粒が出てくる距離
CHARGE_MOTE_SPIN = 100.0  # 集まる間に回り込む角度
CHARGE_MOTE_STREAK = 0.15  # 粒の尾の長さ(進み具合で)
CHARGE_MOTE_ARRIVE = 0.75  # 粒がこの進み具合を過ぎたら白く光る
CHARGE_SHINE_START = 0.8  # 光が白くなる割合
# 剣をまとう光は、剣の背後の輝きとして、剣の奥行きによらず常に奥側の層に描く。
# 剣身に線を重ねると剣の絵に隠れ、手前の層に置くと、剣が頭に重なる向き(東・西)で
# 顔の上に白い塊が乗るため。奥側なら、体からはみ出した部分だけが輝いて見える
AURA_INNER = 1.6  # 縁取りの内側(剣身の太さより少し外)
AURA_OUTER_MIN, AURA_OUTER_MAX = 2.6, 3.6  # 縁取りの外側(脈打つ)
GOLDEN_ANGLE = 137.5  # 粒の出てくる方向を偏らせずにばらすため


def boss_charge(
    direction: int, frame: int, timing: Timing, layer: str
) -> list[Drawable]:
    _, t = timing.phase(frame)
    root, tip, center = blade(direction, boss.charge_raise_pose(t, frame))

    def mote_pos(i: int, p: float) -> Vec3:
        target = lerp_vec(root, tip, 0.35 + 0.5 * ((i * 0.37) % 1.0))
        az = math.radians(i * GOLDEN_ANGLE + CHARGE_MOTE_SPIN * p)
        el = math.radians(-40.0 + 80.0 * ((i * 0.61) % 1.0))
        r = CHARGE_MOTE_REACH * (1.0 - smooth(p))
        return (
            target[0] + r * math.cos(el) * math.cos(az),
            target[1] + r * math.cos(el) * math.sin(az),
            target[2] + r * math.sin(el),
        )

    def aura(cv: Canvas) -> None:
        shine = t >= CHARGE_SHINE_START
        pulse = 0.5 + 0.5 * math.sin(frame * math.pi / 2)
        outer = lerp(AURA_OUTER_MIN, AURA_OUTER_MAX, 1.0 if shine else pulse)
        a, b = project(root), project(tip)
        ring = fill_capsule(a, b, outer, outer) - fill_capsule(
            a, b, AURA_INNER, AURA_INNER
        )
        for x, y in ring:
            band = (x + y) // 2 + frame
            cv.put(x, y, "bCore" if shine else RAINBOW[band % len(RAINBOW)])

    def draw(cv: Canvas) -> None:
        if t >= CHARGE_GATHER_START:
            for i in range(CHARGE_MOTES):
                p = (
                    (t - CHARGE_GATHER_START) / CHARGE_MOTE_CYCLE + i / CHARGE_MOTES
                ) % 1.0
                head = mote_pos(i, p)
                if not on_layer(layer, head, center):
                    continue
                color = "bCore" if p > CHARGE_MOTE_ARRIVE else RAINBOW[i % len(RAINBOW)]
                tail = mote_pos(i, max(0.0, p - CHARGE_MOTE_STREAK))
                line(cv, project(tail), project(head), color)
                sx, sy = project(head)
                cv.put(math.floor(sx), math.floor(sy), "bCore")
        if t > boss.CHARGE_REACH and layer == BACK:
            aura(cv)
        if t >= CHARGE_SHINE_START and on_layer(layer, tip, center):
            sx, sy = project(tip)
            draw_twinkle(cv, sx, sy, 2 if frame % 2 == 0 else 1, "X")

    return [Custom(draw)]


# ---- 術式 ----
# 貫通術式の光の槍。狙った方向へ飛ぶので、ゲームで回してドットが崩れないよう16方向を描く。
# 行は東から時計回りに 22.5° ずつ(画面の向き。キャラの8方向と同じ回り方)
LANCE_DIRECTIONS = 16
LANCE_SHAFT_THIN = 0.55  # 柄の後端の太さ(穂先の付け根に対する割合)
LANCE_TRAIL_BAND = 3.0  # 光の筋の虹の帯の幅
LANCE_TRAIL_CORE = 0.7  # 光の筋の芯(白)の半分の太さ
# 光の筋の間引き。端へ向かう割合の2乗で増やし、根元は詰めて帯に見せる
# (割合のまま間引くと、根元から市松模様になって点線に見える)
LANCE_TRAIL_DISSOLVE = 0.9
LANCE_TRAIL_TAPER = 0.6  # 光の筋の端の細り方(1 で端が尖る)
LANCE_CORE_SOLID = 0.6  # 芯を途切れさせない範囲(筋の長さに対する割合)


@dataclass(frozen=True)
class LanceLook:
    """光の槍の大きさ。増幅術式の槍は太く長い。"""

    canvas: CanvasSpec
    length: float  # 穂先から後端まで
    head: float  # 穂先の長さ
    width: float  # 穂先の付け根の半分の太さ
    trail: float  # 後ろに伸びる光の筋の長さ
    trail_width: float  # 光の筋の根元の半分の太さ


LANCE = LanceLook(
    CanvasSpec(48, 48, (0, 0), LANCE_DIRECTIONS, centered=True),
    18.0,
    7.0,
    3.0,
    13.0,
    3.0,
)
LANCE_AMP = LanceLook(
    CanvasSpec(72, 72, (0, 0), LANCE_DIRECTIONS, centered=True),
    26.0,
    10.0,
    4.5,
    20.0,
    4.5,
)


def lance(
    direction: int, frame: int, timing: Timing, look: LanceLook = LANCE
) -> list[Drawable]:
    """貫通術式の光の槍。ステンドグラスの細長い槍が、後ろに虹の光の筋を引く。

    穂先と柄を左右に割った4枚の色ガラスを鉛の線で区切り、穂先の芯を白く光らせる。
    光の筋の虹は後ろへ流れ、ループの1周でちょうど帯の1巡りぶん流れる(継ぎ目が出ない)。
    """
    angle = math.radians(direction * 360.0 / LANCE_DIRECTIONS)
    ca, sa = math.cos(angle), math.sin(angle)
    c = look.canvas.width / 2
    half = look.length / 2
    scroll = LANCE_TRAIL_BAND * len(RAINBOW) * timing.progress(frame)
    shift = frame // 2

    def to_screen(p: Point) -> Point:
        """槍の座標(x が前、y が右)を画面へ。"""
        x, y = p
        return (c + x * ca - y * sa, c + x * sa + y * ca)

    def draw(cv: Canvas) -> None:
        x0, y0, x1, y1 = cv.bounds()
        for y in range(y0, y1):
            for x in range(x0, x1):
                dx, dy = x + 0.5 - c, y + 0.5 - c
                lx, ly = dx * ca + dy * sa, -dx * sa + dy * ca
                k = (-half - lx) / look.trail  # 0 が槍の後端、1 が筋の端
                if not -0.2 <= k <= 1.0:
                    continue
                k = max(0.0, k)
                if abs(ly) > look.trail_width * (1.0 - LANCE_TRAIL_TAPER * k):
                    continue
                core = abs(ly) < LANCE_TRAIL_CORE
                # 芯は端の近くまで途切れさせない(間引くと点線に見える)
                fade = (max(0.0, k - LANCE_CORE_SOLID) if core else k) ** 2
                if dither(x, y, fade * LANCE_TRAIL_DISSOLVE):
                    continue
                band = math.floor((lx + scroll) / LANCE_TRAIL_BAND)
                cv.put(x, y, "bCore" if core else RAINBOW[band % len(RAINBOW)])
        w, thin = look.width, look.width * LANCE_SHAFT_THIN
        neck = half - look.head
        tip, end = (half, 0.0), (-half, 0.0)
        panes: list[list[Point]] = [
            [tip, (neck, -w), (neck, 0.0)],
            [tip, (neck, 0.0), (neck, w)],
            [(neck, -w), (neck, 0.0), end, (-half + 1.5, -thin)],
            [(neck, 0.0), (neck, w), (-half + 1.5, thin), end],
        ]
        for i, pane in enumerate(panes):
            mask = fill_polygon([to_screen(q) for q in pane], cv.bounds())
            cv.part(mask, GLASS[(i + shift) % len(GLASS)])
        line(cv, to_screen((half - 1.5, 0.0)), to_screen((neck - 1.0, 0.0)), "X")

    return [Custom(draw)]


# 遠隔術式の魔法陣。ボスのまわりの、弾を撃ち出す場所に浮かぶステンドグラスのバラ窓。
# 開く → 待つ(ループ。増幅で溜めが伸びても待てる)→ 弾を放って砕ける、の3枚
REMOTE_CANVAS = CanvasSpec(40, 40, (0, 0), 1, centered=True)
REMOTE_RADIUS = 12.0
REMOTE_INNER = 5.5  # 中心の光の半径
REMOTE_PANES = 8
REMOTE_ARC_STEPS = 3  # 窓の外周の弧を何本の線でつなぐか
REMOTE_HALO_GAP = 3.0  # 窓の外の虹のにじみまでの距離
REMOTE_SHATTER = 14.0  # 砕けた破片が飛ぶ距離


def rose_panes(
    cx: float, cy: float, inner_radius: float, outer_radius: float, scale: float = 1.0
) -> list[list[Point]]:
    """バラ窓の色ガラス(内側の円と外側の円の間を、放射状に区切った扇形)。"""
    panes: list[list[Point]] = []
    for i in range(REMOTE_PANES):
        a0 = math.radians(-90.0 + i * 360.0 / REMOTE_PANES)
        a1 = math.radians(-90.0 + (i + 1) * 360.0 / REMOTE_PANES)
        outer = [
            lerp(a0, a1, k / REMOTE_ARC_STEPS) for k in range(REMOTE_ARC_STEPS + 1)
        ]
        pts = [
            (
                cx + outer_radius * scale * math.cos(a),
                cy + outer_radius * scale * math.sin(a),
            )
            for a in outer
        ]
        pts += [
            (
                cx + inner_radius * scale * math.cos(a),
                cy + inner_radius * scale * math.sin(a),
            )
            for a in (a1, a0)
        ]
        panes.append(pts)
    return panes


def rose_window(
    cv: Canvas,
    c: float,
    scale: float,
    visible: int,
    halo: float,
    glow: float,
) -> None:
    """バラ窓を描く。a_visible 枚目までのガラスを描き、a_halo は虹のにじみの回転(度)。"""
    if scale <= 0.0:
        return
    Ring(
        cv, c, c, (REMOTE_RADIUS + REMOTE_HALO_GAP) * scale, 3.0 * scale,
        lambda _x, _y, deg: RAINBOW_FAINT[math.floor((deg + halo) / 51.4) % 7],
    )  # fmt: skip
    for i, pane in enumerate(rose_panes(c, c, REMOTE_INNER, REMOTE_RADIUS, scale)):
        if i < visible:
            cv.part(fill_polygon(pane), GLASS[i % len(GLASS)])
    disc(cv, c, c, (REMOTE_INNER - 1.0) * scale * glow, "bCore")


def remote_open(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """遠隔の魔法陣が開く。小さな光から広がり、ガラスが1枚ずつはまっていく。"""
    t = timing.progress(frame)
    c = REMOTE_CANVAS.width / 2
    visible = math.ceil(REMOTE_PANES * min(1.0, t * 1.3))

    def draw(cv: Canvas) -> None:
        rose_window(cv, c, lerp(0.3, 1.0, smooth(t)), visible, -90.0 * (1.0 - t), 1.0)

    return [Custom(draw)]


def remote_hold(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """遠隔の魔法陣が、弾を放つまで待つ(ループ)。にじみの虹が回り、中心の光が脈打つ。

    ガラスは回さない。8枚に5色を順に塗っているので、回すとループの継ぎ目で色が飛ぶため。
    """
    t = timing.progress(frame)
    c = REMOTE_CANVAS.width / 2

    def draw(cv: Canvas) -> None:
        glow = 0.85 + 0.15 * math.cos(2.0 * math.pi * t)
        rose_window(cv, c, 1.0, REMOTE_PANES, 51.4 * t, glow)

    return [Custom(draw)]


def remote_release(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """遠隔の魔法陣が弾を放って砕ける。中心が白く閃き、ガラスが外へ飛び散って消える。"""
    t = timing.progress(frame)
    c = REMOTE_CANVAS.width / 2

    def draw(cv: Canvas) -> None:
        if t < 0.25:
            disc(cv, c, c, lerp(REMOTE_INNER + 1.0, 2.0, t / 0.25), "bCore")
        k = smooth(t)
        for i, pane in enumerate(rose_panes(0.0, 0.0, REMOTE_INNER, REMOTE_RADIUS)):
            a = math.radians(-90.0 + (i + 0.5) * 360.0 / REMOTE_PANES)
            d = REMOTE_SHATTER * k
            ox, oy = c + d * math.cos(a), c + d * math.sin(a)
            if t < 0.5:
                size = 1.0 - t
                shard = [(ox + x * size, oy + y * size) for x, y in pane]
                cv.part(fill_polygon(shard), GLASS[i % len(GLASS)])
            else:
                mx = sum(x for x, _ in pane) / len(pane)
                my = sum(y for _, y in pane) / len(pane)
                glass_shard(
                    cv, ox + mx * 0.6, oy + my * 0.6, GLASS[i % len(GLASS)], t < 0.7
                )

    return [Custom(draw)]


# 足元の術式陣。詠唱の間、ボスの足元の地面に浮かぶ。共通の輪に、乗せた術式ごとの紋様を重ねる
# (貫通=直線と矢じり、拡散=前へ開く3本の線、遠隔=外の小さな衛星の輪、増幅=内側の六芒星)。
# 地面の上なので、常にボスより先(下)に描く。足元の位置はキャラの絵とそろえる
# (斬撃と同じく、キャラの絵の左上から (-16, -6) ずらす。下へは紋様のぶん長い)
SIGIL_CANVAS = CanvasSpec(96, 84, (16, 6), 1)
# 地面の縦のつぶれ方。キャラの絵の見下ろしの角度(rig.TILT_DEG)のままでは縦が 0.36 倍につぶれ、
# 紋様が足元の細い帯に押し込まれて読めないため、術式陣だけ緩める
SIGIL_FLATTEN = 0.5
SIGIL_R_OUT, SIGIL_R_IN = 30.0, 25.0
SIGIL_TICKS = 16  # 2つの輪の間の目盛り(長短を交互に置く)
SIGIL_SEGMENTS = 48  # 円を何本の線でつなぐか
SIGIL_SHEEN = 8  # ループで流れる光の縞の間隔
SIGIL_SATELLITE_R = 6.0
SIGIL_SATELLITE_AT = SIGIL_R_OUT + 8.0
SIGIL_STAR_R = SIGIL_R_IN * 0.72
SIGIL_ARROW = 6.0  # 矢じりの大きさ

Polyline = list[Vec3]


def sigil_project(p: Vec3) -> Point:
    """術式陣の地面の点を画面へ(縦のつぶれ方だけ SIGIL_FLATTEN にした Project)。"""
    return (ANCHOR[0] + p[0], ANCHOR[1] + p[1] * SIGIL_FLATTEN)


def ground_circle(r: float, cx: float = 0.0, cy: float = 0.0) -> Polyline:
    return [
        (
            cx + r * math.cos(2.0 * math.pi * k / SIGIL_SEGMENTS),
            cy + r * math.sin(2.0 * math.pi * k / SIGIL_SEGMENTS),
            0.0,
        )
        for k in range(SIGIL_SEGMENTS + 1)
    ]


def ground_at(r: float, deg: float) -> Vec3:
    a = math.radians(deg)
    return (r * math.cos(a), r * math.sin(a), 0.0)


def sigil_base(rot: float) -> list[Polyline]:
    lines = [ground_circle(SIGIL_R_OUT), ground_circle(SIGIL_R_IN)]
    for i in range(SIGIL_TICKS):
        deg = rot + i * 360.0 / SIGIL_TICKS
        inner = SIGIL_R_IN + (1.0 if i % 2 == 0 else 2.0)
        lines.append([ground_at(inner, deg), ground_at(SIGIL_R_OUT - 1.0, deg)])
    return lines


def sigil_pierce(_rot: float) -> list[Polyline]:
    r = SIGIL_R_IN - 2.0
    a = SIGIL_ARROW
    return [
        [(-r, 0.0, 0.0), (r, 0.0, 0.0)],
        [(r - a, -a, 0.0), (r, 0.0, 0.0), (r - a, a, 0.0)],
        [(-r + a, -a, 0.0), (-r, 0.0, 0.0), (-r + a, a, 0.0)],
    ]


def sigil_spread(_rot: float) -> list[Polyline]:
    # 画面の手前(南)へ開く3本。地面は縦につぶれて見えるので、横に広く開く
    return [
        [(0.0, 0.0, 0.0), ground_at(SIGIL_R_IN - 2.0, deg)]
        for deg in (25.0, 90.0, 155.0)
    ]


def sigil_remote(_rot: float) -> list[Polyline]:
    lines: list[Polyline] = []
    for deg in (45.0, 135.0, 225.0, 315.0):  # 真後ろに置くとボスの体に隠れる
        cx, cy, _ = ground_at(SIGIL_SATELLITE_AT, deg)
        lines.append(ground_circle(SIGIL_SATELLITE_R, cx, cy))
    return lines


def sigil_amplify(_rot: float) -> list[Polyline]:
    lines: list[Polyline] = []
    for start in (-90.0, 90.0):
        tri = [ground_at(SIGIL_STAR_R, start + k * 120.0) for k in range(4)]
        lines.append(tri)
    return lines


SigilShape = Callable[[float], list[Polyline]]
# 紋様ごとの形と色(None は共通の輪で、虹色に塗る)
SIGIL_LAYERS: dict[str, tuple[SigilShape, str | None]] = {
    "base": (sigil_base, None),
    "pierce": (sigil_pierce, "rb4"),
    "spread": (sigil_spread, "rb2"),
    "remote": (sigil_remote, "rb3"),
    "amplify": (sigil_amplify, "rb0"),
}


def sigil(
    _direction: int, frame: int, timing: Timing, layer: str, open_: bool
) -> list[Drawable]:
    """術式陣の1枚。a_open なら線を描き出していき、そうでなければ回りながら光が流れる(ループ)。

    消えるときは、描き出し(_open)を逆に再生する。
    """
    t = timing.progress(frame)
    shape, color = SIGIL_LAYERS[layer]
    # ループの1周で目盛り2つぶん回す(長短を交互に置いたので、2つで元の形に戻る)
    rot = 0.0 if open_ else 2.0 * 360.0 / SIGIL_TICKS * t
    progress = smooth(t) if open_ else 1.0

    def draw(cv: Canvas) -> None:
        cx, cy = sigil_project((0.0, 0.0, 0.0))
        # 色は線ごとではなく、ピクセルの位置で決める(虹の向き・流れる光の縞)
        pixels: set[tuple[int, int]] = set()
        for line in shape(rot):
            count = math.ceil((len(line) - 1) * progress)
            for p, q in zip(line[:count], line[1 : count + 1]):
                pixels.update(line_pixels(sigil_project(p), sigil_project(q)))
        for x, y in pixels:
            if not open_ and ((x - y) // 2 - frame) % SIGIL_SHEEN == 0:
                key = "bCore"
            elif color is None:
                deg = math.degrees(math.atan2(y + 0.5 - cy, x + 0.5 - cx))
                key = RAINBOW[math.floor(deg / 51.4) % len(RAINBOW)]
            else:
                key = color
            cv.put(x, y, key)

    return [Custom(draw)]


EffectFn = Callable[[int, int, Timing], list[Drawable]]
# 奥側と手前側の2枚に分けて書き出すもの。コマ数は2枚で共通(animations.json はこの名前)
LAYERED: dict[str, Callable[..., list[Drawable]]] = {
    "boss_charge": boss_charge,
    "boss_charge_slash": boss_charge_slash,
    "boss_sweep": boss_sweep,
}
ACTIONS: dict[str, EffectFn] = {
    "player_slash": player_slash,
    "boss_light_slash": boss_light_slash,
    "magic_bolt": magic_bolt,
    "magic_bolt_impact": magic_bolt_impact,
    "hit_spark_player": player_hit_spark,
    "hit_spark_boss": boss_hit_spark,
    "guard_spark": guard_spark,
    "guard_break": guard_break,
    "just_evade": just_evade,
    "just_guard": just_guard,
}
CANVASES: dict[str, CanvasSpec] = {
    "player_slash": SWING_CANVAS,
    "boss_light_slash": SWING_CANVAS,
    "magic_bolt": BOLT_CANVAS,
    "magic_bolt_impact": BURST_CANVAS,
    "hit_spark_player": SPARK_CANVAS,
    "hit_spark_boss": SPARK_CANVAS,
    "guard_spark": SPARK_CANVAS,
    "guard_break": BREAK_CANVAS,
    "just_evade": FLASH_CANVAS,
    "just_guard": FLASH_CANVAS,
}
TIMING_KEYS: dict[str, str] = {}  # 書き出す名前 → animations.json の名前(違うものだけ)
ACTIONS |= {
    "magic_bolt_amp": partial(magic_bolt, look=BOLT_AMP),
    "magic_bolt_amp_impact": partial(
        magic_bolt_impact,
        canvas=BURST_AMP_CANVAS,
        scale=IMPACT_AMP_SCALE,
        shards=IMPACT_AMP_SHARDS,
    ),
    "lance": lance,
    "lance_amp": partial(lance, look=LANCE_AMP),
    "remote_open": remote_open,
    "remote_hold": remote_hold,
    "remote_release": remote_release,
    "player_bolt": player_bolt,
    "player_bolt_full": partial(player_bolt, look=PLAYER_BOLT_FULL),
    "player_bolt_impact": player_bolt_impact,
    "player_bolt_full_impact": partial(
        player_bolt_impact, canvas=BURST_AMP_CANVAS, scale=PLAYER_IMPACT_FULL_SCALE
    ),
    "magic_charged": magic_charged,
}
CANVASES |= {
    "player_bolt": PLAYER_BOLT.canvas,
    "player_bolt_full": PLAYER_BOLT_FULL.canvas,
    "player_bolt_impact": BURST_CANVAS,
    "player_bolt_full_impact": BURST_AMP_CANVAS,
    "magic_charged": CHARGED_CANVAS,
    "magic_bolt_amp": BOLT_AMP_CANVAS,
    "magic_bolt_amp_impact": BURST_AMP_CANVAS,
    "lance": LANCE.canvas,
    "lance_amp": LANCE_AMP.canvas,
    "remote_open": REMOTE_CANVAS,
    "remote_hold": REMOTE_CANVAS,
    "remote_release": REMOTE_CANVAS,
}
# 地面に描くもの(常にキャラより先に描く)
GROUND: set[str] = set()
for _layer in SIGIL_LAYERS:
    for _open, _suffix, _timing in (
        (True, "_open", "sigil_open"),
        (False, "", "sigil_loop"),
    ):
        _action = f"sigil_{_layer}{_suffix}"
        ACTIONS[_action] = partial(sigil, layer=_layer, open_=_open)
        CANVASES[_action] = SIGIL_CANVAS
        TIMING_KEYS[_action] = _timing
        GROUND.add(_action)
for _name, _fn in LAYERED.items():
    for _layer in (BACK, FRONT):
        _action = f"{_name}_{_layer}"
        ACTIONS[_action] = partial(_fn, layer=_layer)
        CANVASES[_action] = TRAIL_CANVAS if _name in TRAILS else SLASH_CANVAS
        TIMING_KEYS[_action] = _name


# ---- 形態移行 ----
# ボスが第二形態へ移るとき(と第二形態の間)に、ゲームが撒く虹の光の粒と、衝撃で地面に広がる虹の輪。
# 粒は虹の色ごとに1枚(rainbow_mote_0〜6)。ゲームが粒の寿命の長さに引き伸ばして流し、動きもゲームが付けるので、
# 絵はその場でまたたいて、芯だけになって消えるところまでを描く
MOTE_CANVAS = CanvasSpec(8, 8, (0, 0), 1, centered=True)
MOTE_SHRINK_FROM = 0.6  # 十字が消えて芯の1点だけになる割合
MOTE_FADE_FROM = 0.75  # 芯を間引き始める割合
MOTE_TWINKLE_PERIOD = 4  # またたきの周期(コマ)。半分のコマで十字が長く伸びる
# 衝撃の輪は、押し離されたプレイヤーの先まで届く大きさにする
# (押す距離 BossParams::PHASE_CHANGE_PUSH_DISTANCE = 120px + 体どうしの距離 34px。押す距離を変えたらここも見直す)
PHASE_RING_RADIUS = 160.0
PHASE_RING_START = 8.0
PHASE_RING_WIDTH_START, PHASE_RING_WIDTH_END = 6.0, 2.0  # 輪の太さ(地面の上の長さ)
PHASE_RING_EDGE = 0.35  # 外側の縁を白く光らせる割合(輪の太さに対して)
PHASE_RING_EDGE_END = 0.4  # 白い縁が消える割合
# 横は輪の直径 + 太さ、縦は地面のつぶれ(TILT_TAN)ぶん縮めた直径 + 太さが収まる大きさ
PHASE_RING_CANVAS = CanvasSpec(328, 128, (0, 0), 1, centered=True)


def rainbow_mote(
    _direction: int, frame: int, timing: Timing, color: str
) -> list[Drawable]:
    """虹の光の粒。十字にまたたき、芯だけになって、間引かれながら消える。"""
    t = timing.progress(frame)
    x = y = math.floor(MOTE_CANVAS.width / 2)

    def draw(cv: Canvas) -> None:
        if t >= MOTE_FADE_FROM:
            k = (t - MOTE_FADE_FROM) / (1.0 - MOTE_FADE_FROM)
            if not dither(x, y + frame, k):
                cv.put(x, y, color)
            return
        if t < MOTE_SHRINK_FROM:
            long = frame % MOTE_TWINKLE_PERIOD < MOTE_TWINKLE_PERIOD // 2
            draw_twinkle(cv, x, y, 2 if long else 1, color)
        cv.put(x, y, "bCore")

    return [Custom(draw)]


def phase_ring(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """形態移行の衝撃。地面に虹の輪が勢いよく広がり、外側の白い縁が先に消え、輪は間引かれながら消える。"""
    t = timing.progress(frame)
    cx, cy = PHASE_RING_CANVAS.width / 2, PHASE_RING_CANVAS.height / 2
    # 最初に一気に広がり、外へ行くほど遅くなる(押し離される動きと合わせる)
    radius = lerp(PHASE_RING_START, PHASE_RING_RADIUS, 1.0 - (1.0 - t) ** 3)
    width = lerp(PHASE_RING_WIDTH_START, PHASE_RING_WIDTH_END, t)

    def draw(cv: Canvas) -> None:
        for y in range(PHASE_RING_CANVAS.height):
            for x in range(PHASE_RING_CANVAS.width):
                # 地面は見下ろしで上下がつぶれて写るので、つぶれを戻して地面の上の距離で比べる
                dx, dy = x + 0.5 - cx, (y + 0.5 - cy) / TILT_TAN
                off = math.hypot(dx, dy) - radius
                if abs(off) > width / 2 or dither(x, y, t * t):
                    continue
                if t < PHASE_RING_EDGE_END and off > width * (0.5 - PHASE_RING_EDGE):
                    cv.put(x, y, "bCore")
                    continue
                deg = math.degrees(math.atan2(dy, dx))
                cv.put(x, y, RAINBOW[math.floor(deg / 51.4) % len(RAINBOW)])

    return [Custom(draw)]


ACTIONS["phase_ring"] = phase_ring
CANVASES["phase_ring"] = PHASE_RING_CANVAS
GROUND.add("phase_ring")
for _i, _color in enumerate(RAINBOW):
    _action = f"rainbow_mote_{_i}"
    ACTIONS[_action] = partial(rainbow_mote, color=_color)
    CANVASES[_action] = MOTE_CANVAS
    TIMING_KEYS[_action] = "rainbow_mote"


# ---- 開始の演出 ----
# ボスが浮いて降りてくる間の、地面の影。ゲームが降りた割合に合わせてコマを選ぶ(1コマ目が一番高い所)。
# 最後のコマはボスの絵の足元の影(boss.Build の Ground)と同じ形・同じ色なので、
# 降り立った後に影付きの普段の絵へ切り替えても、影は変わらない
SHADOW_CANVAS = CanvasSpec(directions=1)
SHADOW_MIN_SCALE = 0.4  # 一番高い所での影の大きさ(降り立ったときに対する割合)
SHADOW_MAX_THIN = 0.75  # 一番高い所で間引く割合(薄く見せる)


def boss_shadow(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    scale = lerp(SHADOW_MIN_SCALE, 1.0, t)
    thin = (1.0 - t) * SHADOW_MAX_THIN

    def draw(cv: Canvas) -> None:
        mask = ground_ellipse(boss.SHADOW_RX * scale, boss.SHADOW_RY * scale)
        for x, y in mask:
            if not dither(x, y, thin):
                cv.put(x, y, "bShadow")

    return [Custom(draw)]


ACTIONS["boss_shadow"] = boss_shadow
CANVASES["boss_shadow"] = SHADOW_CANVAS
GROUND.add("boss_shadow")


# ---- 属性 ----
# 属性はボスの基本攻撃(と、それに乗る術式の弾)に乗せる。攻撃の形はそのままに、虹色と色ガラスと
# 白い芯を属性の色に塗り替える(エフェクトを直せば、属性版もそろって直る)。
# 属性ごとの粒(particle)は、ゲームが軌跡や弾のまわりに撒く。
# 炎だけは企画の「範囲が広い」に合わせて、斬撃・剣の軌跡・着弾を広げる
Rgb = tuple[int, int, int]
RAINBOW_ALPHA, FAINT_ALPHA = 0.7, 0.3  # PALETTE の rb・rf と同じ不透明度
PARTICLE_CANVAS = CanvasSpec(16, 16, (0, 0), 1, centered=True)
# 風の属性の当たりは、当たりの火花(hit_spark_boss)の代わりに出るので、同じ大きさにそろえる
WIND_HIT_CANVAS = SPARK_CANVAS
FIRE_REACH = 1.35
CANVAS_STEP = 4  # 広げた着弾のキャンバスの大きさをそろえる単位
# 色替えするエフェクト
ELEMENT_TARGETS = (
    "boss_light_slash",
    "boss_charge_back",
    "boss_charge_front",
    "boss_charge_slash_back",
    "boss_charge_slash_front",
    "boss_sweep_back",
    "boss_sweep_front",
    "magic_bolt",
    "magic_bolt_impact",
    "magic_bolt_amp",
    "magic_bolt_amp_impact",
    "lance",
    "lance_amp",
    "hit_spark_boss",
)


def fire_particle(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """炎の粒。揺れながら昇って小さくなる火。最後は火の粉になって消える。"""
    t = timing.progress(frame)
    c = PARTICLE_CANVAS.width / 2
    x = c + 1.2 * math.sin(3.0 * math.pi * t)
    y = c + 3.0 - 7.0 * t

    def draw(cv: Canvas) -> None:
        if t > 0.75:
            if not dither(math.floor(x), math.floor(y), (t - 0.75) * 3.0):
                cv.put(math.floor(x), math.floor(y), "fireO")
            return
        r = lerp(2.8, 1.2, t)
        for scale, color in ((1.0, "fireR"), (0.6, "fireO")):
            rr = r * scale
            body = fill_ellipse(x, y, rr, rr)
            tongue = fill_polygon(
                [(x - rr * 0.8, y), (x, y - rr * 2.2), (x + rr * 0.8, y)]
            )
            cv.paint(body | tongue, color)
        cv.put(math.floor(x), math.floor(y), "fireY")

    return [Custom(draw)]


def ice_particle(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """氷の粒。小さな氷の結晶が現れて瞬き、ゆっくり落ちながら消える。"""
    t = timing.progress(frame)
    c = PARTICLE_CANVAS.width / 2
    size = math.sin(math.pi * t)
    arm = round(3.0 * size)
    x, y = c, c + 2.0 * t

    def draw(cv: Canvas) -> None:
        if arm <= 0:
            return
        for deg in range(0, 360, 60):
            a = math.radians(deg)
            line(cv, (x, y), (x + arm * math.cos(a), y + arm * math.sin(a)), "iceB")
        cv.put(math.floor(x), math.floor(y), "iceW")
        if frame % 3 == 0 and size > 0.5:
            draw_twinkle(cv, x, y, 1, "iceW")

    return [Custom(draw)]


WIND_POINTS = 10  # 風の筋をつなぐ点の数
WIND_HEAD = 3  # 風の筋の先の、白く光る点の数


def wind_curl(
    cv: Canvas,
    cx: float,
    cy: float,
    start: float,
    radius: float,
    t: float,
    scale: float = 1.0,
) -> None:
    """渦を巻く風の筋。a_start(度)から回りながら外へ開く。a_t で間引いて消す。
    a_scale は開き方の倍率(当たりのエフェクトの大きさに合わせる)。"""
    pts: list[Point] = []
    for k in range(WIND_POINTS):
        a = math.radians(start + k * 14.0)
        r = radius + k * 0.45 * scale
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        color = "windW" if k >= WIND_POINTS - 1 - WIND_HEAD else "windG"
        for x, y in line_pixels(p, q):
            if not dither(x, y, t * t):
                cv.put(x, y, color)


def wind_particle(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """風の粒。短い風の筋が渦を巻きながら広がって消える。"""
    t = timing.progress(frame)
    c = PARTICLE_CANVAS.width / 2

    def draw(cv: Canvas) -> None:
        wind_curl(cv, c, c, 200.0 * t, 1.5 + 2.0 * t, t)

    return [Custom(draw)]


def wind_hit(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """風の属性の当たり。3本の風の筋が渦を巻きながら外へ吹き飛ぶ(強いノックバックを見せる)。"""
    t = timing.progress(frame)
    c = WIND_HIT_CANVAS.width / 2

    def draw(cv: Canvas) -> None:
        s = IMPACT_SCALE
        for i in range(3):
            wind_curl(cv, c, c, i * 120.0 + 120.0 * t, lerp(3.0, 10.0, smooth(t)) * s, t, s)
        if t < 0.2:
            disc(cv, c, c, lerp(4.0, 1.5, t / 0.2) * s, "windW")

    return [Custom(draw)]


def light_particle(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """光の粒。十字にまたたく光が、少し昇りながら消える。"""
    t = timing.progress(frame)
    c = PARTICLE_CANVAS.width / 2
    size = round(3.0 * math.sin(math.pi * t))
    x, y = c, c + 1.0 - 2.0 * t

    def draw(cv: Canvas) -> None:
        if size <= 0:
            return
        draw_twinkle(cv, x, y, size, "lightW")
        for k in range(1, size):
            for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                cv.put(math.floor(x) + sx * k, math.floor(y) + sy * k, "lightG")
        cv.put(math.floor(x), math.floor(y), "lightG")

    return [Custom(draw)]


def dark_particle(_direction: int, frame: int, timing: Timing) -> list[Drawable]:
    """闇の粒。紫の靄がふくらみながら立ち昇り、ほどけて消える。"""
    t = timing.progress(frame)
    c = PARTICLE_CANVAS.width / 2
    r = lerp(1.5, 3.5, t)
    x, y = c, c + 2.0 - 6.0 * t

    def draw(cv: Canvas) -> None:
        for px, py in fill_ellipse(x, y, r, r):
            if dither(px, py, t**1.5 * 0.9):
                continue
            inner = math.hypot(px + 0.5 - x, py + 0.5 - y) < r * 0.5
            cv.put(px, py, "darkP" if inner else "darkD")
        if t < 0.6:
            cv.put(math.floor(x - r * 0.3), math.floor(y - r * 0.3), "darkL")

    return [Custom(draw)]


# 氷の属性を受けて遅くなっている間、プレイヤーにまとわせる冷気(ループ)。足元の霜と、
# 体のまわりを回りながら昇る氷の粒。キャラの絵と同じ大きさで、同じ位置に重ねる(向きによらない)。
# 粒は体の奥と手前を回るので、奥側(_back。霜もこちら)と手前側(_front)に分ける
CHILL_CANVAS = CanvasSpec(64, 64, (0, 0), 1)
# 霜は足と影に隠れない大きさにする(半径 11 では、ほとんど足元の影に埋もれた)
CHILL_FROST_R = 16.0  # 足元の霜の半径
CHILL_FROST_SPIKES = 12  # 霜のふちのとげの数
CHILL_FROST_DENT = 0.72  # とげの間のくぼみ(半径に対する割合)
CHILL_CRYSTAL_H = (3.0, 5.0, 4.0)  # とげの先に立つ氷の結晶の高さ(順に繰り返す)
CHILL_MOTES = 12
CHILL_ORBIT_R = 9.0  # 粒が回る半径(体の太さより外)
CHILL_ORBIT_TURN = 0.6  # 粒が昇りきるまでに回る量(周)
CHILL_RISE = 30.0  # 粒が昇る高さ
CHILL_RISE_START = 2.0


def chill(_direction: int, frame: int, timing: Timing, layer: str) -> list[Drawable]:
    """氷の属性で遅くなっている間の冷気。足元に霜が張り、氷の粒が体のまわりを昇って消える。"""
    t = timing.progress(frame)
    center: Vec3 = (0.0, 0.0, 0.0)

    def draw(cv: Canvas) -> None:
        n = CHILL_FROST_SPIKES * 2
        ground: list[Vec3] = []
        for i in range(n):
            a = 2.0 * math.pi * i / n
            r = CHILL_FROST_R * (1.0 if i % 2 == 0 else CHILL_FROST_DENT)
            ground.append((r * math.cos(a), r * math.sin(a), 0.0))
        if layer == BACK:
            frost = fill_polygon([project(p) for p in ground])
            cv.outline(frost, "iceB")
            for x, y in frost:
                cv.put(x, y, "iceFrost")
        # とげの先に小さな氷の結晶が立ち、順に光る(ループの1周でちょうど1巡り)
        shine = frame * CHILL_FROST_SPIKES // timing.frames()
        for k in range(CHILL_FROST_SPIKES):
            base = ground[k * 2]
            if not on_layer(layer, base, center):
                continue
            h = CHILL_CRYSTAL_H[k % len(CHILL_CRYSTAL_H)]
            top: Vec3 = (base[0], base[1], h)
            line(cv, project(base), project(top), "iceB")
            sx, sy = project(top)
            cv.put(math.floor(sx), math.floor(sy), "iceW")
            if k == shine:
                draw_twinkle(cv, sx, sy, 1, "iceW")
        for i in range(CHILL_MOTES):
            p = (t + i / CHILL_MOTES) % 1.0
            a = 2.0 * math.pi * (i * 0.37 + p * CHILL_ORBIT_TURN)
            pos: Vec3 = (
                CHILL_ORBIT_R * math.cos(a),
                CHILL_ORBIT_R * math.sin(a),
                CHILL_RISE_START + CHILL_RISE * p,
            )
            if not on_layer(layer, pos, center):
                continue
            sx, sy = project(pos)
            x, y = math.floor(sx), math.floor(sy)
            if dither(x, y, p * p):
                continue
            if i % 3 == 0 and 0.3 < p < 0.6:
                draw_twinkle(cv, x, y, 1, "iceW")
            else:
                cv.put(x, y, "iceW" if i % 2 == 0 else "iceB")

    return [Custom(draw)]


@dataclass(frozen=True)
class Element:
    """属性の見た目。"""

    rainbow: tuple[Rgb, ...]  # 虹の7色(rb0〜rb6)の代わり
    glass: tuple[str, ...]  # 色ガラスの5色(GLASS の順)の代わり
    core: str  # 白い芯(bCore)の代わり
    particle: EffectFn
    reach: float = 1.0  # 範囲の広さの倍率
    # 属性だけの絵(名前, 関数, キャンバス, animations.json の名前)
    extras: tuple[tuple[str, EffectFn, CanvasSpec, str], ...] = ()


ELEMENTS: dict[str, Element] = {
    "fire": Element(
        ((255, 70, 40), (255, 120, 40), (255, 170, 50), (255, 215, 80),
         (255, 240, 140), (255, 150, 60), (230, 60, 40)),
        ("#e8402c", "#ffd45a", "#f5a23a", "#c42a2a", "#ff7a3a"),
        "rgba(255,245,215,0.9)",
        fire_particle,
        FIRE_REACH,
    ),  # fmt: skip
    "ice": Element(
        ((170, 235, 255), (120, 205, 255), (90, 165, 250), (200, 245, 255),
         (140, 220, 255), (100, 185, 245), (225, 250, 255)),
        ("#e8fbff", "#bfefff", "#4a9ae8", "#7fd0ff", "#9fe4f5"),
        "rgba(240,252,255,0.9)",
        ice_particle,
        extras=(
            ("chill_back", partial(chill, layer=BACK), CHILL_CANVAS, "chill"),
            ("chill_front", partial(chill, layer=FRONT), CHILL_CANVAS, "chill"),
        ),
    ),  # fmt: skip
    "wind": Element(
        ((120, 255, 190), (80, 230, 160), (170, 255, 215), (60, 205, 170),
         (140, 245, 205), (205, 255, 235), (90, 220, 190)),
        ("#8ff0c0", "#d8fbe8", "#2f9f80", "#6fe0a0", "#3fbf8a"),
        "rgba(235,255,245,0.9)",
        wind_particle,
        extras=(("hit", wind_hit, WIND_HIT_CANVAS, "wind_hit"),),
    ),  # fmt: skip
    "light": Element(
        ((255, 250, 205), (255, 230, 120), (255, 242, 170), (255, 215, 95),
         (255, 255, 235), (255, 225, 145), (255, 246, 195)),
        ("#ffe890", "#fffbe8", "#f5c040", "#ffd85a", "#fff2b0"),
        "rgba(255,255,240,0.95)",
        light_particle,
    ),  # fmt: skip
    # 闇の色ガラスは、黒い鉛の線と見分けられる明るさにする(暗い色どうしは境目が消える)
    "dark": Element(
        ((125, 60, 185), (85, 35, 135), (165, 95, 225), (60, 25, 100),
         (115, 55, 175), (75, 30, 115), (145, 75, 205)),
        ("#7a2f9a", "#9a5fd8", "#4a2a78", "#6a3fa8", "#5a3088"),
        "rgba(215,175,255,0.9)",
        dark_particle,
    ),  # fmt: skip
}


def element_palette(el: Element) -> dict[str, str]:
    """属性の色に塗り替えたパレット(色キーは PALETTE と同じ)。"""
    palette = dict(PALETTE)
    for i, (r, g, b) in enumerate(el.rainbow):
        palette[f"rb{i}"] = f"rgba({r},{g},{b},{RAINBOW_ALPHA})"
        palette[f"rf{i}"] = f"rgba({r},{g},{b},{FAINT_ALPHA})"
    for key, color in zip(GLASS, el.glass):
        palette[key] = color
    palette["bCore"] = el.core
    return palette


def element_sheets(
    el: Element,
) -> tuple[dict[str, EffectFn], dict[str, CanvasSpec], dict[str, str]]:
    """属性の組の、書き出す絵(関数・キャンバス・animations.json の名前)。"""
    actions = {name: ACTIONS[name] for name in ELEMENT_TARGETS}
    canvases = {name: CANVASES[name] for name in ELEMENT_TARGETS}
    timings = {name: TIMING_KEYS.get(name, name) for name in ELEMENT_TARGETS}
    # 範囲の広さ(倍率 1 なら元と同じ絵になる)
    r = el.reach
    actions["boss_light_slash"] = partial(boss_light_slash, reach=r)
    for layer in (BACK, FRONT):
        actions[f"boss_charge_slash_{layer}"] = partial(
            boss_charge_slash, layer=layer, reach=HEAVY_REACH * r
        )
        actions[f"boss_sweep_{layer}"] = partial(
            boss_sweep, layer=layer, reach=HEAVY_REACH * r
        )
    for name, base, scale, shards in (
        ("magic_bolt_impact", BURST_CANVAS, 1.0, IMPACT_SHARDS),
        (
            "magic_bolt_amp_impact",
            BURST_AMP_CANVAS,
            IMPACT_AMP_SCALE,
            IMPACT_AMP_SHARDS,
        ),
    ):
        size = math.ceil(base.width * r / CANVAS_STEP) * CANVAS_STEP
        canvas = CanvasSpec(size, size, (0, 0), 1, centered=True)
        actions[name] = partial(
            magic_bolt_impact, canvas=canvas, scale=scale * r, shards=shards
        )
        canvases[name] = canvas
    extras = (("particle", el.particle, PARTICLE_CANVAS, "particle"),) + el.extras
    for name, fn, canvas, key in extras:
        actions[name], canvases[name], timings[name] = fn, canvas, key
    return actions, canvases, timings
