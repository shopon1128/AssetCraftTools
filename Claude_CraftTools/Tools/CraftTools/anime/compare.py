"""描いた絵を設定画と同じ縮尺で重ね、輪郭の重なりを測る."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from anime.sheet import SheetView

_PAPER = (249, 250, 254, 255)
_PAPER_STEP = 26    # 背景の紙の色から、これ以内の差なら背景とみなす(0〜255 の3色の最大差)
_GUIDE_REACH = 4    # 目安の横線の太さの半分(設定画の画素)
_GUIDE_DARK = 128   # 目安の横線の行でも、これより暗い所は人物の輪郭線とみなす(0〜255)
_FRAME_MARGIN = 0.06  # ポーズの絵の、まわりの余白(頭の高さに対する比)
_LABEL_SHARE = 18   # 絵の下に書く名前の大きさ(絵の高さの何分の1か)
_LABEL_COLOR = (60, 62, 90)
# 日本語の名前を書くフォント(ヒラギノ角ゴシック・メイリオ)。どれも無ければ、内蔵のフォントで英数字の名前だけを書く
_LABEL_FONTS = (("/System/Library/Fonts", "*W3.ttc"), ("C:/Windows/Fonts", "meiryo.ttc"))


def camera(name: str, view: SheetView, folder: Path, zoom: int, pitch: float = 0.0) -> dict:
    """設定画の切り抜きと、画素までそろう平行投影のカメラ。pitch は見下ろす角度(度。設定画に無い向きの確かめ用)."""
    x0, y0, x1, y1 = view.box
    return {
        "path": str(folder / f"render_{name}.png"), "yaw": view.yaw, "pitch": pitch, "roll": view.roll,
        "size": [(x1 - x0) * zoom, (y1 - y0) * zoom],
        "span": max(x1 - x0, y1 - y0) / view.head,
        "aim": [((x0 + x1) / 2 - view.center) / view.head, (view.chin - (y0 + y1) / 2) / view.head],
    }


def framed(name: str, points: np.ndarray, yaw: float, pitch: float, folder: Path, scale: float) -> dict:
    """立体の点がちょうど収まる枠の、平行投影のカメラ(設定画と重ならないポーズ用)。scale は、頭の高さを何画素で描くか."""
    turn, tilt = np.radians(yaw), np.radians(pitch)
    right = np.array([np.cos(turn), np.sin(turn), 0.0])
    up = np.array([-np.sin(turn) * np.sin(tilt), np.cos(turn) * np.sin(tilt), np.cos(tilt)])
    flat = points @ np.stack([right, up], axis=1)
    low, high = flat.min(axis=0) - _FRAME_MARGIN, flat.max(axis=0) + _FRAME_MARGIN
    size, middle = np.ceil((high - low) * scale), (low + high) / 2.0
    return {
        "path": str(folder / f"render_{name}.png"), "yaw": yaw, "pitch": pitch, "roll": 0.0, "size": size.astype(int).tolist(),
        "span": float(size.max() / scale), "aim": [float(middle[0]), float(middle[1] / np.cos(tilt))],
    }


def evened(views: Sequence[dict]) -> list[dict]:
    """どのカメラの枠も、縦横それぞれの一番大きい物にそろえる。描く大きさは変えない(framed で作ったカメラ用)."""
    size = [max(view["size"][axis] for view in views) for axis in (0, 1)]
    return [view | {"size": size, "span": view["span"] * max(size) / max(view["size"])} for view in views]


def silhouette(image: np.ndarray, guides: np.ndarray | None = None) -> np.ndarray:
    """外側の背景を除いた範囲。背景は画像の上と左右の縁からつながった紙の色(線で囲まれた白い所は中とみなす)。guides は目安の横線がある行."""
    paper = np.median(np.concatenate([image[:, :3].reshape(-1, 3), image[:, -3:].reshape(-1, 3)]), axis=0)
    light = np.abs(image.astype(float) - paper).max(axis=2) <= _PAPER_STEP
    if guides is not None:
        light[guides] |= image[guides].mean(axis=2) > _GUIDE_DARK
    labels, _ = ndimage.label(light)
    edge = set(labels[0]) | set(labels[:, 0]) | set(labels[:, -1])
    edge.discard(0)
    return ~np.isin(labels, list(edge))


def on_paper(render: Path) -> Image.Image:
    """描いた絵(背景は透明)を、設定画の紙の色の上に置く."""
    drawn = Image.open(render).convert("RGBA")
    paper = Image.new("RGBA", drawn.size, _PAPER)
    paper.alpha_composite(drawn)
    return paper.convert("RGB")


def side_by_side(renders: Sequence[Path], out: Path) -> None:
    """描いた絵を、上をそろえて横に並べ、1枚にする(設定画に無い向きや、部品だけの確かめ用)."""
    drawn = [on_paper(path) for path in renders]
    strip = Image.new("RGB", (sum(image.width for image in drawn), max(image.height for image in drawn)), _PAPER[:3])
    left = 0
    for image in drawn:
        strip.paste(image, (left, 0))
        left += image.width
    strip.save(out)


def _write(sheet: Image.Image, at: tuple[float, float], name: str, label: str, size: int) -> None:
    """名前を、at を中心にして書く。日本語のフォントが無ければ、英数字の名前 name だけを書く."""
    japanese = next((path for folder, pattern in _LABEL_FONTS for path in Path(folder).glob(pattern)), None)
    font = ImageFont.truetype(str(japanese), size) if japanese else ImageFont.load_default(size)
    ImageDraw.Draw(sheet).text(at, f"{label} {name}" if japanese else name, fill=_LABEL_COLOR, font=font, anchor="mm")


def labeled_grid(renders: Sequence[tuple[str, str, Path]], columns: int, out: Path) -> None:
    """同じ大きさの絵を、名前を付けて columns 枚ずつ折り返して並べ、1枚にする。renders は (英数字の名前, 日本語の名前, 絵)."""
    drawn = [on_paper(path) for *_, path in renders]
    width, height = drawn[0].size
    size = height // _LABEL_SHARE
    tall = height + size * 2
    sheet = Image.new("RGB", (width * columns, tall * -(-len(drawn) // columns)), _PAPER[:3])
    for number, ((name, label, _), image) in enumerate(zip(renders, drawn)):
        left, top = number % columns * width, number // columns * tall
        sheet.paste(image, (left, top))
        _write(sheet, (left + width / 2, top + height + size), name, label, size)
    sheet.save(out)


def paired(shots: Sequence[tuple[str, str, Image.Image | None, Path]], out: Path) -> None:
    """上の段に手本の絵、下の段に描いた絵を並べ、名前を付けて1枚にする。shots は (英数字の名前, 日本語の名前, 手本, 描いた絵)。手本は、描いた絵の高さに合わせる。無ければ上の段を空ける."""
    drawn = [on_paper(path) for *_, path in shots]
    likes = [like and like.resize((round(like.width * image.height / like.height), image.height), Image.LANCZOS) for (_, _, like, _), image in zip(shots, drawn)]
    widths, tall = [max(picture.width for picture in pair if picture) for pair in zip(likes, drawn)], max(image.height for image in drawn)
    size = tall // _LABEL_SHARE // 2
    sheet = Image.new("RGB", (sum(widths), tall * 2 + size * 2), _PAPER[:3])
    left = 0
    for (name, label, _, _), like, image, width in zip(shots, likes, drawn, widths):
        for picture, bottom in ((like, tall), (image, tall * 2)):
            if picture:
                sheet.paste(picture, (left + (width - picture.width) // 2, bottom - picture.height))
        _write(sheet, (left + width / 2, tall * 2 + size), name, label, size)
        left += width
    sheet.save(out)


def compare(root: Path, view: SheetView, render: Path, out: Path, zoom: int) -> float:
    """設定画・描いた絵・重ねた絵を横に並べて保存し、輪郭の重なり(IoU)を返す."""
    x0, y0, x1, y1 = view.box
    size = ((x1 - x0) * zoom, (y1 - y0) * zoom)
    sheet = Image.open(root / view.image).convert("RGB")
    if view.label is not None:
        sheet.paste(_PAPER[:3], view.label)
    a, b = np.asarray(sheet.crop(view.box).resize(size, Image.LANCZOS)), np.asarray(on_paper(render))
    row = (np.arange(size[1]) + 0.5) / zoom + y0
    guides = np.any([np.abs(row - at) <= _GUIDE_REACH for at in view.guides], axis=0) if view.guides else None
    ma, mb = silhouette(a, guides), silhouette(b)
    last = int((view.chin - view.floor * view.head - y0) * zoom)
    union = (ma | mb)[:last].sum()
    overlap = float((ma & mb)[:last].sum() / union) if union else 0.0
    # 重ねた絵: 設定画だけ = 赤、描いた絵だけ = 青、両方 = 灰色。線の位置も見えるよう、2枚の絵を薄く混ぜる
    tint = np.full(a.shape, 255.0)
    tint[ma & mb] = (225, 225, 225)
    tint[ma & ~mb] = (255, 120, 120)
    tint[~ma & mb] = (120, 150, 255)
    lines = np.minimum(a.astype(float) * [1.0, 0.55, 0.55] + [0, 90, 90], 255) * 0.5 + np.minimum(b.astype(float) * [0.55, 0.65, 1.0] + [90, 70, 0], 255) * 0.5
    mixed = np.where((ma | mb)[..., None], tint * 0.45 + lines * 0.55, 255)
    sheet_row = np.concatenate([a, b, mixed.astype(np.uint8)], axis=1)
    Image.fromarray(sheet_row).save(out)
    return overlap
