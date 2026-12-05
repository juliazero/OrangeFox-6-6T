#!/system/bin/sh
# Identify hardware using bootloader properties, never the build product.
project=$(getprop ro.boot.project_name)
codename=$(getprop ro.boot.project_codename)
case "$project:$codename" in
  17819:|17819:enchilada|:enchilada) device=OnePlus6; model="OnePlus 6"; number=A6003; codename=enchilada; aliases="enchilada, OnePlus6, A6000, A6003" ;;
  18801:|18801:fajita|:fajita) device=OnePlus6T; model="OnePlus 6T"; number=A6013; codename=fajita; aliases="fajita, OnePlus6T, A6010, A6013" ;;
  *) echo "OP6xT: unsupported or conflicting project identity: $project:$codename"; exit 1 ;;
esac
# Publish verified hardware identity even if storage discovery fails.
resetprop orangefox.op6xt.device "$codename" || exit 1
# Normalize only runtime block aliases, never partition contents.
# Linux 4.9 may expose only the bootdevice directory; liblp requires by-name.
resetprop orangefox.op6xt.block_aliases_ready 0 || exit 1
canonical=/dev/block/bootdevice/by-name
alias_dir=/dev/block/by-name
slot=$(getprop ro.boot.slot_suffix)
case "$slot" in _a|_b) ;; *) echo "OP6xT: invalid slot"; exit 1;; esac
ready=0
for attempt in $(seq 1 100); do
  if [ -b "$canonical/boot$slot" ] && [ -b "$canonical/system$slot" ] && [ -b "$canonical/vendor$slot" ] && [ -b "$canonical/userdata" ]; then ready=1; break; fi
  sleep 0.1
done
[ "$ready" = 1 ] || { echo "OP6xT: required physical partitions unavailable"; exit 1; }
if [ ! -e "$alias_dir" ] && [ ! -L "$alias_dir" ]; then
  ln -s "$canonical" "$alias_dir" || exit 1
fi
[ -d "$alias_dir" ] || exit 1
# On 4.9 the directory symlink already exposes every canonical alias.
if [ ! "$alias_dir" -ef "$canonical" ]; then
  for src in "$canonical"/*; do
    [ -b "$src" ] || continue
    name=${src##*/}
    case "$name" in ''|*[!A-Za-z0-9_.-]*) echo "OP6xT: invalid partition alias"; exit 1;; esac
    target="$alias_dir/$name"
    if [ -e "$target" ] || [ -L "$target" ]; then
      [ -b "$target" ] && [ "$src" -ef "$target" ] || { echo "OP6xT: conflicting partition alias $name"; exit 1; }
    else
      ln -s "$src" "$target" || exit 1
    fi
  done
fi
resetprop orangefox.op6xt.block_aliases_ready 1 || exit 1
resetprop ro.build.product "$device"
resetprop ro.display.series "$model"
for namespace in ro.product ro.product.odm ro.product.product ro.product.system_ext ro.product.vendor ro.product.system; do
  resetprop "$namespace.device" "$device"
  resetprop "$namespace.name" "$device"
  resetprop "$namespace.model" "$model"
done
resetprop ro.product.system.model "$number"
resetprop ro.product.system.brand OnePlus
resetprop ro.product.system.manufacturer OnePlus
resetprop orangefox.op6xt.device "$codename"
resetprop ro.twrp.target.devices "$aliases"
echo "OP6xT: $codename ($project)"
