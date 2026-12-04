from pathlib import Path
import sys
root=Path(sys.argv[1]);ue=root/'system/update_engine'
def patch(p,a,b):
 s=p.read_text()
 if b in s:return
 if s.count(a)!=1:raise SystemExit(f'Unexpected source: {p}: {a[:80]}')
 p.write_text(s.replace(a,b,1),newline='\n')
p=ue/'payload_consumer/delta_performer.cc'
patch(p,'#include <algorithm>\n','#include <algorithm>\n#include <cstdlib>\n')
a='''  // TODO(xunchang) only need to load the partitions for those in payload.'''
b='''#ifdef __ANDROID__
  // Only the two absent stock fajita partitions need loop backing files.
  // The parsed manifest supplies sizes; no image size is inferred from a ROM.
  if (op6xt_recovery &&
      android::base::GetProperty("ro.bootmode", "") == "recovery" &&
      android::base::GetProperty("ro.boot.project_name", "") == "18801" &&
      android::base::GetProperty("fox_dynamic_device", "") == "0" &&
      manifest_.dynamic_partition_metadata().groups().empty()) {
    for (const auto& part : install_plan_->partitions) {
      if (part.name != "reserve" && part.name != "india") continue;
      if (install_plan_->target_slot > 1) {
        *error = ErrorCode::kInstallDeviceOpenError;
        return false;
      }
      const std::string command = std::string("/system/bin/sh /system/bin/op6xt-ota-fakepartitions.sh prepare ") +
          std::to_string(getpid()) + (install_plan_->target_slot == 0 ? " _a " : " _b ") +
          part.name + " " + std::to_string(part.target_size) + " " + std::to_string(part.source_size);
      if (std::system(command.c_str()) != 0) {
        LOG(ERROR) << "OP6xT: cannot prepare " << part.name;
        *error = ErrorCode::kInstallDeviceOpenError;
        return false;
      }
    }
  }
#endif
''' + a
patch(p,a,b)
p=ue/'aosp/sideload_main.cc'
patch(p,'#include <string>\n','#include <cstdlib>\n#include <unistd.h>\n#include <android-base/properties.h>\n#include <string>\n')
a='''  if (!chromeos_update_engine::ApplyUpdatePayload(
          FLAGS_payload, FLAGS_offset, FLAGS_size, headers, FLAGS_status_fd))
    return 1;

  return 0;'''
b='''  const bool applied = chromeos_update_engine::ApplyUpdatePayload(
      FLAGS_payload, FLAGS_offset, FLAGS_size, headers, FLAGS_status_fd);
  // All payload writers have been destroyed before detaching the loop devices.
  if (android::base::GetProperty("ro.bootmode", "") == "recovery" &&
      android::base::GetProperty("ro.boot.project_name", "") == "18801" &&
      !android::base::GetProperty("orangefox.op6xt.device", "").empty()) {
    const std::string command = std::string("/system/bin/sh /system/bin/op6xt-ota-fakepartitions.sh finish ") +
        std::to_string(getpid()) + (applied ? " success" : " failure");
    if (std::system(command.c_str()) != 0) {
      LOG(ERROR) << "OP6xT: OTA backing image finalization failed";
      return 1;
    }
  }
  return applied ? 0 : 1;'''
patch(p,a,b)
print('OTA backing file manifest and sideload completion hooks staged')
