"""実例: Gohassha の人物6人(固定キャスト)。プレイヤーのガンジー・発射台の宇宙飛行士・見物客4人.

出典: Gohassha の Tools/CraftData/(2026-12-01 取り込み)。このツールを最初に使った作品。
既定の部品では作れない人物の手本: 頭頂の形(crown_rise・crown_taper)・髪なし(hair=None)・頭の部品(head_parts。眼鏡・口ひげ・白髪)・
頭の別メッシュ(separate_head。一人称で自分の頭を隠す)・表情の差分(expressions)・親指(thumbs)。
同じフォルダの anim_defs.py などが、この人物のモーションの手本(craft-character の SKILL.md「モーションを作る」)。
ファイルの冒頭の「置き場所」などの説明は Gohassha での書き方のまま(手本ではフォルダが samples/gohassha になる)。

書き出し(動作確認。モーションは部屋の FBX を読むので、モデル → 人物 → モーションの順):
    O=<一時フォルダ>
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/model/build.py -- \
        --defs Tools/CraftTools/samples/gohassha/model_defs.py --out $O/models --preview $O/preview
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py -- \
        --defs Tools/CraftTools/samples/gohassha/character_defs.py --out $O/models/Characters --preview $O/preview
    sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/anim_build.py -- \
        --defs Tools/CraftTools/samples/gohassha/anim_defs.py --character-defs Tools/CraftTools/samples/gohassha/character_defs.py \
        --room-dir $O/models --out $O/models/Characters --preview $O/preview/anim
    (astronaut_anim_defs.py・civilian_anim_defs.py も --defs だけ替えて同じ)

以下は Gohassha での元の説明:
置き場所: Tools/CraftData/character_defs.py(ひな形は Tools/CraftTools/templates/character_defs.py)。
服の組み立て関数は同じフォルダの garments.py に書く。
形の検証(数秒):  Tools/CraftTools/.venv/bin/python Tools/CraftTools/character/check.py
書き出し:        sh Tools/CraftTools/blender/run.sh Tools/CraftTools/character/build.py

方式(MODE):
    "fixed" … 固定キャスト。名前のある人物を1人 = 1 FBX で作る

見た目の方針:
    素体は既定値(3.65頭身・全高 1.70m)。2026-11-07 時点で頭身・大きさの基準は未定なので仮。
    ガンジーは頭頂を盛り上げる(crown_rise)ぶん、実際の全高が約 1.77m になる。
    ガンジー: 痩せ型(Gaunt)。禿げ頭に側頭部と後頭部だけ残る白髪、丸い金縁の眼鏡、白い口ひげ、大きな耳、
    褐色の肌。白い腰布(ドーティ)と、首に巻いて左肩から斜めに垂らす白い肩掛け。参考: 参考画像/ガンジー/
    宇宙飛行士: 白い宇宙服に赤の差し色(ロケットと同じ赤)。顔ごと覆う丸いヘルメットに不透明な金色のバイザー、
    灰色の手袋・ブーツ・背中の生命維持装置。服の色は部位ごとに材質を分けてあり、Unity の PartColorizer で塗り替えられる。
    素体の寸法(BODY)は全員共通なので、ガンジーの高い頭頂もヘルメットの中に入っている(ヘルメットの大きさは頭に合わせて決まる)

座標の約束: Z が上 / -Y が正面 / 単位メートル / 足元が原点。キャラクターの左は +X。
書き方の手本: Tools/CraftTools/samples/pandorajack(fixed)の character_defs.py と garments.py
"""

from __future__ import annotations

# import は character_api からだけにする(ツールの更新で中のファイル構成が変わっても壊れないように)
from character_api import (
    DEFAULT_BUILDS,
    DEFAULT_FACE_TYPES,
    DEFAULT_HAIR_STYLES,
    Character,
    Cloth,
    ClothType,
    CoversThighs,
    CoversTorso,
    Expression,
)
from garments import (
    ASTRONAUT_SLOTS,
    BUSINESS_SLOTS,
    CIVILIAN_SLOTS,
    GANDHI_HEAD_SLOTS,
    GANDHI_SLOTS,
    HARDHAT_SLOTS,
    build_astronaut,
    build_business,
    build_civilian,
    build_gandhi,
    build_gandhi_head,
    build_hardhat,
)

MODE = "fixed"

