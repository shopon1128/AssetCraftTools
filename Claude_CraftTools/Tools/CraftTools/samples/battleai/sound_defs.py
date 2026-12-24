"""実例: BattleAI(見下ろし型の1対1シューター)の SE と BGM.

出典: BattleAI の tools/soundgen/songs.py と sfx.py の SE_DEFS(2026-10-07 移植)。
新しいプロジェクトの sound_defs.py を書くときの手本。音色(LEAD・ARP など)や SE のレイヤー構成は、
そのままコピーして値を変えて使ってよい。

ここは「何を鳴らすか」だけを書く。音の作り方は sound/ の arranger.py / sfx.py / synth.py 側。
譜面の書式は .claude/skills/craft-sound/references/score_format.md を参照。
移植時に書式を新しい形(Section の parts にパートの種類を書く)へ直した。譜面・音色の値は元のままで、
発音のタイミング・音程・長さは全パートで元と一致することを確かめてある。ただし次の2点を意図して変えたため、
元の BattleAI が書き出した WAV とはバイト単位では一致しない:
    - 音の揺らぎ(乱数)を、曲名・パート名・区間名ごとに分けて作るようにした
    - ディレイの跳ね返りを、1回ごとにローパスを重ねて暗くするようにした(以前は最後に1回だけ)。ディレイを使うパートの残響は以前より暗い

曲のコンセプト:
    AIとの1対1、霧で相手が見えない緊張感、モノトーンの絵柄。
    → レトロな矩形波を軸に、ディレイとリバーブで奥行きを足した「冷たく、でも熱い」エレクトロ寄りチップチューン。

書き出し(動作確認):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py \
        --defs Tools/CraftTools/samples/battleai/sound_defs.py --out <一時フォルダ>
"""

from __future__ import annotations

from sound_api import Arp, Bass, Bus, Comp, Drums, Instrument, Layer, Melody, Pad, SeDef, Section, Song, last_bar, once


# ---------------------------------------------------------------------------
# 共通の音色
# ---------------------------------------------------------------------------

# 主旋律: 細めの矩形波にオクターブ上を薄く重ね、伸ばした音にだけビブラート
LEAD = Instrument(
    wave="pulse", duty=0.25, volume=0.14, attack=0.004, decay=0.18, sustain=0.6, release=0.10,
    vibrato_rate=5.5, vibrato_depth=0.15, vibrato_delay=0.18, slide_from=0.6, slide_time=0.02, octave_layer=0.25,
)
# 細い矩形波の16分アルペジオ(ファミコン的な「チリチリ」した刻み)
ARP = Instrument(wave="pulse", duty=0.125, volume=0.13, attack=0.001, decay=0.07, sustain=0.25, release=0.04)
# 太めの矩形波ベース(ローパスで角を落としてから使う)
BASS = Instrument(wave="pulse", duty=0.35, volume=0.32, attack=0.002, decay=0.12, sustain=0.55, release=0.03)
# 白玉の和音。揺らした3本のノコギリ波で厚みを出す(チップ音の隙間を埋める役)
PAD = Instrument(wave="supersaw", detune_cents=12.0, volume=0.06, attack=0.25, decay=0.6, sustain=0.75, release=0.5)
# ベル(FM)。リザルト/タイトルのきらめき担当
BELL = Instrument(wave="fm", fm_ratio=3.5, fm_index=2.2, fm_index_decay=0.25, volume=0.16, attack=0.002, decay=0.6, sustain=0.2, release=0.6)
# エレピ風(FM)。リザルトのコード担当
KEYS = Instrument(wave="fm", fm_ratio=1.0, fm_index=1.3, fm_index_decay=0.35, volume=0.07, attack=0.004, decay=0.8, sustain=0.45, release=0.35)
# 柔らかい三角波(リザルトのベース・つま弾き)
SOFT_BASS = Instrument(wave="triangle", volume=0.42, attack=0.006, decay=0.3, sustain=0.7, release=0.08)
PLUCK = Instrument(wave="triangle", volume=0.12, attack=0.001, decay=0.12, sustain=0.1, release=0.1)

