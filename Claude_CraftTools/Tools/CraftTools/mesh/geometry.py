"""小さなベクトル計算と曲線.

座標は Blender と同じ Z が上・-Y が正面・単位メートル(右手系)。
"""

from __future__ import annotations

import math

Vec2 = tuple[float, float]
Vec3 = tuple[float, float, float]

# 長さ・面積・体積を 0 とみなす値
EPS: float = 1.0e-9


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def normalize(a: Vec3) -> Vec3:
    length = math.sqrt(dot(a, a))
    if length < EPS:
        raise ValueError(f"長さ 0 のベクトル {a}")
    return (a[0] / length, a[1] / length, a[2] / length)


def bounds(verts: list[Vec3]) -> tuple[Vec3, Vec3]:
    """頂点の外接箱 (最小, 最大)."""
    if not verts:
        raise ValueError("頂点が無い")
    xs, ys, zs = zip(*verts)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def quad_bezier(p0: Vec3, p1: Vec3, p2: Vec3, steps: int) -> list[Vec3]:
    """2次ベジェ曲線を steps 区間に分けた点列(両端を含む)."""
    points = []
    for i in range(steps + 1):
        t = i / steps
        a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
        points.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1], a * p0[2] + b * p1[2] + c * p2[2]))
    return points


def face_normal_area(verts: list[Vec3], face: tuple[int, ...]) -> tuple[Vec3, float]:
    """多角形の法線(面積で重み付けした和。正規化しない)と面積."""
    nx = ny = nz = 0.0
    for i in range(len(face)):
        x0, y0, z0 = verts[face[i]]
        x1, y1, z1 = verts[face[(i + 1) % len(face)]]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return (nx, ny, nz), math.sqrt(nx * nx + ny * ny + nz * nz) * 0.5
