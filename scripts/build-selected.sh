#!/usr/bin/env bash
set -eo pipefail
root="${1:?Android source root required}"
devices="${2:-both}"
kernels="${3:-both}"
case "$devices" in both|fajita|enchilada) ;; *) exit 2;; esac
case "$kernels" in both|4.9|4.19) ;; *) exit 2;; esac
tree="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$tree"
# Only CI-generated trees may be removed; never overwrite existing device trees.
for device in fajita enchilada; do
  if [[ -e "$root/device/oneplus/$device" ]]; then
    echo "Refusing to overwrite an existing device tree: $device" >&2
    exit 1
  fi
done
for device in fajita enchilada; do
  [[ "$devices" == both || "$devices" == "$device" ]] || continue
  for kernel in 4.9 4.19; do
    [[ "$kernels" == both || "$kernels" == "$kernel" ]] || continue
    log="build-$device-$kernel.log"
    if ! bash build-local.sh "$root" "$device" "$kernel" 2>&1 | tee "$log"; then
      echo "::error::Build failed for $device kernel $kernel; stopping remaining variants."
      exit 1
    fi
    if ! python3 scripts/verify_images.py "build-output/$device/$kernel" "$kernel" 2>&1 | tee -a "$log"; then
      echo "::error::Image verification failed for $device kernel $kernel; stopping remaining variants."
      exit 1
    fi
    if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
      echo "ok_${device}_${kernel/./_}=true" >> "$GITHUB_OUTPUT"
    fi
    if [[ "${ORANGEFOX_INCREMENTAL:-0}" != 1 ]]; then
      rm -rf "$root/out-$device-$kernel"
    fi
    df -h "$root"
    ccache --show-stats || true
  done
  # The source tree was absent before this script ran. Remove it so envsetup
  # cannot source two conflicting device-specific vendorsetup.sh files.
  rm -rf "$root/device/oneplus/$device"
  if [[ "${ORANGEFOX_INCREMENTAL:-0}" == 1 ]]; then
    rm -rf "$root/out-$device"
  fi
done
