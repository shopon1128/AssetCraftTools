"""AirFun のエフェクト(炎・煙・破片・薬莢・銃口の光)に使う部品の型とモデル。model_defs.py が読み込む.

作者が決めたこと(2026-12-25):
    エンジンは「太い炎+ぽこぽこ煙」。黄〜オレンジの太く丸い炎と、丸い煙の玉。
    爆発・銃・雲を突き抜けたときの粒も、同じ丸い形でそろえる。

使い方の約束: ここにあるのは粒1つぶんの形だけ。色・動き・数は Unity のプレハブとシェーダーが決める。
    大きさは 1m が基準(粒の大きさや Transform の拡大で伸び縮みさせるため、寸法そのものに意味は無い)。

座標の約束: Z が上 / -Y が正面。炎の原点は噴射口で、+Y(後ろ)へ伸びる。ほかの原点は中心。

要るモデルの一覧(名前 → 型 → 用途):
    Fx_Flame01  → flame  → エンジンとミサイルの炎。細く伸ばして、弾が引く光の尾にも使う
    Fx_Puff01   → puff   → 煙の玉。もこもこした丸
    Fx_Puff02   → puff   → 煙の玉。形違い(同じ形が並ぶと、判で押したように見えるため)
    Fx_Shard01  → shard  → 飛び散る外板。反った板
    Fx_Casing01 → casing → 撃ったときに飛ぶ薬莢
    Fx_Flash01  → flash  → 銃口の光。前へ伸びる星の形
"""

from __future__ import annotations

import math
import random

from model_api import Archetype, Loft, MaxFaces, MeshData, ModelDef, Section, SizeRange, Vec3, ball, brick, mapped, melt, profile_round, ring_stack, skin

# 点を螺旋に並べるとき、どこも同じ混み具合になる角度(黄金角)
_GOLDEN_ANGLE: float = math.pi * (3.0 - math.sqrt(5.0))


def build_flame(mesh: MeshData, p: dict) -> None:
    """炎。噴射口から出てすぐ膨らみ、丸みを保ったまま先が細くなる(しずくを横に寝かせた形)."""
    steps = p["steps"]

    def width(t: float) -> float:
        # 根元は噴射口の太さ。t = fat で一番太く、t = 1 で尖る
        if t < p["fat"]:
            return p["root"] + (1.0 - p["root"]) * math.sin(0.5 * math.pi * t / p["fat"])
        return math.cos(0.5 * math.pi * (t - p["fat"]) / (1.0 - p["fat"])) ** p["sharp"]

    sections = [Section((0.0, i / steps, 0.0), (width(i / steps), 0.0, width(i / steps))) for i in range(steps)]
    mesh.add_loft(Loft("flame", "y", profile_round(p["segments"]), sections, p["glow_material"], apex_end=(0.0, 1.0, 0.0)))
    mesh.smooth_angle = math.pi


def build_puff(mesh: MeshData, p: dict) -> None:
    """煙の玉。まん中の玉に小さな玉を溶け合わせて、もこもこの輪郭にする."""
    rng = random.Random(p["seed"])
    lumps = [ball((0.0, 0.0, 0.0), p["core"])]
    for i in range(p["lumps"]):
        up = 1.0 - 2.0 * (i + 0.5) / p["lumps"]
        around = i * _GOLDEN_ANGLE + rng.uniform(-0.4, 0.4)
        flat = math.sqrt(1.0 - up * up)
        size = p["core"] * rng.uniform(0.56, 0.70)
        reach = 0.5 - size
        lumps.append(ball((reach * flat * math.cos(around), reach * flat * math.sin(around), reach * up), size))
    corner = 0.62
    verts, faces = skin(melt(lumps, p["melt"]), (-corner,) * 3, (corner,) * 3, p["cell"])
    mesh.add_part("puff", verts, faces, p["smoke_material"], closed=True, smooth=True)
    mesh.smooth_angle = math.pi