# 素体の寸法(既定値 DEFAULT_BODY からの差分)。
# 頭頂を高く尖り気味にする(禿げ頭のガンジーに合わせる)。全高は頭頂のぶんだけ伸びる(関節・ボーンは動かない)
BODY: dict[str, float] = {
    "crown_rise": 0.14,
    "crown_taper": 0.35,
}

BUILDS = DEFAULT_BUILDS

# ガンジーの顔。穏やか(F03)をもとに、目を小さくまぶたを重くして(眼鏡の奥の老人の目)、頬をこけさせ、鼻と目の下に影を足す。
# 眉は白い立体(garments.py の _brow)で付けるので、テクスチャの眉は細くして立体の眉の下に隠す
# (テクスチャの眉の色は茶色で固定され、定義から変えられないため)
GANDHI_FACE: dict[str, float] = {
    **DEFAULT_FACE_TYPES["F03"],
    # 目と眉の位置は基準と同じ値。眼鏡と立体の眉の位置合わせ(CLOTH_TYPES)がここを読むので、差分でなくても明示する
    "eye_x": 0.172,
    "eye_z": 0.425,
    "brow_x": 0.174,
    "brow_hw": 0.102,
    "eye_hh": 0.085,
    "eye_hw": 0.100,
    "eye_drop": 0.26,
    "eye_tilt_deg": -7.0,
    "highlight_r": 0.22,
    "brow_z": 0.625,
    "brow_thick": 0.010,
    "brow_tilt": -0.020,
    "mouth_hw": 0.070,
    "mouth_curve": 0.032,
    "blush_strength": 0.0,
    "nose_strength": 0.55,
    "eyebag_strength": 0.35,
    "hollow_strength": 0.30,
}
FACE_TYPES = dict(DEFAULT_FACE_TYPES, F11=GANDHI_FACE)

# 髪型は既定のまま(一般人が使う)。ツールの髪は「頭を覆う殻」で、禿げ頭に側頭部だけ白髪が残る形(馬蹄形)は作れないため、
# ガンジーは髪なし(hair=None)にして、白髪は服の部品(garments.py の _hair_roll)で作る
HAIR_STYLES = DEFAULT_HAIR_STYLES

