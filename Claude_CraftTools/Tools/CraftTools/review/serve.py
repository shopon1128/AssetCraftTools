"""作った素材(絵・動き・音)を確かめ、赤ペンとコメントを入れる画面を開く(人が使う入口).

使い方(どこで実行してもよい):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/review/serve.py            # URL を出して待つ
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/review/serve.py --open     # ブラウザも開く
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/review/serve.py --preview <画像のフォルダ> --sounds <音のフォルダ>

始まると [REVIEW-URL] の行に URL を出し、Ctrl+C まで動き続ける。描いたものは手を離すたびに
Tools/CraftData/review/ に保存される(送信の操作は無い)。Claude は review/notes.py で読む。
同じフォルダの画面がすでに動いていれば、その URL を出してすぐ終わる。
この Mac の中からしか開けない(127.0.0.1)。依存: Pillow(Tools/CraftTools/setup.sh で .venv に入る)
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。以降の import より先に設定する必要がある
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import errno  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import shlex  # noqa: E402
import traceback  # noqa: E402
import webbrowser  # noqa: E402
import zlib  # noqa: E402
from collections import defaultdict  # noqa: E402
from collections.abc import Callable  # noqa: E402
from dataclasses import asdict, replace  # noqa: E402
from datetime import datetime  # noqa: E402
from http import HTTPStatus  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from pathlib import Path  # noqa: E402
from threading import Lock  # noqa: E402
from urllib.error import URLError  # noqa: E402
from urllib.parse import parse_qs, urlsplit  # noqa: E402
from urllib.request import urlopen  # noqa: E402

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

from common.motion_list import motion_from  # noqa: E402
from common.runner import CRAFT_DATA, PROJECT_ROOT, SOUND_OUT  # noqa: E402
from review.gallery import KINDS, Gallery, Item  # noqa: E402
from review.marks import FRAME_BACKGROUND, HALO_COLOR, HALO_RATIO, PEN_COLOR  # noqa: E402
from review.store import Note, NoteStore, OpenNote, parse_strokes  # noqa: E402

URL_MARKER = "[REVIEW-URL]"
NG_MARKER = "[REVIEW-NG]"
HOST = "127.0.0.1"
# 番号はフォルダの場所から決める。止めて開き直しても同じ URL になり、開いたままのページが続きを保存できる
PORT_BASE = 8700
PORT_COUNT = 200
PORT_TRIES = 20
IDENTITY_TIMEOUT = 1.0
MAX_BODY_BYTES = 8 * 1024 * 1024

REVIEW_DIR = Path(__file__).resolve().parent
PAGE_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
# 始めたときに読み切る。動いている間にツールが直されても、古いプログラムが新しいページを配って食い違うことがないように
PAGE_FILES = {f"/{path.name}": (path.read_bytes(), PAGE_TYPES[path.suffix]) for path in (REVIEW_DIR / "page").iterdir() if path.suffix in PAGE_TYPES}
PAGE_FILES["/"] = PAGE_FILES["/index.html"]
THUMBNAIL_TYPE = "image/png"
JSON_TYPE = "application/json"
NO_STORE = "no-store"
# 絵や音の URL には版が入っているので、同じ URL の中身は変わらない
KEEP = "private, max-age=86400, immutable"


def code_stamp() -> str:
    """この画面のプログラムの中身の印(直す前のまま動いているものを見分けるため)."""
    sources = sorted(path for path in REVIEW_DIR.rglob("*") if path.suffix in {".py", *PAGE_TYPES})
    digest = hashlib.sha256()
    for path in [*sources, REVIEW_DIR.parent / "common" / "motion_list.py"]:
        digest.update(path.read_bytes())
    return digest.hexdigest()


CODE_STAMP = code_stamp()


class ReviewApp:
    """画面からの問い合わせに答える中身(HTTP の細かい扱いは Handler)."""

    def __init__(self, preview: Path, sounds: Path, review: Path) -> None:
        self.gallery = Gallery(preview, sounds)
        self.store = NoteStore(review)
        self._save_lock = Lock()

    def identity(self) -> dict[str, str]:
        folders = {"preview": self.gallery.preview, "sounds": self.gallery.sounds, "review": self.store.root}
        return {"tool": "craft-review", "code": CODE_STAMP, **{name: str(path) for name, path in folders.items()}}

    def list_items(self) -> dict[str, object]:
        notes, unreadable = self.store.open_notes()
        items, unusable = self.gallery.items()
        revisions: dict[str, dict[str, str]] = defaultdict(dict)  # 何への赤入れか → {版: 赤入れの中身の印}
        for opened in notes:
            revisions[opened.note.source][opened.note.version] = opened.revision
        return {
            "project": PROJECT_ROOT.name,
            "folder": str(self.gallery.preview),
            "soundFolder": str(self.gallery.sounds),
            "pen": {"color": PEN_COLOR, "halo": HALO_COLOR, "haloRatio": HALO_RATIO, "frameBackground": FRAME_BACKGROUND},
            "kinds": [self._kind(kind, [item for item in items if item.kind == kind], revisions) for kind in KINDS],
            "problems": [f"読めない赤入れ: {text}" for text in unreadable] + unusable,
        }

    def _kind(self, kind: str, items: list[Item], revisions: dict[str, dict[str, str]]) -> dict[str, object]:
        groups: dict[str, list[Item]] = defaultdict(list)
        for item in items:
            groups[item.group].append(item)
        # 作ったばかりのものを見に来るので、新しい組を上に出す
        ordered = sorted(groups.items(), key=lambda pair: -max(item.updated for item in pair[1]))
        return {
            "kind": kind,
            "updated": max((item.updated for item in items), default=0),
            "groups": [{"name": name, "items": [self._entry(item, revisions[item.key]) for item in members]} for name, members in ordered],
        }

    @staticmethod
    def _entry(item: Item, revisions: dict[str, str]) -> dict[str, object]:
        return {
            "key": item.key,
            "kind": item.kind,
            "group": item.group,
            "name": item.name,
            "version": item.version,
            "motion": asdict(item.motion) if item.motion else None,
            "sound": asdict(item.sound) if item.sound else None,
            "revision": revisions.get(item.version, ""),
            "olderNotes": sum(1 for version in revisions if version != item.version),
        }

    def load_note(self, key: str, version: str) -> dict[str, object]:
        # 開いたものの中身を控える。一度見た絵はブラウザが覚えていて /media を呼ばないので、開くたびに必ず来るここで行う
        self.gallery.original(key, version)
        opened: OpenNote | None = self.store.load(key, version)
        if opened is None:
            return {"strokes": [], "comment": "", "savedAt": "", "revision": ""}
        return {
            "strokes": [asdict(stroke) for stroke in opened.note.strokes],
            "comment": opened.note.comment,
            "savedAt": opened.note.saved_at,
            "revision": opened.revision,
        }

    def save_note(self, body: dict[str, object]) -> dict[str, str]:
        key, version, comment, kind = (body.get(name) for name in ("key", "version", "comment", "kind"))
        if not all(isinstance(value, str) for value in (key, version, comment, kind)) or kind not in KINDS:
            raise ValueError("key・version・comment は文字列、kind は一覧にある種類にする")
        strokes = parse_strokes(body.get("strokes"))
        saved_at = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
        with self._save_lock:
            opened = self.store.load(key, version)
            image: bytes | None = None
            if opened is not None:
                # 作り直された後の描き足し。何に描いたかは、最初に保存したときの内容を使う
                note = replace(opened.note, strokes=strokes, comment=comment, saved_at=saved_at)
            else:
                motion = motion_from(body["motion"]) if body.get("motion") else None
                note = Note(key, version, strokes, comment, saved_at, kind, motion)
                # 作り直されていて控えも無い(この画面を開き直す間に作り直された、など)ことがある。
                # 書いてもらったものは捨てず、元の絵だけ無しで残す(notes.py は線の位置を言葉で出す)
                original = self.gallery.original(key, version)
                image = original[1] if original and KINDS[kind].has_picture else None
            if note.is_empty:
                self.store.discard(key, version)
                return {"savedAt": "", "revision": ""}
            return {"savedAt": saved_at, "revision": self.store.save(note, image)}


class Handler(BaseHTTPRequestHandler):
    server: ReviewServer

    def do_GET(self) -> None:  # noqa: N802  標準ライブラリが決めた名前
        self._answer(self._get)

    def do_PUT(self) -> None:  # noqa: N802
        self._answer(self._put)

    def _answer(self, handle: Callable[[], None]) -> None:
        """どの失敗も理由を付けて返す(黙って切ると、画面は「プログラムが止まった」と取り違える)."""
        try:
            if self._from_this_page():
                handle()
        except (BrokenPipeError, ConnectionResetError):
            pass  # 読み込みの途中で別の画像へ移った、など。返す相手がもういない
        except Exception as error:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"error": f"{type(error).__name__}: {error}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _get(self) -> None:
        app = self.server.app
        url = urlsplit(self.path)
        query = {name: values[0] for name, values in parse_qs(url.query).items()}
        key, version = query.get("key", ""), query.get("v", "")
        if url.path in PAGE_FILES:
            self._send(HTTPStatus.OK, *PAGE_FILES[url.path])
        elif url.path == "/api/identity":
            self._send_json(app.identity())
        elif url.path == "/api/items":
            self._send_json(app.list_items())
        elif url.path == "/api/note":
            self._send_json(app.load_note(key, version))
        elif url.path == "/media":
            original = app.gallery.original(key, version)
            self._send_media(original and original[1], KINDS[original[0].kind].media_type if original else "")
        elif url.path == "/thumbnail":
            self._send_media(app.gallery.thumbnail(key, version), THUMBNAIL_TYPE)
        else:
            self._send_json({"error": "無いページ"}, HTTPStatus.NOT_FOUND)

    def _put(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if self.path != "/api/note" or self.headers.get("Content-Type") != JSON_TYPE or length > MAX_BODY_BYTES:
            self._send_json({"error": "受け付けない形の保存"}, HTTPStatus.BAD_REQUEST)
            return
        try:
            self._send_json(self.server.app.save_note(json.loads(self.rfile.read(length))))
        except (ValueError, AttributeError, TypeError) as error:
            self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """1件ごとの記録は出さない(URL の行が流れて見えなくなる)."""

    def _from_this_page(self) -> bool:
        """ほかのサイトのページから、この画面の中身を読み書きさせない(127.0.0.1 はどのページからも呼べるため)."""
        own = {f"{name}:{self.server.server_port}" for name in (HOST, "localhost")}
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in own and (origin is None or urlsplit(origin).netloc in own):
            return True
        self._send_json({"error": "この画面以外からは使えない"}, HTTPStatus.FORBIDDEN)
        return False

    def _send_media(self, data: bytes | None, content_type: str) -> None:
        if data is None:
            self._send_json({"error": "その版はもう無い(作り直された)"}, HTTPStatus.NOT_FOUND)
        else:
            self._send(HTTPStatus.OK, data, content_type, KEEP)

    def _send_json(self, body: object, status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(status, json.dumps(body, ensure_ascii=False).encode(), f"{JSON_TYPE}; charset=utf-8")

    def _send(self, status: HTTPStatus, data: bytes, content_type: str, cache: str = NO_STORE) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)


class ReviewServer(ThreadingHTTPServer):
    daemon_threads = True
    # 使用中の番号に重ねて開けてしまうと、別のプロジェクトの画面と入れ替わる
    allow_reuse_port = False

    def __init__(self, port: int, app: ReviewApp) -> None:
        self.app = app
        super().__init__((HOST, port), Handler)


def running_identity(port: int) -> dict[str, str] | None:
    """その番号で動いている画面の身元(この画面でなければ None)."""
    try:
        with urlopen(f"http://{HOST}:{port}/api/identity", timeout=IDENTITY_TIMEOUT) as response:
            body = json.load(response)
    except (URLError, OSError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def start(app: ReviewApp) -> tuple[int, ReviewServer | None]:
    """空いている番号で始める。同じフォルダの画面がもう動いていれば、その番号だけを返す."""
    first = zlib.crc32(str(app.gallery.preview).encode()) % PORT_COUNT
    for step in range(PORT_TRIES):
        port = PORT_BASE + (first + step) % PORT_COUNT
        try:
            return port, ReviewServer(port, app)
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
            running, own = running_identity(port), app.identity()
            if running == own:
                return port, None
            if running and {**running, "code": ""} == {**own, "code": ""}:
                raise RuntimeError(
                    f"同じフォルダの画面が、ツールを直す前のプログラムのまま動いている(http://{HOST}:{port}/)。それを止めてから開き直す"
                    "(ターミナルで動かしたものは Ctrl+C、Claude が動かしたものは Claude が止める)"
                ) from error
    raise RuntimeError(f"空いている番号が無い({PORT_BASE} 番台)")


def main() -> None:
    parser = argparse.ArgumentParser(description="作った素材を確かめ、赤ペンとコメントを入れる画面を開く")
    parser.add_argument("--preview", type=Path, default=CRAFT_DATA / "preview", help="画像のフォルダ(既定: Tools/CraftData/preview)")
    parser.add_argument("--sounds", type=Path, default=SOUND_OUT, help="音のフォルダ(既定: Assets/Audio/Generated)")
    parser.add_argument("--review", type=Path, default=CRAFT_DATA / "review", help="赤入れの保存先(既定: Tools/CraftData/review)")
    parser.add_argument("--open", action="store_true", help="ブラウザも開く")
    args = parser.parse_args()
    if not (args.preview.is_dir() or args.sounds.is_dir()):
        print(f"{NG_MARKER} 見るものが無い(画像のフォルダも音のフォルダも無い): {args.preview} / {args.sounds}")
        sys.exit(1)

    app = ReviewApp(args.preview.resolve(), args.sounds.resolve(), args.review.resolve())
    try:
        port, server = start(app)
    except (OSError, RuntimeError) as error:
        print(f"{NG_MARKER} {error}")
        sys.exit(1)
    url = f"http://{HOST}:{port}/"
    # この端末やセッションを閉じると止まるので、人がそのまま貼って開き直せるコマンドも出す(場所を選ばないよう絶対パス)
    reopen = [sys.executable, str(Path(__file__).resolve()), "--preview", str(app.gallery.preview), "--sounds", str(app.gallery.sounds), "--review", str(app.store.root), "--open"]
    print(f"開き直すコマンド: {shlex.join(reopen)}")
    print(f"{URL_MARKER} {url}" + ("" if server else "(もう動いている)"), flush=True)
    if args.open:
        webbrowser.open(url)
    if server is None:
        return
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("終了")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
