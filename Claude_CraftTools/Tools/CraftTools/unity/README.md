# Unity 側の部品(ドット絵の取り込みと再生)

`sprite/build.py` が書き出した PNG を、一覧 `sprites.json` のとおりに自動で取り込み、名前で引いて再生するための C#。
**雛形**なので、`Assets/` へコピーしてから使う(ここに置いたままではコンパイルされない)。コピーした後はプロジェクトのもので、直してよい。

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

## 導入

1. パッケージ `com.unity.2d.sprite`(2D Sprite)が入っていることを `Packages/manifest.json` で確かめる(2D のテンプレートには入っている)
2. Unity のルート(`Assets/` のある場所)でコピーする

   ```sh
   T=Tools/CraftTools        # フォルダごと置いたプロジェクトでは Claude_CraftTools/Tools/CraftTools
   mkdir -p Assets/Editor/CraftTools Assets/Scripts/CraftTools
   cp "$T"/unity/Editor/*.cs Assets/Editor/CraftTools/
   cp "$T"/unity/Runtime/*.cs Assets/Scripts/CraftTools/
   ```

3. `GeneratedSpriteSettings.cs` の `PIXELS_PER_UNIT` を、`sprite_defs.py` の冒頭に書いた1マスの画素数に合わせる
4. `build.py` を `--only` なしで実行して、絵と `sprites.json` を書き出す

asmdef(アセンブリ定義)を使うプロジェクトでは、Editor 側の asmdef の参照に `Unity.2D.Sprite.Editor` と、Runtime 側を置いた asmdef を足す。

同じ名前のクラス(`GeneratedSpriteImporter` など)がすでにあるプロジェクトには、そのままコピーしない(二重の定義でコンパイルが止まる)。

## 使い方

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

## 最初に使うときの確認(Unity での動作は未確認)

この形にまとめた後は、Unity のコンパイラでエラーが無いことと、向きの計算だけを確かめてある。**Unity 上での取り込みと再生はまだ試していない。** 最初に使うプロジェクトで次を確かめる。

1. Console にエラーが無い
2. `Assets/Sprites/Generated/` の PNG を1枚選ぶと、Sprite Mode が Multiple で、コマの数が `sprites.json` の frames × rows と同じ
3. シーンに置いたキャラの足元が、オブジェクトの位置に合っている(pivot)
4. `Assets/Data/SpriteSheetLibrary.asset` ができていて、再生すると向きとコマが正しい
5. `build.py` で書き出し直しても、シーンに置いたスプライトの参照が切れない

問題が出たら、そのプロジェクトの `LESSONS.md` に記録し(症状・原因・解決・教訓)、配布元へ持ち帰る。
