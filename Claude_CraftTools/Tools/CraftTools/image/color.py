"""色の補助(RGB の 0〜255 の組).

丸め方(round か切り捨てか)は出力の画素に効くので、移植元と同じ式のまま置く。
"""

from __future__ import annotations

Color = tuple[int, int, int]
Rgba = tuple[int, int, int, int]

WHITE: Color = (255, 255, 255)
BYTE_MAX = 255


def mix(color: Color, other: Color, rate: float) -> Color:
    """color から other へ rate(0〜1)だけ寄せた色."""
    return tuple(round(c + (o - c) * rate) for c, o in zip(color, other))  # type: ignore[return-value]


def scale(color: Color, rate: float) -> Color:
    """各成分を rate 倍した色(1 より大きくすると明るくなる。0〜255 に収める)."""
    return tuple(max(0, min(BYTE_MAX, round(c * rate))) for c in color)  # type: ignore[return-value]


def with_alpha(color: Color, alpha: float) -> Rgba:
    """不透明度 alpha(0〜1)を付けた RGBA."""
    return (*color, max(0, min(BYTE_MAX, round(BYTE_MAX * alpha))))  # type: ignore[return-value]


SRGB_LINEAR_LIMIT = 0.0031308  # sRGB の式で、リニアの値がこれ以下なら直線の区間
WCAG_LINEAR_LIMIT = 0.03928  # WCAG 2.x の相対輝度の式の、sRGB の値の直線の区間(規格の値のまま)
LUMA_WEIGHTS = (0.2126, 0.7152, 0.0722)  # 相対輝度の R・G・B の重み
CONTRAST_FLARE = 0.05  # コントラスト比の式で両方の輝度に足す値


def linear_to_srgb(value: float) -> int:
    """リニアの色成分(0〜1。Unity・Blender の材質の色)を、画面に出す sRGB(0〜255)に直す."""
    srgb = value * 12.92 if value <= SRGB_LINEAR_LIMIT else 1.055 * value ** (1 / 2.4) - 0.055
    return round(srgb * BYTE_MAX)


def relative_luminance(color: Color) -> float:
    """WCAG 2.x の相対輝度(0〜1)."""

    def channel(value: int) -> float:
        c = value / BYTE_MAX
        return c / 12.92 if c <= WCAG_LINEAR_LIMIT else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in color[:3])
    return LUMA_WEIGHTS[0] * r + LUMA_WEIGHTS[1] * g + LUMA_WEIGHTS[2] * b


def contrast_ratio(foreground: Color, background: Color) -> float:
    """WCAG 2.x のコントラスト比(1〜21)。文字は 4.5 以上、大きな文字は 3 以上が目安.

    暗い背景の上の暗い色は見えない(GRADIENT の LESSONS)。色の名前や見た目の印象ではなく、明るさの比で判断する。
    """
    lighter, darker = sorted((relative_luminance(foreground), relative_luminance(background)), reverse=True)
    return (lighter + CONTRAST_FLARE) / (darker + CONTRAST_FLARE)


def css_to_rgba(css: str) -> Rgba:
    """CSS の色(#rrggbb か rgba(r,g,b,a)。a は 0〜1)を RGBA にする."""
    if css.startswith("#"):
        r, g, b = (int(css[i : i + 2], 16) for i in (1, 3, 5))
        return (r, g, b, BYTE_MAX)
    r, g, b, a = (float(v) for v in css[css.index("(") + 1 : -1].split(","))
    return (int(r), int(g), int(b), round(a * BYTE_MAX))
