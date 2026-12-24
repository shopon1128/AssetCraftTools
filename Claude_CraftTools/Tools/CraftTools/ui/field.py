"""図形を画素ごとの値の配列(numpy)で描く共通処理.

Gohassha のモニターのパネルの作り方: 出力と同じ大きさの配列に、画素ごとの「縁からの距離」や「濃さ」を式で計算して描く。
大きく描いて縮める作り方(smooth.shrink)と比べて、
- 縁の滑らかさを縮小なしで出せる(距離を 1 画素ぶんの塗りの割合にする: coverage)
- 縁の暗がり・映り込みのような、画像全体にわたるなだらかな濃さを段なしに描ける(ImageDraw の図形では描きにくい)
- 走査線のように画素の周期が大事な模様が、縮小でにじまない
ので、画面に重ねるパネル・グラデーションの多い板に向く。

色は sRGB の **0〜1**(UnitColor。ui_api の Color・WHITE は 0〜255 なので渡さない。渡すと over が止める)。描く途中は**不透明度を掛けた状態(premultiplied)の RGBA の配列**(高さ × 幅 × 4)に over で重ねていき、
最後に to_image で画像にする(重ね塗りの式を1か所にそろえ、透明部分の色が縁ににじまないようにするため)。
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from image.color import BYTE_MAX

RGBA_CHANNELS = 4
PIXEL_CENTER = 0.5  # 画素の中心の座標(画素の左上の角が整数)
ALPHA_EPSILON = 1e-6  # 不透明度で割り戻すときの 0 除算よけ(不透明度 0 の画素は割らずに 0 にする)

UnitColor = tuple[float, float, float]  # sRGB の 0〜1
UNIT_BLACK: UnitColor = (0.0, 0.0, 0.0)
UNIT_WHITE: UnitColor = (1.0, 1.0, 1.0)


def pixel_centers(width: int, height: int) -> tuple[np.ndarray, np.ndarray]:
    """各画素の中心の座標 (ys, xs)。どちらも高さ × 幅の配列."""
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float64) + PIXEL_CENTER
    return ys, xs


def rounded_rect_distance(width: int, height: int, inset: float, radius: float) -> np.ndarray:
    """各画素の、角を丸めた矩形の縁から内側への距離(px。外側は負).

    矩形は画像の縁から inset だけ内側、角の半径は radius。符号付き距離なので、しきい値を変えるだけで
    同じ矩形の内側の帯(縁の明るい線・縁から遠ざかる暗がり)も描ける。
    """
    ys, xs = pixel_centers(width, height)
    half_w = width / 2.0 - inset
    half_h = height / 2.0 - inset
    qx = np.abs(xs - width / 2.0) - (half_w - radius)
    qy = np.abs(ys - height / 2.0) - (half_h - radius)
    outside = np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) + np.minimum(np.maximum(qx, qy), 0.0)
    return radius - outside


def coverage(distance: np.ndarray) -> np.ndarray:
    """縁からの距離を、1 画素ぶんで滑らかにした塗りの割合(0〜1)にする(縁のギザギザを消す)."""
    return np.clip(distance + PIXEL_CENTER, 0.0, 1.0)


def blank(width: int, height: int) -> np.ndarray:
    """透明な premultiplied の RGBA の配列."""
    return np.zeros((height, width, RGBA_CHANNELS))


def over(dst: np.ndarray, color: UnitColor, alpha: np.ndarray | float) -> None:
    """premultiplied の RGBA(dst)の上に、色 color・濃さ alpha(画素ごとの配列か1つの数)を重ねる。dst を書き換える."""
    if len(color) != 3 or not all(0.0 <= c <= 1.0 for c in color):
        # 0〜255 の色(ui_api の WHITE など)を渡すと、エラーにならずに真っ白になるため止める
        raise ValueError(f"over の色は sRGB の 0〜1 の3つ組にする(今は {color})")
    alpha =np.broadcast_to(np.clip(alpha, 0.0, 1.0), dst.shape[:-1])[..., None]
    src = np.concatenate([np.broadcast_to(np.array(color), alpha.shape[:-1] + (3,)) * alpha, alpha], axis=-1)
    dst *= 1.0 - alpha
    dst += src


def panorama_directions(width: int, height: int) -> np.ndarray:
    """正距円筒図法のパノラマの画素ごとの向き(単位ベクトル。形は (高さ, 幅, 3)。Unity の軸で Y が上).

    割り当ては Unity の Skybox/Panoramic(Latitude Longitude)と同じ: u = 0.5 - atan2(z, x) / 2π、v = 1 - acos(y) / π
    (v = 1 が真上で、画像の1行目)。つまり画像の中央が +X、左 1/4 が +Z、右 1/4 が -Z。
    左右の端は同じ向き(経度 ±π)でつながるので、経度について周期的な模様なら継ぎ目が出ない。
    """
    u = (np.arange(width) + PIXEL_CENTER) / width
    v = 1.0 - (np.arange(height) + PIXEL_CENTER) / height
    longitude = (0.5 - u) * 2.0 * np.pi
    theta = (1.0 - v) * np.pi  # 真上から測った角度
    lon, th = np.meshgrid(longitude, theta)
    sin_t = np.sin(th)
    return np.stack((np.cos(lon) * sin_t, np.cos(th), np.sin(lon) * sin_t), axis=-1)


def to_rgb_image(rgb: np.ndarray) -> Image.Image:
    """不透明な RGB の配列(sRGB の 0〜1。形は (高さ, 幅, 3))を、8 ビットの RGB の画像にする(空・背景など透明の無い絵)."""
    pixels = np.round(np.clip(rgb, 0.0, 1.0) * BYTE_MAX).astype(np.uint8)
    return Image.fromarray(pixels, "RGB")


def to_image(premultiplied: np.ndarray) -> Image.Image:
    """premultiplied の RGBA の配列を、8 ビットの RGBA の画像にする(不透明度で割り戻してから丸める)."""
    alpha = premultiplied[..., 3:4]
    rgb = np.where(alpha > 0.0, premultiplied[..., :3] / np.maximum(alpha, ALPHA_EPSILON), 0.0)
    straight = np.concatenate([rgb, alpha], axis=-1)
    pixels = np.round(np.clip(straight, 0.0, 1.0) * BYTE_MAX).astype(np.uint8)
    return Image.fromarray(pixels, "RGBA")
