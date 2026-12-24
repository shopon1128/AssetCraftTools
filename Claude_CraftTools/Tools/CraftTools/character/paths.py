"""キャラクターの既定の置き場所と、定義ファイルの読み込み."""

from __future__ import annotations

from pathlib import Path

from character.defs import CharacterDefs
from common.project import load_project_defs
from common.runner import CRAFT_DATA, PROJECT_ROOT, load_module

DEFAULT_DEFS = CRAFT_DATA / "character_defs.py"
DEFAULT_OUT_DIR = PROJECT_ROOT / "Assets" / "Models" / "Generated" / "Characters"
# プレビュー画像は Unity に取り込ませないよう Assets の外に置く
DEFAULT_PREVIEW_DIR = CRAFT_DATA / "preview" / "character"


def load_defs(path: Path) -> CharacterDefs:
    """キャラクターの定義ファイルと、同じフォルダの project_defs.py(材質・大きさの基準)を読む."""
    project = load_project_defs(Path(path).resolve().parent)
    module = load_module(path, "Tools/CraftTools/templates/character_defs.py")
    return CharacterDefs.from_module(module, project)
