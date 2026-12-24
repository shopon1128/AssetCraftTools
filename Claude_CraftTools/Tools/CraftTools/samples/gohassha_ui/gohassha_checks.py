"""書き出したモニターの画像を**読み直して**検証する(ui_defs.py の VERIFY から呼ぶ).

値を変えたときに壊れやすく、画像を見ても気づきにくい約束を確かめる:
- パネルの外周はベゼルで塞がれている(画面の RenderTexture の四角い端が見えない)
- パネルの中央は、画面の中身を隠さない程度に薄い(暗がり・走査線・映り込みを濃くしすぎると、映像が読めなくなる)
- 四隅の枠は中央の画面にだけある
- 砂嵐は不透明な灰色(Unity で色を掛けずに RawImage に貼る)
不合格は ValueError(CraftTools が受け取り、[UI-NG] にする)。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from ui_api import open_output

import gohassha_draw as draw
import gohassha_sky_draw as sky_draw
import gohassha_sky_spec as sky_spec
import gohassha_spec as spec

OPAQUE_ALPHA = 255
# パネルの中央(縁の暗がりが届かない範囲)の不透明度の上限。spec の走査線・映り込み・つやを重ねた濃さに余裕を持たせた。
# 実際の値は VERIFY の報告の行に出る
MAX_SCREEN_ALPHA = 64
# 四隅の枠の上の画素の不透明度の下限(枠の濃さから、下の層との重なりの分を見込む)
MIN_BRACKET_ALPHA = 128
# 空の天頂の行(どの列もほぼ真上を向く)の色の幅の上限(8 ビットの値)。向きの割り当てがずれると、行に模様が出て大きくなる。
# Gohassha の元の4枚で測ると天頂の行は 0、地平線より上の中ほどの行は 47〜137 だった
MAX_ZENITH_RANGE = 4


def verify_panel(out_dir: Path, name: str) -> str:
    size = (spec.PANELS[name]["width"], spec.PANELS[name]["height"])
    image = open_output(out_dir / spec.MONITOR_DIR / name, size)
    alpha = np.asarray(image.getchannel("A"))
    width, height = size

    corners = [alpha[0, 0], alpha[0, -1], alpha[-1, 0], alpha[-1, -1]]
    edge_min = min(alpha[0].min(), alpha[-1].min(), alpha[:, 0].min(), alpha[:, -1].min())
    if edge_min != OPAQUE_ALPHA or min(corners) != OPAQUE_ALPHA:
        raise ValueError(f"{name}: 外周の不透明度の最小が {edge_min}(ベゼルで塞がれていない。画面の端が見える)")

    margin = spec.PANEL_STYLE["bezel_width"] + spec.PANEL_STYLE["vignette_width"]
    center = alpha[margin:height - margin, margin:width - margin]
    if center.max() > MAX_SCREEN_ALPHA:
        raise ValueError(f"{name}: 中央の不透明度の最大が {center.max()}(上限 {MAX_SCREEN_ALPHA}。画面の中身が隠れる)")

    x0, y0, x1, y1 = draw.bracket_boxes(width, height)[0]
    bracket_alpha = int(alpha[(y0 + y1) // 2, (x0 + x1) // 2])
    has_brackets = spec.PANELS[name]["brackets"]
    if has_brackets and bracket_alpha < MIN_BRACKET_ALPHA:
        raise ValueError(f"{name}: 四隅の枠の不透明度が {bracket_alpha}(下限 {MIN_BRACKET_ALPHA}。枠が見えない)")
    if not has_brackets and bracket_alpha >= MIN_BRACKET_ALPHA:
        raise ValueError(f"{name}: 枠の無いはずの画面の四隅に、不透明度 {bracket_alpha} の線がある")
    return f"{name}: 外周は不透明・中央の不透明度の最大 {center.max()}・四隅の枠 {'あり' if has_brackets else 'なし'}"


def verify_sky(out_dir: Path, name: str) -> str:
    """空のパノラマ: 大きさと RGB / 左右の継ぎ目に段が無い / 天頂の行がほぼ一様(向きの割り当てが正しい)."""
    sky = sky_draw.sky_settings(name)
    path = out_dir / sky_spec.SKY_DIR / f"{name}.png"
    if not path.is_file():
        raise ValueError(f"{name}: {path} が無い")
    with Image.open(path) as opened:
        image = opened.copy()
    if image.size != (sky["width"], sky["height"]) or image.mode != "RGB":
        raise ValueError(f"{name}: {image.size} {image.mode}(期待は {(sky['width'], sky['height'])} RGB)")
    pixels = np.asarray(image).astype(np.int32)

    # 継ぎ目(右端の列 → 左端の列)の色の差の平均が、画像の中の隣り合う列どうしの差の平均の最大を超えない。
    # 1画素の差の最大で比べると、雲や稜線の縁(1画素で 100 以上変わる)に埋もれて、継ぎ目全体の段を見逃す
    seam = float(np.abs(pixels[:, 0] - pixels[:, -1]).mean())
    inner = float(np.abs(np.diff(pixels, axis=1)).mean(axis=(0, 2)).max())
    if seam > inner:
        raise ValueError(f"{name}: 左右の継ぎ目の色の差の平均 {seam:.2f} が、隣り合う列の差の平均の最大 {inner:.2f} より大きい"
                         "(継ぎ目に段が出る)")

    # 天頂の行は、どの列もほぼ同じ向き(真上)なので、色がほぼ一様になる
    zenith_range = int((pixels[0].max(axis=0) - pixels[0].min(axis=0)).max())
    if zenith_range > MAX_ZENITH_RANGE:
        raise ValueError(f"{name}: 天頂の行の色の幅が {zenith_range}(上限 {MAX_ZENITH_RANGE}。向きの割り当てがずれている)")
    return f"{name}: 継ぎ目の差の平均 {seam:.3f}(隣り合う列の最大 {inner:.3f})・天頂の色の幅 {zenith_range}"


def verify_noise(out_dir: Path) -> str:
    size = spec.NOISE["size"]
    name = spec.NOISE["name"]
    image = np.asarray(open_output(out_dir / spec.MONITOR_DIR / name, (size, size)))
    if image[..., 3].min() != OPAQUE_ALPHA:
        raise ValueError(f"{name}: 透明な画素がある(砂嵐は不透明に描く)")
    if not (np.array_equal(image[..., 0], image[..., 1]) and np.array_equal(image[..., 1], image[..., 2])):
        raise ValueError(f"{name}: 灰色でない画素がある")
    return f"{name}: 不透明な灰色・明るさ {image[..., 0].min()}〜{image[..., 0].max()}"
