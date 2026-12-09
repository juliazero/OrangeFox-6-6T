from pathlib import Path
import sys
root=Path(sys.argv[1])/"bootable/recovery"
p=root/"twrpinstall/adb_install.cpp"
s=p.read_text()
a="  signal(SIGPIPE, SIG_DFL);"
b="  // Keep the process-wide SIGPIPE policy established at recovery startup."
if b not in s:
 assert s.count(a)==1
 p.write_text(s.replace(a,b,1))
p=root/"openrecoveryscript.cpp"
s=p.read_text()
start=s.index('} else if (strcmp(command, "sideload") == 0) {')
end=s.index('} else if (strcmp(command, "fixperms")',start)
section=s[start:end]
a='''				int wipe_cache = 0;
				string result;
				// pid_t sideload_child_pid;
'''
b='''				// twrp_sideload owns package installation and minadbd cleanup.
'''
c='''				} else if (TWinstall_zip(FUSE_SIDELOAD_HOST_PATHNAME, &wipe_cache) == 0) {
					if (wipe_cache)
						PartitionManager.Wipe_By_Path("/cache");
				} else {
					ret_val = 1; // failure
				}'''
d='''				}'''
if b not in section:
 assert section.count(a)==1 and section.count(c)==1
 section=section.replace(a,b,1).replace(c,d,1)
 i=section.index('				pid_t sideload_child_pid = GetMiniAdbdPid();')
 j=section.index('				property_set("ctl.start", "adbd");',i)
 section=section[:i]+section[j:]
 p.write_text(s[:start]+section+s[end:])
assert "TWinstall_zip(" not in section and "waitpid(" not in section
# Preserve the legacy transform ledger for the next source replay.
import hashlib,json
marker=root/".op6xt-legacy-pie-stage.json"
state=json.loads(marker.read_text())
key="bootable/recovery/openrecoveryscript.cpp"
digest=hashlib.sha256(p.read_bytes()).hexdigest()
if state[key]!=digest:
 assert state[key]=="19f4ca1851142c29800232013586e0f75833c58ac94409440e4b6ae8f6bca871"
 state[key]=digest
 marker.write_text(json.dumps(state,indent=2,sort_keys=True)+"\n")
print("V121_SIDELOAD_CLEANUP_STAGE_PASS")