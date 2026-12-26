"""手本: AirFun(空の島々を飛ぶ、おもちゃの飛行機のシューティング)の飛行中の表示・画面・タッチ操作の部品 30 枚.

    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py \
        --defs Tools/CraftTools/samples/airfun_ui/ui_defs.py --out <出力先> --preview <確認用の出力先>

出典: AirFun の Claude_CraftTools/Tools/CraftData(2026-12-26 取り込み)。書き出す PNG はゲームに入っている絵と同じ。
ほかの手本に無い書き方:
    白で描いて Unity で色を掛け、暗い縁を付ける飛行中の表示(何に重なっても見える)/ 厚みのあるステッカー風の板とボタン /
    1文字ずつ傾けて昇っていくロゴ / 指で触る物だけを色付きで厚くしたタッチ操作の部品 /
    端が切れていないか・文字と地の明るさの比が足りるかの検証(下の VERIFY)

ファイルの分け方:
    airfun_hud_draw.py     飛行中の印(照準・矢印・枠)
    airfun_screen_draw.py  画面の部品とロゴ、耐久・倍率のゲージ。色の表もここ
    airfun_event_draw.py   イベントの横断幕と目標の印
    airfun_touch_draw.py   タッチ操作の部品
    ui_defs.py             書き出す画像の一覧と検証(このファイル)

以下は AirFun での元の説明:
絵の方針:
    基準の画面は 1920×1080。飛行中の表示は敵や島を隠さないよう、細くて小さい白い線画にする。
    白で描いて Unity で色を掛ける。何に重なっても見えるよう、暗い縁を付ける。
    飛んでいない画面(タイトル・出撃準備・リザルト)は、おもちゃの箱に入っているステッカーに見立てる。
    クリームの板・機体と同じ赤と黄・紺の厚み。文字は Unity で載せ、焼き込むのはロゴだけにする。

要る画像の一覧(役 → 名前 → 大きさ → Unity での使い方):
    機首の照準(弾が飛ぶ先)   → Hud/GunReticle → 128 → Image。敵を捉えたら色を変える
    マウスの照準(向かう先)   → Hud/AimDot     → 64  → Image。画面の中央
    画面の外の敵の方向         → Hud/EnemyArrow → 96  → Image。右向きなので Z 軸で回す
    映っている敵の枠           → Hud/EnemyFrame → 128 → Image
    ミサイルが狙う敵の印       → Hud/LockFrame  → 160 → Image。ロックが進むほど縮める
    残りのミサイル1発ぶん      → Hud/MissileIcon → 96 → Image(Filled)。補充中は下から満たす
    耐久のゲージ               → Hud/HpFrame・HpFill       → 440×56 → 重ねて置く。中身は Image(Filled)
    倍率が続く残り時間         → Hud/ComboFrame・ComboFill → 240×28 → 同上
    撃たれたときの画面の縁     → Hud/DamageEdge → 480×272 → 画面全体に伸ばし、赤を掛ける
    タイトルのロゴ             → Screen/Logo    → 1240×560 → Image
    情報を載せる板             → Screen/Panel   → 128 → Image(Sliced)
    ボタン                     → Screen/Button  → 112 → Image(Sliced)。白なので色を掛ける
    倒した敵の数だけ並べる印   → Screen/KillMark → 128 → Image。リザルトで並べる
    性能の棒                   → Screen/Bar     → 40 → Image(Sliced)。白なので色を掛ける
    付けているパーツの印       → Screen/Check   → 64 → Image。白なので色を掛ける
    設定のスライダーのつまみ   → Screen/Knob    → 72 → Image
    新記録のステッカー         → Screen/Burst   → 320 → Image。文字は Unity で載せる
    マウスのカーソル           → Screen/Cursor  → 128 → Image。64 の大きさで一番手前に置く。矢印の先が Pivot
    イベントの知らせの横断幕   → Hud/EventBand → 200×152 → Image(Sliced)。白なので色を掛ける
    横断幕を引く飛行機         → Hud/TowPlane   → 260×152 → Image。横断幕の右端に付ける
    イベントの目標の場所       → Hud/GoalPin    → 160 → Image。画像の中心を目標に重ねる
    画面の外にある目標の方向   → Hud/GoalArrow  → 112 → Image。右向きなので Z 軸で回す
    タッチ: 移動のスティック   → Touch/StickBase・StickBall → 320・160 → 台の上で玉を動かす
    タッチ: 主武器を撃つ       → Touch/FireButton    → 288 → Image
    タッチ: 副武器を撃つ       → Touch/MissileButton → 224 → Image。右下に残りの数を Unity で載せる
    タッチ: 一時停止           → Touch/Pause         → 128 → Image
    縦に持っているときの案内   → Touch/TurnDevice    → 384 → Image。紺の地に置く
"""

