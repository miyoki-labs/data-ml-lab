#!/usr/bin/env bash
# API キーの値が、リポジトリのファイルとログに何件含まれるかを数える（キーの値は表示しない）。
#   使い方: check-secret-leak.sh [--key-file F] [--root DIR] [LOG ...]
#           check-secret-leak.sh --selftest   # ダミーのキーを検出できるかの対照
#   終了コード: 0 漏れ0件（selftest は検出できた）／1 漏れあり（selftest は検出できなかった）／2 検査できない
set -uo pipefail

key_file=/run/secrets/jquants_env
root=/app
selftest=0
logs=()

while (($#)); do
  case "$1" in
    --key-file | --root)
      if (($# < 2)); then echo "$1 に値が無い" >&2; exit 2; fi
      if [[ $1 == --key-file ]]; then key_file=$2; else root=$2; fi
      shift 2
      ;;
    --selftest) selftest=1; shift ;;
    -*) echo "未知のオプション: $1" >&2; exit 2 ;;
    *) logs+=("$1"); shift ;;
  esac
done

workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT
pattern=$workdir/pattern

# キーの行がちょうど1行・値が空でないときだけ検査する（読めないまま「0件」で合格にしない）
load_key() {
  local count
  count=$(grep -c '^JQUANTS_API_KEY=' "$1" 2>/dev/null) || true
  if [[ $count != 1 ]]; then echo "キーを1つに特定できない（検査できない）" >&2; exit 2; fi
  local value
  value=$(sed -n 's/^JQUANTS_API_KEY=//p' "$1")
  # collector/fetch_one.py の read_key と同じ整え方（前後の空白、前後の引用符の順に落とす）。
  # ずれると、実際に使うキーと違う文字列を探して「0件」になる
  value=${value#"${value%%[![:space:]]*}"}
  value=${value%"${value##*[![:space:]]}"}
  while [[ $value == \"* ]]; do value=${value#\"}; done
  while [[ $value == *\" ]]; do value=${value%\"}; done
  if [[ -z ${value//[[:space:]]/} ]]; then echo "キーの値が空（検査できない）" >&2; exit 2; fi
  printf '%s\n' "$value" > "$pattern"
}

# 件数を出力する。grep の終了コードは 0=一致あり／1=一致なし／2以上=失敗。
# 失敗を捨てると、読めなかったファイルが「0件」に混ざる。
# -a が無いと、新しい grep はバイナリの中の一致を標準出力に出さない（件数に入らない）
count_in() {
  local status=0
  grep -rFoa -f "$pattern" --exclude-dir=.git -- "$@" | wc -l || status=$?
  if ((status > 1)); then echo "読めないファイルがある（検査できない）" >&2; return 2; fi
}

if ((selftest)); then
  echo 'JQUANTS_API_KEY=DUMMY-LEAK-CANARY-0001' > "$workdir/key"
  echo 'something printed DUMMY-LEAK-CANARY-0001 by mistake' > "$workdir/log"
  load_key "$workdir/key"
  found=$(count_in "$workdir/log") || exit 2
  if ((found >= 1)); then echo "対照: ダミーのキーを検出できた（${found}件）"; exit 0; fi
  echo "対照: ダミーのキーを検出できなかった" >&2
  exit 1
fi

for log in "${logs[@]}"; do
  if [[ ! -f $log ]]; then echo "ログが無い: $log" >&2; exit 2; fi
done
if [[ ! -d $root ]]; then echo "検査する場所が無い: $root" >&2; exit 2; fi

load_key "$key_file"
in_root=$(count_in "$root") || exit 2
in_logs=0
if ((${#logs[@]})); then in_logs=$(count_in "${logs[@]}") || exit 2; fi

echo "ファイル: ${in_root}件 ／ ログ: ${in_logs}件"
if ((in_root + in_logs > 0)); then exit 1; fi
exit 0
