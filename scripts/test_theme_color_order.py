from pathlib import Path
import tempfile,subprocess,sys
if len(sys.argv)!=2: raise SystemExit("Usage: "+sys.argv[0]+" <Android source root>")
r=Path(sys.argv[1])/"bootable/recovery"
s=(r/"minuitwrp/resources.cpp").read_text()
a=s.index('extern "C" bool res_uses_bgr_order(void)')
b=s.index('int res_get_pixel_format',a)
h=(r/"gui/nanosvg.hpp").read_text()
a2=h.index('static inline uint32_t theme_swap_rb')
b2=h.index('int res_create_svg_surface',a2)
code=r"""
#include <cstdint>
#include <cstddef>
#include <cassert>
#include <cstdio>
"""+s[a:b]+h[a2:b2]+r"""
int main(){
#if defined(RECOVERY_ARGB) || defined(RECOVERY_BGRA) || defined(RECOVERY_ABGR)
 const uint32_t expected=0xFFED6F02u;
#else
 const uint32_t expected=0xFF026FEDu;
#endif
 assert(theme_pack_rgba(237,111,2,255)==expected);
 assert(theme_pack_rgba(237,111,2,0)==(expected&0xFFFFFFu));
 assert(theme_pack_rgba(237,111,2,127)==((expected&0xFFFFFFu)|0x7F000000u));
 uint32_t pixels[]={0xFF026FEDu,0x7F026FEDu,0xFF0000FFu,0xFFFF0000u,0xFF00FF00u,0};
 theme_convert_rgba(pixels,6);
 assert(pixels[0]==expected && pixels[1]==((expected&0xFFFFFFu)|0x7F000000u));
 assert(pixels[2]==theme_pack_rgba(255,0,0,255));
 assert(pixels[3]==theme_pack_rgba(0,0,255,255));
 assert(pixels[4]==0xFF00FF00u && pixels[5]==0);
 assert(theme_swap_rb(theme_swap_rb(0x129ABCDFu))==0x129ABCDFu);
}
"""
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/"test.cpp";p.write_text(code)
 for mode in ("RECOVERY_BGRA","RECOVERY_ABGR","RECOVERY_ARGB","RECOVERY_RGBA","RECOVERY_RGBX",""):
  cmd=["c++","-std=c++17","-Wall","-Wextra","-Werror","-fsanitize=address,undefined","-no-pie",str(p),"-o",d+"/test"]
  if mode:cmd.insert(1,"-D"+mode)
  subprocess.run(cmd,check=True)
  subprocess.run([d+"/test"],check=True)
  print("THEME_COLOR_TEST_PASS",mode or "default")