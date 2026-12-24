"""モデルの既定の置き場所と、定義ファイルの読み込み."""

from __future__ import annotations

from pathlib import Path

from common.project import load_project_defs
from common.runner import CRAFT_DATA, PROJECT_ROOT, load_module
from model.defs import ModelDefs

DEFAULT_DEFS = CRAFT_DATA / "model_defs.py"
DEFAULT_FBX_DIR = PROJECT_ROOT / "Assets" / "Models" / "Generated"
# プレビュー画像は Unity に取り込ませないよう Assets の外に置く
DEFAULT_PREVIEW_DIR = CRAFT_DATA / "preview" / "model"


def load_defs(path: Path) -> ModelDefs:
    """モデルの定義ファイルと、同じフォルダの project_defs.py(材質・大きさの基準)を読む.

    project_defs.py を先に読む。model_defs.py が `from project_defs import ...` と書いても同じ表を受け取る。
    """
    project = load_project_defs(Path(path).resolve().parent)
    module = load_module(path, "Tools/CraftTools/templates/model_defs.py")
    return ModelDefs.from_module(module, project)
