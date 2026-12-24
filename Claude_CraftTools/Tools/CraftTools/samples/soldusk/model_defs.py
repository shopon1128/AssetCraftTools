"""実例: SOLDUSK(デフォルメ・ローポリの部隊戦術ゲーム)の武器 — 拳銃・小銃・刀剣.

出典: SOLDUSK の Tools/ModelGen/weapon_spec.py・weapon_mesh.py(2026-10-07 移植)。
「型(組み立て関数)+ 数値の差分」の手本。組み立て関数の中身は元のまま(頂点・面・材質・取り付け位置が元と一致することを確かめてある)。

## 座標の約束(全武器共通)
Blender の座標(Z が上 / -Y が正面 / メートル)。
- **原点 = 主の手で握る位置の中心。** Unity で手のボーンの子にしたとき、位置をずらさずに済む
- **握りの軸はおおむね Z(上下)。** 拳を握ると指の輪を通る軸は拳銃も剣も同じ向きなので、
  拳銃は銃口が正面(-Y)を、剣は切っ先が真上(+Z)を向く。型が違っても手への付け方(回転)を共通にできる
- 銃口(Muzzle)・左手で支える位置(SupportGrip)は、空のオブジェクトとして FBX に入れる

## デフォルメの方針(大きさ)
素体は 3.4 頭身・全高 1.60m で、手は長さ 6.7cm に対し太さ約 13.6×10cm の丸いミトン型。
実寸の武器を持たせると「丸い手に細い棒」になり、長物は腕(約 0.48m)の倍近くになる。
- **長物は縮める**(実寸の約 0.7 倍)。小銃 0.9m → 約 0.66m
- **小物は大きくする**(拳銃は実寸の約 1.3 倍)。実寸だと手に埋もれて見えなくなる
- **全体を太らせる**(実寸の約 1.7 倍)。1.4 倍では素体と並べたとき細い棒に見えた
- 大きさの判断は、斜めではなく**真横から**キャラクターと並べて行う(斜めだと長物は遠近で縮んで見える)

書き出し(動作確認):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- \
        --defs Tools/CraftTools/samples/soldusk/model_defs.py --out <一時フォルダ> --preview <一時フォルダ>
"""

from __future__ import annotations

from model_api import (
    Archetype,
    AtFront,
    InsidePart,
    Loft,
    MaxFaces,
    MeshData,
    ModelDef,
    OriginInside,
    Section,
    SizeRange,
    chamfer_ratio,
    profile_blade,
    profile_rect,
    profile_round,
    straight_box,
    straight_cylinder,
)

# 材質の表と大きさの基準(素体の身長)は、同じフォルダの project_defs.py にある(ツールがそちらを読む)

# 取り付け位置の名前。FBX の中の空オブジェクトの名前になり、Unity 側もこの名前で探す
POINT_MUZZLE = "Muzzle"  # 銃口。弾や発射炎が出る
POINT_SUPPORT_GRIP = "SupportGrip"  # 左手で支える位置

# 部品どうしを重ねる量(m)。突き合わせただけだと、境目に隙間が見えることがある
OVERLAP: float = 0.004

# 握りの部品名。全部の型で揃え、検証で「原点を含むか」を見るのに使う
GRIP_PART: str = "grip"

# 用心鉄(引き金を囲う枠)の太さと幅。握りの幅に対する割合。
# 細い部品は握りの太さに比例させる。固定値だと、全体を太らせたときに針金のように残る
GUARD_THICK_RATIO: float = 0.20
GUARD_WIDTH_RATIO: float = 0.45

# 型をまたいで共通の材質。武器ごとに変えたいものは defaults の *_material に出す
METAL: str = "WeaponMetal"
WRAP: str = "WeaponWrap"

# 1武器あたりの面数の上限。戦場では1人1丁持つので、隊員の素体(780面)を大きく超えない
MAX_WEAPON_FACES: int = 600


# ----------------------------------------------------------------------
# 銃の共通部品
# ----------------------------------------------------------------------


def _add_grip(mesh: MeshData, p: dict, material: str) -> tuple[float, float, float]:
    """傾いた握りを原点に置く。戻り値は握りの上端の (Z, 後端の Y, 前端の Y).

    下端を後ろ(+Y)へ grip_tilt だけずらす。実銃の握りは手首の角度に合わせて傾いている。
    上端の前後を返すのは、機関部やスライドの前後位置をそこから決めるため。
    """
    half = p["grip_height"] * 0.5
    tilt = p["grip_tilt"]
    size = (p["grip_width"], p["grip_depth"], p["grip_height"])
    ratio = chamfer_ratio(p["chamfer"], p["grip_width"], p["grip_depth"])
    mesh.add_loft(Loft(GRIP_PART, "z", profile_rect(ratio), [
        Section((0.0, tilt * 0.5, -half), size),
        Section((0.0, -tilt * 0.5, half), size),
    ], material))

    top_back = -tilt * 0.5 + p["grip_depth"] * 0.5
    top_front = -tilt * 0.5 - p["grip_depth"] * 0.5
    return half, top_back, top_front


