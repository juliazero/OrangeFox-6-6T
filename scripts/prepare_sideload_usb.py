"""Serialize the USB handoff before minadbd acquires FunctionFS."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"bootable/recovery/twrpinstall/adb_install.cpp"
s=p.read_text()
def replace(old,new):
 global s
 if new in s:return
 assert s.count(old)==1,old[:120]
 s=s.replace(old,new,1)
replace('#include <atomic>\n','#include <atomic>\n#include <chrono>\n')
replace('''static bool SetUsbConfig(const std::string& state) {
  android::base::SetProperty("sys.usb.config", state);
  return android::base::WaitForProperty("sys.usb.state", state);
}''','''static bool SetUsbConfig(const std::string& state) {
  if (!android::base::SetProperty("sys.usb.config", state)) return false;
  return android::base::WaitForProperty("sys.usb.state", state,
                                        std::chrono::seconds(10));
}

// OP6xT: Disable_MTP requests adb asynchronously. The old state may still be
// none even though init has queued a start-adbd action. Do not fork minadbd
// until that transition is acknowledged and the following teardown completes.
static bool Op6xtConfigfsSideload() {
  const auto device = android::base::GetProperty("orangefox.op6xt.device", "");
  return (device == "fajita" || device == "enchilada") &&
      android::base::GetProperty("sys.usb.configfs", "") == "1";
}

static bool Op6xtUsbLinkAbsent(const char* path) {
  struct stat st {};
  return lstat(path, &st) < 0 && errno == ENOENT;
}

static bool Op6xtUsbQuiescent() {
  std::string udc;
  return android::base::GetProperty("sys.usb.config", "") == "none" &&
      android::base::GetProperty("sys.usb.state", "") == "none" &&
      android::base::GetProperty("init.svc.adbd", "") == "stopped" &&
      android::base::GetProperty("sys.usb.ffs.ready", "") == "0" &&
      android::base::ReadFileToString("/config/usb_gadget/g1/UDC", &udc) &&
      android::base::Trim(udc).empty() &&
      Op6xtUsbLinkAbsent("/config/usb_gadget/g1/configs/b.1/f1") &&
      Op6xtUsbLinkAbsent("/config/usb_gadget/g1/configs/b.1/f2");
}

static bool Op6xtStopSideloadUsb() {
  if (!SetUsbConfig("none")) return false;
  // A stale state acknowledgment is not sufficient. Explicitly stop the
  // regular daemon, then wait for init and the kernel to release the gadget.
  if (!android::base::SetProperty("ctl.stop", "adbd")) return false;
  for (int i = 0; i < 100; ++i) {
    if (Op6xtUsbQuiescent()) return true;
    usleep(100000);
  }
  LOG(ERROR) << "OP6xT sideload: USB teardown timed out";
  return false;
}

static bool Op6xtPrepareSideloadUsb(std::string* restore) {
  const auto requested = android::base::GetProperty("sys.usb.config", "none");
  if (requested != "none" && requested != "adb" && requested != "mtp,adb")
    return false;
  // Complete an already queued transition before requesting none. This is
  // the critical distinction between sys.usb.config and sys.usb.state.
  if (!android::base::WaitForProperty("sys.usb.state", requested,
                                      std::chrono::seconds(10)) ||
      android::base::GetProperty("sys.usb.config", "") != requested) {
    LOG(ERROR) << "OP6xT sideload: prior USB transition did not settle";
    return false;
  }
  *restore = requested;
  if (!Op6xtStopSideloadUsb()) return false;
  LOG(INFO) << "OP6xT sideload: adbd stopped, FunctionFS and gadget released";
  return true;
}''')
replace('''  // Clean up state and stop adbd.
  if (usb_state != "none" && !SetUsbConfig("none")) {
    LOG(ERROR) << "Failed to clear USB config";
    return INSTALL_ERROR;
  }''','''  // Clean up state and stop adbd.
  const bool op6xt_usb = Op6xtConfigfsSideload();
  if (op6xt_usb) {
    if (!Op6xtPrepareSideloadUsb(&usb_state)) {
      LOG(ERROR) << "Failed to acquire exclusive sideload USB transport";
      return INSTALL_ERROR;
    }
  } else if (usb_state != "none" && !SetUsbConfig("none")) {
    LOG(ERROR) << "Failed to clear USB config";
    return INSTALL_ERROR;
  }''')
replace('''  if (!SetUsbConfig("sideload")) {
    LOG(ERROR) << "Failed to set usb config to sideload";
    return;
  }''','''  if (!SetUsbConfig("sideload")) {
    LOG(ERROR) << "Failed to set usb config to sideload";
    // The child has been forked but no listener is running. Reap it before
    // returning so it cannot retain FunctionFS during the next session.
    kill(child, SIGKILL);
    int status = 0;
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    child = 0;
    return;
  }''')
replace('''  int status;
  waitpid(child, &status, 0);
  if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {''','''  int status = 0;
  pid_t waited;
  do { waited = waitpid(child, &status, 0); } while (waited < 0 && errno == EINTR);
  child = 0;
  if (waited > 0 && (!WIFEXITED(status) || WEXITSTATUS(status) != 0)) {''')
replace('''  if (!SetUsbConfig("none")) {
    LOG(ERROR) << "Failed to clear USB config";
  }

  if (usb_state != "none") {''','''  if (!(op6xt_usb ? Op6xtStopSideloadUsb() : SetUsbConfig("none"))) {
    LOG(ERROR) << "Failed to clear USB config";
    return INSTALL_ERROR;
  }

  if (usb_state != "none") {''')
p.write_text(s,newline="\n")
print("OP6XT_SIDELOAD_USB_STAGE_PASS")