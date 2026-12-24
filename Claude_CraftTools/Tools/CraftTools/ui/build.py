"""プロジェクトの UI 画像の定義(ui_defs.py)を PNG に書き出し、読み直して検査する.

使い方(Unity プロジェクトのルートで):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py                    # 全部書き出す
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py --only hit         # 組(group)か名前で選ぶ
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py --list             # 定義されている画像の一覧
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py --defs <定義ファイル> --out <出力先> --preview <確認用の出力先>

定義ファイルには `SHEETS: list[Sheet]` を置く(1枚絵は ui_api.still で作る)。部品ごとの検証は
`VERIFY(out_dir) -> list[str]` に書ける(書き出したファイルを読み直して確かめ、不合格は ValueError)。
定義ファイルは `from ui_api import ...` だけを使う。同じフォルダのモジュールも import できる。

書き出すもの(流れと方針は image/export.py。ドット絵の sprite/build.py と同じ流れ):
    <out>/<名前>.png                  UI の画像(Unity では Texture Type = Sprite (2D and UI))
    <out>/ui.json                     画像の一覧(全部を書き出したときだけ)
    <preview>/<組>.png                確認用: 部品を明るい市松模様と暗い下地に並べたもの(大きい部品は縮めて並べる)
    <preview>/preview_only/<名前>.png  確認用: 定義に書いた見本(部品を画面のように組んだ絵など。Unity に取り込ませない)
    <preview>/index.html              確認用: 全部の画像を並べたページ(全部を書き出したときだけ)

ドット絵との違い(ExportSettings): 確認用の画像は補間して縮める / 端に触れる絵を止めない(枠・帯は端まで描く) /
辺は 4 の倍数に限る(テクスチャ圧縮の前提)。
最後に成功なら [UI-OK]、定義の誤り・検査や検証の不合格なら [UI-NG] を出し、終了コード 1 で終わる。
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

# 共通の処理(common/・image/)と ui パッケージを使うため Tools/CraftTools を検索パスに足す
sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

from common.runner import CRAFT_DATA, PROJECT_ROOT, add_api_paths, load_module, run_main  # noqa: E402
from image.export import ExportSettings, export, list_lines, validate  # noqa: E402
from image.preview import SMOOTH  # noqa: E402

add_api_paths("ui")

DEFAULT_DEFS = CRAFT_DATA / "ui_defs.py"
DEFAULT_OUT = PROJECT_ROOT / "Assets" / "UI" / "Generated"
# 確認用の画像は Assets の外に置く(Unity に取り込ませない)
DEFAULT_PREVIEW = CRAFT_DATA / "preview" / "ui"
TEXTURE_BLOCK = 4  # テクスチャ圧縮(ASTC・BC)のブロックの辺。画像の辺をこの倍数にする
SETTINGS = ExportSettings(
    manifest_name="ui.json",
    page_title="UI 画像の確認",
    preview_scale=1,  # 小さい部品は等倍で見る(大きい部品は確認用の画像の中で縮める)
    tile_preview_scale=1,
    preview_style=SMOOTH,
    check_edges=False,
    size_multiple=TEXTURE_BLOCK,
)

OK_MARKER = "[UI-OK]"  # 呼び出し側が成否を照合する印。文字化けしても照合できるよう ASCII にする
NG_MARKER = "[UI-NG]"


def load_defs(path: Path) -> ModuleType:
    # 定義のフォルダのモジュールがツール側の同名のモジュール(text・smooth など)に隠される場合は、load_module が止める
    return load_module(path, "Tools/CraftTools/templates/ui_defs.py")


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="UI 画像の定義を PNG に書き出し、検査する")
    parser.add_argument("--defs", type=Path, default=DEFAULT_DEFS, help="定義ファイル(既定: Tools/CraftData/ui_defs.py)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="画像の出力先(既定: Assets/UI/Generated)")
    parser.add_argument("--preview", type=Path, default=DEFAULT_PREVIEW, help="確認用の出力先(既定: Tools/CraftData/preview/ui)")
    parser.add_argument("--only", nargs="+", help="書き出す画像の名前か組(group)")
    parser.add_argument("--list", action="store_true", help="定義されている画像の一覧を出して終わる")
    args = parser.parse_args()

    defs = load_defs(args.defs)
    if not hasattr(defs, "SHEETS"):
        raise AttributeError("定義ファイルに SHEETS(Sheet のリスト)が無い")
    sheets = validate(defs.SHEETS)
    verify = getattr(defs, "VERIFY", None)
    if verify is not None and not callable(verify):
        raise TypeError("定義ファイルの VERIFY は、出力先を受け取って報告の行のリストを返す関数にする")
    if args.list:
        print("\n".join(list_lines(sheets)))
        return True, f"{len(sheets)} 枚"
    return export(sheets, args.only, args.out, args.preview, SETTINGS, verify=verify)


if __name__ == "__main__":
    run_main(main, OK_MARKER, NG_MARKER)
