"""Warn before A/B installs and audit the actual target ROM before reboot."""
from pathlib import Path
import sys,json,hashlib
root=Path(sys.argv[1]).resolve()
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
for rel,h in state.items():
    assert sha((root/rel).read_text())==h,rel
updates={}
def replace(rel,old,new):
    rel='bootable/recovery/'+rel
    s=updates.get(rel,(root/rel).read_text())
    if new in s:return
    assert s.count(old)==1,(rel,old[:90])
    updates[rel]=s.replace(old,new,1)
replace('twrpinstall/twinstall.cpp', '#include <android-base/unique_fd.h>\n', '#include <android-base/unique_fd.h>\n#include <android-base/strings.h>\n')
anchor='static int Install_Theme(const char* path, ZipArchiveHandle Zip) {'
helpers=r'''
// OP6xT: do not infer encryption format from Android version or kernel.
static bool Op6xtValidSpl(const std::string& value) {
    if (value.size()!=10 || value[4]!='-' || value[7]!='-') return false;
    for (size_t i=0;i<value.size();++i)
        if (i!=4 && i!=7 && (value[i]<'0' || value[i]>'9')) return false;
    return value.substr(5,2)>="01" && value.substr(5,2)<="12" &&
           value.substr(8,2)>="01" && value.substr(8,2)<="31";
}

static void Op6xtOtaHold() {
    // RAM-only property. Never change the user's saved OTA settings.
    TWFunc::Fox_Property_Set("orangefox.op6xt.ota_hold", "1");
}

static void Op6xtOtaPreflight(ZipArchiveHandle zip) {
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty()) return;
    const auto disk=TWFunc::Fox_Property_Get("orangefox.op6xt.fbe_disk");
    const auto spl=TWFunc::Fox_Property_Get("orangefox.op6xt.rom_spl");
    const auto sdk=TWFunc::Fox_Property_Get("orangefox.op6xt.rom_sdk");
    if (disk!="v1" && disk!="v2") {
        gui_print_color("warning", "Userdata FBE policy is not established; installation does not guarantee data compatibility.\n");
        Op6xtOtaHold();
        return;
    }
    ZipEntry64 entry;
    std::map<std::string,std::string> meta;
    if (FindEntry(zip, "META-INF/com/android/metadata", &entry)!=0 ||
        entry.uncompressed_length==0 || entry.uncompressed_length>65536 ||
        !ReadMetadataFromPackage(zip, &meta)) {
        gui_print_color("warning", "OTA security patch level and FBE compatibility are unknown. Back up your data before rebooting.\n");
        Op6xtOtaHold();
        return;
    }
    const auto target_spl=meta["post-security-patch-level"];
    const auto target_sdk=meta["post-sdk-level"];
    LOGINFO("OP6xT OTA preflight: current disk FBE=%s. Standard OTA metadata does not declare FBE policy.\n",disk.c_str());
    if (Op6xtValidSpl(spl) && Op6xtValidSpl(target_spl)) {
        if (target_spl<spl) {
            gui_print_color("warning", "Security patch downgrade: %s -> %s. Existing encryption keys may not work. Back up data; a clean installation may be required.\n",spl.c_str(),target_spl.c_str());
            Op6xtOtaHold();
        }
    } else {
        gui_print_color("warning", "Cannot establish OTA security patch compatibility.\n");
        Op6xtOtaHold();
    }
    if (sdk.empty() || target_sdk.empty() || sdk!=target_sdk) {
        gui_print_color("warning", "This OTA does not establish FBE format compatibility. Back up data before changing ROMs. Target fstab will be checked after installation.\n");
    }
}

static void Op6xtOtaPostflight() {
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty()) return;
    const auto slot=TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    std::string output;
    if (slot=="_a" || slot=="_b") {
        const auto target=slot=="_a" ? "_b" : "_a";
        if (TWFunc::Exec_Cmd(std::string("/system/bin/sh /system/bin/op6xt-ota-fbe-check.sh ")+target, output)!=0)
            output="unknown";
    }
    output=android::base::Trim(output);
    if (output=="mismatch:v1:v2" || output=="mismatch:v2:v1") {
        gui_print_color("warning", "Incompatible userdata FBE policy in the installed ROM. Do not boot it with these data. Back up using a compatible ROM or explicitly Format Data.\n");
        Op6xtOtaHold();
    } else if (output=="same-version:v1" || output=="same-version:v2") {
        LOGINFO("OP6xT OTA postflight: on-disk and target FBE policy versions agree; other encryption options and keys still require compatibility.\n");
    } else {
        gui_print_color("warning", "Unable to verify target ROM FBE policy. Automatic OTA reboot withheld; review the target ROM before booting.\n");
        Op6xtOtaHold();
    }
}

'''
replace('twrpinstall/twinstall.cpp',anchor,helpers+anchor)
replace('twrpinstall/twinstall.cpp','\t\t\tLOGINFO("AB zip\\n");','\t\t\tLOGINFO("AB zip\\n");\n            Op6xtOtaPreflight(Zip);')
replace('twrpinstall/twinstall.cpp','\t\t\tif (android::base::GetBoolProperty("ro.virtual_ab.enabled", false)) {','            if (ret_val == INSTALL_SUCCESS) Op6xtOtaPostflight();\n\t\t\tif (android::base::GetBoolProperty("ro.virtual_ab.enabled", false)) {')
replace('openrecoveryscript.cpp','\t\t//* DJ9 - disable auto-reboot after incremental OTA updates? *//','        if (TWFunc::Fox_Property_Get("orangefox.op6xt.ota_hold") == "1") ret_val = 3;\n\t\t//* DJ9 - disable auto-reboot after incremental OTA updates? *//')
for rel,s in updates.items():
    (root/rel).write_text(s,encoding='utf-8',newline='\n')
    if rel in state:state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('OTA FBE compatibility warnings staged')
