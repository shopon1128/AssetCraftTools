# Unity 側の部品(ドット絵の取り込みと再生・モデルの当たり判定・アニメ調のキャラクター)

3つの部品が入っている。互いに関係が無いので、使うほうだけをコピーしてよい。

- **ドット絵**: `sprite/build.py` が書き出した PNG を、一覧 `sprites.json` のとおりに自動で取り込み、名前で引いて再生する
- **モデルの当たり判定**: `model/build.py` が書き出した FBX の粗い形(`Col1`, `Col2`, …)を、取り込むときに Collider へ替える(`Editor/GeneratedModelImporter.cs` の1つだけ。下の「モデルの当たり判定」)
- **アニメ調のキャラクター**: `anime/export.py` が書き出した `.craftchar` を、動き・表情・揺れる布と髪のそろったモデルにする(`Character/` の全部。下の「アニメ調のキャラクター」)

どれも**雛形**なので、`Assets/` へコピーしてから使う(ここに置いたままではコンパイルされない)。コピーした後はプロジェクトのもので、直してよい。

## ドット絵

| ファイル | 役割 |
|---|---|
| `Editor/GeneratedSpriteSettings.cs` | **プロジェクトごとに変える値**(1ユニットの画素数・出力先・一覧の置き場所)。まずここを直す |
| `Editor/GeneratedSpriteImporter.cs` | 絵が取り込まれるたびに、ドット絵の設定・コマの切り分け・足元の pivot をそろえる |
| `Editor/GeneratedSheetList.cs` | `sprites.json` を読む |
| `Editor/GeneratedSpriteLibraryBuilder.cs` | 全シートの一覧 `SpriteSheetLibrary.asset` を自動で作る(手で作り直すメニュー: Tools > CraftTools > Rebuild Sprite Library) |
| `Runtime/SpriteSheetLibrary.cs` | 実行中にシートを名前で引く一覧。向き(方向 → 行)もここで決める |
| `Runtime/SpriteSheetPlayer.cs` | シート1枚を SpriteRenderer で再生する |

出典は MagicDungeon と HoutiDungeon の取り込みスクリプト。2作で動いていた形に、次を足して1つにまとめた:
PNG と一覧の大きさが食い違うと止まる / 向きを行数ではなく `rowAngles` で決める(16方向や、8行のタイルがあるため)/ fps 0 の1枚絵 / 長時間のループ。

### 導入

1. パッケージ `com.unity.2d.sprite`(2D Sprite)が入っていることを `Packages/manifest.json` で確かめる(2D のテンプレートには入っている)
2. Unity のルート(`Assets/` のある場所)でコピーする

   ```sh
   T=Tools/CraftTools        # フォルダごと置いたプロジェクトでは Claude_CraftTools/Tools/CraftTools
   mkdir -p Assets/Editor/CraftTools Assets/Scripts/CraftTools
   cp "$T"/unity/Editor/GeneratedS*.cs Assets/Editor/CraftTools/   # ドット絵用の4つ(名前が GeneratedS で始まる)
   cp "$T"/unity/Runtime/*.cs Assets/Scripts/CraftTools/
   ```

3. `GeneratedSpriteSettings.cs` の `PIXELS_PER_UNIT` を、`sprite_defs.py` の冒頭に書いた1マスの画素数に合わせる
4. `build.py` を `--only` なしで実行して、絵と `sprites.json` を書き出す

asmdef(アセンブリ定義)を使うプロジェクトでは、Editor 側の asmdef の参照に `Unity.2D.Sprite.Editor` と、Runtime 側を置いた asmdef を足す。

同じ名前のクラス(`GeneratedSpriteImporter` など)がすでにあるプロジェクトには、そのままコピーしない(二重の定義でコンパイルが止まる)。

### 使い方

```csharp
[SerializeField] private SpriteSheetLibrary _library;   // Assets/Data/SpriteSheetLibrary.asset を割り当てる
[SerializeField] private SpriteSheetPlayer _player;

SpriteSheetLibrary.Sheet walk = _library.Find("Characters/Player/walk");
_player.Play(walk, walk.RowFor(moveDir));   // 向きのあるシートは、方向から行を決める
_player.SetRow(walk.RowFor(moveDir));       // 歩きながら向きだけ変える
_player.OnFinished += ReturnToIdle;         // ループしない動作が終わったとき
```

定義の meta で足した値(`castPoints`・`phaseNames`・`areaRadius` など)を実行中に使うときは、次の3か所に同じ値を足す。入れてあるのは、どの絵にも要る値だけ。

1. `GeneratedSheetList.cs` の `GeneratedSheetDef` に、`sprites.json` のキーと同じ名前のフィールド(無いシートでは空か 0 になる)
2. `SpriteSheetLibrary.cs` の `Sheet` に、保存する項目と読むためのプロパティ
3. `GeneratedSpriteLibraryBuilder.cs` の `Build` で、1 から 2 へ渡す

