"""確認の画面で再生する動きの一覧(motion.json)。Pillow も bpy も使わない(ドット絵の書き出しと Blender の両方から書くため).

    <確認用の出力先>/motion.json    動きごとの、シートの場所・コマ割り・速さ

書くのは image/export.py(ドット絵)と character/anim_build.py(3D のモーション)、読むのは review/gallery.py。
ゲームが読む一覧(sprites.json)と分けるのは、確認だけの絵(preview_only)も再生したいのと、--only で一部だけ書き出したときも
確認の画面には新しい絵を出したいため(sprites.json は全部を書き出したときしか書かない)。
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields
from pathlib import Path

LIST_NAME = "motion.json"
# 動きの見え方を決める項目。変われば「作り直された」とみなし、前の赤入れを重ねない(review/gallery.py)。
# 全部の項目にすると、呼び名を直す・項目を1つ足すだけで、描いてもらった赤が画面から消える
LOOK_FIELDS = ("frame_width", "frame_height", "frames", "rows", "columns", "fps", "loop")


@dataclass(frozen=True)
class Motion:
    """シート1枚の動き。1行 = 向き・視点。1行のコマは左から columns 個ずつ折り返して並ぶ."""

    name: str
    file: str  # motion.json のあるフォルダからの相対パス
    frame_width: int
    frame_height: int
    frames: int
    rows: int
    columns: int
    fps: float
    loop: bool
    row_names: tuple[str, ...] = ()
    frame_step: int = 1  # 1コマが、定義の何フレームぶんか(3D のモーションは間引いて描く)
    pixel_art: bool = True  # ドット絵か。拡大して見せるとき、補間せず整数倍にする(滑らかな絵は補間する)

    @property
    def lines_per_row(self) -> int:
        return -(-self.frames // self.columns)

    @property
    def sheet_size(self) -> tuple[int, int]:
        return (self.frame_width * self.columns, self.frame_height * self.rows * self.lines_per_row)

    def box(self, row: int, frame: int) -> tuple[int, int, int, int]:
        """シートの中での、このコマの範囲(左・上・右・下)。page/motion.js の描き方と同じ並び."""
        left = frame % self.columns * self.frame_width
        top = (row * self.lines_per_row + frame // self.columns) * self.frame_height
        return (left, top, left + self.frame_width, top + self.frame_height)

    @property
    def look(self) -> dict[str, float]:
        return {name: getattr(self, name) for name in LOOK_FIELDS}

    def row_label(self, row: int) -> str:
        return self.row_names[row] if self.row_names else ("" if self.rows == 1 else f"{row + 1}行目")


def motion_from(body: dict) -> Motion:
    """json の1件から読む(形が違えば TypeError・ValueError).

    知らない項目は読み飛ばす。この形は保存した赤入れにも入るので、項目を減らしたときに前の赤入れが読めなくならないように。
    """
    known = {field.name: body[field.name] for field in fields(Motion) if field.name in body}
    motion = Motion(**{**known, "row_names": tuple(known.get("row_names", ()))})
    if min(motion.frame_width, motion.frame_height, motion.frames, motion.rows, motion.columns) < 1 or motion.fps <= 0:
        raise ValueError(f"{motion.name}: コマ割りと速さは正の数にする")
    return motion


def read_motions(path: Path) -> list[Motion]:
    return [motion_from(body) for body in json.loads(path.read_text(encoding="utf-8"))["motions"]]


def _previous(path: Path) -> list[Motion]:
    if not path.is_file():
        return []
    try:
        return read_motions(path)
    except (ValueError, KeyError, TypeError) as error:
        # 確認のための一覧なので、素材の書き出しまで止めない。載っていない動きは、書き出し直せば戻る
        print(f"  注意: 前の動きの一覧を読めないので、今回書き出した分から作り直す: {path}: {error}")
        return []


def write_motions(preview_dir: Path, built: Iterable[Motion], known: set[str]) -> Path | None:
    """書き出した動きを一覧に入れる。今回書き出していない動きは、定義に残っているもの(known)だけ前の内容を残す.

    シートを1枚書くたびに呼ぶ。最後にまとめて書くと、コマ数の変わった動きが、その間ずっと確認の画面から消える。
    載せる動きが無ければ、一覧も作らない(None)。
    """
    path = preview_dir / LIST_NAME
    kept = {motion.name: motion for motion in _previous(path) if motion.name in known}
    kept.update((motion.name, motion) for motion in built)
    if not kept and not path.is_file():
        return None
    preview_dir.mkdir(parents=True, exist_ok=True)
    body = {"motions": [asdict(kept[name]) for name in sorted(kept)]}
    # 確認の画面が数秒おきに読むので、書きかけを見せないよう置き換える
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(temporary, path)
    return path
