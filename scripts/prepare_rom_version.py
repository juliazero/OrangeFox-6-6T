"""Read ROM release labels from installed build properties, not fingerprints."""
from pathlib import Path
import hashlib, json, sys

root = Path(sys.argv[1]).resolve()
marker = root / 'bootable/recovery/.op6xt-legacy-pie-stage.json'
state = json.loads(marker.read_text()) if marker.exists() else None
sha = lambda text: hashlib.sha256(text.encode()).hexdigest()
if state is not None:
    for rel, digest in state.items():
        if sha((root / rel).read_text()) != digest:
            raise SystemExit(f'Staged source changed: {rel}')
updates = {}
def replace(rel, old, new):
    text = updates.get(rel, (root / rel).read_text())
    if new in text:
        return
    if text.count(old) != 1:
        raise ValueError(f'Unexpected source: {rel}: {old[:80]}')
    updates[rel] = text.replace(old, new, 1)

rel = 'vendor/recovery/FoxExtras/sbin/foxstart.sh'
text = (root / rel).read_text()
old_keys = 'ro.evolution.build.version ro.evolution.version ro.crdroid.version ro.derpfest.version ro.derp.version ro.lineage.version'
new_keys = 'ro.evolution.build.version ro.evolution.version ro.crdroid.build.version ro.crdroid.display.version ro.crdroid.version ro.derpfest.version ro.derpfest.build.version ro.derpfest.display.version ro.derp.version ro.lineage.build.version ro.lineage.version'
if new_keys not in text:
    assert text.count(old_keys) == 1
    text = text.replace(old_keys, new_keys, 1)
    text = text.replace('ro.lineage.version) op6xt_rom_name=', 'ro.lineage.*) op6xt_rom_name=', 1)
anchor = '   $SETPROP orangefox.op6xt.rom_name "$op6xt_rom_name" > /dev/null 2>&1'
end = '   $SETPROP orangefox.op6xt.rom_version "$op6xt_rom_version" > /dev/null 2>&1'
assert text.count(anchor) == 1
start = text.index(anchor) + len(anchor)
stop = text.index(end, start) + len(end) if end in text else start
new = r"""
   # Read release properties independently of the property used for identification.
   local op6xt_rom_version="" op6xt_version_candidate="" op6xt_version_key="" op6xt_version_keys=""
   case "$op6xt_rom_name" in
      "Evolution X") op6xt_version_keys="ro.evolution.build.version";;
      crDroid) op6xt_version_keys="ro.crdroid.build.version ro.crdroid.display.version";;
      DerpFest) op6xt_version_keys="ro.derpfest.version ro.derpfest.build.version ro.derpfest.display.version";;
      LineageOS) op6xt_version_keys="ro.lineage.build.version ro.lineage.version";;
   esac
   for op6xt_version_key in $op6xt_version_keys; do
      for op6xt_prop in "$op6xt_product_prop" "$PROP" "$OUR_TMP/op6xt_system_ext_build_prop"; do
         [ -f "$op6xt_prop" ] || continue
         op6xt_value=$(file_getprop "$op6xt_prop" "$op6xt_version_key")
         [ -n "$op6xt_value" ] || continue
         case "$op6xt_version_key" in
            ro.evolution.build.version)
               op6xt_version_candidate=$(printf '%s' "$op6xt_value" | sed -nE 's/^EvolutionX-[0-9]+([.][0-9]+)*-[0-9]{8}-(fajita|enchilada)-v?([0-9]+([.][0-9]+)*)(-.*)?$/\3/p');;
            ro.crdroid.display.version)
               op6xt_version_candidate=$(printf '%s' "$op6xt_value" | sed -nE 's/^v([0-9]+([.][0-9]+)+)-[0-9]{8}$/\1/p');;
            ro.derpfest.build.version|ro.derpfest.display.version)
               op6xt_version_candidate=$(printf '%s' "$op6xt_value" | sed -nE 's/^DerpFest-v([0-9]+([.][0-9]+)*)(-.*)?$/\1/p');;
            ro.lineage.version)
               op6xt_version_candidate=$(printf '%s' "$op6xt_value" | sed -nE 's/^([0-9]+([.][0-9]+)+)-[0-9]{8}([0-9]{4})?-.+$/\1/p');;
            ro.derpfest.version)
               op6xt_version_candidate=$(printf '%s' "$op6xt_value" | sed -nE 's/^([0-9]+([.][0-9]+)*)$/\1/p');;
            *)
               op6xt_version_candidate=$(printf '%s' "$op6xt_value" | sed -nE 's/^([0-9]+([.][0-9]+)+)$/\1/p');;
         esac
         if [ -n "$op6xt_version_candidate" ] && [ "${#op6xt_version_candidate}" -le 24 ]; then
            op6xt_rom_version="$op6xt_version_candidate"
            break 2
         fi
      done
   done
""" + end
updated = text[:start] + new + text[stop:]
if updated != (root / rel).read_text():
    updates[rel] = updated
replace('bootable/recovery/twrp-functions.cpp',
    'gui_print("* %s (SDK:%d, %s)\\n", custom.c_str(), rom_sdk, sdknum_to_text(rom_sdk).c_str());',
    '''const string version = TWFunc::Fox_Property_Get("orangefox.op6xt.rom_version");
             const string label = version.empty() ? custom : custom + " " + version;
             gui_print("* %s (SDK:%d, %s)\\n", label.c_str(), rom_sdk, sdknum_to_text(rom_sdk).c_str());''')
replace('bootable/recovery/twrp-functions.cpp',
    '''if (propvalue.empty())
        propvalue = Fox_Property_Get("orangefox.op6xt.rom_name");''',
    '''if (propvalue.empty()) {
        propvalue = Fox_Property_Get("orangefox.op6xt.rom_name");
        const string version = Fox_Property_Get("orangefox.op6xt.rom_version");
        if (!propvalue.empty() && !version.empty())
            propvalue += " " + version;
    }''')
# The validator permits dots; the original function unnecessarily strips
# them. Preserve release labels such as 12.3 and 11.1.2.2.
replace('bootable/recovery/twrp-functions.cpp',
    '''\telse {
\t\t//remove periods from build display so it doesn't confuse the extension code
\t\tpropvalue.erase(remove(propvalue.begin(), propvalue.end(), '.'), propvalue.end());
\t}''',
    '''    // ROM version dots are valid in backup directory names.''')
for rel, text in updates.items():
    (root / rel).write_text(text, encoding='utf-8', newline='\n')
    if state is not None:
        state[rel] = sha(text)
if state is not None:
    marker.write_text(json.dumps(state, indent=2) + '\n')
print('ROM release labels staged')
