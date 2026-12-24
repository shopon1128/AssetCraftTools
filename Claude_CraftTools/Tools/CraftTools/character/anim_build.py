"""モーションの定義(anim_defs.py)から、人物のボーンにキーを打ってアニメーション専用の FBX に書き出す(Blender で実行).

使い方(Unity プロジェクトのルートで):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py -- --out <出力先> --preview <画像の出力先>
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py -- --motion    # 確認の画面(review/)で再生する動きも描く
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py -- \
        --defs <モーションの定義> --character-defs <キャラクターの定義> --room-dir <部屋の FBX のフォルダ> --out <出力先>

流れ:
1. build.py と同じ組み立て(FixedPackager)で人物をシーンに作る。ボーンは人物の FBX と1本も違わない
2. 手を伸ばす先の取り付け位置を読むため、部屋の FBX を人物の立ち位置に合わせて読み込む
3. 姿勢ごとに FK の回転を掛け、手を伸ばす姿勢は腕を2関節の IK で解く。手の最も低い点がボタンの真上に来るまで、
   ポーズを付けたメッシュから測って手首の位置を直す
4. クリップごとに Action を作ってキーを打つ。全フレームで、体が部屋にめり込んでいないかを測る
5. プレビュー(横・斜め前・一人称)を描き、ボーンだけの FBX(<FBX_NAME>.fbx)に全クリップを書き出す
6. 書き出した FBX を読み戻し、キーのフレームで手首と頭の位置が書き出す前と一致するかを確かめる

Unity では Humanoid で取り込み、Avatar は人物の FBX のもの(Copy From Other Avatar)を使う。
成否は [ANIM-OK] / [ANIM-NG] の行と終了コードで判断する。
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。以降の import より先に設定する
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import difflib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import tempfile  # noqa: E402
from collections.abc import Callable  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))  # Tools/CraftTools(順は common/runner.py の docstring)

from common.motion_list import LIST_NAME, Motion, write_motions  # noqa: E402
from common.runner import CRAFT_DATA, add_api_paths, load_module, run_main, write_and_confirm  # noqa: E402

add_api_paths("character")

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from anim_api import (  # noqa: E402  定義ファイルと同じモジュールを使う(別名で読むと別の型になる)
    BEZIER,
    EASE_IN,
    EASE_OUT,
    INTERPOLATIONS,
    LINEAR,
    SIDES,
    Clip,
    ElbowAt,
    HandAt,
    Pose,
    Reach,
    RoomPart,
    WristAt,
)
from mathutils import Euler, Matrix, Quaternion, Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

from blender import script_args  # noqa: E402
from blender.fbx import export_rigged  # noqa: E402
from blender.images import load_pixels, save_pixels  # noqa: E402
from blender.preview import PREVIEW_RESOLUTION, render_view, setup_render  # noqa: E402
from blender.scene import purge_scene  # noqa: E402
from character.build import MESH_BODY, MESH_BODY_HEAD, MESH_HEAD_PARTS, ExpressionSwitch, FixedPackager  # noqa: E402
from character.paths import DEFAULT_DEFS, DEFAULT_OUT_DIR, load_defs  # noqa: E402
from model.paths import DEFAULT_FBX_DIR  # noqa: E402
from character.skeleton import THUMB_BONES  # noqa: E402

OK_MARKER = "[ANIM-OK]"
NG_MARKER = "[ANIM-NG]"

DEFAULT_ANIM_DEFS = CRAFT_DATA / "anim_defs.py"
DEFAULT_PREVIEW_DIR = CRAFT_DATA / "preview" / "anim"
# 部屋の FBX の置き場所の既定(定義の ROOM_FBX はここからの相対パス)。craft-model の書き出し先と同じ場所を1か所で決める
GENERATED_DIR = DEFAULT_FBX_DIR

# Pose.bones の回転を掛ける順(anim_api.py の docstring)。腕を下ろして(Y)から前へ振る(X)ため Y が先
ROTATION_ORDER = "YXZ"

FORWARD = Vector((0.0, -1.0, 0.0))
BACKWARD = Vector((0.0, 1.0, 0.0))
DOWN = Vector((0.0, 0.0, -1.0))
ROOT_BONE = "Hips"
# T ポーズの手のひらの向き(素体の手は T ポーズで手のひらが下を向くように作ってある。character/body.py の _arm)
REST_PALM = DOWN

# 手の最も低い点を狙いへ合わせる繰り返し。手首を動かすと手はほぼそのまま平行移動するので、数回で収まる
CONTACT_TOLERANCE: float = 0.0005
CONTACT_MAX_ITERATIONS: int = 10
# 手の点とみなすウェイトの下限(手首の輪は前腕と半々なので、それより大きい点だけを手とする)
HAND_WEIGHT_MIN: float = 0.5
# 初めに手首を狙う点からどれだけ上に置くか(手の厚みの見当。測って直すので大まかでよい)
INITIAL_WRIST_LIFT: float = 0.06
# 手首から手のひらの中ほどまでの、手の長さに対する割合(素体の手が最も太い所。character/body.py の _arm_profile)
PALM_RATIO: float = 0.55
# 伸ばしきった腕は IK が不安定で見た目も硬いので、腕の長さのこの割合までに収める
MAX_REACH_RATIO: float = 0.995
# 肘がほぼ伸びきって、曲げる軸が決まらないとみなす外積の大きさ
STRAIGHT_ARM_EPSILON: float = 1.0e-6
# 手のひらを下へ向けるためのねじれのうち、前腕が受け持つ割合。残りは手首が受け持つ。
# 素体にはねじれ用のボーンが無いので、手首だけでねじると手首の輪(前腕と手が半々)が絞れて見える。
# 前腕と手首で分けると、肘と手首の輪のねじれがそれぞれ半分になる(Unity の Humanoid の腕のねじれの分け方の既定と同じ考え)
FOREARM_TWIST_SHARE: float = 0.5
# HandAt の palm と hand_dir の向きの近さ(内積)の上限。これより平行に近いと、手のひらの向きが決まらない
PALM_PARALLEL_LIMIT: float = 0.95

@dataclass(frozen=True)
class Interpolation:
    """つなぎ方(anim_api の INTERPOLATIONS)1つの、Blender のキーの補間・イージングと、毎フレーム解き直すときの混ぜ方."""

    blender_interpolation: str
    blender_easing: str
    # Clip.solve_every_frame で、キーの間の 0〜1 の t → 混ぜる割合。Blender の補間に近い形にそろえる
    easing: Callable[[float], float]


# つなぎ方を足すときは、anim_api の INTERPOLATIONS と、ここに1行足す(足し忘れは下の検査で止まる)。
# BEZIER の混ぜ方は加速して減速する smoothstep(PandoraJack の build_anims の _ease)、EASE_IN / EASE_OUT は Blender の CUBIC と同じ3乗
INTERPOLATION_TABLE: dict[str, Interpolation] = {
    BEZIER: Interpolation("BEZIER", "AUTO", lambda t: t * t * (3.0 - 2.0 * t)),
    LINEAR: Interpolation("LINEAR", "AUTO", lambda t: t),
    EASE_IN: Interpolation("CUBIC", "EASE_IN", lambda t: t ** 3),
    EASE_OUT: Interpolation("CUBIC", "EASE_OUT", lambda t: 1.0 - (1.0 - t) ** 3),
}
if set(INTERPOLATION_TABLE) != set(INTERPOLATIONS):
    raise RuntimeError(f"INTERPOLATION_TABLE が anim_api の INTERPOLATIONS とそろっていない: {sorted(INTERPOLATION_TABLE)} / {INTERPOLATIONS}")

# 押す瞬間の測定。手の最も低い点が狙う点からこの水平距離以内なら、ボタンの上にあるとみなす
CONTACT_RADIUS: float = 0.08
# 触れる瞬間を、フレームの間をこの数に分けて詰める(叩くモーションは 1 フレームで数 cm 動くため)
CONTACT_SUBFRAMES: int = 10

# 部屋へのめり込みの検査。面からこの距離までの点だけを調べ、この深さを超えたら止める
PENETRATION_SEARCH: float = 0.05
PENETRATION_TOLERANCE: float = 0.005
# 足の裏は床に接しているので、この高さより下の点は調べない(定義の PENETRATION_IGNORE_BELOW_Z で変えられる。
# 椅子の座枠のように低い物へのふくらはぎのめり込みを測るときは下げる)
PENETRATION_IGNORE_BELOW_Z: float = 0.15

# 腰を下げた姿勢(Pose.hips)で IK で解く脚のボーン。bones に書くと IK と食い違うので止める
LEG_BONES: tuple[str, ...] = tuple(f"{side}{part}" for side in SIDES for part in ("UpperLeg", "LowerLeg", "Foot"))
# 足が T ポーズの位置から動いた量の検査。足の点とみなすウェイトの下限(足首の輪は脛と分け合うので、足だけに付いた点を見る)と、
# 全フレームで許す動きの最大(m)。キーの間は回転の補間なので、IK で合わせたキーの姿勢どうしの間でも足が少しずれる
FOOT_WEIGHT_MIN: float = 0.99
FOOT_SLIP_TOLERANCE: float = 0.01

# 読み戻しで、手首・頭・足首の位置が書き出す前とずれてよい量(m)
ROUNDTRIP_TOLERANCE: float = 0.001
ROUNDTRIP_BONES: tuple[str, ...] = ("LeftHand", "RightHand", "Head", "LeftFoot", "RightFoot")
# モーションの一覧(<FBX_NAME>.json)の形の版。Unity 側の読み込み(FaceExpression)が形の変化に気づけるよう、項目を変えたら上げる
MOTION_MANIFEST_VERSION: int = 1

# 読み戻しで、ボーンの付け根ではなく先の位置を比べる印(bone_positions のキーの末尾)
TIP_SUFFIX: str = ".tip"

# プレビュー: 一人称は Unity の Game ビューに近い横長、横・斜めは部屋の中から平行投影で写す
FIRST_PERSON_RESOLUTION: tuple[int, int] = (960, 540)
# 横・斜め・正面の図の中心と写す幅(m)。定義の PREVIEW_TARGET・PREVIEW_SPAN で変えられる(椅子の上に立つなど、背の高い姿勢を写すとき)。
# 既定は、立った人の上半身と、その前 0.35m の物(Gohassha の操作卓)の間
VIEW_TARGET = Vector((0.0, -0.35, 1.0))
VIEW_SPAN: float = 2.0
VIEWS: dict[str, Vector] = {
    "side": Vector((-1.6, 0.0, 0.0)),  # 右側から(ボタンへの前後の距離と高さが分かる)
    "quarter": Vector((1.0, -1.2, 0.7)),  # 左前・やや上から(ボタンに手が乗っているかが分かる)
    # 正面のやや左から、約 7 度見下ろす。Gohassha のリザルトのカメラ(ResultCamera。高さ 1.23m)に近い向き。
    # カメラを操作卓の上に置く(遠くに置くと部屋の前の壁で隠れる。平行投影なので距離で見え方は変わらない)
    "front": Vector((0.17, -0.60, 0.08)),
}

# 確認の画面(review/)で再生する動き(--motion)。姿勢とタイミングを見るためのものなので、速さを落として描く枚数を減らす
MOTION_FPS: int = 15
MOTION_CELL: int = 320  # 1コマの辺(ピクセル)
MOTION_COLUMNS: int = 12  # シートの1段に並べるコマ数。横に長すぎる画像はブラウザが開けないので折り返す
MOTION_VIEW_NAMES: dict[str, str] = {"side": "横", "quarter": "斜め前", "front": "正面"}  # 画面に出す、VIEWS の呼び名
MOTION_FIRST_PERSON_NAME = "一人称"


# ----------------------------------------------------------------------
# シーン
# ----------------------------------------------------------------------


@dataclass
class Rig:
    armature: bpy.types.Object
    meshes: list[bpy.types.Object]
    body: bpy.types.Object
    hand_verts: dict[str, list[int]]  # 左右の手の頂点番号(Body の中)
    foot_verts: dict[str, list[int]]  # 左右の足(Foot・Toes だけに付いた点)の頂点番号(Body の中)
    foot_rest: dict[str, list[Vector]]  # foot_verts の T ポーズの位置


def vertices_in_groups(body: bpy.types.Object, groups: tuple[str, ...], min_weight: float) -> list[int]:
    """groups のどれかに min_weight 以上で付いた頂点。素体によっては無いグループ(ウェイトの無い Toes など)は飛ばす."""
    indices = {body.vertex_groups[name].index for name in groups if name in body.vertex_groups}
    return [v.index for v in body.data.vertices if any(g.group in indices and g.weight >= min_weight for g in v.groups)]


def make_rig(armature: bpy.types.Object, meshes: list[bpy.types.Object]) -> Rig:
    if armature.matrix_world != Matrix.Identity(4):
        raise ValueError("アーマチュアが原点にない(ボーンの姿勢をワールドの座標で計算しているため、原点に置く前提)")
    body = next(obj for obj in meshes if obj.name == MESH_BODY)
    hand_verts: dict[str, list[int]] = {}
    foot_verts: dict[str, list[int]] = {}
    for side in SIDES:
        hand_verts[side] = vertices_in_groups(body, (f"{side}Hand",), HAND_WEIGHT_MIN)
        if not hand_verts[side]:
            raise ValueError(f"{side}Hand のウェイトを持つ頂点が Body に無い")
        foot_verts[side] = vertices_in_groups(body, (f"{side}Foot", f"{side}Toes"), FOOT_WEIGHT_MIN)
        if not foot_verts[side]:
            raise ValueError(f"{side}Foot・{side}Toes だけに付いた頂点が Body に無い")
    for pose_bone in armature.pose.bones:
        pose_bone.rotation_mode = "QUATERNION"
    # 組み立てた直後はポーズが付いていないので、ここで測った位置が T ポーズの足の位置になる
    foot_rest = {side: evaluated_points(body, foot_verts[side]) for side in SIDES}
    return Rig(armature, meshes, body, hand_verts, foot_verts, foot_rest)


@dataclass
class RoomMesh:
    """めり込みを測る相手のモデル1つ(RoomPart を読み込んだもの)."""

    name: str
    mesh: bpy.types.Object
    bvh: BVHTree
    to_local: Matrix
    tolerance: float


@dataclass
class Room:
    meshes: list[RoomMesh]
    points: dict[str, Vector]  # 全部のモデルの取り付け位置(人物の座標)


# 定義ファイルに書く項目。省略できる項目は getattr で読むので、名前を打ち間違えると黙って既定値になり、検査が弱まる
# (PENETRATION_IGNORE_BELOW_Z を打ち間違えると、低い所のめり込みを測らないまま通る)
REQUIRED_SETTINGS: tuple[str, ...] = ("CHARACTER", "FBX_NAME", "FPS", "POSES", "CLIPS")
OPTIONAL_SETTINGS: tuple[str, ...] = ("ROOM", "ROOM_FBX", "STAND", "FIRST_PERSON_CAMERA", "CHECK_CHARACTERS",
                                      "PENETRATION_IGNORE_BELOW_Z", "PREVIEW_TARGET", "PREVIEW_SPAN")
# 項目の名前にこれ以上似た大文字の名前は、打ち間違いとして止める。手本の定義の定数と項目の名前の類似度は最大 0.77
# (GO_POSES と POSES)、ありそうな打ち間違い(1〜2文字の抜け・入れ替え)は 0.89 以上だった
SETTING_TYPO_SIMILARITY: float = 0.85


def reject_misspelled_settings(anim) -> None:
    known = REQUIRED_SETTINGS + OPTIONAL_SETTINGS
    for name in dir(anim):
        if not name.isupper() or name in known:
            continue
        close = difflib.get_close_matches(name, known, n=1, cutoff=SETTING_TYPO_SIMILARITY)
        if close:
            raise ValueError(f"定義の {name} は {close[0]} の打ち間違いに見える(打ち間違いだと既定値のまま進む)。"
                             f"別の定数なら、項目の名前と似ない名前にする")


def room_parts(anim) -> tuple[RoomPart, ...]:
    """定義が置くモデルの一覧。ROOM(RoomPart の並び)か、1つだけなら ROOM_FBX と STAND で書く."""
    has_room = hasattr(anim, "ROOM")
    has_single = hasattr(anim, "ROOM_FBX") or hasattr(anim, "STAND")
    if has_room == has_single:
        raise ValueError("定義には ROOM(RoomPart の並び)か、ROOM_FBX と STAND のどちらか一方を書く")
    return tuple(anim.ROOM) if has_room else (RoomPart(anim.ROOM_FBX, anim.STAND),)


def import_room_part(room_dir: Path, part: RoomPart, origins: dict[str, Vector]) -> tuple[RoomMesh, dict[str, Vector]]:
    """モデルの FBX を、人物の足元が原点に来るようにずらして読み込む(人物は原点のまま動かさない).

    origins は先に読んだモデルの原点(人物の座標)。place_at で合わせる先に使い、このモデルの原点も書き足す。
    """
    path = room_dir / part.fbx
    if not path.exists():
        raise FileNotFoundError(f"モデルの FBX が無い: {path}(craft-model で書き出してから実行する)")
    before = set(bpy.data.objects)
    # FBX の読み込みはデータ API に無いので bpy.ops を使う。選択やアクティブに依存しない操作
    bpy.ops.import_scene.fbx(filepath=str(path))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    bpy.context.view_layer.update()

    def point(name: str) -> Vector:
        anchor = next((obj for obj in imported if obj.type == "EMPTY" and obj.name == name), None)
        if anchor is None:
            raise KeyError(f"{part.fbx} に取り付け位置 {name} が無い(ある: {sorted(obj.name for obj in imported if obj.type == 'EMPTY')})")
        return anchor.matrix_world.translation.copy()

    if part.place_at is not None:
        point_name, target = part.place_at
        if target not in origins:
            raise KeyError(f"{part.fbx} の place_at の合わせる先 {target} が、先に並べたモデルに無い(ある: {sorted(origins)})")
        offset = point(point_name) - origins[target]
    elif isinstance(part.stand, str):
        offset = point(part.stand)
    else:
        offset = Vector(part.stand)
    origins[Path(part.fbx).stem] = -offset
    for obj in imported:
        if obj.parent is None:
            obj.location -= offset
    bpy.context.view_layer.update()

    meshes = [obj for obj in imported if obj.type == "MESH" and obj.parent is None]
    if len(meshes) != 1:
        raise ValueError(f"{part.fbx} の一番上のメッシュが1つでない: {[obj.name for obj in meshes]}")
    mesh = meshes[0]
    points = {obj.name: obj.matrix_world.translation.copy() for obj in imported if obj.type == "EMPTY"}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    tolerance = PENETRATION_TOLERANCE if part.penetration_tolerance is None else part.penetration_tolerance
    return RoomMesh(Path(part.fbx).stem, mesh, BVHTree.FromObject(mesh, depsgraph), mesh.matrix_world.inverted(),
                    tolerance), points


def import_room(room_dir: Path, parts: tuple[RoomPart, ...]) -> Room:
    meshes: list[RoomMesh] = []
    points: dict[str, Vector] = {}
    origins: dict[str, Vector] = {}
    for part in parts:
        mesh, part_points = import_room_part(room_dir, part, origins)
        clash = set(points) & set(part_points)
        if clash:
            # 手を伸ばす先を名前で引くので、同じ名前が2つあるとどちらを狙うか決まらない
            raise ValueError(f"{part.fbx} の取り付け位置の名前が、ほかのモデルと重なる: {sorted(clash)}")
        meshes.append(mesh)
        points.update(part_points)
    return Room(meshes, points)


def update() -> None:
    bpy.context.view_layer.update()


# ----------------------------------------------------------------------
# 姿勢
# ----------------------------------------------------------------------


def rest_rotation(pose_bone: bpy.types.PoseBone) -> Matrix:
    return pose_bone.bone.matrix_local.to_3x3()


def apply_fk(rig: Rig, bones: dict[str, tuple[float, float, float]],
             hips: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> None:
    """T ポーズのキャラクターの軸での回転 R を、ボーンのローカルの回転 B^-1 R B に直して掛ける.

    Blender のポーズ行列は「親の変化 × B × ローカル」なので、ローカルを B^-1 R B にすると
    ボーンの向きは「親の変化 × R × B」になり、R がキャラクターの軸での回転として効く。
    腰(親の無い Hips)は hips だけ付け根をずらす。位置もローカル(B の軸)で持つので、B^-1 を掛けて直す。
    """
    unknown = set(bones) - {pose_bone.name for pose_bone in rig.armature.pose.bones}
    if unknown:
        raise ValueError(f"ボーンの名前が違う: {sorted(unknown)}")
    for pose_bone in rig.armature.pose.bones:
        pose_bone.location = (0.0, 0.0, 0.0)
        degrees = bones.get(pose_bone.name, (0.0, 0.0, 0.0))
        rotation = Euler([math.radians(a) for a in degrees], ROTATION_ORDER).to_matrix()
        rest = rest_rotation(pose_bone)
        pose_bone.rotation_quaternion = (rest.inverted() @ rotation @ rest).to_quaternion()
    if any(hips):
        root = rig.armature.pose.bones[ROOT_BONE]
        if root.parent is not None:
            raise ValueError(f"{ROOT_BONE} に親がある(腰をずらす計算は、親の無いボーンの前提)")
        root.location = rest_rotation(root).inverted() @ Vector(hips)
    update()


def frame_matrix(axis: Vector, second: Vector) -> Matrix:
    """axis と、axis に直交させた second で作る正規直交の基底(列が axis, second, axis × second)."""
    a = axis.normalized()
    b = (second - a * second.dot(a)).normalized()
    return Matrix((a, b, a.cross(b))).transposed()


def set_orientation(pose_bone: bpy.types.PoseBone, rest_frame: Matrix, posed_frame: Matrix) -> None:
    """ボーンの向きを、T ポーズでの基底 rest_frame が posed_frame へ重なる回転にする(付け根の位置はそのまま)."""
    rotation = posed_frame @ rest_frame.transposed()
    matrix = Matrix.Translation(pose_bone.head) @ (rotation @ rest_rotation(pose_bone)).to_4x4()
    pose_bone.matrix = matrix
    pose_bone.location = (0.0, 0.0, 0.0)
    update()


def rest_direction(pose_bone: bpy.types.PoseBone) -> Vector:
    return (pose_bone.bone.tail_local - pose_bone.bone.head_local).normalized()


def pose_arm(rig: Rig, side: str, wrist: Vector, pole: Vector, hand_dir: Vector | None, palm: Vector | None = DOWN) -> None:
    """肩から手首までを2関節の IK で解き、手を hand_dir へ向けて手のひらを palm へ向ける(既定は下).

    肘は「T ポーズで前へ曲がる軸」が、肩・肘・手首の作る面の法線に重なるように向ける。こうすると前腕の回転は
    曲げ伸ばしだけになり、Unity の Humanoid の前腕の筋肉(曲げ伸ばし・ひねり)にそのまま移る。
    hand_dir と palm を None にすると、前腕をねじらず、手は前腕の延長のまま(手首を曲げない)。
    """
    bones = rig.armature.pose.bones
    upper, lower, hand = bones[f"{side}UpperArm"], bones[f"{side}LowerArm"], bones[f"{side}Hand"]
    shoulder = upper.head.copy()
    len_upper, len_lower = upper.bone.length, lower.bone.length
    span = wrist - shoulder
    dist = span.length
    if dist > (len_upper + len_lower) * MAX_REACH_RATIO:
        raise ValueError(f"{side} の手が届かない: 肩から手首の狙いまで {dist:.3f}m、腕は {len_upper + len_lower:.3f}m。"
                         "前かがみ・ひねり・肩の前への出しを増やす")

    axis = span / dist
    along = (len_upper ** 2 + dist ** 2 - len_lower ** 2) / (2.0 * dist)
    height = math.sqrt(max(len_upper ** 2 - along ** 2, 0.0))
    pole_perp = (pole - axis * pole.dot(axis)).normalized()
    elbow = shoulder + axis * along + pole_perp * height

    upper_dir = (elbow - shoulder).normalized()
    lower_dir = (wrist - elbow).normalized()
    hinge = upper_dir.cross(lower_dir)
    if hinge.length < STRAIGHT_ARM_EPSILON:
        hinge = upper_dir.cross(-pole_perp)
    rest_upper = rest_direction(upper)
    rest_hinge = rest_upper.cross(FORWARD)  # T ポーズで前腕を前へ曲げる回転軸

    set_orientation(upper, frame_matrix(rest_upper, rest_hinge), frame_matrix(upper_dir, hinge))

    # 前腕は曲げ伸ばしの面のままだと手のひらが横を向く。手のひらを palm へ向けるねじれの一部を前腕に持たせる
    lower_rest_frame = frame_matrix(rest_direction(lower), rest_hinge)
    lower_frame = frame_matrix(lower_dir, hinge)
    palm_now = lower_frame @ lower_rest_frame.transposed() @ REST_PALM
    if hand_dir is None or palm is None:
        # 手首を曲げない: 前腕は曲げ伸ばしの面のまま、手は前腕と同じ向き
        set_orientation(lower, lower_rest_frame, lower_frame)
        set_orientation(hand, frame_matrix(rest_direction(hand), REST_PALM), frame_matrix(lower_dir, palm_now))
    else:
        palm_goal = (palm - lower_dir * palm.dot(lower_dir)).normalized()
        twist = math.atan2(palm_now.cross(palm_goal).dot(lower_dir), palm_now.dot(palm_goal))
        twisted_hinge = Matrix.Rotation(twist * FOREARM_TWIST_SHARE, 3, lower_dir) @ hinge
        set_orientation(lower, lower_rest_frame, frame_matrix(lower_dir, twisted_hinge))
        set_orientation(hand, frame_matrix(rest_direction(hand), REST_PALM), frame_matrix(hand_dir, palm))

    miss = (lower.tail - wrist).length
    if miss > CONTACT_TOLERANCE:
        raise RuntimeError(f"{side} の IK が手首の狙いから {miss * 1000:.1f}mm ずれた(計算の誤り)")


def pose_leg(rig: Rig, side: str) -> str:
    """腰をずらした姿勢で、股から足首までを2関節の IK で解き、足首を T ポーズの位置へ戻す(膝は前へ曲げる).

    足は T ポーズの向きに戻し、足の裏を地面に着けたままにする。腕(pose_arm)と同じく、膝は
    「T ポーズで脛を後ろへ曲げる軸」が股・膝・足首の面の法線に重なるように向け、脚のひねりを出さない。
    """
    bones = rig.armature.pose.bones
    upper, lower, foot = bones[f"{side}UpperLeg"], bones[f"{side}LowerLeg"], bones[f"{side}Foot"]
    hip = upper.head.copy()
    ankle = foot.bone.head_local.copy()
    len_upper, len_lower = upper.bone.length, lower.bone.length
    span = ankle - hip
    dist = span.length
    if dist > (len_upper + len_lower) * MAX_REACH_RATIO:
        raise ValueError(f"{side} の足が地面に届かない: 股から足首まで {dist:.3f}m、脚は {len_upper + len_lower:.3f}m。"
                         "Pose.hips をもっと下げる")

    axis = span / dist
    along = (len_upper ** 2 + dist ** 2 - len_lower ** 2) / (2.0 * dist)
    height = math.sqrt(max(len_upper ** 2 - along ** 2, 0.0))
    pole_perp = (FORWARD - axis * FORWARD.dot(axis)).normalized()
    knee = hip + axis * along + pole_perp * height

    upper_dir = (knee - hip).normalized()
    lower_dir = (ankle - knee).normalized()
    hinge = upper_dir.cross(lower_dir)
    if hinge.length < STRAIGHT_ARM_EPSILON:
        hinge = upper_dir.cross(-pole_perp)
    rest_upper = rest_direction(upper)
    rest_hinge = rest_upper.cross(BACKWARD)  # T ポーズで脛を後ろへ曲げる(膝を前へ出す)回転軸
    set_orientation(upper, frame_matrix(rest_upper, rest_hinge), frame_matrix(upper_dir, hinge))
    set_orientation(lower, frame_matrix(rest_direction(lower), rest_hinge), frame_matrix(lower_dir, hinge))
    set_orientation(foot, Matrix.Identity(3), Matrix.Identity(3))

    miss = (lower.tail - ankle).length
    if miss > CONTACT_TOLERANCE:
        raise RuntimeError(f"{side} の脚の IK が足首から {miss * 1000:.1f}mm ずれた(脛の先と足の付け根が離れているか、計算の誤り)")
    knee_angle = math.degrees(upper_dir.angle(lower_dir))
    return f"{side} 膝の曲げ {knee_angle:.0f} 度"


def feet_planted(pose: Pose) -> bool:
    """脚を IK で解いて足を T ポーズの位置に残す姿勢か(腰をずらし、plant_feet が True)."""
    return pose.plant_feet and any(pose.hips)


def plant_feet(rig: Rig, pose: Pose, name: str) -> list[str]:
    """腰をずらした姿勢(Pose.hips が 0 以外)のとき、両足を T ポーズの位置に残す。腰が動かない姿勢・plant_feet が
    False の姿勢(脚は bones の角度のまま)では何もしない."""
    if not feet_planted(pose):
        return []
    written = sorted(set(pose.bones) & set(LEG_BONES))
    if written:
        raise ValueError(f"{name}: 腰をずらす姿勢(hips)では脚を IK で解くので、bones に脚のボーン {written} を書かない")
    return [pose_leg(rig, side) for side in SIDES]


def evaluated_points(obj: bpy.types.Object, indices: list[int] | None = None) -> list[Vector]:
    """ポーズを反映したメッシュの頂点(ワールド座標)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    matrix = evaluated.matrix_world.copy()
    vertices = mesh.vertices
    points = [matrix @ vertices[i].co for i in (indices if indices is not None else range(len(vertices)))]
    evaluated.to_mesh_clear()
    return points


