"""Stage the CPU renderer as one verified, repeatable source transformation."""
from pathlib import Path
import hashlib,json,subprocess,sys
root=Path(sys.argv[1]).resolve()
recipe=Path(__file__).resolve().parent
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
sha=lambda p: hashlib.sha256(p.read_text(encoding='utf-8').encode()).hexdigest()
state=json.loads(marker.read_text()) if marker.exists() else None
if state is not None:
    for rel,h in state.items():
        if sha(root/rel)!=h:
            raise SystemExit(f'Staged source changed: {rel}')
rels=['bootable/recovery/'+p for p in ('gui/gui.cpp','gui/objects.hpp','gui/scrolllist.cpp',
    'minuitwrp/graphics.cpp','minuitwrp/graphics_drm.cpp','libpixelflinger/scanline.cpp')]
original={rel:(root/rel).read_bytes() for rel in rels}
try:
    for script in ('prepare_cpu_renderer.py','prepare_cpu_scanlines.py','prepare_cpu_scrolling.py','prepare_cpu_drm.py'):
        subprocess.run([sys.executable,str(recipe/script),str(root)],check=True)
    if state is not None:
        for rel in rels:
            state[rel]=sha(root/rel)
        for rel,h in state.items():
            if sha(root/rel)!=h:
                raise RuntimeError(f'Unexpected source change: {rel}')
        marker.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
except BaseException:
    for rel,data in original.items():
        (root/rel).write_bytes(data)
    raise
print('CPU rendering stage verified')
