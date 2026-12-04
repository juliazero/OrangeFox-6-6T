"""Patch the synced OrangeFox recovery, not Android ROM/framework code."""
from pathlib import Path
import sys
root = Path(sys.argv[1]) / "bootable/recovery"

def replace(file, old, new):
    p = root / file
    s = p.read_text(encoding="utf-8")
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"Upstream changed: {file}: {old[:80]}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")

replace("Android.mk", "ifeq ($(PRODUCT_USE_DYNAMIC_PARTITIONS),true)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1",
        "ifeq ($(ORANGEFOX_UNIFIED),1)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1\nendif\nifeq ($(PRODUCT_USE_DYNAMIC_PARTITIONS),true)\n    LOCAL_CFLAGS += -DPRODUCT_USE_DYNAMIC_PARTITIONS=1")
if '// OP6xT diagnostic startup' not in (root / "twrp.cpp").read_text() and 'bool op6xt_dynamic = PartitionManager.Get_Super_Status();' not in (root / "twrp.cpp").read_text():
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
if "// OP6xT diagnostic startup" not in (root / "twrp.cpp").read_text():
    replace("twrp.cpp", '    bool op6xt_dynamic = PartitionManager.Get_Super_Status();',
        """    if (TWFunc::Fox_Property_Get("orangefox.op6xt.block_aliases_ready") != "1") {
        LOGERR("OP6xT: physical partition aliases unavailable or conflicting\\n");
        return -1;
    }
    bool op6xt_dynamic = PartitionManager.Get_Super_Status();""")
replace("twrp.cpp", "// Load default values to set DataManager constants and handle ifdefs",
        """// Reapply hardware identity after upstream unified codename selection.
    TWFunc::RunFoxScript("/system/bin/runatboot.sh", "");
    // Load default values to set DataManager constants and handle ifdefs""")
if "// OP6xT diagnostic startup" not in (root / "twrp.cpp").read_text():
    replace("twrp.cpp", '\tprintf("=> Processing %s\\n", fstab_filename.c_str());',
        """    if (op6xt_dynamic) PartitionManager.Setup_Super_Devices();
    unlink("/tmp/op6xt-recovery.fstab");
    TWFunc::RunFoxScript("/system/bin/op6xt-fstab.sh", op6xt_dynamic ? "1" : "0");
    if (!TWFunc::Path_Exists("/tmp/op6xt-recovery.fstab")) {
        LOGERR("OP6xT: cannot prepare recovery fstab\\n");
        return -1;
    }
    fstab_filename = "/tmp/op6xt-recovery.fstab";
    printf("=> Processing %s\\n", fstab_filename.c_str());""")
