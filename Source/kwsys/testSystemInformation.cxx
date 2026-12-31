/* Distributed under the OSI-approved BSD 3-Clause License.  See accompanying
   file Copyright.txt or https://cmake.org/licensing#kwsys for details.  */
#include "kwsysPrivate.h"
#include KWSYS_HEADER(SystemInformation.hxx)

// Work-around CMake dependency scanning limitation.  This must
// duplicate the above list of headers.
#if 0
#  include "SystemInformation.hxx.in"
#endif

#include <iostream>

#if defined(__APPLE__)
#  include <cstdlib>
#  include <fstream>
#  include <mach/mach.h>
#  include <string>
#  include <sys/stat.h>
#  include <sys/sysctl.h>
#  include <unistd.h>
#endif

#define printMethod(info, m) std::cout << #m << ": " << info.m() << "\n"

#define printMethod2(info, m, unit)                                           \
  std::cout << #m << ": " << info.m() << " " << unit << "\n"

#define printMethod3(info, m, unit)                                           \
  std::cout << #m << ": " << info.m << " " << unit << "\n"

#if defined(__APPLE__)
namespace {
bool TestDarwinIndependentQueries()
{
  kwsys::SystemInformation cpu;
  kwsys::SystemInformation memory;
  cpu.RunCPUCheck();
  memory.RunMemoryCheck();
  if (cpu.GetNumberOfLogicalCPU() == 0 ||
      cpu.GetTotalPhysicalMemory() != 0 ||
      memory.GetTotalPhysicalMemory() == 0 ||
      memory.GetNumberOfLogicalCPU() != 0) {
    std::cerr << "Darwin CPU and memory probes are not independent\n";
    return false;
  }
  return true;
}

bool TestDarwinProductQuery()
{
  // A fake utility counts launches and accepts only the combined query.
  char temp[] = "/tmp/kwsys-sw-vers-XXXXXX";
  char const* dir = mkdtemp(temp);
  if (!dir) {
    return false;
  }
  std::string const script = std::string(dir) + "/sw_vers";
  std::string const calls = std::string(dir) + "/calls";
  {
    std::ofstream out(script.c_str());
    out << "#!/bin/sh\n"
        << "test \"$#\" = 0 || exit 2\n"
        << "printf x >> '" << calls << "'\n"
        << "printf 'ProductName:\\tTest Apple OS\\nProductVersion:\\t12.3\\n"
           "BuildVersion:\\tABC123\\nProductVersionExtra:\\t(a)\\n'\n";
  }
  bool ok = chmod(script.c_str(), 0700) == 0;
  char const* path = getenv("PATH");
  bool const hadPath = path != nullptr;
  std::string const savedPath = hadPath ? path : "";
  ok = setenv("PATH", dir, 1) == 0 && ok;
  kwsys::SystemInformation product;
  product.RunOSCheck();
  std::ifstream in(calls.c_str());
  char launch = 0;
  char extra = 0;
  if (!(in.get(launch) && launch == 'x' && !in.get(extra)) ||
      std::string(product.GetOSName()) != "Test Apple OS" ||
      std::string(product.GetOSRelease()) != "12.3" ||
      std::string(product.GetOSVersion()) != "ABC123") {
    std::cerr << "Darwin combined sw_vers query failed\n";
    ok = false;
  }
  in.close();

  // Without the utility, identify version/build via native sysctl selectors.
  unlink(script.c_str());
  product.RunOSCheck();
  char value[128]{};
  size_t len = sizeof(value);
  if (sysctlbyname("kern.osproductversion", value, &len, nullptr, 0) == 0 &&
      len > 1 && len <= sizeof(value) && value[len - 1] == '\0' &&
      std::string(product.GetOSRelease()) != value) {
    std::cerr << "Darwin product version fallback failed\n";
    ok = false;
  }
  len = sizeof(value);
  if (sysctlbyname("kern.osversion", value, &len, nullptr, 0) == 0 &&
      len > 1 && len <= sizeof(value) && value[len - 1] == '\0' &&
      std::string(product.GetOSVersion()) != value) {
    std::cerr << "Darwin build version fallback failed\n";
    ok = false;
  }
  if (hadPath) {
    ok = setenv("PATH", savedPath.c_str(), 1) == 0 && ok;
  } else {
    ok = unsetenv("PATH") == 0 && ok;
  }
  unlink(calls.c_str());
  rmdir(dir);
  return ok;
}

bool TestDarwinNativeMemory(kwsys::SystemInformation& info)
{
  // Ensure the native code does not need PATH, vm_stat, ps or their output.
  char const* path = std::getenv("PATH");
  bool const hadPath = path != nullptr;
  std::string const savedPath = hadPath ? path : "";
  if (setenv("PATH", "/__kwsys_missing_path__", 1) != 0) {
    return false;
  }

  mach_port_t const host = mach_host_self();
  mach_port_urefs_t before = 0;
  mach_port_urefs_t after = 0;
  bool ok = host != MACH_PORT_NULL &&
    mach_port_get_refs(mach_task_self(), host, MACH_PORT_RIGHT_SEND, &before) ==
      KERN_SUCCESS;
  for (int i = 0; i < 8; ++i) {
    info.RunMemoryCheck();
    long long const total = info.GetHostMemoryTotal();
    long long const used = info.GetHostMemoryUsed();
    long long const process = info.GetProcMemoryUsed();
    if (total <= 0 || used <= 0 || used > total || process <= 0 ||
        info.GetTotalPhysicalMemory() == 0 ||
        info.GetAvailablePhysicalMemory() > info.GetTotalPhysicalMemory()) {
      std::cerr << "Invalid Darwin memory query: total=" << total
                << ", used=" << used << ", process=" << process << "\n";
      ok = false;
    }
  }
  if (host != MACH_PORT_NULL) {
    if (mach_port_get_refs(mach_task_self(), host, MACH_PORT_RIGHT_SEND,
                           &after) != KERN_SUCCESS ||
        before != after) {
      std::cerr << "Darwin memory query leaked host send rights: " << before
                << " -> " << after << "\n";
      ok = false;
    }
    mach_port_deallocate(mach_task_self(), host);
  }
  if (hadPath) {
    ok = setenv("PATH", savedPath.c_str(), 1) == 0 && ok;
  } else {
    ok = unsetenv("PATH") == 0 && ok;
  }
  return ok;
}
}
#endif

