# ドット絵の定義の書き方

定義ファイル(`Tools/CraftData/sprite_defs.py`)は `SHEETS: list[Sheet]` を置くだけ。どう描くかは、`Sheet` に渡す「1コマを描く関数」の中身で決まる。
import は `from sprite_api import ...` だけ。手本は `Tools/CraftTools/samples/` の `myroguetd/`・`myplatformer/`(横向き)と `gradient/`・`magicdungeon/`・`houtidungeon/`(8方向)。

## Sheet — 書き出す1枚

```python
Sheet(
    name="enemies/Goblin_walk",        # 出力先からの相対パス(拡張子なし)。Unity はこの名前で引く
    frame_size=(48, 48),               # 1コマの大きさ(px)
    frame_count=4,
    draw=lambda row, index: ...,       # (行, コマ) → 1コマの画像(frame_size の大きさ。RGBA)
    rows=1,                            # 向きの数(横向きなら 1)
    fps=8, loop=True,                  # Unity 側の再生の目安。fps=0 は「指定なし」(1枚絵)
    group="Goblin",                    # 一覧での組(キャラの key など)。--only でも指定できる
    meta={"hitFrame": 3, "scale": 1.0},  # 一覧に足す値(当たるコマ・表示の大きさなど)。入れ子の辞書は不可
    outline=(38, 26, 44),              # 輪郭線の色。端にあるのがこの色だけなら「切れていない」とみなす
    allow_edge="",                     # 端に触れてよい理由(空なら許可しない)
    allow_empty_frames="",             # 空のコマがあってよい理由
    tile=False,                        # 並べてつながる1枚絵(背景)。端の検査をしない
    row_names=(),                      # 表示用の行の名前(8方向なら "E", "SE" …)。一覧の rowNames・確認用画像のラベルに出る
    preview_only=False,                # 確認だけに使うシート(キャラにエフェクトを重ねた絵など)。確認用の出力先の preview_only/ に書き、一覧に載せない
    pivot=None,                        # コマの中でゲームの位置(足元・当たった点)に合わせる画素(コマの左上が原点・y は下)。無ければコマの中央
)
```

- 1つのアニメ(または1つのエフェクト・1枚の背景)= 1枚のシート。コマは左から並び、行は向き
- `draw` は書き出しのときに呼ばれる。コマをまとめて描く関数(エフェクトなど)は `functools.cache` で1回だけ描いて使い回す(手本の `effect_sheet`)
- シートを組み立てる関数を作り、データ(キャラ・敵の一覧)からシートの並びを作る(手本の `character_sheet`・`enemy_sheet`)

## 色の持ち方は2通り

| 方式 | 画素に入れるもの | 影・明るい縁 | 向いている絵 | 手本 |
|---|---|---|---|---|
| RGB のパレット | `(r, g, b)` | 塗り手(`ShapePainter`)が元の色から自動で作る | 人数・種類の多いキャラ(色違いを手早く) | myroguetd |
| 色キー | 1文字のキー(`"H"`・`"S_back"`) | キーで明示する(`"c"` = 服の影、`"_back"` = 奥の手足) | 1ドットずつ決めたい小さな絵、パレットの差し替えで色違い | myplatformer |

どちらも同じ `Canvas` に描き、最後に `canvas.to_image(resolve)` で RGBA にする(`resolve` は色 → `(r, g, b, a)`)。

## Canvas — 1コマのドット

```python
canvas: Canvas[Color] = Canvas((48, 48))
canvas.put(x, y, color)                       # 1画素(キャンバスの外は捨てる)
canvas.add(part, separator=OUTLINE)           # 部品(画素 → 色)を重ねる。下の絵と接する所を separator の色にする
canvas.add(part)                              # 境目の線なし(顔のパーツ・光)
canvas.stamp(x, y, ["..HH..", ".HSSH."])      # 文字列の絵(色キー。"." は透明)
canvas.outline_silhouette(OUTLINE)            # 全体の外周に輪郭線
canvas.restyle(shift_y, silhouette, dissolve, keep=OUTLINE)  # ずらす・1色で塗る・網目状に消す(登場・退場)
canvas.disperse(progress, rise, spread, color, seed)          # 霧散: 画素がばらばらの時刻に浮いて横へ流れて消える(rise が負なら下へこぼれる)
canvas.crumble(progress, block, floor_y, fall, spread, seed)  # 崩れ: block 画素四方の塊が横へ飛び、落ちて床(描く座標の高さ)に積もってから消える
image = canvas.to_image(lambda c: (*c, 255))
```