CLOTH_TYPES: dict[str, ClothType] = {
    "gandhi": ClothType(
        build=build_gandhi,
        label="ガンジー(腰布・肩掛け)",
        # 材質スロットは garments.py が持つ(組み立て関数の材質番号と並びを1か所で決めるため)
        slots=GANDHI_SLOTS,
        # 胴(腰布・肩掛け)と、左右の腿の腰布が体を覆っているか
        rules=(CoversTorso(("Dhoti", "Mantle", "Drape")), CoversThighs(("Wrap_L", "Wrap_R"))),
        defaults={
            # --- 腰布(胴の部分) ---
            "dhoti_thickness": 0.022,   # 胴からの厚み(m)
            "dhoti_bottom": -0.030,     # 下端。腰の底からの差(m)。負で下に伸びる
            "dhoti_top": 0.30,          # 上端。胴の高さに対する割合
            "dhoti_flare": 1.04,        # 下端の広がり(倍率)
            # --- 腰布(腿の部分) ---
            "wrap_thickness": 0.024,    # 腿からの厚み(m)
            "wrap_bottom": 0.0,         # 裾。膝(0)〜股(1)の割合
            "wrap_flare": 1.15,         # 裾の広がり(倍率)
            # --- 肩掛け: 首回りに巻いた部分 ---
            "mantle_center": 0.90,      # 中心の高さ(胴の高さに対する割合)
            "mantle_width": 0.16,       # 幅(胴の高さに対する割合)
            "mantle_thickness": 0.050,  # 胴からの厚み(m)。斜めの部分より外に出す
            # --- 肩掛け: 左肩から右の腰へ垂らした部分 ---
            "drape_center": 0.52,       # 中心の高さ(胴の高さに対する割合)
            "drape_tilt": 0.62,         # 左右の高さの差(胴の高さに対する割合)。正で左肩が上
            "drape_width": 0.26,        # 幅(胴の高さに対する割合)
            "drape_thickness": 0.038,   # 胴からの厚み(m)。腰布より外、首回りより内
            # --- 肩掛け: 左の二の腕に掛かった端 ---
            "sleeve_thickness": 0.016,  # 腕からの厚み(m)
            "sleeve_end": 0.16,         # 端。腕の長さに対する割合(0 が肩、1 が指先)
            "sleeve_flare": 1.15,       # 端の広がり(倍率)
        },
    ),
    # 頭の部品。体の服とは別のメッシュ(HeadParts)にして、一人称のカメラからレイヤーで隠せるようにする
    "gandhi_head": ClothType(
        build=build_gandhi_head,
        label="ガンジーの頭の部品(白髪・眉・口ひげ・鼻・丸眼鏡・耳)",
        slots=GANDHI_HEAD_SLOTS,
        # 体を覆う服ではないので、覆いの規則は無い
        rules=(),
        defaults={
            # --- 白髪(側頭部から後頭部を回る房) ---
            "hair_side_t": 0.60,        # 横での高さ(頭の高さに対する割合。0 があご先)
            "hair_back_t": 0.48,        # 後ろでの高さ
            "hair_reach": 0.45,         # こめかみ側の端を真横からどれだけ前へ出すか(ラジアン)
            "hair_end": 0.15,           # 両端のすぼめる範囲(道筋の長さに対する割合)
            "hair_side_puff": 0.045,    # 横での張り出しの半径(m)。ふさふさ感
            "hair_back_puff": 0.015,    # 後ろでの張り出しの半径(m)。太いと横から見て後ろへ棒が突き出て見えた
            "hair_side_height": 0.055,  # 横での上下の半径(m)
            "hair_back_height": 0.028,  # 後ろでの上下の半径(m)
            "hair_out": 0.45,           # 房の中心を頭の表面からどれだけ外に置くか(張り出しの半径に対する割合)
            "strand_min": 0.006,        # 房の両端の最小の半径(m)。0 にすると面がつぶれる
            # --- 眉(白い立体)。横位置は頭の幅、高さは頭の高さに対する割合(顔テクスチャと同じ座標) ---
            "brow_x": GANDHI_FACE["brow_x"],
            "brow_hw": GANDHI_FACE["brow_hw"],
            "brow_t": GANDHI_FACE["brow_z"],
            "brow_arch": 0.012,         # 眉山の高さ
            "brow_droop": 0.030,        # 目尻側を下げる量
            "brow_inner_lift": 0.0,     # 眉頭を上げる量。正で困り眉、負で怒り眉(表情 GANDHI_EXPRESSIONS の差分で使う)
            "brow_height": 0.026,       # 上下の半径(頭の高さに対する割合)
            "brow_depth": 0.010,        # 前後の半径(m)
            # --- 口ひげ ---
            "mustache_t": 0.258,        # 中央の高さ(顔テクスチャの口 0.205 と鼻 0.318 のあいだ)
            "mustache_hw": 0.105,       # 半幅(頭の幅に対する割合)
            "mustache_droop": 0.040,    # 両端を下げる量
            "mustache_height": 0.036,   # 中央の上下の半径(頭の高さに対する割合)
            "mustache_depth": 0.016,    # 中央の前後の半径(m)
            # --- 鼻(長く、先端と小鼻が下で張り出す) ---
            "nose_top_t": 0.44,         # 根元の高さ(目の高さ 0.425 の少し上)
            "nose_bottom_t": 0.285,     # 下端の高さ。口ひげ(中央の上端 約 0.294)に少し重ねる
            "nose_out": 0.055,          # 顔の表面からの張り出し(m。いちばん出る段で)。3.4cm では横から見えなかった
            "nose_width": 0.028,        # 半幅(m。小鼻の段で)
            "nose_embed": 0.008,        # 断面の奥側を顔の表面より内に入れる量(m)
            # --- 丸眼鏡。中心は顔テクスチャの目に合わせる ---
            "glasses_x": GANDHI_FACE["eye_x"],
            "glasses_t": GANDHI_FACE["eye_z"],
            "glasses_radius": 0.135,    # 縁の半径(頭の高さに対する割合)
            "glasses_wire": 0.0045,     # 針金の太さ(半径・m)
            "glasses_gap": 0.012,       # 顔のいちばん手前からどれだけ浮かせるか(m)
            "bridge_lift": 0.35,        # ブリッジを縁のどこから出すか(真横から上へのラジアン)
            "temple_start": -0.80,      # つるが頭に沿い始める角度(-π/2 が正面、0 が真横)
            "temple_end": -0.10,        # つるの終わり。耳の手前
            # --- 耳(大きく横に張り出す) ---
            "ear_t": 0.40,              # 中心の高さ(頭の高さに対する割合)
            "ear_back": 0.10,           # 真横からどれだけ後ろへずらすか(頭の奥行きの半径に対する割合)
            "ear_depth": 0.100,         # 前後の半径(頭の高さに対する割合)
            "ear_height": 0.150,        # 上下の半径(頭の高さに対する割合)
            "ear_out": 0.050,           # 頭からの張り出し(m)
        },
    ),
}

