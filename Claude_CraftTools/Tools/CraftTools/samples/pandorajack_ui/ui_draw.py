"""UI 用の画像を Pillow で描く。

寸法と色は ui_spec.py に置き、ここは形の組み立てだけを持つ。
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw
from ui_api import WHITE, fit_font_size, load_font, require_glyphs, shrink

import card_draw
import card_spec
import ui_spec as spec

Color = tuple[int, int, int]
Point = tuple[float, float]

# 雷文1マスの高さ(マスの単位長さに対する比)。card_draw の雷文と同じ形を使うため、その比に合わせる
_KEY_CELL_H_UNITS = 5.0
_KEY_CELL_W_UNITS = 6.0
_KEY_EDGE_UNITS = 1.0

OPAQUE = 255


def band_body_polygon(width: float, height: float, slant: float) -> list[Point]:
    """帯の本体の平行四辺形(左から右へ進むように右へ傾ける)。中心について点対称。"""
    return [(slant, 0.0), (width, 0.0), (width - slant, height), (0.0, height)]


def _key_cells_for_height(width: float, target_height: float) -> int:
    """雷文の帯がほぼ a_target_height の高さになるマスの数。

    雷文の関数は「幅とマスの数」から大きさを決めるので、高さを揃えたいときは逆算する。
    """
    unit = target_height / _KEY_CELL_H_UNITS
    return max(1, round((width / unit - _KEY_EDGE_UNITS) / _KEY_CELL_W_UNITS))


def _draw_top_trim(draw: ImageDraw.ImageDraw, width: float, height: float, color: Color) -> None:
    """上の縁: 外側の金の線・雷文・内側の細い線。下の縁はこれを 180 度回して作る。"""
    edge = height * spec.EDGE_LINE
    draw.rectangle((0, 0, width, edge), fill=color)
    key_top = edge + height * spec.KEY_BAND_GAP
    cells = _key_cells_for_height(width, height * spec.KEY_BAND_HEIGHT)
    key_height = card_draw.draw_key_band(draw, 0.0, key_top, width, cells, color)
    inner_top = key_top + key_height + height * spec.INNER_LINE_GAP
    draw.rectangle((0, inner_top, width, inner_top + height * spec.INNER_LINE), fill=color)


def _make_body(style: spec.BandStyle, width: int, height: int, slant: float) -> Image.Image:
    """帯の本体。地を塗り、上下の縁を描いて、平行四辺形の外を透明にする。"""
    body = Image.new("RGBA", (width, height), (*style.fill, OPAQUE))
    trim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    _draw_top_trim(ImageDraw.Draw(trim), width, height, style.trim)
    body.alpha_composite(trim)
    # 平行四辺形は中心について点対称なので、上の縁を 180 度回すと、下の縁が斜めの端まで合う
    body.alpha_composite(trim.transpose(Image.Transpose.ROTATE_180))

    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).polygon(band_body_polygon(width, height, slant), fill=OPAQUE)
    body.putalpha(ImageChops.multiply(body.getchannel("A"), mask))
    return body


def _draw_trails(canvas: Image.Image, body_left: float, height: float, slant: float,
                 color: Color) -> None:
    """帯の左端から左へ伸びる尾。帯から離れるほど薄くする。"""
    for y_ratio, thickness_ratio, length_ratio in spec.TRAILS:
        y = height * y_ratio
        half = height * thickness_ratio * 0.5
        # 斜めの左端に沿って、その高さでの帯の端から始める
        right = body_left + slant * (1.0 - y_ratio)
        left = right - height * length_ratio
        length = int(right - left)
        # 不透明度: 左端(帯から遠い側)で 0、右端(帯の側)で不透明
        fade = bytes(OPAQUE * i // (length - 1) for i in range(length))
        bar = Image.new("RGBA", (length, max(1, int(half * 2))), (*color, OPAQUE))
        bar.putalpha(Image.frombytes("L", (length, 1), fade).resize(bar.size))
        canvas.alpha_composite(bar, (int(left), int(y - half)))


def make_gloom_line() -> Image.Image:
    """漫画の「ズーン」の縦線。中ほどは一定の太さで、両端に向かって細くなる。"""
    scale = spec.SUPERSAMPLE
    width, height = (v * scale for v in spec.GLOOM_LINE_SIZE)
    center = width * 0.5
    half = width * spec.GLOOM_LINE_WIDTH * 0.5
    taper = height * spec.GLOOM_LINE_TAPER
    # 上下の先端は 0 の幅、中ほどは half の幅になる、縦長の六角形
    outline = [(center, 0.0), (center + half, taper), (center + half, height - taper),
               (center, float(height)), (center - half, height - taper), (center - half, taper)]
    image = Image.new("RGBA", (width, height), (*WHITE, 0))
    ImageDraw.Draw(image).polygon(outline, fill=(*WHITE, OPAQUE))
    return shrink(image, spec.GLOOM_LINE_SIZE)


def make_stand_line() -> Image.Image:
    """スタンドの金の横線。中ほどは一定の太さで、両端へ向かって細くなりながら薄く消える。"""
    scale = spec.SUPERSAMPLE
    width, height = (v * scale for v in spec.STAND_LINE_SIZE)
    center = height * 0.5
    half = height * spec.STAND_LINE_THICKNESS * 0.5
    taper = width * spec.STAND_LINE_TAPER
    # 左右の先端は 0 の太さ、中ほどは half の太さになる、横長の六角形
    outline = [(0.0, center), (taper, center - half), (width - taper, center - half),
               (float(width), center), (width - taper, center + half), (taper, center + half)]
    shape = Image.new("L", (width, height), 0)
    ImageDraw.Draw(shape).polygon(outline, fill=OPAQUE)
    # 細くなるだけだと先端がぷつりと切れて見えるので、細くなる区間では薄くもしていく
    fade = Image.new("L", (width, 1), OPAQUE)
    for x in range(width):
        distance = min(x, width - 1 - x)
        if distance < taper:
            fade.putpixel((x, 0), round(OPAQUE * distance / taper))
    image = Image.new("RGBA", (width, height), (*WHITE, 0))
    image.putalpha(ImageChops.multiply(shape, fade.resize((width, height))))
    return shrink(image, spec.STAND_LINE_SIZE)


def make_moth() -> Image.Image:
    """上から見た蛾の影絵。右半分を描いて左右反転で重ね、胴を足す。頭は画像の上を向く。"""
    scale = spec.SUPERSAMPLE
    size = spec.MOTH_SIZE * scale
    center = size * 0.5

    def to_px(point: tuple[float, float]) -> Point:
        return center + point[0] * size, center + point[1] * size

    half = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(half)
    draw.polygon([to_px(p) for p in spec.MOTH_FOREWING], fill=OPAQUE)
    draw.polygon([to_px(p) for p in spec.MOTH_HINDWING], fill=OPAQUE)

    shape = ImageChops.lighter(half, half.transpose(Image.Transpose.FLIP_LEFT_RIGHT))
    bx, by, brx, bry = spec.MOTH_BODY
    bcx, bcy = to_px((bx, by))
    ImageDraw.Draw(shape).ellipse((bcx - brx * size, bcy - bry * size, bcx + brx * size, bcy + bry * size), fill=OPAQUE)

    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    image.putalpha(shape)
    return shrink(image, (spec.MOTH_SIZE, spec.MOTH_SIZE))


def wisp_width_ratio(t: float) -> float:
    """煙の筋の、長さに沿った位置 a_t(0〜1)での太さ(一番太い所に対する割合)。両端で 0 にして、切り口を見せない。"""
    peak = spec.WISP_THICK_POINT
    if t < peak:
        return math.sin(math.pi * 0.5 * t / peak)
    return math.cos(math.pi * 0.5 * (t - peak) / (1.0 - peak))


def wisp_point(strand: tuple[float, float, float, float, float], t: float) -> tuple[float, float]:
    """煙の筋の中心線上の点(画像の幅に対する割合、画像の中心が原点)。描画と検証で同じ点を使う。"""
    start_radius, end_radius, start_degrees, turns, _ = strand
    angle = math.radians(start_degrees) + t * turns * math.tau
    radius = start_radius + (end_radius - start_radius) * t
    return radius * math.cos(angle), radius * math.sin(angle)


def make_wisp() -> Image.Image:
    """渦を巻く煙の筋。中心線に沿って円を並べて描き、始まり(外側)から終わり(内側)へ細く薄くする。"""
    scale = spec.SUPERSAMPLE
    size = spec.WISP_SIZE * scale
    center = size * 0.5
    alpha = Image.new("L", (size, size), 0)
    for strand in spec.WISP_STRANDS:
        layer = Image.new("L", (size, size), 0)
        draw = ImageDraw.Draw(layer)
        max_half = strand[4] * size * 0.5
        for i in range(spec.WISP_SAMPLES):
            t = i / (spec.WISP_SAMPLES - 1)
            half = max_half * wisp_width_ratio(t)
            if half <= 0.0:
                continue
            x, y = wisp_point(strand, t)
            # 一番太い所までは不透明、そこから終わりへ薄くする。後から描く円ほど薄いので、
            # 重なった所は後の(薄い)値で上書きされ、筋に沿って滑らかに薄くなる
            fade = max(0.0, t - spec.WISP_THICK_POINT) / (1.0 - spec.WISP_THICK_POINT)
            value = round(OPAQUE * (1.0 - (1.0 - spec.WISP_TAIL_ALPHA) * fade))
            px, py = center + x * size, center + y * size
            draw.ellipse((px - half, py - half, px + half, py + half), fill=value)
        alpha = ImageChops.lighter(alpha, layer)
    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    image.putalpha(alpha)
    return shrink(image, (spec.WISP_SIZE, spec.WISP_SIZE))


def _rotated_ellipse(ellipse: tuple[float, float, float, float, float], size: float) -> list[Point]:
    """回した楕円の輪郭。(中心 x, 中心 y, 横の半径, 縦の半径, 回す角度) は画像の幅に対する割合で、画像の中心が原点。"""
    cx, cy, rx, ry, degrees = ellipse
    angle = math.radians(degrees)
    center = size * 0.5
    points = []
    for i in range(spec.HOPE_ELLIPSE_POINTS):
        t = math.tau * i / spec.HOPE_ELLIPSE_POINTS
        x, y = rx * math.cos(t), ry * math.sin(t)
        points.append((center + (cx + x * math.cos(angle) - y * math.sin(angle)) * size,
                       center + (cy + x * math.sin(angle) + y * math.cos(angle)) * size))
    return points


def make_hope_butterfly() -> Image.Image:
    """上から見た蝶の影絵。丸く大きな前翅と後翅(と付け根)を右半分に描いて左右反転で重ね、胴を足す。頭は画像の上を向く。"""
    scale = spec.SUPERSAMPLE
    size = spec.HOPE_BUTTERFLY_SIZE * scale
    half = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(half)
    draw.polygon(_rotated_ellipse(spec.HOPE_FOREWING, size), fill=OPAQUE)
    draw.polygon(_rotated_ellipse(spec.HOPE_HINDWING, size), fill=OPAQUE)
    draw.polygon(_rotated_ellipse(spec.HOPE_WING_ROOT, size), fill=OPAQUE)
    shape = ImageChops.lighter(half, half.transpose(Image.Transpose.FLIP_LEFT_RIGHT))
    bx, by, brx, bry = spec.HOPE_BODY
    center = size * 0.5
    ImageDraw.Draw(shape).ellipse((center + (bx - brx) * size, center + (by - bry) * size,
                                   center + (bx + brx) * size, center + (by + bry) * size), fill=OPAQUE)
    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    image.putalpha(shape)
    return shrink(image, (spec.HOPE_BUTTERFLY_SIZE, spec.HOPE_BUTTERFLY_SIZE))


def make_hope_sparkle() -> Image.Image:
    """光の粒: 縦横に長く、斜めに短く伸びる8方向の星。先端の間はくびれさせる。"""
    scale = spec.SUPERSAMPLE
    size = spec.HOPE_SPARKLE_SIZE * scale
    center = size * 0.5
    outline = []
    for i in range(8):
        # 偶数は縦横(長い先端)、奇数は斜め(短い先端)。先端の間にくびれの点を挟む
        tip_angle = math.tau * i / 8
        tip = spec.HOPE_SPARKLE_LONG if i % 2 == 0 else spec.HOPE_SPARKLE_SHORT
        waist_angle = tip_angle + math.tau / 16
        outline.append((center + math.cos(tip_angle) * tip * size, center + math.sin(tip_angle) * tip * size))
        outline.append((center + math.cos(waist_angle) * spec.HOPE_SPARKLE_WAIST * size,
                        center + math.sin(waist_angle) * spec.HOPE_SPARKLE_WAIST * size))
    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    ImageDraw.Draw(image).polygon(outline, fill=(*WHITE, OPAQUE))
    return shrink(image, (spec.HOPE_SPARKLE_SIZE, spec.HOPE_SPARKLE_SIZE))


def make_soft_glow() -> Image.Image:
    """光のにじみ: 中心が一番濃く、外へ滑らかに消える丸。縁では 0 になり、画像の四角い輪郭が見えない。"""
    size = spec.SOFT_GLOW_SIZE
    center = size * 0.5
    alpha = Image.new("L", (size, size), 0)
    pixels = alpha.load()
    for y in range(size):
        for x in range(size):
            distance = ((x + 0.5 - center) ** 2 + (y + 0.5 - center) ** 2) ** 0.5 / center
            if distance < 1.0:
                pixels[x, y] = round(OPAQUE * (1.0 - distance) ** spec.SOFT_GLOW_FALLOFF)
    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    image.putalpha(alpha)
    return image


def _draw_gold_text(image: Image.Image, text: str, width: float, outline_ratio: float, fill: Color,
                    outline_color: Color) -> None:
    """image の中央に、横幅 width(px)の縁取りした文字を描く。タイトルロゴと「BLACKJACK!」で共通の書き方。"""
    w, h = image.size
    draw = ImageDraw.Draw(image)
    size = fit_font_size(card_draw.FONT_PATH, text, width, card_draw.FONT_VARIATION)
    font = load_font(card_draw.FONT_PATH, size, card_draw.FONT_VARIATION)
    draw.text((w * 0.5, h * 0.5), text, font=font, anchor="mm", fill=(*fill, OPAQUE),
              stroke_width=max(1, int(size * outline_ratio)), stroke_fill=(*outline_color, OPAQUE))


def make_title_logo() -> Image.Image:
    """タイトルロゴ: 紺で縁取った金の「PANDORA JACK」と、その上下の雷文の帯。背景は透明。"""
    w, h = spec.TITLE_LOGO_SIZE
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    _draw_gold_text(image, spec.TITLE_LOGO_TEXT, w * spec.TITLE_LOGO_TEXT_WIDTH, spec.TITLE_LOGO_OUTLINE,
                    spec.TITLE_LOGO_FILL, spec.TITLE_LOGO_OUTLINE_COLOR)
    band_left = w * (1.0 - spec.TITLE_LOGO_BAND_WIDTH) * 0.5
    band_right = w - band_left
    band_height = h * spec.TITLE_LOGO_BAND_HEIGHT
    cells = _key_cells_for_height(band_right - band_left, band_height)
    # 上の帯と、それを上下反転した下の帯(雷文の向きを上下で対にする)
    band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    card_draw.draw_key_band(ImageDraw.Draw(band), band_left, h * spec.TITLE_LOGO_BAND_MARGIN, band_right, cells,
                            spec.TITLE_LOGO_BAND_COLOR)
    image.alpha_composite(band)
    image.alpha_composite(band.transpose(Image.Transpose.FLIP_TOP_BOTTOM))
    return image


def make_blackjack_text() -> Image.Image:
    """「BLACKJACK!」: タイトルロゴと同じ、紺で縁取った金文字。背景は透明。"""
    w, h = spec.BLACKJACK_TEXT_SIZE
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    _draw_gold_text(image, spec.BLACKJACK_TEXT, w * spec.BLACKJACK_TEXT_WIDTH, spec.BLACKJACK_OUTLINE,
                    spec.TITLE_LOGO_FILL, spec.TITLE_LOGO_OUTLINE_COLOR)
    return image


def make_hit_text() -> Image.Image:
    """「ヒット!」: 象牙色の文字を紺で太く、その外を金で細く縁取り、右へ傾ける。背景は透明。"""
    font_path = spec.HIT_TEXT_FONT_PATH
    # 和文フォントに無い文字(「〜」など)は □ で描かれるので、描く前に止める(PandoraJack の LESSONS)
    require_glyphs(font_path, spec.HIT_TEXT)
    scale = spec.SUPERSAMPLE
    w, h = (v * scale for v in spec.HIT_TEXT_SIZE)
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    size = fit_font_size(font_path, spec.HIT_TEXT, spec.HIT_TEXT_SIZE[0] * spec.HIT_TEXT_WIDTH) * scale
    font = load_font(font_path, size)
    outline = max(1, int(size * spec.HIT_TEXT_OUTLINE))
    rim = max(1, int(size * spec.HIT_TEXT_RIM))
    center = (w * 0.5, h * 0.5)
    # 外側の金は「紺の縁取りより太い縁取り」として先に描き、その上に紺の縁取りの文字を重ねる
    draw.text(center, spec.HIT_TEXT, font=font, anchor="mm", fill=(*spec.HIT_TEXT_RIM_COLOR, OPAQUE),
              stroke_width=outline + rim, stroke_fill=(*spec.HIT_TEXT_RIM_COLOR, OPAQUE))
    draw.text(center, spec.HIT_TEXT, font=font, anchor="mm", fill=(*spec.HIT_TEXT_FILL, OPAQUE),
              stroke_width=outline, stroke_fill=(*spec.HIT_TEXT_OUTLINE_COLOR, OPAQUE))
    # 右へ傾ける: 出力の (x, y) に、入力の (x + shear * (y - 中心), y) を持ってくる。中心の行は動かない
    shear = spec.HIT_TEXT_SHEAR
    # 傾けるときも縮めるときと同じく、不透明度を掛けた状態で補間して縁に黒がにじまないようにする
    image = image.convert("RGBa").transform((w, h), Image.Transform.AFFINE,
                                            (1.0, shear, -shear * h * 0.5, 0.0, 1.0, 0.0),
                                            resample=Image.Resampling.BICUBIC)
    return shrink(image, spec.HIT_TEXT_SIZE)


def make_hit_focus() -> Image.Image:
    """集中線: 画面の外から中央へ向かって細くなる三角形を、角度と長さを不揃いにして並べる。中央は空ける。"""
    rng = random.Random(spec.HIT_FOCUS_SEED)
    scale = spec.SUPERSAMPLE
    w, h = (v * scale for v in spec.HIT_FOCUS_SIZE)
    half_w, half_h = w * 0.5, h * 0.5
    # 根元は画面の角より外に置き、画面の縁に線の切れ目が見えないようにする
    outer = math.sqrt(2.0)
    mean_step = math.tau / spec.HIT_FOCUS_LINES
    shape = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(shape)
    for i in range(spec.HIT_FOCUS_LINES):
        angle = mean_step * (i + rng.uniform(-spec.HIT_FOCUS_ANGLE_JITTER, spec.HIT_FOCUS_ANGLE_JITTER))
        half_width = mean_step * rng.uniform(*spec.HIT_FOCUS_WIDTH) * 0.5
        inner = rng.uniform(*spec.HIT_FOCUS_INNER)

        def at(angle: float, radius: float) -> Point:
            # 画面の縦横比に合わせた楕円の上で位置を取る(16:9 に広げても中央の空きが楕円のまま保たれる)
            return (half_w + math.cos(angle) * radius * half_w, half_h + math.sin(angle) * radius * half_h)

        draw.polygon([at(angle - half_width, outer), at(angle + half_width, outer), at(angle, inner)], fill=OPAQUE)
    image = Image.new("RGBA", (w, h), (*WHITE, 0))
    image.putalpha(shape)
    return shrink(image, spec.HIT_FOCUS_SIZE)


def make_hit_burst() -> Image.Image:
    """爆発の形: 先端とくぼみを交互に結んだ、ぎざぎざの星形。長さを不揃いにする。"""
    rng = random.Random(spec.HIT_BURST_SEED)
    scale = spec.SUPERSAMPLE
    size = spec.HIT_BURST_SIZE * scale
    center = size * 0.5
    step = math.tau / spec.HIT_BURST_SPIKES
    outline = []
    for i in range(spec.HIT_BURST_SPIKES):
        tip_angle = step * (i + rng.uniform(-spec.HIT_BURST_ANGLE_JITTER, spec.HIT_BURST_ANGLE_JITTER))
        tip = rng.uniform(*spec.HIT_BURST_OUTER) * size
        valley_angle = step * (i + 0.5)
        valley = rng.uniform(*spec.HIT_BURST_INNER) * size
        outline.append((center + math.cos(tip_angle) * tip, center + math.sin(tip_angle) * tip))
        outline.append((center + math.cos(valley_angle) * valley, center + math.sin(valley_angle) * valley))
    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    ImageDraw.Draw(image).polygon(outline, fill=(*WHITE, OPAQUE))
    return shrink(image, (spec.HIT_BURST_SIZE, spec.HIT_BURST_SIZE))


def make_ripple() -> Image.Image:
    """吸い込まれたときの波紋の輪。外側の縁ははっきりさせ、内側へ向かって薄くする。"""
    scale = spec.SUPERSAMPLE
    size = spec.RIPPLE_SIZE * scale
    center = size * 0.5
    outer = size * spec.RIPPLE_RADIUS
    inner = outer - size * spec.RIPPLE_THICKNESS
    alpha = Image.new("L", (size, size), 0)
    pixels = alpha.load()
    for y in range(size):
        for x in range(size):
            distance = ((x + 0.5 - center) ** 2 + (y + 0.5 - center) ** 2) ** 0.5
            if inner <= distance <= outer:
                pixels[x, y] = round(OPAQUE * (distance - inner) / (outer - inner))
    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    image.putalpha(alpha)
    return shrink(image, (spec.RIPPLE_SIZE, spec.RIPPLE_SIZE))


def make_rain_drop() -> Image.Image:
    """細長いしずく。下は円、上へ向かって一点に細くなる。"""
    scale = spec.SUPERSAMPLE
    width, height = (v * scale for v in spec.RAIN_DROP_SIZE)
    radius = width * 0.5
    bottom_center = height - radius
    image = Image.new("RGBA", (width, height), (*WHITE, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((0, bottom_center - radius, width, bottom_center + radius), fill=(*WHITE, OPAQUE))
    draw.polygon([(radius, 0.0), (float(width), bottom_center), (0.0, bottom_center)], fill=(*WHITE, OPAQUE))
    return shrink(image, spec.RAIN_DROP_SIZE)


def _notched_rect(left: float, top: float, right: float, bottom: float, notch: float) -> list[Point]:
    """四隅を四角く欠いた長方形の輪郭(時計回り)。"""
    n = notch
    return [
        (left + n, top), (right - n, top), (right - n, top + n), (right, top + n),
        (right, bottom - n), (right - n, bottom - n), (right - n, bottom), (left + n, bottom),
        (left + n, bottom - n), (left, bottom - n), (left, top + n), (left + n, top + n),
    ]


def _draw_notched_frame(width: int, height: int, notch: float, outer: float, inner_gap: float,
                        inner_line: float, fill_alpha: int) -> Image.Image:
    """四隅を欠いた紺の地に、金の二重線の額。寸法は描く大きさ(px)で受け取る。得点の枠とウィンドウで共通の形。"""
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    # 外側の金の線は、輪郭いっぱいの金を塗ってから、線の太さだけ内側に紺を塗って作る(欠いた角も同じ太さになる)
    draw.polygon(_notched_rect(0, 0, width, height, notch), fill=(*card_spec.COLOR_GOLD, OPAQUE))
    # ImageDraw は塗りを重ねず置き換えるので、内側は紺の半透明になる(下の金は残らない)
    draw.polygon(_notched_rect(outer, outer, width - outer, height - outer, notch),
                 fill=(*card_spec.COLOR_BACK, fill_alpha))
    inset = outer + inner_gap
    # 輪郭を一周させるため、最初の点で閉じる
    inner_outline = _notched_rect(inset, inset, width - inset, height - inset, notch)
    draw.line([*inner_outline, inner_outline[0]], fill=(*card_spec.COLOR_GOLD, OPAQUE),
              width=max(1, int(inner_line)), joint="curve")
    return image


def make_score_frame() -> Image.Image:
    """得点の枠: 四隅を欠いた紺の銘板に、金の二重線。文字は載せない(Unity で載せる)。"""
    scale = spec.SUPERSAMPLE
    width = spec.SCORE_FRAME_WIDTH * scale
    height = spec.SCORE_FRAME_HEIGHT * scale
    image = _draw_notched_frame(width, height, height * spec.SCORE_FRAME_NOTCH, height * spec.SCORE_FRAME_OUTER_LINE,
                                height * spec.SCORE_FRAME_INNER_GAP, height * spec.SCORE_FRAME_INNER_LINE,
                                spec.SCORE_FRAME_FILL_ALPHA)
    return shrink(image, (spec.SCORE_FRAME_WIDTH, spec.SCORE_FRAME_HEIGHT))


def make_message_window() -> Image.Image:
    """厄災の効果を出すウィンドウの枠。得点の枠と同じ形で、線の太さは px で決める(9 スライスで伸ばすため)。"""
    scale = spec.SUPERSAMPLE
    size = spec.MESSAGE_WINDOW_SIZE * scale
    image = _draw_notched_frame(size, size, spec.MESSAGE_WINDOW_NOTCH * scale, spec.MESSAGE_WINDOW_OUTER_LINE * scale,
                                spec.MESSAGE_WINDOW_INNER_GAP * scale, spec.MESSAGE_WINDOW_INNER_LINE * scale,
                                spec.MESSAGE_WINDOW_FILL_ALPHA)
    return shrink(image, (spec.MESSAGE_WINDOW_SIZE, spec.MESSAGE_WINDOW_SIZE))


def make_plate() -> Image.Image:
    """小さな札の枠。ウィンドウと同じ形を細い線で描く(9 スライスで伸ばすため、寸法は px)。"""
    scale = spec.SUPERSAMPLE
    size = spec.PLATE_SIZE * scale
    image = _draw_notched_frame(size, size, spec.PLATE_NOTCH * scale, spec.PLATE_OUTER_LINE * scale,
                                spec.PLATE_INNER_GAP * scale, spec.PLATE_INNER_LINE * scale, spec.PLATE_FILL_ALPHA)
    return shrink(image, (spec.PLATE_SIZE, spec.PLATE_SIZE))


def _horizontal_fade(width: int, height: int, fade_px: float) -> Image.Image:
    """左右の端で 0、端から a_fade(px)の所で不透明になる、横方向の濃さの帯(L)。"""
    fade = Image.new("L", (width, 1), OPAQUE)
    for x in range(width):
        distance = min(x, width - 1 - x)
        if distance < fade_px:
            fade.putpixel((x, 0), round(OPAQUE * distance / fade_px))
    return fade.resize((width, height))


def make_result_header_band() -> Image.Image:
    """結果パネルの見出しの帯: 淡い金の地に上の金の細線。左右の端へ向かって消える。"""
    width, height = spec.RESULT_HEADER_BAND_SIZE
    image = Image.new("RGBA", (width, height), (*card_spec.COLOR_GOLD, spec.RESULT_HEADER_BAND_FILL_ALPHA))
    line = max(1, round(height * spec.RESULT_HEADER_BAND_LINE))
    ImageDraw.Draw(image).rectangle((0, 0, width - 1, line - 1), fill=(*card_spec.COLOR_GOLD, OPAQUE))
    image.putalpha(ImageChops.multiply(image.getchannel("A"),
                                       _horizontal_fade(width, height, width * spec.RESULT_HEADER_BAND_FADE)))
    return image


def _diamond(cx: float, cy: float, radius: float) -> list[Point]:
    return [(cx, cy - radius), (cx + radius, cy), (cx, cy + radius), (cx - radius, cy)]


def make_divider() -> Image.Image:
    """見出しの下の飾り線: 両端へ細く薄く消える横線の中央に、ひし形と左右の小さなひし形。白で描く。"""
    scale = spec.SUPERSAMPLE
    width, height = (v * scale for v in spec.DIVIDER_SIZE)
    center_x, center_y = width * 0.5, height * 0.5
    half = height * spec.DIVIDER_LINE_THICKNESS * 0.5
    taper = width * spec.DIVIDER_TAPER
    line = Image.new("L", (width, height), 0)
    ImageDraw.Draw(line).polygon([(0.0, center_y), (taper, center_y - half), (width - taper, center_y - half),
                                  (float(width), center_y), (width - taper, center_y + half), (taper, center_y + half)],
                                 fill=OPAQUE)
    line = ImageChops.multiply(line, _horizontal_fade(width, height, taper))
    # ひし形は線の上に不透明で重ねる(線が薄くなる区間の外なので、線と同じ濃さになる)
    draw = ImageDraw.Draw(line)
    draw.polygon(_diamond(center_x, center_y, height * spec.DIVIDER_CENTER_DIAMOND), fill=OPAQUE)
    for side in (-1, 1):
        draw.polygon(_diamond(center_x + side * height * spec.DIVIDER_SIDE_OFFSET, center_y,
                              height * spec.DIVIDER_SIDE_DIAMOND), fill=OPAQUE)
    image = Image.new("RGBA", (width, height), (*WHITE, 0))
    image.putalpha(line)
    return shrink(image, spec.DIVIDER_SIZE)


def _tapered_bar(length: float, thickness: float, fade_px: float) -> Image.Image:
    """横向きの線(L)。始まりは一定の太さで、終わりの a_fade(px)の区間で細く薄くなって消える。"""
    width, height = max(1, int(length)), max(2, int(math.ceil(thickness)))
    half = thickness * 0.5
    center = height * 0.5
    fade_start = width - fade_px
    shape = Image.new("L", (width, height), 0)
    ImageDraw.Draw(shape).polygon([(0.0, center - half), (fade_start, center - half), (float(width), center),
                                   (fade_start, center + half), (0.0, center + half)], fill=OPAQUE)
    fade = Image.new("L", (width, 1), OPAQUE)
    for x in range(int(fade_start), width):
        fade.putpixel((x, 0), round(OPAQUE * (width - 1 - x) / fade_px))
    return ImageChops.multiply(shape, fade.resize((width, height)))


def make_victory_corner() -> Image.Image:
    """勝利の装飾の角飾り(左上の隅の向き): 二重の L 字が先へ向かって消え、角に小さなひし形。白で描く。"""
    scale = spec.SUPERSAMPLE
    size = spec.VICTORY_CORNER_SIZE * scale
    alpha = Image.new("L", (size, size), 0)
    for inset_ratio, line_ratio in ((spec.VICTORY_CORNER_OUTER_INSET, spec.VICTORY_CORNER_OUTER_LINE),
                                    (spec.VICTORY_CORNER_INNER_INSET, spec.VICTORY_CORNER_INNER_LINE)):
        inset, thickness = size * inset_ratio, size * line_ratio
        for arm_ratio, vertical in ((spec.VICTORY_CORNER_ARM, False), (spec.VICTORY_CORNER_ARM_VERTICAL, True)):
            # 線は角(内側の端)から外へ伸ばす。角で縦と横が重なるよう、線の太さの半分だけ手前から始める
            length = size * arm_ratio - inset + thickness * 0.5
            bar = _tapered_bar(length, thickness, length * spec.VICTORY_CORNER_FADE)
            start = int(inset - thickness * 0.5)
            if vertical:
                # 横の線を時計回りに 90 度回し、消えていく端を下へ向ける
                bar = bar.transpose(Image.Transpose.ROTATE_270)
            # 先に描いた線と重なる所は、濃い方を残す(角で縦と横が交わる所が薄くならないように)
            alpha.paste(ImageChops.lighter(alpha.crop((start, start, start + bar.width, start + bar.height)), bar),
                        (start, start))
    corner = size * spec.VICTORY_CORNER_OUTER_INSET
    ImageDraw.Draw(alpha).polygon(_diamond(corner, corner, size * spec.VICTORY_CORNER_DIAMOND), fill=OPAQUE)
    image = Image.new("RGBA", (size, size), (*WHITE, 0))
    image.putalpha(alpha)
    return shrink(image, (spec.VICTORY_CORNER_SIZE, spec.VICTORY_CORNER_SIZE))


def make_message_next() -> Image.Image:
    """読み終わりに点滅させる、下向きの金の三角。"""
    scale = spec.SUPERSAMPLE
    size = spec.MESSAGE_NEXT_SIZE * scale
    half_width = size * spec.MESSAGE_NEXT_WIDTH * 0.5
    half_height = size * spec.MESSAGE_NEXT_HEIGHT * 0.5
    center = size * 0.5
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(image).polygon(
        [(center - half_width, center - half_height), (center + half_width, center - half_height),
         (center, center + half_height)], fill=(*card_spec.COLOR_GOLD, OPAQUE))
    return shrink(image, (spec.MESSAGE_NEXT_SIZE, spec.MESSAGE_NEXT_SIZE))


def make_cutin_band(style: spec.BandStyle) -> Image.Image:
    """カットインの帯を描く。斜めに切った帯の本体と、種類によっては左に尾。文字は載せない(Unity で載せる)。"""
    scale = spec.SUPERSAMPLE
    width = spec.BAND_WIDTH * scale
    height = spec.BAND_HEIGHT * scale
    slant = height * spec.BAND_SLANT
    body_left = int(spec.body_left(style, height))

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if style.has_trail:
        _draw_trails(canvas, body_left, height, slant, style.trim)
    canvas.alpha_composite(_make_body(style, width - body_left, height, slant), (body_left, 0))
    return canvas.resize((spec.BAND_WIDTH, spec.BAND_HEIGHT), Image.Resampling.LANCZOS)
