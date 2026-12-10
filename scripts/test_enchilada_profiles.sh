#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/legacy-pie/runtime/rom-profile.sh
root=diagnostics/enchilada-legacy-remote
if [ "$#" -gt 0 ]; then root=$1; fi
for item in 'oos8 8.1.0 oos8' 'oos9 9 oos9' 'los16 9 oos9' 'oos10 10 oos10' 'los17 10 oos10' 'oos11 11 oos11' 'los18 11 oos11'; do
 read -r identity release generation <<< "$item"
 [[ "$(op6xt_km3_generation "enchilada-$identity" "$release" 3.0)" = "$generation" ]]
 if op6xt_km3_generation "enchilada-$identity" "$release" 4.0; then exit 1; fi
 if op6xt_km3_generation "$identity" "$release" 3.0; then exit 1; fi
 if op6xt_km3_generation "enchilada-$identity" 17 3.0; then exit 1; fi
done
if op6xt_km3_generation enchilada-los15 8.1.0 3.0; then exit 1; fi
echo ENCHILADA_KM3_ROUTING_PASS
if [[ "$root" == --routing-only ]]; then exit 0; fi
check() {
 local fn=$1 system=$2 vendor=$3 expected=$4
 local a="$root/$system/system/build.prop" b="$root/$vendor/vendor/build.prop" c="$root/$vendor/vendor/etc/vintf/manifest.xml"
 [[ "$("$fn" 17819 0 "$a" "$b" "$c")" = "$expected" ]]
 [[ "$("$fn" 18801 0 "$a" "$b" "$c")" = unknown ]]
 [[ "$("$fn" 17819 1 "$a" "$b" "$c")" = unknown ]]
 if op6xt_choose_crypto_backend "$expected" 11 3.0 unverified; then
   echo "Untested legacy crypto profile was enabled: $expected" >&2; exit 1
 fi
}
for n in oos8 oos9 oos10 oos11; do check op6xt_stock_identity "$n" "$n" "enchilada-$n"; done
check op6xt_legacy_custom_identity los16 oos9 enchilada-los16
check op6xt_legacy_custom_identity los17 oos10 enchilada-los17
check op6xt_legacy_custom_identity los18 oos11 enchilada-los18
[[ "$(op6xt_legacy_custom_identity 17819 0 "$root/los18/system/build.prop" "$root/oos10/vendor/build.prop" "$root/oos10/vendor/etc/vintf/manifest.xml")" = unknown ]]
echo "ENCHILADA_PROFILE_TESTS_PASS"
