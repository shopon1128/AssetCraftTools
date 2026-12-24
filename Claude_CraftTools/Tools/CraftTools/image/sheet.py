"""書き出す画像1枚(シート)の定義と組み立て.

1枚のシートは「行 = 向き、列 = コマ」に同じ大きさのコマを並べたもの。
向きの無いもの(横向きのキャラ・エフェクト)は1行、1枚絵(背景)は1行1コマ。
ゲーム側はシートの一覧(manifest.py の sprites.json)を読んで切り分ける。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from PIL import Image

# 1コマの画像の型
Frame = Image.Image

# 一覧(json)に書ける値。Unity の JsonUtility で読めるよう、入れ子の辞書は使わない(manifest.py が書き出し時に確かめる)
MetaValue = int | float | str | bool | list[int] | list[float] | list[str]

TRANSPARENT = (0, 0, 0, 0)
# シートの名前はファイルのパスになり、Unity 側でも名前で引くので、空白や記号を使わない(大文字は使ってよい)
NAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+(/[A-Za-z0-9_]+)*$")


@dataclass(frozen=True)
class Sheet:
    """書き出すシート1枚.

    draw(行, コマ) が1コマの画像(frame_size の大きさ)を返す。描画は書き出しのときに呼ばれる。
    """

    name: str  # 出力先からの相対パス(拡張子なし)。使える文字は NAME_PATTERN。例: "enemies/Goblin_walk"
    frame_size: tuple[int, int]
    frame_count: int
    draw: Callable[[int, int], Frame]
    rows: int = 1
    fps: int = 0  # 0 = 指定なし(1枚絵など)
    loop: bool = False
    group: str = ""  # 一覧での組(キャラの key など)。--only でも指定できる
    meta: dict[str, MetaValue] = field(default_factory=dict)  # 一覧に足す値(当たるコマ・表示の大きさなど)
    # 検査を緩めるときは、緩める理由を文字列で書く(空なら緩めない)。理由は書き出しの出力に出る。
    # 検査は過去の失敗を書き出し前に止めるためにあるので、理由を言えない緩め方はしない
    allow_edge: str = ""  # 描いた画素がコマの端に触れてよい理由(壁に手を付く絵・上から降りてくる登場など)
    allow_empty_frames: str = ""  # 何も描かれていないコマがあってよい理由(消えきる最後のコマなど)
    tile: bool = False  # 上下左右に並べてつながる1枚絵(確認用 PNG を 2×2 に並べる)
    # 輪郭線の色。コマの端にあるのがこの色だけなら「端で切れていない」とみなす
    # (小さなコマでは、外周の輪郭線をコマの最後の1行・1列に置く作りがある: MyPlatformer)
    outline: tuple[int, int, int] | None = None
    # 行の名前(8方向なら "E"・"SE" …)。空なら行番号。一覧の rowNames・確認用画像のラベル・検査のメッセージに使う
    row_names: tuple[str, ...] = ()
    # 確認だけに使うシート(キャラにエフェクトを重ねた絵など)。出力先ではなく確認用の出力先に書き、一覧に載せない
    preview_only: bool = False
    # コマの中で、ゲームの位置(キャラの足元・当たった点など)に合わせる画素(コマの左上が原点、x は右、y は下が正)。
    # 無ければコマの中央(Unity のスプライトの既定の pivot と同じ)。一覧の pivot に必ず書く
    pivot: tuple[int, int] | None = None

    def row_label(self, row: int) -> str:
        return self.row_names[row] if self.row_names else str(row)

    @property
    def pivot_or_center(self) -> tuple[int, int]:
        width, height = self.frame_size
        return self.pivot if self.pivot is not None else (width // 2, height // 2)

    @property
    def file_name(self) -> str:
        return f"{self.name}.png"

    @property
    def sheet_size(self) -> tuple[int, int]:
        width, height = self.frame_size
        return (width * self.frame_count, height * self.rows)


def render_frames(sheet: Sheet) -> list[list[Image.Image]]:
    """全コマを描く(行ごとのコマの並び)。大きさとモードの食い違いはここで止める."""
    rows: list[list[Image.Image]] = []
    for row in range(sheet.rows):
        frames = []
        for index in range(sheet.frame_count):
            frame = sheet.draw(row, index)
            if frame.size != sheet.frame_size:
                raise ValueError(f"{sheet.name}: {row}行{index}コマ目の大きさが {frame.size}(frame_size は {sheet.frame_size})")
            frames.append(frame)
        rows.append(frames)
    modes = {frame.mode for frames in rows for frame in frames}
    if len(modes) != 1:
        raise ValueError(f"{sheet.name}: コマの画像モードがそろっていない {sorted(modes)}")
    return rows


def assemble(sheet: Sheet, frames: list[list[Image.Image]]) -> Image.Image:
    """コマを並べて1枚にする。1行1コマなら、その画像をそのまま使う(背景の RGB をそのまま保つ)."""
    if sheet.rows == 1 and sheet.frame_count == 1:
        return frames[0][0]
    mode = frames[0][0].mode
    image = Image.new(mode, sheet.sheet_size, TRANSPARENT if mode == "RGBA" else 0)
    width, height = sheet.frame_size
    for row, row_frames in enumerate(frames):
        for index, frame in enumerate(row_frames):
            # alpha_composite ではなく paste: コマの画素をそのまま写す(半透明の画素も変えない)
            image.paste(frame, (index * width, row * height))
    return image


def split(sheet: Sheet, image: Image.Image) -> list[list[Image.Image]]:
    """書き出したシートを、コマに切り分け直す(読み直した画像を検査するため)."""
    width, height = sheet.frame_size
    return [
        [image.crop((index * width, row * height, (index + 1) * width, (row + 1) * height)) for index in range(sheet.frame_count)]
        for row in range(sheet.rows)
    ]