def build_shard(mesh: MeshData, p: dict) -> None:
    """飛び散る外板。平らだと横を向いたときに消えて見えるので、反らせて厚みを付ける."""

    def bend(v: Vec3) -> Vec3:
        return (v[0], v[1] * (1.0 - p["taper"] * (v[0] + 0.5)), v[2] + p["bend"] * (v[0] * v[0] - 0.12))

    mesh.add_part("shard", *mapped(brick((1.0, 0.62, p["thickness"]), p["thickness"] * 0.24, 4), bend), p["steel_material"], closed=True)


def build_casing(mesh: MeshData, p: dict) -> None:
    """薬莢。前が絞られた筒。底に縁が付く."""
    wide = p["width"]
    rings = ((-0.5, 0.72), (-0.42, 0.74), (-0.24, 1.0), (0.38, 1.0), (0.40, 0.84), (0.43, 0.84), (0.44, 1.10), (0.5, 1.10))
    mesh.add_loft(Loft("casing", "y", profile_round(p["segments"]), [Section((0.0, y, 0.0), (wide * s, 0.0, wide * s)) for y, s in rings], p["shell_material"]))


def build_flash(mesh: MeshData, p: dict) -> None:
    """銃口の光。断面が星の形で、前へ伸びて尖る。後ろから見ても横から見ても、とげが見える."""
    rays = p["rays"]

    def star(y: float, size: float) -> list[Vec3]:
        # とげと谷を交互に並べる。長いとげと短いとげを混ぜると、描いたような光に見える
        radii = [size * (1.0 if i % 4 == 0 else 0.72 if i % 2 == 0 else p["valley"]) for i in range(rays * 2)]
        return [(-r * math.sin(math.pi * i / rays), y, r * math.cos(math.pi * i / rays)) for i, r in enumerate(radii)]

    rings = [star(0.08, 0.16), star(-0.05, 0.5), star(-0.42, 0.26)]
    mesh.add_part("flash", *ring_stack(rings, (0.0, 0.12, 0.0), (0.0, -1.0, 0.0)), p["glow_material"], closed=True)


EFFECT_ARCHETYPES: dict[str, Archetype] = {
    "flame": Archetype(
        build=build_flame,
        label="炎",
        rules=(SizeRange("x", 0.9, 1.1), SizeRange("y", 0.9, 1.1), MaxFaces(400)),
        defaults={"glow_material": "ShotGlow", "segments": 16, "steps": 14, "root": 0.74, "fat": 0.24, "sharp": 1.15},
    ),
    "puff": Archetype(
        build=build_puff,
        label="煙の玉",
        # 爆発では数十個が重なるので、面を少なくする
        rules=(SizeRange("x", 0.8, 1.1), MaxFaces(520)),
        defaults={"smoke_material": "SceneryCloud", "seed": 1, "core": 0.40, "lumps": 9, "melt": 0.05, "cell": 0.095},
    ),
    "shard": Archetype(
        build=build_shard,
        label="飛び散る外板",
        rules=(SizeRange("x", 0.9, 1.1), MaxFaces(120)),
        defaults={"steel_material": "PlaneSteel", "thickness": 0.14, "bend": 0.55, "taper": 0.45},
    ),
    "casing": Archetype(
        build=build_casing,
        label="薬莢",
        rules=(SizeRange("y", 0.9, 1.1), MaxFaces(140)),
        defaults={"shell_material": "PlaneTrim", "segments": 10, "width": 0.36},
    ),
    "flash": Archetype(
        build=build_flash,
        label="銃口の光",
        rules=(SizeRange("x", 0.7, 1.1), MaxFaces(120)),
        defaults={"glow_material": "ShotGlow", "rays": 8, "valley": 0.34},
    ),
}

EFFECT_MODELS: dict[str, ModelDef] = {
    "Fx_Flame01": ModelDef("flame", label="炎"),
    "Fx_Puff01": ModelDef("puff", label="煙の玉"),
    "Fx_Puff02": ModelDef("puff", label="煙の玉(形違い)", params={"seed": 6, "lumps": 11}),
    "Fx_Shard01": ModelDef("shard", label="飛び散る外板"),
    "Fx_Casing01": ModelDef("casing", label="薬莢"),
    "Fx_Flash01": ModelDef("flash", label="銃口の光"),
}