- `disperse`・`crumble` は描き終えた絵の画素を動かす(退場の表現。種族ごとに違う消え方を作る)。`Custom(lambda cv: cv.disperse(...), math.inf)` で全部品の後にかける。進み具合 1 では消えきるので、最後のコマを空にしたくなければ 1 の手前で止める
- `painted_mask()` は塗った画素(描く座標)、`offset` は描く座標からキャンバスの座標へのずれ

- 後から置いたものが手前。奥の部品から順に重ねる
- 輪郭線は2種類: 部品の境目(`add` の separator。手前の腕が同じ色の胴に埋もれないように)と、全体の外周(`outline_silhouette`)
- 黒い線はシルエットと大きな塊の境目だけにする。細かい境目まで線にすると「線が多すぎる」(references/pitfalls.md)
- 補助: `edge_paint`(縁に影と明るい色を付けて塗る。光の向きは引数)・`merge`(部品の中の形を線なしでまとめる)・`bresenham_line`・`bayer_level`(4×4 のディザのしきい値。乱数を使わないので毎回同じ絵)

## 形のデータと塗り手(RGB のパレット)

```python
Poly(points, "hair", shade=2, shine=True)   # 多角形。shade = 影の帯の太さ(0 で影なし)、shine = 光の側の縁を明るく
Ellipse(center, (rx, ry), "skin")
Line(start, end, width, "wood")
Arc(center, radius, width, start_deg, end_deg, "slash")  # 円弧の帯(0 = 右、時計回り)
Clipped(base_shape, cut_points)             # base のうち多角形 cut の内側だけ(兜の顔の開きなど)

PAINTER = ShapePainter((48, 48), Shading())   # Shading の既定は MyRogueTD(光は右上から、影は青みに寄せる)
pixels = PAINTER.paint_shape(shape, palette, origin, angle)   # origin へ動かし angle 度回して塗る
pixels = PAINTER.paint_all(shapes, palette, origin, angle)    # まとめて(境目の線なし)
mask = PAINTER.mask(shape, origin, angle); PAINTER.paint(mask, color, shade, shine)
```

- 形の色は名前(パレットのキー)。パレットに無い名前は止まる
- 光の向き・影の濃さを変えるなら `Shading(shadow_factor=..., shine_mix=..., shadow_step=..., shine_step=...)` を作品ごとに1つ作る
- 奥の手足は `darken(color, 0.78)` で暗くして手前と見分ける(人型の型)
- 形の塗りは Pillow の ImageDraw。座標の丸め方で 1px 変わるので、細部は確認用 PNG を見て詰める

## 部位リグ(横向き)— 形のばらばらなもの

```python
RIG_STYLE = RigStyle(PAINTER, OUTLINE)
GOBLIN = RigDesign(
    parts=(                                   # 奥から順
        RigPart("backArm", (Line(...), Ellipse(...)), pivot=(20, 30)),   # 形はコマ上の座標、pivot は関節
        RigPart("body", (...), (24, 32)),
        RigPart("head", (...), (24, 27)),
        RigPart("frontArm", (...), (28, 30)),
    ),
    palette={**EFFECT_COLORS, "skin": (118, 176, 72), ...},
    fixed_parts=("backLeg", "frontLeg"),      # body_dy(呼吸・弾み)で動かさない部位
)
pose = RigPose(parts={"frontArm": PartPose(dx=1, dy=0, angle=60)}, body_dy=1, effects=(Arc(...),))
image = render_rig(GOBLIN, pose, RIG_STYLE)
```

- 角度は pivot まわり、時計回りが正(下に垂れた脚を正に回すと、足先が後ろへ行く)
- ポーズに無い部位の名前を書くと止まる(打ち間違いが「動かない部位」になるのを防ぐ)
- `RigPose` の `silhouette`(パレットの色名で全体を1色)・`dissolve`(0〜1 で網目状に消す)・`shift_y`(全体を上下)で、登場・退場を作る。`effects` は輪郭線なしで一番手前
- 1コマずつ `RigPose` を並べてアニメにする(手本の `walk`・`breathing` のように、よく使う形は関数にする)

## エフェクト — fx(RGBA で直接描く)

