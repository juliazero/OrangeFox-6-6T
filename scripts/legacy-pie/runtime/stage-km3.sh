#!/system/bin/sh
set -eu
[ "$#" = 2 ]
src=$1; generation=$2
case "$src" in /tmp/op6xt-crypto.*/vendor) ;; *) exit 2;; esac
case "$generation" in oos8|oos9|oos10|oos11) ;; *) exit 2;; esac
[ "$(getprop orangefox.op6xt.device)" = enchilada ]
[ "$(getprop ro.boot.project_name)" = 17819 ]
[ "$(getprop keymaster_ver)" = 3.0 ]
[ "$(getprop fox_dynamic_device)" = 0 ]
[ -d "$src" ] && [ ! -L "$src" ]
sums=/system/etc/op6xt-km3-$generation.sha256
root=/system/etc/op6xt-km3-$generation
[ ! -L "$root" ]
if [ -d "$root" ]; then
 (cd "$root" && sha256sum -c "$sums" >/dev/null) && exit 0
 exit 2
fi
w=$(mktemp -d /system/etc/op6xt-km3-stage.XXXXXX)
trap 'rm -rf "$w"' EXIT
while read -r hash path; do
 case "$path" in bin/qseecomd|bin/hw/*-service-qti|lib64/*.so|lib64/hw/*.so) ;; *) exit 2;; esac
 case "$path" in *..*|/*) exit 2;; esac
 [ -f "$src/$path" ] && [ ! -L "$src/$path" ]
 [ "$(sha256sum "$src/$path" | cut -d ' ' -f1)" = "$hash" ]
 mkdir -p "$w/$(dirname "$path")"
 cp "$src/$path" "$w/$path"
 case "$path" in bin/*) chmod 0755 "$w/$path";; *) chmod 0644 "$w/$path";; esac
done < "$sums"
(cd "$w" && sha256sum -c "$sums" >/dev/null)
mv "$w" "$root"
trap - EXIT
