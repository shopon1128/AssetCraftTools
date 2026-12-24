"""実例: SOLDUSK の軍服(上着・袖・ズボン・ブーツ)の作り方。服の型 "military" の組み立て関数.

出典: SOLDUSK の Tools/ModelGen/cloth_mesh.py(2026-10-07 移植)。
部品の作り方は元のまま。ただし上着の段数だけ 7 → 9 に増やした(太い体格で肩の脇が出ていたため。JACKET_LEVELS のコメント)。共通の部品(最低の厚み・断面の展開・筒・鏡映)は character.cloth_parts を使う。
胴のウェイトの決め方(_torso_weight)は SOLDUSK 独自の段階的な表で、PandoraJack(素体の表を参照)とは違う。

**bpy は使わない**(character/body.py と同じ方針)。

## 素体をなぞる

上着とズボンは `torso_section()` / `leg_section()` / `arm_section()`(character_api)が返す
**素体の断面**を基準にし、そこから外へオフセットして作る。

服が独自の寸法を持っていると、体格キー(Heavy など)で体が膨らんだときに
**体が服を突き抜ける**。素体の断面をなぞっていれば自動で追従する。

## 服にも体格キーが要る

服は素体とは別メッシュなので、ブレンドシェイプも別に必要になる。
`build()` を違う体格パラメータで呼べば、**頂点数も並び順も同じ別の形**が得られる
(素体とまったく同じ仕組み)。
"""

from __future__ import annotations

from character_api import (
    ROUND_FOOT,
    ROUND_LIMB,
    ROUND_TORSO,
    BodyData,
    ColorSlot,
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
    with_caps,
)
from character_api import min_offset as _min_offset
from character_api import mirror as _mirror
from character_api import ring_points as _ring_points
from character_api import tube as _tube

# 縦方向の分割数。
#
# 上着は元の 7 段だと、太い体格(Heavy・Muscular)で肩の脇の膨らみをリングのあいだで拾えず、体が斜め前後に突き抜けた
# (このツールに移してから、縦の辺の途中まで比べる検査で見つけた)。9 段で全部の服・体格の覆いが正になる。
# 11 段以上にすると裾のリングの位置が変わり、痩せ型(Gaunt)で脚が裾を突き抜けるので増やしすぎない
JACKET_LEVELS: int = 9
SLEEVE_LEVELS: int = 4
TROUSER_LEVELS: int = 6

# 材質スロット。character_defs.py の服の型はこれをそのまま使う(並びの出どころを1つにする)。
#
# 生地とブーツを分けるのは、**同じ色だと足元が埋もれて軍服に見えない**ため。
# 色を分けられるようにしておくと、部隊ごとの塗り分けもできる。
MILITARY_SLOTS = (ColorSlot("fabric"), ColorSlot("leather"))
MATERIAL_FABRIC: int = slot_index(MILITARY_SLOTS, "fabric")
MATERIAL_LEATHER: int = slot_index(MILITARY_SLOTS, "leather")


# ----------------------------------------------------------------------
# 上着
# ----------------------------------------------------------------------

