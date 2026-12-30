"""設定画の1つのビューと、頭の座標のあいだの変換."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

Box = tuple[int, int, int, int]  # 設定画の画素での (左, 上, 右, 下)


@dataclass(frozen=True)
class SheetView:
    """設定画の1つのビュー(正面・側面・背面・斜め).

    center・chin・head は設定画の画素。head は「髪の上端からあご先まで」の画素数で、頭の座標の 1 にあたる。
    yaw はカメラの回り込み(度)。0 が正面、90 がキャラクターの左側面、180 が背面。
    """

    image: str
    box: Box  # 比べるときに切り抜く範囲
    center: float
    chin: float
    head: float
    yaw: float
    roll: float = 0.0  # 絵の中で頭が傾いている角度(度。正で頭頂が向かって左へ倒れる)
    zoom: float = 1.0  # なぞった点の座標が、元の画像を何倍に拡大した切り抜きの上の値か
    trace_origin: tuple[float, float] = (0.0, 0.0)
    label: Box | None = None  # 切り抜く範囲に入り込んでいる、見出しの札。比べるときに紙の色で塗る(残すと、頭の輪郭の続きとして数えてしまう)
    # 比べる高さの下端(あご先からの、頭の高さに対する比)。頭の設定画では、これより下に襟とケープの途中までしか描かれていない
    floor: float = 0.06
    guides: tuple[int, ...] = ()  # 背景に引かれた、目安の横線の高さ。輪郭を数えるときに、背景とみなす

    @property
    def sight(self) -> np.ndarray:
        """頭から見たカメラの向き。この向きに沿って動かした点は、図の上の位置が変わらない."""
        yaw = np.radians(self.yaw)
        return np.array([np.sin(yaw), -np.cos(yaw), 0.0])

    def plane(self, points: np.ndarray) -> np.ndarray:
        """なぞった点(拡大した切り抜きの画素)→ (画面の横, 高さ)."""
        p = np.asarray(points, dtype=float) / self.zoom + np.array(self.trace_origin)
        return np.stack([(p[:, 0] - self.center) / self.head, (self.chin - p[:, 1]) / self.head], axis=1)

    def traced(self, plane: np.ndarray) -> np.ndarray:
        """plane の逆. (画面の横, 高さ)→ なぞった点の画素."""
        p = np.asarray(plane, dtype=float) * [self.head, -self.head] + [self.center, self.chin]
        return (p - np.array(self.trace_origin)) * self.zoom

    def around(self, points: np.ndarray, margin: float) -> SheetView:
        """切り抜く範囲を、立体の点が収まる大きさ(まわりに margin 画素の余白)にしたビュー."""
        yaw = np.radians(self.yaw)
        spots = np.stack([self.center + (points[:, 0] * np.cos(yaw) + points[:, 1] * np.sin(yaw)) * self.head, self.chin - points[:, 2] * self.head])
        low, high = np.floor(spots.min(axis=1) - margin), np.ceil(spots.max(axis=1) + margin)
        return replace(self, box=(int(low[0]), int(low[1]), int(high[0]), int(high[1])))
