# キャラクターの定義の書き方

`Tools/CraftData/character_defs.py`(定義)と `Tools/CraftData/garments.py`(服の組み立て関数)の書き方。
import は `character_api` からだけにする(ツール内部のモジュールを直接 import しない)。

## 目次

1. 座標と約束
2. 定義ファイルに置く名前
3. 素体の寸法(BODY)
4. 体格(BUILDS)
5. 顔と髪型
6. 服の型と服
7. 服の組み立て関数(garments.py)
8. 人物(fixed)と ROSTER(variants)
9. 色

## 1. 座標と約束

- Z が上 / **-Y が正面** / 単位メートル / 足元(Z=0)が原点。**キャラクターの左は +X**(Left のボーンは +X 側)
- T ポーズ(腕は真横・水平)。ボーンは Humanoid の標準名 21 本(Hips, Spine, Chest, Neck, Head, Left/Right Shoulder・UpperArm・LowerArm・Hand・UpperLeg・LowerLeg・Foot・Toes)
- 素体・髪・服はすべて「断面のリングを積んだ閉じた筒」で、断面の分割数は定数(SEG=12)。**頂点数と並びはパラメータで変わらない**(変わるとシェイプキーが作れない)
- ウェイトは形を作るときに頂点ごとに決める(自動ウェイトは使わない)。全頂点で合計 1.0

## 2. 定義ファイルに置く名前

```python
MODE = "fixed"                       # または "variants"
BODY = {...}                         # 素体の寸法(既定値 DEFAULT_BODY からの差分)
BUILDS = DEFAULT_BUILDS              # 体格。既定から選ぶか差分で作る
FACE_TYPES = DEFAULT_FACE_TYPES      # 顔タイプ
HAIR_STYLES = DEFAULT_HAIR_STYLES    # 髪型
CLOTH_TYPES = {"kiton": ClothType(...)}
CLOTHES = {"Kiton": Cloth("kiton", label="キトン", params={差分})}
CHARACTERS = {"P1": Character(...)}  # fixed のとき
ROSTER = Roster(...)                 # variants のとき
```

名前(人物の ID・ROSTER の名前)は FBX のファイル名と Unity のオブジェクト名になるので、英字で始まる英数字と `_` だけ。

## 3. 素体の寸法(BODY)

既定値は PandoraJack の値(3.65頭身・全高 1.704m)。SOLDUSK は 3.4頭身・1.60m(`samples/soldusk/character_defs.py`)。

| 名前 | 意味 | 既定 |
|---|---|---|
| `total_height` | 全高(m) | 1.704 |
| `head_ratio` | 頭身。小さいほどデフォルメが強い | 3.65 |
| `leg_ratio` | 股下(全高に対する比)。**胴は余りとして決まる** | 0.31 |
| `neck_ratio` | 首の高さ(頭の高さに対する比) | 0.05 |
| `arm_length` | 腕の長さ(全高に対する比) | 0.394 |
| `head_width` / `head_depth` | 頭の幅・奥行き(頭の高さに対する比) | 1.15 / 1.15 |
| `shoulder_width` | 肩幅(頭の幅に対する比) | 1.253 |
| `torso_depth` | 胴の奥行き(肩幅に対する比) | 0.506 |
| `hip_ratio` | 腰幅(肩幅に対する比) | 0.916 |
| `arm_thickness` / `leg_thickness` | 腕・脚の太さ(頭の幅に対する比) | 0.314 / 0.36 |
| `foot_length` / `foot_width` | 足の長さ(頭の幅比)・幅(脚の太さ比) | 0.696 / 1.384 |
| `bulk` `belly` `chest` `waist` `shoulder_scale` `limb` `head_scale` | 体格パラメータ(普通は BUILDS で動かす) | 1 / 0 / 1 / 1 / 1 / 1 / 1 |
| `crown_rise` | 頭頂を持ち上げる高さ(頭の高さに対する比)。実際の全高がそのぶん伸びる | 0 |
| `crown_taper` | 頭の上側を上へ行くほど細らせる割合(0〜1)。大きいほど頭頂が尖る | 0 |

