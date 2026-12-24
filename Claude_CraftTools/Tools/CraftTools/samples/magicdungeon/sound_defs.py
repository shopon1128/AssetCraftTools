"""実例: MagicDungeon(見下ろしの地下迷宮を探索するアクション)の SE 61個と BGM 6曲.

出典: MagicDungeon2 の Tools/CraftData/sound_defs.py(2026-12-24 取り込み。定義は全部そのまま)。
4つ目の曲の手本で、ほかの3つに無い次の書き方が分かる:
    曲: 叩く板(mallet)と吹く楽器(wind)・自作の板(MalletPreset)・石の地下室の残響(space="dungeon")・よれるオルゴール
        (wow_cents)・小節線「|」付きのメロディ・バスの歪み(drive)・曲どうしの音量差(gain_db)・全曲で使い回すバスの表(_buses)
    SE: 攻撃音を役割の部品(_slash 斬る・_crunch 潰す・_bone 骨・_thump 低い衝撃・_metal 金属・_wood 木)に分けて組み立てる・
        層ごとの歪みと左右の移動・連打される音の変奏(_2・_3)・互いに似ない魔法20種・落下と着弾を分けた遅い攻撃

**音色・曲をそのまま写さない。** 手本から借りるのは書き方だけ。楽器は、そのプロジェクトの「音の方針」で決める。

この音に決まるまでの経緯:
    1回目: 魔法20種すべてに共通の芯(弾む「ぷに」+自然音)を入れた → 「どれも同じような波形」
    2回目: 全体を「可愛い・ぷにぷに・歪みなし」でそろえた → 可愛すぎて、できあがった絵に合わなかった
    3回目: 方針を下のものに変え、BGM 6曲と SE 61個を全部作り直した(この定義)

書き出し(動作確認):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py \
        --defs Tools/CraftTools/samples/magicdungeon/sound_defs.py --out <一時フォルダ>

音の方針(2026-12-13 作者決定。旧「可愛い・ポップ前面/ぷにぷに/歪みなし」は廃止):
    作風: 可愛い × サディスティック(暴力的)。おもちゃ箱の楽器(木琴・トイピアノ・オルゴール・
        ファゴット・ピチカート)は残すが、短調・半音・減和音・低い音域・速い刻み・歪みで
        「可愛いのに追い詰めてくる」側へ倒す。絵に対して「ぷに」は合わなかったので捨てる。
    BGM: タイトル/探索/モンスターハウス/小ボス/中ボス(5層)/ラスボス(10層)の6曲。
        ボスが格上になるほど太鼓・キック・弦・鐘と歪みを増やす。
    SE: 攻撃はがっつり攻撃音らしく。斬る(帯域を落とすノイズ+左右移動)、潰す(母音共鳴+gate+歪み)、
        骨(高いQの共鳴 crackle)、低い衝撃を層で分ける。連打音はバリエーションを回す。
        魔法20種は共通の芯を持たず、素材・帯域・時間形・リズム・空間で分ける(可愛い楽器の一言は入れない)。
    UI: カーソル/決定/キャンセル/開く/閉じる/タブ/エラー/確定/引き直し/入れ替え/刻みを分ける。
    メテオ: se_meteor は落下音だけ。着弾は se_meteor_impact を実際の着弾時刻に鳴らす(音に時刻を埋め込まない)。
"""

from __future__ import annotations

from dataclasses import replace

from sound_api import (  # noqa: F401
    Arp, Bass, Bus, Comp, Drums, Instrument, Layer, MalletPreset, Melody, Pad,
    SeDef, Section, Song, last_bar, once, shift_octave,
)

# ---------------------------------------------------------------------------
# 音色
# ---------------------------------------------------------------------------

TOY_PIANO_PRESET = MalletPreset(((1.0, 1.0, 1.0), (2.01, 0.3, 2.0), (5.4, 0.12, 5.0)), 0.45, 0.003, 9.0)

XYLO = Instrument(wave="mallet", mallet="xylophone", mallet_decay=0.34, mallet_brightness=0.78, volume=0.13,
                  attack=0.001, decay=0.08, sustain=1.0, release=0.12)
XYLO_SOFT = replace(XYLO, mallet_decay=0.75, mallet_brightness=0.45, volume=0.11)
MUSICBOX = Instrument(wave="mallet", mallet="musicbox", mallet_decay=1.15, mallet_brightness=0.42, volume=0.10,
                      attack=0.001, decay=0.1, sustain=1.0, release=0.5)
TOY = Instrument(wave="mallet", mallet=TOY_PIANO_PRESET, mallet_decay=0.42, mallet_brightness=0.62, volume=0.055,
                 attack=0.001, decay=0.08, sustain=1.0, release=0.1)
GLOCK = Instrument(wave="mallet", mallet="glockenspiel", mallet_decay=0.9, mallet_brightness=0.8, volume=0.05,
                   attack=0.001, decay=0.08, sustain=1.0, release=0.35)
BELL = Instrument(wave="mallet", mallet="bell", mallet_decay=2.8, mallet_brightness=0.55, volume=0.11,
                  attack=0.001, decay=0.1, sustain=1.0, release=1.0)
BASSOON = Instrument(wave="wind", wind="bassoon", volume=0.16, attack=0.012, decay=0.06, sustain=0.5, release=0.05,
                     vibrato_rate=5.0, vibrato_depth=0.05, vibrato_delay=0.25)
BASSOON_LONG = Instrument(wave="wind", wind="bassoon", volume=0.14, attack=0.05, decay=0.2, sustain=0.85, release=0.18,
                          vibrato_rate=4.6, vibrato_depth=0.09, vibrato_delay=0.22)
CELLO = Instrument(wave="bowed", bow_body=2.2, volume=0.17, attack=0.055, decay=0.2, sustain=0.82, release=0.22,
                   vibrato_rate=5.2, vibrato_depth=0.11, vibrato_delay=0.18)
STRINGS = Instrument(wave="bowed", bow_body=1.25, detune_cents=9.0, volume=0.065, attack=0.32, decay=0.4,
                     sustain=0.9, release=0.5, vibrato_rate=4.8, vibrato_depth=0.07, vibrato_delay=0.3)
PIZZ = Instrument(wave="pluck", volume=0.32, attack=0.002, decay=0.16, sustain=0.55, release=0.12,
                  pluck_damping=0.986, pluck_brightness=0.48)
BASS_PLUCK = Instrument(wave="pluck", volume=0.40, attack=0.002, decay=0.22, sustain=0.6, release=0.14,
                        pluck_damping=0.992, pluck_brightness=0.30)
HARPSI = Instrument(wave="pluck", volume=0.11, attack=0.001, decay=0.12, sustain=0.5, release=0.1,
                    pluck_damping=0.994, pluck_brightness=0.85)

# ---------------------------------------------------------------------------
# 自作打楽器(1打)。Bus.drive で唸らせる前提で、素材は素直に作る
# ---------------------------------------------------------------------------

TAIKO = SeDef(layers=(
    Layer("sine", dur=0.65, f0=128.0, f1=52.0, pitch_tau=0.035, tau=0.26, drive=1.5),
    Layer("sine", dur=0.4, f0=196.0, f1=98.0, pitch_tau=0.03, tau=0.13, gain=0.35),
    Layer("noise", dur=0.09, tau=0.018, lowpass_hz=950.0, resonators=((185.0, 6.0), (330.0, 5.0, 0.6)), gain=0.8),
), notes="和太鼓。皮の張りと低い沈み")
FRAME = SeDef(layers=(
    Layer("noise", dur=0.16, tau=0.035, lowpass_hz=2600.0, resonators=((245.0, 7.0), (540.0, 6.0, 0.7)), drive=1.4),
    Layer("sine", dur=0.18, f0=205.0, f1=96.0, pitch_tau=0.025, tau=0.07, gain=0.8),
), notes="枠太鼓の平手打ち")
BONE = SeDef(layers=(
    Layer("crackle", dur=0.14, tau=0.045, density=110.0, resonators=((920.0, 16.0), (1750.0, 14.0, 0.7), (2650.0, 12.0, 0.45)), gain=0.9),
    Layer("noise", dur=0.05, tau=0.01, highpass_hz=2600.0, gain=0.55),
), notes="骨が当たるカタカタ")
CHAIN = SeDef(layers=(
    Layer("crackle", dur=0.22, tau=0.07, density=150.0, resonators=((3250.0, 30.0), (4750.0, 28.0, 0.7), (6150.0, 24.0, 0.45)), gain=0.75),
    Layer("noise", dur=0.12, tau=0.03, highpass_hz=6500.0, gain=0.35),
), notes="鎖のチャリッ")
WOOD = SeDef(layers=(
    Layer("noise", dur=0.07, tau=0.009, resonators=((1480.0, 18.0), (3550.0, 10.0, 0.4))),
    Layer("sine", dur=0.06, f0=1560.0, f1=1480.0, pitch_tau=0.004, tau=0.018, gain=0.45),
), notes="木のカッ")

