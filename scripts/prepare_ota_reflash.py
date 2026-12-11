from pathlib import Path
import sys
root=Path(sys.argv[1])/'bootable/recovery'
def patch(rel, old, new):
 p=root/rel;s=p.read_text()
 if new in s:return
 if s.count(old)!=1:raise SystemExit(f'Unexpected OTA source: {rel}: {old[:90]}')
 p.write_text(s.replace(old,new,1),newline='\n')
patch('twrp-functions.hpp','static bool IsRecoveryOverwritten(bool only_update = false);','static bool IsRecoveryOverwritten(bool only_update = false, std::string* changed_slots = nullptr);')
patch('twrp-functions.cpp','bool TWFunc::IsRecoveryOverwritten(bool only_update) {','bool TWFunc::IsRecoveryOverwritten(bool only_update, std::string* changed_slots) {\n\tif (changed_slots) changed_slots->clear();')
patch('twrp-functions.cpp','''\tLOGINFO("%s: The checksums do not match for %s\\n", __func__, target_partition->Get_Mount_Point().c_str());''','''\tif (changed_slots && target_partition->Is_SlotSelect() && target_partition->Get_Mount_Point() == "/boot" &&
\t    !previous_checksums.second.empty() && !current_checksums.second.empty()) {
\t\tif (previous_checksums.first != current_checksums.first) *changed_slots = "_a";
\t\tif (previous_checksums.second != current_checksums.second) {
\t\t\tif (!changed_slots->empty()) *changed_slots += " ";
\t\t\t*changed_slots += "_b";
\t\t}
\t}
\tLOGINFO("%s: The checksums do not match for %s\\n", __func__, target_partition->Get_Mount_Point().c_str());''')
patch('twrpRepacker.cpp','const std::string& source, bool backup_first) {','const std::string& source, bool backup_first, const std::string& selected = "") {')
patch('twrpRepacker.cpp','''    command += " " + Op6xtShellQuote(backup);
    DataManager::SetProgress(0);
    gui_print("Preparing both boot slots with their original first-stage files...\\n");''','''    command += " " + Op6xtShellQuote(backup);
    if (!selected.empty()) command += " " + Op6xtShellQuote(selected);
    DataManager::SetProgress(0);
    gui_print("Preparing selected boot slots with their original first-stage files...\\n");''')
patch('twrpRepacker.hpp','bool Flash_Current_Twrp();','bool Flash_Current_Twrp();\n        bool Flash_Current_Twrp_For_Slots(const std::string& selected);')
# Insert on an unpatched tree; already-staged trees retain the method.
if 'bool twrpRepacker::Flash_Current_Twrp_For_Slots(' not in (root/'twrpRepacker.cpp').read_text():
 patch('twrpRepacker.cpp','bool twrpRepacker::Flash_Current_Twrp() {','''bool twrpRepacker::Flash_Current_Twrp_For_Slots(const std::string& selected) {
    if (selected != "_a" && selected != "_b" && selected != "_a _b" && selected != "_b _a") {
        LOGERR("OP6xT: cannot identify changed boot slots; recovery not reinstalled\\n");
        return false;
    }
    return Op6xtRepackRecovery("current", "", DataManager::GetIntValue("tw_repack_backup_first") != 0, selected);
}

bool twrpRepacker::Flash_Current_Twrp() {''')
patch('orangefox.cpp','''\tif (DataManager::GetIntValue(TW_AUTO_REFLASHTWRP_VAR) && TWFunc::IsRecoveryOverwritten()) {
\t\ttwrpRepacker repacker;
\t\trepacker.Flash_Current_Twrp();
\t\tTWFunc::IsRecoveryOverwritten(true);
\t}''','''\tstd::string op6xt_changed_slots;
\tif (DataManager::GetIntValue(TW_AUTO_REFLASHTWRP_VAR) && TWFunc::IsRecoveryOverwritten(false, &op6xt_changed_slots)) {
\t\ttwrpRepacker repacker;
\t\tconst bool ok = TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty()
\t\t\t? repacker.Flash_Current_Twrp()
\t\t\t: repacker.Flash_Current_Twrp_For_Slots(op6xt_changed_slots);
\t\tif (ok) TWFunc::IsRecoveryOverwritten(true);
\t\telse gui_print_color("error", "Automatic recovery reinstall failed. ROM installation has completed; reinstall recovery before rebooting if required.\\n");
\t}''')
# Auto reflash only the inactive slot, even if an updater touched both.
# Retain the previous checksum gate so a legacy ROM that only modified the
# booted slot cannot cause us to repack an unrelated inactive ROM.
old_method = r"""bool twrpRepacker::Flash_Current_Twrp_For_Slots(const std::string& selected) {
    if (selected != "_a" && selected != "_b" && selected != "_a _b" && selected != "_b _a") {
        LOGERR("OP6xT: cannot identify changed boot slots; recovery not reinstalled\n");
        return false;
    }
    return Op6xtRepackRecovery("current", "", DataManager::GetIntValue("tw_repack_backup_first") != 0, selected);
}"""
new_method = r"""bool twrpRepacker::Flash_Current_Twrp_For_Slots(const std::string& selected) {
    const auto running = android::base::GetProperty("ro.boot.slot_suffix", "");
    if (running != "_a" && running != "_b") {
        LOGERR("OP6xT: cannot identify booted slot for OTA reflash\n");
        return false;
    }
    const std::string target = running == "_a" ? "_b" : "_a";
    if (selected != target && selected != "_a _b" && selected != "_b _a") {
        LOGERR("OP6xT: inactive boot was not verified as changed; recovery not reinstalled\n");
        return false;
    }
    return Op6xtRepackRecovery("current", "", DataManager::GetIntValue("tw_repack_backup_first") != 0, target);
}"""
patch('twrpRepacker.cpp', old_method, new_method)
print('OTA inactive-slot-only source stage OK')
