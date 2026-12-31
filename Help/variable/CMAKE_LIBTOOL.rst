CMAKE_LIBTOOL
-------------

Optional path or program name of a Darwin-compatible static archive
creator for Apple targets.  The default is unset: CMake continues to use
its ordinary :variable:`CMAKE_AR` and :variable:`CMAKE_RANLIB` rules.

If explicitly specified, CMake checks that the program implements Apple
cctools libtool or LLVM's Darwin libtool archive command before it uses
the program.  GNU Libtool is a different build-system tool and is not a
valid value for this variable.  Non-Apple targets do not use the variable.

For Makefile and Ninja generators, the selected tool supplies the
default static library rule for C, CXX, OBJC, OBJCXX, and Fortran.  The
Xcode generator uses the corresponding ``LIBTOOL`` build setting.