def _buses(**over):
    base = {
        "xylo": Bus(XYLO, pan=0.12, reverb_send=0.16),
        "toy": Bus(TOY, pan=-0.32, reverb_send=0.12),
        "bassoon": Bus(BASSOON, pan=0.28, reverb_send=0.14, gain=1.25, drive=1.15),
        "cello": Bus(CELLO, pan=-0.18, reverb_send=0.22, drive=1.2),
        "strings": Bus(STRINGS, pan=0.0, reverb_send=0.3, highpass_hz=180.0),
        "pizz": Bus(PIZZ, pan=-0.08, lowpass_hz=2600.0, reverb_send=0.1, gain=1.1),
        "bass": Bus(BASS_PLUCK, pan=0.0, lowpass_hz=1400.0, reverb_send=0.06, drive=1.25),
        "harpsi": Bus(HARPSI, pan=0.34, reverb_send=0.18),
        "glock": Bus(GLOCK, pan=0.42, reverb_send=0.28),
        "bell": Bus(BELL, pan=-0.25, reverb_send=0.38),
        "taiko": Bus(drum=TAIKO, gain=0.75, reverb_send=0.18),
        "frame": Bus(drum=FRAME, gain=0.55, pan=0.18, reverb_send=0.12),
        "bone": Bus(drum=BONE, gain=0.30, pan=-0.3, reverb_send=0.1),
        "chain": Bus(drum=CHAIN, gain=0.22, pan=0.38, reverb_send=0.16),
        "wood": Bus(drum=WOOD, gain=0.28, pan=0.3, reverb_send=0.1),
        "kick": Bus(gain=0.8, reverb_send=0.05),
        "snare": Bus(gain=0.42, pan=-0.08, reverb_send=0.14),
        "hat": Bus(gain=0.20, pan=0.3),
        "crash": Bus(gain=0.30, pan=-0.2, reverb_send=0.3),
    }
    base.update(over)
    return base

# ---------------------------------------------------------------------------
# タイトル: 壊れかけたオルゴール。Dマイナー 84BPM 16小節 ≒46秒
# ---------------------------------------------------------------------------
_TITLE_BOX_A = (
    "D5:4 F5:2 A5:2 r:2 G5:2 F5:4 | E5:4 C#5:2 E5:2 A5:4 r:4 | "
    "D5:4 F5:2 A5:2 Bb5:2 A5:2 G5:4 | F5:2 E5:2 D5:4 r:8"
)
_TITLE_BOX_B = (
    "A4:4 C#5:2 E5:2 r:2 F5:2 E5:4 | D5:4 Bb4:2 D5:2 G5:4 r:4 | "
    "F5:4 E5:2 D5:2 C#5:2 D5:2 E5:4 | A4:8 r:8"
)
BGM_TITLE = Song(
    name="bgm_title", bpm=84.0, space="dungeon", reverb_decay=2.0, wow_cents=13.0, wow_rate=0.32,
    buses=_buses(
        xylo=Bus(MUSICBOX, pan=0.08, reverb_send=0.34),
        bassoon=Bus(BASSOON_LONG, pan=0.25, reverb_send=0.28, gain=0.9),
    ),
    sections=[
        Section("A", ["Dm", "A7", "Bb", "Gm"], parts={
            "xylo": Melody(_TITLE_BOX_A),
            "toy": Arp("0.2.4.2.0.2.4.6.", 4),
            "pizz": Bass("R.......F.......", 2),
            "bell": Melody("D4:16 | r:16 | r:16 | r:16"),
        }),
        Section("B", ["Dm", "Bb", "Gm", "A7"], parts={
            "xylo": Melody(_TITLE_BOX_B),
            "bassoon": Melody("r:16 | D3:6 F3:2 A3:4 r:4 | G3:6 Bb3:2 A3:4 r:4 | E3:8 r:8"),
            "toy": Arp("0.2.4.2.0.2.4.6.", 4),
            "strings": Pad(3, voice_lead=True),
            "pizz": Bass("R.......F.......", 2),
        }),
        Section("A2", ["Dm", "A7", "Bb", "A7"], parts={
            "xylo": Melody(_TITLE_BOX_A),
            "glock": Melody("r:12 A6:2 r:2 | r:16 | r:12 Bb6:2 r:2 | r:10 C#6:2 E6:4"),
            "toy": Arp("0.2.4.2.0.2.4.6.", 4),
            "strings": Pad(3, voice_lead=True),
            "pizz": Bass("R.......F.......", 2),
            "bell": Melody("r:16 | r:16 | r:16 | A3:16"),
        }),
        Section("C", ["Gm", "Dm", "Bb", "A7"], parts={
            "xylo": Melody("Bb4:4 D5:2 G5:2 r:2 F5:2 D5:4 | F5:4 E5:2 D5:2 C#5:4 r:4 | D5:4 F5:2 Bb5:2 A5:2 G5:2 F5:4 | E5:8 r:8"),
            "bassoon": Melody("G2:8 r:8 | D3:8 r:8 | Bb2:8 r:8 | A2:8 r:8"),
            "toy": Arp("0..2..4..2..0...", 4),
            "strings": Pad(3, voice_lead=True),
            "pizz": Bass("R...............", 2),
        }),
    ],
)

# ---------------------------------------------------------------------------
# 探索: Aマイナー 132BPM 24小節 ≒44秒。木琴の主題を半音でねじり、骨と枠太鼓で刻む
# ---------------------------------------------------------------------------
_EXP_HEAD = (
    "A4:2 C5:2 E5:2 r:2 D#5:2 E5:2 r:4 | G5:2 r:2 E5:2 C5:2 D5:4 r:4 | "
    "F5:2 E5:2 D5:2 r:2 C#5:2 D5:2 r:4 | E5:2 r:2 B4:2 r:2 G#4:4 r:4 | "
)
_EXP_A = _EXP_HEAD + "A4:2 C5:2 F5:2 r:2 E5:2 D5:2 C5:4 | B4:2 r:2 G#4:2 r:2 E4:4 r:4 | A4:2 C5:2 E5:2 r:2 G5:2 E5:2 D5:4 | B4:2 r:2 G#4:2 r:2 E4:8"
_EXP_A2 = _EXP_HEAD + "A4:2 C5:2 E5:2 A5:2 G5:2 E5:2 D5:4 | C5:2 B4:2 A4:4 r:8 | A4:2 C5:2 F5:2 r:2 E5:2 D5:2 C5:4 | B4:2 r:2 G#4:2 r:2 E4:8"
_EXP_RHYTHM = {
    "toy": Comp("..x...x...x...x.", 4),
    "bass": Bass("R.R.R.O.R.R.R.O.", 1),
    "frame": Drums("x...6...x...6..."),
    "bone": Drums("..3...3...3...3."),
}
BGM_EXPLORE = Song(
    name="bgm_explore", bpm=132.0, space="dungeon", reverb_decay=1.35,
    buses=_buses(),
    sections=[
        Section("A", ["Am", "Am", "F", "E7", "Am", "G", "F", "E7"], parts={
            "xylo": Melody(_EXP_A),
            "bassoon": Melody("r:16 | r:8 E3:2 G#3:2 B3:2 r:2 | r:16 | r:8 B2:2 D3:2 F3:2 r:2 | r:16 | r:16 | r:16 | r:8 B2:2 D3:2 F3:2 r:2"),
            **_EXP_RHYTHM,
        }),
        Section("A2", ["Am", "Am", "F", "E7", "Am", "G", "F", "E7"], parts={
            "xylo": Melody(_EXP_A2),
            "glock": Melody("r:14 E6:2 | r:16 | r:14 F6:2 | r:16 | r:12 A6:2 G6:2 | r:14 B5:2 | r:14 E6:2 | r:14 B5:2"),
            "bassoon": Melody("r:16 | r:8 E3:2 G#3:2 B3:2 r:2 | r:16 | r:8 B2:2 D3:2 F3:2 r:2 | r:16 | r:16 | r:16 | r:8 B2:2 D3:2 F3:2 r:2"),
            "chain": Drums("..............3."),
            **_EXP_RHYTHM,
        }),
        Section("B", ["Dm", "E7", "Am", "Am", "F", "Dm", "E7", "E7"], parts={
            "cello": Melody(
                "D4:6 r:2 F4:2 E4:2 D4:4 | B3:6 r:2 G#3:2 B3:2 E4:4 | "
                "C4:6 r:2 B3:2 A3:2 G#3:4 | A3:12 r:4 | "
                "F4:6 r:2 E4:2 D4:2 C#4:4 | D4:6 r:2 C#4:2 D4:2 F4:4 | "
                "E4:4 D4:2 B3:2 G#3:4 B3:4 | E4:12 r:4"
            ),
            "xylo": Melody(
                "r:12 D6:2 C#6:2 | r:12 B5:2 G#5:2 | r:12 C6:2 B5:2 | r:14 A5:2 | "
                "r:12 F6:2 E6:2 | r:12 D6:2 C#6:2 | r:8 E6:2 D6:2 B5:2 G#5:2 | r:14 E6:2"
            ),
            "toy": Comp("......x.......x.", 4),
            "bass": Bass("R...R...F...R...", 1),
            "taiko": Drums("x..............."),
            "wood": Drums("x...x...x...x..."),
            "bone": Drums("....3.......3..."),
        }),
    ],
)

