# OP6xT has no dedicated recovery partition. Reuse the GUI repacker.
AB_Install_Recovery() {
    [ "$1" = "0" ] || abort "Unexpected dedicated recovery partition."
    local tool="$EX_DIR/magiskboot"
    [ -f "$tool" ] || abort "Bundled magiskboot is missing."
    chmod 0755 "$tool" || abort "Cannot make magiskboot executable."
    OP6XT_INSTALL_LOG=$(mktemp /tmp/op6xt-install.log.XXXXXX) ||
        abort "Cannot create installation log."
    ui_print "- Backing up, repacking and verifying both boot slots ..."
    ui_print "- Detailed log: $OP6XT_INSTALL_LOG"
    if ! /system/bin/sh "$EX_DIR/op6xt-repack.sh" image "$tool" "$EX_DIR/recovery.img" "" > "$OP6XT_INSTALL_LOG" 2>&1; then
        tail -n 40 "$OP6XT_INSTALL_LOG"
        abort "- Boot installation failed. See $OP6XT_INSTALL_LOG"
    fi
    ui_print "- Recovery installed and verified on both slots."
}
