"""音声合成の基本部品(発振器・エンベロープ・フィルタ・エフェクト・ドラム).

曲やSEの「中身」は持たず、波形を作る処理だけを置く。
中身(譜面・音色の値)はプロジェクトの sound_defs.py のデータで決める。
例外は楽器の物理の組み込みプリセット(MALLET_PRESETS・WIND_PRESETS)と残響の部屋(REVERB_SPACES)。名前で選べる出発点として置き、
定義ファイルは MalletPreset・WindPreset を自分で作って渡してもよい(本体を直さずに音色を足せるように)。
"""

from __future__ import annotations

import zlib
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy import signal

SAMPLE_RATE: int = 44100

A4_MIDI = 69
A4_FREQ = 440.0
SEMITONES_PER_OCTAVE = 12
NOTE_OFFSETS: dict[str, int] = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

PEAK_DB = -1.0  # 書き出し時の最大音量(dBFS)。0dBぴったりだと変換時に割れることがあるため少し下げる
SOFT_CLIP_DRIVE = 1.2  # マスターの軽い飽和量(大きいほど音圧が上がり、歪みも増える)
MASTER_HIGHPASS_HZ = 30.0  # 再生できない超低域を削ってヘッドルームを稼ぐ


def note_to_midi(name: str) -> int:
    """'C#5' や 'Bb3' のような音名をMIDIノート番号に変換する."""
    letter = name[0].upper()
    rest = name[1:]
    accidental = 0
    while rest and rest[0] in "#b":
        accidental += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    octave = int(rest)
    return (octave + 1) * SEMITONES_PER_OCTAVE + NOTE_OFFSETS[letter] + accidental


def midi_to_freq(midi: float) -> float:
    """MIDIノート番号を周波数(Hz)に変換する."""
    return A4_FREQ * 2.0 ** ((midi - A4_MIDI) / SEMITONES_PER_OCTAVE)


def db_to_gain(db: float) -> float:
    """dB値を振幅倍率に変換する."""
    return 10.0 ** (db / 20.0)


def derive_rng(seed: int, *keys: str) -> np.random.Generator:
    """シードと用途の名前(曲名・パート名など)から、その用途専用の乱数を作る.

    1本の乱数列を順に取り出すと、パートやドラムを1つ足しただけで後ろのすべての音の揺らぎがずれる。
    用途ごとに別の列にしておけば、変えた部分以外の音は作り直しても変わらない。
    """
    return np.random.default_rng([seed, *(zlib.crc32(key.encode("utf-8")) for key in keys)])


# ---------------------------------------------------------------------------
# 発振器
# ---------------------------------------------------------------------------


