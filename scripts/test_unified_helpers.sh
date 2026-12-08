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
update_engine_client() { :; }
timeout() { printf '%s\n' "$MOCK_STATUS"; return 124; }
getprop() {
    case "$1" in
      sys.boot_completed) echo "$MOCK_BOOT";;
      ro.bootmode) echo "$MOCK_MODE";;
      ro.boot.slot_suffix) echo "$MOCK_SLOT";;
      *) return 1;;
    esac
}
bootctl() {
    case "$1" in
      get-current-slot) echo "$MOCK_CURRENT";;
      get-active-boot-slot) [ -n "$MOCK_NEXT" ] && echo "$MOCK_NEXT";;
      is-slot-marked-successful) [ "$MOCK_SUCCESS" = 1 ];;
      *) return 1;;
    esac
}
MOCK_BOOT=1 MOCK_MODE=normal MOCK_SLOT=_b MOCK_CURRENT=1 MOCK_NEXT=1 MOCK_SUCCESS=1
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_IDLE (0), 0)'
android_slot_idle _b
! android_slot_idle _a
MOCK_NEXT=0; ! android_slot_idle _b
MOCK_NEXT=''; android_slot_idle _b
MOCK_SUCCESS=0; ! android_slot_idle _b
MOCK_SUCCESS=1; MOCK_MODE=recovery; ! android_slot_idle _b
MOCK_MODE=normal; MOCK_BOOT=0; ! android_slot_idle _b
MOCK_BOOT=1
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_UPDATED_NEED_REBOOT (6), 1)'
! android_slot_idle _b
MOCK_STATUS='[INFO] onStatusUpdate(UPDATE_STATUS_IDLE (0), 0)
[INFO] onStatusUpdate(UPDATE_STATUS_DOWNLOADING (3), 0.1)'
! android_slot_idle _b
MOCK_STATUS='binder permission denied'
! android_slot_idle _b
echo 'Unified installer and FBE helper tests PASS'
