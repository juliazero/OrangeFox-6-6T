#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source <(sed -n '/^preflight_slots() {$/,/^}$/p' unified-repack.sh)
source <(sed -n '/^install_slot_policy() {$/,/^}$/p' unified-repack.sh)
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
# The policy is independent of the ramdisk source/method. GUI and ZIP
# have no selected slot; OTA passes its changed slots; root passes one slot.
for mode in image install current; do
    policy=$(install_slot_policy /tmp '' '')
    check "_a _b" _b "$policy" 42 0 "_b"
    check "_b _a" _a "$policy" 0 42 "_a"
    check "_a _b" _b "$policy" 0 42 reject
    check "_a _b" _b "$policy" 1 0 reject
done
for selected in _a _b '_a _b' '_b _a'; do
    [ "$(install_slot_policy /tmp "$selected" '')" = 0 ]
    check "$selected" _b 0 0 0 "$selected"
done
for selected in _a _b; do
    [ "$(install_slot_policy /data/adb "$selected" /data/adb/backup)" = 0 ]
    check "$selected" _b 0 0 0 "$selected"
    if install_slot_policy /data/adb "$selected" ''; then exit 1; fi
    n=$((n+1))
done
for selected in '' '_a _b' '_b _a' _c; do
    if install_slot_policy /data/adb "$selected" /data/adb/backup; then exit 1; fi
    n=$((n+1))
done
if install_slot_policy /other _a ''; then exit 1; fi; n=$((n+1))
echo "MANUAL_SLOT_POLICY_PASS $n cases"