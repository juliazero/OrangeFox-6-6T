"""Fixed left clock and right battery for the unified OP6/6T theme."""
import re
import xml.etree.ElementTree as ET

def apply(theme):
    p = theme / "resources/vars.xml"
    s = re.sub(r'^.*<variable name="center_clock"[^>]*>.*\n', '', p.read_text(), flags=re.M)
    # Match the left/right physical margins; battery draws to its anchor.
    before = '<variable name="status_right_x" value="1060-%status_indent_right%"/>'
    after = '<variable name="status_right_x" value="%screen_w%-%status_indent_right%"/>'
    if after not in s:
        assert s.count(before) == 1
        s = s.replace(before, after)
    # The 144px action buttons retain their full touch area. Centering
    # at y=152 puts its top at y=80, directly below the physical cutout.
    # Compact only the header, not all cutout-relative page coordinates.
    for name, old, new in (
        ("ab_y", "156", "144"),
        ("ab_bc_y", "115", "103"),
        ("ab_bc_fox_y", "115", "103"),
        ("ab_bc_search_y", "128", "116"),
        ("ab_bc_double_u_y", "90", "78"),
        ("ab_bc_double_d_y", "158", "146"),
        ("search_bar_bg_y", "96", "84"),
        ("search_bar_line_y", "238", "226"),
        ("ab_search_y", "168", "156"),
        ("ab_search_text_y", "138", "126"),
        ("path_text_y", "268", "256"),
        ("path_y", "240", "228"),
        ("path_arrow_y", "300", "288"),
        ("search_files_y", "360", "348"),
    ):
        before = f'<variable name="{name}" value="{old}+%cutout_w%"/>'
        after = f'<variable name="{name}" value="{new}+%cutout_w%"/>'
        if after not in s:
            assert s.count(before) == 1, name
            s = s.replace(before, after)
    before = '<variable name="search_files_h" value="%screen_min_cut%-722"/>'
    after = '<variable name="search_files_h" value="%screen_min_cut%-710"/>'
    if after not in s:
        assert s.count(before) == 1
        s = s.replace(before, after)
    ET.fromstring(s)
    p.write_text(s)
    p = theme / "pages/files.xml"
    s = p.read_text()
    before = 'y="%search_bar_y%" w="%screen_w%" h="168"'
    after = 'y="%search_bar_y%" w="%screen_w%" h="156"'
    if after not in s:
        assert s.count(before) == 1
        s = s.replace(before, after)
    ET.fromstring(s)
    p.write_text(s)
    p = theme / "pages/customization.xml"
    s = p.read_text()
    a = s.index('<page name="ext_custom_status">')
    b = s.index('</page>', a)
    part = s[a:b]
    if '{@status_clock_pos}' in part:
        start = part.rfind('<text style="caption">', 0, part.index('{@status_clock_pos}'))
        end = part.index('</listbox>', part.index('<data name="center_clock"')) + len('</listbox>')
        part = part[:start] + part[end:].lstrip()
        part = re.sub(r'<listitem name="\{@show_cpu_temp_bar\}">.*?</listitem>\s*', '', part, flags=re.S)
        for old, new in (('row3_2a_y','row1_1_y'), ('row3_3a_y','row1_2_y'),
                         ('row6_1a_y','row3_2a_y'), ('row6_2a_y','row3_3a_y')):
            part = part.replace('%'+old+'%', '%'+new+'%')
        s = s[:a] + part + s[b:]
        ET.fromstring(s)
        p.write_text(s)
    p = theme / "pages/templates/statusbar.xml"
    p.write_text(STATUSBAR)
    ET.fromstring(STATUSBAR)

STATUSBAR = """<?xml version="1.0"?>
<recovery>
    <templates>
        <template name="statusbarinfo">
            <text style="text_status">
                <condition var1="tw_simulate_actions" op="!=" var2="1"/>
                <placement x="%status_indent_left%" y="%status_info_y%"/>
                <text>%tw_time%</text>
            </text>
            <text style="text_status">
                <condition var1="tw_simulate_actions" var2="1"/>
                <placement x="%status_indent_left%" y="%status_info_y%"/>
                <text>%tw_time% SIM</text>
            </text>
            <battery>
                <placement x="%status_right_x%" y="%battery_y%" w="26" h="44"/>
                <condition var1="style_battery" op="!=" var2="1"/>
                <condition var1="style_battery" op="!=" var2="2"/>
            </battery>
            <battery style="battery_circle">
                <placement x="%status_right_x%" y="%battery_circle_y%" w="48" h="48"/>
                <condition var1="style_battery" var2="1"/>
            </battery>
            <battery style="battery_style_2">
                <placement x="%status_right_x%" y="%battery_2_y%" w="63" h="32"/>
                <condition var1="style_battery" var2="2"/>
            </battery>
        </template>
    </templates>
</recovery>
"""
