"""Fix duplicate theme overlay, animation end probe and legacy MTP double-open."""
from pathlib import Path
import hashlib,json

def apply(root):
    marker=root/".op6xt-legacy-pie-stage.json"
    state=json.loads(marker.read_text()) if marker.exists() else {}
    changes={}
    def edit(rel,old,new):
        p=root/rel
        s=changes.get(p,p.read_text())
        if new in s:return
        assert s.count(old)==1,rel
        changes[p]=s.replace(old,new,1)
    edit("mtp/ffs/mtp_MtpServer.cpp",
         "controlFd = open(mtp_device, O_WRONLY);",
         "controlFd = open(mtp_device, O_RDWR);")
    edit("mtp/ffs/MtpDevHandle.cpp",
         "int MtpDevHandle::start(bool /* ptp */) {",
         """int MtpDevHandle::start(bool /* ptp */) {
    // The launcher already opened the exclusive legacy MTP node.
    // Reopen only after close(), e.g. following a USB disconnect.
    if (mFd.get() >= 0) return 0;""")
    edit("mtp/ffs/MtpServer.cpp",
         """	std::lock_guard<std::mutex> lg(mMutex);
	mDatabase->createDB(storage, storage->getStorageID());""",
         """	std::lock_guard<std::mutex> lg(mMutex);
	// Mount notifications can repeat. Register each storage ID only once,
	// before allocating a database or sending another StoreAdded event.
	for (MtpStorage* existing : mStorages) {
		if (existing->getStorageID() == storage->getStorageID()) {
			if (existing != storage) delete storage;
			return;
		}
	}
	mDatabase->createDB(storage, storage->getStorageID());""")
    edit("gui/pages.cpp",
         "int PageSet::SetOverlay(Page* page)\n{",
         """int PageSet::SetOverlay(Page* page)
{
    // Do not restart the theme worker on a duplicate overlay request.
    if (page && page == mCurrentOverlay && page->GetName() == "apply_changes")
        return 0;""")
    edit("gui/resources.cpp",
         "\t\tLoadImage(pZip, fileName.str(), &temp_surface);",
         """\t\t// Numbered animations terminate at the first absent frame.
        // Keep decode errors for existing frames and missing first frames.
        const std::string frame = fileName.str();
        if (fileNum > 1) {
            bool exists;
            if (pZip) {
                ZipEntry entry;
                exists = FindEntry(pZip, "images/" + frame + ".png", &entry) == 0 ||
                         FindEntry(pZip, "images/" + frame, &entry) == 0;
            } else {
                const std::string path = std::string(TWRES) + "images/" + frame + ".png";
                exists = access(path.c_str(), F_OK) == 0 || access(frame.c_str(), F_OK) == 0;
            }
            if (!exists) break;
        }
        LoadImage(pZip, fileName.str(), &temp_surface);""")
    edit("gui/console.cpp",
         """int GUIConsole::Update(void)
{""",
         """int GUIConsole::Update(void)
{
    // Hidden alternate-font consoles do not need to wrap or redraw logs.
    if (!isConditionTrue()) return 0;""")
    edit("gui/console.cpp",
         """	if (scrollToEnd) {
		// keep the last line in view
		SetVisibleListLocation(rConsole.size() - 1);
	}""",
         """	// SetVisibleListLocation itself marks the console dirty. Calling it
	// every frame makes a completely idle console redraw continuously.
	if (scrollToEnd && !rConsole.empty() && (addedNewText || mUpdate))
		SetVisibleListLocation(rConsole.size() - 1);""")
    edit("gui/console.cpp",
         """	pthread_mutex_lock(&console_lock);
	bool addedNewText = AddLines""",
         """	// Translated messages must wake an otherwise idle console too.
	Translate_Now();
	pthread_mutex_lock(&console_lock);
	bool addedNewText = AddLines""")
    edit("gui/console.cpp",
         """		if (Render() == 0)
			return 2;""",
         """		// The page renderer will draw once; don't render twice per update.
		return 2;""")
    edit("gui/console.cpp",
         """	AddLines(&gConsole, &gConsoleColor, &mLastCount, &rConsole, &rConsoleColor);
	pthread_mutex_unlock(&console_lock);
	GUIScrollList::Render();""",
         """	const bool addedNewText = AddLines(&gConsole, &gConsoleColor, &mLastCount, &rConsole, &rConsoleColor);
	pthread_mutex_unlock(&console_lock);
	if (addedNewText && scrollToEnd && !rConsole.empty())
		SetVisibleListLocation(rConsole.size() - 1);
	GUIScrollList::Render();""")
    for p,s in changes.items():
        rel="bootable/recovery/"+p.relative_to(root).as_posix()
        if rel in state:
            assert state[rel]==hashlib.sha256(p.read_text().encode()).hexdigest(),rel
    for p,s in changes.items():
        p.write_text(s)
        rel="bootable/recovery/"+p.relative_to(root).as_posix()
        if rel in state:state[rel]=hashlib.sha256(s.encode()).hexdigest()
    if marker.exists() and changes:marker.write_text(json.dumps(state,indent=2)+"\n")
    print("OP6XT_RECOVERY_UI_FIXES",len(changes))
