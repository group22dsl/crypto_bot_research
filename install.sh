#!/bin/sh
set -eu
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-cache-dir -r requirements.txt
.venv/bin/python -m pip check
rev=e827ebb422c4b5c402ca5115b887aee86e5ec1ac
if [ ! -e state/nfi ]; then
 git init state/nfi
 git -C state/nfi fetch --depth 1 https://github.com/iterativv/NostalgiaForInfinity "$rev"
 git -C state/nfi checkout --detach FETCH_HEAD
fi
test "$(git -C state/nfi rev-parse HEAD)" = "$rev"
