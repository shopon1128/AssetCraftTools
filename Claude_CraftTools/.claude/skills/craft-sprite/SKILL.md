---
name: craft-sprite
description: ゲームで使う2Dのドット絵(横向き・8方向の見下ろしのキャラや敵のアニメのスプライトシート、攻撃や回復のエフェクト、つながる背景タイル、画面いっぱいの背景)を Python で描いて PNG と一覧(sprites.json)に書き出し、Unity プロジェクトに置く。「キャラのドット絵を作って」「敵のスプライトが欲しい」「8方向に歩くキャラ」「見下ろしのボス」「歩きのアニメを足して」「斬撃のエフェクト」「爆発のコマ送り」「背景のタイル」「この絵をもっと大きく/色を変えて」など、2Dの絵(ドット絵)を新しく作る・直す・増やす依頼では必ずこのスキルを使う。画像素材を探して持ってくる依頼でも、素材そのものが要るならこのスキルで作る。3Dモデルは craft-model・craft-character。UI の枠・カード・ロゴのような滑らかな絵は craft-ui。
---

# craft-sprite — ドット絵のスプライトを描く

このプロジェクトには、過去のゲーム制作(MyRogueTD・MyPlatformer・GRADIENT・MagicDungeon・HoutiDungeon)で使ったドット絵のツールが入っている。絵は **データ(定義ファイル)→ 描画 → PNG** で作り、手で PNG を編集しない。作り直しはいつでも定義から再生成できる。

| 場所 | 中身 |
|---|---|
| `Tools/CraftData/sprite_defs.py` | **このプロジェクトの絵の定義**(編集するのはここ。組み立て関数やデータは同じフォルダに別ファイルで置いてよい)。無ければ `Tools/CraftTools/templates/sprite_defs.py` をコピーして作る |
| `Tools/CraftTools/sprite/` | ドット絵の描画(キャンバス・形と塗り・部位リグ・エフェクトの部品・つながる背景)と書き出し(build.py)。**このプロジェクトのもの**で、足りなければ直してよい(下の「ツールが足りないとき」) |
| `Tools/CraftTools/image/` | 2D画像の共通処理(シート・検査・一覧・確認用画像・比較ツール compare.py) |
| `Tools/CraftTools/CHANGES.md` | 本体を直すときの規則と、このプロジェクトで入れた改造の記録 |
| `Tools/CraftTools/samples/myroguetd/` | 手本: 人型の型(12 ジョブ)・部位リグの敵(7体)・エフェクト(34種)・つながる背景(4枚) |
| `Tools/CraftTools/samples/myplatformer/` | 手本: 文字列の頭 + 線の手足(色キーで描く)。頭身の違うデザイン案4つ |
| `Tools/CraftTools/samples/gradient/` | 手本: 8方向の見下ろしの疑似3D。プレイヤー・ボス(手描きの頭・2形態)・エフェクト(奥と手前の2枚・属性の色替え)・画面いっぱいの背景・キャラにエフェクトを重ねた確認 |
| `Tools/CraftTools/samples/magicdungeon/` | 手本: 8方向の誇張と緩急のある動作(軌跡・残像・ばねの揺れもの・種族ごとの消え方。プレイヤー・骸骨・四つ足の狼)、属性で色を決める魔法のエフェクト、床に合わせてつながる壁 |
| `Tools/CraftTools/samples/houtidungeon/` | 手本: 頭身・世界観の違う8方向のキャラを、部品の組み合わせで何人も作る(4人の待機)。候補の見比べページ `LINEUP` |
| `Tools/CraftTools/unity/` | Unity 側の C# の雛形(自動の取り込みと再生。`Assets/` へコピーして使う。下の「Unity で使うとき」) |
| `Assets/Sprites/Generated/` | 書き出し先(シートの PNG と `sprites.json`)。build.py が上書きする。`Assets/` は、`Assets` と `ProjectSettings` のあるフォルダを上へ探して決まる |
| `Tools/CraftData/preview/sprite/` | 確認用(組ごとの拡大 PNG・`index.html`・`--gif` の GIF・確認の画面が再生する一覧 `motion.json`)。Unity には取り込ませない |

## 手順

### 0. 環境を確かめる

`Tools/CraftTools/.venv/bin/python` があり、Pillow が入っているかを見る(`.venv/bin/python -c "import PIL"`)。無ければ次を実行する(初回のみ・ネット接続が要る)。

```sh
sh Tools/CraftTools/setup.sh
```

`[SETUP-OK]` が出れば準備完了。コマンドは `;` や `||` でつながず1つずつ実行する(つなぐと権限の確認で止まりやすい)。以降の python はすべて `Tools/CraftTools/.venv/bin/python`。

