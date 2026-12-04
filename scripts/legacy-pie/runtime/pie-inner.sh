#!/system/bin/sh
set -eu
[ "$(getprop crypto.ready)" = 1 ] &&
[ "$(getprop orangefox.op6xt.crypto_profile)" = pie ] &&
[ "$(getprop orangefox.op6xt.device)" = fajita ] &&
[ "$(getprop ro.boot.project_name)" = 18801 ] &&
[ "$(getprop ro.build.version.release)" = 9 ] || exit 2
case "$(getprop keymaster_ver)" in 4.0|4.x) ;; *) exit 2;; esac
case "$1" in
 bin/qseecomd|bin/hw/android.hardware.gatekeeper@1.0-service-qti|bin/hw/android.hardware.keymaster@4.0-service-qti) ;;
 *) exit 2;;
esac
root=/system/etc/op6xt-pie
busybox mount --make-rprivate /
for lib in android.hardware.gatekeeper@1.0-impl-qti.so android.hardware.keymaster@3.0-impl-qti.so; do
 [ -f "/vendor/lib64/hw/$lib" ] && [ -f "$root/lib64/hw/$lib" ] || exit 2
 busybox mount -o bind "$root/lib64/hw/$lib" "/vendor/lib64/hw/$lib"
done
export LD_LIBRARY_PATH="$root/lib64:$root/lib64/hw:/system/lib64:/vendor/lib64"
exec "$root/$1"
