# Claude_CraftTools

Unity プロジェクトにコピーすると、Claude Code が過去のゲーム制作の知見を使って素材を生成できるようになるツール一式。

**これは完成品のライブラリではなく、出発点(スターターキット)。** コピーした時点でツールはそのプロジェクトのものになり、
プロジェクトの作風・人物・音に合わせて Claude Code が本体を読んで直していく。ツールに作品を合わせるのではなく、作品にツールを合わせる
(改造の規則と記録は `Tools/CraftTools/CHANGES.md`)。

| スキル | できること | 状態 |
|---|---|---|
| `craft-sound` | SE・BGM・ジングルを合成して WAV に書き出す | 使える |
| `craft-model` | 3Dモデル(武器・道具・家具・乗り物・島や岩などの景色。骨で変形しない物)を Blender で生成して FBX に書き出す | 使える(当たり判定の粗い形を Unity で Collider に替えるには、`Tools/CraftTools/unity/` の雛形をコピーして使う) |
| `craft-character` | 人型キャラクター(素体・顔・髪・服・表情、Humanoid のボーンとウェイト付き)を生成して FBX とテクスチャに書き出す。モーション(姿勢のキー・物へ手を伸ばす IK・しゃがむ・座る・卓に手を置く)も作って FBX に書き出す | 使える(モーションは固定キャストの人物のみ。Humanoid の取り込みとモーションのリターゲットは Gohassha で使用済み) |
| `craft-anime-character` | 設定画(三面図)をなぞって、アニメ調のキャラクターを1人ずつ作る。トゥーンの陰影と輪郭線・表情・揺れる髪と服・ポーズを、1つの専用ファイル(`.craftchar`)にして Unity へ渡す | 使える(URP 専用。作って確かめたのは手本のレイ1人で、ボブ以外の髪型は未検証。Unity は Mac の Editor でだけ確認。`Tools/CraftTools/unity/` の雛形をコピーして使う) |
| `craft-sprite` | 2Dのドット絵(横向き・8方向の見下ろしのキャラや敵のアニメ・エフェクト・背景)を描いて PNG のシートと一覧 json に書き出す | 使える(Unity の自動の取り込みと再生は `Tools/CraftTools/unity/` の雛形をコピーして使う。Unity 上での動作は未確認) |
| `craft-ui` | UI の枠・カード・ロゴなどの滑らかな2Dの絵を描いて PNG と一覧 json に書き出す | 使える(Unity での自動の取り込みは未作成) |
| `craft-review` | 作った素材をブラウザで見て・動かして・聞いて、赤ペンとコメントを入れる。「確認して」と言うと Claude がそれを読んで直す | 使える(3D のモーションは決まった向きから描いた絵。3D を回しながらの確認は未作成) |
| (`craft-anim`) | 人型のモーションは `craft-character` に含めた(Gohassha で作った形に、PandoraJack の座ったモーションの書き方を足した) | — |

必要なもの: macOS / Python 3(仮想環境を作るため)/ Blender 3.4(3Dモデル。`/Applications/Blender.app` 以外なら環境変数 `BLENDER` で場所を指定)

## 導入

Unity プロジェクトのルート(`Assets/` がある場所)で:

```sh
# 1. コピー(.claude と Tools だけ。README などはプロジェクトの同名ファイルを上書きしないよう持ち込まない。
#    .venv はマシン固有、CraftData は配布元で試した素材や赤入れなのでコピーしない)
SRC=<このフォルダ>
rsync -a --exclude '.venv' --exclude '__pycache__' --exclude '.DS_Store' --exclude 'CraftData' "$SRC/.claude" "$SRC/Tools" ./

# 2. Python の仮想環境を作る(numpy・scipy・Pillow を入れる。初回のみ・要ネット接続)
sh Tools/CraftTools/setup.sh          # [SETUP-OK] が出れば成功

# 3. 動作確認(過去作の音・ドット絵・モデルを一時フォルダに書き出す)
Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py \
    --defs Tools/CraftTools/samples/battleai/sound_defs.py --out /tmp/craft_sound_check   # [SOUND-OK] が出れば成功
Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py \
    --defs Tools/CraftTools/samples/myroguetd/sprite_defs.py \
    --out /tmp/craft_sprite_check --preview /tmp/craft_sprite_preview   # [SPRITE-OK] が出れば成功
Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py \
    --defs Tools/CraftTools/samples/pandorajack_ui/ui_defs.py \
    --out /tmp/craft_ui_check --preview /tmp/craft_ui_preview   # [UI-OK] が出れば成功
sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- \
    --defs Tools/CraftTools/samples/soldusk/model_defs.py \
    --out /tmp/craft_model_check --preview /tmp/craft_model_check   # [MODEL-OK] が出れば成功
sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py -- \
    --defs Tools/CraftTools/samples/pandorajack/character_defs.py \
    --out /tmp/craft_character_check --preview /tmp/craft_character_check   # [CHARACTER-OK] が出れば成功
Tools/CraftTools/.venv/bin/python -B Tools/CraftTools/anime/build.py \
    --name rei --data Tools/CraftTools/samples/rei --head-only --out /tmp/craft_anime_check   # [ANIME-OK] が出れば成功
```

