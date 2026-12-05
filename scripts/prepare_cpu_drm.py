from pathlib import Path
import sys
root=Path(sys.argv[1])
r=root/'bootable/recovery'
p=r/'minuitwrp/graphics_drm.cpp'
s=p.read_text()
tag='// CPU scanout: one cached draw surface, two DRM scanout surfaces.'
def rep(s,a,b):
    if s.count(a)!=1: raise RuntimeError(f'Unexpected anchor: {a}')
    return s.replace(a,b,1)
if tag not in s:
    s=rep(s,'#include <unistd.h>','#include <unistd.h>\n#include <time.h>\n#include <atomic>\n#include <mutex>')
    s=rep(s,'static int current_buffer;', '''// CPU scanout: one cached draw surface, two DRM scanout surfaces.
static int current_buffer;
static int displayed_buffer = 0;
static bool flip_pending = false;
static bool resume_needed = false;
static std::atomic<bool> async_enabled{true};
static std::mutex scanout_mutex;
static bool timeout_reported = false;

static void flip_done(int, unsigned, unsigned, unsigned, void* data) {
    if (data == &flip_pending) flip_pending = false;
}
static bool finish_pending_flip();

int drm_cpu_target_fps() {
    return async_enabled.load() ? 60 : 30;
}''')
    s=rep(s,'static void drm_blank(minui_backend* backend __unused, bool blank) {','static bool set_blank_locked(bool blank) {')
    s=rep(s,'  if (blank == current_blank_state)\n    return;','''  if (blank == current_blank_state)
    return true;
  const int free_buffer = current_buffer;
  current_buffer = displayed_buffer;''')
    s=rep(s,'     printf("Atomic Alloc failed\\n");\n     return;','     printf("Atomic Alloc failed\\n");\n     current_buffer = free_buffer;\n     return false;')
    s=rep(s,'  drmModeAtomicFree(atomic_req);\n\n}\n\nstatic void drm_destroy_surface','''  drmModeAtomicFree(atomic_req);
  current_buffer = free_buffer;
  return ret == 0;
}

static void drm_blank(minui_backend* backend __unused, bool blank) {
    std::lock_guard<std::mutex> lock(scanout_mutex);
    if (!finish_pending_flip()) return;
    if (set_blank_locked(blank)) resume_needed = false;
}

static void drm_destroy_surface''')
    a=s.index('static void update_plane_fb()')
    z=s.index('static GRSurface* drm_init',a)
    s=s[:a]+'''// Drain the one outstanding event before either scanout buffer is reused.
static bool finish_pending_flip() {
    if (!flip_pending) return true;
    drmEventContext ev{};
    ev.version = 2;
    ev.page_flip_handler = flip_done;
    timespec start{}, now{};
    clock_gettime(CLOCK_MONOTONIC, &start);
    while (flip_pending) {
        clock_gettime(CLOCK_MONOTONIC, &now);
        int elapsed = (now.tv_sec-start.tv_sec)*1000 +
                      (now.tv_nsec-start.tv_nsec)/1000000;
        if (elapsed >= 100) break;
        pollfd pfd{drm_fd, POLLIN, 0};
        int ret = poll(&pfd, 1, 100-elapsed);
        if (ret < 0 && errno == EINTR) continue;
        if (ret <= 0 || !(pfd.revents & POLLIN)) break;
        if (drmHandleEvent(drm_fd, &ev)) break;
    }
    if (!flip_pending) return true;

    // Lost event: disable asynchronous submissions for this session.
    // A successful blocking CRTC teardown is the ownership barrier:
    // neither old framebuffer can still be scanned out. Never copy into
    // either framebuffer when teardown fails.
    async_enabled.store(false);
    if (!timeout_reported) {
        printf("DRM: page flip timeout, recovering with synchronous modeset\\n");
        timeout_reported = true;
    }
    const bool was_blank = current_blank_state;
    if (!set_blank_locked(true)) return false;
    flip_pending = false;
    if (!was_blank && !set_blank_locked(false)) {
        resume_needed = true;
        return false;
    }
    return true;
}

static bool update_plane_fb() {
    if (async_enabled.load()) {
        drmModeAtomicReqPtr req = drmModeAtomicAlloc();
        if (!req) return false;
        bool valid = true;
        for (uint32_t i=0; i<number_of_lms; ++i) {
            if (drmModeAtomicAddProperty(req, plane_res[i].plane->plane_id,
                    fb_prop_id, drm_surfaces[current_buffer]->fb_id) < 0) {
                valid = false;
                break;
            }
        }
        int ret = valid ? drmModeAtomicCommit(drm_fd, req,
                DRM_MODE_ATOMIC_NONBLOCK | DRM_MODE_PAGE_FLIP_EVENT, &flip_pending) : -EINVAL;
        drmModeAtomicFree(req);
        if (!ret) {
            flip_pending = true;
            return true;
        }
        printf("DRM: nonblocking commit failed (%d), using synchronous presentation\\n",ret);
        async_enabled.store(false);
    }
    // Preserve the original connector association for older drivers.
    drmModeAtomicReqPtr atomic_req = drmModeAtomicAlloc();
    if (!atomic_req) return false;
    uint32_t prop_id;
    add_prop(&conn_res, connector, Connector, main_monitor_connector->connector_id,
             "CRTC_ID", main_monitor_crtc->crtc_id);
    for (uint32_t i=0;i<number_of_lms;++i) {
        if (drmModeAtomicAddProperty(atomic_req, plane_res[i].plane->plane_id,
                fb_prop_id, drm_surfaces[current_buffer]->fb_id)<0) {
            drmModeAtomicFree(atomic_req);
            return false;
        }
    }
    int ret=drmModeAtomicCommit(drm_fd,atomic_req,DRM_MODE_ATOMIC_ALLOW_MODESET,nullptr);
    drmModeAtomicFree(atomic_req);
    if (ret) printf("DRM: synchronous framebuffer commit failed (%d)\\n",ret);
    return ret==0;
}

'''+s[z:]
    s=rep(s,'  current_buffer = 0;','''  displayed_buffer = 0;
  current_buffer = 1;
  flip_pending = false;
  resume_needed = false;
  timeout_reported = false;
  async_enabled.store(true);''')
    s=rep(s,'''    memcpy(drm_surfaces[current_buffer]->base.data,
            draw_buf->data, draw_buf->height * draw_buf->row_bytes);
    update_plane_fb();
    current_buffer = 1 - current_buffer;
    return draw_buf;''','''    std::lock_guard<std::mutex> lock(scanout_mutex);
    if (!finish_pending_flip()) return draw_buf;
    if (resume_needed) {
        if (!set_blank_locked(false)) return draw_buf;
        resume_needed = false;
    }
    if (current_blank_state) return draw_buf;
    memcpy(drm_surfaces[current_buffer]->base.data,
            draw_buf->data, draw_buf->height * draw_buf->row_bytes);
    if (update_plane_fb()) {
        displayed_buffer = current_buffer;
        current_buffer = 1 - current_buffer;
    }
    return draw_buf;''')
    s=rep(s,'    drm_blank(nullptr, true);\n    drmModeDestroyPropertyBlob','''    std::lock_guard<std::mutex> lock(scanout_mutex);
    if (!finish_pending_flip() || !set_blank_locked(true)) return;
    drmModeDestroyPropertyBlob''')
    s=rep(s,'    close(drm_fd);\n    drm_fd = -1;','''    close(drm_fd);
    drm_fd = -1;
    if (draw_buf) {
        free(draw_buf->data);
        free(draw_buf);
        draw_buf = nullptr;
    }''')
    p.write_text(s)
