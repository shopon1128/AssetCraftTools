"""プロジェクト共通の定義ファイル(Tools/CraftData/project_defs.py)が import してよい名前の一覧.

project_defs.py には、音源・モデル・キャラクターで共有する事実(材質の表・大きさの基準)だけを置く。
ここに載せた名前を消す・意味を変えるときは、利用者のデータを壊す変更として扱う。
"""

from common.material import Material

__all__ = ["Material"]
