# OP6xT has no dedicated recovery partition. Reuse the GUI repacker.
AB_Install_Recovery() {
    [ "$1" = "0" ] || abort "Unexpected dedicated recovery partition."
    local tool="$EX_DIR/magiskboot"
    [ -f "$tool" ] || abort "Bundled magiskboot is missing."
    chmod 0755 "$tool" || abort "Cannot make magiskboot executable."
    [ -s "$EX_DIR/op6xt-fast-lzma" ] || abort "Bundled fast LZMA compressor is missing."
    chmod 0700 "$EX_DIR/op6xt-fast-lzma" || abort "Cannot make fast LZMA compressor executable."
    OP6XT_INSTALL_LOG=$(mktemp /tmp/op6xt-install.log.XXXXXX) ||
        abort "Cannot create installation log."
    ui_print "Preparing selected boot slots with their original first-stage files..."
    ui_print "- Detailed log: $OP6XT_INSTALL_LOG"
    # Stream only explicit status messages, retaining the complete diagnostic
    # log and the actual repacker exit status (not the pipeline reader status).
    local status_file rc line
    status_file=$(mktemp /tmp/op6xt-install.status.XXXXXX) ||
        abort "Cannot create installation status."
    (
        if /system/bin/sh "$EX_DIR/op6xt-repack.sh" image "$tool" "$EX_DIR/recovery.img" ""; then
            printf '0\n' > "$status_file"
        else
            rc=$?
            printf '%s\n' "$rc" > "$status_file"
        fi
    ) 2>&1 | while IFS= read -r line || [ -n "$line" ]; do
        printf '%s\n' "$line" >> "$OP6XT_INSTALL_LOG" || true
        case "$line" in
            'OP6xT progress: '*) ui_print "- ${line#OP6xT progress: }";;
            'OP6xT: recovery installed on '*) ;;
            'OP6xT: '*) ui_print "- ${line#OP6xT: }";;
        esac
    done
    rc=$(cat "$status_file")
    rm -f "$status_file"
    if [ "$rc" != 0 ]; then
        tail -n 40 "$OP6XT_INSTALL_LOG"
        abort "- Boot installation failed. See $OP6XT_INSTALL_LOG"
    fi
    local result
    result=$(grep -F 'OP6xT: recovery installed on ' "$OP6XT_INSTALL_LOG") ||
        abort "- Missing installation result. See $OP6XT_INSTALL_LOG"
    ui_print "- ${result#OP6xT: }"
}
