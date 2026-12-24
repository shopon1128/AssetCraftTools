"""実例: PandoraJack(ダークなギリシャ神話風のカードゲーム)の小物 — パンドラの箱・テーブル・椅子・部屋.

出典: PandoraJack の Tools/AssetGen/model_spec.py・model_mesh.py(2026-10-07 移植)。
「1つきりの物(家具・部屋)」を型として書く手本。型は1つでも、寸法を defaults に出しておけば
MODELS に差分を書くだけで大きさ違いを作れる。組み立て関数の中身は元のまま
(頂点・面・材質・滑らかさ・子・取り付け位置が元と一致することを確かめてある)。

見どころ:
- **蓋は子のメッシュにし、原点を蝶番に置く**(build_pandora_box)。Unity で X 軸まわりに回すだけで開く
- **取り付け位置で物どうしの関係を運ぶ**: テーブルの BoxPoint(箱を置く)・Seat0〜3(手札)・ChairPoint0〜3(椅子)
- **寸法はキャラクターに合わせる**: デフォルメ体型(3.65頭身・脚が短い)なので、人間用の寸法では合わない。
  テーブルは座ったときの肘の高さ(0.60m)、座面は足が床に着く高さ(0.172m)、天板は4人の腕が混み合わない 1.8m
- **床の市松模様はテクスチャを使わず**、面ごとに材質を交互に割り当てる
- 椅子の反った脚・背板は sweep(断面を折れ線に沿って押し出す)。断面の横向きを前の断面から引き継ぎ、ねじれを防ぐ

材質の表と大きさの基準(キャラクターの全高)は project_defs.py にある。

書き出し(動作確認):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- \
        --defs Tools/CraftTools/samples/pandorajack/model_defs.py --out <一時フォルダ> --preview <一時フォルダ>
"""

from __future__ import annotations

from model_api import Archetype, MeshData, ModelDef, fluted_radii, quad_bezier, round_radii

import pandorajack_furniture as furniture

# 材質の表と大きさの基準は、同じフォルダの project_defs.py にある(ツールがそちらを読む。キャラクターのサンダルの Leather も同じ表)

# 円柱を何角形で作るか。柱は溝(フルーティング)を刻むので、溝の数の 2 倍の角になる
COLUMN_FLUTES: int = 16
COLUMN_FLUTE_DEPTH: float = 0.08  # 溝の深さ(半径に対する割合)
ROUND_SEGMENTS: int = 24  # 溝の無い円柱(取っ手・柱頭の皿など)

# 反った部品(脚・背もたれ)を何分割で作るか
CURVE_STEPS: int = 6

# 席の並び。上から見て反時計回り(手番の順に使える)。0 番が正面(-Y)
TABLE_SEATS: list[tuple[float, float]] = [(0.0, -1.0), (1.0, 0.0), (0.0, 1.0), (-1.0, 0.0)]


# ----------------------------------------------------------------------
# 共通の部品
# ----------------------------------------------------------------------


def add_column(mesh: MeshData, prefix: str, center: tuple[float, float], z0: float, z1: float, radius: float,
               plinth: float, plinth_h: float, capital: float, capital_h: float, echinus_r: float, echinus_h: float,
               shaft_material: str, trim_material: str) -> None:
    """ドーリア式の柱(台座・溝付きの柱身・皿・四角い板)を z0〜z1 に立てる."""
    cx, cy = center
    half_p = plinth * 0.5
    half_c = capital * 0.5
    shaft_z0 = z0 + plinth_h
    capital_z0 = z1 - capital_h
    echinus_z0 = capital_z0 - echinus_h

    mesh.box(f"{prefix}Plinth", (cx - half_p, cy - half_p, z0), (cx + half_p, cy + half_p, shaft_z0), trim_material)
    mesh.prism(f"{prefix}Shaft", center, shaft_z0, echinus_z0,
               fluted_radii(radius, COLUMN_FLUTES, COLUMN_FLUTE_DEPTH),
               fluted_radii(radius, COLUMN_FLUTES, COLUMN_FLUTE_DEPTH), shaft_material)
    mesh.prism(f"{prefix}Echinus", center, echinus_z0, capital_z0,
               round_radii(radius, ROUND_SEGMENTS), round_radii(echinus_r, ROUND_SEGMENTS), trim_material)
    mesh.box(f"{prefix}Abacus", (cx - half_c, cy - half_c, capital_z0), (cx + half_c, cy + half_c, z1), trim_material)


