"""HoutiDungeon のキャラの共通部分: 体の比率(Figure)・ポーズ(Pose)・体の座標変換(Body)・待機の動作・揺れもののばね・シートの組み立て.

MagicDungeon の md_body.py を出発点に、次を変えた:
    - 体の比率を Figure にした。2.5頭身のちび・3頭身・大柄なタンクを、同じ部品(hd_parts・hd_gear)で作るため
      (md_body は人間大の1体型で、ちびの頭はプレイヤーの定義の中に書いていた)
    - 頭とその付き物(耳・角・帽子・髪の房)を、横向きでカメラのほうへ振る(rig3d の TurnedFacing)。全キャラにかける
    - 今は待機だけを作る。歩き・攻撃などは md_body の walk / strike / cast / hit / death を移して足す
座標はローカル(x: 右手側 / y: 前 / z: 上、単位は画素)。寸法は Figure.scale 倍して描く。
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from sprite_api import (
    ANCHOR,
    CanvasSpec,
    OUTLINE,
    Drawable,
    Facing,
    Sheet,
    Timing,
    TurnedFacing,
    Vec3,
    add,
    camera_turn_deg,
    css_to_rgba,
    direction_sheet,
    normalize,
    spring_track_vec,
)

ANIMATIONS: dict[str, dict] = json.loads((Path(__file__).resolve().parent / "hd_animations.json").read_text(encoding="utf-8"))

# ---- キャンバス ----
# 4人の待機の全コマが収まる範囲(足元から x -19〜+19・y -61〜+9 の画素。2026-12-19 に測った)に、
# 上下左右 3px の余白を足した大きさ。全員を同じ大きさ・同じ足元にして、Unity で同じ切り方・同じ pivot にする。
# 動作を足して絵がはみ出したら(build.py の「端で切れている」検査で分かる)ここを広げ、Unity でスライスし直す
FRAME_W, FRAME_H = 44, 76
FOOT = (22, 64)  # コマの中の足元の画素(sprites.json の pivot)
CANVAS = CanvasSpec(FRAME_W, FRAME_H, (FOOT[0] - round(ANCHOR[0]), FOOT[1] - round(ANCHOR[1])), fill_to_canvas=True)


@dataclass(frozen=True)
class Figure:
    """体の比率。ちびの既定は MagicDungeon のプレイヤー(2.5頭身・身長 約45px)."""

    head_z: float = 32.0  # 頭の中心の高さ
    head_r: float = 11.5  # 頭の半径(大きいほど幼く見える)
    shoulder_x: float = 6.0  # 腕の付け根(右肩。左は符号を反転)
    shoulder_z: float = 20.5  # 大きな頭の下から腕を出す(頭の球の中から出すと、手前の腕が顔の上に描かれる)
    hip_x: float = 3.0
    hip_z: float = 10.0
    scale: float = 1.0  # 体全体の大きさ(タンクは大きく)
    head_turn: float = 40.0  # 真横を向いたとき、頭をカメラのほうへ振る角度


CHIBI = Figure()
# 3頭身: 頭を小さくして体を伸ばす(呪いの甲冑を、ちびより大人びた見え方にするため)
TALL = Figure(head_z=36.0, head_r=10.0, shoulder_x=6.5, shoulder_z=25.0, hip_x=3.2, hip_z=12.5, head_turn=35.0)

ITEM_R_REST: Vec3 = normalize((0.3, 0.6, -0.74))
ITEM_L_REST: Vec3 = normalize((-0.3, 0.6, 0.74))


@dataclass(frozen=True)
class Pose:
    """ある瞬間の姿勢。手・足首の位置と持ち物の向きはローカル座標(前傾をかける前)."""

    root: Vec3 = (0.0, 0.0, 0.0)  # 体全体のずれ(浮く・横に揺れる)
    bob: float = 0.0  # 上半身の上下(負で沈む)
    hip_drop: float = 0.0  # 腰の沈み(膝を曲げる)
    lean: float = 0.0  # 前傾の角度(度)。負でのけぞる
    hand_r: Vec3 = (7.5, 3.0, 14.0)
    hand_l: Vec3 = (-7.5, 3.0, 14.0)
    elbow_r: Vec3 | None = None  # None なら肩と手の中点(まっすぐな腕)
    elbow_l: Vec3 | None = None
    item_r: Vec3 = ITEM_R_REST  # 右手の持ち物の向き(剣先・杖の先)
    item_l: Vec3 = ITEM_L_REST  # 左手の持ち物の向き(盾の表・弓の上端・ランタンは使わない)
    ankle_r: Vec3 = (3.0, 0.3, 3.0)
    ankle_l: Vec3 = (-3.0, 0.3, 3.0)
    trail: Vec3 = (0.0, 0.0, 0.0)  # 布・髪を意図してなびかせる向きと量
    lag: Vec3 = (0.0, 0.0, 0.0)  # 揺れものの遅れ(ばねで計算して入れる。手で書かない)
    head_off: Vec3 = (0.0, 0.0, 0.0)  # 頭だけのずれ(首をかしげる・兜が浮く)
    eyes: str = "open"  # open / closed
    stretch: float = 1.0  # 体の伸び縮み(1 より小さいとつぶれる)
    phase: float = 0.0  # 待機のループの進み具合(0〜1)。自分で動く部品(周りを回る狐火・揺れるランタン・尾)が使う
    glow: float = 1.0  # 光る部品の明るさ(0〜1。脈打ち・目の明滅)
    ear_flick: float = 0.0  # 右耳を倒す量(0〜1)。仕草なので、部品は時刻ではなくこの値を見る
    item_open: float = 0.0  # 持ち物の開き(0〜1。大鋏の刃・魔剣の鍔の目玉のまぶた)。仕草の値


def elbow(fig: Figure, pose: Pose, right: bool) -> Vec3:
    """肘の位置。指定が無ければ肩と手の中点(まっすぐな腕)."""
    chosen = pose.elbow_r if right else pose.elbow_l
    if chosen is not None:
        return chosen
    hand = pose.hand_r if right else pose.hand_l
    return tuple((a + b) / 2 for a, b in zip(shoulder(fig, right), hand))  # type: ignore[return-value]


def shoulder(fig: Figure, right: bool) -> Vec3:
    return (fig.shoulder_x if right else -fig.shoulder_x, 0.5, fig.shoulder_z)


class Body:
    """ポーズを当てはめた体。上半身の点に前傾と上下の動きをかけ、scale 倍してワールド座標に直す.

    頭とその付き物は head() で、頭の中心を軸にカメラのほうへ振った位置にする(横向きでも顔が見える)。
    """

    def __init__(self, direction: int, pose: Pose, fig: Figure) -> None:
        self.direction = direction
        self.pose = pose
        self.fig = fig
        self.scale = fig.scale
        base = Facing(direction)
        offset = base.dir(tuple(c * fig.scale for c in pose.root))  # type: ignore[arg-type]
        self.frame = Facing(direction, offset, pose.stretch)
        self._tan = math.tan(math.radians(pose.lean))
        pivot = self.frame.world(self.head_local((0.0, 0.0, fig.head_z)))
        self.head_frame = TurnedFacing(self.frame, pivot, camera_turn_deg(self.frame, fig.head_turn))

    def r(self, radius: float) -> float:
        return radius * self.scale

    def lean_y(self, z: float) -> float:
        return (z - self.fig.hip_z) * self._tan

    def up_local(self, p: Vec3) -> Vec3:
        """上半身の点(前傾と上下の動きをかけ、scale 倍)をローカル座標で."""
        x, y, z = p
        s = self.scale
        return (x * s, (y + self.lean_y(z)) * s, (z + self.pose.bob) * s)

    def up(self, p: Vec3) -> Vec3:
        return self.frame.world(self.up_local(p))

    def head_local(self, p: Vec3) -> Vec3:
        """頭まわりの点(カメラへ振る前)。上半身の動きに、頭だけのずれ(head_off)を足す."""
        return self.up_local(add(p, self.pose.head_off))

    def head(self, p: Vec3, lag: float = 0.0) -> Vec3:
        """頭の付き物の点(ワールド)。lag を渡すと、揺れもののずれ(trail × lag)を足す(髪の先・耳の先・羽根飾り)."""
        local = add(self.head_local(p), self.trail(lag), self.scale) if lag else self.head_local(p)
        return self.head_frame.turn_point(self.frame.world(local))

    def head_center_local(self) -> Vec3:
        return self.head_local((0.0, 0.0, self.fig.head_z))

    def low(self, p: Vec3) -> Vec3:
        """下半身の点(前傾をかけない)."""
        s = self.scale
        return self.frame.world((p[0] * s, p[1] * s, p[2] * s))

    def lagged(self, p: Vec3, amount: float) -> Vec3:
        """上半身の点に揺れもののずれを足したもの(マントの裾・尾の先)."""
        return self.frame.world(add(self.up_local(p), self.trail(amount), self.scale))

    def trail(self, amount: float) -> Vec3:
        """揺れもの(先へ行くほど amount を大きく渡す)のずれ。意図したなびき(trail)と、ばねの遅れ(lag)の和."""
        tx, ty, tz = self.pose.trail
        lx, ly, lz = self.pose.lag
        return ((tx + lx) * amount, (ty + ly) * amount, (tz + lz) * amount)

    def rings(self, rings: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
        """筒の輪(高さ・左右・前後の半径)に上下の動きと scale をかける."""
        s = self.scale
        return [((z + self.pose.bob) * s, rx * s, ry * s) for z, rx, ry in rings]

    def grounded_rings(self, rings: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
        """裾が床に着いたまま、上ほど上半身と一緒に沈む筒の輪(ローブ・袴)。全部を沈めると裾が床の下へ抜ける."""
        top, hem = rings[0][0], rings[-1][0]
        bob, s = self.pose.bob, self.scale
        return [((z + bob * (z - hem) / (top - hem)) * s, rx * s, ry * s) for z, rx, ry in rings]

    def cloth_sway(self, top_z: float, bottom_z: float, gain: float = 1.0) -> Callable[[float], tuple[float, float]]:
        """布の揺れ(高さ → ローカルの x, y)。上端は体に固定し、裾ほど大きくなびく。高さは scale 済みの値で受ける."""
        s = self.scale

        def sway(z: float) -> tuple[float, float]:
            k = max(0.0, min(1.0, (top_z * s - z) / ((top_z - bottom_z) * s)))
            tx, ty, _ = self.trail(gain)
            return (tx * k * s, (self.lean_y(z / s) + ty * k) * s)

        return sway

    def head_sway(self, top_z: float, bottom_z: float, gain: float, center: tuple[float, float] = (0.0, 0.0)) -> Callable[[float], tuple[float, float]]:
        """頭から垂れる髪・布の筒の揺れ(高さ → ローカルの x, y)。頭のずれ・前傾に付いていき、下端ほど揺れもののずれを足す.

        center は筒の中心の前後左右のずれ(頭の中心から。後ろ髪は少し後ろ)。高さは scale 済みの値で受ける。
        """
        s = self.scale
        hx, hy, _ = self.pose.head_off

        def sway(z: float) -> tuple[float, float]:
            k = max(0.0, min(1.0, (top_z * s - z) / ((top_z - bottom_z) * s)))
            tx, ty, _ = self.trail(gain)
            return ((center[0] + hx + tx * k) * s, (center[1] + hy + self.lean_y(z / s) + ty * k) * s)

        return sway

    def head_rings(self, rings: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
        """頭に付く筒(後ろ髪・ベール・帽子)の輪。上下の動きと頭のずれの高さをかける."""
        s, dz = self.scale, self.pose.bob + self.pose.head_off[2]
        return [((z + dz) * s, rx * s, ry * s) for z, rx, ry in rings]


# ---- 待機の動作と揺れもの ----

# (ループの進み具合 0〜1, ポーズ) → ポーズ。キャラの癖。
# 受け取ったポーズへの差分として書き、値を丸ごと置き換えない。キャラがいつも持つ姿勢(兜が浮く高さ・なびく向き)は rest に置く
# (置き換えると rest を直しても待機に効かず、歩き・攻撃に癖をかけたときにその動作の手や向きを消してしまう)
Quirk = Callable[[float, Pose], Pose]
NO_QUIRK: Quirk = lambda _t, p: p  # noqa: E731
BLINK_AT = 0.875  # 待機のループの、目を閉じる位置


def nudge(direction: Vec3, delta: Vec3) -> Vec3:
    """向き(長さ1)を delta だけずらして長さ1に戻す(癖で剣先・杖の先を揺らす)."""
    return normalize(add(direction, delta))


@dataclass(frozen=True)
class IdleStyle:
    """待機の呼吸の深さと、キャラの癖."""

    sink: float = 1.0  # 呼吸で沈む画素
    squash: float = 0.04  # 呼吸でつぶれる割合
    quirk: Quirk = NO_QUIRK
    blink: bool = True


@dataclass(frozen=True)
class Follow:
    """揺れもの(髪・尾・マント・羽根飾り)がばねで体を追う硬さ。値は MagicDungeon のプレイヤー."""

    stiffness: float = 0.3
    damping: float = 0.22
    gain: float = 1.6
    max_len: float = 3.0  # 遅れの長さの上限(画素)


@dataclass(frozen=True)
class Character:
    """キャラ1体: 名前・パレット・体の比率・待機の基本姿勢・部品の組み立て・待機の癖."""

    key: str  # シートの名前に使う(英数字と _)
    palette: dict[str, str]
    fig: Figure
    rest: Pose
    build: Callable[[Body], list[Drawable]]
    idle: IdleStyle = IdleStyle()
    follow: Follow = Follow()


def idle_pose(c: Character, t: float, frame: int, frames: int) -> Pose:
    """呼吸: 沈むときにつぶれ、戻るときに伸びる。最後の近くで1コマまばたき."""
    rest, style = c.rest, c.idle
    dip = (1.0 - math.cos(2 * math.pi * t)) / 2.0  # 0 → 1 → 0
    blink = style.blink and frame == round(frames * BLINK_AT) and rest.eyes == "open"
    pose = replace(
        rest,
        bob=rest.bob - style.sink * dip,
        stretch=rest.stretch * (1.0 - style.squash * dip),
        eyes="closed" if blink else rest.eyes,
        phase=t,
    )
    return style.quirk(t, pose)


def head_anchor(c: Character, p: Pose) -> Vec3:
    """揺れものが追う体の点(頭の中心。ローカル)。頭が動くと、髪・耳・マントが遅れてついてくる."""
    fig = c.fig
    tan = math.tan(math.radians(p.lean))
    x, y, z = add(p.root, p.head_off)
    return (x, y + (fig.head_z - fig.hip_z) * tan, z + p.bob + fig.head_z * (p.stretch - 1.0))


def with_lag(c: Character, poses: list[Pose], loop: bool) -> list[Pose]:
    """全コマを通して、ばねで遅れて追う量を入れる(1コマずつでは遅れが作れない)."""
    f = c.follow
    targets = [head_anchor(c, p) for p in poses]
    follow = spring_track_vec(targets, f.stiffness, f.damping, loop)
    out = []
    for pose, fol, tgt in zip(poses, follow, targets):
        lag = tuple((a - b) * f.gain for a, b in zip(fol, tgt))
        length = math.sqrt(sum(v * v for v in lag))
        k = f.max_len / length if length > f.max_len else 1.0
        out.append(replace(pose, lag=(lag[0] * k, lag[1] * k, lag[2] * k)))
    return out


SHEET_ROOT = "Characters"  # キャラのシートの置き場所(Characters/<key>/<動作>)。Unity 側はこの名前で引く


def idle_sheet_name(c: Character) -> str:
    return f"{SHEET_ROOT}/{c.key}/idle"


def idle_sheet(c: Character) -> Sheet:
    spec = ANIMATIONS["idle"]
    timing = Timing(spec)
    n = timing.frames()
    poses = with_lag(c, [idle_pose(c, i / n, i, n) for i in range(n)], timing.loop)
    return direction_sheet(
        name=idle_sheet_name(c),
        spec=CANVAS,
        frame_count=n,
        parts=lambda direction, index: c.build(Body(direction, poses[index], c.fig)),
        palette=c.palette,
        fps=int(spec["fps"]),
        loop=timing.loop,
        group=c.key,
        outline=css_to_rgba(c.palette[OUTLINE])[:3],
    )
