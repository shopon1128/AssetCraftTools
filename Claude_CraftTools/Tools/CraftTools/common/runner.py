"""コマンドの入口の定型処理(bpy なし。Blender の中でも外でも使う).

過去の失敗への対策を、すべての入口で同じ形に効かせるために1か所にまとめる:
- 成否の印は ASCII にして、スクリプトの最後に1行で出す(外部から照合する。日本語は文字化けで照合が壊れた: SOLDUSK の LESSONS)。
  呼び出し側は**印の行と終了コード**で判断する(Blender の中で動く入口では、印のあとに Blender 自身が "Blender quit" と出す)
- 例外はトレースバックを出したうえで印を出し、終了コード 1 で終わる(黙って 0 で終わらせない)
- 定義ファイルは、そのフォルダのモジュールも import できる状態で読み込む(ツール側の同名モジュールを優先する)

検索パスの順(全入口で同じ): 入口のスクリプトのフォルダ(Python の既定)→ Tools/CraftTools → 窓口のフォルダ(add_api_paths)
→ 定義ファイルのフォルダ(load_module が末尾に足す)。入口は Tools/CraftTools を `sys.path.insert(1, ...)` で足す。
"""

from __future__ import annotations

import importlib.util
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

CRAFT_TOOLS = Path(__file__).resolve().parents[1]  # <kit>/Tools/CraftTools
KIT_ROOT = CRAFT_TOOLS.parents[1]  # Tools/ と .claude/ のあるフォルダ。Unity のルートと同じとは限らない
# プロジェクトのデータは CraftTools の外に置く。CraftTools を新しい版で上書きしても消えないようにするため
CRAFT_DATA = KIT_ROOT / "Tools" / "CraftData"

UNITY_ROOT_MARKS = ("Assets", "ProjectSettings")  # Unity のルートに必ずある2つのフォルダ


def find_unity_root(start: Path) -> Path | None:
    """start から上へたどり、Unity プロジェクトのルートを探す(無ければ None).

    配布フォルダを中身ごとルートへ置くと KIT_ROOT = ルートだが、フォルダのまま置くと KIT_ROOT はその1つ下になる。
    KIT_ROOT を既定の出力先にすると、Unity から見えない Claude_CraftTools/Assets に書いてしまう
    (MagicDungeon・HoutiDungeon の2作で続けて起きた)。その書き間違いで Assets だけができていても
    ルートと取り違えないよう、ProjectSettings も必ず見る。
    """
    for folder in (start, *start.parents):
        if all((folder / mark).is_dir() for mark in UNITY_ROOT_MARKS):
            return folder
    return None


UNITY_ROOT = find_unity_root(KIT_ROOT)
PROJECT_ROOT = UNITY_ROOT or KIT_ROOT  # 書き出し先(Assets/…)の基準
# 音の書き出し先。書き出す側(sound/build.py)と、聞いて確かめる画面(review/)の両方が使う
SOUND_OUT = PROJECT_ROOT / "Assets" / "Audio" / "Generated"


def add_api_paths(*api_dirs: str) -> None:
    """定義ファイルが `from model_api import ...` のように窓口を import できるよう、窓口のフォルダを検索パスに足す.

    common(craft_api。project_defs.py が使う)は常に足す。
    """
    for name in ("common", *api_dirs):
        folder = str(CRAFT_TOOLS / name)
        if folder not in sys.path:
            sys.path.insert(2, folder)


def run_main(main: Callable[[], tuple[bool, str]], ok_marker: str, ng_marker: str) -> None:
    """main() を実行し、成否の印を1か所から出して終わる。main は (成功したか, 要約の1行) を返す.

    例外か失敗のときは、失敗の印を出して終了コード 1 で終わる。
    """
    try:
        ok, summary = main()
    except Exception as error:  # noqa: BLE001  定義の誤りも検証の不合格も同じ出口(印 + 終了コード 1)にそろえる
        traceback.print_exc()
        # 複数行のエラー文は1行にまとめる(呼び出し側は印の行を見る)
        print(f"{ng_marker} {type(error).__name__}: {' / '.join(str(error).splitlines())}")
        sys.exit(1)
    if UNITY_ROOT is None:
        # Unity の外で使うのは正しい使い方でもある(手本の書き出しなど)ので、止めずに知らせるだけにする
        print(f"注意: Unity プロジェクト({' と '.join(UNITY_ROOT_MARKS)} のあるフォルダ)が上に無い。出力先を省くと {PROJECT_ROOT}/Assets の下に書く")
    print(f"{ok_marker if ok else ng_marker} {summary}")
    if not ok:
        sys.exit(1)


