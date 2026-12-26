"""AirFun の曲(sound_defs.py から読み込む。方針はそちらの冒頭).

共通の主題は2つ。どの曲も、このどちらか(または両方)を違う楽器・速さ・調で鳴らす。
    主題A: 付点で駆け上がる「レーミファ#ラ」。ニ長調に、ドの和音とファ#(リディアの響き)を混ぜて、空へ浮く感じを出す
    主題B: シ♭ → ド → レ と和音が持ち上がる上を、長い音で歌う。広い空を見渡すところ

金管の和音は + で書く("D5+F#5+A5:4")。' は短く切る、~ はつなげる、> は強く。
"""

from __future__ import annotations

from sound_api import (
    BAR,
    Arp,
    Bass,
    Bus,
    Comp,
    Drums,
    Instrument,
    Melody,
    Pad,
    Section,
    Song,
    last_bar,
    once,
    shift_octave,
)

REST = f"r:{BAR}"


def rest(bars: int) -> str:
    return " | ".join([REST] * bars)


def bars(*lines: str) -> str:
    """1小節ずつ書いた譜面をつなぐ(小節線を入れて、長さのずれを検査させる)."""
    return " | ".join(lines)


# ---------------------------------------------------------------------------
# 楽器
# ---------------------------------------------------------------------------

TRUMPET = Instrument(
    "brass", 0.5, attack=0.012, decay=0.18, sustain=0.85, release=0.07, brass="trumpet", brass_brightness=0.88, detune_cents=7.0,
    vibrato_rate=5.2, vibrato_depth=0.14, vibrato_delay=0.32,
)
# 息を抜いて柔らかく吹くトランペット(リザルト)
TRUMPET_SOFT = Instrument(
    "brass", 0.5, attack=0.035, decay=0.2, sustain=0.9, release=0.14, brass="trumpet", brass_brightness=0.38,
    vibrato_rate=4.8, vibrato_depth=0.18, vibrato_delay=0.3,
)
TRUMPET_MUTE = Instrument(
    "brass", 0.5, attack=0.010, decay=0.12, sustain=0.8, release=0.06, brass="trumpet_mute", brass_brightness=0.8,
    vibrato_rate=5.4, vibrato_depth=0.2, vibrato_delay=0.2, slide_from=0.6, slide_time=0.03,
)
TROMBONE = Instrument(
    "brass", 0.5, attack=0.016, decay=0.2, sustain=0.86, release=0.09, brass="trombone", brass_brightness=0.86, detune_cents=7.0,
    vibrato_rate=4.8, vibrato_depth=0.1, vibrato_delay=0.35,
)
TROMBONE_SOLO = Instrument(
    "brass", 0.5, attack=0.022, decay=0.2, sustain=0.88, release=0.1, brass="trombone", brass_brightness=0.62,
    vibrato_rate=4.6, vibrato_depth=0.2, vibrato_delay=0.28, slide_from=1.0, slide_time=0.05,
)
HORN = Instrument(
    "brass", 0.5, attack=0.03, decay=0.25, sustain=0.9, release=0.16, brass="horn", brass_brightness=0.95, detune_cents=8.0,
)
TUBA = Instrument("brass", 0.5, attack=0.02, decay=0.2, sustain=0.85, release=0.1, brass="tuba", brass_brightness=0.8)
BASS_GUITAR = Instrument("ebass", 0.6, attack=0.002, decay=0.1, sustain=1.0, release=0.05, ebass_decay=1.4, ebass_brightness=0.62)
BASS_SOFT = Instrument("ebass", 0.6, attack=0.003, decay=0.1, sustain=1.0, release=0.09, ebass_decay=1.1, ebass_brightness=0.28)
# 弓を短く当てて跳ねさせる刻み
STRINGS_SHORT = Instrument("bowed", 0.5, attack=0.007, decay=0.11, sustain=0.22, release=0.07, detune_cents=11.0)
STRINGS_SHORT_LOW = Instrument("bowed", 0.5, attack=0.008, decay=0.13, sustain=0.25, release=0.08, detune_cents=10.0, bow_body=1.9)
STRINGS_LONG = Instrument(
    "bowed", 0.5, attack=0.12, decay=0.2, sustain=0.92, release=0.35, detune_cents=13.0, vibrato_rate=5.4, vibrato_depth=0.12, vibrato_delay=0.25,
)
STRINGS_LOW = Instrument("bowed", 0.5, attack=0.10, decay=0.2, sustain=0.92, release=0.35, detune_cents=11.0, bow_body=2.0)
PIZZICATO = Instrument("pluck", 0.5, attack=0.002, sustain=1.0, release=0.12, pluck_damping=0.990, pluck_brightness=0.5)
GLOCKEN = Instrument("mallet", 0.4, attack=0.001, sustain=1.0, release=0.4, mallet="glockenspiel", mallet_decay=0.7, mallet_brightness=0.4)
TIMPANI = Instrument("mallet", 0.6, attack=0.001, sustain=1.0, release=0.5, mallet="timpani", mallet_decay=0.28, mallet_brightness=0.5)

# ドラムの位置(客席から見た並び)。4曲で同じにして、同じバンドが演奏しているように聞かせる
PAN_HAT, PAN_RIDE, PAN_TOM_HIGH, PAN_TOM_MID, PAN_TOM_LOW = 0.28, -0.32, 0.22, -0.02, -0.28


def drum_kit(level: float, room: float) -> dict[str, Bus]:
    """ドラムセット一式のバス。level は全体の音量、room はホールの響きの量."""
    return {
        "kick": Bus(drum="live_kick", gain=0.92 * level, reverb_send=room * 0.25),
        "snare": Bus(drum="live_snare", gain=0.62 * level, reverb_send=room, pan=0.04),
        "rim": Bus(drum="live_rim", gain=0.42 * level, reverb_send=room, pan=0.06),
        "hat": Bus(drum="live_hat", gain=0.36 * level, reverb_send=room * 0.4, pan=PAN_HAT),
        "phat": Bus(drum="live_hat_pedal", gain=0.26 * level, reverb_send=room * 0.4, pan=PAN_HAT),
        "ride": Bus(drum="live_ride", gain=0.22 * level, reverb_send=room * 0.5, pan=PAN_RIDE),
        "crash": Bus(drum="live_crash", gain=0.36 * level, reverb_send=room * 0.8, pan=-0.15),
        "tom1": Bus(drum="live_tom_high", gain=0.55 * level, reverb_send=room, pan=PAN_TOM_HIGH),
        "tom2": Bus(drum="live_tom_mid", gain=0.58 * level, reverb_send=room, pan=PAN_TOM_MID),
        "tom3": Bus(drum="live_tom_low", gain=0.62 * level, reverb_send=room, pan=PAN_TOM_LOW),
    }


