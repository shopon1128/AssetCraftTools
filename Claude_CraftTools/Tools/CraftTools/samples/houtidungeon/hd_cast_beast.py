"""獣人: 狐の術師(遠距離・採用)。耳と尾で輪郭を崩し、暖かい色・2.5頭身.

役・見出し・説明は sprite_defs.py のパーティの表に書く(ページに出す文と二重に持たない)。
"""

from __future__ import annotations

import math
from dataclasses import replace

import hd_gear as g
import hd_parts as hp
from hd_body import CHIBI, Body, Character, IdleStyle, Pose
from sprite_api import Drawable, tuck

FOX_COLORS = {
    **hp.BASE_COLORS,
    "S": "#fae0cc", "s": "#dfb09a",
    "D": "#f2903c", "d": "#b85c20",  # 髪・耳・尾(橙)
    "T": "#fbf4ea", "t": "#d8ccbc",  # 尾の先・耳の内
    "k": "#4a2c2c",  # 耳の先
    "E": "#4cc4f2",  # 瞳(水色)
    "M": "#f49aa0", "m": "#a8485a",
    "A": "#6a4cb8", "a": "#463184",  # 羽織(紫)
    "H": "#f6f0e6", "h": "#d0c4b0",  # 白の着物
    "Y": "#f2c450", "y": "#b88a2a",
    "F": "#3a2e44",  # 足袋・下駄
    "L": "rgba(110,190,255,0.30)", "l": "rgba(190,236,255,0.55)",  # 狐火
}
FOX_RINGS = [(25.0, 5.0, 3.9), (19.0, 6.0, 4.6), (12.0, 7.6, 5.8), (5.0, 9.0, 7.0)]
FOX_TAIL = [(0.0, -4.0, 10.0), (2.5, -9.0, 9.5), (5.0, -12.5, 13.0), (5.5, -13.0, 18.5), (3.5, -11.0, 22.5)]
# 開眼(水色の丸い瞳)。2026-12-19 に糸目版と見比べて作者が開眼に決めた(糸目は Face(eye="smile", mouth=("m",)))
FOX_FACE = hp.Face(eye="round", iris="E", mouth=("m",))


def build_fox(body: Body) -> list[Drawable]:
    robe = hp.garment(
        body, FOX_RINGS, "A", "a", sway_gain=0.4,
        patches=lambda tz: [hp.band(tz(25.0), tz(5.0), "H", "h", az=(-14, 14)), hp.band(tz(16.0), tz(14.0), "Y", "y"), hp.band(tz(6.6), tz(5.0), "Y", "y")],
    )
    right, left = hp.arms(body, "A", "a", "S", "s", radii=(1.9, 2.4, 3.0))
    return [
        hp.shadow(body),
        *tuck(hp.legs(body, "H", "h", "F", radius=1.6), robe),
        robe,
        *hp.tail(body, FOX_TAIL, [2.4, 3.8, 4.4, 3.6, 1.6], "D", "d", swish=3.5, tip=("T", "t"), tip_from=-2),
        *right,
        *left,
        hp.back_hair(body, 16.0, 6.4, "D", "d", gain=0.6),
        hp.head(body, "D", "d", FOX_FACE, hp.BANGS_STRAIGHT),
        *hp.side_locks(body, "D", "d", drop=13.0, skip={"D", "d", "S", "s"}),
        *hp.beast_ears(body, "D", "d", "T", width=7.5, height=9.5, spread=0.55, tilt=1.6, tip="k"),
        *g.orbiting_flames(body, 3, 13.0, 20.0, ["L", "l"], [4.2, 2.6], "X"),
    ]


def fox_quirk(t: float, p: Pose) -> Pose:
    """左手で印を結んだまま、指先の位置を小さく回す."""
    a = 2 * math.pi * t
    hl = p.hand_l
    return replace(p, hand_l=(hl[0] + 0.4 * math.cos(a), hl[1], hl[2] + 0.5 * math.sin(a)))


FOX = Character(
    key="FoxMystic",
    palette=FOX_COLORS,
    fig=CHIBI,
    rest=Pose(
        hand_r=(7.8, 2.0, 13.5),
        hand_l=(-2.0, 7.0, 19.0),
        elbow_l=(-7.0, 3.0, 17.0),
    ),
    build=build_fox,
    idle=IdleStyle(sink=0.9, squash=0.04, quirk=fox_quirk),
)