- **デフォルメに人間並みの股下(0.40)を与えない。** 脚だけ「ちゃんとして」不気味に見える(SOLDUSK で 0.40 にして悪化させ、0.30 に戻した)
- 足を長くしすぎない(全高の 20% でヒレに見えた)
- 打ち間違えた名前は check が「使えるのは …」と一覧を出して止める
- 頭頂の形(`crown_rise` `crown_taper`)は頭の高さ 0.70(顔の帯の上端)より上だけを変える。顔テクスチャ・関節・ボーンは動かず、`head_section` も同じ形を返すので髪と服は追従する。ガンジーの高い禿げ頭で 0.14 / 0.35(Gohassha)

## 4. 体格(BUILDS)

既定の8種: `Heavy`(太い)・`Gaunt`(痩せ)・`Slim`(細身。PandoraJack)・`Muscular`(筋肉質)・`BroadShoulder`・`NarrowShoulder`・`SmallHead`・`LargeHead`。

- 体格が触ってよいのは**太さ・幅・奥行き**だけ。全高・頭身・脚の長さ・首・腕の長さを触ると check が止める(体格はボーンを動かさないので、関節とずれて曲げたときに破綻する)
- 例外は `head_scale`(頭の大きさ)。頭は全頂点が Head ボーン1本に追従しているので、全高が変わっても曲げは破綻しない。頭身の違いはこれで作る
- 肩幅(`shoulder_scale`)は ±8% まで。肩の回転中心がボーンからずれるため
- 新しい体格は `BUILDS = dict(DEFAULT_BUILDS, Stocky={"bulk": 1.1, "limb": 1.15})` のように足す。何も変えない体格は check が止める
- variants では全部の体格がシェイプキーになる。対になる体格(Heavy/Gaunt)は Unity 側で1本の軸(-1〜+1)にまとめると「太っていて痩せている」が起きない

## 5. 顔と髪型

**顔タイプ**(テクスチャ。造形しない): F01 標準 / F02 鋭い目 / F03 穏やか / F04 細目 / F05 若い / F06 素朴 / F07 歴戦 / F08 古参 / F09 精悍 / F10 冷徹。
顔の位置は頭に対する割合で持つので、頭の大きさを変えても描き直さなくてよい。新しい顔は既定からの差分で作る:
`FACE_TYPES = dict(DEFAULT_FACE_TYPES, F11={**DEFAULT_FACE_TYPES["F05"], "eye_hw": 0.15})`(項目名を打ち間違えると check が一覧を出して止める)。

印象の変え方(3DModelCreater の知見): おとなしくするなら「まぶたを下げる・目尻の跳ね上げを消す・眉を水平に・口を小さく」の4点をまとめて動かす。つり目・たれ目は**目の形ごと**傾ける(まつ毛だけ傾けると白目が水平に残る)。頭が大きいデフォルメでは目も大きく・離して・低く置く。

**表情のための項目**(face_spec.BASE。既定は 0 = 描かないので、使わない顔は変わらない): `eye_closed`(1 で目を閉じて弧を描く)と `closed_arch`(正で ∩ 笑い、負で ∪ 穏やか)/ `gaze_x` `gaze_z`(視線。虹彩を目の半高の割合でずらす。負の gaze_z で伏し目)/ `mouth_open`(口を下へ開ける深さ)と `mouth_open_upper`(上へも開ける割合。0 で D、1 で O)/ `sweat_strength`(汗のしずく。位置は `sweat_x` `sweat_z` `sweat_r`)/ `gloom_strength`(額の縦線)。`brow_thick` を 0 にするとテクスチャの眉を描かない(眉を立体の部品で付けて表情で動かす人物用)。表情は人物の `expressions`(8 節)に差分で書く。

