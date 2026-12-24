"""実例: Gohassha の服と頭の部品の組み立て関数(腰布・肩掛け・眼鏡・口ひげ・白髪・宇宙服・ヘルメット・見物客の私服・背広・作業着).

出典と書き出し方は同じフォルダの character_defs.py の冒頭。以下は Gohassha での元の説明。

置き場所: Tools/CraftData/garments.py。character_defs.py の CLOTH_TYPES から呼ばれる。
手本: Tools/CraftTools/samples/pandorajack/garments.py(キトン)をもとに、ガンジー用の
腰布(ドーティ)・肩掛け(ショール)と、頭の小物(白髪・眉・口ひげ・丸眼鏡・耳)を足した。
宇宙服(build_astronaut)は samples/soldusk/garments.py(上着・袖・ズボン・ブーツ)をもとに、
手袋・丸いヘルメット・バイザー・首のリング・背中の生命維持装置・胸の操作盤・腕と腿の帯を足した(ファイルの後半)。

## 頭の部品を服に入れている理由
ツールの髪型は「頭を覆う殻」で、上端が全周で同じ高さになる。禿げ頭に側頭部と後頭部だけ白髪が残る形
(馬蹄形)は作れない(どの値でも額を横切る段差か、頭頂の帽子になる)。また眼鏡・口ひげ・鼻・耳の部品はツールに無い
(顔はテクスチャで、鼻は影を描くだけ)。
そこで、これらを Head ボーン 1.0 の部品として「頭の部品」の服(build_gandhi_head。人物の head_parts)にし、
人物は髪なし(hair=None)にする。体の服とは別のメッシュ(HeadParts)になるので、一人称のカメラから頭まわりだけを隠せる。
頭頂の高さ・尖り具合は素体の寸法(BODY の crown_rise / crown_taper)で付ける。頭の断面(head_section)がそれに従うので、
白髪の房もその形をなぞる。

## 顔テクスチャとの位置合わせ
顔テクスチャの位置は頭の幅・高さに対する割合(0 = 中心 / あご先)で決まる(character/body.py の _apply_face_uv)。
眼鏡・眉・口ひげも同じ割合で受け取り、実寸に直して置く。割合は character_defs.py の顔タイプと同じ値を渡す。

**bpy は使わない**(手本と同じ方針)。
"""

from __future__ import annotations

import math

from character_api import (
    ROUND_FOOT,
    ROUND_HEAD,
    ROUND_LIMB,
    ROUND_TORSO,
    SEG,
    SKIN_GAP,
    BodyData,
    ColorSlot,
    Vec3,
    Weights,
    add_piece,
    arm_section,
    arm_weight,
    body_landmarks,
    head_section,
    leg_section,
    new_garment,
    path_tube,
    slot_index,
    sphere_dome,
    torso_section,
    torso_weight,
    torus,
)
from character_api import outward as _outward
from character_api import sphere_point as _sphere_point
from character_api import loop as _loop
from character_api import min_offset as _min_offset
from character_api import mirror as _mirror
from character_api import ring_points as _ring_points
from character_api import superellipse as _superellipse
from character_api import tube as _tube
from character_api import with_caps as _with_caps

# 帯状の部品(肩掛け)の内側の厚み(m)。帯を閉じた立体にするための裏面
BAND_INNER_GAP: float = 0.012

# 帯の幅方向の分割数。手本のたすき(幅方向に1枚)のままだと、幅の広い肩掛けを大きく傾けたときに
# 四角形が胴の曲面に沿えずにねじれ、折れ目が暗い四角に見えた
BAND_ACROSS: int = 4

# 縦方向の分割数
DHOTI_LEVELS: int = 5
WRAP_LEVELS: int = 5
SLEEVE_LEVELS: int = 3

# 頭の小物の分割数。眼鏡の縁は 12 角形だと角ばって丸眼鏡に見えないので細かくする
LENS_SEGMENTS: int = 24
WIRE_SEGMENTS: int = 6       # 眼鏡の針金の断面
STRAND_SEGMENTS: int = 10    # 白髪・眉・口ひげの断面
HAIR_ROLL_POINTS: int = 15   # 白髪の房の道筋の点の数
BROW_POINTS: int = 5
MUSTACHE_POINTS: int = 9
TEMPLE_POINTS: int = 5

# 鼻の形。(高さの位置 0 = 下端・1 = 根元, 前への張り出しの倍率, 幅の倍率)。下から上へ並べる。
# ガンジーの鼻は長く、先端の丸みと小鼻が下のほうで張り出すので、いちばん太い段を下端の近くに置く
NOSE_PROFILE: tuple[tuple[float, float, float], ...] = (
    (0.00, 0.80, 0.65),   # 先端の下(鼻の穴の側)
    (0.12, 1.00, 1.00),   # 小鼻。いちばん広い
    (0.30, 0.95, 0.80),   # 先端の丸み
    (0.52, 0.65, 0.55),
    (0.78, 0.30, 0.42),   # 鼻筋
    (1.00, 0.00, 0.38),   # 根元(目のあいだ)。顔の表面に埋める
)

# 眼鏡を顔の前に浮かせるための、頭の表面を探す高さ・横位置の刻み数
FRONT_SEARCH_STEPS: int = 8

# 肌の艶。素体の肌(テクスチャの材質。粗さ 0.85)とそろえて、耳だけ光り方が違って見えないようにする
SKIN_SMOOTHNESS: float = 0.15

# 材質スロット。character_defs.py の服の型はこれをそのまま使う(並びの出どころを1つにする)
# FBX を Unity に取り込んだ後でスロットを足すときは末尾に足す(Unity が材質の割り当てを番号で覚えているため)
# 体の服(Cloth メッシュ)
GANDHI_SLOTS = (
    ColorSlot("dhoti"),
    ColorSlot("shawl"),
)
MATERIAL_DHOTI: int = slot_index(GANDHI_SLOTS, "dhoti")          # 腰布
MATERIAL_SHAWL: int = slot_index(GANDHI_SLOTS, "shawl")          # 肩掛け

# 頭の部品(HeadParts メッシュ)。一人称のカメラから頭まわりだけを隠せるよう、体の服とは別のメッシュにする
GANDHI_HEAD_SLOTS = (
    ColorSlot("whitehair", smoothness=0.30),
    ColorSlot("frame", smoothness=0.70),
    ColorSlot("flesh", smoothness=SKIN_SMOOTHNESS),
)
MATERIAL_WHITE_HAIR: int = slot_index(GANDHI_HEAD_SLOTS, "whitehair")  # 白髪・眉・口ひげ
MATERIAL_FRAME: int = slot_index(GANDHI_HEAD_SLOTS, "frame")          # 眼鏡の金縁
MATERIAL_FLESH: int = slot_index(GANDHI_HEAD_SLOTS, "flesh")          # 耳・鼻(肌と同じ色を入れる)

Built = tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]

HEAD_WEIGHT: Weights = (("Head", 1.0),)


# ----------------------------------------------------------------------
# 形の道具
# ----------------------------------------------------------------------

# 道筋に沿う筒・輪・球の作り方は、ツール本体(mesh/solids.py。character_api の path_tube・torus・sphere_dome)にある。
# 以前はここに自作していたが、作風に関係ない幾何なので 2026-11-11 に本体へ移した(Tools/CraftTools/CHANGES.md)。

def _head_solid(a_solid: tuple[list[Vec3], list[tuple[int, ...]]]) -> Built:
    """立体の部品を、頭と一緒に動く部品(全頂点 Head 1.0)にする."""
    verts, faces = a_solid
    return verts, faces, [HEAD_WEIGHT] * len(verts)


# ----------------------------------------------------------------------
# 頭の表面
# ----------------------------------------------------------------------

def _face_x(p: dict[str, float], d: dict[str, float], a_ratio: float) -> float:
    """顔テクスチャの横位置(頭の幅に対する割合)を実寸の X に直す."""
    return a_ratio * d["head_w"] * p["head_scale"]


def _head_front_y(p: dict[str, float], d: dict[str, float], a_x: float, a_t: float) -> float:
    """頭の前面(-Y 側)の表面の Y。頭の断面と同じ超楕円(ROUND_HEAD)を X から逆に解く."""
    rx, ry, cy, _ = head_section(p, d, a_t)
    c = min(abs(a_x) / rx, 1.0) ** (ROUND_HEAD / 2.0)
    s = math.sqrt(max(1.0 - c * c, 0.0))
    return cy - ry * s ** (2.0 / ROUND_HEAD)


