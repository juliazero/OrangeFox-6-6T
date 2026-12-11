"""Build the portable static ARM64 fast LZMA helper from the AOSP 7-Zip SDK."""
from pathlib import Path
import subprocess,sys,tempfile
def build(aosp,output):
    aosp=Path(aosp).resolve();output=Path(output).resolve()
    src=Path(__file__).with_name("op6xt-fast-lzma.c").resolve()
    sdk=aosp/"external/lzma/C"
    clang=aosp/"prebuilts/clang/host/linux-x86/clang-r416183b/bin/clang"
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        # The three SDK translation units only need the standard memory primitives.
        inc=Path(d)/"string.h"
        inc.write_text("#include <stddef.h>\nvoid *memcpy(void *,const void *,size_t);\nvoid *memmove(void *,const void *,size_t);\nvoid *memset(void *,int,size_t);\n")
        subprocess.run([str(clang),"--target=aarch64-linux-android21","-O3","-D_7ZIP_ST",
            "-ffreestanding","-fno-builtin","-fno-stack-protector","-fno-unwind-tables",
            "-fno-asynchronous-unwind-tables","-nostdlib","-static","-fuse-ld=lld",
            "-Wl,--build-id=none,-e,_start,-s","-I"+d,"-I"+str(sdk),
            str(src),*[str(sdk/n) for n in ("LzmaEnc.c","LzFind.c","CpuArch.c")],"-o",str(output)],check=True)
    output.chmod(0o755)
if __name__=="__main__":
    build(sys.argv[1],sys.argv[2])
