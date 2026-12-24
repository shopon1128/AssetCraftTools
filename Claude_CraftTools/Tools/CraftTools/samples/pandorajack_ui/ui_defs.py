"""手本: PandoraJack のトランプ 53 枚と UI の部品 22 枚(craft-ui の定義ファイル).

    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py \
        --defs Tools/CraftTools/samples/pandorajack_ui/ui_defs.py --out Assets/Textures --preview <確認用の出力先>

--out に PandoraJack の Assets/Textures を渡すと、元と同じ Cards/・UI/ の下に同じ名前で書き出す(Unity 側はこの名前で探す)。

ファイルの分け方(作品の UI を作るときも、この分け方をまねる):
    card_spec.py / ui_spec.py   寸法・色・名前(データだけ)
    card_draw.py / ui_draw.py   部品を描く関数(大きく描いて shrink で縮める)
    ui_scenes.py                確認用の見本(部品を画面のように組んだ絵。Unity には取り込まない)
    ui_checks.py                書き出したファイルを読み直す検証(下の VERIFY から呼ぶ)
    ui_defs.py                  書き出す画像の一覧(このファイル)

部品は見本でも使うので、描いた画像は functools.cache で使い回す(同じ部品を何度も描かない)。
見本の関数は受け取った画像を書き換えない(使い回している画像を壊さないため)。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ui_api import Frame, Sheet, still

import card_draw
import card_spec
import ui_checks
import ui_draw
import ui_scenes
import ui_spec as spec

CARDS_DIR = "Cards"
UI_DIR = "UI"


# ----------------------------------------------------------------------
# トランプ
# ----------------------------------------------------------------------

@cache
def card(suit: str, rank: str) -> Frame:
    return card_draw.make_card(suit, rank)


@cache
def card_back() -> Frame:
    return card_draw.make_back()


def all_cards() -> list[Frame]:
    """一覧の順(スートごとに A〜K、最後に裏面)。ui_checks.card_entries と同じ並び。"""
    return [card(suit, rank) for suit in card_spec.SUITS for rank in card_spec.RANKS] + [card_back()]


CARD_SIZE = (card_spec.CARD_WIDTH, card_spec.CARD_HEIGHT)
CARD_SHEETS: list[Sheet] = [
    still(f"{CARDS_DIR}/{card_spec.card_name(suit, rank)}", CARD_SIZE, lambda s=suit, r=rank: card(s, r),
          group=card_spec.SUITS[suit][0].lower())
    for suit in card_spec.SUITS
    for rank in card_spec.RANKS
] + [still(f"{CARDS_DIR}/{card_spec.BACK_NAME}", CARD_SIZE, card_back, group="back")]


# ----------------------------------------------------------------------
# UI の部品: 部品1つの情報(名前・大きさ・描く関数・組・9スライスの縁・検証)を1行にまとめる
# ----------------------------------------------------------------------

Check = Callable[[Path], list[str]]


@dataclass(frozen=True)
class Part:
    """UI の部品1つ。部品を足すときは UI_PARTS に1行足すだけにする(検証の登録漏れを起こさないため)。"""

    name: str
    size: tuple[int, int]
    make: Callable[[], Frame]
    group: str
    # 書き出したファイルを読み直す検証。同じ組の部品で1つの検証を共有してよい(VERIFY は同じ関数を1回だけ呼ぶ)。
    # 検証しない部品は None にして、理由を no_check に書く
    check: Check | None
    no_check: str = ""
    slice_border: int | None = None   # Unity の Image(Sliced)で伸ばさない縁の幅(px)


def _square(size: int) -> tuple[int, int]:
    return (size, size)


UI_PARTS: list[Part] = [
    *[Part(style.name, (spec.BAND_WIDTH, spec.BAND_HEIGHT), lambda s=style: ui_draw.make_cutin_band(s), "cutin",
           ui_checks.verify_cutin) for style in spec.BAND_STYLES],
    Part(spec.GLOOM_LINE_NAME, spec.GLOOM_LINE_SIZE, ui_draw.make_gloom_line, "gloom", ui_checks.verify_gloom),
    Part(spec.RAIN_DROP_NAME, spec.RAIN_DROP_SIZE, ui_draw.make_rain_drop, "gloom", ui_checks.verify_gloom),
    Part(spec.STAND_LINE_NAME, spec.STAND_LINE_SIZE, ui_draw.make_stand_line, "stand", ui_checks.verify_stand_line),
    Part(spec.MOTH_NAME, _square(spec.MOTH_SIZE), ui_draw.make_moth, "calamity", ui_checks.verify_moth),
    Part(spec.WISP_NAME, _square(spec.WISP_SIZE), ui_draw.make_wisp, "calamity", ui_checks.verify_wisp),
    Part(spec.RIPPLE_NAME, _square(spec.RIPPLE_SIZE), ui_draw.make_ripple, "calamity", ui_checks.verify_ripple),
    Part(spec.HOPE_BUTTERFLY_NAME, _square(spec.HOPE_BUTTERFLY_SIZE), ui_draw.make_hope_butterfly, "hope",
         ui_checks.verify_hope),
    Part(spec.HOPE_SPARKLE_NAME, _square(spec.HOPE_SPARKLE_SIZE), ui_draw.make_hope_sparkle, "hope",
         ui_checks.verify_hope),
    Part(spec.SOFT_GLOW_NAME, _square(spec.SOFT_GLOW_SIZE), ui_draw.make_soft_glow, "hope", ui_checks.verify_soft_glow),
    Part(spec.MESSAGE_WINDOW_NAME, _square(spec.MESSAGE_WINDOW_SIZE), ui_draw.make_message_window, "message",
         ui_checks.verify_message_window, slice_border=spec.MESSAGE_WINDOW_BORDER),
    Part(spec.MESSAGE_NEXT_NAME, _square(spec.MESSAGE_NEXT_SIZE), ui_draw.make_message_next, "message",
         ui_checks.verify_message_window),
    Part(spec.TITLE_LOGO_NAME, spec.TITLE_LOGO_SIZE, ui_draw.make_title_logo, "title", ui_checks.verify_title_logo),
    Part(spec.BLACKJACK_TEXT_NAME, spec.BLACKJACK_TEXT_SIZE, ui_draw.make_blackjack_text, "blackjack",
         ui_checks.verify_blackjack_text),
    Part(spec.SCORE_FRAME_NAME, (spec.SCORE_FRAME_WIDTH, spec.SCORE_FRAME_HEIGHT), ui_draw.make_score_frame, "score",
         ui_checks.verify_score_frame),
    Part(spec.PLATE_NAME, _square(spec.PLATE_SIZE), ui_draw.make_plate, "result", ui_checks.verify_plate,
         slice_border=spec.PLATE_BORDER),
    Part(spec.RESULT_HEADER_BAND_NAME, spec.RESULT_HEADER_BAND_SIZE, ui_draw.make_result_header_band, "result",
         ui_checks.verify_result_parts),
    Part(spec.DIVIDER_NAME, spec.DIVIDER_SIZE, ui_draw.make_divider, "result", ui_checks.verify_result_parts),
    Part(spec.VICTORY_CORNER_NAME, _square(spec.VICTORY_CORNER_SIZE), ui_draw.make_victory_corner, "victory",
         ui_checks.verify_victory_corner),
    Part(spec.HIT_TEXT_NAME, spec.HIT_TEXT_SIZE, ui_draw.make_hit_text, "hit", ui_checks.verify_hit_text),
    Part(spec.HIT_FOCUS_NAME, spec.HIT_FOCUS_SIZE, ui_draw.make_hit_focus, "hit", ui_checks.verify_hit_focus),
    Part(spec.HIT_BURST_NAME, _square(spec.HIT_BURST_SIZE), ui_draw.make_hit_burst, "hit", ui_checks.verify_hit_burst),
]
_PARTS_BY_NAME: dict[str, Part] = {p.name: p for p in UI_PARTS}
_unexplained = [p.name for p in UI_PARTS if p.check is None and not p.no_check]
if _unexplained:
    # 検証の書き忘れを、書き出す前に止める(検証しないなら理由を書く)
    raise ValueError(f"検証(check)も、検証しない理由(no_check)も無い部品: {_unexplained}")


@cache
def part(name: str) -> Frame:
    return _PARTS_BY_NAME[name].make()


UI_SHEETS: list[Sheet] = [
    still(f"{UI_DIR}/{p.name}", p.size, lambda n=p.name: part(n), group=p.group, slice_border=p.slice_border)
    for p in UI_PARTS
]


# ----------------------------------------------------------------------
# 確認用の見本(preview_only: 確認用の出力先の preview_only/ に書く。Unity には取り込まない)
# ----------------------------------------------------------------------

SCENES: list[tuple[str, tuple[int, int], Callable[[], Frame], str]] = [
    ("cards_sheet", ui_scenes.CARDS_SHEET_SIZE, lambda: ui_scenes.cards_sheet(all_cards()), "cards"),
    ("ui_cutin", ui_scenes.CUTIN_SCENE_SIZE,
     lambda: ui_scenes.cutin_scene({style.name: part(style.name) for style in spec.BAND_STYLES}), "cutin"),
    ("ui_bust_gloom", ui_scenes.GLOOM_PREVIEW_SIZE,
     lambda: ui_scenes.gloom_scene(part(spec.GLOOM_LINE_NAME), part(spec.RAIN_DROP_NAME)), "gloom"),
    ("ui_stand", ui_scenes.STAND_PREVIEW_SIZE, lambda: ui_scenes.stand_scene(part(spec.STAND_LINE_NAME)), "stand"),
    ("ui_calamity", ui_scenes.CALAMITY_PREVIEW_SIZE,
     lambda: ui_scenes.calamity_scene(part(spec.MOTH_NAME), part(spec.WISP_NAME), part(spec.RIPPLE_NAME)), "calamity"),
    # 希望の金の輪は、厄災の波紋の画像に色を掛けて使う(Unity でも同じ画像を使う)
    ("ui_hope", ui_scenes.HOPE_PREVIEW_SIZE,
     lambda: ui_scenes.hope_scene(part(spec.HOPE_BUTTERFLY_NAME), part(spec.HOPE_SPARKLE_NAME), part(spec.RIPPLE_NAME),
                                  part(spec.SOFT_GLOW_NAME)), "hope"),
    ("ui_message_window", ui_scenes.MESSAGE_PREVIEW_SIZE,
     lambda: ui_scenes.message_window_scene(part(spec.MESSAGE_WINDOW_NAME), part(spec.MESSAGE_NEXT_NAME)), "message"),
    ("ui_title", ui_scenes.TITLE_PREVIEW_SIZE, lambda: ui_scenes.title_scene(part(spec.TITLE_LOGO_NAME)), "title"),
    ("ui_blackjack", ui_scenes.TITLE_PREVIEW_SIZE,
     lambda: ui_scenes.blackjack_scene(part(spec.BLACKJACK_TEXT_NAME)), "blackjack"),
    ("ui_score_frame", ui_scenes.SCORE_SCENE_SIZE,
     lambda: ui_scenes.score_frame_scene(part(spec.SCORE_FRAME_NAME)), "score"),
    # 結果パネルの額縁はウィンドウの枠を、行の区切り線はスタンドの線を使い回す(Unity でも同じ)
    ("ui_result_panel", ui_scenes.RESULT_SCENE_SIZE,
     lambda: ui_scenes.result_scene(part(spec.MESSAGE_WINDOW_NAME), part(spec.RESULT_HEADER_BAND_NAME),
                                    part(spec.DIVIDER_NAME), part(spec.STAND_LINE_NAME)), "result"),
    ("ui_plates", ui_scenes.RESULT_SCENE_SIZE, lambda: ui_scenes.plate_scene(part(spec.PLATE_NAME)), "result"),
    ("ui_victory_corner", ui_scenes.TITLE_PREVIEW_SIZE,
     lambda: ui_scenes.victory_corner_scene(part(spec.VICTORY_CORNER_NAME)), "victory"),
    # 流線はスタンドの線を、火花は希望の光の粒を使い回す
    ("ui_hit", ui_scenes.HIT_PREVIEW_SIZE,
     lambda: ui_scenes.hit_scene(part("CutIn_Hit"), part(spec.HIT_TEXT_NAME), part(spec.HIT_FOCUS_NAME),
                                 part(spec.HIT_BURST_NAME), part(spec.HOPE_SPARKLE_NAME), part(spec.STAND_LINE_NAME)),
     "hit"),
]
SCENE_SHEETS: list[Sheet] = [still(name, size, make, group=group, preview_only=True) for name, size, make, group in SCENES]

SHEETS: list[Sheet] = CARD_SHEETS + UI_SHEETS + SCENE_SHEETS


def VERIFY(out_dir: Path) -> list[str]:  # noqa: N802  入口が名前で探す(SHEETS と同じく大文字)
    """書き出したファイルを読み直して、部品ごとの約束を確かめる(全部を書き出したときだけ呼ばれる)。"""
    cards_dir, ui_dir = Path(out_dir) / CARDS_DIR, Path(out_dir) / UI_DIR
    lines = ui_checks.verify_cards(cards_dir)
    # 部品の並びの順に、同じ検証は1回だけ呼ぶ(dict は入れた順を保つ)
    for check in dict.fromkeys(p.check for p in UI_PARTS if p.check is not None):
        lines += check(ui_dir)
    return lines
