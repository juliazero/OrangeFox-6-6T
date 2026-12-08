SKIPUNZIP=1
# KernelSU/APatch use their own module installer; Magisk also supports this path.
[ "$BOOTMODE" = true ] || abort "Use the recovery installer in recovery."
[ -n "$ZIPFILE" ] && [ -n "$MODPATH" ] || abort "Missing installer context."
# Prepare an inert receipt before flashing; no system overlay or boot scripts.
unzip -o "$ZIPFILE" module.prop -d "$MODPATH" >&2 || abort "Cannot extract module metadata."
touch "$MODPATH/skip_mount" || abort "Cannot prepare installer receipt."
op6xt_android_dispatch "$ZIPFILE" || abort "OrangeFox installation failed."
ui_print "- Installer receipt has no runtime files and can be removed."