# ---------------------------------------------------------------------------
# モンスターハウス: Aマイナー 168BPM 16小節 ≒23秒。半音で駆け回り、鎖が鳴る
# ---------------------------------------------------------------------------
_MH_RUN1 = "A5:1 Bb5:1 B5:1 C6:1 B5:1 Bb5:1 A5:1 G#5:1 A5:2 r:2 E5:2 r:2 | F5:1 F#5:1 G5:1 G#5:1 A5:1 G#5:1 G5:1 F#5:1 F5:2 r:2 D5:2 r:2"
_MH_RUN2 = "E5:1 F5:1 F#5:1 G5:1 G#5:1 A5:1 Bb5:1 B5:1 C6:2 r:2 B5:2 r:2 | A5:1 G#5:1 A5:1 Bb5:1 B5:1 Bb5:1 A5:1 G#5:1 E5:4 r:4"
BGM_MONSTER_HOUSE = Song(
    name="bgm_monster_house", bpm=168.0, gain_db=-3.0, space="dungeon", reverb_decay=1.0,
    buses=_buses(),
    sections=[
        Section("A", ["Am", "F", "E7", "Am", "Am", "F", "E7", "Am"], parts={
            "xylo": Melody(_MH_RUN1 + " | " + _MH_RUN2 + " | " + _MH_RUN1 + " | " + _MH_RUN2),
            "bassoon": Melody("A2:2 r:2 A2:2 r:2 E3:2 r:2 A2:2 r:2 | F2:2 r:2 F2:2 r:2 C3:2 r:2 F2:2 r:2 | E2:2 r:2 E2:2 r:2 B2:2 r:2 E3:2 r:2 | A2:2 r:2 A2:2 r:2 E3:4 r:4 | " * 2),
            "bass": Bass("R.R.R.R.R.R.R.R.", 1),
            "kick": Drums("x...x...x...x..."),
            "snare": Drums("....x.......x..."),
            "hat": Drums("5.5.5.5.5.5.5.55"),
            "chain": Drums("..4...4...4...4."),
            "toy": Comp("x.x.x.x.x.x.x.x.", 4),
        }),
        Section("B", ["Dm", "E7", "Am", "G#dim", "Dm", "E7", "Am", "E7"], parts={
            "xylo": Melody(_MH_RUN2 + " | " + _MH_RUN1 + " | " + _MH_RUN2 + " | A5:2 Bb5:2 B5:2 C6:2 D6:2 C6:2 B5:2 G#5:2 | E6:4 D6:2 B5:2 G#5:4 r:4"),
            "cello": Melody("D3:4 r:4 A3:4 r:4 | B2:4 r:4 E3:4 r:4 | C3:4 r:4 E3:4 r:4 | G#2:4 r:4 B2:4 r:4 | D3:4 r:4 A3:4 r:4 | B2:4 r:4 E3:4 r:4 | A2:4 r:4 E3:4 r:4 | B2:8 r:8"),
            "bass": Bass("R.R.R.R.R.R.R.R.", 1),
            "kick": Drums("x..x..x.x..x..x."),
            "snare": Drums("....x.......x..7"),
            "hat": Drums("5.5.5.5.5.5.5.55"),
            "taiko": Drums("x.......x......."),
            "chain": Drums("4...4...4...4..."),
        }),
    ],
)

# ---------------------------------------------------------------------------
# 小ボス: Dマイナー 150BPM 16小節 ≒26秒
# ---------------------------------------------------------------------------
_SMALL_RIFF = (
    "D5:2 r:2 F5:2 r:2 A5:2 G5:2 F5:4 | E5:2 r:2 C#5:2 r:2 E5:2 D5:2 C#5:4 | "
    "D5:2 r:2 F5:2 r:2 Bb5:2 A5:2 G5:4 | F5:2 E5:2 D5:2 C#5:2 D5:8"
)
BGM_SMALL_BOSS = Song(
    name="bgm_small_boss", bpm=150.0, gain_db=-2.0, space="dungeon", reverb_decay=1.25,
    buses=_buses(),
    sections=[
        Section("A", ["Dm", "A7", "Bb", "A7", "Dm", "A7", "Bb", "A7"], parts={
            "xylo": Melody(_SMALL_RIFF + " | " + _SMALL_RIFF),
            "bassoon": Melody("D3:2 r:2 D3:2 r:2 F3:2 r:2 A3:2 r:2 | E3:2 r:2 E3:2 r:2 C#3:2 r:2 E3:2 r:2 | Bb2:2 r:2 Bb2:2 r:2 D3:2 r:2 F3:2 r:2 | A2:2 r:2 A2:2 r:2 E3:4 r:4 | " * 2),
            "bass": Bass("R.R.R.R.R.R.R.R.", 1),
            "taiko": Drums("x.....x.x......."),
            "frame": Drums("....x.......x..."),
            "bone": Drums("..3...3...3...3."),
            "toy": Comp("..x...x...x...x.", 4),
        }),
        Section("B", ["Gm", "Dm", "Eb", "A7", "Gm", "Dm", "Bb", "A7"], parts={
            "cello": Melody("G3:6 r:2 Bb3:2 A3:2 G3:4 | F3:6 r:2 E3:2 F3:2 A3:4 | Eb4:6 r:2 D4:2 C4:2 Bb3:4 | C#4:6 r:2 E4:2 D4:2 C#4:4 | G3:6 r:2 Bb3:2 A3:2 G3:4 | F3:6 r:2 E3:2 F3:2 A3:4 | Bb3:4 A3:2 G3:2 F3:4 E3:4 | A3:12 r:4"),
            "xylo": Melody("r:12 D6:2 Bb5:2 | r:12 A5:2 F5:2 | r:12 Eb6:2 D6:2 | r:12 C#6:2 E6:2 | r:12 D6:2 Bb5:2 | r:12 A5:2 F5:2 | r:8 Bb5:2 A5:2 G5:2 F5:2 | r:12 E6:2 C#6:2"),
            "bass": Bass("R.R.R.O.R.R.R.O.", 1),
            "taiko": Drums("x...x...x...x..."),
            "frame": Drums("....x.......x..7"),
            "chain": Drums("......4.......4."),
            "strings": Pad(3, voice_lead=True),
        }),
    ],
)

