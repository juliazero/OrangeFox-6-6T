from pathlib import Path
import hashlib,json,sys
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
r='bootable/recovery/'
# OrangeFox uses this legacy-named variable as ENABLE digest, unlike TWRP.
replace(r+'openrecoveryscript.cpp','gui_parse_text("{@restore}")','gui_parse_text("{@restoring_hdr}")')
replace(r+'openrecoveryscript.cpp','DataManager::SetValue(TW_SKIP_DIGEST_CHECK_VAR, 0);','// OrangeFox: 1 enables digest verification despite the legacy variable name.\n\t\t\t\tDataManager::SetValue(TW_SKIP_DIGEST_CHECK_VAR, 1);')
replace(r+'openrecoveryscript.cpp','DataManager::SetValue(TW_SKIP_DIGEST_CHECK_VAR, 1);\n\t\t\t\t\t\t\tgui_msg("digest_check_skip=Digest check skip is on");','DataManager::SetValue(TW_SKIP_DIGEST_CHECK_VAR, 0);\n\t\t\t\t\t\t\tgui_msg("digest_check_skip=Digest check skip is on");')
replace(r+'data.cpp','mPersist.SetValue(TW_SKIP_DIGEST_CHECK_VAR, "0");','mPersist.SetValue(TW_SKIP_DIGEST_CHECK_VAR, "1");')
# The subpartition must verify its own archive, not the parent archive again.
replace(r+'partitionmanager.cpp','if ((*subpart)->Is_SubPartition && (*subpart)->SubPartition_Of == parentPart->Mount_Point) {\n\t\t\t\t\t\t\tif (check_digest > 0 && !twrpDigestDriver::Check_Digest(Full_Filename))','if ((*subpart)->Is_SubPartition && (*subpart)->SubPartition_Of == parentPart->Mount_Point) {\n\t\t\t\t\t\t\tconst std::string subfile = part_settings.Backup_Folder + "/" + (*subpart)->Backup_FileName;\n\t\t\t\t\t\t\tif (check_digest > 0 && !twrpDigestDriver::Check_Digest(subfile))')
for rel,s in updates.items():
    (root/rel).write_text(s)
    state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Restore resource and digest semantics patched')