def _head_point(p: dict[str, float], d: dict[str, float], a_t: float, a_angle: float, a_offset: float) -> Vec3:
    """頭の表面の点を外へ a_offset だけ押し出す。角度 0 = 左(+X)、π/2 = 後ろ(+Y)、-π/2 = 正面(-Y)."""
    rx, ry, cy, z = head_section(p, d, a_t)
    u, v = _superellipse(a_angle, ROUND_HEAD)
    return ((rx + a_offset) * u, cy + (ry + a_offset) * v, z)


# ----------------------------------------------------------------------
# 体の部品(手本のキトンを腰布と肩掛けに直したもの)
# ----------------------------------------------------------------------

def _dhoti(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """腰布の胴の部分。腰の底のすぐ下から腰回りまで(そこから下は _thigh_wrap が腿ごとに受け持つ).

    上端は胴の途中なので、扇で塞ぐと要の点が胴の中に入り、塞いだ面が体を横切る。
    帯(_band)と同じく、外面と内面を上下の縁でつないだ輪にする。
    """
    outer: list[list[Vec3]] = []
    inner: list[list[Vec3]] = []
    weights: list[Weights] = []
    bottom_z = d["hip_z"] + c["dhoti_bottom"]
    top_z = d["hip_z"] + d["torso_h"] * c["dhoti_top"]

    for level in range(DHOTI_LEVELS):
        s = level / (DHOTI_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s
        # 胴より下には断面が無いので、腰の底(t=0)の断面をそのまま下へ伸ばす
        t = max((z - d["hip_z"]) / max(d["torso_h"], 1.0e-9), 0.0)
        rx, ry, cy, _ = torso_section(p, d, min(t, 1.0))
        inner_offset = _min_offset(max(rx, ry))
        outer_offset = max(c["dhoti_thickness"], inner_offset + BAND_INNER_GAP)
        flare = 1.0 + (c["dhoti_flare"] - 1.0) * (1.0 - s)
        outer.append(_ring_points((0.0, cy, z), rx * flare + outer_offset, ry * flare + outer_offset,
                                  ROUND_TORSO, "z"))
        inner.append(_ring_points((0.0, cy, z), rx * flare + inner_offset, ry * flare + inner_offset,
                                  ROUND_TORSO, "z"))
        weights.append(torso_weight(t))

    # 外面を下から上へ、続けて内面を上から下へ。loop が最後のリングを最初へつなぐので下の縁も閉じる
    verts, faces = _loop(outer + list(reversed(inner)))
    ring_weights = weights + list(reversed(weights))
    return verts, faces, [w for w in ring_weights for _ in range(SEG)]


def _thigh_wrap(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の腿の腰布。股から膝まで。腿のボーンに追従させる(胴から垂らすと脚を出したときに突き抜ける)."""
    x = d["leg_x"]
    top_z = d["hip_z"] + d["torso_h"] * 0.05    # 素体の脚の最上段と同じ高さ
    bottom_z = d["knee_z"] + (d["hip_z"] - d["knee_z"]) * c["wrap_bottom"]

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(WRAP_LEVELS):
        s = level / (WRAP_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s
        rx, ry = leg_section(p, d, z)
        offset = max(c["wrap_thickness"], _min_offset(max(rx, ry)))
        # 裾ほど広げる。真っ直ぐだとズボンに見える
        flare = 1.0 + (c["wrap_flare"] - 1.0) * (1.0 - s)
        rings.append(_ring_points((x, 0.0, z), rx * flare + offset, ry * flare + offset, ROUND_LIMB, "z"))
        weights.append((("LeftUpperLeg", 0.7), ("Hips", 0.3)) if level == WRAP_LEVELS - 1
                       else (("LeftUpperLeg", 1.0),))

    return _with_caps(_tube(rings, (x, 0.0, bottom_z), (x, 0.0, top_z)), weights)


def _shawl_sleeve(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左肩に掛かった肩掛けの端。左の二の腕の上のほうだけを覆う(右肩は出す)."""
    start_x = d["shoulder_w"] * 0.5 * 0.78
    end_x = d["shoulder_w"] * 0.5 + (d["hand_end_x"] - d["shoulder_w"] * 0.5) * c["sleeve_end"]

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(SLEEVE_LEVELS):
        s = level / (SLEEVE_LEVELS - 1)
        x = start_x + (end_x - start_x) * s
        ra, rb = arm_section(p, d, x)
        offset = max(c["sleeve_thickness"], _min_offset(max(ra, rb)))
        flare = 1.0 + (c["sleeve_flare"] - 1.0) * s
        rings.append(_ring_points((x, 0.0, d["arm_z"]), ra * flare + offset, rb * flare + offset, ROUND_LIMB, "x"))
        weights.append(arm_weight(x, d))

    built = _tube(rings, (rings[0][0][0], 0.0, d["arm_z"]), (rings[-1][0][0], 0.0, d["arm_z"]))
    return _with_caps(built, weights)


def _band(c: dict[str, float], p: dict[str, float], d: dict[str, float],
          a_center: float, a_tilt: float, a_width: float, a_thickness: float, a_under: float) -> Built:
    """胴に巻く帯(手本の _band と同じ作り)。中心の高さを左右で傾けられる。a_under は下に重なる布の厚み."""

    def edge(a_dt: float, a_extra: float) -> tuple[list[Vec3], list[Weights]]:
        points: list[Vec3] = []
        weights: list[Weights] = []
        for i in range(SEG):
            angle = 2.0 * math.pi * i / SEG
            # +X(キャラクターの左)で高く、-X で低くする
            t = a_center + a_tilt * 0.5 * math.cos(angle) + a_dt
            rx, ry, cy, z = torso_section(p, d, t)
            offset = max(a_extra, _min_offset(max(rx, ry)) + (a_extra - a_under))
            u, v = _superellipse(angle, ROUND_TORSO)
            points.append(((rx + offset) * u, cy + (ry + offset) * v, z))
            weights.append(torso_weight(t))
        return points, weights

    inner = max(a_thickness - BAND_INNER_GAP, a_under + SKIN_GAP)
    steps = [a_width * (i / BAND_ACROSS - 0.5) for i in range(BAND_ACROSS + 1)]
    # 外面を下の縁から上の縁へ、続けて内面を上の縁から下の縁へ(loop が最後を最初へつなぐ)
    rings_weights = [edge(dt, a_thickness) for dt in steps] + [edge(dt, inner) for dt in reversed(steps)]
    verts, faces = _loop([ring for ring, _ in rings_weights])
    per_vertex = [w for _, ring_weights in rings_weights for w in ring_weights]
    return verts, faces, per_vertex


# ----------------------------------------------------------------------
# 頭の部品
# ----------------------------------------------------------------------

def _hair_roll(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """側頭部から後頭部を回る白髪の房(馬蹄形)。横で膨らみ、後ろで細く、こめかみの端ですぼむ."""
    reach = c["hair_reach"]
    start = -reach                     # 左のこめかみ(正面寄り)
    end = math.pi + reach              # 右のこめかみ
    path: list[Vec3] = []
    radii: list[tuple[float, float]] = []
    for i in range(HAIR_ROLL_POINTS):
        s = i / (HAIR_ROLL_POINTS - 1)
        angle = start + (end - start) * s
        back = max(math.sin(angle), 0.0)          # 後ろで 1、横で 0
        t = c["hair_side_t"] + (c["hair_back_t"] - c["hair_side_t"]) * back
        # 両端の hair_end の範囲だけすぼめる(全体を sin で細らせると、膨らませたい真横で細くなった)
        taper = min(1.0, s / c["hair_end"], (1.0 - s) / c["hair_end"]) ** 0.5
        full = c["hair_side_puff"] + (c["hair_back_puff"] - c["hair_side_puff"]) * back
        height = (c["hair_side_height"] + (c["hair_back_height"] - c["hair_side_height"]) * back) * taper
        # 房の中心を頭の表面より少し外に置き、内側の半分を頭に埋める。
        # 端は中心を頭の中へ沈める(表面に置いたまますぼめると、正面から角のように尖って見えた)
        offset = full * c["hair_out"] * taper - full * (1.0 - taper)
        path.append(_head_point(p, d, t, angle, offset))
        radii.append((max(full * taper, c["strand_min"]), max(height, c["strand_min"])))
    return _head_solid(path_tube(path, radii, STRAND_SEGMENTS))


def _brow(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の眉(白くふさふさ)。顔テクスチャの眉の位置に、顔の表面へ半分埋めて置く."""
    head_h = d["head_h"] * p["head_scale"]
    path: list[Vec3] = []
    radii: list[tuple[float, float]] = []
    for i in range(BROW_POINTS):
        s = i / (BROW_POINTS - 1)
        ratio_x = c["brow_x"] + c["brow_hw"] * (s * 2.0 - 1.0)
        # 目尻側へ下げる(たれ眉で穏やかに見せる)。眉頭(s = 0)は brow_inner_lift だけ上げ下げする(表情で困り眉・怒り眉にする)
        t = (c["brow_t"] + c["brow_arch"] * math.sin(math.pi * s) - c["brow_droop"] * s * s
             + c["brow_inner_lift"] * (1.0 - s) * (1.0 - s))
        x = _face_x(p, d, ratio_x)
        _, _, _, z = head_section(p, d, t)
        y = _head_front_y(p, d, x, t) - c["brow_depth"] * 0.3
        path.append((x, y, z))
        swell = 0.6 + 0.4 * math.sin(math.pi * (0.25 + 0.75 * s))
        radii.append((c["brow_depth"], c["brow_height"] * head_h * swell))
    return _head_solid(path_tube(path, radii, STRAND_SEGMENTS))


def _mustache(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """口ひげ。口の上を左右に渡し、両端を下げる。中央が太く、端で細る."""
    head_h = d["head_h"] * p["head_scale"]
    path: list[Vec3] = []
    radii: list[tuple[float, float]] = []
    for i in range(MUSTACHE_POINTS):
        s = i / (MUSTACHE_POINTS - 1) * 2.0 - 1.0     # -1(右端)〜 +1(左端)
        x = _face_x(p, d, c["mustache_hw"] * s)
        t = c["mustache_t"] - c["mustache_droop"] * s * s
        _, _, _, z = head_section(p, d, t)
        thick = 1.0 - 0.55 * s * s
        depth = c["mustache_depth"] * thick
        y = _head_front_y(p, d, x, t) - depth * 0.35
        path.append((x, y, z))
        radii.append((depth, c["mustache_height"] * head_h * thick))
    return _head_solid(path_tube(path, radii, STRAND_SEGMENTS))


def _glasses_frame_y(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> float:
    """眼鏡の縁を置く Y。縁が掛かる範囲で頭の前面がいちばん手前に来る所より、さらに手前に浮かせる."""
    gx = _face_x(p, d, c["glasses_x"])
    radius = c["glasses_radius"] * d["head_h"] * p["head_scale"]
    inner_x = max(gx - radius, 0.0)
    front = 0.0
    for i in range(FRONT_SEARCH_STEPS + 1):
        t = c["glasses_t"] + (i / FRONT_SEARCH_STEPS * 2.0 - 1.0) * c["glasses_radius"]
        front = min(front, _head_front_y(p, d, inner_x, t))
    return front - c["glasses_gap"] - c["glasses_wire"]


def _lens_rim(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の丸眼鏡の縁。レンズ(ガラス)は入れない(顔の目が見えなくなるため)."""
    gx = _face_x(p, d, c["glasses_x"])
    _, _, _, gz = head_section(p, d, c["glasses_t"])
    radius = c["glasses_radius"] * d["head_h"] * p["head_scale"]
    wire = c["glasses_wire"]
    # 軸 "y" = 正面(-Y)から見て丸い輪
    return _head_solid(torus((gx, _glasses_frame_y(c, p, d), gz), radius, wire, wire, "y",
                             LENS_SEGMENTS, WIRE_SEGMENTS))


def _bridge(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左右の縁をつなぐブリッジ。縁の内側の端どうしを、少し上を通してつなぐ."""
    gx = _face_x(p, d, c["glasses_x"])
    radius = c["glasses_radius"] * d["head_h"] * p["head_scale"]
    _, _, _, gz = head_section(p, d, c["glasses_t"])
    y = _glasses_frame_y(c, p, d)
    # 縁の円周上で、上へ bridge_lift(ラジアン)回った点から出す
    lift = c["bridge_lift"]
    ex = gx - radius * math.cos(lift)
    ez = gz + radius * math.sin(lift)
    wire = c["glasses_wire"]
    path = [(-ex, y, ez), (0.0, y - wire, ez + wire), (ex, y, ez)]
    return _head_solid(path_tube(path, [(wire, wire)] * len(path), WIRE_SEGMENTS))


def _temple(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左のつる。縁の外側の端から、頭の横をなぞって耳まで."""
    gx = _face_x(p, d, c["glasses_x"])
    radius = c["glasses_radius"] * d["head_h"] * p["head_scale"]
    _, _, _, gz = head_section(p, d, c["glasses_t"])
    wire = c["glasses_wire"]
    path: list[Vec3] = [(gx + radius, _glasses_frame_y(c, p, d), gz)]
    for i in range(TEMPLE_POINTS):
        s = i / (TEMPLE_POINTS - 1)
        angle = c["temple_start"] + (c["temple_end"] - c["temple_start"]) * s
        point = _head_point(p, d, c["glasses_t"], angle, c["glasses_gap"] + wire)
        path.append((point[0], point[1], gz))
    return _head_solid(path_tube(path, [(wire, wire)] * len(path), WIRE_SEGMENTS))


def _nose(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """鼻。顔の中心線に沿って、根元(目のあいだ)から先端(口ひげの上)まで水平の断面を積む.

    断面の奥側は顔の表面より nose_embed だけ内に入れる(浮いて隙間が見えないように)。
    """
    rings: list[list[Vec3]] = []
    centers: list[Vec3] = []
    for u, out_ratio, width_ratio in NOSE_PROFILE:
        t = c["nose_bottom_t"] + (c["nose_top_t"] - c["nose_bottom_t"]) * u
        _, _, _, z = head_section(p, d, t)
        front = _head_front_y(p, d, 0.0, t)
        out = c["nose_out"] * out_ratio                 # 顔の表面から鼻の前面までの距離
        half_depth = (out + c["nose_embed"]) * 0.5
        center = (0.0, front - out + half_depth, z)
        rings.append(_ring_points(center, c["nose_width"] * width_ratio, half_depth, ROUND_LIMB, "z"))
        centers.append(center)
    return _with_caps(_tube(rings, centers[0], centers[-1]), [HEAD_WEIGHT] * len(rings))


def _ear(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の耳。頭の横から外へ張り出した平たい円盤。付け根は頭に埋める."""
    head_h = d["head_h"] * p["head_scale"]
    rx, ry, cy, z = head_section(p, d, c["ear_t"])
    y = cy + ry * c["ear_back"]
    depth = c["ear_depth"] * head_h       # 前後の半径
    height = c["ear_height"] * head_h     # 上下の半径
    out = c["ear_out"]
    # (X 位置, 前後の倍率, 上下の倍率)。根元 → 縁 → 先端の丸み
    profile = ((rx * 0.80, 0.70, 0.70), (rx + out * 0.15, 1.00, 1.00),
               (rx + out * 0.75, 1.05, 1.03), (rx + out, 0.80, 0.85))
    rings = [_ring_points((x, y, z), depth * a, height * b, ROUND_LIMB, "x") for x, a, b in profile]
    built = _tube(rings, (profile[0][0], y, z), (profile[-1][0], y, z))
    return _with_caps(built, [HEAD_WEIGHT] * len(rings))


# ----------------------------------------------------------------------
# 全体
# ----------------------------------------------------------------------

def build_gandhi(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """服の型 "gandhi" の組み立て関数。腰布・肩掛け(頭の部品は build_gandhi_head).

    c は服の寸法(型の既定値 + 差分)、body_params は素体の寸法(体格を含む)。
    材質の番号は GANDHI_SLOTS の順。
    """
    d = body_landmarks(body_params)
    p = body_params
    cloth = new_garment(d)

    add_piece(cloth, "Dhoti", _dhoti(c, p, d), MATERIAL_DHOTI)
    # 首回りに巻いた肩掛け。腰布より外に出す
    add_piece(cloth, "Mantle", _band(c, p, d, c["mantle_center"], 0.0, c["mantle_width"],
                                     c["mantle_thickness"], 0.0), MATERIAL_SHAWL)
    # 左肩から右の腰へ斜めに垂らした肩掛けの端。首回りの布の下を通し、腰では腰布の上に重ねる
    add_piece(cloth, "Drape", _band(c, p, d, c["drape_center"], c["drape_tilt"], c["drape_width"],
                                    c["drape_thickness"], c["dhoti_thickness"]), MATERIAL_SHAWL)
    # 肩掛けは左肩にだけ掛かるので、袖は左だけ(鏡映しない)
    add_piece(cloth, "Sleeve_L", _shawl_sleeve(c, p, d), MATERIAL_SHAWL)

    built = _thigh_wrap(c, p, d)
    add_piece(cloth, "Wrap_L", built, MATERIAL_DHOTI)
    add_piece(cloth, "Wrap_R", _mirror(*built), MATERIAL_DHOTI)
    return cloth


def build_gandhi_head(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """服の型 "gandhi_head" の組み立て関数。白髪・眉・口ひげ・鼻・丸眼鏡・耳(人物の head_parts に指定する).

    どれも Head ボーン 1.0。材質の番号は GANDHI_HEAD_SLOTS の順。
    """
    d = body_landmarks(body_params)
    p = body_params
    parts = new_garment(d)

    add_piece(parts, "HairRoll", _hair_roll(c, p, d), MATERIAL_WHITE_HAIR)
    add_piece(parts, "Mustache", _mustache(c, p, d), MATERIAL_WHITE_HAIR)
    add_piece(parts, "Nose", _nose(c, p, d), MATERIAL_FLESH)
    add_piece(parts, "Bridge", _bridge(c, p, d), MATERIAL_FRAME)

    for name, built, material in (("Brow", _brow(c, p, d), MATERIAL_WHITE_HAIR),
                                  ("Lens", _lens_rim(c, p, d), MATERIAL_FRAME),
                                  ("Temple", _temple(c, p, d), MATERIAL_FRAME),
                                  ("Ear", _ear(c, p, d), MATERIAL_FLESH)):
        add_piece(parts, f"{name}_L", built, material)
        add_piece(parts, f"{name}_R", _mirror(*built), material)
    return parts


# ======================================================================
# 宇宙服(服の型 "astronaut")
# ======================================================================
#
# 手本の軍服(samples/soldusk/garments.py)の上着・袖・ズボン・ブーツを厚くし、手袋・ヘルメットなどを足した。
# ヘルメットは顔ごと覆う丸い殻に、不透明な金色のバイザーを重ねる(ツールは透明な材質を書き出せないため)。
# 顔は見えないが、素体の頭と顔テクスチャはそのまま中に残す(ヘルメットを外す演出を後から足せるように)。

# 材質スロット。部位ごとに材質を分けるのは、Unity の PartColorizer が材質の名前で枠を探して色を塗り替えるため
# (ロケットと同じ仕組み。1つの材質を2つの部位で共有すると、別々の色にできない)
ASTRONAUT_SLOTS = (
    ColorSlot("suit", smoothness=0.25),
    ColorSlot("helmet", smoothness=0.55),
    ColorSlot("accent", smoothness=0.35),
    ColorSlot("gear", smoothness=0.40),
    ColorSlot("visor", smoothness=0.92),
)
MATERIAL_SUIT: int = slot_index(ASTRONAUT_SLOTS, "suit")       # 胴・袖・ズボン
MATERIAL_HELMET: int = slot_index(ASTRONAUT_SLOTS, "helmet")   # ヘルメットの殻
MATERIAL_ACCENT: int = slot_index(ASTRONAUT_SLOTS, "accent")   # 腕と腿の帯・胸の操作盤
MATERIAL_GEAR: int = slot_index(ASTRONAUT_SLOTS, "gear")       # 手袋・ブーツ・首のリング・背中の装置
MATERIAL_VISOR: int = slot_index(ASTRONAUT_SLOTS, "visor")     # バイザー

# 縦方向の分割数。胴は手本の上着と同じ 9 段(7 段では太い体格で肩の脇が出た)
SUIT_LEVELS: int = 9
SUIT_SLEEVE_LEVELS: int = 6     # 肘で曲がるので、手本の袖(4 段)より増やす
SUIT_TROUSER_LEVELS: int = 7    # 膝で曲がるので、手本のズボン(6 段)より1段増やす
STRIPE_LEVELS: int = 3          # 腕と腿の帯
BOX_LEVELS: int = 4             # 背中の装置・胸の操作盤(上下の縁を丸めるので4段)

# ヘルメットは顔の正面で大きく見えるので、SEG=12 の球では角ばってしまう。細かく割る
HELMET_SEGMENTS: int = 24
HELMET_LEVELS: int = 12
HEAD_SAMPLE_LEVELS: int = 16     # 頭が収まる半径を求めるときの、頭の高さの刻み
HEAD_SAMPLE_SEGMENTS: int = 24   # 同じく周方向の刻み(頭の断面は超楕円で、45度の角を拾うため SEG より細かく)
VISOR_RINGS: int = 4
VISOR_SEGMENTS: int = 24
NECK_RING_SEGMENTS: int = 24
NECK_RING_WIRE_SEGMENTS: int = 8

# 箱(背中の装置・胸の操作盤)の断面の角ばり。2.0 は楕円、大きいほど四角
ROUND_BOX: float = 4.0

# 正面(-Y)の方位角。sphere_point(character_api)の方位角は 0 = 左(+X)、π/2 = 後ろ(+Y)
FRONT_AZIMUTH: float = -math.pi / 2.0


def _sleeve_offset(c: dict[str, float], p: dict[str, float], d: dict[str, float], a_x: float) -> float:
    """袖の腕からの厚み。帯と手袋の袖口は、これより外に重ねる."""
    ra, rb = arm_section(p, d, a_x)
    return max(c["sleeve_thickness"], _min_offset(max(ra, rb)))


def _trouser_offset(c: dict[str, float], p: dict[str, float], d: dict[str, float], a_z: float) -> float:
    """ズボンの脚からの厚み。帯とブーツの履き口は、これより外に重ねる."""
    rx, ry = leg_section(p, d, a_z)
    return max(c["trouser_thickness"], _min_offset(max(rx, ry)))


def _suit_offset(c: dict[str, float], a_rx: float, a_ry: float) -> float:
    """胴の服の厚み。背中の装置・胸の操作盤は、これより外に付ける."""
    return max(c["suit_thickness"], _min_offset(max(a_rx, a_ry)))


def _trouser_bottom_z(c: dict[str, float], d: dict[str, float]) -> float:
    return d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * c["trouser_bottom"]


def _collar_z(c: dict[str, float], d: dict[str, float]) -> float:
    """服の襟の上端。ヘルメットの開口部と首のリングもこの高さに置き、継ぎ目をリングで隠す."""
    return d["hip_z"] + d["torso_h"] * c["suit_top"] + c["collar_rise"]


def _suit_leg_weight(a_z: float, d: dict[str, float]) -> Weights:
    """脚の高さに応じたボーン(手本の軍服のズボンと同じ表)."""
    if a_z < d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * 0.2:
        return (("LeftFoot", 0.35), ("LeftLowerLeg", 0.65))
    if a_z < d["knee_z"] * 0.94:
        return (("LeftLowerLeg", 1.0),)
    if a_z < d["knee_z"] * 1.06:
        return (("LeftLowerLeg", 0.5), ("LeftUpperLeg", 0.5))
    if a_z < d["hip_z"] * 0.97:
        return (("LeftUpperLeg", 1.0),)
    return (("LeftUpperLeg", 0.7), ("Hips", 0.3))


def _suit_torso(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """胴の服。腰の下から肩の上まで覆い、首の回りに襟を少し立ち上げる(手本の上着と同じ作り)."""
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    bottom_z = d["hip_z"] + c["suit_bottom"]
    top_z = d["hip_z"] + d["torso_h"] * c["suit_top"]

    for level in range(SUIT_LEVELS):
        s = level / (SUIT_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s
        # 胴より下には断面が無いので、腰の底(t=0)の断面をそのまま下へ伸ばす
        t = max((z - d["hip_z"]) / max(d["torso_h"], 1.0e-9), 0.0)
        rx, ry, cy, _ = torso_section(p, d, min(t, 1.0))
        offset = _suit_offset(c, rx, ry)
        flare = 1.0 + (c["suit_flare"] - 1.0) * max(0.0, 1.0 - s * 3.0)
        rings.append(_ring_points((0.0, cy, z), rx * flare + offset, ry * flare + offset, ROUND_TORSO, "z"))
        weights.append(torso_weight(t))

    rx, ry, cy, _ = torso_section(p, d, 1.0)
    offset = _suit_offset(c, rx, ry)
    collar_z = _collar_z(c, d)
    rings.append(_ring_points((0.0, cy, collar_z), rx * c["collar_ratio"] + offset, ry * c["collar_ratio"] + offset,
                              ROUND_TORSO, "z"))
    weights.append((("Chest", 0.4), ("Neck", 0.6)))

    return _with_caps(_tube(rings, (0.0, rings[0][0][1], bottom_z), (0.0, cy, collar_z)), weights)


def _suit_sleeve(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の袖。肩から手首の手前まで。袖口は手袋の袖口の中に入れる."""
    start_x = d["shoulder_w"] * 0.5 * 0.78
    end_x = d["wrist_x"] - c["glove_cuff_len"] * 0.5
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(SUIT_SLEEVE_LEVELS):
        x = start_x + (end_x - start_x) * level / (SUIT_SLEEVE_LEVELS - 1)
        ra, rb = arm_section(p, d, x)
        offset = _sleeve_offset(c, p, d, x)
        rings.append(_ring_points((x, 0.0, d["arm_z"]), ra + offset, rb + offset, ROUND_LIMB, "x"))
        weights.append(arm_weight(x, d))
    return _with_caps(_tube(rings, (start_x, 0.0, d["arm_z"]), (end_x, 0.0, d["arm_z"])), weights)


def _glove(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の手袋。袖口を袖の外にかぶせる太い筒(ガントレット)にし、手首から先は手の形をなぞる."""
    wrist = d["wrist_x"]
    cuff_len = c["glove_cuff_len"]
    hand_len = d["hand_len"]
    # (X, 袖口か, ボーン)。袖口の2段のあいだに袖の端が入る
    profile: tuple[tuple[float, bool, Weights], ...] = (
        (wrist - cuff_len, True, (("LeftLowerArm", 1.0),)),
        (wrist - cuff_len * 0.1, True, (("LeftLowerArm", 0.5), ("LeftHand", 0.5))),
        (wrist + hand_len * 0.15, False, (("LeftHand", 1.0),)),
        (wrist + hand_len * 0.55, False, (("LeftHand", 1.0),)),
        # 素体の指先は手の端(hand_end_x)より丸く伸びているので、手袋もその先まで伸ばす(手の端で止めたら指先の肌が出た)
        (d["hand_end_x"] + c["glove_reach"], False, (("LeftHand", 1.0),)),
    )
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for x, is_cuff, ring_weight in profile:
        ra, rb = arm_section(p, d, x)
        if is_cuff:
            offset = _sleeve_offset(c, p, d, x) + c["glove_cuff_extra"]
        else:
            offset = max(c["glove_thickness"], _min_offset(max(ra, rb)))
        rings.append(_ring_points((x, 0.0, d["arm_z"]), ra + offset, rb + offset, ROUND_LIMB, "x"))
        weights.append(ring_weight)
    tip = (d["hand_end_x"] + c["glove_reach"] + c["glove_tip"], 0.0, d["arm_z"])
    return _with_caps(_tube(rings, (profile[0][0], 0.0, d["arm_z"]), tip), weights)


def _suit_trouser(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左脚のズボン。腰から脛の途中まで。裾はブーツの中に入れる.

    最上段は胴の服の裾の中に入るので、厚みを trouser_waist_thickness まで細くする。
    厚いまま入れると、股の左右で胴の服の裾をズボンが内側から突き抜けて、裾がギザギザに見えた。
    """
    top_z = d["hip_z"] + d["torso_h"] * c["trouser_top"]
    bottom_z = _trouser_bottom_z(c, d)
    x = d["leg_x"]
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(SUIT_TROUSER_LEVELS):
        z = bottom_z + (top_z - bottom_z) * level / (SUIT_TROUSER_LEVELS - 1)
        rx, ry = leg_section(p, d, z)
        offset = _trouser_offset(c, p, d, z)
        if level == SUIT_TROUSER_LEVELS - 1:
            offset = max(c["trouser_waist_thickness"], _min_offset(max(rx, ry)))
        rings.append(_ring_points((x, 0.0, z), rx + offset, ry + offset, ROUND_LIMB, "z"))
        weights.append(_suit_leg_weight(z, d))
    return _with_caps(_tube(rings, (x, 0.0, bottom_z), (x, 0.0, top_z)), weights)


def _space_boot(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左のブーツ。足を包み、履き口をズボンの裾の外にかぶせて脛の途中まで上げる(手本のブーツを太くしたもの).

    履き口は扇で塞がず、縁から内側へ折り返して下へ沈めてから塞ぐ。履き口の高さで塞ぐと、
    脚を曲げて上から見えたときに、扇の面がズボンの回りで折れた影になった。
    """
    x = d["leg_x"]
    half_w = d["foot_w"] * 0.5
    half_len = d["foot_len"] * 0.5
    height = d["foot_h"]
    offset = c["boot_thickness"] + _min_offset(half_w)

    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    # 足のまわり(素体の靴の形をなぞる)。(高さ, 前後の中心, 幅の倍率, 長さの倍率)
    for z, cy, wx, wy in ((0.0, -d["foot_len"] * 0.16, 0.92, 0.98),
                          (height * 0.60, -d["foot_len"] * 0.13, 1.00, 0.95),
                          (height * 1.10, -d["foot_len"] * 0.02, 0.82, 0.62)):
        rings.append(_ring_points((x, cy, z), half_w * wx + offset, half_len * wy + offset, ROUND_FOOT, "z"))
        weights.append((("LeftFoot", 1.0),))

    # 筒の部分。ズボンの裾の高さと履き口の両方で、ズボンより外に出す
    top_z = d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * c["boot_top"]
    for z, flare in ((_trouser_bottom_z(c, d), 1.0), (top_z, c["boot_flare"])):
        rx, ry = leg_section(p, d, z)
        shaft = _trouser_offset(c, p, d, z) + c["boot_thickness"]
        rings.append(_ring_points((x, 0.0, z), rx * flare + shaft, ry * flare + shaft, ROUND_LIMB, "z"))
        weights.append(_suit_leg_weight(z, d))

    # 履き口の内側の折り返し。ズボンより boot_lip_gap だけ外に置き、ズボンを突き抜けないようにする
    inner_z = top_z - c["boot_lip_depth"]
    for z in (top_z, inner_z):
        rx, ry = leg_section(p, d, z)
        inner = _trouser_offset(c, p, d, z) + c["boot_lip_gap"]
        rings.append(_ring_points((x, 0.0, z), rx + inner, ry + inner, ROUND_LIMB, "z"))
        weights.append(_suit_leg_weight(z, d))

    bottom_center = (x, -d["foot_len"] * 0.16, -offset * 0.4)
    return _with_caps(_tube(rings, bottom_center, (x, 0.0, inner_z)), weights)


def _arm_stripe(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の二の腕に巻いた差し色の帯。袖の外に重ねる."""
    start_x = d["shoulder_x"] + d["upper_arm_len"] * c["arm_stripe_start"]
    end_x = start_x + d["upper_arm_len"] * c["stripe_width"]
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(STRIPE_LEVELS):
        x = start_x + (end_x - start_x) * level / (STRIPE_LEVELS - 1)
        ra, rb = arm_section(p, d, x)
        offset = _sleeve_offset(c, p, d, x) + c["stripe_thickness"]
        rings.append(_ring_points((x, 0.0, d["arm_z"]), ra + offset, rb + offset, ROUND_LIMB, "x"))
        weights.append(arm_weight(x, d))
    return _with_caps(_tube(rings, (start_x, 0.0, d["arm_z"]), (end_x, 0.0, d["arm_z"])), weights)


def _leg_stripe(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の腿に巻いた差し色の帯。ズボンの外に重ねる."""
    x = d["leg_x"]
    bottom_z = d["knee_z"] + d["thigh_len"] * c["leg_stripe_start"]
    top_z = bottom_z + d["thigh_len"] * c["stripe_width"]
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(STRIPE_LEVELS):
        z = bottom_z + (top_z - bottom_z) * level / (STRIPE_LEVELS - 1)
        rx, ry = leg_section(p, d, z)
        offset = _trouser_offset(c, p, d, z) + c["stripe_thickness"]
        rings.append(_ring_points((x, 0.0, z), rx + offset, ry + offset, ROUND_LIMB, "z"))
        weights.append(_suit_leg_weight(z, d))
    return _with_caps(_tube(rings, (x, 0.0, bottom_z), (x, 0.0, top_z)), weights)


def _torso_box(c: dict[str, float], p: dict[str, float], d: dict[str, float], a_bottom_t: float, a_top_t: float,
               a_width: float, a_depth: float, a_side: float) -> Built:
    """胴の服の表面に付けた箱。a_side が +1 で背中、-1 で胸。a_width は肩幅に対する割合、a_depth は厚み(m).

    箱の奥側は服の中へ box_embed だけ埋める(服の曲面とのあいだに隙間が見えないように)。
    上下の端の段だけ小さくして縁を丸める。
    """
    surface = 0.0
    for i in range(BOX_LEVELS):
        t = a_bottom_t + (a_top_t - a_bottom_t) * i / (BOX_LEVELS - 1)
        rx, ry, cy, _ = torso_section(p, d, t)
        # 服の表面がいちばん外へ出ている所に箱の奥側を合わせる(へこんだ所に合わせると箱が服に埋まる)
        y = cy + a_side * (ry + _suit_offset(c, rx, ry))
        surface = max(surface, y) if a_side > 0.0 else min(surface, y)
    center_y = surface + a_side * (a_depth * 0.5 - c["box_embed"])
    half_w = d["shoulder_w"] * 0.5 * a_width
    half_d = a_depth * 0.5

    bottom_z = d["hip_z"] + d["torso_h"] * a_bottom_t
    top_z = d["hip_z"] + d["torso_h"] * a_top_t
    bevel = c["box_bevel"]
    # (高さ, 大きさの倍率)
    levels = ((bottom_z, c["box_bevel_scale"]), (bottom_z + bevel, 1.0),
              (top_z - bevel, 1.0), (top_z, c["box_bevel_scale"]))
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for z, scale in levels:
        rings.append(_ring_points((0.0, center_y, z), half_w * scale, half_d * scale, ROUND_BOX, "z"))
        weights.append(torso_weight((z - d["hip_z"]) / d["torso_h"]))
    return _with_caps(_tube(rings, (0.0, center_y, bottom_z), (0.0, center_y, top_z)), weights)


def _helmet_sphere(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> tuple[Vec3, float, float]:
    """ヘルメットの球の (中心, 半径, 開口部の仰角).

    半径は、頭(頭頂の盛り上げを含む)の表面のどの点からも helmet_gap だけ離れる大きさにする。
    頭の形を BODY で変えても、ヘルメットが頭に食い込まない。開口部は服の襟の上端の高さで切る。
    """
    _, _, cy, chin_z = head_section(p, d, 0.0)
    _, _, _, top_z = head_section(p, d, 1.0)
    center = (0.0, cy, chin_z + (top_z - chin_z) * c["helmet_center"])
    reach = 0.0
    for i in range(HEAD_SAMPLE_LEVELS + 1):
        t = i / HEAD_SAMPLE_LEVELS
        for j in range(HEAD_SAMPLE_SEGMENTS):
            point = _head_point(p, d, t, 2.0 * math.pi * j / HEAD_SAMPLE_SEGMENTS, 0.0)
            reach = max(reach, math.dist(point, center))
    radius = reach + c["helmet_gap"]

    rise = (_collar_z(c, d) - center[2]) / radius
    if not -1.0 < rise < 0.0:
        raise ValueError(f"ヘルメットの開口部(襟の上端)が球の下半分に無い(高さの比 {rise:.3f})。"
                         "helmet_center か collar_rise を見直す")
    return center, radius, math.asin(rise)


def _helmet(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """丸いヘルメットの殻。開口部(服の襟の高さ)から頭頂まで。頭と一緒に動く(Head 1.0)."""
    center, radius, opening = _helmet_sphere(c, p, d)
    return _head_solid(sphere_dome(center, radius, opening, HELMET_SEGMENTS, HELMET_LEVELS))


def _visor(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """顔の前の金色のバイザー。ヘルメットの球に沿った、角の丸い四角の厚い板.

    外面と内面の2枚の円盤(中心の点 + 同心のリング)を縁でつないで閉じる。内面はヘルメットの殻の中に埋める。
    """
    center, radius, _ = _helmet_sphere(c, p, d)

    def disk(a_radius: float) -> list[Vec3]:
        points = [_sphere_point(center, a_radius, FRONT_AZIMUTH, c["visor_elevation"])]
        for ring in range(1, VISOR_RINGS + 1):
            s = ring / VISOR_RINGS
            for j in range(VISOR_SEGMENTS):
                u, v = _superellipse(2.0 * math.pi * j / VISOR_SEGMENTS, c["visor_roundness"])
                points.append(_sphere_point(center, a_radius,
                                            FRONT_AZIMUTH + c["visor_half_width"] * s * u,
                                            c["visor_elevation"] + c["visor_half_height"] * s * v))
        return points

    def disk_faces(a_base: int) -> list[tuple[int, ...]]:
        faces: list[tuple[int, ...]] = []
        for j in range(VISOR_SEGMENTS):
            k = (j + 1) % VISOR_SEGMENTS
            faces.append((a_base, a_base + 1 + j, a_base + 1 + k))
        for ring in range(VISOR_RINGS - 1):
            lower = a_base + 1 + ring * VISOR_SEGMENTS
            upper = lower + VISOR_SEGMENTS
            for j in range(VISOR_SEGMENTS):
                k = (j + 1) % VISOR_SEGMENTS
                faces.append((lower + j, upper + j, upper + k, lower + k))
        return faces

    outer = disk(radius + c["visor_out"])
    inner = disk(radius - c["visor_in"])
    count = len(outer)
    verts = outer + inner
    faces = disk_faces(0) + [tuple(reversed(face)) for face in disk_faces(count)]
    outer_rim = 1 + (VISOR_RINGS - 1) * VISOR_SEGMENTS
    inner_rim = count + outer_rim
    for j in range(VISOR_SEGMENTS):
        k = (j + 1) % VISOR_SEGMENTS
        faces.append((outer_rim + k, outer_rim + j, inner_rim + j, inner_rim + k))
    return _head_solid(_outward(verts, faces))


def _neck_ring(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """ヘルメットの開口部に付けた首のリング。ヘルメットと服の継ぎ目を隠す.

    ヘルメットと一緒に動かす(Head 1.0)。服の側に付けると、頭を傾けたときにヘルメットとリングのあいだが開く。
    """
    center, radius, opening = _helmet_sphere(c, p, d)
    ring_radius = radius * math.cos(opening)
    z = center[2] + radius * math.sin(opening)
    # 軸 "z" = 真上から見て丸い輪。針金の断面は幅(半径方向)と高さ(軸方向)を変えた平たい帯
    return _head_solid(torus((center[0], center[1], z), ring_radius, c["neck_ring_width"], c["neck_ring_height"], "z",
                             NECK_RING_SEGMENTS, NECK_RING_WIRE_SEGMENTS))


def _neck_seal(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """首を覆う筒。服の襟の中からヘルメットの中まで通す.

    ヘルメットは頭(Head)、服の襟は胸(Chest)に追従するので、頭を傾けると両者のあいだが開いて首の肌が見えた。
    この筒は下端を襟と同じウェイト、上端を Head にして、そのあいだを埋める。太さは首のリングの内側に収める。
    """
    _, radius, opening = _helmet_sphere(c, p, d)
    seal_radius = radius * math.cos(opening) - c["neck_ring_width"]
    collar_z = _collar_z(c, d)
    # (高さ, ボーン)。下端は服の襟の中、上端はヘルメットの中に隠れる
    levels: tuple[tuple[float, Weights], ...] = (
        (collar_z - c["seal_below"], (("Chest", 0.4), ("Neck", 0.6))),
        (collar_z, (("Neck", 1.0),)),
        (collar_z + c["seal_above"], HEAD_WEIGHT),
    )
    rings = [_ring_points((0.0, 0.0, z), seal_radius, seal_radius, ROUND_LIMB, "z") for z, _ in levels]
    built = _tube(rings, (0.0, 0.0, levels[0][0]), (0.0, 0.0, levels[-1][0]))
    return _with_caps(built, [w for _, w in levels])


def build_astronaut(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """服の型 "astronaut" の組み立て関数。宇宙服・手袋・ブーツ・ヘルメット・バイザー・首のリング・背中の装置・胸の操作盤・帯.

    c は服の寸法(型の既定値 + 差分)、body_params は素体の寸法(体格を含む)。材質の番号は ASTRONAUT_SLOTS の順。
    """
    d = body_landmarks(body_params)
    p = body_params
    cloth = new_garment(d)

    add_piece(cloth, "Suit", _suit_torso(c, p, d), MATERIAL_SUIT)
    add_piece(cloth, "Pack", _torso_box(c, p, d, c["pack_bottom"], c["pack_top"], c["pack_width"],
                                        c["pack_depth"], 1.0), MATERIAL_GEAR)
    add_piece(cloth, "ChestPanel", _torso_box(c, p, d, c["panel_bottom"], c["panel_top"], c["panel_width"],
                                              c["panel_depth"], -1.0), MATERIAL_ACCENT)
    add_piece(cloth, "Helmet", _helmet(c, p, d), MATERIAL_HELMET)
    add_piece(cloth, "Visor", _visor(c, p, d), MATERIAL_VISOR)
    add_piece(cloth, "NeckRing", _neck_ring(c, p, d), MATERIAL_GEAR)
    add_piece(cloth, "NeckSeal", _neck_seal(c, p, d), MATERIAL_GEAR)

    for name, built, material in (("Sleeve", _suit_sleeve(c, p, d), MATERIAL_SUIT),
                                  ("Glove", _glove(c, p, d), MATERIAL_GEAR),
                                  ("Trouser", _suit_trouser(c, p, d), MATERIAL_SUIT),
                                  ("Boot", _space_boot(c, p, d), MATERIAL_GEAR),
                                  ("ArmStripe", _arm_stripe(c, p, d), MATERIAL_ACCENT),
                                  ("LegStripe", _leg_stripe(c, p, d), MATERIAL_ACCENT)):
        add_piece(cloth, f"{name}_L", built, material)
        add_piece(cloth, f"{name}_R", _mirror(*built), material)
    return cloth


# ======================================================================
# 一般人の私服(build_civilian・build_business)と、作業員のヘルメット(build_hardhat)
# ======================================================================
#
# 発射場の見物客など、背景に立たせる人物の服。手本の軍服(samples/soldusk/garments.py)の上着・袖・ズボン・ブーツを、
# 上着(T シャツ・作業着・背広)・袖・ズボン(長ズボン・半ズボン)・靴に直した。袖とズボンの長さは寸法で変える
# (半袖・半ズボンも同じ型。服の違いは型を増やさず差分で作る)。
# 靴は手本のブーツの筒を足首の少し上で止め、ズボンの裾をその外にかぶせる(靴の上にズボンが重なって見えるように)。
# 背広(build_business)は私服に、胸の白いシャツとネクタイの板を足したもの。

# 部位ごとに材質を分けるのは、Unity の PartColorizer で人ごとに服の色を塗り替えて人数を水増しするため
CIVILIAN_SLOTS = (
    ColorSlot("top"),
    ColorSlot("bottom"),
    ColorSlot("shoes", smoothness=0.40),
)
BUSINESS_SLOTS = CIVILIAN_SLOTS + (
    ColorSlot("shirt"),
    ColorSlot("tie", smoothness=0.30),
)
MATERIAL_CIV_TOP: int = slot_index(CIVILIAN_SLOTS, "top")         # 上着・袖
MATERIAL_CIV_BOTTOM: int = slot_index(CIVILIAN_SLOTS, "bottom")   # ズボン
MATERIAL_CIV_SHOES: int = slot_index(CIVILIAN_SLOTS, "shoes")     # 靴
MATERIAL_CIV_SHIRT: int = slot_index(BUSINESS_SLOTS, "shirt")     # 背広の胸から見えるシャツ
MATERIAL_CIV_TIE: int = slot_index(BUSINESS_SLOTS, "tie")         # ネクタイ

HARDHAT_SLOTS = (ColorSlot("hat", smoothness=0.55),)
MATERIAL_HAT: int = slot_index(HARDHAT_SLOTS, "hat")

# 縦方向の分割数。上着は手本と同じ 9 段(7 段では太い体格で肩の脇が出た)。袖・ズボンは肘・膝で曲がるので手本より増やす
CIV_TOP_LEVELS: int = 9
CIV_SLEEVE_LEVELS: int = 5
CIV_TROUSER_LEVELS: int = 7
CIV_TIE_LEVELS: int = 4

# ヘルメットは顔の前で大きく見えるので、SEG=12 の球では角ばる。宇宙服のヘルメットと同じく細かく割る
HAT_SEGMENTS: int = 24
HAT_LEVELS: int = 10
HAT_BRIM_WIRE_SEGMENTS: int = 6


def _civ_leg_bottom_z(d: dict[str, float], a_ratio: float) -> float:
    """足首 0 〜 膝 1 の割合を実寸の高さに直す(1 を超えると膝より上。半ズボンの裾)."""
    return d["ankle_z"] + (d["knee_z"] - d["ankle_z"]) * a_ratio


def _civ_top_offset(c: dict[str, float], a_rx: float, a_ry: float) -> float:
    """上着の胴からの厚み。シャツとネクタイの板は、これより外に付ける."""
    return max(c["top_thickness"], _min_offset(max(a_rx, a_ry)))


def _civ_top(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """胴を覆う上着。裾は腰の底より下まで伸ばし、首の回りに襟を少し立ち上げる(手本の上着と同じ作り)."""
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    bottom_z = d["hip_z"] + c["top_bottom"]
    top_z = d["hip_z"] + d["torso_h"]
    for level in range(CIV_TOP_LEVELS):
        s = level / (CIV_TOP_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s
        # 胴より下には断面が無いので、腰の底(t=0)の断面をそのまま下へ伸ばす
        t = max((z - d["hip_z"]) / max(d["torso_h"], 1.0e-9), 0.0)
        rx, ry, cy, _ = torso_section(p, d, min(t, 1.0))
        offset = _civ_top_offset(c, rx, ry)
        # 裾だけ広げる。真っ直ぐ落とすと筒に見える
        flare = 1.0 + (c["top_flare"] - 1.0) * max(0.0, 1.0 - s * 3.0)
        rings.append(_ring_points((0.0, cy, z), rx * flare + offset, ry * flare + offset, ROUND_TORSO, "z"))
        weights.append(torso_weight(t))

    rx, ry, cy, _ = torso_section(p, d, 1.0)
    offset = _civ_top_offset(c, rx, ry)
    collar_z = top_z + c["collar_rise"]
    rings.append(_ring_points((0.0, cy, collar_z), rx * c["collar_ratio"] + offset, ry * c["collar_ratio"] + offset,
                              ROUND_TORSO, "z"))
    weights.append((("Chest", 0.4), ("Neck", 0.6)))
    return _with_caps(_tube(rings, (0.0, rings[0][0][1], bottom_z), (0.0, cy, collar_z)), weights)


def _civ_sleeve(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の袖。肩から、腕の長さの sleeve_end の割合まで(半袖は二の腕の途中、長袖は手首の手前)."""
    start_x = d["shoulder_w"] * 0.5 * 0.78
    end_x = d["shoulder_w"] * 0.5 + (d["hand_end_x"] - d["shoulder_w"] * 0.5) * c["sleeve_end"]
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(CIV_SLEEVE_LEVELS):
        s = level / (CIV_SLEEVE_LEVELS - 1)
        x = start_x + (end_x - start_x) * s
        ra, rb = arm_section(p, d, x)
        offset = max(c["sleeve_thickness"], _min_offset(max(ra, rb)))
        # 袖口だけ広げる
        flare = 1.0 + (c["cuff_flare"] - 1.0) * max(0.0, s * 3.0 - 2.0)
        rings.append(_ring_points((x, 0.0, d["arm_z"]), ra * flare + offset, rb * flare + offset, ROUND_LIMB, "x"))
        weights.append(arm_weight(x, d))
    return _with_caps(_tube(rings, (start_x, 0.0, d["arm_z"]), (end_x, 0.0, d["arm_z"])), weights)


def _civ_trouser_offset(c: dict[str, float], p: dict[str, float], d: dict[str, float], a_z: float) -> float:
    rx, ry = leg_section(p, d, a_z)
    return max(c["trouser_thickness"], _min_offset(max(rx, ry)))


def _civ_trouser(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左脚のズボン。腰(上着の裾の中)から裾まで.

    最上段は上着の裾の中に入るので、宇宙服のズボンと同じく厚みを trouser_waist_thickness まで細くする
    (厚いまま入れると、股の左右で上着の裾をズボンが内側から突き抜ける)。
    """
    top_z = d["hip_z"] + d["torso_h"] * c["trouser_top"]
    bottom_z = _civ_leg_bottom_z(d, c["trouser_bottom"])
    x = d["leg_x"]
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for level in range(CIV_TROUSER_LEVELS):
        s = level / (CIV_TROUSER_LEVELS - 1)
        z = bottom_z + (top_z - bottom_z) * s
        rx, ry = leg_section(p, d, z)
        offset = _civ_trouser_offset(c, p, d, z)
        if level == CIV_TROUSER_LEVELS - 1:
            offset = max(c["trouser_waist_thickness"], _min_offset(max(rx, ry)))
        # 裾だけ広げる(半ズボンは広げると半ズボンらしく見える)
        flare = 1.0 + (c["trouser_flare"] - 1.0) * max(0.0, 1.0 - s * 4.0)
        rings.append(_ring_points((x, 0.0, z), rx * flare + offset, ry * flare + offset, ROUND_LIMB, "z"))
        weights.append(_suit_leg_weight(z, d))
    return _with_caps(_tube(rings, (x, 0.0, bottom_z), (x, 0.0, top_z)), weights)


def _civ_shoe(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """左の靴。足を包み、履き口を足首の少し上(shoe_top)で止める(手本のブーツの筒を短くしたもの).

    長ズボンの裾は履き口より下まで下ろし、靴より外に出して重ねる(trouser_thickness > shoe_thickness)。
    """
    x = d["leg_x"]
    half_w = d["foot_w"] * 0.5
    half_len = d["foot_len"] * 0.5
    height = d["foot_h"]
    offset = c["shoe_thickness"] + _min_offset(half_w)
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    # 足のまわり(素体の靴の形をなぞる)。(高さ, 前後の中心, 幅の倍率, 長さの倍率)
    for z, cy, wx, wy in ((0.0, -d["foot_len"] * 0.16, 0.92, 0.98),
                          (height * 0.60, -d["foot_len"] * 0.13, 1.00, 0.95),
                          (height * 1.10, -d["foot_len"] * 0.02, 0.82, 0.62)):
        rings.append(_ring_points((x, cy, z), half_w * wx + offset, half_len * wy + offset, ROUND_FOOT, "z"))
        weights.append((("LeftFoot", 1.0),))
    top_z = _civ_leg_bottom_z(d, c["shoe_top"])
    rx, ry = leg_section(p, d, top_z)
    shaft = max(c["shoe_thickness"], _min_offset(max(rx, ry)))
    rings.append(_ring_points((x, 0.0, top_z), rx + shaft, ry + shaft, ROUND_LIMB, "z"))
    weights.append((("LeftFoot", 0.3), ("LeftLowerLeg", 0.7)))
    bottom_center = (x, -d["foot_len"] * 0.16, -offset * 0.4)
    return _with_caps(_tube(rings, bottom_center, (x, 0.0, top_z)), weights)


def _civ_front_panel(c: dict[str, float], p: dict[str, float], d: dict[str, float], a_bottom_t: float,
                     a_top_t: float, a_bottom_width: float, a_top_width: float, a_depth: float,
                     a_out: float) -> Built:
    """上着の胸に付けた薄い板(シャツ・ネクタイ)。幅は肩幅に対する割合で、下端と上端で変えられる(ネクタイの先を広げる).

    宇宙服の胸の操作盤(_torso_box)と同じく、上着の表面がいちばん前へ出ている所に板の奥側を合わせ、
    a_out だけ外へずらす(シャツの上にネクタイを重ねる)。
    """
    surface = 0.0
    for i in range(CIV_TIE_LEVELS):
        t = a_bottom_t + (a_top_t - a_bottom_t) * i / (CIV_TIE_LEVELS - 1)
        rx, ry, cy, _ = torso_section(p, d, t)
        surface = min(surface, cy - (ry + _civ_top_offset(c, rx, ry)))
    center_y = surface - a_out - a_depth * 0.5 + c["panel_embed"]
    rings: list[list[Vec3]] = []
    weights: list[Weights] = []
    for i in range(CIV_TIE_LEVELS):
        s = i / (CIV_TIE_LEVELS - 1)
        t = a_bottom_t + (a_top_t - a_bottom_t) * s
        z = d["hip_z"] + d["torso_h"] * t
        half_w = d["shoulder_w"] * 0.5 * (a_bottom_width + (a_top_width - a_bottom_width) * s)
        rings.append(_ring_points((0.0, center_y, z), half_w, a_depth * 0.5, ROUND_BOX, "z"))
        weights.append(torso_weight(t))
    bottom_z = d["hip_z"] + d["torso_h"] * a_bottom_t
    top_z = d["hip_z"] + d["torso_h"] * a_top_t
    return _with_caps(_tube(rings, (0.0, center_y, bottom_z), (0.0, center_y, top_z)), weights)


def _add_civilian_body(cloth: BodyData, c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> None:
    add_piece(cloth, "Top", _civ_top(c, p, d), MATERIAL_CIV_TOP)
    for name, built, material in (("Sleeve", _civ_sleeve(c, p, d), MATERIAL_CIV_TOP),
                                  ("Trouser", _civ_trouser(c, p, d), MATERIAL_CIV_BOTTOM),
                                  ("Shoe", _civ_shoe(c, p, d), MATERIAL_CIV_SHOES)):
        add_piece(cloth, f"{name}_L", built, material)
        add_piece(cloth, f"{name}_R", _mirror(*built), material)


def build_civilian(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """服の型 "civilian" の組み立て関数。上着(T シャツ・作業着)・袖・ズボン・靴."""
    d = body_landmarks(body_params)
    cloth = new_garment(d)
    _add_civilian_body(cloth, c, body_params, d)
    return cloth


def build_business(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """服の型 "business" の組み立て関数。背広(私服と同じ作り)に、胸のシャツとネクタイを足す."""
    d = body_landmarks(body_params)
    p = body_params
    cloth = new_garment(d)
    _add_civilian_body(cloth, c, p, d)
    add_piece(cloth, "Shirt", _civ_front_panel(c, p, d, c["shirt_bottom"], 1.0, c["shirt_bottom_width"],
                                               c["shirt_top_width"], c["shirt_depth"], 0.0), MATERIAL_CIV_SHIRT)
    add_piece(cloth, "Tie", _civ_front_panel(c, p, d, c["tie_bottom"], c["tie_top"], c["tie_bottom_width"],
                                             c["tie_top_width"], c["tie_depth"], c["shirt_depth"]), MATERIAL_CIV_TIE)
    return cloth


def _hardhat_sphere(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> tuple[Vec3, float, float]:
    """作業員のヘルメットの球の (中心, 半径, 切り口の仰角).

    頭の hat_base より上(髪を含む)がどこも hat_gap 以上離れて収まる大きさにする(宇宙服のヘルメットと同じ求め方)。
    切り口は hat_base の高さで、眉より上に置いて顔を隠さない。
    """
    _, _, cy, chin_z = head_section(p, d, 0.0)
    _, _, _, top_z = head_section(p, d, 1.0)
    center = (0.0, cy, chin_z + (top_z - chin_z) * c["hat_center"])
    reach = 0.0
    for i in range(HEAD_SAMPLE_LEVELS + 1):
        t = c["hat_base"] + (1.0 - c["hat_base"]) * i / HEAD_SAMPLE_LEVELS
        for j in range(HEAD_SAMPLE_SEGMENTS):
            point = _head_point(p, d, t, 2.0 * math.pi * j / HEAD_SAMPLE_SEGMENTS, 0.0)
            reach = max(reach, math.dist(point, center))
    radius = reach + c["hat_gap"]
    base_z = head_section(p, d, c["hat_base"])[3]
    rise = (base_z - center[2]) / radius
    if not -1.0 < rise < 1.0:
        raise ValueError(f"ヘルメットの切り口(hat_base)が球の外(高さの比 {rise:.3f})。hat_center を見直す")
    return center, radius, math.asin(rise)


def _hardhat(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    center, radius, opening = _hardhat_sphere(c, p, d)
    return _head_solid(sphere_dome(center, radius, opening, HAT_SEGMENTS, HAT_LEVELS))


def _hardhat_brim(c: dict[str, float], p: dict[str, float], d: dict[str, float]) -> Built:
    """ヘルメットの切り口に付けた平たいつば。内側の縁は殻の中に入れ、外へ brim_out だけ張り出す."""
    center, radius, opening = _hardhat_sphere(c, p, d)
    rim = radius * math.cos(opening)
    z = center[2] + radius * math.sin(opening)
    half = c["brim_out"] * 0.5
    return _head_solid(torus((center[0], center[1], z), rim + half, half + c["brim_embed"], c["brim_thickness"], "z",
                             HAT_SEGMENTS, HAT_BRIM_WIRE_SEGMENTS))


def build_hardhat(c: dict[str, float], body_params: dict[str, float]) -> BodyData:
    """服の型 "hardhat" の組み立て関数(頭の部品)。作業員のヘルメットの殻とつば."""
    d = body_landmarks(body_params)
    p = body_params
    cloth = new_garment(d)
    add_piece(cloth, "Hat", _hardhat(c, p, d), MATERIAL_HAT)
    add_piece(cloth, "Brim", _hardhat_brim(c, p, d), MATERIAL_HAT)
    return cloth
