"""顔テクスチャを手続き的に描く。

出典: SOLDUSK / PandoraJack の face_tex.py(2作品で同一)。2026-10-07 に移植。描画は元のまま。

**bpy は使わない。** numpy の配列を返すだけなので、描いた結果を数値で検証できる。
Blender への流し込みと PNG 保存は character/build.py が行う。
numpy が要るので、動かすのは Tools/CraftTools/.venv の Python か Blender の Python(3.4.1 は numpy 1.22 を同梱)。

## 色空間の注意
色は **sRGB のまま**扱う。`bpy.data.images.new()` が作るのはバイト画像で、
`image.pixels` へ書いた値は変換を経ずにそのまま PNG のバイトになる。
ここでリニアに変換すると二重変換で暗く濁る。

## 出力する2枚
| 画像 | 中身 |
|---|---|
| BaseColor | 顔の絵。肌は白(マテリアルの色を掛けて肌色にする) |
| Mask | R=肌マスク / G=虹彩マスク。色を後から連続に変えるために使う |

マスクを別画像にしているのは、BaseColor の A を不透明のまま残したいため。
A をマスクに使うと、透過として解釈する経路(プレビュー・他ツール)で絵が崩れる。
"""

from __future__ import annotations

import math

import numpy as np

from character.face_spec import AA, COLOR, TEX_SIZE


