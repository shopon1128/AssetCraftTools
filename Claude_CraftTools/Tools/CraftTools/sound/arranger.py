"""曲データ(Song)を波形に変換する.

曲は Song = バス(パートの音の通り道)の辞書 + Section(区間)の並び。各区間は「パート名 → パートの譜面」を持ち、
譜面の種類(Melody / Bass / Arp / Comp / Pad / Drums)ごとの書式は各クラスの docstring にある。
Claude が曲を書くときに読む説明は .claude/skills/craft-sound/references/score_format.md(書式の説明はそちらを正とする)。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import ClassVar

import numpy as np

import band
import synth
from sfx import SeDef, render_se, validate_se

STEPS_PER_BAR = 16  # 1小節を16分音符で刻む
BAR = STEPS_PER_BAR  # 譜面を組み立てるときの単位(sound_defs.py で "." * BAR のように使う)。4拍子の1小節。3拍子の曲では 12
STEPS_PER_BEAT = 4
HUMANIZE_VEL = 0.06  # 打ち込みの機械っぽさを和らげる音量の揺らぎ幅
ACCENT_ON_BEAT = 1.08  # 拍頭の音を少しだけ強くしてノリを出す
REVERB_LENGTH_SEC = 2.5
SIDECHAIN_ATTACK_SEC = 0.006
SIDECHAIN_RELEASE_SEC = 0.08
SIDECHAIN_WINDOW_SEC = 0.25  # キック1発で音量が下がって戻るまでを計算する長さ
LOOP_TAIL_SEC = 3.0  # ループ曲の末尾の余韻を頭へ折り返すために余分に描画する長さ
DELAY_REPEATS = 6  # ディレイの跳ね返り回数
DELAY_DARKEN_HZ = 5000.0  # ディレイの跳ね返りを暗くして原音より奥に聞かせる
VIBRATO_FADE_SEC = 0.2  # ビブラートが vibrato_delay のあと最大の深さになるまでの時間
RISER_LEVEL = 0.12  # Section.riser のノイズの音量
FADE_IN_CURVE = 1.5  # Section.fade_in の音量カーブ(1より大きいほど序盤が静か)

# 奏法: 譜面上の長さに対して実際に音を鳴らす割合。1未満で音同士をわずかに離し、歯切れよくする
MELODY_GATE = 0.92
# メロディの音ごとの奏法の印(長さの後ろに付ける) → 鳴らす割合。印が無ければ MELODY_GATE
ARTICULATION_GATES: dict[str, float] = {"'": 0.5, "~": 1.03}  # ' = 短く切る / ~ = 次の音へつなげる(わずかに重ねる)
CHORD_MARK = "+"  # メロディで同時に鳴らす音をつなぐ印("D5+F#5:4")
ACCENT_MARK = ">"
ACCENT_VELOCITY = 1.25  # > の音の強さ
BRASS_VELOCITY_TO_BRIGHTNESS = 1.6  # 金管の、強さに対する輝きの変わりやすさ(指数)
BASS_GATE_LONG = 0.95  # 2ステップ以上伸ばす音
BASS_GATE_SHORT = 0.7  # 16分1つの刻み(短く切ってノリを出す)
ARP_GATE = 0.8
COMP_GATE = 0.9
PAD_GATE = 0.98

CHORD_QUALITIES: dict[str, list[int]] = {
    "": [0, 4, 7],
    "m": [0, 3, 7],
    "7": [0, 4, 7, 10],
    "m7": [0, 3, 7, 10],
    "maj7": [0, 4, 7, 11],
    "sus4": [0, 5, 7],
    "add9": [0, 4, 7, 14],
    "madd9": [0, 3, 7, 14],
    # 不気味さ・不安定さを出す和音
    "dim": [0, 3, 6],
    "dim7": [0, 3, 6, 9],
    "m7b5": [0, 3, 6, 10],
    "aug": [0, 4, 8],
    "m6": [0, 3, 7, 9],
    "mmaj7": [0, 3, 7, 11],
}
BASS_OFFSETS: dict[str, int] = {"R": 0, "O": synth.SEMITONES_PER_OCTAVE, "F": 7}  # ベース譜面の文字 → ルートからの半音
DEFAULT_BASS_OCTAVE = 2


def parse_chord(name: str) -> tuple[int, list[int]]:
    """'Bbmaj7' などのコード名を (ルートの音程クラス0〜11, 構成音の半音オフセット) に分解する."""
    root_len = 2 if len(name) > 1 and name[1] in "#b" else 1
    quality = name[root_len:]
    if quality not in CHORD_QUALITIES:
        raise ValueError(f"未知のコード '{name}'(種類は {', '.join(repr(q) for q in CHORD_QUALITIES)})")
    root = synth.note_to_midi(name[:root_len] + "0") % synth.SEMITONES_PER_OCTAVE
    return root, CHORD_QUALITIES[quality]


def chord_tones(name: str, octave: int, count: int) -> list[int]:
    """コード構成音を指定オクターブから上へcount個並べる(アルペジオ用)."""
    root, intervals = parse_chord(name)
    base = (octave + 1) * synth.SEMITONES_PER_OCTAVE + root
    return [base + intervals[i % len(intervals)] + synth.SEMITONES_PER_OCTAVE * (i // len(intervals)) for i in range(count)]


def drum_velocity(ch: str) -> float | None:
    """ドラム譜面の1文字を強さに変換する(休みならNone)."""
    if ch == "x":
        return 1.0
    if ch.isdigit() and ch != "0":
        return int(ch) / 10.0
    return None


# ---------------------------------------------------------------------------
# 譜面の補助(sound_defs.py から使う)
# ---------------------------------------------------------------------------


def once(score: str, bars: int, beats_per_bar: int = 4) -> str:
    """区間の頭で1回だけ鳴らす譜面を作る(クラッシュシンバルなど)。3拍子の曲では beats_per_bar=3."""
    return score + "." * (bars * beats_per_bar * STEPS_PER_BEAT - len(score))


def last_bar(normal: str, fill: str, bars: int) -> str:
    """最後の1小節だけフィルインに差し替えた譜面を作る."""
    return normal * (bars - 1) + fill


def shift_octave(score: str, octaves: int) -> str:
    """Melody の譜面の音をすべて octaves オクターブずらした譜面を作る(休符・小節線・長さはそのまま).

    同じ旋律を別の楽器に1オクターブ上で重ねる(グロッケンの重ね)ときに、譜面を2回書き写さずに済ませるため。
    """
    tokens = []
    for token in score.split():
        name, sep, length = token.partition(":")
        if token == "|" or name == "r" or not sep:
            tokens.append(token)
            continue
        shifted = []
        for pitch in name.split(CHORD_MARK):
            pitch_len = len(pitch.rstrip("-0123456789"))
            shifted.append(f"{pitch[:pitch_len]}{int(pitch[pitch_len:]) + octaves}")
        tokens.append(f"{CHORD_MARK.join(shifted)}:{length}")
    return " ".join(tokens)


# ---------------------------------------------------------------------------
# パート(譜面の種類)
# ---------------------------------------------------------------------------


@dataclass
class _NoteEvent:
    start: float  # 秒
    midi: float  # ドラムでは使わない
    gate: float  # 秒。ドラムでは使わない
    velocity: float


@dataclass
class _PartContext:
    """パートが譜面を発音イベントに直すときに使う、区間の情報."""

    label: str  # エラー文に出す場所(曲名/区間名)
    section: Section
    sec_start: float  # 区間の頭の時刻(秒)
    step_sec: float  # 16分音符1つの長さ(秒)
    rng: np.random.Generator  # このパート・この区間専用の乱数(音量の揺らぎ)
    swing: float = 0.0  # Song.swing。裏の8分を何ステップ遅らせるか
    steps_per_bar: int = STEPS_PER_BAR  # Song.beats_per_bar × 4(3拍子なら 12)

    @property
    def total_steps(self) -> int:
        return self.section.bars * self.steps_per_bar

    def time(self, step: float) -> float:
        if not self.swing:
            return self.sec_start + step * self.step_sec
        # 1拍の中の位置を、裏の8分(2ステップ目)が 2+swing に来るよう折れ線で引き伸ばす。
        # 拍の頭は動かさないので、曲の長さ・ループの継ぎ目は変わらない。16分の音も前後の8分に合わせて寄る
        beat, pos = divmod(step, STEPS_PER_BEAT)
        half = STEPS_PER_BEAT / 2
        if pos < half:
            pos = pos * (half + self.swing) / half
        else:
            pos = half + self.swing + (pos - half) * (half - self.swing) / half
        return self.sec_start + (beat * STEPS_PER_BEAT + pos) * self.step_sec

    def chord_at(self, step: int) -> str:
        return self.section.chords[step // self.steps_per_bar]

    def velocity(self, step: int) -> float:
        accent = ACCENT_ON_BEAT if step % STEPS_PER_BEAT == 0 else 1.0
        return accent * (1.0 + self.rng.uniform(-HUMANIZE_VEL, HUMANIZE_VEL))

    def steps(self, score: str, allowed: str) -> list[tuple[int, str]]:
        """パターンを区間の長さぶん繰り返して (ステップ番号, 文字) を返す。allowed 以外の文字は打ち間違いとして止める."""
        score = score.replace(" ", "").replace("|", "")  # 見やすさ用の区切りは無視する
        if not score:
            raise ValueError(f"[{self.label}] 譜面が空")
        bad = sorted(set(score) - set(allowed))
        if bad:
            raise ValueError(f"[{self.label}] 譜面に使えない文字 {''.join(bad)!r}(使えるのは {allowed!r}): {score}")
        if self.total_steps % len(score) != 0:
            raise ValueError(f"[{self.label}] パターン長 {len(score)} が区間長 {self.total_steps} を割り切れない: {score}")
        return [(i, score[i % len(score)]) for i in range(self.total_steps)]

    def sustain_runs(self, score: str, allowed: str) -> list[tuple[int, int, str]]:
        """'-'で伸ばす譜面を (開始ステップ, 長さ, 文字) のリストにまとめる."""
        runs: list[tuple[int, int, str]] = []
        for step, ch in self.steps(score, allowed + "-."):
            if ch == "-" and runs:
                s, length, c = runs[-1]
                runs[-1] = (s, length + 1, c)
            elif ch not in ".-":
                runs.append((step, 1, ch))
        return runs


class Part(ABC):
    """区間の中の1パートの譜面。種類ごとにサブクラスを作る.

    種類を足すときは、このクラスを継承して events() を書き、sound_api.py に名前を足すだけでよい
    (Section・検査・描画は触らない)。
    """

    is_drum: ClassVar[bool] = False  # True ならドラムのバス、False なら音色(Instrument)のあるバスで鳴らす

    @abstractmethod
    def events(self, ctx: _PartContext) -> list[_NoteEvent]:
        """譜面を発音イベントに直す."""


@dataclass(frozen=True)
class Melody(Part):
    """メロディ: "D5:6 E5:2 r:4" のように「音名:長さ」を空白区切り。長さは16分音符の個数、r は休符.

    長さの合計は区間のステップ数(小節数×16)とぴったり同じにする。
    "|" は小節線。書くと、小節線で区切った1つ1つが1小節の長さ(3拍子なら 12)ちょうどかを確かめる(どの小節でずれたかが分かる)。
    長さの後ろに奏法の印を付けられる("D5:2'" = 短く切る / "D5:4~" = 次の音へつなげる / "D5:4>" = 強く。"D5:2'>" と重ねてよい)。
    "D5+F#5+A5:4" のように + でつなぐと、同時に鳴らす(金管の和音の決め打ち)。
    """

    score: str

    def events(self, ctx: _PartContext) -> list[_NoteEvent]:
        events = []
        step = 0
        bar_start = 0
        bar_no = 1
        for token in self.score.split():
            if token == "|":
                if step - bar_start != ctx.steps_per_bar:
                    raise ValueError(f"[{ctx.label}] メロディの {bar_no} 小節目が {step - bar_start}/{ctx.steps_per_bar} ステップでずれている")
                bar_start = step
                bar_no += 1
                continue
            if token.count(":") != 1:
                raise ValueError(f"[{ctx.label}] メロディは「音名:長さ」で書く: '{token}'")
            name, length = token.split(":")
            marks = length.lstrip("0123456789")
            length_i = int(length[: len(length) - len(marks)])
            bad = sorted(set(marks) - {ACCENT_MARK, *ARTICULATION_GATES})
            if bad:
                raise ValueError(f"[{ctx.label}] メロディの奏法の印に使えない文字 {''.join(bad)!r}: '{token}'")
            if name != "r":
                gate = next((ARTICULATION_GATES[m] for m in marks if m in ARTICULATION_GATES), MELODY_GATE)
                velocity = ctx.velocity(step) * (ACCENT_VELOCITY if ACCENT_MARK in marks else 1.0)
                for pitch in name.split(CHORD_MARK):
                    events.append(_NoteEvent(ctx.time(step), synth.note_to_midi(pitch), length_i * ctx.step_sec * gate, velocity))
            step += length_i
        if step != ctx.total_steps:
            raise ValueError(f"[{ctx.label}] メロディの長さが {step}/{ctx.total_steps} ステップでずれている")
        return events


@dataclass(frozen=True)
class Bass(Part):
    """ベース: 16分音符1つにつき1文字。R=ルート / O=オクターブ上 / F=5度 / -=前の音を伸ばす / .=休み."""

    score: str
    octave: int = DEFAULT_BASS_OCTAVE

    def events(self, ctx: _PartContext) -> list[_NoteEvent]:
        events = []
        for step, length, ch in ctx.sustain_runs(self.score, "".join(BASS_OFFSETS)):
            root, _ = parse_chord(ctx.chord_at(step))
            base = (self.octave + 1) * synth.SEMITONES_PER_OCTAVE + root
            gate = length * ctx.step_sec * (BASS_GATE_LONG if length > 1 else BASS_GATE_SHORT)
            events.append(_NoteEvent(ctx.time(step), base + BASS_OFFSETS[ch], gate, ctx.velocity(step)))
        return events


@dataclass(frozen=True)
class Arp(Part):
    """アルペジオ: 16分音符1つにつき1文字。数字=コード構成音の番号(下から0。構成音より大きい番号は上のオクターブ) / .=休み.

    pedal: True ならピアノのペダルを踏んだように、どの音も小節の終わり(次のコード)まで響かせる。
    """

    score: str
    octave: int = 4
    pedal: bool = False

    def events(self, ctx: _PartContext) -> list[_NoteEvent]:
        events = []
        for step, ch in ctx.steps(self.score, "0123456789."):
            if ch == ".":
                continue
            tones = chord_tones(ctx.chord_at(step), self.octave, int(ch) + 1)
            gate = (ctx.steps_per_bar - step % ctx.steps_per_bar) * ctx.step_sec if self.pedal else ctx.step_sec * ARP_GATE
            events.append(_NoteEvent(ctx.time(step), tones[int(ch)], gate, ctx.velocity(step)))
        return events


@dataclass(frozen=True)
class Comp(Part):
    """コード打ち: 16分音符1つにつき1文字。x=和音を鳴らす / -=伸ばす / .=休み.

    strum: 弦を1本ずつずらして鳴らす間隔(秒)。0 なら全部の音を同時に鳴らす。ギター・ウクレレのかき鳴らしは 0.008〜0.02。
    alternate: True なら、拍の頭はダウン(低い音から)、それ以外はアップ(高い音から)で弾く(「ジャカジャカ」の往復)。
    """

    score: str
    octave: int = 4
    strum: float = 0.0
    alternate: bool = False

    def events(self, ctx: _PartContext) -> list[_NoteEvent]:
        events = []
        for step, length, _ in ctx.sustain_runs(self.score, "x"):
            chord = ctx.chord_at(step)
            _, intervals = parse_chord(chord)
            vel = ctx.velocity(step)
            tones = chord_tones(chord, self.octave, len(intervals))
            if self.alternate and step % STEPS_PER_BEAT != 0:
                tones = tones[::-1]
            for i, midi in enumerate(tones):
                events.append(_NoteEvent(ctx.time(step) + i * self.strum, midi, length * ctx.step_sec * COMP_GATE, vel))
        return events


@dataclass(frozen=True)
class Pad(Part):
    """白玉: 各小節のコードを全音符で伸ばす(譜面は無い).

    voice_lead: True なら、各声部が前の和音から最も近い音へ動くよう転回形を選ぶ(弦の合奏・合唱の書き方)。
    False なら毎小節ルートから積んだ基本形のまま(和音ごとに全声部が平行に跳ぶので、シンセのパッドらしく聞こえる)。
    """

    octave: int = 3
    voice_lead: bool = False

    def events(self, ctx: _PartContext) -> list[_NoteEvent]:
        events = []
        bar_sec = ctx.steps_per_bar * ctx.step_sec
        previous: list[int] | None = None
        for bar, chord in enumerate(ctx.section.chords):
            _, intervals = parse_chord(chord)
            tones = chord_tones(chord, self.octave, len(intervals))
            if self.voice_lead and previous is not None:
                tones = _nearest_voicing(tones, previous)
            previous = tones
            for midi in tones:
                events.append(_NoteEvent(ctx.sec_start + bar * bar_sec, midi, bar_sec * PAD_GATE, 1.0))
        return events


def _nearest_voicing(tones: list[int], previous: list[int]) -> list[int]:
    """tones(基本形)の転回形と上下のオクターブの中から、previous の各音からの動きが最も小さいものを選ぶ."""
    candidates = []
    for inversion in range(len(tones)):
        voicing = tones[inversion:] + [t + synth.SEMITONES_PER_OCTAVE for t in tones[:inversion]]
        for shift in (-synth.SEMITONES_PER_OCTAVE, 0):
            candidates.append([t + shift for t in voicing])

    def movement(voicing: list[int]) -> int:
        # 和音の音の数が前と違っても比べられるよう、新しい各音から前の和音の最も近い音までの距離を足す
        return sum(min(abs(t - p) for p in previous) for t in voicing)

    return min(candidates, key=movement)


@dataclass(frozen=True)
class Drums(Part):
    """ドラム: 16分音符1つにつき1文字。x=強 / 1〜9=強さ(1=弱〜9=やや強) / .=休み。何の音で鳴るかはバスの drum で決まる."""

    is_drum: ClassVar[bool] = True
    score: str

    def events(self, ctx: _PartContext) -> list[_NoteEvent]:
        events = []
        for step, ch in ctx.steps(self.score, "x123456789."):
            vel = drum_velocity(ch)
            if vel is not None:
                events.append(_NoteEvent(ctx.time(step), 0.0, 0.0, vel))
        return events


# ---------------------------------------------------------------------------
# 曲のデータ
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Instrument:
    """音色(1音の作り方)."""

    wave: str  # _OSCILLATORS のキー(一覧と意味は references/score_format.md の3章)
    volume: float
    attack: float = 0.005
    decay: float = 0.1
    sustain: float = 0.7
    release: float = 0.08
    duty: float = 0.5
    detune_cents: float = 0.0  # supersaw の揺らぎ幅。bowed では合奏(5人)の音程のずれの幅。0 ならソロ
    fm_ratio: float = 1.0
    fm_index: float = 0.0
    fm_index_decay: float = 0.3
    vibrato_rate: float = 0.0
    vibrato_depth: float = 0.0  # 半音単位
    vibrato_delay: float = 0.15  # 伸ばした音にだけ揺れをかけるための待ち時間
    slide_from: float = 0.0  # 発音時に何半音下からしゃくり上げるか(リードの表情付け)
    slide_time: float = 0.03
    octave_layer: float = 0.0  # 1オクターブ上を重ねる量(音を太く明るくする)
    harmonics: tuple[float, ...] = (1.0,)  # additive の倍音の音量(先頭から 1倍・2倍・3倍…)
    pluck_damping: float = 0.996  # pluck の1周ごとの減り方(0.99 で短く、0.999 で長く鳴る)
    pluck_brightness: float = 0.6  # pluck のはじく強さ(0〜1。大きいほど硬く明るい)
    # 1音ごとのローパス (開始Hz, 到達Hz, 秒)。ブラスは (400, 2500, 0.08) のように開き、はじいた音は (6000, 900, 0.4) のように閉じる
    filter_env: tuple[float, float, float] | None = None
    tremolo_rate: float = 0.0  # 音量の揺れの速さ(Hz)。ビブラフォン・エレピの「ゆらゆら」
    tremolo_depth: float = 0.0  # 音量の揺れの深さ(0〜1)
    # piano の自然な減衰。中央のドの基音が 1/e になる秒(低い音ほど長く、上の倍音ほど短くなる)。
    # 鍵盤を押している間の音量は ADSR が決めるので、piano は sustain=1.0 にして減衰をこちらに任せる
    piano_decay: float = 2.5
    piano_brightness: float = 0.5  # piano の打鍵の強さ(0〜1。大きいほど上の倍音が多く明るい)
    bow_body: float = 1.0  # bowed の胴の大きさ。共鳴の周波数を 1/bow_body 倍にする(ヴァイオリン 1.0、ヴィオラ 1.3、チェロ 2.2)
    # wave="mallet"(叩く・はじく板)の種類。組み込みの名前(synth.MALLET_PRESETS)か、自分で作った MalletPreset。
    # 板の自然な減衰は mallet_decay(上のドの基音が 1/e になる秒)が持つので、sustain=1.0 にして減衰をこちらに任せる
    mallet: str | synth.MalletPreset = "musicbox"
    mallet_decay: float = 1.5
    mallet_brightness: float = 0.5  # 0〜1。上の響きと叩く音の強さ
    # wave="wind"(吹く楽器)の種類。組み込みの名前(synth.WIND_PRESETS)か、自分で作った WindPreset。breath は息の音の量の倍率
    wind: str | synth.WindPreset = "bassoon"
    breath: float = 1.0
    # wave="brass"(金管)の種類。組み込みの名前(band.BRASS_PRESETS)か、自分で作った BrassPreset。
    # detune_cents を 0 より大きくすると、3人で吹くセクションになる。強い音ほど brass_brightness が上がる(at_velocity)
    brass: str | band.BrassPreset = "trumpet"
    brass_brightness: float = 0.6  # 吹く強さ(0〜1)。大きいほど輝いて硬い
    # wave="ebass"(エレキベース)の、55Hz の基音が 1/e になる秒と、指の当たりの硬さ(0〜1)
    ebass_decay: float = 1.6
    ebass_brightness: float = 0.5

    def at_velocity(self, velocity: float) -> Instrument:
        """この強さで鳴らすときの音色。金管は、音量だけでなく輝きも強さで変わる."""
        if self.wave != "brass" or velocity == 1.0:
            return self
        return replace(self, brass_brightness=self.brass_brightness * velocity**BRASS_VELOCITY_TO_BRIGHTNESS)


@dataclass(frozen=True)
class Bus:
    """パートの音の通り道(定位・フィルタ・センド量など)。バス名とパート名は同じにする."""

    instrument: Instrument | None = None  # 音程のあるパートの音色。None ならドラムのバス
    # ドラムの1打。組み込みの名前(DRUM_NAMES)か、SE と同じ書式の SeDef(モノラル・エコー無し)。
    # 省略するとバス名を組み込みの名前とみなす("kick": Bus() と書ける)
    drum: str | SeDef | None = None
    pan: float = 0.0
    lowpass_hz: float | None = None
    highpass_hz: float | None = None
    delay_beats: float = 0.75  # ディレイの間隔(拍)。0.75=付点8分
    delay_send: float = 0.0
    delay_feedback: float = 0.4
    reverb_send: float = 0.0
    sidechain: float = 0.0  # Song.sidechain_from のパートが鳴るたびに音量を下げる深さ(0〜1)
    gain: float = 1.0  # パート全体の音量(ドラムの音量調整にも使う)
    drive: float = 0.0  # パート全体の歪み(synth.saturate)。低い弦・リードを唸らせる。0 で素通し。gain・フィルタより先に掛かる

    @property
    def is_drum(self) -> bool:
        return self.instrument is None


@dataclass
class Section:
    """曲の1区間。コード進行と、その区間で鳴らすパートの譜面を持つ."""

    name: str
    chords: list[str]  # 1小節につき1コード
    parts: dict[str, Part] = field(default_factory=dict)  # パート名(= バス名) → 譜面
    riser: bool = False  # 区間全体でノイズを上昇させる(イントロの盛り上げ)
    fade_in: bool = False  # 区間の音量を0から上げていく

    @property
    def bars(self) -> int:
        return len(self.chords)


@dataclass
class Song:
    """1曲ぶんのデータ."""

    name: str
    bpm: float
    buses: dict[str, Bus]
    sections: list[Section]
    loop: bool = True  # Trueなら末尾の余韻を頭に折り返して継ぎ目なくループさせる
    reverb_decay: float = 1.6
    tail_sec: float = 2.5  # ループしない曲の末尾に残す余韻
    sidechain_from: tuple[str, ...] = ("kick",)  # このパートが鳴るたびに、sidechain を設定したバスの音量を下げる
    # 裏の8分を何ステップ(16分音符いくつぶん)遅らせるか。0=まっすぐ、0.67=3連のシャッフル、0.3〜0.5=軽く跳ねる。
    # 全パートに同じだけ掛かる(パートごとに変えると、ずれて聞こえるため)
    swing: float = 0.0
    # 古い書き方(手本の曲のため残す): True は space="hall" と同じ。新しい曲は space で書く。両方は書けない(validate_song で止める)
    hall: bool = False
    # 残響の種類(synth.REVERB_SPACES のキー)。plain = 一様に減る簡易リバーブ(電子音の曲に馴染む)/ hall = コンサートホール
    # (プリディレイ・初期反射・高い音ほど早く消える。生楽器の曲)/ dungeon = 石の地下室(早く密な反射・壁の間を往復する反響・暗い残響)。
    # None なら hall の値に従う
    space: str | None = None
    beats_per_bar: int = 4  # 1小節の拍の数。3 でワルツ(1小節 = 16分音符 12個)
    # 曲全体の音程をゆっくり揺らす深さ(セント)と速さ(Hz)。ぜんまいの弱った古いオルゴールの「よれ」。0 で揺らさない
    wow_cents: float = 0.0
    wow_rate: float = 0.5
    # 曲ごとの最終音量(dB)。書き出しは最大音量をそろえるので、音の密度が高い曲(戦闘曲など)ほど大きく聞こえる。その差をここで下げる
    gain_db: float = 0.0

    @property
    def steps_per_bar(self) -> int:
        return self.beats_per_bar * STEPS_PER_BEAT

    @property
    def space_name(self) -> str:
        if self.space is not None:
            return self.space
        return "hall" if self.hall else "plain"


def body_samples(song: Song) -> int:
    """余韻を除いた曲の本体の長さ(サンプル数)。ループ曲はちょうどこの長さで書き出される."""
    step_sec = 60.0 / song.bpm / STEPS_PER_BEAT
    total_steps = sum(s.bars for s in song.sections) * song.steps_per_bar
    return int(round(total_steps * step_sec * synth.SAMPLE_RATE))


# ---------------------------------------------------------------------------
# 描画
# ---------------------------------------------------------------------------

# 組み込みドラムの名前 → 1打ぶんの波形を作る関数。曲の頭で1回ずつ作って使い回す
_DRUM_GENERATORS: dict[str, Callable[[np.random.Generator], np.ndarray]] = {
    "kick": synth.drum_kick,
    "snare": synth.drum_snare,
    "hat": synth.drum_hat,
    "ohat": lambda rng: synth.drum_hat(rng, open_hat=True),
    "crash": synth.drum_crash,
    "tom": synth.drum_tom,
}
# 生のドラムセット。同じ波形をくり返すと機械の連打に聞こえるので、少しずつ違う打を LIVE_DRUM_TAKES 個作って順に使い、
# 弱い打は暗くする(band.soften_hit)
_LIVE_DRUM_GENERATORS: dict[str, Callable[[np.random.Generator], np.ndarray]] = {
    "live_kick": band.live_kick,
    "live_snare": band.live_snare,
    "live_rim": band.live_rim,
    "live_hat": band.live_hat,
    "live_hat_open": band.live_hat_open,
    "live_hat_pedal": band.live_hat_pedal,
    "live_ride": band.live_ride,
    "live_ride_bell": band.live_ride_bell,
    "live_crash": band.live_crash,
    "live_tom_high": band.live_tom_high,
    "live_tom_mid": band.live_tom_mid,
    "live_tom_low": band.live_tom_low,
}
LIVE_DRUM_TAKES = 4
DRUM_NAMES: tuple[str, ...] = (*_DRUM_GENERATORS, *_LIVE_DRUM_GENERATORS)

# 波形名 → 発振器。引数は (音色, 周波数の時系列, サンプル数, 初期位相, 乱数)。波形を増やすときはここに1行足す
_OSCILLATORS: dict[str, Callable[[Instrument, np.ndarray, int, float, np.random.Generator], np.ndarray]] = {
    "pulse": lambda inst, freq, n, phase0, rng: synth.osc_pulse(freq, n, inst.duty, phase0),
    "saw": lambda inst, freq, n, phase0, rng: synth.osc_saw(freq, n, phase0),
    # 3本のノコギリ波を少しずつずらして重ね、厚みを出す(各本の位相もずらす)
    "supersaw": lambda inst, freq, n, phase0, rng: sum(
        synth.osc_saw(freq * 2 ** (c / 1200), n, rng.uniform()) for c in (-inst.detune_cents, 0.0, inst.detune_cents)
    )
    / 2.0,
    "triangle": lambda inst, freq, n, phase0, rng: synth.osc_triangle(freq, n, phase0),
    "sine": lambda inst, freq, n, phase0, rng: synth.osc_sine(freq, n, phase0),
    "fm": lambda inst, freq, n, phase0, rng: synth.osc_fm(freq, n, inst.fm_ratio, inst.fm_index, inst.fm_index_decay),
    "additive": lambda inst, freq, n, phase0, rng: synth.osc_additive(freq, n, inst.harmonics, phase0),
    "pluck": lambda inst, freq, n, phase0, rng: synth.osc_pluck(freq, n, rng, inst.pluck_damping, inst.pluck_brightness),
    "piano": lambda inst, freq, n, phase0, rng: synth.osc_piano(freq, n, rng, inst.piano_decay, inst.piano_brightness),
    "bowed": lambda inst, freq, n, phase0, rng: synth.osc_bowed(freq, n, rng, inst.detune_cents, inst.bow_body),
    "mallet": lambda inst, freq, n, phase0, rng: synth.osc_mallet(freq, n, rng, inst.mallet, inst.mallet_decay, inst.mallet_brightness),
    "wind": lambda inst, freq, n, phase0, rng: synth.osc_wind(freq, n, rng, inst.wind, inst.breath),
    "brass": lambda inst, freq, n, phase0, rng: band.osc_brass(freq, n, rng, inst.brass, inst.brass_brightness, inst.detune_cents),
    "ebass": lambda inst, freq, n, phase0, rng: band.osc_ebass(freq, n, rng, inst.ebass_decay, inst.ebass_brightness),
}

# 残響の長さを固定する部屋(部屋の名前 → 秒)。ここに無い部屋は、残響を途中で切らないよう
# max(REVERB_LENGTH_SEC, Song.reverb_decay) にする。plain は元の作りのまま固定(手本の曲の音を変えないため)
_FIXED_REVERB_LENGTH_SEC: dict[str, float] = {"plain": REVERB_LENGTH_SEC}

# 音色の種類 → 組み込みのプリセットの名前を確かめる関数(未知の名前を描画の前に止める)
_PRESET_CHECKS: dict[str, Callable[[Instrument], object]] = {
    "mallet": lambda inst: synth.mallet_preset(inst.mallet),
    "wind": lambda inst: synth.wind_preset(inst.wind),
    "brass": lambda inst: band.brass_preset(inst.brass),
}


def _drum_source(bus_name: str, bus: Bus) -> str | SeDef:
    """ドラムのバスが鳴らす1打(組み込みの名前か SeDef)."""
    return bus.drum if bus.drum is not None else bus_name


def validate_song(song: Song) -> None:
    """描画の前に、定義の食い違いを止める.

    バスの無いパート・種類の合わないバスは描画で読み飛ばされ、エラーにならずに「そのパートだけ鳴らない」曲になるため。
    """
    if not 0.0 <= song.swing < STEPS_PER_BEAT / 2:
        # 2 以上だと裏の8分が次の拍の頭を追い越し、音の順番が入れ替わるため
        raise ValueError(f"[{song.name}] swing は 0 以上 {STEPS_PER_BEAT / 2} 未満にする(今は {song.swing})")
    if song.hall and song.space is not None:
        # 片方が黙って無視されるため。新しい曲は space だけで書く
        raise ValueError(f"[{song.name}] hall と space の両方がある。space だけで書く(hall=True は space=\"hall\" と同じ)")
    if song.space_name not in synth.REVERB_SPACES:
        raise ValueError(f"[{song.name}] 未知の残響 '{song.space_name}'(使えるのは {', '.join(synth.REVERB_SPACES)})")
    if song.beats_per_bar < 1:
        raise ValueError(f"[{song.name}] beats_per_bar は 1 以上にする(今は {song.beats_per_bar})")
    if song.wow_cents < 0.0 or (song.wow_cents and song.wow_rate <= 0.0):
        raise ValueError(f"[{song.name}] wow_cents は 0 以上、揺らすなら wow_rate は 0 より大きくする")
    for bus_name, bus in song.buses.items():
        where = f"[{song.name}] バス '{bus_name}'"
        if bus.instrument is not None and bus.drum is not None:
            raise ValueError(f"{where} に instrument と drum の両方がある。どちらか一方にする")
        if bus.instrument is not None and bus.instrument.wave not in _OSCILLATORS:
            raise ValueError(f"{where} の未知の波形 '{bus.instrument.wave}'(使えるのは {', '.join(_OSCILLATORS)})")
        if bus.instrument is not None and bus.instrument.wave in _PRESET_CHECKS:
            try:
                _PRESET_CHECKS[bus.instrument.wave](bus.instrument)
            except ValueError as e:
                raise ValueError(f"{where}: {e}") from e
        if bus.drive < 0.0:
            raise ValueError(f"{where} の drive は 0 以上にする(今は {bus.drive})")
        if bus.is_drum:
            source = _drum_source(bus_name, bus)
            if isinstance(source, SeDef):
                validate_se(source, f"{song.name}/{bus_name}")
                if source.echo_repeats:
                    raise ValueError(f"{where} の drum(SeDef)にエコーは付けられない(ドラムはモノラルで鳴らすため)")
                if any(l.pan_start or l.pan_end for l in source.layers):
                    raise ValueError(f"{where} の drum(SeDef)に pan_start/pan_end は付けられない(ドラムはモノラルで鳴らすため)")
            elif source not in DRUM_NAMES:
                raise ValueError(
                    f"{where} は組み込みに無いドラム '{source}'。Bus(drum=...) に組み込みの名前({', '.join(DRUM_NAMES)})か SeDef を渡す"
                )
    if any(bus.sidechain for bus in song.buses.values()):
        for name in song.sidechain_from:
            if name not in song.buses or not song.buses[name].is_drum:
                raise ValueError(f"[{song.name}] sidechain_from の '{name}' がドラムのバスに無い(sidechain を使うバスが下がらなくなる)")

    for section in song.sections:
        for chord in section.chords:
            try:
                parse_chord(chord)
            except ValueError as e:
                raise ValueError(f"[{song.name}/{section.name}] {e}") from e
        for part_name, part in section.parts.items():
            where = f"[{song.name}/{section.name}] パート '{part_name}'"
            if not isinstance(part, Part):
                kinds = " / ".join(kind.__name__ for kind in Part.__subclasses__())
                raise TypeError(f"{where} は {kinds} のどれかで書く(今は {type(part).__name__})")
            bus = song.buses.get(part_name)
            if bus is None:
                raise ValueError(f"{where} のバスが無い(buses: {', '.join(song.buses)})")
            if part.is_drum and not bus.is_drum:
                raise ValueError(f"{where} は Drums だが、バスに instrument がある。ドラムのバスは Bus() か Bus(drum=...)")
            if not part.is_drum and bus.is_drum:
                raise ValueError(f"{where} はドラムのバス。音程のあるパートのバスには Instrument を付ける")


class _Renderer:
    """Songを描画する。パートごとにモノラルで鳴らし、バス処理してからステレオで合成する.

    乱数はすべて「曲名+用途+パート名(+区間名)」から作る(synth.derive_rng)。パート・区間・ドラムを足し引きしても、
    ほかのパートの揺らぎ・位相は変わらない(全体の音量は最後の正規化で変わりうる)。
    """

    def __init__(self, song: Song, seed: int) -> None:
        validate_song(song)
        self._song = song
        self._seed = seed
        self._step_sec = 60.0 / song.bpm / STEPS_PER_BEAT
        self._body_len = body_samples(song)
        tail = LOOP_TAIL_SEC if song.loop else song.tail_sec
        self._buf_len = self._body_len + int(tail * synth.SAMPLE_RATE)

    def _rng(self, *keys: str) -> np.random.Generator:
        return synth.derive_rng(self._seed, self._song.name, *keys)

    # ---- 譜面 → ノートイベント ----

    def _collect_events(self) -> tuple[dict[str, list[_NoteEvent]], np.ndarray, np.ndarray]:
        events: dict[str, list[_NoteEvent]] = {}
        riser_buf = np.zeros(self._buf_len)
        gain_curve = np.ones(self._buf_len)
        bar_offset = 0
        seen: dict[str, int] = {}
        for section in self._song.sections:
            # 乱数は区間の順番ではなく「区間名+その名前の何回目か」で分ける。途中に区間を足しても、ほかの区間の揺らぎは変わらない
            seen[section.name] = seen.get(section.name, 0) + 1
            section_key = f"{section.name}#{seen[section.name]}"
            steps_per_bar = self._song.steps_per_bar
            sec_start = bar_offset * steps_per_bar * self._step_sec
            for part_name, part in section.parts.items():
                ctx = _PartContext(
                    f"{self._song.name}/{section.name}", section, sec_start, self._step_sec, self._rng("part", part_name, section_key),
                    self._song.swing, steps_per_bar,
                )
                events.setdefault(part_name, []).extend(part.events(ctx))
            a = int(sec_start * synth.SAMPLE_RATE)
            b = int((sec_start + section.bars * steps_per_bar * self._step_sec) * synth.SAMPLE_RATE)
            if section.riser:
                riser_buf[a:b] += synth.riser(b - a, self._rng("riser", section_key))
            if section.fade_in:
                gain_curve[a:b] = np.linspace(0.0, 1.0, b - a) ** FADE_IN_CURVE
            bar_offset += section.bars
        return events, riser_buf, gain_curve

    # ---- ノート → 波形 ----

    def _render_note(self, inst: Instrument, ev: _NoteEvent, rng: np.random.Generator) -> np.ndarray:
        inst = inst.at_velocity(ev.velocity)
        n_gate = max(int(ev.gate * synth.SAMPLE_RATE), 1)
        env = synth.adsr(n_gate, inst.attack, inst.decay, inst.sustain, inst.release)
        n = len(env)
        t = np.arange(n) / synth.SAMPLE_RATE
        pitch = np.full(n, ev.midi, dtype=np.float64)
        if inst.slide_from:
            pitch -= inst.slide_from * np.exp(-t / inst.slide_time)
        if inst.vibrato_depth:
            ramp = np.clip((t - inst.vibrato_delay) / VIBRATO_FADE_SEC, 0.0, 1.0)
            pitch += inst.vibrato_depth * ramp * np.sin(2.0 * np.pi * inst.vibrato_rate * t)
        freq = synth.midi_to_freq(pitch)
        wave = self._oscillate(inst, freq, n, rng)
        if inst.octave_layer:
            wave = wave + inst.octave_layer * self._oscillate(inst, freq * 2.0, n, rng)
        if inst.filter_env:
            wave = synth.glide_lowpass(wave, *inst.filter_env)
        if inst.tremolo_depth:
            env = env * (1.0 - inst.tremolo_depth * 0.5 * (1.0 - np.cos(2.0 * np.pi * inst.tremolo_rate * t)))
        return wave * env * ev.velocity * inst.volume

    @staticmethod
    def _oscillate(inst: Instrument, freq: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
        phase0 = rng.uniform()  # 毎回位相をずらし、和音や連打が機械的に揃いすぎないようにする
        return _OSCILLATORS[inst.wave](inst, freq, n, phase0, rng)

    def _drum_hits(self, bus_name: str, bus: Bus, velocities: list[float]) -> list[np.ndarray]:
        """ドラムの1打ごとの波形(強さを掛けた後)を、velocities と同じ並びで返す."""
        source = _drum_source(bus_name, bus)
        if isinstance(source, SeDef):
            # 最大音量 -1dBFS にそろえて返る。音量は Bus.gain で決める
            hit = render_se(source, self._seed, f"drum:{self._song.name}/{bus_name}")
            return [hit * vel for vel in velocities]
        if source in _DRUM_GENERATORS:
            hit = _DRUM_GENERATORS[source](self._rng("drum", bus_name))
            return [hit * vel for vel in velocities]
        takes = [_LIVE_DRUM_GENERATORS[source](self._rng("drum", bus_name, str(i))) for i in range(LIVE_DRUM_TAKES)]
        shaped: dict[tuple[int, float], np.ndarray] = {}
        hits = []
        for i, vel in enumerate(velocities):
            key = (i % LIVE_DRUM_TAKES, vel)
            if key not in shaped:
                shaped[key] = band.soften_hit(takes[key[0]], vel) * vel
            hits.append(shaped[key])
        return hits

    def _place(self, buf: np.ndarray, wave: np.ndarray, start_sec: float) -> None:
        a = int(round(start_sec * synth.SAMPLE_RATE))
        b = min(a + len(wave), len(buf))
        if a < b:
            buf[a:b] += wave[: b - a]

    def _sidechain_curve(self, depth: float, trigger_times: list[float]) -> np.ndarray:
        """きっかけのパートが鳴った位置で一瞬下がって戻る音量カーブ(いわゆるポンピング)."""
        curve = np.ones(self._buf_len)
        n = int(SIDECHAIN_WINDOW_SEC * synth.SAMPLE_RATE)
        t = np.arange(n) / synth.SAMPLE_RATE
        attack = np.clip(t / SIDECHAIN_ATTACK_SEC, 0.0, 1.0)  # 瞬時に下げるとプチッと鳴るため数msかけて下げる
        dip = 1.0 - depth * attack * np.exp(-t / SIDECHAIN_RELEASE_SEC)
        for kt in trigger_times:
            a = int(kt * synth.SAMPLE_RATE)
            b = min(a + n, self._buf_len)
            curve[a:b] = np.minimum(curve[a:b], dip[: b - a])
        return curve

    def render_mix(self) -> np.ndarray:
        """マスター処理前のミックスを返す."""
        events, riser_buf, gain_curve = self._collect_events()
        song = self._song
        trigger_times = [ev.start for name in song.sidechain_from for ev in events.get(name, [])]
        ir_length = _FIXED_REVERB_LENGTH_SEC.get(song.space_name, max(REVERB_LENGTH_SEC, song.reverb_decay))
        ir = synth.REVERB_SPACES[song.space_name](ir_length, song.reverb_decay, self._rng("reverb"))
        beat_sec = 60.0 / song.bpm
        dry = np.zeros((self._buf_len, 2))
        reverb_in = np.zeros((self._buf_len, 2))

        for part_name, bus in song.buses.items():
            part_events = events.get(part_name, [])
            if not part_events:
                continue
            mono = np.zeros(self._buf_len)
            if bus.is_drum:
                hits = self._drum_hits(part_name, bus, [ev.velocity for ev in part_events])
                for ev, hit in zip(part_events, hits):
                    self._place(mono, hit, ev.start)
            else:
                phase_rng = self._rng("phase", part_name)
                for ev in part_events:
                    self._place(mono, self._render_note(bus.instrument, ev, phase_rng), ev.start)
            if not mono.any():
                continue
            mono = synth.saturate(mono, bus.drive)
            mono *= bus.gain
            if bus.lowpass_hz:
                mono = synth.lowpass(mono, bus.lowpass_hz)
            if bus.highpass_hz:
                mono = synth.highpass(mono, bus.highpass_hz)
            if bus.sidechain:
                mono *= self._sidechain_curve(bus.sidechain, trigger_times)
            stereo = synth.pan(mono, bus.pan)
            if bus.delay_send:
                delay = synth.ping_pong_delay(
                    stereo.mean(axis=1), bus.delay_beats * beat_sec, bus.delay_feedback, DELAY_REPEATS, DELAY_DARKEN_HZ
                )
                stereo = stereo + bus.delay_send * delay
            dry += stereo
            reverb_in += stereo * bus.reverb_send

        if riser_buf.any():
            dry += synth.pan(riser_buf * RISER_LEVEL, 0.0)
        wet = synth.reverb(reverb_in, ir)[: self._buf_len]
        mix = (dry + wet) * gain_curve[:, None]

        if song.loop:
            # 末尾からはみ出した余韻を頭に重ね、ループの継ぎ目で音が途切れないようにする。
            # 本体が余韻(LOOP_TAIL_SEC)より短いループでも収まるよう、本体の長さごとに区切って何周でも重ねる
            tail = mix[self._body_len :]
            mix = mix[: self._body_len].copy()
            for start in range(0, len(tail), self._body_len):
                chunk = tail[start : start + self._body_len]
                mix[: len(chunk)] += chunk
        if song.wow_cents:
            # 折り返した後に掛ける。ループ曲は末尾から頭へ回り込んで読むので、継ぎ目で揺れが飛ばない
            mix = synth.wow(mix, song.wow_rate, song.wow_cents, song.loop)
        return mix


def render_song(song: Song, seed: int) -> np.ndarray:
    """Songをステレオ波形(shape=(n, 2), 値域-1〜1)に描画する."""
    return synth.master(_Renderer(song, seed).render_mix(), peak_db=synth.PEAK_DB + song.gain_db)


def validate_intro_loop(intro: Song, loop: Song) -> None:
    """イントロとループ本体の組を、描画の前に確かめる(それぞれの曲としての検査も含む)."""
    validate_song(intro)
    validate_song(loop)
    if intro.loop or intro.tail_sec != 0.0 or not loop.loop:
        raise ValueError(f"イントロ '{intro.name}' は loop=False, tail_sec=0.0、ループ本体 '{loop.name}' は loop=True にする")
    if intro.wow_cents or loop.wow_cents:
        # 揺れはファイルごとに頭から数えるので、イントロからループへ移る所で揺れの位相が飛ぶ
        raise ValueError(f"イントロ付きの曲 '{intro.name}' / '{loop.name}' には wow_cents を付けられない")
    if intro.gain_db != loop.gain_db:
        # 違う値だと、イントロからループへ移る所で音量が段になる
        raise ValueError(f"イントロ '{intro.name}' とループ本体 '{loop.name}' の gain_db は同じ値にする")


def render_intro_loop(intro: Song, loop: Song, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """イントロとループ本体を描画する.

    別々に正規化するとイントロとループで音量がずれるため、ループの最大音量を基準に両方を同じ倍率で仕上げる。
    イントロは小節ぴったりの長さで切る(Unity側でイントロの長さぶん後にループを予約再生するため)。
    """
    validate_intro_loop(intro, loop)
    intro_mix = _Renderer(intro, seed).render_mix()
    loop_mix = _Renderer(loop, seed).render_mix()  # 乱数は曲名ごとに分かれるので、同じシードでよい
    ref_peak = float(np.max(np.abs(loop_mix)))
    peak_db = synth.PEAK_DB + loop.gain_db
    return synth.master(intro_mix, peak_db, ref_peak), synth.master(loop_mix, peak_db, ref_peak)
