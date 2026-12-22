#!/usr/bin/env bash
# 2つのモデルの結果を、審査から判定まで全部自動で採点する（先に run_all.sh などで両方の結果を作っておく）
#   bash auto.sh <ラベル1> <ラベル2> [第4回のラベル1 第4回のラベル2]
# 審査役は JUDGES に「名前=strata-use に渡す名前」を空白区切りで書く。比べる2モデルを両方入れると、ひいきが打ち消し合う
#   JUDGES="glimmer-low=glimmer-gsq-rco-iq3_s-low gsq-q3k=qwen4-35b-a3b-gsq-rco-q3_k" bash auto.sh glimmer-low gsq-q3k
# 終わったら、始める前に動いていたモデルに戻す
set -uo pipefail
L1=${1:?ラベル1}; L2=${2:?ラベル2}
[ $# -eq 2 ] || [ $# -eq 4 ] || { echo "ラベルは2つか4つ"; exit 1; }
JUDGES=${JUDGES:?審査役を JUDGES に指定してください（このファイルの先頭に例があります）}
cd "$(dirname "$0")"

if ! node -e 'require("playwright")' 2>/dev/null; then
  echo "B2 の見た目の採点に使うブラウザを入れます（最初の1回だけ）"
  npm install --no-audit --no-fund && npx playwright install --with-deps chromium || echo "（入れられませんでした。B2 の見た目は判定不能になります）"
fi
shopt -s extglob
eval "$(bash -ic 'declare -f $(compgen -A function strata)' </dev/null 2>/dev/null)"
type strata-use >/dev/null 2>&1 || { echo "strata-use が見つかりません（~/.bashrc を確認）"; exit 1; }
sudo -v || exit 1
( while sleep 50; do sudo -n true || exit; done ) 2>/dev/null & KEEP=$!
trap 'kill $KEEP 2>/dev/null' EXIT

BEFORE=$(readlink ~/ai/strata-engine/terminal/run-current.sh 2>/dev/null | sed -E 's#.*/##; s/^run-//; s/\.sh$//')
for pair in $JUDGES; do
  NAME=${pair%%=*}; RUN=${pair#*=}
  echo "===== 審査役 $NAME（$RUN）"
  strata-use "$RUN" </dev/null || { echo "切り替えに失敗: $RUN"; continue; }
  python3 judge.py "$L1" "$L2" --judge "$NAME"
done
[ -n "$BEFORE" ] && strata-use "$BEFORE" </dev/null
echo "===== 採点（B2 はブラウザで動かすので数分かかります）"
if [ $# -eq 4 ]; then python3 grade_auto.py "$L1" "$L2" --round4 "$3" "$4"; else python3 grade_auto.py "$L1" "$L2"; fi