# ---------------------------------------------------------------------------
# 中ボス(5層): Eフリジアン寄り 158BPM 16小節 ≒24秒
# ---------------------------------------------------------------------------
_MID_RIFF = (
    "E5:2 r:2 F5:2 r:2 B4:2 r:2 E5:4 | D#5:2 r:2 B4:2 r:2 F5:2 E5:2 D#5:4 | "
    "E5:2 r:2 G5:2 r:2 F5:2 E5:2 D5:4 | B4:2 A#4:2 B4:4 r:8"
)
BGM_MID_BOSS = Song(
    name="bgm_mid_boss", bpm=158.0, gain_db=-3.5, space="dungeon", reverb_decay=1.3,
    buses=_buses(),
    sections=[
        Section("A", ["Em", "F", "Em", "B7", "Em", "F", "C", "B7"], parts={
            "xylo": Melody(_MID_RIFF + " | " + _MID_RIFF),
            "bassoon": Melody("E3:2 r:2 E3:2 r:2 F3:2 r:2 B2:2 r:2 | D#3:2 r:2 B2:2 r:2 F3:2 r:2 B2:2 r:2 | E3:2 r:2 G3:2 r:2 F3:2 r:2 E3:2 r:2 | B2:2 r:2 B2:2 r:2 F#3:4 r:4 | " * 2),
            "bass": Bass("R.R.R.R.R.R.R.R.", 1),
            "kick": Drums("x...x...x...x..."),
            "snare": Drums("....x.......x..."),
            "hat": Drums("4.4.4.4.4.4.4.44"),
            "taiko": Drums("x..............."),
            "toy": Comp("x..x..x.x..x..x.", 4),
        }),
        Section("B", ["Am", "Em", "F", "B7", "Am", "C", "F", "B7"], parts={
            "cello": Melody("A3:6 r:2 C4:2 B3:2 A3:4 | G3:6 r:2 F#3:2 G3:2 B3:4 | A3:6 r:2 G3:2 F3:2 E3:4 | D#3:6 r:2 F#3:2 E3:2 D#3:4 | A3:6 r:2 C4:2 B3:2 A3:4 | G3:6 r:2 E3:2 G3:2 C4:4 | F3:4 E3:2 D3:2 C3:4 B2:4 | B2:12 r:4"),
            "harpsi": Arp("0242024202420242", 4),
            "strings": Pad(3, voice_lead=True),
            "bass": Bass("R.R.R.O.R.R.R.O.", 1),
            "kick": Drums("x..x..x.x..x..x."),
            "snare": Drums("....x.......x..7"),
            "chain": Drums("..4...4...4...4."),
            "bell": Melody("E4:16 | r:16 | r:16 | r:16 | r:16 | r:16 | r:16 | B3:16"),
        }),
    ],
)

# ---------------------------------------------------------------------------
# ラスボス(10層): Dマイナー 166BPM 24小節 ≒35秒。鐘・弦・太鼓・鎖を全部乗せる
# ---------------------------------------------------------------------------
_LAST_RIFF = (
    "D5:2 F5:2 A5:2 r:2 G5:2 F5:2 E5:4 | C#5:2 E5:2 A5:2 r:2 G5:2 E5:2 C#5:4 | "
    "Bb4:2 D5:2 F5:2 r:2 A5:2 G5:2 F5:4 | E5:2 D5:2 C#5:2 E5:2 A4:8"
)
BGM_LAST_BOSS = Song(
    name="bgm_last_boss", bpm=166.0, gain_db=-2.0, space="dungeon", reverb_decay=1.55,
    buses=_buses(),
    sections=[
        Section("A", ["Dm", "A7", "Bb", "A7", "Dm", "A7", "Bb", "A7"], parts={
            "xylo": Melody(_LAST_RIFF + " | " + _LAST_RIFF),
            "bell": Melody("D4:16 | r:16 | Bb3:16 | r:16 | D4:16 | r:16 | Bb3:16 | A3:16"),
            "bassoon": Melody("D3:2 r:2 D3:2 r:2 F3:2 r:2 A3:2 r:2 | E3:2 r:2 E3:2 r:2 C#3:2 r:2 E3:2 r:2 | Bb2:2 r:2 Bb2:2 r:2 D3:2 r:2 F3:2 r:2 | A2:2 r:2 A2:2 r:2 E3:4 r:4 | " * 2),
            "bass": Bass("R.R.R.R.R.R.R.R.", 1),
            "taiko": Drums("x.....x.x......."),
            "kick": Drums("x...x...x...x..."),
            "snare": Drums("....x.......x..."),
            "chain": Drums("..4...4...4...4."),
            "strings": Pad(3, voice_lead=True),
        }),
        Section("B", ["Gm", "Dm", "Eb", "A7", "Gm", "Dm", "Bdim", "A7"], parts={
            "cello": Melody("G3:6 r:2 Bb3:2 A3:2 G3:4 | F3:6 r:2 E3:2 F3:2 A3:4 | Eb4:6 r:2 D4:2 C4:2 Bb3:4 | C#4:6 r:2 E4:2 D4:2 C#4:4 | G3:6 r:2 Bb3:2 A3:2 G3:4 | F3:6 r:2 E3:2 F3:2 A3:4 | B3:4 Bb3:2 A3:2 G3:4 F3:4 | E3:12 r:4"),
            "xylo": Melody("r:12 D6:2 Bb5:2 | r:12 A5:2 F5:2 | r:12 Eb6:2 D6:2 | r:12 C#6:2 E6:2 | r:12 D6:2 Bb5:2 | r:12 A5:2 F5:2 | r:8 B5:2 Bb5:2 A5:2 G5:2 | r:12 E6:2 C#6:2"),
            "harpsi": Arp("0242024202420242", 4),
            "strings": Pad(3, voice_lead=True),
            "bass": Bass("R.R.R.O.R.R.R.O.", 1),
            "taiko": Drums("x...x...x...x..."),
            "snare": Drums("....x.......x..7"),
            "hat": Drums("4.4.4.4.4.4.4.44"),
            "bell": Melody("G3:16 | r:16 | Eb4:16 | r:16 | G3:16 | r:16 | r:16 | A3:16"),
        }),
        Section("C", ["Dm", "Dm", "Bb", "A7", "Dm", "Gm", "A7", "A7"], parts={
            "xylo": Melody(
                "D6:1 C#6:1 D6:1 F6:1 E6:1 D6:1 C#6:1 D6:1 A5:2 r:2 F5:2 r:2 | "
                "E6:1 D6:1 C#6:1 E6:1 G6:1 F6:1 E6:1 D6:1 C#6:2 r:2 A5:2 r:2 | "
                "Bb5:2 D6:2 F6:2 r:2 A6:2 G6:2 F6:4 | E6:2 D6:2 C#6:2 E6:2 A5:8 | "
                + _LAST_RIFF
            ),
            "bassoon": Melody("D3:2 r:2 D3:2 r:2 F3:2 r:2 A3:2 r:2 | D3:2 r:2 D3:2 r:2 F3:2 r:2 A3:2 r:2 | Bb2:2 r:2 Bb2:2 r:2 D3:2 r:2 F3:2 r:2 | A2:2 r:2 A2:2 r:2 E3:4 r:4 | D3:2 r:2 D3:2 r:2 F3:2 r:2 A3:2 r:2 | G2:2 r:2 G2:2 r:2 Bb2:2 r:2 D3:2 r:2 | A2:2 r:2 A2:2 r:2 C#3:2 r:2 E3:2 r:2 | A2:8 r:8"),
            "bass": Bass("R.R.R.R.R.R.R.R.", 1),
            "taiko": Drums("x..x..x.x..x..x."),
            "kick": Drums("x...x...x...x..."),
            "snare": Drums("....x.......x..7"),
            "crash": Drums("x..............."),
            "chain": Drums("4...4...4...4..."),
            "strings": Pad(3, voice_lead=True),
            "bell": Melody("D4:16 | r:16 | Bb3:16 | r:16 | D4:16 | G3:16 | A3:16 | A3:16"),
        }),
    ],
)

SONGS = [BGM_TITLE, BGM_EXPLORE, BGM_MONSTER_HOUSE, BGM_SMALL_BOSS, BGM_MID_BOSS, BGM_LAST_BOSS]

# ---------------------------------------------------------------------------
# SE の部品。役割で分ける: 斬る / 潰す / 骨 / 低い衝撃 / 金属 / 木
# ---------------------------------------------------------------------------

def _slash(dur=0.16, hi=6800.0, lo=1300.0, gain=1.0, start=0.0, pan=(-0.65, 0.65), drive=1.6):
    return Layer("noise", dur=dur, start=start, gain=gain, tau=dur * 0.34, attack=0.004,
                 bandpass_sweep=(hi, lo, 2.6), highpass_hz=700.0, drive=drive,
                 pan_start=pan[0], pan_end=pan[1])

def _crunch(dur=0.22, gain=1.0, start=0.0, base=380.0, drive=2.2):
    return Layer("noise", dur=dur, start=start, gain=gain, tau=dur * 0.36,
                 resonators=((base, 3.0), (base * 2.5, 3.5, 0.8), (base * 5.8, 3.0, 0.45)),
                 lowpass_sweep=(6200.0, 650.0), gate_rate=47.0, gate_depth=0.55, drive=drive)