設定や取り込みの処理を変えたら `PROCESSOR_VERSION` を 1 上げる(上げないと、取り込み済みの絵に反映されない)。

### 最初に使うときの確認(Unity での動作は未確認)

この形にまとめた後は、Unity のコンパイラでエラーが無いことと、向きの計算だけを確かめてある。**Unity 上での取り込みと再生はまだ試していない。** 最初に使うプロジェクトで次を確かめる。

1. Console にエラーが無い
2. `Assets/Sprites/Generated/` の PNG を1枚選ぶと、Sprite Mode が Multiple で、コマの数が `sprites.json` の frames × rows と同じ
3. シーンに置いたキャラの足元が、オブジェクトの位置に合っている(pivot)
4. `Assets/Data/SpriteSheetLibrary.asset` ができていて、再生すると向きとコマが正しい
5. `build.py` で書き出し直しても、シーンに置いたスプライトの参照が切れない

## モデルの当たり判定

見た目のメッシュをそのまま Collider にすると、面の数が多すぎて重い。定義で `MeshData("Col1", collision=True)` の子に粗い凸の形を入れておくと(書き方は craft-model の `references/modeling_guide.md`)、
取り込むときに `GeneratedModelImporter.cs` が Renderer と MeshFilter を外し、convex の MeshCollider に替える。FBX を作り直しても、Collider を付け直さなくてよい。

1. Unity のルートでコピーする(これ1つで動く。2D Sprite のパッケージは要らない)

   ```sh
   T=Tools/CraftTools        # フォルダごと置いたプロジェクトでは Claude_CraftTools/Tools/CraftTools
   mkdir -p Assets/Editor/CraftTools
   cp "$T"/unity/Editor/GeneratedModelImporter.cs Assets/Editor/CraftTools/
   ```

2. FBX を `Assets/Models/Generated/` 以外に書き出すなら、スクリプトの `GENERATED_DIR` を合わせる
3. 確かめ方: FBX を選んで開くと、`Col1` などの子に Mesh Collider(Convex にチェック)だけがあり、Mesh Renderer が無い

出典は AirFun の `ModelImport.cs`(空の島・遺跡・岩の当たり判定に使用)。この形にした後も、Unity 6000.3 で手本 `samples/airfun` の島と空クジラを取り込み、`Col` の子がすべて convex の MeshCollider になることと、`GENERATED_DIR` の外のモデルが変わらないことを確かめた。

## アニメ調のキャラクター

`名前.craftchar` には、形・骨・動き・表情・揺れ物の値が入っている。FBX にしないのは、影の割合・輪郭線を押し出す向き・揺れ物の値を運べず、Blender で見た絵と変わってしまうため。ほかのソフトでは開けない。

| 場所(`Character/`) | 役割 |
|---|---|
| `Editor/CraftCharacter*.cs` | 取り込み。骨・Humanoid の Avatar・メッシュ・材質・動きを作り、下の部品を付ける |
| `Runtime/CharacterFace.cs` | 表情(強さ 0〜1)と、まばたき |
| `Runtime/SwayCloth.cs` `SwayJob.cs` `SwayData.cs` | 布と髪の揺れ |
| `Runtime/HalfTurnBones.cs` | ひじとひざがつぶれるのを防ぐ、補助の骨 |
| `Shaders/CraftToon*` | 本体・輪郭線・前髪に透ける眉 |
| `Editor/CharacterViewer*.cs` `Runtime/CharacterViewer.cs` `OrbitCamera.cs` `FineCamera.cs` `Shaders/ViewerFloor.shader` | 確認用のシーン。ゲームでは使わない |

### 導入

1. URP・Input System・uGUI が入っていることを確かめる(URP 17.3・Unity 6000.3 で作った。Burst などは URP と一緒に入る)
2. Unity のルートでコピーする

   ```sh
   T=Tools/CraftTools        # フォルダごと置いたプロジェクトでは Claude_CraftTools/Tools/CraftTools
   mkdir -p Assets/Editor/CraftTools Assets/Scripts/CraftTools Assets/Shaders/CraftTools
   cp "$T"/unity/Character/Editor/*.cs Assets/Editor/CraftTools/
   cp "$T"/unity/Character/Runtime/*.cs Assets/Scripts/CraftTools/
   cp "$T"/unity/Character/Shaders/* Assets/Shaders/CraftTools/
   ```

3. `anime/export.py` で書き出す(`--name rei` なら、出力先は `Assets/Models/Generated/Characters/Rei/`)。絵の取り込みの決まりが増えるので、最初の1回だけ、プロジェクトの全部の絵が取り込み直される
4. Project ウィンドウで `.craftchar` を右クリックして「CraftTools > 確認用のシーンを作る」。AnimatorController・プレハブ(`Assets/Prefabs/名前.prefab`)・シーン(`Assets/Scenes/名前Viewer.unity`)ができる。再生すると、動き・表情・風を選んで眺められる

シェーダーの置き場所を変えるときは、`CraftCharacterLooks.cs` の `SHADER_DIR` も変える。

### 使い方

シーンにはプレハブを置く。

```csharp
_face.Show("Joy", 0.6f);                         // CharacterFace。表情の名前と強さ。名前は、定義の EXPRESSIONS のキー
_animator.CrossFadeInFixedTime("Chest", 0.35f);  // 動きの名前は、定義の CLIPS と SHOTS のキー
_cloth.Wind = new Vector3(-3f, 0f, 0f);          // SwayCloth。まわりの風(m/s²。重さは 9.7)
_cloth.Settle();                                 // 別の場所へ置き直した後や、姿勢を一瞬で変えた後に呼ぶ
```

- 動きは、どれもその場の動き。歩かせるときは、根元をゲームの側で進める。進んだ分の向かい風と、急に曲がったときに置いていかれる動きは、`SwayCloth` が根元の動きから自分で付ける
- Humanoid なので、ほかで作った Humanoid の動きも使える(手首や腕が大きく違う動きでは、布の当たりを見て確かめる)

### 見え方と、描画の設定

- **色**: 光が当たる所は、塗った色のまま出る(光を強くしても、それより明るくならない)。ブルーム・トーンマッピング・周辺減光を使うと色が変わる。確認用のシーンでは、`名前Viewer/PlainColor.asset` で打ち消している
- **縁の光**(髪のふちの明るい線)は、不透明の物より先に奥行きを描く設定でだけ付く。URP のひな形の PC 用の設定では、SSAO がそれをしている。SSAO を外すときは、Renderer の Depth Texture Mode を Force Prepass にすると、同じ見た目のまま残る
- **SSAO の影は、体に付かない**(塗りが使っていない)。それでも処理の時間は掛かり、4K で顔に寄ると、M2 の Mac で1コマ18ミリ秒のうち12ミリ秒が SSAO だった
- **細い線**: 全身が小さく映ると、髪の線や布の重なりは1画素より細くなり、点線のように途切れて見える。MSAA では良くならない(半透明の輪郭線と組むと、かえって荒れる)。確認用のシーンは、`FineCamera` が画面より細かく描いてから縮めている。ゲームのカメラでは、RPAsset の Render Scale を 1.5 にすると、同じように途切れなくなる(線は少し淡くなる)

### 直す・足す

| したいこと | すること |
|---|---|
| 形・色・表情・材質の値を変える | 定義を直して `export.py`。シーンもプレハブもそのままで変わる(材質は取り込んだ物の中にあり、Inspector では直せない) |
| 動きを足す・外す | 定義の `CLIPS` か `SHOTS` を直して `export.py`(立つポーズが1つは要る。無いと書き出しが止まる)。確認用のシーンと、同じ名前のフォルダを消して、導入の 4 をもう一度行う。**プレハブは消さない**(ゲームのシーンに置いた物が外れる)。AnimatorController には足りない動きだけが入り、定義から無くなった動きは外れる(手で足した状態は残る) |
| 揺れの式を変える | `anime/sway.py` と `SwayJob.cs` の両方を直す。Blender の絵と Unity が、同じ計算をしている |
| ファイルに値を足す | 書く側 `anime/export.py` と、読む側 `CraftCharacterFile.cs`。形が変わるなら、`anime/unity_file.py` の `_VERSION` と `CraftCharacterFile.cs` の `VERSION` を一緒に上げる |
| 取り込みの処理を変える | `CraftCharacterImporter.cs` の `VERSION`(絵の設定なら `CraftCharacterPictures.cs` の `PROCESSOR_VERSION`)を 1 上げる。上げないと、取り込み済みの物に反映されない |

布を押さえるポーズ(定義の `Hold`。ひざを抱えて座る、など)は、Unity 側にまだ仕組みが無いので、書き出されない。

### 確かめてあること

Unity 6000.3.8f1・macOS で、取り込み・再生・9つの向きでの Blender の絵との比べ・揺れの計算の突き合わせ(Python と C# の差は平均 0.1mm 以下)を行った。どれも、画面を出さない Unity での確認。Mac の Editor 以外(ビルドした実行ファイル・Windows・スマホ)では確かめていない。

## 問題が出たら

そのプロジェクトの `LESSONS.md` に記録し(症状・原因・解決・教訓)、配布元へ持ち帰る。
