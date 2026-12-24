"""実例: MyPlatformer の人型キャラの描き方。頭・胴は文字列のドット絵、腕・脚・マフラーはポーズの折れ線で描く.

出典: MyPlatformer の Tools/SpriteGen/sprite_gen.py と design_data.py の型
(2026-11-18 移植。描き方は元のまま)。

humanoid(MyRogueTD)との違い: 色は1文字の色キー(H=髪, S=肌, C=服 …)で持ち、影の色も「c」「_back」のように
キーで明示する。頭身の違うデザイン(16×16〜16×32)でも同じポーズを使えるよう、脚と腕の長さを倍率で合わせる。
座標系: 左上が (0, 0)、x は右、y は下が正。右向きに描く。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from sprite_api import Canvas, Color, Frame, bresenham_line

Point = tuple[int, int]

# ポーズデータを作った基準(デザイン A)の脚の長さ。腰の行から靴底の行まで
BASE_LEG_LENGTH = 7
LEG_WIDTH = 2
SHOE_LENGTH = 3
SCARF_WIDTH = 2
OUTLINE_KEY = "O"
BACK_SUFFIX = "_back"  # 奥の手足は "_back" 付きの暗い色を使い、手前と見分ける
OPAQUE = 255


@dataclass(frozen=True)
class LegPose:
    """脚 1 本のポーズ。脚の長さが違うデザインでも使い回せるよう、相対値で持つ."""

    foot_dx: int  # 腰からの足先の横ずれ
    foot_lift: int  # 地面から足先までの高さ
    knee_offset: Point = (0, 0)  # 腰と足先の中点からの膝のずれ(曲げ具合)


@dataclass(frozen=True)
class Pose:
    """1 コマ分のポーズ."""

    name: str
    body_dy: int  # 上半身(頭・胴・肩・腰)の上下動。呼吸や走りの上下で使う
    back_leg: LegPose
    front_leg: LegPose
    back_arm: list[Point]  # 肩からの相対座標の折れ線(肘 → 手)
    front_arm: list[Point]
    scarf: list[Point] = field(default_factory=list)  # 首からの相対座標。なびき方
    blink: bool = False


@dataclass(frozen=True)
class Animation:
    """1 アニメーション分のコマ列。fps と loop は Unity 側の設定の目安."""

    name: str
    frames: list[Pose]
    fps: int
    loop: bool


@dataclass(frozen=True)
class Design:
    """デザイン案 1 つ分。パーツの形・配色・骨格の位置をまとめる."""

    key: str
    title: str
    cell_size: tuple[int, int]
    palette: dict[str, Color]
    head: list[str]
    head_blink: list[str]
    head_pos: Point
    torso: list[str]
    torso_pos: Point
    ground_y: int  # 靴底の行。この下 1 行は輪郭線用に空けておく
    back_hip: Point
    front_hip: Point
    back_shoulder: Point
    front_shoulder: Point
    neck: Point = (0, 0)
    arm_scale: float = 1.0  # ポーズの腕の長さを、このデザインの腕の長さに合わせる倍率
    has_scarf: bool = False


def swap_sides(pose: Pose, name: str) -> Pose:
    """手前と奥の手足を入れ替えたポーズ。走りの後半は前半の左右を入れ替えただけなので、前半だけ直せば後半も揃う."""
    return replace(pose, name=name, back_leg=pose.front_leg, front_leg=pose.back_leg, back_arm=pose.front_arm, front_arm=pose.back_arm)


def scale_point(point: Point, factor: float) -> Point:
    return (round(point[0] * factor), round(point[1] * factor))


def offset(point: Point, delta: Point) -> Point:
    return (point[0] + delta[0], point[1] + delta[1])


def color_key(key: str, is_back: bool) -> str:
    return key + BACK_SUFFIX if is_back else key


def draw_line(canvas: Canvas[str], start: Point, end: Point, key: str, width: int = 1) -> None:
    """太さ width(右方向に広げる)の線."""
    for x, y in bresenham_line(start, end):
        for w in range(width):
            canvas.put(x + w, y, key)


def draw_leg(canvas: Canvas[str], design: Design, hip: Point, leg: LegPose, is_back: bool) -> None:
    """腰 → 膝 → 足先の順に脚を描き、足先に前向きの靴を付ける."""
    leg_scale = (design.ground_y - design.front_hip[1]) / BASE_LEG_LENGTH
    foot = (hip[0] + round(leg.foot_dx * leg_scale), design.ground_y - round(leg.foot_lift * leg_scale))
    mid = ((hip[0] + foot[0]) // 2, (hip[1] + foot[1]) // 2)
    knee = offset(mid, scale_point(leg.knee_offset, leg_scale))
    pants = color_key("P", is_back)
    draw_line(canvas, hip, knee, pants, LEG_WIDTH)
    draw_line(canvas, knee, foot, pants, LEG_WIDTH)
    shoe = color_key("F", is_back)
    for i in range(SHOE_LENGTH):
        canvas.put(foot[0] + i, foot[1], shoe)


def draw_arm(canvas: Canvas[str], design: Design, shoulder: Point, points: list[Point], is_back: bool) -> None:
    """肩から折れ線で腕を描く。二の腕は袖、肘から先と手は肌の色(半袖)."""
    joints = [shoulder] + [offset(shoulder, scale_point(p, design.arm_scale)) for p in points]
    for i in range(len(joints) - 1):
        key = "c" if i == 0 else "S"
        draw_line(canvas, joints[i], joints[i + 1], color_key(key, is_back))
    canvas.put(joints[-1][0], joints[-1][1], color_key("S", is_back))


def draw_scarf(canvas: Canvas[str], neck: Point, points: list[Point]) -> None:
    """首からなびくマフラーの端を描く。体の後ろに来るので奥側の色を使う."""
    joints = [neck] + [offset(neck, p) for p in points]
    for i in range(len(joints) - 1):
        for x, y in bresenham_line(joints[i], joints[i + 1]):
            for w in range(SCARF_WIDTH):
                canvas.put(x, y + w, color_key("K", True))


def render_pose(design: Design, pose: Pose) -> Frame:
    """デザインにポーズを当てはめて 1 コマ描く。奥のパーツから順に重ねる."""
    canvas: Canvas[str] = Canvas(design.cell_size)
    body = (0, pose.body_dy)
    if design.has_scarf:
        draw_scarf(canvas, offset(design.neck, body), pose.scarf)
    draw_arm(canvas, design, offset(design.back_shoulder, body), pose.back_arm, True)
    draw_leg(canvas, design, offset(design.back_hip, body), pose.back_leg, True)
    tx, ty = offset(design.torso_pos, body)
    canvas.stamp(tx, ty, design.torso)
    draw_leg(canvas, design, offset(design.front_hip, body), pose.front_leg, False)
    hx, hy = offset(design.head_pos, body)
    canvas.stamp(hx, hy, design.head_blink if pose.blink else design.head)
    # 手前の腕は胴と同じ服の色に重なって埋もれるので、別の層に描いて境目に線を入れる
    front_arm: Canvas[str] = Canvas(design.cell_size)
    draw_arm(front_arm, design, offset(design.front_shoulder, body), pose.front_arm, False)
    canvas.add(front_arm.pixels(), separator=OUTLINE_KEY)
    canvas.outline_silhouette(OUTLINE_KEY)

    def resolve(key: str) -> tuple[int, ...]:
        if key not in design.palette:
            raise KeyError(f"{design.key}: パレットに色キー '{key}' が無い")
        return (*design.palette[key], OPAQUE)

    return canvas.to_image(resolve)