def lowest_hand_point(rig: Rig, side: str) -> Vector:
    return min(evaluated_points(rig.body, rig.hand_verts[side]), key=lambda p: p.z)


@dataclass
class ArmSolved:
    """腕を IK で置いた結果。note はログの1行、pole は IK に渡した肘の向き(キーの間を混ぜるときに使う)."""

    note: str
    pole: Vector


def solve_reach(rig: Rig, reach: Reach, target: Vector) -> ArmSolved:
    """手の最も低い点が target の真上・sink だけ下に来るよう、手首の狙いを測りながら直す."""
    bones = rig.armature.pose.bones
    shoulder = bones[f"{reach.side}UpperArm"].head.copy()
    hand_len = bones[f"{reach.side}Hand"].bone.length
    aim = target + Vector(reach.offset)
    toward = Vector((aim.x - shoulder.x, aim.y - shoulder.y, 0.0)).normalized()
    pitch = math.radians(reach.hand_pitch)
    hand_dir = Vector((toward.x * math.cos(pitch), toward.y * math.cos(pitch), -math.sin(pitch)))
    goal = aim + Vector((0.0, 0.0, -reach.sink))

    wrist = goal - hand_dir * hand_len * PALM_RATIO + Vector((0.0, 0.0, INITIAL_WRIST_LIFT))
    for iteration in range(1, CONTACT_MAX_ITERATIONS + 1):
        pose_arm(rig, reach.side, wrist, Vector(reach.pole), hand_dir)
        error = goal - lowest_hand_point(rig, reach.side)
        if error.length <= CONTACT_TOLERANCE:
            reach_ratio = (wrist - shoulder).length / (bones[f"{reach.side}UpperArm"].bone.length + bones[f"{reach.side}LowerArm"].bone.length)
            return ArmSolved(f"{reach.target} sink={reach.sink:+.3f} 誤差 {error.length * 1000:.2f}mm({iteration} 回)"
                             f"腕の伸び {reach_ratio:.0%}", Vector(reach.pole))
        wrist += error
    raise RuntimeError(f"{reach.target}: 手の最も低い点を狙いへ合わせきれない(残り {error.length * 1000:.1f}mm)")