def _thump(f0=165.0, f1=48.0, dur=0.28, gain=1.0, start=0.0, tau=0.09):
    return Layer("sine", dur=dur, start=start, gain=gain, f0=f0, f1=f1, pitch_tau=0.028, tau=tau)

def _bone(dur=0.16, gain=0.7, start=0.0, density=130.0):
    return Layer("crackle", dur=dur, start=start, gain=gain, tau=dur * 0.4, density=density,
                 resonators=((940.0, 15.0), (1780.0, 13.0, 0.7), (2720.0, 11.0, 0.45)))

def _metal(freq=1560.0, dur=0.35, gain=0.7, start=0.0, tau=0.12):
    return (
        Layer("fm", dur=dur, start=start, gain=gain, f0=freq, tau=tau,
              fm_ratio=2.76, fm_index=5.5, fm_index_decay=0.05),
        Layer("sine", dur=dur, start=start, gain=gain * 0.5, f0=freq * 1.5, tau=tau * 0.7),
        Layer("noise", dur=0.04, start=start, gain=gain * 0.5, tau=0.008, highpass_hz=4200.0),
    )

def _wood(freq=1180.0, dur=0.12, gain=1.0, start=0.0, tau=0.025):
    return (
        Layer("noise", dur=dur, start=start, gain=gain, tau=tau * 0.5,
              resonators=((freq, 16.0), (freq * 2.42, 10.0, 0.45))),
        Layer("sine", dur=dur, start=start, gain=gain * 0.55, f0=freq * 1.04, f1=freq, pitch_tau=0.004, tau=tau),
    )

def _se(layers, gain_db=-6.0, notes="", reverb=0.14, space="dungeon", drive=0.0, echo=0, echo_delay=0.09):
    return SeDef(layers=tuple(layers), gain_db=gain_db, notes=notes, reverb_send=reverb, space=space,
                 drive=drive, echo_repeats=echo, echo_delay=echo_delay, echo_feedback=0.38, echo_darken_hz=3800.0)

def _thunder(dur=0.9, gain=1.0, start=0.0):
    """雷鳴。ゴロゴロ(低域のうなり)+バリバリ(割れる放電)+腹に来る低い衝撃。"""
    return (
        Layer("noise", dur=dur, start=start, gain=gain, tau=dur * 0.42, attack=0.004,
              lowpass_sweep=(1500.0, 130.0), gate_rate=13.0, gate_depth=0.45, drive=2.1),
        Layer("crackle", dur=dur * 0.75, start=start, gain=gain * 0.8, tau=dur * 0.3, density=240.0,
              highpass_hz=2600.0),
        Layer("noise", dur=dur * 0.6, start=start, gain=gain * 0.65, tau=dur * 0.24,
              highpass_hz=3400.0, gate_rate=67.0, gate_depth=0.72, drive=2.2),
        _thump(125, 34, dur, gain * 1.05, start, dur * 0.3),
    )

SE = {}

# --- 戦闘(基本) -----------------------------------------------------------
SE["se_melee_swing"] = _se([
    _slash(0.22, 5200, 850, 1.0, drive=1.9),
    Layer("noise", dur=0.24, gain=0.85, tau=0.085, attack=0.012, bandpass_sweep=(680.0, 190.0, 1.6), drive=1.7,
          pan_start=-0.6, pan_end=0.6),
], -5, "近接の空振り。重い刃が空気を裂く")
SE["se_melee_swing_2"] = _se([
    _slash(0.2, 4400, 720, 1.0, pan=(0.65, -0.65), drive=1.9),
    Layer("noise", dur=0.22, gain=0.85, tau=0.08, attack=0.012, bandpass_sweep=(600.0, 170.0, 1.6), drive=1.7,
          pan_start=0.6, pan_end=-0.6),
], -5, "近接の空振り2。逆向き")
for _i, (_hi, _lo, _pan, _base) in enumerate([
    (5600, 800, (-0.7, 0.7), 265),
    (4800, 680, (0.7, -0.7), 305),
    (6200, 950, (-0.55, 0.75), 235),
], start=1):
    _name = "se_melee_hit" if _i == 1 else f"se_melee_hit_{_i}"
    SE[_name] = _se([
        _slash(0.18, _hi, _lo, 0.9, pan=_pan, drive=1.9),
        _crunch(0.36, 1.15, 0.012, _base, 2.6),
        _bone(0.2, 0.6, 0.01, 150),
        _thump(155, 38, 0.48, 1.2, 0.005, 0.15),
        _thump(92, 32, 0.55, 0.9, 0.015, 0.19),
    ], -2, f"近接命中{_i}。斬って潰して骨が鳴る")
for _i, _base in enumerate([300, 255], start=1):
    _name = "se_hit_flesh" if _i == 1 else "se_hit_flesh_2"
    SE[_name] = _se([
        _crunch(0.3, 1.05, 0.0, _base, 2.4),
        _bone(0.16, 0.45, 0.008, 120),
        _thump(138, 40, 0.4, 1.05, 0.0, 0.13),
        _thump(88, 34, 0.45, 0.75, 0.01, 0.16),
    ], -4, f"魔法などが当たった肉の音{_i}")
for _i, _f in enumerate([620, 540], start=1):
    _name = "se_player_damage" if _i == 1 else "se_player_damage_2"
    SE[_name] = _se([
        Layer("saw", dur=0.24, gain=0.65, f0=_f, f1=_f * 0.42, pitch_tau=0.055, tau=0.09,
              resonators=((340.0, 4.0), (920.0, 4.0, 0.8), (2350.0, 3.0, 0.4)), drive=1.8),
        _crunch(0.26, 1.0, 0.005, 350, 2.3),
        _thump(190, 46, 0.32, 1.0, 0.0, 0.10),
        _bone(0.14, 0.45, 0.015),
    ], -2, f"プレイヤー被弾{_i}。うめき+潰れる")
SE["se_enemy_death"] = _se([
    _crunch(0.42, 1.0, 0.0, 300, 2.3),
    _bone(0.35, 0.8, 0.02, 160),
    _thump(170, 38, 0.5, 1.0, 0.0, 0.16),
    Layer("saw", dur=0.4, start=0.02, gain=0.4, f0=420, f1=95, pitch_tau=0.09, tau=0.14,
          resonators=((320.0, 4.0), (880.0, 4.0, 0.7)), drive=1.7),
], -4, "敵の死亡。崩れて潰れる", reverb=0.2)
SE["se_boss_death"] = _se([
    _crunch(0.8, 1.05, 0.0, 260, 2.4),
    _bone(0.7, 0.9, 0.03, 190),
    _thump(150, 30, 1.0, 1.1, 0.0, 0.34),
    Layer("noise", dur=0.9, gain=0.8, tau=0.3, lowpass_sweep=(5200.0, 240.0), drive=1.8),
    *_metal(392, 1.1, 0.55, 0.05, 0.4),
    *_metal(294, 1.2, 0.5, 0.22, 0.45),
], -2, "ボス撃破。崩落と鐘", reverb=0.3)
SE["se_player_death"] = _se([
    Layer("saw", dur=0.8, gain=0.55, f0=520, f1=110, pitch_exp=True, tau=0.3,
          resonators=((330.0, 4.0), (900.0, 4.0, 0.7)), drive=1.6),
    _crunch(0.55, 0.95, 0.02, 290, 2.2),
    _thump(160, 32, 0.9, 1.05, 0.0, 0.3),
    *_metal(220, 1.2, 0.45, 0.18, 0.5),
], -3, "プレイヤー死亡", reverb=0.32)
SE["se_boss_rage"] = _se([
    Layer("saw", dur=0.85, gain=0.75, glide=((0, 145), (0.22, 196), (0.5, 175), (0.85, 262)), tau=0.5, release=0.25,
          resonators=((300.0, 5.0), (850.0, 5.0, 0.9), (2300.0, 4.0, 0.5)), gate_rate=23.0, gate_depth=0.35, drive=2.1),
    _thump(120, 40, 0.7, 0.95, 0.0, 0.25),
    _bone(0.5, 0.5, 0.08, 90),
    Layer("noise", dur=0.7, start=0.05, gain=0.5, tau=0.25, bandpass_sweep=(500.0, 2400.0, 2.0), drive=1.6),
], -3, "ボス激昂。唸り", reverb=0.26)
SE["se_chest_open"] = _se([
    *_wood(720, 0.16, 0.9, 0.0, 0.05),
    Layer("saw", dur=0.42, start=0.03, gain=0.35, f0=175, f1=285, tau=0.2, release=0.15,
          resonators=((900.0, 8.0), (1750.0, 7.0, 0.6)), gate_rate=34.0, gate_depth=0.6),
    Layer("crackle", dur=0.5, start=0.22, gain=0.65, tau=0.2, density=95.0,
          resonators=((3250.0, 30.0), (4750.0, 28.0, 0.7), (6150.0, 24.0, 0.45))),
    *_metal(1568, 0.55, 0.45, 0.3, 0.22),
    *_metal(2093, 0.6, 0.4, 0.42, 0.25),
], -5, "宝箱。蝶番がきしんで金貨が鳴る", reverb=0.2)

