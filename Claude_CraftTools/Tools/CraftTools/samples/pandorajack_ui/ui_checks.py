"""書き出した UI 画像とトランプを**読み直して**検証する(ui_defs.py の VERIFY から呼ぶ)。

CraftTools 共通の検査(大きさ・空のコマ・辺が 4 の倍数)では見られない、部品ごとの約束を確かめる:
透明であるべき所・地の色だけであるべき所・白く不透明であるべき所・文字と地のコントラスト・点対称など。
不合格は ValueError(CraftTools が受け取り、[UI-NG] にする)。

PandoraJack の build_ui.py・build_cards.py の検証の関数を移したもの。変えたのは、色の計算(contrast_ratio)・
縁の不透明度(edge_alpha_max)を CraftTools の共通の関数にしたこと、欠いた角の枠の3つの検証を共通の関数にまとめたこと、
カードの一覧を card_spec から作るようにしたことだけ。ほかの関数のファイルの読み方(Image.open と大きさの比較)は移植元のまま。
新しく検証を書くときは open_output で読む(ファイルが無い・大きさが違うときの止め方がそろう)。
"""

from __future__ import annotations

import glob
import hashlib
import math
import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageStat
from ui_api import colors_close, contrast_ratio, edge_alpha_max, open_output

import card_spec
import ui_draw
import ui_spec as spec

# 縁の線の色を「縁の色」とみなす、各色成分の差の許容(縮小で縁がにじむぶん)
COLOR_TOLERANCE: int = 24
# 文字を載せる中央の帯(高さに対する割合)。ここに縁の飾りが入り込んでいないことを確かめる
TEXT_AREA_TOP: float = 0.32
TEXT_AREA_BOTTOM: float = 0.68
# 雷文が描けていることを確かめる上の縁の範囲と、縁の色の画素の最低割合
TRIM_AREA_BOTTOM: float = 0.18
MIN_TRIM_RATIO: float = 0.2
# 帯の上の文字に求めるコントラスト比(WCAG AA の大きな文字は 3:1、本文は 4.5:1。カットインは大きいが本文の基準で見る)
MIN_TEXT_CONTRAST: float = 4.5
# 粒の画像は白で描き Unity で色を掛けるので、形の内側は白・外側は透明であることを確かめる
MIN_SHAPE_WHITE: int = 250
# 縦線の先端の細さの検証: この不透明度を超える画素を「目に見える」とみなし、先端の幅が中ほどの幅のこの分の1以下であること
VISIBLE_ALPHA: int = 64
TIP_WIDTH_RATIO: int = 4
# 煙の筋の終わり近くとみなす位置(筋の長さに対する割合)。ここがまだ見えていて、太い所より薄いことを確かめる
WISP_TAIL_CHECK: float = 0.85
WISP_THICK_MIN_ALPHA: int = 230
SOFT_GLOW_CENTER_MIN_ALPHA: int = 240
# 「BLACKJACK!」の文字が占めるべき横幅の下限(決めた幅に対する割合)
BLACKJACK_MIN_WIDTH_SHARE: float = 0.9
# 爆発の形の検証: 先端が届くべき長さ(先端の長さの上限に対する割合)。乱数で全部の先端が上限まで伸びるとは限らないので少し緩める
HIT_BURST_MIN_REACH_SHARE: float = 0.9
# 集中線の検証: 外周の画素のうち線が掛かっている割合の下限(線がまばらすぎない)
HIT_FOCUS_MIN_EDGE_COVERAGE: float = 0.3
OPAQUE_ALPHA: int = 255


def _close(pixel: tuple[int, ...], color: spec.Color) -> bool:
    return colors_close(pixel, color, COLOR_TOLERANCE)


