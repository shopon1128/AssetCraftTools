"""確認用の見本: パネルを画面の中身の代わりのグラデーションに重ねた絵・砂嵐を並べた絵・空の継ぎ目(Unity には取り込まない).

パネルは画面の中身の上に重ねて初めて見え方が分かる(単体では、ほとんど透明な黒い枠にしか見えない)。
砂嵐は縦横に繰り返して貼るので、並べて継ぎ目が見えないかを見る。空は左右の端がつながる(スカイボックスの後ろ側)ので、
継ぎ目を中央へ回して見る。
受け取った画像は書き換えない(ui_defs.py で cache して使い回しているため)。
"""

from __future__ import annotations

from PIL import Image
from ui_api import Frame, UnitColor

BYTE_MAX = 255  # 0〜1 の色を、画像の 8 ビットの値に直す
GradientColors = tuple[UnitColor, UnitColor]  # 上の色・下の色


def vertical_gradient(size: tuple[int, int], colors: GradientColors) -> Image.Image:
    """上から下へ色が変わる不透明な画像(画面の中身の代わり)."""
    width, height = size
    top, bottom = colors
    column = Image.new("RGBA", (1, height))
    for y in range(height):
        rate = y / max(height - 1, 1)
        column.putpixel((0, y), (*(round(BYTE_MAX * (t + (b - t) * rate)) for t, b in zip(top, bottom)), BYTE_MAX))
    return column.resize(size, Image.Resampling.NEAREST)


def panel_scene(panel: Frame, colors: GradientColors) -> Frame:
    """パネルを、画面の中身の代わりのグラデーションの上に重ねる(Unity の Canvas の一番手前に置いたのと同じ)."""
    return Image.alpha_composite(vertical_gradient(panel.size, colors), panel)


def seam_view(sky: Frame, size: tuple[int, int]) -> Frame:
    """パノラマの左右の継ぎ目(経度 ±π)を中央へ回し、地平線のまわりを size だけ切り出す(継ぎ目に段が無いかを見る)."""
    width, height = sky.size
    half = width // 2
    rolled = Image.new(sky.mode, sky.size)
    rolled.paste(sky.crop((half, 0, width, height)), (0, 0))
    rolled.paste(sky.crop((0, 0, half, height)), (width - half, 0))
    crop_w, crop_h = size
    left, top = (width - crop_w) // 2, (height - crop_h) // 2
    return rolled.crop((left, top, left + crop_w, top + crop_h))


def noise_tiled(noise: Frame, tiles: int) -> Frame:
    """砂嵐を縦横に tiles 回ずつ並べる."""
    width, height = noise.size
    out = Image.new("RGBA", (width * tiles, height * tiles))
    for ty in range(tiles):
        for tx in range(tiles):
            out.paste(noise, (tx * width, ty * height))
    return out