CLOTH_TYPES["astronaut"] = ClothType(
    build=build_astronaut,
    label="宇宙服(ヘルメット・バイザー・手袋・ブーツ・背中の装置)",
    slots=ASTRONAUT_SLOTS,
    rules=(CoversTorso(("Suit",)),),
    defaults={
        # --- 胴 ---
        "suit_thickness": 0.035,    # 胴からの厚み(m)。宇宙服らしく膨らませる
        "suit_bottom": -0.02,       # 裾。腰の底からの差(m)。負で下に伸びる。-0.06 ではスカートに見えた
        "suit_top": 1.0,            # 上端。胴の高さに対する割合(1 で肩の上。下げると肩の上が服から出る)
        "suit_flare": 1.0,          # 裾の広がり(倍率)。広げるとスカートに見える
        "collar_rise": 0.02,        # 襟の立ち上がり(m)。ヘルメットの開口部もこの高さ
        "collar_ratio": 0.72,       # 襟の大きさ(肩の上の断面に対する倍率)
        # --- 袖・手袋 ---
        "sleeve_thickness": 0.026,  # 腕からの厚み(m)
        "glove_cuff_len": 0.07,     # 手袋の袖口の長さ(m)。袖の端はこの中ほどで止める
        "glove_cuff_extra": 0.014,  # 手袋の袖口を袖より外に出す量(m)
        "glove_thickness": 0.016,   # 手首から先の厚み(m)
        "glove_reach": 0.035,       # 手の端より先へ伸ばす量(m)。素体の指先の丸み(約 2.9cm)より長くする
        "glove_tip": 0.020,         # 指先を丸めて伸ばす量(m)
        # --- ズボン・ブーツ ---
        "trouser_thickness": 0.040,  # 脚からの厚み(m)。細いと胴の服の裾だけが広がってスカートに見えた
        "trouser_waist_thickness": 0.010,  # 上端(服の裾の中に入る段)の厚み(m)
        "trouser_top": 0.10,        # 腰側の上端。胴の高さに対する割合(服の裾の中に入れる)
        "trouser_bottom": 0.35,     # 裾。足首〜膝を1とした割合(ブーツの中に入れる)
        "boot_thickness": 0.020,    # 足とズボンからの厚み(m)
        "boot_top": 0.55,           # 履き口。足首〜膝を1とした割合。裾(trouser_bottom)より上にする
        "boot_flare": 1.10,         # 履き口の広がり(倍率)
        "boot_lip_gap": 0.006,      # 履き口の内側の折り返しとズボンのあいだの隙間(m)
        "boot_lip_depth": 0.03,     # 折り返しを沈める深さ(m)
        # --- 腕と腿の帯(差し色) ---
        "stripe_thickness": 0.008,  # 袖・ズボンからの厚み(m)
        "stripe_width": 0.22,       # 幅(二の腕・腿の長さに対する割合)
        "arm_stripe_start": 0.30,   # 二の腕の帯の位置(肩 0 〜 肘 1)
        "leg_stripe_start": 0.40,   # 腿の帯の位置(膝 0 〜 股 1)
        # --- 背中の装置・胸の操作盤 ---
        "pack_bottom": 0.30,        # 背中の装置の下端(胴の高さに対する割合)
        "pack_top": 0.95,           # 上端
        "pack_width": 0.62,         # 幅(肩幅に対する割合)
        "pack_depth": 0.16,         # 厚み(m)
        "panel_bottom": 0.55,       # 胸の操作盤の下端(胴の高さに対する割合)
        "panel_top": 0.76,          # 上端
        "panel_width": 0.42,        # 幅(肩幅に対する割合)
        "panel_depth": 0.06,        # 厚み(m)
        "box_embed": 0.012,         # 箱の奥側を服に埋める量(m)
        "box_bevel": 0.02,          # 箱の上下の縁を丸める高さ(m)
        "box_bevel_scale": 0.85,    # 縁の段の大きさ(倍率)
        # --- ヘルメット ---
        "helmet_center": 0.50,      # 球の中心の高さ(あご先 0 〜 頭頂 1)
        "helmet_gap": 0.03,         # 頭の表面からの隙間(m)
        "neck_ring_width": 0.018,   # 首のリングの太さ(水平の半径・m)
        "neck_ring_height": 0.022,  # 首のリングの太さ(上下の半径・m)
        "seal_below": 0.03,         # 首を覆う筒を襟の中へ入れる深さ(m)
        "seal_above": 0.06,         # 首を覆う筒をヘルメットの中へ入れる高さ(m)
        # --- バイザー(仰角・幅はヘルメットの球に対する角度・ラジアン) ---
        "visor_elevation": -0.06,   # 中心の高さ。顔テクスチャの目(あご先から 0.425)が球の中心より下にあるので少し下げる
        "visor_half_width": 0.85,   # 左右の半幅
        "visor_half_height": 0.50,  # 上下の半幅
        "visor_roundness": 3.0,     # 角の丸み(2.0 で楕円、大きいほど四角)
        "visor_out": 0.010,         # ヘルメットの表面から外へ出す量(m)
        "visor_in": 0.006,          # ヘルメットの殻の中へ埋める量(m)
    },
)

