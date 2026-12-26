"""実例: AirFun(空の島々を飛ぶ、おもちゃの飛行機のシューティング)の3Dモデル 60 個.

出典: AirFun の Claude_CraftTools/Tools/CraftData(2026-12-26 取り込み。定義は全部そのまま)。
書き出す FBX はゲームに入っているモデルと同じ。ほかの手本に無い、丸い形と大きな景色の書き方が分かる:
    model_defs.py       飛行機とそのパーツ・敵機・武器・弾。丸い翼(Blade)・胴に沿う装甲板(surface_plate)・
                        付け替えるパーツと取り付け位置・組んだ姿のプレビュー(ASSEMBLIES)
    airfun_effects.py   炎・煙・破片など、粒1つぶんの形
    airfun_scenery.py   空に浮かぶ島・岩・雲の一覧と、粗い当たり判定(Col1, Col2, …)
    airfun_land.py      島の地面・木・茂み・岩・滝(溶け合う形 melt・skin)
    airfun_ruins.py     石を積んだ柱・アーチ・塔・輪
    airfun_events.py    空中戦艦・動く部品に分けた空クジラ・隕石・気球・雷

書き出し(動作確認):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- \
        --defs Tools/CraftTools/samples/airfun/model_defs.py --out <一時フォルダ> --preview <一時フォルダ>

以下は AirFun での元の説明:
モデルの大きさの方針:
    プレイヤーの機体は全幅 約 6m・全長 約 5m(エンジン込み)。実機より短く太くする(おもちゃの寸詰まりの比率)。
    カメラは機体の後ろ 10m から見るので、後ろ姿(噴射口・尾翼・翼端)が映える形を優先する。
    翼に丸い印は付けない(実在の軍機の標識に見えるため)。色の帯で飾る。

要るモデルの一覧(名前 → 型 → 用途):
    Plane_Body01          → plane_body   → プレイヤーの機体の本体(1種類で共通)
    Plane_EngineStandard  → plane_engine → 標準エンジン。本体の Engine に付ける
    Plane_EngineSmall     → plane_engine → 小型エンジン。噴射口が小さい
    Plane_EngineLarge     → plane_engine → 大型エンジン。左右に補助の噴射口が付く
    Plane_ArmorStandard   → plane_armor  → 標準の装甲。本体の Armor に付け、胴の左右と腹に板を当てる
    Plane_ArmorHeavy      → plane_armor  → 重装甲。板が厚く、前後に2枚ずつ並び、鼻に輪が付く
    Weapon_MachineGun     → machine_gun  → 主武器の機関銃。本体の MainWeaponL / R に付ける
    Weapon_Gatling        → gatling      → 主武器のガトリング。銃身が6本
    Weapon_Cannon         → cannon       → 主武器の機関砲。太い銃身が1本
    Shot_Bullet           → bullet       → 機関銃の弾。画面に数十個並ぶ
    Enemy_Fighter01       → enemy_fighter → 敵の戦闘機。画面に数機〜十数機
    Weapon_MissileRack    → missile_rack → 副武器の発射台。本体の SubWeaponL / R に付ける
    Shot_Missile          → missile      → 誘導ミサイル。発射台の Slot1 / 2 に吊るし、そのまま飛ばす
    Weapon_RocketPod      → rocket_pod   → 副武器のロケットの発射筒。Slot1〜4 に Shot_Rocket を入れる
    Shot_Rocket           → missile      → ロケット。まっすぐ飛ぶ
    Weapon_MicroPod       → micro_pod    → 副武器のマイクロミサイルの発射箱。Slot1〜6 に Shot_MicroMissile を入れる
    Shot_MicroMissile     → missile      → マイクロミサイル
    Enemy_Raider01        → enemy_raider → 敵の高速機。細長い槍の形
    Enemy_Bomber01        → enemy_bomber → 敵の爆撃機。全幅は戦闘機の約 2.5 倍。TurretTop / Bottom に砲台を載せる
    Enemy_Turret01        → enemy_turret → 爆撃機の砲台。頭ごと回してプレイヤーへ向ける(空中戦艦にも、大きくして載せる)
    Enemy_Scout01         → enemy_fighter → 大編隊の小型機。丸く寸詰まりで、弱そうに見せる
    Enemy_Ace01           → enemy_fighter → エース機「黒い稲妻」。黒と金
    Enemy_Ace02           → enemy_raider  → エース機「青い流星」。青と白
    Enemy_Transport01     → enemy_transport → 金の輸送機。金貨を積んで太った胴
    (島・岩・遺跡・雲は airfun_scenery.py、炎・煙・破片は airfun_effects.py、イベントの大物は airfun_events.py に一覧がある)

座標の約束: Z が上 / -Y が正面 / 機体の左は +X / 単位メートル。
    本体の原点は胴の中心(回転の中心)。パーツの原点は、本体の取り付け位置に重なる面の中心。弾の原点は中心。
"""

from __future__ import annotations

import math

from airfun_effects import EFFECT_ARCHETYPES, EFFECT_MODELS
from airfun_events import EVENT_ARCHETYPES, EVENT_MODELS
from airfun_scenery import SCENERY_ARCHETYPES, SCENERY_MODELS
from model_api import (
    Archetype,
    AtFront,
    AssemblyDef,
    Blade,
    InsidePart,
    Loft,
    MaxFaces,
    MeshData,
    ModelDef,
    OriginInside,
    Section,
    SizeRange,
    Vec3,
    blade_band,
    blade_lofts,
    ellipsoid,
    profile_rect,
    profile_round,
    rounded_outline,
    straight_box,
    straight_cylinder,
    surface_plate,
    torus,
)

# 取り付け位置の名前。Unity 側もこの名前で探すので、変えるときは両方直す
POINT_ENGINE = "Engine"
POINT_ARMOR = "Armor"
POINT_MAIN_WEAPON = "MainWeapon"  # 左右に L / R を付ける
POINT_SUB_WEAPON = "SubWeapon"
POINT_EXHAUST = "Exhaust"  # 噴射口。複数あるときは、左右の L / R と番号を付ける
POINT_WING_TIP = "WingTip"  # 翼の先。空気の筋を引く位置。左右に L / R を付ける
POINT_MUZZLE = "Muzzle"  # 銃口。敵機では左右に L / R を付ける
POINT_SLOT = "Slot"  # ミサイルやロケットを積む位置。1 から番号を付ける
POINT_TURRET = "Turret"  # 爆撃機の砲台を載せる位置。Top / Bottom を付ける
POINT_CARGO = "Cargo"  # 輸送機の積み荷の扉。金貨がこぼれる位置

SIDES: tuple[tuple[str, float], ...] = (("L", 1.0), ("R", -1.0))


def _pair(point: str) -> dict:
    """左右に付く取り付け位置の、型の points での書き方(検査する規則は無い)."""
    return {point + suffix: None for suffix, _ in SIDES}


# 丸い胴を前後に分ける断面の数(鼻側・尾側それぞれ)
HULL_STEPS: int = 9
# ミサイルの丸い先端の断面の数
NOSE_STEPS: int = 6
# 部品どうしを重ねる量(m)。突き合わせただけだと境目に隙間が見える
OVERLAP: float = 0.05

# プレイヤーの機体の胴。装甲は胴の丸みに沿わせるので、本体と装甲で同じ値を使う
PLANE_HULL: dict = {
    "hull_front": -2.40, "hull_fat_y": -0.30, "hull_back": 1.70,
    "hull_width": 2.16, "hull_height": 2.04, "tail_ratio": 0.72, "nose_roundness": 2.2,
}


# ----------------------------------------------------------------------
# 本体
# ----------------------------------------------------------------------


def _hull_scale(y: float, p: dict) -> float:
    """胴の太さ(いちばん太い所を 1 とする割合)。鼻は丸く、後ろはなだらかにすぼまる."""
    if y < p["hull_fat_y"]:
        t = (y - p["hull_front"]) / (p["hull_fat_y"] - p["hull_front"])
        return (1.0 - (1.0 - t) ** p["nose_roundness"]) ** (1.0 / p["nose_roundness"])
    t = (y - p["hull_fat_y"]) / (p["hull_back"] - p["hull_fat_y"])
    return 1.0 + (p["tail_ratio"] - 1.0) * (0.5 - 0.5 * math.cos(math.pi * t))


def _add_hull(mesh: MeshData, p: dict) -> None:
    circle = profile_round(p["segments"])
    front, fat, back, split = p["hull_front"], p["hull_fat_y"], p["hull_back"], p["nose_cap_y"]

    def section(y: float, grow: float = 0.0) -> Section:
        scale = _hull_scale(y, p)
        return Section((0.0, y, 0.0), (p["hull_width"] * scale + grow * 2.0, 0.0, p["hull_height"] * scale + grow * 2.0))

    # 鼻は先端ほど急に曲がるので、断面を先端ほど詰める
    nose_ys = [front + (fat - front) * (1.0 - math.cos(0.5 * math.pi * i / HULL_STEPS)) for i in range(1, HULL_STEPS + 1)]
    tail_ys = [fat + (back - fat) * i / HULL_STEPS for i in range(1, HULL_STEPS + 1)]
    min_gap = 0.02  # 色の分け目に近すぎる断面は省く(細い面が並んで陰影が乱れるため)
    mesh.add_loft(Loft("nose_cap", "y", circle, [section(y) for y in [*(y for y in nose_ys if y < split - min_gap), split]],
                       p["accent_material"], apex_start=(0.0, front, 0.0)))
    mesh.add_loft(Loft("hull", "y", circle, [section(y) for y in [split, *(y for y in nose_ys if y > split + min_gap), *tail_ys]],
                       p["body_material"]))
    # 色の境目に細い帯を巻く。突き合わせた境目がそのまま見えるより、組み立てたおもちゃらしく見える
    half = p["band_width"] * 0.5
    for name, y in (("band_nose", split), ("band_tail", p["tail_band_y"])):
        mesh.add_loft(Loft(name, "y", circle, [section(y - half, p["band_grow"]), section(y + half, p["band_grow"])], p["trim_material"]))


def _add_engine_mount(mesh: MeshData, p: dict) -> None:
    """付け替えるエンジンの台座と、装甲の取り付け位置."""
    back = p["hull_back"]
    mount_back = back + p["mount_length"]
    mount_radius = p["hull_width"] * 0.5 * p["tail_ratio"] * 0.92
    mesh.add_loft(straight_cylinder("engine_mount", "y", (0.0, back - OVERLAP, 0.0), (0.0, mount_back, 0.0),
                                    mount_radius, p["dark_material"], p["segments"]))
    mesh.points[POINT_ENGINE] = (0.0, mount_back, 0.0)
    mesh.points[POINT_ARMOR] = (0.0, 0.0, -0.5 * p["hull_height"] * _hull_scale(0.0, p))


