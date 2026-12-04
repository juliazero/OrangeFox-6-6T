"""Add an exclusive, verified same-slot restore for complete retrofit Super images."""
from pathlib import Path
import hashlib, json, sys

root = Path(sys.argv[1]).resolve()
recipe = Path(__file__).resolve().parent
marker = root / 'bootable/recovery/.op6xt-legacy-pie-stage.json'
state = json.loads(marker.read_text()) if marker.exists() else None
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
if state is not None:
    for rel, digest in state.items():
        if sha((root / rel).read_text()) != digest:
            raise SystemExit(f'Staged source changed: {rel}')
if '// Dual-slot retrofit Super discovery.' in (root / 'bootable/recovery/partitionmanager.cpp').read_text():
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

replace('partitionmanager.cpp', '#include <linux/fs.h>',
    '#include <linux/fs.h>\n#include <openssl/sha.h>\n#include <android-base/unique_fd.h>')
replace('partitions.hpp', 'void Setup_Super_Partition();',
    'bool Get_Retrofit_Super_Images(const std::string& folder, std::vector<std::string>* names);\n'
    '\tbool Restore_Retrofit_Super(const std::string& folder);\n\tvoid Setup_Super_Partition();')
replace('partitionmanager.cpp', 'void TWPartitionManager::Setup_Super_Partition() {',
    (recipe / 'op6xt-super-restore.inc').read_text() + '\nvoid TWPartitionManager::Setup_Super_Partition() {')
replace('partitionmanager.cpp',
    '''    if (Restore_List.find("/super_") != std::string::npos) {
        LOGERR("OP6xT: grouped retrofit super restore is not enabled in this candidate\\n");
        return false;
    }''',
    '''    if (Restore_List.find("/super_") != std::string::npos) {
        const auto slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
        if ((slot != "_a" && slot != "_b") || Restore_List != "/super" + slot + ";") {
            LOGERR("OP6xT: restore Super separately, on its original booted slot\\n");
            return false;
        }
        return Restore_Retrofit_Super(Restore_Name);
    }''')
replace('partitionmanager.cpp', '''\t\tclosedir(d);
\t}

\tif (adbbackup) {
\t\tRestore_List = "ADB_Backup;";''',
    '''\t\tclosedir(d);
        std::vector<std::string> super_files;
        if (Get_Retrofit_Super_Images(Restore_Name, &super_files))
            Restore_List += "/super" + TWFunc::Fox_Property_Get("ro.boot.slot_suffix") + ";";
\t}

\tif (adbbackup) {
\t\tRestore_List = "ADB_Backup;";''')
replace('partitionmanager.cpp', '''\t\t\t// Strip off three components
\t\t\tchar str[256];''',
    '''        // Discover retrofit images only as a complete, validated group.
        if (strncmp(de->d_name, "super_", 6) == 0) continue;
\t\t\t// Strip off three components
\t\t\tchar str[256];''')
replace('partitionmanager.cpp', '''        // Do not read a live, writable logical filesystem while making a raw image.''',
    '''        // A grouped Super restore requires all three SHA-256 sidecars.
        part_settings.generate_digest = true;
        // Do not read a live, writable logical filesystem while making a raw image.''')
replace('twrpDigestDriver.cpp', '\tif (use_sha2) {\n#ifndef TW_NO_SHA2_LIBRARY',
    '''    // A retrofit Super image must carry SHA-256, independent of global preferences.
    const std::string basename = TWFunc::Get_Filename(Full_Filename);
    if (basename == "super_a.emmc.win" || basename == "super_b.emmc.win" ||
        basename == "super_vendor_a.emmc.win" || basename == "super_vendor_b.emmc.win" ||
        basename == "super_odm_a.emmc.win" || basename == "super_odm_b.emmc.win")
        use_sha2 = 1;
\tif (use_sha2) {
#ifndef TW_NO_SHA2_LIBRARY''')
replace('openrecoveryscript.cpp', '''\t\t\t\t\tchar empt[50];
\t\t\t\t\tstrcpy(empt, "(Current Date)");
\t\t\t\t\tDataManager::SetValue(TW_BACKUP_NAME, empt);''',
    '''                    TWFunc::Auto_Generate_Backup_Name();''')
replace('openrecoveryscript.cpp',
    '''\t\t\t\t\t\t} else if ((value2[i] == 'B' || value2[i] == 'b') && Partition_List.find("/boot;") != string::npos) {''',
    '''                        } else if (value2[i] == 'U' || value2[i] == 'u') {
                            const string path = "/super" + TWFunc::Fox_Property_Get("ro.boot.slot_suffix") + ";";
                            if (Partition_List.find(path) == string::npos) {
                                LOGERR("OP6xT: no complete same-slot Super backup\\n");
                                Restore_List.clear();
                                break;
                            }
                            if (Restore_List.find(path) == string::npos)
                                Restore_List += path;
\t\t\t\t\t\t} else if ((value2[i] == 'B' || value2[i] == 'b') && Partition_List.find("/boot;") != string::npos) {''')
replace('orscmd/orscmd.cpp', 'printf("  restore <backupname-or-path> [SDCRBAEM]\\n");',
    'printf("  restore <backupname-or-path> [SDCRBAEMU]\\n");\n'
    '    printf("    U: restore complete Super separately, on the original booted slot\\n");')
replace('twrp-functions.cpp', 'bool TWFunc::Block_Operations_Until_Reboot() {',
    '''bool TWFunc::Block_Operations_Until_Reboot() {
    if (Fox_Property_Get("orangefox.op6xt.super_reboot_required") == "1") {
        LOGERR("OP6xT: reboot recovery before further operations\\n");
        return true;
    }''')
for sig in ('int TWPartitionManager::Run_Backup(bool adbbackup) {',
            'int TWPartitionManager::Run_Restore(const string& Restore_Name) {',
            'int TWPartitionManager::Wipe_By_Path(string Path) {',
            'int TWPartitionManager::Wipe_By_Path(string Path, string New_File_System) {'):
    replace('partitionmanager.cpp', sig,
            sig + '\n    if (TWFunc::Block_Operations_Until_Reboot()) return false;')
for rel, text in updates.items():
    (root / rel).write_text(text, encoding='utf-8', newline='\n')
    if state is not None:
        state[rel] = sha(text)
if state is not None:
    marker.write_text(json.dumps(state, indent=2) + '\n')
print('Verified retrofit Super restore staged')
