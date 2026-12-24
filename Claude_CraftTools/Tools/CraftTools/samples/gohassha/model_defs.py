"""実例: Gohassha の3Dモデル(ロケット2種・ミサイル・発射管制室・発射台・発射場・街とその外周).

出典と書き出し方は同じフォルダの character_defs.py の冒頭。モーション(anim_defs.py など)は、ここの部屋の取り付け位置
(ボタン)へ手を伸ばし、部屋の面へのめり込みを測るので、先にこのモデルを書き出す。以下は Gohassha での元の説明。

置き場所: Tools/CraftData/model_defs.py(ひな形は Tools/CraftTools/templates/model_defs.py)。
材質の表と大きさの基準は、同じフォルダの project_defs.py に書く(ここに MATERIALS を書くと止まる)。
形の検証(1秒):   Tools/CraftTools/.venv/bin/python Tools/CraftTools/model/check.py
書き出し:        sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py

モデルの大きさの方針:
    2026-11-07 時点でキャラクターの大きさが未定。ロケットは全高 3〜4m を仮の基準にしている。
    キャラクターが決まったら project_defs.py の REFERENCE_HEIGHT を入れ、真横の図で釣り合いを見直す。

要るモデルの一覧(名前 → 型 → 用途):
    Rocket01 → rocket → レトロSF風(長く尖った鼻・地面まで流れる大きな翼・丸窓)
    Rocket02 → rocket → 細長い実機寄り(尖った鼻・小さな翼・赤い帯2本・窓なし)
    Missile01 → rocket → ロケットに紛れ込ませるミサイル。Rocket02 の形に前翼・黒い先端・黄色い帯、暗い緑の塗装
    ControlRoom → control_room → 発射管制室。ガンジー(プレイヤー)が立って GO/STOP を押す。頭のカメラで3面モニターを見る
    LaunchPad → launch_pad → 発射台。中央モニターに映す。中央に炎を逃がす穴、+X 側に格子の塔と畳めるアーム2本
    City01 → city → ミサイルの着弾先の街。中央モニターのカメラを切り替えて遠くから映す。中心(ImpactPoint)に着弾させる

発射管制室の寸法の基準(2026-11-07):
    ガンジーは立って操作する(座らせると椅子と座りのアニメーションが要るため)。寸法は素体の既定値から計算した:
    全高 1.77m・頭の高さ 0.47m・肩の高さ約 1.2m・腕 0.67m・手の太さ約 0.17m。目の高さ 1.42m は推定(未実測)。

座標の約束: Z が上 / -Y が正面 / 単位メートル。
ロケットの原点 = 地面に立てたときの床の中心(翼の下端が z=0)。Unity では地面に置くだけで立つ。
"""

from __future__ import annotations

import math
import random

# import は model_api からだけにする(ツールの更新で中のファイル構成が変わっても壊れないように)
from model_api import (
    Archetype,
    InsidePart,
    Loft,
    MaxFaces,
    MeshData,
    ModelDef,
    Section,
    SizeRange,
    Vec3,
    chamfer_ratio,
    hexahedron,
    profile_rect,
    profile_round,
    round_radii,
    straight_box,
    straight_cylinder,
)

# 取り付け位置の名前。FBX の中の空オブジェクトの名前になり、Unity 側もこの名前で探す
POINT_EXHAUST = "Exhaust"  # ノズルの出口の中心。噴射の炎・煙をここから -Z(Unity では下)へ出す

# 部品どうしを重ねる量(m)。突き合わせただけだと、境目に隙間が見えることがある
OVERLAP: float = 0.004

NOZZLE_PART: str = "nozzle"

# 鼻先の断面の数。少ないと丸い鼻が角張って見え、多いと面数が増える
NOSE_STEPS: int = 7

# 鼻先を2色に分けるとき、分け目に近すぎる既存の断面を間引く距離(鼻の長さに対する割合)。
# 分け目のすぐ隣に断面が残ると、細い帯状の面ができて影が乱れる
NOSE_SPLIT_MIN_GAP: float = 0.03

# 翼の付け根を胴の最も細い所の半径の何割に埋めるか。1 未満にして、胴の中から生やす(隙間を出さない)
FIN_ROOT_EMBED_RATIO: float = 0.85

# 窓の奥側の端を胴の半径の何割に置くか。胴の曲面より内側に埋めて、横から見ても隙間が出ないようにする
WINDOW_BACK_RATIO: float = 0.7

# 窓のガラスを縁より何割前に出すか(縁の出っ張りに対する割合)。
# 縁は中身の詰まった円柱なので、ガラスを縁より奥に置くと縁に隠れて見えなくなる
WINDOW_GLASS_RAISE_RATIO: float = 0.3

# 1機あたりの面数の上限。画面に数機並べても重くならない程度
MAX_ROCKET_FACES: int = 800


# ----------------------------------------------------------------------
# 部品
# ----------------------------------------------------------------------


def _nose_radius(base_radius: float, t: float, roundness: float) -> float:
    """鼻先の半径。t は鼻の付け根 0 → 先端 1。roundness 2 で楕円(丸い鼻)、1 で円錐(尖った鼻)."""
    return base_radius * (1.0 - t ** roundness) ** (1.0 / roundness)


def _add_fin(
    mesh: MeshData,
    name: str,
    axis: str,
    sign: float,
    root_r: float,
    tip_r: float,
    root_z: tuple[float, float],
    tip_z: tuple[float, float],
    thickness: float,
    material: str,
    p: dict,
) -> None:
    """胴から axis の sign 向きへ張り出す翼。付け根と翼端の2断面をつないだ台形の板.

    Loft は軸に沿ってしか作れないので、翼は ±X・±Y の4方向に限る。
    断面は軸の正の向きの順に並べる必要があるため、負の向きの翼は翼端 → 付け根の順にする。
    尾翼と前翼(カナード)で共用するため、厚みと材質は引数で受ける。
    """
    index = 0 if axis == "x" else 1

    def section(radius: float, z_range: tuple[float, float], thick: float) -> Section:
        center = [0.0, 0.0, (z_range[0] + z_range[1]) * 0.5]
        center[index] = sign * radius
        size = [thick, thick, z_range[1] - z_range[0]]
        size[index] = 0.0
        return Section((center[0], center[1], center[2]), (size[0], size[1], size[2]))

    tip_thick = thickness * p["fin_tip_thin_ratio"]
    root = section(root_r, root_z, thickness)
    tip = section(tip_r, tip_z, tip_thick)
    sections = [root, tip] if sign > 0 else [tip, root]
    ratio = chamfer_ratio(p["chamfer"], tip_thick, tip_z[1] - tip_z[0])
    mesh.add_loft(Loft(name, axis, profile_rect(ratio), sections, material))


# 4枚の翼の (名前の末尾, 張り出す軸, 向き)。尾翼と前翼で同じ並びにする
FIN_DIRECTIONS: tuple[tuple[str, str, float], ...] = (("px", "x", 1.0), ("nx", "x", -1.0), ("py", "y", 1.0), ("ny", "y", -1.0))


def _add_window(mesh: MeshData, radius: float, z: float, p: dict) -> None:
    """正面(-Y)の丸窓。縁の円柱の上に、ひと回り小さいガラスを少し前に出して重ねる."""
    segments = p["segments"]
    frame_front = -(radius + p["window_protrude"])
    glass_front = -(radius + p["window_protrude"] * (1.0 + WINDOW_GLASS_RAISE_RATIO))
    back = -radius * WINDOW_BACK_RATIO
    frame_radius = p["window_radius"] * p["window_frame_ratio"]
    mesh.add_loft(straight_cylinder("window_frame", "y", (0.0, frame_front, z), (0.0, back, z),
                                    frame_radius, p["window_frame_material"], segments))
    mesh.add_loft(straight_cylinder("window", "y", (0.0, glass_front, z), (0.0, back, z),
                                    p["window_radius"], p["window_material"], segments))


# ----------------------------------------------------------------------
# ロケット
# ----------------------------------------------------------------------


def build_rocket(mesh: MeshData, p: dict) -> None:
    """ロケット。下から ノズル → 胴(下端がすぼまる)→ 鼻先。胴の下部に4枚の翼が付き、翼で地面に立つ."""
    radius = p["body_radius"]
    segments = p["segments"]
    circle = profile_round(segments)

    body_bottom = p["ground_clearance"] + p["nozzle_length"]
    tail_top = body_bottom + p["tail_length"]
    body_top = body_bottom + p["body_length"]
    tail_radius = radius * p["tail_ratio"]

    # --- 胴 ---
    mesh.add_loft(Loft("body", "z", circle, [
        Section((0.0, 0.0, body_bottom), (tail_radius * 2, tail_radius * 2, 0.0)),
        Section((0.0, 0.0, tail_top), (radius * 2, radius * 2, 0.0)),
        Section((0.0, 0.0, body_top), (radius * 2, radius * 2, 0.0)),
    ], p["body_material"]))

    # --- 鼻先 ---
    # 胴と同じ半径の断面から始めるので、重ねると外面が同じ面に重なって縞が出る。重ねずに付け根を胴の上端に揃える。
    # 断面は先端に近いほど詰める(丸い鼻は先端で急に曲がるため)
    def nose_section(t: float) -> Section:
        r = _nose_radius(radius, t, p["nose_roundness"])
        return Section((0.0, 0.0, body_top + p["nose_length"] * t), (r * 2, r * 2, 0.0))

    nose_ts = [math.sin(0.5 * math.pi * i / NOSE_STEPS) for i in range(NOSE_STEPS)]
    nose_apex = (0.0, 0.0, body_top + p["nose_length"])
    tip_ratio = p["nose_tip_ratio"]
    if tip_ratio == 0.0:
        mesh.add_loft(Loft("nose", "z", circle, [nose_section(t) for t in nose_ts], p["nose_material"], apex_end=nose_apex))
    else:
        # 先端だけ別の材質にする(ミサイルの誘導部の窓)。付け根と同じく、重ねずに分け目の断面で突き合わせる
        if not 0.0 < tip_ratio < 1.0:
            raise ValueError(f"nose_tip_ratio は 0(分けない)か 0〜1 の間({tip_ratio})")
        split = 1.0 - tip_ratio
        base_ts = [t for t in nose_ts if t < split - NOSE_SPLIT_MIN_GAP] + [split]
        tip_ts = [split] + [t for t in nose_ts if t > split + NOSE_SPLIT_MIN_GAP]
        mesh.add_loft(Loft("nose", "z", circle, [nose_section(t) for t in base_ts], p["nose_material"]))
        mesh.add_loft(Loft("nose_tip", "z", circle, [nose_section(t) for t in tip_ts], p["nose_tip_material"],
                           apex_end=nose_apex))

    # --- 帯(胴の円柱部の band_start_ratio〜band_end_ratio の間に等間隔) ---
    band_radius = radius * (1.0 + p["band_raise_ratio"])
    # 範囲の両端は、既定値(0, 1)のとき tail_top・body_top にぴったり一致する式にする(既存のロケットの出力を変えないため)
    cylinder_length = body_top - tail_top
    band_low = tail_top + cylinder_length * p["band_start_ratio"]
    band_high = body_top - cylinder_length * (1.0 - p["band_end_ratio"])
    for i in range(p["band_count"]):
        z = band_low + (band_high - band_low) * (i + 1) / (p["band_count"] + 1)
        half = p["band_height"] * 0.5
        mesh.prism(f"band{i}", (0.0, 0.0), z - half, z + half,
                   round_radii(band_radius, segments), round_radii(band_radius, segments), p["band_material"])

    # --- 窓(window_count は 0 か 1。2つ目以降の並べ方はまだ決めていない) ---
    if p["window_count"] not in (0, 1):
        raise ValueError(f"window_count は 0 か 1({p['window_count']})")
    if p["window_count"] == 1:
        _add_window(mesh, radius, tail_top + (body_top - tail_top) * p["window_height_ratio"], p)

    # --- ノズル(下ほど広がる釣鐘) ---
    nozzle_r = p["nozzle_radius"]
    neck_r = nozzle_r * p["nozzle_neck_ratio"]
    mesh.prism(NOZZLE_PART, (0.0, 0.0), p["ground_clearance"], body_bottom + OVERLAP,
               round_radii(nozzle_r, segments), round_radii(neck_r, segments), p["nozzle_material"])
    mesh.points[POINT_EXHAUST] = (0.0, 0.0, p["ground_clearance"])

    # --- 翼(付け根は胴の下部、翼端の下端が地面 z=0) ---
    root_r = tail_radius * FIN_ROOT_EMBED_RATIO
    tip_r = radius + p["fin_span"]
    root_z = (body_bottom, body_bottom + p["fin_root"])
    tip_z = (0.0, p["fin_tip"])
    for suffix, axis, sign in FIN_DIRECTIONS:
        _add_fin(mesh, f"fin_{suffix}", axis, sign, root_r, tip_r, root_z, tip_z, p["fin_thickness"], p["fin_material"], p)

    # --- 前翼(カナード。canard_span 0 なら付けない) ---
    # 胴の円柱部の途中から張り出す小さな翼。前縁は後ろへ流し、後縁は胴に直角にする(ミサイルに多い形)
    if p["canard_span"] > 0.0:
        canard_bottom = tail_top + (body_top - tail_top) * p["canard_z_ratio"]
        canard_root_z = (canard_bottom, canard_bottom + p["canard_root"])
        canard_tip_z = (canard_bottom, canard_bottom + p["canard_tip"])
        if canard_root_z[1] > body_top:
            raise ValueError(f"前翼の付け根の上端(z={canard_root_z[1]:.2f})が胴の上端({body_top:.2f})を越える")
        for suffix, axis, sign in FIN_DIRECTIONS:
            _add_fin(mesh, f"canard_{suffix}", axis, sign, radius * FIN_ROOT_EMBED_RATIO, radius + p["canard_span"],
                     canard_root_z, canard_tip_z, p["canard_thickness"], p["canard_material"], p)


