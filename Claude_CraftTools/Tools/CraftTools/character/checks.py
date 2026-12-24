"""素体・服・髪の形を機械的に検証する(bpy なし).

出典: SOLDUSK / PandoraJack の body_check.py(2026-10-07 移植)。服の覆いの検査は、2作品で別々に書かれていた3種類を
「服の型に並べる規則」(ClothRule)にまとめた。

穴や裏返った面は「見えない角度」にできるので、目視では見落とす。ここで落ちるものは書き出しより前に止める。
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass

from character import body as body_mesh
from character.body import BodyData, PartRange
from character.body_spec import ROUND_TORSO, SEG, changes_head
from character.skeleton import ALL_BONES
from mesh.checks import CheckError
from mesh.geometry import cross, dot

# 位置の比較の許容誤差(m)。0.1mm 相当
EPS: float = 1.0e-4

# ウェイト合計の許容誤差
WEIGHT_EPS: float = 1.0e-6

# 胴の覆いを比べる高さの範囲(胴の高さに対する割合)。裾と襟は胴の外なので比べない
TORSO_COMPARE_RANGE: tuple[float, float] = (0.02, 0.98)

# 縦の辺を何等分して途中の点を比べるか
EDGE_SAMPLES: int = 8

# 点が閉じた部品の内側かを数える半直線の向き。軸に平行だと面の継ぎ目(辺・頂点)をちょうど通りやすいので、半端な向きにする
INSIDE_RAY: tuple[float, float, float] = (0.8017837, 0.5345225, 0.2672612)

# 裾の輪とみなす最少の頂点数(扇の中心点などを除く)
MIN_RING_VERTS: int = 3


# ----------------------------------------------------------------------
# 形そのもの
# ----------------------------------------------------------------------


def check_height(body: BodyData) -> str:
    """実際の寸法が仕様の全高と一致し、足元が原点にあるかを見る(キャップの押し出し量の間違いなど)."""
    zs = [v[2] for v in body.verts]
    low, high = min(zs), max(zs)
    # 頭頂を盛り上げた(crown_rise)ぶんだけは、仕様の全高より高くてよい(頭だけが伸び、関節は動かない)
    expected = body.landmarks["total"] + body.landmarks["crown_h"]
    if abs(low) > EPS:
        raise CheckError(f"足元が原点にない: 最低 z = {low:.5f}")
    if abs(high - expected) > EPS:
        raise CheckError(f"全高が仕様と違う: 実測 {high:.5f} / 仕様 {expected:.5f}(差 {high - expected:+.5f}m)")
    xs = [abs(v[0]) for v in body.verts]
    return f"全高 {high:.4f}m / 最大幅 {max(xs) * 2:.4f}m"


def check_weights(data: BodyData, label: str) -> str:
    """全頂点のウェイト合計が 1.0 かを見る。合計が 1 未満の頂点は、動かすと縮んで見える."""
    bad = [(i, sum(v for _, v in w)) for i, w in enumerate(data.weights) if abs(sum(v for _, v in w) - 1.0) > WEIGHT_EPS]
    if bad:
        head = ", ".join(f"#{i}={t:.3f}" for i, t in bad[:6])
        raise CheckError(f"{label}: ウェイト合計が 1.0 でない頂点が {len(bad)} 個: {head} ...")
    # ボーン名の打ち間違いは Blender で組むまで分からないので、ここで止める
    unknown = sorted(body_mesh.bone_names(data) - set(ALL_BONES))
    if unknown:
        raise CheckError(f"{label}: 無いボーンを参照している {unknown}(使えるのは {list(ALL_BONES)})")
    return f"{label}: 全 {len(data.weights)} 頂点のウェイト合計 = 1.0 / 参照ボーン {len(body_mesh.bone_names(data))} 本"


def check_closed(data: BodyData, label: str) -> str:
    """穴(面が1つしか接していない辺)と、3面以上が共有する辺が無いかを見る."""
    edge_count: dict[tuple[int, int], int] = {}
    for face in data.faces:
        for i in range(len(face)):
            a, b = face[i], face[(i + 1) % len(face)]
            key = (a, b) if a < b else (b, a)
            edge_count[key] = edge_count.get(key, 0) + 1
    boundary = [e for e, c in edge_count.items() if c == 1]
    excess = [e for e, c in edge_count.items() if c > 2]
    if boundary:
        raise CheckError(f"{label}: 閉じていない辺が {len(boundary)} 本ある: {boundary[:5]} ...")
    if excess:
        raise CheckError(f"{label}: 3面以上が共有する辺が {len(excess)} 本ある: {excess[:5]} ...")
    return f"{label}: 開いた辺 0 本 / 面 {len(data.faces)} 枚"


def check_part_normals(data: BodyData, label: str) -> str:
    """部位ごとに、面の向きが外を向いているかを見る(符号付き体積が正なら外向き).

    鏡映したときに面の頂点順を戻し忘れると片側だけ裏返るので、左右を別々に数える。
    """
    for part in data.parts:
        volume = 0.0
        for face in data.faces[part.face_start : part.face_end]:
            origin = data.verts[face[0]]
            for i in range(1, len(face) - 1):
                volume += dot(origin, cross(data.verts[face[i]], data.verts[face[i + 1]])) / 6.0
        if volume <= 0.0:
            raise CheckError(f"{label}: 部位 '{part.name}' の面が裏返っている(符号付き体積 {volume:+.6f})")
    return f"{label}: 部位 {len(data.parts)} 個の体積がすべて正"


def check_face_uv(body: BodyData) -> str:
    """顔スロットの面があり、頭だけに付き、顔の UV が 0〜1 に収まっているか(はみ出すとテクスチャが繰り返して顔が二重に出る)."""
    head = next((part for part in body.parts if part.name == "Head"), None)
    if head is None:
        raise CheckError("頭の部位が無い")
    face_faces = [i for i, m in enumerate(body.materials) if m == body_mesh.MATERIAL_FACE]
    if not face_faces:
        raise CheckError("顔スロットの面が1枚も無い。顔が貼られない")
    stray = [i for i in face_faces if not (head.face_start <= i < head.face_end)]
    if stray:
        raise CheckError(f"頭以外の面が顔スロットになっている: {len(stray)} 枚 {stray[:5]}")
    used = {i for index in face_faces for i in body.faces[index]}
    us = [body.uvs[i][0] for i in used]
    vs = [body.uvs[i][1] for i in used]
    if min(us) < -EPS or max(us) > 1.0 + EPS or min(vs) < -EPS or max(vs) > 1.0 + EPS:
        raise CheckError(f"顔の UV が 0〜1 をはみ出す: U=[{min(us):.3f},{max(us):.3f}] V=[{min(vs):.3f},{max(vs):.3f}]")
    return f"顔スロット {len(face_faces)}/{head.face_end - head.face_start} 枚(頭のみ)"


# ----------------------------------------------------------------------
# 体格バリアント
# ----------------------------------------------------------------------


def check_build(base: BodyData, variant: BodyData, name: str, build: dict[str, float]) -> str:
    """体格バリアントがシェイプキーとして成立し、ボーンとずれないかを見る.

    1. 頂点数が基準形と同じか(違うとシェイプキーを作れない)
    2. 関節の高さ(*_z)が動いていないか(動くとボーンとずれて曲げが破綻する)
    3. 形がちゃんと変わっているか(変位 0 なら、そのバリアントは効いていない)
    4. 全高を変えてよいのは頭の大きさ・頭頂の高さを変えるバリアントだけ(頭は Head ボーン1本に追従するので、ずれない)
    """
    if len(variant.verts) != len(base.verts):
        raise CheckError(f"体格 '{name}': 頂点数が違う({len(variant.verts)} != {len(base.verts)})")
    for key, value in base.landmarks.items():
        if (key.endswith("_z") or key == "total") and abs(variant.landmarks[key] - value) > EPS:
            raise CheckError(f"体格 '{name}': 関節の高さ {key} が動いている({value:.5f} → {variant.landmarks[key]:.5f})。太さ・幅だけを動かす")
    displacement = max(math.dist(a, b) for a, b in zip(base.verts, variant.verts))
    if displacement < EPS:
        raise CheckError(f"体格 '{name}': 基準形から動いていない(効いていない)")
    height_delta = max(v[2] for v in variant.verts) - max(v[2] for v in base.verts)
    if not changes_head(build) and abs(height_delta) > EPS:
        raise CheckError(f"体格 '{name}': 全高が {height_delta * 100.0:+.2f}cm 変わっている。太さ・幅だけを動かす")
    return f"{name}=±{displacement * 100.0:.2f}cm"


def check_material_slots(data: BodyData, slot_count: int, label: str) -> None:
    """面の材質番号が、材質スロットの数に収まっているか(範囲外の番号は Blender でも FBX でもエラーにならず、黙って別の材質になる)."""
    if len(data.materials) != len(data.faces):
        raise CheckError(f"{label}: 面の材質番号の数({len(data.materials)})が面の数({len(data.faces)})と違う")
    used = sorted(set(data.materials))
    if used and (used[0] < 0 or used[-1] >= slot_count):
        raise CheckError(f"{label}: 材質番号 {used} が材質スロットの数 {slot_count} に収まらない(服の型の slots を足すか、組み立て側の番号を直す)")


def check_same_topology(base: BodyData, other: BodyData, label: str) -> None:
    """2つの形の頂点数と面の並びが同じか(体格可変の方式で、服と髪にもシェイプキーを作るための条件)."""
    if len(other.verts) != len(base.verts) or other.faces != base.faces:
        raise CheckError(f"{label}: 体格を変えるとトポロジ(頂点数・面の並び)が変わる。シェイプキーを作れない")


# ----------------------------------------------------------------------
# 服の覆いの規則(服の型の rules に並べる)
# ----------------------------------------------------------------------


class ClothRule(ABC):
    """服が体を覆っているかの規則。体格ごとに確かめる(太った体でだけ突き抜ける、が起きるため)."""

    @abstractmethod
    def check(self, cloth: BodyData, body_params: dict[str, float], d: dict[str, float], label: str) -> str:
        """守られていなければ CheckError。守られていれば報告の1語を返す."""


def _part_verts(cloth: BodyData, name: str, label: str) -> list:
    part = next((p for p in cloth.parts if p.name == name), None)
    if part is None:
        raise CheckError(f"{label}: 規則の対象の部品 '{name}' が無い")
    return cloth.verts[part.vert_start : part.vert_end]


def _vertical_edge_samples(cloth: BodyData, name: str, label: str) -> list:
    """部品の「縦の辺」(上下のリングで同じ向きの頂点を結ぶ辺)の途中の点.

    頂点がすべて体の外にあっても、頂点を結ぶ線が体の内側へ潜ることがある(襟へすぼまる上着の肩で、太い体格の肩が出た)。
    横の辺(リングを回る辺)は、多角形のへこみ(サジッタ)のぶん理想の断面より内側に入るのが正常なので比べない。
    """
    part = next((p for p in cloth.parts if p.name == name), None)
    if part is None:
        raise CheckError(f"{label}: 規則の対象の部品 '{name}' が無い")
    edges: set[tuple[int, int]] = set()
    for face in cloth.faces[part.face_start : part.face_end]:
        for i in range(len(face)):
            a, b = face[i], face[(i + 1) % len(face)]
            edges.add((min(a, b), max(a, b)))
    points = []
    for a, b in edges:
        (ax, ay, az), (bx, by, bz) = cloth.verts[a], cloth.verts[b]
        # 向きの比較は断面の中心(x=0)から。中心点(扇の要)は向きを持たないので除く
        if math.hypot(ax, ay) < EPS or math.hypot(bx, by) < EPS:
            continue
        turn = abs((math.atan2(ay, ax) - math.atan2(by, bx) + math.pi) % (2.0 * math.pi) - math.pi)
        if turn > math.pi / SEG * 0.5 or abs(az - bz) < EPS:
            continue
        for k in range(1, EDGE_SAMPLES):
            s = k / EDGE_SAMPLES
            points.append((ax + (bx - ax) * s, ay + (by - ay) * s, az + (bz - az) * s))
    return points


def _ray_hits_triangle(origin, direction, a, b, c) -> bool:
    """origin から direction へ伸ばした半直線が三角形 abc を貫くか(Möller–Trumbore)."""
    e1 = tuple(b[i] - a[i] for i in range(3))
    e2 = tuple(c[i] - a[i] for i in range(3))
    p = cross(direction, e2)
    det = dot(e1, p)
    if abs(det) < 1.0e-12:
        return False
    inv = 1.0 / det
    s = tuple(origin[i] - a[i] for i in range(3))
    u = dot(s, p) * inv
    if u < 0.0 or u > 1.0:
        return False
    q = cross(s, e1)
    v = dot(direction, q) * inv
    if v < 0.0 or u + v > 1.0:
        return False
    return dot(e2, q) * inv > 0.0


def _inside_part(point, cloth: BodyData, part: PartRange) -> bool:
    """点が閉じた部品(穴の検査を通ったもの)の内側にあるか。半直線が面を奇数回貫けば内側."""
    count = 0
    for face in cloth.faces[part.face_start : part.face_end]:
        a = cloth.verts[face[0]]
        for i in range(1, len(face) - 1):
            if _ray_hits_triangle(point, INSIDE_RAY, a, cloth.verts[face[i]], cloth.verts[face[i + 1]]):
                count += 1
    return count % 2 == 1


def _hidden_by_other_parts(point, cloth: BodyData, checked: tuple[str, ...]) -> bool:
    """胴へ潜った点が、同じ服の別の部品(袖など)の中に隠れているか。隠れていれば外からは見えない."""
    return any(_inside_part(point, cloth, part) for part in cloth.parts if part.name not in checked)


@dataclass(frozen=True)
class CoversTorso(ClothRule):
    """部品の頂点と縦の辺が、同じ高さの胴の断面より外にあるか(上着・衣・帯).

    頂点だけでなく縦の辺の途中も比べる(SOLDUSK の軍服は頂点だけを見ていたので、太い体格で肩の脇が出たのを見逃した)。
    胴へ潜った点でも、同じ服の別の部品(袖など)の中に隠れていれば外から見えないので数えない。
    胴の高さの範囲だけを見る(裾と襟は胴の外)。
    """

    parts: tuple[str, ...]

    def check(self, cloth, body_params, d, label) -> str:
        worst = None
        for name in self.parts:
            for point in [*_part_verts(cloth, name, label), *_vertical_edge_samples(cloth, name, label)]:
                x, y, z = point
                t = (z - d["hip_z"]) / max(d["torso_h"], 1.0e-9)
                if t < TORSO_COMPARE_RANGE[0] or t > TORSO_COMPARE_RANGE[1]:
                    continue
                rx, ry, cy, _ = body_mesh.torso_section(body_params, d, t)
                # 胴の断面は角の立った超楕円(ROUND_TORSO)。楕円で比べると斜めの向きで体を小さく見積もり、肩の斜め前後の突き抜けを見逃す
                margin = (abs(x / max(rx, 1.0e-9)) ** ROUND_TORSO + abs((y - cy) / max(ry, 1.0e-9)) ** ROUND_TORSO) ** (1.0 / ROUND_TORSO) - 1.0
                if margin <= 0.0 and _hidden_by_other_parts(point, cloth, self.parts):
                    continue
                worst = margin if worst is None or margin < worst else worst
            if worst is None:
                raise CheckError(f"{label}: '{name}' に胴と比べる点が無い")
        if worst <= 0.0:
            raise CheckError(f"{label}: 胴が服 {self.parts} を突き抜けている(余裕 {worst:+.3f})。服の厚みを増やすか、リングを増やして体の断面に沿わせる")
        return f"胴+{worst:.3f}"


@dataclass(frozen=True)
class CoversThighs(ClothRule):
    """腿ごとの裾(左右の筒)の頂点が、同じ高さの脚の断面より外にあるか(座る衣装の裾)。parts は (左, 右)."""

    parts: tuple[str, str]

    def check(self, cloth, body_params, d, label) -> str:
        worst = None
        for name, side in zip(self.parts, (1.0, -1.0)):
            # 末尾の2点は筒を塞ぐ扇の中心(脚の軸の上にある)なので比べない
            for x, y, z in _part_verts(cloth, name, label)[:-2]:
                if z > d["hip_z"]:
                    continue  # 股より上は胴の中に入るので比べない
                rx, ry = body_mesh.leg_section(body_params, d, z)
                margin = math.hypot((x - side * d["leg_x"]) / max(rx, 1.0e-9), y / max(ry, 1.0e-9)) - 1.0
                worst = margin if worst is None or margin < worst else worst
        if worst is None or worst <= 0.0:
            raise CheckError(f"{label}: 腿が {self.parts} を突き抜けている(余裕 {worst})")
        return f"腿+{worst:.3f}"


@dataclass(frozen=True)
class HemContainsLegs(ClothRule):
    """腰より下に垂れた裾(part)の中に、両脚が収まっているか(外套のように裾が長い上着).

    裾の輪は多角形なので、脚の外側の点ごとに向きの近い裾の頂点の半径と比べる。
    頂点のあいだは弦がへこむので、そのぶん(サジッタ)を差し引いて控えめに判定する。
    """

    part: str

    def check(self, cloth, body_params, d, label) -> str:
        rings: dict[float, list] = {}
        for v in _part_verts(cloth, self.part, label):
            if v[2] < d["hip_z"] - 1.0e-4:
                rings.setdefault(round(v[2], 6), []).append(v)
        worst = None
        for z, ring in rings.items():
            if len(ring) < MIN_RING_VERTS:
                continue
            cy = sum(v[1] for v in ring) / len(ring)
            radii = [(math.atan2(v[1] - cy, v[0]), math.hypot(v[0], v[1] - cy)) for v in ring]
            step = 2.0 * math.pi / len(ring)
            leg_rx, leg_ry = body_mesh.leg_section(body_params, d, z)
            for side in (1.0, -1.0):
                lx = side * d["leg_x"]
                for px, py in ((lx + side * leg_rx, 0.0), (lx, -leg_ry), (lx, leg_ry)):
                    angle = math.atan2(py - cy, px)
                    nearest = min(radii, key=lambda item: abs(math.remainder(item[0] - angle, 2.0 * math.pi)))
                    margin = nearest[1] * math.cos(step * 0.5) - math.hypot(px, py - cy)
                    worst = margin if worst is None or margin < worst else worst
        if worst is None:
            return "裾なし"
        if worst <= 0.0:
            raise CheckError(f"{label}: 脚が裾 '{self.part}' を突き抜けている(余裕 {worst * 100.0:+.1f}cm)。裾を広げるか短くする")
        return f"裾+{worst * 100.0:.1f}cm"