DRUM_BUSES: dict[str, Bus] = {
    "kick": Bus(gain=0.85),
    "snare": Bus(gain=0.40, reverb_send=0.18),
    "hat": Bus(gain=0.45, pan=0.25),
    "ohat": Bus(gain=0.35, pan=0.25),
    "crash": Bus(gain=0.20, reverb_send=0.2),
    "tom": Bus(gain=0.55, reverb_send=0.15),
}


# ---------------------------------------------------------------------------
# バトル(InGame): Dマイナー / 150BPM / 32小節 ≒ 51秒ループ
#   A : 刻みとベースだけで緊張感を作る(索敵中の空気)
#   A': 主旋律が入る
#   B : コードが明るい方へ動いて押し返す(撃ち合いの高揚)
#   C1: ブレイク。霧の中で様子をうかがうような間
#   C2: スネアロールとライザーで溜めて、Aの頭へ戻る
# ---------------------------------------------------------------------------

_BATTLE_A_CHORDS = ["Dm", "Dm", "Bb", "C", "Dm", "Dm", "Bb", "A"]
_BATTLE_B_CHORDS = ["Bb", "C", "Am", "Dm", "Bb", "C", "A", "A"]

_BATTLE_BASS = "R.R.O.R.R.O.R.O."
_BATTLE_ARP = "01234321"
_BATTLE_KICK = "x.....x...x....."
_BATTLE_KICK_B = "x.....x.x.....x."
_BATTLE_SNARE = "....x.......x..."
_BATTLE_HAT = "7.4.7.4.7.4.7.47"
_BATTLE_FILL = "....x...6.7.8899"

_BATTLE_MELODY_A = (
    "D5:6 E5:2 F5:4 A5:4 "
    "G5:2 F5:2 E5:4 D5:4 A4:4 "
    "Bb4:4 D5:4 F5:6 G5:2 "
    "E5:6 D5:2 C5:4 E5:4 "
    "D5:6 E5:2 F5:4 A5:4 "
    "C6:4 A5:2 G5:2 F5:4 E5:4 "
    "F5:4 D5:4 Bb5:6 A5:2 "
    "A5:8 C#5:4 E5:4"
)
_BATTLE_MELODY_B = (
    "F5:8 D5:4 F5:4 "
    "G5:8 E5:4 G5:4 "
    "A5:6 G5:2 E5:4 C5:4 "
    "D5:8 F5:4 A5:4 "
    "Bb5:8 A5:4 F5:4 "
    "G5:6 A5:2 G5:4 E5:4 "
    "A5:4 E5:4 C#5:4 E5:4 "
    "G5:4 A5:4 Bb5:4 C#6:4"
)
_BATTLE_MELODY_C2 = "G5:8 A5:4 Bb5:4 D6:12 C6:4 C#6:8 E5:4 A5:4 C#6:4 E6:8 r:4"