# ----------------------------------------------------------------------
# 発射管制室
# ----------------------------------------------------------------------

# 取り付け位置。Unity 側もこの名前で探す
POINT_PLAYER = "PlayerPoint"  # ガンジーを立たせる足元。回転 0 で置くとモニターの方(Unity の +Z)を向く
POINT_SCREEN_LEFT = "ScreenLeftPoint"  # 各画面の中心(画面の表面)
POINT_SCREEN_CENTER = "ScreenCenterPoint"
POINT_SCREEN_RIGHT = "ScreenRightPoint"
POINT_BUTTON_GO = "ButtonGoPoint"  # ボタンの上面の中心。押す手の狙い(IK の目標)に使う
POINT_BUTTON_STOP = "ButtonStopPoint"
POINT_LIGHT = "LightPoint"  # 天井の照明板の下面の中心

# 画面・帯・文字の板を、乗せる面から浮かせる量。同じ位置に重ねると描画を奪い合って縞が出る
SURFACE_OFFSET: float = 0.004

# 部屋全体の面数の上限。部屋は1つしか置かないので、小物より大きく取る
MAX_ROOM_FACES: int = 3000


def _ccw(footprint: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """上から見て反時計回りに並べ直す(hexahedron が要求する向き)."""
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(footprint, footprint[1:] + footprint[:1]))
    return footprint if area > 0.0 else list(reversed(footprint))


def _add_footprint_prism(mesh: MeshData, name: str, footprint: list[tuple[float, float]],
                         z0: float, z1: float, material: str) -> None:
    """上から見た四角形(凸)を z0〜z1 に立ち上げた柱。軸に沿わない箱(斜めのモニター)に使う."""
    shape = _ccw(footprint)
    verts, faces = hexahedron(shape, z0, shape, z1)
    mesh.add_part(name, verts, faces, material, closed=True)


def _add_panel(mesh: MeshData, name: str, center: Vec3, normal: tuple[float, float],
               width: float, height: float, material: str) -> None:
    """垂直な板(画面・帯)。normal(水平)の向きから見て、UV が左下 (0,0) → 右上 (1,1) になる.

    画面に UI の RenderTexture をそのまま貼れば、文字が裏返らずに読める向きになる。
    """
    nx, ny = normal
    rx, ry = -ny, nx  # 板を見る人の右。見る向き (-n) と上 (+Z) の外積
    cx, cy, cz = center
    hw, hh = width * 0.5, height * 0.5
    corners = [
        (cx - rx * hw, cy - ry * hw, cz - hh),
        (cx + rx * hw, cy + ry * hw, cz - hh),
        (cx + rx * hw, cy + ry * hw, cz + hh),
        (cx - rx * hw, cy - ry * hw, cz + hh),
    ]
    mesh.add_part(name, corners, [(0, 1, 2, 3)], material, closed=False,
                  uvs=[((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))])


def _add_room_shell(room: MeshData, p: dict) -> None:
    """床(市松)・天井・内向きの壁4面・幅木."""
    half_w, half_d, height = p["room_width"] * 0.5, p["room_depth"] * 0.5, p["room_height"]
    tile = p["floor_tile"]
    count_x, count_y = round(p["room_width"] / tile), round(p["room_depth"] / tile)
    if abs(count_x * tile - p["room_width"]) > 1e-6 or abs(count_y * tile - p["room_depth"]) > 1e-6:
        raise ValueError(f"部屋の幅・奥行き({p['room_width']}, {p['room_depth']})が床の枡({tile})で割り切れない")

    # 床の市松は枡ごとに面を分けて材質を交互にする(テクスチャ無しで広さの目安が出る)
    verts: list[Vec3] = []
    faces: list[tuple[int, ...]] = []
    materials: list[str] = []
    for ix in range(count_x):
        for iy in range(count_y):
            x0, y0 = -half_w + ix * tile, -half_d + iy * tile
            base = len(verts)
            verts += [(x0, y0, 0.0), (x0 + tile, y0, 0.0), (x0 + tile, y0 + tile, 0.0), (x0, y0 + tile, 0.0)]
            faces.append((base, base + 1, base + 2, base + 3))
            materials.append("RoomFloorLight" if (ix + iy) % 2 == 0 else "RoomFloorDark")
    room.add_part("Floor", verts, faces, materials, closed=False)

    room.quad("Ceiling", [(-half_w, -half_d, height), (-half_w, half_d, height),
                          (half_w, half_d, height), (half_w, -half_d, height)], "RoomCeiling")

    walls = {
        # 名前: (内から見て反時計回りの4隅, 部屋の内側への向き)
        "Front": ([(half_w, -half_d, 0.0), (-half_w, -half_d, 0.0), (-half_w, -half_d, height), (half_w, -half_d, height)], (0.0, 1.0)),
        "Back": ([(-half_w, half_d, 0.0), (half_w, half_d, 0.0), (half_w, half_d, height), (-half_w, half_d, height)], (0.0, -1.0)),
        "Left": ([(half_w, half_d, 0.0), (half_w, -half_d, 0.0), (half_w, -half_d, height), (half_w, half_d, height)], (-1.0, 0.0)),
        "Right": ([(-half_w, -half_d, 0.0), (-half_w, half_d, 0.0), (-half_w, half_d, height), (-half_w, -half_d, height)], (1.0, 0.0)),
    }
    bb_h, bb_d = p["baseboard_height"], p["baseboard_depth"]
    for name, (corners, (nx, ny)) in walls.items():
        room.quad(f"Wall{name}", corners, "RoomWall")
        a, b = corners[0], corners[1]
        xs = (a[0], b[0], a[0] + nx * bb_d, b[0] + nx * bb_d)
        ys = (a[1], b[1], a[1] + ny * bb_d, b[1] + ny * bb_d)
        room.box(f"Baseboard{name}", (min(xs), min(ys), 0.0), (max(xs), max(ys), bb_h), "RoomTrim")


def _add_wing(room: MeshData, name: str, sign: float, start: tuple[float, float], wall_y: float,
              z0: float, z1: float, p: dict) -> None:
    """左右のモニターの外に続く袖の計器盤。さらに手前へ折れ、小さな画面と表示灯を並べる.

    部屋を広げたときに、モニターの両隣が空の壁になって寂しく見えたため(2026-11-07)。
    モニターと同じく壁まで埋めた台形の柱にし、並び全体がプレイヤーを囲む弧に見えるようにする。
    """
    angle = math.radians(p["wing_angle_deg"])
    dx, dy = sign * math.cos(angle), math.sin(angle)
    normal = (-sign * math.sin(angle), math.cos(angle))
    sx, sy = start
    length = p["wing_length"]
    ex, ey = sx + dx * length, sy + dy * length
    _add_footprint_prism(room, f"Wing{name}", [(sx, sy), (ex, ey), (ex, wall_y), (sx, wall_y)], z0, z1, "MonitorHousing")

    def on_face(along: float) -> tuple[float, float]:
        """前面の上の、始点から along だけ進んだ位置(面から少し浮かせる)."""
        return (sx + dx * along + normal[0] * SURFACE_OFFSET, sy + dy * along + normal[1] * SURFACE_OFFSET)

    # 小さな画面を上から積む
    screen_h = p["wing_screen_height"]
    cx, cy = on_face(length * 0.5)
    for i in range(p["wing_screen_count"]):
        top = z1 - p["wing_screen_top_margin"] - i * (screen_h + p["wing_screen_gap"])
        _add_panel(room, f"SubScreen{name}{i}", (cx, cy, top - screen_h * 0.5), normal,
                   p["wing_screen_width"], screen_h, "SubScreen")

    # 画面の下に表示灯の格子
    pitch = p["wing_lamp_pitch"]
    for row in range(p["wing_lamp_rows"]):
        z = p["wing_lamp_center_z"] + (row - (p["wing_lamp_rows"] - 1) * 0.5) * pitch
        for col in range(p["wing_lamp_cols"]):
            lx, ly = on_face(length * 0.5 + (col - (p["wing_lamp_cols"] - 1) * 0.5) * pitch)
            _add_panel(room, f"WingLamp{name}{row}_{col}", (lx, ly, z), normal,
                       p["wing_lamp_size"], p["wing_lamp_size"], "Lamp")


def _add_monitor_bank(room: MeshData, p: dict) -> float:
    """正面の壁のモニター3面。中央は壁と平行、左右は手前へ折れてプレイヤーの方を向く.

    左右の筐体は壁まで埋めた台形の柱にする(斜めの板を浮かせると、壁との間に隙間が見える)。
    戻り値は中央の画面の前面の Y(プレイヤーの立ち位置の基準)。
    """
    wall_y = -p["room_depth"] * 0.5
    front_y = wall_y + p["bank_depth"]
    border, screen_h, screen_z = p["bezel"], p["screen_height"], p["screen_center_z"]
    center_w, side_w = p["center_screen_width"], p["side_screen_width"]
    z0 = screen_z - screen_h * 0.5 - border
    header_z0 = screen_z + screen_h * 0.5 + border
    z1 = header_z0 + p["header_height"]
    led_z = (header_z0 + z1) * 0.5
    inner_x = center_w * 0.5 + border

    # --- 中央 ---
    room.box("MonitorCenter", (-inner_x, wall_y, z0), (inner_x, front_y, z1), "MonitorHousing")
    surface_y = front_y + SURFACE_OFFSET
    _add_panel(room, "ScreenCenter", (0.0, surface_y, screen_z), (0.0, 1.0), center_w, screen_h, "ScreenCenter")
    _add_panel(room, "LedCenter", (0.0, surface_y, led_z), (0.0, 1.0),
               center_w * p["led_width_ratio"], p["led_height"], "LedStrip")
    room.points[POINT_SCREEN_CENTER] = (0.0, surface_y, screen_z)

    # --- 左右(+X がプレイヤーの左) ---
    angle = math.radians(p["side_angle_deg"])
    side_len = side_w + border * 2.0
    sides = (("Left", 1.0, "ScreenLeft", POINT_SCREEN_LEFT), ("Right", -1.0, "ScreenRight", POINT_SCREEN_RIGHT))
    for name, sign, material, point in sides:
        dx, dy = sign * math.cos(angle), math.sin(angle)  # 中央の端から外へ向かう前面の向き
        normal = (-sign * math.sin(angle), math.cos(angle))  # 前面が向く向き(プレイヤー側)
        pivot_x = sign * inner_x
        outer_x, outer_y = pivot_x + dx * side_len, front_y + dy * side_len
        _add_footprint_prism(room, f"Monitor{name}",
                             [(pivot_x, front_y), (outer_x, outer_y), (outer_x, wall_y), (pivot_x, wall_y)],
                             z0, z1, "MonitorHousing")
        along = border + side_w * 0.5
        cx = pivot_x + dx * along + normal[0] * SURFACE_OFFSET
        cy = front_y + dy * along + normal[1] * SURFACE_OFFSET
        _add_panel(room, f"Screen{name}", (cx, cy, screen_z), normal, side_w, screen_h, material)
        _add_panel(room, f"Led{name}", (cx, cy, led_z), normal, side_w * p["led_width_ratio"], p["led_height"], "LedStrip")
        room.points[point] = (cx, cy, screen_z)
        _add_wing(room, name, sign, (outer_x, outer_y), wall_y, z0, z1, p)
    return front_y


