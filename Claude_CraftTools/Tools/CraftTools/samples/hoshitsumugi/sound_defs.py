"""実例: 星紡ぎの振り子(振り子の軌道に合わせて叩き、星図を紡ぐ幻想的なリズムゲーム)の SE と BGM.

出典: 星紡ぎの振り子 の Tools/CraftData/sound_defs.py(2026-12-05 取り込み)。
BattleAI(チップチューン)・Gohassha(生楽器寄りのポップ)と並ぶ3つ目の手本で、クラシックの室内楽の書き方が分かる:
ピアノ(piano・ペダルの Arp)・ヴァイオリンのソロと弦の合奏(bowed・声部をつなぐ Pad)・ピチカートとハープ(pluck)・
ホールの残響(Song.hall)。ドラムを使わずに拍を出す書き方(ピアノの拍頭とピチカート)、曲と同じ楽器で作る SE も分かる。

**音色・曲をそのまま写さない。** 手本から借りるのは書き方だけ。楽器は、そのプロジェクトの「音の方針」で決める。

この音に決まるまでの経緯(楽器をツールにある音色から選んだため、2回外した):
    1回目: 作者の「綺麗な感じ」を受け、楽器を聞かずに、ツールにあった音色(FM のチェレスタ・pluck のハープ・
        supersaw のパッド・サインのベース・柔らかいキック・シェイカー)でアンビエントにした → 「ツールに従順すぎる」
    2回目: piano・bowed を本体に足してピアノとヴァイオリン主体にしたが、キック・FM のチェレスタ・左右のディレイ・
        一様なリバーブ・基本形のまま平行に動くパッドを残した → 「若干電子っぽい」
    3回目: 電子っぽさの元を取り除き、ホールの残響・ペダル・声部の連結・自然な合奏を本体に足した → 「かなり良くなった」

ゲームでは曲の BPM と区間を Data/songs.json から読んでいた(譜面と共有するため)。手本では単体で書き出せるよう、
その表の値を下の SONG_TABLE に写してある。

書き出し(動作確認):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py \
        --defs Tools/CraftTools/samples/hoshitsumugi/sound_defs.py --out <一時フォルダ>

音の方針(2026-12-05 作者の指定。1回目「ゲームに合った綺麗な感じ」→ 2回目「ツールに従順すぎる。
ピアノやヴァイオリンを主体に、幻想的に」→ 3回目「若干電子っぽい。もうちょいクラシック寄りの幻想的な感じ」で作り直した):
    作風・ノリ: 夜の天文台で星図を紡ぐ、幻想的な綺麗さ。叩く手応えは拍の明快さで出す
    曲の楽器・ジャンル: 室内楽〜小編成のオーケストラ。ピアノ(ペダルを踏んだ分散和音)とヴァイオリンのソロが主役。
        弦の合奏(声部が滑らかにつながる和音)・チェロ(弓で伸ばす / ピチカートで拍を刻む)・ハープのきらめき。
        残響はコンサートホール(Song.hall)。拍の手がかりはピアノの分散和音の拍頭とピチカートで出す
    参考にしたい作品・避けたい音: 避ける: 電子っぽさ(3回目の指摘)。具体的には キック・左右に跳ねるディレイ・
        FM のチェレスタ・基本形のまま平行に動くパッド(シンセのパッドに聞こえる)・一様な白色ノイズのリバーブ。
        チップチューンの矩形波、激しいドラム、ツールの既定の音色そのままも避ける(2回目の指摘)
    場面ごとの役割: プレイ中 → 振り子の軌道を目で追い、拍に合わせて光を紡ぐ。拍が耳で数えられること最優先。
        リズムゲームなので曲は1回だけ流す(ループしない)。曲の長さ = 譜面の長さ。
        3曲で性格を分ける: 星紡ぎ(中庸・D リディア)/ 月影のノクターン(遅い・A マイナーの夜想曲)/
        流星の舞曲(速い・E マイナーの舞曲)
    SE の素材感: 曲と同じ鈴・ベルの系統。判定が良いほど和音が重なる(企画書 7章)
    ギャップ: なし。ミスだけは企画書どおり「糸が乱れた」ノイズにする

要る音の一覧(出来事 → 名前 → 狙う音 → 鳴る頻度):
    曲1 → bgm_stage1 → 星紡ぎ。D リディア・中くらいの速さ(BPM・長さは SONG_TABLE)+ 余韻 → 1プレイに1回
    曲2 → bgm_stage2 → 月影のノクターン。A マイナー・3曲で一番遅い + 余韻 → 1プレイに1回
    曲3 → bgm_stage3 → 流星の舞曲。E マイナー・3曲で一番速い + 余韻 → 1プレイに1回
    PERFECT → se_hit_perfect → 澄んだベルの和音(D6・A6・D7)。余韻を残す → 頻繁。-6dB
    GOOD → se_hit_good → ベル1音(A5)+5度上を薄く → 頻繁。-8dB
    BAD → se_hit_bad → こもった三角波の「ポン」(D5) → 頻繁。-10dB
    MISS → se_miss → 糸がほつれる「シュルッ」。揺れる音程とこもっていくノイズ → ミスのとき。-12dB
    開始 → se_start → ハープのグリッサンドが駆け上がり、上でベルの余韻がきらめく(エコーなし)。
        D・E・A・B だけで作り、3曲のどの調(D・A マイナー・E マイナー)の頭にも馴染ませる → 1プレイに1回

書き方の手本: Tools/CraftTools/samples/ の sound_defs.py(書式の参考。音色・曲は写さない)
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
# 曲の表(ゲームでは Data/songs.json。譜面と曲の区間の切れ目を合わせるため、ゲームと同じ表から BPM と区間を読んでいた)
# ---------------------------------------------------------------------------

_SECTIONS = [("Intro", 4), ("A", 8), ("B", 8), ("Outro", 4)]
SONG_TABLE: dict[str, dict] = {
    "bgm_stage1": {"bpm": 96, "sections": _SECTIONS},
    "bgm_stage2": {"bpm": 80, "sections": _SECTIONS},
    "bgm_stage3": {"bpm": 112, "sections": _SECTIONS},
}


def play_song(name: str, sections: list[Section], buses: dict[str, Bus], reverb_decay: float, tail_sec: float) -> Song:
    """プレイ曲。BPM は表から取り、区間の並びと小節数が表と同じかを確かめる(譜面の区間の切れ目と曲を合わせるため)."""
    spec = SONG_TABLE[name]
    actual = [(section.name, section.bars) for section in sections]
    if actual != spec["sections"]:
        raise ValueError(f"[{name}] 区間 {actual} が SONG_TABLE の {spec['sections']} と違う")
    # リズムゲームなので曲は1回だけ流す(ループしない)。生楽器の曲なので残響はホール
    return Song(name=name, bpm=float(spec["bpm"]), loop=False, hall=True, tail_sec=tail_sec, reverb_decay=reverb_decay,
                buses=buses, sections=sections)


# ---------------------------------------------------------------------------
# 音色(3曲で共有して、同じゲームの曲に聞かせる)
# ---------------------------------------------------------------------------

# ピアノ。柔らかめの打鍵で、ペダル(Arp の pedal)で長く響かせる。減衰は音色側(piano_decay)に任せ、sustain=1.0。
# ペダルで音が重なって低〜中域が膨らむので、音量は控えめにする(0.16 では 120〜300Hz が全体の半分近くになり、ヴァイオリンが埋もれた)
PIANO = Instrument(wave="piano", volume=0.11, attack=0.002, decay=0.1, sustain=1.0, release=0.8, piano_decay=3.0,
                   piano_brightness=0.35)
# ピアノの右手(旋律)。分散和音より少し明るく強く弾く
PIANO_MELODY = Instrument(wave="piano", volume=0.2, attack=0.002, decay=0.1, sustain=1.0, release=0.7, piano_decay=3.0,
                          piano_brightness=0.5)
# ヴァイオリン(ソロ)。ゆっくり弓を当て、少し下からしゃくって、伸ばした音にだけビブラートを掛けて歌わせる
VIOLIN = Instrument(wave="bowed", volume=0.11, attack=0.1, decay=0.4, sustain=0.85, release=0.4, vibrato_rate=5.4,
                    vibrato_depth=0.15, vibrato_delay=0.22, slide_from=0.3, slide_time=0.05)
# 弦の合奏。人ごとにずれた5人の弓をゆっくり立ち上げ、声部をつないで(Pad の voice_lead)背景の空気にする
STRINGS = Instrument(wave="bowed", detune_cents=7.0, volume=0.06, attack=0.9, decay=0.5, sustain=0.9, release=1.4,
                     vibrato_rate=5.0, vibrato_depth=0.06, vibrato_delay=0.5)
# 低弦の合奏(ヴィオラ・チェロの音域)。胴を大きくして暗く
LOW_STRINGS = Instrument(wave="bowed", detune_cents=6.0, volume=0.07, attack=0.8, decay=0.5, sustain=0.9, release=1.2,
                         vibrato_rate=4.8, vibrato_depth=0.05, vibrato_delay=0.5, bow_body=1.3)
# チェロ。全音符で低く支える
CELLO = Instrument(wave="bowed", volume=0.18, attack=0.15, decay=0.5, sustain=0.8, release=0.7, vibrato_rate=5.0,
                   vibrato_depth=0.08, vibrato_delay=0.4, bow_body=2.2)
# ピチカート(低弦をはじく)。キックの代わりに拍の手がかりを出す
PIZZICATO = Instrument(wave="pluck", volume=0.32, attack=0.002, decay=0.2, sustain=0.6, release=0.15, pluck_damping=0.988,
                       pluck_brightness=0.3)
# ハープ。ところどころのきらめき(主役にしない)
HARP = Instrument(wave="pluck", volume=0.1, attack=0.002, decay=0.5, sustain=0.8, release=0.9, pluck_damping=0.9975,
                  pluck_brightness=0.45)


def chamber_buses(*, violin_pan: float = 0.15) -> dict[str, Bus]:
    """3曲で共通の編成。舞台の並び(左にピアノ・ヴァイオリン、右に低弦)に近い定位にする.

    ディレイは使わない(左右に跳ねるエコーは電子音の響きになるため)。広がりはホールの残響で出す。
    """
    return {
        "violin": Bus(VIOLIN, pan=violin_pan, reverb_send=0.5),
        "piano": Bus(PIANO, pan=-0.2, reverb_send=0.4),
        "piano_melody": Bus(PIANO_MELODY, pan=-0.15, reverb_send=0.4),
        "strings": Bus(STRINGS, pan=-0.05, highpass_hz=150.0, reverb_send=0.6),
        "low_strings": Bus(LOW_STRINGS, pan=0.25, highpass_hz=70.0, reverb_send=0.5),
        "cello": Bus(CELLO, pan=0.3, reverb_send=0.4),
        "pizz": Bus(PIZZICATO, pan=0.3, lowpass_hz=2500.0, reverb_send=0.35),
        "harp": Bus(HARP, pan=-0.35, reverb_send=0.55),
    }


# ---------------------------------------------------------------------------
# 曲1「星紡ぎ」: D リディア(BPM・区間の長さは SONG_TABLE)
#   Intro: ペダルのピアノと弦の合奏。D と E を行き来して、夜空に浮かぶ感じで始める
#   A    : ヴァイオリンが歌い始める。チェロが下を支え、ピチカートが小節の1・3拍目で拍を示す
#   B    : 旋律が高く上がり、低弦が厚みを足し、ハープがきらめく。最後は E で浮かせたまま Outro へ
#   Outro: Dmaj7 に降りて、ピアノの余韻で終える
# ---------------------------------------------------------------------------

_S1_INTRO = ["Dmaj7", "E", "Dmaj7", "E"]
_S1_A = ["Dmaj7", "E", "C#m7", "F#m7", "Bm7", "E", "Gmaj7", "A"]
_S1_B = ["Gmaj7", "A", "F#m7", "Bm7", "Gmaj7", "A", "Bm7", "E"]
_S1_OUTRO = ["Gmaj7", "A", "Dmaj7", "Dmaj7"]

# ヴァイオリンは長い音で歌わせる(細かい音符はピアノに任せる)
_S1_MELODY_A = (
    "F#5:8 A5:4 C#6:4 "
    "B5:12 G#5:4 "
    "E5:4 G#5:4 B5:8 "
    "A5:12 r:4 "
    "D6:8 C#6:4 B5:4 "
    "B5:6 G#5:2 E5:8 "
    "F#5:4 G5:4 B5:4 D6:4 "
    "C#6:12 r:4"
)
_S1_MELODY_B = (
    "B5:4 D6:4 F#6:8 "
    "E6:8 C#6:4 A5:4 "
    "A6:8 F#6:4 E6:4 "
    "D6:12 r:4 "
    "B5:4 D6:4 G6:8 "
    "F#6:4 E6:4 C#6:8 "
    "D6:6 C#6:2 B5:8 "
    "G#5:8 B5:8"
)
_S1_MELODY_OUTRO = "B5:16 A5:8 C#6:8 D6:16 r:16"
# ピアノの8分の分散和音。下から2オクターブ近く駆け上がって戻る。B は少し上まで届かせる
_S1_ARP = "0.2.4.5.6.5.4.2."
_S1_ARP_HIGH = "0.2.4.6.7.6.4.2."
_WHOLE = "R---------------"
_HALF_PULSE = "R.......R......."

BGM_STAGE1 = play_song(
    "bgm_stage1",
    reverb_decay=3.0,
    tail_sec=4.0,
    buses=chamber_buses(),
    sections=[
        Section("Intro", _S1_INTRO, parts={
            "piano": Arp(_S1_ARP, 3, pedal=True), "strings": Pad(4, voice_lead=True), "harp": Arp("4...............", 5),
        }),
        Section("A", _S1_A, parts={
            "violin": Melody(_S1_MELODY_A), "piano": Arp(_S1_ARP, 3, pedal=True), "strings": Pad(4, voice_lead=True),
            "cello": Bass(_WHOLE), "pizz": Bass(_HALF_PULSE),
        }),
        Section("B", _S1_B, parts={
            "violin": Melody(_S1_MELODY_B), "piano": Arp(_S1_ARP_HIGH, 3, pedal=True), "strings": Pad(4, voice_lead=True),
            "low_strings": Pad(3, voice_lead=True), "pizz": Bass(_HALF_PULSE), "harp": Arp("....4.......5...", 5),
        }),
        Section("Outro", _S1_OUTRO, parts={
            "violin": Melody(_S1_MELODY_OUTRO), "piano": Arp(_S1_ARP, 3, pedal=True), "strings": Pad(4, voice_lead=True),
            "cello": Bass(_WHOLE),
        }),
    ],
)

# ---------------------------------------------------------------------------
# 曲2「月影のノクターン」: A マイナー(BPM・区間の長さは SONG_TABLE)
#   Intro: ピアノの左手だけ。広い分散和音で、月の夜の静けさ
#   A    : ピアノの右手が旋律を弾く(夜想曲)。弦の合奏がごく薄く支え、ピチカートが1・3拍目で拍を示す
#   B    : ヴァイオリンが受け継いで高く歌い、チェロと低弦が厚みを足す。E7 の短9度(F)で翳らせて戻る
#   Outro: ヴァイオリンが長い音で降り、A マイナー(9度を足した和音)で消える
# ---------------------------------------------------------------------------

_S2_INTRO = ["Am", "F", "Dm", "E7"]
_S2_A = ["Am", "Em", "F", "C", "Dm", "Am", "E7", "E7"]
_S2_B = ["F", "G", "Em", "Am", "Dm", "G", "Cmaj7", "E7"]
_S2_OUTRO = ["F", "E7", "Amadd9", "Amadd9"]

_S2_MELODY_A = (
    "E5:6 A5:2 C6:8 "
    "B5:8 G5:4 E5:4 "
    "A5:6 C6:2 F6:8 "
    "E6:8 D6:4 C6:4 "
    "D6:6 F6:2 A5:8 "
    "C6:6 B5:2 A5:8 "
    "G#5:8 B5:4 D6:4 "
    "B5:12 r:4"
)
_S2_MELODY_B = (
    "C6:8 A5:4 C6:4 "
    "D6:8 B5:4 D6:4 "
    "E6:8 B5:8 "
    "C6:12 r:4 "
    "F6:8 E6:4 D6:4 "
    "D6:6 C6:2 B5:8 "
    "E6:8 G6:8 "
    "F6:4 E6:4 D6:4 B5:4"
)
_S2_MELODY_OUTRO = "A5:16 G#5:16 A5:16 r:16"
# 夜想曲の左手: 根音から10度・12度まで広げて戻る分散和音
_S2_ARP = "0.2.3.4.5.4.3.2."

BGM_STAGE2 = play_song(
    "bgm_stage2",
    reverb_decay=3.4,
    tail_sec=4.5,
    buses=chamber_buses(violin_pan=0.2),
    sections=[
        Section("Intro", _S2_INTRO, parts={"piano": Arp(_S2_ARP, 3, pedal=True)}),
        Section("A", _S2_A, parts={
            "piano_melody": Melody(_S2_MELODY_A), "piano": Arp(_S2_ARP, 3, pedal=True), "strings": Pad(4, voice_lead=True),
            "pizz": Bass(_HALF_PULSE),
        }),
        Section("B", _S2_B, parts={
            "violin": Melody(_S2_MELODY_B), "piano": Arp(_S2_ARP, 3, pedal=True), "strings": Pad(4, voice_lead=True),
            "low_strings": Pad(3, voice_lead=True), "cello": Bass(_WHOLE), "pizz": Bass(_HALF_PULSE),
            "harp": Arp("........4.......", 5),
        }),
        Section("Outro", _S2_OUTRO, parts={
            "violin": Melody(_S2_MELODY_OUTRO), "piano": Arp(_S2_ARP, 3, pedal=True), "strings": Pad(4, voice_lead=True),
            "cello": Bass(_WHOLE),
        }),
    ],
)

# ---------------------------------------------------------------------------
# 曲3「流星の舞曲」: E マイナー(BPM・区間の長さは SONG_TABLE)
#   Intro: ピチカートが8分で根音と5度を刻み、ピアノが歯切れよく分散和音を弾く(踊りの足取り)
#   A    : ヴァイオリンが16分の駆け上がりを交えて踊る
#   B    : G メジャーへ明るく開き、弦の合奏とハープが加わって高く舞う。B7 で張りつめて戻る
#   Outro: E マイナーに降りて終える
# ---------------------------------------------------------------------------

_S3_INTRO = ["Em", "C", "D", "B7"]
_S3_A = ["Em", "Am", "D", "G", "C", "Am", "B7", "B7"]
_S3_B = ["C", "D", "Bm", "Em", "Am", "D", "G", "B7"]
_S3_OUTRO = ["Em", "C", "B7", "Em"]

_S3_MELODY_A = (
    "E5:2 F#5:2 G5:2 B5:2 E6:4 B5:4 "
    "C6:4 B5:2 A5:2 E5:4 A5:4 "
    "F#5:2 G5:2 A5:2 D6:2 F#6:4 E6:2 D6:2 "
    "D6:6 B5:2 G5:8 "
    "E6:4 D6:2 C6:2 G5:4 C6:4 "
    "A5:2 B5:2 C6:2 E6:2 A6:4 E6:4 "
    "D#6:4 F#6:4 B6:4 A6:2 F#6:2 "
    "D#6:12 r:4"
)
_S3_MELODY_B = (
    "G6:8 E6:4 C6:4 "
    "F#6:8 D6:4 A5:4 "
    "B5:4 D6:4 F#6:8 "
    "G6:4 F#6:2 E6:2 B5:8 "
    "C6:4 E6:4 A6:8 "
    "A6:6 F#6:2 D6:8 "
    "B6:8 G6:4 D6:4 "
    "F#6:4 D#6:4 B5:8"
)
_S3_MELODY_OUTRO = "E6:8 B5:8 C6:8 G5:8 D#6:8 F#6:8 E6:12 r:4"
_S3_ARP = "0.2.4.2.3.2.4.2."
# 根音と5度を交互に、8分で刻む(舞曲の足取り)
_S3_PIZZ = "R.F.R.F.R.F.R.F."
# 舞曲のピアノはペダルを踏まず、歯切れよく
DANCE_PIANO = Instrument(wave="piano", volume=0.15, attack=0.002, decay=0.1, sustain=1.0, release=0.35, piano_decay=2.5,
                         piano_brightness=0.45)
_S3_BUSES = {**chamber_buses(violin_pan=0.1), "piano": Bus(DANCE_PIANO, pan=-0.2, reverb_send=0.3)}

BGM_STAGE3 = play_song(
    "bgm_stage3",
    reverb_decay=2.6,
    tail_sec=3.5,
    buses=_S3_BUSES,
    sections=[
        Section("Intro", _S3_INTRO, parts={"piano": Arp(_S3_ARP, 3), "pizz": Bass(_S3_PIZZ)}),
        Section("A", _S3_A, parts={
            "violin": Melody(_S3_MELODY_A), "piano": Arp(_S3_ARP, 3), "pizz": Bass(_S3_PIZZ), "low_strings": Pad(3, voice_lead=True),
        }),
        Section("B", _S3_B, parts={
            "violin": Melody(_S3_MELODY_B), "piano": Arp(_S3_ARP, 3), "pizz": Bass(_S3_PIZZ), "strings": Pad(4, voice_lead=True),
            "low_strings": Pad(3, voice_lead=True), "harp": Arp("0246............", 4),
        }),
        Section("Outro", _S3_OUTRO, parts={
            "violin": Melody(_S3_MELODY_OUTRO), "piano": Arp(_S3_ARP, 3), "pizz": Bass(_S3_PIZZ), "strings": Pad(4, voice_lead=True),
        }),
    ],
)

INTRO_LOOPS: list[tuple[Song, Song]] = []
SONGS: list[Song] = [BGM_STAGE1, BGM_STAGE2, BGM_STAGE3]


# ---------------------------------------------------------------------------
# SE
# ---------------------------------------------------------------------------

# D の音名(Hz)。SE を曲のキーにそろえ、判定音が曲に溶けるようにする
D5, A5, D6, FS6, A6, D7 = 587.33, 880.0, 1174.66, 1479.98, 1760.0, 2349.32
# ベルらしさを出す非整数倍の響き(se_recipes の「金属っぽく」)
BELL_PARTIAL = 2.76


# 開始の音のハープ: D・E・A・B の5音音階で、低い音から高い音へ。少しずつ間を詰め、強くしていく
A4, E7 = 440.0, 2637.02
_GLISS_NOTES = (587.33, 659.26, 880.0, 987.77, 1174.66, 1318.51, 1760.0)  # D5 E5 A5 B5 D6 E6 A6
_GLISS_FIRST_GAP = 0.06
_GLISS_ACCEL = 0.85  # 1音ごとに間隔を何倍にするか(指が加速して弦を払う)
_GLISS_STARTS = tuple(sum(_GLISS_FIRST_GAP * _GLISS_ACCEL**i for i in range(k)) for k in range(len(_GLISS_NOTES)))
_GLISS_TOP_SEC = _GLISS_STARTS[-1]


def _harp_glissando() -> tuple[Layer, ...]:
    """ハープを下から上へ払う。高い弦ほど早く減衰するので、damping を上げて余韻をそろえる."""
    count = len(_GLISS_NOTES)
    return tuple(
        Layer("pluck", dur=1.4, f0=freq, start=start, tau=0.6, gain=0.55 + 0.45 * i / (count - 1),
              pluck_damping=0.998 + 0.0015 * i / (count - 1), pluck_brightness=0.35)
        for i, (freq, start) in enumerate(zip(_GLISS_NOTES, _GLISS_STARTS))
    )


def _bell(freq: float, gain: float, tau: float, start: float = 0.0) -> tuple[Layer, Layer]:
    """ベル1音。基音と非整数倍の響きを重ねる."""
    return (
        Layer("sine", dur=tau * 4, f0=freq, gain=gain, tau=tau, start=start),
        Layer("sine", dur=tau * 2, f0=freq * BELL_PARTIAL, gain=gain * 0.25, tau=tau * 0.4, start=start),
    )


SE: dict[str, SeDef] = {
    "se_hit_perfect": SeDef(
        layers=(*_bell(D6, 1.0, 0.5), *_bell(A6, 0.7, 0.45), *_bell(D7, 0.45, 0.4)),
        gain_db=-6.0,
        reverb_send=0.3,
        notes="PERFECT。澄んだベルの和音。判定が良いほど音が重なる(企画書 7章)",
    ),
    "se_hit_good": SeDef(
        layers=(*_bell(A5, 1.0, 0.4), *_bell(A5 * 1.5, 0.35, 0.3)),
        gain_db=-8.0,
        reverb_send=0.25,
        notes="GOOD。ベル1音に5度上を薄く",
    ),
    "se_hit_bad": SeDef(
        layers=(Layer("triangle", dur=0.5, f0=D5, tau=0.14, lowpass_hz=2500.0),),
        gain_db=-10.0,
        reverb_send=0.2,
        notes="BAD。こもった「ポン」。ベルにしないことで上の判定と聞き分けられる",
    ),
    "se_miss": SeDef(
        layers=(
            Layer("noise", dur=0.4, attack=0.01, tau=0.12, lowpass_sweep=(4000.0, 400.0)),
            Layer("sine", dur=0.35, f0=700.0, f1=520.0, pitch_exp=True, tau=0.1, gain=0.4, vibrato_rate=18.0,
                  vibrato_depth=0.8),
        ),
        gain_db=-12.0,
        notes="MISS。糸がほつれる「シュルッ」。音を欠かすより、ノイズで乱れを出す(企画書 7章)",
    ),
    "se_start": SeDef(
        layers=(
            Layer("pluck", dur=1.6, f0=A4, tau=0.7, gain=0.5, pluck_damping=0.9985, pluck_brightness=0.3),
            *_harp_glissando(),
            # 頂上の A に、判定の音と同じベルの響きを薄く重ねる(開始の音と判定の音を同じ系統に聞かせる)
            *_bell(A6, 0.35, 0.55, start=_GLISS_TOP_SEC),
            Layer("sine", dur=1.8, f0=E7, attack=0.04, tau=0.5, gain=0.08, start=_GLISS_TOP_SEC),
        ),
        # はじく音は最大音量の割に小さく聞こえるので、前のベルの開始音(-4dB)と同じくらいに聞こえるよう上げる
        gain_db=-3.0,
        reverb_send=0.45,
        notes="タイトルでタップして開始。ハープのグリッサンドが駆け上がり、ベルの余韻で曲の頭へつなぐ",
    ),
}
