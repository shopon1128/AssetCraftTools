"""プロジェクトの音の定義(sound_defs.py)を WAV に書き出し、読み直して検査する.

使い方(Unity プロジェクトのルートで):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py                # 全部書き出す
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py --only se_jump bgm_title
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py --list         # 定義されている名前の一覧
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py --defs <定義ファイル> --out <出力先>

定義ファイルには次の名前を置く(どれも省略できる):
    SE: dict[str, SeDef]                    → <out>/se/<名前>.wav
    SONGS: list[Song]                       → ループ曲は <out>/bgm/、ループしない曲(ジングル)は <out>/jingle/
    INTRO_LOOPS: list[tuple[Song, Song]]    → (イントロ, ループ本体) を <out>/bgm/ に2ファイル

定義ファイルは `from sound_api import ...` だけを使う。定義ファイルと同じフォルダのモジュールも import できる(音色を別ファイルに分けるとき用)。

最後に成功なら [SOUND-OK]、定義の誤り・検査の不合格なら [SOUND-NG] を出し、終了コード 1 で終わる。

依存: numpy, scipy(Tools/CraftTools/setup.sh で .venv に入る)
"""

from __future__ import annotations

import sys

# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない(定義ファイルの隣にもできてしまうため)。
# 以降の import より先に設定する必要がある
sys.dont_write_bytecode = True

import argparse  # noqa: E402
from collections.abc import Callable  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from pathlib import Path  # noqa: E402
from types import ModuleType  # noqa: E402

import numpy as np  # noqa: E402
from scipy.io import wavfile  # noqa: E402

import arranger  # noqa: E402
import sfx  # noqa: E402
import synth  # noqa: E402

# 共通の定型処理(common/)を使うため Tools/CraftTools を検索パスに足す。sound/ の同名モジュールより後ろにする
sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

from common.runner import CRAFT_DATA, SOUND_OUT, add_api_paths, load_module, run_main, write_and_confirm  # noqa: E402

add_api_paths("sound")

DEFAULT_DEFS = CRAFT_DATA / "sound_defs.py"
DEFAULT_OUT = SOUND_OUT
# 同じ譜面からは毎回同じ音が出るように固定(ノイズ・揺らぎの再現性)。
# 実際の乱数は、このシードと用途の名前(曲名・パート名など)から synth.derive_rng で用途ごとに作る
DEFAULT_SEED = 20261004
INT16_MAX = 32767
SILENCE_PEAK_DBFS = -60.0  # 最大音量がこれ未満なら「実質無音」とみなして検査で落とす

OK_MARKER = "[SOUND-OK]"  # 呼び出し側が成否を照合する印。文字化けしても照合できるよう ASCII にする
NG_MARKER = "[SOUND-NG]"


@dataclass(frozen=True)
class _Output:
    """書き出す1ファイル."""

    name: str
    folder: str
    expected_samples: int | None  # 長さが決まっているもの(ループ曲・イントロ・鳴らし続ける SE)だけ持つ


@dataclass(frozen=True)
class _Job:
    """1回の描画。イントロとループは音量をそろえるため一緒に描画し、2ファイルを書き出す."""

    outputs: tuple[_Output, ...]
    validate: Callable[[], None]  # 描画せずに定義の誤りだけを確かめる
    render: Callable[[int], tuple[np.ndarray, ...]]


def load_defs(path: Path) -> ModuleType:
    """定義ファイルを読み込む。sound_api と、定義ファイルと同じフォルダのモジュールを import できる状態で実行される."""
    return load_module(path, "Tools/CraftTools/templates/sound_defs.py")


def collect_jobs(defs: ModuleType) -> list[_Job]:
    """定義ファイルの SE・SONGS・INTRO_LOOPS から描画の一覧を作る."""
    jobs: list[_Job] = []
    for intro, loop in getattr(defs, "INTRO_LOOPS", []):
        jobs.append(
            _Job(
                (
                    _Output(intro.name, "bgm", arranger.body_samples(intro)),
                    _Output(loop.name, "bgm", arranger.body_samples(loop)),
                ),
                lambda intro=intro, loop=loop: arranger.validate_intro_loop(intro, loop),
                lambda seed, intro=intro, loop=loop: arranger.render_intro_loop(intro, loop, seed),
            )
        )
    for song in getattr(defs, "SONGS", []):
        output = _Output(song.name, "bgm", arranger.body_samples(song)) if song.loop else _Output(song.name, "jingle", None)
        jobs.append(
            _Job(
                (output,),
                lambda song=song: arranger.validate_song(song),
                lambda seed, song=song: (arranger.render_song(song, seed),),
            )
        )
    for name, se in getattr(defs, "SE", {}).items():
        jobs.append(
            _Job(
                (_Output(name, "se", sfx.loop_samples(se)),),
                lambda se=se, name=name: sfx.validate_se(se, name),
                lambda seed, se=se, name=name: (sfx.render_se(se, seed, name),),
            )
        )

    names = [o.name for job in jobs for o in job.outputs]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"名前が重複している: {', '.join(duplicates)}")
    return jobs