# ---------------------------------------------------------------------------
# 主題(ニ長調)
# ---------------------------------------------------------------------------

THEME_A_CHORDS = ["D", "D", "C", "G", "Bm", "G", "Em7", "A"]
THEME_A = bars(
    "D5:6> E5:2 F#5:4 A5:4~",
    "A5:6> G5:2 F#5:2 E5:2 D5:4",
    "E5:6> F#5:2 G5:4 E5:4",
    "D5:10 B4:2' D5:2' G5:2'",
    "F#5:6> G5:2 F#5:4 D5:4",
    "B5:6> A5:2 G5:4 D5:4",
    "E5:3 F#5:3 G5:4 F#5:2 E5:4",
    "A5:14 r:2",
)
# 主題の下に付ける2番トランペット
THEME_A_LOW = bars(
    "A4:6> C#5:2 D5:4 F#5:4~",
    "F#5:6> E5:2 D5:2 C#5:2 A4:4",
    "C5:6> D5:2 E5:4 C5:4",
    "B4:10 G4:2' B4:2' D5:2'",
    "D5:6> E5:2 D5:4 B4:4",
    "G5:6> F#5:2 D5:4 B4:4",
    "B4:3 D5:3 E5:4 D5:2 B4:4",
    "C#5+E5:14 r:2",
)
# 主題Aの下で、ゆっくり動く内声(トロンボーン・ホルン)
THEME_A_COUNTER = bars("A3:16", "B3:8 A3:8", "G3:8 C4:8", "B3:8 D4:8", "D4:16", "D4:8 B3:8", "G3:8 B3:8", "C#4:8 E4:6 r:2")

THEME_B_CHORDS = ["Bb", "C", "D", "Bm", "G", "A", "D", "D"]
THEME_B = bars(
    "F5:10 D5:2 F5:4",
    "G5:10 E5:2 G5:4",
    "A5:8 F#5:4 A5:4",
    "B5:12 A5:4",
    "G5:6> F#5:2 G5:4 B5:4",
    "A5:6> G5:2 E5:4 C#5:4",
    "D5:14 r:2",
    REST,
)
THEME_B_LOW = bars(
    "D5:10 Bb4:2 D5:4",
    "E5:10 C5:2 E5:4",
    "F#5:8 D5:4 F#5:4",
    "F#5:12 F#5:4",
    "D5:6> D5:2 D5:4 G5:4",
    "E5:6> E5:2 C#5:4 A4:4",
    "A4:14 r:2",
    REST,
)


# ---------------------------------------------------------------------------
# タイトル: 冒険の始まり。号砲のような金管のあと、行進の小太鼓に乗って主題が出てくる
# ---------------------------------------------------------------------------


def _call(*chords: tuple[str, str]) -> str:
    """号砲。低い和音を「タッ・タ・ター」と打ち、高い和音へ跳ね上がる."""
    return bars(*(f"{low}:3> {low}:1' {low}:4 {high}:8>" for low, high in chords))


MARCH = "x..3x.35x..3x355"
MARCH_ROLL = "x.35x.35x5676789"

bgm_title = Song(
    "bgm_title", 112.0, reverb_decay=2.4, space="hall", gain_db=-2.0,
    buses={
        "tp1": Bus(TRUMPET, pan=0.12, reverb_send=0.30, gain=1.25),
        "tp2": Bus(TRUMPET, pan=0.24, reverb_send=0.30, gain=0.66),
        "tb": Bus(TROMBONE, pan=-0.20, reverb_send=0.30, gain=0.74),
        "horn": Bus(HORN, pan=-0.34, reverb_send=0.42, gain=0.38),
        "tuba": Bus(TUBA, pan=-0.06, reverb_send=0.22, gain=0.44),
        "bass": Bus(BASS_GUITAR, reverb_send=0.05, gain=0.42),
        "spic": Bus(STRINGS_SHORT, pan=-0.36, reverb_send=0.28, gain=1.15, highpass_hz=180.0),
        "spic_low": Bus(STRINGS_SHORT_LOW, pan=0.34, reverb_send=0.25, gain=1.0),
        "strings": Bus(STRINGS_LONG, pan=-0.28, reverb_send=0.40, gain=0.27, highpass_hz=160.0),
        "glock": Bus(GLOCKEN, pan=0.30, reverb_send=0.35, gain=0.20),
        "timp": Bus(TIMPANI, pan=0.10, reverb_send=0.30, gain=0.40),
        **drum_kit(0.72, 0.24),
    },
    sections=[
        Section(
            "号砲", ["D", "C", "G", "A"],
            {
                "tp1": Melody(_call(("A4", "F#5"), ("G4", "E5"), ("D5", "G5"), ("E5", "A5"))),
                "tp2": Melody(_call(("D4+F#4", "A4+D5"), ("C4+E4", "G4+C5"), ("G4+B4", "B4+D5"), ("A4+C#5", "C#5+E5"))),
                "tb": Melody(_call(("D3+A3", "D3+A3"), ("C3+G3", "C3+G3"), ("G3+B3", "G3+D4"), ("A3+C#4", "A3+E4"))),
                "tuba": Melody(bars("D2:8 D2:8", "C2:8 C2:8", "G2:8 G2:8", "A2:8 A2:4 A2:4")),
                "strings": Pad(octave=4, voice_lead=True),
                "timp": Melody(bars("D2:3 D2:1 D2:12", "C3:3 C3:1 C3:12", "G2:3 G2:1 G2:12", "A2:3 A2:1 A2:4 A2:2 A2:2 A2:1 A2:1 A2:1 A2:1")),
                "snare": Drums(last_bar("........5.5.x...", "........x5676789", 4)),
                "kick": Drums("x...x...x......."),
                "crash": Drums("........x......."),
            },
        ),
        Section(
            "主題A", THEME_A_CHORDS,
            {
                "tp1": Melody(THEME_A),
                "horn": Melody(THEME_A_COUNTER),
                "spic": Arp("0.1.2.1.0.1.2.1.", octave=4),
                "spic_low": Bass("R.R.R.R.R.R.R.R.", octave=3),
                "bass": Bass("R---R-R-R---R-R-", octave=2),
                "tuba": Bass("R-------R-------", octave=2),
                "timp": Bass(last_bar("R...............", "R...R...R.R.RRRR", 8), octave=2),
                "snare": Drums(last_bar(MARCH, MARCH_ROLL, 8)),
                "kick": Drums("x.......x......."),
                "phat": Drums("....x.......x..."),
                "crash": Drums(once("x", 8)),
            },
        ),
        Section(
            "主題B", THEME_B_CHORDS,
            {
                "tp1": Melody(THEME_B),
                "tp2": Melody(THEME_B_LOW),
                "tb": Melody(bars("D4+F3:16", "E4+G3:16", "F#4+A3:16", "D4+F#3:16", "D4+G3:16", "C#4+E3:16", "A3+F#3:16", "D3:2'> D3:2' r:2 A3:4> G3:2 F#3:2 E3:2")),
                "horn": Melody(bars(REST, REST, REST, REST, REST, REST, "r:4 A4:4 D5:4 F#4:4", "A4:16")),
                "strings": Pad(octave=5, voice_lead=True),
                "spic": Arp("0121012101210121", octave=4),
                "spic_low": Bass("R.R.R.R.R.R.R.R.", octave=3),
                "bass": Bass("R--RR-R-R--RR-O-", octave=2),
                "tuba": Bass("R-------R-------", octave=2),
                "timp": Bass(last_bar("R.......R.......", "R.R.R.R.R.RRRRRR", 8), octave=2),
                "snare": Drums(last_bar("....x..3.3..x..3", "x.55x.55x5676789", 8)),
                "kick": Drums("x.....x.x......."),
                "ride": Drums("x.5.x.5.x.5.x.5."),
                "crash": Drums(once("x", 8)),
                "tom3": Drums(last_bar("." * BAR, "x...x.......x...", 8)),
            },
        ),
        Section(
            "主題Aをもう一度", THEME_A_CHORDS,
            {
                "tp1": Melody(THEME_A),
                "tp2": Melody(THEME_A_LOW),
                "tb": Comp("x.....x.x.......", octave=3),
                "horn": Melody(THEME_A_COUNTER),
                "glock": Melody(shift_octave(THEME_A, 1)),
                "strings": Melody(shift_octave(THEME_A_COUNTER, 2)),
                "spic": Arp("0121012101210121", octave=4),
                "spic_low": Bass("R.R.R.R.R.R.R.R.", octave=3),
                "bass": Bass("R--RR-R-R--RR-O-", octave=2),
                "tuba": Bass("R-------R-------", octave=2),
                "timp": Bass(last_bar("R.......R.......", "R...R...R.R.RRRR", 8), octave=2),
                "snare": Drums(last_bar(MARCH, MARCH_ROLL, 8)),
                "kick": Drums("x.....x.x......."),
                "ride": Drums("x.5.x.5.x.5.x.5."),
                "crash": Drums(once("x", 4) * 2),
            },
        ),
    ],
)


