#!/system/bin/sh
set -eu
[ "$#" = 2 ]
[ "$(getprop crypto.ready)" = 1 ]
[ "$(getprop orangefox.op6xt.device)" = enchilada ]
[ "$(getprop ro.boot.project_name)" = 17819 ]
[ "$(getprop keymaster_ver)" = 3.0 ]
[ "$(getprop orangefox.op6xt.crypto_backend)" = km3-vendor ]
generation=$1
[ "$(getprop orangefox.op6xt.km3_generation)" = "$generation" ]
case "$generation" in oos8|oos9|oos10|oos11) ;; *) exit 2;; esac
case "$2" in bin/qseecomd|bin/hw/android.hardware.keymaster@3.0-service-qti|bin/hw/android.hardware.gatekeeper@1.0-service-qti) ;; *) exit 2;; esac
root=/system/etc/op6xt-km3-$generation
(cd "$root" && sha256sum -c "/system/etc/op6xt-km3-$generation.sha256" >/dev/null)
busybox mount --make-rprivate /
for lib in android.hardware.gatekeeper@1.0-impl-qti.so android.hardware.keymaster@3.0-impl-qti.so; do
 [ -f "/vendor/lib64/hw/$lib" ] && [ -f "$root/lib64/hw/$lib" ]
 busybox mount -o bind "$root/lib64/hw/$lib" "/vendor/lib64/hw/$lib"
done
export LD_LIBRARY_PATH="$root/lib64:$root/lib64/hw:/system/lib64:/vendor/lib64"
exec "$root/$2"
