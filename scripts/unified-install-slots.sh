# Preflight both slots before any write. Preserve their existing kernels and DTB.
    active=$($GETPROP ro.boot.slot_suffix)
    case "$active" in
      _a) order="_b _a" ;;
      _b) order="_a _b" ;;
      *) abort "Cannot determine active slot" ;;
    esac
    command -v strings >/dev/null || abort "strings is required"
    command -v sha256sum >/dev/null || abort "sha256sum is required"
    command -v truncate >/dev/null || abort "truncate is required"
    case "$tool" in /*) ;; *) tool="$(pwd)/$tool" ;; esac
    [ -s ramdisk-ofrp.cpio ] || abort "Missing compressed recovery ramdisk"
    ramdisk_hash=$(sha256sum ramdisk-ofrp.cpio) || abort "Cannot hash ramdisk"
    ramdisk_hash=${ramdisk_hash%% *}
    for slot in $order; do
        ui_print "- Preflighting boot$slot ..."
        [ -b "$target$slot" ] || abort "Missing boot$slot"
        dd bs=1048576 if="$target$slot" of=boot.img || abort "Cannot read boot$slot"
        "$tool" unpack -h boot.img || abort "Cannot unpack boot$slot"
        [ -s kernel ] || abort "Missing kernel in boot$slot"
        version=$(LC_ALL=C strings kernel | grep -Em1 '^Linux version 4\.(9|19)\.[0-9]+' || true)
        [ -n "$version" ] || abort "Unsupported kernel in boot$slot"
        ui_print "- $version"
        "$tool" hexpatch kernel 77616E745F696E697472616D6673 736B69705F696E697472616D6673
        "$tool" hexpatch kernel 747269705F696E697472616D6673 736B69705F696E697472616D6673
        sed -i '/^cmdline=/s/skip_override//g' header || abort "Cannot update header"
        cp -f ramdisk-ofrp.cpio ramdisk.cpio || abort "Cannot copy recovery ramdisk"
        "$tool" repack boot.img || abort "Cannot repack boot$slot"
        # Ensure magiskboot did not recompress the LZMA ramdisk as stock GZIP.
        mkdir -p verify-boot || abort "Cannot create verification directory"
        (
            cd verify-boot || exit 1
            "$tool" unpack -n ../new-boot.img || exit 1
            actual=$(sha256sum ramdisk.cpio) || exit 1
            [ "${actual%% *}" = "$ramdisk_hash" ]
        ) || abort "Compressed ramdisk verification failed for boot$slot"
        rm -rf verify-boot
        limit=$(blockdev --getsize64 "$target$slot") || abort "Cannot read partition size"
        size=$(FileSize new-boot.img)
        [ "$size" -gt 0 ] && [ "$size" -le "$limit" ] || abort "Boot image too large or empty"
        truncate -s "$limit" new-boot.img || abort "Cannot pad boot image"
        mv new-boot.img "prepared$slot.img" || abort "Cannot stage boot image"
        "$tool" cleanup
        rm -f boot.img
    done
    # Inactive slot first. Verify every write before continuing.
    for slot in $order; do
        ui_print "- Installing verified ramdisk on boot$slot ..."
        expected=$(sha256sum "prepared$slot.img") || abort "Cannot hash image"
        expected=${expected%% *}
        blockdev --setrw "$target$slot" || abort "Cannot unlock boot$slot"
        dd bs=1048576 if="prepared$slot.img" of="$target$slot" || abort "Write failed on boot$slot"
        sync
        actual=$(sha256sum "$target$slot") || abort "Cannot read back boot$slot"
        [ "${actual%% *}" = "$expected" ] || abort "Readback mismatch on boot$slot"
        rm -f "prepared$slot.img"
    done
