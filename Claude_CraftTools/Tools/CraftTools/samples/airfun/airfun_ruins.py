"""AirFun の景色の部品: 遺跡の石積み(石柱・アーチ・塔・輪・壁)。airfun_scenery.py が使う.

角を落とした太い石のブロックを積んで作る。壊れた所は、ブロックを抜いたり傾けたりして表す。
"""

from __future__ import annotations

import functools
import math
import random
from collections.abc import Callable

from airfun_land import TAU, add_collision, round_stack
from model_api import MeshData, Solid, Vec3, brick, egg, mapped, melt, placed, ring_stack, skin

# ブロックの角を落とす幅と、ブロックどうしの隙間(m)。隙間は、積んだ物だと分かるように見せる溝
CHAMFER: float = 0.18
JOINT: float = 0.10
# アーチの曲がった部分の石の数(奇数。真ん中が要石)
ARCH_STONES: int = 11
# 曲がった形の当たり判定を分ける、1つ分の角度の上限
HULL_ANGLE: float = math.pi / 4.0

Move = Callable[[Vec3], Vec3]


@functools.lru_cache(maxsize=None)
def _block(width: float, depth: float, height: float, segments: int = 1) -> Solid:
    return brick((width - JOINT, depth - JOINT, height - JOINT), CHAMFER, segments)


@functools.lru_cache(maxsize=None)
def _drum_stone(radius: float, height: float) -> Solid:
    """石柱を輪切りにした1個。底の中心が原点."""
    top = height - JOINT
    return round_stack((0.0, 0.0), [(0.0, radius - CHAMFER), (CHAMFER, radius), (top - CHAMFER, radius), (top, radius - CHAMFER)], segments=16)


def _moss_pad(spread: float, seed: int) -> Solid:
    """石の上にかぶさる苔。平たい丸を重ね、縁を少し垂らす."""
    rng = random.Random(seed)
    parts = [egg((0.0, 0.0, 0.0), (spread, spread * 0.8, 0.42))]
    for _ in range(3):
        angle = rng.uniform(0.0, TAU)
        parts.append(egg((spread * 0.65 * math.cos(angle), spread * 0.5 * math.sin(angle), -0.1), (spread * 0.5, spread * 0.45, 0.5)))
    reach = spread * 1.35 + 0.3
    return skin(melt(parts, 0.3), (-reach, -reach, -1.4), (reach, reach, 1.4), max(0.3, spread * 0.2))


def _around_y(v: Vec3, angle: float, radius: float) -> Vec3:
    """まっすぐなブロック(X が円周の向き、Z が外向き)を、XZ 面に立つ輪へ沿わせる."""
    a = angle - v[0] / radius
    return ((radius + v[2]) * math.cos(a), v[1], (radius + v[2]) * math.sin(a))


def _around_z(v: Vec3, angle: float, radius: float) -> Vec3:
    """まっすぐなブロック(X が円周の向き、Y が外向き)を、水平な輪へ沿わせる."""
    a = angle - v[0] / radius
    return ((radius + v[1]) * math.cos(a), (radius + v[1]) * math.sin(a), v[2])


def _standing(center: Vec3, yaw: float) -> Move:
    """原点で組んだ物を、Z 軸まわりに yaw 回して center へ置く動かし方."""
    cos, sin = math.cos(yaw), math.sin(yaw)
    return lambda v: (center[0] + v[0] * cos - v[1] * sin, center[1] + v[0] * sin + v[1] * cos, center[2] + v[2])


