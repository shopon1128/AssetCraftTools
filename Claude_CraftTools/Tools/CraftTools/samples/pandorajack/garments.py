"""実例: PandoraJack の古代ギリシャ風の服(キトン・腿の裾・袖・たすき・帯・サンダル)の作り方。服の型 "kiton" の組み立て関数.

出典: PandoraJack の Tools/AssetGen/character/cloth_mesh.py(2026-10-07 移植)。
部品の作り方は元のまま。共通の部品(最低の厚み・断面の展開・筒・帯・ウェイトの展開・鏡映)は character.cloth_parts を使う。

## 座るので、裾は脚ごとに分ける
キトン(一枚布の衣)は本来は膝丈だが、胴から垂らした裾は腰(Hips)に追従させるしかなく、
**座って腿が前へ出ると腿が裾を突き抜ける**(SOLDUSK の外套で確認済みの問題)。
そこで胴の裾は腰のすぐ下で止め、そこから下は**左右の腿に1本ずつ巻く筒**にして、それぞれ腿のボーンに追従させる。

**bpy は使わない**(character/body.py と同じ方針)。
"""

from __future__ import annotations

import math

from character_api import (
    ROUND_FOOT,
    ROUND_LIMB,
    ROUND_TORSO,
    SEG,
    SKIN_GAP,
    BodyData,
    ColorSlot,
    SharedSlot,
    Vec3,
    Weights,
    add_piece,
    arm_section,
    arm_weight,
    body_landmarks,
    leg_section,
    new_garment,
    slot_index,
    torso_section,
    torso_weight,
)
from character_api import loop as _loop
from character_api import min_offset as _min_offset
from character_api import mirror as _mirror
from character_api import ring_points as _ring_points
from character_api import superellipse as _superellipse
from character_api import tube as _tube
from character_api import with_caps as _with_caps

# 帯状の部品(たすき・帯)の内側の厚み(m)。帯を閉じた立体にするための裏面
BAND_INNER_GAP: float = 0.006

# 縦方向の分割数
TUNIC_LEVELS: int = 7
SKIRT_LEVELS: int = 4
SLEEVE_LEVELS: int = 3

# 材質スロット。character_defs.py の服の型はこれをそのまま使う(並びの出どころを1つにする)。
# 革と金は小物と共有する(project_defs.py の MATERIALS)
KITON_SLOTS = (ColorSlot("fabric"), ColorSlot("sash"), SharedSlot("Leather"), SharedSlot("Gold"))
MATERIAL_FABRIC: int = slot_index(KITON_SLOTS, "fabric")    # キトン(プレイヤーの色)
MATERIAL_SASH: int = slot_index(KITON_SLOTS, "sash")        # たすき
MATERIAL_LEATHER: int = slot_index(KITON_SLOTS, "Leather")  # サンダル
MATERIAL_GOLD: int = slot_index(KITON_SLOTS, "Gold")        # 帯

Built = tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]

# 胴は素体と同じウェイトの表を使う(服だけ取り残されないように)
_torso_weight = torso_weight
_arm_weight = arm_weight


# ----------------------------------------------------------------------
# 部品
# ----------------------------------------------------------------------

