"""エフェクト(弾・当たったときの光・範囲・浮かぶ印)を RGBA で直接描く部品(MyRogueTD の effect_data).

キャラと違い、エフェクトは半透明の光や輪で描くので、色キーのキャンバスではなく Pillow の画像に直接描く。
座標は画素の中心ではなく Pillow の座標(左上の角が (0, 0))。丸めは移植元と同じ round。
- 光る点は「白い芯 + 線」で描き、面で塗らない(GRADIENT の LESSONS: 塗った円は平たい円盤に見える)
- 暗い背景の上の暗い色は見えない。闇の表現も背景より明るさで差をつける(GRADIENT の LESSONS)
"""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from image.color import WHITE, Color, with_alpha
from image.sheet import TRANSPARENT, Frame


def blank(width: int, height: int | None = None) -> Frame:
    """透明な1コマ(height を省くと正方形)."""
    return Image.new("RGBA", (width, width if height is None else height), TRANSPARENT)


def progress(count: int) -> list[float]:
    """コマごとの進み具合(最初のコマが 0、最後のコマが 1)."""
    return [i / max(1, count - 1) for i in range(count)]


def disc(img: Frame, cx: float, cy: float, r: float, color: Color, alpha: float = 1.0) -> None:
    if r <= 0:
        return
    ImageDraw.Draw(img).ellipse((round(cx - r), round(cy - r), round(cx + r), round(cy + r)), fill=with_alpha(color, alpha))


def ellipse(img: Frame, cx: float, cy: float, rx: float, ry: float, color: Color, alpha: float = 1.0) -> None:
    ImageDraw.Draw(img).ellipse((round(cx - rx), round(cy - ry), round(cx + rx), round(cy + ry)), fill=with_alpha(color, alpha))


def ring(img: Frame, cx: float, cy: float, r: float, width: int, color: Color, alpha: float = 1.0) -> None:
    if r <= 0 or width <= 0:
        return
    ImageDraw.Draw(img).ellipse(
        (round(cx - r), round(cy - r), round(cx + r), round(cy + r)), outline=with_alpha(color, alpha), width=width
    )


def arc(img: Frame, cx: float, cy: float, r: float, start: float, end: float, width: int, color: Color, alpha: float = 1.0) -> None:
    """円弧。角度は度で、0 = 右、時計回り."""
    if width <= 0:
        return
    ImageDraw.Draw(img).arc(
        (round(cx - r), round(cy - r), round(cx + r), round(cy + r)), start, end, fill=with_alpha(color, alpha), width=width
    )


def line(img: Frame, p0: tuple[float, float], p1: tuple[float, float], width: int, color: Color, alpha: float = 1.0) -> None:
    if width <= 0:
        return
    ImageDraw.Draw(img).line((round(p0[0]), round(p0[1]), round(p1[0]), round(p1[1])), fill=with_alpha(color, alpha), width=width)


def polygon(img: Frame, points: list[tuple[float, float]], color: Color, alpha: float = 1.0) -> None:
    ImageDraw.Draw(img).polygon([(round(x), round(y)) for x, y in points], fill=with_alpha(color, alpha))


def rect(img: Frame, x0: float, y0: float, x1: float, y1: float, color: Color, alpha: float = 1.0) -> None:
    """四角(x1・y1 の画素も含む)."""
    ImageDraw.Draw(img).rectangle((round(x0), round(y0), round(x1), round(y1)), fill=with_alpha(color, alpha))


def flip_vertical(img: Frame) -> Frame:
    """上下を反転した写し(上向きの印から下向きの印を作るなど)."""
    return img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def sparkle(img: Frame, cx: float, cy: float, r: float, color: Color, alpha: float = 1.0) -> None:
    """十字に光る点(真ん中は白)."""
    reach = max(1, round(r))
    line(img, (cx - reach, cy), (cx + reach, cy), 1, color, alpha)
    line(img, (cx, cy - reach), (cx, cy + reach), 1, color, alpha)
    img.putpixel((round(cx), round(cy)), with_alpha(WHITE, alpha))


def burst(
    img: Frame,
    cx: float,
    cy: float,
    inner: float,
    outer: float,
    count: int,
    width: int,
    color: Color,
    alpha: float = 1.0,
    offset: float = 0.0,
) -> None:
    """中心から外へ放射する count 本の線(offset はラジアン)."""
    for i in range(count):
        angle = offset + i * math.tau / count
        c, s = math.cos(angle), math.sin(angle)
        line(img, (cx + c * inner, cy + s * inner), (cx + c * outer, cy + s * outer), width, color, alpha)


def plus(img: Frame, cx: float, cy: float, r: int, thick: int, color: Color, outline: Color, alpha: float = 1.0) -> None:
    """回復などの「+」。outline の縁取りを付けて、どの背景でも読めるようにする."""
    draw = ImageDraw.Draw(img)
    for paint, grow in ((outline, 1), (color, 0)):
        h = thick // 2 + grow
        reach = r + grow
        draw.rectangle((round(cx - reach), round(cy - h), round(cx + reach), round(cy + h)), fill=with_alpha(paint, alpha))
        draw.rectangle((round(cx - h), round(cy - reach), round(cx + h), round(cy + reach)), fill=with_alpha(paint, alpha))
