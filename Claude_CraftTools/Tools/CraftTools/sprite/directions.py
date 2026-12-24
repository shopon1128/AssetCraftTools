"""向きのあるシートの組み立て(8方向の疑似3D用): 行 = 向き・足元の位置・各行の角度・キャラにエフェクトを重ねる合成.

立体の部品と投影(rig3d.py)とは分けて置く。一覧(sprites.json)に出す「向きの意味」はここで決め、
Unity 側の取り込みと重ねた確認が同じ規則を使う:
- 行 r の向き = 東を 0 度として画面の時計回りに r × 360 / 行数 度(一覧の rowAngles)。1行のもの(丸いエフェクト)は向きなし
- 足元の位置 = Sheet.pivot(コマの左上が原点の画素)。キャラ座標の足元が来る画素、中心に置くものはコマの中心
"""

from __future__ import annotations

from collections.abc import Callable

from PIL import Image

from image.sheet import Frame, MetaValue, Sheet
from sprite.raster import key_resolver
from sprite.rig3d import DIRECTION_NAMES, FRONT_DIRECTION, CanvasSpec, Drawable, render

FULL_TURN_DEG = 360.0
ROW_ANGLES_KEY = "rowAngles"


def row_angles(directions: int) -> list[float]:
    """各行の向きの角度(東が 0 度、画面の時計回り)。1行のものは向きが無いので空."""
    if directions == 1:
        return []
    return [row * FULL_TURN_DEG / directions for row in range(directions)]


def row_names(directions: int) -> tuple[str, ...]:
    """表示用の行の名前。8方向は方位、それ以外の複数方向は角度、1方向は無し(向きの意味は row_angles)."""
    if directions == len(DIRECTION_NAMES):
        return tuple(DIRECTION_NAMES)
    return tuple(f"{angle:g}deg" for angle in row_angles(directions))


def effect_row(character_row: int, character_directions: int, effect_directions: int) -> int:
    """キャラの向き(行)に合わせて重ねる、エフェクトのシートの行(向きの数が違ってもよい)."""
    if effect_directions == 1:
        return 0
    return round(character_row * effect_directions / character_directions) % effect_directions


def frame_image(parts: list[Drawable], spec: CanvasSpec, resolve: Callable[[str], tuple[int, ...]]) -> Frame:
    """部品を描いて、1コマの RGBA の画像にする."""
    return render(parts, spec.new()).to_image(resolve)


def direction_sheet(
    name: str,
    spec: CanvasSpec,
    frame_count: int,
    parts: Callable[[int, int], list[Drawable]],
    palette: dict[str, str],
    meta: dict[str, MetaValue] | None = None,
    **fields: object,
) -> Sheet:
    """向きのあるシート。parts(向きの番号, コマ) が部品の並びを返す。fields は Sheet のそのほかの項目.

    行 = 向き(spec.directions)。1方向のものは正面(南)の向きで描く。16方向のものは行の番号をそのまま向きとして渡す。
    足元の位置(pivot)と各行の角度(一覧の rowAngles)をシートに入れる。
    """
    resolve = key_resolver(palette)
    extra = dict(meta or {})
    if ROW_ANGLES_KEY in extra:
        raise ValueError(f"{name}: meta の {ROW_ANGLES_KEY} は direction_sheet が書くので、定義では書かない")
    angles = row_angles(spec.directions)
    if angles:
        extra[ROW_ANGLES_KEY] = angles

    def draw(row: int, index: int) -> Frame:
        direction = row if spec.directions > 1 else FRONT_DIRECTION
        return frame_image(parts(direction, index), spec, resolve)

    return Sheet(
        name=name,
        frame_size=(spec.width, spec.height),
        frame_count=frame_count,
        draw=draw,
        rows=spec.directions,
        row_names=row_names(spec.directions),
        pivot=tuple(spec.anchor()),  # type: ignore[arg-type]
        meta=extra,
        **fields,  # type: ignore[arg-type]
    )


def compose_overlay(
    canvas: CanvasSpec,
    character: tuple[Frame, CanvasSpec],
    effects: list[tuple[Frame, CanvasSpec, bool]],
) -> Frame:
    """キャラの1コマにエフェクトを重ねた確認用の1コマ。effects は (エフェクトの1コマ, その寸法, キャラより奥か).

    足元の位置をそろえて(CanvasSpec の offset の差だけずらして)、奥のエフェクト → キャラ → 手前のエフェクトの順に重ねる。
    ゲームと同じ順で重ねて、位置と前後関係が正しいかを動かして確かめるため(GRADIENT の重ねた確認)。
    中心に置くもの(centered: 弾・火花)は足元ではなく当たった点に置くので、ここでは重ねない。
    """
    for _image, spec, _behind in effects:
        if spec.centered:
            raise ValueError("中心に置くエフェクト(centered)は、足元をそろえる重ねた確認には使えない")
    size = (canvas.width, canvas.height)
    back = Image.new("RGBA", size)
    front = Image.new("RGBA", size)

    def paste(into: Frame, image: Frame, spec: CanvasSpec) -> None:
        into.alpha_composite(image, (canvas.offset[0] - spec.offset[0], canvas.offset[1] - spec.offset[1]))

    for image, spec, behind in effects:
        paste(back if behind else front, image, spec)
    paste(back, *character)
    back.alpha_composite(front)
    out = Image.new("RGBA", size)
    out.alpha_composite(back)
    return out
