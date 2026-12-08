#!/system/bin/sh
# Inspect a specified installed slot, read-only. Never mount userdata.
set -eu
. /system/bin/op6xt-fbe-common.sh
slot=${1:-}
case "$slot" in _a|_b) ;; *) echo unknown; exit 0;; esac
case "$(getprop fox_dynamic_device)" in
  0) vendor=/dev/block/by-name/vendor$slot;;
  1) vendor=/dev/block/mapper/vendor$slot;;
  *) echo unknown; exit 0;;
esac
[ -b "$vendor" ] || { echo unknown; exit 0; }
disk=$(getprop orangefox.op6xt.fbe_disk)
case "$disk" in v1|v2) ;; *) echo unknown; exit 0;; esac
fs=$(fs_type /dev/block/by-name/userdata)
case "$fs" in ext4|f2fs) ;; *) echo unknown; exit 0;; esac
vf=$(fs_type "$vendor")
work=$(mktemp -d /tmp/op6xt-ota-fbe.XXXXXX) || { echo unknown; exit 0; }
mounted=0
cleanup() {
  if [ "$mounted" = 1 ]; then umount "$work" || return 1; mounted=0; fi
  rmdir "$work" || return 1
}
trap 'cleanup >&2 || true' EXIT
mount_ro "$vf" "$vendor" "$work" 2>/dev/null || { echo unknown; exit 0; }
mounted=1
# A different filesystem entry is not evidence about the current userdata.
target=''
for f in "$work"/etc/fstab.qcom "$work"/etc/fstab.*; do
  [ -f "$f" ] || continue
  target=$(awk -v fs="$fs" '$1 !~ /^#/ && $2=="/data" && $3==fs {n=split($5,a,","); for(i=1;i<=n;i++) if(a[i] ~ /^fileencryption=/) {sub(/^fileencryption=/,"",a[i]); print a[i]; exit}}' "$f")
  [ -z "$target" ] || break
done
cleanup || { echo unknown; exit 1; }
trap - EXIT
expected=$(fbe_version "$target")
[ "$expected" != unknown ] || { echo unknown; exit 0; }
if [ "$disk" != "$expected" ]; then
  printf 'mismatch:%s:%s\n' "$disk" "$expected"
else
  printf 'same-version:%s\n' "$disk"
fi
