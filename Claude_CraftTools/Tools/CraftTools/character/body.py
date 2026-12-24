"""素体のメッシュを、パラメータから組み立てる。

出典: PandoraJack の Tools/AssetGen/character/body_mesh.py(SOLDUSK の body_mesh.py に torso_weight を足したもの)。
2026-10-07 に移植。計算は元のまま(頂点・面・ウェイト・UV が元と一致することを確かめてある)。

この module の肝は **build() が bpy を一切使わない**ことにある。
頂点と面を素の Python で組み立てて返すだけなので、

    base  = build(body_spec.merged())
    heavy = build(body_spec.merged(variant="Heavy"))

のように違うパラメータで呼べば、**頂点数も並び順も同一で、位置だけが違う形**が
得られる。これがそのままシェイプキー(ブレンドシェイプ)になる。

体が箱の寄せ集めではなく断面リングの積み重ね(ロフト)なのは、
パラメータを変えたときに滑らかに太さが変わってほしいため。
箱だと「太らせる」が「箱が大きくなる」にしかならず、体に見えない。

座標系は Blender に合わせる(Z が上 / -Y が正面)。原点は足元。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from character.body_spec import CROWN_START, ROUND_FOOT, ROUND_HEAD, ROUND_LIMB, ROUND_TORSO, SEG

Vec3 = tuple[float, float, float]
Weights = tuple[tuple[str, float], ...]


# ----------------------------------------------------------------------
# 断面リング
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class Ring:
    """チューブを構成する断面ひとつ。

    ra / rb は軸によって割り当てが変わる:
      axis="z" … ra が X(幅)、rb が Y(奥行き)
      axis="x" … ra が Y(奥行き)、rb が Z(高さ)
    """

    center: Vec3
    ra: float
    rb: float
    roundness: float
    weights: Weights


@dataclass
class Part:
    """ひとつながりのチューブ。両端はキャップで塞ぐ。

    cap_* は**メートルの実寸**で指定する。半径に対する比にすると、
    頭頂のように「全高ちょうどで終わってほしい」箇所を合わせられない。
    """

    name: str
    axis: str
    rings: list[Ring]
    cap_bottom: float = 0.0   # 軸の負方向へ膨らませる量(m)
    cap_top: float = 0.0      # 軸の正方向へ膨らませる量(m)


@dataclass
class PartRange:
    """結合後のメッシュの中で、ひとつの部位が占める範囲。

    法線が裏返っていないかを部位ごとに検証したり(鏡映の巻き戻し忘れ対策)、
    頭だけに UV を張ったりするために持つ。
    """

    name: str
    face_start: int
    face_end: int
    vert_start: int
    vert_end: int


@dataclass
class BodyData:
    """組み上がった素体。"""

    verts: list[Vec3] = field(default_factory=list)
    faces: list[tuple[int, ...]] = field(default_factory=list)
    weights: list[Weights] = field(default_factory=list)
    landmarks: dict[str, float] = field(default_factory=dict)
    parts: list[PartRange] = field(default_factory=list)

    # 頂点ごとの UV。顔テクスチャを頭に貼るために使う
    uvs: list[tuple[float, float]] = field(default_factory=list)

    # 面ごとのマテリアル番号(MATERIAL_SKIN / MATERIAL_FACE)
    materials: list[int] = field(default_factory=list)


# マテリアルのスロット番号。
#
# 顔だけを別スロットにするのは、**平面投影した UV が頭の後ろにも回り込む**ため。
# 頭全体を顔テクスチャにすると、後頭部にも顔が出る。
# 前を向いている面だけを顔スロットにして、残りは無地の肌にする。
#
# 顔テクスチャの地色は白で、肌マテリアルと同じ色を掛けるので、
# 2つのスロットの境目は色が一致して見えない。
MATERIAL_SKIN: int = 0
MATERIAL_FACE: int = 1


def _superellipse(value: float, roundness: float) -> float:
    """cos / sin を角ばらせる。roundness=2.0 で素の楕円になる。"""
    exponent = 2.0 / roundness
    return math.copysign(abs(value) ** exponent, value)


def _ring_points(ring: Ring, axis: str) -> list[Vec3]:
    """リング1枚を SEG 個の頂点に展開する。

    並びは軸の正方向から見て反時計回り。面を張るときの巻き方向はこれに依存する。
    """
    cx, cy, cz = ring.center
    points: list[Vec3] = []

    for i in range(SEG):
        angle = 2.0 * math.pi * i / SEG
        u = ring.ra * _superellipse(math.cos(angle), ring.roundness)
        v = ring.rb * _superellipse(math.sin(angle), ring.roundness)

        if axis == "z":
            points.append((cx + u, cy + v, cz))
        elif axis == "x":
            points.append((cx, cy + u, cz + v))
        else:
            raise ValueError(f"未対応の軸: {axis}")

    return points


def _build_part(part: Part) -> tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]:
    """Part をローカルな頂点・面・ウェイトに展開する。

    頂点の並びは [リング0 … リングN-1, 手前キャップの中心, 奥キャップの中心]。
    この順序が体格バリアント間で一致していることが、シェイプキー成立の条件になる。
    """
    rings = part.rings
    if len(rings) < 2:
        raise ValueError(f"{part.name}: リングが2枚未満では筒にならない")

    verts: list[Vec3] = []
    weights: list[Weights] = []
    for ring in rings:
        verts.extend(_ring_points(ring, part.axis))
        weights.extend([ring.weights] * SEG)

    faces: list[tuple[int, ...]] = []

    # --- 側面 ---
    for i in range(len(rings) - 1):
        lower = i * SEG
        upper = (i + 1) * SEG
        for j in range(SEG):
            k = (j + 1) % SEG
            faces.append((lower + j, lower + k, upper + k, upper + j))

    # --- 両端のキャップ ---
    # 中心を軸方向へ少し押し出すと、端が平らな切り口ではなく丸みになる。
    axis_index = {"z": 2, "x": 0}[part.axis]

    def offset_center(ring: Ring, amount: float, sign: float) -> Vec3:
        center = list(ring.center)
        center[axis_index] += sign * amount
        return (center[0], center[1], center[2])

    bottom_index = len(verts)
    verts.append(offset_center(rings[0], part.cap_bottom, -1.0))
    weights.append(rings[0].weights)

    top_index = len(verts)
    verts.append(offset_center(rings[-1], part.cap_top, 1.0))
    weights.append(rings[-1].weights)

    last = (len(rings) - 1) * SEG
    for j in range(SEG):
        k = (j + 1) % SEG
        faces.append((bottom_index, k, j))              # 法線が外(軸の負方向)を向く順
        faces.append((top_index, last + j, last + k))   # 同じく軸の正方向

    return verts, faces, weights


def _mirror(
    verts: list[Vec3],
    faces: list[tuple[int, ...]],
    weights: list[Weights],
) -> tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]:
    """X を反転して左右を作り分ける。

    鏡映すると面の巻き方向が裏返るので、頂点順も逆にして法線を外向きへ戻す。
    忘れると、片側だけ内側が見えるモデルになる。
    ボーン名の Left も Right へ読み替える。
    """
    mirrored_verts = [(-x, y, z) for (x, y, z) in verts]
    mirrored_faces = [tuple(reversed(face)) for face in faces]
    mirrored_weights = [
        tuple((name.replace("Left", "Right"), value) for name, value in w)
        for w in weights
    ]
    return mirrored_verts, mirrored_faces, mirrored_weights


# ----------------------------------------------------------------------
# 寸法の導出
# ----------------------------------------------------------------------

def derive(p: dict[str, float]) -> dict[str, float]:
    """比率のパラメータから、実寸(メートル)とボーンの位置を出す。

    高さの積み上げは 足 → 脚 → 胴 → 首 → 頭 で全高ちょうどになる。
    体格パラメータは太さ・幅にしか掛からないので、ここで出る `*_z` の値は
    体格を変えても動かない(build_soldier.py がそれを検証する)。
    """
    total = p["total_height"]
    head_h = total / p["head_ratio"]
    head_w = head_h * p["head_width"]
    head_d = head_h * p["head_depth"]

    # 肩幅だけは体格で動く。胴の奥行きと腰幅は「動く前の肩幅」を基準にする
    # (肩を広げただけで体が分厚くなったり腰が太ったりしないように)
    base_shoulder_w = head_w * p["shoulder_width"]
    shoulder_w = base_shoulder_w * p["shoulder_scale"]
    torso_d = base_shoulder_w * p["torso_depth"]
    hip_w = base_shoulder_w * p["hip_ratio"]

    neck_h = head_h * p["neck_ratio"]

    arm_t = head_w * p["arm_thickness"]
    arm_len = total * p["arm_length"]
    leg_t = head_w * p["leg_thickness"]
    foot_len = head_w * p["foot_length"]
    foot_w = leg_t * p["foot_width"]
    foot_h = leg_t * 0.62

    # 股下(足裏から股まで)を先に決め、胴はその残りとする。
    # 見た目に効くのは脚の長さなので、そちらを直接指定できる形にしている
    inseam = total * p["leg_ratio"]
    leg_len = inseam - foot_h
    if leg_len <= 0.0:
        raise ValueError(
            f"パラメータが不正: 脚の長さが 0 以下になる(leg_ratio={p['leg_ratio']} が小さすぎる)")

    torso_h = total - head_h - neck_h - inseam
    if torso_h <= 0.0:
        raise ValueError(
            f"パラメータが不正: 胴の高さが 0 以下になる "
            f"(leg_ratio={p['leg_ratio']} か head_ratio={p['head_ratio']} を見直す)")

    shin_len = leg_len * 0.48
    thigh_len = leg_len - shin_len

    hip_z = foot_h + leg_len
    shoulder_z = hip_z + torso_h
    neck_top_z = shoulder_z + neck_h

    lower_torso_h = torso_h * 0.45
    upper_torso_h = torso_h - lower_torso_h

    upper_arm_len = arm_len * 0.48
    fore_arm_len = arm_len * 0.38
    hand_len = arm_len - upper_arm_len - fore_arm_len

    arm_root_x = shoulder_w * 0.5
    arm_z = shoulder_z - upper_torso_h * 0.32
    leg_x = hip_w * 0.26

    return {
        "total": total,
        "head_h": head_h,
        "head_w": head_w,
        "head_d": head_d,
        "shoulder_w": shoulder_w,
        "torso_d": torso_d,
        "hip_w": hip_w,
        "torso_h": torso_h,
        "neck_h": neck_h,
        "arm_t": arm_t,
        "leg_t": leg_t,
        "foot_len": foot_len,
        "foot_w": foot_w,
        "foot_h": foot_h,
        "shin_len": shin_len,
        "thigh_len": thigh_len,
        "upper_arm_len": upper_arm_len,
        "fore_arm_len": fore_arm_len,
        "hand_len": hand_len,

        # --- ボーンを置く位置(body_rig.py が使う) ---
        "hip_z": hip_z,
        "spine_z": hip_z + lower_torso_h,
        "chest_z": hip_z + lower_torso_h + upper_torso_h * 0.45,
        "neck_z": shoulder_z,
        "head_z": neck_top_z,
        "head_top_z": neck_top_z + head_h,
        # 頭頂を盛り上げた高さ(m)。実際の頭頂は head_top_z よりこれだけ高い(ボーンは head_top_z のまま)
        "crown_h": head_h * p["crown_rise"] * p["head_scale"],
        "shoulder_z": shoulder_z,
        "arm_z": arm_z,
        "shoulder_x": arm_root_x,
        "elbow_x": arm_root_x + upper_arm_len,
        "wrist_x": arm_root_x + upper_arm_len + fore_arm_len,
        "hand_end_x": arm_root_x + upper_arm_len + fore_arm_len + hand_len,
        "leg_x": leg_x,
        "knee_z": foot_h + shin_len,
        "ankle_z": foot_h,
        "toe_y": -foot_len * 0.60,
    }


# ----------------------------------------------------------------------
# 部位ごとの組み立て
# ----------------------------------------------------------------------

# 胴の断面。
# (高さ比, 肩側への寄り, 幅の係数, 奥行きの係数, ウエストの効き, 胸の効き, 腹の効き)
#
# 上の2枚は肩を落とすためにある。最上段まで肩幅のままだと角が立ち、
# 「箱に腕が刺さっている」ように見える。
#
# 服もこの断面をなぞるので、モジュールの定数として外から読めるようにしてある
# (`torso_section`)。服が体の断面と食い違うと、体格を変えたときに体が服を突き抜ける。
TORSO_PROFILE: list[tuple[float, float, float, float, float, float, float]] = [
    (0.00, 0.00, 0.92, 0.86, 0.20, 0.00, 0.15),   # 腰の底
    (0.14, 0.00, 1.00, 0.95, 0.55, 0.00, 0.70),   # 腰
    (0.32, 0.06, 0.90, 0.84, 1.00, 0.00, 1.00),   # ウエスト
    (0.52, 0.42, 0.99, 0.93, 0.50, 0.30, 0.75),
    (0.72, 0.80, 1.02, 1.00, 0.00, 1.00, 0.20),   # 胸
    (0.86, 0.97, 1.00, 0.98, 0.00, 0.85, 0.00),   # 肩
    (0.94, 1.00, 0.93, 0.91, 0.00, 0.60, 0.00),
    (1.00, 1.00, 0.78, 0.74, 0.00, 0.35, 0.00),   # 肩の丸み
]

TORSO_BONES: list[Weights] = [
    (("Hips", 1.0),),
    (("Hips", 1.0),),
    (("Hips", 0.55), ("Spine", 0.45)),
    (("Spine", 1.0),),
    (("Spine", 0.35), ("Chest", 0.65)),
    (("Chest", 1.0),),
    (("Chest", 1.0),),
    (("Chest", 1.0),),
]


def torso_weight(a_t: float) -> Weights:
    """胴の高さの割合 a_t(0 が腰の底、1 が肩の上)での、素体の胴のウェイト。

    いちばん近い断面(TORSO_PROFILE)のウェイトを返す。服がこれを使えば、
    素体のウェイト表を変えたときに服も同じように追従する(服側に表を写すとずれる)。
    """
    index = min(range(len(TORSO_PROFILE)), key=lambda i: abs(TORSO_PROFILE[i][0] - a_t))
    return TORSO_BONES[index]


def _torso_ring_values(
    p: dict[str, float], d: dict[str, float],
    a_entry: tuple[float, float, float, float, float, float, float],
) -> tuple[Vec3, float, float]:
    """胴の断面ひとつぶんの (中心, x半径, y半径) を出す。

    `_torso()` と `torso_section()` が同じ計算を使うための関数。
    ここを2か所に書くと、服と体の断面が静かに食い違う。
    """
    t, lean, wx, wy, waist_f, chest_f, belly_f = a_entry

    hip_rx = d["hip_w"] * 0.5
    sh_rx = d["shoulder_w"] * 0.5
    ry = d["torso_d"] * 0.5

    waist_k = 1.0 + (p["waist"] - 1.0) * waist_f
    chest_k = 1.0 + (p["chest"] - 1.0) * chest_f
    bulk = p["bulk"]

    rx = (hip_rx + (sh_rx - hip_rx) * lean) * wx * waist_k * chest_k * bulk
    depth = ry * wy * waist_k * chest_k * bulk

    # 腹は奥行きを増やすだけでなく、中心ごと前(-Y)へ寄せる。
    # 半径だけ増やすと背中側にも同じだけ出てしまい、猫背に見える
    belly = p["belly"] * belly_f
    depth += d["hip_w"] * 0.13 * belly
    cy = -d["hip_w"] * 0.09 * belly

    center = (0.0, cy, d["hip_z"] + d["torso_h"] * t)
    return center, rx, depth


def torso_section(
    p: dict[str, float], d: dict[str, float], a_t: float
) -> tuple[float, float, float, float]:
    """胴の断面を高さの割合から返す。

    戻り値は (x半径, y半径, 中心のy, z)。`a_t` は 0 が腰の底、1.0 が肩の上。
    服が体に沿うために使う。**体格を変えたら服も自動で追従する。**
    """
    t = min(max(a_t, 0.0), 1.0)
    entry = _interpolate_profile(TORSO_PROFILE, t)
    center, rx, ry = _torso_ring_values(p, d, entry)
    return rx, ry, center[1], center[2]


def _interpolate_profile(
    a_profile: list[tuple[float, ...]], a_t: float
) -> tuple[float, ...]:
    """断面の表を高さで線形補間する。先頭の要素が高さ比であること。"""
    if a_t <= a_profile[0][0]:
        return a_profile[0]

    for i in range(len(a_profile) - 1):
        low = a_profile[i]
        high = a_profile[i + 1]
        if low[0] <= a_t <= high[0]:
            span = max(high[0] - low[0], 1.0e-9)
            k = (a_t - low[0]) / span
            return tuple(lo + (hi - lo) * k for lo, hi in zip(low, high))

    return a_profile[-1]


def _torso(p: dict[str, float], d: dict[str, float]) -> Part:
    """腰から肩まで。ウエストのくびれと腹の張り出しをここで作る。"""
    rings: list[Ring] = []
    for entry, weights in zip(TORSO_PROFILE, TORSO_BONES):
        center, rx, ry = _torso_ring_values(p, d, entry)
        rings.append(Ring(
            center=center, ra=rx, rb=ry,
            roundness=ROUND_TORSO, weights=weights))

    return Part("Torso", "z", rings)


def _neck(p: dict[str, float], d: dict[str, float]) -> Part:
    """首。上下とも隣の部位に少し食い込ませて、継ぎ目が開かないようにする。"""
    # 頭を縮めたときに首だけ太いままだと不自然なので、半分だけ追従させる
    radius = (d["head_w"] * 0.21
              * (1.0 + (p["bulk"] - 1.0) * 0.6)
              * (1.0 + (p["head_scale"] - 1.0) * 0.5))
    depth_ratio = d["head_d"] / d["head_w"]

    rings = [
        Ring(center=(0.0, 0.0, d["shoulder_z"] - d["neck_h"] * 0.45),
             ra=radius * 1.24, rb=radius * 1.24 * depth_ratio,
             roundness=ROUND_LIMB, weights=(("Chest", 0.5), ("Neck", 0.5))),
        Ring(center=(0.0, 0.0, d["head_z"] + d["head_h"] * 0.10),
             ra=radius, rb=radius * depth_ratio,
             roundness=ROUND_LIMB, weights=(("Neck", 0.65), ("Head", 0.35))),
    ]
    return Part("Neck", "z", rings)


# 頭の断面。(高さの割合, 半径の倍率)。
#
# 髪もこの形をなぞるので、モジュールの定数として外から読めるようにしてある
# (`head_section`)。髪が頭の形と食い違うと、地肌が透けたり髪が浮いたりする。
HEAD_PROFILE: list[tuple[float, float]] = [
    (0.00, 0.34),   # あご先
    (0.10, 0.64),
    (0.24, 0.88),   # ここから上が顔の帯
    (0.40, 0.99),
    (0.56, 1.00),
    (0.70, 0.98),   # ここまで半径を保つ
    (0.80, 0.93),
    (0.88, 0.82),
    (0.94, 0.64),
    (0.98, 0.40),   # 頭頂の手前。残りはキャップで閉じる
]


def _crown_shape(p: dict[str, float], a_t: float, a_k: float) -> tuple[float, float]:
    """頭頂の形(crown_rise / crown_taper)を掛けた (高さの割合, 半径の倍率) を返す.

    CROWN_START より上だけを、上へ引き伸ばして(頭頂は 1 + crown_rise に来る)上ほど細らせる。
    頭のメッシュ(_head)と断面(head_section)の両方がここを通るので、髪と服も同じ形をなぞる。
    既定値(どちらも 0)では a_t・a_k をそのまま返す(手本の形を1ビットも変えないため、式も 0 で恒等になる形にしてある)。
    """
    if a_t <= CROWN_START:
        return a_t, a_k
    s = (a_t - CROWN_START) / (1.0 - CROWN_START)
    return a_t + p["crown_rise"] * s, a_k * (1.0 - p["crown_taper"] * s * s)


def head_section(
    p: dict[str, float], d: dict[str, float], a_t: float
) -> tuple[float, float, float, float]:
    """頭の断面を高さの割合から返す。

    戻り値は (x半径, y半径, 中心のy, z)。`a_t` は 0 があご先、1.0 が頭頂。
    髪が頭の表面に沿うために使う。**頭の形を変えたら髪も自動で追従する。**
    頭頂を盛り上げた(crown_rise)ときも `a_t` の意味は変わらず、1.0 が盛り上げた頭頂になる(z が高くなる)。
    """
    scale = p["head_scale"]
    t = min(max(a_t, 0.0), 1.0)

    # プロファイルを線形補間する
    k = HEAD_PROFILE[-1][1]
    for i in range(len(HEAD_PROFILE) - 1):
        t0, k0 = HEAD_PROFILE[i]
        t1, k1 = HEAD_PROFILE[i + 1]
        if t0 <= t <= t1:
            span = max(t1 - t0, 1.0e-9)
            k = k0 + (k1 - k0) * (t - t0) / span
            break
    else:
        if t < HEAD_PROFILE[0][0]:
            k = HEAD_PROFILE[0][1]

    height, k = _crown_shape(p, t, k)
    rx = d["head_w"] * 0.5 * scale * k
    ry = d["head_d"] * 0.5 * scale * k
    cy = -d["head_d"] * 0.03 * scale
    z = d["head_z"] + d["head_h"] * height * scale

    return rx, ry, cy, z


def _head(p: dict[str, float], d: dict[str, float]) -> Part:
    """頭。第2段で顔テクスチャを貼る前提の、のっぺりした形。

    断面の取り方に注意がある。回転楕円体を素直に使うと、目の高さから下で
    断面半径がどんどん小さくなり、**顔の面が奥へ逃げてうつむいて見える**。
    顔にあたる帯(t=0.26〜0.72)では半径をほぼ一定に保ち、
    あご先の直前だけ一気にすぼめている。
    """
    # 頭の大きさは、あご(head_z)を固定したまま上へ伸び縮みさせる。
    # あごの位置を動かすと首から頭が外れるため、基準点は必ず下端に置く。
    scale = p["head_scale"]
    rx = d["head_w"] * 0.5 * scale
    ry = d["head_d"] * 0.5 * scale
    cy = -d["head_d"] * 0.03 * scale   # わずかに前へ。首の真上より前にあるほうが人に見える

    rings = [
        Ring(center=(0.0, cy, d["head_z"] + d["head_h"] * height * scale),
             ra=rx * k, rb=ry * k, roundness=ROUND_HEAD,
             weights=(("Head", 1.0),))
        for height, k in (_crown_shape(p, t, k) for t, k in HEAD_PROFILE)
    ]
    # 基準形では、頭頂のキャップが全高ちょうど(head_top_z)で終わる。
    # ここがずれると、モデルの実寸が total_height と食い違う。
    # head_scale・crown_rise を掛けたときだけは、全高が意図的に変わる(= 身長差・高い頭頂になる)。
    # 頭頂を盛り上げたときは、キャップも上側と同じ割合で引き伸ばす(頭頂がちょうど 1 + crown_rise に来る)
    return Part("Head", "z", rings,
                cap_bottom=d["head_h"] * 0.04 * scale,
                cap_top=d["head_h"] * 0.02 * scale * (1.0 + p["crown_rise"] / (1.0 - CROWN_START)))


def _arm_profile(
    p: dict[str, float], d: dict[str, float]
) -> list[tuple[float, float, float, Weights]]:
    """左腕の断面の表。(X座標, 奥行き半径, 高さ半径, ボーン)。

    袖もこの表をなぞるので、外から読めるようにしてある。
    """
    a = d["arm_t"] * 0.5 * p["limb"]
    base_x = d["shoulder_w"] * 0.5
    upper = d["upper_arm_len"]
    fore = d["fore_arm_len"]
    hand = d["hand_len"]

    return [
        (base_x * 0.82, a * 1.24, a * 1.32, (("LeftShoulder", 0.30), ("LeftUpperArm", 0.70))),
        (base_x + upper * 0.25, a * 1.05, a * 1.10, (("LeftUpperArm", 1.0),)),
        (base_x + upper * 0.75, a * 0.93, a * 0.97, (("LeftUpperArm", 1.0),)),
        (base_x + upper, a * 0.90, a * 0.94, (("LeftUpperArm", 0.5), ("LeftLowerArm", 0.5))),
        (base_x + upper + fore * 0.45, a * 0.84, a * 0.86, (("LeftLowerArm", 1.0),)),
        (base_x + upper + fore, a * 0.72, a * 0.74, (("LeftLowerArm", 0.5), ("LeftHand", 0.5))),
        (base_x + upper + fore + hand * 0.55, a * 1.00, a * 0.74, (("LeftHand", 1.0),)),
        (base_x + upper + fore + hand, a * 0.94, a * 0.70, (("LeftHand", 1.0),)),
    ]


def arm_section(
    p: dict[str, float], d: dict[str, float], a_x: float
) -> tuple[float, float]:
    """腕の断面を**X座標**から返す。戻り値は (奥行き半径, 高さ半径)。

    腕は X 方向へ伸びるので、高さではなく X で引く。袖が腕に沿うために使う。
    """
    table = [(x, ra, rb) for x, ra, rb, _ in _arm_profile(p, d)]
    entry = _interpolate_profile(table, a_x)
    return entry[1], entry[2]


def _arm(p: dict[str, float], d: dict[str, float]) -> Part:
    """左腕(T ポーズ・+X 方向)。右腕は _mirror で作る。

    手は T ポーズで手のひらが下を向く想定なので、
    前後(Y)に広く、上下(Z)に薄い断面にしている。
    """
    rings = [
        Ring(center=(x, 0.0, d["arm_z"]), ra=ra, rb=rb,
             roundness=ROUND_LIMB, weights=weights)
        for x, ra, rb, weights in _arm_profile(p, d)
    ]
    # 指先は丸める程度に留める。押し出しすぎると手がヒレのように尖る
    return Part("Arm", "x", rings, cap_bottom=0.0,
                cap_top=d["arm_t"] * 0.5 * p["limb"] * 0.34)


# 親指(Character.thumbs)。T ポーズの左手(手のひらが下・指先が +X)の、親指側(手前 = -Y)の側面から生やす。
# 付け根の位置は腕の太さ(体格の limb を掛ける前)と手の長さに対する割合。付け根はボーンの位置なので体格で動かさない
THUMB_ROOT_ALONG: float = 0.22     # 手首からの距離(手の長さに対する割合)
THUMB_ROOT_FRONT: float = 0.70     # 手前(-Y)へのずれ(腕の半径に対する割合)。手の側面より内に埋める
THUMB_ROOT_DOWN: float = 0.15      # 手のひら側(-Z)へのずれ(腕の半径に対する割合)
THUMB_LENGTH: float = 0.60         # 長さ(手の長さに対する割合)
# 素立ちでの向き。指先の向き(+X)から手前(-Y)へ開く角度。拳の横に添えた親指に見える角度にする
# (0 だと手の側面に貼り付いて見えず、90 だと常にサムズアップに見える)
THUMB_SPREAD_DEG: float = 35.0
# 断面(腕の半径 × limb に対する割合)。(付け根からの位置の割合, 奥行き半径, 高さ半径)。先へ向かって少し細る
THUMB_PROFILE: tuple[tuple[float, float, float], ...] = (
    (0.0, 0.40, 0.36),
    (0.45, 0.42, 0.37),
    (0.85, 0.36, 0.32),
)
THUMB_TIP_CAP: float = 0.32         # 先の丸み(腕の半径 × limb に対する割合)


def thumb_landmarks(d: dict[str, float]) -> dict[str, Vec3]:
    """左の親指の付け根と先(ボーンの頭と尾)。右は X を反転する。素体と blender/rig.py の両方が使う."""
    a = d["arm_t"] * 0.5
    hand = d["hand_len"]
    root = (d["wrist_x"] + hand * THUMB_ROOT_ALONG, -a * THUMB_ROOT_FRONT, d["arm_z"] - a * THUMB_ROOT_DOWN)
    angle = math.radians(THUMB_SPREAD_DEG)
    length = hand * THUMB_LENGTH
    tip = (root[0] + length * math.cos(angle), root[1] - length * math.sin(angle), root[2])
    return {"root": root, "tip": tip}


def _thumb(p: dict[str, float], d: dict[str, float]) -> tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]:
    """左の親指。+X 向きの筒を作ってから、付け根を中心に THUMB_SPREAD_DEG だけ手前へ回す(Part は軸に沿った筒しか作れないため)."""
    a = d["arm_t"] * 0.5 * p["limb"]
    marks = thumb_landmarks(d)
    root = marks["root"]
    length = math.dist(root, marks["tip"])
    weights: Weights = (("LeftPollex", 1.0),)
    rings = [Ring(center=(length * t, 0.0, 0.0), ra=a * ra, rb=a * rb, roundness=ROUND_LIMB, weights=weights)
             for t, ra, rb in THUMB_PROFILE]
    verts, faces, vertex_weights = _build_part(Part("Thumb", "x", rings, cap_top=a * THUMB_TIP_CAP))

    # Z まわりに -angle 回すと +X が手前(-Y)へ開く
    angle = math.radians(THUMB_SPREAD_DEG)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    placed = [(root[0] + x * cos_a + y * sin_a, root[1] - x * sin_a + y * cos_a, root[2] + z) for x, y, z in verts]
    return placed, faces, vertex_weights


def _leg_profile(
    p: dict[str, float], d: dict[str, float]
) -> list[tuple[float, float, float, Weights]]:
    """左脚の断面の表。(z, x半径, y半径, ボーン)。

    ズボンもこの表をなぞるので、外から読めるようにしてある。
    """
    l = d["leg_t"] * 0.5 * p["limb"]
    ankle = d["ankle_z"]
    knee = d["knee_z"]
    shin = d["shin_len"]
    thigh = d["thigh_len"]

    return [
        (ankle, l * 0.62, l * 0.62, (("LeftFoot", 0.35), ("LeftLowerLeg", 0.65))),
        (ankle + shin * 0.35, l * 0.82, l * 0.86, (("LeftLowerLeg", 1.0),)),
        (ankle + shin * 0.72, l * 0.92, l * 0.98, (("LeftLowerLeg", 1.0),)),
        (knee, l * 0.88, l * 0.90, (("LeftLowerLeg", 0.5), ("LeftUpperLeg", 0.5))),
        (knee + thigh * 0.35, l * 1.00, l * 1.02, (("LeftUpperLeg", 1.0),)),
        (knee + thigh * 0.75, l * 1.12, l * 1.14, (("LeftUpperLeg", 1.0),)),
        (d["hip_z"] + d["torso_h"] * 0.05, l * 1.18, l * 1.16,
         (("LeftUpperLeg", 0.7), ("Hips", 0.3))),
    ]


def leg_section(
    p: dict[str, float], d: dict[str, float], a_z: float
) -> tuple[float, float]:
    """脚の断面を**高さ(z)**から返す。戻り値は (x半径, y半径)。

    胴と違って割合ではなく実寸の z で引く。ズボンが脚に沿うために使う。
    """
    profile = _leg_profile(p, d)
    table = [(z, ra, rb) for z, ra, rb, _ in profile]
    entry = _interpolate_profile(table, a_z)
    return entry[1], entry[2]


def _leg(p: dict[str, float], d: dict[str, float]) -> Part:
    """左脚(足首から股まで)。右脚は _mirror で作る。"""
    x = d["leg_x"]
    rings = [
        Ring(center=(x, 0.0, z), ra=ra, rb=rb, roundness=ROUND_LIMB, weights=weights)
        for z, ra, rb, weights in _leg_profile(p, d)
    ]
    # 足首側のキャップは靴の中に隠れる程度に留める
    return Part("Leg", "z", rings, cap_bottom=d["leg_t"] * 0.5 * p["limb"] * 0.30)


def _foot(p: dict[str, float], d: dict[str, float]) -> Part:
    """左足(靴)。前に伸びるので、リングの中心を -Y へずらして表現する。"""
    x = d["leg_x"]
    half_w = d["foot_w"] * 0.5
    half_len = d["foot_len"] * 0.5
    height = d["foot_h"]

    profile: list[tuple[float, float, float, float, Weights]] = [
        (0.0, -d["foot_len"] * 0.16, 0.92, 0.98, (("LeftFoot", 1.0),)),
        (height * 0.55, -d["foot_len"] * 0.13, 1.00, 0.95, (("LeftFoot", 1.0),)),
        (height * 1.08, -d["foot_len"] * 0.02, 0.80, 0.60,
         (("LeftFoot", 0.7), ("LeftLowerLeg", 0.3))),
    ]

    rings = [
        Ring(center=(x, cy, z), ra=half_w * wx, rb=half_len * wy,
             roundness=ROUND_FOOT, weights=weights)
        for z, cy, wx, wy, weights in profile
    ]
    return Part("Foot", "z", rings)


# ----------------------------------------------------------------------
# 全体の組み立て
# ----------------------------------------------------------------------

def build(p: dict[str, float], thumbs: bool = False) -> BodyData:
    """パラメータ(body_spec.merged() の結果)から素体を組み立てる。

    部位を作る順序と、各部位のリング数・分割数はパラメータに依存しない。
    したがって、どのパラメータで呼んでも頂点数と並び順は同一になる。

    thumbs が True なら、最後に左右の親指(Thumb_L / Thumb_R)を足す。ほかの部位の頂点の番号は変わらない。
    """
    params = p
    d = derive(params)

    body = BodyData(landmarks=d)

    left_parts = [
        _torso(params, d),
        _neck(params, d),
        _head(params, d),
    ]
    # 左右に分かれる部位。左を作って鏡映で右を作る
    sided_parts = [
        _arm(params, d),
        _leg(params, d),
        _foot(params, d),
    ]

    def append(
        name: str,
        verts: list[Vec3],
        faces: list[tuple[int, ...]],
        weights: list[Weights],
    ) -> None:
        vert_offset = len(body.verts)
        face_start = len(body.faces)

        body.verts.extend(verts)
        body.faces.extend(tuple(i + vert_offset for i in face) for face in faces)
        body.weights.extend(weights)
        body.uvs.extend([(0.0, 0.0)] * len(verts))
        body.materials.extend([MATERIAL_SKIN] * len(faces))

        body.parts.append(PartRange(
            name=name,
            face_start=face_start, face_end=len(body.faces),
            vert_start=vert_offset, vert_end=len(body.verts)))

    for part in left_parts:
        append(part.name, *_build_part(part))

    for part in sided_parts:
        verts, faces, weights = _build_part(part)
        append(f"{part.name}_L", verts, faces, weights)
        append(f"{part.name}_R", *_mirror(verts, faces, weights))

    if thumbs:
        verts, faces, weights = _thumb(params, d)
        append("Thumb_L", verts, faces, weights)
        append("Thumb_R", *_mirror(verts, faces, weights))

    _apply_face_uv(body, params, d)
    return body


def _apply_face_uv(body: BodyData, p: dict[str, float], d: dict[str, float]) -> None:
    """頭に顔テクスチャ用の UV を張り、前を向いた面を顔スロットに割り当てる。

    UV は**頭に対する割合**にする(face_spec と同じ座標系)。
      u … 0.5 + x / 頭の幅   (0 が左端、1 が右端)
      v … (z − あご) / 頭の高さ

    実寸ではなく割合にしてあるので、`BodyProportions` で頭の大きさを変えても
    **顔テクスチャを作り直さなくてよい**。顔は頭に追従して伸び縮みする。
    """
    head = next((part for part in body.parts if part.name == "Head"), None)
    if head is None:
        raise ValueError("頭の部位が見つからない。UV を張れない")

    # 範囲は**メッシュの実寸から取る**。
    # 仕様値(head_z 〜 head_top_z)を使うと、あごのキャップがその下に出るぶん
    # UV が 0〜1 をはみ出し、テクスチャの端が繰り返して顔が二重に出る
    head_verts = body.verts[head.vert_start:head.vert_end]
    xs = [v[0] for v in head_verts]
    zs = [v[2] for v in head_verts]

    x_span = max(max(xs) - min(xs), 1.0e-9)
    z_min, z_max = min(zs), max(zs)
    # 頭頂を盛り上げたぶん(crown_h)は縦の範囲から除く。含めると顔テクスチャが縦に縮み、目と口が下へずれる。
    # 盛り上げた所は V を 1 で止める(テクスチャの最上段 = 額の肌の色が伸びる)。はみ出すと顔が繰り返して出る
    z_span = max(z_max - z_min - d["crown_h"], 1.0e-9)
    center_y = -d["head_d"] * 0.03 * p["head_scale"]

    for index in range(head.vert_start, head.vert_end):
        x, _, z = body.verts[index]
        body.uvs[index] = (0.5 + x / x_span, min((z - z_min) / z_span, 1.0))

    # 前を向いている面だけを顔スロットにする。
    # 面の重心が頭の中心より手前(-Y 側)にあるかで判定する
    for face_index in range(head.face_start, head.face_end):
        face = body.faces[face_index]
        centroid_y = sum(body.verts[i][1] for i in face) / len(face)
        if centroid_y < center_y:
            body.materials[face_index] = MATERIAL_FACE


def bone_names(body: BodyData) -> set[str]:
    """メッシュが参照しているボーン名を集める。"""
    return {name for weights in body.weights for name, _ in weights}


def split_part(body: BodyData, a_name: str) -> tuple[BodyData, BodyData]:
    """部位を1つ抜き出し、(残り, 抜き出した部位) の2つのメッシュに分ける.

    一人称のカメラから頭だけを隠すために使う(Character.separate_head)。部位は閉じた筒で、
    ほかの部位と頂点を共有しないので、頂点と面の範囲を切り出して番号を詰め直すだけで分けられる。
    """
    part = next((p for p in body.parts if p.name == a_name), None)
    if part is None:
        raise ValueError(f"部位 '{a_name}' が無い(あるのは {[p.name for p in body.parts]})")
    for face in body.faces[part.face_start:part.face_end]:
        if any(not (part.vert_start <= i < part.vert_end) for i in face):
            raise ValueError(f"部位 '{a_name}' の面が、部位の外の頂点を使っている。分けられない")

    vert_count = part.vert_end - part.vert_start
    face_count = part.face_end - part.face_start

    def pick(a_values: list, a_start: int, a_end: int, a_inside: bool) -> list:
        return a_values[a_start:a_end] if a_inside else a_values[:a_start] + a_values[a_end:]

    def build(a_inside: bool) -> BodyData:
        # 抜き出す側は頂点番号を vert_start だけ詰め、残す側は部位より後ろの頂点を vert_count だけ詰める
        if a_inside:
            faces = [tuple(i - part.vert_start for i in f) for f in body.faces[part.face_start:part.face_end]]
            parts = [PartRange(part.name, 0, face_count, 0, vert_count)]
        else:
            faces = [tuple(i - vert_count if i >= part.vert_end else i for i in f)
                     for f in body.faces[:part.face_start] + body.faces[part.face_end:]]
            parts = []
            for p in body.parts:
                if p.name == a_name:
                    continue
                face_shift = face_count if p.face_start >= part.face_end else 0
                vert_shift = vert_count if p.vert_start >= part.vert_end else 0
                parts.append(PartRange(p.name, p.face_start - face_shift, p.face_end - face_shift,
                                       p.vert_start - vert_shift, p.vert_end - vert_shift))
        return BodyData(
            verts=pick(body.verts, part.vert_start, part.vert_end, a_inside),
            faces=faces,
            weights=pick(body.weights, part.vert_start, part.vert_end, a_inside),
            landmarks=dict(body.landmarks),
            parts=parts,
            uvs=pick(body.uvs, part.vert_start, part.vert_end, a_inside),
            materials=pick(body.materials, part.face_start, part.face_end, a_inside),
        )

    return build(False), build(True)
