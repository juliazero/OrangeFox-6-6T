#!/usr/bin/env bash
set -Eeo pipefail
trap 'rc=$?; echo "ERROR: stage=${stage:-setup} line=$LINENO status=$rc" >&2; exit "$rc"' ERR
if [[ "$(uname -s)" != Linux || "$(id -u)" == 0 ]]; then
  echo "Use a non-root Linux build host." >&2; exit 1
fi
tree="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Android envsetup can prepend older Python wrappers to PATH.
PYTHON3="${ORANGEFOX_PYTHON3:-/usr/bin/python3}"
"$PYTHON3" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ required"'
root="${1:-$HOME/fox_12.1}"
device="${2:-fajita}"
case "$device" in fajita|enchilada) ;; *) echo "Invalid device: $device" >&2; exit 1;; esac
kernel="${3:-4.19}"
case "$kernel" in 4.9|4.19) ;; *) echo "Invalid kernel: $kernel" >&2; exit 1;; esac
mkdir -p "$root"
root="$(realpath "$root")"
echo "=== Disk before sync ==="; df -h "$root"
stage=check-disk
if [[ $(df -Pk "$root" | awk 'NR==2 {print $4}') -lt 60000000 && ! -d "$root/.repo" ]]; then
  echo "Need at least 60 GB free for a new build checkout." >&2; exit 1
fi
command -v repo >/dev/null || { echo "Install Android repo first." >&2; exit 1; }
syncdir="$HOME/OrangeFox_sync/sync"
if [[ ! -d "$syncdir/.git" ]]; then
  stage=clone-sync-tool
  git clone --depth 1 https://gitlab.com/OrangeFox/sync.git "$syncdir"
  git -C "$syncdir" rev-parse HEAD
fi
if [[ ! -f "$root/.orangefox-sync-ok" || ! -f "$root/build/envsetup.sh" || ! -d "$root/vendor/recovery/.git" || ! -d "$root/bootable/recovery/.git" ]]; then
  stage=sync-source
  # The upstream helper uses all CPUs for parallel downloads and aborts
  # immediately on transient fetch errors. Limit concurrency and retry
  # only repo sync, never the source patches.
  "$PYTHON3" "$tree/scripts/prepare_sync.py" "$syncdir/orangefox_sync.sh"
  (cd "$syncdir"; bash orangefox_sync.sh --branch 12.1 --path "$root")
  df -h "$root"
  test -f "$root/build/envsetup.sh"
  test -d "$root/vendor/recovery/.git"
  test -d "$root/bootable/recovery/.git"
  touch "$root/.orangefox-sync-ok"
fi
if [[ "${4:-}" == --sync-only ]]; then exit 0; fi
if [[ "${ORANGEFOX_UNIFIED:-0}" == 1 ]]; then
  export ORANGEFOX_LEGACY_RUNTIME="${ORANGEFOX_LEGACY_RUNTIME:-1}"
fi
# Do not accidentally produce a non-legacy build from a legacy-patched tree.
if [[ -f "$root/bootable/recovery/.op6xt-legacy-pie-stage.json" && "${ORANGEFOX_LEGACY_RUNTIME:-0}" != 1 ]]; then
  echo "Legacy-patched source tree: enable ORANGEFOX_LEGACY_RUNTIME=1 or use a clean checkout." >&2
  exit 1
fi
stage=configure-device
dest="$root/device/oneplus/$device"
mkdir -p "$dest"
# Clear only generated product files when changing kernel variants.
rm -f "$dest/ofox_fajita.mk" "$dest/ofox_enchilada.mk" "$dest/ofox_op6xt.mk" "$dest/prebuilt/Image.gz-dtb"
# Do not sync phone diagnostics or boot backups to the source checkout.
(cd "$tree"; git ls-files -z -- Android.bp Android.mk AndroidProducts.mk BoardConfig.mk device.mk ofox_op6xt.mk vendorsetup.sh system.prop bootctrl gpt-utils prebuilt recovery | tar --null -T - -cf -) | (cd "$dest"; tar -xf -)
"$PYTHON3" "$tree/scripts/configure_device.py" "$dest" "$device" "$kernel"
if [[ "${ORANGEFOX_UNIFIED:-0}" == 1 ]]; then
  "$PYTHON3" "$tree/scripts/prepare_shared_gutters.py" "$root" --restore
  "$PYTHON3" "$tree/scripts/prepare_unified.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_repack_progress.py" "$root"
  "$PYTHON3" "$tree/scripts/build_fast_lzma.py" "$root" "$dest/recovery/root/system/bin/op6xt-fast-lzma"
  "$PYTHON3" "$tree/scripts/prepare_cpu_rendering.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_rom_identity.py" "$root"
  # Include the stock-ROM crypto profiles in the production unified build.
  if [[ "${ORANGEFOX_LEGACY_RUNTIME:-0}" == 1 ]]; then
    "$PYTHON3" "$tree/scripts/prepare_legacy_runtime.py" "$root"
    "$PYTHON3" "$tree/scripts/install_legacy_runtime.py" "$root" "$dest"
  fi
  "$PYTHON3" "$tree/scripts/prepare_root_addons.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_super_backup.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_rom_version.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_super_restore.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_super_dual_slot.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_diagnostic_startup.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_pie_de.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_stock_format.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_fastbootd.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_crypto_startup.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_crypto_failure.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_km_readiness.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_km3_legacy.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_diagnostic_adb.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_fbe_policy_probe.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_ota_fbe_check.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_sideload_performance.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_sideload_cleanup.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_sideload_usb.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_sideload_progress.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_sideload_buffers.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_theme_color_order.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_ui_layout.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_glyph_clipping.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_text_layout.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_shared_gutters.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_edge_gestures.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_touch_endpoints.py" "$root"
  "$PYTHON3" "$tree/scripts/prepare_minui_relink.py" "$root"
  "$PYTHON3" "$tree/scripts/root_addons.py" "$root/.op6xt-assets"
  bash -c 'source "$1"; test "$FOX_VANILLA_BUILD:$OF_SUPPORT_ALL_BLOCK_OTA_UPDATES:$OF_SUPPORT_ALL_PAYLOAD_OTA_UPDATES:$OF_DONT_PATCH_ON_FRESH_INSTALLATION" = "0:1:1:1"' _ "$dest/vendorsetup.sh"
