from pathlib import Path
import sys
import re
import xml.etree.ElementTree as ET

def transform(s):
    if 'name="mod_apatch"' in s:
        if 'name="mod_unapatch"' not in s or 'APatch-uninstall.zip' not in s:
            raise ValueError("Incomplete APatch UI integration")
        return normalize_layout(s)
    pages = []
    items = []
    for action, filename, page in (
        ("install", "APatch.zip", "mod_apatch"),
        ("uninstall", "APatch-uninstall.zip", "mod_unapatch"),
    ):
        label = "{@module_" + action + "} APatch" + (" 11289" if action == "install" else "")
        path = "%fox_home_files%/" + filename
        # The existing add-on confirmation page still requires the user's swipe.
        pages.append(f'''
        <page name="{page}">
            <action>
                <action function="queueclear"/>
                <action function="set">fox_m_author=bmax121</action>
                <action function="set">fox_m_name={label}</action>
                <action function="set">tw_file={filename}</action>
                <action function="set">tw_filename={path}</action>
                <action function="set">tw_filecheck=%tw_filename%</action>
                <action function="set">tw_zip_location=%fox_home_files%</action>
                <action function="set">fox_install_built_in_zip=1</action>
                <action function="queuezip"/>
                <action function="set">tw_notexistpage=fox_modules_confirm</action>
                <action function="set">tw_existpage=fox_modules_confirm</action>
                <action function="page">filecheck</action>
            </action>
        </page>
''')
        items.append(f'''
                <listitem name="{label}">
                    <condition var1="fileexists" var2="{path}"/>
                    <icon res="archive"/>
                    <action function="page">{page}</action>
                </listitem>
''')
    anchor = '\t\t<page name="mod_magisk">'
    if s.count(anchor) != 1:
        raise ValueError("Unexpected upstream add-on pages")
    s = s.replace(anchor, "".join(pages) + anchor, 1)
    start = s.index('<page name="fox_modules">')
    end = s.index('</page>', start)
    page = s[start:end]
    # Keep the existing layout. Place APatch at the top of the scrollable
    # Other add-ons list, avoiding overlapping fixed-position groups.
    anchor = '\t\t\t\t<listitem name="{@module_of_set}">'
    if page.count(anchor) != 1:
        raise ValueError("Unexpected upstream modules list")
    page = page.replace(anchor, "".join(items) + anchor, 1)
    s = s[:start] + page + s[end:]
    return normalize_layout(s)

def normalize_layout(s):
    start = s.index('<page name="fox_modules">')
    end = s.index('</page>', start)
    page = s[start:end]
    if '<text>Magisk / APatch</text>' in page:
        ET.fromstring(s)
        return s
    # Match the existing Magisk visibility: show choices even before the
    # optional add-on files are available; the confirmation page checks paths.
    apatch = []
    for target in ("mod_apatch", "mod_unapatch"):
        pattern = r'\s*<listitem\b[^>]*>\s*(?:(?!</listitem>)[\s\S])*?<action function="page">' + target + r'</action>\s*</listitem>'
        m = re.search(pattern, page)
        if not m:
            raise ValueError(f"Missing APatch list item: {target}")
        item = re.sub(r'\s*<condition var1="fileexists"[^>]*/>', '', m.group())
        apatch.append(item)
        page = page[:m.start()] + page[m.end():]
    anchor = '<action function="page">mod_unmagisk</action>\n\t\t\t\t</listitem>'
    if page.count(anchor) != 1:
        raise ValueError("Unexpected Magisk group")
    page = page.replace(anchor, anchor + "".join(apatch), 1)
    page = page.replace("<text>Magisk</text>", "<text>Magisk / APatch</text>", 1)
    page = page.replace('y="%row1_2_y%" w="%screen_w%" h="%bl_h2%"', 'y="%row1_2_y%" w="%screen_w%" h="%bl_h4%"', 1)
    page = page.replace('y="%row3_1a_y%"', 'y="%row5_1a_y%"', 1)
    page = page.replace('y="%row3_2a_y%"', 'y="%row5_2a_y%"', 1)
    # This device family is not VAB; the upstream VAB-only KSU group remains
    # hidden. Keep its original coordinates for unrelated device trees.
    s = s[:start] + page + s[end:]
    xml = ET.fromstring(s)
    modules = xml.find(".//page[@name='fox_modules']")
    groups = modules.findall("listbox")
    root_group = groups[0]
    assert len(root_group.findall("listitem")) == 4
    assert {a.text for a in root_group.findall("listitem/action")} == {"mod_magisk", "mod_unmagisk", "mod_apatch", "mod_unapatch"}
    return s

def clarify_missing_addons(root):
    languages = Path(root) / "bootable/recovery/gui/theme/common/languages"
    # The existing three-line missing-file screen is shared by Fox add-ons.
    # Preserve the upstream wording in other languages, which already
    # instructs the user to reinstall the recovery ZIP.
    messages = {
        "en.xml": ("Add-on file is missing.", "Reinstall the OrangeFox ZIP", "to restore the add-on files."),
        "pl_PL.xml": ("Brakuje pliku dodatku.", "Zainstaluj ponownie ZIP OrangeFox,", "aby odtworzyć pliki dodatków."),
    }
    for filename, lines in messages.items():
        p = languages / filename
        source = p.read_text(encoding="utf-8")
        for i, line in enumerate(lines, 1):
            pattern = rf'(<string name="fox_files_not_exist_{i}">)[^<]*(</string>)'
            source, count = re.subn(pattern, lambda m: m[1]+line+m[2], source)
            if count != 1:
                raise ValueError(f"Missing add-on message: {filename}, {i}")
        ET.fromstring(source)
        p.write_text(source, encoding="utf-8", newline="\n")


def apply(root):
    clarify_missing_addons(root)
    theme = Path(root) / "bootable/recovery/gui/theme/portrait_hdpi/pages/advanced.xml"
    s = transform(theme.read_text(encoding="utf-8"))
    theme.write_text(s, encoding="utf-8", newline="\n")
    print("APatch install/uninstall menu staged")

if __name__ == "__main__":
    apply(sys.argv[1])
