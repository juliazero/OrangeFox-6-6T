"""Discover independent retrofit Super groups and keep backups tied to physical slots."""
from pathlib import Path
import hashlib, json, sys

root = Path(sys.argv[1]).resolve()
marker = root / 'bootable/recovery/.op6xt-legacy-pie-stage.json'
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
state = json.loads(marker.read_text()) if marker.exists() else None
if state is not None:
    for rel, digest in state.items():
        if sha((root / rel).read_text()) != digest:
            raise SystemExit(f'Staged source changed: {rel}')
if '// Dual-slot retrofit Super discovery.' in (root / 'bootable/recovery/partitionmanager.cpp').read_text():
    print('Dual-slot Super stage verified')
    sys.exit(0)
updates = {}
def replace(rel, old, new):
    rel = 'bootable/recovery/' + rel
    text = updates.get(rel, (root / rel).read_text())
    if new in text:
        return
    if text.count(old) != 1:
        raise ValueError(f'Unexpected source: {rel}: {old[:120]}')
    updates[rel] = text.replace(old, new, 1)

replace('partitionmanager.cpp',
    '''// Native super and the validated retrofit group have different backup layouts.
        if (Get_Super_Status())
            Setup_Super_Partition();''',
    '''// Native super and the validated retrofit group have different backup layouts.
        // Discover both slots even when the booted ROM uses static partitions.
        Setup_Super_Partition();''')
replace('partitions.hpp', 'void Setup_Super_Partition();',
    '''bool Validate_Retrofit_Super(const std::string& slot);
    void Register_Retrofit_Super(const std::string& slot);
    void Setup_Super_Partition();''')
rel='bootable/recovery/partitionmanager.cpp'
s=updates.get(rel,(root/rel).read_text())
tag='// Dual-slot retrofit Super discovery.'
if tag not in s:
    a=s.index('void TWPartitionManager::Setup_Super_Partition() {')
    b=s.index('\tTWPartition* superPartition = new TWPartition();',a)
    block=s[a:b]
    x=block.index('        const std::string parent = "/super" + slot;')
    y=block.index('        return;\n    }',x)
    registration=block[x:y]
    new=r'''// Dual-slot retrofit Super discovery.
bool TWPartitionManager::Validate_Retrofit_Super(const std::string& slot) {
    if ((slot != "_a" && slot != "_b") ||
        TWFunc::Fox_Property_Get("ro.virtual_ab.enabled") == "true")
        return false;
    const auto device = TWFunc::Fox_Property_Get("orangefox.op6xt.device");
    if (device != "fajita" && device != "enchilada") return false;
    const std::string base = "/dev/block/by-name/system" + slot;
    auto metadata = android::fs_mgr::ReadMetadata(base, slot == "_a" ? 0 : 1);
    if (!metadata || metadata->block_devices.size() != 3 ||
        metadata->geometry.metadata_slot_count != 2 ||
        (metadata->header.flags & LP_HEADER_FLAG_VIRTUAL_AB_DEVICE) ||
        android::fs_mgr::GetBlockDevicePartitionName(metadata->block_devices[0]) != "system" + slot)
        return false;
    std::vector<dev_t> ids;
    for (const auto& dev : metadata->block_devices) {
        const auto name = android::fs_mgr::GetBlockDevicePartitionName(dev);
        if (name != "system" + slot && name != "vendor" + slot && name != "odm" + slot)
            return false;
        const std::string path = "/dev/block/by-name/" + name;
        android::base::unique_fd fd(open(path.c_str(), O_RDONLY | O_CLOEXEC));
        struct stat st{};
        uint64_t size = 0;
        if (fd.get() < 0 || fstat(fd.get(), &st) || !S_ISBLK(st.st_mode) ||
            ioctl(fd.get(), BLKGETSIZE64, &size) || !dev.size || dev.size > size ||
            dev.first_logical_sector > dev.size / LP_SECTOR_SIZE ||
            std::find(ids.begin(), ids.end(), st.st_rdev) != ids.end())
            return false;
        ids.push_back(st.st_rdev);
    }
    for (const auto& extent : metadata->extents) {
        if (extent.target_type == LP_TARGET_TYPE_ZERO) continue;
        if (extent.target_type != LP_TARGET_TYPE_LINEAR ||
            extent.target_source >= metadata->block_devices.size()) return false;
        const auto& dev = metadata->block_devices[extent.target_source];
        const uint64_t limit = dev.size / LP_SECTOR_SIZE;
        if (extent.target_data < dev.first_logical_sector ||
            extent.target_data > limit || extent.num_sectors > limit - extent.target_data)
            return false;
    }
    return true;
}

void TWPartitionManager::Register_Retrofit_Super(const std::string& slot) {
    if (!Validate_Retrofit_Super(slot) || Find_Partition_By_Path("/super" + slot)) return;
'''+ '\n'.join(line[4:] for line in registration.splitlines())+r'''
}

void TWPartitionManager::Setup_Super_Partition() {
    if (Get_Super_Partition() != "/dev/block/by-name/super") {
        Register_Retrofit_Super("_a");
        Register_Retrofit_Super("_b");
        return;
    }
    if (!Get_Super_Status()) return;
'''
    updates[rel]=s[:a]+new+s[b:]

