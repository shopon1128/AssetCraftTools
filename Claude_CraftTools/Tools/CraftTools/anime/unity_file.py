"""Unity へ渡すファイル(.craftchar)の形と、Unity の座標への直し方. 読む側は unity/Character/Editor/CraftCharacterFile.cs.

FBX にしないのは、影の割合・輪郭線を押し出す向き・揺れ物の値をそのまま運べず、書き出しのたびに見た目がずれるため。
中身(gzip で縮める前): 印 4 バイト / 版 / JSON の長さ / JSON / 数の並び。JSON は、数の並びの場所を {"at": 何個目から, "count": 何個} で指す。
Unity の JsonUtility で読むので、JSON には、名前をキーにした表と、並びの並びを書かない。
"""

from __future__ import annotations

import gzip
import json
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

SUFFIX = ".craftchar"
_MAGIC = b"CRFT"
_VERSION = 1  # 中身の形を変えたら上げる。読む側の VERSION も合わせる
_AXES = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])  # 立体の座標(左, 後ろ, 上)→ Unity(右, 上, 前)

Block = dict[str, int]


@dataclass(frozen=True)
class UnitySpace:
    """立体の座標(__init__.py)から、Unity の座標(メートル、Y が上、Z が正面、左手系)への直し方. 原点は、両足のあいだの床に置く."""

    meters: float  # 頭の高さ 1 が、何メートルか
    floor: float   # 床の高さ(立体の座標)

    def spots(self, points: np.ndarray) -> np.ndarray:
        """位置."""
        return self.ways(np.asarray(points) - [0.0, 0.0, self.floor]) * self.meters

    def ways(self, vectors: np.ndarray) -> np.ndarray:
        """向き(長さは変えない)."""
        return np.asarray(vectors) @ _AXES.T

    def quaternions(self, turns: np.ndarray) -> np.ndarray:
        """回転の行列 (…, 3, 3) → 四元数 (…, 4)。並びは Unity と同じ x, y, z, w."""
        turned = _AXES @ np.asarray(turns) @ _AXES.T
        return Rotation.from_matrix(turned.reshape(-1, 3, 3)).as_quat().reshape(*turned.shape[:-2], 4)


class Pack:
    """数の並びを、ひと続きに詰める入れ物."""

    def __init__(self) -> None:
        self._blocks: list[bytes] = []
        self._count = 0

    def floats(self, values: np.ndarray) -> Block:
        return self._put(values, "<f4")

    def ints(self, values: np.ndarray) -> Block:
        return self._put(values, "<i4")

    def nested(self, other: Pack) -> Block:
        """別の入れ物の中身を、丸ごと詰める(その中の場所は、返した場所の先頭から数える)."""
        return self.ints(np.frombuffer(b"".join(other._blocks), dtype="<i4"))

    def _put(self, values: np.ndarray, kind: str) -> Block:
        """詰めて、入れた場所を返す(JSON に書く形)."""
        flat = np.ascontiguousarray(values, dtype=kind).reshape(-1)
        spot = {"at": self._count, "count": flat.size}
        self._blocks.append(flat.tobytes())
        self._count += flat.size
        return spot

    def save(self, path: Path, record: dict) -> None:
        text = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        text += b" " * (-len(text) % 4)  # 続く数の並びを、4 バイトの区切りにそろえる
        # 時刻を入れない。入れると、中身が同じでも書き出すたびに違うファイルになり、Unity の取り込みと git の差分が起きる
        path.write_bytes(gzip.compress(_MAGIC + struct.pack("<2i", _VERSION, len(text)) + text + b"".join(self._blocks), mtime=0))
