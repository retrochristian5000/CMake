#!/usr/bin/env python3
"""Check Darwin's optional archive selection with actual generated builds."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

cmake = str(Path(sys.argv[1]).resolve())
module = Path(__file__).resolve().parents[2] / "Modules/Platform/Darwin-Libtool.cmake"
ar = shutil.which("ar")
assert ar

def run(*args, env=None, ok=True):
    p = subprocess.run(args, env=env, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    assert (p.returncode == 0) == ok, p.stdout
    return p.stdout

with tempfile.TemporaryDirectory(prefix="cmake libtool role ") as tmp:
    root = Path(tmp)
    good, bad = root / "Darwin tools", root / "GNU tools"
    good.mkdir()
    bad.mkdir()

    def tool(path, body):
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)
        return path

    gnu = tool(bad / "libtool", "echo 'libtool (GNU libtool) 2.5.4'")
    wrong_llvm = tool(bad / "llvm-ar",
                      'case "$1" in -V) echo "LLVM version 24.0";; '
                      '*) echo "Usage: llvm-ar rcs archive files";; esac')
    darwin = tool(good / "libtool", """
case "$1" in
  -V) echo 'Apple Inc. version cctools-1100.1' >&2; exit 1 ;;
  -help) echo 'Usage: libtool -static -o output'; exit 1 ;;
  -static) shift; [ "$1" = -o ] || exit 2; shift; output=$1; shift;
           exec """ + shlex.quote(ar) + """ rcs "$output" "$@" ;;
  *) exit 2 ;;
esac
""")
    source = root / "project"
    source.mkdir()
    (source / "a.c").write_text("int example(void) { return 42; }\n")
    # This explicit include exercises the actual module and generated commands
    # on both hosts. Native Darwin integration is checked separately below.
    (source / "CMakeLists.txt").write_text(f"""
cmake_minimum_required(VERSION 3.25)
project(ArchiveRole C)
include([=[{module}]=])
add_library(archive STATIC a.c)
""")
    env = dict(os.environ, PATH=os.pathsep.join((str(bad), str(good), os.environ["PATH"])))
    for invalid in (gnu, wrong_llvm):
        output = run(cmake, "-S", str(source), "-B", str(root / invalid.name),
                     "-DCMAKE_LIBTOOL=" + str(invalid), ok=False)
        assert "not a Darwin-compatible" in " ".join(output.split()), output
    for generator in ("Unix Makefiles", "Ninja"):
        if generator == "Ninja" and not shutil.which("ninja"):
            continue
        build = root / generator
        run(cmake, "-S", str(source), "-B", str(build), "-G", generator,
            "-DCMAKE_LIBTOOL=libtool", env=env)
        run(cmake, "--build", str(build), env=env)
        assert "a.c.o" in run(ar, "-t", str(build / "libarchive.a"))
        print(generator, "selected real archive dialect after rejecting GNU")

    # Check no opt-in does not replace ar/ranlib.
    default = root / "default"
    run(cmake, "-S", str(source), "-B", str(default))
    run(cmake, "--build", str(default))
    assert "a.c.o" in run(ar, "-t", str(default / "libarchive.a"))
    print("Unset CMAKE_LIBTOOL preserves ordinary archiver")

    # Xcode uses its LIBTOOL build setting, not a shell command alias.
    xcode_script = root / "xcode.cmake"
    xcode_script.write_text(f"""
set(CMAKE_GENERATOR Xcode)
set(CMAKE_LIBTOOL [=[{darwin}]=])
include([=[{module}]=])
if(NOT CMAKE_XCODE_ATTRIBUTE_LIBTOOL STREQUAL CMAKE_LIBTOOL)
  message(FATAL_ERROR "Xcode archive provider not propagated")
endif()
""")
    run(cmake, "-P", str(xcode_script))
    # A non-Darwin project must not use GNU Libtool as an archive creator.
    if sys.platform != "darwin":
        (source / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.25)\nproject(NonDarwin C)\n"
            "add_library(archive STATIC a.c)\n")
        build = root / "non-darwin"
        run(cmake, "-S", str(source), "-B", str(build),
            "-DCMAKE_LIBTOOL=" + str(gnu))
        run(cmake, "--build", str(build))
        assert "a.c.o" in run(ar, "-t", str(build / "libarchive.a"))
        print("Non-Darwin target ignored unrelated GNU Libtool selection")

    if sys.platform == "darwin":
        # Use the installed fork's actual Darwin platform file.
        (source / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.25)\nproject(NativeDarwin C)\n"
            "add_library(archive STATIC a.c)\n")
        actual = run("xcrun", "--sdk", "macosx", "--find", "libtool").strip()
        for generator in ("Unix Makefiles", "Ninja", "Xcode"):
            build = root / ("native " + generator)
            run(cmake, "-S", str(source), "-B", str(build), "-G", generator,
                "-DCMAKE_LIBTOOL=" + actual)
            if generator == "Xcode":
                pbx = next(build.glob("*.xcodeproj/project.pbxproj")).read_text()
                assert "LIBTOOL = " in pbx and actual in pbx, pbx
            run(cmake, "--build", str(build), "--config", "Debug", "--verbose")
            archive = next(build.rglob("libarchive.a"))
            assert "a.c.o" in run(ar, "-t", str(archive)) or "a.o" in run(ar, "-t", str(archive))
            print(generator, "native Darwin archive built")
