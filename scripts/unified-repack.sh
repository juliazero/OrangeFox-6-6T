#!/system/bin/sh
# Shared OP6xT recovery installer. No writes in prepare mode.
set -eu
fail() { echo "OP6xT: $*" >&2; exit 1; }
progress() { printf 'OP6xT progress: %s\n' "$*"; }
[ "$#" -ge 3 ] || fail "usage: $0 prepare TOOL RAMDISK BOOT OUTPUT | install TOOL RAMDISK BACKUP | current TOOL BACKUP | image TOOL IMAGE BACKUP | manual-image TOOL IMAGE BACKUP"
mode=$1
entry_mode=$mode
fast_codec="$(cd "$(dirname "$0")" && pwd)/op6xt-fast-lzma"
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
    progress "Verifying running recovery files"
    sha256sum --status -c "$work/checksums" ||
        fail "running recovery files modified; boot a clean IMG first"
    progress "Capturing current recovery ramdisk"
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
)
if [ "$mode" = capture ]; then
    [ "$#" -eq 0 ] || fail "unexpected capture arguments"
    capture_current || fail "recovery capture failed"
    # Standalone capture retains its compressed-output contract.
    progress "Compressing captured recovery ramdisk"
    "$tool" compress=gzip "$work/current.cpio" "$work/current.cpio.gz" ||
        fail "cannot compress captured recovery"
    cp "$work/current.cpio.gz" "$recovery" || fail "cannot save capture"
    exit 0
elif [ "$mode" = current ]; then
    [ "$#" -le 1 ] || fail "unexpected current arguments"
    selected=${1:-}
    case "$selected" in ''|_a|_b) ;; *) fail "invalid OTA slot selection";; esac
    capture_current || fail "recovery capture failed"
    recovery="$work/current.cpio"
    mode=install
    set -- "$backup" "$selected"
elif [ "$mode" = image ] || [ "$mode" = manual-image ]; then
    # Legacy ZIP entry point, retained for compatibility. All manual recovery
    # entry points use the same policy below.
    if [ "$mode" = manual-image ]; then
        [ "$#" -le 1 ] || fail "manual install cannot select an explicit slot"
        [ "${OP6XT_WORK_ROOT:-/tmp}" = /tmp ] || fail "manual install requires recovery"
    fi
    [ "$#" -le 2 ] || fail "unexpected image arguments"
    progress "Unpacking supplied recovery image"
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
# Inspect the target kernel, not a preselected build or DTB fingerprint.
# ToyBox fixed-string grep can stop at an embedded NUL; BusyBox grep
# has no byte-offset option. Both provide strings with decimal offsets.
# Verify the actual marker bytes afterwards, before extracting IKCONFIG.
kernel_config_markers() (
    image=$1
    scratch=$2
    export LC_ALL=C
    if [ -n "${OP6XT_BUSYBOX:-}" ]; then
        "$OP6XT_BUSYBOX" strings -t d -n 8 "$image" > "$scratch/strings" || exit 1
    elif [ -x /system/bin/toybox ]; then
        /system/bin/toybox strings -t d -n 8 "$image" > "$scratch/strings" || exit 1
    else
        strings -t d -n 8 "$image" > "$scratch/strings" || exit 1
    fi
    grep -F -e IKCFG_ST -e IKCFG_ED "$scratch/strings" > "$scratch/markers" || exit 1
    while IFS= read -r row; do
        row=$(printf '%s\n' "$row" | sed 's/^ *//') || exit 1
        offset=${row%% *}
        text=${row#* }
        case "$offset" in ''|*[!0-9]*) exit 1;; esac
        for marker in IKCFG_ST IKCFG_ED; do
            case "$text" in
                *"$marker"*)
                    prefix=${text%%"$marker"*}
                    rest=${text#*"$marker"}
                    case "$rest" in *"$marker"*) exit 1;; esac
                    printf '%s:%s\n' "$((offset + ${#prefix}))" "$marker"
                    ;;
            esac
        done
    done < "$scratch/markers"
)