# --- 一般人の私服(発射場の見物客など、背景に立たせる人物) ---
# 袖・ズボンの長さを寸法で変えて、T シャツ・作業着・背広を同じ作りで作る(服の違いは差分の params で付ける)
CIVILIAN_DEFAULTS: dict[str, float] = {
    # --- 上着 ---
    "top_thickness": 0.018,     # 胴からの厚み(m)
    "top_bottom": -0.03,        # 裾。腰の底からの差(m)。負で下に伸びる
    # 裾の広がり(倍率)。腰の底の断面より脚(ズボン)の外側が張り出すので、広げないと裾の両脇をズボンが突き抜けた(1.03 のとき)
    "top_flare": 1.12,
    "collar_rise": 0.015,       # 襟の立ち上がり(m)
    "collar_ratio": 0.72,       # 襟の大きさ(肩の上の断面に対する倍率)
    # --- 袖 ---
    "sleeve_thickness": 0.014,  # 腕からの厚み(m)
    "sleeve_end": 0.30,         # 袖口。肩 0 〜 指先 1 の割合(0.30 で半袖、0.80 で長袖)
    "cuff_flare": 1.10,         # 袖口の広がり(倍率)
    # --- ズボン ---
    # 脚からの厚み(m)。靴(shoe_thickness)より厚くして、裾を靴の外にかぶせる。
    # 上着(top_thickness)より厚いと、股の左右で上着の裾をズボンが突き抜けて裾がギザギザに見えた(0.020 のとき)
    "trouser_thickness": 0.015,
    "trouser_waist_thickness": 0.008,  # 上端(上着の裾の中に入る段)の厚み(m)
    "trouser_top": 0.10,        # 腰側の上端。胴の高さに対する割合(上着の裾の中に入れる)
    "trouser_bottom": 0.10,     # 裾。足首 0 〜 膝 1 の割合。1 を超えると膝より上(半ズボン)
    "trouser_flare": 1.05,      # 裾の広がり(倍率)
    # --- 靴 ---
    "shoe_thickness": 0.010,    # 足からの厚み(m)
    "shoe_top": 0.16,           # 履き口。足首 0 〜 膝 1 の割合。長ズボンの裾(trouser_bottom)より上にする
}

# 背広の胸のシャツとネクタイ(上着の表面に重ねる薄い板)
BUSINESS_DEFAULTS: dict[str, float] = {
    **CIVILIAN_DEFAULTS,
    "panel_embed": 0.004,       # 板の奥側を上着に埋める量(m)
    "shirt_bottom": 0.62,       # シャツの下端(胴の高さに対する割合。上端は肩の上)
    "shirt_bottom_width": 0.06,  # 下端の幅(肩幅に対する割合)。上へ広げて、背広の襟の V に見せる
    "shirt_top_width": 0.30,    # 上端の幅
    "shirt_depth": 0.006,       # 厚み(m)
    "tie_bottom": 0.50,         # ネクタイの先(胴の高さに対する割合)
    "tie_top": 0.97,            # 結び目
    "tie_bottom_width": 0.085,  # 先の幅(肩幅に対する割合)
    "tie_top_width": 0.045,     # 結び目の幅
    "tie_depth": 0.008,         # 厚み(m)
}