fi
cd "$root"
export FOX_BUILD_DEVICE="$device"
# Reuse intermediate outputs for the same product in CI.
if [[ "${ORANGEFOX_INCREMENTAL:-0}" == 1 ]]; then
  export OUT_DIR="$root/out-$device"
else
  export OUT_DIR="$root/out-$device-$kernel"
fi
# Remove final artifacts only, never intermediate objects.
product_dir="$OUT_DIR/target/product/$device"
if [[ -d "$product_dir" ]]; then
  find "$product_dir" -maxdepth 1 -type f \( -name 'OrangeFox*.img' -o -name 'OrangeFox*.zip' -o -name 'boot.img' \) -delete
fi
# Android's envsetup uses non-zero tests and optional commands as normal
# control flow. Do not propagate our strict shell options or ERR trap into it.
# Validate actual setup results and check lunch/build status explicitly.
stage=envsetup
trap - ERR
set +e +E +o pipefail
source build/envsetup.sh
# Some upstream envsetup revisions return the status of an optional test.
# Functions, rather than the last optional command, are the setup contract.
if ! declare -F lunch >/dev/null || ! declare -F mka >/dev/null; then
  echo "Android envsetup did not define lunch/mka" >&2
  exit 1
fi
stage=device-env
source "device/oneplus/$device/vendorsetup.sh"
if [[ $? != 0 ]]; then
  echo "Device vendorsetup failed" >&2
  exit 1
fi
if [[ "${ORANGEFOX_UNIFIED:-0}" == 1 ]]; then
  export FOX_USE_SPECIFIC_MAGISK_ZIP="$root/.op6xt-assets/Magisk-v31.1.apk"
  export FOX_MOVE_MAGISK_INSTALLER_TO_RAMDISK=0
  export FOX_DELETE_MAGISK_ADDON=0
fi
stage=lunch
lunch "ofox_${device}-eng"
rc=$?
if [[ "$rc" != 0 || "$TARGET_PRODUCT" != "ofox_${device}" ]]; then
  echo "Lunch failed: rc=$rc TARGET_PRODUCT=$TARGET_PRODUCT" >&2
  exit 1
fi
stage=compile
mka -j"${ORANGEFOX_JOBS:-4}" bootimage
rc=$?
if [[ "$rc" != 0 ]]; then
  echo "Android build failed: rc=$rc" >&2
  exit "$rc"
fi
set -Eeo pipefail
trap 'rc=$?; echo "ERROR: stage=${stage:-setup} line=$LINENO status=$rc" >&2; exit "$rc"' ERR
stage=collect
if [[ "${ORANGEFOX_UNIFIED:-0}" == 1 ]]; then
  "$PYTHON3" "$tree/scripts/verify_relinked_minui.py" "$product_dir"
fi
output="$tree/build-output/$device/$kernel"
mkdir -p "$output"
if [[ "${ORANGEFOX_UNIFIED:-0}" == 1 ]]; then
  "$PYTHON3" "$tree/scripts/root_addons.py" "$output/.root-addons" --source "$root/.op6xt-assets"
fi
find "$OUT_DIR/target/product/$device" -maxdepth 1 -type f \( -name 'OrangeFox*.img' -o -name 'OrangeFox*.zip' -o -name 'boot.img' \) -exec cp -v {} "$output/" \;
test -s "$output/boot.img" || find "$output" -name 'OrangeFox*.img' | grep -q .
(cd "$output"; find . -maxdepth 1 -type f \( -name "*.img" -o -name "*.zip" \) -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
