#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source <(sed -n '/^kernel_config_markers() ($/,/^prepare() ($/p' unified-repack.sh | sed '$d')
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
# Mock only the codec executable; all kernel config parsing is production code.
cat > codec <<'EOF'
#!/bin/sh
[ "$1" = decompress ] || exit 1
gzip -dc "$2" > "$3"
EOF
chmod +x codec
tool="$work/codec"
python3 - <<'PY'
import gzip,struct
from pathlib import Path
base=bytearray(128);base[56:60]=b"ARM\x64"
config=b"CONFIG_ARM64=y\nCONFIG_BLK_DEV_INITRD=y\nCONFIG_RD_LZMA=y\n"
def make(name,body,duplicate=False,raw=False):
 b=bytes(base)+b"\0IKCFG_ST"+gzip.compress(body,mtime=0)+b"IKCFG_ED\0"
 if duplicate:b+=b"IKCFG_ST\0"
 Path(name).write_bytes(b if raw else gzip.compress(b,mtime=0))
make("supported",config)
make("gzip-lzma",config+b"CONFIG_RD_GZIP=y\n")
make("gzip-conflict",config+b"CONFIG_RD_GZIP=y\n# CONFIG_RD_GZIP is not set\n")
make("supported-other",config+b"CONFIG_LOCALVERSION=\"-custom\"\n")
make("raw",config,raw=True)
make("unsupported",config.replace(b"CONFIG_RD_LZMA=y",b"# CONFIG_RD_LZMA is not set"))
make("conflict",config+b"# CONFIG_RD_LZMA is not set\n")
make("no-initrd",config.replace(b"CONFIG_BLK_DEV_INITRD=y",b"# CONFIG_BLK_DEV_INITRD is not set"))
make("duplicate",config,True)
Path("missing").write_bytes(gzip.compress(base))
Path("broken").write_bytes(gzip.compress(bytes(base)+b"\0IKCFG_ST\x1f\x8bgarbageIKCFG_ED\0"))
PY
cases=0
for scanner in native busybox; do
    unset OP6XT_BUSYBOX
    if [ "$scanner" = busybox ]; then
        OP6XT_BUSYBOX=$(command -v busybox) || { echo "BusyBox not installed; cannot run portable scanner tests"; exit 1; }
    fi
    for image in supported supported-other raw; do
        kernel_supports_lzma "$work/$image" || { echo "Rejected $scanner $image"; exit 1; }
        cases=$((cases+1))
    done
    for image in unsupported conflict no-initrd duplicate missing broken; do
        if kernel_supports_lzma "$work/$image"; then echo "Accepted $scanner $image"; exit 1; fi
        cases=$((cases+1))
    done
done
# Capability detection and deterministic compression selection.
[ "$(kernel_compression_capabilities "$work/gzip-lzma")" = "$(printf 'gzip\nlzma')" ]; cases=$((cases+1))
[ "$(kernel_compression_capabilities "$work/gzip-conflict")" = lzma ]; cases=$((cases+1))
check_candidates() {
    [ "$(compression_candidates "$1" "$2" | paste -sd ' ' -)" = "$3" ]
    cases=$((cases+1))
}
both=$(printf 'gzip\nlzma')
check_candidates gzip "$both" "lzma1 lzma2 lzma gzip"
check_candidates lzma "$both" "lzma1 lzma2 lzma gzip"
check_candidates gzip "" gzip
check_candidates gzip gzip gzip
check_candidates lzma "" "lzma1 lzma2 lzma"
check_candidates lz4_legacy "" lz4_legacy
check_candidates xz "$both" "lzma1 lzma2 lzma gzip xz"
check_candidates lz4 "$both" "lzma1 lzma2 lzma gzip lz4"
check_candidates gzip lzma "lzma1 lzma2 lzma gzip"
check_candidates lzma gzip "lzma1 lzma2 lzma gzip"
check_candidates lz4_legacy gzip "gzip lz4_legacy"
check_candidates xz lzma "lzma1 lzma2 lzma xz"
if compression_candidates unknown "$both"; then exit 1; fi; cases=$((cases+1))

# Detect recovery-as-boot by contents, not OS version or old markers.
printf 'os_version=12.0.0\ncmdline=androidboot.hardware=qcom\n' > header
printf '%s\n' init init.recovery.qcom.rc res system/bin/init system/bin/recovery system/etc/recovery.fstab > original.list
native_sar_layout; cases=$((cases+1))
printf 'twres\n' >> original.list
native_sar_layout; cases=$((cases+1))
printf 'os_version=17.0.0\n' > header
native_sar_layout; cases=$((cases+1))
printf 'cmdline=androidboot.super_partition=system\n' >> header
if native_sar_layout; then exit 1; fi; cases=$((cases+1))
printf 'os_version=17.0.0\n' > header
printf '%s\n' init system/bin/recovery system/etc/twrp.flags twres > original.list
native_sar_layout; cases=$((cases+1))
printf 'op6xt-boot-layout\n' >> original.list
native_sar_layout; cases=$((cases+1))
printf '%s\n' init system/bin/recovery > original.list
if native_sar_layout; then exit 1; fi; cases=$((cases+1))
printf '%s\n' init system/etc/twrp.flags > original.list
if native_sar_layout; then exit 1; fi; cases=$((cases+1))
printf '%s\n' system/bin/recovery system/etc/twrp.flags > original.list
if native_sar_layout; then exit 1; fi; cases=$((cases+1))
printf 'os_version=8.1.0\n' > header
printf '%s\n' init sbin/recovery etc/recovery.fstab > original.list
native_sar_layout; cases=$((cases+1))
# Working size is based on the actual boot header, not partition padding.
cat > boot.log <<'EOF'
HEADER_VER      [1]
KERNEL_SZ       [22867955]
RAMDISK_SZ      [20223708]
SECOND_SZ       [0]
RECOV_DTBO_SZ   [0]
PAGESIZE        [4096]
EOF
expected=$((4096 + (22867955 + 4095) / 4096 * 4096 + (20223708 + 4095) / 4096 * 4096))
[ "$(boot_working_size boot.log)" = "$expected" ]; cases=$((cases+1))
[ "$expected" -lt 50331648 ]; cases=$((cases+1))
[ "$(boot_working_size boot.log 24868278)" = "$((4096 + (22867955 + 4095) / 4096 * 4096 + (24868278 + 4095) / 4096 * 4096))" ]; cases=$((cases+1))
[ "$(boot_working_size boot.log 31771578)" -gt 50331648 ]; cases=$((cases+1))
if boot_working_size boot.log 67108865; then exit 1; fi; cases=$((cases+1))
if boot_working_size boot.log invalid; then exit 1; fi; cases=$((cases+1))
sed -i 's/20223708/31771578/' boot.log
[ "$(boot_working_size boot.log)" -gt 50331648 ]; cases=$((cases+1))
printf 'RAMDISK_SZ [10]\n' >>boot.log
if boot_working_size boot.log; then exit 1; fi; cases=$((cases+1))
sed -i '$d;s/PAGESIZE        \[4096\]/PAGESIZE        [0]/' boot.log
if boot_working_size boot.log; then exit 1; fi; cases=$((cases+1))
echo "GENERIC_KERNEL_POLICY_PASS $cases cases"