"""Choose EXT4 for stock OxygenOS Format Data, without changing ordinary wipes."""
from pathlib import Path
import hashlib,json,sys
root=Path(sys.argv[1]).resolve()
rel='bootable/recovery/partition.cpp'
p=root/rel
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
for name,h in state.items():
    assert sha((root/name).read_text())==h,name
s=p.read_text()
old='\tthe_wipe_fs = Fstab_File_System;\n#endif\n\tBasePartition* base_partition = make_partition();'
new='''\tthe_wipe_fs = Fstab_File_System;
#endif
    // Stock OxygenOS 10/11 accept only EXT4 userdata. Use the same
    // default on verified Pie installations so a later OTA can mount it.
    // Leave the actual filesystem probe and explicit filesystem changes alone.
    const std::string stock = android::base::GetProperty("orangefox.op6xt.stock_profile", "");
    if (Mount_Point == "/data" &&
        (stock == "oos9" || stock == "oos10" || stock == "oos11")) {
        if (DataManager::GetIntValue(TW_RM_RF_VAR) || Use_Rm_Rf) {
            LOGERR("OP6xT: disable rm -rf wiping before formatting OxygenOS userdata.\\n");
            return false;
        }
        the_wipe_fs = "ext4";
        LOGINFO("OP6xT: stock %s Format Data target: ext4\\n", stock.c_str());
    }
\tBasePartition* base_partition = make_partition();'''
if new.rsplit("\tBasePartition* base_partition = make_partition();",1)[0] not in s:
    assert s.count(old)==1
    s=s.replace(old,new,1)
    p.write_text(s,encoding='utf-8',newline='\n')
    state[rel]=sha(s)
    marker.write_text(json.dumps(state,indent=2)+'\n')
print('Stock OxygenOS EXT4 Format Data stage verified')