def solve_hand_at(rig: Rig, hand: HandAt) -> ArmSolved:
    """HandAt の位置と向きを胸(Chest)の動きに合わせて動かし、腕を IK で解く."""
    chest = rig.armature.pose.bones["Chest"]
    follow = chest.matrix @ chest.bone.matrix_local.inverted()  # T ポーズの位置 → 胸の動きを反映した位置
    turn = follow.to_3x3()
    hand_dir = (turn @ Vector(hand.hand_dir)).normalized()
    palm = turn @ Vector(hand.palm)
    if abs(palm.normalized().dot(hand_dir)) > PALM_PARALLEL_LIMIT:
        raise ValueError(f"{hand.side} の手: palm が hand_dir とほぼ平行で、手のひらの向きが決まらない")
    wrist = follow @ Vector(hand.wrist)
    pole = turn @ Vector(hand.pole)
    pose_arm(rig, hand.side, wrist, pole, hand_dir, palm.normalized())
    return ArmSolved(arm_note(rig, hand.side, wrist), pole)


def arm_note(rig: Rig, side: str, wrist: Vector) -> str:
    bones = rig.armature.pose.bones
    reach = (wrist - bones[f"{side}UpperArm"].head).length / (
        bones[f"{side}UpperArm"].bone.length + bones[f"{side}LowerArm"].bone.length)
    return f"{side} 手首 ({wrist.x:+.3f},{wrist.y:+.3f},{wrist.z:+.3f}) 腕の伸び {reach:.0%}"


