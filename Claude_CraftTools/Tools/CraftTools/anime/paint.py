"""服の絵。布ごとに絵の区画を取り、設定画でなぞった模様・影・縫い目を、布の表面へ写して描く.

布の上の点は、格子(cloth.Net)から立体の位置が決まり、そこから三面図のどの画素かが決まる。だから模様も、形と同じく設定画の画素で書ける。
描く絵は2枚。1枚目は光の当たる色で、透明度に「光が当たっていても影にする所」(0 が影)を入れる。2枚目は影の色。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from anime.cloth import Net, Sheet, Table, flipped, seamless_normals
from anime.curves import Loop, inside_polygon, smooth
from anime.layers import Surface, blocked, surfaces
from anime.parts import Part, unit
from anime.threeview import ThreeView

_PAD = 6             # 区画のまわりに、縁の色を延ばす幅(絵の画素。縮めて見たときに、隣の区画の色がにじまないように)
_SWATCH = 8          # 模様の無い材質の、1色の区画の大きさ(絵の画素)
_LINING_SCALE = 0.4  # 裏地の区画の細かさ(表に対する比)。裏地には色の移り変わりしか描かない
_FACING = 0.05       # 面がどれだけ見る側を向いていれば、そのビューの模様を写すか(面の向きと視線の内積)の既定
_LEAD = {"front": 0.25, "side": 0.0, "back": 0.0}  # しわの影を写すビューを選ぶときの、加点(内積に足す)。一番よく見られる正面図を優先する
_HANDOVER = 0.15     # しわの影を写すビューが入れ替わる境目の、ぼかしの幅(内積の差)
_EDGE_STEP = 0.25    # 縁の線を刻む間隔(設定画の画素)
_CAST_STEP = 1.0     # 落ちる影を調べる点の間隔(設定画の画素)
_CAST_SMOOTH = 0.8   # 落ちる影の境をならす強さ(調べる点の数)
_CAST_RISE = 1.6     # 影を落とす光の、高さと外向きの比(大きいほど真上に近く、影が長くなる)
_CHUNK = 200_000     # 一度に距離を測る点の数
_SRGB_KNEE = 0.04045


def rgb(color: str) -> np.ndarray:
    return np.array([int(color[i: i + 2], 16) for i in (1, 3, 5)], dtype=float) / 255.0


def _linear(value: np.ndarray) -> np.ndarray:
    return np.where(value <= _SRGB_KNEE, value / 12.92, ((value + 0.055) / 1.055) ** 2.4)


def _display(value: np.ndarray) -> np.ndarray:
    return np.where(value <= _SRGB_KNEE / 12.92, value * 12.92, 1.055 * np.maximum(value, 0.0) ** (1 / 2.4) - 0.055)


@dataclass
class Patch:
    """絵の中の、布1枚ぶんの区画。points などは、区画の画素ごとの値."""

    sides: str
    points: np.ndarray             # (縦, 横, 3) 立体の位置
    normals: np.ndarray            # (縦, 横, 3) 面の向き
    net: Net | None
    view: ThreeView
    fine: float                    # 設定画の1画素が、絵の何画素か
    color: np.ndarray              # (縦, 横, 3) 光の当たる色
    lit: np.ndarray = field(init=False)  # (縦, 横) 0 なら、光が当たっていても影

    def __post_init__(self) -> None:
        self.lit = np.ones(self.points.shape[:2])


@dataclass(frozen=True, kw_only=True)
class Paint:
    """塗り。書いた順に重ねる."""

    on: Sequence[str]          # 塗る布の名前。裏地は、名前の後ろに _In を付ける(Sheet.lining_name)
    color: str | None = None   # #rrggbb か、材質の名前(その材質の色)。省くと影にする(塗る布の影の色になる)
    amount: float = 1.0        # 濃さ

    def cover(self, patch: Patch, others: Mapping[str, list[Surface]]) -> np.ndarray:
        """画素ごとの、塗る割合(0〜1)。others は、ほかの布の {名前: 面}."""
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class Mark(Paint):
    """設定画の上でなぞった形."""

    view: str              # なぞったビュー(front / side / back)
    loops: Sequence[Loop]  # 多角形の並び(設定画の画素)
    both: bool = False     # 左右の両方に塗る。左右の対になる布では、どちら側でなぞっても両方に付くので要らない
    wrap: bool = False     # 見る側を向いていない面にも塗る(一周する線)
    soft: float = 0.0      # 縁のぼかし(設定画の画素)
    facing: float = _FACING  # 色を塗るときに、面がどれだけ見る側を向いていれば塗るか(大きくすると、横のビューまで回り込まない)

    def cover(self, patch: Patch, others: Mapping[str, list[Surface]]) -> np.ndarray:
        sheet = getattr(patch.view, self.view)
        right = np.array([-sheet.sight[1], sheet.sight[0], 0.0])
        middle = np.mean([np.mean(np.asarray(loop, dtype=float)[:, 0]) for loop in self.loops])
        lateral = abs(right[0]) > 0.5  # 正面図・背面図は、横がキャラクターの左右になる
        turned = lateral and patch.sides in ("pair", "right") and (middle - sheet.center) * right[0] < 0.0
        out = np.zeros(patch.points.shape[:2])
        for flip in ([True] if turned else [False]) + ([not turned] if self.both else []):
            points, normals = (flipped(patch.points), flipped(patch.normals)) if flip else (patch.points, patch.normals)
            facing = self._facing(patch.view, normals)
            if not facing.any():
                continue
            at = np.stack([sheet.center + points @ right * sheet.head, sheet.chin - points[..., 2] * sheet.head], axis=-1)
            for loop in self.loops:
                out = np.maximum(out, facing * _covered(at, np.asarray(loop, dtype=float), max(self.soft, 1.0 / patch.fine)))
        return out

    def _facing(self, view: ThreeView, normals: np.ndarray) -> np.ndarray:
        """面の向きから決まる、写す割合."""
        if self.wrap:
            return np.ones(normals.shape[:2])
        toward = {name: normals @ getattr(view, name).sight for name in _LEAD}
        if self.color is not None:
            return (toward[self.view] > self.facing).astype(float)
        # しわの影は、同じしわがビューごとに少し違う所へ描かれている。重ねて写すと別の模様に見えるので、その面が一番よく見えるビューの物だけを使う
        own = toward.pop(self.view) + _LEAD[self.view]
        rival = np.max([(np.abs(value) if name == "side" else value) + _LEAD[name] for name, value in toward.items()], axis=0)  # 側面図は、左右の両側に使う
        return np.clip(0.5 + (own - rival) / _HANDOVER, 0.0, 1.0)


@dataclass(frozen=True, kw_only=True)
class Seam(Paint):
    """布の縁に平行な線."""

    edge: str                               # 沿わせる縁(top / hem / front / rear / sides。front は最初の線、rear は最後の線、sides はその両方)
    away: float                             # 縁から線の中央までの距離(設定画の画素)
    width: float | Table                    # 線の太さ(設定画の画素)。縁に沿って変えるなら、(縁の位置 0〜1, 太さ) の表
    span: tuple[float, float] = (0.0, 1.0)  # 縁のどこからどこまで引くか(縁の長さに対する割合。縦の縁は上から、横の縁は正面から)

    def cover(self, patch: Patch, others: Mapping[str, list[Surface]]) -> np.ndarray:
        table = [(0.0, self.width)] if isinstance(self.width, (int, float)) else self.width
        out = np.zeros(patch.points.shape[:2])
        for run in _edges(patch.net, self.edge):
            run = run * patch.view.head
            length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(run, axis=0), axis=1))])
            at = np.arange(self.span[0] * length[-1], self.span[1] * length[-1] + _EDGE_STEP, _EDGE_STEP)
            line = np.stack([np.interp(at, length, run[:, axis]) for axis in range(3)], axis=1)
            half = np.interp(at / length[-1], *np.array(table, dtype=float).T) / 2
            far, nearest = cKDTree(line).query(patch.points * patch.view.head, distance_upper_bound=self.away + half.max() + 1.0)
            found = np.isfinite(far)
            if not (patch.net.closed and self.edge in ("top", "hem") and self.span == (0.0, 1.0)):
                found &= (nearest > 0) & (nearest < len(line) - 1)  # 端より先には回り込ませない(縁の端を中心にした弧になる)
            near = half[nearest[found]]
            # 太さ 0 の所では、ぼかしの分も含めて引かない
            out[found] = np.maximum(out[found], np.clip(0.5 + (near - np.abs(far[found] - self.away)) * patch.fine, 0.0, 1.0) * np.clip(near * patch.fine, 0.0, 1.0))
        return out


@dataclass(frozen=True, kw_only=True)
class Fade(Paint):
    """高さで色を移り変わらせる."""

    start: float  # 変わり始める高さと、変わり終える高さ(設定画の画素)
    stop: float

    def cover(self, patch: Patch, others: Mapping[str, list[Surface]]) -> np.ndarray:
        height = patch.view.front.chin - patch.points[..., 2] * patch.view.head
        return smooth((height - self.start) / (self.stop - self.start))


@dataclass(frozen=True, kw_only=True)
class Cast(Paint):
    """上に重なる布が落とす影。どの向きから見てもそろうよう、光は「上と、その面の外側」から来るとみなす."""

    by: Sequence[str]    # 影を落とす布の名前
    reach: float = 30.0  # これより離れた布の影は落とさない(設定画の画素)

    def cover(self, patch: Patch, others: Mapping[str, list[Surface]]) -> np.ndarray:
        tall, wide = patch.points.shape[:2]
        rows, cols = (max(2, int(round(n / patch.fine / _CAST_STEP))) for n in (tall, wide))
        spots = np.stack(np.meshgrid(np.linspace(0, tall - 1, rows), np.linspace(0, wide - 1, cols), indexing="ij"))
        pick = lambda data: np.stack([map_coordinates(data[..., axis], spots, order=1) for axis in range(3)], axis=-1).reshape(-1, 3)
        points, normals = pick(patch.points), unit(pick(patch.normals))
        outward = unit(normals * [1.0, 1.0, 0.0] + unit(points * [1.0, 1.0, 0.0]) * 0.2)
        ray = unit(outward + [0.0, 0.0, _CAST_RISE])
        dark = np.zeros(len(points), dtype=bool)
        for name in self.by:
            for surface in others[name]:
                dark |= blocked(points, ray, surface, self.reach / patch.view.head)
        soft = gaussian_filter(dark.reshape(rows, cols).astype(float), _CAST_SMOOTH)
        back = np.stack(np.meshgrid(np.linspace(0, rows - 1, tall), np.linspace(0, cols - 1, wide), indexing="ij"))
        sharp = 0.5 / patch.fine / _CAST_STEP  # ならした値の、境での傾きに合わせた幅
        return np.clip((map_coordinates(soft, back, order=1) - 0.5) / max(sharp, 0.05) + 0.5, 0.0, 1.0)


def _edges(net: Net, edge: str) -> list[np.ndarray]:
    """布の縁の線."""
    found = {"top": [net.grid[0]], "hem": [net.grid[-1]], "front": [net.grid[:, 0]], "rear": [net.grid[:, -1]], "sides": [net.grid[:, 0], net.grid[:, -1]]}
    if edge not in found:
        raise ValueError(f"縁の名前 {edge} が分からない({' / '.join(found)} のどれか)")
    return found[edge]


def _covered(points: np.ndarray, loop: np.ndarray, blur: float) -> np.ndarray:
    """点が多角形の中にある割合。境から blur の幅でぼかす."""
    flat, out = points.reshape(-1, 2), np.zeros(points.shape[0] * points.shape[1])
    near = np.nonzero(((flat > loop.min(axis=0) - blur) & (flat < loop.max(axis=0) + blur)).all(axis=1))[0]
    start, step = loop, np.roll(loop, -1, axis=0) - loop
    size = np.maximum((step ** 2).sum(axis=1), 1.0e-12)
    for first in range(0, len(near), _CHUNK):
        ids = near[first: first + _CHUNK]
        p = flat[ids]
        away = p[:, None] - start
        share = np.clip((away * step).sum(axis=2) / size, 0.0, 1.0)
        far = np.sqrt(((away - share[..., None] * step) ** 2).sum(axis=2).min(axis=1))
        out[ids] = np.clip(0.5 + np.where(inside_polygon(p, loop), far, -far) / blur, 0.0, 1.0)
    return out.reshape(points.shape[:2])


# ----------------------------------------------------------------------
# 区画を1枚に並べる
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Place:
    """絵の中の区画の位置."""

    left: int
    top: int
    wide: int
    tall: int
    size: int

    @property
    def spot(self) -> tuple[slice, slice]:
        """絵の (行, 列) の範囲。まわりの余白も含む."""
        return slice(self.top, self.top + self.tall + 2 * _PAD), slice(self.left, self.left + self.wide + 2 * _PAD)

    def uv(self, inside: np.ndarray) -> np.ndarray:
        """区画の中の位置(横 0〜1、縦は下が 0)→ 絵の上の位置."""
        x = self.left + _PAD + np.clip(inside[:, 0], 0.0, 1.0) * self.wide
        y = self.top + _PAD + (1.0 - np.clip(inside[:, 1], 0.0, 1.0)) * self.tall
        return np.stack([x / self.size, 1.0 - y / self.size], axis=1)


@dataclass(frozen=True)
class Atlas:
    """体と服の部品が共有する絵と、その中の置き場所."""

    lit: np.ndarray             # (縦, 横, 4) 光の当たる色。透明度は、光が当たっていても影にする所(0 が影)
    shade: np.ndarray           # (縦, 横, 3) 影の色
    cloths: dict[str, Place]    # 布と、模様のある裏地ごとの区画
    swatches: dict[str, Place]  # 模様の無い部品が共有する、材質ごとの1色の区画。布と同じ名前の材質があるので、布とは分けて持つ

    def uv(self, part: Part) -> np.ndarray:
        """部品の頂点の、絵の上の位置."""
        if part.name in self.cloths:
            return self.cloths[part.name].uv(part.uvs)
        return self.swatches[part.material].uv(np.full((len(part.verts), 2), 0.5))

    def save(self, lit: Path, shade: Path) -> None:
        for path, picture in ((lit, self.lit), (shade, self.shade)):
            Image.fromarray((np.clip(picture, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)).save(path)


def _lengths(net: Net, head: float) -> tuple[float, float]:
    """布の (横の長さ, 縦の長さ) の画素。横は一番長い所."""
    grid = net.grid * head
    across = np.linalg.norm(np.diff(grid, axis=1), axis=2).sum(axis=1).max()
    down = np.linalg.norm(np.diff(grid, axis=0), axis=2).sum(axis=0).mean()
    return float(across), float(down)


def _shelves(sizes: Sequence[tuple[int, int]], size: int) -> list[tuple[int, int]] | None:
    """(横, 縦) の区画を、背の高い順に左から棚に並べる。それぞれの (左, 上)。入り切らなければ None."""
    spots, x, y, row = [(0, 0)] * len(sizes), 0, 0, 0
    for i in sorted(range(len(sizes)), key=lambda i: -sizes[i][1]):
        wide, tall = (n + 2 * _PAD for n in sizes[i])
        if x + wide > size:
            x, y, row = 0, y + row, 0
        if wide > size or y + tall > size:
            return None
        spots[i] = (x, y)
        x, row = x + wide, max(row, tall)
    return spots


def _arrange(lengths: Mapping[str, tuple[float, float]], swatches: Sequence[str], size: int) -> tuple[dict[str, Place], dict[str, Place]]:
    """区画を、入る限り細かくして並べる。({布: 置いた所}, {材質: 置いた所})。lengths は布の (横, 縦) の長さ."""
    low, high, best = 0.2, 40.0, None
    for _ in range(24):
        fine = (low + high) / 2  # 設定画の1画素が、絵の何画素か
        sizes = [(max(2, round(w * fine)), max(2, round(h * fine))) for w, h in lengths.values()] + [(_SWATCH, _SWATCH)] * len(swatches)
        spots = _shelves(sizes, size)
        if spots is None:
            high = fine
        else:
            low, best = fine, [Place(*spot, *extent, size) for spot, extent in zip(spots, sizes)]
    if best is None:
        raise ValueError(f"{size} 画素の絵に、服の区画が入らない")
    return dict(zip(lengths, best)), dict(zip(swatches, best[len(lengths):]))


def _patch(sheet: Sheet, net: Net, view: ThreeView, place: Place, back: bool, color: np.ndarray) -> Patch:
    """区画の画素ごとに、布の上の位置と向きを求める。まわりの余白には、縁の値を延ばす."""
    rows, cols = net.grid.shape[:2]
    down = np.clip((np.arange(-_PAD, place.tall + _PAD) + 0.5) / place.tall, 0.0, 1.0) * (rows - 1)
    across = np.interp(np.clip((np.arange(-_PAD, place.wide + _PAD) + 0.5) / place.wide, 0.0, 1.0), net.across, np.arange(cols))
    spots = np.stack(np.meshgrid(down, across, indexing="ij"))
    pick = lambda grid: np.stack([map_coordinates(grid[..., axis], spots, order=1) for axis in range(3)], axis=-1)
    normals = unit(pick(seamless_normals(net.points, net.faces).reshape(net.grid.shape))) * (-1.0 if back else 1.0)
    fine = place.tall / _lengths(net, view.head)[1]
    return Patch(sheet.sides, pick(net.grid), normals, net, view, fine, np.broadcast_to(color, (*spots.shape[1:], 3)).copy())


def paint_outfit(sheets: Sequence[Sheet], nets: Mapping[str, Net], view: ThreeView, paints: Sequence[Paint], materials: Mapping[str, Mapping[str, str]],
                 solids: Sequence[str], size: int) -> Atlas:
    """布の絵を描く。materials は {材質: {"color": 光の当たる色, "shade": 影の色}}。模様の無い裏地と、solids の材質は、1色の区画を共有する."""
    fronts = {sheet.name: sheet for sheet in sheets}
    linings = {sheet.lining_name: sheet for sheet in sheets if sheet.lining}
    used = {name for paint in paints for name in paint.on}
    unknown = used - set(fronts) - set(linings)
    if unknown:
        raise ValueError(f"塗る布が無い: {sorted(unknown)}")
    lengths = {name: _lengths(nets[name], view.head) for name in fronts}
    lengths |= {name: tuple(n * _LINING_SCALE for n in lengths[linings[name].name]) for name in sorted(used & set(linings))}
    plain = sorted({*solids, *(sheet.lining for name, sheet in linings.items() if name not in used)})
    atlas = Atlas(np.zeros((size, size, 4)), np.zeros((size, size, 3)), *_arrange(lengths, plain, size))
    others = {name: surfaces(sheet, nets[name]) for name, sheet in fronts.items()}

    def stamp(place: Place, material: str, color: np.ndarray, light: np.ndarray | float) -> None:
        base, dark = (rgb(materials[material][key]) for key in ("color", "shade"))
        atlas.lit[place.spot][..., :3], atlas.lit[place.spot][..., 3] = color, light
        atlas.shade[place.spot] = _display(_linear(color) * _linear(dark) / _linear(base))  # 模様の色も、地の色と同じ割合で暗くする

    for name, place in atlas.cloths.items():
        back = name in linings
        sheet = linings[name] if back else fronts[name]
        material = sheet.lining if back else sheet.material
        patch = _patch(sheet, nets[sheet.name], view, place, back, rgb(materials[material]["color"]))
        for paint in paints:
            if name in paint.on:
                cover = paint.cover(patch, others) * paint.amount
                if paint.color is None:
                    patch.lit = np.minimum(patch.lit, 1.0 - cover)
                else:
                    color = paint.color if paint.color.startswith("#") else materials[paint.color]["color"]
                    patch.color += (rgb(color) - patch.color) * cover[..., None]
        stamp(place, material, patch.color, patch.lit)
    for material, place in atlas.swatches.items():
        stamp(place, material, rgb(materials[material]["color"]), 1.0)
    return atlas