### 置き方と書き出し先

上のように**中身をルートへ置く**のを勧める。このフォルダごとルートへ置いても使えるが、次の点が違う。

- 書き出し先(`Assets/…`)は、どちらの置き方でも正しく決まる。ツールが上へたどって、`Assets` と `ProjectSettings` の両方があるフォルダを Unity のルートとみなす(以前はフォルダごと置くと、Unity から見えない `Claude_CraftTools/Assets/` に書いていた)
- 定義(`Tools/CraftData/`)と確認用の画像は、いつもツールと同じ側の `Tools/` に置かれる
- 文書のコマンドは `Tools/` のある場所で実行する書き方なので、フォルダごと置いたときは `Claude_CraftTools/` に移ってから実行する
- フォルダごと置くと、スキルは `Claude_CraftTools/` の下のファイルを扱うまで Claude Code に読み込まれないことがある

Unity のルートが見つからないときは、書き出しの最後に「注意: Unity プロジェクト…が上に無い」と出る。`--out` で出力先を渡したなら、そのままでよい。

既にプロジェクトに `.claude/` がある場合も、上のコピーは `.claude/skills/craft-*` を足すだけで、既存の設定は上書きしない(同名のスキルがある場合を除く)。

## 使い方

Claude Code に普通に頼む。例: 「ジャンプの SE を作って」「タイトル画面の BGM を作って」「被弾音をもっと重く」「剣のモデルを作って」「宝箱が欲しい」「飛行機と、付け替えられるエンジンを作って」「プレイヤーキャラを4人作って」「兵士の見た目を体格違いで」「この設定画の女の子を3Dモデルにして」「敵のドット絵を作って」「斬撃のエフェクトが欲しい」「草原の背景タイル」「メッセージウィンドウの枠を作って」「タイトルロゴが欲しい」

### 見て・聞いて、直しを頼む

素材ができると、Claude が確認画面の URL とコマンドを渡す。開いて、直してほしい所に赤ペンで描くかコメントを書き、チャットで「確認して」と送る(書いたものは自動で保存される)。

- **絵**: 上に赤ペンで描く
- **動き**: 再生しながら見て、描き始めるとそのコマで止まる。スペースキーで再生と停止、← → で1コマずつ
- **音**: 選ぶとすぐ鳴る。気になる所で「今の位置をコメントに書く」を押すと、`[0:12.3]` のように位置が入る

画面は Claude Code のセッションが終わると止まる。自分で開くには:

```sh
Tools/CraftTools/.venv/bin/python Tools/CraftTools/review/serve.py --open   # 止めるときは Ctrl+C
```

既定の部品で作れないもの(特徴の強い人物・変わった形・新しい音色)に当たったら、Claude Code は回避策を重ねずにツール本体を直す。
「ツールをこのプロジェクト向けに改造して」と頼んでもよい。入れた改造は `Tools/CraftTools/CHANGES.md` に記録される。

## 構成

