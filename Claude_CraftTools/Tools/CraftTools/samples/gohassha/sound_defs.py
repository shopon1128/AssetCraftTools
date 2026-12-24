"""実例: Gohassha(発射管制室でロケットを見送る、ゆるい絵柄のブラックユーモアのゲーム)の SE と BGM.

出典: Gohassha の Tools/CraftData/sound_defs.py(2026-12-01 取り込み)。このツールを最初に使った作品。
BattleAI(矩形波のチップチューン)と対になる手本で、生楽器寄りの音色(弦をはじく pluck・倍音を足す additive・木琴の fm)、
スウィングとウクレレのストローク(Comp の strum・alternate)、ノイズを共鳴させた物理的な SE(Layer の resonators)の書き方が分かる。

**音色・曲をそのまま写さない。** 手本から借りるのは書き方(音色の組み方・譜面の組み方)だけ。どの楽器・ジャンルにするかは、
そのプロジェクトの「音の方針」で決める(.claude/skills/craft-sound/SKILL.md の手順1)。

この音に決まるまでの経緯(作者に音の方針を先に聞かずに作り始めたため、何度も外した):
    曲の1回目: BattleAI の音色・刻み・構成をほぼそのまま写した → 「BattleAI そのまますぎる」
    曲の2回目: 題材を字面どおりに曲にした(国家の式典のブラス / 事務処理のタイプライター / ボサノバ) → 「作風に合っていない」
    曲の3回目: 作者が作風を言葉にした(ゆるい・日常・コミカル・ポップ)のを受けて作り直した → タイトルとインゲームは採用
    リザルト: 夕方・退勤のようなのんびりした曲にした → 「退勤に引っ張られすぎ。その日の仕事の報告まとめ」と言われ、4つ打ちの整然とした曲に
    キル: おりん・木魚・数取器(ゆるさの側)で作った → 作者の狙いは「ゆるい曲 × 残酷な SE」のギャップで、生々しい「ブチュッ」に
    ボタン: 矩形波の「ピポッ」などの電子音にした → 「電子感が強すぎる」。物を押す音を、ノイズを共鳴させて作った

書き出し(動作確認):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py \
        --defs Tools/CraftTools/samples/gohassha/sound_defs.py --out <一時フォルダ>

音のコンセプト(Gohassha の作者と決めた音の方針):
    発射管制室でロケットを見送るゲーム。発射まわりの音は「本物っぽい重さ」より「派手さ・分かりやすさ」を優先する。
    爆発は ノイズを閉じていく轟音 + 低い sine の「ドォン」+ 遅れて来る2発目・3発目 で作る。
    低音は 35〜60Hz の sine と、200Hz 以下に絞ったノイズの塊で出す(30Hz を切る sine はスピーカーで鳴らないので使わない)。
    ミサイルの着弾はロケットの墜落より一段上の音にする(長さ・低さ・歪み・遠くの山に跳ね返るエコーを足す)。
    ボタン・UI・表示の音は電子音にしない。物を押す・弾く・叩く音を、ノイズを共鳴させた胴鳴り(Layer.resonators)で作る。
    曲は、ゆるい日常のポップ。ウクレレ・口笛・リコーダー・木琴・手拍子のような、身近で軽い音色で作る
    (チップチューンの矩形波・式典のような重い曲は作風に合わないと言われた)。
    人が大量に死ぬのに、曲はずっと「いつもの平和な一日」のように流れる、という食い違いでブラックユーモアを出す。

要る音の一覧(出来事 → 名前 → 狙う音 → 鳴る頻度):
    タイトル → bgm_title → ウクレレのかき鳴らしと口笛の、ゆるくて明るいポップ。Cメジャー・112BPM・24小節 ≒ 51秒ループ → タイトル画面の間ずっと
    インゲーム → bgm_ingame → 木魚のような木の刻み(チクタク)と弾むベースの、ちょっと慌ただしいコミカルな曲。リコーダーと木琴。Fメジャー・144BPM・32小節 ≒ 53秒ループ(制限時間 60 秒) → プレイ中ずっと
    リザルト → bgm_result → その日の仕事の報告まとめ。4つ打ちで整然と進む、木琴とウクレレの明るい曲。Dメジャー・116BPM・24小節 ≒ 50秒ループ → リザルトの間ずっと
    スタート/リトライ/タイトルへ戻る → se_ui_button → 木魚の「ポク」(3つ共通) → 1プレイに1〜2回
    GO / STOP のボタン → se_button_press → 重い操作卓の硬いスイッチの「ガチッ」。高い「カチッ」が主役で、卓の胴鳴りと短い「ドッ」で存在感を出す。GO・STOP 共通 → 1プレイに十数回
    GO の効果 → se_go → 掛け金が入る「ガチャン」+モーターが上がる「ウィッ」。se_button_press と同時に鳴らす → 1プレイに十数回
    STOP の効果 → se_stop → より重い「ガシャン」+空気が抜ける「プシュー」+モーターが下がる「ウゥン」。se_button_press と同時に鳴らす → 1プレイに十数回
    キル → se_kill → キルログの1行ごと。少しずらして連続で鳴る → 爆発・着弾のたびに数回
        FPS のキルログのような、生々しく残酷な「ブチュッ」。ゆるい曲とのギャップを出す
        (候補の おりん・木魚・数取器・「グチャッ」・「ドッ・バキッ」から「ブチュッ」を選んだ。木魚はボタンの音に回した)
    申請が届く → se_request_arrive → 書類が滑り込む「スッ」+机の呼び鈴「チン」 → 1プレイに十数回
    判定の正解 → se_judge_ok → 木琴の駆け上がる「ポロリン」 → 1プレイに十数回
    判定のミス → se_judge_miss → スライドホイッスルが落ちる「ヒュ〜ン」+「ポテッ」 → ミスのとき
    ペナルティ「-3秒」 → se_penalty → 時計の木の「コッコッコッ」が下がって「ボフッ」 → ミスのとき
    着弾のモニターの乱れ → se_monitor_static → 砂嵐「ザーッ」がだんだん弱まる。2.5秒(GLITCH_TIME) → ミサイルのとき
    業務終了 → se_work_end → 審判の笛「ピッッ、ピッッ、ピーーー」。帯が出て消える約2.5秒に収める → 1プレイに1回
    リザルトの項目 → se_result_item → 判子を押すような「ダンッ」 → リザルトで項目の数だけ
    称号(アチーブ) → se_achieve → 和太鼓の「ドドンッ!」。2打目に低音とシンバルを足して決める → リザルトで1回
    点火〜上昇 → se_rocket_launch → 「ボッ」の点火から膨らむ噴射の轟音。約7秒。墜落するときは Unity 側で途中から絞る → 毎回
    墜落の兆し → se_rocket_malfunction → 「バスン」という破裂と、咳き込むように途切れる噴射 → 失敗のとき
    墜落の爆発 → se_crash_explosion → 派手な大爆発。2発目・3発目の誘爆が続く。腹に来る低音。約3.5秒 → 失敗のとき
    ミサイルの飛来 → se_missile_incoming → 高い所から下がってくる鋭い「ヒュイィィ」。2.6秒(FALL_TIME と同じ)で着弾に合わせる → ミサイルのとき
    ミサイルの着弾 → se_missile_impact → 超ド派手。空気が裂ける破裂のあと、長い地響きと山に跳ね返る轟音。約8秒 → ミサイルのとき
    着弾後の警報 → se_alarm → 球場のホームランのように場違いに景気のいい、上下しない「うわああああああん」「ぐわーん」。ImpactRoomFx が2回続けて鳴らす → ミサイルのとき
"""

