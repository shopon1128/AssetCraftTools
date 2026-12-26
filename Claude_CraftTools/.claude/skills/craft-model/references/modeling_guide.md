# モデルの書き方

**このファイルが書き方の正。** 実装は `Tools/CraftTools/mesh/`(形・検証)と `Tools/CraftTools/model/`(定義・書き出し)。
手本は `Tools/CraftTools/samples/soldusk/model_defs.py`(拳銃・小銃・剣)、`samples/pandorajack/model_defs.py`(箱+蓋・テーブル・椅子・部屋)、`samples/airfun/`(飛行機・島・遺跡・雲。丸い形と景色)。

## 目次
1. 定義ファイルの骨組み
2. 座標と原点の約束
3. 部品の作り方(MeshData)
4. ロフト(断面を並べた筒)・溶け合う丸い形
5. 取り付け位置と規則・組んだ姿
6. 大きさとデフォルメ
7. 見た目の勘所

---

## 1. 定義ファイルの骨組み

モデル = **型(組み立て関数 + 寸法の既定値 + 規則)+ 差分の数値**。同じ型のモデルは `MODELS` に1行足すだけで増やせる。
材質の表と大きさの基準は、**プロジェクト共通の `Tools/CraftData/project_defs.py`** に書く(キャラクターなどと同じ値を共有するため)。

```python
# Tools/CraftData/project_defs.py(プロジェクト共通)
from craft_api import Material

REFERENCE_HEIGHT = 1.6                   # キャラクターの身長(プレビューで横に棒を立てる)
MATERIALS = {                            # 色は sRGB の 0〜1。この順が FBX の材質スロットの順になる
    "Iron": Material((0.62, 0.64, 0.66), metallic=0.9, smoothness=0.55),
    "Wood": Material((0.40, 0.23, 0.12), metallic=0.0, smoothness=0.35),
}
```

```python
# Tools/CraftData/model_defs.py(材質の表はここに書かない。ツールが同じフォルダの project_defs.py を読む)
from model_api import Archetype, MeshData, ModelDef, OriginInside, SizeRange, straight_box, straight_cylinder

def build_hammer(mesh: MeshData, p: dict) -> None:
    """金槌。原点 = 握る位置の中心。柄は Z、頭は Y に伸びる."""
    half = p["handle_length"] * 0.5
    mesh.add_loft(straight_cylinder("grip", "z", (0, 0, -half), (0, 0, half * 2.2), p["handle_radius"], p["handle_material"]))
    z = half * 2.2
    mesh.add_loft(straight_box("head", "y", (0, -p["head_length"] * 0.5, z), (0, p["head_length"] * 0.5, z),
                               (p["head_size"], 0.0, p["head_size"]), "Iron", chamfer=0.005))

ARCHETYPES = {
    "hammer": Archetype(
        build=build_hammer, label="金槌",
        rules=(OriginInside("grip"), SizeRange("z", 0.25, 0.60)),
        defaults={"handle_length": 0.16, "handle_radius": 0.018, "head_length": 0.14, "head_size": 0.05,
                  "handle_material": "Wood"},
    ),
}

MODELS = {
    "Tool_Hammer01": ModelDef("hammer", label="金槌"),
    "Tool_Hammer02": ModelDef("hammer", label="大金槌", params={"head_length": 0.20, "head_size": 0.07}),
}
```

- `params` に `defaults` に無いキーを書くと止まる(打ち間違いで「変えたのに変わらない」を防ぐ)。値の型(数値/文字列)も既定値と合わせる
- 名前が `*_material` の寸法は `MATERIALS` のキーでなければ止まる
- モデル名(`MODELS` のキー)は英字で始まる英数字と `_`。FBX のファイル名・Unity のオブジェクト名になる
- **部品の位置を自由に並べるデータにしない。** 位置関係は組み立て関数が決める。そうしないと「握りが原点にある」「銃口が一番前にある」を保証できない
- 型を足すときに、銃の握り・引き金のような共通部品があれば、定義ファイルの中で関数に括り出して型どうしで使い回す(SOLDUSK の `_add_grip`)

## 2. 座標と原点の約束