CLOTH_TYPES["civilian"] = ClothType(
    build=build_civilian,
    label="私服(上着・袖・ズボン・靴)",
    slots=CIVILIAN_SLOTS,
    rules=(CoversTorso(("Top",)),),
    defaults=CIVILIAN_DEFAULTS,
)
CLOTH_TYPES["business"] = ClothType(
    build=build_business,
    label="背広(私服 + シャツ・ネクタイ)",
    slots=BUSINESS_SLOTS,
    rules=(CoversTorso(("Top",)),),
    defaults=BUSINESS_DEFAULTS,
)
# 作業員のヘルメット。頭の部品(head_parts)にする(体を覆わないので覆いの規則は無い)
CLOTH_TYPES["hardhat"] = ClothType(
    build=build_hardhat,
    label="作業員のヘルメット",
    slots=HARDHAT_SLOTS,
    rules=(),
    defaults={
        "hat_base": 0.68,           # 切り口の高さ(あご先 0 〜 頭頂 1)。眉(0.625)より上に置いて顔を隠さない
        "hat_center": 0.62,         # 球の中心の高さ(あご先 0 〜 頭頂 1)
        "hat_gap": 0.030,           # 頭の表面からの隙間(m)。髪(刈り上げは厚み 1.2cm)の外に出す
        "brim_out": 0.035,          # つばの張り出し(m)
        "brim_embed": 0.010,        # つばの内側の縁を殻の中へ入れる量(m)
        "brim_thickness": 0.008,    # つばの厚み(上下の半径・m)
    },
)

CLOTHES: dict[str, Cloth] = {
    "Gandhi": Cloth("gandhi", label="ガンジー"),
    "GandhiHead": Cloth("gandhi_head", label="ガンジーの頭の部品"),
    "Astronaut": Cloth("astronaut", label="宇宙服"),
    "Suit": Cloth("business", label="背広", params={
        "sleeve_end": 0.80, "top_bottom": -0.08, "top_thickness": 0.022}),
    "TShirtJeans": Cloth("civilian", label="T シャツとジーンズ"),
    "TShirtShorts": Cloth("civilian", label="T シャツと半ズボン", params={
        "trouser_bottom": 1.35, "trouser_flare": 1.20, "shoe_top": 0.22}),
    "Coverall": Cloth("civilian", label="作業着", params={
        "sleeve_end": 0.80, "top_thickness": 0.024, "trouser_thickness": 0.020, "trouser_flare": 1.08}),
    "HardHat": Cloth("hardhat", label="作業員のヘルメット"),
}

# 0.55/0.37/0.25 ではプレビューで焦げ茶に沈んだので明度を上げた(彩度を上げると日焼けに見えるため、明度で調整)
SKIN_GANDHI = (0.64, 0.44, 0.31)

# --- ガンジーの表情(リザルト用) ---
# 顔テクスチャ(目・口・汗・縦線)と、頭の部品のシェイプキー(立体の眉・口ひげ)の差分。
# Unity では FaceExpression(Assets/Scripts)が顔の画像とシェイプキーをまとめて切り替える。
# 表情の顔ではテクスチャの眉を消す。立体の眉を表情で動かすと、下に隠していたテクスチャの眉がはみ出すため。
# ガンジーの表情すべてに効く決まりなので、表情ごとに書かず、下の with_face_base でまとめて重ねる(書き忘れで眉がはみ出さないように)
NO_TEXTURE_BROW: dict[str, float] = {"brow_thick": 0.0}
# 汗のしずくの位置。既定(0.30, 0.64)では立体の眉の目尻側に重なったので、外・上へずらす
SWEAT_AT: dict[str, float] = {"sweat_strength": 1.0, "sweat_x": 0.345, "sweat_z": 0.72}