# ----------------------------------------------------------------------
# パンドラの箱
# ----------------------------------------------------------------------


def build_pandora_box(box: MeshData, b: dict) -> None:
    """箱。原点 = 底の中心。テーブルの BoxPoint に置く。蓋は子のメッシュ(Lid)."""
    hw, hd = b["width"] * 0.5, b["depth"] * 0.5
    z_body0 = b["plinth_height"]
    z_body1 = z_body0 + b["height"]
    protrude = b["band_protrude"]

    pm = b["plinth_margin"]
    box.box("Plinth", (-hw - pm, -hd - pm, 0.0), (hw + pm, hd + pm, z_body0), "Gold")
    box.hollow_box("Body", (-hw, -hd, z_body0), (hw, hd, z_body1), b["wall"], b["floor"], "BoxWood", "BoxInner")

    # 四隅の縦の帯
    band = b["corner_band"]
    for index, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        x_out, y_out = sx * (hw + protrude), sy * (hd + protrude)
        x_in, y_in = sx * (hw - band + protrude), sy * (hd - band + protrude)
        box.box(f"CornerBand{index}", (min(x_out, x_in), min(y_out, y_in), z_body0),
                (max(x_out, x_in), max(y_out, y_in), z_body1), "Gold")

    # 上部の横帯。中が空洞なので、1つの箱ではなく4枚の板で囲む(箱にすると口を塞ぐ)
    zb0 = z_body0 + b["top_band_z"]
    zb1 = zb0 + b["top_band_height"]
    t = protrude
    box.box("TopBandFront", (-hw - t, -hd - t, zb0), (hw + t, -hd, zb1), "Gold")
    box.box("TopBandBack", (-hw - t, hd, zb0), (hw + t, hd + t, zb1), "Gold")
    box.box("TopBandLeft", (-hw - t, -hd, zb0), (-hw, hd, zb1), "Gold")
    box.box("TopBandRight", (hw, -hd, zb0), (hw + t, hd, zb1), "Gold")

    # 正面(-Y)の錠前と鍵穴
    lw = b["lock_width"] * 0.5
    box.box("Lock", (-lw, -hd - t * 2, z_body1 - b["lock_height"]), (lw, -hd, z_body1), "Gold")
    kw = b["keyhole_width"] * 0.5
    kz = z_body1 - b["lock_height"] * 0.5
    box.box("Keyhole", (-kw, -hd - t * 2.5, kz - b["keyhole_height"] * 0.5),
            (kw, -hd - t * 2, kz + b["keyhole_height"] * 0.5), "BoxKeyhole")

    box.points["SpawnPoint"] = (0.0, 0.0, z_body0 + b["floor"] + b["spawn_height"])
    box.children.append(_build_lid(b, hw, hd, z_body1))


def _build_lid(b: dict, hw: float, hd: float, hinge_z: float) -> MeshData:
    """蓋。**原点を蝶番(本体の後ろの上端)に置く。** Unity で X 軸まわりに回すだけで開く.

    蝶番の高さは本体側で決めたものを受け取る(ここで計算し直すと、本体の段を変えたときに蓋だけが浮く)。
    """
    lid = MeshData("Lid", location=(0.0, hd, hinge_z))

    o = b["lid_overhang"]
    x0, x1 = -hw - o, hw + o
    y0, y1 = -2.0 * hd - o, o  # 蝶番(y=0)から前へ伸びる
    slab = b["lid_slab"]
    lid.box("Slab", (x0, y0, 0.0), (x1, y1, slab), "BoxWood")

    t = b["band_protrude"]
    band_z0 = (slab - b["lid_band_height"]) * 0.5
    lid.box("Band", (x0 - t, y0 - t, band_z0), (x1 + t, y1 + t, band_z0 + b["lid_band_height"]), "Gold")

    inset = b["lid_roof_inset"]
    roof_top = slab + b["lid_roof"]
    lid.frustum("Roof", (x0, y0, x1, y1), slab, (x0 + inset * 2, y0 + inset, x1 - inset * 2, y1 - inset), roof_top, "BoxWood")

    cy = (y0 + y1) * 0.5
    r = b["knob_radius"]
    lid.prism("KnobStem", (0.0, cy), roof_top, roof_top + b["knob_height"] * 0.6,
              round_radii(r * 0.55, ROUND_SEGMENTS), round_radii(r * 0.55, ROUND_SEGMENTS), "Gold")
    lid.prism("KnobHead", (0.0, cy), roof_top + b["knob_height"] * 0.6, roof_top + b["knob_height"],
              round_radii(r, ROUND_SEGMENTS), round_radii(r * 0.5, ROUND_SEGMENTS), "Gold")
    return lid