def _jacket(
    c: dict[str, float], p: dict[str, float], d: dict[str, float]
) -> tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]:
    """胴を覆う上着。裾は腰より下まで伸ばす。"""
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []

    bottom_z = d["hip_z"] + c["jacket_bottom"]
    top_t = c["jacket_top"]

    for level in range(JACKET_LEVELS):
        s = level / (JACKET_LEVELS - 1)

        # 裾は胴の下端(t=0)の断面をそのまま下へ伸ばす。
        # 胴より下には断面が無いので、t を 0 で止めて z だけ下げる
        z = bottom_z + (d["hip_z"] + d["torso_h"] * top_t - bottom_z) * s
        sample_t = max((z - d["hip_z"]) / max(d["torso_h"], 1.0e-9), 0.0)

        rx, ry, cy, _ = torso_section(p, d, min(sample_t, 1.0))
        offset = max(c["jacket_thickness"], _min_offset(max(rx, ry)))

        # 裾を少し広げる。真っ直ぐ落とすと筒に見える
        flare = 1.0 + (c["jacket_flare"] - 1.0) * max(0.0, 1.0 - s * 3.0)

        rings.append(_ring_points(
            (0.0, cy, z), rx * flare + offset, ry * flare + offset,
            ROUND_TORSO, "z"))
        weights.append(_torso_weight(sample_t))

    # 襟。首のまわりを少し立ち上げる
    rx, ry, cy, _ = torso_section(p, d, 1.0)
    offset = max(c["jacket_thickness"], _min_offset(max(rx, ry)))
    collar_z = d["hip_z"] + d["torso_h"] * top_t + c["collar_rise"]
    rings.append(_ring_points(
        (0.0, cy, collar_z), rx * 0.72 + offset, ry * 0.72 + offset,
        ROUND_TORSO, "z"))
    weights.append((("Chest", 0.4), ("Neck", 0.6)))

    bottom_center = (0.0, rings[0][0][1], bottom_z)
    top_center = (0.0, cy, collar_z)
    return with_caps(_tube(rings, bottom_center, top_center), weights)


def _torso_weight(a_t: float) -> Weights:
    """胴の高さに応じたボーン。素体の胴のウェイトに合わせる。"""
    if a_t < 0.25:
        return (("Hips", 1.0),)
    if a_t < 0.45:
        return (("Hips", 0.55), ("Spine", 0.45))
    if a_t < 0.65:
        return (("Spine", 1.0),)
    if a_t < 0.80:
        return (("Spine", 0.35), ("Chest", 0.65))
    return (("Chest", 1.0),)


# ----------------------------------------------------------------------
# 袖
# ----------------------------------------------------------------------

def _sleeve(
    c: dict[str, float], p: dict[str, float], d: dict[str, float]
) -> tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]:
    """左の袖。肩から前腕の途中まで。"""
    start_x = d["shoulder_w"] * 0.5 * 0.78
    end_x = d["shoulder_w"] * 0.5 + (
        d["hand_end_x"] - d["shoulder_w"] * 0.5) * c["sleeve_end"]

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []

    for level in range(SLEEVE_LEVELS):
        s = level / (SLEEVE_LEVELS - 1)
        x = start_x + (end_x - start_x) * s

        ra, rb = arm_section(p, d, x)
        offset = max(c["sleeve_thickness"], _min_offset(max(ra, rb)))

        # 袖口だけ広げる
        flare = 1.0 + (c["cuff_flare"] - 1.0) * max(0.0, s * 3.0 - 2.0)

        rings.append(_ring_points(
            (x, 0.0, d["arm_z"]), ra * flare + offset, rb * flare + offset,
            ROUND_LIMB, "x"))
        weights.append(arm_weight(x, d))

    bottom_center = (rings[0][0][0], 0.0, d["arm_z"])
    top_center = (rings[-1][0][0], 0.0, d["arm_z"])
    return with_caps(_tube(rings, bottom_center, top_center), weights)


# ----------------------------------------------------------------------
# ズボン
# ----------------------------------------------------------------------

