# Shared ROM identity classifier. Input files are taken from read-only mounted ROM.
# Output: validated stock identity, or unknown. Never infer stock identity from vendor alone.
op6xt_stock_identity() {
  [ "$#" = 5 ] || return 2
  project=$1; layout=$2; sysp=$3; venp=$4; manifest=$5
  [ "$project" = 18801 ] && [ "$layout" = 0 ] || { echo unknown; return 0; }
  [ -f "$sysp" ] && [ -f "$venp" ] && [ -f "$manifest" ] || { echo unknown; return 0; }
  syshash=$(sha256sum "$sysp" | cut -d ' ' -f1) || return 2
  venhash=$(sha256sum "$venp" | cut -d ' ' -f1) || return 2
  manhash=$(sha256sum "$manifest" | cut -d ' ' -f1) || return 2
  case "$syshash:$venhash:$manhash" in
    efe7b7381101c8655e9a20a8c80a977461ec0c0d3e1524734b957ff3ced63b1f:a35f0df3e03a158543a27bc38998b717fb1412b7a3ae8791ab33829046abe321:54771b81cc6ee1882bbb4a60a9a67c15b3c0cbded00170f954c36732a9e2498f) echo oos9;;
    73975035f59b40f89b04fa755d031fe83a292cef2464a3542ca6b0c99f97c384:52e3674bb46b51befd45a9115540de812de56e05717bc2767de514d7c5f0aa39:0783ad1e988b03b4a20e99b7e7dce17c0226539ae49922b19bb6ac9cc3fa1f08) echo oos10;;
    77a929162a6d3a11c6b0bbed3cb43ab52812aa891e7d1a97979dfbc86ee951ff:1f7c1b463124fd091b841133cab580ce8ee0e9652bdde3799a535effdf53de74:cfce3e8e437b66aa9426b8e0c7965ae338508caeed6f3123cbc85eaf13b8e51b) echo oos11;;
    *) echo unknown;;
  esac
}
# Recognize exact static LOS device/vendor combinations (LOS16 candidate).
# This is a candidate crypto profile, not a stock OxygenOS identity.
op6xt_legacy_custom_identity() {
  [ "$#" = 5 ] || return 2
  [ "$1:$2" = 18801:0 ] || { echo unknown; return 0; }
  [ -f "$3" ] && [ -f "$4" ] && [ -f "$5" ] || { echo unknown; return 0; }
  local shash vhash mhash
  shash=$(sha256sum "$3" | cut -d ' ' -f1) || return 2
  vhash=$(sha256sum "$4" | cut -d ' ' -f1) || return 2
  mhash=$(sha256sum "$5" | cut -d ' ' -f1) || return 2
  case "$shash:$vhash:$mhash" in
    8e73d95f28a621777f72df3d1922a9ba09666f9e650382a127431730930c845f:a35f0df3e03a158543a27bc38998b717fb1412b7a3ae8791ab33829046abe321:54771b81cc6ee1882bbb4a60a9a67c15b3c0cbded00170f954c36732a9e2498f) echo los16;;
    2ec45bc2cbe1d9cf4042be170791e9fa685e2d9c9717fcc98d51b3da12e078dd:52e3674bb46b51befd45a9115540de812de56e05717bc2767de514d7c5f0aa39:0783ad1e988b03b4a20e99b7e7dce17c0226539ae49922b19bb6ac9cc3fa1f08) echo los17;;
    3c18f222a20966a0483438756e387a6554a8318f19715e02932c99ce5cf1700c:1f7c1b463124fd091b841133cab580ce8ee0e9652bdde3799a535effdf53de74:cfce3e8e437b66aa9426b8e0c7965ae338508caeed6f3123cbc85eaf13b8e51b) echo los18;;
    *) echo unknown;;
  esac
}
# Explicitly select a validated legacy profile or preserve the modern path.
# Unknown older ROMs require separate validation rather than risking key migration.
op6xt_crypto_profile() {
  case "$1:$2:$3" in
    oos9:9:4.0|oos9:9:4.x|oos10:10:4.0|oos10:10:4.x|oos11:11:4.0|oos11:11:4.x) echo pie;;
    los16:9:4.0|los16:9:4.x) echo pie;;
    los17:10:4.0|los17:10:4.x) echo pie;;
    los18:11:4.0|los18:11:4.x) echo modern;;
    unknown:*)
      # Modern ROMs use the upstream crypto path and HAL detection.
      major=${2%%.*}
      case "$major" in ''|*[!0-9]*) return 2;; esac
      [ "$major" -ge 12 ] || return 2
      echo modern;;
    *) return 2;;
  esac
}

# Verified component compatibility, independent of the installed system fingerprint.
# The complete Pie HAL bundle is checked; an unknown component is not executable.
# The legacy vendor manifest defines the HIDL interface/transport contract.
op6xt_pie_hal_compatible() {
  [ "$#" = 9 ] || return 2
  case "$1:$2:$3:$4:$5" in
    18801:0:9:28:4.0|18801:0:9:28:4.x) ;;
    *) return 1;;
  esac
  [ "$6" = 2018-09-05 ] || return 1
  [ -d "$7" ] && [ -f "$8" ] && [ -f "$9" ] || return 1
  [ "$(sha256sum "$8" | cut -d ' ' -f1)" = 54771b81cc6ee1882bbb4a60a9a67c15b3c0cbded00170f954c36732a9e2498f ] || return 1
  local root=$7 sums=$9
  (cd "$root" && sha256sum -c "$sums" >/dev/null 2>&1) || return 1
}
# Return backend and policy independently of the informational ROM identity.
op6xt_choose_crypto_backend() {
  [ "$#" = 4 ] || return 2
  if [ "$4" = verified ]; then
    case "$2:$3" in 9:4.0|9:4.x) echo pie-vendor:pie; return 0;; esac
    return 2
  fi
  # The old Pie HAL is never loaded without a positively verified bundle.
  case "$1:$2" in oos9:9|los16:9|unknown:9) return 2;; esac
  local policy
  policy=$(op6xt_crypto_profile "$1" "$2" "$3") || return 2
  echo "packaged:$policy"
}
