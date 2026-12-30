"""毛束の髪。正面・側面・背面の設定画でなぞった毛束を、髪全体の包み面(envelope)に巻き付ける.

毛束は左右の縁の線だけを持ち、縁のあいだを丸くふくらませた、先の細い塊になる。毛束の境目の線は、重なりの段差に出る輪郭線が
そのまま描く。段差の無い所の線・影・つや(HairMark)は、同じ包み面を通して髪の絵に写す。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal, NamedTuple, Protocol

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d

from anime.curves import Point, calm, fair, profile, resample, smooth, stroke
from anime.envelope import HairEnvelope
from anime.head import FaceSurface
from anime.parts import Part, drop_degenerate, grid_faces, unit, weld
from anime.sheet import SheetView
from anime.uvmap import hair_uv, mirror_hair_uv

# なぞった側だけに置く / 左右の両方に置く / 反対側だけに置く(側面図は左側面しか無いので、右側だけの毛束に使う)
Side = Literal["drawn", "both", "opposite"]
Amount = float | Sequence[Point]  # 毛束の全体で同じ値か、(なぞった図の縦の画素, 値) の並び
WHORL = 1.0  # Tuft.root で、分け目の線の後ろの端(つむじ)を指す値。髪のどこよりも後ろの前後位置


class Seam(NamedTuple):
    """隣の毛束との境になる縁。頭頂では毛束が面(crown)に覆われるので、この縁を面の上に線として写す."""

    points: np.ndarray  # 根元から毛先への (n, 3)
    width: np.ndarray   # 普通の輪郭線を 1 とする太さ
    out: float          # 縁の外側。根元から毛先を向いて、右の縁なら 1、左の縁なら -1
    sight: np.ndarray   # なぞった図の視線。(3,) か、点ごとの (n, 3)。面の上へ移すときに、この向きに動かせば図の上の位置が変わらない
    low: float = np.inf  # 頭頂より下でも線を写す高さの下の端。既定では、頭頂だけに写す


class Strand(NamedTuple):
    part: Part
    seams: list[Seam]


@dataclass(frozen=True)
class Tuft:
    """1つの毛束。left・right は同じ毛先で終わる2本の線で、view の設定画の画素."""

    name: str
    view: str                     # "front" / "side" / "back"
    left: Sequence[Point]
    right: Sequence[Point]
    # (左の縁, 右の縁) の輪郭線の太さ。普通の線を 1 とする。隣の毛束の下にもぐる縁は 0(少しでも顔を出すと、線の切れ端が見える)
    line: tuple[Amount, Amount]
    # (左の縁, 右の縁) の境の線を、頭頂より下でも面の上に写す高さの下の端(Seam の low)。毛束の輪郭線は、真横から見ると束の奥の側にだけ出て、
    # 隣の毛束の面に隠れる。真横からも続けて見せたい縁に使う
    seam_low: tuple[float, float] = (np.inf, np.inf)
    # 生え際。分け目の線(正面の中央を、つむじから前へ下りる線)の上の前後位置 y。なぞった線は途中から始まるが、そこで切ると
    # 毛束の切り口が見えるので、ここまで延ばす。None なら延ばさない(ほかの毛束の下から出る毛束)
    root: float | None = WHORL
    layer: Amount = 0.0           # 包み面からの高さ。重なりの順を決める
    bulge: float = 0.014          # 中央のふくらみ
    thick: float = 0.020          # 裏側の厚み
    sink: tuple[Amount, Amount] = (0.0, 0.0)  # 左右の縁を、包み面から内側へ沈める量(隣の毛束の下へもぐらせる縁に使う)
    shade: Amount = 0.0           # 1 なら、いつも影の色(ほかの毛束の奥にある髪)
    side: Side = "drawn"
    # 左右の縁の、なぞった図では見えない向きの位置。(高さ, 値) の並びで、値は正面図・背面図なら y、側面図なら x。
    # 横髪のように、ほかの図から位置が決まる毛束に使う(None の縁は包み面のまま)
    depth: tuple[Sequence[Point] | None, Sequence[Point] | None] | None = None

    def build(self, views: dict[str, SheetView], envelope: HairEnvelope, face: FaceSurface) -> Strand:
        return build_tuft(self, views, envelope, face)


@dataclass(frozen=True)
class HairMark:
    """髪の絵に描く印(つや・影・細い線)。view の設定画の上でなぞる."""

    view: str
    color: str
    points: Sequence[Point]                # widths が無ければ、塗りつぶす多角形
    widths: Sequence[float] | None = None  # 渡すと、太さの変わる線
    side: Side = "drawn"


_MARK_LAYER = 0.014  # 印を付ける面の、包み面からの高さ(毛束のふつうの高さ)


def mark_polygons(marks: Sequence[HairMark], views: dict[str, SheetView], envelope: HairEnvelope) -> list[tuple[np.ndarray, str]]:
    """印を、髪の絵の上の (UV の多角形, 色) にする."""
    polygons = []
    for mark in marks:
        traced = np.array(mark.points, dtype=float) if mark.widths is None else stroke(mark.points, mark.widths)
        plane = views[mark.view].plane(traced)
        angle = envelope.angle_on(mark.view, plane[:, 0], envelope.before_lift(plane[:, 1], _MARK_LAYER), _MARK_LAYER)
        uv = hair_uv(np.unwrap(angle), plane[:, 1])
        sides = [uv] if mark.side == "drawn" else [mirror_hair_uv(uv)] if mark.side == "opposite" else [uv, mirror_hair_uv(uv)]
        for shape in sides:
            # 背面の中央をまたぐ印は絵の右端と左端に分かれるので、はみ出す側の反対にも置く
            polygons += [(shape + [shift, 0.0], mark.color) for shift in (-1.0, 0.0, 1.0)
                         if shape[:, 0].max() + shift > 0.0 and shape[:, 0].min() + shift < 1.0]
    return polygons


_DENSE = 240     # なぞった線を、まず細かく刻む数
_TRACE_SLACK = 0.5  # なぞった線をベジェ曲線に当てはめ直すときに許すずれ(設定画の画素)。なぞりの揺れと同じくらい
_SHEET_SLACK = 0.003  # 立体に置いた面を当てはめ直すときに許すずれ。設定画の 0.5 画素にあたる
_ROOT_ROWS = 40  # 生え際まで延ばす部分を刻む数
_END_DENSITY = 0.65  # 0 で等間隔、1 に近いほど、根元と毛先を細かく刻む(どちらも曲がりが急で、細かく刻まないと角ばる)
_TIP_LINE = (0.07, 0.12)  # 輪郭線を細くし始める所(毛先からの割合)と、毛先での太さ。太いままだと毛先が切り落としたように見える
_ROOT_LINE = 0.04  # 輪郭線が普通の太さになる所(根元からの割合)。根元の切り口に線を付けると、ほかの毛束の下から出る所に横線が見える
SEAM_TAPER = 0.05  # 面の上に写す境の線(Seam)の、両端を細くする長さ
FULL_WIDTH = 0.12  # 毛束の幅がこれより狭い所は、ふくらみと厚みも小さくする
_BACK_LINE = 0.4   # 毛束の幅が FULL_WIDTH のこの割合より狭い所は、背の輪郭線を縁の線の太さへ近づける


def row_places(rows: int) -> np.ndarray:
    """根元 0 〜 毛先 1 のどこに行を置くか."""
    even = np.linspace(0.0, 1.0, rows)
    return even - _END_DENSITY * np.sin(2 * np.pi * even) / (2 * np.pi)


def amount_at(amount: Amount, trace: np.ndarray) -> np.ndarray:
    """なぞった図の縦の画素 trace での値."""
    if isinstance(amount, (int, float)):
        return np.full(trace.shape, float(amount))
    return np.interp(trace, *np.array(amount, dtype=float).T)


class _Edge(NamedTuple):
    """包み面に巻き付けた、毛束の片方の縁。どれも、根元から毛先への行の数だけの並び."""

    angle: np.ndarray
    z: np.ndarray
    rise: np.ndarray    # 包み面からの高さ
    across: np.ndarray  # なぞった図での横位置
    trace: np.ndarray   # なぞった図の縦の画素


def traced_line(view: SheetView, points: Sequence[Point], count: int) -> np.ndarray:
    """なぞった点 → 手の揺れを消した曲線の上の count 点(なぞった図の画素)."""
    return fair(resample(np.array(points), count), _TRACE_SLACK * view.zoom)


def _wrap(tuft: Tuft, view: SheetView, line: Sequence[Point], envelope: HairEnvelope, rows: int) -> _Edge:
    """なぞった線を包み面に巻き付け、立体での長さで測って rows 点取る."""
    traced = traced_line(view, line, _DENSE)
    plane, trace = view.plane(traced), traced[:, 1]
    rise = amount_at(tuft.layer, trace)
    across, z = plane[:, 0], envelope.before_lift(plane[:, 1], rise)
    if tuft.root is not None:
        # なぞった絵の上で、生え際からまっすぐ線を引き足す(立体の上で引くと、丸い頭に沿ってふくらみ、つなぎ目が折れる)
        x, y, top = envelope.parting_point(tuft.root)
        start = {"front": x, "back": -x, "side": y}[tuft.view]
        down = np.linspace(0.0, 1.0, _ROOT_ROWS, endpoint=False) ** 2
        across = np.concatenate([start + (across[0] - start) * down, across])
        z = np.concatenate([top + (z[0] - top) * down, z])
        rise, trace = (np.concatenate([np.full(_ROOT_ROWS, values[0]), values]) for values in (rise, trace))
    angle = np.unwrap(envelope.angle_on(tuft.view, across, z, rise))
    length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(envelope.point(angle, z, rise), axis=0), axis=1))])
    target = row_places(rows) * length[-1]
    return _Edge(*(np.interp(target, length, values) for values in (angle, z, rise, across, trace)))


# 位置の指定(Tuft.depth)に切り替わっていく高さ。上は包み面、下は指定どおり
_DEPTH_FROM, _DEPTH_TO = 0.985, 0.82
_TIP_GATHER = 0.75  # 左右の縁の前後位置を、毛先へ向けて1点に寄せ始める所(根元 0 〜 毛先 1)
_FACE_GAP = 0.012  # 髪が顔にめり込まないように空けるすき間
_PUSH_SPREAD = 3   # 顔から押し出した量を、毛束の長さの方向へならす行の数


def _place(tuft: Tuft, sheet: np.ndarray, traced: tuple[np.ndarray, np.ndarray], mix: np.ndarray, u: np.ndarray) -> np.ndarray:
    """包み面の上の毛束を、指定した位置(Tuft.depth)へ動かす.

    sheet は (行, 列, 3)、traced は左右の縁のなぞった横位置、mix は列ごとの左 0 〜 右 1、u は行ごとの根元 0 〜 毛先 1。
    """
    seen, hidden = (1, 0) if tuft.view == "side" else (0, 1)  # なぞった図に写る向きと、写らない向き(x か y)
    edges = [sheet[:, 0], sheet[:, -1]]
    goals = [edge.copy() for edge in edges]
    for goal, line, across in zip(goals, tuft.depth, traced):
        if line is not None:
            goal[:, seen], goal[:, hidden] = across, profile(line)(goal[:, 2])
    # 毛先では左右の縁が1点に集まる。指定の値がずれていると、横から見たときに毛先が平らに切れて見えるので、中間へ寄せる
    middle = (goals[0][:, hidden] + goals[1][:, hidden]) / 2
    for goal in goals:
        goal[:, hidden] += (middle - goal[:, hidden]) * smooth((u - _TIP_GATHER) / (1.0 - _TIP_GATHER))
    between = lambda pair: pair[0][:, None] * (1 - mix[..., None]) + pair[1][:, None] * mix[..., None]
    # 両方の縁が決まっている毛束は、縁と縁を平らに結ぶ(丸みは bulge で付ける)。片方だけなら、包み面の丸みを残して縁の側だけ動かす
    target = between(goals) if None not in tuft.depth else sheet + between(goals) - between(edges)
    return sheet + (target - sheet) * smooth((_DEPTH_FROM - sheet[..., 2:]) / (_DEPTH_FROM - _DEPTH_TO))


# なぞった図に写らない向きの位置をならす強さ。なぞった線の小さな揺れは、その図の端(頭の横)では、写らない向きへ何倍にもなって出る。
# そのままだと、ほかの向きから見た毛束の線が波打つ
_CALM = 1000.0


def _push_off_face(points: np.ndarray, face: FaceSurface, rise: np.ndarray | float) -> np.ndarray:
    """顔にめり込む毛束を手前へ押し出す量(行ごと).

    点ごとに押し出すと、頬の角で隣の点と量が大きく変わって縁がギザギザになるので、毛束の幅の方向には同じだけ動かす。
    rise はその点の重なりの高さ(全部を同じ所へ押し出すと、毛束どうしの面が重なってちらつく)。
    """
    x, z = points[..., 0], points[..., 2]
    over = (np.abs(x) < face.width(z)) & (z > 0.0) & (z < face.top) & (points[..., 1] < face.edge(z))
    limit = face.depth(x.reshape(-1), z.reshape(-1)).reshape(x.shape) - _FACE_GAP - np.maximum(rise, 0.0)
    need = np.where(over, np.maximum(points[..., 1] - limit, 0.0), 0.0).max(axis=1)
    return gaussian_filter1d(maximum_filter1d(need, 2 * _PUSH_SPREAD + 1, mode="nearest"), _PUSH_SPREAD / 2, mode="nearest")


def _frame(sheet: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """毛束の行ごとの (左の縁から右の縁への向き, 表の向き). どちらも (行, 3) で、毛束の流れに直角."""
    across = sheet[:, -1] - sheet[:, 0]
    across[-1] = across[-2]  # 毛先は左右の縁が1点に集まって向きが無いので、手前の行から引き継ぐ
    # 細い毛束では、左右の縁の長さの違いで同じ行の点が上下にずれ、結んだ向きが流れに沿ってしまう。そのまま使うと、
    # 輪郭線が横へ太らず、細い毛束の縁だけ線が消える
    along = unit(np.gradient(sheet.mean(axis=1), axis=0))
    across = unit(across - (across * along).sum(axis=1, keepdims=True) * along)
    return across, unit(np.cross(along, across))


def outward(ahead: np.ndarray, points: np.ndarray, envelope: HairEnvelope) -> np.ndarray:
    """毛束の表の向きを、頭頂へ近づくほど髪全体の外向きに替える.

    根元では縁の向きが急に変わり、縁から決めた表の向きが横や裏を向く。そのまま厚みと輪郭線を付けると、線の面が表へ出る。
    """
    out = envelope.normal(envelope.facing(points), points[..., 2])
    return unit(ahead + (out - ahead) * envelope.gathering(points)[..., None])


def build_tuft(tuft: Tuft, views: dict[str, SheetView], envelope: HairEnvelope, face: FaceSurface, rows: int = 64, columns: int = 9) -> Strand:
    if tuft.left[-1] != tuft.right[-1]:
        raise ValueError(f"{tuft.name}: 左右の線の毛先が違う {tuft.left[-1]} / {tuft.right[-1]}")
    view = views[tuft.view]
    left = _wrap(tuft, view, tuft.left, envelope, rows)
    right = _wrap(tuft, view, tuft.right, envelope, rows)
    # 背面の中央をまたぐと角度が 2π 跳ぶので、右を左の近くへ寄せる
    right = right._replace(angle=right.angle + 2 * np.pi * np.round((left.angle - right.angle).mean() / (2 * np.pi)))

    c = np.linspace(-1.0, 1.0, columns)
    u = row_places(rows)[:, None]
    mix = (c[None] + 1) / 2
    across_edges = lambda a, b: a[:, None] * (1 - mix) + b[:, None] * mix
    angle, z, rise = (across_edges(getattr(left, name), getattr(right, name)) for name in ("angle", "z", "rise"))
    edge_l, edge_r = (envelope.point(edge.angle, edge.z) for edge in (left, right))
    slim = np.clip(np.linalg.norm(edge_l - edge_r, axis=1) / FULL_WIDTH, 0.0, 1.0)[:, None]
    arch = 1.0 - c[None] ** 2
    sink_l, sink_r = (amount_at(amount, edge.trace)[:, None] for amount, edge in zip(tuft.sink, (left, right)))
    base = rise - (sink_l * np.clip(-c, 0, 1)[None] ** 2 + sink_r * np.clip(c, 0, 1)[None] ** 2) * slim
    # 根元には多くの束が集まるので、薄くして盛り上がりを防ぐ
    root = np.clip(u / 0.25, 0.05, 1.0)
    bulge, thick = tuft.bulge * arch * slim * root, tuft.thick * np.sqrt(arch) * slim * root
    sheet = envelope.point(angle, z, base)
    if tuft.depth is not None:
        sheet = _place(tuft, sheet, (left.across, right.across), mix, u[:, 0])
    unseen = 0 if tuft.view == "side" else 1
    sheet[..., unseen] = calm(sheet[..., unseen], _CALM)
    # ふくらみと厚みは、包み面の外向きではなく毛束そのものの表の向きに付ける。頬の横で正面を向く毛束では、包み面の外向きに
    # 付けると表と裏が同じ面の中でずれるだけになり、交わってしまう
    across, ahead = (way[:, None] for way in _frame(sheet))
    ahead = outward(ahead, sheet, envelope)
    swell, inner = ahead * bulge[..., None], sheet - ahead * thick[..., None]
    if tuft.view == "front":
        placed = tuft.depth is not None and None not in tuft.depth  # 前後位置を絵から決めた毛束は、重なりの高さで位置が決まっていない
        push = _push_off_face(sheet + swell, face, 0.0 if placed else base + bulge)[:, None]
        sheet[..., 1] -= push
        inner[..., 1] -= push
    outer, inner = envelope.gathered(sheet, view.sight, swell), envelope.gathered(inner, view.sight)
    # 顔からの押し出しや頭頂でそろえる処理でも、行ごとに少しずつずれて揺れが出る。表と裏を同じ区切りで当てはめるのは、薄い所で交わらせないため。
    # 頭頂の近くは、そろえた高さのままにする(わずかでも崩すと、毛束が頭頂の面を突き抜けて、黒いかけらが見える)
    both = np.concatenate([outer, inner], axis=1)
    fixed = envelope.gathering(both)[..., None]
    outer, inner = np.split(fair(both, _SHEET_SLACK) * (1.0 - fixed) + both * fixed, 2, axis=1)
    seams = [Seam(outer[:, column], amount_at(width, edge.trace), side, view.sight, low)
             for column, width, edge, side, low in zip((0, -1), tuft.line, (left, right), (-1.0, 1.0), tuft.seam_low)]
    # 境の線を面の上に写す範囲では、毛束の輪郭線を消す。残すと、横から見たときに、写した線の後ろへ切れ端が並ぶ。
    # 下の端では、写した線が細くなり始める前に、輪郭線を太らせきる(同時に入れ替えると、そこだけ線が細くなる)
    edges = across_edges(*(seam.width * (1.0 - smooth((seam.points[:, 2] - seam.low) / SEAM_TAPER - 1.0)) for seam in seams))
    shade = across_edges(*(amount_at(tuft.shade, edge.trace) for edge in (left, right)))
    return Strand(solidify(tuft.name, outer, inner, across, ahead, c, u, edges, slim, angle, envelope, shade), seams)


def solidify(name: str, outer: np.ndarray, inner: np.ndarray, across: np.ndarray, ahead: np.ndarray, c: np.ndarray, u: np.ndarray, edges: np.ndarray,
             slim: np.ndarray, angle: np.ndarray, envelope: HairEnvelope, shade: np.ndarray | float = 0.0) -> Part:
    """毛束の表 outer と裏 inner の格子(行, 列, 3)を、閉じた立体にする.

    c は列の位置(左の縁 -1 〜 右の縁 1)、u は行の位置(根元 0 〜 毛先 1)の (行, 1)。across・ahead は、その点での左の縁から右の縁への
    向きと、表の向き。edges は縁の輪郭線の太さ、angle は影と絵の位置を決める包み面の角度、shade は表を影の色にする度合いで、
    どれも (行, 列)。slim は毛束の幅の細さ(行, 1)で、FULL_WIDTH 以上の幅なら 1。
    """
    behind = slice(-3, 0, -2)  # 裏は見えにくいので、1列おきに間引く
    around = lambda front, back: np.concatenate([front, back[:, behind]], axis=1)  # 表を左から右、裏を右から左へ1周する
    ring = around(outer, inner)
    rows, count = ring.shape[:2]
    cap = np.stack([np.zeros(count - 2, dtype=int), np.arange(1, count - 1), np.arange(2, count)], axis=1)
    faces = np.concatenate([grid_faces(rows, count, wrap=True), cap])
    # 頭頂でそろえた所の縁の線は、頭頂の面の上に引き直す(crown)。毛束の側にも残すと、面から出てくる所で本体からはみ出して、線にこぶが付く
    edges = edges * (1.0 - envelope.gathering(outer))
    # 縁の線が細い所(生え際・房の境)でも、毛束の背は普通の太さにする。背は、頭の輪郭になる向きから見たときだけ線に見える。
    # 付け根のように幅そのものが線の太さに近い所では、背の線が縁からはみ出して見えるので、縁の太さに合わせる
    arch = 1.0 - c[None] ** 2
    back = arch ** 2 * smooth(slim / _BACK_LINE)  # 2乗は、線の無い縁のすぐ内側で背の線が立ち上がって、縁に細い線が見えるのを防ぐため
    line = np.maximum(edges, 1.0 - (1.0 - edges) * (1.0 - back)) * np.clip((1.0 - u) / _TIP_LINE[0], _TIP_LINE[1], 1.0) * smooth(u / _ROOT_LINE)
    # 輪郭線の面を押し出す向き。断面を丸い棒とみなした外向き
    flat, round_part = across * c[None, :, None], ahead * np.sqrt(arch)[..., None]
    hull = around(flat + round_part, flat - round_part)
    # 裏側(髪の内側)は常に影の色にする。正面図で、あごの両脇に見える暗い髪がこれ
    under = around(np.broadcast_to(shade, edges.shape), np.ones_like(edges))
    verts, faces, first = weld(ring.reshape(-1, 3), faces)
    # 縁の線は、どのビューでも左から右へ角度が増える向きなので、格子の巻き方のままで外を向く。
    # 体積の符号で裏返すと、表と裏が交わるほど薄い束で判定を誤る
    faces = drop_degenerate(verts, faces)
    turn, line, hull, under = (values.reshape(-1, *values.shape[2:])[first] for values in (around(angle, angle), around(line, line), hull, under))
    return Part(f"Hair_{name}", "Hair", verts, faces, normals=envelope.normal(turn, verts[:, 2]), uvs=hair_uv(turn, verts[:, 2]),
                shade=under, line=line, hull=hull)


def _mirrored(strand: Strand) -> Strand:
    flip, part = np.array([-1.0, 1.0, 1.0]), strand.part
    part = replace(part, name=part.name + "_R", verts=part.verts * flip, faces=part.faces[:, ::-1], normals=part.normals * flip,
                   hull=part.hull * flip, uvs=mirror_hair_uv(part.uvs))
    return Strand(part, [seam._replace(points=seam.points * flip, out=-seam.out, sight=seam.sight * flip) for seam in strand.seams])


class HairPiece(Protocol):
    """毛束の種類。ふつうの毛束(Tuft)と、折れ目のある毛束(lock.Lock)."""

    side: Side

    def build(self, views: dict[str, SheetView], envelope: HairEnvelope, face: FaceSurface) -> Strand: ...


def build_tufts(tufts: Sequence[HairPiece], views: dict[str, SheetView], envelope: HairEnvelope, face: FaceSurface) -> list[Strand]:
    strands = []
    for tuft in tufts:
        strand = tuft.build(views, envelope, face)
        if tuft.side != "opposite":
            strands.append(strand)
        if tuft.side != "drawn":
            strands.append(_mirrored(strand))
    return strands
