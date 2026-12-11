#!/system/bin/sh
# Shared OP6xT recovery installer. No writes in prepare mode.
set -eu
fail() { echo "OP6xT: $*" >&2; exit 1; }
progress() { printf 'OP6xT progress: %s\n' "$*"; }
[ "$#" -ge 3 ] || fail "usage: $0 prepare TOOL RAMDISK BOOT OUTPUT | install TOOL RAMDISK BACKUP | current TOOL BACKUP | image TOOL IMAGE BACKUP | manual-image TOOL IMAGE BACKUP"
mode=$1
manual=0
tool=$2
recovery=$3
shift 3
case "$tool" in /*) ;; *) fail "absolute tool path required";; esac
[ -x "$tool" ] || fail "missing repacker"
case "$mode" in
    current) backup=$recovery;;
    capture) case "$recovery" in /*) ;; *) fail "absolute output required";; esac; [ ! -e "$recovery" ] || fail "output already exists";;
    *) case "$recovery" in /*) ;; *) fail "absolute input path required";; esac
       [ -f "$recovery" ] && [ -s "$recovery" ] || fail "missing recovery ramdisk";;
esac
export PATCHVBMETAFLAG=false KEEPVERITY=true KEEPFORCEENCRYPT=true
case "${OP6XT_WORK_ROOT:-/tmp}" in /tmp|/data/adb) ;; *) fail "invalid staging root";; esac
umask 077
work=$(mktemp -d "${OP6XT_WORK_ROOT:-/tmp}/op6xt-repack.XXXXXX") || fail "cannot create staging directory"
trap 'rm -rf "$work"' EXIT
op6xt_sha256() { result=$(sha256sum "$1") || return 1; printf '%s\n' "${result%% *}"; }
list() {
    if [ -n "${OP6XT_BUSYBOX:-}" ]; then
        "$OP6XT_BUSYBOX" cpio -it < "$1"
    else
        /system/bin/cpio -it < "$1"
    fi
}
capture_current() (
    set -eu
    cd /
    # The generator preserves the original, ROM-independent flags and props.
    base=/tmp/op6xt-fstab
    [ -s "$base/static.flags" ] && [ -s "$base/static.prop.default" ] ||
        fail "missing pristine recovery configuration"
    expected=$(awk '$2=="./system/etc/twrp.flags" {print $1}' /ramdisk-files.sha256sum)
    [ -n "$expected" ] && [ "$(op6xt_sha256 "$base/static.flags")" = "$expected" ] ||
        fail "pristine flags do not match build"
    manifest=/vendor/etc/vintf/manifest.xml
    pristine=/vendor/etc/op6xt-manifest-km4.xml
    if [ "$(getprop orangefox.op6xt.device)" = enchilada ]; then
        expected=$(awk '$2=="./vendor/etc/vintf/manifest.xml" {print $1}' /ramdisk-files.sha256sum)
        [ -n "$expected" ] && [ "$(op6xt_sha256 "$pristine")" = "$expected" ] &&
            cmp -s "$manifest" /vendor/etc/op6xt-manifest-km3.xml ||
            fail "runtime manifest is not the verified KM3 variant"
        awk '$2!="./system/etc/twrp.flags" && $2!="./vendor/etc/vintf/manifest.xml"' /ramdisk-files.sha256sum > "$work/checksums" ||
            fail "cannot read recovery checksums"
    else
        awk '$2!="./system/etc/twrp.flags"' /ramdisk-files.sha256sum > "$work/checksums" ||
            fail "cannot read recovery checksums"
    fi
    sha256sum --status -c "$work/checksums" ||
        fail "running recovery files modified; boot a clean IMG first"
    /system/bin/cpio -H newc -o < /ramdisk-files.txt > "$work/current.cpio" ||
        fail "cannot capture recovery ramdisk"
    "$tool" cpio "$work/current.cpio" \
        "add 644 system/etc/twrp.flags $base/static.flags" \
        "add 644 prop.default $base/static.prop.default" ||
        fail "cannot restore pristine recovery configuration"
    if [ "$(getprop orangefox.op6xt.device)" = enchilada ]; then
        "$tool" cpio "$work/current.cpio" "add 644 vendor/etc/vintf/manifest.xml $pristine" ||
            fail "cannot restore pristine VINTF manifest"
    fi
    "$tool" compress=gzip "$work/current.cpio" "$work/current.cpio.gz" ||
        fail "cannot compress captured recovery"
)
if [ "$mode" = capture ]; then
    [ "$#" -eq 0 ] || fail "unexpected capture arguments"
    capture_current || fail "recovery capture failed"
    cp "$work/current.cpio.gz" "$recovery" || fail "cannot save capture"
    exit 0
elif [ "$mode" = current ]; then
    [ "$#" -le 1 ] || fail "unexpected current arguments"
    selected=${1:-}
    case "$selected" in ''|_a|_b|'_a _b'|'_b _a') ;; *) fail "invalid OTA slot selection";; esac
    capture_current || fail "recovery capture failed"
    recovery="$work/current.cpio.gz"
    mode=install
    set -- "$backup" "$selected"
elif [ "$mode" = image ] || [ "$mode" = manual-image ]; then
    if [ "$mode" = manual-image ]; then
        [ "$#" -le 1 ] || fail "manual install cannot select an explicit slot"
        [ "${OP6XT_WORK_ROOT:-/tmp}" = /tmp ] || fail "manual install requires recovery"
        manual=1
    fi
    [ "$#" -le 2 ] || fail "unexpected image arguments"
    mkdir "$work/input"
    (cd "$work/input" && "$tool" unpack -n "$recovery") ||
        fail "cannot unpack supplied recovery image"
    recovery="$work/input/ramdisk.cpio"
    [ -s "$recovery" ] || fail "supplied image has no ramdisk"
    mode=install
fi
# Parse magiskboot's tab-separated listing without awk (absent in LOS recovery).
cpio_entry_meta() {
    wanted=$1
    tab=$(printf '\t')
    found=0
    while IFS="$tab" read -r perm uid gid size dev name; do
        [ "$name" = "$wanted" ] || continue
        [ "$found" = 0 ] || return 1
        found=1
        result="$perm $uid $gid"
    done
    [ "$found" = 1 ] || return 1
    printf '%s\n' "$result"
}
permission_digit() {
    case "$1" in
      ---) echo 0;; --x) echo 1;; -w-) echo 2;; -wx) echo 3;;
      r--) echo 4;; r-x) echo 5;; rw-) echo 6;; rwx) echo 7;;
      *) return 1;;
    esac
}
permission_octal() {
    case "$1" in
        [d-][r-][w-][x-][r-][w-][x-][r-][w-][x-]) ;;
        *) return 1;;
    esac
    u=$(permission_digit "$(printf '%s' "$1" | cut -c2-4)") || return 1
    g=$(permission_digit "$(printf '%s' "$1" | cut -c5-7)") || return 1
    o=$(permission_digit "$(printf '%s' "$1" | cut -c8-10)") || return 1
    printf '%s%s%s\n' "$u" "$g" "$o"
}
prepare() (
    set -eu
    original=$1
    output=$2
    stage=$(mktemp -d "$work/slot.XXXXXX") || exit 1
    cd "$stage" || fail "cannot enter staging directory"
    progress "Unpacking original boot image"
    "$tool" unpack -n -h "$original" > unpack.log 2>&1 || { cat unpack.log; fail "unpack failed"; }
    [ -s kernel ] && [ -s ramdisk.cpio ] && [ -s header ] || fail "missing boot components"
    fmt=$(sed -n 's/^RAMDISK_FMT[[:space:]]*\[\([^]]*\)\].*/\1/p' unpack.log | head -n 1)
    case "$fmt" in gzip|lzma|lz4|lz4_legacy|xz) ;; *) fail "unsupported original ramdisk format: $fmt";; esac
    # Keep kernel, embedded DTB, header and other components byte-for-byte.
    for f in kernel kernel_dtb second dtb extra recovery_dtbo header; do
        [ ! -e "$f" ] || op6xt_sha256 "$f" > "$f.expected" || fail "cannot hash $f"
    done
    progress "Reading and validating Android ramdisk"
    "$tool" decompress ramdisk.cpio original.cpio || fail "cannot decompress original ramdisk"
    "$tool" decompress "$recovery" recovery.cpio || fail "cannot decompress recovery ramdisk"
    list original.cpio > original.list || fail "cannot list original ramdisk"
    list recovery.cpio > recovery.list || fail "cannot list recovery ramdisk"
    grep -qx 'system/bin/recovery' recovery.list || fail "not an OrangeFox/TWRP recovery ramdisk"
    grep -E '^first_stage_ramdisk(/|$)' original.list | sort > first-stage.list || true
    if "$tool" cpio recovery.cpio "exists first_stage_ramdisk"; then
        "$tool" cpio recovery.cpio "rm -r first_stage_ramdisk" || fail "cannot clear foreign first-stage files"
    fi
    # The layout record belongs to the target boot image, not the incoming
    # recovery or its source slot. Never carry it across installations.
    layout_record=op6xt-boot-layout
    if "$tool" cpio recovery.cpio "exists $layout_record"; then
        "$tool" cpio recovery.cpio "rm $layout_record" || fail "cannot clear foreign layout record"
    fi
    # Verified native SAR layouts with LZMA-capable kernels. Match all
    # components, never infer compatibility from an Android version alone.
    output_fmt=$fmt
    native_sar=0
    if [ -f kernel_dtb.expected ]; then
        case "$(cat kernel.expected):$(cat kernel_dtb.expected):$(cat header.expected)" in
          ac1a2063e93e2fa97adc0a3fcfe54ef58121acb15a4575f17c89d2fec6aa9566:f6d6a91f828e215ec4c70ae78588cce1807b53e8fc1e748a7e1afd66a8e89feb:19160d2b73d1a7041f7956bf4da0f7a35ee4d93cedaf56c44b5c4ac7bd0585cf)
            output_fmt=lzma
            native_sar=17;;
          2f0c8537e71a005c94cce1dad628adc56585d2b401426ef49640919a8bbd870c:f74a8fcd7888ba764cae6db3e3b3a35815173036b5661e1cecab2cc46fb148c4:7ed1f1f495d16e669b936ec78b2a762d3eb5fdff8a28a97a725b1910a13d58a0)
            output_fmt=lzma; native_sar=18;;
          8b3a56b4f07edecc84c067bb309f538228efe073d88a2fc99455e49dd408e36e:9e6a292a0ce8ef2c3675468a56e1f0951f66fe4ce79aa03542e29d90efcf046b:09330f4bd8f685c3358ce65c5721808f9f75bda6ac4574e4f29b3484f828cd25)
            output_fmt=lzma; native_sar=19;;
          b6babb28c547222e6d2ae1ee4106aadb06ba56927b2886ff7c9889103fc767b3:676a131b45ff7d42d66e43927ab1136b8616356d8b6b6b8a8ea99da014140b14:e8a17542b9b4002f2a1b3a8c6294e36befaf08b1f74786c1fc6d56999c0e7f74)
            output_fmt=lzma; native_sar=20;;
        esac
    fi
    if [ ! -s first-stage.list ]; then
        # Preserve evidence of a previously accepted no-first-stage layout.
        # This is an integrity/compatibility record, not a signature.
        {
            printf '%s\n' 'OP6xT-layout-v1:no-first-stage' "compression=$fmt"
            for f in kernel kernel_dtb second dtb extra recovery_dtbo header; do
                if [ -f "$f.expected" ]; then
                    printf '%s=%s\n' "$f" "$(cat "$f.expected")"
                else
                    printf '%s=absent\n' "$f"
                fi
            done
        } > layout.expected
        previous_layout=0
        if grep -qx "$layout_record" original.list; then
            grep -qx 'system/bin/recovery' original.list &&
            grep -qx 'system/bin/op6xt-repack.sh' original.list &&
            grep -qx 'ramdisk-files.txt' original.list &&
            grep -qx 'ramdisk-files.sha256sum' original.list &&
            grep -qx 'twres' original.list || fail "layout record without OP6xT recovery"
            "$tool" cpio original.cpio "extract $layout_record layout.original" ||
                fail "cannot read boot layout record"
            cmp layout.expected layout.original || fail "boot layout record mismatch"
            previous_layout=1
            echo "OP6xT: verified previously installed no-first-stage layout"
        fi
        if [ "$previous_layout" = 0 ]; then
            # Stock SAR boot images have no first_stage_ramdisk. After an
            # OrangeFox installation the full boot digest necessarily changes.
            # Recognize the original stock image OR an existing OP6xT recovery
            # with the exact unchanged stock kernel, DTB and normalized header.
            # Never accept a missing first-stage ramdisk based on OS version alone.
            original_boot_hash=$(op6xt_sha256 "$original") || fail "cannot hash original boot"
            if grep -qx 'system/bin/recovery' original.list &&
               grep -qx 'system/bin/op6xt-repack.sh' original.list &&
               grep -qx 'ramdisk-files.txt' original.list &&
               grep -qx 'ramdisk-files.sha256sum' original.list &&
               grep -qx 'twres' original.list &&
               [ -s kernel_dtb ] && [ ! -e second ] && [ ! -e dtb ] &&
               [ ! -e extra ] && [ ! -e recovery_dtbo ]; then
                stock_components="$(cat kernel.expected):$(cat kernel_dtb.expected):$(cat header.expected)"
                case "$stock_components" in
                  a7ac2197e083c4ae30fb766b05f85786ebc3bb5a20bdc0ecddd2379ec968ab64:212bebb25233b7bbf93c8b8972c4cb9269b9d2a40b00c4c4242ee86e0f03ce5f:c02fc9714415f0389e367c4ed0a2d681ddf29c591feeb4337b52cc23f60958e1)
                    original_boot_hash=2b8abba52e50317059c60c81ae3621b274b246f22dc09d629f8ba61c18b3b8d9;;
                  c3ad035cc9c651aef5b2700c13eb7026036e17ff51852d53c4bee57afe8950a0:3bba6b3703d15fa271572c2db436bfcb87e64f0207243e2871f3f3ff25c501f9:420573c09ad598ab6516d2adf42ad203681eeab64812315f4bb485f42933c882)
                    original_boot_hash=8682a1565d30bbec07d897a7a14c94302973789325cde99707b57f6d45c60bfc;;
                  5bd8e93624fb8a630e50ca2b4245a997c4d2762ce32b4f5e3befd3e7b42cc4ad:d26aea8a0c0ee45c65feebbd9492c9c46366c4957d121522b70125eb049d82a0:29ed7155fc3043dd42f844e29ad349cc6ad933548b15f94d8c980e65b7d9cb70)
                    original_boot_hash=72b872481072e541148dc556989f09e7ffa94614c9fbf9d9fad90543b1b23933;;
                esac
            fi
            case "$original_boot_hash" in
              2b8abba52e50317059c60c81ae3621b274b246f22dc09d629f8ba61c18b3b8d9)
                grep -Eq '^os_version=9\.' header || fail "stock OOS9 header mismatch"
                echo "OP6xT: verified OxygenOS 9.0.17 (fajita) stock SAR ramdisk"
                ;;
              8682a1565d30bbec07d897a7a14c94302973789325cde99707b57f6d45c60bfc)
                grep -Eq '^os_version=10\.' header || fail "stock OOS10 header mismatch"
                echo "OP6xT: verified OxygenOS 10.3.12 (fajita) stock SAR ramdisk"
                ;;
              6859581fceb04106956aeb465bfe91384568d46655289436b0fb9d148c410d90)
                [ "$native_sar" = 17 ] || fail "LOS17 kernel components mismatch"
                echo "OP6xT: verified LineageOS 17.1 stock SAR ramdisk"
                ;;
              71977aa3b7fb4840bdcf9295e6ccd96892c8e0c81d878914ccd3d39b26b667d7)
                [ "$native_sar" = 18 ] || fail "LOS18 kernel components mismatch"
                echo "OP6xT: verified LineageOS 18.1 stock SAR ramdisk"
                ;;
              c579931c3064c97a0624638ebab7c45e17f2213ef18637243c6f417759af58bd)
                [ "$native_sar" = 19 ] || fail "LOS19 kernel components mismatch"
                echo "OP6xT: verified LineageOS 19.1 stock SAR ramdisk"
                ;;
              8a948898fe8f56486161f9d16bb88cf6b629b5d32c0a0001d268942ffac84e2e)
                [ "$native_sar" = 20 ] || fail "LOS20 kernel components mismatch"
                echo "OP6xT: verified LineageOS 20 stock SAR ramdisk"
                ;;
              72b872481072e541148dc556989f09e7ffa94614c9fbf9d9fad90543b1b23933)
                grep -qx 'os_version=11.0.0' header || fail "stock OOS11 header mismatch"
                echo "OP6xT: verified OxygenOS 11.1.2.2 (fajita) stock SAR ramdisk"
                ;;
              *)
                # Keep the existing legacy 8/9 path, but do not allow an
                # overwritten or unverified Android 10+ image.
                if grep -Eq '^cmdline=.*androidboot.super_partition=' header ||
                   grep -Eq '^(twres|system/bin/recovery|ramdisk-files.txt)$' original.list ||
                   ! grep -Eq '^os_version=(8|9)\.' header; then
                    echo "OP6xT: original Android first_stage_ramdisk missing; restore verified ROM boot image first" >&2
                    exit 42
                fi
                echo "OP6xT: legacy boot image without first_stage_ramdisk"
                ;;
            esac
        fi
        # Record output compression, not the original stock gzip compression.
        sed "s/^compression=.*/compression=$output_fmt/" layout.expected > layout.output
        mv layout.output layout.expected
        # Only record layouts after all initial compatibility checks succeed.
        "$tool" cpio recovery.cpio "add 644 $layout_record layout.expected" ||
            fail "cannot save boot layout record"
        "$tool" cpio recovery.cpio "extract $layout_record layout.verify" ||
            fail "cannot verify boot layout record"
        cmp layout.expected layout.verify || fail "boot layout record changed"
    else
        grep -Eq '^first_stage_ramdisk/(system/etc/)?fstab\.[A-Za-z0-9._-]+$' first-stage.list ||
            fail "missing first-stage fstab"
        progress "Preserving Android first-stage files"
        # Obtain each entry's exact type, mode and owner from magiskboot.
        # Reject special nodes, non-root ownership and unsafe paths.
        : > entry-list
        while IFS= read -r entry; do
            case "$entry" in *[!A-Za-z0-9_./-]*|*/../*|*/..|*/./*|*/.|*//*)
                fail "unsupported first-stage path: $entry";;
            esac
            parent=${entry%/*}
            [ "$parent" != "$entry" ] || parent=
            "$tool" cpio original.cpio "ls /$parent" > entry.meta ||
                fail "cannot list parent: $parent"
            meta=$(cpio_entry_meta "$entry" < entry.meta) ||
                fail "missing or duplicate entry: $entry"
            set -- $meta
            [ "$#" -eq 3 ] && [ "$2" = 0 ] && [ "$3" = 0 ] ||
                fail "unsupported ownership or missing entry: $entry"
            perm=$1
            case "$perm" in d?????????|-?????????) ;; *) fail "unsupported first-stage entry type: $entry";; esac
            octal=$(permission_octal "$perm") || fail "unsupported first-stage permissions: $entry"
            case "$perm" in
                d*) printf 'mkdir %s %s\n' "$octal" "$entry" >> entry-list;;
                -*) dest="file.$(wc -l < entry-list)"
                    "$tool" cpio original.cpio "extract $entry $dest" || fail "cannot extract $entry"
                    [ -f "$dest" ] || fail "missing extracted $entry"
                    printf 'add %s %s %s\n' "$octal" "$entry" "$dest" >> entry-list;;
            esac
        done < first-stage.list
        set --
        while IFS= read -r entry; do set -- "$@" "$entry"; done < entry-list
        "$tool" cpio recovery.cpio "$@" || fail "cannot merge first-stage ramdisk"
        list recovery.cpio | grep -E '^first_stage_ramdisk(/|$)' | sort > merged.list
        cmp first-stage.list merged.list || fail "first-stage entry list mismatch"
        while read -r action perm entry dest; do
            [ "$action" != add ] || {
                "$tool" cpio recovery.cpio "extract $entry verify-file" || fail "cannot verify $entry"
                cmp "$dest" verify-file || fail "first-stage bytes changed: $entry"
                rm -f verify-file
            }
        done < entry-list
    fi
    # The verified LOS 24 SDM845 kernel supports LZMA. Its GZIP recovery
    # exceeded the bootloader's working image size on physical fajita.
    # Match the complete kernel and appended DTB, not an Android version.
    # Other kernels retain their native compression and legacy layout record.
    if [ -s first-stage.list ] && [ -f kernel_dtb.expected ]; then
        case "$(cat kernel.expected):$(cat kernel_dtb.expected)" in
          1eb32a0c4feae78d96ad8446e5e6d49b99c800378d7b4afe4a4dfde58b3c78fe:c840e6eb3f89c0e74eb839ec8d51688c089fa634f50f7017264018104e4a26dd)
            output_fmt=lzma
            echo "OP6xT: using LZMA for verified 4.19 kernel"
            ;;
        esac
    fi
    progress "Compressing recovery ramdisk ($output_fmt); this may take a while"
    "$tool" "compress=$output_fmt" recovery.cpio ramdisk.cpio || fail "cannot compress merged ramdisk"
    progress "Repacking boot image"
    "$tool" repack -n "$original" "$output" || fail "cannot repack boot"
    [ -s "$output" ] || fail "empty output"
    [ "$(stat -c %s "$output")" -le 67108864 ] || fail "boot exceeds 64 MiB"
    progress "Verifying kernel, ramdisk and boot header"
    mkdir verify || fail "cannot create verification directory"
    cd verify || fail "cannot enter verification directory"
    "$tool" unpack -n -h "$output" > unpack.log 2>&1 || fail "cannot unpack result"
    for f in kernel kernel_dtb second dtb extra recovery_dtbo header; do
        if [ -f "../$f.expected" ]; then
            [ -f "$f" ] && [ "$(op6xt_sha256 "$f")" = "$(cat "../$f.expected")" ] || fail "boot component changed: $f"
        else
            [ ! -e "$f" ] || fail "unexpected new boot component: $f"
        fi
    done
    verified_fmt=$(sed -n 's/^RAMDISK_FMT[[:space:]]*\[\([^]]*\)\].*/\1/p' unpack.log | head -n 1)
    [ "$verified_fmt" = "$output_fmt" ] || fail "packed compression mismatch"
    actual=$(op6xt_sha256 ramdisk.cpio) || fail "cannot hash packed ramdisk"
    expected=$(op6xt_sha256 ../ramdisk.cpio) || fail "cannot hash staged ramdisk"
    [ "$actual" = "$expected" ] || fail "packed ramdisk mismatch"
    echo "OP6xT: verified merged boot $output"
)
# This helper is also exercised offline with real boot-image fixtures.
prepare_slot() (
    slot=$1
    block="/dev/block/by-name/boot$slot"
    [ -b "$block" ] || fail "missing $block"
    progress "Slot $slot: reading original boot"
    dd if="$block" of="$work/original$slot.img" bs=1048576 || fail "backup failed"
    limit=$(blockdev --getsize64 "$block") || fail "cannot determine boot size"
    [ "$(stat -c %s "$work/original$slot.img")" = "$limit" ] || fail "short backup"
    if prepare "$work/original$slot.img" "$work/prepared$slot.img"; then
        :
    else
        status=$?
        echo "OP6xT: preflight $slot failed (status $status)" >&2
        exit "$status"
    fi
    size=$(stat -c %s "$work/prepared$slot.img") || fail "cannot determine prepared size"
    [ "$size" -gt 0 ] && [ "$size" -le "$limit" ] || fail "boot image exceeds partition"
    truncate -s "$limit" "$work/prepared$slot.img" || fail "cannot pad boot image"
    progress "Slot $slot: image prepared and verified"
)