- Blender の座標: **Z が上 / -Y が正面 / 単位メートル / 右手系**。FBX に書き出すとき Unity(Y が上・+Z が正面)へ変換し、軸と単位を焼き込む(Unity では回転 0・スケール 1 で入る)
- **原点 = Unity で親に付ける位置。** 武器なら主の手で握る位置の中心、家具なら床に接する底の中心、椅子なら座った人の足元
- 武器は**握りの軸を Z** にそろえる。拳銃は銃口が -Y、剣は切っ先が +Z を向く。型が違っても手への付け方(回転)を共通にできる
- 左右: キャラクターは -Y を向くので、**キャラクターの左は +X**
- 片方の軸だけ反転する鏡像は使わない(面の裏表が反転する)。左右対称の部品は座標の符号を変えて作り直す

## 3. 部品の作り方(MeshData)

組み立て関数は `mesh`(MeshData)に部品を足す。部品は**名前付き**で、どれも閉じた立体(板以外)。部品どうしは溶接せず**重ねて置く**(閉じていれば、穴と裏返りを部品ごとに検査できる)。

| メソッド | 作るもの |
|---|---|
| `mesh.box(name, low, high, material)` | 軸に沿った直方体 |
| `mesh.frustum(name, (x0,y0,x1,y1), z0, (x0,y0,x1,y1), z1, material)` | 四角錐台(屋根など) |
| `mesh.prism(name, (cx,cy), z0, z1, radii_bottom, radii_top, material)` | Z 方向の角柱・円柱・円錐台。`round_radii(r, 24)` で円、半径を交互に変えると溝付きの柱 |
| `mesh.hollow_box(name, low, high, wall, floor, outer_mat, inner_mat)` | 上が開いた箱(中も見える) |
| `mesh.sweep(name, path, width, height, material, floor=None)` | 四角い断面を折れ線に沿って押し出した棒(反った脚・取っ手・紐)。`quad_bezier(p0, p1, p2, steps)` で曲線の点列を作る |
| `mesh.quad(name, corners, material)` | 1枚の板(閉じていない。床・壁) |
| `mesh.add_loft(Loft(...))` | 断面を並べた筒(4章) |
| `mesh.add_part(name, verts, faces, material, closed)` | 頂点と面を直接渡す(面は外から見て反時計回り) |
| `mesh.children.append(MeshData("Lid", location=...))` | 子のメッシュ(Unity で別に動かす部品。蓋・扉・車輪) |

- 子の `location` は親からの位置。**子の原点は回転の中心に置く**(蓋なら蝶番。Unity で X 軸まわりに回すだけで開く)
- 面の滑らかさ: `prism`・`add_loft` は側面を滑らかにし、40度より急な角は自動で立つ(`mesh/data.py` の `SMOOTH_ANGLE`)。モデルごとに変えるときは `mesh.smooth_angle`(ラジアン)。`math.pi` で角を立てない(シェーダーで面を押し出す雲など、角が割れると困る物)
- **当たり判定の子**: `MeshData("Col1", collision=True)` に粗い凸の形を入れて `mesh.children` に足す(名前は `Col1`, `Col2`, … と続ける。違う名前は検査で止まる)。プレビューには描かれない。Unity 側は `Tools/CraftTools/unity/Editor/GeneratedModelImporter.cs` が、名前で見分けて Renderer を外し、convex の MeshCollider を付ける。くぐり抜けられる形は、1つの凸にすると穴がふさがるので、部品ごとに分ける(手本: `samples/airfun/airfun_ruins.py`。足す関数は `airfun_land.py` の `add_collision`)
- UV: 何も指定しなければ、面の向きに近い軸の平面へ 1m = 1 で自動投影する(後からテクスチャを繰り返し貼れる)。
  貼り方を決めたい面は `mesh.add_part(..., uvs=[((u,v), (u,v), ...), ...])` で面ごと・角ごとに渡す(渡した面だけがその値になる)

## 4. ロフト(断面を並べた筒)

箱も円柱も弾倉も刃も、**断面の形 × 断面を並べる位置**で表せる(SOLDUSK の武器はすべてこれ)。

```python
Loft(name, axis, profile, sections, material, apex_start=None, apex_end=None)
Section(center, size)        # size は世界軸での全幅 (X, Y, Z)。軸方向の成分は使わない
```

