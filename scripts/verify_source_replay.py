"""Replay the source transforms from upstream Git objects without modifying the build tree."""
from pathlib import Path
import tempfile, subprocess, sys, json, hashlib
root=Path(sys.argv[1]).resolve()
recipe=Path(__file__).resolve().parent
projects=('bootable/recovery','system/core','system/vold','system/security','system/update_engine','vendor/recovery','device/qcom/twrp-common')
extras={'bootable/recovery':['gui/progressbar.cpp','gui/theme/common/languages/en.xml','gui/theme/common/languages/pl_PL.xml','gui/theme/portrait_hdpi/themes/styles/Dark.xml','minuitwrp/graphics_utils.cpp','minuitwrp/truetype.cpp'],
        'system/security':['keystore2/Android.bp'], 'system/vold':['fscryptpolicyget.cpp']}
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
tracked=json.loads(marker.read_text())
def git(project,*args):
    return subprocess.check_output(['git','-C',str(root/project),*args])
with tempfile.TemporaryDirectory(prefix='op6xt-source-replay-') as tmp:
    target=Path(tmp)
    files=set()
    for project in projects:
        names=set(git(project,'diff','--name-only','HEAD','--').decode().splitlines())
        names.update(extras.get(project,[]))
        names.update(p[len(project)+1:] for p in tracked if p.startswith(project+'/'))
        for name in sorted(names):
            p=target/project/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(git(project,'show','HEAD:'+name))
            files.add(project+'/'+name)
        print(project,git(project,'rev-parse','HEAD').decode().strip(),len(names),flush=True)
    # Runtime install requires only the actual device executable inputs.
    import shutil
    device=target/'device/oneplus/fajita'
    (device/'recovery/root/system/bin').mkdir(parents=True)
    (device/'recovery/root/system/etc').mkdir(parents=True)
    for name in ('qseecomd','android.hardware.keymaster@3.0-service-qti','android.hardware.keymaster@4.0-service-qti','android.hardware.gatekeeper@1.0-service-qti'):
        shutil.copyfile(recipe.parent/'recovery/root/system/bin'/name,device/'recovery/root/system/bin'/name)
    def stage():
        subprocess.run([sys.executable,str(recipe/"prepare_shared_gutters.py"),str(target),"--restore"],check=True)
        for name,args in (
            ('prepare_unified.py',[]),
            ('prepare_repack_progress.py',[]),
            ('prepare_cpu_rendering.py',[]),
            ('prepare_rom_identity.py',[]),
            ('prepare_legacy_runtime.py',[]),
            ('install_legacy_runtime.py',[str(device)]),
            ('prepare_root_addons.py',[]),
            ('prepare_super_backup.py',[]),
            ('prepare_rom_version.py',[]),
            ('prepare_super_restore.py',[]),
            ('prepare_super_dual_slot.py',[]),
            ('prepare_diagnostic_startup.py',[]),
            ('prepare_pie_de.py',[]),
            ('prepare_stock_format.py',[]),
            ('prepare_fastbootd.py',[]),
            ('prepare_crypto_startup.py',[]),
            ('prepare_crypto_failure.py',[]),
            ('prepare_km_readiness.py',[]),
            ('prepare_km3_legacy.py',[]),
            ('prepare_diagnostic_adb.py',[]),
            ('prepare_fbe_policy_probe.py',[]),
            ('prepare_ota_fbe_check.py',[]),
            ('prepare_sideload_performance.py',[]),
            ('prepare_sideload_cleanup.py',[]),
            ('prepare_sideload_usb.py',[]),
            ('prepare_sideload_progress.py',[]),
            ('prepare_sideload_buffers.py',[]),
            ('prepare_theme_color_order.py',[]),
            ('prepare_ui_layout.py',[]),
            ('prepare_glyph_clipping.py',[]),
            ('prepare_text_layout.py',[]),
            ('prepare_shared_gutters.py',[]),
            ('prepare_edge_gestures.py',[]),
            ('prepare_touch_endpoints.py',[]),
            ('prepare_minui_relink.py',[]),
        ):
            subprocess.run([sys.executable,str(recipe/name),str(target),*args],check=True)
    stage()
    def snapshot():
        return {str(p.relative_to(target)):hashlib.sha256(p.read_bytes()).hexdigest() for p in target.rglob('*') if p.is_file() and p.name!='.op6xt-legacy-pie-stage.json'}
    first=snapshot()
    first_text={p:(target/p).read_bytes() for p in files}
    stage()
    second=snapshot()
    if first!=second:
        import difflib
        for p in sorted(k for k in first.keys()|second.keys() if first.get(k)!=second.get(k)):
            if p in first_text:
                print(''.join(difflib.unified_diff(first_text[p].decode().splitlines(True),(target/p).read_text().splitlines(True),fromfile='first/'+p,tofile='second/'+p))[:8000])
        raise SystemExit('Repeated source stage differs')
    diff=[p for p in sorted(files) if (target/p).read_bytes()!=(root/p).read_bytes()]
    print('Differences against compiled source:',*diff,sep='\n',flush=True)
    if diff:
        import difflib
        for p in diff:
            print(''.join(difflib.unified_diff((target/p).read_text().splitlines(True),(root/p).read_text().splitlines(True),fromfile='replay/'+p,tofile='live/'+p))[:8000])
        raise SystemExit('Fresh source replay differs from compiled sources')
    subprocess.run([sys.executable,str(recipe/'test_repack_progress.py'),str(target)],check=True)
    subprocess.run([sys.executable,str(recipe/'test_ota_inactive_slot.py'),str(target)],check=True)
    print('SOURCE_REPLAY_PASS',len(files),'upstream files, repeat byte-identical')
