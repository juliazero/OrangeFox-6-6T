"""Integrate the verified legacy candidate in a unified source checkout.
No device writes. Do not copy diagnostic partition restrictions into release builds.
"""
from pathlib import Path
import hashlib,json,subprocess,sys
root=Path(sys.argv[1]).resolve();recipe=Path(__file__).parent/'legacy-pie'
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
def run(name): subprocess.run([sys.executable,str(recipe/name),str(root)],check=True)
def verify():
 state=json.loads(marker.read_text())
 for rel,h in state.items():
  if sha((root/rel).read_text())!=h:raise SystemExit(f'Staged source changed: {rel}')
 return state
if not marker.exists():
 run('prepare.py')
 for name in ('prepare-data-fs.py','prepare-pattern-grid.py','prepare-password-ui.py','prepare-restore-digest.py','prepare-raw-reporting.py','prepare-ors-status.py','prepare-ors-framing.py'):
  run(name)
verify()
run('prepare-r-legacy-sp.py')
state=verify();updates={}
def change(rel,old,new,optional=False):
 s=updates.get(rel,(root/rel).read_text())
 if new and new in s:return
 if old not in s:
  if optional or new in s:return
  raise SystemExit(f'Unexpected source: {rel}: {old[:80]}')
 if s.count(old)!=1:raise SystemExit(f'Ambiguous source: {rel}')
 updates[rel]=s.replace(old,new,1)
# The test tree may have these exact restrictions. Remove only those blocks.
change('bootable/recovery/partitionmanager.cpp','''    if (TWFunc::Fox_Property_Get("orangefox.op6xt.pie_rw_test") == "1") {
        LOGINFO("OP6xT test: preserving block-device protection\\n");
        return;
    }
''','',True)
change('bootable/recovery/partition.cpp','''    if (TWFunc::Fox_Property_Get("orangefox.op6xt.pie_rw_test") == "1" && Mount_Point != "/data") {
        Mount_Read_Only = true;
        if (Current_File_System != "ext4" && Current_File_System != "erofs") return false;
        const char* opts = Current_File_System == "ext4" ? "noload" : nullptr;
        return mount(Actual_Block_Device.c_str(), Mount_Point.c_str(),
                     Current_File_System.c_str(), MS_RDONLY | MS_NOATIME, opts) == 0;
    }
''','',True)
if 'restore <backupname-or-path> [SDCRBAEMU]' not in (root/'bootable/recovery/orscmd/orscmd.cpp').read_text():
 change('bootable/recovery/orscmd/orscmd.cpp','printf("  restore <SDCRBAEM> [backupname]\\n");','printf("  restore <backupname-or-path> [SDCRBAEM]\\n");')
for rel in ('bootable/recovery/partition.cpp','bootable/recovery/partitionmanager.cpp'):
 if 'orangefox.op6xt.pie_rw_test' in updates.get(rel,(root/rel).read_text()):raise SystemExit('Diagnostic guard still present')
for rel,s in updates.items():
 (root/rel).write_text(s,encoding='utf-8',newline='\n');state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('Production candidate source stage:', *updates,sep='\n  ')
