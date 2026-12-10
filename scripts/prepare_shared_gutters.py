"""OP6/6T 1080px display geometry overlay; preserve upstream page structure."""
from pathlib import Path
import re,sys,json,hashlib,xml.etree.ElementTree as ET
recovery=Path(sys.argv[1])/"bootable/recovery"
root=recovery/"gui/theme/portrait_hdpi"
marker=recovery/".op6xt-gutter-stage.json"
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
if marker.exists():
 state=json.loads(marker.read_text())
 for name,item in state.items():
  p=root/name
  assert p.resolve().is_relative_to(root.resolve()) and p.suffix==".xml"
  assert sha(p)==item["after"], "Changed staged theme file: "+name
 if "--restore" in sys.argv[2:]:
  for name,item in state.items(): (root/name).write_text(item["before"])
  marker.unlink()
  print("OP6XT_DISPLAY_BASE_RESTORED")
 else: print("OP6XT_DISPLAY_OVERLAY_ALREADY_STAGED")
 sys.exit(0)
if "--restore" in sys.argv[2:]:sys.exit(0)
changes={}
p=root/"resources/vars.xml"
s=p.read_text()
v={n.get("name"):n.get("value") for n in ET.fromstring(s).iter("variable")}
assert (v["screen_w"],v["col1_x"],v["col1_x_caption"],v["slider_x"],v["slidervalue_w"])==("1080","48","216","48","984")
for a,b in (
 ('<variable name="col1_x_indent" value="216"/>','<variable name="col1_x_indent" value="216"/>\n\t\t<variable name="action_title_x" value="180"/>'),
 ('<variable name="slider_x" value="48"/>','<variable name="slider_x" value="48"/>\n\t\t<variable name="slider_track_x" value="180"/>')):
 assert s.count(a)==1
 s=s.replace(a,b)
changes[p]=s
labels={"arc_lvl","screen_bright_slider","settings_screen_timeout_cptn","settings_screen_timeout_cptn2","button_vibration","button_vibration_hdr","kb_vibration","kb_vibration_hdr","act_vibration","act_vibration_hdr"}
forms={"filemanagerrenamefile","filemanagerrenamefolder","filemanagerchmod_key","fm_file_checksum"}
# Edit only known file manager widgets and slider labels. All other pages,
# warning paragraphs, decrypt template and navigation remain original.
def page_patch(block, name, filename):
 def placement(m):
  tag=m.group()
  x=re.search(r'\bx="([^"]+)"',tag)
  y=re.search(r'\by="([^"]+)"',tag)
  if not x or not y:return tag
  xx=x[1];yy=y[1]
  dst=None
  if (filename=="files.xml" or name=="checksum_base") and xx=="%col1_x_indent%" and yy=="%ab_bc_y%":
   dst="%action_title_x%"
  elif name in ("openas","checksum_base") and xx=="%col1_x_indent%" and yy=="%row1_2_y%":
   dst="%col1_x%"
  elif (name in forms or name=="checksum_base") and xx=="%col1_x_caption%":
   dst="%col1_x%"
  elif name=="checksum_base" and xx=="%gl_text_x%":
   dst="%col1_x%"
  if dst is None:return tag
  tag=tag[:x.start(1)]+dst+tag[x.end(1):]
  if name=="checksum_base":tag=tag.replace('w="%input_caption_w%"','w="%input_w%"')
  return tag
 block=re.sub(r"<placement\b[^>]*>",placement,block)
 def label(m):
  w=m.group()
  n=re.search(r'<text>\{@([^}]+)\}',w)
  if n and n[1] in labels:
   w=re.sub(r'(<placement\b[^>]*?\bx=")[^"]+(")',r'\1%slider_track_x%\2',w,count=1)
  return w
 return re.sub(r'<text\s[^>]*>(?:(?!</text>).)*?</text>\s*</text>',label,block,flags=re.S)
for rel in ("pages/files.xml","pages/settings.xml","pages/templates/templates.xml"):
 p=root/rel
 old=p.read_text()
 if rel.endswith("templates.xml"):
  a=old.index('<template name="checksum_base">')
  b=old.index('</template>',a)+len('</template>')
  new=old[:a]+page_patch(old[a:b],"checksum_base",p.name)+old[b:]
 else:
  new=re.sub(r'<page name="([^"]+)">(?:(?!</page>).)*?</page>',lambda m:page_patch(m.group(),m[1],p.name),old,flags=re.S)
 assert new!=old,rel
 changes[p]=new
state={}
for p,new in changes.items():
 ET.fromstring(new)
 state[p.relative_to(root).as_posix()]={"before":p.read_text(),"after":hashlib.sha256(new.encode()).hexdigest()}
for p,new in changes.items():p.write_text(new)
marker.write_text(json.dumps(state,sort_keys=True,ensure_ascii=False)+"\n")
print("OP6XT_DISPLAY_OVERLAY_PASS",len(state),"files")