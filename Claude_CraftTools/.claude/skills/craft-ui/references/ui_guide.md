# UI 画像の定義の書き方

手本は `Tools/CraftTools/samples/pandorajack_ui/`(トランプ・UI の部品)と `samples/gohassha_ui/`(モニターに重ねるパネル・砂嵐・空のパノラマ)、`samples/airfun_ui/`(飛行中の表示・ステッカー風の画面の部品・タッチ操作の部品)。迷ったら手本の同じ種類の部品を読んでから書く。

## ファイルの分け方

| ファイル | 中身 | 手本 |
|---|---|---|
| `<作品>_spec.py` | 寸法・色・名前(データだけ)。位置と大きさは割合で書く | `ui_spec.py`・`card_spec.py` |
| `<作品>_draw.py` | 部品を描く関数(引数なしで画像を返す `make_*`) | `ui_draw.py`・`card_draw.py` |
| `<作品>_scenes.py` | 部品を画面のように組んだ確認用の絵 | `ui_scenes.py` |
| `<作品>_checks.py` | 書き出したファイルを読み直す検証 | `ui_checks.py` |
| `ui_defs.py` | 書き出す画像の一覧(`SHEETS`)と検証(`VERIFY`) | `ui_defs.py` |

ファイル名は作品名を付ける。`text.py`・`smooth.py` のようにツールの中のモジュールと同じ名前だと、build.py が読み込む前に止める。

## 定義の形

```python
from functools import cache
from pathlib import Path
from ui_api import Frame, Sheet, still

import mygame_checks as checks
import mygame_draw as draw
import mygame_scenes as scenes
import mygame_spec as spec

@cache                      # 見本でも使う部品は使い回す(同じ部品を何度も描かない)
def frame() -> Frame:
    return draw.make_frame()

SHEETS: list[Sheet] = [
    still("UI/Frame", (256, 256), frame, group="frame", slice_border=spec.FRAME_BORDER),
    still("frame_scene", (1280, 720), lambda: scenes.frame_scene(frame()), group="frame", preview_only=True),
]

def VERIFY(out_dir: Path) -> list[str]:
    return checks.verify_frame(out_dir / "UI")
```

- `still(名前, (幅, 高さ), 描く関数, group=組, meta=一覧に足す値, preview_only=確認だけか, slice_border=9スライスの縁)` は1枚絵のシート。描く関数は引数なし
- 部品が増えるなら、手本の `Part`(名前・大きさ・描く関数・組・検証・9スライスの縁を1行に持つ)の並びから `SHEETS` と `VERIFY` を作る。検証を別の並びに登録する形だと、部品を足したときに登録を忘れても何も言われない
- `group` は `--only` で選ぶ単位で、確認用の一覧 PNG もこの単位で作る。部品とその見本は同じ組にする
- `preview_only=True` のシートは確認用の出力先の `preview_only/` に書かれ、一覧(ui.json)に載らない。Unity に取り込ませない絵はこれにする
- 見本の関数は受け取った画像を**書き換えない**(`alpha_composite` は新しい画像の上で行う)。`cache` で使い回している部品が壊れて、後の画像が変わる
- 一覧の `meta` に書けるのは数・文字列・真偽・それらのリストだけ(Unity の JsonUtility で読める形)

## 描き方の基本(PandoraJack の作り方)

**大きく描いて縮める。** 出力の 4 倍(`SUPERSAMPLE`)のキャンバスに Pillow の `ImageDraw` で描き、`shrink(大きい画像, 出力の大きさ)` で縮める。図形の縁が滑らかになる。`shrink` は不透明度を掛けた状態(RGBa)で LANCZOS 縮小するので、透明部分の色(黒)が縁ににじまない。普通の `resize` で縮めると、白い粒の縁が黒ずむ。

