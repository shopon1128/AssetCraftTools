"""実例: HoutiDungeon(放置ダンジョン・見下ろし8方向)のパーティ4人の待機と、候補を見比べるページ(LINEUP).

出典: HoutiDungeon の Claude_CraftTools/Tools/CraftData(2026-12-24 移植)。
書き出す PNG はゲームに入っている絵と画素まで同じ(4枚とも一致を確認)。

書き方の手本:
    hd_body.py        体の比率(Figure)を値で持ち、ちび・3頭身・小柄を同じ関数で描く
    hd_parts.py       顔・髪・耳・かぶり物・服の部品(引数で形と色を差し替える)
    hd_gear.py        武器・盾・持ち物・まわりを回る光
    hd_cast_*.py      キャラごとの組み合わせ(1人 75〜95行。色・寸法・癖・組み立て)
    このファイル      役の表(PARTY)から、書き出すシートと見比べのページの両方を作る
    見比べのページは、確認用の出力先(--preview)の lineup.html。ブラウザで開く(CSS だけで再生する)

絵の方針(企画は「4人のキャラを育ててダンジョンを進む放置ゲーム」。世界観はファンタジーとだけ決まっている):
    8方向の見下ろしの疑似3D(手本 samples/magicdungeon と同じ rig3d)。見下ろしの角度 20°・光は左上の手前から。
    世界観は1つにそろえず、テーマの違うキャラを混ぜる(作者の判断。獣人・ゴシック・和・呪いの魔剣)。
    頭身・体の大きさもキャラの個性として混ぜてよい(ちび・3頭身・小柄)。
    4人とも体のまわりか持ち物に、光るもの・舞うもの(赤い気・紫の靄・狐火・桜の花びら)を持つ。
    コマは 44×76(足元 (22, 64))で4人共通。4人の待機が収まる大きさに詰めた(hd_body.py の CANVAS)。
    輪郭線は #1c1626 前後の黒紫。暗いダンジョンの床で埋もれないよう、キャラは明るめの色・光る小物で目を引く。
    行 = 向き(東から時計回りに E, SE, S, SW, W, NW, N, NE)、列 = コマ。

要る絵の一覧(役 → シートの名前 → 中身):
    近接アタッカー    Characters/CursedBladeGirl/idle   魔剣の少女
    タンク            Characters/CursedArmor/idle       呪いの甲冑
    遠距離アタッカー  Characters/FoxMystic/idle         狐の術師
    ヒーラー          Characters/Miko/idle              巫女
    どれも待機(12コマ・10fps・ループ)。呼吸で沈んでつぶれ、キャラごとの癖が付く
    役・見出し・説明は、このファイルのパーティの表(PARTY)に1か所で書く。
    描き方は hd_cast_sword.py(魔剣の少女)・hd_cast_gothic.py(甲冑)・hd_cast_beast.py(狐)・hd_cast_eastern.py(巫女)。
    共通部分は hd_body.py(体の比率・ポーズ・待機)、部品は hd_parts.py(体・顔・髪・服)と hd_gear.py(持ち物・光)。

決まったこと:
    2026-12-18 第1弾(世界観4案 × 4役)から 狐の術師(遠距離)・呪いの甲冑(タンク)・巫女(回復)を採用。近接は全案見送り。
    2026-12-19 狐の術師は開眼(水色の瞳)に決定。近接は第2弾(武器ばらばら5体)も見送り。
               第3弾(片手直剣か長剣の5体)から 魔剣の少女 を採用し、4人が決まった。
               見送った候補と、4人が使わない部品は、作者の了承を得て定義と書き出しを消した。
               コマを 80×80 から 44×76 に詰めて、Unity の Assets/Sprites/Generated へ書き出した。
"""

from __future__ import annotations

from dataclasses import dataclass

import hd_cast_beast as beast
import hd_cast_eastern as eastern
import hd_cast_gothic as gothic
import hd_cast_sword as sword
from hd_body import Character, idle_sheet, idle_sheet_name
from sprite_api import Lineup, LineupItem, LineupSection, Sheet


@dataclass(frozen=True)
class Member:
    """パーティの1人: 役・見出し・一言と、描く定義."""

    role: str
    title: str
    note: str
    character: Character


# 役の順(近接・タンク・遠距離・回復)に並べる。見比べのページもこの順
PARTY: tuple[Member, ...] = (
    Member("近接アタッカー", "魔剣の少女", "白い髪の小さな少女が、背丈ほどの黒い長剣を床に突き立てて握る。鍔の目玉が左右を見回してまばたきし、刃に赤い気がまとう", sword.CURSED),
    Member("タンク", "呪いの甲冑", "中身の無い鎧。兜が体から浮いて上下し、すき間から紫の靄。覗き穴の目がときどき消える。塔のような大盾", gothic.ARMOR),
    Member("遠距離アタッカー", "狐の術師", "大きな耳と先の白い太い尾、水色の丸い瞳。体のまわりを青白い狐火が3つ回り、奥を通るときは体の後ろに隠れる", beast.FOX),
    Member("ヒーラー", "巫女", "長い黒髪を白い紙で結び、白衣に緋袴。御幣を左右に振り、桜の花びらが舞い落ちる", eastern.MIKO),
)

SHEETS: list[Sheet] = [idle_sheet(m.character) for m in PARTY]


def _items() -> tuple[LineupItem, ...]:
    return tuple(LineupItem(idle_sheet_name(m.character), m.title, m.note, (m.role,)) for m in PARTY)


LINEUP = Lineup(
    title="HoutiDungeon キャラ(決定の4人)",
    lead="決まった4人の待機です。各カードは8方向を方位の位置に置き、中央は向きを1周ずつ回して見せます。下は4人を同じ床に並べたところです(左から近接・タンク・遠距離・回復)。",
    sections=(
        LineupSection("4人", _items()),
        LineupSection("パーティ", _items(), together_row=1),
    ),
)
