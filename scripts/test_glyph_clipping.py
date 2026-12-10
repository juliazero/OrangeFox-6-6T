from pathlib import Path
import tempfile,subprocess,sys
if len(sys.argv)!=2: raise SystemExit("Usage: "+sys.argv[0]+" <Android source root>")
root=Path(sys.argv[1])/"bootable/recovery"
s=(root/"minuitwrp/truetype.cpp").read_text()
a=s.index("int twrpTruetype::gr_ttf_copy_glyph_to_surface(")
b=s.index("\nvoid twrpTruetype::gr_ttf_calcMaxFontHeight",a)
prefix=r"""
#include <cstdint>
#include <cstdio>
#include <cassert>
#include <algorithm>
struct GGLSurface { uint8_t* data; int width,height,stride; };
struct Bitmap { unsigned width,rows; int pitch,pixel_mode; uint8_t* buffer; };
struct Glyph { Bitmap bitmap; int left,top; };
using FT_BitmapGlyph=Glyph*;
constexpr int FT_PIXEL_MODE_GRAY=2;
struct twrpTruetype { static int gr_ttf_copy_glyph_to_surface(GGLSurface*,FT_BitmapGlyph,int,int,int); };
"""
suffix=r"""
int main() {
 uint8_t src[]={1,2,3,4,5,6,7,8,9};
 uint8_t dst[24]={};
 GGLSurface surface{dst,5,4,6};
 Glyph glyph{{3,3,3,2,src},-1,0};
 auto copy=[&](int x,int y){assert(twrpTruetype::gr_ttf_copy_glyph_to_surface(&surface,&glyph,x,y,0)==0);};
 copy(0,1);
 assert(dst[5]==0&&dst[6]==2&&dst[7]==3&&dst[11]==0&&dst[12]==5&&dst[13]==6&&dst[17]==0&&dst[18]==8&&dst[19]==9&&dst[23]==0);
 std::fill_n(dst,24,0);glyph.left=0;copy(4,3);
 assert(dst[22]==1&&dst[23]==0);
 std::fill_n(dst,24,0);copy(-1,-1);
 assert(dst[0]==5&&dst[1]==6&&dst[6]==8&&dst[7]==9);
 std::fill_n(dst,24,0);copy(-100,0);copy(100,0);copy(0,-100);copy(0,100);
 for(auto v:dst)assert(v==0);
 std::fill_n(dst,24,0);copy(0,0);dst[0]=255;copy(0,0);assert(dst[0]==255);
 glyph.bitmap.pitch=-3;glyph.bitmap.buffer=src+6;std::fill_n(dst,24,0);copy(0,0);
 assert(dst[0]==7&&dst[6]==4&&dst[12]==1);
 puts("GLYPH_CLIPPING_PASS");
}
"""
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/"test.cpp";p.write_text(prefix+s[a:b]+suffix)
 subprocess.run(["c++","-std=c++17","-Wall","-Wextra","-Werror","-fsanitize=address,undefined","-no-pie",str(p),"-o",d+"/test"],check=True)
 subprocess.run([d+"/test"],check=True)