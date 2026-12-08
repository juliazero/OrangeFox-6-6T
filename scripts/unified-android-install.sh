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
"$bb" unzip -o "$zip" recovery.img magiskboot op6xt-repack.sh op6xt-android-guard.sh -d "$work" || fail "ZIP extraction failed"
chmod 0700 "$work/magiskboot"
[ -s "$work/recovery.img" ] && [ -s "$work/op6xt-repack.sh" ] &&
    [ -s "$work/op6xt-android-guard.sh" ] || fail "incomplete ZIP"
. "$work/op6xt-android-guard.sh"
android_slot_idle "$slot" || fail "OTA state or boot slot cannot be verified; install from recovery"
backups=/data/adb/orangefox-boot-backups
mkdir -p "$backups" || fail "cannot create backup root"
[ ! -L "$backups" ] || fail "invalid backup root"
chmod 0700 "$backups"
backup="$backups/$(date +%Y%m%d-%H%M%S)-${slot#_}"
# Leave the official recovery add-ons available after an installation removes root.
"$bb" unzip -o "$zip" 'sdcard/Fox/FoxFiles/*.zip' -d "$work" || fail "cannot extract root add-ons"
media=/data/media/0
[ -d "$media" ] && [ ! -L "$media" ] || fail "unlock internal storage first"
for dir in "$media/Fox" "$media/Fox/FoxFiles"; do
    [ ! -L "$dir" ] || fail "invalid OrangeFox add-on directory"
    if [ ! -d "$dir" ]; then
        mkdir "$dir" && chown 1023:1023 "$dir" && chmod 0770 "$dir" ||
            fail "cannot prepare add-on directory"
        command -v restorecon >/dev/null && restorecon "$dir" || true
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
    command -v restorecon >/dev/null && restorecon "$dst" || true
done
# Recheck after extracting/copying files; update_engine must still be idle.
android_slot_idle "$slot" || fail "OTA state or slot changed during preparation"
echo "- Installing only the running ROM slot: $slot"
echo "- Original boot backup: $backup"
echo "- Recovery installation may remove existing root. Reboot to recovery first."
# Use the same verified image merge and rollback as the recovery ZIP.
OP6XT_WORK_ROOT=/data/adb OP6XT_BUSYBOX="$bb" /system/bin/sh "$work/op6xt-repack.sh"     image "$work/magiskboot" "$work/recovery.img" "$backup" "$slot" ||
    fail "recovery installation failed; check the log and backups"
echo "- OrangeFox installed and verified. Reboot to recovery manually."