# libfs_mgr must consume the same generated runtime fstab as recovery.
replace("../../system/core/fs_mgr/fs_mgr_fstab.cpp", """    if (access("/system/bin/recovery", F_OK) == 0) {
        default_fstab_path = "/etc/recovery.fstab";
""",
        """    if (access("/system/bin/recovery", F_OK) == 0) {
        // OP6xT: use the same validated runtime fstab as recovery's partition manager.
        const char* runtime = "/tmp/op6xt-recovery.fstab";
        if (!android::base::GetProperty("orangefox.op6xt.device", "").empty() &&
            access(runtime, F_OK) == 0) {
            Fstab generated;
            if (!ReadFstabFromFile(runtime, &generated)) {
                LERROR << "OP6xT: cannot read runtime fstab";
                return false;
            }
            if (std::count_if(generated.begin(), generated.end(), [](const FstabEntry& entry) {
                    return entry.mount_point == "/data";
                }) != 1) {
                LERROR << "OP6xT: ambiguous runtime userdata fstab";
                return false;
            }
            // Preserve unrelated DT entries, but never let a duplicate DT entry
            // override the imported ROM's filesystem/encryption flags.
            fstab->erase(std::remove_if(fstab->begin(), fstab->end(), [&](const FstabEntry& dt) {
                return std::any_of(generated.begin(), generated.end(), [&](const FstabEntry& entry) {
                    return entry.mount_point == dt.mount_point;
                });
            }), fstab->end());
            for (auto& entry : generated) fstab->emplace_back(std::move(entry));
            return true;
        }
        default_fstab_path = "/etc/recovery.fstab";
""")
# Android 8.1 uses /vendor/manifest.xml, before the VINTF directory
# layout introduced by later Android releases. Do not select the recovery
# ramdisk's newer Keymaster merely because the installed manifest is older.
replace("twrp-functions.cpp", """\tif (Path_Exists(filename)) {
\t\tchar* manifest = PageManager::LoadFileToBuffer(filename, NULL);""",
        """\tif (!Path_Exists(filename) && Path_Exists(basepath + "/manifest.xml")) {
\t\tfilename = basepath + "/manifest.xml";
\t}
\tif (Path_Exists(filename)) {
\t\tchar* manifest = PageManager::LoadFileToBuffer(filename, NULL);""")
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
if '// Native super and the validated retrofit group have different backup layouts.' not in (root / "partitionmanager.cpp").read_text():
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
# Preserve the decrypted fscrypt superblock during data/media discovery,
# but never accumulate bind mounts on the internal storage alias.
replace("partition.cpp", 'void TWPartition::Setup_Data_Media() {',
        'void TWPartition::Setup_Data_Media() {\n    const bool op6xt_data_was_mounted = Is_Mounted();')
# Upgrade a reused source tree patched with the earlier FBE fix.
p = root / "partition.cpp"
s = p.read_text(encoding="utf-8")
old_refresh = """                // Refresh the storage alias without dropping the fscrypt superblock.
                if (umount2(Symlink_Mount_Point.c_str(), 0) != 0 && errno != EINVAL && errno != ENOENT)
                    LOGERR("OP6xT: cannot unmount old storage alias: %s\\n", strerror(errno));
                else if (!Bind_Mount(false))
                    LOGERR("OP6xT: cannot bind internal storage\\n");"""
new_refresh = """                // Bind_Mount is idempotent and refreshes a stale alias.
                if (!Bind_Mount(false))
                    LOGERR("OP6xT: cannot bind internal storage\\n");"""
if old_refresh in s:
    p.write_text(s.replace(old_refresh, new_refresh, 1), newline="\n")
replace("partition.cpp", 'DataManager::SetValue(TW_INTERNAL_PATH, Mount_Point + "/media/0");\n\t\t\tUnMount(true);',
        'DataManager::SetValue(TW_INTERNAL_PATH, Mount_Point + "/media/0");\n'
        '            if (!Is_FBE || !op6xt_data_was_mounted) {\n'
        '                UnMount(true);\n'
        '            } else {\n' + new_refresh + '\n'
        '            }')
replace("partition.cpp", "bool TWPartition::Bind_Mount(bool Display_Error) {",
        """// Only clear the dedicated internal-storage alias, never an arbitrary path.
static bool Op6xtClearDataAlias(const std::string& path) {
    if (path.empty())
        return true;
    if (path != "/sdcard" && path != "/emmc")
        return false;
    struct stat st {};
    if (lstat(path.c_str(), &st) != 0)
        return errno == ENOENT;
    if (!S_ISDIR(st.st_mode))
        return false;
    // A previous recovery may have stacked multiple mounts. Use ordinary
    // unmounts: a detached but referenced filesystem is unsafe to format.
    for (int i = 0; i < 32; ++i) {
        if (umount2(path.c_str(), 0) == 0)
            continue;
        if (errno == EINVAL || errno == ENOENT)
            return true;
        LOGERR("OP6xT: storage alias %s is busy: %s\\\\n", path.c_str(), strerror(errno));
        return false;
    }
    LOGERR("OP6xT: too many storage alias mounts\\\\n");
    return false;
}

bool TWPartition::Bind_Mount(bool Display_Error) {
    if (Mount_Point == "/data" && !Symlink_Mount_Point.empty()) {
        struct stat source {}, target {};
        if (stat(Symlink_Path.c_str(), &source) == 0 &&
            stat(Symlink_Mount_Point.c_str(), &target) == 0 &&
            source.st_dev == target.st_dev && source.st_ino == target.st_ino)
            return true;
        if (!Op6xtClearDataAlias(Symlink_Mount_Point))
            return false;
    }""")