def write_and_confirm(path: Path, write: Callable[[], None]) -> None:
    """write() でファイルを書き、**更新時刻が実際に進んだか**で成否を確かめる.

    成否はログの文字列ではなく結果そのもので見る(SOLDUSK の LESSONS: ログだけを信じて、書けていないのに成功と判定した)。
    """
    path = Path(path)
    before = path.stat().st_mtime_ns if path.exists() else None
    write()
    if not path.exists() or path.stat().st_mtime_ns == before:
        raise RuntimeError(f"{path} が書き出されていない(更新時刻が変わっていない)")


API_SUFFIX = "_api.py"  # 定義ファイルの窓口(sound_api.py など)。このファイルがあるフォルダは、名前だけで import される


def tool_module_files() -> dict[str, Path]:
    """名前だけで import されうるツール側のモジュール(窓口のあるフォルダの直下の .py。入口のフォルダも同じ)."""
    found: dict[str, Path] = {}
    for folder in sorted(p for p in CRAFT_TOOLS.iterdir() if p.is_dir()):
        if any(folder.glob(f"*{API_SUFFIX}")):
            for module in folder.glob("*.py"):
                found.setdefault(module.stem, module)
    return found


def reject_shadowed_modules(path: Path) -> None:
    """定義のフォルダのモジュールが、同じ名前のツール側・標準のモジュールに隠されるなら止める.

    定義のフォルダは検索パスの末尾に足す(下の load_module)ので、`tiles.py` や `defs.py` のような名前のファイルを置くと、
    ツール側の同名のモジュールが読み込まれ、自作のほうはエラーも出ずに無視される(2026-11-18 の設計レビューで再現)。
    Tools/CraftData は全部の入口で共有するので、今の入口の検索パスではなく、全部の窓口のフォルダの名前で判定する
    (どの入口で書き出しても同じ結果にし、名前がぶつかるファイルを置いたその作業中に止めるため)。
    """
    path = Path(path).resolve()
    tool_modules = tool_module_files()
    for candidate in sorted(path.parent.glob("*.py")):
        name = candidate.stem
        # import の名前にならないファイル(ハイフン入りなど)は import されないので見ない。
        # ドット入りの名前を find_spec に渡すと親のパッケージを読み込んでしまうので、識別子だけにする。
        # 定義ファイル自身も見る: load_module はファイル名で登録するので、json.py・synth.py のような名前だと
        # 標準・ツール側のモジュールの登録を上書きし、後の import がすり替わる(2026-12-01 の設計レビューで再現)
        if not name.isidentifier() or name.startswith("__"):
            continue
        if name in tool_modules:
            shadow: str | None = str(tool_modules[name])
        else:
            spec = importlib.util.find_spec(name)
            shadow = spec.origin if spec is not None and spec.origin is not None else None
            if shadow is not None and Path(shadow).resolve() == candidate.resolve():
                shadow = None
        if shadow is not None:
            raise ImportError(
                f"{candidate.name} は、同じ名前の {shadow} が先に読み込まれるので使われない。"
                "ファイルの名前を変える(例: 作品名を付ける)"
            )


def load_module(path: Path, template_hint: str) -> ModuleType:
    """定義ファイルを読み込む。定義ファイルと同じフォルダのモジュール(project_defs.py など)も import できる.

    同じフォルダのモジュールが、ツール側・標準の同名のモジュールに隠される場合は、読み込む前に止める。
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"定義ファイルが無い: {path}({template_hint} をコピーして作る)")
    reject_shadowed_modules(path)
    # 末尾に足す: 定義のフォルダに同名のファイル(model_api.py など)があっても、ツール側のモジュールを優先する
    folder = str(path.resolve().parent)
    if folder not in sys.path:
        sys.path.append(folder)
    # ファイル名で登録する。ほかの定義ファイルが `from project_defs import ...` と書いたときに、
    # 読み直さずに同じモジュール(同じ表)を受け取れるようにするため。
    # 決まった名前(anim_defs など)で登録すると、astronaut_anim_defs.py のように名前の違う定義を読んだとき、
    # 同じフォルダの本物の anim_defs.py が「別のファイルに隠される」と reject_shadowed_modules に誤って止められる(2026-12-01)
    module_name = path.stem
    registered = sys.modules.get(module_name)
    registered_file = getattr(registered, "__file__", None)
    if registered_file is not None and Path(registered_file).resolve() != path.resolve():
        # 別のフォルダの同じ名前の定義(project_defs.py など)を1回の実行で2つ読むと、先に読んだほうが import で返り続ける
        raise ImportError(f"{path.name} と同じ名前の {registered_file} がすでに読み込まれている。ファイルの名前を変える(例: 作品名を付ける)")
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    # 登録してから実行する(実行中に同じフォルダのモジュールから import されても、同じモジュールを返すため)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module
