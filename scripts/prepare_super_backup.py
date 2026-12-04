"""Stage slot-specific, read-only retrofit super backups and readable backup names."""
from pathlib import Path
import hashlib
import json
import sys

root = Path(sys.argv[1]).resolve()
marker = root / 'bootable/recovery/.op6xt-legacy-pie-stage.json'
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
state = json.loads(marker.read_text()) if marker.exists() else None
if state is not None:
    for rel, digest in state.items():
        if sha((root / rel).read_text()) != digest:
            raise SystemExit(f'Staged source changed: {rel}')
# The subsequent restore stage extends these exact source blocks.
if 'bool TWPartitionManager::Restore_Retrofit_Super(' in (root / 'bootable/recovery/partitionmanager.cpp').read_text():
    sys.exit(0)
updates = {}
def replace(rel, old, new):
    rel = 'bootable/recovery/' + rel
    text = updates.get(rel, (root / rel).read_text())
    if new in text:
        return
    if text.count(old) != 1:
        raise ValueError(f'Unexpected source: {rel}: {old[:80]}')
    updates[rel] = text.replace(old, new, 1)

if '// Use the installed ROM identity, not a spoofed or generic build ID.' not in (root / 'bootable/recovery/twrp-functions.cpp').read_text():
    replace('twrp-functions.cpp',
    'string propvalue = System_Property_Get("ro.build.display.id");',
    '''// Use the installed ROM identity, not a spoofed or generic build ID.
    string propvalue = Fox_Property_Get("orangefox.op6xt.oxygen_name");
    if (propvalue.empty())
        propvalue = Fox_Property_Get("orangefox.op6xt.rom_name");
    if (propvalue.empty())
        propvalue = "Custom ROM";
    // The existing backup name validator handles the date and length.
    for (char& ch : propvalue) {
        const unsigned char c = static_cast<unsigned char>(ch);
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == ' ' || c == '-' || c == '_' || c == '.'))
            ch = '_';
    }''')
replace('partitionmanager.cpp',
    '''// Do not offer raw super backup/flash on multi-block retrofit layouts.
        if (Get_Super_Partition() == "/dev/block/by-name/super")
            Setup_Super_Partition();''',
    '''// Native super and the validated retrofit group have different backup layouts.
        if (Get_Super_Status())
            Setup_Super_Partition();''')