from __future__ import annotations

from pathlib import Path

from ui_api import Sheet, contrast_ratio, edge_alpha_max, open_output, still

import airfun_event_draw as event
import airfun_hud_draw as hud
import airfun_screen_draw as screen
import airfun_touch_draw as touch

HUD_GROUP = "hud"
HUD_PARTS = {"GunReticle": (128, hud.make_gun_reticle), "AimDot": (64, hud.make_aim_dot),
             "EnemyArrow": (96, hud.make_enemy_arrow), "EnemyFrame": (128, hud.make_enemy_frame),
             "LockFrame": (160, hud.make_lock_frame), "MissileIcon": (96, hud.make_missile_icon),
             "GoalPin": (160, event.make_goal_pin), "GoalArrow": (112, event.make_goal_arrow)}

SCREEN_GROUP = "screen"
HP_SIZE, COMBO_SIZE, EDGE_SIZE, LOGO_SIZE = (440, 56), (240, 28), (480, 272), (1240, 560)
PANEL_SIZE, BUTTON_SIZE, MARK_SIZE, BAR_SIZE, CHECK_SIZE = 128, 112, 128, 40, 64
KNOB_SIZE, BURST_SIZE, CURSOR_SIZE = 72, 320, 128
# 9スライスで伸ばさない縁(左・下・右・上)。板とボタンの下は、厚みのぶん広い
PANEL_BORDER, BUTTON_BORDER, BAR_BORDER = (44, 54, 44, 44), (44, 54, 44, 44), (16, 16, 16, 16)
BAND_SIZE, TOW_SIZE = (200, 152), (260, 152)
# 横断幕は横だけに伸ばす。左はつばめの尾、右は綱の穴のぶん
BAND_BORDER = (70, 24, 40, 24)

TOUCH_GROUP = "touch"
TOUCH_PARTS = {"StickBase": ((320, 320), lambda w, h: touch.make_stick_base(w)), "StickBall": ((160, 160), lambda w, h: touch.make_stick_ball(w)),
               "FireButton": ((288, 288), lambda w, h: touch.make_fire_button(w)), "MissileButton": ((224, 224), lambda w, h: touch.make_missile_button(w)),
               "Pause": ((128, 128), lambda w, h: touch.make_pause(w)), "TurnDevice": ((384, 384), lambda w, h: touch.make_turn_device(w))}

