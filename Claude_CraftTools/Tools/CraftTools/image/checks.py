"""書き出した画像を**ファイルから読み直して**検査する.

メモリ上の画像ではなく、Unity が読むファイルを見る(PandoraJack の build_cards の方針)。
検査が止める失敗(すべて過去作で起きたもの):
- コマが空: 描く関数の誤り(座標の取り違え・色が透明)で、何も描かれていない
- 端に触れる: キャンバスより大きく描いて、端で切れている。並べた絵を目で見ても気づけない(GRADIENT の LESSONS ×2)
- 一覧に無い PNG: 名前を変えた古いファイルが残ると、Unity がそれも取り込む(PandoraJack)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from image.sheet import Sheet, split

ALLOWED_MODES = ("RGBA", "RGB")
OPAQUE_ALPHA = 0  # これより不透明度が大きい画素を「描かれている」とみなす


@dataclass
class SheetReport:
    """1枚のシートの検査結果. problems が空なら合格."""

    sheet: Sheet
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # 合否に関わらない情報(許可された端・空のコマ)


def _alpha(frame: Image.Image) -> Image.Image | None:
    """不透明度のチャンネル。RGB(不透明な1枚絵)なら None."""
    return frame.getchannel("A") if frame.mode == "RGBA" else None


def touches_edge(frame: Image.Image, outline: tuple[int, int, int] | None = None) -> bool:
    """外周1ピクセルに、描かれた画素(outline を渡したときは輪郭線以外の色の画素)があるか.

    輪郭線が端にあるだけなら絵は切れていない。塗りが端に届いていると、その外側の輪郭線(と絵の続き)が切れている。
    """
    if frame.mode != "RGBA":
        return True
    width, height = frame.size
    border = [(x, y) for x in range(width) for y in (0, height - 1)] + [(x, y) for y in range(1, height - 1) for x in (0, width - 1)]
    for x, y in border:
        r, g, b, a = frame.getpixel((x, y))
        if a > OPAQUE_ALPHA and (outline is None or (r, g, b) != tuple(outline)):
            return True
    return False


def is_empty(frame: Image.Image) -> bool:
    alpha = _alpha(frame)
    return alpha is not None and alpha.getextrema()[1] <= OPAQUE_ALPHA


def check_sheet(sheet: Sheet, path: Path, check_edges: bool = True, size_multiple: int = 1) -> SheetReport:
    """書き出したシートのファイルを読み直して検査する.

    check_edges が False なら端に触れる絵を止めない(UI の枠・帯は端まで描くのが正しい形)。
    size_multiple が 2 以上なら、ゲームに渡す画像(確認だけのシートを除く)の辺がその倍数かを確かめる。
    """
    report = SheetReport(sheet)
    if not path.is_file():
        report.problems.append(f"{path} が無い")
        return report
    with Image.open(path) as opened:
        image = opened.copy()
    if image.size != sheet.sheet_size:
        report.problems.append(f"大きさが {image.size}(期待は {sheet.sheet_size} = コマ {sheet.frame_size} × {sheet.frame_count}列 × {sheet.rows}行)")
        return report
    if image.mode not in ALLOWED_MODES:
        report.problems.append(f"画像モードが {image.mode}({' / '.join(ALLOWED_MODES)} のどれか)")
        return report
    if size_multiple > 1 and not sheet.preview_only and any(side % size_multiple for side in image.size):
        report.problems.append(f"辺 {image.size} が {size_multiple} の倍数でない(テクスチャ圧縮が前提にする大きさ)。frame_size を直す")
    edge: list[str] = []
    empty: list[str] = []
    for row, frames in enumerate(split(sheet, image)):
        for index, frame in enumerate(frames):
            label = f"{index}" if sheet.rows == 1 else f"{sheet.row_label(row)}の{index}"
            if is_empty(frame):
                empty.append(label)
            elif check_edges and touches_edge(frame, sheet.outline):
                edge.append(label)
    # つながる1枚絵(tile)は端まで描くのが正しい形なので、端の検査をしない
    if edge and not (sheet.allow_edge or sheet.tile):
        report.problems.append(
            f"コマの端に描かれた画素がある(端で切れている): コマ {', '.join(edge)}。"
            "絵を小さくするか frame_size を広げる。意図して端に触れる絵なら allow_edge に理由を書く"
        )
    elif edge and not sheet.tile:
        report.notes.append(f"端に触れるコマ {len(edge)}: 許可({sheet.allow_edge})")
    elif sheet.allow_edge and not check_edges:
        report.notes.append("この入口は端を検査しないので、allow_edge は不要")
    elif sheet.allow_edge:
        # 不要になった許可が残ると、あとで本当に切れたときに止められない
        report.notes.append("allow_edge は不要(端に触れるコマが無い)。消してよい")
    if sheet.allow_empty_frames and not empty:
        report.notes.append("allow_empty_frames は不要(空のコマが無い)。消してよい")
    if empty and not sheet.allow_empty_frames:
        report.problems.append(f"何も描かれていないコマ: {', '.join(empty)}。意図した空のコマなら allow_empty_frames に理由を書く")
    elif empty:
        report.notes.append(f"空のコマ {len(empty)}: 許可({sheet.allow_empty_frames})")
    return report


def stale_files(out_dir: Path, expected: set[Path]) -> list[Path]:
    """出力先にあって、今回の定義からは書き出していない PNG(古い名前の残り)."""
    if not out_dir.is_dir():
        return []
    found = {path.resolve() for path in out_dir.rglob("*.png")}
    return sorted(found - {path.resolve() for path in expected})
