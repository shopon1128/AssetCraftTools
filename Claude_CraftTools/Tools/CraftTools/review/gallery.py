"""確認の画面に出すもの(絵・動き・音)の一覧と、その中身.

- 絵: 確認用のフォルダの PNG
- 動き: 確認用のフォルダの motion.json に載ったシート(common/motion_list.py)
- 音: 音の書き出し先と、確認用のフォルダ(候補)の WAV

どれも中身のハッシュ(version)で見分ける。作り直しても名前は同じなので、名前だけだと
「前の絵に描いた赤」が新しい絵に重なり、直っていないように見えてしまう。
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import struct
import wave
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from PIL import Image

from common.motion_list import LIST_NAME, Motion, read_motions
from common.runner import KIT_ROOT

IMAGE = "image"
MOTION = "motion"
SOUND = "sound"


@dataclass(frozen=True)
class Kind:
    """種類ごとの違い。種類を足すときは、ここに1行と、画面の見せ方(page/page.js の VIEWS)を足す."""

    label: str  # notes.py の表示
    media_type: str
    has_picture: bool  # 赤を描く絵があるか(縮小画像と、赤入れに残す元の絵も、あるときだけ)


# 画面に並べる順
KINDS = {
    IMAGE: Kind("画像", "image/png", True),
    MOTION: Kind("動き", "image/png", True),
    SOUND: Kind("音", "audio/wav", False),
}

THUMBNAIL_SIDE = 160  # 一覧に出す縮小画像の長辺(表示の2倍。高精細の画面でぼけないように)
PNG_SIGNATURE_LENGTH = 8
PNG_SIZE_AT = 16  # PNG の幅と高さが書かれている位置
PNG_CHUNK_OVERHEAD = 12  # 長さ 4 + 種類 4 + 検査用の値 4
# 絵に関係しない書き込み。Blender は描いた日時と所要時間をここに入れるので、含めると同じ絵でも作り直すたびに別の版になる
PNG_NOTES = {b"tEXt", b"zTXt", b"iTXt", b"tIME", b"eXIf"}
KEPT_ORIGINALS = 8  # 画面に出した中身を覚えておく数(絵は 1MB、曲は 10MB ほど)
LOOP_FOLDER = "bgm"  # sound/build.py が、ループする曲を入れるフォルダ
INTRO_SUFFIX = "_intro"  # 同じフォルダに入る、ループの前に1回だけ鳴らす部分(手本の名前の付け方)
CANDIDATE_GROUP = "候補"  # 確認用のフォルダに書き出した音(ゲームには入っていない)の組の頭に付ける


@dataclass(frozen=True)
class Sound:
    seconds: float
    rate: int
    loop: bool


@dataclass(frozen=True)
class Item:
    """画面に出す1つ。motion・sound は、その種類のときだけ入る."""

    kind: str
    key: str  # 画面と保存で使う名前(source_of の相対パス)
    group: str
    name: str
    path: Path
    version: str
    updated: float  # 更新時刻(エポック秒)
    motion: Motion | None = None
    sound: Sound | None = None


def source_of(path: Path) -> str:
    """プロジェクトごと別の場所へ動かしても通じるよう、Tools/ のあるフォルダからの相対パスで表す."""
    return Path(os.path.relpath(path, KIT_ROOT)).as_posix()


def image_version(data: bytes) -> str:
    """PNG の絵を見分ける印。日時などの書き込みは除く(赤入れの保存形式にも入る値なので、決め方を変えると前の赤入れと合わなくなる)."""
    digest = hashlib.sha256()
    position = PNG_SIGNATURE_LENGTH
    while position < len(data):
        (length,) = struct.unpack(">I", data[position : position + 4].ljust(4, b"\0"))
        if data[position + 4 : position + 8] not in PNG_NOTES:
            digest.update(data[position : position + PNG_CHUNK_OVERHEAD + length])
        position += PNG_CHUNK_OVERHEAD + length
    return digest.hexdigest()


def motion_version(sheet_version: str, motion: Motion) -> str:
    """動きを見分ける印。シートが同じでも、速さやコマ割りを直したら、見直してもらう新しい版にする."""
    return hashlib.sha256((sheet_version + json.dumps(motion.look, sort_keys=True)).encode()).hexdigest()


def _version_of(item: Item, data: bytes) -> str:
    if item.kind == SOUND:
        return _sound_version(data)
    return motion_version(image_version(data), item.motion) if item.motion else image_version(data)


class Gallery:
    """呼ばれるたびに現物を見る(生成は別のプロセスが進めるため)."""

    def __init__(self, preview: Path, sounds: Path) -> None:
        self.preview = preview
        self.sounds = sounds
        self._lock = Lock()
        self._facts: dict[Path, tuple[tuple[int, int], object]] = {}
        self._thumbnails: dict[str, bytes] = {}
        self._originals: OrderedDict[tuple[str, str], tuple[Item, bytes]] = OrderedDict()

    def items(self) -> tuple[list[Item], list[str]]:
        """出すもの全部と、出せなかったものの理由."""
        problems: list[str] = []
        motions, sheets = self._motions(problems)
        images = [
            Item(IMAGE, source_of(path), _group(path, self.preview), path.stem, path, version, updated)
            for path in sorted(self.preview.rglob("*.png"))
            if path.resolve() not in sheets
            for version, updated in self._look(path, image_version, problems)
        ]
        return images + motions + self._sounds(problems), problems

    def find(self, key: str) -> Item | None:
        """一覧にあるものだけを返す(key をそのままパスにすると、関係のないファイルまで読めてしまう)."""
        return next((item for item in self.items()[0] if item.key == key), None)

    def original(self, key: str, version: str) -> tuple[Item, bytes] | None:
        """その版の中身。作り直されていても、画面に出したばかりの版なら返せる.

        描いている最中に Claude が作り直しても、描いていた絵ごと赤入れを残せるようにするため。
        """
        with self._lock:
            if (key, version) in self._originals:
                self._originals.move_to_end((key, version))
                return self._originals[key, version]
        item = self.find(key)
        if item is None or item.version != version:
            return None
        found = (item, item.path.read_bytes())
        if _version_of(*found) != version:
            return None  # 確かめてから読むまでの間に作り直された。新しい中身を、前の版として覚えない
        with self._lock:
            self._originals[key, version] = found
            while len(self._originals) > KEPT_ORIGINALS:
                self._originals.popitem(last=False)
        return found

    def thumbnail(self, key: str, version: str) -> bytes | None:
        with self._lock:
            if version in self._thumbnails:
                return self._thumbnails[version]
        item = self.find(key)
        if item is None or item.version != version or not KINDS[item.kind].has_picture:
            return None
        with Image.open(item.path) as opened:
            small = (opened.crop(item.motion.box(0, 0)) if item.motion else opened).convert("RGBA")
        small.thumbnail((THUMBNAIL_SIDE, THUMBNAIL_SIDE))
        buffer = io.BytesIO()
        small.save(buffer, "PNG")
        with self._lock:
            self._thumbnails[version] = buffer.getvalue()
        return buffer.getvalue()

    def _motions(self, problems: list[str]) -> tuple[list[Item], set[Path]]:
        """動きと、そのシートのパス(絵の一覧には、コマが並んだだけのシートを出さない)."""
        found: list[Item] = []
        sheets: set[Path] = set()
        for list_path in sorted(self.preview.rglob(LIST_NAME)):
            try:
                motions = read_motions(list_path)
            except (ValueError, KeyError, TypeError) as error:
                problems.append(f"動きの一覧を読めない: {list_path}: {error}")
                continue
            for motion in motions:
                path = (list_path.parent / motion.file).resolve()
                sheets.add(path)
                if not path.is_file():
                    continue  # 書き出したシートを片付けた。一覧は次の書き出しで直る
                for (version, size), updated in self._look(path, _sheet_facts, problems):
                    if size != motion.sheet_size:
                        problems.append(f"{motion.name}: シートの大きさ {size} が、一覧のコマ割り {motion.sheet_size} と合わない(書き出し直すと直る)")
                        continue
                    folder, _, name = motion.name.rpartition("/")
                    group = "/".join(part for part in (_group(list_path, self.preview), folder) if part)
                    found.append(Item(MOTION, source_of(path), group, name, path, motion_version(version, motion), updated, motion=motion))
        return found, sheets

    def _sounds(self, problems: list[str]) -> list[Item]:
        found: list[Item] = []
        for root, prefix in ((self.sounds, ""), (self.preview, CANDIDATE_GROUP)):
            for path in sorted(root.rglob("*.wav")):
                for (version, seconds, rate), updated in self._look(path, _sound_facts, problems):
                    group = "/".join(part for part in (prefix, _group(path, root)) if part)
                    is_loop = path.parent.name == LOOP_FOLDER and not path.stem.endswith(INTRO_SUFFIX)
                    sound = Sound(seconds, rate, is_loop)
                    found.append(Item(SOUND, source_of(path), group, path.stem, path, version, updated, sound=sound))
        return found

    def _look(self, path: Path, read: Callable[[bytes], object], problems: list[str]) -> list[tuple]:
        """ファイルの中身から分かること(read の結果)と更新時刻。変わっていなければ前の結果を使う。出せないものは空."""
        try:
            stat = path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            with self._lock:
                known = self._facts.get(path)
            if known is None or known[0] != stamp:
                known = (stamp, read(path.read_bytes()))
                with self._lock:
                    self._facts[path] = known
        except FileNotFoundError:
            return []  # 数えている間に作り直しで消えた。次の一覧で拾う
        except (wave.Error, EOFError, struct.error) as error:
            problems.append(f"読めないファイル: {path}: {error}")
            return []
        return [(known[1], stat.st_mtime)]


def _group(path: Path, root: Path) -> str:
    folder = path.parent.relative_to(root).as_posix()
    return "" if folder == "." else folder


def _sheet_facts(data: bytes) -> tuple[str, tuple[int, int]]:
    width, height = struct.unpack(">II", data[PNG_SIZE_AT : PNG_SIZE_AT + 8])
    return image_version(data), (width, height)


def _sound_version(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sound_facts(data: bytes) -> tuple[str, float, int]:
    with wave.open(io.BytesIO(data)) as opened:
        rate = opened.getframerate()
        return _sound_version(data), opened.getnframes() / rate, rate
