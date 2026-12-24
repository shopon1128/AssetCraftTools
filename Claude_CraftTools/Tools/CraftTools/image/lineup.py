"""候補の見比べ(HoutiDungeon で追加): 定義の LINEUP に書いた節ごとに、候補のシートを並べて再生するページと、見比べ用の PNG.

狙いの違う候補を何体も作って作者に選んでもらうとき、組(group)ごとの確認ページ(index.html)では
「同じ役の候補どうし」を横に並べて比べられず、候補の狙い(日本語の説明)も書けなかったため。

- ページ(lineup.html): 節ごとに候補のカードを並べる。カードは見出し・札・一言と、8方向を方位の位置に置いた再生
  (北西 北 北東 / 西 回転台 東 / 南西 南 南東)。中央の回転台は、向きを1周ずつ順に回して見せる。
  together_row を指定した節は、候補を1つの床に並べて同じ行(向き)で再生する(パーティで並べたときの見え方)。
  再生は CSS の steps() とキーフレームだけ(理由は preview.py の HTML の項と同じ)。
  下地は CSS だけで切り替える(暗い床・市松・明るい)
- PNG(lineup/<番号>.png): 節ごとに、候補1体を1段にして全行の1コマ目を、明るい下地と暗い下地に並べる(Claude が Read で見比べる)
"""

from __future__ import annotations

import html
import os
from dataclasses import dataclass
from pathlib import Path

from image import preview
from image.sheet import Frame, Sheet

LINEUP_HTML = "lineup.html"
LINEUP_PNG_DIR = "lineup"
CARD_SCALE = 2  # カードの8方向の倍率
TOGETHER_SCALE = 3  # 床に並べたときの倍率
PNG_SCALE = 3  # 見比べ用 PNG の倍率
# 8方向のシートを方位の位置に置く(行の番号。None は回転台)。行の順は東から時計回り(rig3d の DIRECTION_NAMES)
COMPASS_LAYOUT: tuple[tuple[int | None, ...], ...] = ((5, 6, 7), (4, None, 0), (3, 2, 1))
# 回転台で見せる向きの順(正面から、斜め・横・後ろへ回り、反対側から正面へ戻る)
TURNTABLE_ORDER = (2, 1, 0, 7, 6, 5, 4, 3)
EIGHT_DIRECTIONS = 8


@dataclass(frozen=True)
class LineupItem:
    """見比べる候補1つ."""

    sheet: str  # 見せるシートの名前
    title: str  # 見出し(日本語でよい。ページにだけ出す)
    note: str = ""  # 一言(狙い・世界観)
    tags: tuple[str, ...] = ()  # 札(役・世界観の系統など)


@dataclass(frozen=True)
class LineupSection:
    """見比べの節(同じ役の候補・同じ世界観の組など)."""

    title: str
    items: tuple[LineupItem, ...]
    note: str = ""
    # 指定すると、カードではなく1つの床に候補を並べ、この行(向き)だけを再生する
    together_row: int | None = None


@dataclass(frozen=True)
class Lineup:
    """定義ファイルの LINEUP に置く、見比べのページ全体."""

    title: str
    sections: tuple[LineupSection, ...]
    lead: str = ""  # 題名の下の前書き(何を選んでほしいか)


def validate_lineup(lineup: object, sheets: list[Sheet]) -> Lineup:
    """LINEUP の打ち間違いを、描く前に止める."""
    if not isinstance(lineup, Lineup) or not all(isinstance(s, LineupSection) for s in lineup.sections):
        raise TypeError("定義ファイルの LINEUP は Lineup(title, sections=(LineupSection, ...)) にする")
    by_name = {s.name: s for s in sheets}
    for section in lineup.sections:
        if not section.items:
            raise ValueError(f"LINEUP の節 '{section.title}' に候補が無い")
        for item in section.items:
            sheet = by_name.get(item.sheet)
            if sheet is None:
                raise ValueError(f"LINEUP の節 '{section.title}' の候補 '{item.title}' のシート '{item.sheet}' が SHEETS に無い")
            if section.together_row is not None and not 0 <= section.together_row < sheet.rows:
                raise ValueError(f"LINEUP の節 '{section.title}': together_row {section.together_row} が '{item.sheet}' の行数 {sheet.rows} の外")
    return lineup