# --- 出来事 ---------------------------------------------------------------
SE["se_level_up"] = _se([
    *_metal(659, 0.7, 0.6, 0.0, 0.3),
    *_metal(988, 0.75, 0.6, 0.11, 0.32),
    *_metal(1319, 0.9, 0.65, 0.22, 0.4),
    _thump(196, 98, 0.55, 0.55, 0.2, 0.2),
    Layer("sparkle", dur=0.7, start=0.2, gain=0.4, f0=2600, f1=5200, tau=0.3, density=26.0, grain_tau=0.09, mallet="glockenspiel"),
], -5, "レベルアップ。鐘が駆け上がる", reverb=0.24, space="hall")
SE["se_exp_orb"] = _se([
    Layer("sine", dur=0.14, gain=0.8, glide=((0, 880), (0.05, 1320), (0.13, 1760)), tau=0.055),
    *_metal(2637, 0.18, 0.3, 0.02, 0.06),
], -10, "経験値の球。短い吸い込み", reverb=0.06)
SE["se_magic_pickup"] = _se([
    *_metal(880, 0.55, 0.6, 0.0, 0.24),
    *_metal(1175, 0.6, 0.6, 0.09, 0.26),
    Layer("noise", dur=0.4, start=0.02, gain=0.45, tau=0.16, bandpass_sweep=(700.0, 3400.0, 3.0)),
    _thump(220, 110, 0.4, 0.5, 0.08, 0.14),
], -6, "魔法取得", reverb=0.22)
SE["se_stairs"] = _se([
    *_wood(520, 0.2, 0.9, 0.0, 0.07),
    *_wood(440, 0.2, 0.85, 0.16, 0.07),
    *_wood(370, 0.24, 0.85, 0.32, 0.08),
    *_wood(311, 0.34, 0.9, 0.48, 0.11),
    Layer("noise", dur=0.8, start=0.05, gain=0.35, tau=0.3, lowpass_sweep=(1800.0, 420.0)),
], -7, "階段を降りる足音", reverb=0.22)
SE["se_pit_fall"] = _se([
    Layer("noise", dur=0.75, gain=0.85, tau=0.34, attack=0.03, bandpass_sweep=(2400.0, 380.0, 2.4), drive=1.3),
    Layer("sine", dur=0.75, gain=0.65, f0=980, f1=210, pitch_exp=True, tau=0.34, release=0.2),
    _thump(130, 38, 0.55, 0.9, 0.55, 0.18),
    _crunch(0.35, 0.7, 0.58, 300, 2.0),
], -5, "縦穴に落ちる。風切りと着地", reverb=0.28)
SE["se_monster_house"] = _se([
    _thump(140, 42, 0.8, 1.1, 0.0, 0.3),
    _thump(140, 42, 0.8, 1.0, 0.28, 0.3),
    Layer("noise", dur=0.65, gain=0.8, tau=0.24, lowpass_sweep=(2600.0, 380.0),
          resonators=((210.0, 7.0), (470.0, 6.0, 0.7)), drive=1.8),
    Layer("crackle", dur=0.7, start=0.04, gain=0.7, tau=0.28, density=150.0,
          resonators=((3250.0, 30.0), (4750.0, 28.0, 0.7), (6150.0, 24.0, 0.45))),
    *_metal(466, 0.9, 0.55, 0.05, 0.38),
    *_metal(440, 1.0, 0.55, 0.33, 0.42),
], -3, "モンスターハウス発生。柱と鎖と半音の鐘", reverb=0.3)
SE["se_monster_house_clear"] = _se([
    Layer("noise", dur=0.55, gain=0.65, tau=0.2, lowpass_sweep=(500.0, 2200.0),
          resonators=((240.0, 7.0), (520.0, 6.0, 0.6))),
    *_metal(659, 0.7, 0.55, 0.18, 0.3),
    *_metal(988, 0.8, 0.55, 0.3, 0.34),
    _thump(165, 66, 0.6, 0.7, 0.28, 0.22),
], -6, "モンスターハウス制圧。柱が沈む", reverb=0.24)
SE["se_gate_close"] = _se([
    Layer("noise", dur=0.5, gain=0.9, tau=0.18, lowpass_sweep=(2200.0, 320.0),
          resonators=((195.0, 8.0), (430.0, 7.0, 0.7)), drive=1.7),
    _thump(135, 40, 0.65, 1.05, 0.08, 0.24),
    _bone(0.3, 0.5, 0.1, 120),
], -5, "石柱が閉まる", reverb=0.26)
SE["se_result_clear"] = _se([
    *_metal(523, 1.0, 0.6, 0.0, 0.45),
    *_metal(659, 1.0, 0.6, 0.16, 0.45),
    *_metal(784, 1.1, 0.65, 0.32, 0.5),
    *_metal(1047, 1.5, 0.7, 0.5, 0.7),
    _thump(131, 65, 0.9, 0.7, 0.48, 0.35),
    Layer("sparkle", dur=1.0, start=0.45, gain=0.4, f0=2400, f1=4800, tau=0.45, density=24.0, grain_tau=0.1, mallet="glockenspiel"),
], -4, "クリア", reverb=0.3, space="hall")
SE["se_result_gameover"] = _se([
    *_metal(392, 1.1, 0.6, 0.0, 0.5),
    *_metal(370, 1.1, 0.6, 0.34, 0.5),
    *_metal(294, 1.6, 0.65, 0.72, 0.75),
    _thump(110, 38, 1.2, 0.85, 0.7, 0.45),
    Layer("noise", dur=1.2, start=0.1, gain=0.4, tau=0.5, lowpass_sweep=(1600.0, 260.0)),
], -4, "ゲームオーバー。半音で沈む鐘", reverb=0.34)

# --- UI(部屋の外なので残響なし。木と金属と小さな鐘で分ける) -------------
def _ui(layers, gain_db, notes):
    return _se(layers, gain_db, notes, reverb=0.0, space="plain")

for _i, _f in enumerate([1047, 1175, 988], start=1):
    _name = "se_ui_cursor" if _i == 1 else f"se_ui_cursor_{_i}"
    SE[_name] = _ui(_wood(_f, 0.07, 0.7, 0.0, 0.016), -14, f"カーソル移動{_i}。木の刻み")
for _i, (_a, _b) in enumerate([(784, 1175), (880, 1319), (740, 1109)], start=1):
    _name = "se_ui_decide" if _i == 1 else f"se_ui_decide_{_i}"
    SE[_name] = _ui([
        *_wood(_a, 0.09, 0.7, 0.0, 0.02),
        *_metal(_b, 0.22, 0.35, 0.045, 0.09),
    ], -11, f"決定{_i}。木+小さい鐘")
