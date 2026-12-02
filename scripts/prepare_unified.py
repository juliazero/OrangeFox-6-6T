"""Patch the synced OrangeFox recovery, not Android ROM/framework code."""
from pathlib import Path
import sys
root = Path(sys.argv[1]) / "bootable/recovery"

def replace(file, old, new):
    p = root / file
    s = p.read_text()
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"Upstream changed: {file}: {old[:80]}")
    p.write_text(s.replace(old, new, 1), newline="\n")

replace("Android.mk", "ifeq ($(PRODUCT_USE_DYNAMIC_PARTITIONS),true)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1",
        "ifeq ($(ORANGEFOX_UNIFIED),1)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1\nendif\nifeq ($(PRODUCT_USE_DYNAMIC_PARTITIONS),true)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1")
replace("twrp.cpp", "TWFunc::Set_Sbin_Dir_Executable_Flags();", """TWFunc::Set_Sbin_Dir_Executable_Flags();
    TWFunc::RunFoxScript("/system/bin/runatboot.sh", "");
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty()) {
        LOGERR("OP6xT: cannot identify device\\n");
        return -1;
    }
    bool op6xt_dynamic = PartitionManager.Get_Super_Status();
    if (TWFunc::Fox_Property_Get("orangefox.op6xt.metadata_error") == "1" ||
        (!op6xt_dynamic && (TWFunc::Fox_Property_Get("ro.boot.dynamic_partitions") == "true" ||
        !TWFunc::Fox_Property_Get("ro.boot.super_partition").empty()))) {
        LOGERR("OP6xT: invalid or ambiguous dynamic partition metadata\\n");
        return -1;
    }
    property_set("fox_dynamic_device", op6xt_dynamic ? "1" : "0");""")
replace("twrp.cpp", "// Load default values to set DataManager constants and handle ifdefs",
        """// Reapply hardware identity after upstream unified codename selection.
    TWFunc::RunFoxScript("/system/bin/runatboot.sh", "");
    // Load default values to set DataManager constants and handle ifdefs""")
replace("twrp.cpp", 'printf("=> Processing %s\\n", fstab_filename.c_str());',
        """if (op6xt_dynamic) PartitionManager.Setup_Super_Devices();
    unlink("/tmp/op6xt-recovery.fstab");
    TWFunc::RunFoxScript("/system/bin/op6xt-fstab.sh", op6xt_dynamic ? "1" : "0");
    if (!TWFunc::Path_Exists("/tmp/op6xt-recovery.fstab")) {
        LOGERR("OP6xT: cannot prepare recovery fstab\\n");
        return -1;
    }
    fstab_filename = "/tmp/op6xt-recovery.fstab";
    printf("=> Processing %s\\n", fstab_filename.c_str());""")
replace("partitionmanager.cpp", """std::string TWPartitionManager::Get_Super_Partition() {
\tint slot_number = Get_Active_Slot_Display() == "A" ? 0 : 1;
\tstd::string super_device = fs_mgr_get_super_partition_name(slot_number);
\treturn "/dev/block/by-name/" + super_device;
}""", """std::string TWPartitionManager::Get_Super_Partition() {
    // Retrofit dynamic partitions may store liblp metadata in a physical
    // system, vendor, or odm partition. Validate metadata, never infer from
    // the mere existence of a physical partition.
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    if (slot != "_a" && slot != "_b") return "";
    const int slot_number = slot == "_a" ? 0 : 1;
    const std::string prefix = "/dev/block/by-name/";
    const std::string configured = prefix + fs_mgr_get_super_partition_name(slot_number);
    // LP geometry is stored in two 4096-byte copies after the reserved
    // 4096-byte prefix. Reject ordinary filesystem partitions cheaply.
    // On read failure, defer to liblp; never bypass its full validation.
    const auto has_geometry = [](const std::string& path) {
        const int fd = open(path.c_str(), O_RDONLY | O_CLOEXEC);
        if (fd < 0) return true;
        unsigned char magic[4] = {};
        bool read_error = false;
        bool found = false;
        for (const off_t offset : {4096, 8192}) {
            if (pread(fd, magic, sizeof(magic), offset) != static_cast<ssize_t>(sizeof(magic))) {
                read_error = true;
                continue;
            }
            if (magic[0] == 0x67 && magic[1] == 0x44 &&
                magic[2] == 0x6c && magic[3] == 0x61) {
                found = true;
                break;
            }
        }
        close(fd);
        return found || read_error;
    };
    if (access(configured.c_str(), F_OK) == 0 && has_geometry(configured) &&
        android::fs_mgr::ReadMetadata(configured, slot_number)) return configured;
    std::string result;
    for (const std::string name : {"system", "vendor", "odm", "super"}) {
        const std::string path = prefix + name + slot;
        if (path == configured || access(path.c_str(), F_OK) != 0) continue;
        if (!has_geometry(path) || !android::fs_mgr::ReadMetadata(path, slot_number)) continue;
        if (!result.empty()) {
            LOGERR("OP6xT: ambiguous retrofit metadata\\n");
            property_set("orangefox.op6xt.metadata_error", "1");
            return "";
        }
        result = path;
    }
    return result;
}""")
replace("partitionmanager.cpp", """return access(Get_Super_Partition().c_str(), F_OK) == 0;""",
        """return !Get_Super_Partition().empty();""")
