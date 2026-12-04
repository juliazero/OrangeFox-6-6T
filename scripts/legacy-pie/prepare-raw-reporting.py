from pathlib import Path
import hashlib,json,sys
root=Path(sys.argv[1])
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
for rel,d in state.items():
    assert sha((root/rel).read_text())==d,rel
updates={}
def replace(rel,old,new,count=1):
    s=updates.get(rel,(root/rel).read_text())
    assert s.count(old)==count,(rel,old,s.count(old))
    updates[rel]=s.replace(old,new)
r='bootable/recovery/'
pm=r+'partitionmanager.cpp'
replace(pm,'int img_bps = (int)part_settings.img_bytes / (int)part_settings.img_time;','unsigned long long img_bps = part_settings.img_bytes / part_settings.img_time;')
replace(pm,'int img_bps = (int) part_settings.img_bytes / (int) part_settings.img_time;','unsigned long long img_bps = part_settings.img_bytes / part_settings.img_time;')
replace(pm,'int prev_img_bps = 0, use_compression = 0;','int use_compression = 0;\n    unsigned long long prev_img_bps = 0;',2)
replace(pm,'bool TWPartitionManager::Restore_Partition(PartitionSettings *part_settings) {\n\ttime_t Start, Stop;','bool TWPartitionManager::Restore_Partition(PartitionSettings *part_settings) {\n\ttime_t Start, Stop;\n    TWPartition* const restore_parent = part_settings->Part;')
replace(pm,'\tgui_msg(Msg("restore_part_done=[{1} done ({2} seconds)]")(part_settings->Part->Backup_Display_Name)((int)difftime(Stop, Start)));','\tpart_settings->Part = restore_parent;\n\tgui_msg(Msg("restore_part_done=[{1} done ({2} seconds)]")(restore_parent->Backup_Display_Name)((int)difftime(Stop, Start)));')
rel=r+'partition.cpp'
replace(rel,'''unsigned long long TWPartition::Get_Restore_Size(PartitionSettings *part_settings) {
	if (!part_settings->adbbackup) {''','''unsigned long long TWPartition::Get_Restore_Size(PartitionSettings *part_settings) {
    // Raw image backups have no .info sidecar; their size is the actual file size.
    string Full_FileName = part_settings->Backup_Folder + "/" + Backup_FileName;
    string Restore_File_System = Get_Restore_File_System(part_settings);
    if (Is_Image(Restore_File_System)) {
        Restore_Size = TWFunc::Get_File_Size(Full_FileName);
        return Restore_Size;
    }
	if (!part_settings->adbbackup) {''')
replace(rel,'''\tstring Full_FileName = part_settings->Backup_Folder + "/" + Backup_FileName;
\tstring Restore_File_System = Get_Restore_File_System(part_settings);

\tif (Is_Image(Restore_File_System)) {
\t\tRestore_Size = TWFunc::Get_File_Size(Full_FileName);
\t\treturn Restore_Size;
\t}

\ttwrpTar tar;''','\ttwrpTar tar;')
for rel,s in updates.items():
    (root/rel).write_text(s)
    state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Raw backup counters, restore labels and image sizing patched')
