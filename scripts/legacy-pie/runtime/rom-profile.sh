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
# Explicitly select a validated legacy profile or preserve the modern path.
# Unknown older ROMs require separate validation rather than risking key migration.
op6xt_crypto_profile() {
  case "$1:$2:$3" in
    oos9:9:4.0|oos9:9:4.x|oos10:10:4.0|oos10:10:4.x|oos11:11:4.0|oos11:11:4.x) echo pie;;
    unknown:*)
      # Modern ROMs use the upstream crypto path and HAL detection.
      major=${2%%.*}
      case "$major" in ''|*[!0-9]*) return 2;; esac
      [ "$major" -ge 12 ] || return 2
      echo modern;;
    *) return 2;;
  esac
}
