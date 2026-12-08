"""Offer locally authorized ADB in diagnostic mode; never start MTP."""
from pathlib import Path
import sys,json,hashlib,xml.etree.ElementTree as ET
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
replace('gui/action.cpp','#include <android-base/properties.h>', '#include <android-base/properties.h>\n#include <android-base/file.h>\n#include <android-base/strings.h>')
replace('gui/action.cpp',r'''int GUIAction::enableadb(std::string arg __unused) {
	android::base::SetProperty("sys.usb.config", "none");
	android::base::SetProperty("sys.usb.config", "adb");
	return 0;
}''',r'''int GUIAction::enableadb(std::string arg) {
    if (arg == "diagnostic" || TWFunc::Fox_Property_Get("orangefox.op6xt.limited") == "1") {
        if (arg != "diagnostic") return -1;
        // Only a physical UI request enables this connection; leave authentication unchanged.
        auto status = [](const std::string& value) {
            DataManager::SetValue("op6xt_diag_adb_status", value);
            gui_print("Diagnostic ADB: %s\n", value.c_str());
        };
        auto read = [](const std::string& path) {
            std::string value;
            if (!android::base::ReadFileToString(path, &value)) return std::string();
            return android::base::Trim(value);
        };
        status("Resetting USB...");
        const std::string controller = TWFunc::Fox_Property_Get("ro.boot.usbcontroller");
        if (controller.empty() || controller.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-") != std::string::npos ||
            !TWFunc::Path_Exists("/sys/class/udc/" + controller)) {
            status("USB controller unavailable");
            return -1;
        }
        if (!android::base::SetProperty("sys.usb.controller", controller) ||
            !android::base::SetProperty("sys.usb.config", "none")) {
            status("USB reset request failed");
            return -1;
        }
        bool reset = false;
        for (int attempt = 0; attempt < 50; ++attempt) {
            if (TWFunc::Fox_Property_Get("sys.usb.state") == "none" &&
                TWFunc::Fox_Property_Get("init.svc.adbd") == "stopped" &&
                read("/config/usb_gadget/g1/UDC").empty()) {
                reset = true;
                break;
            }
            usleep(100000);
        }
        if (!reset) {
            status("USB reset timed out");
            return -1;
        }
        // Reapply the same peripheral-mode request used by the device init rc.
        // Never switch to host mode or touch the battery/charger policy.
        const std::string udc_path = "/sys/class/udc/" + controller;
        const std::string mode_path = udc_path + "/device/../mode";
        if (TWFunc::Path_Exists(mode_path)) {
            const std::string before = read(mode_path);
            const bool ok = TWFunc::write_to_file(mode_path, "peripheral");
            gui_print("USB mode: %s -> %s (%s)\n", before.c_str(),
                      read(mode_path).c_str(), ok ? "requested" : "write failed");
        } else {
            gui_print("USB role control unavailable\n");
        }
        if (!android::base::SetProperty("sys.usb.config", "adb")) {
            status("ADB request failed");
            return -1;
        }
        bool bound = false;
        for (int attempt = 0; attempt < 100; ++attempt) {
            bound = TWFunc::Fox_Property_Get("init.svc.adbd") == "running" &&
                TWFunc::Fox_Property_Get("sys.usb.ffs.ready") == "1" &&
                read("/config/usb_gadget/g1/UDC") == controller;
            if (bound && read(udc_path + "/state") == "configured") {
                status("USB configured - ADB active");
                return 0;
            }
            usleep(100000);
        }
        gui_print("USB state=%s speed=%s mode=%s config=%s\n",
                  read(udc_path + "/state").c_str(),
                  read(udc_path + "/current_speed").c_str(),
                  read(mode_path).c_str(),
                  TWFunc::Fox_Property_Get("sys.usb.state").c_str());
        if (bound) {
            status("USB: " + read(udc_path + "/state"));
            return 0; // Gadget armed; host enumeration has NOT been verified.
        }
        status("ADB failed: " + TWFunc::Fox_Property_Get("init.svc.adbd") +
               ", FFS=" + TWFunc::Fox_Property_Get("sys.usb.ffs.ready") +
               ", UDC=" + read("/config/usb_gadget/g1/UDC"));
        return -1;
    }
	android::base::SetProperty("sys.usb.config", "none");
	android::base::SetProperty("sys.usb.config", "adb");
	return 0;
}''')
replace('gui/theme/portrait_hdpi/pages/mount.xml','<action function="set">tw_password_fail=1</action>\n\t\t\t\t<action function="page">decrypt</action>','<action function="set">tw_password_fail=1</action>\n\t\t\t\t<action function="set">tw_crypto_password=</action>\n\t\t\t\t<action function="set">op6xt_diag_adb_status=USB not checked</action>\n\t\t\t\t<action function="page">op6xt_ce_failure</action>')
replace('gui/theme/portrait_hdpi/pages/mount.xml','\t\t<page name="reapply_settings">','        <page name="op6xt_ce_failure">\n            <background color="#171717"/>\n            <text><font resource="Secondary" color="#FFFFFF"/><placement x="48" y="130"/><text>Decryption failed</text></text>\n            <text><font resource="Secondary" color="#FFFFFF"/><placement x="48" y="240"/><text>%op6xt_diag_adb_status%</text></text>\n            <console><placement x="48" y="360" w="984" h="1160"/></console>\n            <button><font resource="Secondary" color="#FFFFFF"/><fill color="#3C3C3C"/><highlight color="#805029"/><placement x="48" y="1540" w="984" h="132"/><text>Reset USB / ADB</text><action function="enableadb">diagnostic</action></button>\n            <button><font resource="Secondary" color="#FFFFFF"/><fill color="#3C3C3C"/><highlight color="#805029"/><placement x="48" y="1710" w="480" h="144"/><text>Retry PIN</text><action function="page">decrypt</action></button>\n            <button><font resource="Secondary" color="#FFFFFF"/><fill color="#3C3C3C"/><highlight color="#805029"/><placement x="552" y="1710" w="480" h="144"/><text>Bootloader</text><action function="reboot">bootloader</action></button>\n        </page>\n\t\t<page name="reapply_settings">')

