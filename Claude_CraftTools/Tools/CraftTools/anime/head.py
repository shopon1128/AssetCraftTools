"""顔・頭蓋・首。正面の輪郭と横顔から「奥行きの関数」を作り、正面から見た平面のメッシュを持ち上げる."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial import Delaunay

from anime.curves import Point, closed_loop, inside_polygon, profile, signed_area, smooth
from anime.parts import SAME_SPOT, Part, drop_degenerate, grid_faces, unit, vertex_normals, weld
from anime.uvmap import skin_uv

# 顔の面の細かさ(頭の高さに対する比)
_GRID = 0.026        # ふだんの間隔
_FINE = 0.009        # 目・鼻・口のまわり
EYE_RIM = _FINE      # 目の穴の縁を刻む間隔。縁につなぐ目の部品もこれで刻む(点がずれると、継ぎ目に隙間が出る)
_MIN_GAP = 0.62      # 点を間引く距離(その場所の間隔に対する比)
_JAW_FINE_TO = 0.22  # あごの線とその近くの面を細かく刻む高さの上端
_CHIN_FINE_TO = 0.11  # あご先のまわりを、さらに細かく刻む高さの上端
# あごの線の内側に、線と平行に点を並べる距離と、列の中の点の間隔。見下ろすと、見える輪郭があごの線のすぐ内側(見下ろし 25 度で 0.015 まで)
# へ移る。横と縦の格子の点だけだと、急に回り込む面を粗い三角形で張ることになり、輪郭線が波打つ
_JAW_RINGS = (0.0025, 0.005, 0.008, 0.012, 0.018, 0.027, 0.040)
_JAW_STEP = 0.008
_CREST = 0.04        # 顔の中央で、左右の頬への傾きをつなぐ丸みの大きさ
_TURN = (0.82, 0.92)  # 顔が側面へ回り込み始める所と、そこから先は全部を側面として扱う所(顔の幅に対する比)
# 目の穴からこの距離までは輪郭線を付けず、その先で普通の太さへ戻す。付けると、斜めから見たときに穴の縁から線の面がのぞき、
# 目尻に細い線が何本も並んで見える
_EYE_LINE = (0.020, 0.040)
# 頭の底の面は首の中まで続くので、首に近づくほど輪郭線をなくす(首の半径に対する比で、なくし終える所と、なくし始める所)。
# 首の中まで付けると、首との境で線の面がはみ出して、短い横線に見える
_NECK_LINE = (1.40, 2.00)
_SKULL_FROM = 0.15   # 後頭部の面の下の端。ここから下は、頭の底の面が首までつなぐ
# 頭の底の面の、首の中に入る端。縁の高さのこの割合に、のどの高さを足した所へ、首の太さのこの割合まで入れる
_THROAT_SLOPE, _THROAT, _THROAT_IN = 0.5, 0.033, 0.9
# 頭の底の面が影になり始める所。{縁の高さ: 縁 0 〜 首 1}。あご先の下は首の手前まで明るく、あごの角に近づくと縁のすぐ下から影になる
# (側面図)。あご先のすぐ後ろから影にすると、横顔のあごの線の下に影がのぞいて、汚れて見える
_THROAT_SHADE = {0.0: 0.60, 0.030: 0.45, 0.058: 0.10, 0.080: 0.05}
_SHADE_STEP = 0.05   # 影へ移り終えるまでの幅。両側に点の列を置いて、切り替えをこの中に収める(離れると、影の筋が何本もにじむ)


@dataclass(frozen=True)
class HeadShape:
    """頭の輪郭。どれも (高さ, 値) の点で、設定画からなぞる."""

    half_width: Sequence[Point]  # 正面の輪郭の半幅
    edge_y: Sequence[Point]      # その輪郭の線が、前後のどこを通るか(下はあごの線、上は側頭部)
    front_y: Sequence[Point]     # 横顔の前の線(鼻を除く)
    back_y: Sequence[Point]      # 後頭部の線
    nose_y: Sequence[Point]      # 鼻が前へ出る量
    nose_width: Sequence[Point]  # 鼻の半幅
    neck: Sequence[tuple[float, float, float, float]]  # 首を水平に切った輪。(高さ, 半幅, 前の線, 後ろの線)
    # 顔を水平に切った断面の形。正面図と側面図だけでは決まらず、斜めから見た頬の輪郭と、両目の位置の後ろへの下がり方で決まる
    front_power: Sequence[Point]  # 角ばり。2 が楕円、大きいほど頬の角で急に側面へ回り込む
    slant: Sequence[Point]        # 中央から頬へ、横に1進むごとに後ろへ下がる量
    shading_center: tuple[float, float, float]  # 顔の影を整えるための、球の中心
    shading_blend: float         # 球の法線をどれだけ使うか(残りは形そのものの法線)


class FaceSurface:
    """(x, z) → 顔の表面の y."""

    def __init__(self, shape: HeadShape) -> None:
        self.shape = shape
        self.width, self.edge = profile(shape.half_width), profile(shape.edge_y)
        self.front, self.back = profile(shape.front_y), profile(shape.back_y)
        self._nose, self._nose_w = profile(shape.nose_y), profile(shape.nose_width)
        self._power, self._slant = profile(shape.front_power), profile(shape.slant)
        self.top = max(z for z, _ in shape.half_width)

    def _plate(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        """側面へ回り込む前の、顔の正面の面."""
        return self.front(z) + self._slant(z) * (np.hypot(x, _CREST) - _CREST)

    def depth(self, x: np.ndarray, z: np.ndarray, nose: bool = True, reach: float = 1.0) -> np.ndarray:
        """reach は、頬の角での回り込みを顔の幅のどこで止めるか(その先は正面の面と平行に延ばす。顔より外へ張り出すまつ毛に使う)."""
        w = np.maximum(self.width(z), 1.0e-6)
        t = np.clip(np.abs(x) / w, 0.0, reach)
        n = self._power(z)
        plate, edge = self._plate(x, z), self.edge(z)
        y = plate + (edge - plate) * (1.0 - (1.0 - t ** n) ** (1.0 / n))
        if nose:
            y = y - self._nose(z) * np.exp(-((x / self._nose_w(z)) ** 2))
        return y

    def lift(self, plane: np.ndarray, offset: float = 0.0, nose: bool = True, reach: float = 1.0) -> np.ndarray:
        """平面 (x, z) の点を顔の上へ置く。offset は奥へずらす量(負で手前)."""
        x, z = plane[:, 0], plane[:, 1]
        return np.stack([x, self.depth(x, z, nose, reach) + offset, z], axis=1)

    def unroll(self, plane: np.ndarray) -> np.ndarray:
        """平面 (x, z) の横を、頬の回り込みに沿った弧の長さに開く。輪郭の近くは奥行きが急に変わるので、平面のままでは距離が実際より短く出る."""
        w = np.maximum(self.width(plane[:, 1]), 1.0e-6)
        return np.stack([np.arcsin(np.clip(plane[:, 0] / w, -1.0, 1.0)) * w, plane[:, 1]], axis=1)

    def roll(self, flat: np.ndarray) -> np.ndarray:
        """unroll の逆."""
        w = np.maximum(self.width(flat[:, 1]), 1.0e-6)
        return np.stack([np.sin(np.clip(flat[:, 0] / w, -np.pi / 2, np.pi / 2)) * w, flat[:, 1]], axis=1)

    def slide(self, plane: np.ndarray, to: np.ndarray) -> np.ndarray:
        """平面 (x, z) の点を縦に動かした先 to を、顔に沿うように直す.

        頬の角から外は、横のわずかな違いで奥行きが大きく変わる。縦にだけ動かすと、顔の幅が狭くなる分だけ側面へ回り込んで奥へ飛ぶので、
        顔の幅が変わる割合で横にも動かす。
        """
        width = self.width(plane[:, 1])
        turned = smooth((np.abs(plane[:, 0]) - width * _TURN[0]) / np.maximum(width * (_TURN[1] - _TURN[0]), 1.0e-6))
        narrower = np.divide(self.width(to[:, 1]), width, out=np.ones(len(plane)), where=width > 0.0)
        return to * np.stack([1.0 + (narrower - 1.0) * turned, np.ones(len(plane))], axis=1)

    def side_x(self, y: np.ndarray, z: np.ndarray) -> np.ndarray:
        """頭の横の表面の x(キャラクターの左側)."""
        edge = self.edge(z)
        t = np.where(y > edge, (y - edge) / (self.back(z) - edge), (edge - y) / (edge - self.front(z)))
        return self.width(z) * np.sqrt(np.clip(1.0 - t * t, 0.0, 1.0))

    def outside(self, points: np.ndarray, margin: float) -> np.ndarray:
        """頭の中に入っている点を、水平に外へ出す。margin は頭の表面からの余白(頭の幅に対する比)."""
        x, y, z = points[..., 0], points[..., 1], np.clip(points[..., 2], 0.0, self.top - 1.0e-3)
        edge = self.edge(z)
        ahead = y < edge
        reach = np.where(ahead, edge - self._plate(x, z), self.back(z) - edge)
        n = np.where(ahead, self._power(z), 2.0)
        ratio = (np.abs(x / self.width(z)) ** n + np.abs((y - edge) / reach) ** n) ** (1.0 / n)
        scale = np.where(points[..., 2] < self.top, np.maximum((1.0 + margin) / np.maximum(ratio, 1.0e-6), 1.0), 1.0)
        return np.stack([x * scale, edge + (y - edge) * scale, points[..., 2]], axis=-1)

    def shading_normals(self, verts: np.ndarray) -> np.ndarray:
        return unit(verts - np.array(self.shape.shading_center))


class NeckSurface:
    """(まわりの角度, 高さ) → 首の表面。角度は、正面が 0、キャラクターの左が 90 度."""

    def __init__(self, shape: HeadShape) -> None:
        rings = np.array(sorted(shape.neck), dtype=float)
        self.low, self.high = float(rings[0, 0]), float(rings[-1, 0])
        self._cut = PchipInterpolator(rings[:, 0], rings[:, 1:])

    def _oval(self, z: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """その高さの輪の (半幅, 中心の y, 前後の半径)."""
        half, front, back = np.moveaxis(self._cut(np.clip(z, self.low, self.high)), -1, 0)
        return half, (front + back) / 2, (back - front) / 2

    def ring(self, angle: np.ndarray, z: np.ndarray, scale: float = 1.0) -> np.ndarray:
        half, middle, deep = self._oval(z)
        return np.stack([np.sin(angle) * half * scale, middle - np.cos(angle) * deep * scale, z], axis=-1)

    def angle(self, points: np.ndarray) -> np.ndarray:
        return np.arctan2(points[:, 0], self._oval(points[:, 2])[1] - points[:, 1])

    def away(self, points: np.ndarray) -> np.ndarray:
        """首の中心からの離れ具合。首の表面で 1."""
        half, middle, deep = self._oval(points[:, 2])
        return np.hypot(points[:, 0] / half, (points[:, 1] - middle) / deep)


def _thin(points: np.ndarray, gaps: np.ndarray) -> np.ndarray:
    """先にある点を優先して、近すぎる点を捨てる."""
    kept: list[int] = []
    for i, p in enumerate(points):
        if kept:
            d = np.linalg.norm(points[kept] - p, axis=1)
            if (d < np.minimum(gaps[i], gaps[kept]) * _MIN_GAP).any():
                continue
        kept.append(i)
    return np.array(kept)


def _offset_loop(loop: np.ndarray, amount: float) -> np.ndarray:
    ahead, behind = np.roll(loop, -1, axis=0), np.roll(loop, 1, axis=0)
    tangent = unit(ahead - behind)
    normal = np.stack([tangent[:, 1], -tangent[:, 0]], axis=1)
    return loop + normal * amount * np.sign(signed_area(loop))


def _jaw_line(face: FaceSurface) -> np.ndarray:
    """あごの線の片側。あご先から上へ、肌に沿って等間隔に刻んだ点(unroll で開いた平面)."""
    zs = np.linspace(0.0, _JAW_FINE_TO, 400)
    half = face.unroll(np.stack([face.width(zs), zs], axis=1))
    length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(half, axis=0), axis=1))])
    at = np.linspace(0.0, length[-1], int(round(length[-1] / _JAW_STEP)) + 1)
    return np.stack([np.interp(at, length, half[:, i]) for i in range(2)], axis=1)


def _jaw_rings(face: FaceSurface, half: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """あごの線の内側に、線の点と列をそろえて並べる点と、点ごとの間隔."""
    line = np.concatenate([half[:0:-1], half * [-1.0, 1.0]])
    along = np.gradient(line, axis=0)
    inside = unit(np.stack([along[:, 1], -along[:, 0]], axis=1))
    rings, gaps = [], []
    for inward, spacing in zip(_JAW_RINGS, np.diff([0.0, *_JAW_RINGS])):
        ring = line + inside * inward
        clear = np.linalg.norm(ring[:, None] - line[None], axis=2).min(axis=1) > inward * 0.95  # あご先の角では、反対側の線に寄りすぎた点が出る
        rings.append(face.roll(ring[clear]))
        gaps.append(np.full(len(rings[-1]), spacing))
    return np.concatenate(rings), np.concatenate(gaps)


def build_face(face: FaceSurface, eye_holes: list[np.ndarray], mouth: tuple[float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """目の穴を開けた顔の前面。(頂点, 面, 輪郭の線の頂点番号(上 → あご → 上の順)) を返す."""
    # 輪郭の線。あご先とあごの角は、そのまま輪郭線の形になるので細かく刻む(粗いと角ばって見える)
    jaw_line = _jaw_line(face)
    zs = np.concatenate([jaw_line[1:-1, 1], np.linspace(_JAW_FINE_TO, face.top - 0.03, 28), face.top - np.geomspace(0.02, 1.0e-4, 8)])
    right = np.stack([face.width(zs), zs], axis=1)
    rim = np.concatenate([right[::-1], [[0.0, 0.0]], right * [-1, 1], [[0.0, face.top]]])

    loops = [closed_loop(h, EYE_RIM) for h in eye_holes]
    fine = [np.concatenate([loop, _offset_loop(loop, _FINE), _offset_loop(loop, _FINE * 2.3)]) for loop in loops]
    mz = np.arange(mouth[1] - 0.03, mouth[1] + 0.13, _FINE)
    nose_mouth = np.stack(np.meshgrid(np.arange(-5, 6) * _FINE, mz), axis=-1).reshape(-1, 2)

    phi = np.linspace(-1.0, 1.0, 31)[1:-1] * np.pi / 2
    # あごの近くは面が急に回り込むので細かくする(粗いと、斜めから見たあごの線が角ばり、輪郭線の面も突き出る)
    rows = [(z, gap) for low, high, gap in ((0.004, _CHIN_FINE_TO, _GRID / 4), (_CHIN_FINE_TO, _JAW_FINE_TO, _GRID / 2), (_JAW_FINE_TO, face.top - 0.01, _GRID))
            for z in np.arange(low, high, gap)]
    grid = np.concatenate([np.stack([np.sin(phi) * face.width(z), np.full(len(phi), z)], axis=1) for z, _ in rows])

    jaw, jaw_gaps = _jaw_rings(face, jaw_line)
    plane = np.concatenate([rim, *fine, nose_mouth, jaw, grid])
    gaps = np.concatenate([np.full(len(rim), 0.004), *[np.full(len(f), _FINE) for f in fine],
                           np.full(len(nose_mouth), _FINE), jaw_gaps, np.repeat([gap for _, gap in rows], len(phi))])
    hole = np.zeros(len(plane), dtype=bool)
    edge = {tuple(p) for loop in loops for p in loop}
    for loop in loops:
        hole |= inside_polygon(plane, loop)
    on_edge = np.array([tuple(p) in edge for p in plane])
    in_face = np.abs(plane[:, 0]) <= face.width(plane[:, 1]) + 1.0e-9
    keep = np.where((~hole | on_edge) & in_face)[0]
    keep = keep[_thin(face.unroll(plane[keep]), gaps[keep])]
    plane = plane[keep]

    flat = face.unroll(plane)  # 正面の平面のまま三角形を張ると、輪郭の近くが細長くなる
    faces = Delaunay(flat).simplices
    mid = plane[faces].mean(axis=1)
    mid_flat = flat[faces].mean(axis=1)
    ok = np.abs(mid_flat[:, 0]) <= face.width(mid_flat[:, 1]) * np.pi / 2
    for loop in loops:
        ok &= ~inside_polygon(mid, loop)
    faces = faces[ok]
    verts = face.lift(plane)
    # 正面(-Y)を向く巻き方にそろえる。三角形を張った平面で見る(正面から見た平面では、輪郭の近くの細長い三角形の向きが逆に出ることがある)
    a, b, c = (flat[faces[:, i]] for i in range(3))
    turn = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    faces[turn < 0] = faces[turn < 0][:, ::-1]
    rim_count = len(rim)
    rim_ids = np.where(keep < rim_count)[0]
    return verts, faces, rim_ids


def _skull_row(face: FaceSurface, z: float, columns: int = 22) -> np.ndarray:
    """その高さの、左の側頭部から後ろを回って右の側頭部までの線."""
    phi = np.linspace(0.0, np.pi, columns)
    w, e, b = float(face.width(z)), float(face.edge(z)), float(face.back(z))
    return np.stack([w * np.cos(phi), e + (b - e) * np.sin(phi), np.full(columns, z)], axis=1)


def _skull_back(face: FaceSurface, zs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rows = [_skull_row(face, z) for z in zs]
    return np.concatenate(rows), grid_faces(len(rows), len(rows[0]))


def _under_head(face: FaceSurface, neck: NeckSurface, rim: np.ndarray, top: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """頭の底。下の縁(前はあごの線、後ろは後頭部の下の端)から首の中まで、一周張る面。点・面・点ごとの影の強さ."""
    line = np.concatenate([rim[rim[:, 2] <= top + SAME_SPOT], _skull_row(face, top)[1:-1]])
    angle = neck.angle(line)
    order = np.argsort(angle)
    line, angle = line[order], angle[order]
    inner = neck.ring(angle, np.maximum(line[:, 2], 0.0) * _THROAT_SLOPE + _THROAT, _THROAT_IN)
    start = np.interp(line[:, 2], list(_THROAT_SHADE), list(_THROAT_SHADE.values()))
    full = start + _SHADE_STEP
    places = (np.zeros(len(line)), start / 2, start, full, (full + 1.0) / 2, np.ones(len(line)))
    verts = np.concatenate([line + (inner - line) * place[:, None] for place in places])
    return verts, grid_faces(len(places), len(line), wrap=True), np.repeat([0.0, 0.0, 0.0, 1.0, 1.0, 1.0], len(line))


def _neck(neck: NeckSurface, columns: int = 36, rows: int = 14) -> tuple[np.ndarray, np.ndarray]:
    angle = np.arange(columns) / columns * 2 * np.pi
    verts = np.concatenate([neck.ring(angle, np.full(columns, z)) for z in np.linspace(neck.high, neck.low, rows)])
    return verts, grid_faces(rows, columns, wrap=True)


def build_head(shape: HeadShape, eye_holes: list[np.ndarray], mouth: tuple[float, float]) -> tuple[list[Part], FaceSurface]:
    face, throat = FaceSurface(shape), NeckSurface(shape)
    front, front_faces, rim_ids = build_face(face, eye_holes, mouth)
    rim = front[rim_ids]
    zs = np.sort(rim[(rim[:, 0] >= 0.0) & (rim[:, 2] >= _SKULL_FROM), 2])[::-1]
    back, back_faces = _skull_back(face, zs)
    under, under_faces, under_shade = _under_head(face, throat, rim, float(zs.min()))

    pieces = [(front, front_faces), (back, back_faces), (under, under_faces)]
    verts = np.concatenate([p for p, _ in pieces])
    start = np.cumsum([0] + [len(p) for p, _ in pieces])
    faces = np.concatenate([f + s for (_, f), s in zip(pieces, start)])
    # 向きをそろえる: 頭の中心から外へ
    middle = np.array([0.0, -0.05, 0.42])
    a, b, c = (verts[faces[:, i]] for i in range(3))
    inward = np.einsum("ij,ij->i", np.cross(b - a, c - a), (a + b + c) / 3 - middle) < 0
    inward[: len(front_faces)] = False
    faces[inward] = faces[inward][:, ::-1]
    verts, faces, first = weld(verts, faces)
    faces = drop_degenerate(verts, faces)
    normals = unit(vertex_normals(verts, faces) * (1 - shape.shading_blend) + face.shading_normals(verts) * shape.shading_blend)
    # 頭の底の面だけを影にする。縁の上の点は顔の面のもの(先に並べた面の番号が残る)なので、影は顔へはみ出さない
    under_side = first >= start[2]
    shade = np.concatenate([np.zeros(start[2]), under_shade])[first]
    # 鼻先の輪郭線は、正面から見ると黒い線になって残るので細くする
    tip_z = max(shape.nose_y, key=lambda point: point[1])[0]
    tip = np.array([0.0, face.depth(np.zeros(1), np.array([tip_z]))[0], tip_z])
    line = 0.35 + 0.65 * np.clip((np.linalg.norm(verts - tip, axis=1) - 0.05) / 0.05, 0.0, 1.0)
    rims = np.concatenate([closed_loop(hole, EYE_RIM) for hole in eye_holes])
    to_eye = np.linalg.norm(verts[:, None, [0, 2]] - rims[None], axis=2).min(axis=1)
    ahead = verts[:, 1] < face.edge(verts[:, 2])
    line = np.where(ahead, line * np.clip((to_eye - _EYE_LINE[0]) / (_EYE_LINE[1] - _EYE_LINE[0]), 0.0, 1.0), line)
    line = line * (1.0 - under_side * np.clip((_NECK_LINE[1] - throat.away(verts)) / (_NECK_LINE[1] - _NECK_LINE[0]), 0.0, 1.0))
    head = Part("Head", "Skin", verts, faces, normals=normals, uvs=skin_uv(verts), shade=shade, line=line)
    nv, nf = _neck(throat)
    # あごの影が落ちる所。首の上のほうを影の色にする
    neck = Part("Neck", "Skin", nv, nf, normals=vertex_normals(nv, nf), uvs=skin_uv(nv), shade=np.clip((nv[:, 2] + 0.11) / 0.03, 0.0, 1.0))
    return [head, neck], face