def _tunic(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """胴のキトン。腰のすぐ下で止める(そこから下は _skirt が腿ごとに受け持つ)。"""
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    bottom_z = d["hip_z"] + c["tunic_bottom"]
    top_z = d["hip_z"] + d["torso_h"] * c["tunic_top"]
    bottom_cy = torso_section(p, d, 0.0)[2]

    for level in range(TUNIC_LEVELS):
        s = level / (TUNIC_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s
        # 胴より下には断面が無いので、腰の底(t=0)の断面をそのまま下へ伸ばす
        t = max((z - d["hip_z"]) / max(d["torso_h"], 1.0e-9), 0.0)
        rx, ry, cy, _ = torso_section(p, d, min(t, 1.0))
        offset = max(c["tunic_thickness"], _min_offset(max(rx, ry)))
        flare = 1.0 + (c["tunic_flare"] - 1.0) * max(0.0, 1.0 - s * 3.0)
        rings.append(_ring_points((0.0, cy, z), rx * flare + offset, ry * flare + offset,
                                  ROUND_TORSO, "z"))
        weights.append(_torso_weight(t))

    # 襟。首のまわりを少し立ち上げて、肩の線を丸める
    rx, ry, cy, _ = torso_section(p, d, 1.0)
    offset = max(c["tunic_thickness"], _min_offset(max(rx, ry)))
    collar_z = top_z + c["collar_rise"]
    rings.append(_ring_points((0.0, cy, collar_z), rx * 0.72 + offset, ry * 0.72 + offset,
                              ROUND_TORSO, "z"))
    weights.append((("Chest", 0.4), ("Neck", 0.6)))

    built = _tube(rings, (0.0, bottom_cy, bottom_z), (0.0, cy, collar_z))
    return _with_caps(built, weights)


def _skirt(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の腿の裾。股から膝の手前まで。腿のボーンに追従するので、座っても突き抜けない。"""
    x = d["leg_x"]
    top_z = d["hip_z"] + d["torso_h"] * 0.05    # 素体の脚の最上段と同じ高さ
    bottom_z = d["knee_z"] + (d["hip_z"] - d["knee_z"]) * c["skirt_bottom"]

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(SKIRT_LEVELS):
        s = level / (SKIRT_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s
        rx, ry = leg_section(p, d, z)
        offset = max(c["skirt_thickness"], _min_offset(max(rx, ry)))
        # 裾(s=0)ほど広げる。真っ直ぐだとズボンに見える
        flare = 1.0 + (c["skirt_flare"] - 1.0) * (1.0 - s)
        rings.append(_ring_points((x, 0.0, z), rx * flare + offset, ry * flare + offset,
                                  ROUND_LIMB, "z"))
        weights.append((("LeftUpperLeg", 0.7), ("Hips", 0.3)) if level == SKIRT_LEVELS - 1
                       else (("LeftUpperLeg", 1.0),))

    return _with_caps(_tube(rings, (x, 0.0, bottom_z), (x, 0.0, top_z)), weights)


def _sleeve(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の短い袖。肩を覆う程度。"""
    start_x = d["shoulder_w"] * 0.5 * 0.78
    end_x = d["shoulder_w"] * 0.5 + (d["hand_end_x"] - d["shoulder_w"] * 0.5) * c["sleeve_end"]

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(SLEEVE_LEVELS):
        s = level / (SLEEVE_LEVELS - 1)
        x = start_x + (end_x - start_x) * s
        ra, rb = arm_section(p, d, x)
        offset = max(c["sleeve_thickness"], _min_offset(max(ra, rb)))
        flare = 1.0 + (c["cuff_flare"] - 1.0) * s
        rings.append(_ring_points((x, 0.0, d["arm_z"]), ra * flare + offset, rb * flare + offset,
                                  ROUND_LIMB, "x"))
        weights.append(_arm_weight(x, d))

    built = _tube(rings, (rings[0][0][0], 0.0, d["arm_z"]), (rings[-1][0][0], 0.0, d["arm_z"]))
    return _with_caps(built, weights)


def _band(c: dict[str, float], p: dict[str, float], d: dict[str, float],
          a_center: float, a_tilt: float, a_width: float, a_thickness: float) -> Built:
    """胴に巻く帯。中心の高さを左右で傾けられる(たすき)。

    高さは胴の割合 t で持ち、角度ごとに素体の断面をなぞる。外側の面と内側の面を
    縁でつないで閉じた帯にする(_loop)。内側の面もキトンより外に出す。
    """
    tunic_offset = c["tunic_thickness"]

    def edge(a_dt: float, a_extra: float) -> tuple[list[Vec3], list[Weights]]:
        points: list[Vec3] = []
        weights: list[Weights] = []
        for i in range(SEG):
            angle = 2.0 * math.pi * i / SEG
            # +X(キャラクターの左)で高く、-X で低くする
            t = a_center + a_tilt * 0.5 * math.cos(angle) + a_dt
            rx, ry, cy, z = torso_section(p, d, t)
            offset = max(a_extra, _min_offset(max(rx, ry)) + (a_extra - tunic_offset))
            u, v = _superellipse(angle, ROUND_TORSO)
            points.append(((rx + offset) * u, cy + (ry + offset) * v, z))
            weights.append(_torso_weight(t))
        return points, weights

    inner = max(a_thickness - BAND_INNER_GAP, tunic_offset + SKIN_GAP)
    half = a_width * 0.5
    rings_weights = [edge(-half, a_thickness), edge(half, a_thickness),
                     edge(half, inner), edge(-half, inner)]
    verts, faces = _loop([ring for ring, _ in rings_weights])
    per_vertex = [w for _, ring_weights in rings_weights for w in ring_weights]
    return verts, faces, per_vertex


def _sandal(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左のサンダル。足を包み、紐を脛の途中まで巻き上げた形(SOLDUSK のブーツを低くしたもの)。"""
    x = d["leg_x"]
    half_w = d["foot_w"] * 0.5
    half_len = d["foot_len"] * 0.5
    height = d["foot_h"]
    top_z = d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * c["sandal_top"]
    offset = c["sandal_thickness"] + _min_offset(half_w)

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for z, cy, wx, wy in ((0.0, -d["foot_len"] * 0.16, 0.92, 0.98),
                          (height * 0.60, -d["foot_len"] * 0.13, 1.00, 0.95),
                          (height * 1.10, -d["foot_len"] * 0.02, 0.82, 0.62)):
        rings.append(_ring_points((x, cy, z), half_w * wx + offset, half_len * wy + offset,
                                  ROUND_FOOT, "z"))
        weights.append((("LeftFoot", 1.0),))

    rx, ry = leg_section(p, d, top_z)
    shaft = max(c["sandal_thickness"], _min_offset(max(rx, ry)))
    rings.append(_ring_points((x, 0.0, top_z), rx * c["sandal_flare"] + shaft,
                              ry * c["sandal_flare"] + shaft, ROUND_LIMB, "z"))
    weights.append((("LeftFoot", 0.3), ("LeftLowerLeg", 0.7)))

    built = _tube(rings, (x, -d["foot_len"] * 0.16, -offset * 0.4), (x, 0.0, top_z))
    return _with_caps(built, weights)


# ----------------------------------------------------------------------
# 全体
# ----------------------------------------------------------------------

def build_kiton(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """服1着ぶんのメッシュを組み立てる(服の型 "kiton" の組み立て関数).

    c は服の寸法(型の既定値 + 差分)、body_params は素体の寸法(体格バリアントを含む)。
    材質の番号は服の型の slots の順(0 = キトン、1 = たすき、2 = サンダル、3 = 帯)。
    """
    d = body_landmarks(body_params)
    cloth = new_garment(d)
    a_params = body_params

    add_piece(cloth, "Tunic", _tunic(c, a_params, d), MATERIAL_FABRIC)
    add_piece(cloth, "Sash", _band(c, a_params, d, c["sash_center"], c["sash_tilt"], c["sash_width"],
                                   c["sash_thickness"]), MATERIAL_SASH)
    add_piece(cloth, "Belt", _band(c, a_params, d, c["belt_center"], 0.0, c["belt_width"],
                                   c["belt_thickness"]), MATERIAL_GOLD)

    for name, built, material in (("Skirt", _skirt(c, a_params, d), MATERIAL_FABRIC),
                                  ("Sleeve", _sleeve(c, a_params, d), MATERIAL_FABRIC),
                                  ("Sandal", _sandal(c, a_params, d), MATERIAL_LEATHER)):
        add_piece(cloth, f"{name}_L", built, material)
        add_piece(cloth, f"{name}_R", _mirror(*built), material)
    return cloth
