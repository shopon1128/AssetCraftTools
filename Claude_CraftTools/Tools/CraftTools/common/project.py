"""プロジェクト共通の定義(project_defs.py: 材質の表・大きさの基準)の読み込み.

材質の表は**プロジェクトに1つだけ**にする。Unity は同じ名前の材質を1つにまとめるので、モデルとキャラクターで
別々の表を持つと、検査に引っかからずにどちらかの色が負ける。ツールは project_defs.py を自分で読み、
材質と大きさの基準はそこからだけ受け取る(各定義ファイルの約束に頼らない)。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from common.material import Material
from common.runner import load_module

PROJECT_DEFS_NAME = "project_defs"

# 古い形式の定義ファイルにあった名前 → 今の置き場所。残っていたら黙って無視せず止める
_LEGACY_NAMES: dict[str, str] = {"PREVIEW_REFERENCE_HEIGHT": "REFERENCE_HEIGHT"}


@dataclass(frozen=True)
class ProjectDefs:
    materials: dict[str, Material]
    reference_height: float | None  # 大きさの基準(キャラクターの身長)。プレビューで横に立てる棒の高さ

    @property
    def material_order(self) -> list[str]:
        return list(self.materials)


def load_project_defs(folder: Path) -> ProjectDefs:
    """folder の project_defs.py を読む(定義ファイルと同じフォルダに置く)."""
    module = load_module(
        Path(folder) / f"{PROJECT_DEFS_NAME}.py",
        "Tools/CraftTools/templates/project_defs.py(古い形式の定義からの移行は README の「更新」を参照)",
    )
    return ProjectDefs(materials=getattr(module, "MATERIALS", {}), reference_height=getattr(module, "REFERENCE_HEIGHT", None))


def reject_local_tables(module: ModuleType, project: ProjectDefs) -> None:
    """定義ファイルが、project_defs.py とは別の材質の表・大きさの基準を持っていたら止める(移し先を案内する).

    `from project_defs import MATERIALS` のように同じものを取り込んでいるだけなら通す。
    """
    for legacy, current in _LEGACY_NAMES.items():
        if hasattr(module, legacy):
            raise ValueError(
                f"{module.__name__}.py の {legacy} は古い形式。{PROJECT_DEFS_NAME}.py の {current} へ移し、ここからは消す"
                "(README の「更新」を参照)"
            )
    for attr, shared in (("MATERIALS", project.materials), ("REFERENCE_HEIGHT", project.reference_height)):
        if hasattr(module, attr) and getattr(module, attr) is not shared:
            raise ValueError(
                f"{module.__name__}.py に独自の {attr} がある。材質の表と大きさの基準はプロジェクトに1つだけにするため、"
                f"同じフォルダの {PROJECT_DEFS_NAME}.py(ひな形: Tools/CraftTools/templates/{PROJECT_DEFS_NAME}.py)へ移し、"
                f"ここからは消す(古い形式の定義の移行。README の「更新」を参照)"
            )
