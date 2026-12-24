"""実例: MyRogueTD の SD キャラの「人型の型」。決まった骨格に、髪型・服・頭の装備・持ち物の形を差し替えて描く.

出典: MyRogueTD の Tools/SpriteGen/sprite_gen.py の RenderFrame と、
design_data.py の骨格・型(2026-11-18 移植。描き方は元のまま)。

この型はツールの共通部品ではなく、作風の手本(キャラクターの garments.py と同じ扱い)。
骨格(頭・肩・腰の位置)や顔の描き方が新しい作品に合わなければ、この型をコピーして直すか、
形の自由な部位リグ(sprite_api の RigDesign。敵の手本は enemies.py)で描く。

座標系: コマの左上が (0, 0)、x は右、y は下が正。右向きに描く。
頭まわりの形は頭の中心からの相対座標、体まわりの形はコマ上の座標で書く。
持ち物の形は「握る点が原点、+x が先端の向き」の座標で書き、ポーズの角度で回してから手の位置に置く。
奥から順に: 後ろ髪 → マント → 奥の腕 → (後ろに持つ持ち物)→ 脚 → 胴 → 頭 → 顔 → 髪 → 頭の装備 → 手前の腕 → 持ち物 → 手。
"""

from __future__ import annotations

from dataclasses import dataclass

from look import CELL_SIZE, EFFECT_COLORS, OUTLINE, PAINTER, Animation
from sprite_api import Canvas, Color, Ellipse, Frame, Line, Pixel, Point, Poly, Shape, darken, merge, transform

# ---------------------------------------------------------------------------
# 骨格(右向き。体が上下に揺れるときは、これらをまとめてずらす)
# ---------------------------------------------------------------------------
HEAD_CENTER: Point = (24, 16)
HEAD_RADIUS: Point = (9, 8.5)
SHOULDER_BACK: Point = (20, 27)
SHOULDER_FRONT: Point = (27, 27)
HIP_BACK_X = 21
HIP_FRONT_X = 26
HIP_Y = 36
# 靴底の行。この下は輪郭線のために空けておく
GROUND_Y = 44
ARM_WIDTH = 3
LEG_WIDTH = 3
HAND_RADIUS = 1.4
# 持ち物を持たない奥の手の位置(肩からのずれ)
BACK_HAND_REST = (-2, 7)

# 顔のパーツ(頭の中心からの相対)。3/4 の右向きなので、目は中心より右に寄せる
EYE_NEAR: Point = (1, 1)
EYE_FAR: Point = (6, 1)
MOUTH: Point = (4, 6)
BLUSH: tuple[Point, ...] = ((-1, 5), (8, 5))
ELF_EAR: tuple[Point, ...] = ((-3, 1), (-12, -4), (-5, 4))
# 髪は頭より一回り大きく、少し上・後ろへずらして、頭頂部にボリュームを出す
HAIR_CAP_SHIFT: Point = (-0.5, -1)
HAIR_CAP_GROW: Point = (1, 0.5)
HAIR_SHADE = 2

EYE_HIGHLIGHT: Color = (255, 255, 255)
MOUTH_COLOR: Color = (196, 96, 96)
BLUSH_COLOR: Color = (255, 170, 170)
BACK_LIMB_FACTOR = 0.78  # 奥の手足は暗くして、手前と見分ける
OPAQUE = 255


@dataclass(frozen=True)
class HairStyle:
    """髪型。cut は「髪で覆う頭の範囲」、back は頭の後ろ、front は頭の外へはみ出す前髪やはね毛."""

    cut: tuple[Point, ...]
    back: tuple[Shape, ...] = ()
    front: tuple[Shape, ...] = ()


@dataclass(frozen=True)
class ItemSpec:
    """持ち物。shapes は握る点が原点、+x が先端の向き."""

    shapes: tuple[Shape, ...]
    front_hand: Point  # 待機のときの手前の手の位置
    angle: float  # 待機のときの向き(度)。0 = 右、-90 = 真上
    back_hand: Point | None = None  # 両手で持つときの奥の手の位置
    behind: bool = False  # 体と頭より奥に描くか(肩に担ぐ旗など)
    string_tips: tuple[Point, Point] | None = None  # 弦の両端(弓)。ポーズの pull へ向けて引く


