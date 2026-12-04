from pathlib import Path
import hashlib,json,sys
root=Path(sys.argv[1])
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
for rel,d in state.items():
    assert sha((root/rel).read_text())==d,rel
rel='bootable/recovery/partition.cpp'
p=root/rel
s=p.read_text()
def replace(old,new):
    global s
    assert s.count(old)==1,old
    s=s.replace(old,new,1)
replace('bool TWPartition::Mount(bool Display_Error) {', '''// Read the actual mounted filesystem without unmounting or changing userdata.
static bool OP6xT_Mounted_Data_FS(const std::string& path, const std::string& block,
                                 std::string& result) {
    struct stat target{}, device{};
    struct statfs fs{};
    if (path != "/data" || block.empty() ||
        stat(path.c_str(), &target) != 0 ||
        stat(block.c_str(), &device) != 0 || !S_ISBLK(device.st_mode) ||
        target.st_dev != device.st_rdev || statfs(path.c_str(), &fs) != 0)
        return false;
    switch (static_cast<unsigned long>(fs.f_type)) {
        case 0xef53: result = "ext4"; return true;
        case 0xf2f52010: result = "f2fs"; return true;
        default: return false;
    }
}

bool TWPartition::Mount(bool Display_Error) {''')
replace('\tif (Is_Mounted()) {\n\t\treturn true;\n\t} else if (!Can_Be_Mounted) {', '''\tif (Is_Mounted()) {
        if (Mount_Point == "/data") Check_FS_Type();
\t\treturn true;
\t} else if (!Can_Be_Mounted) {''')
replace('''\tif (Fstab_File_System == "yaffs2" || Fstab_File_System == "mtd" || Fstab_File_System == "bml" || Ignore_Blkid)
\t\treturn; // Running blkid on some mtd devices causes a massive crash or needs to be skipped

\tFind_Actual_Block_Device();''','''    // FBE can mount userdata before the partition manager reaches Mount().
    // Trust a verified live mount rather than the static fstab default.
    std::string mounted_fs;
    if (Mount_Point == "/data" && Is_Mounted()) {
        Find_Actual_Block_Device();
        if (OP6xT_Mounted_Data_FS(Mount_Point, Actual_Block_Device, mounted_fs)) {
            if (Current_File_System != mounted_fs)
                LOGINFO("OP6xT: mounted userdata filesystem corrected: %s -> %s\\n",
                        Current_File_System.c_str(), mounted_fs.c_str());
            Current_File_System = mounted_fs;
        }
    }

    if (mounted_fs.empty()) {
\tif (Fstab_File_System == "yaffs2" || Fstab_File_System == "mtd" || Fstab_File_System == "bml" || Ignore_Blkid)
\t\treturn; // Running blkid on some mtd devices causes a massive crash or needs to be skipped

\tFind_Actual_Block_Device();''')
replace('\tCurrent_File_System = type;\n\tblkid_free_probe(pr);\n\tif (fs_flags.size() > 1) {','\tCurrent_File_System = type;\n\tblkid_free_probe(pr);\n    }\n\tif (fs_flags.size() > 1) {')
replace('''bool TWPartition::Backup_Tar(PartitionSettings *part_settings, pid_t *tar_fork_pid) {
\tstring Full_FileName;
\ttwrpTar tar;

\tif (!Mount(true))
\t\treturn false;''','''bool TWPartition::Backup_Tar(PartitionSettings *part_settings, pid_t *tar_fork_pid) {
\tstring Full_FileName;
\ttwrpTar tar;

\tif (!Mount(true))
\t\treturn false;
    if (Mount_Point == "/data") {
        std::string fs;
        if (!OP6xT_Mounted_Data_FS(Mount_Point, Actual_Block_Device, fs) ||
            fs != Current_File_System) {
            LOGERR("OP6xT: cannot verify mounted userdata filesystem before backup\\n");
            return false;
        }
    }''')
replace('''\tstring Restore_File_System = Get_Restore_File_System(part_settings);
\tbool keep_internal_storage_data =''','''\tstring Restore_File_System = Get_Restore_File_System(part_settings);
    if (Mount_Point == "/data") {
        std::string fs;
        if (!Mount(true) ||
            !OP6xT_Mounted_Data_FS(Mount_Point, Actual_Block_Device, fs) ||
            fs != Current_File_System) {
            LOGERR("OP6xT: cannot verify mounted userdata filesystem before restore\\n");
            return false;
        }
        // Never start a legacy Pie restore with a mislabeled or mismatched archive.
        if (TWFunc::Fox_Property_Get("orangefox.op6xt.crypto_profile") == "pie" &&
            Restore_File_System != fs) {
            LOGERR("OP6xT: refusing Pie restore with mismatched userdata filesystem\\n");
            return false;
        }
    }
\tbool keep_internal_storage_data =''')
p.write_text(s)
state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Mounted userdata filesystem and backup/restore preflight patched')
