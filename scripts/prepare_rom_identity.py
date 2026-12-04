from pathlib import Path
import sys
root=Path(sys.argv[1])
cpp=root/'bootable/recovery/twrp-functions.cpp'
sh=root/'vendor/recovery/FoxExtras/sbin/foxstart.sh'
def patch(s,a,b):
    if b in s:return s
    if s.count(a)!=1:raise ValueError(a)
    return s.replace(a,b,1)
s=cpp.read_text()
# The release-label stage extends the completed identity transformation.
if 'const string label = version.empty() ? custom : custom + " " + version;' in s and 'orangefox.op6xt.rom_version' in sh.read_text():
    sys.exit(0)
a=s.find('const int sdk_asize=11;'); b=s.index('\n}',a) if a>=0 else -1

new='''   switch (sdk) {
      case 26: return "Android 8.0";
      case 27: return "Android 8.1";
      case 28: return "Android 9";
      case 29: return "Android 10";
      case 30: return "Android 11";
      case 31: return "Android 12";
      case 32: return "Android 12L";
      default:
         if (sdk >= 33 && sdk <= 38) return "Android " + std::to_string(sdk - 20);
         return "Android (SDK " + std::to_string(sdk) + ")";
   }'''
if new not in s:
    assert a>=0
    s=s[:a]+new+s[b:]
a='gui_msg(Msg("fox_custom_rom=* Custom ROM (SDK:{1}, {2})")(rom_sdk)(sdknum_to_text(rom_sdk).c_str()));'
b='''const string oxygen = TWFunc::Fox_Property_Get("orangefox.op6xt.oxygen_name");
         if (!oxygen.empty())
             gui_print("* %s (SDK:%d, %s)\\n", oxygen.c_str(), rom_sdk, sdknum_to_text(rom_sdk).c_str());
         else
             '''+a
s=patch(s,a,b)
t=sh.read_text()
a='''      [ -n "$V_PROP" ] && tmp3=$(file_getprop "$V_PROP" "ro.vendor.build.version.sdk")\x20
      [ -z "$tmp3" ] && ttmp3=$(file_getprop "$PROP" "ro.build.version.sdk")
      [ -z "$tmp3" ] && tmp3=$(file_getprop "$PROP" "ro.system.build.version.sdk")'''
b='''      tmp3=$(file_getprop "$PROP" "ro.build.version.sdk")
      [ -z "$tmp3" ] && tmp3=$(file_getprop "$PROP" "ro.system.build.version.sdk")
      # Do not use vendor SDK for the installed Android version.'''
t=patch(t,a,b)
a='''   PROP="$OUR_TMP/system_build_prop"
   umount $S > /dev/null 2>&1'''
b='''   PROP="$OUR_TMP/system_build_prop"
   local ext_prop="$OUR_TMP/op6xt_system_ext_build_prop"
   local oem_prop="$OUR_TMP/op6xt_oem_build_prop"
   rm -f "$ext_prop" "$oem_prop"
   for candidate in "$S/system/etc/buildinfo/oem_build.prop" "$S/etc/buildinfo/oem_build.prop"; do
      [ -f "$candidate" ] && { cp "$candidate" "$oem_prop"; break; }
   done
   for candidate in "$S/system/system_ext/build.prop" "$S/system_ext/build.prop"; do
      [ -f "$candidate" ] && { cp "$candidate" "$ext_prop"; break; }
   done
   umount $S > /dev/null 2>&1'''
t=patch(t,a,b)
a='''   # query the build.prop
   local tmp2=""'''
b='''   # Identify OxygenOS from system-side evidence; vendor branding alone is not sufficient.
   local oxygen=$(file_getprop "$PROP" "ro.oxygen.version")
   local ota=$(file_getprop "$PROP" "ro.build.version.ota")
   local fp=$(file_getprop "$PROP" "ro.build.fingerprint")
   [ -z "$fp" ] && fp=$(file_getprop "$PROP" "ro.system.build.fingerprint")
   local brand=$(file_getprop "$PROP" "ro.product.brand")
   local flavor=$(file_getprop "$PROP" "ro.build.flavor")
   local tags=$(file_getprop "$PROP" "ro.build.tags")
   local sdk=$(file_getprop "$PROP" "ro.build.version.sdk")
   [ -z "$sdk" ] && sdk=$(file_getprop "$PROP" "ro.system.build.version.sdk")
   local stock_oxygen=""
   case "$ota:$oxygen" in
      OnePlus*Oxygen_*:[0-9]*)
         case "$fp:$brand:$flavor:$tags" in
            OnePlus/*:*|:OnePlus:OnePlus*-user:release-keys) stock_oxygen="OxygenOS $oxygen";;
         esac;;
   esac
   # OOS 11 uses qssi and stores the release name in system/etc/buildinfo/oem_build.prop.
   if [ -z "$stock_oxygen" ] && [ "$sdk" = 30 ] && [ "$flavor" = qssi-user ] && [ "$tags" = release-keys ] && [ -f "$ext_prop" ] && [ -n "$V_PROP" ]; then
      local efp=$(file_getprop "$ext_prop" "ro.system_ext.build.fingerprint")
      local vfp=$(file_getprop "$V_PROP" "ro.vendor.build.fingerprint")
      local inc=$(file_getprop "$PROP" "ro.build.version.incremental")
      local einc=$(file_getprop "$ext_prop" "ro.system_ext.build.version.incremental")
      local vinc=$(file_getprop "$V_PROP" "ro.vendor.build.version.incremental")
      case "$efp" in
         OnePlus/OnePlus6*/OnePlus6*:11/*:user/release-keys)
            [ "$efp" = "$vfp" ] && [ -n "$inc" ] && [ "$inc" = "$einc" ] && [ "$inc" = "$vinc" ] && {
               stock_oxygen="OxygenOS 11"
               if [ -f "$oem_prop" ]; then
                  local over=$(file_getprop "$oem_prop" "ro.oxygen.version")
                  local oota=$(file_getprop "$oem_prop" "ro.build.version.ota")
                  case "$oota:$over" in
                     OnePlus*Oxygen_*:11.[0-9]*) stock_oxygen="OxygenOS $over";;
                  esac
               fi
            };;
      esac
   fi
   $SETPROP orangefox.op6xt.oxygen_name "$stock_oxygen" > /dev/null 2>&1
   # query the build.prop
   local tmp2=""'''
