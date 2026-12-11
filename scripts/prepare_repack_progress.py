from pathlib import Path
import sys
p=Path(sys.argv[1])/"bootable/recovery/twrpRepacker.cpp"
s=p.read_text()
def replace(a,b):
 global s
 if b and b in s:return
 if not b and a not in s:return
 assert s.count(a)==1,(a[:100],s.count(a))
 s=s.replace(a,b,1)
replace('#include <string>\n','''#include <string>
#include <cstdio>
#include <cstdlib>
#include <cerrno>

extern "C" {
#include "libcrecovery/common.h"
}
''')
replace('static bool Op6xtRepackRecovery(const std::string& mode,','''// Consume the shared repacker protocol as it arrives, not after pclose.
// Keep verbose magiskboot/cpio diagnostics in recovery.log.
static bool Op6xtRunRepack(const std::string& command) {
    FILE* stream = __popen((command + " 2>&1").c_str(), "r");
    if (!stream) {
        LOGERR("OP6xT: cannot start recovery repacker\\n");
        return false;
    }
    const std::string progress = "OP6xT progress: ";
    const std::string status_prefix = "OP6xT: ";
    const std::string success = "OP6xT: recovery installed on ";
    char* buffer = nullptr;
    size_t capacity = 0;
    std::string completed;
    bool read_ok = true;
    while (true) {
        errno = 0;
        const ssize_t len = getline(&buffer, &capacity, stream);
        if (len < 0) {
            if (ferror(stream) && errno == EINTR) {
                clearerr(stream);
                continue;
            }
            read_ok = feof(stream) && !ferror(stream);
            break;
        }
        std::string line(buffer, static_cast<size_t>(len));
        if (!line.empty() && line.back() == '\\n') line.pop_back();
        if (!line.empty() && line.back() == '\\r') line.pop_back();
        if (line.compare(0, progress.size(), progress) == 0) {
            gui_print("- %s\\n", line.c_str() + progress.size());
        } else if (line.compare(0, success.size(), success) == 0) {
            // Do not display final success until the child exit status is known.
            completed = line.substr(status_prefix.size());
            printf("%s\\n", line.c_str());
        } else if (line.compare(0, status_prefix.size(), status_prefix) == 0) {
            gui_print("- %s\\n", line.c_str() + status_prefix.size());
        } else {
            printf("%s\\n", line.c_str());
        }
        fflush(stdout);
    }
    free(buffer);
    const int status = __pclose(stream);
    if (!read_ok || status != 0 || completed.empty()) {
        LOGERR("OP6xT: repacker failed (status %d, output %s, result %s); see recovery.log\\n",
               status, read_ok ? "complete" : "incomplete", completed.empty() ? "missing" : "present");
        return false;
    }
    gui_print("- %s\\n", completed.c_str());
    return true;
}

static bool Op6xtRepackRecovery(const std::string& mode,''')
replace('''    std::string output;
    const int status = TWFunc::Exec_Cmd(command, output, true);
    if (!output.empty())
        gui_print("%s", output.c_str());
    if (status != 0) {''','''    if (!Op6xtRunRepack(command)) {''')
replace('    gui_print("OrangeFox boot images verified and installed.\\n");\n','')
p.write_text(s,newline="\n")
print("OP6XT_REPACK_PROGRESS_STAGE_PASS")