replace("partition.cpp", "bool TWPartition::UnMount(bool Display_Error, int flags) {",
        """bool TWPartition::UnMount(bool Display_Error, int flags) {
    if (Mount_Point == "/data") {
        if (Is_Mounted() && Is_Storage && MTP_Storage_ID > 0)
            PartitionManager.Remove_MTP_Storage(MTP_Storage_ID);
        // Clear all storage aliases even when /data was already unmounted.
        if (!Op6xtClearDataAlias(Symlink_Mount_Point))
            return false;
        if (!Is_Mounted())
            return true;
        // Never report a lazy detach as a successful userdata unmount.
        if (umount2(Mount_Point.c_str(), 0) == 0 && !Is_Mounted())
            return true;
        if (Display_Error)
            gui_msg(Msg(msg::kError, "fail_unmount=Failed to unmount '{1}' ({2})")(Mount_Point)(strerror(errno)));
        else
            LOGINFO("OP6xT: unable to unmount userdata: %s\\\\n", strerror(errno));
        return false;
    }""")
# Use the shipped Dark style as the initial theme, not a forced user setting.
theme = root / "gui/theme/portrait_hdpi"
style = theme / "themes/style.xml"
dark = theme / "themes/styles/Dark.xml"
style.write_bytes(dark.read_bytes())
# All clock positions fit below the physical cutout. Preserve existing
# user preferences and expose Center and Right regardless of notch type.
replace("gui/theme/portrait_hdpi/pages/customization.xml",
        '<listitem name="{@status_clock_center}">1<condition var1="cutout_clock" var2="0"/></listitem>',
        '<listitem name="{@status_clock_center}">1</listitem>')
replace("gui/theme/portrait_hdpi/pages/customization.xml",
        '<listitem name="{@status_clock_right}">0<condition var1="cutout_clock" op="&lt;=" var2="1"/></listitem>',
        '<listitem name="{@status_clock_right}">0</listitem>')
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
# Keep input events initialized and bound the active GUI to 30 Hz.
replace("gui/gui.cpp", "input_event ev;\n\tint ret = ev_get(&ev, timeout_ms);",
        "input_event ev{};\n\tint ret = ev_get(&ev, timeout_ms);")
# Apply brightness in one operation; never publish intermediate values
# (max * pct) to other UI objects during dragging.
replace("gui/action.cpp",
        """int GUIAction::setbrightness(std::string arg)
{
  return TWFunc::Set_Brightness(arg);
}""",
        """int GUIAction::setbrightness(std::string arg)
{
  if (arg == "op6xt_percent") {
    const int pct = DataManager::GetIntValue("tw_brightness_pct");
    const int max = DataManager::GetIntValue("tw_brightness_max");
    if (pct < 10 || pct > 100 || max <= 0)
      return -1;
    const int brightness = static_cast<int>(static_cast<long long>(max) * pct / 100);
    if (DataManager::GetIntValue("tw_brightness") == brightness)
      return 0;
    const int result = TWFunc::Set_Brightness(std::to_string(brightness));
    if (result == 0)
      DataManager::SetValue("tw_brightness", brightness);
    return result;
  }
  return TWFunc::Set_Brightness(arg);
}""")
for file in ("gui/theme/portrait_hdpi/pages/anywhere.xml",
             "gui/theme/portrait_hdpi/pages/settings.xml"):
    replace(file,
            """<action function="set">tw_brightness=%tw_brightness_max%</action>
\t\t\t\t<action function="compute">tw_brightness*%tw_brightness_pct%</action>
\t\t\t\t<action function="compute">tw_brightness/100</action>
\t\t\t\t<action function="setbrightness">%tw_brightness%</action>""",
            '<action function="setbrightness">op6xt_percent</action>')
