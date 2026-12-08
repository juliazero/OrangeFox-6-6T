"""Probe fscrypt policy with the actual directory fd, independent of /data mount."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'system/vold/fscryptpolicyget.cpp'
s=p.read_text()
old='#include "fscrypt_policy.h"'
new='''#include <errno.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include "fscrypt_policy.h"'''
anchor='int main(int argc, char *argv[]) {'
probe='''// OP6xT: use the target filesystem, not the global /data keyring probe.
static int print_policy_version(const char* path) {
    const int fd = open(path, O_DIRECTORY | O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return 1;
    struct fscrypt_get_policy_ex_arg arg = {};
    arg.policy_size = sizeof(arg.policy);
    int rc = ioctl(fd, FS_IOC_GET_ENCRYPTION_POLICY_EX, &arg);
    if (rc != 0 && (errno == ENOTTY || errno == EOPNOTSUPP)) {
        // Old kernels expose only the v1 ioctl. No key operation is performed.
        memset(&arg, 0, sizeof(arg));
        rc = ioctl(fd, FS_IOC_GET_ENCRYPTION_POLICY, &arg.policy.v1);
        if (rc == 0) arg.policy_size = sizeof(arg.policy.v1);
    }
    close(fd);
    if (rc != 0) return 1;
    if (arg.policy.version == FSCRYPT_POLICY_V1 &&
        arg.policy_size == sizeof(arg.policy.v1)) puts("v1");
    else if (arg.policy.version == FSCRYPT_POLICY_V2 &&
             arg.policy_size == sizeof(arg.policy.v2)) puts("v2");
    else return 1;
    return 0;
}

int main(int argc, char *argv[]) {
    if (argc == 3 && strcmp(argv[1], "--version-only") == 0)
        return print_policy_version(argv[2]);'''
if probe not in s:
    assert s.count(old)==1 and s.count(anchor)==1
    s=s.replace(old,new,1).replace(anchor,probe,1)
    p.write_text(s,encoding='utf-8',newline='\n')
print('FBE policy ioctl probe staged')

# Incremental builds must relink the new binary into recovery, not just system.
mk=Path(sys.argv[1])/'bootable/recovery/prebuilt/Android.mk'
t=mk.read_text()
old='LOCAL_ADDITIONAL_DEPENDENCIES += $(TARGET_OUT_EXECUTABLES)/keystore2'
combined=old+' $(TARGET_OUT_EXECUTABLES)/fscryptpolicyget'
new=old+'\nLOCAL_ADDITIONAL_DEPENDENCIES += $(TARGET_OUT_EXECUTABLES)/fscryptpolicyget'
# Normalize the first candidate and remove any duplicated old dependency.
t=t.replace(old+'\n'+combined,new).replace(combined,new)
if new not in t:
    assert t.count(old)==1
    t=t.replace(old,new,1)
if t != mk.read_text():
    mk.write_text(t,encoding='utf-8',newline='\n')
