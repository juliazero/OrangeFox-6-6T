"""Release verified recovery mappings before fastbootd owns the logical devices."""
from pathlib import Path
import hashlib,json,sys
root=Path(sys.argv[1]).resolve()
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
for rel,h in state.items():
    assert sha((root/rel).read_text())==h,rel
r='bootable/recovery/'
updates={}
def replace(rel,old,new):
    rel=r+rel
    s=updates.get(rel,(root/rel).read_text())
    if new in s:return
    assert s.count(old)==1,(rel,old,s.count(old))
    updates[rel]=s.replace(old,new,1)
replace('partitions.hpp','bool Unmap_Super_Devices();','bool Prepare_Fastbootd_Devices();\n\tbool Unmap_Super_Devices();')
replace('partitionmanager.cpp','#include <liblp/liblp.h>','#include <liblp/liblp.h>\n#include <libdm/dm.h>')
replace('partitionmanager.cpp','bool TWPartitionManager::Unmap_Super_Devices() {','''// fastbootd creates its own writable mappings. Recovery's temporary
// read-only mappings (and its unsuffixed aliases) must not survive handoff.
bool TWPartitionManager::Prepare_Fastbootd_Devices() {
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    const auto super = Get_Super_Partition();
    if ((slot != "_a" && slot != "_b") || super.empty() ||
        Get_Active_Slot_Suffix() != slot) return false;
    auto metadata = android::fs_mgr::ReadMetadata(super, slot == "_a" ? 0 : 1);
    if (!metadata) return false;
    auto& dm = android::dm::DeviceMapper::Instance();
    std::vector<std::string> names;
    std::vector<std::string> aliases;
    for (const auto& part : metadata->partitions) {
        const auto name = android::fs_mgr::GetPartitionName(part);
        if (!part.num_extents || (part.attributes & LP_PARTITION_ATTR_DISABLED)) continue;
        if (name.size() <= 2 || name.compare(name.size()-2, 2, slot) != 0 ||
            name.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") != std::string::npos)
            return false;
        names.push_back(name);
        std::string mapped;
        if (!dm.GetDmDevicePathByName(name, &mapped)) continue;
        const auto bare = name.substr(0, name.size()-2);
        for (const std::string base : {"/dev/block/by-name/", "/dev/block/bootdevice/by-name/"}) {
            const auto alias = base + bare;
            char target[256];
            const auto len = readlink(alias.c_str(), target, sizeof(target));
            if (len > 0 && static_cast<size_t>(len) < sizeof(target) &&
                std::string(target, len) == mapped) aliases.push_back(alias);
        }
    }
    if (!Unmap_Super_Devices()) {
        LOGERR("OP6xT: cannot release recovery logical partitions for fastbootd\\\\n");
        return false;
    }
    // A logical partition omitted from fstab can still have been mapped.
    // Destroy only names authenticated by the current slot's LP metadata.
    for (const auto& name : names) {
        if (dm.GetState(name) != android::dm::DmDeviceState::INVALID &&
            !android::fs_mgr::DestroyLogicalPartition(name)) return false;
        if (dm.GetState(name) != android::dm::DmDeviceState::INVALID) return false;
    }
    for (const auto& alias : aliases) {
        if (unlink(alias.c_str()) != 0 && errno != ENOENT) return false;
    }
    property_set("twrp.super.symlinks_created", "false");
    LOGINFO("OP6xT: recovery logical mappings released for fastbootd\\\\n");
    return true;
}

bool TWPartitionManager::Unmap_Super_Devices() {'''.replace('\\\\n','\\n'))
replace('twrp.cpp','''\t\tif (android::base::GetBoolProperty("ro.boot.dynamic_partitions", false)) {
\t\t\tPartitionManager.Unmap_Super_Devices();
\t\t}''','''        // The validated retrofit handoff already ran before UI startup.
        // Do not infer the layout from ro.boot.dynamic_partitions alone.''')
replace('twrp.cpp','''    if (op6xt_limited) {
        property_set("orangefox.op6xt.limited", "1");''','''    if (!op6xt_limited && startup.Get_Fastboot_Mode() && op6xt_dynamic &&
        !PartitionManager.Prepare_Fastbootd_Devices()) {
        LOGERR("OP6xT: fastbootd mapping handoff failed\\\\n");
        op6xt_limited = true;
    }
    if (op6xt_limited) {
        property_set("orangefox.op6xt.limited", "1");'''.replace('\\\\n','\\n'))
for rel,s in updates.items():
    (root/rel).write_text(s,encoding='utf-8',newline='\n')
    if rel in state:state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Fastbootd retrofit mapping handoff staged')