replace("partitionmanager.cpp", """if (Get_Super_Status()) {
\t\tSetup_Super_Devices();
\t}""", """// OP6xT mapped validated logical partitions before selecting fstab.""")
replace("partitionmanager.cpp", """if (Get_Super_Status())
\t\t\tSetup_Super_Partition();""", """// Do not offer raw super backup/flash on multi-block retrofit layouts.
        if (Get_Super_Partition() == "/dev/block/by-name/super")
            Setup_Super_Partition();""")
replace("partitionmanager.cpp", """while (access(fstabEntry.blk_device.c_str(), F_OK) != 0) {
\t\tusleep(100);
\t}""", """for (int attempt = 0; access(fstabEntry.blk_device.c_str(), F_OK) != 0; ++attempt) {
        if (attempt >= 100) return false;
        usleep(100000);
    }""")
replace("gui/pages.cpp", """tw_y_offset = TW_Y_OFFSET;
\t\ttw_w_offset = TW_W_OFFSET;
\t\ttw_h_offset = TW_H_OFFSET;""", """tw_y_offset = 0;
        tw_w_offset = TW_W_OFFSET;
        tw_h_offset = 0;""")
replace("data.cpp", """int of_status_placement = (atoi(OF_STATUS_H) / 2) - 28;
  int of_center_y = atoi(OF_SCREEN_H) / 2;""", """const bool op6 = TWFunc::Fox_Property_Get("orangefox.op6xt.device") == "enchilada";
  const char* op6xt_screen = op6 ? "2280" : "2340";
  const char* op6xt_status = op6 ? "172" : "152";
  int of_status_placement = op6 ? 108 : 88;
  int of_center_y = atoi(op6xt_screen) / 2;""")
replace("data.cpp", """mConst.SetValue(OF_SCREEN_H_S, OF_SCREEN_H);""", """mConst.SetValue(OF_SCREEN_H_S, op6xt_screen);""")
replace("data.cpp", """mData.SetValue(OF_SCREEN_NAV_H_S, OF_SCREEN_H);""", """mData.SetValue(OF_SCREEN_NAV_H_S, op6xt_screen);""")
replace("data.cpp", """mConst.SetValue(OF_STATUS_H_S, OF_STATUS_H);""", """mConst.SetValue(OF_STATUS_H_S, op6xt_status);""")
# Replace Qualcomm's prepdecrypt only for this unified target. Upstream
# deliberately skips real ROM patch levels during fastboot boot.
qcom_common = Path(sys.argv[1]) / "device/qcom"
candidates = [p for p in qcom_common.rglob("prepdecrypt.sh")
              if "check_fastboot_boot()" in p.read_text()
              or "OP6xT: bind decryption" in p.read_text()]
if len(candidates) != 1:
    raise SystemExit(f"Unexpected Qualcomm prepdecrypt source: {candidates}")
candidates[0].write_text(Path(__file__).with_name("unified-prepdecrypt.sh").read_text(),
                         newline="\n")
