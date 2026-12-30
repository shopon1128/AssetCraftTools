"""体と服の定義から、部品と、それに貼る絵をそろえる."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np

from anime.cloth import Net, Sheet, build_sheet, mirrored, weave
from anime.fittings import Plate, build_plate
from anime.layers import surfaces, tucked
from anime.paint import Atlas, Paint, paint_outfit
from anime.parts import Part
from anime.threeview import ThreeView

OUTFIT = "Outfit"  # 体と服の部品は、全部がこの1つの材質と絵を使う


def layered(sheets: Sequence[Sheet], view: ThreeView) -> dict[str, Net]:
    """布を張り、外側の布から順に、下に重なる布を押し込んで決める."""
    nets: dict[str, Net] = {}
    by_name = {sheet.name: sheet for sheet in sheets}
    if len(by_name) != len(sheets):
        raise ValueError("布の名前が重なっている")
    for sheet in reversed(sheets):
        net = weave(sheet)
        missing = [name for name in sheet.under if name not in nets]
        if missing:
            raise ValueError(f"{sheet.name}: 上に重なる布 {missing} は、定義の並びで後ろ(外側)に書く")
        covers = [surface for name in sheet.under for surface in surfaces(by_name[name], nets[name])]
        nets[sheet.name] = net.moved(tucked(net.points, net.faces, covers, sheet.gap / view.head)) if covers else net
    return nets


def _placed(part: Part, sides: str) -> list[Part]:
    """左の部品を、使う側に置く."""
    if sides == "pair":
        return [replace(part, name=f"{part.name}_L"), replace(mirrored(part), name=f"{part.name}_R")]
    return [mirrored(part)] if sides == "right" else [part]


def build_outfit(sheets: Sequence[Sheet], plates: Sequence[Plate], view: ThreeView, line: float, paints: Sequence[Paint],
                 materials: Mapping[str, Mapping[str, str]], size: int) -> tuple[list[Part], Atlas]:
    """(部品, 部品に貼る絵)。line は輪郭線の太さの割合(頭の線に対する比)、size は絵の1辺の画素数."""
    nets = layered(sheets, view)
    atlas = paint_outfit(sheets, nets, view, paints, materials, [plate.material for plate in plates], size)
    hosts = {name: (net.points, net.faces) for name, net in nets.items()}
    made = [(part, sheet.sides) for sheet in sheets for part in build_sheet(sheet, nets[sheet.name], view.head)]
    made += [(build_plate(plate, view, hosts), plate.sides) for plate in plates]
    parts = []
    for part, sides in made:
        weight = np.ones(len(part.verts)) if part.line is None else part.line
        parts += _placed(replace(part, material=OUTFIT, uvs=atlas.uv(part), line=weight * line), sides)
    return parts, atlas