def _trouser(
    c: dict[str, float], p: dict[str, float], d: dict[str, float]
) -> tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]:
    """左脚のズボン。腰から足首の手前まで。"""
    top_z = d["hip_z"] + d["torso_h"] * c["trouser_top"]
    bottom_z = d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * c["trouser_bottom"]
    x = d["leg_x"]

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []

    for level in range(TROUSER_LEVELS):
        s = level / (TROUSER_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s

        rx, ry = leg_section(p, d, z)
        offset = max(c["trouser_thickness"], _min_offset(max(rx, ry)))
        flare = 1.0 + (c["trouser_flare"] - 1.0) * max(0.0, 1.0 - s * 4.0)

        rings.append(_ring_points(
            (x, 0.0, z), rx * flare + offset, ry * flare + offset,
            ROUND_LIMB, "z"))
        weights.append(_leg_weight(z, d))

    bottom_center = (x, 0.0, bottom_z)
    top_center = (x, 0.0, top_z)
    return with_caps(_tube(rings, bottom_center, top_center), weights)


def _leg_weight(a_z: float, d: dict[str, float]) -> Weights:
    """脚の高さに応じたボーン。"""
    if a_z < d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * 0.2:
        return (("LeftFoot", 0.35), ("LeftLowerLeg", 0.65))
    if a_z < d["knee_z"] * 0.94:
        return (("LeftLowerLeg", 1.0),)
    if a_z < d["knee_z"] * 1.06:
        return (("LeftLowerLeg", 0.5), ("LeftUpperLeg", 0.5))
    if a_z < d["hip_z"] * 0.97:
        return (("LeftUpperLeg", 1.0),)
    return (("LeftUpperLeg", 0.7), ("Hips", 0.3))


# ----------------------------------------------------------------------
# ブーツ
# ----------------------------------------------------------------------

def _boot(
    c: dict[str, float], p: dict[str, float], d: dict[str, float]
) -> tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]:
    """左のブーツ。足を包み、履き口を脛の途中まで上げる。"""
    x = d["leg_x"]
    half_w = d["foot_w"] * 0.5
    half_len = d["foot_len"] * 0.5
    height = d["foot_h"]
    top_z = d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * c["boot_top"]
    offset = c["boot_thickness"] + _min_offset(half_w)

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []

    # 足のまわり(素体の靴の形をなぞる)
    foot_profile = [
        (0.0, -d["foot_len"] * 0.16, 0.92, 0.98),
        (height * 0.60, -d["foot_len"] * 0.13, 1.00, 0.95),
        (height * 1.10, -d["foot_len"] * 0.02, 0.82, 0.62),
    ]
    for z, cy, wx, wy in foot_profile:
        rings.append(_ring_points(
            (x, cy, z), half_w * wx + offset, half_len * wy + offset,
            ROUND_FOOT, "z"))
        weights.append((("LeftFoot", 1.0),))

    # 履き口
    rx, ry = leg_section(p, d, top_z)
    shaft = max(c["boot_thickness"], _min_offset(max(rx, ry)))
    rings.append(_ring_points(
        (x, 0.0, top_z),
        rx * c["boot_flare"] + shaft, ry * c["boot_flare"] + shaft,
        ROUND_LIMB, "z"))
    weights.append((("LeftFoot", 0.3), ("LeftLowerLeg", 0.7)))

    bottom_center = (x, -d["foot_len"] * 0.16, -offset * 0.4)
    top_center = (x, 0.0, top_z)
    return with_caps(_tube(rings, bottom_center, top_center), weights)


# ----------------------------------------------------------------------
# 全体
# ----------------------------------------------------------------------

def build_military(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """軍服1着ぶんのメッシュを組み立てる(服の型 "military" の組み立て関数).

    c は服の寸法(型の既定値 + 差分)、body_params は素体の寸法(体格バリアントを含む)。
    **同じ服を違う体格の寸法で呼べば、頂点数も並び順も同じ別の形**が出る。これがそのまま服のブレンドシェイプになる。
    材質の番号は MILITARY_SLOTS から名前で引いたもの。
    """
    d = body_landmarks(body_params)
    cloth = new_garment(d)

    add_piece(cloth, "Jacket", _jacket(c, body_params, d), MATERIAL_FABRIC)

    for name, built, material in (
        ("Sleeve", _sleeve(c, body_params, d), MATERIAL_FABRIC),
        ("Trouser", _trouser(c, body_params, d), MATERIAL_FABRIC),
        ("Boot", _boot(c, body_params, d), MATERIAL_LEATHER),
    ):
        add_piece(cloth, f"{name}_L", built, material)
        add_piece(cloth, f"{name}_R", _mirror(*built), material)

    return cloth
