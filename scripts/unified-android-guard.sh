#!/system/bin/sh
# Shared Android-only checks. No persistent changes or OTA control commands.
ota_idle() {
    command -v update_engine_client >/dev/null && command -v timeout >/dev/null || return 1
    status=$(timeout 3 update_engine_client --follow 2>&1 || true)
    states=$(printf '%s\n' "$status" | sed -n 's/.*onStatusUpdate([^()]* (\([0-9][0-9]*\)),.*/\1/p')
    [ -n "$states" ] || return 1
    [ "$(printf '%s\n' "$states" | sort -u)" = 0 ]
}
android_slot_idle() (
    case "$1" in _a) index=0;; _b) index=1;; *) exit 1;; esac
    [ "$(getprop sys.boot_completed)" = 1 ] &&
        [ "$(getprop ro.bootmode)" != recovery ] &&
        [ "$(getprop ro.boot.slot_suffix)" = "$1" ] || exit 1
    current=$(bootctl get-current-slot 2>/dev/null) || exit 1
    [ "$current" = "$index" ] || exit 1
    # BootControl 1.0/1.1 cannot report the next boot slot.
    if next=$(bootctl get-active-boot-slot 2>/dev/null); then
        [ "$next" = "$index" ] || exit 1
    fi
    bootctl is-slot-marked-successful "$index" >/dev/null 2>&1 || exit 1
    ota_idle
)
