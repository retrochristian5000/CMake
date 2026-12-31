#!/usr/bin/env python3
"""Exercise the fork's FindPkgConfig module with real pkg-config metadata."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
cmake = str(Path(sys.argv[1]).resolve())
pkg = shutil.which("pkg-config")
assert pkg, "pkg-config is required"


def pc(directory, name, version, library):
    (directory / "lib/pkgconfig").mkdir(parents=True, exist_ok=True)
    (directory / "include").mkdir(exist_ok=True)
    path = directory / "lib" / f"lib{library}.a"
    path.touch()
    (directory / "lib/pkgconfig" / f"{name}.pc").write_text(
        f"prefix={directory}\n"
        "libdir=${prefix}/lib\nincludedir=${prefix}/include\n"
        f"Name: {name}\nDescription: cache test\nVersion: {version}\n"
        f"Libs: -L${{libdir}} -l{library}\nCflags: -I${{includedir}}\n")
    return path


with tempfile.TemporaryDirectory(prefix="pkgconfig-cache-") as td:
    tmp = Path(td)
    a, b, source = tmp / "a", tmp / "b", tmp / "source"
    source.mkdir()
    library = "whp_cache_test"
    first = pc(a, "whp_cache", "1.0", library)
    second = pc(b, "whp_cache", "2.0", library)
    pc(b, "alternative", "7.0", "alternative")
    log = tmp / "query.log"
    wrapper = tmp / "pkg-config"
    wrapper.write_text("#!/bin/sh\n"
                       'printf "%s\\n" "$*" >> ' + shlex.quote(str(log)) + "\n"
                       "exec " + shlex.quote(pkg) + ' "$@"\n')
    wrapper.chmod(0o755)
    (source / "CMakeLists.txt").write_text(r'''
cmake_minimum_required(VERSION 3.10)
project(PkgContext NONE)
list(PREPEND CMAKE_MODULE_PATH "${MODULES}")
find_package(PkgConfig REQUIRED)

function(check_result version path)
  if(NOT P_VERSION STREQUAL "${version}" OR NOT P_LINK_LIBRARIES STREQUAL "${path}")
    message(FATAL_ERROR "Stale package: ${P_VERSION}, ${P_LINK_LIBRARIES}; expected ${version}, ${path}")
  endif()
  get_target_property(_lib PkgConfig::P INTERFACE_LINK_LIBRARIES)
  if(NOT _lib STREQUAL "${path}")
    message(FATAL_ERROR "Stale imported target: ${_lib}; expected ${path}")
  endif()
endfunction()

set(ENV{PKG_CONFIG_PATH} "${START_DIR}/lib/pkgconfig")
pkg_check_modules(P REQUIRED IMPORTED_TARGET whp_cache)
check_result("${START_VERSION}" "${START_LIB}")
file(SIZE "${LOG}" before)
pkg_check_modules(P REQUIRED IMPORTED_TARGET whp_cache)
file(SIZE "${LOG}" after)
if(NOT before STREQUAL after)
  message(FATAL_ERROR "Identical query unnecessarily invoked pkg-config")
endif()

if(SWITCH)
  set(ENV{PKG_CONFIG_PATH} "${SWITCH}/lib/pkgconfig")
  pkg_check_modules(P REQUIRED IMPORTED_TARGET whp_cache)
  check_result("2.0" "${SWITCH_LIB}")
  get_target_property(_inc PkgConfig::P INTERFACE_INCLUDE_DIRECTORIES)
  if(NOT _inc STREQUAL "${SWITCH}/include")
    message(FATAL_ERROR "Stale imported include path: ${_inc}")
  endif()

  # The same executable and metadata can return different flags when the
  # selected provider arguments change.
  set(PKG_CONFIG_ARGN "--define-variable=prefix=${START_DIR}")
  pkg_check_modules(P REQUIRED IMPORTED_TARGET whp_cache)
  check_result("2.0" "${START_LIB}")
  unset(PKG_CONFIG_ARGN)
  pkg_search_module(S REQUIRED whp_cache alternative)
  if(NOT S_MODULE_NAME STREQUAL "whp_cache")
    message(FATAL_ERROR "Incorrect initial search result")
  endif()
  pkg_search_module(S REQUIRED alternative whp_cache)
  if(NOT S_MODULE_NAME STREQUAL "alternative" OR NOT S_VERSION STREQUAL "7.0")
    message(FATAL_ERROR "Changed alternatives reused stale search result")
  endif()
  pkg_check_modules(P QUIET whp_no_such_package)
  if(P_FOUND OR P_LINK_LIBRARIES OR P_LDFLAGS OR P_STATIC_LIBRARIES)
    message(FATAL_ERROR "Missing package reused stale link results")
  endif()
endif()
''')

    def configure(build, location, version, resolved, *extra):
        args = [
            cmake, "-S", str(source), "-B", str(build),
            "-DMODULES=" + str(ROOT / "Modules"),
            "-DPKG_CONFIG_EXECUTABLE=" + str(wrapper),
            "-DLOG=" + str(log), "-DSTART_DIR=" + str(location),
            "-DSTART_VERSION=" + version, "-DSTART_LIB=" + str(resolved),
            *extra,
        ]
        env = dict(os.environ, PKG_CONFIG_PATH="", PKG_CONFIG_LIBDIR="",
                   PKG_CONFIG_SYSROOT_DIR="")
        result = subprocess.run(args, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr

    # Same configure, same prefix, changed search path and alternative list.
    configure(tmp / "within", a, "1.0", first,
              "-DSWITCH=" + str(b), "-DSWITCH_LIB=" + str(second))
    # Different configure, identical arguments, metadata updated in place:
    # both the version and auto-discovered library must be refreshed.
    configure(tmp / "across", a, "1.0", first)
    updated = pc(a, "whp_cache", "3.0", "whp_updated")
    configure(tmp / "across", a, "3.0", updated)
    # An explicit user override must survive a different metadata path.
    pc(a, "whp_cache", "4.0", library)
    configure(tmp / "override", a, "4.0", first)
    override = tmp / "user-specified.a"
    override.touch()
    configure(tmp / "override", b, "2.0", override,
              f"-Dpkgcfg_lib_P_{library}:FILEPATH={override}")
print("PkgConfig cache reuse, changed context, changed metadata, search order and explicit overrides passed")
