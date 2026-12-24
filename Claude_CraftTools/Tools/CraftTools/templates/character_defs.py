"""このプロジェクトの人型キャラクターの定義.

置き場所: Tools/CraftData/character_defs.py(ひな形は Tools/CraftTools/templates/character_defs.py)。
服の組み立て関数は同じフォルダの garments.py に書く(手本: Tools/CraftTools/samples/*/garments.py をコピーして直す)。
共有の材質(サンダルの革・金具など)と大きさの基準は、同じフォルダの project_defs.py に書く(ここに MATERIALS を書くと止まる)。
形の検証(数秒):  Tools/CraftTools/.venv/bin/python Tools/CraftTools/character/check.py
書き出し:        sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py

方式(MODE):
    "fixed"    … 固定キャスト。人物ごとに体格・顔・髪型・服・色を1つ選んで焼き込む(1人 = 1 FBX)
    "variants" … 体格可変。体格はシェイプキー、髪型と服は別メッシュにして1つの FBX に全部入れ、Unity で組み合わせる

見た目の方針:
    (頭身・全高・デフォルメの度合い・色の方針。例: 「3.65頭身・全高 1.70m。4人を服の色で見分ける」)

座標の約束: Z が上 / -Y が正面 / 単位メートル / 足元が原点。キャラクターの左は +X。
書き方の手本: Tools/CraftTools/samples/pandorajack(fixed)・soldusk(variants)の character_defs.py と garments.py
"""

from __future__ import annotations

# import は character_api からだけにする(ツールの更新で中のファイル構成が変わっても壊れないように)
from character_api import (  # noqa: F401
    DEFAULT_BUILDS,
    DEFAULT_FACE_TYPES,
    DEFAULT_HAIR_SEALED,
    DEFAULT_HAIR_STYLES,
    Character,
    Cloth,
    ClothType,
    ColorSlot,
    CoversThighs,
    CoversTorso,
    HemContainsLegs,
    Roster,
    SharedSlot,
)

# from garments import build_xxx  # 服の組み立て関数(garments.py)

MODE = "fixed"

# 素体の寸法(既定値 DEFAULT_BODY からの差分)。全高・頭身・脚の長さなど
BODY: dict[str, float] = {}

# 体格バリアント・顔タイプ・髪型。既定から選ぶか、差分で新しく作る
BUILDS = DEFAULT_BUILDS
FACE_TYPES = DEFAULT_FACE_TYPES
HAIR_STYLES = DEFAULT_HAIR_STYLES

# 服の型(組み立て関数・寸法の既定値・材質スロット・覆いの規則)
CLOTH_TYPES: dict[str, ClothType] = {}

# 服(型 + 差分)
CLOTHES: dict[str, Cloth] = {}

# MODE="fixed": 人物。キーが FBX のファイル名になる(英字で始まる英数字と _)。色は sRGB の 0〜1
CHARACTERS: dict[str, Character] = {}

# MODE="variants": 1つの FBX に入れるもの
# ROSTER = Roster(name="...", faces=..., hairs=..., clothes=..., builds=..., colors={...})