GANDHI_EXPRESSIONS: dict[str, Expression] = {
    # 誇らしい(ドヤ顔): まぶたを重く下ろして見下ろし、口角を大きく上げる。眉山を上げる
    # (eye_drop 0.48・mouth_curve 0.058 では通常の顔と見分けにくかったので、まぶたと口角を強めた)
    "Proud": Expression(label="誇らしい", face={
        "eye_drop": 0.62, "eye_hh": 0.074, "gaze_z": -0.25, "mouth_hw": 0.092,
        "mouth_curve": 0.075,
    }, head_parts={"brow_t": 0.655, "brow_arch": 0.026, "mustache_droop": 0.018}),
    # やれやれ: 半目で横へ目をそらし、口はへの字ぎみ。困り眉とこめかみの汗
    "Exasperated": Expression(label="やれやれ", face={
        "eye_drop": 0.52, "eye_hh": 0.078, "gaze_x": 0.40, "mouth_hw": 0.056,
        "mouth_curve": -0.014, **SWEAT_AT,
    }, head_parts={"brow_t": 0.635, "brow_inner_lift": 0.030}),
    # 落ち込み: 伏し目・たれ目・への字、額に縦線。眉頭を上げ、口ひげも垂らす
    "Depressed": Expression(label="落ち込み", face={
        "gaze_z": -0.42, "eye_drop": 0.36, "eye_tilt_deg": -14.0, "highlight_r": 0.10,
        "mouth_hw": 0.060, "mouth_curve": -0.036, "eyebag_strength": 0.60, "gloom_strength": 0.85,
    }, head_parts={"brow_inner_lift": 0.050, "brow_droop": 0.050, "mustache_droop": 0.060}),
    # 高笑い: 目を ∩ に閉じ、口を大きく開ける。眉を上げ、口ひげの両端を持ち上げる
    "Laugh": Expression(label="高笑い", face={
        "eye_closed": 1.0, "closed_arch": 0.60, "mouth_hw": 0.085, "mouth_curve": 0.030,
        "mouth_open": 0.075,
    }, head_parts={"brow_t": 0.655, "brow_arch": 0.020, "mustache_t": 0.268, "mustache_droop": 0.012}),
    # キリッ: つり目ぎみで目をはっきり開け、ハイライトを大きく。眉頭を下げた凛々しい眉、口は小さく自信の笑み
    "Kiri": Expression(label="キリッ", face={
        "eye_tilt_deg": 8.0, "eye_drop": 0.10, "eye_hh": 0.082, "highlight_r": 0.36,
        "mouth_hw": 0.060, "mouth_curve": 0.020,
    }, head_parts={"brow_t": 0.615, "brow_inner_lift": -0.035, "brow_droop": 0.0}),
    # 穏やか(合掌): 目を ∪ に閉じ、口元はやわらかく笑う
    "Serene": Expression(label="穏やか", face={
        "eye_closed": 1.0, "closed_arch": -0.45, "mouth_curve": 0.040,
    }, head_parts={"brow_t": 0.630, "brow_inner_lift": 0.010}),
    # 喜び(拍手・万歳): 目を大きく開けて輝かせ、口を開けて笑う。眉を上げる
    "Joy": Expression(label="喜び", face={
        "eye_hh": 0.105, "eye_drop": 0.10, "highlight_r": 0.32, "mouth_hw": 0.080,
        "mouth_curve": 0.035, "mouth_open": 0.065,
    }, head_parts={"brow_t": 0.660, "brow_arch": 0.020, "mustache_droop": 0.015}),
    # 驚き: 丸く見開いた目に小さな瞳、口は O。眉を高く上げ、汗
    "Surprised": Expression(label="驚き", face={
        "eye_hh": 0.115, "eye_hw": 0.095, "eye_drop": 0.0, "iris_r": 0.60, "pupil_r": 0.35,
        "highlight_r": 0.15, "mouth_hw": 0.032, "mouth_curve": 0.0, "mouth_open": 0.045, "mouth_open_upper": 0.9,
        **SWEAT_AT,
    }, head_parts={"brow_t": 0.680, "brow_arch": 0.025, "brow_inner_lift": 0.015, "mustache_t": 0.265}),
}


def with_face_base(expressions: dict[str, Expression], base: dict[str, float]) -> dict[str, Expression]:
    """人物のすべての表情の顔に、共通の差分 base を重ねる(表情ごとの値が優先)."""
    return {eid: Expression(face={**base, **e.face}, head_parts=e.head_parts, label=e.label)
            for eid, e in expressions.items()}


GANDHI_EXPRESSIONS = with_face_base(GANDHI_EXPRESSIONS, NO_TEXTURE_BROW)