def _build_button(name: str, location: Vec3, cap_material: str, label_material: str, p: dict) -> MeshData:
    """押しボタンの可動部(子のメッシュ)。**原点 = 押す前のキャップの底の中心.**

    Unity では Y を下げる(button_travel だけ)と押し込まれる。台座は親側にあるので、キャップは台座へ沈んで見える。
    """
    button = MeshData(name, location=location)
    cap_w, cap_d, cap_h = p["button_cap_width"], p["button_cap_depth"], p["button_cap_height"]
    # 底を台座へ travel ぶん埋めておく。押し込んだときにキャップの下に隙間が見えないように
    button.add_loft(straight_box("Cap", "z", (0.0, 0.0, -p["button_travel"]), (0.0, 0.0, cap_h),
                                 (cap_w, cap_d, 0.0), cap_material, chamfer=p["button_chamfer"]))
    # 上面の文字の板。プレイヤー(+Y 側)から見て文字が正しく読める UV にする(u = プレイヤーの右 = -X, v = 奥 = -Y)
    hw = cap_w * 0.5 - p["button_chamfer"] - p["label_margin"]
    hd = cap_d * 0.5 - p["button_chamfer"] - p["label_margin"]
    z = cap_h + SURFACE_OFFSET
    button.add_part("Label", [(-hw, -hd, z), (hw, -hd, z), (hw, hd, z), (-hw, hd, z)], [(0, 1, 2, 3)],
                    label_material, closed=False, uvs=[((1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0))])
    return button


def _add_console(room: MeshData, p: dict, player_y: float) -> None:
    """プレイヤーの前の操作卓と、GO(プレイヤーの左 = +X)・STOP(右 = -X)のボタン."""
    half_w = p["console_width"] * 0.5
    front = player_y - p["console_gap"]
    back = front - p["console_depth"]
    top = p["console_height"]
    slab_bottom = top - p["console_slab"]
    overhang = p["console_overhang"]

    # 卓(台座・表示灯を含む)は部屋とは別のオブジェクトにする(リザルトでガンジー・ボタンと一緒に背景パネルより手前へ出すため。
    # 部屋のメッシュに入れると、部屋ごとでしか手前に出せない)。原点は部屋と同じ(床の中心)にして、座標を部屋と共通にする。
    # ボタンのキャップは Unity の Room プレハブが ControlRoom/ButtonGo の位置で参照しているので、卓の子にせず部屋の子のままにする
    console = MeshData("Console")
    room.children.append(console)

    console.add_loft(straight_box("ConsoleTop", "z", (0.0, (front + back) * 0.5, slab_bottom), (0.0, (front + back) * 0.5, top),
                                  (half_w * 2.0, front - back, 0.0), "ConsoleTop", chamfer=p["console_chamfer"]))
    body_x = half_w - overhang
    console.box("ConsoleBody", (-body_x, back, p["toe_kick_height"]), (body_x, front - overhang, slab_bottom + OVERLAP), "ConsoleBody")
    # 足元を奥へ引っ込める(つま先が卓の下に入り、立ったときに卓へ寄れる)
    console.box("ConsoleKick", (-body_x, back, 0.0), (body_x, front - overhang - p["toe_kick_depth"], p["toe_kick_height"] + OVERLAP),
                "RoomTrim")

    button_y = front - p["button_from_front"]
    base_w, base_d, base_h = p["button_base_width"], p["button_base_depth"], p["button_base_height"]
    cap_top = top + base_h + p["button_cap_height"]
    buttons = (("Go", 1.0, "ButtonGo", "ButtonGoLabel", POINT_BUTTON_GO),
               ("Stop", -1.0, "ButtonStop", "ButtonStopLabel", POINT_BUTTON_STOP))
    for name, sign, cap_material, label_material, point in buttons:
        bx = sign * p["button_spacing"] * 0.5
        console.box(f"ButtonBase{name}", (bx - base_w * 0.5, button_y - base_d * 0.5, top - OVERLAP),
                    (bx + base_w * 0.5, button_y + base_d * 0.5, top + base_h), "ButtonBase")
        room.children.append(_build_button(f"Button{name}", (bx, button_y, top + base_h), cap_material, label_material, p))
        room.points[point] = (bx, button_y, cap_top)

    # ボタンの奥の表示灯(参考画像のボタン台の3つの灯)
    lamp = p["lamp_size"] * 0.5
    lamp_y = button_y - base_d * 0.5 - p["lamp_gap"]
    for i in range(p["lamp_count"]):
        lx = (i - (p["lamp_count"] - 1) * 0.5) * p["lamp_spacing"]
        console.box(f"Lamp{i}", (lx - lamp, lamp_y - lamp, top - OVERLAP), (lx + lamp, lamp_y + lamp, top + p["lamp_height"]), "Lamp")


def _add_furniture(room: MeshData, p: dict) -> None:
    """左右の壁際の機器ラック・背面の扉・天井の照明板(画面の外の雰囲気づくり)."""
    half_w, half_d, height = p["room_width"] * 0.5, p["room_depth"] * 0.5, p["room_height"]
    rack_y0 = -half_d + p["rack_from_front"]
    rack_y1 = rack_y0 + p["rack_width"]
    lamp = p["lamp_size"] * 0.5
    for name, sign in (("Left", 1.0), ("Right", -1.0)):
        x_wall, x_face = sign * half_w, sign * (half_w - p["rack_depth"])
        room.box(f"Rack{name}", (min(x_wall, x_face), rack_y0, 0.0), (max(x_wall, x_face), rack_y1, p["rack_height"]), "RackBody")
        # 部屋の中央を向いた面に表示灯を縦に並べる
        for i in range(p["rack_lamp_count"]):
            z = p["rack_height"] - p["rack_lamp_top_margin"] - i * p["rack_lamp_spacing"]
            x_in = x_face + sign * OVERLAP  # ラックへ少し埋める
            x_out = x_face - sign * p["lamp_height"]
            lamp_cy = (rack_y0 + rack_y1) * 0.5
            room.box(f"RackLamp{name}{i}", (min(x_in, x_out), lamp_cy - lamp, z - lamp),
                     (max(x_in, x_out), lamp_cy + lamp, z + lamp), "Lamp")

    door_hw = p["door_width"] * 0.5
    room.box("Door", (-door_hw, half_d - p["door_depth"], 0.0), (door_hw, half_d, p["door_height"]), "Door")

    light_hw, light_hd = p["light_width"] * 0.5, p["light_depth"] * 0.5
    light_y = p["light_y"]
    light_bottom = height - p["light_thickness"]
    room.box("CeilingLight", (-light_hw, light_y - light_hd, light_bottom), (light_hw, light_y + light_hd, height), "CeilingLight")
    room.points[POINT_LIGHT] = (0.0, light_y, light_bottom)


def build_control_room(room: MeshData, p: dict) -> None:
    """発射管制室。原点 = 床の中心。プレイヤーは -Y(正面の壁のモニター)を向いて操作卓の前に立つ.

    プレイヤーの立ち位置はモニターからの距離で決める(目と画面の距離を保ったまま、部屋の大きさを変えられるように)。
    操作卓とボタンはプレイヤーの立ち位置から決める(腕が届く距離を保つ)。
    """
    _add_room_shell(room, p)
    screen_front_y = _add_monitor_bank(room, p)
    player_y = screen_front_y + p["view_distance"] + p["eye_forward"]
    if player_y >= p["room_depth"] * 0.5 - p["door_depth"]:
        raise ValueError(f"プレイヤーの立ち位置(y={player_y:.2f})が部屋の後ろの壁を越える。room_depth か view_distance を見直す")
    room.points[POINT_PLAYER] = (0.0, player_y, 0.0)
    _add_console(room, p, player_y)
    _add_furniture(room, p)


# ----------------------------------------------------------------------
# 発射台
# ----------------------------------------------------------------------

POINT_ROCKET = "RocketPoint"  # ロケットの原点を置く位置(台の上面・穴の中心)。回転 0 で置けば翼が塔に当たらない
POINT_BEACON = "BeaconPoint"  # 塔の上の標識灯の中心。点光源を置く

# 発射台の面数の上限。画面に1つしか映さないので、ロケットより大きく取る
MAX_PAD_FACES: int = 1500


def _add_square_ring(mesh: MeshData, name: str, half_outer: float, half_hole: float,
                     z0: float, z1: float, material: str) -> None:
    """中央に四角い穴のある板。4本の箱を口の字に組む(1つの立体で穴を開ける部品が無いため)."""
    o, h = half_outer, half_hole
    mesh.box(f"{name}N", (-o, h, z0), (o, o, z1), material)
    mesh.box(f"{name}S", (-o, -o, z0), (o, -h, z1), material)
    mesh.box(f"{name}E", (h, -h - OVERLAP, z0), (o, h + OVERLAP, z1), material)
    mesh.box(f"{name}W", (-o, -h - OVERLAP, z0), (-h, h + OVERLAP, z1), material)