def write_wav(path: Path, data: np.ndarray) -> None:
    """-1〜1の波形を16bit WAVで保存する."""
    if not np.all(np.isfinite(data)):
        raise ValueError(f"{path.name}: 波形に NaN / inf が含まれる")
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(np.round(data * INT16_MAX), -INT16_MAX, INT16_MAX).astype(np.int16)
    write_and_confirm(path, lambda: wavfile.write(path, synth.SAMPLE_RATE, pcm))


def verify_wav(path: Path, output: _Output) -> tuple[str, list[str]]:
    """書き出したファイルを読み直して検査する。(要約の1行, 問題の一覧) を返す.

    描画した配列ではなくファイルそのものを見るのは、書き出しの段階で壊れた場合も捕まえるため。
    """
    problems: list[str] = []
    rate, pcm = wavfile.read(path)
    channels = 1 if pcm.ndim == 1 else pcm.shape[1]
    peak = int(np.max(np.abs(pcm.astype(np.int32)))) if len(pcm) else 0
    peak_dbfs = 20.0 * np.log10(peak / INT16_MAX) if peak else -np.inf
    if rate != synth.SAMPLE_RATE:
        problems.append(f"サンプリング周波数が {rate}")
    if pcm.dtype != np.int16:
        problems.append(f"形式が {pcm.dtype}")
    if len(pcm) == 0:
        problems.append("長さが 0")
    if peak_dbfs < SILENCE_PEAK_DBFS:
        problems.append(f"実質無音(最大 {peak_dbfs:.1f} dBFS)")
    if peak >= INT16_MAX:
        problems.append("音割れ(最大値に張り付いている。gain_db を下げる)")
    if output.expected_samples is not None and len(pcm) != output.expected_samples:
        problems.append(f"長さが {len(pcm)} サンプル(期待 {output.expected_samples}。ループの継ぎ目がずれる)")
    summary = f"{output.folder + '/' + path.name:34s} {len(pcm) / rate:6.2f}s  {'stereo' if channels == 2 else 'mono  '}  peak {peak_dbfs:6.1f} dBFS"
    return summary, problems


def build(defs_path: Path, out_dir: Path, seed: int, only: set[str] | None) -> tuple[bool, str]:
    """描画・書き出し・検査をする。すべて通れば True."""
    jobs = collect_jobs(load_defs(defs_path))
    if only is not None:
        known = {o.name for job in jobs for o in job.outputs}
        unknown = sorted(only - known)
        if unknown:
            raise ValueError(f"定義に無い名前: {', '.join(unknown)}(--list で一覧を確認)")
        jobs = [job for job in jobs if any(o.name in only for o in job.outputs)]

    # 書き出しは1ファイルずつなので、途中の定義の誤りで止まると新旧の音が混ざる。書き出す分を先に全部確かめる
    for job in jobs:
        job.validate()

    all_ok = True
    for job in jobs:
        waves = job.render(seed)
        for output, data in zip(job.outputs, waves):
            path = out_dir / output.folder / f"{output.name}.wav"
            write_wav(path, data)
            summary, problems = verify_wav(path, output)
            print(f"  {summary}  {'OK' if not problems else 'NG: ' + ' / '.join(problems)}")
            all_ok = all_ok and not problems
    return all_ok, f"{sum(len(j.outputs) for j in jobs)} files -> {out_dir}"


def main() -> tuple[bool, str]:
    parser = argparse.ArgumentParser(description="sound_defs.py の SE/BGM を WAV に書き出して検査する")
    parser.add_argument("--defs", type=Path, default=DEFAULT_DEFS, help="定義ファイル")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="出力先フォルダ")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="乱数シード")
    parser.add_argument("--only", nargs="+", default=None, help="書き出す名前(拡張子なし)")
    parser.add_argument("--list", action="store_true", help="定義されている名前を表示して終わる")
    args = parser.parse_args()

    if args.list:
        for job in collect_jobs(load_defs(args.defs)):
            for o in job.outputs:
                print(f"{o.folder}/{o.name}")
        return True, "listed"
    return build(args.defs, args.out, args.seed, set(args.only) if args.only else None)


if __name__ == "__main__":
    run_main(main, ok_marker=OK_MARKER, ng_marker=NG_MARKER)