def _add_canopy(mesh: MeshData, p: dict) -> None:
    """泡のような風防と、そこから尾翼の付け根へ続く背中のふくらみ."""
    center = (0.0, p["canopy_y"], p["canopy_z"])
    size = (p["canopy_width"], p["canopy_length"], p["canopy_height"])
    mesh.add_loft(ellipsoid("canopy", "y", center, size, p["canopy_material"], p["segments"], 16))
    # 風防の枠。ガラスより一回り大きい楕円体を薄く輪切りにした帯
    half = p["frame_width"] * 0.5
    y = p["frame_offset"] * size[1]
    ring = math.sqrt(1.0 - (2.0 * y / size[1]) ** 2)
    frame_size = (size[0] * ring + p["band_grow"] * 2.0, 0.0, size[2] * ring + p["band_grow"] * 2.0)
    mesh.add_loft(Loft("canopy_frame", "y", profile_round(p["segments"]), [
        Section((0.0, center[1] + y - half, center[2]), frame_size), Section((0.0, center[1] + y + half, center[2]), frame_size),
    ], p["accent_material"]))
    mesh.add_loft(ellipsoid("spine", "y", (0.0, p["spine_y"], p["spine_z"]),
                            (p["spine_width"], p["spine_length"], p["spine_height"]), p["body_material"], p["segments"], 16))


def _add_intake(mesh: MeshData, suffix: str, sign: float, p: dict) -> None:
    """胴の横の空気取り入れ口。筒は後ろほど細くなり、胴の中へ消える."""
    x, z, front, back, size = sign * p["intake_x"], p["intake_z"], p["intake_front"], p["intake_back"], p["intake_size"]
    circle = profile_round(p["segments"])
    sections = []
    for i in range(HULL_STEPS):
        t = i / HULL_STEPS
        scale = math.sqrt(1.0 - t * t)
        sections.append(Section((x * (1.0 - 0.25 * t * t), front + (back - front) * t, z), (size * scale, 0.0, size * scale)))
    mesh.add_loft(Loft(f"intake{suffix}", "y", circle, sections, p["body_material"], apex_end=(x * 0.75, back, z)))
    lip = p["intake_lip"]
    mesh.add_part(f"intake_lip{suffix}", *torus((x, front, z), size * 0.5 - lip * 0.5, lip, lip * 1.3, "y", p["segments"], 12),
                  p["accent_material"], closed=True, smooth=True)
    mesh.add_loft(straight_cylinder(f"intake_hole{suffix}", "y", (x, front - 0.02, z), (x, front + OVERLAP, z),
                                    size * 0.5 - lip, p["dark_material"], p["segments"]))


def _add_wing(mesh: MeshData, suffix: str, sign: float, p: dict) -> None:
    """主翼と、そこに付く武器の台座."""
    wing = Blade("x", sign, (sign * p["wing_root_x"], p["wing_y"], p["wing_z"]), p["wing_span"], p["wing_root_chord"], p["wing_tip_chord"],
                 p["wing_root_thick"], p["wing_tip_thick"], p["wing_sweep"], p["wing_rise"])
    for loft in blade_lofts(f"wing{suffix}", wing, [(1.0 - p["wing_tip_ratio"], p["accent_material"]), (1.0, p["trim_material"])]):
        mesh.add_loft(loft)
    for name, start, width in (("stripe_wide", p["stripe_start"], p["stripe_width"]),
                               ("stripe_thin", p["stripe_start"] + p["stripe_width"] * 1.5, p["stripe_width"] * 0.4)):
        mesh.add_loft(blade_band(name + suffix, wing, start, start + width, p["stripe_grow"], p["body_material"]))

    # 主武器の台座(翼の前縁から前へ出す)
    x, y, z = wing.center(p["main_weapon_distance"])
    lead = y - wing.chord(p["main_weapon_distance"]) * 0.5
    mount_front = lead - p["main_mount_length"]
    mesh.add_loft(straight_cylinder(f"main_mount{suffix}", "y", (x, mount_front, z), (x, lead + 0.35, z),
                                    p["main_mount_radius"], p["dark_material"], p["segments"]))
    mesh.points[POINT_MAIN_WEAPON + suffix] = (x, mount_front, z)

    # 副武器を吊るす台座(翼の下)
    x, y, z = wing.center(p["sub_weapon_distance"])
    chord = wing.chord(p["sub_weapon_distance"])
    under = z - wing.thickness(p["sub_weapon_distance"]) * 0.5
    bottom = under - p["pylon_drop"]
    mesh.add_loft(Loft(f"pylon{suffix}", "z", profile_rect(0.4), [
        Section((x, y, bottom), (0.18, chord * 0.40, 0.0)), Section((x, y, under + OVERLAP), (0.22, chord * 0.58, 0.0)),
    ], p["dark_material"]))
    mesh.points[POINT_SUB_WEAPON + suffix] = (x, y, bottom)
    mesh.points[POINT_WING_TIP + suffix] = wing.center(p["wing_span"])


def _add_tail(mesh: MeshData, p: dict) -> None:
    colors = [(1.0 - p["tail_tip_ratio"], p["accent_material"]), (1.0, p["trim_material"])]
    fin = Blade("z", 1.0, (0.0, p["fin_y"], p["fin_z"]), p["fin_height"], p["fin_root_chord"], p["fin_tip_chord"],
                p["fin_root_thick"], p["fin_tip_thick"], p["fin_sweep"])
    lofts = blade_lofts("fin", fin, colors)
    for suffix, sign in SIDES:
        stabilizer = Blade("x", sign, (sign * p["stab_root_x"], p["stab_y"], p["stab_z"]), p["stab_span"], p["stab_root_chord"],
                           p["stab_tip_chord"], p["stab_root_thick"], p["stab_tip_thick"], p["stab_sweep"], p["stab_rise"])
        lofts += blade_lofts(f"stabilizer{suffix}", stabilizer, colors)
    for loft in lofts:
        mesh.add_loft(loft)


def build_plane_body(mesh: MeshData, p: dict) -> None:
    """機体の本体。原点 = 胴の中心。武器・エンジン・装甲は付けず、取り付け位置だけを持つ."""
    _add_hull(mesh, p)
    _add_engine_mount(mesh, p)
    _add_canopy(mesh, p)
    for suffix, sign in SIDES:
        _add_intake(mesh, suffix, sign, p)
        _add_wing(mesh, suffix, sign, p)
    _add_tail(mesh, p)


# ----------------------------------------------------------------------
# エンジン
# ----------------------------------------------------------------------


def _add_burner(mesh: MeshData, suffix: str, center: Vec3, outer: float, wall: float, depth: float, p: dict) -> None:
    """噴射口1つ。center から後ろへ伸びる太い輪。中が空いて見えるので、奥に光る面を置く."""
    x, y, z = center
    mesh.add_part(f"nozzle{suffix}", *torus((x, y + depth * 0.5, z), outer - wall, wall, depth * 0.62, "y", p["segments"], 14),
                  p["nozzle_material"], closed=True, smooth=True)
    glow = (outer - wall) * 1.9
    mesh.add_loft(ellipsoid(f"glow{suffix}", "y", (x, y + depth * 0.10, z), (glow, depth * 0.9, glow), p["glow_material"], p["segments"]))


def _add_nozzle(mesh: MeshData, y: float, p: dict) -> None:
    """中央の噴射口."""
    _add_burner(mesh, "", (0.0, y, 0.0), p["nozzle_radius"], p["nozzle_wall"], p["nozzle_depth"], p)
    mesh.points[POINT_EXHAUST] = (0.0, y + p["nozzle_depth"], 0.0)


def build_plane_engine(mesh: MeshData, p: dict) -> None:
    """エンジン。原点 = 本体の後ろの面に重なる中心で、+Y(後ろ)へ伸びる."""
    circle = profile_round(p["segments"])
    radius, length = p["case_radius"], p["case_length"]

    def ring(y: float, scale: float) -> Section:
        return Section((0.0, y, 0.0), (radius * 2.0 * scale, 0.0, radius * 2.0 * scale))

    mesh.add_loft(Loft("case", "y", circle, [
        ring(-OVERLAP, 0.92), ring(length * 0.12, 0.98), ring(length * 0.30, 1.0), ring(length * 0.70, 1.0), ring(length, 0.92),
    ], p["case_material"]))
    mesh.add_loft(Loft("case_band", "y", circle, [ring(length * 0.36, 1.04), ring(length * 0.58, 1.04)], p["trim_material"]))
    if p["adapter_radius"] > 0.0:
        # 台座より細いエンジンは、そのままだと段差で浮いて見えるので、台座の太さから絞るつなぎを入れる
        wide = p["adapter_radius"] * 2.0
        mesh.add_loft(Loft("adapter", "y", circle, [
            Section((0.0, -OVERLAP, 0.0), (wide, 0.0, wide)), Section((0.0, length * 0.10, 0.0), (wide, 0.0, wide)), ring(length * 0.60, 0.98),
        ], p["nozzle_material"]))
    if p["booster_x"] > 0.0:
        for suffix, sign in SIDES:
            _add_booster(mesh, suffix, (sign * p["booster_x"], 0.0, p["booster_z"]), p["booster_radius"], p["booster_length"], p)

    _add_nozzle(mesh, length, p)


def _add_booster(mesh: MeshData, suffix: str, front: Vec3, radius: float, length: float, p: dict) -> None:
    """筒形のエンジン1つ。front は前の先端で、前は丸く閉じ、後ろに噴射口が開く."""
    x, front_y, z = front

    def ring(y: float, scale: float) -> Section:
        return Section((x, front_y + y, z), (radius * 2.0 * scale, 0.0, radius * 2.0 * scale))

    angles = [0.5 * math.pi * i / NOSE_STEPS for i in range(1, NOSE_STEPS + 1)]
    mesh.add_loft(Loft(f"booster{suffix}", "y", profile_round(p["segments"]),
                       [*(ring(radius * (1.0 - math.cos(a)), math.sin(a)) for a in angles), ring(length, 0.94)],
                       p["booster_material"], apex_start=front))
    depth = radius * 0.7
    _add_burner(mesh, suffix, (x, front_y + length, z), radius * 0.96, radius * 0.24, depth, p)
    mesh.points[POINT_EXHAUST + suffix] = (x, front_y + length + depth, z)


