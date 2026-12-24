"""上下左右に並べてつながる背景(タイル)を描く部品(MyRogueTD の background_data).

部品を上下左右に1枚ぶんずらした位置にも描くので、端からはみ出した分が反対側の端に出る。
乱数は呼び出し側で種を固定した random.Random を渡す(何度書き出しても同じ絵にするため)。
継ぎ目は、確認用 PNG(2×2 に並べたもの)で見る。
"""

from __future__ import annotations

import random

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from image.color import Color

# ひびが曲がる確率と、進む向きの候補
CRACK_TURN_CHANCE = 0.3
CRACK_START_STEPS = ((1, 0), (0, 1), (1, 1), (1, -1))
CRACK_TURN_STEPS = ((1, 0), (0, 1), (1, 1), (1, -1), (-1, 1))
SCATTER_TRIES_PER_POINT = 30


class WrapCanvas:
    """端がつながるように描く正方形の1枚."""

    def __init__(self, size: int, base: Color) -> None:
        self.size = size
        self.image = Image.new("RGB", (size, size), base)
        self.draw = ImageDraw.Draw(self.image)
        self._offsets = (-size, 0, size)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, color: Color) -> None:
        for ox in self._offsets:
            for oy in self._offsets:
                x, y = cx + ox, cy + oy
                self.draw.ellipse((round(x - rx), round(y - ry), round(x + rx), round(y + ry)), fill=color)

    def polygon(self, points: list[tuple[float, float]], color: Color) -> None:
        for ox in self._offsets:
            for oy in self._offsets:
                self.draw.polygon([(round(x + ox), round(y + oy)) for x, y in points], fill=color)

    def rect(self, x0: float, y0: float, x1: float, y1: float, color: Color) -> None:
        for ox in self._offsets:
            for oy in self._offsets:
                self.draw.rectangle((round(x0 + ox), round(y0 + oy), round(x1 + ox), round(y1 + oy)), fill=color)

    def dot(self, x: int, y: int, color: Color) -> None:
        self.image.putpixel((x % self.size, y % self.size), color)


def speckle(canvas: WrapCanvas, rng: random.Random, colors: list[Color], count: int) -> None:
    """地面のざらつき。1px の点を散らす."""
    for _ in range(count):
        canvas.dot(rng.randrange(canvas.size), rng.randrange(canvas.size), rng.choice(colors))


def crack(canvas: WrapCanvas, rng: random.Random, color: Color, length: int) -> list[tuple[int, int]]:
    """地面のひび。斜めに折れながら伸びる 1px の線。通った点を返す."""
    x, y = rng.randrange(canvas.size), rng.randrange(canvas.size)
    dx, dy = rng.choice(CRACK_START_STEPS)
    points = []
    for _ in range(length):
        canvas.dot(x, y, color)
        points.append((x, y))
        if rng.random() < CRACK_TURN_CHANCE:
            dx, dy = rng.choice(CRACK_TURN_STEPS)
        x, y = x + dx, y + dy
    return points


def wrap_distance(size: int, a: tuple[float, float], b: tuple[float, float]) -> float:
    """端をまたいだときも含めた、2点の近いほうの距離."""
    dx = abs(a[0] - b[0])
    dy = abs(a[1] - b[1])
    dx, dy = min(dx, size - dx), min(dy, size - dy)
    return (dx * dx + dy * dy) ** 0.5


def scatter(size: int, rng: random.Random, count: int, min_gap: float) -> list[tuple[float, float]]:
    """重なりすぎないように点を散らす(端をまたいだ距離で比べる)。置けなければ count より少なくなる."""
    points: list[tuple[float, float]] = []
    for _ in range(count * SCATTER_TRIES_PER_POINT):
        if len(points) >= count:
            break
        x, y = rng.uniform(0, size), rng.uniform(0, size)
        if all(wrap_distance(size, (x, y), p) >= min_gap for p in points):
            points.append((x, y))
    return points


def subdue(image: Image.Image, saturation: float, contrast: float, brightness: float, blur_radius: float) -> Image.Image:
    """キャラやマップより目立たないように、彩度・コントラスト・明るさを落としてぼかす.

    ぼかしは端をまたいで効かせる(3×3 枚並べてからぼかし、真ん中を切り出す)ので、継ぎ目は出ない。
    """
    size = image.width
    image = ImageEnhance.Color(image).enhance(saturation)
    image = ImageEnhance.Contrast(image).enhance(contrast)
    image = ImageEnhance.Brightness(image).enhance(brightness)
    tiled = Image.new("RGB", (size * 3, size * 3))
    for gx in range(3):
        for gy in range(3):
            tiled.paste(image, (gx * size, gy * size))
    blurred = tiled.filter(ImageFilter.GaussianBlur(blur_radius))
    return blurred.crop((size, size, size * 2, size * 2))