preflight_slots() {
    prepared_slots=
    for candidate in $1; do
        if prepare_slot "$candidate"; then
            prepared_slots="$prepared_slots $candidate"
        else
            status=$?
            if [ "$status" = 42 ] && [ "$3" = 1 ] && [ "$candidate" != "$2" ]; then
                echo "OP6xT: skipping incompatible inactive slot $candidate; original left untouched" >&2
            else
                prepared_slots=
                return 1
            fi
        fi
    done
    prepared_slots=$(printf '%s' "$prepared_slots" | sed 's/^ //') || return 1
    [ -n "$prepared_slots" ] || return 1
    if [ "$3" = 1 ]; then
        case " $prepared_slots " in *" $2 "*) ;; *) return 1;; esac
    fi
}

case "$mode" in
prepare)
    [ "$#" -eq 2 ] || fail "prepare requires BOOT OUTPUT"
    case "$1:$2" in /*:/*) ;; *) fail "absolute boot/output paths required";; esac
    [ ! -e "$2" ] || fail "output already exists"
    prepare "$1" "$2" || fail "boot preparation failed"
    ;;
install)
    [ "$#" -le 2 ] || fail "unexpected install arguments"
    backup=${1:-}
    selected=${2:-}
    case "$selected" in ''|_a|_b|'_a _b'|'_b _a') ;; *) fail "invalid slot selection";; esac
    case "$(getprop ro.boot.project_name):$(getprop ro.boot.project_codename)" in
        17819:|17819:enchilada|:enchilada|18801:|18801:fajita|:fajita) ;;
        *) fail "unsupported or conflicting OnePlus identity";;
    esac
    active=$(getprop ro.boot.slot_suffix)
    case "$active" in _a) slots="_b _a";; _b) slots="_a _b";; *) fail "invalid active slot";; esac
    # Explicit selections (OTA and Android) remain all-or-nothing.
    case "$selected" in _a|_b|'_a _b'|'_b _a') slots="$selected";; esac
    # Complete preparation before any write. Only manual ZIP installation
    # may omit an incompatible inactive slot, never the active slot.
    preflight_slots "$slots" "$active" "$manual" || fail "slot preflight failed; no boot image written"
    slots=$prepared_slots
    progress "Preflight complete; selected slots: $slots"
    # Optional persistent backups (GUI setting), before any write.
    if [ -n "$backup" ]; then
        case "$backup" in /data/*|/sdcard/*|/emmc/*|/usb*/*) ;; *) fail "unsupported backup path";; esac
        [ ! -e "$backup" ] || fail "backup directory already exists"
        progress "Saving original boot backups"
        mkdir -p "$backup" || fail "cannot create persistent backup directory"
        for slot in $slots; do
            cp "$work/original$slot.img" "$backup/boot$slot.img" ||
                fail "cannot save backup $slot"
            cmp "$work/original$slot.img" "$backup/boot$slot.img" ||
                fail "backup verification failed"
        done
        sync || fail "cannot sync backups"
        echo "OP6xT: original boot backups saved to $backup"
    fi
    progress "Checking original and prepared boot checksums"
    for slot in $slots; do
        original_hash=$(op6xt_sha256 "$work/original$slot.img") || fail "cannot hash original boot$slot"
        live_hash=$(op6xt_sha256 "/dev/block/by-name/boot$slot") || fail "cannot hash live boot$slot"
        [ "$original_hash" = "$live_hash" ] || fail "boot$slot changed since preflight"
        op6xt_sha256 "$work/prepared$slot.img" > "$work/prepared$slot.sha256" || fail "cannot hash staged boot"
        printf '%s\n' "$original_hash" > "$work/original$slot.sha256"
    done
    # Android mode uses exactly one planned slot, with a persistent backup.
    # A new OTA could have started while preparing/compressing the image.
    if [ "${OP6XT_WORK_ROOT:-/tmp}" = /data/adb ]; then
        case "$selected" in _a|_b) ;; *) fail "Android install must select one slot";; esac
        [ -n "$backup" ] || fail "Android install requires a persistent boot backup"
        . "$(dirname "$0")/op6xt-android-guard.sh" || fail "missing Android OTA guard"
        plan=${OP6XT_ANDROID_PLAN:-}
        [ "${plan##*:}" = "$selected" ] || fail "Android target does not match installation plan"
        android_plan_matches "$plan" || fail "OTA or slot changed; no boot image written"
        [ "$(op6xt_sha256 "/dev/block/by-name/boot$selected")" = "$(cat "$work/original$selected.sha256")" ] ||
            fail "Android target changed during final preflight"
    fi
    [ "$(getprop ro.boot.slot_suffix)" = "$active" ] || fail "active slot changed during preflight"
    written=""
    for slot in $slots; do
        block="/dev/block/by-name/boot$slot"
        written="$written $slot"
        progress "Slot $slot: writing and verifying boot; do not reboot"
        if ! blockdev --setrw "$block" ||
           ! dd if="$work/prepared$slot.img" of="$block" bs=1048576 ||
           ! sync ||
           ! actual=$(op6xt_sha256 "$block") ||
           [ "$actual" != "$(cat "$work/prepared$slot.sha256")" ]; then
            echo "OP6xT: boot write failed; restoring original images" >&2
            for restore in $written; do
                path="/dev/block/by-name/boot$restore"
                progress "Slot $restore: restoring original boot"
                if ! dd if="$work/original$restore.img" of="$path" bs=1048576 ||
                   ! sync || ! actual=$(op6xt_sha256 "$path") ||
                   [ "$actual" != "$(cat "$work/original$restore.sha256")" ]; then
                    trap - EXIT
                    fail "rollback failed for $restore; backups retained in $work"
                fi
            done
            fail "boot write failed; originals restored"
        fi
        echo "OP6xT: verified boot$slot"
    done
    echo "OP6xT: recovery installed on $slots"
    ;;
*) fail "unknown mode";;
esac
