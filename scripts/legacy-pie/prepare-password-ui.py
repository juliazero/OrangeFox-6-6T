from pathlib import Path
import hashlib,json,sys,xml.etree.ElementTree as ET
root=Path(sys.argv[1])
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
for rel,d in state.items():
    assert sha((root/rel).read_text())==d,rel
updates={}
def replace(rel,old,new):
    s=updates.get(rel,(root/rel).read_text())
    assert s.count(old)==1,(rel,old)
    updates[rel]=s.replace(old,new,1)
v='system/vold/'
r='bootable/recovery/'
replace(v+'KeystoreInfo.hpp','bool isNumericCredential(const userid_t user_id);','bool isNumericCredential(const userid_t user_id);\nbool isPasswordCredential(const userid_t user_id);')
# Reuse exactly the existing read-only quality query and duplicate check.
s=(root/(v+'KeystoreInfo.cpp')).read_text()
a=s.index('bool KeystoreInfo::isNumericCredential(')
b=s.index('\n}',a)+2
old=s[a:b]
new=old.replace('isNumericCredential','isPasswordCredential').replace('numeric','password').replace('"131072"','"262144"').replace('"196608"','"327680"').replace('!strcmp(reinterpret_cast<const char*>(value), "327680")','!strcmp(reinterpret_cast<const char*>(value), "327680") ||\n                                !strcmp(reinterpret_cast<const char*>(value), "393216")')
replace(v+'KeystoreInfo.cpp',old,old+'\n\n'+new)
replace(v+'Decrypt.h','    int Get_Password_Type(const userid_t user_id, std::string& filename);','    int Get_Password_Type(const userid_t user_id, std::string& filename, bool* known = nullptr);')
replace(v+'Decrypt.cpp','extern "C" int Get_Password_Type(const userid_t user_id, std::string& filename) {','extern "C" int Get_Password_Type(const userid_t user_id, std::string& filename, bool* known) {\n    if (known) *known = false;')
replace(v+'Decrypt.cpp','            printf("password type: password/PIN\\n");','            if (known) *known = keystore_info.isPasswordCredential(user_id);\n            printf("password type: password/PIN\\n");')
replace(v+'Decrypt.cpp','\t\t\tprintf("password type: password\\n");','            if (known) *known = true;\n\t\t\tprintf("password type: password\\n");')
replace(v+'Decrypt.cpp','        printf("password type: password (legacy Gatekeeper)\\n");','        if (known) *known = info.isPasswordCredential(user_id);\n        printf("password type: password (legacy Gatekeeper)\\n");')
replace(r+'partitionmanager.cpp','\t\t\tuser.type = android::keystore::Get_Password_Type(userId, filename);','''            bool known = false;
\t\t\tuser.type = android::keystore::Get_Password_Type(userId, filename, &known);
            DataManager::SetValue("tw_crypto_password_known_" + to_string(userId), known ? 1 : 0);''')
replace(r+'partition.cpp','        int grid = DataManager::GetIntValue("tw_crypto_pattern_grid_0");','        DataManager::SetValue("tw_crypto_password_known", DataManager::GetIntValue("tw_crypto_password_known_0"));\n        int grid = DataManager::GetIntValue("tw_crypto_pattern_grid_0");')
replace(r+'gui/listbox.cpp','        int grid = DataManager::GetIntValue("tw_crypto_pattern_grid_" + item.variableValue);','        DataManager::SetValue("tw_crypto_password_known", DataManager::GetIntValue("tw_crypto_password_known_" + item.variableValue));\n        int grid = DataManager::GetIntValue("tw_crypto_pattern_grid_" + item.variableValue);')
replace(v+'Decrypt.cpp','if (Get_Password_Type(user_id, filename) == 0 && !Default_Password)','if (Get_Password_Type(user_id, filename, nullptr) == 0 && !Default_Password)')
theme=r+'gui/theme/portrait_hdpi/pages/mount.xml'
s=(root/theme).read_text()
a=s.index('<page name="decrypt">')
b=s.index('</page>',a)
part=s[a:b]
assert part.count('<listbox style="group_list">')==1
part=part.replace('<listbox style="group_list">','<listbox style="group_list">\n\t\t\t\t<condition var1="tw_crypto_password_known" op="!=" var2="1"/>')
updates[theme]=s[:a]+part+s[b:]
ET.fromstring(updates[theme])
for rel,s in updates.items():
    (root/rel).write_text(s)
    state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Password UI source changes:', *sorted(updates),sep='\n  ')