| 断面 | 用途 |
|---|---|
| `profile_rect(chamfer_ratio(0.008, 幅, 高さ))` | 角を落とした四角(面取りはメートルで指定し割合に直す。細い部品ほど面取りが目立つのを防ぐ) |
| `profile_round(12)` | 円(12角形なら隣の面と30度で滑らかに見える。柄など握る所は8角形でもよい) |
| `profile_blade(flat=0.55)` | 刃(両端が刃先) |
| `profile_plate(厚み ÷ 幅)` | 縁の丸い板(両端が半円)。楕円は縁が尖って見えるので、厚くて丸い板にはこちら |

- **断面は軸の正の向きの順に並べる**(逆だと裏返る。build_loft が止める)
- 断面をずらすと傾いた柱(握り)、少しずつずらすと曲がった柱(弾倉)
- `apex_end=(x, y, z)` で端を1点に窄める(切っ先・円錐)
- まっすぐな物は `straight_box(name, axis, start, end, size, material, chamfer)` / `straight_cylinder(name, axis, start, end, radius, material)`
- 楕円体(風防・ふくらみ)は `ellipsoid(name, axis, center, size, material, segments, steps)`。両端の極は axis の向きに来る
- **丸い翼・ひれ**は `Blade(axis, sign, root, span, root_chord, tip_chord, root_thick, tip_thick, sweep, rise)` に寸法を入れ、`for loft in blade_lofts("wing", blade, [(0.78, "White"), (1.0, "Yellow")]): mesh.add_loft(loft)` で足す(数字は色が終わる位置の割合)。前後(弦)はいつも Y、axis は `x`(主翼)か `z`(垂直尾翼)。翼に付ける物の位置は `blade.center(距離)`・`chord(距離)`・`thickness(距離)` で取る。巻く帯は `blade_band`(手本: `samples/airfun/model_defs.py` の `_add_wing`)
- 中が空いた輪(噴射口・取り入れ口の縁)は `mesh.add_part(名前, *torus(中心, 半径, 輪の太さ, 軸方向の太さ, "y", 分割, 断面の分割), 材質, closed=True, smooth=True)`。奥に暗い面か光る面を置くと穴に見える
- **丸い面に沿う板**(装甲・当て板)は `mesh.add_part(名前, *surface_plate(曲面, 中心の (u, v), rounded_outline(幅, 長さ, 角の半径), 1m あたりの (u, v), 厚み, 沈める深さ), 材質, closed=True, smooth=True)`。曲面は「(u, v) → (表面の点, 外向きの法線)」を返す関数で渡す(手本: `samples/airfun/model_defs.py` の `_add_plate`。胴を角度と前後の位置で表している)。箱や `profile_plate` の板は一方向にしか曲がらず、丸い胴では端が浮く
- **角を落とした石のブロック**は `brick((幅, 奥行き, 高さ), 角を落とす幅)`。`placed(立体, 位置, yaw, tilt, size)` で向きと大きさを変えて並べ、`mapped(立体, 動かす関数)` で輪やアーチに沿わせて曲げる(曲げるときは `segments` を増やす)。どれも `mesh.add_part(名前, *brick(…), 材質, closed=True)` で足す(手本: `samples/airfun/airfun_ruins.py`)
- 部品どうしは少し重ねる(SOLDUSK は 4mm)。突き合わせただけだと境目に隙間が見えることがある

### 溶け合う丸い形(島・岩・木の葉・雲)

楕円体を重ねて置くと、境目に線が出て「玉の寄せ集め」に見える。1つの塊に見せたい物は、形を式で書いて溶かし、最後に面を張る(`mesh/sdf.py`)。

```python
body = melt([ball((0, 0, 0), 4.0), egg((5, 0, 1), (3, 3, 2)), pill((0, 0, 0), (0, 0, -8), 2.0, 0.5)], 1.5)  # 1.5m の幅で溶かす
body = carve(body, [ball((2, -4, 0), 1.5)], 0.3)      # 削る(0.3m は縁の丸み)
body = bumpy(body, 0.3, 4.0, seed=1)                  # 高低差 0.3m・大きさ 4m のでこぼこ
mesh.add_part("body", *skin(body, (-6, -6, -10), (10, 6, 6), cell=0.8), "Rock", closed=True, smooth=True)
```