kernel_compression_capabilities() (
    image=$1
    scratch=$(mktemp -d "$work/kernel-config.XXXXXX") || exit 1
    trap 'rm -rf "$scratch"' EXIT
    # magiskboot handles compressed kernels; also support a raw ARM64 Image.
    if ! "$tool" decompress "$image" "$scratch/kernel" >/dev/null 2>&1; then
        cp "$image" "$scratch/kernel" || exit 1
    fi
    [ "$(od -An -tx1 -j56 -N4 "$scratch/kernel" | tr -d ' \n')" = 41524d64 ] || exit 1
    kernel_config_markers "$scratch/kernel" "$scratch" > "$scratch/offsets" || exit 1
    start=$(sed -n 's/:IKCFG_ST$//p' "$scratch/offsets") || exit 1
    end=$(sed -n 's/:IKCFG_ED$//p' "$scratch/offsets") || exit 1
    case "$start" in ''|*[!0-9]*) exit 1;; esac
    case "$end" in ''|*[!0-9]*) exit 1;; esac
    # Both markers must occur exactly once, in order, within the file.
    [ "$(wc -l < "$scratch/offsets")" -eq 2 ] || exit 1
    size=$(stat -c %s "$scratch/kernel") || exit 1
    [ "$start" -le "$size" ] && [ "$end" -le "$((size - 8))" ] || exit 1
    [ "$end" -gt "$((start + 8))" ] && [ "$((end - start - 8))" -le 1048576 ] || exit 1
    [ "$(dd if="$scratch/kernel" bs=1 skip="$start" count=8 2>/dev/null)" = IKCFG_ST ] || exit 1
    [ "$(dd if="$scratch/kernel" bs=1 skip="$end" count=8 2>/dev/null)" = IKCFG_ED ] || exit 1
    dd if="$scratch/kernel" of="$scratch/config.gz" bs=1 skip="$((start + 8))" count="$((end - start - 8))" 2>/dev/null || exit 1
    [ "$(od -An -tx1 -N2 "$scratch/config.gz" | tr -d ' \n')" = 1f8b ] || exit 1
    "$tool" decompress "$scratch/config.gz" "$scratch/config" >/dev/null 2>&1 || exit 1
    [ "$(stat -c %s "$scratch/config")" -le 2097152 ] || exit 1
    for option in CONFIG_ARM64 CONFIG_BLK_DEV_INITRD; do
        [ "$(grep -Ec "^($option=|# $option is not set$)" "$scratch/config")" = 1 ] || exit 1
        grep -Fxq "$option=y" "$scratch/config" || exit 1
    done
    for name in gzip lzma; do
        case "$name" in gzip) option=CONFIG_RD_GZIP;; lzma) option=CONFIG_RD_LZMA;; esac
        if [ "$(grep -Ec "^($option=|# $option is not set$)" "$scratch/config")" = 1 ] &&
           grep -Fxq "$option=y" "$scratch/config"; then
            printf '%s\n' "$name"
        fi
    done
)

# Compatibility helper used by existing kernel tests.
kernel_supports_lzma() (
    caps=$(kernel_compression_capabilities "$1") || exit 1
    printf '%s\n' "$caps" | grep -Fxq lzma
)

# A no-first-stage record describes the boot layout. Its component hashes
# are historical integrity observations, not a kernel compatibility allowlist.
valid_no_first_stage_record() (
    [ "$(wc -l < "$1")" -eq 9 ] || exit 1
    [ "$(sed -n '1p' "$1")" = OP6xT-layout-v1:no-first-stage ] || exit 1
    sed -n '2p' "$1" | grep -Eq '^compression=(gzip|lzma|lz4|lz4_legacy|xz)$' || exit 1
    line=3
    for f in kernel kernel_dtb second dtb extra recovery_dtbo header; do
        value=$(sed -n "${line}p" "$1") || exit 1
        case "$f" in
          kernel|header) printf '%s\n' "$value" | grep -Eq "^$f=[0-9a-f]{64}$" || exit 1;;
          *) printf '%s\n' "$value" | grep -Eq "^$f=(absent|[0-9a-f]{64})$" || exit 1;;
        esac
        line=$((line+1))
    done
)

# Stock/native SAR recovery layouts used on OP6/6T before the first-stage
# transition. Require independent structural evidence, not just OS version.
native_sar_layout() (
    grep -Eq '^os_version=(8|9|10|11|12|13)\.' header || exit 1
    if grep -Eq '^cmdline=.*androidboot.super_partition=' header ||
       grep -Eq '^(twres|system/bin/op6xt-repack.sh|ramdisk-files.txt|ramdisk-files.sha256sum|op6xt-boot-layout)$' original.list; then
        exit 1
    fi
    for entry in init init.recovery.qcom.rc res; do
        grep -Fxq "$entry" original.list || exit 1
    done
    if grep -Fxq sbin/recovery original.list && grep -Fxq etc/recovery.fstab original.list; then
        exit 0
    fi
    for entry in system/bin/init system/bin/recovery system/etc/recovery.fstab; do
        grep -Fxq "$entry" original.list || exit 1
    done
)

