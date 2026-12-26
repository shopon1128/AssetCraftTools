"""形を機械的に検証する(bpy なし).

穴や裏返った面は「見えない角度」にできるので、プレビューを目で見ても見落とす
(3DModelCreater の教訓: 閉じ忘れた上端は真上から見るまで気づけなかった)。
さらに型ごとの規則で、**Unity で持たせて初めて気づく失敗**(原点が握りから外れる・銃口が先端にない・
実寸の数字を入れて大きすぎる)を書き出しより前に止める。

- check_shape: 面積 0 の面・閉じた部品の穴・面の向きの不揃い・内向き(子も再帰的に)
- check_names: メッシュ・取り付け位置の名前の重なり、当たり判定の形の名前
- check_materials: 定義に無い材質
- ModelRule / PointRule: 型ごとに並べる規則(SizeRange・OriginInside・MaxFaces / AtFront・InsidePart)
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from mesh.data import MeshData
from mesh.geometry import EPS, Vec3, bounds, face_normal_area

# 位置の比較の許容誤差(m)。0.1mm 相当
POSITION_EPS: float = 1.0e-4

_AXIS_INDEX: dict[str, int] = {"x": 0, "y": 1, "z": 2}

# 当たり判定の形の名前。unity/Editor/GeneratedModelImporter.cs の COLLISION_NAME と合わせる
COLLISION_NAME_PATTERN = re.compile(r"Col[0-9]+")


class CheckError(Exception):
    """検証に落ちたことを表す."""


# ----------------------------------------------------------------------
# 形そのもの
# ----------------------------------------------------------------------


def check_shape(mesh: MeshData) -> list[str]:
    """形を検証し、問題があれば CheckError。子も再帰的に調べる。報告の行を返す.

    - 面積 0 の面が無いか
    - 閉じた部品は、どの辺もちょうど2つの面で共有されているか(穴が無いか)
    - 閉じた部品の面の向きが揃っているか(隣の面と共有する辺を逆向きにたどるか)
    - 閉じた部品の符号付き体積が正か(面が外を向いているか)
    """
    report = []
    for face in mesh.faces:
        _normal, area = face_normal_area(mesh.verts, face)
        if area < EPS:
            raise CheckError(f"{mesh.name}: 面積 0 の面がある {face}")

    for part in mesh.parts:
        if not part.closed:
            continue
        edges: dict[tuple[int, int], int] = {}
        directed: set[tuple[int, int]] = set()
        volume = 0.0
        for face in mesh.faces[part.face_start : part.face_end]:
            for i in range(len(face)):
                a, b = face[i], face[(i + 1) % len(face)]
                key = (min(a, b), max(a, b))
                edges[key] = edges.get(key, 0) + 1
                # 向きが揃っていれば、隣り合う面は共有する辺を逆向きにたどる。
                # 同じ向きに2回出たら、どちらかの面が裏返っている(体積の符号だけでは1枚の裏返りを見逃す)
                if (a, b) in directed:
                    raise CheckError(f"{mesh.name}/{part.name}: 面の向きが揃っていない(辺 {a}->{b})")
                directed.add((a, b))
            # 三角形の扇に分けて、原点との四面体の符号付き体積を足す
            p0 = mesh.verts[face[0]]
            for i in range(1, len(face) - 1):
                p1 = mesh.verts[face[i]]
                p2 = mesh.verts[face[i + 1]]
                volume += (
                    p0[0] * (p1[1] * p2[2] - p1[2] * p2[1])
                    - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
                    + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])
                ) / 6.0
        open_edges = [edge for edge, count in edges.items() if count != 2]
        if open_edges:
            raise CheckError(f"{mesh.name}/{part.name}: 閉じていない辺が {len(open_edges)} 本(穴か、3面以上が共有する辺)")
        if volume <= EPS:
            raise CheckError(f"{mesh.name}/{part.name}: 面が内向き(符号付き体積 {volume:.3e})")

    closed = sum(1 for part in mesh.parts if part.closed)
    report.append(
        f"{mesh.name}: 頂点 {len(mesh.verts)} / 面 {len(mesh.faces)} / 部品 {len(mesh.parts)}(閉じた立体 {closed} は全て外向き)"
    )
    for child in mesh.children:
        report += check_shape(child)
    return report


def check_names(mesh: MeshData) -> str:
    """木全体(メッシュと取り付け位置)で名前が重ならないかを見る.

    Blender では同じ名前のオブジェクトを作ると `.001` が付き、その名前のまま FBX に入る(Unity で名前で探すと見つからない)。
    書き出す前のこの段階で止める。
    当たり判定の形(collision=True)の名前もここで見る。FBX には印が残らず、Unity 側は名前だけで見分けるため、
    名前が違うと Collider にならないうえ、粗い形が見えたまま残る。
    """
    names = [node.name for node in mesh.walk()] + [p for node in mesh.walk() for p in node.points]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise CheckError(f"{mesh.name}: メッシュ・取り付け位置の名前が重なっている: {duplicates}")
    misnamed = [node.name for node in mesh.walk() if node.collision and not COLLISION_NAME_PATTERN.fullmatch(node.name)]
    if misnamed:
        raise CheckError(f"{mesh.name}: 当たり判定の形の名前は Col1, Col2, … にする(Unity 側が名前で見分ける): {misnamed}")
    return f"名前の重なりなし(メッシュ {len(mesh.walk())} / 取り付け位置 {len(names) - len(mesh.walk())})"


def check_materials(mesh: MeshData, known: list[str]) -> str:
    """定義(MATERIALS)に無い材質を使っていないかを見る。子も含める."""
    unknown = sorted({m for node in mesh.walk() for m in node.materials} - set(known))
    if unknown:
        raise CheckError(f"{mesh.name}: MATERIALS に無い材質を使っている: {unknown}")
    return "材質 " + ", ".join(mesh.used_materials(known))


# ----------------------------------------------------------------------
# 型ごとの規則
# ----------------------------------------------------------------------


class ModelRule(ABC):
    """モデル全体に対する規則。型(Archetype)の rules に並べる."""

    @abstractmethod
    def check(self, mesh: MeshData) -> str:
        """守られていなければ CheckError。守られていれば報告の1行を返す."""


class PointRule(ABC):
    """取り付け位置1つに対する規則。型(Archetype)の points に「名前 → 規則」で書く."""

    @abstractmethod
    def check(self, mesh: MeshData, name: str, point: Vec3) -> str:
        """守られていなければ CheckError。守られていれば報告の1行を返す."""


@dataclass(frozen=True)
class SizeRange(ModelRule):
    """axis 方向の全長が範囲内か。実寸の数字をそのまま入れてしまったとき(デフォルメし忘れ)に止める."""

    axis: str
    low: float
    high: float

    def check(self, mesh: MeshData) -> str:
        lo, hi = bounds(mesh.verts)
        i = _AXIS_INDEX[self.axis]
        length = hi[i] - lo[i]
        if not (self.low <= length <= self.high):
            raise CheckError(f"{mesh.name}: {self.axis} 方向の全長 {length:.3f}m が範囲 {self.low:.2f}〜{self.high:.2f}m の外")
        size = [hi[k] - lo[k] for k in range(3)]
        return f"全長({self.axis}) {length:.3f}m(範囲 {self.low:.2f}〜{self.high:.2f}) / 幅×奥行×高さ {size[0]:.3f}×{size[1]:.3f}×{size[2]:.3f}m"


@dataclass(frozen=True)
class OriginInside(ModelRule):
    """原点(= Unity で手や親に付ける位置)が、指定した部品の外接箱の中にあるか.

    寸法を変えたときに握りだけが動いて原点から外れると、Unity で手に持たせたときに武器が手から浮く。
    """

    part: str

    def check(self, mesh: MeshData) -> str:
        lo, hi = _part_bounds(mesh, self.part)
        for i, axis in enumerate("xyz"):
            if not (lo[i] - POSITION_EPS <= 0.0 <= hi[i] + POSITION_EPS):
                raise CheckError(f"{mesh.name}: 原点が部品 '{self.part}' の外にある({axis} の範囲 {lo[i]:+.4f}〜{hi[i]:+.4f})")
        return f"原点が部品 '{self.part}' の中にある"


@dataclass(frozen=True)
class MaxFaces(ModelRule):
    """面数の上限(子を含む)。たくさん並ぶ物ほど小さくする."""

    limit: int

    def check(self, mesh: MeshData) -> str:
        count = sum(len(node.faces) for node in mesh.walk())
        if count > self.limit:
            raise CheckError(f"{mesh.name}: 面が {count} 枚ある(上限 {self.limit})")
        return f"面 {count} 枚(上限 {self.limit})"


@dataclass(frozen=True)
class AtFront(PointRule):
    """モデルの一番端にあるか。direction は "-y"(正面の端。銃口など)のように符号付きの軸で書く."""

    direction: str = "-y"

    def check(self, mesh: MeshData, name: str, point: Vec3) -> str:
        sign, axis = (-1.0, self.direction[1]) if self.direction.startswith("-") else (1.0, self.direction.lstrip("+"))
        i = _AXIS_INDEX[axis]
        lo, hi = bounds(mesh.verts)
        edge = lo[i] if sign < 0 else hi[i]
        if abs(point[i] - edge) > POSITION_EPS:
            raise CheckError(f"{mesh.name}: {name} が {self.direction} の端にない({axis}={point[i]:+.4f} / 端 {edge:+.4f})")
        return f"{name} が {self.direction} の端にある"


@dataclass(frozen=True)
class InsidePart(PointRule):
    """指定した部品の外接箱の中にあるか(左手で支える位置など).

    axes で調べる軸を絞れる。前後2つの輪で抱える物の中心のように、部品の間にあるのが正しい向きは外す(例: axes="xz")。
    """

    part: str
    axes: str = "xyz"

    def check(self, mesh: MeshData, name: str, point: Vec3) -> str:
        lo, hi = _part_bounds(mesh, self.part)
        if not all(lo[i] - POSITION_EPS <= point[i] <= hi[i] + POSITION_EPS for i in (_AXIS_INDEX[axis] for axis in self.axes)):
            raise CheckError(f"{mesh.name}: {name} が部品 '{self.part}' の外にある(調べた軸 {self.axes})")
        return f"{name} が部品 '{self.part}' の中にある" + ("" if self.axes == "xyz" else f"(軸 {self.axes})")


def _part_bounds(mesh: MeshData, part: str) -> tuple[Vec3, Vec3]:
    try:
        return bounds(mesh.part_verts(part))
    except KeyError as error:
        raise CheckError(f"{mesh.name}: 規則の基準にする部品 '{part}' が無い") from error
