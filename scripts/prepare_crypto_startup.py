"""Refuse unprepared FBE initialization and show diagnostic UI instead of hanging."""
from pathlib import Path
import sys,json,hashlib
root=Path(sys.argv[1]).resolve()
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
for rel,h in state.items():
    assert sha((root/rel).read_text())==h,rel
updates={}
def replace(rel,old,new):
    rel='bootable/recovery/'+rel
    text=updates.get(rel,(root/rel).read_text())
    if new in text:return
    if rel == 'bootable/recovery/partition.cpp' and old.startswith('\tint retry_count = 3;') and '// OP6xT: do not enter a blocking Keymaster lookup when preparation failed.' in text:
        # The later KM3 stage inserts a registration guard before the retry loop.
        return
    assert text.count(old)==1,(rel,old[:100])
    updates[rel]=text.replace(old,new,1)
replace('partition.cpp', '''\tint retry_count = 3;
\twhile (!android::keystore::Decrypt_DE() && --retry_count)''', '''    // OP6xT: do not enter a blocking Keymaster lookup when preparation failed.
    for (int attempt = 0; attempt < 150 &&
         TWFunc::Fox_Property_Get("crypto.ready") != "1"; ++attempt) {
        usleep(100000);
    }
    if (TWFunc::Fox_Property_Get("crypto.ready") != "1") {
        Is_Encrypted = true;
        Is_Decrypted = false;
        DataManager::SetValue(TW_IS_ENCRYPTED, 1);
        DataManager::SetValue(TW_IS_DECRYPTED, 0);
        DataManager::SetValue(TW_IS_FBE, 1);
        property_set("orangefox.op6xt.crypto_blocked", "1");
        LOGERR("OP6xT: crypto preparation failed; userdata remains locked.\\n");
        return false;
    }
\tint retry_count = 3;
\twhile (!android::keystore::Decrypt_DE() && --retry_count)''')
replace('partition.cpp', '''    // OP6xT: do not enter a blocking Keymaster lookup when preparation failed.''', '''    // OP6xT: refuse a proven on-disk FBE version mismatch before key operations.
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.fbe_mismatch") == "1") {
        Is_Encrypted = true;
        Is_Decrypted = false;
        DataManager::SetValue(TW_IS_ENCRYPTED, 1);
        DataManager::SetValue(TW_IS_DECRYPTED, 0);
        DataManager::SetValue(TW_IS_FBE, 1);
        property_set("orangefox.op6xt.crypto_blocked", "1");
        LOGERR("OP6xT: incompatible userdata FBE policy; no key initialization attempted.\\n");
        return false;
    }
    // OP6xT: do not enter a blocking Keymaster lookup when preparation failed.''')
