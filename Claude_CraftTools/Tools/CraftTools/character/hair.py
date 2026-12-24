"""髪のメッシュを、頭の形をなぞって組み立てる。

出典: SOLDUSK / PandoraJack の hair_mesh.py(2作品で同一)。2026-10-07 に移植。計算は元のまま。

**bpy は使わない**(body.py と同じ方針)。素の python3 で検証できる。

## 形の作り方

髪は「頭の表面を外へ膨らませた殻」として作る。
断面は `body_mesh.head_section()` から取るので、
**`BodyProportions` で頭の形を変えれば髪も自動で追従する**。

裾(どこまで髪が下りるか)は角度ごとに変える。前髪・横・襟足の3つを指定し、
その間を補間する。これで刈り上げからボブまで同じ仕組みで作れる。

## 閉じた形にする

髪は中身の詰まった塊として作り、裾を扇で塞ぐ。
薄い殻(表だけ)にすると裏側が見えて紙のようになるうえ、
「面が1つしか接していない辺」が残って検証に落ちる。
裾の扇は頭の内側を通るので、外からは見えない。
"""

from __future__ import annotations

import math

from character import body as body_mesh
from character.body import PartRange, Vec3, Weights
from character.body_spec import ROUND_HEAD
from character.hair_spec import BODY_SEG, LEVELS, SCALP_GAP, SEG

# 髪が追従するボーン。頭に剛体的に付ける
HAIR_BONE: str = "Head"


