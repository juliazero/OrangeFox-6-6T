from pathlib import Path
import sys,json,hashlib
root=Path(sys.argv[1]).resolve()
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
for rel,h in state.items():
 assert sha((root/rel).read_text())==h,rel
rel='system/vold/KeyStorage.cpp';p=root/rel;s=p.read_text()
a='#include <android/hardware/keymaster/4.0/IKeymasterDevice.h>\n'
b=a+'#include <android/hardware/keymaster/3.0/IKeymasterDevice.h>\n'
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b)
a='// Pie legacy FBE uses a credential-derived application ID plus a real\n'
b=r'''// KM3 uses the original hardware-auth-token bytes in Tag::AUTH_TOKEN.
// No software fallback, key upgrade, fabricated token or persistent writes.
static bool isOp6xtLegacyKm3() {
    return android::base::GetProperty("orangefox.op6xt.device", "") == "enchilada" &&
           android::base::GetProperty("keymaster_ver", "") == "3.0" &&
           android::base::GetProperty("orangefox.op6xt.crypto_backend", "") == "km3-vendor" &&
           android::base::GetProperty("orangefox.op6xt.crypto_profile", "") == "pie" &&
           android::base::GetProperty("crypto.ready", "") == "1";
}

static bool retrieveLegacyKm3Blob(const std::string& blob, const std::string& app_id,
                                  const std::string& encrypted, const std::string& token,
                                  KeyBuffer* key) {
    namespace k3 = android::hardware::keymaster::V3_0;
    using android::hardware::hidl_vec;
    using android::hardware::keymaster::V4_0::support::blob2hidlVec;
    if (!isOp6xtLegacyKm3() || blob.empty() ||
        encrypted.size() != 64 + GCM_NONCE_BYTES + GCM_MAC_BYTES ||
        (!token.empty() && token.size() != sizeof(hw_auth_token_t))) return false;
    auto device = k3::IKeymasterDevice::tryGetService("default");
    if (!device) return false;
    hidl_vec<k3::KeyParameter> params;
    params.resize(token.empty() ? 5 : 6);
    params[0].tag = k3::Tag::BLOCK_MODE; params[0].f.blockMode = k3::BlockMode::GCM;
    params[1].tag = k3::Tag::MAC_LENGTH; params[1].f.integer = GCM_MAC_BYTES * 8;
    params[2].tag = k3::Tag::PADDING; params[2].f.paddingMode = k3::PaddingMode::NONE;
    params[3].tag = k3::Tag::APPLICATION_ID; params[3].blob = blob2hidlVec(app_id);
    params[4].tag = k3::Tag::NONCE;
    params[4].blob = blob2hidlVec(encrypted.substr(0, GCM_NONCE_BYTES));
    if (!token.empty()) {
        params[5].tag = k3::Tag::AUTH_TOKEN; params[5].blob = blob2hidlVec(token);
    }
    k3::ErrorCode code = k3::ErrorCode::UNKNOWN_ERROR;
    uint64_t handle = 0;
    auto begin = device->begin(k3::KeyPurpose::DECRYPT, blob2hidlVec(blob), params,
        [&](k3::ErrorCode error, const hidl_vec<k3::KeyParameter>&, uint64_t op) {
            code = error; handle = op;
        });
    if (!begin.isOk() || code != k3::ErrorCode::OK) {
        LOG(ERROR) << "OP6xT legacy: KM3 begin failed: " << static_cast<int>(code);
        return false;
    }
    hidl_vec<k3::KeyParameter> finishParams;
    if (!token.empty()) {
        finishParams.resize(1);
        finishParams[0].tag = k3::Tag::AUTH_TOKEN;
        finishParams[0].blob = blob2hidlVec(token);
    }
    code = k3::ErrorCode::UNKNOWN_ERROR;
    KeyBuffer output;
    auto finish = device->finish(handle, finishParams,
        blob2hidlVec(encrypted.substr(GCM_NONCE_BYTES)), {},
        [&](k3::ErrorCode error, const hidl_vec<k3::KeyParameter>&,
            const hidl_vec<uint8_t>& plaintext) {
            code = error;
            if (error == k3::ErrorCode::OK) output.assign(plaintext.begin(), plaintext.end());
        });
    if (!finish.isOk() || code != k3::ErrorCode::OK || output.size() != 64) {
        device->abort(handle);
        LOG(ERROR) << "OP6xT legacy: KM3 finish failed: " << static_cast<int>(code);
        return false;
    }
    *key = std::move(output);
    LOG(INFO) << "OP6xT legacy: KM3 retrieval succeeded";
    return true;
}

'''+a
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
a='    const auto hat = legacy::support::hidlVec2AuthToken(blob2hidlVec(auth.legacy_gatekeeper_token));'
b='''    if (isOp6xtLegacyKm3())
        return retrieveLegacyKm3Blob(blob, app_id, encrypted, auth.legacy_gatekeeper_token, key);
'''+a
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
a='        android::base::GetProperty("orangefox.op6xt.stock_profile", "") == "oos9" &&'
b='        (android::base::GetProperty("orangefox.op6xt.stock_profile", "") == "oos9" || isOp6xtLegacyKm3()) &&'
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
a='        return retrievePieKm4Blob(blob, appId, encryptedMessage, {}, key);'
b='''        if (isOp6xtLegacyKm3())
            return retrieveLegacyKm3Blob(blob, appId, encryptedMessage, {}, key);
'''+a
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
# Never fall through to an unbounded or mutating legacy path on KM3.
a='    if (auth.usesKeymaster()) {\n        Keymaster keymaster;\n        if (!keymaster) return false;\n        km::AuthorizationSet keyParams = beginParams(appId);'
b='    if (isOp6xtLegacyKm3()) return false;\n'+a
if b not in s:
 assert s.count(a)==1;s=s.replace(a,b,1)
p.write_text(s,newline='\n');state[rel]=sha(s)
# Explicit link dependency for fresh builds.
for rel,a,b in [
 ('system/vold/Android.bp','        "android.hardware.keymaster@4.1",\n','        "android.hardware.keymaster@3.0",\n        "android.hardware.keymaster@4.1",\n'),
 ('bootable/recovery/Android.mk','LOCAL_SHARED_LIBRARIES += android.hardware.keymaster@4.0 libkeymaster4support','LOCAL_SHARED_LIBRARIES += android.hardware.keymaster@3.0 android.hardware.keymaster@4.0 libkeymaster4support')]:
 p=root/rel;s=p.read_text()
 if b not in s:
  assert s.count(a)==1;s=s.replace(a,b,1)
 p.write_text(s,newline='\n');state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print("V136 native KM3 stage PASS")