replace('partition.cpp', '''\t\tif (!Decrypt_FBE_DE() && strcmp(crypto_state, "error") != 0) {''', '''        const bool de_ok = Decrypt_FBE_DE();
        if (!de_ok && TWFunc::Path_Exists("/data/unencrypted/key/version")) {
            Is_Encrypted = true;
            Is_Decrypted = false;
            DataManager::SetValue(TW_IS_ENCRYPTED, 1);
            DataManager::SetValue(TW_IS_DECRYPTED, 0);
            DataManager::SetValue(TW_IS_FBE, 1);
            property_set("orangefox.op6xt.crypto_blocked", "1");
            LOGERR("OP6xT: DE initialization failed; refusing to expose locked storage.\\n");
        }
        if (TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1") {
            if (!UnMount(false))
                LOGERR("OP6xT: failed to unmount locked userdata; reboot required.\\n");
            return;
        }
\t\tif (!de_ok && strcmp(crypto_state, "error") != 0) {''')
replace('partitionmanager.cpp', '\t\t\t(*iter)->Partition_Post_Processing(Display_Error);\n\n\t\t\tif ((*iter)->Is_Storage)', '            // OP6xT: continue registering partitions without reopening locked userdata.\n\t\t\t(*iter)->Partition_Post_Processing(Display_Error);\n\t\t\tif ((*iter)->Is_Storage)')
replace('partitionmanager.cpp', '''int TWPartitionManager::Decrypt_Device(string Password, int user_id) {
#ifdef TW_INCLUDE_CRYPTO
''', '''int TWPartitionManager::Decrypt_Device(string Password, int user_id) {
#ifdef TW_INCLUDE_CRYPTO
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1") {
        LOGERR("OP6xT: crypto preparation failed; reboot recovery before retrying.\\n");
        return -1;
    }
''')
replace('twrp.cpp', '\tif (!startup.Get_Fastboot_Mode()) PartitionManager.Setup_Fstab_Partitions(true);\n\n\t// Load up all the resources', '\tif (!startup.Get_Fastboot_Mode()) PartitionManager.Setup_Fstab_Partitions(true);\n    if (TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1") {\n        property_set("crypto.ready", "0");\n        TWPartition* data = PartitionManager.Find_Partition_By_Path("/data");\n        // Failed unmount is a different, genuine storage safety problem.\n        if (!data || !data->UnMount(false) || data->Is_Mounted()) {\n            property_set("orangefox.op6xt.limited", "1");\n            LOGERR("OP6xT: cannot isolate locked userdata; diagnostic mode.\\n");\n            if (gui_loadResources() == 0) gui_startPage("op6xt_limited", 0, 0);\n        } else {\n            LOGERR("OP6xT: unable to decrypt userdata; internal storage unavailable.\\n");\n            DataManager::SetValue(TW_IS_ENCRYPTED, 1);\n            DataManager::SetValue(TW_IS_DECRYPTED, 0);\n            DataManager::SetValue(TW_CRYPTO_PWTYPE, 0);\n            // Do not execute pending ORS, load user settings or access encrypted media.\n            // The normal GUI still permits explicit sideload/install and Format Data.\n            if (gui_loadResources() == 0) {\n                TWFunc::check_selinux_support();\n                gui_start();\n            }\n        }\n        reboot();\n        return 0;\n    }\n\n\t// Load up all the resources')