# Header v0/v1/v2 components occupy page-aligned regions. magiskboot
# reports sizes from the actual header, including the appended kernel DTB.
boot_working_size() (
    log=$1
    version=$(sed -n 's/^HEADER_VER[[:space:]]*\[\([0-9][0-9]*\)\].*/\1/p' "$log")
    page=$(sed -n 's/^PAGESIZE[[:space:]]*\[\([0-9][0-9]*\)\].*/\1/p' "$log")
    case "$version" in 0|1|2) ;; *) exit 1;; esac
    case "$page" in 2048|4096|8192|16384) ;; *) exit 1;; esac
    total=$page
    fields="KERNEL_SZ RAMDISK_SZ SECOND_SZ"
    case "$version" in 1|2) fields="$fields RECOV_DTBO_SZ";; esac
    case "$version" in 2) fields="$fields DTB_SZ";; esac
    for field in $fields; do
        size=$(sed -n "s/^$field[[:space:]]*\[\([0-9][0-9]*\)\].*/\1/p" "$log")
        case "$size" in ''|*[!0-9]*) exit 1;; esac
        [ "$size" -le 67108864 ] || exit 1
        if [ "$field" = RAMDISK_SZ ] && [ "$#" = 2 ]; then
            size=$2
            case "$size" in ''|*[!0-9]*) exit 1;; esac
            [ "$size" -le 67108864 ] || exit 1
        fi
        total=$((total + (size + page - 1) / page * page))
    done
    printf '%s\n' "$total"
)

# Prefer fast LZMA whenever the target kernel supports it. Gzip (or
# the known original codec) is the fallback for other kernels.
# No trial compression or sampling before the first full encode.
compression_candidates() (
    original=$1
    caps=$2
    case "$original" in gzip|lzma|lz4|lz4_legacy|xz) ;; *) exit 1;; esac
    if [ "$original" = lzma ] || printf '%s\n' "$caps" | grep -Fxq lzma; then
        printf '%s\n' lzma1 lzma2 lzma
    fi
    if [ "$original" = gzip ] || printf '%s\n' "$caps" | grep -Fxq gzip; then
        printf '%s\n' gzip
    fi
    case "$original" in lz4|lz4_legacy|xz) printf '%s\n' "$original";; esac
)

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
    # Current recovery is already a verified raw CPIO. Do not compress it
    # merely to decompress it again inside the target preparation.
    if [ "$entry_mode" = current ]; then
        cp "$recovery" recovery.cpio || fail "cannot stage captured ramdisk"
    else
        "$tool" decompress "$recovery" recovery.cpio || fail "cannot decompress recovery ramdisk"
    fi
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
    progress "Checking target kernel initramfs compression support"
    caps=$(kernel_compression_capabilities "$stage/kernel") || caps=
    candidates=$(compression_candidates "$fmt" "$caps") ||
        fail "cannot select compatible ramdisk compression"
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
            valid_no_first_stage_record layout.original ||
                fail "invalid no-first-stage boot layout record"
            if grep -Eq '^cmdline=.*androidboot.super_partition=' header; then
                fail "retrofit boot image requires first-stage ramdisk"
            fi
            if cmp -s layout.expected layout.original; then
                echo "OP6xT: verified previously installed no-first-stage layout"
            else
                echo "OP6xT: refreshing no-first-stage layout for current boot components"
            fi
            previous_layout=1
        fi
        if [ "$previous_layout" = 0 ]; then
            if native_sar_layout; then
                echo "OP6xT: recognized native SAR recovery ramdisk"
            else
                echo "OP6xT: original Android first_stage_ramdisk missing; unrecognized native recovery layout" >&2
                exit 42
            fi
        fi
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
    # Try the preferred codec, then fallbacks only if it cannot fit.
    # An optional layout record describes the actual selected output format.
    output_fmt=
    for candidate in $candidates; do
        case "$candidate" in lzma1|lzma2|lzma) trial=lzma;; *) trial=$candidate;; esac
        if [ ! -s first-stage.list ]; then
            sed "s/^compression=.*/compression=$trial/" layout.expected > layout.output ||
                fail "cannot create layout record"
            "$tool" cpio recovery.cpio "add 644 $layout_record layout.output" ||
                fail "cannot save boot layout record"
            "$tool" cpio recovery.cpio "extract $layout_record layout.verify" ||
                fail "cannot verify boot layout record"
            cmp layout.output layout.verify || fail "boot layout record changed"
        fi
        rm -f ramdisk.cpio
        case "$candidate" in
          lzma1|lzma2)
            if [ ! -x "$fast_codec" ]; then
                progress "Fast LZMA helper unavailable; trying next compatible codec"
                continue
            fi
            progress "Compressing recovery ramdisk (fast LZMA ${candidate#lzma})"
            "$fast_codec" "${candidate#lzma}" < recovery.cpio > ramdisk.cpio ||
                fail "fast LZMA compression failed";;
          *)
            progress "Compressing recovery ramdisk ($candidate)"
            "$tool" "compress=$candidate" recovery.cpio ramdisk.cpio ||
                fail "cannot compress merged ramdisk";;
        esac
        [ -s ramdisk.cpio ] || fail "empty compressed ramdisk"
        size=$(stat -c %s ramdisk.cpio) || fail "cannot determine ramdisk size"
        if [ "$size" -gt 67108864 ]; then
            progress "$candidate exceeds boot capacity; trying next compatible codec"
            continue
        fi
        estimated=$(boot_working_size unpack.log "$size") ||
            fail "cannot determine candidate boot size"
        if [ "$estimated" -gt 50331648 ]; then
            progress "$candidate boot image is $estimated bytes; trying stronger compression"
            continue
        fi
        # Independently decode the chosen stream and compare the entire CPIO,
        # not just the compressed byte sequence after boot repacking.
        "$tool" decompress ramdisk.cpio decoded.cpio || fail "cannot decode compressed ramdisk"
        cmp recovery.cpio decoded.cpio || fail "compressed ramdisk content mismatch"
        rm -f decoded.cpio
        output_fmt=$trial
        progress "Selected $candidate compression ($estimated bytes boot image)"
        break
    done
    [ -n "$output_fmt" ] || fail "no compatible compression fits the conservative 48 MiB boot limit"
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
    working_size=$(boot_working_size unpack.log) || fail "cannot determine packed boot working size"
    echo "OP6xT: boot working image $working_size bytes (partition padding excluded)"
    [ "$working_size" -le 50331648 ] ||
        fail "boot exceeds conservative 48 MiB OP6/6T working-image limit; no safe compression selected"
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

