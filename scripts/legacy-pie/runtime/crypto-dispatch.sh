#!/system/bin/sh
set -eu
role=${1:-}
case "$role" in
 qseecomd) modern=/system/bin/qseecomd; pie=bin/qseecomd;;
 gatekeeper) modern=/system/bin/android.hardware.gatekeeper@1.0-service-qti; pie=bin/hw/android.hardware.gatekeeper@1.0-service-qti;;
 keymaster4) modern=/system/bin/android.hardware.keymaster@4.0-service-qti; pie=bin/hw/android.hardware.keymaster@4.0-service-qti;;
 *) exit 2;;
esac
[ "$(getprop crypto.ready)" = 1 ] || exit 2
case "$(getprop orangefox.op6xt.crypto_profile)" in
 modern) exec "$modern";;
 pie) ;;
 *) exit 2;;
esac
[ "$(getprop orangefox.op6xt.device)" = fajita ] && [ "$(getprop ro.boot.project_name)" = 18801 ] || exit 2
case "$(getprop ro.boot.slot_suffix)" in _a|_b) ;; *) exit 2;; esac
case "$(getprop keymaster_ver)" in 4.0|4.x) ;; *) exit 2;; esac
case "$(getprop orangefox.op6xt.stock_profile):$(getprop ro.build.version.release):$(getprop ro.build.version.security_patch):$(getprop ro.vendor.build.security_patch)" in
 oos10:10:2021-07-01:2021-07-01|oos11:11:2021-11-01:2021-11-01) exec "$modern";;
 oos9:9:*) exec unshare -m /system/bin/op6xt-pie-inner.sh "$pie";;
 *) exit 2;;
esac