# ---------------------------------------------------------------------------
# 出撃準備: 格納庫で気楽に。跳ねるリズムに、ミュートを付けたトランペットが主題を鼻歌のように吹く(変ロ長調)
# ---------------------------------------------------------------------------

HANGAR_A_CHORDS = ["Bbmaj7", "Bbmaj7", "Abmaj7", "Ebmaj7", "Gm7", "Ebmaj7", "Cm7", "F7"]
HANGAR_A = bars(
    "Bb4:3 r:1 C5:2' D5:4 F5:4 r:2",
    "F5:4 Eb5:2' D5:2 C5:2' Bb4:4 r:2",
    "C5:4 D5:2' Eb5:4 C5:2' r:4",
    "Bb4:6 r:4 G4:2' Bb4:2' Eb5:2'",
    "D5:4 Eb5:2' D5:4 Bb4:2' r:4",
    "G5:4 F5:2' Eb5:4 Bb4:2' r:4",
    "C5:3 D5:3 Eb5:4 D5:2 C5:4",
    "F5:6 r:10",
)
HANGAR_A_BASS = bars(
    "Bb2:4 D3:4 F3:4 D3:4", "Bb2:4 F2:4 G2:4 A2:4", "Ab2:4 C3:4 Eb3:4 C3:4", "Eb3:4 D3:4 C3:4 Bb2:4",
    "G2:4 Bb2:4 D3:4 Bb2:4", "Eb3:4 D3:4 C3:4 Bb2:4", "C3:4 Eb3:4 G3:4 Eb3:4", "F3:4 Eb3:4 C3:4 A2:4",
)
HANGAR_B_CHORDS = ["Ebmaj7", "F7", "Dm7", "Gm7", "Cm7", "F7", "Bbmaj7", "F7"]
SWING_RIDE = "x...x.5.x...x.5."
HANGAR_DRUMS = {
    "ride": Drums(SWING_RIDE),
    "phat": Drums("....x.......x..."),
    "rim": Drums("....7.......7..."),
    "kick": Drums("6...3...5...3.4."),
}

