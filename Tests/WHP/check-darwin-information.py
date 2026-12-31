#!/usr/bin/env python3
"""Exercise the actual bounded Darwin string reader and sw_vers parser."""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
source = (root / "Source/kwsys/SystemInformation.cxx").read_text()
reader = source[source.index("bool DarwinSysctlString("):
                source.index("struct DarwinHostMemory")]
# Compile the production implementation with a mock syscall so truncation,
# growth, zero-length legacy answers and unavailable selectors can all be
# exercised even on a Linux CI runner.
product = source[source.index("void SystemInformationImplementation::QueryDarwinProductInformation()"):
                 source.index("/** Return true if the machine is 64 bits */")]
product = product.replace("#if defined(__APPLE__)\n", "").replace("#endif\n", "")
harness = r'''
#include <cassert>
#include <cerrno>
#include <cstring>
#include <sstream>
#include <string>
#include <vector>

static std::string payload;
static int reads;
static int mode;
int sysctlbyname(const char *key, void *data, size_t *size, void *, size_t) {
  ++reads;
  std::string text = payload;
  if (std::string(key) == "kern.osproductversion") text = "27.2";
  if (std::string(key) == "kern.osversion") text = "26C100";
  if (mode == 1) { errno = ENOENT; return -1; }
  if (!data) {
    *size = mode == 2 ? 2*1024*1024 : text.size()+1;
    return 0;
  }
  if (mode == 3) { *size = 0; return 0; }
  if (*size < text.size()+1) { errno = ENOMEM; return -1; }
  if (mode == 4) { // Missing NUL, even though the kernel reports success.
    memset(data, 'A', *size);
    return 0;
  }
  memcpy(data, text.c_str(), text.size()+1);
  *size = text.size()+1;
  return 0;
}
struct SystemInformationImplementation {
  std::string OSName, OSRelease, OSVersion, text;
  int calls = 0;
  std::string RunProcess(std::vector<const char*> args, double timeout, bool quiet) {
    assert(args.size() == 2 && std::string(args[0]) == "sw_vers" && !args[1]);
    assert(timeout == 5 && quiet);
    ++calls;
    return text;
  }
  void QueryDarwinProductInformation();
};
'''
main = r'''
int main() {
  std::string out;
  payload = "SSE SSE2";
  assert(DarwinSysctlString("features", out) && out == payload && reads == 1);
  payload = std::string(400, 'x');
  reads = 0;
  assert(DarwinSysctlString("features", out) && out == payload && reads == 3);
  for (int m = 1; m <= 4; ++m) {
    mode = m; reads = 0; out = "previous";
    assert(!DarwinSysctlString("features", out) && reads <= 5 && out == "previous");
  }
  mode = 0;
  SystemInformationImplementation product;
  product.text = "ProductName:\tTest Apple OS\r\n"
                 "ProductVersion:\t12.3\n"
                 "BuildVersion: ABC123  \nProductVersionExtra: (a)\n";
  product.QueryDarwinProductInformation();
  assert(product.calls == 1 && product.OSName == "Test Apple OS" &&
         product.OSRelease == "12.3" && product.OSVersion == "ABC123");
  product.text = "ProductName: macOS\n";
  product.QueryDarwinProductInformation();
  assert(product.calls == 2 && product.OSRelease == "27.2" && product.OSVersion == "26C100");
  mode = 1; product.text.clear();
  product.QueryDarwinProductInformation();
  assert(product.calls == 3 && product.OSRelease == "Unknown product version" &&
         product.OSVersion == "Unknown build version");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    cpp, exe = Path(tmp) / "check.cxx", Path(tmp) / "check"
    cpp.write_text(harness + reader + product + main)
    subprocess.run(shlex.split(os.environ.get("CXX", "c++")) +
                   ["-std=c++11", "-Wall", "-Wextra", "-Werror", str(cpp),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("Darwin bounded string queries and one-shot OS version parsing passed")
