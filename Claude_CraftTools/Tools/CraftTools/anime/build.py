"""定義からキャラクターを組み、設定画と重ねた比較まで作る入口(.venv の Python で動かす).

    Tools/CraftTools/.venv/bin/python Tools/CraftTools/anime/build.py --name rei [--data 定義のフォルダ] [--head-only] [--out 出力先] [--views front,side] [--turns=-45,45,135,0:25] [--pieces Shorts] [--faces=0,40] [--poses all] [--clips all]

出力先(既定 Tools/CraftData/preview/名前/。頭だけなら 名前_head/): render_*.png(描いた絵)・compare_*.png(設定画と並べた絵)・turns.png(--turns の向き)・
piece_*.png(--pieces の部品だけ)・faces_*.png(--faces の向きから見た表情の一覧)・poses.png(--poses のポーズを、手本と並べた絵)・
clip_*.png と motion.json(--clips の動きのコマと、確認の画面で再生するための一覧)・tex_*.png(貼る絵)・parts.npz
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import TypeVar

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from anime import compare, definition, expression, moving, posing, textures  # noqa: E402
from anime.crown import Crown  # noqa: E402
from anime.curves import stroke  # noqa: E402
from anime.decal import decal  # noqa: E402
from anime.ear import build_ear  # noqa: E402
from anime.envelope import HairEnvelope  # noqa: E402
from anime.expression import folded  # noqa: E402
from anime.eyes import build_eye, lid_skin  # noqa: E402
from anime.hair import build_tufts, mark_polygons  # noqa: E402
from anime.head import FaceSurface, build_head  # noqa: E402
from anime.mouth import build_mouth, jaw_skin  # noqa: E402
from anime.outfit import OUTFIT, build_outfit  # noqa: E402
from anime.parts import Part, save_parts  # noqa: E402
from anime.pin import build_pin  # noqa: E402
from anime.rig import build_skeleton, clipped  # noqa: E402
from anime.sheet import SheetView  # noqa: E402
from anime.sway import Sway  # noqa: E402
from anime.web import Rig  # noqa: E402
from common.runner import CRAFT_DATA, CRAFT_TOOLS, PROJECT_ROOT, run_main  # noqa: E402

HEAD_ZOOM, BODY_ZOOM = 5, 3  # 設定画の1画素を何画素で描くか(頭だけの設定画と、全身の三面図)
PIECE_ZOOM, PIECE_MARGIN = 2, 8  # 部品だけの絵を、全体の絵の何倍に拡大するかと、まわりの余白(設定画の画素)
FACE_ZOOM, FACE_COLUMNS = 3, 5   # 表情の一覧の、1つの絵の大きさ(設定画の1画素を何画素で描くか)と、1段に並べる数
POSE_SCALE, CLIP_SCALE = 300, 120  # ポーズの絵と、動きのコマで、頭の高さを何画素で描くか
ALL = "all"                      # --poses や --clips に書くと、定義にある物を全部描く
SWEAT_RIM = 1.28                 # 汗の輪郭線を、しずくの何倍の大きさにするか

T = TypeVar("T")


@dataclass(frozen=True)
class Figure:
    """描く部品と、描くのに要る物のひとそろい."""

    parts: list[Part]
    textures: dict[str, str]     # {絵の名前: ファイル}
    materials: dict[str, dict]   # {材質の名前: 塗り方(stage.py の _toon)}
    views: dict[str, SheetView]  # 重ねて比べる設定画
    zoom: int
    rig: Rig | None = None       # 骨。頭だけを組むときは無い


@dataclass(frozen=True)
class Board:
    """何枚かの絵を並べて1枚にした、確かめ用の絵."""

    name: str
    views: list[dict]                             # 並べる絵のカメラ。moves の姿勢で描く絵には、"stance" にその番号を入れる
    join: Callable[[Sequence[Path], Path], None]  # 描いた絵(views と同じ並び)を、並べて書き出す
    moves: np.ndarray | None = None               # 姿勢ごとの骨の動き (姿勢の数, 骨の数, 4, 4)。素立ちだけの絵なら無い

    def cameras(self) -> list[dict]:
        """Blender に渡すカメラ。何枚もの絵をまとめて描かせるので、姿勢は [絵の名前, 番号] で指す."""
        return [view | {"stance": [self.name, view["stance"]]} if "stance" in view else view for view in self.views]


def face_parts(defs: ModuleType) -> tuple[list[Part], FaceSurface]:
    """頭と、顔に付く部品。表情の形(シェイプキー)も一緒に作る."""
    (head, neck), face = build_head(defs.HEAD, [defs.EYE.hole(1.0), defs.EYE.hole(-1.0)], defs.MOUTH_AT)
    parts = [replace(head, shapes=lid_skin(head, face, defs.EYE, defs.LIDS) | jaw_skin(head, defs.MOUTHS)), neck]
    for side in (1.0, -1.0):
        parts += build_eye(defs.EYE, face, side, defs.LIDS, defs.IRISES) + build_ear(defs.EAR, face, side)
    front = defs.VIEWS["front"]
    line = lambda trace: front.plane(stroke(*trace))
    pair = lambda trace: [line(trace), line(trace) * np.array([-1.0, 1.0])]
    parts += [
        decal(face, "Brow", "Brow", pair(defs.BROW), -0.003, {name: pair(trace) for name, trace in defs.BROWS.items()}),
        *build_mouth(defs.MOUTH, face, defs.MOUTHS),
        decal(face, "NoseMark", "LineFaint", [line(defs.NOSE)], -0.003),
    ]
    if defs.SWEAT is not None:
        drop = front.plane(np.array(defs.SWEAT, dtype=float))
        rim = drop.mean(axis=0) + (drop - drop.mean(axis=0)) * SWEAT_RIM
        parts += [folded(decal(face, "SweatRim", "SweatLine", [rim], -0.003), "Sweat"), folded(decal(face, "Sweat", "Sweat", [drop], -0.004), "Sweat")]
    return parts, face


def assemble(defs: ModuleType, envelope: HairEnvelope) -> list[Part]:
    parts, face = face_parts(defs)
    crown = Crown(defs.CROWN, envelope, build_tufts(defs.TUFTS, defs.VIEWS, envelope, face))
    tufts = crown.tufts()
    pin = [] if defs.PIN is None else build_pin(defs.PIN, defs.VIEWS, tufts, defs.LINE_WIDTH)
    return [*parts, crown.shell(face), crown.seam_lines(defs.LINE_WIDTH), *tufts, *pin]


def paint(defs: ModuleType, envelope: HairEnvelope, folder: Path) -> dict[str, str]:
    """頭部の材質が使う絵を描く。{絵の名前: ファイル}."""
    paths = {name: folder / f"tex_{name}.png" for name in ("iris", "white", "skin", "hair")}
    colors = defs.TEXTURE_COLORS
    textures.paint_iris(paths["iris"], defs.IRIS)
    textures.paint_white(paths["white"], defs.EYE, colors["white"])
    textures.paint_skin(paths["skin"], colors["skin"], defs.BLUSH, defs.FLUSH)
    textures.paint_hair(paths["hair"], colors["hair"], mark_polygons(defs.HAIR_MARKS, defs.VIEWS, envelope), defs.FRINGE)
    return {name: str(path) for name, path in paths.items()}


def head_figure(defs: ModuleType, folder: Path) -> Figure:
    envelope = HairEnvelope(defs.ENVELOPE)
    return Figure(assemble(defs, envelope), paint(defs, envelope, folder), defs.MATERIALS, defs.VIEWS, HEAD_ZOOM)


def dressed(head: Figure, defs: ModuleType, outfit: ModuleType, folder: Path) -> Figure:
    """頭に、体と服を足した全身。defs は頭部の定義(金具の色と輪郭線の色を、頭とそろえるのに使う)."""
    colors = {**defs.MATERIALS, **outfit.MATERIALS, "Line": {"color": defs.LINE_COLOR}}
    parts, atlas = build_outfit(outfit.SHEETS, outfit.PLATES, outfit.POSE, outfit.LINE, outfit.PAINTS, colors, outfit.PICTURE_SIZE)
    pictures = {name: folder / f"tex_{name}.png" for name in ("outfit", "outfit_shade")}
    atlas.save(pictures["outfit"], pictures["outfit_shade"])
    return Figure(head.parts + parts, head.textures | {name: str(path) for name, path in pictures.items()},
                  head.materials | {OUTFIT: {"texture": "outfit", "shade_texture": "outfit_shade"}}, outfit.POSE.views, BODY_ZOOM)


def rigged(figure: Figure, outfit: ModuleType, bones: ModuleType) -> Figure:
    """全身の部品に、骨を付ける。bones は骨の定義."""
    rig = Rig(build_skeleton(bones.JOINTS, outfit.POSE), bones.WEBS)
    Sway(rig, bones.BLOCKS, outfit.POSE, bones.FLOOR).check_still()
    parts = {part.name: rig.bound(part, bones.FOLLOW, bones.SOLID) for part in figure.parts}
    for onto, names in bones.CLIPPED.items():
        missing = [name for name in (onto, *names) if name not in parts]
        if missing:
            raise ValueError(f"CLIPPED の部品 {missing} が無い(髪飾りなどを定義から外したら、この行も消す)")
        parts |= {part.name: part for part in clipped([parts[name] for name in names], parts[onto])}
    return replace(figure, parts=list(parts.values()), rig=rig)


def turned(spec: str, view: SheetView, folder: Path, zoom: int) -> dict:
    """設定画に無い向きのカメラ。spec は「正面からの角度」か「正面からの角度:見下ろす角度」."""
    yaw, _, pitch = spec.partition(":")
    return compare.camera(f"turn{spec.replace(':', '_')}", replace(view, yaw=float(yaw)), folder, zoom, float(pitch or 0.0))


def piece_board(name: str, figure: Figure, folder: Path) -> Board:
    """ほかの部品に隠れる部品を、それだけで描いた絵(設定画の向きごと)."""
    shown = [part for part in figure.parts if part.name.split("_")[0] == name]
    if not shown:
        raise ValueError(f"--pieces の部品 {name} が無い。あるのは {sorted({part.name.split('_')[0] for part in figure.parts})}")
    points, only = np.concatenate([part.verts for part in shown]), {"only": [part.name for part in shown]}
    views = [compare.camera(f"piece_{name}_{side}", view.around(points, PIECE_MARGIN), folder, figure.zoom * PIECE_ZOOM) | only for side, view in figure.views.items()]
    return Board(f"piece_{name}", views, compare.side_by_side)


def face_board(turn: str, defs: ModuleType, folder: Path) -> Board:
    """表情の一覧。turn は見る向き."""
    named = lambda renders: [(key, face.label, path) for (key, face), path in zip(defs.EXPRESSIONS.items(), renders, strict=True)]
    return Board(f"faces_{turn}", expression.views(defs.EXPRESSIONS, replace(defs.VIEWS["front"], yaw=float(turn)), folder, FACE_ZOOM),
                 lambda renders, to: compare.labeled_grid(named(renders), FACE_COLUMNS, to))


def chosen(spec: str, table: Mapping[str, T], option: str) -> dict[str, T]:
    """定義の表 table から選んだ物。spec は名前のカンマ区切りか ALL、option はエラーに書く引数の名前."""
    names = list(table) if spec == ALL else [name for name in spec.split(",") if name]
    unknown = [name for name in names if name not in table]
    if unknown:
        raise ValueError(f"{option} の {unknown} が無い。あるのは {list(table)}")
    return {name: table[name] for name in names}


def pose_board(shots: Mapping[str, posing.Shot], figure: Figure, defs: ModuleType, outfit: ModuleType, bones: ModuleType, folder: Path) -> Board:
    """ポーズの絵を、手本と並べた物."""
    moves = posing.stances(shots, figure.rig, bones.BLOCKS, outfit.POSE, bones.FLOOR)
    return Board("poses", posing.cameras(shots, moves, figure.parts, defs.EXPRESSIONS, folder, POSE_SCALE),
                 lambda renders, to: posing.beside(shots, renders, PROJECT_ROOT, to), moves)


def clip_board(name: str, clip: moving.Clip, figure: Figure, defs: ModuleType, outfit: ModuleType, bones: ModuleType, folder: Path) -> Board:
    """繰り返す動き1つの、コマのシート."""
    moves = moving.played(clip, figure.rig, bones.BLOCKS, outfit.POSE, bones.FLOOR)
    return Board(f"clip_{name}", moving.cameras(name, clip, moves, figure.parts, defs.EXPRESSIONS, folder, CLIP_SCALE),
                 lambda renders, to: moving.laid(name, clip, renders, to, set(bones.CLIPS)), moves)


def staged(boards: Sequence[Board], folder: Path) -> dict[str, str]:
    """絵ごとの骨の動きを、Blender が読めるよう folder に残す。{絵の名前: ファイル}."""
    files = {board.name: str(folder / f"stances_{board.name}.npy") for board in boards if board.moves is not None}
    for board in boards:
        if board.name in files:
            np.save(files[board.name], board.moves)
    return files


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser()
    definition.add_arguments(parser)
    parser.add_argument("--head-only", action="store_true", help="頭部だけを組み、頭部の設定画と比べる(骨は付かない)")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--views", default="", help="描くビュー(カンマ区切り。省くと全部)")
    parser.add_argument("--turns", default="", help="設定画に無い向きからも描いて turns.png に並べる。角度のカンマ区切り(正面 0・キャラクターの左 90)。"
                                                    "見下ろすなら「角度:見下ろす角度」(見上げは負)。例: --turns=-45,45,135,0:25")
    parser.add_argument("--pieces", default="", help="ほかの部品に隠れて見えない部品を、それだけで描いて piece_名前.png に並べる。部品の名前のカンマ区切り。例: --pieces Shorts")
    parser.add_argument("--faces", default="", help="表情の一覧を、この向きから描いて faces_角度.png に並べる。角度のカンマ区切り。例: --faces=0,35")
    parser.add_argument("--poses", default="", help=f"ポーズを取らせて描き、手本の絵の下に並べた poses.png を作る。骨の定義の SHOTS にある名前のカンマ区切りか、{ALL} で全部。例: --poses Stand,Sit")
    parser.add_argument("--clips", default="", help=f"繰り返す動きのコマを clip_名前.png に並べ、確認の画面の「動き」で再生できるようにする。骨の定義の CLIPS にある名前のカンマ区切りか、{ALL} で全部。例: --clips {ALL}")
    parser.add_argument("--save-blend", type=Path, default=None, help="確かめ用の .blend を残す場所")
    args = parser.parse_args()
    if args.head_only and (args.poses or args.clips):
        parser.error("--poses と --clips は、骨の無い --head-only とは一緒に使えない")
    defs = definition.head(args)
    out = (args.out or CRAFT_DATA / "preview" / (f"{args.name}_head" if args.head_only else args.name)).resolve()
    out.mkdir(parents=True, exist_ok=True)

    figure = head_figure(defs, out)
    boards = [face_board(turn, defs, out) for turn in args.faces.split(",") if turn]
    if not args.head_only:
        outfit, bones = definition.body(args)
        figure = rigged(dressed(figure, defs, outfit, out), outfit, bones)
        if shots := chosen(args.poses, bones.SHOTS, "--poses"):
            boards.append(pose_board(shots, figure, defs, outfit, bones, out))
        boards += [clip_board(name, clip, figure, defs, outfit, bones, out) for name, clip in chosen(args.clips, bones.CLIPS, "--clips").items()]
    expression.check(figure.parts, defs.EXPRESSIONS)
    save_parts(str(out / "parts.npz"), figure.parts)
    names = [v for v in args.views.split(",") if v] or list(figure.views)
    boards += [piece_board(name, figure, out) for name in args.pieces.split(",") if name]
    if args.turns:
        boards.append(Board("turns", [turned(spec, figure.views["front"], out, figure.zoom) for spec in args.turns.split(",") if spec], compare.side_by_side))
    job = {
        "parts": str(out / "parts.npz"),
        "textures": figure.textures,
        "materials": figure.materials,
        "line": {"color": defs.LINE_COLOR, "width": defs.LINE_WIDTH},
        "rim": defs.RIM_LIGHT,
        "skeleton": figure.rig.skeleton.record() if figure.rig else None,
        "stances": staged(boards, out),
        "blend": str(args.save_blend.resolve()) if args.save_blend else None,
        "views": [compare.camera(name, figure.views[name], out, figure.zoom) for name in names] + [view for board in boards for view in board.cameras()],
    }
    (out / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    for view in job["views"]:
        Path(view["path"]).unlink(missing_ok=True)  # 描けなかったときに、前の絵を今回の結果と取り違えないため
    done = subprocess.run(["sh", str(CRAFT_TOOLS / "blender" / "run.sh"), str(CRAFT_TOOLS / "anime" / "stage.py"), "--", str(out / "job.json")],
                          capture_output=True, text=True)
    if done.returncode != 0 or "[STAGE-OK]" not in done.stdout:
        raise RuntimeError(f"Blender で描けなかった: {done.stdout[-1500:]} {done.stderr[-1500:]}")

    scores = []
    for name in names:
        overlap = compare.compare(PROJECT_ROOT, figure.views[name], out / f"render_{name}.png", out / f"compare_{name}.png", figure.zoom)
        scores.append(f"{name} {overlap:.3f}")
    for board in boards:
        renders = [Path(view["path"]) for view in board.views]
        board.join(renders, out / f"{board.name}.png")
        for render in renders:
            render.unlink()  # 並べた1枚だけを残す
    triangles = sum(len(p.faces) for p in figure.parts)
    return True, f"部品 {len(figure.parts)}・三角形 {triangles}・輪郭の重なり: {' / '.join(scores)}"


if __name__ == "__main__":
    run_main(main, "[ANIME-OK]", "[ANIME-NG]")
