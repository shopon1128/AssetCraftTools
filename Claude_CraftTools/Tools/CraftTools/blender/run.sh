#!/bin/sh
# Blender を画面なしで動かす入口。過去の失敗への対策を、毎回同じ形で効かせるために1か所にまとめる:
#   --background         画面を出さない
#   --factory-startup    ユーザー設定を読まない。日本語 UI だと新しく作るデータ(ノードなど)の名前が翻訳され、
#                        名前で探すコードが壊れる(PandoraJack の LESSONS)
#   --python-exit-code 1 Python が例外を投げたら終了コード 1 にする。付けないと例外でも 0 で終わる(SOLDUSK の LESSONS)
#
# 使い方: sh Tools/CraftTools/blender/run.sh <スクリプト.py> [-- スクリプトの引数...]
# Blender の場所は環境変数 BLENDER で変えられる(既定は macOS の /Applications)。
set -eu

BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
if [ ! -x "$BLENDER" ]; then
    echo "[BLENDER-NG] Blender が見つからない: $BLENDER(環境変数 BLENDER で場所を指定できる)"
    exit 1
fi
if [ $# -lt 1 ]; then
    echo "使い方: sh $0 <スクリプト.py> [-- 引数...]"
    exit 1
fi

SCRIPT="$1"
shift
# Unity プロジェクトの Tools/ 以下に __pycache__ を散らかさない。入口のスクリプト以外(検査用の使い捨てなど)にも効かせるため、
# ここで渡す(Blender 3.4 は --python-use-system-env なしでもこの変数を読むことを確かめてある)
PYTHONDONTWRITEBYTECODE=1
export PYTHONDONTWRITEBYTECODE
exec "$BLENDER" --background --factory-startup --python-exit-code 1 --python "$SCRIPT" "$@"