# Clamp externally supplied slider values and avoid fixed-size sprintf
# output buffers. This addresses concrete memory-safety issues without
# claiming they are the confirmed source of the Scudo abort.
replace("gui/slidervalue.cpp",
        """mLabel = NULL;
\tConvertStrToColor("white", &mTextColor);""",
        """mLabel = NULL;
\tmFont = NULL;
\tConvertStrToColor("white", &mTextColor);""")
replace("gui/slidervalue.cpp",
        """sprintf(mValueStr, "%d", mValue);
\t\tint textW = measureText(mValueStr);
\t\tgr_textEx_scaleW(mRenderX + (mRenderW/2 - textW/2), mSliderY+mSliderH, mValueStr,""",
        """const std::string displayValue = std::to_string(mValue);
\t\tint textW = measureText(displayValue);
\t\tgr_textEx_scaleW(mRenderX + (mRenderW/2 - textW/2), mSliderY+mSliderH, displayValue.c_str(),""")
replace("gui/slidervalue.cpp",
        "int newVal = atoi(value.c_str());",
        "int newVal = std::max(mMin, std::min(mMax, atoi(value.c_str())));")
replace("gui/slidervalue.cpp",
        "return float((value - mMin) * 100) / abs(mMax - mMin);",
        "return mMax == mMin ? 0.0f : float((value - mMin) * 100) / abs(mMax - mMin);")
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
if 'if (Mount_Read_Only || Current_File_System == "erofs" || Current_File_System == "squashfs")' not in (root / "partition.cpp").read_text():
    replace("partition.cpp", 'if (Mount_Read_Only)\n\t\tflags |= MS_RDONLY;\n\telse\n\t\tflags &= ~MS_RDONLY;\n\n\tif (Fstab_File_System == "yaffs2")',
        'if (Mount_Read_Only || Current_File_System == "erofs")\n\t\tflags |= MS_RDONLY;\n\telse\n\t\tflags &= ~MS_RDONLY;\n\n\tif (Fstab_File_System == "yaffs2")')
# Extend the read-only rule on fresh and previously staged sources.
import hashlib, json
marker = root / ".op6xt-legacy-pie-stage.json"
part = root / "partition.cpp"
before = part.read_text(encoding="utf-8")
after = before.replace('if (Mount_Read_Only || Current_File_System == "erofs")',
                       'if (Mount_Read_Only || Current_File_System == "erofs" || Current_File_System == "squashfs")')
if after != before:
    state = json.loads(marker.read_text()) if marker.exists() else None
    key = "bootable/recovery/partition.cpp"
    if state is not None and key in state:
        assert hashlib.sha256(before.encode()).hexdigest() == state[key], "Unexpected staged partition.cpp"
        state[key] = hashlib.sha256(after.encode()).hexdigest()
    part.write_text(after, encoding="utf-8", newline="\n")
    if state is not None:
        marker.write_text(json.dumps(state, indent=2) + "\n")
# Settings already live on internal storage; do not repeatedly attempt an
# undefined /persist filesystem mount (raw persist_image backup stays intact).
replace("data.cpp", 'if (PartitionManager.Mount_By_Path("/persist", false))',
        'if (PartitionManager.Find_Partition_By_Path("/persist") != nullptr &&\n      PartitionManager.Mount_By_Path("/persist", false))')
# Check target capacities before the first payload operation.
ue = root.parent.parent / "system/update_engine/payload_consumer/delta_performer.cc"
text = ue.read_text()
old = "#include <linux/fs.h>\n"
new = old + """#ifdef __ANDROID__
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <android-base/properties.h>
#endif
"""
if new not in text:
    if text.count(old) != 1:
        raise SystemExit("Unexpected update_engine includes")
    text = text.replace(old, new, 1)
