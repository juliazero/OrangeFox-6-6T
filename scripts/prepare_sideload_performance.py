from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/'bootable/recovery/twrpinstall/adb_install.cpp'
s=p.read_text()
anchor='// Installs the package from FUSE. Returns the installation result and whether it should continue'
helper=r'''// Limit the performance boost to an actual sideload install, not idle USB wait.
class Op6xtSideloadPerformance {
 public:
  Op6xtSideloadPerformance() {
    const auto device = android::base::GetProperty("orangefox.op6xt.device", "");
    if (device != "fajita" && device != "enchilada") return;
    previous_ = android::base::GetProperty("recovery.perf.mode", "0");
    android::base::SetProperty("recovery.perf.mode", "1");
    active_ = true;
    for (const char* policy : {"policy0", "policy4"}) {
      const std::string base = std::string("/sys/devices/system/cpu/cpufreq/") + policy;
      const std::string path = base + "/scaling_governor";
      std::string current, available;
      if (!android::base::ReadFileToString(path, &current) ||
          !android::base::ReadFileToString(base + "/scaling_available_governors", &available))
        continue;
      current = android::base::Trim(current);
      auto governors = android::base::Split(android::base::Trim(available), " ");
      bool supported = false;
      for (const auto& g : governors) if (g == "performance") supported = true;
      if (!supported || current.empty() || current == "performance") continue;
      if (android::base::WriteStringToFile("performance", path)) {
        saved_.emplace_back(path, current);
        LOG(INFO) << "OP6xT sideload: boosted " << policy;
      }
    }
  }
  ~Op6xtSideloadPerformance() {
    for (auto it = saved_.rbegin(); it != saved_.rend(); ++it) {
      if (!android::base::WriteStringToFile(it->second, it->first))
        LOG(ERROR) << "OP6xT sideload: governor restore failed " << it->first;
      else LOG(INFO) << "OP6xT sideload: restored " << it->first;
    }
    if (active_) android::base::SetProperty("recovery.perf.mode", previous_);
  }
  Op6xtSideloadPerformance(const Op6xtSideloadPerformance&) = delete;
  Op6xtSideloadPerformance& operator=(const Op6xtSideloadPerformance&) = delete;
 private:
  bool active_ = false;
  std::string previous_;
  std::vector<std::pair<std::string,std::string>> saved_;
};

'''
old='    int dummy = 0;\n    *result = TWinstall_zip(FUSE_SIDELOAD_HOST_PATHNAME, &dummy);'
new='    Op6xtSideloadPerformance performance;\n'+old
if helper not in s:
 assert s.count(anchor)==1 and s.count(old)==1
 p.write_text(s.replace(anchor,helper+anchor,1).replace(old,new,1))
else:
 assert new in s
print('OP6XT_SIDELOAD_PERF_STAGE_PASS')