# ----------------------------------------------------------------------
# 装甲
# ----------------------------------------------------------------------


def _add_plate(mesh: MeshData, name: str, angle: float, width: float, front: float, back: float, p: dict) -> None:
    """胴に沿わせた装甲板1枚と、四隅の留め具。angle は胴を後ろから見た角度(度。0 が左、90 が上)."""
    armor_z = -0.5 * p["hull_height"] * _hull_scale(0.0, p)

    def surface(a: float, y: float) -> tuple[Vec3, Vec3]:
        size, step = _hull_scale(y, p), 1.0e-3
        slope = (_hull_scale(y + step, p) - _hull_scale(y - step, p)) / (2.0 * step)
        rx, rz = 0.5 * p["hull_width"] * size, 0.5 * p["hull_height"] * size
        normal = (math.cos(a) / rx, -slope / size, math.sin(a) / rz)
        length = math.sqrt(sum(n * n for n in normal))
        return (rx * math.cos(a), y, rz * math.sin(a) - armor_z), (normal[0] / length, normal[1] / length, normal[2] / length)

    center = (math.radians(angle), (front + back) * 0.5)
    unit = (2.0 / p["hull_width"], 1.0)
    length = back - front
    mesh.add_part(name, *surface_plate(surface, center, rounded_outline(width, length, p["corner"]), unit, p["thickness"], OVERLAP),
                  p["plate_material"], closed=True, smooth=True)
    inset, bolt = p["corner"] * 1.05, p["bolt_size"]
    for index, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        base, normal = surface(center[0] + sx * (width * 0.5 - inset) * unit[0], center[1] + sy * (length * 0.5 - inset))
        x, y, z = (b + n * p["thickness"] for b, n in zip(base, normal))
        mesh.add_loft(ellipsoid(f"{name}_bolt{index}", "y", (x, y, z), (bolt, bolt, bolt), p["trim_material"], 10, 6))


def build_plane_armor(mesh: MeshData, p: dict) -> None:
    """装甲。原点 = 本体の胴の真下の面。胴の左右の肩と腹に板を当てる(後ろから見て、翼の上に肩の板が見える)."""
    count = round(p["side_count"])
    pitch = (p["side_back"] - p["side_front"] + p["side_gap"]) / count
    for suffix, sign in SIDES:
        for i in range(count):
            front = p["side_front"] + pitch * i
            angle = p["side_angle"] if sign > 0.0 else 180.0 - p["side_angle"]
            _add_plate(mesh, f"side{suffix}{i + 1}", angle, p["side_width"], front, front + pitch - p["side_gap"], p)
    _add_plate(mesh, "belly", -90.0, p["belly_width"], p["belly_front"], p["belly_back"], p)
    if p["collar_width"] > 0.0:
        # 鼻を守る輪。胴の丸みに合わせて前を細くする
        armor_z = -0.5 * p["hull_height"] * _hull_scale(0.0, p)
        grow = p["thickness"] * 2.0
        sections = []
        for i in range(HULL_STEPS + 1):
            t = i / HULL_STEPS
            y = p["collar_front"] + p["collar_width"] * t
            swell = grow * math.sqrt(max(0.0, 1.0 - (2.0 * t - 1.0) ** 4))
            size = _hull_scale(y, p)
            sections.append(Section((0.0, y, -armor_z), (p["hull_width"] * size + swell, 0.0, p["hull_height"] * size + swell)))
        mesh.add_loft(Loft("collar", "y", profile_round(p["segments"]), sections, p["plate_material"]))


# ----------------------------------------------------------------------
# 武器と弾
# ----------------------------------------------------------------------


def build_machine_gun(mesh: MeshData, p: dict) -> None:
    """機関銃。原点 = 台座に重なる後ろの面の中心で、銃口は -Y(前)を向く."""
    length, body, height = p["body_length"], p["body_width"], p["body_height"]
    mesh.add_loft(straight_box("receiver", "y", (0.0, -length, 0.0), (0.0, OVERLAP, 0.0), (body, 0.0, height), p["body_material"], 0.06))
    mesh.add_loft(straight_box("collar", "y", (0.0, -length * 0.42, 0.0), (0.0, -length * 0.22, 0.0),
                               (body + 0.05, 0.0, height + 0.05), p["trim_material"], 0.07))
    # 上に載せた丸い弾倉。太い銃身と合わせて、離れて見ても銃だと分かる形にする
    drum = p["drum_radius"]
    mesh.add_loft(straight_cylinder("drum", "x", (-body * 0.42, -length * 0.62, height * 0.5), (body * 0.42, -length * 0.62, height * 0.5),
                                    drum, p["steel_material"], p["segments"]))
    front = -length - p["barrel_length"]
    mesh.add_loft(straight_cylinder("barrel", "y", (0.0, front + 0.06, 0.0), (0.0, -length + OVERLAP, 0.0),
                                    p["barrel_radius"], p["steel_material"], p["segments"]))
    wall = p["barrel_radius"] * 0.42
    # 輪の断面の分割は 4 の倍数にする。そうしないと、いちばん前に頂点が来ず、銃口の位置と先端がずれる
    mesh.add_part("brake", *torus((0.0, front + p["brake_length"] * 0.5, 0.0), p["barrel_radius"] * 1.45 - wall, wall, p["brake_length"] * 0.5,
                                  "y", p["segments"], 12), p["body_material"], closed=True, smooth=True)
    mesh.points[POINT_MUZZLE] = (0.0, front, 0.0)


def build_gatling(mesh: MeshData, p: dict) -> None:
    """ガトリング。原点と銃口の向きは機関銃と同じ。束ねた銃身を2つの輪で留める."""
    length, radius, front = p["body_length"], p["body_radius"], -p["body_length"] - p["barrel_length"]
    segments = p["segments"]
    mesh.add_loft(straight_cylinder("housing", "y", (0.0, -length, 0.0), (0.0, OVERLAP, 0.0), radius, p["body_material"], segments))
    mesh.add_loft(straight_cylinder("collar", "y", (0.0, -length * 0.92, 0.0), (0.0, -length * 0.70, 0.0), radius * 1.10, p["trim_material"], segments))
    # 上に載せた弾倉。機関銃より大きくし、弾をたくさん使う銃に見せる
    drum = p["drum_radius"]
    mesh.add_loft(straight_cylinder("drum", "y", (0.0, -length * 0.62, radius + drum * 0.55), (0.0, length * 0.02, radius + drum * 0.55),
                                    drum, p["steel_material"], segments))
    for i in range(round(p["barrel_count"])):
        angle = 2.0 * math.pi * i / p["barrel_count"]
        x, z = p["bundle_radius"] * math.cos(angle), p["bundle_radius"] * math.sin(angle)
        mesh.add_loft(straight_cylinder(f"barrel{i + 1}", "y", (x, front, z), (x, -length + OVERLAP, z), p["barrel_radius"], p["steel_material"], 8))
    wire = p["ring_wire"]
    ring_radius = p["bundle_radius"] + p["barrel_radius"] * 0.6
    for name, y in (("ring_front", front + p["barrel_length"] * 0.16), ("ring_middle", front + p["barrel_length"] * 0.58)):
        mesh.add_part(name, *torus((0.0, y, 0.0), ring_radius, wire, wire * 1.3, "y", segments, 8), p["body_material"], closed=True, smooth=True)
    mesh.points[POINT_MUZZLE] = (0.0, front, 0.0)


def build_cannon(mesh: MeshData, p: dict) -> None:
    """機関砲。原点と銃口の向きは機関銃と同じ。太く長い1本の銃身と、先の大きな筒で、一発の重さを見せる."""
    length, width, height, segments = p["body_length"], p["body_width"], p["body_height"], p["segments"]
    mesh.add_loft(straight_box("receiver", "y", (0.0, -length, 0.0), (0.0, OVERLAP, 0.0), (width, 0.0, height), p["body_material"], 0.08))
    mesh.add_loft(straight_box("collar", "y", (0.0, -length * 0.90, 0.0), (0.0, -length * 0.68, 0.0),
                               (width + 0.06, 0.0, height + 0.06), p["trim_material"], 0.09))
    mesh.add_loft(straight_box("magazine", "y", (0.0, -length * 0.55, height * 0.5), (0.0, -length * 0.08, height * 0.5),
                               (width * 0.62, 0.0, height * 0.75), p["steel_material"], 0.05))
    sleeve_front = -length - p["sleeve_length"]
    mesh.add_loft(straight_cylinder("sleeve", "y", (0.0, sleeve_front, 0.0), (0.0, -length + OVERLAP, 0.0), p["sleeve_radius"], p["body_material"], segments))
    front = sleeve_front - p["barrel_length"]
    mesh.add_loft(straight_cylinder("barrel", "y", (0.0, front + p["brake_length"] * 0.5, 0.0), (0.0, sleeve_front + OVERLAP, 0.0),
                                    p["barrel_radius"], p["steel_material"], segments))
    wall = p["barrel_radius"] * 0.42
    mesh.add_part("brake", *torus((0.0, front + p["brake_length"] * 0.5, 0.0), p["brake_radius"] - wall, wall, p["brake_length"] * 0.5,
                                  "y", segments, 12), p["body_material"], closed=True, smooth=True)
    mesh.add_loft(straight_cylinder("brake_band", "y", (0.0, front + p["brake_length"] * 1.02, 0.0), (0.0, front + p["brake_length"] * 1.35, 0.0),
                                    p["brake_radius"] * 0.86, p["trim_material"], segments))
    mesh.points[POINT_MUZZLE] = (0.0, front, 0.0)


def build_bullet(mesh: MeshData, p: dict) -> None:
    """弾。前後に長い光る粒。原点 = 中心で、-Y(前)へ飛ぶ."""
    mesh.add_loft(ellipsoid("shot", "y", (0.0, 0.0, 0.0), (p["width"], p["length"], p["width"]), p["glow_material"], p["segments"], 6))


