"""Test the actual C++ OTA target selection without device I/O."""
from pathlib import Path
import tempfile,subprocess,sys
src=(Path(sys.argv[1])/"bootable/recovery/twrpRepacker.cpp").read_text()
a=src.index("bool twrpRepacker::Flash_Current_Twrp_For_Slots(")
b=src.index("\nbool twrpRepacker::Flash_Current_Twrp()",a)
method=src[a:b]
head=r'''
#include <cassert>
#include <string>
#include <cstdio>
static std::string running,called;
static bool backup;
namespace android { namespace base {
std::string GetProperty(const std::string&,const std::string&){return running;}
}}
struct DataManager {static int GetIntValue(const char*){return backup?1:0;}};
struct twrpRepacker {bool Flash_Current_Twrp_For_Slots(const std::string&);};
#define LOGERR(...) do {} while(0)
static bool Op6xtRepackRecovery(const std::string& mode,const std::string& source,bool b,const std::string& target){
    assert(mode=="current" && source.empty() && b==backup);
    assert(called.empty());called=target;return true;
}
'''
tail=r'''
int main(){
    twrpRepacker r;
    int cases=0;
    for (auto active: {"_a","_b"}) {
        running=active;
        const std::string other=running=="_a"?"_b":"_a";
        for (auto changed: {"","_a","_b","_a _b","_b _a","_a _a","_c"}) {
            for (auto flag: {false,true}) {
                backup=flag;called.clear();
                bool expected=changed==other || std::string(changed)=="_a _b" || std::string(changed)=="_b _a";
                assert(r.Flash_Current_Twrp_For_Slots(changed)==expected);
                assert(called==(expected?other:""));
                ++cases;
            }
        }
    }
    running="";called.clear();assert(!r.Flash_Current_Twrp_For_Slots("_a _b"));assert(called.empty());++cases;
    printf("NATIVE_OTA_INACTIVE_ONLY_PASS %d cases\n",cases);
}
'''
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"test.cpp";p.write_text(head+method+tail)
    exe=Path(d)/"test"
    subprocess.run(["g++","-std=c++17","-Wall","-Wextra","-Werror",str(p),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
