"""キャラクターの定義(character_defs.py)を検証し、FBX とテクスチャに書き出して読み戻し、プレビューと一覧を作る(Blender で実行).

使い方(Unity プロジェクトのルートで):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py -- --defs <定義> --out <出力先> --preview <画像の出力先>

出力(<out>):
- 固定キャスト(fixed): 人物ごとに <ID>.fbx(Armature + Body + Hair + Cloth)と Textures/<ID>_Face.png・<ID>_Skin.png
- 体格可変(variants): <ROSTER名>.fbx(Armature + Body + Hair_<ID>… + Cloth_<ID>…。体格はすべてシェイプキー)と、
  Textures/<ROSTER名>_Face_<ID>.png(既定の色を焼き込んだもの)・<ROSTER名>_Face_<ID>_White.png(肌が白・虹彩が灰色の地)・
  <ROSTER名>_Face_<ID>_Mask.png(R=肌 / G=虹彩)・<ROSTER名>_Skin.png
- characters.json(方式・ボーン・メッシュ・材質・シェイプキー・テクスチャ・色の一覧。Unity 側の自動設定に使える)

成否は [CHARACTER-OK] / [CHARACTER-NG] の行と終了コードで判断する(Blender は印のあとに "Blender quit" と出す)。
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。以降の import より先に設定する
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
from abc import ABC, abstractmethod  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))  # Tools/CraftTools(順は common/runner.py の docstring)

from common.runner import add_api_paths, run_main, write_and_confirm  # noqa: E402

add_api_paths("character")

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from blender import script_args  # noqa: E402
from blender.fbx import export_rigged, verify_rigged_roundtrip  # noqa: E402
from blender.images import create_textured_material, save_image  # noqa: E402
from blender.materials import create_material  # noqa: E402
from blender.preview import render_model, render_view  # noqa: E402
from blender.rig import (  # noqa: E402
    ARMATURE_NAME,
    add_shape_keys,
    apply_test_pose,
    bind,
    build_armature,
    clear_pose,
    create_rigged_mesh,
    set_shape_key,
)
from blender.scene import purge_scene  # noqa: E402
from character import body as body_mesh  # noqa: E402
from character import face as face_tex  # noqa: E402
from character.body import BodyData  # noqa: E402
from character.defs import MODES, CharacterDefs, ColorSlot, SharedSlot, check_all, mode_of  # noqa: E402
from character.paths import DEFAULT_DEFS, DEFAULT_OUT_DIR, DEFAULT_PREVIEW_DIR, load_defs  # noqa: E402
from character.skeleton import HUMANOID_BONES, THUMB_BONES  # noqa: E402
from character.textures import bake_face, solid_rgba  # noqa: E402
from common.material import Material  # noqa: E402
from mesh.geometry import bounds  # noqa: E402

OK_MARKER = "[CHARACTER-OK]"  # 呼び出し側が照合する印。文字化けしても照合できるよう ASCII にする
NG_MARKER = "[CHARACTER-NG]"
MANIFEST_NAME = "characters.json"
# characters.json の形の版。Unity 側の読み込みが形の変化に気づけるよう、項目の名前や入れ子を変えたら上げる
MANIFEST_VERSION: int = 1
TEXTURE_DIR = "Textures"  # FBX と同じ階層のこのフォルダを、FBX が相対パスで参照する

# メッシュの名前。Unity 側はこの名前で探す
MESH_BODY = "Body"
MESH_HAIR = "Hair"
MESH_CLOTH = "Cloth"
MESH_HEAD_PARTS = "HeadParts"  # 頭の部品(Character.head_parts)。一人称のカメラからレイヤーで隠せるよう、服とは別にする
# 素体から抜き出した頭(Character.separate_head)。"Head" にしないのは、Humanoid の Head ボーンと同じ名前の
# GameObject が2つでき、Avatar の自動の割り当てや名前での検索で取り違えるおそれがあるため
MESH_BODY_HEAD = "BodyHead"
BODY_HEAD_PART = "Head"  # 抜き出す素体の部位の名前(character/body.py の _head)

# 髪は少しつやを出す(元の値: PandoraJack の髪の粗さ 0.6)
HAIR_SMOOTHNESS: float = 0.4

# プレビュー。写す範囲は全高(顔は頭の高さ)に対する倍率、カメラの距離は写す範囲に対する倍率(平行投影なので見え方には効かない)
BODY_FRAME_MARGIN: float = 1.15
FACE_FRAME_RATIO: float = 1.6
CAMERA_DISTANCE: float = 3.0
FRONT_DIRECTION = Vector((0.0, -1.0, 0.0))  # 正面は -Y
QUARTER_DIRECTION = Vector((0.6, -0.6, 0.3))  # 斜め前(右手前・やや上)


@dataclass
class Assembled:
    """シーンに組み立てた、1つの FBX に入れるもの."""

    name: str
    armature: bpy.types.Object
    meshes: list[bpy.types.Object]
    expected_meshes: dict[str, dict]
    textures: list[str] = field(default_factory=list)  # 書き出した画像の絶対パス(マスクも含む)
    referenced: set[str] = field(default_factory=set)  # そのうち FBX の材質が参照するもの
    mode_info: dict = field(default_factory=dict)  # characters.json の "mode_info" に載せる、方式ごとの情報
    expression_images: dict = field(default_factory=dict)  # 表情の名前 → 表情の顔の画像(固定キャストのプレビューで差し替える)


# ----------------------------------------------------------------------
# 共通の組み立て
# ----------------------------------------------------------------------


class MaterialFactory:
    """材質を名前ごとに1回だけ作る(同じ材質を複数のメッシュで使うため。同名を2回作ると .001 が付く)."""

    def __init__(self, defs: CharacterDefs) -> None:
        self._defs = defs
        self._cache: dict[str, bpy.types.Material] = {}

    def color(self, name: str, color: tuple[float, float, float], smoothness: float) -> bpy.types.Material:
        if name not in self._cache:
            self._cache[name] = create_material(name, Material(tuple(color), 0.0, smoothness))
        return self._cache[name]

    def shared(self, name: str) -> bpy.types.Material:
        """project_defs.py の共有の材質(小物と同じ名前・同じ値)."""
        if name not in self._cache:
            self._cache[name] = create_material(name, self._defs.project.materials[name])
        return self._cache[name]

    def textured(self, name: str, image: bpy.types.Image) -> bpy.types.Material:
        if name not in self._cache:
            self._cache[name] = create_textured_material(name, image)
        return self._cache[name]

    def cloth_slots(self, cloth_id: str, prefix: str, colors: dict) -> list[bpy.types.Material]:
        """服の型の slots の順に材質を並べる。ColorSlot は <prefix>_<キー名>、SharedSlot は共有の材質."""
        out = []
        for slot in self._defs.cloth_type(cloth_id).slots:
            if isinstance(slot, ColorSlot):
                out.append(self.color(f"{prefix}_{slot.key.capitalize()}", colors[slot.key], slot.smoothness))
            elif isinstance(slot, SharedSlot):
                out.append(self.shared(slot.material))
            else:
                raise TypeError(f"未知の材質スロット {slot!r}")
        return out


def add_mesh(data: BodyData, name: str, armature: bpy.types.Object, materials: list, expected: dict,
             variants: dict[str, BodyData] | None = None) -> bpy.types.Object:
    """メッシュを作ってアーマチュアに追従させ、読み戻しで比べる値を expected[name] に控える."""
    obj = create_rigged_mesh(data, name)
    for material in materials:
        obj.data.materials.append(material)
    if variants:
        add_shape_keys(obj, variants)
    bind(obj, armature)
    low, high = bounds(data.verts)
    expected[name] = {
        "verts": len(data.verts),
        "groups": body_mesh.bone_names(data),
        "shape_keys": {key: variant.verts for key, variant in variants.items()} if variants else {},
        "materials": [m.name for m in materials],
        "face_materials": [materials[index].name for index in data.materials],
        "bounds": (Vector(low), Vector(high)),  # アーマチュアは原点に置くので、頂点の範囲がそのままワールドの範囲
    }
    return obj


def show_only(assembled: Assembled, hair_id: str, cloth_id: str) -> None:
    """プレビューに写す髪と服を1つずつに絞る(体格可変の FBX は全部の髪型・服が重なって入っている)."""
    for obj in assembled.meshes:
        if obj.name.startswith(f"{MESH_HAIR}_"):
            obj.hide_render = obj.name != f"{MESH_HAIR}_{hair_id}"
        elif obj.name.startswith(f"{MESH_CLOTH}_"):
            obj.hide_render = obj.name != f"{MESH_CLOTH}_{cloth_id}"


# ----------------------------------------------------------------------
# プレビューの枠
# ----------------------------------------------------------------------


class Frame:
    """基準形の寸法から決めた、全身と顔を写す枠(体格やポーズで枠を変えないので、図どうしを並べて比べられる)."""

    def __init__(self, lm: dict[str, float]) -> None:
        self._center = Vector((0.0, 0.0, lm["total"] * 0.5))
        self._span = lm["total"] * BODY_FRAME_MARGIN
        self._head = Vector((0.0, 0.0, lm["total"] - lm["head_h"] * 0.5))
        self._head_span = lm["head_h"] * FACE_FRAME_RATIO

    def body(self, out_dir: str, name: str, direction: Vector) -> str:
        return self._render(out_dir, name, self._center, self._span, direction)

    def face(self, out_dir: str, name: str, direction: Vector) -> str:
        return self._render(out_dir, name, self._head, self._head_span, direction)

    @staticmethod
    def _render(out_dir: str, name: str, target: Vector, span: float, direction: Vector) -> str:
        path = os.path.join(out_dir, f"{name}.png")
        render_view(path, target + direction.normalized() * span * CAMERA_DISTANCE, target, span)
        return path


# ----------------------------------------------------------------------
# 方式ごとの書き出し
# ----------------------------------------------------------------------


class Packager(ABC):
    """方式ごとに、1つの FBX ぶんを Blender でどう組み立てるかを決める(何を書き出すかは character.defs の Mode が決める)."""

    @abstractmethod
    def assemble(self, defs: CharacterDefs, name: str, tex_dir: Path) -> Assembled:
        """シーンを空にして、FBX 1つぶん(name は Mode.fbx_names のどれか)を組み立てる。テクスチャも書き出す."""

    def render_extra(self, out_dir: str, assembled: Assembled, defs: CharacterDefs, frame: Frame) -> list[str]:
        """方式に固有のプレビュー(既定はなし)."""
        return []


class FixedPackager(Packager):
    """固定キャスト: 人物1人 = 1 FBX。体格は形に焼き込み、肌と目の色は顔テクスチャに焼き込む."""

    def assemble(self, defs, cid, tex_dir):
        purge_scene()
        ch = defs.characters[cid]
        factory = MaterialFactory(defs)
        face_path = str(tex_dir / f"{cid}_Face.png")
        skin_path = str(tex_dir / f"{cid}_Skin.png")
        canvas = face_tex.build(defs.face_params(ch.face))
        face_image = save_image(bake_face(canvas, ch.colors["skin"], ch.colors["iris"]), face_path, f"{cid}_Face")
        skin_image = save_image(solid_rgba(ch.colors["skin"]), skin_path, f"{cid}_Skin")

        # 表情ごとの顔。FBX の材質は表情の無い顔(<ID>_Face.png)を参照し、表情の顔は Unity 側で画像を差し替えて使う
        expression_paths: dict[str, str] = {}
        expression_images: dict[str, bpy.types.Image] = {}
        for eid in ch.expressions:
            expression_paths[eid] = str(tex_dir / f"{cid}_Face_{eid}.png")
            canvas = face_tex.build(defs.expression_face_params(cid, eid))
            expression_images[eid] = save_image(bake_face(canvas, ch.colors["skin"], ch.colors["iris"]),
                                                expression_paths[eid], f"{cid}_Face_{eid}")

        armature = build_armature(body_mesh.derive(defs.body_params()), thumbs=ch.thumbs)
        expected: dict[str, dict] = {}
        # スロットの順は body.MATERIAL_SKIN / MATERIAL_FACE と一致させる
        skin_materials = [factory.textured(f"{cid}_Skin", skin_image), factory.textured(f"{cid}_Face", face_image)]
        body = defs.build_body(ch.build, thumbs=ch.thumbs)
        if ch.separate_head:
            # 顔の材質を使うのは頭だけ(check_face_uv が確かめている)なので、頭を抜いた Body は肌の材質だけにする。
            # 頭の外に顔の面が残っていれば add_mesh が材質の番号の範囲外で止まる
            rest, head = body_mesh.split_part(body, BODY_HEAD_PART)
            meshes = [add_mesh(rest, MESH_BODY, armature, skin_materials[:1], expected),
                      add_mesh(head, MESH_BODY_HEAD, armature, skin_materials, expected)]
        else:
            meshes = [add_mesh(body, MESH_BODY, armature, skin_materials, expected)]
        # 髪の無い人物(hair=None)は Hair メッシュを作らない
        if ch.hair is not None:
            meshes.append(add_mesh(defs.build_hair(ch.hair, ch.build), MESH_HAIR, armature,
                                   [factory.color(f"{cid}_Hair", ch.colors["hair"], HAIR_SMOOTHNESS)], expected))
        meshes.append(add_mesh(defs.build_cloth(ch.cloth, ch.build), MESH_CLOTH, armature,
                               factory.cloth_slots(ch.cloth, cid, ch.colors), expected))
        if ch.head_parts is not None:
            # 表情ごとの頭の部品(眉・口ひげの形)は、表情の名前のシェイプキーにする。表情が無ければシェイプキーも作らない
            shapes = {eid: defs.build_cloth(ch.head_parts, ch.build, e.head_parts) for eid, e in ch.expressions.items()}
            meshes.append(add_mesh(defs.build_cloth(ch.head_parts, ch.build), MESH_HEAD_PARTS, armature,
                                   factory.cloth_slots(ch.head_parts, cid, ch.colors), expected, shapes or None))
        info = {"label": ch.label, "build": ch.build, "face": ch.face, "hair": ch.hair, "cloth": ch.cloth,
                "colors": {k: list(v) for k, v in ch.colors.items()}}
        # 頭の部品が無い人物では項目ごと出さない(head_parts を足す前の一覧と同じ中身に保つ)
        if ch.head_parts is not None:
            info["head_parts"] = ch.head_parts
        if ch.separate_head:
            info["separate_head"] = True
        # 表情と親指も、使わない人物では項目ごと出さない
        if ch.expressions:
            info["expressions"] = [
                {"id": eid, "label": e.label, "texture": f"{TEXTURE_DIR}/{cid}_Face_{eid}.png",
                 "shape_key": {"mesh": MESH_HEAD_PARTS, "name": eid} if ch.head_parts is not None else None}
                for eid, e in ch.expressions.items()
            ]
        if ch.thumbs:
            info["extra_bones"] = list(THUMB_BONES)
        textures = [face_path, skin_path]
        return Assembled(cid, armature, meshes, expected, textures + list(expression_paths.values()), set(textures), info,
                         expression_images)

    def render_extra(self, out_dir, assembled, defs, frame):
        """表情ごとの顔の寄り。顔の材質の画像を表情の顔に差し替え、頭の部品のシェイプキーを表情のものにして描く."""
        switch = ExpressionSwitch(assembled)
        written = []
        for eid in switch.names():
            switch.set(eid)
            written.append(frame.face(out_dir, f"{assembled.name}_face_{eid}", FRONT_DIRECTION))
        # 書き出しは表情の無い顔・シェイプキー 0 で行う
        switch.set(None)
        return written


class ExpressionSwitch:
    """組み立てた固定キャストの人物の表情を切り替える(プレビュー用)。顔の材質の画像と、頭の部品のシェイプキーを差し替える.

    表情の切り替え方はここだけに置く(build.py の表情の顔の寄りと、anim_build.py のモーションのプレビューが使う)。
    Unity 側の同じ処理は Assets/Scripts/FaceExpression.cs。
    """

    def __init__(self, assembled: Assembled) -> None:
        self._images = assembled.expression_images
        material = bpy.data.materials[f"{assembled.name}_Face"]
        self._node = next(n for n in material.node_tree.nodes if n.type == "TEX_IMAGE")
        self._base = self._node.image
        self._head_parts = next((obj for obj in assembled.meshes if obj.name == MESH_HEAD_PARTS), None)

    def names(self) -> list[str]:
        return list(self._images)

    def set(self, expression: str | None) -> None:
        """表情に切り替える。None で表情の無い顔(FBX に書き出す状態)に戻す."""
        if expression is not None and expression not in self._images:
            raise KeyError(f"表情 '{expression}' が人物の expressions に無い(ある: {sorted(self._images)})")
        self._node.image = self._images[expression] if expression is not None else self._base
        if self._head_parts is not None:
            set_shape_key(self._head_parts, expression)


class VariantsPackager(Packager):
    """体格可変: 1 FBX に素体と全部の髪型・服を入れ、体格はすべてシェイプキーにする.

    顔は顔タイプごとに、既定の色を焼き込んだ画像とマスクを書き出す。FBX の顔の材質が参照するのは先頭の顔タイプだけで、
    ほかの顔は Unity 側で画像を差し替えて使う。
    """

    def assemble(self, defs, name, tex_dir):
        purge_scene()
        r = defs.roster
        factory = MaterialFactory(defs)
        textures = []
        face_images = {}
        for face_id in r.faces:
            canvas = face_tex.build(defs.face_params(face_id))
            base_path = str(tex_dir / f"{name}_Face_{face_id}.png")
            white_path = str(tex_dir / f"{name}_Face_{face_id}_White.png")
            mask_path = str(tex_dir / f"{name}_Face_{face_id}_Mask.png")
            face_images[face_id] = save_image(bake_face(canvas, r.colors["skin"], r.colors["iris"]), base_path, f"{name}_Face_{face_id}")
            # 肌が白・虹彩が灰色の地(SOLDUSK の元の方式)。Unity で色を掛けるシェーダーはこちらを使う(焼き込み済みに掛けると二重に掛かる)
            save_image(canvas.base_color_rgba(), white_path, f"{name}_Face_{face_id}_White")
            save_image(canvas.mask_rgba(), mask_path, f"{name}_Face_{face_id}_Mask", non_color=True)
            textures += [base_path, white_path, mask_path]
        skin_path = str(tex_dir / f"{name}_Skin.png")
        skin_image = save_image(solid_rgba(r.colors["skin"]), skin_path, f"{name}_Skin")
        textures.append(skin_path)

        armature = build_armature(body_mesh.derive(defs.body_params()))
        expected: dict[str, dict] = {}
        builds = list(r.builds)
        meshes = [add_mesh(defs.build_body(), MESH_BODY, armature,
                           [factory.textured(f"{name}_Skin", skin_image), factory.textured(f"{name}_Face", face_images[r.faces[0]])],
                           expected, {b: defs.build_body(b) for b in builds})]
        hair_material = factory.color(f"{name}_Hair", r.colors["hair"], HAIR_SMOOTHNESS)
        for hair_id in r.hairs:
            meshes.append(add_mesh(defs.build_hair(hair_id), f"{MESH_HAIR}_{hair_id}", armature, [hair_material], expected,
                                   {b: defs.build_hair(hair_id, b) for b in builds}))
        for cloth_id in r.clothes:
            meshes.append(add_mesh(defs.build_cloth(cloth_id), f"{MESH_CLOTH}_{cloth_id}", armature,
                                   factory.cloth_slots(cloth_id, name, r.colors), expected,
                                   {b: defs.build_cloth(cloth_id, b) for b in builds}))
        info = {
            "label": r.label,
            "builds": builds,
            "faces": [{"id": f, "texture": f"{TEXTURE_DIR}/{name}_Face_{f}.png", "white": f"{TEXTURE_DIR}/{name}_Face_{f}_White.png",
                       "mask": f"{TEXTURE_DIR}/{name}_Face_{f}_Mask.png"} for f in r.faces],
            "hairs": [{"id": h, "mesh": f"{MESH_HAIR}_{h}"} for h in r.hairs],
            "clothes": [{"id": c, "label": defs.clothes[c].label, "mesh": f"{MESH_CLOTH}_{c}"} for c in r.clothes],
            "default_colors": {k: list(v) for k, v in r.colors.items()},
        }
        referenced = {skin_path, str(tex_dir / f"{name}_Face_{r.faces[0]}.png")}
        assembled = Assembled(name, armature, meshes, expected, textures, referenced, info)
        show_only(assembled, r.hairs[0], r.clothes[0])
        return assembled

    def render_extra(self, out_dir, assembled, defs, frame):
        """体格ごとの正面・髪型ごとの顔の寄り・服ごとの斜めを描く。どれも基準の組み合わせから1つだけ変える."""
        r = defs.roster
        written = []
        for build in r.builds:
            for obj in assembled.meshes:
                set_shape_key(obj, build)
            written.append(frame.body(out_dir, f"{assembled.name}_build_{build}", FRONT_DIRECTION))
        for obj in assembled.meshes:
            set_shape_key(obj, None)
        for hair_id in r.hairs:
            show_only(assembled, hair_id, r.clothes[0])
            written.append(frame.face(out_dir, f"{assembled.name}_hair_{hair_id}", QUARTER_DIRECTION))
        for cloth_id in r.clothes:
            show_only(assembled, r.hairs[0], cloth_id)
            written.append(frame.body(out_dir, f"{assembled.name}_cloth_{cloth_id}", QUARTER_DIRECTION))
        show_only(assembled, r.hairs[0], r.clothes[0])
        return written


PACKAGERS: dict[str, Packager] = {"fixed": FixedPackager(), "variants": VariantsPackager()}
# 方式を足したときに組み立て側を書き忘れると、形の検査が通った後で初めて止まる。読み込んだ時点で突き合わせる
if set(PACKAGERS) != set(MODES):
    raise RuntimeError(f"方式と組み立て方が対応していない: 方式 {sorted(MODES)} / 組み立て {sorted(PACKAGERS)}")


def render_previews(out_dir: str, packager: Packager, assembled: Assembled, defs: CharacterDefs, frame: Frame) -> list[str]:
    """正面・側面・真上・斜め・顔の寄り・肘と膝を曲げたポーズ(ウェイトの確認)と、方式に固有の図を描く.

    描き終えたらポーズとシェイプキーを素立ちに戻す(このあと同じシーンを書き出すため)。
    """
    written = render_model(out_dir, assembled.name, None, show_textures=True)
    written.append(frame.face(out_dir, f"{assembled.name}_face", FRONT_DIRECTION))
    apply_test_pose(assembled.armature)
    bpy.context.view_layer.update()
    written.append(frame.body(out_dir, f"{assembled.name}_pose_front", FRONT_DIRECTION))
    written.append(frame.body(out_dir, f"{assembled.name}_pose_quarter", QUARTER_DIRECTION))
    clear_pose(assembled.armature)
    bpy.context.view_layer.update()
    written += packager.render_extra(out_dir, assembled, defs, frame)
    return written


# ----------------------------------------------------------------------
# 入口
# ----------------------------------------------------------------------


def write_manifest(out_dir: Path, defs: CharacterDefs, entries: list[dict]) -> Path:
    path = out_dir / MANIFEST_NAME
    data = {"version": MANIFEST_VERSION, "mode": defs.mode, "armature": ARMATURE_NAME, "bones": list(HUMANOID_BONES),
            "entries": entries}
    write_and_confirm(path, lambda: path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"))
    return path


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="character_defs.py のキャラクターを FBX・テクスチャ・プレビューに書き出す")
    parser.add_argument("--defs", type=Path, default=DEFAULT_DEFS, help="定義ファイル")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR, help="FBX・テクスチャ・一覧の出力先")
    parser.add_argument("--preview", type=Path, default=DEFAULT_PREVIEW_DIR, help="プレビュー画像の出力先")
    parser.add_argument("--no-preview", action="store_true", help="プレビューを描かない")
    args = parser.parse_args(script_args())

    defs = load_defs(args.defs)
    for line in check_all(defs):  # 形・ウェイト・服の貫通などの検査(bpy なし)。問題があれば例外で止まる
        print(f"  [OK] {line}")
    mode = mode_of(defs)
    packager = PACKAGERS[mode.name]

    out_dir = args.out.resolve()
    tex_dir = out_dir / TEXTURE_DIR
    tex_dir.mkdir(parents=True, exist_ok=True)
    preview_dir = str(args.preview.resolve())
    frame = Frame(body_mesh.derive(defs.body_params()))
    entries: list[dict] = []
    for name in mode.fbx_names(defs):
        print(f"■ {name}")
        assembled = packager.assemble(defs, name, tex_dir)
        if not args.no_preview:
            for path in render_previews(preview_dir, packager, assembled, defs, frame):
                print(f"  [プレビュー] {path}")
        bones = {bone.name: assembled.armature.matrix_world @ bone.head_local for bone in assembled.armature.data.bones}
        fbx_path = out_dir / f"{name}.fbx"
        write_and_confirm(fbx_path, lambda: export_rigged(str(fbx_path), assembled.armature, assembled.meshes))
        print(f"  [出力] {fbx_path}")
        summary, slot_orders = verify_rigged_roundtrip(str(fbx_path), bones, assembled.expected_meshes, assembled.referenced)
        print(f"  [検証] 読み戻し: {summary}")
        entries.append({
            "name": name,
            "fbx": fbx_path.name,
            # 材質は FBX の中の実際の並びで書く。共有の材質があると、組み立てたときの並びと変わることがある(blender/fbx.py)。
            # Unity は材質を名前で割り当てるので、番号ではなく名前で引く
            "meshes": {n: {"materials": slot_orders[n], "shape_keys": list(e["shape_keys"])} for n, e in assembled.expected_meshes.items()},
            "textures": [Path(t).relative_to(out_dir).as_posix() for t in assembled.textures],
            "mode_info": assembled.mode_info,  # 方式ごとに形が違うので入れ子にし、共通の項目と混ぜない
        })
    print(f"[出力] {write_manifest(out_dir, defs, entries)}")
    return True, f"mode={defs.mode} {len(entries)} fbx -> {out_dir}"


if __name__ == "__main__":
    run_main(main, ok_marker=OK_MARKER, ng_marker=NG_MARKER)
