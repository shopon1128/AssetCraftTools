"""部品の作り方(箱・角錐台・柱・中空の箱・曲がった棒・板・ロフト).

出典: PandoraJack の model_mesh.py と SOLDUSK の weapon_parts.py。
MeshData に混ぜ込むクラス(PartBuilders)として書き、`mesh.box(...)` のように呼べるようにする。
部品の作り方を足すときはここにメソッドを足す(MeshData の入れ物の部分は触らない)。

面の頂点は**外から見て反時計回り**に並べる。閉じた部品は符号付き体積が正になる(mesh.checks が確かめる)。
"""

from __future__ import annotations

import math

from mesh.geometry import Vec3, cross, normalize
from mesh.loft import Loft, build_loft

# 斜めの棒の基準を +Z から +Y に切り替える、進行方向の Z 成分の大きさ(ほぼ真上を向いた棒)
SWEEP_VERTICAL_THRESHOLD: float = 0.9

# hexahedron の上面。hollow_box が上面だけを取り除くのに使う
HEXAHEDRON_TOP: tuple[int, int, int, int] = (4, 5, 6, 7)


def hexahedron(bottom: list[tuple[float, float]], z0: float,
               top: list[tuple[float, float]], z1: float) -> tuple[list[Vec3], list[tuple[int, ...]]]:
    """底と上の四角形(上から見て反時計回り)をつないだ六面体。頂点 0〜3 が底、4〜7 が上."""
    verts = [(x, y, z0) for x, y in bottom] + [(x, y, z1) for x, y in top]
    faces = [
        (0, 3, 2, 1),  # 底
        HEXAHEDRON_TOP,  # 上
        (0, 1, 5, 4),  # -Y
        (1, 2, 6, 5),  # +X
        (2, 3, 7, 6),  # +Y
        (3, 0, 4, 7),  # -X
    ]
    return verts, faces


def round_radii(radius: float, segments: int) -> list[float]:
    """prism に渡す、円の断面の半径の並び."""
    return [radius] * segments


def fluted_radii(radius: float, flutes: int, depth_ratio: float) -> list[float]:
    """prism に渡す、溝付きの柱の断面。山と谷を交互に並べる(分割数は溝の数の2倍)."""
    deep = radius * (1.0 - depth_ratio)
    return [radius if i % 2 == 0 else deep for i in range(flutes * 2)]


