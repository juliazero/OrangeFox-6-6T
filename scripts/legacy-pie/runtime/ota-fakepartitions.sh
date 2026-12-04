#!/system/bin/sh
# Scoped full-OTA backing files for the two absent fajita GPT partitions.
set -eu
fail(){ echo "OP6xT OTA: $*" >&2; exit 1; }
[ "$#" -ge 2 ] || fail 'missing arguments'
mode=$1; pid=$2; shift 2
case "$pid" in ''|*[!0-9]*) fail 'invalid owner';; esac
[ "$pid" -gt 1 ] || fail 'invalid owner'
[ "$(getprop ro.bootmode)" = recovery ] && [ "$(getprop ro.boot.project_name)" = 18801 ] || fail 'wrong device'
state=/tmp/op6xt-ota-fake
base=/dev/block/bootdevice/by-name
check_data(){
 [ "$(getprop twrp.decrypt.done)" = true ] || fail 'decrypt /data before installing this OTA'
 awk '$2=="/data" && $4 ~ /^rw(,|$)/ {ok=1} END{exit !ok}' /proc/mounts || fail 'data is not mounted writable'
 [ ! -L /data ] || fail 'unexpected data path'
}
case "$mode" in
prepare)
 [ "$#" = 4 ] || fail 'invalid prepare arguments'
 slot=$1; name=$2; size=$3; oldsize=$4
 case "$slot:$(getprop ro.boot.slot_suffix)" in _a:_b|_b:_a) ;; *) fail 'invalid inactive slot';; esac
 case "$name" in reserve|india) ;; *) fail 'unsupported partition';; esac
 [ "$(getprop fox_dynamic_device)" = 0 ] || fail 'dynamic layout'
 # A real GPT partition takes precedence; never replace it.
 if [ -b "$base/$name$slot" ] && [ -b "/dev/block/by-name/$name$slot" ]; then
   [ "$base/$name$slot" -ef "/dev/block/by-name/$name$slot" ] || fail 'conflicting block aliases'
   case "$(readlink -f "$base/$name$slot")" in /dev/block/loop*|/dev/loop*) fail 'unexpected pre-existing loop';; /dev/block/sd*) exit 0;; *) fail 'unexpected block alias';; esac
 fi
 [ "$oldsize" = 0 ] || fail 'incremental OTA for absent partition is unsupported'
 case "$size" in ''|*[!0-9]*) fail 'invalid size';; esac
 # mksh's built-in numeric comparisons truncate at 32 bits. AWK represents
 # these bounded integers exactly, including the 4 GiB upper limit.
 awk -v n="$size" 'BEGIN {exit !(length(n)<=10 && n+0>=4096 && n+0<=4294967296 && n%512==0)}' || fail "unsupported image size: $size"
 check_data
 dir=/data/$name; original="$dir/$name.img"; stage="$dir/.op6xt-ota-$pid.img"
 [ ! -L "$dir" ] && [ ! -L "$original" ] || fail 'unexpected backing path'
 [ ! -e "$dir" ] || [ -d "$dir" ] || fail 'invalid backing directory'
 [ ! -e "$original" ] || [ -f "$original" ] || fail 'invalid original image'
 [ ! -e "$stage" ] && [ ! -L "$stage" ] || fail 'stale staging image; inspect before retrying'
 [ -z "$(losetup -j "$original")" ] || fail 'original image is in use'
 for d in "$base" /dev/block/by-name; do
   alias="$d/$name$slot"
   if [ -L "$alias" ]; then [ "$(readlink "$alias")" = "$original" ] || fail 'conflicting alias';
   else [ ! -e "$alias" ] || fail 'conflicting path'; fi
 done
 umask 077
 if [ ! -e "$state" ]; then mkdir "$state" || fail 'OTA transaction busy'; printf '%s\n' "$pid" > "$state/owner"; fi
 [ -d "$state" ] && [ ! -L "$state" ] && [ "$(cat "$state/owner")" = "$pid" ] || fail 'another OTA transaction exists'
 [ ! -e "$state/$name" ] || fail 'duplicate partition'
 mkdir -p "$dir"; mkdir "$state/$name"; printf '%s\n' "$slot" > "$state/$name/slot"
 # Preallocate disk space without touching the previous image.
 : > "$stage"; chmod 0600 "$stage"
 fallocate -l "$size" "$stage" || fail 'cannot allocate OTA backing image'
 [ "$(stat -c %s "$stage")" = "$size" ] || fail 'backing size mismatch'
 loop=$(losetup -f); case "$loop" in /dev/block/loop[0-9]*|/dev/loop[0-9]*) ;; *) fail 'invalid loop';; esac
 [ -b "$loop" ] || fail 'loop missing'
 losetup "$loop" "$stage" || fail 'cannot attach loop'
 printf '%s\n' "$loop" > "$state/$name/loop"
 [ "$(blockdev --getsize64 "$loop")" = "$size" ] || fail 'loop size mismatch'
 for d in "$base" /dev/block/by-name; do
   alias="$d/$name$slot"
   if [ -L "$alias" ] && [ "$(readlink "$alias")" = "$original" ]; then rm "$alias"; fi
   if [ ! -e "$alias" ] && [ ! -L "$alias" ]; then ln -s "$loop" "$alias"; fi
   [ -b "$alias" ] && [ "$alias" -ef "$loop" ] || fail 'cannot install loop alias'
 done
 echo "OP6xT OTA: prepared $name$slot ($size bytes)"
 ;;
