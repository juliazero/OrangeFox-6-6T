"""Stage the device-tested Android 11 legacy-keystore compatibility.
Requires the legacy candidate source transforms; does not touch the phone.
"""
from pathlib import Path
import hashlib, json, sys
root=Path(sys.argv[1]).resolve()
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
for rel,digest in state.items():
    if sha((root/rel).read_text())!=digest:
        raise SystemExit(f'Candidate source changed: {rel}')
updates={}
rels=['system/vold/Decrypt.cpp','system/security/keystore2/src/legacy_migrator.rs','system/security/keystore2/src/security_level.rs']
if 'OP6xT R: staged legacy LockSettings entry in RAM' in (root/rels[0]).read_text():
    assert all(rel in state for rel in rels)
    print('R legacy compatibility already staged and verified')
    raise SystemExit(0)
p=root/'system/vold/Decrypt.cpp';s=p.read_text()
def replace(a,b):
 global s
 assert s.count(a)==1,(a[:90],s.count(a));s=s.replace(a,b)
replace('\t/* C++ replacement for function of the same name\n', '''    // R legacy LockSettings entries may only be migrated from a RAM copy.
    static bool stageRLockSettings(const std::string& alias, userid_t user) {
        if (user != 0 || android::base::GetProperty("ro.build.version.release", "") != "11" ||
            android::base::GetProperty("orangefox.op6xt.crypto_profile", "") != "pie" ||
            alias.compare(0, 19, "synthetic_password_") != 0 || alias.size() <= 19 || alias.size() > 35 ||
            alias.find_first_not_of("0123456789abcdef", 19) != std::string::npos) return false;
        const std::string source = "/data/misc/keystore/user_0/";
        const std::string dest = "/tmp/misc/keystore/user_0/";
        const std::string name = "1000_USRPKEY_" + alias;
        const std::string chr = ".1000_chr_USRPKEY_" + alias;
        struct stat st{};
        if (lstat((source + name).c_str(), &st) || !S_ISREG(st.st_mode)) return false;
        if (mkdir(dest.c_str(), 0700) && errno != EEXIST) return false;
        if (lstat(dest.c_str(), &st) || !S_ISDIR(st.st_mode)) return false;
        std::string blob, params;
        if (!android::base::ReadFileToString(source + name, &blob) ||
            !android::base::ReadFileToString(source + chr, &params) ||
            blob.size() < 40 || blob.size() > 65536 || params.empty() || params.size() > 65536)
            return false;
        // Critical-to-device-encryption key, not password-superencrypted.
        if (static_cast<unsigned char>(blob[0]) != 3 || static_cast<unsigned char>(blob[1]) != 4 ||
            static_cast<unsigned char>(blob[2]) != 8) return false;
        if (!android::base::WriteStringToFile(params, dest + chr, 0600, 0, 0) ||
            !android::base::WriteStringToFile(blob, dest + name, 0600, 0, 0)) return false;
        printf("OP6xT R: staged legacy LockSettings entry in RAM\\n");
        return true;
    }

\t/* C++ replacement for function of the same name
''')
replace('\t\tunsigned char* byteptr = (unsigned char*)spblob_data.data();','\t\tif (spblob_data.size() < 2 + 12 + 16) return disk_decryption_secret_key;\n\t\tunsigned char* byteptr = (unsigned char*)spblob_data.data();')
replace('\t\t\tauto rc = keystore->getKeyEntry(keyDescriptor(keystore_alias), &keyEntryResponse);','''            if (!keystore) return disk_decryption_secret_key;
            if (android::base::GetProperty("ro.build.version.release", "") == "11" &&
                android::base::GetProperty("orangefox.op6xt.crypto_profile", "") == "pie") {
                if (!stageRLockSettings(keystore_alias, user_id)) {
                    printf("OP6xT R: legacy LockSettings staging failed\\n");
                    return disk_decryption_secret_key;
                }
            }
\t\t\tauto rc = keystore->getKeyEntry(keyDescriptor(keystore_alias), &keyEntryResponse);''')
replace('\t\t\tsize_t keystore_result_size = optPlaintext->size();','\t\t\tif (!optPlaintext || optPlaintext->size() <= 12 + 16) return disk_decryption_secret_key;\n\t\t\tsize_t keystore_result_size = optPlaintext->size();')
a=s.index('\t\t\tEVP_DecryptInit(d_ctx, EVP_aes_256_gcm(), key, intermediate_iv);');b=s.index('\t\t\t// printf("secret key:',a)
s=s[:a]+'''            unsigned char* secret_key = (unsigned char*)malloc(cipher_size);
            bool authenticated = d_ctx && secret_key && cipher_size > 16 &&
                EVP_DecryptInit(d_ctx, EVP_aes_256_gcm(), key, intermediate_iv) == 1 &&
                EVP_DecryptUpdate(d_ctx, secret_key, &actual_size, intermediate_cipher_text, cipher_size - 16) == 1 &&
                EVP_CIPHER_CTX_ctrl(d_ctx, EVP_CTRL_GCM_SET_TAG, 16,
                    const_cast<unsigned char*>(intermediate_cipher_text + cipher_size - 16)) == 1 &&
                EVP_DecryptFinal_ex(d_ctx, secret_key + actual_size, &final_size) == 1;
            EVP_CIPHER_CTX_free(d_ctx);
            free(personalized_application_id);
            free(keystore_result);
            if (!authenticated) {
                free(secret_key);
                printf("OP6xT: synthetic password GCM authentication failed\\n");
                return disk_decryption_secret_key;
            }
            int secret_key_real_size = actual_size + final_size;
'''+s[b:]
replace('\t\t\tGKResponse gkResponse;','\t\t\tGKResponse gkResponse;\n            bool gk_verified = false;')
replace('[&gkResponse]\n','[&gkResponse, &gk_verified]\n')
replace('if (rsp.code >= android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::STATUS_OK) {','if (rsp.code >= android::hardware::gatekeeper::V1_0::GatekeeperStatusCode::STATUS_OK && rsp.data.size() == sizeof(hw_auth_token_t)) {')
replace('ALOGE("error: could not connect to keystore service\\n");','ALOGE("error: could not connect to keystore service\\n");\n                                                return;')
replace('auto binder_result = service->addAuthToken(authToken);','auto binder_result = service->addAuthToken(authToken);\n                                            gk_verified = binder_result.isOk();')
replace('if (!hwRet.isOk()) {\n\t\t\t\tprintf("gatekeeper verification failed','if (!hwRet.isOk() || !gk_verified) {\n\t\t\t\tprintf("gatekeeper verification failed')
# Never stage legacy keys before actual Gatekeeper authorization; do not use the test path for default password or Weaver.
replace('\tsecret = android::keystore::unwrapSyntheticPasswordBlob', '''    if (android::base::GetProperty("ro.build.version.release", "") == "11" &&
        android::base::GetProperty("orangefox.op6xt.crypto_profile", "") == "pie" &&
        (Password == "!" || Is_Weaver(spblob_path, handle_str))) {
        printf("OP6xT R: untested default/Weaver profile refused\\n");
        return Free_Return(retval, weaver_key, &pwd);
    }
\tsecret = android::keystore::unwrapSyntheticPasswordBlob''')
updates[str(p.relative_to(root))]=s
p=root/'system/security/keystore2/src/legacy_migrator.rs';s=p.read_text();a='Self::WIFI_NAMESPACE => Self::AID_WIFI,\n                    _ => {';assert s.count(a)==1
s=s.replace(a,'''Self::WIFI_NAMESPACE => Self::AID_WIFI,
                    103 if key.alias.as_ref().map(|a| a.starts_with("synthetic_password_")).unwrap_or(false)
                        && keystore2_system_property::PropertyWatcher::new("orangefox.op6xt.crypto_profile")
                            .and_then(|mut p| p.read(|_, value| Ok(value == "pie"))).unwrap_or(false)
                        && keystore2_system_property::PropertyWatcher::new("ro.build.version.release")
                            .and_then(|mut p| p.read(|_, value| Ok(value == "11"))).unwrap_or(false)
                        => 1000,
                    _ => {''');updates[str(p.relative_to(root))]=s
p=root/'system/security/keystore2/src/security_level.rs';s=p.read_text();a='if key_id_guard.is_none() &&\n                    keystore2_system_property::PropertyWatcher::new("orangefox.op6xt.crypto_profile")';assert s.count(a)==1;s=s.replace(a,'if keystore2_system_property::PropertyWatcher::new("orangefox.op6xt.crypto_profile")');updates[str(p.relative_to(root))]=s
if '--check' in sys.argv[2:]:
    print('R compatibility source preflight OK:', *updates, sep='\n  ')
    raise SystemExit(0)
for rel,content in updates.items():
    (root/rel).write_text(content,encoding='utf-8',newline='\n')
    state[rel]=sha(content)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('R compatibility source changes staged')
