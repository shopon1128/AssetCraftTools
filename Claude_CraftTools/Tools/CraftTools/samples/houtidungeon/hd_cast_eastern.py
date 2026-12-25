"""和: 巫女(回復・採用)。白と緋の和の色、紙と布のなびき・2.5頭身.

役・見出し・説明は sprite_defs.py のパーティの表に書く(ページに出す文と二重に持たない)。
"""

from __future__ import annotations

import math
from dataclasses import replace

import hd_gear as g
import hd_parts as hp
from hd_body import CHIBI, Body, Character, IdleStyle, Pose, nudge
from sprite_api import Ball, Drawable, Vec3, add, normalize, tube, tuck

MIKO_COLORS = {
    **hp.BASE_COLORS,
    "S": "#fae2d0", "s": "#e0b4a0",
    "D": "#46446e", "d": "#2e2c50",  # 髪(藍がかった黒)
    "E": "#c04858",
    "M": "#f6a0b0", "m": "#b05068",
    "W": "#fbf8f2", "w": "#d6cec2",  # 白衣・紙
    "R": "#e03a3a", "r": "#a82428",  # 緋袴
    "F": "#c8a070", "f": "#8a6a44",  # 御幣の柄
    "Y": "#f2c450", "y": "#b88a2a",  # 鈴
    "P": "#ffc8dc", "p": "#ff92b8",  # 花びら
}
MIKO_TOP = [(25.0, 5.0, 3.8), (19.0, 5.8, 4.4), (14.5, 6.4, 4.8)]
HAKAMA_RED = [(15.0, 6.8, 5.2), (8.0, 8.6, 6.4), (1.5, 9.8, 7.4)]
FORWARD: Vec3 = (0.0, 1.0, 0.0)  # 体の正面の向き(ローカル)
FRONT_VIEW_MIN = 0.5  # 正面の向きの、手前への成分がこれより大きければ「前から見える」(SE 0.71・S 1.0・SW 0.71。真横は 0)


def build_miko(body: Body) -> list[Drawable]:
    top = hp.garment(body, MIKO_TOP, "W", "w", patches=lambda tz: [hp.band(tz(25.0), tz(19.0), "R", "r", az=(-7, 7))])
    hakama = hp.garment(body, HAKAMA_RED, "R", "r", grounded=True, sway_gain=0.5)
    hair = hp.back_hair(body, 26.0, 6.6, "D", "d", gain=0.7)
    if body.frame.dir(FORWARD)[1] > FRONT_VIEW_MIN:
        # 前から見ると、長い髪は袴の後ろに隠れる。奥行きは部品の中心どうしで比べ、髪は中心が高いぶん手前と判定されやすい。
        # 正面では袴とほぼ同じ値になり、呼吸のたびに順が入れ替わって、髪が袴の前に出たり消えたりしていた
        tuck([hair], hakama)
    right, left = hp.arms(body, "W", "w", "S", "s", radii=(1.9, 2.8, 3.8))
    face = hp.Face(eye="round", iris="E")
    stick, wand_top, d = g.staff(body, "F", "f", below=3.0, above=11.0)
    bells = [Ball(body.frame, body.up_local(add(body.pose.hand_l, off)), body.r(1.2), "Y", "y", bias=0.3) for off in ((0.0, 1.0, 2.6), (-1.2, 1.0, 1.6), (1.1, 1.2, 1.5))]
    return [
        hp.shadow(body),
        hakama,
        top,
        hair,
        tube(body.up((0.0, -6.8, 24.0)), body.up((0.0, -7.6, 20.5)), body.r(1.8), body.r(1.8), "W", "w", bias=0.5),
        *right,
        *stick,
        *g.streamers(body, add(wand_top, d, 0.5), "W", "w", length=7.0),
        *left,
        *bells,
        hp.head(body, "D", "d", face, hp.BANGS_STRAIGHT),
        *hp.side_locks(body, "D", "d", drop=15.0, skip={"D", "d", "S", "s"}),
        *g.rising_sparkles(body, 4, (0.0, 2.0, 44.0), 13.0, -40.0, "P", "p"),
    ]


def miko_quirk(t: float, p: Pose) -> Pose:
    """御幣をゆっくり左右に振る."""
    s = math.sin(2 * math.pi * t)
    return replace(p, item_r=nudge(p.item_r, (0.24 * s, 0.0, 0.0)))


MIKO = Character(
    key="Miko",
    palette=MIKO_COLORS,
    fig=CHIBI,
    rest=Pose(
        hand_r=(7.0, 4.5, 17.5),
        elbow_r=(9.0, 1.5, 17.0),
        hand_l=(-6.5, 5.0, 15.0),
        item_r=normalize((0.15, 0.25, 1.0)),
    ),
    build=build_miko,
    idle=IdleStyle(sink=0.9, squash=0.035, quirk=miko_quirk),
)
