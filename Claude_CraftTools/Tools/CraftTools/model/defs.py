"""モデルの定義ファイル(model_defs.py)の書式と、組み立て・検証の流れ(bpy なし).

## モデル = 型 + 数値(SOLDUSK の武器モデル設計より)
- **型(Archetype)**は「組み立て方」を持つ。組み立て関数1つと、寸法の既定値と、守るべき規則
- **モデル(ModelDef)**は「型の既定からの差分」だけを持つ

同じ型のモデルを足すときは MODELS に1行足すだけで、コードは触らない。
部品の位置を自由に並べるデータにしないのは、そうすると「握りが原点にあるか」「銃口が一番前にあるか」を
保証できなくなるため。型ごとの関数なら、寸法がどう変わっても部品どうしの位置関係は関数が決める。

## 定義ファイル(model_defs.py)に置く名前
    ARCHETYPES: dict[str, Archetype]        型
    MODELS: dict[str, ModelDef]             モデル。キーがそのまま FBX のファイル名・オブジェクト名になる
    ASSEMBLIES: dict[str, AssemblyDef]      (無くてもよい)パーツを組んだ姿。プレビューだけに使う
材質の表と大きさの基準(キャラクターの身長)は、同じフォルダの **project_defs.py** にだけ書く。
ツールが project_defs.py を自分で読む(common.project)。model_defs.py に別の表があれば止める。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

from common.material import Material
from common.project import ProjectDefs, reject_local_tables
from mesh.checks import CheckError, ModelRule, PointRule, check_materials, check_names, check_shape
from mesh.data import MeshData
from model.assembly import AssemblyDef

# モデル名に使える文字。ファイル名・Unity のオブジェクト名になるので ASCII に限る
# (日本語のファイル名は外部ツールとの境界で化けやすい。LESSONS「境界では文字コードを両側で明示する」)
MODEL_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class Archetype:
    """型。build(mesh, params) が mesh に部品と取り付け位置を足す.

    points は「取り付け位置の名前 → 規則(無ければ None)」。build は**ここにある名前を全部、過不足なく**
    mesh.points に入れる(足りない・余計な位置があれば止める)。
    """

    build: Callable[[MeshData, dict[str, Any]], None]
    defaults: dict[str, Any]
    label: str = ""
    points: dict[str, PointRule | None] = field(default_factory=dict)
    rules: tuple[ModelRule, ...] = ()


@dataclass(frozen=True)
class ModelDef:
    """モデル。params は型の defaults からの差分だけを書く.

    points は、このモデルにだけある取り付け位置の名前(補助エンジンの付いた機体の、補助の噴射口など)。
    型の points に足すと、その部品の無いモデルが「約束の位置が無い」で止まるため、モデルの側に書く。
    """

    archetype: str
    label: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    points: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelDefs:
    """定義ファイル1つぶんの中身."""

    materials: dict[str, Material]
    archetypes: dict[str, Archetype]
    models: dict[str, ModelDef]
    reference_height: float | None = None  # プレビューで横に立てる棒の高さ(キャラクターの身長)
    assemblies: dict[str, AssemblyDef] = field(default_factory=dict)

    @staticmethod
    def from_module(module: ModuleType, project: ProjectDefs) -> ModelDefs:
        """型とモデルは定義ファイルから、材質と大きさの基準はプロジェクト共通の定義から受け取る."""
        reject_local_tables(module, project)
        return ModelDefs(
            materials=project.materials,
            archetypes=getattr(module, "ARCHETYPES", {}),
            models=getattr(module, "MODELS", {}),
            reference_height=project.reference_height,
            assemblies=getattr(module, "ASSEMBLIES", {}),
        )

    @property
    def material_order(self) -> list[str]:
        return list(self.materials)

    def merged(self, name: str) -> dict[str, Any]:
        """型の既定値に、モデルごとの差分を重ねた寸法を返す."""
        model = self.models[name]
        params = dict(self.archetypes[model.archetype].defaults)
        params.update(model.params)
        return params

    def points(self, name: str) -> dict[str, PointRule | None]:
        """型の取り付け位置に、モデルにだけある位置を足して返す."""
        model = self.models[name]
        return {**self.archetypes[model.archetype].points, **dict.fromkeys(model.points)}


def validate_defs(defs: ModelDefs) -> None:
    """定義の打ち間違いを、メッシュを作る前に止める.

    特に**差分のキー名の打ち間違い**は、黙って無視されると「数値を変えたのに形が変わらない」になり、原因に気づきにくい。
    """
    problems: list[str] = []
    for name, material in defs.materials.items():
        problems += [f"材質 {name}: {problem}" for problem in material.problems()]
    for name, model in defs.models.items():
        if not MODEL_NAME_PATTERN.match(name):
            problems.append(f"{name}: モデル名は英字で始まる英数字と _ だけ(ファイル名・Unity のオブジェクト名になる)")
        archetype = defs.archetypes.get(model.archetype)
        if archetype is None:
            problems.append(f"{name}: 型 '{model.archetype}' が ARCHETYPES に無い")
            continue
        for key, value in model.params.items():
            if key not in archetype.defaults:
                problems.append(f"{name}: 型 {model.archetype} に無い寸法 '{key}'")
            elif type(value) is not type(archetype.defaults[key]) and not (
                isinstance(value, (int, float)) and isinstance(archetype.defaults[key], (int, float))
            ):
                problems.append(f"{name}: '{key}' の型が既定値と違う({value!r} / 既定 {archetype.defaults[key]!r})")
        for key, value in defs.merged(name).items():
            if key.endswith("_material") and value not in defs.materials:
                problems.append(f"{name}: {key} の材質 '{value}' が MATERIALS に無い")
    for name, assembly in defs.assemblies.items():
        if not MODEL_NAME_PATTERN.match(name) or name in defs.models:
            problems.append(f"{name}: 組んだ姿の名前は英字で始まる英数字と _ だけで、モデルの名前と重ねない(画像のファイル名になる)")
        missing = sorted({assembly.base, *assembly.parts.values()} - set(defs.models))
        if missing:
            problems.append(f"{name}: MODELS に無いモデルを使っている {missing}")
            continue
        has_archetype = defs.models[assembly.base].archetype in defs.archetypes
        unknown = sorted(set(assembly.parts) - set(defs.points(assembly.base))) if has_archetype else []
        if unknown:
            problems.append(f"{name}: 土台 {assembly.base} に無い取り付け位置 {unknown}")
    if problems:
        raise ValueError("モデルの定義に誤りがある:\n  " + "\n  ".join(problems))


def build_model(defs: ModelDefs, name: str) -> MeshData:
    """モデルを1つ組み立てる(検証はしない)."""
    if name not in defs.models:
        raise KeyError(f"モデル '{name}' が MODELS に無い")
    archetype = defs.archetypes[defs.models[name].archetype]
    mesh = MeshData(name)
    archetype.build(mesh, defs.merged(name))
    expected = set(defs.points(name))
    if set(mesh.points) != expected:
        raise CheckError(f"{name}: 取り付け位置が型の約束と違う(約束 {sorted(expected)} / 実際 {sorted(mesh.points)})")
    return mesh


def check_model(defs: ModelDefs, name: str, mesh: MeshData) -> list[str]:
    """組み立てたモデルを検証する。落ちたら CheckError。報告の行を返す."""
    archetype = defs.archetypes[defs.models[name].archetype]
    lines = check_shape(mesh)
    lines.append(check_names(mesh))
    lines.append(check_materials(mesh, defs.material_order))
    lines += [rule.check(mesh) for rule in archetype.rules]
    for point_name, rule in defs.points(name).items():
        position = mesh.points[point_name]
        lines.append(
            rule.check(mesh, point_name, position)
            if rule is not None
            else f"{point_name}=({position[0]:+.3f}, {position[1]:+.3f}, {position[2]:+.3f})(規則なし)"
        )
    return lines


def build_and_check_all(defs: ModelDefs, only: set[str] | None = None) -> dict[str, MeshData]:
    """全モデル(または only のモデル)を組み立てて検証し、結果を表示する。1つでも落ちたら例外."""
    validate_defs(defs)
    if only is not None:
        unknown = sorted(only - set(defs.models))
        if unknown:
            raise KeyError(f"MODELS に無い名前: {', '.join(unknown)}")
    built: dict[str, MeshData] = {}
    for name, model in defs.models.items():
        if only is not None and name not in only:
            continue
        mesh = build_model(defs, name)
        print(f"■ {name} {model.label}({model.archetype})")
        for line in check_model(defs, name, mesh):  # 検証のエラー文には、どのモデル(メッシュ)かが入っている
            print(f"  [OK] {line}")
        built[name] = mesh
    return built
