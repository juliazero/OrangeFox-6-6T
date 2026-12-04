class ScopedCpuRenderAffinity {
    cpu_set_t original{};
    bool changed = false;

    static bool hasBigCluster() {
        FILE* f = fopen("/sys/devices/system/cpu/cpufreq/policy4/related_cpus", "r");
        if (!f) return false;
        int a, b, c, d, extra;
        int n = fscanf(f, "%d %d %d %d %d", &a, &b, &c, &d, &extra);
        fclose(f);
        return n == 4 && a == 4 && b == 5 && c == 6 && d == 7;
    }

public:
    ScopedCpuRenderAffinity() {
        static const bool supported = hasBigCluster();
        if (!supported || DataManager::GetIntValue("tw_busy") != 0) return;
        if (sched_getaffinity(0, sizeof(original), &original)) return;
        cpu_set_t preferred;
        CPU_ZERO(&preferred);
        for (int i = 4; i <= 7; ++i)
            if (CPU_ISSET(i, &original)) CPU_SET(i, &preferred);
        if (!CPU_COUNT(&preferred) || CPU_EQUAL(&original, &preferred)) return;
        changed = sched_setaffinity(0, sizeof(preferred), &preferred) == 0;
    }
    ~ScopedCpuRenderAffinity() {
        if (changed) sched_setaffinity(0, sizeof(original), &original);
    }
};
