"""Keep a built-in diagnostic UI available when partition setup cannot be trusted."""
from pathlib import Path
import sys, hashlib, json, xml.etree.ElementTree as ET
root=Path(sys.argv[1]).resolve()
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text()) if marker.exists() else None
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
if state is not None:
    for rel,h in state.items():
        if sha((root/rel).read_text())!=h:
            raise SystemExit(f'Staged source changed: {rel}')
updates={}
def replace(rel,old,new):
    rel='bootable/recovery/'+rel
    s=updates.get(rel,(root/rel).read_text())
    if new in s:return
    if rel == 'bootable/recovery/twrp.cpp' and 'const bool op6xt_identity_ready' in s:
        # The later KM readiness stage extends this exact aliases predicate.
        normalized = s.replace('const bool op6xt_aliases_ready = op6xt_identity_ready &&\n        TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") == "1";',
                               'const bool op6xt_aliases_ready = TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") == "1";', 1)
        if new in normalized:return
    # The later fastbootd stage extends the diagnostic-mode decision.
    if rel == 'bootable/recovery/twrp.cpp' and 'Prepare_Fastbootd_Devices()' in s:
        handoff = """    if (!op6xt_limited && startup.Get_Fastboot_Mode() && op6xt_dynamic &&
        !PartitionManager.Prepare_Fastbootd_Devices()) {
        LOGERR("OP6xT: fastbootd mapping handoff failed\\n");
        op6xt_limited = true;
    }
"""
        if new in s.replace(handoff, '', 1):return
    if s.count(old)!=1:raise SystemExit(f'Unexpected startup anchor: {rel}: {old[:100]}')
    updates[rel]=s.replace(old,new,1)
if "// OP6xT diagnostic startup" not in (root/"bootable/recovery/twrp.cpp").read_text():
    replace('twrp.cpp', '''    bool op6xt_dynamic = PartitionManager.Get_Super_Status();
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.metadata_error") == "1" ||
        (!op6xt_dynamic && (TWFunc::Fox_Property_Get("ro.boot.dynamic_partitions") == "true" ||
        !TWFunc::Fox_Property_Get("ro.boot.super_partition").empty()))) {
        LOGERR("OP6xT: invalid or ambiguous dynamic partition metadata\\n");
        return -1;
    }''', '''    bool op6xt_dynamic = PartitionManager.Get_Super_Status();
    // OP6xT diagnostic startup: never mistake corrupt metadata for static partitions.
    bool op6xt_limited = TWFunc::Fox_Property_Get("orangefox.op6xt.metadata_error") == "1" ||
        (!op6xt_dynamic && (TWFunc::Fox_Property_Get("ro.boot.dynamic_partitions") == "true" ||
        !TWFunc::Fox_Property_Get("ro.boot.super_partition").empty()));
    if (op6xt_limited)
        LOGERR("OP6xT: invalid or ambiguous dynamic partition metadata\\n");''')
replace('twrp.cpp', '''    if (TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") != "1") {
        LOGERR("OP6xT: physical partition aliases unavailable or conflicting\\n");
        return -1;
    }
    bool op6xt_dynamic = PartitionManager.Get_Super_Status();''', '''    const bool op6xt_aliases_ready = TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") == "1";
    if (!op6xt_aliases_ready)
        LOGERR("OP6xT: physical partition aliases unavailable or conflicting\\n");
    bool op6xt_dynamic = op6xt_aliases_ready && PartitionManager.Get_Super_Status();''')
replace('twrp.cpp', 'bool op6xt_limited = TWFunc::Fox_Property_Get("orangefox.op6xt.metadata_error") == "1" ||',
        'bool op6xt_limited = !op6xt_aliases_ready || TWFunc::Fox_Property_Get("orangefox.op6xt.metadata_error") == "1" ||')
replace('twrp.cpp', 'const std::string op6xt_super = PartitionManager.Get_Super_Partition();',
        'const std::string op6xt_super = op6xt_limited ? "" : PartitionManager.Get_Super_Partition();')
