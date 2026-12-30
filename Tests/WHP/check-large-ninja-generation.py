#!/usr/bin/env python3
"""Generate real Ninja manifests and capture metadata-tool argument batches."""
import collections
import json
import os
from pathlib import Path
import subprocess
import sys
import struct
import tempfile

cmake = str(Path(sys.argv[1]).resolve())
ninja = str(Path(sys.argv[2]).resolve())
with tempfile.TemporaryDirectory(prefix="cmake-large-ninja-") as tmp:
    root = Path(tmp)
    src, build = root / "source", root / "build"
    src.mkdir()
    trace = root / "restat.jsonl"
    wrapper = root / "ninja-wrapper"
    wrapper.write_text(
        "#!" + sys.executable + "\n"
        "import json, os, sys\n"
        f"trace = {str(trace)!r}\n"
        f"ninja = {ninja!r}\n"
        "args = sys.argv[1:]\n"
        "if '-t' in args and args[args.index('-t') + 1] == 'restat':\n"
        "    with open(trace, 'a') as f:\n"
        "        f.write(json.dumps(args[args.index('-t') + 2:]) + '\\n')\n"
        "os.execv(ninja, [ninja] + args)\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    # Enough generated install scripts to exceed the historical 8K cap,
    # but comfortably below both modern Linux and Darwin exec limits.
    names = [f"sub_{i:03d}_" + "x" * 55 for i in range(400)]
    (src / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.20)\n"
        "project(LargeManifest NONE)\n"
        + "".join(f"add_subdirectory({name})\n" for name in names)
        + "add_custom_target(check ALL COMMAND ${CMAKE_COMMAND} -E touch result)\n",
        encoding="utf-8",
    )
    for name in names:
        d = src / name
        d.mkdir()
        (d / "CMakeLists.txt").write_text(
            'install(FILES CMakeLists.txt DESTINATION share)\n', encoding="utf-8"
        )

    def generate(env=None):
        trace.unlink(missing_ok=True)
        subprocess.run(
            [cmake, "-S", str(src), "-B", str(build), "-G", "Ninja",
             f"-DCMAKE_MAKE_PROGRAM={wrapper}"],
            env=env, check=True, timeout=60,
        )
        batches = [json.loads(line) for line in trace.read_text().splitlines()]
        expected = ["build.ninja", "cmake_install.cmake"] + [
            f"{name}/cmake_install.cmake" for name in names
        ]
        actual = [os.path.relpath(Path(path).resolve(), build.resolve())
                  if os.path.isabs(path) else path
                  for batch in batches for path in batch]
        assert all(batches), batches
        assert collections.Counter(actual) == collections.Counter(expected), (
            len(actual), len(expected), sorted(set(expected) - set(actual))[:5]
        )
        return len(batches)

    batches = generate()
    assert batches == 1, f"unnecessary metadata batches: {batches}"
    subprocess.run([cmake, "--build", str(build)], check=True, timeout=60)
    assert (build / "result").exists()

    # Reserve only 32KiB of ARG_MAX for commands. The same project
    # now needs multiple nonempty batches, with exactly the same files.
    arg_max = os.sysconf("SC_ARG_MAX")
    if 131072 <= arg_max <= 8 * 1024 * 1024:
        env = dict(os.environ)
        ptr = struct.calcsize("P")
        occupied = sum(len(os.fsencode(k + "=" + v)) + 1 + ptr
                       for k, v in env.items())
        i = 0
        while occupied + 8192 < arg_max - 32768:
            key = f"WHP_ARG_BUDGET_{i}"
            env[key] = "x" * 4096
            occupied += len(key) + 1 + 4096 + 1 + ptr
            i += 1
        batches = generate(env)
        assert batches > 1, f"crowded environment did not split: {batches}"
        print(f"Crowded environment correctly split into {batches} batches")
    print(f"Generated {len(names) + 2} manifest outputs in one nonempty normal batch")