replace('partitionmanager.cpp',
    '''void TWPartitionManager::Setup_Super_Partition() {
\tTWPartition* superPartition = new TWPartition();''',
    '''void TWPartitionManager::Setup_Super_Partition() {
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    const std::string base = Get_Super_Partition();
    if (base != "/dev/block/by-name/super") {
        // Retrofit metadata lives in system_<slot>; all physical backing
        // devices must be included, even if a particular extent is unused.
        // Expose a single grouped raw backup, never a fake flashable super.img.
        if ((slot != "_a" && slot != "_b") ||
            base != "/dev/block/by-name/system" + slot ||
            TWFunc::Fox_Property_Get("ro.virtual_ab.enabled") == "true")
            return;
        auto metadata = android::fs_mgr::ReadMetadata(base, slot == "_a" ? 0 : 1);
        if (!metadata || metadata->block_devices.size() != 3) return;
        std::vector<std::string> names;
        std::vector<dev_t> ids;
        for (const auto& dev : metadata->block_devices) {
            const auto name = android::fs_mgr::GetBlockDevicePartitionName(dev);
            if (name != "system" + slot && name != "vendor" + slot && name != "odm" + slot)
                return;
            struct stat st{};
            const std::string path = "/dev/block/by-name/" + name;
            if (stat(path.c_str(), &st) || !S_ISBLK(st.st_mode) ||
                std::find(ids.begin(), ids.end(), st.st_rdev) != ids.end())
                return;
            ids.push_back(st.st_rdev);
            names.push_back(name);
        }
        const std::string parent = "/super" + slot;
        std::vector<TWPartition*> group;
        for (const std::string name : {"system", "vendor", "odm"}) {
            const bool primary = name == "system";
            auto* part = new TWPartition();
            part->Mount_Point = primary ? parent : "/super_" + name + slot;
            part->Backup_Path = part->Mount_Point;
            part->Primary_Block_Device = "/dev/block/by-name/" + name + slot;
            part->Actual_Block_Device = part->Primary_Block_Device;
            part->Current_File_System = part->Fstab_File_System = "emmc";
            part->Setup_Image();
            part->Backup_Display_Name = primary
                ? std::string("Super (slot ") + (slot == "_a" ? "A)" : "B)")
                : "Super " + name;
            part->Display_Name = part->Backup_Display_Name;
            part->Can_Be_Backed_Up = true;
            part->Has_SubPartition = primary;
            part->Is_SubPartition = !primary;
            if (!primary) part->SubPartition_Of = parent;
            if (!part->Update_Size(false) || !part->Backup_Size) {
                delete part;
                for (auto* item : group) delete item;
                return;
            }
            group.push_back(part);
        }
        for (auto* part : group) {
            Add_Partition(part);
            Output_Partition(part);
        }
        LOGINFO("OP6xT: registered complete retrofit super backup for %s\\n", slot.c_str());
        return;
    }
\tTWPartition* superPartition = new TWPartition();''')
# Never allow a partial or wrong-slot backup via an explicitly selected child.
replace('partitionmanager.cpp',
    '''DataManager::GetValue("tw_backup_list", Backup_List);
\tLOGINFO("Backup_List: %s\\n", Backup_List.c_str());''',
    '''DataManager::GetValue("tw_backup_list", Backup_List);
    const auto boot_slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    if (Backup_List.find("/super_") != std::string::npos) {
        if (adbbackup || Get_Active_Slot_Suffix() != boot_slot ||
            Backup_List.find("/super_vendor_") != std::string::npos ||
            Backup_List.find("/super_odm_") != std::string::npos ||
            Backup_List.find("/super" + boot_slot + ";") == std::string::npos) {
            LOGERR("OP6xT: select the complete super group on the booted slot; reboot after switching slots\\n");
            return false;
        }
        // Do not read a live, writable logical filesystem while making a raw image.
        for (auto* part : Partitions) {
            if (part->Is_Super && part->Is_Mounted() &&
                (!part->UnMount(false) || part->Is_Mounted())) {
                LOGERR("OP6xT: cannot unmount logical partition for super backup\\n");
                return false;
            }
        }
        sync();
    }
\tLOGINFO("Backup_List: %s\\n", Backup_List.c_str());''')
# This is intentionally a backup-only candidate until grouped restore has
# a tested all-files preflight and an exclusive mapping teardown.
replace('partitionmanager.cpp',
    '''if (!Part->Is_SubPartition) {
\t\t\t\tif (Part->Backup_Path == Get_Android_Root_Path())''',
    '''if (!Part->Is_SubPartition && Part->Backup_Path.find("/super_") != 0) {
\t\t\t\tif (Part->Backup_Path == Get_Android_Root_Path())''')
replace('partitionmanager.cpp',
    '''DataManager::GetValue("tw_restore_selected", Restore_List);

\tif (!Restore_List.empty()) {''',
    '''DataManager::GetValue("tw_restore_selected", Restore_List);
    if (Restore_List.find("/super_") != std::string::npos) {
        LOGERR("OP6xT: grouped retrofit super restore is not enabled in this candidate\\n");
        return false;
    }

\tif (!Restore_List.empty()) {''')
replace('partition.cpp',
    '''bool TWPartition::Restore(PartitionSettings *part_settings) {''',
    '''bool TWPartition::Restore(PartitionSettings *part_settings) {
    if (Backup_Path.find("/super_") == 0) {
        LOGERR("OP6xT: grouped retrofit super restore is not enabled in this candidate\\n");
        return false;
    }''')
# Expose the same validated group through ORS for unattended backups.
replace('openrecoveryscript.cpp',
    """\t\t} else if (Options.substr(i, 1) == "B" || Options.substr(i, 1) == "b") {
\t\t\tBackup_List += "/boot;";""",
    """        } else if (Options.substr(i, 1) == "U" || Options.substr(i, 1) == "u") {
            const string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
            const string path = "/super" + slot;
            if ((slot != "_a" && slot != "_b") ||
                !PartitionManager.Find_Partition_By_Path(path)) {
                LOGERR("OP6xT: no validated retrofit super group on booted slot\\n");
                return 1;
            }
            if (Backup_List.find(path + ";") == string::npos)
                Backup_List += path + ";";
            gui_print("Super (slot %s)\\n", slot == "_a" ? "A" : "B");
\t\t} else if (Options.substr(i, 1) == "B" || Options.substr(i, 1) == "b") {
\t\t\tBackup_List += "/boot;";""")
replace('orscmd/orscmd.cpp',
    'printf("  backup <SDCRBAEM> [backupname]\\n");',
    'printf("  backup <SDCRBAEMU> [backupname]\\n");\n    printf("    U: complete retrofit Super backup (booted slot)\\n");')
for rel, text in updates.items():
    (root / rel).write_text(text, encoding='utf-8', newline='\n')
    if state is not None:
        state[rel] = sha(text)
if state is not None:
    marker.write_text(json.dumps(state, indent=2) + '\n')
print('Retrofit super backup and ROM-based names staged')