```python
img = fx.blank(32)
fx.disc(img, cx, cy, r, color, alpha)        # 塗った円
fx.ring(img, cx, cy, r, width, color, alpha)
fx.arc(img, cx, cy, r, start_deg, end_deg, width, color, alpha)
fx.line(img, p0, p1, width, color, alpha); fx.polygon(img, points, color, alpha); fx.rect(img, x0, y0, x1, y1, color)
fx.sparkle(img, cx, cy, r, color, alpha)     # 十字の光(芯は白)
fx.burst(img, cx, cy, inner, outer, count, width, color, alpha, offset)  # 放射する線
fx.plus(img, cx, cy, r, thick, color, outline, alpha)  # 縁取りした「+」
fx.flip_vertical(img)
for t in fx.progress(5): ...                 # 進み具合 0 → 1(最初 0・最後 1)
```

- 弾は右向きに描き、Unity で進む向きに回す(一覧の meta に `rotate` を書く)。範囲のエフェクトはコマいっぱいを範囲の直径にする
- 閃きは「白い芯 + 線」で描き、面で塗らない。暗い背景の上でも見える明るさにする(pitfalls)
- 輪郭の無いエフェクトは `outline` を書かない(端に何か描かれていれば「切れている」になる)。縁取りの色があるなら書く

## つながる背景 — tiles

床に合わせて形が変わる壁(周り8マスの床でつながる 256 通り)と、壁の外の岩盤は `magicdungeon/md_tiles.py`(番号の決め方はその docstring)。下は1枚の模様を並べる背景。

```python
canvas = tiles.WrapCanvas(256, base_color)           # 正方形。部品は上下左右にずらした位置にも描く
canvas.ellipse(...); canvas.polygon(...); canvas.rect(...); canvas.dot(x, y, color)
tiles.speckle(canvas, rng, colors, count)            # 1px の点を散らす
tiles.crack(canvas, rng, color, length)              # 折れながら伸びる 1px の線
points = tiles.scatter(256, rng, count, min_gap)     # 端をまたいだ距離で重ならないように散らす
image = tiles.subdue(canvas.image, saturation, contrast, brightness, blur_radius)  # 目立たなくする(継ぎ目は出ない)
```

- 乱数は `random.Random(固定の種)` を渡す(何度書き出しても同じ絵)
- `canvas.draw`(Pillow の ImageDraw)に直接描くと、端の描き足しをしない。端をまたがない小さな部品だけにする
- Sheet は `tile=True`・`frame_count=1`。確認用 PNG は 2×2 に並べて継ぎ目を見る

## 8方向の見下ろし — rig3d(疑似3Dの部品人形)

手本は `samples/gradient/`(基本)・`samples/magicdungeon/`(誇張と緩急のある動作)・`samples/houtidungeon/`(体形の違うキャラを何人も)。キャラを立体の部品(球・輪切りの筒・太い帯)で組み、向きごとに投影して奥から描く。
同じ定義から8方向の絵ができるので、向きごとに描き分けなくてよい。

```python
fr = Facing(direction, offset)                 # 立ち位置と向き(0 = 東 … 時計回り)。ローカル座標 x: 右手側 / y: 前 / z: 上
parts = [
    Ground(13.0, 2.2, "z"),                    # 足元の影(いつも一番先)
    Ball(fr, (0, 0, 35), 11.5, "H", "h", patches=[SpherePatch(...)], stamps=[SphereStamp(...)]),  # 球(頭・フード)に模様と目を貼る
    Frustum(fr, rings, lit("C", "c"), sway=..., hem=...),    # 輪切りの楕円を重ねた筒(胴・外套・スカート・後ろ髪)
    Ribbon([p0, p1, p2], [2.0, 1.9, 1.8], lambda z: ("h", None)),  # 点をつないだ太い線(腕・髪の房)
    tube(p0, p1, r0, r1, "W", "w"),            # 2点の太い線(剣)
    FlatSprite(anchor, origin, rows, mirror),  # 向きごとに手で描いたドット絵(顔まわり)を空間の1点に貼る
    GlassPane(points, color_fn, rim),          # 半透明の板(ガラスの翼)。下の色に重ねて透ける
    Custom(draw_fn, depth),                    # 描き方を関数で渡す(エフェクト)
    SweptTrail([(base0, tip0), (base1, tip1), ...], lambda age: "T" if age > 0.5 else "t"),  # 振った武器の跡(古い順の (根元, 先))
    Afterimage(body_parts, "Y"),               # 残像: 部品を別に描いて、その形を1色(半透明のキー)で重ねる。既定はキャラより奥
    Plate(points, "W", "w", back="b", cull_back=False, marks=[(mark_points, "Y")]),  # 不透明の平らな板(盾・獣の耳・刃・札)
    Glow(center, [7.0, 4.0], ["L", "l"], core="X", core_radius=0.9),                 # 光のにじみ(外側から半透明の円を重ね、白い芯)
]
canvas = render(parts, CanvasSpec(...).new())  # 奥行きの順に描く
```

