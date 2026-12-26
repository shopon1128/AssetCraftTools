---
name: craft-ui
description: ゲームで使う滑らかな2Dの画像(UI の枠・帯・ボタン・メッセージウィンドウ・アイコン・ロゴ・タイトルの文字・カットイン・トランプなどのカード・Unity で色を掛けて使う白い粒や光)を Python で描いて PNG と一覧(ui.json)に書き出し、Unity プロジェクトに置く。「UI の枠を作って」「メッセージウィンドウが欲しい」「タイトルロゴを作って」「カットインの帯」「カードの絵柄」「ボタンの画像」「キラキラの粒」「9スライスの枠」「この枠をもっと豪華に/色を変えて」など、ドット絵ではない2Dの画像を新しく作る・直す・増やす依頼では必ずこのスキルを使う。画像素材を探して持ってくる依頼でも、素材そのものが要るならこのスキルで作る。ドット絵(キャラ・敵・エフェクトのコマ送り・背景タイル)は craft-sprite、3Dモデルは craft-model・craft-character。
---

# craft-ui — UI・カードなどの滑らかな画像を描く

このプロジェクトには、過去のゲーム制作(PandoraJack・Gohassha・AirFun)で使った UI 画像のツールが入っている。画像は **データ(定義ファイル)→ 描画 → PNG** で作り、手で PNG を編集しない。作り直しはいつでも定義から再生成できる。

| 場所 | 中身 |
|---|---|
| `Tools/CraftData/ui_defs.py` | **このプロジェクトの UI 画像の定義**(編集するのはここ。寸法と色・描く関数・見本・検証は同じフォルダに別ファイルで置いてよい)。無ければ `Tools/CraftTools/templates/ui_defs.py` をコピーして作る |
| `Tools/CraftTools/ui/` | 滑らかな絵の共通処理(縮小・色の掛け方・9スライス・文字・読み直しの検証の補助)と書き出し(build.py)。**このプロジェクトのもの**で、足りなければ直してよい(下の「ツールが足りないとき」) |
| `Tools/CraftTools/image/` | 2D画像の共通処理(シート・検査・一覧・確認用画像・比較ツール compare.py。ドット絵の craft-sprite と共有) |
| `Tools/CraftTools/CHANGES.md` | 本体を直すときの規則と、このプロジェクトで入れた改造の記録 |
| `Tools/CraftTools/samples/pandorajack_ui/` | 手本: トランプ 53 枚・UI の部品 22 枚(帯・枠・ウィンドウ・ロゴ・文字・粒・集中線など)・画面のように組んだ見本 14 枚・部品ごとの検証 |
| `Tools/CraftTools/samples/gohassha_ui/` | 手本: 3D の部屋のモニター(Canvas を RenderTexture に描いて貼る画面)に重ねるパネル2枚(ベゼル・縁の暗がり・走査線・ガラスの映り込み・四隅の枠)と砂嵐、スカイボックスの空のパノラマ4枚(晴れ・薄曇り・曇天・荒天)。画素ごとの距離・向きで描く作り方(`ui/field.py`) |
| `Tools/CraftTools/samples/airfun_ui/` | 手本: 飛行シューティングの部品 30 枚。白で描いて Unity で色を掛ける飛行中の表示(照準・敵の方向・ロックオン・ゲージ)、おもちゃのステッカー風の板・ボタン・スライダーのつまみ・カーソル、傾けて並べたロゴ、イベントの横断幕、タッチ操作のスティックとボタン |
| `Assets/UI/Generated/` | 書き出し先(PNG と `ui.json`)。build.py が上書きする |
| `Tools/CraftData/preview/ui/` | 確認用(組ごとの一覧 PNG・`preview_only/` の見本・`index.html`)。Unity には取り込ませない |

## 手順

### 0. 環境を確かめる

`Tools/CraftTools/.venv/bin/python` があり、Pillow が入っているかを見る(`.venv/bin/python -c "import PIL"`)。無ければ次を実行する(初回のみ・ネット接続が要る)。