replace('partitionmanager.cpp',
    '''    if (Backup_List.find("/super_") != std::string::npos) {
        if (adbbackup || Get_Active_Slot_Suffix() != boot_slot ||
            Backup_List.find("/super_vendor_") != std::string::npos ||
            Backup_List.find("/super_odm_") != std::string::npos ||
            Backup_List.find("/super" + boot_slot + ";") == std::string::npos) {
            LOGERR("OP6xT: select the complete super group on the booted slot; reboot after switching slots\\n");
            return false;
        }''',
    '''    // Retain exclusive read claims on selected inactive backing devices
    // for the lifetime of the backup. No slot switch or mapping is needed.
    std::vector<android::base::unique_fd> inactive_super_claims;
    if (Backup_List.find("/super_") != std::string::npos) {
        const bool a = Backup_List.find("/super_a;") != std::string::npos;
        const bool b = Backup_List.find("/super_b;") != std::string::npos;
        if (adbbackup || (boot_slot != "_a" && boot_slot != "_b") ||
            Get_Active_Slot_Suffix() != boot_slot || (!a && !b) ||
            Backup_List.find("/super_vendor_") != std::string::npos ||
            Backup_List.find("/super_odm_") != std::string::npos) {
            LOGERR("OP6xT: select complete Super groups; reboot after switching slots\\n");
            return false;
        }
        for (const std::string slot : {"_a", "_b"}) {
            if (!(slot == "_a" ? a : b)) continue;
            if (!Validate_Retrofit_Super(slot) || !Find_Partition_By_Path("/super" + slot)) {
                LOGERR("OP6xT: selected Super layout is no longer valid\\n");
                return false;
            }
            if (slot != boot_slot) {
                for (const std::string name : {"system", "vendor", "odm"}) {
                    const std::string path = "/dev/block/by-name/" + name + slot;
                    android::base::unique_fd fd(open(path.c_str(), O_RDONLY | O_EXCL | O_CLOEXEC));
                    if (fd.get() < 0) {
                        LOGERR("OP6xT: inactive Super backing device is busy: %s\\n", path.c_str());
                        return false;
                    }
                    inactive_super_claims.push_back(std::move(fd));
                }
            }
        }''')
# Show complete backups for either slot, independently of the booted slot.
replace('partitionmanager.cpp',
    '''        std::vector<std::string> super_files;
        if (Get_Retrofit_Super_Images(Restore_Name, &super_files))
            Restore_List += "/super" + TWFunc::Fox_Property_Get("ro.boot.slot_suffix") + ";";''',
    '''        std::vector<std::string> super_files;
        for (const std::string slot : {"_a", "_b"}) {
            if (Get_Retrofit_Super_Images(Restore_Name, &super_files, slot))
                Restore_List += "/super" + slot + ";";
        }''')
replace('partitions.hpp',
    'bool Get_Retrofit_Super_Images(const std::string& folder, std::vector<std::string>* names);',
    'bool Get_Retrofit_Super_Images(const std::string& folder, std::vector<std::string>* names, const std::string& slot);')
replace('partitionmanager.cpp',
    '''        const std::string& folder, std::vector<std::string>* names) {
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    if ((slot != "_a" && slot != "_b") || Get_Active_Slot_Suffix() != slot ||
        Get_Super_Partition() != "/dev/block/by-name/system" + slot ||
        TWFunc::Fox_Property_Get("ro.virtual_ab.enabled") == "true")
        return false;''',
    '''        const std::string& folder, std::vector<std::string>* names, const std::string& slot) {
    if (!Validate_Retrofit_Super(slot)) return false;''')
replace('partitionmanager.cpp', 'if (!Get_Retrofit_Super_Images(folder, &files))',
    'if (Get_Active_Slot_Suffix() != slot || !Get_Retrofit_Super_Images(folder, &files, slot))')
# The inactive copy may be restored directly, using the same exclusive
# all-device preflight; active mappings are only torn down for active restores.
replace('partitions.hpp', 'bool Restore_Retrofit_Super(const std::string& folder);',
    'bool Restore_Retrofit_Super(const std::string& folder, const std::string& slot);')