# V96: locked userdata is not a partition metadata failure.
replace('partition.cpp', 'bool TWPartition::Mount(bool Display_Error) {\n\tint exfat_mounted = 0;', 'bool TWPartition::Mount(bool Display_Error) {\n    if (Mount_Point == "/data" &&\n        TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1") {\n        if (Display_Error) LOGERR("OP6xT: userdata is locked.\\n");\n        return false;\n    }\n\tint exfat_mounted = 0;')
replace('partition.cpp', 'bool TWPartition::Wipe(string New_File_System) {\n\tbool wiped = false', 'bool TWPartition::Wipe(string New_File_System) {\n    if (Mount_Point == "/data" &&\n        TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1") {\n        LOGERR("OP6xT: locked userdata requires explicit Format Data.\\n");\n        return false;\n    }\n\tbool wiped = false')
replace("partition.cpp", '\tBasePartition* base_partition = make_partition();\n\n\tif (!base_partition->PreWipeEncryption())', '    const bool op6xt_locked_format = Mount_Point == "/data" &&\n        TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1";\n    if (op6xt_locked_format) {\n        // Explicit Format Data is a filesystem format, not a file deletion.\n        // On this path the physical device will be checked again before mkfs.\n        Find_Actual_Block_Device();\n        Check_FS_Type();\n        if (Fstab_File_System != "ext4" && Current_File_System != "ext4") {\n            LOGERR("OP6xT: locked userdata is not a supported EXT4 format target.\\n");\n            return false;\n        }\n        LOGINFO("OP6xT: locked Format Data uses EXT4 (fstab=%s current=%s default=%s rmrf=%d).\\n",\n            Fstab_File_System.c_str(), Current_File_System.c_str(), the_wipe_fs.c_str(),\n            DataManager::GetIntValue(TW_RM_RF_VAR) || Use_Rm_Rf);\n        the_wipe_fs = "ext4";\n    }\n\tBasePartition* base_partition = make_partition();\n\n\tif (!base_partition->PreWipeEncryption())')
replace('partition.cpp', '\tif (Wipe(the_wipe_fs)) {\n\t\tHas_Data_Media = Save_Data_Media;', '    if (op6xt_locked_format) {\n        struct stat expected{}, actual{};\n        if (stat("/dev/block/by-name/userdata", &expected) ||\n            stat(Actual_Block_Device.c_str(), &actual) ||\n            !S_ISBLK(expected.st_mode) || !S_ISBLK(actual.st_mode) ||\n            expected.st_rdev != actual.st_rdev) {\n            LOGERR("OP6xT: invalid physical userdata format target.\\n");\n            Has_Data_Media = Save_Data_Media;\n            Is_Encrypted = true;\n            delete base_partition;\n            return false;\n        }\n    }\n\tif (op6xt_locked_format ? Wipe_EXT4() : Wipe(the_wipe_fs)) {\n\t\tHas_Data_Media = Save_Data_Media;')
replace('partition.cpp', 'exit:\n\tdelete base_partition;\n\treturn ret;\n}\n\nvoid TWPartition::Check_FS_Type()', 'exit:\n    if (op6xt_locked_format) {\n        Is_Encrypted = true;\n        Is_Decrypted = false;\n        DataManager::SetValue(TW_IS_ENCRYPTED, 1);\n        DataManager::SetValue(TW_IS_DECRYPTED, 0);\n        if (ret) LOGINFO("OP6xT: Format Data completed; reboot required.\\n");\n    }\n\tdelete base_partition;\n\treturn ret;\n}\n\nvoid TWPartition::Check_FS_Type()')
replace('partitionmanager.cpp', '\t\tDataManager::SetValue(TW_IS_ENCRYPTED, 1);\n\t\tDecrypt_Data();', '\t\tDataManager::SetValue(TW_IS_ENCRYPTED, 1);\n        if (TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1") {\n            if (!Write_Fstab()) LOGERR("OP6xT: error creating fstab\\n");\n            Setup_Super_Partition();\n#ifdef AB_OTA_UPDATER\n            DataManager::SetValue("tw_active_slot", Get_Active_Slot_Display());\n#endif\n            setup_uevent();\n            return;\n        }\n\t\tDecrypt_Data();')
replace("partition.cpp", '\t\treturn Wipe_RMRF();\n\n\tint ret;\n\tbool NeedPreserveFooter = true;', '        return TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1" &&\n            Mount_Point == "/data" ? false : Wipe_RMRF();\n\n\tint ret;\n\tbool NeedPreserveFooter = true;')
replace('partitionmanager.cpp', '\tbool parse_userdata = false;\n\tstd::map<string, Flags_Map> twrp_flags;', '\tbool parse_userdata = false;\n    const bool op6xt_selected_fstab = Fstab_Filename == "/tmp/op6xt-recovery.fstab";\n\tstd::map<string, Flags_Map> twrp_flags;')
replace('partitionmanager.cpp', '\t\t\t} else if (TWFunc::HasDelimitedWord(fstab_line, "/data")) {\n\t\t\t\tif (data) {', '\t\t\t} else if (TWFunc::HasDelimitedWord(fstab_line, "/data")) {\n                // Keep the filesystem selected by the read-only userdata probe.\n                // Import vendor options only from the corresponding filesystem.\n                if (op6xt_selected_fstab && data) {\n                    char block[256], path[128], fs[32];\n                    if (sscanf(fstab_line, "%255s %127s %31s", block, path, fs) != 3 ||\n                        strcmp(path, "/data") != 0 || data->Fstab_File_System != fs)\n                        continue;\n                }\n\t\t\t\tif (data) {')
replace('partitionmanager.cpp', '\t\t// Attempt to mount storage\n\t\tif (!FreeStorage->Mount(false)) {\n\t\t\tif (current_storage_path == "/usb_otg")\n\t\t\t\tLOGINFO("Unable to mount storage (\'%s\')\\n", current_storage_path.c_str());\n\t\t\telse\n\t\t\t\tgui_msg(Msg(msg::kWarning, "unable_to_mount_storage=Unable to mount storage"));', '\t\t// Missing removable media is not an error, nor is intentionally locked userdata.\n        if ((FreeStorage->Removable && !FreeStorage->Is_Present) ||\n            (FreeStorage->Mount_Point == "/data" &&\n             TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1")) {\n            DataManager::SetValue(TW_STORAGE_FREE_SIZE, 0);\n        } else if (!FreeStorage->Mount(false)) {\n            if (FreeStorage->Removable)\n                LOGINFO("Removable storage unavailable (\'%s\')\\n", current_storage_path.c_str());\n            else\n                gui_msg(Msg(msg::kWarning, "unable_to_mount_storage=Unable to mount storage"));')
replace('partitionmanager.cpp', '      // Attempt to mount storage\n      if (!FreeStorage->Mount(false))\n\t{\n\t  gui_msg(Msg\n\t\t  (msg::kError,\n\t\t   "unable_to_mount_storage=Unable to mount storage"));', '      // Do not report absent USB media or locked userdata as a mount error.\n      if ((FreeStorage->Removable && !FreeStorage->Is_Present) ||\n          (FreeStorage->Mount_Point == "/data" &&\n           TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1")) {\n          DataManager::SetValue(TW_STORAGE_FREE_SIZE, 0);\n      } else if (!FreeStorage->Mount(false))\n\t{\n          if (FreeStorage->Removable)\n              LOGINFO("Removable storage unavailable (\'%s\')\\n", current_storage_path.c_str());\n          else\n\t  gui_msg(Msg\n\t\t  (msg::kError,\n\t\t   "unable_to_mount_storage=Unable to mount storage"));')
replace('twrp-functions.cpp', '\telse\n\t\tprintf("SELinux contexts loaded from /file_contexts\\n");\n\t{ // Check to ensure SELinux can be supported by the kernel', '\telse\n\t\tprintf("SELinux contexts loaded from /file_contexts\\n");\n    // Loading the ramdisk label database is safe with locked userdata.\n    // Avoid the later cache/log probing until userdata is available.\n    if (Fox_Property_Get("orangefox.op6xt.crypto_blocked") == "1")\n        return;\n\t{ // Check to ensure SELinux can be supported by the kernel')
replace('partition.cpp', '\tCommand = "mke2fs -t " + File_System + " -b 4096 -I 512";', '\tCommand = "mke2fs -q -t " + File_System + " -b 4096 -I 512";')
replace('partition.cpp', '\t\t\t// Execute e2fsdroid to initialize selinux context\n\t\t\tif (Mount_Point == "/persist") {', '            freecon(secontext);\n\t\t\t// Execute e2fsdroid to initialize selinux context\n\t\t\tif (Mount_Point == "/persist") {')
# V106: startup RO probe already proved that userdata cannot be mounted.
replace('partition.cpp', '''void TWPartition::Setup_Data_Partition(bool Display_Error) {
\tif (Mount_Point != "/data")
\t\treturn;''', '''void TWPartition::Setup_Data_Partition(bool Display_Error) {
\tif (Mount_Point != "/data")
\t\treturn;
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.fs_blocked") == "1") {
        Can_Be_Encrypted = true;
        Is_Encrypted = true;
        Is_Decrypted = false;
        Is_FBE = true;
        DataManager::SetValue(TW_IS_ENCRYPTED, 1);
        DataManager::SetValue(TW_IS_DECRYPTED, 0);
        DataManager::SetValue(TW_IS_FBE, 1);
        DataManager::SetValue(FOX_ENCRYPTED_DEVICE, "1");
        property_set("orangefox.op6xt.crypto_blocked", "1");
        LOGERR("OP6xT: incompatible userdata filesystem; use a compatible kernel or explicitly Format Data.\\n");
        return;
    }''')
for rel,s in updates.items():
    (root/rel).write_text(s,encoding='utf-8',newline='\n')
    if rel in state:state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('FBE startup guard staged',*updates,sep='\n')