# Preserve the existing action vibration default. The GUI displays these
# raw values with a percent sign (although the backend uses duration).
replace("data.cpp", 'mPersist.SetValue("tw_button_vibrate", vibra_defaults.at(0));',
        'mPersist.SetValue("tw_button_vibrate", "5");')
replace("data.cpp", 'mPersist.SetValue("tw_keyboard_vibrate", vibra_defaults.at(1));',
        'mPersist.SetValue("tw_keyboard_vibrate", "10");')
# Keep the already-mounted fscrypt superblock during data/media discovery.
# Do not change general unmount/wipe semantics.
replace("partition.cpp", 'void TWPartition::Setup_Data_Media() {',
        'void TWPartition::Setup_Data_Media() {\n    const bool op6xt_data_was_mounted = Is_Mounted();')
replace("partition.cpp", 'DataManager::SetValue(TW_INTERNAL_PATH, Mount_Point + "/media/0");\n\t\t\tUnMount(true);',
        'DataManager::SetValue(TW_INTERNAL_PATH, Mount_Point + "/media/0");\n'
        '            if (!Is_FBE || !op6xt_data_was_mounted) {\n'
        '                UnMount(true);\n'
        '            } else {\n'
        '                // Refresh the storage alias without dropping the fscrypt superblock.\n'
        '                if (umount2(Symlink_Mount_Point.c_str(), 0) != 0 && errno != EINVAL && errno != ENOENT)\n'
        '                    LOGERR("OP6xT: cannot unmount old storage alias: %s\\n", strerror(errno));\n'
        '                else if (!Bind_Mount(false))\n'
        '                    LOGERR("OP6xT: cannot bind internal storage\\n");\n'
        '            }')
# Use the shipped Dark style as the initial theme, not a forced user setting.
theme = root / "gui/theme/portrait_hdpi"
style = theme / "themes/style.xml"
dark = theme / "themes/styles/Dark.xml"
style.write_bytes(dark.read_bytes())
# Place the entire status row below the physical cutout (100/80 px).
# Keep zero global offsets so the console gesture starts at the top edge.
# Old center-clock preferences migrate to the normal left-clock default.
data = root / "data.cpp"
text = data.read_text()
old = "  mPersist.LoadValues();\n"
new = old + '  if (mPersist.GetIntValue("center_clock") == 1)\n    mPersist.SetValue("center_clock", "2");\n'
if text.count(new) == 2:
    pass
elif text.count(old) == 2 and new not in text:
    data.write_text(text.replace(old, new), newline="\n")
else:
    raise SystemExit("Unexpected settings load sites")

status = theme / "pages/templates/statusbar.xml"
xml = status.read_text()
# Drop the center-clock text and its three battery styles, not the
# independent simulation warning.
import re
pattern = r'(?ms)^\t\t\t<(text|battery)(?: [^>]+)?>\n.*?^\t\t\t</\1>\n'
def remove_center(match):
    return "" if '<condition var1="center_clock" var2="1"/>' in match.group() else match.group()
center_count = xml.count('<condition var1="center_clock" var2="1"/>')
if center_count == 4:
    xml = re.sub(pattern, remove_center, xml)
    assert '<condition var1="center_clock" var2="1"/>' not in xml
    xml = xml.replace("\t\t\t<!-- Center clock battery styles -->\n", "")
    status.write_text(xml, newline="\n")
elif center_count != 0:
    raise SystemExit("Unexpected center clock objects")
# Make left and right available on both centered-notch devices and shrink
# the list and subsequent groups by one row.
custom = theme / "pages/customization.xml"
xml = custom.read_text()
start = xml.index('<page name="ext_custom_status">')
end = xml.index('</page>', start)
page = xml[start:end]
center = '\t\t\t\t<listitem name="{@status_clock_center}">1<condition var1="cutout_clock" var2="0"/></listitem>\n'
if center in page:
    page = page.replace(center, '')
    page = page.replace('<listitem name="{@status_clock_right}">0<condition var1="cutout_clock" op="&lt;=" var2="1"/></listitem>',
                        '<listitem name="{@status_clock_right}">0</listitem>')
    page = page.replace('h="%lb_group_l3%"/>\n\t\t\t\t<data name="center_clock"/>',
                        'h="%lb_group_l2%"/>\n\t\t\t\t<data name="center_clock"/>')
    for var in ("row3_2a_y", "row3_3a_y", "row6_1a_y", "row6_2a_y"):
        page = page.replace('y="%' + var + '%"', 'y="%' + var + '%-90"')
    custom.write_text(xml[:start] + page + xml[end:], newline="\n")
