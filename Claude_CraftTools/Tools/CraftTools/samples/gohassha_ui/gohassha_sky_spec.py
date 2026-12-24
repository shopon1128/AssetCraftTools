"""Gohassha の空(スカイボックスのパノラマ)の寸法・色(データだけ).

値は Gohassha の Tools/CraftData/make_skybox.py のまま(2026-12-02 移植)。色は sRGB の 0〜1。
Unity では Skybox/Panoramic(Latitude Longitude)の材質に貼る。向きの割り当ては ui_api の panorama_directions。
"""

from __future__ import annotations

SKY_DIR = "Sky"
SKY_GROUP = "sky"

SKY: dict = {
    "width": 4096,
    "height": 2048,
    "seed": 5,
    # --- 空のグラデーション ---
    "zenith": (0.24, 0.47, 0.82),
    "horizon": (0.74, 0.85, 0.95),
    "gradient_power": 0.45,  # 小さいほど地平線の明るい帯が細い
    # --- 太陽(Gohassha の MainGameScene の Directional Light の回転 (70, 0, 0) の逆向き = -Z 側・仰角 70 度) ---
    "sun_dir": (0.0, 0.9397, -0.3420),
    "sun_color": (1.0, 0.96, 0.86),
    "sun_disc": 0.9995,  # 太陽の円盤の内側(向きの内積)
    "sun_disc_visible": True,  # 太陽の円盤を描くか(雲に隠れた空では描かない)
    "sun_glow": 0.35,  # 光の輪の強さ
    "sun_glow_sharpness": 24.0,  # 大きいほど輪が小さい
    # --- 雲(高さ 1 の平面に描いた模様を、透視で空に貼る) ---
    "cloud_scale": 1.6,  # 平面の座標に掛ける倍率。大きいほど雲が細かい
    "cloud_octaves": 5,
    "cloud_low": 0.52,  # この濃さから雲になり始める
    "cloud_high": 0.78,  # この濃さで雲が真っ白
    "cloud_color": (0.98, 0.98, 0.99),
    "cloud_shade": (0.78, 0.82, 0.88),  # 雲の薄い所の影の色
    "cloud_fade_low": 0.03,  # 地平線近く(向きの y がこれ以下)では雲を消す。透視で模様が潰れてちらつくため
    "cloud_fade_high": 0.30,
    "cloud_opacity": 0.92,
    # --- 山並み(地平線からの仰角・度) ---
    # 発射台のカメラ(縦の視野角 50 度)で山並みが見える高さにする(1.2〜5.7 度では地平線の線にしか見えなかった)
    "far_ridge_base": 2.0,
    "far_ridge_height": 7.0,
    "far_color": (0.52, 0.62, 0.72),
    "far_haze": 0.45,  # 地平線の色へ寄せる割合(遠いので霞ませる)
    "near_ridge_base": 0.5,
    "near_ridge_height": 3.5,
    "near_color": (0.30, 0.42, 0.34),
    "near_haze": 0.25,
    "ridge_waves": 48,  # 稜線を作る正弦波の数(多いほどぎざぎざ)
    # --- 地平線より下(発射台のカメラでは、地面の板の切れ目から地平線のすぐ下の空が見えるので描く) ---
    "ground": (0.38, 0.48, 0.32),  # 発射場の芝生(project_defs.py の SiteGrass)に近い色
    "ground_haze": 0.30,  # 地平線のすぐ下で、地面の色を地平線の色へ寄せる割合(近い山の霞みと同じくらい)
    "ground_blend": 0.06,  # 地平線から下へ、この y までで地面の色にする
}

# 天候ごとの空。SKY との差分だけを書く(書かない値は晴れの空と同じ)。キーは出力する PNG の名前。
# 発射台のカメラ(高さ 4m・縦の視野角 50 度・少し見下ろす)には地平線の近くしか映らないので、
# 雲の模様より、空そのもの(horizon)と山並み・地面の色の差で天候を見分けられるようにする
SKY_PRESETS: dict = {
    "SkyPanorama": {},  # 晴れ
    "SkyHazy": {  # 薄曇り: 雲が多く、空の青が白っぽい。太陽はまだ見える
        "zenith": (0.40, 0.55, 0.78),
        "horizon": (0.80, 0.85, 0.90),
        "sun_glow": 0.22,
        "cloud_low": 0.40,
        "cloud_high": 0.72,
        "cloud_shade": (0.74, 0.77, 0.82),
        "cloud_opacity": 0.96,
        "far_haze": 0.55,
    },
    "SkyOvercast": {  # 曇天(曇り・霧・小雨): 空一面の灰色の雲。太陽は見えない
        "zenith": (0.55, 0.58, 0.63),
        "horizon": (0.74, 0.76, 0.79),
        "sun_glow": 0.0,
        "sun_disc_visible": False,
        "cloud_low": 0.25,
        "cloud_high": 0.65,
        "cloud_color": (0.82, 0.83, 0.85),
        "cloud_shade": (0.58, 0.60, 0.65),
        "cloud_opacity": 1.0,
        "far_color": (0.55, 0.58, 0.62),
        "far_haze": 0.60,
        "near_color": (0.32, 0.38, 0.34),
        "near_haze": 0.45,
        "ground": (0.33, 0.40, 0.29),
        "ground_haze": 0.45,
    },
    "SkyStorm": {  # 荒天(雨・雷雨・嵐): 暗く重い雲
        "zenith": (0.20, 0.22, 0.26),
        "horizon": (0.40, 0.42, 0.46),
        "sun_glow": 0.0,
        "sun_disc_visible": False,
        "cloud_low": 0.20,
        "cloud_high": 0.70,
        "cloud_color": (0.44, 0.45, 0.49),
        "cloud_shade": (0.20, 0.21, 0.25),
        "cloud_opacity": 1.0,
        "far_color": (0.30, 0.32, 0.36),
        "far_haze": 0.60,
        "near_color": (0.20, 0.25, 0.22),
        "near_haze": 0.45,
        "ground": (0.25, 0.31, 0.22),
        "ground_haze": 0.45,
    },
}

# ノイズの格子の大きさ。座標をこの大きさで折り返すので、雲の模様はこの格子の周期で繰り返す
NOISE_PERIOD = 256

# 確認用の見本: 左右の継ぎ目(経度 ±π)を中央へ回し、地平線のまわりを切り出した大きさ(継ぎ目と山並みが見える)
SEAM_PREVIEW_SIZE = (1024, 512)