- 色は色キー(1文字)とパレット(`{"K": "#1a1620", "z": "rgba(0,0,0,0.35)"}`)。輪郭のキーは `OUTLINE`("K")
- `CanvasSpec(width, height, offset, directions, centered, fill_to_canvas)`: コマの大きさ・キャラ座標からのずれ(キャラより大きいエフェクトで足元をそろえる)・向きの数(シートの行数)・中心に置くか(弾・火花)・キャンバス全体まで塗るか
- `direction_sheet(name, spec, frame_count, parts=lambda direction, index: [...], palette=..., meta=..., **Sheetの項目)` が、行 = 向きのシートを作る。足元(`pivot`)と各行の角度(一覧の `rowAngles`。東が 0 度・画面の時計回り)を入れる
- 描く順の微調整: 部品の `bias`(奥行きに足す)と `pin_sort_key`(ほかの部品との関係で順を固定)。大きく傾く姿勢では中心どうしの奥行き比べが外れる(references/pitfalls.md の「8方向」)。伸び縮み(stretch)・沈み(bob)を付けた動きでも外れる: スカートの中の脚のように、ほかの部品の中にある部品は `tuck(脚の部品のリスト, スカート)` で覆う部品より奥に固定する(返り値は脚のリスト。スカートは別に足す)。頭を大きくしたキャラは、肩(腕の付け根)が頭の球の中に入らない高さに下げる
- 塗りは「画素の中心が形の内側か」で決める(`fill_polygon`・`fill_ellipse`・`fill_capsule`)。**既定ではキャラの絵の範囲(64×64)で切る**(キャンバスが大きくても、はみ出した部分は塗られない。端の検査でも見つからない)。64×64 に収まらない大きなキャラは `CanvasSpec(..., fill_to_canvas=True)` にすると、組み込みの部品がキャンバス全体まで塗る。自分で塗るときは `fill_polygon(points, canvas.bounds())` のように範囲を渡す
- 投影: `project(p)`(空間の点 → 画面)・`unproject(sx, sy, z)`(画面の点 → 高さ z の水平面)・`depth(p)`(奥行き)
- 誇張(伸び縮み): `Facing(direction, offset, stretch)`。高さを stretch 倍・前後左右を 1/√stretch 倍にして体積を保つ(跳ぶと伸び、着地でつぶれる)。位置にだけかかり、球の半径や `dir()` にはかからない(頭は丸いまま)
- 軌跡 `SweptTrail`: 隣り合う (根元, 先) の間の帯を塗る。色の関数は新しさ(0〜1)を受ける。新しい側を明るくすると振りの向きが1コマで読める。まっすぐ突く動き(杖の突き)は通り道が面にならないので、先の上下に幅を持たせた2点を渡す。腕ごと振る動き(拳)は、拳と拳の間ではなく腕の中ほどから拳までを渡すと扇形になる
- 残像 `Afterimage`: 前のコマのポーズで組んだ部品を渡す。足元の影(Ground)は抜いて渡す(影まで1色の楕円になる)
- 板 `Plate`(HoutiDungeon で追加): 頂点はワールド座標。表の向き(`front`)は省略すると頂点の並びから決まる(`plane_normal`)。光に背を向けた面は全体が `shade`、裏から見える向きは `back`/`back_shade`(省略すると表の色)。`cull_back=True` なら裏からは描かない(耳の内側・盾の紋章)。`marks`(頂点の列, 色キー)は表から見えるときだけ板の中に描く模様。板を張る向きは `cross(表, 上)` で横の向きを作る
- 光 `Glow`(HoutiDungeon で追加): `radii` と `keys` は外側から。半透明の黄色は暗い床の上で濁った茶色に見えるので、黄色の光は外側を小さく薄く・内側を明るく濃くする(青・緑の光は濁りにくい)
- 頭をカメラへ振る(HoutiDungeon で追加): `TurnedFacing(fr, 首の付け根(ワールド), camera_turn_deg(fr, 40))` を頭の `Ball` に Facing の代わりに渡すと、顔と前髪ごと回る。頭の付き物(耳・角・帽子・房)は `turn_point` で同じ軸に回す。斜め後ろ・真横の向きでも顔が少し見える(手本は `magicdungeon/md_player.py` の `head_frame`)
- `Ball(..., outline_skip={"D", "d"})`(HoutiDungeon で追加): その色の上には輪郭線を引かない。同じ素材の球を重ねて形を作るとき(羊毛のもこもこ)、球どうしの境目が脳のしわのような線になるのを防ぐ
- 筒の模様(`SurfacePatch`)の高さは筒の輪と同じ単位。筒の上下の外まで伸ばすと(高さ ±99 など)、半径が外挿されて縦線が画面の端まで伸びる。輪の高さの範囲で渡す

