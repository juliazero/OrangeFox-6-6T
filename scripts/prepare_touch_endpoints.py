"""Correct one-unit evdev range mismatches observed on OnePlus touch panels."""
from pathlib import Path
import sys

def stage(root):
    p=Path(root)/"bootable/recovery/minuitwrp/events.cpp"
    s=p.read_text()
    old="""    *x = (p->x - p->xi.minimum) * (fb_width - 1) / (p->xi.maximum - p->xi.minimum);
    *y = (p->y - p->yi.minimum) * (fb_height - 1) / (p->yi.maximum - p->yi.minimum);"""
    new="""    // Some OnePlus panels advertise max=1078/2398 but emit 1079/2399.
    // Normalize only the adjacent endpoint, preserving other out-of-range
    // values (including device-specific virtual-key coordinates).
    const int raw_x = normalize_touch_endpoint(p->x, p->xi.minimum, p->xi.maximum);
    const int raw_y = normalize_touch_endpoint(p->y, p->yi.minimum, p->yi.maximum);
    *x = (raw_x - p->xi.minimum) * (fb_width - 1) / (p->xi.maximum - p->xi.minimum);
    *y = (raw_y - p->yi.minimum) * (fb_height - 1) / (p->yi.maximum - p->yi.minimum);"""
    anchor="static int vk_tp_to_screen(struct position *p, int *x, int *y)"
    helper="""static int normalize_touch_endpoint(int value, int minimum, int maximum)
{
    if (value > maximum && value - 1 == maximum)
        return maximum;
    if (value < minimum && value + 1 == minimum)
        return minimum;
    return value;
}

"""
    if new not in s:
        assert s.count(old)==1 and s.count(anchor)==1
        assert "static int normalize_touch_endpoint(" not in s
        s=s.replace(anchor,helper+anchor,1).replace(old,new,1)
        p.write_text(s)
    assert s.count(helper)==1 and s.count(new)==1
    print("OP6XT_TOUCH_ENDPOINT_PASS")

if __name__=="__main__":
    stage(sys.argv[1])