# 手のひらを水平にするとき、前腕を水平に倒した向きがこれより短いなら(前腕がほぼ真上・真下)、手の向きが決まらないので倒さない
FLAT_HAND_MIN_HORIZONTAL: float = 1.0e-4


def place_arm(rig: Rig, side: str, wrist: Vector, pole: Vector, flat: bool) -> None:
    """手首を wrist へ置く。flat なら手のひらを水平・下向きにし、手を前腕を水平に倒した向きへ向ける(PandoraJack の手の置き方)."""
    pose_arm(rig, side, wrist, pole, None, None)
    if not flat:
        return
    lower = rig.armature.pose.bones[f"{side}LowerArm"]
    across = lower.tail - lower.head
    across.z = 0.0
    if across.length > FLAT_HAND_MIN_HORIZONTAL:
        pose_arm(rig, side, wrist, pole, across.normalized(), DOWN)


def solve_wrist_at(rig: Rig, hand: WristAt) -> ArmSolved:
    wrist = Vector(hand.wrist)
    place_arm(rig, hand.side, wrist, Vector(hand.pole), hand.flat)
    return ArmSolved(arm_note(rig, hand.side, wrist), Vector(hand.pole))


def solve_elbow_at(rig: Rig, hand: ElbowAt) -> ArmSolved:
    """肘の位置(左右と高さ)と前腕の向きから手首を決めて置く。肘の前後は、いまの姿勢の肩から上腕の長さちょうどの位置."""
    bones = rig.armature.pose.bones
    upper, lower = bones[f"{hand.side}UpperArm"], bones[f"{hand.side}LowerArm"]
    shoulder = upper.head.copy()
    dx, dz = shoulder.x - hand.elbow_x, shoulder.z - hand.elbow_z
    remain = upper.bone.length ** 2 - dx * dx - dz * dz
    if remain < 0.0:
        raise ValueError(f"{hand.side} の肘の位置 (x={hand.elbow_x}, z={hand.elbow_z}) が、肩から上腕の長さより遠い")
    elbow = Vector((hand.elbow_x, shoulder.y - math.sqrt(remain), hand.elbow_z))
    wrist = elbow + Vector(hand.fore).normalized() * lower.bone.length
    # 肘の向きは肩から肘への向き(PandoraJack の wrist_from_elbow と同じ。キーの間ではこの向きを混ぜる)
    pole = elbow - shoulder
    place_arm(rig, hand.side, wrist, pole, hand.flat)
    return ArmSolved(f"{arm_note(rig, hand.side, wrist)} 肘 ({elbow.x:+.3f},{elbow.y:+.3f},{elbow.z:+.3f})", pole)


# 手の置き方ごとの解き方(anim_api の Hand)。置き方を足すときは、ここに1つ足す
HAND_SOLVERS: dict[type, Callable[[Rig, object], ArmSolved]] = {
    HandAt: solve_hand_at,
    WristAt: solve_wrist_at,
    ElbowAt: solve_elbow_at,
}


def solve_hand(rig: Rig, hand: object) -> ArmSolved:
    solver = HAND_SOLVERS.get(type(hand))
    if solver is None:
        raise TypeError(f"Pose.hands に書けない物: {type(hand).__name__}(書けるもの: {[t.__name__ for t in HAND_SOLVERS]})")
    return solver(rig, hand)