bgm_custom = Song(
    "bgm_custom", 104.0, reverb_decay=1.4, space="hall", swing=0.55, gain_db=-3.0,
    buses={
        "tp1": Bus(TRUMPET_MUTE, pan=0.10, reverb_send=0.20, gain=0.90),
        "tb": Bus(TROMBONE_SOLO, pan=-0.18, reverb_send=0.20, gain=0.76),
        "horn": Bus(HORN, pan=-0.36, reverb_send=0.30, gain=0.13),
        "tuba": Bus(TUBA, pan=-0.06, reverb_send=0.15, gain=0.36),
        "bass": Bus(BASS_SOFT, reverb_send=0.05, gain=0.44),
        "pizz": Bus(PIZZICATO, pan=0.36, reverb_send=0.28, gain=0.40, highpass_hz=140.0),
        "strings": Bus(STRINGS_LONG, pan=-0.30, reverb_send=0.35, gain=0.13, highpass_hz=180.0),
        "glock": Bus(GLOCKEN, pan=0.28, reverb_send=0.30, gain=0.22),
        **drum_kit(0.95, 0.14),
    },
    sections=[
        Section(
            "鼻歌", HANGAR_A_CHORDS,
            {
                "tp1": Melody(HANGAR_A),
                "tb": Melody(bars(REST, REST, "r:12 Eb4:2' C4:2'", "r:6 Eb4:4 r:6", "r:12 D4:2' Bb3:2'", "r:12 Bb3:2' G3:2'", REST, "r:6 F3:2' A3:2' C4:2 Eb4:2' r:2")),
                "bass": Melody(HANGAR_A_BASS),
                "pizz": Comp("......x.......x.", octave=4),
                **HANGAR_DRUMS,
                "crash": Drums(once("4", 8)),
            },
        ),
        Section(
            "口笛代わりのトロンボーン", HANGAR_B_CHORDS,
            {
                "tb": Melody(bars(
                    "G4:10 Eb4:2 G4:4", "A4:10 F4:2 A4:4", "C5:8 A4:4 F4:4", "Bb4:10 r:6",
                    "Eb4:3 r:1 F4:2' G4:4 C5:4 r:2", "A4:4 G4:2' F4:4 Eb4:2' C4:4", "D4:6 r:4 Bb3:2' D4:2' F4:2'", "F4:8 r:8",
                )),
                "tp1": Melody(bars(REST, REST, REST, "r:8 D5:2' F5:2' G5:2' r:2", REST, REST, REST, "r:8 F4:2' A4:2' C5:2' Eb5:2'")),
                "horn": Pad(octave=3, voice_lead=True),
                "bass": Melody(bars(
                    "Eb3:4 G3:4 Bb3:4 G3:4", "F3:4 C3:4 A2:4 F2:4", "D3:4 F3:4 A3:4 F3:4", "G3:4 F3:4 D3:4 Bb2:4",
                    "C3:4 Eb3:4 G3:4 Eb3:4", "F3:4 Eb3:4 C3:4 A2:4", "Bb2:4 D3:4 F3:4 D3:4", "F2:4 G2:4 A2:4 C3:4",
                )),
                "pizz": Comp("..x...x...x...x.", octave=4),
                **HANGAR_DRUMS,
                "snare": Drums(last_bar("." * BAR, "........2.4.5.6.", 8)),
            },
        ),
        Section(
            "みんなで", HANGAR_A_CHORDS,
            {
                "tp1": Melody(HANGAR_A),
                "glock": Melody(shift_octave(HANGAR_A, 1)),
                "tb": Comp("....x.........x.", octave=3),
                "strings": Pad(octave=4, voice_lead=True),
                "tuba": Bass("R-......F-......", octave=2),
                "bass": Melody(HANGAR_A_BASS),
                "pizz": Arp("0.2.1.2.0.2.1.3.", octave=4),
                "ride": Drums(SWING_RIDE),
                "phat": Drums("....x.......x..."),
                "snare": Drums(last_bar("....6..2.2..6..2", "....6..2.4.5.6.8", 8)),
                "kick": Drums("7.....5.7..5...."),
                "crash": Drums(once("6", 8)),
            },
        ),
    ],
)


# ---------------------------------------------------------------------------
# 戦闘: 疾走感。ニ短調の低い金管のリフと弦の刻みで走り続け、サビで主題Aがニ長調に開ける
# ---------------------------------------------------------------------------

RIFF = bars(
    "D3:2'> D3:2' r:2 D3:2' r:2 F3:2'> G3:2 F3:2",
    "D3:2'> D3:2' r:2 A3:4> G3:2 F3:2 C3:2",
    "Bb2:2'> Bb2:2' r:2 Bb2:2' r:2 D3:2'> F3:2 D3:2",
    "C3:2'> C3:2' r:2 E3:2' G3:4> C4:2' E4:2'",
)
VERSE = bars(
    "D4:6> E4:2 F4:4 A4:4~",
    "A4:6> G4:2 F4:2 E4:2 D4:4",
    "F4:6> E4:2 D4:4 F4:4",
    "E4:10 r:2 C4:2' E4:2'",
    "D4:6> E4:2 F4:4 A4:4~",
    "C5:6> Bb4:2 A4:4 F4:4",
    "B4:3> A4:3 G4:4 D4:2 G4:4",
    "A4:10 r:6",
)
# 力をためる所の旋律
CLOUD = bars(
    "G4:8 A4:4 Bb4:4", "D5:12 Bb4:4", "A4:16~", "F4:8 D4:8", "F4:6> E4:2 D4:4 F4:4", "G4:6> F4:2 E4:4 G4:4", "A4:16~", "C#5:8 E5:6 r:2",
)
PUSH = "0012001200120121"  # 弦の16分の刻み。3・3・2 の形を混ぜて前のめりに聞かせる
DRIVE_KICK = "x.....x.x..x...."
DRIVE_SNARE = "....x..3.3..x..3"
DRIVE_BASS = "R.R.R.R.R.R.O.R."
TOM_FILL = {
    "snare": "x.x5x...........",
    "tom1": "......xx........",
    "tom2": "........xx.x....",
    "tom3": "............xxxx",
}


def _fill(pattern: str, name: str, bar_count: int) -> str:
    """最後の小節だけ、太鼓を高いほうから低いほうへ流す."""
    return last_bar(pattern, TOM_FILL[name], bar_count)


def drive(bar_count: int, cymbal: str = "hat") -> dict[str, Drums]:
    """走り続けるドラム。最後の小節は太鼓の流し."""
    silent = "." * BAR
    return {
        "kick": Drums(last_bar(DRIVE_KICK, "x.......x.......", bar_count)),
        "snare": Drums(_fill(DRIVE_SNARE, "snare", bar_count)),
        "tom1": Drums(_fill(silent, "tom1", bar_count)),
        "tom2": Drums(_fill(silent, "tom2", bar_count)),
        "tom3": Drums(_fill(silent, "tom3", bar_count)),
        "crash": Drums(once("x", bar_count)),
        cymbal: Drums("x353x353x353x353" if cymbal == "hat" else "x.6.x.6.x.6.x.6."),
    }