def _sprite_css(name: str, url: str, sheet: Sheet, scale: int, rows_order: list[int]) -> str:
    """1つのセルの再生。rows_order が1行ならその行のコマを繰り返し、複数行なら行ごとに1周ずつ順に見せる(回転台)."""
    width, height = (side * scale for side in sheet.frame_size)
    total_w, total_h = width * sheet.frame_count, height * sheet.rows
    fps = preview.preview_fps(sheet.fps)
    base = (
        f".{name}{{width:{width}px;height:{height}px;background-image:url({url});"
        f"background-size:{total_w}px {total_h}px;"
    )
    if len(rows_order) == 1:
        y = rows_order[0] * height
        seconds = sheet.frame_count / fps
        return (
            base + f"background-position:0 -{y}px;animation:{name} {seconds:.3f}s steps({sheet.frame_count}) infinite}}"
            f"@keyframes {name}{{from{{background-position:0 -{y}px}}to{{background-position:-{total_w}px -{y}px}}}}"
        )
    # 回転台: (行, コマ) の全部をキーフレームに書き、step-end で1コマずつ切り替える
    steps = [(row, index) for row in rows_order for index in range(sheet.frame_count)]
    seconds = len(steps) / fps
    frames = []
    for k, (row, index) in enumerate(steps):
        frames.append(f"{100 * k / len(steps):.4f}%{{background-position:-{index * width}px -{row * height}px}}")
    first_row, _ = steps[0]
    frames.append(f"100%{{background-position:0 -{first_row * height}px}}")
    return (
        base + f"background-position:0 -{first_row * height}px;"
        f"animation:{name} {seconds:.3f}s step-end infinite}}"
        f"@keyframes {name}{{{''.join(frames)}}}"
    )


def _card(section_index: int, item_index: int, item: LineupItem, sheet: Sheet, url: str, css: list[str]) -> str:
    prefix = f"l{section_index}i{item_index}"
    cells: list[str] = []
    if sheet.rows == EIGHT_DIRECTIONS:
        for layout_row in COMPASS_LAYOUT:
            for row in layout_row:
                if row is None:
                    name = f"{prefix}t"
                    css.append(_sprite_css(name, url, sheet, CARD_SCALE, list(TURNTABLE_ORDER)))
                    cells.append(f'<figure class="turn"><div class="sp {name}"></div><figcaption>回転</figcaption></figure>')
                else:
                    name = f"{prefix}r{row}"
                    css.append(_sprite_css(name, url, sheet, CARD_SCALE, [row]))
                    cells.append(f'<figure><div class="sp {name}"></div><figcaption>{html.escape(sheet.row_label(row))}</figcaption></figure>')
        grid = f'<div class="compass">{"".join(cells)}</div>'
    else:
        for row in range(sheet.rows):
            name = f"{prefix}r{row}"
            css.append(_sprite_css(name, url, sheet, CARD_SCALE, [row]))
            cells.append(f'<figure><div class="sp {name}"></div><figcaption>{html.escape(sheet.row_label(row))}</figcaption></figure>')
        grid = f'<div class="rows">{"".join(cells)}</div>'
    tags = "".join(f"<span>{html.escape(tag)}</span>" for tag in item.tags)
    note = f"<p>{html.escape(item.note)}</p>" if item.note else ""
    return (
        f'<article class="card"><header><h3>{html.escape(item.title)}</h3><div class="tags">{tags}</div>{note}</header>'
        f"{grid}<footer>{html.escape(sheet.name)} / {sheet.frame_count}コマ / {sheet.fps or '-'} fps</footer></article>"
    )


def _together(section_index: int, section: LineupSection, sheets: dict[str, Sheet], urls: dict[str, str], css: list[str]) -> str:
    row = section.together_row
    assert row is not None
    cells = []
    for item_index, item in enumerate(section.items):
        sheet = sheets[item.sheet]
        name = f"l{section_index}g{item_index}"
        css.append(_sprite_css(name, urls[item.sheet], sheet, TOGETHER_SCALE, [row]))
        cells.append(f'<figure><div class="sp {name}"></div><figcaption>{html.escape(item.title)}</figcaption></figure>')
    return f'<div class="floor">{"".join(cells)}</div>'