from __future__ import annotations

# import は sound_api からだけにする(ツールの更新で中のファイル構成が変わっても壊れないように)
from sound_api import (  # noqa: F401
    Arp,
    Bass,
    Bus,
    Comp,
    Drums,
    Instrument,
    Layer,
    Melody,
    Pad,
    SeDef,
    Section,
    Song,
    last_bar,
    once,
)

# ---------------------------------------------------------------------------
# 音色(3曲で使い回して、同じゲームの曲として聞かせる)
# ---------------------------------------------------------------------------

# ウクレレ。明るく短くはじく弦。Comp(strum=..., alternate=True) でかき鳴らす
UKULELE = Instrument(wave="pluck", pluck_damping=0.99, pluck_brightness=0.7, volume=0.09, attack=0.001, decay=0.3,
                     sustain=0.7, release=0.06)
# 口笛。ほぼ純音に、しゃくり上げ(slide)と揺れを付けると人が吹いている感じになる
WHISTLE = Instrument(
    wave="additive", harmonics=(1.0, 0.04, 0.02), volume=0.13, attack=0.03, decay=0.1, sustain=0.9, release=0.08,
    vibrato_rate=5.5, vibrato_depth=0.18, vibrato_delay=0.15, slide_from=1.0, slide_time=0.05,
)
# リコーダー。少しだけ倍音のある、学校の笛の素朴な音
RECORDER = Instrument(
    wave="additive", harmonics=(1.0, 0.25, 0.12, 0.05, 0.02), volume=0.14, attack=0.025, decay=0.1, sustain=0.85,
    release=0.05, vibrato_rate=5.5, vibrato_depth=0.12, vibrato_delay=0.2, slide_from=0.5, slide_time=0.03,
)
# 木琴。FM の 4 倍の変調を一瞬だけ掛け、硬い木の板を叩いた音にする
XYLOPHONE = Instrument(wave="fm", fm_ratio=4.0, fm_index=2.0, fm_index_decay=0.02, volume=0.11, attack=0.001,
                       decay=0.18, sustain=0.0, release=0.08)
# グロッケン。合いの手のきらめき
GLOCK = Instrument(wave="fm", fm_ratio=5.0, fm_index=1.5, fm_index_decay=0.15, volume=0.07, attack=0.001, decay=0.8,
                   sustain=0.0, release=0.5)
# 弾むベース。三角波を短く切り、オクターブ上を薄く重ねて輪郭を出す
BOUNCE_BASS = Instrument(wave="triangle", volume=0.4, attack=0.003, decay=0.12, sustain=0.5, release=0.05,
                         octave_layer=0.2)
# バンジョー風。硬くはじいてすぐ減る(インゲームの裏打ち)
BANJO = Instrument(wave="pluck", pluck_damping=0.98, pluck_brightness=0.85, volume=0.08, attack=0.001, decay=0.15,
                   sustain=0.5, release=0.04)

# 手拍子。少しずつずらした3つの「パン」を重ねて、何人かで叩いた感じにする
CLAP = SeDef(layers=(
    Layer("noise", dur=0.1, tau=0.012, resonators=((1200.0, 2.0), (2400.0, 2.0, 0.6))),
    Layer("noise", dur=0.1, start=0.008, tau=0.012, resonators=((1300.0, 2.0), (2600.0, 2.0, 0.6)), gain=0.8),
    Layer("noise", dur=0.15, start=0.016, tau=0.03, resonators=((1100.0, 2.0), (2200.0, 2.0, 0.6)), gain=0.7),
))
# シェイカー。立ち上がりを少し遅らせて「シャッ」と振った感じにする
SHAKER = SeDef(layers=(Layer("noise", dur=0.07, attack=0.008, tau=0.02, highpass_hz=5000.0),))
# リムショット。木の縁を叩く「カッ」
RIM = SeDef(layers=(
    Layer("noise", dur=0.05, tau=0.006, resonators=((1750.0, 12.0), (820.0, 8.0, 0.6))),
    Layer("noise", dur=0.01, tau=0.002, highpass_hz=5000.0, gain=0.4),
))


def _woodblock(freq: float) -> SeDef:
    """ウッドブロックの1打。中が空洞の木の「コッ」。高低2つで時計の「チク・タク」にする."""
    return SeDef(layers=(
        Layer("noise", dur=0.06, tau=0.008, resonators=((freq, 18.0), (freq * 2.4, 10.0, 0.4))),
        Layer("sine", dur=0.06, f0=freq * 1.05, f1=freq, pitch_tau=0.004, tau=0.02, gain=0.5),
    ))


# スライドホイッスル「ヒュ〜イッ」。インゲームの1周の最後に吹いて、頭へ戻る合図にする
SLIDE_WHISTLE = SeDef(layers=(
    Layer("sine", dur=0.55, f0=700.0, f1=2400.0, pitch_exp=True, attack=0.03, tau=30.0, release=0.08,
          vibrato_rate=6.0, vibrato_depth=0.2),
    Layer("noise", dur=0.55, attack=0.03, tau=30.0, release=0.08, gain=0.15, resonators=((1500.0, 3.0),)),
))


# ---------------------------------------------------------------------------
# タイトル「いつもの朝」: Cメジャー / 112BPM / 24小節 ≒ 51秒ループ
#   V1: ウクレレと弾むベースと手拍子だけ(出勤してきたところ)
#   V2: 口笛の主旋律が入る
#   H : サビ。グロッケンの合いの手。C で終えて V1 の頭へ戻る
# ---------------------------------------------------------------------------