# 色は sRGB(0〜1)
CHARACTERS: dict[str, Character] = {
    # 一人称で使うので、頭の部品(HeadParts)と素体の頭(BodyHead)を別メッシュにし、一人称のカメラから隠せるようにする
    # 表情はリザルト用(GANDHI_EXPRESSIONS)。親指はサムズアップのモーションのため
    "Gandhi": Character(build="Gaunt", face="F11", hair=None, cloth="Gandhi", head_parts="GandhiHead",
                        separate_head=True, label="ガンジー", expressions=GANDHI_EXPRESSIONS, thumbs=True, colors={
        "skin": SKIN_GANDHI,
        "iris": (0.22, 0.14, 0.09),
        "dhoti": (0.90, 0.88, 0.82),
        "shawl": (0.95, 0.93, 0.88),
        "whitehair": (0.90, 0.90, 0.88),
        "frame": (0.78, 0.60, 0.25),    # 金縁
        "flesh": SKIN_GANDHI,           # 耳・鼻は頭の部品のメッシュなので、肌の色をここでも渡す
    }),
    # 顔・肌の色はヘルメットの中で見えないが、素体の材質に要るので標準の値を入れる。
    # 髪はヘルメットを突き抜けないよう付けない。服の色は Unity の PartColorizer で人ごとに塗り替える前提の既定値
    "Astronaut": Character(build=None, face="F01", hair=None, cloth="Astronaut", label="宇宙飛行士", colors={
        "skin": (0.93, 0.78, 0.66),
        "iris": (0.30, 0.22, 0.15),
        "suit": (0.93, 0.93, 0.91),
        "helmet": (0.95, 0.95, 0.94),
        "accent": (0.82, 0.16, 0.12),   # ロケットの赤(project_defs.py の RocketNose)とそろえる
        "gear": (0.62, 0.64, 0.68),
        "visor": (0.85, 0.64, 0.24),    # 金
    }),
    # --- 一般人(発射場の見物客など)。服の色は Unity の PartColorizer で人ごとに塗り替えて人数を水増しする前提の既定値 ---
    # 見分けやすいよう、4人で服の色を大きく変える
    "Salaryman": Character(build=None, face="F01", hair="H02", cloth="Suit", label="会社員", colors={
        "skin": (0.93, 0.78, 0.66),
        "iris": (0.25, 0.17, 0.11),
        "hair": (0.12, 0.10, 0.09),
        "top": (0.17, 0.21, 0.33),      # 紺の背広
        "bottom": (0.17, 0.21, 0.33),
        "shoes": (0.10, 0.08, 0.07),
        "shirt": (0.94, 0.94, 0.92),
        "tie": (0.72, 0.16, 0.16),
    }),
    "Tourist": Character(build="Slim", face="F05", hair="H04", cloth="TShirtJeans", label="観光客", colors={
        "skin": (0.95, 0.80, 0.69),
        "iris": (0.33, 0.22, 0.14),
        "hair": (0.38, 0.24, 0.14),
        "top": (0.93, 0.50, 0.42),      # 珊瑚色の T シャツ
        "bottom": (0.24, 0.33, 0.52),   # ジーンズ
        "shoes": (0.92, 0.92, 0.90),
    }),
    # Unity では均一スケール(0.75 前後)で小さくして子どもに見せる(頭の大きい体格で頭身を下げてある)
    "Kid": Character(build="LargeHead", face="F05", hair="H03", cloth="TShirtShorts", label="子ども", colors={
        "skin": (0.95, 0.81, 0.70),
        "iris": (0.28, 0.19, 0.12),
        "hair": (0.16, 0.12, 0.10),
        "top": (0.96, 0.78, 0.22),      # 黄色の T シャツ
        "bottom": (0.62, 0.55, 0.40),   # 半ズボン
        "shoes": (0.80, 0.20, 0.18),
    }),
    "Worker": Character(build="Muscular", face="F06", hair="H01", cloth="Coverall", head_parts="HardHat",
                        label="作業員", colors={
        "skin": (0.86, 0.68, 0.54),
        "iris": (0.25, 0.17, 0.11),
        "hair": (0.14, 0.11, 0.09),
        "top": (0.93, 0.48, 0.13),      # 橙の作業着
        "bottom": (0.93, 0.48, 0.13),
        "shoes": (0.22, 0.18, 0.15),
        "hat": (0.97, 0.85, 0.20),      # 黄色のヘルメット
    }),
}
