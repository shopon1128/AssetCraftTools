"""動きの時間の扱い。ポーズは「動作の進み具合 t(0〜1)」の関数として書く.

出典: GRADIENT の Tools/Sprites/motion.py(2026-11-25 移植。名前を snake_case に直した以外は元のまま)。
コマ数を変えても同じ関数から絵が作り直されるので、ゲームの数値を調整したら
スクリプトを実行し直すだけで絵が追従する。

注意: blend_keys は割合 1 でも「終わりのキーと同じ絵」にはならない(混ぜ直すので浮動小数の誤差が残る)。
別の絵へ切り替わるつなぎのコマは、終わりのキーポーズをそのまま使う(GRADIENT の LESSONS)。
"""

from __future__ import annotations

import math
from dataclasses import fields
from typing import Callable, TypeVar

from sprite.raster import hash01
from sprite.rig3d import Vec3, normalize

# 瞬きは待機ループの終わり近くの1コマだけ目を閉じる
BLINK_AT = 0.875
WHOLE_PHASE = "all"  # 区切りの無い動作の、全体を表す区切りの名前


class Timing:
    """1つの動作のコマ数と区切り(animations.json の1項目)。

    区切り(phases)は「発生・持続・硬直」のように、ゲームの数値と1対1に対応する。
    区切りの無い動作は、全体を1つの区切り "all" として扱う。
    """

    def __init__(self, spec: dict[str, object]) -> None:
        phases = spec.get("phases")
        self._has_phases = isinstance(phases, dict)
        if isinstance(phases, dict):
            self._phases = [(str(k), int(v)) for k, v in phases.items()]
        else:
            self._phases = [(WHOLE_PHASE, int(spec["frames"]))]  # type: ignore[arg-type]
        self._loop = bool(spec.get("loop", False))

    def frames(self) -> int:
        return sum(n for _, n in self._phases)

    @property
    def loop(self) -> bool:
        return self._loop

    def phases(self) -> list[tuple[str, int]]:
        """区切りの (名前, コマ数) の並び。区切りを書いていない動作は空(全体の区切り "all" は返さない)."""
        return list(self._phases) if self._has_phases else []

    def progress(self, frame: int) -> float:
        """全体の進み具合。ループは 0〜1 未満、ループしない動作は最後のコマで 1。"""
        if self._loop:
            return frame / self.frames()
        return (frame + 1) / self.frames()

    def phase(self, frame: int) -> tuple[str, float]:
        """区切りの名前と、その区切りの中の進み具合(区切りの最後のコマで 1)。"""
        start = 0
        for name, count in self._phases:
            if frame < start + count:
                return name, (frame - start + 1) / count
            start += count
        name, _ = self._phases[-1]
        return name, 1.0


def wave(t: float, phase: float = 0.0) -> float:
    """ループ1周で1往復する波(-1〜1)。"""
    return math.sin(2 * math.pi * t + phase)


def breath(t: float) -> int:
    """呼吸で上半身が沈む量(0 か 1 ピクセル)。半周ずつ沈む。"""
    return 1 if wave(t, -math.pi / 2) > 0 else 0


def is_blink(frame: int, frames: int) -> bool:
    return frame == round(frames * BLINK_AT)


def smooth(t: float) -> float:
    """動き出しと止まり際をゆっくりにする(0〜1 → 0〜1)。"""
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


# ---- 誇張のためのイージング(MagicDungeon で追加) ----
# smooth だけでつなぐと、どの動きも同じ速さの変化になり機械的に見える。
# 溜め(いったん逆へ引く)・行き過ぎ(目標を越えて戻る)・急な立ち上がりを、進み具合の曲線で付ける
BACK_OVERSHOOT = 1.70158  # 行き過ぎの量の慣用値(約 10% 越えて戻る)


def ease_in(t: float, power: float = 2.0) -> float:
    """ゆっくり動き出して加速する(落下・振り下ろしの前半)."""
    t = max(0.0, min(1.0, t))
    return t**power


def ease_out(t: float, power: float = 2.0) -> float:
    """素早く動き出して止まり際でゆるむ(打撃・跳ね返り)."""
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** power