**髪型**: H01 刈り上げ / H02 短髪(七三) / H03 無造作 / H04 ポニーテール / H05 ボブ。H06 アフロ・H07 坊主・H08 オールバックは**封印中**(`DEFAULT_HAIR_SEALED`。形が髪に見えなかった)。
髪は頭の断面をなぞる厚みのある殻なので、頭の形・大きさを変えると自動で追従する。
殻なので、上端は全周で同じ高さになる。**禿げ頭(側頭部だけ髪が残る形)は作れない**。そのときは人物を `hair=None`(髪なし)にして、
残った髪は服の部品として作る(Head ボーン 1.0。手本: `samples/gohassha/garments.py` の `_hair_roll`)。

## 6. 服の型と服

```python
from garments import KITON_SLOTS, build_kiton

CLOTH_TYPES = {
    "kiton": ClothType(
        build=build_kiton,                 # garments.py の組み立て関数 build(c, body_params) -> BodyData
        label="キトン",
        slots=KITON_SLOTS,                 # garments.py で定義した材質スロット(並びの出どころを1つにする)
        rules=(CoversTorso(("Tunic", "Sash", "Belt")), CoversThighs(("Skirt_L", "Skirt_R"))),
        defaults={"tunic_thickness": 0.020, ...},   # 寸法はすべてここに出す(関数に直書きしない)
    ),
}
CLOTHES = {"Kiton": Cloth("kiton", label="キトン", params={"tunic_thickness": 0.026})}
```

- **slots** は材質スロットの並び。**garments.py に置き**、組み立て関数は番号を直書きせず `slot_index(SLOTS, "fabric")` で引く(並びを変えても番号がずれない。番号が範囲外なら check が止める)。既存の FBX があるなら、スロットは末尾に足す(Unity が材質の割り当てを番号で覚えているため)
  - `ColorSlot("fabric")` … 人物(ROSTER)の `colors["fabric"]` で塗る。材質名は `<人物ID>_Fabric`。`smoothness` で艶(既定 0.15)。キーに体の色の名前(`skin` `iris` `hair`)は使えない(材質名が体の材質とぶつかる)
  - `SharedSlot("Leather")` … `project_defs.py` の `MATERIALS["Leather"]`(小物と共有する材質)
- **rules** は「体が服を突き抜けていないか」の規則。全部の体格で確かめる
  - `CoversTorso(部品名…)` … 胴の高さの範囲で、部品(頂点と縦の辺の途中)が胴の断面より外にあるか(上着・衣・帯)。袖など同じ服の別の部品の中に隠れた所は数えない
  - `CoversThighs((左, 右))` … 左右の腿の裾が腿の断面より外にあるか(座る衣装)
  - `HemContainsLegs(部品名)` … 腰より下に垂れた裾の中に両脚が収まっているか(外套)
  - 股・首元は規則の対象外。プレビュー(体格ごとの図)で目で確かめる
  - 胴の突き抜けで止まったら、厚みを増やす前に**リングの段数**を見る(段数が少ないと、リングのあいだで体の膨らみを拾えない。SOLDUSK の上着は 7 段では太い体格の肩の脇が出て、9 段で直った)
- 服の違いは型を増やさず `params` の差分で作る(SOLDUSK: 標準軍服・外套・重装は同じ型)

## 7. 服の組み立て関数(garments.py)

手本: `samples/soldusk/garments.py`(上着・袖・ズボン・ブーツ)、`samples/pandorajack/garments.py`(衣・腿ごとの裾・袖・たすき・帯・サンダル)。コピーして直す。

**素体の断面をなぞって、外へオフセットする。** 服が独自の寸法を持つと、太い体格で体が服を突き抜ける。素体の断面を基準にすれば体格に自動で追従する。

```python
KITON_SLOTS = (ColorSlot("fabric"), ColorSlot("sash"), SharedSlot("Leather"), SharedSlot("Gold"))
MATERIAL_FABRIC = slot_index(KITON_SLOTS, "fabric")

def build_kiton(c, body_params):
    d = body_landmarks(body_params)            # 目印の寸法(下の表)
    cloth = new_garment(d)
    add_piece(cloth, "Tunic", _tunic(c, body_params, d), MATERIAL_FABRIC)
    for name, built, material in (("Sleeve", _sleeve(c, body_params, d), MATERIAL_FABRIC),):
        add_piece(cloth, f"{name}_L", built, material)          # 左(+X)を作って
        add_piece(cloth, f"{name}_R", mirror(*built), material)  # 右は鏡映(面の向きとボーン名の Left→Right も直る)
    return cloth
```