@dataclass(frozen=True)
class Pose:
    """1 コマ分のポーズ。手の位置を書いたコマでは、その位置をそのまま使う(体のずれは足さない)."""

    body_dy: int = 0  # 上半身の上下
    head_dy: int = 0  # 頭だけの追加の上下(体より少し遅れて揺れる)
    hair_dx: int = 0  # 後ろ髪の横揺れ
    body_dx: int = 0  # 上半身の前後(踏み込み・振りかぶり)。脚は動かさない
    front_hand: Point | None = None  # None なら持ち物の待機の位置
    back_hand: Point | None = None  # None なら持ち物の待機の位置(なければ体の横)
    item_angle: float | None = None  # None なら持ち物の待機の角度
    item_behind: bool | None = None  # None なら持ち物の既定
    hide_item: bool = False  # 投げた後など、手に持っていないとき
    pull: Point | None = None  # 弓の弦を引いている位置
    thrown_item_at: Point | None = None  # 投げた持ち物を描く位置(握る点)
    props: tuple[Shape, ...] = ()  # 矢などの小物(コマ上の座標)。輪郭線を付ける
    effects: tuple[Shape, ...] = ()  # 斬撃・光など(コマ上の座標)。輪郭線なしで一番手前に描く
    item_effects: tuple[Shape, ...] = ()  # 持ち物に付く光(持ち物の座標)。輪郭線なしで一番手前に描く
    eyes_closed: bool = False
    mouth_open: bool = False
    shift_y: int = 0  # キャラ全体(脚も含む)の上下。エフェクトは動かさない
    silhouette: str | None = None  # キャラ全体をこの色 1 色で塗る(登場・撤退の光)
    dissolve: float = 0.0  # キャラの画素を網目状に消す割合(0〜1)。撤退で消えていく表現


@dataclass(frozen=True)
class CharacterDesign:
    key: str  # ファイル名に使う
    job: str
    title: str  # デザインの説明
    palette: dict[str, Color]
    hair: HairStyle
    body: tuple[Shape, ...]
    item: ItemSpec
    attack: Animation[Pose]
    headgear: tuple[Shape, ...] = ()  # 髪の上に描く(帽子・兜・フード)
    face_cover: tuple[Shape, ...] = ()  # 顔の下半分を覆う(マスク・マフラー)
    cape: tuple[Shape, ...] = ()  # 体の後ろに描く
    show_legs: bool = True  # 長いローブなら脚を描かない
    elf_ears: bool = False
    blush: bool = True


Pixels = dict[Pixel, Color]


def offset(point: Point, dx: float, dy: float) -> Point:
    return (point[0] + dx, point[1] + dy)


def draw_limb(start: Point, end: Point, width: int, color: Color) -> Pixels:
    mask = PAINTER.mask(Line((0, 0), (end[0] - start[0], end[1] - start[1]), width, ""), start)
    return PAINTER.paint(mask, color, 1, False)


def draw_hand(center: Point, skin: Color) -> Pixels:
    return PAINTER.paint(PAINTER.mask(Ellipse((0, 0), (HAND_RADIUS, HAND_RADIUS), ""), center), skin, 0, False)


def draw_leg(hip_x: float, color: Color, shoes: Color, dy: int) -> Pixels:
    half = LEG_WIDTH // 2
    top = HIP_Y + dy
    leg = Poly(((hip_x - half, top), (hip_x + half, top), (hip_x + half, GROUND_Y - 2), (hip_x - half, GROUND_Y - 2)), "")
    # 靴はつま先(右)へ1マス伸ばす
    shoe = Poly(((hip_x - half, GROUND_Y - 1), (hip_x + half + 1, GROUND_Y - 1), (hip_x + half + 1, GROUND_Y), (hip_x - half, GROUND_Y)), "")
    return merge([PAINTER.paint(PAINTER.mask(leg, (0, 0)), color, 1, False), PAINTER.paint(PAINTER.mask(shoe, (0, 0)), shoes, 0, False)])


def draw_face(design: CharacterDesign, head: Point, pose: Pose) -> Pixels:
    shading = PAINTER.shading
    eye = design.palette["eye"]
    pixels: Pixels = {}
    for ex, ey in (EYE_NEAR, EYE_FAR):
        x = round(head[0] + ex)
        y = round(head[1] + ey)
        if pose.eyes_closed:
            # 閉じた目は「^」の形(歌う・祈る表情)
            pixels[(x, y + 2)] = OUTLINE
            pixels[(x + 1, y + 1)] = OUTLINE
            pixels[(x + 2, y + 2)] = OUTLINE
            continue
        # 上まつげ → 瞳とハイライト → 瞳 → 瞳の下側(明るめ)。SD なので縦長の大きな目にする
        pixels[(x, y)] = OUTLINE
        pixels[(x + 1, y)] = OUTLINE
        pixels[(x, y + 1)] = shading.shadow(eye)
        pixels[(x + 1, y + 1)] = EYE_HIGHLIGHT
        pixels[(x, y + 2)] = eye
        pixels[(x + 1, y + 2)] = shading.shadow(eye)
        pixels[(x, y + 3)] = shading.shine(eye)
        pixels[(x + 1, y + 3)] = eye
    mx = round(head[0] + MOUTH[0])
    my = round(head[1] + MOUTH[1])
    if pose.mouth_open:
        pixels[(mx, my)] = OUTLINE
        pixels[(mx + 1, my)] = OUTLINE
        pixels[(mx, my + 1)] = MOUTH_COLOR
        pixels[(mx + 1, my + 1)] = MOUTH_COLOR
    else:
        pixels[(mx, my)] = MOUTH_COLOR
    if design.blush:
        for bx, by in BLUSH:
            pixels[(round(head[0] + bx), round(head[1] + by))] = BLUSH_COLOR
    return pixels