BATTLE = Song(
    name="bgm_battle",
    bpm=150.0,
    reverb_decay=1.4,
    buses={
        "lead": Bus(LEAD, lowpass_hz=7000.0, delay_send=0.22, delay_beats=0.75, reverb_send=0.22),
        "arp": Bus(ARP, pan=0.2, lowpass_hz=6000.0, delay_send=0.35, delay_beats=0.75, reverb_send=0.12, sidechain=0.3),
        "bass": Bus(BASS, lowpass_hz=1500.0, sidechain=0.35),
        "pad": Bus(PAD, lowpass_hz=2200.0, highpass_hz=200.0, reverb_send=0.35, sidechain=0.6),
        **DRUM_BUSES,
    },
    sections=[
        Section("A", _BATTLE_A_CHORDS, parts={
            "bass": Bass(_BATTLE_BASS), "arp": Arp(_BATTLE_ARP, 4), "pad": Pad(3),
            "kick": Drums(_BATTLE_KICK), "snare": Drums(last_bar(_BATTLE_SNARE, _BATTLE_FILL, 8)),
            "hat": Drums(_BATTLE_HAT), "crash": Drums(once("x", 8)),
        }),
        Section("A'", _BATTLE_A_CHORDS, parts={
            "lead": Melody(_BATTLE_MELODY_A),
            "bass": Bass(_BATTLE_BASS), "arp": Arp(_BATTLE_ARP, 4), "pad": Pad(3),
            "kick": Drums(_BATTLE_KICK), "snare": Drums(last_bar(_BATTLE_SNARE, _BATTLE_FILL, 8)),
            "hat": Drums(_BATTLE_HAT), "crash": Drums(once("x", 8)),
        }),
        Section("B", _BATTLE_B_CHORDS, parts={
            "lead": Melody(_BATTLE_MELODY_B),
            "bass": Bass(_BATTLE_BASS), "arp": Arp(_BATTLE_ARP, 4), "pad": Pad(3),
            "kick": Drums(_BATTLE_KICK_B), "snare": Drums(_BATTLE_SNARE), "hat": Drums("7474747474747474"),
            "ohat": Drums("..6...6...6...6."), "crash": Drums(once("x", 8)),
        }),
        Section("C1", ["Dm", "Dm", "Bb", "Bb"], parts={
            "arp": Arp("0.2.1.3.2.4.3.1.", 4), "pad": Pad(3),
            "kick": Drums("x..............."), "crash": Drums(once("x", 4)),
        }),
        Section("C2", ["Gm", "Gm", "A", "A"], riser=True, parts={
            "lead": Melody(_BATTLE_MELODY_C2),
            "bass": Bass("R.R.R.R.R.R.R.R."), "arp": Arp(_BATTLE_ARP, 4), "pad": Pad(3),
            "kick": Drums("x...x...x...x..."),
            "snare": Drums("....3.......3..." * 2 + "3.3.4.4.5.5.6.6." + "7777888899999xxx"),
            "hat": Drums("4.4.4.4.4.4.4.4."),
        }),
    ],
)


# ---------------------------------------------------------------------------
# タイトル: Aマイナー / 124BPM
#   イントロ(2小節): 霧が晴れていくようにフェードイン → ループ本体へ
#   ループ(24小節 ≒ 46秒): T1 刻みだけ → T2 主旋律 → T3 サビ(少し高揚)
#   AI選択画面にもそのまま流れ続ける想定なので、主張しすぎない明るさにしている
# ---------------------------------------------------------------------------

_TITLE_CHORDS = ["Am", "F", "C", "G", "Am", "F", "C", "G"]
_TITLE_CHORDS_HOOK = ["F", "G", "Em", "Am", "F", "G", "E", "E"]
_TITLE_BASS = "R..R..R.O..R..O."
_TITLE_ARP = "0.1.2.3.4.3.2.1."
_TITLE_KICK = "x...x...x...x..."
_TITLE_SNARE = "....6.......6..."
_TITLE_HAT = "..x...x...x...x."

_TITLE_MELODY = (
    "A4:2 C5:2 E5:4 D5:2 C5:2 D5:4 "
    "C5:4 A4:4 C5:4 F5:4 "
    "E5:6 D5:2 C5:4 G5:4 "
    "G5:4 F5:2 E5:2 D5:8 "
    "A4:2 C5:2 E5:4 D5:2 C5:2 D5:4 "
    "F5:4 E5:4 F5:4 A5:4 "
    "G5:6 E5:2 C5:4 E5:4 "
    "D5:8 B4:4 D5:4"
)
_TITLE_MELODY_HOOK = (
    "A5:8 G5:4 F5:4 "
    "G5:8 F5:4 D5:4 "
    "E5:6 G5:2 B5:4 G5:4 "
    "A5:12 E5:4 "
    "C6:6 A5:2 F5:4 A5:4 "
    "B5:6 G5:2 D5:4 G5:4 "
    "G#5:8 E5:4 B4:4 "
    "E5:4 G#5:4 B5:4 D6:4"
)