replace('partitionmanager.cpp',
    '''bool TWPartitionManager::Restore_Retrofit_Super(const std::string& folder) {
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");''',
    '''bool TWPartitionManager::Restore_Retrofit_Super(const std::string& folder, const std::string& slot) {
    const std::string boot_slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");''')
replace('partitionmanager.cpp',
    'if (Get_Active_Slot_Suffix() != slot || !Get_Retrofit_Super_Images(folder, &files, slot))',
    'if (Get_Active_Slot_Suffix() != boot_slot || !Get_Retrofit_Super_Images(folder, &files, slot))')
replace('partitionmanager.cpp',
    '''#ifndef TW_EXCLUDE_APEX
    twrpApex apex;
    apex.Unmount();
#endif
    for (auto* part : Partitions) {
        if (part->Is_Super && part->Is_Mounted() &&
            (!part->UnMount(false) || part->Is_Mounted()))
            return fail("Unable to unmount a logical partition.");
    }
    // Mark this recovery session stale before removing its logical mappings.
    if (!TWFunc::Fox_Property_Set("orangefox.op6xt.super_reboot_required", "1"))
        return fail("Unable to mark the session for reboot.");
    if (!Unmap_Super_Devices())
        return fail("Unable to remove logical mappings; reboot recovery.");''',
    '''    if (slot == boot_slot) {
#ifndef TW_EXCLUDE_APEX
        twrpApex apex;
        apex.Unmount();
#endif
        for (auto* part : Partitions) {
            if (part->Is_Super && part->Is_Mounted() &&
                (!part->UnMount(false) || part->Is_Mounted()))
                return fail("Unable to unmount a logical partition.");
        }
    }
    // Mark this recovery session stale before any mapping change or write.
    if (!TWFunc::Fox_Property_Set("orangefox.op6xt.super_reboot_required", "1"))
        return fail("Unable to mark the session for reboot.");
    if (slot == boot_slot && !Unmap_Super_Devices())
        return fail("Unable to remove logical mappings; reboot recovery.");''')
replace('partitionmanager.cpp',
    '''        const auto slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
        if ((slot != "_a" && slot != "_b") || Restore_List != "/super" + slot + ";") {
            LOGERR("OP6xT: restore Super separately, on its original booted slot\\n");
            return false;
        }
        return Restore_Retrofit_Super(Restore_Name);''',
    '''        if (Restore_List != "/super_a;" && Restore_List != "/super_b;") {
            LOGERR("OP6xT: restore one original-slot Super group at a time\\n");
            return false;
        }
        return Restore_Retrofit_Super(Restore_Name, Restore_List == "/super_a;" ? "_a" : "_b");''')
replace('openrecoveryscript.cpp',
    '''} else if (Options.substr(i, 1) == "U" || Options.substr(i, 1) == "u") {
            const string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");''',
    '''} else if (Options.substr(i, 1) == "U" || Options.substr(i, 1) == "u" ||
                   Options.substr(i, 1) == "V" || Options.substr(i, 1) == "v") {
            string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
            if ((slot == "_a" || slot == "_b") && (Options.substr(i, 1) == "V" || Options.substr(i, 1) == "v"))
                slot = slot == "_a" ? "_b" : "_a";''')
replace('openrecoveryscript.cpp',
    '''} else if (value2[i] == 'U' || value2[i] == 'u') {
                            const string path = "/super" + TWFunc::Fox_Property_Get("ro.boot.slot_suffix") + ";";''',
    '''} else if (value2[i] == 'U' || value2[i] == 'u' || value2[i] == 'V' || value2[i] == 'v') {
                            string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
                            if ((slot == "_a" || slot == "_b") && (value2[i] == 'V' || value2[i] == 'v'))
                                slot = slot == "_a" ? "_b" : "_a";
                            const string path = "/super" + slot + ";";''')
replace('orscmd/orscmd.cpp', 'backup <SDCRBAEMU>', 'backup <SDCRBAEMUV>')
replace('orscmd/orscmd.cpp', 'restore <backupname-or-path> [SDCRBAEMU]', 'restore <backupname-or-path> [SDCRBAEMUV]')
replace('orscmd/orscmd.cpp', 'U: complete retrofit Super backup (booted slot)', 'U/V: Super backup (booted/other slot), UV: both')
replace('orscmd/orscmd.cpp', 'U: restore complete Super separately, on the original booted slot', 'U/V: restore one complete Super group to its original slot')
for rel, text in updates.items():
    (root / rel).write_text(text, encoding='utf-8', newline='\n')
    if state is not None: state[rel] = sha(text)
if state is not None: marker.write_text(json.dumps(state, indent=2) + '\n')
print('Dual-slot Super stage verified')