SHEETS: list[Sheet] = [
    still(f"Hud/{name}", (size, size), lambda make=make, size=size: make(size), group=HUD_GROUP)
    for name, (size, make) in HUD_PARTS.items()
] + [
    still("Hud/HpFrame", HP_SIZE, lambda: screen.make_gauge_frame(*HP_SIZE), group=HUD_GROUP),
    still("Hud/HpFill", HP_SIZE, lambda: screen.make_gauge_fill(*HP_SIZE), group=HUD_GROUP),
    still("Hud/ComboFrame", COMBO_SIZE, lambda: screen.make_gauge_frame(*COMBO_SIZE), group=HUD_GROUP),
    still("Hud/ComboFill", COMBO_SIZE, lambda: screen.make_gauge_fill(*COMBO_SIZE), group=HUD_GROUP),
    still("Hud/DamageEdge", EDGE_SIZE, lambda: screen.make_damage_edge(*EDGE_SIZE), group=HUD_GROUP),
    still("Hud/EventBand", BAND_SIZE, lambda: event.make_event_band(*BAND_SIZE), group=HUD_GROUP, slice_border=BAND_BORDER),
    still("Hud/TowPlane", TOW_SIZE, lambda: event.make_tow_plane(*TOW_SIZE), group=HUD_GROUP),
    still("Screen/Logo", LOGO_SIZE, lambda: screen.make_logo(*LOGO_SIZE), group=SCREEN_GROUP),
    still("Screen/Panel", (PANEL_SIZE, PANEL_SIZE), lambda: screen.make_panel(PANEL_SIZE), group=SCREEN_GROUP, slice_border=PANEL_BORDER),
    still("Screen/Button", (BUTTON_SIZE, BUTTON_SIZE), lambda: screen.make_button(BUTTON_SIZE), group=SCREEN_GROUP, slice_border=BUTTON_BORDER),
    still("Screen/KillMark", (MARK_SIZE, MARK_SIZE), lambda: screen.make_kill_mark(MARK_SIZE), group=SCREEN_GROUP),
    still("Screen/Bar", (BAR_SIZE, BAR_SIZE), lambda: screen.make_bar(BAR_SIZE, BAR_BORDER[0]), group=SCREEN_GROUP, slice_border=BAR_BORDER),
    still("Screen/Check", (CHECK_SIZE, CHECK_SIZE), lambda: screen.make_check(CHECK_SIZE), group=SCREEN_GROUP),
    still("Screen/Knob", (KNOB_SIZE, KNOB_SIZE), lambda: screen.make_knob(KNOB_SIZE), group=SCREEN_GROUP),
    still("Screen/Burst", (BURST_SIZE, BURST_SIZE), lambda: screen.make_burst(BURST_SIZE), group=SCREEN_GROUP),
    still("Screen/Cursor", (CURSOR_SIZE, CURSOR_SIZE), lambda: screen.make_cursor(CURSOR_SIZE), group=SCREEN_GROUP),
] + [
    still(f"Touch/{name}", size, lambda make=make, size=size: make(*size), group=TOUCH_GROUP)
    for name, (size, make) in TOUCH_PARTS.items()
]

# 端まで絵があると切れて見える部品。9スライスの板と、画面の縁は、端まで描くのが正しい
UNCUT = {**{f"Hud/{name}": (size, size) for name, (size, _make) in HUD_PARTS.items()},
         **{f"Touch/{name}": size for name, (size, _make) in TOUCH_PARTS.items()},
         "Screen/Logo": LOGO_SIZE, "Screen/KillMark": (MARK_SIZE, MARK_SIZE), "Screen/Check": (CHECK_SIZE, CHECK_SIZE),
         "Screen/Knob": (KNOB_SIZE, KNOB_SIZE), "Screen/Burst": (BURST_SIZE, BURST_SIZE),
         "Screen/Cursor": (CURSOR_SIZE, CURSOR_SIZE)}
# 載せる文字と地の、明るさの比の下限(WCAG AA)。大きな文字は 3、本文は 4.5
TEXT_PAIRS = {"板の本文(紺 / クリーム)": (screen.NAVY, screen.CREAM, 4.5),
              "赤いボタンの文字(クリーム / 赤)": (screen.CREAM, screen.RED, 3.0),
              "黄色いボタン・新記録の文字(紺 / 黄)":(screen.NAVY, screen.YELLOW, 4.5)}


def VERIFY(out_dir: Path) -> list[str]:  # noqa: N802
    """縁まで描いてあると、Unity で拡大・回転したときに端が切れて見えるので止める."""
    for name, size in UNCUT.items():
        alpha = edge_alpha_max(open_output(out_dir / name, size))
        if alpha != 0:
            raise ValueError(f"{name}: 画像の端に絵が触れている(不透明度 {alpha})")
    notes = [f"切れてはいけない部品 {len(UNCUT)} 枚は、どれも端が透明"]
    for label, (text, ground, lowest) in TEXT_PAIRS.items():
        ratio = contrast_ratio(text, ground)
        if ratio < lowest:
            raise ValueError(f"{label}: 明るさの比 {ratio:.1f} が足りない({lowest} 以上)")
        notes.append(f"{label}: 明るさの比 {ratio:.1f}")
    return notes
