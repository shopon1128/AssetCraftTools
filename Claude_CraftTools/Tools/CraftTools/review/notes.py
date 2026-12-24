"""まだ対応していない赤入れを読む・対応済みにする(Claude が使う入口).

使い方(Tools/ のある場所で):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/review/notes.py list              # 未対応の赤入れを全部出す
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/review/notes.py done <名前> ...    # 直し終えたものを対応済みへ移す

done は、最後の list の後に描き足されたものがあれば、何も移さずに [NOTES-NG] で断る。
list は、赤を焼き込んだ絵(大きい画像は印ごとの寄り、動きは描かれたコマごと)を書き出してパスを出す。コメントだけでは場所が分からないので、必ず絵を見る。
音への赤入れは、コメントの中の [分:秒] がその位置を指す。
成功なら [NOTES-OK]、失敗なら [NOTES-NG] を出し、終了コード 1 で終わる。
依存: Pillow(Tools/CraftTools/setup.sh で .venv に入る)
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。以降の import より先に設定する必要がある
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

from common.runner import CRAFT_DATA, KIT_ROOT, SOUND_OUT  # noqa: E402
from review.gallery import KINDS, Gallery  # noqa: E402
from review.marks import render_note, stroke_places  # noqa: E402
from review.store import Note, NoteStore, OpenNote  # noqa: E402

DEFAULT_REVIEW = CRAFT_DATA / "review"
OK_MARKER = "[NOTES-OK]"
NG_MARKER = "[NOTES-NG]"


def state(note: Note, versions: dict[str, str]) -> str:
    """赤入れの後にどうなったか(直した後のものを、直す前の指摘と見比べて迷わないように)."""
    version = versions.get(note.source)
    if version is None:
        return "今は見つからない"
    return "赤入れのときのまま" if version == note.version else "赤入れの後に作り直されている"


def list_notes(store: NoteStore, gallery: Gallery) -> tuple[bool, str]:
    found, problems = store.open_notes()
    versions = {item.key: item.version for item in gallery.items()[0]}
    for item in found:
        try:
            print("\n".join(note_lines(item, versions)))
        except Exception as error:  # noqa: BLE001  1件が出せないだけで、ほかの赤入れまで見えなくしない
            traceback.print_exc()
            problems.append(f"{item.folder}: {type(error).__name__}: {error}")
            continue
        store.mark_listed(item)
    for problem in problems:
        print(f"  読めない赤入れ: {problem}")
    # 0 件のとき、探す場所の間違いと「本当に無い」を区別できるよう、見た場所を必ず出す
    unread = f"・読めないもの {len(problems)} 件" if problems else ""
    return not problems, f"未対応の赤入れ {len(found)} 件{unread}(見た場所: {store.root})"


def note_lines(item: OpenNote, versions: dict[str, str]) -> list[str]:
    note = item.note
    lines = [
        f"■ {item.folder.name}({note.saved_at})",
        f"  {KINDS[note.kind].label}: {(KIT_ROOT / note.source).resolve()}({state(note, versions)})",
    ]
    if note.motion:
        lines.append(f"  名前: {note.motion.name}({note.motion.frames}コマ × {note.motion.rows}行、{note.motion.fps:g} fps)")
    comment = note.comment.strip() or "(なし。赤で描いた所を見る)"
    lines.append("  コメント: " + "\n            ".join(comment.splitlines()))
    pictures = render_note(item.folder, note)
    lines += [f"  {picture.caption}: {picture.path}" for picture in pictures]
    if note.strokes and not pictures:
        lines.append("  描いたときの絵が残っていない(作り直しと重なった)。赤の位置だけが分かる(描いたときの絵の画素):")
        lines += [f"    {place}" for place in stroke_places(note)]
    return lines


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="確認用画像への赤入れを読む・対応済みにする")
    parser.add_argument("--review", type=Path, default=DEFAULT_REVIEW, help="赤入れの保存先(既定: Tools/CraftData/review)")
    parser.add_argument("--preview", type=Path, default=CRAFT_DATA / "preview", help="確認用の画像のフォルダ(serve.py に渡したものと同じにする)")
    parser.add_argument("--sounds", type=Path, default=SOUND_OUT, help="音のフォルダ(serve.py に渡したものと同じにする)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="未対応の赤入れを出す")
    done = commands.add_parser("done", help="対応済みへ移す")
    done.add_argument("names", nargs="+", help="list に出た名前")
    args = parser.parse_args()

    store = NoteStore(args.review.resolve())
    if args.command == "list":
        return list_notes(store, Gallery(args.preview.resolve(), args.sounds.resolve()))
    moved = store.finish(args.names)
    for path in moved:
        print(f"  対応済み: {path}")
    return True, f"{len(moved)} 件を対応済みにした(残り {len(store.open_notes()[0])} 件)"


if __name__ == "__main__":
    # 共通の run_main は Unity への書き出し先の注意を出す。ここは Assets に何も書かず、紛らわしいので使わない
    try:
        ok, summary = main()
    except Exception as error:  # noqa: BLE001  失敗の出口を印 + 終了コード 1 にそろえる(run_main と同じ約束)
        traceback.print_exc()
        print(f"{NG_MARKER} {type(error).__name__}: {' / '.join(str(error).splitlines())}")
        sys.exit(1)
    print(f"{OK_MARKER if ok else NG_MARKER} {summary}")
    sys.exit(0 if ok else 1)
