#!/system/bin/sh
set -eu
role=${1:-}
case "$role" in
 qseecomd) modern=/system/bin/qseecomd; pie=bin/qseecomd;;
 gatekeeper) modern=/system/bin/android.hardware.gatekeeper@1.0-service-qti; pie=bin/hw/android.hardware.gatekeeper@1.0-service-qti;;
 keymaster3) [ "$(getprop orangefox.op6xt.device)" = enchilada ] && [ "$(getprop keymaster_ver)" = 3.0 ] || exit 2; modern=/system/bin/android.hardware.keymaster@3.0-service-qti; pie=unused;;
 keymaster4) modern=/system/bin/android.hardware.keymaster@4.0-service-qti; pie=bin/hw/android.hardware.keymaster@4.0-service-qti;;
 *) exit 2;;
esac
[ "$(getprop crypto.ready)" = 1 ] || exit 2
backend=$(getprop orangefox.op6xt.crypto_backend)
profile=$(getprop orangefox.op6xt.crypto_profile)
if [ "$backend" = km3-vendor ]; then
 [ "$(getprop orangefox.op6xt.device)" = enchilada ] && [ "$(getprop ro.boot.project_name)" = 17819 ] || exit 2
 case "$role" in keymaster3) target=bin/hw/android.hardware.keymaster@3.0-service-qti;; qseecomd|gatekeeper) target=$pie;; *) exit 2;; esac
 exec unshare -m /system/bin/op6xt-km3-inner.sh "$(getprop orangefox.op6xt.km3_generation)" "$target"
fi
case "$backend:$profile" in
 packaged:modern) exec "$modern";;
 packaged:pie|pie-vendor:pie) ;;
 *) exit 2;;
esac
[ "$(getprop orangefox.op6xt.device)" = fajita ] && [ "$(getprop ro.boot.project_name)" = 18801 ] || exit 2
case "$(getprop ro.boot.slot_suffix)" in _a|_b) ;; *) exit 2;; esac
case "$(getprop keymaster_ver)" in 4.0|4.x) ;; *) exit 2;; esac
case "$backend" in
 pie-vendor)
   [ "$(getprop ro.build.version.release)" = 9 ] || exit 2
   [ "$(getprop ro.vendor.build.security_patch)" = 2018-09-05 ] || exit 2
   (cd /system/etc/op6xt-pie && sha256sum -c /system/etc/op6xt-pie.sha256 >/dev/null) || exit 2
   exec unshare -m /system/bin/op6xt-pie-inner.sh "$pie";;
 packaged)
   # Keep the already validated OOS10/11 compatibility policy unchanged.
   case "$(getprop orangefox.op6xt.crypto_identity):$(getprop ro.build.version.release):$(getprop ro.build.version.security_patch):$(getprop ro.vendor.build.security_patch)" in
     oos10:10:2021-07-01:2021-07-01|los17:10:2021-04-05:2021-07-01|oos11:11:2021-11-01:2021-11-01) exec "$modern";;
     *) exit 2;;
   esac;;
 *) exit 2;;
esac