def build_missile(mesh: MeshData, p: dict) -> None:
    """ミサイル。原点 = 胴の中心で、-Y(前)へ飛ぶ。羽は + の形に4枚(吊るすときは Unity 側で 45 度回す)."""
    circle = profile_round(p["segments"])
    radius, front, back = p["radius"], p["front"], p["back"]
    nose_back = front + p["nose_length"]

    def ring(y: float, scale: float) -> Section:
        return Section((0.0, y, 0.0), (radius * 2.0 * scale, 0.0, radius * 2.0 * scale))

    # 先を尖らせず丸くする(おもちゃの方針)。先端ほど急に曲がるので、断面の間隔も先端ほど詰める
    angles = [0.5 * math.pi * i / NOSE_STEPS for i in range(1, NOSE_STEPS + 1)]
    mesh.add_loft(Loft("nose", "y", circle, [ring(nose_back - p["nose_length"] * math.cos(a), math.sin(a)) for a in angles],
                       p["nose_material"], apex_start=(0.0, front, 0.0)))
    mesh.add_loft(Loft("case", "y", circle, [ring(nose_back - OVERLAP * 0.2, 0.98), ring(nose_back, 1.0), ring(back, 1.0)], p["case_material"]))
    mesh.add_loft(Loft("band", "y", circle, [ring(p["band_y"], 1.05), ring(p["band_y"] + p["band_width"], 1.05)], p["trim_material"]))
    for name, axis, sign in (("finL", "x", 1.0), ("finR", "x", -1.0), ("finT", "z", 1.0), ("finB", "z", -1.0)):
        root = [0.0, p["fin_y"], 0.0]
        root["xyz".index(axis)] = sign * radius * 0.7
        fin = Blade(axis, sign, (root[0], root[1], root[2]), p["fin_span"], p["fin_root_chord"], p["fin_tip_chord"],
                    p["fin_thick"], p["fin_thick"] * 0.8, p["fin_sweep"])
        for loft in blade_lofts(name, fin, [(1.0, p["fin_material"])]):
            mesh.add_loft(loft)
    _add_nozzle(mesh, back, p)


def build_missile_rack(mesh: MeshData, p: dict) -> None:
    """ミサイルの発射台。原点 = 翼の下の台座に重なる上の面の中心。左右に並べた輪でミサイルを1発ずつ抱える."""
    drop, bar = p["drop"], p["bar_height"]
    mesh.add_loft(straight_box("block", "z", (0.0, 0.0, -drop - bar * 0.5), (0.0, 0.0, OVERLAP), (p["block_width"], p["block_length"], 0.0), p["body_material"], 0.05))
    mesh.add_loft(straight_box("bar", "x", (-p["slot_x"], 0.0, -drop - bar * 0.5), (p["slot_x"], 0.0, -drop - bar * 0.5),
                               (0.0, p["bar_length"], bar), p["body_material"], 0.04))
    wire = p["clamp_wire"]
    slot_z = -drop - bar * 0.5 - p["clamp_radius"]
    for index, x in enumerate((p["slot_x"], -p["slot_x"]), start=1):
        for part, y in (("front", -p["clamp_y"]), ("back", p["clamp_y"])):
            mesh.add_part(f"clamp{index}_{part}", *torus((x, y, slot_z), p["clamp_radius"], wire, wire * 1.6, "y", p["segments"], 8),
                          p["steel_material"], closed=True, smooth=True)
        # 2つの輪をつなぐ背骨。輪だけだと、撃った後に宙に浮いて見える
        mesh.add_loft(straight_box(f"rail{index}", "y", (x, -p["clamp_y"], slot_z + p["clamp_radius"]), (x, p["clamp_y"], slot_z + p["clamp_radius"]),
                                   (0.10, 0.0, wire * 2.0), p["body_material"], 0.02))
        mesh.points[f"{POINT_SLOT}{index}"] = (x, 0.0, slot_z)


def _add_tubes(mesh: MeshData, centers: list[tuple[float, float]], z: float, p: dict) -> None:
    """発射筒の口と、中に入れる弾の位置。centers は、z の高さから見た筒の (左右, 上下)."""
    radius, front, back = p["tube_radius"], -p["pod_length"] * 0.5, p["pod_length"] * 0.5
    lip = radius * 0.22
    for index, (x, height) in enumerate(centers, start=1):
        for side, y in (("front", front), ("back", back)):
            # 後ろも開けておく。追いかけるカメラからは後ろしか見えないので、塞ぐとただの筒に見える
            mesh.add_part(f"lip{index}_{side}", *torus((x, y, z + height), radius, lip, lip * 1.6, "y", p["segments"], 8),
                          p["steel_material"], closed=True, smooth=True)
            mesh.add_loft(straight_cylinder(f"hole{index}_{side}", "y", (x, y - 0.012, z + height), (x, y + 0.012, z + height),
                                            radius, p["hole_material"], p["segments"]))
        mesh.points[f"{POINT_SLOT}{index}"] = (x, front + p["slot_depth"], z + height)


def build_rocket_pod(mesh: MeshData, p: dict) -> None:
    """ロケットの発射筒。原点 = 翼の下の台座に重なる上の面の中心。丸い筒に4本の口を開け、頭をのぞかせる."""
    circle, radius, length = profile_round(p["segments"]), p["pod_radius"], p["pod_length"]
    z = -p["drop"] - radius
    mesh.add_loft(straight_box("block", "z", (0.0, 0.0, z), (0.0, 0.0, OVERLAP), (p["block_width"], p["block_length"], 0.0), p["body_material"], 0.05))

    def ring(y: float, scale: float) -> Section:
        return Section((0.0, y, z), (radius * 2.0 * scale, 0.0, radius * 2.0 * scale))

    half = length * 0.5
    mesh.add_loft(Loft("pod", "y", circle, [ring(-half, 0.86), ring(-half * 0.86, 1.0), ring(half * 0.86, 1.0), ring(half, 0.86)], p["body_material"]))
    for name, y in (("band_front", -half * 0.62), ("band_back", half * 0.44)):
        mesh.add_loft(Loft(name, "y", circle, [ring(y, 1.05), ring(y + p["band_width"], 1.05)], p["trim_material"]))
    reach = p["tube_offset"]
    _add_tubes(mesh, [(reach, reach), (-reach, reach), (reach, -reach), (-reach, -reach)], z, p)


def build_micro_pod(mesh: MeshData, p: dict) -> None:
    """マイクロミサイルの発射箱。原点はロケットの発射筒と同じ。角ばった箱に6つの口を並べ、数の多さを見せる."""
    width, height, length = p["pod_width"], p["pod_height"], p["pod_length"]
    z = -p["drop"] - height * 0.5
    mesh.add_loft(straight_box("block", "z", (0.0, 0.0, z), (0.0, 0.0, OVERLAP), (p["block_width"], p["block_length"], 0.0), p["body_material"], 0.05))
    mesh.add_loft(straight_box("pod", "y", (0.0, -length * 0.5, z), (0.0, length * 0.5, z), (width, 0.0, height), p["body_material"], 0.07))
    for name, y in (("band_front", -length * 0.34), ("band_back", length * 0.24)):
        mesh.add_loft(straight_box(name, "y", (0.0, y, z), (0.0, y + p["band_width"], z), (width + 0.05, 0.0, height + 0.05), p["trim_material"], 0.08))
    columns = (p["column_gap"], 0.0, -p["column_gap"])
    _add_tubes(mesh, [(x, row) for row in (p["row_gap"] * 0.5, -p["row_gap"] * 0.5) for x in columns], z, p)


# ----------------------------------------------------------------------
# 敵機
# ----------------------------------------------------------------------


def _add_eye(mesh: MeshData, p: dict) -> None:
    """光る目のような風防。どの敵にも付け、ひと目で敵の仲間だと分かるようにする."""
    eye = (0.0, p["eye_y"], p["eye_z"])
    eye_size = (p["eye_width"], p["eye_length"], p["eye_height"])
    mesh.add_loft(ellipsoid("eye", "y", eye, eye_size, p["glow_material"], p["segments"]))
    # 目の上にかぶさるまぶた。目より少し後ろ・上にずらし、前だけ目が見えるようにする
    mesh.add_loft(ellipsoid("brow", "y", (0.0, eye[1] + eye_size[1] * 0.34, eye[2] + eye_size[2] * 0.10),
                            (eye_size[0] * 1.14, eye_size[1] * 1.45, eye_size[2] * 1.12), p["dark_material"], p["segments"]))


def build_enemy_raider(mesh: MeshData, p: dict) -> None:
    """敵の高速機。原点 = 胴の中心。細長い鼻、後ろへ流れる三角の翼、左右のエンジンで、槍のように速く見せる."""
    _add_hull(mesh, p)
    _add_eye(mesh, p)
    colors = [(1.0 - p["tip_ratio"], p["body_material"]), (1.0, p["tip_material"])]
    for suffix, sign in SIDES:
        wing = Blade("x", sign, (sign * p["wing_root_x"], p["wing_y"], p["wing_z"]), p["wing_span"], p["wing_root_chord"], p["wing_tip_chord"],
                     p["wing_root_thick"], p["wing_tip_thick"], p["wing_sweep"], p["wing_rise"])
        canard = Blade("x", sign, (sign * p["canard_root_x"], p["canard_y"], p["canard_z"]), p["canard_span"], p["canard_root_chord"], p["canard_tip_chord"],
                       p["canard_thick"], p["canard_thick"] * 0.7, p["canard_sweep"], p["canard_rise"])
        for loft in blade_lofts(f"wing{suffix}", wing, colors) + blade_lofts(f"canard{suffix}", canard, [(1.0, p["tip_material"])]):
            mesh.add_loft(loft)
        _add_booster(mesh, suffix, (sign * p["booster_x"], p["booster_y"], p["booster_z"]), p["booster_radius"], p["booster_length"], p)
        mesh.points[POINT_WING_TIP + suffix] = wing.center(p["wing_span"])
        x, y, z = wing.center(p["gun_distance"])
        lead = y - wing.chord(p["gun_distance"]) * 0.5
        front = lead - p["gun_length"]
        mesh.add_loft(straight_cylinder(f"gun{suffix}", "y", (x, front, z), (x, lead + 0.40, z), p["gun_radius"], p["dark_material"], 12))
        mesh.points[POINT_MUZZLE + suffix] = (x, front, z)
    fin = Blade("z", 1.0, (0.0, p["fin_y"], p["fin_z"]), p["fin_height"], p["fin_root_chord"], p["fin_tip_chord"],
                p["fin_root_thick"], p["fin_tip_thick"], p["fin_sweep"])
    for loft in blade_lofts("fin", fin, colors):
        mesh.add_loft(loft)


