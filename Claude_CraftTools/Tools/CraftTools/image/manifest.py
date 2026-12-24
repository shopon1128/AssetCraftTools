"""書き出したシートの一覧(json)。ゲーム側はこれを読んでシートを切り分ける.

形は Unity の JsonUtility で読めるものにする: 辞書は使わず配列にし、キーは固定の名前にする
(MyRogueTD の LESSONS: JsonUtility は辞書を読めない)。定義ごとの追加の値(meta)は同じ階層に足す。
一覧のファイル名は入口ごとに決める(export.ExportSettings.manifest_name)。
"""

from __future__ import annotations

import json

from image.sheet import Sheet

NOTE = (
    "build.py が書き出したシートの一覧(手で直さない)。file は出力先からのパス。"
    "1コマは frameWidth×frameHeight で、列がコマ(frames)、行が向きなど(rows。各行の表示用の名前は rowNames。空なら行番号)。"
    "pivot はコマの中でゲームの位置(足元・当たった点など)に合わせる画素で、コマの左上が原点・x は右・y は下が正(px)。"
    "Unity の Sprite の pivot(左下が原点・上が正の割合)にするときは (x / frameWidth, 1 - y / frameHeight)。"
    "fps が 0 なら指定なし。group はキャラなどの組。そのほかの項目は定義ごとの追加の値"
    "(8方向のシートの rowAngles は各行の向きの角度。画面で東が 0 度・時計回り)"
)
# 定義の meta が上書きしてはいけないキー(一覧の骨組み)
RESERVED_KEYS = frozenset({"name", "file", "group", "frameWidth", "frameHeight", "frames", "rows", "rowNames", "pivot", "fps", "loop"})
SCALAR_TYPES = (bool, int, float, str)


def _check_meta_value(sheet: Sheet, key: str, value: object) -> None:
    """JsonUtility で読める値か(数・文字列・真偽値か、それらの同じ型だけのリスト)."""
    if isinstance(value, SCALAR_TYPES):
        return
    if isinstance(value, list) and value and all(isinstance(v, SCALAR_TYPES) for v in value) and len({type(v) for v in value}) == 1:
        return
    raise TypeError(f"{sheet.name}: meta['{key}'] = {value!r} は一覧に書けない(数・文字列・真偽値か、同じ型だけの空でないリストにする)")


def entry(sheet: Sheet) -> dict[str, object]:
    clash = RESERVED_KEYS & set(sheet.meta)
    if clash:
        raise ValueError(f"{sheet.name}: meta に一覧の骨組みと同じキーがある {sorted(clash)}")
    for key, value in sheet.meta.items():
        _check_meta_value(sheet, key, value)
    width, height = sheet.frame_size
    return {
        "name": sheet.name,
        "file": sheet.file_name,
        "group": sheet.group,
        "frameWidth": width,
        "frameHeight": height,
        "frames": sheet.frame_count,
        "rows": sheet.rows,
        "rowNames": list(sheet.row_names),  # 行の名前が無いシートは空の配列(JsonUtility は型が固定なので、キーを省かない)
        "pivot": list(sheet.pivot_or_center),
        "fps": sheet.fps,
        "loop": sheet.loop,
        **sheet.meta,
    }


def manifest_text(sheets: list[Sheet]) -> str:
    """一覧の json。確認だけに使うシート(preview_only)は載せない."""
    entries = [entry(sheet) for sheet in sheets if not sheet.preview_only]
    return json.dumps({"_note": NOTE, "sheets": entries}, ensure_ascii=False, indent=2) + "\n"