SE["se_ui_cancel"] = _ui([
    *_wood(880, 0.09, 0.8, 0.0, 0.02),
    *_wood(587, 0.13, 0.8, 0.055, 0.03),
], -9, "キャンセル/戻る。下がる木")
SE["se_ui_open"] = _ui([
    Layer("noise", dur=0.22, gain=0.55, tau=0.09, attack=0.02, bandpass_sweep=(650.0, 2400.0, 2.6)),
    *_wood(784, 0.1, 0.75, 0.08, 0.024),
    *_metal(1175, 0.25, 0.4, 0.13, 0.1),
], -8, "メニューを開く")
SE["se_ui_close"] = _ui([
    Layer("noise", dur=0.2, gain=0.5, tau=0.08, attack=0.015, bandpass_sweep=(2200.0, 620.0, 2.6)),
    *_wood(659, 0.12, 0.8, 0.07, 0.028),
], -8, "メニューを閉じる")
SE["se_ui_tab"] = _ui([
    *_wood(988, 0.08, 0.65, 0.0, 0.018),
    Layer("noise", dur=0.09, start=0.01, gain=0.35, tau=0.03, highpass_hz=5000.0, pan_start=-0.4, pan_end=0.4),
], -13, "タブ切替")
SE["se_ui_error"] = _ui([
    Layer("saw", dur=0.2, gain=0.55, f0=233, f1=220, tau=0.09, resonators=((700.0, 5.0), (1500.0, 4.0, 0.6)), drive=1.5),
    Layer("saw", dur=0.24, start=0.11, gain=0.55, f0=220, f1=208, tau=0.1, resonators=((700.0, 5.0), (1500.0, 4.0, 0.6)), drive=1.5),
    *_wood(466, 0.1, 0.6, 0.0, 0.02),
], -10, "できない操作。半音でうなる")
SE["se_ui_confirm"] = _ui([
    *_wood(784, 0.12, 0.85, 0.0, 0.03),
    *_metal(1175, 0.55, 0.6, 0.07, 0.24),
    *_metal(1760, 0.65, 0.55, 0.15, 0.28),
    _thump(196, 98, 0.4, 0.5, 0.06, 0.14),
], -8, "大きな確定(開始/受諾/リトライ)")
SE["se_ui_reroll"] = _ui([
    Layer("crackle", dur=0.3, gain=0.7, tau=0.13, density=120.0,
          resonators=((920.0, 15.0), (1780.0, 13.0, 0.7), (2720.0, 11.0, 0.45))),
    *_wood(1047, 0.1, 0.8, 0.16, 0.024),
    *_metal(1568, 0.3, 0.45, 0.22, 0.12),
], -10, "引き直し。骨を振る")
SE["se_ui_swap"] = _ui([
    _slash(0.14, 5200, 1500, 0.55, pan=(-0.6, 0.6), drive=1.1),
    *_wood(1175, 0.1, 0.8, 0.09, 0.024),
    *_wood(880, 0.12, 0.75, 0.16, 0.028),
], -11, "魔法の入れ替え")
SE["se_ui_tick"] = _ui(_wood(1175, 0.06, 0.6, 0.0, 0.013), -16, "音量などの刻み")
SE["se_ui_danger"] = _ui([
    *_metal(466, 0.7, 0.6, 0.0, 0.32),
    *_metal(440, 0.85, 0.6, 0.18, 0.4),
    _thump(117, 49, 0.6, 0.75, 0.16, 0.22),
], -8, "リタイアなど危険な確定")

# --- 魔法20種+メテオ着弾 ---------------------------------------------------
SE["se_fireball"] = _se([
    Layer("noise", dur=0.75, gain=1.0, tau=0.3, lowpass_sweep=(900.0, 4200.0), bandpass_sweep=(320.0, 1500.0, 1.6), drive=1.9),
    Layer("crackle", dur=0.65, start=0.04, gain=0.6, tau=0.26, density=150.0, highpass_hz=1800.0),
    _thump(150, 55, 0.5, 0.9, 0.0, 0.16),
], -5, "火球。点火して燃えながら飛ぶ", reverb=0.16)
SE["se_ice_lance"] = _se([
    _slash(0.34, 9000, 2600, 0.8, pan=(-0.5, 0.5), drive=1.2),
    Layer("fm", dur=0.55, start=0.03, gain=0.75, f0=2349, f1=1760, pitch_exp=True, tau=0.2,
          fm_ratio=1.41, fm_index=6.0, fm_index_decay=0.06),
    Layer("crackle", dur=0.45, start=0.08, gain=0.5, tau=0.18, density=90.0,
          resonators=((4200.0, 26.0), (6100.0, 22.0, 0.6))),
], -6, "氷の槍。ガラスが裂ける", reverb=0.18)
SE["se_kamaitachi"] = _se([
    _slash(0.22, 8200, 1700, 0.95, pan=(-0.8, 0.8)),
    _slash(0.22, 7600, 1400, 0.95, 0.13, pan=(0.8, -0.8)),
    _thump(170, 60, 0.3, 0.75, 0.16, 0.09),
], -5, "かまいたち。X字の2太刀", reverb=0.14, echo=2, echo_delay=0.07)
SE["se_chain_lightning"] = _se([
    *[Layer("fm", dur=0.18, start=t, gain=0.9, f0=f, tau=0.05, fm_ratio=3.7, fm_index=11.0, fm_index_decay=0.025)
      for t, f in [(0.0, 1568), (0.09, 1976), (0.17, 2489), (0.24, 3136)]],
    *[Layer("crackle", dur=0.22, start=t, gain=0.75, tau=0.08, density=280.0, highpass_hz=3000.0)
      for t in (0.0, 0.09, 0.17, 0.24)],
    Layer("noise", dur=0.65, gain=0.75, tau=0.24, highpass_hz=3000.0, gate_rate=67.0, gate_depth=0.72, drive=2.2),
    *_thunder(0.95, 0.95, 0.22),
], -3, "連鎖する電撃。ビリビリ跳ねて最後に雷鳴が落ちる", reverb=0.16, echo=3, echo_delay=0.06)
SE["se_holy_arrow"] = _se([
    Layer("additive", dur=0.8, gain=0.55, f0=523, tau=0.34, harmonics=(1.0, 0.55, 0.3, 0.16)),
    Layer("additive", dur=0.8, gain=0.45, f0=784, tau=0.34, harmonics=(1.0, 0.5, 0.25)),
    *[_slash(0.3, 8800, 2400, 0.55, t, pan=(-0.6 + 0.4 * i, 0.6 - 0.2 * i), drive=1.0)
      for i, t in enumerate([0.05, 0.16, 0.27, 0.38])],
    *_metal(2093, 0.7, 0.4, 0.4, 0.3),
], -5, "光の矢。和音と4本の風切り", reverb=0.3, space="hall")
SE["se_drain"] = _se([
    Layer("noise", dur=0.8, gain=0.8, tau=0.36, attack=0.08, bandpass_sweep=(2600.0, 520.0, 2.8), drive=1.4),
    Layer("bowed", dur=0.8, gain=0.55, f0=220, f1=208, tau=0.4, release=0.25, bow_body=2.2, bow_ensemble_cents=7.0),
    Layer("bowed", dur=0.8, gain=0.5, f0=233, f1=220, tau=0.4, release=0.25, bow_body=2.2),
    _crunch(0.3, 0.8, 0.55, 330, 2.0),
], -5, "吸収。吸い込んで噛む", reverb=0.18)
SE["se_electric"] = _se([
    Layer("fm", dur=0.55, gain=0.9, f0=1175, tau=0.2, fm_ratio=3.7, fm_index=13.0, fm_index_decay=0.04),
    Layer("noise", dur=0.95, gain=0.85, tau=0.38, highpass_hz=2200.0, gate_rate=61.0, gate_depth=0.74, drive=2.3),
    Layer("crackle", dur=0.9, start=0.03, gain=0.8, tau=0.36, density=260.0, highpass_hz=2800.0),
    *_thunder(1.05, 1.0, 0.05),
], -2, "周りに放電。ビリビリバリバリと雷鳴", reverb=0.2)
SE["se_frost_nova"] = _se([
    Layer("noise", dur=0.85, gain=0.85, tau=0.34, attack=0.03, bandpass_sweep=(900.0, 3600.0, 1.8)),
    Layer("crackle", dur=0.8, start=0.05, gain=0.75, tau=0.32, density=130.0,
          resonators=((3800.0, 26.0), (5600.0, 22.0, 0.65), (7400.0, 18.0, 0.4))),
    *_metal(2637, 0.8, 0.45, 0.12, 0.34),
    *_metal(1976, 0.85, 0.45, 0.28, 0.36),
    _thump(145, 52, 0.6, 0.8, 0.0, 0.18),
], -4, "周りを凍らせる。冷気と結晶", reverb=0.24)
SE["se_meteor"] = _se([
    Layer("noise", dur=1.45, gain=0.95, tau=0.78, attack=0.05, bandpass_sweep=(4200.0, 480.0, 3.0), drive=1.8),
    Layer("noise", dur=1.45, gain=0.9, tau=0.8, attack=0.1, lowpass_sweep=(850.0, 170.0), drive=1.9),
    Layer("sine", dur=1.45, gain=0.65, f0=880, f1=82, pitch_exp=True, tau=0.8, release=0.1),
    Layer("crackle", dur=1.25, start=0.12, gain=0.55, tau=0.6, density=85.0, lowpass_hz=2600.0),
], -4, "メテオ落下音だけ。重い岩が空気を押しのけて落ちる。着弾は se_meteor_impact", reverb=0.24)
SE["se_meteor_impact"] = _se([
    Layer("noise", dur=1.5, gain=1.1, tau=0.55, lowpass_sweep=(5600.0, 110.0), drive=2.6),
    Layer("noise", dur=1.3, start=0.02, gain=0.95, tau=0.5, lowpass_sweep=(900.0, 90.0),
          gate_rate=17.0, gate_depth=0.4, drive=2.2),
    _thump(112, 24, 1.6, 1.3, 0.0, 0.55),
    _thump(74, 26, 1.4, 1.0, 0.03, 0.48),
    _crunch(0.85, 1.0, 0.02, 185, 2.6),
    _bone(0.8, 0.85, 0.05, 170),
    Layer("crackle", dur=1.15, start=0.12, gain=0.7, tau=0.46, density=95.0, lowpass_hz=2200.0),
], -1, "メテオ着弾。地響きと岩の崩落。実際の着弾時刻に鳴らす", reverb=0.34)
SE["se_gravity"] = _se([
    Layer("triangle", dur=1.15, gain=0.85, f0=110, tau=0.55, release=0.3, vibrato_rate=3.0, vibrato_depth=0.55),
    Layer("triangle", dur=1.15, gain=0.7, f0=116.5, tau=0.55, release=0.3, vibrato_rate=3.0, vibrato_depth=0.55),
    Layer("noise", dur=1.05, gain=0.65, tau=0.5, attack=0.08, bandpass_sweep=(1800.0, 300.0, 3.4), drive=1.4),
    Layer("bowed", dur=1.0, start=0.08, gain=0.5, f0=196, f1=98, pitch_exp=True, tau=0.45, release=0.3, bow_body=2.2),
    _thump(105, 42, 0.8, 0.85, 0.35, 0.28),
], -4, "重力の渦。うなりと吸い込み", reverb=0.26)
SE["se_poison_mist"] = _se([
    Layer("noise", dur=1.0, gain=0.75, tau=0.45, attack=0.1, bandpass_sweep=(700.0, 1900.0, 1.5)),
    *[Layer("sine", dur=0.22, start=t, gain=0.55, glide=((0, f), (0.09, f * 1.7), (0.2, f * 0.8)), tau=0.08)
      for t, f in [(0.08, 330), (0.3, 262), (0.52, 392), (0.72, 294)]],
    Layer("wind", dur=0.9, start=0.05, gain=0.4, f0=174, f1=164, tau=0.42, release=0.3, wind="bassoon", breath=1.6),
], -6, "毒の霧。泡と低い息", reverb=0.24)
SE["se_sand_wave"] = _se([
    Layer("noise", dur=0.9, gain=0.95, tau=0.38, attack=0.04, lowpass_sweep=(6500.0, 900.0),
          bandpass_sweep=(2600.0, 800.0, 1.3), drive=1.6, pan_start=-0.7, pan_end=0.7),
    Layer("crackle", dur=0.8, start=0.03, gain=0.55, tau=0.34, density=220.0, highpass_hz=4200.0),
    _thump(155, 58, 0.55, 0.8, 0.05, 0.17),
], -5, "砂の波。横切る砂嵐", reverb=0.18)
SE["se_earth_wall"] = _se([
    Layer("noise", dur=0.75, gain=0.95, tau=0.3, lowpass_sweep=(2400.0, 300.0),
          resonators=((320.0, 7.0), (640.0, 6.0, 0.7), (1080.0, 5.0, 0.45)), drive=1.9),
    _bone(0.55, 0.8, 0.02, 120),
    _thump(135, 40, 0.8, 1.05, 0.0, 0.28),
    Layer("crackle", dur=0.65, start=0.1, gain=0.55, tau=0.26, density=65.0, lowpass_hz=2200.0),
], -4, "土の壁。岩がせり上がる", reverb=0.26)
SE["se_reflect"] = _se([
    *_metal(1760, 0.8, 0.75, 0.0, 0.34),
    *_metal(2349, 0.85, 0.6, 0.07, 0.36),
    Layer("noise", dur=0.5, start=0.02, gain=0.45, tau=0.2, bandpass_sweep=(1200.0, 5200.0, 3.0)),
    _thump(220, 110, 0.45, 0.55, 0.0, 0.14),
], -5, "反射。金属の盾", reverb=0.24, space="hall")
SE["se_blink"] = _se([
    Layer("noise", dur=0.38, gain=0.8, tau=0.15, bandpass_sweep=(4200.0, 650.0, 3.6), pan_start=-0.6, pan_end=0.0),
    Layer("sine", dur=0.38, gain=0.6, f0=1568, f1=392, pitch_exp=True, tau=0.15),
    Layer("noise", dur=0.34, start=0.3, gain=0.8, tau=0.14, bandpass_sweep=(650.0, 4200.0, 3.6), pan_start=0.0, pan_end=0.6),
    Layer("sine", dur=0.34, start=0.3, gain=0.6, f0=392, f1=1568, pitch_exp=True, tau=0.14),
    *_metal(2093, 0.45, 0.4, 0.34, 0.18),
], -6, "瞬間移動。消えて現れる", reverb=0.18, echo=2, echo_delay=0.08)
SE["se_heal"] = _se([
    Layer("additive", dur=0.95, gain=0.5, f0=392, tau=0.42, release=0.3, harmonics=(1.0, 0.5, 0.28, 0.14)),
    Layer("additive", dur=0.95, start=0.1, gain=0.45, f0=587, tau=0.42, release=0.3, harmonics=(1.0, 0.45, 0.22)),
    Layer("additive", dur=0.95, start=0.2, gain=0.4, f0=784, tau=0.42, release=0.3, harmonics=(1.0, 0.4, 0.18)),
    Layer("sparkle", dur=0.8, start=0.15, gain=0.35, f0=2100, f1=4200, tau=0.36, density=20.0, grain_tau=0.1, mallet="celesta"),
], -7, "回復。和音が満ちる", reverb=0.3, space="hall")