class Masonry:
    """石を積む係。明るい石と暗い石を混ぜ、少しずつずらして、手で積んで古びた感じにする."""

    def __init__(self, mesh: MeshData, name: str, seed: int) -> None:
        self._mesh, self._name, self._seed = mesh, name, seed
        self._rng = random.Random(seed)
        self._count = 0

    def put(self, solid: Solid, material: str | None = None) -> None:
        self._count += 1
        tone = "SceneryStoneDark" if self._rng.random() < 0.24 else "SceneryStone"
        self._mesh.add_part(f"{self._name}{self._count}", *solid, material or tone, closed=True, smooth=True)

    def moss(self, center: Vec3, spread: float) -> None:
        self.put(placed(_moss_pad(spread, self._seed + self._count), center), "SceneryMoss")

    def column(self, base: Vec3, radius: float, drums: int, step: float, whole: bool) -> None:
        """石柱。whole なら上の飾り石が残っている。そうでなければ折れた柱(いちばん上の石が傾く)."""
        x, y, z = base
        self.put(placed(_block(radius * 2.9, radius * 2.9, 0.9), (x, y, z + 0.25)), "SceneryStoneDark")
        z += 0.7
        for i in range(drums):
            tilt = self._rng.uniform(0.10, 0.18) if not whole and i == drums - 1 else 0.0
            self.put(placed(_drum_stone(radius, step), (x + self._rng.uniform(-0.08, 0.08), y, z), self._rng.uniform(0.0, TAU), (tilt, 0.0)))
            z += step
        if whole:
            self.put(placed(_block(radius * 2.7, radius * 2.7, 0.9), (x, y, z + 0.45)))
            z += 0.9
        add_collision(self._mesh, round_stack((x, y), [(base[2] - 0.5, radius * 1.1), (z, radius * 1.1)], 8))

    def fallen_drum(self, spot: Vec3, radius: float, length: float, yaw: float) -> None:
        """倒れて転がった、石柱の一部."""
        self.put(placed(_drum_stone(radius, length), (spot[0], spot[1], spot[2] + radius * 0.75), yaw, (0.5 * math.pi, 0.0)))

    def wall(self, center: Vec3, yaw: float, heights: tuple[int, ...], size: Vec3) -> None:
        """崩れた壁。heights は左から並べた、列ごとの残っている段数。size は石1つの (幅, 厚み, 高さ)."""
        width, depth, height = size
        place = _standing(center, yaw)
        for i, courses in enumerate(heights):
            x = (i - (len(heights) - 1) * 0.5) * width
            for j in range(courses):
                shift = (x + self._rng.uniform(-0.06, 0.06), self._rng.uniform(-0.12, 0.12), height * (j + 0.5) - 0.4)
                self.put(mapped(placed(_block(width, depth, height), shift, self._rng.uniform(-0.03, 0.03)), place))
        tallest = max(heights) * height
        half = len(heights) * width * 0.5
        self._panel(place, [(-half, -0.4), (half, -0.4), (half, tallest * 0.75), (-half, tallest * 0.75)], depth)

    def arch(self, center: Vec3, yaw: float, inner: float, spring: float, wall: float, depth: float) -> None:
        """くぐれる門。inner は内側の幅の半分、spring はまっすぐな柱の高さ、wall は石の厚み、depth は奥行き."""
        courses = max(1, round(spring / 2.4))
        step = spring / courses
        ground = _standing(center, yaw)
        for side in (-1.0, 1.0):
            x = side * (inner + wall * 0.5)
            self.put(mapped(placed(_block(wall + 0.8, depth + 0.8, 0.9), (x, 0.0, 0.2)), ground), "SceneryStoneDark")
            for i in range(courses):
                self.put(mapped(placed(_block(wall, depth, step), (x, self._rng.uniform(-0.1, 0.1), step * (i + 0.5))), ground))
            self._panel(ground, [(x - wall * 0.5, -0.5), (x + wall * 0.5, -0.5), (x + wall * 0.5, spring), (x - wall * 0.5, spring)], depth)
        top = _standing((center[0], center[1], center[2] + spring), yaw)
        self._half_ring(top, math.pi, 0.0, ARCH_STONES, inner, wall, depth, missing=(), keystone=True)

    def ring(self, center: Vec3, inner: float, wall: float, depth: float, stones: int, missing: tuple[int, ...]) -> None:
        """空に浮かぶ、石の大きな輪(XZ 面に立ち、Y 方向にくぐる)。missing は抜け落ちた石の番号."""
        self._half_ring(_standing(center, 0.0), math.pi, -math.pi, stones, inner, wall, depth, missing, keystone=False)

    def _half_ring(self, place: Move, start: float, end: float, stones: int, inner: float, wall: float, depth: float,
                   missing: tuple[int, ...], keystone: bool) -> None:
        """start から end(角度)まで、輪に沿って石を並べる."""
        middle = inner + wall * 0.5
        step = (start - end) / stones
        for i in range(stones):
            if i in missing:
                continue
            # てっぺんの要石は、ひと回り大きくする
            grow = 0.45 if keystone and i == stones // 2 else 0.0
            block = _block(middle * step, depth + grow, wall + grow * 2.0, segments=2)
            wobble = self._rng.uniform(-0.12, 0.12)
            angle = start - step * (i + 0.5)
            self.put(mapped(block, lambda v, angle=angle, grow=grow, wobble=wobble: place(_around_y((v[0], v[1] + wobble, v[2] + grow), angle, middle))))
        pieces = math.ceil((start - end) / HULL_ANGLE - 1.0e-6)
        for i in range(pieces):
            a0, a1 = (start + (end - start) * k / pieces for k in (i, i + 1))
            if any(a0 >= start - step * (m + 0.5) >= a1 for m in missing):
                continue
            corners = [(r * math.cos(a), r * math.sin(a)) for a, r in ((a0, inner + 0.3), (a0, inner + wall), (a1, inner + wall), (a1, inner + 0.3))]
            self._panel(place, corners, depth)

    def tower(self, center: Vec3, radius: float, wall: float, height: float, courses: int, stones: int, broken_side: float) -> None:
        """崩れた丸い塔。broken_side(角度)の側ほど、上の段が崩れて低い。入口は手前(-Y)、窓はその反対と左右."""
        step = height / courses
        middle = radius - wall * 0.5
        place = _standing(center, 0.0)
        self.put(mapped(_drum_stone(radius + 0.7, 1.5), lambda v: place((v[0], v[1], v[2] - 0.6))), "SceneryStoneDark")
        for i in range(courses):
            band = i == courses // 2  # 途中に1段、張り出した帯を回す
            for j in range(stones):
                angle = TAU * (j + 0.5 * (i % 2)) / stones
                left = courses * (0.76 + 0.24 * math.cos(angle - broken_side + math.pi)) + self._rng.uniform(-0.5, 0.3)
                if i > left or self._is_opening(i, angle, courses, stones):
                    continue
                block = _block(middle * TAU / stones, wall + (0.5 if band else 0.0), step, segments=2)
                z = 0.8 + step * (i + 0.5)
                self.put(mapped(block, lambda v, angle=angle, z=z: place(_around_z((v[0], v[1], v[2] + z), angle, middle))),
                         "SceneryStoneDark" if band else None)
        # 上は崩れて空いているが、当たり判定は1本の太い柱にする(中へ入って出られなくなるのを防ぐ)
        add_collision(self._mesh, round_stack(center[:2], [(center[2] - 0.5, radius + 0.6), (center[2] + height * 0.86, radius)], 12))

    @staticmethod
    def _is_opening(course: int, angle: float, courses: int, stones: int) -> bool:
        """入口と窓の位置か(石1つぶんの幅を空ける)."""
        def near(target: float) -> bool:
            return abs(math.remainder(angle - target, TAU)) < 0.55 * TAU / stones

        door = course < 2 and near(-0.5 * math.pi)
        window = course in (courses // 2 + 1, courses // 2 + 2) and any(near(a) for a in (-0.5 * math.pi, 0.5 * math.pi, 0.0, math.pi))
        return door or window

    def _panel(self, place: Move, corners: list[tuple[float, float]], depth: float) -> None:
        """XZ 面の四角形に奥行きを付けた、当たり判定の板."""
        near = [place((x, -depth * 0.5, z)) for x, z in corners]
        far = [place((x, depth * 0.5, z)) for x, z in corners]
        middles = [tuple(sum(v[k] for v in ring) / len(ring) for k in range(3)) for ring in (near, far)]
        add_collision(self._mesh, ring_stack([near, far], middles[0], middles[1]))
