"""モデルの定義(model_defs.py)を検証し、FBX に書き出して読み戻し、プレビューと一覧を作る(Blender で実行).

使い方(Unity プロジェクトのルートで):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- --only Weapon_G01
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- --defs <定義> --out <FBXの出力先> --preview <画像の出力先>

**1モデル = 1 FBX**(<out>/<モデル名>.fbx)。1つ足しても他のモデルの FBX は書き換わらない。
一覧(<out>/models.json)に、材質の初期値と各モデルの FBX・材質の並び・取り付け位置を書く(Unity 側で自動設定に使える)。
プレビューは <preview>/<モデル名>_{front,side,top,quarter,back,scale}.png。
定義に ASSEMBLIES があれば、パーツを組んだ姿も <preview>/<組んだ姿の名前>_*.png に描く(FBX にはしない)。

成否は [MODEL-OK] / [MODEL-NG] の行と終了コードで判断する(run.sh が --python-exit-code 1 を付けている)。
印はスクリプトの最後に出すが、そのあとに Blender 自身が "Blender quit" と出すので、出力の最後の行にはならない。
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。以降の import より先に設定する
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))  # Tools/CraftTools(順は common/runner.py の docstring)

from common.runner import add_api_paths, run_main, write_and_confirm  # noqa: E402

add_api_paths("model")

import bpy  # noqa: E402

from blender import script_args  # noqa: E402
from blender.fbx import export_static, verify_static_roundtrip  # noqa: E402
from blender.materials import create_materials  # noqa: E402
from blender.objects import create_object  # noqa: E402
from blender.preview import render_model  # noqa: E402
from blender.scene import purge_scene  # noqa: E402
from mesh.data import MeshData  # noqa: E402
from model.assembly import assemble  # noqa: E402
from model.defs import ModelDefs, build_and_check_all, build_model  # noqa: E402
from model.paths import DEFAULT_DEFS, DEFAULT_FBX_DIR, DEFAULT_PREVIEW_DIR, load_defs  # noqa: E402

MANIFEST_NAME = "models.json"
# 呼び出し側が照合する印。Unity など外部から読んだときに文字化けしても照合できるよう ASCII にする
OK_MARKER = "[MODEL-OK]"
NG_MARKER = "[MODEL-NG]"


def fbx_material_order(defs: ModelDefs, data: MeshData) -> list[str]:
    """FBX に入る材質の並び。親が先の順でメッシュをたどり、各メッシュの材質を MATERIALS の順で見て、初めて出た順に並べる.

    Blender の FBX 書き出しは、材質の枠をメッシュごとではなく「全メッシュを通して初めて出た順」で並べ直す
    (面の材質の割り当ては付け替えるので、見た目は変わらない)。親と子が材質を共有していて、子の中での順が
    MATERIALS の順と食い違うと、子の枠の並びが MATERIALS の順にならない。
    Blender の枠・読み戻しの期待・一覧(models.json)をこの並びにそろえ、Unity に入る並びと一致させる。
    共有が無ければ、各メッシュの並びは MATERIALS の順のまま変わらない。
    """
    order: list[str] = []
    for node in data.walk():
        for material_name in node.used_materials(defs.material_order):
            if material_name not in order:
                order.append(material_name)
    return order


def create_scene(defs: ModelDefs, data: MeshData) -> bpy.types.Object:
    """シーンを空にして、材質とモデル(子・取り付け位置を含む)を作る。根のオブジェクトを返す."""
    purge_scene()
    return create_object(data, create_materials(defs.materials), fbx_material_order(defs, data))


def export_model(defs: ModelDefs, name: str, data: MeshData, out_dir: Path) -> dict:
    """1モデルを FBX に書き出し、読み戻して確かめる。一覧に載せる情報を返す."""
    path = out_dir / f"{name}.fbx"
    root = create_scene(defs, data)
    write_and_confirm(path, lambda: export_static(str(path), root))
    print(f"  [出力] {path}")
    material_order = fbx_material_order(defs, data)
    print(f"  [検証] 読み戻し: {verify_static_roundtrip(str(path), data, material_order)}")
    model = defs.models[name]
    return {
        "name": name,
        "label": model.label,
        "archetype": model.archetype,
        "fbx": path.name,
        "meshes": [{"name": node.name, "materials": node.used_materials(material_order)} for node in data.walk()],
        "points": sorted(p for node in data.walk() for p in node.points),
    }


def write_manifest(defs: ModelDefs, out_dir: Path, entries: list[dict]) -> Path:
    """一覧を書き出す。--only で一部だけ作ったときは、既存の一覧のほかのモデルは残す."""
    path = out_dir / MANIFEST_NAME
    existing: dict[str, dict] = {}
    if path.exists():
        existing = {e["name"]: e for e in json.loads(path.read_text(encoding="utf-8")).get("models", [])}
    for entry in entries:
        existing[entry["name"]] = entry
    materials = [spec.to_json(name) for name, spec in defs.materials.items()]
    models = [existing[n] for n in defs.models if n in existing]  # 定義から消えたモデルは一覧から外す(FBX は消さない)
    # BOM なしの UTF-8 で書く(SOLDUSK の LESSONS: BOM 付きだと読む側の JSON パーサが落ちることがある)
    path.write_text(json.dumps({"materials": materials, "models": models}, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def render_assemblies(defs: ModelDefs, built: dict[str, MeshData], preview_dir: str) -> list[str]:
    """パーツを組んだ姿を描く。今回書き出したモデルを使うものだけを描き直す。描いた名前を返す."""
    rendered = []
    for name, assembly in defs.assemblies.items():
        used = {assembly.base, *assembly.parts.values()}
        if not used & set(built):
            continue
        # --only で一部だけ書き出したときは、残りのパーツをここで組み立てる
        meshes = {model: built[model] if model in built else build_model(defs, model) for model in used}
        create_scene(defs, assemble(name, assembly, meshes))
        render_model(preview_dir, name, defs.reference_height)
        rendered.append(name)
    return rendered


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="model_defs.py のモデルを FBX とプレビューに書き出す")
    parser.add_argument("--defs", type=Path, default=DEFAULT_DEFS, help="定義ファイル")
    parser.add_argument("--out", type=Path, default=DEFAULT_FBX_DIR, help="FBX と一覧の出力先")
    parser.add_argument("--preview", type=Path, default=DEFAULT_PREVIEW_DIR, help="プレビュー画像の出力先")
    parser.add_argument("--only", nargs="+", default=None, help="書き出すモデル名")
    parser.add_argument("--no-preview", action="store_true", help="プレビューを描かない")
    args = parser.parse_args(script_args())

    defs = load_defs(args.defs)
    built = build_and_check_all(defs, set(args.only) if args.only else None)

    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for name, data in built.items():
        print(f"■ {name} 書き出し")
        entries.append(export_model(defs, name, data, out_dir))
    print(f"[出力] {write_manifest(defs, out_dir, entries)}")

    if not args.no_preview:
        preview_dir = str(args.preview.resolve())
        for name, data in built.items():
            create_scene(defs, data)  # 読み戻しの検証がシーンを置き換えているので作り直す
            for path in render_model(preview_dir, name, defs.reference_height):
                print(f"  [プレビュー] {path}")
        for name in render_assemblies(defs, built, preview_dir):
            print(f"  [プレビュー] 組んだ姿 {name}")

    return True, f"{len(built)} models -> {out_dir}"


if __name__ == "__main__":
    run_main(main, ok_marker=OK_MARKER, ng_marker=NG_MARKER)