def _smooth_step(a_edge0, a_edge1, a_value):
    """a_edge0 → a_edge1 の範囲で 0 → 1 に滑らかに遷移させる。

    **a_edge1 < a_edge0(降順)も許す。** マスクの内側を1にしたいとき
    `_smooth_step(r + にじみ, r - にじみ, 距離)` と書けるようにするため。

    ゼロ除算対策で分母をクランプするときは**符号を保つ**。
    `max(denom, 1e-9)` と書くと降順のとき分母が 1e-9 に潰れ、
    常に0を返すようになる(前作で実際に踏んだ。エラーも警告も出ないので発見が遅れる)。
    """
    denom = np.asarray(a_edge1, dtype=np.float32) - np.asarray(a_edge0, dtype=np.float32)
    denom = np.where(np.abs(denom) < 1.0e-9, 1.0e-9, denom)
    t = np.clip((a_value - a_edge0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class FaceCanvas:
    """顔の描画先。

    座標は**頭に対する割合**で受け取る(face_spec の座標系)。
      x … 0 が中心、±0.5 が頭の左右端
      z … 0 があご先、1.0 が頭頂
    """

    def __init__(self, a_size: int = TEX_SIZE):
        self._size = a_size

        # 各テクセルの中心が対応する (x, z) のグリッド。
        # v=0 を z=0(あご)にしたいので、行は下から上へ並べる
        u = (np.arange(a_size, dtype=np.float32) + 0.5) / a_size
        v = (np.arange(a_size, dtype=np.float32) + 0.5) / a_size
        self._gx = (u - 0.5)[None, :].repeat(a_size, axis=0)
        self._gz = v[:, None].repeat(a_size, axis=1)

        self._rgb = np.empty((a_size, a_size, 3), dtype=np.float32)
        self._rgb[:, :] = np.array(COLOR["skin"], dtype=np.float32)

        # R=肌マスク(1=肌) / G=虹彩マスク。肌は初期値1
        self._mask = np.zeros((a_size, a_size, 3), dtype=np.float32)
        self._mask[:, :, 0] = 1.0

    # -- 範囲の絞り込み ---------------------------------------------------

    def _bounds(self, a_x0, a_x1, a_z0, a_z1, a_margin):
        """描画範囲をテクセルのスライスに落とす。全画素を舐めないための最適化。"""
        size = self._size
        c0 = max(0, int(math.floor((a_x0 - a_margin + 0.5) * size)) - 1)
        c1 = min(size, int(math.ceil((a_x1 + a_margin + 0.5) * size)) + 1)
        r0 = max(0, int(math.floor((a_z0 - a_margin) * size)) - 1)
        r1 = min(size, int(math.ceil((a_z1 + a_margin) * size)) + 1)

        if c0 >= c1 or r0 >= r1:
            return None

        return (slice(r0, r1), slice(c0, c1))

    # -- マスクを作る -----------------------------------------------------

    def ellipse(self, a_cx, a_cz, a_rx, a_rz, a_power=2.0, a_angle=0.0):
        """超楕円のマスク。a_power=2 で楕円、大きいほど角丸の矩形に近づく。

        a_angle(ラジアン)で傾けられる。つり目・たれ目は**目の形ごと傾ける**。
        まつ毛だけ傾けると、白目が水平のまま残って線が目を横切る。
        """
        # 回転させるぶん、囲む範囲は大きめに取る
        reach = max(a_rx, a_rz)
        sl = self._bounds(a_cx - reach, a_cx + reach, a_cz - reach, a_cz + reach, AA * 3.0)
        if sl is None:
            return None

        px = self._gx[sl] - a_cx
        pz = self._gz[sl] - a_cz

        if a_angle != 0.0:
            cos_a = math.cos(a_angle)
            sin_a = math.sin(a_angle)
            px, pz = px * cos_a + pz * sin_a, -px * sin_a + pz * cos_a

        dx = np.abs(px / max(a_rx, 1.0e-9))
        dz = np.abs(pz / max(a_rz, 1.0e-9))
        d = (dx ** a_power + dz ** a_power) ** (1.0 / a_power)

        # にじみ幅を正規化空間に換算する
        e = AA / max(min(a_rx, a_rz), 1.0e-9)
        return sl, _smooth_step(1.0 + e, 1.0 - e, d)

    def soft_ellipse(self, a_cx, a_cz, a_rx, a_rz, a_power=2.0, a_core=0.30):
        """中心が濃く、縁へ向かって滑らかに消えるマスク。**影に使う。**

        `ellipse` は縁が立っているので、髭や頬の影に使うと
        「貼り付けた塊」に見える。影は輪郭を持たない。

        a_core は、濃さが 1 のまま保たれる半径の割合。
        """
        reach = max(a_rx, a_rz)
        sl = self._bounds(a_cx - reach, a_cx + reach, a_cz - reach, a_cz + reach, 0.0)
        if sl is None:
            return None

        dx = np.abs((self._gx[sl] - a_cx) / max(a_rx, 1.0e-9))
        dz = np.abs((self._gz[sl] - a_cz) / max(a_rz, 1.0e-9))
        d = (dx ** a_power + dz ** a_power) ** (1.0 / a_power)

        # 降順で渡す(d=1 で 0、d=core で 1)
        return sl, _smooth_step(1.0, a_core, d)

    def stroke(self, a_points, a_widths):
        """可変幅の折れ線を塗るマスク。a_widths は各点での半幅。"""
        xs = [p[0] for p in a_points]
        zs = [p[1] for p in a_points]
        sl = self._bounds(min(xs), max(xs), min(zs), max(zs), max(a_widths) + AA * 3.0)
        if sl is None:
            return None

        gx = self._gx[sl]
        gz = self._gz[sl]
        acc = np.zeros(gx.shape, dtype=np.float32)

        for i in range(len(a_points) - 1):
            x0, z0 = a_points[i]
            x1, z1 = a_points[i + 1]
            ex, ez = x1 - x0, z1 - z0
            length2 = ex * ex + ez * ez
            if length2 < 1.0e-12:
                continue

            # 線分上の最近点(0〜1にクランプ)
            t = np.clip(((gx - x0) * ex + (gz - z0) * ez) / length2, 0.0, 1.0)
            dx = gx - (x0 + t * ex)
            dz = gz - (z0 + t * ez)
            dist = np.sqrt(dx * dx + dz * dz)
            w = a_widths[i] + (a_widths[i + 1] - a_widths[i]) * t
            acc = np.maximum(acc, _smooth_step(w + AA, w - AA, dist))

        return sl, acc

    def band(self, a_x0, a_x1, a_top, a_bottom):
        """x ごとに上端と下端を決めた帯のマスク。a_top・a_bottom は x の配列から z の配列を返す関数.

        開いた口のように、上下の縁を別々の曲線で決めたい形に使う。上端が下端より下になる所は塗らない。
        """
        xs = np.linspace(a_x0, a_x1, 32, dtype=np.float32)
        z0 = float(np.min(a_bottom(xs)))
        z1 = float(np.max(a_top(xs)))
        sl = self._bounds(a_x0, a_x1, z0, z1, AA * 3.0)
        if sl is None:
            return None

        gx = self._gx[sl]
        gz = self._gz[sl]
        inside_x = (gx >= a_x0) & (gx <= a_x1)
        clamped = np.clip(gx, a_x0, a_x1)
        top = a_top(clamped)
        bottom = a_bottom(clamped)
        value = _smooth_step(top + AA, top - AA, gz) * _smooth_step(bottom - AA, bottom + AA, gz)
        return sl, np.where(inside_x & (top > bottom), value, 0.0).astype(np.float32)

    @staticmethod
    def intersect(a_mask1, a_mask2):
        """2つのマスクの共通部分。範囲は重なった部分に合わせる。"""
        if a_mask1 is None or a_mask2 is None:
            return None

        (r1, c1), v1 = a_mask1
        (r2, c2), v2 = a_mask2
        rs = slice(max(r1.start, r2.start), min(r1.stop, r2.stop))
        cs = slice(max(c1.start, c2.start), min(c1.stop, c2.stop))
        if rs.start >= rs.stop or cs.start >= cs.stop:
            return None

        sub1 = v1[rs.start - r1.start:rs.stop - r1.start,
                  cs.start - c1.start:cs.stop - c1.start]
        sub2 = v2[rs.start - r2.start:rs.stop - r2.start,
                  cs.start - c2.start:cs.stop - c2.start]
        return (rs, cs), sub1 * sub2

    # -- 塗る -------------------------------------------------------------

    def paint(self, a_mask, a_color, a_opacity=1.0, a_skin=False):
        """マスクの形に単色を乗せる。

        a_skin が False の箇所は「肌ではない」ので、肌マスクを下げる。
        肌マスクが下がった画素は、マテリアル側で肌色を掛けられなくなる
        (まつ毛や白目が肌色に染まるのを防ぐ)。
        """
        if a_mask is None:
            return

        sl, value = a_mask
        alpha = (value * a_opacity)[:, :, None]
        col = np.array(a_color, dtype=np.float32)
        self._rgb[sl] = self._rgb[sl] * (1.0 - alpha) + col * alpha

        if not a_skin:
            self._mask[sl][:, :, 0] *= (1.0 - alpha[:, :, 0])

    def paint_gradient(self, a_mask, a_bottom, a_top, a_z0, a_z1, a_skin=False):
        """マスクの形に、z方向のグラデーションを乗せる。虹彩に使う。"""
        if a_mask is None:
            return

        sl, value = a_mask
        t = np.clip((self._gz[sl] - a_z0) / max(a_z1 - a_z0, 1.0e-9), 0.0, 1.0)[:, :, None]
        col = (np.array(a_bottom, dtype=np.float32) * (1.0 - t)
               + np.array(a_top, dtype=np.float32) * t)
        alpha = value[:, :, None]
        self._rgb[sl] = self._rgb[sl] * (1.0 - alpha) + col * alpha

        if not a_skin:
            self._mask[sl][:, :, 0] *= (1.0 - alpha[:, :, 0])

    def multiply(self, a_mask, a_color, a_opacity=1.0):
        """マスクの形に色を乗算する。頬の赤みに使う(肌のままなのでマスクは触らない)。"""
        if a_mask is None:
            return

        sl, value = a_mask
        alpha = (value * a_opacity)[:, :, None]
        col = np.array(a_color, dtype=np.float32)
        self._rgb[sl] = self._rgb[sl] * (1.0 - alpha + alpha * col)

    def mark_iris(self, a_mask):
        """虹彩マスク(G)を立てる。色を後から連続に変えるための目印。"""
        if a_mask is None:
            return

        sl, value = a_mask
        self._mask[sl][:, :, 1] = np.maximum(self._mask[sl][:, :, 1], value)

    def clear_iris(self, a_mask):
        """虹彩マスクを下げる。

        ハイライトに使う。ハイライトまで虹彩に含めると、
        **目の色を変えたときに光まで色が付いて**濁って見える。
        """
        if a_mask is None:
            return

        sl, value = a_mask
        self._mask[sl][:, :, 1] *= (1.0 - value)

    # -- 取り出し ---------------------------------------------------------

    def base_color_rgba(self) -> np.ndarray:
        """BaseColor を (H, W, 4) で返す。A は常に 1(不透明)。"""
        rgba = np.ones((self._size, self._size, 4), dtype=np.float32)
        rgba[:, :, :3] = np.clip(self._rgb, 0.0, 1.0)
        return rgba

    def mask_rgba(self) -> np.ndarray:
        """マスクを (H, W, 4) で返す。R=肌 / G=虹彩。"""
        rgba = np.ones((self._size, self._size, 4), dtype=np.float32)
        rgba[:, :, :3] = np.clip(self._mask, 0.0, 1.0)
        return rgba


# ----------------------------------------------------------------------
# 顔のパーツ
# ----------------------------------------------------------------------

def _eye_center(p: dict[str, float], a_side: float) -> tuple[float, float]:
    """片目の中心。a_side は +1 がキャラクターから見て左(画面の右)。"""
    return (a_side * p["eye_x"], p["eye_z"])


def _eye_angle(p: dict[str, float], a_side: float) -> float:
    """目の傾き(ラジアン)。正でつり目(目尻が上がる)。

    左右で符号を反転させないと、両目が同じ向きに傾いて顔が歪む。
    """
    return math.radians(p["eye_tilt_deg"]) * a_side


def _upper_lid_points(p, a_cx, a_cz, a_side, a_samples=24):
    """上まぶたの縁をなぞる点列。まつ毛をこの縁に沿わせる。

    目の開口部と**同じ傾き**で回す。ここだけ別扱いにすると線が白目を横切る。
    """
    hw = p["eye_hw"]
    hh = p["eye_hh"]
    power = p["eye_power"]
    angle = _eye_angle(p, a_side)
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)

    points = []
    for i in range(a_samples + 1):
        t = -1.0 + 2.0 * i / a_samples
        # 超楕円 |t|^n + |s|^n = 1 を s について解く
        s = max(0.0, 1.0 - abs(t) ** power) ** (1.0 / power)
        lx = hw * t
        lz = hh * s - hh * p["eye_drop"] * (1.0 - t * t)
        points.append((a_cx + lx * cos_a - lz * sin_a,
                       a_cz + lx * sin_a + lz * cos_a))

    return points


def _draw_closed_eye(canvas: FaceCanvas, p: dict[str, float], a_side: float) -> None:
    """閉じた目。開いた目の代わりに、目の幅いっぱいの弧を1本描く(反りの向きで笑い ∩ / 穏やか ∪ を分ける)."""
    cx, cz = _eye_center(p, a_side)
    hw = p["eye_hw"]
    rise = p["closed_arch"] * p["eye_hh"]
    angle = _eye_angle(p, a_side)
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)

    points = []
    widths = []
    samples = 16
    for i in range(samples + 1):
        t = -1.0 + 2.0 * i / samples
        lx = hw * t
        # 弧の高さの中ほどを目の中心に合わせる(反りを強くしても目の位置がずれないように)
        lz = rise * (1.0 - t * t) - rise * 0.5
        points.append((cx + lx * cos_a - lz * sin_a, cz + lx * sin_a + lz * cos_a))
        # 中央を太く、両端を細く(端で筆を抜いたように見せる)
        widths.append(p["lash_thick"] * (1.25 - 0.65 * abs(t)))

    canvas.paint(canvas.stroke(points, widths), COLOR["lash"])