# ----------------------------------------------------------------------
# テーブル(正方形・中央に柱が1本)
# ----------------------------------------------------------------------


def chair_distance(t: dict) -> float:
    """テーブルの中心から椅子(座ったキャラクターの足元)までの距離."""
    return t["size"] * 0.5 + t["chair_from_edge"]


def card_distance(t: dict) -> float:
    """テーブルの中心から各席の手札までの距離."""
    return t["size"] * 0.5 - t["card_from_edge"]


def build_table(table: MeshData, t: dict) -> None:
    """テーブル。原点 = 台座の底の中心。卓面の高さは height."""
    half = t["size"] * 0.5
    top = t["height"]
    bottom = top - t["slab"]
    inner = half - t["rim"]
    felt = top - t["felt_recess"]

    # 天板: 縁の4辺(大理石)と、一段低いラシャ面
    table.box("RimFront", (-half, -half, bottom), (half, -inner, top), "Marble")
    table.box("RimBack", (-half, inner, bottom), (half, half, top), "Marble")
    table.box("RimLeft", (-half, -inner, bottom), (-inner, inner, top), "Marble")
    table.box("RimRight", (inner, -inner, bottom), (half, inner, top), "Marble")
    table.box("Felt", (-inner, -inner, bottom), (inner, inner, felt), "TableFelt")

    # 縁の内側の金の線
    w = t["trim_width"]
    z1 = top + t["trim_raise"]
    table.box("TrimFront", (-inner - w, -inner - w, bottom), (inner + w, -inner, z1), "Gold")
    table.box("TrimBack", (-inner - w, inner, bottom), (inner + w, inner + w, z1), "Gold")
    table.box("TrimLeft", (-inner - w, -inner, bottom), (-inner, inner, z1), "Gold")
    table.box("TrimRight", (inner, -inner, bottom), (inner + w, inner, z1), "Gold")

    # 台座: 二段の基壇の上に柱を1本立てる
    p = t["plinth_size"] * 0.5
    s = t["step_size"] * 0.5
    z_plinth = t["plinth_height"]
    z_step = z_plinth + t["step_height"]
    table.box("Plinth", (-p, -p, 0.0), (p, p, z_plinth), "Marble")
    table.box("Step", (-s, -s, z_plinth), (s, s, z_step), "Marble")
    add_column(table, "Column", (0.0, 0.0), z_step, bottom, t["column_radius"],
               t["base_ring_radius"] * 2.0, t["base_ring_height"],
               t["abacus_size"], t["abacus_height"], t["echinus_radius"], t["echinus_height"],
               "Marble", "Gold")

    table.points["BoxPoint"] = (0.0, 0.0, felt)
    for index, (sx, sy) in enumerate(TABLE_SEATS):
        card, chair = card_distance(t), chair_distance(t)
        # 中央に置く箱(pandora_box の既定の寸法)に手札が重ならないか。
        # 注意: MODELS の差分で箱を大きくしても、この検査は既定の寸法のまま(箱とテーブルを別の大きさで作るなら、ここも直す)
        if card <= max(BOX_DEFAULTS["width"], BOX_DEFAULTS["depth"]) * 0.5:
            raise ValueError(f"手札の位置(中心から {card:.2f}m)が箱に重なる。card_from_edge を見直す")
        table.points[f"Seat{index}"] = (sx * card, sy * card, felt)
        # 椅子は床に置く。向きは「椅子の正面(-Y)がテーブルの中心を向く」ように Unity 側で回す
        table.points[f"ChairPoint{index}"] = (sx * chair, sy * chair, 0.0)


# ----------------------------------------------------------------------
# 椅子(クリスモス椅子: 古代ギリシャの、脚と背もたれが反った椅子)
# ----------------------------------------------------------------------


