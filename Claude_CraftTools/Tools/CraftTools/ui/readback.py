"""定義に固有の検証(ui_defs.py の VERIFY)で使う、書き出したファイルの読み直しと画素の判定.

検証はメモリ上の画像ではなく、Unity が読むファイルを見る(PandoraJack の build_cards・build_ui の方針)。
不合格は ValueError で知らせる(image/export.py が受け取って、入口の不合格にする)。
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from image.color import Color

PNG_SUFFIX = ".png"


def open_output(path: Path, size: tuple[int, int]) -> Image.Image:
    """書き出した PNG を読み直す。大きさが size でないか、RGBA でなければ止める."""
    path = Path(path)
    if path.suffix != PNG_SUFFIX:
        path = path.with_name(path.name + PNG_SUFFIX)
    if not path.is_file():
        raise ValueError(f"{path.stem}: {path} が無い")
    with Image.open(path) as opened:
        image = opened.copy()
    if image.size != tuple(size) or image.mode != "RGBA":
        raise ValueError(f"{path.stem}: {image.size} {image.mode}(期待は {tuple(size)} RGBA)")
    return image


def edge_alpha_max(image: Image.Image) -> int:
    """画像の四辺の画素の不透明度の最大値。0 なら形が縁に触れていない(粒の四角い輪郭が見えない・文字が切れていない)."""
    alpha = image.getchannel("A") if image.mode == "RGBA" else image
    w, h = alpha.size
    edge = [alpha.getpixel((x, y)) for x in range(w) for y in (0, h - 1)]
    edge += [alpha.getpixel((x, y)) for y in range(h) for x in (0, w - 1)]
    return max(edge)


def colors_close(pixel: tuple[int, ...], color: Color, tolerance: int) -> bool:
    """画素の RGB が color から各成分 tolerance 以内か(縮小で縁の色がにじむぶんを見込んで比べる)."""
    return all(abs(p - c) <= tolerance for p, c in zip(pixel[:3], color))