def _add_tower(mesh: MeshData, p: dict, deck_top: float) -> tuple[float, float]:
    """+X 側の格子の塔。4本の柱・各段の横桁・面ごとの斜材(段ごとに向きを交互にしてジグザグ).

    戻り値は (塔の内側の面の X, 塔の上端の Z)。
    """
    half = p["tower_width"] * 0.5
    inner_x = p["tower_gap"]
    cx = inner_x + half
    top = deck_top + p["tower_height"]
    post, beam = p["tower_post"], p["tower_beam"]
    panels = p["tower_panels"]
    if panels < 1:
        raise ValueError(f"tower_panels は 1 以上({panels})")
    step = p["tower_height"] / panels
    # 柱の中心線。横桁・斜材はこの線の上に置き、柱へ埋まるようにする
    lx, hx = cx - half + post * 0.5, cx + half - post * 0.5
    ly, hy = -half + post * 0.5, half - post * 0.5

    for i, (x, y) in enumerate(((lx, ly), (hx, ly), (hx, hy), (lx, hy))):
        mesh.box(f"TowerPost{i}", (x - post * 0.5, y - post * 0.5, deck_top - OVERLAP),
                 (x + post * 0.5, y + post * 0.5, top), "TowerSteel")

    # 面ごとの (始点, 終点)。上から見て塔を一周する順
    faces = (((lx, ly), (hx, ly)), ((hx, ly), (hx, hy)), ((hx, hy), (lx, hy)), ((lx, hy), (lx, ly)))
    for level in range(panels + 1):
        z = deck_top + step * level
        z = min(max(z, deck_top + beam * 0.5), top - beam * 0.5)  # 最下段・最上段の桁を台・塔の上端から出さない
        for f, ((x0, y0), (x1, y1)) in enumerate(faces):
            mesh.box(f"TowerBeam{level}_{f}", (min(x0, x1) - beam * 0.5, min(y0, y1) - beam * 0.5, z - beam * 0.5),
                     (max(x0, x1) + beam * 0.5, max(y0, y1) + beam * 0.5, z + beam * 0.5), "TowerSteel")
    for level in range(panels):
        z0, z1 = deck_top + step * level, deck_top + step * (level + 1)
        for f, (a, b) in enumerate(faces):
            start, end = (a, b) if level % 2 == 0 else (b, a)
            mesh.sweep(f"TowerBrace{level}_{f}", [(start[0], start[1], z0), (end[0], end[1], z1)],
                       p["tower_brace"], p["tower_brace"], "TowerSteel")

    # 上端の屋根と標識灯
    cap = half + p["tower_cap_overhang"]
    mesh.box("TowerCap", (cx - cap, -cap, top - OVERLAP), (cx + cap, cap, top + p["tower_cap_height"]), "TowerSteel")
    cap_top = top + p["tower_cap_height"]
    segments = p["beacon_segments"]
    pole_r = p["beacon_pole_radius"]
    pole_top = cap_top + p["beacon_pole_height"]
    mesh.prism("BeaconPole", (cx, 0.0), cap_top - OVERLAP, pole_top + OVERLAP,
               round_radii(pole_r, segments), round_radii(pole_r, segments), "TowerSteel")
    beacon_r = p["beacon_radius"]
    mesh.prism("Beacon", (cx, 0.0), pole_top, pole_top + beacon_r * 2.0,
               round_radii(beacon_r, segments), round_radii(beacon_r, segments), "PadBeacon")
    mesh.points[POINT_BEACON] = (cx, 0.0, pole_top + beacon_r)
    return inner_x, top


def _build_arm(name: str, location: Vec3, p: dict) -> MeshData:
    """塔からロケットへ伸びるアーム(子のメッシュ)。**原点 = 塔の面の蝶番(アームの付け根の +Y 側の角).**

    Unity で上下の軸まわりに 90 度回すと、塔の面に沿って畳まれる(発射の演出用)。
    """
    arm = MeshData(name, location=location)
    width, height = p["arm_width"], p["arm_height"]
    length = location[0] - p["arm_reach"]
    if length <= 0.0:
        raise ValueError(f"アームの長さが 0 以下(塔の内側 x={location[0]:.2f}, 先端 x={p['arm_reach']:.2f})")
    cy = -width * 0.5
    arm.add_loft(straight_box("Beam", "x", (-length, cy, 0.0), (0.0, cy, 0.0), (0.0, width, height),
                              "TowerSteel", chamfer=p["chamfer"]))
    # 先端の抱き具。ロケットに当てる面を広げて「つかんでいる」ように見せる
    clamp = p["arm_clamp_size"]
    arm.box("Clamp", (-length, cy - clamp * 0.5, -clamp * 0.5), (-length + p["arm_clamp_depth"], cy + clamp * 0.5, clamp * 0.5),
            "TowerSteel")
    return arm


def build_launch_pad(mesh: MeshData, p: dict) -> None:
    """ロケットの発射台。原点 = 地面の中心(穴の真下).

    下から 土台の段 → 台(中央に炎を逃がす穴)→ 穴の周りの黄色い線。+X 側に格子の塔が立ち、
    塔からロケットへアームが2本伸びる。ロケットは RocketPoint に原点を合わせて置く。
    """
    base_h, deck_h = p["base_height"], p["deck_height"]
    hole = p["hole_size"] * 0.5
    if base_h >= deck_h:
        raise ValueError(f"土台の段(base_height={base_h})は台の高さ(deck_height={deck_h})より低くする")
    # 穴の底を地面より上に置く。Unity の地面の板(y=0)が穴をふさがないように
    pit_bottom = deck_h - p["pit_depth"]
    if pit_bottom <= 0.0:
        raise ValueError(f"穴の深さ(pit_depth={p['pit_depth']})が台の高さ({deck_h})以上")

    _add_square_ring(mesh, "Base", p["base_size"] * 0.5, hole, 0.0, base_h, "PadConcreteDark")
    _add_square_ring(mesh, "Deck", p["deck_size"] * 0.5, hole, 0.0, deck_h, "PadConcrete")
    # 穴の内側。台の中に埋め、上端だけ台の上面のわずか下にそろえる(上面と重ねると縞が出る)
    wall = p["pit_wall"]
    mesh.hollow_box("Pit", (-hole - wall, -hole - wall, pit_bottom), (hole + wall, hole + wall, deck_h - SURFACE_OFFSET),
                    wall, p["pit_floor"], "PadPit", "PadPit")

    # 穴の周りの黄色い線(台の上面から少し浮かせる)
    line, gap = p["marking_width"], p["marking_gap"]
    inner, outer = hole + gap, hole + gap + line
    z0, z1 = deck_h - OVERLAP, deck_h + SURFACE_OFFSET
    mesh.box("MarkingN", (-outer, inner, z0), (outer, outer, z1), "PadMarking")
    mesh.box("MarkingS", (-outer, -outer, z0), (outer, -inner, z1), "PadMarking")
    mesh.box("MarkingE", (inner, -inner, z0), (outer, inner, z1), "PadMarking")
    mesh.box("MarkingW", (-outer, -inner, z0), (-inner, inner, z1), "PadMarking")
    mesh.points[POINT_ROCKET] = (0.0, 0.0, deck_h)

    if p["tower_gap"] + p["tower_width"] > p["deck_size"] * 0.5:
        raise ValueError("塔が台からはみ出す。tower_gap・tower_width・deck_size を見直す")
    inner_x, top = _add_tower(mesh, p, deck_h)

    # アーム。付け根の蝶番の金具は塔の側(親)に付けて、畳んでも残るようにする
    width, height = p["arm_width"], p["arm_height"]
    for name, z_key in (("ArmLow", "arm_low_z"), ("ArmHigh", "arm_high_z")):
        z = deck_h + p[z_key]
        if not deck_h < z < top:
            raise ValueError(f"{name} の高さ({p[z_key]})が塔の範囲外")
        hinge = (inner_x, width * 0.5, z)
        mesh.box(f"{name}Hinge", (inner_x - p["arm_hinge_depth"], -width * 0.5 - OVERLAP, z - height),
                 (inner_x + p["tower_post"], width * 0.5 + OVERLAP, z + height), "TowerSteel")
        mesh.children.append(_build_arm(name, hinge, p))


# ----------------------------------------------------------------------
# 街(ミサイルの着弾先)
# ----------------------------------------------------------------------

POINT_IMPACT = "ImpactPoint"  # ミサイルを落とす位置(地面の中心)。爆発とキノコ雲をここから出す

# 街の面数の上限。画面に1つしか映さず、遠くから見るだけなので大きめに取る
MAX_CITY_FACES: int = 6000

CITY_BUILDING_MATERIALS: tuple[str, ...] = ("CityBuildingA", "CityBuildingB", "CityBuildingC")


def _add_building(mesh: MeshData, name: str, rng: random.Random, lot: tuple[float, float, float, float],
                  base_z: float, p: dict) -> None:
    """区画 lot = (x0, y0, x1, y1) に1棟建てる。低いビルか高層ビルかを乱数で選び、外壁に窓の帯を巻く."""
    x0, y0, x1, y1 = lot
    margin = p["lot_margin"]
    # 区画いっぱいに建てると街が1枚の壁に見えるので、辺ごとにばらばらに引っ込める
    jitter = (x1 - x0) * p["footprint_jitter"]
    bx0 = x0 + margin + rng.uniform(0.0, jitter)
    bx1 = x1 - margin - rng.uniform(0.0, jitter)
    by0 = y0 + margin + rng.uniform(0.0, jitter)
    by1 = y1 - margin - rng.uniform(0.0, jitter)

    is_tower = rng.random() < p["tower_chance"]
    if is_tower:
        height = rng.uniform(p["tower_height_min"], p["tower_height_max"])
    else:
        height = rng.uniform(p["height_min"], p["height_max"])
    top = base_z + height
    mesh.box(f"{name}Wall", (bx0, by0, base_z - OVERLAP), (bx1, by1, top), rng.choice(CITY_BUILDING_MATERIALS))

    # 窓の帯。外壁より少しだけ外へ出して、外壁の面と重ねない(重ねると縞が出る)
    out = p["window_band_outset"]
    band_h = p["window_band_height"]
    z = base_z + p["window_band_spacing"]
    index = 0
    while z + band_h < top - p["window_band_top_gap"]:
        mesh.box(f"{name}Win{index}", (bx0 - out, by0 - out, z), (bx1 + out, by1 + out, z + band_h), "CityWindow")
        z += p["window_band_spacing"]
        index += 1

    if is_tower:
        # 屋上の機械室。高層ビルの頂部に段を付けて、箱を積んだだけに見えないようにする
        inset_x = (bx1 - bx0) * (1.0 - p["roof_ratio"]) * 0.5
        inset_y = (by1 - by0) * (1.0 - p["roof_ratio"]) * 0.5
        mesh.box(f"{name}Roof", (bx0 + inset_x, by0 + inset_y, top - OVERLAP),
                 (bx1 - inset_x, by1 - inset_y, top + p["roof_height"]), "CityRoof")


def build_city(mesh: MeshData, p: dict) -> None:
    """ミサイルの着弾先の街。原点 = 地面の上面の中心(着弾する所).

    碁盤の目に区画を並べ、区画ごとに歩道の台を置いて、その上に 2×2 などの敷地でビルを建てる。
    一部の敷地は公園にして、ビルの密度にむらを付ける。乱数は seed で固定し、書き出すたびに街が変わらないようにする。
    """
    rng = random.Random(p["seed"])
    blocks, block, road = p["blocks"], p["block_size"], p["road_width"]
    if blocks < 1 or p["lots_per_side"] < 1:
        raise ValueError(f"blocks・lots_per_side は 1 以上({blocks}, {p['lots_per_side']})")
    span = blocks * block + (blocks - 1) * road
    half = _city_ground_half(p)
    mesh.box("Ground", (-half, -half, -p["ground_thickness"]), (half, half, 0.0), "CityGround")

    lot_size = block / p["lots_per_side"]
    walk_h = p["sidewalk_height"]
    for bi in range(blocks):
        for bj in range(blocks):
            x0 = -span * 0.5 + bi * (block + road)
            y0 = -span * 0.5 + bj * (block + road)
            mesh.box(f"Block{bi}_{bj}", (x0, y0, -OVERLAP), (x0 + block, y0 + block, walk_h), "CitySidewalk")
            for li in range(p["lots_per_side"]):
                for lj in range(p["lots_per_side"]):
                    lot = (x0 + li * lot_size, y0 + lj * lot_size, x0 + (li + 1) * lot_size, y0 + (lj + 1) * lot_size)
                    name = f"B{bi}_{bj}_{li}{lj}"
                    if rng.random() < p["park_chance"]:
                        m = p["lot_margin"]
                        mesh.box(f"{name}Park", (lot[0] + m, lot[1] + m, walk_h - OVERLAP),
                                 (lot[2] - m, lot[3] - m, walk_h + SURFACE_OFFSET), "CityPark")
                    else:
                        _add_building(mesh, name, rng, lot, walk_h, p)

    mesh.points[POINT_IMPACT] = (0.0, 0.0, 0.0)


def _city_ground_half(p: dict) -> float:
    """街(build_city)の地面の半幅。外周(build_city_outskirts)をこの外から始める."""
    span = p["blocks"] * p["block_size"] + (p["blocks"] - 1) * p["road_width"]
    return span * 0.5 + p["ground_margin"]


# ----------------------------------------------------------------------
# 背景で共有する部品(発射場・街の外周)
# ----------------------------------------------------------------------

TREE_LEAF_MATERIALS: tuple[str, ...] = ("TreeLeaf", "TreeLeafDark")