**位置と大きさは割合で持つ。** 「幅の 0.035 だけ内側」のように画像の大きさに対する割合で書き、描くときに px に直す。解像度を変えても形が崩れない。カードは幅を基準にする(縦横で比率が違うと丸が楕円になる)。帯は高さを基準にする(幅が帯ごとに違っても形がそろう)。

**形は単位座標で持つ。** 高さ 1・中心が原点(y は下向き)の点の並びで定義し、描く位置と大きさを掛ける(`card_draw.suit_shapes`・`draw_shapes`)。同じ形を小さな印にも大きな飾りにも使える。

**左右対称・点対称は半分を描いて重ねる。** 蝶・蛾は右半分を描き、左右反転を `ImageChops.lighter` で重ねる。カードは上半分の層を描き、そのままと 180 度回したものを重ねる。手で両側を描くと、わずかにずれる。

**乱数は種を固定する。** `random.Random(種)` を部品ごとに作る(集中線・爆発の形・見本の粒の配置)。毎回同じ絵になり、比較ツールで差分を見られる。

## もう1つの描き方: 画素ごとの距離で描く(Gohassha の作り方)

画像全体にわたるなだらかな濃さ(縁の暗がり・映り込み・グラデーション)や、画素の周期が大事な模様(走査線)は、
大きく描いて縮めるより、**出力と同じ大きさの配列に式で計算する**ほうがきれいに出る(`ui/field.py`。numpy)。

```python
import numpy as np
from ui_api import UNIT_BLACK, blank, coverage, over, pixel_centers, rounded_rect_distance, to_image

def make_frame(width: int, height: int):
    rgba = blank(width, height)                                   # 不透明度を掛けた RGBA の配列(色は sRGB の 0〜1)
    ys, xs = pixel_centers(width, height)                          # 画素の中心の座標
    inner = rounded_rect_distance(width, height, inset=12, radius=44)  # 角丸の矩形の縁から内側への距離(外は負)
    over(rgba, UNIT_BLACK, 0.5 * np.clip(1 - inner / 150, 0, 1))  # 縁ほど暗い
    over(rgba, (0.04, 0.05, 0.07), 1 - coverage(inner))            # 矩形の外を塗る(縁は 1 画素ぶん滑らか)
    return to_image(rgba)
```

- 重ねる順は奥から。`over` が配列を書き換えるので、描く関数の中で新しく `blank` から始める
- 距離は符号付きなので、`coverage(inner) * (1 - coverage(inner - 3))` のように引き算で「縁の内側 3px の帯」も作れる
- `ImageDraw` の図形(文字・多角形)と組み合わせるなら、`to_image` の後で `alpha_composite` する

## 使い方ごとの描き方

### そのまま貼る画像(カード・ロゴ・帯)

色は作品の spec に名前を付けて置き、部品どうしで同じ色を使う(PandoraJack は UI の色をトランプの `card_spec` から取って、カードと UI を同じ世界の物に見せた)。

### Unity で色を掛ける白い部品(粒・光・線)

- 白(255, 255, 255)で描き、形は不透明度だけで表す。Unity の Image の Color で色と濃さを決めるので、1枚の画像を何色にも使える
- 画像の縁は透明にする(縁に形が触れていると、粒を回したときに四角い輪郭が見える)。VERIFY で `edge_alpha_max(画像) == 0` を確かめる
- 確認用の見本では `tinted(画像, 色, 不透明度)` で Unity と同じ掛け方をする
- 細くなって消える線は、太さを細くするだけでなく不透明度も下げる(細くするだけだと、先端がぷつりと切れて見える: `make_stand_line`)
- 色を掛けた後も厚みや影を残したい部品は、影の所を白ではなく灰色で描く(掛けた色の暗い版になる: `airfun_screen_draw.make_button` の下の厚みは明るさ 0.68)

### 飛行中・戦闘中の表示(照準・矢印・枠)

手本は `samples/airfun_ui/airfun_hud_draw.py`。背景が動くので、何の上に重なっても読めることが条件になる。

