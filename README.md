# AssetCraftTools

ゲームの素材(3Dモデル・キャラクター・モーション・ドット絵・UI 画像・効果音・BGM)を、Claude Code に言葉で頼んで作るためのツール一式です。
Unity プロジェクトにコピーして使います。

過去に作った11本のゲームで使った素材作りの技術と失敗の記録を、次の作品でも使える形にまとめました。

| 拳銃 | 小銃 | 剣 |
|---|---|---|
| ![拳銃](Claude_CraftTools/Tools/CraftData/preview/model/Weapon_G01_quarter.png) | ![小銃](Claude_CraftTools/Tools/CraftData/preview/model/Weapon_G02_quarter.png) | ![剣](Claude_CraftTools/Tools/CraftData/preview/model/Weapon_G03_quarter.png) |

Python の定義から Blender で書き出したモデルの確認用画像です。

## できること

「宝箱のモデルを作って」「ジャンプの SE が欲しい」のように頼むと、内容に合ったスキルが動きます。

| スキル | 作れるもの | 書き出す形 |
|---|---|---|
| `craft-model` | 武器・道具・家具などの3Dモデル | FBX |
| `craft-character` | 人型キャラクター(体・顔・髪・服・表情)とモーション | FBX・テクスチャ |
| `craft-sprite` | ドット絵(横向き・8方向のキャラ、エフェクト、背景) | PNG・JSON |
| `craft-ui` | UI の枠・カード・ロゴ | PNG・JSON |
| `craft-sound` | 効果音・BGM・ジングル | WAV |
| `craft-review` | 作った素材をブラウザで確認し、赤ペンとコメントで直しを頼む画面 | — |

## 工夫したところ

- **素材をコードで定義する**: 何を作るか(定義)と、どう作るか(ツール本体)を分けています。色や寸法は定義を書き換えて作り直せます。
- **書き出す前に自動で検査する**: 服から体が突き抜けていないか、ドット絵が端で切れていないかなど、過去の作品で起きた失敗を検査にしました。
- **元の作品と見比べて移植する**: `samples/` は過去の作品から移した手本です。多くは、元の出力と画素やバイトの単位で一致することを確かめています。
- **見て、聞いて、直せる**: 絵や動きには赤ペンで、音には再生位置つきのコメントで直しを頼めます。

## 使い方

必要なもの: macOS / Python 3 / Blender 3.4(3Dモデルとキャラクターを作る場合)/ Claude Code

導入の手順と詳しい使い方は [Claude_CraftTools/README.md](Claude_CraftTools/README.md) にあります。

## 構成

```
Claude_CraftTools/
  .claude/skills/      Claude Code 用のスキル(手順・書き方・落とし穴)
  Tools/CraftTools/    ツール本体(Python・Blender・確認画面・Unity 用の C#)
    samples/           過去の作品から移した手本
  Tools/CraftData/     プロジェクトごとの定義と確認用画像
```

## 現在の状態

- 素材の生成と書き出しは、6つのスキルのどれも動きます。
- ドット絵を Unity へ自動で取り込む C# は、コンパイルまで確認済みで、Unity 上での動作は未確認です。

## 同梱しているフォント

Cinzel と M PLUS 1 を、SIL Open Font License 1.1 のもとで同梱しています。ライセンスの全文は [samples/pandorajack_ui/fonts/](Claude_CraftTools/Tools/CraftTools/samples/pandorajack_ui/fonts/) にあります。
