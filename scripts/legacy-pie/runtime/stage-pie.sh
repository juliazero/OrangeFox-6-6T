#!/system/bin/sh
# Stage the verified Pie HAL from the installed ROM; never write to vendor/userdata.
set -eu
[ "$#" = 1 ]; src=$1
case "$src" in /tmp/op6xt-crypto.*/vendor) ;; *) exit 2;; esac
[ "$(getprop ro.boot.project_name)" = 18801 ]
[ "$(getprop fox_dynamic_device)" = 0 ]
[ -d "$src" ] && [ ! -L "$src" ]
root=/system/etc/op6xt-pie
[ ! -L "$root" ]
# A retry can reuse a previously verified RAM copy.
if [ -d "$root" ]; then
 (cd "$root" && sha256sum -c /system/etc/op6xt-pie.sha256 >/dev/null) && exit 0
 exit 2
fi
w=$(mktemp -d /system/etc/op6xt-pie-stage.XXXXXX)
trap 'rm -rf "$w"' EXIT
while read -r hash path; do
 case "$path" in bin/qseecomd|bin/hw/*.so|bin/hw/*-service-qti|lib64/*.so|lib64/hw/*.so) ;; *) exit 2;; esac
 case "$path" in *..*|/*) exit 2;; esac
 [ -f "$src/$path" ]; [ "$(sha256sum "$src/$path" | cut -d ' ' -f1)" = "$hash" ]
 mkdir -p "$w/${path%/*}"; cp "$src/$path" "$w/$path"
 case "$path" in bin/*) chmod 0755 "$w/$path";; *) chmod 0644 "$w/$path";; esac
done </system/etc/op6xt-pie.sha256
(cd "$w" && sha256sum -c /system/etc/op6xt-pie.sha256 >/dev/null)
mv "$w" "$root"
trap - EXIT
