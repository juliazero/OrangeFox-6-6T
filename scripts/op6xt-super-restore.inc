// Retrofit super is a slot-specific group of complete physical images.
// Keep validation and exclusive access separate from the generic image writer.
namespace {
struct Op6xtSuperImage {
    std::string name, path, digest;
    uint64_t size = 0;
    android::base::unique_fd source, target;
};

bool Op6xtSuperHash(int fd, uint64_t size, std::string* hex) {
    if (lseek64(fd, 0, SEEK_SET) != 0) return false;
    SHA256_CTX ctx;
    if (!SHA256_Init(&ctx)) return false;
    std::vector<unsigned char> buffer(1024 * 1024);
    while (size) {
        size_t count = std::min<uint64_t>(size, buffer.size());
        if (!android::base::ReadFully(fd, buffer.data(), count) ||
            !SHA256_Update(&ctx, buffer.data(), count)) return false;
        size -= count;
    }
    unsigned char digest[SHA256_DIGEST_LENGTH];
    if (!SHA256_Final(digest, &ctx)) return false;
    static constexpr char digits[] = "0123456789abcdef";
    hex->clear();
    for (unsigned char c : digest) {
        hex->push_back(digits[c >> 4]);
        hex->push_back(digits[c & 15]);
    }
    return lseek64(fd, 0, SEEK_SET) == 0;
}

bool Op6xtSuperReadDigest(const std::string& path, const std::string& filename,
                         std::string* digest) {
    const std::string sidecar = path + ".sha2";
    struct stat st{};
    if (lstat(sidecar.c_str(), &st) || !S_ISREG(st.st_mode) ||
        st.st_size < 66 || st.st_size > 128) return false;
    std::string text;
    if (!android::base::ReadFileToString(sidecar, &text)) return false;
    if (!text.empty() && text.back() == '\n') text.pop_back();
    if (text.size() != 66 + filename.size() ||
        text.substr(64) != "  " + filename) return false;
    *digest = text.substr(0, 64);
    return digest->find_first_not_of("0123456789abcdef") == std::string::npos;
}
}

bool TWPartitionManager::Get_Retrofit_Super_Images(
        const std::string& folder, std::vector<std::string>* names) {
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    if ((slot != "_a" && slot != "_b") || Get_Active_Slot_Suffix() != slot ||
        Get_Super_Partition() != "/dev/block/by-name/system" + slot ||
        TWFunc::Fox_Property_Get("ro.virtual_ab.enabled") == "true")
        return false;

    names->clear();
    for (const std::string name : {"system", "vendor", "odm"}) {
        const std::string path = name == "system" ? "/super" + slot : "/super_" + name + slot;
        TWPartition* part = Find_Partition_By_Path(path);
        if (!part || part->Backup_Path != path || !part->Is_Present ||
            part->Actual_Block_Device != "/dev/block/by-name/" + name + slot ||
            !part->Backup_Size) return false;
        const std::string filename = part->Backup_Name + ".emmc.win";
        const std::string source = folder + "/" + filename;
        struct stat st{};
        std::string digest;
        if (lstat(source.c_str(), &st) || !S_ISREG(st.st_mode) ||
            static_cast<uint64_t>(st.st_size) != part->Backup_Size ||
            !Op6xtSuperReadDigest(source, filename, &digest)) return false;
        names->push_back(filename);
    }
    return true;
}