elif "status_clock_center" in page:
    raise SystemExit("Unexpected clock position list")
# The top-edge hit region includes the notch shoulders AND the status
# row. Shorten the downward travel threshold for this gesture only.
replace("gui/theme/portrait_hdpi/pages/templates/navbar.xml",
        """<placement x="0" y="0" w="%screen_w%" h="%status_h%"/>
\t\t\t\t<fill color="#00000000"/>
\t\t\t\t<settings side="3" sense="300" />
\t\t\t\t<action function="overlay">console</action>""",
        """<placement x="0" y="0" w="%screen_w%" h="%status_h%"/>
\t\t\t\t<fill color="#00000000"/>
\t\t\t\t<settings side="3" sense="120" />
\t\t\t\t<action function="overlay">console</action>""")
# Pie is the default battery style; persisted user choices remain intact.
replace("gui/theme/portrait_hdpi/resources/vars.xml",
        '<variable name="style_battery" value="2" persist="1"/>',
        '<variable name="style_battery" value="0" persist="1"/>')
# Retain upstream input scheduling after the 60 Hz experiment regressed
# rendering performance. Keep only the independent initialization fix.
replace("gui/gui.cpp", "input_event ev;\n\tint ret = ev_get(&ev, timeout_ms);",
        "input_event ev{};\n\tint ret = ev_get(&ev, timeout_ms);")
# Console auto-follow must not mark the view dirty every frame. Only
# follow new lines or explicitly opening the console. Render once via
# PageManager, which draws the page and its overlays in the correct order.
replace("gui/console.cpp",
        """AddLines(&gConsole, &gConsoleColor, &mLastCount, &rConsole, &rConsoleColor);
\tpthread_mutex_unlock(&console_lock);
\tGUIScrollList::Render();""",
        """const bool addedNewText = AddLines(&gConsole, &gConsoleColor, &mLastCount, &rConsole, &rConsoleColor);
\tpthread_mutex_unlock(&console_lock);
\tif (addedNewText && scrollToEnd && !rConsole.empty())
\t\tSetVisibleListLocation(rConsole.size() - 1);
\tGUIScrollList::Render();""")
replace("gui/console.cpp",
        """// Any time we activate the console, we reset the position
\t\tSetVisibleListLocation(rConsole.size() - 1);""",
        """// Any time we activate the console, we reset the position
\t\tif (!rConsole.empty())
\t\t\tSetVisibleListLocation(rConsole.size() - 1);""")
replace("gui/console.cpp",
        """if (scrollToEnd) {
\t\t// keep the last line in view
\t\tSetVisibleListLocation(rConsole.size() - 1);
\t}""",
        """if (addedNewText && scrollToEnd && !rConsole.empty()) {
\t\t// Follow new output, not every idle frame.
\t\tSetVisibleListLocation(rConsole.size() - 1);
\t}""")
replace("gui/console.cpp",
        """if (mUpdate) {
\t\tmUpdate = 0;
\t\tif (Render() == 0)
\t\t\treturn 2;
\t}""",
        """if (mUpdate) {
\t\tmUpdate = 0;
\t\t// The main GUI loop renders the entire page on return value 2.
\t\treturn 2;
\t}""")
# A hidden console must not parse, wrap, or invalidate the page.
replace("gui/console.cpp", "int GUIConsole::Update(void)\n{",
        "int GUIConsole::Update(void)\n{\n\tif (!isConditionTrue())\n\t\treturn 0;")
# A full-page redraw is already scheduled by return value 2. Avoid drawing
# scroll lists and progress bars immediately before that redraw.
for file in ("gui/fileselector.cpp", "gui/listbox.cpp"):
    replace(file,
            """if (mUpdate) {
\t\tmUpdate = 0;
\t\tif (Render() == 0)
\t\t\treturn 2;
\t}""",
            """if (mUpdate) {
\t\tmUpdate = 0;
\t\treturn 2;
\t}""")
replace("gui/progressbar.cpp",
        """if (RenderInternal() != 0)
\t\treturn -1;
\treturn 2;""",
        "return 2;")