@dataclass
class ArmTarget:
    """IK で置いた腕を、キーの間で混ぜられる形にしたもの(Clip.solve_every_frame 用).

    置き方(HandAt・WristAt・ElbowAt・Reach)によらず同じ形にするので、書き方の違う腕どうしでも混ぜられる
    (PandoraJack の build_anims の resolve と同じ考え)。
    """

    wrist: Vector
    pole: Vector  # IK に渡した肘の向き(長さはそのまま混ぜる。PandoraJack と同じ)
    hand: Quaternion  # 手の T ポーズからの回転(キャラクターの軸)


def read_arm_target(rig: Rig, side: str, pole: Vector) -> ArmTarget:
    """いまの腕の姿勢(手首の位置・手の向き)と、IK に渡した肘の向きを ArmTarget にする."""
    bones = rig.armature.pose.bones
    hand = bones[f"{side}Hand"]
    rotation = (hand.matrix.to_3x3() @ rest_rotation(hand).inverted()).to_quaternion()
    return ArmTarget(bones[f"{side}LowerArm"].tail.copy(), pole.copy(), rotation)


@dataclass
class Solved:
    """解いた姿勢。ボーンごとの回転と、腰(Hips)の付け根のずらし(ボーンのローカル).

    pose と arms は Clip.solve_every_frame でキーの間を混ぜるときに使う(元の姿勢と、IK で置いた腕の結果)。
    """

    rotations: dict[str, Quaternion]
    root_location: Vector
    pose: Pose
    arms: dict[str, ArmTarget]


def solve_pose(rig: Rig, name: str, pose: Pose, room: Room) -> Solved:
    apply_fk(rig, pose.bones, pose.hips)
    sides = [h.side for h in pose.hands] + ([pose.reach.side] if pose.reach is not None else [])
    if len(sides) != len(set(sides)):
        raise ValueError(f"{name}: 同じ手を reach と hands で2回以上置いている: {sides}")
    # 脚を先に解く(腰が動くと胸も動くので、胸に追従する手はそのあとで置く。脚は手の位置に影響しない)
    notes = plant_feet(rig, pose, name)
    arms: dict[str, ArmSolved] = {}
    if pose.reach is not None:
        if pose.reach.target not in room.points:
            raise KeyError(f"{name}: モデルの FBX に取り付け位置 {pose.reach.target} が無い(ある: {sorted(room.points)})")
        arms[pose.reach.side] = solve_reach(rig, pose.reach, room.points[pose.reach.target])
    for hand in pose.hands:
        arms[hand.side] = solve_hand(rig, hand)
    notes += [arm.note for arm in arms.values()]
    print(f"  [姿勢] {name}" + (f": {' / '.join(notes)}" if notes else ""))
    bones = rig.armature.pose.bones
    return Solved({pose_bone.name: pose_bone.rotation_quaternion.copy() for pose_bone in bones},
                  bones[ROOT_BONE].location.copy(), pose,
                  {side: read_arm_target(rig, side, arm.pole) for side, arm in arms.items()})


# ----------------------------------------------------------------------
# クリップ
# ----------------------------------------------------------------------


def key_parts(key: tuple) -> tuple[int, str, str]:
    """Clip.keys の1つを (フレーム, ポーズ名, つなぎ方) に分ける(つなぎ方は省略できる)."""
    if len(key) == 2:
        return key[0], key[1], BEZIER
    if len(key) == 3:
        return key[0], key[1], key[2]
    raise ValueError(f"キーは (フレーム, ポーズ名) か (フレーム, ポーズ名, つなぎ方): {key!r}")


def check_clip(name: str, clip: Clip, poses: dict) -> None:
    keys = [key_parts(key) for key in clip.keys]
    frames = [frame for frame, _, _ in keys]
    if len(frames) < 2 or frames[0] != 0 or any(b <= a for a, b in zip(frames, frames[1:])):
        raise ValueError(f"{name}: キーのフレームは 0 から始めて増える順に2つ以上並べる: {frames}")
    missing = [pose for _, pose, _ in keys if pose not in poses]
    if missing:
        raise KeyError(f"{name}: 定義に無い姿勢 {missing}")
    unknown = [interp for _, _, interp in keys if interp not in INTERPOLATIONS]
    if unknown:
        raise ValueError(f"{name}: 未知のつなぎ方 {unknown}(使えるもの: {INTERPOLATIONS})")
    if clip.loop and keys[0][1] != keys[-1][1]:
        raise ValueError(f"{name}: ループのクリップは最初と最後を同じ姿勢にする")
    outside = [frame for frame in clip.preview if not 0 <= frame <= frames[-1]]
    if outside:
        raise ValueError(f"{name}: プレビューのフレームがクリップの外: {outside}")


def insert_pose_keys(rig: Rig, frame: int, rotations: dict[str, Quaternion], root_location: Vector,
                     previous: dict[str, Quaternion]) -> None:
    """全ボーンの回転と腰の位置のキーを打つ。四元数は直前のキーと同じ側にそろえる(反対側だと遠回りに補間される)."""
    for pose_bone in rig.armature.pose.bones:
        q = rotations[pose_bone.name].copy()
        if pose_bone.name in previous and previous[pose_bone.name].dot(q) < 0.0:
            q.negate()
        previous[pose_bone.name] = q
        pose_bone.rotation_quaternion = q
        pose_bone.keyframe_insert("rotation_quaternion", frame=frame, group=pose_bone.name)
        if pose_bone.parent is None:
            # 腰の位置は、姿勢が腰をずらさない限り 0 を明示的に打つ(しゃがむ姿勢だけ下がる)。
            # Unity では取り込みでルートの高さ・水平位置を Bake Into Pose にするので、下がった分は体の姿勢に残り、
            # GameObject は動かない(Gohassha の MotionClipSync)
            pose_bone.location = root_location
            pose_bone.keyframe_insert("location", frame=frame, group=pose_bone.name)


def new_action(rig: Rig, name: str) -> bpy.types.Action:
    action = bpy.data.actions.new(name)
    action.use_fake_user = True  # 別の Action に切り替えても消えないように
    rig.armature.animation_data_create().action = action
    return action


def build_action(rig: Rig, name: str, clip: Clip, solved: dict[str, Solved]) -> bpy.types.Action:
    """キーのフレームに姿勢を打つ(Clip.solve_every_frame なら、全フレームで解き直して打つ)."""
    if clip.solve_every_frame:
        return build_action_every_frame(rig, name, clip, solved)
    action = new_action(rig, name)
    previous: dict[str, Quaternion] = {}
    for frame, pose_name, _ in map(key_parts, clip.keys):
        insert_pose_keys(rig, frame, solved[pose_name].rotations, solved[pose_name].root_location, previous)

    # つなぎ方は、キーを全部打ってから付ける(キーを足すと前後の取っ手が計算し直されるため)
    modes = {frame: INTERPOLATION_TABLE[interp] for frame, _, interp in map(key_parts, clip.keys)}
    for fcurve in action.fcurves:
        for point in fcurve.keyframe_points:
            mode = modes[round(point.co.x)]
            point.interpolation = mode.blender_interpolation
            point.easing = mode.blender_easing
    return action


def lerp_degrees(a: dict[str, tuple[float, float, float]], b: dict[str, tuple[float, float, float]],
                 s: float) -> dict[str, tuple[float, float, float]]:
    """ボーンごとの角度(Pose.bones)を割合 s で混ぜる。片方にしか無いボーンは、もう片方を 0 とみなす."""
    zero = (0.0, 0.0, 0.0)
    return {name: tuple(p + (q - p) * s for p, q in zip(a.get(name, zero), b.get(name, zero))) for name in set(a) | set(b)}


def check_blendable(name: str, frame0: int, frame1: int, a: Solved, b: Solved) -> None:
    """毎フレーム解き直すクリップで、つながる2つのキーが混ぜられる組か(手の置き方・脚の解き方がそろっているか)."""
    where = f"{name}: フレーム {frame0} → {frame1}"
    if set(a.arms) != set(b.arms):
        raise ValueError(f"{where} で、IK で置く手が違う({sorted(a.arms)} → {sorted(b.arms)})。毎フレーム解き直すクリップでは"
                         "つながるキーで同じ手を IK で置く")
    if feet_planted(a.pose) != feet_planted(b.pose):
        raise ValueError(f"{where} で、脚の解き方が違う(足を床に残す IK と、bones の角度)。plant_feet と hips をそろえる")