def _add_trigger_group(
    mesh: MeshData,
    p: dict,
    front_y: float,
    grip_front: float,
    guard_bottom: float,
    body_bottom: float,
    guard_material: str,
    with_post: bool,
) -> None:
    """用心鉄(下の棒)と引き金を足す.

    front_y      … 用心鉄の前端。拳銃なら自前の柱、小銃なら弾倉の後ろ
    body_bottom  … 引き金がぶら下がる本体(フレーム・機関部)の下面
    with_post    … 前端に柱を立てて U 字にするか。弾倉が柱の代わりになる型では要らない
    """
    thick = p["grip_width"] * GUARD_THICK_RATIO
    width = p["grip_width"] * GUARD_WIDTH_RATIO
    bar_z = guard_bottom + thick * 0.5

    mesh.add_loft(straight_box("guard_bar", "y",
                               (0.0, front_y, bar_z), (0.0, grip_front + OVERLAP * 2, bar_z),
                               (width, 0.0, thick), guard_material))

    if with_post:
        post_y = front_y + thick * 0.5
        mesh.add_loft(straight_box("guard_post", "z",
                                   (0.0, post_y, guard_bottom), (0.0, post_y, body_bottom + OVERLAP),
                                   (width, thick, 0.0), guard_material))

    trigger_y = (front_y + grip_front) * 0.5
    mesh.add_loft(straight_box("trigger", "z",
                               (0.0, trigger_y, guard_bottom + thick + OVERLAP),
                               (0.0, trigger_y, body_bottom + OVERLAP),
                               (width * 0.6, thick * 0.65, 0.0), METAL))


# ----------------------------------------------------------------------
# 拳銃
# ----------------------------------------------------------------------


def build_handgun(mesh: MeshData, p: dict) -> None:
    """拳銃。握りの上にフレーム、その上にスライドが載る."""
    frame_material = p["frame_material"]
    chamfer = p["chamfer"]

    grip_top, grip_back, grip_front = _add_grip(mesh, p, frame_material)

    slide_back = grip_back + p["beavertail"]
    slide_front = slide_back - p["slide_length"]

    # --- フレーム(スライドの下) ---
    frame_bottom = grip_top - OVERLAP
    frame_top = frame_bottom + p["frame_height"]
    frame_z = (frame_bottom + frame_top) * 0.5
    frame_front = slide_back - p["slide_length"] * p["frame_ratio"]
    mesh.add_loft(straight_box("frame", "y",
                               (0.0, frame_front, frame_z), (0.0, slide_back - OVERLAP, frame_z),
                               (p["slide_width"] * 0.92, 0.0, p["frame_height"]),
                               frame_material, chamfer * 0.5))

    # --- スライド ---
    slide_bottom = frame_top - OVERLAP
    slide_top = slide_bottom + p["slide_height"]
    slide_z = (slide_bottom + slide_top) * 0.5
    mesh.add_loft(straight_box("slide", "y",
                               (0.0, slide_front, slide_z), (0.0, slide_back, slide_z),
                               (p["slide_width"], 0.0, p["slide_height"]), METAL, chamfer))

    # --- 銃身(スライドの先から少し出る) ---
    barrel_z = slide_bottom + p["slide_height"] * 0.42
    muzzle_y = slide_front - p["barrel_protrude"]
    mesh.add_loft(straight_cylinder("barrel", "y",
                                    (0.0, muzzle_y, barrel_z), (0.0, slide_front + OVERLAP * 2, barrel_z),
                                    p["barrel_radius"], METAL))

    # --- 照準(前と後ろの小さな突起) ---
    sight_height = p["slide_height"] * 0.16
    sight_inset = p["slide_width"] * 0.28
    for name, y in (("front_sight", slide_front + sight_inset),
                    ("rear_sight", slide_back - sight_inset)):
        mesh.add_loft(straight_box(name, "z",
                                   (0.0, y, slide_top - OVERLAP), (0.0, y, slide_top + sight_height),
                                   (p["slide_width"] * 0.30, p["slide_width"] * 0.22, 0.0), METAL))

    # --- 用心鉄と引き金。柱を立てて U 字にする ---
    _add_trigger_group(
        mesh, p,
        front_y=grip_front - p["guard_length"],
        grip_front=grip_front,
        guard_bottom=frame_bottom - p["guard_drop"],
        body_bottom=frame_bottom,
        guard_material=frame_material,
        with_post=True)

    mesh.points[POINT_MUZZLE] = (0.0, muzzle_y, barrel_z)