int testSystemInformation(int, char*[])
{
  std::cout << "CTEST_FULL_OUTPUT\n"; // avoid truncation

  kwsys::SystemInformation info;
  info.RunCPUCheck();
  info.RunOSCheck();
  info.RunMemoryCheck();
#if defined(__APPLE__)
  if (!TestDarwinIndependentQueries() || !TestDarwinProductQuery() ||
      !TestDarwinNativeMemory(info)) {
    return 1;
  }
#endif
  printMethod(info, GetOSName);
  printMethod(info, GetOSIsLinux);
  printMethod(info, GetOSIsApple);
  printMethod(info, GetOSIsWindows);
  printMethod(info, GetHostname);
  printMethod(info, GetFullyQualifiedDomainName);
  printMethod(info, GetOSRelease);
  printMethod(info, GetOSVersion);
  printMethod(info, GetOSPlatform);
  printMethod(info, Is64Bits);
  printMethod(info, GetVendorString);
  printMethod(info, GetVendorID);
  printMethod(info, GetTypeID);
  printMethod(info, GetFamilyID);
  printMethod(info, GetModelID);
  printMethod(info, GetExtendedProcessorName);
  printMethod(info, GetSteppingCode);
  printMethod(info, GetProcessorSerialNumber);
  printMethod2(info, GetProcessorCacheSize, "KB");
  printMethod(info, GetLogicalProcessorsPerPhysical);
  printMethod2(info, GetProcessorClockFrequency, "MHz");
  printMethod(info, GetNumberOfLogicalCPU);
  printMethod(info, GetNumberOfPhysicalCPU);
  printMethod(info, DoesCPUSupportCPUID);
  printMethod(info, GetProcessorAPICID);
  printMethod2(info, GetTotalVirtualMemory, "MB");
  printMethod2(info, GetAvailableVirtualMemory, "MB");
  printMethod2(info, GetTotalPhysicalMemory, "MB");
  printMethod2(info, GetAvailablePhysicalMemory, "MB");
  printMethod3(info, GetHostMemoryTotal(), "KiB");
  printMethod3(info, GetHostMemoryAvailable("KWSHL"), "KiB");
  printMethod3(info, GetProcMemoryAvailable("KWSHL", "KWSPL"), "KiB");
  printMethod3(info, GetHostMemoryUsed(), "KiB");
  printMethod3(info, GetProcMemoryUsed(), "KiB");
  printMethod(info, GetLoadAverage);

  for (long int i = 0; i <= 31; i++) {
    if (info.DoesCPUSupportFeature(static_cast<long int>(1) << i)) {
      std::cout << "CPU feature " << i << "\n";
    }
  }

  /* test stack trace
   */
  std::cout << "Program Stack:" << std::endl
            << kwsys::SystemInformation::GetProgramStack(0, 0) << std::endl
            << std::endl;

  /* test segv handler
  info.SetStackTraceOnError(1);
  double *d = (double*)100;
  *d=0;
  */

  /* test abort handler
  info.SetStackTraceOnError(1);
  abort();
  */

  return 0;
}