_TITLE_V_CHORDS = ["C", "Am", "F", "G", "C", "Am", "Dm", "G"]
_TITLE_H_CHORDS = ["F", "G", "Em", "Am", "F", "G", "C", "C"]
_TITLE_UKE = "x...x.x...x.x.x."  # ウクレレの定番「ダン ダンダ ダンダ ダン」
_TITLE_BASS = "R...F...R.R.F..."

_TITLE_MELODY_V = (
    "E5:2 G5:2 C6:4 B5:2 A5:2 G5:4 "
    "A5:3 G5:1 E5:4 C5:8 "
    "F5:2 A5:2 C6:4 A5:2 F5:2 A5:4 "
    "G5:6 F5:2 E5:4 D5:4 "
    "E5:2 G5:2 C6:4 B5:2 A5:2 G5:4 "
    "C6:3 B5:1 A5:4 E5:8 "
    "F5:2 E5:2 D5:4 A5:4 F5:4 "
    "G5:8 r:8"
)
_TITLE_MELODY_H = (
    "A5:4 A5:2 G5:2 F5:4 C6:4 "
    "B5:4 B5:2 A5:2 G5:4 D6:4 "
    "E6:4 D6:2 B5:2 G5:4 B5:4 "
    "C6:6 B5:2 A5:8 "
    "A5:4 A5:2 G5:2 F5:4 C6:4 "
    "D6:4 C6:2 B5:2 D6:4 G6:4 "
    "E6:8 C6:4 G5:4 "
    "C6:8 r:8"
)

_TITLE_BUSES: dict[str, Bus] = {
    "whistle": Bus(WHISTLE, pan=0.1, reverb_send=0.25, delay_send=0.12, delay_beats=0.75),
    "uke": Bus(UKULELE, pan=-0.25, reverb_send=0.15),
    "glock": Bus(GLOCK, pan=0.35, reverb_send=0.35, delay_send=0.2, delay_beats=0.75),
    "bass": Bus(BOUNCE_BASS, lowpass_hz=1500.0, sidechain=0.15),
    "kick": Bus(gain=0.55, lowpass_hz=2500.0),
    "clap": Bus(drum=CLAP, gain=0.35, reverb_send=0.2),
    "shaker": Bus(drum=SHAKER, gain=0.25, pan=0.25),
}
_TITLE_DRUMS = {"kick": Drums("x.......x......."), "clap": Drums("....x.......x..."), "shaker": Drums("5.3.5.3.5.3.5.3.")}

BGM_TITLE = Song(
    name="bgm_title",
    bpm=112.0,
    reverb_decay=1.4,
    buses=_TITLE_BUSES,
    sections=[
        Section("V1", _TITLE_V_CHORDS, parts={
            "uke": Comp(_TITLE_UKE, 4, strum=0.012, alternate=True), "bass": Bass(_TITLE_BASS),
            "glock": Arp(once("0", 8), 5), **_TITLE_DRUMS,
        }),
        Section("V2", _TITLE_V_CHORDS, parts={
            "whistle": Melody(_TITLE_MELODY_V),
            "uke": Comp(_TITLE_UKE, 4, strum=0.012, alternate=True), "bass": Bass(_TITLE_BASS), **_TITLE_DRUMS,
        }),
        Section("H", _TITLE_H_CHORDS, parts={
            "whistle": Melody(_TITLE_MELODY_H),
            "uke": Comp(_TITLE_UKE, 4, strum=0.012, alternate=True), "bass": Bass(_TITLE_BASS),
            "glock": Arp("....0...2...1...", 5),
            "kick": Drums("x.......x......."), "clap": Drums(last_bar("....x.......x...", "....x...x.x.x.xx", 8)),
            "shaker": Drums("5353535353535353"),
        }),
    ],
)


# ---------------------------------------------------------------------------
# インゲーム「今日も忙しい」: Fメジャー / 144BPM / 32小節 ≒ 53秒ループ(制限時間 60 秒の間に1周弱)
#   ベースの「ブン」と裏打ちの「チャッ」を交互に鳴らす、弾むコミカルな刻み。ウッドブロックの高低で時計の「チク・タク」
#   A : 刻みだけ / A': リコーダーの主旋律 / B: 木琴と手拍子が加わって慌ただしく
#   C1: 一息 / C2: 盛り上げて、最後のスライドホイッスル「ヒュ〜イッ」で A の頭へ戻る
# ---------------------------------------------------------------------------

_GAME_A_CHORDS = ["F", "F", "Bb", "C7", "F", "D7", "Gm", "C7"]
_GAME_B_CHORDS = ["Bb", "Bb", "F", "D7", "G7", "G7", "C7", "C7"]
_GAME_C_CHORDS = ["Gm", "C7", "F", "C7"]
_GAME_BASS = "R...F...R...F..."
_GAME_OFFBEAT = "..x...x...x...x."
_GAME_TICK = "x.......x......."
_GAME_TOCK = "....x.......x..."

_GAME_MELODY_A = (
    "C5:2 F5:2 A5:2 F5:2 C6:4 A5:4 "
    "Bb5:2 A5:2 G5:2 F5:2 G5:4 C5:4 "
    "D5:2 F5:2 Bb5:4 A5:2 Bb5:2 D6:4 "
    "C6:4 Bb5:2 G5:2 E5:4 C5:4 "
    "C5:2 F5:2 A5:2 F5:2 C6:4 A5:4 "
    "F#5:2 A5:2 D6:4 C6:2 A5:2 F#5:4 "
    "G5:2 Bb5:2 D6:4 Bb5:2 G5:2 E5:4 "
    "F5:4 E5:4 G5:4 C5:4"
)
_GAME_MELODY_B = (
    "D6:6 C6:2 Bb5:8 "
    "F5:2 G5:2 Bb5:2 D6:2 F6:8 "
    "C6:6 A5:2 F5:8 "
    "F#5:2 G5:2 A5:2 C6:2 D6:8 "
    "B5:6 A5:2 G5:4 F5:4 "
    "D5:2 F5:2 G5:2 B5:2 D6:8 "
    "E6:4 D6:2 C6:2 Bb5:4 G5:4 "
    "E5:2 F5:2 G5:2 Bb5:2 C6:8"
)

