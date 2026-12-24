"""定義のシートを書き出し、読み直して検査し、一覧と確認用画像を作る流れ(ドット絵の sprite/ と UI の ui/ で共有する).

入口(sprite/build.py など)は、定義の読み込みと引数の解析だけを持ち、ここを呼ぶ。流れの方針はここにだけ置く:
- 書いたファイルを読み直して検査する(checks.py)
- 一覧(json)は全部を書き出したときだけ作る(一部だけの一覧で古い一覧を上書きすると、絵が一覧から抜けるため)
- 出力先に残った、定義に無い PNG は消さずに知らせる(Unity 側で参照されている可能性があるため。消すかは人が決める)
- 確認用 PNG は組の全シートを書き出したときだけ作る(古い組の絵と混ざらないように)
- 確認だけに使うシート(Sheet.preview_only)は確認用の出力先の preview_only/ に書き、一覧と「定義に無い PNG」の検出から外す
- 動くシートは、確認の画面(review/)が再生するための一覧(motion.json)に載せる。--only のときは書き出した分だけを差し替える
- 定義に固有の検証(VERIFY)は、全部を書き出したときだけ、書き出したファイルを読み直して行う
確認用画像の描き方と検査の方針(端の検査・辺の倍数)は、入口が ExportSettings で選ぶ(ドット絵と滑らかな絵で違うため)。
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from common.motion_list import Motion, write_motions
from common.runner import PROJECT_ROOT, write_and_confirm
from image import preview
from image.checks import SheetReport, check_sheet, stale_files
from image.lineup import LINEUP_HTML, LINEUP_PNG_DIR, Lineup, lineup_html, lineup_png
from image.manifest import entry as manifest_entry
from image.manifest import manifest_text
from image.sheet import NAME_PATTERN, Frame, Sheet, assemble, render_frames

HTML_NAME = "index.html"
GIF_DIR = "gif"
PREVIEW_ONLY_DIR = "preview_only"  # 確認だけに使うシートの置き場所(確認用の出力先の中)

# 定義に固有の検証。出力先を受け取り、書き出したファイルを読み直して確かめ、報告の行を返す。不合格は ValueError で知らせる
Verify = Callable[[Path], list[str]]


@dataclass(frozen=True)
class ExportSettings:
    """入口ごとに違う値."""

    manifest_name: str  # 一覧のファイル名(出力先の直下)
    page_title: str  # 確認ページの題名
    preview_scale: float  # 確認用 PNG の倍率
    tile_preview_scale: float  # つながる1枚絵の確認用 PNG の倍率(大きいので等倍など)
    preview_style: preview.PreviewStyle = preview.PIXEL_ART
    # 端に触れる絵を止める。UI のパネル・帯・9スライスの枠は端まで描くのが正しい形なので、UI では止めない
    check_edges: bool = True
    # 書き出す画像の辺をこの数の倍数に限る(1 なら確かめない)。テクスチャ圧縮(ASTC・BC)は 4 の倍数の辺を前提にする(PandoraJack)
    size_multiple: int = 1


def validate(sheets: object) -> list[Sheet]:
    """定義の打ち間違いを、描く前に止める."""
    if not isinstance(sheets, list) or not all(isinstance(s, Sheet) for s in sheets):
        raise TypeError("定義ファイルの SHEETS は Sheet のリストにする")
    seen: set[str] = set()
    for sheet in sheets:
        if not NAME_PATTERN.match(sheet.name):
            raise ValueError(f"シートの名前 '{sheet.name}' に使えない文字がある(英数字・_ と、フォルダの区切りの / だけ)")
        if sheet.name in seen:
            raise ValueError(f"シートの名前 '{sheet.name}' が重複している")
        seen.add(sheet.name)
        if sheet.frame_count < 1 or sheet.rows < 1 or min(sheet.frame_size) < 1:
            raise ValueError(f"{sheet.name}: コマ数・行数・コマの大きさは 1 以上にする")
        if sheet.row_names and len(sheet.row_names) != sheet.rows:
            raise ValueError(f"{sheet.name}: row_names の数({len(sheet.row_names)})が行数({sheet.rows})と違う")
        # 一覧に書けない値(入れ子の辞書・骨組みと同じキー)は、何分も描いてからではなく描く前に止める(--only でも)
        manifest_entry(sheet)
    return sheets


def sheet_path(sheet: Sheet, out_dir: Path, preview_dir: Path) -> Path:
    """書き出す先。確認だけに使うシートは確認用の出力先の決まったフォルダに書く(Unity に取り込ませない。
    確認用 PNG の名前とぶつけない)."""
    return (preview_dir / PREVIEW_ONLY_DIR if sheet.preview_only else out_dir) / sheet.file_name


def select(sheets: list[Sheet], only: list[str] | None) -> list[Sheet]:
    """--only の名前(シートの名前か組)で選ぶ。無い名前は止める."""
    if not only:
        return sheets
    known = {s.name for s in sheets} | {s.group for s in sheets if s.group}
    unknown = [name for name in only if name not in known]
    if unknown:
        raise ValueError(f"--only の名前が定義に無い: {unknown}(--list で一覧を見る)")
    return [s for s in sheets if s.name in only or s.group in only]


def list_lines(sheets: list[Sheet]) -> list[str]:
    lines = []
    for sheet in sheets:
        width, height = sheet.frame_size
        lines.append(f"  {sheet.name}  [{sheet.group or '-'}]  {width}x{height} × {sheet.frame_count}コマ × {sheet.rows}行")
    return lines


def shown(path: Path) -> str:
    """表示用のパス(プロジェクトの中ならプロジェクトからの相対パス)."""
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def preview_key(sheet: Sheet) -> str:
    """確認用 PNG のファイル名。組が無ければ名前の先頭のフォルダ."""
    return (sheet.group or sheet.name.split("/")[0]).replace("/", "_")


Built = tuple[Sheet, list[list[Frame]]]

MAX_PREVIEW_FRAMES = 12  # 確認用 PNG の1段に並べるコマの数の上限。長い動作は等間隔に選ぶ
SPLIT_SUFFIX = "_sheets"  # シートごとに分けた確認用 PNG のフォルダ(確認だけのシートのフォルダとぶつけない)


def sampled(count: int) -> list[int]:
    """確認用に並べるコマの番号(多ければ、最初と最後を含めて等間隔に選ぶ)."""
    if count <= MAX_PREVIEW_FRAMES:
        return list(range(count))
    return [round(i * (count - 1) / (MAX_PREVIEW_FRAMES - 1)) for i in range(MAX_PREVIEW_FRAMES)]


def preview_rows(sheet: Sheet, frames: list[list[Frame]]) -> list[preview.PreviewRow]:
    """確認用 PNG の段(シートの1行 = 1段)."""
    picks = sampled(sheet.frame_count)
    # ラベルは内蔵の欧文フォントで描くので、英数字だけにする(日本語は □ になる)
    note = "" if len(picks) == sheet.frame_count else f" ({len(picks)} of {sheet.frame_count} frames)"
    rows = []
    for row, row_frames in enumerate(frames):
        label = (sheet.name if sheet.rows == 1 else f"{sheet.name} [{sheet.row_label(row)}]") + note
        shown_frames = [row_frames[i] for i in picks]
        if sheet.tile:
            shown_frames = [preview.tile_preview(f) for f in shown_frames]
        rows.append(preview.PreviewRow(label, shown_frames))
    return rows


def write_previews(built: list[Built], all_sheets: list[Sheet], out_dir: Path, preview_dir: Path, settings: ExportSettings, full: bool, gif: bool) -> list[str]:
    lines: list[str] = []
    preview_dir.mkdir(parents=True, exist_ok=True)
    groups: dict[str, list[Built]] = defaultdict(list)
    for item in built:
        groups[preview_key(item[0])].append(item)
    group_sizes: dict[str, int] = defaultdict(int)
    for sheet in all_sheets:
        group_sizes[preview_key(sheet)] += 1
    for key, items in groups.items():
        if len(items) != group_sizes[key]:
            lines.append(f"  確認用 {key}.png は作らない(組の一部だけを書き出したため)")
            continue
        tiled = any(sheet.tile for sheet, _ in items)
        wanted = settings.tile_preview_scale if tiled else settings.preview_scale
        style = settings.preview_style
        rows = [row for item in items for row in preview_rows(*item)]
        scale, fits = preview.group_scale(rows, wanted, style)
        if fits or len(items) == 1:
            path = preview_dir / f"{key}.png"
            write_and_confirm(path, lambda p=path, r=rows, s=scale: preview.contact_sheet(r, s, style).save(p))
            lines.append(f"  確認用: {shown(path)}(×{scale:g})")
            continue
        # 組をまとめると小さくなりすぎる(8方向で長い動作が並ぶ組など)ので、シートごとに分ける
        folder = preview_dir / f"{key}{SPLIT_SUFFIX}"
        folder.mkdir(parents=True, exist_ok=True)
        for sheet, frames in items:
            sheet_rows = preview_rows(sheet, frames)
            sheet_scale, _fits = preview.group_scale(sheet_rows, wanted, style)
            path = folder / f"{sheet.name.rsplit('/', 1)[-1]}.png"
            write_and_confirm(path, lambda p=path, r=sheet_rows, s=sheet_scale: preview.contact_sheet(r, s, style).save(p))
        lines.append(f"  確認用: {shown(folder)}/(シートごと {len(items)} 枚)")
    if gif:
        for sheet, frames in built:
            path = preview_dir / GIF_DIR / f"{sheet.name}.gif"
            path.parent.mkdir(parents=True, exist_ok=True)
            write_and_confirm(
                path, lambda p=path, f=frames, s=sheet: preview.save_gif(f, s.fps, settings.preview_scale, p, settings.preview_style)
            )
        lines.append(f"  確認用 GIF: {shown(preview_dir / GIF_DIR)}({len(built)} 枚。行(向き)は横に並べる)")
    if full:
        html_path = preview_dir / HTML_NAME
        entries = [(sheet, sheet_path(sheet, out_dir, preview_dir)) for sheet, _ in built]
        html = preview.preview_html(entries, html_path, settings.preview_scale, settings.page_title, settings.preview_style)
        write_and_confirm(html_path, lambda: html_path.write_text(html, encoding="utf-8"))
        lines.append(f"  確認用ページ: {shown(html_path)}")
    return lines


def motion_of(sheet: Sheet, out_dir: Path, preview_dir: Path, style: preview.PreviewStyle) -> Motion:
    """動くシートを、確認の画面(review/)で再生するときのコマ割り."""
    return Motion(
        name=sheet.name,
        file=Path(os.path.relpath(sheet_path(sheet, out_dir, preview_dir), preview_dir)).as_posix(),
        frame_width=sheet.frame_size[0],
        frame_height=sheet.frame_size[1],
        frames=sheet.frame_count,
        rows=sheet.rows,
        columns=sheet.frame_count,
        fps=sheet.fps or preview.DEFAULT_FPS,
        loop=sheet.loop,
        row_names=tuple(sheet.row_names),
        pixel_art=style is preview.PIXEL_ART,
    )


def write_lineup(lineup: Lineup, built: list[Built], out_dir: Path, preview_dir: Path) -> list[str]:
    """候補の見比べのページと、節ごとの見比べ用 PNG を書く(全部を書き出したときだけ呼ぶ)."""
    sheets = {sheet.name: sheet for sheet, _ in built}
    frames = {sheet.name: rows for sheet, rows in built}
    paths = {name: sheet_path(sheet, out_dir, preview_dir) for name, sheet in sheets.items()}
    html_path = preview_dir / LINEUP_HTML
    text = lineup_html(lineup, sheets, paths, html_path)
    write_and_confirm(html_path, lambda: html_path.write_text(text, encoding="utf-8"))
    folder = preview_dir / LINEUP_PNG_DIR
    folder.mkdir(parents=True, exist_ok=True)
    for index, section in enumerate(lineup.sections):
        path = folder / f"{index:02d}.png"
        write_and_confirm(path, lambda p=path, s=section: lineup_png(s, frames).save(p))
    return [f"  見比べのページ: {shown(html_path)}", f"  見比べ用 PNG: {shown(folder)}/(節ごと {len(lineup.sections)} 枚)"]


def export(
    sheets: list[Sheet],
    only: list[str] | None,
    out_dir: Path,
    preview_dir: Path,
    settings: ExportSettings,
    gif: bool = False,
    verify: Verify | None = None,
    lineup: Lineup | None = None,
) -> tuple[bool, str]:
    """書き出しから確認用画像までを行い、(検査に合格したか, 要約の1行) を返す.

    lineup(定義の LINEUP)があれば、全部を書き出したときだけ候補の見比べのページも作る。
    """
    targets = select(sheets, only)
    full = not only
    reports: list[SheetReport] = []
    built: list[Built] = []
    moving = {sheet.name for sheet in sheets if sheet.frame_count > 1}
    for sheet in targets:
        try:
            frames = render_frames(sheet)
        except Exception as error:  # noqa: BLE001  どのシートの描画で落ちたかを、エラー文の先頭に付けて出し直す
            raise RuntimeError(f"[{sheet.name}] {type(error).__name__}: {error}") from error
        image = assemble(sheet, frames)
        path = sheet_path(sheet, out_dir, preview_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_and_confirm(path, lambda p=path, i=image: i.save(p))
        if sheet.name in moving:
            write_motions(preview_dir, [motion_of(sheet, out_dir, preview_dir, settings.preview_style)], moving)
        report = check_sheet(sheet, path, settings.check_edges, settings.size_multiple)
        reports.append(report)
        built.append((sheet, frames))
        width, height = sheet.sheet_size
        notes = f"  ({' / '.join(report.notes)})" if report.notes else ""
        print(f"書き出し: {shown(path)}({width}x{height}、{sheet.frame_count}コマ × {sheet.rows}行){notes}")
        for problem in report.problems:
            print(f"  NG: {problem}")

    if full:
        # シートが 0 枚(ひな形のまま)でも一覧は書くので、出力先はここでも作る
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest = out_dir / settings.manifest_name
        text = manifest_text(sheets)
        write_and_confirm(manifest, lambda: manifest.write_text(text, encoding="utf-8"))
        print(f"書き出し: {shown(manifest)}")
        for path in stale_files(out_dir, {out_dir / s.file_name for s in sheets if not s.preview_only}):
            print(f"  注意: 定義に無い PNG が出力先に残っている(Unity が取り込む): {shown(path)}")
    verify_error = run_verify(verify, out_dir, full)
    for line in write_previews(built, sheets, out_dir, preview_dir, settings, full, gif):
        print(line)
    # 定義から消えた動きを、最後に一覧から除く(動くシートを1枚も書き出さなかったときのため)
    if motion_list := write_motions(preview_dir, [], moving):
        print(f"  確認の画面で再生する動き: {shown(motion_list)}({len(moving & {sheet.name for sheet in targets})} 個を書き出し)")
    if lineup is not None:
        if full:
            for line in write_lineup(lineup, built, out_dir, preview_dir):
                print(line)
        else:
            print(f"  見比べのページ({LINEUP_HTML})は全部を書き出したときだけ作る(--only のため作らない)")

    failed = [r for r in reports if r.problems]
    summary = f"{len(reports)} 枚(検査の不合格 {len(failed)})" + (" / 一覧は --only のため書かない" if not full else "")
    if verify_error:
        summary += " / 定義の検証が不合格"
    return not failed and not verify_error, summary


def run_verify(verify: Verify | None, out_dir: Path, full: bool) -> str:
    """定義に固有の検証を行い、不合格ならその理由を返す(確認用画像は不合格でも作る。どこが悪いかを見るため)."""
    if verify is None:
        return ""
    if not full:
        # 一部だけを書き出したときは、ほかのファイルが古いままかもしれないので、検証の結果を信じられない
        print("  定義の検証(VERIFY)は全部を書き出したときだけ行う(--only のため行わない)")
        return ""
    try:
        lines = verify(out_dir)
    except Exception as error:  # noqa: BLE001  検証の誤り(ファイルが無い・計算の例外)も不合格として扱い、確認用画像は作る
        message = str(error) if isinstance(error, ValueError) else f"{type(error).__name__}: {error}"
        print(f"  NG: 定義の検証: {message}")
        return message
    for line in lines:
        print(f"検証: {line}")
    return ""
