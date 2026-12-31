#!/usr/bin/env python3
"""Test shell selection and actual generated Make and long Ninja recipes."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

cmake = str(Path(sys.argv[1]).resolve())
module = Path(__file__).resolve().parents[2] / "Modules/CMakeWHPBuildShell.cmake"
bash = shutil.which("bash")
assert bash

with tempfile.TemporaryDirectory(prefix="cmake-build-shell-") as tmp:
    root = Path(tmp)
    env = {k: v for k, v in os.environ.items()
           if k not in ("WHP_BUILD_BASH", "CONFIG_SHELL", "BASH_ENV", "ENV",
                        "BASHOPTS", "SHELLOPTS", "POSIXLY_CORRECT")}
    trace = root / "trace"
    selected = root / "selected bash"
    selected.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$1\" >> {shlex.quote(str(trace))}\n"
        f"exec {shlex.quote(bash)} \"$@\"\n")
    selected.chmod(0o755)

    def run(args, environment=env, **kwargs):
        return subprocess.run(args, env=environment, text=True, capture_output=True,
                              timeout=120, **kwargs)

    # A new shell must be admitted before writing generation rules.
    check = root / "check.cmake"
    check.write_text(
        f'set(CMAKE_WHP_BUILD_SHELL [=[{selected}]=])\ninclude([=[{module}]=])\n'
        'if(NOT CMAKE_WHP_BUILD_SHELL_IS_BASH)\nmessage(FATAL_ERROR "not Bash")\nendif()\n')
    result = run([cmake, "-P", str(check)])
    assert result.returncode == 0, result.stderr
    bad = root / "not-shell"
    bad.write_text("#!/bin/sh\nexit 0\n")
    bad.chmod(0o755)
    check.write_text(f'set(CMAKE_WHP_BUILD_SHELL [=[{bad}]=])\ninclude([=[{module}]=])\n')
    result = run([cmake, "-P", str(check)])
    assert result.returncode != 0 and "not a usable POSIX shell" in result.stderr

    # Fake the Darwin provider on every CI host. The capability probe uses real
    # Bash; only the version number is substituted to test numeric ordering.
    prefix = root / "brew"
    formula = prefix / "opt/bash/bin/bash"
    formula.parent.mkdir(parents=True)
    path_bin = root / "path-bin"
    path_bin.mkdir()
    brew = path_bin / "brew"
    brew.write_text("#!/bin/sh\ncase \"$*\" in '--prefix --installed bash') "
                    f"printf '%s\\n' {shlex.quote(str(formula.parent.parent))} ;; *) exit 1 ;; esac\n")
    brew.chmod(0o755)
    for path, release in ((formula, "99.2.10"), (path_bin / "bash", "99.2.9")):
        path.write_text("#!/bin/sh\n" + f"{shlex.quote(bash)} \"$@\" >/dev/null || exit $?\n"
                        f"printf 'bash:{release}'\n")
        path.chmod(0o755)
    check.write_text(
        'set(CMAKE_HOST_SYSTEM_NAME Darwin)\n'
        f'include([=[{module}]=])\n'
        f'if(NOT CMAKE_WHP_BUILD_SHELL STREQUAL [=[{formula}]=])\n'
        'message(FATAL_ERROR "wrong preferred Bash: ${CMAKE_WHP_BUILD_SHELL}")\nendif()\n')
    provider_env = dict(env, PATH=f"{path_bin}:/usr/bin:/bin")
    result = run([cmake, "-P", str(check)], provider_env)
    assert result.returncode == 0, result.stderr

    # The user-selected interpreter is admitted at early platform init, even
    # on non-Apple Unix hosts, and does not come from the login shell.
    check.write_text(
        f'set(CMAKE_MODULE_PATH [=[{module.parent}]=])\n'
        'set(CMAKE_SYSTEM_NAME Linux)\n'
        'set(CMAKE_HOST_SYSTEM_NAME Linux)\n'
        'include(CMakeSystemSpecificInitialize)\n'
        f'if(NOT CMAKE_WHP_BUILD_SHELL_EFFECTIVE STREQUAL [=[{selected}]=])\n'
        'message(FATAL_ERROR "early init lost shell")\nendif()\n')
    result = run([cmake, "-P", str(check)], dict(env, WHP_BUILD_BASH=str(selected),
                                                SHELL="/does/not/exist"))
    assert result.returncode == 0, result.stderr

    if "--module-only" in sys.argv:
        print("CMake shell module: validated explicit and newer Homebrew shell selection")
        sys.exit(0)

    source = root / "source"
    source.mkdir()
    (source / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.20)\nproject(ShellHandoff NONE)\n"
        "add_custom_target(check ALL COMMAND ${CMAKE_COMMAND} -E touch result VERBATIM)\n")
    # exec_program is legacy, but its command string still needs to use the
    # admitted interpreter. Direct execute_process calls must remain direct.
    with (source / "CMakeLists.txt").open("a") as f:
        f.write('cmake_policy(SET CMP0153 OLD)\n'
                'exec_program([=[printf "%s" "$BASH_VERSION"]=] '
                'OUTPUT_VARIABLE shell_version RETURN_VALUE result)\n'
                'if(NOT result EQUAL 0 OR shell_version STREQUAL "")\n'
                'message(FATAL_ERROR "exec_program lost Bash")\nendif()\n')
    build = root / "make"
    result = run([cmake, "-S", str(source), "-B", str(build), "-G", "Unix Makefiles",
                  f"-DCMAKE_WHP_BUILD_SHELL={selected}"])
    assert result.returncode == 0, result.stderr
    makefile = (build / "Makefile").read_text()
    assert "--posix" in next(line for line in makefile.splitlines() if line.startswith("SHELL ="))
    trace.unlink(missing_ok=True)
    result = run([cmake, "--build", str(build)])
    assert result.returncode == 0, result.stderr
    assert (build / "result").is_file()
    assert "--posix" in trace.read_text().splitlines()

    # Long multi-command Ninja edges are deliberately emitted into scripts.
    # Use numerous individually short arguments (not one oversized argv).
    count = min(20000, max(500, os.sysconf("SC_ARG_MAX") // 120))
    commands = "\n".join('COMMAND ${CMAKE_COMMAND} -E echo "' + "x" * 180 + '"'
                         for _ in range(count))
    (source / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.20)\nproject(ShellHandoff NONE)\n"
        "add_custom_target(check ALL\n" + commands +
        "\nCOMMAND ${CMAKE_COMMAND} -E touch result VERBATIM)\n")
    result = run([cmake, "-S", str(source), "-B", str(root / "ninja"), "-G", "Ninja",
                  f"-DCMAKE_WHP_BUILD_SHELL={selected}"])
    assert result.returncode == 0, result.stderr
    manifest = (root / "ninja/build.ninja").read_text()
    assert "--posix" in manifest and "selected bash" in manifest, "long Ninja script bypassed selected shell"
    if sys.platform == "darwin":
        xcode = root / "xcode"
        (source / "main.c").write_text("int main(void) { return 0; }\n")
        (source / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.20)\nproject(ShellHandoff C)\n"
            "add_executable(app main.c)\n"
            "add_custom_command(OUTPUT generated COMMAND ${CMAKE_COMMAND} "
            "-E touch generated VERBATIM)\n"
            "add_custom_target(check ALL DEPENDS generated)\n"
            "add_custom_command(TARGET app POST_BUILD COMMAND ${CMAKE_COMMAND} "
            "-E touch post-build VERBATIM)\n")
        result = run([cmake, "-S", str(source), "-B", str(xcode), "-G", "Xcode",
                      f"-DCMAKE_WHP_BUILD_SHELL={selected}"])
        assert result.returncode == 0, result.stdout + result.stderr
        projects = list(xcode.rglob("project.pbxproj"))
        assert any("CompilerId" in str(p) for p in projects), projects
        assert any(p.parent.name == "ShellHandoff.xcodeproj" for p in projects)
        for project in projects:
            phases = [line for line in project.read_text().splitlines()
                      if "shellPath =" in line]
            assert phases and all(str(selected) in line for line in phases), project
            assert "set -o posix" in project.read_text(), project
        trace.unlink(missing_ok=True)
        result = run([cmake, "--build", str(xcode), "--config", "Debug"])
        assert result.returncode == 0, result.stdout + result.stderr
        assert (xcode / "generated").is_file()
        assert (xcode / "post-build").is_file()
        assert trace.is_file(), "Xcode never invoked the admitted shell"
        print("Xcode compiler identification and generated build phases passed")

    print("CMake generated Make and Ninja shell checks passed")
