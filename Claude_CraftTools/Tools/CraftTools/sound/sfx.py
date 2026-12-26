"""SE(効果音)の定義と描画.

SEは「レイヤー(単音)」の重ね合わせとして書く。各レイヤーは波形・音程の動き・減衰・フィルタを持つ。
定義(プロジェクトの sound_defs.py の SE)がデータ、render_se() がロジック。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

import synth

SE_REVERB_LENGTH_SEC = 1.2
SE_REVERB_DECAY_RATIO = 0.8  # 残響が -60dB まで減衰する時間(リバーブの長さに対する割合)
SE_TAIL_SILENCE_DB = -70.0  # これより小さくなった末尾は無音とみなして切り詰める(ファイルを短く保つ)
SE_HEAD_FADE_SAMPLES = 32  # 鳴り始めのプチッというノイズを防ぐ極短フェード(約0.7ms)
SE_TAIL_FADE_SEC = 0.005  # 切り詰めた末尾の段差を消すフェード


@dataclass(frozen=True)
class Layer:
    """SEを構成する1音."""

    wave: str  # _OSCILLATORS のキー(一覧と意味は references/se_recipes.md の1章)
    dur: float  # 秒
    gain: float = 1.0
    start: float = 0.0  # 鳴り始めの遅れ(秒)
    f0: float = 440.0  # 開始周波数
    f1: float | None = None  # 終了周波数(Noneなら一定)
    pitch_tau: float | None = None  # 指定時は f0→f1 へ指数で近づく(最初に一気に落ちる打撃感)
    pitch_exp: bool = False  # True なら f0→f1 を dur かけて等比で動かす(耳には一定の速さで滑る「ピュン」)。pitch_tau が優先
    steps: tuple[tuple[float, float], ...] = ()  # (時刻, 周波数) で音程を段階的に切り替える(ピコッという2音など)
    duty: float = 0.5
    attack: float = 0.001
    tau: float = 0.1  # 音量の減衰時定数(秒)
    lowpass_hz: float | None = None
    highpass_hz: float | None = None
    lowpass_sweep: tuple[float, float] | None = None  # (開始Hz, 終了Hz) フィルタを時間で動かす
    crush: int = 1  # ビットクラッシュ(レトロなザラつき)
    vibrato_rate: float = 0.0
    vibrato_depth: float = 0.0  # 半音単位
    gate_rate: float = 0.0  # 音量を矩形に断続させる速さ(Hz)。しびれの「ビリビリ」など
    gate_depth: float = 0.0  # 断続の深さ(0〜1)。切れている間の音量が 1-gate_depth になる
    # 終わりのこの秒数で音量を 0 まで滑らかに下げる。tau を長くして伸ばした音(サイレン・ホーン)を、dur で途切れさせずに消すため。
    # repr から外すのは、ノイズの乱数のキー(render_se の layer_key)を変えないため。
    # 外さないと、この項目を足しただけで既存の全 SE のノイズが変わり、release を調整するたびにノイズも変わってしまう
    release: float = field(default=0.0, repr=False)
    # 共鳴のピーク ((周波数, Q) または (周波数, Q, 音量), …)。ノイズを通すと木・プラスチック・金属の胴鳴りになる(synth.resonate)。
    # repr から外す理由は release と同じ
    resonators: tuple[tuple[float, ...], ...] = field(default=(), repr=False)
    # wave="pluck"(弦をはじく音)の1周ごとの減り方と、はじく強さ。意味は Instrument の同名の項目と同じ(synth.osc_pluck)
    pluck_damping: float = field(default=0.996, repr=False)
    pluck_brightness: float = field(default=0.6, repr=False)
    # 以下の項目もすべて repr から外す(理由は release と同じ。新しい項目を足すときも必ず repr=False にする)
    # wave="mallet" / "sparkle" の板の種類(組み込みの名前(synth.MALLET_PRESETS)か MalletPreset)と、上の響き・叩く音の強さ(0〜1)
    mallet: str | synth.MalletPreset = field(default="musicbox", repr=False)
    mallet_brightness: float = field(default=0.5, repr=False)
    # wave="wind" の吹く楽器(組み込みの名前(synth.WIND_PRESETS)か WindPreset)と、息の音の量の倍率
    wind: str | synth.WindPreset = field(default="ocarina", repr=False)
    breath: float = field(default=1.0, repr=False)
    # wave="sparkle" / "crackle" の1秒あたりの粒の数。sparkle は f0〜f1 の高さに散らし、1粒の余韻は grain_tau 秒
    density: float = field(default=30.0, repr=False)
    grain_tau: float = field(default=0.08, repr=False)
    # (開始Hz, 終了Hz, Q) 通す帯域の中心を時間で動かす。ノイズで風の「ヒュオォ」・炎の「ゴォッ」(synth.sweep_bandpass)
    bandpass_sweep: tuple[float, float, float] | None = field(default=None, repr=False)
    # ((時刻, 周波数), …) の点を滑らかにつなぐ音程の動き。上がって下がる「ぴゅい」・弾む「ぷにっ」など、
    # f0→f1 の1方向や steps の段差では書けない形。点の間は耳の感覚にそろえて(対数で)なめらかに動く
    glide: tuple[tuple[float, float], ...] = field(default=(), repr=False)
    # 0 より大きいと、ビブラートの深さがこの秒数で 1/e に減っていく(ばねの「ポヨヨン」)
    vibrato_decay: float = field(default=0.0, repr=False)
    # wave="fm" の変調の比・深さ・深さが 1/e に減る秒(synth.osc_fm)。整数でない比で鐘・金属・ガラスの「キィン」、
    # 深く速く減らすと電気の「バチッ」。意味は Instrument の同名の項目と同じ
    fm_ratio: float = field(default=1.0, repr=False)
    fm_index: float = field(default=0.0, repr=False)
    fm_index_decay: float = field(default=0.3, repr=False)
    # wave="additive" の倍音の音量(先頭から 1倍・2倍・3倍…)。オルガン・聖歌のような和らいだ持続音
    harmonics: tuple[float, ...] = field(default=(1.0,), repr=False)
    # wave="bowed"(弓で弾く弦)の合奏の音程のずれの幅(セント。0 でソロ)と胴の大きさ(チェロは 2.2)。意味は Instrument と同じ
    bow_ensemble_cents: float = field(default=0.0, repr=False)
    bow_body: float = field(default=1.0, repr=False)
    # この層だけの歪み(synth.saturate)と、左右の移動(-1=左 〜 1=右)。SeDef の drive は重ねた音の全体を潰すので、
    # 低い衝撃は素のまま残して、切る・潰す層だけを荒らしたいときに使う
    drive: float = field(default=0.0, repr=False)
    pan_start: float = field(default=0.0, repr=False)
    pan_end: float = field(default=0.0, repr=False)
    # 減衰を始めるまで、この秒数だけ音量を保つ。爆発の「ドゥーン」のように、押し続けてから引く音
    hold: float = field(default=0.0, repr=False)
    # 音量をばらばらに揺らす速さ(Hz)と深さ(0〜1)。爆発の「ゴロゴロ」・ジェットの噴流のうねりなど、規則正しく揺れると機械に聞こえる音に使う
    # (gate_* は規則正しい断続)
    wobble_rate: float = field(default=0.0, repr=False)
    wobble_depth: float = field(default=0.0, repr=False)


@dataclass(frozen=True)
class SeDef:
    """SE1つぶんの定義."""

    layers: tuple[Layer, ...]
    gain_db: float = 0.0  # 書き出し時の最大音量(連打されるSEは小さめにする)
    drive: float = 0.0  # 0より大きいと、重ねた音を tanh で歪ませる(被弾の「痛さ」・爆発の荒さ)
    reverb_send: float = 0.0
    echo_repeats: int = 0  # エコーの跳ね返り回数。1以上で左右に跳ねるエコーを付け、ステレオで書き出す
    echo_delay: float = 0.15  # エコーの間隔(秒)
    echo_feedback: float = 0.5  # 1回跳ね返るごとの音量倍率
    echo_darken_hz: float = 4500.0  # 跳ね返るたびにこの周波数のローパスを重ね、遠ざかるように暗くする
    # reverb_send の残響の種類(synth.REVERB_SPACES のキー)。plain = 一様に減る簡易リバーブ / hall / dungeon = 石の地下室 /
    # outdoor = 屋外(まばらに転がって返るこだま。爆発・砲声)
    space: str = "plain"
    # True なら、頭と尻が継ぎ目なくつながる音にする(エンジン・風など、鳴らし続ける音)。減衰せず、同じ大きさで鳴り続ける。
    # レイヤーの dur が1周の長さで、全レイヤーでそろえる。音程は1周に整数回入る高さへ丸める
    loop: bool = False
    notes: str = field(default="", compare=False)  # 用途のメモ


# 波形名 → 発振器。波形を増やすときはここに1行足す(_render_layer は触らない)
_OSCILLATORS: dict[str, Callable[[Layer, np.ndarray, int, np.random.Generator], np.ndarray]] = {
    "pulse": lambda layer, freq, n, rng: synth.osc_pulse(freq, n, layer.duty),
    "saw": lambda layer, freq, n, rng: synth.osc_saw(freq, n),
    "triangle": lambda layer, freq, n, rng: synth.osc_triangle(freq, n),
    "sine": lambda layer, freq, n, rng: synth.osc_sine(freq, n),
    "noise": lambda layer, freq, n, rng: synth.osc_noise(n, rng),
    "pluck": lambda layer, freq, n, rng: synth.osc_pluck(freq, n, rng, layer.pluck_damping, layer.pluck_brightness),
    # 板の自然な減衰は長めに取り、長さは Layer の tau で決める(SE の書き方をほかの波形とそろえるため)
    "mallet": lambda layer, freq, n, rng: synth.osc_mallet(freq, n, rng, layer.mallet, SE_MALLET_DECAY_SEC, layer.mallet_brightness),
    "wind": lambda layer, freq, n, rng: synth.osc_wind(freq, n, rng, layer.wind, layer.breath),
    "sparkle": lambda layer, freq, n, rng: synth.sparkle(
        n, rng, layer.f0, layer.f1 if layer.f1 is not None else layer.f0 * 2.0, layer.density, layer.grain_tau, layer.mallet
    ),
    "crackle": lambda layer, freq, n, rng: synth.crackle(n, rng, layer.density),
    "fm": lambda layer, freq, n, rng: synth.osc_fm(freq, n, layer.fm_ratio, layer.fm_index, layer.fm_index_decay),
    "additive": lambda layer, freq, n, rng: synth.osc_additive(freq, n, layer.harmonics),
    "bowed": lambda layer, freq, n, rng: synth.osc_bowed(freq, n, rng, layer.bow_ensemble_cents, layer.bow_body),
}
SE_MALLET_DECAY_SEC = 3.0

# 波形 → その波形では効かない項目。書いても黙って無視されるので、書いたら止める
# (mallet は音程を発音の瞬間で固定する。sparkle は f0〜f1 を高さの範囲として使い、音程の動きは無い。crackle は音程が無い)
_IGNORED_FIELDS: dict[str, tuple[str, ...]] = {
    "mallet": ("f1", "steps", "glide", "vibrato_depth"),
    "sparkle": ("steps", "glide", "pitch_tau", "pitch_exp", "vibrato_depth"),
    "crackle": ("f1", "steps", "glide", "pitch_tau", "pitch_exp", "vibrato_depth"),
}
# 波形 → 組み込みのプリセットの名前を確かめる関数(未知の名前を描画の前に止める)
_PRESET_CHECKS: dict[str, Callable[[Layer], object]] = {
    "mallet": lambda layer: synth.mallet_preset(layer.mallet),
    "sparkle": lambda layer: synth.mallet_preset(layer.mallet),
    "wind": lambda layer: synth.wind_preset(layer.wind),
}

# 残響の種類 → (長さ秒, 減衰秒)。作る関数は曲と同じ synth.REVERB_SPACES。SE は短いので曲より短い残響にする
SE_DUNGEON_REVERB_SEC = (1.8, 1.5)
SE_HALL_REVERB_SEC = (2.0, 1.6)
SE_OUTDOOR_REVERB_SEC = (3.2, 2.8)
_SE_SPACE_TIMES: dict[str, tuple[float, float]] = {
    "plain": (SE_REVERB_LENGTH_SEC, SE_REVERB_LENGTH_SEC * SE_REVERB_DECAY_RATIO),
    "hall": SE_HALL_REVERB_SEC,
    "dungeon": SE_DUNGEON_REVERB_SEC,
    "outdoor": SE_OUTDOOR_REVERB_SEC,
}

# 鳴らし続ける音(SeDef.loop)に使える波形。発音の瞬間に減衰が決まる波形(pluck・mallet など)は、つなげても継ぎ目が出る
_LOOP_WAVES = ("noise", "crackle", "pulse", "saw", "triangle", "sine", "additive")
# 時間で変わっていく項目。1周の頭と尻で値が違うので、鳴らし続ける音には使えない
_NOT_IN_LOOP = ("start", "f1", "steps", "glide", "lowpass_sweep", "bandpass_sweep", "vibrato_decay", "release", "hold")


def validate_se(se: SeDef, key: str) -> None:
    """描画の前に、定義の食い違いを止める(エラー文に SE 名を出す)."""
    if se.space not in _SE_SPACE_TIMES:
        raise ValueError(f"[{key}] 未知の残響 '{se.space}'(使えるのは {', '.join(_SE_SPACE_TIMES)})")
    for i, layer in enumerate(se.layers):
        where = f"[{key}] {i + 1} 番目のレイヤー({layer.wave})"
        if layer.wave not in _OSCILLATORS:
            raise ValueError(f"{where}: 未知の波形(使えるのは {', '.join(_OSCILLATORS)})")
        if layer.glide and (layer.steps or layer.f1 is not None):
            raise ValueError(f"{where}: glide と steps・f1 は一緒に書けない(音程の動きはどれか1つで書く)")
        if layer.glide and any(t1 <= t0 for (t0, _), (t1, _) in zip(layer.glide, layer.glide[1:])):
            raise ValueError(f"{where}: glide の時刻は小さい順に並べる")
        ignored = [name for name in _IGNORED_FIELDS.get(layer.wave, ()) if getattr(layer, name)]
        if ignored:
            raise ValueError(f"{where}: {', '.join(ignored)} は効かない。音ごとにレイヤーを分け、start でずらす")
        if layer.drive < 0.0:
            raise ValueError(f"{where}: drive は 0 以上にする")
        if not (-1.0 <= layer.pan_start <= 1.0 and -1.0 <= layer.pan_end <= 1.0):
            raise ValueError(f"{where}: pan_start/pan_end は -1〜1 にする")
        if layer.wave in _PRESET_CHECKS:
            try:
                _PRESET_CHECKS[layer.wave](layer)
            except ValueError as e:
                raise ValueError(f"{where}: {e}") from e
        if se.loop:
            if layer.wave not in _LOOP_WAVES:
                raise ValueError(f"{where}: 鳴らし続ける音(loop)には使えない波形(使えるのは {', '.join(_LOOP_WAVES)})")
            changing = [name for name in _NOT_IN_LOOP if getattr(layer, name)]
            if changing or layer.pan_start != layer.pan_end:
                raise ValueError(f"{where}: 鳴らし続ける音(loop)では、時間で変わる項目を使えない({', '.join(changing) or 'pan_start と pan_end'})")
            if layer.dur != se.layers[0].dur:
                raise ValueError(f"{where}: 鳴らし続ける音(loop)では、全レイヤーの dur をそろえる")
    if se.loop and (se.reverb_send or se.echo_repeats):
        raise ValueError(f"[{key}] 鳴らし続ける音(loop)には、残響・エコーを付けられない(余韻が継ぎ目で切れる)")


def loop_samples(se: SeDef) -> int | None:
    """鳴らし続ける音なら、1周の長さ(サンプル数)。それ以外は None."""
    return int(round(se.layers[0].dur * synth.SAMPLE_RATE)) if se.loop else None


LOOP_WARMUP_LAPS = 2  # フィルタの鳴り始めの揺れが消えるまで、先に回しておく周回数


def _in_loop(x: np.ndarray, process: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    """1周ぶんの波形を何周もつなげて process に通し、最後の1周を取り出す.

    フィルタは前の音の影響を引きずるので、1周だけに掛けると頭と尻がつながらない。何周も回した後なら、どの周も同じ形になる。
    """
    return process(np.tile(x, LOOP_WARMUP_LAPS + 1))[len(x) * LOOP_WARMUP_LAPS :]


def _render_loop_layer(layer: Layer, rng: np.random.Generator, n: int) -> np.ndarray:
    lap_hz = synth.SAMPLE_RATE / n  # 1周に1回の速さ。これの整数倍なら、頭と尻で位相がそろう

    def snap(hz: float) -> float:
        return max(round(hz / lap_hz), 1) * lap_hz

    t = np.arange(n) / synth.SAMPLE_RATE
    freq = np.full(n, snap(layer.f0))
    if layer.vibrato_depth:
        freq = freq * 2 ** (layer.vibrato_depth * np.sin(2 * np.pi * snap(layer.vibrato_rate) * t) / 12)
        # 揺らすと1周の合計が整数回からわずかにずれるので、合わせ直す
        freq *= round(np.sum(freq) / synth.SAMPLE_RATE) / (np.sum(freq) / synth.SAMPLE_RATE)
    x = _OSCILLATORS[layer.wave](layer, freq, n, rng)
    x = synth.bitcrush(x, layer.crush)

    def filters(laps: np.ndarray) -> np.ndarray:
        if layer.resonators:
            laps = synth.resonate(laps, layer.resonators)
        if layer.lowpass_hz:
            laps = synth.lowpass(laps, layer.lowpass_hz)
        if layer.highpass_hz:
            laps = synth.highpass(laps, layer.highpass_hz)
        return laps

    x = _in_loop(x, filters)
    if layer.gate_depth:
        x = x * np.where(np.sin(2 * np.pi * snap(layer.gate_rate) * t) >= 0.0, 1.0, 1.0 - layer.gate_depth)
    if layer.wobble_depth:
        x = x * _wobble(_in_loop(rng.standard_normal(n), lambda laps: synth.lowpass(laps, layer.wobble_rate)), layer.wobble_depth)
    return synth.saturate(x * layer.gain, layer.drive)


def _wobble(slow_noise: np.ndarray, depth: float) -> np.ndarray:
    """ゆっくりしたノイズを、音量の揺れ(1 を中心に、深さぶんだけ上下)に直す."""
    return np.clip(1.0 + depth * slow_noise / max(float(np.std(slow_noise)), 1e-9), 0.0, None)


def _render_loop(se: SeDef, seed: int, key: str) -> np.ndarray:
    n = loop_samples(se)
    stereo = any(l.pan_start for l in se.layers)
    buf = np.zeros((n, 2) if stereo else n)
    for i, layer in enumerate(se.layers):
        wave = _render_loop_layer(layer, synth.derive_rng(seed, key, "loop", str(i), layer.wave), n)
        buf += synth.pan(wave, layer.pan_start) if stereo else wave
    if se.drive:
        buf = np.tanh(se.drive * buf)
    peak = float(np.max(np.abs(buf)))
    if peak <= 0.0:
        raise ValueError("無音になった(全レイヤーの gain が 0)")
    return buf / peak * synth.db_to_gain(se.gain_db + synth.PEAK_DB)


def _glide_curve(points: tuple[tuple[float, float], ...], t: np.ndarray) -> np.ndarray:
    """(時刻, 周波数) の点を通る音程の時系列。点の間は対数の高さを余弦でなめらかにつなぐ(角が無いので「ぴゅい」が機械的に聞こえない).

    最初の点より前は最初の高さ、最後の点より後は最後の高さのまま。
    """
    times = np.array([p[0] for p in points])
    logs = np.log(np.array([p[1] for p in points]))
    if len(points) == 1:
        return np.full(len(t), np.exp(logs[0]))
    seg = np.clip(np.searchsorted(times, t, side="right") - 1, 0, len(points) - 2)
    span = times[seg + 1] - times[seg]
    u = np.clip((t - times[seg]) / span, 0.0, 1.0)
    smooth = 0.5 - 0.5 * np.cos(np.pi * u)
    return np.exp(logs[seg] + (logs[seg + 1] - logs[seg]) * smooth)


def _render_layer(layer: Layer, rng: np.random.Generator) -> np.ndarray:
    n = int(layer.dur * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE

    freq = np.full(n, layer.f0)
    if layer.glide:
        freq = _glide_curve(layer.glide, t)
    elif layer.steps:
        for step_t, step_f in layer.steps:
            freq[t >= step_t] = step_f
    elif layer.f1 is not None:
        if layer.pitch_tau:
            freq = layer.f1 + (layer.f0 - layer.f1) * np.exp(-t / layer.pitch_tau)
        elif layer.pitch_exp:
            freq = layer.f0 * (layer.f1 / layer.f0) ** (np.arange(n) / n)
        else:
            freq = np.linspace(layer.f0, layer.f1, n)
    if layer.vibrato_depth:
        depth = layer.vibrato_depth * np.exp(-t / layer.vibrato_decay) if layer.vibrato_decay else layer.vibrato_depth
        freq = freq * 2 ** (depth * np.sin(2 * np.pi * layer.vibrato_rate * t) / 12)

    x = _OSCILLATORS[layer.wave](layer, freq, n, rng)  # 波形名は validate_se で確かめてある

    x = synth.bitcrush(x, layer.crush)
    if layer.resonators:
        x = synth.resonate(x, layer.resonators)
    if layer.bandpass_sweep:
        x = synth.sweep_bandpass(x, *layer.bandpass_sweep)
    if layer.lowpass_sweep:
        x = synth.sweep_lowpass(x, *layer.lowpass_sweep)
    if layer.lowpass_hz:
        x = synth.lowpass(x, layer.lowpass_hz)
    if layer.highpass_hz:
        x = synth.highpass(x, layer.highpass_hz)
    env = synth.exp_decay(n, layer.tau, layer.attack)
    if layer.hold:
        held = min(int(layer.hold * synth.SAMPLE_RATE), n)
        env = np.concatenate([np.ones(held), np.exp(-t[: n - held] / max(layer.tau, 1e-4))])
        rise = min(max(int(layer.attack * synth.SAMPLE_RATE), 1), n)
        env[:rise] *= np.linspace(0.0, 1.0, rise)
    if layer.wobble_depth:
        env = env * _wobble(synth.lowpass(rng.standard_normal(n), layer.wobble_rate), layer.wobble_depth)
    if layer.gate_depth:
        env = env * np.where(np.sin(2 * np.pi * layer.gate_rate * t) >= 0.0, 1.0, 1.0 - layer.gate_depth)
    if layer.release:
        r = min(int(layer.release * synth.SAMPLE_RATE), n)
        # 余弦で下げる(直線より終わり際が自然に消える)
        env[n - r :] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, r)))
    return synth.saturate(x * env * layer.gain, layer.drive)


def render_se(se: SeDef, seed: int, key: str) -> np.ndarray:
    """SEを描画する。エコー付きならステレオ(shape=(n, 2))、それ以外はモノラル(shape=(n,)).

    key は乱数を分ける名前(SE 名、ドラムなら曲名とバス名)。別の SE 同士で同じノイズが重ならないようにする。
    """
    validate_se(se, key)
    if se.loop:
        return _render_loop(se, seed, key)
    ir_length, ir_decay = _SE_SPACE_TIMES[se.space]
    # 置く位置と長さを別々に切り捨てるので、合計も同じ計算で求める。int((start + dur) * rate) だと、
    # 浮動小数の誤差(0.06 * 44100 = 2645.999…)で1サンプル足りず、置くときに長さが合わなくなる
    length = max(int(l.start * synth.SAMPLE_RATE) + int(l.dur * synth.SAMPLE_RATE) for l in se.layers)
    length += int(se.echo_delay * se.echo_repeats * synth.SAMPLE_RATE)
    if se.reverb_send:
        length += int(ir_length * synth.SAMPLE_RATE)
    stereo = bool(se.echo_repeats) or any(l.pan_start or l.pan_end for l in se.layers)
    buf = np.zeros((length, 2) if stereo else length)
    seen: dict[str, int] = {}
    for layer in se.layers:
        # 乱数はレイヤーの中身で分ける(順番では分けない)。途中にレイヤーを足し引きしても、ほかのレイヤーのノイズは変わらない。
        # 中身がまったく同じレイヤーが複数あるときだけ、何個目かで区別する
        layer_key = repr(layer)
        seen[layer_key] = seen.get(layer_key, 0) + 1
        wave = _render_layer(layer, synth.derive_rng(seed, key, "layer", layer_key, str(seen[layer_key])))
        a = int(layer.start * synth.SAMPLE_RATE)
        if stereo:
            buf[a : a + len(wave)] += synth.pan_curve(wave, layer.pan_start, layer.pan_end)
        else:
            buf[a : a + len(wave)] += wave
    if se.drive:
        buf = np.tanh(se.drive * buf)
    # 以降は(サンプル数, チャンネル数)で扱う。モノラルは1チャンネル
    if se.echo_repeats:
        # 原音は中央(またはレイヤーの定位)、跳ね返りは左右交互。1回目の跳ね返りから echo_feedback 倍に下げる
        mono = buf.mean(axis=1) if buf.ndim == 2 else buf
        echo = synth.ping_pong_delay(mono, se.echo_delay, se.echo_feedback, se.echo_repeats, se.echo_darken_hz)
        dry = buf if buf.ndim == 2 else np.repeat(buf[:, None], 2, axis=1)
        out = dry + se.echo_feedback * echo
    else:
        out = buf if buf.ndim == 2 else buf[:, None]
    if se.reverb_send:
        ir = synth.REVERB_SPACES[se.space](ir_length, ir_decay, synth.derive_rng(seed, key, "reverb"))
        wet = synth.reverb(np.repeat(out, 2, axis=1) if out.shape[1] == 1 else out, ir)[:length, : out.shape[1]]
        out = out + se.reverb_send * wet
    peak = np.max(np.abs(out))
    if peak <= 0.0:
        # 0 で割ると全サンプルが NaN になり、WAV には無音として静かに書き出されてしまうため止める
        raise ValueError("無音になった(全レイヤーの gain が 0、または dur が短すぎる)")
    out = out / peak * synth.db_to_gain(se.gain_db + synth.PEAK_DB)
    # 鳴り始めのプチッというノイズを防ぐ極短フェードと、無音の末尾の切り詰め
    fade = min(SE_HEAD_FADE_SAMPLES, len(out))
    out[:fade] *= np.linspace(0.0, 1.0, fade)[:, None]
    loud = np.nonzero(np.max(np.abs(out), axis=1) > synth.db_to_gain(SE_TAIL_SILENCE_DB))[0]
    end = loud[-1] + 1 if len(loud) else len(out)
    out = out[:end]
    tail_fade = min(int(SE_TAIL_FADE_SEC * synth.SAMPLE_RATE), len(out))
    out[-tail_fade:] *= np.linspace(1.0, 0.0, tail_fade)[:, None]
    return out if out.shape[1] == 2 else out[:, 0]