# Restore the ADB-only gadget on normal ADB enable; retain composite modes.
replace('gui/action.cpp', '        property_set("ctl.start", "adbd");\n        property_set("orangefox.adb.status", "1");\n        DataManager::SetValue("fox_adb", "1");', '        // An ADB-only gadget needs a full configfs transition, not just adbd.\n        // Leave existing composite MTP and sideload handling unchanged.\n        const auto config = TWFunc::Fox_Property_Get("sys.usb.config");\n        if (TWFunc::Fox_Property_Get("sys.usb.configfs") == "1" &&\n            (config.empty() || config == "none" || config == "adb")) {\n            const int rc = enableadb("diagnostic");\n            const bool running = TWFunc::Fox_Property_Get("init.svc.adbd") == "running";\n            property_set("orangefox.adb.status", running ? "1" : "0");\n            DataManager::SetValue("fox_adb", running ? "1" : "0");\n            operation_end(rc == 0 ? 0 : 1);\n            return rc;\n        }\n        property_set("ctl.start", "adbd");\n        property_set("orangefox.adb.status", "1");\n        DataManager::SetValue("fox_adb", "1");')
replace('gui/action.cpp', '        property_set("ctl.stop", "adbd");\n        property_set("orangefox.adb.status", "0");\n        DataManager::SetValue("fox_adb", "0");', '        const auto config = TWFunc::Fox_Property_Get("sys.usb.config");\n        if (TWFunc::Fox_Property_Get("sys.usb.configfs") == "1" && config == "adb")\n            android::base::SetProperty("sys.usb.config", "none");\n        property_set("ctl.stop", "adbd");\n        property_set("orangefox.adb.status", "0");\n        DataManager::SetValue("fox_adb", "0");')