def build_enemy_bomber(mesh: MeshData, p: dict) -> None:
    """敵の爆撃機。原点 = 胴の中心。太い胴、4つのエンジン、2枚の尾翼。胴の上と下に、砲台を載せる輪を付ける."""
    _add_hull(mesh, p)
    _add_eye(mesh, p)
    colors = [(1.0 - p["tip_ratio"], p["body_material"]), (1.0, p["dark_material"])]
    for suffix, sign in SIDES:
        wing = Blade("x", sign, (sign * p["wing_root_x"], p["wing_y"], p["wing_z"]), p["wing_span"], p["wing_root_chord"], p["wing_tip_chord"],
                     p["wing_root_thick"], p["wing_tip_thick"], p["wing_sweep"], p["wing_rise"])
        for loft in blade_lofts(f"wing{suffix}", wing, colors):
            mesh.add_loft(loft)
        for index, distance in enumerate((p["inner_engine"], p["outer_engine"]), start=1):
            x, y, z = wing.center(distance)
            front = y - wing.chord(distance) * 0.5 - p["booster_reach"]
            _add_booster(mesh, f"{suffix}{index}", (x, front, z), p["booster_radius"], p["booster_length"], p)
        mesh.points[POINT_WING_TIP + suffix] = wing.center(p["wing_span"])
        # 水平尾翼の先に立てた、2枚の垂直尾翼
        stabilizer = Blade("x", sign, (sign * p["stab_root_x"], p["stab_y"], p["stab_z"]), p["stab_span"], p["stab_root_chord"],
                           p["stab_tip_chord"], p["stab_root_thick"], p["stab_tip_thick"], p["stab_sweep"], p["stab_rise"])
        x, y, z = stabilizer.center(p["stab_span"] * 0.86)
        fin = Blade("z", 1.0, (x, y, z - p["fin_height"] * 0.25), p["fin_height"], p["fin_root_chord"], p["fin_tip_chord"],
                    p["fin_root_thick"], p["fin_tip_thick"], p["fin_sweep"])
        for loft in blade_lofts(f"stabilizer{suffix}", stabilizer, [(1.0, p["body_material"])]) + blade_lofts(f"fin{suffix}", fin, colors):
            mesh.add_loft(loft)
    # 後ろから追う相手なので、胴の後ろの切り口を丸く閉じる
    tail = (p["hull_width"] * p["tail_ratio"], p["tail_cap_length"], p["hull_height"] * p["tail_ratio"])
    mesh.add_loft(ellipsoid("tail_cap", "y", (0.0, p["hull_back"], 0.0), tail, p["dark_material"], p["segments"]))
    for name, sign in ((POINT_TURRET + "Top", 1.0), (POINT_TURRET + "Bottom", -1.0)):
        y = p["turret_y"]
        z = sign * (0.5 * p["hull_height"] * _hull_scale(y, p) - p["turret_sink"])
        mesh.add_part(f"ring{name}", *torus((0.0, y, z), p["turret_ring"], p["turret_ring"] * 0.22, p["turret_ring"] * 0.26, "z", p["segments"], 8),
                      p["dark_material"], closed=True, smooth=True)
        mesh.points[name] = (0.0, y, z)


def build_enemy_turret(mesh: MeshData, p: dict) -> None:
    """爆撃機に載せる砲台。原点 = 回る中心。丸い頭ごと回すので、下半分は胴に沈めてよい."""
    size = p["dome_radius"] * 2.0
    mesh.add_loft(ellipsoid("dome", "z", (0.0, 0.0, 0.0), (size, size, size), p["dark_material"], p["segments"], 12))
    mesh.add_loft(ellipsoid("eye", "y", (0.0, -p["dome_radius"] * 0.50, p["dome_radius"] * 0.80), (size * 0.34, size * 0.34, size * 0.26),
                            p["glow_material"], p["segments"], 8))
    front = -p["dome_radius"] - p["barrel_length"]
    # 水平に構えても胴に埋まらないよう、銃身は回る中心より上に付ける
    radius, z = p["barrel_radius"], p["barrel_z"]
    mesh.add_loft(straight_cylinder("barrel", "y", (0.0, front + radius, z), (0.0, 0.0, z), radius, p["body_material"], p["segments"]))
    wall = radius * 0.42
    mesh.add_part("brake", *torus((0.0, front + radius * 1.2, z), radius * 1.5 - wall, wall, radius * 1.2, "y", p["segments"], 12),
                  p["dark_material"], closed=True, smooth=True)
    mesh.points[POINT_MUZZLE] = (0.0, front, z)


def build_enemy_fighter(mesh: MeshData, p: dict) -> None:
    """敵の戦闘機。原点 = 胴の中心。光る目のような風防、垂れ下がった翼、外へ開いた2枚の尾翼で悪役に見せる."""
    _add_hull(mesh, p)
    _add_eye(mesh, p)
    colors = [(1.0 - p["tip_ratio"], p["body_material"]), (1.0, p["dark_material"])]
    for suffix, sign in SIDES:
        wing = Blade("x", sign, (sign * p["wing_root_x"], p["wing_y"], p["wing_z"]), p["wing_span"], p["wing_root_chord"], p["wing_tip_chord"],
                     p["wing_root_thick"], p["wing_tip_thick"], p["wing_sweep"], p["wing_rise"])
        fin = Blade("z", 1.0, (sign * p["fin_x"], p["fin_y"], p["fin_z"]), p["fin_height"], p["fin_root_chord"], p["fin_tip_chord"],
                    p["fin_root_thick"], p["fin_tip_thick"], p["fin_sweep"], sign * p["fin_splay"])
        for loft in blade_lofts(f"wing{suffix}", wing, colors) + blade_lofts(f"fin{suffix}", fin, colors):
            mesh.add_loft(loft)
        mesh.points[POINT_WING_TIP + suffix] = wing.center(p["wing_span"])
        x, y, z = wing.center(p["gun_distance"])
        lead = y - wing.chord(p["gun_distance"]) * 0.5
        front = lead - p["gun_length"]
        mesh.add_loft(straight_cylinder(f"gun{suffix}", "y", (x, front, z), (x, lead + 0.40, z), p["gun_radius"], p["dark_material"], 12))
        mesh.points[POINT_MUZZLE + suffix] = (x, front, z)
    _add_nozzle(mesh, p["hull_back"], p)


def build_enemy_transport(mesh: MeshData, p: dict) -> None:
    """金の輸送機。原点 = 胴の中心。はちきれそうに太った金色の胴を、短い翼と4つのエンジンで運ぶ."""
    _add_hull(mesh, p)
    _add_eye(mesh, p)
    colors = [(1.0 - p["tip_ratio"], p["body_material"]), (1.0, p["dark_material"])]
    for suffix, sign in SIDES:
        wing = Blade("x", sign, (sign * p["wing_root_x"], p["wing_y"], p["wing_z"]), p["wing_span"], p["wing_root_chord"], p["wing_tip_chord"],
                     p["wing_root_thick"], p["wing_tip_thick"], p["wing_sweep"], p["wing_rise"])
        for loft in blade_lofts(f"wing{suffix}", wing, colors):
            mesh.add_loft(loft)
        mesh.points[POINT_WING_TIP + suffix] = wing.center(p["wing_span"])
        for index, distance in enumerate((p["inner_engine"], p["outer_engine"]), start=1):
            x, y, z = wing.center(distance)
            _add_booster(mesh, f"{suffix}{index}", (x, y - wing.chord(distance) * 0.5 - p["booster_reach"], z - 0.3), p["booster_radius"], p["booster_length"], p)
        stabilizer = Blade("x", sign, (sign * p["stab_root_x"], p["stab_y"], p["stab_z"]), p["stab_span"], p["stab_root_chord"],
                           p["stab_tip_chord"], p["stab_root_thick"], p["stab_tip_thick"], p["stab_sweep"], p["stab_rise"])
        for loft in blade_lofts(f"stabilizer{suffix}", stabilizer, colors):
            mesh.add_loft(loft)
        # 胴の横に付けた、金貨の印。何を積んでいるかを見せる
        side = 0.5 * p["hull_width"] * _hull_scale(p["emblem_y"], p)
        center, size = (sign * (side - 0.18), p["emblem_y"], 0.1), p["emblem_size"]
        mesh.add_loft(straight_cylinder(f"emblem{suffix}", "x", (min(center[0], center[0] + sign * 0.42), center[1], center[2]), (max(center[0], center[0] + sign * 0.42), center[1], center[2]),
                                        size, p["dark_material"], 28))
        mesh.add_loft(straight_cylinder(f"emblem_face{suffix}", "x", (min(center[0], center[0] + sign * 0.54), center[1], center[2]), (max(center[0], center[0] + sign * 0.54), center[1], center[2]),
                                        size * 0.78, p["trim_material"], 28))
    fin = Blade("z", 1.0, (0.0, p["fin_y"], p["fin_z"]), p["fin_height"], p["fin_root_chord"], p["fin_tip_chord"], p["fin_root_thick"], p["fin_tip_thick"], p["fin_sweep"])
    for loft in blade_lofts("fin", fin, colors):
        mesh.add_loft(loft)
    # 積み荷の扉。後ろから追うと見える。撃たれると、ここから金貨がこぼれる
    tail = (p["hull_width"] * p["tail_ratio"], p["tail_cap_length"], p["hull_height"] * p["tail_ratio"])
    mesh.add_loft(ellipsoid("tail_cap", "y", (0.0, p["hull_back"], 0.0), tail, p["dark_material"], p["segments"]))
    mesh.add_loft(ellipsoid("hatch", "y", (0.0, p["hull_back"] + 0.35, -0.1), (tail[0] * 0.74, p["tail_cap_length"] * 0.84, tail[2] * 0.70), p["trim_material"], p["segments"]))
    mesh.points[POINT_CARGO] = (0.0, p["hull_back"] + p["tail_cap_length"] * 0.6, -0.4)


# ----------------------------------------------------------------------
# 型とモデル
# ----------------------------------------------------------------------