### 1. 絵の方針と、要る絵を決める

- `Tools/CraftData/sprite_defs.py` の冒頭(絵の方針と「要る絵の一覧」)と、`build.py --list` で既にあるシートを確かめる。似た絵があれば、その形・色・コマ数を出発点にして統一感を保つ
- **表示の大きさを先に確かめる**: ゲームの画面の解像度と表示の倍率(Unity の Pixels Per Unit・カメラ)を、企画書・既存の絵・シーンから探す。企画書は全文を読む(エフェクトの色や敵の構成がゲームの仕組みで決まっていて、読まずに描いて作り直しになりかけた)。倍率を確かめずに絵の大きさを決めて、攻撃が地味に見えたことがある(references/pitfalls.md)
- 方針(1コマの大きさ・横向きか・輪郭線の色・光の向き)が決まらず、答えで描く絵が大きく変わるときだけ、選択肢を添えてまとめて質問する。細部は既定値で進め、何を仮定したかを報告に書く
- 決めたことは定義ファイル冒頭の「要る絵の一覧」に書き足す(役 → シートの名前 → 中身 → コマ数・fps)

シートの名前は出力先からの相対パスで、英数字と `_`(フォルダは `/`)だけ。例: `characters/hero_idle`・`enemies/Goblin_walk`・`effects/slash_hit`。Unity 側はこの名前で引く。

### 2. 定義を書く

`references/sprite_guide.md` を読み、描き方を選ぶ。

| 描くもの | 描き方 | 手本 |
|---|---|---|
| 人型のキャラを何人も(同じ骨格で髪・服・持ち物を差し替え) | 人型の型(形のデータ + RGB のパレット) | `myroguetd/humanoid.py`・`jobs.py` |
| 形のばらばらな敵(四つ足・浮遊・ゼリー) | 部位リグ(`RigDesign`・`render_rig`) | `myroguetd/enemies.py` |
| 小さなキャラ(16〜32px)を1文字ずつ決めたい | 文字列の絵 + 線(色キーのキャンバス) | `myplatformer/platformer.py` |
| 見下ろしで8方向に向くキャラ・ボス | 疑似3Dの部品人形(`rig3d`。球・筒・帯を投影して奥から描く)+ ポーズを進み具合の関数で書く(`motion`) | `gradient/player.py`・`boss.py` |
| 溜め・勢い・遅れのある、生き生きした8方向の動作 | 同上 + 区間ごとのイージング・伸び縮み・軌跡・残像・ばね | `magicdungeon/md_body.py`・`md_player.py`・`md_wolf.py` |
| 体形・世界観の違う8方向のキャラを何人も | キャラ = パレット + 体の比率 + 部品の組み立て関数 | `houtidungeon/hd_body.py`・`hd_cast_*.py` |
| 弾・当たったときの光・範囲・印 | RGBA で直接描く(`fx`) | `myroguetd/effects.py` |
| 8方向のキャラに重ねる斬撃・半透明の光・属性の色違い | 疑似3Dのキャンバスに色キーで描く(`Custom`・`blend`)。パレットの差し替えで色違い | `gradient/effects.py`・`magicdungeon/md_fx_spells.py` |
| 並べてつながる背景 | `tiles.WrapCanvas` | `myroguetd/backgrounds.py` |
| 床に合わせて形が変わる壁(周り8マスでつながる) | つながり方ごとに1マスずつ描く | `magicdungeon/md_tiles.py` |
| 画面いっぱいの1枚の背景 | Pillow で直接描く | `gradient/church.py` |

8方向は見下ろしの角度(20°)・コマの大きさ(64×64)・足元の位置が `rig3d.py` の定数で決まっている。作品に合わなければその定数を直す(手本と同じ値なら直さない)。8方向の落とし穴(前後関係・傾き・手描きの頭)は書き始める前に `references/pitfalls.md` の「8方向」を読む。

8方向のキャラの動作は、キーポーズを `smooth` でつなぐだけで終わらせない。溜め・勢い・遅れが無く「ツールに従順すぎる」と言われたことがある。`references/sprite_guide.md` の「誇張と緩急のある動作の組み立て」の部品を最初から使う。顔のあるキャラは、真横で顔が消えないように頭をカメラへ振る(`TurnedFacing`)。

**手本は書き方の例で、答えではない。** 髪型・服・色・体形・動きの癖を写さず、この作品の企画から決める(手本を写した曲が作風に合わず、作り直しになったことがある)。

