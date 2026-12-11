#!/system/bin/sh
# One-shot Android installation. No mounts, OTA slot changes or reboots.
set -eu
umask 077
fail() { echo "! OP6xT: $*" >&2; exit 1; }
[ "$#" = 1 ] || fail "expected ZIP file"
zip=$1
[ -r "$zip" ] || fail "ZIP is not readable"
[ "$(id -u)" = 0 ] || fail "root is required"
[ "$(getprop sys.boot_completed)" = 1 ] && [ "$(getprop ro.bootmode)" != recovery ] ||
    fail "Android must be fully booted"
case "$(getprop ro.boot.project_name):$(getprop ro.boot.project_codename)" in
  17819:|17819:enchilada|:enchilada|18801:|18801:fajita|:fajita) ;;
  *) fail "unsupported OnePlus project identity";;
esac
[ "$(getprop ro.boot.flash.locked)" = 0 ] ||
    [ "$(getprop ro.boot.vbmeta.device_state)" = unlocked ] ||
    [ "$(getprop ro.boot.verifiedbootstate)" = orange ] ||
    fail "unlocked bootloader required"
slot=$(getprop ro.boot.slot_suffix)
case "$slot" in _a|_b) ;; *) fail "invalid boot slot";; esac
for part in recovery recovery_a recovery_b; do
    [ ! -b "/dev/block/by-name/$part" ] || fail "unexpected dedicated recovery partition"
done
# Boot slot and OTA status are checked after extracting the shared guard.
bb=
for candidate in "$(command -v busybox || true)" /data/adb/magisk/busybox /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox; do
    [ -n "$candidate" ] && [ -x "$candidate" ] || continue
    case "$candidate" in /*) ;; *) continue;; esac
    "$candidate" --list | grep -qx cpio || continue
    "$candidate" --list | grep -qx unzip || continue
    bb=$candidate
    break
done
[ -n "$bb" ] || fail "compatible root manager BusyBox unavailable"
[ -d /data/adb ] && [ ! -L /data/adb ] || fail "root data directory unavailable"
lock=/data/adb/orangefox-op6xt-install.lock
mkdir "$lock" || fail "another installation is active or was interrupted"
work=
cleanup() {
    [ -z "$work" ] || rm -rf "$work"
    rmdir "$lock" || true
}
trap cleanup EXIT
work=$(mktemp -d /data/adb/orangefox-install.XXXXXX) || fail "cannot create staging directory"
log=$(mktemp /data/adb/orangefox-install.log.XXXXXX) || fail "cannot create installation log"
echo "- Preparing installation"
echo "- Detailed log: $log"
quiet_run() {
    "$@" >> "$log" 2>&1 || { tail -n 40 "$log" >&2; return 1; }
}
quiet_run "$bb" unzip -oq "$zip" recovery.img magiskboot op6xt-repack.sh op6xt-android-guard.sh op6xt-fast-lzma -d "$work" || fail "ZIP extraction failed"
chmod 0700 "$work/magiskboot" "$work/op6xt-fast-lzma"
[ -s "$work/recovery.img" ] && [ -s "$work/op6xt-repack.sh" ] &&
    [ -s "$work/op6xt-android-guard.sh" ] && [ -s "$work/op6xt-fast-lzma" ] || fail "incomplete ZIP"
. "$work/op6xt-android-guard.sh"
plan=$(android_install_plan) || fail "OTA state or boot slot cannot be verified; install from recovery"
case "$plan" in
  idle:"$slot":"$slot") target=$slot;;
  post-ota:"$slot":_a|post-ota:"$slot":_b) target=${plan##*:}; [ "$target" != "$slot" ] || fail "invalid OTA target";;
  *) fail "invalid installation plan";;
esac
backups=/data/adb/orangefox-boot-backups
mkdir -p "$backups" || fail "cannot create backup root"
[ ! -L "$backups" ] || fail "invalid backup root"
chmod 0700 "$backups"
backup="$backups/$(date +%Y%m%d-%H%M%S)-${target#_}"
# Leave the official recovery add-ons available after an installation removes root.
quiet_run "$bb" unzip -oq "$zip" 'sdcard/Fox/FoxFiles/*.zip' -d "$work" || fail "cannot extract root add-ons"
media=/data/media/0
[ -d "$media" ] && [ ! -L "$media" ] || fail "unlock internal storage first"
for dir in "$media/Fox" "$media/Fox/FoxFiles"; do
    [ ! -L "$dir" ] || fail "invalid OrangeFox add-on directory"
    if [ ! -d "$dir" ]; then
        mkdir "$dir" && chown 1023:1023 "$dir" && chmod 0770 "$dir" ||
            fail "cannot prepare add-on directory"
        command -v restorecon >/dev/null && restorecon "$dir" >> "$log" 2>&1 || true
    fi
done
for name in Magisk.zip uninstall.zip APatch.zip APatch-uninstall.zip; do
    src="$work/sdcard/Fox/FoxFiles/$name"
    dst="$media/Fox/FoxFiles/$name"
    [ -s "$src" ] && [ ! -L "$dst" ] || fail "missing or invalid add-on: $name"
    tmp=$(mktemp "$media/Fox/FoxFiles/.orangefox-addon.XXXXXX") || fail "cannot stage add-on"
    if ! cp "$src" "$tmp" || ! cmp "$src" "$tmp" ||
       ! chown 1023:1023 "$tmp" || ! chmod 0660 "$tmp" ||
       ! mv -f "$tmp" "$dst"; then
        rm -f "$tmp"
        fail "cannot install add-on: $name"
    fi
    command -v restorecon >/dev/null && restorecon "$dst" >> "$log" 2>&1 || true
done
# Reject any change in OTA state, running slot or selected target.
android_plan_matches "$plan" || fail "OTA state or slot changed during preparation"
echo "- Original boot backup: $backup"
echo "- Recovery installation may remove existing root. Reboot to recovery first."
# Stream the same progress protocol as recovery ZIP and GUI. Preserve
# the child exit status separately from the reader and log every line.
status_file="$work/repack.status"
(
    if OP6XT_WORK_ROOT=/data/adb OP6XT_BUSYBOX="$bb" OP6XT_ANDROID_PLAN="$plan" \
        /system/bin/sh "$work/op6xt-repack.sh" image "$work/magiskboot" "$work/recovery.img" "$backup" "$target"; then
        printf '0\n' > "$status_file"
    else
        rc=$?
        printf '%s\n' "$rc" > "$status_file"
    fi
) 2>&1 | while IFS= read -r line || [ -n "$line" ]; do
    printf '%s\n' "$line" >> "$log"
    case "$line" in
        'OP6xT progress: '*) echo "- ${line#OP6xT progress: }";;
        'OP6xT: recovery installed on '*) ;;
        'OP6xT: '*) echo "- ${line#OP6xT: }";;
    esac
done
[ "$(cat "$status_file" 2>/dev/null)" = 0 ] || fail "recovery installation failed; see $log"
result=$(grep '^OP6xT: recovery installed on ' "$log") || fail "missing installation result; see $log"
echo "- ${result#OP6xT: }"
echo "- Reboot to recovery manually."