# ----------------------------------------------------------------------
# 小銃
# ----------------------------------------------------------------------


def build_rifle(mesh: MeshData, p: dict) -> None:
    """小銃。握りの上に機関部、前に銃身と被筒、後ろに銃床、下に弾倉."""
    furniture = p["furniture_material"]
    chamfer = p["chamfer"]

    grip_top, grip_back, grip_front = _add_grip(mesh, p, furniture)

    # 機関部の後端が握りの背より出る量・弾倉の後ろと握りの前の間隔。握りの奥行きに比例させる
    overhang = p["grip_depth"] * 0.6

    # --- 機関部。握りの後ろ寄りに載る ---
    receiver_bottom = grip_top - OVERLAP
    receiver_top = receiver_bottom + p["receiver_height"]
    receiver_z = (receiver_bottom + receiver_top) * 0.5
    receiver_back = grip_back + overhang
    receiver_front = receiver_back - p["receiver_length"]
    mesh.add_loft(straight_box("receiver", "y",
                               (0.0, receiver_front, receiver_z), (0.0, receiver_back, receiver_z),
                               (p["receiver_width"], 0.0, p["receiver_height"]), METAL, chamfer))

    # --- 銃身と銃口 ---
    barrel_z = receiver_bottom + p["receiver_height"] * 0.42
    barrel_front = receiver_front - p["barrel_length"]
    mesh.add_loft(straight_cylinder("barrel", "y",
                                    (0.0, barrel_front, barrel_z), (0.0, receiver_front + OVERLAP, barrel_z),
                                    p["barrel_radius"], METAL))

    muzzle_y = barrel_front - p["muzzle_length"]
    mesh.add_loft(straight_cylinder("muzzle", "y",
                                    (0.0, muzzle_y, barrel_z), (0.0, barrel_front + OVERLAP, barrel_z),
                                    p["muzzle_radius"], METAL))

    # --- 被筒(左手で支える)。銃身を包む ---
    handguard_front = receiver_front - p["handguard_length"]
    mesh.add_loft(straight_box("handguard", "y",
                               (0.0, handguard_front, barrel_z), (0.0, receiver_front + OVERLAP, barrel_z),
                               (p["handguard_width"], 0.0, p["handguard_height"]), furniture, chamfer))

    # --- 被筒の上の管。被筒より少し前まで伸びて照星の台に繋がる ---
    tube_z = barrel_z + p["handguard_height"] * 0.5 + p["gas_tube_radius"] * 0.4
    tube_front = handguard_front - p["handguard_length"] * 0.2
    mesh.add_loft(straight_cylinder("gas_tube", "y",
                                    (0.0, tube_front, tube_z), (0.0, receiver_front + OVERLAP, tube_z),
                                    p["gas_tube_radius"], METAL))

    # --- 照星(前)と照門(後) ---
    post = p["gas_tube_radius"]
    mesh.add_loft(straight_box("front_sight", "z",
                               (0.0, tube_front + post * 0.5, barrel_z),
                               (0.0, tube_front + post * 0.5, barrel_z + p["front_sight_height"]),
                               (post, post * 1.2, 0.0), METAL))
    rear_y = receiver_front + p["receiver_length"] * 0.08
    mesh.add_loft(straight_box("rear_sight", "z",
                               (0.0, rear_y, receiver_top - OVERLAP),
                               (0.0, rear_y, receiver_top + p["rear_sight_height"]),
                               (p["receiver_width"] * 0.5, p["receiver_length"] * 0.08, 0.0), METAL))

    # --- 銃床。後ろへ行くほど高く、下がる ---
    stock_back = receiver_back + p["stock_length"]
    front_z = receiver_z + p["receiver_height"] * 0.10
    back_z = front_z - p["stock_drop"]
    ratio = chamfer_ratio(chamfer, p["stock_width"], p["stock_height_front"])
    mesh.add_loft(Loft("stock", "y", profile_rect(ratio), [
        Section((0.0, receiver_back - OVERLAP, front_z),
                (p["stock_width"] * 0.9, 0.0, p["stock_height_front"])),
        Section((0.0, stock_back, back_z),
                (p["stock_width"], 0.0, p["stock_height_back"])),
    ], furniture))

    # --- 弾倉。機関部の前寄りから下へ、前に曲がりながら伸びる ---
    # 断面を上下に4枚並べ、下ほど前へずらす(2次曲線)。
    # **断面は軸の正の向き(下から上)の順に並べる**(逆だと裏返る)
    mag_top = receiver_bottom + OVERLAP * 2
    mag_back = grip_front - overhang
    mag_y = mag_back - p["mag_depth"] * 0.5
    mag_size = (p["mag_width"], p["mag_depth"], 0.0)
    ratio = chamfer_ratio(chamfer, p["mag_width"], p["mag_depth"])
    sections = [
        Section((0.0, mag_y - p["mag_curve"] * t * t, mag_top - p["mag_length"] * t), mag_size)
        for t in (1.0, 0.66, 0.33, 0.0)  # 1.0 が下端
    ]
    mesh.add_loft(Loft("magazine", "z", profile_rect(ratio), sections, METAL))

    # --- 用心鉄と引き金。前端は弾倉が受けるので柱は立てない ---
    _add_trigger_group(
        mesh, p,
        front_y=mag_back - OVERLAP,
        grip_front=grip_front,
        guard_bottom=receiver_bottom - p["receiver_height"] * 0.4,
        body_bottom=receiver_bottom,
        guard_material=METAL,
        with_post=False)

    mesh.points[POINT_MUZZLE] = (0.0, muzzle_y, barrel_z)
    # 左手は被筒の断面の中心を握る(右手が握りの中心を握るのと同じ約束)
    mesh.points[POINT_SUPPORT_GRIP] = (0.0, receiver_front - p["handguard_length"] * 0.5, barrel_z)


