#!/system/bin/sh
# Read only the active ROM's vendor fstab. Do not mount or modify userdata.
set -eu
dynamic="$1"
slot=$(getprop ro.boot.slot_suffix)
case "$slot" in _a|_b) ;; *) echo "OP6xT: invalid slot"; exit 1;; esac
base=/etc/recovery.fstab
[ -r "$base" ] || base=/system/etc/recovery.fstab
[ -r "$base" ] || exit 1
flags=/etc/twrp.flags
[ -r "$flags" ] || flags=/system/etc/twrp.flags
[ -r "$flags" ] || exit 1
work=/tmp/op6xt-fstab
mkdir -p "$work/vendor"
if [ ! -f "$work/static.flags" ]; then cp "$flags" "$work/static.flags"; fi
if [ ! -f "$work/static.prop.default" ]; then cp /prop.default "$work/static.prop.default"; fi
mounted=0
system_mounted=0
cleanup() {
  if [ "$system_mounted" = 1 ]; then umount "$work/system" || true; fi
  if [ "$mounted" = 1 ]; then umount "$work/vendor" || true; fi
}
fail() { echo "OP6xT: $*; starting diagnostic recovery"; exit 1; }
warn() { echo "OP6xT: $*; partition omitted"; setprop orangefox.op6xt.fs_warning 1; }
mount_ro() {
  case "$1" in
    ext4) mount -t ext4 -o ro,noload "$2" "$3";;
    erofs|squashfs) mount -t "$1" -o ro "$2" "$3";;
    *) return 1;;
  esac
}
trap cleanup EXIT
if [ "$dynamic" = 1 ]; then
  vendor=/dev/block/mapper/vendor$slot
  system=/dev/block/mapper/system$slot
  [ -b "$system" ] && [ -b "$vendor" ] || fail "logical system/vendor mapping failed"
else
  system=/dev/block/by-name/system$slot
  vendor=/dev/block/bootdevice/by-name/vendor$slot
  [ -b "$vendor" ] || vendor=/dev/block/by-name/vendor$slot
fi
# Recovery ships BusyBox blkid, which does not implement -s/-o.
fs_type() {
  blkid "$1" 2>/dev/null | sed -n 's/.*[[:space:]]TYPE="\([^"]*\)".*/\1/p' | head -n 1
}
data=""
metadata=""
userdata=/dev/block/bootdevice/by-name/userdata
[ -b "$userdata" ] || fail "userdata block device unavailable"
actual_fs=$(fs_type "$userdata")
# An empty probe can be a new filesystem or metadata-encrypted userdata.
# A positive unsupported type must never be treated as ext4/F2FS.
case "$actual_fs" in ''|ext4|f2fs) ;; *) fail "unsupported userdata filesystem: $actual_fs";; esac
[ -b "$system" ] && [ -b "$vendor" ] || fail "required ROM partitions unavailable"
mkdir -p "$work/system"
system_fs=$(fs_type "$system")
mount_ro "$system_fs" "$system" "$work/system" || fail "cannot read system ($system_fs)"
system_mounted=1
umount "$work/system" || fail "cannot unmount system probe"
system_mounted=0
if [ -b "$vendor" ]; then
  vendor_fs=$(fs_type "$vendor")
  if mount_ro "$vendor_fs" "$vendor" "$work/vendor"; then
    mounted=1
    for f in "$work"/vendor/etc/fstab.qcom "$work"/vendor/etc/fstab.*; do
      [ -f "$f" ] || continue
      data=$(awk -v actual="$actual_fs" '$1 !~ /^#/ && $2 == "/data" && ($3 == "ext4" || $3 == "f2fs") {if (first=="") first=$0; if ($3==actual) {first=$0; exit}} END {print first}' "$f")
      metadata=$(awk '$1 !~ /^#/ && $2=="/metadata" && $3=="ext4" && $1 ~ /^\/dev\/block\/(bootdevice\/)?by-name\/(logdump|metadata)$/ {print $1 " /metadata ext4 noatime,nosuid,nodev wait,check"; exit}' "$f")
      [ -z "$data" ] || break
    done
  else
    fail "cannot read vendor ($vendor_fs)"
  fi
