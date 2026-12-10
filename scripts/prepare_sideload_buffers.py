from pathlib import Path
import sys
root=Path(sys.argv[1])/"system/update_engine"
changes={
 "common/file_fetcher.cc":("size_t kReadBufferSize = 16 * 1024;","constexpr size_t kReadBufferSize = 256 * 1024;"),
 "payload_consumer/xz_extent_writer.cc":("kOutputBufferLength = 16 * 1024;","kOutputBufferLength = 256 * 1024;"),
 "payload_consumer/bzip_extent_writer.cc":("kOutputBufferLength = 16 * 1024;","kOutputBufferLength = 256 * 1024;"),
}
for name,(old,new) in changes.items():
 p=root/name;s=p.read_text()
 if new not in s:
  assert s.count(old)==1,name
  p.write_text(s.replace(old,new,1))
 else: assert old not in s,name
print("V123_BUFFERS_STAGE_PASS")