# ----------------------------------------------------------------------
# 刀剣
# ----------------------------------------------------------------------


def build_blade(mesh: MeshData, p: dict) -> None:
    """刀剣。柄の中心が原点。上に鍔と刃、下に柄頭。刃の幅は前後(Y)を向く."""
    # --- 柄(握り)。ここだけ八角形の断面にして、握っている感じを出す ---
    half = p["handle_length"] * 0.5
    handle_size = (p["handle_radius"] * 1.8, p["handle_radius"] * 2.0, 0.0)
    mesh.add_loft(Loft(GRIP_PART, "z", profile_round(8), [
        Section((0.0, 0.0, -half), handle_size),
        Section((0.0, 0.0, half), handle_size),
    ], WRAP))

    # --- 柄頭 ---
    pommel = p["pommel_size"]
    mesh.add_loft(Loft("pommel", "z", profile_round(8), [
        Section((0.0, 0.0, -half - pommel * 0.7), (pommel * 0.8, pommel * 0.8, 0.0)),
        Section((0.0, 0.0, -half - pommel * 0.35), (pommel, pommel, 0.0)),
        Section((0.0, 0.0, -half + OVERLAP), (pommel * 0.7, pommel * 0.7, 0.0)),
    ], METAL))

    # --- 鍔。刃の幅と同じ向き(Y)に張り出す ---
    guard_bottom = half - OVERLAP
    guard_top = guard_bottom + p["guard_height"]
    guard_z = (guard_bottom + guard_top) * 0.5
    mesh.add_loft(straight_box("guard", "y",
                               (0.0, -p["guard_length"] * 0.5, guard_z),
                               (0.0, p["guard_length"] * 0.5, guard_z),
                               (p["guard_thickness"], 0.0, p["guard_height"]), METAL,
                               p["guard_thickness"] * 0.15))

    # --- 刃。根元 → 尖り始め → 切っ先(1点) ---
    blade_base = guard_top - OVERLAP
    tip_start = blade_base + p["blade_length"] - p["tip_length"]
    tip = blade_base + p["blade_length"]
    base_size = (p["blade_thickness"], p["blade_width"], 0.0)
    taper_size = (p["blade_thickness"] * 0.9, p["blade_width"] * p["blade_taper"], 0.0)
    mesh.add_loft(Loft("blade", "z", profile_blade(), [
        Section((0.0, 0.0, blade_base), base_size),
        Section((0.0, 0.0, tip_start), taper_size),
    ], p["blade_material"], apex_end=(0.0, 0.0, tip)))


# ----------------------------------------------------------------------
# 型
# ----------------------------------------------------------------------