def _draw_eye(canvas: FaceCanvas, p: dict[str, float], a_side: float) -> None:
    """片目を描く。"""
    if p["eye_closed"] >= 0.5:
        _draw_closed_eye(canvas, p, a_side)
        return

    cx, cz = _eye_center(p, a_side)
    hw = p["eye_hw"]
    hh = p["eye_hh"]
    angle = _eye_angle(p, a_side)

    # 目の開口部。つり目/たれ目のぶんだけ**形ごと**傾ける
    aperture = canvas.ellipse(cx, cz, hw, hh, p["eye_power"], angle)

    # --- 白目 ---
    canvas.paint(aperture, COLOR["sclera"])

    # --- 虹彩 ---
    # 視線(gaze)は両目で同じ向きにずらす。目ごとに逆へずらすと寄り目・離れ目になる
    iris_r = hh * p["iris_r"]
    iris_cx = cx + hh * p["gaze_x"]
    iris_cz = cz - hh * p["iris_drop"] + hh * p["gaze_z"]
    iris = canvas.intersect(canvas.ellipse(iris_cx, iris_cz, iris_r, iris_r), aperture)
    canvas.paint_gradient(
        iris, COLOR["iris_deep"], COLOR["iris"], iris_cz - iris_r, iris_cz + iris_r)
    canvas.mark_iris(iris)

    # --- 瞳孔 ---
    pupil_r = iris_r * p["pupil_r"]
    pupil = canvas.intersect(canvas.ellipse(iris_cx, iris_cz, pupil_r, pupil_r), aperture)
    canvas.paint(pupil, COLOR["pupil"])

    # --- ハイライト ---
    # 左右で同じ側に入れる。目ごとに向きを変えると寄り目に見える
    high_r = iris_r * p["highlight_r"]
    high = canvas.intersect(
        canvas.ellipse(iris_cx - iris_r * 0.34, iris_cz + iris_r * 0.40, high_r, high_r),
        aperture)
    canvas.paint(high, COLOR["highlight"])
    canvas.clear_iris(high)

    # --- まつ毛(上まぶたの縁) ---
    # 目尻に向かって太らせると、線1本でも表情が出る
    lid = _upper_lid_points(p, cx, cz, a_side)
    thick = p["lash_thick"]
    widths = []
    for i, _ in enumerate(lid):
        t = -1.0 + 2.0 * i / (len(lid) - 1)
        outer = max(0.0, t * a_side)   # 目尻側だけ 0→1
        widths.append(thick * (1.0 + (p["lash_outer"] - 1.0) * outer))

    canvas.paint(canvas.stroke(lid, widths), COLOR["lash"])


