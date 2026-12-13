#!/bin/bash
# Host-only regression tests. All Android state is mocked; no writes to devices.
set -Eeuo pipefail
cd "$(dirname "$0")"
for f in unified-{android-install,android-guard,root-customize,root-dispatch,install-slots,repack,fstab,ota-fbe-check,fbe-common}.sh; do
    bash -n "$f"
done
source unified-fbe-common.sh
for pair in 'ice=v1' 'ice:aes-256-cts=v1' 'aes-256-xts:aes-256-cts:v1=v1' 'aes-256-xts:aes-256-cts:v2=v2' 'aes-256-xts:aes-256-cts:v2+inlinecrypt_optimized=v2' 'aes-256-xts:aes-256-cts=unknown' '=unknown'; do
    test "$(fbe_version "${pair%=*}")" = "${pair##*=}"
done
source unified-android-guard.sh
android_update_status() { printf '%s\n' "$MOCK_STATUS"; }
getprop() {
    case "$1" in
      sys.boot_completed) echo "$MOCK_BOOT";;
      ro.bootmode) echo "$MOCK_MODE";;
      ro.boot.slot_suffix) echo "$MOCK_SLOT";;
      *) return 1;;
    esac
}
android_bootctl() {
    case "$1" in
      get-number-slots) echo "$MOCK_COUNT";;
      get-current-slot) echo "$MOCK_CURRENT";;
      get-active-boot-slot) [ -n "$MOCK_NEXT" ] && echo "$MOCK_NEXT";;
      is-slot-marked-successful) [ "$MOCK_SUCCESS" = 1 ];;
      is-slot-bootable) [ "$2" != "$MOCK_UNBOOTABLE" ];;
      *) return 1;;
    esac
}
expect_plan() {
    [ "$(android_install_plan)" = "$1" ]
    android_plan_matches "$1"
}
reject_plan() {
    if android_install_plan; then
        echo 'Unexpected installation plan' >&2
        exit 1
    fi
}
MOCK_BOOT=1 MOCK_MODE=normal MOCK_SLOT=_b MOCK_CURRENT=1 MOCK_NEXT=1 MOCK_SUCCESS=1 MOCK_COUNT=2 MOCK_UNBOOTABLE=''
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_IDLE (0), 0)'
expect_plan idle:_b:_b
MOCK_NEXT=0; reject_plan
MOCK_NEXT=''; expect_plan idle:_b:_b
MOCK_SUCCESS=0; reject_plan
MOCK_SUCCESS=1; MOCK_MODE=recovery; reject_plan
MOCK_MODE=normal; MOCK_BOOT=0; reject_plan
MOCK_BOOT=1; MOCK_COUNT=3; reject_plan
MOCK_COUNT=2
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_UPDATED_NEED_REBOOT (6), 1)'
MOCK_NEXT=0; expect_plan post-ota:_b:_a
! android_plan_matches idle:_b:_b
MOCK_NEXT=1; reject_plan
MOCK_NEXT=''; expect_plan post-ota:_b:_a
MOCK_UNBOOTABLE=0; reject_plan
MOCK_UNBOOTABLE=''
MOCK_SLOT=_a; MOCK_CURRENT=0; MOCK_NEXT=1
expect_plan post-ota:_a:_b
! android_plan_matches post-ota:_b:_a
MOCK_NEXT=0; reject_plan
MOCK_NEXT=''; expect_plan post-ota:_a:_b
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_IDLE (0), 0)'
expect_plan idle:_a:_a
! android_plan_matches post-ota:_a:_b
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_IDLE (0), 0)
[INFO] onStatusUpdate(UPDATE_STATUS_DOWNLOADING (3), 0.1)'
reject_plan
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_FINALIZING (5), 1)'
reject_plan
MOCK_STATUS='binder permission denied'
reject_plan
# Exercise the exact sourced callback, without root managers or block devices.
callback_tmp=$(mktemp -d)
trap 'rm -rf "$callback_tmp"' EXIT
sed "s|/data/adb/|$callback_tmp/|g" unified-root-customize.sh > "$callback_tmp/customize.sh"
callback_id=orangefox_op6xt_installer
callback_live="$callback_tmp/modules/$callback_id"
callback_staged="$callback_tmp/modules_update/$callback_id"
for manager in magisk apatch ksu; do
    mkdir -p "$callback_live" "$callback_staged" "$callback_tmp/modules/unrelated"
    echo keep > "$callback_tmp/modules/unrelated/marker"
    touch "$callback_staged/payload"
    (
        export BOOTMODE=true ZIPFILE="$callback_tmp/mock.zip" MODPATH="$callback_staged"
        unset KSU
        [ "$manager" != ksu ] || export KSU=true
        abort() { echo "$*" >&2; exit 1; }
        ui_print() { echo "$*"; }
        unzip() { printf 'id=%s\nname=Probe\n' "$callback_id"; }
        op6xt_android_dispatch() { [ "$1" = "$ZIPFILE" ]; }
        source "$callback_tmp/customize.sh"
        exit 97 # A successful callback must stop before shell publication.
    )
    test -f "$callback_tmp/modules/unrelated/marker"
    if [ "$manager" = ksu ]; then
        # Model ksud's metadata publication after the sourced shell returns.
        cp "$callback_staged/module.prop" "$callback_live/module.prop"
        touch "$callback_live/update"
        for d in "$callback_live" "$callback_staged"; do
            test -f "$d/module.prop"
            test -f "$d/remove"
            test -f "$d/disable"
            test -f "$d/skip_mount"
            test ! -e "$d/payload"
            test -z "$(find "$d" -type f ! -name module.prop ! -name remove ! -name disable ! -name skip_mount ! -name update)"
        done
        # Model the next boot: staged module takes precedence, then is removed.
        rm -rf "$callback_live"
        mv "$callback_staged" "$callback_live"
        test -f "$callback_live/remove"
        rm -rf "$callback_live"
    else
        test ! -e "$callback_live"
        test ! -e "$callback_staged"
    fi
done
mkdir -p "$callback_staged"
touch "$callback_staged/payload"
if (
    export BOOTMODE=true ZIPFILE=mock.zip MODPATH="$callback_staged"
    abort() { exit 1; }
    op6xt_android_dispatch() { return 1; }
    source "$callback_tmp/customize.sh"
); then
    echo "Callback accepted failed installation" >&2
    exit 1
fi
test -f "$callback_staged/payload"
rm -rf "$callback_tmp"
trap - EXIT
echo 'Root-manager callback compatibility tests PASS'
python3 test_shared_addon_permissions.py
bash test_manual_slot_policy.sh
bash test_root_live_output.sh
bash test_lineage_repack.sh
bash test_installer_progress.sh
bash test_kernel_lzma.sh
echo 'Unified installer and FBE helper tests PASS'