# Track the actual rendered battery state per object, not a shared
# frame counter that forces full-page repaint even with unchanged data.
replace("gui/objects.hpp",
        """bool mStateMode;
\tImageResource* mCharge;""",
        """bool mStateMode;
\tint mLastBatteryPercent = -1;
\tint mLastBatteryCharge = -1;
\tint mLastBatteryIcon = -1;
\tstd::string mLastBatteryText;
\tlong long mNextBatteryPollMs = 0;
\tImageResource* mCharge;""")
replace("gui/battery.cpp",
        """int textW = twrpTruetype::gr_ttf_measureEx(mBatteryPercentStr.c_str(), fontResource);""",
        """mLastBatteryPercent = mBatteryPercent;
\tmLastBatteryCharge = mBatteryCharge;
\tmLastBatteryIcon = mBatteryIcon;
\tmLastBatteryText = mBatteryPercentStr;
\tint textW = twrpTruetype::gr_ttf_measureEx(mBatteryPercentStr.c_str(), fontResource);""")
replace("gui/battery.cpp",
        """const uint_fast8_t threshold = 16;
\tstatic uint_fast8_t updateCounter = threshold;

\t// update the battery info on the status bar
\tif (updateCounter)
\t\tupdateCounter--;
\telse {
\t\tupdateCounter = threshold;
\t\treturn 2;
\t}

\treturn 0;""",
        """struct timespec now{};
\tif (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
\t\treturn 0;
\tconst long long now_ms = static_cast<long long>(now.tv_sec) * 1000 + now.tv_nsec / 1000000;
\tif (now_ms < mNextBatteryPollMs)
\t\treturn 0;
\tmNextBatteryPollMs = now_ms + 500;
\tconst int percent = DataManager::GetIntValue("tw_battery");
\tconst int charge = DataManager::GetIntValue("charging_now");
\tconst int icon = DataManager::GetIntValue("enable_battery");
\tconst std::string text = icon == 0 ? DataManager::GetStrValue("tw_battery_charge") :
\t\tDataManager::GetStrValue("tw_battery") + "%";
\treturn (percent != mLastBatteryPercent || charge != mLastBatteryCharge ||
\t\ticon != mLastBatteryIcon || text != mLastBatteryText) ? 2 : 0;""")
# Compare the displayed (possibly truncated) string, rather than comparing
# the untruncated source against the truncated value from Render().
replace("gui/text.cpp",
        """std::string newValue = gui_parse_text(mText);
\tif (mLastValue == newValue)
\t\treturn 0;
\telse
\t\tmLastValue = newValue;
\treturn 2;""",
        """std::string newValue = gui_parse_text(mText);
\tif (mLimit && static_cast<int>(newValue.length()) > mLength)
\t\tnewValue = "..." + newValue.substr(newValue.length() - mLength);
\tif (mLastValue == newValue) {
\t\tmVarChanged = 0;
\t\treturn 0;
\t}
\treturn 2;""")
# EROFS is intrinsically read-only regardless of the current mount toggle.
replace("partition.cpp", 'if (Mount_Read_Only)\n\t\tflags |= MS_RDONLY;\n\telse\n\t\tflags &= ~MS_RDONLY;\n\n\tif (Fstab_File_System == "yaffs2")',
        'if (Mount_Read_Only || Current_File_System == "erofs")\n\t\tflags |= MS_RDONLY;\n\telse\n\t\tflags &= ~MS_RDONLY;\n\n\tif (Fstab_File_System == "yaffs2")')
# Settings already live on internal storage; do not repeatedly attempt an
# undefined /persist filesystem mount (raw persist_image backup stays intact).
replace("data.cpp", 'if (PartitionManager.Mount_By_Path("/persist", false))',
        'if (PartitionManager.Find_Partition_By_Path("/persist") != nullptr &&\n      PartitionManager.Mount_By_Path("/persist", false))')
print("Unified recovery source patches applied.")