BGM_INGAME = Song(
    name="bgm_ingame",
    bpm=144.0,
    reverb_decay=1.2,
    buses={
        "recorder": Bus(RECORDER, pan=0.05, lowpass_hz=6000.0, reverb_send=0.2, delay_send=0.1, delay_beats=0.75),
        "xylo": Bus(XYLOPHONE, pan=0.3, reverb_send=0.2),
        "banjo": Bus(BANJO, pan=-0.25, reverb_send=0.1),
        "bass": Bus(BOUNCE_BASS, lowpass_hz=1500.0),
        "tick": Bus(drum=_woodblock(1800.0), gain=0.3, pan=0.35),
        "tock": Bus(drum=_woodblock(1200.0), gain=0.3, pan=-0.35),
        "clap": Bus(drum=CLAP, gain=0.3, reverb_send=0.15),
        "shaker": Bus(drum=SHAKER, gain=0.22, pan=0.2),
        "kick": Bus(gain=0.55, lowpass_hz=2500.0),
        "slide": Bus(drum=SLIDE_WHISTLE, gain=0.35, reverb_send=0.25),
    },
    sections=[
        Section("A", _GAME_A_CHORDS, parts={
            "bass": Bass(_GAME_BASS), "banjo": Comp(_GAME_OFFBEAT, 4, strum=0.006),
            "tick": Drums(_GAME_TICK), "tock": Drums(_GAME_TOCK), "kick": Drums("x.......x......."),
        }),
        Section("A'", _GAME_A_CHORDS, parts={
            "recorder": Melody(_GAME_MELODY_A),
            "bass": Bass(_GAME_BASS), "banjo": Comp(_GAME_OFFBEAT, 4, strum=0.006),
            "tick": Drums(_GAME_TICK), "tock": Drums(_GAME_TOCK), "kick": Drums("x.......x......."),
            "shaker": Drums("5.3.5.3.5.3.5.3."),
        }),
        Section("B", _GAME_B_CHORDS, parts={
            "recorder": Melody(_GAME_MELODY_B),
            "xylo": Arp("0.1.2.1.0.1.2.1.", 5),
            "bass": Bass("R...F.F.R...F.R."), "banjo": Comp(_GAME_OFFBEAT, 4, strum=0.006),
            "tick": Drums(_GAME_TICK), "tock": Drums(_GAME_TOCK), "kick": Drums("x.......x......."),
            "clap": Drums("....x.......x..."), "shaker": Drums("5353535353535353"),
        }),
        Section("C1", _GAME_C_CHORDS, parts={
            "xylo": Arp("0...1...2...1...", 5), "bass": Bass("R.......F......."),
            "tick": Drums(_GAME_TICK), "tock": Drums(_GAME_TOCK),
        }),
        Section("C2", _GAME_C_CHORDS, parts={
            "xylo": Arp("0.1.2.1.0.1.2.1.", 5),
            "bass": Bass(_GAME_BASS), "banjo": Comp(_GAME_OFFBEAT, 4, strum=0.006),
            "tick": Drums(_GAME_TICK), "tock": Drums(_GAME_TOCK), "kick": Drums("x.......x......."),
            "clap": Drums("....x.......x..." * 3 + "....x...x.x.xxxx"),
            "slide": Drums("." * 55 + "x" + "." * 8),  # 最後の小節の途中から吹き上げ、次の頭に届く
        }),
    ],
)


# ---------------------------------------------------------------------------
# リザルト「本日の業務報告」: Dメジャー / 116BPM / 24小節 ≒ 50秒ループ
#   その日の成績を読み上げる、テレビの「今日のまとめ」のような、きちんとして明るい曲。
#   跳ねさせず(swing なし)、4つ打ちのキックで整然と進める。主旋律は木琴で、項目を読み上げるように8分で刻む
#   (夕方・退勤のようなのんびりした曲にすると、報告に聞こえないと言われた)
#   R0: 刻みとウクレレだけ(報告の前置き) / R1: 木琴の主旋律 / R2: グロッケンを重ねたサビ。A で終えて R0 の頭へ戻る
# ---------------------------------------------------------------------------

_RESULT_A_CHORDS = ["D", "A", "Bm", "G", "D", "A", "G", "A"]
_RESULT_B_CHORDS = ["G", "A", "F#m", "Bm", "G", "A", "Bm", "A"]
_RESULT_UKE = "x...x.x.x...x.x."
_RESULT_BASS = "R...R...F...R.R."
_RESULT_DRUMS = {
    "kick": Drums("x...x...x...x..."),
    "clap": Drums("....x.......x..."),
    "shaker": Drums("5353535353535353"),
}

_RESULT_MELODY_A = (
    "F#5:2 A5:2 D6:2 A5:2 F#5:2 A5:2 D6:4 "
    "E5:2 A5:2 C#6:2 A5:2 E6:4 C#6:4 "
    "D6:2 C#6:2 B5:2 F#5:2 B5:4 D6:4 "
    "B5:2 A5:2 G5:2 D5:2 G5:8 "
    "F#5:2 A5:2 D6:2 A5:2 F#5:2 A5:2 D6:4 "
    "E6:2 D6:2 C#6:2 A5:2 C#6:4 E6:4 "
    "D6:2 B5:2 G5:2 B5:2 D6:4 G6:4 "
    "E6:4 C#6:4 A5:8"
)
_RESULT_MELODY_B = (
    "B5:4 D6:4 G6:6 F#6:2 "
    "E6:4 C#6:4 A5:8 "
    "C#6:4 A5:4 F#5:6 A5:2 "
    "B5:6 C#6:2 D6:8 "
    "B5:4 D6:4 G6:6 F#6:2 "
    "E6:6 F#6:2 E6:4 C#6:4 "
    "D6:4 B5:4 F#5:4 B5:4 "
    "C#6:4 E6:4 A6:8"
)

BGM_RESULT = Song(
    name="bgm_result",
    bpm=116.0,
    reverb_decay=1.3,
    buses={
        "xylo": Bus(XYLOPHONE, pan=0.1, reverb_send=0.2, delay_send=0.12, delay_beats=0.75, gain=1.3),
        "glock": Bus(GLOCK, pan=0.35, reverb_send=0.3, delay_send=0.15, delay_beats=0.75),
        "uke": Bus(UKULELE, pan=-0.25, reverb_send=0.15),
        "bass": Bus(BOUNCE_BASS, lowpass_hz=1500.0, sidechain=0.15),
        "kick": Bus(gain=0.55, lowpass_hz=2500.0),
        "clap": Bus(drum=CLAP, gain=0.3, reverb_send=0.15),
        "shaker": Bus(drum=SHAKER, gain=0.2, pan=0.25),
    },
    sections=[
        Section("R0", _RESULT_A_CHORDS, parts={
            "uke": Comp(_RESULT_UKE, 4, strum=0.012, alternate=True), "bass": Bass(_RESULT_BASS),
            "glock": Arp("0.......1.......", 5), **_RESULT_DRUMS,
        }),
        Section("R1", _RESULT_A_CHORDS, parts={
            "xylo": Melody(_RESULT_MELODY_A),
            "uke": Comp(_RESULT_UKE, 4, strum=0.012, alternate=True), "bass": Bass(_RESULT_BASS), **_RESULT_DRUMS,
        }),
        Section("R2", _RESULT_B_CHORDS, parts={
            "xylo": Melody(_RESULT_MELODY_B), "glock": Melody(_RESULT_MELODY_B),
            "uke": Comp(_RESULT_UKE, 4, strum=0.012, alternate=True), "bass": Bass(_RESULT_BASS),
            "kick": Drums("x...x...x...x..."), "clap": Drums(last_bar("....x.......x...", "....x...x.x.x.xx", 8)),
            "shaker": Drums("5353535353535353"),
        }),
    ],
)


