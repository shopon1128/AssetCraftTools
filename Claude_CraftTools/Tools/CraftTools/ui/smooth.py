"""滑らかな絵(UI・カード)を描くときの共通処理.

PandoraJack の作り方: 出力の数倍の大きさで描いてから LANCZOS で縮める(図形の縁を滑らかにするため)。
位置と大きさは画像の幅・高さに対する割合で持つ(解像度を変えても形が崩れないように)。割合の扱いは作品ごとに違うので、
ここには置かず手本(samples/pandorajack_ui)に置く。
"""

from __future__ import annotations

from collections.abc import Callable

from PIL import Image

from image.color import BYTE_MAX, Color
from image.sheet import Frame, MetaValue, Sheet


def shrink(large: Image.Image, size: tuple[int, int]) -> Image.Image:
    """大きく描いた画像を縮める。不透明度を掛けた状態(RGBa)で縮め、透明部分の色(黒)が縁ににじまないようにする."""
    return large.convert("RGBa").resize(size, Image.Resampling.LANCZOS).convert("RGBA")


def tinted(image: Image.Image, color: Color, alpha: float) -> Image.Image:
    """白い部品に色を掛け、不透明度を alpha 倍にする(Unity の Image の color と同じ掛け方。確認用の見本で使う)."""
    r, g, b, a = image.split()
    return Image.merge(
        "RGBA",
        (
            r.point(lambda v: v * color[0] // BYTE_MAX),
            g.point(lambda v: v * color[1] // BYTE_MAX),
            b.point(lambda v: v * color[2] // BYTE_MAX),
            a.point(lambda v: int(v * alpha)),
        ),
    )


def nine_slice(image: Image.Image, border: int, size: tuple[int, int]) -> Image.Image:
    """Unity の Image(Image Type = Sliced)と同じく、四隅はそのまま、辺は一方向だけ、真ん中は両方向に伸ばす.

    枠の画像は、border より内側に飾りを入れない(伸ばされて形が崩れるため)。確認用の見本で、伸ばしたときの見た目を見る。
    """
    w, h = image.size
    out_w, out_h = size
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    xs = [(0, border, 0, border), (border, w - border, border, out_w - border), (w - border, w, out_w - border, out_w)]
    ys = [(0, border, 0, border), (border, h - border, border, out_h - border), (h - border, h, out_h - border, out_h)]
    for sx0, sx1, dx0, dx1 in xs:
        for sy0, sy1, dy0, dy1 in ys:
            piece = image.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.Resampling.NEAREST)
            out.paste(piece, (dx0, dy0))
    return out


# 9スライスの縁の幅を書く一覧(ui.json)のキー。Unity の取り込み(Sprite の Border)が読む名前なので、ここでだけ決める
SLICE_BORDER_KEY = "sliceBorder"
SLICE_SIDES = 4  # 縁の幅の並び: 左・下・右・上(Unity の Sprite.border と同じ順)


def still(
    name: str,
    size: tuple[int, int],
    make: Callable[[], Frame],
    group: str = "",
    meta: dict[str, MetaValue] | None = None,
    preview_only: bool = False,
    pivot: tuple[int, int] | None = None,
    slice_border: int | tuple[int, int, int, int] | None = None,
) -> Sheet:
    """1枚絵(1行1コマ)のシート。UI の部品はほとんどがこの形.

    make は引数なしで画像を返す関数。確認用の見本で同じ部品を何度も使うなら、定義の側で functools.cache を掛ける。
    slice_border は 9スライスで伸ばさない縁の幅(px)。1つの数なら4辺とも同じ、4つなら左・下・右・上。
    一覧には常に4つの並びで書く(Unity の取り込みが辺ごとの値を読めるように)。
    """
    meta = dict(meta or {})
    if slice_border is not None:
        borders = [slice_border] * SLICE_SIDES if isinstance(slice_border, int) else list(slice_border)
        width, height = size
        if len(borders) != SLICE_SIDES or min(borders) < 1 or borders[0] + borders[2] >= width or borders[1] + borders[3] >= height:
            raise ValueError(f"{name}: slice_border {slice_border} が大きさ {size} に合わない(4辺とも 1 以上で、向かい合う縁の和が辺より小さい)")
        meta[SLICE_BORDER_KEY] = borders
    return Sheet(
        name=name,
        frame_size=size,
        frame_count=1,
        draw=lambda _row, _index: make(),
        group=group,
        meta=meta,
        preview_only=preview_only,
        pivot=pivot,
    )