# 木の葉の円錐の先の半径(根元の半径に対する割合)。0 にすると先の面の面積が 0 になり検査で止まる
TREE_TIP_RATIO: float = 0.06


def _rotated_rect(cx: float, cy: float, half_w: float, half_d: float, angle: float) -> list[tuple[float, float]]:
    """中心 (cx, cy)・半幅 half_w(回す前の X)・半奥行き half_d(回す前の Y)の長方形を、angle(ラジアン)だけ回した角.

    上から見て反時計回りに並べる(hexahedron の約束)。回転は向きを変えないので、回したあとも反時計回りのまま。
    """
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    corners = ((-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d))
    return [(cx + x * cos_a - y * sin_a, cy + x * sin_a + y * cos_a) for x, y in corners]


def _add_tree(mesh: MeshData, name: str, x: float, y: float, scale: float, leaf: str, p: dict) -> None:
    """針葉樹。細い幹に円錐の葉を1段か2段のせる(tree_tiers)。大きさは scale 倍."""
    seg = p["tree_segments"]
    trunk_r = p["tree_trunk_radius"] * scale
    trunk_h = p["tree_trunk_height"] * scale
    mesh.prism(f"{name}Trunk", (x, y), -OVERLAP, trunk_h + OVERLAP, round_radii(trunk_r, seg), round_radii(trunk_r, seg),
               "TreeTrunk")
    crown_r = p["tree_crown_radius"] * scale
    crown_h = p["tree_crown_height"] * scale
    z = trunk_h * p["tree_crown_start"]
    for tier in range(p["tree_tiers"]):
        # 上の段ほど細く低くする
        shrink = 1.0 - p["tree_tier_shrink"] * tier
        radius, height = crown_r * shrink, crown_h * shrink
        mesh.prism(f"{name}Leaf{tier}", (x, y), z, z + height, round_radii(radius, seg),
                   round_radii(radius * TREE_TIP_RATIO, seg), leaf)
        z += height * p["tree_tier_step"]


def _scatter_trees(mesh: MeshData, prefix: str, rng: random.Random, count: int,
                   area: tuple[float, float, float, float], keep_out: list[tuple[float, float, float, float]],
                   p: dict) -> None:
    """area = (x0, y0, x1, y1) の中に木を count 本まく。keep_out の長方形(道・建物・フェンスの中)には置かない.

    置けない所を引いたら引き直す。引き直しの上限を超えたら、本数が足りないまま止める(止まらずに無限に回らないように)。
    """
    x0, y0, x1, y1 = area
    placed = 0
    for _ in range(count * p["tree_tries_per_tree"]):
        if placed >= count:
            break
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if any(kx0 <= x <= kx1 and ky0 <= y <= ky1 for kx0, ky0, kx1, ky1 in keep_out):
            continue
        scale = rng.uniform(p["tree_scale_min"], p["tree_scale_max"])
        _add_tree(mesh, f"{prefix}{placed:03d}", x, y, scale, rng.choice(TREE_LEAF_MATERIALS), p)
        placed += 1
    if placed < count:
        raise ValueError(f"{prefix}: 木を {count} 本置けなかった({placed} 本)。置けない範囲が広すぎるか、本数が多すぎる")


# 木の寸法の既定値(発射場・街の外周の型で共有する。型ごとに大きさを変えるときは params で上書きする)
TREE_DEFAULTS: dict = {
    "tree_segments": 6,          # 幹と葉の周りの分割数。遠くから見るだけなので少なく
    "tree_tiers": 2,             # 葉の円錐の段数
    "tree_trunk_radius": 0.25, "tree_trunk_height": 2.0,
    "tree_crown_radius": 2.0, "tree_crown_height": 4.0,
    "tree_crown_start": 0.7,     # 葉の下端の高さ(幹の高さに対する割合)
    "tree_tier_shrink": 0.3,     # 段ごとに細くする割合
    "tree_tier_step": 0.55,      # 次の段の下端(前の段の高さに対する割合)。1 未満で段を重ねる
    "tree_scale_min": 0.8, "tree_scale_max": 1.4,
    "tree_tries_per_tree": 30,   # 1本を置くまでに場所を引き直す回数の上限
}


# ----------------------------------------------------------------------
# 発射場の周り(地面・舗装・道路・フェンス・見物スタンド・燃料タンク・組立棟・照明塔・木)
# ----------------------------------------------------------------------
# 発射台(LaunchPad)と同じ原点(台の中心の地面)に、回転 0 で置く。
# 発射台のカメラは Unity の (0, 4, 8) から台の奥(Unity の -Z = ここの +Y)を向き、Far が 100m。
# 縦長の画面(4:5)で横の視野は狭い(台の奥 20m で左右 ±10m ほど)ので、見せたい物は +Y 側の狭い扇の中に置く。
# 見物客は SpectatorNN の取り付け位置に立たせる(Unity のエディタ拡張 SceneryBuilder が人を置く)。人は発射台の方を向かせる

POINT_SPECTATOR_PREFIX = "Spectator"  # 見物客を立たせる足元。Spectator00, Spectator01, ...

# 発射場の面数の上限。画面に1つしか映さないので、街と同じく大きめに取る
MAX_SITE_FACES: int = 4000


def _spectator_points(p: dict) -> list[str]:
    """見物客の取り付け位置の名前。スタンドの段ごとの席と、フェンスの外の立ち見の数から決まる."""
    count = p["stand_tiers"] * p["stand_seats_per_tier"] + p["fence_watchers"]
    return [f"{POINT_SPECTATOR_PREFIX}{i:02d}" for i in range(count)]


def _add_fence(mesh: MeshData, half: float, gate: tuple[float, float], p: dict) -> None:
    """発射場を囲む四角いフェンス(柱と横木2段)。+Y の辺は gate = (x0, x1) を道路の門として開ける."""
    post, rail = p["fence_post_size"] * 0.5, p["fence_rail_size"] * 0.5
    height = p["fence_height"]
    # 辺ごとの横木の区間 (始点, 終点)。+Y の辺だけ門で2つに分ける
    edges = {
        "S": [(-half, half)],
        "N": [(-half, gate[0]), (gate[1], half)],
        "W": [(-half, half)],
        "E": [(-half, half)],
    }
    for edge, spans in edges.items():
        for si, (a, b) in enumerate(spans):
            count = max(int(round((b - a) / p["fence_post_spacing"])), 1)
            for i in range(count + 1):
                t = a + (b - a) * i / count
                x, y = {"S": (t, -half), "N": (t, half), "W": (-half, t), "E": (half, t)}[edge]
                mesh.box(f"Fence{edge}{si}Post{i}", (x - post, y - post, -OVERLAP), (x + post, y + post, height),
                         "SiteFence")
            for ri, ratio in enumerate((p["fence_rail_low"], p["fence_rail_high"])):
                z = height * ratio
                if edge in ("S", "N"):
                    y = -half if edge == "S" else half
                    low, high = (a, y - rail, z - rail), (b, y + rail, z + rail)
                else:
                    x = -half if edge == "W" else half
                    low, high = (x - rail, a, z - rail), (x + rail, b, z + rail)
                mesh.box(f"Fence{edge}{si}Rail{ri}", low, high, "SiteFence")


def _add_stand(mesh: MeshData, p: dict) -> list[Vec3]:
    """見物スタンド。発射台(-Y)の方を向いた段々の座席と、背もたれの壁・両脇の板。席の足元の位置を返す(前の段から)."""
    cx, front = p["stand_x"], p["stand_y"]
    half_w = p["stand_width"] * 0.5
    depth, rise = p["stand_tier_depth"], p["stand_tier_rise"]
    tiers = p["stand_tiers"]
    back = front + depth * tiers
    seats: list[Vec3] = []
    for k in range(tiers):
        y0 = front + depth * k
        top = rise * (k + 1)
        mesh.box(f"StandTier{k}", (cx - half_w, y0, -OVERLAP), (cx + half_w, back, top), "SiteStand")
        per = p["stand_seats_per_tier"]
        for s in range(per):
            # 席は段の幅を均等に割った中心。段の奥行きの中ほどに立たせる
            x = cx - half_w + p["stand_width"] * (s + 0.5) / per
            seats.append((x, y0 + depth * 0.5, top))
    frame = p["stand_frame"]
    wall_top = rise * tiers + p["stand_back_height"]
    mesh.box("StandBack", (cx - half_w - frame, back, -OVERLAP), (cx + half_w + frame, back + frame, wall_top),
             "SiteStandFrame")
    for side, x in (("L", cx - half_w - frame), ("R", cx + half_w)):
        mesh.box(f"StandSide{side}", (x, front, -OVERLAP), (x + frame, back + OVERLAP, rise * tiers + frame),
                 "SiteStandFrame")
    return seats


def _add_tank(mesh: MeshData, name: str, x: float, y: float, p: dict) -> None:
    """縦置きの燃料タンク。低い台の上に円柱を立て、上をすぼめた丸屋根にする."""
    seg, r = p["tank_segments"], p["tank_radius"]
    base_h, body_h, dome_h = p["tank_base_height"], p["tank_height"], p["tank_dome_height"]
    base_r = r * p["tank_base_ratio"]
    mesh.prism(f"{name}Base", (x, y), -OVERLAP, base_h, round_radii(base_r, seg), round_radii(base_r, seg),
               "SiteApron")
    mesh.prism(f"{name}Body", (x, y), base_h - OVERLAP, base_h + body_h, round_radii(r, seg), round_radii(r, seg),
               "SiteTank")
    mesh.prism(f"{name}Dome", (x, y), base_h + body_h - OVERLAP, base_h + body_h + dome_h, round_radii(r, seg),
               round_radii(r * p["tank_dome_top_ratio"], seg), "SiteTank")
    # 胴に巻いた青い帯(遠くからでも円柱の丸みが分かるように)
    band = p["tank_band_height"]
    z = base_h + body_h * p["tank_band_at"]
    out = r + p["tank_band_out"]
    mesh.prism(f"{name}Band", (x, y), z, z + band, round_radii(out, seg), round_radii(out, seg), "SiteStripe")


def _add_hall(mesh: MeshData, name: str, center: tuple[float, float], size: Vec3, door: tuple[float, float],
              p: dict) -> tuple[float, float, float, float]:
    """箱型の建物(組立棟・事務所)。-Y(発射台の方)の面に大きな扉、上の方に青い帯を巻く。建物の範囲 (x0, y0, x1, y1) を返す."""
    cx, cy = center
    w, d, h = size
    x0, y0, x1, y1 = cx - w * 0.5, cy - d * 0.5, cx + w * 0.5, cy + d * 0.5
    mesh.box(f"{name}Wall", (x0, y0, -OVERLAP), (x1, y1, h), "SiteBuilding")
    door_w, door_h = door
    out = p["hall_trim_out"]
    mesh.box(f"{name}Door", (cx - door_w * 0.5, y0 - out, -OVERLAP), (cx + door_w * 0.5, y0 + OVERLAP, door_h),
             "SiteBuildingDoor")
    band_low = h - p["hall_band_from_top"]
    mesh.box(f"{name}Band", (x0 - out, y0 - out, band_low), (x1 + out, y1 + out, band_low + p["hall_band_height"]),
             "SiteStripe")
    return x0, y0, x1, y1


def _add_floodlight(mesh: MeshData, name: str, x: float, y: float, p: dict) -> None:
    """照明塔。細い柱の上に、発射台の方を向いた灯具の板をのせる."""
    seg, r, h = p["flood_segments"], p["flood_pole_radius"], p["flood_height"]
    mesh.prism(f"{name}Pole", (x, y), -OVERLAP, h, round_radii(r, seg), round_radii(r, seg), "FloodPole")
    lw, ld, lh = p["flood_lamp_width"], p["flood_lamp_depth"], p["flood_lamp_height"]
    mesh.box(f"{name}Lamp", (x - lw * 0.5, y - ld * 0.5, h - OVERLAP), (x + lw * 0.5, y + ld * 0.5, h + lh), "FloodLamp")