# Remove the earlier pre-migration guard from a reused source checkout.
previous_guard = """  if (op6xt_recovery &&
      !manifest_.dynamic_partition_metadata().groups().empty() &&
      !boot_control_->GetDynamicPartitionControl()
           ->GetDynamicPartitionsFeatureFlag().IsEnabled()) {
    LOG(ERROR) << "OP6xT: this OTA requires initialized dynamic partitions; "
               << "refusing to write logical images to raw GPT partitions";
    *error = ErrorCode::kInstallDeviceOpenError;
    return false;
  }
"""
text = text.replace(previous_guard, "")
old = "bool DeltaPerformer::ParseManifestPartitions(ErrorCode* error) {\n"
new = old + """#ifdef __ANDROID__
  const bool op6xt_recovery =
      !android::base::GetProperty("orangefox.op6xt.device", "").empty();
#endif
"""
if new not in text:
    if text.count(old) != 1:
        raise SystemExit("Unexpected update_engine manifest parser")
    text = text.replace(old, new, 1)
old = "  LogPartitionInfo(partitions_);\n  return true;\n}"
new = """#ifdef __ANDROID__
  if (op6xt_recovery) {
    for (const auto& part : install_plan_->partitions) {
      // Snapshot writers have no direct block path; update_engine validates
      // their allocation separately.
      if (part.target_path.empty() || !part.target_size)
        continue;
      const int fd = open(part.target_path.c_str(), O_RDONLY | O_CLOEXEC);
      uint64_t capacity = 0;
      struct stat st {};
      const bool valid = fd >= 0 && fstat(fd, &st) == 0 &&
          S_ISBLK(st.st_mode) && ioctl(fd, BLKGETSIZE64, &capacity) == 0;
      if (fd >= 0)
        close(fd);
      if (!valid) {
        LOG(ERROR) << "OP6xT: cannot determine capacity of " << part.target_path;
        *error = ErrorCode::kInstallDeviceOpenError;
        return false;
      }
      if (capacity < part.target_size) {
        LOG(ERROR) << "OP6xT: " << part.name << " requires " << part.target_size
                   << " bytes; available " << capacity;
        *error = ErrorCode::kNotEnoughSpace;
        return false;
      }
    }
  }
#endif
""" + old
if new not in text:
    if text.count(old) != 1:
        raise SystemExit("Unexpected update_engine partition validation")
    text = text.replace(old, new, 1)
