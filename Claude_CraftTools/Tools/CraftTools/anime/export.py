"""組み上がったキャラクターを、Unity で読むファイルにして書き出す入口(.venv の Python で動かす。Blender は要らない).

    Tools/CraftTools/.venv/bin/python -B Tools/CraftTools/anime/export.py --name rei [--data 定義のフォルダ] [--to Assets/Models/Generated/Characters/Rei]

出力先(フォルダの名前が、Unity でのキャラクターの名前になる。既定は、定義の名前の頭を大文字にした物)に、形・骨・動き・表情・揺れ物を入れた 名前.craftchar と、貼る絵 Textures/tex_*.png を書く。
読む側の Unity のスクリプトは unity/Character/ にある。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from anime import definition  # noqa: E402
from anime.build import Figure, dressed, head_figure, rigged  # noqa: E402
from anime.expression import check  # noqa: E402
from anime.lids import ShutLids  # noqa: E402
from anime.moving import Clip, cycled  # noqa: E402
from anime.pose import t_pose  # noqa: E402
from anime.rig import Skeleton  # noqa: E402
from anime.sway import Sway  # noqa: E402
from anime.threeview import ThreeView  # noqa: E402
from anime.toon import RIM_SOFT, RIM_SOLID, SHADE_EDGE, SHADE_SOFT, THROUGH_REACH  # noqa: E402
from anime.unity_file import SUFFIX, Pack, UnitySpace  # noqa: E402
from anime.unity_mesh import OUTLINE, SOLID, Mesh, Palette, material_name, merged, through_name  # noqa: E402
from common.runner import PROJECT_ROOT, run_main, write_and_confirm  # noqa: E402

CHARACTERS = PROJECT_ROOT / "Assets" / "Models" / "Generated" / "Characters"
TEXTURES = "Textures"
CLIP_FPS = 30  # 動きを、1秒あたり何コマで渡すか(あいだは Unity がなめらかにつなぐ)
WHITE = "#ffffff"
# 揺れ物の値(sway.py の Sway.record)の、Unity への直し方ごとの組。残りは、単位の無い数か番号
_SWAY_SPOTS = ("rest", "ends", "hubs")
_SWAY_WAYS = ("along", "across", "prop")  # 向きと長さを持つ物。prop は 1秒あたりに増える速さ
_SWAY_FACINGS = ("layer_facing",)
_SWAY_LENGTHS = ("length", "room", "radii", "contact_need", "layer_spare")


def bones_record(skeleton: Skeleton, body: Skeleton, space: UnitySpace, pack: Pack) -> dict:
    """骨のひとそろい. 体の骨が先に並び、その後に揺れ物の骨が続く."""
    return {
        "names": skeleton.names, "parents": pack.ints([bone.parent for bone in skeleton.bones]),
        "heads": pack.floats(space.spots([bone.head for bone in skeleton.bones])),
        "bodyCount": len(body.bones), "tPose": pack.floats(space.quaternions(t_pose(body).turns)),
        "halves": [{"bone": bone.name, "of": bone.half_of} for bone in body.bones if bone.half_of],
    }


def mesh_record(mesh: Mesh, space: UnitySpace, pack: Pack) -> dict:
    line = np.linalg.norm(mesh.hull, axis=1)
    # 線を引かない頂点では、押し出す向きが決まらないので、面の向きを入れておく
    outward = np.where(line[:, None] > 0.0, mesh.hull / np.maximum(line, np.finfo(float).tiny)[:, None], mesh.normals)
    return {
        "name": mesh.name, "vertices": pack.floats(space.spots(mesh.verts)), "normals": pack.floats(space.ways(mesh.normals)),
        "outward": pack.floats(space.ways(outward)), "uvs": pack.floats(mesh.uvs), "shadeLine": pack.floats(np.stack([mesh.shade, line], axis=1)),
        "bones": pack.ints(mesh.bones), "weights": pack.floats(mesh.weights),
        # 軸を直すと左右が裏返るので、面の回りの向きも返す
        "parts": [{"material": name, "indices": pack.ints(faces[:, ::-1])} for name, faces in mesh.faces.items()],
        "shapes": [{"name": name, "vertices": pack.ints(index), "moves": pack.floats(space.ways(moves) * space.meters)} for name, (index, moves) in mesh.shapes.items()],
    }


def materials_record(figure: Figure, defs: ModuleType, pictures: Mapping[str, str], space: UnitySpace) -> list[dict]:
    """材質. kind は、使うシェーダー(toon: 本体 / outline: 輪郭線 / veil: 手前の髪に透ける分)."""
    line = defs.LINE_WIDTH * space.meters
    rim = {"rimColor": defs.RIM_LIGHT["color"], "rimWidth": defs.RIM_LIGHT["width"] * space.meters, "rimSoft": RIM_SOFT, "rimSolid": RIM_SOLID, "rimLine": line}
    toon = lambda name, base, shade_map, spec: {
        "name": name, "kind": "toon", "base": base, "shadeMap": shade_map, "shadeColor": WHITE if shade_map else spec["shade"],
        "edge": spec.get("edge", SHADE_EDGE), "soft": spec.get("soft", SHADE_SOFT), "painted": "shade_texture" in spec, "flush": spec.get("flush", ""),
        "rim": "rim" in spec, "rimFrom": spec.get("rim", 0.0), **(rim if "rim" in spec else {}),
    }
    rows = [toon(SOLID, pictures["solid"], pictures["solid_shade"], {})]
    for name, spec in figure.materials.items():
        if material_name(name, spec) != SOLID:
            base = pictures[spec["texture"]]
            # 影の付かない物は、影の色の絵にも同じ絵を使う
            rows.append(toon(name, base, base if spec.get("flat") else pictures[spec["shade_texture"]] if "shade_texture" in spec else "", spec))
        if "through" in spec:
            rows.append({"name": through_name(name), "kind": "veil", "color": spec["through"]["color"], "amount": spec["through"]["amount"], "reach": THROUGH_REACH * space.meters})
    return [*rows, {"name": OUTLINE, "kind": "outline", "color": defs.LINE_COLOR, "width": line}]


def handed_clips(bones: ModuleType) -> dict[str, Clip]:
    """Unity へ渡す動きと、止まったポーズ. 布を押さえる所のあるポーズは、Unity にまだその仕組みが無いので渡さない."""
    clips = {name: Clip([shot.pose], seconds=1.0, looks={}, wind=shot.wind) for name, shot in bones.SHOTS.items() if not shot.holds} | bones.CLIPS
    if not clips:  # Humanoid は、流す動きが無いと既定の丸まった姿勢になり、人物が床に沈む
        raise ValueError("Unity へ渡せる動きが無い。骨の定義の SHOTS に、立つポーズを1つは書く(布を押さえる holds のあるポーズは渡せない)")
    return clips


def clips_record(clips: Mapping[str, Clip], skeleton: Skeleton, view: ThreeView, space: UnitySpace, pack: Pack) -> list[dict]:
    rows = []
    for name, clip in clips.items():
        stances = cycled(clip, skeleton, view, 1 if len(clip.keys) == 1 else round(clip.seconds * CLIP_FPS))
        across, down, back = clip.wind
        rows.append({
            "name": name, "label": clip.keys[0].label, "seconds": clip.seconds, "frames": len(stances),
            "turns": pack.floats(space.quaternions(np.stack([stance.turns for stance in stances]))),
            "shifts": pack.floats(space.ways(np.stack([stance.shift for stance in stances])) * space.meters),
            "wind": pack.floats(space.ways([across, back, -down]) * space.meters),
        })
    return rows


def face_record(defs: ModuleType) -> dict:
    return {
        "expressions": [{"name": key, "label": face.label, "blush": face.blush, "shapes": [{"name": name, "strength": strength} for name, strength in face.shapes.items()]}
                        for key, face in defs.EXPRESSIONS.items()],
        "lids": [{"name": name, "shut": isinstance(lids, ShutLids)} for name, lids in defs.LIDS.items()],
    }


def sway_record(sway: Sway, space: UnitySpace, pack: Pack) -> dict:
    record = sway.record()
    ready = {name: space.spots(record[name]) for name in _SWAY_SPOTS} | {name: space.ways(record[name]) * space.meters for name in _SWAY_WAYS}
    ready |= {name: space.ways(record[name]) for name in _SWAY_FACINGS} | {name: record[name] * space.meters for name in (*_SWAY_LENGTHS, "gravity", "nudge")}
    ready["floor"] = (record["floor"] - space.floor) * space.meters
    rows = {}
    for name, value in (record | ready).items():
        key = "".join(word.capitalize() if number else word for number, word in enumerate(name.split("_")))  # C# のフィールドの名前
        if isinstance(value, np.ndarray):
            rows[key] = pack.ints(value) if value.dtype.kind == "i" else pack.floats(value)
        else:
            rows[key] = value
    return rows


def described(defs: ModuleType, outfit: ModuleType, bones: ModuleType, name: str, folder: Path) -> tuple[dict, Pack]:
    """キャラクターを組み立てて、(書き出す JSON, その中の数の並び) にする。貼る絵は folder に描く."""
    clips = handed_clips(bones)
    figure = rigged(dressed(head_figure(defs, folder), defs, outfit, folder), outfit, bones)
    check(figure.parts, defs.EXPRESSIONS)
    palette = Palette(figure.materials)
    solid = {"solid": folder / "tex_solid.png", "solid_shade": folder / "tex_solid_shade.png"}
    palette.save(solid["solid"], solid["solid_shade"])
    pictures = {key: f"{TEXTURES}/{Path(path).name}" for key, path in (figure.textures | solid).items()}

    view, pack, sway_pack = outfit.POSE, Pack(), Pack()  # 揺れ物の値は、実行中に使う分だけを取り出せるよう、分けて詰める
    sway = Sway(figure.rig, bones.BLOCKS, view, bones.FLOOR)
    space = UnitySpace(bones.HEAD_METERS, sway.record()["floor"])
    record = {
        "name": name,
        "bones": bones_record(figure.rig.skeleton, figure.rig.body, space, pack),
        "meshes": [mesh_record(mesh, space, pack) for mesh in merged(figure.parts, figure.materials, palette)],
        "materials": materials_record(figure, defs, pictures, space),
        "clips": clips_record(clips, figure.rig.body, view, space, pack),
        "face": face_record(defs),
        "sway": sway_record(sway, space, sway_pack),
    }
    return record | {"swayValues": pack.nested(sway_pack)}, pack


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser()
    definition.add_arguments(parser)
    parser.add_argument("--to", type=Path, default=None, help=f"書き出すフォルダ。名前が、Unity でのキャラクターの名前になる(既定は {CHARACTERS} の下の、頭を大文字にした名前)")
    args = parser.parse_args()
    defs, (outfit, bones) = definition.head(args), definition.body(args)
    out = (args.to or CHARACTERS / f"{args.name[:1].upper()}{args.name[1:]}").resolve()
    path = out / f"{out.name}{SUFFIX}"
    # 絵は別の所に描き、全部そろってから一度に置く。先に置くと、開いている Unity が .craftchar の来る前に絵を取り込んで、設定がそろわない。
    # 途中で止まったときに、新しい絵と前の形が混ざって残ることもない
    with TemporaryDirectory() as work:
        record, pack = described(defs, outfit, bones, out.name, Path(work))
        (out / TEXTURES).mkdir(parents=True, exist_ok=True)
        write_and_confirm(path, lambda: pack.save(path, record))
        for picture in Path(work).iterdir():
            shutil.copyfile(picture, out / TEXTURES / picture.name)
    counted = " / ".join(f"{mesh['name']} 頂点 {mesh['vertices']['count'] // 3}・面 {sum(part['indices']['count'] for part in mesh['parts']) // 3}" for mesh in record["meshes"])
    return True, f"{path}({path.stat().st_size / 1e6:.1f}MB)・{counted}・動き {[clip['name'] for clip in record['clips']]}"


if __name__ == "__main__":
    run_main(main, "[EXPORT-OK]", "[EXPORT-NG]")
