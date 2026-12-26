"""縁の丸い板状の翼(主翼・尾翼・ひれ・羽根).

出典: AirFun の機体(2026-12-25)。gohassha のロケットの翼(_add_fin)は薄い角ばった板で、
おもちゃのように厚くて縁の丸い翼は作れなかったので足した。

付け根から先へ断面を並べたロフトで作る。先端は丸く窄め、途中で色を分けられる。
前後(翼の幅 = 弦)はいつも Y。伸びる軸が x なら厚みは Z(主翼)、伸びる軸が z なら厚みは X(垂直尾翼)。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from mesh.geometry import Vec3
from mesh.loft import Loft, Section, profile_plate

# 先端の丸みに使う断面の数
TIP_STEPS: int = 7
# 先端を丸め始める長さ(先端の弦に対する割合)。弦に比例させ、小さい翼でも同じ丸さに見せる
TIP_ROUND_RATIO: float = 0.32
# 先端の1点へ窄める直前に残す弦の割合。0 にすると先が尖り、1 にすると角ばる
TIP_CHORD_KEEP: float = 0.35
# これより近い断面は1枚にまとめる(m)。近すぎる断面は面積 0 の面になる
MIN_SECTION_GAP: float = 1.0e-3

_THICKNESS_AXIS: dict[str, int] = {"x": 2, "z": 0}


@dataclass(frozen=True)
class Blade:
    """翼1枚の寸法(m)。span 方向の位置は、付け根からの距離で表す."""

    axis: str  # 伸びる軸。"x" か "z"
    sign: float  # 伸びる向き。+1 か -1
    root: Vec3  # 付け根の断面の中心
    span: float
    root_chord: float
    tip_chord: float
    root_thick: float
    tip_thick: float
    sweep: float = 0.0  # 先端が後ろ(+Y)へ下がる量
    rise: float = 0.0  # 先端が厚みの方向へずれる量(主翼なら上反り)

    def center(self, distance: float) -> Vec3:
        """付け根から distance の所の、断面の中心."""
        t = distance / self.span
        point = list(self.root)
        point["xyz".index(self.axis)] += self.sign * distance
        point[1] += self.sweep * t
        point[_THICKNESS_AXIS[self.axis]] += self.rise * t
        return (point[0], point[1], point[2])

    def chord(self, distance: float) -> float:
        """先端の丸みを入れる前の弦."""
        return self.root_chord + (self.tip_chord - self.root_chord) * distance / self.span

    def thickness(self, distance: float) -> float:
        """先端の丸みを入れる前の厚み."""
        return self.root_thick + (self.tip_thick - self.root_thick) * distance / self.span

    def section(self, distance: float, grow: float = 0.0) -> Section:
        """distance の所の断面。grow は四方へ太らせる量(翼に巻く帯に使う)."""
        round_length = self.tip_chord * TIP_ROUND_RATIO
        over = max(0.0, (distance - (self.span - round_length)) / round_length)
        ring = math.sqrt(max(0.0, 1.0 - over * over))
        chord = self.chord(distance) * (TIP_CHORD_KEEP + (1.0 - TIP_CHORD_KEEP) * ring) + grow * 2.0
        thick = self.thickness(distance) * ring + grow * 2.0
        return Section(self.center(distance), (thick, chord, thick))


def blade_lofts(name: str, blade: Blade, colors: list[tuple[float, str]]) -> list[Loft]:
    """翼を、色ごとのロフトに分けて返す.

    colors は (その色が終わる位置, 材質) を付け根から順に並べる。位置は span に対する割合で、最後は必ず 1.0。
    例: [(0.75, "White"), (1.0, "Yellow")] なら、先端の 1/4 が黄色。部品名は name・name_1・name_2 …
    """
    if blade.axis not in _THICKNESS_AXIS:
        raise ValueError(f"{name}: 翼の伸びる軸 '{blade.axis}' は使えない(使えるのは {sorted(_THICKNESS_AXIS)})")
    ends = [end for end, _material in colors]
    if not ends or ends != sorted(set(ends)) or ends[0] <= 0.0 or ends[-1] != 1.0:
        raise ValueError(f"{name}: 色の終わる位置は 0 より大きい値を小さい順に並べ、最後を 1.0 にする({ends})")

    round_length = blade.tip_chord * TIP_ROUND_RATIO
    # 先端の丸みは終わりほど急に曲がるので sin で詰める。最後の1点は apex に任せる
    rounds = [blade.span - round_length * (1.0 - math.sin(0.5 * math.pi * i / TIP_STEPS)) for i in range(TIP_STEPS)]

    profile = profile_plate(blade.root_thick / blade.root_chord)
    if blade.axis == "z":
        # z 軸のロフトは u が X(厚み)、v が Y(弦)。板の断面は u が幅なので 90 度回す
        profile = [(-v, u) for u, v in profile]

    lofts = []
    start = 0.0
    for index, (end_ratio, material) in enumerate(colors):
        is_tip = index == len(colors) - 1
        end = blade.span * end_ratio
        inside = [d for d in rounds if start + MIN_SECTION_GAP < d < end - MIN_SECTION_GAP]
        sections = [blade.section(d) for d in [start, *inside, *([] if is_tip else [end])]]
        apex = blade.center(blade.span) if is_tip else None
        part = name if index == 0 else f"{name}_{index}"
        # 断面は軸の正の向きの順に並べる約束なので、負の向きへ伸びる翼は並びを逆にする
        if blade.sign > 0.0:
            lofts.append(Loft(part, blade.axis, profile, sections, material, apex_end=apex))
        else:
            lofts.append(Loft(part, blade.axis, profile, sections[::-1], material, apex_start=apex))
        start = end
    return lofts


def blade_band(name: str, blade: Blade, start: float, end: float, grow: float, material: str) -> Loft:
    """翼に巻く帯。start・end は付け根からの距離(m)、grow は翼の表面から浮かせる量."""
    sections = [blade.section(start, grow), blade.section(end, grow)]
    chord = blade.chord(start)
    profile = profile_plate(blade.thickness(start) / chord)
    if blade.axis == "z":
        profile = [(-v, u) for u, v in profile]
    return Loft(name, blade.axis, profile, sections if blade.sign > 0.0 else sections[::-1], material)
