#!/usr/bin/env python3
"""Check CMake's real generated target graph, not just cache option values."""
import json
import os
from pathlib import Path
import subprocess
import sys

source = Path(__file__).resolve().parents[2]
cmake = sys.argv[1]
root = Path(sys.argv[2]).resolve()
root.mkdir(parents=True, exist_ok=True)


def configure(path, *options):
    query = path / ".cmake/api/v1/query"
    query.mkdir(parents=True, exist_ok=True)
    (query / "codemodel-v2").touch()
    output = subprocess.run(
        [cmake, "-S", str(source), "-B", str(path), "-G", "Ninja",
         "-DCMake_VERSION_NO_GIT=ON", *options],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert output.returncode == 0, output.stdout
    assert "Looking for a Fortran compiler" not in output.stdout
    assert "Looking for a Swift compiler" not in output.stdout
    for name in ("CheckFortran", "CheckSwift"):
        assert not (path / "Tests/CMakeFiles" / name).exists(), name
    reply = path / ".cmake/api/v1/reply"
    index = json.loads(sorted(reply.glob("index-*.json"))[-1].read_text())
    model = json.loads((reply / index["reply"]["codemodel-v2"]["jsonFile"]).read_text())
    targets = {t["name"]: t["jsonFile"] for t in model["configurations"][0]["targets"]}
    base = json.loads((reply / targets["CMakeLib"]).read_text())
    return set(targets), {Path(s["path"]).name for s in base["sources"]}


# Even a stale cppdap cache option must not cause an unused dependency search.
minimal, sources = configure(root / "minimal", "-DCMake_BUILD_PROFILE=Minimal",
                             "-DCMAKE_USE_SYSTEM_CPPDAP=ON",
                             "-DCMAKE_DISABLE_FIND_PACKAGE_cppdap=ON")
assert {"cmake", "ctest", "CMakeLib", "CTestLib"} <= minimal
assert not ({"cpack", "CPackLib", "ccmake", "cmake-gui", "cmcppdap"} & minimal)
assert "cmDebuggerAdapter.cxx" not in sources
print("Minimal profile preserved cmake and ctest, skipped debugger/GUI/CPack and test language probes")

# Explicit requests can restore individual features without enabling all tests.
custom, sources = configure(root / "custom", "-DCMake_BUILD_PROFILE=Minimal",
                            "-DCMake_BUILD_CPACK=ON", "-DCMake_ENABLE_DEBUGGER=ON")
assert {"cpack", "CPackLib", "cmcppdap"} <= custom
assert "cmDebuggerAdapter.cxx" in sources
assert "ccmake" not in custom
print("Custom overrides restored CPack and debugger independently")

# The default full distribution still exposes packaging and the supported
# debugger; BUILD_TESTING=OFF alone must not probe unused test compilers.
full, sources = configure(root / "full", "-DBUILD_TESTING=OFF",
                          "-DBUILD_CursesDialog=OFF")
assert {"cmake", "ctest", "cpack", "CPackLib", "cmcppdap"} <= full
assert "cmDebuggerAdapter.cxx" in sources
print("Full distribution graph retained")
