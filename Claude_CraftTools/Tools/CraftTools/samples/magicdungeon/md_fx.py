"""MagicDungeon のエフェクトの共通部分: 属性の色・エフェクトの定義の形・画面の座標で描く筆(Pen).

色の方針(企画書: 魔法は全20種類で、プレイヤーも敵も同じ魔法を使う。敵の魔法は抽選):
    色はキャラではなく魔法の属性で決める。同じ形の魔法(身体強化の火・風・雷・土)と、
    どの魔法にも使う絵(溜めの光・拾う演出)は、属性のパレットを差し替えて色違いを作る。

座標の方針:
    エフェクトはゲームの床(真上から見た 1:1 の平面)の上に描く。床の x・y はそのまま画面の x・y、
    高さ h は画面の上へずらす。範囲攻撃の円は画面でも円になり、Unity でゲームの当たりの半径に合わせやすい
    (キャラの絵は 20° の見下ろしで足元の影が楕円だが、範囲は床の上の形なので、ここでは傾けない)。
    原点はシートの pivot(足元・着弾点・弾の真下の床)。キャラに付く飾りの輪だけは、キャラの影に合わせて楕円にする。

奥と手前:
    キャラを囲むもの(足元の輪・まわりの粒)は、床で原点より奥(y < 0)を _back、手前を _front の2枚に分ける。
    Unity では _back をキャラより先に、_front を後に描く(一覧の layer)。
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from sprite_api import (
    ANCHOR,
    CanvasSpec,
    CellCanvas,
    Mask,
    MetaValue,
    Point,
    bresenham_line,
    css_to_rgba,
    dither,
    fill_capsule,
    fill_ellipse,
    fill_polygon,
    hash01,
)

# ---- 一覧の layer(キャラとの前後) ----
GROUND = "ground"  # 床に描く(キャラより先)
BACK = "back"  # キャラより先
FRONT = "front"  # キャラより後
CHARACTER = "character"  # キャラと同じく、足元の y で前後を決める(床に落ちている物)
SPLIT = "split"  # 定義だけで使う: 奥(_back)と手前(_front)の2枚に分ける
ALL = "all"  # 筆が奥・手前を選ばずに描く

DIRECTION_STEP_DEG = 45.0  # 8方向の行の角度の刻み(東が 0、画面の時計回り。一覧の rowAngles と同じ)
# 北寄りの3方向(NW・N・NE)。前に出す物(障壁・砂の波)がキャラの奥になる向き
NORTH_ROWS = (5, 6, 7)

Vec = tuple[float, float, float]  # 床の (x, y) と高さ h


# ---- 属性 ----
@dataclass(frozen=True)
class Element:
    """属性の色。芯(白に近い)→ 明 → 中 → 暗 の4段と、形の縁取りに使う濃い色."""

    core: str
    light: str
    mid: str
    deep: str
    ink: str


ELEMENTS: dict[str, Element] = {
    "fire": Element("#fff6d0", "#ffd25a", "#ff8a2a", "#d83a24", "#4a140c"),
    "ice": Element("#ffffff", "#c8f4ff", "#78cff5", "#3a82d8", "#132a52"),
    "wind": Element("#f6fff6", "#c8fadc", "#7ee6a8", "#2fa878", "#0e3a2a"),
    # 雷は黄色の芯に紫の影を合わせる(光の属性の金色と見分けるため)
    "thunder": Element("#ffffff", "#fff38a", "#ffd23a", "#9a6ae8", "#24164a"),
    "earth": Element("#fff0d0", "#e8c48a", "#b88a52", "#7a5432", "#2a1c10"),
    "light": Element("#ffffff", "#fff8d8", "#ffe68a", "#e8b048", "#4a3010"),
    # 闇は暗い床で沈まないよう、明るい紫を中心にする(craft-sprite の落とし穴: 暗い背景の上の暗い色)
    "dark": Element("#f4e8ff", "#cfa8ff", "#9a64ec", "#5a2ea8", "#180a30"),
    # 毒は黄緑に紫の影(毒々しさ。風の緑と見分ける)
    "poison": Element("#f8ffe0", "#d2f070", "#8cc83c", "#7a40b0", "#200c2c"),
    "arcane": Element("#ffffff", "#e4f2ff", "#a8d0ff", "#6a88e0", "#151c48"),
}

# 属性に関係なく使う色(煙・影・岩・白)
SHARED_COLORS: dict[str, str] = {
    "X": "#ffffff",
    "s": "rgba(10,6,20,0.3)",  # 床に落ちる影
    # 煙は暗い床で沈まないよう、床より明るい灰色にする(craft-sprite の落とし穴: 暗い背景の上の暗い色)
    "k": "rgba(168,158,176,0.55)",  # 煙
    "q": "rgba(168,158,176,0.3)",  # 薄い煙
    "R": "#8a7868",  # 岩
    "r": "#5c4c44",  # 岩の影
    "Rl": "#b8a490",  # 岩の明るい縁
}

HALO_ALPHA = 0.6
FAINT_ALPHA = 0.35
GLOW_ALPHA = 0.2
SHADE_ALPHA = 0.45


def rgba(css: str, alpha: float) -> str:
    r, g, b, _a = css_to_rgba(css)
    return f"rgba({r},{g},{b},{alpha})"


# 企画書の魔法(全20種類)と属性。名前は出力先のフォルダ名・Unity で引く名前
SPELLS: dict[str, str] = {
    "Fireball": "fire",  # ファイアボール
    "IceLance": "ice",  # アイスランス
    "Kamaitachi": "wind",  # カマイタチ
    "Electric": "thunder",  # エレクトリック
    "SandWave": "earth",  # サンドウェーブ
    "BuffFire": "fire",  # 身体強化・火
    "BuffWind": "wind",  # 身体強化・風
    "BuffThunder": "thunder",  # 身体強化・雷
    "Heal": "light",  # ヒール
    "ChainLightning": "thunder",  # チェインライトニング
    "HolyArrow": "light",  # ホーリーアロー
    "Meteor": "fire",  # メテオ
    "FrostNova": "ice",  # フロストノヴァ
    "Gravity": "dark",  # グラビティ
    "PoisonMist": "poison",  # ポイズンミスト
    "EarthWall": "earth",  # アースウォール
    "Reflect": "arcane",  # リフレクト
    "BuffEarth": "earth",  # 身体強化・土
    "Blink": "arcane",  # ブリンク
    "Drain": "dark",  # ドレイン
}


def element_palette(element: str) -> dict[str, str]:
    return palette_of(ELEMENTS[element])


def palette_of(el: Element) -> dict[str, str]:
    """色のパレット。色キーはどの属性でも同じなので、同じ描き方のまま色だけ変わる.

    W 芯 / L 明 / M 中 / D 暗 / I 縁取り / h 明の半透明 / f 中の半透明 / g 床の淡い光 / e 暗の半透明
    """
    return {
        "W": el.core,
        "L": el.light,
        "M": el.mid,
        "D": el.deep,
        "I": el.ink,
        "h": rgba(el.light, HALO_ALPHA),
        "f": rgba(el.mid, FAINT_ALPHA),
        "g": rgba(el.mid, GLOW_ALPHA),
        "e": rgba(el.deep, SHADE_ALPHA),
        **SHARED_COLORS,
    }


def translucent_keys(palette: dict[str, str]) -> frozenset[str]:
    """重ね塗り(下が透ける)で描く色キー。パレットで rgba と書いたもの."""
    return frozenset(key for key, value in palette.items() if value.startswith("rgba"))


# ---- エフェクトの定義 ----
Paint = Callable[["Pen", "FxTime"], None]


@dataclass(frozen=True)
class FxTime:
    """描くコマの時間.

    t は最初のコマで 0、最後のコマで 1 の手前(ループもそうでないものも同じ)。消えていくエフェクトを t で間引くと、
    最後のコマに少しだけ残る(消えきった空のコマは検査で不合格になり、消えた瞬間もゲームで読めない)。
    最後のコマで形が決まりきる必要があるもの(隕石が床に届く・柱が立ちきる)は end を使う。
    """

    frame: int
    count: int

    @property
    def t(self) -> float:
        return self.frame / self.count

    @property
    def end(self) -> float:
        """最後のコマで 1."""
        return (self.frame + 1) / self.count


@dataclass(frozen=True)
class Effect:
    """書き出すエフェクト1つ(layer が SPLIT なら奥と手前の2枚になる)."""

    name: str  # 出力先からの相対パス
    group: str  # 一覧の組
    timing: str  # md_animations.json の effects の項目
    canvas: CanvasSpec
    paint: Paint
    palette: dict[str, str]
    layer: str = FRONT
    back_rows: tuple[int, ...] = ()  # 手前(front)のシートのうち、キャラより奥に描く向き(行)
    meta: dict[str, MetaValue] = field(default_factory=dict)
    allow_edge: str = ""


def fx_canvas(width: int, height: int, pivot: tuple[int, int], directions: int = 1, scale: float = 1.0) -> CanvasSpec:
    """pivot(コマの左上が原点の画素)を原点にして描くキャンバス。描く座標の原点 ANCHOR が pivot に来る.

    scale はキャラの大きさに合わせて描くエフェクト(BODY_SCALES)用。大きさと pivot を同じ割合で広げる。
    """
    width, height = round(width * scale), round(height * scale)
    pivot = (round(pivot[0] * scale), round(pivot[1] * scale))
    offset = (pivot[0] - round(ANCHOR[0]), pivot[1] - round(ANCHOR[1]))
    return CanvasSpec(width, height, offset, directions, fill_to_canvas=True)


# ---- キャラに付くエフェクトの大きさ ----
CHEST_HEIGHT = 18.0  # 人間大のキャラ(倍率 1)の胸の高さ。光が集まる・吸い込まれる先
RING_RATIO = 0.45  # キャラに付く飾りの輪のつぶれ方(キャラの足元の影に合わせる)
# キャラに付くエフェクト(身体強化・凍結など)を描き分ける体の倍率と、シート名の末尾。
# 元の作品のボス(体の倍率 1.45〜1.55。この手本には入れていない)も抽選・固定の魔法で身体強化や回復を使い、
# プレイヤーの凍結を受けるので、人間大の絵を拡大せずに大きい版を描く(拡大するとドットの粒がそろわない)
BODY_SCALES: dict[str, float] = {"": 1.0, "_large": 1.5}


# ---- 筆 ----
KeyFn = Callable[[int, int], str | None]
Key = str | KeyFn


def faded(key: str, amount: float, seed: int = 0) -> KeyFn:
    """amount(0〜1)の割合で網目状に間引く色。消えていく光・煙に使う(半透明を重ねるより形が残る)."""
    return lambda x, y: None if dither(x + seed, y + seed, amount) else key


def by_angle(keys: Callable[[float], str | None]) -> Callable[[int, int, float], str | None]:
    return lambda _x, _y, deg: keys(deg)


GLOW_LAYERS = ((1.0, "f"), (0.75, "h"), (0.52, "M"), (0.34, "L"), (0.17, "W"))  # 外 → 芯
GLOW_CORE_MIN = 0.6  # 小さな光でも芯が消えないよう、芯の半径の下限


class Pen:
    """床の座標(原点 = pivot、x 右・y 下)と高さで描く筆。向き(行)と、奥・手前のどちらを描くかを持つ."""

    def __init__(self, cv: CellCanvas, direction: int, side: str, translucent: frozenset[str]) -> None:
        self.cv = cv
        a = math.radians(direction * DIRECTION_STEP_DEG)
        self.fwd = (math.cos(a), math.sin(a))
        self.right = (-math.sin(a), math.cos(a))
        self.side = side
        self._translucent = translucent
        self._bounds = cv.bounds()

    # -- 座標 --
    def along(self, d: float, s: float = 0.0, h: float = 0.0) -> Vec:
        """向きに沿って d 前・s 右の床の点(高さ h)."""
        return (self.fwd[0] * d + self.right[0] * s, self.fwd[1] * d + self.right[1] * s, h)

    @staticmethod
    def screen(p: Vec) -> Point:
        x, y, h = p
        return (ANCHOR[0] + x, ANCHOR[1] + y - h)

    def keeps(self, ground_y: float) -> bool:
        if self.side == BACK:
            return ground_y < 0.0
        if self.side == FRONT:
            return ground_y >= 0.0
        return True

    # -- 塗る --
    def fill(self, mask: Mask, key: Key, ground_y: float | None = None) -> None:
        """マスク(描く座標)を塗る。ground_y を省くと床に貼った形とみなし、画素ごとに奥・手前を分ける."""
        if ground_y is not None and not self.keeps(ground_y):
            return
        fn: KeyFn = key if callable(key) else (lambda _x, _y, key=key: key)
        clear: dict[tuple[int, int], str] = {}
        for x, y in mask:
            if ground_y is None and not self.keeps(y + 0.5 - ANCHOR[1]):
                continue
            k = fn(x, y)
            if k is None:
                continue
            if k in self._translucent:
                clear[(x, y)] = k
            else:
                self.cv.put(x, y, k)
        if clear:
            self.cv.blend(set(clear), lambda x, y: clear[(x, y)])

    def disc(self, p: Vec, r: float, key: Key, ry: float | None = None, raised: bool | None = None) -> None:
        """円(床の上なら床に貼る。高さがあれば浮いた円で、奥・手前は真下の床で決める)."""
        if r <= 0.0:
            return
        sx, sy = self.screen(p)
        mask = fill_ellipse(sx, sy, r, r if ry is None else ry, self._bounds)
        is_raised = p[2] != 0.0 if raised is None else raised
        self.fill(mask, key, p[1] if is_raised else None)

    def soft_disc(self, p: Vec, r: float, key: str, solid: float = 0.4, ry: float | None = None) -> None:
        """縁ほど網目状に間引く円(煙・霧)。中心から solid の割合までは詰めて塗る(玉に見えないよう縁をぼかす)."""
        if r <= 0.0:
            return
        sx, sy = self.screen(p)
        ry_ = r if ry is None else ry

        def soft(x: int, y: int) -> str | None:
            d = math.hypot((x + 0.5 - sx) / r, (y + 0.5 - sy) / ry_)
            thin = max(0.0, (d - solid) / (1.0 - solid))
            return None if dither(x, y, thin) else key

        self.fill(fill_ellipse(sx, sy, r, ry_, self._bounds), soft, p[1] if p[2] != 0.0 else None)

    def ring(self, p: Vec, r: float, width: float, key: str | Callable[[int, int, float], str | None], ratio: float = 1.0) -> None:
        """床の輪(ratio で縦につぶす)。key は色か、(x, y, 角度[度]) → 色。角度は東が 0 で時計回り."""
        if r <= 0.0 or width <= 0.0:
            return
        sx, sy = self.screen(p)
        reach = r + width
        fn = key if callable(key) else (lambda _x, _y, _d, key=key: key)
        pixels: dict[tuple[int, int], str] = {}
        for y in range(math.floor(sy - reach * ratio) - 1, math.ceil(sy + reach * ratio) + 2):
            for x in range(math.floor(sx - reach) - 1, math.ceil(sx + reach) + 2):
                dx, dy = x + 0.5 - sx, (y + 0.5 - sy) / ratio
                if abs(math.hypot(dx, dy) - r) <= width / 2:
                    k = fn(x, y, math.degrees(math.atan2(dy, dx)) % 360.0)
                    if k is not None:
                        pixels[(x, y)] = k
        flat = p[2] == 0.0
        self.fill(set(pixels), lambda x, y: pixels[(x, y)], None if flat else p[1])

    def capsule(self, p0: Vec, p1: Vec, r0: float, r1: float, key: Key, ground_y: float | None = None) -> None:
        mask = fill_capsule(self.screen(p0), self.screen(p1), r0, r1, self._bounds)
        self.fill(mask, key, (p0[1] + p1[1]) / 2 if ground_y is None else ground_y)

    def poly(self, points: list[Vec], key: Key, ground_y: float | None = None, flat: bool = False) -> None:
        mask = fill_polygon([self.screen(p) for p in points], self._bounds)
        gy = None if flat else (sum(p[1] for p in points) / len(points) if ground_y is None else ground_y)
        self.fill(mask, key, gy)

    def solid(self, points: list[Vec], fill: str, shade: str | None, outline: str | None, light: str | None = None, ground_y: float | None = None) -> None:
        """縁取りした不透明の形(氷・岩・矢じり)。光は左上から."""
        gy = sum(p[1] for p in points) / len(points) if ground_y is None else ground_y
        if not self.keeps(gy):
            return
        self.cv.part(fill_polygon([self.screen(p) for p in points], self._bounds), fill, shade, outline, light)

    def line(self, p0: Vec, p1: Vec, key: Key, ground_y: float | None = None) -> None:
        (x0, y0), (x1, y1) = self.screen(p0), self.screen(p1)
        pts = set(bresenham_line((math.floor(x0), math.floor(y0)), (math.floor(x1), math.floor(y1))))
        self.fill(pts, key, (p0[1] + p1[1]) / 2 if ground_y is None else ground_y)

    def dot(self, p: Vec, key: Key, ground_y: float | None = None) -> None:
        sx, sy = self.screen(p)
        self.fill({(math.floor(sx), math.floor(sy))}, key, p[1] if ground_y is None else ground_y)

    def glow(self, p: Vec, r: float, ground_y: float | None = None, layers: tuple[tuple[float, str], ...] = GLOW_LAYERS) -> None:
        """光の玉: 半透明の外側から芯へ重ねる(閃きは面で塗らず、芯を明るくする: craft-sprite の落とし穴)."""
        gy = p[1] if ground_y is None else ground_y
        sx, sy = self.screen(p)
        for rate, key in layers:
            radius = max(GLOW_CORE_MIN, r * rate) if key == layers[-1][1] else r * rate
            if radius <= 0.0:
                continue
            self.fill(fill_ellipse(sx, sy, radius, radius, self._bounds), key, gy)

    def sparkle(self, p: Vec, size: float, ray: str = "L", core: str = "W", ground_y: float | None = None) -> None:
        """十字の閃き(芯 + 4本の筋)."""
        gy = p[1] if ground_y is None else ground_y
        sx, sy = self.screen(p)
        cx, cy = math.floor(sx), math.floor(sy)
        reach = round(size)
        pixels = {(cx + d * ux, cy + d * uy) for d in range(1, reach + 1) for ux, uy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
        self.fill(pixels, ray, gy)
        self.fill({(cx, cy)}, core, gy)

    def zigzag(self, p0: Vec, p1: Vec, segments: int, amp: float, seed: int, key: Key, ground_y: float | None = None) -> list[Vec]:
        """ぎざぎざの線(稲妻)。途中の点を線に直角な向きへ決まった揺らぎでずらす。描いた点の並びを返す."""
        dx, dy = self.screen(p1)[0] - self.screen(p0)[0], self.screen(p1)[1] - self.screen(p0)[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        pts: list[Vec] = []
        for i in range(segments + 1):
            k = i / segments
            base = tuple(a + (b - a) * k for a, b in zip(p0, p1))
            off = 0.0 if i in (0, segments) else (hash01(i, seed) * 2.0 - 1.0) * amp
            # 画面の直角の向き(nx, ny)にずらす: 床の x・y にそのまま足す
            pts.append((base[0] + nx * off, base[1] + ny * off, base[2]))
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, key, ground_y)
        return pts


# ---- 動きの補助 ----
def pulse(t: float, cycles: float = 1.0) -> float:
    """ループ1周で cycles 回、0〜1 を行き来する."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * cycles * t)


def window(t: float, start: float, end: float) -> float:
    """t が start〜end の間で 0 → 1、外では 0 か 1 に止まる."""
    if end <= start:
        return 1.0 if t >= end else 0.0
    return min(1.0, max(0.0, (t - start) / (end - start)))


def jitter(a: int, b: int, seed: int, amount: float) -> float:
    """決まった揺らぎ(-amount〜amount)."""
    return (hash01(a, b, seed) * 2.0 - 1.0) * amount
