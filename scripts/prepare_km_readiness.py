from pathlib import Path
import sys,json,hashlib
root=Path(sys.argv[1]).resolve()
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
for rel,h in state.items():
 assert sha((root/rel).read_text())==h,rel
rel='bootable/recovery/partition.cpp'
p=root/rel;s=p.read_text()
a='#include <android-base/properties.h>\n'
b=a+'#include <android/hidl/manager/1.0/IServiceManager.h>\n'
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
a='\tint retry_count = 3;\n\twhile (!android::keystore::Decrypt_DE() && --retry_count)'
b=r'''    // OP6xT: crypto.ready indicates configuration, not service registration.
    // On enchilada never call the blocking KM3 client until the HIDL service
    // manager actually lists the expected hardware service.
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.device") == "enchilada") {
        using android::hidl::manager::V1_0::IServiceManager;
        bool registered = false;
        for (int attempt = 0; attempt < 100 && !registered; ++attempt) {
            if (TWFunc::Fox_Property_Get("crypto.ready") != "1") break;
            auto manager = IServiceManager::tryGetService();
            if (manager) {
                bool km = false, gk = false;
                auto status = manager->list([&](const auto& services) {
                    for (const auto& service : services) {
                        const std::string name(service.c_str());
                        km |= name == "android.hardware.keymaster@3.0::IKeymasterDevice/default";
                        gk |= name == "android.hardware.gatekeeper@1.0::IGatekeeper/default";
                    }
                });
                registered = status.isOk() && km && gk;
            }
            if (!registered) usleep(100000);
        }
        if (!registered) {
            Is_Encrypted = true;
            Is_Decrypted = false;
            DataManager::SetValue(TW_IS_ENCRYPTED, 1);
            DataManager::SetValue(TW_IS_DECRYPTED, 0);
            DataManager::SetValue(TW_IS_FBE, 1);
            property_set("crypto.ready", "0");
            property_set("orangefox.op6xt.crypto_blocked", "1");
            LOGERR("OP6xT: KM3/Gatekeeper did not register; userdata remains locked.\n");
            return false;
        }
        LOGINFO("OP6xT: KM3/Gatekeeper registration confirmed.\n");
    }
'''+a
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
p.write_text(s,newline='\n');state[rel]=sha(s)
rel='bootable/recovery/twrp.cpp';p=root/rel;s=p.read_text()
a=r'''    if (TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty()) {
        LOGERR("OP6xT: cannot identify device\n");
        return -1;
    }
    const bool op6xt_aliases_ready = TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") == "1";'''
b=r'''    const bool op6xt_identity_ready = !TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty();
    if (!op6xt_identity_ready)
        LOGERR("OP6xT: cannot identify device; diagnostic mode\n");
    const bool op6xt_aliases_ready = op6xt_identity_ready &&
        TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") == "1";'''
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
p.write_text(s,newline='\n');state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print("V135 native readiness and diagnostic guard staged")