t=patch(t,a,b)
a='''   D="DEBUG: OrangeFox: detected a Custom ROM."
   if [ "$M" = "1" ]; then'''
b='''   D="DEBUG: OrangeFox: detected a Custom ROM."
   local oxygen=$(getprop orangefox.op6xt.oxygen_name)
   [ -n "$oxygen" ] && D="DEBUG: OrangeFox: detected $oxygen."
   if [ "$M" = "1" ]; then'''
t=patch(t,a,b)
# Custom ROM identification is display-only, independent of crypto/stock profiles.
# Retain the original transformations intact so repeated source preparation is safe.
a='   PROP="$OUR_TMP/system_build_prop"'
b='''   local op6xt_product_prop="$OUR_TMP/op6xt_product_build_prop"
   rm -f "$op6xt_product_prop"
   for candidate in "$S/system/product/etc/build.prop" "$S/product/etc/build.prop" "$S/system/product/build.prop" "$S/product/build.prop"; do
      [ -f "$candidate" ] && { cp "$candidate" "$op6xt_product_prop"; break; }
   done
'''+a
t=patch(t,a,b)
a='   # Identify OxygenOS from system-side evidence; vendor branding alone is not sufficient.'
b='''   # Prefer specific forks over inherited LineageOS properties.
   local op6xt_rom_name="" op6xt_key="" op6xt_prop="" op6xt_value=""
   for op6xt_key in ro.evolution.build.version ro.evolution.version ro.crdroid.version ro.derpfest.version ro.derp.version ro.lineage.version; do
      for op6xt_prop in "$op6xt_product_prop" "$PROP" "$OUR_TMP/op6xt_system_ext_build_prop"; do
         [ -f "$op6xt_prop" ] || continue
         op6xt_value=$(file_getprop "$op6xt_prop" "$op6xt_key")
         [ -n "$op6xt_value" ] || continue
         case "$op6xt_key" in
            ro.evolution.*) op6xt_rom_name="Evolution X";;
            ro.crdroid.*) op6xt_rom_name="crDroid";;
            ro.derpfest.*|ro.derp.*) op6xt_rom_name="DerpFest";;
            ro.lineage.version) op6xt_rom_name="LineageOS";;
         esac
         break 2
      done
   done
   $SETPROP orangefox.op6xt.rom_name "$op6xt_rom_name" > /dev/null 2>&1
'''+a
t=patch(t,a,b)
a='const string oxygen = TWFunc::Fox_Property_Get("orangefox.op6xt.oxygen_name");'
b='''const string custom = TWFunc::Fox_Property_Get("orangefox.op6xt.rom_name");
         if (!custom.empty() && TWFunc::Fox_Property_Get("orangefox.op6xt.oxygen_name").empty()) {
             gui_print("* %s (SDK:%d, %s)\\n", custom.c_str(), rom_sdk, sdknum_to_text(rom_sdk).c_str());
         } else {
         '''+a
# Keep the entire earlier oxygen/custom fallback contiguous inside the new block.
c='gui_msg(Msg("fox_custom_rom=* Custom ROM (SDK:{1}, {2})")(rom_sdk)(sdknum_to_text(rom_sdk).c_str()));'
old=a+'\n         if (!oxygen.empty())\n             gui_print("* %s (SDK:%d, %s)\\n", oxygen.c_str(), rom_sdk, sdknum_to_text(rom_sdk).c_str());\n         else\n             '+c
s=patch(s,old,b+old[len(a):]+'\n         }')
cpp.write_text(s);sh.write_text(t)
