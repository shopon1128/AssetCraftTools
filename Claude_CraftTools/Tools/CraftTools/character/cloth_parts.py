"""服を作るための共通部品(素体の断面をなぞって外へ膨らませる).

出典: SOLDUSK / PandoraJack の cloth_mesh.py に共通していた部品(計算は2作品で同一)。2026-10-07 に移植。

## 服は素体をなぞる
服の断面は `character.body` の `torso_section()` / `leg_section()` / `arm_section()` が返す**素体の断面**を基準にし、
そこから外へオフセットして作る。体格を変えても服が自動で追従する。**服で素体を兼用しない**(脱がせると中が空洞になる)。

## 服にも体格キーが要る(体格可変の方式)
服は素体とは別メッシュなので、ブレンドシェイプも別に要る。同じ服を違う体格の寸法で組み立てれば、
頂点数も並び順も同じ別の形が出る(素体と同じ仕組み)。トポロジ(分割数・段数・部品の順序)を寸法に依存させないこと。

服の作り方そのもの(上着・袖・ズボン…)は作風ごとに違うので、プロジェクトの定義に書く(手本: samples/*/garments.py)。
"""

from __future__ import annotations

import math

from character.body import BodyData, PartRange, Vec3, Weights
from character.body_spec import SEG

# 服の内側と素体の隙間(m)。これが無いと素体とちらつく
SKIN_GAP: float = 0.004

# 折れ線の頂点のあいだが曲面の内側へへこむぶん(サジッタ)に掛ける余裕
SAGITTA_MARGIN: float = 1.25

Built = tuple[list[Vec3], list[tuple[int, ...]], list[Weights]]


def min_offset(radius: float) -> float:
    """素体を突き抜けないために必要な最低オフセット.

    素体も服も SEG 角形なので、面と面のあいだは理想の曲面より内側にへこむ。
    そのへこみ(サジッタ)より薄い服を着せると、**面の中央だけ肌が突き抜ける**(髪で同じ問題を踏んだ)。
    """
    sagitta = radius * (1.0 - math.cos(math.pi / SEG))
    return sagitta * SAGITTA_MARGIN + SKIN_GAP


def superellipse(angle: float, roundness: float) -> tuple[float, float]:
    """cos / sin を角ばらせる。roundness=2.0 で素の楕円になる."""
    exponent = 2.0 / roundness
    c, s = math.cos(angle), math.sin(angle)
    return (math.copysign(abs(c) ** exponent, c), math.copysign(abs(s) ** exponent, s))


def ring_points(center: Vec3, ra: float, rb: float, roundness: float, axis: str) -> list[Vec3]:
    """断面を SEG 個の点に展開する。素体と同じ巻き方向。axis="z" は (幅, 奥行き)、それ以外は (奥行き, 高さ)."""
    cx, cy, cz = center
    points: list[Vec3] = []
    for i in range(SEG):
        u, v = superellipse(2.0 * math.pi * i / SEG, roundness)
        if axis == "z":
            points.append((cx + ra * u, cy + rb * v, cz))
        else:
            points.append((cx, cy + ra * u, cz + rb * v))
    return points


def tube(rings: list[list[Vec3]], bottom: Vec3, top: Vec3) -> tuple[list[Vec3], list[tuple[int, ...]]]:
    """点列リングを積んで、両端を扇で塞いだ閉じた筒にする。頂点の並びは [リング…, 下の中心, 上の中心]."""
    verts: list[Vec3] = [p for ring in rings for p in ring]
    faces: list[tuple[int, ...]] = []
    for i in range(len(rings) - 1):
        lower, upper = i * SEG, (i + 1) * SEG
        for j in range(SEG):
            k = (j + 1) % SEG
            faces.append((lower + j, lower + k, upper + k, upper + j))

    bottom_index = len(verts)
    verts.append(bottom)
    top_index = len(verts)
    verts.append(top)
    last = (len(rings) - 1) * SEG
    for j in range(SEG):
        k = (j + 1) % SEG
        faces.append((bottom_index, k, j))
        faces.append((top_index, last + j, last + k))
    return verts, faces


def loop(rings: list[list[Vec3]]) -> tuple[list[Vec3], list[tuple[int, ...]]]:
    """リングを輪につないだ閉じた帯(ドーナツ状)。最後のリングは最初のリングへ戻る.

    帯を胴に巻くとき、筒のように扇で塞ぐと**塞いだ面が体を横切る**ので、外側と内側の2枚の面を縁でつないで閉じる。
    """
    verts: list[Vec3] = [p for ring in rings for p in ring]
    faces: list[tuple[int, ...]] = []
    count = len(rings)
    for i in range(count):
        lower, upper = i * SEG, ((i + 1) % count) * SEG
        for j in range(SEG):
            k = (j + 1) % SEG
            faces.append((lower + j, lower + k, upper + k, upper + j))
    return verts, faces


def with_caps(built: tuple[list[Vec3], list[tuple[int, ...]]], ring_weights: list[Weights]) -> Built:
    """リングごとのウェイトを頂点ごとに展開し、tube の両端の中心点のぶんを足す."""
    verts, faces = built
    per_vertex = [w for w in ring_weights for _ in range(SEG)]
    per_vertex.append(ring_weights[0])
    per_vertex.append(ring_weights[-1])
    return verts, faces, per_vertex


def mirror(verts: list[Vec3], faces: list[tuple[int, ...]], weights: list[Weights]) -> Built:
    """X を反転して左右を作り分ける。面の巻き方向も戻し、ボーン名の Left を Right へ読み替える."""
    return ([(-x, y, z) for (x, y, z) in verts],
            [tuple(reversed(face)) for face in faces],
            [tuple((n.replace("Left", "Right"), v) for n, v in w) for w in weights])


def arm_weight(x: float, d: dict[str, float]) -> Weights:
    """左腕の X 位置に応じたボーン(袖用。右は mirror が読み替える)。2作品の袖で同じだった段階的な割り当て."""
    if x < d["shoulder_x"] * 1.02:
        return (("LeftShoulder", 0.3), ("LeftUpperArm", 0.7))
    if x < d["elbow_x"] * 0.96:
        return (("LeftUpperArm", 1.0),)
    if x < d["elbow_x"] * 1.04:
        return (("LeftUpperArm", 0.5), ("LeftLowerArm", 0.5))
    return (("LeftLowerArm", 1.0),)


def new_garment(landmarks: dict[str, float]) -> BodyData:
    """空の服(素体と同じ入れ物)を作る。landmarks は body.derive() の結果."""
    return BodyData(landmarks=landmarks)


def add_piece(garment: BodyData, name: str, built: Built, material: int) -> None:
    """服に部品を1つ足す。material は服の型の材質スロットの番号(slot_index(SLOTS, "fabric") で名前から引く)."""
    verts, faces, weights = built
    offset = len(garment.verts)
    face_start = len(garment.faces)
    garment.verts.extend(verts)
    garment.faces.extend(tuple(i + offset for i in face) for face in faces)
    garment.weights.extend(weights)
    garment.uvs.extend([(0.0, 0.0)] * len(verts))
    garment.materials.extend([material] * len(faces))
    garment.parts.append(PartRange(name=name, face_start=face_start, face_end=len(garment.faces),
                                   vert_start=offset, vert_end=len(garment.verts)))
