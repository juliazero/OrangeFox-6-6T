# OP6xT has no dedicated recovery partition. Reuse the GUI repacker.
AB_Install_Recovery() {
    [ "$1" = "0" ] || abort "Unexpected dedicated recovery partition."
    local tool="$EX_DIR/magiskboot"
    [ -f "$tool" ] || abort "Bundled magiskboot is missing."
    chmod 0755 "$tool" || abort "Cannot make magiskboot executable."
    OP6XT_INSTALL_LOG=$(mktemp /tmp/op6xt-install.log.XXXXXX) ||
        abort "Cannot create installation log."
    ui_print "- Checking both boot slots and preparing compatible images ..."
    ui_print "- Detailed log: $OP6XT_INSTALL_LOG"
    if ! /system/bin/sh "$EX_DIR/op6xt-repack.sh" manual-image "$tool" "$EX_DIR/recovery.img" "" > "$OP6XT_INSTALL_LOG" 2>&1; then
        tail -n 40 "$OP6XT_INSTALL_LOG"
        abort "- Boot installation failed. See $OP6XT_INSTALL_LOG"
    fi
    warning=$(grep -F 'OP6xT: skipping incompatible inactive slot' "$OP6XT_INSTALL_LOG" || true)
    [ -z "$warning" ] || ui_print "- $warning"
    result=$(grep -F 'OP6xT: recovery installed on ' "$OP6XT_INSTALL_LOG") ||
        abort "- Missing installation result. See $OP6XT_INSTALL_LOG"
    ui_print "- $result"
}