INTRO_LOOPS: list[tuple[Song, Song]] = []  # (イントロ, ループ本体)。イントロは loop=False, tail_sec=0.0
SONGS: list[Song] = [BGM_TITLE, BGM_INGAME, BGM_RESULT]  # ループ曲は bgm/、ループしない曲(ジングル)は jingle/ に書き出される


# ---------------------------------------------------------------------------
# SE
# ---------------------------------------------------------------------------

# 業務終了の笛。審判のホイッスルは中の玉が転がって音が細かく震えるので、音量(gate)と音程(vibrato)を同じ速さで揺らす
_WHISTLE_HZ = 2900.0
_WHISTLE_TRILL_HZ = 42.0
_WHISTLE_BLOWS = ((0.0, 0.12), (0.35, 0.12), (0.7, 1.0))  # (吹き始め秒, 長さ秒)「ピッッ、ピッッ、ピーーー」。間を空けて溜める


def _referee_whistle() -> tuple[Layer, ...]:
    layers: list[Layer] = []
    for start, dur in _WHISTLE_BLOWS:
        common = dict(dur=dur, start=start, attack=0.008, tau=30.0, release=0.03)
        layers += [
            Layer("sine", f0=_WHISTLE_HZ, gain=1.0, gate_rate=_WHISTLE_TRILL_HZ, gate_depth=0.3,
                  vibrato_rate=_WHISTLE_TRILL_HZ, vibrato_depth=0.25, **common),
            Layer("sine", f0=_WHISTLE_HZ * 2, gain=0.12, gate_rate=_WHISTLE_TRILL_HZ, gate_depth=0.3, **common),
            Layer("noise", gain=0.35, highpass_hz=1500.0, resonators=((_WHISTLE_HZ, 6.0),), **common),  # 息
        ]
    return tuple(layers)


def _xylo_note(freq: float, start: float, gain: float = 1.0) -> tuple[Layer, ...]:
    """木琴の1音。基音+木の板の 3.9 倍の響き+ばちの当たる音(曲の XYLOPHONE と同じ硬い木の音を SE で作る)."""
    return (
        Layer("sine", dur=0.5, start=start, f0=freq, attack=0.001, gain=0.7 * gain, tau=0.12),
        Layer("sine", dur=0.2, start=start, f0=freq * 3.9, attack=0.001, gain=0.2 * gain, tau=0.03),
        Layer("noise", dur=0.015, start=start, gain=0.3 * gain, tau=0.002, resonators=((freq, 20.0),)),
    )


def _wood_tick(freq: float, start: float, gain: float = 1.0) -> tuple[Layer, ...]:
    """ウッドブロックの「コッ」(インゲームの曲の時計の音と同じ作り)."""
    return (
        Layer("noise", dur=0.06, start=start, tau=0.008, gain=gain, resonators=((freq, 18.0), (freq * 2.4, 10.0, 0.4))),
        Layer("sine", dur=0.06, start=start, f0=freq * 1.05, f1=freq, pitch_tau=0.004, tau=0.02, gain=0.5 * gain),
    )


def _taiko(start: float, gain: float, is_big: bool) -> tuple[Layer, ...]:
    """和太鼓の1打。膜の基音と 1.59 倍の倍音、革を打つ音。is_big なら腹に来る低音とシンバルを足す."""
    layers = [
        Layer("sine", dur=1.0, start=start, f0=110.0, f1=68.0, pitch_tau=0.015, gain=gain, tau=0.28),
        Layer("sine", dur=0.5, start=start, f0=175.0, f1=108.0, pitch_tau=0.015, gain=gain * 0.35, tau=0.12),
        Layer("noise", dur=0.06, start=start, gain=gain * 0.8, tau=0.01,
              resonators=((260.0, 4.0), (520.0, 5.0), (1400.0, 6.0, 0.4))),
    ]
    if is_big:
        layers += [
            Layer("sine", dur=1.6, start=start, f0=60.0, f1=42.0, pitch_tau=0.05, gain=gain * 0.7, tau=0.5),
            Layer("noise", dur=2.0, start=start + 0.005, gain=gain * 0.25, tau=0.6, highpass_hz=4000.0),
        ]
    return tuple(layers)