- 形は `ball`・`egg`(楕円体)・`pill`(先細りにもできる丸い棒)・`drum`(縁の丸い円柱)。曲げる・ひねるは `warped`
- `skin` の2つの点は、形をすっぽり囲む箱の角。はみ出すと止まる。`cell` は面の大きさで、半分にすると面の数は約4倍
- 手本: `samples/airfun/airfun_land.py`(島の草・崖・木)、`airfun_scenery.py`(雲)

## 5. 取り付け位置と規則

**取り付け位置**(銃口・左手・箱を置く場所など)は `mesh.points["Muzzle"] = (x, y, z)`。FBX では空のオブジェクトになり、Unity では空の GameObject として出てくる。型の `points` に書いた名前を、組み立て関数は**全部、過不足なく**入れる。

| 規則 | 種類 | 見ること |
|---|---|---|
| `AtFront("-y")` | 取り付け位置 | モデルの -Y の端にあるか(銃口) |
| `InsidePart("handguard")` | 取り付け位置 | その部品の外接箱の中にあるか(左手)。`axes="xz"` で調べる軸を絞れる(2つの輪で抱える物の中心のように、部品の間が正しい向きを外す) |
| `OriginInside("grip")` | モデル | 原点がその部品の中にあるか(握り。外れると手から浮く) |
| `SizeRange("y", 0.5, 0.8)` | モデル | その軸の全長が範囲内か(実寸の数字を入れてしまったときに止める) |
| `MaxFaces(600)` | モデル | 面数の上限(子を含む)。たくさん並ぶ物ほど小さくする |

規則が要らない取り付け位置は `points={"SpawnPoint": None}`。形そのもの(穴・面の向き・面積0・材質)は全モデル共通で必ず検査される。

**組んだ姿**は `ASSEMBLIES = {"Set_Standard": AssemblyDef("Plane_Body01", parts={"Engine": "Plane_EngineStandard"})}`(取り付け位置の名前 → モデル)。Unity と同じく、取り付け位置にパーツの原点を重ねて描く。

**1つのモデルにだけある取り付け位置**(補助エンジンの付いた機体の、補助の噴射口など)は、型ではなくモデルに書く: `ModelDef("型", label=..., points=("ExhaustL", "ExhaustR"))`。型の `points` に足すと、その部品の無いモデルが止まる。

## 6. 大きさとデフォルメ

- **キャラクターの絵柄に大きさをそろえる。** デフォルメ体型に実寸の物を持たせると「丸い手に細い棒」になる(SOLDUSK: 長物は実寸の約 0.7 倍、小物は約 1.3 倍、太さは約 1.7 倍)
- 家具もキャラクターに合わせる(PandoraJack: 3.65頭身なので、テーブルは座ったときの肘の高さ 0.60m、座面は足が床に着く 0.172m、天板は4人の腕が混み合わない 1.8m)
- **大きさの判断は真横から人と並べて行う。** 斜めだと長物は遠近で縮んで見える。project_defs.py の `REFERENCE_HEIGHT` を入れると `<名前>_scale.png` に棒と並べた真横の図が出る(原点が床の高さに来るので、武器は足元に描かれる。長さの比較に使う)
- 実寸から決めたら、その倍率を定義ファイル冒頭の「見た目の方針」に書いておく(全モデルで足並みをそろえるため)

## 7. 見た目の勘所

- **ローポリの箱は角を落とす。** 面取りが無いと「工業製品の部品」ではなく「積み木」に見える。逆に面取りまで滑らかにすると石鹸のように見える(角は立てる)
- 細い部品(用心鉄・紐)の太さは、太い部品の寸法に比例させる。固定値だと全体を太らせたときに針金のように残る
- 色は単色で塗り分け、材質のスロットは全モデルで共有する(ドローコールをまとめる)。同じ名前の材質は Unity で1つにまとまるので、名前が同じなら値も同じにする
- 光らせたい面は `Material(..., emission=1.5)`(color の色で光る)。URP の Lit に発光として入ることを Unity 6000.3 で確かめた
- 床の市松模様のような模様は、テクスチャではなく面ごとに材質を交互に割り当てても作れる
- 同じ位置に2枚の面を置くと描画を奪い合って縞が出る(Zファイティング)。重ねる板は少し浮かせる(PandoraJack の壁の帯は 5mm)