- **暗い縁を付ける**。同じ形を暗い色で一回り太く描いてから、白で描く(`_outlined`)。AirFun の空の下半分は真っ白な雲で、縁が細かったり薄かったりすると白い印が消えた。Unity で色を掛けても、暗い縁は暗いまま残る
- **意味の違う印は、色ではなく形で分ける**。AirFun は 機首の照準=切れた輪 / 敵の枠=四隅 / ロックオン=ひし形の角 / 目標=ピンと二重の山形。同じ敵に2つ重なっても見分けられる
- 向きを示す矢印は**右向き**に描く。Unity では Z 軸の角度をそのまま方向にできる
- ゲージは枠と中身を**同じ大きさの画像**にし、枠の線との隙間は画像の側で空ける。同じ位置に重ねるだけで合う。中身は Image Type = Filled で減らす
- 目標に重ねる印は、画像の中心が目標の位置になるように描く(`airfun_event_draw.make_goal_pin` は中心より上にピンを描き、目標そのものを隠さない)
- 撃たれたときの画面の縁は、小さく描いて画面全体に伸ばす(480×272)。中央は透明のままにする

### 指で触る操作部品

手本は `samples/airfun_ui/airfun_touch_draw.py`。

- 置いてあるだけの物(スティックの台・一時停止)は半透明の暗い地と白い線、触る物(スティックの玉・撃つボタン)は色付きで厚みのある物にする。触れる物だけが目立つので、説明がなくても分かる
- 残りの数など変わる文字を載せるボタンは、載せる場所を絵の側で空けておく(`make_missile_button` の右下)

### 9スライスで伸ばす枠

- 四隅の飾りは縁の幅(`BORDER` px)の中に収め、それより内側は**一様な地の色**にする。内側は引き伸ばされるので、飾りや模様が入っていると伸びて見える
- 線の太さは割合ではなく px で決める(9スライスでは縁は伸びないので、表示の大きさが変わっても線の太さが保たれる)
- `still(..., slice_border=縁の幅)` にする。一覧に `sliceBorder`(左・下・右・上の4つの並び。Unity の Sprite の Border に入れる値)が書かれる。辺ごとに違う幅なら4つの組で渡す(下に厚みのある板は下だけ広くする。横断幕のように左右の形が違う物は左右で変える: `samples/airfun_ui/ui_defs.py` の `PANEL_BORDER`・`BAND_BORDER`)。縁が大きさに合わなければ定義を読んだ時点で止まる
- VERIFY で「縁の幅より内側の色が1色だけ」を確かめる(`ui_checks.verify_message_window`)。見本では `nine_slice(画像, 縁の幅, (幅, 高さ))` で伸ばした姿を見る

### 文字

- **焼き込むのは変わらない文字だけ**(ロゴ・決め台詞)。得点・名前・本文は TextMeshPro で載せ、画像には地と枠だけを描く。その代わり、載せる文字の色と地の色のコントラストを VERIFY で確かめる(`contrast_ratio(文字の色, 地の色)`。WCAG の目安は本文 4.5 以上・大きな文字 3 以上)
- 焼き込むフォントは手本の `fonts/` のように定義のフォルダに置き、ライセンスの文書を一緒に置く。可変フォントの太さは `load_font(パス, 大きさ, "Bold")` の3つ目で選ぶ
- 描く前に `require_glyphs(フォント, 文字)` を呼ぶ。フォントに無い文字は、エラーにならず □ で描かれる
- 横幅に合わせるときは `fit_font_size(フォント, 文字, 幅px)`。描く関数と検証で同じ値を使う
- 中央に置くときは `draw_text_centered(...)`(見た目の外接矩形で合わせる)。`anchor="mm"` は大文字・数字だけの文字列で上下にずれる
- 縁取りは `draw.text(..., stroke_width=太さ, stroke_fill=色)`。二重の縁取りは、外側の色で太い縁取りを先に描き、その上に内側の色の縁取りの文字を重ねる(`make_hit_text`)

