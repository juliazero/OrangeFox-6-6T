# OP6xT has no dedicated recovery partition. Reuse the GUI repacker.
AB_Install_Recovery() {
    [ "$1" = "0" ] || abort "Unexpected dedicated recovery partition."
    local tool="$EX_DIR/magiskboot"
    [ -f "$tool" ] || abort "Bundled magiskboot is missing."
    chmod 0755 "$tool" || abort "Cannot make magiskboot executable."
    ui_print "- Preparing boot images for both slots ..."
    /system/bin/sh "$EX_DIR/op6xt-repack.sh" image "$tool" "$EX_DIR/recovery.img" "" ||
        abort "- OP6xT boot preflight or installation failed. See recovery log."
}
