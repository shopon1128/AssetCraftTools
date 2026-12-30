"""布と筒の面。立体の線(threeview.py)のあいだに格子を張り、縁に厚みと輪郭線を付ける."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline

from anime.curves import resample
from anime.parts import CORNER_REACH, SAME_SPOT, Part, drop_degenerate, grid_faces, unit

_EDGE_TILT = 0.5  # 縁の輪郭線を、面の外側へ起こす割合(起こさないと、布の厚みに隠れる)
_HANG_STEPS = 6   # ほかの布に重ねる布の、線を刻む数
_FLIP = np.array([-1.0, 1.0, 1.0])

Table = Sequence[tuple[float, float]]  # (位置 0〜1, 値) の表


@dataclass(frozen=True)
class Sheet:
    """1枚の布、または筒.

    lines は、縦の線なら 正面 → 左 → 背中 の順、横の線(hoops)なら 上 → 下 の順に並べる(この順なら表が外を向く)。
    """

    name: str
    material: str
    lines: Sequence[np.ndarray]
    size: tuple[int, int]        # 面を割る数 (縦, 横)
    hoops: bool = False          # lines が横の線か。横の線は、正面から左を回って背中へ向かう
    sides: str = "pair"          # pair: 左右の対を作る / whole: 中央をまたぐ1枚(左半分だけ書く)/ left・right: 片側だけ(右は、左の線を返す)
    closed: bool = False         # 一周つながる筒か(whole では、中央の線が両端にあれば自動で閉じる)
    corners: Sequence[int] = ()  # 折り目にする線の番号
    # 面が横に折れる所を、1つの段にそろえる指定。(段の番号, 線ごとの、その段に乗せる点の番号。None なら乗せない)。
    # そろえないと、折れる所が段を斜めに横切り、折れ目がぎざぎざになる
    pins: Sequence[tuple[int, Sequence[int | None]]] = ()
    lining: str | None = None    # 裏の材質。あれば、厚みのある布にする
    thick: float = 1.8           # 布の厚み(画素)
    under: Sequence[str] = ()    # この布の上に重なる布の名前。はみ出した所は、その裏へ押し込む
    gap: float = 3.4             # 上に重なる布との、表の面どうしの間(画素)。既定は、布の厚みと、輪郭線が見えるだけのすき間
    # 輪郭線の太さの割合(0 なら線を引かない)。(縦の位置, 横の位置ごとの割合の表) を上から並べる。位置はどちらも 0〜1 で、あいだは直線でつなぐ
    line: Sequence[tuple[float, Table]] = ((0.0, ((0.0, 1.0),)),)

    @property
    def lining_name(self) -> str:
        """裏地の部品の名前。塗りの定義でも、裏地はこの名前で指す."""
        return f"{self.name}_In"


@dataclass(frozen=True)
class Net:
    """線のあいだに張った格子."""

    grid: np.ndarray     # (縦, 横, 3)
    across: np.ndarray   # 横の位置(0〜1)。縦の線の間隔は一定ではないので持っておく
    cuts: Sequence[int]  # 折り目の列。両端も含む
    closed: bool

    @property
    def points(self) -> np.ndarray:
        return self.grid.reshape(-1, 3)

    @property
    def faces(self) -> np.ndarray:
        return grid_faces(*self.grid.shape[:2])

    def moved(self, points: np.ndarray) -> Net:
        return Net(points.reshape(self.grid.shape), self.across, self.cuts, self.closed)


def _centered(points: np.ndarray) -> bool:
    return bool(np.abs(points[..., 0]).max() < SAME_SPOT)


def _both_halves(sheet: Sheet) -> tuple[list[np.ndarray], bool, bool]:
    """左半分の線を左右に広げる。(線, 線どうしが一周つながるか, 線そのものが輪か)."""
    lines = [np.asarray(line, dtype=float) for line in sheet.lines]
    if sheet.sides != "whole" or sheet.closed:
        return lines, sheet.closed and not sheet.hoops, sheet.closed and sheet.hoops
    if sheet.hoops:
        if not all(_centered(line[[0, -1]]) for line in lines):
            raise ValueError(f"{sheet.name}: 左右にまたがる横の線は、中央で始まり、中央で終わる")
        return [np.concatenate([line, (line * _FLIP)[-2:0:-1]]) for line in lines], False, True
    flipped = [line * _FLIP for line in lines[::-1]]
    front, rear = _centered(lines[0]), _centered(lines[-1])
    if not front and not rear:
        raise ValueError(f"{sheet.name}: 左右にまたがる面は、最初か最後の線を中央に置く")
    if front and rear:
        return lines + flipped[1:-1], True, False
    return (lines + flipped[1:] if rear else flipped[:-1] + lines), False, False


def weave(sheet: Sheet) -> Net:
    """線のあいだに格子を張る。線の上の点は、長さで等間隔に取る(pins の段だけは、決められた点に乗せる)."""
    if sheet.pins and (sheet.hoops or sheet.sides == "whole"):
        raise ValueError(f"{sheet.name}: 段をそろえる指定(pins)は、縦の線の、左右に広げない布にだけ使える")
    lines, joined, loops = _both_halves(sheet)
    down, around = sheet.size
    along, across = (around, down) if sheet.hoops else (down, around)
    held = [[(row, spots[i]) for row, spots in sheet.pins if spots[i] is not None] for i in range(len(lines))]
    warp = np.stack([resample(line, along + 1, closed=loops, pins=pins) for line, pins in zip(lines, held)], axis=1)  # (線に沿う向き, 線, 3)
    if joined:
        warp = np.concatenate([warp, warp[:, :1]], axis=1)
    gap = np.linalg.norm(np.diff(warp, axis=1), axis=2).mean(axis=0)
    at = np.concatenate([[0.0], np.cumsum(gap)]) / gap.sum()
    # どの線も、必ず格子の列に乗せる(輪郭がなぞった線とずれず、折り目もぼけない)
    counts = [max(1, int(round(across * share))) for share in np.diff(at)]
    fine = np.concatenate([*(np.linspace(a, b, n, endpoint=False) for a, b, n in zip(at[:-1], at[1:], counts)), [1.0]])
    starts = np.concatenate([[0], np.cumsum(counts)])
    ends = sorted({0, *sheet.corners, len(at) - 1})
    grid = np.empty((along + 1, len(fine), 3))
    for a, b in zip(ends[:-1], ends[1:]):
        inside = slice(starts[a], starts[b] + 1)
        smooth_loop = joined and len(ends) == 2
        curve = CubicSpline(at[a: b + 1], warp[:, a: b + 1], axis=1, bc_type="periodic" if smooth_loop else "natural")
        grid[:, inside] = curve(fine[inside])
    if sheet.hoops:
        return Net(grid.transpose(1, 0, 2), np.linspace(0.0, 1.0, along + 1), (0, along), loops)
    return Net(grid, fine, [int(starts[i]) for i in ends], joined)


def seamless_normals(verts: np.ndarray, faces: np.ndarray, apart: np.ndarray | None = None) -> np.ndarray:
    """同じ位置の頂点を1つとみなした法線。apart の値が違う頂点どうしは分ける(折り目)."""
    spot = np.round(verts / SAME_SPOT).astype(np.int64)
    if apart is not None:
        spot = np.column_stack([spot, apart])
    _, group = np.unique(spot, axis=0, return_inverse=True)
    group = group.reshape(-1)
    a, b, c = (verts[faces[:, i]] for i in range(3))
    face, total = np.cross(b - a, c - a), np.zeros((group.max() + 1, 3))
    for i in range(3):
        np.add.at(total, group[faces[:, i]], face)
    return unit(total)[group]


def hanging(sheet: Sheet, head: float, up: float, inset: float, drop: Table) -> list[np.ndarray]:
    """sheet の裾の内側に重ねて、裾より先まで伸ばした布の、縦の線.

    up は裾から上へ重ねる長さ、inset は内側へ離す間、drop は裾より先へ伸ばす長さの (横の位置 0〜1, 長さ) の表。どれも画素で、head は立体の座標の 1 にあたる画素数。
    """
    net = weave(sheet)
    grid = (net.points - seamless_normals(net.points, net.faces) * inset / head).reshape(net.grid.shape)
    where, length = np.array(drop, dtype=float).T
    lines = []
    for i, at in enumerate(net.across[: -1 if net.closed else None]):
        column = grid[:, i]
        if sheet.sides == "whole":
            if net.grid[:, i, 0].min() < -SAME_SPOT:
                continue  # 右半分は、布を張るときに左から作る
            if _centered(net.grid[:, i]):
                column = column * [0.0, 1.0, 1.0]
        climb = column[::-1]
        rise = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(climb, axis=0), axis=1))]) * head
        height = np.linspace(up, -float(np.interp(at, where, length)), _HANG_STEPS)  # 裾からの高さ。負の所は、裾の向きのまままっすぐ伸ばす
        along = np.stack([np.interp(height, rise, climb[:, axis]) for axis in range(3)], axis=1)
        lines.append(along + unit(climb[0] - climb[1]) * np.maximum(-height, 0.0)[:, None] / head)
    return lines


def _borders(net: Net) -> list[tuple[np.ndarray, float]]:
    """開いた縁の (頂点の番号の並び, 向き)。向きは、並びの進む向きと面の表の向きの外積が、布の外を向くなら 1."""
    rows, cols = net.grid.shape[:2]
    ids = np.arange(rows * cols).reshape(rows, cols)
    found = [(ids[-1], 1.0), (ids[0], -1.0)]
    return found if net.closed else [*found, (ids[:, 0], 1.0), (ids[:, -1], -1.0)]


def _edge_push(net: Net, normals: np.ndarray) -> np.ndarray:
    """縁の頂点を、布に沿って外へ押し出す向き。縁でない所は 0。角では、両側の縁の線がそのままの太さでつながる長さにする."""
    verts = net.points
    total, count, inner = np.zeros_like(verts), np.zeros(len(verts)), np.ones(len(verts))
    for ids, sign in _borders(net):
        run = verts[ids]
        if np.linalg.norm(run[0] - run[-1]) < SAME_SPOT and np.linalg.norm(np.diff(run, axis=0), axis=1).sum() > SAME_SPOT:
            ahead = np.concatenate([run[1:], run[1:2]]) - np.concatenate([run[-2:-1], run[:-1]])  # 輪になった縁
        else:
            ahead = np.gradient(run, axis=0)
        out = unit(np.cross(unit(ahead), normals[ids])) * sign
        inner[ids] = np.where(count[ids] > 0, (total[ids] * out).sum(axis=1), 1.0)
        total[ids] += out
        count[ids] += 1
    double = count > 1
    push = total.copy()
    push[double] = total[double] / np.maximum(1.0 + inner[double], 2.0 / CORNER_REACH ** 2)[:, None]
    return push


def _line_share(levels: Sequence[tuple[float, Table]], across: np.ndarray, down: np.ndarray) -> np.ndarray:
    """Sheet.line の表から、点ごとの輪郭線の太さの割合."""
    at = np.interp(down, [level for level, _ in levels], np.arange(len(levels)))
    shares = np.stack([np.interp(across, *np.array(table, dtype=float).T) for _, table in levels])
    upper = np.minimum(at.astype(int), max(len(levels) - 2, 0))
    lower, point = np.minimum(upper + 1, len(levels) - 1), np.arange(len(at))
    return shares[upper, point] + (shares[lower, point] - shares[upper, point]) * (at - upper)


def build_sheet(sheet: Sheet, net: Net, head: float) -> list[Part]:
    """格子から作った布の部品(裏地があれば表と裏の2つ)。head は、立体の座標の 1 にあたる画素数."""
    rows, cols = net.grid.shape[:2]
    verts = net.points
    swell = seamless_normals(verts, net.faces)
    push = _edge_push(net, swell)
    on_edge = (push != 0.0).any(axis=1)

    # 折り目の列は、両側の面で法線を分けるために二重に持つ
    order = np.concatenate([np.arange(a, b + 1) for a, b in zip(net.cuts[:-1], net.cuts[1:])])
    segment = np.concatenate([np.full(b - a + 1, i + 1) for i, (a, b) in enumerate(zip(net.cuts[:-1], net.cuts[1:]))])
    inner_cut = np.isin(order, net.cuts[1:-1])
    ids = (np.arange(rows)[:, None] * cols + order).reshape(-1)
    joins = np.nonzero(np.diff(segment) == 0)[0]
    a = (np.arange(rows - 1)[:, None] * len(order) + joins).reshape(-1)
    b, d, e = a + 1, a + len(order), a + len(order) + 1
    faces = np.concatenate([np.stack([a, d, e], axis=1), np.stack([a, e, b], axis=1)])
    points = verts[ids]
    faces = drop_degenerate(points, faces)
    normals = seamless_normals(points, faces, np.tile(np.where(inner_cut, segment, 0), rows))
    uv = np.stack([np.tile(net.across[order], rows), np.repeat(np.linspace(1.0, 0.0, rows), len(order))], axis=1)
    line = _line_share(sheet.line, uv[:, 0], 1.0 - uv[:, 1])

    if sheet.lining is None:
        return [Part(sheet.name, sheet.material, points, faces, normals=normals, uvs=uv, hull=swell[ids], line=line)]

    under = verts - swell * sheet.thick / head
    outside, inside = np.where(on_edge[:, None], push + swell * _EDGE_TILT, swell), np.where(on_edge[:, None], push - swell * _EDGE_TILT, -swell)
    first = np.full(rows * cols, -1)  # 元の番号 → 折り目で二重にした後の番号
    first[ids[::-1]] = np.arange(len(ids))[::-1]
    rim_ids, rim_faces, start = [], [], len(points)
    for border, sign in _borders(net):
        k, n = np.arange(len(border) - 1), len(border)
        near, far = first[border], start + np.arange(n)
        strip = np.concatenate([np.stack([near[k], far[k], far[k + 1]], axis=1), np.stack([near[k], far[k + 1], near[k + 1]], axis=1)])
        rim_faces.append(strip if sign > 0 else strip[:, ::-1])
        rim_ids.append(border)
        start += n
    rim = np.concatenate(rim_ids)
    all_points = np.concatenate([points, under[rim]])
    # 縁の厚みの面は、表の布の続きとして塗る(向きどおりに光を当てると、縁だけが線のように明るくなったり暗くなったりする)
    face = Part(sheet.name, sheet.material, all_points, drop_degenerate(all_points, np.concatenate([faces, *rim_faces])),
                normals=np.concatenate([normals, swell[rim]]), uvs=np.concatenate([uv, uv[first[rim]]]), hull=np.concatenate([outside[ids], inside[rim]]),
                line=np.concatenate([line, line[first[rim]]]))
    # 裏地の線は、布の縁だけに要る。縁より内側まで押し出すと、細く折れた所で表へ突き抜けて、細い筋になる
    back = Part(sheet.lining_name, sheet.lining, under[ids], drop_degenerate(under[ids], faces[:, ::-1]), normals=-normals, uvs=uv, hull=inside[ids],
                line=np.where(on_edge[ids], line, 0.0))
    return [face, back]


def flipped(points: np.ndarray) -> np.ndarray:
    """左右を返した点."""
    return points * _FLIP


def mirrored(part: Part) -> Part:
    """左右を返した部品."""
    flip = lambda data: None if data is None else flipped(data)
    return Part(part.name, part.material, flipped(part.verts), part.faces[:, ::-1], normals=flip(part.normals), uvs=part.uvs, outline=part.outline,
                shade=part.shade, line=part.line, hull=flip(part.hull))