bgm_battle = Song(
    "bgm_battle", 160.0, reverb_decay=1.5, space="hall", gain_db=-3.5,
    buses={
        "tp1": Bus(TRUMPET, pan=0.12, reverb_send=0.22, gain=1.35),
        "tp2": Bus(TRUMPET, pan=0.26, reverb_send=0.22, gain=0.74),
        "tb": Bus(TROMBONE, pan=-0.20, reverb_send=0.20, gain=0.92),
        "horn": Bus(HORN, pan=-0.34, reverb_send=0.32, gain=0.44),
        "tuba": Bus(TUBA, pan=-0.06, reverb_send=0.12, gain=0.44),
        "bass": Bus(BASS_GUITAR, reverb_send=0.03, gain=0.54, drive=0.8),
        "spic": Bus(STRINGS_SHORT, pan=-0.38, reverb_send=0.20, gain=1.35, highpass_hz=200.0),
        "spic_low": Bus(STRINGS_SHORT_LOW, pan=0.36, reverb_send=0.18, gain=1.1),
        "strings": Bus(STRINGS_LONG, pan=-0.24, reverb_send=0.32, gain=0.26, highpass_hz=200.0),
        "timp": Bus(TIMPANI, pan=0.10, reverb_send=0.25, gain=0.38),
        **drum_kit(0.80, 0.16),
    },
    sections=[
        Section(
            "リフ", ["Dm", "Dm", "Bb", "C"],
            {
                "tb": Melody(RIFF),
                "tuba": Melody(shift_octave(RIFF, -1)),
                "tp1": Melody(bars("F5:2'> r:14", "r:12 A5:2'> r:2", "F5:2'> r:14", "r:8 E5:2'> E5:2' G5:2' C6:2'>")),
                "tp2": Melody(bars("A4+D5:2'> r:14", "r:12 D5+F5:2'> r:2", "Bb4+D5:2'> r:14", "r:8 G4+C5:2'> G4+C5:2' C5+E5:2' E5+G5:2'>")),
                "spic": Arp(PUSH, octave=4),
                "bass": Bass(DRIVE_BASS, octave=2),
                **drive(4),
            },
        ),
        Section(
            "追う", ["Dm", "Dm", "Bb", "C", "Dm", "F", "G", "A"],
            {
                "tb": Melody(VERSE),
                "tp1": Melody(bars(REST, "r:10 F5:2'> r:4", REST, "r:10 G5:2'> r:4", REST, "r:10 A5:2'> r:4", REST, "r:8 A4:2' C#5:2' E5:2' A5:2'>")),
                "tp2": Melody(bars(REST, "r:10 A4+D5:2'> r:4", REST, "r:10 C5+E5:2'> r:4", REST, "r:10 C5+F5:2'> r:4", REST, "r:8 E4:2' A4:2' C#5:2' C#5+E5:2'>")),
                "spic": Arp(PUSH, octave=4),
                "spic_low": Bass("R.RR.RR.R.RR.RR.", octave=3),
                "bass": Bass(DRIVE_BASS, octave=2),
                **drive(8),
            },
        ),
        Section(
            "持ち上げる", ["Bb", "C", "Gm", "A"],
            {
                "tp1": Melody(bars("F5:3> F5:3> F5:10", "G5:3> G5:3> G5:10", "Bb5:3> Bb5:3> Bb5:10", "C#6:3> C#6:3> A5:6 r:4")),
                "tp2": Melody(bars("Bb4+D5:3> Bb4+D5:3> Bb4+D5:10", "C5+E5:3> C5+E5:3> C5+E5:10", "D5+G5:3> D5+G5:3> D5+G5:10", "E5+A5:3> E5+A5:3> C#5+E5:6 r:4")),
                "tb": Melody(bars("Bb3+D3:3> Bb3+D3:3> Bb3+F3:10", "C4+E3:3> C4+E3:3> C4+G3:10", "D4+G3:3> D4+G3:3> D4+Bb3:10", "C#4+A3:3> C#4+A3:3> E4+A3:6 r:4")),
                "tuba": Bass("R--R--R---------", octave=2),
                "spic": Arp("0123012301230123", octave=4),
                "spic_low": Bass("R.RR.RR.R.RR.RR.", octave=3),
                "bass": Bass("R--R--R-R-R-R-R-", octave=2),
                "timp": Bass(last_bar("R..R..R.........", "R..R..R.....RRRR", 4), octave=2),
                "kick": Drums("x..x..x.x...x..."),
                "snare": Drums(last_bar("............x...", "x..x..x.x5676789", 4)),
                "hat": Drums("x...x...x...x..."),
                "crash": Drums("x..............."),
            },
        ),
        Section(
            "主題A", THEME_A_CHORDS,
            {
                "tp1": Melody(THEME_A),
                "tp2": Melody(THEME_A_LOW),
                "tb": Comp("x..x..x...x.x...", octave=3),
                "horn": Melody(THEME_A_COUNTER),
                "strings": Melody(shift_octave(THEME_A_COUNTER, 2)),
                "spic": Arp("0121012101210123", octave=4),
                "spic_low": Bass("R.RR.RR.R.RR.RR.", octave=3),
                "bass": Bass("R.RR.R.RR.RR.RO.", octave=2),
                "tuba": Bass("R--R--R---R-R---", octave=2),
                **drive(8, "ride"),
            },
        ),
        Section(
            # 最後の小節だけ短調に戻し、次の「雲の中」へ暗く入る
            "主題B", [*THEME_B_CHORDS[:-1], "Dm"],
            {
                "tp1": Melody(THEME_B),
                "tp2": Melody(THEME_B_LOW),
                "tb": Melody(bars("D4+F3:16", "E4+G3:16", "F#4+A3:16", "D4+F#3:16", "D4+G3:16", "C#4+E3:16", "A3+F#3:16", "D3:2'> D3:2' r:2 F3:4> G3:2 A3:2 C4:2")),
                "horn": Melody(bars("Bb3:16", "C4:16", "D4:16", "F#4:16", "G4:16", "E4:16", "r:4 A4:4 D5:4 F#4:4", "A4:12 r:4")),
                "strings": Pad(octave=5, voice_lead=True),
                "spic": Arp("0121012101210123", octave=4),
                "bass": Bass("R.RR.R.RR.RR.RO.", octave=2),
                "tuba": Bass("R-------R-------", octave=2),
                **drive(8, "ride"),
            },
        ),
        Section(
            "雲の中", ["Gm", "Gm", "Dm", "Dm", "Bb", "C", "A7", "A7"],
            {
                # ホルンだけでは低い音の刻みに埋もれるので、トロンボーンと同じ高さで重ねる
                "horn": Melody(CLOUD),
                "tb": Melody(CLOUD),
                "tp1": Melody(bars(REST, REST, REST, REST, REST, REST, "r:12 A4:2' C#5:2'", "E5:2' A4:2' C#5:2' E5:2' G5:2'> E5:2' G5:2' A5:2'>")),
                "strings": Pad(octave=4, voice_lead=True),
                "spic": Arp("0.120.120.120.12", octave=4),
                "spic_low": Bass("R.RR.RR.R.RR.RR.", octave=3),
                "bass": Bass(last_bar("R-------R-----R-", "R.R.R.R.RRRRRRRR", 8), octave=2),
                "timp": Bass(last_bar("R...........R.R.", "R.R.R.R.RRRRRRRR", 8), octave=2),
                "kick": Drums(last_bar("x.......x.......", "x...x...x.x.x.x.", 8)),
                "tom3": Drums("x..5..5...5..5.."),
                "hat": Drums("x...5...x...5..."),
                "snare": Drums("." * BAR * 6 + "....5.......5..." + "5.5.6.6.77889999"),
                "crash": Drums(once("7", 8)),
            },
        ),
    ],
)


