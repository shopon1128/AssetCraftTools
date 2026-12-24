"""プロジェクトのドット絵の定義(sprite_defs.py)を PNG のシートに書き出し、読み直して検査する.

使い方(Unity プロジェクトのルートで):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py                  # 全部書き出す
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py --only Goblin    # 組(group)かシートの名前で選ぶ
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py --list           # 定義されているシートの一覧
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sprite/build.py --defs <定義ファイル> --out <出力先> --preview <確認用の出力先>

定義ファイルには `SHEETS: list[Sheet]` を置く。Sheet は「名前・1コマの大きさ・コマ数・1コマを描く関数」など
(image/sheet.py)。定義ファイルは `from sprite_api import ...` だけを使う。同じフォルダのモジュールも import できる。

書き出すもの(流れと方針は image/export.py):
    <out>/<シートの名前>.png       行 = 向き、列 = コマのシート
    <out>/sprites.json              シートの一覧(全部を書き出したときだけ。Unity の JsonUtility で読める形)
    <preview>/<組>.png              確認用: 組ごとに全コマを拡大して、明るい下地と暗い下地に並べたもの(組の全シートを書き出したときだけ)
    <preview>/index.html            確認用: CSS だけで再生するページ(全部を書き出したときだけ)
    <preview>/gif/<シート>.gif       --gif を付けたとき

最後に成功なら [SPRITE-OK]、定義の誤り・検査の不合格なら [SPRITE-NG] を出し、終了コード 1 で終わる。
依存: Pillow(Tools/CraftTools/setup.sh で .venv に入る)
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない(定義ファイルの隣にもできてしまうため)。
# 以降の import より先に設定する必要がある
sys.dont_write_bytecode = True

import argparse  # noqa: E402
from pathlib import Path  # noqa: E402
from types import ModuleType  # noqa: E402

# 共通の処理(common/・image/)と sprite パッケージを使うため Tools/CraftTools を検索パスに足す
sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

from common.runner import CRAFT_DATA, PROJECT_ROOT, add_api_paths, load_module, run_main  # noqa: E402
from image.export import ExportSettings, export, list_lines, validate  # noqa: E402
from image.lineup import validate_lineup  # noqa: E402

add_api_paths("sprite")

DEFAULT_DEFS = CRAFT_DATA / "sprite_defs.py"
DEFAULT_OUT = PROJECT_ROOT / "Assets" / "Sprites" / "Generated"
# 確認用の画像は Assets の外に置く(Unity に取り込ませない)
DEFAULT_PREVIEW = CRAFT_DATA / "preview" / "sprite"
SETTINGS = ExportSettings(
    manifest_name="sprites.json",
    page_title="スプライト確認",
    preview_scale=4,
    tile_preview_scale=1,  # つながる1枚絵は大きいので、2×2 に並べたものを等倍で見る
)

OK_MARKER = "[SPRITE-OK]"  # 呼び出し側が成否を照合する印。文字化けしても照合できるよう ASCII にする
NG_MARKER = "[SPRITE-NG]"


def load_defs(path: Path) -> ModuleType:
    # 定義のフォルダのモジュールがツール側の同名のモジュール(fx・tiles など)に隠される場合は、load_module が止める
    return load_module(path, "Tools/CraftTools/templates/sprite_defs.py")


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="ドット絵の定義を PNG のシートに書き出し、検査する")
    parser.add_argument("--defs", type=Path, default=DEFAULT_DEFS, help="定義ファイル(既定: Tools/CraftData/sprite_defs.py)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="シートの出力先(既定: Assets/Sprites/Generated)")
    parser.add_argument("--preview", type=Path, default=DEFAULT_PREVIEW, help="確認用の出力先(既定: Tools/CraftData/preview/sprite)")
    parser.add_argument("--only", nargs="+", help="書き出すシートの名前か組(group)")
    parser.add_argument("--list", action="store_true", help="定義されているシートの一覧を出して終わる")
    parser.add_argument("--gif", action="store_true", help="シートの1行目を GIF にもする")
    args = parser.parse_args()

    defs = load_defs(args.defs)
    if not hasattr(defs, "SHEETS"):
        raise AttributeError("定義ファイルに SHEETS(Sheet のリスト)が無い")
    sheets = validate(defs.SHEETS)
    # 候補の見比べ(任意)。打ち間違いは描く前に止める
    lineup = validate_lineup(defs.LINEUP, sheets) if hasattr(defs, "LINEUP") else None
    if args.list:
        print("\n".join(list_lines(sheets)))
        return True, f"{len(sheets)} 枚"
    return export(sheets, args.only, args.out, args.preview, SETTINGS, args.gif, lineup=lineup)


if __name__ == "__main__":
    run_main(main, OK_MARKER, NG_MARKER)