bool TWPartitionManager::Restore_Retrofit_Super(const std::string& folder) {
    const std::string slot = TWFunc::Fox_Property_Get("ro.boot.slot_suffix");
    const auto fail = [](const char* reason) {
        LOGERR("OP6xT Super restore: %s\n", reason);
        return false;
    };
    std::vector<std::string> files;
    if (!Get_Retrofit_Super_Images(folder, &files))
        return fail("Incomplete, wrong-slot or invalid backup; all three SHA-256 files are required.");

    std::vector<Op6xtSuperImage> images;
    std::vector<dev_t> ids;
    uint64_t total = 0;
    const std::vector<std::string> physical = {"system", "vendor", "odm"};
    for (size_t i = 0; i < physical.size(); ++i) {
        Op6xtSuperImage image;
        image.name = physical[i] + slot;
        image.path = "/dev/block/by-name/" + image.name;
        const std::string source = folder + "/" + files[i];
        struct stat st{}, dst{};
        if (stat(image.path.c_str(), &dst) || !S_ISBLK(dst.st_mode) ||
            std::find(ids.begin(), ids.end(), dst.st_rdev) != ids.end())
            return fail("Unexpected physical partition.");
        ids.push_back(dst.st_rdev);
        image.source.reset(open(source.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW));
        if (image.source.get() < 0 || fstat(image.source, &st) ||
            !S_ISREG(st.st_mode) || st.st_size <= 0 ||
            !Op6xtSuperReadDigest(source, files[i], &image.digest))
            return fail("Cannot open verified backup file.");
        android::base::unique_fd dev(open(image.path.c_str(), O_RDONLY | O_CLOEXEC));
        if (dev.get() < 0 || ioctl(dev.get(), BLKGETSIZE64, &image.size) ||
            image.size != static_cast<uint64_t>(st.st_size))
            return fail("Physical partition size differs from backup.");
        std::string hash;
        gui_print("Verifying %s...\n", image.name.c_str());
        if (!Op6xtSuperHash(image.source.get(), image.size, &hash) || hash != image.digest)
            return fail("Backup SHA-256 mismatch; nothing was written.");
        total += image.size;
        images.push_back(std::move(image));
    }
    // Parse the actual backed-up metadata, not the current ROM's layout.
    auto metadata = android::fs_mgr::ReadMetadata(
        "/proc/self/fd/" + std::to_string(images[0].source.get()), slot == "_a" ? 0 : 1);
    if (!metadata || metadata->block_devices.size() != images.size() ||
        metadata->geometry.metadata_slot_count != 2 ||
        (metadata->header.flags & LP_HEADER_FLAG_VIRTUAL_AB_DEVICE) ||
        android::fs_mgr::GetBlockDevicePartitionName(metadata->block_devices[0]) != images[0].name)
        return fail("Invalid or incompatible retrofit metadata.");
    std::vector<std::string> seen;
    for (const auto& dev : metadata->block_devices) {
        const auto name = android::fs_mgr::GetBlockDevicePartitionName(dev);
        const auto it = std::find_if(images.begin(), images.end(),
            [&](const Op6xtSuperImage& image) { return image.name == name; });
        if (it == images.end() || std::find(seen.begin(), seen.end(), name) != seen.end() ||
            !dev.size || dev.size > it->size || dev.first_logical_sector > dev.size / LP_SECTOR_SIZE)
            return fail("Backup metadata points outside the selected slot.");
        seen.push_back(name);
    }
    for (const auto& extent : metadata->extents) {
        if (extent.target_type == LP_TARGET_TYPE_ZERO) continue;
        if (extent.target_type != LP_TARGET_TYPE_LINEAR ||
            extent.target_source >= metadata->block_devices.size())
            return fail("Unsupported logical extent.");
        const auto& dev = metadata->block_devices[extent.target_source];
        const uint64_t limit = dev.size / LP_SECTOR_SIZE;
        if (extent.target_data < dev.first_logical_sector ||
            extent.target_data > limit || extent.num_sectors > limit - extent.target_data)
            return fail("Logical extent outside physical partition.");
    }

    // Nothing has been written so far. The physical block devices must be
    // unmounted and exclusively claimed as a complete group before any write.
#ifndef TW_EXCLUDE_APEX
    twrpApex apex;
    apex.Unmount();
#endif
    for (auto* part : Partitions) {
        if (part->Is_Super && part->Is_Mounted() &&
            (!part->UnMount(false) || part->Is_Mounted()))
            return fail("Unable to unmount a logical partition.");
    }
    // Mark this recovery session stale before removing its logical mappings.
    if (!TWFunc::Fox_Property_Set("orangefox.op6xt.super_reboot_required", "1"))
        return fail("Unable to mark the session for reboot.");
    if (!Unmap_Super_Devices())
        return fail("Unable to remove logical mappings; reboot recovery.");
    sync();
    for (size_t i = 0; i < images.size(); ++i) {
        auto& image = images[i];
        image.target.reset(open(image.path.c_str(), O_RDWR | O_EXCL | O_CLOEXEC));
        struct stat st{};
        uint64_t size = 0;
        if (image.target.get() < 0 || fstat(image.target, &st) ||
            !S_ISBLK(st.st_mode) || st.st_rdev != ids[i] ||
            ioctl(image.target.get(), BLKGETSIZE64, &size) || size != image.size)
            return fail("Cannot exclusively claim all backing devices; reboot recovery.");
    }

    // Write the metadata-bearing system partition last. The operation is not
    // atomic: an interrupted restore must be retried from recovery.
    uint64_t completed = 0;
    std::vector<unsigned char> buffer(1024 * 1024);
    DataManager::SetProgress(0.0);
    for (const size_t index : {1u, 2u, 0u}) {
        auto& image = images[index];
        gui_print("Restoring %s...\n", image.name.c_str());
        uint64_t remaining = image.size;
        while (remaining) {
            const size_t count = std::min<uint64_t>(remaining, buffer.size());
            if (!android::base::ReadFully(image.source.get(), buffer.data(), count) ||
                !android::base::WriteFully(image.target.get(), buffer.data(), count))
                return fail("Write interrupted. Do not boot Android; reboot recovery and retry.");
            remaining -= count;
            completed += count;
            DataManager::SetProgress(static_cast<float>(completed) / total);
        }
        std::string hash;
        if (fsync(image.target.get()) ||
            !Op6xtSuperHash(image.target.get(), image.size, &hash) || hash != image.digest)
            return fail("Readback mismatch. Do not boot Android; reboot recovery and retry.");
        gui_print("Verified %s.\n", image.name.c_str());
    }
    sync();
    gui_print("Super restore complete. Reboot recovery before any further operation.\n");
    return true;
}