def build_launch_site(mesh: MeshData, p: dict) -> None:
    """発射台の周りの景色。原点 = 発射台の中心の地面(LaunchPad と同じ位置に回転 0 で置く).

    芝生の地面の中央に舗装(エプロン)を敷き、四角いフェンスで囲む。+Y(発射台のカメラから見て奥)へ道路を伸ばし、
    フェンスの外に見物スタンド・燃料タンク・組立棟・事務所を置いて、遠くに木をまく。乱数は seed で固定する。
    """
    rng = random.Random(p["seed"])
    ground, apron, fence = p["ground_half"], p["apron_half"], p["fence_half"]
    if not apron < fence < ground:
        raise ValueError(f"舗装 < フェンス < 地面 の順の広さにする({apron}, {fence}, {ground})")
    mesh.box("Ground", (-ground, -ground, -p["ground_thickness"]), (ground, ground, 0.0), "SiteGrass")
    mesh.box("Apron", (-apron, -apron, -OVERLAP), (apron, apron, p["apron_height"]), "SiteApron")

    # 道路(エプロンの +Y の縁から地面の端まで)と、中央の白い破線
    road_x, road_half = p["road_x"], p["road_width"] * 0.5
    road_h = p["road_height"]
    mesh.box("Road", (road_x - road_half, apron - OVERLAP, -OVERLAP), (road_x + road_half, ground, road_h), "SiteRoad")
    line_half = p["road_line_width"] * 0.5
    y = apron + p["road_line_gap"]
    index = 0
    while y + p["road_line_length"] < ground - p["road_line_gap"]:
        mesh.box(f"RoadLine{index}", (road_x - line_half, y, road_h - OVERLAP),
                 (road_x + line_half, y + p["road_line_length"], road_h + SURFACE_OFFSET), "SiteRoadLine")
        y += p["road_line_spacing"]
        index += 1

    gate_half = road_half + p["gate_margin"]
    _add_fence(mesh, fence, (road_x - gate_half, road_x + gate_half), p)

    # 見物客の足元: スタンドの席と、フェンスの外の立ち見(フェンスの +Y の辺の外側に横一列)
    feet = _add_stand(mesh, p)
    watch_y = fence + p["watch_distance"]
    for i in range(p["fence_watchers"]):
        t = i / max(p["fence_watchers"] - 1, 1)
        feet.append((p["watch_x_min"] + (p["watch_x_max"] - p["watch_x_min"]) * t, watch_y, 0.0))
    for name, foot in zip(_spectator_points(p), feet, strict=True):
        mesh.points[name] = foot

    for i, (x, y) in enumerate(((p["tank1_x"], p["tank1_y"]), (p["tank2_x"], p["tank2_y"]))):
        _add_tank(mesh, f"Tank{i}", x, y, p)
    buildings = [
        _add_hall(mesh, "Assembly", (p["hall_x"], p["hall_y"]), (p["hall_width"], p["hall_depth"], p["hall_height"]),
                  (p["hall_door_width"], p["hall_door_height"]), p),
        _add_hall(mesh, "Office", (p["office_x"], p["office_y"]),
                  (p["office_width"], p["office_depth"], p["office_height"]),
                  (p["office_door_width"], p["office_door_height"]), p),
    ]
    corner = apron - p["flood_inset"]
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        _add_floodlight(mesh, f"Flood{i}", corner * sx, corner * sy, p)

    # 木を置かない所: フェンスの中・道路・建物とタンク(余白を足す)
    margin = p["tree_keep_out_margin"]
    keep_out = [(-fence - margin, -fence - margin, fence + margin, fence + margin + p["watch_distance"]),
                (road_x - road_half - margin, apron, road_x + road_half + margin, ground)]
    keep_out += [(x0 - margin, y0 - margin, x1 + margin, y1 + margin) for x0, y0, x1, y1 in buildings]
    reach = p["tank_radius"] + margin
    keep_out += [(x - reach, y - reach, x + reach, y + reach)
                 for x, y in ((p["tank1_x"], p["tank1_y"]), (p["tank2_x"], p["tank2_y"]))]
    edge = ground - p["tree_edge_margin"]
    _scatter_trees(mesh, "Tree", rng, p["tree_count"], (-edge, p["tree_y_min"], edge, edge), keep_out, p)


# ----------------------------------------------------------------------
# 街の外周(郊外の家・幹線道路・畑・木・遠くの丘)
# ----------------------------------------------------------------------
# 街(City01)と同じ原点に回転 0 で置く。地面の上面は街の地面(z = 0)より ground_drop だけ下げて、
# 重なった所で縞(Zファイティング)が出ないようにする。街のカメラは街の中心から +Y へ 220m・高さ 60m の所から -Y を向き、
# Far が 1000m。丘はその内側(中心から 700m 以内)に置く

MAX_OUTSKIRTS_FACES: int = 14000

HOUSE_WALL_MATERIALS: tuple[str, ...] = ("HouseWallA", "HouseWallB", "HouseWallC")
HOUSE_ROOF_MATERIALS: tuple[str, ...] = ("HouseRoofA", "HouseRoofB")
FIELD_MATERIALS: tuple[str, ...] = ("FieldA", "FieldB", "FieldC")


def _add_house(mesh: MeshData, name: str, x: float, y: float, rng: random.Random, base_z: float, p: dict) -> None:
    """切妻屋根の家。壁の箱に、棟の細い四角錐台を軒を出してのせる。向きは乱数で回す."""
    angle = rng.uniform(0.0, math.pi)
    half_w = rng.uniform(p["house_width_min"], p["house_width_max"]) * 0.5
    half_d = rng.uniform(p["house_depth_min"], p["house_depth_max"]) * 0.5
    wall_h = rng.uniform(p["house_height_min"], p["house_height_max"])
    walls = _rotated_rect(x, y, half_w, half_d, angle)
    mesh.add_part(f"{name}Wall", *hexahedron(walls, base_z - OVERLAP, walls, base_z + wall_h),
                  rng.choice(HOUSE_WALL_MATERIALS), closed=True)
    eave = p["house_eave"]
    roof_base = _rotated_rect(x, y, half_w + eave, half_d + eave, angle)
    ridge = _rotated_rect(x, y, half_w + eave, p["house_ridge_width"] * 0.5, angle)
    roof_z = base_z + wall_h - OVERLAP
    mesh.add_part(f"{name}Roof", *hexahedron(roof_base, roof_z, ridge, roof_z + p["house_roof_height"]),
                  rng.choice(HOUSE_ROOF_MATERIALS), closed=True)