- import は `from sprite_api import ...` だけにする(sprite/・image/ の中を直接 import しない。本体を直して足した機能は `sprite_api` に載せる)
- 定義のフォルダに置くファイルの名前は、ツールの中のモジュール(`fx`・`tiles`・`raster`・`shapes`・`rig` など)や Python の標準のモジュールと重ねない。重なると自作のほうが読まれないので、build.py が読み込む前に止める(作品名を付けた名前にする)
- 手本の型(人型の型など)がこの作品に合わなければ、手本をコピーして直す。型はツールの共通部品ではない
- 依頼があいまいで方向性が何通りも考えられるときは、**狙いの違う候補を2〜3個**(`characters/hero_idle_a` …)作って見比べてもらう。選ばれたものを正式な名前に直し、残りは定義から消す。定義に `LINEUP`(references/sprite_guide.md の「候補の見比べ」)を置くと、候補を役・案ごとに並べて同時に再生するページ `lineup.html` ができる

### 3. 書き出して検査する

```sh
Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py                 # 全部(一覧 sprites.json と index.html も作る)
Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py --only hero     # 組(group)かシートの名前で選ぶ
```

- 最後の行が `[SPRITE-OK]` なら成功。`[SPRITE-NG]` なら NG の理由(`[シートの名前]` 付き)を読んで**定義を**直す
- 検査の中身(書いたファイルを読み直して見る): 大きさ・画像モード / **コマの端で切れていないか**(端に輪郭線以外の色がある) / 何も描かれていないコマ / 出力先に残った、定義に無い PNG(注意だけ。消さない)
- 検査を緩めるのは、意図した絵のときだけ(上から降りてくる登場・消えきる最後のコマなど)。`allow_edge`・`allow_empty_frames` に**理由を文字列で**書く。理由を言えないなら絵を直す
- `--only` のときは一覧(sprites.json)と確認ページを書き直さない(一部だけの一覧で古い一覧を上書きしないため)。仕上げに全部を書き出す

### 4. 自分で見る

Claude は確認用 PNG を Read で見られる。検査が通っても、見ずに「できた」と言わない。

- `Tools/CraftData/preview/sprite/<組>.png` を Read する。左が明るい市松模様、右が暗い下地(暗い背景で黒っぽい色が消えていないか、明るい背景で白い光が消えていないかを両方見る)。大きい組(8方向の長い動作が並ぶ組)は `<組>_sheets/<動作>.png` にシートごとに分かれる。13コマ以上の動作は、最初から最後まで等間隔に12コマを選んで並べる
- 8方向は、正面・横・後ろの3方向で武器や手が頭・髪に隠れていないか、体を一周する部品(マフラー・ベルト)が顔に重なっていないかを見る。キャラに重ねるエフェクトは、重ねた確認(確認用の出力先の `preview_only/overlay/`。定義の確認だけのシート)で前後関係を見る
- 確かめること: 形が崩れていないか / 部品の境目の線が多すぎないか / 小さい部品が輪郭線だけの点になっていないか / コマの間で絵が跳ねていないか / 輪郭線が背景に溶けていないか
- 直す前と後を比べるときや「見た目を変えないはずの変更」をしたときは、比較ツールで画素を比べる(違う画像は、色ごとの範囲と画素数の表が出る):
  ```sh
  Tools/CraftTools/.venv/bin/python Tools/CraftTools/image/compare.py <変更前の出力フォルダ> <変更後の出力フォルダ>
  ```
  渡すのはフォルダ(PNG のファイルではない)。1枚も比べられなければ `[COMPARE-NG]` になる。`比べた N` が期待した枚数かも見る
- 共通の部品(色・型)を変えたら、その部品を使う組を**すべて**書き出してから見る(一部だけ書き出して古い絵を見ていたことがある)

### 5. 見てもらう

Claude にはアニメの動きは静止画でしか見えない。動きと「良い絵か」は人に確かめてもらう。報告には次を書く。

- 書き出したシートのパスと、コマの大きさ・コマ数・fps(build.py の出力)
- **狙った絵を言葉で**(例: 「待機は 4 コマで呼吸。2 コマ目で 1px 沈み、後ろ髪が遅れて揺れる」)。見た印象と狙いのずれを言ってもらいやすくする
- 確認の画面(craft-review の「見てもらう」)を動かし、URL とコマンドを報告の最後に書く。「動き」のタブで実際の速さで再生でき、止めたコマに赤ペンを入れられる。「確認して」と言われたら craft-review の手順で読んで直す
- 全部を並べて同時に動かして見るときは `Tools/CraftData/preview/sprite/index.html`(CSS だけで再生する)、候補を見比べてもらうときは `lineup.html`(`LINEUP` を置いたとき)。GIF が欲しければ `--gif` を付けて書き出す
- `index.html` と GIF の再生は最大 12 fps。それより速いシート(1コマ = ゲームの1刻みで 60 fps の8方向の手本など)は遅く再生し、ページに「実際はこの何倍の速さ」と出る。実際の速さの見え方は Unity で確かめてもらう
- 「もっと〜」と言われたら、1回に1〜2か所だけ変え、何を変えたかを伝える。見た目の差し戻しは、目で比べる前に compare.py の色の表で何が変わったかを確かめる

