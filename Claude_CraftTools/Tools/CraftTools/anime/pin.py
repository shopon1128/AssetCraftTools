"""ひし形の髪飾り。正面図でなぞった4つの角を、毛束の表面に載せる."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from anime.curves import Point, inside_polygon
from anime.parts import Part, unit
from anime.sheet import SheetView

_SEAT_STEPS = 6                   # 板の傾きと前後位置を直すと、下に来る所も変わるので、これだけくり返す
_GROOVE = (0.38, 0.62)            # 縁の中ほどに入る溝の色の範囲(縁の幅に対する比)
_GEM_EDGE = 1.35                  # 宝石の外周。縁の内側からここまでが黒い線(同上)
_SIDES = (0, 1, 2, 3)             # ひし形の辺。i 番目の辺は、i 番目の角(上・右・下・左の順)と次の角を結ぶ
_UPPER, _LOWER = (0, 3), (1, 2)   # 上の2辺と下の2辺

_Corner = tuple[str, int]         # 輪の名前と、角の番号


@dataclass(frozen=True)
class HairPin:
    """ひし形の髪飾り。長さは頭の高さに対する比."""

    corners: Sequence[Point]  # 正面図の4つの角(上・右・下・左)
    on: str                   # 載せる毛束の名前。隣の毛束の高さは見ない(前髪の端が下に来ると、浮いてしまうため)
    yaw: float                # 板の向き(度。0 が正面向き、90 が真横)。上下の傾きは、毛束の表面から決まる
    frame: float              # 縁の幅(中心から角までに対する比)
    height: float             # 板の表の面の、髪からの高さ。高いと、斜めから見たときに、まわりの線と縁のあいだに側面がのぞく
    sink: float               # 板を髪に埋める深さ。髪は丸く板は平らなので、角で髪から離れる分より深くする
    gem: float                # 宝石の頂点の、表の面からの高さ


def _beneath(points: np.ndarray, corners: np.ndarray, origin: np.ndarray, across: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """板の下に来る点の (across の向き, 縦, 板の面からの高さ)。どれも origin から測る."""
    axes = np.stack([across, np.cross(normal, across), normal], axis=1)
    local = (points - origin) @ axes
    return local[inside_polygon(local[:, :2], ((corners - origin) @ axes)[:, :2])].T


def _seat(pin: HairPin, plane: np.ndarray, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """髪飾りの4つの角(立体)と、板の向き。正面から見た形は plane のまま、毛束の表面に上と下の2か所で触れるように傾ける."""
    turn, pitch = np.radians(pin.yaw), 0.0
    along = np.array([np.cos(turn), np.sin(turn), 0.0])
    middle = plane.mean(axis=0)
    # 正面から見て板の下に来る、一番手前の髪から始める。離れた所から始めると、斜めを向いた板の下を探すときに、髪の無い所を見てしまう
    under = inside_polygon(points[:, [0, 2]], plane)
    if not under.any():
        raise ValueError(f"髪飾りの下に毛束 {pin.on} が無い")
    offset, at = plane - middle, np.array([middle[0], points[under, 1].min(), middle[1]])

    def placed() -> tuple[np.ndarray, np.ndarray]:
        normal = np.array([np.sin(turn) * np.cos(pitch), -np.cos(turn) * np.cos(pitch), np.sin(pitch)])
        back = -(offset @ normal[[0, 2]]) / normal[1]
        return at + np.stack([offset[:, 0], back, offset[:, 1]], axis=1), normal

    for _ in range(_SEAT_STEPS):
        corners, normal = placed()
        _, up, rise = _beneath(points, corners, at, along, normal)
        low, high = up < 0.0, up >= 0.0
        if not low.any() or not high.any():
            raise ValueError(f"髪飾りの下に毛束 {pin.on} が無い")
        # 中心より下の点と上の点を結ぶ線のうち、中心で一番高い線の上に置けば、ほかの点は全部その線の下に来る
        slope = (rise[high][None, :] - rise[low][:, None]) / (up[high][None, :] - up[low][:, None])
        level = (rise[low] - slope.T * up[low]).T
        best = np.unravel_index(level.argmax(), level.shape)
        at = at + [0.0, level[best] / normal[1], 0.0]
        pitch -= np.arctan(slope[best])
    corners, normal = placed()

    # 髪は横にも丸いので、上下の角を結ぶ線で山折りにして、左右の角も髪へ寄せる(平らなままだと、角が浮いて側面が見える)。
    # 板の表の面は髪より高いので、折った面は、その高さの半分までなら髪に沈んでもよい
    across = np.cross(unit(corners[2] - corners[0]), normal)
    side, _, rise = _beneath(points, corners, corners[0], across, normal)
    for i in (1, 3):
        share = side / ((corners[i] - corners[0]) @ across)  # 折り目で 0、その側の角で 1
        half = share > 0.0
        if half.any():  # 毛束の端に載っていて、片側の下に髪が無ければ、そちらは平らなまま
            corners[i, 1] += min(((rise[half] - pin.height / 2) / share[half]).max(), 0.0) / normal[1]
    return corners, normal


def _spread(corners: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """ひし形を、どの辺でも同じ幅だけ外へ広げるときの、4つの角の動き(幅が 1 のとき)."""
    out = np.cross(normal, unit(np.roll(corners, -1, axis=0) - corners))
    before = np.roll(out, 1, axis=0)
    return (before + out) / (1.0 + (before * out).sum(axis=1))[:, None]


def _band(outer: str, inner: str, sides: Sequence[int] = _SIDES) -> list[list[_Corner]]:
    """2つの輪のあいだに張る四角."""
    return [[(outer, i), (inner, i), (inner, (i + 1) % 4), (outer, (i + 1) % 4)] for i in sides]


def _facets(ring: str, peak: str, sides: Sequence[int]) -> list[list[_Corner]]:
    """輪の辺と頂点を結ぶ三角."""
    return [[(ring, i), (peak, i), (ring, (i + 1) % 4)] for i in sides]


def _flat(name: str, material: str, rings: dict[str, np.ndarray], hull: dict[str, np.ndarray], polygons: list[list[_Corner]]) -> Part:
    """平らな面を集めた部品。面ごとに頂点と法線を分け、角を立てる。hull は、輪ごとの、輪郭線の面を押し出す向き."""
    verts, normals, push, faces = [], [], [], []
    for polygon in polygons:
        points = np.array([rings[ring][i] for ring, i in polygon])
        faces += [[len(verts), len(verts) + i, len(verts) + i + 1] for i in range(1, len(points) - 1)]
        verts += [*points]
        normals += [unit(np.cross(points[1] - points[0], points[2] - points[0]))] * len(points)
        push += [hull[ring][i] for ring, i in polygon]
    return Part(name, material, np.array(verts), np.array(faces), normals=np.array(normals), hull=np.array(push))


def build_pin(pin: HairPin, views: dict[str, SheetView], hair: Sequence[Part], width: float) -> list[Part]:
    """width は輪郭線の太さ."""
    lock = next((part for part in hair if part.name == f"Hair_{pin.on}"), None)
    if lock is None:
        raise ValueError(f"髪飾りを載せる毛束 {pin.on} が無い")
    seat, normal = _seat(pin, views["front"].plane(np.array(pin.corners)), lock.verts)
    center, spread = (seat[0] + seat[2]) / 2, _spread(seat, normal)  # 中心は折り目の上に取る(外すと、内側の輪が板の面から離れる)

    def inside(amount: float) -> np.ndarray:
        """縁の外側から、縁の幅の amount 倍だけ中心へ寄った輪."""
        return center + (seat - center) * (1.0 - pin.frame * amount) + normal * pin.height

    # 髪に埋まる底から、表の面を外から内へたどって、宝石の頂点まで。底はすぼめる(縁と同じ大きさだと、角の側面がまわりの線の外にのぞく)。
    # 裏返してふくらませる輪郭線は、髪に載った物では髪の中に隠れてしまうので、まわりの線は表の面の高さに板として張る
    rings = {"foot": inside(_GROOVE[0]) - normal * (pin.height + pin.sink), "line": inside(0.0) + spread * width, "edge": inside(0.0),
             "groove": inside(_GROOVE[0]), "groove_end": inside(_GROOVE[1]), "inner": inside(1.0), "gem": inside(_GEM_EDGE),
             "peak": np.tile(center + normal * (pin.height + pin.gem), (4, 1))}
    # 裏返した面のほうは、真横や後ろから見て、髪の輪郭から板がはみ出す所の線になる。まわりの線より外へは出ない半分の太さにする
    lift = np.tile(normal / 2, (4, 1))
    hull = {name: lift for name in rings} | {"foot": spread / 2 - lift, "edge": spread / 2 + lift}
    # 溝と宝石は、下の2辺の側が暗い(設定画の塗り分け)
    return [
        _flat("PinFrame", "Metal", rings, hull, [*_band("foot", "edge"), *_band("edge", "groove"), *_band("groove", "groove_end", _UPPER), *_band("groove_end", "inner")]),
        _flat("PinLine", "Lash", rings, hull, [*_band("line", "edge"), *_band("inner", "gem")]),
        _flat("PinGemUpper", "Metal", rings, hull, _facets("gem", "peak", _UPPER)),
        _flat("PinGemLower", "Gem", rings, hull, [*_facets("gem", "peak", _LOWER), *_band("groove", "groove_end", _LOWER)]),
    ]