_TITLE_BUSES: dict[str, Bus] = {
    "lead": Bus(LEAD, lowpass_hz=6500.0, delay_send=0.3, delay_beats=0.75, reverb_send=0.3),
    "arp": Bus(ARP, pan=-0.2, lowpass_hz=5500.0, delay_send=0.4, delay_beats=0.75, reverb_send=0.2, sidechain=0.3, gain=1.3),
    "bell": Bus(BELL, pan=0.3, delay_send=0.25, delay_beats=1.5, reverb_send=0.35),
    "bass": Bus(BASS, lowpass_hz=1100.0, sidechain=0.4),
    "pad": Bus(PAD, lowpass_hz=2600.0, highpass_hz=200.0, reverb_send=0.4, sidechain=0.55),
    **DRUM_BUSES,
}

TITLE_INTRO = Song(
    name="bgm_title_intro",
    bpm=124.0,
    reverb_decay=1.8,
    loop=False,
    tail_sec=0.0,  # 小節ぴったりで切る(後ろにループ本体が続くため)
    buses=_TITLE_BUSES,
    sections=[
        Section("Intro", ["F", "G"], riser=True, fade_in=True, parts={
            "arp": Arp("0123432101234321", 4), "pad": Pad(3),
            "tom": Drums("." * 24 + "6.7.8.x."),
        }),
    ],
)

TITLE_LOOP = Song(
    name="bgm_title_loop",
    bpm=124.0,
    reverb_decay=1.8,
    buses=_TITLE_BUSES,
    sections=[
        Section("T1", _TITLE_CHORDS, parts={
            "bass": Bass(_TITLE_BASS), "arp": Arp(_TITLE_ARP, 4), "pad": Pad(3),
            "kick": Drums(_TITLE_KICK), "snare": Drums(_TITLE_SNARE), "hat": Drums(_TITLE_HAT), "crash": Drums(once("x", 8)),
        }),
        Section("T2", _TITLE_CHORDS, parts={
            "lead": Melody(_TITLE_MELODY),
            "bass": Bass(_TITLE_BASS), "arp": Arp(_TITLE_ARP, 4), "pad": Pad(3),
            "kick": Drums(_TITLE_KICK), "snare": Drums(_TITLE_SNARE), "hat": Drums(_TITLE_HAT), "crash": Drums(once("x", 8)),
        }),
        Section("T3", _TITLE_CHORDS_HOOK, parts={
            "lead": Melody(_TITLE_MELODY_HOOK),
            "bass": Bass(_TITLE_BASS), "arp": Arp(_TITLE_ARP, 4), "bell": Arp("0..1..2..3..4...", 5), "pad": Pad(3),
            "kick": Drums(_TITLE_KICK), "snare": Drums(last_bar(_TITLE_SNARE, "....6...5.6.7.89", 8)),
            "hat": Drums("4.x.4.x.4.x.4.x."), "crash": Drums(once("x", 8)),
        }),
    ],
)


# ---------------------------------------------------------------------------
# リザルト: Cメジャー / 92BPM / 16小節 ≒ 42秒ループ
#   勝ち・負けの両方で流れるため、喜びにも悔しさにも寄せない「一息つく」曲調
# ---------------------------------------------------------------------------

_RESULT_CHORDS = ["Fmaj7", "Em7", "Dm7", "Cmaj7", "Fmaj7", "Em7", "Dm7", "G"]
_RESULT_COMP = "x-----x---x-----"
_RESULT_BASS = "R-------..R-F-.."
_RESULT_DRUMS = {"kick": Drums("x.........x....."), "snare": Drums("....5.......5..."), "hat": Drums("4.3.4.3.4.3.4.3.")}
_RESULT_MELODY = (
    "A5:6 G5:2 E5:8 "
    "G5:6 D5:2 B4:8 "
    "C5:4 D5:4 F5:4 A5:4 "
    "G5:8 E5:8 "
    "A5:6 C6:2 B5:4 A5:4 "
    "G5:6 E5:2 D5:4 B4:4 "
    "C5:4 D5:4 E5:4 F5:4 "
    "D5:8 r:8"
)

