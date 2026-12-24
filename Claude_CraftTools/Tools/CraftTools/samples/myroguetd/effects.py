"""実例: MyRogueTD の戦闘のエフェクト(攻撃の弾・当たったときの光・範囲・浮かぶ演出・頭上の印).

出典: MyRogueTD の Tools/SpriteGen/effect_data.py(2026-11-18 移植。値は元のまま)。
1 つのエフェクトは、同じ大きさの正方形のコマを横に並べた 1 枚の PNG になる。描画部品は sprite_api の fx。
弾は右向きに描く(Unity で進む向きに回す)。範囲のエフェクトは、コマいっぱいが範囲の直径になるように描く
(Unity で範囲に合わせて拡大する)。
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from sprite_api import WHITE, Color, Frame, fx, mix, with_alpha

SMALL = 32  # 弾・当たったときの光・回復などのコマの一辺(px)
LARGE = 64  # 範囲のエフェクトのコマの一辺(px)
ICON = 16  # 頭上の印のコマの一辺(px)
OUTLINE: Color = (36, 30, 44)


@dataclass(frozen=True)
class EffectDesign:
    key: str  # ファイル名。Unity の割り当ての表(EffectAssigner)はこの名前で引く
    name: str
    size: int  # コマの一辺(px)
    fps: int
    loop: bool
    rotate: bool  # 進む向き(弾)・攻撃した向き(槍の突きなど)に回して出すか。右向きに描く
    display_size: float  # Unity で出す大きさ(マス)。範囲のエフェクトは、出すときに範囲に合わせて変える
    draw: Callable[[], list[Frame]]


def plus(img: Frame, cx: float, cy: float, r: int, thick: int, color: Color, alpha: float = 1.0) -> None:
    fx.plus(img, cx, cy, r, thick, color, OUTLINE, alpha)


# ---------------------------------------------------------------------------
# 弾(右向き。2 コマでちらつかせる)
# ---------------------------------------------------------------------------
def arrow_frames() -> list[Frame]:
    frames = []
    for glint in (False, True):
        img = fx.blank(SMALL)
        fx.line(img, (5, 16), (24, 16), 2, (140, 96, 56))
        fx.polygon(img, [(23, 12), (30, 16), (23, 20)], (214, 218, 226))
        fx.polygon(img, [(4, 12), (9, 16), (4, 20), (7, 16)], (220, 70, 70))
        if glint:
            img.putpixel((27, 15), with_alpha(WHITE, 1))
        frames.append(img)
    return frames


def orb_frames(color: Color, core: Color) -> list[Frame]:
    frames = []
    for pulse in (0, 1):
        img = fx.blank(SMALL)
        fx.disc(img, 16, 16, 9 + pulse, color, 0.35)
        fx.disc(img, 16, 16, 6, color)
        fx.disc(img, 15, 15, 3, core)
        fx.sparkle(img, 9 - pulse, 10, 2, core, 0.9)
        frames.append(img)
    return frames


def bomb_frames() -> list[Frame]:
    frames = []
    for spark in ((255, 214, 90), (255, 140, 60)):
        img = fx.blank(SMALL)
        fx.disc(img, 15, 17, 7, OUTLINE)
        fx.disc(img, 15, 17, 6, (70, 66, 80))
        fx.disc(img, 13, 15, 2, (130, 126, 140))
        fx.line(img, (19, 11), (22, 8), 2, (150, 110, 70))
        fx.sparkle(img, 23, 7, 2, spark)
        frames.append(img)
    return frames


def glob_frames(color: Color) -> list[Frame]:
    frames = []
    for squash in (0, 1):
        img = fx.blank(SMALL)
        light = mix(color, WHITE, 0.5)
        dark = mix(color, OUTLINE, 0.4)
        fx.ellipse(img, 12, 16, 4, 3 - squash, color, 0.6)  # 尾
        fx.ellipse(img, 18, 16, 6 + squash, 6 - squash, dark)
        fx.ellipse(img, 18, 16, 5 + squash, 5 - squash, color)
        fx.disc(img, 20, 14, 2, light)
        frames.append(img)
    return frames


def bullet_frames() -> list[Frame]:
    frames = []
    for glow in (0.5, 0.8):
        img = fx.blank(SMALL)
        fx.ellipse(img, 16, 16, 9, 3, (255, 210, 80), glow)
        fx.ellipse(img, 18, 16, 5, 1.5, (255, 250, 220))
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 当たったときの光(1 回だけ再生)
# ---------------------------------------------------------------------------
IMPACT_FRAMES = 5


def slash_frames(color: Color, edge: Color, cross: bool, radius: float, width: int = 4) -> list[Frame]:
    """斜めに走る三日月形の斬撃(左下から右上へ)。cross なら、逆向き(左上から右下へ)の1本を重ねて X 字にする."""
    frames = []
    # 弧の中心をコマの右下(交差させる方は左下)に置くと、弧がコマの真ん中あたりを斜めに横切る
    offset = radius * 0.5
    for t in fx.progress(IMPACT_FRAMES):
        img = fx.blank(SMALL)
        alpha = 1.0 - t * 0.8
        w = max(1, round(width * (1 - t)))
        r = radius + t * 2
        fx.arc(img, 16 + offset, 16 + offset, r, 175, 275, w + 1, edge, alpha)
        fx.arc(img, 16 + offset, 16 + offset, r, 185, 265, w, color, alpha)
        if cross:
            fx.arc(img, 16 - offset, 16 + offset, r, 265, 365, w + 1, edge, alpha)
            fx.arc(img, 16 - offset, 16 + offset, r, 275, 355, w, color, alpha)
        if t < 0.5:
            fx.sparkle(img, 16, 16, 3, WHITE, 1 - t)
        frames.append(img)
    return frames


def pierce_frames() -> list[Frame]:
    frames = []
    for t in fx.progress(IMPACT_FRAMES):
        img = fx.blank(SMALL)
        alpha = 1.0 - t * 0.8
        fx.line(img, (4 + t * 6, 16), (28, 16), max(1, round(3 * (1 - t))), (150, 200, 255), alpha)
        fx.burst(img, 22, 16, 3 + t * 3, 6 + t * 5, 6, 1, WHITE, alpha)
        frames.append(img)
    return frames


def star_burst_frames(color: Color, count: int, reach: float) -> list[Frame]:
    frames = []
    for t in fx.progress(IMPACT_FRAMES):
        img = fx.blank(SMALL)
        alpha = 1.0 - t * 0.85
        fx.disc(img, 16, 16, 5 * (1 - t), WHITE, alpha)
        fx.burst(img, 16, 16, 3 + t * 5, 6 + t * reach, count, 2 if t < 0.5 else 1, color, alpha, math.pi / count)
        frames.append(img)
    return frames


def ring_burst_frames(color: Color, core: Color) -> list[Frame]:
    frames = []
    for t in fx.progress(IMPACT_FRAMES):
        img = fx.blank(SMALL)
        alpha = 1.0 - t * 0.85
        fx.disc(img, 16, 16, 6 * (1 - t), core, alpha)
        fx.ring(img, 16, 16, 4 + t * 10, 2, color, alpha)
        for i in range(4):
            angle = i * math.tau / 4 + t
            fx.sparkle(img, 16 + math.cos(angle) * (6 + t * 8), 16 + math.sin(angle) * (6 + t * 8), 1.5, core, alpha)
        frames.append(img)
    return frames


def blast_frames(size: int, scale: float) -> list[Frame]:
    """爆発(白 → 黄 → 橙の火の玉と、灰色の煙)."""
    frames = []
    c = size / 2
    count = IMPACT_FRAMES + 1
    for t in fx.progress(count):
        img = fx.blank(size)
        r = (6 + t * 8) * scale
        if t > 0.4:
            for i in range(5):
                angle = i * math.tau / 5
                fx.disc(img, c + math.cos(angle) * r * 0.7, c + math.sin(angle) * r * 0.7, r * 0.45, (110, 104, 112), (1 - t) * 0.8)
        # 後半で消えきる(最後のコマに火の玉を残さない)
        alpha = 1.0 - max(0.0, t - 0.4) / 0.6
        fx.disc(img, c, c, r, (240, 110, 40), alpha)
        fx.disc(img, c, c, r * 0.7, (255, 200, 70), alpha)
        fx.disc(img, c, c, r * 0.4 * (1 - t), WHITE, alpha)
        frames.append(img)
    return frames


def splash_frames(color: Color) -> list[Frame]:
    """液体の飛び散り(毒・粘液)."""
    frames = []
    for t in fx.progress(IMPACT_FRAMES):
        img = fx.blank(SMALL)
        alpha = 1.0 - t * 0.8
        fx.disc(img, 16, 16, 5 * (1 - t) + 1, color, alpha)
        for i in range(6):
            angle = i * math.tau / 6 + 0.3
            d = 4 + t * 10
            fx.disc(img, 16 + math.cos(angle) * d, 16 + math.sin(angle) * d + t * 3, 2 - t, color, alpha)
        frames.append(img)
    return frames


def heal_frames() -> list[Frame]:
    """回復: 緑の光が立ちのぼり、「+」が浮かぶ."""
    frames = []
    green = (110, 230, 120)
    for t in fx.progress(6):
        img = fx.blank(SMALL)
        alpha = 1.0 - max(0.0, t - 0.5) * 2
        fx.ellipse(img, 16, 24, 10 * (1 - t * 0.3), 3, green, alpha * 0.5)
        for i, x in enumerate((9, 16, 23)):
            fx.sparkle(img, x, 24 - t * 14 - i % 2 * 4, 1.5, green, alpha)
        plus(img, 16, 14 - t * 6, 4, 3, green, alpha)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 範囲のエフェクト(コマいっぱいが範囲の直径)
# ---------------------------------------------------------------------------
AREA_FRAMES = 6


def area_ring_frames(color: Color, core: Color, stars: bool) -> list[Frame]:
    """中心から範囲の端まで広がる輪."""
    frames = []
    c = LARGE / 2
    edge = LARGE / 2 - 2
    for t in fx.progress(AREA_FRAMES):
        img = fx.blank(LARGE)
        alpha = 1.0 - t * 0.75
        r = 6 + (edge - 6) * t
        fx.disc(img, c, c, r, color, alpha * 0.25)
        fx.ring(img, c, c, r, 3 if t < 0.6 else 2, color, alpha)
        fx.ring(img, c, c, max(1, r - 3), 1, core, alpha)
        if stars:
            for i in range(5):
                angle = i * math.tau / 5 + t * 2
                fx.sparkle(img, c + math.cos(angle) * r * 0.6, c + math.sin(angle) * r * 0.6, 2, (255, 230, 90), alpha)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 浮かぶ演出(継続回復・コスト回復)
# ---------------------------------------------------------------------------
def float_frames(draw_icon: Callable[[Frame, float, float, float], None]) -> list[Frame]:
    frames = []
    for t in fx.progress(6):
        img = fx.blank(SMALL)
        alpha = 1.0 - max(0.0, t - 0.4) * 1.6
        draw_icon(img, 16, 20 - t * 10, alpha)
        frames.append(img)
    return frames


def draw_regen(img: Frame, x: float, y: float, alpha: float) -> None:
    plus(img, x, y, 3, 2, (110, 230, 120), alpha)


def draw_coin(img: Frame, x: float, y: float, alpha: float) -> None:
    fx.disc(img, x, y, 6, OUTLINE, alpha)
    fx.disc(img, x, y, 5, (240, 196, 70), alpha)
    fx.disc(img, x - 1, y - 1, 2, (255, 236, 150), alpha)
    plus(img, x + 8, y - 6, 3, 2, (255, 236, 150), alpha)


# ---------------------------------------------------------------------------
# 頭上の印(1 コマ)
# ---------------------------------------------------------------------------
def arrow_icon(color: Color, up: bool) -> list[Frame]:
    """強化は上向き、弱体は下向きの矢印(上向きを描いて、下向きは上下を反転する)."""
    img = fx.blank(ICON)
    fx.polygon(img, [(8, 1), (15, 8), (1, 8)], OUTLINE)
    fx.rect(img, 5, 7, 10, 15, OUTLINE)
    fx.polygon(img, [(8, 3), (13, 7), (3, 7)], color)
    fx.rect(img, 6, 7, 9, 14, color)
    return [img if up else fx.flip_vertical(img)]


def drop_icon() -> list[Frame]:
    img = fx.blank(ICON)
    fx.polygon(img, [(8, 1), (13, 9), (3, 9)], OUTLINE)
    fx.disc(img, 8, 10, 5, OUTLINE)
    fx.polygon(img, [(8, 3), (11, 9), (5, 9)], (110, 180, 255))
    fx.disc(img, 8, 10, 4, (110, 180, 255))
    fx.disc(img, 6, 9, 1, WHITE)
    return [img]


def star_icon() -> list[Frame]:
    img = fx.blank(ICON)
    for cx, cy, r in ((5, 6, 4), (11, 10, 3)):
        points = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.tau / 10
            radius = r if i % 2 == 0 else r * 0.45
            points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
        fx.polygon(img, points, (255, 222, 80))
    return [img]


# ---------------------------------------------------------------------------
# 表
# ---------------------------------------------------------------------------
PROJECTILE_FPS = 12
IMPACT_FPS = 16
AREA_FPS = 14
FLOAT_FPS = 10
ICON_FPS = 1
PROJECTILE_SIZE = 0.6
IMPACT_SIZE = 0.9
ICON_SIZE = 0.35
AREA_SIZE = 2.0

EFFECTS: list[EffectDesign] = [
    # 弾
    EffectDesign("arrow", "矢", SMALL, PROJECTILE_FPS, True, True, PROJECTILE_SIZE, arrow_frames),
    EffectDesign("magic_orb", "術の光の玉", SMALL, PROJECTILE_FPS, True, True, PROJECTILE_SIZE, lambda: orb_frames((176, 110, 255), (240, 220, 255))),
    EffectDesign("bomb_shell", "爆の砲弾", SMALL, PROJECTILE_FPS, True, False, PROJECTILE_SIZE, bomb_frames),
    EffectDesign("poison_glob", "毒の玉", SMALL, PROJECTILE_FPS, True, True, PROJECTILE_SIZE, lambda: glob_frames((120, 220, 80))),
    EffectDesign("slime_goo", "スライムの粘液", SMALL, PROJECTILE_FPS, True, True, PROJECTILE_SIZE, lambda: glob_frames((90, 170, 240))),
    EffectDesign("drone_bullet", "ドローンの弾", SMALL, PROJECTILE_FPS, True, True, PROJECTILE_SIZE, bullet_frames),
    EffectDesign("boss_orb", "魔王の魔弾", SMALL, PROJECTILE_FPS, True, True, PROJECTILE_SIZE * 1.3, lambda: orb_frames((230, 90, 230), (255, 220, 255))),
    # 当たったときの光(味方)
    EffectDesign("slash_hit", "剣の斬撃", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE, lambda: slash_frames(WHITE, (150, 200, 255), False, 11)),
    EffectDesign("cleave_hit", "斧の重い斬撃", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE * 1.15, lambda: slash_frames((255, 230, 180), (240, 130, 50), True, 12, 5)),
    # 突きは右向きに描いてあるので、突いた向きに回して出す(上下から突いたときに縦になるように)
    EffectDesign("pierce_hit", "槍の突き", SMALL, IMPACT_FPS, False, True, IMPACT_SIZE, pierce_frames),
    EffectDesign("bash_hit", "盾の打撃", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE, lambda: star_burst_frames((255, 220, 90), 8, 6)),
    EffectDesign("flag_hit", "旗の打撃", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE * 0.8, lambda: star_burst_frames((255, 240, 150), 6, 4)),
    EffectDesign("shadow_hit", "影の斬撃", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE, lambda: slash_frames((200, 150, 255), (90, 50, 140), True, 10)),
    EffectDesign("arrow_hit", "矢の命中", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE * 0.8, lambda: star_burst_frames((230, 220, 200), 5, 4)),
    EffectDesign("magic_hit", "術の命中", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE, lambda: ring_burst_frames((176, 110, 255), (240, 220, 255))),
    EffectDesign("bomb_hit", "砲弾の爆発", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE * 1.1, lambda: blast_frames(SMALL, 1.0)),
    EffectDesign("poison_hit", "毒の飛沫", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE, lambda: splash_frames((120, 220, 80))),
    EffectDesign("heal_hit", "回復", SMALL, FLOAT_FPS, False, False, IMPACT_SIZE, heal_frames),
    # 当たったときの光(敵)
    EffectDesign("enemy_hit", "敵の打撃", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE, lambda: star_burst_frames((255, 110, 80), 7, 5)),
    EffectDesign("goo_hit", "粘液の命中", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE, lambda: splash_frames((90, 170, 240))),
    EffectDesign("bullet_hit", "弾の命中", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE * 0.8, lambda: star_burst_frames((255, 220, 90), 6, 4)),
    EffectDesign("boss_hit", "魔弾の命中", SMALL, IMPACT_FPS, False, False, IMPACT_SIZE * 1.2, lambda: ring_burst_frames((230, 90, 230), (255, 220, 255))),
    # 範囲(コマいっぱいが範囲の直径)
    EffectDesign("splash_fire", "爆の範囲攻撃", LARGE, AREA_FPS, False, False, AREA_SIZE, lambda: area_ring_frames((255, 140, 60), (255, 230, 150), False)),
    EffectDesign("splash_poison", "毒の範囲攻撃", LARGE, AREA_FPS, False, False, AREA_SIZE, lambda: area_ring_frames((120, 220, 80), (220, 255, 190), False)),
    EffectDesign("explosion", "爆の追加の爆発", LARGE, AREA_FPS, False, False, AREA_SIZE, lambda: blast_frames(LARGE, 1.9)),
    EffectDesign("stun_burst", "影の足止め", LARGE, AREA_FPS, False, False, AREA_SIZE, lambda: area_ring_frames((255, 220, 90), WHITE, True)),
    EffectDesign("shadow_burst", "影の衝撃波", LARGE, AREA_FPS, False, False, AREA_SIZE, lambda: area_ring_frames((150, 90, 220), (230, 200, 255), False)),
    # 浮かぶ演出
    EffectDesign("big_heal", "全体回復", SMALL, FLOAT_FPS, False, False, 1.1, heal_frames),
    EffectDesign("regen", "継続回復", SMALL, FLOAT_FPS, False, False, 0.6, lambda: float_frames(draw_regen)),
    EffectDesign("cost_up", "コスト回復", SMALL, FLOAT_FPS, False, False, 0.8, lambda: float_frames(draw_coin)),
    # 頭上の印
    EffectDesign("icon_buff", "強化", ICON, ICON_FPS, False, False, ICON_SIZE, lambda: arrow_icon((255, 150, 60), True)),
    EffectDesign("icon_debuff", "弱体", ICON, ICON_FPS, False, False, ICON_SIZE, lambda: arrow_icon((190, 110, 255), False)),
    EffectDesign("icon_slow", "減速", ICON, ICON_FPS, False, False, ICON_SIZE, drop_icon),
    EffectDesign("icon_stun", "行動不能", ICON, ICON_FPS, False, False, ICON_SIZE, star_icon),
]