### 画面に重ねるパネル(3D の部屋のモニター・ゲーム内のディスプレイ)

UI の Canvas を RenderTexture に描いて3D の画面に貼ると、平らな UI がそのまま映って「窓」か「張り紙」に見える。
Canvas の一番手前に、画面いっぱいのパネルを重ねると「ガラスの向こうの画面」に見える(Gohassha の作者に好評だった)。手本は `samples/gohassha_ui/`。

- 中身(奥から): 縁の暗がり(ブラウン管の丸みの代わり)/ 走査線 / ガラスの映り込み(斜めの帯と上端のつや)/ 角丸の黒い縁(ベゼル)と、その内側の明るい線(厚み)。カメラの映像を映す画面だけ、四隅の L 字の枠を足す(映像だと分かる)
- **画像の大きさは、その画面の RenderTexture と同じにする**。拡大縮小すると走査線がにじむ
- 画面のメッシュには縮小して映る(RenderTexture にミップマップが無い)。細かい走査線は縮小でモアレになるので、周期を長く(10px)し、濃さを正弦波でなだらかに変える
- 中央は薄く保つ(Gohassha の値は VERIFY の報告の行に出る)。濃くすると映像・文字が読めなくなる。VERIFY で中央の不透明度の上限と、外周がベゼルで塞がれていることを確かめる(`gohassha_checks.verify_panel`)
- Unity の取り込み: Texture Type = Sprite、Mipmap なし、Wrap = Clamp、**圧縮なし**(縁の暗がりのなだらかな濃さが、圧縮で段になって見える)。Canvas の一番手前の子に Image で置き、四隅いっぱいに伸ばし(1:1)、Raycast Target を外す(Gohassha の設定)
- 砂嵐(`make_noise`)は Texture Type = Default、Mipmap なし、**Wrap = Repeat**(uvRect をずらして動かす)。RawImage に貼り、普段は無効にしておく。上端と下端がつながるように作る(行の明るさのむらを巡回してならす)
- Gohassha では、置き直し(パネルが一番手前・砂嵐が暗転の奥)と取り込み設定を Editor のメニューにした(Gohassha の `Assets/Scripts/Editor/MonitorFxBuilder.cs`。このツールには入っていない)

### 空のパノラマ(スカイボックス)

Unity の Skybox/Panoramic に貼る、正距円筒図法の 2:1 の画像。手本は `samples/gohassha_ui/` の `gohassha_sky_*.py`(晴れ・薄曇り・曇天・荒天の4枚)。

- 画素ごとの向きは `panorama_directions(幅, 高さ)` で求め、向きから色を式で決める(上の「画素ごとの距離で描く」と同じ配列の作り方)。透明の無い絵なので `to_rgb_image` で RGB の画像にする
- **左右の端はつながる**(経度 ±π)。経度について周期的な模様だけを使う(稜線は整数の波数の正弦波だけを重ねる。雲は向きを高さ 1 の平面へ延ばした点の模様にする)。VERIFY で継ぎ目の列どうしの差の平均が、ほかの隣り合う列の差の平均の最大を超えないことを確かめる。見本では継ぎ目を中央へ回して見る(`gohassha_scenes.seam_view`)
- 天頂は1点に縮むので、天頂の行の色はほぼ一様になる(向きの割り当てがずれていないかの検査になる)
- 地平線近くでは雲の模様が透視で潰れてちらつくので消す。カメラに地平線より下が映るなら、地平線より下も描く(Gohassha では地面の板の切れ目から見えた)
- 天候などの違いは、基本の設定への差分(`SKY_PRESETS`)で書く
- Unity の取り込み(Gohassha の設定): Mipmap なし(継ぎ目で縮小の段が変わり、縦に線が出るため)、Wrap は横 Repeat・縦 Clamp、Max Size 4096。材質は Skybox/Panoramic で Mapping = Latitude Longitude Layout、Image Type = 360 Degrees。スクリプトで材質を作るときは、数値に加えてキーワード `_MAPPING_LATITUDE_LONGITUDE_LAYOUT` も切り替える(数値だけだと、材質の Inspector を開くまで6面の配置のまま描かれることがある)

