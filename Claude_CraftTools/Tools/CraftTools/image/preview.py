"""確認用の画像(拡大した一覧 PNG・GIF)とページ(CSS だけで再生する HTML).

Claude は確認用 PNG を Read で見て確かめ、作者には PNG・GIF・HTML で見てもらう。
- PNG: 組(キャラなど)ごとに、シートの行を1段にして全コマを拡大して並べる。明るい市松模様と暗い下地の両方に置く
  (暗い背景の上の暗い色は見えない: GRADIENT の LESSONS。明るい下地だけでは白い光が見えない)
- 1枚絵でつながるもの(tile)は 2×2 に並べる(継ぎ目が出ないかを見るため)
- HTML: CSS の steps() だけで再生する。並べて繰り返すだけなら JS は要らず、クイックルック(JS を実行しない)でも画像にできる(GRADIENT の LESSONS)
- 描き方はドット絵(PIXEL_ART: 補間なしの整数倍)と滑らかな絵(SMOOTH: 補間して縮める。UI・カード)の2つ。入口が選ぶ
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from image.color import Color
from image.sheet import Sheet

MAX_PREVIEW_SIDE = 8000  # これより大きくなる組は倍率を下げる(Read で見られる大きさに収める)
MAX_CELL_SIDE = 512  # 拡大した1コマの辺の上限(背景のような大きな1枚絵は等倍で見る)
MIN_PREVIEW_SCALE = 2  # ドット絵の組の PNG がこの倍率より小さくなるなら、シートごとに分ける(細部が見えなくなるため)


@dataclass(frozen=True)
class PreviewStyle:
    """確認用画像の描き方のうち、ドット絵と滑らかな絵で違うところ."""

    resample: Image.Resampling
    # 不透明度を掛けた状態で補間する(透明部分の色が、縮めた絵の縁に黒くにじまないように: PandoraJack)
    premultiply: bool
    # 段(シート)ごとに倍率を決める。2048 px の帯と 64 px の粒を1枚に並べても、どちらも見える大きさにするため。
    # ドット絵は組の全コマを同じ整数倍にそろえる(1画素の大きさを見比べられるように)
    fit_each_row: bool
    css_rendering: str  # 確認ページの image-rendering の指定

    def fitted(self, size: tuple[int, int], scale: float) -> float:
        """この大きさの絵を並べる倍率(段ごとに合わせる描き方なら、辺が MAX_CELL_SIDE に収まるまで縮める)."""
        return min(scale, MAX_CELL_SIDE / max(size)) if self.fit_each_row else scale

    def resize(self, image: Image.Image, scale: float) -> Image.Image:
        size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        if not self.premultiply:
            return image.resize(size, self.resample)
        return image.convert("RGBa").resize(size, self.resample).convert("RGBA")


PIXEL_ART = PreviewStyle(
    Image.Resampling.NEAREST,
    premultiply=False,
    fit_each_row=False,
    css_rendering="image-rendering:-webkit-optimize-contrast;image-rendering:pixelated;",
)
SMOOTH = PreviewStyle(Image.Resampling.LANCZOS, premultiply=True, fit_each_row=True, css_rendering="")

MS_PER_SECOND = 1000
DEFAULT_FPS = 8  # fps の指定が無いシートを再生する速さ(確認用)
# 確認用の再生(ページ・GIF)の速さの上限。1コマ = ゲームの1刻み(60 fps)のシートを実際の速さで回すと、速すぎて見えない。
# GRADIENT の確認ページの値(ゲームでの速さとは別)。GIF も、ブラウザが 20ms 未満のコマの間隔を遅く扱うので抑える
MAX_PREVIEW_FPS = 12


def preview_fps(fps: int) -> int:
    """確認用に再生する速さ(指定が無ければ既定、速すぎれば上限)."""
    return min(fps or DEFAULT_FPS, MAX_PREVIEW_FPS)


def slow_note(fps: int) -> str:
    """実際より遅く再生しているときの、確認ページの注記."""
    return f"(確認は {MAX_PREVIEW_FPS} fps で再生。実際はこの {fps / MAX_PREVIEW_FPS:g} 倍の速さ)" if fps > MAX_PREVIEW_FPS else ""
CHECKER_CELL = 4  # 市松模様の1マス(拡大前の px)
CHECKER_LIGHT: Color = (236, 238, 242)
CHECKER_DARK: Color = (214, 218, 226)
DARK_BACKGROUND: Color = (29, 31, 39)  # GRADIENT の闘技場の暗さ
PAGE_BACKGROUND: Color = (250, 250, 252)
TEXT_COLOR: Color = (40, 40, 52)
GAP = 8
MIN_LABEL_WIDTH = 120
LABEL_FONT_SIZE = 14
TILE_REPEAT = 2


@dataclass(frozen=True)
class PreviewRow:
    label: str
    frames: list[Image.Image]


def checker(size: tuple[int, int], cell: int) -> Image.Image:
    image = Image.new("RGBA", size, (*CHECKER_LIGHT, 255))
    draw = ImageDraw.Draw(image)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if (x // cell + y // cell) % 2:
                draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(*CHECKER_DARK, 255))
    return image


def on_background(frame: Image.Image, scale: float, dark: bool, style: PreviewStyle = PIXEL_ART) -> Image.Image:
    big = style.resize(frame.convert("RGBA"), scale)
    cell = max(1, round(CHECKER_CELL * scale))
    base = Image.new("RGBA", big.size, (*DARK_BACKGROUND, 255)) if dark else checker(big.size, cell)
    base.alpha_composite(big)
    return base


def _font() -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    # 名前は英数字なので Pillow 内蔵のフォントで足りる(和文フォントの有無に左右されない)
    return ImageFont.load_default(LABEL_FONT_SIZE)


def _row_size(row: PreviewRow) -> tuple[int, int]:
    return (max(frame.width for frame in row.frames), max(frame.height for frame in row.frames))


def _row_heights(rows: list[PreviewRow], scale: float, style: PreviewStyle) -> list[int]:
    """各段の高さ。ドット絵は全段を一番高い段にそろえる."""
    heights = [round(_row_size(row)[1] * style.fitted(_row_size(row), scale)) for row in rows]
    return heights if style.fit_each_row else [max(heights)] * len(rows)


def contact_sheet(rows: list[PreviewRow], scale: float, style: PreviewStyle = PIXEL_ART) -> Image.Image:
    """1段 = 1行のコマ。左に明るい市松模様、右に暗い下地で同じコマを並べる."""
    scales = [style.fitted(_row_size(row), scale) for row in rows]
    cell_w = max(round(_row_size(row)[0] * row_scale) for row, row_scale in zip(rows, scales))
    heights = _row_heights(rows, scale, style)
    columns = max(len(row.frames) for row in rows)
    half = columns * (cell_w + GAP)
    font = _font()
    # 長い名前でもラベルが絵に重ならないよう、いちばん長いラベルに合わせる
    label_width = max(MIN_LABEL_WIDTH, max(round(font.getlength(row.label)) for row in rows) + GAP * 2)
    width = label_width + half * 2 + GAP
    height = GAP + sum(h + GAP for h in heights)
    page = Image.new("RGBA", (width, height), (*PAGE_BACKGROUND, 255))
    draw = ImageDraw.Draw(page)
    y = GAP
    for row, row_scale, row_height in zip(rows, scales, heights):
        draw.text((GAP, y), row.label, font=font, fill=TEXT_COLOR)
        for column, frame in enumerate(row.frames):
            for side, dark in enumerate((False, True)):
                x = label_width + side * half + column * (cell_w + GAP)
                page.alpha_composite(on_background(frame, row_scale, dark, style), (x, y))
        y += row_height + GAP
    return page


def tile_preview(image: Image.Image) -> Image.Image:
    """つながる1枚絵を 2×2 に並べる(継ぎ目の確認)."""
    tiled = Image.new(image.mode, (image.width * TILE_REPEAT, image.height * TILE_REPEAT))
    for gx in range(TILE_REPEAT):
        for gy in range(TILE_REPEAT):
            tiled.paste(image, (gx * image.width, gy * image.height))
    return tiled


def fit_scale(rows: list[PreviewRow], scale: int) -> int:
    """一覧 PNG が大きくなりすぎない倍率(大きな1枚絵は拡大しない)."""
    columns = max(len(row.frames) for row in rows)
    frame_w = max(frame.width for row in rows for frame in row.frames)
    frame_h = max(frame.height for row in rows for frame in row.frames)
    scale = max(1, min(scale, MAX_CELL_SIDE // max(frame_w, frame_h)))
    while scale > 1 and max(columns * 2 * frame_w * scale, len(rows) * frame_h * scale) > MAX_PREVIEW_SIDE:
        scale -= 1
    return scale


def group_scale(rows: list[PreviewRow], scale: float, style: PreviewStyle) -> tuple[float, bool]:
    """組の一覧 PNG の倍率と、1枚にまとめてよいか(だめならシートごとに分ける)."""
    if style.fit_each_row:
        # 段ごとに縮めるので倍率はそのまま。縦に長くなりすぎるときだけ分ける
        return scale, GAP + sum(h + GAP for h in _row_heights(rows, scale, style)) <= MAX_PREVIEW_SIDE
    fitted = fit_scale(rows, int(scale))
    return fitted, fitted >= min(MIN_PREVIEW_SCALE, scale)


def save_gif(rows: list[list[Image.Image]], fps: int, scale: float, path: Path, style: PreviewStyle = PIXEL_ART) -> None:
    """コマ送りの GIF。行(向き)が複数あるシートは、同じコマの全行を横に並べた1枚を1コマにする."""
    images = []
    for index in range(len(rows[0])):
        frames = [row[index] for row in rows]
        width, height = frames[0].size
        strip = Image.new("RGBA", (width * len(frames), height), (0, 0, 0, 0))
        for column, frame in enumerate(frames):
            strip.paste(frame.convert("RGBA"), (column * width, 0))
        images.append(on_background(strip, style.fitted(strip.size, scale), dark=False, style=style).convert("RGB"))
    images[0].save(path, save_all=True, append_images=images[1:], duration=MS_PER_SECOND // preview_fps(fps), loop=0)


def preview_html(entries: list[tuple[Sheet, Path]], html_path: Path, scale: float, title: str, style: PreviewStyle = PIXEL_ART) -> str:
    """シートを行ごとに CSS の steps() で再生するページ。entries は (シート, 書き出した PNG のパス)."""
    css: list[str] = []
    sections: list[str] = []
    for sheet_index, (sheet, image_path) in enumerate(entries):
        sheet_scale = style.fitted(sheet.frame_size, scale)
        width, height = (round(side * sheet_scale) for side in sheet.frame_size)
        total_w, total_h = width * sheet.frame_count, height * sheet.rows
        url = Path(os.path.relpath(image_path, html_path.parent)).as_posix()
        seconds = sheet.frame_count / preview_fps(sheet.fps)
        cells: list[str] = []
        for row in range(sheet.rows):
            name = f"s{sheet_index}r{row}"
            y = row * height
            css.append(
                f".{name}{{width:{width}px;height:{height}px;background-image:url({url});"
                f"background-size:{total_w}px {total_h}px;background-position:0 -{y}px;"
                f"animation:{name} {seconds:.3f}s steps({sheet.frame_count}) infinite}}"
                f"@keyframes {name}{{from{{background-position:0 -{y}px}}to{{background-position:-{total_w}px -{y}px}}}}"
            )
            caption = f"<figcaption>{sheet.row_label(row)}</figcaption>" if sheet.rows > 1 else ""
            cells.append(f'<figure><div class="sp {name}"></div>{caption}</figure>')
        loop = "ループ" if sheet.loop else "1回"
        sections.append(
            f"<section><h2>{sheet.name}</h2><p>{sheet.frame_count}コマ × {sheet.rows}行 / {sheet.fps or '-'} fps / {loop}"
            f"{slow_note(sheet.fps)}</p>"
            f'<div class="row">{"".join(cells)}</div></section>'
        )
    css_text = (
        "body{margin:0;background:#f4f4f6;color:#28283a;font-family:'Hiragino Sans',sans-serif}"
        "main{max-width:1200px;margin:0 auto;padding:24px 16px 48px}"
        "h1{font-size:22px}h2{font-size:15px;margin:20px 0 4px}p{font-size:12px;color:#6e6e7c;margin:0 0 6px}"
        ".row{display:flex;flex-wrap:wrap;gap:8px}figure{margin:0}figcaption{font-size:11px;color:#6e6e7c;text-align:center}"
        ".sp{background-repeat:no-repeat;" + style.css_rendering + "background-color:#ecedf2;outline:1px solid #d6dae2}"
        "@media (prefers-reduced-motion:reduce){.sp{animation:none!important}}" + "".join(css)
    )
    return (
        '<!doctype html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title}</title>\n<style>{css_text}</style>\n</head>\n<body>\n<main>\n"
        f"<h1>{title}(×{scale:g})</h1>\n" + "\n".join(sections) + "\n</main>\n</body>\n</html>\n"
    )
