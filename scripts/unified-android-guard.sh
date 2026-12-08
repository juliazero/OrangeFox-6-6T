#!/system/bin/sh
# Shared Android-only checks. No persistent changes or OTA control commands.
android_bootctl() { /system/bin/bootctl "$@"; }
android_update_status() { /system/bin/timeout 3 /system/bin/update_engine_client --follow 2>&1 || true; }
guard_error() { echo "! OP6xT preflight: $*" >&2; return 1; }
ota_state() (
    status=$(android_update_status)
    states=$(printf '%s\n' "$status" | sed -n 's/.*onStatusUpdate([^()]* (\([0-9][0-9]*\)),.*/\1/p' | sort -u)
    case "$states" in
      0) echo idle;;
      6) echo post-ota;;
      *) guard_error "OTA state unavailable or not safe: ${states:-unknown}"; printf "%s\n" "$status" >&2; exit 1;;
    esac
)
# Output immutable installation plan: state:running-slot:target-slot.
# On classic two-slot A/B, status 6 means update_engine successfully
# activated the other slot. UPDATED_BUT_NOT_ACTIVE reports IDLE instead.
android_install_plan() (
    [ "$(getprop sys.boot_completed)" = 1 ] &&
        [ "$(getprop ro.bootmode)" != recovery ] || exit 1
    running=$(getprop ro.boot.slot_suffix)
    case "$running" in
      _a) index=0; other=1; inactive=_b;;
      _b) index=1; other=0; inactive=_a;;
      *) guard_error "invalid running slot"; exit 1;;
    esac
    [ "$(android_bootctl get-number-slots)" = 2 ] || { guard_error "cannot verify two-slot BootControl ($(id -Z 2>/dev/null))"; exit 1; }
    [ "$(android_bootctl get-current-slot)" = "$index" ] || { guard_error "running slot mismatch"; exit 1; }
    android_bootctl is-slot-marked-successful "$index" >/dev/null || { guard_error "running slot not marked successful"; exit 1; }
    state=$(ota_state) || exit 1
    case "$state" in
      idle) target=$running; target_index=$index;;
      post-ota) target=$inactive; target_index=$other;;
      *) exit 1;;
    esac
    # Newer BootControl must agree with update_engine. With older HALs
    # the pending successful OTA and bootability of the other slot are
    # the available evidence. Never alter the active slot ourselves.
    if next=$(android_bootctl get-active-boot-slot 2>/dev/null); then
        [ "$next" = "$target_index" ] || exit 1
    fi
    android_bootctl is-slot-bootable "$target_index" >/dev/null || { guard_error "target slot not bootable"; exit 1; }
    printf '%s:%s:%s\n' "$state" "$running" "$target"
)
android_plan_matches() (
    [ -n "$1" ] && [ "$(android_install_plan)" = "$1" ]
)