## Unity で使うとき

自動で取り込むには、`Tools/CraftTools/unity/` の C# を `Assets/` へコピーする。手順・使い方・最初の確認は `Tools/CraftTools/unity/README.md`。絵を書き出し直すたびに `sprites.json` のとおりに切り分けられ、名前で引いて再生できる。すでに同じ役割のスクリプトがあるプロジェクトでは、そちらを使う。

**この C# は、Unity 上での動作をまだ確かめていない**(コンパイルまで)。最初に使うプロジェクトでは README の確認を行い、問題が出たらプロジェクトの `LESSONS.md` に記録して、配布元へ持ち帰れる形にする。

コピーしないで手で設定するとき、または自動の取り込みの結果を確かめるときの設定:

- PNG を選び、Texture Type = Sprite (2D and UI)、Sprite Mode = Multiple、Filter Mode = Point (no filter)、Compression = None(ドット絵がにじまないように)
- Pixels Per Unit は絵の方針で決めた値(例: 1マス 32px なら 32)。同じ作品の絵はそろえる
- Sprite Editor の Slice で Grid By Cell Size にし、`sprites.json` の `frameWidth`×`frameHeight` で切る。行が向き、列がコマ
- `sprites.json` は配列なので JsonUtility で読める(`sheets` の各要素: name・file・group・frameWidth・frameHeight・frames・rows・rowNames・pivot・fps・loop と、定義ごとの追加の値)
- Sprite の Pivot は `sprites.json` の `pivot`(コマの左上が原点・y は下の画素)から `(x / frameWidth, 1 - y / frameHeight)` で Custom に設定する(足元をキャラの位置に合わせるため)
- 横向きの手本は右向きだけを描き、左向きは Unity 側で反転する
- 8方向の手本: 行は東から時計回り(`rowAngles` = 0, 45, … 315 度。表示用の `rowNames` = E, SE, S, SW, W, NW, N, NE)。画面座標(下が +y)で atan2 の角度を 360 / 行数 で割れば行になる。`pivot` はキャラの足元(丸いエフェクトは中心)。`layer` はキャラとの前後(ground = キャラより先 / back = 直前 / front = 後。`backRows` の行だけ back)。1コマ = ゲームの1刻み(fps 60)で、`phaseNames`・`phaseFrames` が「発生・持続・硬直」などの区切り
- build.py で作り直すと同じファイルが更新されるだけなので、スライス済みの設定は保たれる(手で設定したときは、コマ数や大きさを変えたら切り直す)

## ツールが足りないとき

このツールは過去作(MyRogueTD・MyPlatformer・GRADIENT・MagicDungeon・HoutiDungeon)の絵から作った出発点で、**コピーした時点でこのプロジェクトのもの**。作りたい絵に合わなければ、ツールに絵を合わせるのではなく、ツール本体を直す。

- 次のどれかに当たったら、近い絵で妥協せずに本体(`Tools/CraftTools/sprite/`・`image/`)を直す: 形の部品・塗り方で**狙った見た目に届かない**(新しい形・グラデーション・半透明の重ね塗りが要る) / 定義の側に**汎用の描画関数**(図形・線・ディザなど、この作品の絵柄と関係ない処理)を書き始めた / 書き出しの形(シートの並べ方・一覧の項目)が**Unity 側の使い方に合わない**
- 直す前に `Tools/CraftTools/CHANGES.md` を読み、その手順(変更前の結果を取る → 直す → このプロジェクトの生成物で確かめる → 手順書も直す → 記録する)に従う。「変更前の結果」との比較は compare.py で行う
- 小さな追加は進めて報告し、大きな改造(3ファイル以上・定義の書き方が変わる・検査を外す)は着手前に方針を示す

## やってはいけないこと

- **PNG を直接編集しない**。次の再生成で消える。必ず定義か本体を直して書き出し直す
- **検査を理由なく緩めない**。端で切れた絵は目で並べても気づけない(過去作で何度も起きた)
- **配布元の新しい版で `Tools/CraftTools/` を上書きしない**。このプロジェクトの改造が消える。取り込み方は `CHANGES.md`
- **PNG ファイルを消すときは確認を取る**。定義からシートを消しても、書き出し済みの PNG は残る(Unity 側で参照されている可能性があるため、自動では消さない。build.py が「定義に無い PNG」として知らせる)