def _smooth_step(a_edge0: float, a_edge1: float, a_value: float) -> float:
    """a_edge0 → a_edge1 で 0 → 1 に滑らかに遷移させる(スカラー版)。"""
    span = a_edge1 - a_edge0
    if abs(span) < 1.0e-9:
        return 0.0 if a_value < a_edge0 else 1.0

    t = min(max((a_value - a_edge0) / span, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _superellipse(a_value: float) -> float:
    """cos / sin を頭の断面と同じだけ角ばらせる(character.body の頭のリングと同じ式)."""
    return math.copysign(abs(a_value) ** (2.0 / ROUND_HEAD), a_value)


def _min_thickness(d: dict[str, float], params: dict[str, float]) -> float:
    """髪が頭にめり込まないために最低限必要な厚み。

    頭も髪も SEG 角形なので、面と面のあいだ(弦の中央)は理想の曲面より内側にへこむ。
    そのへこみ(サジッタ)より薄い髪を載せると、**面の中央だけ地肌が突き抜ける**。

        サジッタ = 半径 × (1 − cos(π/分割数))

    12分割・半径0.21m なら約 7mm。5mm の髪だと必ず突き抜ける
    (実際に坊主で起きた)。分割数を変えても自動で追従するよう、式で持つ。

    見るのは**頭側の分割数**(BODY_SEG)。髪は頭より細かく分割しているが、
    突き抜けるかどうかを決めるのは頭の面のへこみのほう。
    """
    max_radius = d["head_w"] * 0.5 * params["head_scale"]
    sagitta = max_radius * (1.0 - math.cos(math.pi / BODY_SEG))
    return sagitta * 1.25 + SCALP_GAP


def _hem_at(p: dict[str, float], a_segment: int) -> float:
    """その角度での裾の高さ(0=あご先, 1=頭頂)。

    正面は -Y 方向なので、角度の sin が -1 のとき前、+1 のとき後ろになる。

    **前髪の形がここで決まる。**
    前後左右の高さを補間しただけだと、前髪がどの髪型でも
    「額を横切る水平な直線」になり、高さが数%違うだけで見分けが付かない。
    そこで前側にだけ、分け目・丸み・毛先の不揃いを重ねる。

    値が**小さいほど髪が下りてくる**ことに注意(0 があご先)。
    """
    angle = 2.0 * math.pi * a_segment / SEG
    forward = -math.sin(angle)   # 前で +1、後ろで -1、横で 0
    lateral = math.cos(angle)    # 右で +1、左で -1
    side = p["hem_side"]

    if forward >= 0.0:
        # 前へ向かう重み。
        # 素直に forward をそのまま使うと、前から横へ**直線的に**上がっていく。
        # ボブの「ぱっつん」のように、正面は水平のまま横で一気に落とす形が作れない。
        # fringe_flat を上げると、正面の帯が平らになり、外側で急に落ちる
        blunt = _smooth_step(0.45, 0.80, forward)
        weight = forward + (blunt - forward) * p["fringe_flat"]
        hem = side + (p["hem_front"] - side) * weight
    else:
        hem = side + (p["hem_back"] - side) * (-forward)

    # 以下は前側だけに効かせる。後頭部に分け目を作っても見えない
    front_weight = max(forward, 0.0)
    if front_weight <= 0.0:
        return hem

    # --- 分け目(七三分けなど) ---
    #
    # **ここは滑らかに繋いではいけない。**
    # 裾を斜めに傾けるだけだと線が繋がったままで、ただ傾いた前髪にしか見えない。
    # 分け目は「毛の流れが切り替わる境目」なので、**段差**として作る。
    # part_gap を小さくするほど切れ目が鋭くなる。
    if p["part_drop"] != 0.0:
        offset = lateral - p["part_pos"]
        gap = max(p["part_gap"], 1.0e-4)
        step = _smooth_step(-gap, gap, offset)     # 分け目の左で0、右で1
        hem -= p["part_drop"] * (step * 2.0 - 1.0) * front_weight

    # 昔ながらの「傾けるだけ」の分け方。段差と併用してよい
    hem -= p["part"] * lateral * front_weight

    # 前髪の丸み。正で中央が下がる(丸い前髪)、負で中央が上がる(中央分け)
    hem -= p["fringe_arch"] * front_weight * (1.0 - lateral * lateral)

    # 毛先の不揃い。角度から決めるので毎回同じ形になる。
    # 周期は**前髪の幅に2〜3個の切れ込み**が入るくらいに取る。
    # 細かく振ると隣どうしで打ち消し合い、ギザギザに見えない
    if p["fringe_jag"] > 0.0:
        jag = math.sin(a_segment * 1.96) * 0.5 + 0.5
        hem -= p["fringe_jag"] * (jag * jag) * front_weight

    return hem


def _spike_offset(p: dict[str, float], a_level: int, a_segment: int) -> float:
    """毛先の乱れ。

    乱数ではなく角度と段から決める。**毎回同じ形になる**ので、
    生成し直しても髪型が変わらない(乱数だと差分が毎回変わって比較できない)。
    """
    if p["spike"] <= 0.0:
        return 1.0

    # **周期を粗くする。** 頂点ごとに振ると、隣どうしで打ち消し合ううえ
    # スムーズシェーディングで均されて、ただの滑らかな殻に見える。
    # 3〜4頂点ぶんをひと束にすると、毛束として読める
    phase = math.sin(a_segment * 0.85 + a_level * 0.6) * 0.5 + 0.5
    phase = phase * phase          # 尖らせる(谷を広く、山を細く)

    # 裾より上ほど乱れが出る
    weight = a_level / max(LEVELS - 1, 1)
    return 1.0 + p["spike"] * phase * weight


def _surface_point(
    p: dict[str, float],
    d: dict[str, float],
    params: dict[str, float],
    a_t: float,
    a_segment: int,
    a_level: int,
    a_thickness: float,
    a_rise: float = 1.0,
    a_groove_floor: float | None = None,
) -> Vec3:
    """髪の表面の1点。頭の断面を外へ膨らませて求める。"""
    # あご下では頭の輪郭をなぞらない。
    #
    # 頭の断面はあご先へ向かって一点に窄まるので、そのまま長い髪を作ると
    # **髪があごの下ですぼまって円錐**になり、肩まで垂れる髪型が作れない。
    # hang_t より下では、その高さの断面を保ったまま真下へ落とす(カーテン状)。
    sample_t = max(a_t, p["hang_t"])
    rx, ry, cy, _ = body_mesh.head_section(params, d, sample_t)
    _, _, _, z = body_mesh.head_section(params, d, a_t)

    # 膨らみは**生え際では効かせない**。
    # 裾まで一律に倍率を掛けると、生え際が外へ張り出してキノコの傘になる
    rise = a_rise * a_rise * (3.0 - 2.0 * a_rise)
    scale = (1.0 + (p["puff"] - 1.0) * rise) * _spike_offset(p, a_level, a_segment)
    rx *= scale
    ry *= scale

    # 丸く膨らませる(アフロ)。
    #
    # puff の倍率だけで膨らませると、頭頂は元の断面が細いぶん細いままで、
    # 横だけが張り出して**キノコ**になる。
    # 頭を包む球の断面へ寄せることで、上まで丸く膨らむ。
    if p["sphere"] > 0.0:
        radius = d["head_w"] * 0.5 * params["head_scale"] * p["puff"]
        # 球の中心を高めに置く。低いと「いちばん太い場所」が生え際に来て傘になる
        center_z = d["head_z"] + d["head_h"] * params["head_scale"] * 0.74
        offset = z - center_z
        sphere_r = math.sqrt(max(radius * radius - offset * offset, 0.0))

        # **裾では膨らませない。** 裾まで球に寄せると、生え際が外へ張り出して
        # キノコの傘になる。髪は生え際で頭に沿い、上へ行くほど膨らむ。
        # 立ち上がりを緩やかにしないと、裾のすぐ上で急に広がって同じことになる
        blend = p["sphere"] * rise * (0.40 + 0.60 * rise)
        rx = rx + (sphere_r - rx) * blend
        ry = ry + (sphere_r * (d["head_d"] / d["head_w"]) - ry) * blend

    angle = 2.0 * math.pi * a_segment / SEG
    thickness = a_thickness

    # --- 分け目の溝 ---
    #
    # 裾に段差を付けるだけでは、正面から見たときしか分け目が分からない。
    # 頭頂へ向かう線に沿って髪を地肌側へ押し込むと、**上から見ても谷が見える**。
    # 額から後ろへ抜ける線なので、前側にだけ効かせる。
    #
    # 彫る深さは**地肌が出ない厚み**で止める。そこまで彫ると分け目が
    # 白い筋になって抜けてしまう(溝ではなく穴になる)。
    # 内面には効かせない(a_groove_floor が None のとき)。内面を彫ると頭の中へ潜る
    if p["part_groove"] > 0.0 and a_groove_floor is not None:
        lateral = math.cos(angle)
        forward = max(-math.sin(angle), 0.0)
        offset = (lateral - p["part_pos"]) / max(p["part_gap"] * 2.2, 1.0e-4)
        groove = math.exp(-offset * offset) * forward
        thickness = max(thickness - p["part_groove"] * groove, a_groove_floor)

    # 頭の断面と同じ超楕円(ROUND_HEAD)でなぞる。元は楕円でなぞっていたので、角の立った頭が斜めの向きで髪より外へ張り出し、
    # 頭頂の手前で地肌が点々と出た(H01・H04・H05。真上の図で見つけ、頭の頂点から髪の外面までの距離で確かめた)
    x = (rx + thickness) * _superellipse(math.cos(angle))
    y = cy + (ry + thickness) * _superellipse(math.sin(angle))

    # 後ろへ流す(オールバック)。上ほど強く効かせると自然に見える
    y += p["sweep"] * a_t

    # 冠の高さ。上ほど持ち上げると、ポンパドールのような背の高い髪型になる。
    # 0 なら頭に張り付いた形のまま
    z += p["crown_height"] * d["head_h"] * params["head_scale"] * rise

    return (x, y, z)


def _tube_from_rings(
    a_rings: list[list[Vec3]],
    a_bottom_center: Vec3,
    a_top_center: Vec3,
) -> tuple[list[Vec3], list[tuple[int, ...]]]:
    """任意の点列リングを積み上げて、閉じた筒を作る。

    リングは**進む向き**に並んでいること。巻き方向は body_mesh の筒と同じ規約。
    """
    verts: list[Vec3] = []
    for ring in a_rings:
        verts.extend(ring)

    faces: list[tuple[int, ...]] = []
    for i in range(len(a_rings) - 1):
        lower = i * SEG
        upper = (i + 1) * SEG
        for j in range(SEG):
            k = (j + 1) % SEG
            faces.append((lower + j, lower + k, upper + k, upper + j))

    bottom_index = len(verts)
    verts.append(a_bottom_center)
    top_index = len(verts)
    verts.append(a_top_center)

    last = (len(a_rings) - 1) * SEG
    for j in range(SEG):
        k = (j + 1) % SEG
        faces.append((bottom_index, k, j))
        faces.append((top_index, last + j, last + k))

    return verts, faces


def _build_shell(
    p: dict[str, float],
    d: dict[str, float],
    params: dict[str, float],
) -> tuple[list[Vec3], list[tuple[int, ...]]]:
    """髪の本体を「厚みのある殻」として組み立てる。

    中身の詰まった塊にして裾を扇で塞ぐ作りにはしない。
    短い髪なら裾の扇は頭の内側に隠れるが、**肩まで垂れる髪では
    左右の毛のあいだに膜が張り、顔の前を横切って見えてしまう**。

    外面と内面の2枚を作り、裾で繋いで閉じる。
    リングの順序は「内面の上から裾へ → 外面の裾から上へ」。
    こう並べると、裾の繋ぎ目が自然に1周ぶんの帯になる。
    """
    # 後ろへ流すぶんだけ、前側は頭との余裕が減る。
    # 流し量を必要厚みに足さないと、冠のあたりで地肌が突き抜ける
    floor = _min_thickness(d, params)
    thickness = max(p["thickness"], floor + p["sweep"])

    # 段ごと・角度ごとに、外面と内面の2枚を作る。
    # 裾の高さが角度で違うので、段の高さも角度ごとに別々に決める
    outer_rings: list[list[Vec3]] = []
    inner_rings: list[list[Vec3]] = []

    for level in range(LEVELS):
        s = level / (LEVELS - 1)
        outer: list[Vec3] = []
        inner: list[Vec3] = []

        for segment in range(SEG):
            hem = _hem_at(p, segment)
            t = hem + (p["top_t"] - hem) * s
            outer.append(_surface_point(
                p, d, params, t, segment, level, thickness, a_rise=s,
                a_groove_floor=floor))
            # 内面は地肌のすぐ上。ここが髪の裏側になる
            inner.append(_surface_point(
                p, d, params, t, segment, level, SCALP_GAP, a_rise=s))

        outer_rings.append(outer)
        inner_rings.append(inner)

    # 頭頂の位置。膨らんだ髪型ほど高く持ち上げないと、天辺が平たい円盤になる
    _, _, _, top_z = body_mesh.head_section(params, d, p["top_t"])
    scale = params["head_scale"]
    lift = d["head_h"] * scale * 0.02

    if p["sphere"] > 0.0:
        radius = d["head_w"] * 0.5 * scale * p["puff"]
        center_z = d["head_z"] + d["head_h"] * scale * 0.56
        sphere_lift = max(center_z + radius - top_z, 0.0) * 0.45
        lift += (sphere_lift - lift) * p["sphere"]

    crown = p["crown_height"] * d["head_h"] * scale
    top_y = sum(v[1] for v in outer_rings[-1]) / SEG

    outer_apex = (0.0, top_y, top_z + thickness + lift + crown)
    inner_apex = (0.0, top_y, top_z + SCALP_GAP + crown)

    # 内面を上から裾へ、続けて外面を裾から上へ。
    # こう並べると、内面の裾と外面の裾の繋ぎ目がそのまま「髪の厚みの帯」になる
    rings = list(reversed(inner_rings)) + outer_rings

    return _tube_from_rings(rings, inner_apex, outer_apex)


def _build_tail(
    p: dict[str, float],
    d: dict[str, float],
    params: dict[str, float],
) -> tuple[list[Vec3], list[tuple[int, ...]]]:
    """ポニーテール。後頭部から後ろ下へ垂らす。"""
    if p["tail"] <= 0.0:
        return [], []

    # 結び目は後頭部(+Y)の、やや上
    knot_t = p["hem_back"] + (p["top_t"] - p["hem_back"]) * 0.45
    rx, ry, cy, knot_z = body_mesh.head_section(params, d, knot_t)
    knot_y = cy + ry + p["thickness"]

    rings: list[list[Vec3]] = []
    segments = 5
    for i in range(segments + 1):
        s = i / segments
        # 後ろへ少し出てから、あとはほぼ真下へ落ちる。
        # 後ろへ伸ばしすぎると、横から見て棒が突き出して見える
        y = knot_y + p["tail"] * 0.45 * math.sin(s * math.pi * 0.6)
        z = knot_z - p["tail"] * 0.95 * s
        # 根元をしっかり太らせ、毛先だけ絞る。均等に細らせると針に見える
        radius = p["tail_thick"] * (1.0 - 0.45 * s * s)

        ring: list[Vec3] = []
        for j in range(SEG):
            angle = 2.0 * math.pi * j / SEG
            # 断面は潰さない。潰すと刃物のように見える
            ring.append((radius * math.cos(angle), y + radius * math.sin(angle), z))
        rings.append(ring)

    verts: list[Vec3] = []
    for ring in rings:
        verts.extend(ring)

    faces: list[tuple[int, ...]] = []
    for i in range(len(rings) - 1):
        lower = i * SEG
        upper = (i + 1) * SEG
        for j in range(SEG):
            k = (j + 1) % SEG
            faces.append((lower + j, lower + k, upper + k, upper + j))

    # 両端を塞ぐ
    start_index = len(verts)
    verts.append((0.0, rings[0][0][1] - p["tail_thick"] * 0.3, rings[0][0][2]))
    end_index = len(verts)
    last = (len(rings) - 1) * SEG
    verts.append((0.0, rings[-1][0][1], rings[-1][0][2] - p["tail_thick"] * 0.5))

    for j in range(SEG):
        k = (j + 1) % SEG
        faces.append((start_index, k, j))
        faces.append((end_index, last + j, last + k))

    # **巻き方向を反転する。**
    # 髪の殻は上へ、しっぽは下へ伸びる。同じ巻き方で張ると、
    # 進む向きが逆なぶん法線が内側を向く(体積の符号で検出できる)
    faces = [tuple(reversed(face)) for face in faces]

    return verts, faces


def build(style: dict[str, float], params: dict[str, float]) -> body_mesh.BodyData:
    """髪型1つぶんのメッシュを組み立てる。

    style は髪型の値(`hair_spec.merged()` の結果)、params は素体の寸法(`body_spec.merged()`)。
    頭の形をなぞるので、素体の寸法も要る。
    """
    body_params = params
    d = body_mesh.derive(body_params)
    p = style

    hair = body_mesh.BodyData(landmarks=d)
    weights: Weights = ((HAIR_BONE, 1.0),)

    def append(name: str, verts: list[Vec3], faces: list[tuple[int, ...]]) -> None:
        if not verts:
            return

        offset = len(hair.verts)
        face_start = len(hair.faces)

        hair.verts.extend(verts)
        hair.faces.extend(tuple(i + offset for i in face) for face in faces)
        hair.weights.extend([weights] * len(verts))
        hair.uvs.extend([(0.0, 0.0)] * len(verts))
        hair.materials.extend([body_mesh.MATERIAL_SKIN] * len(faces))

        hair.parts.append(PartRange(
            name=name,
            face_start=face_start, face_end=len(hair.faces),
            vert_start=offset, vert_end=len(hair.verts)))

    append("Shell", *_build_shell(p, d, body_params))
    append("Tail", *_build_tail(p, d, body_params))

    return hair