def _phase(freq: np.ndarray | float, n: int, phase0: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """周波数(定数または時系列)から位相(0〜1)と1サンプルあたりの位相増分を求める."""
    freq_arr = np.broadcast_to(np.asarray(freq, dtype=np.float64), (n,))
    dt = freq_arr / SAMPLE_RATE
    phase = (phase0 + np.cumsum(dt) - dt[0]) % 1.0
    return phase, dt


def _poly_blep(t: np.ndarray, dt: np.ndarray) -> np.ndarray:
    """PolyBLEP補正量。波形の段差を滑らかにして、高音で出る耳障りな折り返しノイズを抑える."""
    out = np.zeros_like(t)
    lo = t < dt
    x = t[lo] / dt[lo]
    out[lo] = x + x - x * x - 1.0
    hi = t > 1.0 - dt
    x = (t[hi] - 1.0) / dt[hi]
    out[hi] = x * x + x + x + 1.0
    return out


def osc_pulse(freq: np.ndarray | float, n: int, duty: float = 0.5, phase0: float = 0.0) -> np.ndarray:
    """矩形波(パルス波)。dutyが小さいほど細く鼻にかかった音になる(0.125/0.25/0.5がファミコン系の定番)."""
    t, dt = _phase(freq, n, phase0)
    naive = np.where(t < duty, 1.0, -1.0)
    dc_offset = 2.0 * duty - 1.0  # dutyが0.5以外だと波形の平均が0からずれ、短いSEで「ボッ」というノイズになるため打ち消す
    return naive + _poly_blep(t, dt) - _poly_blep((t - duty) % 1.0, dt) - dc_offset


def osc_saw(freq: np.ndarray | float, n: int, phase0: float = 0.0) -> np.ndarray:
    """ノコギリ波。倍音が多く、パッド(白玉の伴奏)の素材に向く."""
    t, dt = _phase(freq, n, phase0)
    return 2.0 * t - 1.0 - _poly_blep(t, dt)


def osc_triangle(freq: np.ndarray | float, n: int, phase0: float = 0.0) -> np.ndarray:
    """三角波。倍音が少なく柔らかい(倍音が少ないので折り返し補正は省略)."""
    t, _ = _phase(freq, n, phase0)
    return 4.0 * np.abs(t - 0.5) - 1.0


def osc_sine(freq: np.ndarray | float, n: int, phase0: float = 0.0) -> np.ndarray:
    """正弦波."""
    t, _ = _phase(freq, n, phase0)
    return np.sin(2.0 * np.pi * t)


def osc_fm(
    freq: np.ndarray | float, n: int, ratio: float, index: float, index_decay: float
) -> np.ndarray:
    """2オペレータFM。ベルやエレピのような金属的な響きを作る(index_decay秒で明るさが落ちる)."""
    t_sec = np.arange(n) / SAMPLE_RATE
    mod_phase, _ = _phase(np.asarray(freq) * ratio, n)
    mod_env = index * np.exp(-t_sec / max(index_decay, 1e-4))
    car_phase, _ = _phase(freq, n)
    return np.sin(2.0 * np.pi * car_phase + mod_env * np.sin(2.0 * np.pi * mod_phase))


def osc_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    """ホワイトノイズ."""
    return rng.uniform(-1.0, 1.0, n)


def osc_additive(freq: np.ndarray | float, n: int, harmonics: tuple[float, ...], phase0: float = 0.0) -> np.ndarray:
    """倍音を足し合わせる発振器。harmonics[k] が (k+1) 倍音の音量.

    オルガン(1・2・3・4・6・8倍)、クラリネット(奇数倍だけ)、こもった笛(1倍と少しの2倍)など、
    矩形波・ノコギリ波の決まった倍音の並びから離れた音色を作るため。ナイキスト周波数を超える倍音は鳴らさない(折り返しを防ぐ)。
    """
    t, _ = _phase(freq, n, phase0)
    freq_arr = np.broadcast_to(np.asarray(freq, dtype=np.float64), (n,))
    nyquist = SAMPLE_RATE / 2.0
    out = np.zeros(n)
    for k, weight in enumerate(harmonics, start=1):
        if weight:
            out += weight * np.sin(2.0 * np.pi * ((k * t) % 1.0)) * (k * freq_arr < nyquist)
    total = sum(abs(w) for w in harmonics)
    return out / total if total else out


PLUCK_OVERSAMPLE = 4  # 弦の長さ(遅延のサンプル数)を細かく取り、高い音でも音程がずれないようにする


def osc_pluck(freq: np.ndarray | float, n: int, rng: np.random.Generator, damping: float, brightness: float) -> np.ndarray:
    """弦をはじいた音(Karplus-Strong)。ピチカート・ギター・ウッドベース・木琴寄りの音を作る.

    ノイズを1周期ぶんの「弦」に入れ、隣り合う値を平均しながら回し続ける。平均で高域から先に消えるので、
    はじいた直後は明るく、だんだん丸くなる(合成の波形では出しにくい生楽器らしさ)。
    音程は発音の瞬間の周波数で固定する(ビブラート・しゃくりは効かない)。
    damping: 1周ごとの減り方(0.99 で短く、0.999 で長く鳴る)。brightness: 0〜1、はじく強さ(高域の多さ)。
    """
    fs = SAMPLE_RATE * PLUCK_OVERSAMPLE
    f = float(np.asarray(freq, dtype=np.float64).flat[0])
    # 隣り合う2つを重み (1-w, w) で平均すると、遅延が N + w サンプルになる。これで端数の周期も正確に出す
    period = fs / f
    delay = int(period)
    w = period - delay
    total = n * PLUCK_OVERSAMPLE
    excite = rng.uniform(-1.0, 1.0, delay)
    cutoff = 300.0 * (fs * 0.4 / 300.0) ** float(np.clip(brightness, 0.0, 1.0))
    excite = signal.sosfilt(signal.butter(1, min(cutoff, fs * 0.45), "lowpass", fs=fs, output="sos"), excite)
    y = np.zeros(total + delay + 1)
    off = delay + 1  # y[off + i] が i サンプル目。前に置いた delay+1 個の 0 が「弦の最初の状態」の読み出し先
    head = min(delay, total)
    y[off : off + head] = excite[:head]
    # 遅れが delay 以上なので、delay 個ずつまとめて計算できる(1サンプルずつの Python ループを避ける)
    for start in range(delay, total, delay):
        end = min(start + delay, total)
        a, b = off + start, off + end
        y[a:b] = damping * ((1.0 - w) * y[a - delay : b - delay] + w * y[a - delay - 1 : b - delay - 1])
    out = signal.resample_poly(y[off : off + total], 1, PLUCK_OVERSAMPLE)[:n]
    peak = np.max(np.abs(out))
    return out / peak if peak > 0.0 else out


PIANO_PARTIALS = 18
PIANO_INHARMONICITY = 0.00035  # 弦の硬さで上の倍音ほど少し高くずれる(ピアノの「キラッ」とした響きの元)
PIANO_REFERENCE_HZ = 261.63  # 中央のド。decay はこの高さの基音の減衰時間として指定する
# 1音に張られた複数の弦の (音程のずれ cents, 音量)。わずかなずれのうなりで、音が揺れて生きる
PIANO_UNISON: tuple[tuple[float, float], ...] = ((0.0, 0.75), (1.2, 0.25))
PIANO_HAMMER_SEC = 0.012


def osc_piano(freq: np.ndarray | float, n: int, rng: np.random.Generator, decay: float, brightness: float) -> np.ndarray:
    """ピアノ(打弦)。倍音ごとに減衰の速さを変え、少し高めにずらした倍音を足し合わせる.

    叩いた直後は明るく、上の倍音から先に消えて丸くなる。低い音ほど長く鳴る。
    2本の弦をわずかにずらしてうならせ、フェルトのハンマーが当たる短い「コツ」を頭に足す。
    音程は発音の瞬間の周波数で固定する(ピアノにビブラートは無い)。
    decay: 中央のドの基音が 1/e になるまでの秒。brightness: 0〜1、上の倍音の多さ(強く弾いた明るさ)。
    """
    f = float(np.asarray(freq, dtype=np.float64).flat[0])
    t = np.arange(n) / SAMPLE_RATE
    tau0 = decay * (PIANO_REFERENCE_HZ / f) ** 0.5
    rolloff = 2.2 - 1.2 * float(np.clip(brightness, 0.0, 1.0))  # 倍音の音量が k^-rolloff で下がる
    out = np.zeros(n)
    for k in range(1, PIANO_PARTIALS + 1):
        fk = k * f * np.sqrt(1.0 + PIANO_INHARMONICITY * k * k)
        if fk >= SAMPLE_RATE / 2.0:
            break
        env = np.exp(-t / (tau0 / (1.0 + 0.35 * (k - 1))))
        amp = k ** -rolloff
        # 弦は同じハンマーで同時に叩かれるので、位相をそろえて始める。音量もそろえると、
        # うなりで音が消えては戻る(減衰より目立つ)ので、2本目は弱くして揺れを浅くする
        phase = rng.uniform()
        for cents, weight in PIANO_UNISON:
            out += weight * amp * env * np.sin(2.0 * np.pi * (fk * 2 ** (cents / 1200) * t + phase))
    hammer_n = min(int(PIANO_HAMMER_SEC * SAMPLE_RATE), n)
    hammer = rng.uniform(-1.0, 1.0, hammer_n) * np.exp(-np.arange(hammer_n) / (hammer_n / 4.0))
    out[:hammer_n] += 0.15 * lowpass(hammer, min(f * 6.0, 8000.0))
    peak = np.max(np.abs(out))
    return out / peak if peak > 0.0 else out


# ヴァイオリンの胴の共鳴(Hz, Q, 音量)。空気の共鳴(280Hz)・板の共鳴・駒の「ブリッジ・ヒル」(2〜3kHz の明るさ)。
# 本物の胴は細い共鳴の山がたくさん並ぶ。山を少なく広くすると「フィルタを掛けたノコギリ波」(シンセの弦)に聞こえる。
# 細い山が多いと、ビブラートで倍音が山を出入りして音色がきらめく(生の弦らしさの元)
VIOLIN_BODY: tuple[tuple[float, float, float], ...] = (
    (275.0, 9.0, 0.8), (440.0, 11.0, 1.0), (560.0, 13.0, 0.55), (720.0, 12.0, 0.7), (880.0, 15.0, 0.45),
    (1080.0, 14.0, 0.55), (1350.0, 16.0, 0.45), (1700.0, 14.0, 0.5), (2100.0, 12.0, 0.75), (2500.0, 10.0, 0.9),
    (2950.0, 12.0, 0.7), (3500.0, 13.0, 0.45), (4200.0, 12.0, 0.3), (5100.0, 10.0, 0.18),
)
BOW_DRY = 0.25  # 胴を通さない弦そのものの音の割合(多いとノコギリ波が透けて電子音っぽくなる)
BOW_NOISE = 0.04  # 弓が弦をこする音
BOW_JITTER = 0.0015  # 弓の圧の揺らぎによる、ごく小さな音程の揺れ(比率)
BOW_JITTER_HZ = 6.0
BOW_LOWPASS_HZ = 7500.0
# 合奏(ストリングス)。人数・音程のずれ(detune_cents の範囲で1人ずつ乱数)・弾き始めのずれ・音量の揺れ。
# 同じ音程差で左右対称に重ねると supersaw(シンセのパッド)になるので、人ごとにばらばらにする
ENSEMBLE_PLAYERS = 5
ENSEMBLE_ONSET_SEC = 0.05
ENSEMBLE_DRIFT = 0.003  # 1人ずつの音程のゆっくりした揺れ(比率)
ENSEMBLE_DRIFT_HZ = 3.0
ENSEMBLE_SWELL = 0.2  # 1人ずつの弓の強さの揺れ(音量の比)
ENSEMBLE_SWELL_HZ = 1.5


def _slow_noise(rng: np.random.Generator, n: int, hz: float, depth: float) -> np.ndarray:
    """hz より遅く揺れる、標準偏差 depth のノイズ(白色ノイズのままだとガサガサした音になる)."""
    wobble = lowpass(rng.standard_normal(n), hz, order=1)
    return wobble * depth / max(float(np.std(wobble)), 1e-9)


def osc_bowed(freq: np.ndarray, n: int, rng: np.random.Generator, ensemble_cents: float, body_scale: float = 1.0) -> np.ndarray:
    """弓で弾く弦(ヴァイオリン・ヴィオラ・チェロ)。弓の動きの波形(ノコギリ波に近い)を胴の共鳴に通す.

    freq は時系列のまま使うので、音色のビブラート・しゃくりがそのまま効く。
    ensemble_cents が 0 より大きいと、ENSEMBLE_PLAYERS 人で弾く合奏(ストリングス)になる。人ごとに音程のずれ・
    弾き始め・音程と弓の強さの揺れが違う。
    body_scale: 胴の大きさ。共鳴の周波数を 1/body_scale 倍にする(ヴィオラは 1.3、チェロは 2.2 前後)。
    """
    if ensemble_cents > 0.0:
        players = [(rng.uniform(-ensemble_cents, ensemble_cents), rng.uniform(0.0, ENSEMBLE_ONSET_SEC)) for _ in range(ENSEMBLE_PLAYERS)]
    else:
        players = [(0.0, 0.0)]
    out = np.zeros(n)
    for cents, onset in players:
        drift = BOW_JITTER if ensemble_cents <= 0.0 else ENSEMBLE_DRIFT
        drift_hz = BOW_JITTER_HZ if ensemble_cents <= 0.0 else ENSEMBLE_DRIFT_HZ
        voice = osc_saw(freq * 2 ** (cents / 1200) * (1.0 + _slow_noise(rng, n, drift_hz, drift)), n, rng.uniform())
        if ensemble_cents > 0.0:
            voice *= 1.0 + _slow_noise(rng, n, ENSEMBLE_SWELL_HZ, ENSEMBLE_SWELL)
            delay = min(int(onset * SAMPLE_RATE), n)
            voice[:delay] = 0.0
            voice[delay:] *= np.minimum(np.arange(n - delay) / max(delay, 1), 1.0)  # 遅れて入る人は少しずつ弓を当てる
        out += voice
    out /= len(players)
    out += BOW_NOISE * bandpass(rng.uniform(-1.0, 1.0, n), 2000.0, 8000.0)
    body = resonate(out, tuple((hz / body_scale, q, gain) for hz, q, gain in VIOLIN_BODY))
    out = lowpass(BOW_DRY * out + body, BOW_LOWPASS_HZ / max(body_scale, 1.0) ** 0.5)
    peak = np.max(np.abs(out))
    return out / peak if peak > 0.0 else out


# ---------------------------------------------------------------------------
# 叩く・はじく板(オルゴール・チェレスタ・グロッケン・マリンバ・木琴・鐘)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MalletPreset:
    """板の鳴り方。modes は (基音に対する周波数の比, 音量, 減衰の速さ(基音との比。大きいほど早く消える)).

    金属の板・櫛の歯は、上の響きが整数倍に並ばない(この非整数倍が「キラン」「コーン」の元。FM のベルでは出ない)。
    strike は叩いた・はじいた瞬間の雑音の量、strike_sec はその長さ、strike_cut は雑音の明るさ(基音の何倍まで残すか)。
    """

    modes: tuple[tuple[float, float, float], ...]
    strike: float
    strike_sec: float
    strike_cut: float


MALLET_PRESETS: dict[str, MalletPreset] = {
    # 櫛の歯をピンがはじく。基音がほぼ純音で、片持ちの歯の上の響き(6.27 倍・17.55 倍)がすぐ消える。
    # はじく瞬間の「チッ」が硬いのがオルゴールらしさ
    "musicbox": MalletPreset(((1.0, 1.0, 1.0), (6.27, 0.22, 5.0), (17.55, 0.06, 11.0)), 0.35, 0.004, 14.0),
    # 共鳴箱付きの鋼の板をフェルトで叩く。上の響きは弱く、叩く音も柔らかい
    "celesta": MalletPreset(((1.0, 1.0, 1.0), (2.756, 0.10, 3.0), (5.404, 0.05, 6.0)), 0.12, 0.010, 5.0),
    # 鋼の板を硬い撥で叩く。両端が自由な板の響き(2.756・5.404・8.933 倍)が強く残る
    "glockenspiel": MalletPreset(((1.0, 1.0, 1.0), (2.756, 0.35, 2.0), (5.404, 0.20, 3.5), (8.933, 0.08, 5.0)), 0.25, 0.003, 12.0),
    # 木の板。基音の 4 倍・10 倍に削って調律してあり、短く「ポコ」と鳴る
    "marimba": MalletPreset(((1.0, 1.0, 1.0), (3.93, 0.30, 4.0), (9.2, 0.08, 8.0)), 0.20, 0.006, 6.0),
    "xylophone": MalletPreset(((1.0, 1.0, 1.0), (3.0, 0.45, 3.0), (6.1, 0.12, 6.0)), 0.30, 0.003, 10.0),
    # 教会の鐘。基音の下のうなり(0.5 倍)と短3度(1.19 倍)の響きが、もの悲しい・不気味な鐘の色になる
    "bell": MalletPreset(
        ((0.5, 0.55, 0.6), (1.0, 1.0, 1.0), (1.19, 0.6, 1.2), (1.5, 0.35, 1.5), (2.0, 0.5, 1.7), (2.51, 0.25, 2.2), (3.0, 0.18, 2.8)),
        0.15, 0.006, 8.0,
    ),
    # ティンパニ。皮の響きは本来ばらばらに並ぶが、下の釜の空気が効いて 1・1.5・2・2.44 倍にそろい、音程のある太鼓になる
    "timpani": MalletPreset(((1.0, 1.0, 1.0), (1.5, 0.55, 1.4), (1.99, 0.4, 1.8), (2.44, 0.22, 2.4), (2.9, 0.12, 3.0)), 0.45, 0.012, 7.0),
}
MALLET_REFERENCE_HZ = 523.25  # 上のド。decay はこの高さの基音の減衰時間として指定する(高い歯ほど短く鳴る)


def mallet_preset(preset: str | MalletPreset) -> MalletPreset:
    """組み込みの名前(MALLET_PRESETS)か、定義ファイルで作った MalletPreset を受け取り、MalletPreset を返す."""
    if isinstance(preset, MalletPreset):
        return preset
    if preset not in MALLET_PRESETS:
        raise ValueError(f"未知の板の種類 '{preset}'(使えるのは {', '.join(MALLET_PRESETS)}、または MalletPreset)")
    return MALLET_PRESETS[preset]


def osc_mallet(
    freq: np.ndarray | float, n: int, rng: np.random.Generator, preset: str | MalletPreset, decay: float, brightness: float
) -> np.ndarray:
    """叩く・はじく板の音。プリセットの響きを、それぞれの速さで減衰させて足し合わせる.

    音程は発音の瞬間の周波数で固定する(板の音は揺らせない)。
    decay: 上のドの基音が 1/e になるまでの秒。brightness: 0〜1、上の響きと叩く音の強さ。
    """
    p = mallet_preset(preset)
    f = float(np.asarray(freq, dtype=np.float64).flat[0])
    t = np.arange(n) / SAMPLE_RATE
    tau0 = decay * (MALLET_REFERENCE_HZ / f) ** 0.5
    bright = float(np.clip(brightness, 0.0, 1.0))
    out = np.zeros(n)
    for ratio, amp, speed in p.modes:
        fk = f * ratio
        if fk >= SAMPLE_RATE * 0.45:
            continue
        weight = amp if ratio <= 1.0 else amp * (0.3 + 1.4 * bright)
        out += weight * np.exp(-t / (tau0 / speed)) * np.sin(2.0 * np.pi * fk * t + rng.uniform(0.0, 2.0 * np.pi))
    strike_n = min(max(int(p.strike_sec * 4 * SAMPLE_RATE), 1), n)
    strike = rng.uniform(-1.0, 1.0, strike_n) * np.exp(-np.arange(strike_n) / max(p.strike_sec * SAMPLE_RATE, 1.0))
    out[:strike_n] += p.strike * (0.5 + bright) * lowpass(strike, min(f * p.strike_cut, 12000.0))
    peak = np.max(np.abs(out))
    return out / peak if peak > 0.0 else out


# ---------------------------------------------------------------------------
# 吹く楽器(ファゴット・クラリネット・オーボエ・オカリナ・フルート)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WindPreset:
    """吹く楽器の作り。リードや唇が作る音(source)を管の共鳴(formants)に通し、息の音を足す.

    source: "pulse"(duty で細さ。0.5 で奇数倍だけのクラリネット)/ "saw" / "additive"(harmonics の倍音)。
    formants: (Hz, Q, 音量) の共鳴。dry: 共鳴を通さない音の割合。
    breath: 吹いている間ずっと混ざる息の音の量、breath_band: その帯域(Hz)。chiff: 吹き始めの「フッ」の量。
    """

    source: str
    duty: float = 0.5
    harmonics: tuple[float, ...] = (1.0,)
    formants: tuple[tuple[float, float, float], ...] = ()
    dry: float = 1.0
    breath: float = 0.03
    breath_band: tuple[float, float] = (1500.0, 7000.0)
    chiff: float = 0.0
    lowpass_hz: float = 6000.0

    def __post_init__(self) -> None:
        # 打ち間違いを、黙って別の音色(additive)として鳴らさない
        if self.source not in WIND_SOURCES:
            raise ValueError(f"WindPreset の source '{self.source}' は使えない(使えるのは {', '.join(WIND_SOURCES)})")


WIND_SOURCES = ("pulse", "saw", "additive")


WIND_PRESETS: dict[str, WindPreset] = {
    # 二枚のリードの鼻にかかった低音。450Hz と 1150Hz 付近の共鳴が、とぼけた・少し不気味な色を作る
    "bassoon": WindPreset("pulse", duty=0.22, formants=((460.0, 4.0, 1.0), (1150.0, 6.0, 0.55), (2600.0, 8.0, 0.2)), dry=0.15, breath=0.025, lowpass_hz=4500.0),
    # 円筒の管は奇数倍の倍音だけが鳴る(低い音域のくぐもった「ホー」)
    "clarinet": WindPreset("pulse", duty=0.5, formants=((1550.0, 3.0, 0.35), (3700.0, 5.0, 0.15)), dry=0.7, breath=0.035, lowpass_hz=4000.0),
    "oboe": WindPreset("pulse", duty=0.14, formants=((1100.0, 6.0, 1.0), (2750.0, 7.0, 0.6)), dry=0.2, breath=0.03, lowpass_hz=6500.0),
    # 土の笛。ほぼ純音で、息の音と吹き始めの「フッ」が多い(素朴でかわいい音)
    "ocarina": WindPreset("additive", harmonics=(1.0, 0.06, 0.04), breath=0.09, breath_band=(1200.0, 5000.0), chiff=0.35, lowpass_hz=5000.0),
    "flute": WindPreset("additive", harmonics=(1.0, 0.35, 0.12, 0.05), breath=0.07, breath_band=(2000.0, 9000.0), chiff=0.25, lowpass_hz=8000.0),
}
WIND_CHIFF_SEC = 0.045
WIND_BREATH_SWAY_HZ = 4.0  # 息の強さのゆっくりした揺れ(一定のノイズだと機械の音に聞こえる)
WIND_BREATH_SWAY = 0.35


def wind_preset(preset: str | WindPreset) -> WindPreset:
    """組み込みの名前(WIND_PRESETS)か、定義ファイルで作った WindPreset を受け取り、WindPreset を返す."""
    if isinstance(preset, WindPreset):
        return preset
    if preset not in WIND_PRESETS:
        raise ValueError(f"未知の吹く楽器 '{preset}'(使えるのは {', '.join(WIND_PRESETS)}、または WindPreset)")
    return WIND_PRESETS[preset]


def osc_wind(freq: np.ndarray, n: int, rng: np.random.Generator, preset: str | WindPreset, breath_scale: float) -> np.ndarray:
    """吹く楽器。freq は時系列のまま使うので、音色のビブラート・しゃくりが効く.

    breath_scale: プリセットの息の音の量に掛ける倍率(1.0 でプリセットどおり)。
    """
    p = wind_preset(preset)
    freq = np.broadcast_to(np.asarray(freq, dtype=np.float64), (n,))
    if p.source == "pulse":
        src = osc_pulse(freq, n, p.duty, rng.uniform())
    elif p.source == "saw":
        src = osc_saw(freq, n, rng.uniform())
    else:
        src = osc_additive(freq, n, p.harmonics, rng.uniform())
    tone = p.dry * src
    if p.formants:
        tone = tone + resonate(src, p.formants)
    peak = float(np.max(np.abs(tone)))
    if peak > 0.0:
        tone /= peak
    noise = rng.uniform(-1.0, 1.0, n)
    breath = bandpass(noise, *p.breath_band) * (1.0 + _slow_noise(rng, n, WIND_BREATH_SWAY_HZ, WIND_BREATH_SWAY))
    out = tone + p.breath * breath_scale * breath / max(float(np.std(breath)), 1e-9) * 0.3
    if p.chiff:
        f = float(np.asarray(freq, dtype=np.float64).flat[-1])
        chiff_n = min(int(WIND_CHIFF_SEC * SAMPLE_RATE), n)
        burst = bandpass(noise[:chiff_n], f * 2.0, min(f * 8.0, SAMPLE_RATE * 0.45)) * np.exp(-np.arange(chiff_n) / (chiff_n / 4.0))
        out[:chiff_n] += p.chiff * breath_scale * burst / max(float(np.max(np.abs(burst))), 1e-9)
    out = lowpass(out, p.lowpass_hz)
    peak = np.max(np.abs(out))
    return out / peak if peak > 0.0 else out


# ---------------------------------------------------------------------------
# エンベロープ
# ---------------------------------------------------------------------------


def adsr(n_gate: int, attack: float, decay: float, sustain: float, release: float) -> np.ndarray:
    """ADSRエンベロープ。n_gateは鍵盤を押している長さ(サンプル数)、戻り値はリリース分を含む長さ."""
    a = max(int(attack * SAMPLE_RATE), 1)
    d = max(int(decay * SAMPLE_RATE), 1)
    r = max(int(release * SAMPLE_RATE), 1)
    held = np.concatenate(
        [np.linspace(0.0, 1.0, a, endpoint=False), 1.0 - (1.0 - sustain) * (1.0 - np.exp(-5.0 * np.arange(d) / d))]
    )
    if n_gate <= len(held):
        held = held[:n_gate]
    else:
        held = np.concatenate([held, np.full(n_gate - len(held), sustain)])
    level = held[-1] if len(held) else 0.0
    tail = level * np.exp(-5.0 * np.arange(r) / r)
    return np.concatenate([held, tail])


def exp_decay(n: int, tau: float, attack: float = 0.001) -> np.ndarray:
    """立ち上がり後に指数で減衰するエンベロープ(打楽器・SE向け)."""
    t = np.arange(n) / SAMPLE_RATE
    env = np.exp(-t / max(tau, 1e-4))
    a = max(int(attack * SAMPLE_RATE), 1)
    env[:a] *= np.linspace(0.0, 1.0, a)
    return env


# ---------------------------------------------------------------------------
# フィルタ
# ---------------------------------------------------------------------------


def _clamp_cutoff(hz: float) -> float:
    return float(np.clip(hz, 20.0, SAMPLE_RATE * 0.45))


def lowpass(x: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    """ローパス(高域を削って丸い音にする)."""
    sos = signal.butter(order, _clamp_cutoff(cutoff), "lowpass", fs=SAMPLE_RATE, output="sos")
    return signal.sosfilt(sos, x, axis=0)


def highpass(x: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    """ハイパス(低域を削って軽い音にする)."""
    sos = signal.butter(order, _clamp_cutoff(cutoff), "highpass", fs=SAMPLE_RATE, output="sos")
    return signal.sosfilt(sos, x, axis=0)


def bandpass(x: np.ndarray, low: float, high: float, order: int = 2) -> np.ndarray:
    """バンドパス(指定帯域だけ残す)."""
    sos = signal.butter(order, [_clamp_cutoff(low), _clamp_cutoff(high)], "bandpass", fs=SAMPLE_RATE, output="sos")
    return signal.sosfilt(sos, x, axis=0)


def sweep_lowpass(x: np.ndarray, start_hz: float, end_hz: float, block: int = 256) -> np.ndarray:
    """カットオフを時間変化させるローパス。ブロックごとに係数を更新し、状態を引き継いで繋ぎ目を消す."""
    out = np.empty_like(x)
    n_blocks = (len(x) + block - 1) // block
    zi = None
    for i in range(n_blocks):
        rate = i / max(n_blocks - 1, 1)
        cutoff = start_hz * (end_hz / start_hz) ** rate  # 耳の感覚に合わせて指数で動かす
        sos = signal.butter(2, _clamp_cutoff(cutoff), "lowpass", fs=SAMPLE_RATE, output="sos")
        if zi is None:
            zi = np.zeros((sos.shape[0], 2))
        seg = slice(i * block, (i + 1) * block)
        out[seg], zi = signal.sosfilt(sos, x[seg], zi=zi)
    return out


def sweep_bandpass(x: np.ndarray, start_hz: float, end_hz: float, q: float, block: int = 256) -> np.ndarray:
    """通す帯域の中心を時間で動かす(風の「ヒュオォ」・炎の「ゴォッ」・唸る渦).

    lowpass_sweep は暗くなる/明るくなるだけで、音の高さの感じは出ない。帯域を絞ってその中心を動かすと、
    ノイズでも高さが動いて聞こえる。q が大きいほど細く、口笛のような音程感が強くなる。
    """
    out = np.empty_like(x)
    n_blocks = (len(x) + block - 1) // block
    zi = np.zeros(2)
    for i in range(n_blocks):
        rate = i / max(n_blocks - 1, 1)
        b, a = signal.iirpeak(_clamp_cutoff(start_hz * (end_hz / start_hz) ** rate), q, fs=SAMPLE_RATE)
        seg = slice(i * block, (i + 1) * block)
        out[seg], zi = signal.lfilter(b, a, x[seg], zi=zi)
    return out


def glide_lowpass(x: np.ndarray, start_hz: float, end_hz: float, time_sec: float, block: int = 256) -> np.ndarray:
    """カットオフを time_sec 秒かけて start_hz から end_hz へ動かし、その後は end_hz のままにするローパス.

    1音ごとのフィルタのエンベロープ用(ブラスの「パァー」と開く立ち上がり、はじいた音が丸くなっていく減衰)。
    動かす間だけブロックごとに係数を作り直し、残りは1回の処理で済ませる(音の数が多い曲でも遅くしないため)。
    """
    out = np.empty_like(x)
    n_sweep = min(int(time_sec * SAMPLE_RATE), len(x))
    n_blocks = (n_sweep + block - 1) // block
    zi = np.zeros((1, 2))
    for i in range(n_blocks):
        rate = i / max(n_blocks - 1, 1)
        sos = signal.butter(2, _clamp_cutoff(start_hz * (end_hz / start_hz) ** rate), "lowpass", fs=SAMPLE_RATE, output="sos")
        seg = slice(i * block, min((i + 1) * block, n_sweep))
        out[seg], zi = signal.sosfilt(sos, x[seg], zi=zi)
    if n_sweep < len(x):
        sos = signal.butter(2, _clamp_cutoff(end_hz), "lowpass", fs=SAMPLE_RATE, output="sos")
        out[n_sweep:], _ = signal.sosfilt(sos, x[n_sweep:], zi=zi)
    return out


def resonate(x: np.ndarray, resonators: tuple[tuple[float, ...], ...]) -> np.ndarray:
    """共鳴するピーク(周波数, Q[, 音量])を並列に通して足し合わせる.

    ノイズを通すと、その周波数で鳴る「胴鳴り」になる(木・プラスチックの「コッ」、金属の「カン」)。
    Q が大きいほど細く長く鳴り、音程がはっきりする(5〜10 で木やプラスチック、30 以上で金属)。
    のこぎり波などを通すと、声の母音のような響き(フォルマント)になる。
    """
    out = np.zeros_like(x)
    for res in resonators:
        hz, q = res[0], res[1]
        gain = res[2] if len(res) > 2 else 1.0
        b, a = signal.iirpeak(_clamp_cutoff(hz), q, fs=SAMPLE_RATE)
        out += gain * signal.lfilter(b, a, x)
    return out


def bitcrush(x: np.ndarray, hold: int) -> np.ndarray:
    """サンプルを間引いてザラついたレトロ感を出す(holdサンプルごとに値を保持)."""
    if hold <= 1:
        return x
    idx = (np.arange(len(x)) // hold) * hold
    return x[idx]


# ---------------------------------------------------------------------------
# エフェクト(ステレオ: shape=(n, 2))
# ---------------------------------------------------------------------------


def saturate(x: np.ndarray, drive: float) -> np.ndarray:
    """tanh で歪ませる(倍音が増えて荒く・太くなる)。drive が 0 なら素通し."""
    if drive <= 0.0:
        return x
    return np.tanh(drive * x) / np.tanh(drive)


def pan(x: np.ndarray, position: float | np.ndarray) -> np.ndarray:
    """モノラルをステレオに定位させる(-1=左, 0=中央, 1=右)。等パワーで音量感を保つ.

    position に x と同じ長さの配列を渡すと、定位が時間で動く。
    """
    angle = (position + 1.0) * np.pi / 4.0
    return np.stack([x * np.cos(angle), x * np.sin(angle)], axis=1) * np.sqrt(2.0)


def pan_curve(x: np.ndarray, start: float, end: float) -> np.ndarray:
    """モノラルを start から end へ一定の速さで動かしながら定位させる(左右を横切る斬撃など)."""
    return pan(x, np.linspace(start, end, len(x)))


def ping_pong_delay(mono: np.ndarray, delay_sec: float, feedback: float, repeats: int, darken_hz: float) -> np.ndarray:
    """左右交互に跳ね返るディレイのウェット成分だけを返す(shape=(n, 2))。BGM のディレイと SE のエコーで共用.

    k 回目の跳ね返りの音量は feedback**(k-1)。跳ね返るたびに darken_hz のローパスを重ね、遠ざかるほど暗くして
    原音より奥に聞かせる。
    """
    d = int(delay_sec * SAMPLE_RATE)
    wet = np.zeros((len(mono), 2))
    tap = mono
    for k in range(1, repeats + 1):
        shift = d * k
        if shift >= len(mono):
            break
        tap = lowpass(tap, darken_hz)
        ch = (k - 1) % 2  # 1回目は左、2回目は右…と交互に置く
        wet[shift:, ch] += tap[:-shift] * feedback ** (k - 1)
    return wet


def make_reverb_ir(length_sec: float, decay_sec: float, rng: np.random.Generator) -> np.ndarray:
    """指数減衰ノイズによる簡易リバーブのインパルス応答(左右で別ノイズにして広がりを出す)."""
    n = int(length_sec * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    env = np.exp(-t * 6.9 / decay_sec)  # decay_sec秒で約-60dB
    ir = rng.standard_normal((n, 2)) * env[:, None]
    ir = lowpass(ir, 6000.0)
    return ir / np.sqrt(np.sum(ir**2, axis=0, keepdims=True))


# コンサートホールの残響(make_hall_ir)。音が壁に届くまでの間・最初の数回の反射・高い音ほど早く消える残響
HALL_PREDELAY_SEC = 0.022
HALL_REFLECTIONS = 10  # 初期反射の本数(左右で別の時刻にする)
HALL_REFLECTION_SPAN_SEC = (0.008, 0.075)
HALL_REFLECTION_LEVEL = 0.6  # 初期反射の大きさ(後の残響の最大値との比)
HALL_CROSSOVER_HZ = 2200.0
HALL_HIGH_DECAY_RATIO = 0.4  # 高域の残響の長さ(低域との比)。空気と壁が高い音を吸うため
HALL_BUILD_SEC = 0.06  # 残響が満ちるまでの時間(いきなり最大だとノイズの「シャー」に聞こえる)


def make_hall_ir(length_sec: float, decay_sec: float, rng: np.random.Generator) -> np.ndarray:
    """コンサートホールのインパルス応答。make_reverb_ir(一様に減る白色ノイズ)より生楽器の部屋に近い響きにする.

    プリディレイ → 左右で別々の初期反射 → 徐々に満ちる残響。残響は低域と高域で減り方を変え、高い音ほど早く消える。
    """
    n = int(length_sec * SAMPLE_RATE)
    pre = int(HALL_PREDELAY_SEC * SAMPLE_RATE)
    t = np.arange(n - pre) / SAMPLE_RATE
    noise = rng.standard_normal((n - pre, 2))
    low = lowpass(noise, HALL_CROSSOVER_HZ) * np.exp(-t * 6.9 / decay_sec)[:, None]
    high = highpass(noise, HALL_CROSSOVER_HZ) * np.exp(-t * 6.9 / (decay_sec * HALL_HIGH_DECAY_RATIO))[:, None]
    tail = (low + high) * np.minimum(t / HALL_BUILD_SEC, 1.0)[:, None]
    tail = lowpass(tail, 9000.0)
    peak = float(np.max(np.abs(tail)))
    for ch in range(2):
        for _ in range(HALL_REFLECTIONS):
            at = int(rng.uniform(*HALL_REFLECTION_SPAN_SEC) * SAMPLE_RATE)
            tail[at, ch] += peak * HALL_REFLECTION_LEVEL * rng.uniform(0.4, 1.0) * rng.choice((-1.0, 1.0))
    ir = np.concatenate([np.zeros((pre, 2)), tail])
    return ir / np.sqrt(np.sum(ir**2, axis=0, keepdims=True))


# 石の地下室の残響(make_dungeon_ir)。壁が近く硬いので、ホールより早く・密に返り、向かい合った壁の間を往復する
# 「ビィン」という反響(フラッターエコー)が残る。湿った石と空気が高い音を吸うので、残響は暗い
DUNGEON_PREDELAY_SEC = 0.006
DUNGEON_REFLECTIONS = 16
DUNGEON_REFLECTION_SPAN_SEC = (0.004, 0.05)
DUNGEON_REFLECTION_LEVEL = 0.7
DUNGEON_FLUTTER_SEC = (0.041, 0.047)  # 左右で少し違う通路の幅(同じだと真ん中で鳴る電子的なエコーになる)
DUNGEON_FLUTTER_REPEATS = 9
DUNGEON_FLUTTER_FEEDBACK = 0.6
DUNGEON_FLUTTER_LEVEL = 0.5
DUNGEON_CROSSOVER_HZ = 1200.0
DUNGEON_HIGH_DECAY_RATIO = 0.3
DUNGEON_BUILD_SEC = 0.015
DUNGEON_LOWPASS_HZ = 3800.0


def make_dungeon_ir(length_sec: float, decay_sec: float, rng: np.random.Generator) -> np.ndarray:
    """石の地下室・通路のインパルス応答。早く密な初期反射 + 壁の間を往復する反響 + 暗い残響."""
    n = int(length_sec * SAMPLE_RATE)
    pre = int(DUNGEON_PREDELAY_SEC * SAMPLE_RATE)
    t = np.arange(n - pre) / SAMPLE_RATE
    noise = rng.standard_normal((n - pre, 2))
    low = lowpass(noise, DUNGEON_CROSSOVER_HZ) * np.exp(-t * 6.9 / decay_sec)[:, None]
    high = highpass(noise, DUNGEON_CROSSOVER_HZ) * np.exp(-t * 6.9 / (decay_sec * DUNGEON_HIGH_DECAY_RATIO))[:, None]
    tail = (low + high) * np.minimum(t / DUNGEON_BUILD_SEC, 1.0)[:, None]
    peak = float(np.max(np.abs(tail)))
    for ch in range(2):
        for _ in range(DUNGEON_REFLECTIONS):
            at = int(rng.uniform(*DUNGEON_REFLECTION_SPAN_SEC) * SAMPLE_RATE)
            tail[at, ch] += peak * DUNGEON_REFLECTION_LEVEL * rng.uniform(0.4, 1.0) * rng.choice((-1.0, 1.0))
        step = int(DUNGEON_FLUTTER_SEC[ch] * SAMPLE_RATE)
        for k in range(1, DUNGEON_FLUTTER_REPEATS + 1):
            if step * k >= len(tail):
                break
            tail[step * k, ch] += peak * DUNGEON_FLUTTER_LEVEL * DUNGEON_FLUTTER_FEEDBACK ** (k - 1) * (-1.0) ** k
    tail = lowpass(tail, DUNGEON_LOWPASS_HZ)
    ir = np.concatenate([np.zeros((pre, 2)), tail])
    return ir / np.sqrt(np.sum(ir**2, axis=0, keepdims=True))


# 屋外の響き(make_outdoor_ir)。壁が無いので密な残響は返らず、離れた物から暗くなった音がまばらに、遅れて転がるように返る。
# 爆発・砲声が「部屋の中」で鳴って聞こえないようにするためのもの
OUTDOOR_ECHOES = 9
OUTDOOR_ECHO_SPAN_SEC = (0.09, 0.95)
OUTDOOR_ECHO_SPREAD_SEC = 0.045  # 1つの返りの、時間のにじみ(地形はでこぼこなので、くっきりしたやまびこにはならない)
OUTDOOR_NEAR_HZ = 3500.0  # 近くから返る音の明るさ。遠くほど空気が高い音を吸う
OUTDOOR_FAR_HZ = 420.0
OUTDOOR_ECHO_FADE = 12.0  # 遠い返りほど小さくする速さ。小さくすると、最後の返りの後で音が壁のように途切れる
OUTDOOR_BED = 0.12  # まばらな返りの間を埋める、低いうなりの量


def make_outdoor_ir(length_sec: float, decay_sec: float, rng: np.random.Generator) -> np.ndarray:
    """屋外のインパルス応答。遅れて返るまばらなこだま + 低く長く残るうなり。遠い返りほど暗く小さい."""
    n = int(length_sec * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    ir = lowpass(rng.standard_normal((n, 2)), OUTDOOR_FAR_HZ) * OUTDOOR_BED
    ir *= (np.exp(-t * 6.9 / decay_sec) * np.minimum(t / 0.25, 1.0))[:, None]
    for ch in range(2):
        for at in np.sort(rng.uniform(*OUTDOOR_ECHO_SPAN_SEC, OUTDOOR_ECHOES)):
            far = at / OUTDOOR_ECHO_SPAN_SEC[1]
            m = int(OUTDOOR_ECHO_SPREAD_SEC * (0.5 + far) * 5 * SAMPLE_RATE)
            burst_t = np.arange(m) / SAMPLE_RATE
            burst = rng.standard_normal(m) * np.exp(-burst_t / (OUTDOOR_ECHO_SPREAD_SEC * (0.5 + far))) * np.minimum(burst_t / 0.004, 1.0)
            burst = lowpass(burst, OUTDOOR_NEAR_HZ * (OUTDOOR_FAR_HZ / OUTDOOR_NEAR_HZ) ** far)
            start = int(at * SAMPLE_RATE)
            end = min(start + m, n)
            if start < end:
                ir[start:end, ch] += burst[: end - start] * np.exp(-at * OUTDOOR_ECHO_FADE / decay_sec) * rng.uniform(0.6, 1.0)
    return ir / np.sqrt(np.sum(ir**2, axis=0, keepdims=True))


# 残響の部屋の名前 → インパルス応答を作る関数 (長さ秒, 減衰秒, 乱数)。曲(arranger)と SE(sfx)が同じ表を使う。
# 部屋を足すときはここに1行足す(長さと減衰の決め方は、曲は Song.reverb_decay、SE は sfx._SE_SPACE_TIMES)
REVERB_SPACES: dict[str, Callable[[float, float, np.random.Generator], np.ndarray]] = {
    "plain": make_reverb_ir,
    "hall": make_hall_ir,
    "dungeon": make_dungeon_ir,
    "outdoor": make_outdoor_ir,
}


def reverb(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """リバーブのウェット成分だけを返す(長さはx+irぶんに伸びる)."""
    return np.stack([signal.fftconvolve(x[:, ch], ir[:, ch]) for ch in range(2)], axis=1)


WOW_FLUTTER_RATIO = 3.3  # 2つ目の揺れの速さ(1つ目との比)。1本の正弦波だけだと規則的すぎて機械の揺れに聞こえる
WOW_FLUTTER_DEPTH = 0.3  # 2つ目の揺れの深さ(1つ目との比)


def wow(x: np.ndarray, rate_hz: float, depth_cents: float, loop: bool) -> np.ndarray:
    """ぜんまいの弱った古いオルゴール・伸びたテープのように、曲全体の音程をゆっくり揺らす(可変の遅延で読む).

    x は (サンプル数, チャンネル数)。loop=True なら揺れが曲の長さでちょうど1周以上の整数回になるよう速さを丸め、
    末尾から頭へ回り込んで読む(ループの継ぎ目で音程と位相が飛ばないように)。
    """
    n = len(x)
    t = np.arange(n) / SAMPLE_RATE
    # 音程のずれの最大(比)。2つの揺れが重なっても depth_cents を超えないよう、深さの合計で割る
    deviation = (2.0 ** (depth_cents / 1200.0) - 1.0) / (1.0 + WOW_FLUTTER_DEPTH)
    delay = np.zeros(n)
    for ratio, depth in ((1.0, 1.0), (WOW_FLUTTER_RATIO, WOW_FLUTTER_DEPTH)):
        rate = rate_hz * ratio
        if loop:
            rate = max(round(rate * n / SAMPLE_RATE), 1) * SAMPLE_RATE / n
        omega = 2.0 * np.pi * rate
        # 遅延 d(t) = A(1 - cos ωt) の傾きの最大 Aω が音程のずれになる
        delay += deviation * depth / omega * (1.0 - np.cos(omega * t)) * SAMPLE_RATE
    pos = np.arange(n) - delay
    if loop:
        pos = pos % n
        i0 = np.floor(pos).astype(np.int64)
        i1 = (i0 + 1) % n
    else:
        pos = np.clip(pos, 0.0, n - 1)
        i0 = np.floor(pos).astype(np.int64)
        i1 = np.minimum(i0 + 1, n - 1)
    frac = (pos - i0)[:, None]
    return x[i0] * (1.0 - frac) + x[i1] * frac


def master(x: np.ndarray, peak_db: float = PEAK_DB, ref_peak: float | None = None) -> np.ndarray:
    """マスター処理: 超低域カット → 軽い飽和 → ピーク正規化.

    ref_peakを渡すと、その値を最大音量とみなして正規化する(複数ファイルの音量を揃えたいとき用)。
    """
    x = highpass(x, MASTER_HIGHPASS_HZ)
    peak = ref_peak if ref_peak is not None else float(np.max(np.abs(x)))
    if peak <= 0.0:
        return x
    x = np.tanh(SOFT_CLIP_DRIVE * x / peak) / np.tanh(SOFT_CLIP_DRIVE)
    return x * db_to_gain(peak_db)


# ---------------------------------------------------------------------------
# ドラム(1打ぶんの波形を返す。曲中では使い回す)
# ---------------------------------------------------------------------------


def drum_kick(rng: np.random.Generator) -> np.ndarray:
    """キック: 高い音程から一気に下がるサイン波 + アタックのクリック."""
    n = int(0.35 * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    freq = 48.0 + 130.0 * np.exp(-t / 0.028)
    body = osc_sine(freq, n) * exp_decay(n, 0.17)
    click = highpass(osc_noise(n, rng), 2000.0) * exp_decay(n, 0.003)
    return np.tanh(1.5 * (body + 0.35 * click))


def drum_snare(rng: np.random.Generator) -> np.ndarray:
    """スネア: 胴鳴りのトーン + 帯域を絞ったノイズ(響き線)."""
    n = int(0.25 * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    tone = osc_triangle(185.0 + 60.0 * np.exp(-t / 0.01), n) * exp_decay(n, 0.045)
    noise = bandpass(osc_noise(n, rng), 1200.0, 8000.0) * exp_decay(n, 0.09)
    return 0.55 * tone + 1.1 * noise


def drum_hat(rng: np.random.Generator, open_hat: bool = False) -> np.ndarray:
    """ハイハット: 高域ノイズ。open_hatで余韻を伸ばす."""
    length, tau = (0.3, 0.12) if open_hat else (0.07, 0.018)
    n = int(length * SAMPLE_RATE)
    return highpass(osc_noise(n, rng), 7000.0, order=4) * exp_decay(n, tau)


def drum_crash(rng: np.random.Generator) -> np.ndarray:
    """クラッシュシンバル: 長く伸びる高域ノイズ(セクションの頭の合図)."""
    n = int(1.8 * SAMPLE_RATE)
    return highpass(osc_noise(n, rng), 4000.0, order=2) * exp_decay(n, 0.55)


def drum_tom(rng: np.random.Generator) -> np.ndarray:
    """タム: キックより高く短い胴鳴り(フィルイン用)."""
    n = int(0.25 * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    return osc_sine(110.0 + 80.0 * np.exp(-t / 0.04), n) * exp_decay(n, 0.12)


# ---------------------------------------------------------------------------
# 粒を散らす音(SE 用)
# ---------------------------------------------------------------------------

SPARKLE_BRIGHTNESS = 0.7
SPARKLE_MIN_GAIN = 0.35  # 粒ごとの音量の下限(全部同じ大きさだと機械的に聞こえる)
CRACKLE_CLICK_SEC = 0.0015


def sparkle(
    n: int, rng: np.random.Generator, low_hz: float, high_hz: float, density: float, grain_tau: float, preset: str | MalletPreset
) -> np.ndarray:
    """きらめき: ランダムな時刻・高さの小さな鈴(MALLET_PRESETS の板)を散らす。魔法の「キラキラ」.

    高さは low_hz〜high_hz から耳の感覚にそろえて(対数で)選ぶ。density は1秒あたりの粒の数、grain_tau は1粒の余韻(秒)。
    """
    out = np.zeros(n)
    count = rng.poisson(density * n / SAMPLE_RATE)
    grain_n = max(int(grain_tau * 5.0 * SAMPLE_RATE), 1)
    for _ in range(count):
        start = int(rng.integers(0, n))
        length = min(grain_n, n - start)
        f = low_hz * (high_hz / low_hz) ** rng.uniform()
        grain = osc_mallet(f, length, rng, preset, grain_tau * (f / MALLET_REFERENCE_HZ) ** 0.5, SPARKLE_BRIGHTNESS)
        out[start : start + length] += grain * rng.uniform(SPARKLE_MIN_GAIN, 1.0)
    return out


def crackle(n: int, rng: np.random.Generator, density: float) -> np.ndarray:
    """パチパチ: ランダムな時刻の短いクリック。火のはぜる音・骨の鳴る音・電気の火花(共鳴やフィルタで素材を決める).

    小さい粒ほど多くなるよう、音量は一様乱数の2乗にする(自然のはぜる音は、大きいはぜは少ない)。
    """
    impulses = np.zeros(n)
    count = rng.poisson(density * n / SAMPLE_RATE)
    at = rng.integers(0, n, count)
    np.add.at(impulses, at, rng.uniform(0.0, 1.0, count) ** 2 * rng.choice((-1.0, 1.0), count))
    click_n = max(int(CRACKLE_CLICK_SEC * 4 * SAMPLE_RATE), 1)
    click = rng.uniform(-1.0, 1.0, click_n) * np.exp(-np.arange(click_n) / (CRACKLE_CLICK_SEC * SAMPLE_RATE))
    return signal.fftconvolve(impulses, click)[:n]


def riser(n: int, rng: np.random.Generator, low_hz: float = 300.0, high_hz: float = 9000.0) -> np.ndarray:
    """ノイズが上昇していく「シュワー」という盛り上げ音(イントロ→本編の橋渡し)."""
    noise = osc_noise(n, rng)
    swept = sweep_lowpass(noise, low_hz, high_hz)
    env = np.linspace(0.0, 1.0, n) ** 2
    return swept * env
