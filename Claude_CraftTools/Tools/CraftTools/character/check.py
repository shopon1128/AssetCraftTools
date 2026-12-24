"""キャラクターの形だけを検証する(Blender を使わない。数秒で終わる).

使い方(Unity プロジェクトのルートで):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/character/check.py
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/character/check.py --defs <定義ファイル>

素体(全高・ウェイト・穴・面の向き・顔の UV)、体格バリアント(関節が動かないか・効いているか)、
髪と服(穴・面の向き・ウェイト・服が体を覆うか・体格可変ならトポロジが同じか)を見る。
成功なら [CHECK-OK]、失敗なら [CHECK-NG] の行を出し、終了コード 1 で終わる。
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。以降の import より先に設定する
sys.dont_write_bytecode = True

import argparse  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))  # Tools/CraftTools(順は common/runner.py の docstring)

from common.runner import add_api_paths, run_main  # noqa: E402

add_api_paths("character")

from character.defs import check_all, mode_of  # noqa: E402
from character.paths import DEFAULT_DEFS, load_defs  # noqa: E402


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="character_defs.py のキャラクターを組み立てて形を検証する")
    parser.add_argument("--defs", type=Path, default=DEFAULT_DEFS, help="定義ファイル")
    args = parser.parse_args()
    defs = load_defs(args.defs)
    for line in check_all(defs):
        print(f"  [OK] {line}")
    mode = mode_of(defs)
    return True, f"mode={mode.name} {len(mode.fbx_names(defs))} fbx"


if __name__ == "__main__":
    run_main(main, ok_marker="[CHECK-OK]", ng_marker="[CHECK-NG]")