finish)
 [ "$#" = 1 ] || fail 'invalid finish arguments'; result=$1
 case "$result" in success|failure) ;; *) fail 'invalid result';; esac
 [ -e "$state" ] || exit 0
 [ -d "$state" ] && [ ! -L "$state" ] && [ "$(cat "$state/owner")" = "$pid" ] || fail 'foreign OTA transaction'
 check_data
 sync
 # Disconnect verified aliases and loop devices before publishing images.
 for name in reserve india; do
   record="$state/$name"; [ -d "$record" ] || continue
   slot=$(cat "$record/slot"); case "$slot" in _a|_b) ;; *) fail 'invalid recorded slot';; esac
   dir=/data/$name; original="$dir/$name.img"; stage="$dir/.op6xt-ota-$pid.img"
   [ ! -L "$dir" ] && [ ! -L "$stage" ] && [ ! -L "$original" ] || fail 'unsafe cleanup path'
   if [ -f "$record/loop" ]; then
     loop=$(cat "$record/loop"); case "$loop" in /dev/block/loop[0-9]*|/dev/loop[0-9]*) ;; *) fail 'invalid recorded loop';; esac
     losetup -j "$stage" | grep -q "^$loop:" || fail 'loop ownership changed'
     for d in "$base" /dev/block/by-name; do
       alias="$d/$name$slot"
       if [ -L "$alias" ] && [ "$alias" -ef "$loop" ]; then rm "$alias"; fi
     done
     losetup -d "$loop" || fail 'cannot detach loop'
     rm "$record/loop"
   fi
   [ -z "$(losetup -j "$stage")" ] || fail 'stage still in use'
 done
 for name in reserve india; do
   record="$state/$name"; [ -d "$record" ] || continue
   dir=/data/$name; original="$dir/$name.img"; stage="$dir/.op6xt-ota-$pid.img"
   if [ "$result" = success ]; then
     [ -f "$stage" ] || fail 'missing verified image'
     mv -f "$stage" "$original" || fail 'cannot publish verified image'
   else
     rm -f "$stage"
   fi
   rm "$record/slot"; rmdir "$record"
 done
 sync
 rm "$state/owner"; rmdir "$state"
 echo "OP6xT OTA: backing image transaction $result"
 ;;
*) fail 'unknown operation';;
esac