## 確認用の見本(preview_only)

部品1枚ずつを見ても、使ったときの見え方は分からない。Unity での使い方をまねた絵を見本として定義に書く。

- 背景はゲームで実際に下に来る色(PandoraJack は卓のラシャの色。3D の材質の色はリニアなので `linear_to_srgb` で直す)
- 9スライスの枠は実際の大きさに伸ばし、文字を載せる(和文フォントが無ければ欧文で代用し、その旨を docstring に書く)
- 粒は色を掛け、数を散らして置く(乱数の種を固定する)
- 見本の大きさは定数で決めて `still` に渡す(描いた絵の大きさと違えば build.py が止める)

## 検証(VERIFY)

共通の検査は大きさ・空・辺の倍数しか見ない。部品ごとの約束は VERIFY に書く。書き出したファイルを読み直して見る(メモリ上の画像ではなく、Unity が読むもの)。

| 確かめたいこと | 書き方 |
|---|---|
| 大きさと RGBA | `open_output(パス, (幅, 高さ))`(違えば止まる) |
| 縁が透明(切れていない・四角い輪郭が出ない) | `edge_alpha_max(画像) == 0` |
| ある点が透明 / 白く不透明 | `image.getpixel((x, y))[3] == 0` / 不透明度と RGB が 250 以上 |
| 縁がにじんだ色も「その色」とみなす | `colors_close(画素, 色, 許容)`(縮小で縁の色が混ざるぶん) |
| 文字と地が読み分けられる | `contrast_ratio(文字の色, 地の色) >= 4.5` |
| 左右対称・点対称 | 反転・180 度回転した画像との差(`ui_checks.verify_moth`・`symmetry_error`) |
| 出力先に古い名前のファイルが無い | 出力先の PNG の名前と一覧の名前を比べる(`ui_checks.verify_cards`) |

ファイルは `open_output` で読む(手本の ui_checks.py の多くは移植元の書き方のままなので、まねない)。不合格は `ValueError(f"{名前}: 何がどうだったか")` で止める(ほかの例外で落ちても不合格として扱われ、確認用画像は作られる)。合格したら、確かめた値(コントラスト比・画素数)を報告の行として返す(build.py が `検証:` として出す)。

## ui_api の名前

| 名前 | 用途 |
|---|---|
| `Sheet`・`still`・`Frame`・`MetaValue` | 定義の形 |
| `shrink` | 大きく描いた画像を縮める(不透明度を掛けて LANCZOS) |
| `blank`・`pixel_centers`・`rounded_rect_distance`・`coverage`・`over`・`to_image` | 画素ごとの距離で描く(numpy の配列に重ねて、最後に画像にする) |
| `panorama_directions`・`to_rgb_image` | 空のパノラマ(画素ごとの向き・透明の無い画像への変換) |
| `UnitColor`・`UNIT_BLACK`・`UNIT_WHITE` | 画素ごとの距離で描くときの色(sRGB の **0〜1**。`Color`・`WHITE` は 0〜255 なので `over` に渡すと止まる) |
| `tinted`・`nine_slice` | 確認用の見本で、Unity の Color の掛け方・Sliced の伸ばし方をまねる |
| `load_font`・`fit_font_size`・`draw_text_centered`・`text_width` | 文字 |
| `missing_glyphs`・`require_glyphs` | フォントに字形があるかの照合 |
| `open_output`・`edge_alpha_max`・`colors_close` | VERIFY で読み直して見る |
| `contrast_ratio`・`relative_luminance`・`linear_to_srgb` | 色の明るさの計算(WCAG) |
| `Color`・`Rgba`・`WHITE`・`mix`・`with_alpha` | 色 |
