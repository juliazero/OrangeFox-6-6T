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
    if new in s: return
    assert s.count(old)==1,(rel,old)
    updates[rel]=s.replace(old,new,1)
v='system/vold/'
r='bootable/recovery/'
replace(v+'KeystoreInfo.hpp','bool isNumericCredential(const userid_t user_id);','bool isNumericCredential(const userid_t user_id);\nint getPatternGridSize(const userid_t user_id);')
replace(v+'KeystoreInfo.cpp','std::string KeystoreInfo::getAlias(std::string handle) {', '''// Read only the public grid-size setting for the selected user.
 // Return 0 for missing, -1 for an invalid or inaccessible setting.
int KeystoreInfo::getPatternGridSize(const userid_t user_id) {
    sqlite3* db = nullptr;
    sqlite3_stmt* stmt = nullptr;
    int grid = -1;
    if (sqlite3_open_v2("/data/system/locksettings.db", &db,
                        SQLITE_OPEN_READONLY, nullptr) == SQLITE_OK) {
        const char* sql = "SELECT value FROM locksettings WHERE name='lock_pattern_size' AND user=?";
        if (sqlite3_prepare_v2(db, sql, -1, &stmt, nullptr) == SQLITE_OK &&
            sqlite3_bind_int64(stmt, 1, user_id) == SQLITE_OK) {
            const int rc = sqlite3_step(stmt);
            if (rc == SQLITE_DONE) grid = 0;
            else if (rc == SQLITE_ROW) {
                const unsigned char* value = sqlite3_column_text(stmt, 0);
                if (value && sqlite3_column_bytes(stmt, 0) == 1 &&
                    value[0] >= '3' && value[0] <= '6') {
                    const int candidate = value[0] - '0';
                    if (sqlite3_step(stmt) == SQLITE_DONE) grid = candidate;
                }
            }
        }
    }
    if (stmt) sqlite3_finalize(stmt);
    if (db) sqlite3_close(db);
    return grid;
}

std::string KeystoreInfo::getAlias(std::string handle) {''')
replace(v+'Decrypt.h','    int Get_Password_Type(const userid_t user_id, std::string& filename);','    int Get_Password_Type(const userid_t user_id, std::string& filename);\n    int Get_Pattern_Grid_Size(const userid_t user_id);')
replace(v+'Decrypt.cpp','extern "C" int Get_Password_Type(const userid_t user_id, std::string& filename) {','''extern "C" int Get_Pattern_Grid_Size(const userid_t user_id) {
    KeystoreInfo info;
    int grid = info.getPatternGridSize(user_id);
    // Verified stock Pie profile uses the platform's fixed 3x3 grid.
    // Unknown ROMs or ambiguous values retain manual fallback.
    if (grid == 0 && android::base::GetProperty("orangefox.op6xt.crypto_profile", "") == "pie")
        grid = 3;
    printf("OP6xT pattern grid: user %u, %d (0 or -1 means manual)\\n", user_id, grid);
    return grid >= 3 && grid <= 6 ? grid : 0;
}

extern "C" int Get_Password_Type(const userid_t user_id, std::string& filename) {''')
replace(r+'partitionmanager.cpp','\t\t\tuser.type = android::keystore::Get_Password_Type(userId, filename);','''\t\t\tuser.type = android::keystore::Get_Password_Type(userId, filename);
            int grid = user.type == 2 ? android::keystore::Get_Pattern_Grid_Size(userId) : 0;
            DataManager::SetValue("tw_crypto_pattern_grid_" + to_string(userId), grid);''')
replace(r+'partition.cpp','\t\tDataManager::SetValue(TW_CRYPTO_PWTYPE, pwd_type);','''        int grid = DataManager::GetIntValue("tw_crypto_pattern_grid_0");
        DataManager::SetValue("tw_crypto_pattern_grid_known", grid >= 3 && grid <= 6 ? 1 : 0);
        DataManager::SetValue("tw_gui_pattern_grid_size", grid >= 3 && grid <= 6 ? grid : 3);
\t\tDataManager::SetValue(TW_CRYPTO_PWTYPE, pwd_type);''')
replace(r+'gui/listbox.cpp','\t\tDataManager::SetValue("tw_crypto_pwtype", item.id);','''        int grid = DataManager::GetIntValue("tw_crypto_pattern_grid_" + item.variableValue);
        DataManager::SetValue("tw_crypto_pattern_grid_known", grid >= 3 && grid <= 6 ? 1 : 0);
        DataManager::SetValue("tw_gui_pattern_grid_size", grid >= 3 && grid <= 6 ? grid : 3);
\t\tDataManager::SetValue("tw_crypto_pwtype", item.id);''')
# Ensure the widget adopts the stored grid when its page gets focus,
# including after theme reload. Only the decrypt widget uses this variable.
replace(r+'gui/objects.hpp','\tvirtual std::string GetObjectType() const { return "GUIPatternPassword"; }','\tvirtual void SetPageFocus(int inFocus);\n\tvirtual std::string GetObjectType() const { return "GUIPatternPassword"; }')
replace(r+'gui/patternpassword.cpp','int GUIPatternPassword::NotifyVarChange(const std::string& varName, const std::string& value)','''void GUIPatternPassword::SetPageFocus(int inFocus) {
    if (inFocus && mSizeVar == "tw_gui_pattern_grid_size") {
        int grid = DataManager::GetIntValue(mSizeVar);
        Resize(grid >= 3 && grid <= 6 ? grid : 3);
        mUpdate = true;
    }
}

int GUIPatternPassword::NotifyVarChange(const std::string& varName, const std::string& value)''')
replace(r+'gui/patternpassword.cpp','\t\tResize(atoi(value.c_str()));','\t\tint grid = atoi(value.c_str());\n\t\tResize(grid >= 3 && grid <= 6 ? grid : 3);')
theme=r+'gui/theme/portrait_hdpi/pages/mount.xml'
s=(root/theme).read_text()
a=s.index('<page name="decrypt_pattern">')
b=s.index('</page>',a)
part=s[a:b]
assert part.count('<button style="btn_flat_qw">')==4
part=part.replace('<button style="btn_flat_qw">','<button style="btn_flat_qw">\n\t\t\t\t<condition var1="tw_crypto_pattern_grid_known" op="!=" var2="1"/>')
updates[theme]=s[:a]+part+s[b:]
ET.fromstring(updates[theme])
# Initial values ensure no invalid grid reaches the renderer on non-FBE screens.
for rel,s in updates.items():
    (root/rel).write_text(s)
    state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Pattern grid source changes:', *sorted(updates),sep='\n  ')
