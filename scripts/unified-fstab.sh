#!/system/bin/sh
# Inspect active ROM fstab and userdata read-only; never modify userdata.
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
. /system/bin/op6xt-fbe-common.sh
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
# Read real installed OS metadata, not recovery's own SDK/SPL properties.
setprop orangefox.op6xt.rom_spl ""
setprop orangefox.op6xt.rom_sdk ""
for propfile in "$work/system/system/build.prop" "$work/system/build.prop"; do
  [ -f "$propfile" ] || continue
  spl=$(awk -F= '$1=="ro.build.version.security_patch"{print $2; exit}' "$propfile")
  sdk=$(awk -F= '$1=="ro.build.version.sdk"{print $2; exit}' "$propfile")
  case "$spl" in ????-??-??) setprop orangefox.op6xt.rom_spl "$spl";; esac
  case "$sdk" in [0-9][0-9]) setprop orangefox.op6xt.rom_sdk "$sdk";; esac
  break
done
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
# Read-only policy audit. Never infer disk format from Android or kernel version.
setprop orangefox.op6xt.fbe_disk unknown
setprop orangefox.op6xt.fbe_target unknown
setprop orangefox.op6xt.fbe_mismatch 0
setprop orangefox.op6xt.ext4_warning 0
setprop orangefox.op6xt.fs_blocked 0
target=$(awk '{n=split($5,a,","); for(i=1;i<=n;i++) if(a[i] ~ /^fileencryption=/) {sub(/^fileencryption=/,"",a[i]); print a[i]; exit}}' "$work/data")
expected=$(fbe_version "$target")
setprop orangefox.op6xt.fbe_target "$expected"
if [ "$actual_fs" = ext4 ] && command -v tune2fs >/dev/null; then
  features=$(tune2fs -l "$userdata" 2>/dev/null | sed -n 's/^Filesystem features:[[:space:]]*//p')
  for feature in verity casefold; do
    case " $features " in
      *" $feature "*)
        if [ ! -e "/sys/fs/ext4/features/$feature" ]; then
          echo "OP6xT: userdata ext4 feature $feature may be unsupported by this kernel; do not clear it automatically"
          setprop orangefox.op6xt.ext4_warning 1
        fi;;
    esac
  done
fi
if [ "$actual_fs" = ext4 ] && command -v fscryptpolicyget >/dev/null; then
  mkdir -p "$work/userdata-ro"
  if mount_ro ext4 "$userdata" "$work/userdata-ro"; then
    observed=unknown
    for name in bootchart misc system system_de/0 user_de/0 media/0; do
      path="$work/userdata-ro/$name"
      [ -d "$path" ] && [ ! -L "$path" ] || continue
      version=$(fscryptpolicyget --version-only "$path" 2>/dev/null || true)
      case "$version" in v1|v2) ;; *) continue;; esac
      case "$observed" in
        unknown) observed="$version";;
        "$version") ;;
        *) observed=mixed; break;;
      esac
    done
    umount "$work/userdata-ro" || fail "cannot unmount read-only userdata probe"
    setprop orangefox.op6xt.fbe_disk "$observed"
    echo "OP6xT: userdata FBE policy=$observed; installed ROM expects=$expected"
    case "$observed:$expected" in
      v1:v2|v2:v1)
        setprop orangefox.op6xt.fbe_mismatch 1
        echo "OP6xT: incompatible FBE policy; userdata will remain locked; back up using a compatible ROM or explicitly Format Data";;
      mixed:*) echo "OP6xT: mixed FBE policies; manual investigation required";;
    esac
  else
    echo "OP6xT: read-only userdata policy probe unavailable"
    if [ "$(getprop orangefox.op6xt.ext4_warning)" = 1 ]; then
      # A missing sysfs feature alone is not proof; a failed RO mount is.
      setprop orangefox.op6xt.fs_blocked 1
      setprop orangefox.op6xt.crypto_blocked 1
      echo "OP6xT: incompatible userdata filesystem; no further mount or key operations. Use a compatible kernel or explicitly Format Data."
    fi
  fi
fi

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
