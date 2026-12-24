"""このプロジェクトの UI 画像(枠・帯・ボタン・アイコン・ロゴ・カード・粒など、滑らかな絵)の定義.

置き場所: Tools/CraftData/ui_defs.py(ひな形は Tools/CraftTools/templates/ui_defs.py)。書き出しは:
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py
描く関数・寸法と色のデータ・確認用の見本・検証は、このファイルと同じフォルダに別のモジュールとして置いてよい
(手本の ui_spec.py・ui_draw.py・ui_scenes.py・ui_checks.py のように)。ファイル名は作品名を付ける(ツール側と名前がぶつかると止まる)。

絵の方針:
    (基準の画面解像度・世界観の色(地・縁・文字)・文字に使うフォントとその置き場所・Unity での使い方(色を掛ける白い部品か、9スライスか)。
     例: 「1920×1080。紺の地に金の縁、文字は象牙色。粒は白で描き Unity で色を掛ける。枠は 9 スライス」)

要る画像の一覧(出来事・役 → 名前 → 大きさ → Unity での使い方):
    (例: 当たりの演出 → UI/CutIn_Hit → 2048×320 → Image に貼り、文字は TextMeshPro で載せる)

書き方の手本: Tools/CraftTools/samples/pandorajack_ui/(トランプ 53 枚・UI の部品 22 枚・画面のように組んだ見本 14 枚・部品ごとの検証)
"""

from __future__ import annotations

from pathlib import Path

# import は ui_api からだけにする(ツールの更新で中のファイル構成が変わっても壊れないように)
from ui_api import Frame, Sheet, shrink, still  # noqa: F401

# 書き出す画像の並び。1枚絵は still(名前, (幅, 高さ), 描く関数, group=組)。名前は出力先からの相対パス(拡張子なし)。
# 辺は 4 の倍数にする(テクスチャ圧縮の前提。違えば検査で止まる)
SHEETS: list[Sheet] = []


def VERIFY(out_dir: Path) -> list[str]:  # noqa: N802  入口が名前で探す(SHEETS と同じく大文字)
    """書き出したファイルを読み直して、部品ごとの約束(透明であるべき所・文字と地のコントラストなど)を確かめる.

    不合格は ValueError で止める。報告の行を返す。要らなければ、この関数ごと消してよい。
    """
    return []