# On the stock Pie display driver a blocking atomic commit is supported, but
# plane-only nonblocking submissions can lack a completion event.
# Keep the synchronous ownership barrier and conservative 30 Hz pacing.
s=p.read_text()
if '// OP6xT stock Pie synchronous pacing' not in s:
    s=rep(s,'#include <atomic>','#include <atomic>\n#include <sys/utsname.h>')
    s=rep(s,'int drm_cpu_target_fps() {\n    return async_enabled.load() ? 60 : 30;\n}', '''// OP6xT stock Pie synchronous pacing
static bool stock_pie_scanout() {
    static const bool match = [] {
        struct utsname u{};
        return uname(&u) == 0 && std::string(u.release) == "4.9.106-perf+";
    }();
    return match;
}

int drm_cpu_target_fps() {
    return (async_enabled.load() || stock_pie_scanout()) ? 60 : 30;
}''')
    s=rep(s,'  async_enabled.store(true);','''  async_enabled.store(!stock_pie_scanout());
  if (!async_enabled.load()) printf("DRM: stock Pie blocking scanout, 60 Hz target\\n");''')
    p.write_text(s)
# Keep stock Pie on the same conservative cadence as other blocking scanout.
s=p.read_text()
if 'return (async_enabled.load() || stock_pie_scanout()) ? 60 : 30;' in s:
    s=rep(s,'return (async_enabled.load() || stock_pie_scanout()) ? 60 : 30;',
            'return async_enabled.load() ? 60 : 30;')
    s=rep(s,'DRM: stock Pie blocking scanout, 60 Hz target',
            'DRM: stock Pie blocking scanout, 30 Hz target')
    p.write_text(s)
p=r/'minuitwrp/graphics.cpp'
s=p.read_text()
if 'int gr_cpu_target_fps()' not in s:
    a='void gr_flip() {'
    s=rep(s,a,'''// Prefer 60 Hz with asynchronous DRM, retain 30 Hz for other backends
// or a driver that rejected asynchronous commits.
int gr_cpu_target_fps() {
#ifdef HAS_DRM
    extern int drm_cpu_target_fps();
    if (gr_backend == open_drm()) return drm_cpu_target_fps();
#endif
    return 30;
}

'''+a)
    p.write_text(s)
p=r/'gui/gui.cpp'
s=p.read_text()
if 'extern int gr_cpu_target_fps();' not in s:
    s=rep(s,'constexpr long frame_ns = 1000000000L / 30;','extern int gr_cpu_target_fps();\n    const long frame_ns = 1000000000L / gr_cpu_target_fps();')
    p.write_text(s)
print('CPU DRM asynchronous scanout staged')
