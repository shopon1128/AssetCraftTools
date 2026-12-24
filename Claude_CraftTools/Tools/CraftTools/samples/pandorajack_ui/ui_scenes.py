"""確認用の見本: 書き出した部品を、ゲームの画面のように組んだ絵(ui_defs.py で preview_only のシートにする)。

部品1枚ずつを見るだけでは、色を掛けたとき・9スライスで伸ばしたとき・卓の上に置いたときの見え方が分からないので、
Unity での使い方(色の掛け方・置き方)をまねて並べる。Unity には取り込まない(確認用の出力先の preview_only/ に書かれる)。
和文の文字は、手本に同梱した和文フォントが「ヒット!」用の1書体だけなので、欧文で代用している。

PandoraJack の build_ui.py・build_cards.py の write_*_preview を移したもの。変えたのは、ファイルに保存せず画像を返すこと、
色の掛け方(tinted)と9スライス(nine_slice)を CraftTools の共通の関数にしたこと、卓の色を定数にしたことだけ。
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFont
from ui_api import linear_to_srgb, load_font, nine_slice, tinted

import card_draw
import card_spec
import ui_spec as spec

# 確認用の画像: 背景の灰色と、文字の置き方の見本(和文フォントが無いので欧文で代用)
PREVIEW_BACKGROUND = (60, 60, 60, 255)
PREVIEW_SAMPLE_TEXTS: dict[str, str] = {"CutIn_Hit": "HIT!"}
PREVIEW_TEXT_SIZE: float = 0.38
PREVIEW_GAP: int = 24   # 部品を並べる見本の、部品の間と外周の空き
# バーストの粒の見本: 縦線を並べる数と、雨粒を落とす数(画面の雰囲気を見るための並べ方。Unity では降らせる)
GLOOM_PREVIEW_SIZE: tuple[int, int] = (1280, 720)
GLOOM_PREVIEW_LINES: int = 14
GLOOM_PREVIEW_DROPS: int = 18
GLOOM_PREVIEW_SEED: int = 7
PREVIEW_BUST_TEXT = "BUST..."
STAND_PREVIEW_SIZE: tuple[int, int] = (1280, 400)
# 厄災の見本: 箱から勝者へ飛ぶ蛾と煙の数(画面の雰囲気を見るための並べ方。Unity では飛ばす)
CALAMITY_PREVIEW_SIZE: tuple[int, int] = (1280, 720)
CALAMITY_PREVIEW_MOTHS: int = 18
CALAMITY_PREVIEW_WISPS: int = 45
CALAMITY_PREVIEW_SEED: int = 13
# 厄災のウィンドウの見本: 画面(1280x720)の下に横長のウィンドウを置き、2行の文を載せる
MESSAGE_PREVIEW_SIZE: tuple[int, int] = (1280, 720)
MESSAGE_PREVIEW_WINDOW: tuple[int, int] = (1100, 230)
MESSAGE_PREVIEW_MARGIN: int = 32
MESSAGE_PREVIEW_HEADLINE: tuple[str, str, str] = ("3P is possessed by ", "Hidden First Card", ".")
MESSAGE_PREVIEW_DESCRIPTION = "Your first card is hidden, even from you."
MESSAGE_PREVIEW_FONT_SIZES: tuple[int, int] = (38, 32)
# 文の置き場所(ウィンドウの左上からの距離)。Unity のシーンの配置を、見本の大きさに縮めたもの
MESSAGE_PREVIEW_TEXT_LEFT: int = 74
MESSAGE_PREVIEW_HEADLINE_TOP: int = 44
MESSAGE_PREVIEW_DESCRIPTION_TOP: int = 110
# 希望の見本: 勝者の周りを回る蝶の数と、途中の光の粒の数(画面の大きさは厄災の見本と同じ)
HOPE_PREVIEW_SIZE: tuple[int, int] = CALAMITY_PREVIEW_SIZE
HOPE_PREVIEW_BUTTERFLIES: int = 10
HOPE_PREVIEW_SPARKLES: int = 40
HOPE_PREVIEW_SEED: int = 21
HOPE_PREVIEW_GLOW_SCALE: float = 3.0     # 光のにじみの大きさ(蝶に対する倍率)。Unity の DEF_GLOW_SIZE と同じ
HOPE_PREVIEW_GLOW_ALPHA: float = 0.55
# タイトルの見本: 暗い背景(タイトルは箱だけを暗闇に置く)と、ロゴの横幅(画面の幅に対する割合)
TITLE_PREVIEW_SIZE: tuple[int, int] = (1280, 720)
TITLE_PREVIEW_BACKGROUND = (12, 12, 18, 255)
TITLE_PREVIEW_LOGO_WIDTH: float = 0.7
# 「BLACKJACK!」の見本の横幅(画面の幅に対する割合)
BLACKJACK_PREVIEW_WIDTH: float = 0.75
# ヒットの見本: 画面に置いたときの、帯・文字・爆発の形・火花の大きさ(画面の幅に対する割合)と、火花の数。
# 見た目の釣り合いを確かめるための目安で、シーンの置き方とは連動しない(シーンで調整しても見本は変わらない)
HIT_PREVIEW_SIZE: tuple[int, int] = (1280, 720)
HIT_PREVIEW_BAND_WIDTH: float = 1.0
HIT_PREVIEW_TEXT_WIDTH: float = 0.36
HIT_PREVIEW_BURST_OUTER: float = 0.34
HIT_PREVIEW_BURST_INNER: float = 0.27
HIT_PREVIEW_BURST_INNER_TURN: float = 14.0    # 内の爆発の形を外とずらして回す角度(先端が重ならないように)
HIT_PREVIEW_SPARKS: int = 16
HIT_PREVIEW_SEED: int = 9
HIT_PREVIEW_FOCUS_ALPHA: float = 0.55
# 得点の枠の見本: 4色それぞれの得点の例(16以下 / 17〜20(A を2通りに数える例) / 21 / バースト)を2列に並べる
SCORE_PREVIEW_TEXTS: list[str] = ["12", "7 / 17", "21", "25"]
SCORE_PREVIEW_COLUMNS: int = 2

# 卓のラシャの色(リニア)。PandoraJack の model_spec の TableFelt の値。部品は卓の上に重なるので、この色の上で見る
# (CraftTools の samples/pandorajack/project_defs.py の TableFelt は別の版の値なので、ここでは使わない)
TABLE_FELT_LINEAR: tuple[float, float, float] = (0.33, 0.05, 0.07)
PREVIEW_SCENE_BACKGROUND = (*(linear_to_srgb(c) for c in TABLE_FELT_LINEAR), 255)

# 結果パネルの見本: Unity のシーンの配置(Canvas 1920x1080 の中央からの位置)をそのまま使い、描いてから縮める
RESULT_PREVIEW_CANVAS: tuple[int, int] = (1920, 1080)
RESULT_PREVIEW_PANEL: tuple[int, int] = (1520, 880)
RESULT_PREVIEW_DIM: tuple[int, int, int, int] = (0, 0, 0, 100)       # ScorePanel の暗幕
RESULT_PREVIEW_HEADER_Y: int = 350
RESULT_PREVIEW_DIVIDER_Y: int = 302        # 見出しの帯(高さ 96)の下の縁
RESULT_PREVIEW_ROW_YS: list[int] = [200, 50, -100, -250]
RESULT_PREVIEW_ROW_LINE_YS: list[int] = [125, -25, -175]
RESULT_PREVIEW_HEADER_BAND_WIDTH: int = 1400
RESULT_PREVIEW_ROW_LINE_SIZE: tuple[int, int] = (1300, 10)
# 列の中心(パネルの中央からの x)と、見出し・各行の文字(和文フォントが無いので欧文で代用)
RESULT_PREVIEW_COLUMNS: list[int] = [-650, -450, -30, 375, 600]
RESULT_PREVIEW_HEADERS: list[str] = ["", "SCORE", "RESULT", "HP", "CURSE"]
RESULT_PREVIEW_ROWS: list[list[str]] = [["1P", "21", "WIN", "10", "1"], ["2P", "18", "LOSE  -2", "6", "0"],
                                        ["3P", "BUST", "LOSE  -3", "3", "2"], ["4P", "20", "WIN", "8", "0"]]
RESULT_PREVIEW_FONT_SIZE: int = 56
RESULT_PREVIEW_SCALE: float = 2 / 3
# 札の見本: (左上からの中心, 大きさ, 文字, 文字の大きさ)。Unity の WhoText・HPText・CalamityList・盤面の各席の配置
PLATE_PREVIEW_ITEMS: list[tuple[tuple[int, int], tuple[int, int], str, int]] = [
    ((170, 90), (300, 150), "1P", 72), ((1750, 90), (300, 150), "HP:10", 72),
    ((245, 540), (450, 600), "[ CURSES ]", 42), ((960, 700), (150, 200), "2P", 36),
]
# トランプの一覧画像の縮小率と、1行に並べる枚数・間の空き
CARDS_SHEET_SCALE: float = 0.3
CARDS_SHEET_COLUMNS: int = len(card_spec.RANKS)
CARDS_SHEET_GAP: int = 6
CARDS_SHEET_BACKGROUND = (60, 60, 60, 255)
CARD_COUNT: int = len(card_spec.SUITS) * len(card_spec.RANKS) + 1   # 表 52 枚と裏面

# 見本の大きさ(シートの frame_size。描いた絵の大きさと違えば、CraftTools が止める)
CUTIN_SCENE_SIZE: tuple[int, int] = (spec.BAND_WIDTH + PREVIEW_GAP * 2,
                                     (spec.BAND_HEIGHT + PREVIEW_GAP) * len(spec.BAND_STYLES) + PREVIEW_GAP)
SCORE_SCENE_SIZE: tuple[int, int] = (
    spec.SCORE_FRAME_WIDTH * SCORE_PREVIEW_COLUMNS + PREVIEW_GAP * (SCORE_PREVIEW_COLUMNS + 1),
    (spec.SCORE_FRAME_HEIGHT + PREVIEW_GAP) * math.ceil(len(SCORE_PREVIEW_TEXTS) / SCORE_PREVIEW_COLUMNS) + PREVIEW_GAP)
RESULT_SCENE_SIZE: tuple[int, int] = (int(RESULT_PREVIEW_CANVAS[0] * RESULT_PREVIEW_SCALE),
                                      int(RESULT_PREVIEW_CANVAS[1] * RESULT_PREVIEW_SCALE))
CARDS_SHEET_SIZE: tuple[int, int] = (
    CARDS_SHEET_COLUMNS * (int(card_spec.CARD_WIDTH * CARDS_SHEET_SCALE) + CARDS_SHEET_GAP) + CARDS_SHEET_GAP,
    math.ceil(CARD_COUNT / CARDS_SHEET_COLUMNS) * (int(card_spec.CARD_HEIGHT * CARDS_SHEET_SCALE) + CARDS_SHEET_GAP)
    + CARDS_SHEET_GAP)


def _preview_font(size: int) -> ImageFont.FreeTypeFont:
    return load_font(card_draw.FONT_PATH, size, card_draw.FONT_VARIATION)


def score_frame_scene(frame: Image.Image) -> Image.Image:
    """枠に、得点の色4種の見本を載せて並べた確認用の画像(和文フォントが無いので欧文と数字で代用)。"""
    w, h = spec.SCORE_FRAME_WIDTH, spec.SCORE_FRAME_HEIGHT
    gap = PREVIEW_GAP
    samples = list(zip(SCORE_PREVIEW_TEXTS, spec.SCORE_COLORS.values()))
    sheet = Image.new("RGBA", SCORE_SCENE_SIZE, PREVIEW_SCENE_BACKGROUND)
    label_font = _preview_font(int(h * 0.16))
    score_font = _preview_font(int(h * 0.42))
    for index, (text, color) in enumerate(samples):
        row, col = divmod(index, SCORE_PREVIEW_COLUMNS)
        left, top = gap + col * (w + gap), gap + row * (h + gap)
        sheet.alpha_composite(frame, (left, top))
        draw = ImageDraw.Draw(sheet)
        draw.text((left + w // 2, top + int(h * 0.27)), "TOTAL", font=label_font, fill=(*card_spec.COLOR_GOLD, 255),
                  anchor="mm")
        draw.text((left + w // 2, top + int(h * 0.62)), text, font=score_font, fill=(*color, 255), anchor="mm")
    return sheet


def stand_scene(line: Image.Image) -> Image.Image:
    """卓のラシャの上に、「スタンド」「17 で終了」の間へ金の線を置いた見本(和文フォントが無いので欧文で代用)。"""
    w, h = STAND_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    line = tinted(line.resize((int(w * 0.6), line.height)), spec.STAND_LINE_TINT, 1.0)
    sheet.alpha_composite(line, ((w - line.width) // 2, h // 2 - line.height // 2))
    title_font = _preview_font(96)
    score_font = _preview_font(56)
    draw = ImageDraw.Draw(sheet)
    draw.text((w // 2, h // 2 - 70), "STAND", font=title_font, fill=(*card_spec.COLOR_PAPER, 255), anchor="mm")
    draw.text((w // 2, h // 2 + 60), "17", font=score_font, fill=(*spec.SCORE_COLOR_CAUTION, 255), anchor="mm")
    return sheet


def blackjack_scene(text: Image.Image) -> Image.Image:
    """卓のラシャの上に「BLACKJACK!」を置いた見本(Unity では弾ませ、周りにトランプを弾けさせる)。"""
    w, h = TITLE_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    text_w = int(w * BLACKJACK_PREVIEW_WIDTH)
    text = text.resize((text_w, text_w * text.height // text.width), Image.Resampling.LANCZOS)
    sheet.alpha_composite(text, ((w - text.width) // 2, (h - text.height) // 2))
    return sheet


def hit_scene(band: Image.Image, text: Image.Image, focus: Image.Image, burst: Image.Image,
              sparkle: Image.Image, streak_image: Image.Image) -> Image.Image:
    """卓のラシャの上に、着地の瞬間(集中線・爆発の形・帯・文字・火花・流線)を重ねた見本(Unity では動かす)。"""
    rng = random.Random(HIT_PREVIEW_SEED)
    w, h = HIT_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    sheet.alpha_composite(tinted(focus.resize((w, h), Image.Resampling.LANCZOS), spec.HIT_FOCUS_TINT,
                                 HIT_PREVIEW_FOCUS_ALPHA))
    # 帯は左に尾があるので、文字と爆発の形は画面の中央ではなく帯の本体の中央に置く(シーンでもこの考え方で置いた)
    band_width = int(w * HIT_PREVIEW_BAND_WIDTH)
    band_style = next(s for s in spec.BAND_STYLES if s.name == "CutIn_Hit")
    body_center = (spec.body_left(band_style, spec.BAND_HEIGHT) + spec.BAND_WIDTH) * 0.5 / spec.BAND_WIDTH
    center = (int((w - band_width) / 2 + band_width * body_center), h // 2)

    def paste_at(image: Image.Image, width: int, x: int, angle: float = 0.0) -> None:
        resized = image.resize((width, width * image.height // image.width), Image.Resampling.LANCZOS)
        if angle:
            resized = resized.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
        sheet.alpha_composite(resized, (x - resized.width // 2, center[1] - resized.height // 2))

    paste_at(tinted(burst, spec.HIT_BURST_OUTER_TINT, 1.0), int(w * HIT_PREVIEW_BURST_OUTER), center[0])
    paste_at(tinted(burst, spec.HIT_BURST_INNER_TINT, 1.0), int(w * HIT_PREVIEW_BURST_INNER), center[0],
             HIT_PREVIEW_BURST_INNER_TURN)
    for _ in range(3):
        streak = streak_image.resize((rng.randint(w // 4, w // 2), streak_image.height))
        sheet.alpha_composite(tinted(streak, spec.HIT_FOCUS_TINT, 0.7),
                              (rng.randint(0, w // 3), rng.randint(int(h * 0.3), int(h * 0.7))))
    paste_at(band, band_width, w // 2)
    paste_at(text, int(w * HIT_PREVIEW_TEXT_WIDTH), center[0])
    for _ in range(HIT_PREVIEW_SPARKS):
        angle = rng.uniform(0.0, math.tau)
        distance = rng.uniform(w * 0.12, w * 0.3)
        spark_size = rng.randint(18, 40)
        spark = tinted(sparkle.resize((spark_size, spark_size)), spec.HOPE_SPARKLE_TINT, 1.0)
        sheet.alpha_composite(spark, (int(center[0] + math.cos(angle) * distance - spark_size / 2),
                                      int(center[1] + math.sin(angle) * distance * 0.6 - spark_size / 2)))
    return sheet


def title_scene(logo: Image.Image) -> Image.Image:
    """暗い背景の上にロゴを置き、下にカタカナとスタートの位置を添えた見本(和文フォントが無いので欧文で代用)。"""
    w, h = TITLE_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), TITLE_PREVIEW_BACKGROUND)
    logo_w = int(w * TITLE_PREVIEW_LOGO_WIDTH)
    logo = logo.resize((logo_w, logo_w * logo.height // logo.width), Image.Resampling.LANCZOS)
    sheet.alpha_composite(logo, ((w - logo.width) // 2, int(h * 0.12)))
    font = _preview_font(int(h * 0.05))
    draw = ImageDraw.Draw(sheet)
    draw.text((w // 2, int(h * 0.12) + logo.height + int(h * 0.02)), "(katakana subtitle)", font=font,
              fill=(*card_spec.COLOR_PAPER, 255), anchor="mt")
    return sheet


def hope_scene(butterfly: Image.Image, sparkle: Image.Image, ring: Image.Image, glow: Image.Image) -> Image.Image:
    """卓のラシャの上で、勝者(右上)の周りを回る光る金の蝶と光の粒、金の輪を置いた見本(Unity では動かす)。"""
    rng = random.Random(HOPE_PREVIEW_SEED)
    w, h = HOPE_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    start, goal = (w * 0.15, h * 0.8), (w * 0.72, h * 0.4)
    ring_size = int(h * 0.5)
    sheet.alpha_composite(tinted(ring.resize((ring_size, ring_size)), spec.HOPE_RING_TINT, 0.7),
                          (int(goal[0] - ring_size / 2), int(goal[1] - ring_size / 2)))

    def place(image: Image.Image, size: int, tint: spec.Color, alpha: float, center: tuple[float, float],
              degrees: float) -> None:
        piece = image.resize((size, size)).rotate(degrees, resample=Image.Resampling.BICUBIC, expand=True)
        sheet.alpha_composite(tinted(piece, tint, alpha),
                              (int(center[0] - piece.width / 2), int(center[1] - piece.height / 2)))

    # 箱から勝者へ向かう途中の光の粒と、勝者の周りの輪の上を回る蝶
    for _ in range(HOPE_PREVIEW_SPARKLES):
        t = rng.random()
        x = start[0] + (goal[0] - start[0]) * t + rng.gauss(0, h * 0.05)
        y = start[1] + (goal[1] - start[1]) * t + rng.gauss(0, h * 0.05)
        place(sparkle, int(rng.uniform(0.02, 0.045) * h), spec.HOPE_SPARKLE_TINT, rng.uniform(0.5, 1.0), (x, y),
              rng.uniform(0, 45))
    for i in range(HOPE_PREVIEW_BUTTERFLIES):
        angle = math.tau * i / HOPE_PREVIEW_BUTTERFLIES + rng.uniform(-0.2, 0.2)
        radius = h * rng.uniform(0.12, 0.2)
        center = (goal[0] + math.cos(angle) * radius * 1.6, goal[1] + math.sin(angle) * radius)
        # 輪に沿って回る向き(接線)へ頭を向ける
        heading = math.degrees(angle) + 90
        size = int(rng.uniform(0.06, 0.09) * h)
        # 蝶の後ろに、蝶より大きな光のにじみを重ねて光って見せる(Unity でも同じく後ろに描く)
        place(glow, int(size * HOPE_PREVIEW_GLOW_SCALE), spec.HOPE_GLOW_TINT, HOPE_PREVIEW_GLOW_ALPHA, center, 0)
        place(butterfly, size, spec.HOPE_BUTTERFLY_TINT, 1.0, center, -heading - 90)
    return sheet


def message_window_scene(window: Image.Image, next_: Image.Image) -> Image.Image:
    """ウィンドウの枠を 9 スライスで横長に伸ばし、2行の文(1行目の厄災名だけ紫)と ▼ を載せた見本(和文フォントが無いので欧文で代用)。"""
    w, h = MESSAGE_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    window_w, window_h = MESSAGE_PREVIEW_WINDOW
    window = nine_slice(window, spec.MESSAGE_WINDOW_BORDER, (window_w, window_h))
    left, top = (w - window_w) // 2, h - window_h - MESSAGE_PREVIEW_MARGIN
    sheet.alpha_composite(window, (left, top))
    headline_font, description_font = (_preview_font(size) for size in MESSAGE_PREVIEW_FONT_SIZES)
    draw = ImageDraw.Draw(sheet)
    x = left + MESSAGE_PREVIEW_TEXT_LEFT
    y = top + MESSAGE_PREVIEW_HEADLINE_TOP
    # 1行目は「前・厄災名・後」を続けて書き、厄災名だけを紫にする(Unity ではリッチテキストの色指定)
    before, name, after = MESSAGE_PREVIEW_HEADLINE
    for part, color in ((before, spec.MESSAGE_TEXT_COLOR), (name, spec.MESSAGE_CALAMITY_COLOR),
                        (after, spec.MESSAGE_TEXT_COLOR)):
        draw.text((x, y), part, font=headline_font, fill=(*color, 255))
        x += draw.textlength(part, font=headline_font)
    draw.text((left + MESSAGE_PREVIEW_TEXT_LEFT, top + MESSAGE_PREVIEW_DESCRIPTION_TOP), MESSAGE_PREVIEW_DESCRIPTION,
              font=description_font, fill=(*spec.MESSAGE_TEXT_COLOR, 255))
    sheet.alpha_composite(next_, (left + window_w - spec.MESSAGE_WINDOW_BORDER - next_.width // 2,
                                   top + window_h - spec.MESSAGE_WINDOW_BORDER - next_.height // 2))
    return sheet


def result_scene(window: Image.Image, band: Image.Image, divider: Image.Image, row_line: Image.Image) -> Image.Image:
    """卓のラシャの上に、暗幕・結果パネル(額縁・見出しの帯・飾り線・行の区切り線・文字)を置いた見本。"""
    cw, ch = RESULT_PREVIEW_CANVAS
    sheet = Image.new("RGBA", (cw, ch), PREVIEW_SCENE_BACKGROUND)
    sheet.alpha_composite(Image.new("RGBA", (cw, ch), RESULT_PREVIEW_DIM))
    pw, ph = RESULT_PREVIEW_PANEL
    sheet.alpha_composite(nine_slice(window, spec.MESSAGE_WINDOW_BORDER, (pw, ph)), ((cw - pw) // 2, (ch - ph) // 2))

    def center_at(image: Image.Image, y: int) -> None:
        sheet.alpha_composite(image, ((cw - image.width) // 2, ch // 2 - y - image.height // 2))

    center_at(band.resize((RESULT_PREVIEW_HEADER_BAND_WIDTH, band.height)), RESULT_PREVIEW_HEADER_Y)
    center_at(tinted(divider, spec.DIVIDER_TINT, 1.0), RESULT_PREVIEW_DIVIDER_Y)
    row_line = tinted(row_line.resize(RESULT_PREVIEW_ROW_LINE_SIZE), spec.RESULT_ROW_LINE_TINT,
                      spec.RESULT_ROW_LINE_ALPHA)
    for y in RESULT_PREVIEW_ROW_LINE_YS:
        center_at(row_line, y)
    font = _preview_font(RESULT_PREVIEW_FONT_SIZE)
    draw = ImageDraw.Draw(sheet)
    for x, text in zip(RESULT_PREVIEW_COLUMNS, RESULT_PREVIEW_HEADERS):
        draw.text((cw // 2 + x, ch // 2 - RESULT_PREVIEW_HEADER_Y), text, font=font,
                  fill=(*spec.RESULT_HEADER_TEXT_COLOR, 255), anchor="mm")
    for y, row in zip(RESULT_PREVIEW_ROW_YS, RESULT_PREVIEW_ROWS):
        for x, text in zip(RESULT_PREVIEW_COLUMNS, row):
            draw.text((cw // 2 + x, ch // 2 - y), text, font=font, fill=(*spec.RESULT_VALUE_TEXT_COLOR, 255),
                      anchor="mm")
    return sheet.resize(RESULT_SCENE_SIZE, Image.Resampling.LANCZOS)


def plate_scene(plate: Image.Image) -> Image.Image:
    """卓のラシャの上に、札(手番の人・HP・厄災の一覧・盤面の席)を Unity の配置どおりに置いた見本。"""
    cw, ch = RESULT_PREVIEW_CANVAS
    sheet = Image.new("RGBA", (cw, ch), PREVIEW_SCENE_BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    for (x, y), (w, h), text, size in PLATE_PREVIEW_ITEMS:
        sheet.alpha_composite(nine_slice(plate, spec.PLATE_BORDER, (w, h)), (x - w // 2, y - h // 2))
        text_y = y - h // 2 + size if h > w else y
        draw.text((x, text_y), text, font=_preview_font(size), fill=(*card_spec.COLOR_PAPER, 255), anchor="mm")
    return sheet.resize(RESULT_SCENE_SIZE, Image.Resampling.LANCZOS)


def victory_corner_scene(corner: Image.Image) -> Image.Image:
    """卓のラシャの上に、角飾りを金にして四隅へ反転して置いた見本(Unity でも同じく反転して置く)。"""
    w, h = TITLE_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    corner = tinted(corner, spec.VICTORY_CORNER_TINT, 1.0)
    flips = {
        (0, 0): corner,
        (w - corner.width, 0): corner.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
        (0, h - corner.height): corner.transpose(Image.Transpose.FLIP_TOP_BOTTOM),
        (w - corner.width, h - corner.height): corner.transpose(Image.Transpose.ROTATE_180),
    }
    for position, piece in flips.items():
        sheet.alpha_composite(piece, position)
    return sheet


def calamity_scene(moth_image: Image.Image, wisp_image: Image.Image, ripple_image: Image.Image) -> Image.Image:
    """卓のラシャの上に、箱(左下)から勝者(右上)へうねって飛ぶ、煙をまとった蛾の群れと、勝者の所の波紋を置いた見本(Unity では動かす)。"""
    rng = random.Random(CALAMITY_PREVIEW_SEED)
    w, h = CALAMITY_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    start, goal = (w * 0.15, h * 0.8), (w * 0.85, h * 0.25)

    def path_point(t: float) -> tuple[float, float]:
        # 箱と勝者を結ぶ線から、正弦波でうねらせ、ばらつきを足す
        x = start[0] + (goal[0] - start[0]) * t
        y = start[1] + (goal[1] - start[1]) * t + math.sin(t * math.tau) * h * 0.12 + rng.gauss(0, h * 0.04)
        return x, y

    ripple_size = int(h * 0.5)
    ripple = tinted(ripple_image.resize((ripple_size, ripple_size)), spec.RIPPLE_TINT, 0.8)
    sheet.alpha_composite(ripple, (int(goal[0] - ripple_size / 2), int(goal[1] - ripple_size / 2)))
    # 煙は蛾の後ろに置く(蛾が煙の中に見え隠れするように)
    for _ in range(CALAMITY_PREVIEW_WISPS):
        x, y = path_point(rng.random())
        wisp_size = int(rng.uniform(0.12, 0.22) * h)
        wisp = wisp_image.resize((wisp_size, wisp_size)).rotate(rng.uniform(0, 360), resample=Image.Resampling.BICUBIC,
                                                            expand=True)
        sheet.alpha_composite(tinted(wisp, spec.WISP_TINT, rng.uniform(0.35, 0.7)),
                              (int(x - wisp.width / 2), int(y - wisp.height / 2)))
    heading = math.degrees(math.atan2(goal[1] - start[1], goal[0] - start[0]))
    for _ in range(CALAMITY_PREVIEW_MOTHS):
        x, y = path_point(rng.random())
        moth_size = int(rng.uniform(0.05, 0.08) * h)
        # 画像の頭は上を向いているので、進む向きへ回す(画像の回転は反時計回り、y は下向き)
        moth = moth_image.resize((moth_size, moth_size)).rotate(-(heading + rng.uniform(-30, 30)) - 90,
                                                            resample=Image.Resampling.BICUBIC, expand=True)
        sheet.alpha_composite(tinted(moth, spec.MOTH_TINT, rng.uniform(0.5, 0.85)),
                              (int(x - moth.width / 2), int(y - moth.height / 2)))
    return sheet


def gloom_scene(line_image: Image.Image, drop_image: Image.Image) -> Image.Image:
    """卓のラシャの上に、縦線・雨粒・「バースト…」を置いた、画面の雰囲気の見本(Unity では動かす)。"""
    rng = random.Random(GLOOM_PREVIEW_SEED)
    w, h = GLOOM_PREVIEW_SIZE
    sheet = Image.new("RGBA", (w, h), PREVIEW_SCENE_BACKGROUND)
    # どんよりさせるため、画面全体を暗い紺で少し覆う(Unity でも同じく暗幕を掛ける想定)
    sheet.alpha_composite(Image.new("RGBA", (w, h), (*card_spec.COLOR_BACK, 140)))
    for _ in range(GLOOM_PREVIEW_LINES):
        scale = rng.uniform(0.5, 1.0)
        line = line_image.resize((int(line_image.width * scale), int(line_image.height * scale)))
        sheet.alpha_composite(tinted(line, spec.GLOOM_TINT, rng.uniform(0.35, 0.7)),
                              (rng.randint(0, w - line.width), rng.randint(-line.height // 3, h // 3)))
    for _ in range(GLOOM_PREVIEW_DROPS):
        scale = rng.uniform(0.5, 0.9)
        drop = drop_image.resize((int(drop_image.width * scale), int(drop_image.height * scale)))
        sheet.alpha_composite(tinted(drop, spec.GLOOM_TINT, 0.85),
                              (rng.randint(0, w - drop.width), rng.randint(0, h - drop.height)))
    font = _preview_font(110)
    ImageDraw.Draw(sheet).text((w // 2, int(h * 0.62)), PREVIEW_BUST_TEXT, font=font,
                               fill=(*spec.GLOOM_TEXT_COLOR, 255), anchor="mm")
    return sheet


def cutin_scene(bands: dict[str, Image.Image]) -> Image.Image:
    """帯を灰色の上に並べ、文字の置き方の見本を重ねた確認用の画像。bands は帯の名前 → 画像。"""
    gap = PREVIEW_GAP
    sheet = Image.new("RGBA", CUTIN_SCENE_SIZE, PREVIEW_BACKGROUND)
    font = _preview_font(int(spec.BAND_HEIGHT * PREVIEW_TEXT_SIZE))
    for index, style in enumerate(spec.BAND_STYLES):
        top = gap + index * (spec.BAND_HEIGHT + gap)
        sheet.alpha_composite(bands[style.name], (gap, top))
        center_x = gap + (spec.body_left(style, spec.BAND_HEIGHT) + spec.BAND_WIDTH) * 0.5
        ImageDraw.Draw(sheet).text((center_x, top + spec.BAND_HEIGHT * 0.5), PREVIEW_SAMPLE_TEXTS[style.name],
                                   font=font, fill=(*spec.TEXT_COLOR, 255), anchor="mm")
    return sheet


def cards_sheet(cards: list[Image.Image]) -> Image.Image:
    """全カードを一覧の順(スートごとに A〜K、最後に裏面)に並べた確認用の画像。"""
    w = int(card_spec.CARD_WIDTH * CARDS_SHEET_SCALE)
    h = int(card_spec.CARD_HEIGHT * CARDS_SHEET_SCALE)
    gap = CARDS_SHEET_GAP
    sheet = Image.new("RGBA", CARDS_SHEET_SIZE, CARDS_SHEET_BACKGROUND)
    for index, image in enumerate(cards):
        row, col = divmod(index, CARDS_SHEET_COLUMNS)
        card = image.resize((w, h), Image.Resampling.LANCZOS)
        sheet.alpha_composite(card, (gap + col * (w + gap), gap + row * (h + gap)))
    return sheet