# 寸法の単位はすべてメートル。名前が *_material のものは MATERIALS のキー
ARCHETYPES: dict[str, Archetype] = {
    "handgun": Archetype(
        build=build_handgun,
        label="拳銃",
        points={POINT_MUZZLE: AtFront("-y")},
        rules=(OriginInside(GRIP_PART), SizeRange("y", 0.18, 0.30), MaxFaces(MAX_WEAPON_FACES)),
        defaults={
            "slide_length": 0.240,  # スライドの前後の長さ
            "slide_height": 0.052,
            "slide_width": 0.050,
            "frame_height": 0.030,  # スライドの下の樹脂部分
            "frame_ratio": 0.86,  # フレームの長さ。スライドに対する割合
            "grip_height": 0.110,  # 握りの上下の長さ。手(高さ約 10cm)から少しはみ出す
            "grip_depth": 0.058,
            "grip_width": 0.046,
            "grip_tilt": 0.024,  # 握りの下端が後ろへずれる量。実銃の握りの傾き
            "beavertail": 0.012,  # 握りの背よりスライドが後ろへ出る量
            "barrel_radius": 0.011,
            "barrel_protrude": 0.010,  # 銃身がスライドの先から出る長さ
            "guard_length": 0.058,  # 用心鉄(引き金を囲う枠)の前後
            "guard_drop": 0.032,  # 用心鉄がフレームから下がる量
            "chamfer": 0.008,  # 箱の角の面取り
            "frame_material": "WeaponPolymer",
        },
    ),
    "rifle": Archetype(
        build=build_rifle,
        label="小銃",
        points={POINT_MUZZLE: AtFront("-y"), POINT_SUPPORT_GRIP: InsidePart("handguard")},  # 左手は被筒を握る
        rules=(OriginInside(GRIP_PART), SizeRange("y", 0.50, 0.80), MaxFaces(MAX_WEAPON_FACES)),
        defaults={
            "receiver_length": 0.250,  # 機関部
            "receiver_height": 0.080,
            "receiver_width": 0.060,
            "barrel_length": 0.190,  # 機関部の前端から先。被筒の中も含む
            "barrel_radius": 0.013,
            "muzzle_length": 0.035,  # 銃口の先の太い部品
            "muzzle_radius": 0.019,
            "handguard_length": 0.150,  # 左手で支える被筒
            "handguard_height": 0.066,
            "handguard_width": 0.066,
            "gas_tube_radius": 0.011,  # 被筒の上を通る管
            "front_sight_height": 0.042,
            "rear_sight_height": 0.016,
            "stock_length": 0.180,  # 銃床
            "stock_height_front": 0.064,
            "stock_height_back": 0.125,
            "stock_drop": 0.034,  # 銃床の後端が下がる量
            "stock_width": 0.052,
            "grip_height": 0.100,
            "grip_depth": 0.050,
            "grip_width": 0.046,
            "grip_tilt": 0.030,
            "mag_length": 0.150,  # 弾倉の上下の長さ
            "mag_depth": 0.068,
            "mag_width": 0.040,
            "mag_curve": 0.050,  # 弾倉の下端が前へ曲がる量
            "chamfer": 0.008,
            "furniture_material": "WeaponWood",  # 銃床・被筒・握りの材質
        },
    ),
    "blade": Archetype(
        build=build_blade,
        label="刀剣",
        points={},
        rules=(OriginInside(GRIP_PART), SizeRange("z", 0.45, 0.90), MaxFaces(MAX_WEAPON_FACES)),
        defaults={
            "blade_length": 0.520,  # 鍔の上から切っ先まで
            "blade_width": 0.080,  # 刃の幅(前後 = Y)
            "blade_thickness": 0.022,  # 刃の厚み(左右 = X)。薄いと正面から針に見える
            "tip_length": 0.110,  # 切っ先の尖り始めから先端まで
            "blade_taper": 0.85,  # 尖り始めの幅。根元に対する割合
            "guard_length": 0.200,  # 鍔。刃の幅と同じ向き(Y)に張り出す
            "guard_thickness": 0.040,
            "guard_height": 0.032,
            "handle_length": 0.130,  # 柄。拳(高さ約 10cm)から少し出る
            "handle_radius": 0.020,
            "pommel_size": 0.052,  # 柄頭
            "blade_material": "WeaponBlade",
        },
    ),
}


# ----------------------------------------------------------------------
# モデル
# ----------------------------------------------------------------------

# キーが FBX のファイル名・オブジェクト名になる。SOLDUSK では G = Gear の番号で管理し、
# 一度セーブに載った番号は変えない(欠番にしてよい)方針だった
MODELS: dict[str, ModelDef] = {
    "Weapon_G01": ModelDef("handgun", label="ピストル"),
    "Weapon_G02": ModelDef("rifle", label="アサルトライフル"),
    "Weapon_G03": ModelDef("blade", label="鉄の剣"),
}
