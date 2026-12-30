"""目(白目・瞳・まつ毛・まぶたの線)。設定画でなぞった平面の形を、顔の面に沿わせて重ねる."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from anime.curves import Point, Stroke, closed_loop, fill, inside_polygon, resample, signed_area, smooth, stroke
from anime.decal import DETAIL, carry, decal
from anime.head import EYE_RIM, FaceSurface
from anime.lids import LidLines, LidShape, ShutLids
from anime.parts import SAME_SPOT, Part, drop_degenerate, grid_faces
from anime.sheet import SheetView

_CURVE_POINTS = 24     # まつ毛の縁の1本を、滑らかにして刻む数
# まつ毛の手前の面と奥の面を、それぞれ顔の回り込みに沿わせる範囲(顔の幅に対する比)。目尻の先だけ、2枚のあいだが厚みになる。
# 手前の面は早めに顔から離して外へ張り出し(斜めから見た奥の目で、目尻の太さが残る)、奥の面は顔に沿わせる(横顔で、まつ毛が短くならない)
_LASH_REACH = (0.90, 0.97)
_LASH_LIFT = -0.0045   # まつ毛を顔の面から手前へ浮かせる量
_LASH_ROOT = 0.005     # 手前の面が顔から離れきるまでの、目の穴の縁からの距離。縁の内側は顔に付けておく(離すと、斜めから見て白目との間に奥の髪がのぞく)
_LASH_TUCK = 0.045     # まぶたがこれだけ下りると、手前の面も顔に沿う。目尻の先は頬の横の房と同じ高さまで下りるので、張り出したままだと房を突き抜ける
_WHITE_GRID = 0.014    # 白目の面の細かさ。目の穴の縁(EYE_RIM)より粗くする(細かいと縁の辺がさらに割られて、壁の点とずれる)
_WHITE_ROOM = 0.002    # まぶたが動く途中でも、白目と瞳のあいだに残す奥行き
_BOX_MARGIN = 0.05     # 白目の絵に収める範囲の、目の穴のまわりの余白(目の幅・高さに対する比)


@dataclass(frozen=True)
class EyeTrace:
    """キャラクターの左目の形。座標は view の設定画でなぞった画素(右目は左右を返して使う)."""

    view: SheetView
    iris_center: Point
    iris_radius: Point
    opening: Sequence[Point]         # 白目・瞳が見える範囲(閉じた多角形)
    lash: Sequence[Sequence[Point]]  # まつ毛の縁。角から角までの滑らかな線を、順につないで1周させる(上の縁・目尻の外・目尻の内・下の縁)
    shade: Sequence[Point]           # 白目のうち、まつ毛の影が落ちる範囲(閉じた多角形)
    crease: Stroke                   # 二重の線
    lower: Stroke                    # 下まぶたの線
    corner: Stroke                   # 目尻の下の、短い赤み
    white_depth: float = 0.010
    iris_depth: float = 0.005

    def to_face(self, points: Sequence[Point] | np.ndarray, side: float) -> np.ndarray:
        """なぞった画素 → 顔の平面 (x, 高さ). side は 1 が左目、-1 が右目."""
        return self.view.plane(np.asarray(points, dtype=float)) * [side, 1.0]

    def traced(self, plane: np.ndarray, side: float) -> np.ndarray:
        """to_face の逆."""
        return self.view.traced(np.asarray(plane, dtype=float) * [side, 1.0])

    def hole(self, side: float) -> np.ndarray:
        return self.to_face(self.opening, side)

    @property
    def lids(self) -> LidLines:
        return LidLines(self.lash[-1], self.opening)

    @property
    def box(self) -> tuple[np.ndarray, np.ndarray]:
        """白目の絵に収める範囲(なぞった画素の 左上, 右下). 絵を描く側もこれを使う."""
        p = np.asarray(self.opening, dtype=float)
        low, high = p.min(axis=0), p.max(axis=0)
        return low - (high - low) * _BOX_MARGIN, high + (high - low) * _BOX_MARGIN


@dataclass(frozen=True)
class IrisShape:
    """瞳の動き。shift は (キャラクターの左へ, 上へ) 動く量で、頭の高さに対する比."""

    shift: Point = (0.0, 0.0)
    scale: float = 1.0


def _outline(curves: Sequence[Sequence[Point]]) -> np.ndarray:
    """角から角までの線をそれぞれ滑らかにして、閉じた多角形につなぐ。隣り合う線は端の点を共有する."""
    for line, following in zip(curves, [*curves[1:], curves[0]]):
        if tuple(line[-1]) != tuple(following[0]):
            raise ValueError(f"縁の線がつながっていない: {line[-1]} と {following[0]}")
    return np.concatenate([resample(np.array(line, dtype=float), _CURVE_POINTS)[:-1] for line in curves])


def _build_white(trace: EyeTrace, face: FaceSurface, side: float, tag: str, lids: Mapping[str, LidShape]) -> Part:
    """白目。目の穴の奥の面と、穴の縁からその面までを埋める壁(無いと、斜めから見たときに縁の内側から頭の奥がのぞく).

    奥の面もまぶたと一緒に動かす。絵も一緒に動くので、まつ毛の影は、目を見開いても伏せても、まつ毛のすぐ下に付いてくる。
    """
    rim = closed_loop(trace.hole(side), EYE_RIM)
    if signed_area(rim) > 0:  # 壁の表を穴の内側へ向ける(左右を返すと、縁をたどる向きも逆になる)
        rim = rim[::-1]
    points, faces = fill(rim, _WHITE_GRID)
    edge = np.arange(len(rim))  # fill の最初の点は、渡した多角形の点と同じ
    walls = np.concatenate([edge + len(points), edge])[grid_faces(2, len(rim), wrap=True)]
    place = lambda plane: np.concatenate([face.lift(plane, trace.white_depth, nose=False), face.lift(plane[edge])])  # 奥の面は、鼻の出っ張りを拾わない
    verts = place(points)

    def moved(shape: LidShape) -> np.ndarray:
        target = place(face.slide(points, trace.to_face(trace.lids.move(shape, trace.traced(points, side)), side)))
        # シェイプキーは点をまっすぐに動かす。目の高さの顔はくぼんでいるので、動きの途中では面より手前へ出る。瞳を隠さないように、行き先を奥へ下げておく
        halfway = ((verts + target) / 2)[: len(points)]
        short = face.depth(halfway[:, 0], halfway[:, 2], nose=False) + trace.iris_depth + _WHITE_ROOM - halfway[:, 1]
        target[: len(points), 1] += 2.0 * np.maximum(short, 0.0)
        return target - verts

    (left, top), (right, bottom) = trace.box
    low, high = trace.to_face([(left, bottom), (right, top)], side)
    return Part(f"EyeWhite_{tag}", "EyeWhite", verts, np.concatenate([faces, walls]), normals=face.shading_normals(verts), outline=False,
                uvs=(np.concatenate([points, rim]) - low) / (high - low), shapes={name: moved(shape) for name, shape in lids.items()})


def _build_iris(trace: EyeTrace, face: FaceSurface, side: float, tag: str, irises: Mapping[str, IrisShape], rings: int = 7, columns: int = 40) -> Part:
    """瞳。平らに近い円盤で、白目より手前・目の穴の縁より奥に置く。絵は左右の目で鏡写しになる(瞳孔とハイライトが鼻の側へ寄る)."""
    angle = np.arange(columns) / columns * 2 * np.pi
    r = np.linspace(1.0, 0.0, rings)[:, None]
    u, v = (r * np.cos(angle)).reshape(-1), (r * np.sin(angle)).reshape(-1)

    def disc(shape: IrisShape) -> np.ndarray:
        traced = np.array(trace.iris_center) + np.stack([u, -v], axis=1) * trace.iris_radius * shape.scale
        return face.lift(trace.to_face(traced, side) + shape.shift, trace.iris_depth, nose=False)

    verts = disc(IrisShape())
    faces = grid_faces(rings, columns, wrap=True)
    a, b, c = (verts[faces[:, i]] for i in range(3))
    normal = np.cross(b - a, c - a)
    faces[normal[:, 1] > 0] = faces[normal[:, 1] > 0][:, ::-1]
    faces = faces[np.linalg.norm(normal, axis=1) > 1.0e-10]
    return Part(f"Iris_{tag}", "Iris", verts, faces, normals=face.shading_normals(verts), outline=False,
                uvs=np.stack([u / 2 + 0.5, v / 2 + 0.5], axis=1), shapes={name: disc(shape) - verts for name, shape in irises.items()})


def _build_lash(trace: EyeTrace, face: FaceSurface, side: float, tag: str, lids: Mapping[str, LidShape]) -> Part:
    """まつ毛。ほとんどは1枚の面で、目尻の先だけが前後に厚みのある閉じた形になる."""
    outline = trace.to_face(_outline(trace.lash), side)
    points, front = fill(outline, DETAIL)
    rim = closed_loop(trace.hole(side), DETAIL)
    from_eye = np.linalg.norm(points[:, None] - rim[None], axis=2).min(axis=1) * ~inside_polygon(points, rim)
    free = smooth(from_eye / _LASH_ROOT)

    def layers(plane: np.ndarray, spread: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """手前の面と奥の面。spread は、手前の面が顔から離れる割合."""
        near, far = (face.lift(plane, _LASH_LIFT, reach=reach) for reach in _LASH_REACH)
        near[:, 1] = far[:, 1] + (near[:, 1] - far[:, 1]) * spread
        return near, far

    near, far = layers(points, free)
    thick = far[:, 1] > near[:, 1]
    behind = np.where(thick, len(points) + np.cumsum(thick) - 1, np.arange(len(points)))  # 厚みの無い所では、奥の面も手前の頂点を使う
    edges = {(int(a), int(b)) for face_ in front for a, b in zip(face_, np.roll(face_, -1))}
    a, b = np.array([(a, b) for a, b in edges if (b, a) not in edges]).T
    walls = [np.stack([b, a, behind[a]], axis=1), np.stack([b, behind[a], behind[b]], axis=1)]
    verts = np.concatenate([near, far[thick]])
    faces = drop_degenerate(verts, np.concatenate([front, behind[front][thick[front].any(axis=1)][:, ::-1], *walls]))

    def moved(shape: LidShape) -> np.ndarray:
        target = trace.to_face(_outline(trace.lids.lash(shape, trace.lash)), side)
        plane = carry(points, outline, target if isinstance(shape, ShutLids) else face.slide(outline, target))  # 閉じた目のまつ毛は、行き先を直に書いてある
        near, far = layers(plane, free * (1.0 - smooth((points - plane)[:, 1] / _LASH_TUCK)))
        return np.concatenate([near, far[thick]]) - verts

    return Part(f"Lash_{tag}", "Lash", verts, faces, normals=face.shading_normals(verts), outline=False,
                shapes={name: moved(shape) for name, shape in lids.items()})


def build_eye(trace: EyeTrace, face: FaceSurface, side: float, lids: Mapping[str, LidShape], irises: Mapping[str, IrisShape]) -> list[Part]:
    """片目の部品。lids・irises は、表情で使う {形の名前: まぶた・瞳の動き}."""
    tag = "L" if side > 0 else "R"

    def line(name: str, material: str, traced: Stroke, offset: float, moved: Callable[[LidShape, Stroke], Stroke]) -> Part:
        polygon = lambda line_: [trace.to_face(stroke(*line_), side)]
        return decal(face, f"{name}_{tag}", material, polygon(traced), offset, {key: polygon(moved(shape, traced)) for key, shape in lids.items()})

    return [
        _build_white(trace, face, side, tag, lids),
        _build_iris(trace, face, side, tag, irises),
        _build_lash(trace, face, side, tag, lids),
        line("Crease", "Crease", trace.crease, -0.0025, trace.lids.crease),
        line("LowerLid", "Lash", trace.lower, -0.0030, trace.lids.line),
        line("EyeCorner", "LineFaint", trace.corner, -0.0025, trace.lids.line),
    ]


def lid_skin(head: Part, face: FaceSurface, trace: EyeTrace, lids: Mapping[str, LidShape]) -> dict[str, np.ndarray]:
    """目のまわりの肌の動き。閉じるときは、まぶたの肌が目の穴を覆う."""
    ahead = head.verts[:, 1] < face.edge(head.verts[:, 2]) - SAME_SPOT  # 顔の輪郭の上の点は、後頭部の面とつながっているので動かさない
    skin = head.verts[ahead][:, [0, 2]]

    def outward(side: float) -> np.ndarray:
        """目尻から外へ、肌に沿って測った距離(なぞった画素). 目尻より内側は負."""
        points, corner = (trace.traced(face.unroll(plane), side)[:, 0] for plane in (skin, trace.to_face([max(trace.opening)], side)))
        return points - corner

    across = {side: outward(side) for side in (1.0, -1.0)}
    out = {}
    for name, shape in lids.items():
        plane = skin
        for side, distance in across.items():
            plane = trace.to_face(trace.lids.move(shape, trace.traced(plane, side), distance), side)
        out[name] = np.zeros_like(head.verts)
        out[name][ahead] = face.lift(face.slide(skin, plane)) - face.lift(skin)
    return out
