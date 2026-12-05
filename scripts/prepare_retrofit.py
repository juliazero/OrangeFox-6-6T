"""Patch recovery update_engine for the OP6/6T retrofit layout."""
from pathlib import Path


def apply(tree: Path):
    root = tree / "system/update_engine"
    cc = root / "aosp/dynamic_partition_control_android.cc"
    hh = root / "aosp/dynamic_partition_control_android.h"
    lp = tree / "system/core/fs_mgr/liblp/builder.cpp"
    recovery = tree / "bootable/recovery/twrp.cpp"

    def edit(path, old, new):
        s = path.read_text()
        if new in s:
            return
        if s.count(old) != 1:
            raise SystemExit(f"Upstream changed: {path}: {old[:90]}")
        path.write_text(s.replace(old, new, 1), newline="\n")

    if "// OP6xT diagnostic startup" not in recovery.read_text():
        edit(recovery, '    property_set("fox_dynamic_device", op6xt_dynamic ? "1" : "0");',
         '''    property_set("fox_dynamic_device", op6xt_dynamic ? "1" : "0");
    // Temporary recovery may not inherit the installed ROM's boot props.
    const std::string op6xt_super = PartitionManager.Get_Super_Partition();
    property_set("orangefox.op6xt.super_base",
        op6xt_super == "/dev/block/by-name/system" +
            TWFunc::Fox_Property_Get("ro.boot.slot_suffix") ? "system" :
        op6xt_dynamic ? "other" : "");''')
    edit(cc, "#include <algorithm>\n", """#include <algorithm>
#include <cstring>
#include <sys/stat.h>
#include <sys/types.h>
#include <fcntl.h>
#include <unistd.h>
#include <liblp/builder.h>
""")
    edit(cc, "namespace chromeos_update_engine {\n", """namespace chromeos_update_engine {

static bool IsOp6xtRecovery() {
  const auto device = GetProperty("orangefox.op6xt.device", "");
  return constants::kIsRecovery && (device == "fajita" || device == "enchilada");
}
""")
    edit(hh, "  bool is_target_dynamic_ = false;\n", """  bool is_target_dynamic_ = false;
  bool op6xt_fresh_target_ = false;
  std::set<std::string> op6xt_target_logical_;
  bool PrepareOp6xtFullRetrofit(uint32_t source_slot, uint32_t target_slot,
                                const DeltaArchiveManifest& manifest,
                                bool update);
""")
    edit(cc, """FeatureFlag DynamicPartitionControlAndroid::GetDynamicPartitionsFeatureFlag() {
  return dynamic_partitions_;
}""", """FeatureFlag DynamicPartitionControlAndroid::GetDynamicPartitionsFeatureFlag() {
  if (IsOp6xtRecovery() && GetProperty("orangefox.op6xt.super_base", "") == "system")
    return FeatureFlag(FeatureFlag::Value::RETROFIT);
  return dynamic_partitions_;
}""")
    edit(cc, """std::string DynamicPartitionControlAndroid::GetSuperPartitionName(
    uint32_t slot) {
  return fs_mgr_get_super_partition_name(slot);
}""", """std::string DynamicPartitionControlAndroid::GetSuperPartitionName(
    uint32_t slot) {
  if (IsOp6xtRecovery() &&
      ((op6xt_fresh_target_ && slot == target_slot_) ||
       GetProperty("orangefox.op6xt.super_base", "") == "system"))
    return "system" + SlotSuffixForSlotNumber(slot);
  return fs_mgr_get_super_partition_name(slot);
}""")
    edit(lp, """bool MetadataBuilder::IsRetrofitDynamicPartitionsDevice() {
    return IPropertyFetcher::GetInstance()->GetBoolProperty""", """bool MetadataBuilder::IsRetrofitDynamicPartitionsDevice() {
    const auto device = IPropertyFetcher::GetInstance()->GetProperty("orangefox.op6xt.device", "");
    if ((device == "fajita" || device == "enchilada") &&
        IPropertyFetcher::GetInstance()->GetProperty("orangefox.op6xt.super_base", "") == "system") {
        return true;
    }
    return IPropertyFetcher::GetInstance()->GetBoolProperty""")
    # Keep liblp compatible with the upstream recovery update_engine.
    edit(tree / "system/core/fs_mgr/liblp/builder.cpp", 'bool MetadataBuilder::ResizePartition(',
         'bool MetadataBuilder::GrowBlockDevicesToLiveSize(const IPartitionOpener& opener) {\n    bool grown = false;\n    for (size_t i = 0; i < block_devices_.size(); i++) {\n        BlockDeviceInfo device_info;\n        if (!opener.GetInfo(GetBlockDevicePartitionName(i), &device_info)) {\n            continue;\n        }\n        LpMetadataBlockDevice& block_device = block_devices_[i];\n        if (device_info.size <= block_device.size) {\n            continue;\n        }\n        LINFO << "Growing block device " << i << " from " << block_device.size << " to "\n              << device_info.size;\n        block_device.size = device_info.size;\n        grown = true;\n    }\n    return grown;\n}\n\nbool MetadataBuilder::ResizePartition(')
    edit(tree / "system/core/fs_mgr/liblp/include/liblp/builder.h", '    // Require the expanded metadata header.',
         '    // Raise the recorded size of each block device to its real size.\n    // It only grows the size and never shrinks it, so old partitions stay valid.\n    // Returns true if at least one device was grown.\n    //\n    // This is kept separate from UpdateBlockDeviceInfo on purpose, because that\n    // one keeps the recorded size as it is. Use this only when you know the\n    // super partition is bigger than what the current table was made for, for\n    // example when the table on the device was written for a smaller super.\n    bool GrowBlockDevicesToLiveSize(const IPartitionOpener& opener);\n\n    // Require the expanded metadata header.')
    edit(tree / "system/core/fs_mgr/liblp/builder_test.cpp", 'TEST_F(BuilderTest, InvalidBlockSize)',
         'namespace {\nclass FixedSizeOpener : public IPartitionOpener {\n  public:\n    explicit FixedSizeOpener(uint64_t size) : size_(size) {}\n    android::base::unique_fd Open(const std::string&, int) const override { return {}; }\n    bool GetInfo(const std::string& name, BlockDeviceInfo* info) const override {\n        *info = BlockDeviceInfo(name, size_, 0, 0, 4096);\n        return true;\n    }\n    std::string GetDeviceString(const std::string& name) const override { return name; }\n\n  private:\n    uint64_t size_;\n};\n}  // namespace\n\nTEST_F(BuilderTest, GrowBlockDevicesToLiveSize) {\n    BlockDeviceInfo device_info("super", 1024 * 1024, 4096, 1024, 4096);\n    unique_ptr<MetadataBuilder> builder = MetadataBuilder::New(device_info, 1024, 1);\n    ASSERT_NE(builder, nullptr);\n\n    // Same size, nothing changes.\n    EXPECT_FALSE(builder->GrowBlockDevicesToLiveSize(FixedSizeOpener(1024 * 1024)));\n    // Smaller device, it never shrinks.\n    EXPECT_FALSE(builder->GrowBlockDevicesToLiveSize(FixedSizeOpener(512 * 1024)));\n    BlockDeviceInfo info;\n    ASSERT_TRUE(builder->GetBlockDeviceInfo("super", &info));\n    EXPECT_EQ(info.size, 1024 * 1024);\n\n    // Bigger device, it grows and the free space grows with it.\n    uint64_t before = builder->AllocatableSpace();\n    EXPECT_TRUE(builder->GrowBlockDevicesToLiveSize(FixedSizeOpener(2 * 1024 * 1024)));\n    ASSERT_TRUE(builder->GetBlockDeviceInfo("super", &info));\n    EXPECT_EQ(info.size, 2 * 1024 * 1024);\n    EXPECT_EQ(builder->AllocatableSpace(), before + 1024 * 1024);\n}\n\nTEST_F(BuilderTest, InvalidBlockSize)')

    method = (Path(__file__).parent / "op6xt-retrofit.inc").read_text()
    edit(cc, "bool DynamicPartitionControlAndroid::PreparePartitionsForUpdate(\n",
         method + "\n" + "bool DynamicPartitionControlAndroid::PreparePartitionsForUpdate(\n")
    edit(cc, """  target_slot_ = target_slot;
  if (required_size != nullptr) {
    *required_size = 0;
  }
""", """  target_slot_ = target_slot;
  if (required_size != nullptr) {
    *required_size = 0;
  }
  op6xt_fresh_target_ = false;
  op6xt_target_logical_.clear();
  if (IsOp6xtRecovery() &&
      !manifest.dynamic_partition_metadata().groups().empty()) {
    const bool full = !manifest.partial_update() &&
        std::none_of(manifest.partitions().begin(), manifest.partitions().end(),
                     [](const auto& p) { return p.has_old_partition_info(); });
    if (full)
      return PrepareOp6xtFullRetrofit(source_slot, target_slot, manifest, update);
    if (GetProperty("orangefox.op6xt.super_base", "") != "system") {
      LOG(ERROR) << "OP6xT: an incremental dynamic OTA requires a dynamic source";
      return false;
    }
  } else if (IsOp6xtRecovery()) {
    // When returning to a static ROM, the raw payload itself must replace
    // old liblp geometry on the target. Never erase geometry separately:
    // that could corrupt the static image or the active slot.
    if (source_slot > 1 || target_slot > 1 || source_slot == target_slot ||
        GetProperty("ro.boot.slot_suffix", "") != SlotSuffixForSlotNumber(source_slot))
      return false;
    const auto suffix = SlotSuffixForSlotNumber(target_slot);
    std::string dir;
    TEST_AND_RETURN_FALSE(GetDeviceDir(&dir));
    const auto path = base::FilePath(dir).Append("system" + suffix).value();
    auto fd = PartitionOpener().Open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
      return false;
    uint32_t magic = 0;
    bool has_geometry = false;
    for (const off_t offset : {4096, 8192}) {
      if (pread(fd.get(), &magic, sizeof(magic), offset) != static_cast<ssize_t>(sizeof(magic)))
        return false;
      has_geometry |= magic == LP_METADATA_GEOMETRY_MAGIC;
    }
    fd.reset();
    if (has_geometry) {
      if (manifest.partial_update() ||
          std::any_of(manifest.partitions().begin(), manifest.partitions().end(),
                      [](const auto& p) { return p.has_old_partition_info(); })) {
        LOG(ERROR) << "OP6xT: returning to a static layout requires a full OTA";
        return false;
      }
      bool has_system = false;
      bool has_vendor = false;
      bool geometry[2] = {};
      const uint64_t block_size = manifest.block_size();
      if (!block_size)
        return false;
      for (const auto& p : manifest.partitions()) {
        if (p.partition_name() == "vendor")
          has_vendor = p.new_partition_info().size() > 0;
        if (p.partition_name() != "system")
          continue;
        has_system = p.new_partition_info().size() >= 12288;
        for (const auto& op : p.operations()) {
          if (op.type() != InstallOperation::REPLACE &&
              op.type() != InstallOperation::REPLACE_BZ &&
              op.type() != InstallOperation::REPLACE_XZ &&
              op.type() != InstallOperation::ZERO)
            continue;
          for (const auto& e : op.dst_extents()) {
            for (size_t i = 0; i < 2; ++i) {
              const uint64_t first = (4096 + i * 4096) / block_size;
              const uint64_t last = (4096 + (i + 1) * 4096 - 1) / block_size;
              if (e.start_block() <= first &&
                  e.num_blocks() > last - e.start_block())
                geometry[i] = true;
            }
          }
        }
      }
      if (!has_system || !has_vendor || !geometry[0] || !geometry[1]) {
        LOG(ERROR) << "OP6xT: static OTA does not replace both super geometry copies";
        return false;
      }
      for (const std::string name : {"system", "vendor", "odm", "product", "system_ext"}) {
        if (!UnmapPartitionOnDeviceMapper(name + suffix))
          return false;
      }
      LOG(INFO) << "OP6xT: full raw OTA will restore static target " << suffix;
    }
  }
""")

    # A full migration has no dynamic source when booted from a static slot.
    # Route only declared logical target partitions through dm-linear.
    edit(cc, """  // When VABC is enabled, we can't get device path for dynamic partitions in
  // target slot.
  const auto& partition_name_suffix =
      partition_name + SlotSuffixForSlotNumber(slot);""", """  // When VABC is enabled, we can't get device path for dynamic partitions in
  // target slot.
  const auto& partition_name_suffix =
      partition_name + SlotSuffixForSlotNumber(slot);
  if (op6xt_fresh_target_ && slot == target_slot_ && slot != current_slot) {
    if (op6xt_target_logical_.count(partition_name)) {
      std::string mapped;
      if (!MapPartitionOnDeviceMapper(
              device_dir.Append(GetSuperPartitionName(slot)).value(),
              partition_name_suffix, slot, true, &mapped))
        return {};
      return {{.rw_device_path = mapped,
               .readonly_device_path = mapped,
               .is_dynamic = true}};
    }
    if (partition_name == "system" || partition_name == "vendor" ||
        partition_name == "odm")
      return {};
    auto raw = GetStaticDevicePath(device_dir, partition_name_suffix);
    if (!DeviceExists(raw))
      return {};
    return {{.rw_device_path = raw,
             .readonly_device_path = raw,
             .is_dynamic = false}};
  }""")
    edit(cc, """  bool slot_enables_dynamic_partitions =
      GetDynamicPartitionsFeatureFlag().IsEnabled();""", """  if (op6xt_fresh_target_ && slot == target_slot_) {
    partitions->assign(op6xt_target_logical_.begin(), op6xt_target_logical_.end());
    return true;
  }
  bool slot_enables_dynamic_partitions =
      GetDynamicPartitionsFeatureFlag().IsEnabled();""")
    edit(cc, """  if (dynamic_partition_list.empty() &&
      GetDynamicPartitionsFeatureFlag().IsEnabled()) {""", """  if (dynamic_partition_list.empty() &&
      (GetDynamicPartitionsFeatureFlag().IsEnabled() ||
       (op6xt_fresh_target_ && slot == target_slot_))) {""")
