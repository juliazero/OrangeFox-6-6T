"""Stage device maintainer avatar, safe battery image bounds and input widths."""
from pathlib import Path
import re,sys
root=Path(sys.argv[1])/"bootable/recovery"
theme=root/"gui/theme/portrait_hdpi"
def edit(p,old,new):
 s=p.read_text()
 if new in s:return
 assert s.count(old)==1,(p,old)
 p.write_text(s.replace(old,new,1))
p=root/"gui/battery.cpp"
edit(p,"#include <string>","#include <string>\n#include <algorithm>")
edit(p,'''\t\tgr_blit(finalImage->GetResource(), 0, 0, mRenderW, mRenderH, mRenderX - iconRealX, mRenderY);


\t\tif (!mCharge || !mCharge->GetResource())
\t\t\treturn 0;
\t\tif (mBatteryCharge == 1)
\t\t\tgr_blit(mCharge->GetResource(), 0, 0, mCW, mCH, mCX - iconRealX, mCY);''','''\t\t// SVG scaling rounds down; never sample beyond the decoded image.
\t\tconst int iconW = std::min(mRenderW, finalImage->GetWidth());
\t\tconst int iconH = std::min(mRenderH, finalImage->GetHeight());
\t\tif (iconW > 0 && iconH > 0)
\t\t\tgr_blit(finalImage->GetResource(), 0, 0, iconW, iconH,
\t\t\t\tmRenderX - iconRealX + (mRenderW - iconW) / 2,
\t\t\t\tmRenderY + (mRenderH - iconH) / 2);

\t\tif (mBatteryCharge == 1 && mCharge && mCharge->GetResource())
\t\t\tgr_blit(mCharge->GetResource(), 0, 0, mCW, mCH, mCX - iconRealX, mCY);''')
p=theme/"resources/vars.xml"
edit(p,'<variable name="input_backup_w" value="905"/>','''<variable name="input_backup_w" value="905"/>
\t\t<variable name="input_caption_w" value="816"/>
\t\t<variable name="input_decrypt_w" value="716"/>''')
# The decrypt field reserves room for the visibility button. Other caption-
# indented fields use the same right margin as the standard input.
for rel in ("pages/templates/templates.xml","pages/backup.xml","pages/restore.xml"):
 p=theme/rel;s=p.read_text()
 s=re.sub(r'(<placement x="%col1_x_caption%"[^\n]*? w=")%input_w%(")',r'\1%input_caption_w%\2',s)
 if rel.endswith("templates.xml"):
  a=s.index('<template name="decrypt_page">');b=s.index('</template>',a)
  part=s[a:b].replace('w="%input_backup_w%"','w="%input_decrypt_w%"')
  s=s[:a]+part+s[b:]
 p.write_text(s)
avatar=Path(__file__).resolve().parent.parent/"recovery/theme/maintainer.png"
assert avatar.read_bytes()[:8]==b"\x89PNG\r\n\x1a\n"
(theme/"images/Default/About/maintainer.png").write_bytes(avatar.read_bytes())
print("V126_UI_LAYOUT_PASS")