部品1つ = `(頂点, 面, 頂点ごとのウェイト)`。リングを積んで作る:

```python
rings, weights = [], []
for level in range(LEVELS):
    t = level / (LEVELS - 1)                                    # 胴の高さの割合(0 = 腰の底, 1 = 肩の上)
    rx, ry, cy, z = torso_section(p, d, t)                      # 素体の断面
    offset = max(c["tunic_thickness"], min_offset(max(rx, ry))) # 薄すぎると面の中央で肌が突き抜ける
    rings.append(ring_points((0.0, cy, z), rx + offset, ry + offset, ROUND_TORSO, "z"))
    weights.append(torso_weight(t))                             # 素体と同じウェイト(服だけ取り残されない)
built = with_caps(tube(rings, 下の中心, 上の中心), weights)
```

| 道具 | 使い方 |
|---|---|
| `body_landmarks(body_params)` | 目印の寸法(下の一覧)。組み立て関数の最初に1回呼ぶ |
| `torso_section(p, d, t)` | 胴の断面 (x半径, y半径, 中心y, z)。t は 0 = 腰の底 〜 1 = 肩の上 |
| `leg_section(p, d, z)` | 脚の断面 (x半径, y半径)。**実寸の z** で引く |
| `arm_section(p, d, x)` | 腕の断面 (奥行き半径, 高さ半径)。**X 座標**で引く(腕は X 方向へ伸びる) |
| `head_section(p, d, t)` | 頭の断面 (x半径, y半径, 中心y, z)。t は 0 = あご先 〜 1 = 頭頂。帽子・頭巾・覆面・眼鏡・ひげに使う(ウェイトは `Head` 1.0 にする)。顔テクスチャの位置(face_spec の割合)と同じ t なので、目や口に合わせて置ける |
| `torso_weight(t)` | 胴の高さに応じたボーンの重み(素体と同じ表) |
| `arm_weight(x, d)` | 左腕の X 位置に応じたボーンの重み(袖用) |
| `slot_index(SLOTS, 名前)` | 材質スロットの番号を名前で引く |
| `HUMANOID_BONES` | 使えるボーン名の一覧(ウェイトに無い名前を書くと check が止める) |
| `ring_points(中心, ra, rb, 角ばり, 軸)` | 断面を SEG 個の点に。軸 "z" は (幅, 奥行き)、"x" は腕用 (奥行き, 高さ) |
| `tube(リング列, 下の中心, 上の中心)` | 両端を扇で塞いだ閉じた筒 |
| `loop(リング列)` | 輪につないだ閉じた帯(たすき・ベルト) |
| `with_caps(built, リングごとのウェイト)` | ウェイトを頂点ごとに展開し、筒の両端の中心点のぶんを足す |
| `mirror(頂点, 面, ウェイト)` | X を反転して右側を作る |
| `min_offset(半径)` | 突き抜けない最低の厚み(多角形のへこみ + 隙間) |
| `ROUND_TORSO` `ROUND_LIMB` `ROUND_FOOT` | 断面の角ばり(2.0 = 楕円) |

素体をなぞらない立体の部品(眼鏡・ひげ・ヘルメットなど。`mesh/solids.py`)。どれも **(頂点, 面)** を返し、面は外向きにそろえてある。
ウェイトは付かないので、`verts, faces = path_tube(...)` のあと `(verts, faces, [(("Head", 1.0),)] * len(verts))` のように自分で付けて `add_piece` に渡す。