def build_action_every_frame(rig: Rig, name: str, clip: Clip, solved: dict[str, Solved]) -> bpy.types.Action:
    """全フレームで、前後のキーの「角度・腰の位置・手首の位置と手の向き」を混ぜてから解き直し、キーを打つ.

    ボーンごとの回転を補間すると、脚の角度の合計が保たれず(着地で足が傾いて沈む)、手首も狙った軌道を外れる
    (PandoraJack の build_anims.py の _lerp_resolved)。混ぜてから解けば、そのずれが出ない。
    """
    keys = [key_parts(key) for key in clip.keys]
    for (f0, p0, _), (f1, p1, _) in zip(keys, keys[1:]):
        check_blendable(name, f0, f1, solved[p0], solved[p1])
    action = new_action(rig, name)
    previous: dict[str, Quaternion] = {}
    bones = rig.armature.pose.bones
    segment = 0
    for frame in clip_frames(clip):
        while segment + 2 < len(keys) and keys[segment + 1][0] <= frame:
            segment += 1
        (f0, p0, interp), (f1, p1, _) = keys[segment], keys[segment + 1]
        a, b = solved[p0], solved[p1]
        s = INTERPOLATION_TABLE[interp].easing(min(max((frame - f0) / (f1 - f0), 0.0), 1.0))
        apply_fk(rig, lerp_degrees(a.pose.bones, b.pose.bones, s), tuple(Vector(a.pose.hips).lerp(Vector(b.pose.hips), s)))
        if feet_planted(a.pose):
            for side in SIDES:
                pose_leg(rig, side)
        for side, arm0 in a.arms.items():
            arm1 = b.arms[side]
            hand = arm0.hand.slerp(arm1.hand, s)
            pose_arm(rig, side, arm0.wrist.lerp(arm1.wrist, s), arm0.pole.lerp(arm1.pole, s),
                     hand @ rest_direction(bones[f"{side}Hand"]), hand @ REST_PALM)
        insert_pose_keys(rig, frame, {pose_bone.name: pose_bone.rotation_quaternion.copy() for pose_bone in bones},
                         bones[ROOT_BONE].location.copy(), previous)

    # 全フレームにキーがあるので、キーの間は直線でつなぐ(Unity はフレームごとに読むので、間の形は再生に影響しない)
    for fcurve in action.fcurves:
        for point in fcurve.keyframe_points:
            point.interpolation = "LINEAR"
    return action


def clip_frames(clip: Clip) -> range:
    return range(clip.keys[0][0], clip.keys[-1][0] + 1)


def report_contact(rig: Rig, room: Room, clip: Clip, action: bpy.types.Action, poses: dict) -> str | None:
    """手を伸ばすクリップで、手が狙う点に触れる瞬間と、フレームごとの押し込みの深さ(mm)を測る.

    Unity 側でボタンのキャップを手に合わせて沈めるときの値になる(GandhiPressBtn の CONTACT_TIME と CAP_DEPTH)。
    """
    reaches = {(poses[pose].reach.side, poses[pose].reach.target)
               for _, pose, _ in map(key_parts, clip.keys) if poses[pose].reach is not None}
    if not reaches:
        return None
    if len(reaches) > 1:
        raise ValueError(f"1本のクリップで手を伸ばす先は1つにする: {sorted(reaches)}")
    side, target_name = reaches.pop()
    target = room.points[target_name]

    def depth_at(frame: int, subframe: float = 0.0) -> float | None:
        rig.armature.animation_data.action = action
        bpy.context.scene.frame_set(frame, subframe=subframe)
        low = lowest_hand_point(rig, side)
        if Vector((low.x - target.x, low.y - target.y)).length > CONTACT_RADIUS:
            return None
        return target.z - low.z

    depths = {frame: depth_at(frame) for frame in clip_frames(clip)}
    touching = [frame for frame, depth in depths.items() if depth is not None and depth >= 0.0]
    if not touching:
        raise RuntimeError(f"{target_name}: 手が一度も触れない")
    contact = float(touching[0])
    for step in range(1, CONTACT_SUBFRAMES):
        depth = depth_at(touching[0] - 1, step / CONTACT_SUBFRAMES)
        if depth is not None and depth >= 0.0:
            contact = touching[0] - 1 + step / CONTACT_SUBFRAMES
            break
    last = key_parts(clip.keys[-1])[0]
    table = " ".join(f"{frame}:{depths[frame] * 1000:.0f}" for frame in range(touching[0], touching[-1] + 2))
    return (f"{target_name}({side}) 触れる {contact:.1f} フレーム(正規化 {contact / last:.4f})/ "
            f"押し込み(mm) {table} / 全長 {last} フレーム")


def play(rig: Rig, action: bpy.types.Action, frame: int) -> None:
    rig.armature.animation_data.action = action
    bpy.context.scene.frame_set(frame)


def max_penetration(rig: Rig, room: Room, ignore_below_z: float) -> dict[str, float]:
    """人物の頂点がモデルの面の裏側へ入り込んだ深さの最大(モデルの名前 → 深さ。面の近くの点だけを見る).

    深さは最も近い面からの距離で測る。薄い部品(クッションなど)に深く入った点は、反対側の面に近いので浅く測られる
    (PandoraJack の QA.md)。薄い部品への沈み込みは、この値を当てにせずプレビューで見る。
    """
    deepest = {mesh.name: 0.0 for mesh in room.meshes}
    for obj in rig.meshes:
        for point in evaluated_points(obj):
            if point.z < ignore_below_z:
                continue
            for mesh in room.meshes:
                local = mesh.to_local @ point
                nearest, normal, _, _ = mesh.bvh.find_nearest(local, PENETRATION_SEARCH)
                if nearest is not None:
                    deepest[mesh.name] = max(deepest[mesh.name], -(local - nearest).dot(normal))
    return deepest


def check_penetration(rig: Rig, room: Room, name: str, frames: range, set_frame: Callable[[int], None],
                      ignore_below_z: float) -> str:
    """全フレームで、体がモデルへめり込んでいないかを測る。モデルごとの許容(RoomPart.penetration_tolerance)で止める."""
    worst = {mesh.name: (0.0, 0) for mesh in room.meshes}
    for frame in frames:
        set_frame(frame)
        for mesh_name, depth in max_penetration(rig, room, ignore_below_z).items():
            if depth > worst[mesh_name][0]:
                worst[mesh_name] = (depth, frame)
    for mesh in room.meshes:
        depth, frame = worst[mesh.name]
        if depth > mesh.tolerance:
            raise RuntimeError(f"{name}: フレーム {frame} で体が {mesh.name} に {depth * 1000:.1f}mm めり込む"
                               f"(許容 {mesh.tolerance * 1000:.0f}mm)")
    if len(room.meshes) == 1:
        depth, frame = worst[room.meshes[0].name]
        return f"最大 {depth * 1000:.1f}mm(フレーム {frame})"
    return " / ".join(f"{mesh_name} 最大 {depth * 1000:.1f}mm(フレーム {frame})" for mesh_name, (depth, frame) in worst.items())


def moves_feet(clip: Clip, poses: dict) -> bool:
    """足を床から動かすクリップか(plant_feet が False の姿勢を使う。脚は角度で書くので、足の位置は測れない)."""
    return any(not poses[pose].plant_feet for _, pose, _ in map(key_parts, clip.keys))


def check_feet(rig: Rig, name: str, clip: Clip, action: bpy.types.Action, poses: dict) -> str:
    """全フレームで、足が T ポーズの位置から動いていないか(浮く・沈む・滑る)を測る.

    腰を下げる姿勢は、キーでは IK で足を戻すが、キーの間は回転の補間なので足が少し動く。
    腰を動かさないクリップでは脚に触らないので、常に 0 になる。足を床から動かすクリップ(plant_feet=False)は測らない。
    """
    if moves_feet(clip, poses):
        return "足を動かすクリップ(plant_feet=False の姿勢がある)なので測らない"
    worst, worst_at = 0.0, ""
    for frame in clip_frames(clip):
        play(rig, action, frame)
        for side in SIDES:
            points = evaluated_points(rig.body, rig.foot_verts[side])
            slip = max((p - rest).length for p, rest in zip(points, rig.foot_rest[side]))
            if slip > worst:
                worst, worst_at = slip, f"フレーム {frame} の {side}"
    if worst > FOOT_SLIP_TOLERANCE:
        raise RuntimeError(f"{name}: {worst_at} で足が T ポーズの位置から {worst * 1000:.1f}mm 動いた"
                           f"(許容 {FOOT_SLIP_TOLERANCE * 1000:.0f}mm)。腰を下げる量を変えるキーの間を詰めるか、間に姿勢を足す")
    return f"最大 {worst * 1000:.1f}mm" + (f"({worst_at})" if worst_at else "")


def thumb_tips(armature: bpy.types.Object) -> dict[str, float]:
    """親指のボーンの長さ(読み戻しで親指の先を比べるため。付け根は親指を回しても動かないので比べても意味がない)."""
    return {name: armature.data.bones[name].length for name in THUMB_BONES if name in armature.data.bones}


def tip_position(armature: bpy.types.Object, bone: str, length: float) -> Vector:
    """ボーンの付け根から、ボーンの向きへ length だけ進んだ点(ワールド).

    FBX にはボーンの尾が保存されず、読み込みで尾の長さを推測し直す(親指は 56mm → 64mm になった)。
    向きは保たれるので、尾の位置ではなく「付け根 + 向き × 元の長さ」で比べる。
    素立ちも書き出し時のポーズに置き換わるので、素立ちを基準にした変形の行列でも比べられない。
    """
    pose_bone = armature.pose.bones[bone]
    head = armature.matrix_world @ pose_bone.head
    tail = armature.matrix_world @ pose_bone.tail
    return head + (tail - head).normalized() * length


def bone_positions(rig: Rig, tips: dict[str, float]) -> dict[str, Vector]:
    """読み戻しで比べる位置。手首・頭・足首の付け根と、親指があれば親指の先."""
    bones = rig.armature.pose.bones
    positions = {name: rig.armature.matrix_world @ bones[name].head for name in ROUNDTRIP_BONES}
    for name, length in tips.items():
        positions[f"{name}{TIP_SUFFIX}"] = tip_position(rig.armature, name, length)
    return positions


