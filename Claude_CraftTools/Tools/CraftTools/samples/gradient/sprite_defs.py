"""実例: GRADIENT(見下ろしの1対1アクション)の8方向のスプライト一式。プレイヤー・ボス(2形態)・エフェクト・属性の色替え・背景.

出典: GRADIENT の Tools/Sprites/build_sprites.py と Tools/Stage/church.py(2026-11-25 移植)。
書き出す PNG は元の build_sprites.py・church.py と画素まで同じ(Resources/Images の全シートと、
重ねた確認 Design/Character/重ね確認/*.png の一致を確認)。一覧は元の sprites.json(辞書)ではなく、共通の sprites.json(配列)に書く。

書き方の手本:
    player.py   プレイヤー(球・筒・帯の部品人形。ポーズを進み具合の関数で書く)
    boss.py     ボス(手描きの頭 heads/*.txt を向きごとに貼る・半透明のガラスの翼・第二形態)
    effects.py  エフェクト(キャラより大きいキャンバス・奥と手前の2枚に分ける斬撃・属性の色替え)
    church.py   背景(画面いっぱいの1枚絵)
    animations.json  動作ごとのコマ数と区切り(1コマ = ゲームの1刻み)

シートの並べ方: 行 = 向き(東から時計回りに 8 方向)、列 = コマ。1方向のもの(丸いエフェクト)は1行、光の槍は16方向。
一覧: pivot(コマの中でゲームの位置に合わせる画素)・rowAngles(各行の向きの角度)は direction_sheet が書く。
追加の値: layer(キャラとの前後: character / ground / back / front)・
backRows(その行だけ back として描く)・phaseNames と phaseFrames(区切りの名前とコマ数)。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path

import boss
import church
import effects
import player
from sprite_api import (
    DIRECTION_NAMES,
    CanvasSpec,
    Drawable,
    Frame,
    MetaValue,
    Sheet,
    Timing,
    compose_overlay,
    css_to_rgba,
    direction_sheet,
    effect_row,
)

ANIMATIONS: dict[str, dict[str, dict]] = json.loads((Path(__file__).resolve().parent / "animations.json").read_text(encoding="utf-8"))
CHARACTER_CANVAS = CanvasSpec()
FPS = 60  # 1コマ = ゲームの1刻み(1/60 秒)
OUTLINE_KEY = "K"

ActionFn = Callable[[int, int, Timing], list[Drawable]]


@dataclass(frozen=True)
class SheetSet:
    """書き出すシートの組(フォルダ1つ分)."""

    palette: dict[str, str]
    actions: dict[str, ActionFn]
    timings: str  # animations.json のどの項目のコマ数を使うか
    out_dir: str
    canvases: dict[str, CanvasSpec] = field(default_factory=dict)  # 無い動作はキャラの大きさ
    # 書き出す名前と animations.json の名前が違うもの(奥側と手前側の2枚で、コマ数を共通にする)
    timing_keys: dict[str, str] = field(default_factory=dict)

    def canvas(self, action: str) -> CanvasSpec:
        return self.canvases.get(action, CHARACTER_CANVAS)

    def timing(self, action: str) -> dict:
        return ANIMATIONS[self.timings][self.timing_keys.get(action, action)]


# 第二形態は第一形態と同じ動作・同じコマ数で、見た目だけが違う
SHEET_SETS: dict[str, SheetSet] = {
    "player": SheetSet(player.PALETTE, player.ACTIONS, "player", "Characters/player"),
    "boss": SheetSet(boss.PALETTE, boss.ACTIONS, "boss", "Characters/boss"),
    "boss_phase2": SheetSet(boss.PALETTE, boss.ACTIONS_PHASE2, "boss", "Characters/boss_phase2"),
    "effects": SheetSet(effects.PALETTE, effects.ACTIONS, "effects", "Effects", effects.CANVASES, effects.TIMING_KEYS),
}
# 属性の組。ボスの攻撃のエフェクトを属性の色に塗り替えたもの(名前は元と同じ)と、属性の粒など
for _el_name, _el in effects.ELEMENTS.items():
    _actions, _canvases, _timings = effects.element_sheets(_el)
    SHEET_SETS[f"effects_{_el_name}"] = SheetSet(effects.element_palette(_el), _actions, "effects", f"Effects/{_el_name}", _canvases, _timings)

# キャラとの前後(一覧の layer)
CHARACTER, GROUND, BACK, FRONT = "character", "ground", "back", "front"
BEHIND_DIRECTIONS = ("NW", "N", "NE")  # 1枚の斬撃をキャラの後ろに描く向き(キャラより奥で振る)
CHARACTER_SETS = ("player", "boss", "boss_phase2")


def draw_order(set_name: str, action: str, canvas: CanvasSpec) -> dict[str, MetaValue]:
    """ゲームでキャラの前後どちらに描くか。一覧と重ねた確認の両方がこれに従う."""
    if set_name in CHARACTER_SETS:
        return {"layer": CHARACTER}
    if action in effects.GROUND:
        return {"layer": GROUND}
    if action.endswith(f"_{effects.BACK}"):
        return {"layer": BACK}
    if action.endswith(f"_{effects.FRONT}"):
        return {"layer": FRONT}
    if canvas.directions == len(DIRECTION_NAMES):
        return {"layer": FRONT, "backRows": [DIRECTION_NAMES.index(name) for name in BEHIND_DIRECTIONS]}
    return {"layer": FRONT}


# 検査を緩める動作(2026-11-25 に移植元の絵を検査して見つかったもの。絵は元のまま残し、理由を付けて許可する)。
# 新しく描く絵では、まず絵を直すことを考える(剣の先がコマの下端で輪郭線ごと切れている)
SWORD_EDGE = "移植元のまま: 東・南東を向くと下へ垂らした剣の先が、振りかぶると剣の先が、コマの端で切れる(GRADIENT で使っていた絵)"
EDGE_ACCEPTED: dict[str, tuple[str, ...]] = {
    "player": (
        "idle", "move", "attack", "guard_start", "step", "backstep", "hit", "guard_break",
        "magic_charge_start", "magic_charge_hold", "magic_charge_move", "magic_full_hold", "magic_full_move", "magic_cast",
    ),
    "boss": ("idle", "move", "step", "backstep", "light_attack", "charge_slash", "sweep", "magic_bolt", "hit", "phase_change", "intro_summon"),
    "boss_phase2": ("idle", "move", "step", "backstep", "light_attack", "charge_slash", "sweep", "magic_bolt", "hit"),
}
EFFECT_EDGE = "移植元のまま: 着弾の破片・冷気がコマの端で切れる(GRADIENT で使っていた絵)"
IMPACTS = ("magic_bolt_impact", "magic_bolt_amp_impact")
EFFECT_EDGE_ACCEPTED: dict[str, tuple[str, ...]] = {
    "effects": IMPACTS,
    "effects_fire": ("magic_bolt_amp_impact",),  # 炎は着弾のキャンバスが大きいので、通常の着弾は端に届かない
    "effects_ice": (*IMPACTS, "chill_back", "chill_front"),
    "effects_wind": IMPACTS,
    "effects_light": IMPACTS,
    "effects_dark": IMPACTS,
}
FADE_EMPTY = "消えていく演出・間をおいて光る演出で、空のコマがある(移植元のまま)"
BOSS_SLASHES = (
    "boss_light_slash", "boss_charge_back", "boss_charge_front", "boss_charge_slash_back", "boss_charge_slash_front",
    "boss_sweep_back", "boss_sweep_front",
)
EMPTY_ACCEPTED: dict[str, tuple[str, ...]] = {
    "effects": (*BOSS_SLASHES, "player_slash", "just_evade", "magic_charged", "phase_ring", *(f"rainbow_mote_{i}" for i in range(7))),
    "effects_fire": (*BOSS_SLASHES, "particle"),
    "effects_ice": (*BOSS_SLASHES, "particle"),
    "effects_wind": (*BOSS_SLASHES, "particle", "hit"),
    "effects_light": (*BOSS_SLASHES, "particle"),
    "effects_dark": BOSS_SLASHES,  # 闇の粒は最後まで消えきらない
}


def accepted(set_name: str, action: str) -> dict[str, str]:
    """この動作のシートで緩める検査と、その理由(Sheet の allow_edge・allow_empty_frames)."""
    reasons = {}
    if action in EDGE_ACCEPTED.get(set_name, ()):
        reasons["allow_edge"] = SWORD_EDGE
    if action in EFFECT_EDGE_ACCEPTED.get(set_name, ()):
        reasons["allow_edge"] = EFFECT_EDGE
    if action in EMPTY_ACCEPTED.get(set_name, ()):
        reasons["allow_empty_frames"] = FADE_EMPTY
    return reasons


def check_accepted_names() -> None:
    """許可の表の名前が定義にあるか(打ち間違いで許可が効かないままにしない)."""
    tables = (EDGE_ACCEPTED, EFFECT_EDGE_ACCEPTED, EMPTY_ACCEPTED)
    unknown = [
        f"{name}/{action}"
        for table in tables
        for name, actions in table.items()
        for action in actions
        if name not in SHEET_SETS or action not in SHEET_SETS[name].actions
    ]
    if unknown:
        raise ValueError(f"許可の表に定義に無い動作がある: {unknown}")


def action_sheet(set_name: str, action: str) -> Sheet:
    sheet_set = SHEET_SETS[set_name]
    spec = sheet_set.canvas(action)
    timing = Timing(sheet_set.timing(action))
    meta: dict[str, MetaValue] = dict(draw_order(set_name, action, spec))
    phases = timing.phases()
    if phases:
        meta["phaseNames"] = [name for name, _count in phases]
        meta["phaseFrames"] = [count for _name, count in phases]
    fn = sheet_set.actions[action]
    return direction_sheet(
        name=f"{sheet_set.out_dir}/{action}",
        spec=spec,
        frame_count=timing.frames(),
        parts=lambda direction, index: fn(direction, index, timing),
        palette=sheet_set.palette,
        meta=meta,
        fps=FPS,
        loop=timing.loop,
        group=set_name,
        outline=css_to_rgba(sheet_set.palette[OUTLINE_KEY])[:3],
        **accepted(set_name, action),
    )


# ---------------------------------------------------------------------------
# 重ねた確認(キャラの動作の各コマへ、そのコマで出るエフェクトをゲームと同じ順で重ねる。確認だけのシート)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Overlay:
    name: str
    char_set: str  # SHEET_SETS の名前
    action: str
    effects: tuple[tuple[str, int], ...]  # (エフェクトの名前, キャラの動作の何コマ目から出すか)
    effect_set: str = "effects"  # エフェクトの組(属性の組も選べる)


# 重ねるエフェクトのキャンバスがすべて収まる大きさ(足元の位置は斬撃と同じ)
OVERLAY_CANVAS = CanvasSpec(128, 112, (32, 32), 8)
# 出始めのコマは、エフェクトを出す区切り(持続など)の始まり。animations.json のコマ数に合わせる
OVERLAYS = (
    Overlay("player_attack", "player", "attack", (("player_slash", 8),)),
    Overlay("boss_light_attack", "boss", "light_attack", (("boss_light_slash", 10),)),
    Overlay("boss_charge_slash", "boss", "charge_slash", (("boss_charge", 0), ("boss_charge_slash", 30))),
    Overlay("boss_sweep", "boss", "sweep", (("boss_sweep", 16),)),
    # 術式陣は、全部の術式を重ねがけしたとき。描き出しのあとループに切り替える
    Overlay(
        "boss_magic_bolt_sigils",
        "boss",
        "magic_bolt",
        tuple((f"sigil_{layer}{suffix}", start) for layer in effects.SIGIL_LAYERS for suffix, start in (("_open", 0), ("", 8))),
    ),
    # 属性ごとの薙ぎ払い(色替えと、炎の範囲の広さの確認)
    *(Overlay(f"boss_sweep_{name}", "boss", "sweep", (("boss_sweep", 16),), f"effects_{name}") for name in effects.ELEMENTS),
    # 氷の属性で遅くなっている間の冷気(待機とループのコマ数が同じ)
    Overlay("player_chill", "player", "idle", (("chill", 0),), "effects_ice"),
)


def overlay_layers(overlay: Overlay) -> list[tuple[str, int]]:
    """重ねるエフェクトのシート(動作の名前, 出始めのコマ)の並び。奥側と手前側の2枚に分けたエフェクトは両方."""
    fx_set = SHEET_SETS[overlay.effect_set]
    layers = []
    for name, start in overlay.effects:
        layered = f"{name}_{effects.BACK}" in fx_set.actions
        names = (f"{name}_{effects.BACK}", f"{name}_{effects.FRONT}") if layered else (name,)
        layers.extend((part, start) for part in names)
    return layers


def overlay_parts(overlay: Overlay) -> list[tuple[str, str]]:
    """重ねた確認が使うシート((組, 動作)の並び)."""
    return [(overlay.char_set, overlay.action), *((overlay.effect_set, part) for part, _start in overlay_layers(overlay))]


def overlay_sheet(overlay: Overlay, sheets: dict[tuple[str, str], Sheet]) -> Sheet:
    character = sheets[(overlay.char_set, overlay.action)]
    fx_set = SHEET_SETS[overlay.effect_set]

    def draw(row: int, index: int) -> Frame:
        layers: list[tuple[Frame, CanvasSpec, bool]] = []
        for part, start in overlay_layers(overlay):
            sheet = sheets[(overlay.effect_set, part)]
            k = index - start
            if not 0 <= k < sheet.frame_count:
                continue
            canvas = fx_set.canvas(part)
            order = draw_order(overlay.effect_set, part, canvas)
            behind = order["layer"] in (GROUND, BACK) or row in order.get("backRows", [])  # type: ignore[operator]
            layers.append((sheet.draw(effect_row(row, OVERLAY_CANVAS.directions, canvas.directions), k), canvas, behind))
        return compose_overlay(OVERLAY_CANVAS, (character.draw(row, index), CHARACTER_CANVAS), layers)

    return Sheet(
        name=f"overlay/{overlay.name}",
        frame_size=(OVERLAY_CANVAS.width, OVERLAY_CANVAS.height),
        frame_count=character.frame_count,
        draw=draw,
        rows=OVERLAY_CANVAS.directions,
        row_names=tuple(DIRECTION_NAMES),
        fps=FPS,
        group="overlay",
        preview_only=True,
    )


# ---------------------------------------------------------------------------
# 背景
# ---------------------------------------------------------------------------
STAGE_EDGE = "画面いっぱいの1枚絵(端まで描くのが正しい)"


def stage_sheets(sheets: dict[tuple[str, str], Sheet]) -> list[Sheet]:
    background = cache(church.build_background)
    player_idle, boss_idle = sheets[("player", "idle")], sheets[("boss", "idle")]
    east, west, south = (DIRECTION_NAMES.index(name) for name in ("E", "W", "S"))
    return [
        Sheet(name="Stage/church", frame_size=(church.WIDTH, church.HEIGHT), frame_count=1, draw=lambda _r, _i: background(), group="stage", allow_edge=STAGE_EDGE),
        # 背景にキャラと HUD の見本を重ね、ゲームと同じ2倍にした確認用の絵(床・キャラ・HUD の明るさの差を見る)
        Sheet(
            name="overlay/church_scene",
            frame_size=(church.WIDTH * church.PREVIEW_SCALE, church.HEIGHT * church.PREVIEW_SCALE),
            frame_count=1,
            draw=lambda _r, _i: church.build_preview(background(), player_idle.draw(east, 0), boss_idle.draw(west, 0), boss_idle.draw(south, 0)),
            group="stage_preview",
            allow_edge=STAGE_EDGE,
            preview_only=True,
        ),
    ]


def build_sheets() -> list[Sheet]:
    check_accepted_names()
    sheets = {(set_name, action): action_sheet(set_name, action) for set_name, sheet_set in SHEET_SETS.items() for action in sheet_set.actions}
    # 重ねた確認が使うシートは、コマを覚えておく(書き出しで描いたコマを、重ねるときに描き直さない)
    for key in {part for overlay in OVERLAYS for part in overlay_parts(overlay)}:
        sheets[key] = replace(sheets[key], draw=cache(sheets[key].draw))
    overlays = [overlay_sheet(overlay, sheets) for overlay in OVERLAYS]
    return [*sheets.values(), *stage_sheets(sheets), *overlays]


SHEETS: list[Sheet] = build_sheets()
