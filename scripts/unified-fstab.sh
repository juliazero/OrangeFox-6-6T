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
cleanup() { if [ "$mounted" = 1 ]; then umount "$work/vendor" || true; fi; }
trap cleanup EXIT
if [ "$dynamic" = 1 ]; then
  vendor=/dev/block/mapper/vendor$slot
  [ -b "/dev/block/mapper/system$slot" ] && [ -b "$vendor" ] || { echo "OP6xT: logical system/vendor mapping failed"; exit 1; }
else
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
actual_fs=$(fs_type "$userdata")
if [ -b "$vendor" ]; then
  vendor_fs=$(fs_type "$vendor")
  if { [ "$vendor_fs" = squashfs ] && mount -t squashfs -o ro "$vendor" "$work/vendor"; } ||
     { [ "$vendor_fs" = erofs ] && mount -t erofs -o ro "$vendor" "$work/vendor"; } ||
     { [ "$vendor_fs" = ext4 ] && mount -t ext4 -o ro,noload "$vendor" "$work/vendor"; }; then
    mounted=1
    for f in "$work"/vendor/etc/fstab.qcom "$work"/vendor/etc/fstab.*; do
      [ -f "$f" ] || continue
      data=$(awk -v actual="$actual_fs" '$1 !~ /^#/ && $2 == "/data" && ($3 == "ext4" || $3 == "f2fs") {if (first=="") first=$0; if ($3==actual) {first=$0; exit}} END {print first}' "$f")
      metadata=$(awk '$1 !~ /^#/ && $2=="/metadata" && $3=="ext4" && $1 ~ /^\/dev\/block\/(bootdevice\/)?by-name\/(logdump|metadata)$/ {print $1 " /metadata ext4 noatime,nosuid,nodev wait,check"; exit}' "$f")
      [ -z "$data" ] || break
    done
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
      *) echo "OP6xT: unsupported or unreadable logical filesystem on $block"; exit 1;;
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
cp "$work/recovery.fstab" /tmp/op6xt-recovery.fstab
