"""目・肌・髪の絵。定義の形と色を画像に描く(Pillow。大きく描いて縮め、縁を滑らかにする)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from anime.curves import smooth
from anime.eyes import EyeTrace
from anime.uvmap import hair_angle, hair_z, skin_x

_OVER = 4        # 目の絵を何倍で描いてから縮めるか
_HAIR_OVER = 2   # 髪の絵は大きいので控えめにする
_IRIS_SOFT = 0.008       # 瞳の塗り分けの境のぼかし(絵の幅に対する比)
_WHITE_SCALE = 2         # 白目の絵の、なぞった1画素あたりの画素数
_WHITE_SOFT = 6          # 白目に落ちる影の境のぼかし(なぞった画素)
_BLOCK = 4               # 絵の辺をこの倍数にそろえる(Unity が絵を縮めてしまう単位。半端だと縮められない)
_FRINGE_REACH = 42.0     # 前髪の先の赤みが、正面から何度までかかるか

Ellipse = tuple[float, float, float, float]  # (中心の横, 中心の縦, 横の半径, 縦の半径)
Fade = tuple[str, str, float, float]         # 縦に移り変わる色: (元の色, 移る先の色, 移り始める高さ, 移り終える高さ)
Cheek = tuple[float, float, float, float, float]  # 頬の赤み: (x, 高さ, 横の半径, 縦の半径, 濃さ)


@dataclass(frozen=True)
class IrisPaint:
    """瞳の絵。位置は瞳の中心を 0、縁を 1 とする(横は目尻の側、縦は上が正)."""

    rim: Fade         # 縁
    inside: Ellipse   # 縁の内側
    fill: Fade        # 内側の地の色
    spots: Sequence[tuple[Ellipse, str]]  # 内側に、順に重ねる楕円(明るい段・瞳孔・ハイライト)


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i: i + 2], 16) for i in (1, 3, 5))


def _color(color: str) -> np.ndarray:
    return np.array(_rgb(color), dtype=float)


def _save(path: Path, image: np.ndarray) -> None:
    Image.fromarray(np.clip(image + 0.5, 0, 255).astype(np.uint8)).save(path)


def paint_iris(path: Path, paint: IrisPaint, size: int = 512) -> None:
    n = size * _OVER
    v = np.linspace(1.0, -1.0, n)[:, None, None]

    def sheet(fade: Fade) -> Image.Image:
        base, other, start, end = fade
        t = smooth((v - start) / (end - start))
        return Image.fromarray(np.broadcast_to(_color(base) * (1 - t) + _color(other) * t, (n, n, 3)).astype(np.uint8).copy())

    def box(shape: Ellipse) -> tuple[float, float, float, float]:
        cu, cv, ru, rv = shape
        return n * (cu - ru + 1) / 2, n * (1 - cv - rv) / 2, n * (cu + ru + 1) / 2, n * (1 - cv + rv) / 2

    image, inside, mask = sheet(paint.rim), sheet(paint.fill), Image.new("L", (n, n), 0)
    draw = ImageDraw.Draw(inside)
    for shape, color in paint.spots:
        draw.ellipse(box(shape), fill=_rgb(color))
    ImageDraw.Draw(mask).ellipse(box(paint.inside), fill=255)
    image.paste(inside, mask=mask)
    image.filter(ImageFilter.GaussianBlur(n * _IRIS_SOFT)).resize((size, size), Image.LANCZOS).save(path)


def paint_white(path: Path, trace: EyeTrace, colors: dict[str, str]) -> None:
    """白目。まつ毛の影が落ちる所だけ薄い紫."""
    low, high = trace.box
    scale = _WHITE_SCALE * _OVER
    w, h = (int(round(edge)) for edge in (high - low) * scale)
    image = Image.new("RGB", (w, h), _rgb(colors["white"]))
    ImageDraw.Draw(image).polygon([tuple(p) for p in (np.array(trace.shade) - low) * scale], fill=_rgb(colors["white_shade"]))
    size = tuple(round(edge / _OVER / _BLOCK) * _BLOCK for edge in (w, h))
    image.filter(ImageFilter.GaussianBlur(_WHITE_SOFT * scale / 2)).resize(size, Image.LANCZOS).save(path)


def _blob(size: int, cx: float, cz: float, rx: float, rz: float) -> np.ndarray:
    at = (np.arange(size) + 0.5) / size
    u, v = np.meshgrid(at, 1 - at)
    return smooth(1 - np.hypot((skin_x(u) - cx) / rx, (v - cz) / rz))


def paint_skin(path: Path, colors: dict[str, str], blush: Sequence[Cheek], flush: Sequence[Cheek], size: int = 1024) -> None:
    """肌。正面から投影した UV に、頬の赤み blush を薄く重ねる.

    flush は、照れなどの表情で足す赤みの範囲。色は塗らず、透明度へ「1 - 濃さ」で書く(強さは、描く側が表情ごとに変える)。
    """
    image, plain = np.ones((size, size, 3)) * _color(colors["skin"]), np.ones((size, size, 1))
    for spots, paint in ((blush, True), (flush, False)):
        for x, z, rx, rz, strength in spots:
            for side in (1, -1):
                m = _blob(size, x * side, z, rx, rz)[..., None] * strength
                if paint:
                    image = image * (1 - m) + _color(colors["blush"]) * m
                else:
                    plain = plain * (1 - m)
    _save(path, np.concatenate([image, plain * 255.0], axis=2))


def paint_hair(path: Path, colors: dict[str, str], marks: Sequence[tuple[np.ndarray, str]], fringe: tuple[float, float, float, float],
               size: tuple[int, int] = (4096, 2048)) -> None:
    """髪。横が角度(中央が正面)、縦が高さ(uvmap.hair_uv)。

    marks は (UV の多角形, 色) の並びで、順に重ねる(つや・影・細い線)。fringe は (濃さ, 赤みが始まる高さ, 一番濃い高さ, 消える高さ) で、
    前髪の先だけ肌の色が透けるように明るくする(設定画の前髪の先の赤み)。
    """
    w, h = size
    canvas = np.array([w, h]) * _HAIR_OVER
    layer = Image.new("RGB", tuple(canvas), _rgb(colors["hair"]))
    draw = ImageDraw.Draw(layer)
    for polygon, color in marks:
        draw.polygon([tuple(p) for p in np.stack([polygon[:, 0], 1 - polygon[:, 1]], axis=1) * canvas], fill=_rgb(color))
    image = np.asarray(layer.resize(size, Image.LANCZOS), dtype=float)
    strength, start, end, low = fringe
    height = hair_z(1 - (np.arange(h) + 0.5) / h)
    # 前髪の先より下では消す(残すと、頬の横まで垂れた横髪の先も赤くなる)
    down = (np.clip((start - height) / (start - end), 0, 1) * np.clip((height - low) / (end - low), 0, 1))[:, None]
    ahead = np.clip(1 - np.degrees(np.abs(hair_angle((np.arange(w) + 0.5) / w))) / _FRINGE_REACH, 0, 1)[None]
    m = (down * np.minimum(ahead * 2.2, 1) * strength)[..., None]
    _save(path, image * (1 - m) + _color(colors["hair_tip"]) * m)