ue.write_text(text, newline="\n")
# Slotselect resolves Primary_Block_Device to a physical node (e.g. sde39).
# Hash the stable GPT aliases instead of appending _a/_b to that resolved node.
replace("partitionmanager.cpp", """\tstd::pair<string, string> res;
\tstring command = "/system/bin/sha256sum -b " + twrpPart->Primary_Block_Device;
\tif (!twrpPart)
\t\treturn res;

\tif (twrpPart->Is_SlotSelect()) {""",
        """\tstd::pair<string, string> res;
\tif (!twrpPart)
\t\treturn res;
\tif (twrpPart->Is_SlotSelect() && twrpPart->Get_Mount_Point() == "/boot") {
\t\tconst string base = "/dev/block/by-name/boot";
\t\tif (TWFunc::Exec_Cmd("/system/bin/sha256sum -b " + base + "_a", res.first) != 0 ||
\t\t    TWFunc::Exec_Cmd("/system/bin/sha256sum -b " + base + "_b", res.second) != 0)
\t\t\treturn {};
\t\treturn res;
\t}
\tstring command = "/system/bin/sha256sum -b " + twrpPart->Primary_Block_Device;
\tif (twrpPart->Is_SlotSelect()) {""")
# Route the built-in Flash Current OrangeFox action and other recovery
# ramdisk replacement actions through the same safe installer as the ZIP.
if 'bool twrpRepacker::Flash_Current_Twrp_For_Slots(' not in (root / "twrpRepacker.cpp").read_text():
    replace("twrpRepacker.cpp", "bool twrpRepacker::Repack_Image_And_Flash(const std::string& Target_Image, const struct Repack_Options_struct& Repack_Options) {",
        """static std::string Op6xtShellQuote(const std::string& value) {
    std::string result = "'";
    for (char c : value) {
        if (c == '\\'')
            result += "'\\\\''";
        else
            result += c;
    }
    return result + "'";
}

static bool Op6xtRepackRecovery(const std::string& mode,
                               const std::string& source, bool backup_first) {
    const std::string helper = "/system/bin/op6xt-repack.sh";
    const std::string tool = TWFunc::Get_MagiskBoot();
    if (!TWFunc::Path_Exists(helper) || !TWFunc::Path_Exists(tool))
        return false;
    std::string backup;
    if (backup_first) {
        DataManager::GetValue(TW_BACKUPS_FOLDER_VAR, backup);
        if (backup.empty() || !PartitionManager.Mount_By_Path(backup, false)) {
            LOGERR("OP6xT: cannot mount backup destination\\n");
            return false;
        }
        backup += "/OP6xT boot " + TWFunc::Get_Current_Date();
    }
    if (mode == "current") {
        // Never capture files from the installed ROM or lazily detach mounts.
        for (const std::string mount : {"/vendor", "/odm", "/product", "/system_ext"}) {
            if (PartitionManager.Find_Partition_By_Path(mount) &&
                PartitionManager.Is_Mounted_By_Path(mount) &&
                !PartitionManager.UnMount_By_Path(mount, false)) {
                LOGERR("OP6xT: cannot unmount %s\\n", mount.c_str());
                return false;
            }
        }
    }
    std::string command = "/system/bin/sh " + Op6xtShellQuote(helper) + " " + mode + " " + Op6xtShellQuote(tool);
    if (mode != "current")
        command += " " + Op6xtShellQuote(source);
    command += " " + Op6xtShellQuote(backup);
    DataManager::SetProgress(0);
    gui_print("Preparing both boot slots with their original first-stage files...\\n");
    std::string output;
    const int status = TWFunc::Exec_Cmd(command, output, true);
    if (!output.empty())
        gui_print("%s", output.c_str());
    if (status != 0) {
        LOGERR("OP6xT: recovery installation failed\\n");
        return false;
    }
    DataManager::SetProgress(1);
    gui_print("OrangeFox boot images verified and installed.\\n");
    gui_msg(Msg(msg::kWarning, "repack_overwrite_warning=If device was previously rooted, then root has been overwritten and will need to be reinstalled."));
    return true;
}

bool twrpRepacker::Repack_Image_And_Flash(const std::string& Target_Image, const struct Repack_Options_struct& Repack_Options) {
    if (!TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty() &&
        Repack_Options.Type != REPLACE_KERNEL) {
        if (Repack_Options.Type == REPLACE_RAMDISK_UNPACKED)
            return Op6xtRepackRecovery("install", Target_Image, Repack_Options.Backup_First);
        if (Repack_Options.Type == REPLACE_RAMDISK)
            return Op6xtRepackRecovery("image", Target_Image, Repack_Options.Backup_First);
        return false;
    }""")
replace("twrpRepacker.cpp", "bool twrpRepacker::Flash_Current_Twrp() {",
        """bool twrpRepacker::Flash_Current_Twrp() {
    if (!TWFunc::Fox_Property_Get("orangefox.op6xt.device").empty())
        return Op6xtRepackRecovery("current", "", DataManager::GetIntValue("tw_repack_backup_first") != 0);""")
from prepare_retrofit import apply as apply_retrofit
apply_retrofit(root.parent.parent)
print("Unified recovery source patches applied.")

# ORS parser takes the restore folder before the partition selection.
if 'restore <backupname-or-path> [SDCRBAEM' not in (root / "orscmd/orscmd.cpp").read_text():
    replace("orscmd/orscmd.cpp", 'printf("  restore <SDCRBAEM> [backupname]\\n");',
        'printf("  restore <backupname-or-path> [SDCRBAEM]\\n");')

import subprocess
subprocess.run([sys.executable, str(Path(__file__).with_name("prepare_ota_reflash.py")), str(root.parent.parent)], check=True)
subprocess.run([sys.executable, str(Path(__file__).with_name("prepare_ota_fakepartitions.py")), str(root.parent.parent)], check=True)