def _draw_brow(canvas: FaceCanvas, p: dict[str, float], a_side: float) -> None:
    """片方の眉を描く。太さ 0 なら描かない(眉を立体の部品で付ける人物の表情で、テクスチャの眉がはみ出さないように)."""
    if p["brow_thick"] <= 0.0:
        return

    cx = a_side * p["brow_x"]
    cz = p["brow_z"]
    hw = p["brow_hw"]
    tilt = p["brow_tilt"]
    arch = p["brow_arch"]

    points = []
    widths = []
    samples = 10
    for i in range(samples + 1):
        t = -1.0 + 2.0 * i / samples
        inner = -t * a_side          # 内側で +1、外側で -1
        # tilt が正で**内側が下がる**(怒り顔)。符号を間違えると困り顔になる
        z = cz + arch * (1.0 - t * t) - tilt * inner * 0.5
        points.append((cx + hw * t, z))
        # 内側を太く、外側を細く
        widths.append(p["brow_thick"] * (1.0 + 0.35 * inner))

    canvas.paint(canvas.stroke(points, widths), COLOR["brow"])


def _draw_mouth(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """口を描く。口角の上下だけで印象が大きく変わる。"""
    if p["mouth_open"] > 0.0:
        _draw_open_mouth(canvas, p)
        return

    hw = p["mouth_hw"]
    cz = p["mouth_z"]
    curve = p["mouth_curve"]

    points = []
    widths = []
    samples = 12
    for i in range(samples + 1):
        t = -1.0 + 2.0 * i / samples
        # 中央が下がり、口角が上がる弧(curve が正のとき)
        z = cz + curve * (t * t - 0.25)
        points.append((hw * t, z))
        widths.append(p["mouth_thick"] * (1.0 - 0.45 * abs(t)))

    canvas.paint(canvas.stroke(points, widths), COLOR["mouth"])


def _draw_open_mouth(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """開いた口。上の縁は閉じた口の線(口角の反りを保つ)、下の縁は mouth_open だけ下へ膨らませる.

    縁取り(口の線の色)を一回り大きく塗ってから、内側を口の中の色で塗り、舌を下側に置く。
    """
    hw = p["mouth_hw"]
    cz = p["mouth_z"]
    curve = p["mouth_curve"]
    depth = p["mouth_open"]
    upper = p["mouth_open_upper"] * depth
    rim = p["mouth_thick"] * 0.7

    def shape(a_shrink: float):
        half = max(hw - a_shrink, 1.0e-6)

        def bulge(xs):
            t = np.clip(xs / half, -1.0, 1.0)
            return np.sqrt(np.maximum(1.0 - t * t, 0.0))

        def line(xs):
            t = np.clip(xs / hw, -1.0, 1.0)
            return cz + curve * (t * t - 0.25)

        return canvas.band(-half, half,
                           lambda xs: line(xs) + upper * bulge(xs) - a_shrink * bulge(xs),
                           lambda xs: line(xs) - depth * bulge(xs) + a_shrink * bulge(xs))

    canvas.paint(shape(0.0), COLOR["mouth"])
    inside = shape(rim)
    canvas.paint(inside, COLOR["mouth_inside"])
    bottom = cz - 0.25 * curve - depth
    tongue = canvas.ellipse(0.0, bottom + depth * 0.18, hw * 0.55, depth * 0.38)
    canvas.paint(canvas.intersect(tongue, inside), COLOR["tongue"])


def _draw_sweat(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """こめかみの汗のしずく(焦り・やれやれ)。下が丸く、上へ尖る."""
    if p["sweat_strength"] <= 0.0:
        return

    x, z, r = p["sweat_x"], p["sweat_z"], p["sweat_r"]
    tip = z + r * 2.3
    for grow, color in ((r * 0.22, COLOR["sweat_rim"]), (0.0, COLOR["sweat"])):
        drop = canvas.ellipse(x, z, r + grow, r + grow)
        canvas.paint(drop, color, p["sweat_strength"])
        canvas.paint(canvas.stroke([(x, z), (x, tip + grow)], [r + grow, grow * 0.5 + 0.002]),
                     color, p["sweat_strength"])
    canvas.paint(canvas.ellipse(x - r * 0.35, z + r * 0.15, r * 0.22, r * 0.32), COLOR["highlight"], p["sweat_strength"])


# 落ち込みの縦線を引く横位置(頭の幅に対する割合)と、線の下端の高さ(頭の高さに対する割合)。
# 上端はそろえ、下端だけ不ぞろいにすると、影が垂れて見える
GLOOM_LINES: tuple[tuple[float, float], ...] = (
    (-0.20, 0.76), (-0.13, 0.70), (-0.065, 0.73), (0.0, 0.69), (0.065, 0.74), (0.13, 0.70), (0.20, 0.77),
)
# 縦線の上端。顔テクスチャの V は頭頂の盛り上げ(crown_rise)の所で 1 に止まり、そこから上は最上段が伸びる。
# 上端を 1 近くまで引くと、線が頭頂まで伸びて見えるので手前で止める
GLOOM_TOP: float = 0.93


def _draw_gloom(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """額に落ちる縦線(落ち込み・がっかり)。乗算の影で、肌の色を変えても馴染む."""
    if p["gloom_strength"] <= 0.0:
        return

    shade = canvas.soft_ellipse(0.0, (GLOOM_TOP + 0.70) * 0.5, 0.26, 0.16, a_core=0.2)
    canvas.multiply(shade, COLOR["gloom"], p["gloom_strength"] * 0.6)
    for x, bottom in GLOOM_LINES:
        line = canvas.stroke([(x, GLOOM_TOP), (x, bottom)], [0.010, 0.003])
        canvas.multiply(line, COLOR["gloom"], p["gloom_strength"])


def _draw_blush(canvas: FaceCanvas, p: dict[str, float], a_side: float) -> None:
    """頬の赤み。乗算なので肌のまま(肌マスクは下げない)。"""
    if p["blush_strength"] <= 0.0:
        return

    blush = canvas.soft_ellipse(
        a_side * p["blush_x"], p["blush_z"], p["blush_rx"], p["blush_rz"],
        a_core=0.10)
    canvas.multiply(blush, COLOR["blush"], p["blush_strength"])


def _draw_stubble(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """無精髭。あごから口のまわりにかけて、うっすら影を落とす。

    線ではなく**乗算の影**にしてある。濃い色で描くと、
    肌の色を変えたときにそこだけ浮く。
    """
    if p["stubble_strength"] <= 0.0:
        return

    # あご全体。縁を溶かさないと「貼り付けた塊」に見える
    jaw = canvas.soft_ellipse(
        0.0, p["stubble_z"], p["stubble_rx"], p["stubble_rz"],
        a_power=2.4, a_core=0.18)
    canvas.multiply(jaw, COLOR["stubble"], p["stubble_strength"])

    # 口の上(鼻下)を少し濃くすると髭らしくなる
    upper = canvas.soft_ellipse(
        0.0, p["mouth_z"] + 0.040, p["mouth_hw"] * 1.6, 0.028,
        a_power=2.2, a_core=0.25)
    canvas.multiply(upper, COLOR["stubble"], p["stubble_strength"] * 0.8)


def _draw_nose(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """鼻の影。SD では省くことが多いが、入れると一気に大人びる。"""
    if p["nose_strength"] <= 0.0:
        return

    hw = p["nose_hw"]
    cz = p["nose_z"]

    # 小鼻の下に短い横線を1本。鼻筋まで描くと面長に見える
    points = [(-hw, cz + 0.010), (0.0, cz), (hw, cz + 0.010)]
    widths = [0.006, 0.009, 0.006]
    canvas.multiply(canvas.stroke(points, widths), COLOR["line"], p["nose_strength"])


def _draw_eyebag(canvas: FaceCanvas, p: dict[str, float], a_side: float) -> None:
    """目の下の線。疲れと年季が出る。"""
    if p["eyebag_strength"] <= 0.0:
        return

    cx, cz = _eye_center(p, a_side)
    hw = p["eye_hw"] * 0.82
    cz -= p["eye_hh"] * 1.22

    points = []
    widths = []
    samples = 8
    for i in range(samples + 1):
        t = -1.0 + 2.0 * i / samples
        points.append((cx + hw * t, cz - 0.012 * (1.0 - t * t)))
        widths.append(0.007 * (1.0 - 0.5 * abs(t)))

    canvas.multiply(canvas.stroke(points, widths), COLOR["line"], p["eyebag_strength"])


def _draw_wrinkle(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """眉間の縦じわ。険しさが出る。"""
    if p["wrinkle_strength"] <= 0.0:
        return

    top = p["brow_z"] + 0.018
    bottom = p["brow_z"] - 0.052

    for offset in (-0.022, 0.022):
        points = [(offset, bottom), (offset * 1.15, top)]
        widths = [0.004, 0.008]
        canvas.multiply(
            canvas.stroke(points, widths), COLOR["line"], p["wrinkle_strength"])


def _draw_hollow(canvas: FaceCanvas, p: dict[str, float], a_side: float) -> None:
    """頬のこけ。痩せて見え、甘さが抜ける。"""
    if p["hollow_strength"] <= 0.0:
        return

    hollow = canvas.soft_ellipse(
        a_side * 0.300, p["mouth_z"] + 0.095, 0.075, 0.090,
        a_power=2.0, a_core=0.0)
    canvas.multiply(hollow, COLOR["hollow"], p["hollow_strength"])


def _draw_scar(canvas: FaceCanvas, p: dict[str, float]) -> None:
    """左目を縦に横切る古傷。

    目の上と下に分けて引く。目の上を通すと瞳が隠れて見づらくなるため。
    """
    if p["scar_strength"] <= 0.0:
        return

    cx, cz = _eye_center(p, 1.0)
    cx += p["eye_hw"] * 0.25

    upper = [(cx - 0.012, cz + p["eye_hh"] * 2.35),
             (cx, cz + p["eye_hh"] * 1.30)]
    lower = [(cx + 0.004, cz - p["eye_hh"] * 1.28),
             (cx + 0.016, cz - p["eye_hh"] * 2.30)]

    for points in (upper, lower):
        canvas.multiply(
            canvas.stroke(points, [0.008, 0.007]), COLOR["scar"], p["scar_strength"])


def build(face: dict[str, float], a_size: int = TEX_SIZE) -> FaceCanvas:
    """顔タイプの値(face_spec.merged() の結果)から顔テクスチャを描く。

    描く順序に意味がある。頬 → 眉 → 目の順で、あとに描いたものが上に乗る。
    """
    p = face
    canvas = FaceCanvas(a_size)

    # --- 肌の上の陰影(下地) ---
    # 広い影を先に置き、細い線とパーツをその上に重ねる
    for side in (-1.0, 1.0):
        _draw_hollow(canvas, p, side)
        _draw_blush(canvas, p, side)

    _draw_stubble(canvas, p)
    _draw_nose(canvas, p)

    for side in (-1.0, 1.0):
        _draw_eyebag(canvas, p, side)

    _draw_wrinkle(canvas, p)
    _draw_gloom(canvas, p)

    # --- パーツ ---
    _draw_mouth(canvas, p)

    for side in (-1.0, 1.0):
        _draw_brow(canvas, p, side)

    for side in (-1.0, 1.0):
        _draw_eye(canvas, p, side)

    # 傷は最後。目や眉の上にも乗る
    _draw_scar(canvas, p)
    # 汗は肌の上に浮くので、いちばん上に乗せる
    _draw_sweat(canvas, p)

    return canvas
