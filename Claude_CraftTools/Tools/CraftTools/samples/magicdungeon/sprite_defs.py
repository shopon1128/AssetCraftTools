"""実例: MagicDungeon(2D 見下ろしローグライク)のドット絵の抜粋。誇張と緩急のあるキャラ3体・魔法のエフェクト・つながる壁.

出典: MagicDungeon2 の Claude_CraftTools/Tools/CraftData(2026-12-24 移植)。
書き出す PNG はゲームに入っている絵と画素まで同じ(抜粋した全部のシートで一致を確認)。
元の作品には、ほかに闇の魔術師・ボス3体(112×112)・拾う物・宝箱・タイトルの背景がある(この手本では外した)。

書き方の手本:
    md_body.py           動作の組み立て: 区間ごとのイージング(keyed)・振りの軌跡・残像・ばねの揺れもの・白い点滅・消え方
    md_player.py         プレイヤー(大きな頭をカメラへ振る・スカートの裾を床に着けたまま沈ませる・障壁・ステップの残像)
    md_skeleton.py       骸骨の剣士(武器の軌跡 smear と、骨が崩れて積もる crumble の例)
    md_wolf.py           四つ足(人型のポーズを使わない体の例。影の煙になって消える)
    md_fx.py             エフェクトの土台(属性の色・床/奥/手前の分け方・筆)
    md_fx_common.py      詠唱の光・当たり・予告の円
    md_fx_spells.py      魔法20種と、敵の魔法使いの弾
    md_tiles.py          周り8マスの床でつながる壁(256 通り)と、壁の外の岩盤
    md_animations.json   コマ数・fps・区切り(絵の定義を触らずに速さを直せるように分けてある)

絵の方針(雰囲気は「かわいい × 不気味」):
    8方向の見下ろしの疑似3D(手本 samples/gradient と同じ rig3d)。見下ろしの角度 20°・光は左上の手前から。
    人間大のキャラは 64×64 のコマで身長 約45px、足元は (32, 58)。Unity の Pixels Per Unit は 48(1マス = 48px)で、
    人間大のキャラがほぼ1マスに収まる。
    輪郭線は #1b1626 前後の黒紫。暗い床で埋もれないよう、キャラと魔法は明るい色にする。
    行 = 向き(東から時計回りに E, SE, S, SW, W, NW, N, NE)、列 = コマ。

動きの方針(md_body.py):
    溜め → 一気に振る → 行き過ぎて戻る、の緩急をつけ、跳ねるときは伸び・着地でつぶれる。
    振りには軌跡、ステップには残像、被弾の1コマ目は白く光る。髪・フード・マント・尾はばねで遅れてついてくる。
    死に方は種族ごと(光の粒になる・骨が崩れる・影がほどける)。

要る絵の一覧(役 → シートの名前 → 中身。コマ数・fps・区切りは md_animations.json):
    共通        Characters/<名前>/idle    呼吸(沈んでつぶれる)・種族の癖
                Characters/<名前>/walk    歩き(プレイヤーは跳ねる)
                Characters/<名前>/attack  溜め anticipate・振り strike・止め hold・戻り recover
                Characters/<名前>/cast    構えて溜める charge・放つ release・戻り recover
                                          (溜めの光は描かない。一覧の castPoints に Effects/Cast の属性のものを重ねる)
                Characters/<名前>/hit     白く光ってのけぞる
                Characters/<名前>/death   崩れ落ちる fall・種族ごとに消える fade
    プレイヤー  Characters/Player/guard   杖を掲げて障壁を張る(ループ)
                Characters/Player/step    縮む crouch・残像を残して跳ぶ dash・着地 land
    エフェクト  Effects/Cast/<charge|release>_<属性>   詠唱の点に重ねる溜めの光・放つ光
                Effects/Pickup/absorb_<属性>_<back|front>  魔法を拾ったキャラに重ねる
                Effects/Spells/<魔法>/<絵>               企画書の魔法20種類(md_fx_spells.py)
                                          キャラに付く物(身体強化・回復・ドレインの吸収・凍結)は末尾 _large のボス用もある(一覧の bodyScale)
                Effects/Hit/<thrust|slash|bite|slam_*|guard>  通常攻撃の当たり・防いだとき
                Effects/Telegraph/warn_circle             ボスの攻撃の予告
    魔法弾    Effects/Spells/MageBolt/shot・hit(敵の魔法使いの通常攻撃。紫の小さな玉。shot は 8方向 × 4、12fps ループ / hit は 32×32 × 5、16fps)
    タイル      Tiles/Wall    周り8マスの床でつながる壁(48×48 × 256通り。番号の決め方は md_tiles.py)
                Tiles/Bedrock 壁の外を埋める岩盤(48×48 × 64。8×8 マスで1周する岩肌を1マスずつに切ったもの)
    md_animations.json の組: player(プレイヤーだけの値)・humanoid(人型)・wolf(狼)・effects(エフェクト)。
    エフェクトの一覧の値: layer(ground / back / front / character)・backRows・areaRadius など(md_fx.py)。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import md_body as mb
import md_fx
import md_fx_common
import md_fx_spells
import md_player
import md_skeleton
import md_tiles
import md_wolf
from sprite_api import CanvasSpec, Custom, Drawable, Frame, MetaValue, Sheet, Timing, css_to_rgba, direction_sheet, fx

ANIMATIONS: dict[str, dict[str, dict]] = json.loads((Path(__file__).resolve().parent / "md_animations.json").read_text(encoding="utf-8"))
OUTLINE_KEY = "K"
CAST_ACTION = "cast"
CAST_POINTS_KEY = "castPoints"  # 詠唱の光を重ねる画素。行 → コマ → (x, y) の順に平ら(md_body.cast_points)
CAST_BEHIND_KEY = "castBehind"  # 光をキャラより先に描くコマ(1)。行 → コマの順(md_body.cast_behind)


@dataclass(frozen=True)
class Character:
    """書き出すキャラ1体(フォルダ1つ分)."""

    name: str  # 出力先のフォルダ名・一覧の組
    palette: dict[str, str]
    motions: dict[str, mb.Motion]
    timings: tuple[str, ...]  # md_animations.json のどの組からコマ数を引くか(先に書いたものが優先)
    canvas: CanvasSpec = mb.CHARACTER_CANVAS

    def timing(self, action: str) -> dict:
        for group in self.timings:
            if action in ANIMATIONS[group]:
                return ANIMATIONS[group][action]
        raise KeyError(f"{self.name}/{action}: md_animations.json の {self.timings} にコマ数が無い")


CHARACTERS: list[Character] = [
    Character("Player", md_player.PALETTE, md_player.MOTIONS, ("player", "humanoid")),
    Character("Skeleton", md_skeleton.PALETTE, md_skeleton.MOTIONS, ("humanoid",)),
    Character("ShadowWolf", md_wolf.PALETTE, md_wolf.MOTIONS, ("wolf",)),
]


def action_sheet(character: Character, action: str) -> Sheet:
    spec = character.timing(action)
    timing = Timing(spec)
    meta: dict[str, MetaValue] = {}
    phases = timing.phases()
    if phases:
        meta["phaseNames"] = [name for name, _count in phases]
        meta["phaseFrames"] = [count for _name, count in phases]
    if action == CAST_ACTION:
        # 溜めの光は、使った魔法の属性のエフェクト(Effects/Cast)を Unity でここに重ねる
        meta[CAST_POINTS_KEY] = mb.cast_points(character.motions[action], timing, character.canvas)
        meta[CAST_BEHIND_KEY] = mb.cast_behind(character.motions[action], timing, character.canvas)
    return direction_sheet(
        name=f"Characters/{character.name}/{action}",
        spec=character.canvas,
        frame_count=timing.frames(),
        parts=mb.motion_parts(character.motions[action], timing),
        palette=character.palette,
        meta=meta,
        fps=int(spec["fps"]),
        loop=timing.loop,
        group=character.name,
        outline=css_to_rgba(character.palette[OUTLINE_KEY])[:3],
    )


EFFECT_TIMINGS = "effects"


def effect_sheets(effect: md_fx.Effect) -> list[Sheet]:
    """エフェクト1つのシート(layer が split なら奥 _back と手前 _front の2枚)."""
    spec = ANIMATIONS[EFFECT_TIMINGS][effect.timing]
    timing = Timing(spec)
    count = timing.frames()
    translucent = md_fx.translucent_keys(effect.palette)
    split = effect.layer == md_fx.SPLIT
    sheets: list[Sheet] = []
    for side in (md_fx.BACK, md_fx.FRONT) if split else (md_fx.ALL,):
        meta: dict[str, MetaValue] = {**effect.meta, "layer": side if split else effect.layer}
        if effect.back_rows:
            meta["backRows"] = list(effect.back_rows)

        def parts(direction: int, index: int, side: str = side) -> list[Drawable]:
            return [Custom(lambda cv: effect.paint(md_fx.Pen(cv, direction, side, translucent), md_fx.FxTime(index, count)))]

        sheets.append(
            direction_sheet(
                name=f"{effect.name}_{side}" if split else effect.name,
                spec=effect.canvas,
                frame_count=count,
                parts=parts,
                palette=effect.palette,
                meta=meta,
                fps=int(spec["fps"]),
                loop=timing.loop,
                group=effect.group,
                allow_edge=effect.allow_edge,
            )
        )
    return sheets


EFFECTS: list[md_fx.Effect] = [*md_fx_common.EFFECTS, *md_fx_spells.EFFECTS]

# ---- 確認だけのシート: 詠唱にエフェクトを重ねた絵 ----
PREVIEW_ELEMENT = "fire"
CHARGE_PHASE = "charge"  # md_animations.json の cast の区切りの名前。ここで溜めの光、その後で放つ光を重ねる
PREVIEW_EDGE = "確認用(キャラに溜めの光を重ねた絵。光がコマの端にかかってもゲームの絵には関係しない)"


def cast_preview_sheet(character: Character, sheets: dict[str, Sheet]) -> Sheet:
    """詠唱のシートに、一覧の castPoints の位置で溜めの光(溜める区切り)と放つ光(放つ区切りから)を重ねる.

    Unity での重ね方(castPoints の引き方・エフェクトの pivot 合わせ)と同じ計算で、光が手・杖の先に来るかを確かめるため。
    """
    cast = sheets[f"Characters/{character.name}/{CAST_ACTION}"]
    charge = sheets[f"Effects/Cast/charge_{PREVIEW_ELEMENT}"]
    release = sheets[f"Effects/Cast/release_{PREVIEW_ELEMENT}"]
    points = cast.meta[CAST_POINTS_KEY]
    behind = cast.meta[CAST_BEHIND_KEY]
    phase_names: list[str] = cast.meta["phaseNames"]  # type: ignore[assignment]
    phase_frames: list[int] = cast.meta["phaseFrames"]  # type: ignore[assignment]
    charge_phase = phase_names.index(CHARGE_PHASE)
    charge_start = sum(phase_frames[:charge_phase])
    charge_end = charge_start + phase_frames[charge_phase]

    def draw(row: int, index: int) -> Frame:
        image = cast.draw(row, index)
        if index < charge_start:
            return image
        if index < charge_end:
            effect, k = charge, (index - charge_start) % charge.frame_count
        else:
            effect, k = release, index - charge_end
            if k >= release.frame_count:
                return image
        cell = row * cast.frame_count + index
        x, y = points[cell * 2], points[cell * 2 + 1]  # type: ignore[index]
        px, py = effect.pivot  # type: ignore[misc]
        layer = fx.blank(*image.size)
        layer.paste(effect.draw(0, k), (x - px, y - py))
        bottom, top = (layer, image.convert("RGBA")) if behind[cell] else (image.convert("RGBA"), layer)  # type: ignore[index]
        bottom.alpha_composite(top)
        return bottom

    return Sheet(
        name=f"Preview/cast_{character.name}",
        frame_size=cast.frame_size,
        frame_count=cast.frame_count,
        draw=draw,
        rows=cast.rows,
        fps=cast.fps,
        group=character.name,
        allow_edge=PREVIEW_EDGE,
        row_names=cast.row_names,
        preview_only=True,
        pivot=cast.pivot,
    )


_SHEETS: list[Sheet] = [
    *(action_sheet(c, action) for c in CHARACTERS for action in c.motions),
    *(sheet for effect in EFFECTS for sheet in effect_sheets(effect)),
    *md_tiles.SHEETS,
]
_BY_NAME = {sheet.name: sheet for sheet in _SHEETS}
SHEETS: list[Sheet] = [*_SHEETS, *(cast_preview_sheet(c, _BY_NAME) for c in CHARACTERS)]