def ease_out_back(t: float, overshoot: float = BACK_OVERSHOOT) -> float:
    """目標を行き過ぎてから戻る(0〜1 → 0〜1、途中で 1 を越える)."""
    t = max(0.0, min(1.0, t)) - 1.0
    return 1.0 + (overshoot + 1.0) * t**3 + overshoot * t**2


def anticipate(t: float, pull: float = 0.25) -> float:
    """いったん逆へ引いて(最小 -pull)から一気に目標へ向かう(0〜1 → -pull〜1)."""
    t = max(0.0, min(1.0, t))
    return t * t * ((1.0 + pull * 4.0) * t - pull * 4.0)


SPRING_LOOP_WARMUP = 4  # ループの動作で、ばねが落ち着くまで回す周回の数


def spring_track(
    targets: list[float],
    stiffness: float,
    damping: float,
    loop: bool,
) -> list[float]:
    """目標の値の並び(1コマずつ)を、ばねで遅れて追った値の並びにする(髪・マント・尾の揺れ).

    stiffness(0〜1)は目標へ引く強さ、damping(0〜1)は1コマごとに速さを減らす割合。
    小さい stiffness ほど遅れ、小さい damping ほど行き過ぎて揺れ返す。
    ループの動作は数周回して落ち着いた最後の1周を返す(1コマ目と最後のコマがつながる)。
    ループしない動作は、最初の目標で止まっている状態から始める。
    """
    if not targets:
        return []
    x, v = targets[0], 0.0
    rounds = SPRING_LOOP_WARMUP if loop else 1
    out: list[float] = []
    for _ in range(rounds):
        out = []
        for target in targets:
            v = (v + (target - x) * stiffness) * (1.0 - damping)
            x += v
            out.append(x)
    return out


def spring_track_vec(targets: list[Vec3], stiffness: float, damping: float, loop: bool) -> list[Vec3]:
    """spring_track を座標の成分ごとにかける."""
    axes = [spring_track([p[i] for p in targets], stiffness, damping, loop) for i in range(3)]
    return [(axes[0][k], axes[1][k], axes[2][k]) for k in range(len(targets))]


def noise(a: int, b: int = 0, seed: int = 0) -> float:
    """整数の組から決まる -1〜1 の値(乱数を使わないので、何度書き出しても同じ絵になる)。骨のカタカタなど."""
    return hash01(a, b, seed) * 2.0 - 1.0


def lerp_vec(a: Vec3, b: Vec3, t: float) -> Vec3:
    return (
        lerp(a[0], b[0], t),
        lerp(a[1], b[1], t),
        lerp(a[2], b[2], t),
    )


P = TypeVar("P")


def mix_fields(
    a: P,
    b: P,
    t: float,
    resolve: Callable[[P, str], object] | None = None,
    unit: frozenset[str] = frozenset(),
) -> P:
    """2つのポーズ(dataclass)の中間を作る。

    数値と座標は線形に混ぜる。文字列(目の状態など)は半分を過ぎたら後ろのポーズに切り替える。
    None は「指定なし」。両方 None なら None のまま、片方だけなら resolve で既定の値に直して混ぜる。
    unit の項目は向き(長さ1)なので、混ぜた後に長さを1に戻す。
    """
    values: dict[str, object] = {}
    for f in fields(a):  # type: ignore[arg-type]
        va, vb = getattr(a, f.name), getattr(b, f.name)
        if va is None and vb is None:
            values[f.name] = None
            continue
        if va is None and resolve is not None:
            va = resolve(a, f.name)
        if vb is None and resolve is not None:
            vb = resolve(b, f.name)
        if isinstance(va, str):
            values[f.name] = vb if t >= 0.5 else va
        elif isinstance(va, tuple):
            mixed = tuple(lerp(x, y, t) for x, y in zip(va, vb))
            values[f.name] = normalize(mixed) if f.name in unit else mixed  # type: ignore[arg-type]
        else:
            values[f.name] = lerp(va, vb, t)
    return type(a)(**values)


def blend_keys(
    keys: list[tuple[float, P]], t: float, mix: Callable[[P, P, float], P]
) -> P:
    """キーポーズ(進み具合, ポーズ)の間をなめらかにつなぐ。"""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, p0), (t1, p1) in zip(keys, keys[1:]):
        if t <= t1:
            return mix(p0, p1, smooth((t - t0) / (t1 - t0)))
    return keys[-1][1]