ARCHETYPES: dict[str, Archetype] = {
    "plane_body": Archetype(
        build=build_plane_body,
        label="プレイヤーの機体の本体",
        points={
            POINT_ENGINE: InsidePart("engine_mount"),
            POINT_ARMOR: InsidePart("hull"),
            POINT_MAIN_WEAPON + "L": InsidePart("main_mountL"),
            POINT_MAIN_WEAPON + "R": InsidePart("main_mountR"),
            POINT_SUB_WEAPON + "L": InsidePart("pylonL"),
            POINT_SUB_WEAPON + "R": InsidePart("pylonR"),
            **_pair(POINT_WING_TIP),
        },
        # 画面に1機しか出ないので、面数は小物より多く取る
        rules=(OriginInside("hull"), SizeRange("x", 5.0, 7.0), SizeRange("y", 4.0, 6.0), MaxFaces(4500)),
        defaults={
            "segments": 28,
            "body_material": "PlaneBody", "accent_material": "PlaneAccent", "trim_material": "PlaneTrim",
            "canopy_material": "PlaneCanopy", "dark_material": "PlaneDark",
            # 胴
            **PLANE_HULL,
            "nose_cap_y": -1.88, "tail_band_y": 1.30, "band_width": 0.15, "band_grow": 0.03, "mount_length": 0.08,
            # 風防と背中
            "canopy_y": -0.72, "canopy_z": 0.78, "canopy_width": 1.36, "canopy_length": 1.90, "canopy_height": 1.36,
            "frame_offset": 0.14, "frame_width": 0.12,
            "spine_y": 0.42, "spine_z": 0.62, "spine_width": 1.06, "spine_length": 2.60, "spine_height": 1.05,
            # 空気取り入れ口
            "intake_x": 1.08, "intake_z": -0.18, "intake_front": -0.85, "intake_back": 1.45, "intake_size": 0.86, "intake_lip": 0.09,
            # 主翼
            "wing_root_x": 0.80, "wing_y": 0.28, "wing_z": -0.12, "wing_span": 2.25, "wing_root_chord": 1.75, "wing_tip_chord": 1.20,
            "wing_sweep": 0.42, "wing_rise": 0.30, "wing_root_thick": 0.40, "wing_tip_thick": 0.30, "wing_tip_ratio": 0.22,
            "stripe_start": 1.05, "stripe_width": 0.24, "stripe_grow": 0.015,
            # 武器の台座
            "main_weapon_distance": 0.86, "main_mount_length": 0.12, "main_mount_radius": 0.19,
            "sub_weapon_distance": 1.17, "pylon_drop": 0.16,
            # 尾翼
            "tail_tip_ratio": 0.30,
            "stab_root_x": 0.45, "stab_y": 1.28, "stab_z": 0.20, "stab_span": 1.25, "stab_root_chord": 0.90, "stab_tip_chord": 0.66,
            "stab_root_thick": 0.26, "stab_tip_thick": 0.20, "stab_sweep": 0.32, "stab_rise": 0.14,
            "fin_y": 1.02, "fin_z": 0.60, "fin_height": 1.50, "fin_root_chord": 1.30, "fin_tip_chord": 0.84,
            "fin_root_thick": 0.34, "fin_tip_thick": 0.24, "fin_sweep": 0.60,
        },
    ),
    "plane_engine": Archetype(
        build=build_plane_engine,
        label="エンジン",
        points={POINT_EXHAUST: None},
        # 画面に1つしか出ないので、面数は小物より多く取る
        rules=(OriginInside("case"), SizeRange("y", 0.4, 2.0), MaxFaces(3000)),
        # adapter_radius と booster_x は、0 なら付けない
        defaults={
            "segments": 28,
            "case_material": "PlaneDark", "trim_material": "PlaneTrim", "nozzle_material": "PlaneSteel", "glow_material": "PlaneGlow",
            "case_radius": 0.76, "case_length": 0.50, "nozzle_radius": 0.72, "nozzle_wall": 0.13, "nozzle_depth": 0.42,
            "adapter_radius": 0.0,
            "booster_material": "PlaneBody", "booster_x": 0.0, "booster_z": -0.30, "booster_radius": 0.32, "booster_length": 0.85,
        },
    ),
    "plane_armor": Archetype(
        build=build_plane_armor,
        label="装甲",
        rules=(OriginInside("belly"), SizeRange("x", 1.5, 2.6), MaxFaces(3500)),
        # collar_width は、0 なら鼻の輪を付けない
        defaults={
            **PLANE_HULL,
            "segments": 28,
            "plate_material": "PlaneSteel", "trim_material": "PlaneTrim",
            "thickness": 0.10, "corner": 0.16, "bolt_size": 0.11,
            "side_angle": 27.0, "side_width": 0.66, "side_front": -1.30, "side_back": 0.70, "side_count": 1, "side_gap": 0.08,
            "belly_width": 1.30, "belly_front": -1.40, "belly_back": 1.00,
            "collar_front": -1.92, "collar_width": 0.0,
        },
    ),
    "machine_gun": Archetype(
        build=build_machine_gun,
        label="機関銃",
        points={POINT_MUZZLE: AtFront("-y")},
        rules=(OriginInside("receiver"), SizeRange("y", 0.8, 1.6), MaxFaces(400)),
        defaults={
            "segments": 16,
            "body_material": "PlaneDark", "trim_material": "PlaneTrim", "steel_material": "PlaneSteel",
            "body_length": 0.62, "body_width": 0.34, "body_height": 0.36, "drum_radius": 0.21,
            "barrel_length": 0.55, "barrel_radius": 0.085, "brake_length": 0.16,
        },
    ),
    "gatling": Archetype(
        build=build_gatling,
        label="ガトリング",
        points={POINT_MUZZLE: AtFront("-y")},
        rules=(OriginInside("housing"), SizeRange("y", 1.0, 1.8), MaxFaces(700)),
        defaults={
            "segments": 16,
            "body_material": "PlaneDark", "trim_material": "PlaneTrim", "steel_material": "PlaneSteel",
            "body_length": 0.58, "body_radius": 0.24, "drum_radius": 0.20,
            "barrel_count": 6, "barrel_length": 0.80, "barrel_radius": 0.052, "bundle_radius": 0.135, "ring_wire": 0.045,
        },
    ),
    "cannon": Archetype(
        build=build_cannon,
        label="機関砲",
        points={POINT_MUZZLE: AtFront("-y")},
        rules=(OriginInside("receiver"), SizeRange("y", 1.4, 2.4), MaxFaces(500)),
        defaults={
            "segments": 16,
            "body_material": "PlaneDark", "trim_material": "PlaneTrim", "steel_material": "PlaneSteel",
            "body_length": 0.74, "body_width": 0.44, "body_height": 0.46, "sleeve_length": 0.34, "sleeve_radius": 0.19,
            "barrel_length": 0.86, "barrel_radius": 0.125, "brake_length": 0.26, "brake_radius": 0.22,
        },
    ),
    "bullet": Archetype(
        build=build_bullet,
        label="弾",
        rules=(SizeRange("y", 0.5, 4.0), MaxFaces(60)),
        # 後ろから見ると点になるので、実物の比率より太く長くする
        defaults={"segments": 8, "glow_material": "ShotGlow", "width": 0.42, "length": 3.20},
    ),
    "missile": Archetype(
        build=build_missile,
        label="ミサイル",
        points={POINT_EXHAUST: InsidePart("nozzle")},
        # 画面に出るのは、吊るしてある4発と飛んでいる数発だけなので、弾ほど切り詰めない
        rules=(OriginInside("case"), SizeRange("y", 0.6, 2.0), MaxFaces(1100)),
        # 後ろ 10m から見て形が分かるよう、実物よりかなり太く、羽も大きくする
        defaults={
            "segments": 16,
            "case_material": "PlaneAccent", "nose_material": "PlaneBody", "trim_material": "PlaneBody", "fin_material": "PlaneTrim",
            "nozzle_material": "PlaneDark", "glow_material": "PlaneGlow",
            "radius": 0.16, "front": -0.78, "nose_length": 0.36, "back": 0.58, "band_y": 0.02, "band_width": 0.09,
            "fin_y": 0.38, "fin_span": 0.26, "fin_root_chord": 0.42, "fin_tip_chord": 0.26, "fin_thick": 0.07, "fin_sweep": 0.12,
            "nozzle_radius": 0.15, "nozzle_wall": 0.035, "nozzle_depth": 0.12,
        },
    ),
    "missile_rack": Archetype(
        build=build_missile_rack,
        label="ミサイルの発射台",
        points={POINT_SLOT + "1": InsidePart("clamp1_front", axes="xz"), POINT_SLOT + "2": InsidePart("clamp2_front", axes="xz")},
        rules=(OriginInside("block"), SizeRange("x", 0.6, 1.2), MaxFaces(900)),
        # clamp_radius は、ミサイルの半径より少しだけ大きくする
        defaults={
            "segments": 16,
            "body_material": "PlaneDark", "steel_material": "PlaneSteel",
            "drop": 0.08, "block_width": 0.18, "block_length": 0.50, "bar_length": 0.30, "bar_height": 0.09,
            "slot_x": 0.28, "clamp_radius": 0.175, "clamp_wire": 0.022, "clamp_y": 0.16,
        },
    ),
    "enemy_fighter": Archetype(
        build=build_enemy_fighter,
        label="敵の戦闘機",
        points={POINT_EXHAUST: None, POINT_MUZZLE + "L": InsidePart("gunL"), POINT_MUZZLE + "R": InsidePart("gunR"), **_pair(POINT_WING_TIP)},
        rules=(OriginInside("hull"), SizeRange("x", 5.0, 7.0), SizeRange("y", 4.0, 6.0), MaxFaces(2200)),
        defaults={
            "segments": 20,
            "body_material": "EnemyBody", "accent_material": "EnemyDark", "trim_material": "EnemyDark", "dark_material": "EnemyDark",
            "nozzle_material": "EnemyDark", "glow_material": "EnemyGlow",
            "hull_front": -2.70, "hull_fat_y": 0.00, "hull_back": 1.65,
            "hull_width": 1.80, "hull_height": 1.60, "tail_ratio": 0.68, "nose_roundness": 1.75,
            "nose_cap_y": -2.05, "tail_band_y": 1.25, "band_width": 0.16, "band_grow": 0.03,
            "eye_y": -1.05, "eye_z": 0.50, "eye_width": 1.10, "eye_length": 1.30, "eye_height": 0.80,
            "wing_root_x": 0.60, "wing_y": 0.35, "wing_z": 0.10, "wing_span": 2.25, "wing_root_chord": 1.90, "wing_tip_chord": 0.85,
            "wing_sweep": 1.05, "wing_rise": -0.45, "wing_root_thick": 0.36, "wing_tip_thick": 0.22, "tip_ratio": 0.30,
            "fin_x": 0.50, "fin_y": 1.00, "fin_z": 0.40, "fin_height": 1.20, "fin_root_chord": 1.05, "fin_tip_chord": 0.60,
            "fin_root_thick": 0.26, "fin_tip_thick": 0.18, "fin_sweep": 0.60, "fin_splay": 0.45,
            "gun_distance": 0.95, "gun_length": 0.35, "gun_radius": 0.10,
            "nozzle_radius": 0.60, "nozzle_wall": 0.12, "nozzle_depth": 0.36,
        },
    ),
    "rocket_pod": Archetype(
        build=build_rocket_pod,
        label="ロケットの発射筒",
        points={f"{POINT_SLOT}{i}": InsidePart("pod") for i in range(1, 5)},
        rules=(OriginInside("block"), SizeRange("y", 0.8, 1.4), MaxFaces(1600)),
        # tube_radius は、ロケットの半径より少しだけ大きくする。slot_depth は、口からロケットの中心までの奥行き
        defaults={
            "segments": 16,
            "body_material": "PlaneDark", "trim_material": "PlaneTrim", "steel_material": "PlaneSteel", "hole_material": "PlaneDark",
            "drop": 0.06, "block_width": 0.18, "block_length": 0.50, "pod_radius": 0.36, "pod_length": 1.10, "band_width": 0.10,
            "tube_radius": 0.115, "tube_offset": 0.155, "slot_depth": 0.42,
        },
    ),
    "micro_pod": Archetype(
        build=build_micro_pod,
        label="マイクロミサイルの発射箱",
        points={f"{POINT_SLOT}{i}": InsidePart("pod") for i in range(1, 7)},
        rules=(OriginInside("block"), SizeRange("x", 0.6, 1.1), MaxFaces(2200)),
        defaults={
            "segments": 14,
            "body_material": "PlaneAccent", "trim_material": "PlaneBody", "steel_material": "PlaneSteel", "hole_material": "PlaneDark",
            "drop": 0.06, "block_width": 0.20, "block_length": 0.50, "pod_width": 0.92, "pod_height": 0.62, "pod_length": 0.84, "band_width": 0.09,
            "tube_radius": 0.100, "column_gap": 0.285, "row_gap": 0.285, "slot_depth": 0.24,
        },
    ),
    "enemy_raider": Archetype(
        build=build_enemy_raider,
        label="敵の高速機",
        points={POINT_MUZZLE + "L": InsidePart("gunL"), POINT_MUZZLE + "R": InsidePart("gunR"), **_pair(POINT_EXHAUST), **_pair(POINT_WING_TIP)},
        rules=(OriginInside("hull"), SizeRange("x", 4.0, 6.0), SizeRange("y", 6.0, 8.0), MaxFaces(2600)),
        # 胴を暗い色にし、戦闘機(紫)と遠くからでも見分けられるようにする
        defaults={
            "segments": 16,
            "body_material": "EnemyDark", "accent_material": "EnemyBody", "trim_material": "EnemyGlow", "dark_material": "EnemyDark",
            "tip_material": "EnemyBody", "booster_material": "EnemyBody", "nozzle_material": "EnemyDark", "glow_material": "EnemyGlow",
            "hull_front": -3.90, "hull_fat_y": 0.40, "hull_back": 2.40,
            "hull_width": 1.44, "hull_height": 1.32, "tail_ratio": 0.60, "nose_roundness": 1.80,
            "nose_cap_y": -2.75, "tail_band_y": 1.95, "band_width": 0.12, "band_grow": 0.02,
            "eye_y": -1.35, "eye_z": 0.42, "eye_width": 0.84, "eye_length": 1.70, "eye_height": 0.60,
            "wing_root_x": 0.35, "wing_y": 0.75, "wing_z": 0.00, "wing_span": 2.10, "wing_root_chord": 3.00, "wing_tip_chord": 0.70,
            "wing_sweep": 1.70, "wing_rise": 0.10, "wing_root_thick": 0.32, "wing_tip_thick": 0.18, "tip_ratio": 0.34,
            "canard_root_x": 0.25, "canard_y": -2.05, "canard_z": 0.02, "canard_span": 0.80, "canard_root_chord": 0.80, "canard_tip_chord": 0.38,
            "canard_thick": 0.16, "canard_sweep": 0.55, "canard_rise": -0.10,
            "fin_y": 1.55, "fin_z": 0.35, "fin_height": 1.15, "fin_root_chord": 1.50, "fin_tip_chord": 0.60,
            "fin_root_thick": 0.24, "fin_tip_thick": 0.16, "fin_sweep": 0.95,
            "booster_x": 0.72, "booster_y": 0.10, "booster_z": -0.18, "booster_radius": 0.40, "booster_length": 2.50,
            "gun_distance": 1.25, "gun_length": 0.45, "gun_radius": 0.08,
        },
    ),
    "enemy_bomber": Archetype(
        build=build_enemy_bomber,
        label="敵の爆撃機",
        points={
            POINT_TURRET + "Top": None, POINT_TURRET + "Bottom": None, **_pair(POINT_WING_TIP),
            **{f"{POINT_EXHAUST}{suffix}{index}": None for suffix, _ in SIDES for index in (1, 2)},
        },
        # 同時に出るのは1〜2機だけ。近くまで寄って撃つ相手なので、面数を多めに取る
        rules=(OriginInside("hull"), SizeRange("x", 13.0, 17.0), SizeRange("y", 9.0, 13.0), MaxFaces(5200)),
        defaults={
            "segments": 20,
            "body_material": "EnemyBody", "accent_material": "EnemyDark", "trim_material": "EnemyDark", "dark_material": "EnemyDark",
            "booster_material": "EnemyDark", "nozzle_material": "EnemyBody", "glow_material": "EnemyGlow",
            "hull_front": -5.20, "hull_fat_y": -1.20, "hull_back": 5.00,
            "hull_width": 3.60, "hull_height": 3.30, "tail_ratio": 0.42, "nose_roundness": 2.3,
            "nose_cap_y": -4.40, "tail_band_y": 2.60, "band_width": 0.36, "band_grow": 0.05, "tail_cap_length": 1.60,
            "eye_y": -3.55, "eye_z": 0.95, "eye_width": 2.30, "eye_length": 2.40, "eye_height": 1.40,
            "wing_root_x": 1.10, "wing_y": -0.60, "wing_z": 0.30, "wing_span": 6.40, "wing_root_chord": 3.60, "wing_tip_chord": 1.90,
            "wing_sweep": 0.90, "wing_rise": 0.30, "wing_root_thick": 0.90, "wing_tip_thick": 0.50, "tip_ratio": 0.20,
            "inner_engine": 1.90, "outer_engine": 4.10, "booster_reach": 0.70, "booster_radius": 0.62, "booster_length": 3.30,
            "stab_root_x": 0.40, "stab_y": 4.20, "stab_z": 0.45, "stab_span": 2.60, "stab_root_chord": 1.90, "stab_tip_chord": 1.50,
            "stab_root_thick": 0.46, "stab_tip_thick": 0.36, "stab_sweep": 0.30, "stab_rise": 0.10,
            "fin_height": 2.40, "fin_root_chord": 2.00, "fin_tip_chord": 1.20, "fin_root_thick": 0.40, "fin_tip_thick": 0.30, "fin_sweep": 0.60,
            "turret_y": 0.60, "turret_ring": 0.86, "turret_sink": 0.10,
        },
    ),
    "enemy_turret": Archetype(
        build=build_enemy_turret,
        label="爆撃機の砲台",
        points={POINT_MUZZLE: AtFront("-y")},
        rules=(OriginInside("dome"), SizeRange("y", 1.8, 3.2), MaxFaces(900)),
        defaults={
            "segments": 20,
            "body_material": "EnemyBody", "dark_material": "EnemyDark", "glow_material": "EnemyGlow",
            "dome_radius": 0.78, "barrel_length": 0.95, "barrel_radius": 0.17, "barrel_z": 0.36,
        },
    ),
    "enemy_transport": Archetype(
        build=build_enemy_transport,
        label="金の輸送機",
        points={
            POINT_CARGO: None, **_pair(POINT_WING_TIP),
            **{f"{POINT_EXHAUST}{suffix}{index}": None for suffix, _ in SIDES for index in (1, 2)},
        },
        # 1機だけ出る主役なので、面数を多めに取る
        rules=(OriginInside("hull"), SizeRange("x", 20.0, 27.0), SizeRange("y", 17.0, 23.0), MaxFaces(6800)),
        defaults={
            "segments": 28,
            "body_material": "GoldBody", "accent_material": "GoldBody", "trim_material": "PlaneTrim", "dark_material": "EnemyBody",
            "booster_material": "EnemyBody", "nozzle_material": "EnemyDark", "glow_material": "EnemyGlow",
            "hull_front": -9.0, "hull_fat_y": 0.6, "hull_back": 8.4,
            "hull_width": 8.4, "hull_height": 8.0, "tail_ratio": 0.46, "nose_roundness": 2.5,
            "nose_cap_y": -7.4, "tail_band_y": 5.2, "band_width": 0.62, "band_grow": 0.10, "tail_cap_length": 2.6,
            "eye_y": -6.1, "eye_z": 2.3, "eye_width": 4.4, "eye_length": 4.4, "eye_height": 2.6,
            "wing_root_x": 2.6, "wing_y": -0.6, "wing_z": 2.2, "wing_span": 9.6, "wing_root_chord": 5.4, "wing_tip_chord": 3.4,
            "wing_sweep": 0.8, "wing_rise": 0.8, "wing_root_thick": 1.35, "wing_tip_thick": 0.85, "tip_ratio": 0.18,
            "inner_engine": 3.2, "outer_engine": 6.6, "booster_reach": 1.1, "booster_radius": 1.05, "booster_length": 5.4,
            "stab_root_x": 0.8, "stab_y": 7.4, "stab_z": 1.6, "stab_span": 4.6, "stab_root_chord": 3.0, "stab_tip_chord": 2.2,
            "stab_root_thick": 0.80, "stab_tip_thick": 0.60, "stab_sweep": 0.7, "stab_rise": 0.4,
            "fin_y": 6.6, "fin_z": 2.0, "fin_height": 5.6, "fin_root_chord": 4.6, "fin_tip_chord": 2.8, "fin_root_thick": 0.90, "fin_tip_thick": 0.65, "fin_sweep": 2.0,
            "emblem_y": 0.8, "emblem_size": 1.75,
        },
    ),
    **SCENERY_ARCHETYPES,
    **EFFECT_ARCHETYPES,
    **EVENT_ARCHETYPES,
}

