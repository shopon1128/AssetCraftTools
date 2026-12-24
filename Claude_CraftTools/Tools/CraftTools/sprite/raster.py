"""ドットを塗る土台: 1コマのキャンバス・縁の影・線・ディザ・文字列の絵・色キーの合成.

MyRogueTD の Canvas、MyPlatformer の SpriteCanvas、GRADIENT の Canvas を1つにしたもの。
画素に入れる「色」は何でもよい(色キーの1文字でも、RGB の組でも)。最後に to_image で実際の色に直す。
- 色キー + パレット: パレットを差し替えるだけで色違い(属性の色替えなど)を作れる。影の色もキーで明示する。
  半透明の色は重ね塗り(blend)で「下のキー|上のキー」と記録し、key_resolver が書き出しのときに合成する
- RGB: 形のデータ(shapes.py)から影・明るい縁の色を自動で作る(MyRogueTD の方式)

座標: 左上が (0, 0)、x は右、y は下が正。
キャンバスに offset を付けると、描く座標(put・get・stamp・outline・paint・blend)は「キャンバスの (x + ox, y + oy)」に置かれる。
大きさの違うキャンバス(キャラより大きいエフェクト)で、足元の位置をキャラの絵とそろえるため(GRADIENT)。
全体にかかる操作(add の部品・outline_silhouette・restyle・pixels・to_image)はキャンバスの座標のまま。
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from pathlib import Path
from typing import Generic, TypeVar

from PIL import Image

from image.color import Rgba, css_to_rgba

C = TypeVar("C", bound=Hashable)  # 画素に入れる色(色キーの文字列・RGB の組など)

Point = tuple[float, float]
Pixel = tuple[int, int]
Mask = set[Pixel]
Rows = list[str]  # 文字列で描いた小さな絵(1文字 = 1ピクセル)
Bounds = tuple[int, int, int, int]  # (x0, y0, x1, y1)。x1・y1 は含まない

TRANSPARENT_KEY = "."  # 文字列の絵で、透明を表す文字
COMMENT_PREFIX = "#"  # 文字列の絵のファイルで、コメントの行
LAYER_SEP = "|"  # 半透明の色を重ね塗りした画素で、重なった色キーをつなぐ記号
NEIGHBORS_4: tuple[Pixel, ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))  # 8近傍だと角が埋まって線が太く見える
# 光が左上から当たるときの、影を付ける縁(右と下)と明るくする縁(左と上)の向き(GRADIENT)
TOP_LEFT_SHADE_STEPS: tuple[Pixel, ...] = ((1, 0), (0, 1))
TOP_LEFT_LIGHT_STEPS: tuple[Pixel, ...] = ((-1, 0), (0, -1))
DITHER_CENTER = 0.5  # ディザのしきい値を、マスの中央に置く(0〜15 → 0.5/16〜15.5/16)

# 4×4 の組織的ディザの順番。隣り合う画素がまとめて選ばれないように散らしてある。乱数を使わないので毎回同じ絵になる
BAYER_4: tuple[tuple[int, ...], ...] = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)
BAYER_LEVELS = 16


def bayer_level(x: int, y: int) -> float:
    """この画素のディザのしきい値(0〜15/16)."""
    return BAYER_4[y % 4][x % 4] / BAYER_LEVELS


def dither(x: int, y: int, ratio: float) -> bool:
    """この画素で2色目を使うか。ratio(0〜1)が大きいほど2色目の割合が増える(2色を規則的に混ぜて中間色に見せる)."""
    return (BAYER_4[y % 4][x % 4] + DITHER_CENTER) / BAYER_LEVELS < ratio


# 整数の組を 0〜1 の値に混ぜる定数(MagicDungeon で追加)。掛けて右へずらし、近い整数どうしの値を散らす
_HASH_PRIMES = (73856093, 19349663, 83492791)
_HASH_MULT = 0x5BD1E995
_HASH_SHIFT_1, _HASH_SHIFT_2 = 13, 15
_HASH_MASK = 0xFFFF
_UINT32 = 0xFFFFFFFF


def hash01(a: int, b: int = 0, seed: int = 0) -> float:
    """整数の組から決まる 0〜1 の値。乱数を使わないので、何度書き出しても同じ絵になる(霧散・崩れ・骨のカタカタ)."""
    h = (a * _HASH_PRIMES[0]) ^ (b * _HASH_PRIMES[1]) ^ (seed * _HASH_PRIMES[2])
    h &= _UINT32
    h ^= h >> _HASH_SHIFT_1
    h = (h * _HASH_MULT) & _UINT32
    h ^= h >> _HASH_SHIFT_2
    return (h & _HASH_MASK) / _HASH_MASK


class Canvas(Generic[C]):
    """1コマのドット。後から置いた画素が手前になる."""

    def __init__(self, size: tuple[int, int], offset: Pixel = (0, 0)) -> None:
        self._size = size
        self._offset = offset
        self._pixels: dict[Pixel, C] = {}

    @property
    def size(self) -> tuple[int, int]:
        return self._size

    def inside(self, x: int, y: int) -> bool:
        """キャンバスの座標 (x, y) がキャンバスの中か."""
        width, height = self._size
        return 0 <= x < width and 0 <= y < height

    def bounds(self) -> Bounds:
        """キャンバスが覆う範囲(描く座標の x0, y0, x1, y1。x1・y1 は含まない)."""
        ox, oy = self._offset
        width, height = self._size
        return (-ox, -oy, width - ox, height - oy)

    def put(self, x: int, y: int, color: C) -> None:
        """描く座標 (x, y) を1画素塗る。キャンバスの外は捨てる."""
        cx, cy = x + self._offset[0], y + self._offset[1]
        if self.inside(cx, cy):
            self._pixels[(cx, cy)] = color

    def get(self, x: int, y: int) -> C | None:
        return self._pixels.get((x + self._offset[0], y + self._offset[1]))

    def pixels(self) -> dict[Pixel, C]:
        """塗った画素(キャンバスの座標 → 色)."""
        return dict(self._pixels)

    def add(self, part: dict[Pixel, C], separator: C | None = None) -> None:
        """部品(キャンバスの座標 → 色)を重ねる.

        separator を渡すと、下にある絵と接する所(部品の外側1画素のうち、もう塗られている画素)をその色にする。
        手前の腕が同じ色の胴に埋もれないよう、部品の境目を線で見せるため(MyRogueTD・MyPlatformer)。
        """
        if separator is not None:
            for x, y in part:
                for dx, dy in NEIGHBORS_4:
                    neighbor = (x + dx, y + dy)
                    if neighbor in self._pixels and neighbor not in part:
                        self._pixels[neighbor] = separator
        for (x, y), color in part.items():
            if self.inside(x, y):
                self._pixels[(x, y)] = color

    def outline(self, mask: Mask, color: C, onto: set[C] | None = None, skip: set[C] | None = None) -> None:
        """マスク(描く座標)の外周1画素に輪郭を描く(GRADIENT).

        onto を渡すと、その色の画素にだけ描く(前髪と顔の境目だけに線を引く、など)。
        skip を渡すと、その色の画素には描かない(同じ素材どうしの継ぎ目に線を出さない、など)。
        部品を塗る前に描くと、輪郭が背後の部品との境目になる。
        """
        for x, y in mask:
            for dx, dy in NEIGHBORS_4:
                nx, ny = x + dx, y + dy
                if (nx, ny) in mask:
                    continue
                current = self.get(nx, ny)
                if onto is not None and current not in onto:
                    continue
                if skip is not None and current in skip:
                    continue
                self.put(nx, ny, color)

    def paint(self, mask: Mask, fill: C, shade: C | None = None, light: C | None = None, edge_of: Mask | None = None) -> None:
        """マスク(描く座標)を塗る。光は左上から当たる想定で、右と下の縁を影、左と上の縁を明るくする(GRADIENT).

        edge_of を渡すと、縁の判定をそのマスクで行う(部品の一部だけ色を変えるとき用)。
        """
        painted = edge_paint(mask, fill, shade, light, TOP_LEFT_SHADE_STEPS, TOP_LEFT_LIGHT_STEPS, edge_of)
        for (x, y), color in painted.items():
            self.put(x, y, color)

    def blend(self: Canvas[str], mask: Mask, color: Callable[[int, int], str]) -> None:
        """半透明の色キーを重ね塗りする。下の色の上に重ねたことを「下|上」と記録し、書き出し(key_resolver)で合成する.

        1画素1色の上書きでは、ガラスのように下が透けて見える表現ができないため(GRADIENT の LESSONS)。
        color は画素の位置ごとの色キー(グラデーションに使う)。色キーのキャンバスだけで使える。
        """
        for x, y in mask:
            under = self.get(x, y)
            key = color(x, y)
            self.put(x, y, key if under is None else under + LAYER_SEP + key)

    def outline_silhouette(self, color: C) -> None:
        """全体の外周(塗られていない画素のうち、塗られた画素と接するもの)を color にする。背景から浮かせるため."""
        width, height = self._size
        edge = [
            (x, y)
            for x in range(width)
            for y in range(height)
            if (x, y) not in self._pixels and any((x + dx, y + dy) in self._pixels for dx, dy in NEIGHBORS_4)
        ]
        for pixel in edge:
            self._pixels[pixel] = color

    def stamp(self, x: int, y: int, rows: Rows) -> None:
        """文字列の絵を、左上を (x, y) に合わせて置く(文字がそのまま色キーになる)."""
        for dy, row in enumerate(rows):
            for dx, key in enumerate(row):
                if key != TRANSPARENT_KEY:
                    self.put(x + dx, y + dy, key)  # type: ignore[arg-type]

    def restyle(self, shift_y: int, silhouette: C | None, dissolve: float, keep: C) -> None:
        """描き終えた絵を、上下にずらす・1色で塗る・網目状に消す(登場と退場の表現。MyRogueTD).

        keep の色(輪郭線)は1色で塗らずに残す。1色で塗りつぶすと、明るい背景の上で形が見えなくなるため。
        """
        restyled: dict[Pixel, C] = {}
        for (x, y), color in self._pixels.items():
            # 消す割合がしきい値より大きい所から消す
            if bayer_level(x, y) < dissolve:
                continue
            restyled[(x, y + shift_y)] = silhouette if silhouette is not None and color != keep else color
        self._pixels = {(x, y): c for (x, y), c in restyled.items() if self.inside(x, y)}

    # ---- 退場の表現(MagicDungeon で追加)。どれも描き終えた絵の画素を動かす ----
    # 共通の網目状の消え方(restyle の dissolve)だけだと、どの種族も同じ死に方になるため

    @property
    def offset(self) -> Pixel:
        """描く座標からキャンバスの座標へのずれ."""
        return self._offset

    def painted_mask(self) -> Mask:
        """塗った画素(描く座標)。別のキャンバスに描いた形を重ねるときに使う(残像)."""
        ox, oy = self._offset
        return {(x - ox, y - oy) for x, y in self._pixels}

    def disperse(self, progress: float, rise: float, spread: float, color: C | None, seed: int = 0, start_spread: float = 0.6) -> None:
        """霧散: 画素がばらばらの時刻に浮き上がり、横へ流れながら消える(影・魔力の体).

        progress(0〜1)が全体の進み具合。各画素は start_spread までのどこかで動き出し、そこから消えるまで
        rise 画素だけ上(負なら下)へ、最大 spread 画素だけ横へ動く。動き出した画素は color にする(None なら元の色)。
        """
        moved: dict[Pixel, C] = {}
        for (x, y), c in self._pixels.items():
            start = hash01(x, y, seed) * start_spread
            local = (progress - start) / (1.0 - start_spread) if progress > start else 0.0
            if local >= 1.0:
                continue
            drift = hash01(y, x, seed + 1) * 2.0 - 1.0
            nx = x + round(spread * drift * local)
            ny = y - round(rise * local * (0.5 + 0.5 * hash01(x, y, seed + 2)))
            if local > 0.0 and bayer_level(x, y) < local * local:
                continue
            moved[(nx, ny)] = color if (color is not None and local > 0.0) else c
        self._pixels = {p: c for p, c in moved.items() if self.inside(*p)}

    def crumble(self, progress: float, block: int, floor_y: float, fall: float, spread: float, seed: int = 0, fade_from: float = 0.7) -> None:
        """崩れ: block 画素四方の塊ごとに、ばらばらの時刻に横へ飛び、落ちて床(描く座標の高さ floor_y)に積もる(岩・骨).

        落ちる量は進み具合の2乗(重力)で、最大 fall 画素。fade_from から先は網目状に消えていく。
        """
        ox, oy = self._offset
        floor = floor_y + oy
        moved: dict[Pixel, C] = {}
        for (x, y), c in self._pixels.items():
            bx, by = x // block, y // block
            start = hash01(bx, by, seed) * 0.4
            local = max(0.0, min(1.0, (progress - start) / (1.0 - start)))
            dx = round(spread * (hash01(by, bx, seed + 1) * 2.0 - 1.0) * local)
            dy = round(fall * local * local)
            ny = min(y + dy, round(floor) - (by % 2))
            if progress > fade_from and bayer_level(x, y) < (progress - fade_from) / (1.0 - fade_from):
                continue
            moved[(x + dx, max(y, ny) if dy > 0 else y)] = c
        self._pixels = {p: c for p, c in moved.items() if self.inside(*p)}

    def to_image(self, resolve: Callable[[C], tuple[int, ...]]) -> Image.Image:
        """RGBA の画像にする。resolve は色 → (r, g, b, a)."""
        image = Image.new("RGBA", self._size, (0, 0, 0, 0))
        for pixel, color in self._pixels.items():
            image.putpixel(pixel, resolve(color))
        return image


def edge_paint(
    mask: Mask,
    fill: C,
    shade: C | None = None,
    light: C | None = None,
    shade_offsets: Iterable[Pixel] = (),
    light_offsets: Iterable[Pixel] = (),
    edge_of: Mask | None = None,
) -> dict[Pixel, C]:
    """マスクを塗る。光の反対側の縁を影の色、光の側の縁を明るい色にする(両方に当たる画素は影).

    「縁」= その向きに1つ(影の帯を太くするなら数段)ずらした画素が、形の外になる画素。
    光の向きは作品ごとに違う(GRADIENT は左上から、MyRogueTD は右上から)ので、ずらす向きを引数で受け取る。
    edge_of を渡すと、縁の判定をその形で行う(部品の一部だけ色を変えるとき)。
    """
    edge = mask if edge_of is None else edge_of
    shade_steps = tuple(shade_offsets) if shade is not None else ()
    light_steps = tuple(light_offsets) if light is not None else ()
    painted: dict[Pixel, C] = {}
    for x, y in mask:
        color = fill
        if any((x + dx, y + dy) not in edge for dx, dy in shade_steps):
            color = shade  # type: ignore[assignment]
        elif any((x + dx, y + dy) not in edge for dx, dy in light_steps):
            color = light  # type: ignore[assignment]
        painted[(x, y)] = color
    return painted


def parse_rows(text: str) -> Rows:
    """文字列で描いた絵(複数行の文字列)を行のリストにする。'#' で始まる行はコメントとして読み飛ばす."""
    return [line for line in text.split("\n") if not line.startswith(COMMENT_PREFIX)]


def load_rows(path: str | Path) -> Rows:
    """文字列で描いた絵のファイルを読む。'#' で始まる行はコメントとして読み飛ばす."""
    with open(path, encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f if not line.startswith(COMMENT_PREFIX)]


def key_resolver(palette: dict[str, str]) -> Callable[[str], Rgba]:
    """色キー → RGBA。パレットの値は CSS の色(#rrggbb か rgba(r,g,b,a))。

    重ね塗りした画素(「下|上」)は、下から順にアルファ合成する。組み合わせごとに覚えておく(同じ計算を繰り返さない)。
    """
    base = {key: css_to_rgba(value) for key, value in palette.items()}
    cache: dict[str, Rgba] = {}

    def resolve(key: str) -> Rgba:
        if key not in cache:
            layers = key.split(LAYER_SEP)
            missing = [layer for layer in layers if layer not in base]
            if missing:
                raise KeyError(f"パレットに色キー {missing} が無い")
            cache[key] = composite([base[layer] for layer in layers])
        return cache[key]

    return resolve


def composite(layers: list[Rgba]) -> Rgba:
    """色を下から順にアルファ合成する(上の色の不透明度で重ねる)."""
    r, g, b, a = (c / 255 for c in layers[0])
    for top in layers[1:]:
        tr, tg, tb, ta = (c / 255 for c in top)
        out_a = ta + a * (1 - ta)
        r = (tr * ta + r * a * (1 - ta)) / out_a
        g = (tg * ta + g * a * (1 - ta)) / out_a
        b = (tb * ta + b * a * (1 - ta)) / out_a
        a = out_a
    return (round(r * 255), round(g * 255), round(b * 255), round(a * 255))


def merge(parts: Iterable[dict[Pixel, C]]) -> dict[Pixel, C]:
    """同じ部品の中の形どうしを、境目の線なしでまとめる(後のものが手前)."""
    merged: dict[Pixel, C] = {}
    for part in parts:
        merged.update(part)
    return merged


def bresenham_line(start: Pixel, end: Pixel) -> list[Pixel]:
    """2点を結ぶ、端点を含む画素の列(1画素の太さの線)."""
    x0, y0 = start
    x1, y1 = end
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    points: list[Pixel] = []
    while True:
        points.append((x0, y0))
        if x0 == x1 and y0 == y1:
            return points
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy
