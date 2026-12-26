# Unity 側の部品(ドット絵の取り込みと再生・モデルの当たり判定)

2つの部品が入っている。互いに関係が無いので、使うほうだけをコピーしてよい。

- **ドット絵**: `sprite/build.py` が書き出した PNG を、一覧 `sprites.json` のとおりに自動で取り込み、名前で引いて再生する
- **モデルの当たり判定**: `model/build.py` が書き出した FBX の粗い形(`Col1`, `Col2`, …)を、取り込むときに Collider へ替える(`Editor/GeneratedModelImporter.cs` の1つだけ。下の「モデルの当たり判定」)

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

## 問題が出たら

そのプロジェクトの `LESSONS.md` に記録し(症状・原因・解決・教訓)、配布元へ持ち帰る。
