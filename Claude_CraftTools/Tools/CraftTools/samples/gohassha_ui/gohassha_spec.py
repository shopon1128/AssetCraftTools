"""Gohassha のモニターの画像の寸法・色・名前(データだけ).

値は Gohassha の Tools/CraftData/make_monitor_art.py のまま(2026-12-01 移植)。色は sRGB の 0〜1、長さは画像の画素。
ベゼル・暗がり・走査線・四隅の枠は**割合ではなく px** で持つ: 画像を画面の RenderTexture と同じ大きさにして 1:1 で重ねるので、
画面が変わっても線の太さ・走査線の周期を画素でそろえたいため(映り込みの帯の位置と幅だけは、画像の大きさに対する割合)。
"""

from __future__ import annotations

MONITOR_DIR = "Monitor"
GROUP = "monitor"

# 全部のパネルで共通の見た目
PANEL_STYLE: dict = {
    # --- ベゼル(画面の外周の黒い縁) ---
    "bezel_width": 12,
    "corner_radius": 44,
    "bezel_color": (0.04, 0.05, 0.07),
    # ベゼルの内側の縁を少し明るくして、厚みのある枠に見せる
    "lip_width": 3,
    "lip_color": (0.32, 0.36, 0.42),
    "lip_alpha": 0.85,
    # --- 縁の暗がり(ブラウン管の丸みの代わり) ---
    "vignette_width": 150,  # ベゼルからこの距離で暗がりが消える
    "vignette_alpha": 0.55,
    "vignette_power": 2.2,  # 大きいほど暗がりが縁に寄る
    # --- 走査線 ---
    # 画面は部屋のメッシュに縮小して映る(RenderTexture にミップマップが無い)。細かい線は縮小でモアレになるので、
    # 周期を長くし、濃さは正弦波でなだらかに変える
    "scanline_period": 10,
    "scanline_alpha": 0.07,
    # --- ガラスの映り込み(左上から右下への斜めの帯と、上端のつや) ---
    "glare_angle_deg": 35.0,
    "glare_center": 0.30,  # 帯の中心(画像の対角線に沿った 0〜1 の位置)
    "glare_width": 0.10,
    "glare_alpha": 0.08,
    "sheen_height": 0.22,  # 上端のつやの高さ(画像の高さに対する割合)
    "sheen_alpha": 0.06,
    "sheen_power": 2,  # 大きいほど、つやが上端に寄る
    # --- 四隅の枠(カメラの映像だと分かる印。brackets のパネルだけ) ---
    "bracket_inset": 44,  # ベゼルの内側からの距離
    "bracket_length": 80,
    "bracket_thickness": 5,
    "bracket_color": (0.86, 0.95, 1.0),
    "bracket_alpha": 0.55,
}

# パネルごとの大きさ(その画面の RenderTexture と同じにする。拡大縮小で走査線がにじまないように)・四隅の枠の有無・
# 確認用の見本で下に敷く、画面の中身の代わりのグラデーション(上 → 下。Unity には取り込まない)
PANELS: dict[str, dict] = {
    "MonitorPanel_Center": {
        "width": 960, "height": 1200, "brackets": True,
        "preview_colors": ((0.45, 0.66, 0.90), (0.86, 0.91, 0.96)),  # 発射台を映す空
    },
    "MonitorPanel_Side": {
        "width": 600, "height": 1200, "brackets": False,
        "preview_colors": ((0.10, 0.16, 0.26), (0.06, 0.09, 0.15)),  # 申請の表示の暗い地
    },
}

NOISE: dict = {
    "name": "MonitorNoise",
    "size": 256,
    "seed": 11,
    "grain_run": 2,  # 横に同じ値を続ける画素数。アナログの砂嵐は横に流れて見えるため
    "gamma": 0.8,  # 1 より小さいと明るい粒が増える
    "row_gain_min": 0.7,  # 行ごとの明るさのむら
    "row_gain_max": 1.1,
    "row_gain_smooth": 3,  # 明るさのむらを何行でならすか
    "tear_count": 7,  # 白く飛んだ横線の本数
    "tear_height_max": 2,
    "tear_level": 0.95,
    "preview_tiles": 2,  # 確認用の見本で縦横に何回並べて、継ぎ目が見えないかを見るか
}
