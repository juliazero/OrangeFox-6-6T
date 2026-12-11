#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source <(sed -n '/^preflight_slots() {$/,/^}$/p' unified-repack.sh)
prepare_slot() {
    case "$1" in _a) return "$a";; _b) return "$b";; *) return 99;; esac
}
n=0
check() {
    local slots=$1 active=$2 mode=$3 a=$4 b=$5 expected=$6
    if preflight_slots "$slots" "$active" "$mode"; then
        [[ "$expected" != reject && "$prepared_slots" == "$expected" ]]
    else
        [[ "$expected" == reject ]]
    fi
    n=$((n+1))
}
check "_a _b" _b 1 0 0 "_a _b"
check "_b _a" _a 1 0 0 "_b _a"
check "_a _b" _b 1 42 0 "_b"
check "_b _a" _a 1 0 42 "_a"
check "_a _b" _b 1 0 42 reject
check "_b _a" _a 1 42 0 reject
check "_a _b" _b 1 42 42 reject
check "_a _b" _b 1 1 0 reject
check "_a _b" _b 1 0 1 reject
check "_a _b" _b 0 42 0 reject
check "_b _a" _a 0 0 42 reject
check "_a" _b 0 0 0 "_a"
check "_a" _b 0 42 0 reject
check "_a" _b 1 0 0 reject
check "_a _b" _b 0 0 0 "_a _b"
echo "MANUAL_SLOT_POLICY_PASS $n cases"