# ---------------------------------------------------------------------------
# リザルト: 着陸してひと息。ホルンが主題Bを、柔らかいトランペットが主題Aをゆっくり歌う
# ---------------------------------------------------------------------------

REST_DRUMS = {
    "ride": Drums("5...3...5...3.2."),
    "rim": Drums("........4......."),
    "kick": Drums("5.........4....."),
}

bgm_result = Song(
    "bgm_result", 84.0, reverb_decay=2.6, space="hall", gain_db=-4.0,
    buses={
        "tp1": Bus(TRUMPET_SOFT, pan=0.10, reverb_send=0.42, gain=0.72),
        "horn": Bus(HORN, pan=-0.22, reverb_send=0.48, gain=0.62),
        "tb": Bus(TROMBONE_SOLO, pan=-0.34, reverb_send=0.35, gain=0.17),
        "bass": Bus(BASS_SOFT, reverb_send=0.08, gain=0.46),
        "strings": Bus(STRINGS_LONG, pan=-0.24, reverb_send=0.45, gain=0.22, highpass_hz=150.0),
        "strings_low": Bus(STRINGS_LOW, pan=0.26, reverb_send=0.40, gain=0.28),
        "pizz": Bus(PIZZICATO, pan=0.34, reverb_send=0.35, gain=0.50, highpass_hz=140.0),
        "glock": Bus(GLOCKEN, pan=0.26, reverb_send=0.45, gain=0.22),
        **drum_kit(1.1, 0.25),
    },
    sections=[
        Section(
            "見渡す", ["Gmaj7", "A", "F#m7", "Bm7", "Em7", "A7", "Dmaj7", "D7"],
            {
                "horn": Melody(bars(
                    "D5:10 B4:2 D5:4", "E5:10 C#5:2 E5:4", "C#5:8 A4:4 C#5:4", "D5:12 B4:4",
                    "G4:6 F#4:2 G4:4 B4:4", "A4:6 G4:2 E4:4 C#4:4", "D4:12 F#4:4", "A4:12 r:4",
                )),
                "strings": Pad(octave=4, voice_lead=True),
                "strings_low": Bass("R---------------", octave=3),
                "bass": Bass("R-----R-F-------", octave=2),
                "pizz": Arp("0.1.2.3.2.1.2.1.", octave=4),
                "glock": Melody(bars(REST, REST, REST, "r:8 F#6:2 B6:6", REST, REST, "r:4 A5:2 D6:2 F#6:8", REST)),
                **REST_DRUMS,
            },
        ),
        Section(
            "思い出す", ["D", "Bm7", "C", "G", "Bm7", "G", "Em7", "A7"],
            {
                "tp1": Melody(bars(
                    "D5:6~ E5:2~ F#5:4~ A5:4~", "A5:6~ G5:2~ F#5:2~ E5:2~ D5:4", "E5:6~ F#5:2~ G5:4~ E5:4", "D5:12 r:4",
                    "F#5:6~ G5:2~ F#5:4~ D5:4", "B5:6~ A5:2~ G5:4~ D5:4", "E5:6~ F#5:2~ G5:4~ F#5:4", "E5:12 r:4",
                )),
                "horn": Melody(shift_octave(THEME_A_COUNTER, 0)),
                "tb": Pad(octave=3, voice_lead=True),
                "strings": Pad(octave=4, voice_lead=True),
                "strings_low": Bass("R---------------", octave=3),
                "bass": Bass("R-----R-F-----O-", octave=2),
                "pizz": Arp("0.1.2.3.2.1.2.1.", octave=4),
                "glock": Melody(bars("r:8 F#6:2 A6:6", REST, REST, "r:4 G5:2 B5:2 D6:8", REST, "r:8 D6:2 G6:6", REST, "r:4 A5:2 C#6:2 E6:8")),
                **REST_DRUMS,
                "crash": Drums(once("2", 8)),
            },
        ),
    ],
)


# ---------------------------------------------------------------------------
# エース・戦艦: 名前のある強敵との勝負。いつもの戦闘(ニ短調)と一聴で違うと分かるように、
# 決闘を思わせるスペイン風の下り(Am→G→F→E)にする。トランペットが名乗りを上げ、開けた所で一度だけ明るく歌う
# ---------------------------------------------------------------------------

DUEL_RIFF = bars(
    "E3:2'> E3:2' r:2 E3:2' F3:4> E3:2 D3:2",
    "E3:2'> E3:2' r:2 G3:4> F3:2 E3:2 D3:2",
    "E3:2'> E3:2' r:2 E3:2' F3:4> G3:2 A3:2",
    "B3:4> A3:2 G#3:2 F3:4> E3:4",
)
DUEL_A = bars(
    "E5:6> D5:2 C5:4 B4:4~",
    "B4:6> C5:2 D5:4 G5:4",
    "A5:6> G5:2 F5:4 C5:4",
    "E5:10 r:2 E5:2' G#5:2'",
    "A5:6> G#5:2 A5:4 C6:4~",
    "B5:6> A5:2 G5:4 D5:4",
    "F5:3> G5:3 A5:4 G5:2 F5:4",
    "G#5:3> F5:3 E5:10",
)
DUEL_A_LOW = bars(
    "C5:6> B4:2 A4:4 G4:4~",
    "G4:6> A4:2 B4:4 D5:4",
    "F5:6> E5:2 C5:4 A4:4",
    "G#4:10 r:2 B4:2' E5:2'",
    "E5:6> E5:2 E5:4 A5:4~",
    "G5:6> F5:2 D5:4 B4:4",
    "C5:3> E5:3 F5:4 E5:2 C5:4",
    "B4:3> D5:3 B4:10",
)
DUEL_B = bars(
    "A5:10 F5:2 A5:4", "B5:10 G5:2 B5:4", "C6:8 G5:4 E5:4", "A5:12 G5:4",
    "F5:6> G5:2 A5:4 C6:4", "B5:6> A5:2 G5:4 D5:4", "E5:8 G#5:8", "B5:14 r:2",
)
DUEL_B_LOW = bars(
    "F5:10 C5:2 F5:4", "G5:10 D5:2 G5:4", "G5:8 E5:4 C5:4", "E5:12 E5:4",
    "C5:6> C5:2 F5:4 A5:4", "G5:6> F5:2 D5:4 B4:4", "B4:8 E5:8", "G#5:14 r:2",
)
# にらみ合い。低い所をホルンとトロンボーンがうねる
STARE = bars("A3:8 C4:4 B3:4", "A3:12 E4:4", "F4:8 E4:4 C4:4", "A3:16", "D4:8 F4:4 E4:4", "D4:12 A4:4", "G#4:16~", "B4:14 r:2")