class PartBuilders:
    """MeshData に混ぜ込む部品の作り方。self.add_part(...) を持つクラスで使う."""

    name: str

    def add_part(self, *args, **kwargs) -> None:
        """部品を足す。引数と本体は MeshData.add_part が正(ここに写すと、引数を足すたびに2か所を直すことになる)."""
        raise NotImplementedError

    def add_loft(self, loft: Loft, smooth: bool = True) -> None:
        """ロフト(断面を並べた筒)を部品として足す.

        既定で全面を滑らかにする。角の立て方は Blender 側の角度の閾値(mesh.data.SMOOTH_ANGLE)に任せる
        (円柱は滑らかに、箱の角と面取りは立つ)。
        """
        verts, faces = build_loft(loft)
        self.add_part(loft.name, verts, faces, loft.material, closed=True, smooth=smooth)

    def box(self, name: str, low: Vec3, high: Vec3, material: str) -> None:
        """軸に沿った直方体。low / high は対角の2点."""
        x0, y0, z0 = low
        x1, y1, z1 = high
        rect = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        self.add_part(name, *hexahedron(rect, z0, rect, z1), material, closed=True)

    def frustum(self, name: str, bottom: tuple[float, float, float, float], z0: float,
                top: tuple[float, float, float, float], z1: float, material: str) -> None:
        """四角錐台。bottom / top は (x0, y0, x1, y1)."""

        def corners(rect: tuple[float, float, float, float]) -> list[tuple[float, float]]:
            x0, y0, x1, y1 = rect
            return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

        self.add_part(name, *hexahedron(corners(bottom), z0, corners(top), z1), material, closed=True)

    def prism(self, name: str, center: tuple[float, float], z0: float, z1: float,
              radii_bottom: list[float], radii_top: list[float], material: str, smooth: bool = True) -> None:
        """Z 方向の角柱。底と上で半径が違ってよい(円柱・円錐台・溝付きの柱)。半径の数が分割数."""
        if len(radii_bottom) != len(radii_top):
            raise ValueError(f"{self.name}/{name}: 上下の分割数が違う")
        count = len(radii_bottom)
        cx, cy = center
        verts: list[Vec3] = []
        for z, radii in ((z0, radii_bottom), (z1, radii_top)):
            for i, radius in enumerate(radii):
                angle = 2.0 * math.pi * i / count
                verts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle), z))
        faces = []
        for i in range(count):
            j = (i + 1) % count
            faces.append((i, j, count + j, count + i))
        faces.append(tuple(count + i for i in range(count)))  # 上蓋
        faces.append(tuple(reversed(range(count))))  # 底
        # 側面だけ滑らかにし、蓋は平らにする(蓋まで滑らかにすると縁が丸く見える)
        smooths = [smooth] * count + [False, False]
        self.add_part(name, verts, faces, material, closed=True, smooth=smooths)

    def hollow_box(self, name: str, low: Vec3, high: Vec3, wall: float, floor: float,
                   outer_material: str, inner_material: str) -> None:
        """上が開いた箱。外側・縁・内側をつないで、1つの閉じた立体にする."""
        x0, y0, z0 = low
        x1, y1, z1 = high
        outer = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        inner = [(x0 + wall, y0 + wall), (x1 - wall, y0 + wall), (x1 - wall, y1 - wall), (x0 + wall, y1 - wall)]
        verts, box_faces = hexahedron(outer, z0, outer, z1)
        inner_verts, inner_faces = hexahedron(inner, z0 + floor, inner, z1)

        faces: list[tuple[int, ...]] = []
        materials: list[str] = []
        # 外側: 上面(4,5,6,7)を除いた 5 面
        for face in box_faces:
            if face != HEXAHEDRON_TOP:
                faces.append(face)
                materials.append(outer_material)
        # 内側: 上面を除き、向きを裏返す(空洞の側を向かせる)
        for face in inner_faces:
            if face != HEXAHEDRON_TOP:
                faces.append(tuple(reversed([i + 8 for i in face])))
                materials.append(inner_material)
        # 縁: 外の上端と内の上端をつなぐ
        for i in range(4):
            j = (i + 1) % 4
            faces.append((4 + i, 4 + j, 12 + j, 12 + i))
            materials.append(outer_material)
        self.add_part(name, verts + inner_verts, faces, materials, closed=True)

    def sweep(self, name: str, path: list[Vec3], width: float, height: float, material: str,
              floor: float | None = None) -> None:
        """四角い断面を折れ線に沿って押し出した、閉じた棒(反った脚・背板・紐).

        始点では、断面の「高さ」を上(+Z)に近い向き、「幅」を進行方向と上に直交する向きに取る
        (進行方向が真上に近いときは +Y を基準にする)。以降の断面は**前の断面の横向きを引き継ぐ**。
        点ごとに基準を選び直すと、途中で横向きが反転して棒がねじれ潰れる。
        floor を渡すと、始点の断面の角を床の高さ以上にそろえる(斜めの脚の接地面)。
        """
        if len(path) < 2:
            raise ValueError(f"{self.name}/{name}: 折れ線の点が2つ未満")
        rings: list[Vec3] = []
        side: Vec3 | None = None
        for i, point in enumerate(path):
            before = path[max(i - 1, 0)]
            after = path[min(i + 1, len(path) - 1)]
            tangent = normalize((after[0] - before[0], after[1] - before[1], after[2] - before[2]))
            if side is None:
                up = (0.0, 0.0, 1.0) if abs(tangent[2]) < SWEEP_VERTICAL_THRESHOLD else (0.0, 1.0, 0.0)
                side = normalize(cross(tangent, up))
            else:
                along = sum(side[k] * tangent[k] for k in range(3))
                side = normalize(tuple(side[k] - tangent[k] * along for k in range(3)))
            normal = cross(side, tangent)
            # 断面の4隅を、進行方向から見て反時計回り(normal × side = tangent の向き)に並べる
            for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
                rings.append(tuple(point[k] + normal[k] * a * height * 0.5 + side[k] * b * width * 0.5 for k in range(3)))
        if floor is not None:
            rings[:4] = [(x, y, max(z, floor)) for x, y, z in rings[:4]]
        count = len(path)
        faces: list[tuple[int, ...]] = []
        for i in range(count - 1):
            lower, upper = i * 4, (i + 1) * 4
            for j in range(4):
                k = (j + 1) % 4
                faces.append((lower + j, lower + k, upper + k, upper + j))
        faces.append(tuple(reversed(range(4))))  # 始点の蓋
        faces.append(tuple((count - 1) * 4 + j for j in range(4)))  # 終点の蓋
        self.add_part(name, rings, faces, material, closed=True)

    def quad(self, name: str, corners: list[Vec3], material: str) -> None:
        """1枚の板(閉じていない)。表から見て反時計回りに渡す."""
        self.add_part(name, list(corners), [(0, 1, 2, 3)], material, closed=False)
