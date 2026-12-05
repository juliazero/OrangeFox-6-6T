# ZIP and GUI share one preflight/merge/write implementation.
    case "$tool" in /*) ;; *) tool="$(pwd)/$tool";; esac
    ui_print "- Preparing boot images for both slots ..."
    /system/bin/sh "$EX_DIR/op6xt-repack.sh" install "$tool" "$(pwd)/ramdisk-ofrp.cpio" ||
        abort "- OP6xT boot preflight or installation failed. See recovery log."
