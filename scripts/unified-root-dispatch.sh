# Shared one-shot Android entry for Magisk and module-manager callbacks.
op6xt_android_dispatch() (
    umask 077
    [ "$(id -u)" = 0 ] || exit 1
    [ "$(getprop sys.boot_completed)" = 1 ] || exit 1
    entry=$(mktemp -d /data/adb/orangefox-entry.XXXXXX) || exit 1
    trap 'rm -rf "$entry"' EXIT
    unzip -p "$1" op6xt-android-install.sh > "$entry/install.sh" && [ -s "$entry/install.sh" ] || exit 1
    # In a sourced customize.sh, forward every line through the manager's
    # documented ui_print. Direct boot-mode update-binary uses stdout.
    (
        if /system/bin/sh "$entry/install.sh" "$1"; then
            printf '0\n' > "$entry/status"
        else
            rc=$?
            printf '%s\n' "$rc" > "$entry/status"
        fi
    ) 2>&1 | while IFS= read -r line || [ -n "$line" ]; do
        if command -v ui_print >/dev/null 2>&1; then
            ui_print "$line"
        else
            printf '%s\n' "$line"
        fi
    done
    [ "$(cat "$entry/status" 2>/dev/null)" = 0 ]
)
