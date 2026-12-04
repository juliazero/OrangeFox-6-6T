from pathlib import Path
import sys
p=Path(sys.argv[1])/'bootable/recovery/gui/gui.cpp'
s=p.read_text()
a=s.index('static void loopTimer(int input_timeout_ms)')
b=s.index('class ScopedCpuRenderAffinity {',a) if 'class ScopedCpuRenderAffinity {' in s else s.index('static int runPages(',a)
s=s[:a]+"""static void loopTimer(int input_timeout_ms)
{
    static timespec lastCall{};
    static bool initialized = false;
    extern int gr_cpu_target_fps();
    const long frame_ns = 1000000000L / gr_cpu_target_fps();
    if (!initialized) {
        clock_gettime(CLOCK_MONOTONIC, &lastCall);
        initialized = true;
        return;
    }
    do {
        input_handler.processInput(input_timeout_ms);
        timespec now{};
        clock_gettime(CLOCK_MONOTONIC, &now);
        timespec diff = TWFunc::timespec_diff(lastCall, now);
        if (diff.tv_sec || diff.tv_nsec >= frame_ns) {
            lastCall = now;
            input_handler.handleDrag();
            return;
        }
        input_timeout_ms = static_cast<int>((frame_ns - diff.tv_nsec + 999999) / 1000000);
    } while (true);
}

"""+s[b:]
s=s.replace('idle_frames > 15 ? 1000 : 0','idle_frames > 15 ? 100 : 0')
s=s.replace('if (idle_frames > 15) input_timeout_ms = 1000;', 'if (idle_frames > 15) input_timeout_ms = 100;')
anchor = '#ifndef TW_USE_KEY_CODE_TOUCH_SYNC\n\t\tif (state == AS_IN_ACTION_AREA)'
replacement = '#ifndef TW_USE_KEY_CODE_TOUCH_SYNC\n        if (touch_status) handleDrag();\n\t\tif (state == AS_IN_ACTION_AREA)'
if replacement not in s:
    assert s.count(anchor) == 1
    s = s.replace(anchor, replacement, 1)
if p.read_text() != s:
    p.write_text(s)
# Preserve independent framebuffer screenshot and null-pointer fixes.
p = Path(sys.argv[1])/'bootable/recovery/minuitwrp/graphics.cpp'
s = p.read_text()
for old, new in (
    ('    memcpy(ms->data, gr_mem_surface.data, gr_draw->width * gr_draw->height * gr_draw->pixel_bytes / 8);', '    if (!ms->data) { free(ms); return -1; }\n    memcpy(ms->data, gr_mem_surface.data, (size_t)gr_draw->row_bytes * gr_draw->height);'),
    ('    write(fd, gr_mem_surface.data, gr_draw->width * gr_draw->height * gr_draw->pixel_bytes / 8);', '    write(fd, gr_mem_surface.data, (size_t)gr_draw->row_bytes * gr_draw->height);'),
    ('    GGLSurface *surface = (GGLSurface*)source;', '    GGLSurface *surface = (GGLSurface*)source;\n    if (!surface) return;'),
):
    if new not in s:
        assert s.count(old) == 1, old
        s = s.replace(old,new,1)
if p.read_text() != s:
    p.write_text(s)



# Restrict only software rendering and scanout to the validated big cluster.
# Do not restrict worker threads, ORS processing, event handling or idle waits.
p=Path(sys.argv[1])/'bootable/recovery/gui/gui.cpp'
s=p.read_text()
tag='class ScopedCpuRenderAffinity {'
if tag not in s:
    anchor='#include <time.h>'
    assert s.count(anchor)==1
    s=s.replace(anchor,anchor+'\n#include <sched.h>',1)
    anchor='static int runPages(const char *page_name, const int stop_on_page_done)'
    assert s.count(anchor)==1
    code=Path(__file__).with_name('cpu_render_affinity.inc').read_text()
    s=s.replace(anchor,code+'\n'+anchor,1)
    for old,new in (
        ('\t\t\tif (ret > 1)\n\t\t\t\tPageManager::Render();\n\n\t\t\tif (ret > 0)\n\t\t\t\tflip();',
         '\t\t\tif (ret > 0) {\n\t\t\t\tScopedCpuRenderAffinity affinity;\n\t\t\t\tif (ret > 1) PageManager::Render();\n\t\t\t\tflip();\n\t\t\t}'),
        ('\t\t\t\ttimespec start, end;\n\t\t\t\tint32_t render_t, flip_t;',
         '\t\t\t\tScopedCpuRenderAffinity affinity;\n\t\t\t\ttimespec start, end;\n\t\t\t\tint32_t render_t, flip_t;'),
        ('\t\t\telse if (ret > 0)\n\t\t\t\tflip();\n#endif',
         '\t\t\telse if (ret > 0) {\n\t\t\t\tScopedCpuRenderAffinity affinity;\n\t\t\t\tflip();\n\t\t\t}\n#endif'),
        ('\t\t\tgForceRender.set_value(0);\n\t\t\tPageManager::Render();',
         '\t\t\tgForceRender.set_value(0);\n\t\t\tScopedCpuRenderAffinity affinity;\n\t\t\tPageManager::Render();'),
    ):
        assert s.count(old)==1, old
        s=s.replace(old,new,1)
    p.write_text(s)