# Single configfs owner; wait for teardown before changing USB functions.
replace('etc/init.rc', '    mkdir /config/usb_gadget/g1/functions/ffs.fastboot\n', '    mkdir /config/usb_gadget/g1/functions/ffs.fastboot\n    mkdir /config/usb_gadget/g1/functions/mtp.gs0\n')
replace('etc/init.rc', '    rm /config/usb_gadget/g1/configs/b.1/f1\n    setprop sys.usb.state ${sys.usb.config}\n', '    rm /config/usb_gadget/g1/configs/b.1/f1\n    rm /config/usb_gadget/g1/configs/b.1/f2\n    setprop sys.usb.state ${sys.usb.config}\n')
replace('etc/init.rc', 'on property:sys.usb.config=adb && property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1\n', 'on property:sys.usb.config=adb && property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1\n    write /config/usb_gadget/g1/idVendor 0x18D1\n')
replace('etc/init.rc', 'on property:sys.usb.config=sideload && property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1\n', 'on property:sys.usb.config=sideload && property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1\n    write /config/usb_gadget/g1/idVendor 0x18D1\n')
replace('etc/init.rc', 'on property:sys.usb.config=fastboot && property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1\n', 'on property:sys.usb.config=fastboot && property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1\n    write /config/usb_gadget/g1/idVendor 0x18D1\n')
replace('etc/init.rc', 'on property:sys.usb.config=fastboot\n    start fastbootd\n', 'on property:sys.usb.config=fastboot\n    start fastbootd\n\non property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1\n    start adbd\n\non property:sys.usb.config=mtp,adb && property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1\n    write /config/usb_gadget/g1/idVendor 0x18D1\n    write /config/usb_gadget/g1/idProduct 0x4EE2\n    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration "mtp_adb"\n    symlink /config/usb_gadget/g1/functions/mtp.gs0 /config/usb_gadget/g1/configs/b.1/f1\n    symlink /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f2\n    write /config/usb_gadget/g1/UDC ${sys.usb.controller}\n    setprop sys.usb.state ${sys.usb.config}\n')
replace('partitionmanager.cpp', 'bool TWPartitionManager::Enable_MTP(void) {', '// Wait for init\'s asynchronous configfs teardown before selecting another mode.\nstatic bool Op6xtResetUsbGadget() {\n    if (!android::base::SetProperty("sys.usb.config", "none")) return false;\n    for (int i = 0; i < 50; ++i) {\n        std::string udc;\n        if (android::base::GetProperty("sys.usb.state", "") == "none" &&\n            android::base::GetProperty("init.svc.adbd", "") == "stopped" &&\n            android::base::ReadFileToString("/config/usb_gadget/g1/UDC", &udc) &&\n            android::base::Trim(udc).empty()) return true;\n        usleep(100000);\n    }\n    LOGERR("USB: configfs reset timed out\\n");\n    return false;\n}\n\nbool TWPartitionManager::Enable_MTP(void) {')
replace('partitionmanager.cpp', '#ifdef TW_HAS_MTP\n\tif (mtppid) {\n\t\tLOGINFO("MTP already enabled\\n");', '#ifdef TW_HAS_MTP\n    if (DataManager::GetIntValue(TW_IS_ENCRYPTED) &&\n        !DataManager::GetIntValue(TW_IS_DECRYPTED)) {\n        LOGINFO("MTP: userdata locked; not exposing storage\\n");\n        return false;\n    }\n\tif (mtppid) {\n\t\tLOGINFO("MTP already enabled\\n");')
replace('partitionmanager.cpp', '\tif (strcmp(old_value, "mtp,adb") != 0) {\n\t\tchar vendor[PROPERTY_VALUE_MAX];', '\tif (strcmp(old_value, "mtp,adb") != 0) {\n        if (android::base::GetProperty("sys.usb.configfs", "") == "1") {\n            if (!Op6xtResetUsbGadget() ||\n                !android::base::SetProperty("sys.usb.config", "mtp,adb")) {\n                close(mtppipe[0]);\n                close(mtppipe[1]);\n                return false;\n            }\n        } else {\n\t\tchar vendor[PROPERTY_VALUE_MAX];')
replace('partitionmanager.cpp', '\t\tproperty_set("sys.usb.config", "mtp,adb");\n\t}\n\t/* To enable MTP debug', '\t\tproperty_set("sys.usb.config", "mtp,adb");\n        }\n\t}\n\t/* To enable MTP debug')
replace('partitionmanager.cpp', '\tif (strcmp(old_value, "adb") != 0) {\n\t\tchar vendor[PROPERTY_VALUE_MAX];', '\tif (strcmp(old_value, "adb") != 0) {\n        if (android::base::GetProperty("sys.usb.configfs", "") == "1") {\n            if (!Op6xtResetUsbGadget()) return false;\n        } else {\n\t\tchar vendor[PROPERTY_VALUE_MAX];')
replace('partitionmanager.cpp', '\t\tusleep(2000);\n\t}\n#ifdef TW_HAS_MTP\n\tif (mtppid) {', '\t\tusleep(2000);\n        }\n\t}\n#ifdef TW_HAS_MTP\n\tif (mtppid) {')
replace('partitionmanager.cpp', "\t\tkill(mtppid, SIGKILL);\n\t\tmtppid = 0;\n\t\t// We don't care about the exit value, but this prevents a zombie process\n\t\twaitpid(mtppid, &status, 0);", '\t\tconst pid_t previous_mtp_pid = mtppid;\n\t\tkill(previous_mtp_pid, SIGKILL);\n\t\tmtppid = 0;\n\t\twhile (waitpid(previous_mtp_pid, &status, 0) < 0 && errno == EINTR) {}')
for rel,s in updates.items():
    if rel.endswith('.xml'):ET.fromstring(s)
    (root/rel).write_text(s,encoding='utf-8',newline='\n')
    if rel in state:state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Local diagnostic ADB control staged',*updates,sep='\n')
