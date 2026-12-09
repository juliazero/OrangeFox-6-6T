from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"system/update_engine/aosp/sideload_main.cc"
s=p.read_text()
a=s.index("    double progress = update_engine_status.progress;")
b=s.index("    status_ = status;",a)
new=r'''    // OP6xT: publish one monotonic absolute payload progress scope.
    // These are stage weights, not a time estimate. Reserve completion for success.
    double progress = update_engine_status.progress;
    if (!std::isfinite(progress)) progress = 0.0;
    progress = std::max(0.0, std::min(1.0, progress));
    double absolute = progress_;
    if (status == UpdateStatus::DOWNLOADING) {
      if (status_ != status) ReportStatus("ui_print Step 1/3: Installing payload");
      absolute = 0.95 * progress;
    } else if (status == UpdateStatus::VERIFYING) {
      if (status_ != status) ReportStatus("ui_print Step 2/3: Verifying partitions");
      absolute = 0.95 + 0.04 * progress;
    } else if (status == UpdateStatus::FINALIZING) {
      if (status_ != status) ReportStatus("ui_print Step 3/3: Finalizing update");
      absolute = 0.99 + 0.009 * progress;
    }
    if (absolute > progress_) {
      if (progress_ < 0.0) ReportStatus("progress 1 0");
      ReportStatus(base::StringPrintf("set_progress %.4lf", absolute));
      progress_ = absolute;
    }
'''
if "OP6xT: publish one monotonic" not in s:
 s=s[:a]+new+s[b:]
 s=s.replace("#include <vector>","#include <vector>\n#include <algorithm>\n#include <cmath>",1)
 a="    if (error_code != ErrorCode::kSuccess) {\n"
 assert s.count(a)==1
 s=s.replace(a,'    if (error_code == ErrorCode::kSuccess) {\n      if (progress_ < 0.0) ReportStatus("progress 1 0");\n      ReportStatus("set_progress 1.0");\n    } else {\n',1)
 p.write_text(s)
p=root/"bootable/recovery/twrpinstall/twinstall.cpp"
s=p.read_text()
old="std::bind(&DataManager::SetProgress, std::placeholders::_1)"
new="[](float fraction) { DataManager::SetProgress(fraction * VERIFICATION_PROGRESS_FRACTION); }"
if new not in s:
 assert s.count(old)==1
 s=s.replace(old,new,1)
 a='\tDataManager::GetValue(TW_SIGNED_ZIP_VERIFY_VAR, zip_verify);\n\tchild_data = fdopen(pipe_fd[0], "r");'
 b='''	DataManager::GetValue(TW_SIGNED_ZIP_VERIFY_VAR, zip_verify);
	// The verification callback uses absolute progress and clears its scope.
	// Restore its reserved segment before the updater starts its first scope.
	DataManager::SetValue("ui_progress_portion", 0);
	DataManager::SetValue("ui_progress_frames", 0);
	DataManager::SetValue("ui_portion_start", 0);
	DataManager::SetValue("ui_portion_size", zip_verify ? VERIFICATION_PROGRESS_FRACTION : 0.0f);
	child_data = fdopen(pipe_fd[0], "r");'''
 assert s.count(a)==1
 s=s.replace(a,b,1)
 # Reject invalid progress commands before passing them to the shared GUI.
 s=s.replace("#include <ctype.h>","#include <ctype.h>\n#include <cmath>",1)
 a="\t\t\tfloat fraction_float = strtof(fraction_char, NULL);\n\t\t\tint seconds_float = strtol(seconds_char, NULL, 10);"
 b="\t\t\tif (!fraction_char || !seconds_char) continue;\n"+a+"\n\t\t\tif (!std::isfinite(fraction_float) || fraction_float < 0 || fraction_float > 1 || seconds_float < 0) continue;"
 assert s.count(a)==1
 s=s.replace(a,b,1)
 a='\t\t\tfloat fraction_float = strtof(fraction_char, NULL);\n\t\t\tDataManager::_SetProgress(fraction_float);'
 b='\t\t\tif (!fraction_char) continue;\n\t\t\tfloat fraction_float = strtof(fraction_char, NULL);\n\t\t\tif (!std::isfinite(fraction_float) || fraction_float < 0 || fraction_float > 1) continue;\n\t\t\tDataManager::_SetProgress(fraction_float);'
 assert s.count(a)==1
 s=s.replace(a,b,1)
 p.write_text(s)
print("V122_PROGRESS_STAGE_PASS")