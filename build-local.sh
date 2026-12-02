#!/usr/bin/env bash
set -eo pipefail
if [[ "$(uname -s)" != Linux || "$(id -u)" == 0 ]]; then
  echo "Use a non-root Linux build host." >&2; exit 1
fi
tree="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${1:-$HOME/fox_12.1}"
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
dest="$root/device/oneplus/fajita"
mkdir -p "$dest"
# Do not sync phone diagnostics or boot backups to the source checkout.
(cd "$tree"; git ls-files -z | tar --null -T - -cf -) | (cd "$dest"; tar -xf -)
cd "$root"
export FOX_BUILD_DEVICE=fajita
source build/envsetup.sh
source device/oneplus/fajita/vendorsetup.sh
lunch ofox_fajita-eng
mka bootimage 2>&1 | tee "$tree/build.log"
mkdir -p "$tree/build-output"
find out/target/product/fajita -maxdepth 1 -type f \( -name 'OrangeFox*.img' -o -name 'OrangeFox*.zip' -o -name 'boot.img' \) -exec cp -v {} "$tree/build-output/" \;
test -s "$tree/build-output/boot.img" || find "$tree/build-output" -name 'OrangeFox*.img' | grep -q .
(cd "$tree/build-output"; sha256sum ./*.img ./*.zip 2>/dev/null > SHA256SUMS || sha256sum ./*.img > SHA256SUMS)
