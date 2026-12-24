#!/bin/sh
# CraftTools の Python 仮想環境(.venv)を作り、依存を入れる。
# .venv はマシン固有の絶対パスを含み、別の場所へコピーすると動かないため、
# コピー先のプロジェクトごとにこのスクリプトで作り直す。
#
# 使い方: sh Tools/CraftTools/setup.sh
set -eu

TOOLS_DIR=$(cd "$(dirname "$0")" && pwd)
VENV_DIR="$TOOLS_DIR/.venv"
PYTHON="${PYTHON:-python3}"

if [ ! -x "$VENV_DIR/bin/python" ]; then
    echo "仮想環境を作成: $VENV_DIR"
    "$PYTHON" -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/python" -m pip install --quiet --upgrade pip
"$VENV_DIR/bin/python" -m pip install --quiet -r "$TOOLS_DIR/requirements.txt"

# 入ったことを import で確かめる(pip の終了コードだけでは、別の Python に入った場合を見逃す)
"$VENV_DIR/bin/python" -c "import sys, numpy, scipy, PIL; print('[SETUP-OK] python', sys.version.split()[0], 'numpy', numpy.__version__, 'scipy', scipy.__version__, 'Pillow', PIL.__version__)"