```sh
sh Tools/CraftTools/setup.sh
```

`[SETUP-OK]` が出れば準備完了。コマンドは `;` や `||` でつながず1つずつ実行する。以降の python はすべて `Tools/CraftTools/.venv/bin/python`。

### 1. 方針と、要る画像を決める

- `Tools/CraftData/ui_defs.py` の冒頭(方針と「要る画像の一覧」)と、`build.py --list` で既にある画像を確かめる。似た部品があれば、その色・線の太さ・飾りを出発点にして統一感を保つ
- **使われ方を先に確かめる**: 基準の画面解像度(Canvas Scaler)・置く大きさ・Unity での使い方(そのまま貼る / 色を掛ける白い部品 / 9スライスで伸ばす枠 / 3D の板に貼る)。シーン・既存の UI・企画書から探す。使い方で描き方が変わる(references/ui_guide.md)
- **文字を画像に焼き込むか**を決める。変わる文字(得点・名前・本文)は焼き込まず TextMeshPro で載せる。焼き込むのはロゴ・決め台詞の文字だけ。焼き込むならフォントのファイルとライセンスを確かめる(references/pitfalls.md)
- 方針(世界観の色・飾りの様式・文字の書体)が決まらず、答えで描く画像が大きく変わるときだけ、選択肢を添えてまとめて質問する。細部は既定値で進め、何を仮定したかを報告に書く
- 決めたことは定義ファイル冒頭の「要る画像の一覧」に書き足す(役 → 名前 → 大きさ → Unity での使い方)

名前は出力先からの相対パスで、英数字と `_`(フォルダは `/`)だけ。例: `UI/MessageWindow`・`Cards/Card_Spade_A`。Unity 側はこの名前で探す。**辺は 4 の倍数にする**(テクスチャ圧縮の前提。違えば検査で止まる)。

### 2. 定義を書く

`references/ui_guide.md` を読み、描き方を選ぶ。

| 描くもの | 描き方 | 手本 |
|---|---|---|
| 枠・帯・ウィンドウ・ボタン(図形の組み合わせ) | 出力の 4 倍で描いて `shrink` で縮める。寸法は大きさに対する割合で持つ | `ui_draw.py` の `make_cutin_band`・`make_score_frame` |
| 9スライスで伸ばす枠 | 縁の幅(px)の内側を一様な地にする。`still(..., slice_border=縁の幅)` で一覧に `sliceBorder` が書かれる | `ui_draw.make_message_window`・`make_plate` |
| Unity で色を掛ける粒・光・線 | 白で描き、形は不透明度で表す。縁は透明にする | `ui_draw.make_moth`・`make_hope_sparkle`・`make_soft_glow` |
| 何に重なるか分からない飛行中・戦闘中の表示(照準・矢印・枠) | 同じ形を暗い色で一回り太く描いてから、白で描く。Unity で色を掛けても縁は暗いまま残り、白い雲の上でも消えない | `samples/airfun_ui/airfun_hud_draw.py` の `_outlined` |
| 指で触る操作部品(スティック・撃つボタン) | 置いてあるだけの台は半透明の暗い地と白い線、触る物だけを色付きで厚みのある物にする。どこを触ればよいかが説明なしで分かる | `samples/airfun_ui/airfun_touch_draw.py` |
| ロゴ・決め台詞の文字 | フォントを手本の `fonts/` のように同梱し、`fit_font_size` で幅に合わせ、縁取り(stroke)で描く。描く前に `require_glyphs` | `ui_draw.make_title_logo`・`make_hit_text` |
| カード(上下どちらから見ても同じ絵柄) | 上半分を描いて 180 度回して重ねる。形は単位座標(高さ 1・中心が原点) | `card_draw.py` |
| スカイボックスの空(2:1 のパノラマ) | `panorama_directions` で画素ごとの向きを求め、向きから色を式で決める。左右の端がつながるよう、経度について周期的な模様だけを使う | `samples/gohassha_ui/gohassha_sky_draw.py` |
| 画面(モニター・ディスプレイ)らしく見せるために重ねるパネル、画像全体のなだらかなグラデーション | 出力と同じ大きさの配列に、画素ごとの距離と濃さを式で計算して重ねる(`rounded_rect_distance`・`coverage`・`over`・`to_image`)。縮めないので走査線がにじまない | `samples/gohassha_ui/gohassha_draw.py` の `make_panel` |
| 部品を画面のように組んだ確認用の絵 | `still(..., preview_only=True)`。部品は `functools.cache` で使い回す | `ui_scenes.py`・`ui_defs.py` の `SCENES` |

