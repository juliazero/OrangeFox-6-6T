"""Patch the synced OrangeFox recovery, not Android ROM/framework code."""
from pathlib import Path
import sys
root = Path(sys.argv[1]) / "bootable/recovery"

def replace(file, old, new):
    p = root / file
    s = p.read_text()
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"Upstream changed: {file}: {old[:80]}")
    p.write_text(s.replace(old, new, 1), newline="\n")

replace("Android.mk", "ifeq ($(PRODUCT_USE_DYNAMIC_PARTITIONS),true)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1",
        "ifeq ($(ORANGEFOX_UNIFIED),1)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1\nendif\nifeq ($(PRODUCT_USE_DYNAMIC_PARTITIONS),true)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1")
replace("twrp.cpp", "TWFunc::Set_Sbin_Dir_Executable_Flags();", """TWFunc::Set_Sbin_Dir_Executable_Flags();
    TWFunc::RunFoxScript("/system/bin/runatboot.sh", "");
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty()) {
        LOGERR("OP6xT: cannot identify device\\n");
        return -1;
    }
    bool op6xt_dynamic = PartitionManager.Get_Super_Status();
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.metadata_error") == "1" ||
        (!op6xt_dynamic && (TWFunc::Fox_Property_Get("ro.boot.dynamic_partitions") == "true" ||
        !TWFunc::Fox_Property_Get("ro.boot.super_partition").empty()))) {
        LOGERR("OP6xT: invalid or ambiguous dynamic partition metadata\\n");
        return -1;
    }
    property_set("fox_dynamic_device", op6xt_dynamic ? "1" : "0");""")
replace("twrp.cpp", "// Load default values to set DataManager constants and handle ifdefs",
        """// Reapply hardware identity after upstream unified codename selection.
    TWFunc::RunFoxScript("/system/bin/runatboot.sh", "");
    // Load default values to set DataManager constants and handle ifdefs""")
replace("twrp.cpp", 'printf("=> Processing %s\\n", fstab_filename.c_str());',
        """if (op6xt_dynamic) PartitionManager.Setup_Super_Devices();
    unlink("/tmp/op6xt-recovery.fstab");
    TWFunc::RunFoxScript("/system/bin/op6xt-fstab.sh", op6xt_dynamic ? "1" : "0");
    if (!TWFunc::Path_Exists("/tmp/op6xt-recovery.fstab")) {
        LOGERR("OP6xT: cannot prepare recovery fstab\\n");
        return -1;
    }
    fstab_filename = "/tmp/op6xt-recovery.fstab";
    printf("=> Processing %s\\n", fstab_filename.c_str());""")
replace("partitionmanager.cpp", """std::string TWPartitionManager::Get_Super_Partition() {
\tint slot_number = Get_Active_Slot_Display() == "A" ? 0 : 1;
\tstd::string super_device = fs_mgr_get_super_partition_name(slot_number);
\treturn "/dev/block/by-name/" + super_device;
}""", """std::string TWPartitionManager::Get_Super_Partition() {
    // Retrofit dynamic partitions may store liblp metadata in a physical
    // system, vendor, or odm partition. Validate metadata, never infer from
    // the mere existence of a physical partition.
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    if (slot != "_a" && slot != "_b") return "";
    const int slot_number = slot == "_a" ? 0 : 1;
    const std::string prefix = "/dev/block/by-name/";
    const std::string configured = prefix + fs_mgr_get_super_partition_name(slot_number);
    if (access(configured.c_str(), F_OK) == 0 &&
        android::fs_mgr::ReadMetadata(configured, slot_number)) return configured;
    std::string result;
    for (const std::string name : {"system", "vendor", "odm", "super"}) {
        const std::string path = prefix + name + slot;
        if (path == configured || access(path.c_str(), F_OK) != 0) continue;
        if (!android::fs_mgr::ReadMetadata(path, slot_number)) continue;
        if (!result.empty()) {
            LOGERR("OP6xT: ambiguous retrofit metadata\\n");
            property_set("orangefox.op6xt.metadata_error", "1");
            return "";
        }
        result = path;
    }
    return result;
}""")
replace("partitionmanager.cpp", """return access(Get_Super_Partition().c_str(), F_OK) == 0;""",
        """return !Get_Super_Partition().empty();""")
replace("partitionmanager.cpp", """if (Get_Super_Status()) {
\t\tSetup_Super_Devices();
\t}""", """// OP6xT mapped validated logical partitions before selecting fstab.""")
replace("partitionmanager.cpp", """if (Get_Super_Status())
\t\t\tSetup_Super_Partition();""", """// Do not offer raw super backup/flash on multi-block retrofit layouts.
        if (Get_Super_Partition() == "/dev/block/by-name/super")
            Setup_Super_Partition();""")
replace("partitionmanager.cpp", """while (access(fstabEntry.blk_device.c_str(), F_OK) != 0) {
\t\tusleep(100);
\t}""", """for (int attempt = 0; access(fstabEntry.blk_device.c_str(), F_OK) != 0; ++attempt) {
        if (attempt >= 100) return false;
        usleep(100000);
    }""")
replace("gui/pages.cpp", """tw_y_offset = TW_Y_OFFSET;
\t\ttw_w_offset = TW_W_OFFSET;
\t\ttw_h_offset = TW_H_OFFSET;""", """tw_y_offset = gr_fb_height() == 2280 ? 100 : 80;
        tw_w_offset = TW_W_OFFSET;
        tw_h_offset = -tw_y_offset;""")
replace("data.cpp", """int of_status_placement = (atoi(OF_STATUS_H) / 2) - 28;
  int of_center_y = atoi(OF_SCREEN_H) / 2;""", """const bool op6 = TWFunc::Fox_Property_Get("orangefox.op6xt.device") == "enchilada";
  const char* op6xt_screen = op6 ? "2280" : "2340";
  const char* op6xt_status = op6 ? "100" : "80";
  int of_status_placement = (atoi(op6xt_status) / 2) - 28;
  int of_center_y = atoi(op6xt_screen) / 2;""")
replace("data.cpp", """mConst.SetValue(OF_SCREEN_H_S, OF_SCREEN_H);""", """mConst.SetValue(OF_SCREEN_H_S, op6xt_screen);""")
replace("data.cpp", """mData.SetValue(OF_SCREEN_NAV_H_S, OF_SCREEN_H);""", """mData.SetValue(OF_SCREEN_NAV_H_S, op6xt_screen);""")
replace("data.cpp", """mConst.SetValue(OF_STATUS_H_S, OF_STATUS_H);""", """mConst.SetValue(OF_STATUS_H_S, op6xt_status);""")
print("Unified recovery source patches applied.")
