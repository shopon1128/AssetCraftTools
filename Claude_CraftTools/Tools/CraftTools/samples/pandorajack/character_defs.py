"""実例: PandoraJack の4人のプレイヤーキャラクター(固定キャスト).

出典: PandoraJack の Tools/AssetGen/character/character_spec.py・cloth_spec.py(2026-10-07 移植)。
1台のキーボードで交代して遊ぶので、**手番の人がひと目で分かる**ことを優先し、キトン(服)の色を4人で大きく変える。
髪型も全員違うものにする。体格は1つずつ選んで形に焼き込み、ボーンは4人で共有する(1つのアニメーションを4人で使う)。

素体の寸法は既定値(character/body_spec.py の BASE。PandoraJack で調整した値)のまま。

書き出し(動作確認):
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py -- \
        --defs Tools/CraftTools/samples/pandorajack/character_defs.py --out <一時フォルダ> --preview <一時フォルダ>
"""

from __future__ import annotations

from character_api import (
    DEFAULT_BUILDS,
    DEFAULT_FACE_TYPES,
    DEFAULT_HAIR_STYLES,
    Character,
    Cloth,
    ClothType,
    CoversThighs,
    CoversTorso,
)
from garments import KITON_SLOTS, build_kiton

MODE = "fixed"

BODY: dict[str, float] = {}  # 既定値のまま
BUILDS = DEFAULT_BUILDS
FACE_TYPES = DEFAULT_FACE_TYPES
HAIR_STYLES = DEFAULT_HAIR_STYLES

# 白い帯(たすき)の色。4人共通
SASH_COLOR = (0.93, 0.89, 0.80)

CLOTH_TYPES: dict[str, ClothType] = {
    "kiton": ClothType(
        build=build_kiton,
        label="キトン(古代ギリシャ風)",
        # 材質スロットは garments.py が持つ(組み立て関数の材質番号と並びを1か所で決めるため)
        slots=KITON_SLOTS,
        # 座ったときに体が突き抜けないか: 胴(衣・たすき・帯)と、左右の腿の裾
        rules=(CoversTorso(("Tunic", "Sash", "Belt")), CoversThighs(("Skirt_L", "Skirt_R"))),
        defaults={
            # --- 胴(キトン) ---
            "tunic_thickness": 0.020,  # 胴からの厚み(m)
            "tunic_bottom": -0.030,  # 胴の裾。腰の底からの差(m)。負で下に伸びる
            "tunic_top": 0.97,  # 襟。胴の高さに対する割合
            "tunic_flare": 1.06,  # 裾の広がり(倍率)
            "collar_rise": 0.020,  # 襟の立ち上がり(m)
            # --- 腿の裾 ---
            "skirt_thickness": 0.022,  # 腿からの厚み(m)
            "skirt_bottom": 0.45,  # 裾の下端。膝(0)〜股(1)の割合。小さいほど長い
            "skirt_flare": 1.18,  # 裾の広がり(倍率)
            # --- 袖 ---
            "sleeve_thickness": 0.016,  # 腕からの厚み(m)
            "sleeve_end": 0.20,  # 袖口。腕の長さに対する割合(0が肩、1が指先)
            "cuff_flare": 1.20,  # 袖口の広がり(倍率)
            # --- たすき(左肩から右腰へ斜めに掛ける帯) ---
            "sash_center": 0.60,  # 帯の中心の高さ(胴の高さに対する割合)
            "sash_tilt": 0.30,  # 左右での高さの差(胴の高さに対する割合)。正で左肩が上
            "sash_width": 0.16,  # 帯の幅(胴の高さに対する割合)
            "sash_thickness": 0.034,  # 胴からの厚み(m)。キトンより外に出す
            # --- 帯(腰に巻く金の紐) ---
            "belt_center": 0.30,  # 帯の高さ(胴の高さに対する割合)
            "belt_width": 0.045,  # 帯の幅(胴の高さに対する割合)
            "belt_thickness": 0.030,  # 胴からの厚み(m)
            # --- サンダル ---
            "sandal_thickness": 0.010,  # 足と脛からの厚み(m)
            "sandal_top": 0.40,  # 履き口。足首〜膝を1とした割合(紐を巻き上げた高さ)
            "sandal_flare": 1.06,
        },
    ),
}

CLOTHES: dict[str, Cloth] = {
    "Kiton": Cloth("kiton", label="キトン"),
}

# 色は sRGB(0〜1)。肌は顔テクスチャと胴で色が一致しないと境目が見えるので、どちらも画像に焼き込む(書き出し側)
CHARACTERS: dict[str, Character] = {
    # 赤。精悍な顔に七三分け。筋肉質
    "P1": Character(build="Muscular", face="F09", hair="H02", cloth="Kiton", label="赤", colors={
        "skin": (0.93, 0.76, 0.62), "iris": (0.42, 0.26, 0.14), "hair": (0.20, 0.13, 0.09),
        "fabric": (0.62, 0.11, 0.12), "sash": SASH_COLOR}),
    # 青。若い顔にポニーテール。標準体型
    "P2": Character(build=None, face="F05", hair="H04", cloth="Kiton", label="青", colors={
        "skin": (0.98, 0.85, 0.74), "iris": (0.20, 0.42, 0.72), "hair": (0.86, 0.70, 0.38),
        "fabric": (0.13, 0.27, 0.60), "sash": SASH_COLOR}),
    # 緑。鋭い目に無造作な髪。細身(痩せ型の Gaunt は腿が細すぎて座面から浮く)
    "P3": Character(build="Slim", face="F02", hair="H03", cloth="Kiton", label="緑", colors={
        "skin": (0.80, 0.60, 0.45), "iris": (0.72, 0.52, 0.16), "hair": (0.08, 0.08, 0.10),
        "fabric": (0.12, 0.45, 0.28), "sash": SASH_COLOR}),
    # 紫。穏やかな顔にボブ。標準体型
    "P4": Character(build=None, face="F03", hair="H05", cloth="Kiton", label="紫", colors={
        "skin": (0.96, 0.80, 0.68), "iris": (0.25, 0.52, 0.30), "hair": (0.55, 0.20, 0.10),
        "fabric": (0.42, 0.18, 0.55), "sash": SASH_COLOR}),
}
