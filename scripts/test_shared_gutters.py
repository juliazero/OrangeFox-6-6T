"""Check the OP6/6T-specific geometry overlay and preserved upstream layout."""
from pathlib import Path
import sys,json,re,hashlib,struct,xml.etree.ElementTree as ET
root=Path(sys.argv[1])/"bootable/recovery"
theme=root/"gui/theme/portrait_hdpi"
state=json.loads((root/".op6xt-gutter-stage.json").read_text())
assert set(state)=={"resources/vars.xml","pages/files.xml","pages/settings.xml","pages/templates/templates.xml"}
v={n.get("name"):n.get("value") for n in ET.parse(theme/"resources/vars.xml").iter("variable")}
def num(s):return int(v[s[1:-1]] if s.startswith("%") and s.endswith("%") else s)
assert num("%screen_w%")==1080
bw,bh=struct.unpack(">II",(theme/"images/Default/ActionBar/actionbar_btn.png").read_bytes()[16:24])
assert num("%action_title_x%")>=num("%ab_back_x%")+bw//2+12
svg=ET.parse(theme/"images/SVG/Controls/slider_used.svg").getroot()
_,_,sw,sh=map(float,svg.get("viewBox").split())
assert sw==816 and sh==96
assert num("%slider_track_x%")==num("%slider_x%")+(num("%slidervalue_w%")-int(sw))//2+48
assert num("%slider_x%")*2+num("%slidervalue_w%")==1080
assert num("%col1_x_caption%")+num("%input_decrypt_w%")<=num("%ab_btn1_x%")-bw//2+12
labels={"arc_lvl","screen_bright_slider","settings_screen_timeout_cptn","settings_screen_timeout_cptn2","button_vibration","button_vibration_hdr","kb_vibration","kb_vibration_hdr","act_vibration","act_vibration_hdr"}
seen=set();count=0
for name,item in sorted(state.items()):
 p=theme/name
 assert hashlib.sha256(p.read_bytes()).hexdigest()==item["after"]
 if not name.startswith("pages/"):continue
 old=ET.fromstring(item["before"]);new=ET.parse(p).getroot()
 a=list(old.iter());b=list(new.iter());assert len(a)==len(b)
 for n,m in zip(a,b):
  assert n.tag==m.tag and n.text==m.text and n.tail==m.tail
  if n.tag!="placement":assert n.attrib==m.attrib;continue
  assert {k:x for k,x in n.attrib.items() if k not in ("x","w")}=={k:x for k,x in m.attrib.items() if k not in ("x","w")}
  if n.attrib!=m.attrib:
   count+=1
   if m.get("w") is not None:
    try:x,w=num(m.get("x")),num(m.get("w"))
    except (ValueError,KeyError):continue
    assert 0<=x and x+w<=1080,(name,m.attrib)
 for node in new.iter("text"):
  p=node.find("placement")
  if p is None:continue
  match=re.match(r"\{@([^}]+)\}",node.findtext("text",""))
  if match and match[1] in labels:
   assert p.get("x")=="%slider_track_x%",(name,match[1])
   seen.add(match[1])
assert seen==labels,(seen,labels-seen)
name="pages/templates/templates.xml"
old=ET.fromstring(state[name]["before"]);new=ET.parse(theme/name).getroot()
def template(tree,name):return next(n for n in tree.iter("template") if n.get("name")==name and len(n))
for node in old.iter("template"):
 if not len(node) or node.get("name")=="checksum_base":continue
 assert ET.tostring(node)==ET.tostring(template(new,node.get("name"))),node.get("name")
d=template(new,"decrypt_page")
assert next(n.find("placement").get("x") for n in d.findall("text") if n.findtext("text")=="{@encrypt_data_part}")=="%col1_x_indent%"
print("OP6XT_DISPLAY_GEOMETRY_PASS",count,"placements; all other templates and authentication actions unchanged")