RESULT = Song(
    name="bgm_result",
    bpm=92.0,
    reverb_decay=2.2,
    buses={
        "keys": Bus(KEYS, lowpass_hz=5000.0, reverb_send=0.3, sidechain=0.15),
        "bell": Bus(BELL, pan=0.15, delay_send=0.3, delay_beats=0.75, reverb_send=0.4),
        "pluck": Bus(PLUCK, pan=-0.3, delay_send=0.35, delay_beats=0.75, reverb_send=0.3),
        "bass": Bus(SOFT_BASS, lowpass_hz=700.0, sidechain=0.2),
        "kick": Bus(gain=0.6),
        "snare": Bus(gain=0.25, reverb_send=0.35, lowpass_hz=5000.0),
        "hat": Bus(gain=0.32, pan=0.3),
    },
    sections=[
        Section("R1", _RESULT_CHORDS, parts={
            "keys": Comp(_RESULT_COMP, 4), "bass": Bass(_RESULT_BASS), "pluck": Arp("0..2..1..3..2...", 5), **_RESULT_DRUMS,
        }),
        Section("R2", _RESULT_CHORDS, parts={
            "bell": Melody(_RESULT_MELODY),
            "keys": Comp(_RESULT_COMP, 4), "bass": Bass(_RESULT_BASS), "pluck": Arp("0..2..1..3..2...", 4), **_RESULT_DRUMS,
        }),
    ],
)


# ---------------------------------------------------------------------------
# ジングル(1回鳴らし。現状のAudioManagerには枠が無いので、使う場合はSEとして追加する)
# ---------------------------------------------------------------------------

JINGLE_WIN = Song(
    name="jingle_win",
    bpm=160.0,
    loop=False,
    tail_sec=2.0,
    buses={
        "lead": Bus(LEAD, lowpass_hz=7500.0, delay_send=0.2, delay_beats=0.5, reverb_send=0.3),
        "keys": Bus(Instrument(wave="pulse", duty=0.5, volume=0.06, attack=0.002, decay=0.2, sustain=0.5, release=0.3), lowpass_hz=4000.0, reverb_send=0.3),
        "bass": Bus(BASS, lowpass_hz=1500.0),
        **DRUM_BUSES,
    },
    sections=[
        Section("Win", ["Ab", "Bb", "C"], parts={
            "lead": Melody("C5:2 Eb5:2 Ab5:4 C5:2 Eb5:2 Ab5:4 D5:2 F5:2 Bb5:4 D5:2 F5:2 Bb5:4 C6:16"),
            "keys": Comp("x---x---x---x---" * 2 + "x---------------", 4),
            "bass": Bass("R.R.R.R.R.R.R.R." * 2 + "R---------------"),
            "kick": Drums("x...x...x...x..." * 2 + "x..............."),
            "snare": Drums("....x.......x..." + "....x...6.7.8.9." + "................"),
            "crash": Drums("x" + "." * 31 + "x" + "." * 15),
        }),
    ],
)

JINGLE_LOSE = Song(
    name="jingle_lose",
    bpm=100.0,
    loop=False,
    tail_sec=2.0,
    buses={
        "lead": Bus(
            Instrument(wave="pulse", duty=0.5, volume=0.2, attack=0.01, decay=0.2, sustain=0.7, release=0.3,
                       vibrato_rate=5.0, vibrato_depth=0.25, vibrato_delay=0.25),
            lowpass_hz=4500.0, delay_send=0.2, delay_beats=0.75, reverb_send=0.35,
        ),
        "pad": Bus(PAD, lowpass_hz=1800.0, highpass_hz=150.0, reverb_send=0.4),
        "bass": Bus(SOFT_BASS, lowpass_hz=600.0),
    },
    sections=[
        Section("Lose", ["Dm", "Dm"], parts={
            "lead": Melody("C5:4 B4:4 Bb4:4 A4:20"),
            "pad": Pad(3),
            "bass": Bass("R-------------------------------"),
        }),
    ],
)


