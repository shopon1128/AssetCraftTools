"""キャラクター1人分の定義を、名前から読む(build.py と export.py の両方が使う).

定義は 名前_defs.py(頭)・名前_outfit.py(体と服)・名前_rig.py(骨・揺れ物・ポーズ・動き)の3つに分かれている。
1つずつ選ばせると、別のキャラクターの服や骨と組み合わせても途中まで動いてしまうので、名前だけを選ばせる。
"""

from __future__ import annotations

import argparse
from pathlib import Path
from types import ModuleType

from common.runner import CRAFT_DATA, load_module

_SAMPLE = "Tools/CraftTools/samples/rei/rei"  # 定義が無いときに、コピー元として知らせる手本


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--name", required=True, help="キャラクターの名前。定義のファイル名の頭(rei なら rei_defs.py・rei_outfit.py・rei_rig.py を読む)")
    parser.add_argument("--data", type=Path, default=CRAFT_DATA, help="定義のあるフォルダ。手本を組むなら Tools/CraftTools/samples/rei")


def head(args: argparse.Namespace) -> ModuleType:
    """頭の定義."""
    return _load(args, "defs")


def body(args: argparse.Namespace) -> tuple[ModuleType, ModuleType]:
    """(体と服の定義, 骨の定義)."""
    return _load(args, "outfit"), _load(args, "rig")


def _load(args: argparse.Namespace, kind: str) -> ModuleType:
    return load_module(args.data / f"{args.name}_{kind}.py", f"{_SAMPLE}_{kind}.py")