| 道具 | 使い方 |
|---|---|
| `path_tube(道筋, 半径の列, 分割数)` | 道筋に沿った閉じた筒(ひげ・眉・髪の房・眼鏡のつる・紐)。半径は点ごとの (横, 縦)。両端を細くすると先細りになる。**道筋は水平に近いこと**(縦の向きを +Z から取る) |
| `torus(中心, 半径, 針金の半径方向, 針金の軸方向, 軸, 分割数, 針金の分割数)` | 輪。軸 "y" は正面から見て丸い(眼鏡の縁)、"z" は真上から見て丸い(首のリング・腕輪)。針金の2つの半径を変えると平たい帯になる |
| `sphere_point(中心, 半径, 方位角, 仰角)` | 球の表面の点。方位角 0 = 左(+X)・-π/2 = 正面(-Y)、仰角 0 = 赤道・π/2 = 真上。球に沿う板(バイザー)を自分で組むときに使う |
| `sphere_dome(中心, 半径, 切り口の仰角, 分割数, 段数)` | 球を水平に切った上側の閉じた立体(ヘルメット・丸い蓋)。切り口の仰角が負なら赤道より下まで覆う |
| `ring_stack(リング列, 下の中心, 上の中心)` | `tube` と同じ作りで、1周の点の数を SEG 以外にできる(顔の前で大きく見える部品は SEG=12 では角ばる)。`with_caps` は SEG 前提なので使えない。ウェイトは自分で並べる |
| `outward(頂点, 面)` | 自分で組んだ閉じた立体の面を外向きにそろえる(巻き方向を式で決めず、体積の符号で直す) |

これらは分割数を自由にできるが、variants(体格可変)で使うときは「体格でトポロジを変えない」約束を守る(分割数を定数にする)。

`body_landmarks()` の目印(既定の体で): `total` 全高 / `head_h` `head_w` 頭 / `shoulder_w` `hip_w` `torso_d` `torso_h` 胴 / `hip_z` 股 / `spine_z` `chest_z` `neck_z` `head_z` `head_top_z` 背骨の高さ / `crown_h` 頭頂を盛り上げた高さ(m。実際の頭頂は `head_top_z` + これ) / `arm_z` 腕の高さ / `shoulder_x` `elbow_x` `wrist_x` `hand_end_x` 腕の X / `leg_x` 脚の X / `knee_z` `ankle_z` 膝・足首 / `toe_y` つま先(負 = 前)。

顔テクスチャの顔タイプ(FACE_TYPES)は**基準からの差分**なので、`DEFAULT_FACE_TYPES["F03"]["eye_x"]` のように位置を読むと KeyError になることがある。服の部品を目や口に合わせるときは、その顔タイプに位置のキーを明示しておき、服の型の defaults からそれを参照する(Gohassha のガンジー)。

約束:
- **ループの回数・リングの数をパラメータで変えない**(variants で体格ごとに頂点数が変わると check が止める)
- **組み立て関数は体格の値で分岐しない**(`if p["bulk"] > 1.1:` など)。トポロジが変わる
- 腿に沿う裾は腿のボーン(`LeftUpperLeg`)に追従させる。胴から長く垂らした裾は腰にしか追従できず、脚を前に出すと突き抜ける(PandoraJack で腿ごとに分けた理由。SOLDUSK の外套は腰丈で止めた)
- 首・袖口・裾の開口部は**塞がない**。素体(首・腕)が穴から見えるので内側は見えない(3DModelCreater で蓋をしたら「バケツの縁」になった)
- 部品の名前は rules で使う。左右は `_L` / `_R`

## 8. 人物(fixed)と ROSTER(variants)

```python
CHARACTERS = {
    "P1": Character(build="Muscular", face="F09", hair="H02", cloth="Kiton", label="赤", colors={
        "skin": (0.93, 0.76, 0.62), "iris": (0.42, 0.26, 0.14), "hair": (0.20, 0.13, 0.09),
        "fabric": (0.62, 0.11, 0.12), "sash": (0.93, 0.89, 0.80)}),
}
ROSTER = Roster(name="Soldier", label="隊員", faces=tuple(FACE_TYPES),
                hairs=tuple(k for k in HAIR_STYLES if k not in DEFAULT_HAIR_SEALED),
                clothes=tuple(CLOTHES), builds=tuple(BUILDS), colors={...})
```