MODELS: dict[str, ModelDef] = {
    "Plane_Body01": ModelDef("plane_body", label="プレイヤーの機体の本体"),
    "Plane_EngineStandard": ModelDef("plane_engine", label="標準エンジン"),
    "Weapon_MachineGun": ModelDef("machine_gun", label="機関銃"),
    "Shot_Bullet": ModelDef("bullet", label="機関銃の弾"),
    "Enemy_Fighter01": ModelDef("enemy_fighter", label="敵の戦闘機"),
    "Weapon_MissileRack": ModelDef("missile_rack", label="ミサイルの発射台"),
    "Shot_Missile": ModelDef("missile", label="誘導ミサイル"),
    "Plane_EngineSmall": ModelDef("plane_engine", label="小型エンジン", params={
        "case_radius": 0.50, "case_length": 0.34, "adapter_radius": 0.68, "nozzle_radius": 0.46, "nozzle_wall": 0.10, "nozzle_depth": 0.30,
    }),
    "Plane_EngineLarge": ModelDef("plane_engine", label="大型エンジン", points=tuple(_pair(POINT_EXHAUST)), params={
        "case_radius": 0.88, "case_length": 0.62, "nozzle_radius": 0.84, "nozzle_wall": 0.16, "nozzle_depth": 0.52, "booster_x": 1.05,
    }),
    "Plane_ArmorStandard": ModelDef("plane_armor", label="標準の装甲"),
    "Plane_ArmorHeavy": ModelDef("plane_armor", label="重装甲", params={
        "thickness": 0.17, "side_width": 0.80, "side_front": -1.35, "side_back": 0.95, "side_count": 2, "bolt_size": 0.14,
        "belly_width": 1.60, "belly_back": 1.20, "collar_width": 0.42,
    }),
    "Weapon_Gatling": ModelDef("gatling", label="ガトリング"),
    "Weapon_Cannon": ModelDef("cannon", label="機関砲"),
    "Weapon_RocketPod": ModelDef("rocket_pod", label="ロケットの発射筒"),
    "Weapon_MicroPod": ModelDef("micro_pod", label="マイクロミサイルの発射箱"),
    # 発射筒の口から頭がのぞくので、誘導ミサイルと見分けられるよう頭の色を変える
    "Shot_Rocket": ModelDef("missile", label="ロケット", params={
        "case_material": "PlaneSteel", "nose_material": "PlaneTrim", "trim_material": "PlaneBody", "fin_material": "PlaneDark",
        "radius": 0.105, "front": -0.58, "nose_length": 0.30, "back": 0.44, "band_y": 0.02, "band_width": 0.07,
        "fin_y": 0.32, "fin_span": 0.10, "fin_root_chord": 0.30, "fin_tip_chord": 0.20, "fin_thick": 0.05, "fin_sweep": 0.08,
        "nozzle_radius": 0.095, "nozzle_wall": 0.024, "nozzle_depth": 0.09,
    }),
    # 左右で12発も積むので、分割を減らす
    "Shot_MicroMissile": ModelDef("missile", label="マイクロミサイル", params={
        "segments": 12, "radius": 0.090, "front": -0.36, "nose_length": 0.20, "back": 0.28, "band_y": 0.02, "band_width": 0.05,
        "fin_y": 0.18, "fin_span": 0.09, "fin_root_chord": 0.22, "fin_tip_chord": 0.14, "fin_thick": 0.045, "fin_sweep": 0.06,
        "nozzle_radius": 0.082, "nozzle_wall": 0.020, "nozzle_depth": 0.07,
    }),
    "Enemy_Raider01": ModelDef("enemy_raider", label="敵の高速機"),
    "Enemy_Bomber01": ModelDef("enemy_bomber", label="敵の爆撃機"),
    "Enemy_Turret01": ModelDef("enemy_turret", label="爆撃機の砲台"),
    # 群れで飛ぶ小型機。胴を寸詰まりにし、翼を短くして、戦闘機より弱そうに見せる
    "Enemy_Scout01": ModelDef("enemy_fighter", label="大編隊の小型機", params={
        "segments": 16, "accent_material": "EnemyGlow", "dark_material": "EnemyBody", "body_material": "EnemyLight", "trim_material": "EnemyDark",
        "hull_front": -2.20, "hull_back": 1.50, "hull_width": 2.10, "hull_height": 1.95, "nose_roundness": 2.4, "nose_cap_y": -1.72, "tail_band_y": 1.05,
        "eye_y": -0.90, "eye_z": 0.62, "eye_width": 1.36, "eye_length": 1.40, "eye_height": 0.96,
        "wing_span": 1.95, "wing_root_chord": 1.55, "wing_tip_chord": 1.05, "wing_sweep": 0.35, "wing_rise": 0.35,
        "fin_height": 0.95, "fin_splay": 0.20, "gun_length": 0.15,
    }),
    # 黒と金。戦闘機より大きく、翼を広く、尾翼を高くして、親玉に見せる
    "Enemy_Ace01": ModelDef("enemy_fighter", label="エース機(黒い稲妻)", params={
        "segments": 22, "body_material": "AceBlack", "dark_material": "GoldBody", "accent_material": "GoldBody", "trim_material": "GoldBody", "nozzle_material": "AceBlack", "glow_material": "AceGlow",
        "hull_front": -2.95, "hull_back": 2.00, "nose_roundness": 1.60, "nose_cap_y": -2.30, "tail_band_y": 1.55,
        "wing_span": 2.75, "wing_root_chord": 2.30, "wing_tip_chord": 0.80, "wing_sweep": 1.55, "wing_rise": -0.55, "tip_ratio": 0.26,
        "fin_y": 1.25, "fin_height": 1.60, "fin_root_chord": 1.30, "fin_sweep": 0.85, "fin_splay": 0.65, "gun_distance": 1.15, "gun_length": 0.60, "gun_radius": 0.13,
    }),
    "Enemy_Ace02": ModelDef("enemy_raider", label="エース機(青い流星)", params={
        "segments": 16, "body_material": "AceBlue", "accent_material": "AceWhite", "trim_material": "AceWhite", "dark_material": "AceBlue", "tip_material": "AceWhite",
        "booster_material": "AceWhite", "nozzle_material": "AceBlue", "glow_material": "AceGlow",
        "wing_span": 2.45, "wing_root_chord": 3.30, "wing_sweep": 2.00, "fin_height": 1.55, "canard_span": 1.05, "gun_radius": 0.11,
    }),
    "Enemy_Transport01": ModelDef("enemy_transport", label="金の輸送機"),
    **SCENERY_MODELS,
    **EFFECT_MODELS,
    **EVENT_MODELS,
}