# ----------------------------------------------------------------------
# プレビュー
# ----------------------------------------------------------------------


def render_first_person(path: str, camera_def: dict, hidden: list[bpy.types.Object],
                        resolution: tuple[int, int] = FIRST_PERSON_RESOLUTION) -> None:
    """Unity の一人称のカメラと同じ位置・向き・視野で描く。自分の頭(カメラのカリングで消している物)は隠す."""
    scene = bpy.context.scene
    camera_data = bpy.data.cameras.new("FirstPersonCamera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(camera_def["fov_y"])
    camera_data.clip_start = 0.01
    camera = bpy.data.objects.new("FirstPersonCamera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = camera_def["position"]
    pitch = math.radians(camera_def["pitch_down"])
    look = Vector((0.0, -math.cos(pitch), -math.sin(pitch)))  # 正面(-Y)から下げた向き
    camera.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()

    size = (scene.render.resolution_x, scene.render.resolution_y)
    scene.render.resolution_x, scene.render.resolution_y = resolution
    for obj in hidden:
        obj.hide_render = True
    scene.camera = camera
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    for obj in hidden:
        obj.hide_render = False
    scene.render.resolution_x, scene.render.resolution_y = size
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)


def check_expressions(clips: dict, expressions: ExpressionSwitch) -> None:
    """クリップの表情が人物の expressions にあるか(打ち間違えると、Unity で表情が切り替わらないまま気づけない)."""
    unknown = {name: clip.expression for name, clip in clips.items()
               if clip.expression is not None and clip.expression not in expressions.names()}
    if unknown:
        raise KeyError(f"クリップの表情が人物の expressions に無い: {unknown}(ある: {sorted(expressions.names())})")


def write_motion_manifest(path: Path, anim, clips: dict) -> Path:
    """クリップの一覧と、クリップごとの表情を JSON に書く.

    クリップと表情の組み合わせの正は anim_defs.py の Clip.expression で、Unity はこの JSON を読んで表情を切り替える
    (FaceExpression の Motion Manifest)。Animator の状態ごとに表情を手で書くと、定義と食い違っても気づけないため。
    """
    data = {
        "version": MOTION_MANIFEST_VERSION,
        "character": anim.CHARACTER,
        "fbx": f"{anim.FBX_NAME}.fbx",
        "fps": anim.FPS,
        # expression は表情が無ければ空文字(Unity の JsonUtility は null を空文字として読むので、最初からそろえる)
        "clips": [{"name": name, "frames": key_parts(clip.keys[-1])[0], "loop": clip.loop,
                   "expression": clip.expression or ""} for name, clip in clips.items()],
    }
    write_and_confirm(path, lambda: path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"))
    return path


def render_previews(out_dir: Path, rig: Rig, actions: dict, clips: dict, camera_def: dict | None,
                    expressions: ExpressionSwitch, target: Vector = VIEW_TARGET, span: float = VIEW_SPAN) -> list[str]:
    """クリップごとの preview のフレームを、横・斜め前・正面から描く(target を中心に span の幅)。
    camera_def(FIRST_PERSON_CAMERA)があれば一人称も描く."""
    setup_clip_render()
    out_dir.mkdir(parents=True, exist_ok=True)
    own_head = own_head_meshes(rig)
    paths = []
    for name, clip in clips.items():
        show_expression(clip, expressions)
        for frame in clip.preview:
            play(rig, actions[name], frame)
            for view, offset in VIEWS.items():
                path = str(out_dir / f"{name}_{frame:03d}_{view}.png")
                render_view(path, target + offset, target, span)
                paths.append(path)
            if camera_def is not None:
                path = str(out_dir / f"{name}_{frame:03d}_fp.png")
                render_first_person(path, camera_def, own_head)
                paths.append(path)
    expressions.set(None)
    return paths


def setup_clip_render(resolution: int = PREVIEW_RESOLUTION) -> None:
    setup_render(resolution)
    # 天井と壁が部屋の中に影を落として暗くなるので、影は切る
    bpy.context.scene.display.shading.show_shadows = False


def show_expression(clip: Clip, expressions: ExpressionSwitch) -> None:
    expressions.set(clip.expression)
    # 表情を付けたクリップは顔テクスチャを見せる(ほかのクリップは材質の色だけで、形を見やすくする)
    bpy.context.scene.display.shading.color_type = "TEXTURE" if clip.expression is not None else "MATERIAL"


def own_head_meshes(rig: Rig) -> list[bpy.types.Object]:
    """一人称の図で隠す、自分の頭."""
    return [obj for obj in rig.meshes if obj.name in (MESH_BODY_HEAD, MESH_HEAD_PARTS)]


def render_motions(folder: Path, rig: Rig, actions: dict, clips: dict, fps: int, camera_def: dict | None,
                   expressions: ExpressionSwitch, target: Vector, span: float) -> Path:
    """クリップを通して描き、1クリップ1枚のシート(1行 = 視点)と、確認の画面が読む一覧を folder に書く."""
    setup_clip_render(MOTION_CELL)
    folder.mkdir(parents=True, exist_ok=True)
    own_head = own_head_meshes(rig)
    step = max(1, round(fps / MOTION_FPS))
    wide, high = FIRST_PERSON_RESOLUTION
    first_person_size = (MOTION_CELL, round(MOTION_CELL * high / wide))
    views: dict[str, Callable[[str], None]] = {
        MOTION_VIEW_NAMES[view]: lambda path, offset=offset: render_view(path, target + offset, target, span)
        for view, offset in VIEWS.items()
    }
    if camera_def is not None:
        views[MOTION_FIRST_PERSON_NAME] = lambda path: render_first_person(path, camera_def, own_head, first_person_size)

    # FBX のキーの値は、書き出す瞬間のポーズに左右される。確認用の絵を描いたかどうかで変わらないよう、最後に元へ戻す
    action_before, frame_before = rig.armature.animation_data.action, bpy.context.scene.frame_current
    with tempfile.TemporaryDirectory() as temporary:
        shot = str(Path(temporary) / "shot.png")
        for name, clip in clips.items():
            show_expression(clip, expressions)
            last = key_parts(clip.keys[-1])[0]
            # ループの最後のフレームは最初と同じ姿勢なので、載せると継ぎ目で1コマ止まって見える
            frames = range(0, last if clip.loop else last + 1, step)
            motion = Motion(name=name, file=f"{name}.png", frame_width=MOTION_CELL, frame_height=MOTION_CELL, frames=len(frames),
                            rows=len(views), columns=min(len(frames), MOTION_COLUMNS), fps=fps / step, loop=clip.loop,
                            row_names=tuple(views), frame_step=step, pixel_art=False)
            width, height = motion.sheet_size
            sheet = np.zeros((height, width, 4), dtype=np.float32)
            for index, frame in enumerate(frames):
                play(rig, actions[name], frame)
                for row, draw in enumerate(views.values()):
                    draw(shot)
                    pixels = load_pixels(shot)
                    left, top, _, _ = motion.box(row, index)
                    sheet[top:top + pixels.shape[0], left:left + pixels.shape[1]] = pixels
            path = folder / motion.file
            write_and_confirm(path, lambda p=path, s=sheet, n=name: save_pixels(s, str(p), f"motion_{n}"))
            write_motions(folder, [motion], set(clips))
    expressions.set(None)
    play(rig, action_before, frame_before)
    return folder / LIST_NAME


# ----------------------------------------------------------------------
# 書き出しと読み戻し
# ----------------------------------------------------------------------


FramePose = tuple[dict[str, Quaternion], Vector]  # ボーンごとの回転と、腰の付け根の位置(ボーンのローカル)


def record_clip(rig: Rig, action: bpy.types.Action, clip: Clip) -> dict[int, FramePose]:
    """クリップの全フレームの姿勢を控える(ほかの人物で測るとき、人物を組み立てるとシーンごと Action も消えるため)."""
    poses = {}
    for frame in clip_frames(clip):
        play(rig, action, frame)
        bones = rig.armature.pose.bones
        poses[frame] = ({pose_bone.name: pose_bone.rotation_quaternion.copy() for pose_bone in bones},
                        bones[ROOT_BONE].location.copy())
    rig.armature.animation_data.action = None
    return poses


# 同じモーションを使う人物の骨格が同じとみなす、ボーンの付け根の位置の差(m)
SAME_SKELETON_TOLERANCE: float = 1.0e-5


def check_other_characters(character_defs, names: tuple[str, ...], main: Rig, room_dir: Path, parts: tuple[RoomPart, ...],
                           clips: dict, recorded: dict[str, dict[int, FramePose]], ignore_below_z: float,
                           tex_dir: Path) -> None:
    """同じボーンを共有するほかの人物(体格・服・髪が違う)にも同じ姿勢を取らせて、モデルへのめり込みを測る.

    PandoraJack は4人が1つのモーションを共有し、腕の太い人ほど卓にめり込みやすかったので、4人全員で測っていた。
    組み立てるとシーンが空になる(FixedPackager.assemble)ので、メインの人物の書き出しが済んでから呼ぶ。
    """
    heads = {bone.name: bone.head_local.copy() for bone in main.armature.data.bones}
    for name in names:
        assembled = FixedPackager().assemble(character_defs, name, tex_dir)
        rig = make_rig(assembled.armature, assembled.meshes)
        other = {bone.name: bone.head_local for bone in rig.armature.data.bones}
        differ = [bone for bone in heads if bone not in other or (other[bone] - heads[bone]).length > SAME_SKELETON_TOLERANCE]
        if differ or set(other) - set(heads):
            raise ValueError(f"{name} の骨格がモーションの人物と違う(ボーン {sorted(differ or set(other) - set(heads))[:5]})。"
                             "同じモーションを使えるのは、素体の寸法(BODY)とボーンが同じ人物だけ")
        room = import_room(room_dir, parts)
        bones = rig.armature.pose.bones

        for clip_name, clip in clips.items():
            frames = recorded[clip_name]

            def set_frame(frame: int, frames=frames) -> None:
                rotations, root = frames[frame]
                for pose_bone in bones:
                    pose_bone.rotation_quaternion = rotations[pose_bone.name]
                    pose_bone.location = root if pose_bone.parent is None else Vector()
                update()

            result = check_penetration(rig, room, f"{name} {clip_name}", clip_frames(clip), set_frame, ignore_below_z)
            print(f"  [めり込み] {name} {clip_name}: {result}")


def verify_roundtrip(path: Path, expected: dict[tuple[str, int], dict[str, Vector]], clips: dict,
                     tips: dict[str, float]) -> str:
    """書き出した FBX を空のシーンに読み込み、キーのフレームで手首と頭の位置が書き出す前と一致するかを見る."""
    purge_scene()
    # 読み込みは既定でアニメーションを 1 フレーム後ろへずらす(anim_offset=1)。FBX の中身は 0 から始まるので、ずらさずに比べる
    bpy.ops.import_scene.fbx(filepath=str(path), anim_offset=0.0)
    armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    if len(armatures) != 1:
        raise RuntimeError(f"読み戻した FBX のアーマチュアが1つでない: {[obj.name for obj in armatures]}")
    armature = armatures[0]
    # FBX のテイク名は「アーマチュア名|Action 名」になる
    by_clip = {action.name.split("|")[-1]: action for action in bpy.data.actions}
    missing = [name for name in clips if name not in by_clip]
    if missing:
        raise RuntimeError(f"読み戻した FBX にクリップが無い: {missing}(ある: {sorted(a.name for a in bpy.data.actions)})")
    worst, worst_at = 0.0, ""
    for (name, frame), positions in expected.items():
        armature.animation_data.action = by_clip[name]
        bpy.context.scene.frame_set(frame)
        for key, position in positions.items():
            if key.endswith(TIP_SUFFIX):
                bone = key[:-len(TIP_SUFFIX)]
                actual = tip_position(armature, bone, tips[bone])
            else:
                actual = armature.matrix_world @ armature.pose.bones[key].head
            miss = (actual - position).length
            if miss > worst:
                worst, worst_at = miss, f"{name} フレーム {frame} の {key}"
    if worst > ROUNDTRIP_TOLERANCE:
        raise RuntimeError(f"読み戻したモーションの手首・頭・足首(・親指の先)の位置が最大 {worst * 1000:.1f}mm ずれた({worst_at})")
    ranges = ", ".join(f"{name} {by_clip[name].frame_range[0]:.0f}-{by_clip[name].frame_range[1]:.0f}" for name in clips)
    return f"クリップ {ranges} / 手首・頭・足首の位置のずれ 最大 {worst * 1000:.2f}mm"


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="anim_defs.py のモーションを、ボーンだけの FBX に書き出す")
    parser.add_argument("--defs", type=Path, default=DEFAULT_ANIM_DEFS, help="モーションの定義ファイル")
    parser.add_argument("--character-defs", type=Path, default=DEFAULT_DEFS, help="キャラクターの定義ファイル")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR, help="FBX の出力先")
    parser.add_argument("--preview", type=Path, default=DEFAULT_PREVIEW_DIR, help="プレビュー画像の出力先")
    parser.add_argument("--no-preview", action="store_true", help="プレビューを描かない")
    parser.add_argument("--motion", action="store_true", help="確認の画面(review/)で再生する動きも描く")
    # 手本(samples/)のモーションは、手本のモデルを一時フォルダに書き出してから、その部屋を読むため
    parser.add_argument("--room-dir", type=Path, default=GENERATED_DIR, help="定義の ROOM_FBX を探すフォルダ(craft-model の出力先)")
    args = parser.parse_args(script_args())

    anim = load_module(args.defs, "Tools/CraftData/anim_defs.py(このプロジェクトの例)")
    character_defs = load_defs(args.character_defs)
    reject_misspelled_settings(anim)
    for name, clip in anim.CLIPS.items():
        check_clip(name, clip, anim.POSES)
    parts = room_parts(anim)
    # 省略できる項目(書かなければ今までどおり)
    ignore_below_z = getattr(anim, "PENETRATION_IGNORE_BELOW_Z", PENETRATION_IGNORE_BELOW_Z)
    first_person = getattr(anim, "FIRST_PERSON_CAMERA", None)
    view_target = Vector(getattr(anim, "PREVIEW_TARGET", VIEW_TARGET))
    view_span = getattr(anim, "PREVIEW_SPAN", VIEW_SPAN)
    others = tuple(getattr(anim, "CHECK_CHARACTERS", ()))

    # 組み立てで顔と肌のテクスチャも書き出されるが、モーションの FBX では使わないので一時フォルダへ捨てる
    with tempfile.TemporaryDirectory() as tex_dir:
        assembled = FixedPackager().assemble(character_defs, anim.CHARACTER, Path(tex_dir))
        rig = make_rig(assembled.armature, assembled.meshes)
        expressions = ExpressionSwitch(assembled)
        check_expressions(anim.CLIPS, expressions)
        tips = thumb_tips(rig.armature)
        room = import_room(args.room_dir, parts)
        # 手を伸ばす先(Reach の target)の位置だけを出す(モデルの取り付け位置は多いので、使う物だけ)
        targets = sorted({pose.reach.target for pose in anim.POSES.values() if pose.reach is not None} & set(room.points))
        print(f"■ {anim.CHARACTER}: モデル {[mesh.name for mesh in room.meshes]} / 手を伸ばす先 " + (", ".join(
            f"{k}=({room.points[k].x:+.3f},{room.points[k].y:+.3f},{room.points[k].z:+.3f})" for k in targets) or "なし"))

        used = {pose for clip in anim.CLIPS.values() for _, pose, _ in map(key_parts, clip.keys)}
        solved = {name: solve_pose(rig, name, anim.POSES[name], room) for name in anim.POSES if name in used}

        bpy.context.scene.render.fps = anim.FPS
        actions = {}
        expected: dict[tuple[str, int], dict[str, Vector]] = {}
        for name, clip in anim.CLIPS.items():
            actions[name] = build_action(rig, name, clip, solved)
        for name, clip in anim.CLIPS.items():
            penetration = check_penetration(rig, room, name, clip_frames(clip),
                                            lambda frame, action=actions[name]: play(rig, action, frame), ignore_below_z)
            print(f"  [めり込み] {name}: {penetration}")
            print(f"  [足] {name}: {check_feet(rig, name, clip, actions[name], anim.POSES)}")
            contact = report_contact(rig, room, clip, actions[name], anim.POSES)
            if contact is not None:
                print(f"  [接触] {name}: {contact}")
            for frame, _, _ in map(key_parts, clip.keys):
                play(rig, actions[name], frame)
                expected[(name, frame)] = bone_positions(rig, tips)

        if not args.no_preview:
            for path in render_previews(args.preview.resolve(), rig, actions, anim.CLIPS, first_person, expressions,
                                        view_target, view_span):
                print(f"  [プレビュー] {path}")
        motion_dir = args.preview.resolve() / anim.FBX_NAME
        if args.motion:
            path = render_motions(motion_dir, rig, actions, anim.CLIPS, anim.FPS, first_person, expressions, view_target, view_span)
            print(f"  [動き] 確認の画面で再生する一覧: {path}")
        elif (motion_dir / LIST_NAME).is_file():
            print(f"  注意: 確認の画面の動きは前に描いたまま(--motion を付けると描き直す): {motion_dir}")

        args.out.mkdir(parents=True, exist_ok=True)
        fbx_path = args.out.resolve() / f"{anim.FBX_NAME}.fbx"
        rig.armature.animation_data.action = actions[next(iter(anim.CLIPS))]
        write_and_confirm(fbx_path, lambda: export_rigged(str(fbx_path), rig.armature, [], with_animation=True))
        print(f"  [出力] {fbx_path}")
        print(f"  [出力] {write_motion_manifest(fbx_path.with_suffix('.json'), anim, anim.CLIPS)}")
        if others:
            recorded = {name: record_clip(rig, actions[name], clip) for name, clip in anim.CLIPS.items()}
            check_other_characters(character_defs, others, rig, args.room_dir, parts, anim.CLIPS, recorded, ignore_below_z,
                                   Path(tex_dir))
    print(f"  [検証] 読み戻し: {verify_roundtrip(fbx_path, expected, anim.CLIPS, tips)}")
    return True, f"{len(anim.CLIPS)} clips -> {fbx_path}"


if __name__ == "__main__":
    run_main(main, ok_marker=OK_MARKER, ng_marker=NG_MARKER)
