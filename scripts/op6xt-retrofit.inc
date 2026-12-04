bool DynamicPartitionControlAndroid::PrepareOp6xtFullRetrofit(
    uint32_t source_slot, uint32_t target_slot,
    const DeltaArchiveManifest& manifest, bool update) {
  if (source_slot > 1 || target_slot > 1 || source_slot == target_slot ||
      GetVirtualAbFeatureFlag().IsEnabled() ||
      manifest.dynamic_partition_metadata().snapshot_enabled())
    return false;
  const auto source_suffix = SlotSuffixForSlotNumber(source_slot);
  const auto suffix = SlotSuffixForSlotNumber(target_slot);
  if (GetProperty("ro.boot.slot_suffix", "") != source_suffix)
    return false;
  const auto source_base = GetProperty("orangefox.op6xt.super_base", "");
  if (!source_base.empty() && source_base != "system")
    return false;
  const auto& groups = manifest.dynamic_partition_metadata().groups();
  if (groups.size() != 1 || groups.Get(0).name() != "oneplus_dynamic_partitions") {
    LOG(ERROR) << "OP6xT: unsupported retrofit group layout";
    return false;
  }
  const auto& group = groups.Get(0);
  const std::set<std::string> allowed = {"system", "vendor", "odm", "product", "system_ext"};
  const std::set<std::string> backing = {"system", "vendor", "odm"};
  std::set<std::string> logical;
  for (const auto& name : group.partition_names()) {
    if (!allowed.count(name) || !logical.insert(name).second)
      return false;
  }
  if (!logical.count("system") || !logical.count("vendor") || !group.size())
    return false;
  std::string device_dir_str;
  TEST_AND_RETURN_FALSE(GetDeviceDir(&device_dir_str));
  const base::FilePath device_dir(device_dir_str);
  PartitionOpener opener;
  std::set<std::string> seen;
  for (const auto& p : manifest.partitions()) {
    const auto& name = p.partition_name();
    const uint64_t size = p.new_partition_info().size();
    if (name.empty() || name.find_first_not_of(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_") != std::string::npos ||
        !seen.insert(name).second || !size || p.has_old_partition_info())
      return false;
    for (const auto& op : p.operations()) {
      if (op.src_extents_size() != 0)
        return false;
    }
    if (logical.count(name))
      continue;
    if (backing.count(name))
      return false;
    android::fs_mgr::BlockDeviceInfo info;
    if (!opener.GetInfo(device_dir.Append(name + suffix).value(), &info) ||
        size > info.size) {
      LOG(ERROR) << "OP6xT: raw target is missing or too small: " << name;
      return false;
    }
  }
  for (const auto& name : logical) {
    if (!seen.count(name))
      return false;
  }

  // Match OP6/6T reference super_empty geometry, with live sizes.
  // Verify that source and target names refer to six distinct block devices.
  std::set<dev_t> physical;
  std::vector<android::fs_mgr::BlockDeviceInfo> devices;
  for (const std::string name : {"system", "odm", "vendor"}) {
    const auto target = device_dir.Append(name + suffix).value();
    const auto source = device_dir.Append(name + source_suffix).value();
    for (const auto& path : {source, target}) {
      struct stat st {};
      if (stat(path.c_str(), &st) != 0 || !S_ISBLK(st.st_mode) ||
          !physical.insert(st.st_rdev).second)
        return false;
    }
    android::fs_mgr::BlockDeviceInfo info;
    if (!opener.GetInfo(target, &info) || info.alignment_offset != 0 ||
        info.logical_block_size != 4096)
      return false;
    info.partition_name = name + suffix;
    info.alignment = android::fs_mgr::kDefaultPartitionAlignment;
    devices.push_back(info);
  }
  // On an existing dynamic ROM, refuse a source table which could refer
  // to the target slot's physical partitions. A normal retrofit layout is
  // physically disjoint between slots.
  if (source_base == "system") {
    auto source_metadata = android::fs_mgr::ReadMetadata(
        device_dir.Append("system" + source_suffix).value(), source_slot);
    if (!source_metadata)
      return false;
    for (const auto& dev : source_metadata->block_devices) {
      const auto name = android::fs_mgr::GetBlockDevicePartitionName(dev);
      if (name != "system" + source_suffix &&
          name != "vendor" + source_suffix &&
          name != "odm" + source_suffix) {
        LOG(ERROR) << "OP6xT: source metadata references unexpected device " << name;
        return false;
      }
    }
  }
  for (const auto& name : seen) {
    if (logical.count(name))
      continue;
    for (const auto& slot_suffix : {source_suffix, suffix}) {
      const auto path = device_dir.Append(name + slot_suffix).value();
      struct stat st {};
      if (stat(path.c_str(), &st) != 0 || !S_ISBLK(st.st_mode) ||
          !physical.insert(st.st_rdev).second)
        return false;
    }
  }
  const auto super_name = "system" + suffix;
  const auto super_path = device_dir.Append(super_name).value();
  auto builder = MetadataBuilder::New(devices, super_name, 65536, 2);
  if (!builder || group.size() > builder->AllocatableSpace() ||
      !builder->AddGroup(group.name() + suffix, group.size()))
    return false;
  for (const auto& name : group.partition_names()) {
    const auto it = std::find_if(manifest.partitions().begin(),
                                manifest.partitions().end(),
                                [&](const auto& p) { return p.partition_name() == name; });
    const auto size = it->new_partition_info().size();
    auto* partition = builder->AddPartition(
        name + suffix, group.name() + suffix, LP_PARTITION_ATTR_READONLY);
    if (!partition || !builder->ResizePartition(partition, size) ||
        partition->size() != size) {
      LOG(ERROR) << "OP6xT: cannot allocate logical partition " << name;
      return false;
    }
  }
  auto metadata = builder->Export();
  if (!metadata)
    return false;
  // A resumed OTA must retain the exact extents used before interruption.
  const auto matches = [&]() {
    auto existing = android::fs_mgr::ReadMetadata(super_path, target_slot);
    if (!existing)
      return false;
    const auto same = [](const auto& a, const auto& b) {
      return a.size() == b.size() &&
             (a.empty() || std::memcmp(a.data(), b.data(),
                                      a.size() * sizeof(a.front())) == 0);
    };
    return existing->geometry.metadata_max_size == metadata->geometry.metadata_max_size &&
           existing->geometry.metadata_slot_count == metadata->geometry.metadata_slot_count &&
           existing->geometry.logical_block_size == metadata->geometry.logical_block_size &&
           same(existing->partitions, metadata->partitions) &&
           same(existing->extents, metadata->extents) &&
           same(existing->groups, metadata->groups) &&
           same(existing->block_devices, metadata->block_devices);
  };
  for (const auto& name : allowed) {
    if (!UnmapPartitionOnDeviceMapper(name + suffix))
      return false;
  }
  if (update) {
    LOG(INFO) << "OP6xT: initializing retrofit metadata on " << super_path;
    if (!android::fs_mgr::FlashPartitionTable(super_path, *metadata))
      return false;
  }
  if (!matches()) {
    LOG(ERROR) << "OP6xT: target retrofit metadata differs from planned layout";
    return false;
  }
  op6xt_target_logical_ = std::move(logical);
  op6xt_fresh_target_ = true;
  is_target_dynamic_ = true;
  target_supports_snapshot_ = false;
  dynamic_partition_list_[target_slot].clear();
  LOG(INFO) << "OP6xT: prepared dynamic target " << suffix
            << " without modifying source slot " << source_suffix;
  return true;
}
