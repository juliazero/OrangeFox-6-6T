#!/usr/bin/env bash
set -eo pipefail
if [[ "$(uname -s)" != Linux || "$(id -u)" == 0 ]]; then
  echo "Use a non-root Linux build host." >&2; exit 1
fi
tree="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${1:-$HOME/fox_12.1}"
device="${2:-fajita}"
case "$device" in fajita|enchilada) ;; *) echo "Invalid device: $device" >&2; exit 1;; esac
kernel="${3:-4.19}"
case "$kernel" in 4.9|4.19) ;; *) echo "Invalid kernel: $kernel" >&2; exit 1;; esac
mkdir -p "$root"
root="$(realpath "$root")"
if [[ $(df -Pk "$root" | awk 'NR==2 {print $4}') -lt 60000000 && ! -d "$root/.repo" ]]; then
  echo "Need at least 60 GB free for a new build checkout." >&2; exit 1
fi
command -v repo >/dev/null || { echo "Install Android repo first." >&2; exit 1; }
syncdir="$HOME/OrangeFox_sync/sync"
if [[ ! -d "$syncdir/.git" ]]; then
  git clone https://gitlab.com/OrangeFox/sync.git "$syncdir"
fi
if [[ ! -f "$root/build/envsetup.sh" || ! -d "$root/vendor/recovery/.git" ]]; then
  (cd "$syncdir"; bash orangefox_sync.sh --branch 12.1 --path "$root")
fi
dest="$root/device/oneplus/$device"
mkdir -p "$dest"
# Clear only generated product files when changing kernel variants.
rm -f "$dest/ofox_enchilada.mk" "$dest/prebuilt/Image.gz-dtb"
# Do not sync phone diagnostics or boot backups to the source checkout.
(cd "$tree"; git ls-files -z -- Android.bp Android.mk AndroidProducts.mk BoardConfig.mk device.mk ofox_fajita.mk vendorsetup.sh system.prop bootctrl gpt-utils prebuilt recovery | tar --null -T - -cf -) | (cd "$dest"; tar -xf -)
python3 "$tree/scripts/configure_device.py" "$dest" "$device" "$kernel"
cd "$root"
export FOX_BUILD_DEVICE="$device"
source build/envsetup.sh
source "device/oneplus/$device/vendorsetup.sh"
lunch "ofox_${device}-eng"
mka bootimage 2>&1 | tee "$tree/build-$device-$kernel.log"
output="$tree/build-output/$device/$kernel"
mkdir -p "$output"
find "out/target/product/$device" -maxdepth 1 -type f \( -name 'OrangeFox*.img' -o -name 'OrangeFox*.zip' -o -name 'boot.img' \) -exec cp -v {} "$output/" \;
test -s "$output/boot.img" || find "$output" -name 'OrangeFox*.img' | grep -q .
(cd "$output"; find . -maxdepth 1 -type f \( -name "*.img" -o -name "*.zip" \) -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