SE: dict[str, SeDef] = {
    # ---- UI(タイトル・リザルトのボタン) ----
    "se_ui_button": SeDef(
        notes="スタート・リトライ・タイトルへ戻る の共通。木魚の「ポク」。中が空洞の木を叩いた、短くて丸い音"
              "(キルの候補として作った音を、ボタンの音として採用した)",
        gain_db=-6.0,
        reverb_send=0.15,
        layers=(
            Layer("noise", dur=0.05, gain=1.0, tau=0.006, resonators=((650.0, 15.0), (1580.0, 10.0, 0.4))),
            Layer("sine", dur=0.12, f0=650.0, f1=600.0, pitch_tau=0.005, gain=0.6, tau=0.035),
        ),
    ),
    # ---- 操作卓のボタン(ガンジーの手がボタンに触れた瞬間に、se_button_press と se_go / se_stop を同時に鳴らす) ----
    "se_button_press": SeDef(
        notes="GO・STOP 共通。重い操作卓の硬いスイッチを押し込む「ガチッ」。接点の「カ」と 12ms 後に掛かる「チッ」の硬い音が主役。"
              "存在感を出すため、卓の板の胴鳴り(1100・2000Hz)と、ごく短い「ドッ」(押し込んだ重さ)を足し、歪ませて音を詰める。"
              "「ドッ」は 20ms で消して、こもった「コッ」に聞こえないようにしている",
        gain_db=-1.0,
        reverb_send=0.12,
        drive=1.8,
        layers=(
            Layer("noise", dur=0.02, gain=1.0, tau=0.0025, resonators=((3800.0, 14.0), (6200.0, 12.0, 0.6))),  # カ
            Layer("noise", dur=0.02, start=0.012, gain=0.9, tau=0.002,
                  resonators=((5200.0, 15.0), (2900.0, 10.0, 0.5))),  # チッ
            Layer("noise", dur=0.05, gain=0.8, tau=0.008, resonators=((1100.0, 6.0), (2000.0, 7.0, 0.7))),  # 卓の板
            Layer("sine", dur=0.06, f0=160.0, f1=90.0, pitch_tau=0.006, gain=0.45, tau=0.02),  # ドッ
        ),
    ),
    "se_go": SeDef(
        notes="GO の効果。発射の掛け金が入る「ガチャン」+モーターが回り上がる「ウィッ」。se_button_press の直後に聞こえるよう 0.03 秒遅らせてある",
        gain_db=-3.0,
        reverb_send=0.2,
        layers=(
            Layer("noise", dur=0.12, start=0.03, gain=1.0, tau=0.02,
                  resonators=((450.0, 6.0), (1150.0, 9.0, 0.7), (2700.0, 12.0, 0.4))),
            Layer("sine", dur=0.3, start=0.03, f0=1180.0, gain=0.15, tau=0.06),  # 金属の掛け金の響き(非整数倍)
            Layer("sine", dur=0.2, start=0.03, f0=1180.0 * 2.76, gain=0.08, tau=0.04),
            Layer("sine", dur=0.2, start=0.03, f0=95.0, f1=50.0, pitch_tau=0.015, gain=0.8, tau=0.06),
            Layer("saw", dur=0.35, start=0.08, f0=180.0, f1=420.0, pitch_exp=True, attack=0.03, gain=0.25, tau=0.3,
                  release=0.1, lowpass_hz=1500.0),  # ウィッ
        ),
    ),
    "se_stop": SeDef(
        notes="STOP の効果。GO より重い「ガシャン」+空気ブレーキの「プシュー」+モーターが止まる「ウゥン」。"
              "se_button_press の直後に聞こえるよう 0.03 秒遅らせてある",
        gain_db=-3.0,
        reverb_send=0.2,
        layers=(
            Layer("noise", dur=0.15, start=0.03, gain=1.0, tau=0.03,
                  resonators=((320.0, 5.0), (900.0, 8.0, 0.6), (2100.0, 10.0, 0.4))),
            Layer("sine", dur=0.35, start=0.03, f0=820.0, gain=0.15, tau=0.07),
            Layer("sine", dur=0.25, start=0.03, f0=820.0 * 2.76, gain=0.08, tau=0.05),
            Layer("sine", dur=0.3, start=0.03, f0=80.0, f1=40.0, pitch_tau=0.02, gain=1.0, tau=0.08),
            Layer("noise", dur=0.5, start=0.1, attack=0.02, gain=0.35, tau=0.2, release=0.1, highpass_hz=2500.0,
                  lowpass_sweep=(9000.0, 3000.0)),  # プシュー
            Layer("saw", dur=0.4, start=0.06, f0=380.0, f1=140.0, pitch_exp=True, attack=0.01, gain=0.2, tau=0.25,
                  release=0.1, lowpass_hz=1200.0),  # ウゥン
        ),
    ),
    # ---- ゲーム中の表示 ----
    # ゆるい曲の上で、キルだけは生々しく残酷に鳴らしてギャップを出す(FPS のキルログの「仕留めた」手応え)
    "se_kill": SeDef(
        notes="キルログが1行出るたび。生々しい「ブチュッ」。音程が落ちる湿った破裂に、震えるような細かい潰れを混ぜる。"
              "少しずらして連続で鳴る",
        gain_db=-4.0,
        reverb_send=0.15,
        drive=1.5,
        layers=(
            Layer("sine", dur=0.2, f0=400.0, f1=90.0, pitch_tau=0.03, gain=0.6, tau=0.07),  # ブッ
            Layer("noise", dur=0.3, gain=1.0, tau=0.06, resonators=((600.0, 3.0), (1300.0, 4.0, 0.6)),
                  lowpass_sweep=(6000.0, 400.0), gate_rate=45.0, gate_depth=0.6),  # チュ
            Layer("sine", dur=0.08, start=0.14, f0=900.0, f1=1400.0, pitch_tau=0.02, gain=0.12, tau=0.02),  # 滴る
        ),
    ),
    "se_request_arrive": SeDef(
        notes="新しい申請が届いたとき。書類が滑り込む「スッ」のあと、机の呼び鈴「チン」。1プレイに十数回鳴るので小さめ",
        gain_db=-6.0,
        reverb_send=0.2,
        layers=(
            Layer("noise", dur=0.15, attack=0.02, gain=0.4, tau=0.05, highpass_hz=2500.0,
                  lowpass_sweep=(4000.0, 9000.0)),  # スッ
            Layer("noise", dur=0.005, start=0.06, gain=0.3, tau=0.001, highpass_hz=4000.0),  # 呼び鈴を叩く「チ」
            Layer("sine", dur=1.2, start=0.06, f0=2350.0, attack=0.002, gain=0.6, tau=0.35),  # ン(鐘の響き。非整数倍を重ねる)
            Layer("sine", dur=0.4, start=0.06, f0=2350.0 * 2.76, attack=0.002, gain=0.15, tau=0.1),
        ),
    ),
    "se_judge_ok": SeDef(
        notes="判定が正解のとき。木琴の駆け上がる3音「ポロリン」(C6・E6・G6)。曲と同じ木の音で明るく",
        gain_db=-4.0,
        reverb_send=0.2,
        layers=(
            *_xylo_note(1046.5, 0.0),
            *_xylo_note(1318.5, 0.06),
            *_xylo_note(1568.0, 0.12),
        ),
    ),
    "se_judge_miss": SeDef(
        notes="判定がミスのとき。スライドホイッスルが落ちる「ヒュ〜ン」のあと、低い木の「ポテッ」。"
              "インゲームの曲のスライドホイッスル(1周の終わりに吹き上がる)の逆向きで、間抜けに失敗を知らせる",
        gain_db=-4.0,
        reverb_send=0.2,
        layers=(
            Layer("sine", dur=0.45, f0=1600.0, f1=450.0, pitch_exp=True, attack=0.02, tau=30.0, release=0.06,
                  vibrato_rate=6.0, vibrato_depth=0.25),
            Layer("noise", dur=0.45, attack=0.02, tau=30.0, release=0.06, gain=0.12, resonators=((1000.0, 3.0),)),
            *_wood_tick(420.0, 0.45),  # ポテッ
            Layer("sine", dur=0.15, start=0.45, f0=140.0, f1=80.0, pitch_tau=0.01, gain=0.5, tau=0.04),
        ),
    ),
    "se_penalty": SeDef(
        notes="ペナルティ「-3秒」。時計の木の「コッコッコッ」を3回、下がりながら鳴らし(3秒ぶん減る)、最後に「ボフッ」と沈む",
        gain_db=-4.0,
        reverb_send=0.15,
        layers=(
            *_wood_tick(1800.0, 0.0),
            *_wood_tick(1450.0, 0.08),
            *_wood_tick(1150.0, 0.16),
            Layer("sine", dur=0.25, start=0.26, f0=110.0, f1=55.0, pitch_tau=0.02, gain=0.8, tau=0.08),  # ボフッ
            Layer("noise", dur=0.1, start=0.26, gain=0.5, tau=0.04, lowpass_hz=600.0),
        ),
    ),
    "se_monitor_static": SeDef(
        notes="着弾の衝撃でモニターが乱れる間の砂嵐「ザーッ」。ImpactRoomFx の GLITCH_TIME(2.5秒)に合わせ、"
              "最初が一番強く、だんだん弱まる。速さの違う2つの断続を重ねて、映ったり乱れたりする不規則さを出す。"
              "ブラウン管の「ブーン」という唸りを薄く敷く",
        gain_db=-6.0,
        reverb_send=0.05,
        layers=(
            Layer("noise", dur=0.03, gain=0.9, tau=0.006, lowpass_hz=3000.0),  # 乱れ始めの「バツッ」
            Layer("noise", dur=2.6, attack=0.005, gain=0.8, tau=1.4, release=0.3, highpass_hz=400.0, lowpass_hz=6000.0,
                  gate_rate=9.0, gate_depth=0.6),
            Layer("noise", dur=2.6, attack=0.005, gain=0.6, tau=1.4, release=0.3, highpass_hz=1500.0,
                  gate_rate=13.7, gate_depth=0.5),
            Layer("noise", dur=2.6, gain=0.3, tau=1.0, release=0.3, highpass_hz=2000.0, crush=8, gate_rate=31.0,
                  gate_depth=0.9),  # パチパチ
            Layer("saw", dur=2.6, f0=60.0, gain=0.15, tau=1.4, release=0.3, lowpass_hz=400.0),  # ブーン
        ),
    ),
    "se_work_end": SeDef(
        notes="業務終了！の帯。審判の笛「ピッ、ピッ、ピーーッ」。帯が出て消える約2.5秒の前半で鳴り終える",
        gain_db=-4.0,
        reverb_send=0.25,
        layers=_referee_whistle(),
    ),
    # ---- リザルト ----
    "se_result_item": SeDef(
        notes="リザルトの項目が出るたび。判子を押すような「ダンッ」。項目の数だけ続けて鳴る",
        gain_db=-4.0,
        reverb_send=0.15,
        layers=(
            Layer("sine", dur=0.3, f0=160.0, f1=50.0, pitch_tau=0.03, gain=1.0, tau=0.09),
            Layer("noise", dur=0.12, gain=0.6, tau=0.03, lowpass_hz=3000.0),
            Layer("pulse", dur=0.05, f0=1200.0, f1=600.0, pitch_tau=0.01, duty=0.25, gain=0.3, tau=0.02),
        ),
    ),
    "se_achieve": SeDef(
        notes="称号が出るとき。和太鼓の「ドドンッ!」。1打目は小さく、0.13 秒後の2打目に低音とシンバルを足して決める",
        gain_db=-1.0,
        reverb_send=0.35,
        drive=1.4,
        layers=(
            *_taiko(0.0, 0.6, is_big=False),
            *_taiko(0.13, 1.0, is_big=True),
        ),
    ),
    # ---- 発射の演出 ----
    "se_rocket_launch": SeDef(
        notes="点火〜上昇。『ボッ』の点火のあと、噴射の轟音が膨らみ、画面の外へ遠ざかるにつれて薄れる。"
              "墜落のときは Unity 側で途中から音量を絞る",
        gain_db=-2.0,
        reverb_send=0.2,
        layers=(
            # 点火の「ボッ」
            Layer("sine", dur=0.8, f0=140.0, f1=38.0, pitch_tau=0.06, gain=0.9, tau=0.25),
            Layer("noise", dur=0.5, gain=0.6, tau=0.12, lowpass_sweep=(4000.0, 300.0)),
            # 噴射の轟音。立ち上がりを遅くして「膨らむ」ようにし、長い tau で上昇の間ずっと鳴らす
            Layer("noise", dur=7.0, start=0.15, attack=0.6, gain=0.9, tau=3.5, lowpass_hz=900.0),
            Layer("noise", dur=7.0, start=0.3, attack=1.0, gain=0.45, tau=2.5, lowpass_sweep=(600.0, 2500.0),
                  highpass_hz=300.0),
            # 燃焼のばらつき。低域を細かく断続させて「バリバリ」を出す
            Layer("noise", dur=6.5, start=0.2, attack=0.4, gain=0.5, tau=3.0, lowpass_hz=250.0,
                  gate_rate=22.0, gate_depth=0.45),
        ),
    ),
    "se_rocket_malfunction": SeDef(
        notes="墜落の兆し。『バスン』という破裂と、咳き込むように途切れる噴射。噴射の轟音を絞るのと同時に鳴らす",
        gain_db=-1.0,
        reverb_send=0.25,
        drive=1.6,
        layers=(
            Layer("noise", dur=0.35, gain=1.0, tau=0.08, lowpass_sweep=(7000.0, 600.0)),
            Layer("sine", dur=0.5, f0=220.0, f1=55.0, pitch_tau=0.04, gain=0.8, tau=0.15),
            # 途切れる噴射。断続を深くして「ボッ、ボボッ」と咳き込ませる
            Layer("noise", dur=1.6, start=0.25, attack=0.02, gain=0.7, tau=0.6, lowpass_hz=700.0,
                  gate_rate=7.0, gate_depth=0.9),
            # 機体が軋む金属音(非整数倍の sine を下げていく)
            Layer("sine", dur=1.2, start=0.1, f0=620.0, f1=380.0, pitch_exp=True, gain=0.18, tau=0.5),
            Layer("sine", dur=1.2, start=0.1, f0=1711.0, f1=1049.0, pitch_exp=True, gain=0.10, tau=0.4),
        ),
    ),
    "se_crash_explosion": SeDef(
        notes="墜落の爆発。派手な大爆発のあと、2発目・3発目の誘爆が続く。約3.5秒。"
              "低音を強めるため、高域の破裂を控えめにし、35〜60Hz の sine と 200Hz 以下のノイズの塊を足している",
        gain_db=0.0,
        reverb_send=0.35,
        drive=1.8,
        layers=(
            # 1発目
            Layer("noise", dur=0.06, gain=0.5, tau=0.015, highpass_hz=2500.0),
            Layer("noise", dur=3.0, gain=0.8, attack=0.002, tau=0.7, lowpass_sweep=(5000.0, 120.0)),
            Layer("sine", dur=2.4, f0=110.0, f1=38.0, pitch_tau=0.25, gain=1.0, tau=0.8),
            Layer("sine", dur=2.8, f0=60.0, f1=36.0, pitch_tau=0.4, gain=0.9, tau=1.0),  # 腹に来る芯
            Layer("noise", dur=2.6, gain=0.9, attack=0.005, tau=0.8, lowpass_hz=160.0),  # 低い地鳴りの塊
            Layer("pulse", dur=0.6, f0=500.0, f1=50.0, pitch_tau=0.12, duty=0.5, gain=0.25, tau=0.18, crush=4,
                  lowpass_hz=3500.0),
            # 誘爆。1発目より小さく、少しずつこもらせる
            Layer("noise", dur=1.6, start=0.45, gain=0.6, tau=0.35, lowpass_sweep=(3500.0, 150.0)),
            Layer("sine", dur=1.4, start=0.45, f0=95.0, f1=36.0, pitch_tau=0.15, gain=0.85, tau=0.45),
            Layer("noise", dur=1.4, start=1.05, gain=0.45, tau=0.3, lowpass_sweep=(2500.0, 120.0)),
            Layer("sine", dur=1.2, start=1.05, f0=85.0, f1=35.0, pitch_tau=0.15, gain=0.7, tau=0.4),
        ),
    ),
    "se_missile_incoming": SeDef(
        notes="ミサイルの飛来。高い所から下がってくる鋭い『ヒュイィィ』。2.6秒(LaunchSequences の FALL_TIME)で着弾に合わせる。"
              "鋭さは、高い開始音・少しずらした2本の sine のうなり・細い矩形波の倍音・高域だけの風切りで出す",
        gain_db=-3.0,
        reverb_send=0.2,
        layers=(
            # 落ちてくる笛のような音。等比で下げ、少し揺らして空気を切る感じを出す
            Layer("sine", dur=2.6, f0=3800.0, f1=700.0, pitch_exp=True, attack=0.25, gain=0.6, tau=8.0,
                  vibrato_rate=11.0, vibrato_depth=0.15),
            # 1.2% ずらしてうなりを作り、金切り声のように聞かせる
            Layer("sine", dur=2.6, f0=3846.0, f1=708.0, pitch_exp=True, attack=0.25, gain=0.35, tau=8.0),
            Layer("pulse", dur=2.6, f0=3800.0, f1=700.0, pitch_exp=True, duty=0.125, attack=0.25, gain=0.1, tau=8.0,
                  highpass_hz=1500.0, lowpass_hz=9000.0),
            # 風切り。高域だけを残し、だんだん近づくように開いていく
            Layer("noise", dur=2.6, attack=1.2, gain=0.4, tau=8.0, lowpass_sweep=(1500.0, 9000.0), highpass_hz=1500.0),
        ),
    ),
    "se_missile_impact": SeDef(
        notes="ミサイルの着弾。超ド派手。空気が裂ける破裂のあと、長い地響きと、遠くの山に跳ね返る轟音。約8秒。"
              "墜落の爆発より、長く・低く・荒くする。低音は 30〜60Hz の sine と 140Hz 以下の地響きで出す",
        gain_db=0.0,
        reverb_send=0.4,
        drive=2.4,
        echo_repeats=3,
        echo_delay=0.42,
        echo_feedback=0.45,
        echo_darken_hz=900.0,
        layers=(
            # 空気が裂ける最初の破裂
            Layer("noise", dur=0.1, gain=0.6, tau=0.02, highpass_hz=1800.0),
            Layer("noise", dur=5.0, gain=0.8, attack=0.002, tau=1.4, lowpass_sweep=(7000.0, 60.0)),
            # 腹に来る「ドォォン」。普通の爆発より低く、長く伸ばす
            Layer("sine", dur=5.0, f0=80.0, f1=32.0, pitch_tau=0.5, gain=1.0, tau=1.6),
            Layer("sine", dur=5.5, f0=55.0, f1=30.0, pitch_tau=0.8, gain=0.9, tau=2.0),
            Layer("sine", dur=3.0, f0=160.0, f1=40.0, pitch_tau=0.3, gain=0.5, tau=0.8),
            Layer("pulse", dur=1.0, f0=400.0, f1=40.0, pitch_tau=0.2, duty=0.5, gain=0.25, tau=0.3, crush=5,
                  lowpass_hz=3000.0),
            # 長い地響き。低域だけを細かく揺らして、管制室ごと震えている感じを出す
            Layer("noise", dur=8.0, start=0.2, attack=0.3, gain=1.0, tau=3.0, lowpass_hz=140.0,
                  gate_rate=13.0, gate_depth=0.35),
            # 遅れて届く大きな2発目(衝撃波)
            Layer("noise", dur=3.0, start=0.7, gain=0.7, tau=0.8, lowpass_sweep=(4000.0, 80.0)),
            Layer("sine", dur=3.0, start=0.7, f0=65.0, f1=30.0, pitch_tau=0.4, gain=0.9, tau=1.1),
        ),
    ),
    "se_alarm": SeDef(
        notes="着弾後の警報。サイレンの雄叫び。一気に回り上がったら上下せずに『うわああああああん』と伸ばし、最後は音程を保ったまま消える。"
              "ノコギリ波に『あ』の母音の共鳴(700・1150・2600Hz)を掛けて叫び声のようにし、"
              "こもった所から開いていくフィルタで『ぐわーん』と広げる。ImpactRoomFx が2回続けて鳴らす",
        gain_db=-4.0,
        reverb_send=0.45,
        drive=1.3,
        layers=(
            Layer("saw", dur=3.0, f0=150.0, f1=620.0, pitch_tau=0.25, attack=0.15, gain=0.6, tau=30.0, release=0.9,
                  resonators=((700.0, 4.0), (1150.0, 5.0, 0.7), (2600.0, 6.0, 0.3)), lowpass_sweep=(800.0, 4000.0),
                  vibrato_rate=5.0, vibrato_depth=0.1),
            Layer("saw", dur=3.0, f0=152.0, f1=628.0, pitch_tau=0.25, attack=0.15, gain=0.45, tau=30.0, release=0.9,
                  resonators=((700.0, 4.0), (1150.0, 5.0, 0.7), (2600.0, 6.0, 0.3)), lowpass_sweep=(800.0, 4000.0)),
            Layer("triangle", dur=3.0, f0=75.0, f1=310.0, pitch_tau=0.25, attack=0.15, gain=0.4, tau=30.0, release=0.9),
        ),
    ),
}