bgm_ace = Song(
    "bgm_ace", 168.0, reverb_decay=1.6, space="hall", gain_db=-3.5,
    buses={
        "tp1": Bus(TRUMPET, pan=0.12, reverb_send=0.24, gain=1.35),
        "tp2": Bus(TRUMPET, pan=0.26, reverb_send=0.24, gain=0.76),
        "tb": Bus(TROMBONE, pan=-0.20, reverb_send=0.20, gain=0.95),
        "horn": Bus(HORN, pan=-0.34, reverb_send=0.32, gain=0.46),
        "tuba": Bus(TUBA, pan=-0.06, reverb_send=0.12, gain=0.46),
        "bass": Bus(BASS_GUITAR, reverb_send=0.03, gain=0.54, drive=0.9),
        "spic": Bus(STRINGS_SHORT, pan=-0.38, reverb_send=0.20, gain=1.35, highpass_hz=200.0),
        "spic_low": Bus(STRINGS_SHORT_LOW, pan=0.36, reverb_send=0.18, gain=1.1),
        "strings": Bus(STRINGS_LONG, pan=-0.24, reverb_send=0.32, gain=0.27, highpass_hz=200.0),
        "timp": Bus(TIMPANI, pan=0.10, reverb_send=0.25, gain=0.42),
        **drum_kit(0.82, 0.16),
    },
    sections=[
        Section(
            "名乗り", ["Em", "Em", "Em", "E"],
            {
                "tb": Melody(DUEL_RIFF),
                "tuba": Melody(shift_octave(DUEL_RIFF, -1)),
                "tp1": Melody(bars("r:8 C6:4> B5:4", REST, "r:8 C6:4> D6:2' C6:2'", "B5:4> A5:2 G#5:2 F5:4> E5:4")),
                "tp2": Melody(bars("r:8 F5+A5:4> E5+G5:4", REST, "r:8 F5+A5:4> G5+B5:2' F5+A5:2'", "G#5:4> F5:2 E5:2 D5:4> B4:4")),
                "spic": Arp(PUSH, octave=4),
                "bass": Bass(DRIVE_BASS, octave=2),
                "timp": Bass("R...R.R.R.......", octave=2),
                **drive(4),
            },
        ),
        Section(
            "決闘", ["Am", "G", "F", "E", "Am", "G", "F", "E"],
            {
                "tp1": Melody(DUEL_A),
                "tp2": Melody(DUEL_A_LOW),
                "tb": Comp("x..x..x...x.x...", octave=3),
                "horn": Melody(bars("A3:16", "B3:16", "C4:16", "B3:16", "E4:16", "D4:16", "C4:16", "B3:12 r:4")),
                "spic": Arp("0121012101210123", octave=4),
                "spic_low": Bass("R.RR.RR.R.RR.RR.", octave=3),
                "bass": Bass("R.RR.R.RR.RR.RO.", octave=2),
                "tuba": Bass("R--R--R---R-R---", octave=2),
                **drive(8, "ride"),
            },
        ),
        Section(
            "開ける", ["F", "G", "C", "Am", "F", "G", "E", "E"],
            {
                "tp1": Melody(DUEL_B),
                "tp2": Melody(DUEL_B_LOW),
                "tb": Melody(bars("F3+C4:16", "G3+D4:16", "G3+E4:16", "A3+E4:16", "A3+F4:16", "B3+G4:16", "B3+E4:16", "E3:2'> E3:2' r:2 F3:4> G#3:2 B3:2 D4:2")),
                "horn": Melody(bars("A3:16", "B3:16", "C4:16", "C4:16", "C4:16", "D4:16", "E4:8 D4:8", "B3:14 r:2")),
                "strings": Pad(octave=5, voice_lead=True),
                "spic": Arp("0121012101210123", octave=4),
                "bass": Bass("R.RR.R.RR.RR.RO.", octave=2),
                "tuba": Bass("R-------R-------", octave=2),
                "timp": Bass(last_bar("R.......R.......", "R.R.R.R.RRRRRRRR", 8), octave=2),
                **drive(8, "ride"),
            },
        ),
        Section(
            "にらみ合い", ["Am", "Am", "F", "F", "Dm", "Dm", "E", "E"],
            {
                "horn": Melody(STARE),
                "tb": Melody(STARE),
                "tp1": Melody(bars(REST, REST, REST, REST, REST, REST, "r:12 E5:2' G#5:2'", "B5:2' E5:2' G#5:2' B5:2' D6:2'> B5:2' D6:2' E6:2'>")),
                "strings": Pad(octave=4, voice_lead=True),
                "spic": Arp("0.120.120.120.12", octave=4),
                "spic_low": Bass("R.RR.RR.R.RR.RR.", octave=3),
                "bass": Bass(last_bar("R-----R-R-----R-", "R.R.R.R.RRRRRRRR", 8), octave=2),
                "timp": Bass(last_bar("R.....R.....R.R.", "R.R.R.R.RRRRRRRR", 8), octave=2),
                "kick": Drums(last_bar("x.....x.x.......", "x...x...x.x.x.x.", 8)),
                "tom3": Drums("x..5..5...5..5.."),
                "hat": Drums("x...5...x...5..."),
                "snare": Drums("." * BAR * 6 + "....5.......5..." + "5.5.6.6.77889999"),
                "crash": Drums(once("7", 8)),
            },
        ),
    ],
)


# ---------------------------------------------------------------------------
# 風船まつり: 空のお祭り。チューバの「ブン」と裏打ちの「チャ」に乗って、ミュートのトランペットとグロッケンが跳ね回る(ヘ長調)
# ---------------------------------------------------------------------------

