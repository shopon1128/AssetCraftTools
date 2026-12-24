"""呪い: 魔剣の少女(近接・採用)。小さなちびが、背丈ほどの黒い長剣を床に突き立てて握る.

採用の3体(狐火・紫の靄・桜の花びら)にそろえ、刃に赤い気をまとわせ、鍔の目玉を動かす。
役・見出し・説明は sprite_defs.py のパーティの表に書く(ページに出す文と二重に持たない)。
"""

from __future__ import annotations

import math
from dataclasses import replace

import hd_gear as g
import hd_parts as hp
from hd_body import Body, Character, Figure, IdleStyle, Pose
from sprite_api import Ball, Drawable, SpherePatch, SphereStamp, add, normalize, tuck

SMALL = Figure(head_z=29.0, head_r=11.5, shoulder_x=5.0, shoulder_z=18.0, hip_x=2.6, hip_z=9.0, scale=0.9, head_turn=40.0)
CURSED_COLORS = {
    **hp.BASE_COLORS,
    "S": "#fbe6e0", "s": "#dcb4ac",
    "D": "#f0eef6", "d": "#b4b0c6",  # 髪(白)
    "E": "#e8384a",  # 瞳(赤)
    "M": "#f49aa8", "m": "#a8485a",
    "A": "#7a2a40", "a": "#4e1828",  # ワンピース(暗い赤)
    "W": "#f6f2ee", "w": "#c8beb8",  # 襟・靴下
    "B": "#2e2836",  # 靴
    "N": "#5a5470", "n": "#34304a",  # 魔剣(黒鉄。床より明るく)
    "R": "#ff4a5e", "r": "#b02a3c",  # 刃の縁の光・目玉の瞳
    "J": "#f4d860", "j": "#b8962c",  # 目玉の白目(黄。白だと少女の白い髪に溶けて見えなかった)
    "L": "rgba(255,50,80,0.18)", "l": "rgba(255,120,140,0.34)",  # 魔剣の気(濃いと黒い刃が赤く見える)
}
CURSED_DRESS = [(19.5, 4.6, 3.6), (14.0, 5.0, 3.8), (9.5, 7.6, 5.8), (4.0, 9.0, 6.8)]
CURSED_BLADE = 19.0  # 刃の長さ。手の高さから床に届き、先が少し床に刺さる
EYE_RADIUS = 3.2  # 鍔の目玉(小さいと瞳が1画素の点になって目に見えない)
EYE_BIAS = 0.6  # 柄を握る手(0.5)より手前に描く(手に隠れると目玉が見えない)
EYE_LOOK_DEG = 35.0  # 目玉が左右を見る角度
EYE_OPEN_MIN = 0.5  # Pose.item_open がこれより小さいと、目玉のまぶたが閉じている


def build_cursed(body: Body) -> list[Drawable]:
    dress = hp.garment(body, CURSED_DRESS, "A", "a", sway_gain=0.4, hem=hp.ragged(1.2, 9))
    right, left = hp.arms(body, "A", "a", "S", "s", radii=(1.7, 1.5, 1.4), hand_radius=1.6)
    face = hp.Face(eye="round", iris="E", mouth=("m",))
    return [
        hp.shadow(body, 10.0, 2.2),
        *tuck(hp.legs(body, "W", "w", "B", radius=1.3, boot_radius=1.8), dress),
        dress,
        hp.neck_ring(body, 20.5, 18.5, 4.6, 3.8, "W", "w", hem=hp.scallop(0.8, 8)),
        *right,
        *g.straight_sword(body, CURSED_BLADE, "n", "N", "n", "N", grip_len=4.0, guard_half=4.5, width=2.6, blade_light="R", pommel="R"),
        *g.blade_glow(body, CURSED_BLADE, ["L", "l"], [3.4, 1.8], count=4),
        sword_eye(body),
        *left,
        hp.back_hair(body, 20.0, 6.8, "D", "d", gain=0.6),
        hp.head(body, "D", "d", face, hp.BANGS_STRAIGHT),
        *hp.side_locks(body, "D", "d", drop=12.0, skip={"D", "d", "S", "s"}),
    ]


def sword_eye(body: Body) -> Drawable:
    """鍔の真ん中の目玉。左・正面・右と段で見回し(目玉らしく、なめらかに動かさない)、Pose.item_open が小さいとまぶたを閉じる.

    白目は正面側だけに貼る(後ろから見ると黒鉄の球)。瞳は縦長の赤。閉じた目は赤く光る一文字。
    """
    p = body.pose
    center = body.up_local(add(p.hand_r, p.item_r, g.GUARD_AT))
    if p.item_open < EYE_OPEN_MIN:
        return Ball(body.frame, center, body.r(EYE_RADIUS), "N", "n", stamps=[SphereStamp(0, -4, hp.rows_stamp(["RRR"]))], bias=EYE_BIAS)
    look = EYE_LOOK_DEG * round(math.sin(2 * math.pi * p.phase))
    white = SpherePatch(hp.ellipse(0, -4, 64, 46), "J", "j")
    iris = SphereStamp(look, -4, hp.rows_stamp(["r", "r"]))
    return Ball(body.frame, center, body.r(EYE_RADIUS), "N", "n", patches=[white], stamps=[iris], bias=EYE_BIAS)


def cursed_quirk(t: float, p: Pose) -> Pose:
    """剣に寄りかかって小さく揺れ、魔剣の気が脈打つ。ループの中ほどで目玉が一度まばたく(見回しは目玉の部品が phase で動かす)."""
    blink = -1.0 if 0.45 <= t < 0.55 else 0.0
    sway = 0.3 * math.sin(2 * math.pi * t)
    return replace(p, root=add(p.root, (sway, 0.0, 0.0)), item_open=p.item_open + blink, glow=p.glow * (0.7 + 0.3 * math.sin(4 * math.pi * t)))


CURSED = Character(
    key="CursedBladeGirl",
    palette=CURSED_COLORS,
    fig=SMALL,
    rest=Pose(
        hand_r=(12.5, 2.0, 21.0),  # 腕を横へ伸ばして柄を握り、剣を床に突き立てる(体に寄せると鍔の目玉が顔や横髪に重なる)
        item_r=normalize((0.08, 0.05, -1.0)),
        item_open=1.0,  # 鍔の目玉は開いている
        hand_l=(-6.0, 2.5, 11.0),
        ankle_r=(2.4, 0.4, 3.0),
        ankle_l=(-2.4, 0.2, 3.0),
    ),
    build=build_cursed,
    idle=IdleStyle(sink=0.6, squash=0.03, quirk=cursed_quirk),
)
