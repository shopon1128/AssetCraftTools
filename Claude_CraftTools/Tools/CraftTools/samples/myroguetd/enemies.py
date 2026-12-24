"""実例: MyRogueTD の敵 7 種(部位リグで描く。人型・四つ足・浮遊・ゼリー).

出典: MyRogueTD の Tools/SpriteGen/enemy_data.py(2026-11-18 移植。値は元のまま)。
敵は形がばらばらなので、キャラの人型の型(humanoid.py)は使わず、部位(胴・頭・脚・武器など)を奥から順に並べて描く。
部位の形はコマ上の座標で書き、ポーズで部位ごとに「ずらす量」と「回転の中心まわりの角度」を指定する。
角度は時計回りが正(下に垂れた脚を正に回すと、足先が後ろへ行く)。キャラと同じく右向きに描く。
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from look import EFFECT_COLORS, Animation, sparkle
from sprite_api import Arc, Color, Ellipse, Line, PartPose, Poly, RigDesign, RigPart, RigPose


@dataclass(frozen=True)
class EnemyDesign:
    key: str  # ファイル名に使う。Unity の敵のアセット名と合わせる
    name: str
    title: str
    rig: RigDesign
    # アニメ(Animation の frames は RigPose の並び)
    idle: Animation[RigPose] | None = None
    walk: Animation[RigPose] | None = None
    attack: Animation[RigPose] | None = None
    death: Animation[RigPose] | None = None
    scale: float = 1.0  # Unity で表示するときの大きさ(マスに対する倍率)。ボスだけ大きく見せる

    def animations(self) -> list[Animation[RigPose]]:
        anims = [self.idle, self.walk, self.attack, self.death]
        if any(a is None for a in anims):
            raise ValueError(f"{self.key}: 待機・歩き・攻撃・倒れるのアニメがそろっていない")
        return anims  # type: ignore[return-value]


def rig(parts: tuple[RigPart, ...], palette: dict[str, Color], fixed_parts: tuple[str, ...] = ()) -> RigDesign:
    """エフェクトの色も同じ名前の引き方で使えるよう、パレットにまとめる(敵の色が優先)."""
    return RigDesign(parts, {**EFFECT_COLORS, **palette}, fixed_parts)


def p(dx: float = 0, dy: float = 0, angle: float = 0) -> PartPose:
    """部位のずれを短く書くため."""
    return PartPose(dx, dy, angle)


def breathing(extra: dict[str, PartPose] | None = None) -> Animation[RigPose]:
    """待機: 息を吸って少し沈み、戻る(全員共通の形)."""
    parts = extra or {}
    return Animation(
        name="idle",
        frames=(RigPose(), RigPose(), RigPose(parts=parts, body_dy=1), RigPose(parts=parts, body_dy=1)),
        fps=5,
        loop=True,
    )


# 倒れる: 白く光り、網目状に崩れて消える(全員共通。味方の撤退と同じ表現)
DEATH: Animation[RigPose] = Animation(
    name="death",
    frames=(
        RigPose(body_dy=1),
        RigPose(body_dy=1, silhouette="flash"),
        RigPose(body_dy=1, silhouette="flash", dissolve=0.4, effects=(sparkle(30, 20, 2, "flash"),)),
        RigPose(body_dy=1, silhouette="flash", dissolve=0.75, effects=(sparkle(18, 16, 1.5, "flash"),)),
        RigPose(dissolve=1.0, effects=(sparkle(24, 10, 1.5, "flash"),)),
    ),
    fps=10,
    loop=False,
)


# ---------------------------------------------------------------------------
# ゴブリン: 緑の肌・大きな鼻ととがった耳の小鬼。こん棒を持つ。背が低い
# ---------------------------------------------------------------------------
GOBLIN = EnemyDesign(
    key="Goblin",
    name="ゴブリン",
    title="こん棒を持った緑の小鬼",
    rig=rig(
        palette={
            "skin": (118, 176, 72), "cloth": (132, 92, 56), "eye": (255, 222, 70), "pupil": (40, 26, 30),
            "mouth": (80, 30, 40), "tooth": (245, 240, 220), "wood": (124, 82, 46), "metal": (180, 186, 196),
        },
        parts=(
            RigPart("backArm", (Line((20, 30), (16, 36), 3, "skin", shade=1), Ellipse((16, 36.5), (1.6, 1.6), "skin", shade=0)), (20, 30)),
            RigPart("backLeg", (Poly(((19, 37), (22, 37), (22, 43), (19, 43)), "skin", shade=1), Poly(((18, 42), (22, 42), (22, 44), (18, 44)), "cloth", shade=0)), (20, 37)),
            RigPart("frontLeg", (Poly(((25, 37), (28, 37), (28, 43), (25, 43)), "skin", shade=1), Poly(((25, 42), (30, 42), (30, 44), (25, 44)), "cloth", shade=0)), (26, 37)),
            RigPart("body", (
                Ellipse((24, 32), (6.5, 6), "cloth"),
                # ぼろ布の裾
                Poly(((17, 34), (31, 34), (30, 39), (28, 37), (26, 40), (24, 37), (22, 40), (20, 37), (18, 39)), "cloth"),
                Line((19, 33), (29, 33), 1, "wood"),
            ), (24, 32)),
            RigPart("head", (
                Poly(((19, 20), (9, 15), (12, 19), (18, 25)), "skin", shade=1),  # 奥の耳
                Ellipse((25, 21), (8, 7), "skin"),
                Poly(((30, 17), (38, 12), (36, 17), (32, 22)), "skin", shade=1),  # 手前の耳
                Ellipse((33, 23), (2.5, 1.8), "skin", shade=1),  # 鼻
                Ellipse((26.5, 20), (1.8, 1.8), "eye", shade=0),
                Ellipse((30.5, 20), (1.6, 1.6), "eye", shade=0),
                Poly(((27, 19.5), (28, 19.5), (28, 21), (27, 21)), "pupil", shade=0),
                Poly(((31, 19.5), (32, 19.5), (32, 21), (31, 21)), "pupil", shade=0),
                Poly(((26, 25), (31, 25), (30, 26.5), (27, 26.5)), "mouth", shade=0),
                Poly(((29, 25), (30, 25), (30, 26), (29, 26)), "tooth", shade=0),
            ), (24, 27)),
            RigPart("frontArm", (
                Line((28, 30), (32, 34), 3, "skin", shade=1),
                # こん棒(手の位置から右上へ)
                Line((32, 35), (37, 26), 2, "wood"),
                Ellipse((37.5, 24.5), (2.6, 3.2), "wood"),
                Poly(((38.5, 21), (40, 22), (39, 23)), "metal", shade=0),
                Poly(((39.5, 25), (41.5, 25), (40, 26.5)), "metal", shade=0),
                Ellipse((32, 34.5), (1.7, 1.7), "skin", shade=0),
            ), (28, 30)),
        ),
        fixed_parts=("backLeg", "frontLeg"),
    ),
)


# ---------------------------------------------------------------------------
# オオカミ: 灰色の四つ足。足が速い
# ---------------------------------------------------------------------------
WOLF = EnemyDesign(
    key="Wolf",
    name="オオカミ",
    title="灰色の狼",
    rig=rig(
        palette={
            "fur": (132, 138, 154), "furBack": (100, 104, 120), "belly": (206, 206, 214), "eye": (255, 204, 60),
            "nose": (40, 38, 48), "tooth": (245, 245, 240), "mouth": (110, 40, 50),
        },
        parts=(
            RigPart("tail", (Poly(((14, 30), (7, 26), (3, 23), (8, 24), (16, 28)), "fur", shine=True),), (14, 30)),
            # 脚は細くして、すねで少し折り、足先を前へ出す(太い四角だと机の脚に見えるため)
            RigPart("backLegFar", (Poly(((15, 34), (18, 34), (17, 39), (18, 42), (19, 43), (15, 43), (15, 39)), "furBack", shade=1),), (16, 34)),
            RigPart("frontLegFar", (Poly(((32, 34), (35, 34), (35, 42), (37, 43), (33, 43), (32, 39)), "furBack", shade=1),), (33, 34)),
            RigPart("body", (
                Ellipse((24, 32), (11, 5.5), "fur", shine=True),
                Poly(((16, 34), (32, 34), (30, 37), (18, 37)), "belly", shade=0),
                # 背中の逆立った毛(低めに)
                Poly(((15, 29), (18, 26), (20, 28), (23, 25.5), (25, 28), (28, 25.5), (30, 28), (32, 27), (32, 30), (15, 30)), "fur", shine=True),
            ), (24, 32)),
            RigPart("backLegNear", (Poly(((19, 33), (22, 33), (21, 39), (22, 42), (23, 43), (19, 43), (19, 39)), "fur", shade=1),), (20, 33)),
            RigPart("frontLegNear", (Poly(((28, 33), (31, 33), (31, 42), (33, 43), (29, 43), (28, 39)), "fur", shade=1),), (29, 33)),
            # 頭は低く前に突き出した構え。鼻先は細く長く
            RigPart("head", (
                Ellipse((34, 29), (5, 4.5), "fur", shine=True),  # 首まわり
                Poly(((34, 24), (35, 18), (38, 23)), "fur", shine=True),  # 奥の耳
                Ellipse((38.5, 26.5), (4.5, 4), "fur", shine=True),
                Poly(((37, 23.5), (40, 17), (42, 23)), "fur", shine=True),  # 手前の耳
                Poly(((41, 25), (47, 27.5), (46, 29.5), (41, 30.5)), "fur", shine=True),  # 鼻先
                Ellipse((46.5, 27.5), (1, 1), "nose", shade=0),
                Poly(((40, 25), (42, 25.5), (42, 26.5), (40, 26.5)), "eye", shade=0),
                Line((42, 29.5), (46, 29.5), 1, "mouth"),
                Poly(((43, 29.5), (44, 29.5), (43.5, 31)), "tooth", shade=0),
            ), (34, 29)),
        ),
        fixed_parts=("backLegFar", "frontLegFar", "backLegNear", "frontLegNear"),
    ),
)


# ---------------------------------------------------------------------------
# ドローン: 2 つのプロペラで浮かぶ機械。赤い 1 つ目と下向きの銃。地面に影を落とす
# ---------------------------------------------------------------------------
DRONE = EnemyDesign(
    key="Drone",
    name="ドローン",
    title="プロペラで飛ぶ偵察機械",
    rig=rig(
        palette={
            "metal": (150, 160, 178), "dark": (66, 70, 88), "eye": (255, 64, 64), "glow": (255, 170, 170),
            "rotor": (210, 218, 228), "shadow": (40, 40, 52),
        },
        parts=(
            RigPart("shadow", (Ellipse((24, 43), (8, 1.5), "shadow", shade=0),), (24, 43)),
            RigPart("rotorArms", (
                Line((18, 22), (12, 17), 2, "dark"),
                Line((30, 22), (36, 17), 2, "dark"),
                Line((12, 17), (12, 15), 1, "dark"),
                Line((36, 17), (36, 15), 1, "dark"),
            ), (24, 22)),
            RigPart("rotorLeft", (Ellipse((12, 14), (5.5, 1.2), "rotor", shade=0),), (12, 14)),
            RigPart("rotorRight", (Ellipse((36, 14), (5.5, 1.2), "rotor", shade=0),), (36, 14)),
            RigPart("body", (
                Line((24, 19), (24, 15), 1, "dark"),
                Ellipse((24, 14), (1.2, 1.2), "eye", shade=0),  # アンテナの先の光
                Ellipse((24, 26), (9, 7), "metal", shine=True),
                Poly(((15, 26), (33, 26), (33, 28), (15, 28)), "dark", shade=0),  # 胴の継ぎ目
                Poly(((26, 32), (37, 32), (37, 34.5), (26, 34.5)), "dark", shade=0),  # 銃身
                Ellipse((28.5, 25.5), (3.6, 3.6), "dark", shade=0),
                Ellipse((29, 25.5), (2.2, 2.2), "eye", shade=0),
                Ellipse((29.6, 24.8), (0.8, 0.8), "glow", shade=0),
            ), (24, 26)),
        ),
        fixed_parts=("shadow",),
    ),
)


# ---------------------------------------------------------------------------
# オーガ: 角の生えた大鬼。大きな腹と太い腕で、トゲ付きのこん棒を持つ。重くて硬い
# ---------------------------------------------------------------------------
OGRE = EnemyDesign(
    key="Ogre",
    name="オーガ",
    title="トゲ付きこん棒の大鬼",
    rig=rig(
        palette={
            "skin": (196, 122, 82), "horn": (236, 226, 200), "cloth": (104, 76, 58), "eye": (255, 214, 60),
            "brow": (60, 34, 30), "tooth": (245, 240, 220), "wood": (112, 72, 42), "metal": (176, 182, 196),
        },
        parts=(
            RigPart("backArm", (Line((15, 22), (11, 33), 5, "skin", shade=1), Ellipse((11, 34), (2.5, 2.5), "skin", shade=1)), (15, 22)),
            RigPart("backLeg", (Poly(((17, 35), (22, 35), (22, 42), (17, 42)), "skin", shade=1), Poly(((16, 41), (22, 41), (22, 44), (16, 44)), "cloth", shade=0)), (19, 35)),
            RigPart("frontLeg", (Poly(((25, 35), (30, 35), (30, 42), (25, 42)), "skin", shade=1), Poly(((25, 41), (32, 41), (32, 44), (25, 44)), "cloth", shade=0)), (27, 35)),
            RigPart("body", (
                Ellipse((24, 27), (11, 10), "skin"),
                Ellipse((26, 30), (6, 5), "skin", shade=0),  # 腹のふくらみ
                Poly(((14, 32), (34, 32), (32, 39), (28, 37), (24, 40), (20, 37), (16, 39)), "cloth"),  # 腰布
                Poly(((14, 31), (34, 31), (34, 33), (14, 33)), "wood", shade=0),  # 腰ひも
            ), (24, 27)),
            RigPart("head", (
                Poly(((20, 9), (16, 2), (18, 1), (23, 8)), "horn", shine=True),
                Poly(((29, 8), (33, 1), (35, 2), (32, 9)), "horn", shine=True),
                Ellipse((26, 12), (7, 6.5), "skin"),
                Poly(((23, 9), (28, 10), (28, 11), (23, 10.5)), "brow", shade=0),  # 怒った眉
                Poly(((29, 10), (32, 9), (32, 10.5), (29, 11)), "brow", shade=0),
                Poly(((25, 11.5), (27, 11.5), (27, 13), (25, 13)), "eye", shade=0),
                Poly(((29.5, 11.5), (31, 11.5), (31, 13), (29.5, 13)), "eye", shade=0),
                Line((26, 16), (32, 16), 1, "brow"),
                Poly(((27, 16), (28, 16), (27.5, 14)), "tooth", shade=0),  # 牙
                Poly(((31, 16), (32, 16), (31.5, 14)), "tooth", shade=0),
            ), (26, 18)),
            RigPart("frontArm", (
                Line((32, 21), (35, 31), 5, "skin", shade=1),
                # トゲ付きこん棒(手から右下の地面へ)
                Line((35, 32), (40, 40), 3, "wood"),
                Ellipse((41.5, 41), (3.5, 3), "wood"),
                Poly(((44, 38), (46.5, 38), (45, 40)), "metal", shade=0),
                Poly(((42, 43), (44, 45), (41, 44.5)), "metal", shade=0),
                Ellipse((35, 31.5), (2.6, 2.6), "skin", shade=1),
            ), (32, 21)),
        ),
        fixed_parts=("backLeg", "frontLeg"),
    ),
)


# ---------------------------------------------------------------------------
# スライム: 青いゼリーのかたまり。跳ねて進み、粘液を吐いて少し先を攻撃する
# ---------------------------------------------------------------------------
SLIME = EnemyDesign(
    key="Slime",
    name="スライム",
    title="粘液を吐く青いゼリー",
    rig=rig(
        palette={
            "goo": (88, 164, 236), "gooDark": (56, 110, 190), "gooLight": (214, 240, 255), "eye": (30, 34, 60),
            "mouth": (40, 52, 110), "shadow": (40, 40, 52),
        },
        parts=(
            RigPart("shadow", (Ellipse((24, 44), (10, 1.5), "shadow", shade=0),), (24, 44)),
            RigPart("body", (
                # 下が平たく、上が丸いしずく形
                Poly(((12, 43), (36, 43), (37, 40), (34, 33), (29, 27), (24, 25), (19, 27), (14, 33), (11, 40)), "goo", shine=True),
                Poly(((14, 41), (34, 41), (33, 43), (15, 43)), "gooDark", shade=0),  # 地面に溜まった部分
                Ellipse((18, 31), (2.5, 1.6), "gooLight", shade=0),  # つや
                Ellipse((16.5, 34), (1, 1), "gooLight", shade=0),
            ), (24, 43)),
            # 目と口は輪郭線でつながらないように、間を2px以上あける
            RigPart("face", (
                Ellipse((24, 33), (1, 1.6), "eye", shade=0),
                Ellipse((31, 33), (1, 1.6), "eye", shade=0),
                Line((26.5, 38), (28.5, 38), 1, "mouth"),
            ), (28, 36)),
        ),
        fixed_parts=("shadow",),
    ),
)


# ---------------------------------------------------------------------------
# グリズリー: 肩の盛り上がった大きな茶色の熊。四つ足で歩き、前足の爪で引っかく
# ---------------------------------------------------------------------------
GRIZZLY = EnemyDesign(
    key="Grizzly",
    name="グリズリー",
    title="爪で引き裂く大熊",
    rig=rig(
        palette={
            "fur": (128, 88, 58), "furBack": (94, 64, 44), "furLight": (170, 128, 88), "muzzle": (196, 160, 118),
            "nose": (36, 28, 30), "eye": (24, 18, 20), "claw": (238, 232, 214),
        },
        parts=(
            # 脚は付け根を太く、足首で細くして、丸い足を付ける(四角のままだと家具に見えるため)
            RigPart("backLegFar", (
                Poly(((11, 31), (17, 31), (16, 38), (15.5, 42), (12, 42), (12, 37)), "furBack", shade=1),
                Ellipse((14, 43), (3, 1.4), "furBack", shade=0),
            ), (14, 32)),
            RigPart("frontLegFar", (
                Poly(((32, 31), (37, 31), (36.5, 42), (33, 42)), "furBack", shade=1),
                Ellipse((35.5, 43), (3, 1.4), "furBack", shade=0),
            ), (34, 32)),
            RigPart("body", (
                Ellipse((23, 31), (14, 8.5), "fur", shine=True),
                Ellipse((29, 25), (8, 6), "fur", shine=True),  # 肩の盛り上がり
                Poly(((12, 35), (34, 35), (32, 39), (14, 39)), "furBack", shade=0),  # 腹
                Ellipse((10, 29), (2, 2), "furLight", shade=0),  # しっぽ
            ), (24, 31)),
            RigPart("backLegNear", (
                Poly(((13, 30), (22, 30), (21, 37), (20, 42), (16, 42), (15, 37)), "fur", shade=1),
                Ellipse((18.5, 43), (3.5, 1.5), "furBack", shade=0),
            ), (18, 32)),
            RigPart("head", (
                Ellipse((35, 23.5), (2.3, 2.3), "fur", shine=True),  # 奥の耳
                Ellipse((39, 28), (7.5, 6.5), "fur", shine=True),
                Ellipse((40.5, 22), (2.3, 2.3), "fur", shine=True),  # 手前の耳
                Ellipse((40.5, 22.3), (1, 1), "furBack", shade=0),
                Ellipse((44.5, 30.5), (3.8, 2.8), "muzzle", shade=0),
                Ellipse((47.3, 29.5), (1.2, 1), "nose", shade=0),
                Poly(((41, 26), (42.5, 26), (42.5, 27.5), (41, 27.5)), "eye", shade=0),
                Line((43, 32.5), (46, 32.5), 1, "nose"),
            ), (35, 30)),
            RigPart("frontLegNear", (
                Poly(((28, 30), (36, 30), (35.5, 37), (35, 42), (30, 42), (29, 37)), "fur", shade=1),
                Ellipse((33, 43), (3.8, 1.5), "furBack", shade=0),
                # 前に突き出た爪
                Poly(((36.5, 42), (39, 42.8), (36.5, 43.4)), "claw", shade=0),
                Poly(((36.5, 43.6), (39, 44.4), (36.5, 45)), "claw", shade=0),
            ), (32, 32)),
        ),
        fixed_parts=("backLegFar", "frontLegFar", "backLegNear", "frontLegNear"),
    ),
)


# ---------------------------------------------------------------------------
# ボス: 角の兜と赤いマントの魔王。紫の光をまとった大剣を掲げる。コマいっぱいに大きく描く
# ---------------------------------------------------------------------------
BOSS = EnemyDesign(
    key="Boss",
    name="ボス",
    title="大剣を掲げる魔王",
    rig=rig(
        palette={
            "armor": (74, 46, 96), "armorLight": (122, 92, 150), "cape": (176, 32, 54), "capeIn": (96, 20, 40),
            "gold": (232, 192, 72), "skin": (184, 176, 198), "eye": (255, 70, 70), "blade": (156, 146, 178),
            "glow": (206, 140, 255), "grip": (60, 40, 50),
        },
        parts=(
            RigPart("cape", (
                Poly(((16, 15), (31, 15), (34, 44), (6, 44), (10, 30)), "cape"),
                Poly(((17, 18), (29, 18), (30, 42), (12, 42), (14, 30)), "capeIn", shade=0),
            ), (24, 15)),
            RigPart("backLeg", (Poly(((18, 34), (23, 34), (23, 44), (17, 44)), "armor", shade=1),), (20, 34)),
            RigPart("frontLeg", (Poly(((25, 34), (30, 34), (31, 44), (25, 44)), "armor", shine=True),), (27, 34)),
            RigPart("body", (
                Poly(((16, 17), (32, 17), (31, 36), (17, 36)), "armor", shine=True),
                Poly(((20, 18), (28, 18), (27, 30), (21, 30)), "armorLight", shade=1),
                Poly(((24, 21), (26.5, 24), (24, 27), (21.5, 24)), "gold", shine=True),  # 胸の紋章
                Poly(((16, 32), (32, 32), (32, 34), (16, 34)), "gold", shade=0),  # 腰帯
                Ellipse((16, 18), (5, 4), "armor", shine=True),  # 奥の肩当て
                Poly(((12, 16), (9, 10), (15, 14)), "gold", shine=True),
            ), (24, 26)),
            RigPart("head", (
                Poly(((19, 8), (13, 0), (12, 3), (17, 10)), "gold", shine=True),  # 角
                Poly(((29, 8), (35, 0), (36, 3), (31, 10)), "gold", shine=True),
                Ellipse((24, 10), (6.5, 6.5), "armor", shine=True),  # 兜
                Poly(((21, 9), (30, 9), (30, 14), (22, 14)), "skin", shade=1),  # 顔の開き
                Poly(((24, 10.5), (26.5, 10.5), (26.5, 12), (24, 12)), "eye", shade=0),
                Poly(((27.5, 10.5), (29.5, 10.5), (29.5, 12), (27.5, 12)), "eye", shade=0),
                Poly(((22, 14), (30, 14), (28, 17), (24, 17)), "armor", shine=True),  # 顎当て
            ), (24, 16)),
            RigPart("frontArm", (
                Ellipse((32, 18), (5, 4), "armor", shine=True),  # 手前の肩当て
                Poly(((34, 15), (38, 9), (36, 16)), "gold", shine=True),
                Line((33, 20), (36, 28), 4, "armor", shade=1),
                # 大剣(手から真上へ。紫の光をまとう)
                Poly(((36, 2), (39, 0), (40, 3), (39.5, 25), (36.5, 25)), "blade", shine=True),
                Line((38, 3), (38, 23), 1, "glow"),
                Poly(((34, 25), (42, 25), (42, 27), (34, 27)), "gold", shine=True),  # つば
                Line((38, 27), (38, 32), 2, "grip"),
                Ellipse((37, 29), (2.2, 2.2), "armorLight", shade=0),
            ), (33, 20)),
        ),
        fixed_parts=("backLeg", "frontLeg", "cape"),
    ),
)


# ---------------------------------------------------------------------------
# アニメ
# ---------------------------------------------------------------------------
def walk(frames: tuple[dict[str, PartPose], ...], bobs: tuple[int, ...], fps: int) -> Animation[RigPose]:
    return Animation(
        name="walk",
        frames=tuple(RigPose(parts=parts, body_dy=bob) for parts, bob in zip(frames, bobs)),
        fps=fps,
        loop=True,
    )


# ゴブリン: 小走り。こん棒を振り下ろす
GOBLIN_WALK = walk(
    (
        {"backLeg": p(0, 0, 18), "frontLeg": p(0, 0, -18), "backArm": p(0, 0, -15), "frontArm": p(0, 0, 8)},
        {},
        {"backLeg": p(0, 0, -18), "frontLeg": p(0, 0, 18), "backArm": p(0, 0, 15), "frontArm": p(0, 0, -6)},
        {},
    ),
    (0, -1, 0, -1),
    8,
)
GOBLIN_ATTACK: Animation[RigPose] = Animation(
    name="attack",
    frames=(
        RigPose(parts={"frontArm": p(-1, 0, -20), "head": p(-1, 0, -4), "body": p(-1)}),
        RigPose(parts={"frontArm": p(-1, 0, -35), "head": p(-1, 0, -6), "body": p(-1)}),
        RigPose(parts={"frontArm": p(0, 0, -5)}),
        RigPose(parts={"frontArm": p(1, 0, 60), "head": p(1, 0, 4), "body": p(1)},
                effects=(Arc((30, 30), 12, 2, -30, 60, "slashEdge"),)),
        RigPose(parts={"frontArm": p(1, 0, 50), "body": p(1)}),
        RigPose(),
    ),
    fps=10,
    loop=False,
    hit_frame=3,
)

# オオカミ: 駆け足。頭を突き出して噛みつく
WOLF_WALK = walk(
    (
        {"backLegNear": p(0, 0, 25), "backLegFar": p(0, 0, -15), "frontLegNear": p(0, 0, -25), "frontLegFar": p(0, 0, 15), "tail": p(0, 0, -10)},
        {"backLegNear": p(0, 0, 8), "frontLegNear": p(0, 0, -8), "head": p(0, -1)},
        {"backLegNear": p(0, 0, -15), "backLegFar": p(0, 0, 25), "frontLegNear": p(0, 0, 15), "frontLegFar": p(0, 0, -25), "tail": p(0, 0, 10)},
        {"backLegFar": p(0, 0, 8), "frontLegFar": p(0, 0, -8), "head": p(0, -1)},
    ),
    (0, -1, 0, -1),
    10,
)
WOLF_ATTACK: Animation[RigPose] = Animation(
    name="attack",
    frames=(
        RigPose(parts={"head": p(-1, -1, -10), "body": p(-1)}),
        RigPose(parts={"head": p(2, 0, 8), "body": p(1)}),
        RigPose(parts={"head": p(3, 1, 15), "body": p(1)},
                effects=(Arc((45, 29), 3, 1, 180, 300, "slash"), Arc((45, 31), 3, 1, 0, 120, "slash"))),
        RigPose(parts={"head": p(1, 0, 5)}),
        RigPose(),
    ),
    fps=10,
    loop=False,
    hit_frame=2,
)

# ドローン: プロペラを傾けながら上下に揺れて飛ぶ。銃を撃つ(反動で少し下がる)
DRONE_FLY = (
    {"rotorLeft": p(0, 0, 15), "rotorRight": p(0, 0, -15)},
    {"rotorLeft": p(0, 0, -10), "rotorRight": p(0, 0, 10)},
    {"rotorLeft": p(0, 0, 15), "rotorRight": p(0, 0, -15)},
    {"rotorLeft": p(0, 0, -10), "rotorRight": p(0, 0, 10)},
)
DRONE_IDLE: Animation[RigPose] = Animation(
    name="idle",
    frames=tuple(RigPose(parts=parts, body_dy=bob) for parts, bob in zip(DRONE_FLY, (0, -1, -1, 0))),
    fps=8,
    loop=True,
)
DRONE_WALK = walk(DRONE_FLY, (0, -1, -1, 0), 10)
DRONE_ATTACK: Animation[RigPose] = Animation(
    name="attack",
    frames=(
        RigPose(parts=DRONE_FLY[0], effects=(sparkle(38, 33, 1.5, "fire"),)),
        RigPose(parts={**DRONE_FLY[1], "body": p(-1)},
                effects=(sparkle(39, 33, 3, "fire"), Line((41, 33), (47, 33), 1, "impact"))),
        RigPose(parts={**DRONE_FLY[2], "body": p(-1)}, effects=(sparkle(39, 33, 1.5, "impact"),)),
        RigPose(parts=DRONE_FLY[3]),
        RigPose(),
    ),
    fps=10,
    loop=False,
    hit_frame=1,
)

# オーガ: 重い足取り。こん棒を振り上げて地面に叩きつける
OGRE_WALK = walk(
    (
        {"backLeg": p(0, 0, 10), "frontLeg": p(0, 0, -10), "backArm": p(0, 0, -8), "frontArm": p(0, 0, 4)},
        {},
        {"backLeg": p(0, 0, -10), "frontLeg": p(0, 0, 10), "backArm": p(0, 0, 8), "frontArm": p(0, 0, -4)},
        {},
    ),
    (0, 1, 0, 1),
    6,
)
OGRE_ATTACK: Animation[RigPose] = Animation(
    name="attack",
    frames=(
        # 腕が真横を通るとこん棒がコマの外に出るので、持ち上げ → 振りかぶり → 振り下ろしの3段で回す
        RigPose(parts={"frontArm": p(-1, 0, -30)}, body_dy=-1),
        RigPose(parts={"frontArm": p(-2, 0, -118), "head": p(-1, 0, -5), "body": p(-1)}, body_dy=-1),
        RigPose(parts={"frontArm": p(-1, 0, -70)}),
        RigPose(parts={"frontArm": p(1, 0, 8), "head": p(1, 0, 4), "body": p(1)}, body_dy=1,
                effects=(sparkle(44, 43, 3, "impact"), sparkle(39, 44, 2, "impact"), sparkle(47, 39, 1.5, "impact"))),
        RigPose(parts={"frontArm": p(1, 0, 8), "body": p(1)}, body_dy=1, effects=(sparkle(45, 42, 1.5, "impact"),)),
        RigPose(),
    ),
    fps=8,
    loop=False,
    hit_frame=3,
)

# スライム: 縮んでから跳ねて進む。体を後ろへ引いてから、粘液の玉を前へ吐く
SLIME_IDLE: Animation[RigPose] = Animation(
    name="idle",
    frames=(RigPose(), RigPose(parts={"face": p(0, 1)}, body_dy=1), RigPose(parts={"face": p(0, 1)}, body_dy=1), RigPose()),
    fps=4,
    loop=True,
)
SLIME_WALK = walk(
    ({"face": p(0, 1)}, {"face": p(0, -1)}, {}, {}),
    (1, -3, -2, 0),
    8,
)
SLIME_ATTACK: Animation[RigPose] = Animation(
    name="attack",
    frames=(
        RigPose(parts={"body": p(-1, 0, -6), "face": p(-2, 1)}, body_dy=1),
        RigPose(parts={"body": p(1, 0, 6), "face": p(2, 0)}, effects=(Ellipse((40, 36), (2.5, 2), "goo", shade=0),)),
        RigPose(parts={"body": p(1, 0, 3), "face": p(1, 0)},
                effects=(Ellipse((45, 37), (2.5, 2), "goo", shade=0), sparkle(46, 37, 2, "gooLight"))),
        RigPose(effects=(sparkle(46, 38, 1.5, "gooLight"),)),
        RigPose(),
    ),
    fps=10,
    loop=False,
    hit_frame=2,
)

# グリズリー: のしのし歩く。前足を振り上げ、爪で引っかく
GRIZZLY_WALK = walk(
    (
        {"backLegNear": p(0, 0, 18), "backLegFar": p(0, 0, -12), "frontLegNear": p(0, 0, -18), "frontLegFar": p(0, 0, 12)},
        {"head": p(0, 1)},
        {"backLegNear": p(0, 0, -12), "backLegFar": p(0, 0, 18), "frontLegNear": p(0, 0, 12), "frontLegFar": p(0, 0, -18)},
        {"head": p(0, 1)},
    ),
    (0, 1, 0, 1),
    7,
)
GRIZZLY_ATTACK: Animation[RigPose] = Animation(
    name="attack",
    frames=(
        RigPose(parts={"frontLegNear": p(0, -2, -50), "head": p(-1, -1, -6), "body": p(-1, 0, -4)}, body_dy=-1),
        RigPose(parts={"frontLegNear": p(0, -3, -100), "head": p(-1, -2, -10), "body": p(-1, 0, -6)}, body_dy=-1),
        RigPose(parts={"frontLegNear": p(1, -1, -20), "head": p(1, 0, 4), "body": p(1)},
                effects=(Line((40, 26), (46, 36), 1, "slash"), Line((42, 25), (47, 33), 1, "slash"), Line((38, 28), (44, 38), 1, "slash"))),
        RigPose(parts={"frontLegNear": p(1, 0, 0), "body": p(1)}, effects=(sparkle(45, 34, 2, "impact"),)),
        RigPose(),
    ),
    fps=9,
    loop=False,
    hit_frame=2,
)

# ボス: マントをなびかせて重く歩く。大剣を掲げて、紫の衝撃波を前へ放つ
# (大剣を振り下ろすと、48px のコマからはみ出して切れるため、掲げたまま魔力を放つ動きにする)
BOSS_WALK = walk(
    (
        {"backLeg": p(0, 0, 8), "frontLeg": p(0, 0, -8), "cape": p(0, 0, -3)},
        {"cape": p(0, 0, -1)},
        {"backLeg": p(0, 0, -8), "frontLeg": p(0, 0, 8), "cape": p(0, 0, 3)},
        {"cape": p(0, 0, 1)},
    ),
    (0, 1, 0, 1),
    6,
)
BOSS_ATTACK: Animation[RigPose] = Animation(
    name="attack",
    frames=(
        RigPose(parts={"frontArm": p(0, -1, -6)}, effects=(sparkle(38, 4, 2, "magic"),)),
        RigPose(parts={"frontArm": p(0, -2, -10), "head": p(0, 0, -3)}, body_dy=-1,
                effects=(sparkle(38, 2, 3, "magicCore"), sparkle(42, 12, 1.5, "magic"), sparkle(34, 8, 1.5, "magic"))),
        RigPose(parts={"frontArm": p(1, 0, 5)}),
        RigPose(parts={"frontArm": p(1, 1, 10), "body": p(1)}, body_dy=1,
                effects=(Arc((34, 30), 13, 3, -60, 60, "magic"), Arc((34, 30), 10, 1.5, -50, 50, "magicCore"))),
        RigPose(parts={"frontArm": p(1, 1, 10), "body": p(1)}, body_dy=1, effects=(Arc((34, 30), 15, 1.5, -40, 40, "magic"),)),
        RigPose(),
    ),
    fps=8,
    loop=False,
    hit_frame=3,
)


ENEMIES: list[EnemyDesign] = [
    replace(GOBLIN, idle=breathing({"head": p(0, 1)}), walk=GOBLIN_WALK, attack=GOBLIN_ATTACK, death=DEATH),
    replace(WOLF, idle=breathing({"tail": p(0, 0, 8)}), walk=WOLF_WALK, attack=WOLF_ATTACK, death=DEATH),
    replace(SLIME, idle=SLIME_IDLE, walk=SLIME_WALK, attack=SLIME_ATTACK, death=DEATH),
    replace(DRONE, idle=DRONE_IDLE, walk=DRONE_WALK, attack=DRONE_ATTACK, death=DEATH),
    replace(OGRE, idle=breathing(), walk=OGRE_WALK, attack=OGRE_ATTACK, death=DEATH),
    replace(GRIZZLY, idle=breathing({"head": p(0, 1)}), walk=GRIZZLY_WALK, attack=GRIZZLY_ATTACK, death=DEATH),
    replace(BOSS, idle=breathing({"cape": p(0, 0, 2)}), walk=BOSS_WALK, attack=BOSS_ATTACK, death=DEATH, scale=1.4),
]
