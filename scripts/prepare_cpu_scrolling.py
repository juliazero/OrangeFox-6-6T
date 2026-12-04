from pathlib import Path
import sys
root=Path(sys.argv[1])
gui=root/'bootable/recovery/gui'
def rep(s,a,b):
    if s.count(a)!=1: raise RuntimeError(f'Unexpected anchor: {a}')
    return s.replace(a,b,1)
p=gui/'objects.hpp'
o=p.read_text()
p2=gui/'scrolllist.cpp'
s=p2.read_text()
tag='// Time-based kinetic scrolling, independent of renderer cadence.'
if tag in s:
    assert 'struct ScrollSample' in o
    print('Time-based scrolling already staged')
    sys.exit(0)
o=rep(o,'\tint lastY, last2Y;', '''    struct ScrollSample { double ms; int y; };
    ScrollSample scrollSamples[8]{};
    unsigned scrollSampleCount = 0;
    double kineticMs = 0, kineticVelocity = 0, kineticFraction = 0;
    void RecordScrollSample(int y);
    void StartKineticScroll();
\tint lastY, last2Y;''')
s=rep(s,'#include <string.h>','#include <string.h>\n#include <cmath>\n#include <time.h>')
s=rep(s,'const int SCROLLING_FLOOR = 2; // minimum pixels for scrolling to stop', '''const int SCROLLING_FLOOR = 2; // minimum pixels per original 30 Hz tick
// Time-based kinetic scrolling, independent of renderer cadence.
static double scrollNowMs() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000.0 + t.tv_nsec / 1000000.0;
}

void GUIScrollList::RecordScrollSample(int y) {
    const double now = scrollNowMs();
    if (scrollSampleCount && scrollSamples[scrollSampleCount-1].y == y) return;
    if (scrollSampleCount == 8) {
        for (unsigned i=1;i<8;++i) scrollSamples[i-1]=scrollSamples[i];
        --scrollSampleCount;
    }
    scrollSamples[scrollSampleCount++] = {now, y};
}

void GUIScrollList::StartKineticScroll() {
    kineticVelocity = kineticFraction = 0;
    scrollingSpeed = 0;
    kineticMs = scrollNowMs();
    if (scrollSampleCount < 2 || !hasScroll || fastScroll) return;
    const auto& newest = scrollSamples[scrollSampleCount-1];
    if (kineticMs-newest.ms > 80.0) return;
    // Use up to the last 90 ms of actual motion. This prevents a final
    // short event just before release from dominating the estimate.
    unsigned first = scrollSampleCount-2;
    while (first && newest.ms-scrollSamples[first-1].ms <= 90.0) --first;
    const auto& oldest = scrollSamples[first];
    if (newest.ms-oldest.ms > 150.0) return;
    const double dt = std::max(8.0, newest.ms-oldest.ms);
    kineticVelocity = (newest.y-oldest.y) * (1000.0/30.0) / dt;
    kineticVelocity = std::max(-4000.0, std::min(4000.0, kineticVelocity));
    if (std::abs(kineticVelocity) >= touchDebounce)
        scrollingSpeed = (int)std::round(kineticVelocity);
}''')
a=s.index('\t// Handle kinetic scrolling\n',s.index('int GUIScrollList::Update'))
z=s.index('\n\treturn 0;\n}',a)
s=s[:a]+'''    if (!scrollingSpeed) return 0;
    const double now = scrollNowMs();
    const double ticks = std::max(0.0,std::min(3.0,(now-kineticMs)*0.03));
    kineticMs = now;
    if (ticks <= 0.0) return 0;
    const double decay = std::pow((double)SCROLLING_SPEED_DECREMENT,ticks);
    const double maxDistance = actualItemHeight *
        std::max(2.5, (double)(GetDisplayItemCount()/4)+0.5) * ticks;
    const double distance = std::max(-maxDistance,
        std::min(maxDistance,kineticVelocity*(1-decay)/(1-SCROLLING_SPEED_DECREMENT))) + kineticFraction;
    const int delta = (int)distance;
    kineticFraction = distance-delta;
    kineticVelocity *= decay;
    scrollingSpeed = std::abs(kineticVelocity)<SCROLLING_FLOOR?0:(int)std::round(kineticVelocity);
    y_offset += delta;
    HandleScrolling();
    if (delta) mUpdate = 1;
'''+s[z:]
s=rep(s,'\t\tlastY = last2Y = y;', '''        scrollSampleCount = 0;
        kineticVelocity = kineticFraction = 0;
        RecordScrollSample(y);
\t\tlastY = last2Y = y;''')
s=rep(s,'\t\t\ty_offset += y - lastY; // adjust the scrolling offset based on the difference between the starting touch and the current touch','\t\t\ty_offset += y - lastY; // adjust the scrolling offset based on the difference between the starting touch and the current touch\n            RecordScrollSample(y);')
s=rep(s,'\t\tif (fastScroll)\n\t\t\tmUpdate = 1; // get rid of touch effects on the fastscroll bar','\t\tif (fastScroll) {\n\t\t\tmUpdate = 1; // get rid of touch effects on the fastscroll bar\n            scrollSampleCount = 0;\n        }')
s=rep(s,'''\t\t\tscrollingSpeed = lastY - last2Y;
\t\t\tif (abs(scrollingSpeed) < touchDebounce)
\t\t\t\tscrollingSpeed = 0;''','''            StartKineticScroll();''')
p.write_text(o)
p2.write_text(s)
print('Time-based scroll physics staged')