### 誇張と緩急のある動作の組み立て

キーポーズを `smooth` でつなぐだけだと「ツールに従順すぎる」動きになる。`magicdungeon/md_body.py` は、動作を「コマ(小数) → ポーズの関数」(`Action.pose_at`)と演出の指定に分け、次を1か所(`assemble`)で足している。

- 区間ごとのイージング(`keyed`): 溜めはゆっくり・振りは1コマ・戻りは行き過ぎて
- 振りの区間だけ、前のコマから今のコマまでの武器の通り道を `SweptTrail` で描く(`Action.smear`)
- 髪・フード・マント・尾は、動作の全コマをばねに通して遅らせる(`Rig.follow_*`)
- 被弾の1コマ目の白い点滅・ステップの残像・種族ごとの消え方(`disperse`・`crumble`)

体形・世界観の違うキャラを並べるときは `houtidungeon/`(キャラ = パレット + 体の比率 `Figure` + 部品の組み立て関数)を見る。

### キャラに重ねるエフェクト

- 手・杖の先に光を重ねるなら、キャラの絵に光を描かず、置く画素(`castPoints`)と、体の奥か手前か(`castBehind`)を一覧に出して Unity で重ねる(手本は `magicdungeon/sprite_defs.py`。属性の色違いをキャラごとに描かずに済む)
- 体の奥と手前にまたがるもの(薙ぎ払いの軌跡)は `_back`・`_front` の2枚に分け、一覧の `layer` を back / front にする
- 1枚の斬撃は、キャラより奥で振る向きだけ後ろに描く(`backRows`)。地面に描くもの(術式陣・影)は `layer: ground`
- 重ねた確認: `compose_overlay(重ねるキャンバス, (キャラの1コマ, その寸法), [(エフェクトの1コマ, その寸法, 奥か), ...])` で、足元をそろえて奥 → キャラ → 手前の順に重ねる(中心に置くエフェクトは受け付けない)。キャラの向き(行)に合わせるエフェクトの行は `effect_row(キャラの行, キャラの向きの数, エフェクトの向きの数)`。これを draw にした確認だけのシート(`preview_only=True`)を定義に足すと、確認用の出力先に書かれる(手本の `overlay_sheet`)
- 色違い(属性)はパレットを差し替えるだけで作る(手本の `element_palette`)

## 動きの時間 — motion(ポーズを進み具合の関数で書く)

```python
timing = Timing({"phases": {"startup": 8, "active": 4, "recovery": 12}})   # animations.json の1項目
t = timing.progress(frame)                  # 全体の進み具合(ループは 0〜1 未満、ループしない動作は最後のコマで 1)
phase, k = timing.phase(frame)              # 区切りの名前と、その中の進み具合
pose = blend_keys([(0.0, REST), (0.4, WIND), (1.0, SWING)], t, mix)    # キーポーズの間をなめらかにつなぐ
mixed = mix_fields(a, b, k, resolve, frozenset({"sword"}))           # ポーズ(dataclass)の中間。向きの項目は長さ1に戻す
```