# Every installation has exactly one target. The booted slot is immutable
# until reboot; neither this function nor the installer activates a slot.
# Recovery OTA callers may request only the opposite slot, via current mode.
# Android callers must supply the target in the verified update_engine plan.
install_slot_policy() {
    case "$3" in _a) inactive=_b;; _b) inactive=_a;; *) return 1;; esac
    case "$1:$2:$4" in
      /tmp:current:|/tmp:install:|/tmp:image:|/tmp:manual-image:)
        printf '%s\n' "$3";;
      /tmp:current:"$inactive")
        printf '%s\n' "$inactive";;
      /data/adb:image:_a|/data/adb:image:_b)
        [ -n "$5" ] || return 1
        case "$6" in
          "idle:$3:$3") [ "$4" = "$3" ] || return 1;;
          "post-ota:$3:$inactive") [ "$4" = "$inactive" ] || return 1;;
          *) return 1;;
        esac
        printf '%s\n' "$4";;
      *) return 1;;
    esac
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
    case "$(getprop ro.boot.project_name):$(getprop ro.boot.project_codename)" in
        17819:|17819:enchilada|:enchilada|18801:|18801:fajita|:fajita) ;;
        *) fail "unsupported or conflicting OnePlus identity";;
    esac
    active=$(getprop ro.boot.slot_suffix)
    plan=${OP6XT_ANDROID_PLAN:-}
    slots=$(install_slot_policy "${OP6XT_WORK_ROOT:-/tmp}" "$entry_mode" "$active" "$selected" "$backup" "$plan") ||
        fail "invalid installation slot policy or missing Android backup"
    if [ "${OP6XT_WORK_ROOT:-/tmp}" = /data/adb ]; then
        . "$(dirname "$0")/op6xt-android-guard.sh" || fail "missing Android OTA guard"
        android_plan_matches "$plan" || fail "OTA or slot changed before preflight"
    fi
    if [ "$slots" = "$active" ]; then
        progress "Installing on active slot: $slots"
    else
        progress "Installing after OTA on inactive slot: $slots"
    fi
    prepare_slot "$slots" || fail "slot preflight failed; no boot image written"
    progress "Preflight complete; selected slot: $slots"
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
    # Revalidate the exact Android OTA plan immediately before any write.
    if [ "${OP6XT_WORK_ROOT:-/tmp}" = /data/adb ]; then
        android_plan_matches "$plan" || fail "OTA or slot changed; no boot image written"
        [ "$(op6xt_sha256 "/dev/block/by-name/boot$slots")" = "$(cat "$work/original$slots.sha256")" ] ||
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