def build_chair(chair: MeshData, c: dict) -> None:
    """クリスモス椅子。**原点 = 座ったキャラクターの足元。** 正面は -Y で、座面は +Y 側にある.

    Unity では椅子の子にキャラクターを置くだけで座る位置が合う。
    """
    steps = CURVE_STEPS
    half_w = c["seat_width"] * 0.5
    front, back = c["seat_front"], c["seat_back"]
    seat_top = c["seat_top"]
    frame_top = seat_top - c["cushion"]
    frame_bottom = frame_top - c["frame_height"]
    leg = c["leg"]
    splay = c["leg_splay"]
    leg_x = half_w - c["leg_inset"]

    chair.box("SeatFrame", (-half_w, front, frame_bottom), (half_w, back, frame_top), "ChairWood")
    inset = c["cushion_inset"]
    chair.box("Cushion", (-half_w + inset, front + inset, frame_top), (half_w - inset, back - inset, seat_top), "TableFelt")

    # 前脚: 床で前へ反り出し、座枠の前の角へ戻る(サーベル脚)
    front_y = front + c["leg_inset"]
    back_y = back - c["leg_inset"]
    for side, sign in (("L", 1.0), ("R", -1.0)):
        x = sign * leg_x
        chair.sweep(f"FrontLeg{side}", quad_bezier(
            (x, front_y - splay, 0.0), (x, front_y, frame_bottom * 0.35),
            (x, front_y, frame_bottom), steps), leg, leg, "ChairWood", floor=0.0)

        # 後脚と背もたれの柱: 床で後ろへ反り出し、座枠の後ろの角を通って、後ろへ倒れながら上がる
        lower = quad_bezier((x, back_y + splay, 0.0), (x, back_y, frame_bottom * 0.35), (x, back_y, frame_bottom), steps)
        upper = quad_bezier((x, back_y, frame_bottom), (x, back_y, (frame_bottom + c["back_top"]) * 0.5),
                            (x, back_y + c["back_lean"], c["back_top"]), steps)
        chair.sweep(f"BackPost{side}", lower + upper[1:], leg, leg, "ChairWood", floor=0.0)

        # 柱の頭の金の飾り
        top = (x, back_y + c["back_lean"], c["back_top"])
        chair.prism(f"Finial{side}", (top[0], top[1]), top[2], top[2] + c["finial_height"],
                    round_radii(c["finial_radius"], ROUND_SEGMENTS), round_radii(c["finial_radius"] * 0.5, ROUND_SEGMENTS), "Gold")

    # 背板: 左右の柱をつなぐ湾曲した板。中央ほど後ろへ下がり、背中を受ける形になる
    rest_z = c["back_top"] - c["backrest_height"] * 0.5
    rest_y = back_y + c["back_lean"] * (rest_z - frame_bottom) / (c["back_top"] - frame_bottom)
    path = []
    for i in range(steps * 2 + 1):
        u = -1.0 + 2.0 * i / (steps * 2)
        path.append((u * (leg_x + leg * 0.5), rest_y + c["backrest_curve"] * (1.0 - u * u), rest_z))
    chair.sweep("Backrest", path, c["backrest_thickness"], c["backrest_height"], "ChairWood")


# ----------------------------------------------------------------------
# 部屋
# ----------------------------------------------------------------------


