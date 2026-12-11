"""Exercise the actual staged GUI streaming reader with real child processes."""
from pathlib import Path
import subprocess, tempfile, select, shlex, sys

root=Path(sys.argv[1])
s=(root/"bootable/recovery/twrpRepacker.cpp").read_text()
a=s.index("static bool Op6xtRunRepack(")
b=s.index("\nstatic bool Op6xtRepackRecovery(",a)
body=s[a:b]
h=r'''
#include <cstdio>
#include <cstdlib>
#include <cerrno>
#include <cstdarg>
#include <cstring>
#include <string>
#include <unistd.h>
static FILE* __popen(const char* cmd,const char* mode) {
    if (strstr(cmd,"MOCK_POPEN_FAILURE")) { errno=EMFILE; return nullptr; }
    return popen(cmd,mode);
}
static int __pclose(FILE* fp) { return pclose(fp); }
static void gui_print(const char* fmt,...) {
    printf("UI: ");
    va_list ap;va_start(ap,fmt);vprintf(fmt,ap);va_end(ap);fflush(stdout);
}
#define LOGERR(...) do { printf("ERROR: "); printf(__VA_ARGS__); } while(0)
'''
tail=r'''
int main(int argc,char** argv) {
    if(argc!=2)return 2;
    const bool ok=Op6xtRunRepack(argv[1]);
    printf("RESULT %s\n",ok?"OK":"FAIL");
    return ok?0:1;
}
'''
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"test.cpp"
    p.write_text(h+body+tail)
    exe=Path(d)/"test"
    subprocess.run(["g++","-std=c++17","-Wall","-Wextra","-Werror",str(p),"-o",str(exe)],check=True)
    # First progress must be delivered while the child is still executing.
    with subprocess.Popen([str(exe),"printf 'OP6xT progress: Reading boot\\n'; sleep 1; printf 'OP6xT: recovery installed on _a\\n'"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as proc:
        assert select.select([proc.stdout],[],[],0.8)[0],"no live message"
        first=proc.stdout.readline()
        assert first=="UI: - Reading boot\n",first
        assert proc.poll() is None,"child already completed"
        rest=proc.communicate(timeout=5)[0]
        assert proc.returncode==0 and "RESULT OK" in rest,rest
    cases=1
    def check(cmd,ok,contains=(),absent=()):
        global cases
        r=subprocess.run([str(exe),"sh -c "+shlex.quote(cmd)],capture_output=True,text=True,timeout=5)
        assert (r.returncode==0)==ok,(r.returncode,r.stdout,r.stderr)
        assert all(t in r.stdout for t in contains),r.stdout
        assert all(t not in r.stdout for t in absent),r.stdout
        cases+=1
    long="X"*350
    check("printf 'OP6xT progress: "+long+"\\n'; printf 'diagnostic only\\n' >&2; printf 'OP6xT: recovery installed on _a'",True,
          ("UI: - "+long,"diagnostic only","UI: - recovery installed on _a","RESULT OK"),("UI: diagnostic only",))
    check("printf 'OP6xT progress: Compressing\\r\\n'; printf 'OP6xT: recovery installed on _a\\n'; exit 42",False,
          ("UI: - Compressing\n","RESULT FAIL"),("UI: - recovery installed",))
    check("printf 'OP6xT: skipping incompatible inactive slot _b\\n'; printf 'OP6xT: recovery installed on _a\\n'",True,("UI: - skipping incompatible inactive slot _b","RESULT OK"))
    check("printf 'OP6xT progress: Writing boot\\n'; exit 0",False,("result missing","RESULT FAIL"))
    check("printf 'OP6xT: write failed\\n' >&2; exit 1",False,("UI: - write failed","RESULT FAIL"))
    check("MOCK_POPEN_FAILURE",False,("cannot start recovery repacker","RESULT FAIL"))
    print("GUI_REPACK_LIVE_PROGRESS_PASS",cases,"cases")