- import は `from ui_api import ...` だけにする(ui/・image/ の中を直接 import しない。本体を直して足した機能は `ui_api` に載せる)
- 定義のフォルダに置くファイルの名前は、ツールの中のモジュール(`smooth`・`text`・`readback`・`build` など)や Python の標準のモジュールと重ねない。重なると build.py が読み込む前に止める(作品名を付けた名前にする)
- 部品ごとの約束(透明であるべき所・地の色だけであるべき所・文字と地のコントラスト)は、`VERIFY(out_dir)` に検証として書く(手本の `ui_checks.py`)。目で見て気づきにくい失敗を数値で止めるため。部品の名前・大きさ・描く関数・組・検証は手本の `Part` のように1行にまとめ、`SHEETS` と `VERIFY` をそこから作る(部品を足したときに検証の登録を忘れないように)
- 依頼があいまいで方向性が何通りも考えられるときは、**狙いの違う候補を2〜3個**(`UI/Frame_a` …)作って見比べてもらう。選ばれたものを正式な名前に直し、残りは定義から消す

### 3. 書き出して検査する

```sh
Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py                 # 全部(一覧 ui.json・index.html・VERIFY)
Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py --only title     # 組(group)か名前で選ぶ
```

- 最後の行が `[UI-OK]` なら成功。`[UI-NG]` なら NG の理由(`[名前]` 付き)を読んで**定義を**直す
- 共通の検査(書いたファイルを読み直して見る): 大きさ・画像モード / **辺が 4 の倍数か** / 何も描かれていない画像 / 出力先に残った、定義に無い PNG(注意だけ。消さない)。枠や帯は端まで描くのが正しい形なので、ドット絵と違い「端に触れる絵」は止めない(切れてはいけない部品は VERIFY で `edge_alpha_max` を見る)
- `VERIFY` と一覧(ui.json)・確認ページは、全部を書き出したときだけ(一部だけだと、ほかのファイルが古いままかもしれないため)。`--only` で直したら、仕上げに全部を書き出す

### 4. 自分で見る

Claude は確認用 PNG を Read で見られる。検査が通っても、見ずに「できた」と言わない。

- `Tools/CraftData/preview/ui/<組>.png` を Read する。左が明るい市松模様、右が暗い下地(白い粒は暗い下地でしか見えない。暗い色の文字は暗い下地で消えていないかを見る)。大きい部品は辺 512px まで縮めて並ぶので、細部は書き出した PNG そのものを Read する
- `preview_only/` の見本(画面のように組んだ絵)で、色を掛けたとき・9スライスで伸ばしたとき・背景の上に置いたときの見え方を見る。**部品だけを見て「できた」としない**
- 確かめること: 縁がギザギザ・黒くにじんでいないか / 文字が切れていないか・□ になっていないか / 9スライスで伸ばして飾りが伸びていないか / 細い線が縮小で消えていないか / 部品どうしの色・線の太さがそろっているか
- 直す前と後を比べるときや「見た目を変えないはずの変更」をしたときは、比較ツールで画素を比べる:
  ```sh
  Tools/CraftTools/.venv/bin/python Tools/CraftTools/image/compare.py <変更前の出力> <変更後の出力>
  ```
- 共通の部品(色・枠の形)を変えたら、その部品を使う画像を**すべて**書き出してから見る

### 5. 見てもらう