- `build=None` は基準の体
- `hair=None` は髪なし(fixed のみ)。Hair メッシュを書き出さず、`colors` の `hair` も要らない。書き忘れで髪が消えないよう、省略はできない
- `head_parts="..."` は頭に付ける部品(眼鏡・ひげ・帽子など)の服(fixed のみ。省略可)。体の服とは別の `HeadParts` メッシュになる。**一人称のカメラから頭まわりだけをレイヤーで隠すときに要る**(服と同じメッシュだと、隠すと服まで消えて裸になる)。服の型は体を覆わないので `rules=()` でよい。手本: `samples/gohassha/character_defs.py` の `GandhiHead`
- `separate_head=True` は素体の頭を Body から抜き出し、別のメッシュ `BodyHead`(材質は肌と顔)にする(fixed のみ。既定 False)。Body の材質は肌だけになる。**一人称で自分の頭を隠すときに要る**。カメラを頭のボーンの子にしないと(下を向いたとき視点が沈むので子にしない)、横を向いたときに頭の側面がカメラのすぐ脇に来て映る。名前を `Head` にしないのは、Humanoid の Head ボーンと同じ名前の GameObject ができて取り違えるおそれがあるため
- `expressions={"Proud": Expression(face={...}, head_parts={...}, label="誇らしい"), ...}` は表情の差分(fixed のみ。省略可)。`face` は人物の顔タイプへの差分で、表情ごとに `Textures/<ID>_Face_<表情>.png` を書き出す(FBX の材質が参照するのは表情の無い `<ID>_Face.png` のまま)。`head_parts` は頭の部品の服の寸法への差分で、`HeadParts` メッシュに**表情の名前のシェイプキー**として入る(立体の眉・ひげはテクスチャを替えても動かないため)。寸法を変えてもトポロジが変わらないことを check が確かめる。表情ごとの顔の寄りが `<ID>_face_<表情>.png` に出る。`characters.json` の `mode_info.expressions` に名前・画像・シェイプキーが出る。Gohassha では Unity の `FaceExpression`(顔の画像を MaterialPropertyBlock で差し替え、シェイプキーを 100 にする。表情の一覧は右クリックメニュー「characters.json から表情を埋める」で埋める)で切り替えた。このスクリプトは Gohassha の `Assets/Scripts` にあり、このツールには入っていない。人物のすべての表情に効く差分(例: テクスチャの眉を消す)は表情ごとに書かず、定義ファイルでまとめて重ねる。手本: `samples/gohassha/character_defs.py` の `GANDHI_EXPRESSIONS` と `with_face_base`
- `thumbs=True` は手に親指(メッシュ `Thumb_L/R` とボーン `LeftPollex` / `RightPollex`。親は Hand)を足す(fixed のみ。既定 False)。素立ちでは拳の横に 35 度開いて添え、モーションで立てる(サムズアップ)。**親指のボーンは Humanoid の指にしない**: Humanoid の指の筋肉は可動範囲が狭く、親指を大きく立てる回転が切り詰められるため。Unity ではモーションの取り込みの Mask で Transform のカーブとして残す(未確認)。名前に Thumb を使わないのは、Avatar の自動の割り当てが指と取り違えないようにするため
- `colors` に要るのは `skin` `iris` `hair` と、服の型の ColorSlot のキー全部(足りないと check が止める)
- variants の `colors` は焼き込む**既定の色**。Unity で色を変えないときはそのまま見える

## 9. 色

- すべて **sRGB の 0〜1**(画面で見る色。カラーピッカーの値を 255 で割る)。0〜255 で書くと check が止める
- 顔テクスチャと胴の肌は、どちらも画像に同じ色を焼き込む(境目の色がずれないように)
- 肌は明るすぎると照明で白飛びする。**濃くするときは彩度ではなく明度を下げる**(彩度を上げると日焼けに見えた。3DModelCreater)
- 固定キャストで人物を見分けたいときは、服の色を大きく変える(PandoraJack: 赤・青・緑・紫)。大勢の部隊は服の色の振れ幅を小さくする(散らすと寄せ集めに見える。SOLDUSK)
