#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source <(sed -n '/^install_slot_policy() {$/,/^}$/p' unified-repack.sh)
n=0
check() {
    local expected=$1; shift
    local actual
    if actual=$(install_slot_policy "$@"); then
        [[ "$expected" != reject && "$actual" == "$expected" ]] || { echo "unexpected $actual for $*" >&2; exit 1; }
    else
        [[ "$expected" == reject ]] || { echo "unexpected rejection: $*" >&2; exit 1; }
    fi
    n=$((n+1))
}
for active in _a _b; do
    case "$active" in _a) other=_b;; _b) other=_a;; esac
    for mode in image install current manual-image; do
        check "$active" /tmp "$mode" "$active" '' '' ''
        check "$active" /tmp "$mode" "$active" '' /sdcard/backup ''
        check reject /tmp "$mode" "$active" "$active" '' ''
        check reject /tmp "$mode" "$active" '_a _b' '' ''
        check reject /tmp "$mode" "$active" '_b _a' '' ''
        if [[ "$mode" == current ]]; then
            check "$other" /tmp "$mode" "$active" "$other" '' ''
        else
            check reject /tmp "$mode" "$active" "$other" '' ''
        fi
    done
    check "$active" /data/adb image "$active" "$active" /data/adb/backup "idle:$active:$active"
    check "$other" /data/adb image "$active" "$other" /data/adb/backup "post-ota:$active:$other"
    check reject /data/adb image "$active" "$other" /data/adb/backup "idle:$active:$active"
    check reject /data/adb image "$active" "$active" /data/adb/backup "post-ota:$active:$other"
    check reject /data/adb image "$active" "$other" /data/adb/backup "post-ota:$other:$active"
    check reject /data/adb image "$active" "$active" '' "idle:$active:$active"
    check reject /data/adb image "$active" "$other" '' "post-ota:$active:$other"
    check reject /data/adb image "$active" "$active" /data/adb/backup ''
    check reject /data/adb image "$active" '_a _b' /data/adb/backup "idle:$active:$active"
    check reject /data/adb image "$active" '' /data/adb/backup "idle:$active:$active"
    check reject /data/adb current "$active" "$other" /data/adb/backup "post-ota:$active:$other"
    check reject /data/adb install "$active" "$active" /data/adb/backup "idle:$active:$active"
done
check reject /tmp current _c '' '' ''
check reject /tmp current _a _c '' ''
check reject /other image _a '' '' ''
echo "SINGLE_SLOT_POLICY_PASS $n cases"
