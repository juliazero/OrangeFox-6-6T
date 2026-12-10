#!/system/bin/sh
# OP6xT: bind decryption to the installed ROM's real version before starting
# QSEE/Keymaster. Never guess a patch level and never mount userdata here.
set -eu
log() { echo "OP6xT crypto: $*" >> /tmp/recovery.log; }
fail() { log "$*; crypto.ready remains 0"; exit 2; }
setprop crypto.ready 0 || exit 2
setprop orangefox.op6xt.crypto_profile none || exit 2
setprop orangefox.op6xt.stock_profile unknown || exit 2
setprop orangefox.op6xt.crypto_identity unknown || exit 2
setprop orangefox.op6xt.crypto_backend none || exit 2
setprop orangefox.op6xt.legacy_store_ready 0 || exit 2
case "$(getprop ro.boot.slot_suffix)" in
  _a|_b) slot=$(getprop ro.boot.slot_suffix);;
  *) fail "invalid active slot";;
esac
case "$(getprop fox_dynamic_device)" in
  0) blocks=/dev/block/by-name;;
  1) blocks=/dev/block/mapper;;
  *) fail "partition layout not established";;
esac
[ -b "$blocks/system$slot" ] && [ -b "$blocks/vendor$slot" ] ||
  fail "system/vendor block devices unavailable"
command -v resetprop >/dev/null || fail "resetprop unavailable"
work=$(mktemp -d /tmp/op6xt-crypto.XXXXXX) || fail "cannot create mount directories"
sys_mounted=0
ven_mounted=0
cleanup() {
  if [ "$ven_mounted" = 1 ]; then umount "$work/vendor" || return 1; ven_mounted=0; fi
  if [ "$sys_mounted" = 1 ]; then umount "$work/system" || return 1; sys_mounted=0; fi
  rmdir "$work/vendor" "$work/system" "$work" || return 1
}
trap 'cleanup || true' EXIT
mkdir "$work/system" "$work/vendor" || fail "cannot create mount directories"
mount_ro() {
  fs=$(blkid "$1" 2>/dev/null | sed -n 's/.*[[:space:]]TYPE="\([^"]*\)".*/\1/p' | head -n 1)
  case "$fs" in
    ext4) mount -t ext4 -o ro,noload "$1" "$2";;
    erofs|squashfs) mount -t "$fs" -o ro "$1" "$2";;
    *) return 1;;
  esac
}
mount_ro "$blocks/system$slot" "$work/system" || fail "system read-only mount failed"
sys_mounted=1
mount_ro "$blocks/vendor$slot" "$work/vendor" || fail "vendor read-only mount failed"
ven_mounted=1
system_props="$work/system/system/build.prop"
[ -f "$system_props" ] || system_props="$work/system/build.prop"
vendor_props="$work/vendor/build.prop"
[ -f "$vendor_props" ] || vendor_props="$work/vendor/etc/build.prop"
[ -r "$system_props" ] && [ -r "$vendor_props" ] || fail "ROM build.prop unavailable"
read_prop() {
  # 1 = absent, 2 = malformed or conflicting. Never treat bad metadata as
  # an absent property or silently reuse the recovery build's patch level.
  awk -F= -v key="$1" '$1==key {
    v=substr($0,index($0,"=")+1);
    if(found && value!=v) conflict=1;
    value=v; found=1
  } END {
    if(conflict || (found && value=="")) exit 2;
    if(!found) exit 1;
    print value
  }' "$2"
}
release=$(read_prop ro.build.version.release "$system_props") || fail "missing or invalid OS release"
system_patch=$(read_prop ro.build.version.security_patch "$system_props") || fail "missing or invalid system patch"
printf '%s\n' "$release" | grep -Eq '^[0-9]+(\.[0-9]+){0,2}$' || fail "invalid OS release"
vendor_patch=""
vendor_patch_present=1
if vendor_patch=$(read_prop ro.vendor.build.security_patch "$vendor_props"); then
  :
