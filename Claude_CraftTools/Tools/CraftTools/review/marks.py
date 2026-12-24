"""赤入れを画像に焼き込む(Claude が Read で見るための絵).

画面の線は page/surface.js が描く。同じ見え方になるよう、色はここの値を画面にも渡す(serve.py)。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image, ImageDraw

from common.motion_list import Motion
from review.store import IMAGE_FILE, Note, Stroke

PEN_COLOR = "#d4141e"
HALO_COLOR = "#ffffff"  # 赤い服や赤いエフェクトの上でも線が見えるよう、白で縁取る
HALO_RATIO = 1.8  # 縁取りの太さ(線の太さに対する倍率)

OVERVIEW_FILE = "marked.png"
CLOSEUP_PATTERN = "closeup_{index}.png"
FRAME_PATTERN = "frame_{row}_{frame}.png"
MAX_OVERVIEW_SIDE = 1600  # 全体の絵の長辺の上限。コマを並べた確認用 PNG は 8000px 近くあり、そのまま見ると細部が潰れる
FRAME_SIDE = 640  # 動きの1コマを焼き込む絵の、長辺の目安(ドット絵は数十画素しか無く、そのままでは線が絵を潰す)
FRAME_BACKGROUND = "#8a8f96"  # 透明な所に敷く色。白い光も黒い輪郭も見えるよう、中間の灰にする
CLOSEUP_MARGIN = 160  # 寄りの絵で、印の周りに残す幅(元画像の画素)。何の部分かが分かるように

Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Picture:
    """焼き込んだ絵と、それが何かの説明."""

    path: Path
    caption: str


def draw_strokes(image: Image.Image, strokes: list[Stroke]) -> Image.Image:
    marked = image.convert("RGBA")
    draw = ImageDraw.Draw(marked)
    for ratio, color in ((HALO_RATIO, HALO_COLOR), (1.0, PEN_COLOR)):
        for stroke in strokes:
            width = max(1, round(stroke.width * ratio))
            if len(stroke.points) > 1:
                draw.line(stroke.points, fill=color, width=width, joint="curve")
            # Pillow の線は端が四角いので、両端に丸を足す(1点だけの印もこれで見える)
            for x, y in (stroke.points[0], stroke.points[-1]):
                draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=color)
    return marked


def stroke_box(stroke: Stroke, size: tuple[int, int]) -> Box:
    xs, ys = [x for x, _ in stroke.points], [y for _, y in stroke.points]
    half = stroke.width / 2
    return (
        max(0, int(min(xs) - half)),
        max(0, int(min(ys) - half)),
        min(size[0], int(max(xs) + half) + 1),
        min(size[1], int(max(ys) + half) + 1),
    )


def _grown(box: Box, margin: int, size: tuple[int, int]) -> Box:
    return (max(0, box[0] - margin), max(0, box[1] - margin), min(size[0], box[2] + margin), min(size[1], box[3] + margin))


def _touching(a: Box, b: Box, margin: int) -> bool:
    return a[0] - margin <= b[2] and b[0] - margin <= a[2] and a[1] - margin <= b[3] and b[1] - margin <= a[3]


def mark_boxes(strokes: list[Stroke], size: tuple[int, int]) -> list[Box]:
    """近い線をまとめた範囲。丸と矢印のように、1つの指摘を何本かで描いても1か所と数える."""
    boxes: list[Box] = []
    for stroke in strokes:
        merged = stroke_box(stroke, size)
        # まとめて広がった範囲が、離れていた別の範囲に届くことがあるので、増えなくなるまで繰り返す
        while near := [box for box in boxes if _touching(box, merged, CLOSEUP_MARGIN // 2)]:
            boxes = [box for box in boxes if box not in near]
            group = [merged, *near]
            merged = (min(b[0] for b in group), min(b[1] for b in group), max(b[2] for b in group), max(b[3] for b in group))
        boxes.append(merged)
    return boxes


def render_note(folder: Path, note: Note) -> list[Picture]:
    """赤を焼き込んだ絵を書き出す(線が無い・元の絵が残っていないときは、何も描かない)."""
    for pattern in (OVERVIEW_FILE, CLOSEUP_PATTERN.format(index="*"), FRAME_PATTERN.format(row="*", frame="*")):
        for stale in folder.glob(pattern):
            stale.unlink()  # 描き直して印が減ったとき、前の絵が残らないように
    if not note.strokes or not (folder / IMAGE_FILE).is_file():
        return []
    with Image.open(folder / IMAGE_FILE) as opened:
        image = opened.convert("RGBA")
    return _render_frames(folder, note, image) if note.motion else _render_still(folder, note, image)


def _render_still(folder: Path, note: Note, image: Image.Image) -> list[Picture]:
    """全体の絵と、縮めた画像なら印ごとの寄り(元の細かさのまま)."""
    marked = draw_strokes(image, note.strokes)
    overview = marked.copy()
    overview.thumbnail((MAX_OVERVIEW_SIDE, MAX_OVERVIEW_SIDE))
    overview.save(folder / OVERVIEW_FILE)
    pictures = [Picture(folder / OVERVIEW_FILE, "赤入れ")]
    if max(marked.size) > MAX_OVERVIEW_SIDE:
        for index, box in enumerate(mark_boxes(note.strokes, marked.size), start=1):
            path = folder / CLOSEUP_PATTERN.format(index=index)
            marked.crop(_grown(box, CLOSEUP_MARGIN, marked.size)).save(path)
            pictures.append(Picture(path, f"寄り(元の画像の x {box[0]}〜{box[2]}, y {box[1]}〜{box[3]})"))
    return pictures


def _render_frames(folder: Path, note: Note, sheet: Image.Image) -> list[Picture]:
    """赤の入ったコマを、1コマずつ拡大して描く."""
    motion = note.motion
    scale = max(1, FRAME_SIDE // max(motion.frame_width, motion.frame_height))
    pictures: list[Picture] = []
    for row, frame in sorted({(stroke.row, stroke.frame) for stroke in note.strokes}):
        cell = sheet.crop(motion.box(row, frame))
        base = Image.new("RGBA", cell.size, FRAME_BACKGROUND)
        base.alpha_composite(cell)
        resample = Image.Resampling.NEAREST if motion.pixel_art else Image.Resampling.LANCZOS
        big = base.resize((cell.width * scale, cell.height * scale), resample)
        strokes = [
            replace(stroke, width=stroke.width * scale, points=[(x * scale, y * scale) for x, y in stroke.points])
            for stroke in note.strokes
            if (stroke.row, stroke.frame) == (row, frame)
        ]
        path = folder / FRAME_PATTERN.format(row=row, frame=frame)
        draw_strokes(big, strokes).save(path)
        pictures.append(Picture(path, f"{_cell_label(motion, row, frame)} ×{scale}"))
    return pictures


def _cell_label(motion: Motion, row: int, frame: int) -> str:
    # 画面の表示は1から、定義(draw の引数・クリップのフレーム)は 0 から数える。取り違えると隣のコマを直してしまう
    label = f"{motion.row_label(row)} " if motion.row_label(row) else ""
    return f"{label}{frame + 1}コマ目(全{motion.frames}コマ。定義の番号では 行 {row}・フレーム {frame * motion.frame_step})"


def stroke_places(note: Note) -> list[str]:
    """線のある範囲を言葉で表す(元の絵が残っていなくて、焼き込めないとき)."""
    places: list[str] = []
    for stroke in note.strokes:
        xs, ys = [x for x, _ in stroke.points], [y for _, y in stroke.points]
        cell = f"{_cell_label(note.motion, stroke.row, stroke.frame)} の " if note.motion else ""
        places.append(f"{cell}x {min(xs):.0f}〜{max(xs):.0f}, y {min(ys):.0f}〜{max(ys):.0f}")
    return places
