"""定義ファイル(sound_defs.py)が import してよい名前の一覧.

定義ファイルは `from sound_api import ...` だけを使い、arranger・sfx・synth を直接 import しない。
ツールの更新で中のファイルを分けたり名前を変えたりしても、各プロジェクトの定義ファイルを直さずに済むようにするため。
ここに載せた名前を消す・意味を変えるときは、利用者のデータを壊す変更として扱う。
"""

from arranger import BAR, Arp, Bass, Bus, Comp, Drums, Instrument, Melody, Pad, Section, Song, last_bar, once, shift_octave
from band import BrassPreset
from sfx import Layer, SeDef
from synth import MalletPreset, WindPreset

__all__ = [
    # 曲
    "Song", "Section", "Bus", "Instrument",
    # パートの種類
    "Melody", "Bass", "Arp", "Comp", "Pad", "Drums",
    # 譜面の補助
    "BAR", "once", "last_bar", "shift_octave",
    # SE(ドラムの1打にも使える)
    "SeDef", "Layer",
    # 自作の音色(組み込みの名前に無い板・吹く楽器・金管を、本体を直さずに作る)
    "MalletPreset", "WindPreset", "BrassPreset",
]