replace('twrp.cpp', '''    if (op6xt_dynamic) PartitionManager.Setup_Super_Devices();
    unlink("/tmp/op6xt-recovery.fstab");
    TWFunc::RunFoxScript("/system/bin/op6xt-fstab.sh", op6xt_dynamic ? "1" : "0");
    if (!TWFunc::Path_Exists("/tmp/op6xt-recovery.fstab")) {
        LOGERR("OP6xT: cannot prepare recovery fstab\\n");
        return -1;
    }
    fstab_filename = "/tmp/op6xt-recovery.fstab";
    printf("=> Processing %s\\n", fstab_filename.c_str());
	if (!PartitionManager.Process_Fstab(fstab_filename, 1, !startup.Get_Fastboot_Mode())) {
		LOGERR("Failing out of recovery due to problem with fstab.\\n");
		return -1;
	}''', '''    unlink("/tmp/op6xt-recovery.fstab");
    property_set("orangefox.op6xt.fs_warning", "0");
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") != "1")
        op6xt_limited = true;
    if (!op6xt_limited) {
        if (op6xt_dynamic) PartitionManager.Setup_Super_Devices();
        TWFunc::RunFoxScript("/system/bin/op6xt-fstab.sh", op6xt_dynamic ? "1" : "0");
        if (!TWFunc::Path_Exists("/tmp/op6xt-recovery.fstab")) {
            LOGERR("OP6xT: cannot prepare recovery fstab\\n");
            op6xt_limited = true;
        } else {
            fstab_filename = "/tmp/op6xt-recovery.fstab";
            printf("=> Processing %s\\n", fstab_filename.c_str());
            if (!PartitionManager.Process_Fstab(fstab_filename, 1, !startup.Get_Fastboot_Mode())) {
                LOGERR("OP6xT: failed to process recovery fstab\\n");
                op6xt_limited = true;
            }
        }
    }
    if (op6xt_limited) {
        property_set("orangefox.op6xt.limited", "1");
        property_set("crypto.ready", "0");
        LOGERR("OP6xT: diagnostic mode; automatic partition operations disabled\\n");
        gui_init();
        if (gui_loadResources() == 0) {
            gui_startPage("op6xt_limited", 0, 0);
            const auto arg = DataManager::GetStrValue("tw_reboot_arg");
            sync();
            if (arg == "poweroff") property_set("sys.powerctl", "shutdown,");
            else if (arg == "bootloader") property_set("sys.powerctl", "reboot,bootloader");
            else if (arg == "recovery") property_set("sys.powerctl", "reboot,recovery");
            else if (arg == "system") property_set("sys.powerctl", "reboot,");
        }
        // Keep ADB/logs available even if the built-in theme failed to load.
        for (;;) sleep(1);
    }
    property_set("orangefox.op6xt.limited", "0");''')
replace('gui/gui.cpp', 'extern "C" int gui_loadResources(void)\n{', 'extern "C" int gui_loadResources(void)\n{\n    if (TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1" &&\n        TWFunc::Fox_Property_Get("orangefox.op6xt.limited") != "1") {\n        // Built-in normal UI, never theme or settings files from locked storage.\n        if (PageManager::LoadPackage("OrangeFox", TWRES "ui.xml", "main"))\n            return -1;\n        PageManager::SelectPackage("OrangeFox");\n        gGuiInitialized = 1;\n        return 0;\n    }\n    if (TWFunc::Fox_Property_Get("orangefox.op6xt.limited") == "1") {\n        // No theme, settings or resource access on untrusted storage.\n        DataManager::SetValue("op6xt_diag_adb_status", "ADB off - use trusted PC");\n        if (PageManager::LoadPackage("OrangeFox", TWRES "ui.xml", "op6xt_limited")) {\n            LOGERR("OP6xT: cannot load built-in diagnostic page\\n");\n            return -1;\n        }\n        PageManager::SelectPackage("OrangeFox");\n        gGuiInitialized = 1;\n        return 0;\n    }')
if 'OP6xT: action unavailable in diagnostic mode' not in (root/'bootable/recovery/gui/action.cpp').read_text():
    replace('gui/action.cpp','''  // find function and execute it
  mapFunc::const_iterator funcitr = mf.find(function);''','''  if (TWFunc::Fox_Property_Get("orangefox.op6xt.limited") == "1" &&
      !(function == "reboot" && (arg == "system" || arg == "recovery" ||
                                  arg == "bootloader" || arg == "poweroff"))) {
    LOGINFO("OP6xT: action unavailable in diagnostic mode: %s\\n", function.c_str());
    return -1;
  }
  // find function and execute it
  mapFunc::const_iterator funcitr = mf.find(function);''')
