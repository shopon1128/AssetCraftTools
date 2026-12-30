"""頭頂を覆うなめらかな1枚の面(殻)と、その上に引く毛束の境の線.

頭頂には多くの毛束の根元が集まる。毛束は同じ高さにそろえてあるが(envelope の Gather)、残した段差で線が細切れになるので、
殻で覆って隠し、境の線は殻の上に引き直す。毛束がそろっているので、殻は毛束の上から下へ、段差なしにもぐれる。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from anime.curves import Point, calm, profile, resample, smooth
from anime.envelope import Band, HairEnvelope, band_edges, opening
from anime.hair import SEAM_TAPER, Seam, Strand
from anime.head import FaceSurface
from anime.parts import Part, grid_faces, unit, vertex_normals
from anime.uvmap import hair_uv


@dataclass(frozen=True)
class CrownShape:
    """角度は、正面からの開き(度)で、左右対称."""

    over: float                   # 殻が、そろえた毛束の上に出る量
    meet: Sequence[Band]          # 下から上までのあいだで、殻が毛束の下から上へ出る。短いと、毛束の出口で頭の輪郭に段が付く
    under: float                  # 毛束の下へもぐった所での、殻の深さ(包み面から)
    hem: Sequence[Point]          # (角度, 裾の高さ)
    sink: Sequence[Point]         # (角度, 裾へ向けてさらに沈める量)。毛束のすき間から地肌が見えないように、毛束の奥でも頭を覆う
    dark: tuple[float, float]     # 影の色へ変わり始める高さと、変わり終える高さ。上は毛束と同じ明るさ、下は毛束のすき間からのぞく髪の奥


_COLUMNS, _ROWS, _DENSE = 96, 48, 240
_CROWD = 0.6     # 列を、正面と背面の中央へ寄せる強さ(0 で等間隔)。分け目のくぼみは幅が狭く、等間隔では列が足りない
_MARGIN = 0.025  # 頭の表面との余白(頭の幅に対する比)
_SINK_SPAN = 0.16  # 毛束の下へもぐってから、sink まで沈みきるまでの高さ

# 殻が毛束の下へこれだけもぐった所で、殻の輪郭線をなくし始め、なくし終える。線の幅だけもぐるより早く始めると、頭の輪郭に段が付く
_UNLINED = (0.008, 0.016)
_SAMPLES = 80    # 境の線を刻む数
_FEWEST = 4      # 毛束の縁のうち、線の見える行がこれより少なければ、境の線は引かない(毛束の輪郭線だけで足りる)
_CALM = 60.0     # 境の線をならす強さ。面の上へ移すときに、毛束の段差や分け目のくぼみで線が細かく折れるのを消す
_FLOAT = 0.002   # 境の線を、殻と毛束の表面から浮かせる量
_RIDGE = 0.45    # 境の線の盛り上がり(太さに対する比)。平らな帯にすると、斜めに見る所で細くなる。高すぎると、頭の輪郭からはみ出す
_WIDEN, _SWELL = 0.35, 0.45  # 普通の太さを超える分の、幅と盛り上がりへの配り方


class Crown:
    def __init__(self, shape: CrownShape, envelope: HairEnvelope, strands: Sequence[Strand]) -> None:
        self.shape, self.envelope, self.strands = shape, envelope, strands
        self._sink, self._meet = profile(shape.sink), band_edges(shape.meet)

    def _height(self, angle: np.ndarray, z: np.ndarray) -> np.ndarray:
        """殻の、包み面からの高さ."""
        opened = opening(angle)
        low, high = (edge(opened) for edge in self._meet)
        under = self.shape.under + self._sink(opened) * smooth((low - z) / _SINK_SPAN)
        return (self.envelope.shape.gather.level + self.shape.over + under) * smooth((z - low) / (high - low)) - under

    def tufts(self) -> list[Part]:
        """殻に隠れた所の輪郭線を消した毛束。残すと、線の面だけが殻を突き抜ける."""
        out, top, bottom = [], self.envelope.shape.gather.level + self.shape.over, min(low for _, low, _ in self.shape.meet)
        for part, _ in self.strands:
            shown, near = np.ones(len(part.verts)), part.verts[:, 2] > bottom
            angle, z, _ = self.envelope.coordinates(part.verts[near])
            # 殻が沈み始めたらすぐ、毛束がまだ下にいるうちに太らせておく。毛束が顔を出してから太らせると、入れ替わる所で頭の輪郭に段が付く
            shown[near] = smooth((top - self._height(angle, z)) / self.shape.over)
            out.append(replace(part, line=part.line * shown))
        return out

    def shell(self, face: FaceSurface) -> Part:
        shape, envelope = self.shape, self.envelope
        even = np.arange(_COLUMNS) / _COLUMNS * 2 * np.pi - np.pi
        angle = even - _CROWD * np.sin(2 * even) / 2
        low = profile(shape.hem)(np.abs(np.degrees(angle)))
        # 行は、頭頂から裾まで面に沿った長さで等間隔に置く。高さで等間隔にすると、平らな頭頂で行が足りず、屋根のように角ばる
        dense = envelope.top - 2.0e-4 - (envelope.top - low.min()) * np.linspace(0.0, 1.0, _DENSE) ** 2
        length = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(envelope.width(dense)), np.diff(dense)))])
        z = np.interp(np.linspace(0.0, 1.0, _ROWS)[:, None] * np.interp(-low, -dense, length), length, dense)
        angle = np.broadcast_to(angle, z.shape)
        height = self._height(angle, z)
        verts = face.outside(envelope.point(angle, z, height), _MARGIN).reshape(-1, 3)
        cap = np.stack([np.zeros(_COLUMNS - 2, dtype=int), np.arange(1, _COLUMNS - 1), np.arange(2, _COLUMNS)], axis=1)
        faces = np.concatenate([grid_faces(_ROWS, _COLUMNS, wrap=True), cap])
        normals = envelope.normal(angle, z).reshape(-1, 3)
        if (vertex_normals(verts, faces) * normals).sum() < 0:
            faces = faces[:, ::-1]
        # 毛束の下へもぐった先では、殻の輪郭線をなくす。残すと、毛束と毛束のすき間から黒い線がのぞく
        start, end = _UNLINED
        line = 1.0 - smooth((envelope.shape.gather.level - height - start) / (end - start)).reshape(-1)
        bright, dark = shape.dark
        return Part("HairCrown", "Hair", verts, faces, normals=normals, uvs=hair_uv(angle.reshape(-1), verts[:, 2]),
                    shade=smooth((bright - verts[:, 2]) / (bright - dark)), line=line)

    def _ridge(self, seam: Seam, unit_width: float) -> tuple[np.ndarray, np.ndarray] | None:
        """境の線の (頂点, 面). 毛束の縁の外側に付く、断面が弧の細い帯."""
        # 毛束をそろえていない所は、ふつうは毛束の輪郭線だけで境が見える。線の無い根元も除く。分け目の点のすぐ近くでは縁の向きが急に変わり、
        # 一緒にならすと、見える所の線まで縁から離れる
        drawn = (self.envelope.gathering(seam.points) > 0.0) | (seam.points[:, 2] > seam.low)
        rows = np.nonzero(drawn & (seam.width > 0.0))[0]
        if len(rows) < _FEWEST:
            return None
        edge, width, sights = (values[max(rows[0] - 1, 0):rows[-1] + 1] for values in (seam.points, seam.width, np.broadcast_to(seam.sight, seam.points.shape)))
        walked = lambda line: np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        points = resample(edge, _SAMPLES)
        length, given = walked(points), walked(edge)
        # 毛束をそろえた所では段差が小さく、毛束の輪郭線は隣に埋もれがちなので、そろえ始める高さまで引き、輪郭線に重ねて細く終わる
        ends = smooth(length / SEAM_TAPER) * smooth((length[-1] - length) / SEAM_TAPER)
        along = lambda values: np.interp(length / length[-1], given / given[-1], values)
        thick = along(width) * unit_width
        sight = unit(np.stack([along(values) for values in sights.T], axis=1))

        envelope = self.envelope
        angle, z, grow = envelope.coordinates(points)
        lift = np.maximum(self._height(angle, z), grow) + _FLOAT
        flat = calm(envelope.flatten(*envelope.coordinates(envelope.slide(points, sight, lift))[:2]), _CALM)
        line, up = envelope.from_flat(flat, lift), envelope.normal(*envelope.unflatten(flat))
        out = unit(np.cross(up, np.gradient(line, axis=0))) * seam.out
        # 三日月形のように太い線は、普通の太さを超える分を、幅と盛り上がりに分ける。頭頂の面は正面から見ると寝ているので、幅だけを増すと、
        # 正面で足りる太さが真横では太すぎる。盛り上がりだけを増すと、斜め前から見たときに、頭の輪郭からこぶになって出る
        thin = np.minimum(thick, unit_width)
        full = thin + _WIDEN * (thick - thin)
        wide, ridge = full * ends, (_RIDGE * thin + _SWELL * (thick - thin)) * ends
        # 両端は、外側へ寄せて細くする。毛束の縁へ寄せて細くすると、縁の外に出る輪郭線へ引き継ぐ所で、あいだに細いすき間が開く
        verts = np.stack([line + out * (full - wide * (1.0 - t))[:, None] + up * (ridge * np.sin(np.pi * t))[:, None] for t in np.linspace(0.0, 1.0, 5)], axis=1)
        faces = grid_faces(_SAMPLES, 5)
        if seam.out < 0:  # 縁の外側が、線を下へたどるときの左右どちらに来るかで、面の表裏が入れ替わる
            faces = faces[:, ::-1]
        return verts.reshape(-1, 3), faces

    def seam_lines(self, unit_width: float) -> Part:
        """殻の上の、毛束の境の線。unit_width は普通の太さの輪郭線の幅."""
        verts, faces, count = [], [], 0
        for seam in (seam for strand in self.strands for seam in strand.seams):
            strip = self._ridge(seam, unit_width)
            if strip is None:
                continue
            verts.append(strip[0])
            faces.append(strip[1] + count)
            count += len(strip[0])
        return Part("HairCrownLines", "HairLine", np.concatenate(verts), np.concatenate(faces), outline=False)
