# Optional CPack build

The normal CMake build continues to build cmake, ctest, and cpack.

For a native compiler bootstrap that does not create packages with CPack,
configure with:

    -DCMake_BUILD_CPACK=OFF -DBUILD_TESTING=OFF -DBUILD_CursesDialog=OFF

CMake_BUILD_CPACK defaults to ON. Disabling it omits CPackLib, the cpack
executable, CMake's own packaging targets and packaging-only platform
checks. The cmake and ctest executables, ordinary install rules, archive
handling, find_package, and the installed CMake modules are retained.
The CMake test suite requires CPack; enable CPack for a full test build.
Use a fresh build and install directory when switching profiles to avoid
retaining an old cpack executable. Downstream packaging builds still need
a full CMake installation or a separately provided compatible CPack.

Sphinx discovery is deferred until a documentation format is requested.
This does not disable CMake's bundled help source files.