# The stock lockscreen dismisses its overlay using an empty argument.
# Do not permit arbitrary overlay navigation or any partition action.
replace('gui/action.cpp', '''      !(function == "reboot" && (arg == "system" || arg == "recovery" ||
                                  arg == "bootloader" || arg == "poweroff"))) {''', '''      !((function == "reboot" && (arg == "system" || arg == "recovery" ||
                                  arg == "bootloader" || arg == "poweroff")) ||
        (function == "overlay" && arg.empty()) ||
        (function == "enableadb" && arg == "diagnostic"))) {''')

replace('twrp.cpp','''	gui_loadResources();

	std::string value;''','''	gui_loadResources();
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.fs_warning") == "1")
        gui_warn("OP6xT: unsupported optional partitions were skipped; see recovery.log.");

	std::string value;''')
page='''        <page name="op6xt_limited">
            <background color="#171717"/>
            <text><font resource="Secondary" color="#FFFFFF"/><placement x="48" y="170"/><text>OrangeFox - diagnostic mode</text></text>
            <text><font resource="Secondary" color="#FFB074"/><placement x="48" y="270"/><text>Partition or decryption setup failed.</text></text>
            <text><font resource="Secondary" color="#FFFFFF"/><placement x="48" y="350"/><text>Install, wipe and decrypt are disabled.</text></text>
            <text><font resource="Secondary" color="#FFFFFF"/><placement x="48" y="430"/><text>%op6xt_diag_adb_status%</text></text>
            <console><placement x="48" y="540" w="984" h="1000"/></console>
            <button><font resource="Secondary" color="#FFFFFF"/><fill color="#3C3C3C"/><highlight color="#805029"/><placement x="48" y="1555" w="984" h="130"/><text>Enable diagnostic ADB</text><action function="enableadb">diagnostic</action></button>
'''
for i,(label,arg) in enumerate([('Bootloader','bootloader'),('Recovery','recovery'),('System','system'),('Power off','poweroff')]):
    x=48+(i%2)*504;y=1710+(i//2)*180
    page+=f'''            <button><font resource="Secondary" color="#FFFFFF"/><fill color="#3C3C3C"/><highlight color="#805029"/><placement x="{x}" y="{y}" w="480" h="144"/><text>{label}</text><action function="reboot">{arg}</action></button>\n'''
page+='        </page>\n'
replace('gui/theme/portrait_hdpi/pages/main.xml','\t\t<page name="main">',page+'\t\t<page name="main">')
# Pie HALs run in separate private mount namespaces. A normal unmount in
# recovery cannot release their inherited userdata superblocks.
replace('partition.cpp', 'bool TWPartition::Wipe_Encryption() {', 'static bool Op6xtPieFormat(const std::string& path) {\n    return path == "/data" &&\n        (android::base::GetProperty("orangefox.op6xt.crypto_blocked", "") == "1" ||\n         (android::base::GetProperty("orangefox.op6xt.crypto_profile", "") == "pie" &&\n          android::base::GetProperty("orangefox.op6xt.stock_profile", "") == "oos9"));\n}\n\nstatic bool Op6xtStopPieFormatServices(const std::string& path) {\n    if (!Op6xtPieFormat(path)) return true;\n    const char* services[] = {"gatekeeper-1-0-qti", "keymaster-4-0-qti", "qseecomd"};\n    bool stopping = android::base::GetProperty("crypto.ready", "") != "0";\n    if (!android::base::SetProperty("crypto.ready", "0")) {\n        LOGERR("OP6xT: cannot disable Pie crypto startup; reboot recovery before retrying.\\n");\n        return false;\n    }\n    for (const char* service : services) {\n        const auto key = std::string("init.svc.") + service;\n        const auto state = android::base::GetProperty(key, "");\n        if (!state.empty() && state != "stopped") {\n            stopping = true;\n            if (!android::base::SetProperty("ctl.stop", service)) {\n                LOGERR("OP6xT: cannot stop %s; reboot recovery before retrying.\\n", service);\n                return false;\n            }\n        }\n    }\n    for (int attempt = 0; attempt < 50; ++attempt) {\n        bool stopped = true;\n        for (const char* service : services) {\n            const auto state = android::base::GetProperty(std::string("init.svc.") + service, "");\n            if (!state.empty() && state != "stopped") stopped = false;\n        }\n        if (stopped) {\n            if (stopping) LOGINFO("OP6xT: crypto services stopped before formatting userdata\\n");\n            return true;\n        }\n        usleep(100000);\n    }\n    LOGERR("OP6xT: Pie crypto services still active; reboot recovery before retrying.\\n");\n    return false;\n}\n\nstatic bool Op6xtCheckPieFormatTarget(const std::string& path, const std::string& block) {\n    if (!Op6xtPieFormat(path)) return true;\n    struct stat st {};\n    if (stat(block.c_str(), &st) != 0 || !S_ISBLK(st.st_mode)) {\n        LOGERR("OP6xT: invalid userdata block device\\n");\n        return false;\n    }\n    // Exclusive block open detects mounts in other namespaces and device\n    // mapper holders. Never use forced or lazy unmounts to bypass this check.\n    int fd = open(block.c_str(), O_RDONLY | O_EXCL | O_CLOEXEC);\n    if (fd < 0) {\n        LOGERR("OP6xT: userdata still in use (%s); reboot recovery before retrying.\\n", strerror(errno));\n        return false;\n    }\n    close(fd);\n    return true;\n}\n\nbool TWPartition::Wipe_Encryption() {\n    if (!Op6xtStopPieFormatServices(Mount_Point))\n        return false;')
# Cover direct filesystem changes as well as Format Data. The first helper
# is idempotent and only affects the confirmed stock Pie profile.
for signature in ('bool TWPartition::Wipe_EXTFS(string File_System) {',
                  'bool TWPartition::Wipe_EXT4() {',
                  'bool TWPartition::Wipe_F2FS() {'):
    replace('partition.cpp', signature, signature + '''
    if (!Op6xtStopPieFormatServices(Mount_Point))
        return false;''')
# Check after normal unmount and validated block-device selection,
# immediately before calculating formatter size. Anchor within each function.
rel='bootable/recovery/partition.cpp'
part=updates.get(rel,(root/rel).read_text())
for signature in ('bool TWPartition::Wipe_EXTFS(string File_System) {',
                  'bool TWPartition::Wipe_EXT4() {',
                  'bool TWPartition::Wipe_F2FS() {'):
    begin=part.index(signature)
    end=part.find('\nbool TWPartition::',begin+len(signature))
    assert end>begin
    section=part[begin:end]
    check='    if (!Op6xtCheckPieFormatTarget(Mount_Point, Actual_Block_Device))\n        return false;\n'
    if check not in section:
        anchor='\tunsigned long long dev_sz = TWFunc::IOCTL_Get_Block_Size(Actual_Block_Device.c_str());'
        if section.count(anchor)!=1:
            raise SystemExit('Unexpected formatter size anchor: '+signature)
        part=part[:begin]+section.replace(anchor,check+anchor,1)+part[end:]
updates[rel]=part
for rel,s in updates.items():
    if rel.endswith('.xml'):ET.fromstring(s)
    (root/rel).write_text(s,encoding='utf-8',newline='\n')
    if state is not None and rel in state:state[rel]=sha(s)
if state is not None:marker.write_text(json.dumps(state,indent=2)+'\n')
print('Diagnostic startup stage verified')
