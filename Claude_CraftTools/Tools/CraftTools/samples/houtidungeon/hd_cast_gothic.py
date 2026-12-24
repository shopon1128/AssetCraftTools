"""ゴシック: 呪いの甲冑(タンク・採用)。暗い鎧に紫の光る差し色。3頭身(ちびより大人びた見え方).

暗い色は床(#2a2733 前後)に溶けるので、鎧は床より明るい紫灰にし、輪郭は光る小物で立たせる(落とし穴)。
役・見出し・説明は sprite_defs.py のパーティの表に書く(ページに出す文と二重に持たない)。
"""

from __future__ import annotations

import math
from dataclasses import replace

import hd_gear as g
import hd_parts as hp
from hd_body import TALL, Body, Character, IdleStyle, Pose
from sprite_api import Drawable, Glow, SphereStamp, add, normalize, tuck

ARMOR_COLORS = {
    **hp.BASE_COLORS,
    "G": "#6c6888", "g": "#45425e", "L": "#9c98bc",  # 黒鉄
    "V": "#120e1c",  # 覗き穴
    "E": "#d888ff", "e": "#8a50b8",  # 光る目(明・暗)
    "Y": "#a66ae0", "y": "#6e3ea8",  # 紫の縁取り・紋
    "R": "#5a3478", "r": "#3a2052",  # 裂けたマント
    "B": "#3a3046",  # 柄
    "W": "#c8cede", "w": "#7c84a0",  # 剣
    "P": "rgba(190,120,255,0.30)", "p": "rgba(230,190,255,0.5)",  # 靄
}
ARMOR_FIG = replace(TALL, scale=1.1, shoulder_x=7.0)
ARMOR_RINGS = [(29.0, 6.6, 5.0), (23.0, 7.6, 5.6), (16.0, 7.4, 5.6), (12.0, 8.2, 6.2)]
RUNE = [(-0.07, 0.32), (0.07, 0.32), (0.07, -0.05), (0.24, 0.1), (0.24, -0.08), (0.0, -0.3), (-0.24, -0.08), (-0.24, 0.1), (-0.07, -0.05)]


def build_armor(body: Body) -> list[Drawable]:
    lit_eye = "E" if body.pose.glow > 0.35 else "e"
    plate = hp.garment(body, ARMOR_RINGS, "G", "g", light="L", patches=lambda tz: [hp.band(tz(17.5), tz(16.0), "Y", "y"), hp.band(tz(29.0), tz(17.5), "Y", "y", az=(-4, 4))])
    faulds = hp.garment(body, [(13.0, 8.4, 6.4), (7.0, 9.4, 7.2)], "g", "g", hem=hp.ragged(1.4, 8))
    right, left = hp.arms(body, "G", "g", "g", None, radii=(2.4, 2.2, 2.3), hand_radius=2.2)
    eyes = [SphereStamp(18, -8, hp.eye_pick("glow", "", False, glow=lit_eye)), SphereStamp(-18, -8, hp.eye_pick("glow", "", False, glow=lit_eye))]
    helm = hp.helm(body, "G", "g", "V", eyes=eyes, extra=[hp.SpherePatch([(-6, 60), (6, 60), (6, -2), (-6, -2)], "g")])
    neck = body.up((0.0, 0.0, body.fig.shoulder_z + 2.5))
    pulse = body.pose.glow
    return [
        hp.shadow(body, 12.0, 2.6),
        *tuck(hp.legs(body, "g", None, "G", radius=2.1, boot_radius=2.6, boot_shade="g"), faulds),
        faulds,
        plate,
        hp.cape(body, 28.0, 5.0, 7.0, "R", "r", gain=1.0, hem=hp.ragged(2.4, 7)),
        *hp.pauldron(body, True, 4.2, "G", "g", "L", spike="g"),
        *hp.pauldron(body, False, 4.2, "G", "g", "L", spike="g"),
        Glow(neck, [body.r(5.5 + pulse), body.r(3.2)], ["P", "p"], bias=0.2),
        *right,
        *g.sword(body, 15.0, "B", "W", "w", "G", guard_half=3.0, width=1.5),
        *left,
        *g.shield(body, g.TOWER, 12.0, 20.0, "G", "g", "R", emblem=[(RUNE, "Y")], lift=1.0),
        helm,
        *hp.horns(body, "g", "g", spread=0.6, height=5.0, base_radius=1.6, curve=2.5, forward=0.5),
    ]


def armor_quirk(t: float, p: Pose) -> Pose:
    """兜が体から浮いて上下し、覗き穴の目が1回だけ暗くなる(瞬きの代わり)."""
    a = 2 * math.pi * t
    flicker = 0.2 if 0.7 <= t < 0.8 else 1.0
    return replace(p, head_off=add(p.head_off, (0.0, 0.0, 0.9 * math.sin(a + 1.0))), glow=p.glow * flicker)


ARMOR = Character(
    key="CursedArmor",
    palette=ARMOR_COLORS,
    fig=ARMOR_FIG,
    rest=Pose(
        hand_r=(9.0, 2.5, 15.0),
        hand_l=(-6.0, 7.0, 18.0),
        elbow_l=(-9.5, 3.0, 19.0),
        item_r=normalize((0.15, 0.45, -0.88)),
        item_l=normalize((-0.3, 1.0, 0.0)),
        ankle_r=(4.0, 0.8, 3.0),
        ankle_l=(-4.0, -0.4, 3.0),
        head_off=(0.0, 0.0, 2.0),  # 兜はいつも体から浮いている(すき間から靄)
    ),
    build=build_armor,
    idle=IdleStyle(sink=0.8, squash=0.03, quirk=armor_quirk, blink=False),
)
