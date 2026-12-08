# Shared one-shot Android entry for Magisk and module-manager callbacks.
op6xt_android_dispatch() (
    umask 077
    [ "$(id -u)" = 0 ] || exit 1
    [ "$(getprop sys.boot_completed)" = 1 ] || exit 1
    entry=$(mktemp /data/adb/orangefox-entry.XXXXXX) || exit 1
    trap 'rm -f "$entry"' EXIT
    unzip -p "$1" op6xt-android-install.sh > "$entry" && [ -s "$entry" ] || exit 1
    /system/bin/sh "$entry" "$1"
)
