#!/system/bin/sh
# Identify hardware using bootloader properties, never the build product.
project=$(getprop ro.boot.project_name)
codename=$(getprop ro.boot.project_codename)
case "$project:$codename" in
  17819:|17819:enchilada|:enchilada) device=OnePlus6; model="OnePlus 6"; number=A6003; codename=enchilada; aliases="enchilada, OnePlus6, A6000, A6003" ;;
  18801:|18801:fajita|:fajita) device=OnePlus6T; model="OnePlus 6T"; number=A6013; codename=fajita; aliases="fajita, OnePlus6T, A6010, A6013" ;;
  *) echo "OP6xT: unsupported or conflicting project identity: $project:$codename"; exit 1 ;;
esac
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