def _buff(name, notes, rise_layers, hit_layers, gain_db=-5.0):
    SE[name] = _se(rise_layers + hit_layers, gain_db, notes, reverb=0.22)

_buff("se_buff_fire", "炎の身体強化。燃え上がる",
      [Layer("noise", dur=0.65, gain=0.8, tau=0.34, attack=0.06, bandpass_sweep=(350.0, 1700.0, 1.7), drive=1.7),
       Layer("crackle", dur=0.6, start=0.05, gain=0.55, tau=0.3, density=150.0, highpass_hz=1700.0)],
      [_thump(165, 62, 0.55, 0.9, 0.42, 0.18),
       Layer("saw", dur=0.5, start=0.42, gain=0.4, f0=220, f1=330, tau=0.22, release=0.18, resonators=((700.0, 4.0), (1500.0, 3.5, 0.6)), drive=1.6)])
_buff("se_buff_earth", "土の身体強化。岩をまとう",
      [Layer("noise", dur=0.65, gain=0.85, tau=0.32, lowpass_sweep=(1800.0, 360.0),
             resonators=((300.0, 7.0), (610.0, 6.0, 0.7)), drive=1.8),
       _bone(0.55, 0.75, 0.03, 110)],
      [_thump(130, 42, 0.7, 1.05, 0.4, 0.26)])
_buff("se_buff_thunder", "雷の身体強化。帯電して雷が落ちる",
      [Layer("noise", dur=0.65, gain=0.8, tau=0.32, highpass_hz=2600.0, gate_rate=63.0, gate_depth=0.72, drive=2.2),
       Layer("crackle", dur=0.6, start=0.03, gain=0.75, tau=0.28, density=260.0, highpass_hz=3000.0)],
      [Layer("fm", dur=0.5, start=0.4, gain=0.85, f0=2093, tau=0.18, fm_ratio=3.7, fm_index=12.0, fm_index_decay=0.035),
       *_thunder(0.85, 0.9, 0.4)], gain_db=-3.0)
_buff("se_buff_wind", "風の身体強化。渦をまとう",
      [Layer("noise", dur=0.7, gain=0.85, tau=0.36, attack=0.05, bandpass_sweep=(600.0, 3400.0, 3.0),
             pan_start=-0.7, pan_end=0.7),
       _slash(0.4, 7000, 1800, 0.55, 0.18, pan=(0.7, -0.7), drive=1.1)],
      [_thump(175, 74, 0.45, 0.75, 0.44, 0.14),
       *_metal(1760, 0.5, 0.4, 0.46, 0.2)])