PAGE_CSS = (
    "body{margin:0;background:#15151b;color:#e6e4ee;font-family:'Hiragino Sans','Hiragino Kaku Gothic ProN',sans-serif}"
    "main{max-width:1180px;margin:0 auto;padding:28px 20px 64px}"
    "h1{font-size:24px;margin:0 0 6px;letter-spacing:.04em}.lead{color:#a9a6b8;font-size:13px;margin:0 0 18px;line-height:1.7}"
    "nav{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 8px}nav a{color:#e6e4ee;text-decoration:none;font-size:13px;"
    "padding:5px 12px;border:1px solid #3a3848;border-radius:999px}nav a:hover{background:#2a2836}"
    ".bg{display:flex;gap:14px;align-items:center;font-size:12px;color:#a9a6b8;margin:10px 0 0}"
    ".bg label{cursor:pointer;padding:3px 10px;border-radius:6px;border:1px solid #3a3848}"
    "input.bgsw{position:absolute;opacity:0;pointer-events:none}"
    "section{margin:40px 0 0}h2{font-size:19px;margin:0 0 4px;padding-left:10px;border-left:4px solid #d6a84a}"
    "section>p{font-size:13px;color:#a9a6b8;margin:0 0 14px;padding-left:14px;line-height:1.7}"
    ".cards{display:flex;flex-wrap:wrap;gap:16px}"
    ".card{background:#1f1e27;border:1px solid #2f2d3b;border-radius:12px;padding:14px 14px 10px;width:528px;box-sizing:border-box}"
    ".card header{margin:0 0 10px}.card h3{font-size:16px;margin:0 0 6px}"
    ".tags{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}.tags span{font-size:11px;padding:2px 8px;border-radius:999px;"
    "background:#2d2b3a;color:#cfcbe0}.card p{font-size:12.5px;color:#b9b5c9;margin:0;line-height:1.65}"
    ".card footer{font-size:10.5px;color:#6f6c80;margin-top:8px}"
    ".compass{display:flex;flex-wrap:wrap;width:498px;gap:3px}.rows{display:flex;flex-wrap:wrap;gap:3px}"
    "figure{margin:0;position:relative}figcaption{position:absolute;left:5px;top:3px;font-size:10px;color:#8d8a9e}"
    ".turn figcaption{color:#d6a84a}"
    ".floor{display:flex;flex-wrap:wrap;gap:6px;padding:16px;border-radius:12px;border:1px solid #2f2d3b}"
    ".floor figcaption{position:static;text-align:center;font-size:12px;color:#cfcbe0;margin-top:2px}"
    ".sp{background-repeat:no-repeat;image-rendering:-webkit-optimize-contrast;image-rendering:pixelated;border-radius:4px}"
    # 下地: 暗い石の床(既定)・市松・明るい
    "#bg-floor:checked~main .sp,#bg-floor:checked~main .floor{background-color:#2a2733}"
    "#bg-check:checked~main .sp,#bg-check:checked~main .floor{background-color:#e9eaf0}"
    "#bg-light:checked~main .sp,#bg-light:checked~main .floor{background-color:#f6f2e6}"
    "#bg-floor:checked~main label[for=bg-floor],#bg-check:checked~main label[for=bg-check],"
    "#bg-light:checked~main label[for=bg-light]{background:#d6a84a;color:#15151b;border-color:#d6a84a}"
    "@media (prefers-reduced-motion:reduce){.sp{animation:none!important}}"
)


def lineup_html(lineup: Lineup, sheets: dict[str, Sheet], paths: dict[str, Path], html_path: Path) -> str:
    """見比べのページ。paths はシートの名前 → 書き出した PNG のパス."""
    sections, title, lead = lineup.sections, lineup.title, lineup.lead
    css: list[str] = []
    urls = {name: Path(os.path.relpath(path, html_path.parent)).as_posix() for name, path in paths.items()}
    nav = "".join(f'<a href="#sec{i}">{html.escape(s.title)}</a>' for i, s in enumerate(sections))
    blocks: list[str] = []
    for i, section in enumerate(sections):
        if section.together_row is not None:
            body = _together(i, section, sheets, urls, css)
        else:
            body = '<div class="cards">' + "".join(
                _card(i, k, item, sheets[item.sheet], urls[item.sheet], css) for k, item in enumerate(section.items)
            ) + "</div>"
        note = f"<p>{html.escape(section.note)}</p>" if section.note else ""
        blocks.append(f'<section id="sec{i}"><h2>{html.escape(section.title)}</h2>{note}{body}</section>')
    switch = (
        '<div class="bg">下地: <label for="bg-floor">暗い床</label><label for="bg-check">市松</label><label for="bg-light">明るい</label></div>'
    )
    lead_html = f'<p class="lead">{html.escape(lead)}</p>' if lead else ""
    return (
        '<!doctype html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n<style>{PAGE_CSS}{''.join(css)}</style>\n</head>\n<body>\n"
        '<input class="bgsw" type="radio" name="bg" id="bg-floor" checked>'
        '<input class="bgsw" type="radio" name="bg" id="bg-check">'
        '<input class="bgsw" type="radio" name="bg" id="bg-light">\n'
        f"<main>\n<h1>{html.escape(title)}</h1>\n{lead_html}<nav>{nav}</nav>{switch}\n" + "\n".join(blocks) + "\n</main>\n</body>\n</html>\n"
    )


def lineup_png(section: LineupSection, frames: dict[str, list[list[Frame]]]) -> Frame:
    """節の見比べ用 PNG: 候補1体 = 1段(全行の1コマ目)。ラベルは内蔵の欧文フォントなのでシートの名前にする."""
    rows = []
    for item in section.items:
        sheet_frames = frames[item.sheet]
        rows.append(preview.PreviewRow(item.sheet, [row[0] for row in sheet_frames]))
    return preview.contact_sheet(rows, PNG_SCALE)