def build_room(room: MeshData, r: dict) -> None:
    """部屋。原点 = 床の中心。床・天井・壁は内向きの板(閉じていない)。柱は各壁の手前に並べる."""
    half = r["size"] * 0.5
    height = r["height"]

    # 床: 市松模様。枡ごとに面を分けて材質を交互にする(テクスチャ無しで模様が出る)
    count = int(round(r["size"] / r["tile"]))
    verts = []
    faces = []
    materials = []
    for ix in range(count):
        for iy in range(count):
            x0 = -half + ix * r["tile"]
            y0 = -half + iy * r["tile"]
            base = len(verts)
            verts += [(x0, y0, 0.0), (x0 + r["tile"], y0, 0.0), (x0 + r["tile"], y0 + r["tile"], 0.0), (x0, y0 + r["tile"], 0.0)]
            faces.append((base, base + 1, base + 2, base + 3))
            materials.append("FloorLight" if (ix + iy) % 2 == 0 else "FloorDark")
    room.add_part("Floor", verts, faces, materials, closed=False)

    # 天井(下向き)
    room.quad("Ceiling", [(-half, -half, height), (-half, half, height), (half, half, height), (half, -half, height)], "Ceiling")

    # 壁4面(内向き)と、上部の帯・幅木・天井際の張り出し
    bb_h, bb_d = r["baseboard_height"], r["baseboard_depth"]
    co_h, co_d = r["cornice_height"], r["cornice_depth"]
    off = r["frieze_offset"]
    fb, ft = r["frieze_bottom"], r["frieze_top"]
    walls = {
        # 名前: (壁の位置を表す4隅(内から見て反時計回り), 帯をずらす向き)
        "Front": ([(half, -half, 0.0), (-half, -half, 0.0), (-half, -half, height), (half, -half, height)], (0.0, 1.0)),
        "Back": ([(-half, half, 0.0), (half, half, 0.0), (half, half, height), (-half, half, height)], (0.0, -1.0)),
        "Left": ([(-half, -half, 0.0), (-half, half, 0.0), (-half, half, height), (-half, -half, height)], (1.0, 0.0)),
        "Right": ([(half, half, 0.0), (half, -half, 0.0), (half, -half, height), (half, half, height)], (-1.0, 0.0)),
    }
    for name, (corners, (nx, ny)) in walls.items():
        room.quad(f"Wall{name}", corners, "Wall")
        a, b = corners[0], corners[1]
        # 帯は壁から少し浮かせる(同じ位置に2枚あると描画を奪い合ってちらつく)
        frieze = [(a[0] + nx * off, a[1] + ny * off, fb), (b[0] + nx * off, b[1] + ny * off, fb),
                  (b[0] + nx * off, b[1] + ny * off, ft), (a[0] + nx * off, a[1] + ny * off, ft)]
        room.quad(f"Frieze{name}", frieze, "WallFrieze")
        # 幅木と張り出しは、壁に沿った細長い箱
        for part, z0, z1, depth, material in (("Baseboard", 0.0, bb_h, bb_d, "Marble"),
                                              ("Cornice", height - co_h, height, co_d, "Gold")):
            xs = (a[0], b[0], a[0] + nx * depth, b[0] + nx * depth)
            ys = (a[1], b[1], a[1] + ny * depth, b[1] + ny * depth)
            room.box(f"{part}{name}", (min(xs), min(ys), z0), (max(xs), max(ys), z1), material)

    # 柱: 各壁の手前に、間隔をあけて並べる
    inset = half - r["column_inset"]
    spacing = r["column_spacing"] * 0.5
    positions = [(-spacing, -inset), (spacing, -inset), (-spacing, inset), (spacing, inset),
                 (-inset, -spacing), (-inset, spacing), (inset, -spacing), (inset, spacing)]
    for index, center in enumerate(positions):
        add_column(room, f"Column{index}", center, 0.0, height - co_h, r["column_radius"],
                   r["column_plinth"], r["column_plinth_height"], r["column_capital"],
                   r["column_capital_height"], r["column_radius"] * 1.35,
                   r["column_echinus_height"], "Marble", "Gold")

    room.points["TablePoint"] = (0.0, 0.0, 0.0)
    room.points["LightPoint"] = (0.0, 0.0, height)


# ----------------------------------------------------------------------
# 型とモデル
# ----------------------------------------------------------------------

# 箱の既定の寸法。テーブルも「手札が箱に重ならないか」の検査に使うので、型の外に1つだけ置く
BOX_DEFAULTS: dict[str, float] = {
    # 本体(外寸)。テーブル中央に置いて、4席のどこからも見える大きさ
    "width": 0.30, "depth": 0.22, "height": 0.16,  # X / Y / Z(台座の上から蓋の下まで)
    "wall": 0.015, "floor": 0.015,  # 側板と内側の底の厚み
    "plinth_margin": 0.015, "plinth_height": 0.02,  # 台座
    # 金の装飾
    "corner_band": 0.02, "band_protrude": 0.004,
    "top_band_z": 0.115, "top_band_height": 0.015,  # 上部の横帯(本体の下端から)
    "lock_width": 0.05, "lock_height": 0.055, "keyhole_width": 0.008, "keyhole_height": 0.02,
    # 蓋
    "lid_overhang": 0.01, "lid_slab": 0.025,
    "lid_roof": 0.035, "lid_roof_inset": 0.03,  # 屋根(四角錐台)
    "lid_band_height": 0.012, "knob_radius": 0.016, "knob_height": 0.03,
    "spawn_height": 0.06,  # 中身が出てくる位置。本体の内底からの高さ
}

