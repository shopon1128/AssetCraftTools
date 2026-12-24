"""赤入れの保存と読み出し(ファイルの形はここだけが知っている).

    <保存先>/open/<名前>_<印>/note.json   まだ対応していない赤入れ
                             /image.png   描いたときの元画像(作り直した後でも、何に描いたかが分かるように。音には無い)
                             /listed.txt  Claude が最後に読んだときの中身の印(読んだ後の描き足しに気づくため)
    <保存先>/done/<日時>_<名前>_<印>/      対応が済んだもの(消さずに移す)

1つの赤入れ = 絵・動き・音の1つの版。作り直した後の赤入れは別のフォルダになるので、前の指摘を上書きしない。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from common.motion_list import Motion, motion_from

FORMAT_VERSION = 1
NOTE_FILE = "note.json"
IMAGE_FILE = "image.png"
LISTED_FILE = "listed.txt"
OPEN_DIR = "open"
DONE_DIR = "done"
MARK_LENGTH = 8  # フォルダ名に付ける印(ハッシュの先頭)の長さ


@dataclass(frozen=True)
class Stroke:
    """赤ペンの1本。座標と太さは元画像(動きなら1コマ)の画素。row・frame は動きのどのコマに描いたか."""

    width: float
    points: list[tuple[float, float]]
    row: int = 0
    frame: int = 0


@dataclass(frozen=True)
class Note:
    source: str  # 何への赤入れか(gallery.Item.key)
    version: str
    strokes: list[Stroke]
    comment: str
    saved_at: str
    kind: str = "image"
    motion: Motion | None = None  # 動きのときの、描いた時点のコマ割り

    @property
    def is_empty(self) -> bool:
        return not self.strokes and not self.comment.strip()


@dataclass(frozen=True)
class OpenNote:
    folder: Path
    note: Note
    revision: str  # 中身の印。保存した時刻は秒までなので、描き足しを見分けるには粗い


def parse_strokes(raw: object) -> list[Stroke]:
    """画面から届いた線を確かめて読む(形が違えば ValueError)."""
    if not isinstance(raw, list):
        raise ValueError("strokes はリストにする")
    strokes: list[Stroke] = []
    for item in raw:
        try:
            width = float(item["width"])
            points = [(float(x), float(y)) for x, y in item["points"]]
            row, frame = int(item.get("row", 0)), int(item.get("frame", 0))
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise ValueError(f"線の形が違う: {error}") from error
        if width <= 0 or not points or min(row, frame) < 0:
            raise ValueError("線には正の太さ・1つ以上の点・0 以上のコマの番号が要る")
        strokes.append(Stroke(width, points, row, frame))
    return strokes


class NoteStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def folder(self, source: str, version: str) -> Path:
        # 名前だけだと、別のフォルダの同じ名前のものとぶつかる。場所と版の両方から印を作る
        mark = hashlib.sha256(f"{source}\n{version}".encode()).hexdigest()[:MARK_LENGTH]
        return self.root / OPEN_DIR / f"{Path(source).stem}_{mark}"

    def load(self, source: str, version: str) -> OpenNote | None:
        folder = self.folder(source, version)
        return _read(folder) if (folder / NOTE_FILE).is_file() else None

    def save(self, note: Note, image: bytes | None) -> str:
        """赤入れを書いて、中身の印を返す。image は描いた元画像(音と、2回目からは None でよい)."""
        folder = self.folder(note.source, note.version)
        folder.mkdir(parents=True, exist_ok=True)
        if image is not None and not (folder / IMAGE_FILE).is_file():
            _write_atomic(folder / IMAGE_FILE, image)
        data = json.dumps({"format_version": FORMAT_VERSION, **asdict(note)}, ensure_ascii=False, indent=1).encode()
        _write_atomic(folder / NOTE_FILE, data)
        return _revision(data)

    def discard(self, source: str, version: str) -> None:
        """描いた人が全部消した赤入れを片付ける(対応済みではないので done には移さない)."""
        folder = self.folder(source, version)
        if folder.is_dir():
            shutil.rmtree(folder)

    def open_notes(self) -> tuple[list[OpenNote], list[str]]:
        """まだ対応していない赤入れ(古い順)と、読めなかったものの理由.

        1件が読めないだけで、ほかの赤入れまで見えなくならないように分けて返す。
        """
        found: list[OpenNote] = []
        problems: list[str] = []
        for path in sorted((self.root / OPEN_DIR).glob(f"*/{NOTE_FILE}")):
            try:
                found.append(_read(path.parent))
            except FileNotFoundError:
                continue  # 数えている間に対応済みへ移った
            except (ValueError, KeyError, TypeError) as error:
                problems.append(f"{path}: {error}")
        return sorted(found, key=lambda item: item.note.saved_at), problems

    def mark_listed(self, item: OpenNote) -> None:
        """この中身まで読んだ、と記録する."""
        _write_atomic(item.folder / LISTED_FILE, item.revision.encode())

    def finish(self, names: list[str]) -> list[Path]:
        """対応が済んだ赤入れを done へ移す。読んだ後に描き足されたものが1つでもあれば、何も移さずに断る.

        直している間も画面は開いていて、人は描き足せる。確かめずに移すと、読んでいない指摘が黙って消える。
        """
        folders = [self.root / OPEN_DIR / name for name in names]
        for name, folder in zip(names, folders):
            if Path(name).name != name or not (folder / NOTE_FILE).is_file():
                raise FileNotFoundError(f"未対応の赤入れに {name} は無い(名前は notes.py list で確かめる)")
            listed = folder / LISTED_FILE
            if not listed.is_file() or listed.read_text() != _revision((folder / NOTE_FILE).read_bytes()):
                raise RuntimeError(f"{name} は、最後に list で読んだ後に描き足されている。もう一度 list で読んでから done にする")
        moved: list[Path] = []
        for name, folder in zip(names, folders):
            target = self.root / DONE_DIR / f"{datetime.now():%Y%m%d-%H%M%S}_{name}"
            target.parent.mkdir(parents=True, exist_ok=True)
            folder.rename(target)
            moved.append(target)
        return moved


def _read(folder: Path) -> OpenNote:
    data = (folder / NOTE_FILE).read_bytes()
    body = json.loads(data)
    if body.get("format_version") != FORMAT_VERSION:
        raise ValueError(f"この版のツールでは読めない形式(format_version {body.get('format_version')})")
    note = Note(
        source=body["source"],
        version=body["version"],
        strokes=parse_strokes(body["strokes"]),
        comment=body["comment"],
        saved_at=body["saved_at"],
        # 動きと音に対応する前の赤入れには、この2つが無い(どれも絵への赤入れ)
        kind=body.get("kind", "image"),
        motion=motion_from(body["motion"]) if body.get("motion") else None,
    )
    return OpenNote(folder, note, _revision(data))


def _revision(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_atomic(path: Path, data: bytes) -> None:
    """別名で書いてから置き換える(画面が保存している最中に notes.py が読んでも、途中のファイルを見せない)."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
