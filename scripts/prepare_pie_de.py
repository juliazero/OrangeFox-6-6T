"""Use the stock Pie KM4 HAL for existing device-encrypted keys only."""
from pathlib import Path
import sys,json,hashlib
root=Path(sys.argv[1]).resolve()
rel='system/vold/KeyStorage.cpp'
p=root/rel
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
s=p.read_text()
assert state[rel]==sha(s),'Unexpected staged source'
if '// OP6xT stock Pie DE retrieval' not in s:
    start=s.index('    auto device = legacy::IKeymasterDevice::getService("default");',s.index('static bool retrieveLegacyGatekeeperKey'))
    end=s.index('\n}\n',start)+3
    common=s[start:end]
    # Share the existing hardware AES-GCM operation without changing HAT semantics.
    helper='''// OP6xT stock Pie DE retrieval: no keystore2 Binder SID dependency.
static bool retrievePieKm4Blob(const std::string& blob, const std::string& app_id,
                              const std::string& encrypted,
                              const android::hardware::keymaster::V4_0::HardwareAuthToken& hat,
                              KeyBuffer* key) {
    namespace legacy = android::hardware::keymaster::V4_0;
    using legacy::support::blob2hidlVec;
'''+common.replace('authenticated KM4','KM4')
    s=s[:start]+'''    return retrievePieKm4Blob(blob, app_id, encrypted, hat, key);
}
'''+s[end:]
    anchor='// Pie legacy FBE uses a credential-derived application ID plus a real'
    assert s.count(anchor)==1
    s=s.replace(anchor,helper+'\n'+anchor,1)
    anchor='    if (!auth.legacy_gatekeeper_token.empty()) {\n'
    assert s.count(anchor)==1
    s=s.replace(anchor,'''    // Only the two existing stock Pie DE keys are eligible. No CE key,
    // credential, policy migration or key upgrade is authorized by this branch.
    if (android::base::GetProperty("orangefox.op6xt.crypto_profile", "") == "pie" &&
        android::base::GetProperty("orangefox.op6xt.stock_profile", "") == "oos9" &&
        (dir == "/data/unencrypted/key" || dir == "/data/misc/vold/user_keys/de/0") &&
        auth.secret.empty() && auth.legacy_gatekeeper_token.empty()) {
        std::string stretching, blob;
        if (encryptedMessage.size() != 64 + GCM_NONCE_BYTES + GCM_MAC_BYTES ||
            !readFileToString(dir + "/stretching", &stretching) || stretching != "nopassword" ||
            !readFileToString(dir + "/" + kFn_keymaster_key_blob, &blob) || blob.empty())
            return false;
        // The TEE still authenticates the original key blob and GCM tag.
        return retrievePieKm4Blob(blob, appId, encryptedMessage, {}, key);
    }
'''+anchor,1)
    p.write_text(s,encoding='utf-8',newline='\n')
    state[rel]=sha(s)
    marker.write_text(json.dumps(state,indent=2)+'\n')
# Also support an existing, genuinely unprotected CE key on stock OOS 9.
# Retain the HAL's authorization and GCM checks and the CE policy reference check.
s=p.read_text()
assert state[rel]==sha(s),'Unexpected staged source'
for old,new in (("    // Only the two existing stock Pie DE keys are eligible. No CE key,\n    // credential, policy migration or key upgrade is authorized by this branch.","    // Existing stock Pie keys without a credential use the original KM4 blob.\n    // The HAL enforces its authorization parameters and GCM integrity. Authenticated\n    // CE keys still require their existing Gatekeeper/synthetic-password path."),
                ("        (dir == \"/data/unencrypted/key\" || dir == \"/data/misc/vold/user_keys/de/0\") &&","        (dir == \"/data/unencrypted/key\" || dir == \"/data/misc/vold/user_keys/de/0\" ||\n         dir == \"/data/misc/vold/user_keys/ce/0/current\") &&")):
    if new not in s:
        if s.count(old)!=1:
            raise SystemExit('Unexpected Pie default key anchor')
        s=s.replace(old,new,1)
p.write_text(s,encoding='utf-8',newline='\n')
state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Stock Pie default key source stage verified')
