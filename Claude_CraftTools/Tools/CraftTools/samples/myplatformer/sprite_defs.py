"""実例: MyPlatformer(横スクロールのアクション)のプレイヤーのドット絵と、デザイン案 4 つの比較.

出典: MyPlatformer の Tools/SpriteGen(2026-11-18 移植)。
書き出す PNG は元の sprite_gen.py と画素まで同じ(--sprite-out のプレイヤーのアニメと、デザイン案ごとの等倍の比較
design_*_1x.png の一致を確認)。

書き方の手本:
    platformer.py  描き方(文字列の頭・胴 + 線の手足。色キーで描く)
    designs.py     デザイン案 4 つ(頭身が違う)と、採用案のアニメーション
"""

from __future__ import annotations

from designs import DESIGNS, PLAYER_ANIMATIONS, PLAYER_DESIGN, PREVIEW_POSES
from platformer import OUTLINE_KEY, Animation, Design, render_pose
from sprite_api import Sheet

PLAYER_PREFIX = "player_"
# 比較用のポーズは確認のための並び。再生しないので fps は付けない
DESIGN_PREVIEW_FPS = 0
# デザイン案の比較は、ゲームでは使わない。比較用ポーズのマフラー・腕は長く、コマの端で切れる(移植元のまま。
# 採用案のアニメでは、マフラーを「首から 4px まで」に直してある: designs.py の RUN_CONTACT)
DESIGN_EDGE = "デザイン案の比較(ゲームでは使わない): マフラーや手足がコマの端で切れる(移植元のまま)"
DESIGNS_CUT = ("B_chibi_hoodie", "C_ninja_scarf", "D_slim")


def player_sheet(animation: Animation) -> Sheet:
    return Sheet(
        name=f"sprites/{PLAYER_PREFIX}{animation.name}",
        frame_size=PLAYER_DESIGN.cell_size,
        frame_count=len(animation.frames),
        draw=lambda _row, index: render_pose(PLAYER_DESIGN, animation.frames[index]),
        fps=animation.fps,
        loop=animation.loop,
        group="player",
        # 壁ずり落ちでは手がコマの右端に付く(そこが壁の位置)。端にあるのは輪郭線だけなので、検査は緩めなくてよい
        outline=PLAYER_DESIGN.palette[OUTLINE_KEY],
    )


def design_sheet(design: Design) -> Sheet:
    """デザイン案を、同じポーズの並びで比べる(頭身の違いを見るため)."""
    return Sheet(
        name=f"designs/design_{design.key}_1x",
        frame_size=design.cell_size,
        frame_count=len(PREVIEW_POSES),
        draw=lambda _row, index: render_pose(design, PREVIEW_POSES[index]),
        fps=DESIGN_PREVIEW_FPS,
        group="designs",
        allow_edge=DESIGN_EDGE if design.key in DESIGNS_CUT else "",
        outline=design.palette[OUTLINE_KEY],
    )


SHEETS: list[Sheet] = [
    *(player_sheet(animation) for animation in PLAYER_ANIMATIONS),
    *(design_sheet(design) for design in DESIGNS),
]
