"""実例: AirFun(空の島々を飛ぶ、おもちゃの飛行機のシューティング)の SE 92個(変奏を含む)・BGM 6曲・ジングル1つ.

出典: AirFun の Claude_CraftTools/Tools/CraftData(2026-12-26 取り込み。定義は全部そのまま)。
書き出す WAV はゲームに入っている音とバイトまで同じ。5つ目の曲の手本で、ほかの4つに無い次の書き方が分かる:
    曲: 金管の合奏(トランペット・トロンボーン・ホルン・チューバ)・エレキベース・生のドラムセット・
        奏法の印(' 短く切る / ~ つなげる / > 強く)・主題を2つ決めて全曲で使い回す作り方
    SE: 本物らしい銃声・爆発・ジェット(部品を重ねる作り方)・屋外の響き(space="outdoor")・
        継ぎ目なく鳴らし続ける音(エンジン・風・雨・滝)・連射と連打の変奏

中身は量が多いので2つに分けてある。曲は airfun_music.py、効果音は airfun_sfx.py。

**音色・曲をそのまま写さない。** 手本から借りるのは書き方だけ。楽器は、そのプロジェクトの「音の方針」で決める。

書き出し(動作確認):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py \
        --defs Tools/CraftTools/samples/airfun/sound_defs.py --out <一時フォルダ>

以下は AirFun での元の説明:

音の方針(作者と決めたもの):
    作風・ノリ: 空の冒険活劇。明るく前のめり。おもちゃのような見た目に合わせて分かりやすく、でも子供だましにはしない
    曲の楽器・ジャンル: トランペットとトロンボーンのメロディ + ドラムセット・エレキベース・弦の刻み(ブラス+バンド)。
        ホルン・チューバ・ティンパニ・ピチカート・グロッケンは彩り。電子音は使わない
    避けたい音: チップチューン、シンセのパッド、4つ打ち
    場面ごとの役割:
        タイトル   = 冒険の始まり。号砲のあと、行進の小太鼓に乗って主題が出てくる
        出撃準備   = 格納庫で気楽に。機体をいじりながらの鼻歌。何度も聞く場所なので押しつけない
        戦闘       = 疾走感。低い金管のリフで走り続け、サビで主題が開ける
        リザルト   = 着陸してひと息。撃墜された後でも、悲しませない
        4曲とも同じバンドの編成と、同じ主題(airfun_music.py の冒頭)でそろえる
    SE の素材感: 本格的。重い銃声・腹に響く爆発・ジェットの轟音。画面の操作も、格納庫のスイッチと工具の音にする
    ギャップ: 見た目がかわいい分、効果音だけ本物にして落差を狙う

要る音の一覧(出来事 → 名前 → 狙う音 → 鳴る頻度):
    機関銃・ガトリング・機関砲を撃つ → se_gun_machine / _gatling / _cannon → 重い銃声 → 1秒に10回・20回・2回
    敵の銃・爆撃機の砲台 → se_gun_enemy / _turret → 遠くの銃声(3D) → 数機ぶん重なる
    副武器の発射 → se_launch_missile / _rocket / _micro → 点火と噴射 → 数秒に1回。マイクロは最大4発同時
    弾の命中 → se_hit_bullet → 金属の「ガキン」 → 1秒に最大20回
    ミサイル等の着弾 → se_hit_missile / _micro → 小さい爆発
    敵の撃墜 → se_explosion_small(戦闘機・高速機)/ _large(爆撃機) → 屋外に響く爆発 → 数秒に1回
    自機の撃墜 → se_explosion_player → 一番大きい爆発 → 1回だけ
    自機の被弾・衝突 → se_player_hit / _crash → 操縦席の中の衝撃
    狙い始め・狙いが定まった・補充・空撃ち → se_lock_start / se_lock_on / se_reload / se_sub_empty → 操縦席の機械
    耐久が少ない → se_alarm → 鳴り続ける警報
    倍率が上がった → se_combo → 「チーン」。Unity 側で倍率ごとに高くする
    エンジンと風 → se_engine_player / se_wind / se_engine_enemy / se_engine_bomber → 鳴り続ける。速さで変える
    滝 → se_waterfall → 近くを飛ぶと聞こえる
    雲を突き抜ける → se_cloud_burst(3変奏) → 「ぼふっ」と風が抜ける → 数秒に1回
    画面の操作 → se_ui_move / _decide / _cancel / _sortie → スイッチと工具
    パーツを外す → se_ui_release(3変奏) → 空気が抜けて「カシュッ」。押した瞬間に鳴る → 続けて何度も
    パーツの装着 → se_ui_equip(3変奏) → 「ガッ」と差し込み「チャッ」と留まる。Unity 側で重いパーツほど低くする。
        「ガッ」は 0.045 秒、「チャッ」は 0.182 秒。動きを合わせてあるので、変えたら PlaneDisplay の PartSwap も直す → 続けて何度も
    画面の切り替え → se_ui_cloud_close(雲がわき上がる)/ _open(晴れる) → 風と綿のような雲 → 画面を移るたび
    撃墜マークを貼る → se_result_stamp → 「ダン、ダン」 → 0.08秒おき
    イベントの知らせ → se_event_notice(楽しい物。船の鐘)/ se_event_danger(手ごわい物。手回しの警報器) → 1分に1回
    イベントに成功 → jingle_success → 金管の「パパラパーン」 → 1分に1回
    大嵐 → se_rain(鳴り続ける)/ se_gust(突風、2変奏)/ se_thunder_charge(落ちる場所に電気がたまる。1.2秒)/ se_thunder(3変奏)/
        se_event_clear(晴れて虹が架かる) → 雷は1〜2秒おき
    雲海の上昇 → se_cloud_shock(2変奏) → 沈んでしびれる「バチバチッ」 → 0.6秒おき
    流星群 → se_meteor_fire(鳴り続ける)/ se_meteor_blast(2変奏) → 燃える「ゴォォ」と、岩が砕ける爆発 → 0.6秒おき
    風の道 → se_wind_ride → 気流に吸い込まれる「シュオォッ」 → 乗るたび
    金の輸送機 → se_coin(2変奏) → 「チャリチャリン」 → 傷つけるたび
    空中戦艦 → se_ship_horn → 空じゅうに響く汽笛 → 現れたときに1回
    リングレース → se_ring_pass → 「シュッ、キィン」。Unity 側で、続けてくぐるほどドレミと高くする
    補給の気球 → se_supply_get → 「カチカチカチ、ガチャン」と明るい鐘
    風船まつり → se_balloon_pop(3変奏) → 「パンッ」。Unity 側で、続けて割るほど半音ずつ高くする → 1秒に数回
    空クジラ → se_whale_song(2変奏)/ se_whale_bounce(2変奏) → ゆったりした歌と、弾む「ぼよぉん」 → 9秒おき

イベントで替わる曲:
    エース来襲・空中戦艦 = bgm_ace。決闘を思わせるスペイン風。いつもの戦闘と一聴で違うと分かる
    風船まつり = bgm_festival。チューバの「ブン、チャ」で跳ねるお祭り
    ほかのイベントは、戦闘の曲のまま(1分おきに曲が切れると、落ち着かない)
"""

from __future__ import annotations

from airfun_music import SONGS  # noqa: F401  build.py が読む
from airfun_sfx import SE  # noqa: F401
from sound_api import Song

INTRO_LOOPS: list[tuple[Song, Song]] = []