# パーツを組んだ姿(プレビューだけ。FBX にはしない)
ASSEMBLIES: dict[str, AssemblyDef] = {
    "Set_Standard": AssemblyDef("Plane_Body01", label="標準の組み合わせ", parts={
        POINT_ENGINE: "Plane_EngineStandard",
        POINT_MAIN_WEAPON + "L": "Weapon_MachineGun",
        POINT_MAIN_WEAPON + "R": "Weapon_MachineGun",
        POINT_SUB_WEAPON + "L": "Weapon_MissileRack",
        POINT_SUB_WEAPON + "R": "Weapon_MissileRack",
    }),
    "Set_Light": AssemblyDef("Plane_Body01", label="いちばん軽い組み合わせ", parts={
        POINT_ENGINE: "Plane_EngineSmall",
        POINT_MAIN_WEAPON + "L": "Weapon_MachineGun",
        POINT_MAIN_WEAPON + "R": "Weapon_MachineGun",
        POINT_SUB_WEAPON + "L": "Weapon_MissileRack",
        POINT_SUB_WEAPON + "R": "Weapon_MissileRack",
    }),
    "Set_Gatling": AssemblyDef("Plane_Body01", label="標準の装甲とガトリング", parts={
        POINT_ENGINE: "Plane_EngineStandard",
        POINT_ARMOR: "Plane_ArmorStandard",
        POINT_MAIN_WEAPON + "L": "Weapon_Gatling",
        POINT_MAIN_WEAPON + "R": "Weapon_Gatling",
        POINT_SUB_WEAPON + "L": "Weapon_MissileRack",
        POINT_SUB_WEAPON + "R": "Weapon_MissileRack",
    }),
    "Set_Heavy": AssemblyDef("Plane_Body01", label="いちばん重い組み合わせ", parts={
        POINT_ENGINE: "Plane_EngineLarge",
        POINT_ARMOR: "Plane_ArmorHeavy",
        POINT_MAIN_WEAPON + "L": "Weapon_Cannon",
        POINT_MAIN_WEAPON + "R": "Weapon_Cannon",
        POINT_SUB_WEAPON + "L": "Weapon_MissileRack",
        POINT_SUB_WEAPON + "R": "Weapon_MissileRack",
    }),
    "Set_MissileRack": AssemblyDef("Weapon_MissileRack", label="ミサイルを積んだ発射台", parts={
        POINT_SLOT + "1": "Shot_Missile", POINT_SLOT + "2": "Shot_Missile",
    }),
    "Set_RocketPod": AssemblyDef("Weapon_RocketPod", label="ロケットを積んだ発射筒", parts={
        f"{POINT_SLOT}{i}": "Shot_Rocket" for i in range(1, 5)
    }),
    "Set_MicroPod": AssemblyDef("Weapon_MicroPod", label="マイクロミサイルを積んだ発射箱", parts={
        f"{POINT_SLOT}{i}": "Shot_MicroMissile" for i in range(1, 7)
    }),
    "Set_Rocket": AssemblyDef("Plane_Body01", label="軽いエンジンとロケット", parts={
        POINT_ENGINE: "Plane_EngineSmall",
        POINT_MAIN_WEAPON + "L": "Weapon_MachineGun",
        POINT_MAIN_WEAPON + "R": "Weapon_MachineGun",
        POINT_SUB_WEAPON + "L": "Weapon_RocketPod",
        POINT_SUB_WEAPON + "R": "Weapon_RocketPod",
    }),
    "Set_Micro": AssemblyDef("Plane_Body01", label="標準エンジンとマイクロミサイル", parts={
        POINT_ENGINE: "Plane_EngineStandard",
        POINT_MAIN_WEAPON + "L": "Weapon_MachineGun",
        POINT_MAIN_WEAPON + "R": "Weapon_MachineGun",
        POINT_SUB_WEAPON + "L": "Weapon_MicroPod",
        POINT_SUB_WEAPON + "R": "Weapon_MicroPod",
    }),
    "Set_Whale": AssemblyDef("Whale_Body01", label="空クジラ", parts={"Tail": "Whale_Tail01", "FinL": "Whale_FinL", "FinR": "Whale_FinR"}),
    "Set_Bomber": AssemblyDef("Enemy_Bomber01", label="砲台を載せた爆撃機", parts={POINT_TURRET + "Top": "Enemy_Turret01"}),
}
