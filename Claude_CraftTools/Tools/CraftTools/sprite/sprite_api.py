"""定義ファイル(sprite_defs.py とその隣の組み立て関数)が import してよい名前の一覧.

定義ファイルは `from sprite_api import ...` だけを使い、sprite/・image/ の中のモジュールを直接 import しない。
ツールの中の構成を変えても、定義ファイルを直さずに済むようにするため。本体に足した機能を定義から使うときは、ここに載せる。
エフェクトの描画部品(fx)と背景の部品(tiles)は、名前がぶつからないようモジュールごと渡す(`fx.disc(...)`)。
ここに載せるのは、手本と手引き(references/sprite_guide.md)が使う名前だけにする。載せた名前を消す・意味を変えるときは、
利用者のデータを壊す変更として扱う(載せていない中の補助関数は、本体の都合で変えてよい)。
"""

from image.color import WHITE, Color, css_to_rgba, mix, scale, with_alpha
from image.lineup import Lineup, LineupItem, LineupSection
from image.sheet import Frame, MetaValue, Sheet
from sprite import fx, tiles
from sprite.directions import compose_overlay, direction_sheet, effect_row
from sprite.motion import (
    Timing,
    anticipate,
    blend_keys,
    breath,
    ease_in,
    ease_out,
    ease_out_back,
    is_blink,
    lerp,
    lerp_vec,
    mix_fields,
    noise,
    smooth,
    spring_track,
    spring_track_vec,
    wave,
)
from sprite.raster import (
    NEIGHBORS_4,
    Canvas,
    Mask,
    Pixel,
    Point,
    Rows,
    bayer_level,
    hash01,
    bresenham_line,
    dither,
    edge_paint,
    key_resolver,
    load_rows,
    merge,
    parse_rows,
)
from sprite.rig import PartPose, RigDesign, RigPart, RigPose, RigStyle, render_rig
from sprite.rig3d import (
    ANCHOR,
    DIRECTION_NAMES,
    OUTLINE,
    TILT_TAN,
    VIEW_OF_DIRECTION,
    Ball,
    CanvasSpec,
    CellCanvas,
    Afterimage,
    Custom,
    SweptTrail,
    Drawable,
    Facing,
    FlatSprite,
    Frustum,
    GlassPane,
    Glow,
    Ground,
    PixelColorFn,
    Plate,
    PlateMark,
    PointStamp,
    TurnedFacing,
    camera_turn_deg,
    cross,
    dot,
    plane_normal,
    Ribbon,
    SpherePatch,
    SphereStamp,
    SurfacePatch,
    Vec3,
    add,
    depth,
    fill_capsule,
    fill_ellipse,
    fill_polygon,
    ground_ellipse,
    guard_axis,
    lit,
    normalize,
    project,
    render,
    toward,
    tube,
    tuck,
    unproject,
)
from sprite.shapes import Arc, Clipped, Ellipse, Line, Poly, Shading, Shape, ShapePainter, darken, transform, translate_shape

__all__ = [
    # 書き出す単位と、1コマの画像の型(PIL の Image)・一覧に足す値の型
    "Sheet", "Frame", "MetaValue",
    # 候補の見比べのページ(定義の LINEUP。HoutiDungeon で追加)
    "Lineup", "LineupSection", "LineupItem",
    # 色
    "Color", "WHITE", "mix", "scale", "with_alpha", "css_to_rgba",
    # ドットのキャンバス
    "Canvas", "Pixel", "Point", "Mask", "Rows", "NEIGHBORS_4", "edge_paint", "merge", "bresenham_line", "bayer_level", "dither", "hash01",
    # 色キー(文字列の絵・重ね塗りの合成)
    "parse_rows", "load_rows", "key_resolver",
    # 形のデータと塗り(RGB のパレット)
    "Poly", "Ellipse", "Line", "Clipped", "Arc", "Shape", "Shading", "ShapePainter", "darken", "transform", "translate_shape",
    # 横向きの部位リグ
    "RigPart", "PartPose", "RigPose", "RigDesign", "RigStyle", "render_rig",
    # 8方向の見下ろしの疑似3D(GRADIENT の方式)
    "OUTLINE", "DIRECTION_NAMES", "VIEW_OF_DIRECTION", "TILT_TAN", "ANCHOR", "Vec3",
    "CellCanvas", "CanvasSpec", "Facing", "Drawable", "Ground", "Ribbon", "Ball", "SpherePatch", "SphereStamp",
    "SurfacePatch", "Frustum", "GlassPane", "PointStamp", "FlatSprite", "Custom", "PixelColorFn",
    # 誇張・残像・軌跡(MagicDungeon で追加。体の伸び縮みは Facing の stretch、霧散・崩れは Canvas の disperse・crumble)
    "SweptTrail", "Afterimage",
    # 覆われる部品(スカートの中の脚)を必ず奥に描く(2作で同じものを書いたので本体に移した)
    "tuck",
    # 不透明の板・光のにじみ・頭をカメラへ振る(HoutiDungeon で追加)
    "Plate", "PlateMark", "plane_normal", "Glow", "TurnedFacing", "camera_turn_deg", "cross", "dot",
    "project", "depth", "unproject", "add", "normalize", "toward", "guard_axis", "lit", "tube", "ground_ellipse",
    "fill_polygon", "fill_ellipse", "fill_capsule", "render",
    # 向きのあるシート(行 = 向き・足元・重ねた確認)
    "direction_sheet", "effect_row", "compose_overlay",
    # 動きの時間(ポーズを進み具合の関数で書く)
    "Timing", "blend_keys", "mix_fields", "smooth", "lerp", "lerp_vec", "wave", "breath", "is_blink",
    # 誇張のイージング・ばねの揺れ・決まった揺らぎ(MagicDungeon で追加)
    "ease_in", "ease_out", "ease_out_back", "anticipate", "spring_track", "spring_track_vec", "noise",
    # エフェクト・背景の部品(モジュールごと)
    "fx", "tiles",
]
