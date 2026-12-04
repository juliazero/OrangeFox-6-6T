from pathlib import Path
import hashlib,json,sys
root=Path(sys.argv[1])
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
for rel,d in state.items():
    assert sha((root/rel).read_text())==d,rel
updates={}
def replace(rel,old,new):
    s=updates.get(rel,(root/rel).read_text())
    assert s.count(old)==1,(rel,old,s.count(old))
    updates[rel]=s.replace(old,new,1)
r='bootable/recovery/'
replace(r+'orscmd/orscmd.h','[ORSCMD_STATUS=',r'\036ORSCMD_STATUS=')
replace(r+'gui/gui.cpp',r'fprintf(orsout, "\n" ORS_STATUS_PREFIX "%d]\n", status ? 1 : 0);',r'fprintf(orsout, ORS_STATUS_PREFIX "%d]\n", status ? 1 : 0);')
replace(r+'orscmd/orscmd.cpp',r'''    while (getline(&line, &capacity, output) >= 0) {
        if (strcmp(line, ORS_STATUS_PREFIX "0]\n") == 0 ||
            strcmp(line, ORS_STATUS_PREFIX "1]\n") == 0) {
            got_status = true;
            status = line[strlen(ORS_STATUS_PREFIX)] == '0' ? 0 : 1;
        } else {
            fputs(line, stdout);
            fflush(stdout);
        }
    }''',r'''    while (getline(&line, &capacity, output) >= 0) {
        // The last record is framed with ASCII RS. Preserve stdout byte-for-byte,
        // including getval output and a final non-newline-terminated message.
        got_status = false;
        char* record = strrchr(line, '\036');
        if (record && (strcmp(record, ORS_STATUS_PREFIX "0]\n") == 0 ||
                       strcmp(record, ORS_STATUS_PREFIX "1]\n") == 0)) {
            got_status = true;
            status = record[strlen(ORS_STATUS_PREFIX)] == '0' ? 0 : 1;
            *record = '\0';
        }
        fputs(line, stdout);
        fflush(stdout);
    }''')
replace(r+'orscmd/orscmd.cpp',r'''	sprintf(command, "%s", argv[1]);
	for (index = 2; index < argc; index++) {
		sprintf(command, "%s %s", command, argv[index]);
	}''',r'''    size_t used = 0;
    for (index = 1; index < argc; ++index) {
        size_t len = strlen(argv[index]);
        size_t sep = index == 1 ? 0 : 1;
        // Reserve two bytes for the recovery-side newline and NUL.
        if (len + sep > sizeof(command) - 2 - used) {
            fprintf(stderr, "OrangeFox command is too long.\n");
            return 1;
        }
        if (sep) command[used++] = ' ';
        memcpy(command + used, argv[index], len);
        used += len;
    }''')
for rel,s in updates.items():
    (root/rel).write_text(s)
    state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('ORS record framing and bounded command assembly patched')