def draw_hair(design: CharacterDesign, head: Point) -> Pixels:
    rx, ry = HEAD_RADIUS
    cap = PAINTER.mask(Ellipse(HAIR_CAP_SHIFT, (rx + HAIR_CAP_GROW[0], ry + HAIR_CAP_GROW[1]), ""), head)
    cut = PAINTER.mask(Poly(design.hair.cut, ""), head)
    mask = cap & cut
    for shape in design.hair.front:
        mask |= PAINTER.mask(shape, head)
    return PAINTER.paint(mask, design.palette["hair"], HAIR_SHADE, True)


def draw_item(palette: dict[str, Color], item: ItemSpec, hand: Point, angle: float, pull: Point | None) -> Pixels:
    parts = [PAINTER.paint_shape(shape, palette, hand, angle) for shape in item.shapes]
    if item.string_tips:
        tip_a, tip_b = (transform(tip, hand, angle) for tip in item.string_tips)
        if pull:
            strings = [Line(tip_a, pull, 1, "string"), Line(tip_b, pull, 1, "string")]
        else:
            strings = [Line(tip_a, tip_b, 1, "string")]
        parts.extend(PAINTER.paint_shape(s, palette, (0, 0)) for s in strings)
    return merge(parts)


def render_frame(design: CharacterDesign, pose: Pose) -> Frame:
    """1コマ描く(RGBA の画像)."""
    # エフェクトの色も同じ名前の引き方で使えるようにまとめる
    palette = {**EFFECT_COLORS, **design.palette}
    item = design.item
    dx, dy = pose.body_dx, pose.body_dy
    body: Point = (dx, dy)
    head = offset(HEAD_CENTER, dx, dy + pose.head_dy)
    front_hand = pose.front_hand or offset(item.front_hand, dx, dy)
    if pose.back_hand:
        back_hand = pose.back_hand
    elif item.back_hand:
        back_hand = offset(item.back_hand, dx, dy)
    else:
        back_hand = offset(SHOULDER_BACK, dx + BACK_HAND_REST[0], dy + BACK_HAND_REST[1])
    angle = item.angle if pose.item_angle is None else pose.item_angle
    item_behind = item.behind if pose.item_behind is None else pose.item_behind
    item_pixels = {} if pose.hide_item else draw_item(palette, item, front_hand, angle, pose.pull)
    skin = palette["skin"]
    sleeve = palette["outfit"]

    canvas: Canvas[Color] = Canvas(CELL_SIZE)

    def add(part: Pixels) -> None:
        """部品の境目に輪郭線を引いて重ねる."""
        canvas.add(part, separator=OUTLINE)

    # 奥から順に重ねる
    add(PAINTER.paint_all(design.hair.back, palette, offset(head, pose.hair_dx, 0)))
    add(PAINTER.paint_all(design.cape, palette, body))
    add(
        merge(
            [
                draw_limb(offset(SHOULDER_BACK, dx, dy), back_hand, ARM_WIDTH, darken(sleeve, BACK_LIMB_FACTOR)),
                draw_hand(back_hand, darken(skin, BACK_LIMB_FACTOR)),
            ]
        )
    )
    if item_behind:
        add(item_pixels)
    if design.show_legs:
        legs, shoes = palette["legs"], palette["shoes"]
        add(draw_leg(HIP_BACK_X, darken(legs, BACK_LIMB_FACTOR), darken(shoes, BACK_LIMB_FACTOR), dy))
        add(draw_leg(HIP_FRONT_X, legs, shoes, dy))
    add(PAINTER.paint_all(design.body, palette, body))

    add(PAINTER.paint_shape(Ellipse((0, 0), HEAD_RADIUS, "skin"), palette, head))
    canvas.add(draw_face(design, head, pose))  # 顔のパーツは頭の中なので境目の線を付けない
    add(draw_hair(design, head))
    if design.elf_ears:
        add(PAINTER.paint(PAINTER.mask(Poly(ELF_EAR, ""), head), skin, 1, False))
    for shape in design.headgear:
        add(PAINTER.paint_shape(shape, palette, head))
    if design.face_cover:
        add(PAINTER.paint_all(design.face_cover, palette, head))

    add(draw_limb(offset(SHOULDER_FRONT, dx, dy), front_hand, ARM_WIDTH, sleeve))
    if not item_behind:
        add(item_pixels)
    add(draw_hand(front_hand, skin))
    if pose.thrown_item_at:
        add(draw_item(palette, item, pose.thrown_item_at, 0.0, None))
    if pose.props:
        add(PAINTER.paint_all(pose.props, palette, (0, 0)))
    canvas.outline_silhouette(OUTLINE)
    silhouette = palette[pose.silhouette] if pose.silhouette else None
    canvas.restyle(pose.shift_y, silhouette, pose.dissolve, keep=OUTLINE)

    # 光や軌跡は輪郭線を付けずに一番手前へ
    canvas.add(PAINTER.paint_all(pose.item_effects, palette, front_hand, angle))
    canvas.add(PAINTER.paint_all(pose.effects, palette, (0, 0)))
    return canvas.to_image(lambda color: (*color, OPAQUE))
