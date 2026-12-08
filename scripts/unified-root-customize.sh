SKIPUNZIP=1
# One-shot installation: module managers source this file in their installer shell.
[ "$BOOTMODE" = true ] || abort "Use the recovery installer in recovery."
[ -n "$ZIPFILE" ] || abort "Missing installer context."
op6xt_id=orangefox_op6xt_installer
op6xt_live=/data/adb/modules/$op6xt_id
op6xt_staged=/data/adb/modules_update/$op6xt_id
case "$MODPATH" in "$op6xt_live"|"$op6xt_staged") ;; *) abort "Unexpected installer directory.";; esac
for op6xt_dir in "$op6xt_live" "$op6xt_staged"; do
    [ ! -L "$op6xt_dir" ] || abort "Unexpected installer directory symlink."
done
op6xt_android_dispatch "$ZIPFILE" || abort "OrangeFox installation failed."
# Stop the sourced installer before it publishes runtime files.
cd / || exit 1
rm -rf "$op6xt_live" "$op6xt_staged" || abort "Recovery installed, but installer cleanup failed."
if [ "${KSU:-false}" = true ]; then
    # Some ksud versions copy module.prop after the shell exits. Keep only
    # inert metadata marked for removal; no boot scripts or payload.
    # Preserve the remove marker across the pending update on next boot.
    mkdir -p "$op6xt_live" "$op6xt_staged" ||
        abort "Recovery installed, but KernelSU cleanup failed."
    unzip -p "$ZIPFILE" module.prop > "$op6xt_staged/module.prop" &&
        [ -s "$op6xt_staged/module.prop" ] &&
        cp "$op6xt_staged/module.prop" "$op6xt_live/module.prop" &&
        touch "$op6xt_live/remove" "$op6xt_staged/remove" \
              "$op6xt_live/disable" "$op6xt_staged/disable" \
              "$op6xt_live/skip_mount" "$op6xt_staged/skip_mount" ||
        abort "Recovery installed, but KernelSU cleanup failed."
    ui_print "- KernelSU temporary entry marked for removal at reboot."
fi
ui_print "- Installation complete."
exit 0
