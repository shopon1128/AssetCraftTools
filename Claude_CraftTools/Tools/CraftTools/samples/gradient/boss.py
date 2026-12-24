"""実例: GRADIENT のボス「黒衣の聖女」(闇堕ち版)の形とポーズ(8方向の疑似3D。第一形態と第二形態).

出典: GRADIENT の Tools/Sprites/boss.py(2026-11-25 移植。名前を snake_case に直し、
import を sprite_api に向けた以外は元のまま。出力が元と画素まで一致することを確かめた)。

寸法はローカル座標(x: 右手側 / y: 前 / z: 上、単位はピクセル)。
GRADIENT の Design/Character/boss_a_idle.png(承認済みの正面)に合わせてある。
顔まわり(頭・前髪・横の房)は立体から作らず、向きごとに手で描いたドット絵(heads/*.txt)を貼る。
立体から自動で作った顔は崩れ、3回差し戻されたため(GRADIENT の LESSONS)。

各動作は「進み具合 → ポーズ」の関数で、ポーズ(Pose)から部品を組み立てる(build)。
行動ごとのコマ数は敵AI設計で決まるまでの仮の値(animations.json)。
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Callable

from sprite_api import (
    VIEW_OF_DIRECTION,
    Ball,
    Drawable,
    Facing,
    FlatSprite,
    Frustum,
    GlassPane,
    Ground,
    PixelColorFn,
    PointStamp,
    Ribbon,
    Rows,
    SurfacePatch,
    Timing,
    Vec3,
    add,
    blend_keys,
    breath,
    dither,
    guard_axis,
    is_blink,
    lerp,
    lerp_vec,
    lit,
    load_rows,
    mix_fields,
    normalize,
    project,
    smooth,
    toward,
    tube,
    wave,
)

PALETTE: dict[str, str] = {
    "K": "#0a0810",  # 輪郭
    "z": "rgba(70,34,104,0.8)",  # 足元の闇だまり
    "A": "#d9dbe6",  # 銀髪
    "a": "#9fa2b8",  # 銀髪の影
    "q": "#5d5a78",  # 黒く染まった毛先
    "Q": "#3a3650",  # 毛先の影
    "D": "#26222f",  # ドレス
    "d": "#15121c",  # ドレスの影
    "F": "#d8d4dc",  # 襟・フリル・ニーソ(くすんだ白)
    "f": "#9e98a8",  # 白の影
    "S": "#f3e6ea",  # 肌(血の気の引いた寒色寄り)
    "s": "#d6c0cc",  # 肌の影
    "N": "#101a30",  # 瞳の暗部
    "E": "#2a6aa8",  # 碧眼(光を失った深い青)
    "e": "#4f8cc8",  # 瞳の明部
    "c": "#8fe0ff",  # 第二形態の光る瞳
    "m": "#8a5a6a",  # 口
    "Y": "#b9a877",  # 光輪(くすんだ金)
    "W": "#3a3548",  # 剣身(黒鉄)
    "w": "#24202e",  # 剣身の影
    "u": "#a06ae0",  # 剣の縁の紫光
    # 瘴気は暗い闘技場に溶けないよう、黒ではなく明るめの紫で描く
    "V": "#5a2f80",  # 瘴気(濃)
    "v": "#7a48aa",  # 瘴気(中)
    "p": "#a77ad8",  # 瘴気(薄)
    "X": "#ffffff",
    "r": "#e8556b",  # ステンドグラス(赤)
    "y": "#f5dd5a",  # ステンドグラス(黄)
    "b": "#3fa2e8",  # ステンドグラス(青)
    "g": "#4cc38a",  # ステンドグラス(緑)
    # 第二形態のガラスの翼(半透明。下の色に重ねて透けて見える)。
    # 薄すぎると暗い闘技場に沈むので、透けつつも色が立つ濃さにする
    "1": "rgba(255,90,120,0.7)",  # 赤
    "2": "rgba(255,160,70,0.7)",  # 橙
    "3": "rgba(255,230,90,0.7)",  # 黄
    "4": "rgba(90,240,140,0.7)",  # 緑
    "5": "rgba(90,225,255,0.7)",  # 水色
    "6": "rgba(90,140,255,0.7)",  # 青
    "7": "rgba(185,110,255,0.7)",  # 紫
    # 縁(ガラスの縁の光)。濃いと欠片ごとの縁が重なって翼全体が白く飛ぶ
    "8": "rgba(240,250,255,0.45)",
}

# ---- 体の寸法 ----
WAIST_Z = 12.0  # 前傾の支点(腰)
HEAD_Z = 36.0
# 顔まわり(頭・前髪・横の房)は、向きごとに手で描いたドット絵を使う。
# 顔は1ピクセルの差で印象が変わり、立体から自動で作ると崩れたため(2026-10-28)
HEADS_DIR = Path(__file__).resolve().parent / "heads"
# 絵の左上の、頭の中心を写した点からの位置。
# 承認済みの正面(48×56 のキャンバス)の頭が、64×64 のキャンバスで同じ位置に来るように決めた
HEAD_GRID_ORIGIN = (-14, -13)
BACK_VIEWS = {"back", "back3q"}  # 後ろ髪を頭の絵に毛先まで描いてある向き
FRONT_VIEWS = {"front", "front3q"}  # 背中が見る人の反対側にある向き
# 後ろから見る向きで、頭の絵(後ろ髪)を体の部品の直後に、光輪をその直後に描くための差
BACK_HAIR_GAP = 0.1
# 毛先ほど闇に染まる。境目を2段にして、急に色が変わって見えないようにする
HAIR_FADE_Z = 19.0
HAIR_DARK_Z = 15.0
# 後ろ髪は頭の中心より下から始める。上は頭の絵が覆うので、継ぎ目が見えない。
# 長さは承認済みの正面(体を包むように垂れる)に合わせる
BACK_HAIR_RINGS = [(34.0, 9.5, 8.0), (26.0, 12.0, 7.5), (12.0, 13.5, 7.0)]
BACK_HAIR_TOP_Z = 34.0
BACK_HAIR_TEETH = 7
HAIR_STRAND_DEG = 11.25  # 後ろ髪の面の幅(Frustum.SEGMENTS で 180° を割った値)
HAIR_STRAND_EVERY = 4  # 面いくつごとに影の筋を入れるか
HAIR_COLORS = {"A", "a", "q", "Q"}
BODICE_RINGS = [(27.0, 5.0, 3.5), (20.0, 6.0, 4.0)]
# 裾の高さは承認済みの正面に合わせる。長くすると白ニーソが隠れて足元が重くなる
SKIRT_RINGS = [(20.0, 6.0, 4.5), (12.0, 11.0, 7.5)]
SKIRT_TOP_Z = 20.0
FRILL_RINGS = [(12.0, 11.3, 7.8), (9.5, 12.0, 8.3)]
FRILL_TEETH_DEPTH = 1.5  # 承認済みの正面ではフリルは2ピクセルほどの細い帯
COLLAR_HALF_DEG = 55.0
BODICE_CENTER_Z = 23.5  # 前傾で胴を動かすときの基準の高さ
HEM_TEETH = 10
LEG_X = 2.5
SHOULDER_R: Vec3 = (5.5, 0.0, 25.5)
SHOULDER_L: Vec3 = (-5.5, 0.0, 25.5)
SLEEVE_STOP = 2.0  # 袖の端から手首までの長さ
SWORD_LENGTH = 17.0
SWORD_BLADE_START = 2.5  # 手から剣身の根元までの長さ
SWORD_GUARD_HALF = 3.5
SWORD_BLADE_ROOT_R, SWORD_BLADE_TIP_R = 1.2, 0.4  # 剣身の太さ(根元・剣先)
# 開始の演出で剣を組み上げるときの、剣身のガラスの区切りの数と色(柄から剣先へ順に繰り返す)
SWORD_GLASS_SEGMENTS = 6
SWORD_GLASS_COLORS = ["r", "y", "g", "b"]
# 足元の闇だまり(影)の半径。開始の演出で地面に別に描く影(effects.py の boss_shadow)も同じ形にする
SHADOW_RX, SHADOW_RY = 15.0, 2.4
HALO_CENTER: Vec3 = (0.0, -1.0, 48.0)
HALO_RADIUS = 7.0
HALO_THICKNESS = 0.6
# 手前側を持ち上げて真横に近づけ、見下ろしでも薄い輪に見せる(承認済みの正面に合わせる)
HALO_TILT_DEG = 12.0
HALO_ARC_STEPS = 12  # 弧を折れ線にするときの分割数(承認済みの光輪の形に合わせる)
# 割れた光輪の2つの欠片(方位角の範囲)。2つ目の欠片は遅れて揺れる
HALO_PIECES = [(35.0, 190.0), (230.0, 335.0)]
# 魔法の欠片(ローカル位置, 色, 揺れの位相)
SHARDS: list[tuple[Vec3, str, float]] = [
    ((-15.5, 2.0, 26.0), "b", 0.0),
    ((-18.5, 2.0, 21.0), "r", 1.7),
    ((-14.5, 2.0, 31.0), "y", 3.1),
    ((-19.5, 2.0, 28.0), "g", 4.4),
]
SHARD_ORBIT = 2.5  # 詠唱で手のひらに集まった欠片が回る半径
SHARD_PALM_AHEAD = 3.0  # 欠片が集まる位置(手のひらの少し前)
# 瘴気の粒(ワールドでの位置 X, Y, 位相のずれ)。向きに関係なく体の左右からはみ出す位置
MIASMA_SEEDS: list[tuple[float, float, float]] = [
    (-15, 1, 0.0),
    (-12, -2, 0.375),
    (-9, 2, 0.75),
    (-16, -1, 0.83),
    (12, 1, 0.17),
    (15, -2, 0.625),
    (9, 2, 0.5),
    (16, 0, 0.29),
]
MIASMA_RISE = 20.0
MIASMA_BASE_Z = 3.0

# ---- 第二形態(形態の度合い form が 0→1 で、以下の変化が順に進む) ----
# 光輪: ひびが入って震える → 砕けて欠片が飛び散る → 欠片が頭上を回る
HALO_CRACK_FORM = 0.15
HALO_BURST_FORM = 0.3
HALO_ORBIT_FORM = 0.4
HALO_TREMBLE = 1.0  # ひびが入ったときの震えの幅
HALO_SHARD_COUNT = 6
HALO_SHARD_ARC_DEG = 30.0  # 砕けた欠片1つの長さ(方位角)
HALO_BURST_RADIUS = 12.0  # 砕けた瞬間に欠片が飛び散る半径
HALO_ORBIT_RADIUS = 9.0  # 回るときの半径(元の光輪より少し大きい)
# 闇の侵食: 毛先の黒が上へ広がる。form がこの範囲で進む
CORRUPT_FROM_FORM, CORRUPT_TO_FORM = 0.3, 0.8
HAIR_FADE_Z_PHASE2 = 27.0
HAIR_DARK_Z_PHASE2 = 23.0
HAIR_GRADIENT_PX = 3.0  # 第二形態の毛先のグラデーションを、しきい値の上下に広げる幅
HAIR_TONES = ["A", "a", "q"]  # 銀 → 影 → 黒
HAIR_TONES_SHADE = ["a", "Q", "Q"]  # 光の当たらない面・毛束の筋での同じ段階
# 瞳が光る
GLOW_FORM = 0.4
GLOW_EYES = {"N": "E", "E": "c", "e": "X"}  # 頭の絵の目の色の置き換え
# ガラスの翼: 背中から、半透明のガラスの欠片(菱形の板)を扇状に重ねて開く。
# 色は欠片ごとの1色ではなく、付け根からの距離で虹色が帯状に移り変わる玉虫色にする
WING_FROM_FORM, WING_TO_FORM = 0.4, 0.8
WING_ROOT: Vec3 = (2.5, -3.5, 29.0)  # 右の翼の付け根(左は x を反転)
WING_BACK_TILT = -0.45  # 翼をやや後ろへ反らせる(ローカル y の成分)
# 欠片ごとの(外へ水平から上への角度[度], 長さ, 幅)。
# 長い後ろ髪(半径 約13)の外まで張り出す長さにする。短いと前から見て髪に隠れる。
# 幅は広めにして欠片どうしを重ね、透けて重なった所の色の深みを出す
WING_PANES: list[tuple[float, float, float]] = [
    (-5.0, 16.0, 6.0),
    (20.0, 22.0, 8.0),
    (45.0, 24.0, 8.0),
    (70.0, 21.0, 7.0),
    (95.0, 15.0, 5.0),
]
WING_GLASS = ["1", "2", "3", "4", "5", "6", "7"]  # 虹の順の半透明の色キー
WING_RIM = "8"  # 欠片の縁
WING_BAND_PX = 3.5  # 虹の1色が占める帯の幅(付け根からの距離)
WING_PANE_HUE_SHIFT = 1.4  # 欠片ごとの色の始まりのずれ(帯いくつ分)
WING_SWIRL = 0.8  # 帯のうねりの強さ(同心円の縞にならないように)
WING_SHIMMER_BANDS = 2  # ループ1周で帯が外へ流れる数(整数にしてループをつなげる)
WING_KITE_WAIST = 0.35  # 菱形の一番太い位置(付け根からの割合)
WING_FOLDED_DEG = 80.0  # たたんだ翼の欠片の向き(ほぼ真上に束ねる)
WING_FOLDED_FAN_DEG = 9.0  # たたんだ状態での、欠片どうしの角度のずれ
WING_FOLDED_WIDTH = 0.4  # たたんだ状態での欠片の幅(開いたときに対する割合)
WING_SHOW_SPREAD = 0.2  # 翼を描き始める開き具合
WING_FOLDED_SCALE = 0.5  # 現れた瞬間の翼の大きさ
WING_FLAP_DEG = 4.0  # 待機中の羽ばたきの振れ幅
# 瘴気: 第二形態で粒が倍になる
MIASMA_SEEDS_PHASE2: list[tuple[float, float, float]] = [
    (-14, 3, 0.08),
    (-10, -3, 0.46),
    (-17, 0, 0.58),
    (-11, 1, 0.92),
    (13, 3, 0.21),
    (10, -3, 0.71),
    (17, -1, 0.04),
    (11, 2, 0.4),
]

# ---- 待機のポーズ(承認済みの正面) ----
HAND_R_REST: Vec3 = (9.5, 2.0, 16.5)
HAND_L_REST: Vec3 = (-11.5, 2.0, 18.5)
ANKLE_R_REST: Vec3 = (LEG_X, 0.0, 3.0)
ANKLE_L_REST: Vec3 = (-LEG_X, 0.0, 3.0)
SWORD_REST: Vec3 = (0.31, 0.2, -0.95)  # 剣先の向き(下向きに、体の外へ 18° 開く)


@dataclass(frozen=True)
class Pose:
    """ある瞬間の姿勢。手・足首の位置と剣の向きはローカル座標(前傾をかける前)。"""

    root: Vec3 = (0.0, 0.0, 0.0)  # 体全体のずれ
    bob: float = 0.0  # 上半身の上下(負で沈む)
    lean: float = 0.0  # 前傾の角度(度)。負でのけぞる
    hand_r: Vec3 = HAND_R_REST  # 剣を持つ手
    hand_l: Vec3 = HAND_L_REST  # 魔法を出す手
    sword: Vec3 = SWORD_REST
    ankle_r: Vec3 = ANKLE_R_REST
    ankle_l: Vec3 = ANKLE_L_REST
    trail: Vec3 = (0.0, 0.0, 0.0)  # 髪とスカートがなびく向きと量
    hair_sway: float = 0.0  # 後ろ髪の横揺れ
    skirt_sway: float = 0.0  # スカートの横揺れ
    gather: float = 0.0  # 魔法の欠片が左手に集まる度合い(0〜1)
    shards: str = "shown"  # shown / hidden(魔力弾を放った直後は消える)
    eyes: str = "open"  # open / closed
    # 形態の度合い。0 が第一形態、1 が第二形態。移行の演出はこの値を 0 から 1 へ動かして作る
    form: float = 0.0
    # 剣の見た目。steel(普段の黒鉄)/ glass(開始の演出で組み上げている虹のガラス)/ white(組み上がって光る瞬間)/ none(持っていない)
    sword_look: str = "steel"
    # glass のとき、柄から剣先へ組み上がった割合(0〜1)
    sword_built: float = 1.0


REST = Pose()


def mix(a: Pose, b: Pose, t: float) -> Pose:
    return mix_fields(a, b, t, unit=frozenset({"sword"}))


# ---- 部品の組み立て ----


def hair_color(fade_z: float, dark_z: float) -> Callable[[float], tuple[str, str]]:
    def fn(z: float) -> tuple[str, str]:
        if z < dark_z:
            return "q", "Q"
        if z < fade_z:
            return "a", "Q"
        return "A", "a"

    return fn


def ramp(form: float, start: float, end: float) -> float:
    """形態の度合いのうち a_from〜a_to の間で、ある変化がどれだけ進んだか(0〜1)。"""
    return smooth((form - start) / (end - start))


def hair_thresholds(form: float) -> tuple[float, float]:
    """毛先が影になる高さと、黒く染まる高さ。闇の侵食が進むほど上がる。"""
    k = ramp(form, CORRUPT_FROM_FORM, CORRUPT_TO_FORM)
    return lerp(HAIR_FADE_Z, HAIR_FADE_Z_PHASE2, k), lerp(
        HAIR_DARK_Z, HAIR_DARK_Z_PHASE2, k
    )


def hair_lit(form: float) -> Callable[[float, float, float], str]:
    """後ろ髪の色。一定の方位角ごとに影の筋を入れ、一枚の板ではなく毛束に見せる。"""
    fade_z, dark_z = hair_thresholds(form)

    def fn(z: float, lambert: float, az: float) -> str:
        fill, shade = hair_color(fade_z, dark_z)(z)
        strand = int((az + 360.0) // HAIR_STRAND_DEG) % HAIR_STRAND_EVERY == 0
        return shade if lambert < -0.15 or strand else fill

    return fn


def hair_tone(z: float, form: float, x: int, y: int, shade: bool) -> str:
    """第二形態の毛先の色。高さに応じて 銀 → 影 → 黒 へ段階的に移し、境目はディザで混ぜる。

    第一形態はしきい値でくっきり塗り分けている(承認済みの見た目)。第二形態は黒い範囲が
    広がるぶん境目が目立つので、グラデーションにする。
    """
    fade_z, dark_z = hair_thresholds(form)
    mid = (fade_z + dark_z) / 2
    top, bottom = fade_z + HAIR_GRADIENT_PX, dark_z - HAIR_GRADIENT_PX
    # 段階の値: 0=銀、1=影、2=黒。間は小数で、ディザで2色を混ぜる
    if z >= top:
        tone = 0.0
    elif z >= mid:
        tone = (top - z) / (top - mid)
    elif z >= bottom:
        tone = 1.0 + (mid - z) / (mid - bottom)
    else:
        tone = 2.0
    tones = HAIR_TONES_SHADE if shade else HAIR_TONES
    base = min(int(tone), len(tones) - 1)
    step = 1 if dither(x, y, tone - base) else 0
    return tones[min(base + step, len(tones) - 1)]


def hair_pixel(form: float) -> PixelColorFn:
    """第二形態の後ろ髪の、ピクセルごとの色。毛束の影の筋は第一形態と同じ規則で入れる。"""

    def fn(x: int, y: int, z: float, lambert: float, az: float) -> str:
        strand = int((az + 360.0) // HAIR_STRAND_DEG) % HAIR_STRAND_EVERY == 0
        return hair_tone(z, form, x, y, lambert < -0.15 or strand)

    return fn


def sawtooth(az: float, teeth: int, depth: float, phase: float = 0.0) -> float:
    """裂けた裾のぎざぎざ(高さの差。下向きが負)。"""
    x = (az / 360.0 * teeth + phase) % 1.0
    return -depth * (1.0 - abs(2.0 * x - 1.0))


def head_rows(view: str, closed: bool, form: float) -> Rows:
    """向きごとの頭のドット絵(右向き側)。目を閉じた絵がない向きは、開いた目の絵を使う。

    正面は承認済みの Design/Character/boss_a_idle.png から抜き出した。
    第二形態の変化(毛先の侵食・光る瞳)は、手描きの絵の色を置き換えて作る。
    """
    blink = HEADS_DIR / f"boss_{view}_blink.txt"
    path = blink if closed and blink.exists() else HEADS_DIR / f"boss_{view}.txt"
    rows = load_rows(str(path))
    if form <= 0.0:
        return rows
    glow = form >= GLOW_FORM
    out: Rows = []
    for r, row in enumerate(rows):
        # 絵の r 行目の高さ(頭の中心の高さから、絵の基準点までの行数を引いて求める)
        z = HEAD_Z - (HEAD_GRID_ORIGIN[1] + r)
        cells: list[str] = []
        for x, c in enumerate(row):
            if c in ("A", "a"):
                # 手描きの銀髪(A)と影(a)を、高さに応じたグラデーションの色に置き換える
                cells.append(hair_tone(z, form, x, r, c == "a"))
            elif glow and c in GLOW_EYES:
                cells.append(GLOW_EYES[c])
            else:
                cells.append(c)
        out.append("".join(cells))
    return out


class Body:
    """ポーズを当てはめた体。上半身の点を、前傾と上下の動きをかけた位置に直す。

    上半身(胴・腕・頭・光輪・後ろ髪の付け根)は、前傾の量だけ一体で平行に動かす。
    高さに比例してずらすと頭だけが胴より大きく動き、首が抜けたり、
    頭と襟のすき間からドレスの肩口がのぞいたりした(手描きの頭の絵は傾けられないため)。
    """

    def __init__(self, direction: int, pose: Pose) -> None:
        self._pose = pose
        self._frame = Facing(direction, Facing(direction).dir(pose.root))
        self._lean_shift = (BODICE_CENTER_Z - WAIST_Z) * math.tan(
            math.radians(pose.lean)
        )

    def get_pose(self) -> Pose:
        return self._pose

    def get_frame(self) -> Facing:
        return self._frame

    def lean_shift(self) -> float:
        """前傾で上半身が前後に動く量(ローカル y)。"""
        return self._lean_shift

    def upper_local(self, p: Vec3) -> Vec3:
        x, y, z = p
        return (x, y + self._lean_shift, z + self._pose.bob)

    def upper(self, p: Vec3) -> Vec3:
        """上半身の点(前傾と上下の動きをかける)をワールド座標で。"""
        return self._frame.world(self.upper_local(p))


def halo_arc(
    fr: Facing,
    center: Vec3,
    start: float,
    end: float,
    radius: float,
    dz: float,
) -> Drawable:
    """光輪の一部(方位角 a_from〜a_to の弧)。"""
    cx, cy, cz = center
    tilt = math.radians(HALO_TILT_DEG)
    points: list[Vec3] = []
    steps = HALO_ARC_STEPS
    for k in range(steps + 1):
        az = math.radians(start + (end - start) * k / steps)
        # 割れ目の位置はキャラと一緒に回すが、傾きは画面基準で付ける。
        # キャラ基準で傾けると、後ろを向いたときに輪が逆に開いてしまう
        wx, wy, _ = fr.dir((radius * math.sin(az), radius * math.cos(az), 0.0))
        points.append(
            (cx + wx, cy + wy * math.cos(tilt), cz + wy * math.sin(tilt) + dz)
        )
    return Ribbon(
        points, [HALO_THICKNESS] * len(points), lambda _z: ("Y", None), outline=None
    )


def halo_parts(body: Body, t: float) -> list[Drawable]:
    """割れた光輪。第二形態へ向かって、ひび → 砕ける → 欠片が頭上を回る、と変わる。"""
    fr, form = body.get_frame(), body.get_pose().form
    # 光輪は前傾には付いていくが、呼吸の上下には付いていかない(体と別の周期で浮かせる)
    hx, hy, hz = HALO_CENTER
    center = fr.world((hx, hy + body.lean_shift(), hz))
    lift = round(wave(t, 1.0))
    if form < HALO_CRACK_FORM:
        drop = 1 + round(wave(t, 2.5))
        return [
            halo_arc(fr, center, a0, a1, HALO_RADIUS, lift - (drop if i == 1 else 0))
            for i, (a0, a1) in enumerate(HALO_PIECES)
        ]
    spacing = 360.0 / HALO_SHARD_COUNT
    if form < HALO_BURST_FORM:
        # ひびが入って細かく割れ、小刻みに震える
        shake = HALO_TREMBLE if round(form * 100) % 2 == 0 else -HALO_TREMBLE
        center = (center[0] + shake, center[1], center[2])
        arc, radius, rise, spin = spacing - 8.0, HALO_RADIUS, 0.0, 0.0
    elif form < HALO_ORBIT_FORM:
        # 砕けて、欠片が外へ飛び散る
        k = ramp(form, HALO_BURST_FORM, HALO_ORBIT_FORM)
        arc = HALO_SHARD_ARC_DEG
        radius = lerp(HALO_RADIUS, HALO_BURST_RADIUS, k)
        rise, spin = 3.0 * k, 20.0 * k
    else:
        # 欠片が頭上をゆっくり回る。1ループで欠片1つ分だけ回すので、つなぎ目が見えない
        k = ramp(form, HALO_ORBIT_FORM, 1.0)
        arc = HALO_SHARD_ARC_DEG
        radius = lerp(HALO_BURST_RADIUS, HALO_ORBIT_RADIUS, k)
        rise, spin = lerp(3.0, 1.0, k), 20.0 + spacing * t
    parts: list[Drawable] = []
    for i in range(HALO_SHARD_COUNT):
        mid = i * spacing + spin
        dz = rise + (round(wave(t, i * 1.3)) if form >= HALO_ORBIT_FORM else lift)
        parts.append(halo_arc(fr, center, mid - arc / 2, mid + arc / 2, radius, dz))
    return parts


def iridescent_color(
    root: tuple[float, float], offset: float
) -> Callable[[int, int], str]:
    """玉虫色のグラデーション。付け根からの距離で虹色が帯状に移り変わる。

    角度でも少しうねらせ、同心円の縞ではなく揺らめく模様にする。
    """
    rx, ry = root

    def fn(x: int, y: int) -> str:
        dx, dy = x + 0.5 - rx, y + 0.5 - ry
        dist = math.hypot(dx, dy)
        swirl = WING_SWIRL * math.sin(3.0 * math.atan2(dy, dx) + dist * 0.4)
        band = math.floor(dist / WING_BAND_PX + swirl + offset)
        return WING_GLASS[band % len(WING_GLASS)]

    return fn


def wing_parts(body: Body, t: float) -> list[Drawable]:
    """ガラスの翼。背中から半透明の欠片(菱形の板)を扇状に重ねて開く。"""
    form = body.get_pose().form
    spread = ramp(form, WING_FROM_FORM, WING_TO_FORM)
    # 欠片が扇状に分かれて数色が見えるまでは描かない。束ねたままの出始めは、
    # 後ろから見て背中に2つの小さな片が並び、目のように見えてしまう
    if spread < WING_SHOW_SPREAD:
        return []
    # たたんだ状態(上向きに束ねた半分ほどの大きさ)で現れ、扇状に開く。
    # 小さい点から大きくすると、出始めの翼が輪郭線だけの黒い点に見えてしまう
    scale = lerp(WING_FOLDED_SCALE, 1.0, spread)
    flap = WING_FLAP_DEG * wave(t) * spread
    parts: list[Drawable] = []
    # 帯はループ1周で整数本ぶん外へ流れ、玉虫色にゆらめく
    shimmer = -WING_SHIMMER_BANDS * t
    for side in (1.0, -1.0):
        root = (WING_ROOT[0] * side, WING_ROOT[1], WING_ROOT[2])
        root_screen = project(body.upper(root))
        for i, (angle, length, width) in enumerate(WING_PANES):
            # たたんだ状態でも欠片を少しずつずらして束ね、虹色が重なって見えるようにする
            folded = WING_FOLDED_DEG + (i - len(WING_PANES) // 2) * WING_FOLDED_FAN_DEG
            a = math.radians(lerp(folded, angle, spread) + flap)
            u = normalize((side * math.cos(a), WING_BACK_TILT, math.sin(a)))
            v = normalize((-u[2], 0.0, u[0]))  # 翼の面の中で、u と直交する向き
            # たたんだ欠片は細くして、ガラス片の束に見せる(太いままだと蝶の羽に見える)
            reach = length * scale
            half = width * scale * lerp(WING_FOLDED_WIDTH, 1.0, spread) / 2
            waist = add(root, u, reach * WING_KITE_WAIST)
            kite = [
                root,
                add(waist, v, half),
                add(root, u, reach),
                add(waist, v, -half),
            ]
            color = iridescent_color(root_screen, i * WING_PANE_HUE_SHIFT + shimmer)
            parts.append(GlassPane([body.upper(p) for p in kite], color, WING_RIM))
    return parts


def miasma(t: float, form: float) -> list[Drawable]:
    """瘴気の粒。昇るほど小さく薄くして、闇が散っていくように見せる。第二形態で倍になる。"""
    extra = round(
        len(MIASMA_SEEDS_PHASE2) * ramp(form, CORRUPT_FROM_FORM, CORRUPT_TO_FORM)
    )
    parts: list[Drawable] = []
    for x, y, offset in MIASMA_SEEDS + MIASMA_SEEDS_PHASE2[:extra]:
        u = (t + offset) % 1.0
        z = MIASMA_BASE_Z + u * MIASMA_RISE
        px = x + round(math.sin(2 * math.pi * u + offset * 7))
        rows = ["VV", "VV"] if u < 0.35 else (["vv"] if u < 0.7 else ["p"])
        parts.append(PointStamp((px, y, z), rows))
    return parts


def back_hair_part(body: Body) -> Drawable:
    pose = body.get_pose()
    rings = [(z + pose.bob, rx, ry) for z, rx, ry in BACK_HAIR_RINGS]
    bottom = BACK_HAIR_RINGS[-1][0]

    def sway(z: float) -> tuple[float, float]:
        # 上端は頭と一緒に動き、毛先ほど揺れとなびきが大きい
        k = max(0.0, min(1.0, (BACK_HAIR_TOP_Z - z) / (BACK_HAIR_TOP_Z - bottom)))
        tx, ty, _ = pose.trail
        dx = pose.hair_sway * (BACK_HAIR_TOP_Z - z) / 18 + tx * k
        return (dx, body.lean_shift() + ty * k)

    return Frustum(
        body.get_frame(),
        rings,
        hair_lit(pose.form),
        az_range=(90.0, 270.0),
        hem=lambda az: sawtooth(az, BACK_HAIR_TEETH, 3.0),
        sway=sway,
        outline_skip=HAIR_COLORS,
        # 第二形態だけピクセルごとのグラデーションにする(第一形態は承認済みの塗り分けのまま)
        pixel_color=hair_pixel(pose.form) if pose.form > 0.0 else None,
    )


def legs(body: Body) -> list[Drawable]:
    fr, pose = body.get_frame(), body.get_pose()
    parts: list[Drawable] = []
    for side, ankle in ((1, pose.ankle_r), (-1, pose.ankle_l)):
        x = LEG_X * side
        knee = (x, 0.0, 9.0)
        parts.append(
            tube(fr.world((x, 0, 10)), fr.world(knee), 1.6, 1.6, "S", outline=None)
        )
        parts.append(tube(fr.world(knee), fr.world(ankle), 1.7, 1.7, "F", "f"))
        shoe0 = (ankle[0], ankle[1] + 0.3, ankle[2] - 0.5)
        shoe1 = (ankle[0], ankle[1] + 1.3, ankle[2] - 1.8)
        parts.append(tube(fr.world(shoe0), fr.world(shoe1), 2.3, 2.3, "d"))
    return parts


def dress(body: Body) -> list[Drawable]:
    fr, pose = body.get_frame(), body.get_pose()
    tx, ty, _ = pose.trail
    skirt_bottom = SKIRT_RINGS[-1][0]

    shift = body.lean_shift()

    def skirt_sway(z: float) -> tuple[float, float]:
        # 腰は胴と同じだけ動いてつながり、裾ほど揺れとなびきが大きい
        k = max(0.0, min(1.0, (SKIRT_TOP_Z - z) / (SKIRT_TOP_Z - skirt_bottom)))
        return ((pose.skirt_sway + tx) * k, shift * (1.0 - k) + ty * k)

    def frill_sway(_z: float) -> tuple[float, float]:
        return (pose.skirt_sway + tx, ty)

    def bodice_sway(_z: float) -> tuple[float, float]:
        # 胴は傾けず、前傾の量だけ平行に動かす。高さごとにずらすと、のけぞったときに
        # 胸の面が見る人のほうへ起き上がり、襟の三角が縦に引き伸ばされる
        return (0.0, shift)

    frill = Frustum(
        fr,
        [(z + pose.bob, rx, ry) for z, rx, ry in FRILL_RINGS],
        lit("F", "f"),
        hem=lambda az: sawtooth(az, HEM_TEETH, FRILL_TEETH_DEPTH, 0.5),
        sway=frill_sway,
    )
    skirt = Frustum(
        fr,
        [(z + pose.bob, rx, ry) for z, rx, ry in SKIRT_RINGS],
        lit("D", "d"),
        hem=lambda az: sawtooth(az, HEM_TEETH, 2.5),
        sway=skirt_sway,
    )
    collar = SurfacePatch(
        [
            (-COLLAR_HALF_DEG, 27.5 + pose.bob),
            (COLLAR_HALF_DEG, 27.5 + pose.bob),
            (0, 22.5 + pose.bob),
        ],
        "F",
        "f",
    )
    bodice = Frustum(
        fr,
        [(z + pose.bob, rx, ry) for z, rx, ry in BODICE_RINGS],
        lit("D", "d"),
        sway=bodice_sway,
        patches=[collar],
        bias=0.5,
    )
    brooch = PointStamp(body.upper((0, 4.2, 21.5)), ["E"], bias=1.0)
    return [frill, skirt, bodice, brooch]


def blade_point(body: Body, along: float) -> Vec3:
    """剣を持つ手から、剣の向きに a_along 進んだ点(ローカル座標)。"""
    pose = body.get_pose()
    return add(body.upper_local(pose.hand_r), pose.sword, along)


def sword_glass_blade(body: Body) -> list[Drawable]:
    """組み上げている途中の剣身。柄から剣先へ、ステンドグラスの区切りを1つずつ足していく。

    区切りごとに輪郭を描くので、区切りの境目が鉛の線のように見える。
    """
    fr, built = body.get_frame(), body.get_pose().sword_built
    parts: list[Drawable] = []
    for k in range(SWORD_GLASS_SEGMENTS):
        if built < (k + 1) / SWORD_GLASS_SEGMENTS:
            break
        u0, u1 = k / SWORD_GLASS_SEGMENTS, (k + 1) / SWORD_GLASS_SEGMENTS
        parts.append(
            tube(
                fr.world(blade_point(body, SWORD_BLADE_START + SWORD_LENGTH * u0)),
                fr.world(blade_point(body, SWORD_BLADE_START + SWORD_LENGTH * u1)),
                lerp(SWORD_BLADE_ROOT_R, SWORD_BLADE_TIP_R, u0),
                lerp(SWORD_BLADE_ROOT_R, SWORD_BLADE_TIP_R, u1),
                SWORD_GLASS_COLORS[k % len(SWORD_GLASS_COLORS)],
            )
        )
    return parts


def sword(body: Body) -> list[Drawable]:
    pose = body.get_pose()
    if pose.sword_look == "none" or (
        pose.sword_look == "glass" and pose.sword_built <= 0.0
    ):
        return []
    fr, d = body.get_frame(), pose.sword
    hand = body.upper_local(pose.hand_r)
    guard = add(hand, d, 2.0)
    axis = guard_axis(d)
    steel = pose.sword_look == "steel"
    # 組み上げている間と光る瞬間は、柄と鍔も光の白で描く
    hilt = "d" if steel else "X"
    if pose.sword_look == "glass":
        blade = sword_glass_blade(body)
    else:
        blade = [
            tube(
                fr.world(add(hand, d, SWORD_BLADE_START)),
                fr.world(add(hand, d, SWORD_BLADE_START + SWORD_LENGTH)),
                SWORD_BLADE_ROOT_R,
                SWORD_BLADE_TIP_R,
                "W" if steel else "X",
                "w" if steel else "X",
                light="u" if steel else None,
            )
        ]
    # 並べる順(柄・剣身・鍔)は、奥行きが同じときの描く順になるので変えない
    return [
        tube(fr.world(add(hand, d, -2.5)), fr.world(hand), 0.9, 0.8, hilt),
        *blade,
        tube(
            fr.world(add(guard, axis, -SWORD_GUARD_HALF)),
            fr.world(add(guard, axis, SWORD_GUARD_HALF)),
            0.9,
            0.9,
            hilt,
        ),
    ]


def arm_parts(body: Body) -> list[Drawable]:
    fr, pose = body.get_frame(), body.get_pose()
    parts: list[Drawable] = []
    for shoulder, hand, is_right in (
        (SHOULDER_R, pose.hand_r, True),
        (SHOULDER_L, pose.hand_l, False),
    ):
        s, h = body.upper_local(shoulder), body.upper_local(hand)
        wrist = add(h, toward(h, s), SLEEVE_STOP)
        parts.append(tube(fr.world(s), fr.world(wrist), 2.0, 1.8, "D", "d"))
        if is_right:
            parts.extend(sword(body))
        parts.append(Ball(fr, h, 2.0, "S", "s", bias=0.5 if is_right else 0.0))
    return parts


def shards(body: Body, t: float) -> list[Drawable]:
    """魔法の欠片。詠唱では左手の前に集まって小さく回る。"""
    pose = body.get_pose()
    if pose.shards == "hidden":
        return []
    fr = body.get_frame()
    palm = add(pose.hand_l, toward(SHOULDER_L, pose.hand_l), SHARD_PALM_AHEAD)
    parts: list[Drawable] = []
    for i, ((sx, sy, sz), color, phase) in enumerate(SHARDS):
        rest = (sx, sy, sz + round(wave(t, phase)))
        angle = 2 * math.pi * (i / len(SHARDS) + t)
        orbit = (
            palm[0] + SHARD_ORBIT * math.cos(angle),
            palm[1],
            palm[2] + SHARD_ORBIT * math.sin(angle),
        )
        p = lerp_vec(rest, orbit, smooth(pose.gather))
        parts.append(
            PointStamp(
                fr.world(body.upper_local(p)),
                [f".{color}.", f"{color}X{color}", f".{color}."],
            )
        )
    return parts


def build(
    direction: int,
    pose: Pose,
    t: float,
    form: float | None = None,
    shadow: bool = True,
) -> list[Drawable]:
    """ポーズから部品を組み立てる。a_t は揺れもの(光輪・瘴気・欠片・翼)の位相。

    a_form を渡すと、ポーズの形態の度合いをその値にする(第二形態の組を作るとき)。
    a_shadow が False なら足元の影を描かない(開始の演出で、浮いた体と地面の影を別に描くとき)。
    """
    if form is not None:
        pose = replace(pose, form=form)
    body = Body(direction, pose)
    view, mirror = VIEW_OF_DIRECTION[direction]
    from_behind = view in BACK_VIEWS
    parts: list[Drawable] = [Ground(SHADOW_RX, SHADOW_RY, "z")] if shadow else []
    parts.extend(miasma(t, pose.form))
    halo = halo_parts(body, t)
    parts.extend(halo)
    wings = wing_parts(body, t)
    parts.extend(wings)
    # 後ろから見る向きでは、頭の絵に後ろ髪を毛先まで描いてある。
    # 立体の後ろ髪も重ねると、頭の絵の毛先の下にもう1段髪が続いて見える
    back_hair = None if from_behind else back_hair_part(body)
    if back_hair is not None:
        parts.append(back_hair)
    if view in FRONT_VIEWS and back_hair is not None:
        # 翼は背中から生え、長い髪の内側を通る。前から見て髪の外にはみ出した部分だけ見せる。
        # 横向きでは手前の翼がこちらへ張り出すので、奥行きの比較のままにする
        for pane in wings:
            pane.pin_sort_key(min(pane.sort_key(), back_hair.sort_key() - BACK_HAIR_GAP))
    figure: list[Drawable] = legs(body) + dress(body) + arm_parts(body)
    parts.extend(figure)
    parts.extend(shards(body, t))
    rows = head_rows(view, pose.eyes == "closed", pose.form)
    head = FlatSprite(body.upper((0.0, 0.0, HEAD_Z)), HEAD_GRID_ORIGIN, rows, mirror)
    if from_behind:
        # 後ろから見る向きでは、長い髪が背中・肩・腕の付け根を覆う。体のどの部品よりも
        # 手前に描く。奥行きの比較に任せると、なびいた裾や腕が髪の上に出てきてしまう。
        # 翼は髪の上(背中)から生え、光輪は頭の上に浮いているので、順にその手前に描く
        head_key = max(head.sort_key(), max(p.sort_key() for p in figure) + BACK_HAIR_GAP)
        head.pin_sort_key(head_key)
        for pane in wings:
            pane.pin_sort_key(max(pane.sort_key(), head_key + BACK_HAIR_GAP))
        for piece in halo:
            piece.pin_sort_key(max(piece.sort_key(), head_key + 2 * BACK_HAIR_GAP))
    parts.append(head)
    return parts


# ---- 動作 ----


def idle_pose(frame: int, timing: Timing) -> Pose:
    t = timing.progress(frame)
    return replace(
        REST,
        bob=-float(breath(t)),
        hair_sway=wave(t, -0.6) * 0.8,
        skirt_sway=wave(t, -1.2) * 0.6,
        eyes="closed" if is_blink(frame, timing.frames()) else "open",
    )


def idle(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    return build(direction, idle_pose(frame, timing), timing.progress(frame), form)


# 移動: スカートで脚がほとんど隠れるので、歩幅は小さく、上体の揺れと髪のなびきで見せる
WALK_STRIDE = 1.6
WALK_ARM_SWING = 1.5


def move(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    t = timing.progress(frame)
    s = math.sin(2 * math.pi * t)
    pose = replace(
        REST,
        bob=-float(round(abs(s))),
        lean=6.0,
        hand_r=(9.5, 2.0 - WALK_ARM_SWING * s, 16.5),
        hand_l=(-11.5, 2.0 + WALK_ARM_SWING * s, 18.5),
        ankle_r=(LEG_X, WALK_STRIDE * s, 3.0),
        ankle_l=(-LEG_X, -WALK_STRIDE * s, 3.0),
        trail=(0.0, -2.5, 0.5),
        hair_sway=wave(2 * t) * 0.6,
        skirt_sway=wave(2 * t, -1.0) * 0.8,
    )
    return build(direction, pose, t, form)


# ステップ: 沈み込んで溜め → 低く滑るように飛ぶ → 着地して戻る
STEP_CROUCH = Pose(
    bob=-1.5, lean=10.0, hand_r=(9.5, 0.5, 17.0), hand_l=(-11.0, 0.5, 18.0)
)
STEP_DASH = Pose(
    bob=-1.0,
    lean=20.0,
    hand_r=(9.0, -2.5, 18.0),
    hand_l=(-10.5, -2.5, 20.0),
    sword=normalize((0.3, -0.6, -0.75)),
    ankle_r=(LEG_X, 2.0, 3.5),
    ankle_l=(-LEG_X, -2.5, 4.0),
    # なびきを強くしすぎると、後ろから見たときに裾が長い髪の外へはみ出して黒い塊に見える
    trail=(0.0, -3.5, 1.0),
    hair_sway=0.6,
)
STEP_LAND = Pose(bob=-1.5, lean=6.0, trail=(0.0, -2.0, 0.0))


def step(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    t = timing.progress(frame)
    keys = [
        (0.0, REST),
        (0.15, STEP_CROUCH),
        (0.3, STEP_DASH),
        (0.62, STEP_DASH),
        (0.78, STEP_LAND),
        (1.0, REST),
    ]
    return build(direction, blend_keys(keys, t, mix), t, form)


# バックステップ: 相手を向いたまま、沈み込んで後ろへ滑るように退く → 着地して戻る。
# 体は向いている方向の逆へ進むので、髪とスカートは前へなびく。前へなびかせすぎると正面から顔に髪が掛かるため、控えめにする
BACKSTEP_CROUCH = Pose(
    bob=-1.5, lean=5.0, hand_r=(9.5, 1.0, 17.0), hand_l=(-11.0, 1.0, 18.0)
)
BACKSTEP_LEAP = Pose(
    bob=-1.0,
    lean=-6.0,
    hand_r=(9.5, 2.5, 17.5),
    hand_l=(-11.0, 2.5, 19.0),
    ankle_r=(LEG_X, 1.5, 4.0),
    ankle_l=(-LEG_X, -2.0, 3.5),
    trail=(0.0, 2.0, 0.5),
    hair_sway=0.4,
)
BACKSTEP_LAND = Pose(bob=-1.5, lean=3.0, trail=(0.0, 1.0, 0.0))


def back_step(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    """後ろへのステップ。区切りの割合は前へのステップ(Step)と同じにして、ゲームでの長さを共通にする。"""
    t = timing.progress(frame)
    keys = [
        (0.0, REST),
        (0.15, BACKSTEP_CROUCH),
        (0.3, BACKSTEP_LEAP),
        (0.62, BACKSTEP_LEAP),
        (0.78, BACKSTEP_LAND),
        (1.0, REST),
    ]
    return build(direction, blend_keys(keys, t, mix), t, form)


def swing_pose(
    base: Pose, deg: float, radius: float, z: float, lean: float
) -> Pose:
    """水平に薙ぐ途中の姿勢。a_deg は剣の向き(正面から右へ正)。"""
    a = math.radians(deg)
    return replace(
        base,
        lean=lean,
        hand_r=(radius * math.sin(a), 2.0 + (radius - 2.0) * math.cos(a), z),
        sword=normalize((math.sin(a), math.cos(a), -0.1)),
    )


def attack3(
    timing: Timing,
    frame: int,
    wind: Pose,
    swing: Callable[[float], Pose],
    hold: float,
) -> Pose:
    """発生(振りかぶる)→ 持続(振る)→ 硬直(振り抜いて止まり、戻る)の3区切りの攻撃。"""
    phase, t = timing.phase(frame)
    if phase in ("startup", "charge"):
        return mix(REST, wind, smooth(t))
    if phase == "active":
        return swing(t)
    end = swing(1.0)
    return mix(end, REST, smooth((t - hold) / (1.0 - hold)))


# 弱攻撃: 小さく振りかぶって、胸の高さを素早く横に斬る
LIGHT_WIND = Pose(
    bob=-0.5,
    lean=-3.0,
    hand_r=(9.0, -1.0, 22.0),
    sword=normalize((0.7, -0.3, 0.6)),
    trail=(0.0, -0.5, 0.0),
)
LIGHT_FROM_DEG, LIGHT_TO_DEG = 60.0, -60.0
LIGHT_HOLD = 0.3


def light_attack(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    def swing(t: float) -> Pose:
        deg = lerp(LIGHT_FROM_DEG, LIGHT_TO_DEG, t)
        return replace(
            swing_pose(LIGHT_WIND, deg, 8.0, 21.0, 8.0), trail=(0.0, -1.5, 0.0)
        )

    pose = attack3(timing, frame, LIGHT_WIND, swing, LIGHT_HOLD)
    return build(direction, pose, timing.progress(frame), form)


# 溜め斬り: 剣を頭上に掲げて溜め(小刻みに震える)→ 前へ振り下ろし、剣先が地面近くで止まる。
# 剣は頭の真後ろではなく、体の右外側へ掲げて剣先を上に向ける。
# 真後ろへ倒すと、正面から見て剣が頭と髪に隠れて見えなくなる
CHARGE_RAISE_HAND: Vec3 = (10.0, 0.0, 34.0)
CHARGE_RAISE_SWORD: Vec3 = (0.45, -0.25, 0.86)
CHARGE_RAISE = Pose(
    bob=-1.0,
    lean=-8.0,
    hand_r=CHARGE_RAISE_HAND,
    hand_l=(-9.0, 4.0, 22.0),
    sword=normalize(CHARGE_RAISE_SWORD),
    ankle_r=(LEG_X, -1.0, 3.0),
    ankle_l=(-LEG_X, 1.5, 3.0),
    trail=(0.0, 1.0, 1.0),
)
CHARGE_REACH = 0.5  # 溜めのうち、掲げ終わるまでの割合。残りは掲げたまま震える
CHARGE_TREMBLE = 0.4
CHARGE_STRIKE = [  # 振り下ろしの途中の手と剣先の向き(持続の進み具合, 手, 剣先)
    (0.0, CHARGE_RAISE_HAND, CHARGE_RAISE_SWORD),
    (0.5, (8.0, 6.0, 30.0), (0.3, 0.6, 0.75)),
    (1.0, (5.0, 9.0, 13.0), (0.05, 0.6, -0.8)),
]
CHARGE_HOLD = 0.35


# 溜め・振り下ろし・薙ぎの途中の姿勢は、剣の軌跡のエフェクト(effects.py)も使う。
# 軌跡を剣の実際の位置から作り、8方向すべてで剣とずれないようにするため
def charge_raise_pose(t: float, frame: int) -> Pose:
    """溜めの区切りの姿勢(a_t は溜めの中の進み具合)。"""
    if t > CHARGE_REACH:
        # 掲げたまま、力を溜めて小刻みに震える
        shake = CHARGE_TREMBLE * (1 if frame % 2 == 0 else -1)
        hx, hy, hz = CHARGE_RAISE.hand_r
        return replace(CHARGE_RAISE, hand_r=(hx + shake, hy, hz))
    return mix(REST, CHARGE_RAISE, smooth(t / CHARGE_REACH))


def charge_strike_pose(t: float) -> Pose:
    """振り下ろしの途中の姿勢(a_t は持続の中の進み具合)。"""
    for (t0, h0, s0), (t1, h1, s1) in zip(CHARGE_STRIKE, CHARGE_STRIKE[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0)
            return replace(
                CHARGE_RAISE,
                bob=lerp(-1.0, -2.0, t),
                lean=lerp(-8.0, 15.0, t),
                hand_r=lerp_vec(h0, h1, u),
                sword=normalize(lerp_vec(s0, s1, u)),
                ankle_l=(-LEG_X, 2.5, 3.0),
                trail=(0.0, -2.0, 0.5),
            )
    return charge_strike_pose(1.0)


def charge_slash(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    phase, t = timing.phase(frame)
    if phase == "charge":
        pose = charge_raise_pose(t, frame)
    else:
        pose = attack3(timing, frame, CHARGE_RAISE, charge_strike_pose, CHARGE_HOLD)
    return build(direction, pose, timing.progress(frame), form)


# 薙ぎ払い: 右後ろへ大きく引き → 前を通って左後ろまで大きく薙ぐ
SWEEP_WIND = Pose(
    bob=-1.0,
    lean=-2.0,
    hand_r=(10.0, -5.0, 18.0),
    hand_l=(-8.0, 5.0, 21.0),
    sword=normalize((0.6, -0.7, -0.3)),
    ankle_r=(LEG_X, -1.5, 3.0),
    ankle_l=(-LEG_X, 1.5, 3.0),
)
SWEEP_FROM_DEG, SWEEP_TO_DEG = 110.0, -110.0
SWEEP_HOLD = 0.4


def sweep_swing_pose(t: float) -> Pose:
    """薙ぐ途中の姿勢(a_t は持続の中の進み具合)。"""
    deg = lerp(SWEEP_FROM_DEG, SWEEP_TO_DEG, t)
    # 振る勢いでスカートと髪が振りと逆へ流れる
    drift = -math.sin(math.radians(deg)) * 2.0
    return replace(
        swing_pose(SWEEP_WIND, deg, 10.0, 19.0, 10.0),
        trail=(drift, -1.5, 0.5),
        skirt_sway=drift * 0.5,
    )


def sweep(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    pose = attack3(timing, frame, SWEEP_WIND, sweep_swing_pose, SWEEP_HOLD)
    return build(direction, pose, timing.progress(frame), form)


# 魔力弾: 左手を前へ突き出し、欠片を手のひらに集める(詠唱)→ 放つと欠片が消え、元の位置に戻る
CAST = Pose(
    bob=-0.5,
    lean=5.0,
    hand_r=(9.0, 0.0, 16.0),
    hand_l=(-4.0, 11.0, 24.0),
    gather=1.0,
    trail=(0.0, 1.0, 0.5),
)
CAST_GATHER_END = 0.7  # 詠唱のうち、欠片が集まりきるまでの割合
RELEASE_HIDE = 0.5  # 硬直のうち、放った欠片が消えている割合


def magic_bolt(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    phase, t = timing.phase(frame)
    if phase == "cast":
        pose = mix(REST, CAST, smooth(t / CAST_GATHER_END))
    else:
        released = replace(
            CAST, gather=0.0, shards="hidden" if t <= RELEASE_HIDE else "shown"
        )
        pose = replace(
            mix(released, REST, smooth(t)),
            shards=released.shards,
            gather=0.0,
        )
    return build(direction, pose, timing.progress(frame), form)


# 被弾: のけぞって目を閉じる → 戻る
HIT_RECOIL = Pose(
    root=(0.0, -1.5, 0.0),
    bob=-1.0,
    lean=-15.0,
    hand_r=(10.5, 0.0, 18.0),
    hand_l=(-12.5, 0.0, 20.0),
    trail=(0.0, 3.0, 1.0),
    eyes="closed",
)


def hit(
    direction: int, frame: int, timing: Timing, form: float = 0.0
) -> list[Drawable]:
    t = timing.progress(frame)
    keys = [
        (0.0, REST),
        (0.1, HIT_RECOIL),
        (0.45, replace(HIT_RECOIL, lean=-11.0)),
        (1.0, REST),
    ]
    return build(direction, blend_keys(keys, t, mix), t, form)


# 形態移行: うずくまって光輪にひびが入る → 光輪が砕けて腕を広げ、瞳が光る
#           → 翼が開き、毛先の黒が広がる → 第二形態の待機へ落ち着く
PHASE_CLUTCH = Pose(
    bob=-2.0,
    lean=12.0,
    hand_r=(8.0, 3.0, 18.0),
    hand_l=(-6.0, 5.0, 22.0),
    sword=normalize((0.2, 0.4, -0.9)),
    eyes="closed",
)
PHASE_BURST = Pose(
    lean=-12.0,
    hand_r=(11.0, 0.0, 22.0),
    hand_l=(-13.0, 1.0, 24.0),
    sword=normalize((0.6, 0.1, -0.8)),
    trail=(0.0, 2.0, 2.0),
    hair_sway=0.8,
    skirt_sway=0.6,
)
# 光輪が砕けて腕を広げきる進み具合。ゲームはこのコマで衝撃を出し、プレイヤーを押し離す
PHASE_BURST_AT = 0.38
PHASE_KEYS: list[tuple[float, Pose]] = [
    (0.0, REST),
    (0.15, PHASE_CLUTCH),
    (0.3, PHASE_CLUTCH),
    (PHASE_BURST_AT, PHASE_BURST),
    (0.6, PHASE_BURST),
    (0.85, REST),
    (1.0, REST),
]
PHASE_TREMBLE = 0.5  # うずくまっている間の震えの幅
PHASE_TREMBLE_FROM, PHASE_TREMBLE_TO = 0.15, 0.3


def check_phase_burst_frame(timing: Timing) -> None:
    """区切り burst の最初のコマが、PHASE_BURST_AT に届く最初のコマかを確かめる。

    ゲームは burst の始まりで衝撃を出す(BossParams::PHASE_CHANGE_PUSH_TICK)。
    キーか animations.json の区切りの片方だけを変えると、光輪が砕けるコマと衝撃がずれるので、書き出しを止める。
    """
    frames = range(timing.frames())
    burst_frame = next(f for f in frames if timing.phase(f)[0] == "burst")
    reach_frame = next(f for f in frames if timing.progress(f) >= PHASE_BURST_AT)
    if burst_frame != reach_frame:
        raise ValueError(
            f"phase_change の区切り burst はコマ {burst_frame} から始まるが、"
            f"PHASE_BURST_AT({PHASE_BURST_AT})に届くのはコマ {reach_frame}。"
            "animations.json の gather のコマ数をそろえること"
        )


def phase_change(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    check_phase_burst_frame(timing)
    t = timing.progress(frame)
    pose = blend_keys(PHASE_KEYS, t, mix)
    if PHASE_TREMBLE_FROM <= t <= PHASE_TREMBLE_TO:
        shake = PHASE_TREMBLE if frame % 2 == 0 else -PHASE_TREMBLE
        pose = replace(pose, root=(shake, 0.0, 0.0))
    # 形態の度合いは演出の進み具合と同じ速さで進め、最後のコマで第二形態になる
    return build(direction, replace(pose, form=t), t)


# ---- 開始の演出(第一形態だけ) ----
# 降臨: 剣を持たず、目を閉じて浮いたまま降りてくる。高さはゲームが絵をずらして付けるので、絵は浮いた姿勢のループだけにする。
# 開始の演出の絵には足元の影を描かない。地面の影はゲームが別に描き(Effects/boss_shadow.png)、降りるほど濃くする
FLOAT_POSE = Pose(
    lean=-4.0,
    hand_r=(10.5, 2.5, 17.5),
    hand_l=(-12.5, 2.5, 19.0),
    # 足を浮かせて、片足を少し後ろに引く(爪先立ちで漂っているように)
    ankle_r=(LEG_X, 0.5, 4.5),
    ankle_l=(-LEG_X, -1.0, 5.0),
    eyes="closed",
    sword_look="none",
)
FLOAT_HAIR_SWAY = 1.0
FLOAT_SKIRT_SWAY = 0.8


def float_pose(t: float) -> Pose:
    return replace(
        FLOAT_POSE,
        hair_sway=wave(t) * FLOAT_HAIR_SWAY,
        skirt_sway=wave(t, -0.8) * FLOAT_SKIRT_SWAY,
    )


def intro_float(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    t = timing.progress(frame)
    return build(direction, float_pose(t), t, shadow=False)


# 着地(land): 爪先から降りて膝を沈め、目を開ける → 手を差し出す(reach)
# → 虹の粒が飛んできて、柄から剣先へステンドグラスの剣身を組み上げ、白く光って黒鉄の剣になる(forge)
# → 剣を振り下ろして待機の構えに戻る(settle)。
# 最後のコマは待機の最初のコマと同じ姿にし、演出が明けて待機の絵に切り替わってもつながって見えるようにする
LAND_DIP = Pose(bob=-1.5, lean=2.0, eyes="closed", sword_look="none")
STAND = replace(REST, sword_look="none")
LAND_KEYS: list[tuple[float, Pose]] = [
    (0.0, float_pose(0.0)),
    (0.4, LAND_DIP),
    (1.0, STAND),
]
# 手を胸の高さで体の前へ差し出し、剣先を外側の上へ向けて組み上げる。
# 手を体の横に出すと、西向き(試合開始時の向き)では手が体の奥側に回り、剣が頭と髪に隠れた。
# 剣先を真上に向けると、正面から見て剣身が顔に重なる
SUMMON_POSE = Pose(
    lean=-3.0,
    hand_r=(5.0, 9.0, 23.0),
    sword=normalize((0.45, 0.5, 0.74)),
    sword_look="none",
)
# forge の進み具合で、組み上げを始める・終える・白い光が引く割合
FORGE_ASSEMBLE_FROM, FORGE_ASSEMBLE_TO = 0.3, 0.7
FORGE_FLASH_TO = 0.8
FORGE_MOTE_TRAVEL = 0.3  # 粒が飛んでくる時間(forge の進み具合で)
FORGE_MOTE_RADIUS = 14.0  # 粒が飛び始める位置の、届け先からの距離
FORGE_MOTE_COLORS = ["r", "y", "b", "g"]
GOLDEN_ANGLE_DEG = 137.5  # 粒の飛び始める方向を、偏らないように散らす


def forge_motes(body: Body, u: float) -> list[Drawable]:
    """剣を組み上げる虹の粒。柄に1つ、剣身の区切りごとに1つが、それぞれの届け先へ加速しながら飛んでくる。

    届いた瞬間に、その部分(柄と鍔、または剣身の区切り)が現れる。
    """
    fr = body.get_frame()
    span = FORGE_ASSEMBLE_TO - FORGE_ASSEMBLE_FROM
    parts: list[Drawable] = []
    # 0 番は柄(手の位置)、1 番からは剣身の区切りの真ん中
    for i in range(SWORD_GLASS_SEGMENTS + 1):
        if i == 0:
            arrive, along = FORGE_ASSEMBLE_FROM, 0.0
        else:
            arrive = FORGE_ASSEMBLE_FROM + span * i / SWORD_GLASS_SEGMENTS
            along = SWORD_BLADE_START + SWORD_LENGTH * (i - 0.5) / SWORD_GLASS_SEGMENTS
        s = (u - (arrive - FORGE_MOTE_TRAVEL)) / FORGE_MOTE_TRAVEL
        if not 0.0 <= s < 1.0:
            continue
        a = math.radians(i * GOLDEN_ANGLE_DEG)
        start: Vec3 = (
            FORGE_MOTE_RADIUS * math.cos(a),
            FORGE_MOTE_RADIUS * 0.4 * math.sin(2.0 * a),
            FORGE_MOTE_RADIUS * math.sin(a),
        )
        target = blade_point(body, along)
        k = 1.0 - s * s  # 加速しながら近づく
        point = (
            target[0] + start[0] * k,
            target[1] + start[1] * k,
            target[2] + start[2] * k,
        )
        c = FORGE_MOTE_COLORS[i % len(FORGE_MOTE_COLORS)]
        parts.append(
            PointStamp(fr.world(point), [f".{c}.", f"{c}X{c}", f".{c}."], bias=1.0)
        )
    return parts


def forge_pose(u: float) -> Pose:
    if u < FORGE_ASSEMBLE_TO:
        built = max(
            0.0, (u - FORGE_ASSEMBLE_FROM) / (FORGE_ASSEMBLE_TO - FORGE_ASSEMBLE_FROM)
        )
        return replace(SUMMON_POSE, sword_look="glass", sword_built=built)
    if u < FORGE_FLASH_TO:
        return replace(SUMMON_POSE, sword_look="white")
    return replace(SUMMON_POSE, sword_look="steel")


def blade_glint(body: Body, u: float) -> list[Drawable]:
    """黒鉄に変わった剣身を、根元から剣先へ光が走る。"""
    if u < FORGE_FLASH_TO:
        return []
    g = (u - FORGE_FLASH_TO) / (1.0 - FORGE_FLASH_TO)
    point = blade_point(body, SWORD_BLADE_START + SWORD_LENGTH * g)
    return [PointStamp(body.get_frame().world(point), ["X"], bias=2.0)]


IDLE_TIMING = Timing(
    json.loads(
        (Path(__file__).resolve().parent / "animations.json").read_text(
            encoding="utf-8"
        )
    )["boss"]["idle"]
)


def intro_summon(direction: int, frame: int, timing: Timing) -> list[Drawable]:
    phase, u = timing.phase(frame)
    extra: list[Drawable] = []
    if phase == "land":
        pose = blend_keys(LAND_KEYS, u, mix)
    elif phase == "reach":
        pose = blend_keys([(0.0, STAND), (1.0, SUMMON_POSE)], u, mix)
    elif phase == "forge":
        pose = forge_pose(u)
        body = Body(direction, pose)
        extra = forge_motes(body, u) + blade_glint(body, u)
    else:
        settled = idle_pose(0, IDLE_TIMING)
        # 最後のコマは待機の姿勢そのものにする。補間の割合 1 でも浮動小数の誤差で剣の向きがわずかにずれ、
        # 剣の縁の画素が待機の絵と食い違ったため
        if u >= 1.0:
            pose = settled
        else:
            pose = blend_keys(
                [(0.0, replace(SUMMON_POSE, sword_look="steel")), (1.0, settled)], u, mix
            )
    # 揺れもの(光輪・瘴気)の位相は、最後のコマが待機の最初のコマ(位相 0)と同じになるように数える
    frames = timing.frames()
    t = ((frame - (frames - 1)) / IDLE_TIMING.frames()) % 1.0
    return build(direction, pose, t, shadow=False) + extra


ActionFn = Callable[[int, int, Timing], list[Drawable]]
ACTIONS: dict[str, ActionFn] = {
    "idle": idle,
    "move": move,
    "step": step,
    "backstep": back_step,
    "light_attack": light_attack,
    "charge_slash": charge_slash,
    "sweep": sweep,
    "magic_bolt": magic_bolt,
    "hit": hit,
    "phase_change": phase_change,
    "intro_float": intro_float,
    "intro_summon": intro_summon,
}
# 第一形態にしかない演出(形態移行・開始の演出)
FIRST_FORM_ONLY = {"phase_change", "intro_float", "intro_summon"}
# 第二形態の組。同じ動作を、形態の度合いを 1 にして作る
ACTIONS_PHASE2: dict[str, ActionFn] = {
    name: partial(fn, form=1.0)
    for name, fn in ACTIONS.items()
    if name not in FIRST_FORM_ONLY
}