- 区切りはゲームの数値(発生・持続・硬直のコマ数)と1対1にし、一覧の `phaseNames`・`phaseFrames` に書く。数値を変えたら書き出し直すだけで絵が追従する
- `blend_keys` は割合 1 でも終わりのキーと同じ絵にならない(混ぜ直すので誤差が残る)。別の絵へつなぐコマは終わりのキーポーズをそのまま使う
- 補助: `smooth`(動き出しと止まり際をゆっくり)・`lerp`・`lerp_vec`・`wave`(ループ1周で1往復)・`breath`(呼吸で沈む 0/1)・`is_blink`(待機の終わり近くの1コマ)
- 誇張のイージング: `ease_in`(加速。落下・振り下ろしの前半)・`ease_out`(素早く出て止まり際でゆるむ。打撃)・`ease_out_back`(行き過ぎて戻る)・`anticipate`(いったん逆へ引いてから向かう)。どの区間も `smooth` でつなぐと、溜めも振りも同じ速さの変化になって機械的に見える。溜めはゆっくり・振りは 1 コマで・戻りは行き過ぎて、と区間ごとに選ぶ
- 揺れもの: `spring_track(targets, stiffness, damping, loop)`・`spring_track_vec`。動作の全コマの「体の点」を渡すと、ばねで遅れて追う位置の列が返る(ループは数周回して継ぎ目をそろえる)。「追う位置 − 体の点」を髪・フード・マント・尾の先のずれに足す。1コマずつ計算しては遅れが作れない。速い動きで伸びすぎるので、ずれの長さに上限を付ける
- 決まった揺らぎ: `noise(a, b, seed)`(整数の組 → -1〜1)・`hash01`(→ 0〜1)。乱数を使わないので、何度書き出しても同じ絵になる(骨のカタカタ・小刻みな震え)

## 色キーの補助

- `key_resolver(palette)`: 色キー → RGBA(CSS の色を読み、重ね塗りした「下|上」を合成する)。`canvas.to_image(key_resolver(PALETTE))`
- `canvas.blend(mask, lambda x, y: key)`: 半透明の色キーを重ね塗りする(下の色が透ける)
- `canvas.outline(mask, color, onto=..., skip=...)`・`canvas.paint(mask, fill, shade, light)`(光は左上から)・`canvas.part(...)`(8方向のキャンバス: 輪郭を描いてから塗る)
- `load_rows(path)`・`parse_rows(text)`: 文字列で描いた絵(`#` で始まる行はコメント)。`dither(x, y, ratio)`: 2色を規則的に混ぜる

## 色の補助

`mix(a, b, rate)`(a から b へ寄せる)・`scale(color, rate)`(明るさを倍に)・`with_alpha(color, alpha)`・`css_to_rgba(css)`・`WHITE`。

## 候補の見比べ — LINEUP(HoutiDungeon で追加)

定義に `LINEUP` を置くと、全部を書き出したときに確認用の出力先へ `lineup.html`(候補をカードで並べて同時に再生する。CSS だけ)と `lineup/NN.png`(節ごとに全員の8方向を並べた静止画。Claude が Read で見比べる用)を書く。

```python
LINEUP = Lineup(
    title="キャラ候補(待機)", lead="ページの冒頭の説明",
    sections=(
        LineupSection("近接", (LineupItem("Candidates/A1/idle", "A1 剣士", "ひとこと", tags=("王道",)), ...)),
        LineupSection("パーティで並べると: 王道", items, together_row=1),  # together_row: 全員を同じ向き(行)で横に並べて見せる
    ),
)
```

- カードは8方向を方位に並べて同時に再生し、別に1体が向きを順に回る(ターンテーブル)。背景は床・市松・明るいの3つから切り替える
- `LineupItem` のシート名が定義に無いと build.py が止まる(打ち間違いで空のカードになるのを防ぐ)
- `--only` のときは書かない(一部だけのページで古いページを上書きしないため)

## 一覧(sprites.json)

全部を書き出したときだけ、出力先に作る。

```json
{"_note": "...", "sheets": [
  {"name": "enemies/Goblin_walk", "file": "enemies/Goblin_walk.png", "group": "Goblin",
   "frameWidth": 48, "frameHeight": 48, "frames": 4, "rows": 1, "rowNames": [], "pivot": [24, 24],
   "fps": 8, "loop": true, "hitFrame": -1, "scale": 1.0}
]}
```

`pivot` はコマの左上が原点・y は下が正の画素。Unity の Sprite の pivot(左下が原点・割合)にするときは `(x / frameWidth, 1 - y / frameHeight)`。
8方向のシートには `rowAngles`(各行の向きの角度)も付く。行の向きは `rowNames`(表示用の名前)ではなく `rowAngles` で決める。

`meta` の値は各要素の同じ階層に足される(骨組みのキーと同じ名前は止まる)。Unity の JsonUtility で読むため、辞書は使わない。
当たるコマが無いことを `-1` で表すなど、型を固定する(JsonUtility は欠けた値を既定値にする)。