FESTIVAL_A = bars(
    "C5:2' F5:2' A5:2' F5:2' C6:4> A5:2' F5:2'",
    "C5:2' F5:2' A5:2' F5:2' A5:6 r:2",
    "D6:4> Bb5:2' D6:2' F5:4 Bb5:4",
    "C6:4> A5:2' C6:2' F5:6 r:2",
    "E5:2' G5:2' Bb5:2' G5:2' C6:4> Bb5:2' G5:2'",
    "E5:2' G5:2' Bb5:2' G5:2' D6:4> C6:4",
    "A5:4> F5:2' A5:2' C6:4> A5:4",
    "F5:4> r:4 C5:2' D5:2' E5:2' r:2",
)
FESTIVAL_PARTY = {
    "tuba": Bass("R---F---R---F---", octave=2),
    "bass": Bass("R---F---R---F---", octave=2),
    "pizz": Comp("..x...x...x...x.", octave=4),
    "kick": Drums("x.......x......."),
    "hat": Drums("..x...x...x...x."),
}

bgm_festival = Song(
    "bgm_festival", 144.0, reverb_decay=1.4, space="hall", gain_db=-3.5,
    buses={
        "tp1": Bus(TRUMPET_MUTE, pan=0.10, reverb_send=0.20, gain=1.0),
        "tp2": Bus(TRUMPET, pan=0.26, reverb_send=0.22, gain=0.60),
        "tb": Bus(TROMBONE_SOLO, pan=-0.18, reverb_send=0.20, gain=0.86),
        "tuba": Bus(TUBA, pan=-0.06, reverb_send=0.15, gain=0.56),
        "bass": Bus(BASS_SOFT, reverb_send=0.05, gain=0.34),
        "pizz": Bus(PIZZICATO, pan=0.36, reverb_send=0.25, gain=0.60, highpass_hz=140.0),
        "spic": Bus(STRINGS_SHORT, pan=-0.36, reverb_send=0.22, gain=0.9, highpass_hz=200.0),
        "glock": Bus(GLOCKEN, pan=0.28, reverb_send=0.30, gain=0.30),
        **drum_kit(0.85, 0.16),
    },
    sections=[
        Section(
            "まつり", ["F", "F", "Bb", "F", "C7", "C7", "F", "F"],
            {
                "tp1": Melody(FESTIVAL_A),
                "glock": Melody(FESTIVAL_A),
                "tb": Melody(bars(REST, "r:10 C4:2' D4:2' E4:2'", REST, "r:10 F4:2' E4:2' D4:2'", REST, REST, REST, "F4:4> r:12")),
                **FESTIVAL_PARTY,
                "snare": Drums(last_bar("....x..3....x.33", "x..xx..xx.x5678x", 8)),
                "crash": Drums(once("7", 8)),
            },
        ),
        Section(
            "おどけるトロンボーン", ["Bb", "Bb", "F", "F", "G7", "G7", "C7", "C7"],
            {
                "tb": Melody(bars(
                    "D4:6 F4:2' Bb4:8", "A4:4 Bb4:4 D4:6 r:2", "C4:6 F4:2' A4:8", "G4:4 A4:4 C4:6 r:2",
                    "B3:6 D4:2' G4:8", "F4:4 G4:4 B3:6 r:2", "E4:4 G4:4 Bb4:4 C5:4", "C5:4> r:12",
                )),
                "tp1": Melody(bars(REST, "r:12 F5:2' Bb5:2'", REST, "r:12 F5:2' A5:2'", REST, "r:12 D5:2' G5:2'", REST, "C5:2' D5:2' E5:2' G5:2' Bb5:2' G5:2' E5:2' r:2")),
                "glock": Melody(bars("r:12 F6:2 D6:2", REST, "r:12 F6:2 C6:2", REST, "r:12 F6:2 B5:2", REST, REST, REST)),
                **FESTIVAL_PARTY,
                "spic": Arp("0.1.2.1.0.1.2.1.", octave=4),
                "snare": Drums(last_bar("....x..3....x.33", "x..xx..xx.x5678x", 8)),
                "crash": Drums(once("6", 8)),
            },
        ),
        Section(
            "みんなで", ["F", "F", "Bb", "F", "C7", "C7", "F", "F"],
            {
                "tp1": Melody(FESTIVAL_A),
                "tp2": Melody(FESTIVAL_A),
                "glock": Melody(FESTIVAL_A),
                "tb": Comp("....x.x.....x.x.", octave=3),
                **FESTIVAL_PARTY,
                "spic": Arp("0121012101210121", octave=4),
                "snare": Drums(last_bar("..x.x.x3..x.x.33", "x..xx..xx.x5678x", 8)),
                "crash": Drums(once("x", 4) * 2),
            },
        ),
    ],
)


# ---------------------------------------------------------------------------
# イベントに成功した合図。どの曲の上にも重なるので、和音を1つに絞って短く言い切る
# ---------------------------------------------------------------------------

jingle_success = Song(
    "jingle_success", 160.0, reverb_decay=1.8, space="hall", gain_db=-4.0, loop=False, tail_sec=1.6,
    buses={
        "tp1": Bus(TRUMPET, pan=0.12, reverb_send=0.32, gain=1.35),
        "tp2": Bus(TRUMPET, pan=0.26, reverb_send=0.32, gain=0.85),
        "tb": Bus(TROMBONE, pan=-0.20, reverb_send=0.30, gain=0.85),
        "glock": Bus(GLOCKEN, pan=0.28, reverb_send=0.35, gain=0.30),
        "timp": Bus(TIMPANI, pan=0.10, reverb_send=0.30, gain=0.45),
        **drum_kit(0.6, 0.25),
    },
    sections=[
        Section(
            "やった!", ["D", "D"],
            {
                "tp1": Melody(bars("A4:2'> A4:1' A4:1' D5:2'> F#5:2'> A5:8>~", "A5:6 r:10")),
                "tp2": Melody(bars("F#4:2'> F#4:1' F#4:1' A4:2'> D5:2'> D5+F#5:8>~", "D5+F#5:6 r:10")),
                "tb": Melody(bars("D3+A3:2'> D3+A3:1' D3+A3:1' F#3+D4:2'> A3+D4:2'> D3+A3+D4:8>~", "D3+A3+D4:6 r:10")),
                "glock": Melody(bars("r:8 A5:1 D6:1 F#6:1 A6:5", REST)),
                "timp": Melody(bars("D2:2 D2:1 D2:1 D2:2 A2:2 D2:8", REST)),
                "snare": Drums("x.xxx.x.x......." + "." * BAR),
                "crash": Drums("........x......." + "." * BAR),
            },
        ),
    ],
)

SONGS: list[Song] = [bgm_title, bgm_custom, bgm_battle, bgm_result, bgm_ace, bgm_festival, jingle_success]