def verify_cutin(out_dir: str) -> list[str]:
    """カットインの帯を**読み直して**検証する。Unity が読むものを見る。"""
    lines = []
    w, h = spec.BAND_WIDTH, spec.BAND_HEIGHT
    slant = h * spec.BAND_SLANT
    for style in spec.BAND_STYLES:
        body_left = int(spec.body_left(style, h))
        path = os.path.join(out_dir, f"{style.name}.png")
        image = Image.open(path)
        image.load()
        if image.size != (w, h) or image.mode != "RGBA":
            raise ValueError(f"{style.name}: {image.size} {image.mode}")
        alpha = image.getchannel("A")

        # 平行四辺形の外(左上と右下の三角)は透明
        if alpha.getpixel((int(body_left + slant * 0.3), 1)) != 0:
            raise ValueError(f"{style.name}: 左上の斜めの外が透明でない")
        if alpha.getpixel((w - 1, h - 1)) != 0:
            raise ValueError(f"{style.name}: 右下の斜めの外が透明でない")
        # 左端の中ほどは、尾のある帯なら尾が消えた先、尾の無い帯なら斜めの外なので、どちらも透明
        if alpha.getpixel((0, h // 2)) != 0:
            raise ValueError(f"{style.name}: 左端が透明でない")
        # 尾のある帯は、尾が描けている(帯のすぐ左が不透明に近い)
        if style.has_trail and alpha.getpixel((int(body_left - h * 0.05), h // 2)) == 0:
            raise ValueError(f"{style.name}: 尾が描けていない")

        # 文字を載せる中央は、飾りの入らない地の色だけ
        top, bottom = int(h * TEXT_AREA_TOP), int(h * TEXT_AREA_BOTTOM)
        text_left, text_right = int(body_left + slant), int(w - slant)
        for y in range(top, bottom):
            for x in range(text_left, text_right, 4):
                pixel = image.getpixel((x, y))
                if pixel[3] != 255 or not _close(pixel, style.fill):
                    raise ValueError(f"{style.name}: 文字を載せる範囲 ({x},{y}) が地の色でない: {pixel}")

        # 上の縁に、縁の色(線と雷文)が描かれている
        trim_pixels = total = 0
        for y in range(int(h * TRIM_AREA_BOTTOM)):
            for x in range(text_left, text_right, 4):
                total += 1
                trim_pixels += _close(image.getpixel((x, y)), style.trim)
        trim_ratio = trim_pixels / total
        if trim_ratio < MIN_TRIM_RATIO:
            raise ValueError(f"{style.name}: 上の縁の飾りが少ない({trim_ratio:.0%})")

        ratio = contrast_ratio(spec.TEXT_COLOR, style.fill)
        if ratio < MIN_TEXT_CONTRAST:
            raise ValueError(f"{style.name}: 文字と地のコントラスト {ratio:.2f} が {MIN_TEXT_CONTRAST} 未満")
        lines.append(f"{style.name}: {w}x{h} RGBA / 斜めの外と左端は透明 / 文字の範囲は地の色だけ / "
                     f"上の縁の飾り {trim_ratio:.0%} / 文字とのコントラスト {ratio:.2f}:1")
    return lines

# バーストの粒: (ファイル名, 大きさ, 形の内側の点, 形の外側の点)。点は画像の大きさに対する割合
GLOOM_PARTICLES: list[tuple[str, tuple[int, int], tuple[float, float], tuple[float, float]]] = [
    # 縦線: 中ほどの中心は線の内側、中ほどの左端は外側(細い線なので)、上端の中心は先が細くなりきった外側
    (spec.GLOOM_LINE_NAME, spec.GLOOM_LINE_SIZE, (0.5, 0.5), (0.02, 0.5)),
    # 雨粒: 下の丸の中心は内側、上の角は外側
    (spec.RAIN_DROP_NAME, spec.RAIN_DROP_SIZE, (0.5, 0.82), (0.05, 0.05)),
]



def verify_gloom(out_dir: str) -> list[str]:
    """バーストの粒を**読み直して**検証する。形の内側は白く不透明、外側は透明(Unity で色を掛けて使うため)。"""
    lines = []
    for name, size, inside, outside in GLOOM_PARTICLES:
        image = Image.open(os.path.join(out_dir, f"{name}.png"))
        image.load()
        if image.size != size or image.mode != "RGBA":
            raise ValueError(f"{name}: {image.size} {image.mode}")
        w, h = size
        inner = image.getpixel((int(inside[0] * (w - 1)), int(inside[1] * (h - 1))))
        if inner[3] < MIN_SHAPE_WHITE or min(inner[:3]) < MIN_SHAPE_WHITE:
            raise ValueError(f"{name}: 形の内側が白く不透明でない {inner}")
        outer = image.getpixel((int(outside[0] * (w - 1)), int(outside[1] * (h - 1))))
        if outer[3] != 0:
            raise ValueError(f"{name}: 形の外側が透明でない {outer}")
        lines.append(f"{name}: {w}x{h} RGBA / 内側は白く不透明 / 外側は透明")
    # 縦線は両端が細くなりきっている(先端が太いと、筆で引いた漫画の線に見えない)。
    # 縮小のにじみで薄い画素は残るので、目に見える濃さの画素の幅で比べる
    line = Image.open(os.path.join(out_dir, f"{spec.GLOOM_LINE_NAME}.png"))
    line_w, line_h = spec.GLOOM_LINE_SIZE

    def visible_width(y: int) -> int:
        return sum(1 for x in range(line_w) if line.getpixel((x, y))[3] > VISIBLE_ALPHA)

    tip, middle = visible_width(0), visible_width(line_h // 2)
    if tip * TIP_WIDTH_RATIO > middle:
        raise ValueError(f"{spec.GLOOM_LINE_NAME}: 先端が細くなっていない(先端 {tip} px / 中ほど {middle} px)")
    contrast = contrast_ratio(spec.GLOOM_TEXT_COLOR, card_spec.COLOR_BACK)
    lines.append(f"縦線の先端は細い(先端 {tip} px / 中ほど {middle} px) / "
                 f"「バースト…」の色と紺(画面の暗い所の目安)のコントラスト {contrast:.2f}:1")
    return lines



def _check_notched_frame(out_dir: str, name: str, size: tuple[int, int], notch: int) -> Image.Image:
    """四隅を欠いた紺の地・金の縁の枠(ui_draw._draw_notched_frame で描いたもの)に共通の約束を確かめ、読み直した画像を返す。
    欠いた角は透明、上辺は金の縁。"""
    image = open_output(Path(out_dir) / name, size)
    w, h = size
    for corner in ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2), (notch // 2, notch // 2)):
        if image.getchannel("A").getpixel(corner) != 0:
            raise ValueError(f"{name}: 欠いた角 {corner} が透明でない")
    top_edge = image.getpixel((w // 2, 1))
    if not _close(top_edge, card_spec.COLOR_GOLD) or top_edge[3] < 250:
        raise ValueError(f"{name}: 上辺が金の縁でない {top_edge}")
    return image


def _check_uniform_inside(image: Image.Image, name: str, border: int, fill_alpha: int) -> tuple[int, ...]:
    """9スライスの枠: 縁の幅より内側は、全部が同じ紺の地(ここは伸ばされるので、飾りが入っていると伸びて見える)。その地の色を返す。"""
    w, h = image.size
    inside = {image.getpixel((x, y)) for y in range(border, h - border) for x in range(border, w - border)}
    if len(inside) != 1 or not _close(next(iter(inside)), card_spec.COLOR_BACK):
        raise ValueError(f"{name}: 縁の幅 {border} px より内側が一様な紺の地でない({len(inside)} 色)")
    fill = next(iter(inside))
    if abs(fill[3] - fill_alpha) > 1:
        raise ValueError(f"{name}: 地の不透明度 {fill[3]} が {fill_alpha} でない")
    return fill


def verify_score_frame(out_dir: str) -> list[str]:
    """得点の枠を**読み直して**検証する。欠いた角は透明、中は紺の地、縁は金、得点の色はどれも地の上で読める。"""
    w, h = spec.SCORE_FRAME_WIDTH, spec.SCORE_FRAME_HEIGHT
    image = _check_notched_frame(out_dir, spec.SCORE_FRAME_NAME, (w, h), int(h * spec.SCORE_FRAME_NOTCH))
    center = image.getpixel((w // 2, h // 2))
    if not _close(center, card_spec.COLOR_BACK) or abs(center[3] - spec.SCORE_FRAME_FILL_ALPHA) > 1:
        raise ValueError(f"{spec.SCORE_FRAME_NAME}: 中央が紺の地でない {center}")
    contrasts = {label: contrast_ratio(color, card_spec.COLOR_BACK) for label, color in spec.SCORE_COLORS.items()}
    weak = {label: ratio for label, ratio in contrasts.items() if ratio < spec.MIN_SCORE_CONTRAST}
    if weak:
        raise ValueError(f"得点の色のコントラストが {spec.MIN_SCORE_CONTRAST} 未満: {weak}")
    return [f"{spec.SCORE_FRAME_NAME}: {w}x{h} RGBA / 欠いた角は透明 / 中は紺の地 / 縁は金 / 得点の色のコントラスト "
            + " ".join(f"{label} {ratio:.2f}:1" for label, ratio in contrasts.items())]



def verify_stand_line(out_dir: str) -> list[str]:
    """スタンドの金の線を**読み直して**検証する。中ほどは白く不透明、両端は透明、端に向かって薄くなる。"""
    name = spec.STAND_LINE_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    w, h = spec.STAND_LINE_SIZE
    if image.size != (w, h) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    center = image.getpixel((w // 2, h // 2))
    if center[3] < MIN_SHAPE_WHITE or min(center[:3]) < MIN_SHAPE_WHITE:
        raise ValueError(f"{name}: 中ほどが白く不透明でない {center}")
    for x in (0, w - 1):
        if image.getpixel((x, h // 2))[3] > VISIBLE_ALPHA:
            raise ValueError(f"{name}: 端 x={x} が消えきっていない")
    # 細くなる区間の中ほどは、中央より薄い(ぷつりと切れず、すっと消える)
    taper_middle = int(w * spec.STAND_LINE_TAPER * 0.5)
    alpha = image.getpixel((taper_middle, h // 2))[3]
    if not 0 < alpha < center[3]:
        raise ValueError(f"{name}: 端へ向かって薄くなっていない(x={taper_middle} の不透明度 {alpha})")
    return [f"{name}: {w}x{h} RGBA / 中ほどは白く不透明 / 両端は消える / 端へ向かって薄くなる(途中 {alpha})"]



def verify_hope(out_dir: str) -> list[str]:
    """希望の蝶と光の粒を**読み直して**検証する。白く不透明な形・左右対称・縁に触れていない。
    光の粒は縦横の先端が斜めより長い(きらめく星に見える)。"""
    lines = []
    name = spec.HOPE_BUTTERFLY_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    size = spec.HOPE_BUTTERFLY_SIZE
    if image.size != (size, size) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    for label, (x, y) in (("胴", spec.HOPE_BODY[:2]), ("前翅", spec.HOPE_FOREWING[:2]), ("後翅", spec.HOPE_HINDWING[:2]),
                          ("翅の付け根", spec.HOPE_WING_ROOT[:2])):
        pixel = image.getpixel((int(size * (0.5 + x)), int(size * (0.5 + y))))
        if pixel[3] < MIN_SHAPE_WHITE or min(pixel[:3]) < MIN_SHAPE_WHITE:
            raise ValueError(f"{name}: {label}が白く不透明でない {pixel}")
    alpha = image.getchannel("A")
    asymmetry = max(abs(a - b) for a, b in zip(alpha.tobytes(),
                                               alpha.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()))
    if asymmetry > COLOR_TOLERANCE:
        raise ValueError(f"{name}: 左右対称でない(差 {asymmetry})")
    if edge_alpha_max(alpha) > 0:
        raise ValueError(f"{name}: 画像の縁に形が触れている")
    coverage = sum(1 for a in alpha.tobytes() if a > VISIBLE_ALPHA) / (size * size)
    lines.append(f"{name}: {size}x{size} RGBA / 胴と翅は白く不透明 / 左右対称(差 {asymmetry}) / 縁は透明 / "
                 f"形の占める割合 {coverage:.0%}")

    name = spec.HOPE_SPARKLE_NAME
    sparkle = Image.open(os.path.join(out_dir, f"{name}.png"))
    sparkle.load()
    size = spec.HOPE_SPARKLE_SIZE
    if sparkle.size != (size, size) or sparkle.mode != "RGBA":
        raise ValueError(f"{name}: {sparkle.size} {sparkle.mode}")
    center = sparkle.getpixel((size // 2, size // 2))
    if center[3] < MIN_SHAPE_WHITE or min(center[:3]) < MIN_SHAPE_WHITE:
        raise ValueError(f"{name}: 中心が白く不透明でない {center}")

    def reach(dx: float, dy: float) -> int:
        """中心から a_dx, a_dy の向きへ、目に見える濃さが続く距離(px)。"""
        distance = 0
        while True:
            x = int(size * 0.5 + dx * (distance + 1))
            y = int(size * 0.5 + dy * (distance + 1))
            if not (0 <= x < size and 0 <= y < size) or sparkle.getpixel((x, y))[3] <= VISIBLE_ALPHA:
                return distance
            distance += 1

    diagonal = math.sqrt(0.5)
    long_reach, short_reach = reach(1, 0), reach(diagonal, diagonal)
    if not short_reach < long_reach:
        raise ValueError(f"{name}: 縦横の先端({long_reach} px)が斜め({short_reach} px)より長くない")
    if edge_alpha_max(sparkle.getchannel("A")) > 0:
        raise ValueError(f"{name}: 画像の縁に形が触れている")
    lines.append(f"{name}: {size}x{size} RGBA / 中心は白く不透明 / 縦横の先端 {long_reach} px > 斜め {short_reach} px / 縁は透明")
    return lines



def verify_title_logo(out_dir: str) -> list[str]:
    """タイトルロゴを**読み直して**検証する。縁は透明(文字が切れていない)、真ん中の行に文字の金と縁取りの紺がある、
    上下の帯に金が描けている、金と紺のコントラストが足りる。"""
    name = spec.TITLE_LOGO_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    w, h = spec.TITLE_LOGO_SIZE
    if image.size != (w, h) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    if edge_alpha_max(image.getchannel("A")) > 0:
        raise ValueError(f"{name}: 画像の縁に描かれている(文字か帯が切れている)")
    middle = [image.getpixel((x, h // 2)) for x in range(w)]
    fill = sum(1 for p in middle if p[3] == 255 and _close(p, spec.TITLE_LOGO_FILL))
    outline = sum(1 for p in middle if p[3] == 255 and _close(p, spec.TITLE_LOGO_OUTLINE_COLOR))
    if fill == 0 or outline == 0:
        raise ValueError(f"{name}: 真ん中の行に文字の金({fill} px)か縁取りの紺({outline} px)が無い")
    band_y = int(h * (spec.TITLE_LOGO_BAND_MARGIN + spec.TITLE_LOGO_BAND_HEIGHT * 0.5))
    for label, y in (("上", band_y), ("下", h - 1 - band_y)):
        gold = sum(1 for x in range(w) if _close(image.getpixel((x, y)), spec.TITLE_LOGO_BAND_COLOR)
                   and image.getpixel((x, y))[3] > VISIBLE_ALPHA)
        if gold == 0:
            raise ValueError(f"{name}: {label}の雷文の帯が描けていない")
    contrast = contrast_ratio(spec.TITLE_LOGO_FILL, spec.TITLE_LOGO_OUTLINE_COLOR)
    if contrast < spec.MIN_TITLE_CONTRAST:
        raise ValueError(f"{name}: 文字の金と縁取りの紺のコントラスト {contrast:.2f} が {spec.MIN_TITLE_CONTRAST} 未満")
    return [f"{name}: {w}x{h} RGBA / 縁は透明 / 真ん中の行に金 {fill} px・紺 {outline} px / 上下の帯あり / "
            f"金と紺のコントラスト {contrast:.2f}:1"]



def verify_blackjack_text(out_dir: str) -> list[str]:
    """「BLACKJACK!」を**読み直して**検証する。縁は透明(文字が切れていない)、真ん中の行に文字の金と縁取りの紺がある、
    文字が画像の幅の大半を占めている(小さすぎない)。"""
    name = spec.BLACKJACK_TEXT_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    w, h = spec.BLACKJACK_TEXT_SIZE
    if image.size != (w, h) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    alpha = image.getchannel("A")
    if edge_alpha_max(alpha) > 0:
        raise ValueError(f"{name}: 画像の縁に描かれている(文字が切れている)")
    middle = [image.getpixel((x, h // 2)) for x in range(w)]
    fill = sum(1 for p in middle if p[3] == 255 and _close(p, spec.TITLE_LOGO_FILL))
    outline = sum(1 for p in middle if p[3] == 255 and _close(p, spec.TITLE_LOGO_OUTLINE_COLOR))
    if fill == 0 or outline == 0:
        raise ValueError(f"{name}: 真ん中の行に文字の金({fill} px)か縁取りの紺({outline} px)が無い")
    left, _, right, _ = alpha.getbbox()
    width_ratio = (right - left) / w
    if width_ratio < spec.BLACKJACK_TEXT_WIDTH * BLACKJACK_MIN_WIDTH_SHARE:
        raise ValueError(f"{name}: 文字の横幅が画像の {width_ratio:.0%} しかない")
    return [f"{name}: {w}x{h} RGBA / 縁は透明 / 真ん中の行に金 {fill} px・紺 {outline} px / 文字の横幅 {width_ratio:.0%}"]



def verify_hit_text(out_dir: str) -> list[str]:
    """「ヒット!」を**読み直して**検証する。縁は透明(文字が切れていない)、真ん中の行に文字の地・紺の縁・金の縁がある、
    文字の地と紺の縁が読み分けられる。"""
    name = spec.HIT_TEXT_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    w, h = spec.HIT_TEXT_SIZE
    if image.size != (w, h) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    if edge_alpha_max(image.getchannel("A")) > 0:
        raise ValueError(f"{name}: 画像の縁に描かれている(文字が切れている)")
    middle = [image.getpixel((x, h // 2)) for x in range(w)]
    counts = {label: sum(1 for p in middle if p[3] == 255 and _close(p, color))
              for label, color in (("地", spec.HIT_TEXT_FILL), ("紺", spec.HIT_TEXT_OUTLINE_COLOR),
                                   ("金", spec.HIT_TEXT_RIM_COLOR))}
    if min(counts.values()) == 0:
        raise ValueError(f"{name}: 真ん中の行に足りない色がある {counts}")
    contrast = contrast_ratio(spec.HIT_TEXT_FILL, spec.HIT_TEXT_OUTLINE_COLOR)
    if contrast < spec.MIN_HIT_TEXT_CONTRAST:
        raise ValueError(f"{name}: 文字の地と縁のコントラスト {contrast:.1f} が {spec.MIN_HIT_TEXT_CONTRAST} 未満")
    counts_text = " / ".join(f"{label} {count} px" for label, count in counts.items())
    return [f"{name}: {w}x{h} RGBA / 縁は透明 / 真ん中の行に {counts_text} / 地と縁のコントラスト {contrast:.1f}"]



def verify_hit_focus(out_dir: str) -> list[str]:
    """集中線を**読み直して**検証する。中央の空き(HIT_FOCUS_CLEAR の楕円の内側)は透明、外周には線が十分に掛かっている、
    線は白で描かれている。"""
    name = spec.HIT_FOCUS_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    w, h = spec.HIT_FOCUS_SIZE
    if image.size != (w, h) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    alpha = image.getchannel("A")
    # 中央の空きは縮小のにじみを見込まず判定できるよう、粗く間引いた点で調べる
    step = 8
    inside = [alpha.getpixel((x, y)) for y in range(0, h, step) for x in range(0, w, step)
              if ((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2 < spec.HIT_FOCUS_CLEAR ** 2]
    if max(inside) > 0:
        raise ValueError(f"{name}: 中央の空きに線が入っている(最大の不透明度 {max(inside)})")
    edge = [alpha.getpixel((x, y)) for x in range(w) for y in (0, h - 1)]
    edge += [alpha.getpixel((x, y)) for y in range(h) for x in (0, w - 1)]
    coverage = sum(1 for a in edge if a > VISIBLE_ALPHA) / len(edge)
    if coverage < HIT_FOCUS_MIN_EDGE_COVERAGE:
        raise ValueError(f"{name}: 外周に線が掛かっている割合 {coverage:.0%} が少ない")
    opaque = [image.getpixel((x, 0)) for x in range(w) if image.getpixel((x, 0))[3] == 255]
    if any(min(p[:3]) < MIN_SHAPE_WHITE for p in opaque):
        raise ValueError(f"{name}: 線が白で描かれていない")
    return [f"{name}: {w}x{h} RGBA / 中央の空き({spec.HIT_FOCUS_CLEAR:.0%} の楕円)は透明 / 外周の {coverage:.0%} に線 / 白"]



def verify_hit_burst(out_dir: str) -> list[str]:
    """爆発の形を**読み直して**検証する。中心は白で不透明、縁は透明(四角い輪郭が見えない)、先端が十分外まで伸びている。"""
    name = spec.HIT_BURST_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    size = spec.HIT_BURST_SIZE
    if image.size != (size, size) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    center = image.getpixel((size // 2, size // 2))
    if center[3] != 255 or min(center[:3]) < MIN_SHAPE_WHITE:
        raise ValueError(f"{name}: 中心が白で不透明でない {center}")
    alpha = image.getchannel("A")
    if edge_alpha_max(alpha) > 0:
        raise ValueError(f"{name}: 縁が透明でない")
    left, top, right, bottom = alpha.getbbox()
    reach = max(right - left, bottom - top) / size
    if reach < spec.HIT_BURST_OUTER[1] * 2 * HIT_BURST_MIN_REACH_SHARE:
        raise ValueError(f"{name}: 先端が外まで伸びていない(幅の {reach:.0%})")
    return [f"{name}: {size}x{size} RGBA / 中心は白で不透明 / 縁は透明 / 先端が幅の {reach:.0%} まで届く"]



def verify_soft_glow(out_dir: str) -> list[str]:
    """光のにじみを**読み直して**検証する。中心が一番濃く、外へ向かって濃さが減り続け、縁は透明。"""
    name = spec.SOFT_GLOW_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    size = spec.SOFT_GLOW_SIZE
    if image.size != (size, size) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    row = [image.getpixel((x, size // 2))[3] for x in range(size // 2, size)]
    # 中心の画素は中心から半画素ずれた所を表すので、少しだけ薄くなる。ほぼ不透明であればよい
    if row[0] < SOFT_GLOW_CENTER_MIN_ALPHA:
        raise ValueError(f"{name}: 中心が濃くない({row[0]})")
    if any(b > a for a, b in zip(row, row[1:])):
        raise ValueError(f"{name}: 外へ向かって濃さが減り続けていない")
    if edge_alpha_max(image.getchannel("A")) > 0:
        raise ValueError(f"{name}: 縁が透明でない")
    return [f"{name}: {size}x{size} RGBA / 中心 {row[0]} から外へ減り続ける(半径の半分で {row[len(row) // 2]}) / 縁は透明"]



def verify_message_window(out_dir: str) -> list[str]:
    """ウィンドウの枠と ▼ を**読み直して**検証する。欠いた角は透明・中は紺の地・縁は金、
    9 スライスの縁の幅に飾りが収まっている(真ん中を伸ばしても線が伸びない)、文字の色が地の上で読める。"""
    name = spec.MESSAGE_WINDOW_NAME
    size = spec.MESSAGE_WINDOW_SIZE
    border = spec.MESSAGE_WINDOW_BORDER
    image = _check_notched_frame(out_dir, name, (size, size), spec.MESSAGE_WINDOW_NOTCH)
    fill = _check_uniform_inside(image, name, border, spec.MESSAGE_WINDOW_FILL_ALPHA)
    contrasts = {label: contrast_ratio(color, card_spec.COLOR_BACK)
                 for label, color in (("文", spec.MESSAGE_TEXT_COLOR), ("厄災名", spec.MESSAGE_CALAMITY_COLOR))}
    weak = {label: ratio for label, ratio in contrasts.items() if ratio < spec.MIN_MESSAGE_CONTRAST}
    if weak:
        raise ValueError(f"ウィンドウの文字の色のコントラストが {spec.MIN_MESSAGE_CONTRAST} 未満: {weak}")

    next_name = spec.MESSAGE_NEXT_NAME
    arrow = Image.open(os.path.join(out_dir, f"{next_name}.png"))
    arrow.load()
    arrow_size = spec.MESSAGE_NEXT_SIZE
    if arrow.size != (arrow_size, arrow_size) or arrow.mode != "RGBA":
        raise ValueError(f"{next_name}: {arrow.size} {arrow.mode}")
    middle = arrow.getpixel((arrow_size // 2, arrow_size // 2))
    if not _close(middle, card_spec.COLOR_GOLD) or middle[3] < 250:
        raise ValueError(f"{next_name}: 真ん中が金でない {middle}")
    # 下向き: 上辺の両端の近くは塗られ、下辺の両端の近くは透明
    top_y = int(arrow_size * (0.5 - spec.MESSAGE_NEXT_HEIGHT * 0.5)) + 2
    bottom_y = int(arrow_size * (0.5 + spec.MESSAGE_NEXT_HEIGHT * 0.5)) - 2
    near_left = int(arrow_size * (0.5 - spec.MESSAGE_NEXT_WIDTH * 0.4))
    if arrow.getpixel((near_left, top_y))[3] == 0 or arrow.getpixel((near_left, bottom_y))[3] != 0:
        raise ValueError(f"{next_name}: 下向きの三角になっていない")
    return [f"{name}: {size}x{size} RGBA / 欠いた角は透明 / 縁は金 / 縁の幅 {border} px より内側は一様な紺の地"
            f"(不透明度 {fill[3]}) / 文字のコントラスト " + " ".join(f"{k} {v:.2f}:1" for k, v in contrasts.items()),
            f"{next_name}: {arrow_size}x{arrow_size} RGBA / 金の下向きの三角"]



def verify_plate(out_dir: str) -> list[str]:
    """小さな札の枠を**読み直して**検証する。欠いた角は透明・縁は金・縁の幅より内側は一様な紺の地。"""
    name = spec.PLATE_NAME
    size = spec.PLATE_SIZE
    border = spec.PLATE_BORDER
    image = _check_notched_frame(out_dir, name, (size, size), spec.PLATE_NOTCH)
    fill = _check_uniform_inside(image, name, border, spec.PLATE_FILL_ALPHA)
    return [f"{name}: {size}x{size} RGBA / 欠いた角は透明 / 縁は金 / 縁の幅 {border} px より内側は一様な紺の地(不透明度 {fill[3]})"]



def verify_result_parts(out_dir: str) -> list[str]:
    """結果パネルの見出しの帯と飾り線を**読み直して**検証する。文字の色が紺の地の上で読めることも確かめる。"""
    lines = []
    name = spec.RESULT_HEADER_BAND_NAME
    band = Image.open(os.path.join(out_dir, f"{name}.png"))
    band.load()
    w, h = spec.RESULT_HEADER_BAND_SIZE
    if band.size != (w, h) or band.mode != "RGBA":
        raise ValueError(f"{name}: {band.size} {band.mode}")
    top_line, middle = band.getpixel((w // 2, 0)), band.getpixel((w // 2, h // 2))
    if not _close(top_line, card_spec.COLOR_GOLD) or top_line[3] != OPAQUE_ALPHA:
        raise ValueError(f"{name}: 上の細線が金でない {top_line}")
    # 中ほどから下の縁まで同じ淡い金(下の縁は飾り線を重ねるので、細線を描かない)
    for y in (h // 2, h - 1):
        pixel = band.getpixel((w // 2, y))
        if not _close(pixel, card_spec.COLOR_GOLD) or pixel[3] != spec.RESULT_HEADER_BAND_FILL_ALPHA:
            raise ValueError(f"{name}: y={y} が淡い金の地でない {pixel}")
    if band.getpixel((0, 0))[3] != 0 or band.getpixel((w - 1, h // 2))[3] != 0:
        raise ValueError(f"{name}: 左右の端が消えていない")
    lines.append(f"{name}: {w}x{h} RGBA / 上の細線は金 / 中ほどと下の縁は淡い金(不透明度 {middle[3]}) / 左右の端は透明")

    name = spec.DIVIDER_NAME
    divider = Image.open(os.path.join(out_dir, f"{name}.png"))
    divider.load()
    w, h = spec.DIVIDER_SIZE
    if divider.size != (w, h) or divider.mode != "RGBA":
        raise ValueError(f"{name}: {divider.size} {divider.mode}")
    alpha = divider.getchannel("A")
    side_x = int(w * 0.5 + h * spec.DIVIDER_SIDE_OFFSET)
    for label, (x, y) in (("中央のひし形", (w // 2, h // 2)), ("右の小さなひし形", (side_x, h // 2)),
                          ("横線", (int(w * 0.5 + h * 3), h // 2))):
        pixel = divider.getpixel((x, y))
        if pixel[3] < MIN_SHAPE_WHITE or min(pixel[:3]) < MIN_SHAPE_WHITE:
            raise ValueError(f"{name}: {label}が白く不透明でない {pixel}")
    # 中央のひし形は横線より高い(線の太さの外にも描かれている)
    if alpha.getpixel((w // 2, int(h * 0.5 - h * spec.DIVIDER_CENTER_DIAMOND * 0.6))) < VISIBLE_ALPHA:
        raise ValueError(f"{name}: 中央のひし形が線より高く描かれていない")
    if alpha.getpixel((w // 4 * 3, int(h * 0.5 - h * spec.DIVIDER_CENTER_DIAMOND * 0.6))) != 0:
        raise ValueError(f"{name}: ひし形のない所で、線が太すぎる")
    if edge_alpha_max(alpha) > VISIBLE_ALPHA:
        raise ValueError(f"{name}: 両端が消えていない")
    lines.append(f"{name}: {w}x{h} RGBA / 中央と左右のひし形・横線は白く不透明 / 両端は消える")

    contrasts = {label: contrast_ratio(color, card_spec.COLOR_BACK)
                 for label, color in (("見出し", spec.RESULT_HEADER_TEXT_COLOR), ("値", spec.RESULT_VALUE_TEXT_COLOR))}
    weak = {label: ratio for label, ratio in contrasts.items() if ratio < spec.MIN_RESULT_CONTRAST}
    if weak:
        raise ValueError(f"結果パネルの文字の色のコントラストが {spec.MIN_RESULT_CONTRAST} 未満: {weak}")
    lines.append("結果パネルの文字のコントラスト " + " ".join(f"{k} {v:.2f}:1" for k, v in contrasts.items()))
    return lines

def verify_victory_corner(out_dir: str) -> list[str]:
    """勝利の角飾りを**読み直して**検証する。角のひし形と線の始まりは白く不透明、線の終わりは消えている、
    線の途中で薄くなっていく、反対の隅(右下)は透明。"""
    name = spec.VICTORY_CORNER_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    size = spec.VICTORY_CORNER_SIZE
    if image.size != (size, size) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    outer = int(size * spec.VICTORY_CORNER_OUTER_INSET)
    arm_end = int(size * spec.VICTORY_CORNER_ARM)
    vertical_end = int(size * spec.VICTORY_CORNER_ARM_VERTICAL)
    for label, point in (("角のひし形", (outer, outer)), ("横の線の始まり", (outer + size // 8, outer)),
                         ("縦の線の始まり", (outer, outer + size // 8))):
        pixel = image.getpixel(point)
        if pixel[3] < MIN_SHAPE_WHITE or min(pixel[:3]) < MIN_SHAPE_WHITE:
            raise ValueError(f"{name}: {label} {point} が白く不透明でない {pixel}")
    for label, point in (("横の線の終わり", (arm_end - 1, outer)), ("縦の線の終わり", (outer, vertical_end - 1))):
        if image.getpixel(point)[3] > VISIBLE_ALPHA:
            raise ValueError(f"{name}: {label} {point} が消えきっていない")
    fade_middle = int(arm_end - (arm_end - outer) * spec.VICTORY_CORNER_FADE * 0.5)
    fading = image.getpixel((fade_middle, outer))[3]
    if not 0 < fading < OPAQUE_ALPHA:
        raise ValueError(f"{name}: 横の線が先へ向かって薄くなっていない(x={fade_middle} の不透明度 {fading})")
    if image.getpixel((size - 1, size - 1))[3] != 0 or image.getpixel((size // 2, size // 2))[3] != 0:
        raise ValueError(f"{name}: 線の無い所(真ん中・右下)が透明でない")
    return [f"{name}: {size}x{size} RGBA / 角のひし形と線の始まりは白く不透明 / 線の終わりは消える(途中 {fading}) / 線の無い所は透明"]



def verify_moth(out_dir: str) -> list[str]:
    """蛾の影絵を**読み直して**検証する。胴は白く不透明、左右対称、縁に触れていない。"""
    name = spec.MOTH_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    size = spec.MOTH_SIZE
    if image.size != (size, size) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")

    def at(x: float, y: float) -> tuple[int, ...]:
        return image.getpixel((int(size * 0.5 + x * size), int(size * 0.5 + y * size)))

    body = at(spec.MOTH_BODY[0], spec.MOTH_BODY[1])
    if body[3] < MIN_SHAPE_WHITE or min(body[:3]) < MIN_SHAPE_WHITE:
        raise ValueError(f"{name}: 胴が白く不透明でない {body}")
    # 左右対称(粒は回転して飛ぶので、片側に傾いた形だと向きがずれて見える)
    alpha = image.getchannel("A")
    mirrored = alpha.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    asymmetry = max(abs(a - b) for a, b in zip(alpha.tobytes(), mirrored.tobytes()))
    if asymmetry > COLOR_TOLERANCE:
        raise ValueError(f"{name}: 左右対称でない(差 {asymmetry})")
    # 縁に形が触れていると、粒の四角い輪郭が見えてしまう
    edge = [alpha.getpixel((i, j)) for i in range(size) for j in (0, size - 1)]
    edge += [alpha.getpixel((j, i)) for i in range(size) for j in (0, size - 1)]
    if max(edge) > 0:
        raise ValueError(f"{name}: 画像の縁に形が触れている")
    coverage = sum(1 for a in alpha.tobytes() if a > VISIBLE_ALPHA) / (size * size)
    return [f"{name}: {size}x{size} RGBA / 胴は白く不透明 / 左右対称(差 {asymmetry}) / "
            f"縁は透明 / 形の占める割合 {coverage:.0%}"]



def verify_wisp(out_dir: str) -> list[str]:
    """煙の筋を**読み直して**検証する。一番太い所は白くほぼ不透明、終わりへ向かって薄くなる、縁に触れていない。"""
    name = spec.WISP_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    size = spec.WISP_SIZE
    if image.size != (size, size) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")

    def alpha_at(strand: tuple[float, float, float, float, float], t: float) -> int:
        x, y = ui_draw.wisp_point(strand, t)
        return image.getpixel((int(size * 0.5 + x * size), int(size * 0.5 + y * size)))[3]

    main = spec.WISP_STRANDS[0]
    thick = image.getpixel((int(size * 0.5 + ui_draw.wisp_point(main, spec.WISP_THICK_POINT)[0] * size),
                            int(size * 0.5 + ui_draw.wisp_point(main, spec.WISP_THICK_POINT)[1] * size)))
    # 一番太い所の中心には、少し先の(わずかに薄い)円が重なるので、完全な不透明ではなく「ほぼ不透明」を求める
    if thick[3] < WISP_THICK_MIN_ALPHA or min(thick[:3]) < MIN_SHAPE_WHITE:
        raise ValueError(f"{name}: 一番太い所が白くほぼ不透明でない {thick}")
    # 終わり近くは、まだ見えるが一番太い所より薄い(ぷつりと切れず、すっと消える)
    tail = alpha_at(main, WISP_TAIL_CHECK)
    if not 0 < tail < thick[3]:
        raise ValueError(f"{name}: 終わりへ向かって薄くなっていない(終わり近く {tail})")
    alpha = image.getchannel("A")
    edge = [alpha.getpixel((i, j)) for i in range(size) for j in (0, size - 1)]
    edge += [alpha.getpixel((j, i)) for i in range(size) for j in (0, size - 1)]
    if max(edge) > 0:
        raise ValueError(f"{name}: 画像の縁に形が触れている")
    coverage = sum(1 for a in alpha.tobytes() if a > VISIBLE_ALPHA) / (size * size)
    return [f"{name}: {size}x{size} RGBA / 一番太い所は白くほぼ不透明({thick[3]}) / 終わりへ薄くなる(終わり近く {tail}) / "
            f"縁は透明 / 形の占める割合 {coverage:.0%}"]



def verify_ripple(out_dir: str) -> list[str]:
    """波紋の輪を**読み直して**検証する。中心と外側は透明、外側の縁が一番濃く、内側へ薄くなる。"""
    name = spec.RIPPLE_NAME
    image = Image.open(os.path.join(out_dir, f"{name}.png"))
    image.load()
    size = spec.RIPPLE_SIZE
    if image.size != (size, size) or image.mode != "RGBA":
        raise ValueError(f"{name}: {image.size} {image.mode}")
    center = size // 2
    row = [image.getpixel((x, center))[3] for x in range(center, size)]
    if row[0] != 0 or row[-1] != 0:
        raise ValueError(f"{name}: 中心または外側が透明でない(中心 {row[0]} / 外側 {row[-1]})")
    peak = max(range(len(row)), key=lambda i: row[i])
    expected = int(size * spec.RIPPLE_RADIUS)
    if abs(peak - expected) > size * spec.RIPPLE_THICKNESS * 0.25:
        raise ValueError(f"{name}: 一番濃い所 {peak} px が外側の縁 {expected} px の近くにない")
    inner = int(size * (spec.RIPPLE_RADIUS - spec.RIPPLE_THICKNESS))
    middle = (inner + expected) // 2
    if not 0 < row[middle] < row[peak]:
        raise ValueError(f"{name}: 内側へ向かって薄くなっていない(中ほど {row[middle]} / 縁 {row[peak]})")
    return [f"{name}: {size}x{size} RGBA / 中心と外側は透明 / 縁 {peak} px が一番濃い({row[peak]}) / "
            f"内側へ薄くなる(中ほど {row[middle]})"]


# 点対称であるべき画像を 180 度回したときに許す、画素の差の平均(0〜255)。
# 縮小前の座標を整数に丸めるぶんの 1px 程度のずれは許す
SYMMETRY_TOLERANCE: float = 1.5


def is_symmetric_rank(rank: str) -> bool:
    """そのランクの絵柄が点対称になるはずか。

    中段(v=0.5)のマークは逆さにしないので、そこにマークがある数札(3・5・6・8・9)は
    点対称にならない。7 は上半分にだけマークが1つ多い。エースは中央のマークが1つだけ。
    手で一覧を書くと並びを変えたときにずれるので、並びそのものから判定する。
    """
    if rank in card_spec.FACE_RANKS:
        return True
    if rank == "A":
        return False
    if rank not in card_spec.PIP_LAYOUTS:
        # 黙って False にすると、新しいランクの検証が飛ばされたことに気づけない
        raise ValueError(f"ランク '{rank}' の対称性が決められない")
    layout = card_spec.PIP_LAYOUTS[rank]
    rounded = {(round(u, 6), round(v, 6)) for u, v in layout}
    mirrored = {(round(1 - u, 6), round(1 - v, 6)) for u, v in layout}
    return rounded == mirrored and all(abs(v - 0.5) > 1e-6 for _u, v in layout)


def symmetry_error(image: Image.Image) -> float:
    rotated = image.transpose(Image.Transpose.ROTATE_180)
    diff = ImageChops.difference(image.convert("RGB"), rotated.convert("RGB"))
    return sum(ImageStat.Stat(diff).mean) / 3.0


@dataclass(frozen=True)
class CardEntry:
    """検証するカード1枚。"""

    name: str
    symmetric: bool   # 点対称になるはずか


def card_entries() -> list[CardEntry]:
    """書き出すカードの並び(card_spec から作る。ui_defs.py のシートの並びも同じ)。"""
    entries = [CardEntry(card_spec.card_name(suit, rank), is_symmetric_rank(rank))
               for suit in card_spec.SUITS for rank in card_spec.RANKS]
    return entries + [CardEntry(card_spec.BACK_NAME, True)]


def verify_cards(out_dir: str) -> list[str]:
    """トランプを**書き出したファイルを読み直して**検証する。メモリ上の画像ではなく、Unity が読むものを見る。"""
    entries = card_entries()
    expected = {entry.name for entry in entries}
    on_disk = {os.path.splitext(os.path.basename(p))[0]
               for p in glob.glob(os.path.join(out_dir, "Card_*.png"))}
    if on_disk != expected:
        # 古い名前のファイルが残っていると、Unity 側が拾ってしまう
        raise ValueError(f"出力先のカードが一覧と違う: 余分 {sorted(on_disk - expected)} / "
                         f"不足 {sorted(expected - on_disk)}")

    hashes: dict[str, str] = {}
    symmetric = []
    for entry in entries:
        path = os.path.join(out_dir, f"{entry.name}.png")
        with open(path, "rb") as handle:
            digest = hashlib.sha1(handle.read()).hexdigest()
        if digest in hashes:
            raise ValueError(f"{entry.name} が {hashes[digest]} と同じ画像")
        hashes[digest] = entry.name

        image = Image.open(path)
        image.load()
        if image.size != (card_spec.CARD_WIDTH, card_spec.CARD_HEIGHT) or image.mode != "RGBA":
            raise ValueError(f"{entry.name}: {image.size} {image.mode}")
        alpha = image.getchannel("A")
        if alpha.getpixel((0, 0)) != 0:
            raise ValueError(f"{entry.name}: 角が透明になっていない")
        if alpha.getpixel((card_spec.CARD_WIDTH // 2, card_spec.CARD_HEIGHT // 2)) != OPAQUE_ALPHA:
            raise ValueError(f"{entry.name}: 中央が不透明でない")

        if entry.symmetric:
            error = symmetry_error(image)
            if error > SYMMETRY_TOLERANCE:
                raise ValueError(f"{entry.name}: 点対称でない(差の平均 {error:.2f})")
            symmetric.append(entry.name)

    return [f"トランプ {len(entries)} 枚(出力先のファイルと一致) / 全て {card_spec.CARD_WIDTH}x"
            f"{card_spec.CARD_HEIGHT} RGBA / 重複なし / 角は透明 / 点対称 {len(symmetric)} 枚"]
