"""実例: MyRogueTD(横向きのタワーディフェンス)のドット絵一式。キャラ 12 人・敵 7 体・エフェクト 34 種・背景 4 枚.

出典: MyRogueTD の Tools/SpriteGen(2026-11-18 移植)。
書き出す PNG は元の sprite_gen.py と画素まで同じ(--out / --enemy-out / --effect-out / --background-out の出力と一致を確認)。
一覧は元の animations.json などではなく、共通の sprites.json(配列)に書く。

書き方の手本:
    look.py         キャラ・敵が共有する見た目(コマの大きさ・輪郭・影の規則・エフェクトの色・アニメの型)
    humanoid.py     人型の型(骨格 + 髪・服・頭の装備・持ち物の差し替え)と、その描き方
    jobs.py         12 ジョブのデータ(人型の型に入れる形・色・攻撃のアニメ)
    enemies.py      敵(部位リグ。形のばらばらなものはこちら)
    effects.py      エフェクト(RGBA で直接描く)
    backgrounds.py  つながる背景
"""

from __future__ import annotations

from dataclasses import replace
from functools import cache

import backgrounds
import effects
from enemies import ENEMIES, EnemyDesign
from humanoid import CharacterDesign, render_frame
from jobs import DESIGNS, animations
from look import CELL_SIZE, NO_HIT_FRAME, OUTLINE, RIG_STYLE, Animation
from sprite_api import RigPose, Sheet, render_rig


# 検査を緩めるシート(2026-11-18 に移植元の絵を検査して見つかったもの。絵は元のまま残し、理由を付けて許可する)。
# 新しく描く絵では、まず絵を直すことを考える(帽子の先や大剣がコマの上端で輪郭線ごと切れている)
DEPLOY_EDGE = "登場は上から降りてくるので、最初のコマはコマの上端からはみ出す(移植元のまま)"
ORIGINAL_EDGE = "移植元のまま: 頭の装備・持ち物・光がコマの端に届き、そこだけ輪郭線が無い(MyRogueTD で使っていた絵)"
EDGE_ACCEPTED: dict[str, str] = {
    **{f"characters/{key}_deploy": DEPLOY_EDGE for key in ("axe", "bomb", "bow", "flag", "heal", "magic", "poison", "shadow", "shield", "song", "spear", "sword")},
    **{
        f"characters/{name}": ORIGINAL_EDGE
        for name in (
            "axe_attack", "bomb_attack", "bow_attack", "flag_attack", "flag_idle", "flag_retreat",
            "magic_attack", "magic_idle", "magic_retreat", "poison_attack", "song_attack", "spear_attack", "sword_attack",
        )
    },
    **{f"enemies/Boss_{anim}": "移植元のまま: 魔王はコマいっぱいに大きく描く(角と大剣が上端に届く)" for anim in ("idle", "walk", "attack")},
    "enemies/Ogre_walk": ORIGINAL_EDGE,
    "enemies/Ogre_attack": ORIGINAL_EDGE,
    **{f"enemies/{key}_{anim}": ORIGINAL_EDGE for key in ("Grizzly", "Wolf") for anim in ("idle", "walk", "attack", "death")},
    "enemies/Drone_attack": ORIGINAL_EDGE,
    "enemies/Slime_attack": ORIGINAL_EDGE,
    **{f"effects/{key}": ORIGINAL_EDGE for key in ("pierce_hit", "goo_hit", "poison_hit")},
}
EMPTY_ACCEPTED: dict[str, str] = {
    f"effects/{key}": "最後のコマで消えきる(移植元のまま)" for key in ("big_heal", "bomb_hit", "explosion", "heal_hit")
}


def hit_frame(animation: Animation) -> int:
    return NO_HIT_FRAME if animation.hit_frame is None else animation.hit_frame


def character_sheet(design: CharacterDesign, animation: Animation) -> Sheet:
    return Sheet(
        name=f"characters/{design.key}_{animation.name}",
        frame_size=CELL_SIZE,
        frame_count=len(animation.frames),
        draw=lambda _row, index: render_frame(design, animation.frames[index]),
        fps=animation.fps,
        loop=animation.loop,
        group=design.key,
        meta={"job": design.job, "hitFrame": hit_frame(animation)},
        outline=OUTLINE,
    )


def enemy_sheet(design: EnemyDesign, animation: Animation[RigPose]) -> Sheet:
    return Sheet(
        name=f"enemies/{design.key}_{animation.name}",
        frame_size=CELL_SIZE,
        frame_count=len(animation.frames),
        draw=lambda _row, index: render_rig(design.rig, animation.frames[index], RIG_STYLE),
        fps=animation.fps,
        loop=animation.loop,
        group=design.key,
        meta={"hitFrame": hit_frame(animation), "scale": design.scale},
        outline=OUTLINE,
    )


def effect_sheet(design: effects.EffectDesign) -> Sheet:
    # エフェクトはコマをまとめて描く関数なので、1回だけ描いて使い回す
    frames = cache(design.draw)
    return Sheet(
        name=f"effects/{design.key}",
        frame_size=(design.size, design.size),
        frame_count=len(frames()),
        draw=lambda _row, index: frames()[index],
        fps=design.fps,
        loop=design.loop,
        group="effects",
        meta={"rotate": design.rotate, "displaySize": design.display_size},
        outline=effects.OUTLINE,
    )


def background_sheet(theme: backgrounds.BackgroundTheme) -> Sheet:
    return Sheet(
        name=f"backgrounds/{theme.key}",
        frame_size=(backgrounds.TILE_PX, backgrounds.TILE_PX),
        frame_count=1,
        draw=lambda _row, _index: backgrounds.render(theme),
        group="backgrounds",
        tile=True,
        meta={"pixelsPerUnit": backgrounds.PIXELS_PER_UNIT},
    )


def with_accepted(sheets: list[Sheet]) -> list[Sheet]:
    """許可の表を各シートに当てる。表の名前が定義に無ければ止める(打ち間違いで許可が効かないままにしない)."""
    names = {sheet.name for sheet in sheets}
    unknown = (set(EDGE_ACCEPTED) | set(EMPTY_ACCEPTED)) - names
    if unknown:
        raise ValueError(f"許可の表に定義に無いシートがある: {sorted(unknown)}")
    return [
        replace(sheet, allow_edge=EDGE_ACCEPTED.get(sheet.name, ""), allow_empty_frames=EMPTY_ACCEPTED.get(sheet.name, ""))
        for sheet in sheets
    ]


SHEETS: list[Sheet] = with_accepted(
    [
        *(character_sheet(design, animation) for design in DESIGNS for animation in animations(design)),
        *(enemy_sheet(design, animation) for design in ENEMIES for animation in design.animations()),
        *(effect_sheet(design) for design in effects.EFFECTS),
        *(background_sheet(theme) for theme in backgrounds.THEMES),
    ]
)