「良い見た目か」は人に確かめてもらう。報告には次を書く。

- 書き出した PNG のパスと大きさ(build.py の出力)、VERIFY の結果(コントラスト比など)
- **狙った見た目を言葉で**(例: 「紺の地に金の二重線。四隅を欠いて銘板らしく。文字は Unity で象牙色を載せる」)
- 見方: `Tools/CraftData/preview/ui/index.html` をブラウザで開く(全部の画像が並ぶ)。画面に組んだ見本は `preview_only/` の PNG
- 確認の画面(craft-review の「見てもらう」)を動かし、URL とコマンドを報告の最後に書く。赤ペンとコメントを入れてもらい、「確認して」と言われたら craft-review の手順で読んで直す
- 「もっと〜」と言われたら、1回に1〜2か所だけ変え、何を変えたかを伝える

## Unity で使うとき

取り込みの自動化(ui.json を読んで設定するエディタ拡張)はまだ無い。それまでは手で設定する。

- UI の Image に貼る画像: Texture Type = Sprite (2D and UI)、Sprite Mode = Single。Filter Mode は Bilinear(滑らかな絵なので Point にしない)
- 9スライスの枠: Sprite Editor で Border を `ui.json` の `sliceBorder`(px。左・下・右・上の順の4つ。Unity の `Sprite.border` の x・y・z・w と同じ順)にし、Image の Image Type = Sliced にする
- 白い部品: Image の Color で色と不透明度を掛ける(確認用の見本の `tinted` と同じ掛け方)
- 3D の板(Quad)に貼る画像(カードなど)は Texture Type = Default のまま使ってよい。ただし **Non-Power of 2 の設定によっては実行時の Texture の大きさが PNG と変わる**(references/pitfalls.md)。縦横の比が要るならデータに持つ
- `ui.json` は配列なので JsonUtility で読める(`sheets` の各要素: name・file・group・frameWidth・frameHeight・frames・rows・rowNames・pivot・fps・loop と、定義ごとの追加の値。UI は1枚絵なので frames・rows は 1)
- build.py で作り直すと同じファイルが更新されるだけなので、取り込み設定(Border など)は保たれる(大きさを変えたときは Border を見直す)

## ツールが足りないとき

このツールは過去作(PandoraJack・Gohassha・AirFun)の UI から作った出発点で、**コピーした時点でこのプロジェクトのもの**。作りたい見た目に合わなければ、ツールに絵を合わせるのではなく、ツール本体を直す。

- 次のどれかに当たったら、近い見た目で妥協せずに本体(`Tools/CraftTools/ui/`・`image/`)を直す: 定義の側に**汎用の描画関数**(角丸・グラデーション・影・ぼかしなど、この作品の絵柄と関係ない処理)を書き始めた / 書き出しの形(一覧の項目・確認用の画像)が**Unity 側の使い方に合わない**
- 直す前に `Tools/CraftTools/CHANGES.md` を読み、その手順に従う。「変更前の結果」との比較は compare.py で行う
- 小さな追加は進めて報告し、大きな改造(3ファイル以上・定義の書き方が変わる・検査を外す)は着手前に方針を示す

## やってはいけないこと

- **PNG を直接編集しない**。次の再生成で消える。必ず定義か本体を直して書き出し直す
- **コードだけ直して書き出し直さない**。PandoraJack では、描く関数を直した後に書き出し直していない画像が Unity 側に残っていた(references/pitfalls.md)
- **ライセンスを確かめていないフォントを同梱しない**。同梱するならライセンスの文書を一緒に置く(手本の `fonts/OFL-*.txt`)
- **配布元の新しい版で `Tools/CraftTools/` を上書きしない**。このプロジェクトの改造が消える。取り込み方は `CHANGES.md`
- **PNG ファイルを消すときは確認を取る**。定義から画像を消しても、書き出し済みの PNG は残る(Unity 側で参照されている可能性があるため、自動では消さない。build.py が「定義に無い PNG」として知らせる)