def build_city_outskirts(mesh: MeshData, p: dict) -> None:
    """街の外周の景色。原点 = 街の中心の地面(City01 と同じ位置に回転 0 で置く).

    街の外へ4方向に幹線道路を伸ばし、そのあいだの近い所に家と木をまばらに建て、遠い所を畑の区画で埋める。
    いちばん外に低い丘を並べて地平線を閉じる。乱数は seed で固定する。
    """
    rng = random.Random(p["seed"])
    city = p["city_half"]
    ground = p["ground_half"]
    top = -p["ground_drop"]
    mesh.box("Ground", (-ground, -ground, top - p["ground_thickness"]), (ground, ground, top), "OutskirtsGround")

    # 幹線道路。街の外周の道(街の地面の縁)から4方向へ
    road_half = p["highway_width"] * 0.5
    road_top = top + p["layer_height"] * 2.0
    for name, low, high in (("RoadE", (city - OVERLAP, -road_half), (ground, road_half)),
                            ("RoadW", (-ground, -road_half), (-city + OVERLAP, road_half)),
                            ("RoadN", (-road_half, city - OVERLAP), (road_half, ground)),
                            ("RoadS", (-road_half, -ground), (road_half, -city + OVERLAP))):
        mesh.box(name, (low[0], low[1], top - OVERLAP), (high[0], high[1], road_top), "Highway")

    def near_road(a_x: float, a_y: float, a_margin: float) -> bool:
        return abs(a_x) < road_half + a_margin or abs(a_y) < road_half + a_margin

    # 畑。郊外より外の格子の区画を、ところどころ空けて3色で塗る
    cell = p["field_size"]
    gap = p["field_gap"]
    field_top = top + p["layer_height"]
    count = int(ground // cell)
    for i in range(-count, count):
        for j in range(-count, count):
            x0, y0 = i * cell + gap, j * cell + gap
            x1, y1 = (i + 1) * cell - gap, (j + 1) * cell - gap
            # 区画は 0 をまたがない(格子の線が 0 を通る)ので、中心にいちばん近い角までの距離は min(|x0|, |x1|) で取れる
            if max(min(abs(x0), abs(x1)), min(abs(y0), abs(y1))) < p["field_inner"]:
                continue
            if rng.random() > p["field_chance"]:
                continue
            # 幹線道路にかかる区画は置かない(道路の上に畑が重なるので)
            if (x0 < road_half and x1 > -road_half) or (y0 < road_half and y1 > -road_half):
                continue
            mesh.box(f"Field{i}_{j}", (x0, y0, top - OVERLAP), (x1, y1, field_top), rng.choice(FIELD_MATERIALS))

    # 郊外の家。街の縁から suburb_outer までの格子に、ずらしながらまばらに建てる
    spacing = p["house_spacing"]
    steps = int(p["suburb_outer"] // spacing)
    index = 0
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            x = i * spacing + rng.uniform(-p["house_jitter"], p["house_jitter"])
            y = j * spacing + rng.uniform(-p["house_jitter"], p["house_jitter"])
            distance = max(abs(x), abs(y))
            if distance < city + p["suburb_margin"] or distance > p["suburb_outer"]:
                continue
            if near_road(x, y, p["house_road_margin"]) or rng.random() > p["house_chance"]:
                continue
            _add_house(mesh, f"House{index:03d}", x, y, rng, top, p)
            index += 1

    # 木。郊外とその外に、道路を避けてまく(街の中と道路の上には置かない)
    reach = p["tree_outer"]
    keep_out = [(-city - p["suburb_margin"], -city - p["suburb_margin"],
                 city + p["suburb_margin"], city + p["suburb_margin"]),
                (-ground, -road_half - p["house_road_margin"], ground, road_half + p["house_road_margin"]),
                (-road_half - p["house_road_margin"], -ground, road_half + p["house_road_margin"], ground)]
    _scatter_trees(mesh, "Tree", rng, p["tree_count"], (-reach, -reach, reach, reach), keep_out, p)

    # 遠くの丘。中心から hill_radius_min〜max の輪に、ぎざぎざの低い山を並べる(角の数の少ない角錐台)
    seg = p["hill_segments"]
    for k in range(p["hill_count"]):
        angle = 2.0 * math.pi * (k + rng.uniform(-0.3, 0.3)) / p["hill_count"]
        distance = rng.uniform(p["hill_radius_min"], p["hill_radius_max"])
        base = rng.uniform(p["hill_base_min"], p["hill_base_max"])
        radii = [base * rng.uniform(1.0 - p["hill_jag"], 1.0) for _ in range(seg)]
        top_ratio = rng.uniform(p["hill_top_ratio_min"], p["hill_top_ratio_max"])
        height = rng.uniform(p["hill_height_min"], p["hill_height_max"])
        material = "HillFar" if distance > (p["hill_radius_min"] + p["hill_radius_max"]) * 0.5 else "Hill"
        mesh.prism(f"Hill{k:02d}", (distance * math.cos(angle), distance * math.sin(angle)), top - OVERLAP, top + height,
                   radii, [r * top_ratio for r in radii], material, smooth=False)


ARCHETYPES: dict[str, Archetype] = {
    "rocket": Archetype(
        build=build_rocket,
        label="ロケット",
        points={POINT_EXHAUST: InsidePart(NOZZLE_PART)},
        rules=(SizeRange("z", 1.0, 8.0), MaxFaces(MAX_ROCKET_FACES)),
        defaults={
            "segments": 20,  # 胴の周りの分割数
            "body_radius": 0.40,
            "body_length": 1.80,  # 胴の長さ(すぼまる下部を含む)
            "tail_length": 0.35,  # 胴の下端のすぼまる部分の長さ
            "tail_ratio": 0.80,  # 胴の下端の半径 / 胴の半径
            "nose_length": 0.90,
            "nose_roundness": 1.6,  # 2 で丸い鼻、1 で円錐
            "nose_tip_ratio": 0.0,  # 先端を別の材質にする長さ(鼻の長さに対する割合)。0 なら分けない
            "nozzle_length": 0.25,
            "nozzle_radius": 0.22,  # ノズルの出口の半径
            "nozzle_neck_ratio": 0.60,  # ノズルの付け根の半径 / 出口の半径
            "ground_clearance": 0.08,  # ノズルの出口と地面の隙間
            "fin_span": 0.40,  # 胴の表面から翼端までの張り出し
            "fin_root": 0.80,  # 付け根の長さ(上下)
            "fin_tip": 0.40,  # 翼端の長さ(上下)
            "fin_thickness": 0.06,
            "fin_tip_thin_ratio": 0.6,  # 翼端の厚み / 付け根の厚み
            "band_count": 0,
            "band_height": 0.08,
            "band_raise_ratio": 0.015,  # 帯を胴から浮かせる量(胴の半径に対する割合)。重ねると縞が出る
            # 帯を並べる範囲(胴の円柱部の下端 0 → 上端 1)。帯はこの範囲を band_count + 1 等分した位置に置く
            "band_start_ratio": 0.0,
            "band_end_ratio": 1.0,
            # --- 前翼(カナード)。canard_span 0 なら付けない ---
            "canard_span": 0.0,  # 胴の表面から翼端までの張り出し
            "canard_root": 0.30,  # 付け根の長さ(上下)
            "canard_tip": 0.10,  # 翼端の長さ(上下)。付け根より短くして前縁を後ろへ流す
            "canard_z_ratio": 0.70,  # 前翼の下端の高さ(胴の円柱部の下端 0 → 上端 1)
            "canard_thickness": 0.03,
            "window_count": 1,
            "window_radius": 0.14,
            "window_frame_ratio": 1.3,  # 縁の半径 / ガラスの半径
            "window_protrude": 0.035,  # 縁が胴から前に出る量
            "window_height_ratio": 0.6,  # 窓の高さ(胴の円柱部の下端 0 → 上端 1)
            "chamfer": 0.006,
            # パーツごとに別の材質にする(Unity の PartColorizer が材質の名前でパーツを見分けるため。project_defs.py 参照)
            "body_material": "RocketBody",
            "nose_material": "RocketNose",
            "nose_tip_material": "RocketNose",  # nose_tip_ratio が 0 なら使わない
            "fin_material": "RocketFin",
            "canard_material": "RocketFin",  # canard_span が 0 なら使わない
            "band_material": "RocketBand",
            "window_material": "RocketWindow",
            "window_frame_material": "RocketWindowFrame",
            "nozzle_material": "RocketNozzle",
        },
    ),
    "control_room": Archetype(
        build=build_control_room,
        label="発射管制室",
        points={POINT_PLAYER: None, POINT_SCREEN_LEFT: None, POINT_SCREEN_CENTER: None, POINT_SCREEN_RIGHT: None,
                POINT_BUTTON_GO: None, POINT_BUTTON_STOP: None, POINT_LIGHT: None},
        rules=(SizeRange("x", 3.0, 12.0), SizeRange("z", 2.2, 5.0), MaxFaces(MAX_ROOM_FACES)),
        defaults={
            # --- 部屋 ---
            # 管制室らしい広さ(2026-11-07 に 6x5m から広げた)。正面の3面モニター(外端 約 ±2.2m)の外に空間を取り、
            # 背後に 3m ほどの余裕と扉を置く。床の枡で割り切れる値にする
            "room_width": 8.0,
            "room_depth": 6.0,
            "room_height": 4.0,  # モニターの筐体の上端(約 3.3m)の上に空間を残す。3.5m では天井との隙間が 0.17m で窮屈だった
            "floor_tile": 0.5,
            "baseboard_height": 0.10, "baseboard_depth": 0.02,
            # --- モニター ---
            # 画面の縦横比は UI の解像度と合わせる。中央 6:5(例 1200x1000)、左右 3:4(例 750x1000)。
            # 中央の画面でロケットの爆発などの演出を見せるため、大きく遠くに置く(2026-11-07)。
            # 一人称の画は「目からの角度」で決まり、横は視野をほぼ使い切っているので、距離と画面を同じ倍率で大きくしても画は変わらない。
            # 距離 1.5 倍に対して画面を 1.6 倍にし、細くした枠・LED の段のぶんを画面に回している
            # 2026-11-08 にプレイヤーが視点を動かせるようになり、3面を1つの視野に収める制約が無くなったので、1.25 倍にした。
            # 比率は中央 4:5(例 960x1200)、左右 1:2(例 600x1200)。比率を変えると UI の RenderTexture を作り直すことになる
            "center_screen_width": 2.40,
            "side_screen_width": 1.50,
            "screen_height": 3.00,
            # 画面の中心の高さ。上端 3.2m・下端 0.2m。
            # 下端は操作卓の奥の縁の陰に入らない高さ(目から画面の下端への線が、卓の奥の縁で卓の上面より上を通る)
            "screen_center_z": 1.70,
            "bezel": 0.05,  # 画面の周りの枠の幅。画面を主役にするため細く
            "header_height": 0.08,  # 画面の上の LED の帯の段(参考画像の上部の帯)
            "led_height": 0.035, "led_width_ratio": 0.8,
            "bank_depth": 0.30,  # 中央の筐体が壁から出る量
            "side_angle_deg": 25.0,  # 左右のモニターを手前へ折る角度。プレイヤーの目に正対に近づける
            # --- 袖の計器盤(左右のモニターの外) ---
            # 折る角度は、前面がプレイヤーの目(袖の中心から見て約 55 度の向き)に正対するように
            "wing_angle_deg": 55.0,
            "wing_length": 1.25,  # 前面の幅。外端は左右の壁際のラック(x = ±3.55m)の手前で止まる
            # 小さな画面は、高さ 3.3m の筐体の上半分を埋める枚数
            "wing_screen_count": 3, "wing_screen_width": 1.00, "wing_screen_height": 0.50,
            "wing_screen_gap": 0.10, "wing_screen_top_margin": 0.30,
            "wing_lamp_rows": 3, "wing_lamp_cols": 6, "wing_lamp_size": 0.06, "wing_lamp_pitch": 0.13,
            "wing_lamp_center_z": 0.75,
            # --- プレイヤー(ガンジー: 全高 1.77m・肩の高さ約 1.2m・腕 0.67m・目の高さ推定 1.42m) ---
            # 目から中央の画面まで。管制室らしい奥行きを出すため遠くに置く(頭が動いても画面の見え方が揺れにくい)。
            # 左右の画面の外端が、頭のカメラ(縦 約 70 度相当と推定)の視野に収まる距離
            "view_distance": 2.40,
            "eye_forward": 0.20,  # 足元(原点)から目までの前後のずれ。頭の奥行きの半分(0.27m)より少し内側(推定)
            # --- 操作卓 ---
            # 高さは立ったガンジーの肘の高さ(肩 1.2m − 上腕約 0.3m)。腹(胴の奥行き 0.17m)より前に縁が来る距離に置く
            "console_height": 0.95,
            "console_gap": 0.25,  # 足元から卓の手前の縁まで
            "console_depth": 0.60,
            "console_width": 1.50,
            "console_slab": 0.05, "console_overhang": 0.04, "console_chamfer": 0.01,
            "toe_kick_height": 0.10, "toe_kick_depth": 0.08,
            # --- ボタン ---
            # ガンジーの手は太い(腕の太さ約 0.17m)ので、手のひらで押せる大きさにする。
            # 手前の縁から 0.25m: 肩からの距離が約 0.6m(腕の約 9 割)で、肘が伸び切らずに届く
            "button_from_front": 0.25,
            "button_spacing": 0.42,  # 左右のボタンの中心の間隔
            "button_base_width": 0.30, "button_base_depth": 0.20, "button_base_height": 0.03,
            "button_cap_width": 0.26, "button_cap_depth": 0.16, "button_cap_height": 0.035,
            "button_travel": 0.02,  # 押し込む深さ(台座の高さより小さく)
            "button_chamfer": 0.008,
            "label_margin": 0.01,  # 文字の板を上面の縁から内側へ寄せる量
            "lamp_count": 3, "lamp_size": 0.04, "lamp_height": 0.015, "lamp_spacing": 0.08, "lamp_gap": 0.06,
            # --- 調度 ---
            "rack_from_front": 0.10, "rack_width": 0.60, "rack_depth": 0.45, "rack_height": 1.90,
            "rack_lamp_count": 4, "rack_lamp_spacing": 0.12, "rack_lamp_top_margin": 0.20,
            "door_width": 0.90, "door_height": 2.00, "door_depth": 0.04,
            "light_width": 1.20, "light_depth": 0.60, "light_thickness": 0.04,
            "light_y": -0.50,  # 照明板の位置(プレイヤーと操作卓の間の上。手元のボタンを照らす)
        },
    ),
    "launch_pad": Archetype(
        build=build_launch_pad,
        label="発射台",
        points={POINT_ROCKET: None, POINT_BEACON: None},
        rules=(SizeRange("x", 3.0, 12.0), SizeRange("z", 3.0, 10.0), MaxFaces(MAX_PAD_FACES)),
        defaults={
            # --- 台 ---
            # Rocket01(翼端まで半径 0.98m)が載り、横に塔を立てても台に収まる広さ
            "base_size": 5.2, "base_height": 0.25,  # 土台の段。台より一回り広く低い
            "deck_size": 4.4, "deck_height": 0.50,
            # 炎を逃がす穴。ノズル(半径 0.22m)より広く、Rocket02 の翼端(半径 0.53m)より狭くして翼で立たせる
            "hole_size": 0.80,
            "pit_depth": 0.40,  # 台の高さより浅くし、穴の底を地面より上に置く
            "pit_wall": 0.05, "pit_floor": 0.05,
            "marking_width": 0.08, "marking_gap": 0.10,  # 穴の周りの黄色い線の幅と、穴の縁からの距離
            # --- 塔(+X 側) ---
            # 内側の面までの距離。Rocket01 の翼端(0.98m)との間を 0.27m 空ける
            "tower_gap": 1.25,
            "tower_width": 0.80,
            # 台の上面からの高さ。最も背の高い Rocket02(3.9m)より上に出して、縦長の中央モニターの画を縦に使う
            "tower_height": 4.80,
            "tower_panels": 8,  # 縦の格子の段数
            "tower_post": 0.09, "tower_beam": 0.05, "tower_brace": 0.035,
            "tower_cap_overhang": 0.08, "tower_cap_height": 0.08,
            "beacon_pole_radius": 0.025, "beacon_pole_height": 0.30, "beacon_radius": 0.08, "beacon_segments": 12,
            # --- アーム(台の上面からの高さ) ---
            # 下は Rocket01 の翼の付け根の上端(台から 1.43m)より上、上は Rocket02 の胴の上端(3.06m)付近
            "arm_low_z": 2.00, "arm_high_z": 3.10,
            "arm_reach": 0.50,  # アームの先端の X。最も太い Rocket01 の胴(半径 0.38m)に当たらない
            "arm_width": 0.24, "arm_height": 0.14,
            "arm_clamp_size": 0.34, "arm_clamp_depth": 0.06,
            "arm_hinge_depth": 0.06,  # 蝶番の金具が塔の面から内へ出る量
            "chamfer": 0.01,
        },
    ),
    "city": Archetype(
        build=build_city,
        label="街",
        points={POINT_IMPACT: None},
        rules=(SizeRange("x", 60.0, 300.0), SizeRange("z", 15.0, 80.0), MaxFaces(MAX_CITY_FACES)),
        defaults={
            # --- 区画 ---
            # 6×6 区画で一辺約 134m。キノコ雲(高さ数十m)と並べて「街ひとつが消える」大きさに見せる
            "blocks": 6, "block_size": 14.0, "road_width": 6.0,
            "lots_per_side": 2,  # 1区画を何×何の敷地に分けるか
            "ground_margin": 10.0, "ground_thickness": 0.5,  # 外周の道路の幅・地面の厚さ
            "sidewalk_height": 0.15,
            "park_chance": 0.08,  # 敷地が公園になる割合
            # --- ビル ---
            "lot_margin": 0.8,  # 敷地の縁から建物までの最小の距離
            "footprint_jitter": 0.12,  # 建物の辺を引っ込める量の上限(敷地の幅に対する割合)
            "height_min": 4.0, "height_max": 14.0,
            "tower_chance": 0.22, "tower_height_min": 20.0, "tower_height_max": 40.0,
            "roof_ratio": 0.5, "roof_height": 2.0,  # 高層ビルの屋上の機械室(幅の割合・高さ)
            # --- 窓の帯 ---
            "window_band_spacing": 3.2, "window_band_height": 1.2,
            "window_band_outset": 0.05, "window_band_top_gap": 0.8,  # 屋上の縁から最上段の帯までの最小の距離
            "seed": 7,
        },
    ),
}

# --- 背景(発射場の周り・街の外周) ---
# 座標は各モデルの原点(発射台の中心・街の中心)から。発射台のカメラは (0, -8, 4) から +Y を向き、縦の視野角 50 度・縦長 4:5
SITE_DEFAULTS: dict = {
    **TREE_DEFAULTS,
    "seed": 11,
    # --- 地面・舗装 ---
    # 地面は発射台のカメラの Far(100m)より遠くまで敷き、地平線の手前で地面が切れて見えないようにする
    "ground_half": 100.0, "ground_thickness": 0.3,
    "apron_half": 11.0, "apron_height": 0.02,  # 舗装。発射台の土台(半幅 2.6m)より十分広く
    # --- 道路(+Y へ伸ばす。発射台の塔(+X 側)の奥へ消えていくように、少し +X へずらす) ---
    "road_x": 6.0, "road_width": 6.0, "road_height": 0.015,  # 舗装より低くして、継ぎ目で縞が出ないように
    "road_line_width": 0.15, "road_line_length": 2.0, "road_line_spacing": 5.0, "road_line_gap": 1.0,
    # --- フェンス ---
    "fence_half": 15.0, "fence_height": 1.4, "fence_post_size": 0.08, "fence_rail_size": 0.05,
    "fence_post_spacing": 3.0,
    "fence_rail_low": 0.45, "fence_rail_high": 0.95,  # 横木の高さ(柱の高さに対する割合)
    "gate_margin": 0.5,  # 門の幅を道路より広げる量(片側)
    # --- 見物スタンド(フェンスの外の奥・左。カメラから見て左奥) ---
    "stand_x": -6.5, "stand_y": 19.0, "stand_width": 8.0,
    "stand_tiers": 3, "stand_tier_depth": 1.0, "stand_tier_rise": 0.45, "stand_seats_per_tier": 5,
    "stand_frame": 0.12, "stand_back_height": 1.0,  # 背もたれの壁を最上段からどれだけ高くするか
    # --- フェンスの外の立ち見(+Y の辺の外。ロケットの陰と塔の陰を避けて、台の真後ろに横一列) ---
    "fence_watchers": 5, "watch_distance": 1.2, "watch_x_min": -3.0, "watch_x_max": 2.5,
    # --- 燃料タンク(右奥。道路の外) ---
    "tank1_x": 12.0, "tank1_y": 30.0, "tank2_x": 17.0, "tank2_y": 34.0,
    "tank_segments": 16, "tank_radius": 2.2, "tank_height": 6.0, "tank_dome_height": 1.0,
    "tank_dome_top_ratio": 0.4, "tank_base_height": 0.4, "tank_base_ratio": 1.15,
    "tank_band_height": 0.5, "tank_band_at": 0.7, "tank_band_out": 0.03,
    # --- 組立棟(左の遠く)と事務所(正面の遠く) ---
    # (-14, 55) では発射台のカメラの左上を大きくふさいだので、奥へ下げた
    "hall_x": -22.0, "hall_y": 72.0, "hall_width": 16.0, "hall_depth": 12.0, "hall_height": 18.0,
    "hall_door_width": 8.0, "hall_door_height": 14.0,
    "office_x": 2.0, "office_y": 60.0, "office_width": 10.0, "office_depth": 6.0, "office_height": 4.0,
    "office_door_width": 2.0, "office_door_height": 2.5,
    "hall_trim_out": 0.05, "hall_band_from_top": 3.0, "hall_band_height": 1.2,
    # --- 照明塔(舗装の四隅) ---
    "flood_inset": 0.8, "flood_height": 12.0, "flood_pole_radius": 0.15, "flood_segments": 8,
    "flood_lamp_width": 1.6, "flood_lamp_depth": 0.5, "flood_lamp_height": 1.0,
    # --- 木 ---
    "tree_count": 70, "tree_y_min": -60.0, "tree_keep_out_margin": 3.0, "tree_edge_margin": 5.0,
}

ARCHETYPES["launch_site"] = Archetype(
    build=build_launch_site,
    label="発射場の周り",
    points={name: None for name in _spectator_points(SITE_DEFAULTS)},
    rules=(SizeRange("x", 150.0, 250.0), SizeRange("z", 10.0, 30.0), MaxFaces(MAX_SITE_FACES)),
    defaults=SITE_DEFAULTS,
)

ARCHETYPES["city_outskirts"] = Archetype(
    build=build_city_outskirts,
    label="街の外周",
    points={},
    rules=(SizeRange("x", 1000.0, 2500.0), SizeRange("z", 20.0, 120.0), MaxFaces(MAX_OUTSKIRTS_FACES)),
    defaults={
        **TREE_DEFAULTS,
        # 遠くから見るので、木は大きく・1段・角を少なくして面数を抑える
        "tree_tiers": 1, "tree_segments": 5, "tree_scale_min": 1.5, "tree_scale_max": 2.5,
        "seed": 23,
        # 街の地面の半幅。型の既定値は街の型の既定値から求める。実際の値は MODELS の CityOutskirts が
        # City01 の寸法(CITY01_PARAMS を重ねたもの)から求めて上書きする
        "city_half": _city_ground_half(ARCHETYPES["city"].defaults),
        # --- 地面 ---
        # 丘(いちばん遠い所で中心から 840m)の外まで敷く。地面の上面は街の地面より ground_drop だけ下げる
        "ground_half": 900.0, "ground_thickness": 0.5, "ground_drop": 0.03,
        # 畑と道路を地面から浮かせる量(畑は 1 段、道路は 2 段)。2 段でも街の地面(z = 0)より下に収める
        "layer_height": 0.01,
        "highway_width": 12.0,
        # --- 畑(郊外より外) ---
        "field_size": 80.0, "field_gap": 3.0, "field_inner": 260.0, "field_chance": 0.75,
        # --- 郊外の家 ---
        "suburb_margin": 10.0, "suburb_outer": 240.0, "house_spacing": 20.0, "house_jitter": 5.0,
        "house_road_margin": 6.0, "house_chance": 0.65,
        "house_width_min": 7.0, "house_width_max": 11.0, "house_depth_min": 6.0, "house_depth_max": 8.0,
        "house_height_min": 3.0, "house_height_max": 5.0,
        "house_eave": 0.4, "house_ridge_width": 0.3, "house_roof_height": 2.0,
        # --- 木 ---
        "tree_count": 260, "tree_outer": 420.0,
        # --- 遠くの丘(街のカメラの Far 1000m の内側) ---
        "hill_count": 22, "hill_radius_min": 520.0, "hill_radius_max": 700.0,
        "hill_base_min": 70.0, "hill_base_max": 140.0, "hill_jag": 0.35,
        "hill_top_ratio_min": 0.15, "hill_top_ratio_max": 0.35,
        "hill_height_min": 25.0, "hill_height_max": 70.0, "hill_segments": 7,
    },
)

# 街(City01)の寸法の差分。街の外周(CityOutskirts)の内側の縁もここから求めるので、街の大きさはここで変える
# (MODELS の City01 に直接 params を書くと、外周が追従せず郊外が街に重なる)
CITY01_PARAMS: dict = {}

# モデル。キーが FBX のファイル名・オブジェクト名になる(英字で始まる英数字と _)
MODELS: dict[str, ModelDef] = {
    # レトロSF風。長い鼻と、地面まで後ろに流れる大きな翼
    "Rocket01": ModelDef("rocket", label="ロケット(レトロSF)", params={
        "body_radius": 0.38, "body_length": 1.70, "tail_ratio": 0.70, "tail_length": 0.55,
        "nose_length": 1.20, "nose_roundness": 1.5,
        "fin_span": 0.60, "fin_root": 1.10, "fin_tip": 0.25, "fin_thickness": 0.06,
        "window_height_ratio": 0.75, "band_count": 1,
    }),
    # 細長い実機寄り。尖った鼻・小さな翼・赤い帯2本・窓なし
    "Rocket02": ModelDef("rocket", label="ロケット(細長・実機寄り)", params={
        "body_radius": 0.28, "body_length": 2.70, "tail_ratio": 0.90, "tail_length": 0.20,
        "nose_length": 0.85, "nose_roundness": 1.3,
        "nozzle_radius": 0.18, "nozzle_length": 0.28,
        "fin_span": 0.25, "fin_root": 0.70, "fin_tip": 0.30, "fin_thickness": 0.04,
        "band_count": 2, "window_count": 0,
    }),
    # ミサイル。ロケットに紛れ込ませる。全高・胴の太さ・翼で立つ点は Rocket02 と同じにし、
    # 見分ける手がかりを「色(暗い緑)・前翼・先端の黒い誘導部・弾頭の黄色い帯」に置く
    "Missile01": ModelDef("rocket", label="ミサイル(Rocket02 ベース)", params={
        "body_radius": 0.28, "body_length": 2.70, "tail_ratio": 0.90, "tail_length": 0.20,
        "nose_length": 0.85, "nose_roundness": 1.3, "nose_tip_ratio": 0.30,
        "nozzle_radius": 0.15, "nozzle_length": 0.28,
        "fin_span": 0.25, "fin_root": 0.80, "fin_tip": 0.22, "fin_thickness": 0.04,
        "canard_span": 0.14, "canard_root": 0.30, "canard_tip": 0.10, "canard_z_ratio": 0.62,
        "band_count": 2, "band_start_ratio": 0.80, "band_end_ratio": 1.0, "band_height": 0.06,
        "window_count": 0,
        "body_material": "MissileBody", "nose_material": "MissileBody", "nose_tip_material": "MissileSeeker",
        "fin_material": "MissileFin", "canard_material": "MissileFin", "band_material": "MissileBand",
    }),
    # 発射管制室。正面の壁に3面モニター(左=申請・中央=発射台・右=基準)、手前に GO/STOP の操作卓
    "ControlRoom": ModelDef("control_room", label="発射管制室"),
    # 発射台。中央モニター(縦長 4:5)に映す。ロケットは RocketPoint に置く
    "LaunchPad": ModelDef("launch_pad", label="発射台"),
    # ミサイルの着弾先の街。中央モニターのカメラを切り替えて遠くから映す
    "City01": ModelDef("city", label="街(着弾先)", params=CITY01_PARAMS),
    # 発射台の周りの景色。LaunchPad と同じ位置に置く。見物客は Spectator00〜 に立たせる
    "LaunchSite": ModelDef("launch_site", label="発射場の周り"),
    # 街の外周の景色。City01 と同じ位置に置き、内側の縁を City01 の地面の縁に合わせる
    "CityOutskirts": ModelDef("city_outskirts", label="街の外周", params={
        "city_half": _city_ground_half({**ARCHETYPES["city"].defaults, **CITY01_PARAMS})}),
}
