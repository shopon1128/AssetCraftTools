"""UI 用の画像(カットインの帯など)の定義。

ここはデータだけを置く。描画は ui_draw.py、検証は ui_checks.py、確認用の見本は ui_scenes.py、
書き出す画像の一覧は ui_defs.py。
色はトランプ(card_spec.py)と同じものを使い、カードと UI を同じ世界の物に見せる。

## 座標の約束

位置と大きさは**帯の高さに対する割合**で書く(幅は帯ごとに違っても形が崩れないようにするため)。
左上が原点、y は下向き。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import card_spec

Color = tuple[int, int, int]

# 内部では何倍の大きさで描いてから縮めるか。斜めの縁を滑らかにするため
SUPERSAMPLE: int = 4

# ----------------------------------------------------------------------
# カットインの帯
# ----------------------------------------------------------------------

# 出力の大きさ(px)。Unity の Canvas の基準解像度 1920x1080 の横幅を覆い、
# テクスチャ圧縮が前提にする 4 の倍数にする
BAND_WIDTH: int = 2048
BAND_HEIGHT: int = 320

# 帯の両端を斜めに切る量(高さに対する割合)。上辺は右へ、下辺は左へずらし、左から右へ進む形にする
BAND_SLANT: float = 0.45
# 帯の左にある、速さを示す尾の領域の幅(高さに対する割合)。尾のある帯は、本体がこの右から始まる
# (尾の無い帯は左端から始まる)
TRAIL_LENGTH: float = 1.6

# 縁の金の線と、その内側の雷文
EDGE_LINE: float = 0.025         # 外側の金の線の太さ
KEY_BAND_GAP: float = 0.025      # 外側の線と雷文の間
KEY_BAND_HEIGHT: float = 0.11    # 雷文の帯の高さ。マスの数はこの高さから決める
INNER_LINE: float = 0.010        # 雷文の内側の細い金の線
INNER_LINE_GAP: float = 0.020    # 雷文と内側の線の間

# 尾: 帯の左端から伸びる横線。(縦の位置, 太さ, 長さ)。いずれも高さに対する割合。
# 端に向かって薄くなる
TRAILS: list[tuple[float, float, float]] = [
    (0.30, 0.040, 1.20),
    (0.50, 0.060, 1.55),
    (0.70, 0.040, 1.00),
]


@dataclass(frozen=True)
class BandStyle:
    """帯の1種類。ヒットとスタンドで色と勢いを変える(企画書: スタンドはヒットより落ち着いた感じ)。"""

    name: str           # ファイル名(拡張子なし)。Unity 側はこの名前で探す
    fill: Color         # 帯の地
    trim: Color         # 縁の線と雷文
    has_trail: bool     # 速さを示す尾を付けるか


# 書き出す帯の一覧。スタンドのカットインを作るときはここに1行足し、確認用の見本の文字(ui_scenes.PREVIEW_SAMPLE_TEXTS)にも足す
BAND_STYLES: list[BandStyle] = [
    BandStyle("CutIn_Hit", card_spec.COLOR_RED, card_spec.COLOR_GOLD, True),
]


def body_left(style: BandStyle, height: float) -> float:
    """帯の本体の左端(px)。尾のある帯は尾の分だけ右から始める。描画と検証で同じ位置を使う。"""
    return height * TRAIL_LENGTH if style.has_trail else 0.0

# 帯の上に載せる文字の色(Unity の TextMeshPro で載せる)。コントラストの検証に使う
TEXT_COLOR: Color = card_spec.COLOR_PAPER

# ----------------------------------------------------------------------
# 得点の枠(画面上側の中央に置く銘板)
# ----------------------------------------------------------------------

SCORE_FRAME_NAME = "ScoreFrame"
SCORE_FRAME_WIDTH: int = 768
SCORE_FRAME_HEIGHT: int = 224
# 地の不透明度(0〜255)。少しだけ透かして、後ろの卓が感じられるようにする
SCORE_FRAME_FILL_ALPHA: int = 235
# 四隅を四角く欠く大きさ(高さに対する割合)。古典的な額の形にする
SCORE_FRAME_NOTCH: float = 0.16
# 外側の金の線と、その内側の細い線(高さに対する割合)。カードの絵札の額と同じ二重線
SCORE_FRAME_OUTER_LINE: float = 0.03
SCORE_FRAME_INNER_GAP: float = 0.035
SCORE_FRAME_INNER_LINE: float = 0.012

# 得点の文字の色(Unity の TextMeshPro で使う)。21 に近いほど注意を引く色にし、バーストは赤にする。
# どれも枠の地(紺)の上で読めること(大きな文字の基準 3:1 以上)を build_ui.py で確かめる
SCORE_COLOR_NORMAL: Color = card_spec.COLOR_PAPER      # 16 以下
SCORE_COLOR_CAUTION: Color = (222, 184, 96)            # 17〜20: カードの金を明るくしたもの
SCORE_COLOR_TWENTY_ONE: Color = (255, 221, 120)        # 21: さらに明るい金
SCORE_COLOR_BUST: Color = (232, 86, 72)                # バースト: カードの赤は紺の上で暗すぎるので明るくする
MIN_SCORE_CONTRAST: float = 3.0
# 得点の色の一覧(検証でコントラストを確かめ、確認用の見本で4色を並べる)
SCORE_COLORS: dict[str, Color] = {
    "16以下": SCORE_COLOR_NORMAL,
    "17〜20": SCORE_COLOR_CAUTION,
    "21": SCORE_COLOR_TWENTY_ONE,
    "バースト": SCORE_COLOR_BUST,
}

# ----------------------------------------------------------------------
# 厄災の効果を出す、画面下の RPG 風のウィンドウ
# ----------------------------------------------------------------------

# 得点の枠と同じ作り(紺の地・金の二重線・四隅を欠いた形)にして、同じ画面の部品に見せる。
# 文章の長さに合わせて横長に伸ばすので、Unity では 9 スライス(四隅を伸ばさない)で使う。
# そのため線の太さや角の大きさは、画像の大きさに対する割合ではなく px で持つ(伸ばしても太さが変わらないように)
MESSAGE_WINDOW_NAME = "MessageWindow"
MESSAGE_WINDOW_SIZE: int = 256          # 正方形。真ん中は伸ばされるだけなので小さくてよい
MESSAGE_WINDOW_NOTCH: int = 36          # 四隅を四角く欠く大きさ
MESSAGE_WINDOW_OUTER_LINE: int = 7      # 外側の金の線
MESSAGE_WINDOW_INNER_GAP: int = 8       # 外側の線と内側の線の間
MESSAGE_WINDOW_INNER_LINE: int = 3      # 内側の細い金の線
# 9 スライスの縁の幅。欠いた角と二重線がすべて収まる幅にする(Unity の Sprite Border に同じ値を入れる)
MESSAGE_WINDOW_BORDER: int = 56
# 地の不透明度。文章を読ませるので、得点の枠より少し濃くして後ろの卓を透かしすぎない
MESSAGE_WINDOW_FILL_ALPHA: int = 240

# 読み終わりに右下で点滅させる ▼。カードの金
MESSAGE_NEXT_NAME = "MessageWindow_Next"
MESSAGE_NEXT_SIZE: int = 64
MESSAGE_NEXT_WIDTH: float = 0.75        # 三角の幅(画像の幅に対する割合)
MESSAGE_NEXT_HEIGHT: float = 0.55       # 三角の高さ(画像の高さに対する割合)

# 文字の色(Unity の TextMeshPro で使う)。厄災名は紫で強調し、説明と誰にの文は象牙色。
# どちらも紺の地の上で本文の基準(4.5:1)以上で読めることを build_ui.py で確かめる
MESSAGE_TEXT_COLOR: Color = card_spec.COLOR_PAPER
MESSAGE_CALAMITY_COLOR: Color = (196, 140, 255)
MIN_MESSAGE_CONTRAST: float = 4.5

# ----------------------------------------------------------------------
# バースト: 漫画の「ズーン」の粒(縦線・どんより雲・雨粒)
# ----------------------------------------------------------------------

# どれも白で描き、Unity 側で青灰色を掛けて使う(色の調整を画像の作り直しなしでできるように)。
# ぼやけた丸ではなく、輪郭のはっきりした漫画の記号にする

# 縦線: 落ち込んだときに画面に降りる、漫画の縦線。両端を細くして筆で引いたように見せる
GLOOM_LINE_NAME = "Gloom_Line"
GLOOM_LINE_SIZE: tuple[int, int] = (32, 512)
GLOOM_LINE_WIDTH: float = 0.5           # 一番太い所の幅(画像の幅に対する割合)
GLOOM_LINE_TAPER: float = 0.25          # 両端から細くなり始めるまでの長さ(画像の高さに対する割合)

# 雨粒: 細長いしずく。下が丸く、上へ細くなる
RAIN_DROP_NAME = "Rain_Drop"
RAIN_DROP_SIZE: tuple[int, int] = (32, 96)

# ----------------------------------------------------------------------
# スタンド: 金の細い横線
# ----------------------------------------------------------------------

# 「スタンド」と「17 で終了」の間に、中央から左右へ伸ばす線。ヒットの勢いと対にして、品のある終わり方にする。
# 白で描き、Unity の Image の色で金にする
STAND_LINE_NAME = "Stand_Line"
STAND_LINE_SIZE: tuple[int, int] = (1024, 16)
STAND_LINE_THICKNESS: float = 0.375     # 中ほどの太さ(画像の高さに対する割合)
STAND_LINE_TAPER: float = 0.35          # 両端から細く・薄くなり始めるまでの長さ(画像の幅に対する割合)
# 線に掛ける色の見本(Unity の Image の色)。カードの金
STAND_LINE_TINT: Color = card_spec.COLOR_GOLD

# ----------------------------------------------------------------------
# 厄災の獲得: 黒い蛾の群れ・まとう煙・吸い込まれたときの波紋
# ----------------------------------------------------------------------

# ギリシャ神話で、箱から災いが羽の生えたものとして飛び出した、という語りにちなむ。蛾は煙をまとって飛ぶ。
# どれも白で描き、Unity の SpriteRenderer の色で紫がかった黒にする

# 蛾の影絵(上から見た形)。頭が画像の上を向く。座標は画像の幅に対する割合(中心が原点、y は下向き)で、右半分だけ書いて左右反転する。
# 虫らしさが強すぎて気持ち悪く見えたため、触角や翅の模様は描かず、煙の中に見え隠れする影だけにする
MOTH_NAME = "Calamity_Moth"
MOTH_SIZE: int = 256
MOTH_FOREWING: list[tuple[float, float]] = [     # 前翅: 胴の付け根から右上へ大きく張り出す
    (0.02, -0.08), (0.18, -0.30), (0.40, -0.38), (0.47, -0.30), (0.42, -0.10), (0.26, 0.02), (0.03, 0.02),
]
MOTH_HINDWING: list[tuple[float, float]] = [     # 後翅: 前翅の下に小さく丸く
    (0.03, 0.00), (0.24, 0.02), (0.33, 0.14), (0.28, 0.28), (0.14, 0.32), (0.03, 0.16),
]
MOTH_BODY: tuple[float, float, float, float] = (0.0, 0.0, 0.045, 0.30)   # 胴の楕円(中心 x, 中心 y, 横の半径, 縦の半径)

# 渦を巻く煙の筋(墨を水に垂らしたような形)。ぼやけた丸は印象が悪いので、輪郭ははっきりさせ、濃さを筋に沿って変える。
# 中心から外へ渦を巻く線に沿って円を並べて描く。(始まりの半径, 終わりの半径, 始まりの角度(度), 巻く回数, 一番太い所の幅)。
# 半径と幅は画像の幅に対する割合。始まり(外側)から太くなり、一番太い所から終わり(内側)へ細く薄くなる
WISP_NAME = "Calamity_Wisp"
WISP_SIZE: int = 256
WISP_STRANDS: list[tuple[float, float, float, float, float]] = [
    (0.40, 0.06, 200.0, 1.15, 0.13),     # 太い本筋
    (0.36, 0.16, 20.0, 0.55, 0.06),      # 反対側から巻き込む細い枝
]
WISP_SAMPLES: int = 600            # 1本の筋に並べる円の数(縁がガタつかない程度に細かく)
WISP_THICK_POINT: float = 0.25     # 一番太くなる位置(筋の長さに対する割合)
WISP_TAIL_ALPHA: float = 0.25      # 筋の終わりの濃さ(一番太い所に対する割合)

# 吸い込まれたときに広がる波紋の輪。外側の縁ははっきり、内側へ向かって薄くなる(衝撃波のように)
RIPPLE_NAME = "Calamity_Ripple"
RIPPLE_SIZE: int = 256
RIPPLE_RADIUS: float = 0.46        # 外側の縁の半径(画像の幅に対する割合)
RIPPLE_THICKNESS: float = 0.10     # 輪の太さ(画像の幅に対する割合)

# 色の見本(Unity の SpriteRenderer の色)。紫がかった黒(蛾)、それより少し明るく卓から浮く煙、暗い紫(波紋)
MOTH_TINT: Color = (46, 24, 58)
WISP_TINT: Color = (70, 40, 95)
RIPPLE_TINT: Color = (110, 60, 150)

# ----------------------------------------------------------------------
# 決着: 箱から勝者へ飛ぶ「希望」(金色に輝く蝶の群れと光の粒)
# ----------------------------------------------------------------------

# 厄災の黒い蛾と対にする。蛾は角ばった翅の影、蝶は丸く大きな翅にして、形でも「希望」と分かるようにする。
# どれも白で描き、Unity の SpriteRenderer の色で金色にする。最後に広がる輪は、厄災の波紋の画像を金色で使う

# 蝶の影絵(上から見た形)。頭が画像の上を向く。右半分の翅を回した楕円で描いて左右反転する。
# (中心 x, 中心 y, 横の半径, 縦の半径, 回す角度(度、時計回り))。座標は画像の幅に対する割合(中心が原点、y は下向き)
HOPE_BUTTERFLY_NAME = "Hope_Butterfly"
HOPE_BUTTERFLY_SIZE: int = 256
HOPE_FOREWING: tuple[float, float, float, float, float] = (0.22, -0.14, 0.24, 0.17, -30.0)
HOPE_HINDWING: tuple[float, float, float, float, float] = (0.15, 0.17, 0.14, 0.17, 25.0)
HOPE_BODY: tuple[float, float, float, float] = (0.0, 0.0, 0.035, 0.27)   # 胴の楕円(中心 x, 中心 y, 横の半径, 縦の半径)
# 翅の付け根。前翅と後翅の楕円だけでは胴との間に小さな隙間が空き、穴のように見えたので、付け根を埋める楕円を重ねる
HOPE_WING_ROOT: tuple[float, float, float, float, float] = (0.07, 0.02, 0.08, 0.13, 0.0)
HOPE_ELLIPSE_POINTS: int = 180     # 回した楕円を多角形で描くときの点の数(縁がガタつかない程度に細かく)

# 光の粒: 縦横に長く伸び、斜めに短く伸びる星。ぼやけた丸ではなく、輪郭のはっきりした記号にする
HOPE_SPARKLE_NAME = "Hope_Sparkle"
HOPE_SPARKLE_SIZE: int = 64
HOPE_SPARKLE_LONG: float = 0.47    # 縦横の先端までの長さ(画像の幅に対する割合)
HOPE_SPARKLE_SHORT: float = 0.2    # 斜めの先端までの長さ
HOPE_SPARKLE_WAIST: float = 0.06   # 先端と先端の間のくびれ

# 光のにじみ: 中心が一番濃く、外へ滑らかに消える丸。蝶の後ろに重ねて光って見せ、勝者に届いたときの閃光にも使う。
# 輪郭のはっきりした蝶・光の粒と組み合わせ、ぼやけた丸だけが目立たないようにする
SOFT_GLOW_NAME = "Soft_Glow"
SOFT_GLOW_SIZE: int = 128
SOFT_GLOW_FALLOFF: float = 2.2     # 濃さ = (1 - 中心からの距離 / 半径) ^ この値。大きいほど中心に光が集まる

# 色の見本(Unity の SpriteRenderer の色)。蝶は明るい金、光の粒はさらに白に近い金、輪は金
HOPE_BUTTERFLY_TINT: Color = (255, 210, 100)
HOPE_SPARKLE_TINT: Color = (255, 240, 185)
HOPE_RING_TINT: Color = (255, 215, 120)
HOPE_GLOW_TINT: Color = (255, 225, 140)

# ----------------------------------------------------------------------
# タイトルロゴ
# ----------------------------------------------------------------------

# 「PANDORA JACK」をカードと同じ書体(Cinzel)の金文字にし、紺で縁取る。上下にカードの裏と同じ雷文の帯を付け、
# カード・箱と同じ世界の物に見せる。カタカナの「パンドラジャック」は和文が無い書体なので、Unity の TextMeshPro で下に重ねる。
# 暗い背景(箱だけを暗闇に置くタイトル)の上に置く。寸法は画像の大きさに対する割合
TITLE_LOGO_NAME = "TitleLogo"
TITLE_LOGO_SIZE: tuple[int, int] = (2048, 480)
TITLE_LOGO_TEXT = "PANDORA JACK"
TITLE_LOGO_TEXT_WIDTH: float = 0.86     # 文字の横幅(画像の幅に対する割合)。文字の大きさはこの幅に合わせて決める
TITLE_LOGO_OUTLINE: float = 0.05        # 縁取りの太さ(文字の大きさに対する割合)
TITLE_LOGO_BAND_WIDTH: float = 0.78     # 雷文の帯の横幅(画像の幅に対する割合)
TITLE_LOGO_BAND_HEIGHT: float = 0.075   # 雷文の帯の高さ(画像の高さに対する割合)
TITLE_LOGO_BAND_MARGIN: float = 0.06    # 帯と画像の上下の端の間(画像の高さに対する割合)
TITLE_LOGO_FILL: Color = (240, 200, 110)          # 文字の金。カードの金より明るくし、暗い背景で光って見せる
TITLE_LOGO_OUTLINE_COLOR: Color = card_spec.COLOR_BACK
TITLE_LOGO_BAND_COLOR: Color = card_spec.COLOR_GOLD
MIN_TITLE_CONTRAST: float = 3.0         # 文字の金と縁取りの紺のコントラスト(大きな文字の基準)

# ----------------------------------------------------------------------
# ブラックジャックの演出の文字
# ----------------------------------------------------------------------

# タイトルロゴと同じ書体・色(紺で縁取った金文字)にして、同じゲームの見せ場に見せる。誰のブラックジャックかは Unity で下に重ねる。
# 弾ませて大きく出すので、縁取りはロゴより太くし、明るい卓の上でも輪郭が立つようにする
BLACKJACK_TEXT_NAME = "Blackjack_Text"
BLACKJACK_TEXT_SIZE: tuple[int, int] = (1800, 360)
BLACKJACK_TEXT = "BLACKJACK!"
BLACKJACK_TEXT_WIDTH: float = 0.9       # 文字の横幅(画像の幅に対する割合)
BLACKJACK_OUTLINE: float = 0.07         # 縁取りの太さ(文字の大きさに対する割合)

# ----------------------------------------------------------------------
# 小さな札(手番の人・HP・厄災の一覧・盤面の各席)
# ----------------------------------------------------------------------

# ウィンドウと同じ形(紺の地・金の二重線・四隅を欠く)を、小さな札に合う細さにしたもの。
# 札ごとに大きさが違う(300x150 〜 450x600)ので、9 スライスで伸ばす。線の太さと角は px で持つ
PLATE_NAME = "Plate"
PLATE_SIZE: int = 128
PLATE_NOTCH: int = 18
PLATE_OUTER_LINE: int = 4
PLATE_INNER_GAP: int = 5
PLATE_INNER_LINE: int = 2
# 9 スライスの縁の幅。欠いた角と二重線がすべて収まる幅(Unity の Sprite Border に同じ値を入れる)。
# 一番小さい札(盤面の各席 150x200)の幅の半分より小さくする
PLATE_BORDER: int = 32
# 地の不透明度。いつも画面に出ている札なので、ウィンドウより薄くして卓とキャラクターを透かす
PLATE_FILL_ALPHA: int = 215

# ----------------------------------------------------------------------
# 結果パネル(ラウンドの終わりの成績表)
# ----------------------------------------------------------------------

# 外枠は厄災のウィンドウの枠(MessageWindow)を 9 スライスで大きく伸ばして使う。ここではその中に置く飾りを定義する。
# 文字の色: 見出し(得点・勝敗・HP・厄災)は金、各行の値は象牙色。チュートリアルの見出し・本文と同じ組み合わせ
RESULT_HEADER_TEXT_COLOR: Color = (222, 184, 96)
RESULT_VALUE_TEXT_COLOR: Color = card_spec.COLOR_PAPER

# 見出しの行の後ろに敷く帯。淡い金の地に、上の金の細線。左右の端へ向かって消える(枠の線とぶつからないように)。
# 下の縁には飾り線(Divider_Ornament)を重ねるので、細線は上だけにする(二重の線に見えないように)。
# 横に伸ばして使う(縦の寸法は変えない)ので、線は横線だけにする
RESULT_HEADER_BAND_NAME = "Result_HeaderBand"
RESULT_HEADER_BAND_SIZE: tuple[int, int] = (1024, 96)
RESULT_HEADER_BAND_FILL_ALPHA: int = 46     # 帯の地の金の不透明度(紺の上に淡く敷く)
RESULT_HEADER_BAND_LINE: float = 0.04       # 上の細線の太さ(高さに対する割合)
RESULT_HEADER_BAND_FADE: float = 0.12       # 左右の端から消え始めるまでの長さ(幅に対する割合)

# 見出しの下に引く飾り線: 両端へ細く消える横線の中央に、ひし形と、その左右に小さなひし形。
# 白で描き、Unity の Image の色で金にする(スタンドの線と同じ扱い)。ひし形が歪まないよう、画像と同じ縦横比で置く
DIVIDER_NAME = "Divider_Ornament"
DIVIDER_SIZE: tuple[int, int] = (1280, 48)
DIVIDER_LINE_THICKNESS: float = 0.08        # 横線の太さ(高さに対する割合)
DIVIDER_TAPER: float = 0.3                  # 両端から細く・薄くなり始めるまでの長さ(幅に対する割合)
DIVIDER_CENTER_DIAMOND: float = 0.42        # 中央のひし形の半径(高さに対する割合)
DIVIDER_SIDE_DIAMOND: float = 0.2           # 左右の小さなひし形の半径
DIVIDER_SIDE_OFFSET: float = 1.6            # 小さなひし形の中心と中央の距離(高さに対する割合)
DIVIDER_TINT: Color = card_spec.COLOR_GOLD

# 各行の間の区切り線は、スタンドの金の線(Stand_Line)を薄い金で使う(新しい画像は作らない)
RESULT_ROW_LINE_TINT: Color = card_spec.COLOR_GOLD
RESULT_ROW_LINE_ALPHA: float = 0.45
MIN_RESULT_CONTRAST: float = 4.5

# ----------------------------------------------------------------------
# 決着の勝利の装飾: 画面の四隅の金の角飾り
# ----------------------------------------------------------------------

# 隅に沿った二重の L 字(外は太く、内は細い)と、角の小さなひし形。線は先へ向かって細く薄く消える。
# 左上の隅に置く向きで白く描き、Unity で金の色を掛け、ほかの隅には反転して使う。
# 隅に散らしたトランプ・金の蝶・光の粒(VictoryDecoration)を、額のようにまとめる。寸法は画像の一辺に対する割合
VICTORY_CORNER_NAME = "Victory_Corner"
VICTORY_CORNER_SIZE: int = 320
VICTORY_CORNER_OUTER_INSET: float = 0.08      # 外の線の、画像の端からの距離
VICTORY_CORNER_OUTER_LINE: float = 0.02       # 外の線の太さ
VICTORY_CORNER_INNER_INSET: float = 0.125     # 内の線の、画像の端からの距離
VICTORY_CORNER_INNER_LINE: float = 0.008      # 内の線の太さ
VICTORY_CORNER_ARM: float = 0.94              # 横の線の長さ(画像の端から測った、線の終わりの位置)
VICTORY_CORNER_ARM_VERTICAL: float = 0.66     # 縦の線の長さ(画面は横長なので、縦は短くする)
VICTORY_CORNER_FADE: float = 0.4              # 線の終わりから、細く薄くなり始めるまでの長さ(線の長さに対する割合)
VICTORY_CORNER_DIAMOND: float = 0.047         # 角のひし形の半径
VICTORY_CORNER_TINT: Color = card_spec.COLOR_GOLD

# 「バースト…」の文字の色の見本(Unity の TextMeshPro で使う)。くすんだ青で、どんよりさせる
GLOOM_TEXT_COLOR: Color = (110, 127, 163)
# 粒に掛ける色の見本(Unity の Image の色)。青灰色
GLOOM_TINT: Color = (126, 140, 170)

# ----------------------------------------------------------------------
# ヒット: 漫画の「ドン!」(文字・集中線・爆発の形)
# ----------------------------------------------------------------------

# バーストの「ズーン」と対になる、攻めの勢いの演出。ブラックジャック(金・花火)と見分けられるよう、赤と白の衝撃で見せる。
# 流線は Stand_Line、火花は Hope_Sparkle、閃光は色だけの Image を流用し、ここでは新しく要る3枚だけを描く

# 「ヒット!」の文字。カードの書体(Cinzel)には和文が無いので、Unity の文字と同じ M PLUS 系の一番太い書体を使う。
# 象牙色の地を紺で太く縁取り、さらに外側を金で細く縁取る(赤い帯の上でも、紺の縁が帯から文字を切り離す)。
# 勢いを出すため右へ傾ける
HIT_TEXT_NAME = "Hit_Text"
HIT_TEXT_SIZE: tuple[int, int] = (1200, 400)
HIT_TEXT = "ヒット!"
# 書体は手本の fonts/ に同梱した(OFL)。PandoraJack ではプロジェクトの TextMesh Pro の和文フォントを指していた
HIT_TEXT_FONT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "MPLUS1-Black.ttf")
HIT_TEXT_WIDTH: float = 0.78            # 傾ける前の文字の横幅(画像の幅に対する割合)
HIT_TEXT_OUTLINE: float = 0.085         # 紺の縁取りの太さ(文字の大きさに対する割合)
HIT_TEXT_RIM: float = 0.035             # 紺の外側の金の縁取りの太さ(文字の大きさに対する割合)
HIT_TEXT_SHEAR: float = 0.22            # 右への傾き(上へ 1 進むごとに右へずれる量)
HIT_TEXT_FILL: Color = card_spec.COLOR_PAPER
HIT_TEXT_OUTLINE_COLOR: Color = card_spec.COLOR_BACK
HIT_TEXT_RIM_COLOR: Color = TITLE_LOGO_FILL     # タイトルロゴの明るい金
MIN_HIT_TEXT_CONTRAST: float = 4.5      # 文字の地と紺の縁取りのコントラスト

# 集中線: 画面の外周から中央へ向かって細くなる、漫画の集中線。中央は文字のために空ける。
# 白で描き、Unity で色を掛けて画面いっぱいに広げる。座標は画像の幅・高さの半分に対する割合(楕円で中央を空ける)
HIT_FOCUS_NAME = "Hit_Focus"
HIT_FOCUS_SIZE: tuple[int, int] = (2048, 1152)    # 画面と同じ 16:9。4 の倍数
HIT_FOCUS_LINES: int = 120              # 線の本数
HIT_FOCUS_INNER: tuple[float, float] = (0.5, 0.9)     # 線の先端(内側)の位置の範囲。中心からの距離の割合
HIT_FOCUS_WIDTH: tuple[float, float] = (0.2, 0.9)     # 線の根元(画面の外)の太さの範囲(1本あたりの角度の平均に対する倍率)
HIT_FOCUS_ANGLE_JITTER: float = 0.4     # 線の向きを等間隔からずらす量(1本あたりの角度の平均に対する割合)。手で引いたように不揃いにする
HIT_FOCUS_SEED: int = 31
HIT_FOCUS_CLEAR: float = 0.46           # この内側(中心からの距離の割合)には線を描かない。検証にも使う

# 爆発の形: 漫画の「ドン!」の、ぎざぎざの星形。先端の長さを不揃いにして手で描いたように見せる。
# 白で描き、Unity では同じ画像を2枚(外は金、内は赤)回して重ねる
HIT_BURST_NAME = "Hit_Burst"
HIT_BURST_SIZE: int = 512
HIT_BURST_SPIKES: int = 18              # 先端の数
HIT_BURST_OUTER: tuple[float, float] = (0.36, 0.49)   # 先端までの長さの範囲(画像の幅に対する割合)
HIT_BURST_INNER: tuple[float, float] = (0.22, 0.27)   # 先端の間のくぼみまでの長さの範囲
HIT_BURST_ANGLE_JITTER: float = 0.15    # 先端の向きを等間隔からずらす量(先端1つ分の角度に対する割合)
HIT_BURST_SEED: int = 5

# 色の見本(Unity の Image の色)。集中線は白、爆発の形の外は金、内は帯より明るい赤、流線は白
HIT_FOCUS_TINT: Color = (255, 255, 255)
HIT_BURST_OUTER_TINT: Color = TITLE_LOGO_FILL
HIT_BURST_INNER_TINT: Color = (205, 40, 45)
