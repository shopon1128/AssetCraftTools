"""部品の UV と、絵の上の位置の対応.

形を組む側(head・hair)と絵を描く側(textures)の両方がここを使う。
式を別々に持つと、片方だけ直したときに、つや・髪の線・頬の赤みが形からずれるため。
"""

from __future__ import annotations

import numpy as np

_HAIR_SCALE, _HAIR_BASE = 0.8, 0.18  # 髪の高さ(あごの下 -0.2 〜 頭頂 1.0)を絵の 0〜1 に収める
_MIDDLE = 0.5  # 左右の中央が来る u


def hair_u(angle: np.ndarray | float) -> np.ndarray | float:
    """角度(ラジアン。正面 0)→ u."""
    return angle / (2 * np.pi) + _MIDDLE


def hair_angle(u: np.ndarray) -> np.ndarray:
    return (u - _MIDDLE) * 2 * np.pi


def hair_v(z: np.ndarray | float) -> np.ndarray | float:
    return z * _HAIR_SCALE + _HAIR_BASE


def hair_z(v: np.ndarray) -> np.ndarray:
    return (v - _HAIR_BASE) / _HAIR_SCALE


def hair_uv(angle: np.ndarray, z: np.ndarray) -> np.ndarray:
    return np.stack([hair_u(angle), hair_v(z)], axis=1)


def mirror_hair_uv(uv: np.ndarray) -> np.ndarray:
    """左右を返した位置."""
    return np.stack([2 * _MIDDLE - uv[:, 0], uv[:, 1]], axis=1)


def skin_uv(verts: np.ndarray) -> np.ndarray:
    """肌は、正面からそのまま投影する."""
    return np.stack([verts[:, 0] + _MIDDLE, verts[:, 2]], axis=1)


def skin_x(u: np.ndarray) -> np.ndarray:
    return u - _MIDDLE