# ---------------------------------------------------------------------------
# 書き出す曲(build.py が読む)
# ---------------------------------------------------------------------------

INTRO_LOOPS: list[tuple[Song, Song]] = [(TITLE_INTRO, TITLE_LOOP)]
SONGS: list[Song] = [BATTLE, RESULT, JINGLE_WIN, JINGLE_LOSE]


# ---------------------------------------------------------------------------
# SE(build.py が読む)
# ---------------------------------------------------------------------------

SE: dict[str, SeDef] = {
    # ---- 既存の枠(AudioManager.SEType)に対応するもの ----
    "se_click": SeDef(
        notes="UI決定音。短く明るい2音の『ピコッ』",
        gain_db=-4.0,
        layers=(
            Layer("pulse", dur=0.08, steps=((0.0, 1568.0), (0.028, 2093.0)), duty=0.5, tau=0.035, lowpass_hz=8000.0),
            Layer("triangle", dur=0.08, steps=((0.0, 784.0), (0.028, 1047.0)), gain=0.5, tau=0.04),
        ),
    ),
    "se_shot": SeDef(
        notes="ショット。両陣営で頻繁に鳴るので短く・刺さらない高さにしている",
        gain_db=-6.0,
        layers=(
            Layer("pulse", dur=0.12, f0=1500.0, f1=380.0, pitch_tau=0.03, duty=0.25, tau=0.045, lowpass_hz=7000.0),
            Layer("noise", dur=0.03, gain=0.35, tau=0.008, highpass_hz=4000.0),
            Layer("sine", dur=0.06, f0=300.0, f1=120.0, pitch_tau=0.02, gain=0.4, tau=0.02),
        ),
    ),
    "se_damage": SeDef(
        notes="被弾。ザラついた打撃+下降音で『当たった』がはっきり分かるように",
        gain_db=-1.0,
        layers=(
            Layer("pulse", dur=0.28, f0=420.0, f1=80.0, pitch_tau=0.06, duty=0.5, tau=0.09, crush=3, lowpass_hz=5000.0),
            Layer("noise", dur=0.22, gain=0.9, tau=0.05, lowpass_hz=3500.0, crush=2),
            Layer("sine", dur=0.22, f0=140.0, f1=45.0, pitch_tau=0.04, gain=0.9, tau=0.08),
        ),
    ),
    "se_decide": SeDef(
        notes="スタート/リトライ。上昇3音のあと、左右に跳ねるエコーで暗転(約0.8秒)に溶けていく",
        gain_db=-3.0,
        reverb_send=0.35,
        echo_repeats=8,  # 0.16秒×8 ≒ 1.3秒。暗転→読み込み→明転の間ずっと余韻が残る長さ
        echo_delay=0.16,
        echo_feedback=0.62,
        echo_darken_hz=5000.0,
        layers=(
            Layer("pulse", dur=0.4, steps=((0.0, 1047.0), (0.05, 1568.0), (0.1, 2093.0)), duty=0.5, tau=0.16, lowpass_hz=8000.0),
            Layer("triangle", dur=0.4, steps=((0.0, 523.0), (0.05, 784.0), (0.1, 1047.0)), gain=0.5, tau=0.18),
            Layer("pulse", dur=0.3, start=0.1, f0=2637.0, duty=0.125, gain=0.18, tau=0.1, lowpass_hz=9000.0),  # 最後の音に3度上を重ねて明るく開く
            Layer("sine", dur=0.08, f0=260.0, f1=110.0, pitch_tau=0.02, gain=0.35, tau=0.03),  # 押した手応え
        ),
    ),
    "se_back": SeDef(
        notes="戻る/タイトルに戻る。下降2音で、決定音より柔らかく控えめに",
        gain_db=-5.0,
        reverb_send=0.15,
        layers=(
            Layer("pulse", dur=0.2, steps=((0.0, 1568.0), (0.05, 1047.0)), duty=0.25, tau=0.07, lowpass_hz=5000.0),
            Layer("triangle", dur=0.2, steps=((0.0, 784.0), (0.05, 523.0)), gain=0.7, tau=0.08),
        ),
    ),
    # ---- 追加候補(AudioManagerに枠を足せば使える) ----
    "se_ready": SeDef(
        notes="READY? 表示。上昇する2音で注意を引く",
        gain_db=-3.0,
        reverb_send=0.3,
        layers=(
            Layer("pulse", dur=0.45, steps=((0.0, 880.0), (0.13, 1319.0)), duty=0.25, attack=0.004, tau=0.18, lowpass_hz=7000.0,
                  vibrato_rate=7.0, vibrato_depth=0.1),
            Layer("pulse", dur=0.45, steps=((0.0, 440.0), (0.13, 659.0)), duty=0.125, gain=0.4, attack=0.004, tau=0.18),
        ),
    ),
    "se_fight": SeDef(
        notes="FIGHT!!! 表示。低音の衝撃+和音の一撃",
        gain_db=0.0,
        reverb_send=0.35,
        layers=(
            Layer("sine", dur=0.6, f0=170.0, f1=42.0, pitch_tau=0.035, gain=1.0, tau=0.25),
            Layer("noise", dur=0.7, gain=0.6, tau=0.18, lowpass_sweep=(9000.0, 400.0)),
            Layer("saw", dur=0.8, f0=587.3, gain=0.22, tau=0.3, lowpass_hz=5000.0),
            Layer("saw", dur=0.8, f0=880.0, gain=0.18, tau=0.3, lowpass_hz=5000.0),
            Layer("pulse", dur=0.8, f0=1174.7, duty=0.25, gain=0.12, tau=0.3, lowpass_hz=6000.0),
        ),
    ),
    "se_dash": SeDef(
        notes="ダッシュ開始。風を切る短い『シュッ』",
        gain_db=-8.0,
        layers=(Layer("noise", dur=0.25, attack=0.02, tau=0.07, lowpass_sweep=(700.0, 5000.0), highpass_hz=400.0),),
    ),
    "se_wall_hit": SeDef(
        notes="弾が壁に当たって消える音。かなり控えめ",
        gain_db=-12.0,
        layers=(
            Layer("noise", dur=0.05, tau=0.01, highpass_hz=2000.0),
            Layer("triangle", dur=0.06, f0=900.0, f1=500.0, pitch_tau=0.01, gain=0.6, tau=0.015),
        ),
    ),
    "se_defeat": SeDef(
        notes="やられ(爆散)。スローモーション演出の間に鳴り切る長さ",
        gain_db=0.0,
        reverb_send=0.3,
        layers=(
            Layer("noise", dur=1.4, gain=1.0, attack=0.002, tau=0.4, lowpass_sweep=(5000.0, 150.0)),
            Layer("sine", dur=0.9, f0=95.0, f1=30.0, pitch_tau=0.25, gain=0.9, tau=0.3),
            Layer("pulse", dur=0.5, f0=600.0, f1=60.0, pitch_tau=0.12, duty=0.5, gain=0.35, tau=0.15, crush=4, lowpass_hz=4000.0),
        ),
    ),
    "se_ep_empty": SeDef(
        notes="EP不足の不発。ショット音と同じ下降の動きを、低く短くこもらせて『出かかってしぼむ』スカり感にする",
        gain_db=-9.0,  # ショット(-6dB)より控えめ。連打されても邪魔にならないように
        layers=(
            Layer("noise", dur=0.02, tau=0.004, highpass_hz=3000.0, gain=0.6),  # 引き金の乾いた「カチッ」
            Layer("triangle", dur=0.015, f0=1800.0, tau=0.004, gain=0.3),
            Layer("pulse", dur=0.09, start=0.012, f0=700.0, f1=140.0, pitch_tau=0.02, duty=0.25, tau=0.025,
                  crush=3, lowpass_hz=2500.0, gain=0.7),  # しぼむ射撃音
            Layer("noise", dur=0.12, start=0.015, tau=0.03, lowpass_sweep=(3000.0, 300.0), gain=0.5),  # 空気が抜ける「プシュ」
        ),
    ),
}