```
.claude/skills/craft-sound/     スキル(手順・レシピ・譜面の書き方)
.claude/skills/craft-model/     スキル(手順・モデルの書き方・落とし穴)
.claude/skills/craft-character/ スキル(手順・キャラクターと服の書き方・落とし穴)
.claude/skills/craft-anime-character/ スキル(手順・設定画のなぞり方・落とし穴)
.claude/skills/craft-sprite/    スキル(手順・ドット絵の書き方・落とし穴)
.claude/skills/craft-ui/        スキル(手順・UI 画像の書き方・落とし穴)
.claude/skills/craft-review/    スキル(確認画面の渡し方・赤入れの読み方)
Tools/CraftTools/               ツール本体。コピー後はプロジェクトのもの(直してよい)
  CHANGES.md                    本体を直すときの規則と、プロジェクトで入れた改造の記録
  setup.sh, requirements.txt    仮想環境の作成
  common/                       共通の部品(材質の定義・起動の定型処理)
  sound/                        音の合成と書き出し
  image/                        2D画像の共通処理(シート・検査・一覧 json・確認用画像・候補の見比べページ・比較ツール compare.py)
  sprite/                       ドット絵の描画(キャンバス・形と塗り・部位リグ・8方向の疑似3D・動きの時間・エフェクト・つながる背景)と書き出し
  ui/                           滑らかな絵の描画の補助(縮小・画素ごとの距離で描く・色の掛け方・9スライス・文字と字形の照合・読み直しの検証)と書き出し
  mesh/                         形の組み立てと検証(bpy なし。断面を並べた筒・丸い翼・曲面に沿う板・溶け合う丸い形)
  blender/                      Blender の共通処理(run.sh・材質・FBX・プレビュー)
  model/                        モデルの定義・検証(check.py)・書き出し(build.py)
  character/                    キャラクターの素体・顔・髪・定義・検証(check.py)・書き出し(build.py)・モーションの書き出し(anim_build.py)
  anime/                        設定画をなぞって作る、アニメ調のキャラクター(形・表情・骨・揺れる布と髪・ポーズを組む build.py と、Unity へ書き出す export.py)
  review/                       絵・動き・音を確かめて赤入れする画面(serve.py)と、赤入れを読む入口(notes.py)
  unity/                        Unity 側の雛形(ドット絵の自動の取り込みと再生、モデルの当たり判定、アニメ調のキャラクターの取り込みとシェーダー。Assets/ へコピーして使う。手順は中の README.md)
  samples/                      過去作の定義(手本)
  templates/                    新しいプロジェクト用のひな形
Tools/CraftData/                プロジェクトごとのデータ(初回に Claude が作る)。何を作るかはここ、どう作るかは CraftTools
  project_defs.py               プロジェクト共通の材質の表・大きさの基準(モデル・キャラクターで共有)
  sound_defs.py / model_defs.py 音・モデルの定義
  sprite_defs.py                ドット絵の定義(組み立て関数・データは同じフォルダに別ファイルで置いてよい)
  ui_defs.py                    UI 画像の定義(寸法と色・描く関数・見本・検証は同じフォルダに別ファイルで置いてよい)
  character_defs.py, garments.py キャラクターの定義と服の組み立て関数
  <名前>_defs.py ほか           アニメ調のキャラクターの定義(1人につき5つ: _defs・_face・_outfit・_outfit_paint・_rig)。設定画は sheets/<名前>/
  anim_defs.py                  モーションの定義(人物ごとに分けてよい。例: astronaut_anim_defs.py)
  preview/                      確認用の画像(ツールが書き出す)
  review/                       赤入れ(open/ が未対応、done/ が対応済み)
```

## 更新

導入したあとのツールはプロジェクトのもので、プロジェクトごとに改造されている。**新しい版で上書きしない**(改造が消える)。
配布元の改良が欲しいときは、差分を見て選んで取り込む。

```sh
SRC=<新しい版のこのフォルダ>
diff -ru -x .venv -x __pycache__ -x .DS_Store Tools/CraftTools "$SRC/Tools/CraftTools"
diff -ru -x .DS_Store .claude/skills "$SRC/.claude/skills"
```

差分のうち欲しいものを Claude Code に「配布元のこの変更を取り込んで」と頼む。手順は `Tools/CraftTools/CHANGES.md` の「配布元の新しい版を取り込むとき」。
`requirements.txt` が変わった場合は `setup.sh` をもう一度実行する。

まだ本体を何も改造していないプロジェクト(`CHANGES.md` の記録が空で、上の diff が配布元の変更だけ)なら、フォルダごと入れ替えてもよい。

逆に、プロジェクトで入れた改造のうちほかの作品でも使えるもの(`CHANGES.md` の範囲が「汎用」)は、配布元へ取り込む。
配布元に入れるときだけ、手本(`samples/`)の検査と書き出しの結果が変わらないことを確かめる。

### 古い形式の定義からの移行

2026-10-07 より前の `Tools/CraftData/model_defs.py` は、材質の表(`MATERIALS`)と `PREVIEW_REFERENCE_HEIGHT` をファイルの中に持っていた。
今は、材質の表と大きさの基準をプロジェクト共通の `Tools/CraftData/project_defs.py` にだけ置く(キャラクターなどと共有するため)。
古い形式のまま書き出すと、移し先を書いたエラー(`[CHECK-NG]` / `[MODEL-NG]`)で止まる。次のように移す:

1. `Tools/CraftTools/templates/project_defs.py` を `Tools/CraftData/project_defs.py` にコピーする
2. `model_defs.py` の `MATERIALS` を `project_defs.py` の `MATERIALS` へ移す(`PREVIEW_REFERENCE_HEIGHT` は `REFERENCE_HEIGHT` という名前で移す)
3. `model_defs.py` から `MATERIALS` と `PREVIEW_REFERENCE_HEIGHT` を消す