else
  rc=$?
  [ "$rc" = 1 ] || fail "malformed vendor patch"
  # Keymaster 3 on pre-Pie Oreo did not require a separate vendor SPL.
  # Only permit its actual absence for a ROM explicitly detected as KM3,
  # and only if a KM3 service is packaged. Do not fabricate a date.
  case "$release:$(getprop keymaster_ver)" in
    8.0:3.0|8.0.*:3.0|8.1:3.0|8.1.*:3.0)
      [ -x /system/bin/android.hardware.keymaster@3.0-service-qti ] ||
        fail "Oreo Keymaster 3 service is not packaged"
      vendor_patch_present=0
      ;;
    *) fail "missing vendor patch";;
  esac
fi
valid_patch() {
  printf '%s\n' "$1" | grep -Eq '^20[0-8][0-9]-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'
}
valid_patch "$system_patch" || fail "invalid system patch level"
if [ "$vendor_patch_present" = 1 ]; then
  valid_patch "$vendor_patch" || fail "invalid vendor patch level"
fi
# The classifier runs while the real system and vendor are mounted read-only.
. /system/bin/op6xt-rom-profile.sh
vendor_manifest="$work/vendor/etc/vintf/manifest.xml"
if [ "$(getprop orangefox.op6xt.device)" = enchilada ] && [ ! -f "$vendor_manifest" ]; then
  vendor_manifest="$work/vendor/manifest.xml"
fi
identity=$(op6xt_stock_identity "$(getprop ro.boot.project_name)" "$(getprop fox_dynamic_device)" "$system_props" "$vendor_props" "$vendor_manifest") || fail "ROM identity check failed"
crypto_identity="$identity"
if [ "$identity" = unknown ] && { [ "$release" = 9 ] || [ "$release" = 10 ] || [ "$release" = 11 ]; }; then
  crypto_identity=$(op6xt_legacy_custom_identity "$(getprop ro.boot.project_name)" "$(getprop fox_dynamic_device)" "$system_props" "$vendor_props" "$vendor_manifest") || fail "custom ROM identity check failed"
fi
# System checksums are descriptive, not the Pie backend selection criterion.
# A vendor component set must match the shipped integrity manifest before use.
pie_hal=unverified
if [ "$release" = 9 ]; then
  sdk=$(read_prop ro.build.version.sdk "$system_props") || fail "missing or invalid SDK"
  if op6xt_pie_hal_compatible "$(getprop ro.boot.project_name)" "$(getprop fox_dynamic_device)" "$release" "$sdk" "$(getprop keymaster_ver)" "$vendor_patch" "$work/vendor" "$work/vendor/etc/vintf/manifest.xml" /system/etc/op6xt-pie.sha256; then
    pie_hal=verified
  fi
fi
if [ "$crypto_identity" = los17 ]; then
  [ "$system_patch:$vendor_patch" = 2021-04-05:2021-07-01 ] || fail "LOS17 patch level mismatch"
  [ "$(read_prop ro.build.version.sdk "$system_props")" = 29 ] || fail "LOS17 SDK mismatch"
fi
if [ "$crypto_identity" = los18 ]; then
  [ "$system_patch:$vendor_patch" = 2022-04-05:2021-11-01 ] || fail "LOS18 patch level mismatch"
fi
km3_generation=none
case "$crypto_identity" in
 enchilada-*) km3_generation=$(op6xt_km3_generation "$crypto_identity" "$release" "$(getprop keymaster_ver)") || fail "legacy identity/release mismatch";;
