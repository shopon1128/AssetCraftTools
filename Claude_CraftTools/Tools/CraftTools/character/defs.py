"""キャラクターの定義ファイル(character_defs.py)の書式と、組み立て・検証の流れ(bpy なし).

## 方式(MODE)
- "fixed"(固定キャスト。PandoraJack): CHARACTERS の1人ずつに、体格・顔・髪型・服・色を1つ選んで**焼き込む**。1人 = 1 FBX
- "variants"(体格可変。SOLDUSK): ROSTER に並べた全部の体格を**シェイプキー**に、全部の髪型・服を別メッシュにして1つの FBX に入れる。
  Unity で体格の重み・髪型・服・顔テクスチャを選んで組み合わせる
どちらの方式でも**関節の高さは動かさない**(体格は太さ・幅だけ)。ボーンは1組だけで、アニメーションを共有できる。

## 定義ファイルに置く名前
    MODE: str                                "fixed" か "variants"
    BODY: dict[str, float]                   素体の寸法の差分(既定は character/body_spec.py の BASE)
    BUILDS: dict[str, dict[str, float]]      体格バリアント(既定の DEFAULT_BUILDS から選ぶか、差分で作る)
    FACE_TYPES / HAIR_STYLES                 顔タイプ・髪型(既定の DEFAULT_FACE_TYPES / DEFAULT_HAIR_STYLES から選ぶか、差分で作る)
    CLOTH_TYPES: dict[str, ClothType]        服の型(組み立て関数・寸法の既定値・材質スロット・覆いの規則)
    CLOTHES: dict[str, Cloth]                服(型 + 差分)
    CHARACTERS: dict[str, Character]         固定キャストの人物(MODE="fixed")
    ROSTER: Roster                           体格可変で1つの FBX に入れるもの(MODE="variants")
材質の表(共有する材質)と大きさの基準は、同じフォルダの project_defs.py にだけ書く(ツールが読む)。
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

from character import body as body_mesh
from character import body_spec, face_spec, hair_spec
from character import hair as hair_mesh
from character.body import BodyData
from character.checks import (
    ClothRule,
    check_build,
    check_closed,
    check_face_uv,
    check_height,
    check_material_slots,
    check_part_normals,
    check_same_topology,
    check_weights,
)
from common.material import Material
from common.project import ProjectDefs, reject_local_tables
from mesh.checks import CheckError

Color = tuple[float, float, float]  # sRGB の 0〜1

# 名前に使える文字。FBX・テクスチャのファイル名と Unity のオブジェクト名になるので ASCII に限る
NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

# 体の色の役割(どの方式でも必要)。服の色は服の型の ColorSlot が足す
BODY_COLOR_KEYS: tuple[str, ...] = ("skin", "iris", "hair")


# ----------------------------------------------------------------------
# 服
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class ColorSlot:
    """材質スロット: その人物(体格可変なら ROSTER)の色 colors[key] で塗る。FBX の材質名は人物ごとに分かれる."""

    key: str
    smoothness: float = 0.15

    @property
    def name(self) -> str:
        return self.key

    def problems(self, materials: dict[str, Material]) -> list[str]:
        if self.key in BODY_COLOR_KEYS:
            # 材質名が体の材質(<人物>_Skin など)と同じになり、黙って同じ材質として扱われるため
            return [f"ColorSlot のキー '{self.key}' は体の色({list(BODY_COLOR_KEYS)})と同じ名前。別の名前にする"]
        return []


@dataclass(frozen=True)
class SharedSlot:
    """材質スロット: project_defs.py の MATERIALS の材質(小物や他の人物と共有する。サンダルの革・金の帯など)."""

    material: str

    @property
    def name(self) -> str:
        return self.material

    def problems(self, materials: dict[str, Material]) -> list[str]:
        return [] if self.material in materials else [f"材質 '{self.material}' が project_defs.py の MATERIALS に無い"]


MaterialSlot = ColorSlot | SharedSlot


def slot_index(slots: tuple[MaterialSlot, ...], name: str) -> int:
    """材質スロットの番号を名前(ColorSlot のキー / SharedSlot の材質名)から引く.

    服の組み立て関数は番号を直書きせず、これで引く。スロットの並びを変えても番号がずれない(並びの出どころを slots 1つにする)。
    """
    names = [slot.name for slot in slots]
    if name not in names:
        raise KeyError(f"材質スロット '{name}' が無い(あるのは {names})")
    return names.index(name)


@dataclass(frozen=True)
class ClothType:
    """服の型。build(c, body_params) が服のメッシュ(BodyData)を返す。材質の番号は slots の順."""

    build: Callable[[dict[str, Any], dict[str, float]], BodyData]
    defaults: dict[str, Any]
    slots: tuple[MaterialSlot, ...]
    rules: tuple[ClothRule, ...] = ()
    label: str = ""


@dataclass(frozen=True)
class Cloth:
    """服。型の既定値からの差分だけを持つ."""

    type: str
    label: str = ""
    params: dict[str, Any] = field(default_factory=dict)


# ----------------------------------------------------------------------
# 人物と一覧
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Expression:
    """固定キャストの人物の表情の差分(Character.expressions の値).

    face は人物の顔タイプの値への差分(face_spec.BASE の項目)。表情ごとに顔テクスチャ <ID>_Face_<表情>.png を書き出す。
    head_parts は頭の部品(Character.head_parts の服)の寸法への差分。頭の部品のメッシュ(HeadParts)に、
    表情の名前のシェイプキーとして入る(眉の角度・口ひげの持ち上がりなど、テクスチャでは動かせない立体の部品を動かす)。
    寸法を変えてもトポロジ(頂点数・面の並び)が変わらないことを検査で確かめる。
    """

    face: dict[str, float] = field(default_factory=dict)
    head_parts: dict[str, Any] = field(default_factory=dict)
    label: str = ""


@dataclass(frozen=True)
class Character:
    """固定キャストの1人。build が None なら基準形。colors は体(skin・iris・hair)と服の ColorSlot の色(sRGB).

    hair が None なら髪のメッシュを作らない(禿げ頭・帽子で隠すなど)。そのときは colors の hair も要らない。
    省略はできない(書き忘れで髪が消えないよう、None と明示させる)。

    head_parts は頭に付ける部品(眼鏡・ひげ・帽子など)の服。服(cloth)とは別のメッシュ(HeadParts)になるので、
    一人称のカメラから頭まわりだけをレイヤーで隠せる(服と同じメッシュだと、隠すと服まで消える)。None なら作らない。

    separate_head が True なら、素体の頭を Body から抜き出して別のメッシュ(BodyHead)にする。
    一人称のカメラから自分の頭を隠すため(カメラが頭の付け根を中心に回らないと、横を向いたときに頭の側面が映る)。

    expressions は表情の差分(名前 → Expression)。名前は顔テクスチャのファイル名とシェイプキーの名前になる。
    表情の無い顔(face の顔タイプそのまま)は、今までどおり <ID>_Face.png で、FBX の顔の材質が参照する。

    thumbs が True なら、手に親指のメッシュとボーン(skeleton.THUMB_BONES)を足す。サムズアップなど親指を動かすモーションのため。
    親指のボーンは Humanoid のボーンではない(Unity の筋肉の可動範囲で切り詰められないように。skeleton.py の docstring)。
    """

    face: str
    hair: str | None
    cloth: str
    colors: dict[str, Color]
    build: str | None = None
    label: str = ""
    head_parts: str | None = None
    separate_head: bool = False
    expressions: dict[str, Expression] = field(default_factory=dict)
    thumbs: bool = False

    def cloth_ids(self) -> list[str]:
        """この人物が着る服(体の服と頭の部品)."""
        return [self.cloth] + ([self.head_parts] if self.head_parts is not None else [])


@dataclass(frozen=True)
class Roster:
    """体格可変で1つの FBX に入れるもの。colors は焼き込む既定の色(Unity で色を変えないときにそのまま使われる)."""

    name: str
    faces: tuple[str, ...]
    hairs: tuple[str, ...]
    clothes: tuple[str, ...]
    builds: tuple[str, ...]
    colors: dict[str, Color]
    label: str = ""


# ----------------------------------------------------------------------
# 定義全体
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class CharacterDefs:
    mode: str
    body: dict[str, float]
    builds: dict[str, dict[str, float]]
    face_types: dict[str, dict[str, float]]
    hair_styles: dict[str, dict[str, float]]
    cloth_types: dict[str, ClothType]
    clothes: dict[str, Cloth]
    characters: dict[str, Character]
    roster: Roster | None
    project: ProjectDefs

    @staticmethod
    def from_module(module: ModuleType, project: ProjectDefs) -> CharacterDefs:
        reject_local_tables(module, project)
        return CharacterDefs(
            mode=getattr(module, "MODE", ""),
            body=getattr(module, "BODY", {}),
            builds=getattr(module, "BUILDS", {}),
            face_types=getattr(module, "FACE_TYPES", {}),
            hair_styles=getattr(module, "HAIR_STYLES", {}),
            cloth_types=getattr(module, "CLOTH_TYPES", {}),
            clothes=getattr(module, "CLOTHES", {}),
            characters=getattr(module, "CHARACTERS", {}),
            roster=getattr(module, "ROSTER", None),
            project=project,
        )

    # --- マージした値 ---

    def body_params(self, build: str | None = None) -> dict[str, float]:
        return body_spec.merged(self.body, self.builds, build)

    def face_params(self, face_id: str) -> dict[str, float]:
        return face_spec.merged(self.face_types[face_id], face_id)

    def expression_face_params(self, cid: str, expression_id: str) -> dict[str, float]:
        """人物の顔タイプに、表情の差分を重ねた顔の値."""
        ch = self.characters[cid]
        overrides = dict(self.face_types[ch.face])
        overrides.update(ch.expressions[expression_id].face)
        return face_spec.merged(overrides, f"{ch.face}+{expression_id}")

    def hair_params(self, hair_id: str) -> dict[str, float]:
        return hair_spec.merged(self.hair_styles[hair_id], hair_id)

    def cloth_params(self, cloth_id: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
        """服の型の既定値 + 服の差分 + overrides(表情で頭の部品を動かすときの差分)."""
        cloth = self.clothes[cloth_id]
        params = dict(self.cloth_types[cloth.type].defaults)
        params.update(cloth.params)
        if overrides:
            params.update(overrides)
        return params

    def cloth_type(self, cloth_id: str) -> ClothType:
        return self.cloth_types[self.clothes[cloth_id].type]

    # --- 組み立て ---

    def build_body(self, build: str | None = None, thumbs: bool = False) -> BodyData:
        return body_mesh.build(self.body_params(build), thumbs=thumbs)

    def build_hair(self, hair_id: str, build: str | None = None) -> BodyData:
        return hair_mesh.build(self.hair_params(hair_id), self.body_params(build))

    def build_cloth(self, cloth_id: str, build: str | None = None, overrides: dict[str, Any] | None = None) -> BodyData:
        return self.cloth_type(cloth_id).build(self.cloth_params(cloth_id, overrides), self.body_params(build))


def required_colors(defs: CharacterDefs, cloth_ids: list[str]) -> set[str]:
    """体と、使う服の ColorSlot が必要とする色の名前."""
    keys = set(BODY_COLOR_KEYS)
    for cloth_id in cloth_ids:
        keys |= {slot.key for slot in defs.cloth_type(cloth_id).slots if isinstance(slot, ColorSlot)}
    return keys


# ----------------------------------------------------------------------
# 方式(何を組み立てて検査するか)
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Outfit:
    """検査する1つの組み合わせ(体格 × 顔 × 髪型 × 服)."""

    label: str
    build: str | None
    face: str
    hair: str | None
    cloth: str


class Mode(ABC):
    """方式ごとの違い(何を書き出し、何を検査するか)。Blender での組み立て方は character/build.py の Packager にある.

    検査(check_all・check.py)と書き出し(build.py)は、方式の中身(CHARACTERS か ROSTER か)を直接見ず、ここに問い合わせる。
    """

    name: str

    @abstractmethod
    def problems(self, defs: CharacterDefs) -> list[str]:
        """方式に固有の定義の誤り."""

    @abstractmethod
    def fbx_names(self, defs: CharacterDefs) -> list[str]:
        """書き出す FBX の名前(拡張子なし)."""

    @abstractmethod
    def builds(self, defs: CharacterDefs) -> list[str]:
        """検査・書き出しに使う体格バリアント."""

    @abstractmethod
    def face_ids(self, defs: CharacterDefs) -> list[str]:
        """書き出す顔タイプ."""

    @abstractmethod
    def hair_ids(self, defs: CharacterDefs) -> list[str]:
        """書き出す髪型."""

    @abstractmethod
    def cloth_ids(self, defs: CharacterDefs) -> list[str]:
        """書き出す服."""

    @abstractmethod
    def outfits(self, defs: CharacterDefs) -> list[Outfit]:
        """服の覆いを確かめる組み合わせ."""

    @abstractmethod
    def shape_keyed(self) -> bool:
        """体格をシェイプキーにするか(服と髪にも同じトポロジを求めるか)."""

    def extra_checks(self, defs: CharacterDefs) -> list[str]:
        """方式に固有の形の検査(既定はなし)。報告の行を返し、落ちたら例外."""
        return []


class FixedMode(Mode):
    name = "fixed"

    def problems(self, defs):
        out = []
        if not defs.characters:
            out.append("MODE='fixed' なのに CHARACTERS が無い")
        for cid, ch in defs.characters.items():
            out += _name_problem(cid, "人物")
            out += _ref_problems(defs, cid, ch.build, ch.face, ch.hair, ch.cloth)
            out += _ref_problems(defs, f"{cid} の頭の部品", None, None, None, ch.head_parts)
            if all(c in defs.clothes and defs.clothes[c].type in defs.cloth_types for c in ch.cloth_ids()):
                required = required_colors(defs, ch.cloth_ids())
                if ch.hair is None:
                    required.discard("hair")
                missing = sorted(required - set(ch.colors))
                if missing:
                    out.append(f"人物 {cid}: 色が足りない {missing}")
            out += _color_problems(f"人物 {cid}", ch.colors)
            out += _expression_problems(defs, cid, ch)
        return out

    def fbx_names(self, defs):
        return list(defs.characters)

    def builds(self, defs):
        return sorted({ch.build for ch in defs.characters.values() if ch.build is not None})

    def face_ids(self, defs):
        return sorted({ch.face for ch in defs.characters.values()})

    def hair_ids(self, defs):
        # 髪の無い人物(hair=None)は数えない
        return sorted({ch.hair for ch in defs.characters.values() if ch.hair is not None})

    def cloth_ids(self, defs):
        return sorted({c for ch in defs.characters.values() for c in ch.cloth_ids()})

    def outfits(self, defs):
        # 頭の部品も服と同じ検査(閉じているか・面の向き・ウェイト・材質の番号・覆いの規則)にかける
        return [Outfit(cid, ch.build, ch.face, ch.hair, c) for cid, ch in defs.characters.items() for c in ch.cloth_ids()]

    def extra_checks(self, defs):
        """親指付きの素体と、表情ごとの頭の部品(シェイプキーになるので、基準とトポロジが同じこと)."""
        lines = []
        for cid, ch in defs.characters.items():
            if ch.thumbs:
                body = defs.build_body(ch.build, thumbs=True)
                label = f"素体(親指付き・{cid})"
                lines += [check_weights(body, label), check_closed(body, label), check_part_normals(body, label), check_face_uv(body)]
            if ch.head_parts is None or not ch.expressions:
                continue
            base = defs.build_cloth(ch.head_parts, ch.build)
            for eid, expression in ch.expressions.items():
                shaped = defs.build_cloth(ch.head_parts, ch.build, expression.head_parts)
                label = f"頭の部品 {ch.head_parts}({cid} の表情 {eid})"
                check_same_topology(base, shaped, label)
                check_closed(shaped, label)
                check_part_normals(shaped, label)
                check_weights(shaped, label)
            # 表情の顔の値の誤りは validate_defs(FixedMode.problems)で止めてある
            lines.append(f"人物 {cid} の表情 {len(ch.expressions)} 種: {' '.join(ch.expressions)}(頭の部品のトポロジが基準と同じ)")
        return lines

    def shape_keyed(self):
        return False


class VariantsMode(Mode):
    name = "variants"

    def problems(self, defs):
        r = defs.roster
        if r is None:
            return ["MODE='variants' なのに ROSTER が無い"]
        out = _name_problem(r.name, "ROSTER の名前")
        # 顔・髪型・服の ID も、テクスチャのファイル名とメッシュ名(Hair_<ID> など)になる
        for kind, ids in (("顔", r.faces), ("髪型", r.hairs), ("服", r.clothes)):
            for item in ids:
                out += _name_problem(item, f"ROSTER の{kind}")
        for b in r.builds:
            out += _ref_problems(defs, r.name, b, None, None, None)
        for f in r.faces:
            out += _ref_problems(defs, r.name, None, f, None, None)
        for h in r.hairs:
            out += _ref_problems(defs, r.name, None, None, h, None)
        for c in r.clothes:
            out += _ref_problems(defs, r.name, None, None, None, c)
        if not (r.faces and r.hairs and r.clothes):
            out.append("ROSTER: faces・hairs・clothes はどれも1つ以上")
        if all(c in defs.clothes and defs.clothes[c].type in defs.cloth_types for c in r.clothes):
            missing = sorted(required_colors(defs, list(r.clothes)) - set(r.colors))
            if missing:
                out.append(f"ROSTER: 既定の色が足りない {missing}")
        out += _color_problems("ROSTER", r.colors)
        return out

    def fbx_names(self, defs):
        return [defs.roster.name]

    def builds(self, defs):
        return list(defs.roster.builds)

    def face_ids(self, defs):
        return list(defs.roster.faces)

    def hair_ids(self, defs):
        return list(defs.roster.hairs)

    def cloth_ids(self, defs):
        return list(defs.roster.clothes)

    def outfits(self, defs):
        r = defs.roster
        # どの服も、どの体格でも体を覆っているかを見る(太った体でだけ突き抜ける、が起きるため)
        return [Outfit(f"{c}/{b or '標準'}", b, r.faces[0], r.hairs[0], c) for c in r.clothes for b in [None, *r.builds]]

    def shape_keyed(self):
        return True


MODES: dict[str, Mode] = {mode.name: mode for mode in (FixedMode(), VariantsMode())}


def _name_problem(name: str, kind: str) -> list[str]:
    return [] if NAME_PATTERN.match(name) else [f"{kind} '{name}': 英字で始まる英数字と _ だけにする(ファイル名・Unity のオブジェクト名になる)"]


def _color_problems(owner: str, colors: dict[str, Color]) -> list[str]:
    """色の書式の誤り。0〜255 で書いた色は、Blender でも Unity でも黙って真っ白になるので形を作る前に止める."""
    return [f"{owner}: 色 '{key}' {problem}" for key, color in colors.items() for problem in Material(tuple(color)).problems()]


def _ref_problems(defs: CharacterDefs, owner: str, build, face, hair, cloth) -> list[str]:
    out = []
    if build is not None and build not in defs.builds:
        out.append(f"{owner}: 体格 '{build}' が BUILDS に無い")
    if face is not None and face not in defs.face_types:
        out.append(f"{owner}: 顔 '{face}' が FACE_TYPES に無い")
    if hair is not None and hair not in defs.hair_styles:
        out.append(f"{owner}: 髪型 '{hair}' が HAIR_STYLES に無い")
    if cloth is not None and cloth not in defs.clothes:
        out.append(f"{owner}: 服 '{cloth}' が CLOTHES に無い")
    return out


def _expression_problems(defs: CharacterDefs, cid: str, ch: Character) -> list[str]:
    """表情の名前・顔の項目・頭の部品の寸法の誤り(打ち間違いは黙って無視されると、表情が変わらないまま気づけない)."""
    out = []
    for eid, expression in ch.expressions.items():
        owner = f"人物 {cid} の表情 {eid}"
        out += _name_problem(eid, f"人物 {cid} の表情")
        if not isinstance(expression, Expression):
            out.append(f"{owner}: Expression(face=..., head_parts=...) で書く")
            continue
        if ch.face in defs.face_types:
            try:
                defs.expression_face_params(cid, eid)
            except KeyError as error:
                out.append(f"{owner}: {error}")
        if expression.head_parts:
            if ch.head_parts is None:
                out.append(f"{owner}: head_parts の差分があるのに、人物に頭の部品(head_parts)が無い")
            elif ch.head_parts in defs.clothes and defs.clothes[ch.head_parts].type in defs.cloth_types:
                known = defs.cloth_type(ch.head_parts).defaults
                out += [f"{owner}: 頭の部品の型に無い寸法 '{k}'" for k in expression.head_parts if k not in known]
    return out


def mode_of(defs: CharacterDefs) -> Mode:
    if defs.mode not in MODES:
        raise ValueError(f"MODE は {sorted(MODES)} のどれか(今は {defs.mode!r})")
    return MODES[defs.mode]


def validate_defs(defs: CharacterDefs) -> None:
    """定義の打ち間違い・参照切れ・方式の約束違いを、形を作る前に止める."""
    mode = mode_of(defs)
    problems = mode.problems(defs)
    for name, cloth in defs.clothes.items():
        ctype = defs.cloth_types.get(cloth.type)
        if ctype is None:
            problems.append(f"服 {name}: 型 '{cloth.type}' が CLOTH_TYPES に無い")
            continue
        problems += [f"服 {name}: 型 {cloth.type} に無い寸法 '{k}'" for k in cloth.params if k not in ctype.defaults]
    for name, ctype in defs.cloth_types.items():
        problems += [f"服の型 {name}: {p}" for slot in ctype.slots for p in slot.problems(defs.project.materials)]
    for label, table, merge in (("顔", defs.face_types, face_spec.merged), ("髪型", defs.hair_styles, hair_spec.merged)):
        for key, overrides in table.items():
            try:
                merge(overrides, key)
            except KeyError as error:
                problems.append(f"{label} {key}: {error}")
    for key in defs.builds:
        try:
            defs.body_params(key)
        except (KeyError, ValueError) as error:
            problems.append(str(error))
    try:
        defs.body_params()
    except KeyError as error:
        problems.append(str(error))
    if problems:
        raise ValueError("キャラクターの定義に誤りがある:\n  " + "\n  ".join(problems))


# ----------------------------------------------------------------------
# 検証の流れ
# ----------------------------------------------------------------------


def check_all(defs: CharacterDefs) -> list[str]:
    """定義・素体・体格・顔・髪・服をすべて検証し、報告の行を返す。1つでも落ちたら例外."""
    validate_defs(defs)
    mode = mode_of(defs)
    lines = []

    base = defs.build_body()
    lines += [check_height(base), check_weights(base, "素体"), check_closed(base, "素体"), check_part_normals(base, "素体"), check_face_uv(base)]
    lines.append("体格 " + " ".join(check_build(base, defs.build_body(b), b, defs.builds[b]) for b in mode.builds(defs)))

    for hair_id in mode.hair_ids(defs):
        hair = defs.build_hair(hair_id)
        lines.append(check_closed(hair, f"髪 {hair_id}"))
        check_weights(hair, f"髪 {hair_id}")
        check_part_normals(hair, f"髪 {hair_id}")
        if mode.shape_keyed():
            _check_variant_topology(defs, mode, f"髪 {hair_id}", lambda b, h=hair_id: defs.build_hair(h, b), hair, follows_head=True)

    for outfit in mode.outfits(defs):
        cloth = defs.build_cloth(outfit.cloth, outfit.build)
        label = f"服 {outfit.cloth}({outfit.label})"
        check_closed(cloth, label)
        check_part_normals(cloth, label)
        check_weights(cloth, label)
        check_material_slots(cloth, len(defs.cloth_type(outfit.cloth).slots), label)
        params = defs.body_params(outfit.build)
        d = body_mesh.derive(params)
        report = [rule.check(cloth, params, d, label) for rule in defs.cloth_type(outfit.cloth).rules]
        lines.append(f"{label}: 頂点 {len(cloth.verts)} / 覆い {' '.join(report) or '規則なし'}")
    if mode.shape_keyed():
        for cloth_id in mode.cloth_ids(defs):
            _check_variant_topology(defs, mode, f"服 {cloth_id}", lambda b, c=cloth_id: defs.build_cloth(c, b), defs.build_cloth(cloth_id), follows_head=False)

    for face_id in mode.face_ids(defs):
        defs.face_params(face_id)  # 描画は書き出し時(numpy が要る)。ここでは値の誤りだけを見る
    lines += mode.extra_checks(defs)
    return lines


def _check_variant_topology(defs, mode, label, build_with, base: BodyData, follows_head: bool) -> None:
    """体格可変の方式で、髪・服が体格ごとに同じトポロジを保つか。髪は頭の大きさに追従しているか."""
    moved = 0.0
    for b in mode.builds(defs):
        other = build_with(b)
        check_same_topology(base, other, f"{label} の体格 '{b}'")
        if body_spec.changes_head(defs.builds[b]):
            moved = max(moved, max(sum((p - q) ** 2 for p, q in zip(u, v)) ** 0.5 for u, v in zip(base.verts, other.verts)))
    if follows_head and any(body_spec.changes_head(defs.builds[b]) for b in mode.builds(defs)) and moved < 1.0e-4:
        raise CheckError(f"{label} が頭の大きさに追従していない。頭だけ大きくすると髪を突き抜ける")