fi
if [ -n "$data" ]; then
  # Only import userdata filesystem and encryption-related flags, not device paths,
  # mount commands, or formatting directives from the installed ROM.
  echo "$data" | awk '{
    n=split($5,a,","); flags="wait,check";
    for(i=1;i<=n;i++) if(a[i] ~ /^(fileencryption=|forceencrypt=|encryptable=|metadata_encryption=|keydirectory=|reservedsize=)/ || a[i] ~ /^(quota|fsverity|wrappedkey|inlinecrypt_optimized)$/) flags=flags "," a[i];
    opts="noatime,nosuid,nodev,discard"; if ($4 ~ /(^|,)inlinecrypt(,|$)/) opts=opts ",inlinecrypt";
    print "/dev/block/bootdevice/by-name/userdata /data " $3 " " opts " " flags
  }' > "$work/data"
  echo "OP6xT: using installed ROM userdata fstab"
else
  case "$(uname -r)" in
    4.9.*) awk '$2=="/data" {gsub("aes-256-xts:aes-256-cts:v2,fsverity,quota","ice:aes-256-cts,quota,reservedsize=512M"); print}' "$base" > "$work/data" ;;
    4.19.*) awk '$2=="/data" {print}' "$base" > "$work/data" ;;
    *) echo "OP6xT: unknown kernel and unavailable ROM fstab"; exit 1 ;;
  esac
  echo "OP6xT: WARNING: fallback encryption configuration; decryption not guaranteed"
fi
[ -s "$work/data" ] || exit 1
awk '$2!="/data" {print}' "$base" > "$work/recovery.fstab"
cat "$work/data" >> "$work/recovery.fstab"
if [ -n "$metadata" ]; then
  set -- $metadata
  [ ! -b "$1" ] || echo "$metadata" >> "$work/recovery.fstab"
fi
if [ "$dynamic" = 1 ]; then
  # Never expose raw system/vendor image flashing on retrofit dynamic devices.
  awk '$1!="/system" && $1!="/vendor" && $1!="/system_image" && $1!="/vendor_image" {print}' "$work/static.flags" > "$work/flags"
  for part in system vendor product system_ext odm; do
    block="/dev/block/mapper/$part$slot"
    [ -b "$block" ] || continue
    fs=$(fs_type "$block")
    case "$fs" in
      erofs|squashfs|ext4) ;;
      *) warn "unsupported or unreadable logical filesystem on $block"; continue;;
    esac
    # Use fstab v2: Process_Fstab invokes Prepare_Super_Volume for
    # logical entries here, not for entries left over from twrp.flags.
    printf '%s /%s %s ro wait,slotselect,logical,first_stage_mount\n' "$part" "$part" "$fs" >> "$work/recovery.fstab"
  done
  cp "$work/flags" "$flags"
else
  cp "$work/static.flags" "$work/flags"
  for part in system vendor; do
    block="/dev/block/by-name/$part$slot"
    [ -b "$block" ] || continue
    fs=$(fs_type "$block")
    if [ "$fs" = erofs ] || [ "$fs" = squashfs ]; then
      awk -v part="/$part" -v fs="$fs" '$1==part {$2=fs; gsub(/;wipeingui/,""); $0=$0 ";fsflags=ro;canbewiped=0"} {print}' "$work/flags" > "$work/flags.next"
      mv "$work/flags.next" "$work/flags"
    fi
  done
  cp "$work/flags" "$flags"
fi
cleanup
mounted=0
system_mounted=0
trap - EXIT
cp "$work/recovery.fstab" /tmp/op6xt-recovery.fstab.new
mv /tmp/op6xt-recovery.fstab.new /tmp/op6xt-recovery.fstab
