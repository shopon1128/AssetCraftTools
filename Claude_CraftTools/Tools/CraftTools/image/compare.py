"""2つのフォルダの PNG を画素で比べる(見た目を変えないはずの変更の確認・承認版との比較).

使い方:
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/image/compare.py <変更前のフォルダ> <変更後のフォルダ>

同じ相対パスの PNG どうしを、大きさ・モード・画素で比べる。違うものは、色ごとの外接矩形と画素数の表を出す
(GRADIENT の LESSONS: 「承認版より不細工」と言われたとき、目で比べても分からなかった差が、この表ですぐ分かった)。
一致しない PNG・片方にしか無い PNG があれば [COMPARE-NG]、すべて一致すれば [COMPARE-OK]。
1枚も比べられなかったとき(PNG が無いフォルダ・ファイルを渡した・パスの誤り)も [COMPARE-NG]。
「違いが無い」のではなく「何も確かめていない」ので、合格にすると誤ったパスの照合が通ってしまう。
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image

OK_MARKER = "[COMPARE-OK]"
NG_MARKER = "[COMPARE-NG]"
MAX_COLOR_ROWS = 12  # 1ファイルにつき表に出す色の数(差の大きい順)

Box = tuple[int, int, int, int]


def load(path: Path) -> Image.Image:
    with Image.open(path) as opened:
        return opened.copy()


def same_pixels(a: Image.Image, b: Image.Image) -> bool:
    return a.size == b.size and a.mode == b.mode and a.tobytes() == b.tobytes()


def color_stats(image: Image.Image) -> dict[tuple[int, ...], tuple[int, Box]]:
    """色ごとの画素数と外接矩形(透明な画素は数えない)."""
    rgba = image.convert("RGBA")
    # getdata は Pillow 14 で無くなるので、画素アクセスで読む
    pixels = rgba.load()
    count: dict[tuple[int, ...], int] = defaultdict(int)
    box: dict[tuple[int, ...], list[int]] = {}
    for y in range(rgba.height):
        for x in range(rgba.width):
            pixel = pixels[x, y]
            if pixel[3] == 0:
                continue
            count[pixel] += 1
            b = box.setdefault(pixel, [x, y, x, y])
            b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)
    return {color: (count[color], tuple(box[color])) for color in count}  # type: ignore[misc]


def color_table(a: Image.Image, b: Image.Image) -> list[str]:
    """色ごとに (画素数, 外接矩形) を並べ、違う色だけを差の大きい順に出す."""
    sa, sb = color_stats(a), color_stats(b)
    rows = []
    for color in set(sa) | set(sb):
        ca, ba = sa.get(color, (0, None))
        cb, bb = sb.get(color, (0, None))
        if (ca, ba) != (cb, bb):
            rows.append((abs(ca - cb), color, ca, ba, cb, bb))
    rows.sort(key=lambda r: -r[0])
    lines = [f"      色 {r[1]}: 前 {r[2]}px {r[3]} → 後 {r[4]}px {r[5]}" for r in rows[:MAX_COLOR_ROWS]]
    if len(rows) > MAX_COLOR_ROWS:
        lines.append(f"      (ほか {len(rows) - MAX_COLOR_ROWS} 色)")
    return lines


def compare_dirs(before: Path, after: Path) -> tuple[bool, list[str]]:
    not_folders = [f"  フォルダではない: {path}" for path in (before, after) if not path.is_dir()]
    if not_folders:
        return False, not_folders
    names_a = {p.relative_to(before) for p in before.rglob("*.png")}
    names_b = {p.relative_to(after) for p in after.rglob("*.png")}
    lines: list[str] = []
    same = 0
    for name in sorted(names_a & names_b):
        a, b = load(before / name), load(after / name)
        if same_pixels(a, b):
            same += 1
            continue
        lines.append(f"  違う: {name}(前 {a.size} {a.mode} / 後 {b.size} {b.mode})")
        if a.size == b.size:
            lines.extend(color_table(a, b))
    for name in sorted(names_a - names_b):
        lines.append(f"  後に無い: {name}")
    for name in sorted(names_b - names_a):
        lines.append(f"  前に無い: {name}")
    if not names_a and not names_b:
        lines.append("  どちらのフォルダにも PNG が無い(パスを確かめる)")
    ok = not lines
    lines.insert(0, f"一致 {same} / 比べた {len(names_a & names_b)}(前 {len(names_a)} 枚・後 {len(names_b)} 枚)")
    return ok, lines


def main() -> None:
    parser = argparse.ArgumentParser(description="2つのフォルダの PNG を画素で比べる")
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    ok, lines = compare_dirs(args.before, args.after)
    print("\n".join(lines))
    print(OK_MARKER if ok else NG_MARKER)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