esac
setprop orangefox.op6xt.km3_generation none || fail "cannot reset KM3 generation"
# A manifest entry for a missing service can block Keystore2 indefinitely.
# Do not start crypto on unknown or mismatched HAL versions.
case "$(getprop orangefox.op6xt.device):$(getprop keymaster_ver)" in
 enchilada:3.0)
   [ -x /system/bin/android.hardware.keymaster@3.0-service-qti ] || fail "KM3 service absent"
   cmp -s /vendor/etc/op6xt-manifest-km3.xml /vendor/etc/vintf/manifest.xml || fail "KM3 manifest not selected before hwservicemanager"
   if [ "$km3_generation" = none ]; then
   # Match the exact HAL service and implementation against the known bundle.
   [ "$(sha256sum "$work/vendor/bin/hw/android.hardware.keymaster@3.0-service-qti" | cut -d ' ' -f1)" = abff9bbe80a19b63d1f268abe1e03442ed839b3d4648de9208764c7fc2db04a0 ] || fail "unverified KM3 vendor service"
   [ "$(sha256sum "$work/vendor/lib64/hw/android.hardware.keymaster@3.0-impl-qti.so" | cut -d ' ' -f1)" = 16ee6adb05c0d5753fa6add9ec2330a341cc3949561cc4050b22ab92e801958a ] || fail "unverified KM3 vendor implementation"
   else
     /system/bin/op6xt-stage-km3.sh "$work/vendor" "$km3_generation" || fail "legacy KM3 bundle staging failed"
   fi
   ;;
 fajita:4.0|fajita:4.x)
   cmp -s /vendor/etc/op6xt-manifest-km4.xml /vendor/etc/vintf/manifest.xml || fail "KM4 manifest mismatch"
   ;;
 *) fail "unsupported or mismatched device Keymaster version";;
esac
if [ "$km3_generation" != none ]; then
  case "$crypto_identity" in enchilada-los18) selection=km3-vendor:modern;; *) selection=km3-vendor:pie;; esac
  setprop orangefox.op6xt.km3_generation "$km3_generation" || fail "cannot set KM3 generation"
else
  selection=$(op6xt_choose_crypto_backend "$crypto_identity" "$release" "$(getprop keymaster_ver)" "$pie_hal") || fail "unsupported crypto capabilities"
fi
backend=${selection%%:*}
profile=${selection#*:}
if [ "$backend" = pie-vendor ]; then
  /system/bin/op6xt-stage-pie.sh "$work/vendor" || fail "Pie bundle staging failed"
fi
cleanup || fail "cannot unmount ROM partitions"
trap - EXIT
sync_prop() {
  resetprop "$1" "$2" || fail "resetprop failed for $1"
  [ "$(getprop "$1")" = "$2" ] || fail "property mismatch for $1"
}
sync_prop ro.build.version.release "$release"
sync_prop ro.build.version.security_patch "$system_patch"
if [ "$vendor_patch_present" = 1 ]; then
  sync_prop ro.vendor.build.security_patch "$vendor_patch"
else
  # Preserve the absence of the property in the installed Oreo ROM.
  if [ -n "$(getprop ro.vendor.build.security_patch)" ]; then
    resetprop --delete ro.vendor.build.security_patch || fail "cannot clear recovery vendor patch"
  fi
  [ -z "$(getprop ro.vendor.build.security_patch)" ] || fail "vendor patch property still present"
fi
# The recovery prop file is RAM-backed. Keep it consistent with the live
# property service, as the upstream Qualcomm script also does.
[ -f /prop.default ] || fail "recovery prop.default missing"
tmp_prop=$(mktemp /tmp/op6xt-props.XXXXXX) || fail "cannot stage recovery properties"
awk -F= -v rel="$release" -v sys="$system_patch" -v ven="$vendor_patch" -v has_ven="$vendor_patch_present" '
  $1=="ro.build.version.release" || $1=="ro.build.version.security_patch" ||
  $1=="ro.vendor.build.security_patch" {next}
  {print}
  END {print "ro.build.version.release=" rel; print "ro.build.version.security_patch=" sys; if (has_ven==1) print "ro.vendor.build.security_patch=" ven}
' /prop.default > "$tmp_prop" || fail "cannot update recovery property file"
cat "$tmp_prop" > /prop.default || fail "cannot write recovery property file"
rm -f "$tmp_prop"
log "ROM release=$release system=$system_patch vendor=${vendor_patch:-absent}"
setprop orangefox.op6xt.stock_profile "$identity" || fail "cannot set ROM profile"
setprop orangefox.op6xt.crypto_identity "$crypto_identity" || fail "cannot set crypto identity"
setprop orangefox.op6xt.crypto_profile "$profile" || fail "cannot set crypto profile"
setprop orangefox.op6xt.crypto_backend "$backend" || fail "cannot set crypto backend"
log "selected stock=$identity identity=$crypto_identity crypto=$profile backend=$backend verified-pie-hal=$pie_hal"
setprop crypto.ready 1 || fail "cannot enable crypto services"
