"""実例: SOLDUSK の隊員(体格可変).

出典: SOLDUSK の Tools/ModelGen/body_spec.py・cloth_spec.py・build_soldier.py(2026-10-07 移植)。
隊員は全員同じ素体で、体格(太い・痩せ・筋肉質・肩幅・頭の大きさ)を**シェイプキー**に、髪型と服を**別メッシュ**にして
1つの FBX(Soldier.fbx)に入れる。Unity 側で隊員ごとに体格の重み・髪型・服・顔テクスチャを選んで組み合わせる。

身長差はここでは作らない。シェイプキーで背を伸ばすとボーンが付いてこないため、身長は Unity 側の Transform の均一スケール
(0.90〜1.12)で付ける。頭の大きさ(SmallHead / LargeHead)が頭身の軸になる(キャラクターモデル設計.md)。

色: 元の SOLDUSK は肌・髪・服を白で書き出し、Unity のシェーダーとマテリアルの色で塗っていた。ここでは ROSTER.colors の
既定の色を焼き込み、マスク画像も一緒に出す(標準の URP Lit でそのまま見え、後からシェーダーで色を変えられる)。
**既定の色は元のコードに値が無かったので、元のプレビュー用の色を仮に入れた。**

書き出し(動作確認):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py -- \
        --defs Tools/CraftTools/samples/soldusk/character_defs.py --out <一時フォルダ> --preview <一時フォルダ>
"""

from __future__ import annotations

from character_api import (
    DEFAULT_BUILDS,
    DEFAULT_FACE_TYPES,
    DEFAULT_HAIR_SEALED,
    DEFAULT_HAIR_STYLES,
    Cloth,
    ClothType,
    CoversTorso,
    HemContainsLegs,
    Roster,
)
from garments import MILITARY_SLOTS, build_military

MODE = "variants"

# 素体の寸法(既定値からの差分)。3.4頭身・全高 1.60m
BODY: dict[str, float] = {
    "total_height": 1.60,
    "head_ratio": 3.4,
    "leg_ratio": 0.30,  # 股下は全高の 30%。人間の比率(0.40〜0.45)に近づけると脚だけ「ちゃんとして」不気味になる
    "neck_ratio": 0.20,
    "arm_length": 0.30,
    "head_width": 0.90,
    "head_depth": 0.85,
    "shoulder_width": 1.42,
    "torso_depth": 0.66,
    "hip_ratio": 0.80,
    "arm_thickness": 0.32,
    "leg_thickness": 0.38,
    "foot_length": 0.60,  # 0.78 では全高の 20.6%(実寸 33cm)もあり、ヒレのように見えた
    "foot_width": 1.24,
}

# 体格。既定のうち Slim(PandoraJack で追加)以外の7種。全部シェイプキーになる
BUILDS = {key: DEFAULT_BUILDS[key] for key in
          ("Heavy", "Gaunt", "Muscular", "BroadShoulder", "NarrowShoulder", "SmallHead", "LargeHead")}
FACE_TYPES = DEFAULT_FACE_TYPES
HAIR_STYLES = DEFAULT_HAIR_STYLES

CLOTH_TYPES: dict[str, ClothType] = {
    "military": ClothType(
        build=build_military,
        label="軍服",
        # 材質スロット(生地・革)は garments.py が持つ(組み立て関数の材質番号と並びを1か所で決めるため)
        slots=MILITARY_SLOTS,
        # どの体格でも、胴が上着を突き抜けないか / 腰より下に垂れた裾の中に脚が収まっているか
        rules=(CoversTorso(("Jacket",)), HemContainsLegs("Jacket")),
        defaults={
            # --- 上着 ---
            "jacket_thickness": 0.020,  # 胴からの厚み(m)
            "jacket_bottom": -0.06,  # 裾。腰の底からの差(m)。負で下に伸びる
            "jacket_top": 0.97,  # 襟。胴の高さに対する割合
            "jacket_flare": 1.05,  # 裾の広がり(倍率)
            "collar_rise": 0.035,  # 襟の立ち上がり(m)
            # --- 袖 ---
            "sleeve_thickness": 0.014,  # 腕からの厚み(m)
            "sleeve_end": 0.62,  # 袖口。腕の長さに対する割合(0が肩、1が指先)
            "cuff_flare": 1.18,  # 袖口の広がり(倍率)
            # --- ズボン ---
            "trouser_thickness": 0.016,  # 脚からの厚み(m)
            "trouser_top": 0.10,  # 腰側の上端。胴の高さに対する割合
            "trouser_bottom": 0.30,  # 裾。足首からの高さ(足首〜膝を1とした割合)
            "trouser_flare": 1.10,  # 裾の広がり(倍率)
            # --- ブーツ ---
            "boot_thickness": 0.012,  # 足と脛からの厚み(m)
            "boot_top": 0.34,  # 履き口。足首〜膝を1とした割合
            "boot_flare": 1.14,  # 履き口の広がり(倍率)
        },
    ),
}

# 服は兵種で決まる(どの兵種がどの服を着るかは Unity 側の兵種の表で決め、ここは「形の一覧」に徹する)
CLOTHES: dict[str, Cloth] = {
    "C01": Cloth("military", label="標準軍服"),
    # 外套。**裾は太ももの付け根で止める(腰丈)。** 膝丈にすると裾は腰(Hips)に追従させるしかなく、
    # 歩いて脚が前後に振れたときに脚が裾を突き抜ける。長さで差が出せないぶん、袖・襟・裾の広がりで区別する
    "C02": Cloth("military", label="外套", params={
        "jacket_thickness": 0.026, "jacket_bottom": -0.11, "jacket_flare": 1.14, "collar_rise": 0.060,
        "sleeve_thickness": 0.020, "sleeve_end": 0.80, "cuff_flare": 1.26,
    }),
    # 重装。厚手で膨らんだ上着、太いズボン、高いブーツ
    "C03": Cloth("military", label="重装", params={
        "jacket_thickness": 0.036, "jacket_flare": 1.08, "collar_rise": 0.045,
        "sleeve_thickness": 0.028, "sleeve_end": 0.70, "cuff_flare": 1.12,
        "trouser_thickness": 0.028, "trouser_flare": 1.04,
        "boot_thickness": 0.020, "boot_top": 0.58, "boot_flare": 1.10,
    }),
}

ROSTER = Roster(
    name="Soldier",
    label="隊員",
    faces=tuple(FACE_TYPES),
    # 封印中の髪型(アフロ・坊主・オールバック。形が髪に見えなかった)は入れない
    hairs=tuple(key for key in HAIR_STYLES if key not in DEFAULT_HAIR_SEALED),
    clothes=tuple(CLOTHES),
    builds=tuple(BUILDS),
    # 焼き込む既定の色(sRGB)。元のプレビュー用の色を仮に入れたもの
    colors={
        "skin": (0.95, 0.80, 0.70),
        "iris": (0.30, 0.22, 0.15),
        "hair": (0.16, 0.12, 0.10),
        "fabric": (0.34, 0.36, 0.30),
        "leather": (0.16, 0.13, 0.11),
    },
)