ARCHETYPES: dict[str, Archetype] = {
    "pandora_box": Archetype(
        build=build_pandora_box,
        label="パンドラの箱",
        points={"SpawnPoint": None},  # 中身(厄災・希望)が出てくる位置
        defaults=BOX_DEFAULTS,
    ),
    "table": Archetype(
        build=build_table,
        label="テーブル",
        points={"BoxPoint": None, **{f"Seat{i}": None for i in range(4)}, **{f"ChairPoint{i}": None for i in range(4)}},
        defaults={
            # 天板の大きさと高さ・椅子の位置はモーション(anim_defs.py)と共有するので pandorajack_furniture.py に置く
            "size": furniture.TABLE_SIZE,
            "height": furniture.TABLE_HEIGHT,
            "slab": 0.06, "rim": 0.12,
            "felt_recess": 0.008,  # ラシャ面は縁より少し低い(カードが滑り落ちない見た目)
            "trim_width": 0.012, "trim_raise": 0.003,  # 縁とラシャの境目の金の線
            # 台座と柱
            "plinth_size": 0.70, "plinth_height": 0.06, "step_size": 0.56, "step_height": 0.04,
            "column_radius": 0.13, "base_ring_radius": 0.17, "base_ring_height": 0.03,
            "echinus_radius": 0.21, "echinus_height": 0.06,  # 柱頭の皿
            "abacus_size": 0.55, "abacus_height": 0.04,  # 柱頭の四角い板
            # 椅子と手札の位置は**天板の縁からの距離**で持つ。天板の大きさを変えても、座ったキャラクターと卓の関係が崩れない
            "chair_from_edge": furniture.CHAIR_FROM_EDGE,
            "card_from_edge": 0.43,  # 座ったキャラクターが卓に置いた手の先(縁から約 0.38m)より内側
        },
    ),
    "chair": Archetype(
        build=build_chair,
        label="椅子",
        defaults={
            # 座面の高さとクッションの厚みはモーションと共有するので pandorajack_furniture.py に置く
            "seat_top": furniture.SEAT_TOP,
            # 座面の前端(原点からの Y)。脛のふくらはぎより後ろにする。前に出すと座ったときにふくらはぎが座枠を突き抜ける
            "seat_front": 0.12,
            "seat_back": 0.40,
            "seat_width": 0.64,  # 腿の外側(約 ±0.28m)より少し広く
            "frame_height": 0.045, "cushion": furniture.CUSHION, "cushion_inset": 0.015,
            "leg": 0.038, "leg_inset": 0.035,
            "leg_splay": 0.07,  # 脚の先が外へ反る量(前脚は前へ、後脚は後ろへ)
            "back_top": 0.66, "back_lean": 0.09,  # 背もたれの上端と、後ろへ倒れる量
            "backrest_height": 0.13, "backrest_thickness": 0.025,
            "backrest_curve": 0.05,  # 背板の湾曲(中央が後ろへ下がる量)
            "finial_radius": 0.022, "finial_height": 0.03,  # 柱の頭の飾り
        },
    ),
    "room": Archetype(
        build=build_room,
        label="部屋",
        points={"TablePoint": None, "LightPoint": None},
        defaults={
            "size": 10.0, "height": 4.5,
            "tile": 1.0,  # 床の市松の一枡
            "baseboard_height": 0.25, "baseboard_depth": 0.04,
            "frieze_bottom": 3.55, "frieze_top": 4.10,  # 壁上部の帯
            "frieze_offset": 0.005,  # 壁から浮かせる量(重なってちらつくのを防ぐ)
            "cornice_height": 0.30, "cornice_depth": 0.08,  # 天井際の張り出し
            "column_radius": 0.25, "column_inset": 0.65, "column_spacing": 5.0,
            "column_plinth": 0.70, "column_plinth_height": 0.12,
            "column_capital": 0.70, "column_capital_height": 0.12, "column_echinus_height": 0.18,
        },
    ),
}

MODELS: dict[str, ModelDef] = {
    "PandoraBox": ModelDef("pandora_box", label="パンドラの箱"),
    "Table": ModelDef("table", label="テーブル"),
    "Room": ModelDef("room", label="部屋"),
    "Chair": ModelDef("chair", label="椅子"),
}
