"""モデルの形だけを検証する(Blender を使わない。1秒で終わる).

使い方(Unity プロジェクトのルートで):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/model/check.py
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/model/check.py --only Weapon_G01 --defs <定義ファイル>
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/model/check.py --list

形を作り直しながら試すときはこちらを回し、通ってから build.py(Blender)で書き出す。
成功なら [CHECK-OK]、失敗なら [CHECK-NG] を最後の行に出し、終了コード 1 で終わる。
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。以降の import より先に設定する
sys.dont_write_bytecode = True

import argparse  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))  # Tools/CraftTools(順は common/runner.py の docstring)

from common.runner import add_api_paths, run_main  # noqa: E402

add_api_paths("model")

from model.defs import build_and_check_all  # noqa: E402
from model.paths import DEFAULT_DEFS, load_defs  # noqa: E402


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="model_defs.py のモデルを組み立てて形を検証する")
    parser.add_argument("--defs", type=Path, default=DEFAULT_DEFS, help="定義ファイル")
    parser.add_argument("--only", nargs="+", default=None, help="検証するモデル名")
    parser.add_argument("--list", action="store_true", help="定義されているモデルを表示して終わる")
    args = parser.parse_args()
    defs = load_defs(args.defs)
    if args.list:
        for name, model in defs.models.items():
            print(f"{name}  {model.label}({model.archetype})")
        return True, f"{len(defs.models)} models"
    built = build_and_check_all(defs, set(args.only) if args.only else None)
    return True, f"{len(built)} models"


if __name__ == "__main__":
    run_main(main, ok_marker="[CHECK-OK]", ng_marker="[CHECK-NG]")