Claude Code に「model_defs.py を新しい形式に移行して」と頼んでもよい。

同じ定義からは何度作り直しても同じ音になる。揺らぎ・位相・残響の乱数は「曲名+パート名」などの用途ごとに分けてあるので、ツールにドラムの種類が増えたり、定義にパートを足したりしても、ほかのパートの揺らぎは変わらない(曲全体は最後に最大音量で正規化するので、大きなパートを足すと全体の音量は変わる)。合成の処理そのもの(フィルタの計算など)をツール側で変えた場合は、その処理を使う音が変わる。

## 出典

- 音源: BattleAI(`tools/soundgen`)、PairPro(`tools/make_se.py`)、Gohassha(生楽器寄りの音色・スウィング・ストローク・物理的な SE と、その音の定義。このツールを最初に使った作品からの逆輸入)、星紡ぎの振り子(ピアノ・弓で弾く弦・ホールの残響・ペダル・声部をつなぐ和音と、室内楽の3曲の定義。楽器をツールにある音色から選んで電子っぽくなった経緯と、その対策の手順書)、MagicDungeon(叩く板・吹く楽器・3拍子・石の地下室の残響・よれ・きらめきとはぜる音・層ごとの歪みと左右の移動と、SE 61個・BGM 6曲の定義)、AirFun(金管・エレキベース・生のドラムセット・奏法の印・屋外の残響・継ぎ目なく鳴らし続ける SE と、SE 92個・BGM 6曲・ジングル1つの定義)
- 3Dモデル: SOLDUSK(`Tools/ModelGen` の武器)、PandoraJack(`Tools/AssetGen` の家具)、3DModelCreater(落とし穴)、Gohassha(ロケット・管制室・発射場・街の定義と、FBX の材質の並びの扱い)、AirFun(溶け合う丸い形・丸い翼・曲面に沿う板・組んだ姿のプレビュー・光る材質・当たり判定の子と、飛行機・敵機・島・遺跡・雲・空クジラなど 60 個の定義、`unity/` の当たり判定の取り込み)
- ドット絵: MyRogueTD(`Tools/SpriteGen` のキャラ・敵・エフェクト・背景)、MyPlatformer(`Tools/SpriteGen`)、GRADIENT(`Tools/Sprites` の8方向の疑似3D・エフェクト・重ねた確認、`Tools/Stage` の背景、落とし穴)、MagicDungeon(誇張のイージング・伸び縮み・軌跡・残像・ばねの揺れ・霧散と崩れ・頭をカメラへ振る作り方、プレイヤー・骸骨・狼・魔法のエフェクト・つながる壁の定義、落とし穴)、HoutiDungeon(不透明の板・光のにじみ・候補の見比べページ、体形の違う4人の定義、落とし穴)。Unity の雛形(`unity/`)は、この2作の取り込みスクリプトから
- UI 画像: PandoraJack(`Tools/AssetGen` のトランプ・UI の部品・確認用の見本・検証、落とし穴)。同梱のフォントは Cinzel と M+ FONTS の MPLUS1-Black(どちらも SIL Open Font License 1.1。ライセンスは `samples/pandorajack_ui/fonts/`)。Gohassha(`Tools/CraftData/make_monitor_art.py` のモニターに重ねるパネルと砂嵐、`make_skybox.py` の空のパノラマ、画素ごとの距離・向きで描く作り方)。AirFun(飛行中の表示・ステッカー風の画面の部品・ロゴ・タッチ操作の部品 30 枚の定義)。同梱のフォントは源柔ゴシックX(SIL Open Font License 1.1。ライセンスは `samples/airfun_ui/fonts/`)
- キャラクター: PandoraJack(`Tools/AssetGen/character` の素体・顔・髪・リグ・4人、`anim_spec.py`・`build_anims.py` の座ったモーション9クリップと毎フレーム解き直す作り方)、SOLDUSK(`Tools/ModelGen` の体格キー・軍服)、3DModelCreater(落とし穴)、Gohassha(頭頂の形・髪なし・頭の部品と頭の別メッシュ・表情・親指・モーションの書き出しと6人とモーション3組の定義。このツールを最初に使った作品からの逆輸入)、DeepReyer(設定画をなぞるアニメ調のキャラクター `anime/` の全部、Unity の取り込み・トゥーンのシェーダー・布と髪の揺れ・確認用のシーン、レイの定義と設定画、落とし穴)。レイの設定画とキャラクターデザインは MIT の対象外(`samples/rei/LICENSE.txt`)
