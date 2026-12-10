from pathlib import Path
import tempfile,subprocess,sys,xml.etree.ElementTree as ET
if len(sys.argv)!=2: raise SystemExit("Usage: "+sys.argv[0]+" <Android source root>")
root=Path(sys.argv[1])/"bootable/recovery"
s=(root/"gui/scrolllist.cpp").read_text()
a=s.index("static std::string fit_list_label")
b=s.index("const float SCROLLING_SPEED_DECREMENT",a)
prefix=r"""
#include <algorithm>
#include <cassert>
#include <string>
#include <cstring>
struct twrpTruetype {
    static int gr_ttf_measureEx(const char* s, void*) {
        int w=0;
        for(;*s;++s) if((static_cast<unsigned char>(*s)&0xC0)!=0x80) w+=10;
        return w;
    }
    // Deliberately return an imprecise byte bound, including partial UTF-8.
    static int gr_ttf_maxExW(const char* s,void*,int w) {return std::min(int(strlen(s)),w/10+1);}
};
"""
suffix=r"""
int main() {
 int f=1;
 assert(fit_list_label("short",&f,50)=="short");
 assert(fit_list_label("0123456789",&f,60)=="012...");
 assert(fit_list_label("0123456789",&f,30)=="...");
 assert(fit_list_label("0123456789",&f,20).empty());
 assert(fit_list_label("abc",&f,0).empty());
 assert(fit_list_label(nullptr,&f,40).empty());
 assert(fit_list_label("abc",nullptr,40).empty());
 auto r=fit_list_label(u8"ąęćółńśźż.txt",&f,80);
 assert(r.size()>3 && r.substr(r.size()-3)=="...");
 assert(twrpTruetype::gr_ttf_measureEx(r.c_str(),&f)<=80);
 for(int width=1;width<150;++width) {
  auto t=fit_list_label(u8"plik-ąęćółńśźż-📁.zip",&f,width);
  assert(twrpTruetype::gr_ttf_measureEx(t.c_str(),&f)<=width);
  for(size_t i=0;i<t.size();) {
   auto c=static_cast<unsigned char>(t[i]);
   size_t n=c<128?1:(c&0xe0)==0xc0?2:(c&0xf0)==0xe0?3:(c&0xf8)==0xf0?4:0;
   assert(n && i+n<=t.size());
   for(size_t j=1;j<n;++j) assert((static_cast<unsigned char>(t[i+j])&0xc0)==0x80);
   i+=n;
  }
 }
}
"""
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/"test.cpp";p.write_text(prefix+s[a:b]+suffix)
 subprocess.run(["c++","-std=c++17","-Wall","-Wextra","-Werror","-fsanitize=address,undefined","-no-pie",str(p),"-o",d+"/test"],check=True)
 subprocess.run([d+"/test"],check=True)
theme=root/"gui/theme/portrait_hdpi"
variables={n.get("name"):n.get("value") for n in ET.parse(theme/"resources/vars.xml").iter("variable")}
assert int(variables["slider_x"])*2+int(variables["slidervalue_w"])==int(variables["screen_w"])
for name in ("files","settings"):
 page=ET.parse(theme/f"pages/{name}.xml")
 for n in page.iter("slidervalue"):
  p=n.find("placement")
  if p is not None and p.get("w")=="%slidervalue_w%":assert p.get("x")=="%slider_x%"
print("V128_LAYOUT_TESTS_PASS")